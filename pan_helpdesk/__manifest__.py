# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
{
    "name": "Helpdesk Pro",
    "summary": "Customer tickets from email and the portal, with teams, SLA deadlines, automatic assignment, ratings and canned replies",
    "version": "19.0.1.7.0",
    "category": "After-Sales",
    "author": "Pantalytics",
    "website": "https://github.com/pantalytics/odoo-open-helpdesk",
    "description": """
<h3>Open source and community</h3>
<p>Open Helpdesk is open source (LGPL-3). Discuss, report issues and contribute on GitHub:</p>
<ul>
<li><a href="https://github.com/pantalytics/odoo-open-helpdesk" target="_blank">Repository</a></li>
<li><a href="https://github.com/pantalytics/odoo-open-helpdesk/issues" target="_blank">Issues</a></li>
<li><a href="https://github.com/pantalytics/odoo-open-helpdesk/discussions" target="_blank">Discussions</a></li>
<li><a href="https://github.com/pantalytics/odoo-open-helpdesk/pulls" target="_blank">Pull requests</a></li>
<li><a href="https://github.com/pantalytics/odoo-open-helpdesk/blob/19.0/CONTRIBUTING.md" target="_blank">CONTRIBUTING.md</a></li>
</ul>
""",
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
        "views/menus.xml",
        "security/pan_helpdesk_report_security.xml",
        "views/pan_helpdesk_ticket_report_views.xml",
        "views/helpdesk_sla_report_views.xml",
        "views/rating_rating_views.xml",
        "views/res_users_views.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "pan_helpdesk/static/src/my_numbers/*",
            "pan_helpdesk/static/src/ticket_form/*",
        ],
    },
    "pre_init_hook": "pre_init_hook",
    "post_init_hook": "post_init_hook",
    "uninstall_hook": "uninstall_hook",
    "installable": True,
    "application": True,
}
