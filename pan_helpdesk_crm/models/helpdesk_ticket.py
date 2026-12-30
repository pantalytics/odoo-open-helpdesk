# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import SUPERUSER_ID, api, fields, models
from odoo.exceptions import UserError


class HelpdeskTicket(models.Model):
    _inherit = "helpdesk.ticket"

    pan_lead_id = fields.Many2one(
        "crm.lead",
        string="Converted to",
        copy=False,
        readonly=True,
        index="btree_not_null",
        groups="base.group_user",
    )

    # Without the right to read leads the whole ticket would not open.
    lead_ids = fields.One2many(groups="sales_team.group_sale_salesman")
    lead_count = fields.Integer(groups="sales_team.group_sale_salesman")

    @api.model
    def _pan_server_fields(self):
        """The customer's later answers go to this lead, whoever may read it."""
        return super()._pan_server_fields() | {"pan_lead_id"}

    def _pan_goes_on_as_lead(self):
        """The lead this ticket was converted to, as long as somebody works on it. A
        lost lead has nobody who reads an answer, so that one is for the ticket."""
        ticket = self.sudo()
        lead = ticket.pan_lead_id
        if ticket and not ticket.active and lead.active and lead._pan_who_reads():
            return lead
        return lead.browse()

    def _pan_on_outside_message(self, message):
        """The customer still has the page of the archived ticket."""
        lead = self._pan_goes_on_as_lead()
        super()._pan_on_outside_message(message)
        if lead and self.sudo().active:  # it came back for this message
            self.sudo().active = False
            self._pan_pass_on(message, lead)

    def _pan_pass_on(self, message, lead):
        message = message.sudo()
        files = self.env["ir.attachment"]
        for file in message.attachment_ids:
            files |= file.copy({"res_model": lead._name, "res_id": lead.id})
        lead.with_user(SUPERUSER_ID).with_context(
            mail_post_autofollow=False
        ).message_post(
            body=message.body,
            author_id=message.author_id.id,
            email_from=message.email_from,
            message_type="comment",
            subtype_xmlid="mail.mt_comment",
            attachment_ids=files.ids,
        )
        lead._pan_ask_to_read()

    def _pan_check_convert(self):
        self.ensure_one()
        self.check_access("write")
        self.sudo().lock_for_update()
        if not self.active:
            raise UserError(self.env._("This ticket is archived."))
