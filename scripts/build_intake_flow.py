"""Build the current stopped Workflow 1 and gross-only register schema offline.

Uses documented Outlook/SharePoint connector operations. One synthetic PDF
save/readback passed; full intake/register/archive remain unverified.
No deployment, permission grant, file creation in cloud, email or inference occurs.
"""
from copy import deepcopy
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import uuid

from build_cloud_flow import action, connector, SECURE
from extract_invoice import ROOT, write_json

sys.path.insert(0, str(ROOT / 'src'))
from poc_contract import STATUS


def current_register_schema():
    columns = []
    for name in ('RecordId', 'VendorName', 'InvoiceId', 'OriginalRecordId', 'CurrencyCode',
                 'SourceFileId', 'SourceSHA256', 'OriginalFileName', 'TransportMessageId',
                 'TransportAttachmentId', 'GrossCanonical'):
        column = {'name': name, 'required': name == 'RecordId', 'text': {'maxLength': 255}}
        if name in ('RecordId', 'TransportMessageId', 'TransportAttachmentId'):
            column['indexed'] = True
        if name == 'RecordId':
            column['enforceUniqueValues'] = True
        columns.append(column)
    for name in ('InvoiceDate', 'DueDate', 'ReceivedAt', 'StatusChangedAt'):
        columns.append({'name': name, 'required': name in ('ReceivedAt', 'StatusChangedAt'),
                        'dateTime': {'format': 'dateOnly' if name in ('InvoiceDate', 'DueDate') else 'dateTime'}})
    columns.append({'name': 'InvoiceTotal', 'required': False, 'number': {'decimalPlaces': 'automatic'}})
    for name in ('SourcePath', 'DocumentUrl', 'ErrorReason', 'StatusHistory', 'RawJson', 'RefinedJson'):
        columns.append({'name': name, 'required': False,
                        'text': {'allowMultipleLines': True, 'textType': 'plain'}})
    columns += [
        {'name': 'ProcessingStatus', 'required': True, 'choice': {'allowTextEntry': False,
         'choices': ['Vorgang gestartet', 'Ungültige Datei', 'Datenextraktion erfolgreich',
                     'Datenextraktion fehlgeschlagen', 'Pflichtfelder geprüft', 'Pflichtfelder fehlen',
                     'Duplikat geprüft', 'Duplikat erkannt', 'Ablage erfolgreich',
                     'Ablage fehlgeschlagen', 'Dokupfad fehlt', 'Abgeschlossen']}},
        {'name': 'SourceState', 'required': True, 'choice': {'allowTextEntry': False,
         'choices': ['Pending', 'Stored']}}]
    return {'displayName': 'INV-POC-Invoice-Register', 'list': {'template': 'genericList'},
            'description': 'Synthetic POC cases; transport reservations are not email-status records.',
            'columns': columns}


def condition(expression, yes, no=None, after=None, statuses=None):
    return {'type': 'If', 'expression': expression, 'actions': yes,
            'else': {'actions': no or {}},
            'runAfter': {after: statuses or ['Succeeded']} if after else {}}


def error(reason, stage='storage', after=None):
    return action('AppendToArrayVariable', {'name': 'Errors', 'value': {
        'stage': stage, 'reason': reason, 'status': STATUS.get(stage, 'Ungültiges Dateiformat')}}, after)


def set_var(name, value, after=None):
    return action('SetVariable', {'name': name, 'value': value}, after)


def sp(operation, parameters, after=None):
    return connector('shared_sharepointonline', operation, parameters, after)


def register(operation, parameters, after=None):
    return sp(operation, {'dataset': "@parameters('RegisterSiteUrl')",
                          'table': "@parameters('RegisterId')", **parameters}, after)


def native_security(actions):
    """The tenant rejects secure outputs on Compose/variable built-ins.

    Protect connector payloads; internal summaries contain only counters/reasons.
    Keep the historical generator unchanged instead of claiming it was validated.
    """
    for item in actions.values():
        if item['type'] not in ('OpenApiConnection', 'Http'):
            runtime = item.get('runtimeConfiguration', {})
            runtime.pop('secureData', None)
            if not runtime:
                item.pop('runtimeConfiguration', None)
        native_security(item.get('actions', {}))
        native_security(item.get('else', {}).get('actions', {}))


def create_intake_flow():
    parameters = {'$connections': {'type': 'Object', 'defaultValue': {}},
                  '$authentication': {'type': 'SecureObject', 'defaultValue': {}},
                  'EnableIntake': {'type': 'Bool', 'defaultValue': False},
                  'DiagnosticOnly': {'type': 'Bool', 'defaultValue': True},
                  'StorageReadWriteVerified': {'type': 'Bool', 'defaultValue': False},
                  'CaseLedgerVerified': {'type': 'Bool', 'defaultValue': False},
                  'EnableArchival': {'type': 'Bool', 'defaultValue': False},
                  'ArchiveTargetVerified': {'type': 'Bool', 'defaultValue': False},
                  'EnableFaultSimulation': {'type': 'Bool', 'defaultValue': False},
                  'FaultTestSubject': {'type': 'String', 'defaultValue': '[POC-RECHNUNG] TC-15'},
                  'FaultAttachmentName': {'type': 'String', 'defaultValue': '<test-only-attachment>'}}
    for name in ('SourceSiteUrl', 'SourceFolderPath', 'RegisterSiteUrl', 'RegisterId',
                 'ArchiveFolderId', 'TestSender'):
        parameters[name] = {'type': 'String', 'defaultValue': '<configure-privately>'}

    # One serialized writer. The same connector message/attachment IDs reuse a
    # stable reserved case; changed IDs/redelivery semantics require live tests.
    quote = "decodeUriComponent('%27')"
    def escaped(value):
        return f'replace({value},{quote},concat({quote},{quote}))'
    msg = "if(empty(triggerBody()?['internetMessageId']),triggerBody()?['id'],triggerBody()?['internetMessageId'])"
    att = "items('Each_attachment')?['id']"
    lookup = f"@concat('TransportMessageId eq ',{quote},{escaped(msg)},{quote},' and TransportAttachmentId eq ',{quote},{escaped(att)},{quote})"
    choose = condition("@equals(length(body('Find_case')?['value']),0)", {
        'New_case_id': action('Compose', '@guid()'),
        'Reserve_case': register('PostItem', {
            'item/Title': "@outputs('New_case_id')", 'item/RecordId': "@outputs('New_case_id')",
            'item/TransportMessageId': '@'+msg, 'item/TransportAttachmentId': '@'+att,
            'item/OriginalFileName': "@items('Each_attachment')?['name']",
            'item/ReceivedAt': "@triggerBody()?['receivedDateTime']",
            'item/StatusChangedAt': '@utcNow()', 'item/ProcessingStatus/Value': 'Vorgang gestartet',
            'item/SourceState/Value': 'Pending'}, 'New_case_id'),
        'New_row': set_var('CurrentRow', "@body('Reserve_case')?['ID']", 'Reserve_case'),
        'New_id': set_var('CurrentCase', "@outputs('New_case_id')", 'New_row')}, {
        'Existing_row': set_var('CurrentRow', "@first(body('Find_case')?['value'])?['ID']"),
        'Existing_id': set_var('CurrentCase', "@first(body('Find_case')?['value'])?['RecordId']", 'Existing_row')})
    # Integer List IDs, not user-editable record text, form the source filename.
    # The dedicated source directory must be bound to this one case register.
    path = "@concat(parameters('SourceFolderPath'),'/INV-SOURCE-',string(variables('CurrentRow')),'.pdf')"
    # Probe only creates after a real 404; 401/403/timeouts never become creates.
    probe_result = condition("@equals(outputs('Probe_file')?['statusCode'],200)", {
        'Existing_file': action('Compose', 'Read existing bytes; never blindly overwrite.')}, {
        'Only_create_after_404': condition("@equals(outputs('Probe_file')?['statusCode'],404)", {
            'Create_source': sp('CreateFile', {'dataset': "@parameters('SourceSiteUrl')",
                'folderPath': "@parameters('SourceFolderPath')",
                'name': "@concat('INV-SOURCE-',string(variables('CurrentRow')),'.pdf')",
                'body': "@base64ToBinary(body('Get_attachment')?['contentBytes'])"})}, {
            'Probe_blocked': error('source_probe_failed')})}, 'Probe_file', ['Succeeded', 'Failed', 'TimedOut'])
    save_steps = {
        'Choose_case': choose,
        'Probe_file': sp('GetFileMetadataByPath', {'dataset': "@parameters('SourceSiteUrl')", 'path': path}, 'Choose_case'),
        'Resolve_probe': probe_result,
        'Read_back': sp('GetFileContentByPath', {'dataset': "@parameters('SourceSiteUrl')", 'path': path}, 'Resolve_probe'),
        'Verify_bytes': condition("@and(not(empty(body('Get_attachment')?['contentBytes'])),equals(body('Read_back')?['$content'],body('Get_attachment')?['contentBytes']))", {
            'File_metadata': sp('GetFileMetadataByPath', {'dataset': "@parameters('SourceSiteUrl')", 'path': path}),
            'Receipt_identity': condition("@and(greater(variables('CurrentRow'),0),not(empty(body('File_metadata')?['Id'])))", {
                'Save_source_receipt': register('PatchItem', {'id': "@variables('CurrentRow')",
                    'item/SourceFileId': "@body('File_metadata')?['Id']", 'item/SourcePath': path,
                    'item/SourceState/Value': 'Stored', 'item/ErrorReason': ''}),
                'Read_saved_receipt':sp('HttpRequest',{
                    'dataset':"@parameters('RegisterSiteUrl')",'parameters/method':'GET',
                    'parameters/uri':"_api/web/lists(guid'@{parameters('RegisterId')}')/items(@{variables('CurrentRow')})?$select=RecordId,SourceFileId,SourcePath,SourceState",
                    'parameters/headers':{'Accept':'application/json;odata=nometadata'}},'Save_source_receipt'),
                'Verify_saved_receipt':condition("@and(equals(body('Read_saved_receipt')?['RecordId'],variables('CurrentCase')),equals(body('Read_saved_receipt')?['SourceFileId'],body('File_metadata')?['Id']),equals(body('Read_saved_receipt')?['SourceState'],'Stored'),equals(body('Read_saved_receipt')?['SourcePath'],"+path[1:]+"))",{
                    'Count_saved':action('IncrementVariable',{'name':'Saved','value':1})},{
                    'Receipt_mismatch':error('register_source_receipt_mismatch')},'Read_saved_receipt')}, {
                'Missing_file_identity': error('source_metadata_missing')}, 'File_metadata')}, {
            'Readback_mismatch': error('source_readback_mismatch')}, 'Read_back')}
    # Never form a source path or write bytes before the case identity is valid.
    file_steps = {name:value for name,value in save_steps.items() if name != 'Choose_case'}
    file_steps['Probe_file']['runAfter'] = {}
    save_steps = {'Choose_case':choose, 'Reserved_case_verified':condition(
        "@and(greater(variables('CurrentRow'),0),not(empty(variables('CurrentCase'))))",
        file_steps, {'Case_identity_missing':error('case_identity_missing')}, 'Choose_case')}
    process = {
        'Get_attachment': connector('shared_office365', 'GetAttachment_V2', {
            'messageId': "@triggerBody()?['id']", 'attachmentId': '@'+att}),
        'Attachment_size': condition("@and(greater(int(coalesce(body('Get_attachment')?['size'],0)),0),lessOrEquals(int(coalesce(body('Get_attachment')?['size'],0)),20000000),not(empty(body('Get_attachment')?['contentBytes'])))", {
            'Find_case': register('GetItems', {'$filter': lookup, '$top': 2}),
            'Unique_case': condition("@lessOrEquals(length(body('Find_case')?['value']),1)", save_steps,
                                     {'Ambiguous_case': error('transport_identity_ambiguous')}, 'Find_case')}, {
            'Invalid_size': error('attachment_bytes_missing_or_oversized')}, 'Get_attachment')}
    # Fault injection is a synthetic local branch, NOT actual connector fault proof.
    real_or_fault = condition("@and(parameters('EnableFaultSimulation'),equals(triggerBody()?['subject'],parameters('FaultTestSubject')),equals(items('Each_attachment')?['name'],parameters('FaultAttachmentName')))", {
        'Simulated_failure': error('simulated_storage_failure')}, {
        'Try_save': {'type': 'Scope', 'actions': process, 'runAfter': {}},
        'Catch_save': error('storage_operation_failed', after='Try_save')})
    real_or_fault['else']['actions']['Catch_save']['runAfter']['Try_save'] = ['Failed', 'TimedOut']
    real_or_fault['else']['actions']['Persist_storage_failure'] = condition(
        "@greater(variables('CurrentRow'),0)", {
            'Record_storage_failure':register('PatchItem', {'id':"@variables('CurrentRow')",
                'item/ErrorReason':'storage_operation_failed'})}, after='Catch_save')
    valid_pdf = condition("@and(endsWith(toLower(coalesce(items('Each_attachment')?['name'],'')),'.pdf'),equals(coalesce(items('Each_attachment')?['isInline'],false),false),not(empty(items('Each_attachment')?['id'])))", {
        'Transport_identity_fits':condition("@lessOrEquals(length(items('Each_attachment')?['id']),255)",{
            'Fault_or_save':real_or_fault},{'Transport_id_too_long':error('attachment_identity_exceeds_register_limit')})},
        {'Disallowed': error('disallowed_attachment', 'format')}, 'Reset_case')
    loop = {'type': 'Foreach', 'foreach': "@coalesce(triggerBody()?['attachments'],json('[]'))",
            'runtimeConfiguration': {'concurrency': {'repetitions': 1}}, 'runAfter': {},
            'actions': {'Reset_row': set_var('CurrentRow', 0),
                        'Reset_case': set_var('CurrentCase', '', 'Reset_row'), 'PDF_or_error': valid_pdf}}
    full = {
        'Each_attachment': loop,
        'Archive_gate': condition("@and(equals(actions('Each_attachment')?['status'],'Succeeded'),greater(variables('Saved'),0),equals(length(variables('Errors')),0),equals(variables('Saved'),length(coalesce(triggerBody()?['attachments'],json('[]')))))", {
            'Archival_authorized': condition("@and(parameters('EnableArchival'),parameters('ArchiveTargetVerified'),not(empty(parameters('ArchiveFolderId'))),not(equals(parameters('ArchiveFolderId'),'<configure-privately>')))", {
                'Move_email': connector('shared_office365', 'MoveV2', {
                'messageId': "@triggerBody()?['id']", 'folderPath': "@parameters('ArchiveFolderId')"}),
                'Archive_failure': error('archive_operation_failed', 'archive', 'Move_email')}, {
                'Archive_disabled': action('Compose', {'stage': 'intake_saved',
                    'outcome': 'saved_verified_email_retained', 'archive_enabled': False,
                    'inference_calls': 0})})}, {
            'Keep_message': action('Compose', {'status': 'E-Mail nicht archivieren',
                'saved': "@variables('Saved')", 'failures': "@variables('Errors')",
                'empty_status': "@if(empty(triggerBody()?['attachments']),'Kein Anhang vorhanden','')"})},
            'Each_attachment', ['Succeeded', 'Failed', 'TimedOut'])}
    full['Archive_gate']['actions']['Archival_authorized']['actions']['Archive_failure']['runAfter']['Move_email'] = ['Failed', 'TimedOut']
    gate = condition("@and(parameters('StorageReadWriteVerified'),parameters('CaseLedgerVerified'),not(empty("+msg+")),lessOrEquals(length(coalesce("+msg+",'')),255))", full, {
        'Configuration_blocked': action('Compose', {'stage':'source_intake','outcome':'blocked',
            'reason':'target_ledger_or_message_identity_not_verified',
            'message_identity_length':"@length(coalesce("+msg+",''))",
            'storage_verified':"@parameters('StorageReadWriteVerified')",
            'ledger_verified':"@parameters('CaseLedgerVerified')"})})
    mode = condition("@parameters('DiagnosticOnly')", {
        'Read_shared_folder': sp('GetFolderMetadataByPath', {'dataset': "@parameters('SourceSiteUrl')",
                                                           'path': "@parameters('SourceFolderPath')"})}, {'Verified_intake': gate})
    definition = {'$schema': 'https://schema.management.azure.com/providers/Microsoft.Logic/schemas/2016-06-01/workflowdefinition.json#',
        'contentVersion': '1.0.0.0', 'parameters': parameters,
        'triggers': {'Synthetic_inbox': {'type': 'OpenApiConnectionNotification',
            'splitOn': "@triggerOutputs()?['body/value']",
            'runtimeConfiguration': {'concurrency': {'runs': 1}, **deepcopy(SECURE)},
            'inputs': {'host': {'apiId': '/providers/Microsoft.PowerApps/apis/shared_office365',
                'connectionName': 'shared_office365', 'operationId': 'OnNewEmailV3'},
                'parameters': {'folderPath': 'Inbox', 'from': "@parameters('TestSender')",
                    'includeAttachments': False, 'fetchOnlyWithAttachment': False,
                    'subjectFilter': '[POC-RECHNUNG] TC-'}}}},
        'actions': {'Initialize': action('InitializeVariable', {'variables': [
            {'name': 'Saved', 'type': 'integer', 'value': 0},
            {'name': 'Errors', 'type': 'array', 'value': []},
            {'name': 'CurrentRow', 'type': 'integer', 'value': 0},
            {'name': 'CurrentCase', 'type': 'string', 'value': ''}]}),
            'Enabled': condition("@and(parameters('EnableIntake'),startsWith(coalesce(triggerBody()?['subject'],''),'[POC-RECHNUNG] TC-'),equals(triggerBody()?['from'],parameters('TestSender')))", {'Diagnostic_or_intake': mode},
                                 {'Disabled': action('Compose', 'No processing enabled.')}, 'Initialize')}, 'outputs': {}}
    native_security(definition['actions'])
    return {'properties': {'displayName': 'INV-POC-01-Email-Intake', 'state': 'Stopped',
        'definition': definition, 'connectionReferences': {name: {
            'id': '/providers/Microsoft.PowerApps/apis/'+name, 'connectionName': '<existing-connection>',
            'source': 'Embedded'} for name in ('shared_office365', 'shared_sharepointonline')}}}


def main():
    folder = ROOT / 'private' / 'pipeline-build' / ('intake-'+str(uuid.uuid4()))
    folder.mkdir(parents=True)
    write_json(folder/'workflow1.private.json', create_intake_flow())
    write_json(folder/'intake-storage.private.json', create_intake_storage_flow())
    write_json(folder/'storage-probe.private.json', create_storage_probe_flow())
    write_json(folder/'register-schema.private.json', current_register_schema())
    write_json(folder/'build-report.private.json', {'status': 'generated_not_deployed',
        'created_at': datetime.now(timezone.utc).isoformat(), 'cloud_calls': 0, 'inference_calls': 0,
        'flow_stopped': True, 'diagnostic_only': True, 'tenant_validated': False, 'import_package': False,
        'gates': ['shared-target connector read/write and trigger', 'case ledger schema/permissions',
                  'native binary readback representation', 'transport redelivery identity',
                  'supported deployment and tester co-owner verification']})
    print('Stopped Workflow 1 candidate:', folder.relative_to(ROOT).as_posix())


def create_diagnostic_flow():
    """Deployable first slice of the same flow: read-only, with no latent writes.

    Full intake branches remain local until storage/ledger approval. This avoids
    requiring a nonexistent register to validate the initial Inbox trigger.
    """
    flow = create_intake_flow()
    definition = flow['properties']['definition']
    names = ('EnableIntake', 'SourceSiteUrl', 'SourceFolderPath', 'TestSender',
             '$authentication', '$connections')
    definition['parameters'] = {k: v for k, v in definition['parameters'].items() if k in names}
    definition['actions'] = {'Enabled': condition(
        "@and(parameters('EnableIntake'),startsWith(coalesce(triggerBody()?['subject'],''),'[POC-RECHNUNG] TC-'),equals(triggerBody()?['from'],parameters('TestSender')))", {
        'Read_shared_folder': sp('GetFolderMetadataByPath', {
            'dataset': "@parameters('SourceSiteUrl')", 'path': "@parameters('SourceFolderPath')"}),
        'Diagnostic_receipt': action('Compose', {'stage': 'shared_folder_read', 'outcome': 'passed',
            'invoice_writes': 0, 'archive_enabled': False, 'inference_calls': 0}, 'Read_shared_folder')}, {
        'Disabled_or_unmatched': action('Compose', 'No processing enabled for this message.')})}
    native_security(definition['actions'])
    return flow


def create_intake_storage_flow():
    """Stopped intake-only slice, flattened to the native eight-level limit."""
    flow=create_intake_flow()
    definition=flow['properties']['definition']
    indexed={}
    def collect(actions):
        for name,item in actions.items():
            indexed[name]=item
            collect(item.get('actions',{}));collect(item.get('else',{}).get('actions',{}))
    collect(definition['actions'])
    def copy_action(name,after=None):
        item=deepcopy(indexed[name])
        item['runAfter']={after:['Succeeded']} if after else {}
        return item
    params=definition['parameters']
    params['DiagnosticOnly']['defaultValue']=False
    prefix='[POC-RECHNUNG] TC-11 INTAKE'
    definition['triggers']['Synthetic_inbox']['inputs']['parameters']['subjectFilter']=prefix
    for name in ('EnableArchival','ArchiveTargetVerified','ArchiveFolderId'):
        del params[name]
    size=copy_action('Attachment_size','Get_attachment')
    size['actions']={'Bytes_ready':set_var('BytesReady',True)}
    unique=copy_action('Unique_case','Find_case')
    unique['actions']={'Choose_case':copy_action('Choose_case')}
    verify_bytes=copy_action('Verify_bytes','Read_back')
    verify_bytes['actions']={'Source_ready':set_var('SourceReady',True)}
    receipt=copy_action('Receipt_identity','File_metadata')
    receipt['expression']="@and(greater(variables('CurrentRow'),0),not(empty(body('File_metadata')?['Id'])),lessOrEquals(length(coalesce(body('File_metadata')?['Id'],'')),255))"
    row_uri="_api/web/lists(guid'@{parameters('RegisterId')}')/items(@{variables('CurrentRow')})"
    def merge(values):
        return sp('HttpRequest',{'dataset':"@parameters('RegisterSiteUrl')",'parameters/method':'POST',
            'parameters/uri':row_uri,'parameters/headers':{'Accept':'application/json;odata=nometadata',
                'Content-Type':'application/json;odata=nometadata','X-HTTP-Method':'MERGE',
                'IF-MATCH':"@variables('CurrentETag')"},'parameters/body':values})
    path="concat(parameters('SourceFolderPath'),'/INV-SOURCE-',string(variables('CurrentRow')),'.pdf')"
    payload="@string(setProperty(setProperty(setProperty(setProperty(json('{}'),'SourceFileId',body('File_metadata')?['Id']),'SourcePath',"+path+"),'SourceState','Stored'),'ErrorReason',''))"
    receipt['actions']['Save_source_receipt']=merge(payload)
    phases={
        'Input_gate':condition(indexed['PDF_or_error']['expression'],{
            'Transport_identity_fits':condition(indexed['Transport_identity_fits']['expression'],{
                'Attachment_eligible':set_var('CanProcess',True)},{
                'Transport_id_too_long':copy_action('Transport_id_too_long')})},{
            'Disallowed':copy_action('Disallowed')}),
        'Read_attachment_if_ready':condition("@variables('CanProcess')",{
            'Get_attachment':copy_action('Get_attachment'),'Attachment_size':size},after='Input_gate'),
        'Read_case_if_ready':condition("@variables('BytesReady')",{
            'Find_case':copy_action('Find_case'),'Unique_case':unique,
            'Case_identity_check':condition("@and(greater(variables('CurrentRow'),0),not(empty(variables('CurrentCase'))))",{},
                {'Case_identity_missing':copy_action('Case_identity_missing')},'Unique_case')},after='Read_attachment_if_ready'),
        'Read_version_if_identified':condition("@and(variables('BytesReady'),greater(variables('CurrentRow'),0),not(empty(variables('CurrentCase'))))",{
            'Read_case_version':sp('HttpRequest',{'dataset':"@parameters('RegisterSiteUrl')",'parameters/method':'GET',
                'parameters/uri':row_uri+'?$select=Id,RecordId',
                'parameters/headers':{'Accept':'application/json;odata=minimalmetadata'}}),
            'Set_case_etag':set_var('CurrentETag',"@coalesce(outputs('Read_case_version')?['headers']?['ETag'],outputs('Read_case_version')?['headers']?['etag'],body('Read_case_version')?['odata.etag'],body('Read_case_version')?['@odata.etag'],'')",'Read_case_version'),
            'Verify_case_version':condition("@and(equals(body('Read_case_version')?['RecordId'],variables('CurrentCase')),not(empty(variables('CurrentETag'))))",{
                'Case_ready':set_var('CaseReady',True)},{'Version_unverified':error('case_version_unverified')},'Set_case_etag')},after='Read_case_if_ready'),
        'Save_file_if_identified':condition("@variables('CaseReady')",{
            'Probe_file':copy_action('Probe_file'), 'Resolve_probe':copy_action('Resolve_probe','Probe_file'),
            'Read_back':copy_action('Read_back','Resolve_probe'),'Verify_bytes':verify_bytes},after='Read_version_if_identified'),
        'Save_receipt_if_verified':condition("@variables('SourceReady')",{
            'File_metadata':copy_action('File_metadata'),'Receipt_identity':receipt},after='Save_file_if_identified')}
    # A handled 404 probe must still enter its resolver, unlike ordinary failures.
    phases['Save_file_if_identified']['actions']['Resolve_probe']['runAfter']['Probe_file']=['Succeeded','Failed','TimedOut']
    loop=copy_action('Each_attachment')
    loop['actions']={
        'Reset_row':set_var('CurrentRow',0),'Reset_case':set_var('CurrentCase','','Reset_row'),
        'Reset_etag':set_var('CurrentETag','','Reset_case'),
        'Reset_case_ready':set_var('CaseReady',False,'Reset_etag'),
        'Reset_eligible':set_var('CanProcess',False,'Reset_case_ready'),
        'Reset_bytes':set_var('BytesReady',False,'Reset_eligible'),
        'Reset_source':set_var('SourceReady',False,'Reset_bytes'),
        'Try_save':{'type':'Scope','actions':phases,'runAfter':{'Reset_source':['Succeeded']}},
        'Catch_save':copy_action('Catch_save'),
        'Persist_storage_failure':condition("@and(greater(variables('CurrentRow'),0),not(empty(variables('CurrentETag'))))",{
            'Record_storage_failure':merge('{"ErrorReason":"storage_operation_failed"}')},after='Catch_save')}
    loop['actions']['Catch_save']['runAfter']={'Try_save':['Failed','TimedOut']}
    full={'Each_attachment':loop}
    full['Intake_result']=condition("@and(equals(actions('Each_attachment')?['status'],'Succeeded'),greater(variables('Saved'),0),equals(length(variables('Errors')),0),equals(variables('Saved'),length(coalesce(triggerBody()?['attachments'],json('[]')))))",{
        'Intake_receipt':action('Compose',{'stage':'source_intake_registered','outcome':'passed',
            'saved_count':"@variables('Saved')",'archive_enabled':False,'inference_calls':0,
            'source_digest_verified':False})},{
        'Intake_retained':action('Compose',{'stage':'source_intake','outcome':'review_required',
            'saved_count':"@variables('Saved')",'reasons':"@variables('Errors')",
            'no_attachment':"@empty(triggerBody()?['attachments'])",'archive_enabled':False,'inference_calls':0})},
        'Each_attachment',['Succeeded','Failed','TimedOut'])
    read=sp('HttpRequest',{'dataset':"@parameters('RegisterSiteUrl')",'parameters/method':'GET',
        'parameters/uri':"_api/web/lists(guid'@{parameters('RegisterId')}')?$select=Id,Title,BaseTemplate",
        'parameters/headers':{'Accept':'application/json;odata=nometadata'}})
    enabled={
        'Read_intake_register':read,
        'Intake_register_identity':condition("@and(equals(toLower(body('Read_intake_register')?['Id']),toLower(parameters('RegisterId'))),equals(body('Read_intake_register')?['Title'],'INV-POC-Invoice-Register'),equals(body('Read_intake_register')?['BaseTemplate'],100))",{
            **full},{
            'Wrong_intake_register':action('Terminate',{'runStatus':'Failed','runError':{
                'code':'register_identity_mismatch','message':'No intake writes attempted.'}})},'Read_intake_register')}
    initialize=copy_action('Initialize')
    initialize['inputs']['variables'] += [{'name':name,'type':'boolean','value':False}
                                         for name in ('CanProcess','BytesReady','CaseReady','SourceReady')]
    initialize['inputs']['variables'].append({'name':'CurrentETag','type':'string','value':''})
    msg="if(empty(triggerBody()?['internetMessageId']),triggerBody()?['id'],triggerBody()?['internetMessageId'])"
    expression="@and(parameters('EnableIntake'),parameters('StorageReadWriteVerified'),parameters('CaseLedgerVerified'),startsWith(coalesce(triggerBody()?['subject'],''),'"+prefix+"'),equals(triggerBody()?['from'],parameters('TestSender')),not(empty("+msg+")),lessOrEquals(length(coalesce("+msg+",'')),255))"
    definition['actions']={'Initialize':initialize,'Enabled':condition(expression,enabled,{
        'Configuration_blocked':copy_action('Configuration_blocked')},'Initialize')}
    native_security(definition['actions'])
    return flow


def create_intake_archive_flow():
    """Stopped, unbound archival candidate; never deployed by intake-only apply.

    Reuses the flattened intake and its verified register receipts. Both new
    flags default false. Applying it, binding an existing archive folder and
    moving any synthetic mail require separate approval and native evidence.
    """
    flow=create_intake_storage_flow()
    definition=flow['properties']['definition']
    definition['parameters'].update({
        'EnableArchival':{'type':'Bool','defaultValue':False},
        'ArchiveTargetVerified':{'type':'Bool','defaultValue':False},
        'ArchiveFolderId':{'type':'String','defaultValue':'<configure-privately>'}})
    result=definition['actions']['Enabled']['actions']['Intake_register_identity']['actions']['Intake_result']
    # This branch can only run after every attachment has a verified receipt.
    retained=result['actions'].pop('Intake_receipt')
    move=connector('shared_office365','MoveV2',{
        'messageId':"@triggerBody()?['id']",'folderPath':"@parameters('ArchiveFolderId')"})
    failure=error('archive_operation_failed','archive','Move_email')
    failure['runAfter']['Move_email']=['Failed','TimedOut']
    result['actions']['Archival_authorized']=condition(
        "@and(parameters('EnableArchival'),parameters('ArchiveTargetVerified'),not(empty(parameters('ArchiveFolderId'))),not(equals(parameters('ArchiveFolderId'),'<configure-privately>')),not(equals(parameters('ArchiveFolderId'),'Inbox')))",{
            'Move_email':move,
            'Archive_receipt':action('Compose',{'stage':'email_archive','outcome':'connector_move_succeeded',
                'saved_count':"@variables('Saved')",'inference_calls':0},'Move_email'),
            'Archive_failure':failure}, {'Intake_receipt':retained})
    native_security(definition['actions'])
    return flow


def create_storage_probe_flow():
    """Stopped candidate: one controlled PDF, fixed proof file, no overwrite.

    Requires a separate approval to replace the existing diagnostic definition.
    No register, archive, inference, new folder or permission changes are included.
    Native binary readback representation remains an explicit test dependency.
    """
    flow = create_diagnostic_flow()
    definition = flow['properties']['definition']
    definition['triggers']['Synthetic_inbox']['inputs']['parameters']['subjectFilter'] = '[POC-RECHNUNG] TC-01-STORAGE'
    path = "@concat(parameters('SourceFolderPath'),'/INV-POC-STORAGE-CHECK-001.pdf')"
    steps = {
        'Read_shared_folder': sp('GetFolderMetadataByPath', {
            'dataset': "@parameters('SourceSiteUrl')", 'path': "@parameters('SourceFolderPath')"}),
        'Get_attachment': connector('shared_office365', 'GetAttachment_V2', {
            'messageId': "@triggerBody()?['id']",
            'attachmentId': "@first(triggerBody()?['attachments'])?['id']"}, 'Read_shared_folder'),
        'Valid_bytes': condition("@and(greater(int(coalesce(body('Get_attachment')?['size'],0)),0),lessOrEquals(int(coalesce(body('Get_attachment')?['size'],0)),20000000),not(empty(body('Get_attachment')?['contentBytes'])))", {
            'Probe_file': sp('GetFileMetadataByPath', {
                'dataset': "@parameters('SourceSiteUrl')", 'path': path}),
            'Resolve_probe': condition("@equals(outputs('Probe_file')?['statusCode'],200)", {
                'Reuse_existing': action('Compose', 'Existing proof file will only be read and compared.')}, {
                'Only_create_after_404': condition("@equals(outputs('Probe_file')?['statusCode'],404)", {
                    'Create_proof_file': sp('CreateFile', {'dataset': "@parameters('SourceSiteUrl')",
                        'folderPath': "@parameters('SourceFolderPath')", 'name': 'INV-POC-STORAGE-CHECK-001.pdf',
                        'body': "@base64ToBinary(body('Get_attachment')?['contentBytes'])"})}, {
                    'Probe_failed': action('Terminate', {'runStatus': 'Failed',
                        'runError': {'code': 'storage_probe_failed', 'message': 'No file created.'}})})},
                'Probe_file', ['Succeeded', 'Failed', 'TimedOut']),
            'Read_back': sp('GetFileContentByPath', {
                'dataset': "@parameters('SourceSiteUrl')", 'path': path}, 'Resolve_probe'),
            'Compare_bytes': condition("@equals(body('Read_back')?['$content'],body('Get_attachment')?['contentBytes'])", {
                'Storage_receipt': action('Compose', {'stage': 'synthetic_storage_readback',
                    'outcome': 'passed', 'archive_enabled': False, 'inference_calls': 0})}, {
                'Readback_failed': action('Terminate', {'runStatus': 'Failed', 'runError': {
                    'code': 'storage_readback_mismatch', 'message': 'No archive or inference performed.'}})}, 'Read_back')}, {
            'Invalid_bytes': action('Terminate', {'runStatus': 'Failed', 'runError': {
                'code': 'attachment_bytes_invalid', 'message': 'No file created.'}})}, 'Get_attachment')}
    single = condition("@equals(length(coalesce(triggerBody()?['attachments'],json('[]'))),1)", {
        'Eligible_pdf': condition("@and(equals(first(triggerBody()?['attachments'])?['name'],'T01_standard.pdf'),equals(coalesce(first(triggerBody()?['attachments'])?['isInline'],false),false),not(empty(first(triggerBody()?['attachments'])?['id'])))", steps, {
            'Attachment_not_eligible': action('Compose', 'No write: expected one synthetic standard PDF.')})}, {
        'Attachment_count_invalid': action('Compose', 'No write: expected exactly one attachment.')})
    definition['actions'] = {'Enabled': condition(
        "@and(parameters('EnableIntake'),equals(triggerBody()?['subject'],'[POC-RECHNUNG] TC-01-STORAGE'),equals(triggerBody()?['from'],parameters('TestSender')))",
        {'Single_attachment': single}, {'Disabled_or_unmatched': action('Compose', 'No processing enabled.')})}
    native_security(definition['actions'])
    return flow


if __name__ == '__main__':
    main()
