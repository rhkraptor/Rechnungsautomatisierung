# Power Automate integration

The selected POC architecture is existing Outlook ? owner university OneDrive ? existing DI ? existing GPT-5 mini ? validation/review ? personal Microsoft List. The previous exploratory HTTP-trigger/email-send flow is preserved.

`scripts/build_cloud_flow.py` generates a stopped WDL draft with explicit connection references, source-only refinement, a five-reservation lifetime test guard, no automatic inference retries and private evidence storage. `scripts/bind_cloud_flow.py` validates private existing targets without reading service keys. Neither tool deploys or activates the flow, and the definition is not an import ZIP.

Read [implementation and remaining gates](../docs/CLOUD_PIPELINE.md). Tenant import/action validation, connector authentication, DLP/licensing, exact native validation parity and verified review writeback remain pending. No connected live run is claimed. Never commit bound definitions, native exports, run history or connection metadata.
