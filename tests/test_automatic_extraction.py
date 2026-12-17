"""Exercise the actual generated SharePoint event and spending predicates offline."""
from base64 import b64encode
from copy import deepcopy
from datetime import datetime, timedelta
import json
import re
import unittest

from test_extraction_flow import CONFIG, evaluate, walk
from build_automatic_extraction import automatic_candidate, FIXTURE, FIXTURE_BYTES
from build_extraction_flow import create_extraction_flow
from build_execution_control import create_versioned_intake_flow
from extract_invoice import Blocked
from poc_contract import failure_status


BASELINE = '11111111-1111-4111-8111-111111111111'
START = '2026-12-17T10:00:00Z'


class AutomaticExtractionTests(unittest.TestCase):
    def setUp(self):
        manual = create_extraction_flow(CONFIG)
        original = deepcopy(manual)
        self.flow = automatic_candidate(manual, BASELINE)
        self.assertEqual(original, manual)
        self.definition = self.flow['properties']['definition']
        self.trigger = self.definition['triggers']['Invoice_stored']
        self.steps = {k: v for k, v, _, _ in walk(self.definition['actions'])}
        self.params = {k: v.get('defaultValue') for k, v in self.definition['parameters'].items()}
        self.params.update(AuthorizationReference='test', SourceFolderPath='/synthetic',
                           EnablePreflight=True, EnableInference=True, HandoffStartUtc=START)
        self.now = '2026-12-17T10:10:00Z'
        self.receipt = dict(version=1, record_id='new', file_id='pdf', etag='v1',
                            size=FIXTURE_BYTES, original_bytes_matched=True)
        self.event = dict(ID=21, RecordId='new', OriginalFileName=FIXTURE, Created=START,
                          ReceivedAt=START, SourcePath='/synthetic/INV-SOURCE-21.pdf', SourceFileId='pdf',
                          TransportMessageId='message', TransportAttachmentId='attachment',
                          RawJson=json.dumps({'sourceReceipt': self.receipt}),
                          ProcessingStatus={'Value': 'Vorgang gestartet'}, SourceState={'Value': 'Stored'})
        self.row = dict(self.event, Id=21, SourceState='Stored', ProcessingStatus='Vorgang gestartet')

    def check(self, name, bodies=None, **extra):
        def date(value):
            return datetime.fromisoformat(value.replace('Z', '+00:00'))
        expression = (self.trigger['conditions'][0]['expression'] if name == 'trigger'
                      else self.steps[name]['expression'])
        return evaluate(expression, bodies or {}, {'Read_case': {'headers': {'ETag': '"4"'}}},
                        parameters=self.params.__getitem__, triggerBody=lambda: self.event,
                        utcNow=lambda: self.now, ticks=date,
                        addHours=lambda stamp, h: (date(stamp) + timedelta(hours=h)).isoformat(), **extra)

    def test_stopped_by_default_and_no_manual_inputs(self):
        self.assertEqual(self.flow['properties']['state'], 'Stopped')
        self.assertEqual(self.trigger['inputs']['host']['operationId'], 'GetOnUpdatedItems')
        self.assertEqual(self.trigger['runtimeConfiguration']['concurrency'], {'runs': 1})
        self.assertEqual(self.trigger['splitOn'], "@triggerOutputs()?['body/value']")
        self.assertEqual(set(self.trigger['runtimeConfiguration']['secureData']['properties']), {'inputs','outputs'})
        text = json.dumps(self.definition)
        for old in ("triggerBody()?['number']", 'ApprovedItemId', 'ApprovedRecordId'):
            self.assertNotIn(old, text)
        for ref in re.findall(r"parameters\('([^']+)'\)", text):
            self.assertIn(ref, self.params)
        for key in ('Read_case', 'DI_current_row', 'GPT_current_row'):
            self.assertIn("@{triggerBody()?['ID']}", self.steps[key]['inputs']['parameters']['parameters/uri'])
        for key in ('DI_analyze', 'GPT_refine'):
            self.assertEqual(self.steps[key]['inputs']['retryPolicy'], {'type':'none'})
        self.assertEqual(self.steps['GPT_refine']['inputs']['parameters']['body']['max_completion_tokens'], 1024)
        self.params = {k: v.get('defaultValue') for k, v in self.definition['parameters'].items()}
        self.assertFalse(self.check('trigger'))
        self.params.update(EnableInference=True, EnablePreflight=True)
        self.assertFalse(self.check('trigger'))
        with self.assertRaises(Blocked):
            automatic_candidate(self.flow, BASELINE)
        with self.assertRaises(Blocked):
            automatic_candidate(create_extraction_flow(CONFIG), '')

    def test_pending_storage_historical_and_own_writes_cannot_trigger(self):
        for stage in ('trigger', 'Enabled'):
            self.assertTrue(self.check(stage))
            original = self.event
            for key, value in [('SourceState', {'Value':'Pending'}), ('SourceFileId',''), ('ID',0),
                               ('OriginalFileName','T01_standard.pdf'), ('RawJson','{}'), ('RecordId',''),
                               ('TransportAttachmentId',''), ('TransportMessageId',None),
                               ('Created','2026-12-16T10:00:00Z'), ('ReceivedAt','2026-12-16T10:00:00Z'),
                               ('OriginalRecordId','older'), ('RefinedJson','{}'),
                               ('ProcessingStatus',{'Value':'Pflichtfelder geprüft'}),
                               ('ProcessingStatus',{'Value':failure_status('extraction')})]:
                self.event = {**original, key:value}
                self.assertFalse(self.check(stage), (stage,key))
            self.event = original

    def test_intake_receipt_reaches_the_correct_automatic_row(self):
        source = create_versioned_intake_flow()['properties']['definition']
        intake = {k:v for k,v,_,_ in walk(source['actions'])}
        variables = {'CurrentRow':self.event['ID'], 'CurrentCase':self.event['RecordId']}
        bodies = {'File_metadata':dict(Id='pdf', ETag='v1', Size=FIXTURE_BYTES),
                  'Read_case_version':{'RawJson':None}}
        outputs = {}
        def expression(value):
            return (evaluate(value, bodies, outputs, variables=variables.__getitem__,
                             parameters=self.params.__getitem__) if isinstance(value,str) else value)
        outputs['Source_version_metadata'] = {
            k:expression(v) for k,v in intake['Source_version_metadata']['inputs'].items()}
        outputs['Source_version_receipt'] = expression(intake['Source_version_receipt']['inputs'])
        saved = json.loads(expression(intake['Save_source_receipt']['inputs']['parameters']['parameters/body']))
        self.row.update(saved)
        self.event.update(saved, SourceState={'Value':saved['SourceState']})
        self.assertTrue(self.check('trigger'))
        self.assertTrue(self.check('Enabled'))
        parsed = evaluate(self.steps['Parse_raw']['inputs']['content'], {'Read_case':self.row}, {})
        self.assertEqual(parsed['sourceReceipt'],self.receipt)
        self.assertTrue(self.check('Receipt_present',dict(Read_case=self.row, Parse_raw=parsed)))

    def test_changed_case_and_wrong_file_blocked_by_authoritative_read(self):
        def present(**changes):
            return self.check('Receipt_present', {'Read_case': {**self.row, **changes},
                              'Parse_raw': {'sourceReceipt': self.receipt}})
        self.assertTrue(present())
        for field in ('RecordId','SourceFileId','OriginalFileName','TransportAttachmentId',
                      'TransportMessageId','SourcePath','RawJson','SourceState','ProcessingStatus'):
            self.assertFalse(present(**{field:'changed'}), field)
        self.assertFalse(present(Id=22))
        self.assertFalse(present(RefinedJson='{}'))
        self.assertFalse(present(ReceivedAt='2026-12-16T10:00:00Z'))
        self.event['RecordId'] = BASELINE
        self.assertFalse(present(RecordId=BASELINE))

    def test_source_receipt_requires_consistent_version_and_expected_size(self):
        for size in (FIXTURE_BYTES, FIXTURE_BYTES + 1):
            pdf = b'%PDF-1.7' + b'x' * (size-8)
            metadata = dict(Id='pdf', ETag='v1', Size=size)
            bodies = dict(Read_case=self.row, Parse_source_receipt=dict(self.receipt,size=size),
                          Read_source_bytes={'$content': b64encode(pdf).decode('ascii')},
                          Read_source_before=metadata, Read_source_after=metadata)
            def valid():
                return self.check('Verified_source', bodies, sub=lambda a,b:a-b, mul=lambda a,b:a*b,
                                  div=lambda a,b:a//b, mod=lambda a,b:a%b)
            self.assertEqual(valid(), size==FIXTURE_BYTES)
            bodies['Read_source_after'] = dict(metadata, ETag='v2')
            self.assertFalse(valid())

    def test_one_new_attempt_only_even_for_different_record(self):
        def allowed(attempts):
            return self.check('Budget_identity_verified', {
                'Read_control': {'Title':'INV-POC-Execution-Control','BaseTemplate':100},
                'Find_canonical_budget': {'value':[{'ID':8}]},
                'Case_services': attempts, 'Reservation_ids': list(range(len(attempts))),
                'DI_used':[a for a in attempts if a['service']=='di'],
                'GPT_used':[a for a in attempts if a['service']=='gpt'],
                'Parse_budget':{'authorization':'test','attempts':attempts}})
        pilot = [dict(service=k, case_id=BASELINE) for k in ('di','gpt')]
        self.assertTrue(allowed(pilot))
        self.assertFalse(allowed([pilot[0],dict(pilot[1],case_id='other')]))
        for service in ('di','gpt'):
            self.assertFalse(allowed(pilot + [dict(service=service,case_id='another')]))
        self.assertFalse(allowed(pilot + pilot))

    def test_window_expires_before_spending_even_with_a_reservation(self):
        for stamp, allowed in ((START,True), ('2026-12-18T10:00:00Z',False)):
            self.now = stamp
            self.assertEqual(self.check('trigger'), allowed)
            for service in ('DI','GPT'):
                self.assertEqual(self.check(service+'_spend_authorized',
                                            actions=lambda _: {'status':'Succeeded'}), allowed)
                self.assertIn('HandoffStartUtc', self.steps[service+'_Budget_gate']['expression'])
