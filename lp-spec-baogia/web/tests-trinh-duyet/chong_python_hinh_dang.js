'use strict';
// Đối chiếu chéo HÌNH DẠNG dự án: lõi JS (computeAllOptions, computeQuote, computeFloorBreakdown) so với mô hình tổng của
// core/lp_baogia/calibration.py trên nhiều dự án SINH NGẪU NHIÊN có hạt giống cố định: 1–5 phương án, 1–6 hệ cơ điện, 1–5 khối, 1–3 tháp,
// mã hệ và tên khối khác nhau từng ca, phương án nào có phối hợp / giảm trừ cũng ngẫu nhiên.
// Một phần dự án có đơn giá cơ điện riêng theo khối (gia_rieng_khoi) và/hoặc tỷ lệ phòng kỹ thuật theo khu vực (ty_le_phong_kt), cả khối có số chốt riêng.
// Một phần dự án có chi phí theo gói (chi_phi_goi + một mục loại "goi"): 1–2 dòng, mã số lượng và mã giá đặt tên khác nhau từng ca (bộ sinh số riêng, không làm lệch
// dãy số ngẫu nhiên của các chiều còn lại); tổng các tầng + mục trục đứng + mục gói phải bằng tổng báo giá.
// Một phần phương án khai riêng `truc_dung` (trục đứng tách khỏi phối hợp) và/hoặc `khoi` (chỉ dựng một số khối, có thể kèm bản vẽ combine): bộ sinh số riêng.
// Mỗi dự án tính hai lần: đơn giá mặc định và sau khi đổi giá MỘT ô (một hệ chung, một giá riêng của khối hoặc một tỷ lệ phòng kỹ thuật).
//   node web/tests-trinh-duyet/chong_python_hinh_dang.js [hạt giống] [số dự án]      (mặc định 20261223, 300)
const { execFileSync } = require('node:child_process');
const path = require('node:path');
const SK = (process.env.SKILL_DIR || path.resolve(__dirname, '../..')).replace(/\\/g, '/');
const Core = require(process.env.CORE_PATH || (SK + '/web/core/bao-gia-core.js'));

const SEED = Number(process.argv[2] || 20261223);
const COUNT = Number(process.argv[3] || 300);

function rng(seed) {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6D2B79F5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}
const R = rng(SEED);
const int = (lo, hi) => lo + Math.floor(R() * (hi - lo + 1));
const chance = (p) => R() < p;
const R2 = rng((SEED ^ 0x5bd1e995) >>> 0);   // dãy riêng cho chi phí theo gói
const R3 = rng((SEED ^ 0x27d4eb2f) >>> 0);   // dãy riêng cho truc_dung và phạm vi khối của phương án (không làm lệch các chiều khác)
const int3 = (lo, hi) => lo + Math.floor(R3() * (hi - lo + 1));
const chance3 = (p) => R3() < p;
const int2 = (lo, hi) => lo + Math.floor(R2() * (hi - lo + 1));
const chance2 = (p) => R2() < p;
function sample(list, n) {
  const pool = list.slice();
  const out = [];
  while (out.length < n) { out.push(pool.splice(int(0, pool.length - 1), 1)[0]); }
  return out;
}

const SYSTEM_POOL = ['CT', 'TG', 'CC', 'DI', 'DN', 'HV', 'QL', 'ZZ'];
const SYSTEM_LABELS = ['Cấp thoát nước', 'ĐHKK và thông gió', 'Phòng cháy chữa cháy', 'Điện', 'Điện nhẹ', 'Hơi', 'Khí', 'Khác'];
const BLOCK_POOL = ['Hầm', 'Tầng hầm', 'Chân đế', 'Thương mại', 'Văn phòng', 'Thân tháp', 'Mái', 'Khu kỹ thuật', 'Sân thượng', 'Bãi xe', 'Sảnh', 'Tháp 1'];
const LETTERS = 'ABCDEFGHIJK';

/** Vai trò khối theo ĐÚNG quy tắc của bộ xuất: đế và tháp do dự án khai, trước chúng là hầm, sau chúng là mái, còn lại là khác. */
function assignRoles(n) {
  const roles = [];
  for (let i = 0; i < n; i++) { roles.push('khac'); }
  const tower = chance(0.85) ? int(0, n - 1) : -1;
  let podium = chance(0.65) ? int(0, n - 1) : -1;
  if (podium === tower) { podium = -1; }
  if (tower >= 0) { roles[tower] = 'thap'; }
  if (podium >= 0) { roles[podium] = 'de'; }
  const anchors = [tower, podium].filter((x) => x >= 0);
  if (anchors.length) {
    const lo = Math.min.apply(null, anchors);
    const hi = Math.max.apply(null, anchors);
    for (let i = 0; i < n; i++) {
      if (roles[i] === 'khac') { roles[i] = i < lo ? 'ham' : (i > hi ? 'mai' : 'khac'); }
    }
  }
  return roles;
}

function price(ten, value, dvt) { return { ten, gia_tri: value, dvt: dvt || 'đ/m² sàn', trang_thai: 'GIẢ ĐỊNH' }; }

function genProject(index) {
  const nOpt = int(1, 5);
  const nSys = int(1, 6);
  const nBlk = int(1, 5);
  const nTower = int(1, 3);
  const sysCodes = sample(SYSTEM_POOL, nSys);
  const blockNames = sample(BLOCK_POOL, nBlk);
  const roles = assignRoles(nBlk);
  const towers = [];
  for (let t = 0; t < nTower; t++) { towers.push({ ten: String.fromCharCode(65 + t), truong: 'can_' + String.fromCharCode(97 + t) }); }
  const hasPodiumOrTower = roles.some((r) => r === 'de' || r === 'thap');
  const phuongAn = [];
  for (let k = 1; k <= nOpt; k++) {
    phuongAn.push({ so: k, ten: 'Phương án ' + k + ' thử', mo_ta: 'Mô tả ' + k, phoi_hop: chance(0.4), giam_tru: hasPodiumOrTower && chance(0.4) });
  }
  phuongAn.forEach((pa) => {
    if (chance3(0.5)) { pa.truc_dung = chance3(0.5); }   // khai riêng: trục đứng có thể khác phối hợp
    if (pa.phoi_hop && pa.giam_tru && chance3(0.5)) { pa.phoi_hop_theo_ty_le = true; }   // bản vẽ combine chỉ tính trên phần có dựng
    // phạm vi khối: chỉ phương án không giảm trừ và không có trục đứng; bản vẽ combine (phoi_hop) vẫn được, tính trên các khối trong phạm vi
    if (nBlk >= 2 && !pa.giam_tru && !Core.optionVertical(pa) && chance3(0.6)) {
      const n = int3(1, nBlk - 1);
      const pool = blockNames.slice();
      const picked = [];
      while (picked.length < n) { picked.push(pool.splice(int3(0, pool.length - 1), 1)[0]); }
      pa.khoi = picked;
    }
  });
  const anyCombine = phuongAn.some((p) => p.phoi_hop || Core.optionVertical(p));
  const anyDeduct = phuongAn.some((p) => p.giam_tru);

  const tang = [];
  blockNames.forEach((name, b) => {
    const floors = int(1, 4);
    const groups = int(1, floors);
    for (let i = 0; i < floors; i++) {
      const area = int(3, 60) * 100;
      const floor = { ten: 'T' + b + '-' + i, khoi: name, nhom: 'N' + b + '-' + (i % groups), dt_tmdv: chance(0.5) ? 0 : int(0, area * 0.6), dt_san: area };
      towers.forEach((t) => { floor[t.truong] = chance(0.3) ? 0 : int(1, 12); });
      tang.push(floor);
    }
  });

  const dg = { KT: price('Kiến trúc', int(5, 40) * 100), KC: price('Kết cấu', int(3, 30) * 100) };
  sysCodes.forEach((c) => { dg[c] = price('Hệ ' + c, int(1, 90) * 100); });
  if (anyCombine || chance(0.3)) {
    dg.XD = price('Xung đột', int(1, 15) * 100);
    dg.CB = price('Combine', int(1, 15) * 100);
    dg.TD = price('Trục đứng', int(1, 50) * 100000, 'đ/gói');
    dg.SL_TD = price('Số gói', int(1, 4), 'gói');
  }
  const towerRole = roles.indexOf('thap') >= 0;
  const podiumRole = roles.indexOf('de') >= 0;
  if (anyDeduct || chance(0.3)) {
    if (towerRole || chance(0.5)) {
      dg.LOAI_CAN = price('Số loại căn', int(1, 15), 'loại');
      dg.GIA_CAN = price('Giá loại căn', chance(0.2) ? int(50, 400) * 1000000 : int(1, 20) * 10000, 'đ/loại'); // 20 % ca giảm trừ lớn hơn giá trị cơ điện: tỷ lệ tháp âm
      dg.COPY_CAN = price('Giá sao chép', int(1, 20) * 10000, 'đ/gói');
      dg.SL_COPY = price('Số gói sao chép', int(1, 4), 'gói');
    }
    if (podiumRole || chance(0.5)) { dg.K_THUE = price('Tỷ lệ giảm', int(5, 90) / 100, 'tỷ lệ'); }
  }
  if (chance(0.5)) { dg.PKT = price('Phòng kỹ thuật', chance(0.3) ? 0 : int(1, 20) * 100000, 'đ/gói'); }
  // đơn giá riêng theo khối và tỷ lệ phòng kỹ thuật: chỉ ở khối không phải đế, tháp (mô hình web và calibration.py cùng không hỗ trợ khối giảm trừ)
  const free = blockNames.map((n, i) => i).filter((i) => roles[i] !== 'de' && roles[i] !== 'thap');
  const giaRieng = [];
  const tyLe = [];
  if (free.length && chance(0.5)) {
    sample(free, int(1, Math.min(2, free.length))).forEach((b) => {
      const maHe = {};
      sysCodes.forEach((c) => { maHe[c] = c + '_X' + b; dg[c + '_X' + b] = price('Giá riêng ' + c + ' khối ' + b, int(1, 90) * 100); });
      const entry = { khoi: blockNames[b], ma_he: maHe, ma_cong: 'MEP_X' + b, ma_so_chot: null };
      if (chance(0.6)) { entry.ma_so_chot = 'MEP_X' + b + '_CHOT'; dg[entry.ma_so_chot] = price('Số chốt riêng khối ' + b, sysCodes.reduce((s, c) => s + dg[maHe[c]].gia_tri, 0) + (chance(0.3) ? 100 : 0)); }
      giaRieng.push(entry);
    });
  }
  if (free.length && chance(0.5)) {
    sample(free, int(1, Math.min(2, free.length))).forEach((b) => {
      const groups = Array.from(new Set(tang.filter((f) => f.khoi === blockNames[b]).map((f) => f.nhom)));
      groups.forEach((g, k) => {
        if (!chance(0.7)) { return; }
        const code = 'K_PKT_' + b + '_' + k;
        dg[code] = price('Tỷ lệ phòng kỹ thuật ' + g, int(0, 60) / 100, 'tỷ lệ');
        tyLe.push({ khoi: blockNames[b], nhom: g, ma: code });
      });
    });
    if (tyLe.length && !dg.PKT) { dg.PKT = price('Phòng kỹ thuật', chance(0.5) ? 0 : int(1, 20) * 100000, 'đ/gói'); }
  }
  dg.VAT = price('Thuế GTGT', 0.08, 'tỷ lệ');
  dg.VAT_MAX = price('Thuế tối đa', 0.2, 'tỷ lệ');
  if (chance(0.5)) { dg.MEP_CHOT = price('Số chốt', sysCodes.reduce((s, c) => s + dg[c].gia_tri, 0)); }

  const muc = [{ ma: 'A', loai: 'kien_truc', ten: 'MỤC A THỬ' }];
  blockNames.forEach((name, b) => { muc.push({ ma: LETTERS[b + 1], loai: 'co_dien', ten: 'MỤC ' + LETTERS[b + 1] + ' THỬ', khoi: name }); });
  if (anyCombine || chance(0.3)) { muc.push({ ma: LETTERS[nBlk + 1], loai: 'truc_dung', ten: 'MỤC TRỤC ĐỨNG THỬ' }); }

  const out = {
    ma: 'bd' + index, ten: 'DỰ ÁN SINH SỐ ' + index, dia_diem: 'thử', lod: 'LOD 300', nguon_dien_tich: 'thử',
    khoi: blockNames.map((name, b) => ({ ten: name, vai_tro: roles[b] })),
    thap: towers,
    tang,
    he_co_dien: sysCodes.map((c) => ({ ma: c, ten: 'Layout - ' + c + ' modeling', nhan: SYSTEM_LABELS[SYSTEM_POOL.indexOf(c)] })),
    don_gia: dg,
    muc,
    ten_muc: {},
    phuong_an: phuongAn,
    phuong_an_goc: int(1, nOpt),
    lich_thanh_toan: [
      { dot: 1, noi_dung: 'Tạm ứng', loai: 'Tạm ứng', nguong_thuc_hien: 0, ty_le: 0.3 },
      { dot: 2, noi_dung: 'Hoàn thành', loai: 'Thanh toán', nguong_thuc_hien: 1, ty_le: 0.7 }
    ],
    ghi_chu_lich: ''
  };
  if (giaRieng.length) { out.gia_rieng_khoi = giaRieng; }
  if (tyLe.length) { out.ty_le_phong_kt = tyLe; }
  if (chance2(0.45)) {
    const lines = [];
    for (let k = 1; k <= int2(1, 2); k++) {
      const qty = 'SLG' + index + 'X' + k;
      const unitPrice = 'GG' + index + 'X' + k;
      dg[qty] = price('Số lượng gói ' + k, chance2(0.15) ? 0 : int2(1, 9), 'bộ');
      dg[unitPrice] = price('Giá gói ' + k, int2(1, 80) * 1000000, 'đ/bộ');
      lines.push({ ten: 'Gói thiết bị ' + k, dvt: 'bộ', ma_sl: qty, ma_gia: unitPrice });
    }
    out.chi_phi_goi = { ten: 'GÓI THỬ ' + index, dong: lines };
    out.muc.push({ ma: LETTERS[nBlk + 2], loai: 'goi', ten: 'MỤC GÓI THỬ' });
  }
  return out;
}

// ---- sinh và đối chiếu
const cases = [];
for (let i = 0; i < COUNT; i++) {
  const base = genProject(i);
  const changed = JSON.parse(JSON.stringify(base));
  // ô đổi giá: một hệ chung, hoặc (nếu có) một đơn giá riêng của khối, hoặc một tỷ lệ phòng kỹ thuật
  const pool = base.he_co_dien.map((h) => h.ma);
  (base.gia_rieng_khoi || []).forEach((o) => Object.keys(o.ma_he).forEach((s) => pool.push(o.ma_he[s])));
  (base.ty_le_phong_kt || []).forEach((r) => pool.push(r.ma));
  ((base.chi_phi_goi && base.chi_phi_goi.dong) || []).forEach((d) => pool.push(d.ma_sl, d.ma_gia));
  const target = pool[int(0, pool.length - 1)];
  changed.don_gia[target].gia_tri = base.don_gia[target].dvt === 'tỷ lệ' ? Math.min(1, Math.round((base.don_gia[target].gia_tri + int(1, 30) / 100) * 100) / 100) : base.don_gia[target].gia_tri + int(1, 30) * 100;
  cases.push({ base, changed, target });
}
const py = execFileSync('py', ['-3.13', path.join(__dirname, 'chong_python_hinh_dang.py')], {
  input: JSON.stringify(cases.reduce((acc, c) => acc.concat([c.base, c.changed]), [])), encoding: 'utf8', maxBuffer: 1 << 27
});
const ref = JSON.parse(py);

let bad = 0;
const hist = { options: {}, systems: {}, blocks: {}, towers: {}, deduct: 0, combine: 0, tech: 0, negRatio: 0, noPodium: 0, noTower: 0, roles: {}, own: 0, rates: 0, both: 0, chot: 0, pack: 0, packZero: 0, riserSplit: 0, scope: 0, scopeCombine: 0 };
const bump = (m, k) => { m[k] = (m[k] || 0) + 1; };
const lines = [];

function compare(label, project, prices, expected) {
  const quotes = Core.computeAllOptions(project, prices);
  const diffs = [];
  quotes.forEach((q) => {
    const want = expected[String(q.option)];
    if (!(Math.abs(q.subtotal - want) < 1)) { diffs.push(`${label} PA${q.option}: js=${q.subtotal} py=${want}`); }
    if (!(Math.abs(q.total - q.subtotal * (1 + 0.08)) < 1e-6 * Math.max(1, Math.abs(q.total)))) { diffs.push(`${label} PA${q.option}: tổng gồm VAT ${q.total} ≠ trước thuế × 1,08`); }
    // tổng các tầng + mục trục đứng + mục chi phí theo gói (hai mục không chia về tầng) = tổng báo giá (cùng phương án)
    const floors = Core.computeFloorBreakdown(project, prices, q.option).reduce((s, f) => s + f.total, 0);
    const unfloored = q.sections.filter((sec) => [Core.SECTION_KIND.VERTICAL, Core.SECTION_KIND.PACKAGE].indexOf(project.muc.find((m) => m.ma === sec.code).loai) >= 0).reduce((s, sec) => s + sec.total, 0);
    if (!(Math.abs(floors + unfloored - q.subtotal) < 1)) { diffs.push(`${label} PA${q.option}: tầng + trục đứng + gói ${floors + unfloored} ≠ tổng ${q.subtotal}`); }
    if (q.ratios.podium < 0 || q.ratios.tower < 0) { hist.negRatio += 1; }
  });
  if (quotes.length !== Object.keys(expected).length) { diffs.push(`${label}: ${quotes.length} phương án, mô hình có ${Object.keys(expected).length}`); }
  return diffs;
}

cases.forEach((c, i) => {
  const p = c.base;
  const problems = Core.validateProject(p);
  const diffs = problems.map((e) => 'validateProject: ' + e);
  if (!problems.length) {
    diffs.push.apply(diffs, compare('mặc định', p, undefined, ref[2 * i]));
    // đổi giá một hệ: hai đường — đổi trong dữ liệu (đối chiếu Python) và đè qua tham số prices của lõi (phải ra cùng số)
    diffs.push.apply(diffs, compare('đổi giá ' + c.target + ' trong dữ liệu', c.changed, undefined, ref[2 * i + 1]));
    diffs.push.apply(diffs, compare('đè giá ' + c.target + ' qua prices', p, { [c.target]: c.changed.don_gia[c.target].gia_tri }, ref[2 * i + 1]));
  }
  bump(hist.options, p.phuong_an.length); bump(hist.systems, p.he_co_dien.length); bump(hist.blocks, p.khoi.length); bump(hist.towers, p.thap.length);
  if (p.phuong_an.some((x) => x.giam_tru)) { hist.deduct += 1; }
  if (p.phuong_an.some((x) => x.phoi_hop)) { hist.combine += 1; }
  if (p.phuong_an.some((x) => typeof x.truc_dung === 'boolean' && x.truc_dung !== x.phoi_hop)) { hist.riserSplit += 1; }
  if (p.phuong_an.some((x) => x.khoi)) { hist.scope += 1; if (p.phuong_an.some((x) => x.khoi && x.phoi_hop)) { hist.scopeCombine += 1; } }
  if (p.don_gia.PKT && p.don_gia.PKT.gia_tri > 0) { hist.tech += 1; }
  if (!p.khoi.some((b) => b.vai_tro === 'de')) { hist.noPodium += 1; }
  if (!p.khoi.some((b) => b.vai_tro === 'thap')) { hist.noTower += 1; }
  if (p.gia_rieng_khoi) { hist.own += 1; if (p.gia_rieng_khoi.some((o) => o.ma_so_chot)) { hist.chot += 1; } }
  if (p.ty_le_phong_kt) { hist.rates += 1; }
  if (p.chi_phi_goi) { hist.pack += 1; if (p.chi_phi_goi.dong.some((d) => p.don_gia[d.ma_sl].gia_tri === 0)) { hist.packZero += 1; } }
  if (p.gia_rieng_khoi && p.ty_le_phong_kt && p.ty_le_phong_kt.some((r) => p.gia_rieng_khoi.some((o) => o.khoi === r.khoi))) { hist.both += 1; }
  p.khoi.forEach((b) => bump(hist.roles, b.vai_tro));
  if (diffs.length) { bad += 1; if (bad <= 6) { lines.push('LỆCH ca ' + i + ' (' + p.ma + '): ' + diffs.slice(0, 4).join('; ')); } }
});

lines.forEach((l) => console.log(l));
console.log(`Đối chiếu ${COUNT} dự án sinh ngẫu nhiên (hạt giống ${SEED}), mỗi dự án 3 lần tính (mặc định; đổi giá một hệ trong dữ liệu; đè giá qua prices): ${COUNT - bad} khớp, ${bad} lệch.`);
console.log('Độ phủ: số phương án ' + JSON.stringify(hist.options) + ' · số hệ ' + JSON.stringify(hist.systems) + ' · số khối ' + JSON.stringify(hist.blocks) + ' · số tháp ' + JSON.stringify(hist.towers));
console.log(`Có đơn giá riêng theo khối ${hist.own} (có số chốt riêng ${hist.chot}), có tỷ lệ phòng kỹ thuật ${hist.rates}, cả hai ở cùng một khối ${hist.both}, có chi phí theo gói ${hist.pack} (số lượng 0 ở ${hist.packZero})`);
console.log(`Có phương án giảm trừ ${hist.deduct}, có phối hợp ${hist.combine}, trục đứng khác phối hợp ${hist.riserSplit}, phương án theo khối ${hist.scope} (kèm bản vẽ combine ${hist.scopeCombine}), có phòng kỹ thuật > 0 ${hist.tech}, tỷ lệ âm ${hist.negRatio} lần tính, không có khối đế ${hist.noPodium}, không có khối tháp ${hist.noTower}; vai trò khối ${JSON.stringify(hist.roles)}`);
// độ phủ tối thiểu: mỗi giá trị của mỗi chiều phải xuất hiện đủ nhiều lần, không thì phép đối chiếu chưa chạm hết hình dạng
const thin = [];
[['phương án', hist.options, 5], ['hệ', hist.systems, 6], ['khối', hist.blocks, 5], ['tháp', hist.towers, 3]].forEach(([name, h, max]) => {
  for (let v = 1; v <= max; v++) { if ((h[v] || 0) < 5) { thin.push(name + ' = ' + v + ' chỉ ' + (h[v] || 0) + ' ca'); } }
});
[['đơn giá riêng theo khối', hist.own], ['tỷ lệ phòng kỹ thuật', hist.rates], ['cả hai ở cùng khối', hist.both], ['chi phí theo gói', hist.pack], ['trục đứng khác phối hợp', hist.riserSplit], ['phương án theo khối kèm bản vẽ combine', hist.scopeCombine]].forEach(([name, n]) => { if (n < 20) { thin.push(name + ' chỉ ' + n + ' ca'); } });
if (COUNT >= 200 && thin.length) { console.log('THIẾU ĐỘ PHỦ: ' + thin.join('; ')); }
process.exit(bad || (COUNT >= 200 && thin.length) ? 1 : 0);
