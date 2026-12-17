# Power Automate integration

## Integration checkpoint, 17 December 2026

The active intake flow stores synthetic PDFs and writes a versioned source receipt to the invoice register. The stopped extraction flow completed one manual IT-01 run against a retained case. All six checked register values matched the reference. The run consumed one Document Intelligence attempt and one GPT attempt. The updated intake and automatic extraction still need a connected test on a fresh email.

### Automatic handoff candidate

`scripts/build_automatic_extraction.py` builds a disabled Workflow 2 definition from the clean extraction template. Call `automatic_candidate(template, baseline_record_id)` with the result of `prepare_stopped_binding` and the private IT-01 record identifier. Do not pass an enabled pilot or commit the bound definition. The baseline pins the existing budget history. The new invoice ID comes from the SharePoint event.

The [SharePoint item-created-or-modified trigger](https://learn.microsoft.com/en-us/connectors/sharepointonline/#when-an-item-is-created-or-modified) observes both the initial reservation and the subsequent storage update. Only a fresh stored T05 with a receipt and the initial processing status can proceed. The worker checks the authoritative row, path, source version and byte count before reserving inference. File name and byte count alone cannot authenticate a PDF. Use only the original synthetic fixture from the designated sender. The offline fixture hash check is separate from the live version checks.

After deployment approval, verify the live definitions, grants, connector identities and baseline history again. Back up the stopped worker. Stage the disabled candidate and check the server readback before setting a fresh UTC start, enabling preflight and inference, and activating the worker. Confirm trigger registration before sending a single test email. The 24-hour limit blocks new spending after expiry. Stop the worker after the trial. A partial reservation also closes eligibility. Inspect any failure without resetting the ledger or resubmitting.

Check the source receipt, both reservations and service outcomes, the independent register readback and the reference values. Confirm the email stayed in place. Record the results privately. The automated test excludes duplicate classification, final filing, email archival and reporting.

Run `python -B -m unittest discover -s tests -p "test_automatic_extraction.py"` for offline regression checks.

## Historical storage proof

Current state: the user-approved one-file storage-proof slice replaced the earlier read-only diagnostic in the same flow. It is active; exact definition/state and both existing co-owner grants were read back. The previous definition is backed up privately. It accepts one controlled synthetic standard PDF, probes/creates a fixed proof filename and compares readback bytes, with no archive/register/delete/inference actions. Tenant validation passed; actual storage proof awaits its new email. All 100 local Python tests pass. Earlier read-only-only descriptions below are historical.

Workflow 1's first diagnostic slice is deployed and active: controlled Inbox trigger, shared-folder metadata read, no storage writes/archive/inference. Two co-owner grants were read back; actual tester visibility and a fresh trigger run are still pending.

`scripts/build_intake_flow.py` generates the stopped full-intake candidate and new gross-only case schema locally. `create_diagnostic_flow()` extracts a read-only first slice with no latent mutation branches. The full candidate uses a proposed SharePoint connector binding to the existing shared OneDrive site's library because cross-drive OneDrive connector use is unsupported. Target read/write and the independent document trigger need proof.

`scripts/deploy_intake_diagnostic.py` uses documented Dataverse APIs for solution-aware flows and connection references. Default preparation is offline; explicit approved stages create, share, update a stopped diagnostic or activate only the read-only slice. Private bindings and evidence must stay under the workspace's ignored private folder. No production deployment or role elevation is implied.

The old `build_cloud_flow.py`/`bind_cloud_flow.py` artifacts remain historical single-flow drafts with consumed-experiment safeguards; do not activate them as the new business contract. Read [implementation and gates](../docs/CLOUD_PIPELINE.md). No correlated invoice chain is yet proven.
