# Copyright 2026 Biricon IT Services GmbH
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import api, models


class ReportInvoiceJournal(models.AbstractModel):
    _name = "report.account_invoice_journal.report_invoice_journal"
    _description = "Invoice Journal Report"

    @api.model
    def _get_report_values(self, docids, data=None):
        docs = self.env["account.invoice.journal.wizard"].browse(docids)
        return {
            "doc_ids": docs.ids,
            "doc_model": "account.invoice.journal.wizard",
            "docs": docs,
            "journal": {doc.id: doc._journal_data() for doc in docs},
        }
