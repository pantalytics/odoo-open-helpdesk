# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
import re

import polib

from odoo.tools import file_path
from odoo.tools.translate import TranslationModuleReader

from .common import HelpdeskCase


def placeholders(text):
    return sorted(re.findall(r"%\(\w+\)s|%s|\{\{.*?\}\}", text))


class BridgeDutch(HelpdeskCase):
    """For the modules that tie this one to another app: name the module, and the
    OCA modules it brings along. Those have no Dutch, ours has it in i18n_extra."""

    allow_inherited_tests_method = True
    module = None
    oca = ()

    def _dutch(self, folder):
        path = file_path(f"{self.module}/{folder}/nl.po")
        return [entry for entry in polib.pofile(path) if not entry.obsolete]

    def _missing(self, module, dutch):
        texts = {e.msgid for e in dutch if e.msgstr and not e.fuzzy}
        # The website form's label of a model belongs to who offers that form, and
        # comes along with every module that extends the model. A project only
        # comes with demo data.
        rows = [
            row
            for row in TranslationModuleReader(self.env.cr, modules=[module])
            if row[2] != "ir.model,website_form_label"
            and not row[2].startswith("project.project,")
        ]
        return {row[4] for row in rows if not row[1].startswith("code")} - texts, {
            row[4] for row in rows if row[1].startswith("code")
        } - texts

    def test_every_string_of_ours_has_dutch(self):
        records, code = self._missing(self.module, self._dutch("i18n"))
        self.assertFalse(records | code)

    def test_every_dutch_string_is_in_the_template(self):
        """Odoo leaves out what the .pot does not have, without a word."""
        template = polib.pofile(file_path(f"{self.module}/i18n/{self.module}.pot"))
        known = {entry.msgid for entry in template}
        dutch = polib.pofile(file_path(f"{self.module}/i18n/nl.po"))
        self.assertFalse({e.msgid for e in dutch if not e.obsolete} - known)

    def test_every_screen_of_oca_has_dutch(self):
        for module in self.oca:
            records, _code = self._missing(module, self._dutch("i18n_extra"))
            self.assertFalse(records, module)

    def test_dutch_keeps_the_placeholders(self):
        for folder in ("i18n", "i18n_extra") if self.oca else ("i18n",):
            for entry in self._dutch(folder):
                self.assertEqual(
                    placeholders(entry.msgid), placeholders(entry.msgstr), entry.msgid
                )
