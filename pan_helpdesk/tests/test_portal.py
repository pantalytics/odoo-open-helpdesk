# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from urllib.parse import urlencode

from lxml import html

from odoo import http
from odoo.tests.common import HttpCase, new_test_user, tagged

from .common import support_team


@tagged("post_install", "-at_install")
class TestPortal(HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        team = support_team(cls.env)
        cls.portal_user = new_test_user(
            cls.env,
            login="pan-portal",
            password="pan-portal-pw",
            groups="base.group_portal",
        )
        other = new_test_user(
            cls.env,
            login="pan-portal-2",
            password="pan-portal-2-pw",
            groups="base.group_portal",
        )
        Ticket = cls.env["helpdesk.ticket"]
        cls.mine = Ticket.create(
            {
                "name": "Cannot log in",
                "description": "<p>Password reset mail never arrives.</p>",
                "partner_id": cls.portal_user.partner_id.id,
                "team_id": team.id,
            }
        )
        cls.theirs = Ticket.create(
            {
                "name": "Someone else's problem",
                "description": "<p>Not yours.</p>",
                "partner_id": other.partner_id.id,
                "team_id": team.id,
            }
        )

    def test_customer_sees_own_tickets_only(self):
        self.authenticate("pan-portal", "pan-portal-pw")
        listing = self.url_open("/my/tickets")
        self.assertEqual(listing.status_code, 200)
        self.assertIn(self.mine.number, listing.text)
        self.assertNotIn(self.theirs.number, listing.text)

        page = self.url_open(f"/my/ticket/{self.mine.id}")
        self.assertEqual(page.status_code, 200)
        self.assertIn("Cannot log in", page.text)
        self.assertIn("Password reset mail never arrives.", page.text)

        other = self.url_open(f"/my/ticket/{self.theirs.id}")
        self.assertNotIn("Not yours.", other.text)

    def test_file_of_an_internal_note_stays_internal(self):
        """The page lists the files the customer may see."""
        for name, subtype in (("quote.txt", "comment"), ("margin.txt", "note")):
            self.mine.message_post(
                body="See the file.",
                message_type="comment",
                subtype_xmlid=f"mail.mt_{subtype}",
                attachments=[(name, b"text")],
            )
        self.assertEqual(len(self.mine.attachment_ids), 2)
        self.authenticate("pan-portal", "pan-portal-pw")
        page = self.url_open(f"/my/ticket/{self.mine.id}")
        self.assertIn("quote.txt", page.text)
        self.assertNotIn("margin.txt", page.text)
        self.assertIn(self.mine.number, page.text)

    def test_ticket_page_has_its_side_column(self):
        """The button to close, and who works on it."""
        done = self.env.ref("helpdesk_mgmt.helpdesk_ticket_stage_done")
        done.close_from_portal = True
        self.mine.user_id = new_test_user(
            self.env,
            "pan-agent",
            name="Rowan Agent",
            groups="helpdesk_mgmt.group_helpdesk_user",
        )
        self.authenticate("pan-portal", "pan-portal-pw")
        url = f"/my/ticket/{self.mine.id}"
        page = html.fromstring(self.url_open(url).text)
        sidebar = page.xpath("//div[hasclass('o_portal_helpdesk_sidebar')]")[0]
        self.assertIn("Rowan Agent", sidebar.text_content())
        forms = sidebar.xpath(".//form[@action='/ticket/close']")
        [form] = [f for f in forms if "My question is solved" in f.text_content()]
        fields = dict(form.form_values())
        self.assertEqual(int(fields["ticket_id"]), self.mine.id)
        # Not somebody else's, whatever the form is made to say.
        stage = self.theirs.stage_id
        self.url_open(
            f"/ticket/close?ticket_id={self.theirs.id}&stage_id={fields['stage_id']}"
        )
        self.assertEqual(self.theirs.stage_id, stage)
        self.url_open(f"/ticket/close?{urlencode(fields)}")
        self.assertEqual(self.mine.stage_id, done)
        page = html.fromstring(self.url_open(url).text)
        self.assertFalse(page.xpath("//form[@action='/ticket/close']"))

    def test_customer_without_an_account_closes(self):
        """The link in the mails opens the ticket, and its buttons work there too."""
        done = self.env.ref("helpdesk_mgmt.helpdesk_ticket_stage_done")
        page = html.fromstring(self.url_open(self.mine.get_portal_url()).text)
        forms = page.xpath("//form[@action='/ticket/close']")
        [form] = [f for f in forms if "My question is solved" in f.text_content()]
        fields = dict(form.form_values())
        for token in ({"access_token": ""}, {"access_token": "guessed"}):
            self.url_open(f"/ticket/close?{urlencode(fields | token)}")
            self.assertNotEqual(self.mine.stage_id, done)
        response = self.url_open(f"/ticket/close?{urlencode(fields)}")
        self.assertEqual(self.mine.stage_id, done)
        self.assertIn(self.mine.number, response.text)

    def test_signed_out_while_writing(self):
        """Signing in again goes back to the page of the form, not to an error."""
        self.authenticate("pan-portal", "pan-portal-pw")
        response = self.url_open("/submitted/ticket")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.url.endswith("/new/ticket"))

    def test_customer_closes_and_it_stays_closed(self):
        """The mail about it is posted as the customer: that is not an answer."""
        done = self.env.ref("helpdesk_mgmt.helpdesk_ticket_stage_done")
        done.close_from_portal = True
        self.authenticate("pan-portal", "pan-portal-pw")
        self.url_open(
            "/ticket/close",
            data={
                "ticket_id": self.mine.id,
                "stage_id": done.id,
                "csrf_token": http.Request.csrf_token(self),
            },
        )
        self.assertEqual(self.mine.stage_id, done)

    def test_team_customers_do_not_see(self):
        """Not the ticket, its messages or its files; not for a colleague who
        follows, and not through the link of an old mail."""
        company = self.env["res.partner"].create({"name": "Mill", "is_company": True})
        colleague = new_test_user(
            self.env,
            "pan-colleague",
            groups="base.group_portal",
            password="pan-coll-pw",
        )
        (self.portal_user.partner_id | colleague.partner_id).parent_id = company
        self.mine.message_subscribe(colleague.partner_id.ids)
        self.mine.message_post(
            body="See the file.",
            message_type="comment",
            subtype_xmlid="mail.mt_comment",
            attachments=[("quote.txt", b"text")],
        )
        link = self.mine.get_portal_url()
        users = self.portal_user | colleague

        def seen():
            self.env.invalidate_all()
            return [self.mine.with_user(user).has_access("read") for user in users]

        self.assertEqual(seen(), [True, True])
        self.authenticate("pan-colleague", "pan-coll-pw")
        self.assertIn("quote.txt", self.url_open(link).text)
        self.mine.team_id.pan_portal_visible = False
        self.assertEqual(seen(), [False, False])
        self.assertTrue(self.mine.with_user(self.env.ref("base.user_admin")).name)
        for login, password in (
            (None, None),
            ("pan-portal", "pan-portal-pw"),
            ("pan-colleague", "pan-coll-pw"),
        ):
            self.authenticate(login, password)
            page = self.url_open(link)
            self.assertNotIn("Password reset mail never arrives", page.text)
            self.assertNotIn("quote.txt", page.text)
        self.assertNotIn("Cannot log in", self.url_open("/my/tickets").text)
        token = self.mine.access_token
        for user in users:  # the messages, as the chatter of the page asks for them
            Ticket = self.env["helpdesk.ticket"].with_user(user)
            self.assertFalse(Ticket._get_thread_with_access(self.mine.id, token=token))

    def test_hidden_ticket_does_not_close(self):
        done = self.env.ref("helpdesk_mgmt.helpdesk_ticket_stage_done")
        done.close_from_portal = True
        self.mine._portal_ensure_token()
        self.mine.team_id.pan_portal_visible = False
        self.authenticate("pan-portal", "pan-portal-pw")
        self.url_open(
            "/ticket/close",
            data={
                "ticket_id": self.mine.id,
                "stage_id": done.id,
                "access_token": self.mine.access_token,
                "csrf_token": http.Request.csrf_token(self),
            },
        )
        self.assertNotEqual(self.mine.stage_id, done)

    def submit(self, **data):
        self.authenticate("pan-portal", "pan-portal-pw")
        page = self.url_open(
            "/submitted/ticket",
            data={
                "subject": "Sent from the portal",
                "description": "Please help.",
                "csrf_token": http.Request.csrf_token(self),
                **data,
            },
        )
        ticket = self.env["helpdesk.ticket"].search(
            [("name", "=", "Sent from the portal")], limit=1
        )
        return page, ticket

    def test_company_in_the_portal(self):
        self.portal_user.partner_id.is_company = True
        ticket = self.submit()[1]
        self.assertEqual(ticket.partner_id, self.portal_user.partner_id)
        self.assertFalse(ticket.partner_name)

    def test_ticket_for_a_team_customers_see(self):
        page, ticket = self.submit()
        self.assertTrue(page.url.endswith(f"/my/ticket/{ticket.id}"))
        self.assertIn("Please help.", page.text)

    def test_ticket_for_a_team_customers_do_not_see(self):
        """No team they see, or a category that goes to a hidden one: it arrives, and
        its maker reads that it did."""
        Team = self.env["helpdesk.ticket.team"]
        visible = Team.search([])
        hidden = self.mine.team_id.copy(
            {"name": "Inside", "alias_name": False, "pan_portal_visible": False}
        )
        category = self.env["helpdesk.ticket.category"].create(
            {"name": "Repairs", "default_team_id": hidden.id}
        )
        page, ticket = self.submit(category=category.id)
        self.assertEqual(ticket.team_id, hidden)
        self.assertTrue(ticket.stage_id)
        self.assertEqual(page.status_code, 200)
        self.assertIn(ticket.number, page.text)
        self.assertNotIn("Please help.", page.text)
        ticket.unlink()
        visible.pan_portal_visible = False
        page, ticket = self.submit()
        self.assertIn(ticket.team_id, visible | hidden)
        self.assertIn(ticket.number, page.text)
        self.assertNotIn("Please help.", page.text)
        # Only its maker, and only after sending one.
        self.authenticate("pan-portal-2", "pan-portal-2-pw")
        page = self.url_open("/my/tickets/received")
        self.assertNotIn(ticket.number, page.text)

    def test_sent_again_after_going_back(self):
        """The same question is the ticket that is there, with a file that is new."""
        first = self.submit()[1]
        page, last = self.submit()
        self.assertEqual(last, first)
        self.assertTrue(page.url.endswith(f"/my/ticket/{first.id}"))
        self.authenticate("pan-portal", "pan-portal-pw")
        for _twice in range(2):
            self.url_open(
                "/submitted/ticket",
                data={
                    "subject": "Sent from the portal",
                    "description": "Please help.",
                    "csrf_token": http.Request.csrf_token(self),
                },
                files=[("attachment", ("photo.txt", b"smoke", "text/plain"))],
            )
        same = [("name", "=", "Sent from the portal")]
        self.assertEqual(self.env["helpdesk.ticket"].search(same), first)
        self.assertEqual(first.attachment_ids.mapped("name"), ["photo.txt"])
        self.submit(description="Something else.")
        self.assertEqual(self.env["helpdesk.ticket"].search_count(same), 2)

    def test_list_with_nonsense_in_the_address(self):
        self.authenticate("pan-portal", "pan-portal-pw")
        for query in (
            "sortby=x&filterby=y&groupby=z&search_in=q&search=a",
            "date_begin=x&date_end=y",
            "search=%00&sortby=name&groupby=stage",
        ):
            page = self.url_open(f"/my/tickets?{query}")
            self.assertEqual(page.status_code, 200, query)
        self.assertIn(self.mine.number, self.url_open("/my/tickets?sortby=x").text)

    def test_subject_of_spaces_gets_a_name(self):
        self.submit(subject="  \n ", description="Only spaces above")
        ticket = self.env["helpdesk.ticket"].search([], order="id desc", limit=1)
        self.assertIn("Only spaces above", ticket.description)
        self.assertEqual(ticket.name, "No Subject")

    def test_close_link_somebody_typed(self):
        self.authenticate("pan-portal", "pan-portal-pw")
        for query in ("", "?ticket_id=abc&stage_id=1", f"?ticket_id={self.mine.id}"):
            page = self.url_open(f"/ticket/close{query}")
            self.assertEqual(page.status_code, 200, query)

    def test_link_to_a_merged_ticket(self):
        """What a customer writes there has to be seen: they go on to the other one."""
        goes_on = self.mine.copy({"name": "Goes on"})
        goes_on.partner_id = self.mine.partner_id
        links = {None: self.mine.get_portal_url(), "pan-portal": self.mine.access_url}
        merge = self.env["helpdesk.ticket.merge"]
        merge = merge.with_context(active_ids=(goes_on | self.mine).ids)
        merge.create({"dst_ticket_id": goes_on.id}).merge_tickets()
        for login, link in links.items():
            self.authenticate(login, login and "pan-portal-pw")
            page = self.url_open(link)
            self.assertIn(f"/my/ticket/{goes_on.id}", page.url)
            self.assertIn("Goes on", page.text)
        self.authenticate("pan-portal-2", "pan-portal-2-pw")
        page = self.url_open(self.mine.access_url)
        self.assertNotIn("Goes on", page.text)
        # Of a team customers do not see it stays out of the portal.
        goes_on.team_id = self.mine.team_id.copy(
            {"name": "Inside", "alias_name": False, "pan_portal_visible": False}
        )
        self.authenticate("pan-portal", "pan-portal-pw")
        self.assertNotIn("Goes on", self.url_open(self.mine.access_url).text)

    def test_rating_by_link(self):
        """Twice is a second thought; another customer's login does not open it."""
        self.mine.user_id = self.env.ref("base.user_admin")
        token = self.mine._rating_get_access_token()
        self.authenticate(None, None)
        for rate in (1, 5):
            data = {"rate": rate, "csrf_token": http.Request.csrf_token(self)}
            page = self.url_open(f"/rate/{token}/submit_feedback", data=data)
            self.assertEqual(page.status_code, 200)
        self.assertEqual(self.mine.rating_ids.mapped("rating"), [5])
        self.assertIn("<textarea", self.url_open(f"/rate/{token}/5").text)
        self.authenticate("pan-portal-2", "pan-portal-2-pw")
        self.assertNotIn("<textarea", self.url_open(f"/rate/{token}/5").text)

    def test_pages_of_the_portal_open(self):
        self.env["res.company"].search([]).write(
            {
                "helpdesk_mgmt_portal_select_team": True,
                "helpdesk_mgmt_portal_select_category": True,
            }
        )
        self.authenticate("pan-portal", "pan-portal-pw")
        for url in (
            "/my",
            "/my/tickets",
            "/my/tickets?groupby=stage",
            "/my/tickets?groupby=category",
            "/my/tickets?search=log&search_in=all",
            "/new/ticket",
            f"/my/ticket/{self.mine.id}",
        ):
            page = self.url_open(url)
            self.assertEqual(page.status_code, 200, url)
            if url != "/my":
                self.assertTrue(page.url.endswith(url), page.url)
