"""Discover or add POC storage in the authenticated owner's existing university drive.

Read-only by default. --apply creates only the named project folders/register;
never creates sites, shares, mailboxes, identities or Azure resources.
"""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlsplit
from urllib.request import Request, build_opener
import uuid

from extract_invoice import ROOT, Blocked, NoRedirect, cli, write_json

GRAPH = "https://graph.microsoft.com/v1.0"
PROJECT = "Rechnungsautomatisierung"
FOLDERS = ("01-Invoices", "02-Evidence", "03-Review", "04-Exports")
REGISTER = "DF-Invoice-Register"
FIELDS = ("VendorName", "InvoiceId", "InvoiceDate", "DueDate", "SubTotal", "TotalTax", "InvoiceTotal")


def register_schema():
    columns = [{"name": name, "required": False, "text": {"maxLength": 255}}
               for name in (*FIELDS, "RunId", "DocumentItemId", "DocumentUrl", "OriginalFileName")]
    for name in ("RecordId", "SourceSHA256", "DuplicateKey"):
        column = {"name": name, "required": name == "RecordId", "indexed": True,
                  "text": {"maxLength": 255}}
        if name == "RecordId":
            column["enforceUniqueValues"] = True
        columns.append(column)
    for name in ("RawJson", "RefinedJson", "ValidationJson", "ReviewJson", "IntakeKey"):
        columns.append({"name": name, "required": False,
                        "text": {"allowMultipleLines": True, "textType": "plain"}})
    columns.append({"name": "ProcessingStatus", "required": True, "choice": {"allowTextEntry": False,
                    "choices": ["reserved", "processing", "review_required", "reviewed", "blocked"]}})
    # Header fields deliberately remain nullable for draft/missing-number cases.
    return {"displayName": REGISTER, "description": "Synthetic invoice POC register; no automatic payment approval.",
            "list": {"template": "genericList"}, "columns": columns}


class Graph:
    def __init__(self, token):
        if not isinstance(token, str) or not token.strip() or token.startswith("<"):
            raise Blocked("graph_token_unavailable")
        self.token = token
        self.events = []

    def call(self, method, path, payload=None, allow_missing=False):
        # Pagination is allowed only back to the fixed Microsoft Graph endpoint.
        url = path if path.startswith(GRAPH + "/") else GRAPH + path if path.startswith("/") else ""
        if not url or urlsplit(url).netloc != "graph.microsoft.com" or not url.startswith(GRAPH + "/"):
            raise Blocked("untrusted_graph_endpoint")
        data = None if payload is None else json.dumps(payload).encode("utf-8")
        req = Request(url, data=data, method=method,
                      headers={"Authorization": "Bearer " + self.token, "Content-Type": "application/json"})
        try:
            with build_opener(NoRedirect()).open(req, timeout=30) as response:
                body = response.read(10_000_001)
                if len(body) > 10_000_000:
                    raise Blocked("graph_response_too_large")
                self.events.append({"method": method, "status": response.status})
                return json.loads(body) if body else {}
        except HTTPError as error:
            event = {"method": method, "status": error.code}
            try:
                code = json.loads(error.read(16384)).get("error", {}).get("code")
                if isinstance(code, str) and re.fullmatch(r"[A-Za-z][A-Za-z0-9_.-]{0,80}", code):
                    event["error_code"] = code
            except (ValueError, TypeError, AttributeError, OSError):
                pass
            self.events.append(event)
            if error.code == 404 and allow_missing:
                return None
            # Never persist response bodies, auth headers or server exception text.
            raise Blocked("graph_http_" + str(error.code)) from None
        except (URLError, TimeoutError, OSError):
            raise Blocked("graph_network_unavailable") from None

    def collection(self, path):
        records = []
        for _ in range(100):
            page = self.call("GET", path)
            records.extend(page.get("value", []))
            path = page.get("@odata.nextLink")
            if not path:
                return records
        raise Blocked("graph_pagination_limit")


def discover(graph, expected_owner=None):
    if expected_owner:
        identity = graph.call("GET", "/me?$select=id,mail,userPrincipalName,userType")
        accounts = {str(identity.get(k) or '').casefold() for k in ('mail', 'userPrincipalName')}
        if expected_owner['account'].casefold() not in accounts or identity.get('userType') == 'Guest':
            raise Blocked('graph_account_or_tenant_mismatch')
    # GET /me/drive can auto-provision a drive. Enumerate existing drives instead.
    drives = graph.collection('/me/drives?$select=id,driveType,webUrl')
    candidates = []
    for drive in drives:
        location = urlsplit(drive.get('webUrl', ''))
        if (drive.get('driveType') == 'business' and location.scheme == 'https'
                and (location.hostname or '').endswith('-my.sharepoint.com')
                and location.path.startswith('/personal/')
                and (not expected_owner or location.hostname == expected_owner['drive_host'])):
            candidates.append(drive)
    if len(candidates) != 1:
        raise Blocked('no_unique_existing_owner_drive_visible')
    drive = candidates[0]
    root = graph.call("GET", "/drives/" + quote(drive['id'], safe='') + "/root?$select=id,webUrl,sharepointIds")
    ids = root.get("sharepointIds", {})
    site_url = ids.get("siteUrl", "")
    parts = urlsplit(site_url)
    if (drive.get("driveType") != "business" or parts.scheme != "https"
            or not (parts.hostname or "").endswith("-my.sharepoint.com")
            or not parts.path.startswith("/personal/") or parts.username or parts.password
            or not all(re.fullmatch(r"[a-fA-F0-9-]{36}", ids.get(k, "")) for k in ("siteId", "webId"))):
        raise Blocked("owner_personal_university_site_not_resolved")
    site_id = ",".join((parts.hostname, ids["siteId"], ids["webId"]))
    return {"drive_id": drive["id"], "drive_web_url": drive["webUrl"], "root_item_id": root["id"], "site_id": site_id,
            "site_url": site_url, "ownership": "authenticated_owner_personal_university_storage"}


def ensure_folder(graph, parent_id, name, apply, drive_id):
    path = "/drives/" + quote(drive_id, safe='') + "/items/" + quote(parent_id, safe="")
    existing = graph.call("GET", path + ":/" + quote(name, safe=""), allow_missing=True)
    if existing:
        if "folder" not in existing:
            raise Blocked("folder_name_collision_with_file")
        return existing
    if not apply:
        return None
    return graph.call("POST", path + "/children", {
        "name": name, "folder": {}, "@microsoft.graph.conflictBehavior": "fail"})


def verify_columns(existing, expected):
    by_name = {c["name"]: c for c in existing}
    for column in expected:
        actual = by_name.get(column["name"])
        facet = "text" if "text" in column else "choice"
        if not actual or facet not in actual or bool(actual.get("required")) != bool(column.get("required")):
            raise Blocked("existing_register_schema_incompatible")
        if column.get("enforceUniqueValues") and not actual.get("enforceUniqueValues"):
            raise Blocked("existing_register_uniqueness_missing")
        if column.get("indexed") and not actual.get("indexed"):
            raise Blocked("existing_register_index_missing")
        if facet == "text" and bool(actual[facet].get("allowMultipleLines")) != bool(column[facet].get("allowMultipleLines")):
            raise Blocked("existing_register_text_shape_incompatible")
        if facet == "choice" and not set(column[facet]["choices"]).issubset(actual[facet].get("choices", [])):
            raise Blocked("existing_register_status_choices_missing")


def provision(graph, apply=False, expected_owner=None):
    target = discover(graph, expected_owner)
    base = "/sites/" + quote(target["site_id"], safe=",") + "/lists"
    registers = [x for x in graph.collection(base + "?$select=id,displayName") if x["displayName"] == REGISTER]
    if len(registers) > 1:
        raise Blocked("ambiguous_existing_register")
    register = registers[0] if registers else None
    if register:
        verify_columns(graph.collection(base + "/" + quote(register["id"], safe="") + "/columns"), register_schema()["columns"])
    # Complete read-only discovery before any mutation. No broad-site search.
    folder = ensure_folder(graph, target["root_item_id"], PROJECT, False, target['drive_id'])
    children = {}
    if folder:
        children = {name: ensure_folder(graph, folder["id"], name, False, target['drive_id']) for name in FOLDERS}
    if apply:
        folder = folder or ensure_folder(graph, target["root_item_id"], PROJECT, True, target['drive_id'])
        for name in FOLDERS:
            children[name] = children.get(name) or ensure_folder(graph, folder["id"], name, True, target['drive_id'])
        if not register:
            register = graph.call("POST", base, register_schema())
            verify_columns(graph.collection(base + "/" + quote(register["id"], safe="") + "/columns"), register_schema()["columns"])
    target.update(project_folder_path='/' + PROJECT, project_folder_id=folder["id"] if folder else None,
                  folders={name: value["id"] if value else None for name, value in children.items()},
                  register_id=register["id"] if register else None,
                  ready=bool(register and folder and all(children.get(name) for name in FOLDERS)))
    return target


def diagnose(graph, folder, expected_owner=None):
    results = {}
    try:
        identity = graph.call('GET', '/me?$select=id,mail,userPrincipalName,userType')
        write_json(folder / 'identity.private.json', identity)
        results['identity'] = 'readable'
        results['account_matches_expected'] = (expected_owner['account'].casefold() in {
            str(identity.get(k) or '').casefold() for k in ('mail', 'userPrincipalName')}) if expected_owner else None
        results['guest_identity'] = identity.get('userType') == 'Guest'
    except Blocked as error:
        results['identity_blocker'] = str(error)
    try:
        drives = graph.collection('/me/drives?$select=id,driveType,webUrl')
        write_json(folder / 'existing-drives.private.json', drives)
        results['visible_drives'] = len(drives)
        results['expected_host_visible'] = any(urlsplit(d.get('webUrl', '')).hostname == expected_owner['drive_host'] for d in drives) if expected_owner else None
    except Blocked as error:
        results['drives_blocker'] = str(error)
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument('--diagnose', action='store_true', help='Read identity and enumerate existing drives only; never create resources.')
    args = parser.parse_args()
    if args.apply and args.diagnose:
        parser.error('--diagnose cannot be combined with --apply')
    folder = ROOT / "private" / "pipeline-setup" / str(uuid.uuid4())
    folder.mkdir(parents=True)
    report = {"updated_utc": datetime.now(timezone.utc).isoformat(), "status": "blocked",
              "mode": "apply" if args.apply else "read_only", "inference_calls": 0, "sites_created": 0}
    graph = None
    try:
        # No interactive login, token extraction from browser, registration or consent automation.
        token = os.environ.get("DF_GRAPH_ACCESS_TOKEN") or cli([
            "account", "get-access-token", "--resource-type", "ms-graph", "--query", "accessToken"])
        graph = Graph(token)
        owner_path = ROOT / 'private/pipeline-setup/expected-owner.private.json'
        expected = json.loads(owner_path.read_text(encoding='utf-8-sig')) if owner_path.exists() else None
        if args.diagnose:
            report.update(status='diagnostic_completed', diagnostic=diagnose(graph, folder, expected))
            write_json(folder / 'report.private.json', {**report, 'operations': graph.events})
            print('Read-only Graph diagnostic:', json.dumps(report['diagnostic']))
            print('Private evidence:', folder.relative_to(ROOT).as_posix())
            return 0
        if not expected or not expected.get('account') or not expected.get('drive_host'):
            raise Blocked('expected_owner_configuration_required')
        target = provision(graph, args.apply, expected)
        write_json(folder / "targets.private.json", target)
        write_json(folder / "register-schema.private.json", register_schema())
        report.update(status="configured" if args.apply and target["ready"] else "discovered",
                      storage_ready=target["ready"])
    except Blocked as error:
        report["blocker"] = str(error)
    except (KeyError, ValueError, TypeError, OSError):
        report["blocker"] = "invalid_discovery_or_local_input"
    report["operations"] = graph.events if graph else []
    write_json(folder / "report.private.json", report)
    print("Storage setup:", report["status"])
    if "blocker" in report:
        print("Blocker:", report["blocker"])
    print("Private evidence:", folder.relative_to(ROOT).as_posix())
    return 0 if report["status"] != "blocked" else 2


if __name__ == "__main__":
    raise SystemExit(main())
