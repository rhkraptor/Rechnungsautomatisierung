/* Annotation first; all private document data stays in memory. */
(function () {
  'use strict';
  const A = window.InvoiceAnnotations, Legacy = window.InvoiceReview, $ = id => document.getElementById(id);
  const LABELS = { VendorName: 'Supplier name', InvoiceId: 'Invoice number', InvoiceDate: 'Invoice date', DueDate: 'Due date', SubTotal: 'Net amount', TotalTax: 'VAT amount', InvoiceTotal: 'Total amount' };
  let docs = [], selected = null, mode = 'annotation', dirty = false, draft = false, pdfUrl = null, reviewerAlias = '';
  const el = (tag, value, cls) => { const n = document.createElement(tag); if (value != null) n.textContent = value; if (cls) n.className = cls; return n; };
  const message = (text, error = false) => { $('message').textContent = text; $('message').classList.toggle('error', error); };
  const assert = (ok, text) => { if (!ok) throw new Error(text); };
  const decode = base64 => Uint8Array.from(atob(base64), c => c.charCodeAt(0));
  const encode = bytes => { let s = ''; for (let i = 0; i < bytes.length; i += 8192) s += String.fromCharCode(...bytes.subarray(i, i + 8192)); return btoa(s); };
  async function hash(bytes) { assert(crypto?.subtle, 'Please open this HTML in a current full desktop browser.'); return [...new Uint8Array(await crypto.subtle.digest('SHA-256', bytes))].map(v => v.toString(16).padStart(2, '0')).join(''); }
  function leaveDraft() { return !draft || window.confirm('Leave this invoice without saving the current form?'); }
  const recordKey = d => d.pdf_sha256 + '|' + d.file_name;
  function updatePicker() {
    const q = $('invoice-search').value.toLowerCase(); $('invoice-select').replaceChildren();
    for (const d of docs.filter(d => d.file_name.toLowerCase().includes(q))) {
      const option = el('option', (d.annotation ? '✓ ' : '') + d.file_name); option.value = d.document_id; option.selected = d === selected; $('invoice-select').append(option);
    }
    const i = docs.indexOf(selected); $('position').textContent = (i + 1) + ' of ' + docs.length;
    $('previous').disabled = i <= 0; $('next').disabled = i >= docs.length - 1;
    $('progress-text').textContent = docs.filter(d => d.annotation).length + ' of ' + docs.length + ' references · ' + docs.filter(d => d.reviews.length).length + ' reviewed'; $('save-work').disabled = !docs.length;
  }
  const draftFields = () => Object.fromEntries(A.FIELDS.map(f => [f, { input: $('input-' + f).value, status: $('status-' + f).value, format: $('input-format').value }]));
  function previewField(f) {
    const input = $('input-' + f), status = $('status-' + f).value, hint = $('hint-' + f); input.disabled = status !== 'present'; hint.classList.remove('invalid');
    if (status !== 'present') { hint.textContent = status === 'missing' ? 'Recorded as not shown, not guessed.' : 'Kept as unknown; not scored as a match.'; return; }
    if (!input.value.trim()) { hint.textContent = ''; return; }
    const norm = A.normalize(f, input.value, $('input-format').value); hint.textContent = norm.error || (norm.value !== input.value ? 'Standardized: ' + norm.value : '');
    if (norm.error) hint.classList.add('invalid');
  }
  function renderAnnotation() {
    $('annotation-fields').replaceChildren(); const saved = selected.annotation; $('input-format').value = saved?.fields?.InvoiceTotal?.format || 'auto';
    for (const f of A.FIELDS) {
      const row = el('div', null, 'field'), label = el('label', LABELS[f]); label.htmlFor = 'input-' + f;
      const line = el('div', null, 'field-line'), input = el('input'); input.id = 'input-' + f; input.maxLength = 2000; input.autocomplete = 'off'; input.value = saved?.fields[f]?.input || '';
      input.placeholder = f.endsWith('Date') ? 'e.g. 31.01.2027' : A.MONEY.includes(f) ? 'e.g. 1.234,56' : 'Type what you read';
      const status = el('select'); status.id = 'status-' + f; status.setAttribute('aria-label', LABELS[f] + ' availability');
      for (const [value, text] of [['present', 'Enter value'], ['missing', 'Not on invoice'], ['unreadable', 'Cannot read']]) { const option = el('option', text); option.value = value; status.append(option); }
      status.value = saved?.fields[f]?.status || 'present'; const hint = el('div', null, 'normalized'); hint.id = 'hint-' + f;
      input.addEventListener('input', () => { draft = true; previewField(f); }); status.addEventListener('change', () => { draft = true; previewField(f); });
      line.append(input, status); row.append(label, line, hint); $('annotation-fields').append(row); previewField(f);
    }
    $('annotation-attestation').checked = false; if (saved) $('tester').value = saved.reviewer_alias;
    $('annotation-warning').textContent = selected.model_exposed ? 'Results were already available. New edits are marked as post-exposure; earlier annotations stay saved.' : '';
  }
  function renderComparison() {
    $('comparison-rows').replaceChildren(); const result = selected.extraction?.[$('result-source').value]; let same = 0, different = 0, unknown = 0;
    for (const f of A.FIELDS) {
      const truth = selected.annotation?.fields[f], c = result ? A.compareField(f, truth, result[f]) : { state: 'not_comparable', label: 'No results yet' };
      if (c.state === 'same') same++; else if (c.state === 'different') different++; else unknown++;
      const reference = truth?.status === 'missing' ? 'Not on invoice' : truth?.status === 'unreadable' ? 'Unreadable' : truth?.input || 'Not entered';
      const row = el('tr'); row.append(el('td', LABELS[f]), el('td', reference), el('td', result ? A.clean(result[f]) || 'Missing' : '—'));
      const badge = el('td'); badge.append(el('span', c.label, 'match ' + c.state)); row.append(badge); $('comparison-rows').append(row);
    }
    $('comparison-summary').textContent = (selected.annotation?.origin === 'imported_reference' ? 'Existing workbook reference (not a new annotation). ' : '') + (result ? same + ' same · ' + different + ' different' + (unknown ? ' · ' + unknown + ' need attention' : '') : 'Save annotations first, then import extraction results.');
    const missing = A.FIELDS.filter(f => selected.annotation?.fields[f]?.status === 'missing');
    $('comparison-flags').textContent = (missing.length ? 'Not shown: ' + missing.map(f => LABELS[f]).join(', ') + '. Agreement on absence does not satisfy mandatory-field completeness. ' : '') + (selected.annotation?.warnings || []).join(' ') + (selected.extraction?.review_reasons?.some(r => r.code === 'suspected_duplicate') ? ' Potential duplicate: check with the project owner. No record is deleted or approved.' : '');
    $('review-tester').value = reviewerAlias; $('review-note').value = ''; $('comparison-attestation').checked = false; $('save-review').disabled = !result || !selected.annotation;
  }
  function history() {
    $('history-list').replaceChildren();
    for (const item of selected.annotation_history) $('history-list').append(el('li', item.origin === 'imported_reference' ? 'Existing workbook reference imported · ' + item.timestamp_utc + ' · not newly checked by a tester' : 'Annotation · ' + item.reviewer_alias + ' · ' + item.timestamp_utc + (item.model_results_exposed ? ' · after result exposure' : ' · before result exposure')));
    for (const item of selected.reviews) $('history-list').append(el('li', 'Review · ' + item.reviewer_alias + ' · ' + item.timestamp_utc + ' · ' + item.summary + (item.note ? ' · ' + item.note : '')));
    $('history-title').textContent = 'Saved history (' + $('history-list').children.length + ')';
  }
  function switchMode(next, check = true) {
    if (check && !leaveDraft()) return; mode = next; draft = false;
    $('annotation-mode').classList.toggle('selected', mode === 'annotation'); $('comparison-mode').classList.toggle('selected', mode === 'comparison');
    $('annotation-panel').hidden = mode !== 'annotation'; $('comparison-panel').hidden = mode !== 'comparison';
    if (selected) { if (mode === 'annotation') renderAnnotation(); else renderComparison(); history(); }
  }
  function selectDocument(d) {
    selected = d; draft = false; $('workspace').hidden = false; $('empty').hidden = true;
    if (pdfUrl) URL.revokeObjectURL(pdfUrl); pdfUrl = URL.createObjectURL(new Blob([decode(d.pdf_base64)], { type: 'application/pdf' })); $('pdf-viewer').src = pdfUrl; $('open-pdf').href = pdfUrl;
    if (mode === 'annotation') renderAnnotation(); else renderComparison(); history(); updatePicker();
  }
  async function addPDFs(files) {
    if (!files?.length || !leaveDraft()) return; const additions = [], keys = new Set(docs.map(recordKey)); let total = docs.reduce((n, d) => n + d.pdf_base64.length, 0);
    assert(docs.length + files.length <= 5000, 'Split this into batches of at most 5,000 PDFs.');
    for (const file of files) {
      assert(file.size <= 20 * 1024 * 1024, 'One PDF is larger than 20 MB.'); const bytes = new Uint8Array(await file.arrayBuffer()); assert(new TextDecoder().decode(bytes.slice(0, 5)) === '%PDF-', 'Please choose PDF files.');
      const pdf_sha256 = await hash(bytes), key = pdf_sha256 + '|' + file.name; if (keys.has(key)) continue;
      const pdf_base64 = encode(bytes); total += pdf_base64.length; assert(total < 100 * 1024 * 1024, 'This batch is too large. Save it and start a smaller one.');
      additions.push({ document_id: crypto.randomUUID(), file_name: file.name, pdf_sha256, pdf_base64, annotation: null, annotation_history: [], reviews: [], extraction: null, extraction_history: [], model_exposed: false }); keys.add(key);
    }
    docs.push(...additions); dirty = true; switchMode('annotation', false); if (docs.length) selectDocument(additions[0] || docs[0]); message(additions.length + ' PDF(s) added. Read the original and enter your own values. Save work before closing.');
  }
  function saveAnnotation() {
    assert(selected, 'Add a PDF first.'); const entry = A.annotation(draftFields(), $('tester').value.trim(), $('annotation-attestation').checked, selected.model_exposed);
    entry.annotation_id = crypto.randomUUID();
    selected.annotation_history.push(entry); selected.annotation = entry; dirty = true; draft = false;
    const next = docs[docs.indexOf(selected) + 1]; if (next) selectDocument(next); else { renderAnnotation(); history(); updatePicker(); }
    message(entry.warnings.length ? 'Saved with entries that need attention. Your original input is preserved. Save work to keep it.' : 'Annotation saved. Continue, or download the truth table and save work.');
  }
  function download(value, name, type = 'application/json') {
    const data = type === 'application/json' ? JSON.stringify(value, null, 2) + '\n' : value;
    const url = URL.createObjectURL(new Blob([data], { type })), anchor = el('a'); anchor.href = url; anchor.download = name; anchor.click(); setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
  function saveWork() {
    if (draft && !window.confirm('Current form edits are not saved as an annotation/review. Download only recorded work?')) return;
    download({ schema_version: 'invoice-tester-workspace/2', normalization_version: '1', synthetic_only: true, preferred_mode: mode, saved_utc: new Date().toISOString(), records: docs }, 'invoice-tester-work.private.json'); dirty = false;
    message('Work download requested. Keep the file privately and verify it was saved. Open it here to continue on another device.');
  }
  function truthExport() {
    return { schema_version: 'invoice-ground-truth/1', synthetic_only: true, normalization_version: '1', never_use_as_model_input: true,
      records: docs.filter(d => d.annotation).map(d => ({ file_name: d.file_name, pdf_sha256: d.pdf_sha256, annotation: d.annotation, annotation_history: d.annotation_history })) };
  }
  function exportJSON() { assert(docs.some(d => d.annotation), 'Save an annotation first.'); download(truthExport(), 'invoice-ground-truth.private.json'); message('Annotations exported separately. Never include them in extraction prompts.'); }
  function exportCSV() {
    const data = truthExport(); assert(data.records.length, 'Save an annotation first.');
    const headers = ['File', 'PDF SHA-256', ...A.FIELDS.map(f => LABELS[f]), ...A.FIELDS.map(f => LABELS[f] + ' — entered'), ...A.FIELDS.map(f => LABELS[f] + ' — status'), 'Tester alias', 'Annotated UTC', 'After model exposure'];
    const rows = [headers, ...data.records.map(d => [d.file_name, d.pdf_sha256, ...A.FIELDS.map(f => d.annotation.fields[f].normalized), ...A.FIELDS.map(f => d.annotation.fields[f].input), ...A.FIELDS.map(f => d.annotation.fields[f].error ? 'needs_format_confirmation' : d.annotation.fields[f].status), d.annotation.reviewer_alias, d.annotation.timestamp_utc, d.annotation.model_results_exposed])];
    download('\ufeff' + rows.map(row => row.map(A.csvCell).join(',')).join('\r\n'), 'invoice-ground-truth.private.csv', 'text/csv;charset=utf-8'); message('Truth table downloaded. Original entries and missing/unreadable statuses are included; JSON remains authoritative.');
  }
  function verifyReference(a) {
    A.verifyReference(a);
  }
  async function openWork(file) {
    if (!file || !leaveDraft()) return;
    assert(file.size <= 150 * 1024 * 1024, 'Work file exceeds 150 MB.'); const workspace = JSON.parse(await file.text());
    if (workspace.schema_version === 'invoice-ground-truth/1') {
      assert(workspace.synthetic_only === true && workspace.normalization_version === '1' && Array.isArray(workspace.records), 'Unsupported annotation file.');
      assert(docs.length && docs.every(d => !d.annotation && !d.extraction), 'First add the original PDFs to a fresh workspace, then open this annotation file. Existing references will not be overwritten.');
      const updates = [], matched = new Set();
      for (const r of workspace.records) {
        const matches = docs.filter(d => d.pdf_sha256 === r.pdf_sha256 && d.file_name === r.file_name);
        if (!matches.length) continue;
        assert(matches.length === 1 && !matched.has(matches[0].document_id) && Array.isArray(r.annotation_history), 'Ambiguous annotation identity/history.');
        verifyReference(r.annotation); r.annotation_history.forEach(verifyReference);
        matched.add(matches[0].document_id); updates.push([matches[0], r]);
      }
      assert(updates.length, 'No annotations match the loaded original PDFs.');
      for (const [d, r] of updates) { d.annotation = r.annotation; d.annotation_history = r.annotation_history; d.model_exposed = !!r.annotation.model_results_exposed; }
      dirty = true; selectDocument(docs[0]); message(updates.length + ' saved reference(s) restored by PDF hash and filename. Save work, then import extraction results when ready.'); return;
    }
    if (dirty && !window.confirm('Replace current work? Use Save work first if needed.')) return;
    assert(workspace.schema_version === 'invoice-tester-workspace/2' && workspace.synthetic_only === true && Array.isArray(workspace.records) && workspace.records.length > 0 && workspace.records.length <= 5000, 'Choose a saved Invoice Tester work file.');
    const ids = new Set(), keys = new Set();
    for (const d of workspace.records) {
      assert(typeof d.document_id === 'string' && !ids.has(d.document_id) && typeof d.file_name === 'string' && typeof d.pdf_base64 === 'string', 'Invalid document identity.'); ids.add(d.document_id); assert(!keys.has(recordKey(d)), 'Duplicate source identity.'); keys.add(recordKey(d));
      const bytes = decode(d.pdf_base64); assert(new TextDecoder().decode(bytes.slice(0, 5)) === '%PDF-' && await hash(bytes) === d.pdf_sha256, 'A source PDF failed its integrity check.');
      assert(Array.isArray(d.annotation_history) && Array.isArray(d.reviews), 'Invalid saved history.');
      for (const a of [...d.annotation_history, ...(d.annotation ? [d.annotation] : [])]) verifyReference(a);
      if (d.extraction) d.model_exposed = true;
      if (!Array.isArray(d.extraction_history)) d.extraction_history = d.extraction ? [d.extraction] : [];
    }
    docs = workspace.records; dirty = false; switchMode(workspace.preferred_mode === 'comparison' ? 'comparison' : 'annotation', false); selectDocument(docs[0]); message('Saved work restored. Aliases and device timestamps are self-reported, not authenticated signatures.');
  }
  async function importResults(file) {
    assert(docs.length && docs.every(d => d.annotation), 'Save an annotation for every PDF before importing extraction results.');
    assert(file && file.size <= 100 * 1024 * 1024, 'Choose a results file smaller than 100 MB.'); const value = JSON.parse(await file.text()); let entries;
    if (value.schema_version === 'invoice-review-package/1') { Legacy.validatePackage(value); entries = value.records.map(r => ({ file_name: r.file_name, pdf_sha256: r.pdf.sha256, raw: r.raw, refined: r.refined, review_reasons: r.review_reasons })); }
    else { assert(value.schema_version === 'invoice-extraction-results/1' && value.synthetic_only === true && Array.isArray(value.records) && value.records.length <= 5000, 'Choose an extraction-results file from the project owner.'); entries = value.records; }
    const updates = [], seen = new Set();
    for (const entry of entries) {
      assert(/^[a-f0-9]{64}$/.test(entry.pdf_sha256) && entry.raw && entry.refined, 'Results need PDF hashes and raw/refined values.');
      for (const f of A.FIELDS) for (const source of [entry.raw, entry.refined]) assert(source[f] == null || typeof source[f] === 'string' && source[f].length <= 2000 || typeof source[f] === 'number' && Number.isFinite(source[f]), 'Invalid extracted field type.');
      assert(entry.review_reasons == null || Array.isArray(entry.review_reasons) && entry.review_reasons.every(r => r && typeof r.code === 'string'), 'Invalid review flags.');
      const exact = docs.filter(d => d.pdf_sha256 === entry.pdf_sha256 && d.file_name === entry.file_name), candidates = exact.length ? exact : docs.filter(d => d.pdf_sha256 === entry.pdf_sha256);
      if (!candidates.length) continue; assert(candidates.length === 1 && !seen.has(candidates[0].document_id), 'Ambiguous PDF/result match. Preserve original names and hashes.'); seen.add(candidates[0].document_id); updates.push([candidates[0], entry]);
    }
    assert(updates.length, 'No results matched these PDF hashes. Nothing changed.');
    const resultsDigest = await hash(await file.arrayBuffer());
    for (const [d, entry] of updates) { d.extraction = { import_id: crypto.randomUUID(), raw: Object.fromEntries(A.FIELDS.map(f => [f, entry.raw[f] ?? null])), refined: Object.fromEntries(A.FIELDS.map(f => [f, entry.refined[f] ?? null])), review_reasons: entry.review_reasons || [], imported_utc: new Date().toISOString(), results_file_sha256: resultsDigest }; d.extraction_history.push(d.extraction); d.model_exposed = true; }
    dirty = true; switchMode('comparison', false); message(updates.length + ' result(s) matched by PDF hash. Annotations were not changed. Save work to keep the comparison.');
  }
  function saveReview() {
    assert(selected?.annotation && selected.extraction, 'Import matching results first.'); assert($('comparison-attestation').checked, 'Check this comparison against the original PDF first.');
    const alias = $('review-tester').value.trim(); assert(/^[A-Za-z0-9 _.-]{2,40}$/.test(alias), 'Enter your reviewer alias.'); reviewerAlias = alias;
    const source = $('result-source').value, comparison = Object.fromEntries(A.FIELDS.map(f => [f, A.compareField(f, selected.annotation.fields[f], selected.extraction[source][f])]));
    const differences = Object.values(comparison).filter(v => v.state !== 'same').length, note = $('review-note').value.trim();
    const followUp = differences > 0 || A.FIELDS.some(f => selected.annotation.fields[f].status !== 'present') || selected.annotation.warnings.length > 0 || selected.extraction.review_reasons.some(r => r.code === 'suspected_duplicate');
    assert(!followUp || note.length >= 5, 'Add a short note for differences, missing values or duplicate follow-up.');
    selected.reviews.push({ reviewer_alias: alias, timestamp_utc: new Date().toISOString(), source, comparison, note, document_checked: true, annotation_id: selected.annotation.annotation_id || null, extraction_import_id: selected.extraction.import_id || null, annotation_timestamp_utc: selected.annotation.timestamp_utc, requires_follow_up: followUp, summary: followUp ? 'Follow-up required · ' + differences + ' differing/unclear field(s)' : 'All seven observations match', automatic_approval: false });
    dirty = true; draft = false; $('comparison-attestation').checked = false; history(); message('Review saved separately. Save work to keep it. No invoice was approved or changed in the cloud.');
  }
  const guard = fn => (...args) => Promise.resolve().then(() => fn(...args)).catch(e => message(e.message || 'Could not complete this action.', true));
  $('add-pdfs').addEventListener('click', () => $('pdf-files').click()); $('empty-add').addEventListener('click', () => $('pdf-files').click()); $('pdf-files').addEventListener('change', guard(e => addPDFs([...e.target.files])));
  $('open-work').addEventListener('click', () => $('work-file').click()); $('work-file').addEventListener('change', guard(e => openWork(e.target.files[0]))); $('save-work').addEventListener('click', guard(saveWork)); $('save-annotation').addEventListener('click', guard(saveAnnotation));
  $('export-csv').addEventListener('click', guard(exportCSV)); $('export-json').addEventListener('click', guard(exportJSON)); $('annotation-mode').addEventListener('click', () => switchMode('annotation')); $('comparison-mode').addEventListener('click', () => switchMode('comparison'));
  $('import-results').addEventListener('click', () => $('results-file').click()); $('results-file').addEventListener('change', guard(e => importResults(e.target.files[0]))); $('result-source').addEventListener('change', () => { if (selected) renderComparison(); });
    $('save-review').addEventListener('click', guard(saveReview)); $('edit-reference').addEventListener('click', () => switchMode('annotation')); $('input-format').addEventListener('change', () => { draft = true; for (const f of A.FIELDS) previewField(f); }); $('invoice-search').addEventListener('input', updatePicker);
    $('review-note').addEventListener('input', () => { draft = true; }); $('comparison-attestation').addEventListener('change', () => { draft = true; });
  $('invoice-select').addEventListener('change', () => { if (leaveDraft()) selectDocument(docs.find(d => d.document_id === $('invoice-select').value)); });
  $('previous').addEventListener('click', () => { if (leaveDraft() && docs.indexOf(selected) > 0) selectDocument(docs[docs.indexOf(selected) - 1]); }); $('next').addEventListener('click', () => { if (leaveDraft() && docs.indexOf(selected) < docs.length - 1) selectDocument(docs[docs.indexOf(selected) + 1]); });
  window.addEventListener('beforeunload', e => { if (dirty || draft) { e.preventDefault(); e.returnValue = ''; } });
  window.InvoiceTesterApp = { addPDFs, openWork, importResults, saveAnnotation, saveReview, saveWork, truthExport, switchMode };
})();
