"""Private-kit packaging checks using invented metadata, never real invoice fixtures."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
import hashlib
import json
import tempfile
import zipfile
import contextlib
import io

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import build_review_kit as kit


class ReviewPackageTests(unittest.TestCase):
    def test_annotation_zip_is_one_html_plus_pdfs_without_model_result_json(self):
        temp_root = kit.ROOT / 'private' / 'test-temp'
        temp_root.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=temp_root) as temporary:
            root = Path(temporary); (root/'review-tool').mkdir()
            (root/'review-tool/index.html').write_text('<html><style>body{color:green}</style><script>void 0;</script></html>')
            pdf = root/'example.pdf'; pdf.write_bytes(b'%PDF-demo')
            (root/'report.private.json').write_text(json.dumps({'input_sha256': hashlib.sha256(pdf.read_bytes()).hexdigest()}))
            (root/'response.private.json').write_text(json.dumps({'analyzeResult': {'content': 'Example source'}}))
            (root/'refined.private.json').write_text(json.dumps({'VendorName': {'evidence': 'Example source'}}))
            manifest = root/'sources.json'; manifest.write_text(json.dumps({'synthetic_only': True, 'records': [{'record_id': 'example-1', 'di_run': str(root), 'refinement_run': str(root), 'pdf_path': str(pdf)}]}))
            values = {'VendorName': 'Example Supplier', 'InvoiceId': 'DEMO-123', 'InvoiceDate': '2026-01-01', 'DueDate': '2026-01-31', 'SubTotal': '100', 'TotalTax': '19', 'InvoiceTotal': '119'}
            record = {'record_id': 'example-1', 'raw': values, 'refined': values, 'source_grounding_validated': True}
            with patch.object(kit, 'ROOT', root), patch.object(kit, 'load_record', return_value=record), patch.object(kit, 'build_html'), patch.object(sys, 'argv', ['builder', '--manifest', str(manifest)]), contextlib.redirect_stdout(io.StringIO()):
                kit.main()
            archives = list((root/'private/review-kits').glob('*/invoice-annotation-kit.private.zip'))
            self.assertEqual(len(archives), 1)
            with zipfile.ZipFile(archives[0]) as archive:
                self.assertEqual(set(archive.namelist()), {'Invoice Tester.html', 'invoices/example.pdf', 'START-HERE.txt'})
            self.assertTrue((archives[0].parent/'extraction-results.private.json').is_file())

    def test_non_synthetic_manifest_rejected(self):
        with self.assertRaises(ValueError):
            kit.build_package({"synthetic_only": False, "records": []})

    def test_whitelisted_package_excludes_paths_expected_values_and_credentials(self):
        temp_root = kit.ROOT / 'private' / 'test-temp'
        temp_root.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=temp_root) as temporary:
            folder = Path(temporary)
            pdf = folder / 'example.pdf'; pdf.write_bytes(b'%PDF-demo')
            (folder/'report.private.json').write_text(json.dumps({'input_sha256': hashlib.sha256(pdf.read_bytes()).hexdigest()}))
            (folder/'response.private.json').write_text(json.dumps({'analyzeResult': {'content': 'Example source'}}))
            (folder/'refined.private.json').write_text(json.dumps({'VendorName': {'evidence': 'Example source'}}))
            values = {'VendorName': 'Example Supplier', 'InvoiceId': 'DEMO-123', 'InvoiceDate': '2026-01-01',
                      'DueDate': '2026-01-31', 'SubTotal': '100', 'TotalTax': '19', 'InvoiceTotal': '119'}
            record = {'record_id': 'example-1', 'raw': values, 'refined': values,
                      'source_grounding_validated': True, 'expected': {'private': 'answer-key'},
                      'credentials': 'do-not-copy', 'absolute_path': str(folder)}
            manifest = {'synthetic_only': True, 'records': [{'record_id': 'example-1', 'di_run': str(folder),
                        'refinement_run': str(folder), 'pdf_path': str(pdf)}]}
            with patch.object(kit, 'load_record', return_value=record):
                package = kit.build_package(manifest)
            output = json.dumps(package)
            for secret in ['do-not-copy', 'answer-key', str(folder), 'expected', 'credentials', 'absolute_path']:
                self.assertNotIn(secret, output)
            self.assertEqual(len(package['records']), 1)
            self.assertNotIn('tester_resolution', output)


if __name__ == '__main__':
    unittest.main()
