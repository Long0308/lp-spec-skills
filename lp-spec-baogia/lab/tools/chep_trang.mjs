// chep_trang.mjs — chép trang bọc đã build (lab/page/) vào bản dựng lõi viewer (lab/viewer/app/lab/) để serve.mjs phục vụ
// cùng origin tại /app/lab/lab.html. Chỉ chép tệp của lab; không đụng tệp của lõi.
//   node lab/tools/chep_trang.mjs [--app lab/viewer/app]
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const here = path.dirname(fileURLToPath(import.meta.url));
const args = process.argv.slice(2);
const arg = (k, d) => { const i = args.indexOf(k); return i >= 0 && args[i + 1] ? args[i + 1] : d; };
const src = path.join(here, '..', 'page');
const app = path.resolve(arg('--app', path.join(here, '..', 'viewer', 'app')));
if (!fs.existsSync(path.join(src, 'lab.html'))) { throw new Error('Chưa build trang: npx vite build -c vite.page.config.mjs'); }
if (!fs.existsSync(path.join(app, 'glb.html'))) { throw new Error('Không thấy bản dựng lõi viewer (glb.html) trong ' + app); }
const dest = path.join(app, 'lab');
fs.rmSync(dest, { recursive: true, force: true });
fs.cpSync(src, dest, { recursive: true });
const files = [];
(function walk(d) { for (const e of fs.readdirSync(d, { withFileTypes: true })) { const p = path.join(d, e.name); if (e.isDirectory()) walk(p); else files.push(p); } })(dest);
console.log(JSON.stringify({ dest, files: files.length, bytes: files.reduce((t, f) => t + fs.statSync(f).size, 0) }));
