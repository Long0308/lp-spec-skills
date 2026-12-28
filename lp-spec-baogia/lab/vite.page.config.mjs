// Cấu hình Vite cho TRANG BỌC viewer CDE (src/page.ts) → page/ : lab-page.js (IIFE) + lab-page.css + lab.html + dữ liệu + lõi + logo.
// Chạy: npx vite build -c vite.page.config.mjs   (rồi node tools/chep_trang.mjs để đưa vào bản dựng viewer/app/lab/)
import { defineConfig } from 'vite';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const here = path.dirname(fileURLToPath(import.meta.url));
const skillRoot = path.resolve(here, '..');
const COPY = [
  { from: path.join(here, 'src', 'page.html'), to: 'lab.html' },
  { from: path.join(here, 'data', 'da1-lab.js'), to: 'data/da1-lab.js' },
  { from: path.join(skillRoot, 'web', 'data', 'da1.js'), to: 'data/da1.js' },
  { from: path.join(skillRoot, 'web', 'core', 'bao-gia-core.js'), to: 'core/bao-gia-core.js' },
  { from: path.join(skillRoot, 'assets', 'logo-ngang.png'), to: 'assets/logo-ngang.png' }
];

export default defineConfig({
  root: here,
  publicDir: false,
  plugins: [{
    name: 'lp-lab-page-copy',
    apply: 'build',
    closeBundle() {
      const outDir = path.join(here, 'page');
      for (const item of COPY) {
        if (!fs.existsSync(item.from)) { throw new Error('Thiếu tệp để chép: ' + item.from); }
        const dest = path.join(outDir, item.to);
        fs.mkdirSync(path.dirname(dest), { recursive: true });
        fs.copyFileSync(item.from, dest);
      }
    }
  }],
  build: {
    target: 'es2020',
    outDir: 'page',
    emptyOutDir: true,
    cssCodeSplit: false,
    sourcemap: false,
    lib: {
      entry: path.join(here, 'src', 'page.ts'),
      name: 'LPLabPage',
      formats: ['iife'],
      fileName: () => 'lab-page.js',
      cssFileName: 'lab-page'
    }
  }
});
