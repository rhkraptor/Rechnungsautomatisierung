# Invoice register reporting

The report counts synthetic cases in the current SharePoint register, `INV-POC-Invoice-Register`. Each included list item contributes one case. A row is attributed to its receipt date and its latest recorded processing status at refresh. Use the report to see receipt volumes and current outcomes by receipt cohort.

## Set up the report in Power BI Desktop

1. Use the existing authorized THI SharePoint site and obtain the verified GUID of the current invoice register. Keep the site URL and register GUID private. The reader needs permission on the existing list.
2. In **Transform data → Manage parameters**, create two required Text parameters. Set `RegisterSiteUrl` to the site root URL and `RegisterListGuid` to the verified list GUID.
3. Create a blank query named `InvoiceRegister`. Paste [InvoiceRegister.pq](../powerbi/InvoiceRegister.pq) into Advanced Editor. Use the authorized organizational account for the SharePoint connection.
4. Confirm the preview has five fields. These are `ReceivedDate`, `ProcessingStatus`, `StatusGroup`, `GrossCostCoverage` and `GrossCostEUR`. The query uses `Title` when available and falls back to `Titel` to exclude the exact setup-check marker `POC-REGISTER-CHECK`. Verify that a known synthetic case appears on its expected receipt date. The register defines `ReceivedAt` as DateTime. Zoned timestamps are converted to UTC before taking the date. Unzoned values retain the date provided by the connector. If navigation or field conversion fails, verify the site, GUID, connector preview and column names against the register setup.
5. Apply the query. In the model, use **New measure** to add the definitions in [Measures.dax](../powerbi/Measures.dax) individually, in file order. Use Whole number for counts, Percentage for shares and coverage, and an explicit EUR format for Completed Gross EUR. Keep the parameterized PBIX private.

## Build the page

| Visual | Fields and settings |
|---|---|
| Receipt date slicer | `ReceivedDate`, using the date column directly |
| KPI cards | Register Cases, Completed Cases, Duplicate Cases, Error Cases, Intermediate Cases, Unknown Status Cases |
| Share cards | Completion Share, Duplicate Share, Error Share |
| Stacked column chart | `ReceivedDate` by day on the axis, `StatusGroup` as legend, Register Cases as values |
| Status matrix | `StatusGroup` and `ProcessingStatus` on rows, Register Cases as values |
| Optional gross cost cards | Completed Gross EUR and Completed Gross EUR Coverage |
| Optional cost coverage matrix | `GrossCostCoverage` on rows, Register Cases as values, with a visual-level filter for Completed |

Set chart and matrix interactions with the cards to **None** so the shares use the selected receipt cohort while users explore status breakdowns. Leave the date slicer active for all visuals.

- **Completed** counts cases recorded as `Abgeschlossen` with a `Stored` source and no recorded duplicate reference or error reason. **Duplicate** counts cases recorded as `Duplikat erkannt`. This is the count of flagged register rows, separate from the number of duplicate groups or mail deliveries.
- **Error** combines invalid files, extraction failures, missing required fields, storage failures, missing document paths and cases whose stored source or flags conflict with `Abgeschlossen`. The matrix shows the individual recorded statuses.
- **Intermediate** includes the start and successful intermediate checkpoints. **Unknown** includes blank or unrecognized statuses so the group counts still reconcile to total cases. Cases with blank receipt dates remain visible when no date filter excludes them.
- Shares divide by all included rows in the selected receipt cohort and are blank for an empty cohort. The report describes processing only. Payment status requires an agreed authoritative source. Duration and stage transition history require separately verified timestamps and events.
- **Completed Gross EUR** sums gross invoice totals for completed cases with a numeric amount and explicit EUR currency. Recorded amounts can be zero or negative. Coverage divides the included count by all completed cases in the receipt cohort. Missing currency, missing amount on a EUR case, and other currencies appear as separate coverage categories. A case missing both fields appears under Missing currency. The gross sum is blank when no case contributes. Amounts represent recorded gross invoice values. They provide no information about payments, automation expenditure, or exchange rates.

## Verify against the tenant

The local tests check the query's status mapping against the register schema and verify the DAX definitions. Executing Power Query, evaluating the measures against the register and refreshing from SharePoint require the Desktop check below.

During an authorized Desktop check, refresh the model and compare the unfiltered case total and each group count with the current synthetic register after excluding the setup-check row. Verify one known receipt date, a date-filtered cohort, and a cohort with no cases. Reconcile the gross sum and the four coverage categories for a cohort containing completed cases. Check that duplicate, flagged and pending cases contribute no gross amount. Record the date, configuration, expected and actual values, deviations, and the private evidence location. Keep tenant identifiers and invoice-level data out of shared evidence.
