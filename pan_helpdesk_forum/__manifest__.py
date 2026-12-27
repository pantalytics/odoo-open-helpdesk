# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
{
    "name": "Helpdesk Pro: forum",
    "summary": "Forums on the page of a helpdesk team, tickets to and from the forum",
    "version": "19.0.1.0.0",
    "category": "After-Sales",
    "author": "Pantalytics",
    "website": "https://github.com/pantalytics/odoo-open-helpdesk",
    "license": "LGPL-3",
    "depends": ["pan_helpdesk_website", "website_forum"],
    "data": [
        "security/ir.model.access.csv",
        "wizard/share_on_forum_views.xml",
        "views/helpdesk_views.xml",
        "views/website_templates.xml",
    ],
    "installable": True,
    "auto_install": True,
}
