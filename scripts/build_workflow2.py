"""Prepare native Workflow 2 gates; no cloud requests, inference or resets."""
import json
from build_execution_control import native_budget_actions
from build_intake_flow import condition, sp, native_security
from build_cloud_flow import action, connector, SECURE
from extract_invoice import ROOT, write_json

CONTROL="_api/web/lists/getbytitle('INV-POC-Execution-Control')"


def control_http(uri,after=None):
    return sp('HttpRequest',{'dataset':"@parameters('ControlSiteUrl')",'parameters/method':'GET',
        'parameters/uri':uri,'parameters/headers':{'Accept':'application/json;odata=nometadata'}},after)


def shell(name,flag):
    params={'$connections':{'type':'Object','defaultValue':{}},
            '$authentication':{'type':'SecureObject','defaultValue':{}},
            flag:{'type':'Bool','defaultValue':False}}
    for key in ('ControlSiteUrl','AuthorizationReference'):
        params[key]={'type':'String','defaultValue':'<configure-privately>'}
    definition={'$schema':'https://schema.management.azure.com/providers/Microsoft.Logic/schemas/2016-06-01/workflowdefinition.json#',
        'contentVersion':'1.0.0.0','parameters':params,'triggers':{
            'manual':{'type':'Request','kind':'Button','inputs':{'schema':{'type':'object','properties':{},'required':[]}},
                      'runtimeConfiguration':SECURE}},'actions':{},'outputs':{}}
    return {'properties':{'displayName':name,'state':'Stopped','definition':definition,
        'connectionReferences':{'shared_sharepointonline':{
            'id':'/providers/Microsoft.PowerApps/apis/shared_sharepointonline',
            'connectionName':'<existing-connection>','source':'Embedded'}}}}


def canonical_lookup(after=None):
    # Apostrophes in a configured authorization are escaped in the OData literal.
    return sp('GetItems',{'dataset':"@parameters('ControlSiteUrl')",'table':"@body('Read_control')?['Id']",
        '$filter':"@concat('LedgerKey eq ',decodeUriComponent('%27'),'budget:',replace(parameters('AuthorizationReference'),decodeUriComponent('%27'),concat(decodeUriComponent('%27'),decodeUriComponent('%27'))),decodeUriComponent('%27'))",
        '$top':2},after)


def create_budget_initialize_flow():
    """One original authorization; create once if absent, never overwrite/reset.

    This needs explicit approval and a privately configured authorization tied
    to the existing five-DI/five-GPT allowance. No automatic authorization IDs.
    """
    flow=shell('INV-POC-96-Budget-Initialize','EnableInitialization')
    definition=flow['properties']['definition']
    definition['parameters']['OriginalAuthorizationVerified']={'type':'Bool','defaultValue':False}
    create={
        'Seed_document':action('Compose',{'version':1,'authorization':"@parameters('AuthorizationReference')",
            'limits':{'di':5,'gpt':5},'attempts':[]}),
        'Create_canonical_budget':sp('PostItem',{'dataset':"@parameters('ControlSiteUrl')",
            'table':"@body('Read_control')?['Id']",'item':{
                'Title':'Canonical approved POC inference authorization',
                'LedgerKey':"@concat('budget:',parameters('AuthorizationReference'))",
                'LedgerJson':"@string(outputs('Seed_document'))"}},'Seed_document'),
        'Read_seed':sp('GetItem',{'dataset':"@parameters('ControlSiteUrl')",'table':"@body('Read_control')?['Id']",
            'id':"@body('Create_canonical_budget')?['ID']"},'Create_canonical_budget'),
        'Seed_verified':condition("@and(equals(body('Read_seed')?['LedgerKey'],concat('budget:',parameters('AuthorizationReference'))),equals(json(body('Read_seed')?['LedgerJson']),outputs('Seed_document')))",{
            'Initialization_receipt':action('Compose',{'budget_initialized':True,'di_limit':5,'gpt_limit':5,
                'inference_calls':0,'reservations_created':0})},{
            'Seed_unverified':action('Terminate',{'runStatus':'Failed','runError':{
                'code':'canonical_seed_readback_mismatch','message':'Inspect original ledger; never reset or retry initialization.'}})},'Read_seed')}
    actions={'Read_control':control_http(CONTROL+'?$select=Id,Title,BaseTemplate'),
        'Read_key_field':control_http(CONTROL+"/fields/getbyinternalnameortitle('LedgerKey')?$select=Required,Indexed,EnforceUniqueValues",'Read_control'),
        'Verified_control':condition("@and(equals(body('Read_control')?['Title'],'INV-POC-Execution-Control'),equals(body('Read_control')?['BaseTemplate'],100),equals(body('Read_key_field')?['Required'],true),equals(body('Read_key_field')?['Indexed'],true),equals(body('Read_key_field')?['EnforceUniqueValues'],true))",{
            'Find_canonical_budget':canonical_lookup(),
            'Create_once':condition("@equals(length(body('Find_canonical_budget')?['value']),0)",create,{
                'Existing_budget_retained':action('Compose',{'outcome':'existing_authorization_retained',
                    'budget_initialized':False,'budget_reset':False,'inference_calls':0})},'Find_canonical_budget')},{
            'Wrong_control':action('Terminate',{'runStatus':'Failed','runError':{
                'code':'control_identity_or_key_mismatch','message':'No canonical budget writes attempted.'}})},'Read_key_field')}
    definition['actions']={'Enabled':condition("@and(parameters('EnableInitialization'),parameters('OriginalAuthorizationVerified'),not(empty(parameters('AuthorizationReference'))),not(equals(parameters('AuthorizationReference'),'<configure-privately>')),not(startsWith(parameters('AuthorizationReference'),'diagnostic:')),lessOrEquals(length(parameters('AuthorizationReference')),240))",actions,{
        'Disabled':action('Compose','No budget initialization enabled.')})}
    native_security(definition['actions'])
    return flow


def create_source_preflight_flow():
    """Manual, read-only Workflow 2 gate. Does not reserve or invoke inference."""
    flow=shell('INV-POC-02-Extraction-Preflight','EnablePreflight')
    definition=flow['properties']['definition']
    for key in ('RegisterSiteUrl','RegisterId','SourceSiteUrl'):
        definition['parameters'][key]={'type':'String','defaultValue':'<configure-privately>'}
    definition['triggers']['manual']['inputs']['schema']={'type':'object','properties':{
        'number':{'type':'integer','minimum':1,'title':'Invoice register item ID',
                  'description':'Numeric ID of the stored synthetic invoice case.'}},'required':['number']}
    def file(operation,after=None):
        return sp(operation,{'dataset':"@parameters('SourceSiteUrl')",'id':"@body('Read_case')?['SourceFileId']"},after)
    receipt_schema={'type':'object','required':['version','record_id','file_id','etag','size','original_bytes_matched'],
        'properties':{'version':{'enum':[1]},'record_id':{'type':'string','minLength':1},
            'file_id':{'type':'string','minLength':1},'etag':{'type':'string','minLength':1},
            'size':{'type':'integer','minimum':1,'maximum':20000000},'original_bytes_matched':{'enum':[True]}}}
    encoded="body('Read_source_bytes')?['$content']"
    decoded_size="sub(div(mul(length("+encoded+"),3),4),if(endsWith("+encoded+",'=='),2,if(endsWith("+encoded+",'='),1,0)))"
    budget={
        'Read_control':control_http(CONTROL+'?$select=Id,Title,BaseTemplate'),
        'Find_canonical_budget':canonical_lookup('Read_control'),
        'One_canonical_budget':condition("@equals(length(body('Find_canonical_budget')?['value']),1)",{
            'Parse_budget':action('ParseJson',{'content':"@first(body('Find_canonical_budget')?['value'])?['LedgerJson']",
                'schema':native_budget_actions()['Parse_budget']['inputs']['schema']}),
            'DI_used':action('Query',{'from':"@body('Parse_budget')?['attempts']",'where':"@equals(item()?['service'],'di')"},'Parse_budget'),
            'GPT_used':action('Query',{'from':"@body('Parse_budget')?['attempts']",'where':"@equals(item()?['service'],'gpt')"},'DI_used'),
            'Budget_identity_verified':condition("@and(equals(body('Read_control')?['Title'],'INV-POC-Execution-Control'),equals(body('Read_control')?['BaseTemplate'],100),equals(body('Parse_budget')?['authorization'],parameters('AuthorizationReference')),lessOrEquals(length(body('DI_used')),5),lessOrEquals(length(body('GPT_used')),5))",{
                'Workflow2_preflight_receipt':action('Compose',{'source_version_verified':True,
                    'canonical_budget_verified':True,'inference_calls':0,'reservations_created':0,
                    'automatic_approval':False,'extraction_completed':False})},{
                'Budget_identity_mismatch':action('Compose',{'outcome':'budget_binding_unverified','inference_calls':0})},'GPT_used')},{
            'Budget_missing_or_ambiguous':action('Compose',{'outcome':'canonical_budget_missing_or_ambiguous','inference_calls':0})},'Find_canonical_budget')}
    source={
        'Parse_source_receipt':action('ParseJson',{'content':"@body('Parse_raw')?['sourceReceipt']",'schema':receipt_schema}),
        'Read_source_before':file('GetFileMetadata','Parse_source_receipt'),
        'Read_source_bytes':file('GetFileContent','Read_source_before'),
        'Read_source_after':file('GetFileMetadata','Read_source_bytes'),
        'Verified_source':condition("@and(equals(body('Read_case')?['RecordId'],body('Parse_source_receipt')?['record_id']),equals(body('Read_case')?['SourceFileId'],body('Parse_source_receipt')?['file_id']),equals(body('Read_source_before')?['Id'],body('Parse_source_receipt')?['file_id']),equals(body('Read_source_after')?['Id'],body('Parse_source_receipt')?['file_id']),not(equals(body('Parse_source_receipt')?['etag'],'*')),equals(body('Read_source_before')?['ETag'],body('Parse_source_receipt')?['etag']),equals(body('Read_source_after')?['ETag'],body('Parse_source_receipt')?['etag']),equals(body('Read_source_before')?['Size'],body('Parse_source_receipt')?['size']),equals(body('Read_source_after')?['Size'],body('Parse_source_receipt')?['size']),startsWith(coalesce("+encoded+",''),'JVBERi0'),equals("+decoded_size+",body('Parse_source_receipt')?['size']))",budget,{
            'Source_changed':action('Compose',{'outcome':'source_version_or_bytes_unverified','inference_calls':0})},'Read_source_after')}
    row_uri="_api/web/lists(guid'@{parameters('RegisterId')}')/items(@{triggerBody()?['number']})?$select=Id,RecordId,SourceState,SourceFileId,SourcePath,RawJson,ProcessingStatus"
    actions={'Read_case':sp('HttpRequest',{'dataset':"@parameters('RegisterSiteUrl')",'parameters/method':'GET',
        'parameters/uri':row_uri,'parameters/headers':{'Accept':'application/json;odata=nometadata'}}),
        'Parse_raw':action('ParseJson',{'content':"@if(empty(body('Read_case')?['RawJson']),'{}',body('Read_case')?['RawJson'])",
            'schema':{'type':'object'}},'Read_case'),
        'Receipt_present':condition("@and(equals(body('Read_case')?['SourceState'],'Stored'),not(equals(body('Read_case')?['ProcessingStatus'],'Abgeschlossen')),not(empty(body('Read_case')?['RecordId'])),not(empty(body('Read_case')?['SourceFileId'])),not(empty(body('Parse_raw')?['sourceReceipt'])))",source,{
            'Receipt_pending':action('Compose',{'outcome':'source_receipt_pending_or_case_completed','inference_calls':0})},'Parse_raw')}
    definition['actions']={'Enabled':condition("@and(parameters('EnablePreflight'),greater(triggerBody()?['number'],0),not(empty(parameters('AuthorizationReference'))),not(equals(parameters('AuthorizationReference'),'<configure-privately>')),not(startsWith(parameters('AuthorizationReference'),'diagnostic:')))",actions,{
        'Disabled':action('Compose','No Workflow 2 preflight enabled.')})}
    native_security(definition['actions'])
    return flow


def create_source_backfill_flow():
    """One selected retained synthetic mail/case; writes only its RawJson receipt.

    Exact message lookup, configured sender/subject, attachment identity and byte
    equality are mandatory. A fallback transport ID that is not an internet ID
    yields no match; never broaden the query or substitute a different message.
    """
    flow=shell('INV-POC-97-Source-Receipt','EnableSourceReceipt')
    definition=flow['properties']['definition'];params=definition['parameters']
    del params['ControlSiteUrl'],params['AuthorizationReference']
    for key in ('RegisterSiteUrl','RegisterId','SourceSiteUrl','TestSender'):
        params[key]={'type':'String','defaultValue':'<configure-privately>'}
    definition['triggers']['manual']['inputs']['schema']=create_source_preflight_flow()['properties']['definition']['triggers']['manual']['inputs']['schema']
    row="_api/web/lists(guid'@{parameters('RegisterId')}')/items(@{triggerBody()?['number']})"
    def row_get(after=None):
        return sp('HttpRequest',{'dataset':"@parameters('RegisterSiteUrl')",'parameters/method':'GET',
            'parameters/uri':row+'?$select=Id,RecordId,SourceFileId,SourceState,TransportMessageId,TransportAttachmentId,RawJson',
            'parameters/headers':{'Accept':'application/json;odata=minimalmetadata'}},after)
    def file(operation,after=None):
        return sp(operation,{'dataset':"@parameters('SourceSiteUrl')",'id':"@body('Read_case')?['SourceFileId']"},after)
    etag="coalesce(outputs('Read_case')?['headers']?['ETag'],outputs('Read_case')?['headers']?['etag'],body('Read_case')?['odata.etag'],body('Read_case')?['@odata.etag'],'')"
    write={
        'Source_receipt':action('Compose',{'version':1,'record_id':"@body('Read_case')?['RecordId']",
            'file_id':"@body('Read_source_after')?['Id']",'etag':"@body('Read_source_after')?['ETag']",
            'size':"@body('Read_source_after')?['Size']",'original_bytes_matched':True}),
        'Receipt_document':action('Compose',"@setProperty(body('Parse_raw'),'sourceReceipt',outputs('Source_receipt'))",'Source_receipt'),
        'Save_receipt':sp('HttpRequest',{'dataset':"@parameters('RegisterSiteUrl')",'parameters/method':'POST',
            'parameters/uri':row,'parameters/headers':{'Accept':'application/json;odata=nometadata',
                'Content-Type':'application/json;odata=nometadata','X-HTTP-Method':'MERGE','IF-MATCH':'@'+etag},
            'parameters/body':"@string(setProperty(json('{}'),'RawJson',string(outputs('Receipt_document'))))"},'Receipt_document'),
        'Read_saved_receipt':row_get('Save_receipt'),
        'Receipt_verified':condition("@and(equals(body('Read_saved_receipt')?['RecordId'],body('Read_case')?['RecordId']),equals(body('Read_saved_receipt')?['SourceFileId'],body('Read_case')?['SourceFileId']),equals(json(body('Read_saved_receipt')?['RawJson']),outputs('Receipt_document')))",{
            'Source_backfill_receipt':action('Compose',{'source_version_receipt_stored':True,
                'original_bytes_matched':True,'inference_calls':0,'mail_moves':0,'source_file_writes':0})},{
            'Receipt_unverified':action('Terminate',{'runStatus':'Failed','runError':{
                'code':'source_receipt_readback_mismatch','message':'Inspect case; no automatic retry.'}})},'Read_saved_receipt')}
    original={
        'Get_original_attachment':connector('shared_office365','GetAttachment_V2',{
            'messageId':"@first(body('Find_original_message')?['value'])?['id']",
            'attachmentId':"@body('Read_case')?['TransportAttachmentId']"}),
        'Read_source_before':file('GetFileMetadata','Get_original_attachment'),
        'Read_source_bytes':file('GetFileContent','Read_source_before'),
        'Read_source_after':file('GetFileMetadata','Read_source_bytes'),
        'Original_and_source_verified':condition("@and(not(empty(body('Get_original_attachment')?['contentBytes'])),equals(body('Get_original_attachment')?['isInline'],false),endsWith(toLower(body('Get_original_attachment')?['name']),'.pdf'),equals(body('Read_source_bytes')?['$content'],body('Get_original_attachment')?['contentBytes']),equals(body('Read_source_before')?['Id'],body('Read_case')?['SourceFileId']),equals(body('Read_source_after')?['Id'],body('Read_case')?['SourceFileId']),not(empty(body('Read_source_before')?['ETag'])),not(equals(body('Read_source_before')?['ETag'],'*')),equals(body('Read_source_before')?['ETag'],body('Read_source_after')?['ETag']),greater(body('Get_original_attachment')?['size'],0),lessOrEquals(body('Get_original_attachment')?['size'],20000000),equals(body('Read_source_before')?['Size'],body('Get_original_attachment')?['size']),equals(body('Read_source_after')?['Size'],body('Get_original_attachment')?['size']),not(empty("+etag+")),not(equals("+etag+",'*')))",write,{
            'Original_or_source_changed':action('Compose',{'outcome':'original_or_source_unverified','inference_calls':0})},'Read_source_after')}
    # Expose only pass/fail action names, never attachment bytes or metadata
    # values. These checks do not relax or replace the original write gate.
    checks={
        'attachment_bytes':"not(empty(body('Get_original_attachment')?['contentBytes']))",
        'not_inline':"equals(body('Get_original_attachment')?['isInline'],false)",
        'pdf_name':"endsWith(toLower(body('Get_original_attachment')?['name']),'.pdf')",
        'original_bytes':"equals(body('Read_source_bytes')?['$content'],body('Get_original_attachment')?['contentBytes'])",
        'before_identity':"equals(body('Read_source_before')?['Id'],body('Read_case')?['SourceFileId'])",
        'after_identity':"equals(body('Read_source_after')?['Id'],body('Read_case')?['SourceFileId'])",
        'version_present':"not(empty(body('Read_source_before')?['ETag']))",
        'version_specific':"not(equals(body('Read_source_before')?['ETag'],'*'))",
        'version_stable':"equals(body('Read_source_before')?['ETag'],body('Read_source_after')?['ETag'])",
        'size_positive':"greater(body('Get_original_attachment')?['size'],0)",
        'size_limit':"lessOrEquals(body('Get_original_attachment')?['size'],20000000)",
        'before_size':"equals(body('Read_source_before')?['Size'],body('Get_original_attachment')?['size'])",
        'after_size':"equals(body('Read_source_after')?['Size'],body('Get_original_attachment')?['size'])",
        'case_version_present':'not(empty('+etag+'))',
        'case_version_specific':'not(equals('+etag+",'*'))"}
    assert original['Original_and_source_verified']['expression']=='@and('+','.join(checks.values())+')'
    diagnostic={name:condition('@'+expr,{
        'Check_'+name+'_passed':action('Compose',True)},{
        'Check_'+name+'_failed':action('Compose',False)}) for name,expr in checks.items()}
    original['Source_checks']={'type':'Scope','actions':diagnostic,'runAfter':{'Read_source_after':['Succeeded']}}
    original['Original_and_source_verified']['runAfter']={'Source_checks':['Succeeded']}
    uri="@concat('https://graph.microsoft.com/v1.0/me/messages?$select=id,internetMessageId,from,subject&$top=2&$filter=',uriComponent(concat('internetMessageId eq ',decodeUriComponent('%27'),replace(body('Read_case')?['TransportMessageId'],decodeUriComponent('%27'),concat(decodeUriComponent('%27'),decodeUriComponent('%27'))),decodeUriComponent('%27'))))"
    lookup={'Find_original_message':connector('shared_office365','HttpRequest',{'Uri':uri,'Method':'GET','ContentType':'application/json'}),
        'Unique_original_message':condition("@equals(length(body('Find_original_message')?['value']),1)",{
            'Original_message_verified':condition("@and(equals(first(body('Find_original_message')?['value'])?['internetMessageId'],body('Read_case')?['TransportMessageId']),equals(toLower(first(body('Find_original_message')?['value'])?['from']?['emailAddress']?['address']),toLower(parameters('TestSender'))),startsWith(first(body('Find_original_message')?['value'])?['subject'],'[POC-RECHNUNG] TC-11 INTAKE'))",original,{
                'Wrong_original_message':action('Compose',{'outcome':'original_message_identity_unverified','inference_calls':0})})},{
            'Original_message_missing_or_ambiguous':action('Compose',{'outcome':'exact_original_message_not_found','inference_calls':0})},'Find_original_message')}
    actions={'Read_case':row_get(),
        'Parse_raw':action('ParseJson',{'content':"@if(empty(body('Read_case')?['RawJson']),'{}',body('Read_case')?['RawJson'])",'schema':{'type':'object'}},'Read_case'),
        'Stored_case':condition("@and(equals(body('Read_case')?['SourceState'],'Stored'),not(empty(body('Read_case')?['RecordId'])),not(empty(body('Read_case')?['SourceFileId'])),not(empty(body('Read_case')?['TransportMessageId'])),not(empty(body('Read_case')?['TransportAttachmentId'])))",lookup,{
            'Source_pending':action('Compose',{'outcome':'source_receipt_pending','inference_calls':0})},'Parse_raw')}
    definition['actions']={'Enabled':condition("@and(parameters('EnableSourceReceipt'),greater(triggerBody()?['number'],0))",actions,{
        'Disabled':action('Compose','No source receipt backfill enabled.')})}
    flow['properties']['connectionReferences']['shared_office365']={
        'id':'/providers/Microsoft.PowerApps/apis/shared_office365','connectionName':'<existing-connection>','source':'Embedded'}
    native_security(definition['actions'])
    return flow


def main():
    folder=ROOT/'private'/'workflow2-preparation';folder.mkdir(parents=True,exist_ok=True)
    write_json(folder/'budget-initialize-stopped.private.json',create_budget_initialize_flow())
    write_json(folder/'source-preflight-stopped.private.json',create_source_preflight_flow())
    write_json(folder/'source-backfill-stopped.private.json',create_source_backfill_flow())
    print('Workflow 2 candidates prepared privately; no calls, reservations or initialization.')


if __name__=='__main__':main()
