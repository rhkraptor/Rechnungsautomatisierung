"""Offline safety checks; these are not cloud deployment/integration evidence."""
from copy import deepcopy
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import setup_cloud_storage as storage
import build_cloud_flow as flow
import collect_cloud_review as replay
import bind_cloud_flow as binding
from refine_invoice import build_payload, FIELDS, MONEY


class FakeGraph:
    def __init__(self, existing=False):
        self.calls = []
        self.existing = existing

    def call(self, method, path, payload=None, **kwargs):
        self.calls.append((method, path, payload))
        if path.startswith('/me?'):
            return {'mail': 'tester@example.invalid', 'userType': 'Member'}
        if path.startswith('/drives/owner-drive/root?'):
            return {'id': 'root', 'sharepointIds': {'siteUrl': 'https://example-my.sharepoint.com/personal/example',
                    'siteId': str(uuid.uuid4()), 'webId': str(uuid.uuid4())}}
        if method == 'GET' and ':/' in path:
            return {'id': path.rsplit('/', 1)[-1], 'folder': {}} if self.existing else None
        if method == 'POST' and path.endswith('/children'):
            return {'id': payload['name'], 'folder': {}}
        if method == 'POST' and path.endswith('/lists'):
            return {'id': 'register'}
        raise AssertionError((method, path))

    def collection(self, path):
        self.calls.append(('GET', path, None))
        if path.startswith('/me/drives?'):
            return [{'id': 'owner-drive', 'driveType': 'business', 'webUrl': 'https://example-my.sharepoint.com/personal/example/Documents'}]
        if path.endswith('/columns'):
            return storage.register_schema()['columns']
        return [{'id': 'register', 'displayName': storage.REGISTER}] if self.existing else []


class StorageTests(unittest.TestCase):
    def test_discovery_never_mutates(self):
        graph = FakeGraph()
        result = storage.provision(graph)
        self.assertFalse(result['ready'])
        self.assertTrue(all(method == 'GET' for method, _, _ in graph.calls))

    def test_apply_creates_only_project_folders_and_register(self):
        graph = FakeGraph()
        result = storage.provision(graph, True)
        self.assertTrue(result['ready'])
        writes = [(path, payload) for method, path, payload in graph.calls if method != 'GET']
        self.assertEqual(len(writes), 6)
        self.assertTrue(all(path.endswith('/children') or path.endswith('/lists') for path, _ in writes))
        self.assertTrue(all(payload.get('@microsoft.graph.conflictBehavior') == 'fail' for path, payload in writes if path.endswith('/children')))

    def test_rerun_does_not_overwrite_existing_storage(self):
        graph = FakeGraph(True)
        self.assertTrue(storage.provision(graph, True)['ready'])
        self.assertTrue(all(method == 'GET' for method, _, _ in graph.calls))

    def test_missing_uniqueness_or_column_type_blocks_reuse(self):
        columns = storage.register_schema()['columns']
        changed = deepcopy(columns)
        next(c for c in changed if c['name'] == 'RecordId')['enforceUniqueValues'] = False
        with self.assertRaises(storage.Blocked):
            storage.verify_columns(changed, columns)
        changed = deepcopy(columns)
        next(c for c in changed if c['name'] == 'ReviewJson')['text']['allowMultipleLines'] = False
        with self.assertRaises(storage.Blocked):
            storage.verify_columns(changed, columns)

    def test_business_required_fields_are_nullable_during_intake(self):
        columns = {c['name']: c for c in storage.register_schema()['columns']}
        self.assertTrue(all(columns[f]['required'] is False for f in FIELDS))
        self.assertTrue(columns['RecordId']['enforceUniqueValues'])

    def test_redirect_or_pagination_to_non_graph_host_is_refused_before_io(self):
        graph = storage.Graph('invented-test-only')
        with patch.object(storage, 'build_opener') as opener:
            for path in ['https://evil.invalid/v1.0/me', 'https://graph.microsoft.com.evil.invalid/v1.0/me', 'https://graph.microsoft.com/beta/me']:
                with self.assertRaises(storage.Blocked):
                    graph.call('GET', path)
            opener.assert_not_called()

    def test_unrelated_shared_site_is_not_provisioned(self):
        graph = FakeGraph()
        original = graph.call
        def call(method, path, *args, **kwargs):
            value = original(method, path, *args, **kwargs)
            if path.startswith('/drives/owner-drive/root?'):
                value['sharepointIds']['siteUrl'] = 'https://example.sharepoint.com/sites/unrelated'
            return value
        graph.call = call
        with self.assertRaises(storage.Blocked):
            storage.provision(graph, True)
        self.assertTrue(all(method == 'GET' for method, _, _ in graph.calls))

    def test_discovery_never_calls_default_drive_auto_provision_endpoint(self):
        graph = FakeGraph()
        storage.provision(graph)
        self.assertTrue(any(path.startswith('/me/drives?') for _, path, _ in graph.calls))
        self.assertFalse(any(path.startswith('/me/drive?') or path.startswith('/me/drive/root') for _, path, _ in graph.calls))

    def test_account_mismatch_stops_before_drive_or_mutations(self):
        graph = FakeGraph()
        with self.assertRaisesRegex(storage.Blocked, 'account_or_tenant_mismatch'):
            storage.provision(graph, True, {'account': 'different@example.invalid', 'drive_host': 'example-my.sharepoint.com'})
        self.assertEqual(len(graph.calls), 1)

    def test_http_error_records_only_machine_code_not_message_or_credential(self):
        from io import BytesIO
        from urllib.error import HTTPError
        error = HTTPError('https://graph.microsoft.com/v1.0/me', 404, 'ignored', {}, BytesIO(json.dumps({
            'error': {'code': 'itemNotFound', 'message': 'invented private diagnostic must not be logged'}}).encode()))
        graph = storage.Graph('invented-credential-never-log')
        with patch.object(storage, 'build_opener') as opener:
            opener.return_value.open.side_effect = error
            with self.assertRaisesRegex(storage.Blocked, 'graph_http_404'): graph.call('GET', '/me')
        self.assertEqual(graph.events, [{'method': 'GET', 'status': 404, 'error_code': 'itemNotFound'}])


def walk(actions):
    for name, item in actions.items():
        yield name, item
        yield from walk(item.get('actions', {}))
        yield from walk(item.get('else', {}).get('actions', {}))


class FlowTests(unittest.TestCase):
    def test_draft_stopped_and_calls_disabled_until_binding(self):
        properties = flow.create_flow()['properties']
        self.assertEqual(properties['state'], 'Stopped')
        self.assertFalse(properties['definition']['parameters']['EnableInference']['defaultValue'])
        self.assertEqual(properties['definition']['parameters']['MaximumInvoices']['defaultValue'], 5)
        self.assertNotIn('defaultValue', properties['definition']['parameters']['DIKey'])

    def test_calls_no_retries_single_payload_and_secure_histories(self):
        definition = flow.create_flow()['properties']['definition']
        actions = dict(walk(definition['actions']))
        calls = {name: a for name, a in actions.items() if a['type'] == 'Http'}
        self.assertEqual(set(calls), {'DI_analyze', 'DI_poll', 'LLM_refine'})
        for call in calls.values():
            self.assertEqual(call['inputs']['retryPolicy'], {'type': 'none'})
            self.assertEqual(call['runtimeConfiguration'], flow.SECURE)
        payload = actions['LLM_request']['inputs']
        self.assertEqual(payload['max_completion_tokens'], 1024)
        self.assertEqual(payload['messages'][1]['content'], "@variables('DIResult')?['analyzeResult']?['content']")
        self.assertEqual(actions['LLM_refine']['inputs']['body'], "@outputs('LLM_request')")
        self.assertEqual(actions['LLM_refine']['runAfter'], {'Store_request': ['Succeeded']})

    def test_persisted_budget_reservation_precedes_billable_scope(self):
        definition = flow.create_flow()['properties']['definition']
        actions = dict(walk(definition['actions']))
        self.assertEqual(actions['Process_invoice']['runAfter'], {'Reserve_invoice': ['Succeeded']})
        self.assertIn("length(body('Existing_records')?['value'])", actions['Budget_and_replay_guard']['expression'])
        self.assertIn("parameters('MaximumInvoices'),5", actions['Authorized_intake']['expression'])
        self.assertEqual(actions['Each_attachment']['runtimeConfiguration']['concurrency']['repetitions'], 1)
        self.assertEqual(definition['triggers']['Synthetic_email']['runtimeConfiguration']['concurrency']['runs'], 1)

    def test_no_nested_initializers_or_unresolved_sibling_dependencies(self):
        definition = flow.create_flow()['properties']['definition']
        def check(actions, root=False):
            for name, action in actions.items():
                self.assertTrue(set(action.get('runAfter', {})).issubset(actions), name)
                if not root:
                    self.assertNotEqual(action['type'], 'InitializeVariable')
                check(action.get('actions', {}))
                check(action.get('else', {}).get('actions', {}))
        check(definition['actions'], True)

    def test_poll_is_host_guarded_and_results_remain_provisional(self):
        actions = dict(walk(flow.create_flow()['properties']['definition']['actions']))
        self.assertIn("concat(parameters('DIEndpoint'),'/documentintelligence/')", actions['Trusted_poll_URL']['expression'])
        self.assertFalse(actions['Validation_summary']['inputs']['automatic_approval'])
        self.assertFalse(actions['Validation_summary']['inputs']['source_grounding_validated'])
        self.assertEqual(actions['Save_register']['inputs']['parameters']['item/ProcessingStatus/Value'], 'review_required')


class ReplayTests(unittest.TestCase):
    def test_missing_cloud_receipts_never_become_success(self):
        root = storage.ROOT / 'private/test-temp'
        root.mkdir(exist_ok=True, parents=True)
        with tempfile.TemporaryDirectory(dir=root) as tmp:
            source = Path(tmp); output = source/'out'; output.mkdir()
            report = replay.collect([{'RecordId': str(uuid.uuid4())}], source, output)
            self.assertEqual(report['status'], 'incomplete')
            self.assertFalse(report['end_to_end_proven'])
            self.assertEqual(report['records'], 0)

    def test_saved_request_tampering_blocks_replay(self):
        root = storage.ROOT / 'private/test-temp'
        root.mkdir(exist_ok=True, parents=True)
        with tempfile.TemporaryDirectory(dir=root) as tmp:
            source = Path(tmp); output = source/'out'; output.mkdir()
            (source/'01-Invoices').mkdir(); (source/'02-Evidence').mkdir()
            rid = str(uuid.uuid4())
            (source/'01-Invoices'/f'{rid}.pdf').write_bytes(b'%PDF-test')
            content = 'Example Supplier'
            fields = {f: {'value': None, 'evidence': None, **({'currency': None} if f in MONEY else {})} for f in FIELDS}
            fields['VendorName'] = {'value': content, 'evidence': content}
            di = {'status': 'succeeded', 'analyzeResult': {'content': content, 'documents': [{'fields': {}}]}}
            completion = {'choices': [{'finish_reason': 'stop', 'message': {'content': json.dumps(fields)}}]}
            request = build_payload(content, 'example-deployment')
            for suffix, payload in [('di', di), ('llm', completion), ('request', request)]:
                (source/'02-Evidence'/f'{rid}.{suffix}.private.json').write_text(json.dumps(payload), encoding='utf-8')
            row = {'RecordId': rid, 'OriginalFileName': 'example.pdf'}
            report = replay.collect([row], source, output)
            self.assertEqual(report['status'], 'revalidated')
            self.assertFalse(report['end_to_end_proven'])
            request['messages'].append({'role': 'user', 'content': 'Expected answers must not enter inference.'})
            (source/'02-Evidence'/f'{rid}.request.private.json').write_text(json.dumps(request), encoding='utf-8')
            other = source/'out2'; other.mkdir()
            self.assertEqual(replay.collect([row], source, other)['status'], 'incomplete')


class BindingTests(unittest.TestCase):
    def test_selected_project_root_is_bound_and_unrelated_paths_are_refused(self):
        targets, config = self.inputs()
        targets['project_folder_path'] = '/Rechnungsautomatisierung'
        result = binding.bind(targets, config)
        self.assertEqual(result['properties']['definition']['parameters']['ProjectFolderPath']['defaultValue'], targets['project_folder_path'])
        self.assertNotIn('DF-Invoice-Automation', json.dumps(result))
        targets['project_folder_path'] = '/../unrelated'
        with self.assertRaises(storage.Blocked): binding.bind(targets, config)

    def inputs(self):
        targets = {'ready': True, 'site_url': 'https://example-my.sharepoint.com/personal/example',
                   'drive_web_url': 'https://example-my.sharepoint.com/personal/example/Documents', 'register_id': 'example-register'}
        config = {'di_endpoint': 'https://example.cognitiveservices.azure.com', 'llm_endpoint': 'https://example.openai.azure.com',
                  'deployment': 'example-deployment', 'test_sender': 'tester@example.invalid', 'outlook_folder_id': 'Inbox',
                  'connections': {name: 'example-connection' for name in flow.create_flow()['properties']['connectionReferences']}}
        return targets, config

    def test_binding_keeps_keys_out_and_flow_stopped(self):
        targets, config = self.inputs()
        result = binding.bind(targets, config)
        self.assertEqual(result['properties']['state'], 'Stopped')
        params = result['properties']['definition']['parameters']
        self.assertFalse(params['EnableInference']['defaultValue'])
        self.assertNotIn('defaultValue', params['DIKey'])
        self.assertEqual(params['PersonalSiteUrl']['defaultValue'], targets['site_url'])

    def test_credentials_or_hostile_endpoint_are_rejected(self):
        targets, config = self.inputs()
        config['api_key'] = 'invented-test-only'
        with self.assertRaises(storage.Blocked): binding.bind(targets, config)
        del config['api_key']
        config['llm_endpoint'] = 'https://evil.invalid'
        with self.assertRaises(storage.Blocked): binding.bind(targets, config)


if __name__ == '__main__':
    unittest.main()
