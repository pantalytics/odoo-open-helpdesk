# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo.exceptions import AccessError
from odoo.tests.common import HttpCase, new_test_user, tagged

from .common import TimeCase


@tagged("post_install", "-at_install")
class TestPortalHours(TimeCase, HttpCase):
    def test_hours_by_the_switch_of_the_team(self):
        kim = new_test_user(self.env, "pan-kim", groups="base.group_portal")
        ticket = self.new_ticket(partner_id=kim.partner_id.id)
        self.log(ticket, 2.5)
        self.authenticate("pan-kim", "pan-kim")
        for shown in (False, True):
            self.team.show_timesheet_portal = shown
            for page in ("/my/tickets", f"/my/ticket/{ticket.id}"):
                answer = self.url_open(page)
                self.assertEqual(answer.status_code, 200)
                self.assertIn(ticket.name, answer.text)
                self.assertEqual("02:30" in answer.text, shown, page)

    def test_customer_cannot_read_hours_and_orders_over_rpc(self):
        kim = new_test_user(self.env, "pan-kim", groups="base.group_portal")
        self.order(partner=kim.partner_id)
        ticket = self.new_ticket(partner_id=kim.partner_id.id)
        self.log(ticket, 2.5)
        theirs = ticket.with_user(kim)
        for field in (
            "project_id",
            "timesheet_ids",
            "total_hours",
            "planned_hours",
            "remaining_hours",
            "pan_remaining_hours_so",
            "sale_line_id",
            "sale_order_id",
            "sale_order_ids",
            "so_count",
        ):
            with self.assertRaises(AccessError, msg=field):
                theirs.read([field])

    def test_agent_without_sales_rights_opens_a_ticket_with_an_order(self):
        line = self.order()
        ticket = self.new_ticket(user_id=self.olly.id)
        ticket.sale_order_ids = line.order_id
        self.assertTrue(ticket.with_user(self.olly).read())
