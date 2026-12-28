# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from datetime import datetime

from lxml import etree

from odoo import Command
from odoo.exceptions import AccessError
from odoo.tests import new_test_user, tagged

from ..models.helpdesk_ticket import COLLEAGUE_FIELDS, ORDER_FIELDS
from .common import HelpdeskCase

MONDAY_9 = datetime(2026, 12, 7, 9, 0)
COMMENT = {"message_type": "comment", "subtype_xmlid": "mail.mt_comment"}
HELPDESK = "helpdesk_mgmt.group_helpdesk_"
# What a customer has no business with on their own ticket.
INTERNAL_FIELDS = [
    "notes",
    "properties",
    "ticket_sla_ids",
    "sla_ids",
    "sla_expired",
    "sla_deadline",
    "pan_sla_deadline",
    "pan_first_response_date",
]


@tagged("post_install", "-at_install")
class TestAccess(HelpdeskCase):
    """Who reads what, over RPC too: every kind of user on every model."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.elsewhere = cls.env["res.company"].create({"name": "Elsewhere"})

        def user(login, group, **values):
            return new_test_user(cls.env, login, groups=group, **values)

        cls.kim = user("kim-customer", "base.group_portal")
        cls.emma = user("emma-employee", "base.group_user")
        cls.olly = user("olly-own", HELPDESK + "user_own")
        cls.tess = user("tess-team", HELPDESK + "user_team")
        cls.bo = user("bo-all", HELPDESK + "user")
        cls.mona = user("mona-manager", HELPDESK + "manager")
        cls.otto = user(
            "otto-elsewhere",
            HELPDESK + "manager",
            company_id=cls.elsewhere.id,
            company_ids=[Command.set(cls.elsewhere.ids)],
        )
        cls.public = cls.env.ref("base.public_user")
        cls.agents = cls.olly | cls.tess | cls.bo | cls.mona | cls.otto
        cls.outsiders = cls.kim | cls.emma | cls.public
        cls.team.user_ids |= cls.tess
        hidden = {"pan_portal_visible": False, "alias_name": False}
        cls.inside = cls.team.copy({"name": "Inside", **hidden})
        cls.inside.user_ids = False
        theirs = cls.team.copy(
            {"name": "Theirs", "company_id": cls.elsewhere.id, "alias_name": False}
        )
        cls.env["helpdesk.sla"].create(
            [
                {"name": "All teams", "hours": 9, "stage_id": cls.stage_done.id},
                {"name": "Answer", "hours": 9, "stage_id": cls.stage_progress.id},
            ]
        )
        make = cls.env["helpdesk.ticket"].create
        base = {"name": "Oven", "description": "<p>Cold.</p>", "team_id": cls.team.id}
        cls.of_kim = make(
            {**base, "partner_id": cls.kim.partner_id.id, "notes": "<p>Pays late</p>"}
        )
        cls.of_olly = make({**base, "team_id": cls.inside.id, "user_id": False})
        cls.of_olly.team_id.user_ids |= cls.olly
        cls.of_olly.user_id = cls.olly
        cls.of_nobody = make({**base, "team_id": cls.inside.id})
        cls.of_theirs = make({**base, "team_id": theirs.id})
        cls.tickets = cls.of_kim | cls.of_olly | cls.of_nobody | cls.of_theirs
        cls.env.flush_all()

    def as_user(self, model, user):
        self.env.invalidate_all()
        return self.env[model].with_user(user)

    def lines(self, user):
        """What a call from outside gets, in each of the ways to ask."""
        Line = self.as_user("helpdesk.ticket.sla", user)
        mine = [("ticket_id", "in", self.tickets.ids)]
        found = {row["id"] for row in Line.search_read(mine, ["name", "deadline"])}
        groups = Line.formatted_read_group(mine, ["ticket_id"], ["__count"])
        self.assertEqual(sum(g["__count"] for g in groups), len(found))
        self.assertEqual(Line.search_count(mine), len(found))
        return self.env["helpdesk.ticket.sla"].browse(found)

    def test_sla_lines_are_not_for_outsiders(self):
        self.assertTrue(self.of_kim.ticket_sla_ids)
        self.of_kim.message_subscribe(self.emma.partner_id.ids)
        for user in self.kim | self.emma:
            self.assertFalse(self.lines(user), user.login)
            line = self.of_kim.ticket_sla_ids[:1].with_user(user)
            self.assertFalse(line.has_access("read"), user.login)
        with self.assertRaises(AccessError):
            self.lines(self.public)

    def test_sla_lines_go_with_the_ticket(self):
        expected = {
            self.olly: self.of_olly | self.of_nobody,
            self.tess: self.of_kim,
            self.bo: self.tickets - self.of_theirs,
            self.mona: self.tickets - self.of_theirs,
            self.otto: self.of_theirs,
        }
        for user, tickets in expected.items():
            seen = self.as_user("helpdesk.ticket", user).search(
                [("id", "in", self.tickets.ids)]
            )
            self.assertEqual(set(seen.ids), set(tickets.ids), user.login)
            self.assertEqual(self.lines(user).ticket_id, tickets, user.login)
            lines = self.tickets.ticket_sla_ids
            readable = lines.with_user(user)._filtered_access("read")
            self.assertEqual(readable.sudo().ticket_id, tickets, user.login)
            for line in lines:
                self.env.invalidate_all()
                allowed = line.with_user(user).has_access("read")
                self.assertEqual(allowed, line.ticket_id in tickets, user.login)

    def test_sla_policies_are_for_the_helpdesk(self):
        for user in self.kim | self.emma:
            self.assertFalse(self.as_user("helpdesk.sla", user).search([]))
        for user in self.agents:
            self.assertTrue(self.as_user("helpdesk.sla", user).search([]))

    def test_sla_report_is_of_the_own_company(self):
        for user in self.mona | self.otto:
            seen = self.as_user("helpdesk.sla.report", user).search([])
            companies = seen.sudo().ticket_id.company_id
            self.assertEqual(companies, user.company_id, user.login)

    def test_customer_does_not_read_our_side_of_the_ticket(self):
        ticket = self.as_user("helpdesk.ticket", self.kim).browse(self.of_kim.id)
        self.assertEqual(ticket.read(["name"])[0]["name"], "Oven")
        for name in INTERNAL_FIELDS:
            with self.assertRaises(AccessError, msg=name):
                ticket.read([name])
        self.assertEqual(ticket.read(["pan_sla_status"])[0]["pan_sla_status"], "none")
        with self.assertRaises(AccessError):
            ticket.search([("pan_sla_status", "=", "ok")])
        for user in self.tess | self.mona:
            status = self.of_kim.with_user(user).pan_sla_status
            self.assertNotEqual(status, "none")
            ticket = self.as_user("helpdesk.ticket", user).browse(self.of_kim.id)
            self.assertIn("Pays late", ticket.read(INTERNAL_FIELDS)[0]["notes"])

    def test_merged_into_is_written_by_a_merge_only(self):
        """The portal opens the other ticket for whoever may open this one."""
        mine = self.of_kim.copy({"user_id": self.olly.id})
        with self.assertRaises(AccessError):
            mine.with_user(self.olly).pan_merged_into_id = self.of_nobody
        for context, values in (
            ({}, {"pan_merged_into_id": self.of_nobody.id}),
            ({"default_pan_merged_into_id": self.of_nobody.id}, {}),
        ):
            with self.assertRaises(AccessError):
                self.env["helpdesk.ticket"].with_user(self.bo).with_context(
                    **context
                ).create({"name": "x", "team_id": self.team.id, **values})
        self.assertFalse(mine.pan_merged_into_id)

    def test_fields_of_other_oca_modules(self):
        """Checked where such a module is installed, as with the bridges in CI."""
        Ticket = self.env["helpdesk.ticket"]
        for name in COLLEAGUE_FIELDS | ORDER_FIELDS:
            field = Ticket._fields.get(name)
            if not field:
                continue
            with self.assertRaises(AccessError, msg=name):
                self.of_kim.with_user(self.kim).read([name])
            agent = self.of_kim.with_user(self.bo)
            self.assertEqual(
                agent._has_field_access(field, "read"), name not in ORDER_FIELDS, name
            )
        self.assertTrue(self.of_kim.with_user(self.bo).read())

    def test_colleague_who_follows_opens_the_ticket(self):
        """No helpdesk rights, a mail with a link: the form opens, without SLAs."""
        self.of_kim.message_subscribe(self.emma.partner_id.ids)
        Ticket = self.as_user("helpdesk.ticket", self.emma)
        # As the browser does: ["models"] also names what the form hides from Emma.
        form = etree.fromstring(Ticket.get_view(view_type="form")["arch"])
        shown = form.xpath("//field[not(ancestor::field)]/@name")
        spec = {name: {} for name in {*shown, "ticket_sla_ids"}}
        row = Ticket.browse(self.of_kim.id).web_read(spec)[0]
        self.assertEqual(row["name"], "Oven")
        self.assertFalse(row["ticket_sla_ids"])

    def test_file_of_an_internal_note(self):
        """Customers read no files over RPC; the page gives them theirs."""
        note = self.of_kim.with_user(self.bo).message_post(
            body="See the file.",
            subtype_xmlid="mail.mt_note",
            attachments=[("margin.txt", b"text")],
        )
        for user in self.kim | self.public:
            File = note.attachment_ids.with_user(user)
            self.assertFalse(File.has_access("read"))
        self.assertTrue(note.attachment_ids.with_user(self.bo).has_access("read"))

    def test_ratings_go_with_the_ticket(self):
        for ticket in self.of_kim | self.of_olly:
            token = ticket._rating_get_access_token()
            ticket.rating_apply(1, token=token, feedback=f"Bad {ticket.id}")
        expected = {
            self.emma: self.tickets.browse(),
            self.olly: self.of_olly,
            self.tess: self.of_kim,
            self.bo: self.of_kim | self.of_olly,
            self.otto: self.tickets.browse(),
        }
        ours = (self.of_kim | self.of_olly).ids  # and not those of demo data
        mine = [("res_model", "=", "helpdesk.ticket"), ("res_id", "in", ours)]
        ratings = self.env["rating.rating"].search(mine)
        self.assertEqual(len(ratings), 2)
        for user, tickets in expected.items():
            seen = self.as_user("rating.rating", user).search(mine)
            self.assertEqual(set(seen.mapped("res_id")), set(tickets.ids), user.login)
            readable = ratings.with_user(user)._filtered_access("read")
            self.assertEqual(set(readable.ids), set(seen.ids), user.login)

    def test_customer_sees_only_teams_of_the_portal(self):
        seen = self.as_user("helpdesk.ticket.team", self.kim).search([])
        self.assertIn(self.team, seen)
        self.assertNotIn(self.inside, seen)

    def test_nobody_without_rights_writes(self):
        """Any model of the helpdesk, whatever the lists of rights say."""
        models = [
            "helpdesk.ticket.stage",
            "helpdesk.ticket.team",
            "helpdesk.ticket.category",
            "helpdesk.ticket.channel",
            "helpdesk.ticket.tag",
            "helpdesk.ticket",
            "helpdesk.ticket.sla",
            "helpdesk.sla",
            "helpdesk.sla.report",
            "pan.helpdesk.ticket.report",
        ]
        for model in models:
            record = self.env[model].search([], limit=1)
            for user in self.outsiders:
                for operation in ("write", "create", "unlink"):
                    self.assertFalse(
                        record.with_user(user).has_access(operation),
                        f"{user.login} {operation} {model}",
                    )
        for user in self.outsiders:
            for model in ("helpdesk.ticket.merge", "helpdesk.ticket.duplicate.wizard"):
                Wizard = self.env[model].with_user(user)
                self.assertFalse(Wizard.has_access("read"), f"{user.login} {model}")

    def test_suggested_reply_is_for_who_may_answer(self):
        with self.assertRaises(AccessError):
            self.of_kim.with_user(self.kim).pan_action_suggest_reply()
        self.assertFalse(self.of_kim.with_user(self.bo).pan_action_suggest_reply())

    def test_handing_over_a_ticket(self):
        """Out of sight afterwards, and its SLAs follow all the same."""
        self.of_olly.with_user(self.olly).write(
            {"user_id": self.bo.id, "stage_id": self.stage_progress.id}
        )
        response = self.of_olly.ticket_sla_ids.filtered(
            lambda s: s.expected_stage_id == self.stage_progress
        )
        self.assertTrue(response.pan_reached_date)
        self.assertEqual(response.state, "accomplished")

    def test_handing_over_in_the_form(self):
        """The form reads the ticket after it saved it. That must not undo the save
        when it went out of sight."""
        self.of_kim.write({"user_id": False, "partner_id": False})
        self.of_kim.message_unsubscribe(self.of_kim.message_partner_ids.ids)
        mine = self.of_kim.with_user(self.tess)
        asked = {
            "name": {},
            "team_id": {"fields": {"display_name": {}, "alias_id": {}}},
        }
        [saved] = mine.web_save({"team_id": self.inside.id}, asked)
        self.assertEqual(saved["name"], "Oven")
        self.assertEqual(
            saved["team_id"], {"id": self.inside.id, "display_name": "Inside"}
        )
        self.assertEqual(self.of_kim.team_id, self.inside)
        self.assertFalse(mine.has_access("read"))
        with self.assertRaises(AccessError):  # it is somebody else's now
            mine.web_save({"name": "Again"}, {"name": {}})

    def test_answer_to_somebody_who_is_no_contact_yet(self):
        """An agent without the right to make contacts. Nobody else is made."""
        ticket = self.of_kim
        ticket.write(
            {
                "partner_id": False,
                "partner_name": "Lena Caller",
                "partner_email": "lena@caller.example.com",
            }
        )
        emails = ["lena@caller.example.com", "typed@else.example.com"]
        for user, made in ((self.kim, False), (self.emma, False), (self.tess, True)):
            found = ticket.with_user(user)._partner_find_from_emails_single(
                emails, no_create=True
            )
            self.assertEqual(found.sudo().mapped("name"), ["Lena Caller"] * made)
        self.assertEqual(ticket.partner_id, found)
        self.assertEqual(found.email, "lena@caller.example.com")

    def test_moving_a_ticket_to_a_team_of_others(self):
        self.of_kim.with_user(self.tess).team_id = self.inside
        self.assertEqual(self.of_kim.team_id, self.inside)
        names = self.of_kim.ticket_sla_ids.sla_id.mapped("name")
        self.assertEqual(sorted(names), ["All teams", "Answer"])
