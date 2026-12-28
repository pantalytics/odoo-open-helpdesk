# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import Command, models


class HelpdeskTicketTeam(models.Model):
    _inherit = "helpdesk.ticket.team"

    def pan_action_livechat(self):
        """The live chat channel of this team. The first time it is made."""
        self.ensure_one()
        self.check_access("write")
        Channel = self.env["im_livechat.channel"]
        channel = Channel.search([("pan_helpdesk_team_id", "=", self.id)], limit=1)
        if not channel:
            agents = self.user_ids.filtered(
                lambda u: u.active and u.has_group("im_livechat.im_livechat_group_user")
            )
            channel = Channel.create(
                {
                    "name": self.name,
                    "pan_helpdesk_team_id": self.id,
                    "user_ids": [Command.set((agents or self.env.user).ids)],
                }
            )
        return {
            "type": "ir.actions.act_window",
            "res_model": channel._name,
            "res_id": channel.id,
            "views": [(False, "form")],
        }
