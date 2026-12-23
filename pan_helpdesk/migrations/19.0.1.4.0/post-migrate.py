# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
import logging

from odoo import SUPERUSER_ID, api
from odoo.tools import parse_version

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    """Say on each team that pre-migrate.py hid that it did."""
    if parse_version(version) >= parse_version("19.0.1.3.0"):
        return
    env = api.Environment(cr, SUPERUSER_ID, {"active_test": False})
    teams = env["helpdesk.ticket.team"].search([("pan_portal_visible", "=", False)])
    for team in teams:
        team.message_post(
            body=env._(
                "This team was not in the portal's form, so since this upgrade its "
                "tickets are not in the portal either. Switch on 'Customers see its "
                "tickets' if customers may follow them there."
            )
        )
    if teams:
        _logger.info("Not in the portal after this upgrade: teams %s", teams.ids)
