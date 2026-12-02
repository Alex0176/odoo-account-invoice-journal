# Copyright 2026 Biricon IT Services GmbH
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import models
from odoo.tools.pdf import merge_pdf


class IrActionsReport(models.Model):
    _inherit = "ir.actions.report"

    def _render_qweb_pdf(self, report_ref, res_ids=None, data=None):
        pdf, fmt = super()._render_qweb_pdf(report_ref, res_ids=res_ids, data=data)
        report = self._get_report(report_ref)
        if (
            report.report_name == "account_invoice_journal.report_invoice_journal"
            and res_ids
            and not self.env.context.get("account_invoice_journal_plain")
        ):
            wizards = self.env["account.invoice.journal.wizard"].browse(res_ids).filtered("with_documents")
            if wizards:
                parts = [pdf]
                for wizard in wizards:
                    parts += wizard._documents_pdf_parts()
                pdf = merge_pdf(parts)
        return pdf, fmt
