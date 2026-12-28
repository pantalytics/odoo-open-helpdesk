# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import api, fields, models
from odoo.addons.mail.tools.discuss import Store
from odoo.fields import Domain


class HelpdeskTicket(models.Model):
    _inherit = "helpdesk.ticket"

    pan_livechat_channel_id = fields.Many2one(
        "discuss.channel",
        string="Live Chat",
        copy=False,
        readonly=True,
        prefetch=False,
        index="btree_not_null",
        ondelete="set null",
        groups="base.group_user",
    )

    @api.model
    def _detect_loop_sender_domain(self, email_from_normalized):
        """Anybody can type a customer's address in a chat. That does not stop the
        customer's own mail."""
        domain = super()._detect_loop_sender_domain(email_from_normalized)
        return domain and Domain(domain) & Domain("pan_livechat_channel_id", "=", False)

    def pan_action_view_chat(self):
        """Open the chat this ticket was made from in a chat window."""
        self.ensure_one()
        chat = self.pan_livechat_channel_id
        chat.check_access("read")
        store = Store(bus_channel=self.env.user)
        store.add(chat, extra_fields={"open_chat_window": True}).bus_send()
