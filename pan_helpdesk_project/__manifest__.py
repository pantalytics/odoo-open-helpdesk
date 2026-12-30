# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
{
    "name": "Helpdesk Pro Project",
    "summary": "Make a task from a ticket and a ticket from a task",
    "version": "19.0.1.0.0",
    "category": "After-Sales",
    "author": "Pantalytics",
    "website": "https://github.com/pantalytics/odoo-open-helpdesk",
    "license": "LGPL-3",
    "depends": ["pan_helpdesk", "helpdesk_mgmt_project", "project"],
    "data": [
        "security/ir.model.access.csv",
        "wizard/pan_helpdesk_create_task_views.xml",
        "views/helpdesk_ticket_views.xml",
    ],
    "auto_install": ["pan_helpdesk", "project"],
    "installable": True,
}
