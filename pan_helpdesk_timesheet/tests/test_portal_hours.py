# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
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
