# Invoice automation architecture

Updated: 2026-12-04. This is the current proposed POC architecture, not a deployed workflow. See [implementation plan](CLOUD_PIPELINE.md), [proof plan](PIPELINE_PROOF_PLAN.md) and [public status](../PROJECT_STATUS_PUBLIC.md). Earlier single-flow/shared-site designs are historical references.

## Two independent workflows

```mermaid
flowchart TD
    M[Existing Outlook mailbox] --> W1[Workflow 1: inspect each attachment]
    W1 --> S[Save each eligible PDF in existing work/school OneDrive input folder]
    S --> A{All relevant PDFs durably saved?}
    A -->|Yes| E[Archive email]
    A -->|No| X[Keep email and record failure]
    S --> W2[Workflow 2: one stable case per source PDF]
    W2 --> D[Readability and existing DI invoice extraction]
    D --> G[Source-only GPT refinement]
    G --> R[Persist partial values in personal Microsoft List]
    R --> V[Validate fields and check duplicates]
    V -->|Exception or uncertainty| H[Stop normal progression and request review]
    V -->|Pass agreed gates| F[File by invoice year/month and safe filename]
    F --> L[Save final link and completion status]
    H --> Q[Verified human decision and authorized continuation]
```

Mail archival belongs to Workflow 1 after successful source storage; it must not wait for, or imply success of, Workflow 2. Mixed attachments, relevance, partial storage failures and redelivery need explicit acceptance rules before activation. A separate permanent mail-status database is not required; durable attachment identity and retry evidence still need a design.

The selected prototype uses an existing owner work/school OneDrive folder and a personal Microsoft List. The reference process uses SharePoint file storage. These are different connector/trigger/permission targets: the owner selected the prototype adaptation, while team handoff/access acceptance remains pending. Do not select an unrelated site or create a site. Folder sharing does not grant List, mailbox or flow access. Cloud execution must not depend on local sync or a running PC.

## Data and acceptance boundaries

Keep raw extraction, refined candidates, canonical values and reviewed effective values distinct. Ground Truth is evaluation input only and never enters DI/GPT prompts. Identification fields and cost fields are business data groups; DI followed by GPT is a technical sequence and does not by itself prove both groups or line items were validated.

Proposed minimum document gates are supplier, invoice number, invoice date and gross total including tax. Due date is optional in the newer field contract; net/tax remain separately retained. System case ID, email receipt metadata, processing status and status-change time are required. The source receipt field is a date; retaining a full UTC timestamp for latency evidence is a proposed technical extension, with timezone/display mapping to verify. Missing source fields must remain nullable during ingestion. Final document link is conditionally required for completion and an error reason for failure.

The existing [v0.1 validator](VALIDATION_POLICY.md) is a historical seven-field experimental policy, not the implemented version of this proposed business contract. Preserve its scores and fixtures. Final state vocabulary, duplicate character normalization, currency/rounding and review continuation remain decision gates. No payment, accounting posting or inferred paid status is implemented.

Duplicate business keys use supplier plus invoice number, but their exact character-variant equivalence is unresolved. Stop normal processing on a suspected duplicate; retain evidence. Do not silently delete, merge, reject an accounting transaction or reopen a completed original merely because another delivery matches. Transport idempotency is a different concern from a repeated invoice key.

## Current evidence and limitations

Five related synthetic PDFs have separate component evidence. Isolated native storage read/write checks passed, and CLI metadata discovery works. The three existing flows are diagnostics/tests. The two invoice workflows, final register, review writeback and correlated end-to-end demonstration are not deployed/proven. The stopped generator remains a legacy single-flow draft, not a native import package. Runtime/licensing/DLP, team access and deployment rights require actual verification.

| Synthetic scenario | Planned observation |
|---|---|
| Standard invoice | Compare header fields, preserve disagreements and follow agreed gates |
| Missing invoice number | Preserve absence and partial values; stop for review, invent no number |
| Original invoice | Retain a stable case and final disposition for duplicate comparison |
| Duplicate invoice | Stop the new matching case; exact original/new-case behavior awaits approval |
| Two positions | Compare header totals; item-level validation is not yet demonstrated |

Additional independent data is needed before general accuracy claims. Detailed sources, team discussions, workbook cells, diagrams and run evidence remain private. Public documentation contains generic design deltas only.
