# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
{
    "name": "Helpdesk Pro: Coupons",
    "summary": "Give the customer of a ticket a coupon",
    "version": "19.0.1.0.0",
    "category": "After-Sales",
    "author": "Pantalytics",
    "website": "https://github.com/pantalytics/odoo-open-helpdesk",
    "license": "LGPL-3",
    "depends": [
        "pan_helpdesk",
        "loyalty",
    ],
    "data": [
        "security/ir.model.access.csv",
        "views/helpdesk_ticket_team_views.xml",
        "views/helpdesk_ticket_views.xml",
        "views/loyalty_card_views.xml",
        "wizard/pan_helpdesk_coupon_views.xml",
    ],
    "auto_install": ["pan_helpdesk", "loyalty"],
    "installable": True,
}
