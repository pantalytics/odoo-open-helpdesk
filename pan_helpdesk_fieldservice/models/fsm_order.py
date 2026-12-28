# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import api, models


class FSMOrder(models.Model):
    _inherit = "fsm.order"

    @api.model_create_multi
    def create(self, vals_list):
        orders = super().create(vals_list)
        for order in orders.filtered("ticket_id"):
            order._pan_tell_ticket()
        return orders

    def write(self, vals):
        open_before = self.browse()
        if "stage_id" in vals:
            open_before = self.filtered(
                lambda o: o.ticket_id and not o.stage_id.is_closed
            )
        result = super().write(vals)
        for order in open_before.filtered("stage_id.is_closed"):
            order._pan_tell_ticket(done=True)
        return result

    def _pan_tell_ticket(self, done=False):
        """Who works on the ticket hears that the visit is over. The worker may well
        have no rights in the helpdesk."""
        ticket = self.sudo().ticket_id
        user = ticket._pan_who_acts() if done else self.env["res.users"]
        ticket = ticket.with_context(lang=user.lang or self.env.lang)
        link = self._get_html_link()
        if done:
            body = ticket.env._(
                "Service order %(order)s: %(stage)s",
                order=link,
                stage=self.sudo().with_env(ticket.env).stage_id.name,
            )
        else:
            body = ticket.env._("Service order %(order)s planned", order=link)
        ticket.message_post(
            body=body,
            subtype_xmlid="mail.mt_note",
            partner_ids=(user - self.env.user).partner_id.ids,
        )

    def action_complete(self):
        """A worker who does not see the ticket completes the visit all the same. OCA
        would then ask them to close the ticket."""
        self.check_access("write")
        if self.ticket_id and not self.ticket_id.has_access("write"):
            super(FSMOrder, self.sudo()).action_complete()
            return True
        return super().action_complete()
