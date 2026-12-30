# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import api, fields, models
from odoo.fields import Domain


class HelpdeskTicket(models.Model):
    _inherit = "helpdesk.ticket"

    pan_web_key = fields.Char(
        string="Fingerprint of the website form",
        copy=False,
        readonly=True,
        index="btree_not_null",
        groups="base.group_system",
        help="The same form sent twice in a few minutes is one ticket.",
    )
    pan_web_sender = fields.Char(
        string="Fingerprint of the sender",
        copy=False,
        readonly=True,
        index="btree_not_null",
        groups="base.group_system",
        help="Who sends too many forms in a short time has to wait.",
    )

    @api.model
    def _detect_loop_sender_domain(self, email_from_normalized):
        """Anybody can type a customer's address in the form. That does not stop the
        customer's own mail."""
        domain = super()._detect_loop_sender_domain(email_from_normalized)
        return domain and Domain(domain) & Domain("pan_web_key", "=", False)
