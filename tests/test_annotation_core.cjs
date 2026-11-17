const { test } = require('node:test');
const assert = require('node:assert/strict');
const A = require('../review-tool/annotation-core.js');
test('workbook references preserve normalization without inventing human attestations', () => {
  const fields = Object.fromEntries(A.FIELDS.map(f => [f, { input: '', status: 'missing', format: 'auto' }]));
  fields.InvoiceTotal = { input: '119,00', status: 'present', format: 'de-DE' };
  const a = A.importedReference(fields, { kind: 'existing_workbook', sha256: 'a'.repeat(64) });
  assert.equal(a.fields.InvoiceTotal.normalized, '119'); assert.equal(a.reviewer_alias, '');
  assert.equal(a.document_checked, false); assert.equal(a.origin, 'imported_reference');
  A.verifyReference(a);
  assert.throws(() => A.verifyReference({ ...a, document_checked: true }));
  assert.throws(() => A.verifyReference({ ...a, source: {} }));
  assert.throws(() => A.importedReference(fields, { kind: 'existing_workbook', sha256: 'invalid' }));
});
test('common European and English amount formats normalize without losing input', () => {
  for (const input of ['1.234,56', '1,234.56', '1234,56', '1 234,56 EUR', '€ 1234.56', "1'234.56"]) {
    const r = A.normalize('InvoiceTotal', input); assert.equal(r.value, '1234.56', input); assert.equal(r.input, input);
  }
  assert.equal(A.normalize('InvoiceTotal', '(119,00)').value, '-119');
  assert.equal(A.normalize('TotalTax', '0,00').value, '0');
});
test('ambiguous numbers and dates require a format choice rather than guessing', () => {
  assert(A.normalize('InvoiceTotal', '1,234').error);
  assert.equal(A.normalize('InvoiceTotal', '1,234', 'de-DE').value, '1.234');
  assert.equal(A.normalize('InvoiceTotal', '1,234', 'en-US').value, '1234');
  assert(A.normalize('InvoiceDate', '03/04/2026').error);
  assert.equal(A.normalize('InvoiceDate', '03/04/2026', 'de-DE').value, '2026-04-03');
  assert.equal(A.normalize('InvoiceDate', '03/04/2026', 'en-US').value, '2026-03-04');
});
test('dates accept common numeric formats and reject impossible dates', () => {
  for (const v of ['20.10.2026', '20/10/2026', '2026-10-20']) assert.equal(A.normalize('InvoiceDate', v).value, '2026-10-20');
  assert(A.normalize('DueDate', '31.02.2026').error); assert(A.normalize('DueDate', '0000-01-01').error);
});
test('comparison distinguishes same, different, explicit absence and unknown', () => {
  assert.equal(A.compareField('InvoiceTotal', { status: 'present', input: '119,00', format: 'auto' }, '119.00').state, 'same');
  assert.equal(A.compareField('InvoiceTotal', { status: 'present', input: '119', format: 'auto' }, 120).state, 'different');
  assert.equal(A.compareField('InvoiceId', { status: 'missing', input: '' }, null).state, 'same');
  assert.equal(A.compareField('InvoiceId', { status: 'missing', input: '' }, 'DEMO').state, 'different');
  assert.equal(A.compareField('InvoiceId', { status: 'unreadable', input: '' }, null).state, 'not_comparable');
  assert.equal(A.compareField('InvoiceId', null, 'DEMO').state, 'not_annotated');
});
test('supplier whitespace/case are tolerated while identifier punctuation is preserved', () => {
  assert.equal(A.compareField('VendorName', { status: 'present', input: ' example  supplier ' }, 'EXAMPLE SUPPLIER').state, 'same');
  assert.equal(A.compareField('InvoiceId', { status: 'present', input: 'AB-123' }, 'AB123').state, 'different');
});
test('annotations require intentional statuses, reviewer and source attestation', () => {
  const fields = Object.fromEntries(A.FIELDS.map(f => [f, { status: 'missing', input: '', format: 'auto' }]));
  assert.throws(() => A.annotation(fields, '', true));
  assert.throws(() => A.annotation(fields, 'tester-A', false));
  const r = A.annotation(fields, 'tester-A', true); assert.equal(r.completeness, 'complete');
  assert.equal(r.fields.InvoiceId.normalized, null);
  fields.InvoiceId = { status: 'present', input: '', format: 'auto' }; assert.throws(() => A.annotation(fields, 'tester-A', true));
});
test('unknown values and inconsistent totals can be preserved without inventing answers', () => {
  const fields = Object.fromEntries(A.FIELDS.map(f => [f, { status: 'missing', input: '', format: 'auto' }]));
  fields.InvoiceId = { status: 'unreadable', input: '' };
  const r = A.annotation(fields, 'tester-A', true); assert.equal(r.completeness, 'needs_attention');
});
test('CSV export neutralizes spreadsheet formulas and keeps declared missing values', () => {
  assert.equal(A.csvCell('=1+1'), "'=1+1");
  assert.equal(A.csvCell('  =1+1'), "'  =1+1");
  assert.equal(A.csvCell('000123'), "'000123");
  assert.equal(A.csvCell('line,with,commas'), '"line,with,commas"');
});
