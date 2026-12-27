# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import http
from odoo.http import request
from odoo.tools.translate import LazyTranslate

_lt = LazyTranslate(__name__)


class HelpdeskWebsite(http.Controller):
    def _pan_teams(self):
        teams = request.env["helpdesk.ticket.team"].sudo()
        return teams.search(teams._pan_website_domain())

    def _pan_team_of(self, slug):
        """The team of this page. One that is not published only for who edits it."""
        _name, team_id = request.env["ir.http"]._unslug(slug)
        teams = request.env["helpdesk.ticket.team"]
        team = teams.sudo()._pan_published_team(team_id)
        if team or not team_id or not request.env.user._is_internal():
            return team
        team = teams.browse(team_id).exists()
        if team and team.has_access("write"):
            if team.website_id in (request.website, request.env["website"]):
                return team.sudo()
        return teams.browse()

    def _pan_team_page_values(self, team, search):
        """What the page shows. The help centre modules add to it."""
        View = request.env["ir.qweb"].with_context(
            inherit_branding=False, inherit_branding_auto=False
        )
        return {
            "team": team,
            "main_object": team,
            "search": search,
            "help_center": False,
            "found": False,
            "default_form": View._render("pan_helpdesk_website.default_form", {}),
            "several": len(self._pan_teams()) > 1,
        }

    def sitemap_helpdesk(env, rule, qs):  # noqa: N805 (Odoo calls it as a function)
        if not qs or qs.lower() in "/helpdesk":
            yield {"loc": "/helpdesk"}
        teams = env["helpdesk.ticket.team"].sudo()
        for team in teams.search(teams._pan_website_domain()):
            if not qs or qs.lower() in team.website_url:
                yield {"loc": team.website_url}

    @http.route(
        "/helpdesk",
        type="http",
        auth="public",
        website=True,
        sitemap=sitemap_helpdesk,
        list_as_website_content=_lt("Helpdesk"),
    )
    def pan_helpdesk_teams(self, **kw):
        teams = self._pan_teams()
        if len(teams) == 1:
            return request.redirect(teams.website_url)
        return request.render("pan_helpdesk_website.teams_page", {"teams": teams})

    @http.route(
        "/helpdesk/<string:slug>",
        type="http",
        auth="public",
        website=True,
        sitemap=False,
    )
    def pan_helpdesk_team(self, slug, search="", **kw):
        team = self._pan_team_of(slug)
        if not team:
            raise request.not_found()
        search = " ".join(search.split())[:100]
        values = self._pan_team_page_values(team, search)
        return request.render("pan_helpdesk_website.team_page", values)

    @http.route(
        "/helpdesk/thank-you", type="http", auth="public", website=True, sitemap=False
    )
    def pan_helpdesk_thanks(self, **kw):
        ticket = request.env["helpdesk.ticket"].sudo().browse()
        if request.session.get("form_builder_model_model") == ticket._name:
            ticket = ticket.browse(request.session.get("form_builder_id")).exists()
        values = {"number": ticket.number}
        return request.render("pan_helpdesk_website.thanks_page", values)
