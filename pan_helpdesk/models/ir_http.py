# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import models


class IrHttp(models.AbstractModel):
    _inherit = "ir.http"

    @classmethod
    def _get_translation_frontend_modules_name(cls):
        """The message about a file that is too large, on the customer's form."""
        return [*super()._get_translation_frontend_modules_name(), "pan_helpdesk"]
