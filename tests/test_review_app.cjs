/* DOM smoke tests in Node, not a substitute for real-browser/device verification. */
const { test } = require('node:test');
const assert = require('node:assert/strict');
const vm = require('node:vm');
const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');
const R = require('../review-tool/review-core.js');
function environment() {
  const elements = new Map();
  function element(tag, id) {
    const el = { tag, children: [], value: '', textContent: '', hidden: false, checked: false,
      classList: { add() {}, remove() {}, toggle() {} }, setAttribute() {}, addEventListener() {}, click() {},
      append(...children) { this.children.push(...children); }, replaceChildren(...children) { this.children = children; } };
    Object.defineProperty(el, 'id', { get() { return id; }, set(value) { id = value; elements.set(value, el); } });
    if (id) elements.set(id, el); return el;
  }
  const html = fs.readFileSync(path.join(__dirname, '../review-tool/index.html'), 'utf8');
  for (const m of html.matchAll(/id="([^"]+)"/g)) element('element', m[1]);
  elements.get('filter').value = 'all';
  const document = { createElement: tag => element(tag), querySelector: () => element('label'), getElementById: id => { assert(elements.has(id), 'Missing actual HTML ID: ' + id); return elements.get(id); } };
  const window = { InvoiceReview: R, crypto: crypto.webcrypto, confirm: () => true, addEventListener() {} };
  const context = { window, document, crypto: crypto.webcrypto, TextDecoder, Blob, atob,
    URL: { createObjectURL: () => 'blob:offline-example', revokeObjectURL() {} }, setTimeout: () => 0, console };
  vm.runInNewContext(fs.readFileSync(path.join(__dirname, '../review-tool/app.js'), 'utf8'), context);
  return { elements, app: window.InvoiceReviewApp };
}
function file() {
  const values = { VendorName: '<example text>', InvoiceId: 'DEMO-123', InvoiceDate: '2026-01-01', DueDate: '2026-01-31', SubTotal: '100', TotalTax: '19', InvoiceTotal: '119' };
  const pdf = Buffer.from('%PDF-demo');
  const pkg = { schema_version: 'invoice-review-package/1', package_id: 'example-package', synthetic_only: true,
    records: [{ record_id: 'example-1', raw: values, refined: values, source_grounding_validated: true,
      source_text: 'Example source', review_reasons: [], evidence: {},
      pdf: { base64: pdf.toString('base64'), sha256: crypto.createHash('sha256').update(pdf).digest('hex') } }] };
  return new Blob([JSON.stringify(pkg)]);
}
test('app opens a hashed package, renders text safely, and records an attested decision', async () => {
  const env = environment(); await env.app.openPackage(file());
  assert.equal(env.elements.get('total').textContent, 1);
  assert.equal(env.elements.get('supplier').textContent, '<example text>');
  assert.equal(env.elements.get('field-rows').children.length, 7);
  env.elements.get('reviewer').value = 'tester-A'; env.elements.get('notes').value = 'Checked the original source.';
  env.elements.get('attest').checked = true; env.app.saveDecision();
  assert.equal(env.elements.get('done').textContent, 1);
  assert.equal(env.elements.get('history').children.length, 1);
});
test('app refuses an unattested decision and keeps progress unchanged', async () => {
  const env = environment(); await env.app.openPackage(file());
  env.elements.get('reviewer').value = 'tester-A'; env.elements.get('notes').value = 'Checked source.';
  assert.throws(() => env.app.saveDecision()); assert.equal(env.elements.get('done').textContent, 0);
});
test('app refuses a checkpoint for a different package', async () => {
  const env = environment(); await env.app.openPackage(file());
  await assert.rejects(env.app.importDecisions(new Blob([JSON.stringify({ schema_version: 'invoice-review-decisions/1', package_id: 'other-package', events: [] })])));
});
