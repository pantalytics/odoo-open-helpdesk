# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import api, fields, models


class HelpdeskTicket(models.Model):
    _inherit = "helpdesk.ticket"

    # Without the right to read orders no agent could open a ticket at all, and what
    # we wrote down about the visit is not for the customer.
    fsm_order_ids = fields.One2many(groups="fieldservice.group_fsm_user_own")
    fsm_location_id = fields.Many2one(groups="base.group_user")
    resolution = fields.Html(groups="base.group_user")

    pan_fsm_order_count = fields.Integer(
        string="Service Order Count",
        compute="_compute_pan_fsm_order_count",
        groups="fieldservice.group_fsm_user_own",
    )
    pan_fieldservice = fields.Boolean(
        related="team_id.pan_fieldservice", groups="base.group_user"
    )

    @api.depends("fsm_order_ids")
    def _compute_pan_fsm_order_count(self):
        for ticket in self:
            ticket.pan_fsm_order_count = len(ticket.fsm_order_ids)

    def _pan_open_orders(self):
        return self.fsm_order_ids.filtered(lambda o: not o.stage_id.is_closed)

    @api.constrains("stage_id")
    def _validate_stage_fields(self):
        """Not every agent may read the orders. And a customer who closes their
        ticket cannot do anything about an open one: see write."""
        if self.env.user.share:
            return None
        return super(HelpdeskTicket, self.sudo())._validate_stage_fields()

    def write(self, vals):
        result = super().write(vals)
        if "stage_id" in vals and self.env.user.share:
            for ticket in self.sudo().filtered("closed"):
                if ticket._pan_open_orders():
                    ticket._pan_ask_about_orders()
        return result

    def _pan_ask_about_orders(self):
        user = self._pan_who_acts()
        if not user:
            return
        ticket = self.with_context(lang=user.lang)
        ticket.activity_schedule(
            "mail.mail_activity_data_todo",
            summary=ticket.env._("Closed by the customer with an open service order"),
            note=", ".join(ticket._pan_open_orders().mapped("name")),
            user_id=user.id,
        )

    def pan_action_plan_intervention(self):
        """A new order for this ticket, at the customer's."""
        self.ensure_one()
        self.check_access("write")
        self.env["fsm.order"].check_access("create")
        if self.partner_id and not self.fsm_location_id:
            self.fsm_location_id = self._pan_location()
        action = self.action_create_order()
        action["name"] = self.env._("Plan Intervention")
        return action

    def _pan_location(self):
        """OCA only knows the location somebody put on the contact. Who has none is
        visited at their own address."""
        Location = self.env["fsm.location"]
        partner = self.partner_id
        found = Location.search([("partner_id", "=", partner.id)], limit=1)
        if found:
            return found
        Location.check_access("create")
        # In sudo, since it also marks the contact as a location.
        return Location.sudo().create(
            {"partner_id": partner.id, "owner_id": partner.commercial_partner_id.id}
        )

    def pan_action_open_orders(self):
        self.ensure_one()
        return self.fsm_order_ids._get_records_action(
            name=self.env._("Service Orders"), context={"default_ticket_id": self.id}
        )
