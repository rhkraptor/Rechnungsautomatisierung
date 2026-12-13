# Current intake implementation

`deploy_intake_storage.py` prepares the first full-intake slice locally by default. Its separately approved apply updates the existing intake only after matching saved native proof, current definition and co-owner checks, with backup and exact readback. The slice has no email-move or AI actions, verifies source/register receipts, and initially accepts only the new controlled intake subject prefix. No tester confirmation is a continuation gate after the owner's reported List editing grants. See docs/CLOUD_PIPELINE.md for current scope and remaining runtime gaps.

Register diagnostic: `create_register_check_flow()` prepares the stopped INV-POC-90-Register-Check. `deploy_register_setup.py --purpose check` prepares bindings offline using a verified private register GUID; its deploy stage needs specific helper/row-test approval. It creates or reuses one labelled synthetic row without updating/deleting existing rows, reads by numeric item ID and compares values. It includes no file/mail/schema/permission/inference actions; actual execution remains a manual portal step after approved deployment.

`build_register_setup.py` prepares typed field requests, a stopped manual register-setup flow and an offline complete-snapshot validator. `deploy_register_setup.py` prepares private bindings by default; its separately approved deploy stage creates/activates only that setup helper through Dataverse. No site or permission changes are included. After approved deployment, execute the manual helper with Run in the portal and verify actual schema/access before binding full intake. Existing lists are read without automatic alteration. The full-intake candidate now has separate disabled archival gates. See docs/CLOUD_PIPELINE.md for the current boundaries.

`build_intake_flow.py` constructs the stopped full Workflow 1 candidate, current gross-only register schema and diagnostic-only first slice. `deploy_intake_diagnostic.py` prepares bindings offline by default; approved create/share/update-stopped/activate-diagnostic stages use documented Dataverse APIs and existing connections. A private config is mandatory, caller/organization and tester identity are checked, retries are disabled and per-attempt evidence is retained. The active diagnostic has no file-write, archive or inference actions. Do not treat the full candidate as tenant-validated.

`refine_invoice.build_poc_payload` and `validate_poc_fields` provide the new source-only gross-target contract without changing the historical EXP-02 command or seven-field metrics. Neither helper performs a call. See docs/CLOUD_PIPELINE.md for current approvals and missing native evidence.

## Historical and reusable experiment helpers
# Experiment helpers

`extract_invoice.py` implements EXP-01 with the Python standard library and existing Azure CLI. See `docs/EXP-01.md`. It reads only an existing resource and submits a synthetic document for analysis. It does not create or reconfigure cloud resources. Authentication and detailed evidence remain private.

`refine_invoice.py` implements the single-attempt EXP-02 hosted comparison. It reuses saved source text, captures credentials only in memory, enforces the approved completion-token cap, and evaluates Ground Truth only after inference. Read `docs/EXP-02.md` before running it.

`evaluate_invoice_batch.py` evaluates four additional synthetic fixtures under a separate fixed budget. It keeps correct absence distinct from required-field acceptance and preserves provisional review dispositions. Read `docs/EXP-03.md`; never remove attempt guards to retry a started batch.

`validate_saved_results.py` replays the five saved DI/refined results against local validation policy without cloud calls or Ground Truth. It preserves originals and creates a new private tester-review queue. See `docs/VALIDATION_POLICY.md`.

`build_review_html.py` builds one standalone HTML from maintained template/CSS/JS sources, with CSP hashes. `build_review_kit.py` packages that HTML with original synthetic PDFs for annotation, withholding model results in a separate private file. `check_annotation_work.cjs` verifies returned reference/work JSON against original PDF identities and recomputes normalization/comparisons. `check_review_decisions.cjs` remains available for legacy version-1 checkpoint exports only. No automatic cloud writeback occurs.

`report_pipeline_readiness.py` inspects saved component runs and explicitly reports that connected end-to-end evidence is not established. See `docs/REVIEW_TOOL.md`, `docs/DATA_NORMALIZATION.md`, and `docs/PIPELINE_PROOF_PLAN.md`.

`setup_cloud_storage.py` discovers the authenticated owner?s existing business drive; `--apply` adds only dedicated project folders and a compatible personal register. `build_cloud_flow.py` generates a stopped native definition; `bind_cloud_flow.py` validates private target bindings without keys. `collect_cloud_review.py` checks downloaded native artifacts and replays full local validation without inference. See `docs/CLOUD_PIPELINE.md` for authentication, permissions, deployment limits and unimplemented native parity/writeback gates.
