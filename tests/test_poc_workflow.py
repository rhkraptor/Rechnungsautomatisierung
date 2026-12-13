"""Synthetic offline acceptance examples; never cloud run evidence."""
from copy import deepcopy
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch, MagicMock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
import poc_contract as contract
import mail_intake as intake
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))


def workspace_temp():
    folder = Path(__file__).resolve().parents[1] / 'private' / 'test-temp'
    folder.mkdir(parents=True, exist_ok=True)
    return tempfile.TemporaryDirectory(dir=folder)


class ContractTests(unittest.TestCase):
    def test_native_version_gate_requires_trusted_matching_receipt_and_read_bracket(self):
        case={'RecordId':'case','SourceState':'Stored','SourceFileId':'file'}
        receipt={'version':1,'record_id':'case','file_id':'file','etag':'"v1"',
                 'size':4,'original_bytes_matched':True}
        meta={'id':'file','etag':'"v1"','size':4}
        self.assertTrue(contract.source_version_readiness(case,receipt,meta,b'%PDF',meta)['ready'])
        for changed in (dict(meta,etag='"v2"'),dict(meta,id='other'),dict(meta,size=5)):
            self.assertFalse(contract.source_version_readiness(case,receipt,meta,b'%PDF',changed)['ready'])
        for changed in (dict(receipt,original_bytes_matched=False),dict(receipt,record_id='other'),
                        dict(receipt,etag='*'),dict(receipt,size=True)):
            self.assertFalse(contract.source_version_readiness(case,changed,meta,b'%PDF',meta)['ready'])
        self.assertFalse(contract.source_version_readiness(case,receipt,meta,b'wrong',meta)['ready'])

    def test_digest_preparation_requires_original_readback_and_preserves_receipt(self):
        content=b'%PDF-synthetic'
        case={'RecordId':'case-a','SourceState':'Stored','SourceFileId':'file-a'}
        before=deepcopy(case)
        receipt=contract.prepare_source_digest(case,'file-a',content,content)
        self.assertEqual(set(receipt['patch']),{'SourceSHA256'})
        self.assertTrue(receipt['requires_versioned_write_and_readback'])
        self.assertEqual(case,before)
        for original,stored in ((b'',b''),(content,b'changed'),(None,content)):
            with self.assertRaisesRegex(ValueError,'source_readback_mismatch'):
                contract.prepare_source_digest(case,'file-a',original,stored)
        with self.assertRaisesRegex(ValueError,'source_identity_mismatch'):
            contract.prepare_source_digest(case,'other',content,content)
        with self.assertRaisesRegex(ValueError,'existing_source_digest_conflict'):
            contract.prepare_source_digest(dict(case,SourceSHA256='0'*64),'file-a',content,content)

    def test_source_event_waits_for_stored_receipt(self):
        for state in (None, 'Pending', 'unknown'):
            result = contract.source_readiness({'SourceState': state}, 'file-a', b'%PDF-test')
            self.assertFalse(result['ready'])
            self.assertEqual(result['reason'], 'source_receipt_pending')
            self.assertEqual(result['inference_calls'], 0)
            self.assertNotIn('ProcessingStatus', result)

    def test_source_identity_and_actual_bytes_must_match(self):
        content = b'%PDF-synthetic'
        case = {'RecordId': 'case-a', 'SourceState': 'Stored', 'SourceFileId': 'file-a',
                'SourceSHA256': __import__('hashlib').sha256(content).hexdigest()}
        original = deepcopy(case)
        self.assertEqual(contract.source_readiness(case, 'file-b', content)['reason'],
                         'source_identity_mismatch')
        self.assertEqual(contract.source_readiness(case, 'file-a', b'changed')['reason'],
                         'source_digest_mismatch')
        self.assertEqual(contract.source_readiness(case, 'file-a', None)['reason'],
                         'source_bytes_missing')
        self.assertEqual(case, original)

    def test_stored_flag_alone_never_proves_source_integrity(self):
        case = {'RecordId': 'case-a', 'SourceState': 'Stored', 'SourceFileId': 'file-a'}
        self.assertEqual(contract.source_readiness(case, 'file-a', b'%PDF')['reason'],
                         'source_digest_unverified')
        case['RecordId'] = None
        self.assertEqual(contract.source_readiness(case, 'file-a', b'%PDF')['reason'],
                         'case_identity_missing')

    def test_verified_source_replay_never_starts_another_extraction(self):
        content = b'%PDF-synthetic'
        case = {'RecordId': 'case-a', 'SourceState': 'Stored', 'SourceFileId': 'file-a',
                'SourceSHA256': __import__('hashlib').sha256(content).hexdigest()}
        first = contract.source_readiness(case, 'file-a', content)
        self.assertTrue(first['ready'])
        self.assertFalse(first['automatic_approval'])
        replay = contract.source_readiness(case, 'file-a', content,
                                          completed_sources={first['replay_key']})
        self.assertFalse(replay['ready'])
        self.assertEqual(replay['reason'], 'source_already_processed')

    def test_new_refinement_schema_is_gross_only_and_legacy_unchanged(self):
        from refine_invoice import build_payload, build_poc_payload, validate_poc_fields
        source = 'Example invoice 001 dated 20.10.2026 gross EUR 119,00'
        old = build_payload(source, 'placeholder-deployment')
        new = build_poc_payload(source, 'placeholder-deployment')
        self.assertIn('SubTotal', old['response_format']['json_schema']['schema']['properties'])
        self.assertNotIn('SubTotal', new['response_format']['json_schema']['schema']['properties'])
        self.assertEqual(new['max_completion_tokens'], 1024)
        self.assertEqual(new['messages'][1]['content'], source)
        fields = {'VendorName': {'value': 'Example', 'evidence': 'Example'},
                  'InvoiceId': {'value': '001', 'evidence': '001'},
                  'InvoiceDate': {'value': '2026-10-20', 'evidence': '20.10.2026'},
                  'DueDate': {'value': None, 'evidence': None},
                  'InvoiceTotal': {'value': '119.00', 'evidence': 'EUR 119,00', 'currency': 'EUR'}}
        typed = validate_poc_fields(fields, source)['analyzeResult']['documents'][0]['fields']
        self.assertNotIn('TotalTax', typed)

    def test_gross_only_and_optional_due_date(self):
        values = {'VendorName': 'Example', 'InvoiceId': '001',
                  'InvoiceDate': '2026-10-20', 'InvoiceTotal': '119.00'}
        self.assertEqual(contract.validate_fields(values, grounded=True)['reasons'], [])
        self.assertNotIn('SubTotal', contract.REQUIRED_FIELDS)
        self.assertNotIn('TotalTax', contract.TARGET_FIELDS)
        self.assertEqual(contract.validate_fields(values)['status'], 'Datenextraktion fehlgeschlagen')
        values['InvoiceId'] = None
        self.assertEqual(contract.validate_fields(values, grounded=True)['status'], 'Pflichtfelder fehlen')

    def test_duplicates_only_completed_other_records_and_immutable(self):
        rows = [dict(RecordId='z', ProcessingStatus='Abgeschlossen', VendorName='EX-AMPLE.', InvoiceId='00-1'),
                dict(RecordId='a', ProcessingStatus='Abgeschlossen', VendorName='Example', InvoiceId='001'),
                dict(RecordId='new', ProcessingStatus='Abgeschlossen', VendorName='Example', InvoiceId='001'),
                dict(RecordId='0', ProcessingStatus='Vorgang gestartet', VendorName='Example', InvoiceId='001')]
        before = deepcopy(rows)
        result = contract.find_duplicate('new', 'ex ample', '0 0.1', rows)
        self.assertEqual(result['OriginalRecordId'], 'a')
        self.assertEqual(result['ProcessingStatus'], 'Duplikat erkannt')
        self.assertEqual(rows, before)
        self.assertIsNone(contract.find_duplicate('new', '', None, rows))
        self.assertIsNone(contract.find_duplicate('new', 'other', '001', rows))

    def test_unicode_and_leading_zero_boundaries(self):
        self.assertEqual(contract.duplicate_key('Caf\u0065\u0301\u00a0A\u2011B.', '00.1'),
                         contract.duplicate_key('CAFÉAB', '0-01'))
        self.assertNotEqual(contract.duplicate_key('A', '001'), contract.duplicate_key('A', '1'))
        self.assertNotEqual(contract.duplicate_key('A/B', '1'), contract.duplicate_key('AB', '1'))
        self.assertNotEqual(contract.duplicate_key('A', '1\u22122'), contract.duplicate_key('A', '12'))
        self.assertIsNone(contract.duplicate_key(' .-', '001'))

    def test_safe_filename_and_missing_values(self):
        result = contract.filing_path('2026-10-20', 'SYN-001', 'Example')
        self.assertEqual(result, '2026/10/20.10.2026_SYN-001_Example.pdf')
        self.assertNotIn('..', contract.filing_path('2026-10-20', 'A/B', '..'))
        with self.assertRaises(ValueError):
            contract.filing_path('2026-02-30', '001', 'Example')
        with self.assertRaises(ValueError):
            contract.filing_path('2026-10-20', None, 'Example')
        collision = contract.filing_path('2026-10-20', '001', 'Example')
        with self.assertRaises(ValueError):
            contract.filing_path('2026-10-20', '001', 'Example', existing={collision})
        self.assertNotEqual(collision, contract.filing_path('2026-10-20', '001', 'Example',
                            existing={collision}, record_id='case-2'))

    def test_stage_errors_no_general_technical_error(self):
        for stage in ('storage', 'extraction', 'validation', 'duplicate', 'filing', 'link', 'archive'):
            self.assertNotEqual(contract.failure_status(stage), 'Technischer Fehler')


def message(identifier='mail-1', attachments=None):
    if attachments is None:
        attachments = [{'id': 'a', 'name': 'invoice.pdf', 'content': b'%PDF-1.7 synthetic'}]
    return {'id': identifier, 'subject': '[POC-RECHNUNG] TC-01', 'attachments': attachments}


class IntakeTests(unittest.TestCase):
    def test_disabled_and_unmatched_mail_never_write(self):
        calls = []
        self.assertEqual(intake.process_message(message(), None, calls.append)['outcome'], 'disabled')
        item = message(); item['subject'] = 'ordinary mail'
        self.assertEqual(intake.process_message(item, None, calls.append, enabled=True,
                                               synthetic=True)['outcome'], 'ignored')
        self.assertEqual(calls, [])

    def test_save_all_then_archive_and_redelivery_no_duplicate_file(self):
        with workspace_temp() as folder:
            store = intake.DirectoryStore(folder)
            calls = []
            item = message(attachments=[{'id': 'a', 'name': 'one.pdf', 'content': b'%PDF-one'},
                                        {'id': 'b', 'name': 'two.PDF', 'content': b'%PDF-two'}])
            result = intake.process_message(item, store, calls.append, enabled=True, synthetic=True)
            self.assertEqual(result['outcome'], 'Erfolgreiche Archivierung')
            self.assertEqual(len(result['saved']), 2)
            self.assertEqual(calls, ['mail-1'])
            self.assertEqual(len(list(Path(folder).glob('*.pdf'))), 2)
            intake.process_message(item, store, lambda _: None, enabled=True, synthetic=True)
            self.assertEqual(len(list(Path(folder).glob('*.pdf'))), 2)

    def test_no_attachment_invalid_only_and_mixed_retain_mail(self):
        with workspace_temp() as folder:
            store = intake.DirectoryStore(folder)
            for attachments, expected in [([], 'Kein Anhang vorhanden'),
                    ([{'id': 'x', 'name': 'invoice.docx', 'content': b'x'}], 'Ungültiges Dateiformat'),
                    ([{'id': 'a', 'name': 'one.pdf', 'content': b'%PDF-one'},
                      {'id': 'x', 'name': 'other.docx', 'content': b'x'}], 'Ungültiges Dateiformat')]:
                calls = []
                r = intake.process_message(message(attachments=attachments), store, calls.append,
                                           enabled=True, synthetic=True)
                self.assertEqual(r['outcome'], expected)
                self.assertFalse(r['archived'])
                self.assertEqual(calls, [])

    def test_tc15_synthetic_failure_isolated_and_disabled_by_default(self):
        with workspace_temp() as folder:
            store = intake.DirectoryStore(folder)
            with self.assertRaises(ValueError):
                intake.process_message(message(), store, lambda _: None, enabled=True,
                                       synthetic=True, inject_attachment='a')
            failed = intake.process_message(message(), store, lambda _: None, enabled=True,
                      synthetic=True, test_mode=True, inject_attachment='a')
            valid = intake.process_message(message('mail-2'), store, lambda _: None,
                                           enabled=True, synthetic=True)
            self.assertEqual(failed['outcome'], 'Speicherung fehlgeschlagen')
            self.assertFalse(failed['archived'])
            self.assertTrue(valid['archived'])
            self.assertEqual(failed['errors'][0]['reason'], 'simulated_storage_failure')

    def test_partial_save_preserved_and_failed_port_never_archives(self):
        with workspace_temp() as folder:
            r = intake.process_message(message(attachments=[
                {'id': 'a', 'name': 'one.pdf', 'content': b'%PDF-one'},
                {'id': 'b', 'name': 'two.pdf', 'content': b'%PDF-two'}]),
                intake.DirectoryStore(folder), lambda _: self.fail('archive forbidden'),
                enabled=True, synthetic=True, test_mode=True, inject_attachment='a')
            self.assertEqual(len(r['saved']), 1)
            self.assertEqual(len(list(Path(folder).glob('*.pdf'))), 1)

    def test_same_transport_different_bytes_is_conflict(self):
        with workspace_temp() as folder:
            store = intake.DirectoryStore(folder)
            intake.process_message(message(), store, lambda _: None, enabled=True, synthetic=True)
            item = message(); item['attachments'][0]['content'] = b'%PDF-changed'
            r = intake.process_message(item, store, lambda _: self.fail('archive forbidden'),
                                       enabled=True, synthetic=True)
            self.assertEqual(r['outcome'], 'Speicherung fehlgeschlagen')

    def test_unverified_save_receipt_and_archive_failure(self):
        class BadStore:
            def save_once(self, *args): return {'id': 'x', 'sha256': 'wrong'}
        r = intake.process_message(message(), BadStore(), lambda _: self.fail('archive forbidden'),
                                   enabled=True, synthetic=True)
        self.assertFalse(r['archived'])
        with workspace_temp() as folder:
            def fail(_): raise RuntimeError('private internal error')
            r = intake.process_message(message(), intake.DirectoryStore(folder), fail,
                                       enabled=True, synthetic=True)
            self.assertEqual(r['outcome'], 'E-Mail nicht archivieren')
            self.assertNotIn('private internal error', str(r))


class NativeIntakeTests(unittest.TestCase):
    def storage_deployment_fixture(self):
        import deploy_intake_diagnostic as deployment
        import json
        config = {'dataverse_url': 'https://example.crm4.dynamics.com',
                  'source_site_url': 'https://example.sharepoint.com/sites/synthetic',
                  'source_folder_path': '/Documents/synthetic', 'test_sender': 'tester@example.test',
                  'connections': {'shared_office365': 'synthetic-outlook',
                                  'shared_sharepointonline': 'synthetic-sharepoint'},
                  'testers': [{'systemuserid': 'synthetic-test-user'}]}
        old = deployment.prepare(config)
        old['properties']['definition']['parameters']['EnableIntake']['defaultValue'] = True
        class Client:
            def __init__(self):
                self.workflow = {'workflowid': 'synthetic-flow', 'name': deployment.NAME,
                                 'statecode': 1, 'clientdata': json.dumps(old)}
                self.access = {'PrincipalAccesses': [{'Principal': {'ownerid': 'synthetic-test-user'},
                                                     'AccessMask': deployment.RIGHTS}]}
                self.writes = []
                self.reject_activation = False
            def call(self, method, path, payload=None):
                if method == 'GET':
                    return deepcopy(self.access if 'RetrieveShared' in path else self.workflow)
                self.writes.append(deepcopy(payload))
                if self.reject_activation and payload == {'statecode': 1}:
                    raise deployment.Blocked('synthetic_validation_rejection')
                self.workflow.update(payload)
                return {}
        return deployment, config, Client()

    def test_storage_deployment_preserves_backup_grants_and_idempotent_readback(self):
        deployment, config, client = self.storage_deployment_fixture()
        with workspace_temp() as folder:
            backup = Path(folder) / 'before.private.json'
            result = deployment.update_storage_probe(client, config, '/workflows(synthetic)', backup)
            self.assertEqual(result['workflow']['statecode'], 1)
            self.assertEqual(len(client.writes), 3)
            self.assertEqual(client.writes[0], {'statecode': 0})
            original = backup.read_bytes()
            deployment.update_storage_probe(client, config, '/workflows(synthetic)', backup)
            self.assertEqual(len(client.writes), 3)
            self.assertEqual(backup.read_bytes(), original)

    def test_storage_deployment_rejects_unexpected_definition_without_mutation(self):
        deployment, config, client = self.storage_deployment_fixture()
        client.workflow['clientdata'] = '{}'
        with workspace_temp() as folder:
            with self.assertRaisesRegex(deployment.Blocked, 'existing_definition_changed'):
                deployment.update_storage_probe(client, config, '/workflows(synthetic)', Path(folder)/'backup')
        self.assertEqual(client.writes, [])

    def test_storage_deployment_requires_existing_coowner_grants(self):
        deployment, config, client = self.storage_deployment_fixture()
        client.access = {'PrincipalAccesses': []}
        with workspace_temp() as folder:
            with self.assertRaisesRegex(deployment.Blocked, 'coowner_grants_not_fully_verified'):
                deployment.update_storage_probe(client, config, '/workflows(synthetic)', Path(folder)/'backup')
        self.assertEqual(client.writes, [])

    def test_storage_deployment_failure_leaves_backup_and_no_automatic_retry(self):
        deployment, config, client = self.storage_deployment_fixture()
        client.reject_activation = True
        with workspace_temp() as folder:
            backup = Path(folder)/'backup'
            with self.assertRaisesRegex(deployment.Blocked, 'synthetic_validation_rejection'):
                deployment.update_storage_probe(client, config, '/workflows(synthetic)', backup)
            self.assertTrue(backup.exists())
        self.assertEqual(client.workflow['statecode'], 0)
        self.assertEqual(len(client.writes), 3)

    def test_storage_probe_is_stopped_and_limited_to_one_synthetic_pdf(self):
        import build_intake_flow as native
        flow = native.create_storage_probe_flow()
        definition = flow['properties']['definition']
        self.assertEqual(flow['properties']['state'], 'Stopped')
        self.assertFalse(definition['parameters']['EnableIntake']['defaultValue'])
        serialized = __import__('json').dumps(flow)
        for forbidden in ('MoveV2', 'PostItem', 'PatchItem', 'DeleteFile', 'DIKey', 'LLMKey'):
            self.assertNotIn(forbidden, serialized)
        self.assertIn('T01_standard.pdf', serialized)
        self.assertIn('TC-01-STORAGE', serialized)
        self.assertIn('Only_create_after_404', serialized)
        self.assertIn('storage_readback_mismatch', serialized)
        def walk(actions):
            for name, item in actions.items():
                self.assertTrue(set(item.get('runAfter', {})).issubset(actions), name)
                if item['type'] == 'OpenApiConnection':
                    self.assertEqual(item['inputs']['retryPolicy'], {'type': 'none'})
                    self.assertIn('secureData', item['runtimeConfiguration'])
                walk(item.get('actions', {}))
                walk(item.get('else', {}).get('actions', {}))
        walk(definition['actions'])

    def test_dataverse_query_encoding_and_no_redirects(self):
        import deploy_intake_diagnostic as deployment
        client = object.__new__(deployment.Dataverse)
        client.origin = 'https://example.crm4.dynamics.com'
        client.token = 'synthetic-placeholder'
        client.events = []
        response = MagicMock()
        response.__enter__.return_value = response
        response.read.return_value = b'{"value":[]}'
        response.status = 200
        opener = MagicMock()
        opener.open.return_value = response
        with patch.object(deployment, 'build_opener', return_value=opener):
            client.call('GET', '/workflows?$filter=name eq x')
        request = opener.open.call_args.args[0]
        self.assertNotIn(' ', request.full_url)
        self.assertIn('%20', request.full_url)
        self.assertEqual(client.events, [{'method': 'GET', 'status': 200}])

    def test_initial_deployment_slice_contains_no_storage_or_mail_writes(self):
        import build_intake_flow as native
        flow = native.create_diagnostic_flow()
        serialized = __import__('json').dumps(flow)
        self.assertNotIn('CreateFile', serialized)
        self.assertNotIn('MoveV2', serialized)
        self.assertNotIn('PostItem', serialized)
        self.assertNotIn('RegisterId', serialized)
        self.assertIn('GetFolderMetadataByPath', serialized)
        self.assertFalse(flow['properties']['definition']['parameters']['EnableIntake']['defaultValue'])

    def test_native_flow_is_stopped_and_has_no_inference(self):
        import build_intake_flow as native
        flow = native.create_intake_flow()['properties']
        self.assertEqual(flow['state'], 'Stopped')
        definition = flow['definition']
        self.assertFalse(definition['parameters']['EnableIntake']['defaultValue'])
        self.assertFalse(definition['parameters']['EnableFaultSimulation']['defaultValue'])
        trigger = definition['triggers']['Synthetic_inbox']['inputs']['parameters']
        self.assertEqual(trigger['folderPath'], 'Inbox')
        self.assertFalse(trigger['fetchOnlyWithAttachment'])
        self.assertEqual(trigger['subjectFilter'], '[POC-RECHNUNG] TC-')
        serialized = __import__('json').dumps(flow)
        self.assertNotIn('DIKey', serialized)
        self.assertNotIn('LLMKey', serialized)
        self.assertIn('MoveV2', serialized)
        self.assertIn('GetFileContentByPath', serialized)

    def test_current_schema_keeps_missing_invoice_number_nullable(self):
        import build_intake_flow as native
        columns = {c['name']: c for c in native.current_register_schema()['columns']}
        self.assertFalse(columns['InvoiceId']['required'])
        self.assertIn('number', columns['InvoiceTotal'])
        self.assertIn('OriginalRecordId', columns)
        self.assertNotIn('SubTotal', columns)
        self.assertNotIn('TotalTax', columns)
        self.assertNotIn('Technischer Fehler', columns['ProcessingStatus']['choice']['choices'])

    def test_dependencies_and_failure_branches(self):
        import build_intake_flow as native
        definition = native.create_intake_flow()['properties']['definition']
        def walk(actions, root=False):
            for name, action in actions.items():
                self.assertTrue(set(action.get('runAfter', {})).issubset(actions), name)
                if not root:
                    self.assertNotEqual(action['type'], 'InitializeVariable')
                if action['type'] == 'OpenApiConnection':
                    self.assertEqual(action['inputs']['retryPolicy'], {'type': 'none'})
                    self.assertIn('secureData', action['runtimeConfiguration'])
                elif action['type'] == 'Compose':
                    self.assertNotIn('outputs', action.get('runtimeConfiguration', {}).get('secureData', {}).get('properties', []))
                walk(action.get('actions', {}))
                walk(action.get('else', {}).get('actions', {}))
        walk(definition['actions'], root=True)


if __name__ == '__main__':
    unittest.main()
