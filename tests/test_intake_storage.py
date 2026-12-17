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
import deploy_execution_control as execution_control
from build_intake_flow import create_intake_storage_flow, create_intake_archive_flow
from build_execution_control import create_control_setup_flow, create_versioned_intake_flow, create_budget_diagnostic_flow
from build_execution_control import create_readiness_flow, create_versioned_archival_flow
from build_execution_control import create_budget_proof_flow
from build_workflow2 import create_budget_initialize_flow, create_source_preflight_flow
from build_workflow2 import create_source_backfill_flow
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
    def test_versioned_archival_retains_original_source_receipts_and_defaults_off(self):
        candidate = create_versioned_archival_flow()['properties']
        original = create_versioned_intake_flow()['properties']
        self.assertEqual(candidate['state'], 'Stopped')
        definition = candidate['definition']
        for flag in ('EnableArchival', 'ArchiveTargetVerified'):
            self.assertFalse(definition['parameters'][flag]['defaultValue'])
        original_actions = deepcopy(original['definition']['actions'])
        proposed_actions = deepcopy(definition['actions'])
        root = lambda a: a['Enabled']['actions']['Intake_register_identity']['actions']['Intake_result']
        proposed = root(proposed_actions)
        archive = proposed['actions'].pop('Archival_authorized')
        proposed['actions']['Intake_receipt'] = archive['else']['actions']['Intake_receipt']
        self.assertEqual(proposed_actions, original_actions)
        self.assertIn('source_verification', archive['else']['actions']['Intake_receipt']['inputs'])
        self.assertIn('Each_attachment', root(original_actions)['expression'])
        self.assertIn("length(variables('Errors')),0", root(original_actions)['expression'])

    def test_archival_receipt_requires_destination_readback_and_failed_move_never_retries(self):
        flow = create_versioned_archival_flow()['properties']['definition']
        found = {}
        def walk(actions, depth=1):
            for name, value in actions.items():
                self.assertLessEqual(depth, 8, name)
                self.assertTrue(set(value.get('runAfter', {})).issubset(actions), name)
                self.assertNotIn(name, found, name)
                found[name] = value
                if value['type'] == 'OpenApiConnection':
                    self.assertEqual(value['inputs']['retryPolicy'], {'type': 'none'})
                    self.assertIn('secureData', value['runtimeConfiguration'])
                    self.assertNotIn(value['inputs']['host']['operationId'], ('AnalyzeDocumentV40', 'RefineInvoice', 'DeleteFile'))
                walk(value.get('actions', {}), depth + 1)
                walk(value.get('else', {}).get('actions', {}), depth + 1)
        walk(flow['actions'])
        self.assertEqual(found['Read_archived_message']['runAfter'], {'Move_email': ['Succeeded']})
        self.assertEqual(found['Read_archived_message']['inputs']['parameters']['Method'], 'GET')
        self.assertIn('parentFolderId', found['Verify_archive_destination']['expression'])
        self.assertIn("parameters('ArchiveFolderId')", found['Verify_archive_destination']['expression'])
        self.assertEqual(found['Archive_receipt']['inputs']['outcome'], 'destination_readback_verified')
        self.assertEqual(found['Archive_read_failed']['runAfter'], {'Read_archived_message': ['Failed', 'TimedOut']})
        self.assertEqual(found['Archive_failure']['runAfter'], {'Move_email': ['Failed', 'TimedOut']})

    def test_source_backfill_checks_exact_mail_bytes_and_only_patches_receipt(self):
        flow=create_source_backfill_flow()['properties'];found={}
        self.assertEqual(flow['state'],'Stopped')
        self.assertFalse(flow['definition']['parameters']['EnableSourceReceipt']['defaultValue'])
        def walk(actions,depth=1):
            for name,item in actions.items():
                found[name]=item
                self.assertLessEqual(depth,8,name)
                self.assertTrue(set(item.get('runAfter',{})).issubset(actions),name)
                if item['type']=='OpenApiConnection':
                    self.assertNotIn(item['inputs']['host']['operationId'],('CreateFile','MoveV2','PostItem'))
                    self.assertEqual(item['inputs']['retryPolicy'],{'type':'none'})
                walk(item.get('actions',{}),depth+1);walk(item.get('else',{}).get('actions',{}),depth+1)
        walk(flow['definition']['actions'])
        self.assertIn('internetMessageId eq',found['Find_original_message']['inputs']['parameters']['Uri'])
        self.assertIn("parameters('TestSender')",found['Original_message_verified']['expression'])
        self.assertIn('Get_original_attachment',found['Original_and_source_verified']['expression'])
        payload=found['Save_receipt']['inputs']['parameters']
        self.assertEqual(payload['parameters/headers']['X-HTTP-Method'],'MERGE')
        self.assertIn('Read_case',payload['parameters/headers']['IF-MATCH'])
        self.assertIn("'RawJson'",payload['parameters/body'])
        self.assertNotIn('SourceState',payload['parameters/body'])
        self.assertIn('Receipt_verified',found)
        self.assertIn('Check_original_bytes_failed',found)
        self.assertIn('Check_before_identity_failed',found)
        self.assertEqual(found['Check_original_bytes_failed']['inputs'],False)
        self.assertEqual(found['Original_and_source_verified']['runAfter'],{'Source_checks':['Succeeded']})

    def test_native_proof_requires_successful_receipts_stale_rejection_and_exact_bindings(self):
        self.config['execution_proof']={}
        for purpose,names in (
                ('readiness',['Read_archive_folder','Metadata_verified','Readiness_receipt']),
                ('budget-proof',['Control_verified','Reservation_verified','Stale_write_rejected',
                                 'Durable_reservation_intact','Budget_proof_receipt'])):
            prefix='readiness' if purpose=='readiness' else 'budget'
            actions=[{'name':n,'status':'Succeeded'} for n in names]
            if purpose=='budget-proof':actions.append({'name':'Stale_write','status':'Failed','code':'PreconditionFailed'})
            doc,_=execution_control.prepare_helper(self.config,purpose,enabled=True)
            for kind,value in (('actions',{'runs':[{'status':'Succeeded','actions':actions}]}),
                               ('definition',{'statecode':1,'clientdata':json.dumps(doc)})):
                path=self.folder/(prefix+'-'+kind+'.json');path.write_text(json.dumps(value))
                self.config['execution_proof'][prefix+'_'+kind]=path.relative_to(ROOT).as_posix()
        execution_control.require_native_execution_proof(self.config)
        with self.assertRaisesRegex(Blocked,'native_readiness_proof_binding_mismatch'):
            execution_control.require_native_execution_proof(dict(self.config,source_site_url='https://example.sharepoint.com/personal/other'))
        path=ROOT/self.config['execution_proof']['budget_actions']
        data=json.loads(path.read_text());data['runs'][0]['actions'][-1]['code']='Other'
        path.write_text(json.dumps(data))
        with self.assertRaisesRegex(Blocked,'native_budget_proof_not_passed'):
            execution_control.require_native_execution_proof(self.config)

    def test_workflow2_candidates_require_original_ref_and_default_no_auth(self):
        self.config['authorization_reference']='synthetic-original-budget'
        path=self.folder/'workflow2.private.json';path.write_text(json.dumps(self.config))
        for purpose in ('budget-initialize','source-preflight','source-backfill'):
            with patch.object(sys,'argv',['test','--config',str(path),'--purpose',purpose]),patch.object(execution_control,'Dataverse') as client,redirect_stdout(StringIO()):
                self.assertEqual(execution_control.main(),0)
                client.assert_not_called()
            if purpose!='source-backfill':
                with self.assertRaisesRegex(Blocked,'original_authorization_reference_required'):
                    execution_control.prepare_helper(dict(self.config,authorization_reference='diagnostic:other'),purpose)

    def test_workflow2_preflight_brackets_source_and_never_reserves_or_calls_ai(self):
        flow=create_source_preflight_flow()['properties']
        self.assertEqual(flow['state'],'Stopped')
        self.assertFalse(flow['definition']['parameters']['EnablePreflight']['defaultValue'])
        found={}
        def walk(actions,depth=1):
            for name,item in actions.items():
                found[name]=item
                self.assertLessEqual(depth,8,name)
                self.assertTrue(set(item.get('runAfter',{})).issubset(actions),name)
                if item['type']=='OpenApiConnection':
                    self.assertIn(item['inputs']['host']['operationId'],('HttpRequest','GetItems','GetFileMetadata','GetFileContent'))
                    self.assertEqual(item['inputs']['retryPolicy'],{'type':'none'})
                    if item['inputs']['host']['operationId']=='HttpRequest':
                        self.assertEqual(item['inputs']['parameters']['parameters/method'],'GET')
                self.assertNotEqual(item['type'],'Http')
                walk(item.get('actions',{}),depth+1);walk(item.get('else',{}).get('actions',{}),depth+1)
        walk(flow['definition']['actions'])
        self.assertEqual(found['Read_source_after']['runAfter'],{'Read_source_bytes':['Succeeded']})
        self.assertIn('Read_source_before',found['Verified_source']['expression'])
        self.assertIn('Read_source_after',found['Verified_source']['expression'])
        self.assertIn('Read_source_bytes',found['Verified_source']['expression'])
        self.assertEqual(found['Workflow2_preflight_receipt']['inputs']['reservations_created'],0)
        self.assertFalse(found['Workflow2_preflight_receipt']['inputs']['extraction_completed'])

    def test_canonical_initializer_cannot_reset_existing_or_raise_approved_limits(self):
        flow=create_budget_initialize_flow()['properties']
        self.assertEqual(flow['state'],'Stopped')
        params=flow['definition']['parameters']
        self.assertFalse(params['EnableInitialization']['defaultValue'])
        self.assertFalse(params['OriginalAuthorizationVerified']['defaultValue'])
        found={}
        def walk(actions):
            for name,item in actions.items():
                found[name]=item
                self.assertTrue(set(item.get('runAfter',{})).issubset(actions),name)
                walk(item.get('actions',{}));walk(item.get('else',{}).get('actions',{}))
        walk(flow['definition']['actions'])
        self.assertEqual(found['Seed_document']['inputs']['limits'],{'di':5,'gpt':5})
        self.assertEqual(found['Seed_document']['inputs']['attempts'],[])
        self.assertNotIn('Create_canonical_budget',found['Create_once']['else']['actions'])
        self.assertIn('Seed_verified',found)
        self.assertNotIn('MERGE',json.dumps(flow))
        self.assertNotIn('MoveV2',json.dumps(flow))

    def test_versioned_intake_transition_accepts_only_known_storage_and_keeps_coowners(self):
        client=self.client()
        client.current['clientdata']=json.dumps(deployment.prepare_intake(self.config,enabled=True))
        candidate=deployment.prepare_intake(self.config,enabled=True,source_version=True)
        result=deployment.apply_existing(client,self.config,'/workflows(synthetic)',self.folder/'version-backup.json',
                                         candidate,source_version=True)
        self.assertEqual(result['workflow']['statecode'],1)
        self.assertEqual(json.loads(result['workflow']['clientdata']),candidate)
        self.assertEqual(result['shared_access'],client.access)
        self.assertNotIn('MoveV2',json.dumps(candidate))
        with self.assertRaisesRegex(Blocked,'unexpected_source_version_candidate'):
            deployment.apply_existing(client,self.config,'/workflows(synthetic)',self.folder/'other.json',
                                      {},source_version=True)

    def test_decoded_size_upgrade_preserves_prior_definition_and_rejects_drift(self):
        client=self.client()
        candidate=deployment.prepare_intake(self.config,enabled=True,source_version=True)
        previous=deployment.previous_size_definition(candidate)
        self.assertNotEqual(candidate,previous)
        backup=self.folder/'receipt-backup.json'
        drift=deployment.previous_size_definition(candidate)
        drift['properties']['definition']['parameters']['TestSender']['defaultValue']='changed'
        client.current['clientdata']=json.dumps(drift)
        with self.assertRaisesRegex(Blocked,'unexpected_intake_definition'):
            deployment.apply_existing(client,self.config,'/workflows(synthetic)',backup,candidate,source_version=True)
        self.assertFalse(backup.exists())
        client.current['clientdata']=json.dumps(previous)
        result=deployment.apply_existing(client,self.config,'/workflows(synthetic)',backup,candidate,source_version=True)
        self.assertEqual(json.loads(json.loads(backup.read_text())['workflow']['clientdata']),previous)
        self.assertEqual(json.loads(result['workflow']['clientdata']),candidate)
        self.assertEqual(result['shared_access'],client.access)

    def test_budget_proof_is_one_time_diagnostic_with_expected_412_and_no_live_seed(self):
        flow=create_budget_proof_flow()['properties']
        self.assertEqual(flow['state'],'Stopped')
        self.assertFalse(flow['definition']['parameters']['EnableBudgetDiagnostic']['defaultValue'])
        found={}
        def walk(actions,depth=1):
            for name,item in actions.items():
                found[name]=item
                self.assertLessEqual(depth,8,name)
                self.assertTrue(set(item.get('runAfter',{})).issubset(actions),name)
                walk(item.get('actions',{}),depth+1);walk(item.get('else',{}).get('actions',{}),depth+1)
        walk(flow['definition']['actions'])
        self.assertIn('diagnostic:conditional-update-v1',flow['definition']['actions']['Enabled']['expression'])
        row=found['Create_diagnostic_row']['inputs']['parameters']
        self.assertEqual(row['item']['LedgerKey'],'budget:diagnostic:conditional-update-v1')
        self.assertEqual(set(row['item']),{'Title','LedgerKey','LedgerJson'})
        self.assertNotIn('Create_diagnostic_row',found['One_time_diagnostic']['else']['actions'])
        self.assertIn('412',found['Stale_write_rejected']['expression'])
        headers=found['Stale_write']['inputs']['parameters']['parameters/headers']
        self.assertIn('Read_budget',headers['IF-MATCH'])
        self.assertNotEqual(headers['IF-MATCH'],'*')
        self.assertEqual(found['Stale_write']['inputs']['retryPolicy'],{'type':'none'})
        self.assertIn('Read_after_stale',found)
        self.assertFalse(found['Budget_proof_receipt']['inputs']['live_budget_changed'])
        content=json.dumps(flow)
        self.assertNotIn('MoveV2',content)
        self.assertNotIn('prebuilt-invoice',content)

    def test_control_apply_reads_back_exact_definition_and_rejects_unknown_helpers(self):
        document,name=execution_control.prepare_helper(self.config,'readiness',enabled=True)
        config=self.config
        class Client:
            def __init__(self):self.current=None;self.writes=[]
            def call(self,method,path,payload=None):
                if method=='GET':
                    if path.startswith('/connectionreferences'):
                        api='shared_office365' if 'office365' in path else 'shared_sharepointonline'
                        return {'value':[{'connectionid':config['connections'][api],
                            'connectorid':'/providers/Microsoft.PowerApps/apis/'+api}]}
                    if path.startswith('/workflows?'):return {'value':[] if self.current is None else [deepcopy(self.current)]}
                    return deepcopy(self.current)
                self.writes.append(method)
                if method=='POST':self.current=deepcopy(payload)
                else:self.current.update(payload)
                return {}
        client=Client();path='/workflows('+str(uuid.uuid4())+')'
        with self.assertRaisesRegex(Blocked,'repair_target_missing'):
            execution_control.apply_helper(client,self.config,path,document,name,previous={})
        self.assertEqual(client.writes,[])
        actual=execution_control.apply_helper(client,self.config,path,document,name)
        self.assertEqual(actual['statecode'],1)
        self.assertEqual(client.writes,['POST','PATCH'])
        execution_control.apply_helper(client,self.config,path,document,name)
        self.assertEqual(client.writes,['POST','PATCH'])
        client.current['clientdata']='{}'
        with self.assertRaisesRegex(Blocked,'unexpected_helper_definition'):
            execution_control.apply_helper(client,self.config,path,document,name)
        self.assertEqual(client.writes,['POST','PATCH'])
        client.current['statecode']=0
        execution_control.apply_helper(client,self.config,path,document,name,previous={})
        self.assertEqual(client.writes,['POST','PATCH','PATCH','PATCH'])
        self.assertEqual(json.loads(client.current['clientdata']),document)
        client.current['clientdata']='{}'
        with self.assertRaisesRegex(Blocked,'known_helper_must_be_stopped_before_repair'):
            execution_control.apply_helper(client,self.config,path,document,name,previous={})
        with self.assertRaisesRegex(Blocked,'unexpected_helper_definition'):
            execution_control.apply_helper(client,self.config,path,document,name,previous={'different':True})
        self.assertEqual(client.writes,['POST','PATCH','PATCH','PATCH'])

    def test_control_preparation_has_no_auth_and_binds_only_existing_references(self):
        path=self.folder/'config.private.json';path.write_text(json.dumps(self.config))
        self.config['register_site_url']='https://example.sharepoint.com/personal/register'
        for purpose in ('setup','readiness','budget-proof'):
            with patch.object(sys,'argv',['test','--config',str(path),'--purpose',purpose]),patch.object(execution_control,'Dataverse') as client,redirect_stdout(StringIO()):
                self.assertEqual(execution_control.main(),0)
                client.assert_not_called()
            document,_=execution_control.prepare_helper(self.config,purpose)
            for ref in document['properties']['connectionReferences'].values():
                self.assertIn(ref['connection']['name'],self.config['connections'].values())

    def test_readiness_probe_is_metadata_only_and_disabled(self):
        flow=create_readiness_flow()['properties']
        self.assertEqual(flow['state'],'Stopped')
        self.assertFalse(flow['definition']['parameters']['EnableReadiness']['defaultValue'])
        def walk(actions):
            for name,item in actions.items():
                self.assertTrue(set(item.get('runAfter',{})).issubset(actions),name)
                if item['type']=='OpenApiConnection':
                    params=item['inputs']['parameters'];operation=item['inputs']['host']['operationId']
                    self.assertIn(operation,('HttpRequest','GetItems','GetFileMetadataByPath'))
                    if operation=='HttpRequest':self.assertEqual(params['Method'],'GET')
                    self.assertEqual(item['inputs']['retryPolicy'],{'type':'none'})
                walk(item.get('actions',{}));walk(item.get('else',{}).get('actions',{}))
        walk(flow['definition']['actions'])

    def test_native_budget_diagnostic_is_separate_disabled_and_version_conditional(self):
        flow=create_budget_diagnostic_flow()['properties']
        self.assertEqual(flow['state'],'Stopped')
        self.assertFalse(flow['definition']['parameters']['EnableBudgetDiagnostic']['defaultValue'])
        root=flow['definition']['actions']['Enabled']
        self.assertIn("'diagnostic:'",root['expression'])
        actions=root['actions'];guard=actions['Budget_gate']
        self.assertIn("less(length(body('Service_used')),5)",guard['expression'])
        self.assertIn("equals(length(body('Case_used')),0)",guard['expression'])
        reserve=guard['actions']['Save_budget']
        self.assertIn('Read_budget',reserve['inputs']['parameters']['parameters/headers']['IF-MATCH'])
        self.assertEqual(reserve['inputs']['parameters']['parameters/headers']['X-HTTP-Method'],'MERGE')
        self.assertEqual(reserve['inputs']['retryPolicy'],{'type':'none'})
        self.assertIn('Read_reservation',guard['actions'])
        self.assertIn('Reserved_receipt',guard['actions']['Reservation_verified']['actions'])
        self.assertIn('1024',str(guard['actions']['Reservation']))
        self.assertNotIn('PostItem',json.dumps(flow))
        self.assertNotIn('MoveV2',json.dumps(flow))
        def walk(items,depth=1):
            for name,item in items.items():
                self.assertLessEqual(depth,8,name)
                self.assertTrue(set(item.get('runAfter',{})).issubset(items),name)
                walk(item.get('actions',{}),depth+1);walk(item.get('else',{}).get('actions',{}),depth+1)
        walk(flow['definition']['actions'])

    def test_native_source_candidate_brackets_bytes_and_preserves_existing_raw_data(self):
        found={}
        def walk(actions,depth=1):
            for name,item in actions.items():
                found[name]=item
                self.assertLessEqual(depth,8,name)
                self.assertTrue(set(item.get('runAfter',{})).issubset(actions),name)
                walk(item.get('actions',{}),depth+1);walk(item.get('else',{}).get('actions',{}),depth+1)
        flow=create_versioned_intake_flow()['properties']
        self.assertEqual(flow['state'],'Stopped')
        walk(flow['definition']['actions'])
        self.assertEqual(found['Read_back']['runAfter'],{'Read_source_version_before':['Succeeded']})
        self.assertIn("body('Read_source_version_before')?['ETag']",found['Receipt_identity']['expression'])
        self.assertIn("body('Read_case_version')?['RawJson']",found['Source_version_receipt']['inputs'])
        self.assertIn("'RawJson'",found['Save_source_receipt']['inputs']['parameters']['parameters/body'])
        self.assertIn("['sourceReceipt']",found['Verify_saved_receipt']['expression'])
        self.assertFalse(found['Intake_receipt']['inputs']['source_digest_verified'])
        self.assertNotIn('MoveV2',json.dumps(flow))

    def test_control_setup_defaults_disabled_and_never_seeds_budget(self):
        flow=create_control_setup_flow()['properties']
        self.assertEqual(flow['state'],'Stopped')
        self.assertFalse(flow['definition']['parameters']['EnableSetup']['defaultValue'])
        self.assertFalse(flow['definition']['parameters']['AllowRegisterCreation']['defaultValue'])
        content=json.dumps(flow)
        self.assertIn('INV-POC-Execution-Control',content)
        self.assertIn('EnforceUniqueValues',content)
        self.assertNotIn('PostItem',content)
        self.assertNotIn('LedgerJson":"',content)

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
