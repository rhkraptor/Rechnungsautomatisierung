/* Pure offline review rules. No network, storage, or invoice fixtures. */
(function (root) {
  'use strict';
  const FIELDS = ['VendorName', 'InvoiceId', 'InvoiceDate', 'DueDate', 'SubTotal', 'TotalTax', 'InvoiceTotal'];
  const MONEY = FIELDS.slice(4);
  const ACTIONS = ['confirm', 'correct', 'hold', 'duplicate', 'not_duplicate'];
  const text = value => value == null ? '' : String(value).normalize('NFC').replace(/\s+/g, ' ').trim();
  function assert(ok, message) { if (!ok) throw new Error(message); }
  function validatePackage(pkg) {
    assert(pkg && pkg.schema_version === 'invoice-review-package/1' && pkg.synthetic_only === true, 'Use a supported synthetic-only review package.');
    assert(typeof pkg.package_id === 'string' && pkg.package_id.length <= 100, 'Invalid package identity.');
    assert(Array.isArray(pkg.records) && pkg.records.length > 0 && pkg.records.length <= 5000, 'Package must contain 1–5,000 records.');
    const ids = new Set();
    for (const r of pkg.records) {
      assert(r && typeof r.record_id === 'string' && r.record_id.length > 0 && r.record_id.length <= 100 && !ids.has(r.record_id), 'Record identities must be unique.');
      ids.add(r.record_id);
      assert(!('expected' in r) && !('ground_truth' in r), 'Ground Truth must not be distributed as reviewer answers.');
      assert(r.raw && r.refined && typeof r.source_text === 'string' && r.source_text.length <= 2000000, 'Invalid record evidence.');
      for (const name of FIELDS) for (const source of [r.raw, r.refined]) {
        const value = source[name];
        assert(value == null || (typeof value === 'string' && value.length <= 2000) || (typeof value === 'number' && Number.isFinite(value)), 'Invalid field value.');
      }
      assert(Array.isArray(r.review_reasons) && r.pdf && typeof r.pdf.base64 === 'string' && /^[a-f0-9]{64}$/.test(r.pdf.sha256), 'Missing document/review evidence.');
      for (const reason of r.review_reasons) {
        assert(reason && typeof reason.code === 'string' && reason.code.length <= 100, 'Invalid review flag.');
        assert(reason.field == null || FIELDS.includes(reason.field), 'Unknown flagged invoice field.');
        assert(reason.matching_record_ids == null || Array.isArray(reason.matching_record_ids) && reason.matching_record_ids.every(id => typeof id === 'string' && id.length <= 100), 'Invalid duplicate reference.');
      }
      assert(r.pdf.base64.length <= 30000000 && /^[A-Za-z0-9+/]*={0,2}$/.test(r.pdf.base64), 'Invalid PDF encoding or document too large.');
    }
    return pkg;
  }
  function validDate(s) {
    if (!/^\d{4}-\d{2}-\d{2}$/.test(s)) return false;
    const d = new Date(s + 'T00:00:00Z');
    return !Number.isNaN(d.getTime()) && d.getUTCFullYear() >= 1 && d.toISOString().slice(0, 10) === s;
  }
  function decimal(s) {
    if (!/^-?\d+(?:\.\d{1,8})?$/.test(s) || s.replace(/\D/g, '').length > 24) return null;
    const neg = s.startsWith('-'), parts = s.replace(/^-/, '').split('.');
    return { n: BigInt(parts[0] + (parts[1] || '')), scale: (parts[1] || '').length, neg };
  }
  function valuesErrors(values) {
    const errors = [];
    for (const f of FIELDS) {
      const v = text(values[f]);
      if (!v) errors.push(f + ' is required.');
      else if (f.endsWith('Date') && !validDate(v)) errors.push(f + ' must be a valid YYYY-MM-DD date.');
      else if (MONEY.includes(f) && !decimal(v)) errors.push(f + ' must be a finite decimal (maximum 8 decimal places).');
    }
    const amounts = MONEY.map(f => decimal(text(values[f])));
    if (amounts.every(Boolean)) {
      const scale = Math.max(...amounts.map(a => a.scale));
      const ints = amounts.map(a => a.n * (a.neg ? -1n : 1n) * 10n ** BigInt(scale - a.scale));
      if (ints[0] + ints[1] !== ints[2]) errors.push('Net + VAT must equal gross exactly.');
    }
    return errors;
  }
  function equivalent(field, a, b) {
    if (MONEY.includes(field)) {
      const x = decimal(text(a)), y = decimal(text(b));
      if (x && y) {
        const scale = Math.max(x.scale, y.scale);
        return x.n * (x.neg ? -1n : 1n) * 10n ** BigInt(scale - x.scale) === y.n * (y.neg ? -1n : 1n) * 10n ** BigInt(scale - y.scale);
      }
    }
    return text(a) === text(b);
  }
  function validateEvent(event, record) {
    assert(event && typeof event.event_id === 'string' && event.event_id.length <= 100 && event.record_id === record.record_id, 'Invalid review event identity.');
    assert(ACTIONS.includes(event.action), 'Unknown decision.');
    assert(typeof event.reviewer_alias === 'string' && /^[A-Za-z0-9 _.-]{2,40}$/.test(event.reviewer_alias), 'Use a reviewer alias of 2–40 letters, numbers, spaces, dots, underscores or hyphens.');
    assert(typeof event.timestamp_utc === 'string' && !Number.isNaN(Date.parse(event.timestamp_utc)), 'Invalid review timestamp.');
    assert(event.document_checked === true, 'Open and check the source document before recording a decision.');
    assert(typeof event.notes === 'string' && event.notes.trim().length >= 5 && event.notes.length <= 2000, 'Add a review note of 5–2,000 characters.');
    assert(event.values && Object.keys(event.values).length === FIELDS.length && FIELDS.every(f => typeof event.values[f] === 'string' && event.values[f].length <= 2000), 'Invalid reviewed values.');
    assert(event.previous_event_id === null || typeof event.previous_event_id === 'string', 'Invalid review history link.');
    const changed = FIELDS.some(f => !equivalent(f, event.values[f], record.refined[f]));
    if (event.action === 'confirm' || event.action === 'correct') {
      assert(record.source_grounding_validated === true, 'Source grounding is unresolved; hold this record instead.');
      assert(valuesErrors(event.values).length === 0, valuesErrors(event.values).join(' '));
      if (event.action === 'confirm') assert(!changed, 'Use “Record corrected values” when changing extracted values.');
      if (event.action === 'correct') assert(changed, 'No values changed; use “Confirm refined values”.');
      assert(!record.review_reasons.some(r => r.code === 'suspected_duplicate'), 'Resolve the duplicate separately: confirm duplicate or record not-duplicate, then request a reconciled package.');
    }
    if (event.action === 'duplicate' || event.action === 'not_duplicate') {
      assert(record.review_reasons.some(r => r.code === 'suspected_duplicate'), 'This record has no suspected-duplicate flag.');
    }
    return event;
  }
  function validateCheckpoint(checkpoint, pkg, digest) {
    assert(checkpoint && checkpoint.schema_version === 'invoice-review-decisions/1' && checkpoint.package_id === pkg.package_id && checkpoint.package_sha256 === digest, 'Checkpoint belongs to a different package or file version.');
    assert(Array.isArray(checkpoint.events) && checkpoint.events.length <= 50000, 'Invalid or excessive review history.');
    const records = new Map(pkg.records.map(r => [r.record_id, r]));
    const ids = new Map(), byRecord = new Map();
    for (const e of checkpoint.events) {
      assert(records.has(e.record_id), 'Checkpoint references an unknown invoice.');
      validateEvent(e, records.get(e.record_id));
      assert(!ids.has(e.event_id), 'Duplicate event identity.');
      ids.set(e.event_id, e);
      if (!byRecord.has(e.record_id)) byRecord.set(e.record_id, []);
      byRecord.get(e.record_id).push(e);
    }
    const history = new Map();
    for (const r of pkg.records) {
      const pending = byRecord.get(r.record_id) || [];
      const links = new Map();
      for (const e of pending) {
        assert(!links.has(e.previous_event_id), 'Conflicting review branches; preserve both exports for reconciliation.');
        links.set(e.previous_event_id, e);
      }
      let previous = null, count = 0;
      while (count < pending.length) {
        const next = links.get(previous);
        assert(next, 'Conflicting or incomplete review history; preserve both exports for reconciliation.');
        previous = next.event_id; count++;
      }
      if (count) history.set(r.record_id, ids.get(previous));
    }
    return history;
  }
  function mergeCheckpoints(a, b, pkg, digest) {
    validateCheckpoint(a, pkg, digest); validateCheckpoint(b, pkg, digest);
    const events = new Map(a.events.map(e => [e.event_id, e]));
    for (const e of b.events) {
      if (events.has(e.event_id)) assert(JSON.stringify(events.get(e.event_id)) === JSON.stringify(e), 'An event identity has conflicting contents.');
      else events.set(e.event_id, e);
    }
    const merged = { ...a, events: [...events.values()] };
    validateCheckpoint(merged, pkg, digest);
    return merged;
  }
  function state(record, history) {
    const e = history.get(record.record_id);
    return e ? ({ confirm: 'Values confirmed', correct: 'Values corrected', hold: 'Needs information', duplicate: 'Duplicate confirmed', not_duplicate: 'Duplicate cleared · values pending' })[e.action] : 'Not reviewed';
  }
  function page(records, query, filter, history, index, size = 25) {
    const q = text(query).toLowerCase();
    const selected = records.filter(r => {
      const s = state(r, history);
      const done = ['Values confirmed', 'Values corrected', 'Duplicate confirmed'].includes(s);
      return (!q || [r.record_id, r.refined.VendorName, r.refined.InvoiceId].some(v => text(v).toLowerCase().includes(q))) &&
        (filter === 'all' || filter === 'pending' && !done || filter === 'done' && done);
    });
    const pages = Math.max(1, Math.ceil(selected.length / size));
    index = Math.max(0, Math.min(index, pages - 1));
    return { rows: selected.slice(index * size, (index + 1) * size), count: selected.length, pages, index };
  }
  const api = { FIELDS, ACTIONS, validatePackage, validateEvent, validateCheckpoint, mergeCheckpoints, valuesErrors, equivalent, state, page, text };
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  root.InvoiceReview = api;
})(typeof globalThis !== 'undefined' ? globalThis : this);
