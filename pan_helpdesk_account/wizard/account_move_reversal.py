# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import Command, api, fields, models
from odoo.exceptions import UserError


class AccountMoveReversal(models.TransientModel):
    """Odoo's own window to reverse an invoice, opened from a ticket: there the
    invoice is still to be chosen."""

    _inherit = "account.move.reversal"

    # Not named as on the credit note: a default for that one would reach all it makes.
    pan_for_ticket_id = fields.Many2one(
        "helpdesk.ticket", string="Ticket", readonly=True
    )
    pan_product_id = fields.Many2one("product.product", string="Product")
    pan_invoice_domain = fields.Binary(compute="_compute_pan_invoice_domain")

    @api.model
    def default_get(self, fields):
        defaults = super().default_get(fields)
        ticket = self.env["helpdesk.ticket"].browse(
            self.env.context.get("pan_refund_ticket_id")
        )
        if not ticket:
            return defaults
        ticket._pan_check_service("pan_use_refunds")
        Move = self.env["account.move"]
        product = ticket.product_id
        invoices = Move.search(ticket._pan_refund_domain_narrowed(product), limit=2)
        if product and not invoices:
            product = product.browse()
            invoices = Move.search(ticket._pan_refund_domain_narrowed(product), limit=2)
        reader = ticket.with_context(lang=ticket.partner_id.lang or self.env.lang)
        chosen = invoices if len(invoices) == 1 else Move
        defaults.update(
            pan_for_ticket_id=ticket.id,
            pan_product_id=product.id,
            company_id=ticket.company_id.id,
            reason=reader.env._("Ticket %s", ticket.number),
            move_ids=[Command.set(chosen.ids)],
            journal_id=chosen.journal_id.filtered("active").id,
        )
        return {name: value for name, value in defaults.items() if name in fields}

    @api.depends("pan_for_ticket_id", "pan_product_id")
    def _compute_pan_invoice_domain(self):
        for wizard in self:
            ticket = wizard.pan_for_ticket_id
            if ticket:  # the domain says whose ticket it is
                ticket.check_access("write")
            wizard.pan_invoice_domain = (
                list(ticket._pan_refund_domain_narrowed(wizard.pan_product_id))
                if ticket
                else False
            )

    @api.onchange("move_ids")
    def _onchange_pan_move_ids(self):
        """Another invoice, another journal: Odoo keeps the first one."""
        journals = self.move_ids._origin.journal_id.filtered("active")
        if self.pan_for_ticket_id and journals and self.journal_id not in journals:
            self.journal_id = journals[0]

    def _prepare_default_reversal(self, move):
        values = super()._prepare_default_reversal(move)
        if self.pan_for_ticket_id:
            values["pan_ticket_id"] = self.pan_for_ticket_id.id
        return values

    def reverse_moves(self, is_modify=False):
        self.ensure_one()
        ticket = self.pan_for_ticket_id
        if not ticket:
            return super().reverse_moves(is_modify=is_modify)
        ticket._pan_check_service("pan_use_refunds")
        ticket._pan_one_at_a_time()
        invoices = self.move_ids
        credited = invoices.sudo()._pan_credited().sudo(False)
        rest = invoices - credited
        if not invoices or rest != rest.filtered_domain(ticket._pan_refund_domain()):
            raise UserError(
                self.env._("Choose posted invoices of the customer of this ticket.")
            )
        CreditNote = self.env["account.move"]
        made_here = [
            ("pan_ticket_id", "=", ticket.id),
            ("reversed_entry_id", "in", invoices.ids),
        ]
        before = CreditNote.search(made_here)
        if draft := before.filtered(lambda m: m.state == "draft")[:1]:
            raise UserError(
                self.env._(
                    "%(invoice)s already has a draft credit note from this ticket. "
                    "Change that one, or delete it first.",
                    invoice=draft.reversed_entry_id.name,
                )
            )
        if credited:
            raise UserError(
                self.env._(
                    "Already credited in full: %s.", ", ".join(credited.mapped("name"))
                )
            )
        action = super().reverse_moves(is_modify=is_modify)
        for credit_note in CreditNote.search(made_here) - before:
            ticket._pan_note_origin(credit_note)
            number = credit_note.name if credit_note.state == "posted" else False
            title = number or self.env._("Draft credit note")
            ticket.message_post(
                body=self.env._(
                    "Refund of %(invoice)s: %(credit_note)s",
                    invoice=credit_note.reversed_entry_id._get_html_link(),
                    credit_note=credit_note._get_html_link(title=title),
                ),
                subtype_xmlid="mail.mt_note",
            )
        return action
