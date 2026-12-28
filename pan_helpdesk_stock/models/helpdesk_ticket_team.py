# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import fields, models


class HelpdeskTicketTeam(models.Model):
    _inherit = "helpdesk.ticket.team"

    pan_use_returns = fields.Boolean(
        string="Returns",
        default=True,
        help="A button on the ticket to return a delivery, for who works in the warehouse.",
    )
