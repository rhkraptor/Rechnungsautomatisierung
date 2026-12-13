"""Prepare additive register setup offline, using the existing SharePoint connector.

No CLI authentication, cloud calls, deployment or provisioning occurs here.
Existing lists are never altered automatically, including partially created ones.
"""
import json
import re
import uuid
import xml.etree.ElementTree as ET

from build_intake_flow import current_register_schema, condition, sp, native_security
from build_cloud_flow import action, SECURE
from extract_invoice import ROOT, write_json


def field_xml(column):
    name = column['name']
    if not re.fullmatch(r'[A-Za-z][A-Za-z0-9_]{0,31}', name):
        raise ValueError('invalid_internal_field_name')
    attributes = {'Name': name, 'StaticName': name, 'DisplayName': name,
                  'Required': str(bool(column.get('required'))).upper()}
    if column.get('indexed'):
        attributes['Indexed'] = 'TRUE'
    if column.get('enforceUniqueValues'):
        attributes.update(EnforceUniqueValues='TRUE', Indexed='TRUE')
    if 'text' in column:
        text = column['text']
        if text.get('allowMultipleLines'):
            attributes.update(Type='Note', RichText='FALSE', AppendOnly='FALSE', NumLines='6')
        else:
            attributes.update(Type='Text', MaxLength=str(text.get('maxLength', 255)))
    elif 'dateTime' in column:
        attributes.update(Type='DateTime', Format='DateOnly' if column['dateTime']['format']=='dateOnly' else 'DateTime')
    elif 'number' in column:
        attributes.update(Type='Number', Decimals='Automatic')
    elif 'choice' in column:
        attributes.update(Type='Choice', Format='Dropdown', FillInChoice='FALSE')
    else:
        raise ValueError('unsupported_register_field_type')
    element = ET.Element('Field', attributes)
    if 'choice' in column:
        choices = ET.SubElement(element, 'CHOICES')
        for value in column['choice']['choices']:
            ET.SubElement(choices, 'CHOICE').text = value
    return ET.tostring(element, encoding='unicode')


def register_requests():
    schema = current_register_schema()
    base = "_api/web/lists/getbytitle('"+schema['displayName']+"')"
    return {'title': schema['displayName'],
            'read_list': base+'?$select=Id,Title,BaseTemplate,ItemCount',
            'read_fields': base+'/fields?$select=InternalName,TypeAsString,Required,Indexed,EnforceUniqueValues,ReadOnlyField,SchemaXml',
            'create_list': {'Title':schema['displayName'], 'BaseTemplate':100,
                            'Description':schema['description']},
            'fields': [{'name':column['name'], 'uri':base+'/fields/CreateFieldAsXml',
                        'body':{'parameters':{'__metadata':{'type':'SP.XmlSchemaFieldCreationInformation'},
                                'SchemaXml':field_xml(column), 'Options':8}}}
                       for column in schema['columns']]}


def verify_register_fields(snapshot):
    """Validate a complete REST field snapshot offline; never alter a list."""
    if (not isinstance(snapshot, dict) or not isinstance(snapshot.get('value'), list)
            or any(snapshot.get(k) for k in ('@odata.nextLink', 'odata.nextLink', '__next'))):
        raise ValueError('complete_field_snapshot_required')
    errors = []
    for column in current_register_schema()['columns']:
        name = column['name']
        matches = [f for f in snapshot['value'] if isinstance(f, dict) and f.get('InternalName') == name]
        if len(matches) != 1:
            errors.append({'field':name, 'reason':'missing_or_ambiguous_field'})
            continue
        actual = matches[0]
        try:
            xml = ET.fromstring(actual['SchemaXml'])
            expected = ET.fromstring(field_xml(column))
            valid = xml.tag == 'Field' and xml.get('Type') == expected.get('Type')
            valid = valid and actual.get('TypeAsString') == expected.get('Type')
            valid = valid and actual.get('ReadOnlyField') is False
            valid = valid and actual.get('Required') is bool(column.get('required'))
            if column.get('indexed'):
                valid = valid and actual.get('Indexed') is True
            if column.get('enforceUniqueValues'):
                valid = valid and actual.get('EnforceUniqueValues') is True
            if expected.get('Type') == 'Text':
                valid = valid and int(xml.get('MaxLength', '255')) >= int(expected.get('MaxLength'))
            elif expected.get('Type') == 'DateTime':
                valid = valid and xml.get('Format') == expected.get('Format')
            elif expected.get('Type') == 'Number':
                valid = valid and xml.get('Decimals') in ('Automatic', '-1')
            elif expected.get('Type') == 'Note':
                valid = valid and xml.get('RichText', 'FALSE').upper() == 'FALSE'
                valid = valid and xml.get('AppendOnly', 'FALSE').upper() == 'FALSE'
            elif expected.get('Type') == 'Choice':
                valid = valid and xml.get('FillInChoice', 'FALSE').upper() == 'FALSE'
                valid = valid and [v.text for v in xml.findall('./CHOICES/CHOICE')] == column['choice']['choices']
            if not valid:
                errors.append({'field':name, 'reason':'field_contract_mismatch'})
        except (ET.ParseError, KeyError, TypeError, ValueError):
            errors.append({'field':name, 'reason':'field_schema_unreadable'})
    return {'schema_verified':not errors, 'errors':errors, 'cloud_calls':0}


def http(method, uri, body=None, after=None):
    params = {'dataset': "@parameters('RegisterSiteUrl')", 'parameters/method':method,
              'parameters/uri':uri, 'parameters/headers':{
                  'Accept':'application/json;odata=nometadata',
                  'Content-Type':'application/json;odata=verbose'}}
    if body is not None:
        params['parameters/body'] = json.dumps(body, ensure_ascii=False)
    return sp('HttpRequest', params, after)


def create_setup_flow(*, requests=None, display_name='INV-POC-00-Register-Setup'):
    requests = register_requests() if requests is None else requests
    create = {'Create_register':http('POST', '_api/web/lists', {
        '__metadata':{'type':'SP.List'}, **requests['create_list']})}
    previous = 'Create_register'
    for field in requests['fields']:
        name = 'Add_'+field['name']
        create[name] = http('POST', field['uri'], field['body'], previous)
        previous = name
    create['Read_created_fields'] = http('GET', requests['read_fields'], after=previous)
    create['Creation_receipt'] = action('Compose', {
        'stage':'register_created_fields_read', 'semantic_schema_verified':False,
        'message':'Inspect returned schema, identity and permissions before binding intake.'}, 'Read_created_fields')
    read = {'Read_register':http('GET', requests['read_list']),
            'Resolve_register':condition("@equals(outputs('Read_register')?['statusCode'],200)", {
                'Read_existing_fields':http('GET', requests['read_fields']),
                'Existing_register':action('Compose', {'stage':'existing_register_read',
                    'schema_verified':False, 'message':'No changes: validate existing schema separately.'}, 'Read_existing_fields')}, {
                'Only_404':condition("@equals(outputs('Read_register')?['statusCode'],404)", {
                    'Creation_approved':condition("@parameters('AllowRegisterCreation')", create, {
                        'Creation_disabled':action('Compose', 'Register absent; creation is disabled.')})}, {
                    'Read_blocked':action('Terminate', {'runStatus':'Failed','runError':{
                        'code':'register_read_blocked','message':'No register or field changes attempted.'}})})},
                'Read_register',['Succeeded','Failed','TimedOut'])}
    definition = {'$schema':'https://schema.management.azure.com/providers/Microsoft.Logic/schemas/2016-06-01/workflowdefinition.json#',
        'contentVersion':'1.0.0.0', 'parameters':{
            '$connections':{'type':'Object','defaultValue':{}},
            '$authentication':{'type':'SecureObject','defaultValue':{}},
            'EnableSetup':{'type':'Bool','defaultValue':False},
            'AllowRegisterCreation':{'type':'Bool','defaultValue':False},
            'RegisterSiteUrl':{'type':'String','defaultValue':'<existing-authorized-personal-site>'}},
        'triggers':{'manual':{'type':'Request','kind':'Button','inputs':{
            'schema':{'type':'object','properties':{},'required':[]}},'runtimeConfiguration':SECURE}},
        'actions':{'Enabled':condition("@parameters('EnableSetup')",read,{
            'Setup_disabled':action('Compose','No register setup is enabled.')})}, 'outputs':{}}
    native_security(definition['actions'])
    return {'properties':{'displayName':display_name,'state':'Stopped',
        'definition':definition,'connectionReferences':{'shared_sharepointonline':{
            'id':'/providers/Microsoft.PowerApps/apis/shared_sharepointonline',
            'connectionName':'<existing-connection>','source':'Embedded'}}}}


def create_register_check_flow():
    """One labelled synthetic row; repeated runs reuse it without overwriting."""
    flow=create_setup_flow()
    definition=flow['properties']['definition']
    parameters=definition['parameters']
    del parameters['EnableSetup'], parameters['AllowRegisterCreation']
    parameters['EnableCheck']={'type':'Bool','defaultValue':False}
    parameters['RegisterId']={'type':'String','defaultValue':'<verified-list-guid>'}
    def item(operation, values, after=None):
        return sp(operation, {'dataset':"@parameters('RegisterSiteUrl')",
                             'table':"@parameters('RegisterId')", **values}, after)
    choose=condition("@equals(length(body('Find_test_row')?['value']),0)", {
        'Create_test_item':item('PostItem',{
            'item/Title':'POC-REGISTER-CHECK','item/RecordId':"@variables('TestRecordId')",
            'item/ReceivedAt':"@variables('TestTime')",'item/StatusChangedAt':"@variables('TestTime')",
            'item/ProcessingStatus/Value':'Vorgang gestartet','item/SourceState/Value':'Pending',
            'item/VendorName':'Example Supplier','item/InvoiceId':'POC-REGISTER-CHECK-001',
            'item/InvoiceTotal':119,'item/GrossCanonical':'119.00','item/CurrencyCode':'EUR'}),
        'New_item_id':action('SetVariable',{'name':'TestItemId','value':"@body('Create_test_item')?['ID']"},'Create_test_item')}, {
        'One_existing_row':condition("@equals(length(body('Find_test_row')?['value']),1)",{
            'Existing_case_id':action('SetVariable',{'name':'TestRecordId','value':"@first(body('Find_test_row')?['value'])?['RecordId']"}),
            'Existing_item_id':action('SetVariable',{'name':'TestItemId','value':"@first(body('Find_test_row')?['value'])?['ID']"},'Existing_case_id')},{
            'Ambiguous_test_rows':action('Terminate',{'runStatus':'Failed','runError':{
                'code':'ambiguous_test_rows','message':'No test row changed.'}})})},'Find_test_row')
    uri="_api/web/lists(guid'@{parameters('RegisterId')}')/items(@{variables('TestItemId')})?$select=Id,Title,RecordId,VendorName,InvoiceId,InvoiceTotal,GrossCanonical,CurrencyCode,ProcessingStatus,SourceState"
    checks=["equals(body('Read_test_row_rest')?['RecordId'],variables('TestRecordId'))",
            "equals(body('Read_test_row_rest')?['Title'],'POC-REGISTER-CHECK')",
            "equals(body('Read_test_row_rest')?['VendorName'],'Example Supplier')",
            "equals(body('Read_test_row_rest')?['InvoiceId'],'POC-REGISTER-CHECK-001')",
            "equals(float(coalesce(body('Read_test_row_rest')?['InvoiceTotal'],0)),119)",
            "equals(body('Read_test_row_rest')?['GrossCanonical'],'119.00')",
            "equals(body('Read_test_row_rest')?['CurrencyCode'],'EUR')",
            "equals(body('Read_test_row_rest')?['ProcessingStatus'],'Vorgang gestartet')",
            "equals(body('Read_test_row_rest')?['SourceState'],'Pending')",
            "equals(body('Get_test_item')?['RecordId'],variables('TestRecordId'))"]
    steps={
        'Find_test_row':item('GetItems',{'$filter':"Title eq 'POC-REGISTER-CHECK'",'$top':2}),
        'Create_or_reuse':choose,
        'Valid_test_identity':condition("@and(greater(variables('TestItemId'),0),not(empty(variables('TestRecordId'))))",{
            'Get_test_item':item('GetItem',{'id':"@variables('TestItemId')"}),
            'Read_test_row_rest':http('GET',uri,after='Get_test_item'),
            'Compare_test_row':condition('@and('+','.join(checks)+')',{
                'Register_check_receipt':action('Compose',{'stage':'synthetic_register_write_readback',
                    'outcome':'passed','inference_calls':0,'mail_actions':0,
                    'tester_access_verified':False,'complete_schema_verified':False})},{
                'Readback_mismatch':action('Terminate',{'runStatus':'Failed','runError':{
                    'code':'register_readback_mismatch','message':'Synthetic row comparison did not pass.'}})},'Read_test_row_rest')},{
            'Invalid_test_identity':action('Terminate',{'runStatus':'Failed','runError':{
                'code':'test_identity_missing','message':'No verified row identity.'}})},'Create_or_reuse')}
    read=http('GET',"_api/web/lists(guid'@{parameters('RegisterId')}')?$select=Id,Title,BaseTemplate")
    definition['actions']={
        'Initialize_test':action('InitializeVariable',{'variables':[
            {'name':'TestRecordId','type':'string','value':'@guid()'},
            {'name':'TestItemId','type':'integer','value':0},
            {'name':'TestTime','type':'string','value':'@utcNow()'}]}),
        'Check_enabled':condition("@parameters('EnableCheck')",{
            'Read_bound_list':read,
            'Verify_list_identity':condition("@and(equals(toLower(body('Read_bound_list')?['Id']),toLower(parameters('RegisterId'))),equals(body('Read_bound_list')?['Title'],'INV-POC-Invoice-Register'),equals(body('Read_bound_list')?['BaseTemplate'],100))",steps,{
                'Wrong_register':action('Terminate',{'runStatus':'Failed','runError':{
                    'code':'register_identity_mismatch','message':'No item writes attempted.'}})},'Read_bound_list')},{
            'Check_disabled':action('Compose','No register check enabled.')},'Initialize_test')}
    native_security(definition['actions'])
    flow['properties']['displayName']='INV-POC-90-Register-Check'
    return flow


def main():
    folder = ROOT/'private'/'pipeline-build'/('register-'+str(uuid.uuid4()))
    folder.mkdir(parents=True)
    write_json(folder/'setup-flow.private.json',create_setup_flow())
    write_json(folder/'register-check-flow.private.json',create_register_check_flow())
    write_json(folder/'register-requests.private.json',register_requests())
    write_json(folder/'schema.private.json',current_register_schema())
    write_json(folder/'report.private.json',{'status':'prepared_not_deployed',
        'cloud_calls':0,'tenant_validated':False,'existing_lists_modified':False,
        'semantic_schema_verified':False,'permissions_verified':False})
    print('Register setup prepared:',folder.relative_to(ROOT).as_posix())


if __name__ == '__main__':
    main()
