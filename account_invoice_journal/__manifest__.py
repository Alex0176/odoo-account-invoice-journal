# Copyright 2026 Biricon IT Services GmbH
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
{
    "name": "Invoice Journal",
    "summary": "Printable journal of the customer invoices or vendor bills of a month or a year, with totals",
    "version": "19.0.1.5.2",
    "category": "Accounting/Accounting",
    "author": "Biricon IT Services GmbH",
    "website": "https://github.com/Alex0176/odoo-account-invoice-journal",
    "license": "LGPL-3",
    "depends": ["account"],
    "data": [
        "security/ir.model.access.csv",
        "report/report_invoice_journal.xml",
        "report/report_invoice.xml",
        "wizard/account_invoice_journal_wizard_views.xml",
    ],
    "assets": {
        "web.assets_backend": ["account_invoice_journal/static/src/js/direct_print.js"],
    },
    "installable": True,
}
