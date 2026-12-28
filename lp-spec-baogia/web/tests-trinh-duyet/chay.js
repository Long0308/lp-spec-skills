// Chạy mọi bộ thử web (sáu bộ của báo giá + ba bộ lộ trình + ba bộ hình dạng dự án) trên Edge không đầu hoặc trong Node, song song, trên BẢN SAO của web/ trong thư mục tạm.
// Mốc của các bộ thử tính ở thuế 0 % và ở đơn giá hầm = đơn giá chung (Excel 22/12) nên bản sao đặt VAT = 0, trạng thái "Chờ chốt", đơn giá riêng của khối
// bằng đơn giá chung, tỷ lệ phòng kỹ thuật 0 % (web/core/test-helpers.js); mặc định thật (thuế 8 %, hầm 17.000 đ/m²) có test riêng ở web/core và ở ba bộ hình dạng dự án.
//   node web/tests-trinh-duyet/chay.js      (khoảng 1–2 phút; mã thoát 1 nếu có bộ đỏ)
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { spawn } = require('node:child_process');

const skill = path.resolve(__dirname, '../..');
const { neutralizeBlockPrices } = require(path.join(skill, 'web', 'core', 'test-helpers.js'));
const work = fs.mkdtempSync(path.join(os.tmpdir(), 'lpbg-web-'));

/** Bản sao của web/, lõi Python và kịch bản Excel trong `dir`; `zeroVat` đặt VAT của da1 về 0 (mốc cũ tính ở thuế 0 %). */
function makeCopy(dir, zeroVat) {
  fs.cpSync(path.join(skill, 'web'), path.join(dir, 'web'), { recursive: true, filter: (p) => !p.includes('tests-trinh-duyet') });
  fs.mkdirSync(path.join(dir, 'core'));
  fs.cpSync(path.join(skill, 'core', 'lp_baogia'), path.join(dir, 'core', 'lp_baogia'), { recursive: true, filter: (p) => !p.includes('__pycache__') });
  // kịch bản đo trên Excel thật (các bộ chong_excel_*, thu_lo_trinh.js, thu_hinh_dang.js đọc): chép vào bản sao để bộ thử chạy trên đúng bản sao đó
  fs.mkdirSync(path.join(dir, 'du_an'));
  fs.readdirSync(path.join(skill, 'du_an')).filter((f) => f.endsWith('_kich_ban.json')).forEach((f) => fs.copyFileSync(path.join(skill, 'du_an', f), path.join(dir, 'du_an', f)));
  if (!zeroVat) { return; }
  const dataFile = path.join(dir, 'web', 'data', 'da1.js');
  const text = fs.readFileSync(dataFile, 'utf8');
  const m = /^([\s\S]*?var d = )([\s\S]*?)(;\r?\n\s*if \(typeof module[\s\S]*)$/.exec(text);
  if (!m) throw new Error('Không đọc được khung tệp dữ liệu da1.js của bản sao');
  const data = JSON.parse(m[2]);
  data.don_gia.VAT.gia_tri = 0;
  data.don_gia.VAT.trang_thai = 'Chờ chốt';
  neutralizeBlockPrices(data);
  fs.writeFileSync(dataFile, m[1] + JSON.stringify(data, null, 2).replace(/\n/g, '\n  ') + m[3]);
}
makeCopy(work, true);
// ba bộ về HÌNH DẠNG dự án so với số Excel ở thuế THẬT (8 % của da1): chạy trên bản sao không đặt VAT = 0
const workReal = path.join(work, 'that');
fs.mkdirSync(workReal);
makeCopy(workReal, false);
// (chong_excel_lo_trinh.js và thu_lo_trinh.js cũng so ô tiền TONG1…TONGn của kịch bản LO_TRINH với số Excel của dữ liệu mặc định thật)
const REAL_VAT = new Set(['chong_python_hinh_dang.js', 'chong_excel_tien.js', 'thu_hinh_dang.js', 'chong_excel_lo_trinh.js', 'thu_lo_trinh.js']);

const SUITES = ['kiem_dom.js', 'chong_python.js', 'thu_tuong_tac.js', 'thu_hai_ban.js', 'thu_mep_chot.js', 'thu_readme.js', 'chong_excel_lo_trinh.js', 'thu_lo_trinh.js', 'chong_python_ham_web.js', 'chong_python_hinh_dang.js', 'chong_excel_tien.js', 'thu_hinh_dang.js'];
const envFor = (dir) => ({ ...process.env, SKILL_DIR: dir.replace(/\\/g, '/'), OUT_DIR: path.join(dir, 'out'), PYTHONIOENCODING: 'utf-8', PYTHONDONTWRITEBYTECODE: '1' });
const env = envFor(work);
const envReal = envFor(workReal);

function run(name) {
  return new Promise((resolve) => {
    const child = spawn(process.execPath, [path.join(__dirname, name)], { env: REAL_VAT.has(name) ? envReal : env });
    let out = '';
    child.stdout.on('data', (d) => { out += d; });
    child.stderr.on('data', (d) => { out += d; });
    child.on('close', (code) => resolve({ name, code, out }));
  });
}

Promise.all(SUITES.map(run)).then((results) => {
  let bad = 0;
  for (const r of results) {
    const lines = r.out.trim().split(/\r?\n/);
    const fails = lines.filter((l) => /^FAIL|LỆCH ca|Error/.test(l)).slice(0, 5);
    const last = lines.filter((l) => /TỔNG|PASS|ĐẠT|khớp/.test(l)).pop() || lines.pop() || '';
    const ok = r.code === 0 && fails.length === 0;
    if (!ok) bad += 1;
    console.log(`${ok ? 'XANH' : 'ĐỎ  '} ${r.name.padEnd(18)} ${last.trim()}`);
    fails.forEach((l) => console.log('       ' + l));
  }
  console.log('KẾT QUẢ: ' + (bad ? `CHƯA ĐẠT — ${bad} bộ đỏ` : 'ĐẠT'));
  // dọn bản sao tạm: Edge có thể còn giữ tệp vài giây; không dọn được thì để hệ điều hành dọn, không tính là lỗi
  try { fs.rmSync(work, { recursive: true, force: true, maxRetries: 10, retryDelay: 300 }); } catch (e) { console.log('Chưa dọn được ' + work); }
  process.exit(bad ? 1 : 0);
});
