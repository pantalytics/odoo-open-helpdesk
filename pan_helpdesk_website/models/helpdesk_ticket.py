# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import fields, models


class HelpdeskTicket(models.Model):
    _inherit = "helpdesk.ticket"

    pan_web_key = fields.Char(
        string="Fingerprint of the website form",
        copy=False,
        readonly=True,
        index="btree_not_null",
        groups="base.group_system",
        help="The same form sent twice in a few minutes is one ticket.",
    )
