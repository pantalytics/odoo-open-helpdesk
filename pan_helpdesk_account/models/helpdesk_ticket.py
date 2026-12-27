# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import api, fields, models
from odoo.fields import Domain


class HelpdeskTicket(models.Model):
    _inherit = "helpdesk.ticket"

    pan_can_refund = fields.Boolean(
        compute="_compute_pan_can_refund", groups="base.group_user"
    )
    pan_credit_note_count = fields.Integer(
        string="Credit Notes",
        compute="_compute_pan_credit_note_count",
        groups="base.group_user",
    )

    @api.depends("team_id.pan_use_refunds", "partner_id")
    @api.depends_context("uid")
    def _compute_pan_can_refund(self):
        allowed = self.env["account.move.reversal"].has_access("create")
        for ticket in self:
            ticket.pan_can_refund = (
                allowed and ticket.partner_id and ticket.team_id.pan_use_refunds
            )

    @api.depends_context("uid")
    def _compute_pan_credit_note_count(self):
        self._pan_link_count("pan_credit_note_count", "account.move")

    @api.model
    def _pan_link_models(self):
        credit_notes = [("move_type", "=", "out_refund"), ("state", "!=", "cancel")]
        return {**super()._pan_link_models(), "account.move": credit_notes}

    def _pan_refund_domain(self):
        """The invoices that can be refunded: of this customer and this company, and
        not already credited in full."""
        ticket = self.sudo()
        domain = Domain(
            [
                ("move_type", "=", "out_invoice"),
                ("state", "=", "posted"),
                ("payment_state", "!=", "reversed"),
                ("company_id", "=", ticket.company_id._origin.id),
                (
                    "commercial_partner_id",
                    "=",
                    ticket.partner_id._origin.commercial_partner_id.id,
                ),
            ]
        )
        invoices = self.env["account.move"].sudo().search(domain)
        return domain & Domain("id", "not in", invoices._pan_credited().ids)

    def _pan_refund_domain_narrowed(self, product):
        """Those of the sales orders on the ticket when these have any. The field
        for them comes with OCA's module for Sales."""
        Move = self.env["account.move"]
        domain = self._pan_refund_domain()
        if "sale_order_ids" in self._fields:
            invoices = self.sudo().sale_order_ids.invoice_ids
            ordered = domain & Domain("id", "in", invoices.ids)
            if Move.search_count(ordered, limit=1):
                domain = ordered
        if product:
            domain &= Domain("invoice_line_ids.product_id", "=", product._origin.id)
        return domain

    def action_pan_refund(self):
        self._pan_check_service("pan_use_refunds")
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Refund"),
            "res_model": "account.move.reversal",
            "views": [(False, "form")],
            "target": "new",
            "context": {"pan_refund_ticket_id": self.id},
        }

    def action_pan_credit_notes(self):
        view = self.env.ref("account.view_out_credit_note_tree")
        return self._pan_link_action(
            "account.move", self.env._("Credit Notes"), view.id
        )
