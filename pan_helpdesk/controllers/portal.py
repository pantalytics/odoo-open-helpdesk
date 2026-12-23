# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo.addons.helpdesk_mgmt.controllers.main import HelpdeskTicketController
from odoo.addons.helpdesk_mgmt.controllers.myaccount import CustomerPortalHelpdesk
from odoo.exceptions import AccessError
from odoo.http import request, route


def hidden(ticket_id):
    """Whether this ticket is of a team customers do not see, link or no link."""
    ticket = request.env["helpdesk.ticket"].sudo().browse(int(ticket_id)).exists()
    return request.env.user.share and ticket._pan_hidden_from_customer()


class PanPortal(CustomerPortalHelpdesk):
    def _document_check_access(self, model_name, document_id, access_token=None):
        if model_name == "helpdesk.ticket" and hidden(document_id):
            raise AccessError(request.env._("This ticket is not in the portal."))
        return super()._document_check_access(model_name, document_id, access_token)


class PanTicketController(HelpdeskTicketController):
    @route()
    def submit_ticket(self, **kw):
        """A ticket can go to a team customers do not see: say that it arrived."""
        response = super().submit_ticket(**kw)
        ticket_id = int(response.location.rsplit("/", 1)[-1])
        if not hidden(ticket_id):
            return response
        request.session["pan_ticket_received"] = ticket_id
        return request.redirect("/my/tickets/received")

    @route("/my/tickets/received", type="http", auth="user", website=True)
    def pan_ticket_received(self, **kw):
        ticket_id = request.session.get("pan_ticket_received") or 0
        ticket = request.env["helpdesk.ticket"].sudo().browse(ticket_id).exists()
        if not ticket or ticket.create_uid != request.env.user:
            return request.redirect("/my/tickets")
        values = {"page_name": "ticket", "number": ticket.number, "title": ticket.name}
        return request.render("pan_helpdesk.portal_ticket_received", values)

    @route()
    def support_ticket_close(self, **kw):
        if hidden(kw.get("ticket_id") or 0):
            return request.redirect("/my")
        return super().support_ticket_close(**kw)

    def _get_teams(self):
        return super()._get_teams().filtered("pan_portal_visible")
