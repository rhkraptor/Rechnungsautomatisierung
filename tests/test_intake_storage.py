"""Offline first-intake safety and transition tests; no cloud requests."""
from copy import deepcopy
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import uuid

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
import deploy_intake_storage as deployment
from build_intake_flow import create_intake_storage_flow, create_intake_archive_flow
from deploy_intake_diagnostic import prepare,RIGHTS,NAME
from deploy_register_setup import prepare_setup
from extract_invoice import Blocked


def config():
    return {'dataverse_url':'https://example.crm4.dynamics.com','environment_name':'synthetic',
            'source_site_url':'https://example.sharepoint.com/personal/source',
            'source_folder_path':'/Documents/synthetic',
            'register_site_url':'https://example.sharepoint.com/personal/register',
            'register_id':str(uuid.uuid4()),'test_sender':'tester@example.test',
            'connections':{'shared_office365':'synthetic-outlook','shared_sharepointonline':'synthetic-sharepoint'},
            'testers':[{'systemuserid':'synthetic-tester'}]}


class IntakeStorageTests(unittest.TestCase):
    def test_archive_candidate_is_disabled_and_only_after_all_verified_receipts(self):
        props=create_intake_archive_flow()['properties']
        self.assertEqual(props['state'],'Stopped')
        definition=props['definition']
        for flag in ('EnableIntake','EnableArchival','ArchiveTargetVerified'):
            self.assertFalse(definition['parameters'][flag]['defaultValue'])
        root=definition['actions']['Enabled']['actions']['Intake_register_identity']['actions']
        result=root['Intake_result']
        self.assertIn("equals(length(variables('Errors')),0)",result['expression'])
        self.assertIn("equals(variables('Saved'),length(",result['expression'])
        self.assertEqual(result['runAfter'],{'Each_attachment':['Succeeded','Failed','TimedOut']})
        gate=result['actions']['Archival_authorized']
        self.assertIn("parameters('ArchiveTargetVerified')",gate['expression'])
        self.assertIn('Intake_receipt',gate['else']['actions'])
        self.assertNotIn('Archival_authorized',result['else']['actions'])
        move=gate['actions']['Move_email']
        self.assertEqual(move['inputs']['host']['operationId'],'MoveV2')
        self.assertEqual(move['inputs']['retryPolicy'],{'type':'none'})
        self.assertEqual(gate['actions']['Archive_failure']['runAfter'],{'Move_email':['Failed','TimedOut']})
        def walk(actions,depth=1):
            for name,item in actions.items():
                self.assertLessEqual(depth,8,name)
                self.assertTrue(set(item.get('runAfter',{})).issubset(actions),name)
                walk(item.get('actions',{}),depth+1);walk(item.get('else',{}).get('actions',{}),depth+1)
        walk(definition['actions'])

    def setUp(self):
        folder=ROOT/'private'/'test-temp';folder.mkdir(parents=True,exist_ok=True)
        self.temp=tempfile.TemporaryDirectory(dir=folder)
        self.addCleanup(self.temp.cleanup)
        self.folder=Path(self.temp.name)
        self.config=config()

    def test_candidate_has_no_latent_mail_move_or_inference(self):
        flow=create_intake_storage_flow()['properties']
        self.assertEqual(flow['state'],'Stopped')
        self.assertFalse(flow['definition']['parameters']['EnableIntake']['defaultValue'])
        self.assertEqual(flow['definition']['triggers']['Synthetic_inbox']['inputs']['parameters']['subjectFilter'],
                         '[POC-RECHNUNG] TC-11 INTAKE')
        self.assertNotIn('ArchiveFolderId',flow['definition']['parameters'])
        found={}
        def walk(actions,depth=1):
            for name,item in actions.items():
                found[name]=item
                self.assertLessEqual(depth,8,name)
                self.assertTrue(set(item.get('runAfter',{})).issubset(actions),name)
                self.assertNotEqual(item['type'],'Http')
                if item['type']=='OpenApiConnection':
                    self.assertNotIn(item['inputs']['host']['operationId'],('MoveV2','DeleteFile'))
                    self.assertEqual(item['inputs']['retryPolicy'],{'type':'none'})
                    self.assertIn('secureData',item['runtimeConfiguration'])
                walk(item.get('actions',{}),depth+1);walk(item.get('else',{}).get('actions',{}),depth+1)
        walk(flow['definition']['actions'])
        self.assertIn('Intake_register_identity',found)
        self.assertEqual(found['Read_saved_receipt']['runAfter'],{'Save_source_receipt':['Succeeded']})
        self.assertIn('Count_saved',found['Verify_saved_receipt']['actions'])
        self.assertFalse(found['Intake_receipt']['inputs']['source_digest_verified'])
        self.assertIn('attachment_identity_exceeds_register_limit',str(found['Transport_id_too_long']))

    def test_receipt_updates_require_row_version_and_preserve_business_fields(self):
        found={}
        def walk(actions):
            for name,item in actions.items():
                found[name]=item
                walk(item.get('actions',{}));walk(item.get('else',{}).get('actions',{}))
        walk(create_intake_storage_flow()['properties']['definition']['actions'])
        self.assertIn('Reset_etag',found)
        self.assertIn('CurrentCase',found['Verify_case_version']['expression'])
        self.assertIn('CurrentETag',found['Verify_case_version']['expression'])
        self.assertEqual(found['Save_file_if_identified']['expression'],"@variables('CaseReady')")
        self.assertEqual(found['Save_receipt_if_verified']['expression'],"@variables('SourceReady')")
        for name in ('Save_source_receipt','Record_storage_failure'):
            params=found[name]['inputs']['parameters']
            self.assertEqual(params['parameters/headers']['IF-MATCH'],"@variables('CurrentETag')")
            self.assertEqual(params['parameters/headers']['X-HTTP-Method'],'MERGE')
            for field in ('ProcessingStatus','InvoiceTotal','VendorName','InvoiceId'):
                self.assertNotIn(field,params['parameters/body'])
        self.assertEqual(json.loads(found['Record_storage_failure']['inputs']['parameters']['parameters/body']),
                         {'ErrorReason':'storage_operation_failed'})

    def test_binding_enables_only_requested_intake_and_preserves_no_archive_scope(self):
        stopped=deployment.prepare_intake(self.config)
        active=deployment.prepare_intake(self.config,enabled=True)
        for key in ('EnableIntake','StorageReadWriteVerified','CaseLedgerVerified'):
            self.assertFalse(stopped['properties']['definition']['parameters'][key]['defaultValue'])
            self.assertTrue(active['properties']['definition']['parameters'][key]['defaultValue'])
        self.assertFalse(active['properties']['definition']['parameters']['EnableFaultSimulation']['defaultValue'])
        self.assertNotIn('MoveV2',json.dumps(active))
        with self.assertRaises(ValueError):
            deployment.prepare_intake(dict(self.config,register_id='not-a-guid'))

    def proof(self):
        def save(name,value):
            path=self.folder/(name+'.json');path.write_text(json.dumps(value),encoding='utf-8')
            return path.relative_to(ROOT).as_posix()
        def actions(names):
            return {'runs':[{'status':'Succeeded','actions':[{'name':n,'status':'Succeeded'} for n in names]}]}
        source=prepare(self.config,storage_probe=True)
        register=prepare_setup(self.config,purpose='check',enabled=True)
        self.config['intake_proof']={
            'source_actions':save('source-actions',actions(['Storage_receipt','Compare_bytes','Read_back'])),
            'register_actions':save('register-actions',actions(['Register_check_receipt','Compare_test_row','Verify_list_identity'])),
            'source_definition':save('source-definition',{'workflow':{'clientdata':json.dumps(source)}}),
            'register_definition':save('register-definition',{'clientdata':json.dumps(register)})}

    def test_receipt_proof_requires_successful_actions_and_matching_targets(self):
        self.proof()
        deployment.require_verified_targets(self.config)
        with self.assertRaisesRegex(Blocked,'storage_proof_binding_mismatch'):
            deployment.require_verified_targets(dict(self.config,source_folder_path='/different'))
        with self.assertRaisesRegex(Blocked,'register_proof_binding_mismatch'):
            deployment.require_verified_targets(dict(self.config,register_id=str(uuid.uuid4())))
        path=deployment.private_path(self.config['intake_proof']['source_actions'])
        path.write_text('{"runs": [{"status": "Succeeded", "actions": []}]}')
        with self.assertRaisesRegex(Blocked,'native_storage_proof_missing'):
            deployment.require_verified_targets(self.config)
        with self.assertRaisesRegex(Blocked,'evidence_or_state_must_remain'):
            deployment.private_path('../outside.json')

    def client(self):
        initial=prepare(self.config,storage_probe=True)
        initial['properties']['definition']['parameters']['EnableIntake']['defaultValue']=True
        class Client:
            def __init__(self):
                self.current={'name':NAME,'statecode':1,'clientdata':json.dumps(initial)}
                self.access={'PrincipalAccesses':[{'Principal':{'ownerid':'synthetic-tester'},'AccessMask':RIGHTS}]}
                self.writes=[]
                self.fail_activation=False
            def call(self,method,path,payload=None):
                if method=='GET':return deepcopy(self.access if 'RetrieveShared' in path else self.current)
                self.writes.append(deepcopy(payload))
                if self.fail_activation and payload=={'statecode':1}:
                    raise Blocked('synthetic_activation_rejection')
                self.current.update(payload)
                return {}
        return Client()

    def test_transition_preserves_backup_grants_and_idempotent_readback(self):
        client=self.client();candidate=deployment.prepare_intake(self.config,enabled=True)
        backup=self.folder/'before.json'
        result=deployment.apply_existing(client,self.config,'/workflows(synthetic)',backup,candidate)
        self.assertEqual(result['workflow']['statecode'],1)
        self.assertEqual(len(client.writes),3)
        original=backup.read_bytes()
        deployment.apply_existing(client,self.config,'/workflows(synthetic)',backup,candidate)
        self.assertEqual(len(client.writes),3)
        self.assertEqual(backup.read_bytes(),original)

    def test_unknown_definition_or_missing_grants_cannot_be_updated(self):
        candidate=deployment.prepare_intake(self.config,enabled=True)
        for failure in ('definition','grants'):
            client=self.client()
            if failure=='definition':client.current['clientdata']='{}'
            else:client.access={'PrincipalAccesses':[]}
            with self.assertRaises(Blocked):
                deployment.apply_existing(client,self.config,'/workflows(synthetic)',self.folder/'backup.json',candidate)
            self.assertEqual(client.writes,[])

    def test_activation_failure_keeps_backup_and_never_automatically_retries(self):
        client=self.client();client.fail_activation=True
        candidate=deployment.prepare_intake(self.config,enabled=True)
        backup=self.folder/'backup.json'
        with self.assertRaisesRegex(Blocked,'synthetic_activation_rejection'):
            deployment.apply_existing(client,self.config,'/workflows(synthetic)',backup,candidate)
        self.assertTrue(backup.exists())
        self.assertEqual(client.current['statecode'],0)
        self.assertEqual(len(client.writes),3)

    def test_default_command_prepares_without_authentication(self):
        path=self.folder/'config.private.json';path.write_text(json.dumps(self.config))
        with patch.object(sys,'argv',['test','--config',str(path)]),patch.object(deployment,'Dataverse') as client,redirect_stdout(StringIO()):
            self.assertEqual(deployment.main(),0)
            client.assert_not_called()


if __name__=='__main__':
    unittest.main()
