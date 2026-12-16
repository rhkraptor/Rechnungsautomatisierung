"""Build guarded native Workflow 2 register writes without executing them."""
from build_cloud_flow import action
from build_intake_flow import condition, native_security, sp
from poc_contract import failure_status

ORIGINAL_FIELDS = ('Id', 'RecordId', 'SourceState', 'SourceFileId', 'SourcePath', 'RawJson')
RESPONSE = "body('GPT_refine')"
ETAG = ("coalesce(outputs('Read_case')?['headers']?['ETag'],"
        "outputs('Read_case')?['headers']?['etag'],body('Read_case')?['odata.etag'],"
        "body('Read_case')?['@odata.etag'],'')")
ROW = "_api/web/lists(guid'@{parameters('RegisterId')}')/items(@{body('Read_case')?['Id']})"
JSON_FORMAT = 'application/json;odata=minimalmetadata'
REQUIRED = ('VendorName', 'InvoiceId', 'InvoiceDate', 'GrossCanonical')


def value(name):
    return f"{RESPONSE}?['values']?['{name}']"


def validated_response_expression():
    """Require the checked response envelope before consuming its field data."""
    usage = f"{RESPONSE}?['usage']"
    prompt = f"{usage}?['prompt_tokens']"
    completion = f"{usage}?['completion_tokens']"
    total = f"{usage}?['total_tokens']"
    match = {'VendorName': 'VendorName', 'InvoiceId': 'InvoiceId',
             'InvoiceDate': 'InvoiceDate', 'DueDate': 'DueDate', 'GrossCanonical': 'InvoiceTotal'}
    fields = f"{RESPONSE}?['validatedFields']"
    consistent = [f"equals({value(field)},{fields}?['{source}']?['value'])"
                  for field, source in match.items()]
    consistent += [
        f"equals({value('CurrencyCode')},{fields}?['InvoiceTotal']?['currency'])",
        f"equals({value('InvoiceTotal')},{value('GrossCanonical')})",
    ]
    supplied = [f"contains(coalesce({fields}?['{name}'],json('{{}}')),'value')" for name in match.values()]
    supplied += [f"contains(coalesce({RESPONSE}?['values'],json('{{}}')),'{name}')"
                 for name in match.values()]
    bounded = [f"lessOrEquals(length(string(coalesce({value(field)},''))),{limit})"
               for field, limit in {'VendorName': 255, 'InvoiceId': 255, 'GrossCanonical': 255,
                                    'InvoiceDate': 10, 'DueDate': 10, 'CurrencyCode': 3}.items()]
    present = [f"not(empty({value(name)}))" for name in REQUIRED]
    missing = [f"equals({value(name)},null)" for name in REQUIRED]
    return ("@and("
            f"equals({RESPONSE}?['model'],'gpt-5-mini-2025-08-07'),"
            f"greaterOrEquals(coalesce({prompt},-1),0),"
            f"greaterOrEquals(coalesce({completion},-1),0),lessOrEquals(coalesce({completion},1025),1024),"
            f"equals(coalesce({total},-1),add(coalesce({prompt},-1),coalesce({completion},-1))),"
            f"lessOrEquals(length(string({fields})),40000),"
            f"{','.join((*supplied, *consistent, *bounded))},"
            f"equals({RESPONSE}?['source_grounding_validated'],true),"
            f"equals({RESPONSE}?['automatic_approval'],false),"
            f"equals({RESPONSE}?['manual_review_required'],true),"
            f"equals({RESPONSE}?['semantic_assignment_verified'],false),"
            f"equals({RESPONSE}?['filing_completed'],false),"
            f"not(empty({RESPONSE}?['validatedFields'])),"
            f"or(and(equals({RESPONSE}?['ProcessingStatus'],'Pflichtfelder geprüft'),"
            f"{','.join(present)}),and(equals({RESPONSE}?['ProcessingStatus'],'Pflichtfelder fehlen'),"
            f"or({','.join(missing)}))))")


def fail(name):
    return action('Terminate', {'runStatus': 'Failed', 'runError': {
        'code': name, 'message': 'Inspect the register case and its version before any manual recovery.'}})


def http(method, uri, after, headers, body=None):
    parameters = {'dataset': "@parameters('RegisterSiteUrl')", 'parameters/method': method,
                  'parameters/uri': uri, 'parameters/headers': headers}
    if body is not None:
        parameters['parameters/body'] = body
    return sp('HttpRequest', parameters, after)


def outcome_actions(tag, status, reason, *, grounded=False, business_values=False):
    stamp = f'Timestamp_{tag}'
    save = f'Merge_{tag}'
    read = f'Readback_{tag}'
    saved = f"body('{read}')"
    timestamp = f"outputs('{stamp}')"
    # One conditional commit records extraction and validation together.
    # Both entries carry the same write time, never an inferred service duration.
    extraction = (f"{timestamp},' | Datenextraktion erfolgreich',decodeUriComponent('%0A'),"
                  if grounded else '')
    history = ("concat(coalesce(body('Read_case')?['StatusHistory'],''),"
               "if(empty(body('Read_case')?['StatusHistory']),'',decodeUriComponent('%0A')),"
               f"{extraction}{timestamp},' | ',{status},' | ',{reason})")
    patch = {'ProcessingStatus': status, 'StatusChangedAt': timestamp,
             'StatusHistory': history, 'ErrorReason': reason}
    if grounded:
        patch['RefinedJson'] = f"string({RESPONSE}?['validatedFields'])"
    dates = ()
    if business_values:
        patch.update({field: value(field) for field in ('VendorName', 'InvoiceId', 'CurrencyCode', 'GrossCanonical')})
        patch['InvoiceTotal'] = f"float({value('GrossCanonical')},'en-US')"
        dates = ('InvoiceDate', 'DueDate')
        for field in dates:
            canonical = value(field)
            patch[field] = f"if(equals({canonical},null),null,concat({canonical},'T00:00:00Z'))"
    body = "json('{}')"
    proof = [f"equals({saved}?['{name}'],body('Read_case')?['{name}'])" for name in ORIGINAL_FIELDS]
    for field, expected in patch.items():
        body = f"setProperty({body},'{field}',{expected})"
        actual = f"{saved}?['{field}']"
        if field in dates or field == 'StatusChangedAt':
            # REST may omit milliseconds or use a UTC offset rather than Z.
            proof.append(f"if(or(equals({actual},null),equals({expected},null)),"
                         f"equals({actual},{expected}),equals(ticks({actual}),ticks({expected})))")
        elif field == 'ErrorReason' and reason == "''":
            proof.append(f"empty({actual})")
        else:
            proof.append(f"equals({actual},{expected})")
    fields = ','.join((*ORIGINAL_FIELDS, *patch))
    return {
        stamp: action('Compose', "@utcNow('yyyy-MM-ddTHH:mm:ssZ')"),
        save: http('POST', ROW, stamp, {'Accept': JSON_FORMAT, 'Content-Type': JSON_FORMAT,
                   'X-HTTP-Method': 'MERGE', 'IF-MATCH': '@' + ETAG}, '@string(' + body + ')'),
        f'Confirm_merge_{tag}': condition(f"@equals(outputs('{save}')?['statusCode'],204)", {
            read: http('GET', f'{ROW}?$select={fields}', None, {'Accept': JSON_FORMAT}),
            f'Confirm_readback_{tag}': condition(f"@and({','.join(proof)})", {
                f'Writeback_receipt_{tag}': action('Compose', {'register_write_verified': True,
                    'automatic_approval': False, 'duplicate_checks_complete': False, 'filing_completed': False}),
            }, {f'Readback_mismatch_{tag}': fail('register_readback_mismatch')}, read),
        }, {f'Merge_unconfirmed_{tag}': fail('register_merge_unconfirmed')}, save),
    }


def specific_etag_expression(etag):
    """Match one opaque quoted ETag. Pass an expression without its @ prefix."""
    quote = "decodeUriComponent('%22')"
    return (f"and(or(startsWith({etag},{quote}),startsWith({etag},concat('W/',{quote}))),"
            f"endsWith({etag},{quote}),equals(length(split({etag},{quote})),3),"
            f"not(contains({etag},'*')),not(equals({etag},concat({quote},{quote}))),"
            f"not(equals({etag},concat('W/',{quote},{quote}))))")


def writeback_actions(outcome: str) -> dict:
    """Return one branch using the parent flow's private register parameters."""
    if outcome == 'validated':
        writes = {
            'Check_validated_writeback_payload': condition(validated_response_expression(), {
                'Choose_validated_status': condition(
                    f"@equals({RESPONSE}?['ProcessingStatus'],'Pflichtfelder geprüft')",
                    {'Check_number_projection': condition(
                        f"@equals(decimal({value('GrossCanonical')}),"
                        f"decimal(string(float({value('GrossCanonical')},'en-US'))))",
                        outcome_actions('validated', "'Pflichtfelder geprüft'", "''",
                                        grounded=True, business_values=True),
                        {'Reject_number_projection': fail('register_numeric_projection_unverified')})},
                    outcome_actions('missing_required', "'Pflichtfelder fehlen'",
                                    "'required_invoice_values_missing'", grounded=True)),
            }, {'Reject_validated_writeback_payload': fail('register_writeback_response_unverified')}),
        }
    elif outcome in ('di_failed', 'gpt_failed'):
        reason = {'di_failed': 'di_result_missing_incomplete_or_unbounded',
                  'gpt_failed': 'refinement_result_missing_incomplete_or_unverified'}[outcome]
        writes = outcome_actions(outcome, repr(failure_status('extraction')), repr(reason))
    else:
        raise ValueError('unsupported_register_writeback_outcome')

    gate = ("@and(equals(body('Read_case')?['Id'],triggerBody()?['number']),"
            "equals(body('Read_case')?['SourceState'],'Stored'),"
            "not(empty(body('Read_case')?['RecordId'])),not(empty(body('Read_case')?['SourceFileId'])),"
            f"equals(body('Read_case')?['ProcessingStatus'],'Vorgang gestartet'),{specific_etag_expression(ETAG)})")
    result = {f'Check_register_version_{outcome}': condition(gate, writes, {
        f'Reject_register_version_{outcome}': fail('register_case_or_version_unverified')})}
    native_security(result)
    return result
