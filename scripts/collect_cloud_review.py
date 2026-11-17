"""Revalidate downloaded/synced cloud receipts and prepare a private review manifest.

No inference, Ground Truth, cloud writes or assumptions about successful intake.
Requires a private JSON list export and the dedicated OneDrive project folder.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import uuid

from extract_invoice import ROOT, Blocked, write_json
from refine_invoice import build_payload, validate_fields
from validate_saved_results import flatten
import sys
sys.path.insert(0, str(ROOT / "src"))
from invoice_validation import evaluate_records


def collect(export, source, destination):
    rows = export.get("value") if isinstance(export, dict) else export
    if not isinstance(rows, list) or not 1 <= len(rows) <= 5000:
        raise ValueError("expected a private register JSON export with 1-5000 rows")
    records, manifest, errors, identities = [], [], [], set()
    for row in rows:
        fields = row.get("fields", row)
        record_id = fields.get("RecordId", "")
        if not re.fullmatch(r"[a-fA-F0-9-]{36}", record_id) or record_id in identities:
            raise ValueError("unique record GUIDs required")
        identities.add(record_id)
        try:
            pdf_path = source / "01-Invoices" / (record_id + ".pdf")
            pdf = pdf_path.read_bytes()
            if not pdf.startswith(b"%PDF-") or len(pdf) > 20_000_000:
                raise ValueError("invalid PDF")
            di_path = source / "02-Evidence" / (record_id + ".di.private.json")
            llm_path = source / "02-Evidence" / (record_id + ".llm.private.json")
            di, completion = json.loads(di_path.read_text(encoding="utf-8-sig")), json.loads(llm_path.read_text(encoding="utf-8-sig"))
            if di.get("status") != "succeeded":
                raise Blocked("di_not_succeeded")
            choice = completion["choices"][0]
            if choice.get("finish_reason") != "stop" or choice["message"].get("refusal"):
                raise Blocked("llm_incomplete_or_refused")
            refined = json.loads(choice["message"]["content"])
            content = di["analyzeResult"]["content"]
            request_path = source / "02-Evidence" / (record_id + ".request.private.json")
            request = json.loads(request_path.read_text(encoding="utf-8-sig"))
            if request != build_payload(content, request["model"]):
                raise Blocked("saved_cloud_request_differs_from_source_only_builder")
            typed = validate_fields(refined, content)
            raw_values, refined_values = flatten(di), flatten(typed)
            # A list export cannot itself prove the input PDF bytes sent to DI.
            # The flow saves the same downloaded bytes, but a native run receipt
            # linking Get_PDF -> Store_PDF -> DI must still be inspected.
            record = {"record_id": record_id, "raw": raw_values, "refined": refined_values,
                      "source_grounding_validated": True, "input_sha256": hashlib.sha256(pdf).hexdigest()}
            folder = destination / record_id
            folder.mkdir()
            write_json(folder / "response.private.json", di)
            write_json(folder / "refined.private.json", refined)
            write_json(folder / "completion.private.json", completion)
            write_json(folder / "request.private.json", request)
            write_json(folder / "report.private.json", {"input_sha256": record["input_sha256"],
                "provenance": "synced_cloud_artifacts_revalidated", "connected_chain_verified": False,
                "original_filename": fields.get("OriginalFileName"), "flow_run_id": fields.get("RunId")})
            records.append(record)
            manifest.append({"record_id": record_id, "pdf_path": str(pdf_path.resolve()),
                             "di_run": str(folder.resolve()), "refinement_run": str(folder.resolve())})
        except (OSError, ValueError, KeyError, TypeError, IndexError, Blocked):
            errors.append({"record_id": record_id, "blocker": "missing_or_invalid_cloud_receipts"})
    decisions = evaluate_records(records) if records else []
    write_json(destination / "records.private.json", records)
    write_json(destination / "validation.private.json", decisions)
    # Keep source filenames as registered: the cloud stores PDFs under record IDs.
    # The UI results export below matches original filenames plus computed hashes.
    write_json(destination / "receipt-index.private.json", manifest)
    results = {"schema_version": "invoice-extraction-results/1", "synthetic_only": True, "records": []}
    for record, decision in zip(records, decisions):
        fields = next(row.get("fields", row) for row in rows if row.get("fields", row).get("RecordId") == record["record_id"])
        results["records"].append({"file_name": fields["OriginalFileName"], "pdf_sha256": record["input_sha256"],
            "raw": record["raw"], "refined": record["refined"], "review_reasons": decision["review_reasons"]})
    write_json(destination / "extraction-results.private.json", results)
    report = {"status": "revalidated" if records and not errors else "incomplete", "records": len(records),
              "errors": errors, "automatic_approvals": 0, "cloud_calls": 0, "end_to_end_proven": False,
              "saved_source_only_request_verified": bool(records),
              "note": "Saved payload matches source-only builder; native run receipts must separately link it and the exact PDF to the API calls."}
    write_json(destination / "report.private.json", report)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--register-export", type=Path, required=True)
    parser.add_argument("--project-folder", type=Path, required=True)
    parser.add_argument("--synthetic-only", action="store_true", required=True)
    args = parser.parse_args()
    destination = ROOT / "private" / "cloud-review" / str(uuid.uuid4())
    destination.mkdir(parents=True)
    try:
        report = collect(json.loads(args.register_export.read_text(encoding="utf-8-sig")), args.project_folder, destination)
    except (OSError, ValueError, KeyError, TypeError):
        report = {"status": "blocked", "blocker": "invalid_register_or_project_folder", "cloud_calls": 0}
        write_json(destination / "report.private.json", report)
    print("Cloud receipt replay:", report["status"])
    print("Private evidence:", destination.relative_to(ROOT).as_posix())
    return 0 if report["status"] == "revalidated" else 2


if __name__ == "__main__":
    raise SystemExit(main())
