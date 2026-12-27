# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import fields, models


class HelpdeskTicketTeam(models.Model):
    _inherit = "helpdesk.ticket.team"

    pan_fieldservice = fields.Boolean(
        string="Field Service",
        default=True,
        help="Plan visits to the customer from the tickets of this team.",
    )

    def _pan_untouched_tickets(self, now, only=None):
        """A ticket that waits for a visit is not one nobody works on."""
        return [
            (ticket, since)
            for ticket, since in super()._pan_untouched_tickets(now, only)
            if not ticket.sudo()._pan_open_orders()
        ]
