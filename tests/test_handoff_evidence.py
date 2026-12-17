from pathlib import Path
import re
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT / 'scripts'))
from check_handoff_evidence import INTAKE, EXTRACTION, FIXTURE, check_register, check_runs
from build_intake_flow import current_register_schema

START = '2026-12-17T01:00:00Z'
OLD = '2026-12-16T23:00:00Z'
NEXT_DAY = '2026-12-18T01:00:00Z'


def run(names, stamp=START):
    return dict(partial=False, status='Succeeded', startTime=stamp,
                actions=[dict(name=k,status='Succeeded') for k in names])


class HandoffEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.intake = dict(more=False,runs=[run(INTAKE)])
        self.worker = dict(more=False,runs=[run(EXTRACTION),run(EXTRACTION,OLD)])
        self.truth = dict(VendorName='Synthetic', InvoiceId='001', InvoiceDate='2026-10-12',
                          InvoiceTotal='119.00', DueDate='2026-11-12')
        self.case = dict(self.truth, OriginalFileName=FIXTURE, RecordId='new', SourceState='Stored',
                         ProcessingStatus='Pflichtfelder geprüft', CurrencyCode='EUR',
                         Created=START, ReceivedAt=START, GrossCanonical='119.00', InvoiceTotal=119)

    def test_receipts_require_one_fresh_run_per_stage(self):
        self.assertEqual(check_runs(self.intake,self.worker,START),'receipts_present_verify_register')
        self.assertEqual(check_runs(dict(more=False,runs=[]),self.worker,START),'unpaired_extraction')
        self.worker['runs'].pop(0)
        self.assertEqual(check_runs(self.intake,self.worker,START),'awaiting_extraction')
        self.worker['runs'].append(run(EXTRACTION,NEXT_DAY))
        self.assertEqual(check_runs(self.intake,self.worker,START),'outside_window_or_out_of_order')
        self.worker['runs'].append(run(EXTRACTION))
        self.assertEqual(check_runs(self.intake,self.worker,START),'ambiguous_runs')

    def test_successful_status_cannot_hide_missing_receipt_or_unread_page(self):
        self.worker['runs'][0]['actions'][-1]['status']='Skipped'
        self.assertEqual(check_runs(self.intake,self.worker,START),'inspect_extraction')
        self.worker['more']=True
        self.assertEqual(check_runs(self.intake,self.worker,START),'history_incomplete')
        self.worker['more']=False
        self.intake['runs'][0]['partial']=True
        self.assertEqual(check_runs(self.intake,self.worker,START),'inspect_intake')

    def test_handled_missing_destination_requires_proof_of_creation(self):
        actions=self.intake['runs'][0]['actions']
        actions.append(dict(name='Probe_file',code='NotSpecified',status='Failed'))
        self.assertEqual(check_runs(self.intake,self.worker,START),'inspect_intake')
        actions.extend(run(('Only_create_after_404','Resolve_probe','Create_source'))['actions'])
        self.assertEqual(check_runs(self.intake,self.worker,START),'receipts_present_verify_register')
        actions.append(dict(name='Unexpected',status='Failed'))
        self.assertEqual(check_runs(self.intake,self.worker,START),'inspect_intake')

    def compare(self, **changes):
        return check_register({**self.case,**changes},(FIXTURE,self.truth),START,'old')

    def test_six_fields_and_canonical_gross_are_separate(self):
        report=self.compare(InvoiceDate='2026-10-12T00:00:00Z')
        self.assertEqual(report['result'],'register_matches')
        self.assertEqual(len(report['matches']),6)
        for field in ('InvoiceId','VendorName','InvoiceDate','DueDate','CurrencyCode',
                      'InvoiceTotal','GrossCanonical'):
            self.assertNotEqual(self.compare(**{field:'wrong'})['result'],'register_matches',field)
        self.assertFalse(self.compare(GrossCanonical='119.01')['gross_consistent'])
        self.assertFalse(self.compare(InvoiceId='1')['matches']['InvoiceId'])

    def test_historical_and_invalid_cases_rejected(self):
        for k,v in [('Created',OLD),('ReceivedAt',OLD),('Created',NEXT_DAY),
                    ('OriginalFileName','T01_standard.pdf'),('SourceState','Pending'),
                    ('OriginalRecordId','another'),('RecordId','old'),('ErrorReason','error')]:
            self.assertEqual(self.compare(**{k:v})['result'],'wrong_case_or_state',k)
        with self.assertRaises(ValueError):
            check_register(self.case,('other.pdf',self.truth),START,'old')

    def test_mapping_covers_each_register_column_once(self):
        text=(ROOT/'docs/FIELD_MAPPING.md').read_text(encoding='utf-8')
        columns=re.findall(r'^\| (\w+) \| [^|]+? \| ',text,re.M)
        self.assertCountEqual(columns,['ID','Title']+[c['name'] for c in current_register_schema()['columns']])
