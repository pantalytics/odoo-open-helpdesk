# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from contextlib import contextmanager

from odoo import Command
from odoo.addons.pan_helpdesk.hooks import first_setup
from odoo.tests import freeze_time
from odoo.tests.common import TransactionCase


def support_team(env):
    """The team of a new installation. A helpdesk that was in use before this module, such as OCA's demo data, gets
    none: then the installation's own setup makes it now."""
    team = env.ref("pan_helpdesk.team_support", raise_if_not_found=False)
    if not team:
        first_setup(env)
        team = env.ref("pan_helpdesk.team_support")
    return team


class HelpdeskCase(TransactionCase):
    """The installed defaults, on a clock the tests control.

    The Support team keeps its SLAs; its working hours become Monday to
    Friday, 8:00 to 17:00 UTC without a lunch break, so a deadline can be
    worked out by hand.
    """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.team = support_team(cls.env)
        cls.calendar = cls.env["resource.calendar"].create(
            {
                "name": "Office hours (test)",
                "tz": "UTC",
                "attendance_ids": [
                    Command.create(
                        {
                            "name": f"Day {day}",
                            "dayofweek": str(day),
                            "hour_from": 8,
                            "hour_to": 17,
                        }
                    )
                    for day in range(5)
                ],
            }
        )
        cls.team.resource_calendar_id = cls.calendar
        cls.agent = cls.env.ref("base.user_admin")
        cls.customer = cls.env["res.partner"].create(
            {"name": "Ada Customer", "email": "ada@customer.example.com"}
        )
        cls.stage_new = cls.env.ref("helpdesk_mgmt.helpdesk_ticket_stage_new")
        cls.stage_progress = cls.env.ref(
            "helpdesk_mgmt.helpdesk_ticket_stage_in_progress"
        )
        cls.stage_done = cls.env.ref("helpdesk_mgmt.helpdesk_ticket_stage_done")

    @contextmanager
    def at(self, when):
        """Run the block at ``when``: Python's clock and the transaction's."""
        with freeze_time(when):
            self.env.cr._now = None
            try:
                yield
            finally:
                self.env.cr._now = None

    def open_ticket(self, when, **values):
        with self.at(when):
            self.env.cr._now = when
            vals = {
                "name": "Printer on fire",
                "description": "<p>It is on fire.</p>",
                "partner_id": self.customer.id,
                "team_id": self.team.id,
            }
            vals.update(values)
            return self.env["helpdesk.ticket"].create(vals)
