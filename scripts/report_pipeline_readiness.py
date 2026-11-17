"""Report component evidence without claiming a connected end-to-end run."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import uuid

from extract_invoice import ROOT, write_json
from validate_saved_results import load_record


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--manifest', type=Path, required=True)
    args = parser.parse_args()
    manifest = json.loads(args.manifest.read_text(encoding='utf-8-sig'))
    if manifest.get('synthetic_only') is not True:
        raise ValueError('synthetic-only manifest required')
    records = []
    for entry in manifest['records']:
        di, refined = Path(entry['di_run']), Path(entry['refinement_run'])
        record = load_record(entry['record_id'], di, refined)
        records.append({'record_id': record['record_id'],
                        'di_response_available': True,
                        'llm_source_grounding_rechecked': record['source_grounding_validated'],
                        'source_sha256': record['source_sha256'],
                        'outlook_intake_verified': False,
                        'power_automate_run_verified': False,
                        'tester_decision_verified': False,
                        'sharepoint_writeback_verified': False})
    folder = ROOT / 'private' / 'pipeline-evidence' / str(uuid.uuid4())
    folder.mkdir(parents=True)
    report = {'timestamp_utc': datetime.now(timezone.utc).isoformat(), 'records': records,
              'end_to_end_proven': False, 'cloud_calls': 0,
              'scope': 'Saved component runs only; no connected flow receipts or imported tester decisions supplied.',
              'next_gate': 'Verify existing site/mailbox, environment, connectors, DLP/licensing, hosting/validation execution path and separately approve cloud changes/call budget.'}
    write_json(folder / 'readiness.private.json', report)
    print('Component records inspected:', len(records))
    print('Connected end-to-end proof: NOT ESTABLISHED')
    print('Private evidence:', folder.relative_to(ROOT).as_posix())


if __name__ == '__main__':
    main()
