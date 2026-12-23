# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
import logging
import math
from datetime import timedelta

from odoo import fields, models

_logger = logging.getLogger(__name__)


class HelpdeskTicketTeam(models.Model):
    """Closing tickets nobody touched, with the settings of OCA's module.

    OCA counts from the last change of stage only, so it closes a ticket the customer
    wrote on yesterday. Here a message counts too. And the warning goes out once, also
    when the job did not run that day.
    """

    _inherit = "helpdesk.ticket.team"

    def close_team_inactive_tickets(self):
        teams = self or self.search([("close_inactive_tickets", "=", True)])
        result = {"warning_email_ids": [], "closing_email_ids": []}
        now = fields.Datetime.now()
        for team in teams.filtered(lambda t: t.inactive_tickets_day_limit_closing > 0):
            closing = team.inactive_tickets_day_limit_closing
            warning = team.inactive_tickets_day_limit_warning
            for ticket, since in team._pan_untouched_tickets(now):
                days = (now - since) / timedelta(days=1)
                try:
                    with self.env.cr.savepoint():
                        if days >= closing:
                            mail = team._pan_close_inactive(ticket)
                            result["closing_email_ids"] += [mail] if mail else []
                        elif 0 < warning <= days and not (
                            ticket.pan_inactive_warned_date
                            and ticket.pan_inactive_warned_date >= since
                        ):
                            left = math.ceil(closing - days)
                            mail = team._pan_warn_inactive(ticket, left)
                            result["warning_email_ids"] += [mail] if mail else []
                except Exception:  # the others must not wait for this one
                    _logger.exception("Ticket %s was not closed", ticket.number)
        return result

    def _pan_untouched_tickets(self, now):
        """Of this team, each with since when nobody did or wrote anything."""
        limits = (
            self.inactive_tickets_day_limit_warning,
            self.inactive_tickets_day_limit_closing,
        )
        domain = [
            ("team_id", "=", self.id),
            ("stage_id", "in", self.ticket_stage_ids.ids),
            ("stage_id.closed", "=", False),
            (
                "last_stage_update",
                "<=",
                now - timedelta(days=min(d for d in limits if d > 0)),
            ),
        ]
        if self.ticket_category_ids:
            domain.append(("category_id", "in", self.ticket_category_ids.ids))
        tickets = self.env["helpdesk.ticket"].search(domain)
        written = self.env["mail.message"]._read_group(
            [
                ("model", "=", tickets._name),
                ("res_id", "in", tickets.ids),
                ("message_type", "in", ["comment", "email"]),
            ],
            ["res_id"],
            ["date:max"],
        )
        last = dict(written)
        return [
            (
                ticket,
                max(filter(None, (ticket.last_stage_update, last.get(ticket.id)))),
            )
            for ticket in tickets
        ]

    def _pan_warn_inactive(self, ticket, days_left):
        ticket.pan_inactive_warned_date = fields.Datetime.now()
        template = self.warning_inactive_mail_template_id.with_context(
            stage=ticket.stage_id.name, close=False, remaining_days=days_left
        )
        return template and template.send_mail(ticket.id)

    def _pan_close_inactive(self, ticket):
        before = ticket.stage_id.name
        ticket.stage_id = self.closing_ticket_stage
        ticket.message_post(
            body=self.env._("Closed automatically: nobody wrote or changed anything.")
        )
        template = self.close_inactive_mail_template_id
        if template == ticket.stage_id.mail_template_id:
            return False  # the stage sends it already
        template = template.with_context(stage=before, close=True)
        return template and template.send_mail(ticket.id)
