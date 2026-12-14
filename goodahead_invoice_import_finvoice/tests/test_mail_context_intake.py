# Copyright 2026 Goodahead Oy
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

"""One email, several imports: every import record shows the email with its
own files only, names the other imports of the same email, and nobody is
notified by the copies.

Finvoice files are the documents here because they need no AI. Every
fixture is invented (``@example.test``)."""

import os
import unittest
from email.mime.application import MIMEApplication
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
import json
from unittest.mock import patch

try:
    from markupsafe import Markup
    from odoo.tests import TransactionCase, new_test_user, tagged

    from odoo.addons.goodahead_invoice_import.adapters.mail_context import (
        PICTURE_MARK,
        SHORTENED_MARK,
    )
    from odoo.addons.goodahead_invoice_import.models.goodahead_invoice_import import (
        SIBLING_LINKS_SHOWN,
    )
    from odoo.addons.goodahead_invoice_import.tests.common import ensure_purchase_journal
    from odoo.addons.queue_job.job import Job
except ImportError as exc:  # plain unittest without the ERP
    raise unittest.SkipTest("the mail intake tests need the ERP") from exc

DATA_DIR = os.path.join(os.path.dirname(__file__), "data")

TINY_PDF = (
    b"%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n"
    b"2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj\n"
    b"3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 10 10]>>endobj\n"
    b"xref\n0 4\n0000000000 65535 f \n0000000009 00000 n \n"
    b"0000000052 00000 n \n0000000101 00000 n \n"
    b"trailer<</Size 4/Root 1 0 R>>\nstartxref\n158\n%%EOF\n"
)
# Not a document any import reads: a spreadsheet's zip header and noise.
SPREADSHEET = b"PK\x03\x04" + b"\x00" * 26 + b"budget rows"

BODY = (
    "<p>Please pay both by Friday.</p>"
    '<p><img src="https://tracker.example.test/open.gif" width="1" height="1"/></p>'
)


def _raw(name):
    with open(os.path.join(DATA_DIR, name), "rb") as handle:
        return handle.read()


@tagged("post_install", "-at_install")
class TestMailContextIntake(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.Import = cls.env["goodahead.invoice.import"]
        ensure_purchase_journal(cls.env, cls.company)
        cls.env.ref("base.EUR").active = True
        # The sender is a known contact, so a notification or a follower
        # caused by the copies would have somebody to reach.
        cls.sender = cls.env["res.partner"].create(
            {"name": "Example Billing", "email": "laskutus@example.test"}
        )
        # What the fixtures need to become bills (as in test_finvoice_source).
        if not cls.env["account.tax"].search(
            [
                ("type_tax_use", "=", "purchase"),
                ("amount_type", "=", "percent"),
                ("amount", "=", 25.5),
                ("company_id", "=", cls.company.id),
            ],
            limit=1,
        ):
            cls.env["account.tax"].create(
                {
                    "name": "Example 25.5% Purchase",
                    "type_tax_use": "purchase",
                    "amount_type": "percent",
                    "amount": 25.5,
                    "company_id": cls.company.id,
                }
            )
        cls.vendor = cls.env["res.partner"].create(
            {
                "name": "Example Supplier Oy",
                "is_company": True,
                "vat": "FI00000035",
                "company_registry": "0000003-5",
                "country_id": cls.env.ref("base.fi").id,
            }
        )

    # -- helpers ---------------------------------------------------------------

    def _mail(self, files, subject, body=BODY):
        message = MIMEMultipart()
        message["From"] = "Example Billing <laskutus@example.test>"
        message["To"] = "bills@example.test"
        message["Subject"] = subject
        message["Date"] = "Fri, 04 Dec 2026 09:12:00 +0200"
        message["Message-Id"] = f"<mailctx-{subject.replace(' ', '-')}@example.test>"
        message.attach(MIMEText(body, "html", "utf-8"))
        for name, content in files:
            part = MIMEApplication(content, "octet-stream")
            part.add_header("Content-Disposition", "attachment", filename=name)
            message.attach(part)
        before = self.Import.search([]).ids
        self.env["mail.thread"].message_process(
            "goodahead.invoice.import", message.as_bytes()
        )
        return self.Import.search([("id", "not in", before)], order="id")

    def _emails(self, record):
        return record.message_ids.filtered(lambda m: m.message_type == "email")

    def _email_files(self, record):
        return set(self._emails(record).attachment_ids.mapped("name"))

    def _chatter(self, record):
        return "\n".join(str(body) for body in record.message_ids.mapped("body"))

    # -- each import shows the email with its own files ------------------------

    def test_each_import_shows_the_email_with_its_own_files_only(self):
        records = self._mail(
            [
                ("10045.xml", _raw("fi30_simple_invoice.xml")),
                ("10045.pdf", TINY_PDF),
                ("10046.xml", _raw("fi30_multi_rate.xml")),
            ],
            "Invoices 10045 and 10046",
        )
        self.assertEqual(len(records), 2)
        first, sibling = records
        self.assertEqual(first.name, "10045.xml")
        self.assertEqual(self._email_files(first), {"10045.xml", "10045.pdf"})
        self.assertEqual(self._email_files(sibling), {"10046.xml"})
        for record in records:
            emails = self._emails(record)
            self.assertEqual(len(emails), 1, record.name)
            shown = str(emails.body) + (emails.email_from or "") + (emails.subject or "")
            self.assertIn("Please pay both by Friday.", shown)
            self.assertIn("laskutus@example.test", shown)
            self.assertIn("Invoices 10045 and 10046", shown)
            # A remote picture is never fetched, a mark says it was there.
            self.assertNotIn("tracker.example.test", str(emails.body))
            self.assertIn(self.env._(PICTURE_MARK), str(emails.body))
            self.assertEqual(record.source_email_ref, "<mailctx-Invoices-10045-and-10046@example.test>")

    def test_a_file_holding_several_invoices_gives_sibling_imports(self):
        records = self._mail(
            [("two.xml", _raw("fi30_two_messages.xml"))], "Two invoices in one file"
        )
        self.assertEqual(len(records), 2)
        first, second = records
        self.assertTrue(self._emails(second), "the second invoice shows the email too")
        self.assertIn(second.name, self._email_files(second))
        self.assertIn(f'data-oe-id="{second.id}"', self._chatter(first))
        self.assertIn(f'data-oe-id="{first.id}"', self._chatter(second))

    # -- the imports of one email name each other ------------------------------

    def test_the_imports_of_one_email_name_each_other(self):
        records = self._mail(
            [
                ("10045.xml", _raw("fi30_simple_invoice.xml")),
                ("10046.xml", _raw("fi30_multi_rate.xml")),
            ],
            "Siblings",
        )
        first, sibling = records
        self.assertIn(f'data-oe-id="{sibling.id}"', self._chatter(first))
        self.assertIn(f'data-oe-id="{first.id}"', self._chatter(sibling))
        self.assertNotIn(f'data-oe-id="{first.id}"', self._chatter(first))

    def test_a_single_document_email_has_no_sibling_note_and_one_email(self):
        records = self._mail(
            [("10045.xml", _raw("fi30_simple_invoice.xml")), ("10045.pdf", TINY_PDF)],
            "Single",
        )
        self.assertEqual(len(records), 1)
        self.assertEqual(len(self._emails(records)), 1)
        self.assertNotIn("same email", self._chatter(records))

    # -- unread files, refused emails, replies ---------------------------------

    def test_an_unread_file_stays_on_the_first_import_and_is_named(self):
        records = self._mail(
            [
                ("10045.xml", _raw("fi30_simple_invoice.xml")),
                ("10046.xml", _raw("fi30_multi_rate.xml")),
                ("budget.xlsx", SPREADSHEET),
            ],
            "With a spreadsheet",
        )
        first, sibling = records
        self.assertIn("budget.xlsx", self._email_files(first))
        self.assertIn("budget.xlsx", self._chatter(first))
        self.assertNotIn("budget.xlsx", self._email_files(sibling))

    def test_a_refused_email_keeps_every_file_and_no_email_ref(self):
        records = self._mail([("budget.xlsx", SPREADSHEET)], "Refused")
        self.assertEqual(len(records), 1)
        self.assertEqual(records.state, "failed")
        self.assertFalse(records.source_email_ref)
        kept = self.env["ir.attachment"].search(
            [("res_model", "=", records._name), ("res_id", "=", records.id)]
        )
        self.assertIn("budget.xlsx", kept.mapped("name"))
        # The refused record shows the email cleaned too.
        email = self._emails(records)
        self.assertIn("Please pay both by Friday.", str(email.body))
        self.assertNotIn("tracker.example.test", str(email.body))
        self.assertIn("budget.xlsx", email.attachment_ids.mapped("name"))
        self.assertNotIn(self.sender, records.message_partner_ids)

    def test_a_reply_to_an_imported_email_is_left_alone(self):
        record = self._mail(
            [("10045.xml", _raw("fi30_simple_invoice.xml"))], "Reply later"
        )
        reply = record.message_post(
            body=Markup('<p>Answer <img src="https://tracker.example.test/r.gif"/></p>'),
            message_type="email",
            message_id="<mailctx-reply@example.test>",
        )
        self.assertIn("tracker.example.test", str(reply.body))

    def test_a_huge_email_names_a_capped_number_of_siblings(self):
        """Every record naming every other one grows with the square of the
        count."""
        records = self.Import.browse()
        for index in range(SIBLING_LINKS_SHOWN + 5):
            records |= self.Import._create_for_source(
                "email", self.company, [], {"name": f"{index}.xml"}
            )
        self.Import._mail_share_the_email(
            records, {"message_id": "<mailctx-huge@example.test>", "subject": "Huge"}
        )
        note = records[0].message_ids.filtered(lambda m: "same email" in str(m.body))
        self.assertEqual(str(note.body).count("data-oe-id="), SIBLING_LINKS_SHOWN)
        self.assertIn("and 4 more", str(note.body))

    # -- retrying a refused email ----------------------------------------------

    def test_a_retried_refused_email_gives_every_new_import_its_email(self):
        Model = type(self.Import)
        with patch.object(Model, "_source_accepts_attachment", return_value=False):
            refused = self._mail(
                [
                    ("10045.xml", _raw("fi30_simple_invoice.xml")),
                    ("10046.xml", _raw("fi30_multi_rate.xml")),
                    ("budget.xlsx", SPREADSHEET),
                ],
                "Refused then retried",
            )
        self.assertEqual(refused.state, "failed")
        before = self.Import.search([]).ids

        refused.action_retry()

        new = self.Import.search([("id", "not in", before)], order="id")
        self.assertEqual(len(new), 2)
        first, sibling = new
        self.assertEqual(self._email_files(first), {"10045.xml", "budget.xlsx"})
        self.assertEqual(self._email_files(sibling), {"10046.xml"})
        for record in new:
            emails = self._emails(record)
            self.assertEqual(len(emails), 1, record.name)
            self.assertIn("Please pay both by Friday.", str(emails.body))
            self.assertEqual(emails.subject, "Refused then retried")
            self.assertNotIn("tracker.example.test", str(emails.body))
            self.assertEqual(
                record.source_email_ref, "<mailctx-Refused-then-retried@example.test>"
            )
            self.assertNotIn(f'data-oe-id="{refused.id}"', self._chatter(record))
        self.assertIn(f'data-oe-id="{sibling.id}"', self._chatter(first))
        self.assertIn(f'data-oe-id="{first.id}"', self._chatter(sibling))
        self.assertIn("budget.xlsx", self._chatter(first))
        self.assertNotIn(self.sender, first.message_partner_ids)
        # ... and each bill made from them carries that email.
        for record in new:
            move = self._perform(record)
            self.assertEqual(len(self._bill_notes(move)), 1, record.name)

    # -- every bill-building path ----------------------------------------------

    def test_a_failed_import_then_reimported_gives_one_note(self):
        raw = _raw("fi30_simple_invoice.xml").replace(
            b"<InvoiceNumber>10045</InvoiceNumber>", b"<InvoiceNumber></InvoiceNumber>"
        )
        record = self._mail([("10045.xml", raw)], "Fails first")
        Job.load(self.env, record.queue_job_id.uuid).perform()
        record.invalidate_recordset()
        self.assertEqual(record.state, "failed")
        self.assertFalse(record.move_id)
        self.assertFalse(record.source_email_move_id, "no bill, no note")
        data = json.loads(record.extraction_data)
        data["invoice_number"] = "10045-B"
        record.extraction_data = json.dumps(data)
        record.action_reimport_from_json()
        self.assertEqual(record.state, "imported", record.error_message or "")
        self.assertEqual(len(self._bill_notes(record.move_id)), 1)

    def test_a_duplicate_never_posts_on_the_bill_it_points_at(self):
        original = self._mail(
            [("10045.xml", _raw("fi30_simple_invoice.xml"))], "Original"
        )
        bill = self._perform(original)
        again = self._mail(
            [("10045.xml", _raw("fi30_simple_invoice.xml"))], "Sent again"
        )
        Job.load(self.env, again.queue_job_id.uuid).perform()
        again.queue_job_id.sudo().state = "done"  # what the job runner records
        again.invalidate_recordset()
        self.assertEqual(again.state, "duplicate")
        self.assertEqual(again.duplicate_of_move_id, bill)
        self.assertEqual(len(self._bill_notes(bill)), 1)
        self.assertNotIn("Sent again", str(self._bill_notes(bill).body))
        # Imported anyway: its own bill gets its own email, once.
        again.action_override_duplicate()
        if again.state == "waiting":
            Job.load(self.env, again.queue_job_id.uuid).perform()
            again.invalidate_recordset()
        self.assertEqual(again.state, "imported", again.error_message or "")
        self.assertNotEqual(again.move_id, bill)
        notes = self._bill_notes(again.move_id)
        self.assertEqual(len(notes), 1)
        self.assertIn("Sent again", str(notes.body))
        self.assertEqual(len(self._bill_notes(bill)), 1)

    def test_a_person_outside_accounting_reads_the_note_on_a_bill(self):
        record = self._mail(
            [("10045.xml", _raw("fi30_simple_invoice.xml"))], "Readable note"
        )
        move = self._perform(record)
        reader = new_test_user(
            self.env,
            login="mailctx_readonly",
            groups="base.group_user,account.group_account_readonly",
        )
        note = self._bill_notes(move).with_user(reader)
        self.assertIn("Please pay both by Friday.", str(note.read(["body"])[0]["body"]))

    # -- the email on the bill -------------------------------------------------

    def _perform(self, record):
        self.assertTrue(record.queue_job_id, "the import is queued")
        Job.load(self.env, record.queue_job_id.uuid).perform()
        record.invalidate_recordset()
        self.assertEqual(record.state, "imported", record.error_message or "")
        return record.move_id

    def _bill_notes(self, move):
        return move.message_ids.filtered(
            lambda m: "The email this bill came in" in str(m.body)
        )

    def test_every_bill_of_an_email_carries_that_email_once(self):
        records = self._mail(
            [
                ("10045.xml", _raw("fi30_simple_invoice.xml")),
                ("10046.xml", _raw("fi30_multi_rate.xml")),
            ],
            "Bills by email",
        )
        for record in records:
            move = self._perform(record)
            note = self._bill_notes(move)
            self.assertEqual(len(note), 1, record.name)
            body = str(note.body)
            self.assertIn("Please pay both by Friday.", body)
            self.assertIn("laskutus@example.test", body)
            self.assertIn("Bills by email", body)
            self.assertNotIn("tracker.example.test", body)
            self.assertFalse(note.notification_ids)
            self.assertNotIn(self.sender, move.message_partner_ids)
            self.assertEqual(record.source_email_move_id, move)
            # Building again on the same bill adds nothing.
            record._import_log_source_email(move)
            self.assertEqual(len(self._bill_notes(move)), 1)

    def test_a_rebuilt_bill_gets_the_email_once(self):
        record = self._mail(
            [("10045.xml", _raw("fi30_simple_invoice.xml"))], "Rebuilt bill"
        )
        old = self._perform(record)
        self.assertEqual(len(self._bill_notes(old)), 1)
        other = self.env["account.move"].create(
            {"move_type": "in_invoice", "partner_id": self.vendor.id}
        )
        record._import_log_source_email(other)
        self.assertEqual(len(self._bill_notes(other)), 1)
        self.assertEqual(len(self._bill_notes(old)), 1)

    def test_an_uploaded_import_puts_no_email_on_its_bill(self):
        journal = ensure_purchase_journal(self.env, self.company)
        attachment = self.env["ir.attachment"].create(
            {
                "name": "10045.xml",
                "raw": _raw("fi30_simple_invoice.xml"),
                "res_model": "account.journal",
                "res_id": journal.id,
            }
        )
        action = journal.with_context(
            default_move_type="in_invoice", default_journal_id=journal.id
        ).create_document_from_attachment(attachment.ids)
        record = self.Import.browse(action["res_id"]) if action.get("res_id") else self.Import.search(action["domain"])
        move = self._perform(record)
        self.assertFalse(self._bill_notes(move))

    def test_an_oversized_email_is_shortened_on_the_bill_only(self):
        long_text = "<p>" + ("forwarded thread line. " * 6000) + "</p>"
        record = self._mail(
            [("10045.xml", _raw("fi30_simple_invoice.xml"))], "Long thread", body=long_text
        )
        move = self._perform(record)
        note = self._bill_notes(move)
        self.assertIn(self.env._(SHORTENED_MARK), str(note.body))
        self.assertLess(len(str(note.body)), 102000)
        self.assertEqual(str(self._emails(record).body).count("forwarded thread line."), 6000)

    # -- nobody is notified, nobody becomes a follower -------------------------

    def test_the_copies_notify_nobody_and_add_no_follower(self):
        records = self._mail(
            [
                ("10045.xml", _raw("fi30_simple_invoice.xml")),
                ("10046.xml", _raw("fi30_multi_rate.xml")),
            ],
            "Quiet",
        )
        for record in records:
            self.assertNotIn(self.sender, record.message_partner_ids, record.name)
        copy = self._emails(records[1])
        self.assertTrue(copy)
        self.assertFalse(copy.notification_ids)
        self.assertFalse(copy.partner_ids)
