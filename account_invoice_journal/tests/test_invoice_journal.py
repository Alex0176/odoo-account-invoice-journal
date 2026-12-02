# Copyright 2026 Biricon IT Services GmbH
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import Command
from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.tests import tagged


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

    def test_pdf_report_renders(self):
        self._move("out_invoice", "2025-08-04", 100)
        wizard = self._wizard("out", "2025", "8")
        html, _fmt = self.env["ir.actions.report"]._render_qweb_html(
            "account_invoice_journal.report_invoice_journal", wizard.ids)
        self.assertIn(b"K100", html)
        self.assertIn(b"2025", html)
