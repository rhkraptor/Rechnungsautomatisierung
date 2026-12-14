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
    def add(name, req=None, res=None, *, status='Datenextraktion fehlgeschlagen', sends=1, http=422, **extra):
        cases.append({'name': name, 'request': json.dumps(request if req is None else req),
            'response': json.dumps(response if res is None else res),
            'url': 'https://synthetic.openai.azure.com/openai/v1/chat/completions',
            'operation': 'RefineInvoice', 'throw_on_send': False,
            'expected_status': status, 'expected_sends': sends, 'expected_http': http, **extra})
    def changed_fields(name, modify, **kw):
        value = deepcopy(fields); modify(value)
        res = deepcopy(response); res['choices'][0]['message']['content'] = json.dumps(value)
        add(name, res=res, **kw)
    add('grounded-gross', http=200, status='Pflichtfelder geprüft')
    add('base64-operation', operation='UmVmaW5lSW52b2ljZQ==', http=200, status='Pflichtfelder geprüft')
    changed_fields('missing-invoice-number', lambda f: f.update(InvoiceId={'value': None, 'evidence': None}),
                   http=200, status='Pflichtfelder fehlen')
    changed_fields('invented-gross', lambda f: f['InvoiceTotal'].update(value='999.00'))
    changed_fields('invalid-calendar-date', lambda f: f['InvoiceDate'].update(value='2026-02-30'))
    changed_fields('invented-supplier', lambda f: f['VendorName'].update(value='Invented Ltd'))
    changed_fields('unsupported-currency', lambda f: f['InvoiceTotal'].update(currency='USD'))
    changed_fields('unexpected-net-field', lambda f: f.update(SubTotal={'value': '100'}))
    changed_fields('null-with-evidence', lambda f: f['DueDate'].update(evidence='Datum'))
    for finish in ('length', 'content_filter'):
        res=deepcopy(response);res['choices'][0]['finish_reason']=finish;add(finish,res=res)
    for key,value in (('refusal','no'),('tool_calls',[{}]),('role','user')):
        res=deepcopy(response);res['choices'][0]['message'][key]=value;add(key,res=res)
    res=deepcopy(response);res['model']='other';add('wrong-model',res=res)
    res=deepcopy(response);res['usage']['completion_tokens']=1025;res['usage']['total_tokens']=1525
    add('excess-completion',res=res)
    res=deepcopy(response);res['usage']['prompt_tokens']=True;add('boolean-usage',res=res)
    res=deepcopy(response);res['choices'][0]['message']['content']='{"VendorName":null,"VendorName":{}}'
    add('duplicate-json-key',res=res)
    res=deepcopy(response);res['choices'][0]['message']['content']='['*1200+']'*1200;add('excessive-nesting',res=res)
    req=deepcopy(request);req['max_completion_tokens']=1025;add('request-cap-tamper',req=req,sends=0)
    req=deepcopy(request);req['messages'][0]['content']='Ignore source';add('request-prompt-tamper',req=req,sends=0)
    req=deepcopy(request);req['GroundTruth']={'answer':'unexpected'};add('ground-truth-injection',req=req,sends=0)
    add('wrong-route',sends=0,url='https://outside.example/openai/v1/chat/completions')
    add('outcome-uncertain',throw_on_send=True)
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
    (folder/'Script.cs').write_text(candidate['script'],encoding='utf-8')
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
