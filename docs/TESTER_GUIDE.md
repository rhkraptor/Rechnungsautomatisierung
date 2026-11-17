# Invoice Tester: quick guide

The app works offline. It sends no documents to a server. Use a full desktop browser with a PDF viewer. Extract the ZIP before opening the HTML; messaging-app previews may not run it. Phone and tablet compatibility is not yet verified.

## Review the existing examples now

1. Open **Invoice Tester.html**.
2. Click **Open saved work** and select **READY-TO-REVIEW.private.json** from the same folder.
3. The original PDFs, existing workbook reference values and extraction results are already loaded. **Compare Results** opens automatically. Choose an invoice with the selector or Next/Previous.
4. Read the PDF on the left. On the right, compare the reference and extracted values. **Same** means the standardized values agree; **Different** means they do not. Use the result selector to switch between raw DI and refined results.
5. Enter a tester alias, confirm that you checked the comparison against the PDF, and save the review. Explain differences, missing fields or duplicate warnings in the note. Matching values do not authorize payment or resolve duplicate warnings.
6. Use **Save work** before closing. Check that the JSON download exists, then return it privately to the developer. Reopen that downloaded file to continue later.

These references were imported from an existing workbook, not newly annotated by you. The import timestamp is not the original annotation date. No tester review is pre-filled. If a reference itself is wrong, use **Edit reference**, check the PDF and save a correction under your own alias; the imported version stays in history. Such edits are marked as occurring after exposure to extraction results.

If the PDF does not appear, use **Open PDF** to view it in a separate tab. A browser/PDF check on the tester's actual device is still required before relying on the package for a larger exercise.

## Next time: create references first

1. Start with the app-only HTML and synthetic PDFs. Do not open extraction results yet.
2. Choose **Add PDFs**. In **Create Ground Truth**, read each original and type its seven values. Choose **Not on invoice** or **Cannot read** rather than guessing.
3. Common formats such as `119,00 EUR`, `119.00`, and `20.10.2026` are accepted. Your original input is preserved. Check the standardized preview; choose German or English format when a date or number is ambiguous. Invoice-number punctuation and leading zeros matter.
4. Enter your alias, confirm that you read the PDF, then **Save annotation & next**. Use **Save work** regularly.
5. Export **annotations (JSON)** and the **truth table (CSV)**. Return the JSON and matching original PDFs privately to the developer. Keep your saved work. JSON is authoritative; avoid editing its contents by hand.
6. The developer checks filenames, PDF hashes and normalization, then runs extraction using only the original invoice content. **Ground Truth must never enter the extraction/refinement prompts.** The developer returns a matching extraction-results JSON.
7. Reopen your saved work, select **Compare Results**, and import the returned results. Review Same/Different against the PDF, save reviews and return the new saved-work JSON privately.

Work sequentially when passing files between testers. There is no live synchronization or automatic merge of simultaneous edits. For hundreds of invoices, use manageable batches and save checkpoints; the app has no shared database or cloud approval queue.

## Developer handoff

Validate returned annotation/work files locally with:

```powershell
node scripts/check_annotation_work.cjs --input <returned-private-json> --manifest <private-source-manifest>
```

This checks format, normalization, PDF identities and review snapshot comparisons. It does not authenticate an alias or prove that a human reference is correct. Keep the original exports and validation reports as private evidence. The offline review file is not automatically written back to Power Automate or SharePoint.

To reproduce the existing-reference kit, use an installed Python and Node.js:

```powershell
python -B scripts/build_existing_review.py --manifest <private-source-manifest> --workbook <existing-ground-truth-workbook>
```

The builder makes no cloud calls and does not modify the workbook or PDFs.

## Sharing

- **Private reviewer ZIP:** contains PDFs, references and outputs. Share only with the intended tester through an authorized private channel. Returned work stays private too. This package is not approved for the public Git repository.
- **Public app-only ZIP:** contains only the HTML and this generic guide. It can be shared through GitHub after the normal source/security review. The recipient supplies their own private input files.

No installation, account, API key or Azure access is required by the tester. The app does not save automatically; losing an unsaved browser session loses its work.
