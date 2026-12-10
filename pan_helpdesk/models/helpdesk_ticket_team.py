# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import models


class HelpdeskTicketTeam(models.Model):
    _inherit = "helpdesk.ticket.team"

    def pan_ticket_from_mail(self, msg_dict, custom_values=None):
        """Make a ticket of this team from a parsed mail.

        The seam for a mail module that fetches mail itself (Mail Pro) rather
        than through Odoo's alias gateway. ``msg_dict`` is the shape
        ``mail.thread.message_parse`` returns. It takes the same road as a
        mail to the team's alias: ``helpdesk.ticket.message_new``.
        """
        self.ensure_one()
        values = {"team_id": self.id}
        values.update(custom_values or {})
        return self.env["helpdesk.ticket"].message_new(msg_dict, values)
