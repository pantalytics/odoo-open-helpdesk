# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import api, fields, models
from odoo.exceptions import UserError


class StockReturnPicking(models.TransientModel):
    """Odoo's own window to return a delivery, opened from a ticket: there the
    delivery is still to be chosen."""

    _inherit = "stock.return.picking"

    # Not named as on the return: a default for that one would reach all it makes.
    pan_for_ticket_id = fields.Many2one(
        "helpdesk.ticket", string="Ticket", readonly=True
    )
    pan_product_id = fields.Many2one("product.product", string="Product")
    pan_delivery_domain = fields.Binary(compute="_compute_pan_delivery_domain")

    @api.model
    def default_get(self, fields):
        defaults = super().default_get(fields)
        ticket = self.env["helpdesk.ticket"].browse(
            self.env.context.get("pan_return_ticket_id")
        )
        if not ticket:
            return defaults
        ticket._pan_check_service("pan_use_returns")
        Picking = self.env["stock.picking"]
        product = ticket.product_id
        found = Picking.search(ticket._pan_delivery_domain_narrowed(product), limit=2)
        if product and not found:
            product = product.browse()
            found = Picking.search(
                ticket._pan_delivery_domain_narrowed(product), limit=2
            )
        defaults.update(
            pan_for_ticket_id=ticket.id,
            pan_product_id=product.id,
            picking_id=found.id if len(found) == 1 else False,
        )
        return {name: value for name, value in defaults.items() if name in fields}

    @api.depends("pan_for_ticket_id", "pan_product_id")
    def _compute_pan_delivery_domain(self):
        for wizard in self:
            ticket = wizard.pan_for_ticket_id
            wizard.pan_delivery_domain = ticket and list(
                ticket._pan_delivery_domain_narrowed(wizard.pan_product_id)
            )

    @api.depends("pan_product_id")
    def _compute_moves_locations(self):
        return super()._compute_moves_locations()

    def _prepare_stock_return_picking_line_vals_from_move(self, stock_move):
        """All that can still come back, or of the product the ticket is about."""
        values = super()._prepare_stock_return_picking_line_vals_from_move(stock_move)
        product = self.pan_product_id._origin
        if self.pan_for_ticket_id and product in (
            product.browse(),
            stock_move.product_id._origin,
        ):
            values["quantity"] = stock_move._pan_returnable()
        return values

    def _create_return(self):
        ticket = self.pan_for_ticket_id
        if not ticket:
            return super()._create_return()
        ticket._pan_check_service("pan_use_returns")
        ticket._pan_one_at_a_time()
        delivery = self.picking_id
        if not delivery or not delivery.filtered_domain(ticket._pan_delivery_domain()):
            raise UserError(
                self.env._("Choose a delivery to the customer of this ticket.")
            )
        for line in self.product_return_moves:
            if line.move_id and line.move_id not in delivery.move_ids:
                raise UserError(
                    self.env._("Choose a delivery to the customer of this ticket.")
                )
            left = line.move_id._pan_returnable() if line.move_id else line.quantity
            if line.uom_id.compare(line.quantity, left) > 0:
                raise UserError(
                    self.env._(
                        "%(product)s: %(quantity)s can still be returned.",
                        product=line.product_id.display_name,
                        quantity=f"{left:g}",
                    )
                )
        picking = super()._create_return()
        picking.pan_ticket_id = ticket
        picking.message_post_with_source(
            "mail.message_origin_link",
            render_values={"self": picking, "origin": ticket},
            subtype_xmlid="mail.mt_note",
        )
        ticket.message_post(
            body=self.env._(
                "Return of %(delivery)s: %(picking)s",
                delivery=delivery._get_html_link(),
                picking=picking._get_html_link(),
            ),
            subtype_xmlid="mail.mt_note",
        )
        return picking
