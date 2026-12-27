# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import api, fields, models
from odoo.exceptions import UserError


class RepairOrder(models.Model):
    _inherit = "repair.order"

    pan_ticket_id = fields.Many2one(
        "helpdesk.ticket",
        string="Ticket",
        copy=False,
        readonly=True,
        prefetch=False,
        index="btree_not_null",
        groups="base.group_user",
    )

    @api.model
    def default_get(self, fields):
        """Not with default_ values in the context: these stay there, and reach the
        quotation and the transfers made from the repair."""
        defaults = super().default_get(fields)
        ticket = self.env["helpdesk.ticket"].browse(
            self.env.context.get("pan_repair_ticket_id")
        )
        if ticket:
            ticket._pan_check_service("pan_use_repairs")
            for name, value in ticket._pan_repair_values().items():
                if name in fields:
                    defaults[name] = value
        return defaults

    def copy(self, default=None):
        """A copy made in the window of the ticket's repair is not for the ticket."""
        repairs = self.with_context(pan_repair_ticket_id=False)
        return super(RepairOrder, repairs).copy(default)

    @api.model_create_multi
    def create(self, vals_list):
        repairs = super().create(vals_list)
        for repair in repairs.filtered("pan_ticket_id"):
            ticket = repair.pan_ticket_id
            ticket._pan_check_service("pan_use_repairs")
            if ticket.company_id != repair.company_id:
                raise UserError(self.env._("The ticket is of another company."))
            repair.message_post_with_source(
                "mail.message_origin_link",
                render_values={"self": repair, "origin": ticket},
                subtype_xmlid="mail.mt_note",
            )
            ticket.message_post(
                body=self.env._("Repair: %s", repair._get_html_link()),
                subtype_xmlid="mail.mt_note",
            )
        return repairs
