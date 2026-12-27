# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from unittest.mock import patch

from odoo import Command
from odoo.addons.im_livechat.tests.chatbot_common import ChatbotCase
from odoo.addons.pan_helpdesk.tests.common import HelpdeskCase
from odoo.addons.pan_helpdesk_livechat import hooks
from odoo.exceptions import AccessError, UserError
from odoo.tests import new_test_user, tagged


@tagged("post_install", "-at_install")
class TestLivechat(HelpdeskCase, ChatbotCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.agent = new_test_user(
            cls.env,
            login="chat_agent",
            groups="im_livechat.im_livechat_group_user,helpdesk_mgmt.group_helpdesk_user",
        )
        cls.repairs = cls.env["helpdesk.ticket.team"].create({"name": "Repairs"})
        cls.step_ask, cls.step_mail, cls.step_ticket = cls.env[
            "chatbot.script.step"
        ].create(
            [
                {
                    "chatbot_script_id": cls.chatbot_script.id,
                    "step_type": step_type,
                    "message": message,
                    "sequence": sequence,
                    "triggering_answer_ids": [
                        Command.set(cls.step_dispatch_documentation.ids)
                    ],
                }
                for step_type, message, sequence in (
                    ("free_input_single", "What is wrong?", 90),
                    ("question_email", "Your address?", 91),
                    ("create_ticket", "Thank you.", 92),
                )
            ]
        )
        cls.step_ticket.pan_helpdesk_team_id = cls.repairs
        cls.chat_channel = cls.env.ref("pan_helpdesk_livechat.ticket_channel_chat")

    def setUp(self):
        super().setUp()
        self.start = self.env["helpdesk.ticket"].search([], order="id desc", limit=1).id

    def tickets(self):
        return self.env["helpdesk.ticket"].search([("id", ">", self.start or 0)])

    def chat(self):
        data = self.make_jsonrpc_request(
            "/im_livechat/get_session",
            {
                "channel_id": self.livechat_channel.id,
                "chatbot_script_id": self.chatbot_script.id,
            },
        )
        return self.env["discuss.channel"].browse(data["channel_id"])

    def talk_to_the_bot(self, email="vera@visitor.example.com"):
        chat = self.chat()
        step = self._post_answer_and_trigger_next_step
        step(chat, chatbot_script_answer=self.step_dispatch_documentation)
        while chat.chatbot_current_step_id != self.step_ask:
            self.make_jsonrpc_request("/chatbot/step/trigger", {"channel_id": chat.id})
        step(chat, body="The printer burns")
        self.assertEqual(chat.chatbot_current_step_id, self.step_mail)
        step(chat, email=email)
        self.assertEqual(chat.chatbot_current_step_id, self.step_ticket)
        return chat

    def command(self, chat, body, user=None):
        """What the agent gets to see for it."""
        sent = []
        Users = type(self.env["res.users"])
        with patch.object(
            Users, "_bus_send_transient_message", lambda _s, _c, text: sent.append(text)
        ):
            chat.with_user(user or self.agent).execute_command_ticket(body=body)
        return sent[0]

    def with_agent(self, chat):
        chat._add_members(users=self.agent)
        return chat

    # The chatbot

    def test_ticket_from_the_chatbot(self):
        chat = self.talk_to_the_bot()
        ticket = self.tickets()
        self.assertEqual(len(ticket), 1)
        self.assertEqual(ticket.name, "The printer burns")
        self.assertEqual(ticket.team_id, self.repairs)
        self.assertEqual(ticket.channel_id, self.chat_channel)
        self.assertEqual(ticket.partner_email, "vera@visitor.example.com")
        self.assertFalse(ticket.user_id)
        self.assertEqual(ticket.pan_livechat_channel_id, chat)
        self.assertIn("What is wrong?", ticket.description)
        self.assertIn("The printer burns", ticket.description)
        last = chat.message_ids.sorted("id")[-1]
        self.assertIn("Thank you.", last.body)
        self.assertIn(ticket.number, last.body)

    def test_chatbot_links_the_contact_of_the_address(self):
        self.talk_to_the_bot(email=self.customer.email)
        self.assertEqual(self.tickets().partner_id, self.customer)

    def test_chatbot_and_a_customer_who_is_signed_in(self):
        user = new_test_user(self.env, login="chat_portal", groups="base.group_portal")
        user.partner_id.email = "portal@customer.example.com"
        self.authenticate("chat_portal", "chat_portal")
        self.talk_to_the_bot(email=self.customer.email)
        self.assertEqual(self.tickets().partner_id, user.partner_id)

    def test_chatbot_customer_of_another_company(self):
        company = self.env["res.company"].create({"name": "Second company"})
        self.repairs.company_id = self.env.ref("base.main_company")
        self.customer.company_id = company
        self.talk_to_the_bot(email=self.customer.email)
        self.assertEqual(self.tickets().company_id, self.repairs.company_id)
        self.assertNotEqual(self.tickets().partner_id, self.customer)

    def test_chatbot_team_that_was_archived(self):
        self.repairs.active = False
        self.talk_to_the_bot()
        self.assertTrue(self.tickets().team_id.active)

    def test_chatbot_flood_of_one_address_stops(self):
        self.env["ir.config_parameter"].set_param("mail.gateway.loop.threshold", 1)
        self.talk_to_the_bot()
        chat = self.talk_to_the_bot()
        self.assertEqual(len(self.tickets()), 1)
        last = chat.message_ids.sorted("id")[-1]
        self.assertNotIn("Ticket number", last.body)

    def test_chatbot_flood_does_not_stop_the_mail(self):
        self.talk_to_the_bot()
        domain = self.env["helpdesk.ticket"]._detect_loop_sender_domain(
            "vera@visitor.example.com"
        )
        self.assertTrue(self.tickets())
        self.assertFalse(self.env["helpdesk.ticket"].search(domain) & self.tickets())

    # The agent

    def test_command_makes_a_ticket(self):
        chat = self.with_agent(self.talk_to_the_bot())
        self.livechat_channel.pan_helpdesk_team_id = self.team
        self.start = self.tickets().id
        file = (
            self.env["ir.attachment"]
            .with_user(self.agent)
            .create({"name": "photo.txt", "raw": b"x"})
        )
        chat.with_user(self.agent).message_post(
            body="I come and look", message_type="comment", attachment_ids=file.ids
        )
        before = len(chat.message_ids)
        answer = self.command(chat, "/ticket Fire & <i>smoke</i>")
        ticket = self.tickets()
        self.assertEqual(ticket.name, "Fire & smoke")
        self.assertIn(ticket.number, answer)
        self.assertEqual(ticket.team_id, self.team)
        self.assertEqual(ticket.channel_id, self.chat_channel)
        self.assertEqual(ticket.partner_email, "vera@visitor.example.com")
        self.assertEqual(ticket.create_uid, self.agent)
        self.assertFalse(ticket.user_id)
        self.assertIn("The printer burns", ticket.description)
        self.assertIn("I come and look", ticket.description)
        self.assertIn("photo.txt", ticket.attachment_ids.mapped("name"))
        # the visitor sees nothing of it
        self.assertEqual(len(chat.message_ids), before)

    def test_command_without_a_title(self):
        chat = self.with_agent(self.chat())
        self.assertIn("/ticket", self.command(chat, "/ticket  "))
        self.assertFalse(self.tickets())

    def test_command_of_who_may_not(self):
        chat = self.with_agent(self.chat())
        colleague = new_test_user(
            self.env, login="chat_only", groups="im_livechat.im_livechat_group_user"
        )
        chat._add_members(users=colleague)
        with self.assertRaises(AccessError):
            self.command(chat, "/ticket X", user=colleague)
        with self.assertRaises(AccessError):
            self.command(chat, "/ticket X", user=self.env.ref("base.public_user"))
        self.assertFalse(self.tickets())

    def test_command_outside_a_live_chat(self):
        channel = self.env["discuss.channel"].create({"name": "General"})
        channel._add_members(users=self.agent)
        with self.assertRaises(UserError):
            self.command(channel, "/ticket X")

    def test_open_the_chat_from_the_ticket(self):
        chat = self.talk_to_the_bot()
        self.tickets().with_user(self.agent).pan_action_view_chat()
        chat.unlink()
        self.assertTrue(self.tickets().exists())

    def test_live_chat_of_a_team(self):
        self.repairs.user_ids = self.agent
        action = self.repairs.pan_action_livechat()
        channel = self.env["im_livechat.channel"].browse(action["res_id"])
        self.assertEqual(channel.pan_helpdesk_team_id, self.repairs)
        self.assertEqual(channel.user_ids, self.agent)
        self.assertEqual(self.repairs.pan_action_livechat()["res_id"], channel.id)
        with self.assertRaises(AccessError):
            self.repairs.with_user(self.agent).pan_action_livechat()

    def test_channel_stays_after_the_uninstall(self):
        hooks.uninstall_hook(self.env)
        self.assertFalse(
            self.env.ref(
                "pan_helpdesk_livechat.ticket_channel_chat", raise_if_not_found=False
            )
        )
        self.assertTrue(self.chat_channel.exists())
