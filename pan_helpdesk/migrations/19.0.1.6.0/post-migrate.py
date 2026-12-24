# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import SUPERUSER_ID, api
from odoo.addons.pan_helpdesk import hooks, own_texts


def migrate(cr, version):
    """There is Dutch now. It comes in after this, where there is none."""
    env = api.Environment(cr, SUPERUSER_ID, {})
    own_texts.keep(env)
    hooks.correct_dutch(env)
    hooks.speak_own_language(env)
