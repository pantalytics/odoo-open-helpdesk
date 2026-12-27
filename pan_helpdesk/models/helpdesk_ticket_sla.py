# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from markupsafe import Markup

from odoo import api, fields, models
from odoo.fields import Domain
from odoo.tools import format_datetime


class HelpdeskTicketSla(models.Model):
    _inherit = "helpdesk.ticket.sla"

    pan_warning_date = fields.Datetime(
        string="Warning from",
        compute="_compute_pan_warning_date",
        store=True,
    )
    pan_warned = fields.Boolean(copy=False, readonly=True)
    pan_breach_notified = fields.Boolean(copy=False, readonly=True)
    pan_reached_date = fields.Datetime(
        string="Reached on",
        copy=False,
        readonly=True,
        help="When the ticket got to the stage this SLA asks for, in time or late.",
    )

    @api.model
    def _search(self, domain, *args, bypass_access=False, **kwargs):
        """Only the lines of tickets the user may read, in every list, count and
        group. Who has any is in security/pan_helpdesk_security.xml."""
        if not (self.env.su or bypass_access):
            tickets = self.env["helpdesk.ticket"].with_context(active_test=False)
            domain = Domain(domain) & Domain("ticket_id", "in", tickets._search([]))
        return super()._search(domain, *args, bypass_access=bypass_access, **kwargs)

    def _check_access(self, operation):
        """The same for lines somebody already has: a clear no, about the lines."""
        self.sudo().mapped("ticket_id")  # in the cache, the user may not read it
        result = super()._check_access(operation)
        if not result or result[0]._name == self._name:
            return result
        denied = self.sudo().filtered(lambda line: line.ticket_id.id in result[0].ids)
        return self.browse(denied.ids), result[1]

    # On the working hours of the team the ticket is in now, see _compute_deadline.
    hours = fields.Float(compute="_compute_pan_hours")

    @api.depends("sla_id")
    def _compute_sla_data(self):
        result = super()._compute_sla_data()
        for record in self:
            record.hours += record.sla_id.pan_minutes / 60
        return result

    @api.depends(
        "sla_id.days",
        "sla_id.hours",
        "sla_id.pan_minutes",
        "ticket_id.team_id.resource_calendar_id",
    )
    def _compute_pan_hours(self):
        for record in self:
            if record.state in ("accomplished", "expired") and record.hours:
                continue  # what it was judged by
            sla = record.sla_id
            day = record.ticket_id.team_id.resource_calendar_id.hours_per_day
            record.hours = sla.hours + sla.pan_minutes / 60 + day * sla.days

    # Working hours without any hour in them give no deadline. OCA compares it all
    # the same, and then no ticket of the team opens and no mail becomes one.

    # The same without working hours: the ticket has no team, or its team has none.

    @api.depends(
        "hours",
        "consumed_time",
        "ticket_id.team_id.resource_calendar_id",
        "last_state_date",
        "state",
    )
    def _compute_deadline(self):
        timed = self.filtered(lambda line: line.ticket_id.team_id.resource_calendar_id)
        for line in self - timed:
            settled = line.state in ("accomplished", "expired")
            line.deadline = settled and line.deadline
        return super(HelpdeskTicketSla, timed)._compute_deadline()

    @api.depends("state", "deadline")
    def _compute_expired(self):
        timeless = self.filtered(lambda line: not line.deadline)
        for line in timeless:
            line.expired = line.state == "expired"
        return super(HelpdeskTicketSla, self - timeless)._compute_expired()

    @api.depends("state", "deadline")
    def _compute_color(self):
        timeless = self.filtered(lambda line: not line.deadline)
        timeless.color = 0
        return super(HelpdeskTicketSla, self - timeless)._compute_color()

    def _stage_recompute(self):
        """Also when the same change took the ticket out of the user's sight."""
        self = self.sudo()
        stage = self.ticket_id.stage_id
        result = None
        if self.ticket_id.team_id.resource_calendar_id:
            result = super()._stage_recompute()
        elif self.state != "expired":
            if stage in self.sla_id.ignore_stage_ids:
                self.state = "on_hold"
            elif stage.sequence >= self.expected_stage_id.sequence:
                self.state = "accomplished"
            else:
                self.state = "in_progress"
            self.last_state_date = fields.Datetime.now()
        if stage.sequence < self.expected_stage_id.sequence:
            self.pan_reached_date = False
        elif not self.pan_reached_date and stage not in self.sla_id.ignore_stage_ids:
            self.pan_reached_date = fields.Datetime.now()
        return result

    @api.depends(
        "deadline",
        "hours",
        "consumed_time",
        "last_state_date",
        "sla_id.pan_warning_percent",
    )
    def _compute_pan_warning_date(self):
        """The moment the given share of the SLA's working hours is used up.

        Counted on the team's working hours, the same clock OCA uses for the
        deadline, so a warning never lands in a weekend.
        """
        for record in self:
            percent = record.sla_id.pan_warning_percent
            start = record.last_state_date or record.ticket_id.create_date
            calendar = record.ticket_id.team_id.resource_calendar_id
            if not (percent and start and record.deadline and calendar):
                record.pan_warning_date = False
                continue
            left = record.hours * percent / 100 - record.consumed_time
            record.pan_warning_date = (
                calendar.plan_hours(left, start, compute_leaves=True)
                if left > 0
                else start
            )

    def _pan_status(self, now):
        """breached / at_risk / ok / done for one ticket SLA at ``now``."""
        self.ensure_one()
        if self.state == "expired" or (
            self.state == "in_progress" and self.deadline and self.deadline < now
        ):
            return "breached"
        if self.state != "in_progress":
            return "on_hold" if self.state == "on_hold" else "done"
        if self.pan_warning_date and self.pan_warning_date <= now:
            return "at_risk"
        return "ok"

    @api.model
    def _cron_pan_sla_check(self):
        """Mark breaches and send warnings. Runs every few minutes.

        Also on a ticket nobody touches, and once per SLA.
        """
        now = fields.Datetime.now()
        breached = self.search(
            [
                ("state", "=", "in_progress"),
                ("deadline", "<", now),
                ("ticket_id.active", "=", True),
            ]
        )
        for record in breached:
            record.state = "expired"
        to_notify = self.search(
            [
                ("state", "=", "expired"),
                ("pan_breach_notified", "=", False),
                ("ticket_id.active", "=", True),
            ]
        )
        for record in to_notify:
            record = record.with_context(lang=record.ticket_id._pan_reader_lang())
            record._pan_notify(
                record.env._("SLA breached: %s", record.sla_id.name),
                record.env._(
                    "The deadline of %(sla)s was %(deadline)s.",
                    sla=record.sla_id.name,
                    deadline=record._pan_deadline_text(),
                ),
            )
            record.pan_breach_notified = True
        at_risk = self.search(
            [
                ("state", "=", "in_progress"),
                ("pan_warned", "=", False),
                ("pan_warning_date", "<=", now),
                ("deadline", ">=", now),
                ("ticket_id.active", "=", True),
            ]
        )
        for record in at_risk:
            record = record.with_context(lang=record.ticket_id._pan_reader_lang())
            record._pan_notify(
                record.env._("SLA at risk: %s", record.sla_id.name),
                record.env._(
                    "%(sla)s is due %(deadline)s.",
                    sla=record.sla_id.name,
                    deadline=record._pan_deadline_text(),
                ),
            )
            record.pan_warned = True

    def _pan_used_hours(self, now):
        """The working hours on the clock of this line."""
        self.ensure_one()
        used = self.consumed_time
        calendar = self.ticket_id.team_id.resource_calendar_id
        if self.state == "in_progress" and self.last_state_date and calendar:
            used += calendar.get_work_hours_count(
                self.last_state_date, now, compute_leaves=True
            )
        return used

    def _pan_take_over(self, others):
        """The clock of the tickets merged into this one: late stays late, and who
        waited longest does not start again."""
        now = fields.Datetime.now()
        for line in self:
            same = others.filtered(
                lambda o, line=line: o.expected_stage_id == line.expected_stage_id
            )
            late = same.filtered(lambda o: o._pan_status(now) == "breached")
            if late:
                if line.state != "expired":
                    deadlines = [d for d in late.mapped("deadline") if d]
                    line.write(
                        {
                            "state": "expired",
                            "deadline": min(deadlines, default=line.deadline),
                            "pan_reached_date": line.pan_reached_date
                            or max(
                                filter(None, late.mapped("pan_reached_date")),
                                default=False,
                            ),
                            "pan_warned": True,
                            "pan_breach_notified": any(
                                late.mapped("pan_breach_notified")
                            ),
                        }
                    )
                continue
            running = same.filtered(
                lambda o: o.state in ("in_progress", "on_hold")
            ).sorted(lambda o: o._pan_used_hours(now), reverse=True)[:1]
            if (
                line.state == "in_progress"
                and running
                and running._pan_used_hours(now) > line._pan_used_hours(now)
            ):
                values = {"consumed_time": running.consumed_time}
                if running.state == "in_progress":
                    values["last_state_date"] = running.last_state_date
                else:
                    values["last_state_date"] = now
                line.write({**values, "pan_warned": running.pan_warned})

    def _pan_deadline_text(self):
        """The deadline as the people on the ticket read it, not in UTC."""
        ticket = self.ticket_id
        tz = (
            ticket.user_id.tz
            or ticket.team_id.user_id.tz
            or ticket.team_id.resource_calendar_id.tz
        )
        return format_datetime(self.env, self.deadline, tz=tz, dt_format="short")

    def _pan_notify(self, summary, note):
        """A note on the ticket, and while it is open an activity for who must act."""
        self.ensure_one()
        ticket = self.ticket_id
        ticket.message_post(
            body=Markup("<p><strong>%s</strong></p><p>%s</p>") % (summary, note),
            subtype_xmlid="mail.mt_note",
        )
        user = ticket._pan_who_acts()
        if user and not ticket.closed:
            ticket.activity_schedule(
                "mail.mail_activity_data_todo",
                date_deadline=fields.Date.context_today(ticket),
                summary=summary,
                user_id=user.id,
            )
