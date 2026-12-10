# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
{
    "name": "Helpdesk Pro",
    "summary": "A helpdesk a small team can switch to: tickets from mail, SLAs on working hours with warnings, a queue sorted by deadline, canned replies",
    "version": "19.0.1.0.0",
    "category": "After-Sales",
    "author": "Pantalytics",
    "website": "https://github.com/pantalytics/pan_helpdesk",
    "license": "LGPL-3",
    "depends": [
        "helpdesk_mgmt",
        "helpdesk_mgmt_sla",
        "helpdesk_mgmt_merge",
    ],
    "data": [
        "data/pan_helpdesk_data.xml",
        "data/pan_helpdesk_cron.xml",
        "views/helpdesk_sla_views.xml",
        "views/helpdesk_ticket_views.xml",
    ],
    "installable": True,
    "application": False,
}
