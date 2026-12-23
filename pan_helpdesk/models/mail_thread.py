# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import models


def header(message, name):
    return str(message.get(name) or "").split(";")[0].strip().lower()


def automatic_kind(message):
    """What kind of mail nobody typed this is, or False when somebody did.

    "reply": an out-of-office answer, there is nothing in it. "sent": a program sent
    it, and that can be one that passes on what a customer wrote. "bulk": it only
    says it went through one, as forwarders do.
    """
    submitted = header(message, "Auto-Submitted")
    precedence = header(message, "Precedence")
    if (
        submitted == "auto-replied"
        or precedence == "auto_reply"
        or any(
            header(message, name) not in ("", "no")
            for name in ("X-Autoreply", "X-Autorespond")
        )
    ):
        return "reply"
    if submitted not in ("", "no"):
        return "sent"
    if precedence in ("bulk", "junk"):
        return "bulk"
    return False


class MailThread(models.AbstractModel):
    _inherit = "mail.thread"

    def _message_route_process(self, message, message_dict, routes):
        """The parsed mail has no headers: say here that it is an automatic one."""
        if kind := automatic_kind(message):
            self = self.with_context(pan_automatic_mail=kind)
        # A person wrote to a list, but an answer would go to a program all the same.
        if kind or header(message, "Precedence") == "list":
            self = self.with_context(pan_no_acknowledgement=True)
        routes = [self._pan_follow_merge(route) for route in routes or ()]
        return super()._message_route_process(message, message_dict, routes)

    def _pan_follow_merge(self, route):
        """An answer to a mail about a merged ticket goes to where that one went on."""
        model, thread_id, *rest = route
        if model == "helpdesk.ticket" and thread_id:
            ticket = self.env[model].sudo().browse(thread_id).exists()
            thread_id = ticket._pan_merged_target().id or thread_id
        return (model, thread_id, *rest)
