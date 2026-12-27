# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""What the bridges to other apps share: documents made from a ticket, each with the
ticket in its field pan_ticket_id."""

from odoo import SUPERUSER_ID, api, models
from odoo.exceptions import UserError
from odoo.fields import Domain
from odoo.tools import SQL


class HelpdeskTicket(models.Model):
    _inherit = "helpdesk.ticket"

    @api.depends("team_id.pan_private")
    @api.depends_context("uid", "pan_private_as_number")
    def _compute_display_name(self):
        """Odoo shows the name of a linked record to whoever reads the link. Of a
        private ticket that is its number, for a colleague who may not open it."""
        result = super()._compute_display_name()
        user = self.env.user
        private = self.filtered(lambda t: t._origin and t.sudo().team_id.pan_private)
        if not self.env.context.get("pan_private_as_number"):
            if user.share or user.id == SUPERUSER_ID:
                return result
            readable = private._origin.sudo(False)._filtered_access("read")
            private = private.filtered(lambda t: t._origin.id not in readable._ids)
        for ticket in private:
            ticket.display_name = ticket.sudo().number
        return result

    def _pan_number_link(self):
        """A link for the chatter of another document: its readers are others."""
        return self.with_context(pan_private_as_number=True)._get_html_link()

    def _pan_note_origin(self, document):
        """On the document: made from this ticket. Its readers are others."""
        document.message_post_with_source(
            "mail.message_origin_link",
            render_values={
                "self": document,
                "origin": self.with_context(pan_private_as_number=True),
            },
            subtype_xmlid="mail.mt_note",
        )

    @api.model
    def _pan_link_models(self):
        """The models that carry pan_ticket_id, with the domain of the records that
        count: {"account.move": [("state", "!=", "cancel")]}."""
        return {}

    def _pan_link_domain(self, model):
        return Domain("pan_ticket_id", "in", self._origin.ids) & Domain(
            self._pan_link_models()[model]
        )

    def _pan_link_count(self, name, model):
        """Fill the counter ``name``: what the user may see, for others nothing."""
        counts = {}
        if self.env[model].has_access("read"):
            groups = self.env[model]._read_group(
                self._pan_link_domain(model), ["pan_ticket_id"], ["__count"]
            )
            counts = {ticket.id: count for ticket, count in groups}
        for ticket in self:
            ticket[name] = counts.get(ticket._origin.id, 0)

    def _pan_link_action(self, model, title, list_view=False):
        self.ensure_one()
        records = self.env[model].search(self._pan_link_domain(model))
        action = {
            "type": "ir.actions.act_window",
            "name": title,
            "res_model": model,
            "context": {"create": False},
        }
        if len(records) == 1:
            return {**action, "views": [(False, "form")], "res_id": records.id}
        return {
            **action,
            "views": [(list_view, "list"), (False, "form")],
            "domain": [("id", "in", records.ids)],
        }

    def _pan_check_service(self, switch):
        """The screen hides the button, this holds for who calls it without one."""
        self.ensure_one()
        self.check_access("write")
        team = self.sudo().team_id
        if not team[switch]:
            raise UserError(
                self.env._("Switched off for the team %s.", team.display_name or "-")
            )

    def _pan_one_at_a_time(self):
        """Two agents who press at once: the second waits, and then starts over with
        what the first one made. A lock alone would not show that."""
        self.env.cr.execute(
            SQL(
                "UPDATE helpdesk_ticket SET write_date = write_date WHERE id IN %s",
                tuple(self.ids),
            )
        )

    def _pan_move_links(self, ticket):
        """To the ticket they are merged into. Not with write(): these documents can
        be posted, locked or of a colleague, and nothing else on them changes."""
        for model in self._pan_link_models():
            Model = self.env[model]
            Model.flush_model(["pan_ticket_id"])
            self.env.cr.execute(
                SQL(
                    "UPDATE %s SET pan_ticket_id = %s WHERE pan_ticket_id IN %s",
                    SQL.identifier(Model._table),
                    ticket.id,
                    tuple(self.ids),
                )
            )
            Model.invalidate_model(["pan_ticket_id"])
