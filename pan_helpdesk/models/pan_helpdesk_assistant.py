# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import api, models


class PanHelpdeskAssistant(models.AbstractModel):
    """The seam an AI module plugs into. This module answers nothing.

    An assistant module inherits this model and overrides the methods below.
    Nothing here calls out: without such a module every answer is empty and
    the helpdesk works the way it does without AI.
    """

    _name = "pan.helpdesk.assistant"
    _description = "Helpdesk assistant (seam for AI)"

    @api.model
    def _triage(self, ticket):
        """Values to write on a ticket that just came in by mail.

        Return a dict of field values (``category_id``, ``priority``,
        ``tag_ids``, ``team_id``, ``user_id`` ...) or an empty dict.
        """
        return {}

    @api.model
    def _suggest_reply(self, ticket):
        """A draft answer for the agent, as HTML, or False."""
        return False
