/* Owner-side format/provenance check. No cloud calls; no model input generation. */
const fs = require('node:fs'), path = require('node:path'), crypto = require('node:crypto');
const A = require('../review-tool/annotation-core.js');
function assert(ok, message) { if (!ok) throw new Error(message); }
function verifyAnnotation(a) {
  assert(a && typeof a.timestamp_utc === 'string' && Number.isFinite(Date.parse(a.timestamp_utc)), 'Invalid annotation timestamp.');
  const recomputed = A.verifyReference(a);
  for (const field of A.FIELDS) {
    assert(recomputed.fields[field].normalized === a.fields[field].normalized && recomputed.fields[field].error === a.fields[field].error, 'Stored normalization differs from preserved input; do not silently replace it.');
  }
}
function main() {
  const args = process.argv.slice(2), get = flag => args[args.indexOf(flag) + 1];
  assert(args.includes('--input') && args.includes('--manifest'), 'Use --input <private work/annotation JSON> --manifest <private source manifest>.');
  const bytes = fs.readFileSync(get('--input')); assert(bytes.length <= 150 * 1024 * 1024, 'Input exceeds 150 MB.');
  const data = JSON.parse(bytes), manifest = JSON.parse(fs.readFileSync(get('--manifest'), 'utf8'));
  assert(data.synthetic_only === true && manifest.synthetic_only === true, 'Synthetic-only input/manifest required.');
  assert(['invoice-ground-truth/1', 'invoice-tester-workspace/2'].includes(data.schema_version), 'Unsupported annotation/work format.');
  assert(data.normalization_version === '1' && Array.isArray(data.records) && data.records.length <= 5000, 'Unsupported normalization version or record count.');
  const known = manifest.records.map(r => { const pdf = fs.readFileSync(r.pdf_path); return { name: path.basename(r.pdf_path), hash: crypto.createHash('sha256').update(pdf).digest('hex') }; });
  let annotations = 0, importedReferences = 0, reviews = 0; const identities = new Set();
  for (const record of data.records) {
    assert(known.some(k => k.name === record.file_name && k.hash === record.pdf_sha256), 'Returned annotation does not match an original source PDF.');
    const key = record.pdf_sha256 + '|' + record.file_name; assert(!identities.has(key), 'Duplicate source identity.'); identities.add(key);
    if (record.pdf_base64) assert(crypto.createHash('sha256').update(Buffer.from(record.pdf_base64, 'base64')).digest('hex') === record.pdf_sha256, 'Embedded PDF hash mismatch.');
    const history = record.annotation_history || []; for (const a of history) verifyAnnotation(a);
    if (record.annotation) { verifyAnnotation(record.annotation); if (record.annotation.origin === 'imported_reference') importedReferences++; else annotations++; }
    for (const review of record.reviews || []) {
      assert(review.automatic_approval === false && review.document_checked === true && /^[A-Za-z0-9 _.-]{2,40}$/.test(review.reviewer_alias), 'Invalid review attestation.');
      const reference = history.find(a => a.annotation_id && a.annotation_id === review.annotation_id);
      const extraction = (record.extraction_history || []).find(e => e.import_id === review.extraction_import_id);
      assert(reference && extraction && ['raw', 'refined'].includes(review.source), 'Review references unavailable evidence snapshots.');
      for (const f of A.FIELDS) assert(JSON.stringify(A.compareField(f, reference.fields[f], extraction[review.source][f])) === JSON.stringify(review.comparison[f]), 'Stored comparison does not match its snapshots.');
      reviews++;
    }
  }
  const folder = path.join(__dirname, '..', 'private', args.includes('--test-fixture') ? 'test-temp/annotation-checks' : 'annotation-results', crypto.randomUUID()); fs.mkdirSync(folder, { recursive: true });
  fs.writeFileSync(path.join(folder, 'returned-work.private.json'), bytes);
  fs.writeFileSync(path.join(folder, 'verification.private.json'), JSON.stringify({ status: 'format_and_source_hashes_verified', records: data.records.length, annotations, imported_references: importedReferences, reviews, cloud_calls: 0, automatic_approvals: 0, note: 'Aliases/timestamps/source attestations are self-reported. This does not authenticate identity or prove correctness of human reference values.' }, null, 2) + '\n');
  console.log('Private work verified. Human annotations:', annotations, 'Imported references:', importedReferences, 'Reviews:', reviews);
  console.log('Private evidence:', path.relative(path.join(__dirname, '..'), folder));
}
try { main(); } catch (e) { console.error('Work not accepted:', e.message); process.exitCode = 2; }
