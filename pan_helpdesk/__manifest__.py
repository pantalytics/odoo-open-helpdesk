# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
{
    "name": "Helpdesk Pro",
    "summary": "Customer tickets from email and the portal, with teams, SLA deadlines, automatic assignment, ratings and canned replies",
    "version": "19.0.1.5.0",
    "category": "After-Sales",
    "author": "Pantalytics",
    "website": "https://github.com/pantalytics/odoo-open-helpdesk",
    "license": "LGPL-3",
    "depends": [
        "helpdesk_mgmt",
        "helpdesk_mgmt_sla",
        "helpdesk_mgmt_merge",
        "helpdesk_mgmt_rating",
        "helpdesk_ticket_close_inactive",
        "helpdesk_ticket_partner_response",
    ],
    "data": [
        "security/ir.model.access.csv",
        "security/pan_helpdesk_security.xml",
        "data/pan_helpdesk_data.xml",
        "data/pan_helpdesk_cron.xml",
        "views/helpdesk_sla_views.xml",
        "views/helpdesk_ticket_team_views.xml",
        "views/helpdesk_ticket_views.xml",
        "views/portal_templates.xml",
        "views/res_config_settings_views.xml",
    ],
    "post_init_hook": "post_init_hook",
    "uninstall_hook": "uninstall_hook",
    "installable": True,
    "application": True,
}
