# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import fields, models


class HelpdeskTicketTeam(models.Model):
    _inherit = "helpdesk.ticket.team"

    pan_use_repairs = fields.Boolean(
        string="Repairs",
        default=True,
        help="A button on the ticket to make a repair order, for who works in the warehouse.",
    )
