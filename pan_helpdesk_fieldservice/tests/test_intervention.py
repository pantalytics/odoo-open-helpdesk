# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from datetime import datetime, timedelta

from odoo.addons.pan_helpdesk.tests.common import HelpdeskCase
from odoo.exceptions import AccessError, ValidationError
from odoo.tests.common import new_test_user, tagged

MONDAY_9 = datetime(2026, 12, 7, 9, 0)


@tagged("post_install", "-at_install")
class TestIntervention(HelpdeskCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        own = "helpdesk_mgmt.group_helpdesk_user_own"
        cls.olly = new_test_user(cls.env, "pan-olly", groups=own)
        cls.dora = new_test_user(
            cls.env, "pan-dora", groups=f"{own},fieldservice.group_fsm_dispatcher"
        )
        cls.wim = new_test_user(
            cls.env, "pan-wim", groups="fieldservice.group_fsm_user_own"
        )
        cls.team.user_ids = cls.olly + cls.dora
        cls.kim = new_test_user(cls.env, "pan-kim", groups="base.group_portal")
        cls.ticket = cls.new_ticket()

    @classmethod
    def new_ticket(cls, **values):
        return cls.env["helpdesk.ticket"].create(
            {
                "name": "Boiler is cold",
                "description": "<p>No hot water.</p>",
                "partner_id": cls.customer.id,
                "team_id": cls.team.id,
                "user_id": cls.dora.id,
                **values,
            }
        )

    def plan(self, ticket=None):
        ticket = (ticket or self.ticket).with_user(self.dora)
        action = ticket.pan_action_plan_intervention()
        Order = self.env["fsm.order"].with_user(self.dora)
        return Order.with_context(**action["context"]).create({})

    def test_plan_from_a_ticket(self):
        self.assertFalse(self.customer.service_location_id)
        order = self.plan()
        self.assertEqual(order.ticket_id, self.ticket)
        self.assertEqual(order.location_id.partner_id, self.customer)
        self.assertIn("No hot water", order.description)
        self.assertEqual(self.ticket.pan_fsm_order_count, 1)
        bodies = " ".join(self.ticket.message_ids.mapped("body"))
        self.assertIn(order.name, bodies)
        # The next ticket of this customer goes to the same place.
        again = self.plan(self.new_ticket())
        self.assertEqual(again.location_id, order.location_id)

    def test_not_without_the_rights(self):
        self.ticket.user_id = self.olly
        with self.assertRaises(AccessError):
            self.ticket.with_user(self.olly).pan_action_plan_intervention()
        with self.assertRaises(AccessError):
            self.ticket.with_user(self.wim).pan_action_plan_intervention()

    def test_agent_without_field_service_rights(self):
        """OCA's screen asks for the orders, which this agent may not read."""
        self.ticket.user_id = self.olly
        order = self.plan(self.new_ticket())
        order.ticket_id = self.ticket
        ticket = self.ticket.with_user(self.olly)
        view = self.env.ref("helpdesk_mgmt.ticket_view_form")
        arch = ticket.get_view(view.id, "form")["arch"]
        self.assertNotIn("fsm_order_ids", arch)
        self.assertNotIn("Plan Intervention", arch)
        ticket.web_read({n: {} for n in ticket.fields_get() if f'"{n}"' in arch})
        with self.assertRaises(ValidationError):
            ticket.stage_id = self.stage_done
        order.sudo().action_complete()
        ticket.stage_id = self.stage_done

    def test_worker_completes_without_seeing_the_ticket(self):
        order = self.plan()
        self.assertFalse(self.ticket.with_user(self.wim).has_access("read"))
        self.assertTrue(order.with_user(self.wim).action_complete())
        self.assertTrue(order.stage_id.is_closed)
        note = self.ticket.message_ids[:1]
        self.assertIn(order.name, note.body)
        self.assertEqual(note.notified_partner_ids, self.dora.partner_id)
        self.assertFalse(self.ticket.closed)

    def test_who_works_on_the_ticket_is_asked_to_close_it(self):
        order = self.plan()
        action = order.with_user(self.dora).action_complete()
        self.assertEqual(action["res_model"], "fsm.order.close.wizard")
        wizard = (
            self.env["fsm.order.close.wizard"]
            .with_user(self.dora)
            .with_context(**action["context"])
            .create({"stage_id": self.stage_done.id, "resolution": "<p>New pump</p>"})
        )
        wizard.action_close_ticket()
        self.assertTrue(self.ticket.closed)
        self.assertIn("New pump", self.ticket.resolution)

    def test_customer_closes_with_an_open_order(self):
        ticket = self.new_ticket(partner_id=self.kim.partner_id.id)
        order = self.plan(ticket)
        ticket.with_user(self.kim).sudo().stage_id = self.stage_done
        self.assertTrue(ticket.closed)
        self.assertEqual(ticket.activity_ids.user_id, self.dora)
        self.assertIn(order.name, ticket.activity_ids.note)

    def test_a_planned_visit_keeps_the_ticket_open(self):
        self.team.write(
            {
                "close_inactive_tickets": True,
                "ticket_stage_ids": [(6, 0, self.stage_progress.ids)],
                "inactive_tickets_day_limit_warning": 0,
                "inactive_tickets_day_limit_closing": 7,
                "closing_ticket_stage": self.stage_done.id,
            }
        )
        ticket = self.open_ticket(MONDAY_9, stage_id=self.stage_progress.id)
        ticket.last_stage_update = MONDAY_9
        other = ticket.copy({"stage_id": self.stage_progress.id})
        other.last_stage_update = MONDAY_9
        ticket.user_id = self.dora
        self.plan(ticket)
        with self.at(MONDAY_9 + timedelta(days=30)):
            due = [job[1] for job in self.team._pan_inactive_due()]
        self.assertIn(other, due)
        self.assertNotIn(ticket, due)

    def test_merge_takes_the_visit_along(self):
        order = self.plan()
        kept = self.new_ticket()
        self.env["helpdesk.ticket.merge"].with_context(
            active_ids=(self.ticket | kept).ids
        ).create(
            {
                "ticket_ids": [(6, 0, (self.ticket | kept).ids)],
                "dst_ticket_id": kept.id,
            }
        ).merge_tickets()
        self.assertEqual(order.ticket_id, kept)

    def test_customer_reads_nothing_of_it(self):
        self.ticket.partner_id = self.kim.partner_id
        names = (
            "fsm_order_ids",
            "pan_fsm_order_count",
            "fsm_location_id",
            "resolution",
            "pan_fieldservice",
        )
        for name in names:
            with self.assertRaises(AccessError):
                self.ticket.with_user(self.kim).read([name])
