'use strict';
// So sánh sâu hai module dữ liệu dự án (require được): node deep_equal.js <a.js> <b.js>
// In JSON { equal, diffs: [{ path, a, b }] }; thiếu khoá ở một bên ghi "<thiếu>".
const path = require('node:path');

function load(p) {
  const mod = require(path.resolve(p));
  return mod && mod.default ? mod.default : mod;
}

function diff(a, b, where, out) {
  const ta = a === null ? 'null' : Array.isArray(a) ? 'array' : typeof a;
  const tb = b === null ? 'null' : Array.isArray(b) ? 'array' : typeof b;
  if (ta !== tb) { out.push({ path: where, a: a === undefined ? '<thiếu>' : a, b: b === undefined ? '<thiếu>' : b }); return; }
  if (ta === 'array') {
    const n = Math.max(a.length, b.length);
    for (let i = 0; i < n; i++) { diff(a[i], b[i], `${where}[${i}]`, out); }
    return;
  }
  if (ta === 'object') {
    const keys = new Set([...Object.keys(a), ...Object.keys(b)]);
    for (const k of [...keys].sort()) { diff(a[k], b[k], where ? `${where}.${k}` : k, out); }
    return;
  }
  if (a !== b) { out.push({ path: where, a, b }); }
}

const [fileA, fileB] = process.argv.slice(2);
if (!fileA || !fileB) {
  process.stderr.write('Dùng: node deep_equal.js <a.js> <b.js>\n');
  process.exit(2);
}
const diffs = [];
diff(load(fileA), load(fileB), '', diffs);
process.stdout.write(JSON.stringify({ equal: diffs.length === 0, diffs }, null, 1));
process.exit(diffs.length === 0 ? 0 : 1);
