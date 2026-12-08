"""Offline ledger behavior using isolated workspace-local synthetic databases."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from inference_budget import BudgetBlocked, create_ledger, reserve_attempt, reserve_verified_source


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
