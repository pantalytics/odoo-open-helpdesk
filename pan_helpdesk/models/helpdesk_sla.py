# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import fields, models


class HelpdeskSla(models.Model):
    _inherit = "helpdesk.sla"

    # A new SLA of no time at all is breached by every ticket that comes in.
    hours = fields.Integer(default=8)
    # Without its stage it would count as met on every ticket.
    stage_id = fields.Many2one(ondelete="restrict")
    pan_warning_percent = fields.Integer(
        string="Warn at (%)",
        default=80,
        help="When this share of the time to the deadline has passed, the "
        "ticket shows as at risk and its assignee gets an activity. "
        "0 turns the warning off.",
    )

    pan_minutes = fields.Integer(
        string="Minutes",
        default=0,
        help="Working minutes on top of the days and hours of this SLA.",
    )

    _pan_minutes_range = models.Constraint(
        "CHECK(pan_minutes >= 0 AND pan_minutes < 60)",
        "The minutes of an SLA must be between 0 and 59.",
    )
    _pan_warning_percent_range = models.Constraint(
        "CHECK(pan_warning_percent >= 0 AND pan_warning_percent < 100)",
        "The warning share must be between 0 and 99.",
    )
