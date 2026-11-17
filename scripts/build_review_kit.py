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

sys.path.insert(0, str(ROOT / "src"))
from invoice_validation import POLICY_VERSION, evaluate_records

APP_FILES = ("index.html", "styles.css", "review-core.js", "app.js")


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
    package = build_package(manifest)
    folder = ROOT / "private" / "review-kits" / package["package_id"]
    folder.mkdir(parents=True)
    package_path = folder / "review-package.private.json"
    write_json(package_path, package)
    if package_path.stat().st_size > 100 * 1024 * 1024:
        raise ValueError("review package exceeds 100 MB; split manifest into smaller batches")
    instructions = (
        "PRIVATE SYNTHETIC-INVOICE REVIEW KIT\n\n"
        "1. Extract this ZIP into a private folder.\n"
        "2. Open index.html in a current desktop browser.\n"
        "3. Choose Open review package and select review-package.private.json.\n"
        "4. Enter a tester alias, inspect each PDF, and record real decisions.\n"
        "5. Download checkpoints regularly and before closing. Browser reload loses unexported work.\n"
        "6. Return the decision JSON privately to the project owner. Do not upload the kit or decisions to public GitHub.\n\n"
        "No account, network or installation is needed. Mobile browsers vary: PDF preview may open separately.\n"
        "This is offline, single-device review with checkpoint exchange, not a shared live database.\n"
        "Never invent absent fields. Hold incomplete invoices. Duplicate clearing requires a reconciled package.\n"
        "Reviewer aliases/timestamps are self-reported, not verified signatures. No review is a payment approval.\n"
    )
    archive = folder / "invoice-review-kit.private.zip"
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as kit:
        for name in APP_FILES:
            kit.write(ROOT / "review-tool" / name, name)
        kit.write(package_path, package_path.name)
        kit.writestr("START-HERE.txt", instructions)
    digest = hashlib.sha256(package_path.read_bytes()).hexdigest()
    write_json(folder / "manifest.private.json", {"package_id": package["package_id"],
               "package_sha256": digest, "records": len(package["records"]),
               "archive_sha256": hashlib.sha256(archive.read_bytes()).hexdigest(),
               "contains_original_expected_values": False, "tester_decisions_created": 0})
    print("Review kit ready:", archive.relative_to(ROOT).as_posix())
    print("Invoices:", len(package["records"]), "Tester decisions created: 0")


if __name__ == "__main__":
    main()
