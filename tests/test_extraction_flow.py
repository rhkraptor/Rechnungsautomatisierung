"""Structural and synthetic checks of the generated native candidate, offline."""
from base64 import b64encode
from copy import deepcopy
import json
from pathlib import Path
import re
import sys
import unittest
from urllib.parse import unquote

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from build_extraction_flow import create_extraction_flow, prepare_stopped_binding
from build_ai_transport import prepare
from extract_invoice import Blocked
from build_cloud_flow import SECURE
from build_execution_control import create_versioned_intake_flow
from build_workflow2 import create_source_backfill_flow
from test_extraction_expressions import execute_guard, checked_response


CONFIG = {'di_endpoint': 'https://synthetic.cognitiveservices.azure.com',
          'llm_endpoint': 'https://synthetic.openai.azure.com', 'deployment': 'synthetic'}


def walk(actions, depth=1):
    for name, item in actions.items():
        yield name, item, depth, actions
        yield from walk(item.get('actions', {}), depth + 1)
        yield from walk(item.get('else', {}).get('actions', {}), depth + 1)


def evaluate(expr, bodies, outputs, **bindings):
    operations = dict(outputs=outputs.__getitem__, parameters={'AuthorizationReference': 'test'}.__getitem__,
                      less=lambda a, b: a < b, greater=lambda a, b: a > b, endsWith=str.endswith,
                      decodeUriComponent=unquote, split=str.split, concat=lambda *a: ''.join(v or '' for v in a),
                      setProperty=lambda obj, key, value: {**obj, key: value}, wdl_if=lambda c, a, b: a if c else b,
                      union=lambda a, b: a + [v for v in b if v not in a], float=lambda v, locale: float(v))
    operations.update(bindings)
    return execute_guard(expr, '', None, **operations, body=bodies.__getitem__)


class ExtractionTests(unittest.TestCase):
    def setUp(self):
        self.flow = create_extraction_flow(CONFIG)['properties']
        self.definition = self.flow['definition']
        self.steps = {n: step for n, step, _, _ in walk(self.definition['actions'])}

    def test_receipt_size_uses_decoded_pdf_in_both_flows(self):
        arithmetic = dict(sub=lambda a,b: a-b, mul=lambda a,b: a*b, div=lambda a,b: a//b,
                          mod=lambda a,b: a%b, toLower=str.lower, variables=lambda _: 2)
        for build, gate, read, before, after in (
                (create_source_backfill_flow, 'Original_and_source_verified', 'Read_source_bytes',
                 'Read_source_before', 'Read_source_after'),
                (create_versioned_intake_flow, 'Receipt_identity', 'Read_back',
                 'Read_source_version_before', 'File_metadata')):
            actions = build()['properties']['definition']['actions']
            steps = {n: step for n, step, _, _ in walk(actions)}
            expr = steps[gate]['expression']
            outputs = {'Read_case': {'headers': {'ETag': '"4"'}}}
            def valid(data):
                if 'Verify_bytes' in steps and not evaluate(steps['Verify_bytes']['expression'], data, outputs):
                    return False
                return evaluate(expr, data, outputs, **arithmetic)
            for padding in range(3):
                pdf = b'%PDF-1.7\n' + b'x' * padding
                encoded = b64encode(pdf).decode('ascii')
                meta = {'Id': 'file', 'ETag': 'v1', 'Size': len(pdf)}
                attachment = {'name': 'T01.pdf', 'contentBytes': encoded, 'isInline': False,
                              'size': len(pdf) + 99}
                data = {read: {'$content': encoded}, before: meta, after: meta,
                        'Read_case': {'SourceFileId': 'file'}, 'Get_attachment': attachment,
                        'Get_original_attachment': attachment}
                self.assertTrue(valid(data), (gate, padding))
                for which in (before, after):
                    for bad in (None, 0, len(pdf)+1, attachment['size']):
                        self.assertFalse(valid({**data, which: {**meta, 'Size': bad}}))
                self.assertFalse(valid({**data, after: {**meta, 'ETag': 'v2'}}))
                self.assertFalse(valid({**data, after: {**meta, 'Id': 'other'}}))
                other = b64encode(pdf.replace(b'1.7', b'1.6')).decode('ascii')
                self.assertFalse(valid({**data, read: {'$content': other}}))
                if 'Source_checks' in steps:
                    for name, check in steps['Source_checks']['actions'].items():
                        self.assertIn(check['expression'][1:], expr, name)
                    for bad in (0, 20000001):
                        self.assertFalse(valid({**data, 'Get_original_attachment': {**attachment, 'size': bad}}))

    def test_graph_is_closed_and_stopped(self):
        self.assertEqual(self.flow['state'], 'Stopped')
        self.assertEqual(list(self.definition['triggers']), ['manual'])
        params = self.definition['parameters']
        for field in ('EnablePreflight', 'EnableInference', 'ApprovedRecordId', 'ApprovedItemId'):
            self.assertFalse(params[field]['defaultValue'])
        all_names = set()
        for name, item, depth, siblings in walk(self.definition['actions']):
            self.assertLessEqual(depth, 8, name)
            self.assertLessEqual(len(name), 64, name)
            self.assertNotIn(name.casefold(), all_names)
            all_names.add(name.casefold())
            self.assertTrue(set(item['runAfter']).issubset(siblings), name)
            if item['type'] == 'OpenApiConnection':
                self.assertEqual(item['runtimeConfiguration'], SECURE)
                self.assertEqual(item['inputs']['retryPolicy'], {'type': 'none'})
                host = item['inputs']['host']
                self.assertIn(host['connectionName'], self.flow['connectionReferences'])
                self.assertIn(host['operationId'], ('AnalyzeDocumentV40', 'RefineInvoice', 'GetItems',
                              'GetFileMetadata', 'GetFileMetadataByPath', 'GetFileContent', 'HttpRequest'))
            for field in ('expression', 'inputs'):
                raw = item.get(field)
                if isinstance(raw, str) and raw.startswith('@'):
                    self.assertLessEqual(len(raw), 8192, name)
                    stripped = re.sub(r"'[^']*'", '', raw)
                    self.assertEqual(stripped.count('('), stripped.count(')'), name)
        serialized = json.dumps(self.definition)
        for ref in re.findall(r"(?:body|actions|outputs)\('([^']+)'\)", serialized):
            self.assertIn(ref, self.steps)
        for ref in re.findall(r"parameters\('([^']+)'\)", serialized):
            self.assertIn(ref, params)
        self.assertLess(len(all_names), 500)

    def test_target_is_selected_before_any_spending(self):
        for phrase in ('ApprovedItemId', 'EnableInference', 'EnablePreflight', 'ApprovedRecordId'):
            self.assertIn(phrase, self.steps['Enabled']['expression'])
        present = self.steps['Receipt_present']['expression']
        for phrase in ('Vorgang gestartet', 'ApprovedRecordId', 'SourceFolderPath', 'INV-SOURCE-', 'RefinedJson'):
            self.assertIn(phrase, present)
        self.assertEqual(self.steps['Read_source_before']['inputs']['host']['operationId'], 'GetFileMetadataByPath')
        self.assertIn('Workflow2_preflight_receipt', self.steps['Source_authorization']['expression'])
        self.assertIn('Reservation_ids', self.steps['Budget_identity_verified']['expression'])
        self.assertIn('Case_services', self.steps['Budget_identity_verified']['expression'])
        self.assertEqual(self.steps['DI_reserve']['runAfter'], {'Source_authorization': ['Succeeded']})
        self.assertEqual(self.steps['GPT_reserve']['runAfter'], {'DI_result': ['Succeeded']})
        self.assertEqual(self.steps['Check_register_version_validated']['runAfter'], {'GPT_result': ['Succeeded']})

    def test_call_requires_persisted_receipt_and_source_recheck_after_failure(self):
        for service, call in [('DI', 'DI_analyze'), ('GPT', 'GPT_refine')]:
            s = service + '_'
            self.assertIn(call, self.steps[s + 'attempt']['actions'])
            self.assertEqual(self.steps[s + 'attempt']['runAfter'], {s + 'spend_authorized': ['Succeeded']})
            self.assertIn(s + 'Reserved_receipt', self.steps[s + 'spend_authorized']['expression'])
            self.assertEqual(self.steps[s + 'Read_reservation']['runAfter'], {s + 'Save_budget': ['Succeeded']})
            self.assertEqual(self.steps[s + 'current_file']['runAfter'],
                             {s + 'attempt': ['Succeeded', 'Failed', 'TimedOut']})
            self.assertIn(s + 'current_row', self.steps[s + 'unchanged']['expression'])
            self.assertEqual(self.steps[s + 'result']['runAfter'], {s + 'unchanged': ['Succeeded']})
            failure = self.steps[s + 'result']['else']['actions']
            self.assertEqual(failure[s + 'stop']['inputs']['runStatus'], 'Failed')
            self.assertIn('Check_register_version_' + s.lower() + 'failed', failure)
        payload = self.steps['GPT_refine']['inputs']['parameters']['body']
        self.assertEqual(payload['max_completion_tokens'], 1024)
        self.assertEqual(payload['messages'][1]['content'], "@body('DI_analyze')?['analyzeResult']?['content']")

    def test_execute_exact_ledger_write_readback_and_replay_guards(self):
        ledger = {'version': 1, 'authorization': 'test', 'limits': {'di': 5, 'gpt': 5}, 'attempts': []}
        row = {'Id': 4, 'LedgerKey': 'budget:test', 'LedgerJson': json.dumps(ledger)}
        bodies = {'Read_case': {'RecordId': 'synthetic'}, 'Parse_source_receipt': {'file_id': 'file', 'etag': 'v1'},
                  'Find_canonical_budget': {'value': [{'ID': 4, 'LedgerJson': row['LedgerJson']}]}}
        outputs = {}
        for service in ('DI', 'GPT'):
            s = service + '_'
            bodies.update({s+'Read_budget': deepcopy(row), s+'Parse_budget': deepcopy(ledger),
                           s+'Case_used': [], s+'Service_used': [], s+'Earlier_case_attempts': list(ledger['attempts'])})
            outputs[s+'Read_budget'] = {'headers': {'ETag': '"4"'}}
            gate = self.steps[s+'Budget_gate']['expression']
            self.assertTrue(evaluate(gate, bodies, outputs))
            for bad in ('', '*', '"1","2"', 'W/""'):
                outputs[s+'Read_budget']['headers']['ETag'] = bad
                self.assertFalse(evaluate(gate, bodies, outputs))
            outputs[s+'Read_budget']['headers']['ETag'] = '"4"'
            for key, invalid in [('Case_used', [{}]), ('Service_used', [{}]*5), ('Earlier_case_attempts', [{}])]:
                old = bodies[s+key]
                bodies[s+key] = invalid
                self.assertFalse(evaluate(gate, bodies, outputs))
                bodies[s+key] = old
            reservation = self.steps[s+'Reservation']['inputs']
            self.assertEqual(reservation['completion_tokens'], 1024 if service == 'GPT' else None)
            attempt = {**reservation, 'case_id': 'synthetic', 'reservation_id': s, 'source_etag': 'v1',
                       'source_file_id': 'file', 'reserved_utc': '2026-01-01T00:00:00Z'}
            outputs[s+'Reservation'] = attempt
            save = self.steps[s+'Save_budget']['inputs']['parameters']
            self.assertEqual(evaluate(save['parameters/headers']['IF-MATCH'], bodies, outputs), '"4"')
            row.update(json.loads(evaluate(save['parameters/body'], bodies, outputs)))
            ledger['attempts'].append(attempt)
            self.assertEqual(json.loads(row['LedgerJson']), ledger)
            bodies[s+'Read_reservation'] = deepcopy(row)
            proof = self.steps[s+'Reservation_verified']['expression']
            self.assertTrue(evaluate(proof, bodies, outputs))
            other = {**ledger, 'authorization': 'different'}
            bodies[s+'Read_reservation']['LedgerJson'] = json.dumps(other, separators=(',', ':'))
            self.assertFalse(evaluate(proof, bodies, outputs))
            bodies[s+'Read_reservation'] = deepcopy(row)

    def test_changed_source_or_case_after_call_blocks_writes(self):
        bodies = {'Read_case': {'RecordId': 'case'}, 'Parse_source_receipt': {'file_id': 'file', 'etag': 'v1', 'size': 7}}
        outputs = {'Read_case': {'headers': {'ETag': '"4"'}}}
        for service in ('DI', 'GPT'):
            file = service + '_current_file'
            row = service + '_current_row'
            bodies[file] = {'Id': 'file', 'ETag': 'v1', 'Size': 7}
            bodies[row] = {'RecordId': 'case'}
            outputs[row] = deepcopy(outputs['Read_case'])
            expr = self.steps[service + '_unchanged']['expression']
            self.assertTrue(evaluate(expr, bodies, outputs))
            bodies[file]['ETag'] = 'v2'
            self.assertFalse(evaluate(expr, bodies, outputs))
            bodies[file]['ETag'] = 'v1'
            outputs[row]['headers']['ETag'] = '"5"'
            self.assertFalse(evaluate(expr, bodies, outputs))

    def test_execute_typed_patches_preserving_history_and_exact_decimal(self):
        bodies = {'Read_case': {'StatusHistory': 'old'}, 'GPT_refine': checked_response()}
        for tag in ('validated', 'di_failed', 'gpt_failed', 'missing_required'):
            outputs = {'Timestamp_' + tag: '2026-01-01T00:00:00Z'}
            expr = self.steps['Merge_' + tag]['inputs']['parameters']['parameters/body']
            patch = json.loads(evaluate(expr, bodies, outputs))
            self.assertTrue(patch['StatusHistory'].startswith('old\n2026-01-01T00:00:00Z | '))
            self.assertEqual('Datenextraktion erfolgreich' in patch['StatusHistory'],
                             tag in ('validated', 'missing_required'))
            if tag == 'validated':
                self.assertEqual(patch['InvoiceTotal'], 119.0)
                self.assertEqual(patch['GrossCanonical'], '119.00')
                self.assertIsNone(patch['DueDate'])
                self.assertEqual(patch['InvoiceDate'], '2026-12-01T00:00:00Z')
            else:
                self.assertNotIn('InvoiceTotal', patch)
                self.assertNotIn('VendorName', patch)
            self.assertNotIn('RawJson', patch)

    def test_readback_rejects_wrong_case_history_or_rounded_amount(self):
        source = {'Id': 7, 'RecordId': 'original', 'SourceState': 'Stored', 'SourceFileId': 'pdf',
                  'SourcePath': '/synthetic/INV-SOURCE-7.pdf', 'RawJson': '{}', 'StatusHistory': None}
        bodies = {'Read_case': source, 'GPT_refine': checked_response()}
        outputs = {'Timestamp_validated': '2026-01-01T00:00:00Z'}
        payload = self.steps['Merge_validated']['inputs']['parameters']['parameters/body']
        saved = {**source, **json.loads(evaluate(payload, bodies, outputs))}
        proof = self.steps['Confirm_readback_validated']['expression']
        for change in ({}, {'RecordId': 'other'}, {'InvoiceTotal': 118.99}, {'GrossCanonical': '119'},
                       {'SourceFileId': 'other'}, {'RawJson': None}, {'StatusHistory': 'old'},
                       {'ProcessingStatus': 'Abgeschlossen'}):
            with self.subTest(change=change):
                bodies['Readback_validated'] = {**saved, **change}
                self.assertIs(evaluate(proof, bodies, outputs, ticks=lambda value: value), not change)


class BindingTests(unittest.TestCase):
    def setUp(self):
        uid = '12345678-1234-1234-1234-123456789012'
        config = {'register_id': uid, 'register_site_url': 'https://example.sharepoint.com/personal/a',
                  'source_site_url': 'https://example.sharepoint.com/personal/b',
                  'source_folder_path': '/Documents/Invoices', 'test_sender': 'test@example.test',
                  'environment_name': 'synthetic', 'authorization_reference': 'test',
                  'connections': {'shared_office365': 'outlook', 'shared_sharepointonline': 'sharepoint'},
                  'dataverse_url': 'https://example.crm4.dynamics.com'}
        package = prepare(CONFIG)
        name = 'INV-POC-AI-Refinement'
        registered = {'displayname': name, 'connectorid': uid, 'statecode': 0,
                      'openapidefinition': json.dumps(package['api_definition']),
                      'customcodeblobcontent': package['script'], 'scriptoperations': '["RefineInvoice"]',
                      'connectionparameters': json.dumps(package['api_properties']['properties']['connectionParameters'])}
        inventory = [{'name': 'shared_synthetic', 'properties': {
            'displayName': name, 'environment': {'name': 'synthetic'}, 'isCustomApi': True,
            'xrmConnectorId': uid, 'scriptOperations': ['RefineInvoice']}}]
        connections = [{'name': key + '_mock', 'api_id': '/providers/Microsoft.PowerApps/apis/' + key,
                        'statuses': ['Connected']} for key in ('shared_formrecognizer', 'shared_synthetic')]
        self.args = [config, CONFIG, registered, inventory, connections]

    def test_bound_document_has_no_activation_or_case(self):
        bound = prepare_stopped_binding(*self.args, complete=True)['properties']
        self.assertEqual(set(bound['connectionReferences']),
                         {'shared_sharepointonline', 'shared_formrecognizer', 'shared_synthetic'})
        params = bound['definition']['parameters']
        for field in ('EnableInference', 'EnablePreflight', 'ApprovedItemId', 'ApprovedRecordId'):
            self.assertFalse(params[field]['defaultValue'])
        self.assertNotIn('<private-refinement-connector>', json.dumps(bound))
        for name, step, _, _ in walk(bound['definition']['actions']):
            if step['type'] == 'OpenApiConnection':
                self.assertEqual(step['inputs']['authentication'], "@parameters('$authentication')")
                self.assertIn(step['inputs']['host']['connectionName'], bound['connectionReferences'])

    def test_missing_ambiguous_disabled_and_unverified_binding_is_blocked(self):
        with self.assertRaises(Blocked):
            prepare_stopped_binding(*self.args, complete=False)
        for change in (lambda a: a[4].clear(), lambda a: a[4].append(a[4][0]),
                       lambda a: a[4][0].update(statuses=['Disconnected']),
                       lambda a: a[2].update(customcodeblobcontent='changed'),
                       lambda a: a[3][0]['properties']['environment'].update(name='other'),
                       lambda a: a[3][0]['properties'].update(scriptOperations=[])):
            args = deepcopy(self.args)
            change(args)
            with self.assertRaises(Blocked):
                prepare_stopped_binding(*args, complete=True)
