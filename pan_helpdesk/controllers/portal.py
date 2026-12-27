# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
import hashlib
from urllib.parse import urlencode

from odoo import fields
from odoo.addons.helpdesk_mgmt.controllers.main import HelpdeskTicketController
from odoo.addons.helpdesk_mgmt.controllers.myaccount import CustomerPortalHelpdesk
from odoo.exceptions import AccessError, MissingError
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

    @route()
    def portal_my_tickets(self, **kw):
        """What somebody typed in the address and the list does not know counts for
        nothing."""
        known = {
            "sortby": self._ticket_get_searchbar_sortings(),
            "groupby": self._ticket_get_searchbar_groupby(),
            "search_in": self._ticket_get_searchbar_inputs(),
            "filterby": self._get_searchbar_filters(),
        }
        for name, options in known.items():
            if kw.get(name) not in options:
                kw.pop(name, None)
        for name in ("date_begin", "date_end"):
            try:
                fields.Datetime.to_datetime(kw.get(name))
            except ValueError:
                del kw[name]
        if kw.get("search"):
            kw["search"] = kw["search"].replace("\0", "")
        return super().portal_my_tickets(**kw)

    @route()
    def portal_my_ticket(self, ticket_id, access_token=None, **kw):
        """A link in a mail about a merged ticket: what is written there, nobody reads.
        Whoever may open that one goes on to the ticket it became."""
        try:
            ticket = self._document_check_access(
                "helpdesk.ticket", ticket_id, access_token=access_token
            )
        except (AccessError, MissingError):
            return request.redirect("/my")
        target = ticket._pan_merged_target()
        if target == ticket or hidden(target.id):
            return super().portal_my_ticket(ticket_id, access_token=access_token, **kw)
        # Its followers are those of the other one: helpdesk_ticket_merge.py.
        token = {"access_token": target._portal_ensure_token()} if access_token else {}
        return request.redirect(f"/my/ticket/{target.id}?{urlencode(token)}")


class PanTicketController(HelpdeskTicketController):
    def _prepare_submit_ticket_vals(self, **kw):
        """Only spaces pass the form, and nobody can click on such a ticket."""
        kw["description"] = kw.get("description") or ""
        subject = " ".join((kw.get("subject") or "").split())
        kw["subject"] = subject or request.env._("No Subject")
        vals = super()._prepare_submit_ticket_vals(**kw)
        if request.env.user.partner_id.is_company:
            vals["partner_name"] = False  # a company is no contact person
        return vals

    @route()
    def submit_ticket(self, **kw):
        """A ticket can go to a team customers do not see: say that it arrived."""
        Ticket = request.env["helpdesk.ticket"]
        before = Ticket._pan_sent_before(self._prepare_submit_ticket_vals(**kw))
        if before:
            self._pan_add_files(before)
            response = request.redirect(f"/my/ticket/{before.id}")
        else:
            response = super().submit_ticket(**kw)
        ticket_id = before.id or int(response.location.rsplit("/", 1)[-1])
        if not hidden(ticket_id):
            return response
        request.session["pan_ticket_received"] = ticket_id
        return request.redirect("/my/tickets/received")

    def _pan_add_files(self, ticket):
        """Sent again with a file that was forgotten the first time."""
        there = set(ticket.attachment_ids.mapped("checksum"))
        for file in request.httprequest.files.getlist("attachment"):
            data = file.read()
            if file.filename and hashlib.sha1(data).hexdigest() not in there:
                request.env["ir.attachment"].sudo().create(
                    {
                        "name": file.filename,
                        "raw": data,
                        "res_model": ticket._name,
                        "res_id": ticket.id,
                    }
                )

    @route("/my/tickets/received", type="http", auth="user", website=True)
    def pan_ticket_received(self, **kw):
        ticket_id = request.session.get("pan_ticket_received") or 0
        ticket = request.env["helpdesk.ticket"].sudo().browse(ticket_id).exists()
        if not ticket or ticket.create_uid != request.env.user:
            return request.redirect("/my/tickets")
        values = {"page_name": "ticket", "number": ticket.number, "title": ticket.name}
        return request.render("pan_helpdesk.portal_ticket_received", values)

    @route(["/submitted/ticket"], type="http", auth="user", methods=["GET"])
    def pan_submit_after_login(self, **kw):
        """Signed out while writing, the login page comes back here: to the form."""
        return request.redirect("/new/ticket")

    # Public: who opened the ticket from a mail has a token and maybe no account.
    @route(auth="public")
    def support_ticket_close(self, **kw):
        if not all(str(kw.get(key)).isdecimal() for key in ("ticket_id", "stage_id")):
            return request.redirect("/my")
        if hidden(kw["ticket_id"]):
            return request.redirect("/my")
        return super().support_ticket_close(**kw)

    def _get_teams(self):
        return super()._get_teams().filtered("pan_portal_visible")
