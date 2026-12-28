# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import api, fields, models
from odoo.fields import Domain


class HelpdeskTicket(models.Model):
    _inherit = "helpdesk.ticket"

    pan_can_return = fields.Boolean(
        compute="_compute_pan_can_return", groups="base.group_user"
    )
    pan_return_count = fields.Integer(
        string="Returns", compute="_compute_pan_return_count", groups="base.group_user"
    )

    @api.depends("team_id.pan_use_returns", "partner_id")
    @api.depends_context("uid")
    def _compute_pan_can_return(self):
        allowed = self.env["stock.return.picking"].has_access("create")
        for ticket in self:
            ticket.pan_can_return = (
                allowed
                and ticket.partner_id
                and ticket.team_id.pan_use_returns
                and self.env["stock.picking"].search_count(
                    ticket._pan_delivery_domain(), limit=1
                )
            )

    @api.depends_context("uid")
    def _compute_pan_return_count(self):
        self._pan_link_count("pan_return_count", "stock.picking")

    @api.model
    def _pan_link_models(self):
        returns = [("state", "!=", "cancel")]
        return {**super()._pan_link_models(), "stock.picking": returns}

    def _pan_delivery_domain(self):
        """What this company delivered to this customer, at any of its addresses."""
        ticket = self.sudo()
        customer = ticket.partner_id._origin.commercial_partner_id
        return Domain(
            [
                ("state", "=", "done"),
                ("location_dest_id.usage", "=", "customer"),
                ("company_id", "=", ticket.company_id._origin.id),
                ("partner_id.commercial_partner_id", "=", customer.id),
            ]
        )

    def _pan_delivery_domain_narrowed(self, product):
        """Those of the sales orders on the ticket when these have any. The fields
        for them come with Odoo's and OCA's modules for Sales."""
        Picking = self.env["stock.picking"]
        domain = self._pan_delivery_domain()
        if "sale_order_ids" in self._fields and "sale_id" in Picking._fields:
            ordered = domain & Domain("sale_id", "in", self.sudo().sale_order_ids.ids)
            if Picking.search_count(ordered, limit=1):
                domain = ordered
        if product:
            domain &= Domain("move_ids.product_id", "=", product._origin.id)
        return domain

    def action_pan_return(self):
        self._pan_check_service("pan_use_returns")
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Return"),
            "res_model": "stock.return.picking",
            "views": [(False, "form")],
            "target": "new",
            "context": {"pan_return_ticket_id": self.id},
        }

    def action_pan_returns(self):
        return self._pan_link_action("stock.picking", self.env._("Returns"))
