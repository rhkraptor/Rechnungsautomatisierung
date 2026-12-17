"""Specialize the verified extraction worker for a single synthetic handoff.

Offline only. The caller supplies the original, disabled worker template and
the recorded baseline case. The returned trigger is disabled by default.
"""
from copy import deepcopy
from uuid import UUID

from build_cloud_flow import SECURE
from build_intake_flow import register
from extract_invoice import Blocked


FIXTURE = 'T05_zwei_positionen.pdf'
FIXTURE_BYTES = 2371
START = "parameters('HandoffStartUtc')"
END = f"addHours({START},24)"
NOW = f"and(greaterOrEquals(ticks(utcNow()),ticks({START})),less(ticks(utcNow()),ticks({END})))"
EVENT = 'triggerBody()'
ROW = "body('Read_case')"


def _during_window(row, key):
    timestamp = f"ticks(coalesce({row}?['{key}'],'2000-01-01T00:00:00Z'))"
    return f"and(greaterOrEquals({timestamp},ticks({START})),lessOrEquals({timestamp},ticks(utcNow())))"


def _event_filter():
    # SharePoint's trigger returns expanded choice objects. The REST read
    # below independently checks the plain choice values and row version.
    return (
        "@and(parameters('EnableInference'),parameters('EnablePreflight'),"
        f"{NOW},{_during_window(EVENT,'Created')},{_during_window(EVENT,'ReceivedAt')},"
        "greater(coalesce(triggerBody()?['ID'],0),0),"
        f"equals(triggerBody()?['OriginalFileName'],'{FIXTURE}'),"
        "equals(triggerBody()?['SourceState']?['Value'],'Stored'),"
        "equals(triggerBody()?['ProcessingStatus']?['Value'],'Vorgang gestartet'),"
        "not(empty(triggerBody()?['RecordId'])),not(empty(triggerBody()?['SourceFileId'])),"
        "not(empty(triggerBody()?['TransportMessageId'])),not(empty(triggerBody()?['TransportAttachmentId'])),"
        "contains(coalesce(triggerBody()?['RawJson'],''),'sourceReceipt'),"
        "empty(triggerBody()?['OriginalRecordId']),empty(triggerBody()?['RefinedJson']))")


def _bind_event(node):
    """Bind all preflight, service and success/failure writeback paths."""
    if isinstance(node, dict):
        return {key: _bind_event(value) for key, value in node.items()}
    if isinstance(node, list):
        return [_bind_event(item) for item in node]
    if isinstance(node, str):
        return (node.replace("triggerBody()?['number']", "triggerBody()?['ID']")
                .replace("parameters('ApprovedItemId')", "triggerBody()?['ID']")
                .replace("parameters('ApprovedRecordId')", "triggerBody()?['RecordId']"))
    return node


def _require(step, *guards):
    step['expression'] = '@and(' + ','.join((*guards, step['expression'][1:])) + ')'


def automatic_candidate(template, baseline_record_id):
    """Consume only a clean template. Never recycle an enabled pilot."""
    candidate = deepcopy(template)
    definition = candidate['properties']['definition']
    params = definition['parameters']
    if (set(definition['triggers']) != {'manual'}
            or params['EnablePreflight']['defaultValue'] is not False
            or params['EnableInference']['defaultValue'] is not False
            or params['ApprovedItemId']['defaultValue'] != 0
            or params['ApprovedRecordId']['defaultValue'] != ''):
        raise Blocked('clean_extraction_template_required')
    try:
        baseline = UUID(str(baseline_record_id))
    except ValueError as exc:
        raise Blocked('invalid_baseline_case') from exc
    if str(baseline) != baseline_record_id or not baseline.int:
        raise Blocked('invalid_baseline_case')
    del params['ApprovedItemId'], params['ApprovedRecordId']
    params['BaselineRecordId'] = {'type': 'String', 'defaultValue': baseline_record_id}
    params['HandoffStartUtc'] = {'type': 'String', 'defaultValue': '2000-01-01T00:00:00Z'}
    trigger = register('GetOnUpdatedItems', {})
    del trigger['runAfter']
    trigger['inputs'].pop('retryPolicy')
    trigger['inputs']['authentication'] = "@parameters('$authentication')"
    trigger.update(recurrence={'frequency': 'Minute', 'interval': 5},
                   splitOn="@triggerOutputs()?['body/value']",
                   conditions=[{'expression': _event_filter()}],
                   runtimeConfiguration={'concurrency': {'runs': 1}, **deepcopy(SECURE)})
    definition['triggers'] = {'Invoice_stored': trigger}
    actions = definition['actions']
    enabled = actions['Enabled']
    # Retain the preflight configuration checks. Replace the manual ID
    # comparison explicitly so it cannot become a tautology on an event.
    manual = "equals(triggerBody()?['number'],parameters('ApprovedItemId'))"
    if enabled['expression'].count(manual) != 1:
        raise Blocked('manual_gate_changed')
    enabled['expression'] = enabled['expression'].replace(manual, _event_filter()[1:])
    definition['actions'] = actions = _bind_event(actions)
    reads = actions['Enabled']['actions']
    request = reads['Read_case']['inputs']['parameters']
    request['parameters/uri'] += ',Created,ReceivedAt,OriginalFileName,TransportMessageId,TransportAttachmentId'
    receipt = reads['Receipt_present']
    matches = [f"equals({ROW}?['{key}'],{EVENT}?['{key}'])" for key in (
        'OriginalFileName', 'TransportMessageId', 'TransportAttachmentId',
        'SourceFileId', 'SourcePath', 'RawJson')]
    _require(receipt, _during_window(ROW, 'Created'), _during_window(ROW, 'ReceivedAt'),
             "not(equals(body('Read_case')?['RecordId'],parameters('BaselineRecordId')))", *matches)
    source = receipt['actions']['Verified_source']
    _require(source, f"equals(body('Parse_source_receipt')?['size'],{FIXTURE_BYTES})")
    # Require exactly the original IT-01 pair. Any additional reservation,
    # including a partial attempt, ends this test window for all invoices.
    budget = source['actions']['One_canonical_budget']['actions']['Budget_identity_verified']
    guards = ["equals(length(body('Parse_budget')?['attempts']),2)"]
    for service in ('DI', 'GPT'):
        used = f"body('{service}_used')"
        guards.extend([f"equals(length({used}),1)",
                       f"equals(first({used})?['case_id'],parameters('BaselineRecordId'))"])
        _require(actions[service + '_reserve']['actions'][service + '_Budget_gate'], NOW)
        _require(actions[service + '_spend_authorized'], NOW)
    _require(budget, *guards)
    return candidate
