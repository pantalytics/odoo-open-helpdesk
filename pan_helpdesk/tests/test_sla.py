# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from datetime import datetime

from odoo import Command
from odoo.tests.common import tagged

from .common import HelpdeskCase

FRIDAY_16 = datetime(2026, 12, 11, 16, 0)
SATURDAY_18 = datetime(2026, 12, 12, 18, 0)


@tagged("post_install", "-at_install")
class TestSla(HelpdeskCase):
    def setUp(self):
        super().setUp()
        self.ticket = self.open_ticket(FRIDAY_16, priority="3", user_id=self.agent.id)
        self.response = self.ticket.ticket_sla_ids.filtered(
            lambda s: s.sla_id.hours == 1
        )
        self.resolution = self.ticket.ticket_sla_ids.filtered(
            lambda s: s.sla_id.hours == 4
        )

    def cron(self, when):
        with self.at(when):
            self.env["helpdesk.ticket.sla"]._cron_pan_sla_check()
            self.env.invalidate_all()
            return self.ticket.pan_sla_status

    def activities(self, text):
        return self.ticket.activity_ids.filtered(lambda a: text in (a.summary or ""))

    def test_deadlines_follow_working_hours(self):
        # Very high: respond in 1, resolve in 4 working hours. Friday 16:00
        # leaves one hour that day; the rest is Monday morning.
        self.assertEqual(self.response.deadline, datetime(2026, 12, 11, 17, 0))
        self.assertEqual(self.resolution.deadline, datetime(2026, 12, 14, 11, 0))
        # Warnings at 80%, also on working hours: never in the weekend.
        self.assertEqual(self.response.pan_warning_date, datetime(2026, 12, 11, 16, 48))
        self.assertEqual(
            self.resolution.pan_warning_date, datetime(2026, 12, 14, 10, 12)
        )
        self.assertEqual(self.ticket.pan_sla_deadline, datetime(2026, 12, 11, 17, 0))

    def test_warning_then_breach(self):
        self.assertEqual(self.cron(datetime(2026, 12, 11, 16, 30)), "ok")
        self.assertFalse(self.activities("SLA"))

        self.assertEqual(self.cron(datetime(2026, 12, 11, 16, 50)), "at_risk")
        self.assertTrue(self.response.pan_warned)
        self.assertEqual(len(self.activities("SLA at risk")), 1)
        self.assertEqual(self.activities("SLA at risk").user_id, self.agent)
        # Once is enough.
        self.cron(datetime(2026, 12, 11, 16, 55))
        self.assertEqual(len(self.activities("SLA at risk")), 1)
        with self.at(datetime(2026, 12, 11, 16, 50)):
            self.assertIn(
                self.ticket,
                self.env["helpdesk.ticket"].search(
                    [("pan_sla_status", "=", "at_risk")]
                ),
            )

        self.assertEqual(self.cron(datetime(2026, 12, 11, 17, 30)), "breached")
        self.assertEqual(self.response.state, "expired")
        self.assertEqual(self.resolution.state, "in_progress")
        self.assertEqual(len(self.activities("SLA breached")), 1)
        note = self.ticket.message_ids[0].body
        self.assertIn("SLA breached", note)
        self.assertNotIn(
            "2026-12-11 17:00:00", note, "a date people read, not a UTC dump"
        )
        with self.at(datetime(2026, 12, 11, 17, 30)):
            breached = self.env["helpdesk.ticket"].search(
                [("pan_sla_status", "=", "breached")]
            )
        self.assertIn(self.ticket, breached)

        # Monday after 11:00 the resolution SLA goes too, and says so once.
        self.cron(datetime(2026, 12, 14, 12, 0))
        self.assertEqual(self.resolution.state, "expired")
        self.assertEqual(len(self.activities("SLA breached")), 2)
        self.cron(datetime(2026, 12, 14, 12, 30))
        self.assertEqual(len(self.activities("SLA breached")), 2)

    def test_answered_in_time_is_met(self):
        with self.at(datetime(2026, 12, 11, 16, 40)):
            self.ticket.with_user(self.agent).message_post(
                body="On it.", message_type="comment", subtype_xmlid="mail.mt_comment"
            )
        self.assertEqual(self.response.state, "accomplished")
        self.cron(datetime(2026, 12, 11, 17, 30))
        self.assertEqual(self.response.state, "accomplished")
        self.assertFalse(self.activities("SLA breached"))
        with self.at(datetime(2026, 12, 14, 9, 0)):
            self.ticket.stage_id = self.stage_done
        self.assertEqual(self.resolution.state, "accomplished")
        self.assertEqual(self.cron(datetime(2026, 12, 14, 12, 0)), "done")

    def test_answered_late_leaves_the_next_deadline(self):
        # Friday 17:00 passes without an answer: that SLA stays breached, but the
        # queue then shows what is still to do, not a deadline nobody can meet.
        self.cron(datetime(2026, 12, 11, 17, 30))
        monday = datetime(2026, 12, 14, 9, 0)
        with self.at(monday):
            self.ticket.stage_id = self.stage_progress
        self.assertEqual(self.response.state, "expired")
        self.assertEqual(self.response.pan_reached_date, monday)
        self.assertFalse(self.resolution.pan_reached_date)
        self.assertEqual(self.ticket.pan_sla_deadline, self.resolution.deadline)

    def test_minutes_count(self):
        sla = self.env["helpdesk.sla"].create(
            {
                "name": "Response in 1h30",
                "team_ids": self.team.ids,
                "stage_id": self.stage_progress.id,
                "hours": 1,
                "pan_minutes": 30,
            }
        )
        ticket = self.open_ticket(datetime(2026, 12, 11, 9, 0), priority="0")
        line = ticket.ticket_sla_ids.filtered(lambda s: s.sla_id == sla)
        self.assertEqual(line.deadline, datetime(2026, 12, 11, 10, 30))

    def test_deadline_goes_with_the_hours_of_the_team(self):
        """An SLA of every team stays on a ticket that moves. Its deadline is counted
        on the working hours of where the ticket is now."""
        night = self.env["resource.calendar"].create(
            {
                "name": "Day and night",
                "tz": "UTC",
                "hours_per_day": 24,
                "attendance_ids": [
                    Command.create(
                        {
                            "name": f"Day {day}",
                            "dayofweek": str(day),
                            "hour_from": 0,
                            "hour_to": 24,
                        }
                    )
                    for day in range(7)
                ],
            }
        )
        everywhere = self.env["helpdesk.sla"].create(
            {
                "name": "Everywhere",
                "stage_id": self.stage_done.id,
                "days": 1,
                "hours": 2,
            }
        )
        ticket = self.open_ticket(FRIDAY_16)
        line = ticket.ticket_sla_ids.filtered(lambda s: s.sla_id == everywhere)
        response = ticket.ticket_sla_ids.filtered(lambda s: s.sla_id.hours == 8)
        self.assertGreater(line.deadline, datetime(2026, 12, 13))
        other = self.env["helpdesk.ticket.team"].create(
            {
                "name": "Night",
                "company_id": False,
                "use_sla": True,
                "resource_calendar_id": night.id,
            }
        )
        ticket.team_id = other
        self.assertEqual(line.hours, 26)
        self.assertEqual(line.deadline.replace(microsecond=0), SATURDAY_18)
        self.assertFalse(response.exists())
        # What is settled keeps the deadline it was judged by.
        line.state = "expired"
        other.resource_calendar_id = self.calendar
        self.assertEqual(line.deadline.replace(microsecond=0), SATURDAY_18)
