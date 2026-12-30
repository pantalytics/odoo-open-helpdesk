# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""What goes wrong on an ordinary day: people leave, mail comes in odd shapes, set-up
is deleted under a ticket. The scenarios are in docs/SCENARIOS.md."""

from datetime import datetime, timedelta
from itertools import count

from psycopg2 import IntegrityError

from odoo import Command
from odoo.exceptions import AccessError, UserError
from odoo.service.model import call_kw
from odoo.tests import Form
from odoo.tests.common import tagged
from odoo.tools import mute_logger

from ..hooks import keep_old_inactive_warnings
from ..models import helpdesk_close_inactive
from .common import HelpdeskCase

MONDAY_9 = datetime(2026, 12, 7, 9, 0)
NUMBER = count()
PROGRAM = [{"Precedence": "bulk"}, {"Auto_Submitted": "auto-generated"}]
COMMENT = {"message_type": "comment", "subtype_xmlid": "mail.mt_comment"}


class ChaosCase(HelpdeskCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.domain = cls.env["mail.alias.domain"].create({"name": "help.example.com"})
        cls.env.company.alias_domain_id = cls.domain
        cls.team.alias_id.alias_domain_id = cls.domain
        cls.stage_awaiting = cls.env.ref("helpdesk_mgmt.helpdesk_ticket_stage_awaiting")

    @classmethod
    def user(cls, login, group="helpdesk_mgmt.group_helpdesk_user", **values):
        return cls.env["res.users"].create(
            {
                "name": login.title(),
                "login": login,
                "email": f"{login}@ours.example.com",
                "group_ids": [Command.set(cls.env.ref(group).ids)],
                **values,
            }
        )

    def receive(self, body="Help.", **headers):
        head = {
            "From": "Ada Customer <ada@customer.example.com>",
            "To": "support@help.example.com",
            "Subject": "Printer on fire",
            "Message-ID": f"<chaos-{next(NUMBER)}@customer.example.com>",
            "Content-Type": "text/plain; charset=utf-8",
            **{key.replace("_", "-"): value for key, value in headers.items()},
        }
        raw = "".join(f"{key}: {value}\n" for key, value in head.items())
        with mute_logger("odoo.addons.mail.models.mail_thread"):
            res_id = self.env["mail.thread"].message_process(
                False, f"{raw}\n{body}\n".encode()
            )
        return self.env["helpdesk.ticket"].browse(res_id)

    def mails(self, ticket):
        self.env.cr.precommit.run()
        return self.env["mail.mail"].search(
            [("model", "=", ticket._name), ("res_id", "in", ticket.ids)]
        )


@tagged("post_install", "-at_install")
class TestMailChaos(ChaosCase):
    def test_odd_mails_are_tickets(self):
        for headers in (
            {"Subject": ""},
            {"Subject": "   "},
            {"Subject": "x" * 5000},
            {"Subject": "<img src=x onerror=alert(1)>"},
            {"Subject": "=?utf-8?B?8J+UpSDXqdec15XXnQ==?="},
            {"From": ""},
            {"From": "undisclosed"},
            {"From": '"<b>X</b>" <x@y.example.com>'},
            {"body": ""},
            {"Content-Type": 'application/pdf; name="scan.pdf"', "body": "%PDF-1.4"},
        ):
            ticket = self.receive(**headers)
            self.assertEqual(ticket.team_id, self.team, headers)
            self.assertTrue(ticket.name.strip(), headers)
            self.assertEqual(ticket.stage_id, self.stage_new, headers)

    def test_strange_attachments(self):
        body = (
            "--B\nContent-Type: text/plain\n\nhi\n"
            '--B\nContent-Disposition: attachment; filename="../../e<b>.exe"\n'
            "Content-Type: application/x-odd\n\nMZ\n"
            '--B\nContent-Disposition: attachment; filename="empty.bin"\n'
            "Content-Type: application/octet-stream\n\n\n"
            '--B\nContent-Disposition: attachment; filename="broken.png"\n'
            "Content-Type: image/png\nContent-Transfer-Encoding: base64\n\n!!!\n--B--"
        )
        ticket = self.receive(body, Content_Type="multipart/mixed; boundary=B")
        self.assertEqual(len(ticket.message_ids.attachment_ids), 3)

    def test_the_same_mail_twice_is_one_ticket(self):
        first = self.receive(Message_ID="<twice@customer.example.com>")
        self.assertFalse(self.receive(Message_ID="<twice@customer.example.com>"))
        self.assertTrue(first.exists())

    def test_flood_of_one_sender_stops(self):
        tickets = [self.receive() for _count in range(25)]
        self.assertEqual(len([t for t in tickets if t]), 20)

    def test_team_in_cc(self):
        colleague = self.user("agnes")
        ticket = self.receive(
            To="Someone <x@else.example.com>",
            Cc=f"support@help.example.com, {colleague.email}",
        )
        self.assertEqual(ticket.team_id, self.team)
        self.assertIn(colleague.partner_id, ticket.message_partner_ids)

    def test_acknowledgement_is_answered_to_the_team(self):
        """Without its headers an answer to the catchall is refused, to the team it is
        a new ticket."""
        ack = self.mails(self.receive())
        self.assertIn("support@help.example.com", ack.reply_to)

    def test_customer_of_another_company(self):
        """The Support team is for every company, its ticket for the customer's when
        a member works there. Who gets it can open it."""
        own, second = self.env.company, self.env["res.company"].create({"name": "2nd"})
        one, both = self.user("one"), self.user("both")
        self.team.write(
            {
                "user_id": one.id,
                "user_ids": [Command.set((one | both).ids)],
                "pan_assign_method": "balanced",
            }
        )
        self.customer.company_id = second
        ticket = self.receive()
        self.assertEqual((ticket.company_id, ticket.user_id), (own, one))
        self.assertTrue(ticket.with_user(one).read(["name"]))
        both.company_ids |= second
        ticket = self.receive()
        self.assertEqual((ticket.company_id, ticket.user_id), (second, both))
        agent = ticket.with_user(both).with_context(allowed_company_ids=second.ids)
        self.assertTrue(agent.read(["name"]))
        ticket.user_id = False  # the leader does not work for that company
        self.assertEqual(ticket._pan_who_acts(), both)
        self.team.company_id = own
        self.assertEqual(self.receive().company_id, own)

    def test_answer_on_an_archived_ticket(self):
        ticket = self.receive()
        mail = ticket.message_ids.filtered(lambda m: m.message_type == "email")
        ticket.active = False
        ticket.message_post(body="Old", author_id=self.agent.partner_id.id, **COMMENT)
        reply = {"In_Reply_To": mail.message_id}
        self.receive(Auto_Submitted="auto-replied", **reply)
        self.assertFalse(ticket.active)
        self.assertEqual(self.receive(body="Still burning", **reply), ticket)
        self.assertTrue(ticket.active)
        self.assertIn("Still burning", ticket.message_ids[0].body)

    def test_updating_a_ticket_asks_for_edit_rights(self):
        """An answer by mail does it, from the mail gateway."""
        portal = self.user("pat", "base.group_portal")
        employee = self.user("emma", "base.group_user")
        ticket = self.receive()
        ticket.message_subscribe((portal | employee).partner_id.ids)
        ticket.stage_id = self.stage_awaiting
        for user in portal | employee:
            tickets = ticket.with_user(user)
            self.assertTrue(tickets.has_access("read"))
            with self.assertRaises(AccessError):
                values = {"email_from": self.customer.email}
                call_kw(tickets, "message_update", [ticket.ids, values], {})
            self.assertEqual(ticket.stage_id, self.stage_awaiting)
        mail = ticket.message_ids.filtered(lambda m: m.message_type == "email")
        raw = (
            f"From: {self.customer.email}\nTo: support@help.example.com\n"
            f"Subject: Re\nMessage-ID: <gate@x.example.com>\n"
            f"In-Reply-To: {mail.message_id}\n\nBy the mail gateway\n"
        )
        gateway = self.env["mail.thread"].with_user(self.agent)
        call_kw(gateway, "message_process", [False, raw.encode()], {})
        self.assertIn("By the mail gateway", ticket.message_ids[0].body)
        self.assertEqual(ticket.stage_id, self.stage_progress)

    def test_answer_on_a_merged_ticket(self):
        first, second = self.receive(), self.receive()
        rating = second.message_post(body="Rate us", message_type="notification")
        merge = self.env["helpdesk.ticket.merge"]
        merge.with_context(active_ids=(first | second).ids).create({}).merge_tickets()
        self.assertEqual(second.pan_merged_into_id, first)
        answer = self.receive(body="More", In_Reply_To=rating.message_id)
        self.assertEqual(answer, first)
        self.assertIn("More", first.message_ids[0].body)
        form = Form(second)
        self.assertEqual(form.pan_merged_into_id, first)
        second.active = True
        self.assertEqual(self.receive(In_Reply_To=rating.message_id), second)

    def test_merge_needs_two(self):
        ticket = self.open_ticket(MONDAY_9)
        wizard = self.env["helpdesk.ticket.merge"].with_context(active_ids=ticket.ids)
        with self.assertRaises(UserError):
            wizard.create({}).merge_tickets()


@tagged("post_install", "-at_install")
class TestPeopleChaos(ChaosCase):
    def notified(self, ticket):
        return ticket.with_context(active_test=False).activity_ids.user_id

    def breach(self, ticket):
        with self.at(MONDAY_9 + timedelta(days=9)):
            self.env["helpdesk.ticket.sla"]._cron_pan_sla_check()

    def test_breach_of_somebody_who_left(self):
        left, leader = self.user("lena"), self.user("lou")
        self.team.write({"user_id": leader.id, "user_ids": [Command.link(left.id)]})
        ticket = self.open_ticket(MONDAY_9, user_id=left.id)
        left.active = False
        self.breach(ticket)
        self.assertEqual(self.notified(ticket), leader)

    def test_breach_with_nobody_but_a_member(self):
        member = self.user("mo")
        self.team.write({"user_id": False, "user_ids": [Command.set(member.ids)]})
        ticket = self.open_ticket(MONDAY_9)
        self.breach(ticket)
        self.assertEqual(self.notified(ticket), member)

    def test_message_on_a_closed_ticket_of_somebody_who_left(self):
        left, member = self.user("lena"), self.user("mo")
        self.team.write(
            {"user_id": left.id, "user_ids": [Command.set((left | member).ids)]}
        )
        ticket = self.receive()
        mail = ticket.message_ids.filtered(lambda m: m.message_type == "email")
        ticket.write({"user_id": left.id, "stage_id": self.stage_done.id})
        left.active = False
        self.receive(From="zed@else.example.com", In_Reply_To=mail.message_id)
        self.assertEqual(self.notified(ticket), member)

    def test_member_on_leave_is_skipped(self):
        away, here = self.user("ann"), self.user("ben")
        self.team.write(
            {
                "pan_assign_method": "round_robin",
                "user_ids": [Command.set((away | here).ids)],
            }
        )
        for user in away | here:
            resource = self.env["resource.resource"].create(
                {"name": user.name, "user_id": user.id}
            )
            if user == away:
                leave = self.env["resource.calendar.leaves"].create(
                    {
                        "name": "Skiing",
                        "resource_id": resource.id,
                        "date_from": MONDAY_9 - timedelta(days=1),
                        "date_to": MONDAY_9 + timedelta(days=1),
                    }
                )
        for _count in range(2):
            self.assertEqual(self.open_ticket(MONDAY_9).user_id, here)
        back = self.open_ticket(MONDAY_9 + timedelta(days=2))
        self.assertEqual(back.user_id, away)
        # Everybody away: somebody gets it all the same.
        leave.copy({"resource_id": here.resource_ids.id})
        self.assertTrue(self.open_ticket(MONDAY_9).user_id)

    def works(self, user, calendar=None):
        return self.env["resource.resource"].create(
            {
                "name": user.name,
                "user_id": user.id,
                "calendar_id": (calendar or self.calendar).id,
                "tz": "UTC",
            }
        )

    def test_leave_that_starts_when_the_team_opens(self):
        """In the weekend before it, and early on its first morning."""
        away, here = self.user("ann"), self.user("ben")
        self.team.write(
            {
                "pan_assign_method": "balanced",
                "user_ids": [Command.set((away | here).ids)],
            }
        )
        self.env["resource.calendar.leaves"].create(
            {
                "name": "Skiing",
                "resource_id": self.works(away).id,
                "date_from": MONDAY_9.replace(hour=8),
                "date_to": MONDAY_9 + timedelta(days=4),
            }
        )
        for when in (MONDAY_9 - timedelta(days=2), MONDAY_9.replace(hour=5)):
            self.assertEqual(self.open_ticket(when).user_id, here, when)
        friday = self.open_ticket(MONDAY_9 - timedelta(days=3))
        self.assertEqual(friday.user_id, away, "still here")

    def test_part_time_member(self):
        away, here = self.user("ann"), self.user("ben")
        self.team.write(
            {
                "pan_assign_method": "balanced",
                "user_ids": [Command.set((away | here).ids)],
            }
        )
        calendar = self.calendar.copy()
        calendar.attendance_ids.filtered(lambda a: a.dayofweek == "0").unlink()
        self.works(away, calendar)
        for _count in range(2):
            self.assertEqual(self.open_ticket(MONDAY_9).user_id, here)
        self.assertEqual(self.open_ticket(MONDAY_9 + timedelta(days=1)).user_id, away)
        self.works(here, calendar)
        self.assertTrue(self.open_ticket(MONDAY_9).user_id, "nobody works today")

    def test_team_changed_in_the_form(self):
        """The form empties the assignee when the team changes. Somebody who empties
        it and leaves the team as it is wants nobody."""
        member = self.user("mo")
        other = self.env["helpdesk.ticket.team"].create(
            {
                "name": "Second line",
                "pan_assign_method": "balanced",
                "user_ids": [Command.set(member.ids)],
            }
        )
        self.team.user_ids |= self.agent
        ticket = self.open_ticket(MONDAY_9, user_id=self.agent.id)
        with Form(ticket) as form:
            form.team_id = other
        self.assertEqual(ticket.user_id, member)
        with Form(ticket) as form:
            form.user_id = self.env["res.users"]
        self.assertFalse(ticket.user_id)

    def test_member_who_left_gets_nothing(self):
        left, here = self.user("lena"), self.user("mo")
        self.team.write(
            {
                "pan_assign_method": "balanced",
                "user_ids": [Command.set((left | here).ids)],
            }
        )
        left.active = False
        self.assertEqual(self.open_ticket(MONDAY_9).user_id, here)
        here.active = False
        self.assertFalse(self.open_ticket(MONDAY_9).user_id)

    def test_ticket_that_moves_is_handed_out(self):
        member = self.user("mo")
        other = self.env["helpdesk.ticket.team"].create(
            {
                "name": "Second line",
                "pan_assign_method": "balanced",
                "user_ids": [Command.set(member.ids)],
            }
        )
        ticket = self.open_ticket(MONDAY_9, user_id=self.agent.id)
        ticket.team_id = other
        self.assertEqual(ticket.user_id, member)
        ticket.user_id = False
        ticket.team_id = other  # it did not move
        self.assertFalse(ticket.user_id)


@tagged("post_install", "-at_install")
class TestSetupChaos(ChaosCase):
    def test_working_hours_without_hours(self):
        self.calendar.attendance_ids.unlink()
        ticket = self.receive()
        self.assertTrue(ticket.ticket_sla_ids)
        self.assertFalse(ticket.sla_expired)
        self.assertFalse(any(ticket.ticket_sla_ids.mapped("expired")))
        Form(ticket)
        ticket.stage_id = self.stage_done
        self.assertEqual(set(ticket.ticket_sla_ids.mapped("state")), {"accomplished"})

    def test_no_working_hours_at_all(self):
        """A ticket that loses its team, or goes to one without hours."""
        self.env.cr.execute(
            "UPDATE helpdesk_ticket_team SET resource_calendar_id = NULL WHERE id = %s",
            [self.team.id],
        )
        self.team.invalidate_recordset()
        ticket = self.receive()
        self.assertTrue(ticket.ticket_sla_ids)
        self.assertFalse(any(ticket.ticket_sla_ids.mapped("deadline")))
        ticket.stage_id = self.stage_awaiting
        self.assertIn("on_hold", ticket.ticket_sla_ids.mapped("state"))
        ticket.stage_id = self.stage_done
        self.assertEqual(set(ticket.ticket_sla_ids.mapped("state")), {"accomplished"})
        self.team.resource_calendar_id = self.calendar
        ticket = self.receive()
        ticket.write({"team_id": False, "stage_id": self.stage_progress.id})
        self.assertFalse(ticket.ticket_sla_ids)
        self.assertTrue(
            self.env["helpdesk.ticket"].create({"name": "None", "description": "x"})
        )

    def test_what_the_clock_needs_cannot_go(self):
        stage = self.env["helpdesk.ticket.stage"].create({"name": "Checked"})
        self.env["helpdesk.sla"].create({"name": "To check", "stage_id": stage.id})
        for record in (self.calendar, stage):
            with (
                self.assertRaises(IntegrityError),
                mute_logger("odoo.sql_db"),
                self.env.cr.savepoint(),
            ):
                record.unlink()

    def test_new_sla_has_time(self):
        with Form(self.env["helpdesk.sla"]) as form:
            form.name = "Quick"
            form.stage_id = self.stage_progress
        self.assertEqual(form.record.hours, 8)

    def test_open_again_is_not_closed(self):
        ticket = self.open_ticket(MONDAY_9)
        ticket.stage_id = self.stage_done
        self.assertTrue(ticket.closed_date)
        ticket.stage_id = self.stage_progress
        self.assertFalse(ticket.closed_date)

    def test_summer_time_and_a_holiday(self):
        """Friday 16:00 to Tuesday 16:00, over Easter Monday and the clock change."""
        self.calendar.tz = "Europe/Amsterdam"
        self.env["resource.calendar.leaves"].create(
            {
                "name": "Easter Monday",
                "calendar_id": self.calendar.id,
                "date_from": datetime(2027, 3, 28, 22, 0),
                "date_to": datetime(2027, 3, 29, 21, 59),
            }
        )
        ticket = self.open_ticket(datetime(2027, 3, 26, 15, 0))
        response = ticket.ticket_sla_ids.filtered(lambda s: s.hours == 8)
        # 1 hour on Friday, 7 on Tuesday from 8:00, which is then 6:00 UTC.
        self.assertEqual(response.deadline, datetime(2027, 3, 30, 13, 0))


@tagged("post_install", "-at_install")
class TestCloseInactive(ChaosCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.team.write(
            {
                "close_inactive_tickets": True,
                "ticket_stage_ids": [Command.set(cls.stage_awaiting.ids)],
                "closing_ticket_stage": cls.stage_done.id,
            }
        )

    def setUp(self):
        super().setUp()
        self.ticket = self.open_ticket(MONDAY_9)
        with self.at(MONDAY_9):
            self.ticket.stage_id = self.stage_awaiting
        self.env.cr.precommit.run()

    def run_at(self, days):
        before = self.mails(self.ticket)
        with self.at(MONDAY_9 + timedelta(days=days)):
            self.env["helpdesk.ticket.team"].close_team_inactive_tickets()
            return self.mails(self.ticket) - before

    def test_warned_once_then_closed_with_one_mail(self):
        self.assertFalse(self.run_at(6))
        self.assertEqual(len(self.run_at(9)), 1, "the job did not run on day 7")
        self.assertFalse(self.run_at(10))
        self.assertEqual(len(self.run_at(14)), 1)
        self.assertEqual(self.ticket.stage_id, self.stage_done)

    def test_customer_wrote_yesterday(self):
        self.team.autoupdate_ticket_stage = False
        with self.at(MONDAY_9 + timedelta(days=13)):
            self.env.cr._now = MONDAY_9 + timedelta(days=13)
            self.ticket.message_post(
                body="Still burning", author_id=self.customer.id, **COMMENT
            )
        self.assertFalse(self.run_at(14))
        self.assertEqual(self.ticket.stage_id, self.stage_awaiting)
        self.assertEqual(len(self.run_at(20)), 1, "a warning, counted from then")

    def test_one_that_fails_does_not_stop_the_others(self):
        other = self.open_ticket(MONDAY_9)
        with self.at(MONDAY_9):
            other.stage_id = self.stage_awaiting
        Team = self.env.registry["helpdesk.ticket.team"]
        close = Team._pan_close_inactive

        def fails(team, ticket):
            if ticket == self.ticket:
                raise ValueError("no")
            return close(team, ticket)

        self.patch(Team, "_pan_close_inactive", fails)
        self.run_at(7)
        with mute_logger("odoo.addons.pan_helpdesk.models.helpdesk_close_inactive"):
            self.run_at(15)
        self.assertEqual(other.stage_id, self.stage_done)
        self.assertEqual(self.ticket.stage_id, self.stage_awaiting)

    def test_job_that_dies_does_it_again(self):
        """All of it is one transaction, mails included: they leave the queue later."""
        with self.assertRaises(ZeroDivisionError), self.env.cr.savepoint():
            self.run_at(14)
            raise ZeroDivisionError
        self.env.invalidate_all()
        self.assertEqual(self.ticket.stage_id, self.stage_awaiting)
        self.assertEqual(len(self.run_at(14)), 1)

    def test_out_of_office_on_the_warning(self):
        """It is no news of the customer: the ticket closes all the same."""
        warning = self.run_at(7)
        with self.at(MONDAY_9 + timedelta(days=8)):
            self.env.cr._now = MONDAY_9 + timedelta(days=8)
            answered = self.receive(
                Auto_Submitted="auto-replied", In_Reply_To=warning.message_id
            )
        self.assertEqual(answered, self.ticket)
        self.run_at(14)
        self.assertEqual(self.ticket.stage_id, self.stage_done)

    def answer_warning(self, minutes, **headers):
        warning = self.run_at(7)
        moment = MONDAY_9 + timedelta(days=7, minutes=minutes)
        with self.at(moment):
            self.env.cr._now = moment
            self.receive(In_Reply_To=warning.message_id, **headers)
        self.run_at(14)

    def test_forwarder_on_the_warning(self):
        """What a customer wrote through a forwarder keeps the ticket open."""
        for number, headers in enumerate(PROGRAM):
            with self.subTest(headers), self.env.cr.savepoint() as savepoint:
                self.answer_warning(90 + number, **headers)
                self.assertEqual(self.ticket.stage_id, self.stage_awaiting)
                savepoint.rollback()
            self.env.invalidate_all()

    def test_answer_at_once_on_the_warning(self):
        """Nobody types that fast: an out-of-office that does not say it is one."""
        for number, headers in enumerate(PROGRAM):
            with self.subTest(headers), self.env.cr.savepoint() as savepoint:
                self.answer_warning(1 + number, **headers)
                self.assertEqual(self.ticket.stage_id, self.stage_done)
                savepoint.rollback()
            self.env.invalidate_all()

    def test_customer_writes_while_the_job_runs(self):
        """The rest of a long run looks again, also at what is gone by then."""
        gone, last = self.open_ticket(MONDAY_9), self.open_ticket(MONDAY_9)
        others = gone | last
        with self.at(MONDAY_9):
            others.stage_id = self.stage_awaiting
        first, second, third = self.env["helpdesk.ticket"].search(
            [("id", "in", (self.ticket | others).ids)]
        )
        self.patch(helpdesk_close_inactive, "BATCH", 1)
        Team = self.env.registry["helpdesk.ticket.team"]
        close = Team._pan_close_inactive

        def closes(team, ticket):
            self.env.cr._now = MONDAY_9 + timedelta(days=15)
            second.message_post(body="Still broken", message_type="comment")
            third.unlink()
            return close(team, ticket)

        self.run_at(7)
        self.patch(Team, "_pan_close_inactive", closes)
        self.run_at(15)
        self.assertEqual(first.stage_id, self.stage_done)
        self.assertEqual(second.stage_id, self.stage_awaiting)
        self.assertFalse(third.exists())

    def test_warned_before_the_upgrade(self):
        """The job did not write down whom it warned."""
        cron = self.env.ref(
            "helpdesk_ticket_close_inactive.ir_cron_close_inactive_tickets"
        )
        other = self.open_ticket(MONDAY_9)
        with self.at(MONDAY_9 + timedelta(days=1)):
            other.stage_id = self.stage_awaiting
        cron.lastcall = MONDAY_9 + timedelta(days=7, hours=2)
        keep_old_inactive_warnings(self.env)
        self.assertFalse(self.run_at(8))
        self.assertTrue(other.pan_inactive_warned_date, "its day came later")
        self.assertEqual(len(self.run_at(14)), 1)

    def test_switched_on_with_old_tickets(self):
        """They are warned first, and get as long after it as any other."""
        old = self.open_ticket(MONDAY_9 - timedelta(days=700))
        with self.at(MONDAY_9 - timedelta(days=700)):
            old.stage_id = self.stage_awaiting
        with self.at(MONDAY_9):
            self.env["helpdesk.ticket.team"].close_team_inactive_tickets()
        self.assertEqual(old.stage_id, self.stage_awaiting)
        warning = self.mails(old).filtered(lambda m: "7 day" in (m.body_html or ""))
        self.assertEqual(len(warning), 1)
        self.run_at(6)
        self.assertEqual(old.stage_id, self.stage_awaiting)
        self.run_at(7)
        self.assertEqual(old.stage_id, self.stage_done)

    def test_without_a_warning_it_closes_on_the_day(self):
        self.team.inactive_tickets_day_limit_warning = 0
        self.assertFalse(self.run_at(13))
        self.assertEqual(len(self.run_at(14)), 1)
        self.assertEqual(self.ticket.stage_id, self.stage_done)

    def test_no_stage_to_close_in(self):
        self.team.closing_ticket_stage = False
        self.assertFalse(self.run_at(8))
        self.assertFalse(self.run_at(15))
        self.assertEqual(self.ticket.stage_id, self.stage_awaiting)

    def test_large_backlog_takes_more_runs(self):
        """What a run did is kept, and the next one goes on with the rest."""
        others = self.env["helpdesk.ticket"]
        for _count in range(2):
            others |= self.open_ticket(MONDAY_9)
        with self.at(MONDAY_9):
            others.stage_id = self.stage_awaiting
        tickets = self.ticket | others
        self.run_at(7)
        warnings = self.mails(tickets)
        left = []

        def commit(cron, processed=0, *, remaining=None, deactivate=False):
            left.append(remaining if remaining is not None else left[-1] - processed)
            return 0  # no time left

        self.patch(self.env.registry["ir.cron"], "_commit_progress", commit)
        self.patch(helpdesk_close_inactive, "BATCH", 2)
        job = self.env["helpdesk.ticket.team"].with_context(ir_cron_progress_id=1)
        for closed in (2, 3):
            with self.at(MONDAY_9 + timedelta(days=15)):
                job.close_team_inactive_tickets()
            done = tickets.filtered(lambda t: t.stage_id == self.stage_done)
            self.assertEqual(len(done), closed)
        self.assertEqual(left, [3, 1, 1, 0])
        mails = (self.mails(tickets) - warnings).filtered(
            lambda m: "closed" in (m.subject or "")
        )
        self.assertEqual(len(mails), 3)
        self.assertEqual(set(mails.mapped("state")), {"outgoing"})

    def test_warning_without_a_template(self):
        self.team.warning_inactive_mail_template_id = False
        self.assertFalse(self.run_at(8))
        self.assertEqual(self.ticket.stage_id, self.stage_awaiting)
