# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import api, models


class AccountAnalyticLine(models.Model):
    _inherit = "account.analytic.line"

    @api.depends("ticket_id.sale_line_id")
    def _compute_so_line(self):
        """Hours that are there already go along to the order somebody picks later."""
        before = self.so_line._origin
        result = super()._compute_so_line()
        # The line they were on does not hear of it: its lines leave out timesheets.
        for name in ("qty_delivered", "remaining_hours"):
            self.env.add_to_compute(
                self.env["sale.order.line"]._fields[name],
                before | self.so_line._origin,
            )
        return result
