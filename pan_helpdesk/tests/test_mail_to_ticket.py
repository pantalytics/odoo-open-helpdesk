# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from datetime import datetime
from unittest.mock import patch

from odoo.addons.pan_helpdesk.models.pan_helpdesk_assistant import (
    PanHelpdeskAssistant,
)
from odoo.tests.common import tagged
from odoo.tools import mute_logger

from .common import HelpdeskCase

MAIL = """From: Ada Customer <ada@customer.example.com>
To: support@help.example.com
Subject: {subject}
Message-ID: <{msg_id}@customer.example.com>
{extra}Date: Mon, 07 Dec 2026 09:00:00 +0000
MIME-Version: 1.0
Content-Type: text/plain; charset=utf-8

{body}
"""

MONDAY_9 = datetime(2026, 12, 7, 9, 0)


@tagged("post_install", "-at_install")
class TestMailToTicket(HelpdeskCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        domain = cls.env["mail.alias.domain"].create({"name": "help.example.com"})
        cls.env.company.alias_domain_id = domain
        cls.team.alias_id.alias_domain_id = domain

    def receive(
        self, subject="Printer on fire", msg_id="first", extra="", body="Help."
    ):
        raw = MAIL.format(subject=subject, msg_id=msg_id, extra=extra, body=body)
        with mute_logger("odoo.addons.mail.models.mail_thread"):
            return self.env["mail.thread"].message_process(False, raw)

    def test_mail_to_the_team_address_is_a_ticket(self):
        with self.at(MONDAY_9):
            self.env.cr._now = MONDAY_9
            ticket = self.env["helpdesk.ticket"].browse(self.receive())
        self.assertEqual(ticket.name, "Printer on fire")
        self.assertEqual(ticket.team_id, self.team)
        self.assertEqual(ticket.partner_id, self.customer)
        self.assertEqual(
            ticket.channel_id,
            self.env.ref("helpdesk_mgmt.helpdesk_ticket_channel_email"),
        )
        self.assertEqual(ticket.stage_id, self.stage_new)
        # Medium priority by default: a response in 8 and a resolution in 24
        # working hours, Monday 9:00 on a 9-hour day.
        deadlines = {s.sla_id.hours: s.deadline for s in ticket.ticket_sla_ids}
        self.assertEqual(deadlines[8], datetime(2026, 12, 7, 17, 0))
        self.assertEqual(deadlines[24], datetime(2026, 12, 9, 15, 0))
        self.assertEqual(ticket.pan_sla_deadline, datetime(2026, 12, 7, 17, 0))
        # The customer hears back that the ticket exists. Odoo sends the
        # stage's template when the transaction commits.
        self.env.cr.precommit.run()
        ack = self.env["mail.mail"].search(
            [("model", "=", "helpdesk.ticket"), ("res_id", "=", ticket.id)]
        )
        self.assertIn(ticket.number, " ".join(ack.mapped("subject")))

        # Their reply lands on the same ticket.
        reply = self.receive(
            subject=f"Re: Printer on fire [{ticket.number}]",
            msg_id="second",
            extra="In-Reply-To: <first@customer.example.com>\n",
            body="Still burning.",
        )
        self.assertEqual(reply, ticket.id)
        self.assertEqual(
            self.env["helpdesk.ticket"].search_count(
                [("name", "=", "Printer on fire")]
            ),
            1,
        )

    def test_no_acknowledgement_to_a_program(self):
        """Two programs would answer each other for ever. The ticket is there."""
        marked = (
            "Auto-Submitted: auto-generated",
            "Auto-Submitted: auto-replied",
            "Precedence: bulk",
            "Precedence: junk",
            "Precedence: List",
        )
        for number, header in enumerate((*marked, "Auto-Submitted: no", "X-Any: 1")):
            msg_id = f"program-{number}"
            ticket_id = self.receive(msg_id=msg_id, extra=f"{header}\n")
            ticket = self.env["helpdesk.ticket"].browse(ticket_id)
            self.assertEqual(ticket.team_id, self.team, header)
            self.assertEqual(ticket.stage_id, self.stage_new, header)
            self.env.cr.precommit.run()
            mails = self.env["mail.mail"].search(
                [("model", "=", "helpdesk.ticket"), ("res_id", "=", ticket.id)]
            )
            self.assertEqual(bool(mails), header not in marked, header)

    def test_stranger_is_greeted_by_name(self):
        raw = MAIL.format(subject="Hi", msg_id="new", extra="", body="Hello.")
        raw = raw.replace("Ada Customer <ada@", "Noor New <noor@")
        ticket = self.env["helpdesk.ticket"].browse(
            self.env["mail.thread"].message_process(False, raw)
        )
        self.assertFalse(ticket.partner_id)
        self.assertEqual(ticket.partner_name, "Noor New")

    def test_stranger_becomes_a_customer(self):
        """The acknowledgement makes a contact of who wrote: under their name, and it
        is the customer of the ticket, who finds it in the portal later."""
        raw = MAIL.format(subject="Hi", msg_id="new", extra="", body="Hello.")
        raw = raw.replace("Ada Customer <ada@", "Noor New <noor@")
        ticket = self.env["helpdesk.ticket"].browse(
            self.env["mail.thread"].message_process(False, raw)
        )
        self.env.cr.precommit.run()
        contact = self.env["res.partner"].search(
            [("email_normalized", "=", "noor@customer.example.com")]
        )
        self.assertEqual(contact.name, "Noor New")
        self.assertEqual(ticket.partner_id, contact)
        self.assertEqual(ticket.partner_name, "Noor New")
        mails = self.env["mail.mail"].search(
            [("model", "=", "helpdesk.ticket"), ("res_id", "=", ticket.id)]
        )
        self.assertEqual(len(mails), 1)

    def test_looking_for_recipients_changes_no_customer(self):
        ticket = self.open_ticket(
            MONDAY_9, partner_id=False, partner_email=self.customer.email
        )
        ticket._message_get_suggested_recipients()
        self.assertFalse(ticket.partner_id)

    def test_agent_reply_is_the_first_response(self):
        ticket = self.open_ticket(MONDAY_9)
        response = ticket.ticket_sla_ids.filtered(lambda s: s.sla_id.hours == 8)
        ticket.message_post(
            body="Internal: check the toner.", subtype_xmlid="mail.mt_note"
        )
        self.assertEqual(ticket.stage_id, self.stage_new, "a note is not a response")
        self.assertFalse(ticket.pan_first_response_date)
        with self.at(datetime(2026, 12, 7, 10, 0)):
            ticket.with_user(self.agent).message_post(
                body="We are on it.",
                message_type="comment",
                subtype_xmlid="mail.mt_comment",
            )
        self.assertEqual(ticket.stage_id, self.stage_progress)
        self.assertEqual(ticket.pan_first_response_date, datetime(2026, 12, 7, 10, 0))
        self.assertEqual(response.state, "accomplished")

    def test_mail_seam_and_ai_seam(self):
        """Mail Pro hands a parsed mail to the team; an assistant triages it."""
        msg = {
            "subject": "Invoice question",
            "body": "<p>Where is my invoice?</p>",
            "email_from": "ada@customer.example.com",
            "author_id": self.customer.id,
            "message_id": "<seam@customer.example.com>",
            "message_type": "email",
        }
        vip = self.env["helpdesk.ticket.tag"].create({"name": "VIP"})

        def triage(model, ticket):
            return {"priority": "3", "tag_ids": [(4, vip.id)]}

        with patch.object(PanHelpdeskAssistant, "_triage", triage):
            ticket = self.team.pan_ticket_from_mail(msg)
        self.assertEqual(ticket.team_id, self.team)
        self.assertEqual(ticket.priority, "3")
        self.assertIn(vip, ticket.tag_ids)
        self.assertEqual(
            sorted(ticket.ticket_sla_ids.mapped("sla_id.hours")),
            [1, 4],
            "the SLAs follow the priority the assistant set",
        )
        # Without an assistant module nothing is suggested.
        self.assertFalse(ticket.pan_action_suggest_reply())
