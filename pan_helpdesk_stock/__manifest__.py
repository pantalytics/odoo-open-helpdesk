# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
{
    "name": "Helpdesk Pro: Returns",
    "summary": "Take products back from a ticket",
    "version": "19.0.1.0.0",
    "category": "After-Sales",
    "author": "Pantalytics",
    "website": "https://github.com/pantalytics/odoo-open-helpdesk",
    "license": "LGPL-3",
    "depends": [
        "pan_helpdesk",
        "helpdesk_product",
        "stock",
    ],
    "data": [
        "views/helpdesk_ticket_team_views.xml",
        "views/helpdesk_ticket_views.xml",
        "views/stock_picking_views.xml",
        "wizard/stock_picking_return_views.xml",
    ],
    "auto_install": ["pan_helpdesk", "stock"],
    "installable": True,
}
