# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from datetime import timedelta

from markupsafe import Markup

from odoo import SUPERUSER_ID, fields, models
from odoo.tools import email_normalize, escape_psql, html2plaintext


class ChatbotScriptStep(models.Model):
    _inherit = "chatbot.script.step"

    step_type = fields.Selection(
        selection_add=[("create_ticket", "Create Ticket")],
        ondelete={"create_ticket": "cascade"},
    )
    pan_helpdesk_team_id = fields.Many2one(
        "helpdesk.ticket.team",
        string="Helpdesk Team",
        index="btree_not_null",
        ondelete="set null",
        prefetch=False,
    )

    def _process_step(self, discuss_channel):
        self.ensure_one()
        if self.step_type != "create_ticket":
            return super()._process_step(discuss_channel)
        ticket = self._pan_create_ticket(discuss_channel)
        body = self.message or Markup("")
        if ticket:
            number = self.env._("Ticket number: %s", ticket.number)
            body += Markup("<p>%s</p>") % number
        return discuss_channel._chatbot_post_message(self.chatbot_script_id, body)

    def _pan_create_ticket(self, discuss_channel):
        """The ticket of this step, or none for an address that sent in too many."""
        # Fills in an email or phone the customer who is signed in did not have yet.
        given = self._chatbot_prepare_customer_values(
            discuss_channel, create_partner=False, update_partner=True
        )
        # As a mail: the visitor may not make tickets, the bot does.
        chat = discuss_channel.with_user(SUPERUSER_ID).with_context(pan_by_visitor=True)
        # Who is signed in does not wait for a stranger who typed their address.
        typed = given["email"] if self.env.user._is_public() else None
        if self._pan_too_many(chat, typed):
            return chat.env["helpdesk.ticket"]
        question = self._find_first_user_free_input(discuss_channel)
        title = " ".join(html2plaintext(question.sudo().body or "").split())[:100]
        title = title or self.env._("%s's New Ticket", self.chatbot_script_id.title)
        return chat._pan_create_ticket(
            title, self.with_env(chat.env).pan_helpdesk_team_id
        )

    def _pan_too_many(self, chat, email):
        """As many as Odoo takes by mail from one address before it stops, and the
        same for one chat that is started over all the time."""
        get_param = chat.env["ir.config_parameter"].get_param
        minutes = int(get_param("mail.gateway.loop.minutes", 120))
        most = int(get_param("mail.gateway.loop.threshold", 20))
        same = fields.Domain("pan_livechat_channel_id", "=", chat.id)
        if email := email_normalize(email or ""):
            same |= fields.Domain("partner_email", "=ilike", escape_psql(email))
        recent = [
            ("pan_livechat_channel_id", "!=", False),
            ("create_date", ">=", fields.Datetime.now() - timedelta(minutes=minutes)),
        ]
        Ticket = chat.env["helpdesk.ticket"].with_context(active_test=False)
        return Ticket.search_count(same & fields.Domain(recent)) >= most
