# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import Command, api, fields, models
from odoo.exceptions import UserError
from odoo.tools import email_normalize


class HelpdeskTicketCreateLead(models.TransientModel):
    _inherit = "helpdesk.ticket.create.lead"

    pan_customer = fields.Selection(
        [
            ("create", "Create a new customer"),
            ("exist", "Link to an existing customer"),
            ("none", "Do not link to a customer"),
        ],
        string="Customer",
        default="none",
        required=True,
    )
    pan_partner_id = fields.Many2one(
        "res.partner",
        string="Existing customer",
        compute="_compute_pan_partner_id",
        store=True,
        readonly=False,
    )
    user_id = fields.Many2one(string="Salesperson")
    team_id = fields.Many2one(string="Sales Team")

    @api.model
    def default_get(self, fields):
        vals = super().default_get(fields)
        ticket = self.env["helpdesk.ticket"].browse(vals.get("ticket_id") or [])
        ticket = ticket.exists()
        if ticket and "pan_customer" in fields:
            partner = ticket.partner_id or self._pan_match(ticket)
            known = ticket.partner_name or email_normalize(ticket.partner_email)
            vals["pan_customer"] = "exist" if partner else "create" if known else "none"
            vals["pan_partner_id"] = partner.id
        if "user_id" in fields and self.env.user.has_group(
            "sales_team.group_sale_salesman"
        ):
            vals.setdefault("user_id", self.env.uid)
        return vals

    @api.model
    def _pan_match(self, ticket):
        email = email_normalize(ticket.partner_email)
        return (
            self.env["res.partner"].search(
                [
                    ("email_normalized", "=", email),
                    ("company_id", "in", [False, ticket.company_id.id]),
                ],
                limit=1,
            )
            if email
            else self.env["res.partner"]
        )

    @api.depends("pan_customer")
    def _compute_pan_partner_id(self):
        for wizard in self:
            if wizard.pan_customer != "exist":
                wizard.pan_partner_id = False

    def _prepare_vals(self):
        vals = super()._prepare_vals()
        if not self.env.context.get("pan_convert"):
            return vals
        ticket = self.ticket_id
        partner = self._pan_partner()
        lead = self.env.user.has_group("crm.group_use_lead")
        vals.update(
            partner_id=partner.id,
            user_id=self.user_id.id,
            type="lead" if lead else "opportunity",
            company_id=ticket.company_id.id,
        )
        if not partner:
            asks = ticket.partner_id
            vals.update(
                contact_name=ticket.partner_name or asks.name,
                email_from=ticket.partner_email or asks.email,
                phone=ticket.pan_partner_phone,
            )
        return vals

    def _pan_partner(self):
        """The customer of the lead. A ticket that had none gets the same one."""
        ticket = self.ticket_id
        partner = self.env["res.partner"]
        if self.pan_customer == "exist":
            partner = self.pan_partner_id
        elif self.pan_customer == "create":
            name = ticket.partner_name or ticket.partner_email
            if not name:
                raise UserError(
                    self.env._(
                        "The ticket has no name or email address to make a customer "
                        "from."
                    )
                )
            partner = partner.create(
                {
                    "name": name,
                    "email": ticket.partner_email,
                    "phone": ticket.pan_partner_phone,
                    "company_id": ticket.company_id.id,
                }
            )
        if partner and not ticket.partner_id:
            ticket.partner_id = partner
        return partner

    def pan_action_convert(self):
        """For every agent who may edit the ticket, also one without sales rights."""
        self.ensure_one()
        ticket = self.ticket_id
        ticket._pan_check_convert()
        if self.pan_customer == "exist":
            if not self.pan_partner_id:
                raise UserError(self.env._("Choose the customer to link to."))
            self.pan_partner_id.check_access("read")
        before = ticket.sudo().lead_ids
        wizard = self.sudo().with_context(pan_convert=True)
        wizard.action_helpdesk_ticket_to_lead()
        lead = wizard.ticket_id.lead_ids - before
        self._pan_own_files(lead)
        # OCA's line on the ticket has no Dutch, calls a lead an opportunity and
        # does not say who did it.
        wizard.ticket_id.message_ids[:1].write(
            {
                "body": self.env._(
                    "Converted to %(lead)s", lead=lead._get_html_link(title=lead.name)
                ),
                "author_id": self.env.user.partner_id.id,
                "email_from": self.env.user.email_formatted,
            }
        )
        lead._message_log(
            body=self.env._(
                "Made from ticket %(ticket)s",
                ticket=ticket._pan_number_link(),
            )
        )
        wizard.ticket_id.write({"pan_lead_id": lead.id, "active": False})
        lead = lead.with_env(self.env)
        if lead.has_access("read"):
            return lead.get_formview_action()
        queue = self.env["ir.actions.actions"]._for_xml_id(
            "pan_helpdesk.action_ticket_queue"
        )
        # The web client shows the HTML of an action it did not load itself as text.
        queue.pop("help", None)
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "type": "success",
                "message": self.env._("Converted to %(lead)s", lead=lead.sudo().name),
                "next": queue,
            },
        }

    def _pan_own_files(self, lead):
        """Who works on leads may not open the files of a ticket."""
        copies = {
            file: file.copy({"res_model": lead._name, "res_id": lead.id})
            for file in lead.message_ids.attachment_ids
        }
        for message in lead.message_ids.filtered("attachment_ids"):
            message.attachment_ids = [
                Command.set([copies[file].id for file in message.attachment_ids])
            ]
