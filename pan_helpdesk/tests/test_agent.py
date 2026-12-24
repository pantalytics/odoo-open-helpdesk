# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from ast import literal_eval
from datetime import datetime

from lxml import etree

from odoo.exceptions import UserError, ValidationError
from odoo.tests import Form, new_test_user, tagged
from odoo.tools import mute_logger

from .common import HelpdeskCase

MONDAY_9 = datetime(2026, 12, 7, 9, 0)
COMMENT = {"message_type": "comment", "subtype_xmlid": "mail.mt_comment"}


@tagged("post_install", "-at_install")
class TestAgent(HelpdeskCase):
    """What an agent, a colleague and a customer do, with their own rights."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.bo = new_test_user(
            cls.env, "bo-agent", groups="helpdesk_mgmt.group_helpdesk_user"
        )
        cls.awaiting = cls.env.ref("helpdesk_mgmt.helpdesk_ticket_stage_awaiting")

    def names(self, ticket):
        return sorted(ticket.ticket_sla_ids.mapped("sla_id.hours"))

    def test_sla_follows_the_priority(self):
        ticket = self.open_ticket(MONDAY_9)
        self.assertEqual(self.names(ticket), [8, 24])
        ticket.with_user(self.bo).priority = "3"
        self.assertEqual(self.names(ticket), [1, 4])
        self.assertEqual(ticket.pan_sla_deadline, datetime(2026, 12, 7, 10, 0))

    def test_sla_goes_with_a_team_that_has_none(self):
        ticket = self.open_ticket(MONDAY_9)
        ticket.with_user(self.bo).team_id = self.team.copy(
            {"name": "No SLA", "use_sla": False, "alias_name": False}
        )
        self.assertFalse(ticket.ticket_sla_ids)

    def test_sla_of_another_company_does_not_count(self):
        other = self.env["res.company"].create({"name": "Elsewhere"})
        sla = self.env["helpdesk.sla"].create(
            {
                "name": "Theirs",
                "hours": 2,
                "stage_id": self.stage_done.id,
                "company_id": other.id,
            }
        )
        self.assertNotIn(sla, self.open_ticket(MONDAY_9).ticket_sla_ids.sla_id)

    def test_waiting_is_not_met(self):
        ticket = self.open_ticket(MONDAY_9)
        ticket.stage_id = self.awaiting
        self.assertEqual(ticket.pan_sla_status, "on_hold")
        Ticket = self.env["helpdesk.ticket"]
        self.assertIn(ticket, Ticket.search([("pan_sla_status", "=", "on_hold")]))
        self.assertNotIn(ticket, Ticket.search([("pan_sla_status", "=", "done")]))

    def test_customer_answers_and_it_is_back(self):
        kim = new_test_user(self.env, "kim-portal", groups="base.group_portal")
        for stage in (self.awaiting, self.stage_done):
            ticket = self.open_ticket(MONDAY_9, partner_id=kim.partner_id.id)
            ticket.stage_id = stage
            ticket.with_user(kim).message_post(body="Still broken.", **COMMENT)
            self.assertEqual(ticket.stage_id, self.stage_progress)

    def test_colleague_who_follows_may_answer(self):
        """They have no right to write the ticket, and it is still a response."""
        cas = new_test_user(self.env, "cas-colleague", groups="base.group_user")
        ticket = self.open_ticket(MONDAY_9)
        ticket.message_subscribe(cas.partner_id.ids)
        ticket.with_user(cas).message_post(body="It is on its way.", **COMMENT)
        self.assertTrue(ticket.pan_first_response_date)
        self.assertEqual(ticket.stage_id, self.stage_progress)

    def test_agent_merges(self):
        one, two = self.open_ticket(MONDAY_9), self.open_ticket(MONDAY_9)
        two.message_post(body="More about it.", **COMMENT)
        self.env["helpdesk.ticket.merge"].with_user(self.bo).with_context(
            active_model="helpdesk.ticket", active_ids=(one | two).ids
        ).create({"dst_ticket_id": one.id}).merge_tickets()
        self.assertFalse(two.active)
        self.assertIn("More about it.", " ".join(one.message_ids.mapped("body")))
        self.assertEqual(one.stage_id, self.stage_new, "a merge is not an answer")
        self.assertFalse(one.pan_first_response_date)

    def test_closed_too_late_asks_nobody(self):
        ticket = self.open_ticket(MONDAY_9, user_id=self.bo.id)
        self.env.flush_all()  # the deadlines, as saved on the day it came in
        with self.at(datetime(2026, 12, 14, 9, 0)):
            ticket.stage_id = self.stage_done
            self.env["helpdesk.ticket.sla"]._cron_pan_sla_check()
        self.assertTrue(all(ticket.ticket_sla_ids.mapped("pan_breach_notified")))
        self.assertFalse(ticket.activity_ids)

    def test_no_address_no_mail(self):
        ticket = self.open_ticket(MONDAY_9, partner_id=False)
        self.env.cr.precommit.run()
        self.assertFalse(
            self.env["mail.mail"].search(
                [("model", "=", "helpdesk.ticket"), ("res_id", "=", ticket.id)]
            )
        )

    def test_sla_needs_working_hours(self):
        with self.assertRaises(ValidationError):
            self.team.resource_calendar_id = False

    def test_late_priority_does_not_undo_the_answer(self):
        """Answered in time; a stricter SLA later on is not missed after the fact."""
        ticket = self.open_ticket(MONDAY_9)
        with self.at(datetime(2026, 12, 7, 9, 30)):
            ticket.with_user(self.bo).message_post(body="On it.", **COMMENT)
            self.env.flush_all()
        with self.at(datetime(2026, 12, 7, 12, 0)):
            ticket.with_user(self.bo).priority = "3"
            self.env.flush_all()
            response = ticket.ticket_sla_ids.filtered(lambda s: s.hours == 1)
            self.assertEqual(response.state, "accomplished")
            self.assertEqual(response.pan_reached_date, datetime(2026, 12, 7, 9, 30))
            self.assertEqual(ticket.pan_sla_status, "ok")

    def test_time_on_hold_stays_off_the_clock(self):
        ticket = self.open_ticket(MONDAY_9)
        with self.at(datetime(2026, 12, 7, 10, 0)):
            ticket.stage_id = self.awaiting
            self.env.flush_all()
        with self.at(datetime(2026, 12, 9, 10, 0)):
            ticket.with_user(self.bo).priority = "3"
            ticket.stage_id = self.stage_progress
            self.env.flush_all()
            self.assertEqual(ticket.pan_sla_deadline, datetime(2026, 12, 9, 14, 0))
            self.assertEqual(ticket.pan_sla_status, "ok")

    def reply_by_mail(self, ticket, sender, extra=""):
        first = ticket.message_ids[-1:]
        first.sudo().message_id = first.message_id or "<first@help.example.com>"
        raw = f"""From: {sender}
To: support@help.example.com
Subject: Re: [{ticket.number}]
Message-ID: <{ticket.id}-{len(ticket.message_ids)}-{sender}>
In-Reply-To: {first.message_id}
{extra}Content-Type: text/plain; charset=utf-8

Hello.
"""
        with mute_logger("odoo.addons.mail.models.mail_thread"):
            return self.env["mail.thread"].message_process(False, raw)

    def test_automatic_mail_reopens_nothing(self):
        for header in (
            "Auto-Submitted: auto-replied\n",
            "X-Autoreply: yes\n",
            "Precedence: auto_reply\n",
        ):
            ticket = self.open_ticket(MONDAY_9)
            ticket.stage_id = self.stage_done
            self.assertEqual(
                self.reply_by_mail(ticket, self.customer.email, header), ticket.id
            )
            self.assertEqual(ticket.stage_id, self.stage_done, header)
        self.reply_by_mail(ticket, self.customer.email, "Auto-Submitted: no\n")
        self.assertEqual(ticket.stage_id, self.stage_progress)

    def asked(self, ticket):
        return ticket.activity_ids.filtered(lambda a: "not open" in a.summary)

    def test_mail_of_a_forwarder_is_noticed(self):
        """It may be the customer: it opens nothing, but it does not go unseen."""
        for header in ("Precedence: bulk\n", "Auto-Submitted: auto-generated\n"):
            for stage in (self.stage_done, self.awaiting):
                ticket = self.open_ticket(MONDAY_9, user_id=self.bo.id)
                ticket.stage_id = stage
                self.reply_by_mail(ticket, self.customer.email, header)
                self.assertEqual(ticket.stage_id, stage)
                self.assertEqual(self.asked(ticket).user_id, self.bo, header)
                self.reply_by_mail(ticket, self.customer.email, header)
                self.assertEqual(len(self.asked(ticket)), 1, "asked once")
        unassigned = self.open_ticket(MONDAY_9)
        self.reply_by_mail(unassigned, self.customer.email, header)
        self.assertFalse(self.asked(unassigned), "an open ticket is looked at anyway")
        unassigned.stage_id = self.stage_done
        self.reply_by_mail(unassigned, self.customer.email, header)
        self.assertEqual(self.asked(unassigned).user_id, self.team.user_id)

    def test_forwarded_mail_with_nobody_to_ask(self):
        self.team.write({"user_id": False, "user_ids": False})
        ticket = self.open_ticket(MONDAY_9)
        ticket.stage_id = self.stage_done
        self.reply_by_mail(ticket, self.customer.email, "Precedence: bulk\n")
        self.assertEqual(ticket.stage_id, self.stage_progress)

    def test_out_of_office_asks_nobody(self):
        ticket = self.open_ticket(MONDAY_9, user_id=self.bo.id)
        ticket.stage_id = self.stage_done
        for header in (
            "Auto-Submitted: auto-replied\nPrecedence: bulk\n",
            "X-Autoreply: yes\nPrecedence: bulk\n",
        ):
            self.reply_by_mail(ticket, self.customer.email, header)
            self.assertEqual(ticket.stage_id, self.stage_done)
            self.assertFalse(self.asked(ticket), header)

    def test_colleague_of_the_customer_answers(self):
        """Through the portal and by mail: as good as the customer."""
        mill = self.env["res.partner"].create({"name": "Mill", "is_company": True})
        cas = new_test_user(self.env, "cas-portal", groups="base.group_portal")
        (self.customer | cas.partner_id).parent_id = mill
        for stage in (self.stage_done, self.awaiting):
            ticket = self.open_ticket(MONDAY_9, user_id=self.bo.id)
            ticket.stage_id = stage
            ticket.with_user(cas).message_post(body="Still broken.", **COMMENT)
            self.assertEqual(ticket.stage_id, self.stage_progress)
            ticket.stage_id = stage
            self.reply_by_mail(ticket, cas.partner_id.email)
            self.assertEqual(ticket.stage_id, self.stage_progress)
            self.assertFalse(self.asked(ticket))

    def test_somebody_else_answers_a_closed_ticket(self):
        ticket = self.open_ticket(MONDAY_9, user_id=self.bo.id)
        ticket.stage_id = self.stage_done
        self.reply_by_mail(ticket, "courier@elsewhere.example.com")
        self.assertEqual(ticket.stage_id, self.stage_done)
        self.assertEqual(self.asked(ticket).user_id, self.bo)
        ticket.activity_ids.unlink()
        ticket.with_user(self.bo).message_post(body="All good now.", **COMMENT)
        self.assertEqual(ticket.stage_id, self.stage_done)
        self.assertFalse(self.asked(ticket), "that is one of us")

    def test_employee_without_helpdesk_rights_answers_a_closed_ticket(self):
        emma = new_test_user(self.env, "emma-stock", groups="base.group_user")
        ticket = self.open_ticket(MONDAY_9, user_id=self.bo.id)
        ticket.stage_id = self.stage_done
        for _ in range(2):
            self.reply_by_mail(ticket, emma.email)
            self.assertEqual(ticket.message_ids[0].author_id, emma.partner_id)
            self.assertEqual(ticket.stage_id, self.stage_done)
            self.assertEqual(self.asked(ticket).user_id, self.bo)
            self.assertEqual(len(self.asked(ticket)), 1)
        ticket.activity_ids.unlink()
        self.reply_by_mail(ticket, self.bo.email)
        self.assertFalse(self.asked(ticket), "that is one of us")

    def test_mail_of_a_list_reopens_as_any_other(self):
        """A person wrote it, to an address that passes it on."""
        ticket = self.open_ticket(MONDAY_9)
        ticket.stage_id = self.stage_done
        self.reply_by_mail(ticket, self.customer.email, "Precedence: list\n")
        self.assertEqual(ticket.stage_id, self.stage_progress)

    def test_team_that_does_not_reopen_is_left_alone(self):
        self.team.autoupdate_ticket_stage = False
        ticket = self.open_ticket(MONDAY_9, user_id=self.bo.id)
        ticket.stage_id = self.stage_done
        self.reply_by_mail(ticket, "courier@elsewhere.example.com")
        self.assertFalse(self.asked(ticket))

    def test_rating_reopens_nothing(self):
        kim = new_test_user(self.env, "kim-portal", groups="base.group_portal")
        ticket = self.open_ticket(MONDAY_9, partner_id=kim.partner_id.id)
        ticket.stage_id = self.stage_done
        for user in (kim, self.env.ref("base.public_user")):
            token = ticket._rating_get_access_token()
            ticket.with_user(user).sudo().rating_apply(5, token=token, feedback="Good")
            self.assertEqual(ticket.stage_id, self.stage_done)
        self.assertEqual(ticket.rating_last_value, 5)

    def test_answer_by_mail_is_the_first_response(self):
        self.bo.email = "bo@help.example.com"
        ticket = self.open_ticket(MONDAY_9)
        self.reply_by_mail(ticket, self.bo.email, "Auto-Submitted: auto-replied\n")
        self.assertFalse(ticket.pan_first_response_date)
        self.reply_by_mail(ticket, self.bo.email)
        self.assertTrue(ticket.pan_first_response_date)
        self.assertEqual(ticket.stage_id, self.stage_progress)

    def test_customer_who_works_here_does_not_answer_himself(self):
        cas = new_test_user(self.env, "cas-colleague", groups="base.group_user")
        ticket = self.open_ticket(MONDAY_9, partner_id=cas.partner_id.id)
        ticket.with_user(cas).message_post(body="Any news?", **COMMENT)
        self.assertFalse(ticket.pan_first_response_date)
        self.assertEqual(ticket.stage_id, self.stage_new)

    def test_two_agents_take_the_same_ticket(self):
        """The second one looks at a screen from before the first one took it."""
        ticket = self.open_ticket(MONDAY_9)
        second = new_test_user(
            self.env, "second-agent", groups="helpdesk_mgmt.group_helpdesk_user"
        )
        self.team.user_ids |= second
        ticket.with_user(self.agent).assign_to_me()
        with self.assertRaisesRegex(UserError, self.agent.name):
            ticket.with_user(second).assign_to_me()
        self.assertEqual(ticket.user_id, self.agent)

    def test_picking_a_team_on_a_phone(self):
        """There the form shows cards, and a link on one leaves the ticket."""
        form = self.env.ref("helpdesk_mgmt.ticket_view_form")
        arch = etree.fromstring(
            self.env["helpdesk.ticket"].get_view(form.id, "form")["arch"]
        )
        [team] = arch.xpath("//field[@name='team_id']")
        context = literal_eval(team.get("context") or "{}")
        Team = self.env["helpdesk.ticket.team"].with_context(**context)
        cards = etree.fromstring(Team.get_view(view_type="kanban")["arch"])
        self.assertTrue(cards.xpath("//field[@name='name']"))
        self.assertFalse(cards.xpath("//a | //button"))

    def test_late_answer_stays_late(self):
        ticket = self.open_ticket(MONDAY_9)
        self.env.flush_all()
        with self.at(datetime(2026, 12, 8, 12, 0)):
            ticket.with_user(self.bo).message_post(body="Sorry.", **COMMENT)
            self.env.flush_all()
            ticket.with_user(self.bo).priority = "0"
            self.env.flush_all()
            late = ticket.ticket_sla_ids.filtered("pan_reached_date")
            self.assertEqual(late.state, "expired")
            self.assertEqual(ticket.pan_sla_status, "breached")
            self.assertEqual(self.names(ticket), [8, 40])

    def merge(self, agent, *tickets, **values):
        ids = [t.id for t in tickets]
        values = values or {"dst_ticket_id": ids[0]}
        return (
            self.env["helpdesk.ticket.merge"]
            .with_user(agent)
            .with_context(active_model="helpdesk.ticket", active_ids=ids)
            .create(values)
            .merge_tickets()
        )

    def test_merge_is_of_one_customer(self):
        mine = self.open_ticket(MONDAY_9)
        other = self.env["res.partner"].create(
            {"name": "Other", "email": "other@elsewhere.example.com"}
        )
        theirs = self.open_ticket(MONDAY_9, partner_id=other.id)
        stranger = self.open_ticket(
            MONDAY_9, partner_id=False, partner_email="new@elsewhere.example.com"
        )
        for second in (theirs, stranger):
            with self.assertRaises(UserError):
                self.merge(self.bo, mine, second)
            with self.assertRaises(UserError):
                self.merge(
                    self.bo, mine, second, create_new_ticket=True, dst_ticket_name="X"
                )
            self.assertTrue(second.active)
        colleague = self.customer.copy({"name": "Colleague"})
        (self.customer | colleague).parent_id = other
        self.merge(self.bo, mine, self.open_ticket(MONDAY_9, partner_id=colleague.id))

    def new_from(self, *tickets):
        action = self.merge(
            self.bo,
            *tickets,
            create_new_ticket=True,
            dst_ticket_name="Both",
            dst_helpdesk_team_id=self.team.id,
        )
        return self.env["helpdesk.ticket"].browse(action["res_id"])

    def who(self, ticket):
        return ticket.partner_id, ticket.partner_name, ticket.partner_email

    def test_company_is_no_contact_person(self):
        mill = self.env["res.partner"].create(
            {"name": "Mill", "is_company": True, "email": "info@mill.example.com"}
        )
        nobody = (mill, False, "info@mill.example.com")
        ticket = self.open_ticket(MONDAY_9, partner_id=mill.id)
        self.assertEqual(self.who(ticket), nobody)
        with Form(self.env["helpdesk.ticket"].with_user(self.bo)) as form:
            form.name = "By phone"
            form.partner_id = self.customer
            self.assertEqual(form.partner_name, "Ada Customer")
            form.partner_id = mill
            self.assertFalse(form.partner_name)
        self.assertEqual(self.who(form.record), nobody)
        for template in (
            "pan_helpdesk.mail_template_ticket_received",
            "helpdesk_mgmt.assignment_email_template",
            "helpdesk_mgmt.changed_stage_template",
            "helpdesk_mgmt.closed_ticket_template",
        ):
            mail = self.env.ref(template)._render_field("body_html", ticket.ids)
            self.assertRegex(mail[ticket.id], r"Hello\s+(<[^>]*>)?\s*Mill", template)
        # Who somebody typed stays, and so does a person who is the customer.
        named = self.open_ticket(MONDAY_9, partner_id=mill.id, partner_name="Bea")
        self.assertEqual(named.partner_name, "Bea")
        self.assertEqual(self.open_ticket(MONDAY_9).partner_name, "Ada Customer")

    def test_merge_into_a_new_ticket_keeps_the_customer(self):
        mill = self.env["res.partner"].create({"name": "Mill", "is_company": True})
        colleague = self.customer.copy({"name": "Bea", "email": "bea@mill.example.com"})
        (self.customer | colleague).parent_id = mill
        one = self.open_ticket(MONDAY_9)
        two = self.open_ticket(MONDAY_9, partner_id=colleague.id, priority="3")
        self.assertEqual(
            self.who(self.new_from(two, one)),
            (self.customer, "Ada Customer", "ada@customer.example.com"),
        )
        stranger = {
            "partner_id": False,
            "partner_name": "Noor New",
            "partner_email": "noor@new.example.com",
        }
        one, two = (self.open_ticket(MONDAY_9, **stranger) for _ in range(2))
        self.assertEqual(
            self.who(self.new_from(one, two)),
            (self.env["res.partner"], "Noor New", "noor@new.example.com"),
        )
        nameless = self.open_ticket(MONDAY_9, partner_id=False)
        known = self.open_ticket(MONDAY_9)
        self.assertEqual(self.new_from(nameless, known).partner_id, self.customer)

    def test_merge_of_a_name_without_an_address(self):
        """Only a name to go by: another name is another customer."""
        mine = self.open_ticket(MONDAY_9)
        nobody = {"partner_id": False, "partner_email": False}
        other = self.open_ticket(MONDAY_9, partner_name="Walter Walk-in", **nobody)
        with self.assertRaises(UserError) as refused:
            self.merge(self.bo, mine, other)
        for text in (mine.number, other.number, "Customer"):
            self.assertIn(text, str(refused.exception))
        self.assertTrue(other.active)
        another = self.open_ticket(MONDAY_9, partner_name="Wilma Walk-in", **nobody)
        with self.assertRaises(UserError):
            self.merge(self.bo, other, another)
        other.with_user(self.bo).partner_id = self.customer  # the way out it names
        self.merge(self.bo, mine, other)
        self.assertFalse(other.active)
        same = self.open_ticket(MONDAY_9, partner_name=" ada  CUSTOMER", **nobody)
        self.merge(self.bo, mine, same)
        self.assertFalse(same.active)
        again = self.open_ticket(MONDAY_9, partner_name="wilma walk-in", **nobody)
        self.merge(self.bo, another, again)
        self.assertFalse(again.active)

    def test_merge_mails_the_customer_once(self):
        one, two = self.open_ticket(MONDAY_9), self.open_ticket(MONDAY_9)
        (one | two).message_subscribe(self.customer.ids)
        said = self.env["mail.message"].search([], order="id desc", limit=1).id
        self.merge(self.bo, one, two)
        told = self.env["mail.message"].search(
            [("id", ">", said), ("notified_partner_ids", "in", self.customer.ids)]
        )
        self.assertEqual(len(told), 1)
        self.assertEqual(told.res_id, one.id)

    def test_agent_of_a_team_merges_too(self):
        tess = new_test_user(
            self.env, "tess-team", groups="helpdesk_mgmt.group_helpdesk_user_team"
        )
        self.team.user_ids |= tess
        one, two = self.open_ticket(MONDAY_9), self.open_ticket(MONDAY_9)
        self.merge(tess, one, two)
        self.assertFalse(two.active)

    def test_one_status_per_ticket(self):
        """A breached ticket that is also nearly late for another SLA is breached."""
        ticket = self.open_ticket(MONDAY_9)
        self.env.flush_all()
        response, solution = ticket.ticket_sla_ids.sorted("hours")
        with self.at(datetime(2026, 12, 9, 14, 0)):
            self.assertEqual(response._pan_status(datetime.now()), "breached")
            self.assertEqual(solution._pan_status(datetime.now()), "at_risk")
            found = [
                status
                for status in ("none", "ok", "at_risk", "breached", "on_hold", "done")
                if ticket.search(
                    [("pan_sla_status", "=", status), ("id", "=", ticket.id)]
                )
            ]
        self.assertEqual(found, ["breached"])

    def test_mail_for_a_colleague_goes_without_a_customer(self):
        """A stage's mail with its own address, on a ticket that has none."""
        template = self.env["mail.template"].create(
            {
                "name": "Tell the shop",
                "model_id": self.env["ir.model"]._get_id("helpdesk.ticket"),
                "use_default_to": False,
                "email_to": "shop@help.example.com",
                "subject": "Done",
                "body_html": "<p>Done.</p>",
            }
        )
        self.stage_done.mail_template_id = template
        ticket = self.open_ticket(MONDAY_9, partner_id=False)
        self.env.cr.precommit.run()
        ticket.stage_id = self.stage_done
        self.env.cr.precommit.run()
        self.assertIn("Done", ticket.message_ids.mapped("subject"))
