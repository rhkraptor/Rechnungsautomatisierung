"""Prepare credential-free native AI transport; no deployment or model calls.

Existing resources only. Definitions do not initialize/consume budgets. Every
inference action must remain behind the canonical source/reservation guards.
"""
import json
import re
from urllib.parse import urlsplit
from refine_invoice import build_poc_payload, validate_endpoint
from extract_invoice import Blocked, ROOT, write_json, valid_endpoint
from build_cloud_flow import connector


def checked_deployment(value):
    if not isinstance(value,str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]{0,127}',value):
        raise Blocked('invalid_deployment_identifier')
    return value


def request_schema(deployment):
    """Swagger 2 schema; embedded response_format.schema is JSON data."""
    checked_deployment(deployment)
    return {'type':'object','additionalProperties':False,
        'required':['model','max_completion_tokens','reasoning_effort','messages','response_format'],
        'properties':{
            'model':{'type':'string','enum':[deployment]},
            'max_completion_tokens':{'type':'integer','enum':[1024],'minimum':1,'maximum':1024},
            'reasoning_effort':{'type':'string','enum':['minimal']},
            'messages':{'type':'array','minItems':2,'maxItems':2,'items':{
                'type':'object','additionalProperties':False,'required':['role','content'],
                'properties':{'role':{'type':'string','enum':['system','user']},
                    'content':{'type':'string','minLength':1,'maxLength':12000}}}},
            'response_format':{'type':'object','additionalProperties':False,'required':['type','json_schema'],
                'properties':{'type':{'type':'string','enum':['json_schema']},'json_schema':{
                    'type':'object','additionalProperties':False,'required':['name','strict','schema'],
                    'properties':{'name':{'type':'string','enum':['invoice_gross_evidence']},
                        'strict':{'type':'boolean','enum':[True]},
                        'schema':{'type':'object','additionalProperties':True}}}}}}}


def refinement_connector(endpoint,deployment):
    endpoint=validate_endpoint(endpoint);checked_deployment(deployment)
    definition={'swagger':'2.0','info':{'version':'1.0.0','title':'INV-POC-AI-Refinement',
        'description':'Bound Azure refinement route; source and durable reservation required before every request.'},
        'host':urlsplit(endpoint).hostname,'basePath':'/','schemes':['https'],
        'consumes':['application/json'],'produces':['application/json'],
        'securityDefinitions':{'api_key':{'type':'apiKey','in':'header','name':'api-key'}},
        'security':[{'api_key':[]}],
        'paths':{'/openai/v1/chat/completions':{'post':{
            'operationId':'RefineInvoice','summary':'Refine invoice fields from verified source text',
            'parameters':[{'in':'body','name':'body','required':True,'schema':request_schema(deployment)}],
            'responses':{'200':{'description':'Model response; validate completion, source evidence and business values.',
                'schema':{'type':'object','properties':{'choices':{'type':'array','items':{
                    'type':'object','properties':{'finish_reason':{'type':'string'},
                        'message':{'type':'object','properties':{'content':{'type':'string','x-nullable':True},
                            'refusal':{'type':'string','x-nullable':True}}}}}},
                    'usage':{'type':'object','additionalProperties':True}}}},
                'default':{'description':'No automatic retry. Keep the durable reservation consumed.'}}}}}}
    properties={'properties':{'connectionParameters':{'api_key':{'type':'securestring','uiDefinition':{
        'displayName':'Existing Azure API key','description':'Enter only in the authenticated connection UI.',
        'tooltip':'Never place credentials in a definition, source file, report or chat.',
        'constraints':{'tabIndex':2,'clearText':False,'required':'true'}}}},
        'iconBrandColor':'#185ABD','capabilities':[],'scriptOperations':None,
        'publisher':'Invoice automation project','stackOwner':''}}
    return {'api_definition':definition,'api_properties':properties}


def refinement_script(endpoint,deployment):
    """Materialize the documented connector runtime hook without any secrets."""
    endpoint=validate_endpoint(endpoint);checked_deployment(deployment)
    template=(ROOT/'powerautomate'/'refinement-script.template.cs').read_text(encoding='utf-8')
    expected=json.dumps(build_poc_payload('source',deployment),ensure_ascii=True,separators=(',',':'))
    replacements={'@@HOST@@':json.dumps(urlsplit(endpoint).hostname),
                  '@@RETURNED_MODEL@@':json.dumps('gpt-5-mini-2025-08-07'),
                  '@@REQUEST@@':'@"'+expected.replace('"','""')+'"'}
    for key,value in replacements.items():template=template.replace(key,value)
    return template


def swagger_response_schema(value):
    """Swagger 2 uses x-nullable, unlike the embedded model's JSON Schema."""
    if isinstance(value,list):return [swagger_response_schema(item) for item in value]
    if not isinstance(value,dict):return value
    result={key:swagger_response_schema(item) for key,item in value.items()}
    kind=result.get('type')
    if isinstance(kind,list):
        if len(kind)!=2 or 'null' not in kind:raise Blocked('unsupported_swagger_union')
        result['type']=next(item for item in kind if item!='null')
        result['x-nullable']=True
    return result


def validate_refinement_request(payload,deployment):
    """Offline exact request check; custom schema alone is not business validation."""
    try:
        source=payload['messages'][1]['content']
        expected=build_poc_payload(source,checked_deployment(deployment))
    except (KeyError,IndexError,TypeError):
        raise Blocked('invalid_refinement_request') from None
    if payload!=expected:raise Blocked('refinement_request_differs_from_reviewed_contract')
    return {'valid':True,'max_completion_tokens':1024,'model_calls':0}


def transport_fragments(deployment):
    """Guard-dependent fragments only; not a standalone/deployed workflow."""
    checked_deployment(deployment)
    di=connector('shared_formrecognizer','AnalyzeDocumentV40',{
        'api-version':'2024-11-30','modelId':'prebuilt-invoice','pages':'1','locale':'de-DE',
        'inputFileContent':"@body('Read_source_bytes')"},'DI_reservation_verified')
    payload=build_poc_payload('source',deployment)
    payload['messages'][1]['content']="@body('DI_analyze')?['analyzeResult']?['content']"
    llm=connector('<private-refinement-connector>','RefineInvoice',{'body':payload},'GPT_reservation_verified')
    return {'DI_analyze':di,'GPT_refine':llm}


def prepare(config):
    # Validate both origins before creating any local artifacts. No keys accepted.
    allowed={'di_endpoint','llm_endpoint','deployment'}
    if set(config)!=allowed:raise Blocked('transport_configuration_keys_invalid')
    valid_endpoint(config['di_endpoint']);validate_endpoint(config['llm_endpoint'])
    result={**refinement_connector(config['llm_endpoint'],config['deployment']),
            'fragments':transport_fragments(config['deployment']),
            'script':refinement_script(config['llm_endpoint'],config['deployment'])}
    result['api_properties']['properties']['scriptOperations']=['RefineInvoice']
    # Native runtime hook returns grounded values, not the unchecked raw message.
    result['api_definition']['paths']['/openai/v1/chat/completions']['post']['responses']['200']['schema']={
        'type':'object','required':['validatedFields','values','source_grounding_validated','ProcessingStatus','automatic_approval'],
        'properties':{'model':{'type':'string'},'usage':{'type':'object'},
            'validatedFields':swagger_response_schema(build_poc_payload('source',config['deployment'])['response_format']['json_schema']['schema']),
            'values':{'type':'object','additionalProperties':True},
            'source_grounding_validated':{'type':'boolean'},'ProcessingStatus':{'type':'string'},
            'automatic_approval':{'type':'boolean'},'manual_review_required':{'type':'boolean'},
            'semantic_assignment_verified':{'type':'boolean'},'filing_completed':{'type':'boolean'}}}
    return result


def main():
    import argparse
    from pathlib import Path
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config',required=True,type=Path)
    args=parser.parse_args();path=args.config.resolve()
    if not path.is_relative_to((ROOT/'private').resolve()):raise Blocked('private_transport_configuration_required')
    result=prepare(json.loads(path.read_text(encoding='utf-8-sig')))
    folder=path.parent
    for key,value in result.items():
        if key=='script':(folder/'script.private.csx').write_text(value,encoding='utf-8')
        else:write_json(folder/(key+'.private.json'),value)
    write_json(folder/'transport-report.private.json',{'status':'prepared_not_deployed',
        'cloud_changes':0,'model_calls':0,'keys_read':0,'credentials_persisted':False,
        'di_page_scope':'first_page_as_historical_experiments','canonical_guards_required':True,
        'native_connector_validation_passed':False,'native_ai_connections_configured':False})
    print('Credential-free connector and guarded action fragments prepared privately; no calls or deployment.')


if __name__=='__main__':main()
