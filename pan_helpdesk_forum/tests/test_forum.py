# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from datetime import datetime

from odoo.addons.pan_helpdesk_website.tests.common import WebsiteCase
from odoo.exceptions import AccessError, UserError
from odoo.tests import Form, new_test_user, tagged


@tagged("post_install", "-at_install")
class TestForum(WebsiteCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        Forum = cls.env["forum.forum"]
        cls.forum = Forum.create({"name": "Printer forum"})
        cls.other_forum = Forum.create({"name": "Other forum"})
        cls.members_forum = Forum.create(
            {"name": "Members forum", "privacy": "connected"}
        )
        cls.team.pan_forum_ids = cls.forum
        cls.asker = new_test_user(
            cls.env,
            login="web_portal",
            email="p@example.com",
            groups="base.group_portal",
        )
        cls.asker.karma = 1000
        cls.agent = new_test_user(
            cls.env, login="web_agent", groups="helpdesk_mgmt.group_helpdesk_user"
        )
        cls.team.user_ids |= cls.agent
        cls.post = cls.ask("My printer smokes")

    @classmethod
    def ask(cls, name, forum=None, user=None, **values):
        posts = cls.env["forum.post"].with_user(user or cls.asker)
        return posts.create(
            {
                "name": name,
                "content": f"<p>{name}, what now?</p>",
                "forum_id": (forum or cls.forum).id,
                **values,
            }
        ).with_user(cls.env.user)

    def ticket(self, **values):
        return self.open_ticket(datetime(2026, 3, 2, 9), **values)

    def page(self, search=""):
        page = self.url_open(f"{self.team.website_url}?search={search}")
        self.assertEqual(page.status_code, 200)
        return page.text.split('id="help_center"')[-1]

    def share(self, ticket, user=None, **values):
        wizard = self.env["pan.helpdesk.share.on.forum"].with_user(user or self.agent)
        wizard = Form(wizard.with_context(default_ticket_id=ticket.id))
        for name, value in values.items():
            wizard[name] = value
        return wizard.save()

    # On the page

    def test_questions_on_the_page(self):
        self.ask("Bicycle", forum=self.other_forum)
        page = self.page()
        self.assertIn("My printer smokes", page)
        self.assertNotIn("Bicycle", page)

    def test_search(self):
        self.ask("Bicycle")
        page = self.page("PRINTER smokes")
        self.assertIn("My printer smokes", page)
        self.assertNotIn("Bicycle", page)
        self.assertIn("Nothing found.", self.page("airplane"))
        self.assertIn("Nothing found.", self.page("%25"))

    def test_a_visitor_finds_what_the_forum_shows_them(self):
        self.team.pan_forum_ids |= self.members_forum
        self.ask("Secret of the members", forum=self.members_forum)
        self.ask("Not looked at").sudo().state = "pending"
        self.ask("Taken off").sudo().active = False
        for search in ("", "Secret of the members"):
            page = self.page(search)
            self.assertNotIn("Members forum", page)
            self.assertNotIn(">Secret of the members<", page)
            self.assertNotIn("Not looked at", page)
            self.assertNotIn("Taken off", page)
        self.authenticate("web_portal", "web_portal")
        page = self.page()
        self.assertIn("Secret of the members", page)
        self.assertNotIn("Taken off", page)

    def test_forum_of_another_website(self):
        self.forum.website_id = self.env["website"].create({"name": "Second"})
        page = self.url_open(self.team.website_url)
        self.assertNotIn('id="help_center"', page.text)
        self.assertNotIn("My printer smokes", page.text)

    # From a ticket to the forum

    def test_share_a_ticket(self):
        ticket = self.ticket(
            description='<p>It <b>burns</b><img src="/web/image/1"></p>'
        )
        tag = self.env["forum.tag"].create({"name": "fire", "forum_id": self.forum.id})
        wizard = self.share(ticket)
        self.assertEqual(wizard.forum_id, self.forum)
        self.assertEqual(wizard.name, ticket.name)
        self.assertNotIn("<img", wizard.content)
        wizard.tag_ids = tag
        action = wizard.action_share()
        post = ticket.pan_forum_post_id
        self.assertIn("burns", post.content)
        self.assertEqual(post.create_uid, self.agent)
        self.assertEqual(post.state, "active")
        self.assertEqual(post.tag_ids, tag)
        self.assertIn(post.website_url, str(action))
        note = ticket.message_ids[0]
        self.assertIn(post.website_url, note.body)
        self.assertTrue(note.subtype_id.internal)
        self.assertEqual(post.with_user(self.agent).pan_ticket_ids, ticket)
        with self.assertRaises(UserError):
            self.share(ticket).action_share()

    def test_share_only_on_a_forum_of_the_team(self):
        wizard = self.share(self.ticket())
        wizard.forum_id = self.other_forum
        with self.assertRaises(UserError):
            wizard.action_share()

    def test_share_without_rights_on_the_ticket(self):
        ticket = self.ticket()
        wizard = self.env["pan.helpdesk.share.on.forum"].create(
            {
                "ticket_id": ticket.id,
                "forum_id": self.forum.id,
                "name": "X",
                "content": "<p>X</p>",
            }
        )
        with self.assertRaises(AccessError):
            wizard.with_user(self.asker).action_share()
        own = new_test_user(
            self.env, login="web_own", groups="helpdesk_mgmt.group_helpdesk_user_own"
        )
        ticket.user_id = self.agent
        wizard = self.env["pan.helpdesk.share.on.forum"].with_user(own)
        with self.assertRaises(AccessError):
            wizard.create(
                {
                    "ticket_id": ticket.id,
                    "forum_id": self.forum.id,
                    "name": "X",
                    "content": "<p>X</p>",
                }
            ).action_share()

    # From the forum to a ticket

    def test_ticket_from_a_question(self):
        Ticket = self.env["helpdesk.ticket"].with_user(self.agent)
        form = Form(Ticket.with_context(default_pan_forum_post_id=self.post.id))
        self.assertEqual(form.name, "My printer smokes")
        self.assertEqual(form.partner_id, self.asker.partner_id)
        self.assertEqual(form.team_id, self.team)
        ticket = form.save()
        self.assertIn("what now?", ticket.description)
        self.assertEqual(ticket.pan_forum_post_id, self.post)
        bodies = "".join(ticket.message_ids.mapped("body"))
        self.assertIn(self.post.website_url, bodies)

    def test_button_on_a_question(self):
        button = "ticket_from_post_action"
        url = self.post.website_url
        self.assertNotIn(button, self.url_open(url).text)
        self.authenticate("web_portal", "web_portal")
        self.assertNotIn(button, self.url_open(url).text)
        self.authenticate("web_agent", "web_agent")
        self.assertIn(button, self.url_open(url).text)
        colleague = self.ask("From us", user=self.env.ref("base.user_admin"))
        self.assertNotIn(button, self.url_open(colleague.website_url).text)
        self.ticket().pan_forum_post_id = self.post
        page = self.url_open(url).text
        self.assertNotIn(button, page)
        self.assertIn("View Ticket", page)

    def test_question_that_was_deleted(self):
        ticket = self.ticket(pan_forum_post_id=self.post.id)
        self.post.unlink()
        self.assertTrue(ticket.exists())
        Ticket = self.env["helpdesk.ticket"].with_user(self.agent)
        Ticket = Ticket.with_context(default_pan_forum_post_id=self.post.id)
        Ticket.default_get(["name", "pan_forum_post_id"])
