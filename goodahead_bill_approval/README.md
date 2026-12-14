# Bills and Credit Notes: Two-Step Approval

A vendor bill, vendor credit note or customer credit note is reviewed, then approved, before it
can be posted.

## Install

Depends on Odoo's `account` only. Install `goodahead_bill_approval` from the Apps menu, or with
`-i goodahead_bill_approval`. From then on, every new vendor bill, vendor credit note and customer
credit note needs both approvals before it can be posted. Customer invoices are not affected.

## Configuration

- **Approval levels.** Grant them per user, on the user form, under Accounting:
  - *Bills: may review (step 1)*: the figures are right (vendor, dates, lines, accounts).
  - *Bills: may approve (step 2)*: the company agrees to pay.
- **Substitute.** In their preferences, an approver can name a substitute who may give step 2 on
  their behalf.

## Usage

- **Send for Review** opens a dialog to choose an optional approver and gives step 1 in one action.
  It is also in the list view's action menu, for several documents at once.
- **Chosen approver.** A document can name the one person who gives step 2. Only they, or their
  substitute, may then approve it; the form shows "approved by ... on behalf of ..." when the
  substitute did. The chosen approver gets an activity while the document waits, and the
  *My Approvals* filter lists it.
- **Queues.** Three menu items under *Vendors* open the queues: bills to review, bills to approve,
  and approved bills waiting to be posted. Customer credit notes have their own queues under
  *Customers*.
- **Posting.** The check runs when the document is posted, so it also covers automatic posting
  (upload, e-invoicing, OCR or AI import). An unapproved bill has no journal entry: it does not
  affect the vendor balance or aged payables, and refusing it needs no reversal.
- **Refusal.** A refusal clears both approvals, requires a written reason, logs it in the chatter
  and returns the document to the review queue.
- **Notifications.** When step 2 is given, the reviewer gets an activity on the bill (*Post this
  bill, then pay it*), due today. It is marked done when the bill is posted and removed if the
  bill is refused. A systray counter shows each user the documents they can act on.
- **Exemptions** (with a chatter note): a customer credit note created by *Reverse and create
  invoice* that fully cancels a posted invoice, and a customer credit note that records a
  completed payment refund. Vendor credit notes have no exemption.

## Licence

LGPL-3.0 or later. See the repository's `LICENSE`.
