# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
import base64

from odoo.modules import Manifest
from odoo.tests import TransactionCase, tagged
from odoo.tools import file_open
from odoo.tools.convert import convert_file

THEIRS = "helpdesk_mgmt,static/description/icon.png"
OURS = "pan_helpdesk,static/description/icon.png"


@tagged("post_install", "-at_install")
class TestMenuIcon(TransactionCase):
    """The home screen shows our icon, also after an upgrade."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.menu = cls.env.ref("helpdesk_mgmt.helpdesk_ticket_main_menu")

    def upgrade(self):
        self.assertIn("views/menus.xml", Manifest.for_addon("pan_helpdesk")["data"])
        convert_file(self.env, "pan_helpdesk", "views/menus.xml", {}, mode="update")

    def assertOurs(self):
        self.assertEqual(self.menu.web_icon, OURS)
        with file_open(OURS.replace(",", "/"), "rb") as icon:
            self.assertEqual(base64.b64decode(self.menu.web_icon_data), icon.read())

    def test_installed(self):
        self.assertOurs()

    def test_upgraded(self):
        self.menu.web_icon = THEIRS
        self.upgrade()
        self.assertOurs()

    def test_own_choice_stays(self):
        self.menu.web_icon = "base,static/description/icon.png"
        chosen = self.menu.web_icon_data
        self.upgrade()
        self.assertEqual(self.menu.web_icon, "base,static/description/icon.png")
        self.assertEqual(self.menu.web_icon_data, chosen)

    def test_menu_that_is_gone(self):
        self.menu.unlink()
        self.upgrade()
