# Updated POC implementation

The current selected storage is the existing owner university OneDrive plus a personal Microsoft List. See [CLOUD_PIPELINE.md](CLOUD_PIPELINE.md) for scripts, the stopped flow draft and deployment blockers. The shared-site route below is the earlier reference design; it does not require creating or using an unrelated site. Native full-policy parity and review writeback are not complete.

# Connected pipeline demonstration and evidence plan

## Current truth

DI invoice extraction, hosted GPT-5 mini refinement and local validation have saved component evidence for five synthetic PDFs. The offline review kit is prepared but real tester decisions have not yet been supplied. Outlook intake, Power Automate orchestration and SharePoint persistence/writeback are not demonstrated. Separate successful scripts are not proof of a connected pipeline. The pipeline readiness reporter explicitly keeps `end_to_end_proven: false`.

The agreed next scope is read-only readiness assessment and a concrete plan, not cloud configuration or new billable calls. Existing experiment call budgets are consumed. No new site, mailbox, model deployment, cloud runtime, connector or flow was created in this step.

## Intended architecture

```mermaid
flowchart LR
    A[Existing Outlook mailbox] --> B[Power Automate trigger and correlation]
    B --> C[Existing SharePoint source library]
    B --> D[Existing DI invoice resource]
    D --> E[Existing GPT-5 mini deployment]
    E --> F[Validation and duplicate checks]
    F --> G[SharePoint draft register]
    G --> H[Private offline review package]
    H --> I[Actual tester decisions]
    I --> J[Verified checkpoint and authorized writeback flow]
    J --> G
```

The offline work-file handoff is an explicit human boundary, not hidden automatic connectivity. Version 2 creates human reference annotations from source PDFs before model results are exposed, then compares predictions in a separate phase. The reference CSV/JSON is evaluation input only: it must never enter DI/LLM inference payloads. Freeze its PDF hashes, normalization version and annotation timestamps before any new evaluation run; later edits remain separately versioned/post-exposure. The existing related fixtures do not become independent test data merely because references are re-annotated. A future authenticated hosted reviewer could replace file exchange, but is not provisioned now. No payment or accounting-posting stage is included.

## Read-only assessment findings and remaining gates

| Gate | Finding | Required before configuration |
|---|---|---|
| Existing DI and LLM resources | User-terminal inference already evidenced | Verify service connections in the selected Power Automate environment; Python authentication is not connector authentication |
| Power Platform CLI | Existing CLI is installed; `pac connection list` in the agent context failed without an active connection/profile | Inventory existing connections from an authorized context; do not equate this failure with absence of tenant connections |
| Target environment/site/mailbox | No target configuration in the agent process | Privately identify an authorized environment, existing site, source library, register/review list and existing mailbox folder |
| Licenses and DLP | Not verified in the actual environment | Test allowed connector/action use and data policies without assuming API access implies connector entitlement |
| DI action/API parity | Not verified | Preserve model, page, locale and API behavior used in the experiments or explicitly revalidate differences |
| LLM action/API parity | Not verified | Must support the chosen deployment, source-only prompt, strict schema, reasoning setting and completion-token cap |
| Validation execution | Current code runs locally | Choose and test a permitted execution path: equivalent native flow conditions or an existing approved runtime. Power Automate does not natively execute these Python files |
| Review transport/writeback | Portable files only; no actual decisions or integration | Agree authorized private transfer, reviewer aliases, reconciliation and update permissions |
| Call budget | Prior budgets consumed | Explicitly authorize a bounded new connected-run budget before any DI/LLM replay |

Microsoft currently lists the DI connector as Standard for Power Automate and the Azure OpenAI connector as Premium. This does not establish the actual tenant's entitlement, DLP approval, action availability or compatibility with the tested GPT-5 request. If a native action lacks required parameters, evaluate an authorized HTTP/custom-connector route; do not bypass policy or substitute Logic Apps as the primary orchestrator without a decision. See [DI connector](https://learn.microsoft.com/en-us/connectors/formrecognizer/), [Azure OpenAI connector](https://learn.microsoft.com/en-us/connectors/azureopenai/), and [licensing guidance](https://learn.microsoft.com/en-us/power-platform/admin/power-automate-licensing/types).

## Concrete stages and proof receipts

Use a fresh correlation ID for each input attachment and carry it through every stage. Keep source SHA-256, source reference, pipeline/policy version, run/action IDs, UTC timestamps and stage outcome in private evidence. Compute source hashes with a verified helper or post-run verifier if the chosen flow path lacks a hash operation; do not assume a native expression exists. No credentials, raw authorization headers or connection secrets belong in receipts, screenshots, exports or public documentation.

| Stage | Planned operation | Required actual evidence per invoice |
|---|---|---|
| 1. Intake | Existing Outlook connection; approved folder/subject filter and PDF attachment handling | Real trigger/run receipt, message/attachment reference privately, correlation ID and original PDF hash |
| 2. Source persistence | Store attachment in an authorized library on the existing site | Actual item/file receipt and hash equality with intake bytes |
| 3. DI | Analyze using the existing resource and tested invoice settings | Accepted operation/result, final status, source hash and saved structured response |
| 4. LLM | Pass DI source text only, with frozen prompt/schema and explicit cap | Exact credential-free request, model/version, response, usage and source quotations; no Ground Truth input |
| 5. Validation | Apply policy v0.1 in the chosen tested execution path | All seven mandatory-field results, arithmetic, disagreements and duplicate flags bound to raw/refined values |
| 6. Draft register | Persist the result as a draft/review-required record | Actual SharePoint item receipt and read-back equality for fields, flags and correlation ID |
| 7. Tester review | Export the bound private package and receive actual decisions | Package hash, source PDFs, actual event history and reviewer attestations; no fabricated review |
| 8. Reconciliation/writeback | Verify checkpoint, check concurrency/version and perform separately authorized update | Actual update/run receipt, read-back status/effective values, retained previous values and review evidence |

Receipts must link the same invoice bytes and correlation ID across one connected flow and the explicit human continuation. Runs must not be stitched together from old unrelated receipts and called end-to-end. A manual handoff must be labelled as such. Secure connector inputs/outputs and restrict run-history/evidence access when configuring the flow; public flow exports must be separately sanitized.

## Proposed register schema and status rules

Design the draft register inside an existing authorized site, never a new site. Fields include correlation ID, source hash/reference, seven raw/refined/effective invoice values, validation flags, pipeline version, stage status, review-package hash and latest review-event reference. Human review events should be append-only records with reviewer alias, time, action, reason and previous-event reference. Exact existing lists and column mappings remain unselected and no list has been created.

Business-required fields cannot all be physically required at ingestion: an incomplete invoice must be stored as a draft with missing values and review flags, not dropped because its invoice number is absent. Enforce all-seven completeness at the validated-value transition. Preserve raw/refined snapshots and separate human effective values. Suspected duplicates remain separate records flagged for review; never silently overwrite, merge, delete or reject.

Use conditional updates/version checks during review writeback so two testers or duplicate flow deliveries do not silently overwrite decisions. Define idempotency and replay semantics for a correlation/source reference before testing. Identical business keys are suspicion signals, not the same as transport retries.

## Five-case demonstration matrix

| Input scenario | Expected observation, subject to actual new run |
|---|---|
| Standard | Seven fields processed; any DI/LLM disagreement routes to review |
| Missing number | Null/absence preserved; draft remains review-required, no invented ID |
| Original | Record and source retained; participates in later duplicate comparison |
| Duplicate contents | Both records retained and suspected-duplicate flags visible across the register |
| Two positions | Header fields processed and two-item observation captured; individual item-value validation remains outside current policy |

The test set is five PDFs with seven fields each, not seven invoices. The known duplicate pair and common layout limit independence/generalization. Success for the demonstration means all five have traceable stage outcomes and appropriate review states, not that all five are automatically accepted. Include failure-path evidence (for example, permission denied or invalid response) when actually observed; never invent passed tests.

## Execution order after the current scope

1. Tester performs the standalone app/device smoke test, annotates original PDFs without model answers, and saves actual private reference JSON/work. Keep the separate extraction-results file withheld until annotation is complete. Review comparison is a second phase after actual extraction; no reference values go to inference.
2. Identify target environment/site/library/list/mailbox folder and inventory existing connector state read-only. Confirm licenses, DLP, parameters and validation runtime.
3. Prepare an exact proposed flow/schema/configuration diff for review. Explain resource/list/flow changes and any costs before executing them; do not create new sites or mailboxes.
4. Approve an explicit connected-run call budget and any permitted configuration changes.
5. Run all five PDFs through the actual Outlook/Power Automate chain, capture private receipts, perform real review and authorized writeback, then independently verify the evidence matrix.
6. Publish only sanitized milestones/screenshots/aggregates after review; keep identities, internal URLs, resource IDs and raw run history private.

The current deliverable completes the offline review tool and planning stage only. End-to-end proof remains a required future result, with the concrete gates above.
