# Copyright 2026 Biricon IT Services GmbH
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
import calendar
from datetime import date

from odoo import api, fields, models

MONTHS = [
    ("1", "January"), ("2", "February"), ("3", "March"), ("4", "April"), ("5", "May"), ("6", "June"),
    ("7", "July"), ("8", "August"), ("9", "September"), ("10", "October"), ("11", "November"), ("12", "December"),
]

DIRECTION_TYPES = {
    "out": ("out_invoice", "out_refund"),
    "in": ("in_invoice", "in_refund"),
}


class AccountInvoiceJournalWizard(models.TransientModel):
    _name = "account.invoice.journal.wizard"
    _description = "Invoice Journal"

    direction = fields.Selection(
        [("out", "Customer invoices (outgoing)"), ("in", "Vendor bills (incoming)")],
        string="Journal of", required=True, default="out",
    )
    year = fields.Selection(
        lambda self: self._year_selection(), string="Year", required=True,
        default=lambda self: str(fields.Date.context_today(self).year),
    )
    month = fields.Selection(
        [("0", "Whole year")] + MONTHS,
        string="Month", required=True,
        default=lambda self: str(fields.Date.context_today(self).month),
    )
    company_ids = fields.Many2many(
        "res.company", string="Companies", required=True,
        default=lambda self: self.env.companies,
    )

    company_id = fields.Many2one(
        "res.company", string="Company", compute="_compute_company_id",
        help="Company whose document layout (header, footer, font) the journal is printed with.",
    )

    @api.depends("company_ids")
    def _compute_company_id(self):
        for wizard in self:
            wizard.company_id = wizard.company_ids[:1] or self.env.company

    @api.model
    def _year_selection(self):
        this_year = date.today().year
        return [(str(y), str(y)) for y in range(this_year + 1, this_year - 16, -1)]

    def _date_range(self):
        self.ensure_one()
        year = int(self.year)
        if self.month == "0":
            return date(year, 1, 1), date(year, 12, 31)
        month = int(self.month)
        return date(year, month, 1), date(year, month, calendar.monthrange(year, month)[1])

    def _period_label(self):
        self.ensure_one()
        if self.month == "0":
            return self.year
        return "%02d/%s" % (int(self.month), self.year)

    def _journal_data(self):
        """Lines and totals of the journal, in the currency of the company of each document.

        Posted documents are listed; their gross total is taken in company currency, credit notes with a
        negative sign. The taxes are listed per tax with their base and amount. Cancelled documents that already had a number are only summed up ("Stornos") and
        are not part of the grand total. The date is the invoice date (the accounting date when none is set).
        """
        self.ensure_one()
        date_from, date_to = self._date_range()
        types = DIRECTION_TYPES[self.direction]
        base = [
            ("move_type", "in", types),
            ("company_id", "in", self.company_ids.ids),
            ("name", "!=", "/"),
            "|",
            "&", ("invoice_date", ">=", date_from), ("invoice_date", "<=", date_to),
            "&", ("invoice_date", "=", False),
            "&", ("date", ">=", date_from), ("date", "<=", date_to),
        ]
        moves = self.env["account.move"].search(base + [("state", "=", "posted")])
        cancelled = self.env["account.move"].search(base + [("state", "=", "cancel")])
        lines = []
        taxes = {}
        untaxed = 0.0
        for move in moves.sorted(key=lambda m: (m.invoice_date or m.date, m.name)):
            sign = -1 if move.move_type.endswith("_refund") else 1
            untaxed += sign * abs(move.amount_untaxed_signed)
            direction = -1 if self.direction == "out" else 1  # tax is credited on sales, debited on purchases
            for tax_line in move.line_ids.filtered("tax_line_id"):
                entry = taxes.setdefault(tax_line.tax_line_id, {"base": 0.0, "tax": 0.0})
                entry["base"] += sign * abs(tax_line.tax_base_amount)
                entry["tax"] += direction * tax_line.balance
            lines.append({
                "move": move,
                "date": move.invoice_date or move.date,
                "number": move.name,
                "reference": move.ref if self.direction == "in" else False,
                "partner_ref": move.commercial_partner_id.ref or "",
                "partner": move.commercial_partner_id.display_name or "",
                "amount": sign * abs(move.amount_total_signed),
                "refund": sign < 0,
            })
        invoices = sum(line["amount"] for line in lines if not line["refund"])
        refunds = sum(line["amount"] for line in lines if line["refund"])
        return {
            "lines": lines,
            "total_invoices": invoices,
            "total_refunds": refunds,
            "taxes": [
                {"name": tax.name, "base": values["base"], "tax": values["tax"]}
                for tax, values in sorted(taxes.items(), key=lambda item: (item[0].amount, item[0].name))
            ],
            "total_untaxed": untaxed,
            "total_tax": sum(values["tax"] for values in taxes.values()),
            "total_cancelled": sum(abs(m.amount_total_signed) for m in cancelled),
            "count_cancelled": len(cancelled),
            "total": invoices + refunds,
        }

    def action_print(self):
        self.ensure_one()
        return self.env.ref("account_invoice_journal.action_report_invoice_journal").report_action(self)
