# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
import polib

from odoo.tests import TransactionCase, tagged
from odoo.tools import file_path
from odoo.tools.translate import TranslationModuleReader

MODULE = "pan_helpdesk_livechat"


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
