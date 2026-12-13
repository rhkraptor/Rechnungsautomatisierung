"""Current POC business contract; legacy seven-field experiments stay unchanged."""
from datetime import date
from decimal import Decimal, InvalidOperation
import hashlib
import json
import re
import unicodedata

REQUIRED_FIELDS = ('VendorName', 'InvoiceId', 'InvoiceDate', 'InvoiceTotal')
TARGET_FIELDS = (*REQUIRED_FIELDS, 'DueDate')
STATUS = {'storage': 'Speicherung fehlgeschlagen', 'extraction': 'Datenextraktion fehlgeschlagen',
          'validation': 'Pflichtfelder fehlen', 'duplicate': 'Duplikat erkannt',
          'filing': 'Ablage fehlgeschlagen', 'link': 'Dokupfad fehlt',
          'archive': 'E-Mail nicht archivieren'}


def failure_status(stage):
    """Use an existing stage-specific error, never a generic technical status."""
    return STATUS[stage]


def source_readiness(case, file_id, content, *, completed_sources=()):
    """Offline Workflow 2 gate; never polls, calls inference or closes a case.

    Caller must obtain authoritative case metadata and file bytes separately.
    Waiting is an execution outcome, not a new business error status. A replay
    key includes the case, file and digest; business duplicates use DUP-01.
    This lookup does not reserve a live attempt or prevent concurrent workers;
    an atomic persistent reservation/budget gate is still required before calls.
    """
    if not isinstance(case, dict):
        raise ValueError('invalid_case_container')
    result = {'ready': False, 'reason': 'source_receipt_pending',
              'inference_calls': 0, 'automatic_approval': False}
    if case.get('SourceState') != 'Stored':
        return result
    identity = case.get('RecordId')
    if not isinstance(identity, str) or not identity.strip():
        return {**result, 'reason': 'case_identity_missing'}
    if (not isinstance(file_id, str) or not file_id.strip()
            or case.get('SourceFileId') != file_id):
        return {**result, 'reason': 'source_identity_mismatch'}
    if not isinstance(content, bytes) or not content:
        return {**result, 'reason': 'source_bytes_missing'}
    digest = hashlib.sha256(content).hexdigest()
    expected = case.get('SourceSHA256')
    if not isinstance(expected, str) or not re.fullmatch(r'[0-9a-f]{64}', expected):
        return {**result, 'reason': 'source_digest_unverified'}
    if digest != expected:
        return {**result, 'reason': 'source_digest_mismatch'}
    replay_key = json.dumps([identity, file_id, digest], separators=(',', ':'))
    if replay_key in completed_sources:
        return {**result, 'reason': 'source_already_processed'}
    return {**result, 'ready': True, 'reason': 'source_verified',
            'source_sha256': digest, 'replay_key': replay_key}


def prepare_source_digest(case, file_id, original_bytes, stored_bytes):
    """Prepare a narrow digest update only after original/storage byte equality.

    Caller must bind both reads to the same transport attachment and source file,
    obtain an authoritative versioned case, then persist with compare-and-swap
    and read back. This function neither writes nor certifies those cloud reads.
    Hashing a file alone cannot prove it matches the original attachment.
    """
    if not isinstance(case, dict):
        raise ValueError('invalid_case_container')
    if (not isinstance(original_bytes, bytes) or not original_bytes
            or not isinstance(stored_bytes, bytes) or original_bytes != stored_bytes):
        raise ValueError('source_readback_mismatch')
    digest = hashlib.sha256(stored_bytes).hexdigest()
    existing = case.get('SourceSHA256')
    if existing not in (None, '', digest):
        raise ValueError('existing_source_digest_conflict')
    candidate = dict(case, SourceSHA256=digest)
    ready = source_readiness(candidate, file_id, stored_bytes)
    if not ready['ready']:
        raise ValueError(ready['reason'])
    return {'RecordId': case['RecordId'], 'SourceFileId': file_id,
            'patch': {'SourceSHA256': digest}, 'cloud_writes': 0,
            'requires_versioned_write_and_readback': True}


def source_version_readiness(case, receipt, before, content, after):
    """Alternative native connector gate; not a SHA-256 integrity claim.

    An authoritative receipt must originate from original/stored byte equality
    bracketed by matching file metadata reads. The worker brackets its own read
    similarly. This proves version continuity within the trusted SharePoint
    service, not cryptographic content identity across systems. Caller must
    obtain all inputs from trusted ports, never an invoice or trigger payload.
    """
    result={'ready':False,'inference_calls':0,'reason':'source_version_unverified',
            'verification_method':'sharepoint-version-continuity','automatic_approval':False}
    if not isinstance(case,dict) or case.get('SourceState')!='Stored':
        return {**result,'reason':'source_receipt_pending'}
    if not all(isinstance(v,dict) for v in (receipt,before,after)):
        return result
    if (receipt.get('version')!=1 or receipt.get('original_bytes_matched') is not True
            or not isinstance(case.get('RecordId'),str) or not case['RecordId'].strip()
            or receipt.get('record_id')!=case['RecordId']):
        return result
    file_id=case.get('SourceFileId')
    etag=receipt.get('etag')
    if (not isinstance(file_id,str) or not file_id.strip()
            or not isinstance(etag,str) or not etag.strip() or etag=='*'
            or receipt.get('file_id')!=file_id):
        return result
    if any(v.get('id')!=file_id or v.get('etag')!=etag for v in (before,after)):
        return {**result,'reason':'source_version_changed'}
    size=receipt.get('size')
    if (type(size) is not int or size<=0 or not isinstance(content,bytes) or len(content)!=size
            or any(type(v.get('size')) is not int or v['size']!=size for v in (before,after))):
        return {**result,'reason':'source_size_mismatch'}
    return {**result,'ready':True,'reason':'source_version_verified',
            'source_file_id':file_id,'source_etag':etag}


def duplicate_key(supplier, invoice_number):
    """DUP-01: NFC/casefold; ignore whitespace, dash punctuation and periods.

    Period variants are explicitly mapped; slash, minus-sign, accents and leading
    zeros are preserved. No transliteration or broad punctuation stripping.
    """
    def normalize(value):
        if not isinstance(value, str):
            return ''
        value = unicodedata.normalize('NFC', value).casefold()
        return ''.join(c for c in value if not c.isspace()
                       and unicodedata.category(c) != 'Pd' and c not in '.\uff0e\ufe52\u2024')
    parts = [normalize(supplier), normalize(invoice_number)]
    return json.dumps(parts, ensure_ascii=False, separators=(',', ':')) if all(parts) else None


def find_duplicate(record_id, supplier, invoice_number, records):
    """Caller supplies the complete candidate set, not just its first page.

    Only completed originals count. Deterministic lexicographic ID selection is
    explicit, not a claim that the selected original is chronologically first.
    Concurrent in-progress invoices deliberately do not match this team rule.
    """
    if not isinstance(record_id, str) or not record_id.strip():
        raise ValueError('record_identity_required')
    key = duplicate_key(supplier, invoice_number)
    if key is None:
        return None
    matches = []
    for row in records:
        original = row.get('RecordId')
        if (isinstance(original, str) and original.strip() and original != record_id
                and row.get('ProcessingStatus') == 'Abgeschlossen'
                and duplicate_key(row.get('VendorName'), row.get('InvoiceId')) == key):
            matches.append(original)
    return ({'ProcessingStatus': failure_status('duplicate'), 'OriginalRecordId': min(matches),
             'manual_review_required': True, 'normal_progression_allowed': False}
            if matches else None)


def iso_date(value):
    if not isinstance(value, str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}', value):
        raise ValueError('invalid_iso_date')
    return date.fromisoformat(value)


def validate_fields(values, *, grounded=False):
    """Gross only; optional due date; no automatic business/payment approval."""
    if not isinstance(values, dict):
        raise ValueError('invalid_fields_container')
    reasons = []
    for field in REQUIRED_FIELDS:
        if not isinstance(values.get(field), str) or not values[field].strip():
            reasons.append({'field': field, 'code': 'missing_or_invalid_required_value'})
    for field in ('InvoiceDate', 'DueDate'):
        if values.get(field) not in (None, ''):
            try:
                iso_date(values[field])
            except (ValueError, TypeError):
                reasons.append({'field': field, 'code': 'invalid_calendar_date'})
    amount = values.get('InvoiceTotal')
    if amount not in (None, ''):
        try:
            if not isinstance(amount, str) or not re.fullmatch(r'-?\d+(?:\.\d+)?', amount):
                raise ValueError('invalid_decimal')
            if not Decimal(amount).is_finite():
                raise ValueError('nonfinite_decimal')
        except (ValueError, InvalidOperation):
            reasons.append({'field': 'InvoiceTotal', 'code': 'invalid_gross_decimal'})
    if not grounded:
        reasons.append({'code': 'source_grounding_unverified'})
    return {'policy_version': 'poc-1.0', 'reasons': reasons, 'automatic_approval': False,
            'status': (failure_status('extraction') if not grounded else
                       failure_status('validation') if reasons else 'Pflichtfelder geprüft')}


def _safe_component(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError('missing_filename_value_requires_review')
    original = unicodedata.normalize('NFC', value)
    safe = re.sub(r'[<>:"/\\|?*\x00-\x1f\x7f]', '_', original).strip(' .')
    safe = re.sub(r'\s+', ' ', safe)
    if not safe:
        safe = 'value-' + hashlib.sha256(original.encode()).hexdigest()[:12]
    if len(safe) > 64:
        safe = safe[:48] + '-' + hashlib.sha256(original.encode()).hexdigest()[:12]
    return safe


def filing_path(invoice_date, invoice_number, supplier, *, existing=(), record_id=None):
    """Display DD.MM.YYYY only at filing; missing business keys block filing."""
    day = iso_date(invoice_date)
    stem = f'{day:%d.%m.%Y}_{_safe_component(invoice_number)}_{_safe_component(supplier)}'
    path = f'{day:%Y/%m}/{stem}.pdf'
    if path in existing:
        if not isinstance(record_id, str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,64}', record_id):
            raise ValueError('filename_collision_requires_record_id')
        path = f'{day:%Y/%m}/{stem}_{record_id}.pdf'
        if path in existing:
            raise ValueError('filename_collision_requires_review')
    return path
