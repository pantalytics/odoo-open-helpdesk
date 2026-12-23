# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    pan_no_first_setup = fields.Boolean(compute="_compute_pan_no_first_setup")

    def _compute_pan_no_first_setup(self):
        """Whether nothing of what hooks.py makes at a first install is here."""
        made = [
            ("module", "=", "pan_helpdesk"),
            ("model", "in", ["helpdesk.ticket.team", "helpdesk.sla"]),
        ]
        found = self.env["ir.model.data"].sudo().search_count(made, limit=1)
        self.pan_no_first_setup = not found
