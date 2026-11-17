"""Package existing synthetic references and saved extractions for private review.

No cloud calls. The workbook is evaluation-only and never model input.
Requires Python and an already installed Node.js for shared normalization.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess
import uuid
import zipfile

from build_review_html import build as build_html
from build_review_kit import build_package
from extract_invoice import ROOT, ground_truth, write_json


def build_workspace(manifest, workbook):
    package = build_package(manifest)
    source = {"kind": "existing_workbook", "sha256": hashlib.sha256(workbook.read_bytes()).hexdigest()}
    records = []
    for entry, record in zip(manifest["records"], package["records"]):
        filename, expected = ground_truth(workbook, entry["record_id"])
        if filename != record["file_name"]:
            raise ValueError("Workbook filename does not match extraction input")
        fields = {}
        for field, value in expected.items():
            absent = field == "InvoiceId" and value.strip().upper() == "NICHT VORHANDEN"
            fields[field] = {"input": value, "status": "missing" if absent else "present", "format": "en-US"}
        # Constant code; data travels through stdin, never through shell interpolation.
        program = "const A=require('./review-tool/annotation-core.js');let s='';process.stdin.on('data',x=>s+=x);process.stdin.on('end',()=>{const d=JSON.parse(s);console.log(JSON.stringify(A.importedReference(d.fields,d.source)));});"
        result = subprocess.run(["node", "-e", program], input=json.dumps({"fields": fields, "source": source}),
                                cwd=ROOT, text=True, encoding="utf-8", capture_output=True, check=True)
        reference = json.loads(result.stdout)
        reference["annotation_id"] = str(uuid.uuid4())
        extraction = {"import_id": str(uuid.uuid4()), "raw": record["raw"], "refined": record["refined"],
                      "review_reasons": record["review_reasons"], "imported_utc": datetime.now(timezone.utc).isoformat()}
        records.append({"document_id": str(uuid.uuid4()), "file_name": filename,
                        "pdf_sha256": record["pdf"]["sha256"], "pdf_base64": record["pdf"]["base64"],
                        "annotation": reference, "annotation_history": [reference], "reviews": [],
                        "extraction": extraction, "extraction_history": [extraction], "model_exposed": True})
    return {"schema_version": "invoice-tester-workspace/2", "normalization_version": "1",
            "synthetic_only": True, "preferred_mode": "comparison",
            "saved_utc": datetime.now(timezone.utc).isoformat(), "records": records}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--workbook", type=Path, required=True)
    args = parser.parse_args()
    manifest = json.loads(args.manifest.read_text(encoding="utf-8-sig"))
    workspace = build_workspace(manifest, args.workbook)
    build_html()
    folder = ROOT / "private" / "review-kits" / str(uuid.uuid4())
    folder.mkdir(parents=True)
    work = folder / "READY-TO-REVIEW.private.json"
    write_json(work, workspace)
    archive = folder / "invoice-review-ready.private.zip"
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as kit:
        kit.write(ROOT / "review-tool/index.html", "Invoice Tester.html")
        kit.write(work, work.name)
        kit.write(ROOT / "docs/TESTER_GUIDE.md", "START-HERE.md")
        kit.writestr("START-HERE.txt", "Extract this ZIP. Open Invoice Tester.html in a full desktop browser.\nChoose Open saved work, then READY-TO-REVIEW.private.json.\nThe PDFs, existing workbook references and both extraction versions are already included.\nRead START-HERE.md. Save work and return the downloaded JSON privately.\nDo not publish this data-containing ZIP to a public repository.\n")
    # Public-safe distribution has no invoice data or reference answers.
    public_archive = folder / "invoice-tester-app.public.zip"
    with zipfile.ZipFile(public_archive, "w", compression=zipfile.ZIP_DEFLATED) as kit:
        kit.write(ROOT / "review-tool/index.html", "Invoice Tester.html")
        kit.write(ROOT / "docs/TESTER_GUIDE.md", "START-HERE.md")
    write_json(folder / "manifest.private.json", {
        "records": len(workspace["records"]), "imported_references": len(workspace["records"]),
        "new_human_annotations": 0, "tester_reviews": 0, "cloud_calls": 0,
        "workbook_sha256": hashlib.sha256(args.workbook.read_bytes()).hexdigest(),
        "archive_sha256": hashlib.sha256(archive.read_bytes()).hexdigest(),
        "public_archive_sha256": hashlib.sha256(public_archive.read_bytes()).hexdigest()})
    print("Private ready-to-review kit:", archive.relative_to(ROOT).as_posix())
    print("Public app-only kit:", public_archive.relative_to(ROOT).as_posix())


if __name__ == "__main__":
    main()
