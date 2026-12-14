# Copyright 2026 Goodahead Oy
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

from odoo import models
from odoo.fields import Domain


class ProductProduct(models.Model):
    """Narrow core's product lookup to the known vendor on AI-decoded bills.

    The supplierinfo domain must stay row-scoped: vendor and code have to
    match on the same ``product.supplierinfo`` row, or a product with rows
    (VendorA, "111") and (VendorB, "XXX") would match VendorA quoting "XXX".

    Only the legacy core calls ``_get_product_domain_search_order``; search-plan
    cores have no caller for it, so this override is inert there and
    ``account.edi.ubl._import_ubl_retrieve_products_search_plan`` does the same
    narrowing.
    """

    _inherit = "product.product"

    def _ai_vendor_supplierinfo_domain(self, vendor_partner_id, product_codes):
        """Row-scoped supplierinfo domain, or None.

        Kept as one ``any`` leaf so it cannot be "simplified" into two dotted
        leaves, which would lose the same-row scoping.
        """
        codes = [code for code in product_codes if code]
        if not (vendor_partner_id and codes):
            return None
        return Domain(
            "product_tmpl_id.seller_ids",
            "any",
            [("partner_id", "=", vendor_partner_id), ("product_code", "in", codes)],
        )

    def _get_product_domain_search_order(self, **vals):
        """Narrow core's legacy product plan when the vendor is known.

        Core matches ``default_code`` — here the vendor's
        ``SellersItemIdentification`` — against our own ``default_code``, then
        falls back to the name. With a known vendor the lookup becomes
        supplierinfo (scoped to that vendor, both codes) then barcode; ``name``
        matches are dropped. With an unknown vendor only barcode remains, since
        a GTIN is global. Finding nothing is the correct answer; a supplierinfo
        row fixes it for every later bill.

        The context keys are set by ``account.edi.common._import_lines`` for
        AI-decoded purchase documents only.
        """
        vendor_partner_id = self.env.context.get("ai_import_vendor_partner_id")
        vendor_unknown = self.env.context.get("ai_import_vendor_unknown")
        if not vendor_partner_id and not vendor_unknown:
            return super()._get_product_domain_search_order(**vals)

        sorted_domains = []
        supplierinfo = self._ai_vendor_supplierinfo_domain(
            vendor_partner_id, (vals.get("default_code"), vals.get("barcode"))
        )
        if supplierinfo is not None:
            sorted_domains.append((5, supplierinfo))
        if barcode := vals.get("barcode"):
            sorted_domains.append((10, Domain("barcode", "=", barcode)))
        return sorted_domains
