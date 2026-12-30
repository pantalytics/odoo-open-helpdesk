# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import Command
from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.exceptions import AccessError, UserError
from odoo.tests import Form, new_test_user, tagged


@tagged("post_install", "-at_install")
class TestRefund(AccountTestInvoicingCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        company = cls.company_data["company"]
        agent = "helpdesk_mgmt.group_helpdesk_user"
        names = {"company_id": company.id, "company_ids": [Command.set(company.ids)]}
        cls.biller = new_test_user(
            cls.env, "biller", f"{agent},account.group_account_invoice", **names
        )
        cls.agent = new_test_user(cls.env, "agent", agent, **names)
        cls.team = (
            cls.env["helpdesk.ticket.team"].sudo().create({"name": "After-sales"})
        )
        cls.customer = cls.partner_a
        cls.contact = cls.env["res.partner"].create(
            {"name": "Ada", "parent_id": cls.customer.id, "email": "ada@example.com"}
        )
        cls.ticket = cls._ticket(partner_id=cls.contact.id)
        cls.invoice = cls._invoice(cls.product_a)

    @classmethod
    def _ticket(cls, **values):
        return (
            cls.env["helpdesk.ticket"]
            .sudo()
            .create(
                {
                    "name": "Broken on arrival",
                    "team_id": cls.team.id,
                    "company_id": cls.company_data["company"].id,
                    "partner_id": cls.customer.id,
                    **values,
                }
            )
        )

    @classmethod
    def _invoice(cls, product, partner=None, post=True):
        return cls.init_invoice(
            "out_invoice", partner=partner or cls.customer, products=product, post=post
        )

    def _window(self, ticket=None, user=None):
        ticket = (ticket or self.ticket).with_user(user or self.biller)
        action = ticket.action_pan_refund()
        return Form(
            self.env[action["res_model"]]
            .with_user(user or self.biller)
            .with_context(**action["context"])
        )

    def _wizard(self, invoices=None, ticket=None, user=None):
        """As an RPC caller makes one, past what the window offers."""
        invoices = invoices or self.invoice
        return (
            self.env["account.move.reversal"]
            .with_user(user or self.biller)
            .with_context(pan_refund_ticket_id=(ticket or self.ticket).id)
            .create(
                {
                    "move_ids": [Command.set(invoices.ids)],
                    "journal_id": invoices.journal_id[:1].id,
                }
            )
        )

    def test_reverse(self):
        window = self._window()
        self.assertEqual(window.move_ids[:], self.invoice, "the only one is chosen")
        self.assertIn(self.ticket.number, window.reason)
        self.assertEqual(window.journal_id, self.invoice.journal_id)
        action = window.save().refund_moves()
        credit_note = self.env["account.move"].browse(action["res_id"])
        self.assertRecordValues(
            credit_note,
            [
                {
                    "move_type": "out_refund",
                    "state": "draft",
                    "reversed_entry_id": self.invoice.id,
                    "pan_ticket_id": self.ticket.id,
                }
            ],
        )
        self.assertIn(self.ticket.number, credit_note.ref)
        self.assertIn(self.ticket.number, credit_note.message_ids[0].body)
        note = self.ticket.message_ids[0]
        self.assertIn(self.invoice.name, note.body)
        self.assertIn(">Draft credit note</a>", note.body)
        self.assertEqual(note.subtype_id, self.env.ref("mail.mt_note"))
        self.assertFalse(self.invoice.pan_ticket_id)
        opened = self.ticket.with_user(self.biller)
        self.assertEqual(opened.pan_credit_note_count, 1)
        self.assertEqual(opened.action_pan_credit_notes()["res_id"], credit_note.id)

    def test_private_team(self):
        """Who reads the credit note is not always who may read the ticket."""
        self.team.pan_private = True
        self.team.user_ids = self.biller
        action = self._wizard().refund_moves()
        colleague = new_test_user(
            self.env,
            "colleague",
            "account.group_account_invoice",
            company_id=self.ticket.company_id.id,
            company_ids=[Command.set(self.ticket.company_id.ids)],
        )
        credit_note = self.env["account.move"].browse(action["res_id"])
        [row] = credit_note.with_user(colleague).web_read(
            {"pan_ticket_id": {"fields": {"display_name": {}}}}
        )
        self.assertEqual(row["pan_ticket_id"]["display_name"], self.ticket.number)
        for body in credit_note.message_ids.mapped("body"):
            self.assertNotIn(self.ticket.name, body)

    def test_window_of_a_ticket_out_of_sight(self):
        """The invoices to choose from say whose ticket it is."""
        clerk = new_test_user(self.env, "clerk", "account.group_account_invoice")
        Wizard = self.env["account.move.reversal"].with_user(clerk)
        self.assertFalse(Wizard.new({}).pan_invoice_domain)
        with self.assertRaises(AccessError):
            Wizard.new({"pan_for_ticket_id": self.ticket.id}).pan_invoice_domain  # noqa: B018

    def test_reverse_and_create_invoice(self):
        action = self._window().save().modify_moves()
        invoice = self.env["account.move"].browse(action["res_id"])
        self.assertEqual((invoice.move_type, invoice.state), ("out_invoice", "draft"))
        self.assertFalse(invoice.pan_ticket_id)
        credit_note = self.invoice.reversal_move_ids
        self.assertEqual(credit_note.state, "posted")
        self.assertEqual(credit_note.pan_ticket_id, self.ticket)
        self.assertEqual(self.ticket.with_user(self.biller).pan_credit_note_count, 1)
        with self.assertRaisesRegex(UserError, "credited in full"):
            self._wizard().refund_moves()

    def test_choices(self):
        other_product = self._invoice(self.product_b)
        self._invoice(self.product_a, post=False)
        self._invoice(self.product_a, partner=self.partner_b)
        window = self._window()
        self.assertFalse(window.move_ids[:])
        Move = self.env["account.move"].with_user(self.biller)
        self.assertEqual(
            Move.search(window.pan_invoice_domain), self.invoice | other_product
        )
        self.ticket.product_id = self.product_b
        window = self._window()
        self.assertEqual(window.pan_product_id, self.product_b)
        self.assertEqual(window.move_ids[:], other_product)
        window.pan_product_id = self.product_a
        self.assertEqual(Move.search(window.pan_invoice_domain), self.invoice)
        # Of a product nobody billed the window shows everything.
        self.ticket.product_id = self.product_a.copy()
        self.assertFalse(self._window().pan_product_id)

    def test_only_invoices_of_the_customer(self):
        for invoice in (
            self._invoice(self.product_a, partner=self.partner_b),
            self._invoice(self.product_a, post=False),
        ):
            with self.assertRaises(UserError):
                self._wizard(self.invoice | invoice).refund_moves()

    def test_another_company(self):
        other = self.setup_other_company()["company"]
        self.biller.company_ids |= other
        invoice = self.init_invoice(
            "out_invoice", partner=self.customer, amounts=[10], post=True, company=other
        )
        both = self.ticket.with_context(
            allowed_company_ids=(self.ticket.company_id | other).ids
        )
        window = self._window(both)
        self.assertEqual(window.move_ids[:], self.invoice)
        with self.assertRaisesRegex(UserError, "Choose posted invoices"):
            wizard = self._wizard(ticket=both)
            wizard.move_ids = invoice
            wizard.refund_moves()

    def test_journal_follows_the_invoice(self):
        invoice = self._invoice(self.product_a, post=False)
        invoice.journal_id = self.company_data["default_journal_sale"].copy()
        invoice.action_post()
        window = self._window()
        window.move_ids.add(self.invoice)
        self.assertEqual(window.journal_id, self.invoice.journal_id)
        window.move_ids.clear()
        window.move_ids.add(invoice)
        self.assertEqual(window.journal_id, invoice.journal_id)

    def test_second_agent(self):
        first, second = self._wizard(), self._wizard()
        first.refund_moves()
        with self.assertRaisesRegex(UserError, "already has a draft credit note"):
            second.refund_moves()
        self.assertEqual(len(self.invoice.reversal_move_ids), 1)

    def test_credited_in_full(self):
        """Also when it was paid, which Odoo keeps calling paid."""
        self.env["account.payment.register"].with_context(
            active_model="account.move", active_ids=self.invoice.ids
        ).create({})._create_payments()
        action = self._wizard().refund_moves()
        credit_note = self.env["account.move"].browse(action["res_id"])
        other = self._ticket()
        self.assertFalse(self._window(other).move_ids[:], "a draft counts")
        with self.assertRaisesRegex(UserError, "credited in full"):
            self._wizard(ticket=other).refund_moves()
        credit_note.action_post()
        with self.assertRaisesRegex(UserError, "credited in full"):
            self._wizard().refund_moves()

    def test_credited_in_part(self):
        action = self._wizard().refund_moves()
        credit_note = self.env["account.move"].browse(action["res_id"])
        credit_note.invoice_line_ids.price_unit /= 2
        credit_note.action_post()
        self.assertEqual(self._window().move_ids[:], self.invoice)
        self._wizard().refund_moves()
        self.assertEqual(len(self.invoice.reversal_move_ids), 2)

    def test_cancelled_credit_note(self):
        action = self._wizard().refund_moves()
        credit_note = self.env["account.move"].browse(action["res_id"])
        credit_note.button_cancel()
        self.ticket.invalidate_recordset()
        self.assertEqual(self.ticket.with_user(self.biller).pan_credit_note_count, 0)
        self._wizard().refund_moves()
        self.ticket.invalidate_recordset()
        self.assertEqual(self.ticket.with_user(self.biller).pan_credit_note_count, 1)

    def test_agent_without_invoicing(self):
        self._wizard().refund_moves()
        ticket = self.ticket.with_user(self.agent)
        self.assertFalse(ticket.pan_can_refund)
        self.assertEqual(ticket.pan_credit_note_count, 0)
        form = Form(ticket)
        self.assertFalse(form.pan_can_refund)
        for body in ticket.message_ids.mapped("body"):
            self.assertNotRegex(body, "1.?150|1.?000")
        with self.assertRaises(AccessError):
            self._wizard(user=self.agent)
        with self.assertRaises(AccessError):
            ticket.action_pan_credit_notes()

    def test_biller_without_the_ticket(self):
        biller = new_test_user(self.env, "only_biller", "account.group_account_invoice")
        with self.assertRaises(AccessError):
            self.ticket.with_user(biller).action_pan_refund()

    def test_switch(self):
        self.assertTrue(self.ticket.with_user(self.biller).pan_can_refund)
        wizard = self._wizard()
        self.team.pan_use_refunds = False
        self.assertFalse(self.ticket.with_user(self.biller).pan_can_refund)
        with self.assertRaisesRegex(UserError, "Switched off"):
            self.ticket.with_user(self.biller).action_pan_refund()
        with self.assertRaisesRegex(UserError, "Switched off"):
            wizard.refund_moves()

    def test_no_customer(self):
        ticket = self._ticket(partner_id=False)
        self.assertFalse(ticket.with_user(self.biller).pan_can_refund)
        with self.assertRaises(UserError):
            self._wizard(ticket=ticket).refund_moves()

    def test_odoo_itself(self):
        """The window on an invoice does what it did."""
        wizard = (
            self.env["account.move.reversal"]
            .with_user(self.biller)
            .with_context(active_model="account.move", active_ids=self.invoice.ids)
            .create({"reason": "Wrong price", "journal_id": self.invoice.journal_id.id})
        )
        action = wizard.refund_moves()
        credit_note = self.env["account.move"].browse(action["res_id"])
        self.assertFalse(credit_note.pan_ticket_id)

    def test_merge_copy_delete(self):
        action = self._wizard().refund_moves()
        credit_note = self.env["account.move"].browse(action["res_id"])
        credit_note.action_post()
        target = self._ticket()
        self.env["helpdesk.ticket.merge"].sudo().with_context(
            active_ids=target.ids
        ).create(
            {
                "ticket_ids": [Command.set((self.ticket | target).ids)],
                "dst_ticket_id": target.id,
            }
        ).merge_tickets()
        self.assertEqual(credit_note.pan_ticket_id, target)
        self.assertEqual(target.with_user(self.biller).pan_credit_note_count, 1)
        self.assertFalse(credit_note.copy().pan_ticket_id)
        self.assertEqual(target.copy().with_user(self.biller).pan_credit_note_count, 0)
        target.unlink()
        self.env.invalidate_all()
        self.assertEqual(credit_note.state, "posted")
        self.assertFalse(credit_note.pan_ticket_id)

    def test_choose_by_sales_order(self):
        self.invoice.invoice_origin = "S00077"
        Move = self.env["account.move"].with_context(pan_show_origin=True)
        [(found, name)] = Move.name_search("S00077")
        self.assertEqual(found, self.invoice.id)
        self.assertIn("S00077", name)
        self.assertFalse(self.env["account.move"].name_search("S00077"))
