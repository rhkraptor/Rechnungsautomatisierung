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
