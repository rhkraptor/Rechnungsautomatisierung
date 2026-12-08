# Invoice automation

A university Digital Factory project exploring AI-assisted invoice processing with Power Automate. The goal is to extract structured invoice data, validate it, handle exceptions, and measure processing quality and effort using synthetic data only.

## Proposed architecture

```text
Workflow 1: Existing Outlook -> inspect each attachment -> OneDrive PDF input
            -> archive email only after all relevant PDFs are saved
Workflow 2: New PDF -> stable case -> DI -> source-only GPT refinement
            -> personal Microsoft List -> validation/duplicate checks
            -> review or year/month final filing -> verified link and closure
```

Power Automate is the primary workflow environment. Python will support automated validation and tests; PowerShell and Azure CLI will support reproducible configuration and diagnostics where practical. Existing DI/LLM component experiments have evidence; the connected cloud pipeline is not deployed or demonstrated. See the [cloud implementation guide](docs/CLOUD_PIPELINE.md).

## Status

Repository preparation and public documentation are available. DI extraction and hosted refinement have saved component evidence. Isolated native OneDrive/List reads and writes passed; CLI discovery works. Workflow 1 now has an active read-only diagnostic slice with two co-owner grants verified. Actual tester visibility and an email-trigger run remain pending; full invoice processing is not deployed/proven. See [PROJECT_STATUS_PUBLIC.md](PROJECT_STATUS_PUBLIC.md) for the versioned public milestone report and [architecture](docs/ARCHITECTURE.md) for scope and test descriptions.


Current implementation (2026-12-08): `src/mail_intake.py` and `src/poc_contract.py` implement the tested intake/business contracts; `scripts/build_intake_flow.py` generates the stopped full-intake candidate and gross-only schema. `scripts/deploy_intake_diagnostic.py` prepares locally by default and manages only explicitly approved diagnostic changes through documented Dataverse APIs. See the [implementation guide](docs/CLOUD_PIPELINE.md). The deployed diagnostic cannot store invoices, archive messages or call DI/GPT. Gross-only final targets and completed-original DUP-01 supersede the historical experimental policy for new acceptance work.
## Development setup

1. Use an existing Git installation and an editor such as VS Code. PowerShell and Python 3 are the intended local tools; Azure CLI is needed only for later authorized cloud work. No runtime dependencies are defined yet.
2. Read [publication rules](docs/PUBLICATION.md). All new paths are ignored until individually reviewed and explicitly allowlisted.
3. For future local configuration, copy `config/.env.example` to a private `.env` file. Supply settings locally through environment variables or an approved secret store. The template is documentation only; no dotenv loader is included.
4. Use synthetic inputs only. Keep raw responses, authentication data, resource identifiers, and detailed evidence outside public tracking.
5. Verify permissions and licensing before testing services. Use the existing authorized university mailbox and owner storage; do not create a new site. Explain intended cloud changes before executing them.

EXP-01 now provides a standard-library Python extraction runner and offline tests. See [the experiment guide](docs/EXP-01.md). Run `python -B -m unittest discover -s tests -v` for offline tests; these do not call Azure. No packages need to be installed. Cloud extraction has not yet succeeded in the agent environment.

[EXP-02](docs/EXP-02.md) adds a single-attempt hosted refinement runner using saved DI text, strict structured output, source grounding checks, and separate Ground Truth evaluation. On the initial exploratory invoice, the DI baseline matched 6/7 fields and refinement matched 7/7. This does not establish general accuracy. Original extraction evidence remains unchanged, and refinement requires no additional DI call.

[EXP-03](docs/EXP-03.md) completed a bounded four-file evaluation: DI baseline 23/28 observation matches, source-grounded refinement 28/28 (27 populated values plus one correct absence). Reports keep observation scores separate from provisional review dispositions. The fixtures include a duplicate pair and share layout characteristics; these results do not establish general accuracy or production readiness.

The historical experimental [validation policy v0.1](docs/VALIDATION_POLICY.md) requires all seven fields, tester review of DI/LLM disagreements, and suspected-duplicate flags for matching supplier/invoice number. The local replay placed all five saved fixtures in a private review queue without new cloud calls or automatic approvals. Correct extraction and workflow acceptance remain separate outcomes. Current POC policy 1.0 implements the newer minimum fields and duplicate semantics locally; native integration remains pending.

## Portable tester review

The [offline browser app](review-tool/README.md) now uses a simple two-step workflow: **Create Ground Truth**, then **Compare Results**. The original PDF stays beside a blank seven-field annotation form. Testers can load PDFs directly, record present/missing/unreadable values, and export a truth table as CSV/JSON. After annotation, separately imported raw/refined extraction results show **Same**, **Different** or **Needs attention** per field.

The app is a single self-contained HTML file with embedded CSS/JavaScript, addressing the observed missing-assets failure in the first version. It needs no account, server, installation or network. Original entries and standardized values are preserved separately; common European/English number/date formats are accepted and ambiguities require confirmation. Read [normalization rules](docs/DATA_NORMALIZATION.md) and the [review handoff guide](docs/REVIEW_TOOL.md). The annotation ZIP excludes model results and existing workbook answers; all private work/annotation/results files must remain outside public Git.

Developer verification includes 1,000-document import and simulated-DOM tests executing the actual standalone scripts with CSP hash checks. Native browser/PDF and physical mobile behavior remain unverified in the restricted agent environment; complete a tester-device smoke test. Version-2 work files support sequential handoff, not automatic simultaneous multiuser merging or authenticated signatures. No new human references or project review decisions have been generated automatically.

## Connected pipeline proof

For immediate review using existing references and extractions, see the [tester quick guide](docs/TESTER_GUIDE.md). The private ready-review package includes embedded PDFs and opens directly in comparison mode; workbook imports are labelled separately from new human annotations. A separate app-only ZIP contains no invoice data. For a new chat, start with the [session handoff](docs/SESSION_HANDOFF.md).

The [pipeline evidence plan](docs/PIPELINE_PROOF_PLAN.md) maps the two workflows to FR-01 through FR-10 and actual proof receipts. The owner selected an existing shared work/school OneDrive operational folder plus a personal Microsoft List; team access/handoff and the storage deviation from the reference shared-site design still need acceptance. Existing component runs are verified; the connected chain is not. The old stopped-flow generator/schema remain historical drafts, not a validated deployment. Source reconciliation is documented in the [cloud plan](docs/CLOUD_PIPELINE.md); schema/status, duplicate normalization, archive behavior, runtime parity, licensing/DLP, deployment rights and actual review/writeback remain gates. Respect the existing unconsumed bounded connected-test budget; no additional calls are authorized by this documentation.

## Layout

| Path | Responsibility |
|---|---|
| `src/` | Pure local invoice-validation and review rules |
| `tests/` | Offline extraction/comparison tests using invented fixtures |
| `scripts/` | Experiment, validation, stopped-draft and guarded storage utilities |
| `powerautomate/` | Sanitized workflow documentation and future reviewed definitions |
| `config/` | Placeholder configuration template |
| `docs/` | Public architecture and publication policy |

Private context, course documents, original test artifacts, and detailed evidence are excluded. Public content must contain no credentials, personal information, private links, local absolute paths, or environment identifiers. Review each file and its staged diff before any separately approved commit; never stage the whole workspace.
