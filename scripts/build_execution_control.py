"""Prepare native control/source candidates offline; no auth or cloud changes.

Separate approval is required for control-list creation, source-method binding,
canonical budget initialization, helper deployment and mail archival.
"""
import json
from copy import deepcopy
from build_register_setup import create_setup_flow, field_xml
from build_intake_flow import create_intake_storage_flow, create_intake_archive_flow, sp, native_security, condition, error
from build_cloud_flow import connector
from build_cloud_flow import action, SECURE
from extract_invoice import ROOT, write_json


def control_requests():
    title='INV-POC-Execution-Control'
    base="_api/web/lists/getbytitle('"+title+"')"
    columns=[{'name':'LedgerKey','required':True,'indexed':True,'enforceUniqueValues':True,
              'text':{'maxLength':255}},
             {'name':'LedgerJson','required':True,
              'text':{'allowMultipleLines':True,'textType':'plain'}}]
    return {'title':title,'read_list':base+'?$select=Id,Title,BaseTemplate,ItemCount',
            'read_fields':base+'/fields?$select=InternalName,TypeAsString,Required,Indexed,EnforceUniqueValues,SchemaXml',
            'create_list':{'Title':title,'BaseTemplate':100,
                'Description':'Execution control only; never invoice or payment records.'},
            'fields':[{'name':c['name'],'uri':base+'/fields/CreateFieldAsXml',
                'body':{'parameters':{'__metadata':{'type':'SP.XmlSchemaFieldCreationInformation'},
                                     'SchemaXml':field_xml(c),'Options':8}}} for c in columns]}


def create_control_setup_flow():
    """Stopped create-if-404 helper; never seeds or resets an authorization."""
    return create_setup_flow(requests=control_requests(),display_name='INV-POC-93-Control-Setup')


def native_budget_actions():
    """Native CAS fragment; caller must run a trusted source gate beforehand.

    No initializer, release, reset or inference action is provided. Case/file/
    version parameters must be bound from that gate, not invoice/model text.
    This fragment is generated offline and needs tenant validation/proof.
    """
    def http(method,after=None,body=None,headers=None):
        params={'dataset':"@parameters('ControlSiteUrl')",'parameters/method':method,
            'parameters/uri':"_api/web/lists(guid'@{parameters('ControlListId')}')/items(@{parameters('BudgetItemId')})?$select=Id,LedgerKey,LedgerJson",
            'parameters/headers':{'Accept':'application/json;odata=minimalmetadata'}}
        if body is not None:
            params['parameters/uri']=params['parameters/uri'].split('?')[0]
            params['parameters/body']=body
        if headers:params['parameters/headers'].update(headers)
        return sp('HttpRequest',params,after)
    attempt_schema={'type':'object','required':['case_id','service','reservation_id','completion_tokens'],
        'properties':{'case_id':{'type':'string','minLength':1},'service':{'enum':['di','gpt']},
            'reservation_id':{'type':'string','minLength':1},
            'completion_tokens':{'type':['integer','null'],'minimum':1,'maximum':1024}}}
    schema={'type':'object','required':['version','authorization','limits','attempts'],
        'properties':{'version':{'enum':[1]},'authorization':{'type':'string','minLength':1},
            'limits':{'type':'object','required':['di','gpt'],
                'properties':{'di':{'enum':[5]},'gpt':{'enum':[5]}},'additionalProperties':False},
            'attempts':{'type':'array','maxItems':10,'items':attempt_schema}}}
    etag="coalesce(outputs('Read_budget')?['headers']?['ETag'],outputs('Read_budget')?['headers']?['etag'],body('Read_budget')?['odata.etag'],body('Read_budget')?['@odata.etag'],'')"
    success={
        'Reservation':action('Compose',{'case_id':"@parameters('CaseRecordId')",
            'service':"@parameters('Service')",'reservation_id':'@guid()',
            'source_file_id':"@parameters('SourceFileId')",'source_etag':"@parameters('SourceETag')",
            'completion_tokens':"@if(equals(parameters('Service'),'gpt'),1024,null)",
            'reserved_utc':'@utcNow()'}),
        'Save_budget':http('POST','Reservation',
            "@string(setProperty(json('{}'),'LedgerJson',string(setProperty(body('Parse_budget'),'attempts',union(body('Parse_budget')?['attempts'],createArray(outputs('Reservation')))))))",
            {'Content-Type':'application/json;odata=nometadata','X-HTTP-Method':'MERGE','IF-MATCH':'@'+etag}),
        'Read_reservation':http('GET','Save_budget'),
        'Reservation_verified':condition(
            "@and(equals(body('Read_reservation')?['LedgerKey'],concat('budget:',parameters('AuthorizationReference'))),contains(json(body('Read_reservation')?['LedgerJson'])?['attempts'],outputs('Reservation')))",{
                'Reserved_receipt':action('Compose',{'reserved':True,'inference_calls':0,
                    'reservation_id':"@outputs('Reservation')?['reservation_id']"})},{
                'Unverified_write':action('Terminate',{'runStatus':'Failed','runError':{
                    'code':'reservation_readback_unverified','message':'No inference authorized; inspect durable ledger.'}})},'Read_reservation')}
    return {
        'Read_budget':http('GET'),
        'Parse_budget':action('ParseJson',{'content':"@body('Read_budget')?['LedgerJson']",'schema':schema},'Read_budget'),
        'Service_used':action('Query',{'from':"@body('Parse_budget')?['attempts']",
            'where':"@equals(item()?['service'],parameters('Service'))"},'Parse_budget'),
        'Case_used':action('Query',{'from':"@body('Service_used')",
            'where':"@equals(item()?['case_id'],parameters('CaseRecordId'))"},'Service_used'),
        'Budget_gate':condition("@and(equals(body('Read_budget')?['LedgerKey'],concat('budget:',parameters('AuthorizationReference'))),equals(body('Parse_budget')?['authorization'],parameters('AuthorizationReference')),contains(createArray('di','gpt'),parameters('Service')),not(empty(parameters('CaseRecordId'))),not(empty(parameters('SourceFileId'))),not(empty(parameters('SourceETag'))),not(equals(parameters('SourceETag'),'*')),less(length(body('Service_used')),5),equals(length(body('Case_used')),0),not(empty("+etag+")),not(equals("+etag+",'*')))",success,{
            'Budget_blocked':action('Terminate',{'runStatus':'Failed','runError':{
                'code':'budget_or_replay_blocked','message':'No reservation or inference attempted.'}})},'Case_used')}


def create_budget_diagnostic_flow():
    """Stopped manual diagnostic only, never seeds/uses the live AI budget.

    Requires a separately approved diagnostic row. Successful reservation is not
    source verification or authorization to perform any inference operation.
    """
    parameters={'$connections':{'type':'Object','defaultValue':{}},
        '$authentication':{'type':'SecureObject','defaultValue':{}},
        'EnableBudgetDiagnostic':{'type':'Bool','defaultValue':False},
        'BudgetItemId':{'type':'Int','defaultValue':0}}
    for key in ('ControlSiteUrl','ControlListId','AuthorizationReference','CaseRecordId','Service','SourceFileId','SourceETag'):
        parameters[key]={'type':'String','defaultValue':'<configure-privately>'}
    definition={'$schema':'https://schema.management.azure.com/providers/Microsoft.Logic/schemas/2016-06-01/workflowdefinition.json#',
        'contentVersion':'1.0.0.0','parameters':parameters,'triggers':{
            'manual':{'type':'Request','kind':'Button','inputs':{'schema':{'type':'object','properties':{},'required':[]}},
                      'runtimeConfiguration':SECURE}},'actions':{'Enabled':condition(
            "@and(parameters('EnableBudgetDiagnostic'),startsWith(parameters('AuthorizationReference'),'diagnostic:'),greater(parameters('BudgetItemId'),0))",
            native_budget_actions(),{'Disabled':action('Compose','No budget operation is enabled.')})},'outputs':{}}
    native_security(definition['actions'])
    return {'properties':{'displayName':'INV-POC-94-Budget-Diagnostic','state':'Stopped',
        'definition':definition,'connectionReferences':{'shared_sharepointonline':{
            'id':'/providers/Microsoft.PowerApps/apis/shared_sharepointonline',
            'connectionName':'<existing-connection>','source':'Embedded'}}}}


def create_budget_proof_flow():
    """One isolated row plus conditional/stale-write proof; separately approved.

    Existing diagnostic rows are never reset or retried. No live authorization,
    invoice, source file, inference or mailbox is changed by this candidate.
    """
    flow=create_budget_diagnostic_flow()
    flow['properties']['displayName']='INV-POC-94-Budget-Proof'
    definition=flow['properties']['definition'];params=definition['parameters']
    del params['ControlListId'],params['BudgetItemId']
    ref='diagnostic:conditional-update-v1'
    for key,value in {'AuthorizationReference':ref,'CaseRecordId':'diagnostic-case',
                      'Service':'di','SourceFileId':'diagnostic-file','SourceETag':'diagnostic-version'}.items():
        params[key]['defaultValue']=value
    base="_api/web/lists/getbytitle('INV-POC-Execution-Control')"
    def http(uri,after=None):
        return sp('HttpRequest',{'dataset':"@parameters('ControlSiteUrl')",'parameters/method':'GET',
            'parameters/uri':uri,'parameters/headers':{'Accept':'application/json;odata=nometadata'}},after)
    budget=native_budget_actions()
    def bind(value):
        if isinstance(value,str):
            return value.replace("parameters('ControlListId')","body('Read_control')?['Id']").replace(
                "parameters('BudgetItemId')","body('Create_diagnostic_row')?['ID']")
        if isinstance(value,dict):return {k:bind(v) for k,v in value.items()}
        if isinstance(value,list):return [bind(v) for v in value]
        return value
    budget=bind(budget)
    success=budget['Budget_gate']['actions']
    stale=deepcopy(success['Save_budget'])
    stale['runAfter']={'Reservation_verified':['Succeeded']}
    stale['inputs']['parameters']['parameters/body']='{"Title":"DIAGNOSTIC-STALE-WRITE-MUST-NOT-APPLY"}'
    success['Stale_write']=stale
    read_after=deepcopy(success['Read_reservation']);read_after['runAfter']={}
    success['Stale_write_rejected']=condition("@equals(outputs('Stale_write')?['statusCode'],412)",{
        'Read_after_stale':read_after,
        'Durable_reservation_intact':condition(
            "@equals(body('Read_after_stale')?['LedgerJson'],body('Read_reservation')?['LedgerJson'])",{
                'Budget_proof_receipt':action('Compose',{'conditional_reservation_verified':True,
                    'stale_write_rejected':True,'durable_readback_verified':True,
                    'inference_calls':0,'live_budget_changed':False})},{
                'Durable_state_changed':action('Terminate',{'runStatus':'Failed','runError':{
                    'code':'diagnostic_durable_state_changed','message':'Inspect isolated diagnostic row; no inference.'}})},'Read_after_stale')},{
        'Stale_write_not_rejected':action('Terminate',{'runStatus':'Failed','runError':{
            'code':'stale_write_not_rejected','message':'Conditional-update proof failed; no live budget authorized.'}})},
        'Stale_write',['Succeeded','Failed','TimedOut'])
    seed={'version':1,'authorization':ref,'limits':{'di':5,'gpt':5},'attempts':[]}
    first={
        'Create_diagnostic_row':sp('PostItem',{'dataset':"@parameters('ControlSiteUrl')",
            'table':"@body('Read_control')?['Id']",'item':{'Title':'DIAGNOSTIC-CAS-CONTROL',
            'LedgerKey':'budget:'+ref,'LedgerJson':json.dumps(seed)}}),
        'Run_reservation':{'type':'Scope','actions':budget,'runAfter':{'Create_diagnostic_row':['Succeeded']}}}
    controls={
        'Read_control':http(base+'?$select=Id,Title,BaseTemplate'),
        'Read_key_field':http(base+"/fields/getbyinternalnameortitle('LedgerKey')?$select=TypeAsString,Required,Indexed,EnforceUniqueValues",'Read_control'),
        'Read_json_field':http(base+"/fields/getbyinternalnameortitle('LedgerJson')?$select=TypeAsString,Required",'Read_key_field'),
        'Control_verified':condition("@and(equals(body('Read_control')?['Title'],'INV-POC-Execution-Control'),equals(body('Read_control')?['BaseTemplate'],100),equals(body('Read_key_field')?['TypeAsString'],'Text'),equals(body('Read_key_field')?['Required'],true),equals(body('Read_key_field')?['Indexed'],true),equals(body('Read_key_field')?['EnforceUniqueValues'],true),equals(body('Read_json_field')?['TypeAsString'],'Note'),equals(body('Read_json_field')?['Required'],true))",{
            'Find_diagnostic':sp('GetItems',{'dataset':"@parameters('ControlSiteUrl')",'table':"@body('Read_control')?['Id']",
                '$filter':"LedgerKey eq 'budget:"+ref+"'",'$top':2}),
            'One_time_diagnostic':condition("@equals(length(body('Find_diagnostic')?['value']),0)",first,{
                'Existing_diagnostic_retained':action('Compose',{'outcome':'existing_diagnostic_not_retried',
                    'budget_proof_passed':False,'live_budget_changed':False})},'Find_diagnostic')},{
            'Control_schema_mismatch':action('Terminate',{'runStatus':'Failed','runError':{
                'code':'control_schema_mismatch','message':'No diagnostic row written.'}})},'Read_json_field')}
    definition['actions']={'Enabled':condition(
        "@and(parameters('EnableBudgetDiagnostic'),equals(parameters('AuthorizationReference'),'"+ref+"'),equals(parameters('CaseRecordId'),'diagnostic-case'),equals(parameters('Service'),'di'))",
        controls,{'Disabled':action('Compose','No budget proof enabled.')})}
    native_security(definition['actions'])
    return flow


def create_readiness_flow():
    """Stopped metadata-only probe using existing authorized connector types.

    Direct Graph may be blocked while a native Outlook connection works. This
    checks only the existing well-known archive folder, never creates one or
    reads/moves messages. It also checks the stored fixture's file-version fields.
    """
    params={'$connections':{'type':'Object','defaultValue':{}},
            '$authentication':{'type':'SecureObject','defaultValue':{}},
            'EnableReadiness':{'type':'Bool','defaultValue':False}}
    for key in ('RegisterSiteUrl','RegisterId','SourceSiteUrl'):
        params[key]={'type':'String','defaultValue':'<configure-privately>'}
    actions={
        'Read_archive_folder':connector('shared_office365','HttpRequest',{
            'Uri':'https://graph.microsoft.com/v1.0/me/mailFolders/archive?$select=id,displayName,isHidden',
            'Method':'GET','ContentType':'application/json'}),
        'Find_stored_fixture':sp('GetItems',{'dataset':"@parameters('RegisterSiteUrl')",
            'table':"@parameters('RegisterId')",'$filter':"SourceState eq 'Stored' and OriginalFileName eq 'T01_standard.pdf'",'$top':2},'Read_archive_folder'),
        'Unique_stored_fixture':condition("@equals(length(body('Find_stored_fixture')?['value']),1)",{
            'Read_source_metadata':sp('GetFileMetadataByPath',{'dataset':"@parameters('SourceSiteUrl')",
                'path':"@first(body('Find_stored_fixture')?['value'])?['SourcePath']"}),
            'Metadata_verified':condition("@and(not(empty(body('Read_archive_folder')?['id'])),equals(body('Read_archive_folder')?['isHidden'],false),equals(body('Read_source_metadata')?['Id'],first(body('Find_stored_fixture')?['value'])?['SourceFileId']),not(empty(body('Read_source_metadata')?['ETag'])),greater(body('Read_source_metadata')?['Size'],0))",{
                'Readiness_receipt':action('Compose',{'archive_folder_readable':True,
                    'source_version_metadata_available':True,'mail_moves':0,'inference_calls':0})},{
                'Metadata_unverified':action('Terminate',{'runStatus':'Failed','runError':{
                    'code':'source_or_archive_metadata_unverified','message':'No cloud writes attempted.'}})},'Read_source_metadata')},{
            'Ambiguous_fixture':action('Terminate',{'runStatus':'Failed','runError':{
                'code':'stored_fixture_missing_or_ambiguous','message':'No cloud writes attempted.'}})},'Find_stored_fixture')}
    definition={'$schema':'https://schema.management.azure.com/providers/Microsoft.Logic/schemas/2016-06-01/workflowdefinition.json#',
        'contentVersion':'1.0.0.0','parameters':params,'triggers':{
            'manual':{'type':'Request','kind':'Button','inputs':{'schema':{'type':'object','properties':{},'required':[]}},
                      'runtimeConfiguration':SECURE}},'actions':{'Enabled':condition(
                          "@parameters('EnableReadiness')",actions,{'Disabled':action('Compose','Readiness is disabled.')})},'outputs':{}}
    native_security(definition['actions'])
    return {'properties':{'displayName':'INV-POC-95-Readiness-Check','state':'Stopped',
        'definition':definition,'connectionReferences':{key:{
            'id':'/providers/Microsoft.PowerApps/apis/'+key,'connectionName':'<existing-connection>',
            'source':'Embedded'} for key in ('shared_sharepointonline','shared_office365')}}}


def decoded_byte_count(encoded):
    """WDL byte count for native Base64 content, including its padding."""
    return (f"sub(div(mul(length({encoded}),3),4),"
            f"if(endsWith({encoded},'=='),2,if(endsWith({encoded},'='),1,0)))")


def source_size_checks(read, before, after):
    """Check both SharePoint snapshots against the bytes verified with Outlook.

    The Outlook size field has its own bounds check. It is not proof of the
    decoded PDF length. Keep the receipt size numeric and bound to the file.
    """
    encoded = f"coalesce(body('{read}')?['$content'],'')"
    size = decoded_byte_count(encoded)
    return {
        'base64_length': f"equals(mod(length({encoded}),4),0)",
        'pdf_signature': f"startsWith({encoded},'JVBERi0')",
        'decoded_limit': f"and(greater({size},0),lessOrEquals({size},20000000))",
        'before_size': f"equals(body('{before}')?['Size'],{size})",
        'after_size': f"equals(body('{after}')?['Size'],{size})",
    }


def create_versioned_intake_flow():
    """Unbound alternative to SHA calculation; requires source-method approval.

    Original equality must be bracketed by matching native file metadata. The
    receipt is kept in RawJson.sourceReceipt; Workflow 2 must preserve it when
    adding raw DI results. No claim of cryptographic hashing is made.
    """
    flow=create_intake_storage_flow()
    found={}
    def walk(actions):
        for name,item in actions.items():
            found[name]=item
            walk(item.get('actions',{}));walk(item.get('else',{}).get('actions',{}))
    walk(flow['properties']['definition']['actions'])
    steps=found['Save_file_if_identified']['actions']
    path="@concat(parameters('SourceFolderPath'),'/INV-SOURCE-',string(variables('CurrentRow')),'.pdf')"
    steps['Read_source_version_before']=sp('GetFileMetadataByPath',{
        'dataset':"@parameters('SourceSiteUrl')",'path':path},'Resolve_probe')
    steps['Read_back']['runAfter']={'Read_source_version_before':['Succeeded']}
    gate=found['Receipt_identity']
    sizes=source_size_checks('Read_back','Read_source_version_before','File_metadata')
    gate['expression']=("@and("+gate['expression'][5:-1]+",not(empty(body('File_metadata')?['ETag'])),"
        "not(equals(body('File_metadata')?['ETag'],'*')),"
        "equals(body('File_metadata')?['Id'],body('Read_source_version_before')?['Id']),"
        "equals(body('File_metadata')?['ETag'],body('Read_source_version_before')?['ETag']),"
        +','.join(sizes.values())+")")
    receipt={'version':1,'record_id':"@variables('CurrentCase')",
             'file_id':"@body('File_metadata')?['Id']",'etag':"@body('File_metadata')?['ETag']",
             'size':"@body('File_metadata')?['Size']",'original_bytes_matched':True}
    found['Read_case_version']['inputs']['parameters']['parameters/uri']+=',RawJson'
    found['Receipt_identity']['actions']['Source_version_metadata']={
        'type':'Compose','inputs':receipt,'runAfter':{}}
    found['Receipt_identity']['actions']['Source_version_receipt']={
        'type':'Compose','inputs':"@setProperty(json(if(empty(body('Read_case_version')?['RawJson']),'{}',body('Read_case_version')?['RawJson'])),'sourceReceipt',outputs('Source_version_metadata'))",
        'runAfter':{'Source_version_metadata':['Succeeded']}}
    save=found['Save_source_receipt']
    save['runAfter']={'Source_version_receipt':['Succeeded']}
    payload=save['inputs']['parameters']['parameters/body']
    save['inputs']['parameters']['parameters/body']="@string(setProperty("+payload[8:-1]+",'RawJson',string(outputs('Source_version_receipt'))))"
    found['Read_saved_receipt']['inputs']['parameters']['parameters/uri']+=',RawJson'
    verify=found['Verify_saved_receipt']
    verify['expression']="@and("+verify['expression'][5:-1]+",equals(json(body('Read_saved_receipt')?['RawJson'])?['sourceReceipt'],outputs('Source_version_metadata')))"
    found['Intake_receipt']['inputs']['source_verification']='sharepoint-version-continuity'
    native_security(flow['properties']['definition']['actions'])
    return flow


def create_versioned_archival_flow():
    """Stopped candidate: retain source-version receipts and verify mail move.

    Reuses existing connectors/targets. No AI, deletions or activation. Both
    archival flags stay false; deployment/moving mail needs separate approval.
    A move response alone is not destination proof. Failed/uncertain readback
    never retries the move or claims that the message remained in the Inbox.
    """
    flow = create_versioned_intake_flow()
    definition = flow['properties']['definition']
    archive = create_intake_archive_flow()['properties']['definition']
    for name in ('EnableArchival', 'ArchiveTargetVerified', 'ArchiveFolderId'):
        definition['parameters'][name] = deepcopy(archive['parameters'][name])
    path = lambda d: d['actions']['Enabled']['actions']['Intake_register_identity']['actions']['Intake_result']
    result = path(definition)
    retained = result['actions'].pop('Intake_receipt')
    gate = deepcopy(path(archive)['actions']['Archival_authorized'])
    gate['else']['actions']['Intake_receipt'] = retained
    actions = gate['actions']
    del actions['Archive_receipt']
    actions['Read_archived_message'] = connector('shared_office365', 'HttpRequest', {
        'Uri': "@concat('https://graph.microsoft.com/v1.0/me/messages/',uriComponent(body('Move_email')?['id']),'?$select=id,parentFolderId')",
        'Method': 'GET', 'ContentType': 'application/json'}, 'Move_email')
    actions['Verify_archive_destination'] = condition(
        "@and(not(empty(body('Move_email')?['id'])),equals(body('Read_archived_message')?['id'],body('Move_email')?['id']),equals(body('Read_archived_message')?['parentFolderId'],parameters('ArchiveFolderId')))", {
            'Archive_receipt': action('Compose', {'stage': 'email_archive',
                'outcome': 'destination_readback_verified', 'saved_count': "@variables('Saved')",
                'source_verification': 'sharepoint-version-continuity', 'inference_calls': 0})}, {
            'Archive_destination_unverified': error('archive_destination_unverified', 'archive')},
        'Read_archived_message')
    actions['Archive_read_failed'] = error('archive_readback_failed_inspect_message_location', 'archive', 'Read_archived_message')
    actions['Archive_read_failed']['runAfter']['Read_archived_message'] = ['Failed', 'TimedOut']
    result['actions']['Archival_authorized'] = gate
    native_security(definition['actions'])
    return flow


def main():
    folder=ROOT/'private'/'execution-control-preparation'
    folder.mkdir(parents=True,exist_ok=True)
    write_json(folder/'control-setup-stopped.private.json',create_control_setup_flow())
    write_json(folder/'versioned-intake-stopped.private.json',create_versioned_intake_flow())
    write_json(folder/'versioned-archival-stopped.private.json',create_versioned_archival_flow())
    write_json(folder/'budget-diagnostic-stopped.private.json',create_budget_diagnostic_flow())
    write_json(folder/'budget-proof-stopped.private.json',create_budget_proof_flow())
    write_json(folder/'readiness-stopped.private.json',create_readiness_flow())
    print('Control/source candidates prepared privately; no cloud changes or budget initialization.')


if __name__=='__main__':
    main()
