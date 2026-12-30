# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import SUPERUSER_ID, api
from odoo.addons.pan_helpdesk.hooks import keep_old_inactive_warnings


def migrate(cr, version):
    """Nobody is warned a second time about closing."""
    keep_old_inactive_warnings(api.Environment(cr, SUPERUSER_ID, {}))
