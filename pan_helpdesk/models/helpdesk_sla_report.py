# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import fields, models
from odoo.tools import SQL


class HelpdeskSlaReport(models.Model):
    """OCA's report has a line per SLA of a ticket: here with the SLA itself, its
    deadline, how long it took, and the numbers of the ticket."""

    _inherit = "helpdesk.sla.report"
    _order = "deadline desc, id desc"
    _depends = {
        "helpdesk.ticket.sla": [
            "ticket_id",
            "sla_id",
            "state",
            "deadline",
            "pan_reached_date",
            "pan_reached_hours",
        ],
        "pan.helpdesk.ticket.report": [],
    }

    name = fields.Char(string="Title")
    date = fields.Datetime(string="Created on")
    state = fields.Selection(
        selection_add=[
            ("expired", "Failed"),
            ("on_going", "In progress"),
            ("accomplished", "Reached"),
        ],
    )
    # OCA's is a related field on the ticket: a line without it for who sees no contact.
    partner_id = fields.Many2one(related=None, string="Customer")
    sla_id = fields.Many2one("helpdesk.sla", string="SLA policy", readonly=True)
    deadline = fields.Datetime(string="SLA deadline", readonly=True)
    reached_date = fields.Datetime(string="Reached on", readonly=True)
    number = fields.Char(string="Ticket number", readonly=True)
    company_id = fields.Many2one("res.company", readonly=True)
    stage_id = fields.Many2one("helpdesk.ticket.stage", readonly=True)
    user_id = fields.Many2one("res.users", string="Assigned user", readonly=True)
    commercial_partner_id = fields.Many2one(
        "res.partner", string="Customer company", readonly=True
    )
    category_id = fields.Many2one("helpdesk.ticket.category", readonly=True)
    priority = fields.Selection(
        lambda self: self.env["helpdesk.ticket"]._fields["priority"].selection,
        readonly=True,
    )
    failed = fields.Integer(string="Number of SLAs Failed", readonly=True)
    reached_hours = fields.Float(
        string="Working Hours to Reach SLA",
        readonly=True,
        aggregator="avg",
        help="Working hours from the ticket's start until the SLA was reached, in "
        "time or late.",
    )
    first_response_hours = fields.Float(
        string="Hours to First Response", readonly=True, aggregator="avg"
    )
    respond_hours = fields.Float(
        string="Average Hours to Respond", readonly=True, aggregator="avg"
    )
    assign_hours = fields.Float(
        string="Working Hours to Assign", readonly=True, aggregator="avg"
    )
    close_hours = fields.Float(
        string="Working Hours to Close", readonly=True, aggregator="avg"
    )
    open_hours = fields.Float(string="Hours Open", readonly=True, aggregator="avg")
    rating = fields.Float(string="Rating (1-5)", readonly=True, aggregator="avg")

    def _select_sla(self):
        """Odoo's clock is in UTC. NOW() compares with the time zone of the database
        server, so a deadline was missed hours too early or too late."""
        now = fields.Datetime.to_string(fields.Datetime.now())
        return super()._select_sla().replace("NOW()", f"'{now}'::timestamp")

    @property
    def _table_query(self):
        return SQL(
            """SELECT line.*,
                      sla.sla_id,
                      sla.deadline,
                      sla.pan_reached_date AS reached_date,
                      CASE WHEN sla.pan_reached_date IS NOT NULL
                           THEN sla.pan_reached_hours
                      END AS reached_hours,
                      (line.state = 'expired')::int AS failed,
                      ticket.number,
                      ticket.company_id,
                      ticket.stage_id,
                      ticket.user_id,
                      ticket.partner_id,
                      ticket.commercial_partner_id,
                      ticket.category_id,
                      ticket.priority,
                      ticket.first_response_hours,
                      ticket.respond_hours,
                      ticket.assign_hours,
                      ticket.close_hours,
                      ticket.open_hours,
                      ticket.rating
                 FROM (%s) line
                 JOIN helpdesk_ticket_sla sla ON sla.id = line.id
                 JOIN (%s) ticket ON ticket.id = line.ticket_id""",
            SQL(super()._table_query),
            self.env["pan.helpdesk.ticket.report"]._table_query,
        )

    def action_open_ticket(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "res_model": "helpdesk.ticket",
            "res_id": self.ticket_id.id,
            "views": [(False, "form")],
        }
