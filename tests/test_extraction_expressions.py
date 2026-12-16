"""Exercise the two native extraction guard expressions with fixture bodies."""
import ast
from copy import deepcopy
import json
from pathlib import Path
import re
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from build_extraction_flow import _di_valid
from build_register_writeback import validated_response_expression


def execute_guard(expression, operation, response, **fixtures):
    # Adapt these generated expressions to Python syntax so the standard AST
    # parser can tokenize them. Visit only the operations used by these gates.
    source = expression.removeprefix('@').replace('?[', '[')
    source = re.sub(r"\b(and|or|not|if)\(", r"wdl_\1(", source)
    def first(item):
        if not isinstance(item, (str, list)):
            raise TypeError('first requires a string or array')
        return item[0]

    operations = {
        'body': {operation: response}.__getitem__,
        'equals': lambda left, right: type(left) is type(right) and left == right,
        'wdl_and': lambda *items: all(items),
        'wdl_or': lambda *items: any(items),
        'wdl_not': lambda item: not item,
        'string': lambda item: item if isinstance(item, str) else (
            '' if item is None else json.dumps(item, ensure_ascii=False, separators=(',', ':'))),
        'length': len,
        'first': first,
        'trim': str.strip,
        'startsWith': str.startswith,
        'createArray': lambda *items: list(items),
        'array': lambda item: [item],
        'empty': lambda item: item is None or item in ('', [], {}),
        'lessOrEquals': lambda left, right: left <= right,
        'greaterOrEquals': lambda left, right: left >= right,
        'add': lambda left, right: left + right,
        'coalesce': lambda *items: next((item for item in items if item is not None), None),
        'contains': lambda item, key: key in item,
        'json': json.loads,
    }
    operations.update(fixtures)

    def visit(node):
        if isinstance(node, ast.Constant):
            return node.value
        if isinstance(node, ast.Name):
            return {'true': True, 'false': False, 'null': None}[node.id]
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
            return -visit(node.operand)
        if isinstance(node, ast.Subscript):
            parent = visit(node.value)
            return parent.get(visit(node.slice)) if isinstance(parent, dict) else None
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and not node.keywords:
            return operations[node.func.id](*(visit(argument) for argument in node.args))
        raise AssertionError(f'Unsupported extraction guard expression node {ast.dump(node)}')

    return visit(ast.parse(source, mode='eval').body)


def checked_response():
    values = {'VendorName': 'Synthetic supplier', 'InvoiceId': 'SYN-42',
              'InvoiceDate': '2026-12-01', 'DueDate': None, 'InvoiceTotal': '119.00'}
    fields = {name: {'value': value, 'evidence': value} for name, value in values.items()}
    fields['InvoiceTotal']['currency'] = 'EUR'
    return {
        'model': 'gpt-5-mini-2025-08-07',
        'usage': {'prompt_tokens': 100, 'completion_tokens': 50, 'total_tokens': 150},
        'validatedFields': fields,
        'values': {**values, 'GrossCanonical': '119.00', 'CurrencyCode': 'EUR'},
        'source_grounding_validated': True,
        'ProcessingStatus': 'Pflichtfelder geprüft',
        'automatic_approval': False,
        'manual_review_required': True,
        'semantic_assignment_verified': False,
        'filing_completed': False,
    }


class ExtractionExpressionTests(unittest.TestCase):
    def test_connector_contract_matches_generated_guard(self):
        from check_connector_runtime import fixtures
        for fixture in fixtures():
            with self.subTest(case=fixture['name']):
                self.assertIs(execute_guard(validated_response_expression(), 'GPT_refine',
                                            fixture['expected_body']), fixture['expected_http'] == 200)

    def assert_rejected(self, expression, operation, body):
        # A malformed response can make the native expression action fail;
        # that also prevents the success branch from using the output.
        try:
            self.assertIs(execute_guard(expression, operation, body), False)
        except (IndexError, TypeError, AttributeError):
            pass

    def test_di_requires_successful_invoice_result_with_one_object_and_bounded_text(self):
        expression = _di_valid()
        valid = {'status': 'succeeded', 'analyzeResult': {
            'modelId': 'prebuilt-invoice', 'documents': [{}], 'content': 'X' * 12000}}
        self.assertIs(execute_guard(expression, 'DI_analyze', valid), True)
        malformed = (
            {'status': 'failed'},
            {'analyzeResult': None},
            *({'analyzeResult': {**valid['analyzeResult'], **change}} for change in (
                {'modelId': 'prebuilt-layout'}, {'documents': []}, {'documents': [{}, {}]},
                {'documents': ['{}']}, {'documents': [None]}, {'documents': {}},
                {'content': '  '}, {'content': {}}, {'content': 'X' * 12001},
            )),
        )
        for index, change in enumerate(malformed):
            with self.subTest(case=index):
                self.assert_rejected(expression, 'DI_analyze', {**valid, **change})

    def test_checked_connector_success_and_missing_required_envelopes(self):
        expression = validated_response_expression()
        valid = checked_response()
        self.assertIs(execute_guard(expression, 'GPT_refine', valid), True)
        for missing in ('VendorName', 'InvoiceId', 'InvoiceDate', 'InvoiceTotal'):
            with self.subTest(missing=missing):
                candidate = deepcopy(valid)
                candidate['ProcessingStatus'] = 'Pflichtfelder fehlen'
                candidate['values'][missing] = None
                candidate['validatedFields'][missing] = {'value': None, 'evidence': None}
                if missing == 'InvoiceTotal':
                    candidate['validatedFields'][missing]['currency'] = None
                    del candidate['values']['GrossCanonical'], candidate['values']['CurrencyCode']
                self.assertIs(execute_guard(expression, 'GPT_refine', candidate), True)
                del candidate['values'][missing]
                self.assert_rejected(expression, 'GPT_refine', candidate)

    def test_gpt_rejects_failure_or_manipulated_connector_envelope(self):
        expression = validated_response_expression()
        valid = checked_response()
        failure = {'reason': 'refinement_schema_or_source_grounding_invalid',
                   'ProcessingStatus': 'Datenextraktion fehlgeschlagen', 'automatic_approval': False}
        self.assert_rejected(expression, 'GPT_refine', failure)
        for change in (
            {'model': 'gpt-5-mini'}, {'source_grounding_validated': False}, {'automatic_approval': True},
            {'manual_review_required': False}, {'semantic_assignment_verified': True},
            {'filing_completed': True}, {'ProcessingStatus': 'Pflichtfelder fehlen'},
            {'ProcessingStatus': 'Abgeschlossen'},
            {'usage': {'prompt_tokens': 1, 'completion_tokens': 1025, 'total_tokens': 1026}},
            {'usage': {'prompt_tokens': 1, 'completion_tokens': 1, 'total_tokens': 3}},
            {'values': {**valid['values'], 'GrossCanonical': '120.00'}},
            {'values': {**valid['values'], 'VendorName': None}},
        ):
            with self.subTest(change=change):
                self.assert_rejected(expression, 'GPT_refine', {**valid, **change})


if __name__ == '__main__':
    unittest.main()
