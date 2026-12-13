"""Prepare register setup/readback helpers; deploy only with specific approval.

Reuses the existing connector, Dataverse organization/caller checks and private
configuration. Never updates the business intake flow, sites or permissions.
The supported next execution step is the helper's manual Run button in the portal.
"""
import argparse
from copy import deepcopy
from datetime import datetime, timezone
import json
from pathlib import Path
import uuid

from build_register_setup import create_setup_flow, create_register_check_flow
from deploy_intake_diagnostic import Dataverse, prepare
from extract_invoice import ROOT, Blocked, write_json

NAME = 'INV-POC-00-Register-Setup'


def prepare_setup(config, *, enabled=False, purpose='setup'):
    if purpose not in ('setup','check'):
        raise Blocked('unsupported_register_helper_purpose')
    # Reuse trust checks against the explicitly selected existing register site.
    checked = dict(config, source_site_url=config['register_site_url'])
    bindings = prepare(checked)['properties']['connectionReferences']
    flow = (create_setup_flow() if purpose=='setup' else create_register_check_flow())['properties']
    parameters = flow['definition']['parameters']
    parameters['RegisterSiteUrl']['defaultValue'] = config['register_site_url']
    if purpose=='setup':
        parameters['EnableSetup']['defaultValue'] = bool(enabled)
        parameters['AllowRegisterCreation']['defaultValue'] = bool(enabled)
    else:
        parameters['RegisterId']['defaultValue'] = str(uuid.UUID(config['register_id']))
        parameters['EnableCheck']['defaultValue'] = bool(enabled)
    def authenticate(actions):
        for item in actions.values():
            if item['type'] == 'OpenApiConnection':
                item['inputs']['authentication'] = "@parameters('$authentication')"
            authenticate(item.get('actions',{}))
            authenticate(item.get('else',{}).get('actions',{}))
    authenticate(flow['definition']['actions'])
    return {'properties':{'definition':flow['definition'], 'connectionReferences':{
        'shared_sharepointonline':deepcopy(bindings['shared_sharepointonline'])}}, 'schemaVersion':'1.0.0.0'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config',required=True,type=Path)
    parser.add_argument('--stage',choices=('prepare','deploy','inspect'),default='prepare')
    parser.add_argument('--apply-approved',action='store_true')
    parser.add_argument('--purpose',choices=('setup','check'),default='setup')
    args = parser.parse_args()
    if not args.config.resolve().is_relative_to((ROOT/'private').resolve()):
        raise Blocked('configuration_must_remain_in_private_workspace')
    config = json.loads(args.config.read_text(encoding='utf-8-sig'))
    folder = args.config.parent
    prefix='register-setup' if args.purpose=='setup' else 'register-check'
    name=NAME if args.purpose=='setup' else 'INV-POC-90-Register-Check'
    report = {'stage':args.stage,'purpose':args.purpose,'status':'prepared_not_deployed','business_flow_changed':False,
              'inference_calls':0,'mail_actions':0,'site_creation':False}
    client = None
    try:
        document = prepare_setup(config,enabled=args.stage=='deploy',purpose=args.purpose)
        write_json(folder/(prefix+'-clientdata.private.json'),document)
        if args.stage=='prepare':
            return 0
        if args.stage=='deploy' and not args.apply_approved:
            raise Blocked('specific_register_setup_approval_required')
        client = Dataverse(config)
        state_path = folder/(prefix+'-state.private.json')
        if not state_path.exists():
            if args.stage!='deploy':
                raise Blocked('no_register_setup_identity')
            write_json(state_path,{'workflowid':str(uuid.uuid4()),'environment_name':config['environment_name']})
        state = json.loads(state_path.read_text(encoding='utf-8'))
        if state['environment_name']!=config['environment_name']:
            raise Blocked('register_setup_environment_mismatch')
        identifier = str(uuid.UUID(state['workflowid']))
        path = '/workflows('+identifier+')'
        rows = client.call('GET','/workflows?$select=workflowid,name,statecode,clientdata&$filter=workflowid eq '+identifier)['value']
        if not rows:
            if args.stage!='deploy':
                raise Blocked('register_setup_not_found')
            client.call('POST','/workflows',{'workflowid':identifier,'name':name,'category':5,
                'type':1,'primaryentity':'none','statecode':0,
                'description':'Approved synthetic register '+args.purpose+' on an existing site; manual execution.',
                'clientdata':json.dumps(document)})
            current = client.call('GET',path+'?$select=name,statecode,clientdata')
        elif len(rows)==1:
            current = rows[0]
        else:
            raise Blocked('ambiguous_register_setup_identity')
        if current['name']!=name:
            raise Blocked('unexpected_register_setup_name')
        if args.stage=='deploy':
            if json.loads(current['clientdata'])!=document:
                raise Blocked('register_setup_definition_changed')
            if current['statecode']==0:
                client.call('PATCH',path,{'statecode':1})
        actual = client.call('GET',path+'?$select=workflowid,name,statecode,clientdata')
        write_json(folder/(prefix+'-readback.private.json'),actual)
        if args.stage=='deploy' and (actual['statecode']!=1 or json.loads(actual['clientdata'])!=document):
            raise Blocked('register_setup_activation_not_verified')
        report.update(status='readback_completed',statecode=actual['statecode'],
                      manual_execution_required=True,register_created_verified=False)
        if args.purpose=='check':
            report['diagnostic_row_verified']=False
    except Blocked as error:
        report.update(status='blocked',blocker=str(error))
    except Exception as error:
        report.update(status='blocked',blocker='local_execution_error',error_type=type(error).__name__)
    finally:
        report['checked_utc']=datetime.now(timezone.utc).isoformat()
        if client:
            report['events']=client.events
        write_json(folder/(prefix+'-attempt-'+uuid.uuid4().hex+'.private.json'),report)
        write_json(folder/(prefix+'-report.private.json'),report)
        print(json.dumps({k:v for k,v in report.items() if k!='events'}))
    return 0 if report['status']=='readback_completed' else 2


if __name__=='__main__':
    raise SystemExit(main())
