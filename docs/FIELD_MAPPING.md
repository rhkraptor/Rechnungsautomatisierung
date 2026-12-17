# POC field mapping

Technical column names follow the current register generator in `scripts/build_intake_flow.py`. German labels below are documentation labels; only Dienstleister and Betrag have been explicitly supplied from the team's field list in the latest tester feedback. Reconcile the remaining proposed wording with the final field list before treating it as its exact terminology. This document does not rename any cloud column.

## Invoice fields

| Technical column | German label | Meaning and current business requirement |
| --- | --- | --- |
| VendorName | Dienstleister | Actual supplier; required. |
| InvoiceId | Rechnungsnummer | Supplier's invoice number; required. Preserve the original value. |
| InvoiceDate | Rechnungsdatum | Invoice issue date; required. Canonical date is YYYY-MM-DD. |
| InvoiceTotal | Betrag (brutto) | Gross invoice total including VAT; required. Not a net amount or paid amount. |
| DueDate | Fälligkeitsdatum | Optional; absent values remain empty, not invented. |
| CurrencyCode | Währung | Currency when supported by the source. It is not inferred solely from formatting. |
| GrossCanonical | Bruttobetrag, normalisiert | Decimal-string representation with dot separator, alongside the numeric InvoiceTotal. |

Net amount and tax are not separate target fields in current POC policy 1.0. Historical seven-field experiments and their original Ground Truth remain unchanged. No paid/open payment status can be derived solely from an invoice.

## Case, source and traceability fields

| Technical column | Proposed German label | Meaning |
| --- | --- | --- |
| ID | Listeneintrags-ID | Built-in numeric row identifier used by the automatic handoff and manual helpers. |
| Title | Titel | Existing case display title; not the supplier name. |
| RecordId | Vorgangs-ID | Stable case identifier; distinct from numeric ID and invoice number. |
| OriginalRecordId | Originalvorgangs-ID | Link to an original completed case under DUP-01, when a duplicate is identified. |
| OriginalFileName | Ursprünglicher Dateiname | Original attachment filename, preserved separately from storage naming. |
| TransportMessageId | E-Mail-Referenz | Message identity used for transport correlation. |
| TransportAttachmentId | Anhangsreferenz | Attachment identity used for transport correlation. |
| ReceivedAt | Eingangszeitpunkt | Timestamp received from the email metadata. |
| StatusChangedAt | Zeitpunkt der Statusänderung | Timestamp associated with the case status. |
| ProcessingStatus | Verarbeitungsstatus | Existing stage status; it is not a payment approval. |
| SourceState | Zustand der Quelldatei | Pending or Stored transport receipt; does not mean extracted, validated or completed. |
| SourceFileId | Quelldatei-ID | Connector file identifier, independent of the displayed filename. |
| SourcePath | Ablagepfad der Quelldatei | Source location used at intake; separate from final document filing/link. |
| SourceSHA256 | SHA-256-Prüfwert der Quelldatei | Optional technical digest field; do not populate it with an ETag, placeholder or unverified value. |
| DocumentUrl | Dokumentlink | Final document reference; intake SourcePath alone does not establish final filing. |
| ErrorReason | Fehlergrund | Detail associated with an existing stage error; no new general technical-error business status. |
| StatusHistory | Statusverlauf | Traceability of status changes. |
| RawJson | Rohdaten und Quellenbeleg | The sourceReceipt object records the verified byte comparison, file identity, size and version. The extraction worker preserves this receipt. |
| RefinedJson | Nachbearbeitete Extraktionsdaten | Structured refinement output; model output still needs source grounding and validation. |

## Byte comparison, digest and version receipt

The successful historical intake test compared original attachment bytes with stored PDF bytes. Verify_bytes did not calculate SHA-256, so an empty SourceSHA256 is expected for that test and does not invalidate its measured byte equality. Do not describe the test as a cryptographic-hash check.

The native source check requires matching file identities, versions and sizes before and after the read. The IT-01 backfill saved and verified the version receipt on 17 December 2026. The manual extraction pilot passed preflight and wrote the checked values to the register. A fresh automatic T05 handoff still needs separate evidence. SourceSHA256 remains optional. The digest-based offline path remains available separately.

## Storage terminology and acceptance

Microsoft distinguishes lists saved in personal storage from lists saved on a selected SharePoint site. See [Microsoft's list creation guidance](https://support.microsoft.com/en-us/sharepoint/lists/data-and-lists/create-a-list-from-a-template) and its [sharing-permissions explanation](https://support.microsoft.com/en-us/sharepoint/lists/sharepoint-sharing-and-permissions/share-a-list-or-list-item). Microsoft's product-team explanation identifies SharePoint as the storage container for both personal and team lists, with personal work lists on the user's My Site: [Microsoft Lists storage explanation](https://techcommunity.microsoft.com/blog/microsoft_365blog/announcing-microsoft-lists---your-smart-information-tracking-app-in-microsoft-36/1372233/replies/1404179).

The current implementation uses an existing work-account personal SharePoint site and verified SharePoint connector/REST operations. That technical fact does not establish whether an academic requirement additionally demands a team-site list. Obtain the supervisor's confirmation and record the answer; do not claim course acceptance or create a new site on that assumption.

## Formal-test baseline

Keep the historical PDF pretest labelled IT-01, separate from the tester's formal TC-11 DOCX negative scenario. Preserve its original technical subject/run identifiers. Formal TC-12 is reported as duplicate-sensitive; verify the final test-plan definition rather than inventing its exact expected outcome.

DUP-01 considers completed original cases with matching normalized supplier/invoice number. Native duplicate processing remains unimplemented; this is the agreed contract, not live proof. Preserve pretest evidence while source verification uses it. Before formal testing, agree a documented baseline or scoped cleanup, back up affected entries/files, and obtain approval before deletion. Never delete or reset canonical budget/control records as invoice-test cleanup.
