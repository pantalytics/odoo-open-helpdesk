# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
import json

from odoo import api, fields, models
from odoo.exceptions import AccessError
from odoo.fields import Domain
from odoo.tools import SQL

from ..work_clock import WorkClock
from .helpdesk_ticket import SLA_STATUS

TICKET = "helpdesk.ticket"


class PanHelpdeskTicketReport(models.Model):
    """A line per ticket, with the numbers of Reporting > Tickets Analysis.

    Another module adds a column with `_select_ticket` and `_from_ticket`.
    """

    _name = "pan.helpdesk.ticket.report"
    _description = "Tickets Analysis"
    _auto = False
    _order = "create_date desc, id desc"
    _depends = {
        TICKET: [
            "name",
            "number",
            "active",
            "company_id",
            "team_id",
            "stage_id",
            "user_id",
            "partner_id",
            "commercial_partner_id",
            "category_id",
            "channel_id",
            "tag_ids",
            "priority",
            "create_date",
            "closed_date",
            "last_stage_update",
            "pan_first_assigned_date",
            "pan_assign_hours",
            "pan_first_response_date",
            "pan_first_response_hours",
            "pan_close_hours",
            "pan_respond_hours",
            "pan_respond_count",
        ],
        "helpdesk.ticket.stage": ["closed"],
        "helpdesk.ticket.sla": [
            "ticket_id",
            "state",
            "deadline",
            "pan_warning_date",
            "pan_reached_date",
        ],
        "rating.rating": ["res_model", "res_id", "consumed", "rating"],
    }

    ticket_id = fields.Many2one(TICKET, readonly=True)
    name = fields.Char(string="Title", readonly=True)
    number = fields.Char(string="Ticket number", readonly=True)
    active = fields.Boolean(readonly=True)
    company_id = fields.Many2one("res.company", readonly=True)
    team_id = fields.Many2one("helpdesk.ticket.team", readonly=True)
    stage_id = fields.Many2one("helpdesk.ticket.stage", readonly=True)
    user_id = fields.Many2one("res.users", string="Assigned user", readonly=True)
    partner_id = fields.Many2one("res.partner", string="Customer", readonly=True)
    commercial_partner_id = fields.Many2one(
        "res.partner", string="Customer company", readonly=True
    )
    category_id = fields.Many2one("helpdesk.ticket.category", readonly=True)
    channel_id = fields.Many2one("helpdesk.ticket.channel", readonly=True)
    tag_ids = fields.Many2many(
        "helpdesk.ticket.tag",
        relation="helpdesk_ticket_helpdesk_ticket_tag_rel",
        column1="helpdesk_ticket_id",
        column2="helpdesk_ticket_tag_id",
        string="Tags",
        readonly=True,
    )
    priority = fields.Selection(
        lambda self: self.env[TICKET]._fields["priority"].selection, readonly=True
    )
    create_date = fields.Datetime(string="Created on", readonly=True)
    first_assigned_date = fields.Datetime(string="First assigned on", readonly=True)
    first_response_date = fields.Datetime(string="First response", readonly=True)
    closed_date = fields.Datetime(string="Closed on", readonly=True)
    closed = fields.Boolean(readonly=True)
    sla_status = fields.Selection(SLA_STATUS, string="SLA status", readonly=True)
    sla_deadline = fields.Datetime(
        string="SLA deadline",
        readonly=True,
        help="The last deadline of the SLAs an open ticket still has to reach.",
    )

    first_response_hours = fields.Float(
        string="Hours to First Response",
        readonly=True,
        aggregator="avg",
        help="Working hours from the ticket's start to our first answer.",
    )
    respond_hours = fields.Float(
        string="Average Hours to Respond",
        readonly=True,
        aggregator="avg",
        help="Working hours from a customer's message to our answer, on average per "
        "ticket. The ticket itself is the first message. Messages on a closed ticket "
        "that stays closed do not count.",
    )
    assign_hours = fields.Float(
        string="Working Hours to Assign",
        readonly=True,
        aggregator="avg",
        help="Working hours from the ticket's start until somebody was assigned.",
    )
    close_hours = fields.Float(
        string="Working Hours to Close",
        readonly=True,
        aggregator="avg",
        help="Working hours from the ticket's start until it was closed.",
    )
    open_hours = fields.Float(
        string="Hours Open",
        readonly=True,
        aggregator="avg",
        help="Hours on the clock from the ticket's start until it was closed, or "
        "until now.",
    )
    rating = fields.Float(string="Rating (1-5)", readonly=True, aggregator="avg")
    sla_hours_left = fields.Float(
        string="Working Hours until SLA Deadline",
        readonly=True,
        aggregator="avg",
        help="Working hours from now to the SLA deadline of an open ticket. Below "
        "zero when it is late.",
    )

    # The numbers

    @property
    def _table_query(self):
        return SQL("SELECT %s FROM %s", self._select_ticket(), self._from_ticket())

    def _select_ticket(self):
        now = fields.Datetime.now()
        return SQL(
            """ticket.id,
               ticket.id AS ticket_id,
               ticket.name,
               ticket.number,
               ticket.active,
               ticket.company_id,
               ticket.team_id,
               ticket.stage_id,
               ticket.user_id,
               ticket.partner_id,
               ticket.commercial_partner_id,
               ticket.category_id,
               ticket.channel_id,
               ticket.priority,
               ticket.create_date,
               ticket.pan_first_assigned_date AS first_assigned_date,
               ticket.pan_first_response_date AS first_response_date,
               CASE WHEN stage.closed
                    THEN coalesce(ticket.closed_date, ticket.last_stage_update)
               END AS closed_date,
               coalesce(stage.closed, false) AS closed,
               CASE WHEN sla.ticket_id IS NULL THEN 'none'
                    WHEN sla.breached THEN 'breached'
                    WHEN sla.at_risk THEN 'at_risk'
                    WHEN sla.running THEN 'ok'
                    WHEN sla.on_hold THEN 'on_hold'
                    ELSE 'done'
               END AS sla_status,
               CASE WHEN NOT coalesce(stage.closed, false)
                    THEN sla.deadline
               END AS sla_deadline,
               CASE WHEN ticket.pan_first_response_date IS NOT NULL
                    THEN ticket.pan_first_response_hours
               END AS first_response_hours,
               ticket.pan_respond_hours / nullif(ticket.pan_respond_count, 0)
                    AS respond_hours,
               CASE WHEN ticket.pan_first_assigned_date IS NOT NULL
                    THEN ticket.pan_assign_hours
               END AS assign_hours,
               CASE WHEN stage.closed THEN ticket.pan_close_hours END AS close_hours,
               extract(epoch FROM
                    CASE WHEN stage.closed
                         THEN coalesce(ticket.closed_date, ticket.last_stage_update)
                         ELSE %(now)s::timestamp
                    END - ticket.create_date)::float8 / 3600 AS open_hours,
               rated.rating""",
            now=now,
        )

    def _from_ticket(self):
        """One line per ticket in each of these. PostgreSQL leaves out what is not
        asked for."""
        now = fields.Datetime.now()
        return SQL(
            """helpdesk_ticket ticket
               LEFT JOIN helpdesk_ticket_stage stage ON stage.id = ticket.stage_id
               LEFT JOIN (
                   SELECT ticket_id,
                          bool_or(state = 'expired' OR
                                  (state = 'in_progress' AND deadline < %(now)s))
                              AS breached,
                          bool_or(state = 'in_progress' AND pan_warning_date <= %(now)s)
                              AS at_risk,
                          bool_or(state = 'in_progress') AS running,
                          bool_or(state = 'on_hold') AS on_hold,
                          max(deadline) FILTER (
                              WHERE state IN ('in_progress', 'expired')
                                AND pan_reached_date IS NULL) AS deadline
                     FROM helpdesk_ticket_sla
                 GROUP BY ticket_id
               ) sla ON sla.ticket_id = ticket.id
               LEFT JOIN (
                   SELECT res_id, avg(rating) AS rating
                     FROM rating_rating
                    WHERE res_model = 'helpdesk.ticket' AND consumed AND rating >= 1
                 GROUP BY res_id
               ) rated ON rated.res_id = ticket.id""",
            now=now,
        )

    def _field_to_sql(self, alias, field_expr, query=None):
        """The one number that changes by the minute and needs working hours: worked
        out here for the tickets with a deadline, when somebody asks for it."""
        if field_expr == "sla_hours_left":
            return SQL(
                "(%s::jsonb ->> %s::text)::float8",
                json.dumps(self._sla_hours_left()),
                SQL.identifier(alias, "id"),
            )
        return super()._field_to_sql(alias, field_expr, query)

    @api.model
    def _sla_hours_left(self):
        """{ticket id: hours} of the open tickets with an SLA to reach."""
        lines = self.env["helpdesk.ticket.sla"].sudo()
        due = lines._read_group(
            [
                ("state", "in", ["in_progress", "expired"]),
                ("deadline", "!=", False),
                ("pan_reached_date", "=", False),
                ("ticket_id.closed", "=", False),
            ],
            ["ticket_id"],
            ["deadline:max"],
        )
        now = fields.Datetime.now()
        per_calendar = {}
        for ticket, deadline in due:
            per_calendar.setdefault(ticket._pan_calendar(), []).append(
                (ticket.id, deadline)
            )
        left = {}
        for calendar, tickets in per_calendar.items():
            deadlines = [deadline for _ticket, deadline in tickets]
            clock = WorkClock(calendar, min(deadlines + [now]), max(deadlines + [now]))
            for ticket_id, deadline in tickets:
                hours = clock.hours(now, deadline) - clock.hours(deadline, now)
                left[ticket_id] = round(hours, 4)
        return left

    # A line is for who may read its ticket

    def _readable_tickets(self, domain=Domain.TRUE):
        if not self.env.user.has_group("helpdesk_mgmt.group_helpdesk_user_own"):
            domain = Domain.FALSE
        return self.env[TICKET].with_context(active_test=False)._search(domain)

    @api.model
    def _search(self, domain, *args, bypass_access=False, **kwargs):
        if not (self.env.su or bypass_access):
            domain = Domain(domain) & Domain(
                "ticket_id", "in", self._readable_tickets()
            )
        return super()._search(domain, *args, bypass_access=bypass_access, **kwargs)

    def _check_access(self, operation):
        result = super()._check_access(operation)
        if self.env.su or not self.ids:
            return result
        denied = result[0] if result else self.browse()
        rest = self - denied
        readable = self._readable_tickets([("id", "in", rest.ids)]).get_result_ids()
        unseen = rest.filtered(lambda line: line.id not in readable)
        if not unseen:
            return result
        return denied | unseen, lambda: AccessError(
            self.env._("This line is of a ticket you cannot open.")
        )

    def action_open_ticket(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "res_model": TICKET,
            "res_id": self.ticket_id.id,
            "views": [(False, "form")],
        }
