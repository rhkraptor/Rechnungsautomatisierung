# Portable offline invoice review

Open `index.html` in a current desktop browser and import a privately supplied review package. No account, server, installation, external assets, or cloud connection is needed. The public source contains no invoice data. The private package contains source PDFs and must be shared through an authorized private channel, never the public repository.

The tester can search/filter the queue, inspect PDF/source text, compare all seven raw/refined values, enter corrections and notes, hold incomplete invoices, and record duplicate findings. Each decision requires a reviewer alias, source-document attestation, and note. No decision is prefilled or automatically recorded for the tester. A decision does not approve a payment or post an accounting entry.

Use **Download checkpoint** regularly and before closing. State lives in memory only: reloading or closing without export loses unexported work. To continue on another device, open the exact same package and import the downloaded checkpoint. Different testers can exchange checkpoints; nonconflicting histories merge, but concurrent edits to one invoice are rejected for owner reconciliation instead of silently overwritten. This is not a live shared database.

All seven fields are mandatory for value confirmation. Missing data should be held, never invented. Suspected duplicates cannot be silently confirmed as ordinary invoices; record a duplicate finding or clear the suspicion with a reason. A cleared duplicate requires an owner-reconciled package before value confirmation, so other unresolved flags are not accidentally bypassed.

The app verifies PDF and package hashes, binds checkpoints to the exact package bytes, and retains prior decision events. Aliases and timestamps are self-reported; these are not authenticated signatures or tamper-proof audit records. There is no automatic SharePoint writeback. Keep raw/refined evidence and returned checkpoints privately.

Pagination is tested with 1,000 invented records and renders 25 queue rows at a time. Packages are limited to 5,000 invoices and 100 MB; use smaller batches for larger PDFs or constrained devices. These bounds are safeguards, not a benchmark or production-scale guarantee. Responsive styles are included, but mobile file handling/PDF preview vary and have not been verified on physical devices. Desktop browsers are the primary handoff target; if embedded PDF preview fails, use **Open PDF** or extracted text. Mobile file-preview applications that disable JavaScript cannot run the tool.

Tests: `node --test tests/test_review_core.cjs tests/test_review_app.cjs` from the repository root. Node is needed for developer tests and owner verification only, not tester use. DOM smoke tests use a simulated DOM; actual browser visual/PDF and device verification remains separate. Chrome launch in the agent environment failed, so no successful real-browser QA is claimed.

The owner builds a private ZIP with `scripts/build_review_kit.py` and verifies returned decisions with `scripts/check_review_decisions.cjs`. See [review workflow](../docs/REVIEW_TOOL.md).
