# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import fields, models


class MailMessage(models.Model):
    _inherit = "mail.message"

    pan_automatic = fields.Boolean(
        string="Sent by a program",
        readonly=True,
        groups="base.group_user",
        help="An out-of-office answer or another mail nobody typed.",
    )
