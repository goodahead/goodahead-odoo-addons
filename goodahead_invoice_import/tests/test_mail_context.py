# Copyright 2026 Goodahead Oy
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""The email as an import record and a bill show it: one cleaner for every
copy, so no copy fetches a picture from outside, shows a broken one, or
floods a bill."""

from unittest.mock import patch

from odoo.tests import TransactionCase, tagged

from odoo.addons.goodahead_invoice_import.adapters.mail_context import (
    PICTURE_MARK,
    SHORTENED_MARK,
    email_display,
)


@tagged("post_install", "-at_install")
class TestMailContextDisplay(TransactionCase):
    # An environment: the marks are translated.

    def _show(self, body, **kwargs):
        return str(
            email_display(
                self.env,
                "Supplier <ap@vendor.example.test>",
                "Invoices for November",
                "2026-12-04 09:12",
                body,
                **kwargs,
            )
        )

    def test_the_header_names_sender_date_and_subject(self):
        shown = self._show("<p>Hello</p>")
        self.assertIn("ap@vendor.example.test", shown)
        self.assertIn("Invoices for November", shown)
        self.assertIn("2026-12-04 09:12", shown)
        self.assertIn("Hello", shown)

    def test_a_remote_picture_is_never_fetched(self):
        shown = self._show(
            '<p>Hi<img src="https://tracker.example.test/p.gif" width="1" height="1"/></p>'
            '<div style="background:url(https://tracker.example.test/bg.png)">x</div>'
        )
        self.assertNotIn("tracker.example.test", shown)
        self.assertIn(self.env._(PICTURE_MARK), shown)

    def test_it_translates_without_a_request_or_a_frame_to_guess_from(self):
        """Ship-run finding: from the fetchmail cron a lazy string has no
        request and no caller frame to read its language from, and `str()`
        on it raised, refusing the email. Every label goes through env._."""
        with patch(
            "odoo.tools.translate._get_lang",
            side_effect=AssertionError("language guessed from the stack"),
        ):
            pictured = self._show('<p>Hi <img src="cid:x"/></p>')
            shortened = self._show("<p>long</p>" * 10, limit=3)
        self.assertIn(self.env._(PICTURE_MARK), pictured)
        self.assertIn(self.env._(SHORTENED_MARK), shortened)

    def test_media_and_style_tricks_load_nothing(self):
        """Review finding: the sanitizer keeps media with their `src`, and an
        `image-set(` style passes a `url(` check."""
        shown = self._show(
            '<p>Hi</p><video src="https://tracker.example.test/v.mp4"></video>'
            '<audio><source src="https://tracker.example.test/a.mp3"/></audio>'
            "<div style=\"background-image: image-set('https://tracker.example.test/s.gif' 1x)\">x</div>"
            '<table background="https://tracker.example.test/t.gif"><tr><td>cell</td></tr></table>'
        )
        self.assertNotIn("tracker.example.test", shown)
        self.assertNotIn("<video", shown)
        self.assertNotIn("<audio", shown)
        self.assertIn("cell", shown)
        self.assertIn(self.env._(PICTURE_MARK), shown)

    def test_markup_heavy_text_under_the_limit_is_not_called_shortened(self):
        """Review finding: the limit counts the text, not the markup."""
        body = "".join(
            '<p style="margin:0;font-family:Calibri;color:#1f497d">line %s</p>' % i
            for i in range(2000)
        )
        self.assertGreater(len(body), 100000)
        shown = self._show(body, limit=100000)
        self.assertNotIn(self.env._(SHORTENED_MARK), shown)
        self.assertIn("line 1999", shown)

    def test_an_embedded_picture_is_marked_not_broken(self):
        shown = self._show('<p>Logo <img src="cid:logo123"/></p>')
        self.assertNotIn("cid:", shown)
        self.assertNotIn("<img", shown)
        self.assertIn(self.env._(PICTURE_MARK), shown)

    def test_scripts_are_removed(self):
        shown = self._show("<p>ok</p><script>alert(1)</script>")
        self.assertNotIn("<script", shown)
        self.assertNotIn("alert(1)", shown)

    def test_an_email_without_text_shows_the_header_only(self):
        shown = self._show("   ")
        self.assertIn("Invoices for November", shown)
        self.assertNotIn(self.env._(PICTURE_MARK), shown)
        self.assertNotIn(self.env._(SHORTENED_MARK), shown)
        self.assertEqual(self._show(False), shown)

    def test_an_oversized_text_is_capped_with_a_mark(self):
        body = "<p>" + ("forwarded thread line. " * 50000) + "</p>"
        self.assertGreater(len(body), 1000000)
        shown = self._show(body, limit=100000)
        self.assertIn(self.env._(SHORTENED_MARK), shown)
        self.assertLessEqual(len(shown), 100000 + 2000)

    def test_without_a_limit_the_full_text_is_kept(self):
        body = "<p>" + ("line " * 30000) + "</p>"
        shown = self._show(body)
        self.assertNotIn(self.env._(SHORTENED_MARK), shown)
        self.assertEqual(shown.count("line"), 30000)

    def test_the_body_alone_has_no_header(self):
        shown = str(email_display(self.env, "a@b.example.test", "S", "D", "<p>Text</p>", with_header=False))
        self.assertIn("Text", shown)
        self.assertNotIn("a@b.example.test", shown)


@tagged("post_install", "-at_install")
class TestMailContextFields(TransactionCase):
    """The schema the mail context needs (data-model.md): the email's
    message id and the bill that got the email on the record, and a fast
    lookup from a bill to its record."""

    def test_the_record_keeps_the_email_id_and_the_bill_that_got_it(self):
        fields = self.env["goodahead.invoice.import"]._fields
        self.assertEqual(fields["source_email_ref"].type, "char")
        self.assertFalse(fields["source_email_ref"].copy)
        self.assertEqual(fields["source_email_move_id"].comodel_name, "account.move")
        self.assertEqual(fields["source_email_move_id"].ondelete, "set null")
        self.assertFalse(fields["source_email_move_id"].copy)

    def test_the_bill_link_is_indexed(self):
        self.assertTrue(self.env["goodahead.invoice.import"]._fields["move_id"].index)
        self.env.cr.execute(
            "SELECT 1 FROM pg_indexes WHERE tablename = 'goodahead_invoice_import' "
            "AND indexdef LIKE '%%(move_id)%%'"
        )
        self.assertTrue(self.env.cr.fetchone(), "no index on goodahead_invoice_import.move_id")
