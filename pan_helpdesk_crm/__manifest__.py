# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
{
    "name": "Helpdesk Pro CRM",
    "summary": "Make a lead or an opportunity from a ticket, and keep the customer's answers with it",
    "version": "19.0.1.0.0",
    "category": "After-Sales",
    "author": "Pantalytics",
    "website": "https://github.com/pantalytics/odoo-open-helpdesk",
    "license": "LGPL-3",
    "depends": ["pan_helpdesk", "helpdesk_mgmt_crm", "crm"],
    "data": [
        "security/ir.model.access.csv",
        "wizard/helpdesk_ticket_create_lead_views.xml",
        "views/helpdesk_ticket_views.xml",
    ],
    "auto_install": ["pan_helpdesk", "crm"],
    "installable": True,
}
