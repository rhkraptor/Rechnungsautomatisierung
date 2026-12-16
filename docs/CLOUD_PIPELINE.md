## Single-case extraction pilot — 16 December 2026

Keep the IT-01 message and case for the receipt diagnostic. The earlier test verified byte equality and register creation on the previous definition. No repeat email or budget initialization is needed.

Run this command with the credential-free transport configuration used for registration.

```powershell
python -B scripts/build_extraction_flow.py --config private/ai-transport/prepared/transport-config.private.json
```

The output in `private/workflow2-preparation/extraction-stopped.private.json` is a manual flow for review. Both enable flags are false and no invoice is selected. The builder makes no cloud calls. The separate `prepare_stopped_binding` function checks the supplied connector metadata against the generated API, code, operation, environment and connection schema. It requires a unique connected instance of each AI service. Verify the actual DI endpoint and connection references before deployment.

1. Select the original subscription explicitly for Azure metadata checks. The CLI default may refer to another project. Enter keys only in the authenticated connection forms. Skip the connector test action to avoid unreserved inference.
2. Verify the source helper's `Source_backfill_receipt` and the subsequent read-only `Workflow2_preflight_receipt` for the same pilot case. A green run with `Original_or_source_changed` or `Receipt_pending` fails this check. Inspect the named Boolean diagnostics privately.
3. Before any authorized live pilot, verify the disabled deployment, then pin the approved synthetic item number and stable record ID. The candidate checks the deterministic source path independently from the file ID, brackets the read with version checks and validates the PDF signature and size. Full PDF readability requires separate evidence. DI retains the first-page scope. Its inputs follow the [Microsoft connector reference](https://learn.microsoft.com/en-us/connectors/formrecognizer/).
4. Each service needs its own conditional ledger update and exact readback. The second requires the first reservation for the same case and source. An uncertain update or failed call retains its reservation. Never reset, release or automatically retry. The GPT request contains verified DI text and no reference answers.
5. After each call, recheck file and row versions. A changed source, stale row or failed readback requires investigation. On stable inputs, a failed service writes the existing extraction error and a fixed reason. Grounded partial values remain in `RefinedJson`. Complete values also populate the business columns. The versioned write preserves `RawJson` and its source receipt. Extraction and validation history share the commit time. This slice does not archive raw DI responses.
6. Require the matching `Writeback_receipt_*` and independently compare the register to the PDF. Hand off to review. A checked field set still requires semantic review, authoritative DUP-01, final filing, link verification and completion. Automatic triggering, invalid-document routing, archival, report refresh and full acceptance require separate native evidence. Use the [reporting guide](POWER_BI.md) for FR-09.

## Historical intake-only deployment — 13 December 2026

The approved update to INV-POC-01-Email-Intake is active. Exact saved-definition/state readback and both existing co-owner grants passed. Tenant validation initially rejected excessive action nesting, then an Update item requirement for Title. Sequential guarded phases and version-checked partial SharePoint updates corrected both; the final deployment was accepted. All 123 offline tests passed.

This enables controlled synthetic PDF intake, byte readback and per-attachment register receipts. Emails remain in place; no archival or DI/GPT actions exist in this deployed slice. No inference budget was consumed. A new email with subject `[POC-RECHNUNG] TC-11 INTAKE` and one synthetic PDF is now needed to verify actual connected execution. Deployment success is not a passed intake run or complete POC acceptance. Source digests, shared inference reservation, archival and Workflow 2 remain outstanding.

## Workflow 2 source and canonical ledger binding

`scripts/build_workflow2.py` prepares three stopped manual helpers, not an extraction-complete flow. Source receipt backfill accepts a numeric invoice-register item ID and reads that authoritative Stored case. It searches only the case's exact internet message ID, requires one message with the configured synthetic sender/subject, retrieves the referenced attachment and compares it with source bytes bracketed by matching metadata. It preserves existing RawJson keys, conditionally writes only the source receipt and verifies the full saved document. Source files, mail and invoice business statuses are untouched. A transport fallback ID that cannot resolve as an internet ID stops; the helper does not broaden its query.

The initializer needs an explicitly bound original authorization reference and two disabled-by-default approval flags. It verifies the control/key identity, creates a five-DI/five-GPT empty ledger only when its unique key is absent, then verifies readback. Existing or ambiguous results cause no reset/overwrite; absence of a success receipt is not a new initialized budget. Creating another authorization reference is not an implicit new allowance. Keep one stable reference for the originally approved experiment.

Read-only extraction preflight accepts the same numeric case ID, parses its version receipt, brackets a binary source read, verifies PDF header/encoded size/file identity/version and checks the exact canonical ledger, caps and used counts. It creates no reservation and does not authorize or perform inference. A completed case or missing receipt/ledger cannot produce Workflow2_preflight_receipt. This pilot is manual; an automatic event-triggered worker, actual inference transport and downstream processing remain later integration steps.

`deploy_execution_control.py` prepares these helper bindings without authentication. Approved apply requires passed native readiness and stale-write proof actions plus exact saved helper definitions for the same sites. `deploy_intake_storage.py --source-version` similarly requires those proofs and accepts only the known current intake definition or exact new candidate; both co-owner grants are checked before/after. It has a separate backup/report and no inference/archive actions.

```powershell
python -B scripts/build_workflow2.py
python -B scripts/deploy_intake_storage.py --config private/workflow2/config.private.json --source-version
python -B scripts/deploy_execution_control.py --config private/workflow2/config.private.json --purpose source-backfill
python -B scripts/deploy_execution_control.py --config private/workflow2/config.private.json --purpose budget-initialize
python -B scripts/deploy_execution_control.py --config private/workflow2/config.private.json --purpose source-preflight
```

All commands above are offline preparations. Separate approval is required for cloud apply and canonical initialization. Manual portal runs remain necessary after helper deployment. Neither new Azure resources nor AI/archival activation is included. 147 offline tests passed; the new native helpers are not yet tenant-tested.

Read-only PAC connection inventory used the verified Dataverse URL (the environment display identifier is not accepted by this verb). It showed Dataverse, Outlook, OneDrive and SharePoint connections, with no formrecognizer or azureopenai connection. The [Document Intelligence connector](https://learn.microsoft.com/en-us/connectors/formrecognizer/) and [Azure OpenAI connector](https://learn.microsoft.com/en-us/connectors/azureopenai/) contracts were inspected. Native transport still needs secure connection configuration and verification that the selected request route supports the existing model, strict evidence payload, 1,024 completion tokens and no automatic retries. No API credentials were requested, exposed or persisted, and no new connection was created.

## Native control readiness passed; budget proof candidate

Both approved manual helpers passed. The existing archive folder is readable through Outlook HttpRequest and stored fixture metadata satisfies the identity/version/size gate. The setup helper created the separate execution-control list, added both fields and read back the schema. Original direct Graph 403 remains a client-route restriction, not evidence that the native connection is blocked.

`create_budget_proof_flow` prepares a stopped one-time diagnostic, with explicit deployment purpose `budget-proof`. It checks list identity, required/indexed/unique text key and required Note payload, creates a labelled diagnostic row only when absent, then uses the existing native reservation fragment. After successful reservation/readback, a deliberately stale MERGE using the pre-reservation ETag must return 412. A fresh read must retain the saved ledger JSON. If the stale write unexpectedly succeeds, it touches only the diagnostic row's label and the proof fails; no live budget or invoice is involved. Subsequent runs with an existing diagnostic row report retained/no-retry, not a passed proof. No cleanup/reset is automatic. This is native conditional-update evidence to be collected, not yet a passed concurrent-worker test.

141 offline tests passed. New helper deployment and creation of that single diagnostic row require approval. No real call-budget initialization, source-method activation, inference, email move, permission change, list alteration or Azure provisioning is included.

## Connected intake and native control path — 13 December 2026

The controlled intake run passed: Get_attachment, Reserve_case, Create_source, Read_back, Verify_bytes, Save_source_receipt, Read_saved_receipt, Verify_saved_receipt and Intake_receipt succeeded. An expected missing-file probe was handled by the create-only-after-404 branch. Runtime was about 8.77 seconds. No extraction/archive action exists in that deployed definition. This is intake evidence, not full POC acceptance.

`scripts/build_execution_control.py` prepares stopped native candidates, not tenant-certified deployment packages. `create_versioned_intake_flow` preserves the flattened intake but brackets binary equality with matching file metadata and persists a sourceReceipt inside RawJson while retaining other existing keys. The version/size/file identity receipt is read back before counting success. `source_version_readiness` brackets the subsequent worker read and can call `reserve_shared_version_source`. This proposed method depends on trusted authoritative connector reads and is explicitly not a cryptographic digest. No active source policy is silently replaced; use requires an approved binding and native metadata proof. Historical SHA checks and budgets are unchanged.

`create_control_setup_flow` targets only a proposed INV-POC-Execution-Control list on an existing authorized site. LedgerKey is required, indexed and unique; LedgerJson is required plain multiline text. Only a genuine 404 permits creation; existing lists are read without repair. It never initializes a budget. `native_budget_actions` reads one configured ledger row, validates the authorization/caps, filters used service/case attempts, MERGEs with the exact captured ETag, then reads back the reservation. It offers no release, reset or retry, and no inference actions. Caller-side source gating is mandatory. The disabled manual diagnostic is restricted to diagnostic authorizations and must never target the real live-call ledger. Native conditional-update/concurrency proof remains outstanding.

`create_readiness_flow` reads only the existing well-known archive folder through Outlook HttpRequest plus stored synthetic fixture/file-version metadata through SharePoint. No message bodies, mail movement, storage creation or AI calls are included. Direct Graph folder discovery returned 403; native connector discovery is still unproven.

`scripts/deploy_execution_control.py` prepares by default, without authentication. A specifically approved apply creates/activates only a manual setup or readiness helper, reusing verified existing connection references and checking exact definition/state. Unknown existing definitions block without mutation; no permissions are granted. A setup helper needs a manual portal run before any list creation. Activation is not a passed native diagnostic.

```powershell
python -B scripts/build_execution_control.py
python -B scripts/deploy_execution_control.py --config private/control/config.private.json --purpose readiness
python -B scripts/deploy_execution_control.py --config private/control/config.private.json --purpose setup
```

140 offline tests passed. Both helper deployments and control creation require approval. No budget initialization, Azure compute, permissions, invoice-source changes, AI calls or mail moves are included in this first approval boundary.

Connector contracts were checked against Microsoft's [SharePoint file metadata reference](https://learn.microsoft.com/en-us/connectors/sharepointonline/#get-file-metadata-using-path), [conditional list updates](https://learn.microsoft.com/en-us/sharepoint/dev/sp-add-ins/working-with-lists-and-list-items-with-rest) and [Outlook HTTP request operation](https://learn.microsoft.com/en-us/connectors/office365/#send-an-http-request). These references support the proposed mechanism; they do not prove tenant permissions or candidate execution.

## Offline source/budget/archive increment — 13 December 2026

`prepare_source_digest` accepts an authoritative Stored case, matching file identity and equal nonempty original/stored bytes. It refuses conflicting hashes and returns only a SourceSHA256 patch; the caller must perform a versioned write/readback. The active flow does not compute or persist this hash yet.

`shared_budget_document` prepares a schema only; never initialize a missing live ledger automatically. `reserve_shared_source` checks source integrity before accessing the ledger, validates the existing authorization/caps and attempts one atomic compare-and-swap. Five DI and five GPT attempts remain the limits, with GPT completion tokens capped at 1,024. Conflict, missing/corrupt state or uncertain acknowledgment blocks inference without retry; committed reservations remain consumed. The adapter must implement durable conditional updates against one canonical store. In-memory concurrency tests prove the contract logic only, not SharePoint/Power Automate coordination. Native binding, access controls and durable storage proof remain necessary before live use.

`create_intake_archive_flow()` is a separate stopped candidate, not an update to the approved intake-only flow. It reuses exact source/receipt verification and adds MoveV2 only under the complete-success branch and two disabled-by-default archival flags. Invalid/mixed/partial/no-attachment runs retain mail. Move failures use the existing archival error outcome, without changing invoice business status. The intake-only deployment utility cannot activate this definition. The existing destination folder must be identified, read-only verified and explicitly approved before a deployment path is added. No automatic folder creation or AI calls are proposed for this slice.

All 132 offline Python tests passed. No cloud changes, native archival proof, inference or full POC acceptance occurred in this increment.

# Current implementation checkpoint — 2026-12-13

## Intake-only deployment candidate

`create_intake_storage_flow()` joins source storage and per-attachment register cases but removes all email-move branches/parameters and contains no inference. Its initial subject prefix is `[POC-RECHNUNG] TC-11 INTAKE` for the controlled sender. Target-list identity is read before writes; source bytes and the persisted case/file/path/Stored receipt are checked before counting an attachment. Partial/mixed failures keep the email. This is not a complete invoice-processing or archival flow. Source hashes are still absent and identifiers exceeding the current 255-character indexed fields stop explicitly.

`deploy_intake_storage.py` prepares offline by default. An approved apply updates the SAME intake flow, checks successful native action evidence against matching source/register definitions, verifies current definition/co-owner grants, backs it up and verifies state/definition/grants after activation. It creates no cloud resource and performs no permission changes. Unknown definitions or grants block before mutation; uncertain operations require inspection rather than automatic retries. Current read-only inspection passed; 123 Python tests passed. No full-intake deployment or live run occurred yet.

```powershell
python -B scripts/deploy_intake_storage.py --config private/intake/config.private.json
```

The reviewed example contains private-state/proof placeholders. Do not clear or regenerate inference budgets to prepare intake. Owner-reported tester List editing access is recorded; individual tester confirmation was waived as a continuation gate. Prior component-proof and register-setup history follows; references to mandatory tester confirmation there no longer block this preparation.

The active one-file storage-proof flow and both co-owner grants were refreshed read-only; PAC still selects the expected environment. Its earlier native save/readback passed. No cloud configuration was changed in this preparation.

`scripts/build_register_setup.py` builds a stopped manual setup flow and typed REST/XML manifest for a new `INV-POC-Invoice-Register`. `verify_register_fields` checks a complete field snapshot for required/type/date/number/choice/uniqueness/index constraints without modifying anything. Expected PDF business fields remain nullable on ingestion; gross-only target fields and existing stage statuses are preserved. The register is separate from the historical test list, using its observed existing personal-site context. No new site is proposed.

The setup uses the existing SharePoint connection's [HTTP request action](https://learn.microsoft.com/en-us/connectors/sharepointonline/#send-an-http-request-to-sharepoint) and [list REST operations](https://learn.microsoft.com/en-us/sharepoint/dev/sp-add-ins/working-with-lists-and-list-items-with-rest). Both enable/creation flags default false. A real 404 plus explicit creation flag is required to create; existing or partially created lists are read without automatic alteration. Read failure never becomes permission escalation or creation. Native tenant validation and semantic schema/access proof remain pending. A creation receipt explicitly does not certify the semantic schema.

`scripts/deploy_register_setup.py` prepares locally by default. Its separately approved deploy stage uses Dataverse, checks organization/caller, persists the helper identity before creation and verifies the exact definition/state. It reuses existing connection references and changes no business flow or permissions. The installed PAC commands inspect flows/actions/runs; the supported execution step for this manual helper is **Run in the portal** after deployment. No unsupported flow-run endpoint is used.

```powershell
python -B scripts/build_register_setup.py
# Use a private config based on the reviewed example, with the verified register_site_url.
python -B scripts/deploy_register_setup.py --config private/register/config.private.json
```

The full-intake candidate now guards source operations behind a valid reserved case, records caught storage failures and separately checks `EnableArchival`/`ArchiveTargetVerified` (both false by default). Archival also requires successful iteration, complete saved counts and no errors. The archive target is not bound. All 112 Python tests passed. No helper/register was deployed; no AI budget was consumed/reset. Native digest persistence and shared inference reservation, independent Workflow 2, actual access/acceptance and complete pipeline proof remain open. Next seek only the concrete helper/register creation approval; do not activate full intake or archival under that approval.

## December 9 implementation history

**Approved follow-up deployed:** the same flow is now active in the one-file storage-proof form. `deploy_intake_diagnostic.py --stage update-storage-probe --apply-approved` verifies the known current definition and co-owner grants, backs them up, stops/updates/reactivates the flow, then reads back exact definition/state/grants. Four new transition tests bring the Python suite to 100. No deployment creates a file directly: one new controlled synthetic standard-PDF email is needed. Actual save/readback remains pending; archival, register updates, deletion and inference are absent. No new site, folder or flow was created. Do not treat this approval as full-intake or inference activation.

**New verified result:** one native email-triggered run succeeded, including `Read_shared_folder` and `Diagnostic_receipt`; the unmatched branch was skipped. The shared operational folder metadata read through the configured connector is now verified. Direct Graph/REST restrictions below remain route-specific historical findings. Tester-side access, target write/readback, independent document trigger and full invoice processing remain unverified. No file writes, archival, inference or configuration changes were performed for this inspection. Subsequent cloud writes require a concrete approved change; the following December 8 pending-run wording is historical.

The current diagnostic slice is deployed and activated through the documented Dataverse Web API. Two full co-owner grants were applied and read back; an actual tester login/run-history check is still pending. PAC lists the new flow. It filters fresh Inbox messages by a verified sender and `[POC-RECHNUNG] TC-`, then reads shared-folder metadata only. It contains **no file-write, archive, register-create or DI/GPT actions**. Activation is not a successful trigger run.

## Implemented code and reproducibility

Local follow-up: `src/inference_budget.py` now joins source verification to an atomic SQLite reservation. It limits each service to five attempts, rejects repeated case/service reservations, validates the GPT completion-token cap and retains uncertain reservations. Eight new tests include concurrency, bringing the full suite to 95. Explicit initialization is required and cannot overwrite a ledger. A missing ledger never creates a fresh budget. This is a local adapter only: it is not deployed, does not coordinate copied databases/devices/cloud flows, and does not replace the required shared native budget guard. No real budget was reset or consumed.

| Component | Actual scope |
|---|---|
| `src/mail_intake.py` | Executable adapter contract: independent PDF saves, readback receipts, idempotency for identical transport IDs, mixed/invalid/partial-failure retention, conditional archive, safe test-only failure isolation |
| `src/poc_contract.py` | Gross-only minimum fields, DUP-01 completed-original lookup, stage errors and safe final filename/year-month path |
| `refine_invoice.build_poc_payload/validate_poc_fields` | New gross-only request/grounding adapter; historical seven-field builders/results unchanged |
| `scripts/build_intake_flow.py` | Stopped full native intake candidate, current register schema and diagnostic-only first slice; no cloud calls |
| `scripts/deploy_intake_diagnostic.py` | Approved diagnostic lifecycle via documented Dataverse APIs; private config, caller/organization checks, no retries, per-attempt evidence, no generic Flow-service mutations |

```powershell
# Offline candidate generation; private output only.
python -B scripts/build_intake_flow.py
# First copy the example to a NEW private config and replace placeholders using verified metadata.
python -B scripts/deploy_intake_diagnostic.py --config private/intake/config.private.json
# Read back an already created diagnostic; no cloud mutation.
python -B scripts/deploy_intake_diagnostic.py --config private/intake/config.private.json --stage inspect
```

The example is `config/intake-diagnostic.example.json`. Mutation stages require both the relevant user approval and `--apply-approved`: `create`, `share`, `update-stopped`, `activate-diagnostic`. They are not blanket authorization for another environment, another flow or full processing. Identity lookup checks use both directory and Dataverse IDs; flow co-ownership does not transfer mailbox ownership or file/List access. Connection references bind existing connections without copying credentials.

A real tenant validation error rejected secure outputs on a Compose action. The new builder now protects connector inputs/outputs without that unsupported built-in setting; the corrected diagnostic activated successfully. This does not certify every action in the full candidate. The historical generator remains unchanged and unvalidated.

Microsoft documents solution-aware flow creation, sharing and activation through Dataverse; direct Flow-service mutation APIs are explicitly unsupported. See [manage flows with code](https://learn.microsoft.com/en-us/power-automate/manage-flows-with-code) and [flow sharing](https://learn.microsoft.com/en-us/power-automate/guide-to-cloud-flow-sharing-permissions).

## Actual feasibility gates

1. **Tester and trigger:** server-side co-owner grants are verified, but a tester must confirm the flow appears and edit/run-history access works. Then one fresh controlled diagnostic email is needed. No emails were sent by the agent. Do not announce ordered invoice testing ready without the isolated run.
2. **Operational shared folder:** direct Graph site read succeeded but drive enumeration was empty; direct SharePoint REST folder read returned HTTP 401. Neither proves absence of the folder. The OneDrive connector cannot use another account's drive/shortcut. The existing SharePoint connector on that existing personal site's library is the proposed alternative and now the diagnostic target. No location was switched or migrated.
3. **Full intake:** the local native candidate reserves one per-PDF case/transport receipt in the invoice register, probes before create, verifies returned bytes and file identity, and archives only when every attachment is an eligible saved PDF. It does not create a permanent independent mail-status database. Native case schema, connector binary representation, ID length, concurrent writers, redelivery and error recovery need validation. Repeated deliveries with changed connector IDs are not proven idempotent.
4. **Workflow 2:** must reuse the case and wait for `SourceState=Stored`; file-created events can precede the receipt update. Independent trigger and readiness handling remain unimplemented/unverified. Source text/hash, budget reservation, DI/GPT parity, current validation, persistent completed-only DUP-01 lookup, review, final filing and link/closure must then be connected.
5. **Current sources:** gross-only and DUP-01 decisions are reflected in code. The latest linked requirements export contains FR-01–FR-09 and stage error rules; the linked test workbook contains TC-01–TC-05, not TC-15. The dated checkpoint's TC-15/FR-10 proposal is implemented offline using existing errors, with no new general technical-error status. Exact updated acceptance-row mapping remains a dependency.
6. **Costs and acceptance:** diagnostic work consumes zero DI/GPT attempts. The existing five-plus-five, 1,024-completion-token, no-retry bound remains. Larger acceptance, actual human review, runtime/license/DLP and production readiness remain separate gates.

## Next approved boundary

The user authorized the named diagnostic deployment, two co-owner grants and read-only synthetic operation only. Full file writes, email moves, register/folder creation, storage permission changes and inference activation are **not** authorized by that diagnostic approval. After native folder/trigger and tester checks, prepare the exact additive register/bindings/processing diff for approval. Retain the same flow identity and repository as the implementation evolves.

Use [architecture](ARCHITECTURE.md) and [proof plan](PIPELINE_PROOF_PLAN.md) for the current contract. The following earlier plans are retained as history; net/tax target-field wording, unresolved duplicate decisions and older access failures there are superseded by this checkpoint.

## Historical implementation plans — not activation instructions


# Current two-workflow implementation plan

Updated: 2026-12-04 after source reconciliation. [Architecture](ARCHITECTURE.md) is the current design; [proof plan](PIPELINE_PROOF_PLAN.md) owns FR/test/evidence trace. The implementation and native register are not deployed. Detailed source quotes, workbook locations, discussions and decision owners remain in the private reconciliation.

## Discrepancies and pending decisions

| Area | Existing artifact / gap | Proposed reconciliation | Approval/evidence gate |
|---|---|---|---|
| Storage | Owner work/school OneDrive plus personal List differs from reference SharePoint file storage | Explicit input/final/evidence folder and List mapping; correct OneDrive trigger; cloud-only operation | Owner selected POC adaptation; team access/handoff acceptance and authorized-user test pending |
| Flow split | Existing generator is a single stopped draft | Separate email intake/storage/archive from stable per-PDF processing | Review contracts; do not activate old generator as final design |
| Business fields | Seven-field v0.1 and legacy text-column schema | Nullable ingestion; required supplier/number/date/gross gates; due date optional; case/receipt/status/time required; final link and error reason conditional | Schema types, decimal/currency handling and status vocabulary not frozen |
| Source conflicts | Overview/deep workflow disagree on mail archive timing; failure table uses success labels on error rows | Propose detailed Workflow 1 archive-after-save behavior and truthful failure states | Business owners must confirm corrections; originals stay unchanged |
| Duplicates | v0.1 preserves case/punctuation and marks both cases | Specify character variants and stop normal progression; retain original/new-case provenance | Case/punctuation/leading-zero equivalence and review/original handling pending |
| Review | Offline tool exists, no real decisions/writeback | Explicit human boundary, versioned decisions and conditional continuation | Tester acceptance and actual update/readback pending |
| Filing | No final year/month naming/link contract | Safe invoice-date_number_supplier name, collision policy, original provenance, link before completion | Missing-key, collision and archive/link failure tests required |
| Evidence | Component runs and native diagnostics only | Correlated two-flow receipts plus expanded negative cases | No end-to-end/production claim before execution |

## Safe implementation order

1. Preserve reviewed source snapshots and unresolved conflicts. Source workbook was read and freshly hash-matched to the prior copy; all three diagrams were visually inspected. An independent session's inability to read a source is not proof this workspace lacks it. Business-input provenance remains unverified.
2. Confirm the storage mapping and team access separately for files, List, flows and mailbox. Confirm duplicate normalization, stop/review semantics and which completed original may change.
3. Define register and state contracts: stable identity, receipt time, nullable raw/refined/canonical fields, gross/net/tax separation, status history, error reason, final link and review provenance. Proposed technical timestamps must preserve original date semantics. Approve truthful failure labels and allowed transitions.
4. Define Workflow 1 behavior for each attachment, relevance, no/mixed attachments, partial save and archive failures. Persist transport identity so redelivery cannot silently duplicate files or inference. Do not invent a permanent independent mail-status register.
5. Define Workflow 2 case/readability, identification/cost extraction, partial persistence, business gates, duplicate stop, review continuation, year/month final filing and link/closure. Isolate faults per case and preserve the global bounded-call guard across both flows.
6. Implement and verify offline first, preserving legacy experiment code/results. Test connector parameter/runtime parity, licensing/DLP, deployment rights and security in the existing authorized environment before any activation.
7. Explain exact cloud changes and use a supported validated deployment route. Keep inference disabled until bounded live-test authorization is applied. Existing-resource/site/mailbox restrictions remain.
8. Execute only approved synthetic tests and record correlated results, including actual human review. See the proof plan for budget and the separate larger acceptance suite.

Suggested production naming must distinguish POC and production; reuse/rename/replacement requires a component inventory and explicit effects review. No new infrastructure is authorized by a name.

## Historical implementation reference — not the current deployment contract

The sections below describe the earlier single-flow generator and schema. Commands are reproducibility references, not instructions to run --apply or activate now. The legacy schema/statuses, seven-field gates, draft traversal and metadata-discovery failures are historical; successful CLI discovery does not fix direct Graph drive visibility or validate this draft. Reconcile this plan before any provisioning. No deployment or inference was performed by this documentation audit.


# OneDrive and Lists POC implementation

## Scope and actual state

The selected POC uses the owner's existing university OneDrive for PDFs/evidence and a dedicated personal Microsoft List for structured records. No new site, mailbox, Azure resource, app registration or hosting service is created. This is personal-account-owned storage with explicit team sharing, not a managed team site. SharePoint-backed personal Lists still need actual connector/API compatibility tests.

The repository implements a Graph storage provisioner, register schema, stopped Power Automate definition generator, private configuration binder and offline cloud-receipt replay. These are **local implementation artifacts, not a deployed or tested cloud pipeline**. The agent's Graph-token discovery failed because its process could not decrypt the existing Azure CLI authentication cache. Earlier PAC authentication also encountered access-policy rejection. Browser access does not confer API authorization.

A separate native diagnostic read flow has now passed, as recorded below. The existing email-send POC flow remains unchanged. It is an authenticated HTTP-request trigger followed by an Outlook email-send action; it is not invoice intake. Browser screenshots establish an Outlook connection and access to a simple personal List, not successful invoice processing or premium entitlement.

## Storage change

```text
University OneDrive / My files
└── Rechnungsautomatisierung/
    ├── 01-Invoices/     Original synthetic PDFs, named by record ID
    ├── 02-Evidence/     DI responses, source-only LLM requests and completions
    ├── 03-Review/       Private review handoffs
    └── 04-Exports/      Private snapshots

Personal Microsoft List: DF-Invoice-Register
```

The register includes seven header fields, RecordId, source SHA-256, duplicate key, source document ID/link, original filename, native run ID, raw/refined JSON, validation/review JSON and processing status. Amounts/dates are canonical text to preserve exact values; richer display columns can follow. All seven business fields remain nullable during ingestion so a missing-number invoice can be recorded and routed for review. RecordId is required, unique and indexed. The existing exploratory List is preserved.

No sharing permissions are changed by the scripts. Review folder/list permissions separately; folder access does not grant list access. Sync only the dedicated data folder if desired; never share the technical workspace, authentication cache or Git metadata. Cloud processing must not rely on the developer's PC staying online.

## Reproducible commands

Use existing Python and Azure CLI; no new dependency installation is required. Run from the project workspace.

```powershell
# Read-only discovery, using the existing workspace-local Azure login cache.
python -B scripts/setup_cloud_storage.py

# Authorized additive change: dedicated folders and a new personal invoice register.
python -B scripts/setup_cloud_storage.py --apply

# Generate a stopped, inference-disabled definition and register schema.
python -B scripts/build_cloud_flow.py
```

If discovery returns 404, first run `python -B scripts/setup_cloud_storage.py --diagnose`. This only reads identity and enumerates existing drives; match booleans and Graph machine error codes distinguish wrong account/tenant from drive visibility problems without printing personal metadata. The normal setup requires `private/pipeline-setup/expected-owner.private.json` with `account` and `drive_host` set from verified account/browser information. These values remain private. No automatic account/tenant switch or login occurs.

Discovery enumerates `/me/drives` and selects an existing drive by ID. It deliberately avoids `/me/drive`, which Microsoft documents can auto-provision an unprovisioned user's drive. See [Get drive behaviour](https://learn.microsoft.com/en-us/graph/api/drive-get?view=graph-rest-1.0) and [List existing drives](https://learn.microsoft.com/en-us/graph/api/drive-list?view=graph-rest-1.0).

The storage command uses an existing process-supplied `DF_GRAPH_ACCESS_TOKEN` if present, otherwise asks the existing Azure CLI session for a Graph token in memory. Never put tokens in command arguments, files, Git, chat, or screenshots. The script does not log in, scrape browser sessions, request consent, register applications or weaken policy. Failed authentication/permission checks stop execution and produce a private report. Do not retry denied sign-in flows as a workaround.

Graph list creation requires an authorized permission such as delegated `Sites.Manage.All`; a browser's list-creation permission is not a grant of this application scope. No script grants it. A Graph 403 may require an approved administrative route, or configuring the same personal List through the already permitted browser/SharePoint connector. Private-site IDs are derived only from the authenticated owner's existing business drive; unrelated course sites are never searched or selected. Existing same-name storage is reused only after shape/schema checks, not overwritten. Interrupted additive setup can leave partial resources; inspect the report before rerunning. There are no automatic HTTP retries or rollback deletions.

Copy `config/cloud-flow.example.json` under `private/` and populate only verified existing targets/connections. Do not add keys. Then:

```powershell
python -B scripts/bind_cloud_flow.py --storage-targets <private-targets-json> --config <private-config-json>
```

The generated definition is WDL plus connection references. **It is not a Power Automate import ZIP or an ARM deployment.** Deploy/bind it through authorized Power Automate tooling, or use a privately exported native package as the basis for platform-specific packaging. Connector action schemas, parameter support and the tenant validator must accept it first. Do not call undocumented management endpoints or mistake `pac solution import` for standalone flow-JSON import. The Power Automate Management connector offers flow creation but still needs authorized authentication and a valid environment/connection context.

DIKey/LLMKey are secure-string parameters with no default values. Supply them through an approved secret-management/deployment mechanism; the binder never reads or writes service keys. Never paste keys into ordinary Compose actions or a public definition. Secure inputs/outputs are requested for document/API steps, and no automatic emails, sharing links or payments are sent. Verify run-history protection in the actual tenant before activation.

This draft uses HTTP actions to preserve the tested DI/LLM request parameters. These require a license covering premium HTTP features and tenant DLP approval; ordinary Microsoft 365 access is insufficient evidence. Verify the actual trial/license and expiry before activation. See [Microsoft licensing guidance](https://learn.microsoft.com/en-us/power-automate/assign-user-license-service-principal-flow).

## Flow behaviour and bounded live test

The user's initial connected-test budget is up to five DI analyses and five GPT refinements, each refinement capped at 1,024 completion tokens, without automatic retries. The new flow is stopped and `EnableInference` defaults to false. After successful tenant checks, use a dedicated existing mail folder, explicit test sender and subject marker `[DF-SYNTHETIC]`. Only genuinely synthetic, non-inline PDFs up to 20 MB are eligible; the marker is a routing guard, not a content classifier.

The draft reserves a register record before processing. With one trigger run and one attachment processed at a time, existing reservations count against a lifetime limit of at most five records. A reserved/failed record consumes its slot. Duplicate message/attachment intake is skipped; neither failed analysis nor refinement is retried automatically. Do not delete reservations, clone/activate another copy, raise the limit or clear the register to replay a consumed budget. The guard assumes one authorized writer; it is not a distributed quota service or a future production throughput limit.

Sequence: Outlook attachment → OneDrive original → existing DI `prebuilt-invoice` (API 2024-11-30, de-DE, page 1) → bounded trusted-host status polling → saved DI response → saved source-only request → existing GPT-5 mini strict-schema response → saved completion → provisional cloud checks → personal List review queue. Incomplete/refused/failed stages are blocked. Source prompts never read the workbook or human reference exports.

Native checks cover missing values, raw/refined differences, literal evidence presence and suspected duplicate keys; previous matching records are returned to review. They intentionally do **not** claim exact parity with Python's date, decimal, normalization and grounding rules. Every extracted record remains review-required. A native cloud-ready equivalent of the full policy, source hashing, complete duplicate annotations and verified review writeback remain implementation/validation gates before calling the chain fully automated. Original files are never deleted. No payment approval is implemented.

## Review handoff and proof

Download/sync the dedicated project folder and privately export the register as JSON (Graph list items with `fields`, or equivalent records). Then:

```powershell
python -B scripts/collect_cloud_review.py --register-export <private-register-json> --project-folder <dedicated-project-folder> --synthetic-only
```

This verifies saved request/content/schema/grounding, computes local PDF hashes and replays the complete local policy across the exported batch, including both members of duplicate groups. Missing or tampered receipts are reported as incomplete. It produces a private extraction-results file compatible with the offline tester; original filenames and hashes match annotations. It does not call DI/LLM, modify the List or pretend that downloaded artifacts prove the native run's byte-level linkage. Actual native run receipts must link intake, stored PDF, calls and list item. Manually corrected references remain post-exposure and separately versioned.

Follow `docs/TESTER_GUIDE.md` for annotation/review. Actual returned reviews require owner-side verification before any writeback. **Automatic review writeback is not implemented.** The current boundary is an explicit private file handoff; fully cloud-hosted exact validation/review is future work.

## Verification and sources

Run `python -B -m unittest discover -s tests -v`. New offline tests cover read-only versus additive setup, safe reuse, schema mismatch, foreign-host refusal, no unrelated-site provisioning, persistent-budget ordering, no inference retries, secure flow state, private binding, and rejection of tampered/missing receipts. They do not establish cloud API permissions, successful flow import, DLP approval, licensing, live connector functionality or end-to-end success.

Official references: [Graph list creation and permissions](https://learn.microsoft.com/en-us/graph/api/list-create?view=graph-rest-1.0), [drive item metadata](https://learn.microsoft.com/en-us/graph/api/driveitem-get?view=graph-rest-1.0), [Outlook connector operations](https://learn.microsoft.com/en-us/connectors/office365/), [OneDrive connector and cross-drive limitations](https://learn.microsoft.com/en-us/connectors/onedriveforbusiness/), [SharePoint connector](https://learn.microsoft.com/en-us/connectors/sharepoint/), [Power Automate Management connector](https://learn.microsoft.com/en-us/connectors/flowmanagement/), [HTTP asynchronous behaviour](https://learn.microsoft.com/en-us/azure/connectors/connectors-native-http).


## Verified native read milestone — 3 December 2026

A user-executed manual diagnostic flow completed successfully. OneDrive folder listing and SharePoint Get items succeeded; the List action showed HTTP200 and a returned item. Evidence reviewed here is native-run screenshots, not a downloaded run export. This verifies the actions as configured; no write, email intake, premium HTTP, invoice processing or full-chain success follows. Current scripts use the selected project root through ProjectFolderPath rather than creating the older proposed root. Next verify one controlled synthetic file write and one disposable test-List entry, then configure the actual register and the revised two-workflow process.


## Verified native write milestone — 3 December 2026

The follow-up manual write flow passed OneDrive Create file and SharePoint Create item. Browser views showed the created synthetic text file in the selected project folder and its matching test List row. This establishes write access through the configured native connections for those test artifacts. It does not configure the final invoice register or verify PDF processing, conditional archive/move operations, premium HTTP, DI/LLM orchestration or review writeback. Preserve these diagnostic runs and artifacts as evidence; no cleanup is required to proceed. Next retrieve the updated field/error specification and reconcile the register schema and two-workflow design before provisioning invoice-processing resources.
