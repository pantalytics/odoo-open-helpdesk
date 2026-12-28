# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
import logging

from psycopg2 import DatabaseError

from odoo import fields, models
from odoo.tools.safe_eval import safe_eval

_logger = logging.getLogger(__name__)


class HelpdeskSla(models.Model):
    _inherit = "helpdesk.sla"

    # A new SLA of no time at all is breached by every ticket that comes in.
    hours = fields.Integer(default=8)
    # Without its stage it would count as met on every ticket.
    stage_id = fields.Many2one(ondelete="restrict")
    pan_warning_percent = fields.Integer(
        string="Warn at (%)",
        default=80,
        help="When this share of the time to the deadline has passed, the "
        "ticket shows as at risk and its assignee gets an activity. "
        "0 turns the warning off.",
    )

    pan_minutes = fields.Integer(
        string="Minutes",
        default=0,
        help="Working minutes on top of the days and hours of this SLA.",
    )

    pan_filter_told = fields.Boolean(
        string="Manager told about the filter", copy=False, readonly=True
    )

    _pan_minutes_range = models.Constraint(
        "CHECK(pan_minutes >= 0 AND pan_minutes < 60)",
        "The minutes of an SLA must be between 0 and 59.",
    )
    _pan_warning_percent_range = models.Constraint(
        "CHECK(pan_warning_percent >= 0 AND pan_warning_percent < 100)",
        "The warning share must be between 0 and 99.",
    )

    def write(self, vals):
        """Open tickets follow the new time. What was met or missed stays, also what
        was missed a minute ago and the job did not mark yet."""
        lines = self.env["helpdesk.ticket.sla"]
        if {"days", "hours", "pan_minutes"} & vals.keys():
            now = fields.Datetime.now()
            lines = lines.sudo().search(
                [
                    ("sla_id", "in", self.ids),
                    ("state", "in", ["in_progress", "on_hold"]),
                ]
            )
            late = lines.filtered(lambda line: line._pan_status(now) == "breached")
            late.state = "expired"
            lines -= late
        if "domain" in vals:
            vals = {"pan_filter_told": False, **vals}
        result = super().write(vals)
        lines.filtered(
            lambda line: (
                line.pan_warned
                and line.pan_warning_date
                and line.pan_warning_date > now
            )
        ).pan_warned = False
        return result

    def _pan_filter_works(self, ticket):
        self.ensure_one()
        try:
            ticket.filtered_domain(safe_eval(self.domain))
        except DatabaseError:
            raise  # nothing goes on after that
        except Exception as error:
            _logger.info("SLA %s is skipped, its filter: %s", self.id, error)
            return False
        return True

    def _pan_tell_broken_filter(self):
        """Tell a manager, once until somebody changes the filter."""
        Team = self.env["helpdesk.ticket.team"]
        for sla in self.sudo().filtered(lambda s: not s.pan_filter_told):
            sla.pan_filter_told = True
            _logger.warning("SLA %s is skipped: its filter does not work", sla.id)
            user = Team._pan_manager(sla.company_id, sla.write_uid | sla.create_uid)
            user = user or Team._pan_manager(sla.company_id)
            if user:
                sla = sla.with_context(lang=user.lang)
                sla.activity_schedule(
                    "mail.mail_activity_data_todo",
                    summary=sla.env._("The filter of this SLA does not work"),
                    note=sla.env._("New tickets do not get this SLA."),
                    user_id=user.id,
                )
