# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo.addons.pan_helpdesk.tests.common import HelpdeskCase
from odoo.exceptions import AccessError, UserError
from odoo.tests.common import new_test_user, tagged
from odoo.tools import mute_logger

MAIL = """From: {sender}
To: support@help.example.com
Subject: Re: Quote please
Message-ID: <{msg_id}@customer.example.com>
In-Reply-To: {parent}
{extra}Date: Mon, 07 Dec 2026 09:00:00 +0000
MIME-Version: 1.0
Content-Type: text/plain; charset=utf-8

{body}
"""


@tagged("post_install", "-at_install")
class TestConvert(HelpdeskCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        own = "helpdesk_mgmt.group_helpdesk_user_own"
        cls.olly = new_test_user(cls.env, "pan-olly", groups=own)
        cls.sally = new_test_user(
            cls.env, "pan-sally", groups="sales_team.group_sale_salesman"
        )
        cls.mona = new_test_user(
            cls.env, "pan-mona", groups=f"{own},sales_team.group_sale_salesman"
        )
        cls.team.user_ids = cls.olly
        cls.sales = cls.env["crm.team"].create({"name": "Sales", "user_id": False})
        cls.ticket = cls.new_ticket()

    @classmethod
    def new_ticket(cls, **values):
        return cls.env["helpdesk.ticket"].create(
            {
                "name": "Quote please",
                "description": "<p>For ten chairs.</p>",
                "partner_id": cls.customer.id,
                "team_id": cls.team.id,
                "user_id": cls.olly.id,
                **values,
            }
        )

    def wizard(self, ticket=None, user=None, **values):
        return (
            self.env["helpdesk.ticket.create.lead"]
            .with_user(user or self.olly)
            .with_context(active_id=(ticket or self.ticket).id)
            .create({"user_id": self.sally.id, "team_id": self.sales.id, **values})
        )

    def convert(self, ticket=None, user=None, **values):
        ticket = ticket or self.ticket
        action = self.wizard(ticket, user, **values).pan_action_convert()
        return ticket.pan_lead_id, action

    def receive(self, parent, sender="ada@customer.example.com", extra="", body="Hi"):
        raw = MAIL.format(
            sender=sender, msg_id=f"m{id(body)}", parent=parent, extra=extra, body=body
        )
        with mute_logger("odoo.addons.mail.models.mail_thread"):
            return self.env["mail.thread"].message_process(False, raw)

    def test_opportunity_with_what_is_on_the_ticket(self):
        file = self.env["ir.attachment"].create(
            {
                "name": "plan.txt",
                "raw": b"plan",
                "res_model": "helpdesk.ticket",
                "res_id": self.ticket.id,
            }
        )
        self.ticket.message_post(body="See the plan", attachment_ids=file.ids)
        lead, action = self.convert()
        self.assertEqual(lead.name, "Quote please")
        self.assertIn("ten chairs", lead.description)
        self.assertEqual(lead.partner_id, self.customer)
        self.assertEqual(lead.user_id, self.sally)
        self.assertEqual(lead.team_id, self.sales)
        self.assertEqual(lead.type, "opportunity")
        self.assertEqual(lead.ticket_id, self.ticket)
        # A link on both sides, and the ticket is out of the way.
        self.assertIn(self.ticket.number, " ".join(lead.message_ids.mapped("body")))
        self.assertIn(
            f'data-oe-id="{lead.id}"', " ".join(self.ticket.message_ids.mapped("body"))
        )
        self.assertFalse(self.ticket.active)
        # The agent may not open leads, so they stay in the helpdesk.
        self.assertEqual(action["tag"], "display_notification")
        # The salesperson opens the file without rights in the helpdesk.
        copy = lead.message_ids.attachment_ids
        self.assertNotEqual(copy, file)
        self.assertEqual(copy.with_user(self.sally).raw, b"plan")

    def test_who_sells_gets_the_opportunity(self):
        self.ticket.user_id = self.mona
        lead, action = self.convert(user=self.mona, user_id=self.mona.id)
        self.assertEqual(action["res_model"], "crm.lead")
        self.assertEqual(action["res_id"], lead.id)

    def test_lead_when_the_company_uses_leads(self):
        self.olly.group_ids += self.env.ref("crm.group_use_lead")
        lead, _action = self.convert()
        self.assertEqual(lead.type, "lead")

    def test_customer_choices(self):
        values = {
            "partner_id": False,
            "partner_name": "Bob New",
            "partner_email": "bob@new.example.com",
            "pan_partner_phone": "+31201234567",
        }
        ticket = self.new_ticket(**values)
        wizard = self.wizard(ticket)
        self.assertEqual(wizard.pan_customer, "create")
        wizard.pan_action_convert()
        contact = ticket.pan_lead_id.partner_id
        self.assertEqual(contact.name, "Bob New")
        self.assertEqual(contact.email, "bob@new.example.com")
        self.assertEqual(contact.phone, "+31201234567")
        self.assertEqual(ticket.partner_id, contact)
        # Now somebody has that address.
        ticket = self.new_ticket(**values)
        self.assertEqual(self.wizard(ticket).pan_customer, "exist")
        self.assertEqual(self.wizard(ticket).pan_partner_id, contact)
        lead, _action = self.convert(ticket, pan_customer="none")
        self.assertFalse(lead.partner_id)
        self.assertEqual(lead.contact_name, "Bob New")
        self.assertEqual(lead.email_from, "bob@new.example.com")
        self.assertEqual(lead.phone, "+31201234567")
        self.assertFalse(ticket.partner_id)
        ticket = self.new_ticket(**values)
        lead, _action = self.convert(
            ticket, pan_customer="exist", pan_partner_id=self.customer.id
        )
        self.assertEqual(lead.partner_id, self.customer)
        self.assertEqual(ticket.partner_id, self.customer)

    def test_no_customer_from_nothing(self):
        ticket = self.new_ticket(partner_id=False)
        self.assertEqual(self.wizard(ticket).pan_customer, "none")
        with self.assertRaises(UserError):
            self.convert(ticket, pan_customer="create")
        with self.assertRaises(UserError):
            self.convert(ticket, pan_customer="exist")

    def test_only_who_may_edit_the_ticket(self):
        ticket = self.new_ticket(user_id=self.mona.id)
        with self.assertRaises(AccessError):
            self.convert(ticket)
        with self.assertRaises(AccessError):
            self.convert(ticket, user=self.sally)
        kim = new_test_user(self.env, "pan-kim", groups="base.group_portal")
        with self.assertRaises(AccessError):
            self.convert(ticket, user=kim)
        self.assertFalse(ticket.pan_lead_id)

    def test_twice_is_once(self):
        wizard, again = self.wizard(), self.wizard()
        wizard.pan_action_convert()
        with self.assertRaises(UserError):
            again.pan_action_convert()
        self.assertEqual(len(self.ticket.lead_ids), 1)

    def test_answer_by_mail_goes_to_the_lead(self):
        answer = self.ticket.with_user(self.olly).message_post(
            body="Which chairs?", subtype_xmlid="mail.mt_comment"
        )
        lead, _action = self.convert()
        self.assertEqual(self.receive(answer.message_id, body="Red ones"), lead.id)
        message = lead.message_ids[0]
        self.assertIn("Red ones", message.body)
        self.assertEqual(message.author_id, self.customer)
        self.assertIn(self.sally.partner_id, message.notified_partner_ids)
        self.assertFalse(self.ticket.active)

    def test_answer_in_the_portal_goes_to_the_lead(self):
        lead, _action = self.convert()
        self.ticket.message_post(
            body="Blue ones",
            author_id=self.customer.id,
            subtype_xmlid="mail.mt_comment",
            message_type="comment",
        )
        self.assertIn("Blue ones", lead.message_ids[0].body)
        self.assertEqual(lead.message_ids[0].author_id, self.customer)
        self.assertFalse(self.ticket.active)

    def test_lead_without_salesperson_asks_somebody_to_look(self):
        self.sales.user_id = self.mona
        answer = self.ticket.message_post(body="?", subtype_xmlid="mail.mt_comment")
        lead, _action = self.convert(user_id=False)
        self.assertFalse(lead.user_id)
        self.receive(answer.message_id, body="One")
        self.receive(answer.message_id, body="Two")
        self.assertEqual(lead.activity_ids.user_id, self.mona)
        self.assertEqual(len(lead.activity_ids), 1)

    def test_answer_nobody_would_read_brings_the_ticket_back(self):
        answer = self.ticket.message_post(body="?", subtype_xmlid="mail.mt_comment")
        lead, _action = self.convert()
        lead.action_set_lost()
        self.assertEqual(self.receive(answer.message_id), self.ticket.id)
        self.assertTrue(self.ticket.active)
        # It can be converted again.
        again, _action = self.convert()
        self.assertNotEqual(again, lead)
        again.unlink()
        self.receive(answer.message_id, body="Hello?")
        self.assertTrue(self.ticket.active)

    def test_merged_leads_take_the_ticket_along(self):
        answer = self.ticket.message_post(body="?", subtype_xmlid="mail.mt_comment")
        lead, _action = self.convert()
        other = self.env["crm.lead"].create(
            {"name": "Older", "type": "opportunity", "probability": 99}
        )
        kept = (lead | other).merge_opportunity()
        self.assertEqual(self.ticket.pan_lead_id, kept)
        self.assertEqual(kept.ticket_id, self.ticket)
        self.assertEqual(self.receive(answer.message_id), kept.id)

    def test_customer_reads_nothing_of_the_lead(self):
        kim = new_test_user(self.env, "pan-kim", groups="base.group_portal")
        ticket = self.new_ticket(partner_id=kim.partner_id.id)
        self.convert(ticket)
        for name in ("pan_lead_id", "lead_ids", "lead_count"):
            with self.assertRaises(AccessError):
                ticket.with_user(kim).read([name])

    def test_agent_without_sales_rights_opens_the_form(self):
        self.convert()
        Ticket = self.ticket.with_user(self.olly)
        view = self.env.ref("helpdesk_mgmt.ticket_view_form")
        arch = Ticket.get_view(view.id, "form")["arch"]
        self.assertIn("Convert to Opportunity", arch)
        self.assertNotIn("lead_ids", arch)
        names = [n for n in Ticket.fields_get() if n in arch]
        self.assertTrue(Ticket.read(names))

    def test_lead_is_written_by_the_conversion_only(self):
        lead = self.env["crm.lead"].create({"name": "Somebody else's"})
        with self.assertRaises(AccessError):
            self.ticket.with_user(self.olly).pan_lead_id = lead
