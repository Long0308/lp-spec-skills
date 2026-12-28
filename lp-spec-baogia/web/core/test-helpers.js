'use strict';
// Dùng chung cho các bộ thử (KHÔNG phải một phần của lõi, trang không nạp tệp này).
//
// neutralizeBlockPrices: đưa dữ liệu dự án về cấu hình ĐO TRÊN EXCEL NGÀY 22/12/2026, trước khi anh Long đổi giá (23/12): giá mô hình của ngày 22/12
// (KT 2.500; bốn hệ 4.000 + 3.000 + 4.000 + 2.000 = 13.000 đ/m²; xung đột XD 2.500 và bản vẽ combine CB 2.000 tính riêng), đơn giá cơ điện riêng của khối = đơn giá chung, tỷ lệ phòng kỹ thuật = 0,
// số chốt riêng = tổng các hệ chung, và KHÔNG có chi phí theo gói (số lượng = 0). Các mốc cũ vẫn đúng ở cấu hình này
// (và chứng minh đơn giá riêng, tỷ lệ phòng kỹ thuật, dòng chi phí theo gói ở mức trung tính không làm đổi số nào).
// Số của dữ liệu mặc định MỚI (KT 4.000, bốn hệ 25.000, hầm 25.000 + phòng kỹ thuật 30 %, gói 4 người × 170.000.000 đ) đọc thẳng từ kịch bản Excel
// (du_an/<mã>_kich_ban.json) và có bộ thử riêng.
const PRICES_2212 = Object.freeze({ KT: 2500, P: 4000, M: 3000, F: 4000, E: 2000, MEP_CHOT: 13000, XD: 2500, CB: 2000 });
// Nhãn trạng thái của bốn hệ ngày 22/12 ("Suy từ hợp đồng cũ"); từ 23/12 là "GIẢ ĐỊNH". Bộ thử trình duyệt cần một ô nhãn "Suy từ…" để kiểm màu nhãn.
const STATUS_2212 = Object.freeze({ P: 'Suy từ hợp đồng cũ', M: 'Suy từ hợp đồng cũ', F: 'Suy từ hợp đồng cũ', E: 'Suy từ hợp đồng cũ' });

/** Chỉ phần "khối dùng đơn giá chung": đơn giá riêng của khối = đơn giá chung, số chốt riêng = tổng các hệ chung, tỷ lệ phòng kỹ thuật = 0. Giữ nguyên giá mô hình và gói. */
function neutralizeOwnPrices(project) {
  const dg = project.don_gia;
  const systems = (project.he_co_dien || []).map((s) => s.ma);
  (project.gia_rieng_khoi || []).forEach((own) => {
    Object.keys(own.ma_he).forEach((sys) => { dg[own.ma_he[sys]].gia_tri = dg[sys].gia_tri; });
    if (own.ma_so_chot) { dg[own.ma_so_chot].gia_tri = systems.reduce((t, s) => t + dg[s].gia_tri, 0); }
  });
  (project.ty_le_phong_kt || []).forEach((r) => { dg[r.ma].gia_tri = 0; });
  return project;
}

/** Dáng phương án trước 25/12/2026: phương án chỉ dựng một số khối trở lại dựng mọi khối, là phương án DUY NHẤT có phối hợp và trục đứng (bỏ cờ `truc_dung`
 * khai riêng để trục đứng đi cùng phối hợp), dùng số lượng gói chung. Giữ các mốc và logic phối hợp được thử. */
function restoreCoordination(project) {
  if (!project.phuong_an.some((pa) => pa.khoi !== undefined)) { return project; }
  project.phuong_an.forEach((pa) => {
    delete pa.truc_dung;
    if (pa.khoi === undefined) { pa.phoi_hop = false; return; }
    delete pa.khoi;
    delete pa.ma_sl_rieng;
    pa.phoi_hop = true;
  });
  return project;
}

/** Đưa về cấu hình đo trên Excel 22/12: giá mô hình 22/12, khối dùng đơn giá chung, phòng kỹ thuật 0 %, không có chi phí theo gói. */
function neutralizeBlockPrices(project) {
  restoreCoordination(project);
  const dg = project.don_gia;
  Object.keys(PRICES_2212).forEach((code) => { if (dg[code]) { dg[code].gia_tri = PRICES_2212[code]; } });
  Object.keys(STATUS_2212).forEach((code) => { if (dg[code]) { dg[code].trang_thai = STATUS_2212[code]; } });
  neutralizeOwnPrices(project);
  ((project.chi_phi_goi && project.chi_phi_goi.dong) || []).forEach((d) => { dg[d.ma_sl].gia_tri = 0; });
  return project;
}

const fs = require('node:fs');
const path = require('node:path');

/** Kịch bản nghiệm thu đo trên Excel thật (du_an/<mã>_kich_ban.json); KICH_BAN_DIR đổi thư mục. */
function loadScenarios(code) {
  const dir = process.env.KICH_BAN_DIR || path.join(__dirname, '..', '..', 'du_an');
  return JSON.parse(fs.readFileSync(path.join(dir, code + '_kich_ban.json'), 'utf8')).kich_ban;
}

module.exports = { neutralizeBlockPrices, restoreCoordination, neutralizeOwnPrices, loadScenarios };
