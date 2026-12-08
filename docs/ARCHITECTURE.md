# Invoice automation architecture

Updated: 2026-12-08. This is the current design and implementation boundary. See [cloud implementation](CLOUD_PIPELINE.md), [proof plan](PIPELINE_PROOF_PLAN.md) and [public status](../PROJECT_STATUS_PUBLIC.md).

## Actual deployed slice

The first Workflow 1 slice is deployed and activated in diagnostic-only form through the documented Dataverse Web API. It filters new Inbox messages by a controlled sender and the subject prefix `[POC-RECHNUNG] TC-`, then reads metadata for the selected shared operational folder. Two full co-owner grants were applied and read back. An actual email-trigger run and tester-side visibility remain unverified. The deployed definition contains no file-write, email-archive or inference actions.

The local full-intake candidate, new gross-only register schema and executable reference contract are implemented and offline-tested. They are not equivalent to a deployed, validated full intake workflow. The three historical diagnostic/send flows remain unchanged.

## Target two-workflow design

```mermaid
flowchart TD
    M[Existing Outlook Inbox: controlled synthetic sender and subject] --> W1[Workflow 1: inspect every attachment]
    W1 --> S[Save eligible PDFs independently in verified shared operational input]
    S --> A{All PDFs verified and no disallowed attachments?}
    A -->|Yes| E[Archive email]
    A -->|No| X[Keep message and record stage failure for review]
    S --> W2[Workflow 2: one stable case per source PDF]
    W2 --> D[Readability and existing DI extraction]
    D --> G[Source-only GPT: identification fields and gross total]
    G --> R[Persist partial values in invoice register]
    R --> V[Current minimum-field validation]
    V --> K[DUP-01: compare only other completed records]
    K -->|Match or uncertainty| H[Stop new case; review with original case reference]
    K -->|Pass agreed gates| F[Year/month filing and safe display filename]
    F --> L[Verify final link and close case]
```

Workflow 1 does not wait for downstream extraction before deciding email archival. Eligible PDFs are saved even when another attachment is disallowed, but a mixed message remains unarchived for manual review under the selected conservative behavior. This technical selection still needs final process sign-off. No separate permanent email-status register is introduced.

The preferred operational target is an existing team-shared work/school OneDrive folder, separate from test fixtures. It belongs to another account, so previous owner-folder diagnostics cannot be reused as target proof. Microsoft's OneDrive connector does not support cross-drive access, including shared shortcuts. The existing SharePoint connector against that existing personal site's library is the proposed alternative to test; no new site or storage migration is implied. Files, register, mailbox, connection and flow permissions remain separate. A second independent file-created trigger remains unverified. See [connector limitations](https://learn.microsoft.com/en-us/connectors/onedriveforbusiness/).

## Current business contract

`src/poc_contract.py` implements POC policy 1.0 without changing historical experiments. Required PDF values are supplier, invoice number, invoice date and gross total including VAT. Due date is optional. Net and tax are not separate target extraction or acceptance fields. Unchanged raw historical service evidence can contain additional fields; this does not add target requirements. The new source-only refinement builder uses a gross-only strict schema and reuses source-grounding checks.

DUP-01 normalizes NFC/casefold, whitespace, Unicode dash punctuation and explicit period variants. It preserves leading zeros, accents, slash and mathematical minus. Only other records with status exactly `Abgeschlossen` are eligible originals. A match stops the new case with `Duplikat erkannt`, manual review and original record ID; the original is not modified or deleted. If several completed originals match, the implemented deterministic tie-break is lexicographic record ID, not an asserted chronological ordering. Concurrent in-progress matches are deliberately outside this rule.

Dates remain valid ISO values internally. Final display filenames use `DD.MM.YYYY_InvoiceNumber_Supplier.pdf` in invoice year/month folders. Missing keys block filing; unsafe characters are replaced, long components receive stable digest suffixes, and a collision requires an explicit stable record ID or review. Canonical decimal gross values are preserved alongside a proposed numeric display column.

Partial source fields are nullable during ingestion. System identity/receipt/status/change time are required; final link is required for completion and reason for failure. The proposed case register can reserve one transport case before source persistence; Workflow 2 must reuse that case and wait for its stored-source receipt, not create another case or analyze an incompletely saved file. This contract still requires native integration testing.

## Faults and proof boundaries

TC-15/FR-10 uses existing stage-specific errors and a reason, never a new general technical-error business status. Workflow 1 records branch/run outcomes; its test-only simulated failure path is disabled by default. Offline simulation proves stop/isolation behavior, not real connector exception handling. The currently linked test workbook does not contain TC-15, so exact acceptance-row mapping remains pending.

Ground Truth never enters extraction prompts. Review package creation is not tester acceptance. No automatic payment, accounting posting or inferred paid status is implemented. Full Workflow 1, Workflow 2, actual review/writeback and the correlated five-scenario POC remain incomplete. Larger acceptance and production readiness are separate gates.
