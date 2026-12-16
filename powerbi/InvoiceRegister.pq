let
    // Create these Text parameters in Power Query before importing this query.
    Site = Text.Trim(RegisterSiteUrl),
    ListId = Text.Remove(Text.Lower(Text.Trim(RegisterListGuid)), {"{", "}"}),
    Lists = SharePoint.Tables(Site, [Implementation = "2.0", ViewMode = "All"]),
    Register = Lists{[Id = ListId]}[Items],
    TitleColumn = if Table.HasColumns(Register, "Title") then "Title"
        else if Table.HasColumns(Register, "Titel") then "Titel"
        else error "The register must expose its built-in Title or Titel column.",
    Fields = Table.SelectColumns(Register, {
        TitleColumn, "ReceivedAt", "ProcessingStatus", "SourceState", "InvoiceTotal", "CurrencyCode",
        "OriginalRecordId", "ErrorReason"
    }),
    Cases = Table.SelectRows(Fields, each Record.Field(_, TitleColumn) <> "POC-REGISTER-CHECK"),
    Selected = Table.RemoveColumns(Cases, {TitleColumn}),
    StatusGroups = [
        #"Vorgang gestartet" = "Intermediate",
        #"Datenextraktion erfolgreich" = "Intermediate",
        #"Pflichtfelder geprüft" = "Intermediate",
        #"Duplikat geprüft" = "Intermediate",
        #"Ablage erfolgreich" = "Intermediate",
        #"Abgeschlossen" = "Completed",
        #"Duplikat erkannt" = "Duplicate",
        #"Ungültige Datei" = "Error",
        #"Datenextraktion fehlgeschlagen" = "Error",
        #"Pflichtfelder fehlen" = "Error",
        #"Ablage fehlgeschlagen" = "Error",
        #"Dokupfad fehlt" = "Error"
    ],
    HasText = (value as nullable text) as logical => value <> null and Text.Trim(value) <> "",
    Typed = Table.TransformColumnTypes(Selected, {{"ProcessingStatus", type text}, {"SourceState", type text}}),
    WithStatusGroup = Table.AddColumn(Typed, "StatusGroup", each
        if [ProcessingStatus] = null then "Unknown"
        else if [ProcessingStatus] = "Abgeschlossen"
            and ([SourceState] <> "Stored" or HasText([OriginalRecordId]) or HasText([ErrorReason]))
        then "Error"
        else Record.FieldOrDefault(StatusGroups, [ProcessingStatus], "Unknown"), type text),
    WithReceiptDate = Table.AddColumn(WithStatusGroup, "ReceivedDate", each
        if Value.Is([ReceivedAt], type datetimezone)
        then Date.From(DateTimeZone.RemoveZone(DateTimeZone.SwitchZone([ReceivedAt], 0)))
        else Date.From([ReceivedAt]), type date),
    WithCostCoverage = Table.AddColumn(WithReceiptDate, "GrossCostCoverage", each
        if [StatusGroup] <> "Completed" then null
        else if not HasText([CurrencyCode]) then "Missing currency"
        else if Text.Upper(Text.Trim([CurrencyCode])) <> "EUR" then "Other currency"
        else if [InvoiceTotal] = null then "Missing EUR amount"
        else "Included", type nullable text),
    WithGrossCost = Table.AddColumn(WithCostCoverage, "GrossCostEUR", each
        if [GrossCostCoverage] = "Included" then Currency.From([InvoiceTotal]) else null,
        Currency.Type),
    Report = Table.RemoveColumns(WithGrossCost, {
        "ReceivedAt", "SourceState", "InvoiceTotal", "CurrencyCode", "OriginalRecordId", "ErrorReason"
    })
in
    Report
