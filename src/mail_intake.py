"""Executable Workflow 1 reference contract with injectable storage/archive ports.

The directory adapter is offline test infrastructure, not a cloud deployment.
No credentials, network calls, inference or automatic retries are used here.
"""
import hashlib
import json
from pathlib import Path
import re
import uuid

from poc_contract import failure_status

SUBJECT = re.compile(r'^\[POC-RECHNUNG\] TC-\d{2}(?:\s|$)')
MAX_BYTES = 20_000_000


def case_id(message_id, attachment_id):
    if not all(isinstance(v, str) and v.strip() for v in (message_id, attachment_id)):
        raise ValueError('transport_identity_required')
    # Length-unbounded transport identifiers become a fixed, safe opaque filename.
    return str(uuid.uuid5(uuid.NAMESPACE_URL, json.dumps([message_id, attachment_id])))


class DirectoryStore:
    """Local synthetic simulation only: create exclusively, never overwrite."""
    def __init__(self, folder):
        self.folder = Path(folder)
        self.folder.mkdir(parents=True, exist_ok=True)

    def save_once(self, identifier, content):
        identifier = str(uuid.UUID(identifier))
        path = self.folder / (identifier + '.pdf')
        try:
            with path.open('xb') as stream:
                stream.write(content)
        except FileExistsError:
            pass
        # A partial write or changed content under the same delivery is a conflict.
        actual = path.read_bytes()
        if actual != content:
            raise ValueError('transport_content_conflict')
        return {'id': identifier, 'sha256': hashlib.sha256(actual).hexdigest(),
                'size': len(actual)}


def process_message(message, store, archive, *, enabled=False, synthetic=False,
                    test_mode=False, inject_attachment=None):
    if inject_attachment is not None and not (test_mode and synthetic and enabled):
        raise ValueError('fault_injection_requires_explicit_synthetic_test_mode')
    result = {'outcome': 'disabled', 'archived': False, 'saved': [], 'errors': [],
              'inference_calls': 0, 'evidence_type': 'adapter_execution_not_cloud_proof'}
    if not enabled:
        return result
    if not synthetic or not SUBJECT.match(str(message.get('subject', ''))):
        result['outcome'] = 'ignored'
        return result
    if not isinstance(message.get('id'), str) or not message['id'].strip():
        raise ValueError('message_identity_required')
    attachments = message.get('attachments')
    if not isinstance(attachments, list):
        raise ValueError('attachment_inventory_required')
    if not attachments:
        result['outcome'] = 'Kein Anhang vorhanden'
        return result
    seen = set()
    for item in attachments:
        if not isinstance(item, dict):
            result['errors'].append({'reason': 'invalid_attachment_metadata', 'stage': 'format'})
            continue
        if (item.get('is_inline', False) or not str(item.get('name', '')).lower().endswith('.pdf')):
            result['errors'].append({'reason': 'disallowed_attachment', 'stage': 'format'})
            continue
        try:
            identifier = case_id(message['id'], item.get('id'))
            if identifier in seen:
                raise ValueError('ambiguous_duplicate_attachment_id')
            seen.add(identifier)
            content = item.get('content')
            if not isinstance(content, bytes) or not 0 < len(content) <= MAX_BYTES:
                raise ValueError('missing_or_oversized_attachment_bytes')
            if test_mode and item.get('id') == inject_attachment:
                result['errors'].append({'reason': 'simulated_storage_failure', 'stage': 'storage'})
                continue
            receipt = store.save_once(identifier, content)
            expected_hash = hashlib.sha256(content).hexdigest()
            if (not isinstance(receipt, dict) or receipt.get('id') != identifier
                    or receipt.get('sha256') != expected_hash or receipt.get('size') != len(content)):
                raise ValueError('unverified_storage_receipt')
            result['saved'].append(receipt)
        except Exception:
            # A connector's raw exception may contain credentials, URLs or document data.
            result['errors'].append({'reason': 'storage_operation_failed', 'stage': 'storage'})
    if result['errors']:
        result['outcome'] = (failure_status('storage') if any(e['stage'] == 'storage'
                             for e in result['errors']) else 'Ungültiges Dateiformat')
        return result
    if not result['saved']:
        result['outcome'] = 'Ungültiges Dateiformat'
        return result
    try:
        archive(message['id'])
    except Exception:
        result['outcome'] = failure_status('archive')
        result['errors'].append({'reason': 'archive_operation_failed', 'stage': 'archive'})
        return result
    result.update(outcome='Erfolgreiche Archivierung', archived=True)
    return result
