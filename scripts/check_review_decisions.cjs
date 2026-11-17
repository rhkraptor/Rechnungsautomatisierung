/* Verify a returned private checkpoint. No network or cloud operations. */
const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');
const R = require('../review-tool/review-core.js');
function main() {
  const args = process.argv.slice(2), get = flag => args[args.indexOf(flag) + 1];
  if (!args.includes('--package') || !args.includes('--decisions')) throw new Error('Use --package <private package JSON> --decisions <returned checkpoint JSON>.');
  const bytes = fs.readFileSync(get('--package'));
  if (bytes.length > 100 * 1024 * 1024) throw new Error('Package exceeds 100 MB.');
  const pkg = R.validatePackage(JSON.parse(bytes.toString('utf8')));
  const digest = crypto.createHash('sha256').update(bytes).digest('hex');
  const decisionsBytes = fs.readFileSync(get('--decisions'));
  if (decisionsBytes.length > 30 * 1024 * 1024) throw new Error('Checkpoint exceeds 30 MB.');
  const checkpoint = JSON.parse(decisionsBytes.toString('utf8'));
  const history = R.validateCheckpoint(checkpoint, pkg, digest);
  for (const r of pkg.records) {
    const pdf = Buffer.from(r.pdf.base64, 'base64');
    if (pdf.subarray(0, 5).toString() !== '%PDF-' || crypto.createHash('sha256').update(pdf).digest('hex') !== r.pdf.sha256) throw new Error('PDF hash mismatch.');
  }
  const records = pkg.records.map(r => ({ record_id: r.record_id, state: R.state(r, history),
    latest_event_id: history.get(r.record_id)?.event_id || null }));
  const folder = path.join(__dirname, '..', 'private', 'review-results', crypto.randomUUID());
  fs.mkdirSync(folder, { recursive: true });
  fs.writeFileSync(path.join(folder, 'checkpoint.private.json'), decisionsBytes);
  const report = { status: 'verified', package_id: pkg.package_id, package_sha256: digest,
    events: checkpoint.events.length, records, automatic_approvals: 0, cloud_calls: 0,
    limitations: 'Reviewer aliases and device timestamps are self-reported; hashes bind files, not authenticated signatures. No SharePoint writeback or accounting approval.' };
  fs.writeFileSync(path.join(folder, 'report.private.json'), JSON.stringify(report, null, 2) + '\n');
  console.log('Checkpoint verified. Records:', records.length, 'Review events:', checkpoint.events.length);
  console.log('Private evidence:', path.relative(path.join(__dirname, '..'), folder));
}
try { main(); } catch (e) { console.error('Checkpoint not accepted:', e.message); process.exitCode = 2; }
