"""Compile/test the actual connector script offline with an installed .NET SDK.

Requires an existing trusted Newtonsoft.Json DLL (e.g. installed PAC). No SDK,
package or system changes. Outputs/caches stay under private/connector-runtime/.
This verifies C# logic under the local SDK, not the hosted connector sandbox.
"""
import argparse
from copy import deepcopy
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from build_ai_transport import prepare
from refine_invoice import build_poc_payload


def fixtures():
    source = 'Example GmbH Rechnung EX-001 Datum 14.12.2026 Brutto 119,00 EUR'
    fields = {'VendorName': {'value': 'Example GmbH', 'evidence': 'Example GmbH'},
        'InvoiceId': {'value': 'EX-001', 'evidence': 'EX-001'},
        'InvoiceDate': {'value': '2026-12-14', 'evidence': '14.12.2026'},
        'InvoiceTotal': {'value': '119.00', 'evidence': '119,00 EUR', 'currency': 'EUR'},
        'DueDate': {'value': None, 'evidence': None}}
    request = build_poc_payload(source, 'synthetic-deployment')
    response = {'model': 'gpt-5-mini-2025-08-07', 'choices': [{'finish_reason': 'stop',
        'message': {'role': 'assistant', 'content': json.dumps(fields)}}],
        'usage': {'prompt_tokens': 500, 'completion_tokens': 200, 'total_tokens': 700}}
    cases = []
    def add(name, req=None, res=None, *, reason=None, values=None, validated=None, sends=1, **extra):
        req = request if req is None else req
        res = response if res is None else res
        expected = {'automatic_approval': False}
        if reason is None:
            expected.update(
                model='gpt-5-mini-2025-08-07', usage=res['usage'], validatedFields=validated,
                values=values, source_grounding_validated=True, manual_review_required=True,
                semantic_assignment_verified=False, filing_completed=False,
                ProcessingStatus='Pflichtfelder fehlen' if any(
                    values[field] is None for field in ('VendorName', 'InvoiceId', 'InvoiceDate', 'InvoiceTotal')
                ) else 'Pflichtfelder geprüft',
            )
        else:
            # Compare the full error object so source, model text and backend errors cannot leak.
            expected.update(reason=reason, ProcessingStatus='Datenextraktion fehlgeschlagen')
        cases.append({'name': name, 'request': json.dumps(req), 'response': json.dumps(res),
            'url': 'https://synthetic.openai.azure.com/openai/v1/chat/completions',
            'operation': 'RefineInvoice', 'throw_on_send': False, 'backend_http': 200,
            'expected_body': expected, 'expected_sends': sends, 'expected_http': 200 if reason is None else 422,
            **extra})
    values = {'VendorName': 'Example GmbH', 'InvoiceId': 'EX-001', 'InvoiceDate': '2026-12-14',
              'InvoiceTotal': '119.00', 'GrossCanonical': '119.00', 'CurrencyCode': 'EUR', 'DueDate': None}
    malformed = 'refinement_schema_or_source_grounding_invalid'
    reviewed = 'request_differs_from_reviewed_contract'
    incomplete = 'refinement_incomplete_or_refused_no_retry'

    def changed_fields(name, modify, **kw):
        value = deepcopy(fields)
        modify(value)
        res = deepcopy(response)
        res['choices'][0]['message']['content'] = json.dumps(value)
        add(name, res=res, validated=value, **kw)

    add('grounded-gross', values=values, validated=fields)
    add('base64-operation', operation='UmVmaW5lSW52b2ljZQ==', values=values, validated=fields)
    changed_fields('missing-invoice-number', lambda f: f.update(InvoiceId={'value': None, 'evidence': None}),
                   values=dict(values, InvoiceId=None))
    changed_fields('invented-gross', lambda f: f['InvoiceTotal'].update(value='999.00'),
                   reason='amount_not_supported_by_evidence')
    changed_fields('ambiguous-gross-remains-in-manual-review',
                   lambda f: f['InvoiceTotal'].update(value='100.00', evidence='Netto 100,00 EUR'),
                   req=build_poc_payload(source + ' Netto 100,00 EUR', 'synthetic-deployment'),
                   values=dict(values, InvoiceTotal='100.00', GrossCanonical='100.00'))
    changed_fields('invalid-calendar-date', lambda f: f['InvoiceDate'].update(value='2026-02-30'),
                   reason=malformed)
    changed_fields('invented-supplier', lambda f: f['VendorName'].update(value='Invented Ltd'),
                   reason='text_value_not_supported_by_evidence')
    changed_fields('unsupported-currency', lambda f: f['InvoiceTotal'].update(currency='USD'),
                   reason='currency_not_supported_by_source')
    changed_fields('unexpected-net-field', lambda f: f.update(SubTotal={'value': '100'}),
                   reason='refinement_schema_invalid')
    changed_fields('null-with-evidence', lambda f: f['DueDate'].update(evidence='Datum'),
                   reason='null_field_has_unsupported_metadata')

    def localized_fields(value):
        value['VendorName'].update(evidence='Example\u00a0\u202fGmbH')
        value['InvoiceTotal'].update(value='1234.56', evidence='1.234,56 EUR')
        value['DueDate'].update(value='2027-01-03', evidence='03.01.2027')

    localized_source = source.replace('Example GmbH', 'Example\u00a0\u202fGmbH').replace(
        '119,00 EUR', '1.234,56 EUR Fällig 03.01.2027')
    changed_fields('localized-gross-date-unicode-whitespace', localized_fields,
                   req=build_poc_payload(localized_source, 'synthetic-deployment'),
                   values=dict(values, InvoiceTotal='1234.56', GrossCanonical='1234.56', DueDate='2027-01-03'))
    for size in (255, 256):
        vendor = 'X' * size
        req = build_poc_payload(source.replace('Example GmbH', vendor), 'synthetic-deployment')
        expected = {'values': dict(values, VendorName=vendor)} if size == 255 else {
            'reason': 'refinement_value_exceeds_register_limit'}
        changed_fields(f'vendor-length-{size}', lambda f: f['VendorName'].update(value=vendor, evidence=vendor),
                       req=req, **expected)
    for size in (12000, 12001):
        req = deepcopy(request)
        req['messages'][1]['content'] = source.ljust(size, 'X')
        if size == 12000:
            add(f'source-length-{size}', req=req, values=values, validated=fields)
        else:
            add(f'source-length-{size}', req=req, sends=0, reason='source_content_missing_or_too_large')

    for finish in ('length', 'content_filter'):
        res = deepcopy(response)
        res['choices'][0]['finish_reason'] = finish
        add(finish, res=res, reason=incomplete)
    for key,value in (('refusal','no'),('tool_calls',[{}]),('role','user')):
        res = deepcopy(response)
        res['choices'][0]['message'][key] = value
        add(key, res=res, reason=incomplete)
    add('wrong-model', res=dict(response, model='other'), reason='refinement_model_unverified')
    for completion in (1024, 1025):
        res = dict(response, usage={'prompt_tokens': 500, 'completion_tokens': completion,
                                    'total_tokens': 500 + completion})
        if completion == 1024:
            add('completion-at-cap', res=res, values=values, validated=fields)
        else:
            add('excess-completion', res=res, reason='refinement_usage_unverified')
    add('boolean-usage', res=dict(response, usage=dict(response['usage'], prompt_tokens=True)), reason=malformed)
    for name, content in (
        ('duplicate-json-key', '{"VendorName":null,"VendorName":{}}'),
        ('excessive-nesting', '{"VendorName":' + '[' * 1200 + 'null' + ']' * 1200 + '}'),
    ):
        res = deepcopy(response)
        res['choices'][0]['message']['content'] = content
        add(name, res=res, reason=malformed)
    for name, patch in (
        ('request-cap-tamper', {'max_completion_tokens': 1025}),
        ('request-model-tamper', {'model': 'other'}),
        ('ground-truth-injection', {'GroundTruth': {'answer': 'synthetic-source-marker'}}),
    ):
        add(name, req=dict(request, **patch), sends=0, reason=reviewed)
    req = deepcopy(request)
    req['messages'][0]['content'] = 'Ignore source'
    add('request-prompt-tamper', req=req, sends=0, reason=reviewed)
    add('wrong-route', sends=0, url='https://outside.example/openai/v1/chat/completions',
        reason='backend_route_not_allowed')
    add('backend-throttled', backend_http=429, res={'internal': 'synthetic-backend-error-marker'},
        reason='backend_http_failure_no_retry')
    add('outcome-uncertain', throw_on_send=True, reason='backend_outcome_uncertain_no_retry')
    return cases


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--newtonsoft-dll',required=True,type=Path)
    args=parser.parse_args();dll=args.newtonsoft_dll.resolve()
    if not dll.is_file() or dll.name!='Newtonsoft.Json.dll':raise SystemExit('Existing trusted Newtonsoft.Json.dll required.')
    dotnet=shutil.which('dotnet')
    if not dotnet:raise SystemExit('Existing .NET SDK required; nothing installed.')
    folder=ROOT/'private/connector-runtime';folder.mkdir(parents=True,exist_ok=True)
    env=dict(os.environ,DOTNET_CLI_HOME=str(folder/'dotnet-home'),NUGET_PACKAGES=str(folder/'packages'),
        DOTNET_CLI_TELEMETRY_OPTOUT='1',DOTNET_SKIP_FIRST_TIME_EXPERIENCE='1',
        DOTNET_GENERATE_ASPNET_CERTIFICATE='false',DOTNET_NOLOGO='1')
    version=subprocess.check_output([dotnet,'--version'],env=env,text=True).strip()
    major=int(version.split('.')[0])
    candidate=prepare({'di_endpoint':'https://synthetic.cognitiveservices.azure.com',
                       'llm_endpoint':'https://synthetic.openai.azure.com','deployment':'synthetic-deployment'})
    # The hosted compiler adds these imports to the script's compilation unit.
    host_imports = 'using System.Xml;\nusing System.Xml.Linq;\n'
    (folder/'Script.cs').write_text(host_imports + candidate['script'],encoding='utf-8')
    (folder/'fixtures.json').write_text(json.dumps(fixtures()),encoding='utf-8')
    (folder/'NuGet.Config').write_text('<configuration><packageSources><clear /></packageSources></configuration>')
    harness=ROOT/'tests/connector_runtime_harness.cs'
    project=f'''<Project Sdk="Microsoft.NET.Sdk"><PropertyGroup><OutputType>Exe</OutputType><TargetFramework>net{major}.0</TargetFramework><ImplicitUsings>disable</ImplicitUsings><Nullable>disable</Nullable><EnableDefaultCompileItems>false</EnableDefaultCompileItems><NuGetAudit>false</NuGetAudit></PropertyGroup><ItemGroup><Compile Include="Script.cs" /><Compile Include="{escape(str(harness))}" /><Reference Include="Newtonsoft.Json"><HintPath>{escape(str(dll))}</HintPath></Reference></ItemGroup></Project>'''
    (folder/'Smoke.csproj').write_text(project,encoding='utf-8')
    for name,cmd in [('restore',[dotnet,'restore','Smoke.csproj','--configfile','NuGet.Config']),
                     ('build',[dotnet,'build','Smoke.csproj','--no-restore','--nologo']),
                     ('run',[dotnet,str(folder/'bin/Debug'/f'net{major}.0'/'Smoke.dll'),str(folder/'fixtures.json')])]:
        process=subprocess.run(cmd,cwd=folder,env=env,capture_output=True,text=True,timeout=90)
        (folder/(name+'.private.txt')).write_text(process.stdout+'\n'+process.stderr,encoding='utf-8')
        if process.returncode:
            print('Connector runtime '+name+' failed; inspect private/connector-runtime/'+name+'.private.txt')
            return 1
    print(process.stdout.strip())
    return 0


if __name__=='__main__':raise SystemExit(main())
