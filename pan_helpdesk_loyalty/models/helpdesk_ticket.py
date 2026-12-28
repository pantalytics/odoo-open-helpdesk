# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import api, fields, models


class HelpdeskTicket(models.Model):
    _inherit = "helpdesk.ticket"

    pan_can_coupon = fields.Boolean(
        compute="_compute_pan_can_coupon", groups="base.group_user"
    )
    pan_coupon_count = fields.Integer(
        string="Coupons", compute="_compute_pan_coupon_count", groups="base.group_user"
    )

    @api.depends("team_id.pan_use_coupons", "partner_id")
    @api.depends_context("uid")
    def _compute_pan_can_coupon(self):
        allowed = self.env["loyalty.card"].has_access("create")
        for ticket in self:
            ticket.pan_can_coupon = (
                allowed and ticket.partner_id and ticket.team_id.pan_use_coupons
            )

    @api.depends_context("uid")
    def _compute_pan_coupon_count(self):
        self._pan_link_count("pan_coupon_count", "loyalty.card")

    @api.model
    def _pan_link_models(self):
        return {**super()._pan_link_models(), "loyalty.card": []}

    def action_pan_coupon(self):
        self._pan_check_service("pan_use_coupons")
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Generate a Coupon"),
            "res_model": "pan.helpdesk.coupon",
            "views": [(False, "form")],
            "target": "new",
            "context": {"default_ticket_id": self.id},
        }

    def action_pan_coupons(self):
        return self._pan_link_action("loyalty.card", self.env._("Coupons"))
