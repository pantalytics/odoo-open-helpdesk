# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import api, fields, models
from odoo.fields import Domain


class AccountMove(models.Model):
    _inherit = "account.move"

    pan_ticket_id = fields.Many2one(
        "helpdesk.ticket",
        string="Ticket",
        copy=False,
        readonly=True,
        prefetch=False,
        index="btree_not_null",
        groups="base.group_user",
    )

    @api.depends_context("pan_show_origin")
    def _compute_display_name(self):
        """To choose an invoice by its sales order."""
        super()._compute_display_name()
        if self.env.context.get("pan_show_origin"):
            for move in self.filtered("invoice_origin"):
                if move.invoice_origin not in move.display_name:
                    move.display_name = f"{move.display_name} ({move.invoice_origin})"

    @api.model
    def _search_display_name(self, operator, value):
        domain = super()._search_display_name(operator, value)
        if self.env.context.get("pan_show_origin") and operator == "ilike":
            domain = Domain(domain) | Domain("invoice_origin", operator, value)
        return domain

    def _pan_credited(self):
        """Those with credit notes for all of it, posted or not posted yet."""
        credited = dict(
            self.env["account.move"]._read_group(
                [
                    ("reversed_entry_id", "in", self.ids),
                    ("move_type", "=", "out_refund"),
                    ("state", "!=", "cancel"),
                ],
                ["reversed_entry_id"],
                ["amount_total:sum"],
            )
        )
        return self.filtered(
            lambda move: (
                move in credited
                and move.currency_id.compare_amounts(credited[move], move.amount_total)
                >= 0
            )
        )
