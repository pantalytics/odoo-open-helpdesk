# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from datetime import timedelta

from odoo import Command, fields
from odoo.addons.pan_helpdesk.tests.common import HelpdeskCase
from odoo.exceptions import AccessError, UserError
from odoo.tests import Form, new_test_user, tagged


@tagged("post_install", "-at_install")
class TestCoupon(HelpdeskCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        agent = "helpdesk_mgmt.group_helpdesk_user"
        # Odoo has no group of its own for who makes coupons: Sales and Point of
        # Sale each give the right to their managers.
        cls.givers = cls.env["res.groups"].create({"name": "Coupon givers"})
        cls.env["ir.model.access"].create(
            [
                {
                    "name": model,
                    "model_id": cls.env["ir.model"]._get(model).id,
                    "group_id": cls.givers.id,
                    "perm_read": True,
                    "perm_write": True,
                    "perm_create": True,
                    "perm_unlink": False,
                }
                for model in (
                    "loyalty.program",
                    "loyalty.reward",
                    "loyalty.rule",
                    "loyalty.mail",
                    "loyalty.card",
                    "loyalty.history",
                    "loyalty.generate.wizard",
                )
            ]
        )
        cls.giver = new_test_user(cls.env, "giver", agent, email="giver@example.com")
        cls.giver.group_ids |= cls.givers
        cls.clerk = new_test_user(cls.env, "clerk", agent)
        cls.env["loyalty.program"].search([]).active = False
        cls.program = cls._program("Sorry")
        cls.ticket = cls.env["helpdesk.ticket"].create(
            {
                "name": "Too late",
                "team_id": cls.team.id,
                "partner_id": cls.customer.id,
            }
        )

    @classmethod
    def _program(cls, name, **values):
        return (
            cls.env["loyalty.program"]
            .with_context(default_program_type="coupons")
            .create({"name": name, "program_type": "coupons", **values})
        )

    def _window(self, ticket=None):
        action = (ticket or self.ticket).with_user(self.giver).action_pan_coupon()
        return Form(
            self.env[action["res_model"]]
            .with_user(self.giver)
            .with_context(**action["context"])
        )

    def test_code_of_another_coupon(self):
        card = self.env["loyalty.card"].create({"program_id": self.program.id})
        Wizard = self.env["pan.helpdesk.coupon"].with_user(self.clerk)
        values = {"ticket_id": self.ticket.id, "program_id": self.program.id}
        with self.assertRaises(AccessError):
            Wizard.create({**values, "card_id": card.id})
        with self.assertRaises(AccessError):
            Wizard.create(values).card_id = card
        spec = {"code": {}, "card_id": {}}
        for user in (self.clerk, self.giver):
            Wizard = self.env["pan.helpdesk.coupon"].with_user(user)
            changed = Wizard.onchange({**values, "card_id": card.id}, ["card_id"], spec)
            self.assertNotIn(card.code, str(changed))
            Wizard = Wizard.with_context(default_card_id=card.id)
            self.assertNotIn(card.code, str(Wizard.onchange({}, [], spec)))

    def test_coupon(self):
        window = self._window()
        self.assertEqual(window.program_id, self.program, "the only one is chosen")
        window.valid_until = until = fields.Date.today() + timedelta(days=30)
        wizard = window.save()
        mails = self.env["mail.mail"].search_count([])
        action = wizard.action_create()
        self.assertEqual(action["res_id"], wizard.id, "the window shows the code")
        card = wizard.card_id
        self.assertEqual(wizard.code, card.code)
        self.assertRecordValues(
            card,
            [
                {
                    "program_id": self.program.id,
                    "partner_id": self.customer.id,
                    "expiration_date": until,
                    "points": 1,
                    "pan_ticket_id": self.ticket.id,
                }
            ],
        )
        self.assertIn(self.ticket.number, card.history_ids.description)
        self.assertEqual(self.env["mail.mail"].search_count([]), mails, "no mail yet")
        self.assertIn(card.code, self.ticket.message_ids[0].body)
        self.assertEqual(
            self.ticket.message_ids[0].subtype_id, self.env.ref("mail.mt_note")
        )
        ticket = self.ticket.with_user(self.giver)
        self.assertEqual(ticket.pan_coupon_count, 1)
        self.assertEqual(ticket.action_pan_coupons()["res_id"], card.id)

    def test_send(self):
        wizard = self._window().save()
        wizard.action_create()
        action = wizard.action_send()
        self.assertEqual(action["res_model"], "mail.compose.message")
        self.assertEqual(action["context"]["default_res_ids"], wizard.card_id.ids)
        self.assertEqual(
            action["context"]["default_template_id"],
            self.env.ref("loyalty.mail_template_loyalty_card").id,
        )
        cards = self.env["loyalty.card"].search(
            [("pan_ticket_id", "=", self.ticket.id)]
        )
        self.assertEqual(len(cards), 1, "one coupon per window")
        composer = (
            self.env["mail.compose.message"]
            .with_user(self.giver)
            .with_context(**action["context"])
            .create({})
        )
        self.assertIn(wizard.code, composer.body)
        self.assertEqual(composer.partner_ids, self.customer)

    def test_mail_thrown_away(self):
        """The next window gives the same coupon, until somebody has it."""
        action = self._window().save().action_send()
        card = self.env["loyalty.card"].browse(action["context"]["default_res_ids"])
        action = self._window().save().action_send()
        self.assertEqual(action["context"]["default_res_ids"], card.ids)
        wizard = self._window().save()
        wizard.action_create()
        self.assertEqual(wizard.card_id, card)
        wizard = self._window().save()
        wizard.action_create()
        self.assertNotEqual(wizard.card_id, card, "the customer has that code")

    def test_mail_that_went_out(self):
        action = self._window().save().action_send()
        card = self.env["loyalty.card"].browse(action["context"]["default_res_ids"])
        card.message_post(body="Here you are", message_type="comment")
        wizard = self._window().save()
        wizard.action_create()
        self.assertNotEqual(wizard.card_id, card)

    def test_share(self):
        wizard = self._window().save()
        if wizard.can_share:
            self.assertEqual(wizard.action_share()["res_model"], "coupon.share")
        else:
            with self.assertRaisesRegex(UserError, "web shop"):
                wizard.action_share()

    def test_second_agent(self):
        first, second = self._window().save(), self._window().save()
        first.action_create()
        with self.assertRaisesRegex(UserError, "just made the coupon"):
            second.action_create()
        self._window().save().action_create()
        self.assertEqual(self.ticket.with_user(self.giver).pan_coupon_count, 2)

    def test_programs(self):
        other = self.env["res.company"].create({"name": "Second company"})
        today = fields.Date.today()
        everywhere = self._program(
            "All companies",
            company_id=False,
            currency_id=self.env.company.currency_id.id,
        )
        elsewhere = self._program("Elsewhere", company_id=other.id)
        over = self._program(
            "Over",
            date_from=today - timedelta(days=9),
            date_to=today - timedelta(days=1),
        )
        code = self.env["loyalty.program"].create(
            {"name": "Code", "program_type": "promo_code"}
        )
        window = self._window()
        self.assertFalse(window.program_id)
        Program = self.env["loyalty.program"]
        self.assertEqual(
            Program.search(window.program_domain), self.program | everywhere
        )
        for program in elsewhere | over | code:
            wizard = self.env["pan.helpdesk.coupon"].create(
                {"ticket_id": self.ticket.id, "program_id": program.id}
            )
            with self.assertRaisesRegex(UserError, "still runs"):
                wizard.action_create()

    def test_in_the_past(self):
        window = self._window()
        window.valid_until = fields.Date.today() - timedelta(days=2)
        with self.assertRaisesRegex(UserError, "in the past"):
            window.save().action_create()

    def test_rights_and_switch(self):
        self._window().save().action_create()
        ticket = self.ticket.with_user(self.clerk)
        self.assertFalse(ticket.pan_can_coupon)
        self.assertEqual(Form(ticket).pan_coupon_count, 0)
        with self.assertRaises(AccessError):
            self.env["pan.helpdesk.coupon"].with_user(self.clerk).create(
                {"ticket_id": ticket.id, "program_id": self.program.id}
            ).action_create()
        ticket = self.ticket.with_user(self.giver)
        self.assertTrue(ticket.pan_can_coupon)
        wizard = self._window().save()
        self.team.pan_use_coupons = False
        self.assertFalse(ticket.pan_can_coupon)
        with self.assertRaisesRegex(UserError, "Switched off"):
            wizard.action_create()

    def test_merge_copy_delete(self):
        wizard = self._window().save()
        wizard.action_create()
        card = wizard.card_id
        target = self.ticket.copy()
        self.env["helpdesk.ticket.merge"].sudo().with_context(
            active_ids=target.ids
        ).create(
            {
                "ticket_ids": [Command.set((self.ticket | target).ids)],
                "dst_ticket_id": target.id,
            }
        ).merge_tickets()
        self.assertEqual(card.pan_ticket_id, target)
        self.assertFalse(card.copy({"code": "OTHER"}).pan_ticket_id)
        target.unlink()
        self.env.invalidate_all()
        self.assertFalse(card.exists().pan_ticket_id)
