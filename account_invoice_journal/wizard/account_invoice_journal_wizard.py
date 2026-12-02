# Copyright 2026 Biricon IT Services GmbH
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
import calendar
from datetime import date

from odoo import api, fields, models
from odoo.exceptions import UserError

MONTHS = [
    ("1", "January"), ("2", "February"), ("3", "March"), ("4", "April"), ("5", "May"), ("6", "June"),
    ("7", "July"), ("8", "August"), ("9", "September"), ("10", "October"), ("11", "November"), ("12", "December"),
]

DEFAULT_MAX_DOCUMENTS = 200
DEFAULT_MAX_DOCUMENTS_SEND = 50  # every document is rendered on its own: about 3 s each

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

    with_documents = fields.Boolean(
        string="Include the documents",
        help="Print: one large PDF with the journal followed by all listed documents. Send: the journal and "
        "each document are attached to the e-mail.",
    )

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
                "origin_number": move.reversed_entry_id.name if sign < 0 else False,
            })
        rest = untaxed - sum(values["base"] for values in taxes.values())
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
            "untaxed_rest": rest if abs(rest) >= 0.005 else 0.0,
            "total_tax": sum(values["tax"] for values in taxes.values()),
            "total_cancelled": sum(abs(m.amount_total_signed) for m in cancelled),
            "count_cancelled": len(cancelled),
            "total": invoices + refunds,
        }

    def _report(self):
        return self.env.ref("account_invoice_journal.action_report_invoice_journal")

    def _documents(self):
        """The posted documents listed in the journal, in the order of the journal."""
        self.ensure_one()
        return self.env["account.move"].union(*[line["move"] for line in self._journal_data()["lines"]])

    def _ready_pdf(self, move):
        """A PDF that exists already and needs no rendering: the one stored on the document by the send
        wizard, for vendor bills the scanned original. False when the document has to be rendered."""
        stored = move.invoice_pdf_report_id
        if stored and stored.raw:
            return stored.raw
        attachment = move.message_main_attachment_id
        if self.direction == "in" and attachment and attachment.mimetype == "application/pdf" and attachment.raw:
            return attachment.raw
        return False

    def _document_pdf(self, move):
        """PDF of one document: the ready one when there is one, else the printout (about 3 s each)."""
        ready = self._ready_pdf(move)
        if ready:
            return ready
        pdf, _fmt = self.env["ir.actions.report"]._render_qweb_pdf("account.account_invoices", move.ids)
        return pdf

    def _documents_pdf_parts(self, chunk=20):
        """PDFs of all documents for the large PDF; printouts are rendered in portions to keep requests short."""
        self.ensure_one()
        parts, batch = [], self.env["account.move"]
        report = self.env["ir.actions.report"]

        def flush():
            if batch:
                parts.append(report._render_qweb_pdf("account.account_invoices", batch.ids)[0])

        for move in self._documents():
            ready = self._ready_pdf(move)
            if ready:
                flush()
                batch = self.env["account.move"]
                parts.append(ready)
                continue
            batch |= move
            if len(batch) >= chunk:
                flush()
                batch = self.env["account.move"]
        flush()
        return parts

    def action_print(self):
        """Download: the journal, with the option followed by all documents in one PDF."""
        self.ensure_one()
        if self.with_documents:
            self._check_document_limit()
        return self._report().report_action(self)

    def action_print_direct(self):
        """Direct print: the Biricon print & scan bridge when it is installed, else the normal PDF."""
        self.ensure_one()
        if self.with_documents:
            self._check_document_limit()
        return {
            "type": "ir.actions.client",
            "tag": "account_invoice_journal.direct_print",
            "params": {"resModel": self._name, "resId": self.id, "reportId": self._report().id},
        }

    def action_send(self):
        """Step two: a mail dialog of its own with the PDFs attached. Recipients are mandatory and nothing
        is sent from here: no followers, no chatter, no address is filled in."""
        self.ensure_one()
        Mail = self.env["account.invoice.journal.mail"]
        mail = Mail.create({
            "subject": self.env._("Invoice journal %s", self._period_label()),
            "journal_wizard_id": self.id,
        })
        journal, _fmt = self._report().with_context(account_invoice_journal_plain=True)._render_qweb_pdf(
            self._report().report_name, self.ids)
        label = self._period_label().replace("/", "-")
        values = [("Invoice-journal-%s.pdf" % label, journal)]
        if self.with_documents:
            self._check_document_limit(send=True)
            values += [("%s.pdf" % (move.name or "document").replace("/", "_"), self._document_pdf(move))
                       for move in self._documents()]
        mail.attachment_ids = self.env["ir.attachment"].create([{
            "name": name, "raw": raw, "mimetype": "application/pdf",
            "res_model": Mail._name, "res_id": mail.id,
        } for name, raw in values])
        return {
            "type": "ir.actions.act_window",
            "res_model": Mail._name,
            "res_id": mail.id,
            "view_mode": "form",
            "target": "new",
        }

    def _check_document_limit(self, send=False):
        param = "account_invoice_journal.max_documents" + ("_send" if send else "")
        limit = int(self.env["ir.config_parameter"].sudo().get_param(
            param, DEFAULT_MAX_DOCUMENTS_SEND if send else DEFAULT_MAX_DOCUMENTS))
        count = len(self._documents())
        if limit and count > limit:
            raise UserError(self.env._(
                "%(count)s documents are too many for one run (limit %(limit)s). Choose a single month, or raise "
                "the system parameter account_invoice_journal.max_documents.", count=count, limit=limit))
