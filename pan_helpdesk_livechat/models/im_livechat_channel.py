# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import fields, models


class ImLivechatChannel(models.Model):
    _inherit = "im_livechat.channel"

    pan_helpdesk_team_id = fields.Many2one(
        "helpdesk.ticket.team",
        string="Helpdesk Team",
        index="btree_not_null",
        ondelete="set null",
        copy=False,
        prefetch=False,
        help="Tickets from a chat of this channel go to this team.",
    )
