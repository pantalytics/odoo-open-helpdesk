# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
{
    "name": "Helpdesk Pro: Repairs",
    "summary": "Make a repair order from a ticket",
    "version": "19.0.1.0.0",
    "category": "After-Sales",
    "author": "Pantalytics",
    "website": "https://github.com/pantalytics/odoo-open-helpdesk",
    "license": "LGPL-3",
    "depends": [
        "pan_helpdesk",
        "pan_helpdesk_stock",
        "repair",
    ],
    "data": [
        "views/helpdesk_ticket_team_views.xml",
        "views/helpdesk_ticket_views.xml",
        "views/repair_order_views.xml",
    ],
    "auto_install": ["pan_helpdesk", "repair"],
    "installable": True,
}
