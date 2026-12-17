"""Evaluate T05 metadata and register evidence offline. Never fetch signed payloads."""
from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation
import re

from build_automatic_extraction import FIXTURE


INTAKE = ('Reserve_case', 'Verify_bytes', 'Source_ready', 'Read_source_version_before',
          'Source_version_metadata', 'Save_source_receipt', 'Read_saved_receipt',
          'Verify_saved_receipt', 'Count_saved', 'Intake_receipt')
EXTRACTION = ('Workflow2_preflight_receipt', 'DI_Reserved_receipt', 'DI_analyze',
              'DI_accepted', 'GPT_Reserved_receipt', 'GPT_refine', 'GPT_accepted',
              'Merge_validated', 'Readback_validated', 'Writeback_receipt_validated')


def _instant(value):
    stamp = datetime.fromisoformat(value.replace('Z', '+00:00'))
    if stamp.tzinfo is None:
        raise ValueError('timezone_required')
    return stamp


def _run_complete(run, required):
    if run.get('partial') is not False or run.get('status') != 'Succeeded':
        return False
    actions = run['actions']
    states = {a['name']: a['status'] for a in actions}
    if len(states) != len(actions) or not all(states.get(k) == 'Succeeded' for k in required):
        return False
    # A missing destination at the pre-create probe is expected on first intake.
    for action in actions:
        if action['status'] in ('Succeeded', 'Skipped'):
            continue
        if (required == INTAKE and action['name'] == 'Probe_file'
                and action['status'] == 'Failed' and action.get('code') in ('NotFound', '404', 404, 'NotSpecified')
                and states.get('Resolve_probe') == states.get('Only_create_after_404')
                == states.get('Create_source') == 'Succeeded'):
            continue
        return False
    return True


def check_runs(intake, extraction, start):
    """Never infer invoice identity from timestamps or a green overall run alone."""
    try:
        lower = _instant(start)
        current = []
        for report in (intake, extraction):
            if report.get('more') is not False:
                return 'history_incomplete'
            runs = [r for r in report['runs'] if _instant(r['startTime']) >= lower]
            if len(runs) > 1:
                return 'ambiguous_runs'
            current.append(runs[0] if runs else None)
        first, second = current
        if first is None:
            return 'awaiting_intake' if second is None else 'unpaired_extraction'
        if not _run_complete(first, INTAKE):
            return 'inspect_intake'
        if second is None:
            return 'awaiting_extraction'
        if not (_instant(first['startTime']) <= _instant(second['startTime']) < lower + timedelta(days=1)):
            return 'outside_window_or_out_of_order'
        if not _run_complete(second, EXTRACTION):
            return 'inspect_extraction'
        return 'receipts_present_verify_register'
    except (AttributeError, TypeError, KeyError, ValueError, OverflowError):
        return 'history_incomplete'


def _money(value):
    if not re.fullmatch(r'-?[0-9]+(?:\.[0-9]+)?', str(value)):
        raise ValueError('invalid_decimal')
    return Decimal(str(value))


def _date(value):
    if re.fullmatch(r'\d{4}-\d{2}-\d{2}', value):
        return value
    return _instant(value).date().isoformat()


def check_register(row, reference, start, baseline_id):
    """Compare the fresh, uniquely selected register row to the T05 workbook.

    The workbook's gross amount column explicitly specifies EUR. The canonical
    decimal is a consistency check on that amount, not a seventh invoice field.
    """
    filename, expected = reference
    if filename != FIXTURE:
        raise ValueError('wrong_reference')
    try:
        lower = _instant(start)
        if not (baseline_id and row['OriginalFileName'] == filename and
                isinstance(row['RecordId'], str) and row['RecordId'].strip() and
                row['RecordId'] != baseline_id and row['SourceState'] == 'Stored' and
                row['ProcessingStatus'] == 'Pflichtfelder geprüft' and not row.get('ErrorReason') and
                not row.get('OriginalRecordId') and
                lower <= _instant(row['ReceivedAt']) <= _instant(row['Created']) < lower + timedelta(days=1)):
            return {'result': 'wrong_case_or_state'}
        matches = {k: row[k] == expected[k] for k in ('VendorName','InvoiceId')}
        matches.update({k: _date(row[k]) == expected[k] for k in ('InvoiceDate','DueDate')})
        matches['InvoiceTotal'] = _money(row['InvoiceTotal']) == _money(expected['InvoiceTotal'])
        matches['CurrencyCode'] = row['CurrencyCode'] == 'EUR'
        consistent = _money(row['GrossCanonical']) == _money(row['InvoiceTotal'])
        return {'result': 'register_matches' if all(matches.values()) and consistent else 'inspect_register',
                'matches': matches, 'gross_consistent': consistent}
    except (TypeError, ValueError, KeyError, AttributeError, InvalidOperation, OverflowError):
        return {'result':'incomplete_register_evidence'}
