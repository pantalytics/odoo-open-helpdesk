# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import Command
from odoo.exceptions import AccessError, UserError
from odoo.tests import Form, new_test_user, tagged

from .common import ReturnCase


@tagged("post_install", "-at_install")
class TestReturn(ReturnCase):
    def test_return(self):
        delivery = self._deliver({self.lamp: 3, self.chair: 2})
        window = self._window()
        self.assertEqual(window.picking_id, delivery, "the only one is chosen")
        wizard = window.save()
        self.assertEqual(
            wizard.product_return_moves.mapped("quantity"), [3, 2], "all delivered"
        )
        action = wizard.action_create_returns()
        returned = self.env["stock.picking"].browse(action["res_id"])
        self.assertEqual(returned.return_id, delivery)
        self.assertEqual(returned.pan_ticket_id, self.ticket)
        self.assertFalse(delivery.pan_ticket_id)
        self.assertIn(self.ticket.number, "".join(returned.message_ids.mapped("body")))
        note = self.ticket.message_ids[0]
        self.assertIn(returned.name, note.body)
        self.assertEqual(note.subtype_id, self.env.ref("mail.mt_note"))
        ticket = self.ticket.with_user(self.keeper)
        self.assertEqual(ticket.pan_return_count, 1)
        self.assertEqual(ticket.action_pan_returns()["res_id"], returned.id)

    def test_what_is_left(self):
        delivery = self._deliver({self.lamp: 3})
        self._return(delivery, {self.lamp: 1})
        wizard = self._wizard(delivery)
        self.assertEqual(wizard.product_return_moves.quantity, 2)
        wizard.product_return_moves.quantity = 3
        with self.assertRaisesRegex(UserError, "2 can still be returned"):
            wizard.action_create_returns()

    def test_window_of_a_ticket_out_of_sight(self):
        """The deliveries to choose from say whose ticket it is."""
        clerk = new_test_user(self.env, "stock-clerk", "stock.group_stock_user")
        Wizard = self.env["stock.return.picking"].with_user(clerk)
        self.assertFalse(Wizard.new({}).pan_delivery_domain)
        with self.assertRaises(AccessError):
            Wizard.new({"pan_for_ticket_id": self.ticket.id}).pan_delivery_domain  # noqa: B018

    def test_cancelled_return(self):
        delivery = self._deliver({self.lamp: 3})
        self._return(delivery).action_cancel()
        self.assertEqual(self.ticket.with_user(self.keeper).pan_return_count, 0)
        self.assertEqual(self._wizard(delivery).product_return_moves.quantity, 3)

    def test_second_agent(self):
        delivery = self._deliver({self.lamp: 3})
        first, second = self._wizard(delivery), self._wizard(delivery)
        first.action_create_returns()
        with self.assertRaisesRegex(UserError, "0 can still be returned"):
            second.action_create_returns()
        self.assertEqual(len(delivery.return_ids), 1)

    def test_exchange(self):
        delivery = self._deliver({self.lamp: 3})
        action = self._wizard(delivery).action_create_exchanges()
        returned = self.env["stock.picking"].browse(action["res_id"])
        self.assertEqual(returned.pan_ticket_id, self.ticket)
        again = self.env["stock.move"].search(
            [("product_id", "=", self.lamp.id), ("state", "!=", "done")]
        )
        self.assertEqual(sorted(again.mapped("picking_code")), ["incoming", "outgoing"])
        self.assertEqual(self.ticket.with_user(self.keeper).pan_return_count, 1)

    def test_half_comes_back(self):
        returned = self._return(self._deliver({self.lamp: 3}))
        returned.move_ids.quantity = 1
        returned.move_ids.picked = True
        returned.with_context(skip_backorder=True).button_validate()
        self.assertEqual(returned.state, "done")
        self.assertEqual(returned.backorder_ids.pan_ticket_id, self.ticket)
        self.assertEqual(self.ticket.with_user(self.keeper).pan_return_count, 2)

    def test_choices(self):
        contact = self.env["res.partner"].create(
            {"name": "Shop floor", "parent_id": self.customer.id, "type": "delivery"}
        )
        self.customer.is_company = True
        lamp = self._deliver({self.lamp: 3, self.chair: 1})
        chair = self._deliver({self.chair: 2}, partner=contact)
        self._deliver({self.lamp: 1}, done=False)
        stranger = self._deliver(
            {self.lamp: 1}, partner=self.env["res.partner"].create({"name": "B"})
        )
        window = self._window()
        self.assertFalse(window.picking_id)
        Picking = self.env["stock.picking"].with_user(self.keeper)
        self.assertEqual(Picking.search(window.pan_delivery_domain), lamp | chair)
        self.ticket.product_id = self.lamp
        window = self._window()
        self.assertEqual(window.picking_id, lamp)
        self.assertEqual(window.save().product_return_moves.mapped("quantity"), [3, 0])
        with self.assertRaisesRegex(UserError, "Choose a delivery"):
            self._wizard(stranger).action_create_returns()

    def test_lines_of_another_delivery(self):
        delivery = self._deliver({self.lamp: 1})
        stranger = self._deliver(
            {self.lamp: 1}, partner=self.env["res.partner"].create({"name": "B"})
        )
        wizard = self._wizard(delivery)
        wizard.product_return_moves.move_id = stranger.move_ids
        with self.assertRaisesRegex(UserError, "Choose a delivery"):
            wizard.action_create_returns()

    def test_another_company(self):
        other = self.env["res.company"].create({"name": "Second company"})
        warehouse = self.env["stock.warehouse"].search([("company_id", "=", other.id)])
        self.keeper.company_ids |= other
        delivery = self._deliver({self.lamp: 1}, warehouse=warehouse)
        self.assertEqual(delivery.company_id, other)
        ticket = self.ticket.with_context(
            allowed_company_ids=(self.env.company | other).ids
        )
        self.assertFalse(ticket.with_user(self.keeper).pan_can_return)
        with self.assertRaisesRegex(UserError, "Choose a delivery"):
            self._wizard(
                delivery.with_context(allowed_company_ids=ticket.env.companies.ids),
                ticket=ticket,
            ).action_create_returns()

    def test_button(self):
        ticket = self.ticket.with_user(self.keeper)
        self.assertFalse(ticket.pan_can_return, "nothing was delivered yet")
        delivery = self._deliver({self.lamp: 1})
        ticket.invalidate_recordset()
        self.assertTrue(ticket.pan_can_return)
        new = Form(self.env["helpdesk.ticket"].with_user(self.keeper))
        self.assertFalse(new.pan_can_return)
        new.partner_id = self.customer
        self.assertTrue(new.pan_can_return)
        self.team.pan_use_returns = False
        self.assertFalse(ticket.pan_can_return)
        with self.assertRaisesRegex(UserError, "Switched off"):
            self._wizard(delivery)

    def test_agent_without_stock(self):
        delivery = self._deliver({self.lamp: 1})
        self._return(delivery)
        ticket = self.ticket.with_user(self.clerk)
        self.assertFalse(ticket.pan_can_return)
        self.assertEqual(ticket.pan_return_count, 0)
        self.assertEqual(Form(ticket).pan_return_count, 0)
        with self.assertRaises(AccessError):
            self.env["stock.return.picking"].with_user(self.clerk).with_context(
                pan_return_ticket_id=ticket.id
            ).create({"picking_id": delivery.id})

    def test_odoo_itself(self):
        delivery = self._deliver({self.lamp: 1})
        wizard = (
            self.env["stock.return.picking"]
            .with_user(self.keeper)
            .with_context(active_model="stock.picking", active_id=delivery.id)
            .create({})
        )
        self.assertEqual(wizard.product_return_moves.quantity, 0)
        wizard.product_return_moves.quantity = 1
        returned = self.env["stock.picking"].browse(
            wizard.action_create_returns()["res_id"]
        )
        self.assertFalse(returned.pan_ticket_id)

    def test_merge_copy_delete(self):
        returned = self._return(self._deliver({self.lamp: 1}))
        returned.move_ids.picked = True
        returned.button_validate()
        target = self.ticket.copy()
        self.assertEqual(target.with_user(self.keeper).pan_return_count, 0)
        self.env["helpdesk.ticket.merge"].sudo().with_context(
            active_ids=target.ids
        ).create(
            {
                "ticket_ids": [Command.set((self.ticket | target).ids)],
                "dst_ticket_id": target.id,
            }
        ).merge_tickets()
        self.assertEqual(returned.pan_ticket_id, target)
        self.assertFalse(returned.copy().pan_ticket_id)
        target.unlink()
        self.env.invalidate_all()
        self.assertTrue(returned.exists())
        self.assertFalse(returned.pan_ticket_id)
