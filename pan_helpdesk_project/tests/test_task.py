# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo.addons.pan_helpdesk.tests.common import HelpdeskCase
from odoo.exceptions import AccessError, UserError
from odoo.tests.common import new_test_user, tagged


@tagged("post_install", "-at_install")
class TestTask(HelpdeskCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        own = "helpdesk_mgmt.group_helpdesk_user_own"
        cls.olly = new_test_user(cls.env, "pan-olly", groups=own)
        cls.paul = new_test_user(
            cls.env, "pan-paul", groups=f"{own},project.group_project_user"
        )
        cls.team.user_ids = cls.olly + cls.paul
        cls.project = cls.env["project.project"].create(
            {"name": "Repairs", "privacy_visibility": "employees"}
        )
        cls.hidden = cls.env["project.project"].create(
            {"name": "Secret", "privacy_visibility": "followers"}
        )
        cls.ticket = cls.env["helpdesk.ticket"].create(
            {
                "name": "Printer on fire",
                "description": "<p>It is on fire.</p>",
                "partner_id": cls.customer.id,
                "team_id": cls.team.id,
                "user_id": cls.paul.id,
            }
        )

    def wizard(self, user=None, **values):
        Wizard = self.env["pan.helpdesk.create.task"].with_user(user or self.paul)
        return Wizard.with_context(
            active_id=self.ticket.id, active_model="helpdesk.ticket"
        ).create(values)

    def test_task_from_a_ticket(self):
        self.team.default_project_id = self.project
        action = self.wizard().action_create_view_task()
        task = self.ticket.task_id
        self.assertEqual(action["res_id"], task.id)
        self.assertEqual(task.name, "Printer on fire")
        self.assertEqual(task.project_id, self.project)
        self.assertEqual(task.partner_id, self.customer)
        self.assertIn("on fire", task.description)
        self.assertEqual(self.ticket.project_id, self.project)
        bodies = " ".join(task.message_ids.mapped("body"))
        self.assertIn(self.ticket.number, bodies)
        bodies = " ".join(self.ticket.message_ids.mapped("body"))
        self.assertIn(f'data-oe-id="{task.id}"', bodies)
        with self.assertRaises(UserError):
            self.wizard().action_create_task()

    def test_merge_takes_the_task_along(self):
        self.team.default_project_id = self.project
        self.wizard().action_create_task()
        task = self.ticket.task_id
        kept = self.ticket.copy()
        kept.project_id = False
        self.assertFalse(kept.task_id)
        tickets = kept | self.ticket
        self.env["helpdesk.ticket.merge"].with_context(active_ids=tickets.ids).create(
            {"ticket_ids": [(6, 0, tickets.ids)], "dst_ticket_id": kept.id}
        ).merge_tickets()
        self.assertEqual(kept.task_id, task)
        self.assertEqual(kept.project_id, self.project)

    def test_project_the_agent_does_not_see(self):
        self.team.default_project_id = self.hidden
        with self.assertRaises(AccessError):
            self.wizard(project_id=self.hidden.id).action_create_task()

    def test_window_does_not_give_the_title_away(self):
        emma = new_test_user(self.env, "pan-emma", groups="base.group_user")
        self.env.invalidate_all()
        with self.assertRaises(AccessError):
            self.env["pan.helpdesk.create.task"].with_user(emma).with_context(
                active_id=self.ticket.id, active_model="helpdesk.ticket"
            ).default_get(["name"])

    def test_private_ticket_is_a_number_on_the_task(self):
        self.team.pan_private = True
        self.wizard(project_id=self.project.id).action_create_task()
        task = self.ticket.task_id
        made = self.env["helpdesk.ticket"].create(
            {"name": "Dismissal", "team_id": self.team.id, "task_id": task.id}
        )
        bodies = " ".join(task.message_ids.mapped("body"))
        self.assertIn(self.ticket.number, bodies)
        self.assertIn(made.number, bodies)
        self.assertNotIn("Printer on fire", bodies)
        self.assertNotIn("Dismissal", bodies)

    def test_not_without_the_rights(self):
        with self.assertRaises(AccessError):
            self.wizard(self.olly, project_id=self.project.id)
        theirs = self.ticket.copy({"user_id": self.olly.id})
        self.assertFalse(theirs.with_user(self.paul).has_access("write"))
        wizard = self.wizard(project_id=self.project.id)
        wizard.sudo().ticket_id = theirs
        with self.assertRaises(AccessError):
            wizard.action_create_task()

    def test_ticket_from_a_task(self):
        task = self.env["project.task"].create(
            {
                "name": "Install printer",
                "project_id": self.project.id,
                "partner_id": self.customer.id,
                "description": "<p>Internal</p>",
            }
        )
        Ticket = self.env["helpdesk.ticket"].with_user(self.paul)
        ticket = Ticket.with_context(default_task_id=task.id).create(
            {"team_id": self.team.id}
        )
        self.assertEqual(ticket.name, "Install printer")
        self.assertEqual(ticket.partner_id, self.customer)
        self.assertEqual(ticket.project_id, self.project)
        self.assertEqual(ticket.task_id, task)
        self.assertFalse(ticket.description)  # the customer reads that one
        self.assertIn(ticket.number, task.message_ids[:1].body)

    def test_a_task_out_of_sight_gives_nothing_away(self):
        task = self.env["project.task"].create(
            {"name": "Secret task", "project_id": self.hidden.id}
        )
        for user in (self.paul, self.olly):
            Ticket = self.env["helpdesk.ticket"].with_user(user)
            defaults = Ticket.with_context(default_task_id=task.id).default_get(
                ["name", "partner_id", "project_id"]
            )
            self.assertNotIn("name", defaults)

    def test_customer_does_not_read_our_projects(self):
        kim = new_test_user(self.env, "pan-kim", groups="base.group_portal")
        self.ticket.write(
            {"partner_id": kim.partner_id.id, "project_id": self.project.id}
        )
        self.assertTrue(self.ticket.with_user(kim).read(["name"]))
        for name in ("project_id", "task_id", "milestone_id"):
            with self.assertRaises(AccessError):
                self.ticket.with_user(kim).read([name])

    def test_agent_without_project_rights_works_on_the_ticket(self):
        self.ticket.user_id = self.olly
        self.ticket.project_id = self.hidden
        ticket = self.ticket.with_user(self.olly)
        view = self.env.ref("helpdesk_mgmt.ticket_view_form")
        arch = ticket.get_view(view.id, "form")["arch"]
        self.assertNotIn("Create Task", arch)
        ticket.web_save({"name": "Printer"}, {"project_id": {}, "name": {}})
        self.assertEqual(ticket.name, "Printer")
