"""Offline Workflow 2 response handling; no calls, reservations or register writes.

Source continuity and durable call reservations belong to the trusted caller.
This adapter is not executed by the prepared native connector. It never grants
payment approval, completes a case, files a document or archives an email.
"""
import json
from decimal import Decimal
import sys

from extract_invoice import ROOT, Blocked
from refine_invoice import validate_poc_fields

sys.path.insert(0, str(ROOT / 'src'))
from poc_contract import TARGET_FIELDS, failure_status, find_duplicate, validate_fields


def _unique_object(pairs):
    value = {}
    for key, item in pairs:
        if key in value:
            raise ValueError('duplicate_json_key')
        value[key] = item
    return value


def _json_object(text):
    if not isinstance(text, str) or not text.strip() or len(text) > 40000:
        raise ValueError('invalid_response_json')
    def reject_constant(value):
        raise ValueError('nonfinite_json')
    result = json.loads(text, object_pairs_hook=_unique_object, parse_constant=reject_constant)
    if not isinstance(result, dict):
        raise ValueError('response_object_required')
    return result


def di_source(response):
    """Use one completed invoice result, never poll or truncate source text."""
    try:
        result = response['analyzeResult']
        content = result['content']
        if (response.get('status') != 'succeeded' or result.get('modelId') != 'prebuilt-invoice'
                or not isinstance(result.get('documents'), list) or len(result['documents']) != 1
                or not isinstance(result['documents'][0], dict)
                or not isinstance(content, str) or not content.strip() or len(content) > 12000):
            raise ValueError('invalid_di_result')
    except (KeyError, TypeError, AttributeError):
        raise ValueError('invalid_di_result') from None
    return content


def interpret(case, di, completion, *, expected_model, completed_records=(), candidates_complete=False):
    """Prepare a narrow conditional write plan; caller owns source/ETag gates.

    Candidate rows must be authoritative and fully paginated before DUP-01 can
    clear. No caller-supplied Ground Truth or net/tax target fields are used.
    Earlier source receipts/transport IDs are preserved by omitting those fields
    from the partial patch. Failed responses never overwrite business values.
    """
    if (not isinstance(case, dict) or case.get('SourceState') != 'Stored'
            or not all(isinstance(case.get(k), str) and case[k].strip()
                       for k in ('RecordId', 'SourceFileId'))):
        raise ValueError('authoritative_stored_case_required')
    if case.get('ProcessingStatus') == 'Abgeschlossen':
        raise ValueError('completed_case_is_immutable')
    if not isinstance(expected_model, str) or not expected_model.strip():
        raise ValueError('expected_returned_model_required')
    result = {'automatic_approval': False, 'manual_review_required': True,
              'cloud_writes': 0, 'model_calls': 0, 'normal_progression_allowed': False,
              'source_verification_performed': False, 'requires_versioned_write_and_readback': True,
              'expected_RecordId': case['RecordId'], 'expected_SourceFileId': case['SourceFileId']}

    def failed(reason):
        return {**result, 'outcome': 'extraction_rejected', 'reasons': [reason],
                'patch': {'ProcessingStatus': failure_status('extraction'), 'ErrorReason': reason}}

    try:
        source = di_source(di)
    except ValueError:
        return failed('di_result_missing_incomplete_or_unbounded')
    try:
        if not isinstance(completion, dict) or completion.get('model') != expected_model:
            return failed('refinement_model_unverified')
        choices = completion.get('choices')
        if not isinstance(choices, list) or len(choices) != 1 or not isinstance(choices[0], dict):
            return failed('refinement_choice_invalid')
        choice = choices[0]
        message = choice.get('message')
        if (choice.get('finish_reason') != 'stop' or not isinstance(message, dict)
                or message.get('refusal') or message.get('tool_calls') or message.get('function_call')
                or message.get('role') != 'assistant'):
            return failed('refinement_incomplete_or_refused_no_retry')
        usage = completion.get('usage')
        if (not isinstance(usage, dict)
                or any(type(usage.get(k)) is not int or usage[k] < 0
                       for k in ('prompt_tokens', 'completion_tokens', 'total_tokens'))
                or usage['completion_tokens'] > 1024
                or usage['total_tokens'] != usage['prompt_tokens'] + usage['completion_tokens']):
            return failed('refinement_usage_unverified')
        fields = _json_object(message.get('content'))
        validate_poc_fields(fields, source)
    except (Blocked, ValueError, TypeError, KeyError, AttributeError, IndexError, OverflowError, RecursionError):
        return failed('refinement_schema_or_source_grounding_invalid')

    values = {name: fields[name]['value'] for name in TARGET_FIELDS}
    validation = validate_fields(values, grounded=True)
    result.update(validation=validation, usage={k: usage[k] for k in
                  ('prompt_tokens', 'completion_tokens', 'total_tokens')},
                  outcome='required_values_missing' if validation['reasons'] else 'fields_checked')
    patch = {'ProcessingStatus': validation['status'],
             'RefinedJson': json.dumps(fields, ensure_ascii=False, allow_nan=False),
             'ErrorReason': json.dumps(validation['reasons'], ensure_ascii=False) if validation['reasons'] else ''}
    if validation['reasons']:
        return {**result, 'patch': patch, 'reasons': validation['reasons']}
    for name in ('VendorName', 'InvoiceId', 'InvoiceDate', 'DueDate'):
        patch[name] = values[name] or None
    patch['GrossCanonical'] = format(Decimal(values['InvoiceTotal']), 'f')
    if any(len(patch[name] or '') > 255 for name in ('VendorName', 'InvoiceId', 'GrossCanonical')):
        return failed('refinement_value_exceeds_register_limit')
    # SharePoint Number stores numeric JSON; preserve the exact decimal string
    # in GrossCanonical. Defer Number conversion to the native write adapter.
    patch['CurrencyCode'] = fields['InvoiceTotal']['currency']
    if candidates_complete is not True:
        return {**result, 'patch': patch, 'outcome': 'duplicate_candidates_pending',
                'reasons': ['complete_authoritative_duplicate_candidates_required']}
    if (not isinstance(completed_records, (list, tuple))
            or any(not isinstance(row, dict)
                   or not isinstance(row.get('RecordId'), str) or not row['RecordId'].strip()
                   or not isinstance(row.get('ProcessingStatus'), str)
                   or (row['ProcessingStatus'] == 'Abgeschlossen'
                       and any(not isinstance(row.get(k), str) or not row[k].strip()
                               for k in ('VendorName', 'InvoiceId')))
                   for row in completed_records)):
        raise ValueError('authoritative_duplicate_candidates_invalid')
    duplicate = find_duplicate(case['RecordId'], values['VendorName'], values['InvoiceId'], completed_records)
    if duplicate:
        patch.update(ProcessingStatus=duplicate['ProcessingStatus'], OriginalRecordId=duplicate['OriginalRecordId'],
                     ErrorReason='completed_original_duplicate')
        return {**result, 'patch': patch, 'outcome': 'duplicate_review_required',
                'reasons': ['completed_original_duplicate']}
    # Clear stale duplicate reference only after a complete negative lookup.
    patch.update(ProcessingStatus='Duplikat geprüft', OriginalRecordId=None)
    return {**result, 'patch': patch, 'outcome': 'checks_passed_filing_pending', 'reasons': []}
