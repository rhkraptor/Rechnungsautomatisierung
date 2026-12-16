"""Offline inspection of Workflow 2 writeback fragments."""
from pathlib import Path
import re
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from build_register_writeback import ETAG, ORIGINAL_FIELDS, writeback_actions


def flatten(actions):
    for name, step in actions.items():
        yield name, step
        yield from flatten(step.get('actions', {}))
        yield from flatten(step.get('else', {}).get('actions', {}))


class RegisterWritebackTests(unittest.TestCase):
    def test_connections_require_specific_original_version_and_secure_data(self):
        names = []
        for outcome in ('di_failed', 'gpt_failed', 'validated'):
            branch = writeback_actions(outcome)
            root = next(iter(branch.values()))
            self.assertEqual(root['runAfter'], {})
            self.assertIn("body('Read_case')?['Id'],triggerBody()?['number']", root['expression'])
            for name, step in flatten(branch):
                names.append(name)
                if step['type'] != 'OpenApiConnection':
                    self.assertNotIn('runtimeConfiguration', step)
                    continue
                self.assertEqual(step['inputs']['retryPolicy'], {'type': 'none'})
                self.assertEqual(step['runtimeConfiguration']['secureData']['properties'], ['inputs', 'outputs'])
                params = step['inputs']['parameters']
                if name.startswith('Merge_'):
                    self.assertEqual(params['parameters/headers']['IF-MATCH'], '@' + ETAG)
                    self.assertEqual(params['parameters/headers']['X-HTTP-Method'], 'MERGE')
                    self.assertIn("items(@{body('Read_case')?['Id']})", params['parameters/uri'])
        self.assertEqual(len(names), len(set(names)))

    def test_failure_writes_are_fixed_and_preserve_invoice_source_and_history(self):
        for outcome, reason in [('di_failed', 'di_result_missing_incomplete_or_unbounded'),
                                ('gpt_failed', 'refinement_result_missing_incomplete_or_unverified')]:
            steps = dict(flatten(writeback_actions(outcome)))
            patch = steps['Merge_' + outcome]['inputs']['parameters']['parameters/body']
            self.assertEqual(set(re.findall(r"\),'([A-Za-z]+)',", patch)),
                             {'ProcessingStatus', 'StatusChangedAt', 'StatusHistory', 'ErrorReason'})
            self.assertIn("body('Read_case')?['StatusHistory']", patch)
            self.assertIn('Datenextraktion fehlgeschlagen', patch)
            self.assertIn(reason, patch)
            self.assertNotIn('GPT_refine', patch)
            self.assertNotIn('DI_analyze', patch)

    def test_validated_writes_prove_identity_and_project_only_safe_columns(self):
        steps = dict(flatten(writeback_actions('validated')))
        gate = steps['Check_validated_writeback_payload']['expression']
        for token in ('gpt-5-mini-2025-08-07', '1024', 'source_grounding_validated',
                      'manual_review_required', 'automatic_approval', 'semantic_assignment_verified',
                      'filing_completed', 'Pflichtfelder geprüft', 'Pflichtfelder fehlen'):
            self.assertIn(token, gate)
        for tag in ('validated', 'missing_required'):
            patch = steps['Merge_' + tag]['inputs']['parameters']['parameters/body']
            proof = steps['Confirm_readback_' + tag]['expression']
            fields = ('StatusHistory', 'StatusChangedAt', 'ProcessingStatus', 'ErrorReason', 'RefinedJson')
            for field in ORIGINAL_FIELDS:
                self.assertIn(f"equals(body('Readback_{tag}')?['{field}'],body('Read_case')?['{field}'])", proof)
            for field in fields:
                self.assertIn(f"['{field}']", proof)
                self.assertIn(f"'{field}'", patch)
            for field in ('OriginalRecordId', 'DocumentUrl', 'RawJson', 'SourceSHA256'):
                self.assertNotIn(f"'{field}'", patch)
            self.assertEqual("'InvoiceTotal',float(" in patch, tag == 'validated')
        self.assertIn("decimal(string(float(", steps['Check_number_projection']['expression'])

    def test_generated_conditions_have_balanced_parentheses(self):
        for outcome in ('di_failed', 'gpt_failed', 'validated'):
            for name, step in flatten(writeback_actions(outcome)):
                if step['type'] != 'If':
                    continue
                self.assertLessEqual(len(step['expression']), 8192, name)
                depth = 0
                for token in re.sub(r"'[^']*'", '', step['expression']):
                    depth += (token == '(') - (token == ')')
                    self.assertGreaterEqual(depth, 0, name)
                self.assertEqual(depth, 0, name)


if __name__ == '__main__':
    unittest.main()
