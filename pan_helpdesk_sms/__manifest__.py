# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
{
    "name": "Helpdesk Pro SMS",
    "summary": "Text the customer when a ticket reaches a stage",
    "version": "19.0.1.0.0",
    "category": "After-Sales",
    "author": "Pantalytics",
    "website": "https://github.com/pantalytics/odoo-open-helpdesk",
    "license": "LGPL-3",
    "depends": [
        "pan_helpdesk",
        "sms",
    ],
    "data": [
        "security/ir.model.access.csv",
        "security/pan_helpdesk_sms_security.xml",
        "data/sms_template_data.xml",
        "views/helpdesk_ticket_stage_views.xml",
    ],
    "auto_install": ["pan_helpdesk", "sms"],
    "installable": True,
}
