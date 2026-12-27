# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import fields, models


class HelpdeskTicketTeam(models.Model):
    _inherit = "helpdesk.ticket.team"

    pan_course_ids = fields.Many2many(
        "slide.channel",
        "pan_helpdesk_team_course_rel",
        string="Courses",
        prefetch=False,
        help="Customers search these on the page of this team. A visitor finds the "
        "published courses that are shown to them.",
    )
