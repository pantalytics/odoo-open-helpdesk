# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from markupsafe import Markup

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
        tickets.sudo().lock_for_update()
        if gone := tickets.sudo().filtered(
            lambda t: t.pan_merged_into_id and not t.active
        ):
            raise UserError(
                self.env._(
                    "Already merged: %(tickets)s.",
                    tickets=", ".join(
                        f"{t.number} ({t.pan_merged_into_id.number})" for t in gone
                    ),
                )
            )
        if self._pan_customers(tickets) > 1:
            raise UserError(
                self.env._(
                    "These tickets are not from one customer: %(tickets)s. Merged, each "
                    "would see the other's messages.\n\nAre they from one customer after "
                    "all? Open the second ticket, choose that Customer on it, and merge "
                    "again.",
                    tickets=", ".join(
                        f"{t.number} ({self._pan_who(t)})" for t in tickets.sudo()
                    ),
                )
            )
        merge = self.sudo().with_context(pan_merging=True)
        action = super(HelpdeskTicketMerge, merge).merge_tickets()
        merged = (tickets.sudo() - merge.dst_ticket_id).filtered(lambda t: not t.closed)
        merge.dst_ticket_id.ticket_sla_ids._pan_take_over(merged.ticket_sla_ids)
        return action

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
            if not self.dst_ticket_id.priority:
                # OCA leaves it out when they differ, and then no SLA fits.
                self.dst_ticket_id.priority = max(
                    filter(None, merged_tickets.mapped("priority")), default=False
                )
        merged_tickets.sudo().pan_merged_into_id = self.dst_ticket_id
        merged_tickets._pan_move_links(self.dst_ticket_id)
        self._pan_take_over_links(merged_tickets)
        return super()._merge_followers(merged_tickets)

    def _pan_take_over_links(self, merged_tickets):
        """What a ticket is about, of modules that may not be there: every order, and
        the product and the task when the ticket that stays has none."""
        kept, merged = self.dst_ticket_id.sudo(), merged_tickets.sudo().sorted("id")
        if "sale_order_ids" in kept._fields:
            kept.sale_order_ids |= merged.sale_order_ids
        if "product_id" in kept._fields and not kept.product_id:
            kept.product_id = merged.product_id[:1]
        if "task_id" in kept._fields and not kept.task_id:
            fits = merged.task_id.project_id.filtered_domain(
                (kept | merged)._pan_project_domain()
            )
            tasks = merged.task_id.filtered(
                lambda t: t.project_id in (kept.project_id or fits)
            )
            if task := tasks[:1]:
                kept.write({"project_id": task.project_id.id, "task_id": task.id})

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

    def _merge_description(self, tickets):
        """The customer reads it too. A ticket nobody described adds nothing but its
        number and its subject."""
        env = self.env(
            context={
                **self.env.context,
                "lang": (self.dst_ticket_id or tickets)._pan_reader_lang(True),
            }
        )
        return Markup("").join(
            Markup("<p><strong>%s</strong></p>%s")
            % (
                env._("From ticket %s", f"{ticket.number}: {ticket.name}"),
                ticket.description or "",
            )
            for ticket in tickets
        )

    def _add_message(self, way, ticket_numbers, ticket):
        """The customer hears it once, on the ticket that goes on. OCA's own words are
        in English only."""
        goes_on = ticket == self.dst_ticket_id
        ticket = ticket.with_context(
            lang=ticket._pan_reader_lang(customer=goes_on), pan_as_note=not goes_on
        )
        numbers = Markup(ticket_numbers)
        if goes_on:
            body = ticket.env._("Merged with %s. We go on here.", numbers)
        else:
            body = ticket.env._("Merged into %s.", numbers)
        ticket.message_post(
            body=body,
            subject=ticket.env._("Tickets merged"),
            message_type="comment",
            subtype_id=self.env.ref("mail.mt_comment").id,
        )
