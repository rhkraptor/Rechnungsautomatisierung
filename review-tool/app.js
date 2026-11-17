/* Browser-only UI. Private packages never leave this device. */
(function () {
  'use strict';
  const R = window.InvoiceReview;
  const $ = id => document.getElementById(id);
  const LABELS = { VendorName: 'Supplier', InvoiceId: 'Invoice number', InvoiceDate: 'Invoice date', DueDate: 'Due date', SubTotal: 'Net', TotalTax: 'VAT', InvoiceTotal: 'Gross' };
  let pkg = null, digest = '', checkpoint = null, history = new Map(), selected = null, pageIndex = 0, pdfUrl = null, dirty = false, draft = false;
  function notice(message, error = false) { $('notice').textContent = message; $('notice').classList.toggle('error', error); }
  const node = (tag, value, className) => { const el = document.createElement(tag); if (value != null) el.textContent = value; if (className) el.className = className; return el; };
  const fields = () => Object.fromEntries(R.FIELDS.map(f => [f, $('value-' + f).value.trim()]));
  async function hash(bytes) { if (!window.crypto?.subtle) throw new Error('This browser cannot verify package hashes. Use a current Chrome, Edge, Firefox or Safari browser.'); return [...new Uint8Array(await crypto.subtle.digest('SHA-256', bytes))].map(v => v.toString(16).padStart(2, '0')).join(''); }
  function decode(base64) { const raw = atob(base64), bytes = new Uint8Array(raw.length); for (let i = 0; i < raw.length; i++) bytes[i] = raw.charCodeAt(i); return bytes; }
  function refreshStats() {
    history = R.validateCheckpoint(checkpoint, pkg, digest);
    const done = pkg.records.filter(r => ['Values confirmed', 'Values corrected', 'Duplicate confirmed'].includes(R.state(r, history))).length;
    $('total').textContent = pkg.records.length; $('done').textContent = done; $('pending').textContent = pkg.records.length - done;
    $('progress').max = pkg.records.length; $('progress').value = done;
    $('package-label').textContent = 'Package · ' + pkg.package_id.slice(0, 20);
    $('export').disabled = false;
  }
  function leaveDraft() { return !draft || window.confirm('Discard unrecorded field/note edits on this invoice? Recorded decisions remain in memory until you export them.'); }
  function renderQueue() {
    if (!pkg) return;
    const result = R.page(pkg.records, $('search').value, $('filter').value, history, pageIndex);
    pageIndex = result.index; $('queue-count').textContent = result.count + ' results'; $('page').textContent = (pageIndex + 1) + ' / ' + result.pages;
    $('prev').disabled = !pageIndex; $('next').disabled = pageIndex >= result.pages - 1;
    $('queue-list').replaceChildren();
    for (const r of result.rows) {
      const button = node('button', null, 'queue-item' + (selected?.record_id === r.record_id ? ' selected' : ''));
      button.append(node('span', r.record_id, 'id'), node('strong', R.text(r.refined.VendorName) || 'Supplier missing'), node('small', (R.text(r.refined.InvoiceId) || 'Invoice number missing') + ' · ' + R.state(r, history)));
      button.addEventListener('click', () => { if (leaveDraft()) select(r); });
      $('queue-list').append(button);
    }
    if (!result.rows.length) $('queue-list').append(node('p', 'No invoices match this search.', 'empty'));
  }
  function renderHistory() {
    const events = checkpoint.events.filter(e => e.record_id === selected.record_id);
    $('history-count').textContent = 'Review history (' + events.length + ')'; $('history').replaceChildren();
    for (const e of [...events].reverse()) $('history').append(node('li', `${e.timestamp_utc} · ${e.reviewer_alias} · ${e.action}\n${e.notes}`));
  }
  function select(r) {
    selected = r; draft = false;
    $('detail').hidden = false; $('welcome').hidden = true;
    $('record-id').textContent = r.record_id; $('supplier').textContent = R.text(r.refined.VendorName) || 'Supplier missing';
    $('record-state').textContent = (r.file_name || 'Source document') + ' · ' + R.state(r, history);
    $('flags').replaceChildren();
    for (const reason of r.review_reasons) $('flags').append(node('span', reason.code.replace(/_/g, ' ') + (reason.field ? ' · ' + (LABELS[reason.field] || reason.field) : '') + (reason.matching_record_ids ? ' · ' + reason.matching_record_ids.join(', ') : ''), 'flag'));
    const previous = history.get(r.record_id);
    $('field-rows').replaceChildren(); $('quotations').replaceChildren();
    for (const f of R.FIELDS) {
      const tr = node('tr'); tr.append(node('td', LABELS[f], 'field-label'));
      const conflict = !R.equivalent(f, r.raw[f], r.refined[f]);
      for (const v of [r.raw[f], r.refined[f]]) tr.append(node('td', R.text(v) || 'Missing', (conflict ? 'conflict ' : '') + (R.text(v) ? '' : 'null')));
      const td = node('td'), input = node('input'); input.id = 'value-' + f; input.value = previous ? previous.values[f] : R.text(r.refined[f]);
      input.setAttribute('aria-label', 'Reviewed ' + LABELS[f]); input.maxLength = 2000;
      input.addEventListener('input', () => { draft = true; renderErrors(); }); td.append(input); tr.append(td); $('field-rows').append(tr);
      $('quotations').append(node('dt', LABELS[f]), node('dd', r.evidence?.[f] || 'No source quotation supplied.'));
    }
    if (pdfUrl) URL.revokeObjectURL(pdfUrl);
    pdfUrl = URL.createObjectURL(new Blob([decode(r.pdf.base64)], { type: 'application/pdf' }));
    $('pdf').src = pdfUrl; $('open-pdf').href = pdfUrl; $('source-text').textContent = r.source_text;
    $('notes').value = ''; $('attest').checked = false; $('action').value = 'confirm';
    renderHistory(); renderErrors(); renderQueue();
  }
  function renderErrors() {
    const errors = R.valuesErrors(fields());
    $('value-errors').textContent = errors.length ? errors.join(' ') + ' Use hold for missing information; never invent values.' : '';
  }
  async function openPackage(file) {
    if (!file || !leaveDraft()) return;
    if (dirty && !window.confirm('Recorded decisions have not been exported. Opening another package discards them. Continue?')) return;
    if (file.size > 100 * 1024 * 1024) throw new Error('Package exceeds 100 MB. Ask for smaller private batches.');
    notice('Verifying package and document hashes…');
    const bytes = await file.arrayBuffer();
    const candidate = R.validatePackage(JSON.parse(new TextDecoder().decode(bytes)));
    for (const r of candidate.records) {
      const pdf = decode(r.pdf.base64);
      if (new TextDecoder().decode(pdf.slice(0, 5)) !== '%PDF-' || await hash(pdf) !== r.pdf.sha256) throw new Error('Source document verification failed. Request a fresh private package.');
    }
    const candidateDigest = await hash(bytes);
    pkg = candidate; digest = candidateDigest;
    checkpoint = { schema_version: 'invoice-review-decisions/1', package_id: pkg.package_id, package_sha256: digest, events: [] };
    selected = null; pageIndex = 0; dirty = false; draft = false;
    $('search').value = ''; $('filter').value = 'all'; refreshStats(); select(pkg.records[0]);
    notice('Package verified locally. Review the source, record a decision, then download a checkpoint. Reload clears unsaved work.');
  }
  function saveDecision() {
    if (!selected) return;
    const previous = history.get(selected.record_id);
    const event = { event_id: crypto.randomUUID(), record_id: selected.record_id,
      previous_event_id: previous?.event_id || null, timestamp_utc: new Date().toISOString(),
      reviewer_alias: $('reviewer').value.trim(), action: $('action').value,
      notes: $('notes').value.trim(), document_checked: $('attest').checked, values: fields() };
    R.validateEvent(event, selected);
    const candidate = { ...checkpoint, events: [...checkpoint.events, event] };
    R.validateCheckpoint(candidate, pkg, digest); checkpoint = candidate; dirty = true; draft = false;
    refreshStats(); select(selected);
    notice('Decision recorded in memory. Download a checkpoint now to keep it. No invoice or cloud record was approved, deleted or changed.');
  }
  function exportDecisions() {
    if (!checkpoint) return;
    if (draft && !window.confirm('Current form edits are not recorded. Export only the previously recorded decisions?')) return;
    const blob = new Blob([JSON.stringify(checkpoint, null, 2) + '\n'], { type: 'application/json' });
    const url = URL.createObjectURL(blob), a = node('a'); a.href = url; a.download = 'review-decisions-' + pkg.package_id + '.private.json'; a.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000); dirty = false;
    notice('Checkpoint download requested. Verify the file was saved, then share it privately. No data was uploaded.');
  }
  async function importDecisions(file) {
    if (!pkg) throw new Error('Open the original review package before importing decisions.');
    if (!file || !leaveDraft()) return;
    if (file.size > 30 * 1024 * 1024) throw new Error('Decision file exceeds 30 MB.');
    const incoming = JSON.parse(await file.text());
    const merged = R.mergeCheckpoints(checkpoint, incoming, pkg, digest);
    checkpoint = merged; dirty = true; draft = false; refreshStats(); select(selected || pkg.records[0]);
    notice('Compatible decisions merged. Download the merged checkpoint; conflicts are rejected instead of overwritten.');
  }
  const guard = fn => (...args) => Promise.resolve().then(() => fn(...args)).catch(e => notice(e.message || 'Could not complete the action.', true));
  $('package-file').addEventListener('change', guard(e => openPackage(e.target.files[0])));
  $('checkpoint-file').addEventListener('change', guard(e => importDecisions(e.target.files[0])));
  for (const id of ['package-file', 'checkpoint-file']) {
    const label = document.querySelector('label[for="' + id + '"]');
    label.tabIndex = 0; label.setAttribute('role', 'button');
    label.addEventListener('keydown', e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); $(id).click(); } });
  }
  $('save-decision').addEventListener('click', guard(saveDecision)); $('export').addEventListener('click', exportDecisions);
  for (const id of ['notes', 'attest', 'action']) $(id).addEventListener('input', () => { draft = true; });
  $('search').addEventListener('input', () => { pageIndex = 0; renderQueue(); }); $('filter').addEventListener('change', () => { pageIndex = 0; renderQueue(); });
  $('prev').addEventListener('click', () => { pageIndex--; renderQueue(); }); $('next').addEventListener('click', () => { pageIndex++; renderQueue(); });
  $('show-pdf').addEventListener('click', () => { $('pdf').hidden = false; $('source-text').hidden = true; $('show-pdf').classList.add('active'); $('show-text').classList.remove('active'); });
  $('show-text').addEventListener('click', () => { $('pdf').hidden = true; $('source-text').hidden = false; $('show-text').classList.add('active'); $('show-pdf').classList.remove('active'); });
  window.addEventListener('beforeunload', e => { if (dirty || draft) { e.preventDefault(); e.returnValue = ''; } });
  // Public methods use the same validation as file inputs; useful for offline browser QA.
  window.InvoiceReviewApp = { openPackage, importDecisions, saveDecision };
})();
