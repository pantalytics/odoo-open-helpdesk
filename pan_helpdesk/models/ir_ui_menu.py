# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
import base64
import hashlib

from odoo import api, models

OURS = "pan_helpdesk,static/description/icon.png"
THEIRS = "helpdesk_mgmt,static/description/icon.png"
# The sha256 of every icon.png we shipped, the one of now last.
PICTURES = (
    "18ce86c4105d5ea5ad37a5bb86441f5a3d450f9ec1928a3ae9c45c4b9d25c771",
    "7b1e6c22b5975a1fa1c965b507fd17544b341d6129667b8b06c680f2deee701e",
)


class IrUiMenu(models.Model):
    _inherit = "ir.ui.menu"

    @api.model
    def _pan_helpdesk_icon(self):
        """Our icon in the menu, if the menu is still there. Odoo keeps a copy of the
        picture, so an older one of ours is replaced too. What somebody chose or
        uploaded stays."""
        menu = self.env.ref(
            "helpdesk_mgmt.helpdesk_ticket_main_menu", raise_if_not_found=False
        )
        if menu and menu._pan_helpdesk_picture() in ("theirs", "old"):
            menu.web_icon = OURS

    def _pan_helpdesk_picture(self):
        """Whose picture the menu shows: "theirs", "old" or "ours", else False."""
        stored = base64.b64decode(self.web_icon_data or b"")
        if self.web_icon == THEIRS:
            icon = base64.b64decode(self._compute_web_icon_data(THEIRS) or b"")
            return stored in (b"", icon) and "theirs"
        if self.web_icon == OURS:
            picture = hashlib.sha256(stored).hexdigest()
            if picture in PICTURES:
                return "ours" if picture == PICTURES[-1] else "old"
        return False
