# Connected pipeline proof plan
Current measured checkpoint: 83 Python tests passed, including 18 new contract/intake/deployment checks; five original synthetic PDF byte streams were replayed through local adapters with simulated email archive. A controlled local failure and independent success proved reference stop/isolation behavior. These are offline results, not native connector or actual email evidence. The deployed diagnostic is active and both grants read back; no fresh email run or tester-side acceptance is yet verified. No DI/GPT attempts consumed.

Updated: 2026-12-08. Planned acceptance evidence; not executed results. [Architecture](ARCHITECTURE.md) is the current design and [cloud plan](CLOUD_PIPELINE.md) owns implementation order. Five synthetic PDFs are available; an invoice has seven measured header fields, not seven invoices.

## Requirement-to-test trace

FR numbers below identify generic capabilities in the reviewed private requirement source; source text, owners and exact cell locations remain in the private reconciliation. The current dated checkpoint treats FR-10 as failure isolation under existing stage errors, without a new general technical-error business status. The latest linked requirements export now lists FR-01 through FR-09; TC-15 is absent from the currently linked five-case workbook. Preserve the historical workbook versions and verify the missing newer acceptance row rather than conflating TC-15 with an older T08.

| Requirement | Test and expected behavior | Required private evidence |
|---|---|---|
| FR-01 intake/check/store | Multiple eligible PDFs saved separately; no attachment, non-PDF, inline and mixed inputs follow agreed relevance rules | Email/attachment identities, content hashes, independent save results, no accidental overwrite |
| FR-02 email archive | Archive only after every relevant PDF is durably saved; partial-save failure keeps email | Aggregate save evidence and actual archive action/readback; archive-failure outcome |
| FR-03 case/readability | Exactly one stable case per source, unreadable input stops only that case | Trigger/case correlation, receipt time, source hash, readability outcome |
| FR-04 extraction/persistence | Identification and cost candidates retained, including partial results | DI operation/result, source-only GPT request/response, raw/canonical values, matching register readback |
| FR-05 validation | Required-field absence stops normal progression; optional due date does not alone fail current local minimum-field policy | Versioned gate result and field/type/amount checks; legacy experiment scores separate |
| FR-06 duplicates | Compare supplier and invoice number; stop new matching case, reference its completed original and leave the original unchanged | Candidate keys, original/new-case relationship, no silent merge or deletion |
| FR-07 filing | Year/month folders and safe date_number_supplier filename after gates pass | Original-to-final provenance, collision behavior, actual file receipt and hash |
| FR-08 link/close | Completion only after final link is stored and verified | Final link/readback, state/time history; missing-link failure evidence |
| FR-09 reporting | Stored values retrievable through selected export/reporting path | Export/readback matches stored values; no dashboard claimed before implemented |
| FR-10 technical failure | Existing stage-specific error plus reason stops the case; another valid case can continue; no new general error status | Injected/observed safe fault, per-case outcomes, no batch-wide false success |

No permanent independent email-status database is required. Mail delivery identity must still survive redelivery. A duplicate business key is not a transport retry. Review continuation and writeback need real decisions and conditional version checks, not fabricated attestations.

## Five-fixture demonstration

| Input | Observation to verify |
|---|---|
| Standard | Values compared separately from acceptance; disagreements routed to actual review |
| Missing number | Null preserved, partial record retained, normal filing blocked |
| Original | Stable case/source retained for comparison |
| Duplicate | New matching case stopped; completed original remains unchanged and its record ID is linked |
| Two positions | Gross total and identification fields compared; net/tax are historical, item-level values unvalidated |

Additional tests are planned for multiple PDFs, mixed/non-PDF attachments, no attachment, partial save failure, redelivery, archive failure, unreadable PDF, concurrent duplicate arrival, filing collision, missing link and conflicting review updates. Prefer offline/mocked failures before any live injection. Do not send test mail, alter permissions or consume inference merely to document a case.

## Correlation and evidence

Carry stable case/source identity, message and attachment references, source SHA-256, flow/action/run IDs, pipeline/policy version and UTC event times privately. Verify bytes before/after storage and filing. A helper may compute a hash if no tested native operation exists; local verification must be labelled honestly and cannot prove unattended runtime behavior.

Keep DI raw response, source-only refinement request, actual completion/refusal and usage separate from Ground Truth. Real human annotation/review must retain original values, revisions and attestations. Package creation or reference import does not establish a human review. Human file exchange is an explicit manual boundary.

One run chain must link email, source save, case, DI, GPT, validation/register, actual review where required, final filing and link/closure. Do not join unrelated historic component receipts and call them end-to-end. Use private receipts and publish only reviewed generic outcomes. Secure inputs/outputs and access to run history require tenant verification.

## Budget and acceptance limits

A maximum of five new DI analyses plus five GPT refinements is approved for the connected test; each refinement has at most 1,024 completion tokens and no automatic retries. Zero were consumed during this audit. Preserve stopped/inference-disabled drafts and existing attempt guards. Do not clear reservations, clone active writers or increase limits to replay spent attempts. Guard redesign for two flows must preserve the aggregate bound.

The larger acceptance suite remains unexecuted: ten invoice registrations each within 120 seconds of email receipt; ten-case robustness including two bad/eight valid cases; five-case status/error lookup within 30 seconds; complete timestamped case transitions and transfer fidelity over ten cases; authorized/unauthorized access test. These are targets, not observed performance or a license to exceed the current call budget.

Business volume, handling time, return rate and hourly-cost inputs remain assumptions until provenance/measurement is documented. Separate extraction agreement, business acceptance, runtime latency, effective cost and human-review effort.

## Execution gates

1. Verify the deployed diagnostic run and actual tester-side co-owner access; shared storage and independent file trigger remain gates. Gross-only and DUP-01 decisions are implemented locally.
2. Freeze register/status and intake/document contracts, including idempotency, privacy and review continuation.
3. Validate offline behavior; privately verify existing connections, deployment rights, licensing/DLP and runtime parity. Metadata discovery alone is insufficient.
4. Explain concrete additive cloud changes before execution; create no site, mailbox or Azure resource.
5. Deploy disabled flows only through a verified supported route; validate bindings and secret/run-history protections.
6. Activate only the authorized bounded synthetic test; collect actual receipts, review decisions and readback. Record exact blockers.
7. Publish reviewed evidence summaries; keep incomplete cases and remaining acceptance work visible.
