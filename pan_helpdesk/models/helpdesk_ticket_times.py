# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from collections import defaultdict
from datetime import timedelta

from psycopg2.extras import execute_values

from odoo import SUPERUSER_ID, api, fields, models

from ..work_clock import WorkClock

# A mail that reopens a ticket does so in the same go: which stage it is in counts
# from there.
SAME_GO = timedelta(minutes=1)


class HelpdeskTicket(models.Model):
    """How long things took on a ticket, in working hours of its team.

    Written down once, when they happen: a report cannot count working hours in SQL,
    and other working hours later do not change what was done.
    """

    _inherit = "helpdesk.ticket"

    pan_first_assigned_date = fields.Datetime(
        string="First assigned on",
        copy=False,
        readonly=True,
        groups="base.group_user",
    )
    pan_assign_hours = fields.Float(
        string="Working hours to assign",
        copy=False,
        readonly=True,
        aggregator="avg",
        groups="base.group_user",
    )
    pan_first_response_hours = fields.Float(
        string="Hours to first response",
        copy=False,
        readonly=True,
        aggregator="avg",
        groups="base.group_user",
    )
    pan_close_hours = fields.Float(
        string="Working hours to close",
        copy=False,
        readonly=True,
        aggregator="avg",
        groups="base.group_user",
    )
    pan_waiting_since = fields.Datetime(
        string="Customer waits since",
        copy=False,
        readonly=True,
        groups="base.group_user",
        help="The first message of the customer that nobody answered yet, or the "
        "ticket itself. Empty when it is answered or closed.",
    )
    pan_respond_hours = fields.Float(
        string="Working hours customers waited for answers",
        copy=False,
        readonly=True,
        groups="base.group_user",
    )
    pan_respond_count = fields.Integer(
        string="Answers to the customer",
        copy=False,
        readonly=True,
        groups="base.group_user",
    )

    def _pan_calendar(self):
        """The working hours this ticket is counted on: its team's, else its company's."""
        ticket = self.sudo()
        return (
            ticket.team_id.resource_calendar_id
            or ticket.company_id.resource_calendar_id
        )

    def _pan_work_hours(self, start, stop):
        """Working hours between two moments on this ticket."""
        self.ensure_one()
        return WorkClock(self._pan_calendar(), start, stop).hours(start, stop)

    @api.model_create_multi
    def create(self, vals_list):
        tickets = super().create(vals_list)
        for ticket in tickets.sudo():
            values = {"pan_respond_count": 0}
            if ticket.closed:
                # A call written down afterwards. OCA dates only what is closed later.
                if not ticket.closed_date:
                    values["closed_date"] = ticket.create_date
            else:
                values["pan_waiting_since"] = ticket.create_date
            ticket.write(values)
            ticket._pan_note_times()
        return tickets

    def write(self, vals):
        result = super().write(vals)
        if {"user_id", "stage_id", "pan_first_response_date"} & vals.keys():
            for ticket in self.sudo():
                ticket._pan_note_times(
                    closing="stage_id" in vals,
                    answered="pan_first_response_date" in vals,
                )
        return result

    def _pan_note_times(self, closing=True, answered=False):
        """Write down what is known since now."""
        self.ensure_one()
        now = fields.Datetime.now()
        opened = self.create_date
        values = {}
        if self.user_id and not self.pan_first_assigned_date:
            values["pan_first_assigned_date"] = now
            values["pan_assign_hours"] = self._pan_work_hours(opened, now)
        if answered and self.pan_first_response_date:
            values["pan_first_response_hours"] = self._pan_work_hours(
                opened, self.pan_first_response_date
            )
        if closing and self.closed:
            values["pan_close_hours"] = self._pan_work_hours(
                opened, self.closed_date or now
            )
            values["pan_waiting_since"] = False
        elif closing and self.pan_close_hours:
            values["pan_close_hours"] = False
        if values:
            self.write(values)

    def message_post(self, **kwargs):
        message = super().message_post(**kwargs)
        context = self.env.context
        if (
            len(self) == 1
            and message
            and not context.get("pan_merging")
            and not context.get("pan_rating")
        ):
            self.sudo()._pan_count_answer(message.sudo())
        return message

    def _pan_count_answer(self, message):
        """The customer writes: the clock runs, from the first message nobody answered.
        A colleague answers: that is one answer, after so many working hours. On a
        closed ticket nobody waits; a message that reopens it does count."""
        if (
            message.message_type not in ("comment", "email")
            or message.subtype_id != self.env.ref("mail.mt_comment")
            or message.pan_automatic
        ):
            return
        author = message.author_id.with_context(active_test=False)
        ours = author.user_ids.filtered(lambda user: not user.share)
        if author != self.partner_id and ours:
            if ours.ids == [SUPERUSER_ID] or not self.pan_waiting_since:
                return
            now = fields.Datetime.now()
            waited = self._pan_work_hours(self.pan_waiting_since, now)
            self.write(
                {
                    "pan_respond_hours": self.pan_respond_hours + waited,
                    "pan_respond_count": self.pan_respond_count + 1,
                    "pan_waiting_since": False,
                }
            )
        elif not self.closed and not self.pan_waiting_since:
            self.pan_waiting_since = fields.Datetime.now()

    # Tickets from before

    @api.model
    def _pan_fill_times(self, size=1000):
        """The same numbers for the tickets that have none yet, out of their messages
        and changes. In SQL: nothing is mailed, and no ticket looks changed today."""
        self.env.flush_all()
        cr = self.env.cr
        now = fields.Datetime.now()
        cr.execute("SELECT min(create_date) FROM helpdesk_ticket")
        clocks = _Clocks(self.env, cr.fetchone()[0] or now, now)
        cr.execute(
            "SELECT id FROM helpdesk_ticket WHERE pan_respond_count IS NULL ORDER BY id"
        )
        ids = [ticket_id for (ticket_id,) in cr.fetchall()]
        colleagues = self._pan_fill_colleagues()
        for start in range(0, len(ids), size):
            batch = ids[start : start + size]
            messages, stages, assigned = self._pan_fill_history(batch)
            cr.execute(
                """SELECT ticket.*, stage.closed,
                          coalesce(team.resource_calendar_id,
                                   company.resource_calendar_id) AS calendar
                     FROM (SELECT id, create_date, user_id, partner_id, team_id,
                                  company_id, stage_id, assigned_date, closed_date,
                                  last_stage_update, pan_first_response_date
                             FROM helpdesk_ticket WHERE id = ANY(%s)) ticket
                     JOIN res_company company ON company.id = ticket.company_id
                LEFT JOIN helpdesk_ticket_team team ON team.id = ticket.team_id
                LEFT JOIN helpdesk_ticket_stage stage ON stage.id = ticket.stage_id""",
                [batch],
            )
            rows = [
                _times_of(
                    ticket,
                    clocks[ticket["calendar"]],
                    messages[ticket["id"]],
                    stages[ticket["id"]],
                    assigned.get(ticket["id"]),
                    colleagues,
                )
                for ticket in cr.dictfetchall()
            ]
            execute_values(
                cr._obj,
                """UPDATE helpdesk_ticket ticket
                      SET pan_first_assigned_date = v.assigned::timestamp,
                          pan_assign_hours = v.assign_hours::float8,
                          pan_first_response_date = v.response::timestamp,
                          pan_first_response_hours = v.response_hours::float8,
                          pan_close_hours = v.close_hours::float8,
                          pan_waiting_since = v.waiting::timestamp,
                          pan_respond_hours = v.respond_hours::float8,
                          pan_respond_count = v.respond_count
                     FROM (VALUES %s) AS v (id, assigned, assign_hours, response,
                          response_hours, close_hours, waiting, respond_hours,
                          respond_count)
                    WHERE ticket.id = v.id""",
                rows,
                page_size=size,
            )
        self.env["helpdesk.ticket.sla"]._pan_fill_reached_hours(clocks)
        self.env.invalidate_all()
        return len(ids)

    def _pan_fill_colleagues(self):
        self.env.cr.execute(
            "SELECT partner_id FROM res_users WHERE NOT share AND id != %s",
            [SUPERUSER_ID],
        )
        return {partner_id for (partner_id,) in self.env.cr.fetchall()}

    def _pan_fill_history(self, ids):
        """Per ticket its messages (date, author) and its stages (date, closed after,
        closed before), and when somebody was assigned first (date, somebody before)."""
        cr = self.env.cr
        comment = self.env.ref("mail.mt_comment").id
        robot = self.env.ref("base.partner_root").id
        messages, stages, assigned = defaultdict(list), defaultdict(list), {}
        # The create date: a mail brings its own date along, and that can be any.
        cr.execute(
            """SELECT res_id, create_date, author_id FROM mail_message
                WHERE model = 'helpdesk.ticket' AND res_id = ANY(%s)
                  AND message_type IN ('comment', 'email') AND subtype_id = %s
                  AND pan_automatic IS NOT TRUE
                  AND author_id IS DISTINCT FROM %s
             ORDER BY id""",
            [ids, comment, robot],
        )
        for ticket_id, date, author in cr.fetchall():
            messages[ticket_id].append((date, author))
        cr.execute(
            """SELECT message.res_id, message.create_date, field.name,
                      coalesce(value.old_value_integer, 0) != 0,
                      coalesce(before.closed, false), coalesce(after.closed, false)
                 FROM mail_tracking_value value
                 JOIN mail_message message ON message.id = value.mail_message_id
                 JOIN ir_model_fields field ON field.id = value.field_id
            LEFT JOIN helpdesk_ticket_stage before ON field.name = 'stage_id'
                  AND before.id = value.old_value_integer
            LEFT JOIN helpdesk_ticket_stage after ON field.name = 'stage_id'
                  AND after.id = value.new_value_integer
                WHERE message.model = 'helpdesk.ticket' AND message.res_id = ANY(%s)
                  AND field.name IN ('stage_id', 'user_id')
             ORDER BY value.id""",
            [ids],
        )
        for ticket_id, date, name, had_one, before, after in cr.fetchall():
            if name == "user_id":
                assigned.setdefault(ticket_id, (date, had_one))
            else:
                stages[ticket_id].append((date, after, before))
        return messages, stages, assigned


class _Clocks(dict):
    """One clock per calendar, for all the time there are tickets."""

    def __init__(self, env, start, stop):
        super().__init__()
        self.env, self.start, self.stop = env, start, stop

    def __missing__(self, calendar_id):
        calendar = self.env["resource.calendar"].browse(calendar_id or [])
        self[calendar_id] = WorkClock(calendar, self.start, self.stop)
        return self[calendar_id]


def _times_of(ticket, clock, messages, stages, assigned, colleagues):
    """One row for _pan_fill_times."""
    opened = ticket["create_date"]

    def closed_at(moment):
        for date, after, _before in reversed(stages):
            if date <= moment:
                return after
        return stages[0][2] if stages else bool(ticket["closed"])

    if assigned:
        first_assigned = opened if assigned[1] else assigned[0]
    elif ticket["user_id"]:
        first_assigned = ticket["assigned_date"] or opened
    else:
        first_assigned = None
    response = ticket["pan_first_response_date"]
    waiting = None if closed_at(opened + SAME_GO) else opened
    total, count = 0.0, 0
    closings = [(date, "closed", None) for date, after, _before in stages if after]
    written = [(date, "message", author) for date, author in messages]
    for date, kind, author in sorted(closings + written, key=lambda event: event[0]):
        if kind == "closed":
            waiting = None
        elif author in colleagues and author != ticket["partner_id"]:
            response = response or date
            if waiting:
                total += clock.hours(waiting, date)
                count += 1
                waiting = None
        elif not waiting and not closed_at(date + SAME_GO):
            waiting = date
    closed = ticket["closed"] and (ticket["closed_date"] or ticket["last_stage_update"])
    return (
        ticket["id"],
        first_assigned,
        clock.hours(opened, first_assigned) if first_assigned else None,
        response,
        clock.hours(opened, response) if response else None,
        clock.hours(opened, closed) if closed else None,
        None if ticket["closed"] else waiting,
        total,
        count,
    )


class HelpdeskTicketSla(models.Model):
    _inherit = "helpdesk.ticket.sla"

    pan_reached_hours = fields.Float(
        string="Working hours to reach",
        copy=False,
        readonly=True,
        aggregator="avg",
        help="From the ticket's start until it got to the stage this SLA asks for.",
    )

    @api.model_create_multi
    def create(self, vals_list):
        """On a ticket that starts in the stage it is reached at once. Without this
        date the next change of stage would be taken for it."""
        lines = super().create(vals_list)
        for line in lines.sudo():
            ticket, sla = line.ticket_id, line.sla_id
            if (
                not line.pan_reached_date
                and sla.stage_id
                and ticket.stage_id.sequence >= sla.stage_id.sequence
                and ticket.stage_id not in sla.ignore_stage_ids
            ):
                line.pan_reached_date = ticket.last_stage_update or ticket.create_date
        return lines

    def write(self, vals):
        result = super().write(vals)
        if vals.get("pan_reached_date"):
            for line in self.sudo():
                line.pan_reached_hours = line.ticket_id._pan_work_hours(
                    line.ticket_id.create_date, line.pan_reached_date
                )
        return result

    @api.model
    def _pan_fill_reached_hours(self, clocks):
        cr = self.env.cr
        cr.execute(
            """SELECT line.id, ticket.create_date, line.pan_reached_date,
                      coalesce(team.resource_calendar_id, company.resource_calendar_id)
                 FROM helpdesk_ticket_sla line
                 JOIN helpdesk_ticket ticket ON ticket.id = line.ticket_id
                 JOIN res_company company ON company.id = ticket.company_id
            LEFT JOIN helpdesk_ticket_team team ON team.id = ticket.team_id
                WHERE line.pan_reached_date IS NOT NULL
                  AND line.pan_reached_hours IS NULL"""
        )
        rows = [
            (line_id, clocks[calendar].hours(opened, reached))
            for line_id, opened, reached, calendar in cr.fetchall()
        ]
        if rows:
            execute_values(
                cr._obj,
                """UPDATE helpdesk_ticket_sla line SET pan_reached_hours = v.hours
                     FROM (VALUES %s) AS v (id, hours) WHERE line.id = v.id""",
                rows,
                page_size=1000,
            )
