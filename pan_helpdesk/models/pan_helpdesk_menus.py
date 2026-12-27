# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import models

# OCA's menu, and ours that does the same and more.
REPLACED = {
    "helpdesk_mgmt.helpdesk_ticket_reporting_analysis": "menu_ticket_report",
    "helpdesk_mgmt_sla.helpdesk_sla_report_menu": "menu_sla_report",
    "helpdesk_mgmt_rating.helpdesk_ticket_rating_menu": "menu_ratings",
}


class IrUiMenu(models.Model):
    _inherit = "ir.ui.menu"

    def _load_menus_blacklist(self):
        """Not twice in Reporting. Theirs are only out of sight, so without this
        module they are there again."""
        hidden = super()._load_menus_blacklist()
        for theirs, ours in REPLACED.items():
            menu = self.env.ref(theirs, raise_if_not_found=False)
            ours = self.env.ref(f"pan_helpdesk.{ours}", raise_if_not_found=False)
            if menu and ours and ours.sudo().active:
                hidden.append(menu.id)
        return hidden
