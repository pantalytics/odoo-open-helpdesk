# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo.addons.pan_helpdesk_website.controllers.main import HelpdeskWebsite
from odoo.fields import Domain
from odoo.http import request
from odoo.tools import escape_psql

MOST = 10


class HelpdeskCourses(HelpdeskWebsite):
    def _pan_team_page_values(self, team, search):
        """The courses of the team and what is in them, as this visitor may see them."""
        values = super()._pan_team_page_values(team, search)
        Course = request.env["slide.channel"]
        domain = (
            Domain("id", "in", team.sudo().pan_course_ids.ids)
            & Domain("is_published", "=", True)
            & Domain("is_visible", "=", True)
            & Domain(request.website.website_domain())
        )
        courses = all_courses = Course.search(domain)
        slides = request.env["slide.slide"]
        if search:
            lessons = Domain(
                [
                    ("channel_id", "in", courses.ids),
                    ("is_published", "=", True),
                    ("is_category", "=", False),
                ]
            )
            for word in escape_psql(search).split():
                domain &= Domain("name", "ilike", word) | Domain(
                    "description_short", "ilike", word
                )
                lessons &= Domain("name", "ilike", word)
            courses = Course.search(domain, limit=MOST)
            slides = slides.search(lessons, limit=MOST)
        values.update(
            courses=courses[:MOST],
            course_slides=slides,
            help_center=values["help_center"] or bool(all_courses),
            found=values["found"] or bool(search and (courses or slides)),
        )
        return values
