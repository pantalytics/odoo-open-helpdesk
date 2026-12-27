# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo.addons.pan_helpdesk.tests.common import HelpdeskCase
from odoo.tests import HttpCase


class WebsiteCase(HelpdeskCase, HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env["helpdesk.ticket.team"].search([]).is_published = False
        cls.team.write({"is_published": True, "website_id": False})
        cls.hidden_team = cls.env["helpdesk.ticket.team"].create({"name": "Internal"})

    def setUp(self):
        super().setUp()
        self.start = self.env["helpdesk.ticket"].search([], order="id desc", limit=1).id

    def send(self, files=None, **values):
        """What the form on the page sends."""
        data = {
            "partner_name": "Vera Visitor",
            "partner_email": "vera@visitor.example.com",
            "name": "Printer on fire",
            "description": "It is <b>on fire</b>.\nReally.",
            "team_id": str(self.team.id),
        }
        data.update(values)
        data = {name: value for name, value in data.items() if value is not None}
        response = self.url_open(
            "/website/form/helpdesk.ticket", data=data, files=files or {"x": ""}
        )
        self.assertEqual(response.status_code, 200)
        return response.json()

    def tickets(self):
        return self.env["helpdesk.ticket"].search([("id", ">", self.start or 0)])
