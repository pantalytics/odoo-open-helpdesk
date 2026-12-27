# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import fields, models


class LoyaltyCard(models.Model):
    _inherit = "loyalty.card"

    pan_ticket_id = fields.Many2one(
        "helpdesk.ticket",
        string="Ticket",
        copy=False,
        readonly=True,
        prefetch=False,
        index="btree_not_null",
        groups="base.group_user",
    )
    pan_to_send = fields.Boolean(
        string="Not sent yet",
        copy=False,
        readonly=True,
        prefetch=False,
        groups="base.group_user",
    )
