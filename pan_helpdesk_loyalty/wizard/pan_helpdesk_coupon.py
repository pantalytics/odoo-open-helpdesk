# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import Command, api, fields, models
from odoo.exceptions import UserError
from odoo.fields import Domain


class PanHelpdeskCoupon(models.TransientModel):
    _name = "pan.helpdesk.coupon"
    _description = "Generate a Coupon"

    ticket_id = fields.Many2one("helpdesk.ticket", required=True, ondelete="cascade")
    program_domain = fields.Binary(compute="_compute_program_domain")
    program_id = fields.Many2one(
        "loyalty.program",
        string="Coupon Program",
        required=True,
        ondelete="cascade",
        compute="_compute_program_id",
        store=True,
        readonly=False,
    )
    valid_until = fields.Date()
    # The newest coupon when the window opened: one made since is a colleague's.
    last_card_id = fields.Integer(
        compute="_compute_last_card_id", store=True, readonly=False
    )
    card_id = fields.Many2one("loyalty.card", readonly=True, ondelete="cascade")
    code = fields.Char(
        string="Coupon Code", compute="_compute_code", compute_sudo=False
    )
    can_share = fields.Boolean(compute="_compute_can_share")

    def _has_field_access(self, field, operation):
        """The code of a coupon is money: nobody names the coupon to read it from."""
        if operation == "write" and field.name == "card_id" and not self.env.su:
            return False
        return super()._has_field_access(field, operation)

    @api.depends("card_id")
    def _compute_code(self):
        """Of the coupon this window made. An onchange can name any other one."""
        for wizard in self:
            card = wizard._origin.card_id
            made_here = card and card.sudo().pan_ticket_id == wizard.ticket_id._origin
            wizard.code = card.code if made_here else False

    @api.depends("ticket_id")
    def _compute_program_domain(self):
        for wizard in self:
            wizard.program_domain = list(wizard._get_program_domain())

    @api.depends("ticket_id")
    def _compute_program_id(self):
        """With one program there is nothing to choose."""
        for wizard in self:
            programs = wizard.program_id.search(wizard._get_program_domain(), limit=2)
            wizard.program_id = programs if len(programs) == 1 else False

    @api.depends("ticket_id")
    def _compute_last_card_id(self):
        for wizard in self:
            wizard.last_card_id = wizard._get_last_card().id

    def _compute_can_share(self):
        """The link needs the web shop."""
        self.can_share = "coupon.share" in self.env and self.env[
            "coupon.share"
        ].has_access("create")

    def _get_program_domain(self):
        company = self.ticket_id.sudo().company_id
        today = fields.Date.context_today(self)
        return (
            Domain("program_type", "=", "coupons")
            & Domain("active", "=", True)
            & (
                Domain("company_id", "=", False)
                | Domain("company_id", "parent_of", company.id)
            )
            & (Domain("date_to", "=", False) | Domain("date_to", ">=", today))
        )

    def _get_last_card(self):
        return self.env["loyalty.card"].search(
            [("pan_ticket_id", "=", self.ticket_id.id)], order="id desc", limit=1
        )

    def _make_card(self):
        """One coupon per window, also when a second button is pressed."""
        self.ensure_one()
        ticket = self.ticket_id
        ticket._pan_check_service("pan_use_coupons")
        self.env["loyalty.card"].check_access("create")
        ticket._pan_one_at_a_time()
        if self.card_id:
            return self.card_id
        if not ticket.partner_id:
            raise UserError(self.env._("Choose the customer on the ticket first."))
        if not self.program_id.filtered_domain(self._get_program_domain()):
            raise UserError(self.env._("Choose a coupon program that still runs."))
        if self.valid_until and self.valid_until < fields.Date.context_today(self):
            raise UserError(self.env._("Valid Until is in the past."))
        last = self._get_last_card()
        if self._pan_never_sent(last):
            self.sudo().card_id = last
            return last
        if last.id > self.last_card_id:
            raise UserError(
                self.env._(
                    "%(user)s just made the coupon %(code)s for this ticket.",
                    user=last.create_uid.name,
                    code=last.code,
                )
            )
        # Its mail goes out with the button for that, not by itself.
        generate = self.env["loyalty.generate.wizard"].with_context(
            loyalty_no_mail=True
        )
        points = self.program_id.reward_ids.mapped("required_points")
        card = generate.create(
            {
                "program_id": self.program_id.id,
                "mode": "selected",
                "customer_ids": [Command.set(ticket.partner_id.ids)],
                "points_granted": min(points, default=1),
                "valid_until": self.valid_until,
                "description": self.env._("Ticket %s", ticket.number),
            }
        ).generate_coupons()
        card = card.with_env(self.env)
        card.pan_ticket_id = ticket
        self.sudo().card_id = card
        ticket._pan_note_origin(card)
        ticket.message_post(
            body=self.env._("Coupon: %s", card._get_html_link()),
            subtype_xmlid="mail.mt_note",
        )
        return card

    def _pan_never_sent(self, card):
        """Made to mail it, and then the mail was thrown away: nobody has it yet."""
        return (
            card.pan_to_send
            and card.create_uid == self.env.user
            and card.program_id == self.program_id
            and card.expiration_date == self.valid_until
            and card.partner_id == self.ticket_id.partner_id
            and not card.sudo().use_count
            and not card.message_ids.filtered(
                lambda m: m.message_type != "notification"
            )
        )

    def action_create(self):
        self._make_card().sudo().pan_to_send = False
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Coupon"),
            "res_model": self._name,
            "res_id": self.id,
            "views": [(False, "form")],
            "target": "new",
        }

    def action_send(self):
        new = not self.card_id
        card = self._make_card()
        if new:
            card.sudo().pan_to_send = True
        action = card.action_coupon_send()
        if not action["context"].get("default_template_id"):
            # Without Sales, Odoo opens an empty mail: no code in it.
            template = self.env.ref(
                "loyalty.mail_template_loyalty_card", raise_if_not_found=False
            )
            action["context"]["default_template_id"] = template and template.id
        return action

    def action_share(self):
        card = self._make_card()
        card.sudo().pan_to_send = False
        if not self.can_share:
            raise UserError(self.env._("The link needs the web shop."))
        return card.action_coupon_share()
