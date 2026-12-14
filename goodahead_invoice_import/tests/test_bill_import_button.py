# Copyright 2026 Goodahead Oy
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""The bill opens the import that made it: an Accountant sees one button for
the record that made the bill; a bill nobody imported, or one a duplicate
only points at, has none; and a person outside accounting still opens every
invoice without an access error."""

from odoo.tests import TransactionCase, new_test_user, tagged

from .common import ensure_purchase_journal


@tagged("post_install", "-at_install")
class TestBillImportButton(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        ensure_purchase_journal(cls.env, cls.company)
        cls.Import = cls.env["goodahead.invoice.import"]
        cls.vendor = cls.env["res.partner"].create({"name": "Example Vendor Oy"})
        cls.accountant = new_test_user(
            cls.env,
            login="mailctx_accountant",
            groups="base.group_user,account.group_account_invoice",
            company_id=cls.company.id,
            company_ids=[cls.company.id],
        )

    def _bill(self, company=None):
        company = company or self.company
        return self.env["account.move"].with_company(company).create(
            {"move_type": "in_invoice", "partner_id": self.vendor.id, "company_id": company.id}
        )

    def _import(self, company=None, **values):
        return self.Import._create_for_source(
            "upload", company or self.company, [], dict(values, name="10045.pdf")
        )

    def test_the_bill_opens_the_import_that_made_it(self):
        bill = self._bill()
        record = self._import()
        record.move_id = bill
        as_accountant = bill.with_user(self.accountant)
        self.assertEqual(as_accountant.goodahead_import_id, record)
        action = as_accountant.action_open_goodahead_import()
        self.assertEqual(action["res_model"], "goodahead.invoice.import")
        self.assertEqual(action["res_id"], record.id)

    def test_a_bill_nobody_imported_has_no_import(self):
        self.assertFalse(self._bill().with_user(self.accountant).goodahead_import_id)

    def test_a_duplicate_pointing_at_the_bill_is_not_its_import(self):
        bill = self._bill()
        self._import(duplicate_of_move_id=bill.id)
        self.assertFalse(bill.with_user(self.accountant).goodahead_import_id)
        maker = self._import()
        maker.move_id = bill
        bill.invalidate_recordset(["goodahead_import_id"])  # a fresh form load
        self.assertEqual(bill.with_user(self.accountant).goodahead_import_id, maker)

    def test_another_company_s_import_is_not_found(self):
        other = self.env["res.company"].create({"name": "Other Example Oy"})
        ensure_purchase_journal(self.env, other)
        bill = self._bill(other)
        record = self._import(company=other)
        record.move_id = bill
        self.accountant.write({"company_ids": [(4, other.id)]})
        seen = bill.with_user(self.accountant).with_context(
            allowed_company_ids=[self.company.id]
        )
        self.assertFalse(seen.sudo(False).goodahead_import_id)

    def test_the_button_is_in_the_accountant_s_bill_form(self):
        form = self.env.ref("account.view_move_form").id
        arch = self.env["account.move"].with_user(self.accountant).get_view(form, "form")["arch"]
        self.assertIn('name="action_open_goodahead_import"', arch)

    def test_a_person_outside_accounting_opens_invoices_without_an_error(self):
        group = (
            self.env.ref("sales_team.group_sale_salesman", raise_if_not_found=False)
            or self.env.ref("purchase.group_purchase_user", raise_if_not_found=False)
            # Opens every bill read-only, and may not see imports.
            or self.env.ref("account.group_account_readonly")
        )
        seller = new_test_user(
            self.env,
            login="mailctx_seller",
            groups="base.group_user," + group.get_external_id()[group.id],
            company_id=self.company.id,
            company_ids=[self.company.id],
        )
        bill = self._bill()
        self._import().move_id = bill
        Move = self.env["account.move"].with_user(seller)
        view = Move.get_view(self.env.ref("account.view_move_form").id, "form")
        self.assertNotIn("goodahead_import_id", view["arch"])
        self.assertNotIn("action_open_goodahead_import", view["arch"])
        # `models` lists the fields of every group; the client gets them
        # through `fields_get`, which drops what this person may not read.
        fields_shown = list(Move.fields_get(list(view["models"]["account.move"])))
        self.assertNotIn("goodahead_import_id", fields_shown)
        bill.with_user(seller).read(fields_shown)
