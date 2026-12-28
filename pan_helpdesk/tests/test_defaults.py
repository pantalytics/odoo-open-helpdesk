# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from datetime import timedelta

from odoo import fields
from odoo.addons.pan_helpdesk.hooks import give_address, post_init_hook, uninstall_hook
from odoo.modules.migration import load_script
from odoo.tests.common import TransactionCase, tagged
from odoo.tools import convert_file
from odoo.tools.misc import file_path

from .common import support_team


@tagged("post_install", "-at_install")
class TestDefaults(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        support_team(cls.env)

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

    def test_settings_say_why_there_is_no_support_team(self):
        Settings = self.env["res.config.settings"]
        self.assertFalse(Settings.create({}).pan_no_first_setup)
        for name in ("sla_low_response", "team_support"):  # one left is a setup
            self.assertFalse(Settings.create({}).pan_no_first_setup, name)
            self.env["ir.model.data"].search(
                [("module", "=", "pan_helpdesk"), ("model", "like", "helpdesk.")]
                + ([("name", "=", name)] if name == "sla_low_response" else [])
            ).unlink()
        self.assertTrue(Settings.create({}).pan_no_first_setup)
        self.assertIn("pan_no_first_setup", Settings.get_view()["arch"])

    def test_upgrade_shows_customers_no_more_than_they_should(self):
        """A team that was not in the portal's form starts hidden, and says so. After
        1.3.0 the choice was somebody's own."""
        Team = self.env["helpdesk.ticket.team"]
        teams = Team.create(
            [{"name": "Seen"}, {"name": "Ours", "show_in_portal": False}]
        )
        self.env.flush_all()
        folder = "pan_helpdesk/migrations/19.0.1.4.0"
        for version, visible in (("19.0.1.3.0", True), ("19.0.1.2.0", False)):
            for stage in ("pre", "post"):
                path = file_path(f"{folder}/{stage}-migrate.py")
                load_script(path, f"pan_{stage}").migrate(self.env.cr, version)
            self.env.invalidate_all()
            self.assertEqual(teams.mapped("pan_portal_visible"), [True, visible])
        self.assertIn("Customers see its tickets", teams[1].message_ids[0].body)
        self.assertNotIn("Customers see", str(teams[0].message_ids.mapped("body")))

    def test_queue_is_the_first_screen(self):
        root = self.env.ref("helpdesk_mgmt.helpdesk_ticket_main_menu")
        first = root.child_id.sorted("sequence")[0]
        self.assertEqual(first, self.env.ref("pan_helpdesk.menu_ticket_queue"))

    def test_merge_is_there(self):
        """Merging tickets comes with helpdesk_mgmt_merge."""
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

    def test_upgrade_after_somebody_deleted_it_all(self):
        """An upgrade needs none of it, and brings none of it back."""
        ours = [("module", "=", "pan_helpdesk"), ("noupdate", "=", True)]
        gone = {}
        for data in self.env["ir.model.data"].search(ours):
            gone.setdefault(data.model, []).append(data.res_id)
        self.assertEqual(len(gone["helpdesk.sla"]), 8)
        order = ["helpdesk.sla", "helpdesk.ticket.team"]
        for model in sorted(gone, key=lambda m: order.index(m) if m in order else 9):
            self.env[model].browse(gone[model]).unlink()
        stages = self.env["helpdesk.ticket.stage"].search([])
        # Also what demo data made, whose hours would keep the ticket.
        tickets = self.env["helpdesk.ticket"].with_context(active_test=False).search([])
        if "timesheet_ids" in tickets:
            tickets.timesheet_ids.unlink()
        for model in ("helpdesk.ticket", "helpdesk.sla", "helpdesk.ticket.team"):
            self.env[model].with_context(active_test=False).search([]).unlink()
        stages.unlink()
        for name in ("data", "cron"):
            path = f"data/pan_helpdesk_{name}.xml"
            convert_file(self.env, "pan_helpdesk", path, {}, mode="update")
        self.assertFalse(self.env["ir.model.data"].search(ours))
        self.assertFalse(self.env["helpdesk.sla"].search([]))
        # And a first install where the stages were deleted: a team, no SLAs.
        post_init_hook(self.env)
        self.assertEqual(self.env["helpdesk.ticket.team"].search([]).name, "Support")
        self.assertFalse(self.env["helpdesk.sla"].search([]))

    def test_address_that_is_taken(self):
        """Then the team starts without one, and the install goes on."""
        support = self.env.ref("pan_helpdesk.team_support")
        self.assertEqual(support.alias_name, "support")
        team = self.env["helpdesk.ticket.team"].create({"name": "Second"})
        give_address(team, "support")
        self.assertFalse(team.alias_name)
        self.env["mail.alias.domain"].create(
            {"name": "help.example.com", "catchall_alias": "care"}
        )
        self.env.company.alias_domain_id = self.env["mail.alias.domain"].search(
            [("name", "=", "help.example.com")]
        )
        team.alias_id.alias_domain_id = self.env.company.alias_domain_id
        give_address(team, "care")
        self.assertFalse(team.alias_name)
        give_address(team, "second")
        self.assertEqual(team.alias_name, "second")

    def test_install_over_a_helpdesk_in_use(self):
        """What was late before is no news, and nothing is set up beside it."""
        team = self.env.ref("pan_helpdesk.team_support")
        ticket = self.env["helpdesk.ticket"].create(
            {"name": "Old", "description": "<p>x</p>", "team_id": team.id}
        )
        now = fields.Datetime.now()
        late, soon = ticket.ticket_sla_ids.sorted("hours")
        late.deadline = now - timedelta(days=3)
        soon.write({"deadline": now + timedelta(hours=1), "pan_warning_date": now})
        self.env.flush_all()
        said = len(ticket.message_ids)
        teams = self.env["helpdesk.ticket.team"].search_count([])
        post_init_hook(self.env)
        self.env["helpdesk.ticket.sla"]._cron_pan_sla_check()
        self.assertEqual(late.state, "expired")
        self.assertEqual(len(ticket.message_ids), said)
        self.assertFalse(ticket.activity_ids)
        self.assertEqual(self.env["helpdesk.ticket.team"].search_count([]), teams)

    def test_uninstall_leaves_the_team(self):
        """Odoo deletes what a module's xml ids point at, so also the team that has
        the company's address and tickets by then."""
        team = self.env.ref("pan_helpdesk.team_support")
        slas = self.env["helpdesk.sla"].search([("team_ids", "in", team.ids)])
        uninstall_hook(self.env)
        data = self.env["ir.model.data"].search([("module", "=", "pan_helpdesk")])
        kept = {(d.model, d.res_id) for d in data}
        for record in (*team, *team.alias_id, *slas):
            self.assertNotIn((record._name, record.id), kept)
