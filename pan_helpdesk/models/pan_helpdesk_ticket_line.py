# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import api, models
from odoo.exceptions import AccessError
from odoo.fields import Domain


class PanHelpdeskTicketLine(models.AbstractModel):
    """A report on tickets, with a `ticket_id`. Its query knows no record rules, so a
    line is for who may read the ticket: of their companies, teams and private teams."""

    _name = "pan.helpdesk.ticket.line"
    _description = "Report line of a ticket"

    def _readable_tickets(self, domain=Domain.TRUE):
        Ticket = self.env["helpdesk.ticket"].with_context(active_test=False)
        if not self.env.user.has_group("helpdesk_mgmt.group_helpdesk_user_own"):
            # A visitor may not even search.
            return Ticket.sudo()._search(Domain.FALSE)
        return Ticket._search(domain)

    @api.model
    def _search(self, domain, *args, bypass_access=False, **kwargs):
        if not (self.env.su or bypass_access):
            domain = Domain(domain) & Domain(
                "ticket_id", "in", self._readable_tickets()
            )
        return super()._search(domain, *args, bypass_access=bypass_access, **kwargs)

    def _check_access(self, operation):
        result = super()._check_access(operation)
        if self.env.su or not self.ids:
            return result
        denied = result[0] if result else self.browse()
        rest = (self - denied).sudo()
        readable = self._readable_tickets([("id", "in", rest.ticket_id.ids)])
        readable = set(readable.get_result_ids())
        unseen = rest.filtered(lambda line: line.ticket_id.id not in readable)
        if not unseen:
            return result
        return denied | self.browse(unseen.ids), lambda: AccessError(
            self.env._("This line is of a ticket you cannot open.")
        )

    def action_open_ticket(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "res_model": "helpdesk.ticket",
            "res_id": self.ticket_id.id,
            "views": [(False, "form")],
        }
