# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import api, models

# What every form may fill in. The rest of the whitelist (data/website_form_data.xml)
# only when the team put it on its form.
BASIC_FIELDS = {
    "name",
    "description",
    "partner_name",
    "partner_email",
    "pan_partner_phone",
    "team_id",
}


class IrModel(models.Model):
    _inherit = "ir.model"

    @api.model
    def get_authorized_fields(self, model_name, property_origins):
        """No properties that point at a record: any id could be sent in, and the
        editor would write the names of the records on a public page."""
        result = super().get_authorized_fields(model_name, property_origins)
        if model_name != "helpdesk.ticket":
            return result
        return {
            name: field
            for name, field in result.items()
            if "_property" not in field or not field.get("comodel")
        }

    def _get_form_writable_fields(self, property_origins=None):
        result = super()._get_form_writable_fields(property_origins)
        if self.model != "helpdesk.ticket" or property_origins is None:
            return result
        teams = self.env["helpdesk.ticket.team"].sudo()
        team = teams._pan_published_team(property_origins.get("team_id"))
        allowed = BASIC_FIELDS | team._pan_form_field_names()
        return {name: field for name, field in result.items() if name in allowed}
