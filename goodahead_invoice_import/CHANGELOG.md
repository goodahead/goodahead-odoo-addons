# `goodahead_invoice_import` — changelog

The shared import core, split out of `goodahead_invoice_ai_import` 19.0.3.33.0.
Newest first. Test counts are the full gate of every add-on of the platform
that was installed at that version.

**Release gate (18.0):** 2,149 tests, 0 failed.

---

18.0.1.19.0 — the email an invoice came in, on every import of it and on its bill; the bill opens its import.

### Added

- **Every import of an email shows that email, with its own files only.**
  An email with several invoices used to show the email and all of its
  files on the first import only. Now the first import keeps the email
  with its own files and the files no import reads; every other import
  gets a copy of the email with its own files. The imports of one email
  name each other with links (the first 20, then a count). The copies are logged: nobody is notified
  and nobody becomes a follower. Pictures in the email are replaced by a
  mark and never loaded from outside. A refused email retried later gives
  its new imports the email the same way.
- **The bill shows the email it came in** as an internal note, once per
  bill (sender, subject, date and text). On the bill a very long text is
  shortened and says so; the import keeps the full text.
- **An Import button on the bill** opens the import that made it, for
  bills made before this version too. A bill that a duplicate only points
  at has no button. It is shown to the Billing group only, so a person
  outside accounting still opens every invoice without an access error.

### Not changed (owner decisions)

- Imports from before this version are left as received: no copy of the
  email and no sibling links are added to them. A bill made from an
  import that holds no email shows none.
- The bill does not name the other bills of the same email.

### Changed

- Comments, docstrings and test fixtures use invented examples only.

  Upgrade: `-u goodahead_invoice_import`.

---

18.0.1.18.2 — a collision on the last try fails the import; Retry of a refused mail reads the mail's files only.

### Fixed

- **An import that collides with another import on its job's last try**
  is now failed with a plain-language reason (another import changed the
  same records at the same time; nothing is wrong with the document;
  retry it), naming the bill when one was already built. Before, the job
  failed and the import kept showing *waiting* with no reason. An AI
  reading's job has one try, so every such collision ended that way
  (review finding).
- **Retry of a refused mail reads only the files the mail brought.** A
  file a person later posted in a note or uploaded to the record was
  read too and became an import of its own (review finding).

---

18.0.1.18.1 — Match products compares article codes exactly.

### Fixed

- **Codes that differ only in spacing** ("AB 12" and "AB  12") are no
  longer taken for the same product when two lines share a label (review
  finding). The rows count as interchangeable only when their codes are
  exactly the ones the price-list lookup uses.

---

18.0.1.18.0 — no invented vendor without a VAT; Match products pairs labels first.

### Fixed

- **A document without a VAT number no longer lets core create a vendor.**
  The guard against invented vendors let core run untouched when the
  document printed no VAT, because core then never created one. Odoo 18.0
  builds from December 2026 (odoo/odoo 7c463806c4) create a vendor from the
  name alone on that path. An AI reading with no matching vendor is now left
  without one whatever it printed, on every 18.0 build.
- **Match products no longer pairs a line by its position** (review
  findings). An equal line count did not prove a line was still its
  document row: an edited line could take the row of a line that kept its
  label, and a line added where one was deleted could take the deleted
  line's product. A line is now paired only by its label; a line whose
  label was edited, or that was added, is left for a person.
- **The same product on several lines** is matched whatever was deleted or
  added: rows that share a label and carry the same codes are
  interchangeable. Rows that share a label but differ in code still pair
  only while none of their lines is missing.

---

18.0.1.17.0 — mail from Apple Mail and Outlook; Retry of a refused email;
concurrent imports. (Numbered with the 19.0 line, which shipped these fixes
as 19.0.1.15.0 to 19.0.1.17.0.)

### Fixed

- **Email whose attachments carry a Content-ID.** Apple Mail, iOS Mail and
  Outlook give every attachment one, and the intake took each such part for
  an inline picture: the mail failed with "the email has no attachment to
  import" although its PDFs were there. Only a part the body shows (`cid:`)
  is left out now.
- **Retry on an email that was refused** ("the email has no attachment to
  import", "Format not supported") reads the files kept with the email's
  chatter message again through the mail intake, as if the mail had just
  arrived. The new imports open, and the refused record is closed with a
  reason naming them. When still nothing is readable, Retry says so and
  changes nothing. A refused email is recognised by the files it holds (no
  PDF, no XML), so one already retried the old way is read again too. The
  journal and move type the alias set go on to the new imports, and a file
  the email kept twice is read once.
- **Two imports at once.** When two bills of the same vendor are imported at
  the same moment, one of them can hit "could not serialize access due to
  concurrent update". It used to fail with a half-processed bill; now the
  run is rolled back and retried (a queue job within its retries).
- **"Create bill anyway", then Retry.** A retry that reads the document again
  now builds the bill instead of failing on the missing document.
- **Match products** no longer pairs lines that share a label in order once
  a line was deleted or added: such a line falls back to its position, and
  only while the bill has as many lines as the document. A bill line is
  paired by the label its core wrote: newer 18.0 builds prefix the article
  code ("[ART-1] Chair"), which tells rows printing the same name apart;
  older builds label a line as printed, so after a deletion such rows cannot
  be told apart and are left without a product rather than given a
  neighbour's. The chatter no longer
  blames the price list when a line could not be paired.
- **Printed name** differing only in punctuation ("Northwind Furniture AB.")
  is now remembered too: the exact-name match would still miss it.

---

18.0.1.14.0 — products after a vendor is picked; documents that are not bills.

### Added

- **Products when the vendor is picked.** Choosing a vendor from the
  suggested candidates now looks the bill's lines up in that vendor's price
  list (the product's vendor rows and vendor product codes), by the article
  codes the import kept. Only lines without a product get one; quantity,
  price, discount and taxes stay as on the invoice. A code two products carry
  for the vendor matches neither. The chatter says how many lines matched.
- A **Match products** link on a draft imported bill does the same when the
  vendor was set by hand.
- **The printed name is remembered.** When the printed seller name differs
  from the picked vendor's ("Northwind Furniture" for "Northwind Furniture AB"), it is
  stored as the vendor's *printed name* identifier, and the vendor's next bill
  is recognised at import, after the exact name and never before it. A name
  learned for two vendors matches neither.
- **Not an invoice.** A new import status for a document the reading found is
  not a bill (order confirmation, contract...): no bill is created, it counts
  as needing attention, and it can be closed without a bill (also from the
  list) or billed anyway with **Create bill anyway**.

---

18.0.1.13.0 — mass actions in the inbox.

### Added

- The inbox list's *Actions* menu has **Close without bill**, **Retry** and
  **Reopen** for every selected record. After a switch from another
  connector, the invoices booked before the switch come in as duplicates and
  can now be closed together with one reason; for APIX records each package is
  then marked received, so it is not listed again.
- Each mass action checks the whole selection first and changes nothing when
  one record does not qualify. Error messages name the first ten records and
  count the rest. The close dialog says how many records it closes.
- *Create bill anyway* stays on the form only: it books bills.

---

18.0.1.12.5 — security fixes.

### Security

- New matching policy `AI_POLICY` for the AI reading of a PDF: vendors are
  matched as before, but a bank account printed on the document is only
  looked up on the vendor and never created; a new one waits for a person as
  a sensitive vendor data suggestion.
- For a PDF read by AI and for any document that arrived by email, the
  document's email, phone and website no longer fill the vendor's empty
  fields by themselves (they become suggestions; applying one fills the
  field), and its phone and web domain are learned for matching only when a
  person confirms the vendor or posts the bill
  (`MatchingPolicy.contact_details_need_review`).
- A seller's VAT number, name or country code read off a document is searched
  as a literal value: `%` and `_` no longer act as wildcards. A VAT number is
  searched only when it looks like one (letters, digits and `.`, `-`, `/`,
  3 to 20 characters).
- New hook `_import_job_options` lets a source set the options of its import
  job (the AI reading limits its retries to one).
- Upgrade: `-u goodahead_invoice_import`.

---

18.0.1.12.4 — release clean-up: no functional change.

- Credit for the willwhite/freemail list (ISC) in the code and the README; comments no longer name an unpublished add-on; README gains a Usage section.
  Upgrade: `-u goodahead_invoice_import`.

---

18.0.1.12.3 — release clean-up: invented test data, no functional change.

- Comments, docstrings and tests use invented data only; test documents
  keep the same shapes.
  Upgrade: `-u goodahead_invoice_import`.

---

18.0.1.12.2 — release clean-up: no functional change.

- Licence notices, comments, tests and documentation tidied for the public
  release. Upgrade: `-u goodahead_invoice_import`.

---

18.0.1.12.1 — first 18.0 release of 19.0.1.9.1 to 19.0.1.12.1 (listed below), for Odoo 18.0.

- 18.0: incoming units through the shared unit codes work on both 18.0
  builds: before April 2026 through `account.edi.common._retrieve_line_vals`
  (the notes join the import's logs), later through the same hook as 19.0.
  A unit fits a product when it is of the product's unit category (19.0: a
  common reference unit).
- The failed-imports bubble is the base's shared bubble, as on 19.0.
- Upgrade: `-u goodahead_invoice_import,goodahead_invoice_import_finvoice`
  (installs `goodahead_einvoice_base`).

19.0.1.12.1 — discounted rows always make their stated amount.

- A kept discount is checked at the price the bill stores (Product Price
  digits): a gross price stated in five decimals (0.79839) is stored as
  0.80, which on 1000 units missed the stated amount by 1.53. A row that
  cannot be made that way goes like any other stated row — at its net
  price, or as one unit at its amount with the sender's quantity × price
  in the line text — also in the after-decode check, which no longer
  writes amount ÷ quantity.
- That after-decode check keeps the sign of a negative row.
- Tests: every Finvoice fixture without a discount gives the same bill from
  the reader output captured before the content feature as from today's.

---

19.0.1.12.0 — references and discounted rows from Finvoice bills.

- The import record shows the buyer's order number and buyer reference a
  Finvoice bill states; the draft bill gets them as its source document and
  buyer reference (its own reference stays the vendor's invoice number; no
  purchase order is looked up). Records imported earlier keep empty values.
- A discounted row keeps its price before discount and the stated (or
  worked-out) percentage when that makes the stated row amount at the
  ERP's discount precision; otherwise, or when the decoded line still misses
  the amount, the line goes at its net price as before. Rows without a
  discount, and AI- or UBL-read bills, import exactly as before.

---

19.0.1.11.0 — incoming units through the shared unit codes.

- A structured reader's bill lines (Finvoice) read their unit through
  `uom.uom.rec20_code`, the code an Administrator edits under Unit codes and
  sending writes: a changed code is read as that unit, `H87` and `kpl` as
  the standard piece. A code no unit carries gives the company's default
  unit for unmapped incoming codes, or no unit, and the bill's import note
  says "Unit code X is not mapped — … used". Never a guessed unit.
- `goodahead.invoice.import._import_decode_context()` puts
  `einvoice_unit_codes` on the decode for a structured reader; the override
  of `account.edi.ubl._import_ubl_invoice_retrieve_product_uoms` acts only
  then. AI-read bills keep the ERP's own unit lookup.
- The generated document carries a line's unmapped code as written
  (`unit_code_unmapped`) instead of a silent `C62`.
- Tests: 11 new (reader normalisation, changed / standard / unmapped codes,
  default unit or none, AI path unchanged).

---

19.0.1.10.0 — failed imports in the shared e-invoicing attention bubble.

- The systray bubble moved to `goodahead_einvoice_base` (a new dependency,
  installed automatically on upgrade). This add-on contributes its
  `failed_imports` section: the same records (failed, duplicate, possibly
  lost, of the user's active companies) for the same people (Bookkeeper or
  accounting Administrator) as before. Its block is headed *Failed imports*;
  *Show all* still opens *Incoming invoices needing attention*.
- `/goodahead_invoice_import/failed_imports` answers as before for one more
  release; the bubble no longer calls it.
- Upgrade: `-u goodahead_invoice_import`.

---

19.0.1.9.2 — an import job runs in its record's company.

- The import job is queued in the company of the import record, whatever
  company the user who started it (a retry, a duplicate override) had
  active. Before, with several companies active, the job could read the
  invoice with the other company's settings.

19.0.1.9.1 — the bill's references in the import job's result.

- The result of an import job names the bill it made with its vendor, invoice
  number and total ("OK: Created … · vendor · No. … · amount"), so the job
  list can be searched by them.

18.0.1.9.0 — documents with stated amounts: a draft with the banner, no Rounding line (same as 19.0.1.9.0).

- New `source_meta.amounts_stated`: a source whose every amount is stated by
  the document (a Finvoice message) and none read off a page. For such data:
  - lines that do not make the stated totals, or tax that does not, no longer
    fail the import: the draft bill carries the lines as they are and the red
    banner compares its total with the stated one;
  - the 100× check on quantity × price against the line total (made for a
    misread decimal point) is not applied: a price per 100 pieces that the
    sender does not declare is imported from its stated row total;
  - the bill's document is generated so the ERP's e-invoice reader adds no
    untaxed *Rounding* line: a line whose total is not its quantity times a
    price the ERP can store (7 h for 120.00) is booked as one unit at its
    total, with the sender's quantity and price in the line text; a document
    whose lines do not make its totals gets the lines' own totals and VAT
    breakdown. The stored invoice data is unchanged.
- AI readings are unchanged.
- Upgrade: `-u goodahead_invoice_import`.

18.0.1.8.0 — first release for Odoo 18.0, with the features of 19.0.1.8.0
(listed below).

- Carries every 18.0 adaptation of `goodahead_invoice_ai_import` 18.0.3.34.0 that
  belongs to the core: the `legacy` and `search_plan_18` core profiles; the
  generated UBL decoded through 18.0's decoder contract; no vendor created and no
  impossible vendor matched in `account.edi.common._import_partner`; a vendor's
  article code matched only against that vendor's supplierinfo rows (then barcode),
  in `product.product._retrieve_product` and, on `search_plan_18`, through this
  add-on's own supplierinfo search-plan step; a stray copy of a vendor's IBAN on
  our own company partner no longer strips the account off a bill; US routing
  numbers stored in `aba_routing` (with `l10n_us`) or stated on the bill; a tax id
  that `base_vat` refuses no longer blocks *Create contact*; a vendor with a portal
  login is accepted; Peppol endpoints follow the per-scheme format rules with a
  sanitizer of this add-on's own (18.0 ships none); 18.0's substitute-PDF switch is
  read where 18.0 reads it.
- The source matching policy is applied in `_import_partner` and, under a strict
  policy (`bank_account_lookup_only`, every structured source), the bill's bank
  account is only looked up on the vendor in `_import_partner_bank`, never created
  or re-activated. 18.0 builds before April 2026 have no
  `res.partner.bank._find_or_create_bank_account`, which is where 19.0 enforces it.
- Searching on the shown status (*Processing*) and on "processing for more than
  30 minutes" accepts `=`, `!=`, `in` and `not in`; 18.0 passes the operator
  through where 19.0 normalises it.
- 18.0 APIs: unique constraints as `_sql_constraints` (same constraint names),
  plain list domains, the default ormcache, a `json` route for the systray, and
  `self.env._` where `_()` cannot find the language (generator expressions). Chatter
  notes with the extracted data are posted with `no_new_invoice`, so 18.0 does not
  try to decode the attachment into the bill.
- Install: arrives with `-u goodahead_invoice_ai_import` from 18.0.3.34.0 (see that
  add-on's changelog), or install it with a source add-on.

19.0.1.8.0 — review fixes: company isolation, duplicate rule, re-imports.

- **Company isolation:** vendor-data suggestions and vendor candidates carry
  their bill's company (stored, filled for existing rows on upgrade) and a
  user sees only those of the companies they are allowed in. A partner
  identifier (phone, web domain) is readable only with its partner: shared
  contacts for everybody, a company's own contacts for that company.
- **Duplicate rule:** the seller's VAT number is stored and compared without
  spaces and case on both sides, so `FI 2345 6789` on a contact matches
  `FI23456789` on the invoice. Migration `19.0.1.8.0` normalises the stored
  VAT of existing import records.
- **Create bill anyway** on a duplicate PDF read by the AI builds the bill
  from the invoice data already stored — no second paid reading. A
  structured source's record is still read again.
- **Strict matching policy:** a vendor is offered by name only when its name
  is the printed name (case aside), as intended; the AI's suggestions
  are unchanged.
- **Retry** is offered on an interrupted import too, and its banner no
  longer promises an automatic retry.
- The systray list title is translatable.
- `lib/` imports nothing from Odoo: the UBL generator moved to
  `adapters/ubl_generator.py` (import it from there). The bill builder's
  create-and-decode step is its own method, `_import_create_and_decode`.
- The bill tests no longer skip on a database without a purchase journal:
  they load the generic chart of accounts (`tests/common.py`).
- Upgrade: `-u goodahead_invoice_import`.

19.0.1.7.0 — vendor auto-fill respects contact rights.

- An invoicing-only user (no *Contact Creation*) importing a bill whose vendor
  has empty fields no longer gets the import marked failed although the bill
  was created. Without write access to the contact, the empty-field fills
  become vendor-data suggestions for someone who may apply them; nothing is
  written with elevated rights.
- Upgrade: `-u goodahead_invoice_import`. Tests: 997 with every add-on
  installed; 103 with the community modules and the bridge.

19.0.1.6.0 — the inbox and the import record screens.

- **Inbox *Incoming invoices*** under Accounting ▸ Vendors (the menu and action
  keep their external ids): status badge, source, reader, seller, invoice
  number, amount and document date. Filters: unsettled, failed, duplicate,
  possibly lost, processing too long.
- **Import record form:** one banner per status, and only the buttons that
  status allows (Retry, Create bill anyway, Import, Close without bill,
  Reopen); buttons to the bill and to the existing bill of a duplicate; who
  closed a record, when and why.
- The systray counter counts failed, duplicate and possibly lost records.
- *Create contact from this invoice* and a candidate's *Use this* follow the
  import's matching policy, so an e-invoice bill never gets a vendor that only
  shares a phone, a web domain or a name.
- Seller, invoice number, amount and date are stored columns filled from the
  invoice data (APIX records fall back to the listing).
- Upgrade: `-u goodahead_invoice_import`. Tests: 973.

19.0.1.5.0 — strict bank-account rule in the core.

- Under the strict matching policy (every e-invoice source: APIX, Finvoice by
  upload or email) the decoder only uses a bank account the vendor already
  holds and never creates one. An IBAN registered to another partner is not
  attached, never suggested, and the chatter names its owner. A new IBAN stays
  a suggestion that is never pre-selected.
- Values the vendor already has never change; an empty address, phone, email
  or website is filled from the invoice and logged.
- PDF imports read by the AI are unchanged.
- Upgrade: `-u goodahead_invoice_import`. Tests: 925.

19.0.1.4.0 — source dispatch that does not depend on load order.

- The core owns the mail intake (`message_new`) and the import job; source
  add-ons register a **reader** with a priority (Finvoice before AI) and answer
  hooks for their own key only.
- Mail attachments go to the first reader that accepts them. Files no reader
  takes are named on the record; a mail nothing can read gives one failed
  record (*Format not supported*) that keeps the files.
- Each import record stores its `reader`; a re-import uses that reader's
  matching policy. Files that go on the bill are passed explicitly.
- Upgrade: `-u goodahead_invoice_import`; the source add-ons' migrations fill
  `reader` on existing records. Tests: 823 with every add-on, 141 without the
  AI part.

19.0.1.3.0 — duplicate invoices are stopped on every channel.

- **Deliberate behaviour change:** before any bill is created, the core looks
  for a non-cancelled bill of the same kind, in the same company, from the
  same vendor company (or, with no vendor matched, from a partner with the
  seller's VAT number or Business ID) with the same invoice number, compared
  ignoring case, spaces and separators. An earlier import record with the same
  number counts too. On a hit **no bill is created**: the record is flagged
  *duplicate* with a link to the existing bill until an Accountant overrides
  the flag or closes the record.
- This applies to PDFs read by the AI as well. Until now a duplicate PDF
  became a second draft bill with a warning; it is now stopped.
- The lookup uses an index on the normalised bill reference, created at
  install.
- The multi-company record rule on import records moved here from the APIX
  add-on.
- Upgrade: `-u goodahead_invoice_import`. Tests: 751.

19.0.1.2.0 — source interface and matching policy.

- Sources hand invoice data to the core through `_create_for_source` and
  `_import_from_invoice_data`, which returns an `ImportResult`. No PDF and no
  AI are needed.
- **Matching policy per source.** The default keeps the AI import's matching.
  The strict policy (e-invoices) lets only the VAT number or Business ID set the
  vendor, offers weaker matches as candidates, leaves the vendor empty when
  identifiers point to different vendors, and offers every vendor company that
  shares an identifier (contacts count as their company).
- Non-AI sources write a neutral *Imported from …* chatter note.
- Upgrade: `-u goodahead_invoice_import`. Tests: 735; the AI suite unchanged.

19.0.1.1.0 — import record lifecycle.

- Stored statuses: waiting, imported, duplicate, failed, possibly lost, closed
  without bill. *Processing* is no longer stored: it is shown while the
  record's background job is queued or running, and flagged as too long after
  30 minutes. This fixes imports that never showed as processing.
- New fields: source, failure kind, duplicate link and override, close reason,
  closed by and date.
- *Close without bill* dialog (reason required), *Reopen*, *Retry* from failed
  (or from a waiting record without a job), *Create bill anyway* on a
  duplicate.
- A PDF is no longer required on an import record.
- Upgrade: `-u goodahead_invoice_import`. Migration `19.0.1.1.0` maps
  draft/processing to waiting and done to imported, and fills source,
  normalised invoice number and seller identifiers on older records. Tests:
  715.

19.0.1.0.0 — first version, split out of the AI import.

- Holds the generic import machinery that was in `goodahead_invoice_ai_import`:
  the import record, vendor matching, partner identifiers, candidates,
  suggestions and the review dialog, expense categories, the core profile,
  bank checks, invoice-data validation, Peppol BIS 3.0 generation and
  decoding, the failed-imports systray and the bill-form additions. Their
  external ids keep their names and change owner.
- **The import record model is renamed** from `ai.invoice.import` to
  `goodahead.invoice.import`, in place, by this add-on's pre-install hook.
- **Upgrade (existing AI-import databases):** run
  `-u goodahead_invoice_ai_import`. It installs this core first and renames
  the model in place. The upgrade refuses while import jobs are queued or
  running — let them finish first. Installing this core on its own on such a
  database is refused. Take a backup; there is no automatic downgrade.
- Uninstalling the AI add-on afterwards keeps the import history, failed
  imports and vendor data, which now belong to this core.
- Tests: 692 on a fresh install (the AI suite's 681 unchanged); the upgrade
  rehearsal keeps ids, messages, attachments, activities and followers.
