/* UI smoke tests in a simulated DOM; real-browser/PDF verification is separate. */
const { test } = require('node:test');
const assert = require('node:assert/strict');
const vm = require('node:vm');
const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');
function environment() {
  const elements = new Map(), blobs = [];
  function element(tag, id) {
    const el = { tag, children: [], value: '', textContent: '', hidden: false, checked: false,
      classList: { add() {}, remove() {}, toggle() {} }, setAttribute() {}, addEventListener() {}, click() {},
      append(...items) { this.children.push(...items); }, replaceChildren(...items) { this.children = items; } };
    Object.defineProperty(el, 'id', { get() { return id; }, set(value) { id = value; elements.set(value, el); } });
    if (id) elements.set(id, el); return el;
  }
  const html = fs.readFileSync(path.join(__dirname, '../review-tool/index.html'), 'utf8');
  for (const m of html.matchAll(/id="([^"]+)"/g)) element('element', m[1]);
  elements.get('result-source').value = 'refined';
  const ctx = { document: { createElement: tag => element(tag), getElementById: id => { assert(elements.has(id), 'Missing HTML ID: ' + id); return elements.get(id); } },
    crypto: crypto.webcrypto, TextDecoder, Blob, atob, btoa, confirm: () => true, addEventListener() {},
    URL: { createObjectURL: blob => { blobs.push(blob); return 'blob:example-' + blobs.length; }, revokeObjectURL() {} }, setTimeout: () => 0, console };
  ctx.window = ctx; vm.createContext(ctx);
  for (const m of html.matchAll(/<script>([\s\S]*?)<\/script>/g)) vm.runInContext(m[1], ctx);
  return { elements, blobs, app: ctx.InvoiceTesterApp };
}
function pdf(name = 'example.pdf') { const blob = new Blob(['%PDF-demo']); blob.name = name; return blob; }
test('ready review opens comparison with imported references and no invented review', async () => {
  const env = environment(); await env.app.addPDFs([pdf()]); fill(env); await env.app.importResults(results()); env.app.saveWork();
  const work = JSON.parse(await env.blobs[env.blobs.length - 1].text());
  const A = require('../review-tool/annotation-core.js'), r = work.records[0];
  r.annotation = { ...A.importedReference(r.annotation.fields, { kind: 'existing_workbook', sha256: 'a'.repeat(64) }), annotation_id: 'imported-example' };
  r.annotation_history = [r.annotation]; work.preferred_mode = 'comparison';
  const other = environment(); await other.app.openWork(new Blob([JSON.stringify(work)]));
  assert.equal(other.elements.get('comparison-panel').hidden, false);
  assert(other.elements.get('comparison-summary').textContent.includes('Existing workbook reference'));
  assert(other.elements.get('comparison-summary').textContent.includes('7 same'));
  other.app.saveWork(); const saved = JSON.parse(await other.blobs[other.blobs.length - 1].text());
  assert.equal(saved.records[0].reviews.length, 0); assert.equal(saved.records[0].annotation.document_checked, false);
});
const values = () => ({ VendorName: 'Example Supplier', InvoiceId: 'DEMO-123', InvoiceDate: '01.01.2026', DueDate: '31.01.2026', SubTotal: '100,00', TotalTax: '19,00', InvoiceTotal: '119,00' });
function fill(env, missing = false) {
  for (const [f, v] of Object.entries(values())) env.elements.get('input-' + f).value = v;
  if (missing) { env.elements.get('input-InvoiceId').value = ''; env.elements.get('status-InvoiceId').value = 'missing'; }
  env.elements.get('tester').value = 'tester-A'; env.elements.get('annotation-attestation').checked = true;
  env.app.saveAnnotation();
}
function results(missing = false, wrongHash = false) {
  const canonical = { ...values(), InvoiceDate: '2026-01-01', DueDate: '2026-01-31', SubTotal: '100.00', TotalTax: '19.00', InvoiceTotal: '119.00' };
  if (missing) canonical.InvoiceId = null;
  return new Blob([JSON.stringify({ schema_version: 'invoice-extraction-results/1', synthetic_only: true, records: [{ file_name: 'example.pdf', pdf_sha256: wrongHash ? 'a'.repeat(64) : crypto.createHash('sha256').update('%PDF-demo').digest('hex'), raw: { ...canonical, VendorName: 'Example heading' }, refined: canonical }] })]);
}
test('standalone HTML embeds CSS/scripts and every CSP hash matches exactly', () => {
  const html = fs.readFileSync(path.join(__dirname, '../review-tool/index.html'), 'utf8');
  assert(!/<script[^>]+src=|<link[^>]+stylesheet/.test(html));
  const blocks = [...html.matchAll(/<(?:style|script)>([\s\S]*?)<\/(?:style|script)>/g)]; assert.equal(blocks.length, 4);
  for (const m of blocks) assert(html.includes('sha256-' + crypto.createHash('sha256').update(m[1]).digest('base64')));
});
test('direct PDF import renders a viewer and blank annotations, not model answers', async () => {
  const env = environment(); await env.app.addPDFs([pdf()]);
  assert.equal(env.elements.get('input-VendorName').value, '');
  assert(env.elements.get('pdf-viewer').src.startsWith('blob:'));
  assert.equal(env.elements.get('annotation-fields').children.length, 7);
  assert.equal(env.app.truthExport().records.length, 0);
});
test('result import is blocked before human annotations exist', async () => {
  const env = environment(); await env.app.addPDFs([pdf()]); await assert.rejects(env.app.importResults(results()));
  assert.equal(env.app.truthExport().records.length, 0);
});
test('annotation preserves raw input, standardizes values, and compares all seven', async () => {
  const env = environment(); await env.app.addPDFs([pdf()]); fill(env);
  const a = env.app.truthExport().records[0].annotation;
  assert.equal(a.fields.InvoiceTotal.input, '119,00'); assert.equal(a.fields.InvoiceTotal.normalized, '119'); assert.equal(a.model_results_exposed, false);
  await env.app.importResults(results()); assert.equal(env.elements.get('comparison-summary').textContent, '7 same · 0 different');
  assert.equal(env.app.truthExport().records[0].annotation.fields.InvoiceTotal.input, '119,00');
});
test('explicit missing values can match extraction but remain incomplete for workflow', async () => {
  const env = environment(); await env.app.addPDFs([pdf()]); fill(env, true); await env.app.importResults(results(true));
  assert.equal(env.elements.get('comparison-summary').textContent, '7 same · 0 different');
  assert(env.elements.get('comparison-flags').textContent.includes('mandatory-field completeness'));
});
test('wrong document hashes are not compared', async () => {
  const env = environment(); await env.app.addPDFs([pdf()]); fill(env); await assert.rejects(env.app.importResults(results(false, true)));
});
test('edits after extraction exposure preserve the earlier annotation revision', async () => {
  const env = environment(); await env.app.addPDFs([pdf()]); fill(env); await env.app.importResults(results());
  env.app.switchMode('annotation'); env.elements.get('annotation-attestation').checked = true; env.app.saveAnnotation();
  const record = env.app.truthExport().records[0]; assert.equal(record.annotation_history.length, 2);
  assert.equal(record.annotation_history[0].model_results_exposed, false); assert.equal(record.annotation_history[1].model_results_exposed, true);
});
test('work can be exported and reopened with PDF, annotation and comparison intact', async () => {
  const env = environment(); await env.app.addPDFs([pdf()]); fill(env); await env.app.importResults(results()); env.app.saveWork();
  const work = env.blobs[env.blobs.length - 1], other = environment(); await other.app.openWork(work);
  assert.equal(other.app.truthExport().records.length, 1); other.app.switchMode('comparison');
  assert.equal(other.elements.get('comparison-summary').textContent, '7 same · 0 different');
});
test('1,000 direct-import documents keep one seven-field form and searchable picker', async () => {
  const env = environment(); await env.app.addPDFs(Array.from({ length: 1000 }, (_, i) => pdf('example-' + i + '.pdf')));
  assert.equal(env.elements.get('invoice-select').children.length, 1000); assert.equal(env.elements.get('annotation-fields').children.length, 7);
});
test('review requires its own alias and attestation; saved comparison points to snapshots', async () => {
  const env = environment(); await env.app.addPDFs([pdf()]); fill(env); await env.app.importResults(results());
  assert.throws(() => env.app.saveReview()); env.elements.get('comparison-attestation').checked = true;
  assert.throws(() => env.app.saveReview()); env.elements.get('review-tester').value = 'tester-B'; env.app.saveReview();
  env.app.saveWork(); const work = JSON.parse(await env.blobs[env.blobs.length - 1].text());
  const r = work.records[0]; assert.equal(r.reviews.length, 1); assert.equal(r.reviews[0].reviewer_alias, 'tester-B');
  assert.equal(r.reviews[0].annotation_id, r.annotation.annotation_id); assert.equal(r.reviews[0].extraction_import_id, r.extraction.import_id);
  assert.equal(r.reviews[0].automatic_approval, false);
});
test('reference JSON can be restored alongside the original PDFs without full work file', async () => {
  const first = environment(); await first.app.addPDFs([pdf()]); fill(first);
  const reference = new Blob([JSON.stringify(first.app.truthExport())]);
  const other = environment(); await other.app.addPDFs([pdf()]); await other.app.openWork(reference);
  await other.app.importResults(results()); assert.equal(other.elements.get('comparison-summary').textContent, '7 same · 0 different');
});
test('matching absence still needs a follow-up note and never becomes automatic approval', async () => {
  const env = environment(); await env.app.addPDFs([pdf()]); fill(env, true); await env.app.importResults(results(true));
  env.elements.get('review-tester').value = 'tester-B'; env.elements.get('comparison-attestation').checked = true;
  assert.throws(() => env.app.saveReview()); env.elements.get('review-note').value = 'Request missing invoice number.'; env.app.saveReview();
  env.app.saveWork(); const work = JSON.parse(await env.blobs[env.blobs.length - 1].text());
  assert.equal(work.records[0].reviews[0].requires_follow_up, true); assert.equal(work.records[0].reviews[0].automatic_approval, false);
});
test('owner verifier checks returned example work against original PDF and snapshots', async () => {
  const env = environment(); await env.app.addPDFs([pdf()]); fill(env); await env.app.importResults(results());
  env.elements.get('review-tester').value = 'tester-B'; env.elements.get('comparison-attestation').checked = true; env.app.saveReview(); env.app.saveWork();
  const root = path.join(__dirname, '..', 'private', 'test-temp'); fs.mkdirSync(root, { recursive: true });
  const folder = fs.mkdtempSync(path.join(root, 'annotation-owner-')); fs.writeFileSync(path.join(folder, 'example.pdf'), '%PDF-demo');
  fs.writeFileSync(path.join(folder, 'work.json'), await env.blobs[env.blobs.length - 1].text());
  fs.writeFileSync(path.join(folder, 'sources.json'), JSON.stringify({ synthetic_only: true, records: [{ pdf_path: path.join(folder, 'example.pdf') }] }));
  const { spawnSync } = require('node:child_process');
  const run = spawnSync(process.execPath, [path.join(__dirname, '../scripts/check_annotation_work.cjs'), '--input', path.join(folder, 'work.json'), '--manifest', path.join(folder, 'sources.json'), '--test-fixture'], { encoding: 'utf8' });
  assert.equal(run.status, 0, run.stderr); assert(run.stdout.includes('Human annotations: 1 Imported references: 0 Reviews: 1'));
});
