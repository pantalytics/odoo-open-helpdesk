# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import models


class ResUsers(models.Model):
    _inherit = "res.users"

    def _init_store_data(self, store):
        super()._init_store_data(store)
        store.add_global_values(
            pan_can_create_ticket=self.env["helpdesk.ticket"].has_access("create")
            and self.env.user._is_internal()
        )
