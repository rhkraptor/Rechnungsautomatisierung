"""Offline ledger behavior using isolated workspace-local synthetic databases."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest
from copy import deepcopy
import hashlib
from threading import Lock, Barrier

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from inference_budget import BudgetBlocked, create_ledger, reserve_attempt, reserve_verified_source
from inference_budget import shared_budget_document, reserve_shared_source, reserve_shared_version_source


class SharedBudgetTests(unittest.TestCase):
    """CAS adapter simulation; does not establish a deployed cloud guarantee."""
    def setUp(self):
        class Store:
            def __init__(self):
                self.version=0;self.document=shared_budget_document('synthetic');self.lock=Lock()
            def read(self):
                with self.lock:return self.version,deepcopy(self.document)
            def compare_exchange(self,version,document):
                with self.lock:
                    if version!=self.version:return False
                    self.document=deepcopy(document);self.version+=1;return True
        self.store=Store()
        self.content=b'%PDF-synthetic'
    def reserve(self,identifier='one',service='di',**kwargs):
        case={'RecordId':identifier,'SourceState':'Stored','SourceFileId':'file',
              'SourceSHA256':hashlib.sha256(self.content).hexdigest()}
        return reserve_shared_source(self.store,'synthetic',case,'file',self.content,service,**kwargs)
    def test_service_caps_and_replay_survive_clients(self):
        for i in range(5):
            self.reserve(str(i));self.reserve(str(i),'gpt',completion_tokens=1024)
        with self.assertRaisesRegex(BudgetBlocked,'case_service_attempt_consumed'):self.reserve('0')
        with self.assertRaisesRegex(BudgetBlocked,'service_attempt_budget_exhausted'):self.reserve('six')
        self.assertEqual(len(self.store.document['attempts']),10)
    def test_native_version_gate_joins_same_durable_reservation_without_hash_claim(self):
        case={'RecordId':'one','SourceState':'Stored','SourceFileId':'file'}
        receipt={'version':1,'record_id':'one','file_id':'file','etag':'"v1"',
                 'size':len(self.content),'original_bytes_matched':True}
        meta={'id':'file','etag':'"v1"','size':len(self.content)}
        with self.assertRaisesRegex(BudgetBlocked,'source_version_changed'):
            reserve_shared_version_source(self.store,'synthetic',case,receipt,meta,
                                          self.content,dict(meta,etag='"v2"'),'di')
        self.assertEqual(self.store.version,0)
        result=reserve_shared_version_source(self.store,'synthetic',case,receipt,meta,self.content,meta,'di')
        self.assertTrue(result['reserved'])
        self.assertNotIn('source_sha256',result)
        with self.assertRaisesRegex(BudgetBlocked,'case_service_attempt_consumed'):self.reserve()
    def test_competing_workers_cannot_both_claim_same_version(self):
        original=self.store.read;barrier=Barrier(2)
        def read():
            snapshot=original();barrier.wait(timeout=5);return snapshot
        self.store.read=read
        def claim(i):
            try:return self.reserve(str(i))['reserved']
            except BudgetBlocked:return False
        with ThreadPoolExecutor(max_workers=2) as pool:self.assertEqual(sum(pool.map(claim,range(2))),1)
        self.assertEqual(len(self.store.document['attempts']),1)
    def test_commit_then_timeout_consumes_attempt_without_retry(self):
        original=self.store.compare_exchange
        def uncertain(version,document):
            original(version,document);raise TimeoutError('synthetic private service detail')
        self.store.compare_exchange=uncertain
        with self.assertRaisesRegex(BudgetBlocked,'shared_reservation_uncertain_inspect_before_retry'):self.reserve()
        self.assertEqual(len(self.store.document['attempts']),1)
        with self.assertRaisesRegex(BudgetBlocked,'case_service_attempt_consumed'):self.reserve()
    def test_missing_source_and_invalid_caps_never_touch_store(self):
        self.store.read=lambda: self.fail('store must not be accessed')
        for cap in (None,True,0,1025):
            with self.assertRaisesRegex(BudgetBlocked,'completion_token_cap_invalid'):
                self.reserve(service='gpt',completion_tokens=cap)
        with self.assertRaisesRegex(BudgetBlocked,'source_receipt_pending'):
            reserve_shared_source(self.store,'synthetic',{},'file',self.content,'di')
    def test_corrupt_or_other_authorization_never_reinitialized(self):
        for field,value in (('authorization','other'),('limits',{'di':50,'gpt':5}),('attempts',None)):
            self.store.document=shared_budget_document('synthetic');self.store.document[field]=value
            before=deepcopy(self.store.document)
            with self.assertRaises(BudgetBlocked):self.reserve()
            self.assertEqual(self.store.document,before)
            self.assertEqual(self.store.version,0)
    def test_non_boolean_acknowledgment_never_authorizes_call(self):
        self.store.compare_exchange=lambda *_:1
        with self.assertRaisesRegex(BudgetBlocked,'shared_reservation_uncertain'):self.reserve()


class BudgetTests(unittest.TestCase):
    def setUp(self):
        folder = ROOT / 'private' / 'test-temp'
        folder.mkdir(parents=True, exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(dir=folder)
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / 'synthetic.sqlite3'
        create_ledger(self.path, 'offline-test-authorization')

    def reserve(self, case, service='di', **kwargs):
        return reserve_attempt(self.path, 'offline-test-authorization', case, service, **kwargs)

    def test_consumed_reservation_survives_reopen_and_never_retries(self):
        self.assertEqual(self.reserve('case-a')['attempt_number'], 1)
        with self.assertRaisesRegex(BudgetBlocked, 'case_service_attempt_consumed'):
            self.reserve('case-a')
        self.assertEqual(self.reserve('case-b')['attempt_number'], 2)

    def test_source_guard_precedes_reservation_and_never_consumes_pending_case(self):
        content = b'%PDF-synthetic'
        case = {'RecordId': 'case-a', 'SourceState': 'Pending', 'SourceFileId': 'file-a',
                'SourceSHA256': __import__('hashlib').sha256(content).hexdigest()}
        with self.assertRaisesRegex(BudgetBlocked, 'source_receipt_pending'):
            reserve_verified_source(self.path, 'offline-test-authorization', case,
                                    'file-a', content, 'di')
        case['SourceState'] = 'Stored'
        receipt = reserve_verified_source(self.path, 'offline-test-authorization', case,
                                          'file-a', content, 'di')
        self.assertEqual(receipt['attempt_number'], 1)
        self.assertEqual(receipt['source_sha256'], case['SourceSHA256'])
        self.assertEqual(receipt['inference_calls'], 0)
        with self.assertRaisesRegex(BudgetBlocked, 'case_service_attempt_consumed'):
            reserve_verified_source(self.path, 'offline-test-authorization', case,
                                    'file-a', content, 'di')

    def test_separate_service_caps_and_no_sixth_attempt(self):
        for index in range(5):
            self.reserve(str(index))
            self.reserve(str(index), 'gpt', completion_tokens=1024)
        for service in ('di', 'gpt'):
            args = {'completion_tokens': 1024} if service == 'gpt' else {}
            with self.assertRaisesRegex(BudgetBlocked, 'service_attempt_budget_exhausted'):
                self.reserve('sixth', service, **args)

    def test_concurrent_different_cases_share_one_atomic_cap(self):
        def claim(index):
            try:
                return self.reserve(str(index))['reserved']
            except BudgetBlocked:
                return False
        with ThreadPoolExecutor(max_workers=10) as pool:
            self.assertEqual(sum(pool.map(claim, range(20))), 5)

    def test_concurrent_same_case_reserves_exactly_once(self):
        def claim(_):
            try:
                return self.reserve('same')['reserved']
            except BudgetBlocked:
                return False
        with ThreadPoolExecutor(max_workers=8) as pool:
            self.assertEqual(sum(pool.map(claim, range(8))), 1)

    def test_invalid_token_caps_do_not_consume_attempt(self):
        for cap in (None, True, 0, -1, 1025, 1.5, '1024'):
            with self.assertRaisesRegex(BudgetBlocked, 'completion_token_cap_invalid'):
                self.reserve('case-a', 'gpt', completion_tokens=cap)
        self.assertEqual(self.reserve('case-a', 'gpt', completion_tokens=1)['attempt_number'], 1)

    def test_missing_corrupt_or_other_authorization_fails_closed(self):
        with self.assertRaisesRegex(BudgetBlocked, 'authorization_mismatch'):
            reserve_attempt(self.path, 'different', 'case-a', 'di')
        missing = Path(self.temp.name) / 'missing.sqlite3'
        with self.assertRaisesRegex(BudgetBlocked, 'ledger_unavailable_or_invalid'):
            reserve_attempt(missing, 'offline-test-authorization', 'case-a', 'di')
        self.assertFalse(missing.exists())
        corrupt = Path(self.temp.name) / 'corrupt.sqlite3'
        corrupt.write_bytes(b'not a database')
        with self.assertRaisesRegex(BudgetBlocked, 'ledger_unavailable_or_invalid'):
            reserve_attempt(corrupt, 'offline-test-authorization', 'case-a', 'di')
        self.assertEqual(self.reserve('case-a')['attempt_number'], 1)

    def test_initialization_never_overwrites_or_resets(self):
        self.reserve('case-a')
        with self.assertRaises(FileExistsError):
            create_ledger(self.path, 'new-authorization')
        with closing(sqlite3.connect(self.path)) as connection:
            self.assertEqual(connection.execute('SELECT COUNT(*) FROM attempts').fetchone()[0], 1)


if __name__ == '__main__':
    unittest.main()
