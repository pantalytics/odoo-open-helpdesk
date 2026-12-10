# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import fields, models


class HelpdeskSla(models.Model):
    _inherit = "helpdesk.sla"

    pan_warning_percent = fields.Integer(
        string="Warn at (%)",
        default=80,
        help="When this share of the time to the deadline has passed, the "
        "ticket shows as at risk and its assignee gets an activity. "
        "0 turns the warning off.",
    )

    _pan_warning_percent_range = models.Constraint(
        "CHECK(pan_warning_percent >= 0 AND pan_warning_percent < 100)",
        "The warning share must be between 0 and 99.",
    )
