# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo.addons.pan_helpdesk_website.tests.common import WebsiteCase
from odoo.tests import new_test_user, tagged


@tagged("post_install", "-at_install")
class TestCourses(WebsiteCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.course = cls.make("Mending printers")
        cls.slide = cls.env["slide.slide"].create(
            {
                "name": "Paper jam",
                "channel_id": cls.course.id,
                "slide_category": "article",
                "is_published": True,
                "is_preview": True,
            }
        )
        cls.env["slide.slide"].create(
            {
                "name": "Paper secrets",
                "channel_id": cls.course.id,
                "slide_category": "article",
                "is_published": True,
            }
        )
        cls.team.pan_course_ids = cls.course

    @classmethod
    def make(cls, name, **values):
        values = {"name": name, "is_published": True, **values}
        return cls.env["slide.channel"].create(values)

    def page(self, search=""):
        page = self.url_open(f"{self.team.website_url}?search={search}")
        self.assertEqual(page.status_code, 200)
        return page.text.split('id="help_center"')[-1]

    def test_courses_of_the_team(self):
        self.make("Another course")
        page = self.page()
        self.assertIn("Mending printers", page)
        self.assertNotIn("Another course", page)

    def test_a_visitor_finds_what_is_shown_to_them(self):
        self.team.pan_course_ids |= (
            self.make("Printer draft", is_published=False)
            | self.make("Printer signed in", visibility="connected")
            | self.make("Printer attendees", visibility="members", enroll="invite")
            | self.make("Printer by link", visibility="link")
            | self.make(
                "Printer elsewhere",
                website_id=self.env["website"].create({"name": "Second"}).id,
            )
        )
        for search in ("", "printer"):
            page = self.page(search)
            self.assertIn("Mending printers", page)
            for name in ("draft", "signed in", "attendees", "by link", "elsewhere"):
                self.assertNotIn(f"Printer {name}", page)
        new_test_user(self.env, login="web_portal", groups="base.group_portal")
        self.authenticate("web_portal", "web_portal")
        page = self.page()
        self.assertIn("Printer signed in", page)
        for name in ("draft", "attendees", "by link", "elsewhere"):
            self.assertNotIn(f"Printer {name}", page)

    def test_search(self):
        page = self.page("PAPER")
        self.assertIn("Paper jam", page)
        self.assertNotIn("Paper secrets", page)  # for attendees
        self.assertIn("Nothing found.", self.page("bicycle"))
        self.assertEqual(self.url_open(self.team.website_url).status_code, 200)

    def test_no_help_center_without_courses(self):
        self.course.is_published = False
        page = self.url_open(self.team.website_url)
        self.assertNotIn('id="help_center"', page.text)
