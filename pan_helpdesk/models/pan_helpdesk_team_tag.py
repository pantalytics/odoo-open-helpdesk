# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import fields, models


class PanHelpdeskTeamTag(models.Model):
    """Who of a team handles tickets with these tags (pan_assign_method `tags`)."""

    _name = "pan.helpdesk.team.tag"
    _description = "Helpdesk: members per tag"

    team_id = fields.Many2one(
        "helpdesk.ticket.team", required=True, index=True, ondelete="cascade"
    )
    tag_ids = fields.Many2many("helpdesk.ticket.tag", string="Tags", required=True)
    user_ids = fields.Many2many("res.users", string="Members", required=True)
