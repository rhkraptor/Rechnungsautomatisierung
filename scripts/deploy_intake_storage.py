"""Prepare first full intake offline; approved apply updates the existing flow.

No email-move or AI actions exist in this slice. Actual native intake proof still
requires a new controlled email after successful deployment/readback.
"""
import argparse
from copy import deepcopy
from datetime import datetime, timezone
import json
from pathlib import Path
from urllib.parse import quote
import uuid

from build_intake_flow import create_intake_storage_flow
from deploy_intake_diagnostic import Dataverse, NAME, prepare, verified_coowners
from extract_invoice import ROOT, Blocked, write_json


def private_path(value):
    path=(ROOT/value).resolve()
    if not path.is_relative_to((ROOT/'private').resolve()):
        raise Blocked('evidence_or_state_must_remain_in_private_workspace')
    return path


def load_private(value):
    return json.loads(private_path(value).read_text(encoding='utf-8-sig'))


def require_verified_targets(config):
    proof=config['intake_proof']
    def passed(value,names):
        return any(run.get('status')=='Succeeded' and names.issubset({
            a.get('name') for a in run.get('actions',[]) if a.get('status')=='Succeeded'})
            for run in value.get('runs',[]))
    if not passed(load_private(proof['source_actions']),{'Storage_receipt','Compare_bytes','Read_back'}):
        raise Blocked('native_storage_proof_missing')
    if not passed(load_private(proof['register_actions']),{'Register_check_receipt','Compare_test_row','Verify_list_identity'}):
        raise Blocked('native_register_proof_missing')
    def params(value):
        value=value.get('workflow',value)
        return json.loads(value['clientdata'])['properties']['definition']['parameters']
    source=params(load_private(proof['source_definition']))
    register=params(load_private(proof['register_definition']))
    for key in ('SourceSiteUrl','SourceFolderPath','TestSender'):
        expected={'SourceSiteUrl':'source_site_url','SourceFolderPath':'source_folder_path','TestSender':'test_sender'}[key]
        if source[key]['defaultValue']!=config[expected]:
            raise Blocked('storage_proof_binding_mismatch')
    if (register['RegisterSiteUrl']['defaultValue']!=config['register_site_url']
            or register['RegisterId']['defaultValue']!=str(uuid.UUID(config['register_id']))):
        raise Blocked('register_proof_binding_mismatch')


def prepare_intake(config, *, enabled=False, source_version=False):
    bindings=prepare(config,storage_probe=True)
    prepare(dict(config,source_site_url=config['register_site_url']))  # Trust checks.
    if source_version:
        from build_execution_control import create_versioned_intake_flow
        flow=create_versioned_intake_flow()['properties']['definition']
    else:
        flow=create_intake_storage_flow()['properties']['definition']
    params=flow['parameters']
    for key,value in {'SourceSiteUrl':config['source_site_url'],
                      'SourceFolderPath':config['source_folder_path'],
                      'TestSender':config['test_sender'], 'RegisterSiteUrl':config['register_site_url'],
                      'RegisterId':str(uuid.UUID(config['register_id']))}.items():
        params[key]['defaultValue']=value
    for key in ('EnableIntake','StorageReadWriteVerified','CaseLedgerVerified'):
        params[key]['defaultValue']=bool(enabled)
    params['EnableFaultSimulation']['defaultValue']=False
    def authenticate(actions):
        for item in actions.values():
            if item['type']=='OpenApiConnection':
                item['inputs']['authentication']="@parameters('$authentication')"
            authenticate(item.get('actions',{}));authenticate(item.get('else',{}).get('actions',{}))
    authenticate(flow['actions'])
    flow['triggers']['Synthetic_inbox']['inputs']['authentication']="@parameters('$authentication')"
    return {'properties':{'definition':flow,'connectionReferences':deepcopy(bindings['properties']['connectionReferences'])},
            'schemaVersion':'1.0.0.0'}


def previous_size_definition(candidate):
    """Recognize the prior intake for migration only. Never deploy this variant."""
    previous=deepcopy(candidate)
    node=previous['properties']['definition']
    for name in ('Enabled','Intake_register_identity','Each_attachment','Try_save',
                 'Save_receipt_if_verified','Receipt_identity'):
        node=node['actions'][name]
    node['expression']=(
        "@and(greater(variables('CurrentRow'),0),not(empty(body('File_metadata')?['Id'])),"
        "lessOrEquals(length(coalesce(body('File_metadata')?['Id'],'')),255),"
        "not(empty(body('File_metadata')?['ETag'])),"
        "equals(body('File_metadata')?['Id'],body('Read_source_version_before')?['Id']),"
        "equals(body('File_metadata')?['ETag'],body('Read_source_version_before')?['ETag']),"
        "equals(body('File_metadata')?['Size'],body('Get_attachment')?['size']),"
        "equals(body('Read_source_version_before')?['Size'],body('Get_attachment')?['size']))")
    return previous


def apply_existing(client,config,path,backup_path,candidate,*,source_version=False):
    old=prepare(config,storage_probe=True)
    old['properties']['definition']['parameters']['EnableIntake']['defaultValue']=True
    current=client.call('GET',path+'?$select=name,statecode,clientdata')
    accepted=(old,candidate)
    if source_version:
        if candidate!=prepare_intake(config,enabled=True,source_version=True):
            raise Blocked('unexpected_source_version_candidate')
        accepted=(prepare_intake(config,enabled=True),previous_size_definition(candidate),candidate)
    if current['name']!=NAME or json.loads(current['clientdata']) not in accepted:
        raise Blocked('unexpected_intake_definition_inspect_before_update')
    access_path='/RetrieveSharedPrincipalsAndAccess(Target=@p1)?@p1='+quote(json.dumps({'@odata.id':path.lstrip('/')}),safe='')
    access=client.call('GET',access_path)
    if verified_coowners(access,config['testers'])!=len(config['testers']):
        raise Blocked('intake_coowner_grants_not_verified')
    if not backup_path.exists():
        write_json(backup_path,{'workflow':current,'shared_access':access})
    if json.loads(current['clientdata'])!=candidate or current['statecode']!=1:
        if current['statecode']==1:
            client.call('PATCH',path,{'statecode':0})
        stopped=client.call('GET',path+'?$select=statecode,clientdata')
        if stopped['statecode']!=0 or json.loads(stopped['clientdata'])!=json.loads(current['clientdata']):
            raise Blocked('intake_stop_not_verified')
        client.call('PATCH',path,{'clientdata':json.dumps(candidate)})
        client.call('PATCH',path,{'statecode':1})
    actual=client.call('GET',path+'?$select=name,statecode,clientdata')
    after=client.call('GET',access_path)
    if actual['statecode']!=1 or json.loads(actual['clientdata'])!=candidate:
        raise Blocked('intake_activation_not_verified')
    if verified_coowners(after,config['testers'])!=len(config['testers']):
        raise Blocked('intake_coowner_grants_changed')
    return {'workflow':actual,'shared_access':after}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config',required=True,type=Path)
    parser.add_argument('--apply-approved',action='store_true')
    parser.add_argument('--source-version',action='store_true',help='Separately approved native source-version receipt method; no inference or archival.')
    args=parser.parse_args()
    config_path=private_path(str(args.config))
    config=json.loads(config_path.read_text(encoding='utf-8-sig'))
    folder=config_path.parent
    report={'status':'prepared_not_deployed','mail_moves':0,'inference_calls':0,'cloud_resources_created':0}
    client=None
    try:
        candidate=prepare_intake(config,enabled=args.apply_approved,source_version=args.source_version)
        prefix='intake-versioned' if args.source_version else 'intake-storage'
        write_json(folder/(prefix+'-clientdata.private.json'),candidate)
        if args.apply_approved:
            require_verified_targets(config)
            if args.source_version:
                from deploy_execution_control import require_native_execution_proof
                require_native_execution_proof(config)
            state=load_private(config['intake_state_file'])
            if state['environment_name']!=config['environment_name']:
                raise Blocked('intake_environment_mismatch')
            identifier=str(uuid.UUID(state['workflowid']))
            client=Dataverse(config)
            actual=apply_existing(client,config,'/workflows('+identifier+')',
                                  folder/('before-decoded-size-intake.private.json' if args.source_version else 'before-full-intake.private.json'),
                                  candidate,source_version=args.source_version)
            write_json(folder/(prefix+'-readback.private.json'),actual)
            report.update(status='activated_readback_verified',coowner_grants_verified=len(config['testers']),
                          actual_intake_run_verified=False)
    except Blocked as error:
        report.update(status='blocked',blocker=str(error))
    except Exception as error:
        report.update(status='blocked',blocker='local_execution_error',error_type=type(error).__name__)
    finally:
        report['checked_utc']=datetime.now(timezone.utc).isoformat()
        if client:report['events']=client.events
        write_json(folder/('intake-storage-attempt-'+uuid.uuid4().hex+'.private.json'),report)
        write_json(folder/(('intake-versioned' if args.source_version else 'intake-storage')+'-report.private.json'),report)
        print(json.dumps({k:v for k,v in report.items() if k!='events'}))
    return 0 if report['status']!='blocked' else 2


if __name__=='__main__':
    raise SystemExit(main())
