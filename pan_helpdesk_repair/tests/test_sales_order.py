# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import Command
from odoo.addons.pan_helpdesk_stock.tests.common import ReturnCase
from odoo.tests import new_test_user, tagged


@tagged("post_install", "-at_install")
class TestSalesOrder(ReturnCase):
    """The sales orders on a ticket narrow what can be refunded and returned. Tested
    here: Repairs comes with Sales, Inventory and Invoicing."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        if "sale_order_ids" not in cls.env["helpdesk.ticket"]._fields:
            cls.skipTest(cls, "helpdesk_mgmt_sale is not installed")
        cls.lamp.invoice_policy = "order"
        cls.orders = cls.env["sale.order"].create(
            [
                {
                    "partner_id": cls.customer.id,
                    "order_line": [
                        Command.create({"product_id": cls.lamp.id, "price_unit": 10})
                    ],
                }
                for _i in range(3)
            ]
        )
        cls.orders.action_confirm()
        for picking in cls.orders.picking_ids:
            picking.move_ids.quantity = 1
            picking.move_ids.picked = True
            picking.button_validate()

    def test_return(self):
        window = self._window()
        self.assertFalse(window.picking_id)
        self.ticket.sale_order_ids = self.orders[1]
        window = self._window()
        self.assertEqual(window.picking_id, self.orders[1].picking_ids)
        Picking = self.env["stock.picking"].with_context(pan_show_origin=True)
        [(found, name)] = Picking.name_search(self.orders[2].name)
        self.assertEqual(found, self.orders[2].picking_ids.id)
        self.assertIn(self.orders[2].name, name)

    def test_order_without_delivery(self):
        """Then all of the customer's: an empty list would be a dead end."""
        self.ticket.sale_order_ids = self.orders[1].copy()
        self.assertFalse(self._window().picking_id)
        domain = self._window().pan_delivery_domain
        self.assertEqual(
            self.env["stock.picking"].search(domain), self.orders.picking_ids
        )

    def test_refund(self):
        if "pan_can_refund" not in self.env["helpdesk.ticket"]._fields:
            self.skipTest("pan_helpdesk_account is not installed")
        if not self.env["account.journal"].search_count([("type", "=", "sale")]):
            self.skipTest("no chart of accounts")
        biller = new_test_user(
            self.env,
            "biller",
            "helpdesk_mgmt.group_helpdesk_user,account.group_account_invoice",
        )
        invoices = [order._create_invoices() for order in self.orders]
        for invoice in invoices:
            invoice.action_post()
        self.ticket.sale_order_ids = self.orders[1]
        action = self.ticket.with_user(biller).action_pan_refund()
        wizard = (
            self.env["account.move.reversal"]
            .with_user(biller)
            .with_context(**action["context"])
            .create({})
        )
        self.assertEqual(wizard.move_ids, invoices[1])
