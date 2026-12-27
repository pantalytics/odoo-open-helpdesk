# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo.addons.pan_helpdesk.tests.common import HelpdeskCase
from odoo.addons.sms.tests.common import MockSMS
from odoo.exceptions import AccessError
from odoo.tests.common import new_test_user, tagged


@tagged("post_install", "-at_install")
class TestStageSms(HelpdeskCase, MockSMS):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.solved = cls.env.ref("pan_helpdesk_sms.sms_template_solved")
        cls.customer.write(
            {"phone": "+31 20 123 4567", "country_id": cls.env.ref("base.nl").id}
        )

    def new_ticket(self, **values):
        return self.env["helpdesk.ticket"].create(
            {
                "name": "Printer on fire",
                "partner_id": self.customer.id,
                "team_id": self.team.id,
                **values,
            }
        )

    def texts(self, ticket, **values):
        with self.mockSMSGateway():
            ticket.write(values or {"stage_id": self.stage_done.id})
        return self._new_sms

    def test_nothing_until_a_template_is_chosen(self):
        self.assertFalse(
            self.env["helpdesk.ticket.stage"].search([]).pan_sms_template_id
        )
        self.assertFalse(self.texts(self.new_ticket()))

    def test_once_to_the_phone_on_the_ticket(self):
        self.stage_done.pan_sms_template_id = self.solved
        ticket = self.new_ticket(pan_partner_phone="+31201112222")
        sms = self.texts(ticket)
        self.assertEqual(sms.mapped("number"), ["+31201112222"])
        self.assertIn(ticket.number, sms.body)
        self.assertFalse(self.texts(ticket, stage_id=self.stage_progress.id))
        self.assertFalse(self.texts(ticket))
        self.assertFalse(self.texts(ticket, name="Same stage"))

    def test_phone_of_the_customer(self):
        self.stage_done.pan_sms_template_id = self.solved
        ticket = self.new_ticket()
        ticket.pan_partner_phone = False
        self.assertEqual(self.texts(ticket).mapped("number"), ["+31201234567"])

    def test_without_a_contact_or_a_number(self):
        self.stage_done.pan_sms_template_id = self.solved
        ticket = self.new_ticket(partner_id=False, pan_partner_phone="+31201112222")
        self.assertEqual(self.texts(ticket).mapped("number"), ["+31201112222"])
        ticket = self.new_ticket(partner_id=False)
        self.assertFalse(self.texts(ticket))
        self.assertEqual(ticket.stage_id, self.stage_done)

    def test_a_new_ticket(self):
        received = self.env.ref("pan_helpdesk_sms.sms_template_received")
        self.stage_new.pan_sms_template_id = received
        with self.mockSMSGateway():
            ticket = self.new_ticket()
            self.assertIn(ticket.number, self._new_sms.body)
        with self.mockSMSGateway():
            self.env["helpdesk.ticket"].with_context(
                pan_no_acknowledgement=True
            ).create(
                {
                    "name": "Report",
                    "partner_id": self.customer.id,
                    "team_id": self.team.id,
                }
            )
            self.assertFalse(self._new_sms)

    def test_stranger_makes_us_text_nobody(self):
        received = self.env.ref("pan_helpdesk_sms.sms_template_received")
        self.stage_new.pan_sms_template_id = received
        Ticket = self.env["helpdesk.ticket"]
        values = {
            "name": "Fake",
            "team_id": self.team.id,
            "pan_partner_phone": "+882123456789",
        }
        public = self.env.ref("base.public_user")
        with self.mockSMSGateway():
            Ticket.with_user(public).sudo().create(values)
            Ticket.with_context(pan_by_visitor=True).create(values)
            self.assertFalse(self._new_sms)

    def test_not_for_a_merge(self):
        self.stage_new.pan_sms_template_id = self.solved
        self.stage_done.pan_sms_template_id = self.solved
        with self.mockSMSGateway():
            one, two = self.new_ticket(), self.new_ticket()
        with self.mockSMSGateway():
            self.env["helpdesk.ticket.merge"].with_context(
                active_ids=(one | two).ids
            ).create(
                {
                    "ticket_ids": [(6, 0, (one | two).ids)],
                    "create_new_ticket": True,
                    "dst_ticket_name": "Both",
                    "dst_helpdesk_team_id": self.team.id,
                }
            ).merge_tickets()
            self.assertFalse(self._new_sms)
        self.assertFalse(self.texts(two))  # in the archive

    def test_agent_and_customer_move_it(self):
        self.stage_done.pan_sms_template_id = self.solved
        olly = new_test_user(
            self.env, "pan-olly", groups="helpdesk_mgmt.group_helpdesk_user_own"
        )
        ticket = self.new_ticket(user_id=olly.id)
        self.assertTrue(self.texts(ticket.with_user(olly)))
        kim = new_test_user(self.env, "pan-kim", groups="base.group_portal")
        kim.partner_id.phone = "+31201113333"
        ticket = self.new_ticket(partner_id=kim.partner_id.id)
        sms = self.texts(ticket.with_user(kim).sudo())
        self.assertNotEqual(sms.mail_message_id.author_id, kim.partner_id)
        for record, name in (
            (ticket, "pan_sms_stage_ids"),
            (self.stage_done, "pan_sms_template_id"),
        ):
            with self.assertRaises(AccessError):
                record.with_user(kim).read([name])

    def test_manager_writes_the_templates_of_tickets_only(self):
        mona = new_test_user(
            self.env, "pan-mona", groups="helpdesk_mgmt.group_helpdesk_manager"
        )
        mine, other = self.env["sms.template"].create(
            [
                {"name": "x", "body": "x", "model_id": self.env.ref(model).id}
                for model in (
                    "helpdesk_mgmt.model_helpdesk_ticket",
                    "base.model_res_partner",
                )
            ]
        )
        mine.with_user(mona).body = "Done"
        with self.assertRaises(AccessError):
            other.with_user(mona).body = "y"

    def test_in_the_language_of_the_customer(self):
        self.env["res.lang"]._activate_lang("nl_NL")
        self.env["ir.module.module"].search(
            [("name", "=", "pan_helpdesk_sms")]
        )._update_translations(["nl_NL"])
        self.customer.lang = "nl_NL"
        self.stage_done.pan_sms_template_id = self.solved
        self.assertIn("opgelost", self.texts(self.new_ticket()).body)
