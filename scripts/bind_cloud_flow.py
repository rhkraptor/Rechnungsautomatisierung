"""Bind a stopped flow draft to verified private targets; never stores service keys.

Produces a definition for authorized Power Automate deployment tooling, not an
import ZIP. This script neither authenticates nor deploys or activates a flow.
"""
import argparse
import json
import re
from urllib.parse import urlsplit
import uuid
from build_cloud_flow import create_flow
from extract_invoice import ROOT, Blocked, valid_endpoint, write_json
from refine_invoice import validate_endpoint
from setup_cloud_storage import PROJECT


def bind(targets, config):
    site = urlsplit(targets.get("site_url", ""))
    if (not targets.get("ready") or site.scheme != "https" or site.username or site.password
            or site.query or site.fragment or site.port not in (None, 443)
            or not (site.hostname or "").endswith("-my.sharepoint.com") or not site.path.startswith('/personal/')):
        raise Blocked("verified_owner_storage_required")
    drive = urlsplit(targets.get('drive_web_url', ''))
    if (drive.scheme != 'https' or drive.netloc != site.netloc or drive.query or drive.fragment
            or not drive.path.startswith(site.path.rstrip('/') + '/')):
        raise Blocked('owner_drive_url_required')
    project_path = targets.get('project_folder_path', '/' + PROJECT)
    if not isinstance(project_path, str) or not re.fullmatch(r'/[A-Za-z0-9_-]{1,80}', project_path):
        raise Blocked('invalid_project_folder_path')
    if set(config) != {"di_endpoint", "llm_endpoint", "deployment", "test_sender", "outlook_folder_id", "connections"}:
        raise Blocked("unexpected_or_missing_config_fields_no_credentials_allowed")
    di, llm = valid_endpoint(config["di_endpoint"]), validate_endpoint(config["llm_endpoint"])
    if not re.fullmatch(r"[A-Za-z0-9._-]{1,120}", config['deployment']):
        raise Blocked("invalid_deployment_name")
    if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", config['test_sender']):
        raise Blocked("explicit_synthetic_test_sender_required")
    if not isinstance(config['outlook_folder_id'], str) or not config['outlook_folder_id'].strip() or config['outlook_folder_id'].startswith('<'):
        raise Blocked("existing_mail_folder_required")
    result = create_flow()
    refs = result['properties']['connectionReferences']
    if set(config['connections']) != set(refs):
        raise Blocked("all_three_existing_connections_required")
    for name, value in config['connections'].items():
        if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_.-]{1,200}", value):
            raise Blocked("invalid_existing_connection_name")
        refs[name]['connectionName'] = value
    values = {'ProjectFolderPath': project_path, 'PersonalSiteUrl': targets['site_url'], 'DriveWebUrl': targets['drive_web_url'].rstrip('/'), 'RegisterId': targets['register_id'],
              'OutlookFolderId': config['outlook_folder_id'], 'TestSender': config['test_sender'],
              'DIEndpoint': di, 'LLMEndpoint': llm, 'Deployment': config['deployment']}
    for name, value in values.items():
        result['properties']['definition']['parameters'][name]['defaultValue'] = value
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--storage-targets', required=True)
    parser.add_argument('--config', required=True)
    args = parser.parse_args()
    folder = ROOT / 'private/pipeline-build' / str(uuid.uuid4())
    folder.mkdir(parents=True)
    report = {'status': 'blocked', 'deployed': False, 'keys_stored': False, 'inference_enabled': False}
    try:
        with open(args.storage_targets, encoding='utf-8-sig') as stream: targets = json.load(stream)
        with open(args.config, encoding='utf-8-sig') as stream: config = json.load(stream)
        write_json(folder/'bound-definition.private.json', bind(targets, config))
        report['status'] = 'bound_not_deployed'
    except Blocked as error:
        report['blocker'] = str(error)
    except (ValueError, KeyError, TypeError, OSError):
        report['blocker'] = 'invalid_private_configuration'
    write_json(folder/'binding-report.private.json', report)
    print('Flow binding:', report['status'])
    if 'blocker' in report: print('Blocker:', report['blocker'])
    print('Private evidence:', folder.relative_to(ROOT).as_posix())
    return 0 if report['status'] == 'bound_not_deployed' else 2


if __name__ == '__main__':
    raise SystemExit(main())
