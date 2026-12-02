# Copyright 2026 Biricon IT Services GmbH
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from unittest.mock import patch

from odoo import Command
from odoo.exceptions import UserError
from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.tests import tagged


IR_REPORT = "odoo.addons.base.models.ir_actions_report.IrActionsReport"


@tagged("post_install", "-at_install")
class TestInvoiceJournal(AccountTestInvoicingCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.partner_a.ref = "K100"

    def _move(self, move_type, date, price, post=True, partner=None):
        move = self.env["account.move"].create({
            "move_type": move_type,
            "partner_id": (partner or self.partner_a).id,
            "invoice_date": date,
            "date": date,
            "invoice_line_ids": [Command.create({"name": "x", "quantity": 1, "price_unit": price,
                                                  "tax_ids": [Command.set(self.tax_sale_a.ids if move_type.startswith("out") else self.tax_purchase_a.ids)]})],
        })
        if post:
            move.action_post()
        return move

    def _wizard(self, direction, year, month):
        return self.env["account.invoice.journal.wizard"].create({
            "direction": direction, "year": year, "month": month,
            "company_ids": [Command.set(self.env.company.ids)],
        })

    def test_month_and_direction(self):
        inv1 = self._move("out_invoice", "2025-08-04", 100)
        inv2 = self._move("out_invoice", "2025-08-31", 50)
        self._move("out_invoice", "2025-09-01", 70)  # other month
        bill = self._move("in_invoice", "2025-08-10", 30)
        out = self._wizard("out", "2025", "8")._journal_data()
        self.assertEqual([line["move"] for line in out["lines"]], [inv1, inv2])
        self.assertEqual(out["lines"][0]["partner_ref"], "K100")
        self.assertAlmostEqual(out["total"], inv1.amount_total_signed + inv2.amount_total_signed)
        inc = self._wizard("in", "2025", "8")._journal_data()
        self.assertEqual([line["move"] for line in inc["lines"]], [bill])
        self.assertAlmostEqual(inc["total"], abs(bill.amount_total_signed))

    def test_whole_year_refunds_and_cancelled(self):
        inv = self._move("out_invoice", "2025-01-15", 100)
        refund = self._move("out_refund", "2025-12-31", 40)
        self._move("out_invoice", "2024-12-31", 999)  # other year
        draft = self._move("out_invoice", "2025-03-01", 5, post=False)
        gone = self._move("out_invoice", "2025-04-01", 25)
        gone.button_draft()
        gone.button_cancel()
        data = self._wizard("out", "2025", "0")._journal_data()
        self.assertEqual({line["move"] for line in data["lines"]}, {inv, refund})
        self.assertNotIn(draft, [line["move"] for line in data["lines"]])
        self.assertAlmostEqual(data["total_refunds"], -abs(refund.amount_total_signed))
        self.assertAlmostEqual(data["total"], data["total_invoices"] + data["total_refunds"])
        self.assertEqual(data["count_cancelled"], 1)
        self.assertAlmostEqual(data["total_cancelled"], abs(gone.amount_total_signed))

    def test_taxes_listed_separately(self):
        self._move("out_invoice", "2025-08-04", 100)
        self._move("out_refund", "2025-08-05", 40)
        data = self._wizard("out", "2025", "8")._journal_data()
        self.assertEqual(len(data["taxes"]), 1)
        tax = data["taxes"][0]
        self.assertAlmostEqual(tax["base"], 60.0)
        self.assertAlmostEqual(tax["tax"], 60.0 * self.tax_sale_a.amount / 100)
        self.assertAlmostEqual(data["total_untaxed"], 60.0)
        self.assertAlmostEqual(data["total"], data["total_untaxed"] + data["total_tax"])
        bills = self._wizard("in", "2025", "8")
        self._move("in_invoice", "2025-08-06", 200)
        self.assertAlmostEqual(bills._journal_data()["total_tax"], 200 * self.tax_purchase_a.amount / 100)

    def test_untaxed_lines_get_their_own_row(self):
        self._move("out_invoice", "2025-08-04", 100)
        free = self.env["account.move"].create({
            "move_type": "out_invoice", "partner_id": self.partner_a.id, "invoice_date": "2025-08-06",
            "date": "2025-08-06",
            "invoice_line_ids": [Command.create({"name": "y", "quantity": 1, "price_unit": 70, "tax_ids": [Command.clear()]})],
        })
        free.action_post()
        data = self._wizard("out", "2025", "8")._journal_data()
        self.assertAlmostEqual(data["untaxed_rest"], 70.0)
        self.assertAlmostEqual(sum(t["base"] for t in data["taxes"]) + data["untaxed_rest"], data["total_untaxed"])

    def test_credit_note_names_reversed_invoice(self):
        inv = self._move("out_invoice", "2025-08-04", 100)
        refund = self._move("out_refund", "2025-08-05", 100, post=False)
        refund.reversed_entry_id = inv
        refund.action_post()
        wizard = self._wizard("out", "2025", "8")
        origins = {line["move"]: line["origin_number"] for line in wizard._journal_data()["lines"]}
        self.assertEqual(origins, {inv: False, refund: inv.name})
        html, _fmt = self.env["ir.actions.report"]._render_qweb_html(
            "account_invoice_journal.report_invoice_journal", wizard.ids)
        self.assertIn(b"Credit note for", html)
        report = self.env["ir.actions.report"]
        refund_html, _fmt = report._render_qweb_html("account.report_invoice", refund.ids)
        inv_html, _fmt = report._render_qweb_html("account.report_invoice", inv.ids)
        self.assertIn(b'name="reversed_invoice"', refund_html)
        self.assertNotIn(b'name="reversed_invoice"', inv_html)

    def test_large_pdf_with_documents(self):
        inv1 = self._move("out_invoice", "2025-08-04", 100)
        inv2 = self._move("out_invoice", "2025-08-05", 200)
        wizard = self._wizard("out", "2025", "8")
        merged = []

        def fake_merge(parts):
            merged.append(parts)
            return b"merged"

        ref = "account_invoice_journal.report_invoice_journal"
        with patch(f"{IR_REPORT}._render_qweb_pdf", lambda s, r, res_ids=None, data=None: (b"journal", "pdf")), patch(
            "odoo.addons.account_invoice_journal.report.ir_actions_report.merge_pdf", fake_merge
        ), patch.object(type(wizard), "_documents_pdf_parts", lambda self_: [b"doc1", b"doc2"]):
            plain, _fmt = self.env["ir.actions.report"]._render_qweb_pdf(ref, wizard.ids)
            self.assertEqual(plain, b"journal")  # without the option the journal alone comes back
            self.assertFalse(merged)
            wizard.with_documents = True
            big, _fmt = self.env["ir.actions.report"]._render_qweb_pdf(ref, wizard.ids)
        self.assertEqual(big, b"merged")
        self.assertEqual(merged[0], [b"journal", b"doc1", b"doc2"])
        self.assertEqual(wizard._documents(), inv1 | inv2)

    def test_stored_pdf_is_used_without_rendering(self):
        move = self._move("out_invoice", "2025-08-04", 100)
        self.env["ir.attachment"].create({
            "name": "stored.pdf", "res_model": "account.move", "res_id": move.id,
            "res_field": "invoice_pdf_report_file", "raw": b"%PDF-stored", "mimetype": "application/pdf",
        })
        move.invalidate_recordset()
        wizard = self._wizard("out", "2025", "8")
        calls = []

        def fake_render(report_self, report_ref, res_ids=None, data=None):
            calls.append(res_ids)
            return b"%PDF-rendered", "pdf"

        with patch(f"{IR_REPORT}._render_qweb_pdf", fake_render):
            self.assertEqual(wizard._documents_pdf_parts(), [b"%PDF-stored"])
        self.assertFalse(calls)

    def test_documents_are_rendered_in_portions(self):
        for day in range(1, 6):
            self._move("out_invoice", "2025-08-%02d" % day, 10)
        wizard = self._wizard("out", "2025", "8")
        calls = []

        def fake_render(report_self, report_ref, res_ids=None, data=None):
            calls.append((report_ref, len(res_ids)))
            return b"%PDF", "pdf"

        with patch(f"{IR_REPORT}._render_qweb_pdf", fake_render):
            parts = wizard._documents_pdf_parts(chunk=2)
        self.assertEqual(len(parts), 3)
        self.assertEqual([n for _ref, n in calls], [2, 2, 1])
        self.assertEqual({ref for ref, _n in calls}, {"account.account_invoices"})

    def test_send_opens_own_mail_dialog_and_sends_only_to_recipients(self):
        inv1 = self._move("out_invoice", "2025-08-04", 100)
        inv2 = self._move("out_invoice", "2025-08-05", 200)
        wizard = self._wizard("out", "2025", "8")

        def fake_render(report_self, report_ref, res_ids=None, data=None):
            return b"%PDF-fake", "pdf"

        with patch(f"{IR_REPORT}._render_qweb_pdf", fake_render):
            action = wizard.action_send()
            self.assertEqual(action["res_model"], "account.invoice.journal.mail")
            mail = self.env["account.invoice.journal.mail"].browse(action["res_id"])
            self.assertEqual(len(mail.attachment_ids), 1)  # the journal only
            self.assertFalse(mail.partner_ids)  # nobody addressed
            wizard.with_documents = True
            mail = self.env["account.invoice.journal.mail"].browse(wizard.action_send()["res_id"])
        names = mail.attachment_ids.mapped("name")
        self.assertEqual(len(names), 3)
        self.assertIn(inv1.name.replace("/", "_") + ".pdf", names)
        self.assertIn(inv2.name.replace("/", "_") + ".pdf", names)
        with self.assertRaises(UserError):  # recipients are mandatory
            mail.action_send()
        self.partner_b.email = "recipient@example.com"
        mail.partner_ids = self.partner_b
        followers_before = self.env.company.partner_id.message_follower_ids
        mail.action_send()
        sent = self.env["mail.mail"].sudo().search([("subject", "=", mail.subject)])
        self.assertEqual(len(sent), 1)
        self.assertEqual(sent.recipient_ids, self.partner_b)
        self.assertEqual(sent.attachment_ids, mail.attachment_ids)
        self.assertEqual(self.env.company.partner_id.message_follower_ids, followers_before)
        self.assertEqual(wizard.action_print_direct()["tag"], "account_invoice_journal.direct_print")

    def test_document_limit(self):
        for day in range(1, 4):
            self._move("out_invoice", "2025-08-%02d" % day, 10)
        wizard = self._wizard("out", "2025", "8")
        wizard.with_documents = True
        self.env["ir.config_parameter"].sudo().set_param("account_invoice_journal.max_documents", "2")
        send_limit = "account_invoice_journal.max_documents_send"
        self.env["ir.config_parameter"].sudo().set_param(send_limit, "1")
        with self.assertRaises(UserError):  # sending has a limit of its own
            wizard.action_send()
        self.env["ir.config_parameter"].sudo().set_param(send_limit, "0")
        for action in (wizard.action_print, wizard.action_print_direct):
            with self.assertRaises(UserError):
                action()
        self.env["ir.config_parameter"].sudo().set_param("account_invoice_journal.max_documents", "0")
        self.assertTrue(wizard.action_print())  # no limit: no error

    def test_pdf_report_renders(self):
        self._move("out_invoice", "2025-08-04", 100)
        wizard = self._wizard("out", "2025", "8")
        html, _fmt = self.env["ir.actions.report"]._render_qweb_html(
            "account_invoice_journal.report_invoice_journal", wizard.ids)
        self.assertIn(b"K100", html)
        self.assertIn(b"2025", html)
