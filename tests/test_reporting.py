"""Verify the offline reporting contract without a Power BI runtime."""
from pathlib import Path
import re
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from build_intake_flow import current_register_schema

QUERY = (ROOT / 'powerbi' / 'InvoiceRegister.pq').read_text(encoding='utf-8')
MEASURES = (ROOT / 'powerbi' / 'Measures.dax').read_text(encoding='utf-8')
GROUPS = dict(re.findall(r'#"([^"]+)" = "(\w+)"', QUERY))


class RegisterReportingTests(unittest.TestCase):
    def test_projection_and_status_groups_match_current_register(self):
        fields = {field['name']: field for field in current_register_schema()['columns']}
        self.assertEqual(set(GROUPS), set(fields['ProcessingStatus']['choice']['choices']))
        selected = re.search(r'Table.SelectColumns\(Register, \{([^}]+)\}', QUERY)
        self.assertEqual(re.findall(r'"([^"]+)"', selected[1]),
                         ['ReceivedAt', 'ProcessingStatus', 'SourceState', 'InvoiceTotal',
                          'CurrencyCode', 'OriginalRecordId', 'ErrorReason'])
        self.assertIn('TitleColumn,', selected[1])
        self.assertRegex(QUERY, r'Table.HasColumns\(Register, "Title"\) then "Title"\s+else if '
                               r'Table.HasColumns\(Register, "Titel"\) then "Titel"\s+else error')
        self.assertIn('Record.Field(_, TitleColumn) <> "POC-REGISTER-CHECK"', QUERY)
        self.assertIn('Table.RemoveColumns(Cases, {TitleColumn})', QUERY)
        removed = re.search(r'Table.RemoveColumns\(WithGrossCost, \{([^}]+)\}', QUERY)
        self.assertEqual(set(re.findall(r'"([^"]+)"', selected[1]))
                         - set(re.findall(r'"([^"]+)"', removed[1])), {'ProcessingStatus'})
        self.assertEqual(fields['ReceivedAt']['dateTime']['format'], 'dateTime')
        self.assertIn('DateTimeZone.SwitchZone([ReceivedAt], 0)', QUERY)
        self.assertIn('else Date.From([ReceivedAt]), type date', QUERY)

    def test_completion_requires_stored_source_before_status_lookup(self):
        guard = 'and ([SourceState] <> "Stored" or HasText([OriginalRecordId]) or HasText([ErrorReason]))'
        lookup = 'else Record.FieldOrDefault(StatusGroups, [ProcessingStatus], "Unknown")'
        self.assertLess(QUERY.index(guard), QUERY.index(lookup))
        self.assertEqual(GROUPS['Abgeschlossen'], 'Completed')

    def test_gross_cost_requires_completed_case_and_explicit_eur_amount(self):
        branches = [
            'if [StatusGroup] <> "Completed" then null',
            'else if not HasText([CurrencyCode]) then "Missing currency"',
            'else if Text.Upper(Text.Trim([CurrencyCode])) <> "EUR" then "Other currency"',
            'else if [InvoiceTotal] = null then "Missing EUR amount"',
            'else "Included"',
        ]
        offsets = [QUERY.index(branch) for branch in branches]
        self.assertEqual(offsets, sorted(offsets))
        self.assertIn('if [GrossCostCoverage] = "Included" then Currency.From([InvoiceTotal]) else null', QUERY)
        self.assertIn("SUM('InvoiceRegister'[GrossCostEUR])", MEASURES)
        self.assertIn('DIVIDE([Completed Cases With EUR Amount], [Completed Cases])', MEASURES)
        for label in ('Included', 'Missing currency', 'Other currency', 'Missing EUR amount'):
            self.assertIn(f'KEEPFILTERS(\'InvoiceRegister\'[GrossCostCoverage] = "{label}")', MEASURES)

    def test_synthetic_statuses_cover_all_report_groups(self):
        expected = {
            'Completed': {'Abgeschlossen'},
            'Duplicate': {'Duplikat erkannt'},
            'Error': {
                'Ungültige Datei', 'Datenextraktion fehlgeschlagen', 'Pflichtfelder fehlen',
                'Ablage fehlgeschlagen', 'Dokupfad fehlt',
            },
            'Intermediate': {
                'Vorgang gestartet', 'Datenextraktion erfolgreich', 'Pflichtfelder geprüft',
                'Duplikat geprüft', 'Ablage erfolgreich',
            },
        }
        for group, statuses in expected.items():
            with self.subTest(group=group):
                self.assertEqual({status for status in GROUPS if GROUPS[status] == group}, statuses)
        self.assertIn('if [ProcessingStatus] = null then "Unknown"', QUERY)
        self.assertIn('Record.FieldOrDefault(StatusGroups, [ProcessingStatus], "Unknown")', QUERY)

    def test_measures_count_rows_and_keep_report_filters(self):
        measures = dict(re.findall(r'^(.+) =\n([^\n]+)', MEASURES, flags=re.MULTILINE))
        self.assertEqual(measures['Register Cases'], "COALESCE(COUNTROWS('InvoiceRegister'), 0)")
        for group in ('Completed', 'Duplicate', 'Error', 'Intermediate', 'Unknown'):
            name = 'Unknown Status Cases' if group == 'Unknown' else f'{group} Cases'
            with self.subTest(measure=name):
                self.assertEqual(
                    measures[name],
                    f'CALCULATE([Register Cases], KEEPFILTERS(\'InvoiceRegister\'[StatusGroup] = "{group}"))',
                )
        for name, numerator in [('Completion', 'Completed'), ('Duplicate', 'Duplicate'), ('Error', 'Error')]:
            with self.subTest(measure=name):
                self.assertEqual(measures[f'{name} Share'], f'DIVIDE([{numerator} Cases], [Register Cases])')


if __name__ == '__main__':
    unittest.main()
