# Power Automate integration

Workflow 1's first diagnostic slice is deployed and active: controlled Inbox trigger, shared-folder metadata read, no storage writes/archive/inference. Two co-owner grants were read back; actual tester visibility and a fresh trigger run are still pending.

`scripts/build_intake_flow.py` generates the stopped full-intake candidate and new gross-only case schema locally. `create_diagnostic_flow()` extracts a read-only first slice with no latent mutation branches. The full candidate uses a proposed SharePoint connector binding to the existing shared OneDrive site's library because cross-drive OneDrive connector use is unsupported. Target read/write and the independent document trigger need proof.

`scripts/deploy_intake_diagnostic.py` uses documented Dataverse APIs for solution-aware flows and connection references. Default preparation is offline; explicit approved stages create, share, update a stopped diagnostic or activate only the read-only slice. Private bindings and evidence must stay under the workspace's ignored private folder. No production deployment or role elevation is implied.

The old `build_cloud_flow.py`/`bind_cloud_flow.py` artifacts remain historical single-flow drafts with consumed-experiment safeguards; do not activate them as the new business contract. Read [implementation and gates](../docs/CLOUD_PIPELINE.md). No correlated invoice chain is yet proven.
