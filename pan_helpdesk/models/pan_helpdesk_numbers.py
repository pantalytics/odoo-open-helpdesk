# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from datetime import datetime, time, timedelta

from pytz import timezone, utc

from odoo import api, fields, models

TARGETS = ["pan_target_closed", "pan_target_sla", "pan_target_rating"]
WHO = "helpdesk_mgmt.group_helpdesk_user_own,base.group_erp_manager"


class ResUsers(models.Model):
    """What a helpdesk user wants to reach, and how far they are."""

    _inherit = "res.users"

    pan_target_closed = fields.Integer(
        string="Tickets closed per day", prefetch=False, groups=WHO
    )
    pan_target_sla = fields.Integer(
        string="SLA success rate (%)", prefetch=False, groups=WHO
    )
    pan_target_rating = fields.Float(
        string="Average rating (1-5)", digits=(2, 1), prefetch=False, groups=WHO
    )

    _pan_targets_range = models.Constraint(
        "CHECK(pan_target_closed >= 0 AND pan_target_sla BETWEEN 0 AND 100 "
        "AND pan_target_rating BETWEEN 0 AND 5)",
        "A target is not below zero, at most 100 for the SLA success rate and at "
        "most 5 for the rating.",
    )

    @property
    def SELF_READABLE_FIELDS(self):
        return super().SELF_READABLE_FIELDS + TARGETS

    @property
    def SELF_WRITEABLE_FIELDS(self):
        return super().SELF_WRITEABLE_FIELDS + TARGETS

    @api.model
    def pan_helpdesk_numbers(self):
        """The user's own results of today and of the last 7 days, today included,
        each with the domain of the tickets behind it. False without helpdesk rights."""
        user = self.env.user
        if not user.has_group("helpdesk_mgmt.group_helpdesk_user_own"):
            return False
        tz = timezone(self.env.context.get("tz") or user.tz or "UTC")
        today = utc.localize(fields.Datetime.now()).astimezone(tz).date()
        periods = []
        for name, label, days in (
            ("today", self.env._("Today"), 1),
            ("week", self.env._("Last 7 days"), 7),
        ):
            first = today - timedelta(days=days - 1)
            since = tz.localize(datetime.combine(first, time())).astimezone(utc)
            since = fields.Datetime.to_string(since.replace(tzinfo=None))
            workdays = days if days == 1 else self._pan_workdays(first, today, tz)
            periods.append(
                {"name": name, "label": label, **self._pan_numbers(since, workdays)}
            )
        return {
            "periods": periods,
            "list_view": self.env.ref("pan_helpdesk.ticket_queue_list").id,
        }

    def _pan_workdays(self, first, last, tz):
        """How many days a daily target counts for: those the company works."""
        calendar = self.env.company.sudo().resource_calendar_id
        if not calendar:
            return (last - first).days + 1
        start = tz.localize(datetime.combine(first, time()))
        stop = tz.localize(datetime.combine(last, time.max))
        work = calendar._work_intervals_batch(start, stop)[False]
        return len({begin.astimezone(tz).date() for begin, _end, _day in work})

    def _pan_numbers(self, since, workdays):
        Ticket = self.env["helpdesk.ticket"]
        mine = self.env.user.sudo()
        closed = [
            ("user_id", "=", mine.id),
            ("closed", "=", True),
            ("closed_date", ">=", since),
        ]
        with_sla = [*closed, ("ticket_sla_ids", "!=", False)]
        judged = Ticket.search_count(with_sla)
        late = judged and Ticket.search_count(
            [*with_sla, ("pan_sla_status", "=", "breached")]
        )
        rated = [
            ("rated_partner_id", "=", mine.partner_id.id),
            ("consumed", "=", True),
            ("rating", ">=", 1),
            ("rated_on", ">=", since),
        ]
        [(rating, ratings)] = self.env["rating.rating"]._read_group(
            [("res_model", "=", Ticket._name), *rated],
            aggregates=["rating:avg", "__count"],
        )
        return {
            "closed": {
                "value": Ticket.search_count(closed),
                "target": mine.pan_target_closed * workdays,
                "domain": closed,
            },
            "sla": {
                "value": round(100 * (judged - late) / judged) if judged else None,
                "target": mine.pan_target_sla,
                "domain": with_sla,
            },
            "rating": {
                "value": round(rating, 1) if ratings else None,
                "target": mine.pan_target_rating,
                "domain": [("rating_ids", "any", rated)],
            },
        }
