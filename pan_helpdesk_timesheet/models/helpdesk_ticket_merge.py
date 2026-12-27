# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import models


class HelpdeskTicketMerge(models.TransientModel):
    _inherit = "helpdesk.ticket.merge"

    def merge_tickets(self):
        """The hours go along to the ticket that stays."""
        tickets = self.ticket_ids
        result = super().merge_tickets()
        kept = self.dst_ticket_id.sudo()
        lines = (tickets - self.dst_ticket_id).sudo().timesheet_ids
        if lines:
            if not kept.project_id:
                kept.project_id = lines.project_id[:1]
            lines.ticket_id = kept
            kept._constrains_project_timesheets()
        return result
