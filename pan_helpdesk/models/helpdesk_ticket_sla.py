# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from markupsafe import Markup

from odoo import api, fields, models
from odoo.tools import format_datetime


class HelpdeskTicketSla(models.Model):
    _inherit = "helpdesk.ticket.sla"

    pan_warning_date = fields.Datetime(
        string="Warning from",
        compute="_compute_pan_warning_date",
        store=True,
    )
    pan_warned = fields.Boolean(copy=False, readonly=True)
    pan_breach_notified = fields.Boolean(copy=False, readonly=True)

    @api.depends(
        "deadline",
        "hours",
        "consumed_time",
        "last_state_date",
        "sla_id.pan_warning_percent",
    )
    def _compute_pan_warning_date(self):
        """The moment the given share of the SLA's working hours is used up.

        Counted on the team's working hours, the same clock OCA uses for the
        deadline, so a warning never lands in a weekend.
        """
        for record in self:
            percent = record.sla_id.pan_warning_percent
            start = record.last_state_date or record.ticket_id.create_date
            calendar = record.ticket_id.team_id.resource_calendar_id
            if not (percent and start and record.deadline and calendar):
                record.pan_warning_date = False
                continue
            left = record.hours * percent / 100 - record.consumed_time
            record.pan_warning_date = (
                calendar.plan_hours(left, start, compute_leaves=True)
                if left > 0
                else start
            )

    def _pan_status(self, now):
        """breached / at_risk / ok / done for one ticket SLA at ``now``."""
        self.ensure_one()
        if self.state == "expired" or (
            self.state == "in_progress" and self.deadline and self.deadline < now
        ):
            return "breached"
        if self.state != "in_progress":
            return "done"
        if self.pan_warning_date and self.pan_warning_date <= now:
            return "at_risk"
        return "ok"

    @api.model
    def _cron_pan_sla_check(self):
        """Mark breaches and send warnings. Runs every few minutes.

        OCA only moves an SLA to expired when the ticket changes stage, so a
        ticket nobody touches would never say so. This does, once per SLA.
        """
        now = fields.Datetime.now()
        breached = self.search(
            [
                ("state", "=", "in_progress"),
                ("deadline", "<", now),
                ("ticket_id.active", "=", True),
            ]
        )
        for record in breached:
            record.state = "expired"
        to_notify = self.search(
            [("state", "=", "expired"), ("pan_breach_notified", "=", False)]
        )
        for record in to_notify:
            record._pan_notify(
                self.env._("SLA breached: %s", record.sla_id.name),
                self.env._("The deadline of %(sla)s was %(deadline)s.")
                % {"sla": record.sla_id.name, "deadline": record._pan_deadline_text()},
            )
            record.pan_breach_notified = True
        at_risk = self.search(
            [
                ("state", "=", "in_progress"),
                ("pan_warned", "=", False),
                ("pan_warning_date", "<=", now),
                ("deadline", ">=", now),
                ("ticket_id.active", "=", True),
            ]
        )
        for record in at_risk:
            record._pan_notify(
                self.env._("SLA at risk: %s", record.sla_id.name),
                self.env._("%(sla)s is due %(deadline)s.")
                % {"sla": record.sla_id.name, "deadline": record._pan_deadline_text()},
            )
            record.pan_warned = True

    def _pan_deadline_text(self):
        """The deadline as the people on the ticket read it, not in UTC."""
        ticket = self.ticket_id
        tz = (
            ticket.user_id.tz
            or ticket.team_id.user_id.tz
            or ticket.team_id.resource_calendar_id.tz
        )
        return format_datetime(self.env, self.deadline, tz=tz, dt_format="short")

    def _pan_notify(self, summary, note):
        """A note on the ticket, and an activity for whoever must act."""
        self.ensure_one()
        ticket = self.ticket_id
        ticket.message_post(
            body=Markup("<p><strong>%s</strong></p><p>%s</p>") % (summary, note),
            subtype_xmlid="mail.mt_note",
        )
        user = ticket.user_id or ticket.team_id.user_id
        if user:
            ticket.activity_schedule(
                "mail.mail_activity_data_todo",
                date_deadline=fields.Date.context_today(ticket),
                summary=summary,
                user_id=user.id,
            )
