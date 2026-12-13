"""Offline preparation only: no provisioning, mail or paid service calls."""
from copy import deepcopy
from pathlib import Path
import sys
import json
import tempfile
import uuid
import unittest
from unittest.mock import patch
from contextlib import redirect_stdout
from io import StringIO
import xml.etree.ElementTree as ET

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import build_register_setup as setup
from build_intake_flow import current_register_schema, create_intake_flow
from extract_invoice import Blocked


def snapshot():
    return {'value':[{'InternalName':c['name'], 'TypeAsString':ET.fromstring(setup.field_xml(c)).get('Type'),
                      'Required':bool(c.get('required')), 'Indexed':bool(c.get('indexed')), 'ReadOnlyField':False,
                      'EnforceUniqueValues':bool(c.get('enforceUniqueValues')),
                      'SchemaXml':setup.field_xml(c)} for c in current_register_schema()['columns']]}


class RegisterTests(unittest.TestCase):
    def test_check_default_is_disabled_and_never_changes_schema_or_mail(self):
        flow=setup.create_register_check_flow()['properties']
        self.assertEqual(flow['state'],'Stopped')
        self.assertFalse(flow['definition']['parameters']['EnableCheck']['defaultValue'])
        operations=[]
        def walk(actions):
            for name,item in actions.items():
                self.assertTrue(set(item.get('runAfter',{})).issubset(actions),name)
                if item['type']=='OpenApiConnection':
                    inputs=item['inputs'];operations.append(inputs['host']['operationId'])
                    self.assertEqual(inputs['retryPolicy'],{'type':'none'})
                    self.assertIn('secureData',item['runtimeConfiguration'])
                    if inputs['host']['operationId']=='HttpRequest':
                        self.assertEqual(inputs['parameters']['parameters/method'],'GET')
                walk(item.get('actions',{}));walk(item.get('else',{}).get('actions',{}))
        walk(flow['definition']['actions'])
        self.assertEqual(sorted(operations),sorted(['HttpRequest','HttpRequest','GetItems','PostItem','GetItem']))

    def test_check_reuses_only_labelled_row_and_reads_numeric_item_id(self):
        definition=setup.create_register_check_flow()['properties']['definition']
        found={}
        def walk(actions):
            for name,item in actions.items():
                found[name]=item
                walk(item.get('actions',{}));walk(item.get('else',{}).get('actions',{}))
        walk(definition['actions'])
        self.assertEqual(found['Find_test_row']['inputs']['parameters']['$top'],2)
        self.assertEqual(found['Find_test_row']['inputs']['parameters']['$filter'],"Title eq 'POC-REGISTER-CHECK'")
        self.assertIn('Create_test_item',found['Create_or_reuse']['actions'])
        self.assertNotIn('Create_test_item',str(found['One_existing_row']))
        self.assertEqual(found['Ambiguous_test_rows']['type'],'Terminate')
        self.assertEqual(found['Get_test_item']['inputs']['parameters']['id'],"@variables('TestItemId')")
        self.assertIn("body('Create_test_item')?['ID']",str(found['New_item_id']))
        self.assertIn("['RecordId']",found['Compare_test_row']['expression'])
        self.assertEqual(found['Readback_mismatch']['inputs']['runStatus'],'Failed')
        self.assertFalse(found['Register_check_receipt']['inputs']['complete_schema_verified'])

    def test_check_private_binding_requires_a_valid_list_guid(self):
        from deploy_register_setup import prepare_setup
        config={'dataverse_url':'https://example.crm4.dynamics.com',
                'source_site_url':'https://example.sharepoint.com/personal/synthetic',
                'source_folder_path':'/Documents/synthetic',
                'register_site_url':'https://example.sharepoint.com/personal/synthetic',
                'register_id':str(uuid.uuid4()),'test_sender':'tester@example.test',
                'connections':{'shared_office365':'synthetic-outlook','shared_sharepointonline':'synthetic-sharepoint'}}
        doc=prepare_setup(config,purpose='check')
        params=doc['properties']['definition']['parameters']
        self.assertEqual(params['RegisterId']['defaultValue'],config['register_id'])
        self.assertFalse(params['EnableCheck']['defaultValue'])
        self.assertNotIn('AllowRegisterCreation',params)
        with self.assertRaises(ValueError):
            prepare_setup(dict(config,register_id='not-a-guid'),purpose='check')
    def test_setup_binding_uses_only_existing_sharepoint_connection_and_explicit_gates(self):
        from deploy_register_setup import prepare_setup
        config={'dataverse_url':'https://example.crm4.dynamics.com',
                'source_site_url':'https://example.sharepoint.com/personal/synthetic-source',
                'source_folder_path':'/Documents/synthetic',
                'register_site_url':'https://example.sharepoint.com/personal/synthetic-register',
                'test_sender':'tester@example.test', 'connections':{
                    'shared_office365':'synthetic-outlook', 'shared_sharepointonline':'synthetic-sharepoint'}}
        stopped=prepare_setup(config)
        enabled=prepare_setup(config,enabled=True)
        self.assertEqual(set(stopped['properties']['connectionReferences']),{'shared_sharepointonline'})
        params=stopped['properties']['definition']['parameters']
        self.assertFalse(params['EnableSetup']['defaultValue'])
        self.assertFalse(params['AllowRegisterCreation']['defaultValue'])
        self.assertTrue(enabled['properties']['definition']['parameters']['EnableSetup']['defaultValue'])
        self.assertEqual(params['RegisterSiteUrl']['defaultValue'],config['register_site_url'])
        bad=dict(config,register_site_url='https://untrusted.example/site')
        with self.assertRaises(Blocked):
            prepare_setup(bad)

    def test_typed_current_schema_and_no_legacy_net_tax(self):
        columns={c['name']:ET.fromstring(setup.field_xml(c)) for c in current_register_schema()['columns']}
        self.assertEqual(columns['RecordId'].get('EnforceUniqueValues'),'TRUE')
        self.assertEqual(columns['InvoiceTotal'].get('Type'),'Number')
        self.assertEqual(columns['GrossCanonical'].get('Type'),'Text')
        self.assertEqual(columns['InvoiceDate'].get('Format'),'DateOnly')
        self.assertEqual(columns['ReceivedAt'].get('Format'),'DateTime')
        self.assertEqual(columns['ErrorReason'].get('Type'),'Note')
        self.assertEqual(columns['InvoiceId'].get('Required'),'FALSE')
        self.assertNotIn('SubTotal',columns)
        self.assertNotIn('TotalTax',columns)

    def test_xml_escaping_and_internal_name_validation(self):
        element=ET.fromstring(setup.field_xml({'name':'State','choice':{'choices':['A&B','<test>']}}))
        self.assertEqual([x.text for x in element.findall('./CHOICES/CHOICE')],['A&B','<test>'])
        with self.assertRaises(ValueError):
            setup.field_xml({'name':"unsafe'path",'text':{}})
        with self.assertRaises(ValueError):
            setup.field_xml({'name':'Unknown','unknown':{}})

    def test_schema_verification_does_not_mutate_input(self):
        data=snapshot(); original=deepcopy(data)
        self.assertTrue(setup.verify_register_fields(data)['schema_verified'])
        self.assertEqual(data,original)

    def test_missing_unique_type_date_and_choice_mismatches_fail_closed(self):
        for field,key,value in [('RecordId','EnforceUniqueValues',False),
                                ('InvoiceTotal','TypeAsString','Text'),
                                ('InvoiceId','ReadOnlyField',True),
                                ('ReceivedAt','SchemaXml','<Field Type="DateTime" Format="DateOnly"/>'),
                                ('ProcessingStatus','SchemaXml','<Field Type="Choice"><CHOICES/></Field>')]:
            data=snapshot()
            next(c for c in data['value'] if c['InternalName']==field)[key]=value
            self.assertFalse(setup.verify_register_fields(data)['schema_verified'])
        self.assertFalse(setup.verify_register_fields({'value':[]})['schema_verified'])
        with self.assertRaises(ValueError):
            setup.verify_register_fields({'value':[], '@odata.nextLink':'more'})

    def test_setup_stopped_and_both_creation_gates_disabled(self):
        flow=setup.create_setup_flow()['properties']
        self.assertEqual(flow['state'],'Stopped')
        params=flow['definition']['parameters']
        self.assertFalse(params['EnableSetup']['defaultValue'])
        self.assertFalse(params['AllowRegisterCreation']['defaultValue'])
        self.assertEqual(flow['definition']['triggers']['manual']['kind'],'Button')

    def test_existing_list_is_read_only_and_only_404_can_create(self):
        read=setup.create_setup_flow()['properties']['definition']['actions']['Enabled']['actions']
        resolve=read['Resolve_register']
        self.assertEqual(resolve['expression'],"@equals(outputs('Read_register')?['statusCode'],200)")
        existing=resolve['actions']
        self.assertEqual(existing['Read_existing_fields']['inputs']['parameters']['parameters/method'],'GET')
        self.assertFalse(existing['Existing_register']['inputs']['schema_verified'])
        only=resolve['else']['actions']['Only_404']
        self.assertIn('404',only['expression'])
        self.assertEqual(only['else']['actions']['Read_blocked']['type'],'Terminate')

    def test_setup_has_no_mail_file_permission_or_inference_mutations(self):
        def walk(actions):
            for name,item in actions.items():
                self.assertTrue(set(item.get('runAfter',{})).issubset(actions),name)
                if item['type']=='OpenApiConnection':
                    self.assertEqual(item['inputs']['host']['operationId'],'HttpRequest')
                    self.assertEqual(item['inputs']['retryPolicy'],{'type':'none'})
                    self.assertIn('secureData',item['runtimeConfiguration'])
                    params=item['inputs']['parameters']
                    self.assertIn(params['parameters/method'],('GET','POST'))
                    self.assertTrue(params['parameters/uri'].startswith('_api/web/lists'))
                walk(item.get('actions',{}));walk(item.get('else',{}).get('actions',{}))
        walk(setup.create_setup_flow()['properties']['definition']['actions'])

    def test_intake_move_is_under_separate_disabled_authorization_gate(self):
        flow=create_intake_flow()['properties']['definition']
        self.assertFalse(flow['parameters']['EnableArchival']['defaultValue'])
        self.assertFalse(flow['parameters']['ArchiveTargetVerified']['defaultValue'])
        def paths(actions,parents=()):
            for name,item in actions.items():
                inputs=item.get('inputs',{})
                if isinstance(inputs,dict) and inputs.get('host',{}).get('operationId')=='MoveV2':
                    yield parents
                yield from paths(item.get('actions',{}),(*parents,name))
                yield from paths(item.get('else',{}).get('actions',{}),(*parents,name,'else'))
        moves=list(paths(flow['actions']))
        self.assertEqual(len(moves),1)
        self.assertIn('Archive_gate',moves[0]);self.assertIn('Archival_authorized',moves[0])

    def test_reserved_case_gate_precedes_files_and_failure_is_recorded(self):
        flow=create_intake_flow()['properties']['definition']
        found={}
        def walk(actions):
            for name,item in actions.items():
                found[name]=item
                walk(item.get('actions',{}));walk(item.get('else',{}).get('actions',{}))
        walk(flow['actions'])
        gate=found['Reserved_case_verified']
        self.assertIn('greater',gate['expression'])
        self.assertIn('Probe_file',gate['actions'])
        self.assertIn('case_identity_missing',str(gate['else']))
        self.assertEqual(found['Persist_storage_failure']['runAfter'],{'Catch_save':['Succeeded']})
        self.assertIn('greater',found['Persist_storage_failure']['expression'])
        self.assertEqual(found['Record_storage_failure']['inputs']['parameters']['item/ErrorReason'],
                         'storage_operation_failed')
        self.assertIn("actions('Each_attachment')?['status']",found['Archive_gate']['expression'])


class DeploymentTests(unittest.TestCase):
    def setUp(self):
        root=Path(__file__).resolve().parents[1]
        folder=root/'private'/'test-temp'
        folder.mkdir(parents=True,exist_ok=True)
        self.temp=tempfile.TemporaryDirectory(dir=folder)
        self.addCleanup(self.temp.cleanup)
        self.path=Path(self.temp.name)/'config.private.json'
        self.config={'dataverse_url':'https://example.crm4.dynamics.com',
            'register_id':str(uuid.uuid4()),
            'environment_name':'synthetic-environment',
            'source_site_url':'https://example.sharepoint.com/personal/synthetic-source',
            'source_folder_path':'/Documents/synthetic',
            'register_site_url':'https://example.sharepoint.com/personal/synthetic-register',
            'test_sender':'tester@example.test','connections':{
                'shared_office365':'synthetic-outlook','shared_sharepointonline':'synthetic-sharepoint'}}
        self.path.write_text(json.dumps(self.config),encoding='utf-8')

    def test_prepare_and_unapproved_deploy_never_authenticate_or_mutate(self):
        import deploy_register_setup as deployment
        for stage,expected in [('prepare',0),('deploy',2)]:
            with patch.object(sys,'argv',['test','--config',str(self.path),'--stage',stage]), \
                    patch.object(deployment,'Dataverse') as client, redirect_stdout(StringIO()):
                self.assertEqual(deployment.main(),expected)
                client.assert_not_called()

    def test_check_preparation_uses_separate_artifacts_and_no_cloud_calls(self):
        import deploy_register_setup as deployment
        with patch.object(sys,'argv',['test','--config',str(self.path),'--purpose','check']), \
                patch.object(deployment,'Dataverse') as client,redirect_stdout(StringIO()):
            self.assertEqual(deployment.main(),0)
            client.assert_not_called()
        self.assertTrue((self.path.parent/'register-check-clientdata.private.json').exists())
        self.assertFalse((self.path.parent/'register-setup-state.private.json').exists())

    def test_deploy_saves_identity_before_create_and_active_rerun_does_not_duplicate(self):
        import deploy_register_setup as deployment
        state_path=self.path.parent/'register-setup-state.private.json'
        class Client:
            events=[]
            current=None
            writes=[]
            def call(self,method,path,payload=None):
                if method=='GET':
                    return {'value':[] if self.current is None else [deepcopy(self.current)]} if path.startswith('/workflows?') else deepcopy(self.current)
                self.writes.append((method,deepcopy(payload)))
                if method=='POST':
                    assert state_path.exists()
                    self.current=deepcopy(payload)
                else:
                    self.current.update(payload)
                return {}
        client=Client()
        args=['test','--config',str(self.path),'--stage','deploy','--apply-approved']
        for _ in range(2):
            with patch.object(sys,'argv',args),patch.object(deployment,'Dataverse',return_value=client),redirect_stdout(StringIO()):
                self.assertEqual(deployment.main(),0)
        self.assertEqual([m for m,_ in client.writes],['POST','PATCH'])
        self.assertEqual(client.current['name'],deployment.NAME)
        report=json.loads((self.path.parent/'register-setup-report.private.json').read_text())
        self.assertFalse(report['register_created_verified'])
        self.assertTrue(report['manual_execution_required'])


if __name__=='__main__':
    unittest.main()
