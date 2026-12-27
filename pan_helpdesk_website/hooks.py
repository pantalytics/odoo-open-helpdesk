# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).


def uninstall_hook(env):
    """Odoo's own form keeps running. Without this module nothing looks after what
    visitors send in, so it may not make tickets any longer."""
    env.ref("helpdesk_mgmt.model_helpdesk_ticket").write(
        {
            "website_form_access": False,
            "website_form_key": False,
            "website_form_label": False,
        }
    )
    env.cr.execute(
        """UPDATE ir_model_fields SET website_form_blacklisted = true
            WHERE model = 'helpdesk.ticket' AND NOT website_form_blacklisted"""
    )
