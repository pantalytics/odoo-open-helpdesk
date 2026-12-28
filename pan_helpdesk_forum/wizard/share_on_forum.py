# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.tools import html2plaintext, plaintext2html


class ShareOnForum(models.TransientModel):
    _name = "pan.helpdesk.share.on.forum"
    _description = "Share on Forum"

    ticket_id = fields.Many2one("helpdesk.ticket", required=True, ondelete="cascade")
    allowed_forum_ids = fields.Many2many(
        "forum.forum", compute="_compute_allowed_forum_ids"
    )
    forum_id = fields.Many2one(
        "forum.forum",
        required=True,
        compute="_compute_forum_id",
        store=True,
        readonly=False,
        domain="[('id', 'in', allowed_forum_ids)]",
        ondelete="cascade",
    )
    name = fields.Char(string="Title", required=True)
    content = fields.Html(string="Description", required=True)
    tag_ids = fields.Many2many(
        "forum.tag",
        string="Tags",
        compute="_compute_tag_ids",
        store=True,
        readonly=False,
        domain="[('forum_id', '=', forum_id)]",
    )

    @api.model
    def default_get(self, fields_list):
        values = super().default_get(fields_list)
        ticket = self.env["helpdesk.ticket"].browse(values.get("ticket_id"))
        if ticket:
            # Text only: the pictures of a ticket are not for everybody.
            text = html2plaintext(ticket.description or "", include_references=False)
            values.setdefault("name", ticket.name)
            values.setdefault("content", plaintext2html(text))
        return values

    @api.depends("ticket_id")
    def _compute_allowed_forum_ids(self):
        Forum = self.env["forum.forum"]
        for wizard in self:
            forums = wizard.ticket_id.sudo().team_id.pan_forum_ids
            wizard.allowed_forum_ids = Forum.search([("id", "in", forums.ids)])

    @api.depends("ticket_id")
    def _compute_forum_id(self):
        for wizard in self:
            wizard.forum_id = wizard.allowed_forum_ids[:1]

    @api.depends("forum_id")
    def _compute_tag_ids(self):
        for wizard in self:
            tags = wizard.tag_ids
            wizard.tag_ids = tags.filtered(lambda t: t.forum_id == wizard.forum_id)

    def action_share(self):
        self.ensure_one()
        ticket = self.ticket_id
        ticket.check_access("write")
        ticket.lock_for_update()  # two agents at once
        ticket.invalidate_recordset(["pan_forum_post_id"])
        if ticket.pan_forum_post_id:
            raise UserError(self.env._("This ticket is on the forum already."))
        if self.forum_id not in self.allowed_forum_ids:
            raise UserError(self.env._("Choose a forum of the team."))
        # sudo: an agent has no karma on the forum. The author is the agent.
        post = self.env["forum.post"].sudo()
        post = post.create(
            {
                "forum_id": self.forum_id.id,
                "name": self.name,
                "content": self.content,
                "tag_ids": self._get_tags().ids,
            }
        )
        post = post.sudo(False)
        ticket.pan_forum_post_id = post
        ticket._pan_note_forum_post(post)
        return post.go_to_website()

    def _get_tags(self):
        return self.tag_ids.filtered(lambda tag: tag.forum_id == self.forum_id)
