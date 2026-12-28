# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import Command
from odoo.addons.pan_helpdesk_stock.tests.common import ReturnCase
from odoo.exceptions import AccessError, UserError
from odoo.tests import Form, tagged


@tagged("post_install", "-at_install")
class TestRepair(ReturnCase):
    def _form(self, ticket=None):
        action = (ticket or self.ticket).with_user(self.keeper).action_pan_repair()
        return Form(
            self.env[action["res_model"]]
            .with_user(self.keeper)
            .with_context(**action["context"])
        )

    def test_repair(self):
        self.ticket.product_id = self.lamp
        repair = self._form().save()
        self.assertRecordValues(
            repair,
            [
                {
                    "pan_ticket_id": self.ticket.id,
                    "partner_id": self.customer.id,
                    "product_id": self.lamp.id,
                    "picking_id": False,
                    "company_id": self.ticket.company_id.id,
                }
            ],
        )
        self.assertIn(self.ticket.number, "".join(repair.message_ids.mapped("body")))
        note = self.ticket.message_ids[0]
        self.assertIn(repair.name, note.body)
        self.assertEqual(note.subtype_id, self.env.ref("mail.mt_note"))
        ticket = self.ticket.with_user(self.keeper)
        self.assertEqual(ticket.pan_repair_count, 1)
        self.assertEqual(ticket.action_pan_repairs()["res_id"], repair.id)
        repair.action_repair_cancel()
        ticket.invalidate_recordset()
        self.assertEqual(ticket.pan_repair_count, 0)

    def test_of_a_return(self):
        delivery = self._deliver({self.lamp: 1, self.chair: 1})
        returned = self._return(delivery, {self.lamp: 1})
        repair = self._form().save()
        self.assertEqual(repair.picking_id, returned)
        self.assertEqual(repair.product_id, self.lamp, "the one that came back")
        self.assertEqual(repair.partner_id, self.customer)
        self.ticket.product_id = self.chair
        repair = self._form().save()
        self.assertFalse(repair.picking_id, "a chair did not come back")

    def test_lot(self):
        drill = self.env["product.product"].create(
            {
                "name": "Drill",
                "type": "consu",
                "is_storable": True,
                "tracking": "serial",
            }
        )
        lots = self.env["stock.lot"].create(
            [{"name": name, "product_id": drill.id} for name in ("SN1", "SN2")]
        )
        self.ticket.product_id = drill
        self._deliver({drill: 1}, lots={drill: lots[0]})
        self.assertEqual(self._form().save().lot_id, lots[0])
        self._deliver({drill: 1}, lots={drill: lots[1]})
        self.assertFalse(self._form().save().lot_id, "one of two")

    def test_service_is_not_repaired(self):
        self.ticket.product_id = self.env["product.product"].create(
            {"name": "Advice", "type": "service"}
        )
        self.assertFalse(self._form().product_id)

    def test_what_comes_after_has_no_link(self):
        """The quotation of the repair and its transfers are not made by the ticket."""
        self.ticket.product_id = self.lamp
        repair = self._form().save()
        context = self.ticket.with_user(self.keeper).action_pan_repair()["context"]
        repair.sudo().with_context(**context).action_create_sale_order()
        repair.sudo().sale_order_id.with_context(**context).action_confirm()
        self.assertTrue(repair.sale_order_id)
        self.assertEqual(self.ticket.with_user(self.keeper).pan_return_count, 0)

    def test_another_company(self):
        other = self.env["res.company"].create({"name": "Second company"})
        self.keeper.company_ids |= other
        ticket = self.ticket.copy({"company_id": other.id, "team_id": self.team.id})
        ticket = ticket.with_context(allowed_company_ids=(self.env.company | other).ids)
        action = ticket.with_user(self.keeper).action_pan_repair()
        repair = Form(
            self.env["repair.order"]
            .with_user(self.keeper)
            .with_context(
                **action["context"],
                allowed_company_ids=(self.env.company | other).ids,
            )
        ).save()
        self.assertEqual(repair.company_id, other)
        self.assertEqual(repair.picking_type_id.company_id, other)
        with self.assertRaisesRegex(UserError, "another company"):
            self.env["repair.order"].create(
                {"product_id": self.lamp.id, "pan_ticket_id": ticket.id}
            )

    def test_rights_and_switch(self):
        self._form().save()
        ticket = self.ticket.with_user(self.clerk)
        self.assertFalse(ticket.pan_can_repair)
        self.assertEqual(Form(ticket).pan_repair_count, 0)
        with self.assertRaises(AccessError):
            self.env["repair.order"].with_user(self.clerk).create(
                {"pan_ticket_id": ticket.id}
            )
        ticket = self.ticket.with_user(self.keeper)
        self.assertTrue(ticket.pan_can_repair)
        self.team.pan_use_repairs = False
        self.assertFalse(ticket.pan_can_repair)
        with self.assertRaisesRegex(UserError, "Switched off"):
            ticket.action_pan_repair()
        with self.assertRaisesRegex(UserError, "Switched off"):
            self.env["repair.order"].with_user(self.keeper).create(
                {"pan_ticket_id": ticket.id}
            )

    def test_merge_copy_delete(self):
        repair = self._form().save()
        target = self.ticket.copy()
        self.env["helpdesk.ticket.merge"].sudo().with_context(
            active_ids=target.ids
        ).create(
            {
                "ticket_ids": [Command.set((self.ticket | target).ids)],
                "dst_ticket_id": target.id,
            }
        ).merge_tickets()
        self.assertEqual(repair.pan_ticket_id, target)
        self.assertFalse(repair.copy().pan_ticket_id)
        target.unlink()
        self.env.invalidate_all()
        self.assertFalse(repair.exists().pan_ticket_id)
