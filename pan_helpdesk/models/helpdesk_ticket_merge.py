# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import models
from odoo.exceptions import UserError
from odoo.tools import email_normalize


class HelpdeskTicketMerge(models.TransientModel):
    _inherit = "helpdesk.ticket.merge"

    def merge_tickets(self):
        """For every agent who may edit the tickets, and for one customer at a time.

        The line about the merge is no answer to the customer, so it is not the
        first response either.
        """
        tickets = self.ticket_ids
        if not self.create_new_ticket:
            tickets |= self.dst_ticket_id
        if len(tickets) < 2:
            raise UserError(self.env._("Choose at least two tickets to merge."))
        tickets.check_access("write")
        self.dst_helpdesk_team_id.check_access("read")
        if self._pan_customers(tickets) > 1:
            raise UserError(
                self.env._(
                    "These tickets are not from one customer: %(tickets)s. Merged, each "
                    "would see the other's messages.\n\nAre they from one customer after "
                    "all? Open the second ticket, set its Contact to that customer, and "
                    "merge again.",
                    tickets=", ".join(
                        f"{t.number} ({self._pan_who(t)})" for t in tickets.sudo()
                    ),
                )
            )
        merge = self.sudo().with_context(pan_merging=True)
        return super(HelpdeskTicketMerge, merge).merge_tickets()

    def _pan_who(self, ticket):
        return (
            ticket.partner_id.display_name
            or ticket.partner_name
            or ticket.partner_email
            or self.env._("no customer")
        )

    def _pan_customers(self, tickets):
        """How many customers these tickets have. One without a contact is known by
        its address, or by its name when it has no address either. It is the contact's
        when that has the same."""

        def norm(name):
            return " ".join((name or "").split()).casefold()

        tickets = tickets.sudo()
        known = tickets.filtered("partner_id")
        by_mail = (tickets - known).filtered(lambda t: email_normalize(t.partner_email))
        by_name = tickets - known - by_mail
        emails = {
            email_normalize(address)
            for ticket in known
            for address in (ticket.partner_email, ticket.partner_id.email)
        }
        names = {
            norm(name)
            for ticket in known | by_mail
            for name in (ticket.partner_name, ticket.partner_id.name)
        }
        return (
            len(known.partner_id.commercial_partner_id)
            + len({email_normalize(t.partner_email) for t in by_mail} - emails)
            + len({norm(t.partner_name) for t in by_name} - names - {""})
        )

    def _merge_followers(self, merged_tickets):
        """The new ticket is there and nobody heard of it yet: give it its customer."""
        if self.create_new_ticket:
            self._pan_set_customer(merged_tickets)
        merged_tickets.pan_merged_into_id = self.dst_ticket_id
        return super()._merge_followers(merged_tickets)

    def _pan_set_customer(self, merged_tickets):
        """That of the first ticket, which is the oldest one with a contact, or else
        with an address, or else with a name."""
        oldest = merged_tickets.sorted("id")
        for known in ("partner_id", "partner_email", "partner_name"):
            if first := oldest.filtered(known)[:1]:
                break
        else:
            return
        values = {
            "partner_id": first.partner_id.id,
            "partner_name": first.partner_name,
            "partner_email": first.partner_email,
            "pan_partner_phone": first.pan_partner_phone,
        }
        if not self.dst_ticket_id.team_id.company_id:
            values["company_id"] = first.company_id.id
        self.dst_ticket_id.write(values)

    def _add_message(self, way, ticket_numbers, ticket):
        """The customer hears it once, on the ticket that goes on."""
        if ticket != self.dst_ticket_id:
            ticket = ticket.with_context(pan_as_note=True)
        return super()._add_message(way, ticket_numbers, ticket)
