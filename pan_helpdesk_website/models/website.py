# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import fields, models


class Website(models.Model):
    _inherit = "website"

    pan_helpdesk_menu_made = fields.Boolean(
        string="Helpdesk menu made",
        copy=False,
        help="The link to the helpdesk is put in the menu once. From then on the "
        "menu is as the user leaves it.",
    )

    def _pan_make_helpdesk_menu(self):
        """The link in the menu, with the first team on this website."""
        for website in self.sudo().filtered(lambda w: not w.pan_helpdesk_menu_made):
            website.pan_helpdesk_menu_made = True
            if not website.menu_id:
                continue
            menu = self.env["website.menu"].sudo()
            menu = menu.with_context(lang="en_US").create(
                {
                    "name": "Help",
                    "url": "/helpdesk",
                    "parent_id": website.menu_id.id,
                    "website_id": website.id,
                }
            )
            for code, _name in self.env["res.lang"].get_installed():
                here = menu.with_context(lang=code)
                here.name = here.env._("Help")
            self.env["ir.model.data"].sudo().create(
                {  # it goes with the module
                    "module": "pan_helpdesk_website",
                    "name": f"website_menu_{website.id}",
                    "model": menu._name,
                    "res_id": menu.id,
                    "noupdate": True,
                }
            )
