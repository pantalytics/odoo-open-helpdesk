# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
{
    "name": "Helpdesk Pro: live chat",
    "summary": "Make a ticket from a live chat, by an agent or by a chatbot",
    "version": "19.0.1.0.0",
    "category": "After-Sales",
    "author": "Pantalytics",
    "website": "https://github.com/pantalytics/odoo-open-helpdesk",
    "license": "LGPL-3",
    "depends": ["pan_helpdesk", "im_livechat"],
    "data": [
        "data/helpdesk_ticket_channel_data.xml",
        "views/chatbot_script_step_views.xml",
        "views/helpdesk_ticket_team_views.xml",
        "views/helpdesk_ticket_views.xml",
        "views/im_livechat_channel_views.xml",
    ],
    "assets": {
        "web.assets_backend": ["pan_helpdesk_livechat/static/src/*"],
    },
    "uninstall_hook": "uninstall_hook",
    "installable": True,
    "auto_install": True,
}
