# Validation tests

Run `python -B -m unittest discover -s tests -v` for offline comparison, workbook parsing, and mocked HTTP tests. Fixtures are invented and contain no original invoice artifacts. Tests never call Azure. Temporary workbook fixtures stay under ignored `private/test-temp/`.

Duplicate and line-item validation remain future work. Live extraction is a separate, explicitly invoked experiment; an offline pass is not evidence of Azure access.

EXP-02 checks cover the capped source-only request, endpoint restrictions, inventory compatibility, source grounding, unsupported values, date/amount normalization, missing fields, and the persistent single-attempt guard. They never invoke a hosted model.

EXP-03 adds absence semantics, fabricated-number rejection, disagreement review, per-case/service guards, failure without retries, started-batch protection, and header-equality observations without automatic duplicate decisions.

Local policy checks cover all seven mandatory fields, tester review of grounded corrections, invalid dates and nonfinite amounts, arithmetic, exact-key suspected duplicates, and separation from fixture Ground Truth and automatic approval.

Review-tool checks: `node --test tests/test_review_core.cjs tests/test_annotation_core.cjs tests/test_review_app.cjs`. Legacy tests retain checkpoint compatibility checks. Version-2 checks cover flexible/ambiguous formats, blank direct-PDF annotation, explicit absence, model-import gating, Same/Different comparison, raw-reference preservation, post-exposure revisions, PDF hash matching, 1,000-document loading, independent reviewer identity, work export/reopen and owner verification. UI tests execute the actual inline standalone scripts in a simulated DOM and verify all embedded CSP hashes.

Python packaging tests verify synthetic-only/whitelist boundaries and that the initial ZIP contains only one HTML, source PDFs and instructions, with extraction results kept outside it. These tests do not establish native browser/PDF or mobile compatibility and do not create real human reference values or reviews for the project invoices.
