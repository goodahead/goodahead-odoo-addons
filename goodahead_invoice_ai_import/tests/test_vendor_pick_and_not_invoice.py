# Copyright 2026 Goodahead Oy
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

"""Two gaps found on live bills, end to end (only the paid reading is mocked).

1. A vendor the import did not recognise ("ZZ Pick Vendor" printed, "ZZ Pick
   Vendor AB" in the ledger) is picked by a person from the candidates. The
   lines must then get their products from the vendor's price list, keeping the
   invoice's figures, and the printed name is remembered so the vendor's next
   bill is recognised at import, products included.
2. A document that is not a bill (an order confirmation, a contract) must not
   become a bill: its record stops as "Not an invoice" until a person closes it
   or bills it anyway.

Invented data throughout.
"""

import json
from unittest.mock import patch

import psycopg2

from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged

from odoo.addons.queue_job.exception import RetryableJobError
from odoo.addons.queue_job.job import Job

from odoo.addons.goodahead_invoice_import.adapters.ubl_generator import (
    generate_peppol_invoice_xml,
)
from odoo.addons.goodahead_invoice_import.lib import import_record as lifecycle

from ..lib.claude_client import LOCALE_US, build_system_prompt


@tagged("post_install", "-at_install")
class TestVendorPickAndNotInvoice(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(context=dict(cls.env.context, tracking_disable=True))
        cls.company = cls.env.company
        cls.company.claude_api_key = "test-key"
        cls.Import = cls.env["goodahead.invoice.import"]
        cls.Identifier = cls.env["goodahead.partner.identifier"]
        cls.tax = cls.env["account.tax"].search(
            [
                ("type_tax_use", "=", "purchase"),
                ("amount_type", "=", "percent"),
                ("amount", "=", 25.5),
                ("company_id", "=", cls.company.id),
            ],
            limit=1,
        ) or cls.env["account.tax"].create(
            {
                "name": "ZZ Pick 25.5% Purchase",
                "type_tax_use": "purchase",
                "amount_type": "percent",
                "amount": 25.5,
                "company_id": cls.company.id,
            }
        )
        cls.vendor = cls.env["res.partner"].create(
            {"name": "ZZ Pick Vendor AB", "is_company": True, "supplier_rank": 1}
        )
        cls.chair = cls.env["product.product"].create(
            {"name": "ZZ Pick Chair", "default_code": "OUR-CHAIR"}
        )
        cls.env["product.supplierinfo"].create(
            {
                "partner_id": cls.vendor.id,
                "product_tmpl_id": cls.chair.product_tmpl_id.id,
                "product_code": "ZZP-100",
            }
        )

    # -- helpers ---------------------------------------------------------------

    def _extracted(self, number="ZZP-1", kind=None, seller_name="ZZ Pick Vendor"):
        data = {
            "type": "Invoice",
            "invoice_number": number,
            "issue_date": "2026-11-20",
            "due_date": "2026-12-20",
            "currency": "EUR",
            "seller": {"name": seller_name, "country_code": "SE"},
            "buyer": {"name": self.company.name, "country_code": "FI"},
            "lines": [
                {
                    "product_code": "ZZP-100",
                    "name": "Dining chair, oak",
                    "quantity": 4.0,
                    "unit_code": "C62",
                    "price_unit": 37.5,
                    "line_total": 150.0,
                    "tax_percent": 25.5,
                    "tax_amount": 38.25,
                    "tax_category": "S",
                },
                {
                    "product_code": "ZZP-999",
                    "name": "Freight",
                    "quantity": 1.0,
                    "unit_code": "C62",
                    "price_unit": 50.0,
                    "line_total": 50.0,
                    "tax_percent": 25.5,
                    "tax_amount": 12.75,
                    "tax_category": "S",
                },
            ],
            "tax_subtotals": [
                {"tax_percent": 25.5, "taxable_amount": 200.0, "tax_amount": 51.0,
                 "tax_category": "S"}
            ],
            "totals": {
                "line_extension": 200.0,
                "tax_exclusive": 200.0,
                "tax_inclusive": 251.0,
                "payable": 251.0,
            },
        }
        if kind:
            data["document_kind"] = kind
        return data

    def _new_record(self):
        attachment = self.env["ir.attachment"].create(
            {"name": "zz.pdf", "raw": b"%PDF-1.4 fake", "mimetype": "application/pdf"}
        )
        return self.Import.create(
            {"name": "zz.pdf", "company_id": self.company.id,
             "pdf_attachment_id": attachment.id}
        )

    def _import(self, extracted):
        record = self._new_record()
        self._run(record, extracted)
        return record

    def _run(self, record, extracted):
        """One run of the import job, the paid reading mocked."""
        xml = None if lifecycle.not_a_bill_kind(extracted) else generate_peppol_invoice_xml(extracted)
        result = {
            "extracted": extracted,
            "usage": {"input_tokens": 1, "output_tokens": 1},
            "model_name": "test-model",
            "xml_bytes": xml,
        }
        with patch.object(
            type(self.env["account.move"]), "_ai_extract_and_generate_ubl", return_value=result
        ):
            record._process_import()

    def _lines(self, move):
        return move.invoice_line_ids.filtered(lambda line: line.display_type == "product")

    def _pick(self, move, partner):
        candidate = self.env["goodahead.vendor.candidate"]._build_for_move(
            move,
            [{"partner": partner, "reason": "name", "bill_count": 0, "archived": False}],
        )
        candidate.action_use_this()

    # -- 1. the vendor picked by a person ------------------------------------------

    def test_an_unrecognised_vendor_leaves_the_lines_without_products(self):
        record = self._import(self._extracted())
        move = record.move_id
        self.assertEqual(record.state, "imported")
        self.assertFalse(move.partner_id)
        self.assertFalse(self._lines(move).product_id)
        self.assertFalse(move.ai_can_match_products, "no vendor, nothing to look up")

    def test_picking_the_vendor_matches_the_products_and_keeps_the_figures(self):
        move = self._import(self._extracted()).move_id
        before = {
            line.name: (line.quantity, line.price_unit, line.tax_ids, line.price_subtotal)
            for line in self._lines(move)
        }
        total = move.amount_total
        self._pick(move, self.vendor)

        self.assertEqual(move.partner_id, self.vendor)
        chair_line = self._lines(move).filtered(lambda line: line.product_id)
        self.assertEqual(chair_line.product_id, self.chair)
        self.assertEqual(len(chair_line), 1, "freight has no price list row")
        for line in self._lines(move):
            self.assertEqual(
                (line.quantity, line.price_unit, line.tax_ids, line.price_subtotal),
                before[line.name],
                line.name,
            )
        self.assertEqual(move.amount_total, total)
        bodies = " ".join(move.message_ids.mapped("body"))
        self.assertIn("1 of 2 lines", bodies)

    def test_picking_the_vendor_remembers_the_printed_name(self):
        move = self._import(self._extracted()).move_id
        self._pick(move, self.vendor)
        rows = self.Identifier.search([("partner_id", "=", self.vendor.id), ("kind", "=", "name")])
        self.assertEqual(rows.mapped("value"), ["zz pick vendor"])

        # The vendor's next bill is recognised at import, products included.
        record = self._import(self._extracted(number="ZZP-2", seller_name="ZZ  PICK vendor"))
        self.assertEqual(record.move_id.partner_id, self.vendor)
        self.assertEqual(
            self._lines(record.move_id).filtered("product_id").product_id, self.chair
        )

    def test_a_name_equal_to_the_vendors_own_is_not_stored(self):
        move = self._import(self._extracted(seller_name="Nobody Known Oy")).move_id
        self.assertFalse(move._ai_learn_printed_name(self.vendor, {"seller": {"name": "zz pick vendor ab"}}))
        self.assertFalse(move._ai_learn_printed_name(self.vendor, {"seller": {"name": "AB"}}))

    def test_a_name_learned_for_two_vendors_matches_neither(self):
        other = self.env["res.partner"].create({"name": "ZZ Other Vendor Oy", "is_company": True})
        self.Identifier.create([
            {"partner_id": self.vendor.id, "kind": "name", "value": "zz shared print"},
            {"partner_id": other.id, "kind": "name", "value": "zz shared print"},
        ])
        Partner = self.env["res.partner"]
        self.assertFalse(Partner._ai_vendor_by_name_alias("ZZ Shared Print"))
        self.assertFalse(Partner._ai_find_vendor({"name": "ZZ Shared Print"}))

    def test_match_products_button_after_the_vendor_was_set_by_hand(self):
        move = self._import(self._extracted()).move_id
        move.partner_id = self.vendor
        self.assertTrue(move.ai_can_match_products)
        move.action_ai_match_products()
        self.assertEqual(self._lines(move).filtered("product_id").product_id, self.chair)
        # Freight stays without a product, so the offer stays; pressing it
        # again changes nothing.
        move.action_ai_match_products()
        self.assertEqual(len(self._lines(move).filtered("product_id")), 1)

    def test_lines_with_the_same_label_keep_their_own_codes(self):
        """Two "Item" rows (ZZP-100, ZZP-200); the first line already has its
        product. The second must get ZZP-200's product, not ZZP-100's."""
        table = self.env["product.product"].create({"name": "ZZ Pick Table"})
        self.env["product.supplierinfo"].create(
            {"partner_id": self.vendor.id, "product_tmpl_id": table.product_tmpl_id.id,
             "product_code": "ZZP-200"}
        )
        data = self._extracted(number="ZZP-SAME")
        data["lines"][0]["name"] = data["lines"][1]["name"] = "Item"
        data["lines"][1]["product_code"] = "ZZP-200"
        move = self._import(data).move_id
        first, second = self._lines(move).sorted(lambda line: (line.sequence, line.id))
        first.write({"product_id": self.chair.id, "name": first.name,
                     "price_unit": first.price_unit, "quantity": first.quantity})
        move.partner_id = self.vendor
        matched, _without = move._ai_match_products_from_vendor()
        self.assertEqual(matched, second)
        self.assertEqual(second.product_id, table)

    def test_a_renamed_line_is_left_for_a_person(self):
        """The first "Item" line was renamed: nothing says which document row
        it is any more, so it gets no product (no matching by position,
        review finding). A line that keeps a label naming its row, the coded
        "[ZZP-200] Item", still gets the table."""
        table = self.env["product.product"].create({"name": "ZZ Pick Table 2"})
        self.env["product.supplierinfo"].create(
            {"partner_id": self.vendor.id, "product_tmpl_id": table.product_tmpl_id.id,
             "product_code": "ZZP-200"}
        )
        data = self._extracted(number="ZZP-RENAMED")
        data["lines"][0]["name"] = data["lines"][1]["name"] = "Item"
        data["lines"][1]["product_code"] = "ZZP-200"
        move = self._import(data).move_id
        first, second = self._lines(move).sorted(lambda line: (line.sequence, line.id))
        first.name = "Renamed by hand"
        move.partner_id = self.vendor
        move._ai_match_products_from_vendor()
        self.assertFalse(first.product_id)
        if second.name == "[ZZP-200] Item":
            self.assertEqual(second.product_id, table)
            return
        # A core that labels as printed: "Item" is one line against two rows
        # with different codes, so the order no longer says which it is.
        self.assertFalse(second.product_id)

    def test_a_deleted_line_does_not_shift_the_others(self):
        """Two "Item" rows (ZZP-100, ZZP-200) and the first bill line was
        deleted. The line is never given the chair of the deleted line.

        18.0 builds differ. Newer ones label the line "[ZZP-200] Item", which
        names its row: it gets the table. Older ones label both lines "Item",
        so neither the label nor the position says which row the line is: it
        is left without a product."""
        table = self.env["product.product"].create({"name": "ZZ Pick Table 3"})
        self.env["product.supplierinfo"].create(
            {"partner_id": self.vendor.id, "product_tmpl_id": table.product_tmpl_id.id,
             "product_code": "ZZP-200"}
        )
        data = self._extracted(number="ZZP-DELETED")
        data["lines"][0]["name"] = data["lines"][1]["name"] = "Item"
        data["lines"][1]["product_code"] = "ZZP-200"
        move = self._import(data).move_id
        first, second = self._lines(move).sorted(lambda line: (line.sequence, line.id))
        self.assertIn(second.name, ("Item", "[ZZP-200] Item"))
        coded = second.name == "[ZZP-200] Item"
        move.write({"invoice_line_ids": [Command.unlink(first.id)]})
        move.partner_id = self.vendor
        matched, without = move._ai_match_products_from_vendor()
        self.assertEqual(without, 1)
        if coded:
            self.assertEqual(matched, second)
            self.assertEqual(second.product_id, table)
            return
        self.assertFalse(matched)
        self.assertFalse(second.product_id)

    def test_shared_labels_pair_in_order_while_no_line_is_missing(self):
        """Two "Item" rows (ZZP-100, ZZP-200) and both bill lines still
        there: they pair in order, so the second line gets its own row's
        product, the table."""
        table = self.env["product.product"].create({"name": "ZZ Pick Table 4"})
        self.env["product.supplierinfo"].create(
            {"partner_id": self.vendor.id, "product_tmpl_id": table.product_tmpl_id.id,
             "product_code": "ZZP-200"}
        )
        data = self._extracted(number="ZZP-SHARED")
        data["lines"][0]["name"] = data["lines"][1]["name"] = "Item"
        data["lines"][1]["product_code"] = "ZZP-200"
        move = self._import(data).move_id
        second = self._lines(move).sorted(lambda line: (line.sequence, line.id))[1]
        self.assertFalse(second.product_id)
        move.partner_id = self.vendor
        move._ai_match_products_from_vendor()
        self.assertEqual(second.product_id, table)

    def test_an_edited_line_never_takes_the_row_of_a_line_still_labelled(self):
        """The table line was renamed and moved above the chair line. The
        chair line still carries its label, so it keeps its row, and the
        renamed line never gets the chair (review finding)."""
        table = self.env["product.product"].create({"name": "ZZ Pick Table 5"})
        self.env["product.supplierinfo"].create(
            {"partner_id": self.vendor.id, "product_tmpl_id": table.product_tmpl_id.id,
             "product_code": "ZZP-200"}
        )
        data = self._extracted(number="ZZP-EDITED")
        data["lines"][1]["name"] = "Table"
        data["lines"][1]["product_code"] = "ZZP-200"
        move = self._import(data).move_id
        chair_line, table_line = self._lines(move).sorted(lambda line: (line.sequence, line.id))
        table_line.write({"name": "Office table", "sequence": chair_line.sequence - 1})
        move.partner_id = self.vendor
        move._ai_match_products_from_vendor()
        self.assertEqual(chair_line.product_id, self.chair)
        self.assertNotEqual(table_line.product_id, self.chair)

    def test_a_product_printed_on_several_lines_matches_after_one_is_deleted(self):
        """The same chair on two lines, and one line was deleted. Rows with
        the same codes give the same product, so the line left gets it
        whatever was deleted around it."""
        data = self._extracted(number="ZZP-REPEAT")
        data["lines"][1]["name"] = data["lines"][0]["name"]
        data["lines"][1]["product_code"] = data["lines"][0]["product_code"]
        move = self._import(data).move_id
        first, second = self._lines(move).sorted(lambda line: (line.sequence, line.id))
        move.write({"invoice_line_ids": [Command.unlink(first.id)]})
        move.partner_id = self.vendor
        matched, without = move._ai_match_products_from_vendor()
        self.assertEqual(without, 1)
        self.assertEqual(matched, second)
        self.assertEqual(second.product_id, self.chair)

    def test_codes_differing_only_in_spacing_stay_two_products(self):
        """"ZZP 12" and "ZZP  12" print the same label but are two products in
        the vendor's price list: each line gets its own (review finding)."""
        one = self.env["product.product"].create({"name": "ZZ Pick Spaced 1"})
        two = self.env["product.product"].create({"name": "ZZ Pick Spaced 2"})
        for product, code in ((one, "ZZP 12"), (two, "ZZP  12")):
            self.env["product.supplierinfo"].create(
                {"partner_id": self.vendor.id, "product_tmpl_id": product.product_tmpl_id.id,
                 "product_code": code}
            )
        data = self._extracted(number="ZZP-SPACED")
        data["lines"][0]["name"] = data["lines"][1]["name"] = "Item"
        data["lines"][0]["product_code"] = "ZZP 12"
        data["lines"][1]["product_code"] = "ZZP  12"
        move = self._import(data).move_id
        first, second = self._lines(move).sorted(lambda line: (line.sequence, line.id))
        move.partner_id = self.vendor
        move._ai_match_products_from_vendor()
        self.assertEqual(first.product_id, one)
        self.assertEqual(second.product_id, two)

    def test_an_added_line_never_takes_the_row_of_a_deleted_one(self):
        """The table line was deleted and a delivery charge added in its
        place: the bill has as many lines as the document again, and still
        the delivery charge is not the table (review finding)."""
        table = self.env["product.product"].create({"name": "ZZ Pick Table 6"})
        self.env["product.supplierinfo"].create(
            {"partner_id": self.vendor.id, "product_tmpl_id": table.product_tmpl_id.id,
             "product_code": "ZZP-200"}
        )
        data = self._extracted(number="ZZP-ADDED")
        data["lines"][1]["name"] = "Table"
        data["lines"][1]["product_code"] = "ZZP-200"
        move = self._import(data).move_id
        chair_line, table_line = self._lines(move).sorted(lambda line: (line.sequence, line.id))
        move.write({"invoice_line_ids": [
            Command.unlink(table_line.id),
            Command.create({"name": "Delivery charge", "quantity": 1, "price_unit": 10.0,
                            "sequence": table_line.sequence}),
        ]})
        move.partner_id = self.vendor
        move._ai_match_products_from_vendor()
        delivery = self._lines(move).filtered(lambda line: line.name == "Delivery charge")
        self.assertEqual(chair_line.product_id, self.chair)
        self.assertFalse(delivery.product_id)

    def test_a_printed_name_differing_only_in_punctuation_is_learned(self):
        """Core's name match keeps the period, so "ZZ Pick Vendor AB." would
        miss the vendor next time unless it is remembered."""
        move = self._import(self._extracted(seller_name="Nobody Known Oy")).move_id
        self.assertTrue(move._ai_learn_printed_name(self.vendor, {"seller": {"name": "ZZ Pick Vendor AB."}}))
        self.assertEqual(
            self.env["res.partner"]._ai_vendor_by_name_alias("ZZ Pick Vendor AB."), self.vendor
        )

    def test_a_code_two_products_carry_matches_neither(self):
        twin = self.env["product.product"].create({"name": "ZZ Pick Chair twin"})
        self.env["product.supplierinfo"].create(
            {"partner_id": self.vendor.id, "product_tmpl_id": twin.product_tmpl_id.id,
             "product_code": "ZZP-100"}
        )
        move = self._import(self._extracted()).move_id
        move.partner_id = self.vendor
        matched, without = move._ai_match_products_from_vendor()
        self.assertFalse(matched)
        self.assertEqual(without, 2)

    def test_another_vendors_price_list_is_not_used(self):
        stranger = self.env["res.partner"].create({"name": "ZZ Stranger Oy", "is_company": True})
        move = self._import(self._extracted()).move_id
        move.partner_id = stranger
        matched, _without = move._ai_match_products_from_vendor()
        self.assertFalse(matched)

    def test_a_bill_that_is_not_draft_is_not_touched(self):
        move = self._import(self._extracted()).move_id
        move.partner_id = self.vendor
        move.button_cancel()
        self.assertFalse(move.ai_can_match_products)
        matched, _without = move._ai_match_products_from_vendor()
        self.assertFalse(matched)
        self.assertFalse(self._lines(move).product_id)

    # -- 2. documents that are not bills ---------------------------------------------

    def test_an_order_confirmation_gets_no_bill(self):
        data = self._extracted(number="OC-1", kind="order_confirmation")
        del data["totals"]
        record = self._import(data)
        self.assertEqual(record.state, "not_invoice")
        self.assertEqual(record.not_invoice_kind, "order_confirmation")
        self.assertFalse(record.move_id)
        self.assertFalse(
            self.env["account.move"].search([("ref", "=", "OC-1"), ("move_type", "=", "in_invoice")])
        )
        self.assertEqual(json.loads(record.extraction_data)["document_kind"], "order_confirmation")
        self.assertIn("Order confirmation", " ".join(record.message_ids.mapped("body")))

    def test_every_not_a_bill_kind_stops_and_an_invoice_does_not(self):
        for index, kind in enumerate(lifecycle.NOT_A_BILL_KINDS):
            with self.subTest(kind=kind):
                record = self._import(self._extracted(number=f"NB-{index}", kind=kind))
                self.assertEqual(record.state, "not_invoice")
                self.assertFalse(record.move_id)
        for kind in ("invoice", "credit_note", None, "something new"):
            with self.subTest(kind=kind):
                data = self._extracted(number=f"BILL-{kind}", kind=kind)
                if kind == "credit_note":
                    data["type"] = "CreditNote"
                record = self._import(data)
                self.assertEqual(record.state, "imported", record.error_message)

    def test_not_an_invoice_is_unsettled_and_needs_attention(self):
        record = self._import(self._extracted(number="OC-2", kind="contract"))
        self.assertIn(
            record, self.Import.search(self.Import._systray_attention_domain())
        )
        _count, items = self.Import._systray_attention_items()
        item = next(item for item in items if item["id"] == record.id)
        self.assertEqual(item["error"], "Not an invoice: Contract")
        record.action_close_without_bill("order confirmation, not a bill")
        self.assertEqual(record.state, "closed")

    def test_create_bill_anyway(self):
        record = self._import(self._extracted(number="PF-1", kind="proforma_invoice"))
        record.action_import_not_invoice()
        self.assertEqual(record.state, "imported", record.error_message)
        self.assertTrue(record.not_invoice_override)
        self.assertTrue(record.move_id)
        with self.assertRaises(UserError):
            record.action_import_not_invoice()

    def test_a_retried_bill_anyway_is_billed_from_a_new_reading(self):
        """Billed anyway, the bill failed, and Retry reads the PDF again: the
        reading still says pro forma and brings no document, which the import
        then generates instead of failing again."""
        record = self._import(self._extracted(number="PF-2", kind="proforma_invoice"))
        record.write({"not_invoice_override": True, "state": "failed"})
        self._run(record, self._extracted(number="PF-2", kind="proforma_invoice"))
        self.assertEqual(record.state, "imported", record.error_message)
        self.assertTrue(record.move_id)

    # -- 3. two imports writing the same row at once ----------------------------------

    def _serialization_failure(self, *args, **kwargs):
        raise psycopg2.errors.SerializationFailure("could not serialize access due to concurrent update")

    def test_a_concurrent_update_retries_the_job_instead_of_failing(self):
        Model = type(self.Import)
        in_job, in_request = self._new_record(), self._new_record()
        with patch.object(Model, "_import_einvoice_references", self._serialization_failure):
            # A queue job: retried by queue_job, within the job's retries.
            with self.assertRaises(RetryableJobError):
                self._run(in_job.with_context(job_uuid="zz-job"), self._extracted(number="CC-1"))
            # A request (re-import button): the server retries the request.
            with self.assertRaises(psycopg2.errors.SerializationFailure):
                self._run(in_request, self._extracted(number="CC-2"))
        for record in in_job | in_request:
            self.assertNotEqual(record.state, "failed", "nothing is wrong with the document")

    def _last_try(self, record):
        """``record`` as its job's last try runs it: an AI reading's job has
        one try (max_retries 1), so its first try is its last."""
        job = Job(record._process_import, max_retries=1)
        job.store()
        return record.with_context(job_uuid=job.uuid)

    def test_a_concurrent_update_on_the_last_try_fails_the_import_with_a_reason(self):
        """No try left: the import says why it stopped, instead of a failed job
        behind an import that still shows waiting."""
        Model = type(self.Import)
        record = self._new_record()
        with patch.object(Model, "_import_create_and_decode", self._serialization_failure):
            self._run(self._last_try(record), self._extracted(number="CC-3"))
        self.assertEqual(record.state, "failed")
        self.assertEqual(record.failure_kind, "interrupted")
        self.assertIn("at the same time", record.error_message)
        self.assertFalse(record.move_id)

    def test_a_concurrent_update_after_the_bill_on_the_last_try_fails_the_import(self):
        """The bill was built and post-processing hit the conflict on the last
        try: the import is failed and names the bill, as any other
        post-processing failure."""
        Model = type(self.Import)
        record = self._new_record()
        with patch.object(Model, "_import_einvoice_references", self._serialization_failure):
            self._run(self._last_try(record), self._extracted(number="CC-4"))
        self.assertEqual(record.state, "failed")
        self.assertTrue(record.move_id)
        self.assertIn(f"vendor bill id {record.move_id.id}", record.error_message)

    def test_the_prompt_asks_what_the_document_is(self):
        prompt = build_system_prompt(LOCALE_US)
        self.assertIn("DOCUMENT KIND", prompt)
        self.assertIn('"document_kind"', prompt)
        for kind in lifecycle.NOT_A_BILL_KINDS:
            self.assertIn(f'"{kind}"', prompt)
        self.assertIn('"invoice"', prompt)
        self.assertIn('"credit_note"', prompt)
