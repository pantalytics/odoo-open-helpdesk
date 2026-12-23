# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class HelpdeskTicketTeam(models.Model):
    _inherit = "helpdesk.ticket.team"

    pan_assign_method = fields.Selection(
        [
            ("manual", "Manually"),
            ("round_robin", "Each member in turn"),
            ("balanced", "Member with the fewest open tickets"),
        ],
        string="Assign new tickets",
        default="manual",
        required=True,
        help="Who gets a new ticket of this team that nobody is assigned to.",
    )

    pan_portal_visible = fields.Boolean(
        string="Customers see its tickets",
        default=True,
        help="In the portal: customers find their tickets of this team there, "
        "with the messages and files. Without it they only get the emails.",
    )

    # Deleted, it would take the clock of every ticket of the team along.
    resource_calendar_id = fields.Many2one(ondelete="restrict")

    @api.constrains("use_sla", "resource_calendar_id")
    def _check_pan_working_hours(self):
        """A deadline is counted on them, also for a ticket that comes by mail."""
        for team in self:
            if team.use_sla and not team.resource_calendar_id:
                raise ValidationError(
                    self.env._(
                        "%s uses SLAs: choose its working hours.", team.display_name
                    )
                )

    def _pan_next_assignee(self):
        """The member a new ticket goes to, or no user when it is done by hand."""
        self.ensure_one()
        Users = self.env["res.users"]
        members = self.user_ids.filtered(lambda u: u.active and not u.share)
        if self.pan_assign_method not in ("round_robin", "balanced") or not members:
            return Users
        members = (members - self._pan_on_leave(members)) or members
        Ticket = self.env["helpdesk.ticket"].sudo().with_context(active_test=False)
        domain = [("user_id", "in", members.ids)]
        if self.pan_assign_method == "balanced":
            domain += [("closed", "=", False), ("active", "=", True)]
            load = dict(Ticket._read_group(domain, ["user_id"], ["__count"]))
            return min(members, key=lambda u: (load.get(u, 0), u.id))
        domain += [("team_id", "=", self.id), ("assigned_date", "!=", False)]
        last = {
            user: (date, ticket_id)
            for user, date, ticket_id in Ticket._read_group(
                domain, ["user_id"], ["assigned_date:max", "id:max"]
            )
        }
        never = (fields.Datetime.from_string("1970-01-01 00:00:00"), 0)
        return min(members, key=lambda u: (last.get(u, never), u.id))

    def _pan_on_leave(self, users):
        """Who of them has time off now. The Time Off app writes it down here too."""
        now = fields.Datetime.now()
        leaves = self.env["resource.calendar.leaves"].sudo()
        return leaves.search(
            [
                ("resource_id.user_id", "in", users.ids),
                ("time_type", "=", "leave"),
                ("date_from", "<=", now),
                ("date_to", ">=", now),
            ]
        ).resource_id.user_id

    def pan_ticket_from_mail(self, msg_dict, custom_values=None):
        """Make a ticket of this team from a parsed mail.

        The seam for a mail module that fetches mail itself (Mail Pro) rather
        than through Odoo's alias gateway. ``msg_dict`` is the shape
        ``mail.thread.message_parse`` returns. It takes the same road as a
        mail to the team's alias: ``helpdesk.ticket.message_new``.
        """
        self.ensure_one()
        values = {"team_id": self.id}
        values.update(custom_values or {})
        return self.env["helpdesk.ticket"].message_new(msg_dict, values)
