# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo.addons.pan_helpdesk_website.controllers.main import HelpdeskWebsite
from odoo.fields import Domain
from odoo.http import request
from odoo.tools import escape_psql

SHOWN = {False: 5, True: 10}  # the latest, and what a search finds


class HelpdeskForum(HelpdeskWebsite):
    def _pan_team_page_values(self, team, search):
        """The questions on the forums of the team, as this visitor may see them."""
        values = super()._pan_team_page_values(team, search)
        Forum = request.env["forum.forum"]
        forums = Forum.search(
            Domain("id", "in", team.sudo().pan_forum_ids.ids)
            & Domain(request.website.website_domain())
        )
        domain = Domain(
            [
                ("forum_id", "in", forums.ids),
                ("parent_id", "=", False),
                ("state", "=", "active"),
                ("can_view", "=", True),
            ]
        )
        for word in escape_psql(search).split():
            domain &= Domain("name", "ilike", word) | Domain("content", "ilike", word)
        posts = request.env["forum.post"].search(
            domain, order="last_activity_date desc", limit=SHOWN[bool(search)]
        )
        values.update(
            forums=forums,
            forum_posts=posts,
            help_center=values["help_center"] or bool(forums),
            found=values["found"] or bool(posts),
        )
        return values
