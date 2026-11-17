/* Annotation and comparison only. Original entries are never overwritten. */
(function (root) {
  'use strict';
  const FIELDS = ['VendorName', 'InvoiceId', 'InvoiceDate', 'DueDate', 'SubTotal', 'TotalTax', 'InvoiceTotal'];
  const MONEY = FIELDS.slice(4);
  const clean = value => String(value ?? '').normalize('NFC').replace(/\s+/g, ' ').trim();
  const assert = (ok, message) => { if (!ok) throw new Error(message); };
  function canonicalNumber(input, format) {
    let s = clean(input).replace(/^EUR\s*|\s*EUR$|€/gi, '').replace(/[\s'’]/g, '');
    let negative = false;
    if (/^\(.*\)$/.test(s)) { negative = true; s = s.slice(1, -1); }
    if (/^[+-]/.test(s)) { negative = negative || s[0] === '-'; s = s.slice(1); }
    if (!/^\d+(?:[.,]\d+)*$/.test(s)) throw new Error('Enter a number, for example 119,00 or 119.00.');
    const comma = s.includes(','), dot = s.includes('.');
    let integer = s, fraction = '';
    if (comma && dot) {
      const decimal = s.lastIndexOf(',') > s.lastIndexOf('.') ? ',' : '.';
      const group = decimal === ',' ? '.' : ',';
      const parts = s.split(decimal);
      if (parts.length !== 2 || !/^\d{1,3}(?:[.,]\d{3})*$/.test(parts[0]) || !/^\d{1,8}$/.test(parts[1])) throw new Error('Check the decimal and thousands separators.');
      integer = parts[0].split(group).join(''); fraction = parts[1];
    } else if (comma || dot) {
      const separator = comma ? ',' : '.', parts = s.split(separator);
      if (parts.length > 2) {
        if (!/^\d{1,3}$/.test(parts[0]) || !parts.slice(1).every(p => /^\d{3}$/.test(p))) throw new Error('Check the number grouping.');
        integer = parts.join('');
      } else {
        const looksGrouped = /^[1-9]\d{0,2}$/.test(parts[0]) && parts[1].length === 3;
        if (looksGrouped && format === 'auto') throw new Error('This number is ambiguous. Choose German or English format.');
        const grouping = looksGrouped && (format === 'de-DE' && separator === '.' || format === 'en-US' && separator === ',');
        if (grouping) integer = parts.join('');
        else { integer = parts[0]; fraction = parts[1]; }
      }
    }
    if (fraction.length > 8 || integer.length + fraction.length > 24) throw new Error('Number is too large or precise for this version.');
    integer = integer.replace(/^0+(?=\d)/, ''); fraction = fraction.replace(/0+$/, '');
    const value = integer + (fraction ? '.' + fraction : '');
    return (negative && value !== '0' ? '-' : '') + value;
  }
  function canonicalDate(input, format) {
    const s = clean(input);
    let y, m, d, match;
    if ((match = s.match(/^(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})$/))) [, y, m, d] = match;
    else if ((match = s.match(/^(\d{1,2})([./-])(\d{1,2})\2(\d{4})$/))) {
      const a = Number(match[1]), b = Number(match[3]); y = match[4];
      if (match[2] === '.' || format === 'de-DE' || a > 12) { d = a; m = b; }
      else if (format === 'en-US' || b > 12) { m = a; d = b; }
      else throw new Error('This date is ambiguous. Choose German or English format.');
    } else throw new Error('Use a date such as 20.10.2026 or 2026-10-20.');
    const iso = String(y).padStart(4, '0') + '-' + String(m).padStart(2, '0') + '-' + String(d).padStart(2, '0');
    const parsed = new Date(iso + 'T00:00:00Z');
    if (Number(y) < 1 || !Number.isFinite(parsed.getTime()) || parsed.toISOString().slice(0, 10) !== iso) throw new Error('This date does not exist.');
    return iso;
  }
  function normalize(field, input, format = 'auto') {
    const result = { input: input == null ? '' : String(input), value: null, error: null };
    try {
      assert(FIELDS.includes(field), 'Unknown invoice field.');
      assert(['auto', 'de-DE', 'en-US'].includes(format), 'Unknown input format.');
      assert(clean(result.input), 'Enter a value or mark it as not shown/unreadable.');
      result.value = MONEY.includes(field) ? canonicalNumber(result.input, format) : field.endsWith('Date') ? canonicalDate(result.input, format) : clean(result.input);
    } catch (e) { result.error = e.message; }
    return result;
  }
  function annotation(fields, reviewer, checked, modelExposed = false) {
    assert(typeof reviewer === 'string' && /^[A-Za-z0-9 _.-]{2,40}$/.test(reviewer), 'Enter a tester alias (2–40 simple characters).');
    assert(checked === true, 'Please confirm that you checked the original PDF.');
    const output = {}, warnings = [];
    for (const field of FIELDS) {
      const entry = fields[field];
      assert(entry && ['present', 'missing', 'unreadable'].includes(entry.status), 'Set a status for every field.');
      const input = String(entry.input ?? '');
      assert(input.length <= 2000, 'One field entry is too long.');
      if (entry.status === 'present') {
        assert(clean(input), 'Enter ' + field + ' or mark it as not shown/unreadable.');
        const norm = normalize(field, input, entry.format || 'auto');
        output[field] = { input, status: entry.status, format: entry.format || 'auto', normalized: norm.value, error: norm.error };
        if (norm.error) warnings.push(field + ': ' + norm.error);
      } else {
        output[field] = { input, status: entry.status, format: entry.format || 'auto', normalized: null, error: null };
        if (entry.status === 'unreadable') warnings.push(field + ' cannot be read.');
      }
    }
    const amounts = MONEY.map(f => output[f].status === 'present' && !output[f].error ? output[f].normalized : null);
    if (amounts.every(v => v !== null)) {
      const parts = amounts.map(v => { const negative = v.startsWith('-'), p = v.replace(/^-/, '').split('.'); return { negative, integer: BigInt(p.join('')), scale: (p[1] || '').length }; });
      const scale = Math.max(...parts.map(p => p.scale)), scaled = parts.map(p => p.integer * (p.negative ? -1n : 1n) * 10n ** BigInt(scale - p.scale));
      if (scaled[0] + scaled[1] !== scaled[2]) warnings.push('The entered net + VAT does not equal the total. Values are saved unchanged; check the original PDF.');
    }
    return { reviewer_alias: reviewer, document_checked: true, timestamp_utc: new Date().toISOString(),
      model_results_exposed: !!modelExposed, fields: output, warnings,
      completeness: warnings.length ? 'needs_attention' : 'complete' };
  }
  function importedReference(fields, source) {
    assert(source && source.kind === 'existing_workbook' && /^[a-f0-9]{64}$/.test(source.sha256), 'Imported references require workbook provenance.');
    // Reuse normalization, but never manufacture a human attestation or author.
    const entry = annotation(fields, 'normalization-only', true, true);
    return { ...entry, origin: 'imported_reference', reviewer_alias: '', document_checked: false,
      model_results_exposed: true, source: { kind: source.kind, sha256: source.sha256 } };
  }
  function verifyReference(a) {
    const imported = a?.origin === 'imported_reference';
    if (imported) assert(a.document_checked === false && a.reviewer_alias === '' && a.model_results_exposed === true, 'Imported references must not claim a human attestation.');
    const normalized = imported ? importedReference(a.fields, a.source) : annotation(a.fields, a.reviewer_alias, a.document_checked, a.model_results_exposed);
    for (const f of FIELDS) assert(normalized.fields[f].normalized === a.fields[f].normalized && normalized.fields[f].error === a.fields[f].error, 'Stored normalization differs from preserved input.');
    assert(JSON.stringify(normalized.warnings) === JSON.stringify(a.warnings), 'Stored reference warnings differ from preserved input.');
    return normalized;
  }
  function compareField(field, truth, extracted) {
    if (!truth) return { state: 'not_annotated', label: 'Annotate first' };
    const absent = extracted == null || clean(extracted) === '';
    if (truth.status === 'unreadable') return { state: 'not_comparable', label: 'Reference unreadable' };
    if (truth.status === 'missing') return { state: absent ? 'same' : 'different', label: absent ? 'Same · not shown' : 'Different · value returned' };
    const expected = normalize(field, truth.input, truth.format || 'auto');
    if (expected.error) return { state: 'not_comparable', label: 'Check reference format', error: expected.error };
    if (absent) return { state: 'different', label: 'Different · missing extraction', expected: expected.value, actual: null };
    // Model amounts/dates are typed canonical values, not human locale-dependent entries.
    const actual = normalize(field, extracted, 'en-US');
    if (actual.error) return { state: 'different', label: 'Different · invalid extraction', expected: expected.value, actual: null };
    const a = field === 'VendorName' ? expected.value.toLocaleLowerCase('en') : expected.value;
    const b = field === 'VendorName' ? actual.value.toLocaleLowerCase('en') : actual.value;
    return { state: a === b ? 'same' : 'different', label: a === b ? 'Same' : 'Different', expected: expected.value, actual: actual.value };
  }
  function csvCell(value) {
    let s = value == null ? '' : String(value);
    if ((/^[=+\-@\t\r]/.test(s.trimStart()) && !/^-?\d+(?:[.,]\d+)?$/.test(s)) || /^0\d/.test(s)) s = "'" + s;
    return /[",\r\n]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s;
  }
  const api = { FIELDS, MONEY, clean, normalize, annotation, importedReference, verifyReference, compareField, csvCell };
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  root.InvoiceAnnotations = api;
})(typeof globalThis !== 'undefined' ? globalThis : this);
