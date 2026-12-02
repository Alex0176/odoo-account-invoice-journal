# Copyright 2026 Biricon IT Services GmbH
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import fields, models
from odoo.exceptions import UserError


class AccountInvoiceJournalMail(models.TransientModel):
    _name = "account.invoice.journal.mail"
    _description = "Invoice Journal by E-Mail"

    journal_wizard_id = fields.Many2one("account.invoice.journal.wizard", ondelete="cascade")
    partner_ids = fields.Many2many("res.partner", string="Recipients")
    subject = fields.Char(required=True)
    body = fields.Html()
    attachment_ids = fields.Many2many("ir.attachment", string="Attachments")

    def action_send(self):
        """Sends exactly one mail to the chosen recipients; it is not posted on any record, so followers
        of a record cannot receive it."""
        self.ensure_one()
        if not self.partner_ids:
            raise UserError(self.env._("Choose at least one recipient."))
        user = self.env.user
        mail = self.env["mail.mail"].sudo().create({
            "subject": self.subject,
            "body_html": self.body or "",
            "email_from": user.email_formatted or user.company_id.email_formatted,
            "recipient_ids": [(6, 0, self.partner_ids.ids)],
            "attachment_ids": [(6, 0, self.attachment_ids.ids)],
            "auto_delete": False,
        })
        mail.send(raise_exception=True)
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "type": "success",
                "message": self.env._("The e-mail with %s attachments was sent.", len(self.attachment_ids)),
                "next": {"type": "ir.actions.act_window_close"},
            },
        }
