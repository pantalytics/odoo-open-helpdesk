# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo.exceptions import AccessError
from odoo.tests.common import new_test_user, tagged

from .common import TimeCase


@tagged("post_install", "-at_install")
class TestTimeBilling(TimeCase):
    def test_team_with_timesheets_has_a_project(self):
        self.assertEqual(self.project.name, self.team.name)
        self.assertTrue(self.project.allow_timesheets)
        self.assertTrue(self.project.allow_billable)
        manager = new_test_user(
            self.env, "pan-mona", groups="helpdesk_mgmt.group_helpdesk_manager"
        )
        Team = self.env["helpdesk.ticket.team"].with_user(manager)
        teams = Team.create([{"name": "One", "allow_timesheet": True}, {"name": "Two"}])
        self.assertFalse(teams[0].sudo().default_project_id.allow_billable)
        self.assertFalse(teams[1].sudo().default_project_id)
        teams.write({"allow_timesheet": False})
        self.assertFalse(teams.sudo().default_project_id)

    def test_every_new_ticket_has_the_project(self):
        self.assertEqual(self.new_ticket().project_id, self.project)
        ticket = self.env["helpdesk.ticket"].message_new(
            {
                "subject": "Help",
                "email_from": "x@customer.example.com",
                "body": "",
                "author_id": False,
            },
            {"team_id": self.team.id},
        )
        self.assertEqual(ticket.project_id, self.project)
        other = self.env["helpdesk.ticket.team"].create({"name": "No hours"})
        self.assertFalse(self.new_ticket(team_id=other.id).project_id)

    def test_project_goes_along_to_the_other_team(self):
        other = self.env["helpdesk.ticket.team"].create(
            {"name": "Second line", "allow_timesheet": True}
        )
        ticket = self.new_ticket()
        line = self.log(ticket, 1)
        ticket.team_id = other
        self.assertEqual(ticket.project_id, other.default_project_id)
        self.assertEqual(line.project_id, other.default_project_id)
        mine = self.env["project.project"].create({"name": "Picked"})
        ticket.project_id = mine
        ticket.team_id = self.team
        self.assertEqual(ticket.project_id, mine)

    def test_last_prepaid_hours_with_something_left(self):
        first, second = self.order(), self.order()
        self.order(partner=self.agent.partner_id)
        self.order(confirm=False)
        ticket = self.new_ticket()
        self.assertEqual(ticket.sale_line_id, second)
        self.assertEqual(ticket.sale_order_id, second.order_id)
        self.assertEqual(ticket.pan_remaining_hours_so, 10)
        line = self.log(ticket, 4)
        self.assertEqual(line.so_line, second)
        self.assertEqual(second.qty_delivered, 4)
        self.assertEqual(ticket.pan_remaining_hours_so, 6)
        self.log(ticket, 8)
        self.assertEqual(ticket.pan_remaining_hours_so, -2)
        # These are used up: the next ticket is on the order before.
        self.assertEqual(self.new_ticket().sale_line_id, first)
        self.log(self.new_ticket(), 10)
        self.assertFalse(self.new_ticket().sale_line_id)

    def test_nothing_without_time_billing(self):
        self.order()
        self.team.pan_billable = False
        self.assertFalse(self.new_ticket().sale_line_id)

    def test_customer_later_or_another_one(self):
        mine, theirs = self.order(), self.order(partner=self.agent.partner_id)
        ticket = self.new_ticket(partner_id=False)
        line = self.log(ticket, 1)
        self.assertFalse(line.so_line)
        ticket.partner_id = self.customer
        self.assertEqual(ticket.sale_line_id, mine)
        self.assertEqual(line.so_line, mine)
        ticket.partner_id = self.agent.partner_id
        self.assertEqual(ticket.sale_line_id, theirs)
        self.assertEqual(mine.qty_delivered, 0)
        self.assertEqual(theirs.qty_delivered, 1)

    def test_hours_billed_afterwards(self):
        order_line = self.order(hours=1, product=self.postpaid)
        ticket = self.new_ticket()
        self.assertFalse(ticket.sale_line_id)
        self.log(ticket, 3)
        ticket.sale_line_id = order_line
        self.assertEqual(order_line.qty_delivered, 3)
        self.assertFalse(ticket.pan_remaining_hours_available)
        invoice = order_line.order_id._create_invoices()
        self.assertEqual(invoice.invoice_line_ids.quantity, 3)
        invoice.action_post()
        # The invoiced hours stay where they are, and the ticket still moves.
        other = self.env["helpdesk.ticket.team"].create(
            {"name": "Second line", "allow_timesheet": True}
        )
        ticket.team_id = other
        self.assertEqual(ticket.timesheet_ids.project_id, self.project)

    def test_remaining_hours_while_typing(self):
        self.order()
        ticket = self.new_ticket()
        self.log(ticket, 2)
        values = {"name": "More", "unit_amount": 9, "project_id": self.project.id}
        typed = [(0, "virtual_1", values)]
        form = ticket.with_user(self.tim).onchange(
            {"timesheet_ids": typed},
            ["timesheet_ids"],
            {
                "pan_remaining_hours_so": {},
                "timesheet_ids": {
                    "fields": {"name": {}, "unit_amount": {}, "project_id": {}}
                },
            },
        )
        self.assertEqual(form["value"]["pan_remaining_hours_so"], -1)
        self.assertEqual(ticket.pan_remaining_hours_so, 8)

    def test_agent_without_timesheets_or_sales(self):
        self.order()
        ticket = self.new_ticket(user_id=self.olly.id)
        self.log(ticket, 1)
        mine = ticket.with_user(self.olly)
        arch = mine.get_view(self.env.ref("helpdesk_mgmt.ticket_view_form").id)["arch"]
        mine.web_read({n: {} for n in mine.fields_get() if f'"{n}"' in arch})
        mine.write({"name": "Printer", "project_id": self.project.copy().id})
        self.assertEqual(ticket.timesheet_ids.project_id, ticket.project_id)
        mine.partner_id = self.agent.partner_id
        self.assertFalse(ticket.sale_line_id)

    def test_merge_adds_the_hours_up(self):
        one, two = self.new_ticket(), self.new_ticket()
        self.log(one, 1)
        self.log(two, 2)
        self.env["helpdesk.ticket.merge"].with_context(
            active_ids=(one | two).ids
        ).create(
            {"ticket_ids": [(6, 0, (one | two).ids)], "dst_ticket_id": one.id}
        ).merge_tickets()
        self.assertEqual(one.total_hours, 3)

    def test_sla_for_who_bought_hours(self):
        order_line = self.order()
        sla = self.env["helpdesk.sla"].create(
            {
                "name": "Bought hours",
                "team_ids": [(6, 0, self.team.ids)],
                "stage_id": self.stage_done.id,
                "hours": 1,
                "domain": "[('sale_line_id', '!=', False)]",
            }
        )
        ticket = self.new_ticket(partner_id=False)
        self.assertNotIn(sla, ticket.ticket_sla_ids.sla_id)
        ticket.sale_line_id = order_line
        self.assertIn(sla, ticket.ticket_sla_ids.sla_id)

    def test_customer_reads_no_hours_or_orders(self):
        kim = new_test_user(self.env, "pan-kim", groups="base.group_portal")
        ticket = self.new_ticket(partner_id=kim.partner_id.id)
        names = (
            "project_id",
            "allow_timesheet",
            "planned_hours",
            "progress",
            "remaining_hours",
            "total_hours",
            "last_timesheet_activity",
            "timesheet_ids",
            "allow_billable",
            "sale_order_id",
            "sale_line_id",
            "pan_remaining_hours_so",
            "pan_remaining_hours_available",
        )
        for name in names:
            with self.assertRaises(AccessError):
                ticket.with_user(kim).read([name])
