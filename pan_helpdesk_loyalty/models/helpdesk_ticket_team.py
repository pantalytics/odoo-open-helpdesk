# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import fields, models


class HelpdeskTicketTeam(models.Model):
    _inherit = "helpdesk.ticket.team"

    pan_use_coupons = fields.Boolean(
        string="Coupons",
        default=True,
        help="A button on the ticket to give the customer a coupon, for who may make coupons.",
    )
