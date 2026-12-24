# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import models

from ..hooks import correct_dutch, speak_own_language


class ResUsers(models.Model):
    _inherit = "res.users"

    def write(self, vals):
        """A language that came after the install: our SLAs and canned replies, one
        text for everybody, follow the colleagues. See hooks.py."""
        result = super().write(vals)
        if vals.get("lang") and self.filtered(lambda user: not user.share):
            env = self.sudo().env
            correct_dutch(env)
            speak_own_language(env)
        return result
