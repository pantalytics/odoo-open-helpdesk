# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import models


class StockMove(models.Model):
    _inherit = "stock.move"

    def _pan_returnable(self):
        """What was delivered, minus what came back or is on its way back."""
        self.ensure_one()
        returned = sum(
            move.product_uom._compute_quantity(
                move.quantity if move.state == "done" else move.product_uom_qty,
                self.product_uom,
            )
            for move in self.returned_move_ids
            if move.state != "cancel"
        )
        return max(self.product_uom.round(self.quantity - returned), 0)
