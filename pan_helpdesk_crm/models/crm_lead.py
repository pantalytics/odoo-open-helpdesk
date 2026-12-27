# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import models


class CrmLead(models.Model):
    _inherit = "crm.lead"

    def _merge_dependences(self, opportunities):
        """The tickets go along with the leads that are merged into this one."""
        result = super()._merge_dependences(opportunities)
        Ticket = self.env["helpdesk.ticket"].sudo().with_context(active_test=False)
        converted = Ticket.search([("pan_lead_id", "in", opportunities.ids)])
        converted.pan_lead_id = self
        if not self.sudo().ticket_id:
            self.sudo().ticket_id = opportunities.sudo().ticket_id[:1]
        return result

    def _pan_who_reads(self):
        """Who sees what comes in on this lead: the salesperson, else the leader or a
        member of the team, else who made it."""
        lead = self.sudo()
        team = lead.team_id
        for user in (*lead.user_id, *team.user_id, *team.member_ids, *lead.create_uid):
            if (
                user.active
                and lead.company_id <= user.company_ids
                and user.has_group("sales_team.group_sale_salesman")
            ):
                return user
        return self.env["res.users"]

    def _pan_ask_to_read(self):
        """Nobody follows a lead without a salesperson: ask somebody to look."""
        self.ensure_one()
        lead = self.sudo()
        user = lead._pan_who_reads()
        if not user or user == lead.user_id:
            return
        lead = lead.with_context(lang=user.lang)
        summary = lead.env._("New message from the customer")
        if summary not in lead.activity_ids.mapped("summary"):
            lead.activity_schedule(
                "mail.mail_activity_data_todo", summary=summary, user_id=user.id
            )
