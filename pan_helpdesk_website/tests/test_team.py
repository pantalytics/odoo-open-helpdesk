# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo.exceptions import ValidationError
from odoo.tests import new_test_user, tagged

from .common import WebsiteCase


@tagged("post_install", "-at_install")
class TestTeamOnWebsite(WebsiteCase):
    def menus(self, website):
        return self.env["website.menu"].search(
            [("url", "=", "/helpdesk"), ("website_id", "=", website.id)]
        )

    def test_page_of_a_team(self):
        self.team.pan_website_description = "<p>We mend printers.</p>"
        page = self.url_open(self.team.website_url)
        self.assertEqual(page.status_code, 200)
        self.assertIn("We mend printers.", page.text)
        for name in ("partner_name", "partner_email", "name", "description"):
            self.assertIn(f'name="{name}"', page.text)
        self.assertNotIn('name="priority"', page.text)

    def test_page_of_a_team_that_is_not_published(self):
        url = self.hidden_team.website_url
        self.assertEqual(self.url_open(url).status_code, 404)
        new_test_user(self.env, login="web_portal", groups="base.group_portal")
        self.authenticate("web_portal", "web_portal")
        self.assertEqual(self.url_open(url).status_code, 404)
        self.authenticate("admin", "admin")  # who edits it does see it
        self.assertEqual(self.url_open(url).status_code, 200)

    def test_addresses_somebody_typed(self):
        for slug in ("0", "x", "x-999999", "-1", "9999999999999999999"):
            page = self.url_open(f"/helpdesk/{slug}")
            self.assertEqual(page.status_code, 404, slug)

    def test_customer_whose_portal_does_not_offer_the_team(self):
        self.team.show_in_portal = False
        new_test_user(self.env, login="web_portal", groups="base.group_portal")
        self.authenticate("web_portal", "web_portal")
        self.assertEqual(self.url_open(self.team.website_url).status_code, 200)

    def test_list_of_teams(self):
        page = self.url_open("/helpdesk", allow_redirects=False)
        self.assertIn(self.team.website_url, page.headers["Location"])
        self.hidden_team.write({"name": "Repairs", "is_published": True})
        page = self.url_open("/helpdesk")
        self.assertIn("Repairs", page.text)
        self.assertIn(self.team.website_url, page.text)
        (self.team | self.hidden_team).is_published = False
        page = self.url_open("/helpdesk")
        self.assertEqual(page.status_code, 200)
        self.assertNotIn("Repairs", page.text)

    def test_hidden_team_cannot_be_published(self):
        for hide in ({"pan_portal_visible": False}, {"pan_private": True}):
            team = self.hidden_team.copy({"alias_name": False, **hide})
            with self.assertRaises(ValidationError):
                team.is_published = True

    def test_team_that_is_hidden_or_archived_leaves_the_website(self):
        self.team.pan_portal_visible = False
        self.assertFalse(self.team.is_published)
        self.team.write({"pan_portal_visible": True, "is_published": True})
        self.team.pan_private = True
        self.assertFalse(self.team.is_published)
        self.team.write({"pan_private": False, "is_published": True})
        self.team.active = False
        self.assertFalse(self.team.is_published)

    def test_copy_is_not_published(self):
        self.assertFalse(self.team.copy({"alias_name": False}).is_published)

    def test_link_in_the_menu_is_made_once(self):
        website = self.env["website"].create({"name": "Second"})
        self.assertFalse(self.menus(website))
        self.hidden_team.write({"website_id": website.id, "is_published": True})
        menu = self.menus(website)
        self.assertEqual(len(menu), 1)
        self.assertEqual(menu.parent_id, website.menu_id)
        menu.unlink()
        self.hidden_team.is_published = False
        self.hidden_team.is_published = True
        self.assertFalse(self.menus(website))

    def test_team_of_another_website(self):
        self.team.website_id = self.env["website"].create({"name": "Second"})
        self.assertEqual(self.url_open(self.team.website_url).status_code, 404)
        self.assertTrue(self.send().get("error"))
        self.assertFalse(self.tickets())
