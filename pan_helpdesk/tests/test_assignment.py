# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo.tests import Form, new_test_user, tagged

from .common import HelpdeskCase


@tagged("post_install", "-at_install")
class TestAssignment(HelpdeskCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        group = "helpdesk_mgmt.group_helpdesk_user"
        cls.bo = new_test_user(cls.env, "bo-agent", groups=group)
        cls.cem = new_test_user(cls.env, "cem-agent", groups=group)
        cls.team.user_ids = cls.bo | cls.cem

    def new(self, **values):
        return self.env["helpdesk.ticket"].create(
            {
                "name": "No signal",
                "description": "<p>None.</p>",
                "team_id": self.team.id,
                "partner_id": self.customer.id,
                **values,
            }
        )

    def test_by_hand_leaves_it_open(self):
        self.assertFalse(self.new().user_id)

    def test_in_turn(self):
        self.team.pan_assign_method = "round_robin"
        users = [self.new().user_id for _i in range(4)]
        self.assertEqual(users[0] | users[1], self.bo | self.cem)
        self.assertEqual(users[:2], users[2:])

    def test_fewest_open(self):
        self.team.pan_assign_method = "balanced"
        self.new(user_id=self.bo.id)
        self.new(user_id=self.bo.id)
        self.assertEqual(self.new().user_id, self.cem)
        self.assertEqual(self.new().user_id, self.cem)

    def test_who_is_named_stays(self):
        self.team.pan_assign_method = "balanced"
        self.assertEqual(self.new(user_id=self.cem.id).user_id, self.cem)

    def test_phone_comes_from_the_contact(self):
        self.customer.phone = "+31 10 000 0000"
        self.assertEqual(self.new().pan_partner_phone, "+31 10 000 0000")

    def test_new_form_has_a_team(self):
        """An agent's empty form opens in their own team, with its first stage."""
        with Form(self.env["helpdesk.ticket"].with_user(self.bo)) as form:
            self.assertEqual(form.team_id, self.team)
            self.assertEqual(form.stage_id, self.team._get_applicable_stages()[:1])
            form.name = "By phone"
            form.description = "<p>Rang.</p>"
        self.assertEqual(form.record.team_id, self.team)

    def test_portal_ticket_gets_a_team(self):
        """The portal form leaves team and stage empty: an agent has to see it."""
        kim = new_test_user(self.env, "kim-portal", groups="base.group_portal")
        ticket = (
            self.env["helpdesk.ticket"]
            .with_user(kim)
            .sudo()
            .create(
                {
                    "name": "From the portal",
                    "description": "<p>Broken.</p>",
                    "partner_id": kim.partner_id.id,
                    "stage_id": False,
                    "category_id": False,
                }
            )
        )
        self.assertTrue(ticket.team_id)
        self.assertEqual(ticket.stage_id, ticket.team_id._get_applicable_stages()[:1])
        self.assertFalse(ticket.user_id)

    def portal_ticket(self, user, **values):
        vals = {"name": "X", "description": "<p>x</p>", "stage_id": False, **values}
        return self.env["helpdesk.ticket"].with_user(user).sudo().create(vals)

    def test_portal_ticket_goes_to_a_team_customers_see(self):
        kim = new_test_user(self.env, "kim-portal", groups="base.group_portal")
        Team = self.env["helpdesk.ticket.team"]
        self.env["helpdesk.ticket.team"].search([]).pan_portal_visible = False
        inside, seen, picked = Team.create(
            [
                {"name": "Inside", "sequence": -3, "pan_portal_visible": False},
                {"name": "Seen", "sequence": -2},
                {"name": "In the form", "sequence": -1, "show_in_portal": True},
            ]
        )
        seen.show_in_portal = False
        self.assertEqual(self.portal_ticket(kim).team_id, picked)
        picked.active = False
        self.assertEqual(self.portal_ticket(kim).team_id, seen)
        (seen | picked).active = False
        self.assertTrue(self.portal_ticket(kim).team_id, "somebody has to see it")
        self.assertTrue(inside)

    def test_portal_ticket_of_another_company(self):
        other = self.env["res.company"].create({"name": "Elsewhere"})
        kim = new_test_user(
            self.env,
            "kim-portal",
            groups="base.group_portal",
            company_id=other.id,
            company_ids=[(6, 0, other.ids)],
        )
        ticket = self.portal_ticket(kim, company_id=other.id)
        self.assertEqual(ticket.team_id, self.env.ref("pan_helpdesk.team_support"))
        theirs = self.env["helpdesk.ticket.team"].create(
            {"name": "Theirs", "company_id": other.id, "sequence": -5}
        )
        self.assertEqual(self.portal_ticket(kim, company_id=other.id).team_id, theirs)
