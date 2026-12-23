# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""What goes wrong on an ordinary day: people leave, mail comes in odd shapes, set-up
is deleted under a ticket. The scenarios are in docs/SCENARIOS.md."""

from datetime import datetime, timedelta
from itertools import count

from psycopg2 import IntegrityError

from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import Form
from odoo.tests.common import tagged
from odoo.tools import mute_logger

from .common import HelpdeskCase

MONDAY_9 = datetime(2026, 12, 7, 9, 0)
NUMBER = count()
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
        """The Support team is for every company, its ticket for the customer's."""
        company = self.env["res.company"].create({"name": "Second"})
        self.customer.company_id = company
        self.assertEqual(self.receive().company_id, company)
        self.team.company_id = self.env.company
        self.customer.company_id = company
        self.assertEqual(self.receive().company_id, self.env.company)

    def test_answer_on_a_merged_ticket(self):
        first, second = self.receive(), self.receive()
        rating = second.message_post(body="Rate us", message_type="notification")
        merge = self.env["helpdesk.ticket.merge"]
        merge.with_context(active_ids=(first | second).ids).create({}).merge_tickets()
        self.assertEqual(second.pan_merged_into_id, first)
        answer = self.receive(body="More", In_Reply_To=rating.message_id)
        self.assertEqual(answer, first)
        self.assertIn("More", first.message_ids[0].body)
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

    def test_warning_without_a_template(self):
        self.team.warning_inactive_mail_template_id = False
        self.assertFalse(self.run_at(8))
        self.assertEqual(self.ticket.stage_id, self.stage_awaiting)
