const { test } = require('node:test');
const assert = require('node:assert/strict');
const R = require('../review-tool/review-core.js');
const values = () => ({ VendorName: 'Example Supplier', InvoiceId: 'DEMO-123', InvoiceDate: '2026-01-01', DueDate: '2026-01-31', SubTotal: '100', TotalTax: '19', InvoiceTotal: '119' });
const record = id => ({ record_id: id, raw: values(), refined: values(), source_text: 'Example source', source_grounding_validated: true, review_reasons: [], pdf: { base64: 'JVBERi1kZW1v', sha256: 'a'.repeat(64) } });
const pkg = () => ({ schema_version: 'invoice-review-package/1', synthetic_only: true, package_id: 'example-package', records: [record('example-1')] });
const event = (id = 'event-a', prev = null) => ({ event_id: id, record_id: 'example-1', action: 'confirm', reviewer_alias: 'tester-A', timestamp_utc: '2026-01-01T12:00:00Z', document_checked: true, notes: 'Checked original document.', values: values(), previous_event_id: prev });
const checkpoint = events => ({ schema_version: 'invoice-review-decisions/1', package_id: 'example-package', package_sha256: 'digest', events });

test('package supports 1,000 invoices with only 25 visible at a time', () => {
  const p = pkg(); p.records = Array.from({ length: 1000 }, (_, i) => record('example-' + i));
  R.validatePackage(p);
  const page = R.page(p.records, '', 'all', new Map(), 0);
  assert.equal(page.rows.length, 25); assert.equal(page.pages, 40);
  assert.equal(R.page(p.records, 'example-999', 'all', new Map(), 0).count, 1);
});
test('package rejects duplicate IDs and distributed answer keys', () => {
  const p = pkg(); p.records.push(record('example-1')); assert.throws(() => R.validatePackage(p));
  const q = pkg(); q.records[0].expected = {}; assert.throws(() => R.validatePackage(q));
});
test('confirm requires all seven fields, source attestation and reviewer identity', () => {
  for (const field of R.FIELDS) { const e = event(); e.values[field] = ''; assert.throws(() => R.validateEvent(e, record('example-1'))); }
  const e = event(); e.document_checked = false; assert.throws(() => R.validateEvent(e, record('example-1')));
  const f = event(); f.reviewer_alias = ''; assert.throws(() => R.validateEvent(f, record('example-1')));
});
test('exact decimal arithmetic rejects inconsistent totals and invalid dates', () => {
  const v = values(); v.InvoiceTotal = '120'; assert(R.valuesErrors(v).length);
  const x = values(); x.DueDate = '2026-02-30'; assert(R.valuesErrors(x).length);
  const z = values(); z.DueDate = '0000-01-01'; assert(R.valuesErrors(z).length);
  const y = values(); y.SubTotal = '0.1'; y.TotalTax = '0.2'; y.InvoiceTotal = '0.3'; assert.deepEqual(R.valuesErrors(y), []);
});
test('hold permits a genuine missing number but confirm never invents it', () => {
  const r = record('example-1'); r.refined.InvoiceId = null;
  const e = event(); e.action = 'hold'; e.values.InvoiceId = ''; assert.doesNotThrow(() => R.validateEvent(e, r));
  e.action = 'confirm'; assert.throws(() => R.validateEvent(e, r));
});
test('corrections require a separate decision and preserve original values', () => {
  const r = record('example-1'); const e = event(); e.values.VendorName = 'Another Example';
  assert.throws(() => R.validateEvent(e, r)); e.action = 'correct'; R.validateEvent(e, r);
  assert.equal(r.refined.VendorName, 'Example Supplier');
});
test('duplicate flags cannot be silently confirmed as ordinary values', () => {
  const r = record('example-1'); r.review_reasons.push({ code: 'suspected_duplicate' });
  assert.throws(() => R.validateEvent(event(), r));
  const e = event(); e.action = 'duplicate'; R.validateEvent(e, r);
});
test('checkpoint is bound to exact package and histories preserve revisions', () => {
  const p = pkg(); const a = event(), b = event('event-b', a.event_id);
  const h = R.validateCheckpoint(checkpoint([a, b]), p, 'digest'); assert.equal(h.get('example-1').event_id, 'event-b');
  assert.throws(() => R.validateCheckpoint(checkpoint([a]), p, 'different-digest'));
  assert.throws(() => R.validateCheckpoint(checkpoint([b]), p, 'digest'));
});
test('checkpoint imports reject concurrent same-invoice edits instead of overwriting', () => {
  assert.throws(() => R.mergeCheckpoints(checkpoint([event()]), checkpoint([event('event-b')]), pkg(), 'digest'));
});
test('merging an identical checkpoint is idempotent', () => {
  const c = checkpoint([event()]); assert.equal(R.mergeCheckpoints(c, c, pkg(), 'digest').events.length, 1);
});
