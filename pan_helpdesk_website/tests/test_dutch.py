# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
import polib

from odoo.addons.pan_helpdesk.tests.test_dutch import speak_dutch
from odoo.tests import TransactionCase, tagged
from odoo.tools import file_path
from odoo.tools.translate import TranslationModuleReader

from .common import WebsiteCase

MODULE = "pan_helpdesk_website"


@tagged("post_install", "-at_install")
class TestDutchComplete(TransactionCase):
    def test_every_string_of_ours_has_dutch(self):
        path = file_path(f"{MODULE}/i18n/nl.po")
        dutch = {e.msgid: e for e in polib.pofile(path) if not e.obsolete}
        missing = set()
        for _module, _type, _name, _id, source, *_rest in TranslationModuleReader(
            self.env.cr, modules=[MODULE]
        ):
            entry = dutch.get(source)
            if not entry or not entry.msgstr or entry.fuzzy:
                missing.add(source)
        self.assertFalse(missing)


@tagged("post_install", "-at_install")
class TestPageInDutch(WebsiteCase):
    def test_form_that_nobody_edited(self):
        speak_dutch(self.env)
        self.env["ir.module.module"].search(
            [("name", "=", MODULE)]
        )._update_translations(["nl_NL"])
        url = f"/nl{self.team.website_url}"
        page = self.url_open(url, cookies={"frontend_lang": "nl_NL"}).text
        self.assertIn("Je vraag", page)
        self.assertIn("Versturen", page)
        self.assertNotIn("Your Question", page)
        thanks = self.url_open("/nl/helpdesk/thank-you").text
        self.assertIn("Bedankt", thanks)
