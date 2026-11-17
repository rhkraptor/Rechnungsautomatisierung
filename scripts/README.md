# Experiment helpers

`extract_invoice.py` implements EXP-01 with the Python standard library and existing Azure CLI. See `docs/EXP-01.md`. It reads only an existing resource and submits a synthetic document for analysis. It does not create or reconfigure cloud resources. Authentication and detailed evidence remain private.

`refine_invoice.py` implements the single-attempt EXP-02 hosted comparison. It reuses saved source text, captures credentials only in memory, enforces the approved completion-token cap, and evaluates Ground Truth only after inference. Read `docs/EXP-02.md` before running it.

`evaluate_invoice_batch.py` evaluates four additional synthetic fixtures under a separate fixed budget. It keeps correct absence distinct from required-field acceptance and preserves provisional review dispositions. Read `docs/EXP-03.md`; never remove attempt guards to retry a started batch.

`validate_saved_results.py` replays the five saved DI/refined results against local validation policy without cloud calls or Ground Truth. It preserves originals and creates a new private tester-review queue. See `docs/VALIDATION_POLICY.md`.

`build_review_kit.py` builds a private portable ZIP from a synthetic-only manifest, source PDFs and saved DI/refinement evidence. `check_review_decisions.cjs` verifies returned checkpoints against the exact original package and stores private results; no automatic writeback occurs. `report_pipeline_readiness.py` inspects saved component runs and explicitly reports that connected end-to-end evidence is not established. See `docs/REVIEW_TOOL.md` and `docs/PIPELINE_PROOF_PLAN.md`.
