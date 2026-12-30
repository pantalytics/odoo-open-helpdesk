# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).


def uninstall_hook(env):
    """The channel Chat stays: tickets have it."""
    env["ir.model.data"].search(
        [
            ("module", "=", "pan_helpdesk_livechat"),
            ("model", "=", "helpdesk.ticket.channel"),
        ]
    ).unlink()
