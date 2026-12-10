# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestDefaults(TransactionCase):
    def test_install_gives_a_working_helpdesk(self):
        team = self.env.ref("pan_helpdesk.team_support")
        self.assertTrue(team.use_sla)
        self.assertEqual(team.alias_name, "support")
        self.assertTrue(team.resource_calendar_id, "SLAs need working hours")
        slas = self.env["helpdesk.sla"].search([("team_ids", "in", team.ids)])
        self.assertEqual(len(slas), 8, "a response and a resolution SLA per priority")
        self.assertTrue(all(s.pan_warning_percent == 80 for s in slas))
        new = self.env.ref("helpdesk_mgmt.helpdesk_ticket_stage_new")
        self.assertEqual(
            new.mail_template_id,
            self.env.ref("pan_helpdesk.mail_template_ticket_received"),
        )
        canned = self.env["mail.canned.response"].search(
            [("source", "in", ["thanks", "moreinfo", "followup", "solved"])]
        )
        self.assertEqual(len(canned), 4)
        self.assertTrue(all(c.is_shared for c in canned))

    def test_queue_is_the_first_screen(self):
        root = self.env.ref("helpdesk_mgmt.helpdesk_ticket_main_menu")
        first = root.child_id.sorted("sequence")[0]
        self.assertEqual(first, self.env.ref("pan_helpdesk.menu_ticket_queue"))

    def test_merge_is_there(self):
        """Merging tickets comes from OCA's helpdesk_mgmt_merge."""
        team = self.env.ref("pan_helpdesk.team_support")
        tickets = self.env["helpdesk.ticket"].create(
            [
                {"name": n, "description": "<p>x</p>", "team_id": team.id}
                for n in ("One", "Two")
            ]
        )
        wizard = (
            self.env["helpdesk.ticket.merge"]
            .with_context(active_model="helpdesk.ticket", active_ids=tickets.ids)
            .create({"dst_ticket_id": tickets[0].id})
        )
        wizard.merge_tickets()
        self.assertFalse(tickets[1].active)
