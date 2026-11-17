"""Build a private portable review kit from saved evidence; no cloud access."""
import argparse
import base64
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys
import uuid
import zipfile

from extract_invoice import ROOT, write_json
from validate_saved_results import load_record
from build_review_html import build as build_html

sys.path.insert(0, str(ROOT / "src"))
from invoice_validation import POLICY_VERSION, evaluate_records

APP_FILES = ("index.html",)


def build_package(manifest):
    entries = manifest.get("records")
    if manifest.get("synthetic_only") is not True or not isinstance(entries, list) or not 1 <= len(entries) <= 5000:
        raise ValueError("a synthetic-only manifest with 1-5000 entries is required")
    loaded, attachments = [], []
    for entry in entries:
        di = Path(entry["di_run"])
        refinement = Path(entry["refinement_run"])
        pdf = Path(entry["pdf_path"])
        record = load_record(entry["record_id"], di, refinement)
        raw_pdf = pdf.read_bytes()
        if not raw_pdf.startswith(b"%PDF-") or len(raw_pdf) > 20_000_000:
            raise ValueError("source must be a synthetic PDF smaller than 20 MB")
        digest = hashlib.sha256(raw_pdf).hexdigest()
        source_report = json.loads((di / "report.private.json").read_text(encoding="utf-8"))
        if digest != source_report.get("input_sha256"):
            raise ValueError("PDF does not match the original extraction input hash")
        source = json.loads((di / "response.private.json").read_text(encoding="utf-8"))
        fields = json.loads((refinement / "refined.private.json").read_text(encoding="utf-8"))
        loaded.append(record)
        attachments.append({"file_name": pdf.name, "source_text": source["analyzeResult"]["content"],
                            "pdf": {"base64": base64.b64encode(raw_pdf).decode("ascii"), "sha256": digest},
                            "evidence": {name: value.get("evidence") for name, value in fields.items()}})
    decisions = evaluate_records(loaded)
    records = []
    for record, attachment, decision in zip(loaded, attachments, decisions):
        # Explicit public/private boundary: no original paths, keys, resource metadata,
        # experiment expected values, or individual reviewer identities are copied.
        records.append({"record_id": record["record_id"], "raw": record["raw"], "refined": record["refined"],
                        "source_grounding_validated": record["source_grounding_validated"],
                        "review_reasons": decision["review_reasons"], **attachment})
    return {"schema_version": "invoice-review-package/1", "package_id": str(uuid.uuid4()),
            "created_utc": datetime.now(timezone.utc).isoformat(), "synthetic_only": True,
            "policy_version": POLICY_VERSION, "records": records}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    args = parser.parse_args()
    manifest = json.loads(args.manifest.read_text(encoding="utf-8-sig"))
    names = [Path(entry['pdf_path']).name for entry in manifest.get('records', [])]
    if len(set(names)) != len(names):
        raise ValueError('Annotation handoff needs distinct PDF filenames; split colliding names into separate batches.')
    package = build_package(manifest)
    build_html()
    folder = ROOT / "private" / "review-kits" / package["package_id"]
    folder.mkdir(parents=True)
    package_path = folder / "review-package.private.json"
    write_json(package_path, package)
    if package_path.stat().st_size > 100 * 1024 * 1024:
        raise ValueError("review package exceeds 100 MB; split manifest into smaller batches")
    instructions = (
        "INVOICE TESTER - ANNOTATION FIRST\n\n"
        "1. Extract this ZIP. Open Invoice Tester.html in a full desktop browser.\n"
        "2. Choose Add PDFs and select the PDF files in invoices/.\n"
        "3. Read each PDF, enter the seven values, or choose Not on invoice / Cannot read.\n"
        "4. Enter your tester alias, confirm you checked the PDF, then Save annotation & next.\n"
        "5. Use Save work before closing. Download truth table (CSV) or Export annotations (JSON) to return your references privately.\n"
        "6. Only AFTER annotation, obtain extraction-results.private.json from the owner.\n"
        "7. Open saved work, choose Compare Results, import results, and check Same/Different.\n\n"
        "The HTML is self-contained: no CSS/JavaScript companion files, account, upload or installation.\n"
        "Your original entries are preserved; common number/date formats are standardized separately.\n"
        "Ambiguous entries need a format choice. Never invent absent values.\n"
        "Keep all work, annotations and PDFs private. Nothing is automatically saved by the browser.\n"
        "Mobile file viewers may not execute HTML; use a full browser. No review is payment approval.\n"
    )
    # Keep model answers OUT of the first annotation handoff.
    write_json(folder / "extraction-results.private.json", {
        "schema_version": "invoice-extraction-results/1", "synthetic_only": True,
        "records": [{"file_name": record["file_name"], "pdf_sha256": record["pdf"]["sha256"],
                     "raw": record["raw"], "refined": record["refined"],
                     "review_reasons": record["review_reasons"]} for record in package["records"]],
    })
    archive = folder / "invoice-annotation-kit.private.zip"
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as kit:
        kit.write(ROOT / "review-tool" / "index.html", "Invoice Tester.html")
        for entry in manifest["records"]:
            pdf = Path(entry["pdf_path"])
            kit.write(pdf, 'invoices/' + pdf.name)
        kit.writestr("START-HERE.txt", instructions)
    digest = hashlib.sha256(package_path.read_bytes()).hexdigest()
    write_json(folder / "manifest.private.json", {"package_id": package["package_id"],
               "package_sha256": digest, "records": len(package["records"]),
               "archive_sha256": hashlib.sha256(archive.read_bytes()).hexdigest(),
               "contains_original_expected_values": False, "tester_decisions_created": 0,
               "annotation_kit_contains_model_results": False})
    print("Annotation kit ready:", archive.relative_to(ROOT).as_posix())
    print("Keep extraction-results.private.json separate until annotation is finished.")
    print("Invoices:", len(package["records"]), "Tester decisions created: 0")


if __name__ == "__main__":
    main()
