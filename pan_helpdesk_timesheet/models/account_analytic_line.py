# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import api, models


class AccountAnalyticLine(models.Model):
    _inherit = "account.analytic.line"

    @api.depends("ticket_id.sale_line_id")
    def _compute_so_line(self):
        """Hours that are there already go along to the order somebody picks later."""
        before = self.so_line._origin
        was = {
            line: line.so_line
            for line in self.sudo()
            if line.ticket_id and line.so_line
        }
        result = super()._compute_so_line()
        for line, order_line in was.items():
            # Worked on that order. That the ticket went to a project that is not
            # billable is no reason to give these hours away.
            same = (
                order_line.order_partner_id.commercial_partner_id
                == line.ticket_id.partner_id.commercial_partner_id
            )
            # The ticket moves first, its hours a moment later.
            bills = line.project_id.allow_billable and line.ticket_id.allow_billable
            if same and not line.so_line and not bills:
                line.so_line = order_line
        # The line they were on does not hear of it: its lines leave out timesheets.
        for name in ("qty_delivered", "remaining_hours"):
            self.env.add_to_compute(
                self.env["sale.order.line"]._fields[name],
                before | self.so_line._origin,
            )
        return result
