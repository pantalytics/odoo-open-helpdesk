# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import fields, models


class ForumPost(models.Model):
    _inherit = "forum.post"

    pan_ticket_ids = fields.One2many(
        "helpdesk.ticket",
        "pan_forum_post_id",
        string="Tickets",
        groups="helpdesk_mgmt.group_helpdesk_user_own",
    )

    def _pan_ticket_button(self):
        """What a helpdesk user finds at this question: the ticket there is,
        or a new one when a customer asked it. False for everybody else."""
        self.ensure_one()
        user = self.env.user
        if (
            not user._is_internal()
            or self.parent_id
            or not self.env["helpdesk.ticket"].has_access("create")
        ):
            return False
        ticket = self.env["helpdesk.ticket"].search(
            [("pan_forum_post_id", "=", self.id)], limit=1
        )
        if ticket:
            url = f"/odoo/action-helpdesk_mgmt.helpdesk_ticket_action/{ticket.id}"
            return {"url": url, "ticket": ticket}
        if not self._pan_asked_by_customer():
            return False
        action = "action-pan_helpdesk_forum.ticket_from_post_action"
        return {"url": f"/odoo/{self.id}/{action}/new", "ticket": ticket}

    def _pan_asked_by_customer(self):
        author = self.create_uid.sudo()
        return not self.parent_id and author.share and not author._is_public()
