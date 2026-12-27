# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import api, fields, models
from odoo.exceptions import UserError


class PanHelpdeskCreateTask(models.TransientModel):
    _name = "pan.helpdesk.create.task"
    _description = "Create a Task from a Ticket"

    ticket_id = fields.Many2one("helpdesk.ticket", required=True, readonly=True)
    name = fields.Char(string="Title", required=True)
    project_domain = fields.Binary(compute="_compute_project_domain")
    project_id = fields.Many2one(
        "project.project", required=True, domain="project_domain"
    )
    user_ids = fields.Many2many(
        "res.users",
        string="Assignees",
        domain=[("share", "=", False), ("active", "=", True)],
    )

    @api.depends("ticket_id")
    def _compute_project_domain(self):
        for wizard in self:
            ticket = wizard.ticket_id._origin.sudo()
            wizard.project_domain = list(ticket._pan_project_domain())

    @api.model
    def default_get(self, fields):
        defaults = super().default_get(fields)
        ticket = self.env["helpdesk.ticket"].browse(
            self.env.context.get("active_id") or []
        )
        if self.env.context.get("active_model") == ticket._name and ticket.exists():
            ticket.check_access("read")
            team = ticket.sudo().team_id.with_company(
                ticket.company_id or self.env.company
            )
            project = ticket.project_id or team.default_project_id
            mine = self.env["project.project"].search([("id", "=", project.id)])
            defaults.update(ticket_id=ticket.id, name=ticket.name, project_id=mine.id)
        return defaults

    def action_create_task(self):
        self._pan_create_task()
        return {"type": "ir.actions.client", "tag": "soft_reload"}

    def action_create_view_task(self):
        return self._pan_create_task().get_formview_action()

    def _pan_create_task(self):
        self.ensure_one()
        ticket = self.ticket_id
        ticket.check_access("write")
        ticket.sudo().lock_for_update()
        if ticket.task_id:
            raise UserError(self.env._("This ticket already has a task."))
        project = self.project_id.sudo()
        if not project.filtered_domain(ticket.sudo()._pan_project_domain()):
            raise UserError(
                self.env._(
                    "The hours on this ticket cannot go to %(project)s. Choose a "
                    "project with timesheets, and a billable one when they are billed.",
                    project=project.name,
                )
            )
        task = self.env["project.task"].create(
            {
                "name": self.name,
                "project_id": self.project_id.id,
                "partner_id": ticket.partner_id.id,
                "description": ticket.description,
                "user_ids": [fields.Command.set(self.user_ids.ids)],
            }
        )
        ticket.write({"project_id": self.project_id.id, "task_id": task.id})
        task._message_log(
            body=self.env._("Ticket: %(ticket)s", ticket=ticket._pan_number_link())
        )
        ticket._message_log(
            body=self.env._("Task: %(task)s", task=task._get_html_link())
        )
        return task
