# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError


class HelpdeskTicket(models.Model):
    """What the screens say, in the language of who reads it."""

    _inherit = "helpdesk.ticket"

    partner_id = fields.Many2one(string="Customer")
    partner_name = fields.Char(string="Contact person")
    # On the phone the subject says it all.
    description = fields.Html(required=False)

    @api.onchange("partner_id")
    def _onchange_partner_id(self):
        super()._onchange_partner_id()
        self._pan_no_company_as_person()

    @api.depends("partner_id")
    def _compute_partner_name(self):
        super()._compute_partner_name()
        self._pan_no_company_as_person()

    def _pan_no_company_as_person(self):
        """OCA fills in the name of the customer, and a company is no person. The
        mails greet the customer by name when there is no contact person."""
        for ticket in self:
            company = ticket.partner_id
            if company.is_company and ticket.partner_name == company.name:
                ticket.partner_name = False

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
        taken_by = self.user_id - self.env.user
        if taken_by:  # the button was on a screen from before
            raise UserError(self.env._("%s already has this ticket.", taken_by.name))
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
