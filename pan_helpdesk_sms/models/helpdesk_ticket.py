# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import SUPERUSER_ID, Command, api, fields, models


class HelpdeskTicket(models.Model):
    _inherit = "helpdesk.ticket"

    pan_sms_stage_ids = fields.Many2many(
        "helpdesk.ticket.stage",
        "pan_helpdesk_ticket_sms_stage_rel",
        string="Texted about",
        copy=False,
        readonly=True,
        groups="base.group_user",
    )

    @api.model_create_multi
    def create(self, vals_list):
        tickets = super().create(vals_list)
        # A stranger types any number, at our cost. They have the mail and the page.
        by_stranger = self.env.context.get("pan_by_visitor") or (
            self.env.user._is_public()
        )
        if not by_stranger:
            tickets._pan_text_customer()
        return tickets

    def write(self, vals):
        moved = self.browse()
        if "stage_id" in vals:
            moved = self.filtered(lambda t: t.stage_id.id != vals["stage_id"])
        result = super().write(vals)
        moved._pan_text_customer()
        return result

    def _pan_text_customer(self):
        """The text of the stage, once for a ticket: two rules that send it back and
        forth would go on for ever, and each one costs money."""
        context = self.env.context
        if context.get("pan_merging") or context.get("pan_no_acknowledgement"):
            return
        for ticket in self.sudo():
            stage = ticket.stage_id
            template = stage.pan_sms_template_id
            partner = ticket.partner_id
            number = ticket.pan_partner_phone or partner.phone
            if (
                not template
                or not number
                or not ticket.active
                or stage in ticket.pan_sms_stage_ids
            ):
                continue
            ticket.pan_sms_stage_ids = [Command.link(stage.id)]
            if self.env.user.share:  # the customer does not text themselves
                ticket = ticket.with_user(SUPERUSER_ID)
            ticket._message_sms_with_template(
                template=template,
                partner_ids=partner.ids,
                sms_pid_to_number={partner.id: number} if partner else {},
                sms_numbers=None if partner else [number],
                put_in_queue=bool(context.get("pan_queue_mail")),
            )
