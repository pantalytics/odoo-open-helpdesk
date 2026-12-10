# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import api, fields, models
from odoo.fields import Domain

SLA_STATUS = [
    ("none", "No SLA"),
    ("ok", "On track"),
    ("at_risk", "At risk"),
    ("breached", "Breached"),
    ("done", "Met"),
]


class HelpdeskTicket(models.Model):
    _inherit = "helpdesk.ticket"

    pan_sla_deadline = fields.Datetime(
        string="Due",
        compute="_compute_pan_sla_deadline",
        store=True,
        help="The earliest deadline of the SLAs not met yet, breached ones "
        "included, so the queue puts the most overdue ticket first.",
    )
    pan_sla_status = fields.Selection(
        SLA_STATUS,
        string="SLA",
        compute="_compute_pan_sla_status",
        search="_search_pan_sla_status",
    )
    pan_first_response_date = fields.Datetime(
        string="First response", copy=False, readonly=True
    )

    @api.depends("ticket_sla_ids.deadline", "ticket_sla_ids.state")
    def _compute_pan_sla_deadline(self):
        for ticket in self:
            ticket.pan_sla_deadline = min(
                ticket.ticket_sla_ids.filtered(
                    lambda s: s.state in ("in_progress", "expired") and s.deadline
                ).mapped("deadline"),
                default=False,
            )

    @api.depends(
        "ticket_sla_ids.state",
        "ticket_sla_ids.deadline",
        "ticket_sla_ids.pan_warning_date",
    )
    def _compute_pan_sla_status(self):
        now = fields.Datetime.now()
        rank = ["done", "ok", "at_risk", "breached"]
        for ticket in self:
            statuses = [s._pan_status(now) for s in ticket.ticket_sla_ids]
            ticket.pan_sla_status = (
                max(statuses, key=rank.index) if statuses else "none"
            )

    def _search_pan_sla_status(self, operator, value):
        if operator not in ("=", "!=", "in", "not in"):
            raise ValueError(f"Unsupported operator {operator} on SLA status")
        values = [value] if operator in ("=", "!=") else list(value)
        now = fields.Datetime.now()
        breached = Domain("sla_expired", "=", True)
        running = Domain("state", "=", "in_progress") & Domain("deadline", ">=", now)
        at_risk = ~breached & Domain(
            "ticket_sla_ids",
            "any",
            running & Domain("pan_warning_date", "<=", now),
        )
        ok = (
            ~breached
            & ~at_risk
            & Domain("ticket_sla_ids", "any", Domain("state", "=", "in_progress"))
        )
        none = Domain("ticket_sla_ids", "=", False)
        done = (
            ~none
            & ~breached
            & ~Domain("ticket_sla_ids", "any", Domain("state", "=", "in_progress"))
        )
        by_status = {
            "breached": breached,
            "at_risk": at_risk,
            "ok": ok,
            "none": none,
            "done": done,
        }
        domain = Domain.OR(by_status[v] for v in values if v in by_status)
        return ~domain if operator in ("!=", "not in") else domain

    # Mail in

    @api.model
    def message_new(self, msg, custom_values=None):
        custom_values = dict(custom_values or {})
        if not custom_values.get("channel_id"):
            channel = self.env.ref(
                "helpdesk_mgmt.helpdesk_ticket_channel_email", raise_if_not_found=False
            )
            if channel:
                custom_values["channel_id"] = channel.id
        ticket = super().message_new(msg, custom_values=custom_values)
        ticket._pan_apply_triage()
        return ticket

    def _pan_apply_triage(self):
        """Let an assistant (AI) fill in what it can. Empty by default."""
        assistant = self.env["pan.helpdesk.assistant"]
        for ticket in self:
            values = assistant._triage(ticket)
            if values:
                ticket.write(values)
                ticket.refresh_sla()

    def pan_action_suggest_reply(self):
        """The assistant's draft reply, or False when there is no assistant."""
        self.ensure_one()
        return self.env["pan.helpdesk.assistant"]._suggest_reply(self)

    # Mail out

    def message_post(self, **kwargs):
        message = super().message_post(**kwargs)
        if len(self) == 1 and message:
            self._pan_on_public_reply(message)
        return message

    def _pan_on_public_reply(self, message):
        """An agent's first answer to the customer is the first response.

        It is timestamped, and a ticket still in a stage that counts as
        unattended moves to the next open stage, which is what the default
        response SLAs measure. An internal note does neither.
        """
        if (
            message.message_type != "comment"
            or message.subtype_id != self.env.ref("mail.mt_comment")
            or not message.author_id.user_ids.filtered(lambda u: not u.share)
        ):
            return
        if not self.pan_first_response_date:
            self.pan_first_response_date = fields.Datetime.now()
        if self.stage_id.unattended:
            stages = self.team_id._get_applicable_stages().filtered(
                lambda s: (
                    not s.unattended
                    and not s.closed
                    and s.sequence > self.stage_id.sequence
                )
            )
            if stages:
                self.stage_id = stages.sorted("sequence")[0]
