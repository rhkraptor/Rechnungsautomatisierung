"""Compose a stopped, single-case Power Automate extraction candidate offline.

No credentials, provisioning, deployment, budget initialization or execution.
The binding phase must verify the live environment, registered connector,
secure connection references, approved case, source receipt and preflight.
"""
from argparse import ArgumentParser
from pathlib import Path
import json
import re
import uuid

from build_ai_transport import prepare
from build_cloud_flow import action
from build_execution_control import native_budget_actions
from build_intake_flow import condition, native_security, sp
from build_register_writeback import (ETAG, specific_etag_expression,
                                      validated_response_expression, writeback_actions)
from build_workflow2 import create_source_preflight_flow, control_http, CONTROL
from extract_invoice import Blocked, ROOT, write_json

DI = 'shared_formrecognizer'
GPT = '<private-refinement-connector>'
CASE = "body('Read_case')?['RecordId']"
RECEIPT = "body('Parse_source_receipt')"
ITEM = "first(body('Find_canonical_budget')?['value'])?['ID']"
FINISHED = ['Succeeded', 'Failed', 'TimedOut']


def stop(code):
    return action('Terminate', {'runStatus': 'Failed', 'runError': {
        'code': code, 'message': 'Inspect the case and ledger. No automatic retry.'}})


def require(name, expression, after):
    return condition(expression, {name + '_passed': action('Compose', True)},
                     {name + '_blocked': stop(name)}, after)


def _source(flow):
    """Reuse the read-only flow. A skipped positive receipt must never authorize spending."""
    definition = flow['definition']
    parameters = definition['parameters']
    parameters.update({
        'EnableInference': {'type': 'Bool', 'defaultValue': False},
        'ApprovedItemId': {'type': 'Int', 'defaultValue': 0},
        'ApprovedRecordId': {'type': 'String', 'defaultValue': ''},
        'SourceFolderPath': {'type': 'String', 'defaultValue': ''},
    })
    enabled = definition['actions']['Enabled']
    enabled['expression'] = (
        "@and(parameters('EnableInference'),equals(triggerBody()?['number'],parameters('ApprovedItemId')),"
        "not(empty(trim(parameters('ApprovedRecordId')))),startsWith(parameters('SourceFolderPath'),'/'),"
        + enabled['expression'][1:] + ")")
    enabled['else']['actions'] = {'Disabled': stop('case_not_enabled')}
    reads = enabled['actions']
    request = reads['Read_case']['inputs']['parameters']
    request['parameters/uri'] += ',StatusHistory,OriginalRecordId,RefinedJson'
    request['parameters/headers']['Accept'] = 'application/json;odata=minimalmetadata'
    # Only the receipt projection enters the ParseJson built-in. Keep the full
    # raw register payload inside the protected connector actions.
    reads['Parse_raw']['inputs']['content'] = (
        "@setProperty(json('{}'),'sourceReceipt',json(if(empty(body('Read_case')?['RawJson']),"
        "'{}',body('Read_case')?['RawJson']))?['sourceReceipt'])")
    present = reads['Receipt_present']
    present['expression'] = (
        "@and(equals(body('Read_case')?['Id'],parameters('ApprovedItemId')),"
        f"equals({CASE},parameters('ApprovedRecordId')),"
        "equals(body('Read_case')?['ProcessingStatus'],'Vorgang gestartet'),"
        "empty(body('Read_case')?['OriginalRecordId']),empty(body('Read_case')?['RefinedJson']),"
        "equals(body('Read_case')?['SourcePath'],concat(parameters('SourceFolderPath'),"
        "'/INV-SOURCE-',string(parameters('ApprovedItemId')),'.pdf')),"
        + specific_etag_expression(ETAG) + ',' + present['expression'][1:] + ')')
    # Resolve the approved path independently. Both metadata reads must
    # agree with the receipt and with the ID used to download the bytes.
    present['actions']['Read_source_before'] = sp('GetFileMetadataByPath', {
        'dataset': "@parameters('SourceSiteUrl')", 'path': "@body('Read_case')?['SourcePath']"},
        'Parse_source_receipt')
    budget = present['actions']['Verified_source']['actions']
    budget['Check_unique_key'] = control_http(
        CONTROL + "/fields/getbyinternalnameortitle('LedgerKey')?$select=Required,Indexed,EnforceUniqueValues",
        'Read_control')
    budget['Find_canonical_budget']['runAfter'] = {'Check_unique_key': ['Succeeded']}
    found = budget['One_canonical_budget']
    found['expression'] = ("@and(equals(length(body('Find_canonical_budget')?['value']),1),"
                           "equals(body('Check_unique_key')?['Required'],true),"
                           "equals(body('Check_unique_key')?['Indexed'],true),"
                           "equals(body('Check_unique_key')?['EnforceUniqueValues'],true))")
    checks = found['actions']
    for name, mapping, after in (
        ('Case_services', {'case': "@item()?['case_id']", 'service': "@item()?['service']"}, 'GPT_used'),
        ('Reservation_ids', {'id': "@item()?['reservation_id']"}, 'Case_services'),
    ):
        checks[name] = action('Select', {'from': "@body('Parse_budget')?['attempts']",
                                         'select': mapping}, after)
    ready = checks['Budget_identity_verified']
    ready['runAfter'] = {'Reservation_ids': ['Succeeded']}
    ready['expression'] = ("@and(greater(" + ITEM + ",0),"
                           "less(length(body('DI_used')),5),less(length(body('GPT_used')),5),"
                           "equals(length(union(body('Case_services'),body('Case_services'))),length(body('Case_services'))),"
                           "equals(length(union(body('Reservation_ids'),body('Reservation_ids'))),length(body('Reservation_ids'))),"
                           + ready['expression'][1:] + ")")
    return require('Source_authorization',
                   "@equals(actions('Workflow2_preflight_receipt')?['status'],'Succeeded')", 'Enabled')


def _reservation(service, after):
    """Specialize the existing conditional writer, with distinct action names per service."""
    prefix = service.upper() + '_'
    template = native_budget_actions()
    gate = template['Budget_gate']
    write = gate['actions']
    confirmation = write['Reservation_verified']
    names = set(template) | set(gate['else']['actions']) | set(write)
    names.update(confirmation['actions'])
    names.update(confirmation['else']['actions'])
    bindings = {
        "parameters('ControlListId')": "body('Read_control')?['Id']",
        "parameters('BudgetItemId')": ITEM,
        "parameters('CaseRecordId')": CASE,
        "parameters('SourceFileId')": RECEIPT + "?['file_id']",
        "parameters('SourceETag')": RECEIPT + "?['etag']",
        "parameters('Service')": repr(service),
    }
    # Compare the entire serialized document. An unexpected concurrent
    # addition (even another valid attempt) stops this run for inspection.
    expected = ("string(setProperty(body('Parse_budget'),'attempts',"
                "union(body('Parse_budget')?['attempts'],array(outputs('Reservation')))))")
    write['Save_budget']['inputs']['parameters']['parameters/body'] = (
        "@string(setProperty(json('{}'),'LedgerJson'," + expected + "))")
    confirmation['expression'] = (
        "@and(equals(body('Read_reservation')?['Id']," + ITEM + "),"
        "equals(body('Read_reservation')?['LedgerJson']," + expected + "),"
        + confirmation['expression'][1:] + ")")
    etag = write['Save_budget']['inputs']['parameters']['parameters/headers']['IF-MATCH'][1:]
    previous = ("first(body('Find_canonical_budget')?['value'])?['LedgerJson']" if service == 'di'
                else "body('DI_Read_reservation')?['LedgerJson']")
    continuity = ("equals(length(body('Earlier_case_attempts')),0)" if service == 'di'
                  else "equals(body('Earlier_case_attempts'),array(outputs('DI_Reservation')))")
    template['Earlier_case_attempts'] = action('Query', {
        'from': "@body('Parse_budget')?['attempts']",
        'where': "@equals(item()?['case_id'],parameters('CaseRecordId'))"}, 'Case_used')
    names.add('Earlier_case_attempts')
    gate['runAfter'] = {'Earlier_case_attempts': ['Succeeded']}
    gate['expression'] = (
        "@and(equals(body('Read_budget')?['Id']," + ITEM + "),"
        "equals(body('Read_budget')?['LedgerJson']," + previous + "),"
        + continuity + ',' + specific_etag_expression(etag) + ',' + gate['expression'][1:] + ')')
    # union() must never collapse duplicate attempts or hide malformed entries.
    template['Parse_budget']['inputs']['schema']['properties']['attempts']['uniqueItems'] = True
    attempt = template['Parse_budget']['inputs']['schema']['properties']['attempts']['items']
    for field in ('source_file_id', 'source_etag', 'reserved_utc'):
        attempt['required'].append(field)
        attempt['properties'][field] = {'type': 'string', 'minLength': 1}
    attempt['oneOf'] = [{'properties': {'service': {'enum': [s]},
                                       'completion_tokens': {'enum': [cap]}}}
                        for s, cap in (('di', None), ('gpt', 1024))]
    write['Reservation']['inputs']['service'] = service
    write['Reservation']['inputs']['completion_tokens'] = 1024 if service == 'gpt' else None

    def bind(node):
        if isinstance(node, dict):
            return {(prefix + k if k in names else k): bind(v) for k, v in node.items()}
        if isinstance(node, list):
            return [bind(v) for v in node]
        if isinstance(node, str):
            for name in names:
                node = node.replace("('" + name + "')", "('" + prefix + name + "')")
            for param, expr in bindings.items():
                node = node.replace(param, expr)
        return node

    return {'type': 'Scope', 'actions': bind(template), 'runAfter': {after: ['Succeeded']}}


def _source_unchanged(service, after):
    """Check current file identity/version and case version after each service."""
    file = service + '_current_file'
    row = service + '_current_row'
    current = f"body('{file}')"
    file_read = sp('GetFileMetadataByPath', {'dataset': "@parameters('SourceSiteUrl')",
                                             'path': "@body('Read_case')?['SourcePath']"})
    file_read['runAfter'] = {after: FINISHED}
    row_read = sp('HttpRequest', {
        'dataset': "@parameters('RegisterSiteUrl')", 'parameters/method': 'GET',
        'parameters/uri': "_api/web/lists(guid'@{parameters('RegisterId')}')/items(@{triggerBody()?['number']})?$select=Id,RecordId",
        'parameters/headers': {'Accept': 'application/json;odata=minimalmetadata'}}, file)
    same = (f"@and(equals({current}?['Id'],{RECEIPT}?['file_id']),"
            f"equals({current}?['ETag'],{RECEIPT}?['etag']),equals({current}?['Size'],{RECEIPT}?['size']),"
            f"equals(body('{row}')?['RecordId'],{CASE}),equals({ETAG},{ETAG.replace('Read_case', row)}))")
    guard = service + '_unchanged'
    return {file: file_read, row: row_read, guard: require(guard, same, row)}


def _di_valid():
    result = "body('DI_analyze')?['analyzeResult']"
    content = result + "?['content']"
    docs = result + "?['documents']"
    return ("@and(equals(body('DI_analyze')?['status'],'succeeded'),"
            f"equals({result}?['modelId'],'prebuilt-invoice'),"
            f"equals(length({docs}),1),equals({docs},array(first({docs}))),"
            f"startsWith(string(first({docs})),'{{'),not(equals(first({docs}),string(first({docs})))),"
            f"equals({content},string({content})),not(empty(trim({content}))),lessOrEquals(length({content}),12000))")


def _service(service, operation, call, after):
    """One protected call after a proven reservation. No loop or resubmission."""
    reserve = service + '_reserve'
    authorized = service + '_spend_authorized'
    valid = service + '_valid'
    attempt = service + '_attempt'
    result = service + '_result'
    held = f"@equals(actions('{service}_Reserved_receipt')?['status'],'Succeeded')"
    call['runAfter'] = {}
    check = _di_valid() if service == 'DI' else validated_response_expression()
    failure = service.lower() + '_failed'
    failed_write = writeback_actions(failure)
    # A recorded stage failure still ends this run. No success branch can
    # consume a skipped, failed or malformed model response.
    terminate = stop(failure)
    terminate['runAfter'] = {next(iter(failed_write)): ['Succeeded']}
    failed_write[service + '_stop'] = terminate
    return {
        reserve: _reservation(service.lower(), after),
        authorized: require(authorized, held, reserve),
        attempt: {'type': 'Scope', 'runAfter': {authorized: ['Succeeded']}, 'actions': {
            operation: call, valid: action('Compose', check, operation)}},
        **_source_unchanged(service, attempt),
        result: condition(
            f"@and(equals(actions('{attempt}')?['status'],'Succeeded'),"
            f"equals(actions('{valid}')?['status'],'Succeeded'),equals(outputs('{valid}'),true))",
            {service + '_accepted': action('Compose', True)}, failed_write, service + '_unchanged'),
    }


def create_extraction_flow(config):
    """Only materialize fragments from the same package as the registered hook."""
    fragments = prepare(config)['fragments']
    candidate = create_source_preflight_flow()
    flow = candidate['properties']
    flow['displayName'] = 'INV-POC-02-Invoice-Extraction'
    for api in (DI, GPT):
        flow['connectionReferences'][api] = {
            'id': '/providers/Microsoft.PowerApps/apis/' + api,
            'connectionName': '<existing-connection>', 'source': 'Embedded'}
    actions = flow['definition']['actions']
    actions['Source_authorization'] = _source(flow)
    actions.update(_service('DI', 'DI_analyze', fragments['DI_analyze'], 'Source_authorization'))
    actions.update(_service('GPT', 'GPT_refine', fragments['GPT_refine'], 'DI_result'))
    write = writeback_actions('validated')
    write['Check_register_version_validated']['runAfter'] = {'GPT_result': ['Succeeded']}
    actions.update(write)
    native_security(actions)
    return candidate


def prepare_stopped_binding(config, transport, registered, inventory, connections, *, complete):
    """Resolve existing connection names from sanitized, same-environment snapshots.

    The caller obtains fresh metadata and verifies the registered code separately.
    No credential input or reference provisioning. Never enable the resulting flow.
    """
    from deploy_execution_control import prepare_helper

    if complete is not True:
        raise Blocked('incomplete_inventory')
    expected = prepare(transport)
    if (registered.get('statecode') != 0
            or registered.get('displayname') != 'INV-POC-AI-Refinement'
            or json.loads(registered['openapidefinition']) != expected['api_definition']
            or registered['customcodeblobcontent'].replace('\r\n', '\n').strip()
            != expected['script'].replace('\r\n', '\n').strip()
            or json.loads(registered['scriptoperations']) != ['RefineInvoice']
            or json.loads(registered['connectionparameters'])
            != expected['api_properties']['properties']['connectionParameters']):
        raise Blocked('registered_refinement_mismatch')
    matches = [row for row in inventory if row['properties'].get('displayName') == registered['displayname']]
    if len(matches) != 1:
        raise Blocked('ambiguous_refinement_connector')
    api = matches[0]['name']
    meta = matches[0]['properties']
    if (not re.fullmatch(r'shared_[A-Za-z0-9_-]{1,240}', api)
            or meta.get('isCustomApi') is not True
            or meta.get('environment', {}).get('name') != config['environment_name']
            or str(uuid.UUID(meta['xrmConnectorId'])) != str(uuid.UUID(registered['connectorid']))
            or meta.get('scriptOperations') != ['RefineInvoice']):
        raise Blocked('refinement_identity_mismatch')
    base, _ = prepare_helper(config, 'source-preflight')
    props = base['properties']
    definition = create_extraction_flow(transport)['properties']['definition']
    definition['parameters'].update(props['definition']['parameters'])
    definition['parameters']['SourceFolderPath']['defaultValue'] = config['source_folder_path']
    props['definition'] = definition
    missing = []
    for connector, logical in ((DI, 'new_invpoc_di'), (api, 'new_invpoc_refinement')):
        target = '/providers/Microsoft.PowerApps/apis/' + connector
        rows = [r for r in connections if r.get('api_id') == target]
        if (len(rows) != 1 or rows[0].get('statuses') != ['Connected']
                or not re.fullmatch(r'[A-Za-z0-9_-]{1,255}', rows[0].get('name') or '')):
            missing.append('di' if connector == DI else 'refinement')
            continue
        props['connectionReferences'][connector] = {
            'runtimeSource': 'embedded', 'impersonation': {}, 'api': {'name': connector},
            'connection': {'name': rows[0]['name'], 'connectionReferenceLogicalName': logical}}
    if missing:
        raise Blocked('missing_or_ambiguous_connections_' + '_'.join(missing))

    def authenticate(actions):
        for item in actions.values():
            if item['type'] == 'OpenApiConnection':
                host = item['inputs']['host']
                if host['connectionName'] == GPT:
                    host.update(connectionName=api, apiId='/providers/Microsoft.PowerApps/apis/' + api)
                item['inputs']['authentication'] = "@parameters('$authentication')"
            authenticate(item.get('actions', {}))
            authenticate(item.get('else', {}).get('actions', {}))

    authenticate(definition['actions'])
    return base


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('--config', required=True, type=Path, help='Private transport config used for registration')
    args = parser.parse_args()
    path = args.config.resolve()
    private = (ROOT / 'private').resolve()
    if not path.is_relative_to(private):
        raise Blocked('private_configuration_required')
    candidate = create_extraction_flow(json.loads(path.read_text(encoding='utf-8-sig')))
    folder = private / 'workflow2-preparation'
    folder.mkdir(exist_ok=True)
    write_json(folder / 'extraction-stopped.private.json', candidate)
    print('Stopped extraction candidate prepared privately. No deployment, reservations or model calls.')


if __name__ == '__main__':
    main()
