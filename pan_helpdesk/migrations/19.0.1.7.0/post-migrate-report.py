# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
import logging
import time

from odoo import SUPERUSER_ID, api

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    """The working hours of Tickets Analysis, for the tickets from before."""
    started = time.monotonic()
    env = api.Environment(cr, SUPERUSER_ID, {})
    tickets = env["helpdesk.ticket"]._pan_fill_times()
    _logger.info(
        "Working hours of %s tickets in %.1f s", tickets, time.monotonic() - started
    )
