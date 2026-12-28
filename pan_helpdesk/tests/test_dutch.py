# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
import re
from datetime import datetime

import polib

from odoo.addons.pan_helpdesk import hooks, own_texts
from odoo.tests import HttpCase, new_test_user, tagged
from odoo.tools import file_path, html2plaintext
from odoo.tools.translate import TranslationModuleReader

from .common import HelpdeskCase

MODULES = [
    "helpdesk_mgmt",
    "helpdesk_mgmt_sla",
    "helpdesk_mgmt_merge",
    "helpdesk_mgmt_rating",
    "helpdesk_ticket_close_inactive",
    "helpdesk_ticket_partner_response",
    "pan_helpdesk",
]


def speak_dutch(env):
    dutch = env["res.lang"]._activate_lang("nl_NL")
    if "website" in env:  # a page there comes in the languages of the website
        env["website"].search([]).language_ids |= dutch
    modules = env["ir.module.module"].search([("name", "in", ["portal", *MODULES])])
    modules._update_translations(["nl_NL"])


def placeholders(text):
    return sorted(re.findall(r"%\(\w+\)s|%s|\{\{.*?\}\}", text))


@tagged("post_install", "-at_install")
class TestDutchComplete(HelpdeskCase):
    def test_every_string_of_ours_has_dutch(self):
        """A new label, error or mail without Dutch stops here. Add it to i18n/nl.po."""
        path = file_path("pan_helpdesk/i18n/nl.po")
        dutch = {e.msgid: e for e in polib.pofile(path) if not e.obsolete}
        missing = set()
        for _module, _type, _name, _id, source, *_rest in TranslationModuleReader(
            self.env.cr, modules=["pan_helpdesk"]
        ):
            entry = dutch.get(source)
            if not entry or not entry.msgstr or entry.fuzzy:
                missing.add(source)
        self.assertFalse(missing)

    def test_every_dutch_string_is_in_the_template(self):
        """Odoo leaves out what the .pot does not have, without a word."""
        template = polib.pofile(file_path("pan_helpdesk/i18n/pan_helpdesk.pot"))
        known = {entry.msgid for entry in template}
        dutch = polib.pofile(file_path("pan_helpdesk/i18n/nl.po"))
        self.assertFalse({e.msgid for e in dutch if not e.obsolete} - known)

    def test_dutch_keeps_the_placeholders(self):
        for folder in ("i18n", "i18n_extra"):
            for entry in polib.pofile(file_path(f"pan_helpdesk/{folder}/nl.po")):
                places = [place for place, _line in entry.occurrences]
                if any(
                    p.startswith(("model:", "code:")) and "body_html" not in p
                    for p in places
                ):
                    self.assertEqual(
                        placeholders(entry.msgid),
                        placeholders(entry.msgstr),
                        entry.msgid,
                    )

    def test_dutch_for_oca_still_fits(self):
        """What we translate in OCA's screens is still there, word for word."""
        speak_dutch(self.env)
        for entry in polib.pofile(file_path("pan_helpdesk/i18n_extra/nl.po")):
            for place, _line in entry.occurrences:
                kind, where, xml_id = (place.split(":", 2) + [""])[:3]
                if kind not in ("model", "model_terms"):
                    continue
                name = where.split(",")[1]
                record = self.env.ref(xml_id, raise_if_not_found=False)
                self.assertTrue(record, f"{xml_id} is gone")
                if kind == "model_terms":
                    terms = record._fields[name].get_trans_terms(record[name])
                    self.assertIn(entry.msgid, terms, xml_id)
                self.assertNotEqual(
                    record.with_context(lang="nl_NL")[name],
                    record.with_context(lang="en_US")[name]
                    if entry.msgid != entry.msgstr
                    else "",
                    f"{xml_id} {name} has no Dutch",
                )


@tagged("post_install", "-at_install")
class TestDutchForTheReader(HelpdeskCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        speak_dutch(cls.env)
        cls.customer.lang = "nl_NL"

    def ticket(self, **values):
        return self.env["helpdesk.ticket"].create(
            {
                "name": "Printer",
                "partner_id": self.customer.id,
                "team_id": self.team.id,
                **values,
            }
        )

    def test_every_mail_to_the_customer_is_dutch(self):
        ticket = self.ticket(description="<p>x</p>")
        english = re.compile(
            r"\b(the|has|been|hello|your|you|will|be|please|with|our|days)\b", re.I
        )
        names = (
            "pan_helpdesk.mail_template_ticket_received",
            "helpdesk_mgmt.assignment_email_template",
            "helpdesk_mgmt.closed_ticket_template",
            "helpdesk_mgmt.changed_stage_template",
            "helpdesk_mgmt_rating.rating_ticket_email_template",
            "helpdesk_ticket_close_inactive.warning_inactive_ticket_template",
        )
        for name in names:
            template = self.env.ref(name).with_context(
                lang="nl_NL", stage="Wachtend", remaining_days=3
            )
            mail = template._generate_template(ticket.ids, ("subject", "body_html"))
            mail = mail[ticket.id]
            text = f"{mail['subject']} {html2plaintext(mail['body_html'])}"
            self.assertFalse(english.findall(text), f"{name}: {text}")

    def test_sla_note_is_in_the_language_of_who_must_act(self):
        self.agent.lang = "nl_NL"
        ticket = self.open_ticket(datetime(2026, 12, 7, 9, 0), user_id=self.agent.id)
        self.env.flush_all()
        with self.at(datetime(2026, 12, 11, 17, 30)):
            Line = self.env["helpdesk.ticket.sla"].with_context(lang="en_US")
            Line._cron_pan_sla_check()
        notes = " ".join(ticket.message_ids.mapped("body"))
        self.assertIn("SLA verlopen", notes)
        self.assertNotIn("SLA breached", notes)
        self.assertIn("SLA verlopen", ticket.activity_ids[:1].summary)

    def test_merge_tells_the_customer_in_dutch(self):
        one, two = self.ticket(), self.ticket()
        wizard = (
            self.env["helpdesk.ticket.merge"]
            .with_context(active_ids=(one | two).ids)
            .create({"ticket_ids": [(6, 0, (one | two).ids)], "dst_ticket_id": one.id})
        )
        wizard.merge_tickets()
        message = one.message_ids.filtered(lambda m: two.number in (m.body or ""))
        self.assertIn("Samengevoegd", message[:1].body)
        self.assertNotIn("erged", message[:1].body)
        self.assertNotIn("No description", one.description)

    def test_customer_and_contact_person_have_their_own_name(self):
        for lang, names in (
            ("en_US", ("Customer", "Contact person")),
            ("nl_NL", ("Klant", "Contactpersoon")),
        ):
            Ticket = self.env["helpdesk.ticket"].with_context(lang=lang)
            arch = Ticket.get_view(
                self.env.ref("helpdesk_mgmt.ticket_view_form").id, "form"
            )["arch"]
            for field, name in zip(("partner_id", "partner_name"), names, strict=True):
                node = re.search(rf'<field name="{field}"[^>]*>', arch).group()
                self.assertIn(f'string="{name}"', node)

    def test_words_oca_has_wrong_or_not_at_all(self):
        cancelled = self.env.ref("helpdesk_mgmt.helpdesk_ticket_stage_cancelled")
        cancelled.with_context(lang="nl_NL").name = "Geannulleerd"
        self.env.flush_all()
        hooks.correct_dutch(self.env)
        dutch = self.env(context={"lang": "nl_NL"})
        self.assertEqual(cancelled.with_env(dutch).name, "Geannuleerd")
        names = [n["name"] for n in dutch["helpdesk.ticket.team"].retrieve_dashboard()]
        self.assertEqual(names, ["Open vragen zonder team", "Open vragen"])
        labels = dutch["helpdesk.ticket"].fields_get(["partner_id", "partner_name"])
        self.assertEqual(labels["partner_id"]["string"], "Klant")
        self.assertEqual(labels["partner_name"]["string"], "Contactpersoon")
        view = self.env.ref("helpdesk_mgmt.helpdesk_ticket_view_search")
        arch = dutch["helpdesk.ticket"].get_view(view.id, "search")["arch"]
        self.assertEqual(arch.count('string="Niet toegewezen"'), 1)

    def test_shipped_records_speak_the_language_of_the_company(self):
        sla = self.env.ref("pan_helpdesk.sla_very_high_response")
        kept = self.env.ref("pan_helpdesk.sla_high_response")
        kept.name = "Our own name"
        canned = self.env.ref("pan_helpdesk.canned_thanks")
        self.env["res.users"].search([]).lang = "nl_NL"
        hooks.speak_own_language(self.env)
        self.assertEqual(sla.name, "Zeer hoog: reactie binnen 1 uur")
        self.assertEqual(kept.name, "Our own name")
        self.assertIn("Bedankt", canned.substitution)

    def test_dutch_that_comes_after_the_install(self):
        """Somebody without rights to set up the helpdesk picks the language."""
        sla = self.env.ref("pan_helpdesk.sla_very_high_response")
        cancelled = self.env.ref("helpdesk_mgmt.helpdesk_ticket_stage_cancelled")
        cancelled.with_context(lang="nl_NL").name = "Geannulleerd"
        everybody = self.env["res.users"].search([("share", "=", False)])
        user = new_test_user(self.env, "pan-dutch", groups="base.group_user")
        (everybody - user).write({"active": False})
        user.with_user(user).lang = "nl_NL"
        self.assertEqual(sla.name, "Zeer hoog: reactie binnen 1 uur")
        self.assertEqual(cancelled.with_context(lang="nl_NL").name, "Geannuleerd")

    def test_a_mail_somebody_rewrote_stays_theirs(self):
        template = self.env.ref("pan_helpdesk.mail_template_ticket_received")
        closed = self.env.ref("helpdesk_mgmt.closed_ticket_template")
        self.env.cr.execute(
            "UPDATE mail_template SET body_html = body_html - 'nl_NL',"
            " subject = subject - 'nl_NL' WHERE id IN %s",
            [(template.id, closed.id)],
        )
        self.env.invalidate_all()
        template.with_context(lang="en_US").body_html = "<p>Our own words</p>"
        own_texts.keep(self.env)
        speak_dutch(self.env)
        self.env.invalidate_all()
        in_dutch = template.with_context(lang="nl_NL")
        self.assertIn("Our own words", in_dutch.body_html)
        self.assertIn("We hebben je vraag", in_dutch.subject)
        self.assertIn("Hallo", closed.with_context(lang="nl_NL").body_html)


@tagged("post_install", "-at_install")
class TestPhoneTicket(HelpdeskCase):
    def test_ticket_without_description(self):
        """Somebody on the phone types a subject and saves."""
        ticket = self.env["helpdesk.ticket"].create(
            {"name": "Printer does not start", "team_id": self.team.id}
        )
        self.env.flush_all()
        self.assertFalse(ticket.description)
        field = self.env["helpdesk.ticket"].fields_get(["description"])
        self.assertFalse(field["description"]["required"])


@tagged("post_install", "-at_install")
class TestPortalClose(HelpdeskCase, HttpCase):
    def page(self, ticket, lang="en_US"):
        self.env.ref("base.user_admin").lang = lang
        url = f"{ticket.get_portal_url()}"
        return self.url_open(url, cookies={"frontend_lang": lang}).text

    def test_buttons_say_what_they_do(self):
        extra = self.stage_done.copy(
            {"name": "Sent back", "close_from_portal": True, "sequence": 9}
        )
        self.assertTrue(extra.closed)
        ticket = self.env["helpdesk.ticket"].create(
            {
                "name": "Printer",
                "partner_id": self.customer.id,
                "team_id": self.team.id,
            }
        )
        page = self.page(ticket)
        self.assertIn("My question is solved", page)
        self.assertIn("Withdraw my question", page)
        self.assertIn("Close as", page)
        self.assertIn("Sent back", page)
        self.assertIn("Withdraw your question?", page)
        # Solved closes at once, the other two ask first. The menu of a website has a
        # window of its own.
        page = page.split('id="wrap"')[1]
        self.assertEqual(page.count('data-bs-toggle="modal"'), 2)

    def test_closed_ticket_says_how_to_go_on(self):
        ticket = self.env["helpdesk.ticket"].create(
            {
                "name": "Printer",
                "partner_id": self.customer.id,
                "team_id": self.team.id,
            }
        )
        self.assertNotIn("Still something wrong?", self.page(ticket))
        ticket.stage_id = self.stage_done
        self.assertIn("Still something wrong?", self.page(ticket))
        self.team.autoupdate_ticket_stage = False
        self.assertNotIn("Still something wrong?", self.page(ticket))

    def test_buttons_in_dutch(self):
        speak_dutch(self.env)
        ticket = self.env["helpdesk.ticket"].create(
            {
                "name": "Printer",
                "partner_id": self.customer.id,
                "team_id": self.team.id,
            }
        )
        page = self.page(ticket, "nl_NL")
        for text in ("Mijn vraag is opgelost", "Mijn vraag intrekken", "Berichten"):
            self.assertIn(text, page)
        for text in ("Communication history", "Assignee", "Stage:", "Create Date"):
            self.assertNotIn(text, page)
