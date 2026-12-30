# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import api, fields, models


class HelpdeskTicket(models.Model):
    _inherit = "helpdesk.ticket"

    pan_can_repair = fields.Boolean(
        compute="_compute_pan_can_repair", groups="base.group_user"
    )
    pan_repair_count = fields.Integer(
        string="Repairs", compute="_compute_pan_repair_count", groups="base.group_user"
    )

    @api.depends("team_id.pan_use_repairs")
    @api.depends_context("uid")
    def _compute_pan_can_repair(self):
        allowed = self.env["repair.order"].has_access("create")
        for ticket in self:
            ticket.pan_can_repair = allowed and ticket.team_id.pan_use_repairs

    @api.depends_context("uid")
    def _compute_pan_repair_count(self):
        self._pan_link_count("pan_repair_count", "repair.order")

    @api.model
    def _pan_link_models(self):
        repairs = [("state", "!=", "cancel")]
        return {**super()._pan_link_models(), "repair.order": repairs}

    def _pan_repair_values(self):
        """What a new repair order starts with."""
        self.ensure_one()
        product = self.product_id
        if product.type != "consu":
            product = product.browse()
        returns = self.env["stock.picking"].search(
            self._pan_link_domain("stock.picking"), order="id desc"
        )
        if product:
            returns = returns.filtered(lambda p: product in p.move_ids.product_id)
        returned = returns[:1]
        if not product and len(returned.move_ids.product_id) == 1:
            product = returned.move_ids.product_id
        types = self.env["stock.picking.type"].search(
            [
                ("code", "=", "repair_operation"),
                ("company_id", "=", self.company_id.id),
            ]
        )
        here = types.filtered(
            lambda t: t.warehouse_id == returned.picking_type_id.warehouse_id
        )
        lots = returned.move_ids.filtered(lambda m: m.product_id == product).lot_ids
        if product and not returned and self.partner_id:
            lots = self._pan_delivered_lots(product)
        return {
            "pan_ticket_id": self.id,
            "company_id": self.company_id.id,
            "partner_id": self.partner_id.id,
            "product_id": product.id,
            "picking_id": returned.id,
            "picking_type_id": (here or types)[:1].id,
            "lot_id": lots.id if len(lots) == 1 else False,
        }

    def _pan_delivered_lots(self, product):
        """The lots of it this customer got. With one the ticket is about that one."""
        deliveries = self.env["stock.picking"]._search(self._pan_delivery_domain())
        lines = self.env["stock.move.line"].search(
            [
                ("product_id", "=", product.id),
                ("lot_id", "!=", False),
                ("picking_id", "in", deliveries),
            ]
        )
        return lines.lot_id

    def action_pan_repair(self):
        self._pan_check_service("pan_use_repairs")
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Repair"),
            "res_model": "repair.order",
            "views": [(False, "form")],
            "context": {"pan_repair_ticket_id": self.id},
        }

    def action_pan_repairs(self):
        return self._pan_link_action("repair.order", self.env._("Repairs"))
