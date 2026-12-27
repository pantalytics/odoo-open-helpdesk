# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import api, fields, models


class HelpdeskTicket(models.Model):
    _inherit = "helpdesk.ticket"

    # A customer may read their ticket, over RPC any field of it. How we call our
    # projects and tasks is not for them.
    project_id = fields.Many2one(groups="base.group_user")
    task_id = fields.Many2one(groups="base.group_user")
    milestone_id = fields.Many2one(groups="base.group_user")

    @api.model
    def default_get(self, fields_list):
        """A new ticket from a task is about the same thing, for the same customer."""
        defaults = super().default_get(fields_list)
        task = self._pan_task_from(self.env.context.get("default_task_id"))
        if task:
            values = {
                "name": task.name,
                "partner_id": task.partner_id.id,
                "project_id": task.project_id.id,
            }
            for name, value in values.items():
                if name in fields_list and value:
                    defaults.setdefault(name, value)
        return defaults

    @api.model
    def _pan_task_from(self, task_id):
        """The task, when the user may read it."""
        if not task_id or not self.env.user.has_group("project.group_project_user"):
            return self.env["project.task"]
        return self.env["project.task"].search([("id", "=", task_id)])

    @api.model_create_multi
    def create(self, vals_list):
        tickets = super().create(vals_list)
        for ticket in tickets.sudo().filtered("task_id"):
            for task in self._pan_task_from(ticket.task_id.id).sudo():
                task._message_log(
                    body=self.env._(
                        "Ticket: %(ticket)s", ticket=ticket._pan_number_link()
                    )
                )
        return tickets
