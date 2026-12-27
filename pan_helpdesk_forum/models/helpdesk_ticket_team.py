# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import fields, models


class HelpdeskTicketTeam(models.Model):
    _inherit = "helpdesk.ticket.team"

    pan_forum_ids = fields.Many2many(
        "forum.forum",
        "pan_helpdesk_team_forum_rel",
        string="Forums",
        prefetch=False,
        help="Customers search these on the page of this team. A visitor finds what "
        "the forum shows them.",
    )
