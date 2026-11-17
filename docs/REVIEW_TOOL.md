# Review kit, private handoff, and returned evidence

## Scope

The review UI is a portable static browser application, not a hosted service. Public HTML/CSS/JavaScript and tests can be versioned. Invoice packages, source documents, manifests, aliases, notes, decisions, and execution evidence remain excluded from public tracking. Only synthetic invoice data is supported. It makes no API calls and stores no credentials, browser-local storage, analytics or cookies.

The UI provides source PDF/text views, raw/refined/reviewed fields, source quotations, flags, search, filter, pagination, reviewer alias, decision note, source attestation, revisions and checkpoint exchange. Decisions distinguish value confirmation, correction, information hold, duplicate confirmation and duplicate clearing. No record is deleted, paid or automatically accepted into cloud storage. Effective human decisions are separate from model output and experimental Ground Truth match scores.

## Build a kit

Create a private source manifest with `synthetic_only: true` and a `records` array. Each entry supplies `record_id`, `pdf_path`, `di_run` and `refinement_run`. Folders contain the saved response/request/refined/report files described by earlier experiments. Paths may point to read-only references; source bytes are never modified. The format supports any number of records within the documented limits, not only the initial fixtures.

```powershell
python -B scripts/build_review_kit.py --manifest '<private-source-manifest>'
```

The builder checks original PDF hashes against extraction reports, rechecks source-only requests/grounding, applies local validation/duplicate flags and copies only an explicit evidence whitelist. It never includes workbook expected values, original local paths, resource identities, API keys, tokens, private discussions or original experiment reports. A failed grounding check remains visible and prevents confirmation; it is not silently treated as verified.

The ignored `private/review-kits/<package-id>/` folder contains a private JSON package, ZIP and hash manifest. The ZIP contains only the four app files, `review-package.private.json` and human instructions. No Python/Node runtime is required on the tester device. Source PDFs are embedded in the private JSON for portable viewing, which makes the JSON itself sensitive. Treat the ZIP and its extracted contents as private even though the app code is public.

The builder does not prove that a document is synthetic beyond the caller's declared provenance. Review provenance before packaging. A PDF must have a PDF signature and remain under 20 MB; packages are limited to 100 MB and 5,000 entries. Memory requirements scale with total PDF size; split large datasets into private batches. A 1,000-record pagination test does not establish 1,000 large-PDF performance on a phone.

## Tester procedure

1. Obtain the ZIP through an authorized private channel and extract it.
2. Open `index.html`, then import `review-package.private.json`.
3. Enter a pseudonymous tester alias. Select an invoice and inspect the original source document.
4. Confirm unchanged complete values, enter sourced corrections, hold missing information, or record a duplicate finding. Notes and source-check attestation are required. Never invent absent fields merely to satisfy completeness.
5. Download a checkpoint after decisions and before closing. Check that the file was saved. The app has no automatic persistent storage.
6. To resume, open the same package and import the checkpoint. Return the checkpoint privately to the owner; do not post it to GitHub.

A confirmation/correction requires all seven fields and valid dates/decimal totals. UI amount entry permits up to eight decimal places and 24 digits for deterministic BigInt arithmetic; the current fixtures use ordinary two-decimal amounts. This UI input bound is not a new invoice accounting rule. Missing fields can still be held. Duplicate clearing records a finding but leaves values pending until the owner reconciles the package; it does not erase other flags.

No actual review decisions were generated when building the initial five-invoice package. Automatic tests create invented decisions only for invented fixtures; they are not tester evidence for the project invoices.

## Checkpoints and owner verification

Each event stores an ID, record ID, previous event ID, reviewer alias, device-reported timestamp, decision, note, source attestation and complete reviewed field snapshot. Original package values are immutable. Exports bind to both package ID and SHA-256 of the exact package file. Reformatting/rebuilding a package changes its hash; keep the original file when resuming. Nonconflicting histories can merge; conflicting branches are rejected and must be retained for manual reconciliation. There is no cross-device synchronization or central locking.

```powershell
node scripts/check_review_decisions.cjs --package '<original-private-package-json>' --decisions '<returned-private-checkpoint-json>'
```

The verifier checks the file binding, source PDF hashes, event rules and history. It stores an unchanged checkpoint copy and private summary under `private/review-results/`. This verifies format/integrity relative to the package, not reviewer identity, timestamp accuracy, truth of attestations or suitability for payment. There is no authenticated signature or tamper-proof ledger. A zero-event checkpoint verifies no human review took place. Review results do not automatically overwrite policy queues, model output, or SharePoint records.

## Verification status

Python packaging tests cover synthetic-only declarations and whitelist exclusion of expected answers, paths and credentials. JavaScript tests cover package parsing, 1,000-record pagination, missing fields, exact totals/dates, source attestation, corrections, duplicate handling, package-bound checkpoints, revisions and conflicting histories. Simulated-DOM tests open a package and exercise recording; they are not real-browser tests.

Chrome is installed but agent launches failed/crashed or timed out under execution restrictions; no screenshots or successful real-browser rendering are claimed. The tester must complete a desktop smoke test (open package, view PDF, hold one incomplete record, export, reopen and reimport) on their own device before relying on the handoff. Physical mobile compatibility remains unverified. No tools were installed to work around this limitation.
