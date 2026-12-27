# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
{
    "name": "Helpdesk Pro: Refunds",
    "summary": "Make a credit note from a ticket",
    "version": "19.0.1.0.0",
    "category": "After-Sales",
    "author": "Pantalytics",
    "website": "https://github.com/pantalytics/odoo-open-helpdesk",
    "license": "LGPL-3",
    "depends": [
        "pan_helpdesk",
        "helpdesk_product",
        "account",
    ],
    "data": [
        "views/helpdesk_ticket_team_views.xml",
        "views/helpdesk_ticket_views.xml",
        "views/account_move_views.xml",
        "wizard/account_move_reversal_views.xml",
    ],
    "auto_install": ["pan_helpdesk", "account"],
    "installable": True,
}
