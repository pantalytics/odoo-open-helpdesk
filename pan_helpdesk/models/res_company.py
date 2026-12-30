# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import fields, models


class ResCompany(models.Model):
    _inherit = "res.company"

    # OCA assigns a new ticket to whoever creates it. Here the team decides
    # (pan_assign_method); the setting still turns OCA's behaviour on.
    helpdesk_mgmt_ticket_auto_assign = fields.Boolean(default=False)
