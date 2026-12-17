"""Prepare control helpers; only an explicitly approved apply deploys a helper.

No inference, message moves, permission grants, live budget seeds or Azure changes.
Control setup needs a manual portal run after deployment to create the list.
Budget proof requires separate approval for one isolated diagnostic row only.
"""
import argparse
from copy import deepcopy
import json
from pathlib import Path
import uuid
import re
from urllib.parse import quote
from build_execution_control import create_control_setup_flow, create_readiness_flow, create_budget_proof_flow
from build_workflow2 import create_budget_initialize_flow, create_source_preflight_flow, create_source_backfill_flow
from deploy_intake_diagnostic import Dataverse, prepare
from extract_invoice import ROOT, Blocked, write_json

BUILDERS={'setup':create_control_setup_flow,'readiness':create_readiness_flow,'budget-proof':create_budget_proof_flow,
          'budget-initialize':create_budget_initialize_flow,'source-preflight':create_source_preflight_flow,
          'source-backfill':create_source_backfill_flow}


def require_native_execution_proof(config):
    """Require passed native actions AND exact matching helper bindings."""
    proof=config.get('execution_proof',{})
    for purpose,names in (
            ('readiness',{'Read_archive_folder','Metadata_verified','Readiness_receipt'}),
            ('budget-proof',{'Control_verified','Reservation_verified','Stale_write_rejected',
                             'Durable_reservation_intact','Budget_proof_receipt'})):
        prefix='readiness' if purpose=='readiness' else 'budget'
        def load(key):
            path=(ROOT/proof.get(key,'')).resolve()
            if not path.is_relative_to((ROOT/'private').resolve()) or not path.is_file():
                raise Blocked('native_execution_proof_missing')
            return json.loads(path.read_text(encoding='utf-8-sig'))
        runs=load(prefix+'_actions').get('runs',[])
        passed=False
        for run in runs:
            actions={a.get('name'):a for a in run.get('actions',[])}
            ok=run.get('status')=='Succeeded' and all(actions.get(n,{}).get('status')=='Succeeded' for n in names)
            if purpose=='budget-proof':ok=ok and actions.get('Stale_write',{}).get('code')=='PreconditionFailed'
            passed=passed or ok
        if not passed:raise Blocked('native_'+prefix+'_proof_not_passed')
        actual=load(prefix+'_definition')
        expected,_=prepare_helper(config,purpose,enabled=True)
        if actual.get('statecode')!=1 or json.loads(actual['clientdata'])!=expected:
            raise Blocked('native_'+prefix+'_proof_binding_mismatch')


def prepare_helper(config,purpose,*,enabled=False):
    bindings=prepare(config)['properties']['connectionReferences']
    prepare(dict(config,source_site_url=config['register_site_url']))
    flow=BUILDERS[purpose]()
    definition=flow['properties']['definition']
    values={'RegisterSiteUrl':config['register_site_url'],'SourceSiteUrl':config['source_site_url']}
    if purpose=='readiness':
        values.update(RegisterId=str(uuid.UUID(config['register_id'])),EnableReadiness=bool(enabled))
    elif purpose=='setup':
        values.update(EnableSetup=bool(enabled),AllowRegisterCreation=bool(enabled))
    elif purpose=='budget-proof':
        values.update(ControlSiteUrl=config['register_site_url'],EnableBudgetDiagnostic=bool(enabled))
    elif purpose=='source-backfill':
        values.update(RegisterId=str(uuid.UUID(config['register_id'])),TestSender=config['test_sender'],EnableSourceReceipt=bool(enabled))
    else:
        ref=config.get('authorization_reference','')
        if not re.fullmatch(r'[A-Za-z0-9._:-]{1,200}',ref) or ref.startswith('diagnostic:'):
            raise Blocked('original_authorization_reference_required')
        values.update(ControlSiteUrl=config['register_site_url'],AuthorizationReference=ref)
        if purpose=='budget-initialize':
            values.update(EnableInitialization=bool(enabled),OriginalAuthorizationVerified=bool(enabled))
        else:
            values.update(EnablePreflight=bool(enabled),RegisterId=str(uuid.UUID(config['register_id'])))
    for key,value in values.items():
        if key in definition['parameters']:definition['parameters'][key]['defaultValue']=value
    def authenticate(actions):
        for item in actions.values():
            if item['type']=='OpenApiConnection':item['inputs']['authentication']="@parameters('$authentication')"
            authenticate(item.get('actions',{}));authenticate(item.get('else',{}).get('actions',{}))
    authenticate(definition['actions'])
    refs={key:deepcopy(bindings[key]) for key in flow['properties']['connectionReferences']}
    return {'properties':{'definition':definition,'connectionReferences':refs},'schemaVersion':'1.0.0.0'},flow['properties']['displayName']


def apply_helper(client,config,path,document,name,*,previous=None):
    # Existing connection references only: never implicitly create/repair one.
    for api,ref in document['properties']['connectionReferences'].items():
        logical=ref['connection']['connectionReferenceLogicalName']
        rows=client.call('GET','/connectionreferences?$select=connectionid,connectorid&$filter='+quote(
            "connectionreferencelogicalname eq '"+logical+"'",safe=''))['value']
        if len(rows)!=1 or rows[0]['connectionid']!=config['connections'][api] or rows[0]['connectorid']!='/providers/Microsoft.PowerApps/apis/'+api:
            raise Blocked('existing_reference_binding_mismatch')
    identifier=path.removeprefix('/workflows(').removesuffix(')')
    rows=client.call('GET','/workflows?$select=name,statecode,clientdata&$filter=workflowid eq '+identifier)['value']
    if not rows:
        if previous is not None:
            raise Blocked('repair_target_missing')
        client.call('POST','/workflows',{'workflowid':identifier,'name':name,'category':5,'type':1,
            'primaryentity':'none','statecode':0,'description':'Approved manual execution-control helper; no inference or mail moves.',
            'clientdata':json.dumps(document)})
    elif len(rows)!=1 or rows[0]['name']!=name:
        raise Blocked('unexpected_helper_definition_inspect_before_update')
    elif json.loads(rows[0]['clientdata'])!=document:
        if previous is None or json.loads(rows[0]['clientdata'])!=previous:
            raise Blocked('unexpected_helper_definition_inspect_before_update')
        if rows[0]['statecode']!=0:
            raise Blocked('known_helper_must_be_stopped_before_repair')
        client.call('PATCH',path,{'clientdata':json.dumps(document)})
    actual=client.call('GET',path+'?$select=name,statecode,clientdata')
    if actual['name']!=name or json.loads(actual['clientdata'])!=document:
        raise Blocked('helper_definition_readback_mismatch')
    if actual['statecode']==0:client.call('PATCH',path,{'statecode':1})
    actual=client.call('GET',path+'?$select=name,statecode,clientdata')
    if actual['statecode']!=1 or json.loads(actual['clientdata'])!=document:
        raise Blocked('helper_activation_not_verified')
    return actual


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config',required=True,type=Path)
    parser.add_argument('--purpose',required=True,choices=BUILDERS)
    parser.add_argument('--apply-approved',action='store_true')
    parser.add_argument('--previous-candidate',type=Path,
                        help='Exact prior definition. Back up and stop the verified helper before applying a repair.')
    args=parser.parse_args()
    path=args.config.resolve()
    if not path.is_relative_to((ROOT/'private').resolve()):raise Blocked('private_configuration_required')
    config=json.loads(path.read_text(encoding='utf-8-sig'))
    folder=path.parent
    report={'purpose':args.purpose,'status':'prepared_not_deployed','inference_calls':0,'mail_moves':0,
            'azure_changes':0,'permission_changes':0,'budget_initializations':0}
    client=None
    previous=None
    try:
        document,name=prepare_helper(config,args.purpose,enabled=args.apply_approved)
        prefix='execution-control-'+args.purpose
        write_json(folder/(prefix+'-candidate.private.json'),document)
        if args.apply_approved:
            if args.purpose in ('budget-initialize','source-preflight','source-backfill'):
                require_native_execution_proof(config)
            if args.previous_candidate:
                previous_path=args.previous_candidate.resolve()
                if not previous_path.is_relative_to((ROOT/'private').resolve()):raise Blocked('private_previous_candidate_required')
                previous=json.loads(previous_path.read_text(encoding='utf-8-sig'))
            client=Dataverse(config)
            state_path=folder/(prefix+'-state.private.json')
            if previous is not None and not state_path.exists():raise Blocked('repair_requires_existing_helper_identity')
            if not state_path.exists():write_json(state_path,{'workflowid':str(uuid.uuid4()),'environment_name':config['environment_name']})
            state=json.loads(state_path.read_text())
            if state['environment_name']!=config['environment_name']:raise Blocked('environment_mismatch')
            target='/workflows('+str(uuid.UUID(state['workflowid']))+')'
            if previous is not None:
                backup=client.call('GET',target+'?$select=name,statecode,clientdata')
                write_json(folder/(prefix+'-before-repair-'+uuid.uuid4().hex+'.private.json'),backup)
            actual=apply_helper(client,config,target,document,name,previous=previous)
            write_json(folder/(prefix+'-readback.private.json'),actual)
            report.update(status='helper_active_manual_run_pending',helper_name=name)
    except Exception as error:
        report.update(status='blocked',blocker=str(error) if isinstance(error,Blocked) else type(error).__name__)
    finally:
        if client:report['events']=client.events
        write_json(folder/('execution-control-'+args.purpose+'-report.private.json'),report)
    print(json.dumps({k:v for k,v in report.items() if k!='events'}))
    return 2 if report['status']=='blocked' else 0


if __name__=='__main__':raise SystemExit(main())
