# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo.tools import parse_version


def migrate(cr, version):
    """Which teams customers see, for a database from before that could be chosen.

    A team that is not in the portal's form starts hidden: it may be one for
    colleagues only, and hiding is what somebody can undo.
    """
    if parse_version(version) >= parse_version("19.0.1.3.0"):
        return
    cr.execute(
        "ALTER TABLE helpdesk_ticket_team "
        "ADD COLUMN IF NOT EXISTS pan_portal_visible boolean"
    )
    cr.execute(
        "UPDATE helpdesk_ticket_team "
        "SET pan_portal_visible = coalesce(show_in_portal, false)"
    )
