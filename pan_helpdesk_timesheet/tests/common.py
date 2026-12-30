# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo.addons.pan_helpdesk.tests.common import HelpdeskCase
from odoo.tests.common import new_test_user


class TimeCase(HelpdeskCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        own = "helpdesk_mgmt.group_helpdesk_user_own"
        cls.olly = new_test_user(cls.env, "pan-olly", groups=own)
        cls.tim = new_test_user(
            cls.env, "pan-tim", groups=f"{own},hr_timesheet.group_hr_timesheet_user"
        )
        cls.env["hr.employee"].create({"name": "Tim", "user_id": cls.tim.id})
        cls.team.user_ids = cls.olly + cls.tim
        cls.team.write({"allow_timesheet": True, "pan_billable": True})
        cls.project = cls.team.default_project_id
        cls.prepaid, cls.postpaid = cls.env["product.product"].create(
            [
                {
                    "name": policy,
                    "type": "service",
                    "service_policy": policy,
                    "uom_id": cls.env.ref("uom.product_uom_hour").id,
                    "list_price": 90,
                }
                for policy in ("ordered_prepaid", "delivered_timesheet")
            ]
        )

    @classmethod
    def order(cls, hours=10, product=None, partner=None, confirm=True):
        order = cls.env["sale.order"].create(
            {
                "partner_id": (partner or cls.customer).id,
                "order_line": [
                    (
                        0,
                        0,
                        {
                            "product_id": (product or cls.prepaid).id,
                            "product_uom_qty": hours,
                        },
                    )
                ],
            }
        )
        if confirm:
            order.action_confirm()
        return order.order_line

    @classmethod
    def new_ticket(cls, **values):
        return cls.env["helpdesk.ticket"].create(
            {
                "name": "Printer on fire",
                "partner_id": cls.customer.id,
                "team_id": cls.team.id,
                "user_id": cls.tim.id,
                **values,
            }
        )

    def log(self, ticket, hours):
        return (
            self.env["account.analytic.line"]
            .with_user(self.tim)
            .create(
                {
                    "name": "Looked at it",
                    "ticket_id": ticket.id,
                    "project_id": ticket.project_id.id,
                    "unit_amount": hours,
                }
            )
        )
