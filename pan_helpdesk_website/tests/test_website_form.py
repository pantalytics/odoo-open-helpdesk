# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from unittest.mock import patch

from odoo import http
from odoo.addons.google_recaptcha.models.ir_http import IrHttp as Recaptcha
from odoo.addons.pan_helpdesk_website import hooks
from odoo.addons.pan_helpdesk_website.controllers import form
from odoo.exceptions import UserError
from odoo.tests import new_test_user, tagged

from .common import WebsiteCase


@tagged("post_install", "-at_install")
class TestWebsiteForm(WebsiteCase):
    def thanks(self):
        return self.url_open("/helpdesk/thank-you").text.split('id="wrap"')[1]

    def test_visitor_sends_a_ticket(self):
        answer = self.send()
        ticket = self.tickets()
        self.assertEqual(answer, {"id": ticket.id})
        self.assertEqual(ticket.name, "Printer on fire")
        self.assertEqual(ticket.team_id, self.team)
        self.assertEqual(ticket.stage_id, self.stage_new)
        self.assertEqual(
            ticket.channel_id, self.env.ref("helpdesk_mgmt.helpdesk_ticket_channel_web")
        )
        self.assertEqual(ticket.partner_name, "Vera Visitor")
        self.assertEqual(ticket.partner_email, "vera@visitor.example.com")
        # the acknowledgement made a contact of the visitor, as with a mail
        self.assertEqual(ticket.partner_id.email, "vera@visitor.example.com")
        self.assertFalse(ticket.user_id)
        self.assertIn("&lt;b&gt;on fire", ticket.description)
        page = self.url_open("/helpdesk/thank-you")
        self.assertIn(ticket.number, page.text)

    def test_visitor_gets_the_acknowledgement(self):
        self.stage_new.mail_template_id = self.env.ref(
            "pan_helpdesk.mail_template_ticket_received"
        )
        self.send()
        mail = self.env["mail.mail"].search(
            [("model", "=", "helpdesk.ticket"), ("res_id", "=", self.tickets().id)]
        )
        self.assertEqual(len(mail), 1)
        self.assertIn(self.tickets().partner_id, mail.recipient_ids)
        self.assertIn(self.tickets().number, mail.subject)

    def test_thanks_without_a_ticket(self):
        page = self.url_open("/helpdesk/thank-you")
        self.assertEqual(page.status_code, 200)
        self.assertNotIn("Ticket number", page.text)

    def test_only_these_fields(self):
        """What is not on the form is text in the description, never a value."""
        other = new_test_user(
            self.env, login="web_agent", groups="helpdesk_mgmt.group_helpdesk_user"
        )
        self.send(
            user_id=str(other.id),
            stage_id=str(self.stage_done.id),
            priority="3",
            partner_id=str(self.customer.id),
            company_id="1",
            active="",
            number="HT-MINE",
            pan_web_key="x",
            tag_ids="1",
            context="{'default_user_id': 2}",
        )
        ticket = self.tickets()
        self.assertFalse(ticket.user_id)
        self.assertEqual(ticket.stage_id, self.stage_new)
        self.assertEqual(ticket.priority, "1")
        self.assertNotEqual(ticket.partner_id, self.customer)
        self.assertTrue(ticket.active)
        self.assertNotEqual(ticket.number, "HT-MINE")
        self.assertNotEqual(ticket.pan_web_key, "x")
        self.assertIn("stage_id : ", ticket.description)

    def test_priority_when_the_team_asks_for_it(self):
        page = self.url_open(self.team.website_url).text
        self.assertNotIn('name="priority"', page)
        self.team.pan_website_form = (
            '<section class="s_website_form"><form data-model_name="helpdesk.ticket">'
            '<input name="name"><select name="priority"></select></form></section>'
        )
        self.assertIn('name="priority"', self.url_open(self.team.website_url).text)
        self.send(priority="3")
        self.assertEqual(self.tickets().priority, "3")

    def test_property_of_the_team(self):
        self.team.ticket_properties = [
            {"name": "serial", "string": "Serial number", "type": "char"},
            {
                "name": "who",
                "string": "Who",
                "type": "many2one",
                "comodel": "res.partner",
            },
        ]
        self.team.pan_website_form = (
            '<form data-model_name="helpdesk.ticket">'
            '<input name="serial"><input name="who"></form>'
        )
        self.send(serial="SN-1", who=str(self.customer.id))
        values = self.tickets().read(["properties"])[0]["properties"]
        by_name = {value["name"]: value.get("value") for value in values}
        self.assertEqual(by_name["serial"], "SN-1")
        self.assertFalse(by_name["who"])

    def test_category_customers_do_not_see(self):
        Category = self.env["helpdesk.ticket.category"]
        shown = Category.create({"name": "Shown"})
        hidden = Category.create({"name": "Hidden", "show_in_portal": False})
        self.team.pan_website_form = '<form><select name="category_id"></select></form>'
        self.send(category_id=str(hidden.id))
        self.assertFalse(self.tickets().category_id)
        self.send(category_id=str(shown.id))
        self.assertEqual(self.tickets().category_id, shown)

    def test_field_the_user_added(self):
        self.send(**{"Order number": "S00012 <i>"})
        self.assertIn("Order number : S00012 &lt;i&gt;", self.tickets().description)

    def test_other_team(self):
        for team_id in (self.hidden_team.id, 999999, "x", "", None, "1,2", "9" * 30):
            answer = self.send(team_id=team_id if team_id is None else str(team_id))
            self.assertTrue(answer.get("error"), team_id)
        self.assertFalse(self.tickets())

    def test_team_that_was_taken_off_the_website(self):
        self.team.is_published = False
        self.assertTrue(self.send().get("error"))
        for hide in ("pan_portal_visible = false", "pan_private = true"):
            self.team.write(
                {"pan_portal_visible": True, "pan_private": False, "is_published": True}
            )
            self.env.flush_all()
            self.env.cr.execute(
                f"UPDATE helpdesk_ticket_team SET {hide} WHERE id = %s", [self.team.id]
            )
            self.env.invalidate_all()
            self.assertTrue(self.send().get("error"), hide)
        self.assertFalse(self.tickets())

    def test_address_that_is_no_address(self):
        for email in (
            "",
            "vera",
            "a@b\nBcc: c@d",
            None,
            "vera@x.example, eve@x.example",
        ):
            answer = self.send(partner_email=email)
            self.assertEqual(answer.get("error_fields"), ["partner_email"], email)
        self.assertFalse(self.tickets())

    def test_address_of_a_contact(self):
        """The contact is the customer, as with a mail. The visitor cannot tell."""
        stranger = self.send()
        thanks = self.thanks()
        number = self.tickets().number
        self.start = self.tickets().id
        answer = self.send(partner_email="Ada@Customer.example.com")
        ticket = self.tickets()
        self.assertEqual(ticket.partner_id, self.customer)
        self.assertEqual(answer.keys(), stranger.keys())
        self.assertEqual(
            self.thanks().replace(ticket.number, "N"),
            thanks.replace(number, "N"),
        )
        self.assertEqual(ticket.partner_name, "Vera Visitor")
        self.assertEqual(self.customer.name, "Ada Customer")
        self.assertFalse(self.customer.phone)
        # and has no way in to it
        page = self.url_open(f"/my/ticket/{ticket.id}", allow_redirects=False)
        self.assertNotEqual(page.status_code, 200)

    def test_customer_who_is_signed_in(self):
        user = new_test_user(
            self.env,
            login="web_portal",
            email="portal@customer.example.com",
            groups="base.group_portal",
        )
        self.authenticate("web_portal", "web_portal")
        token = {"csrf_token": http.Request.csrf_token(self)}
        self.send(partner_email="portal@customer.example.com", **token)
        self.assertEqual(self.tickets().partner_id, user.partner_id)

    def test_company_of_the_team(self):
        company = self.env["res.company"].create({"name": "Second company"})
        self.team.write({"company_id": company.id, "user_id": False, "user_ids": False})
        self.customer.company_id = self.env.ref("base.main_company")
        self.send(partner_email=self.customer.email)
        ticket = self.tickets()
        self.assertEqual(ticket.company_id, company)
        self.assertNotEqual(ticket.partner_id, self.customer)

    def test_sent_twice_is_one_ticket(self):
        files = {"Attachments[0][0]": ("a.txt", b"one", "text/plain")}
        first = self.send(files=files)
        self.assertEqual(self.send(files=files), first)
        self.assertEqual(len(self.tickets()), 1)
        self.assertEqual(len(self.tickets().attachment_ids), 1)
        # another file is another question
        self.send(files={"Attachments[0][0]": ("a.txt", b"two", "text/plain")})
        self.assertEqual(len(self.tickets()), 2)

    def test_attachments(self):
        self.send(
            files={
                "Attachments[0][0]": ("photo.txt", b"photo", "text/plain"),
                "Attachments[0][1]": ("../x.html", b"<script>1</script>", "text/html"),
                "Attachments[0][2]": ("empty.txt", b"", "text/plain"),
            }
        )
        ticket = self.tickets()
        self.assertEqual(len(ticket.attachment_ids), 3)
        self.assertNotIn("text/html", ticket.attachment_ids.mapped("mimetype"))
        self.assertFalse(any(ticket.attachment_ids.mapped("public")))
        self.assertEqual(ticket._pan_portal_attachments(), ticket.attachment_ids)

    def test_too_many_or_too_large(self):
        many = {f"f[0][{n}]": (f"{n}.txt", b"x", "text/plain") for n in range(11)}
        self.assertTrue(self.send(files=many).get("error"))
        with patch.object(form, "MAX_FILES_MB", 0):
            one = {"f[0][0]": ("a.txt", b"x", "text/plain")}
            self.assertTrue(self.send(files=one).get("error"))
        self.assertTrue(self.send(description="x" * 100_001).get("error"))
        self.assertFalse(self.tickets())

    def test_flood_of_one_address_stops(self):
        self.env["ir.config_parameter"].set_param("mail.gateway.loop.threshold", 3)
        for number in range(3):
            self.assertTrue(self.send(name=f"Question {number}").get("id"))
        self.assertTrue(self.send(name="Question 4").get("error"))
        self.assertTrue(self.send(partner_email="x@visitor.example.com").get("id"))

    def test_flood_with_the_address_of_a_customer(self):
        """The customer can still send, signed in and by mail."""
        self.env["ir.config_parameter"].set_param("mail.gateway.loop.threshold", 2)
        kim = new_test_user(
            self.env,
            login="web_kim",
            password="web_kim_pw",
            groups="base.group_portal",
            email="kim@visitor.example.com",
        )
        for number in range(2):
            self.send(name=f"Fake {number}", partner_email=kim.email)
        self.assertTrue(self.send(name="Fake 3", partner_email=kim.email).get("error"))
        domain = self.env["helpdesk.ticket"]._detect_loop_sender_domain(kim.email)
        self.assertFalse(self.env["helpdesk.ticket"].search(domain) & self.tickets())
        self.authenticate("web_kim", "web_kim_pw")
        mine = {"csrf_token": http.Request.csrf_token(self), "partner_email": kim.email}
        self.assertTrue(self.send(name="Real", **mine).get("id"))
        self.assertTrue(self.send(name="Real 2", **mine).get("id"))
        self.assertTrue(self.send(name="Real 3", **mine).get("error"))

    def test_flood_of_one_visitor_with_many_addresses(self):
        set_param = self.env["ir.config_parameter"].set_param
        set_param("pan_helpdesk_website.forms_per_address", 2)
        with patch.object(form.HelpdeskForm, "_pan_sender", lambda _self: "one"):
            for name in ("a", "b"):
                self.assertTrue(self.send(partner_email=f"{name}@v.example.com")["id"])
            self.assertIn("error", self.send(partner_email="c@v.example.com"))

    def test_visitor_makes_us_text_nobody(self):
        if "pan_sms_template_id" not in self.env["helpdesk.ticket.stage"]._fields:
            self.skipTest("pan_helpdesk_sms is not installed")
        template = self.env.ref("pan_helpdesk_sms.sms_template_received")
        self.env["helpdesk.ticket.stage"].search([]).pan_sms_template_id = template
        self.send(pan_partner_phone="+882123456789")
        self.assertTrue(self.tickets())
        self.assertFalse(self.tickets().pan_sms_stage_ids)
        self.assertFalse(self.env["sms.sms"].search([("number", "like", "882123")]))

    def test_odd_texts(self):
        self.send(name="  ", partner_name="\0", description=None)
        ticket = self.tickets()
        self.assertEqual(ticket.name, "No Subject")
        self.assertEqual(ticket.partner_name, "vera@visitor.example.com")

    def test_robot(self):
        def refuse(_self, _action):
            raise UserError("Suspicious activity detected")

        with patch.object(Recaptcha, "_verify_request_recaptcha_token", refuse):
            response = self.url_open(
                "/website/form/helpdesk.ticket",
                data={"team_id": self.team.id, "partner_email": "a@b.example.com"},
            )
        self.assertNotIn('"id"', response.text)
        self.assertFalse(self.tickets())

    def test_closed_after_the_uninstall(self):
        hooks.uninstall_hook(self.env)
        self.assertTrue(self.send().get("error"))
        self.assertFalse(self.tickets())
