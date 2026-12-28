# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Set-up that changes while tickets are open, and tickets that go on in another."""

from datetime import datetime, timedelta

from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import HelpdeskCase

MONDAY_9 = datetime(2026, 12, 7, 9, 0)
MONDAY_11 = datetime(2026, 12, 7, 11, 0)


@tagged("post_install", "-at_install")
class TestPolicyChanges(HelpdeskCase):
    def line(self, ticket, stage):
        return ticket.ticket_sla_ids.filtered(lambda s: s.expected_stage_id == stage)

    def test_open_tickets_follow_the_hours(self):
        """Very high: 4 hours to a solution."""
        tickets = [self.open_ticket(MONDAY_9, priority="3") for _n in range(3)]
        running, met, missed = [self.line(t, self.stage_done) for t in tickets]
        with self.at(MONDAY_11):
            met.ticket_id.stage_id = self.stage_done
        self.assertEqual(met.state, "accomplished")
        before = missed.deadline
        self.assertEqual(before, MONDAY_9 + timedelta(hours=4))
        missed.state = "expired"
        running.pan_warned = True
        with self.at(MONDAY_11):
            running.sla_id.write({"hours": 6, "pan_minutes": 30})
            self.env.flush_all()
        self.assertEqual(running.deadline, datetime(2026, 12, 7, 15, 30))
        self.assertEqual(running.ticket_id.pan_sla_deadline.hour, 10, "the response")
        self.assertFalse(running.pan_warned, "a warning for the new deadline")
        self.assertEqual((met.state, met.deadline), ("accomplished", before))
        self.assertEqual((missed.state, missed.deadline), ("expired", before))

    def test_missed_before_the_job_saw_it(self):
        line = self.line(self.open_ticket(MONDAY_9, priority="3"), self.stage_done)
        before = line.deadline
        with self.at(before + timedelta(minutes=2)):
            line.sla_id.hours = 8
            self.env.flush_all()
        self.assertEqual((line.state, line.deadline), ("expired", before))
        self.assertFalse(line.pan_breach_notified, "the job tells it")

    def test_filter_that_no_longer_works(self):
        sla = self.line(self.open_ticket(MONDAY_9), self.stage_done).sla_id
        sla.domain = "[('x_gone', '=', 1)]"
        logger = "odoo.addons.pan_helpdesk.models.helpdesk_sla"
        with self.assertLogs(logger, "WARNING"):
            tickets = self.open_ticket(MONDAY_9) | self.open_ticket(MONDAY_9)
        self.assertNotIn(sla, tickets.ticket_sla_ids.sla_id)
        self.assertTrue(tickets[0].ticket_sla_ids, "the others count")
        tickets[0].priority = "3"
        self.assertEqual(len(sla.activity_ids), 1)
        self.assertTrue(
            sla.activity_ids.user_id.has_group("helpdesk_mgmt.group_helpdesk_manager")
        )
        for filter_, works in (("[('name'", False), ("[('name', '=', 'x')]", True)):
            sla.domain = filter_
            self.open_ticket(MONDAY_9)
            self.assertEqual(sla.pan_filter_told, not works)

    def merge(self, *tickets, **values):
        ids = [ticket.id for ticket in tickets]
        Wizard = self.env["helpdesk.ticket.merge"].with_context(active_ids=ids)
        wizard = Wizard.create({"ticket_ids": [Command.set(ids)], **values})
        with self.at(MONDAY_11):
            self.env.cr._now = MONDAY_11
            action = wizard.merge_tickets()
        return self.env["helpdesk.ticket"].browse(action["res_id"])

    def merge_into_a_new_one(self, *tickets):
        return self.merge(
            *tickets,
            create_new_ticket=True,
            dst_ticket_name="Both",
            dst_helpdesk_team_id=self.team.id,
        )

    def test_merged_crosswise(self):
        """From a list that was open before a colleague merged them the other way."""
        one, two = (self.open_ticket(MONDAY_9) for _ in range(2))

        def merge(kept):
            self.env["helpdesk.ticket.merge"].with_context(
                active_ids=(one | two).ids
            ).create(
                {"ticket_ids": [(6, 0, (one | two).ids)], "dst_ticket_id": kept.id}
            ).merge_tickets()

        merge(one)
        with self.assertRaisesRegex(UserError, "Already merged"):
            merge(two)
        self.assertTrue(one.active)

    def test_late_ticket_merged_into_a_new_one(self):
        """Very high asks for an answer in 1 hour, and it is 2 hours later."""
        late = self.open_ticket(MONDAY_9, priority="3")
        new = self.merge_into_a_new_one(late, self.open_ticket(MONDAY_11))
        self.assertEqual(new.priority, "3")
        response = self.line(new, self.stage_progress)
        self.assertEqual(response.state, "expired")
        self.assertEqual(response.deadline, MONDAY_9 + timedelta(hours=1))
        self.assertEqual(new.pan_sla_status, "breached")
        with self.at(MONDAY_11):
            self.env["helpdesk.ticket.sla"]._cron_pan_sla_check()
        self.assertTrue(response.pan_breach_notified)

    def test_waiting_time_goes_along(self):
        ticket = self.open_ticket(MONDAY_9, priority="2")
        new = self.merge_into_a_new_one(
            ticket, self.open_ticket(MONDAY_11, priority="2")
        )
        solved = self.line(new, self.stage_done)
        self.assertEqual(solved.state, "in_progress")
        self.assertEqual(solved.deadline, MONDAY_9 + timedelta(hours=8))

    def test_late_ticket_merged_into_one_that_is_there(self):
        fresh = self.open_ticket(MONDAY_11)
        late = self.open_ticket(MONDAY_9, priority="3")
        self.merge(fresh, late, dst_ticket_id=fresh.id)
        self.assertEqual(self.line(fresh, self.stage_progress).state, "expired")
        closed = self.open_ticket(MONDAY_9, priority="3")
        with self.at(MONDAY_11):
            closed.stage_id = self.stage_done
        other = self.open_ticket(MONDAY_11)
        self.merge(other, closed, dst_ticket_id=other.id)
        self.assertEqual(self.line(other, self.stage_progress).state, "in_progress")
