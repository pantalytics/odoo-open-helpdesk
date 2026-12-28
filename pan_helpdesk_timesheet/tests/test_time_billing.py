# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from lxml import etree

from odoo.exceptions import AccessError, UserError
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
        self.env.flush_all()
        self.env.invalidate_all()
        self.assertEqual((mine.remaining_hours, theirs.remaining_hours), (10, 9))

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

    def merge(self, tickets, **values):
        window = (
            self.env["helpdesk.ticket.merge"]
            .with_context(active_ids=tickets.ids)
            .create({"ticket_ids": [(6, 0, tickets.ids)], **values})
        )
        window.merge_tickets()
        return window.dst_ticket_id

    def test_merge_adds_the_hours_up(self):
        one, two = self.new_ticket(), self.new_ticket()
        self.log(one, 1)
        self.log(two, 2)
        self.merge(one | two, dst_ticket_id=one.id)
        self.assertEqual(one.total_hours, 3)

    def test_merge_keeps_the_hours_on_their_order(self):
        order_line = self.order(hours=1, product=self.postpaid)
        for new in (False, True):
            one, two = self.new_ticket(), self.new_ticket(sale_line_id=order_line.id)
            line = self.log(two, 4)
            before = order_line.qty_delivered
            kept = self.merge(
                one | two,
                **(
                    {
                        "create_new_ticket": True,
                        "dst_ticket_name": "Both",
                        "dst_helpdesk_team_id": self.team.id,
                    }
                    if new
                    else {"dst_ticket_id": one.id}
                ),
            )
            self.assertEqual(kept.sale_line_id, order_line)
            self.assertEqual(line.ticket_id, kept)
            self.assertEqual(line.so_line, order_line)
            self.assertEqual(order_line.qty_delivered, before)
            self.assertEqual(order_line.order_id.invoice_status, "to invoice")

    def test_order_goes_along_in_a_merge(self):
        if "sale_order_ids" not in self.env["helpdesk.ticket"]._fields:
            self.skipTest("helpdesk_mgmt_sale is not installed")
        orders = self.order().order_id | self.order().order_id
        one = self.new_ticket(sale_order_ids=[(6, 0, orders[0].ids)])
        two = self.new_ticket(sale_order_ids=[(6, 0, orders[1].ids)])
        self.merge(one | two, dst_ticket_id=one.id)
        self.assertEqual(one.sale_order_ids, orders)

    def test_merge_of_two_orders(self):
        first, second = self.order(), self.order()
        one = self.new_ticket(sale_line_id=first.id)
        two = self.new_ticket(sale_line_id=second.id)
        self.log(one, 1)
        self.log(two, 2)
        self.merge(one | two, dst_ticket_id=one.id)
        self.assertEqual((first.qty_delivered, second.qty_delivered), (1, 2))
        one.name = "Printer"
        one.priority = "3"
        self.assertEqual((first.qty_delivered, second.qty_delivered), (1, 2))
        self.assertEqual((first.remaining_hours, second.remaining_hours), (9, 8))

    def test_time_billing_starts_today(self):
        self.team.pan_billable = False
        self.project.allow_billable = False
        closed, busy, waiting = (self.new_ticket() for _ in range(3))
        self.log(closed, 2)
        self.log(busy, 3)
        closed.stage_id = self.stage_done
        order_line = self.order()
        self.team.pan_billable = True
        self.env.flush_all()
        self.env.invalidate_all()
        self.assertTrue(self.project.allow_billable)
        self.assertEqual(order_line.remaining_hours, 10)
        self.assertFalse((closed | busy).sale_line_id)
        self.assertEqual(waiting.sale_line_id, order_line)
        busy.sale_line_id = order_line
        self.assertEqual(order_line.remaining_hours, 7)

    def test_task_leaves_the_hours_on_their_order(self):
        order_line = self.order()
        ticket = self.new_ticket()
        self.log(ticket, 3)
        Project = self.env["project.project"]
        plain = Project.create({"name": "Workshop"})
        plain.allow_billable = False
        bills = Project.create({"name": "Visits", "allow_billable": True})
        Wizard = self.env["pan.helpdesk.create.task"]
        values = {"ticket_id": ticket.id, "name": "Fix it"}
        with self.assertRaisesRegex(UserError, "Workshop"):
            Wizard.create({**values, "project_id": plain.id}).action_create_task()
        self.assertEqual(order_line.remaining_hours, 7)
        wizard = Wizard.create({**values, "project_id": bills.id})
        self.assertNotIn(plain, Project.search(wizard.project_domain))
        wizard.action_create_task()
        self.assertTrue(ticket.task_id)
        self.assertEqual(ticket.sale_line_id, order_line)
        self.assertEqual(order_line.remaining_hours, 7)
        # Somebody picks the project by hand: what was worked stays on the order.
        ticket.project_id = plain
        self.env.flush_all()
        self.env.invalidate_all()
        self.assertEqual(ticket.timesheet_ids.so_line, order_line)
        self.assertEqual(order_line.remaining_hours, 7)

    def test_hours_made_internal_are_not_billed(self):
        order_line = self.order()
        ticket = self.new_ticket()
        line, other = self.log(ticket, 3), self.log(ticket, 1)
        plain = self.env["project.project"].create({"name": "Internal"})
        plain.allow_billable = False
        line.project_id = plain
        self.env.flush_all()
        self.assertFalse(line.so_line)
        self.assertEqual(other.so_line, order_line)
        self.assertEqual(order_line.remaining_hours, 9)
        # The form empties the order item together with the project.
        ticket.write({"project_id": plain.id, "sale_line_id": False})
        self.env.flush_all()
        self.assertEqual(other.so_line, order_line)
        self.assertIn(order_line.order_id.name, ticket.message_ids[0].body)

    def test_merge_with_a_task_where_no_hours_can_go(self):
        self.team.allow_timesheet = False
        kept = self.new_ticket()
        self.team.allow_timesheet = True
        kept.project_id = False
        worked = self.new_ticket()
        line = self.log(worked, 2)
        project = self.env["project.project"].create(
            {"name": "No hours", "allow_timesheets": False}
        )
        task = self.env["project.task"].create(
            {"name": "Fix it", "project_id": project.id}
        )
        other = self.new_ticket()
        other.write({"project_id": project.id, "task_id": task.id})
        self.merge(kept | worked | other, dst_ticket_id=kept.id)
        self.assertEqual(line.ticket_id, kept)
        self.assertEqual(kept.project_id, line.project_id)
        self.assertFalse(kept.task_id)

    def test_agent_without_sales_rights_copies_a_ticket(self):
        ticket = self.new_ticket(user_id=self.olly.id)
        ticket.sale_order_ids = self.order().order_id
        copy = ticket.with_user(self.olly).copy()
        self.assertEqual(copy.name, ticket.with_user(self.olly).copy_data()[0]["name"])
        self.assertFalse(copy.sudo().sale_order_ids)
        self.assertTrue(ticket.copy().sale_order_ids)

    def test_ticket_with_hours_is_not_deleted(self):
        ticket = self.new_ticket()
        self.log(ticket, 1)
        manager = new_test_user(
            self.env, "pan-mona", groups="helpdesk_mgmt.group_helpdesk_manager"
        )
        with self.assertRaisesRegex(UserError, "Archive"):
            ticket.with_user(manager).unlink()
        self.new_ticket().with_user(manager).unlink()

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

    def test_tickets_of_an_order_is_a_button_like_the_others(self):
        manager = self.env.ref("base.user_admin")
        arch = self.env["sale.order"].with_user(manager).get_view(view_type="form")
        box = etree.fromstring(arch["arch"]).find(".//div[@name='button_box']")
        self.assertEqual(
            box.xpath(".//field[@name='ticket_count']/../@class"), ["oe_stat_button"]
        )
