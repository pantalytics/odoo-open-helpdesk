# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
{
    "name": "Helpdesk Pro Timesheets",
    "summary": "Time on tickets, prepaid hours and billing from the sales order",
    "version": "19.0.1.0.0",
    "category": "After-Sales",
    "author": "Pantalytics",
    "website": "https://github.com/pantalytics/odoo-open-helpdesk",
    "license": "LGPL-3",
    "depends": [
        "pan_helpdesk",
        "pan_helpdesk_project",
        "helpdesk_mgmt_timesheet",
        "helpdesk_mgmt_timesheet_sale",
        "helpdesk_mgmt_sale",
    ],
    "data": [
        "views/helpdesk_ticket_team_views.xml",
        "views/helpdesk_ticket_views.xml",
        "views/portal_templates.xml",
        "views/sale_order_views.xml",
    ],
    "installable": True,
}
