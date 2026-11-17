# Invoice Tester - annotation first, comparison second

Open **index.html** in a full desktop browser. It is one self-contained file: CSS and JavaScript are embedded and authorized with CSP hashes, so copying it alone cannot lose companion styles/scripts. No account, server, installation, internet access or API keys are required. Source files remain separate for maintenance; run `python -B scripts/build_review_html.py` after editing them to regenerate the standalone file.

## 1. Create Ground Truth

Choose **Add PDFs**, select one or many synthetic invoices, and read the original PDF in the left viewer. Enter the seven values on the right. Use **Not on invoice** or **Cannot read** instead of inventing a value. Enter a tester alias, confirm the source check and select **Save annotation & next**. Model answers are not prefilled or displayed during annotation.

Use **Save work** before closing. It downloads a private file with PDFs, entries and history that can be reopened on another device. **Download truth table (CSV)** is convenient for spreadsheets; **Export annotations (JSON)** is the authoritative structured reference. Both exports preserve entered values, standardized values and explicit missing/unreadable states. No original workbook is modified.

Common number/date styles are accepted. For example, `1.234,56` and `1,234.56` normalize to `1234.56`, and `20.10.2026` normalizes to `2026-10-20`. Ambiguous entries such as `1,234` or `03/04/2026` need a German/English format choice; they are never silently guessed. See [normalization rules](../docs/DATA_NORMALIZATION.md).

## 2. Compare Results

After saving annotations for all loaded PDFs, choose **Compare Results** and import the extraction-results file supplied separately by the owner. Documents are matched by original PDF SHA-256 and filename, not guessed from extracted invoice numbers. View **AI-refined result** or **Original DI result** with clear **Same**, **Different** and **Needs attention** indicators alongside your human references and the PDF.

Enter a reviewer alias, check the PDF, add a note for discrepancies, and save the review. This does not overwrite annotations or model values and does not approve payment. Editing a reference after results are available retains earlier versions and marks the new annotation as post-exposure. Missing values can agree with extraction while still violating the all-seven-required business rule. Duplicate flags remain visible as follow-up notes, never automatic deletion/rejection.

## Sharing and limits

The private annotation ZIP contains this standalone HTML, original synthetic PDFs and simple instructions—no model results and no existing Ground Truth answers. Share extraction results only after reference annotation. Keep work files, PDFs, CSV/JSON exports, aliases and notes off public GitHub. Nothing is automatically stored in the browser. Download and verify your work file before closing; losing unexported work cannot be recovered.

The UI is tested with 1,000 invented documents in a simulated DOM, rendering one invoice form at a time. Limits are 5,000 PDFs, 20 MB per PDF and about 100 MB of PDF encoding per batch; work files may be up to 150 MB. Use smaller batches on constrained devices. Physical mobile behavior and native PDF rendering remain unverified; use **Open PDF** if the embedded viewer fails, and use a full browser rather than an operating-system file preview.

Version 2 uses whole-work-file handoff, not live multiuser synchronization or automatic concurrent merges. Do not overwrite another tester's work; retain separate exports for owner reconciliation. Reviewer aliases, clocks and attestations are self-reported, not authenticated signatures or tamper-proof proof. Legacy version-1 checkpoint validation remains available through its existing owner tool, but those checkpoints are not version-2 work files.

Developer tests: `node --test tests/test_review_core.cjs tests/test_annotation_core.cjs tests/test_review_app.cjs`. The UI smoke tests execute the actual inline scripts from the standalone HTML and verify CSP hashes; they do not establish successful real-browser/device/PDF testing.
