# Annotation-first reference creation and extraction review

## User workflow

The tester receives a standalone HTML app and original synthetic PDFs, not a technical evidence dashboard. The UI has two tasks: **Create Ground Truth** and **Compare Results**. The PDF stays visible beside the relevant form/table. The first form is blank: the tester reads seven fields and deliberately marks each as present, not shown or unreadable. A source-check attestation and tester alias are required. No previous workbook values or model answers are used to generate human references.

After all loaded documents have saved annotations, extraction results can be imported. The comparison shows the original human entry, extracted value and normalized Same/Different/Needs-attention result for each field. Raw DI and LLM-refined results remain separate selectable sources. Reviewer identity/attestation is collected independently from the annotator. Notes are required for differences; no comparison is a payment approval or automatic workflow acceptance.

The app retains original entries, normalized values, selected format, annotation revisions and review snapshots. Editing after model results become available is explicitly marked post-exposure; earlier references remain available. This improves traceability but cannot authenticate a reviewer or prove they had no prior knowledge outside the app. The existing project fixtures remain related/development data, not newly independent validation data.

## Portable artifact and privacy

`review-tool/index.html` is generated from the template, stylesheet and three source scripts by `scripts/build_review_html.py`. Its CSS and JavaScript are embedded with exact SHA-256 CSP authorizations. There are no required companion files, external fonts, runtime libraries, network calls or browser-local persistent storage. This addresses the observed version-1 failure where only unstyled HTML appeared and scripts did not run. A browser that disables JavaScript or does not support PDF viewing still needs a full-browser/Open-PDF fallback.

The owner builds a private handoff from the existing synthetic source manifest:

```powershell
python -B scripts/build_review_kit.py --manifest '<private-source-manifest>'
```

The private **annotation ZIP** contains only `Invoice Tester.html`, original PDFs in a flat `invoices/` folder, and instructions. Original PDF hashes are checked against extraction inputs; reference sources are never modified. PDF filenames in one handoff must be distinct; split colliding names into separate batches. The tool produces `extraction-results.private.json` separately and does not include it in the first annotation ZIP. The owner should withhold that file until annotation is done. Legacy whitelisted review-package JSON remains private for compatibility and can be imported at comparison time, never as reference answers.

No existing expected workbook values, user-profile paths, credentials, subscription/tenant IDs, service URLs or contributor identities are copied into the handoff. The original PDF metadata remains intact because these are source documents; the archive is private even though the app code is public. Synthetic provenance is declared by the owner, not inferred automatically from file contents.

## Formats and matching

| File | Role |
|---|---|
| `invoice-tester-work.private.json` (`invoice-tester-workspace/2`) | Private resumable state: original PDFs, human inputs/history, imported extraction snapshots and review decisions |
| `invoice-ground-truth.private.json` (`invoice-ground-truth/1`) | Authoritative reference export with PDF identity, raw/normalized values, explicit statuses and annotation history; never model input |
| `invoice-ground-truth.private.csv` | Spreadsheet view of normalized references, original entries, statuses and provenance; client auto-formatting means JSON remains authoritative |
| `extraction-results.private.json` (`invoice-extraction-results/1`) | Source PDF hash/filename plus whitelisted raw/refined predictions and optional review flags; no Ground Truth |

Results join by SHA-256 plus original filename. A unique hash fallback is allowed for a renamed file, but ambiguous duplicate instances are rejected instead of guessed. Model results cannot be imported before all loaded documents have saved annotations. Work import verifies PDF hashes and stored normalization against raw entries. Importing results never fills or replaces human annotations. Reimports retain extraction snapshots, and review events link the exact annotation and extraction versions.

Current work handoff is single-device/sequential file exchange. There is no automatic multi-tester merge for version-2 work files, no server-side access control, no signed identity or trusted clock. Keep separate files from concurrent testers and reconcile them deliberately. Legacy `invoice-review-decisions/1` exports are verified by the old checker and cannot be opened as version-2 workspaces.

## Owner verification and pipeline boundary

```powershell
node scripts/check_annotation_work.cjs --input '<returned-work-or-annotation-json>' --manifest '<private-source-manifest>'
```

The owner checker verifies PDF identities against original inputs, recomputes normalization from preserved entries and validates saved comparisons against their referenced snapshots. It writes private verification evidence without cloud calls. This verifies structure/provenance consistency, not truth of a human attestation or correctness of what the tester read. Original source documents remain available for independent review.

The extraction pipeline must never receive the annotation/work export as its input. Inference continues to use only source document text. After extraction, the evaluation stage can read the separate reference JSON and standardized predictions. The reusable normalization API is `InvoiceAnnotations.normalize` in `review-tool/annotation-core.js`; future hosted/Power Automate implementations must demonstrate parity, not silently adopt a different locale parser. Existing experimental comparisons/workbook evidence remain unchanged; no new annotation agreement scores exist until a tester actually enters references.

An explicit not-shown observation may match a null extraction while still failing required-field policy. An unreadable or ambiguous reference is not scored as correct/incorrect. Exact arithmetic warnings do not rewrite human references: a printed arithmetic error must remain available as such. All seven fields remain mandatory for the separate operational policy; this annotation tool can faithfully record incomplete documents without inventing values.

## Verification and limits

Pure tests cover normalization, locale ambiguity, absence/unknown semantics and spreadsheet formula neutralization. Simulated-DOM tests execute the actual embedded standalone scripts, check blank PDF annotation, gating, source-hash matching, 1,000-document import, reference preservation, revisions, save/reopen and independent reviewer identity. Every embedded block's CSP hash is verified, and no external stylesheet/script references are allowed.

Real-browser rendering and native PDF display could not be verified in the restricted agent environment. The screenshot supplied by the user is real evidence that version 1 did not load its external assets. Version 2 removes that dependency; a tester-device smoke test is still required. Physical mobile compatibility remains unverified. No account/server/installation or new model calls were introduced.
