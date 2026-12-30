# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from pytz import timezone, utc

from odoo import api, fields, models
from odoo.exceptions import ValidationError


class HelpdeskTicketTeam(models.Model):
    _inherit = "helpdesk.ticket.team"

    pan_assign_method = fields.Selection(
        [
            ("manual", "Manually"),
            ("round_robin", "Each member in turn"),
            ("balanced", "Member with the fewest open tickets"),
            ("tags", "By tag"),
        ],
        string="Assign new tickets",
        default="manual",
        required=True,
        help="Who gets a new ticket of this team that nobody is assigned to.",
    )

    pan_tag_line_ids = fields.One2many(
        "pan.helpdesk.team.tag", "team_id", string="Members per tag", copy=True
    )
    pan_unassigned_user_ids = fields.Many2many(
        "res.users",
        "pan_helpdesk_team_unassigned_user_rel",
        string="Notify if unassigned",
        domain=[("share", "=", False)],
        help="They hear of a new ticket of this team that nobody is assigned to, when "
        "they may open it.",
    )
    pan_follower_ids = fields.Many2many(
        "res.partner",
        "pan_helpdesk_team_follower_rel",
        string="Follow all tickets",
        help="They follow every new ticket of this team and get its messages, also "
        "contacts outside the company.",
    )
    pan_private = fields.Boolean(
        string="Private",
        help="Colleagues see a ticket of this team only when they are a member, the "
        "team leader or a follower. Helpdesk managers see all.",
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

    def _retrieve_dashboard(self):
        """OCA's words for these are in English only."""
        names = {
            "helpdesk_mgmt.helpdesk_ticket_action_unassigned": self.env._(
                "Open tickets without a team"
            ),
            "helpdesk_mgmt.helpdesk_ticket_action_opened": self.env._("Open tickets"),
        }
        return [
            {**number, "name": names.get(number.get("action"), number["name"])}
            for number in super()._retrieve_dashboard()
        ]

    @api.model
    def _pan_manager(self, company, users=None):
        """A helpdesk manager who works for this company, only of these users if any."""
        managers = self.env.ref("helpdesk_mgmt.group_helpdesk_manager").sudo()
        managers = managers.all_user_ids.filtered(
            lambda u: u.active and not u.share and company <= u.company_ids
        )
        return (users & managers if users else managers.sorted("id"))[:1]

    def _pan_ticket_followers(self):
        """Who follows every ticket of this team. Everybody may follow a team in its
        chatter, and Odoo has them follow its tickets. Those of a private team open
        for a follower, so there it holds for who sees them anyway."""
        self.ensure_one()
        partners = self.pan_follower_ids
        if self.pan_private:
            managers = self.env.ref("helpdesk_mgmt.group_helpdesk_manager").sudo()
            insiders = self.user_ids | self.user_id | managers.all_user_ids
            partners |= self.message_partner_ids & insiders.partner_id
        return partners.filtered("active")

    def _pan_next_assignee(self, company=None, tags=None):
        """The member a new ticket of this company with these tags goes to, or no
        user when it is done by hand or nobody in the team works for that company."""
        self.ensure_one()
        Users = self.env["res.users"]
        none = self.env["res.company"]
        members = self.user_ids.filtered(
            lambda u: u.active and not u.share and (company or none) <= u.company_ids
        )
        if self.pan_assign_method == "tags":
            lines = self.pan_tag_line_ids.filtered(
                lambda line: tags and line.tag_ids & tags
            )
            members &= lines.user_ids
        automatic = self.pan_assign_method in ("round_robin", "balanced", "tags")
        if not automatic or not members:
            return Users
        at = self._pan_next_work_time()
        here = members - self._pan_on_leave(members, at)
        members = (here - self._pan_not_working(here, at)) or here or members
        Ticket = self.env["helpdesk.ticket"].sudo().with_context(active_test=False)
        domain = [("user_id", "in", members.ids)]
        if self.pan_assign_method in ("balanced", "tags"):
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

    def _pan_next_work_time(self):
        """Now, or when the team is closed the moment it opens again."""
        now = fields.Datetime.now()
        calendar = self.resource_calendar_id
        return (calendar and calendar.plan_hours(0, now, compute_leaves=True)) or now

    def _pan_on_leave(self, users, at):
        """Who of them has time off then. The Time Off app writes it down here too."""
        leaves = self.env["resource.calendar.leaves"].sudo()
        return leaves.search(
            [
                ("resource_id.user_id", "in", users.ids),
                ("time_type", "=", "leave"),
                ("date_from", "<=", at),
                ("date_to", ">=", at),
            ]
        ).resource_id.user_id

    def _pan_not_working(self, users, at):
        """Who of them has no working hours left that day, as a part-timer."""
        start = utc.localize(at)
        local = start.astimezone(timezone(self.resource_calendar_id.tz or "UTC"))
        end = local.replace(hour=23, minute=59, second=59)
        resources = self.env["resource.resource"].sudo()
        resources = resources.search([("user_id", "in", users.ids)])
        working = resources.filtered(
            lambda r: (
                r._is_flexible()
                or list(r.calendar_id._work_intervals_batch(start, end, r)[r.id])
            )
        )
        return resources.user_id - working.user_id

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
