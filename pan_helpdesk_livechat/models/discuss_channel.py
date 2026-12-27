# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from markupsafe import Markup

from odoo import api, models
from odoo.exceptions import UserError
from odoo.tools import html2plaintext


class DiscussChannel(models.Model):
    _inherit = "discuss.channel"

    def execute_command_ticket(self, **kwargs):
        """/ticket <title>, by an agent in a live chat. Only the agent sees the answer."""
        self.ensure_one()
        self.check_access("read")
        self.env["helpdesk.ticket"].check_access("create")
        if self.channel_type != "livechat" or not self.env.user._is_internal():
            raise UserError(self.env._("This works in a live chat."))
        title = html2plaintext(kwargs.get("body") or "").strip()
        title = " ".join(title.removeprefix("/ticket").split())
        if title:
            # sudo: a ticket of a team this agent is not in, as the chat asks for
            ticket = self.sudo()._pan_create_ticket(title)
            message = self.env._("Created a new ticket: %s", ticket._get_html_link())
        else:
            message = self.env._(
                "Create a new ticket with: %s",
                Markup("<pre>/ticket <i>%s</i></pre>") % self.env._("ticket title"),
            )
        self.env.user._bus_send_transient_message(self, message)

    @api.private
    def _pan_create_ticket(self, title, team=None):
        """A ticket with what was said in this live chat, on the road a mail to the
        team takes. The caller decides whether that is allowed."""
        self.ensure_one()
        Ticket = self.env["helpdesk.ticket"]
        # A deleted or archived team takes no tickets.
        team = (team or self.livechat_channel_id.pan_helpdesk_team_id).filtered(
            "active"
        )
        team = team or Ticket._pan_default_team()
        given = self._chatbot_find_customer_values_in_messages(
            {"question_email": "email", "question_phone": "phone"}
        )
        customer = self.livechat_customer_partner_ids[:1]
        email = customer.email or given.get("email")
        name = customer.name or self.livechat_customer_guest_ids[:1].name
        phone = customer.phone or given.get("phone")
        if not customer and email:
            customer = team._partner_find_from_emails_single([email], no_create=True)
        if customer.company_id and team.company_id not in (
            customer.company_id,
            self.env["res.company"],
        ):
            customer = customer.browse()
        channel = self.env.ref(
            "pan_helpdesk_livechat.ticket_channel_chat", raise_if_not_found=False
        )
        transcript, files = self._pan_transcript()
        ticket = Ticket.message_new(
            {
                "subject": title[:200],
                "body": transcript,
                "email_from": email,
                "author_id": customer[:1].id,
            },
            {
                "team_id": team.id,
                "partner_name": name or email,
                "partner_email": email,
                "pan_partner_phone": phone,
                "channel_id": channel.id if channel else False,
                "pan_livechat_channel_id": self.id,
            },
        )
        for file in files:
            file.copy({"res_model": ticket._name, "res_id": ticket.id})
        return ticket

    @api.private
    def _pan_transcript(self):
        """What was said, and the files. Odoo's own leaves out what a person says after
        the chatbot, and links to files only who is in the chat can open."""
        # A chat that was started over begins again.
        start = min(self.chatbot_message_ids.mail_message_id.ids, default=0)
        messages = self.message_ids.filtered(
            lambda m: m.id >= start and m.message_type != "notification"
        ).sorted("id")
        messages -= messages._filter_empty()
        text = Markup("")
        speaker = None
        for message in messages:
            author = message.author_id or message.author_guest_id
            if author != speaker:
                speaker = author
                name = message.author_id.user_livechat_username or author.name
                text += Markup("<p><strong>%s</strong></p>") % (name or "")
            lines = html2plaintext(message.body or "").strip().split("\n")
            lines += message.attachment_ids.mapped("name")
            text += Markup("<p>%s</p>") % Markup("<br>").join(filter(None, lines))
        return text, messages.attachment_ids
