# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import fields, models
from odoo.addons.mail.tools.discuss import Store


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

    def pan_action_view_chat(self):
        """Open the chat this ticket was made from in a chat window."""
        self.ensure_one()
        chat = self.pan_livechat_channel_id
        chat.check_access("read")
        store = Store(bus_channel=self.env.user)
        store.add(chat, extra_fields={"open_chat_window": True}).bus_send()
