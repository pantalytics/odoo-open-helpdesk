# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
{
    "name": "Helpdesk Pro: courses",
    "summary": "eLearning courses on the page of a helpdesk team",
    "version": "19.0.1.0.0",
    "category": "After-Sales",
    "author": "Pantalytics",
    "website": "https://github.com/pantalytics/odoo-open-helpdesk",
    "license": "LGPL-3",
    "depends": ["pan_helpdesk_website", "website_slides"],
    "data": [
        "views/helpdesk_ticket_team_views.xml",
        "views/website_templates.xml",
    ],
    "installable": True,
    "auto_install": True,
}
