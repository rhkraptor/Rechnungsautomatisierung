# Native AI transport preparation

Status: connector definition/runtime hook registered after explicit approval and exact readback verified. Native credentialled DI/GPT connections, source preflight and inference remain unproven. The current allowance remains five DI analyses and five GPT refinements, at most 1,024 completion tokens per refinement, no automatic retries.

## Registration evidence and secure connection boundary

PAC initially returned exit code 0 with CustomScriptProvisioningFailed/CS0104: the hosted imports made Formatting ambiguous between XML and JSON. Complete accessible platform inventory and Dataverse readback showed no partial registration. The corrected package uses fully qualified Newtonsoft.Json.Formatting.None and a .NET Standard 2.0-compatible integer HTTP status. One deliberate corrected registration succeeded; failed attempt/evidence were preserved, not silently retried. Exact Dataverse definition/code/host/path/security/hook equality and independent PAC download passed. Publisher metadata/empty policy-list differences in exported properties do not alter the verified control fields.

165 Python tests and 33 actual-script fake-backend runtime cases passed. The local harness now reproduces the hosted XML imports and compares complete response objects, boundaries, nulls and failure envelopes. Source-grounded data can still be semantically misassigned (for example a net amount as gross); successful output explicitly reports semantic_assignment_verified false, manual_review_required true and automatic approval/filing false. This must not be interpreted as a complete invoice acceptance decision.

Connection discovery found no DI/refinement connections. Verified native DI connection declarations use API Key with api_key securestring and siteUrl endpoint; the alternative OAuth connection is a different sharing/authentication mode, not a silent substitute. Existing installed PAC connection create requires tenant/application/client-secret arguments and is not an API-key setup route. Private instructions point to authenticated native forms and verified existing Azure resources; credentials are not read, logged or written locally. No new application identity or undocumented connection-write route is introduced. Connection creation/status/readback, license/DLP, source/reservation activation and live behavior remain open.

The preparation notes below retain historical local-only findings. The registration evidence above supersedes their earlier undeployed status.

## Proposed connections

Use the existing Document Intelligence resource through the native `shared_formrecognizer` connector's `AnalyzeDocumentV40` operation, and the existing GPT-5 mini deployment through a narrow custom connector named `INV-POC-AI-Refinement`. Neither creates or changes an Azure resource or model deployment. The model/services remain those used by the prior experiments; this increment prepares Power Automate transport.

The refinement definition binds one HTTPS Azure origin and one POST route, `/openai/v1/chat/completions`. It fixes the deployment and completion cap in the request schema and carries the reviewed gross-only source/evidence request, minimal reasoning and strict structured output. An API key is declared only as a header security scheme backed by a securestring connection parameter, never as a body parameter/default or exported credential. Connection credentials must be entered only through an authorized secure connection mechanism; never put them in the JSON/configuration files or chat.

OpenAPI schema constraints alone do not prove source grounding, field correctness or canonical reservation. `validate_refinement_request` is an offline exact-contract check; it is not automatically executed by the custom connector. Existing source/evidence/date/decimal/business checks must be integrated and tested downstream. The definition has no dynamic host/URL input or broad generic HTTP operation.

## Reproducible preparation

The prepared connector now includes a materialized C# ScriptBase runtime hook. It compares the request with the exact source-only gross contract and bound HTTPS route before its single explicit backend send. It validates response model, finish/refusal/tool-call state, usage/cap, strict field keys, exact source evidence and supported text/date/gross values. Failure returns an existing extraction-error status with a predefined reason; successful grounding still does not establish semantic correctness, duplicate clearance, payment approval or filing. Its hosted ScriptBase/JSON-library behavior remains unverified.

The generator pins the returned model to the verified snapshot `gpt-5-mini-2025-08-07`; a changed model must fail closed pending deliberate review. It emits `script.private.csx` beside the definitions, and `scriptOperations` binds only RefineInvoice. The Swagger response describes checked fields/values/status, not unchecked raw choices. Nullable Swagger fields use x-nullable; the embedded model JSON Schema retains its original null unions. No second route, new compute resource or secret file is introduced.

Local verification uses the already installed .NET SDK and a trusted existing Newtonsoft.Json DLL with a fake backend. `tests/check_connector_runtime.py --newtonsoft-dll <existing-DLL-path>` keeps build outputs, NuGet source configuration and caches private; package sources are cleared, with no tool/package installation. Twenty-four runtime cases passed with zero network calls. This is local SDK compilation/logic evidence, not .NET Standard 2.0 hosted compatibility, tenant compilation, license/DLP acceptance or underlying retry/redirect proof. The separate Python suite has 165 passing tests.

`scripts/build_ai_transport.py` accepts a private JSON file with exactly `di_endpoint`, `llm_endpoint` and `deployment`. Trusted HTTPS origins are validated before artifacts are written; credentials/extra configuration keys are rejected. The configuration and generated host-bound definitions stay private because endpoint/deployment names are resource identifiers.

```powershell
python -B scripts/build_ai_transport.py --config private/ai-transport/transport-config.private.json
```

Outputs are `api_definition.private.json`, `api_properties.private.json`, guarded action `fragments.private.json` and a preparation report. Preparation makes no network/model requests and reads no keys. The connector properties follow the API-key template generated by the installed PAC CLI. Only reviewed generator/tests/docs are public.

The installed PAC supports custom connector creation. The following is a reference command for a separately approved deployment, not a command executed by the builder:

```powershell
pac connector create --environment <verified-Dataverse-URL> --api-definition-file private/ai-transport/api_definition.private.json --api-properties-file private/ai-transport/api_properties.private.json --script-file private/ai-transport/script.private.csx
```

Use the authenticated Dataverse URL or GUID accepted by PAC, not a display/environment-name string. First inspect existing connector inventory and prevent duplicate creation. Do not retry an uncertain create blindly. Creating a definition is not creating a credentialled connection, granting a license, confirming tenant DLP policies, binding an action or performing inference.

PAC connector list shows solution-aware connectors only; absence from that list does not prove that no matching standalone connector exists. Resolve inventory completeness through supported management access before any create; do not use absence alone as a create-if-missing guard.

## Runtime boundaries

The offline response adapter `scripts/interpret_workflow2_response.py` now joins completed/bounded single-invoice DI output to strict GPT finish/model/usage/schema/source checks and the current gross-only validation/DUP-01 rules. It returns a partial register write plan with expected case/source identities, never a cloud write or source-verification claim. Invalid outputs use existing stage statuses; completed cases are immutable. Optional due dates remain nullable. Complete authoritative duplicate pagination is required before clearing DUP-01. Exact gross decimal stays in GrossCanonical; conversion for the SharePoint Number column is intentionally deferred to the native write adapter. Native integration/versioned persistence/readback, final filing and review remain outstanding. Historical replay removes legacy net/tax keys only in memory and does not establish a fresh gross-only model run.

`create_versioned_archival_flow()` in `scripts/build_execution_control.py` prepares a stopped candidate combining the existing source-version intake and separately disabled archival flags. All-attachment save/receipt gates precede MoveV2; a fixed Graph GET verifies message identity and parent folder before the success receipt. Failures retain the existing archive error branch, with no second move/automatic retry or claim about uncertain message location. This candidate has not been applied or natively executed. Existing active intake remains unchanged.

The DI fragment depends on `DI_reservation_verified`; GPT depends on `GPT_reservation_verified`. Both use retryPolicy none and protected connector inputs/outputs. They are fragments, not a standalone/importable flow: their actual references, canonical conditional reservation/readback, source gate, DI completion/source bounds and downstream validation have to be wired and proved before activation. Do not test a model action directly from the connector test pane before a real approved reservation.

DI uses `prebuilt-invoice`, API version `2024-11-30`, locale `de-DE` and first page only, preserving historical experiment scope. This does not claim multipage coverage. Broader page processing must be explicitly specified and evaluated with actual inputs/quota; it is not silently enabled here.

The GPT request uses only DI source text. Ground Truth remains a separate post-inference evaluation input; never inject workbook answers into prompts. No test invoice content, original private evidence, credentials, endpoint names or deployment IDs belong in public source.

## Actual checks and remaining gates

Read-only discovery reconfirmed the existing DI F0 resource and one provisioned GPT-5 mini deployment in the selected subscription. Metadata does not show key authentication disabled. No keys were read, models called or resources changed. Connection/custom-connector inventory did not show the proposed refinement connector; native DI/GPT connections remain unconfigured.

151 offline Python tests passed, including HTTPS/host/path/credential rejection, fixed route/key-parameter handling, request-cap/schema/prompt tampering and source/reservation prerequisites. No native custom-connector schema validation, credential test, license/DLP acceptance, underlying retry/redirect behavior or live inference is proven. Approval, secure connection setup, native proof and successful source backfill/preflight remain required; budgets have not been consumed by this preparation.

References: [Microsoft custom connector OpenAPI requirements](https://learn.microsoft.com/en-us/connectors/custom-connectors/define-openapi-definition), [PAC connector commands](https://learn.microsoft.com/en-us/power-platform/developer/cli/reference/connector), [Document Intelligence connector operation](https://learn.microsoft.com/en-us/connectors/formrecognizer/), [Azure OpenAI connector reference](https://learn.microsoft.com/en-us/connectors/azureopenai/). These support the proposed interfaces, not successful execution in the project's tenant.

Runtime hook reference: [Microsoft custom connector code](https://learn.microsoft.com/en-us/connectors/custom-connectors/write-code). Current documentation specifies the ScriptBase/Context.SendAsync contract and a two-minute hosted script limit; local code uses only the listed namespaces. Actual hosted limits/libraries and forwarding behavior still need tenant proof.
