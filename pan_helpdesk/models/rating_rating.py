# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import api, models
from odoo.exceptions import AccessError
from odoo.fields import Domain

TICKET = "helpdesk.ticket"


class RatingRating(models.Model):
    """What a customer said about a ticket is for who may read the ticket."""

    _inherit = "rating.rating"

    def _pan_tickets(self, domain):
        """The tickets whose ratings the user may read: none without helpdesk rights,
        not even as a follower."""
        if not self.env.user.has_group("helpdesk_mgmt.group_helpdesk_user_own"):
            domain = Domain.FALSE
        return self.env[TICKET].with_context(active_test=False)._search(domain)

    @api.model
    def _search(self, domain, *args, bypass_access=False, **kwargs):
        if not (self.env.su or bypass_access):
            domain = Domain(domain) & (
                Domain("res_model", "!=", TICKET)
                | Domain("res_id", "in", self._pan_tickets(Domain.TRUE))
            )
        return super()._search(domain, *args, bypass_access=bypass_access, **kwargs)

    def _check_access(self, operation):
        result = super()._check_access(operation)
        if self.env.su or not self.ids:
            return result
        denied = result[0] if result else self.browse()
        rest = (self - denied).sudo().filtered(lambda r: r.res_model == TICKET)
        seen = rest and self._pan_tickets([("id", "in", rest.mapped("res_id"))])
        unseen = rest.filtered(lambda r: r.res_id not in seen.get_result_ids())
        if not unseen:
            return result
        return denied | self.browse(unseen.ids), lambda: AccessError(
            self.env._("This rating is of a ticket you cannot open.")
        )
