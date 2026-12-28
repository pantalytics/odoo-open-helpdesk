# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from datetime import datetime

from psycopg2 import IntegrityError

from odoo import Command
from odoo.exceptions import AccessError
from odoo.tests import new_test_user, tagged
from odoo.tools import mute_logger

from .common import HelpdeskCase

FRIDAY_16 = datetime(2026, 12, 11, 16, 0)
MONDAY_9 = datetime(2026, 12, 7, 9, 0)
COMMENT = {"message_type": "comment", "subtype_xmlid": "mail.mt_comment"}
HELPDESK = "helpdesk_mgmt.group_helpdesk_"
REPORT = "pan.helpdesk.ticket.report"


def december(day, hour, minute=0):
    return datetime(2026, 12, day, hour, minute)


class ReportCase(HelpdeskCase):
    """Office hours are Monday to Friday, 8:00 to 17:00 UTC: 9 hours a day."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.bo = new_test_user(cls.env, "bo-agent", groups=HELPDESK + "user", tz="UTC")
        cls.team.user_ids |= cls.bo

    def say(self, ticket, when, who):
        """Somebody writes to the other side."""
        with self.at(when):
            self.env.cr._now = when
            ticket.message_post(body="Hello", author_id=who.id, **COMMENT)
            self.env.cr.flush()

    def write_at(self, when, record, **values):
        with self.at(when):
            self.env.cr._now = when
            record.write(values)
            self.env.cr.flush()  # the change is written down in the chatter too

    def rate(self, ticket, when, rate):
        with self.at(when):
            token = ticket.sudo()._rating_get_access_token()
            ticket.sudo().rating_apply(rate, token=token, feedback="Well")
            self.env.flush_all()

    def line(self, ticket, when, model=REPORT, **domain):
        with self.at(when):
            self.env.invalidate_all()
            return self.env[model].search([("ticket_id", "=", ticket.id)])

    def numbers(self, ticket, when, *names):
        with self.at(when):
            self.env.invalidate_all()
            [row] = self.env[REPORT].search_read([("id", "=", ticket.id)], names)
            return {name: row[name] for name in names}


@tagged("post_install", "-at_install")
class TestTicketReport(ReportCase):
    def test_hours_of_a_ticket(self):
        """In on Friday at 16:00, handed out on Monday at 9:00 (2 working hours),
        answered at 10:00 (3), closed on Tuesday at 10:00 (12, and 90 on the clock)."""
        ticket = self.open_ticket(FRIDAY_16)
        self.write_at(december(14, 9), ticket, user_id=self.bo.id)
        self.say(ticket, december(14, 10), self.bo.partner_id)
        self.write_at(december(15, 10), ticket, stage_id=self.stage_done.id)
        self.rate(ticket, december(15, 11), 5)
        self.assertEqual(
            self.numbers(
                ticket,
                december(20, 0),
                "assign_hours",
                "first_response_hours",
                "respond_hours",
                "close_hours",
                "open_hours",
                "rating",
                "closed",
                "sla_deadline",
                "sla_hours_left",
            ),
            {
                "assign_hours": 2,
                "first_response_hours": 3,
                "respond_hours": 3,
                "close_hours": 12,
                "open_hours": 90,
                "rating": 5,
                "closed": True,
                "sla_deadline": False,
                "sla_hours_left": 0,
            },
        )

    def test_what_is_not_known_yet_does_not_count(self):
        """No answer is not an answer in zero hours: the average leaves it out."""
        answered = self.open_ticket(MONDAY_9)
        self.say(answered, december(7, 13), self.bo.partner_id)
        waits = self.open_ticket(MONDAY_9)
        with self.at(december(8, 9)):
            [group] = self.env[REPORT].formatted_read_group(
                [("ticket_id", "in", (answered | waits).ids)],
                ["team_id"],
                [
                    "__count",
                    "first_response_hours:avg",
                    "respond_hours:avg",
                    "close_hours:avg",
                    "rating:avg",
                    "open_hours:avg",
                ],
            )
        self.assertEqual(group["__count"], 2)
        self.assertEqual(group["first_response_hours:avg"], 4)
        self.assertEqual(group["respond_hours:avg"], 4)
        self.assertFalse(group["close_hours:avg"])
        self.assertFalse(group["rating:avg"])
        self.assertEqual(group["open_hours:avg"], 24)

    def test_average_hours_to_respond(self):
        """Counted from the first message nobody answered, not while closed."""
        ticket = self.open_ticket(MONDAY_9)
        us, them = self.bo.partner_id, self.customer
        self.say(ticket, december(7, 11), us)  # 2 hours
        self.say(ticket, december(7, 15), them)
        self.say(ticket, december(7, 16), them)
        self.say(ticket, december(8, 10), us)  # 4 hours, from 15:00
        self.say(ticket, december(8, 12), us)  # no question before it
        self.assertEqual(
            self.numbers(ticket, december(9, 9), "respond_hours")["respond_hours"], 3
        )
        self.assertEqual(ticket.pan_respond_count, 2)
        with self.at(december(8, 13)):  # a note is for ourselves
            ticket.message_post(body="Hm", subtype_xmlid="mail.mt_note")
        self.say(ticket, december(8, 14), them)
        self.write_at(december(8, 15), ticket, stage_id=self.stage_done.id)
        self.assertFalse(ticket.pan_waiting_since)
        self.team.autoupdate_ticket_stage = False
        self.say(ticket, december(9, 9), them)  # it stays closed
        self.say(ticket, december(9, 16), us)
        self.assertEqual(ticket.pan_respond_count, 2)

    def test_answer_that_reopens_waits_again(self):
        ticket = self.open_ticket(MONDAY_9)
        self.write_at(december(7, 10), ticket, stage_id=self.stage_done.id)
        self.say(ticket, december(8, 9), self.customer)
        self.assertFalse(ticket.closed)
        self.assertEqual(ticket.pan_waiting_since, december(8, 9))
        line = self.numbers(ticket, december(8, 10), "close_hours", "closed_date")
        self.assertEqual(line, {"close_hours": 0, "closed_date": False})

    def test_first_assignment_stays(self):
        ticket = self.open_ticket(MONDAY_9, user_id=self.bo.id)
        self.write_at(december(8, 9), ticket, user_id=self.agent.id)
        self.assertEqual(ticket.pan_first_assigned_date, MONDAY_9)
        self.assertEqual(
            self.numbers(ticket, december(9, 9), "assign_hours")["assign_hours"], 0
        )
        with self.at(december(20, 9)):
            copy = ticket.copy()
        # Or the job that closes inactive tickets takes the copy along at once.
        self.assertEqual(copy.last_stage_update, december(20, 9))
        self.assertEqual(copy.pan_respond_count, 0)
        self.assertNotEqual(copy.pan_first_assigned_date, MONDAY_9)

    def test_closed_as_it_is_written_down(self):
        ticket = self.open_ticket(MONDAY_9, stage_id=self.stage_done.id)
        self.assertEqual(ticket.closed_date, MONDAY_9)
        self.assertFalse(ticket.pan_waiting_since)

    def test_other_hours_later_change_nothing(self):
        """What was counted stays, and a ticket without a team goes by its company."""
        ticket = self.open_ticket(FRIDAY_16)
        self.say(ticket, december(14, 9), self.bo.partner_id)
        self.calendar.attendance_ids.filtered(lambda a: a.dayofweek == "4").unlink()
        self.assertEqual(ticket.pan_first_response_hours, 2)
        loose = self.open_ticket(FRIDAY_16, team_id=False)
        self.assertEqual(loose._pan_calendar(), self.env.company.resource_calendar_id)
        self.env.company.resource_calendar_id = False
        self.assertEqual(loose._pan_work_hours(FRIDAY_16, december(12, 16)), 24)

    def test_hours_until_the_sla_deadline(self):
        """Very high: an answer in 1 working hour, solved in 4. The last one counts."""
        ticket = self.open_ticket(FRIDAY_16, priority="3")
        names = ("sla_hours_left", "sla_deadline", "sla_status")
        for when, left, status in (
            (december(11, 16, 30), 3.5, "ok"),
            (december(12, 12), 3, "breached"),  # Saturday, the answer is late
            (december(14, 13), -2, "breached"),
        ):
            self.assertEqual(
                self.numbers(ticket, when, *names),
                {
                    "sla_hours_left": left,
                    "sla_deadline": december(14, 11),
                    "sla_status": status,
                },
            )
        with self.at(december(12, 12)):
            Report = self.env[REPORT]
            domain = [("ticket_id", "=", ticket.id)]
            [group] = Report.formatted_read_group(
                domain, ["priority"], ["sla_hours_left:avg"]
            )
            self.assertEqual(group["sla_hours_left:avg"], 3)
            self.assertTrue(Report.search([*domain, ("sla_hours_left", "<", 4)]))
            self.assertFalse(Report.search([*domain, ("sla_hours_left", ">", 4)]))

    def test_status_is_that_of_the_ticket(self):
        awaiting = self.env.ref("helpdesk_mgmt.helpdesk_ticket_stage_awaiting")
        running = self.open_ticket(MONDAY_9)
        met = self.open_ticket(MONDAY_9)
        self.write_at(december(7, 10), met, stage_id=self.stage_done.id)
        held = self.open_ticket(MONDAY_9)
        self.env.flush_all()
        self.write_at(december(7, 10), held, stage_id=awaiting.id)
        loose = self.open_ticket(MONDAY_9, team_id=False)
        tickets = running | met | held | loose
        for when in (december(7, 10), december(7, 16, 30), december(8, 16)):
            with self.at(when):
                self.env.invalidate_all()
                lines = self.env[REPORT].browse(tickets.ids)
                self.assertEqual(
                    lines.mapped("sla_status"), tickets.mapped("pan_sla_status")
                )

    def test_every_group_and_filter_of_the_screen(self):
        self.open_ticket(
            MONDAY_9,
            tag_ids=[
                Command.create({"name": "Oven"}),
                Command.create({"name": "Heat"}),
            ],
        )
        for model in (REPORT, "helpdesk.sla.report"):
            Report = self.env[model]
            for name, field in Report._fields.items():
                if not field.store or field.type == "binary" or name == "id":
                    continue
                date = field.type in ("date", "datetime")
                if field.type == "float":
                    Report.formatted_read_group([], [], [f"{name}:avg"])
                    Report.search([], order=name)
                else:
                    groupby = f"{name}:week" if date else name
                    Report.formatted_read_group([], [groupby], ["__count"])
        groups = self.env[REPORT].formatted_read_group([], ["tag_ids"], ["__count"])
        names = [group["tag_ids"] and group["tag_ids"][1] for group in groups]
        self.assertIn("Oven", names)
        self.assertIn("Heat", names)

    def test_tickets_from_before(self):
        """Emptied and filled again out of the history, the numbers are the same."""
        FIELDS = [
            "pan_first_assigned_date",
            "pan_assign_hours",
            "pan_first_response_date",
            "pan_first_response_hours",
            "pan_close_hours",
            "pan_waiting_since",
            "pan_respond_hours",
            "pan_respond_count",
        ]
        us, them = self.bo.partner_id, self.customer
        done = self.open_ticket(FRIDAY_16)
        waits = self.open_ticket(MONDAY_9, user_id=self.bo.id)
        back = self.open_ticket(MONDAY_9)
        # The next request: what changes in the one that creates is not tracked.
        self.env.cr.flush()
        self.write_at(december(14, 9), done, user_id=self.bo.id)
        self.write_at(december(14, 9), done, user_id=self.agent.id)
        self.say(done, december(14, 10), us)
        self.say(done, december(14, 11), them)
        self.say(done, december(14, 13), us)
        self.write_at(december(15, 10), done, stage_id=self.stage_done.id)
        self.say(waits, december(7, 11), us)
        self.say(waits, december(7, 12), them)
        self.write_at(december(7, 10), back, stage_id=self.stage_done.id)
        self.say(back, december(8, 9), them)
        self.say(back, december(8, 11), us)
        tickets = done | waits | back
        self.env.invalidate_all()
        self.assertTrue(tickets.message_ids.sudo().tracking_value_ids)
        before = tickets.read(FIELDS)
        self.assertEqual(before[0]["pan_respond_hours"], 5)
        self.env.cr.execute(
            "UPDATE helpdesk_ticket SET "
            + ", ".join(f"{name} = NULL" for name in FIELDS)
            + " WHERE id = ANY(%s)",
            [tickets.ids],
        )
        self.env.cr.execute("UPDATE helpdesk_ticket_sla SET pan_reached_hours = NULL")
        self.env.invalidate_all()
        reached = tickets.ticket_sla_ids.filtered("pan_reached_date")
        self.assertTrue(reached)
        changed = tickets.mapped("write_date")
        with self.at(december(20, 0)):
            self.assertEqual(self.env["helpdesk.ticket"]._pan_fill_times(size=2), 3)
        self.assertEqual(tickets.read(FIELDS), before)
        self.assertEqual(tickets.mapped("write_date"), changed)
        for line in reached:
            self.assertEqual(
                round(line.pan_reached_hours, 4),
                round(
                    line.ticket_id._pan_work_hours(
                        line.ticket_id.create_date, line.pan_reached_date
                    ),
                    4,
                ),
            )
        self.assertFalse(self.env["helpdesk.ticket"]._pan_fill_times(), "once")

    def test_a_line_is_for_who_may_read_the_ticket(self):
        elsewhere = self.env["res.company"].create({"name": "Elsewhere"})
        own = new_test_user(self.env, "olly-own", groups=HELPDESK + "user_own")
        emma = new_test_user(self.env, "emma-employee", groups="base.group_user")
        kim = new_test_user(self.env, "kim-customer", groups="base.group_portal")
        inside = self.team.copy({"name": "Inside", "alias_name": False})
        inside.user_ids = False
        mine = self.open_ticket(MONDAY_9, team_id=inside.id)
        inside.user_ids = own
        mine.user_id = own
        others = self.open_ticket(MONDAY_9, user_id=self.bo.id)
        others.message_subscribe(emma.partner_id.ids)
        archived = self.open_ticket(MONDAY_9, user_id=self.bo.id, active=False)
        theirs = self.open_ticket(
            MONDAY_9, team_id=False, company_id=elsewhere.id, partner_id=False
        )
        tickets = mine | others | archived | theirs
        self.env.flush_all()
        everything = [("ticket_id", "in", tickets.ids), ("active", "in", [True, False])]
        for user, expected in (
            (own, mine),
            (self.bo, mine | others | archived),
            (emma, tickets.browse()),
        ):
            self.env.invalidate_all()
            Report = self.env[REPORT].with_user(user)
            lines = self.env[REPORT].browse(tickets.ids).with_user(user)
            readable = lines._filtered_access("read")
            self.assertEqual(set(readable.ids), set(expected.ids), user.login)
            if user == emma:
                with self.assertRaises(AccessError):
                    Report.search(everything)
                continue
            self.assertEqual(set(Report.search(everything).ids), set(expected.ids))
            groups = Report.formatted_read_group(everything, ["team_id"], ["__count"])
            self.assertEqual(sum(g["__count"] for g in groups), len(expected))
        with self.assertRaises(AccessError):
            self.env[REPORT].with_user(kim).search([])

    def test_private_team(self):
        """Nothing of it in a report for who is not in it: no line, no count."""
        sam = new_test_user(self.env, "sam-elsewhere", groups=HELPDESK + "user")
        mona = new_test_user(self.env, "mona-manager", groups=HELPDESK + "manager")
        self.team.pan_private = True
        ticket = self.open_ticket(MONDAY_9)
        ticket.message_unsubscribe(ticket.message_partner_ids.ids)
        self.env["ir.model.access"].create(
            {
                "name": "SLA report for every helpdesk user",
                "model_id": self.env["ir.model"]._get_id("helpdesk.sla.report"),
                "group_id": self.env.ref(HELPDESK + "user").id,
                "perm_read": True,
            }
        )
        self.env.flush_all()
        for user, sees in ((sam, False), (self.bo, True), (mona, True)):
            self.env.invalidate_all()
            for model, count in ((REPORT, 1), ("helpdesk.sla.report", 2)):
                Report = self.env[model].with_user(user)
                mine = [("ticket_id", "=", ticket.id)]
                lines = self.env[model].search(mine)
                self.assertEqual(len(lines), count)
                self.assertEqual(Report.search_count(mine), count * sees, user.login)
                groups = Report.formatted_read_group(mine, ["team_id"], ["__count"])
                self.assertEqual(sum(g["__count"] for g in groups), count * sees)
                for line in lines.with_user(user):
                    self.assertEqual(line.has_access("read"), sees)
                    if not sees:
                        with self.assertRaises(AccessError):
                            line.read(["name"])

    def test_reporting_menu(self):
        """Theirs give way to ours; the SLA report is for the manager."""
        mona = new_test_user(self.env, "mona-manager", groups=HELPDESK + "manager")
        reporting = self.env.ref("helpdesk_mgmt.helpdesk_ticket_reporting_menu")
        for user, names in (
            (self.bo, ["Tickets Analysis", "Customer Ratings"]),
            (mona, ["Tickets Analysis", "SLA Status Analysis", "Customer Ratings"]),
        ):
            menus = self.env["ir.ui.menu"].with_user(user).load_menus(False)
            shown = [menus[child]["name"] for child in menus[reporting.id]["children"]]
            self.assertEqual(shown, names)


@tagged("post_install", "-at_install")
class TestSlaReport(ReportCase):
    def test_failed_in_progress_and_reached(self):
        """Medium: an answer in 8 working hours, solved in 24."""
        ticket = self.open_ticket(MONDAY_9)
        self.env.flush_all()
        self.write_at(december(7, 11), ticket, stage_id=self.stage_progress.id)
        late = self.open_ticket(MONDAY_9)
        self.env.flush_all()
        mine = [("ticket_id", "in", (ticket | late).ids)]
        Report = self.env["helpdesk.sla.report"]
        with self.at(december(8, 9)):
            found = Report.formatted_read_group(
                mine,
                ["sla_id", "state"],
                ["__count", "failed:sum", "reached_hours:avg"],
            )
        self.assertEqual(
            {
                (group["sla_id"][1], group["state"]): (
                    group["__count"],
                    group["failed:sum"],
                    group["reached_hours:avg"] or 0,
                )
                for group in found
            },
            {
                ("Medium priority: response in 8h", "accomplished"): (1, 0, 2),
                ("Medium priority: response in 8h", "expired"): (1, 1, 0),
                ("Medium priority: resolution in 24h", "on_going"): (2, 0, 0),
            },
        )
        with self.at(december(8, 9)):
            days = Report.formatted_read_group(mine, ["deadline:day"], ["failed:sum"])
        self.assertEqual([day["failed:sum"] for day in days], [1, 0])

    def test_late_is_judged_in_utc(self):
        """Also when the database server is in another time zone."""
        ticket = self.open_ticket(MONDAY_9)  # an answer by Monday 17:00
        self.env.flush_all()
        response = ticket.ticket_sla_ids.sorted("deadline")[0]
        self.assertEqual(response.deadline, december(7, 17))
        for zone in ("UTC", "Asia/Tokyo", "America/Los_Angeles"):
            self.env.cr.execute("SET LOCAL TIME ZONE %s", [zone])
            for when, state in (
                (december(7, 16, 59), "on_going"),
                (december(7, 17, 1), "expired"),
            ):
                line = self.line(ticket, when, "helpdesk.sla.report").filtered(
                    lambda line: line.id == response.id
                )
                with self.at(when):
                    self.assertEqual(line.state, state, zone)

    def test_ticket_that_starts_in_the_stage(self):
        """Reached at once. It was dated at the next change of stage."""
        ticket = self.open_ticket(MONDAY_9, stage_id=self.stage_progress.id)
        self.env.flush_all()
        self.write_at(december(9, 9), ticket, stage_id=self.stage_done.id)
        response = ticket.ticket_sla_ids.filtered(
            lambda line: line.expected_stage_id == self.stage_progress
        )
        self.assertEqual(response.pan_reached_date, MONDAY_9)
        self.assertEqual(response.pan_reached_hours, 0)
        self.assertEqual((ticket.ticket_sla_ids - response).pan_reached_hours, 18)


@tagged("post_install", "-at_install")
class TestMyNumbers(ReportCase):
    def mine(self, when, user=None):
        with self.at(when):
            self.env.invalidate_all()
            user = user or self.bo
            numbers = self.env["res.users"].with_user(user).pan_helpdesk_numbers()
            if not numbers:
                return numbers
            Ticket = self.env["helpdesk.ticket"].with_user(user)
            return {
                period["name"]: {
                    name: (
                        period[name]["value"],
                        period[name]["target"],
                        len(Ticket.search(period[name]["domain"])),
                    )
                    for name in ("closed", "sla", "rating")
                }
                for period in numbers["periods"]
            }

    def solved(self, opened, closed, rating=None, **values):
        ticket = self.open_ticket(opened, user_id=self.bo.id, **values)
        self.env.flush_all()
        self.write_at(closed, ticket, stage_id=self.stage_done.id)
        if rating:
            self.rate(ticket, closed, rating)
        return ticket

    def test_today_and_the_last_seven_days(self):
        self.env.company.resource_calendar_id = self.calendar
        self.bo.write(
            {"pan_target_closed": 3, "pan_target_sla": 90, "pan_target_rating": 4.5}
        )
        self.solved(december(14, 9), december(14, 10), rating=5)
        self.solved(december(14, 9), december(14, 11), rating=3)
        self.solved(december(7, 9), december(9, 16), rating=1)  # late, a week ago
        self.solved(december(7, 9), december(7, 10))  # 8 days ago
        self.open_ticket(december(14, 9), user_id=self.bo.id)
        other = self.open_ticket(december(14, 9), user_id=self.agent.id)
        self.write_at(december(14, 10), other, stage_id=self.stage_done.id)
        self.assertEqual(
            self.mine(december(14, 12)),
            {
                "today": {
                    "closed": (2, 3, 2),
                    "sla": (100, 90, 2),
                    "rating": (4, 4.5, 2),
                },
                # Tuesday to Monday: five working days.
                "week": {
                    "closed": (3, 15, 3),
                    "sla": (67, 90, 3),
                    "rating": (3, 4.5, 3),
                },
            },
        )

    def test_nothing_yet(self):
        nothing = {"closed": (0, 0, 0), "sla": (None, 0, 0), "rating": (None, 0, 0)}
        self.assertEqual(
            self.mine(december(14, 12)), {"today": nothing, "week": nothing}
        )

    def test_today_starts_where_the_user_is(self):
        """23:30 on Sunday in London is Monday in Amsterdam."""
        self.solved(december(11, 9), december(13, 23, 30))
        self.assertEqual(self.mine(december(14, 8))["today"]["closed"][0], 0)
        self.bo.tz = "Europe/Amsterdam"
        self.assertEqual(self.mine(december(14, 8))["today"]["closed"][0], 1)

    def test_only_in_the_helpdesk(self):
        emma = new_test_user(self.env, "emma-employee", groups="base.group_user")
        kim = new_test_user(self.env, "kim-customer", groups="base.group_portal")
        for user in (emma, kim):
            self.assertFalse(self.mine(december(14, 12), user))
            with self.assertRaises(AccessError):
                self.bo.with_user(user).read(["pan_target_closed"])

    def test_targets_are_your_own(self):
        me = self.bo.with_user(self.bo)
        me.write({"pan_target_closed": 4})
        self.assertEqual(me.read(["pan_target_closed"])[0]["pan_target_closed"], 4)
        with self.assertRaises(AccessError):
            self.agent.with_user(self.bo).write({"pan_target_closed": 1})
        for wrong in ({"pan_target_sla": 101}, {"pan_target_rating": 6}):
            with self.assertRaises(IntegrityError), mute_logger("odoo.sql_db"):
                with self.env.cr.savepoint():
                    self.bo.write(wrong)


@tagged("post_install", "-at_install")
class TestRatings(ReportCase):
    def test_visible_internally_only(self):
        """An agent ticks it, and the customer does not read the message any more."""
        kim = new_test_user(self.env, "kim-customer", groups="base.group_portal")
        ticket = self.open_ticket(MONDAY_9, partner_id=kim.partner_id.id)
        self.rate(ticket, december(7, 12), 1)
        rating = ticket.rating_ids
        message = rating.message_id
        self.assertTrue(message)
        # What the portal page asks for, next to the ticket's own domain.
        shown = self.env["mail.message"].with_user(kim)
        self.assertIn(message, shown.search([("id", "=", message.id)]))
        rating.with_user(self.bo).is_internal = True
        self.env.flush_all()
        self.env.invalidate_all()
        self.assertTrue(message.is_internal)
        self.assertNotIn(message, shown.search([("id", "=", message.id)]))
        self.assertTrue(rating.with_user(self.bo).has_access("read"))
        self.assertEqual(ticket.rating_avg_text, "ko")
