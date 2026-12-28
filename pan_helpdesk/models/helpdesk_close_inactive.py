# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
import logging
import math
from datetime import timedelta

from odoo import fields, models

_logger = logging.getLogger(__name__)
BATCH = 50


class HelpdeskTicketTeam(models.Model):
    """Closing tickets nobody touched, with the settings of OCA's module.

    OCA counts from the last change of stage only, so it closes a ticket the customer
    wrote on yesterday. Here a message counts too, but not one a program sent. And the
    warning goes out once, also when the job did not run that day.
    """

    _inherit = "helpdesk.ticket.team"

    def close_team_inactive_tickets(self):
        teams = self or self.search([("close_inactive_tickets", "=", True)])
        result = {"warning_email_ids": [], "closing_email_ids": []}
        due = [job for team in teams for job in team._pan_inactive_due()]
        # As a job it keeps what it did: a large backlog takes more than one run.
        cron = self.env["ir.cron"]
        if not self.env.context.get("ir_cron_progress_id"):
            cron = None
        elif due:
            cron._commit_progress(remaining=len(due))
        for start in range(0, len(due), BATCH):
            batch = due[start : start + BATCH]
            for team, ticket, days_left in self._pan_still_due(batch):
                try:
                    with self.env.cr.savepoint():
                        if days_left > 0:
                            sent = result["warning_email_ids"]
                            mail = team._pan_warn_inactive(ticket, math.ceil(days_left))
                        else:
                            sent = result["closing_email_ids"]
                            mail = team._pan_close_inactive(ticket)
                    if mail:
                        sent.append(mail)
                except Exception:  # the others must not wait for this one
                    _logger.exception("Ticket %s was not closed", ticket.id)
            if cron is not None and not cron._commit_progress(len(batch)):
                break
        if cron is not None and due:
            self.env.ref("mail.ir_cron_mail_scheduler_action")._trigger()
        return result

    def _pan_still_due(self, batch):
        """What is left of it now: somebody may have written since the job began."""
        self.env.invalidate_all()
        per_team = {}
        for team, ticket, _days_left in batch:
            per_team.setdefault(team, []).append(ticket.id)
        return [
            job for team, ids in per_team.items() for job in team._pan_inactive_due(ids)
        ]

    def _pan_inactive_due(self, only=None):
        """What the job does now: (team, ticket, days left), closing at zero.

        `only`: look at the tickets with these ids and no others.
        """
        now = fields.Datetime.now()
        closing = self.inactive_tickets_day_limit_closing
        warning = self.inactive_tickets_day_limit_warning
        if closing <= 0 or not self.closing_ticket_stage:
            return []
        day = timedelta(days=1)
        due = []
        for ticket, since in self._pan_untouched_tickets(now, only):
            closes = since + closing * day
            warned = ticket.pan_inactive_warned_date
            if 0 < warning < closing:
                spare = (closing - warning) * day
                if not (warned and warned >= since):
                    if since + warning * day <= now:
                        left = closes - now if closes > now else spare
                        due.append((self, ticket, left / day))
                    continue
                if warned >= closes:
                    # Closing was switched on with old tickets there: they get as
                    # long after the warning as any other.
                    closes = warned + spare
            if closes <= now:
                due.append((self, ticket, 0))
        return due

    def _pan_untouched_tickets(self, now, only=None):
        """Of this team, each with since when nobody did or wrote anything."""
        limits = (
            self.inactive_tickets_day_limit_warning,
            self.inactive_tickets_day_limit_closing,
        )
        domain = [
            ("team_id", "=", self.id),
            ("stage_id", "in", self.ticket_stage_ids.ids),
            ("stage_id.closed", "=", False),
            ("stage_id", "!=", self.closing_ticket_stage.id),
            (
                "last_stage_update",
                "<=",
                now - timedelta(days=min(d for d in limits if d > 0)),
            ),
        ]
        if only is not None:
            domain.append(("id", "in", only))
        if self.ticket_category_ids:
            domain.append(("category_id", "in", self.ticket_category_ids.ids))
        tickets = self.env["helpdesk.ticket"].search(domain)
        written = self.env["mail.message"]._read_group(
            [
                ("model", "=", tickets._name),
                ("res_id", "in", tickets.ids),
                ("message_type", "in", ["comment", "email"]),
                ("pan_automatic", "=", False),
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
            stage=ticket.with_context(lang=ticket._pan_reader_lang(True)).stage_id.name,
            close=False,
            remaining_days=days_left,
        )
        return template and template.send_mail(ticket.id)

    def _pan_close_inactive(self, ticket):
        before = ticket.with_context(lang=ticket._pan_reader_lang(True)).stage_id.name
        ticket = ticket.with_context(pan_queue_mail=True, mail_notify_force_send=False)
        ticket.stage_id = self.closing_ticket_stage
        ticket = ticket.with_context(lang=ticket._pan_reader_lang())
        ticket.message_post(
            body=ticket.env._("Closed automatically: nobody wrote or changed anything.")
        )
        template = self.close_inactive_mail_template_id
        if template == ticket.stage_id.mail_template_id:
            return False  # the stage sends it already
        template = template.with_context(stage=before, close=True)
        return template and template.send_mail(ticket.id)
