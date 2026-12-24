# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import fields, models
from odoo.exceptions import AccessError


class HelpdeskTicket(models.Model):
    """What the screens say, in the language of who reads it."""

    _inherit = "helpdesk.ticket"

    partner_id = fields.Many2one(string="Customer")
    partner_name = fields.Char(string="Contact person")
    # On the phone the subject says it all.
    description = fields.Html(required=False)

    def _pan_reader_lang(self, customer=False):
        """The language of the customer, or of the colleague who acts on this ticket."""
        ticket = self.sudo()[:1]
        reader = ticket.partner_id if customer else ticket._pan_who_acts()
        lang = reader.lang or ticket.company_id.partner_id.lang or self.env.lang
        return self.env["res.lang"]._get_code(lang) or "en_US"

    def assign_to_me(self):
        self.ensure_one()
        if self.team_id and self.env.user not in self.team_id.user_ids:
            raise AccessError(
                self.env._(
                    "You are not in the team %s, so you cannot take this ticket.",
                    self.team_id.display_name,
                )
            )
        return super().assign_to_me()

    def action_open_duplicate_wizard(self):
        action = super().action_open_duplicate_wizard()
        return {**action, "name": self.env._("Mark as duplicate")}

    def action_view_duplicates(self):
        action = super().action_view_duplicates()
        return {**action, "name": self.env._("Duplicates")}

    def action_view_ticket_rating(self):
        action = super().action_view_ticket_rating()
        return {**action, "name": self.env._("Rating")}
