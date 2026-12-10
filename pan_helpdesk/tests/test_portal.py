# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo.tests.common import HttpCase, new_test_user, tagged


@tagged("post_install", "-at_install")
class TestPortal(HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        team = cls.env.ref("pan_helpdesk.team_support")
        cls.portal_user = new_test_user(
            cls.env,
            login="pan-portal",
            password="pan-portal-pw",
            groups="base.group_portal",
        )
        other = new_test_user(
            cls.env,
            login="pan-portal-2",
            password="pan-portal-2-pw",
            groups="base.group_portal",
        )
        Ticket = cls.env["helpdesk.ticket"]
        cls.mine = Ticket.create(
            {
                "name": "Cannot log in",
                "description": "<p>Password reset mail never arrives.</p>",
                "partner_id": cls.portal_user.partner_id.id,
                "team_id": team.id,
            }
        )
        cls.theirs = Ticket.create(
            {
                "name": "Someone else's problem",
                "description": "<p>Not yours.</p>",
                "partner_id": other.partner_id.id,
                "team_id": team.id,
            }
        )

    def test_customer_sees_own_tickets_only(self):
        self.authenticate("pan-portal", "pan-portal-pw")
        listing = self.url_open("/my/tickets")
        self.assertEqual(listing.status_code, 200)
        self.assertIn(self.mine.number, listing.text)
        self.assertNotIn(self.theirs.number, listing.text)

        page = self.url_open(f"/my/ticket/{self.mine.id}")
        self.assertEqual(page.status_code, 200)
        self.assertIn("Cannot log in", page.text)
        self.assertIn("Password reset mail never arrives.", page.text)

        other = self.url_open(f"/my/ticket/{self.theirs.id}")
        self.assertNotIn("Not yours.", other.text)
