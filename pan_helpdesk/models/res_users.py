# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import models

from ..hooks import correct_dutch, speak_own_language


class ResUsers(models.Model):
    _inherit = "res.users"

    def write(self, vals):
        """Whoever leaves hands over what is open, see _pan_hand_over_tickets_of.

        A language that came after the install: our SLAs and canned replies, one
        text for everybody, follow the colleagues. See hooks.py."""
        leaving = self.browse()
        if "active" in vals and not vals["active"]:
            leaving = self.filtered(lambda user: user.active and not user.share)
        result = super().write(vals)
        if leaving:
            self.env["helpdesk.ticket"]._pan_hand_over_tickets_of(leaving)
        if vals.get("lang") and self.filtered(lambda user: not user.share):
            env = self.sudo().env
            correct_dutch(env)
            speak_own_language(env)
        return result
