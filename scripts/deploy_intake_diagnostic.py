"""Manage approved diagnostic/storage-proof slices via documented Dataverse APIs.

Default is local preparation. No generic Flow-service mutation endpoints, browser
credentials, new environments, sites, mail, inference or role elevation.
Storage-proof activation requires its own explicit approval; it permits one
controlled synthetic attachment save/readback in the existing shared folder.
See https://learn.microsoft.com/en-us/power-automate/manage-flows-with-code .
"""
import argparse
from copy import deepcopy
from datetime import datetime, timezone
import json
import re
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlsplit
from urllib.request import Request, build_opener
import uuid

from build_intake_flow import create_diagnostic_flow, create_storage_probe_flow
from extract_invoice import ROOT, Blocked, NoRedirect, cli, write_json

NAME = 'INV-POC-01-Email-Intake'
RIGHTS = 'ReadAccess,WriteAccess,AppendAccess,AppendToAccess,DeleteAccess,ShareAccess,AssignAccess'


def prepare(config, *, storage_probe=False):
    origin = urlsplit(config['dataverse_url'])
    if (origin.scheme != 'https' or origin.path not in ('', '/') or origin.query or origin.fragment
            or origin.username or origin.password or origin.port not in (None, 443)
            or not re.fullmatch(r'[a-z0-9-]+\.crm\d*\.dynamics\.com', origin.hostname or '')):
        raise Blocked('untrusted_dataverse_endpoint')
    source = urlsplit(config['source_site_url'])
    if (source.scheme != 'https' or source.username or source.password or source.query or source.fragment
            or source.port not in (None, 443) or not (source.hostname or '').endswith('.sharepoint.com')
            or not source.path.startswith(('/personal/', '/sites/'))):
        raise Blocked('untrusted_source_site')
    if not config['source_folder_path'].startswith('/') or '..' in config['source_folder_path'].split('/'):
        raise Blocked('invalid_source_folder')
    if not re.fullmatch(r'[^\s;<>@]+@[^\s;<>@]+', config['test_sender']):
        raise Blocked('one_verified_test_sender_required')
    flow = (create_storage_probe_flow() if storage_probe else create_diagnostic_flow())['properties']
    params = flow['definition']['parameters']
    for name, value in (('SourceSiteUrl', config['source_site_url']),
                        ('SourceFolderPath', config['source_folder_path']),
                        ('TestSender', config['test_sender'])):
        params[name]['defaultValue'] = value
    references = {}
    for api in ('shared_office365', 'shared_sharepointonline'):
        connection = config['connections'][api]
        if not re.fullmatch(r'[A-Za-z0-9_-]{1,255}', connection):
            raise Blocked('invalid_connection_identifier')
        logical = 'new_invpoc_' + api.removeprefix('shared_')
        references[api] = {'runtimeSource': 'embedded', 'impersonation': {},
            'connection': {'name': connection, 'connectionReferenceLogicalName': logical},
            'api': {'name': api}}
    # Dataverse solution-aware flow contract differs from legacy Flow service refs.
    def authenticate(actions):
        for action in actions.values():
            if action['type'] == 'OpenApiConnection':
                action['inputs']['authentication'] = "@parameters('$authentication')"
            authenticate(action.get('actions', {}))
            authenticate(action.get('else', {}).get('actions', {}))
    authenticate(flow['definition']['actions'])
    flow['definition']['triggers']['Synthetic_inbox']['inputs']['authentication'] = "@parameters('$authentication')"
    return {'properties': {'definition': flow['definition'], 'connectionReferences': references},
            'schemaVersion': '1.0.0.0'}


def safe_error(body):
    try:
        value = json.loads(body).get('error', {})
        code = str(value.get('code', ''))
        message = str(value.get('message', ''))
        message = re.sub(r'https?://\S+|[\w.%+-]+@[\w.-]+\.[A-Za-z]{2,}|\b[0-9a-fA-F-]{36}\b',
                         '<private-reference>', message)
        return {'code': code if re.fullmatch(r'[A-Za-z0-9_.-]{0,80}', code) else 'service_error',
                'message': message[:1500]}
    except (ValueError, AttributeError):
        return {'code': 'unparsed_service_error'}


class Dataverse:
    def __init__(self, config):
        prepare(config)  # Trust checks precede authentication.
        self.origin = config['dataverse_url'].rstrip('/')
        self.token = cli(['account', 'get-access-token', '--resource', self.origin])['accessToken']
        self.events = []
        who = self.call('GET', '/WhoAmI')
        if (who['OrganizationId'] != config['expected_organization_id']
                or who['UserId'] != config['expected_caller_id']):
            raise Blocked('dataverse_organization_or_caller_mismatch')

    def call(self, method, path, payload=None):
        if not path.startswith('/') or '://' in path:
            raise Blocked('untrusted_dataverse_path')
        url = self.origin + '/api/data/v9.2' + quote(path, safe="/?$=&%(),':@")
        data = None if payload is None else json.dumps(payload).encode('utf-8')
        request = Request(url, method=method, data=data, headers={
            'Authorization': 'Bearer '+self.token, 'Content-Type': 'application/json; charset=utf-8',
            'Accept': 'application/json', 'OData-MaxVersion': '4.0', 'OData-Version': '4.0'})
        try:
            with build_opener(NoRedirect()).open(request, timeout=45) as response:
                body = response.read(8_000_001)
                self.events.append({'method': method, 'status': response.status})
                if len(body) > 8_000_000:
                    raise Blocked('dataverse_response_too_large')
                return json.loads(body) if body else {}
        except HTTPError as error:
            detail = safe_error(error.read(80_000))
            self.events.append({'method': method, 'status': error.code, 'error': detail})
            raise Blocked('dataverse_http_'+str(error.code)) from None
        except (URLError, TimeoutError, OSError):
            self.events.append({'method': method, 'status': 'network_uncertain'})
            raise Blocked('dataverse_network_uncertain_inspect_before_retry') from None


def ensure_references(client, config, document):
    for api, ref in document['properties']['connectionReferences'].items():
        logical = ref['connection']['connectionReferenceLogicalName']
        rows = client.call('GET', '/connectionreferences?$select=connectionreferenceid,connectionid,connectorid'
                           '&$filter='+quote("connectionreferencelogicalname eq '"+logical+"'", safe=''))['value']
        expected = '/providers/Microsoft.PowerApps/apis/'+api
        if rows:
            if len(rows) != 1 or rows[0]['connectionid'] != config['connections'][api] or rows[0]['connectorid'] != expected:
                raise Blocked('existing_reference_binding_mismatch')
        else:
            client.call('POST', '/connectionreferences', {
                'connectionreferencelogicalname': logical, 'connectionreferencedisplayname': 'INV-POC '+api,
                'connectorid': expected, 'connectionid': config['connections'][api]})


def verified_coowners(access, testers):
    expected = set(RIGHTS.split(','))
    return sum(any(
        entry.get('Principal', {}).get('systemuserid', entry.get('Principal', {}).get('ownerid')) == user['systemuserid']
        and expected.issubset({v.strip() for v in entry.get('AccessMask', '').split(',')})
        for entry in access.get('PrincipalAccesses', [])) for user in testers)


def update_storage_probe(client, config, path, backup_path):
    """Approved same-flow transition only; preserve definition and verify grants.

    Failed or uncertain mutations leave the actual state for explicit inspection;
    no automatic retry, fallback deployment, new connection or grant occurs.
    """
    current = client.call('GET', path+'?$select=workflowid,name,statecode,clientdata')
    if current['name'] != NAME:
        raise Blocked('unexpected_workflow_identity')
    target = quote(json.dumps({'@odata.id': path.lstrip('/')}), safe='')
    access_path = '/RetrieveSharedPrincipalsAndAccess(Target=@p1)?@p1='+target
    before_access = client.call('GET', access_path)
    if verified_coowners(before_access, config['testers']) != len(config['testers']):
        raise Blocked('coowner_grants_not_fully_verified')
    candidate = prepare(config, storage_probe=True)
    candidate['properties']['definition']['parameters']['EnableIntake']['defaultValue'] = True
    actual = json.loads(current['clientdata'])
    old = prepare(config)
    old['properties']['definition']['parameters']['EnableIntake']['defaultValue'] = True
    if actual not in (old, candidate):
        raise Blocked('existing_definition_changed_inspect_before_update')
    if not backup_path.exists():
        write_json(backup_path, {'workflow': current, 'shared_access': before_access})
    if actual != candidate or current['statecode'] != 1:
        if current['statecode'] == 1:
            client.call('PATCH', path, {'statecode': 0})
        stopped = client.call('GET', path+'?$select=statecode,clientdata')
        if stopped['statecode'] != 0 or json.loads(stopped['clientdata']) != actual:
            raise Blocked('stop_readback_not_verified')
        client.call('PATCH', path, {'clientdata': json.dumps(candidate)})
        client.call('PATCH', path, {'statecode': 1})
    after = client.call('GET', path+'?$select=workflowid,name,statecode,clientdata')
    if after['statecode'] != 1 or json.loads(after['clientdata']) != candidate:
        raise Blocked('storage_probe_activation_readback_mismatch')
    after_access = client.call('GET', access_path)
    if verified_coowners(after_access, config['testers']) != len(config['testers']):
        raise Blocked('coowner_grants_changed_after_update')
    return {'workflow': after, 'shared_access': after_access}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', required=True, type=__import__('pathlib').Path)
    parser.add_argument('--stage', choices=('prepare', 'create', 'inspect', 'share', 'update-stopped', 'activate-diagnostic', 'update-storage-probe'), default='prepare')
    parser.add_argument('--apply-approved', action='store_true')
    args = parser.parse_args()
    if not args.config.resolve().is_relative_to((ROOT/'private').resolve()):
        raise Blocked('configuration_must_remain_in_private_workspace')
    config = json.loads(args.config.read_text(encoding='utf-8-sig'))
    folder = args.config.parent
    state_path = folder/'diagnostic-state.private.json'
    document = prepare(config)
    write_json(folder/'diagnostic-clientdata.private.json', document)
    report = {'stage': args.stage, 'status': 'prepared', 'inference_calls': 0, 'archive_actions': 0}
    client = None
    try:
        if args.stage == 'prepare':
            return
        if args.stage != 'inspect' and not args.apply_approved:
            raise Blocked('explicit_approved_apply_required')
        client = Dataverse(config)
        if state_path.exists():
            state = json.loads(state_path.read_text(encoding='utf-8'))
        elif args.stage == 'create':
            state = {'workflowid': str(uuid.uuid4()), 'display_name': NAME,
                     'environment_name': config['environment_name']}
            write_json(state_path, state)  # Persist ID before a potentially uncertain create.
        else:
            raise Blocked('no_created_diagnostic_identity')
        identifier = str(uuid.UUID(state['workflowid']))
        if state['environment_name'] != config['environment_name']:
            raise Blocked('deployment_state_environment_mismatch')
        path = '/workflows('+identifier+')'
        if args.stage == 'create':
            ensure_references(client, config, document)
            found = client.call('GET', '/workflows?$select=workflowid,name&$filter=workflowid eq '+identifier)['value']
            if found:
                raise Blocked('workflow_already_exists_inspect_before_update')
            client.call('POST', '/workflows', {'workflowid': identifier, 'category': 5, 'name': NAME,
                'type': 1, 'primaryentity': 'none', 'statecode': 0,
                'description': 'Synthetic invoice intake; approved read-only diagnostic slice.',
                'clientdata': json.dumps(document)})
        elif args.stage == 'update-storage-probe':
            probe = update_storage_probe(client, config, path, folder/'before-storage-probe.private.json')
            write_json(folder/'storage-probe-readback.private.json', probe)
            report.update(storage_probe_active=True, coowner_grants_verified=len(config['testers']))
        elif args.stage == 'share':
            existing = client.call('GET', path+'?$select=name,clientdata')
            if existing['name'] != NAME:
                raise Blocked('unexpected_workflow_identity')
            for user in config['testers']:
                principal = str(uuid.UUID(user['systemuserid']))
                actual = client.call('GET', '/systemusers('+principal+')?$select=domainname,isdisabled,azureactivedirectoryobjectid')
                if (actual['domainname'].casefold() != user['upn'].casefold() or actual['isdisabled']
                        or actual['azureactivedirectoryobjectid'] != user['directory_id']):
                    raise Blocked('tester_identity_mismatch')
                client.call('POST', '/GrantAccess', {'Target': {'@odata.type': 'Microsoft.Dynamics.CRM.workflow',
                    'workflowid': identifier}, 'PrincipalAccess': {'Principal': {
                    '@odata.type': 'Microsoft.Dynamics.CRM.systemuser', 'systemuserid': principal}, 'AccessMask': RIGHTS}})
        elif args.stage == 'update-stopped':
            current = client.call('GET', path+'?$select=name,statecode')
            if current['name'] != NAME or current['statecode'] != 0:
                raise Blocked('workflow_not_matching_stopped_diagnostic')
            client.call('PATCH', path, {'clientdata': json.dumps(document)})
        elif args.stage == 'activate-diagnostic':
            current = client.call('GET', path+'?$select=name,clientdata,statecode')
            actual = json.loads(current['clientdata'])
            if actual != document or current['name'] != NAME or current['statecode'] != 0:
                raise Blocked('diagnostic_definition_or_state_changed')
            enabled = deepcopy(document)
            enabled['properties']['definition']['parameters']['EnableIntake']['defaultValue'] = True
            client.call('PATCH', path, {'clientdata': json.dumps(enabled)})
            client.call('PATCH', path, {'statecode': 1})
        current = client.call('GET', path+'?$select=workflowid,name,statecode,clientdata')
        private = {'workflow': current}
        try:
            target = quote(json.dumps({'@odata.id': 'workflows('+identifier+')'}), safe='')
            private['shared_access'] = client.call('GET', '/RetrieveSharedPrincipalsAndAccess(Target=@p1)?@p1='+target)
        except Blocked as error:
            private['shared_access_blocker'] = str(error)
        write_json(folder/'diagnostic-readback.private.json', private)
        report.update(status='readback_completed', statecode=current['statecode'])
        if args.stage in ('share', 'inspect', 'activate-diagnostic'):
            access = private.get('shared_access', {}).get('PrincipalAccesses', [])
            expected = set(RIGHTS.split(','))
            verified = 0
            for user in config['testers']:
                for entry in access:
                    principal = entry.get('Principal', {})
                    identifier = principal.get('systemuserid', principal.get('ownerid'))
                    rights = {v.strip() for v in entry.get('AccessMask', '').split(',')}
                    if identifier == user['systemuserid'] and expected.issubset(rights):
                        verified += 1
                        break
            report['coowner_grants_verified'] = verified
            report['tester_side_visibility_verified'] = False
            if args.stage == 'share' and verified != len(config['testers']):
                raise Blocked('coowner_grants_not_fully_verified')
    except Blocked as error:
        report.update(status='blocked', blocker=str(error))
    except Exception as error:
        # Never leave a partial mutation labelled prepared or print raw SDK errors.
        report.update(status='blocked', blocker='local_execution_error',
                      error_type=type(error).__name__)
    finally:
        if client:
            report['events'] = client.events
        report['checked_utc'] = datetime.now(timezone.utc).isoformat()
        # Preserve every attempt, including rejected validation and partial writes.
        attempt = 'attempt-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'-'+uuid.uuid4().hex[:8]+'.private.json'
        write_json(folder/attempt, report)
        write_json(folder/('deployment-'+args.stage+'.private.json'), report)
        print(json.dumps({k: v for k, v in report.items() if k != 'events'}))
    return 0 if report['status'] in ('prepared', 'readback_completed') else 2


if __name__ == '__main__':
    raise SystemExit(main())
