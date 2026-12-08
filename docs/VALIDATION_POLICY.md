# Current POC business policy 1.0

Updated: 2026-12-08. Implemented in `src/poc_contract.py`, separate from unchanged historical v0.1. Required PDF values: supplier, invoice number, invoice date, gross total including VAT. Due date is optional. Net and tax are not separate target extraction or acceptance fields. Ingestion retains missing fields as null; source grounding must be verified before field checks can pass. Passing is not automatic payment/business approval.

DUP-01 compares supplier plus invoice number only against other records with status exactly `Abgeschlossen`. NFC/casefold, whitespace, Unicode dash punctuation and explicit period variants are normalized; leading zeros, accents, slash and mathematical minus remain distinct. A match stops the new case with `Duplikat erkannt`, manual review and original record ID, leaving the completed original unchanged. Multiple matches use lexicographic original ID deterministically. In-progress concurrency and a complete persistent query still need native integration proof.

Final filenames use DD.MM.YYYY display dates and invoice year/month folders, with safe character handling and explicit collision resolution. Missing business keys require review. Fault simulation uses existing stage-specific errors and is disabled by default; no general technical-error business status is added. Exact TC-15 source-row mapping is not verified.

The new gross-only refinement builder and grounding adapter reuse existing service request/validation components without calling services. They do not rewrite seven-field experiments. New native full processing is not deployed; the active cloud slice is diagnostic-only.

## Historical v0.1 experiment and replay specification


# Local validation and tester review - policy v0.1

This document describes implemented historical experiment behavior, not the final business acceptance contract. New minimum-field and duplicate/status requirements are proposed in ARCHITECTURE.md and CLOUD_PIPELINE.md; decisions and implementation remain pending. The 2026-12-04 audit changes no legacy code, fixtures or scores.

## Historical experiment decisions

All seven fields are mandatory: supplier, invoice number, invoice date, due date, net amount, VAT amount, and gross amount. Missing or invalid fields require review. A correctly extracted absence can match Ground Truth during an experiment while still failing this completeness policy.

When raw DI and source-grounded LLM values disagree, retain both and require tester review. The refined value is not automatically accepted merely because it matches a fixture or has a source quotation. Manual review is the current policy; fully automated handling is the long-term objective, requiring separately agreed acceptance rules and broader validation.

Matching supplier plus invoice number flags suspected duplicates for review. Never delete, reject, merge, or pay automatically. Duplicate keys normalize Unicode NFC and whitespace while preserving case and punctuation. They are heuristic signals, not proof of duplicate accounting transactions. Missing keys do not match other missing keys. Both/all records in a matching group are flagged.

These decisions define the project's current local policy, not university accounting requirements or independently confirmed team-wide consensus. Numeric confidence thresholds remain undecided. No LLM confidence is invented or substituted for DI confidence.

## Deterministic checks and limits

- All seven required values must be present with appropriate text/date/amount types.
- Dates must be valid ISO calendar dates; no payment/due-date chronology rule is inferred.
- Amounts must be finite decimals. Boolean, nonnumeric, NaN, and infinite amounts require review.
- Net plus VAT must equal gross using decimal arithmetic with no configured tolerance. This exact synthetic-POC check continues the experimental convention; real invoice rounding/credit-note rules remain outside the validated scope.
- Source grounding must have been independently verified by the caller; the replay helper rechecks saved quotations and normalized values against the saved source, and verifies the saved request matches the frozen source-only builder.
- DI/LLM disagreements are compared after Unicode/whitespace and decimal normalization. Numerical formatting alone does not create a disagreement.
- Duplicate matching is limited to the records supplied in a particular evaluation. No persistent invoice register or cross-system search is connected.

Results are `checks_passed` or `review_required`, with structured reason codes and `automatic_approval: false`. Passing local checks is not a payment decision, posting, human approval, or demonstrated production readiness. Every flagged record retains its evidence; a tester resolution is a separate action not implemented by this replay script.

The validator does not use Ground Truth, perform inference, read credentials, or call cloud services. The unchanged experimental match scores remain separate from these workflow-oriented checks. Individual invoice positions, currency-consistency policy, numeric confidence thresholds, payment status, and production duplicate semantics require further design or testing.

## Module contract

`src/invoice_validation.py` exposes `evaluate_records(records)`. Each record supplies a unique nonempty `record_id`, plain `raw` and `refined` field-value dictionaries, and `source_grounding_validated` set to true only after source checks. Unknown metadata is ignored. The function returns decisions in input order without modifying the records. Invalid record identity/container structure raises `ValueError`; invoice-content problems produce review reasons.

Use typed fields already normalized by the extraction/refinement adapters; raw OCR `content` is not a substitute for a missing typed value. The replay helper converts the saved DI/refined structures into this interface. Neither expected fixture values nor experiment pass/fail labels determine the decision.

## Offline replay

From the repository root, fill paths privately:

```powershell
python -B scripts/validate_saved_results.py --development-di-run '<private-di-run>' --development-refinement-run '<private-refinement-run>' --batch-run '<private-four-case-run>'
```

No cloud authentication or workbook is needed. Each run saves new private `records.private.json`, `report.private.json`, and `manual-review-queue.private.json` under `private/validation/<run-id>/`. Queue entries contain raw/refined values, decision reasons, and an empty tester-resolution field. Original experiment evidence and spent-call guards are untouched. Exit `0` means replay completed, not that invoices were approved; exit `2` indicates unavailable/invalid saved evidence.

The five-fixture replay produced five review-required records: all five have supplier-name disagreements, one is missing its mandatory invoice number, and two form a suspected-duplicate pair. No invoices were automatically approved. This demonstrates execution of the selected local policy on known fixtures, not an independent review outcome or production integration.

Run `python -B -m unittest discover -s tests -v` for offline checks, including all seven mandatory fields, disagreement review, invalid dates, invalid amounts, arithmetic errors, duplicate groups, and no automatic approvals.
