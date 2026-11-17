# Human input normalization v1

Reference annotation stores both the exact entered string and a separate normalized value. Raw input is never replaced. The same pure JavaScript module is used for annotation previews and comparisons, and is reusable by later evaluation adapters. Existing Python extraction behavior is unchanged; future pipeline integration must explicitly adopt/test this contract.

| Field/input | Standardized result |
|---|---|
| Amount `1.234,56`, `1,234.56`, `1234,56`, `1 234,56 EUR`, `€ 1234.56` | `1234.56` |
| Amount `119,00` or `119.00` | `119` (a decimal value, not a formatting change to the original) |
| Amount `(119,00)` | `-119` |
| Date `20.10.2026`, `20/10/2026`, `2026-10-20` | `2026-10-20` |
| Supplier whitespace/capitalization differences | Whitespace/NFC normalization; case-insensitive supplier comparison |
| Invoice identifiers | NFC/whitespace normalization; preserve punctuation, case and leading zeros |

Automatic detection accepts conventional unambiguous separators. `1,234` could mean a grouped integer or a three-decimal number; `03/04/2026` could mean March 4 or April 3. These require a German/English format choice. Dotted day-month-year dates are treated as that convention. Invalid dates, unsupported currency strings, nonnumeric or excessive-precision values remain recorded with a warning and no invented canonical value. Amounts have at most 24 digits and eight fractional places. No currency conversion occurs; EUR/€ decorations are recognized for the current POC.

Typed extraction amounts use their documented canonical numeric representation (English decimal notation), not a guess based on human locale. Comparisons distinguish `same`, `different`, `not_comparable` and `not_annotated`. Explicit human `missing` only matches a genuinely missing/null prediction; `unreadable` is unknown, never an automatic match. Empty forms cannot be saved as implicit absence.

Annotations with ambiguity/unreadable fields can be retained as needing attention, but those fields are not scored. Arithmetic checks warn about net + VAT differing from total without altering the transcribed values. Correctly recording a malformed/incomplete invoice is distinct from accepting it for processing. Comparison does not discard punctuation to force invoice-number agreement, transliterate supplier names, infer missing dates, or correct reference values to fit predictions.

JSON is authoritative because spreadsheet applications may change number/date formatting. CSV includes both raw and standardized columns and status/provenance. Formula-like text is neutralized and leading-zero numeric-looking identifiers protected for spreadsheet viewing; original strings remain available unmodified in JSON. Required-field/duplicate/approval policy is a separate layer from normalization and reference matching.
