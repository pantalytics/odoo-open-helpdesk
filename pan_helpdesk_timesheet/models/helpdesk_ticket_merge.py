# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import models


class HelpdeskTicketMerge(models.TransientModel):
    _inherit = "helpdesk.ticket.merge"

    def merge_tickets(self):
        """The hours go along to the ticket that stays, and stay on the order they
        are billed to."""
        tickets = self.ticket_ids
        result = super().merge_tickets()
        kept = self.dst_ticket_id.sudo()
        lines = (tickets - self.dst_ticket_id).sudo().timesheet_ids
        if lines:
            orders = {
                line: line.so_line
                for line in lines
                if line.so_line and line._is_not_billed()
            }
            if orders and not kept.sale_line_id and not kept.timesheet_ids:
                kept.sale_line_id = next(iter(orders.values()))
            if not kept.project_id:
                kept.project_id = lines.project_id[:1]
            lines.ticket_id = kept
            kept._constrains_project_timesheets()
            for line, order_line in orders.items():
                if line.so_line != order_line:
                    # As if picked by hand, or the next change moves it after all.
                    line.write({"so_line": order_line.id, "is_so_line_edited": True})
        return result
