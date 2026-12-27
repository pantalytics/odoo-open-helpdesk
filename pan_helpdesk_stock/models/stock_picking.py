# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import api, fields, models
from odoo.fields import Domain


class StockPicking(models.Model):
    _inherit = "stock.picking"

    pan_ticket_id = fields.Many2one(
        "helpdesk.ticket",
        string="Ticket",
        copy=False,
        readonly=True,
        prefetch=False,
        index="btree_not_null",
        groups="base.group_user",
    )

    @api.depends_context("pan_show_origin")
    def _compute_display_name(self):
        """To choose a delivery by its sales order."""
        super()._compute_display_name()
        if self.env.context.get("pan_show_origin"):
            for picking in self.filtered("origin"):
                picking.display_name = f"{picking.display_name} ({picking.origin})"

    @api.model
    def _search_display_name(self, operator, value):
        domain = super()._search_display_name(operator, value)
        if self.env.context.get("pan_show_origin") and operator == "ilike":
            domain = Domain(domain) | Domain("origin", operator, value)
        return domain

    def _create_backorder_picking(self):
        """Half of it came back: the other half is for the same ticket."""
        backorder = super()._create_backorder_picking()
        if self.pan_ticket_id:
            backorder.pan_ticket_id = self.pan_ticket_id
        return backorder
