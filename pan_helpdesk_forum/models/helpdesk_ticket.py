# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from markupsafe import Markup

from odoo import api, fields, models


class HelpdeskTicket(models.Model):
    _inherit = "helpdesk.ticket"

    pan_forum_post_id = fields.Many2one(
        "forum.post",
        string="Forum Post",
        copy=False,
        prefetch=False,
        index="btree_not_null",
        ondelete="set null",
        groups="base.group_user",
    )
    pan_has_forum = fields.Boolean("Has Forum", compute="_compute_pan_has_forum")

    @api.depends("team_id")
    def _compute_pan_has_forum(self):
        for ticket in self:
            ticket.pan_has_forum = bool(ticket.sudo().team_id.pan_forum_ids)

    @api.model
    def default_get(self, fields_list):
        """A new ticket from a question on the forum starts with that question."""
        values = super().default_get(fields_list)
        post = self.env["forum.post"].browse(values.get("pan_forum_post_id")).exists()
        if not post or not post.has_access("read") or not post._pan_asked_by_customer():
            return values
        customer = post.create_uid.sudo().partner_id
        teams = self.env["helpdesk.ticket.team"].search(
            [("pan_forum_ids", "in", post.forum_id.ids)]
        )
        mine = teams.filtered(lambda team: self.env.user in team.user_ids)
        given = {
            "name": post.name,
            "description": post.content,
            "partner_id": customer.id,
            "partner_name": customer.name,
            "partner_email": customer.email,
            "team_id": (mine or teams)[:1].id,
        }
        given = {name: given[name] for name in given if name in fields_list}
        return {**values, **{name: value for name, value in given.items() if value}}

    @api.model_create_multi
    def create(self, vals_list):
        tickets = super().create(vals_list)
        for ticket in tickets.filtered("pan_forum_post_id"):
            ticket._pan_note_forum_post(ticket.pan_forum_post_id)
        return tickets

    def _pan_note_forum_post(self, post):
        self.ensure_one()
        post.check_access("read")
        link = Markup('<a href="%s">%s</a>') % (post.website_url, post.name)
        self.message_post(
            body=self.env._("On the forum: %s", link), subtype_xmlid="mail.mt_note"
        )

    def pan_action_forum_post(self):
        self.ensure_one()
        return self.pan_forum_post_id.go_to_website()
