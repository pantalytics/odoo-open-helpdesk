# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import models


class HelpdeskTicketStage(models.Model):
    _inherit = "helpdesk.ticket.stage"

    def _pan_closes_as(self):
        """What the customer does with this button: `solved` or `withdrawn`, for the
        stages Odoo came with. Of another one only its name is known."""
        self.ensure_one()
        name = self.with_context(lang="en_US").name
        for xml_id, shipped, meaning in (
            ("helpdesk_ticket_stage_done", "Done", "solved"),
            ("helpdesk_ticket_stage_cancelled", "Cancelled", "withdrawn"),
        ):
            stage = self.env.ref(f"helpdesk_mgmt.{xml_id}", raise_if_not_found=False)
            if self == stage and name == shipped:
                return meaning
        return "other"
