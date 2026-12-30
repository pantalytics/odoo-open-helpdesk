# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import models


class HelpdeskTicketMerge(models.TransientModel):
    _inherit = "helpdesk.ticket.merge"

    def merge_tickets(self):
        """The visits go along to the ticket that stays."""
        tickets = self.ticket_ids
        result = super().merge_tickets()
        merged = tickets - self.dst_ticket_id
        merged.sudo().fsm_order_ids.ticket_id = self.dst_ticket_id
        return result
