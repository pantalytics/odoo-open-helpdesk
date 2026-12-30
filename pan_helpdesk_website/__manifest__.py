# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
{
    "name": "Helpdesk Pro: website",
    "summary": "A page per helpdesk team with a form for visitors without a login",
    "version": "19.0.1.0.0",
    "category": "After-Sales",
    "author": "Pantalytics",
    "website": "https://github.com/pantalytics/odoo-open-helpdesk",
    "license": "LGPL-3",
    "depends": ["pan_helpdesk", "website"],
    "data": [
        "data/website_form_data.xml",
        "views/helpdesk_ticket_team_views.xml",
        "views/website_templates.xml",
    ],
    "assets": {
        "website.website_builder_assets": [
            "pan_helpdesk_website/static/src/js/form_editor.js",
        ],
    },
    "uninstall_hook": "uninstall_hook",
    "installable": True,
    "auto_install": True,
}
