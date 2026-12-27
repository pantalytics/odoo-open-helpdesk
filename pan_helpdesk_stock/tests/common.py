# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import Command
from odoo.addons.pan_helpdesk.tests.common import HelpdeskCase
from odoo.tests import Form, new_test_user


class ReturnCase(HelpdeskCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        agent = "helpdesk_mgmt.group_helpdesk_user"
        cls.keeper = new_test_user(cls.env, "keeper", f"{agent},stock.group_stock_user")
        cls.clerk = new_test_user(cls.env, "clerk", agent)
        cls.warehouse = cls.env["stock.warehouse"].search(
            [("company_id", "=", cls.env.company.id)], limit=1
        )
        cls.lamp, cls.chair = cls.env["product.product"].create(
            [
                {"name": name, "type": "consu", "is_storable": True}
                for name in ("Lamp", "Chair")
            ]
        )
        cls.ticket = cls.env["helpdesk.ticket"].create(
            {
                "name": "Lamp broken",
                "team_id": cls.team.id,
                "partner_id": cls.customer.id,
            }
        )

    @classmethod
    def _deliver(cls, quantities, partner=None, done=True, warehouse=None, lots=None):
        type_out = (warehouse or cls.warehouse).out_type_id
        partner = partner or cls.customer
        customers = cls.env.ref("stock.stock_location_customers")
        picking = cls.env["stock.picking"].create(
            {
                "picking_type_id": type_out.id,
                "partner_id": partner.id,
                "location_id": type_out.default_location_src_id.id,
                "location_dest_id": customers.id,
                "move_ids": [
                    Command.create(
                        {
                            "company_id": type_out.company_id.id,
                            "product_id": product.id,
                            "product_uom_qty": quantity,
                            "location_id": type_out.default_location_src_id.id,
                            "location_dest_id": customers.id,
                        }
                    )
                    for product, quantity in quantities.items()
                ],
            }
        )
        picking.action_confirm()
        for move in picking.move_ids:
            if lot := (lots or {}).get(move.product_id):
                move.move_line_ids.unlink()
                move.move_line_ids = [
                    Command.create(
                        {
                            "product_id": move.product_id.id,
                            "lot_id": lot.id,
                            "quantity": move.product_uom_qty,
                            "picking_id": picking.id,
                        }
                    )
                ]
            else:
                move.quantity = move.product_uom_qty
            move.picked = True
        if done:
            picking.button_validate()
        return picking

    def _window(self, ticket=None):
        action = (ticket or self.ticket).with_user(self.keeper).action_pan_return()
        return Form(
            self.env[action["res_model"]]
            .with_user(self.keeper)
            .with_context(**action["context"])
        )

    def _wizard(self, delivery, quantities=None, ticket=None):
        """As an RPC caller makes one, past what the window offers."""
        wizard = (
            self.env["stock.return.picking"]
            .with_user(self.keeper)
            .with_context(pan_return_ticket_id=(ticket or self.ticket).id)
            .create({"picking_id": delivery.id})
        )
        for line in wizard.product_return_moves:
            if quantities is not None:
                line.quantity = quantities.get(line.product_id, 0)
        return wizard

    def _return(self, delivery, quantities=None, ticket=None):
        action = self._wizard(delivery, quantities, ticket).action_create_returns()
        return self.env["stock.picking"].browse(action["res_id"])
