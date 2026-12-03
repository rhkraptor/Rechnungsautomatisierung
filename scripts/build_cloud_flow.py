"""Generate a stopped Power Automate WDL draft and storage schema; no cloud calls.

This is an inspectable definition, NOT a certified import ZIP. Connector binding,
tenant validation and activation must succeed before it is a deployed flow.
"""
from copy import deepcopy
import json
import uuid
from extract_invoice import ROOT, write_json
from refine_invoice import build_payload, FIELDS
from setup_cloud_storage import register_schema

SECURE = {"secureData": {"properties": ["inputs", "outputs"]}}


def action(kind, inputs, after=None, **extra):
    value = {"type": kind, "inputs": inputs, "runAfter": {after: ["Succeeded"]} if after else {}, **extra}
    if kind in ("Http", "OpenApiConnection"):
        value["inputs"]["retryPolicy"] = {"type": "none"}
    value["runtimeConfiguration"] = deepcopy(SECURE)
    return value


def connector(name, operation, parameters, after=None):
    return action("OpenApiConnection", {"host": {"apiId": "/providers/Microsoft.PowerApps/apis/" + name,
                  "connectionName": name, "operationId": operation}, "parameters": parameters}, after)


def sharepoint(operation, parameters, after=None):
    parameters = dict(parameters)
    if "item/ProcessingStatus" in parameters:
        parameters["item/ProcessingStatus/Value"] = parameters.pop("item/ProcessingStatus")
    return connector("shared_sharepointonline", operation, {
        "dataset": "@parameters('PersonalSiteUrl')", "table": "@parameters('RegisterId')", **parameters}, after)


def update(parameters, after=None):
    return sharepoint("PatchItem", {"id": "@body('Reserve_invoice')?['ID']", **parameters}, after)


def create_flow():
    parameters = {"$connections": {"type": "Object", "defaultValue": {}},
                  "ProjectFolderPath": {"type": "String", "defaultValue": "/Rechnungsautomatisierung"},
                  "$authentication": {"type": "SecureObject", "defaultValue": {}},
                  "EnableInference": {"type": "Bool", "defaultValue": False},
                  "MaximumInvoices": {"type": "Int", "defaultValue": 5},
                  "DIKey": {"type": "SecureString"}, "LLMKey": {"type": "SecureString"}}
    for name in ("PersonalSiteUrl", "DriveWebUrl", "RegisterId", "OutlookFolderId", "TestSender", "DIEndpoint", "LLMEndpoint", "Deployment"):
        parameters[name] = {"type": "String", "defaultValue": "<configure-privately>"}
    steps = {}
    steps["Record_id"] = action("Compose", "@guid()")
    steps["Reserve_invoice"] = sharepoint("PostItem", {
        "item/Title": "@outputs('Record_id')", "item/RecordId": "@outputs('Record_id')",
        "item/IntakeKey": "@outputs('Intake_key')", "item/ProcessingStatus": "reserved",
        "item/RunId": "@workflow()?['run']?['name']", "item/OriginalFileName": "@items('Each_attachment')?['name']"}, "Record_id")
    process = {}
    process["Get_PDF"] = connector("shared_office365", "GetAttachment_V2", {
        "messageId": "@triggerBody()?['id']", "attachmentId": "@items('Each_attachment')?['id']"})
    process["Check_PDF"] = {"type": "If", "expression": "@and(lessOrEquals(body('Get_PDF')?['size'],20000000),equals(body('Get_PDF')?['isInline'],false),startsWith(body('Get_PDF')?['contentBytes'],'JVBERi0'))",
        "actions": {}, "else": {"actions": {"Reject_PDF": update({"item/ProcessingStatus": "blocked", "item/ValidationJson": '{"reason":"invalid_pdf"}'})}}, "runAfter": {"Get_PDF": ["Succeeded"]}}
    valid = process["Check_PDF"]["actions"]
    valid["Store_PDF"] = connector("shared_onedriveforbusiness", "CreateFile", {
        "folderPath": "@concat(parameters('ProjectFolderPath'),'/01-Invoices')", "name": "@concat(outputs('Record_id'),'.pdf')",
        "body": "@base64ToBinary(body('Get_PDF')?['contentBytes'])"})
    valid["Mark_processing"] = update({"item/ProcessingStatus": "processing", "item/DocumentItemId": "@body('Store_PDF')?['Id']",
        "item/DocumentUrl": "@concat(parameters('DriveWebUrl'),parameters('ProjectFolderPath'),'/01-Invoices/',outputs('Record_id'),'.pdf')"}, "Store_PDF")
    valid["DI_analyze"] = action("Http", {
        "uri": "@concat(parameters('DIEndpoint'),'/documentintelligence/documentModels/prebuilt-invoice:analyze?api-version=2024-11-30&locale=de-DE&pages=1')",
        "method": "POST", "headers": {"Ocp-Apim-Subscription-Key": "@parameters('DIKey')", "Content-Type": "application/pdf"},
        "body": "@base64ToBinary(body('Get_PDF')?['contentBytes'])"}, "Mark_processing", operationOptions="DisableAsyncPattern")
    valid["DI_response"] = action("InitializeVariable", {"variables": [{"name": "DIResult", "type": "object", "value": {"status": "notStarted"}}]}, "DI_analyze")
    # Initializers must be at the workflow root, not inside scopes/loops.
    del valid["DI_response"]
    valid["Reset_DI_result"] = action("SetVariable", {"name": "DIResult", "value": {"status": "notStarted"}}, "DI_analyze")
    poll = {"type": "Until", "expression": "@or(equals(variables('DIResult')?['status'],'succeeded'),equals(variables('DIResult')?['status'],'failed'))",
            "limit": {"count": 45, "timeout": "PT3M"}, "runAfter": {}, "actions": {
                "Wait_for_DI": action("Wait", {"interval": {"count": 2, "unit": "Second"}}),
                "DI_poll": action("Http", {"uri": "@outputs('DI_analyze')?['headers']?['Operation-Location']", "method": "GET",
                    "headers": {"Ocp-Apim-Subscription-Key": "@parameters('DIKey')"}}, "Wait_for_DI", operationOptions="DisableAsyncPattern"),
                "Keep_DI": action("SetVariable", {"name": "DIResult", "value": "@body('DI_poll')"}, "DI_poll")}}
    valid["Trusted_poll_URL"] = {"type": "If", "expression": "@startsWith(coalesce(outputs('DI_analyze')?['headers']?['Operation-Location'],''),concat(parameters('DIEndpoint'),'/documentintelligence/'))",
        "actions": {"Poll_DI": poll}, "else": {"actions": {"Invalid_poll_URL": action("Compose", "No follow-up request was sent to an untrusted operation URL.")}}, "runAfter": {"Reset_DI_result": ["Succeeded"]}}
    valid["Store_DI"] = connector("shared_onedriveforbusiness", "CreateFile", {
        "folderPath": "@concat(parameters('ProjectFolderPath'),'/02-Evidence')", "name": "@concat(outputs('Record_id'),'.di.private.json')", "body": "@string(variables('DIResult'))"}, "Trusted_poll_URL")
    valid["DI_succeeded"] = {"type": "If", "expression": "@and(equals(variables('DIResult')?['status'],'succeeded'),greater(length(coalesce(variables('DIResult')?['analyzeResult']?['content'],'')),0),lessOrEquals(length(coalesce(variables('DIResult')?['analyzeResult']?['content'],'')),12000))",
        "actions": {}, "else": {"actions": {"DI_blocked": update({"item/ProcessingStatus": "blocked", "item/ValidationJson": '{"reason":"di_failed_or_source_bounds"}'})}}, "runAfter": {"Store_DI": ["Succeeded"]}}
    extraction = valid["DI_succeeded"]["actions"]
    payload = build_payload("source", "deployment")
    payload["model"] = "@parameters('Deployment')"
    payload["messages"][1]["content"] = "@variables('DIResult')?['analyzeResult']?['content']"
    extraction["LLM_request"] = action("Compose", payload)
    extraction["Store_request"] = connector("shared_onedriveforbusiness", "CreateFile", {
        "folderPath": "@concat(parameters('ProjectFolderPath'),'/02-Evidence')", "name": "@concat(outputs('Record_id'),'.request.private.json')", "body": "@string(outputs('LLM_request'))"}, "LLM_request")
    extraction["LLM_refine"] = action("Http", {"uri": "@concat(parameters('LLMEndpoint'),'/openai/v1/chat/completions')", "method": "POST",
        "headers": {"api-key": "@parameters('LLMKey')", "Content-Type": "application/json"}, "body": "@outputs('LLM_request')"}, "Store_request", operationOptions="DisableAsyncPattern")
    extraction["Store_LLM"] = connector("shared_onedriveforbusiness", "CreateFile", {
        "folderPath": "@concat(parameters('ProjectFolderPath'),'/02-Evidence')", "name": "@concat(outputs('Record_id'),'.llm.private.json')", "body": "@string(body('LLM_refine'))"}, "LLM_refine")
    extraction["LLM_complete"] = {"type": "If", "expression": "@and(equals(body('LLM_refine')?['choices']?[0]?['finish_reason'],'stop'),empty(body('LLM_refine')?['choices']?[0]?['message']?['refusal']))",
        "actions": {}, "else": {"actions": {"LLM_blocked": update({"item/ProcessingStatus": "blocked", "item/ValidationJson": '{"reason":"llm_incomplete_or_refused"}'})}}, "runAfter": {"Store_LLM": ["Succeeded"]}}
    refined = extraction["LLM_complete"]["actions"]
    refined["Parse_refined"] = action("ParseJson", {"content": "@body('LLM_refine')?['choices']?[0]?['message']?['content']",
        "schema": payload["response_format"]["json_schema"]["schema"]})
    raw = {}
    for field in FIELDS:
        prefix = "variables('DIResult')?['analyzeResult']?['documents']?[0]?['fields']?['" + field + "']"
        if field in ("SubTotal", "TotalTax", "InvoiceTotal"):
            raw[field] = "@coalesce(" + prefix + "?['valueCurrency']?['amount']," + prefix + "?['valueNumber'])"
        else:
            raw[field] = "@" + prefix + ("?['valueDate']" if field.endswith("Date") else "?['valueString']")
    refined["Raw_values"] = action("Compose", raw, "Parse_refined")
    refined["Refined_values"] = action("Compose", {f: "@body('Parse_refined')?['" + f + "']?['value']" for f in FIELDS}, "Raw_values")
    refined["Missing_fields"] = action("Query", {"from": list(FIELDS), "where": "@empty(outputs('Refined_values')?[item()])"}, "Refined_values")
    refined["Changed_fields"] = action("Query", {"from": list(FIELDS), "where": "@not(equals(string(outputs('Raw_values')?[item()]),string(outputs('Refined_values')?[item()])))"}, "Missing_fields")
    refined["Unsupported_evidence"] = action("Query", {"from": list(FIELDS), "where": "@if(empty(body('Parse_refined')?[item()]?['value']),not(empty(body('Parse_refined')?[item()]?['evidence'])),or(empty(body('Parse_refined')?[item()]?['evidence']),not(contains(variables('DIResult')?['analyzeResult']?['content'],coalesce(body('Parse_refined')?[item()]?['evidence'],'')))))"}, "Changed_fields")
    refined["Duplicate_key"] = action("Compose", "@if(or(empty(outputs('Refined_values')?['VendorName']),empty(outputs('Refined_values')?['InvoiceId'])),'',string(createArray(trim(outputs('Refined_values')?['VendorName']),trim(outputs('Refined_values')?['InvoiceId']))))", "Unsupported_evidence")
    refined["Find_previous"] = sharepoint("GetItems", {"$top": 6}, "Duplicate_key")
    refined["Duplicate_records"] = action("Query", {"from": "@body('Find_previous')?['value']", "where": "@and(not(empty(outputs('Duplicate_key'))),not(equals(item()?['RecordId'],outputs('Record_id'))),equals(item()?['DuplicateKey'],outputs('Duplicate_key')))"}, "Find_previous")
    refined["Validation_summary"] = action("Compose", {"policy_version": "cloud-draft-0.1", "required_fields": list(FIELDS),
        "missing_fields": "@body('Missing_fields')", "changed_fields": "@body('Changed_fields')", "unsupported_evidence": "@body('Unsupported_evidence')",
        "suspected_duplicate_count": "@length(body('Duplicate_records'))", "source_grounding_validated": False,
        "reason": "Exact decimal/date/normalization policy replay and tester review required; native checks are provisional.", "automatic_approval": False}, "Duplicate_records")
    item = {"item/" + f: "@outputs('Refined_values')?['" + f + "']" for f in FIELDS}
    item.update({"item/ProcessingStatus": "review_required", "item/RawJson": "@string(outputs('Raw_values'))",
        "item/RefinedJson": "@string(body('Parse_refined'))", "item/ValidationJson": "@string(outputs('Validation_summary'))", "item/DuplicateKey": "@outputs('Duplicate_key')"})
    refined["Save_register"] = update(item, "Validation_summary")
    refined["Flag_previous_duplicates"] = {"type": "Foreach", "foreach": "@body('Duplicate_records')", "runAfter": {"Save_register": ["Succeeded"]},
        "runtimeConfiguration": {"concurrency": {"repetitions": 1}}, "actions": {
            "Flag_previous": sharepoint("PatchItem", {"id": "@items('Flag_previous_duplicates')?['ID']", "item/ProcessingStatus": "review_required"})}}
    steps["Process_invoice"] = {"type": "Scope", "actions": process, "runAfter": {"Reserve_invoice": ["Succeeded"]}}
    steps["Record_failure"] = update({"item/ProcessingStatus": "blocked", "item/ValidationJson": '{"reason":"stage_failed_no_automatic_retry"}'})
    steps["Record_failure"]["runAfter"] = {"Process_invoice": ["Failed", "TimedOut"]}
    ready = {"type": "If", "expression": "@and(less(length(body('Existing_records')?['value']),parameters('MaximumInvoices')),equals(length(body('Already_seen')),0))",
        "actions": steps, "else": {"actions": {"Skip": action("Compose", "Already seen or lifetime invoice budget reached; no inference.")}}, "runAfter": {"Already_seen": ["Succeeded"]}}
    inner = {"Intake_key": action("Compose", "@concat(triggerBody()?['id'],'|',items('Each_attachment')?['id'])")}
    inner["Existing_records"] = sharepoint("GetItems", {"$top": 6}, "Intake_key")
    inner["Already_seen"] = action("Query", {"from": "@body('Existing_records')?['value']", "where": "@equals(item()?['IntakeKey'],outputs('Intake_key'))"}, "Existing_records")
    inner["Budget_and_replay_guard"] = ready
    loop = {"type": "Foreach", "foreach": "@body('PDF_attachments')", "actions": inner,
            "runtimeConfiguration": {"concurrency": {"repetitions": 1}}, "runAfter": {"PDF_attachments": ["Succeeded"]}}
    intake = {"type": "If", "expression": "@and(parameters('EnableInference'),greater(parameters('MaximumInvoices'),0),lessOrEquals(parameters('MaximumInvoices'),5),equals(triggerBody()?['from'],parameters('TestSender')),contains(coalesce(triggerBody()?['subject'],''),'[DF-SYNTHETIC]'))",
        "actions": {"PDF_attachments": action("Query", {"from": "@coalesce(triggerBody()?['attachments'],json('[]'))",
            "where": "@and(endsWith(toLower(item()?['name']),'.pdf'),equals(item()?['isInline'],false))"}), "Each_attachment": loop},
        "else": {"actions": {"Not_enabled": action("Compose", "No invoice processing authorized by this trigger/configuration.")}}, "runAfter": {"Initialize_DI": ["Succeeded"]}}
    definition = {"$schema": "https://schema.management.azure.com/providers/Microsoft.Logic/schemas/2016-06-01/workflowdefinition.json#",
        "contentVersion": "1.0.0.0", "parameters": parameters,
        "triggers": {"Synthetic_email": {"type": "OpenApiConnectionNotification", "splitOn": "@triggerOutputs()?['body/value']",
            "runtimeConfiguration": {"concurrency": {"runs": 1}, **deepcopy(SECURE)},
            "inputs": {"host": {"apiId": "/providers/Microsoft.PowerApps/apis/shared_office365", "connectionName": "shared_office365", "operationId": "OnNewEmailV3"},
                "parameters": {"folderPath": "@parameters('OutlookFolderId')", "from": "@parameters('TestSender')", "includeAttachments": False,
                    "fetchOnlyWithAttachment": True, "subjectFilter": "[DF-SYNTHETIC]"}}}},
        "actions": {"Initialize_DI": action("InitializeVariable", {"variables": [{"name": "DIResult", "type": "object", "value": {}}]}), "Authorized_intake": intake}, "outputs": {}}
    return {"properties": {"displayName": "DF Synthetic Invoice Pipeline", "state": "Stopped", "definition": definition,
        "connectionReferences": {name: {"id": "/providers/Microsoft.PowerApps/apis/" + name, "connectionName": "<existing-connection>", "source": "Embedded"}
            for name in ("shared_office365", "shared_onedriveforbusiness", "shared_sharepointonline")}}}


def main():
    folder = ROOT / "private" / "pipeline-build" / str(uuid.uuid4())
    folder.mkdir(parents=True)
    write_json(folder / "flow-definition.private.json", create_flow())
    write_json(folder / "register-schema.private.json", register_schema())
    write_json(folder / "build-report.private.json", {"status": "generated_not_deployed", "cloud_calls": 0,
        "flow_stopped": True, "inference_enabled": False, "maximum_invoices": 5, "automatic_retries": False,
        "native_validation_parity_verified": False, "import_package": False})
    print("Stopped flow draft generated:", folder.relative_to(ROOT).as_posix())
    print("Not deployed. Connector bindings, tenant import validation and policy replay are required.")


if __name__ == "__main__":
    main()
