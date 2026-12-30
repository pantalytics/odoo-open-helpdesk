# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import api, fields, models


class HelpdeskTicketTeam(models.Model):
    _inherit = "helpdesk.ticket.team"

    allow_timesheet = fields.Boolean(string="Timesheets")
    show_timesheet_portal = fields.Boolean(string="Show hours in the portal")
    pan_billable = fields.Boolean(
        string="Time Billing",
        help="Bill the hours on tickets to the customer, from their sales order.",
    )

    @api.constrains("allow_timesheet")
    def _constrains_allow_timesheet(self):
        for team in self:  # OCA looks at one team only
            super(HelpdeskTicketTeam, team)._constrains_allow_timesheet()
        return None

    @api.model_create_multi
    def create(self, vals_list):
        teams = super().create(vals_list)
        teams._pan_set_up_project()
        return teams

    def write(self, vals):
        with self.env.protecting(self._pan_keep_order_items(vals)):
            result = super().write(vals)
            if {"allow_timesheet", "pan_billable", "default_project_id"} & vals.keys():
                self._pan_set_up_project()
            self.env.flush_all()
        return result

    def _pan_keep_order_items(self, vals):
        """Time Billing starts today: what was closed or worked on before does not go
        on the hours a customer has now."""
        if not vals.get("pan_billable"):
            return []
        teams = self.sudo().filtered(lambda team: not team.pan_billable)
        Ticket = self.env["helpdesk.ticket"].sudo().with_context(active_test=False)
        before = Ticket.search(
            [
                ("team_id", "in", teams.ids),
                "|",
                ("closed", "=", True),
                ("timesheet_ids", "!=", False),
            ]
        )
        names = ("sale_line_id", "sale_order_id")
        return [([Ticket._fields[name] for name in names], before)]

    def _pan_set_up_project(self):
        """Hours need a project, and hours to bill one that is billable. Who sets up
        the helpdesk has no rights in the projects."""
        for team in self.sudo().filtered("allow_timesheet"):
            companies = team.company_id or self.env["res.company"].sudo().search([])
            without = companies.filtered(
                lambda c, team=team: not team.with_company(c).default_project_id
            )
            if without:
                project = (
                    self.env["project.project"]
                    .sudo()
                    .create(
                        {
                            "name": team.name,
                            "company_id": team.company_id.id,
                            "allow_timesheets": True,
                            "allow_billable": team.pan_billable,
                            "privacy_visibility": "employees",
                        }
                    )
                )
                for company in without:
                    team.with_company(company).default_project_id = project
            if team.pan_billable:
                for company in companies:
                    project = team.with_company(company).default_project_id
                    if not project.allow_billable:
                        project.allow_billable = True
