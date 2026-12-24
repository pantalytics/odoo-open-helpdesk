# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import api, models


class IrUiMenu(models.Model):
    _inherit = "ir.ui.menu"

    @api.model
    def _pan_helpdesk_icon(self):
        """Our icon in the menu, if the menu is still there."""
        menu = self.env.ref(
            "helpdesk_mgmt.helpdesk_ticket_main_menu", raise_if_not_found=False
        )
        if menu and menu.web_icon == "helpdesk_mgmt,static/description/icon.png":
            menu.web_icon = "pan_helpdesk,static/description/icon.png"
