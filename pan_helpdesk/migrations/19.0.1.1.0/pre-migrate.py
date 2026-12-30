# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).


def migrate(cr, version):
    """The columns of new stored fields on tables the SLA cron writes.

    Made here without touching a row, so the upgrade does not fill them next to
    a running cron. An older ticket shows a phone once its contact changes.
    """
    cr.execute(
        "ALTER TABLE helpdesk_ticket ADD COLUMN IF NOT EXISTS pan_partner_phone varchar"
    )
    cr.execute(
        "ALTER TABLE helpdesk_ticket_sla "
        "ADD COLUMN IF NOT EXISTS pan_reached_date timestamp"
    )
