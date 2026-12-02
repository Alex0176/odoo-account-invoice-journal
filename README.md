# Odoo Account Invoice Journal

Odoo 19.0 addon by **Biricon IT Services GmbH** (LGPL-3).

| Module | Description |
|---|---|
| [account_invoice_journal](account_invoice_journal/) | Printable journal of the customer invoices or the vendor bills of a month or a whole year, with totals. |

## What it does

*Accounting > Reporting > Invoice Journal* opens a small dialog: choose

- **outgoing** (customer invoices and credit notes) or **incoming** (vendor bills and refunds),
- the **year** and the **month** (or *whole year*),
- the companies (only shown in multi-company databases).

The PDF lists, sorted by date and number: date, document number (for vendor bills also the supplier's invoice
number), customer or supplier number, customer or supplier name and the gross total in company currency. Below the
list: total of invoices, total of cancellations, total of credit notes and the grand total (gross), followed by the
taxes listed separately (per tax: net amount and tax amount) and the totals net / tax.

The journal has its own slim A4 layout (small font, narrow margins, page numbers). Credit notes name the invoice they
reverse, in the journal and on the printed credit note. Lines without any tax booking (0 % or tax free) are shown in a
row of their own in the tax block, so the net column always adds up.

Three buttons and one option:

- **Include the documents** (option): *Print* makes one large PDF, the journal followed by all listed documents (printouts
  of the invoices with the report you normally use; for vendor bills the scanned original when there is one).
  *Send* attaches the journal and each document as a PDF to an e-mail.
- **Print**: downloads the PDF.
- **Send**: opens a small e-mail dialog of its own with the attachments. Recipients are mandatory and none is filled
  in; the mail goes only to them and is not posted on any record, so followers of a record cannot receive it.
- **Direct print**: sends the PDF straight to the paired printer when the Biricon print & scan bridge
  (`hardware_bridge` service) is installed; otherwise the normal PDF opens.

- A PDF that already exists is used as it is (the one stored on the invoice by *Send & Print*, for vendor bills the
  scanned original); everything else is rendered, which takes about 3 seconds per document.
- So that a single request cannot run into the server's time limit, a run with documents is limited to 200 documents
  (system parameter `account_invoice_journal.max_documents`) and *Send* to 50
  (`account_invoice_journal.max_documents_send`); `0` = no limit.
- Only posted documents are listed; the status is not printed.
- Credit notes count negative. Cancelled documents that already had a number are summed up separately and are not part
  of the grand total.
- The date is the invoice date (the accounting date when none is set).
- Records follow the access rights and companies of the user who prints.

## Requirements

- Odoo 19.0 with the standard module `account`

## Installation

Copy `account_invoice_journal` into an addons path, update the apps list and install *Invoice Journal*.

## License

LGPL-3.0 or later.
