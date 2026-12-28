// Cấu hình Vite cho lab.
// - `npm run dev`: mở dev.html (module script, HMR). Hai tệp lõi báo giá và dữ liệu dự án nằm ở ../web
//   nên được phục vụ qua một middleware nhỏ (không chép, không sửa).
// - `npm run build`: library mode, một bundle IIFE (script cổ điển) ra dist/lab.js + dist/lab.css,
//   rồi chép vỏ index.html, dữ liệu, lõi báo giá và logo vào dist/ để mở bằng file:// là chạy.
import { defineConfig } from 'vite';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const here = path.dirname(fileURLToPath(import.meta.url));
const skillRoot = path.resolve(here, '..');

/** Các tệp chép nguyên vào dist/ sau khi bundle xong (đích tương đối trong dist). */
const COPY = [
  { from: path.join(here, 'index.html'), to: 'index.html' },
  { from: path.join(here, 'data', 'da1-lab.js'), to: 'data/da1-lab.js' },
  { from: path.join(skillRoot, 'web', 'data', 'da1.js'), to: 'data/da1.js' },
  { from: path.join(skillRoot, 'web', 'core', 'bao-gia-core.js'), to: 'core/bao-gia-core.js' },
  { from: path.join(skillRoot, 'assets', 'logo-ngang.png'), to: 'assets/logo-ngang.png' }
];

/** Khi dev: ánh xạ URL /core/* và /data/da1.js về thư mục web của skill (chỉ đọc). */
const DEV_ALIAS = {
  '/core/bao-gia-core.js': path.join(skillRoot, 'web', 'core', 'bao-gia-core.js'),
  '/data/da1.js': path.join(skillRoot, 'web', 'data', 'da1.js'),
  '/assets/logo-ngang.png': path.join(skillRoot, 'assets', 'logo-ngang.png')
};

function copyShellPlugin() {
  return {
    name: 'lp-lab-copy-shell',
    apply: 'build',
    closeBundle() {
      const outDir = path.join(here, 'dist');
      for (const item of COPY) {
        if (!fs.existsSync(item.from)) {
          throw new Error('Thiếu tệp để chép vào dist: ' + item.from);
        }
        const dest = path.join(outDir, item.to);
        fs.mkdirSync(path.dirname(dest), { recursive: true });
        fs.copyFileSync(item.from, dest);
      }
    }
  };
}

function devAliasPlugin() {
  return {
    name: 'lp-lab-dev-alias',
    apply: 'serve',
    configureServer(server) {
      server.middlewares.use((req, res, next) => {
        const url = (req.url || '').split('?')[0];
        const file = DEV_ALIAS[url];
        if (!file) { next(); return; }
        if (!fs.existsSync(file)) { res.statusCode = 404; res.end('Không thấy ' + file); return; }
        const ext = path.extname(file);
        res.setHeader('Content-Type', ext === '.png' ? 'image/png' : 'text/javascript; charset=utf-8');
        fs.createReadStream(file).pipe(res);
      });
    }
  };
}

export default defineConfig({
  root: here,
  publicDir: false,
  plugins: [devAliasPlugin(), copyShellPlugin()],
  server: { host: '127.0.0.1', port: 5174 },
  build: {
    target: 'es2020',
    outDir: 'dist',
    emptyOutDir: true,
    cssCodeSplit: false,
    sourcemap: false,
    chunkSizeWarningLimit: 2000,
    lib: {
      entry: path.join(here, 'src', 'main.ts'),
      name: 'LPLab',
      formats: ['iife'],
      fileName: () => 'lab.js',
      cssFileName: 'lab'
    }
  }
});
