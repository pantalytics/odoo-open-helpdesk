# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import models


class MailThread(models.AbstractModel):
    _inherit = "mail.thread"

    def _pan_follow_merge(self, route):
        """An answer about a ticket that became a lead goes to that lead."""
        model, thread_id, *rest = route = super()._pan_follow_merge(route)
        if model != "helpdesk.ticket" or not thread_id:
            return route
        lead = self.env[model].browse(thread_id).exists()._pan_goes_on_as_lead()
        if not lead:
            return route
        if self.env.context.get("pan_automatic_mail") != "reply":
            lead._pan_ask_to_read()
        return ("crm.lead", lead.id, *rest)
