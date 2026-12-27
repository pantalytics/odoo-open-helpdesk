# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.fields import Domain


class HelpdeskTicket(models.Model):
    _inherit = "helpdesk.ticket"

    # A ticket gets the project of its team however it comes in, not only in the form.
    project_id = fields.Many2one(
        compute="_compute_pan_project_id", store=True, readonly=False
    )
    # The customer sees hours when the team shows them, not over RPC all the time.
    allow_timesheet = fields.Boolean(groups="base.group_user")
    planned_hours = fields.Float(groups="base.group_user")
    progress = fields.Float(groups="base.group_user")
    remaining_hours = fields.Float(groups="base.group_user")
    total_hours = fields.Float(groups="base.group_user")
    last_timesheet_activity = fields.Date(groups="base.group_user")
    timesheet_ids = fields.One2many(groups="hr_timesheet.group_hr_timesheet_user")
    show_time_control = fields.Selection(groups="hr_timesheet.group_hr_timesheet_user")
    allow_billable = fields.Boolean(groups="base.group_user")
    sale_order_id = fields.Many2one(groups="base.group_user")
    sale_line_id = fields.Many2one(groups="base.group_user")

    # Of helpdesk_mgmt_sale: without sales rights the whole ticket did not open.
    sale_order_ids = fields.Many2many(groups="sales_team.group_sale_salesman")
    so_count = fields.Integer(groups="sales_team.group_sale_salesman")
    pan_remaining_hours_available = fields.Boolean(
        string="Prepaid hours",
        compute="_compute_pan_remaining_hours_so",
        compute_sudo=True,
        groups="base.group_user",
    )
    pan_remaining_hours_so = fields.Float(
        string="Remaining Hours on SO",
        compute="_compute_pan_remaining_hours_so",
        compute_sudo=True,
        groups="base.group_user",
    )

    @api.depends("team_id")
    def _compute_pan_project_id(self):
        teams = self.env["helpdesk.ticket.team"].sudo()
        for ticket in self:
            company = ticket.company_id or self.env.company
            team = ticket.sudo().team_id.with_company(company)
            project = team.default_project_id if team.allow_timesheet else None
            if not project or ticket.project_id == project:
                continue
            # What somebody picked themselves stays. The project of another team does
            # not: the ticket went to this one.
            others = teams.with_company(company).search(
                [("default_project_id", "=", ticket.project_id.id)], limit=1
            )
            if not ticket.project_id or others:
                ticket.project_id = project

    def _pan_project_domain(self):
        """The hours go along to the project of the task."""
        domain = super()._pan_project_domain()
        if self.timesheet_ids or self.team_id.filtered("allow_timesheet"):
            domain &= Domain("allow_timesheets", "=", True)
        if self.sale_line_id or self.team_id.filtered("pan_billable"):
            domain &= Domain("allow_billable", "=", True)
        return domain

    @api.constrains("project_id")
    def _constrains_project_timesheets(self):
        """The hours follow the ticket, also when who changes it may not touch them.
        What was invoiced stays, and without a project they would not be hours."""
        for ticket in self.sudo().filtered("project_id"):
            moved = ticket.timesheet_ids.filtered(
                lambda line, project=ticket.project_id: (
                    line.project_id != project and line._is_not_billed()
                )
            )
            moved.project_id = ticket.project_id
            orders = moved.so_line.order_id
            if orders and not ticket.allow_billable:
                # The ticket shows no order in such a project.
                ticket._message_log(
                    body=self.env._(
                        "The hours so far stay on %(orders)s.",
                        orders=", ".join(orders.mapped("name")),
                    )
                )

    @api.depends("partner_id", "team_id.pan_billable")
    def _compute_sale_line(self):
        self._pan_drop_line_of_another()
        result = super()._compute_sale_line()
        self._pan_drop_line_of_another()
        for ticket in self:
            if (
                not ticket.sale_line_id
                and ticket.allow_billable
                and ticket.team_id.pan_billable
            ):
                ticket.sale_line_id = ticket._pan_prepaid_line()
        return result

    def _pan_drop_line_of_another(self):
        """The hours are not for the customer the ticket had before."""
        for ticket in self:
            pays = ticket.sale_line_id.order_partner_id.commercial_partner_id
            asks = ticket.partner_id.commercial_partner_id
            if pays and asks and pays != asks:
                ticket.sale_line_id = False

    def _pan_prepaid_line(self):
        """The last hours the customer bought in advance and did not use up."""
        customer = self.partner_id.commercial_partner_id
        Line = self.env["sale.order.line"]
        if not customer:
            return Line
        return Line.search(
            [
                ("order_partner_id", "child_of", customer.id),
                ("company_id", "=", (self.company_id or self.env.company).id),
                ("state", "=", "sale"),
                ("is_service", "=", True),
                ("remaining_hours", ">", 0),
            ],
            order="id desc",
        ).filtered("remaining_hours_available")[:1]

    @api.depends(
        "sale_line_id.remaining_hours",
        "timesheet_ids.unit_amount",
        "timesheet_ids.so_line",
    )
    def _compute_pan_remaining_hours_so(self):
        """What is left on the order, with the hours typed in the form and not saved."""
        hour = self.env.ref("uom.product_uom_hour")
        for ticket in self:
            order_line = ticket.sale_line_id._origin
            left = order_line.remaining_hours
            for line in ticket.timesheet_ids:
                saved, amount = line._origin, 0.0
                if line.so_line._origin == order_line:
                    amount += line.unit_amount
                if saved.so_line == order_line:
                    amount -= saved.unit_amount
                if amount:
                    unit = line.product_uom_id or saved.product_uom_id or hour
                    left -= unit._compute_quantity(amount, hour, round=False)
            ticket.pan_remaining_hours_available = order_line.remaining_hours_available
            ticket.pan_remaining_hours_so = left

    def write(self, vals):
        result = super().write(vals)
        if "sale_line_id" in vals:  # the filter of an SLA can look at it
            for ticket in self.sudo().filtered(lambda t: not t.closed):
                ticket.refresh_sla()
        return result

    @api.ondelete(at_uninstall=False)
    def _unlink_except_with_hours(self):
        """The hours would stay, but nobody would bill them any more."""
        if with_hours := self.sudo().filtered("timesheet_ids"):
            raise UserError(
                self.env._(
                    "There are hours on %(tickets)s. Archive instead of deleting.",
                    tickets=", ".join(with_hours.mapped("number")),
                )
            )

    def pan_action_open_order(self):
        self.ensure_one()
        return self.sale_order_id.get_formview_action()
