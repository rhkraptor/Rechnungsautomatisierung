"""Synthetic offline response contracts; no Azure calls or cloud writes."""
from copy import deepcopy
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from interpret_workflow2_response import interpret


class ResponseTests(unittest.TestCase):
    def setUp(self):
        self.case = {'RecordId': 'case-new', 'SourceFileId': 'file-new', 'SourceState': 'Stored',
                     'ProcessingStatus': 'Vorgang gestartet', 'RawJson': '{"sourceReceipt":{"version":1}}',
                     'OriginalFileName': 'synthetic.pdf', 'TransportMessageId': 'mail'}
        self.source = 'Example GmbH Rechnung EX-001 Datum 14.12.2026 Brutto 119,00 EUR'
        self.di = {'status': 'succeeded', 'analyzeResult': {'modelId': 'prebuilt-invoice',
                   'content': self.source, 'documents': [{'fields': {}}]}}
        self.fields = {
            'VendorName': {'value': 'Example GmbH', 'evidence': 'Example GmbH'},
            'InvoiceId': {'value': 'EX-001', 'evidence': 'EX-001'},
            'InvoiceDate': {'value': '2026-12-14', 'evidence': '14.12.2026'},
            'InvoiceTotal': {'value': '119.00', 'evidence': '119,00 EUR', 'currency': 'EUR'},
            'DueDate': {'value': None, 'evidence': None}}
        self.completion = {'model': 'synthetic-model', 'choices': [{'finish_reason': 'stop',
            'message': {'role': 'assistant', 'content': json.dumps(self.fields)}}],
            'usage': {'prompt_tokens': 500, 'completion_tokens': 200, 'total_tokens': 700}}

    def run_result(self, **kw):
        return interpret(self.case, self.di, self.completion, expected_model='synthetic-model', **kw)

    def reset_content(self):
        self.completion['choices'][0]['message']['content'] = json.dumps(self.fields)

    def test_valid_gross_only_optional_due_date_stops_before_filing_and_preserves_receipt(self):
        before = deepcopy((self.case, self.di, self.completion))
        result = self.run_result(candidates_complete=True)
        self.assertEqual(result['outcome'], 'checks_passed_filing_pending')
        self.assertEqual(result['patch']['ProcessingStatus'], 'Duplikat geprüft')
        self.assertEqual(result['patch']['GrossCanonical'], '119.00')
        self.assertIsNone(result['patch']['DueDate'])
        self.assertFalse(result['automatic_approval'])
        self.assertFalse(result['normal_progression_allowed'])
        self.assertFalse(result['source_verification_performed'])
        for field in ('RawJson', 'SourceFileId', 'SourceState', 'SourceSHA256', 'DocumentUrl',
                      'TransportMessageId', 'InvoiceTotal', 'SubTotal', 'TotalTax'):
            self.assertNotIn(field, result['patch'])
        self.assertEqual((self.case, self.di, self.completion), before)

    def test_incomplete_candidate_pagination_cannot_clear_duplicates(self):
        result = self.run_result()
        self.assertEqual(result['outcome'], 'duplicate_candidates_pending')
        self.assertNotIn('OriginalRecordId', result['patch'])
        with self.assertRaises(ValueError):
            self.run_result(candidates_complete=True, completed_records=[{'ProcessingStatus': 'Abgeschlossen'}])

    def test_only_completed_originals_match_unicode_normalized_duplicate_key(self):
        rows = [{'RecordId': 'case-old', 'ProcessingStatus': 'Abgeschlossen',
                 'VendorName': 'EXAMPLE G.m.b.H', 'InvoiceId': 'ex 001'}]
        result = self.run_result(candidates_complete=True, completed_records=rows)
        self.assertEqual(result['outcome'], 'duplicate_review_required')
        self.assertEqual(result['patch']['OriginalRecordId'], 'case-old')
        rows[0]['ProcessingStatus'] = 'Vorgang gestartet'
        self.assertEqual(self.run_result(candidates_complete=True, completed_records=rows)['outcome'],
                         'checks_passed_filing_pending')

    def test_missing_required_value_uses_existing_validation_status_without_overwriting_values(self):
        self.fields['InvoiceId'] = {'value': None, 'evidence': None}; self.reset_content()
        result = self.run_result(candidates_complete=True)
        self.assertEqual(result['patch']['ProcessingStatus'], 'Pflichtfelder fehlen')
        self.assertNotIn('VendorName', result['patch'])
        self.assertTrue(result['manual_review_required'])

    def test_truncation_refusal_tool_call_and_wrong_model_reject_without_retries(self):
        baseline = deepcopy(self.completion)
        changes = [('finish_reason', 'length'), ('finish_reason', 'content_filter')]
        for key, value in changes:
            self.completion = deepcopy(baseline); self.completion['choices'][0][key] = value
            self.assertEqual(self.run_result()['patch']['ProcessingStatus'], 'Datenextraktion fehlgeschlagen')
        for key, value in (('refusal', 'no'), ('tool_calls', [{}]), ('role', 'user')):
            self.completion = deepcopy(baseline); self.completion['choices'][0]['message'][key] = value
            self.assertEqual(self.run_result()['outcome'], 'extraction_rejected')
        self.completion = deepcopy(baseline); self.completion['model'] = 'other'
        self.assertEqual(self.run_result()['outcome'], 'extraction_rejected')

    def test_usage_must_be_nonnegative_integer_consistent_and_within_completion_cap(self):
        for usage in (None, {}, {'prompt_tokens': True, 'completion_tokens': 1, 'total_tokens': 2},
                      {'prompt_tokens': 1, 'completion_tokens': 1025, 'total_tokens': 1026},
                      {'prompt_tokens': 1, 'completion_tokens': 2, 'total_tokens': 99}):
            self.completion['usage'] = usage
            self.assertEqual(self.run_result()['reasons'], ['refinement_usage_unverified'])

    def test_duplicate_json_keys_extra_fields_and_non_json_responses_are_rejected(self):
        for text in ('[]', 'not json', '{"VendorName":null,"VendorName":{}}', '{"bad":NaN}',
                     '[' * 1200 + ']' * 1200):
            self.completion['choices'][0]['message']['content'] = text
            self.assertEqual(self.run_result()['outcome'], 'extraction_rejected')
        for key in ('GroundTruth', 'SubTotal', 'TotalTax'):
            fields = dict(self.fields, **{key: {'value': '100'}})
            self.completion['choices'][0]['message']['content'] = json.dumps(fields)
            self.assertEqual(self.run_result()['outcome'], 'extraction_rejected')

    def test_invented_amount_date_and_supplier_fail_grounding(self):
        baseline = deepcopy(self.fields)
        for field, value in (('InvoiceTotal', '999.00'), ('InvoiceDate', '2026-02-30'),
                             ('VendorName', 'Invented Ltd')):
            self.fields = deepcopy(baseline); self.fields[field]['value'] = value; self.reset_content()
            result = self.run_result()
            self.assertEqual(result['outcome'], 'extraction_rejected')
            self.assertNotIn('RefinedJson', result['patch'])

    def test_grounded_values_still_must_fit_register_text_columns(self):
        supplier = 'X' * 256
        self.di['analyzeResult']['content'] += ' ' + supplier
        self.fields['VendorName'] = {'value': supplier, 'evidence': supplier}; self.reset_content()
        self.assertEqual(self.run_result()['reasons'], ['refinement_value_exceeds_register_limit'])

    def test_di_must_be_completed_single_invoice_bounded_source(self):
        baseline = deepcopy(self.di)
        for state in ('running', 'failed', None):
            self.di = deepcopy(baseline); self.di['status'] = state
            self.assertEqual(self.run_result()['outcome'], 'extraction_rejected')
        for docs in ([], [{}, {}], [None]):
            self.di = deepcopy(baseline); self.di['analyzeResult']['documents'] = docs
            self.assertEqual(self.run_result()['outcome'], 'extraction_rejected')
        self.di = deepcopy(baseline); self.di['analyzeResult']['content'] = 'x' * 12001
        self.assertEqual(self.run_result()['outcome'], 'extraction_rejected')

    def test_completed_and_unstored_cases_are_not_mutated(self):
        self.case['ProcessingStatus'] = 'Abgeschlossen'
        with self.assertRaisesRegex(ValueError, 'completed_case_is_immutable'):self.run_result()
        self.case['SourceState'] = 'Pending'
        with self.assertRaisesRegex(ValueError, 'authoritative_stored_case_required'):self.run_result()


if __name__ == '__main__':
    unittest.main()
