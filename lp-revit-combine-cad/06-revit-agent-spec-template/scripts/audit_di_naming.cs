// AUDIT QUY CÁCH ĐẶT TÊN DI_ (Guide_02 mục 6 · Guide_04 · Guide_07 — Hướng dẫn BIM của Bộ Xây dựng mục 3.3.4) — dán vào mcp send_code_to_revit.
// CHỈ ĐỌC. Mỗi nhóm đối tượng: tổng · có tiền tố DI_ · còn tiền tố cũ · có ký tự ngoài chuẩn · sai mẫu tên.
// Đổi chuẩn: sửa PREFIX / OLD / các regex RX_* dưới đây.
int MAXLIST = 5; string PREFIX = "DI_";
var OLD = new[] { "OLD_", "OLD-", "LPO_" }   /* tiền tố cũ trước khi chuyển sang DI_ — đổi theo đơn vị của bạn */;
// Hướng dẫn BIM của Bộ Xây dựng mục 3.3.4a: a-z A-Z 0-9 - _ ; dấu '.' được nới cho cỡ (2.5mm) và đuôi độ co (_w0.7)
var RX_CHAR = new System.Text.RegularExpressions.Regex(@"^[A-Za-z0-9_\-\.]+$");
var RX_TEXT = new System.Text.RegularExpressions.Regex(@"^DI_Text_(?:[A-Za-z][A-Za-z0-9]*_)?\d+\.\d+mm_[A-Za-z0-9]+(?:_bold)?(?:_w0\.\d+)?$");
var RX_DIM = new System.Text.RegularExpressions.Regex(@"^DI_Dimension_[A-Za-z]+_\d+(?:\.\d+)?mm$");
var RX_FILTER = new System.Text.RegularExpressions.Regex(@"^DI_VT_[A-Z0-9]+(?:_[A-Z0-9&\-]+)*$");

var sb = new System.Text.StringBuilder();
sb.AppendLine("AUDIT TÊN DI_ | " + document.Title + " | Revit " + document.Application.VersionNumber);
int tongLoi = 0;
// <TEN_TEP> — luật tên tệp (Guide_02 mục 1 + 3: ISO 19650-2 / TCVN 14177-2 Phụ lục B).
// scripts/test_ten_tep.ps1 tách ĐÚNG khối này ra chạy offline + phá thử — sửa khối thì chạy lại harness.
// Chỉ C# 5 (harness biên dịch bằng Add-Type của PowerShell 5.1): không $"", không ?.
Func<string, string, List<string>> kiemTenTep = (ten, duoi) => {
  var loi = new List<string>();
  var RX_KYTU = new System.Text.RegularExpressions.Regex(@"^[A-Za-z0-9_\-]+$");
  if (!RX_KYTU.IsMatch(ten)) loi.Add("ký tự ngoài A-Z 0-9 - _: [" + new string(ten.Where(c => !RX_KYTU.IsMatch(c.ToString())).Distinct().ToArray()).Replace(" ", "dấu cách") + "]");
  if (ten != ten.ToUpperInvariant()) loi.Add("có chữ thường — mã định danh viết HOA");
  var f = ten.Split('-');
  if (duoi == ".rte" || (f.Length > 1 && f[1] == "TPL")) {
    if (!System.Text.RegularExpressions.Regex.IsMatch(ten, @"^[A-Z]{2}-TPL-[A-Z]{3}-RVT\d{4}-R\d{2}$")) loi.Add("template phải theo CO-TPL-RO-RVT{năm}-R{xx}, VD DI-TPL-MEP-RVT2022-R00");
    return loi;
  }
  if (f.Length != 7) {
    loi.Add("cần 7 trường nối bằng '-' (PROJECT-ORIGINATOR-VOLUME-LEVEL-TYPE-ROLE-NUMBER), đang có " + f.Length + (ten.ToUpperInvariant().Contains("TPL") ? " — tên có TPL: nếu là template thì theo CO-TPL-RO-RVT{năm}-R{xx}" : ""));
    return loi;
  }
  string[] truong = { "PROJECT", "ORIGINATOR", "VOLUME", "LEVEL", "TYPE", "ROLE", "NUMBER" };
  string[] mau = {
    @"^[A-Z0-9]{3,}$",                         // mã dự án + gói thầu, VD PRJA01
    @"^[A-Z]{2}$",                             // công ty 2 chữ: DI · XX (không dùng mã 3 chữ)
    @"^[A-Z0-9]{2,3}$",                        // khu: T01 · T02 · ZZ
    @"^(?:[LB]\d{2}|GRF|RF|ZZ|MZ\d{0,2})$",    // tầng: L25 · B01 · GRF · RF · ZZ (nhiều tầng)
    @"^M3$",                                   // tệp mô hình = M3 (DR/SD là bản vẽ, không phải tệp .rvt)
    @"^(?:ARC|STR|MEP|CIV)$",                  // bộ môn — DG không có MEPF
    @"^\d{3}$" };                              // STT 3 số
  for (int i = 0; i < 7; i++)
    if (!System.Text.RegularExpressions.Regex.IsMatch(f[i], mau[i]))
      loi.Add(truong[i] + " = '" + f[i] + "' sai mẫu " + mau[i] + (i == 6 && System.Text.RegularExpressions.Regex.IsMatch(f[i], @"^\d{3}_R\d{2}$") ? " — hậu tố _Rxx chỉ dùng khi GỬI NGOÀI CDE, tệp trong CDE bỏ đi" : ""));
  return loi;
};
// </TEN_TEP>
// 0. Tên tệp — workshared thì lấy tên CENTRAL (bản local có đuôi _tênuser là bình thường).
string duongDan = document.PathName; bool theoCentral = false;
if (document.IsWorkshared) {
  try { var mp = document.GetWorksharingCentralModelPath(); if (mp != null) { duongDan = ModelPathUtils.ConvertModelPathToUserVisiblePath(mp); theoCentral = true; } }
  catch (Exception ex) { sb.AppendLine("    (không đọc được đường dẫn central: " + ex.Message + " — dùng PathName)"); }
}
if (string.IsNullOrEmpty(duongDan)) sb.AppendLine("■ Tên tệp: file CHƯA LƯU — bỏ qua");
else {
  string tenTep = System.IO.Path.GetFileNameWithoutExtension(duongDan), duoiTep = System.IO.Path.GetExtension(duongDan).ToLowerInvariant();
  if (document.IsFamilyDocument || (duoiTep != ".rvt" && duoiTep != ".rte")) sb.AppendLine("■ Tên tệp: " + tenTep + duoiTep + " — luật chỉ áp cho .rvt/.rte, bỏ qua");
  else {
    var lt = kiemTenTep(tenTep, duoiTep); tongLoi += lt.Count;
    sb.AppendLine("■ Tên tệp: " + tenTep + duoiTep + (theoCentral ? " (tên central)" : "") + " | lỗi " + lt.Count);
    foreach (var l in lt) sb.AppendLine("    " + l);
  }
}
Action<string, List<string>, System.Text.RegularExpressions.Regex> nhom = (ten, names, mau) => {
  var khongDI = names.Where(n => !n.StartsWith(PREFIX)).ToList();
  var cu = names.Where(n => OLD.Any(o => n.StartsWith(o))).ToList();
  var kyTu = names.Where(n => !RX_CHAR.IsMatch(n)).ToList();
  var saiMau = mau == null ? new List<string>() : names.Where(n => n.StartsWith(PREFIX) && !mau.IsMatch(n)).ToList();
  tongLoi += khongDI.Count + kyTu.Count + saiMau.Count;
  sb.AppendLine("■ " + ten + ": tổng " + names.Count + " | DI_ " + (names.Count - khongDI.Count) + " | chưa DI_ " + khongDI.Count + " (tiền tố cũ " + cu.Count + ") | ký tự ngoài chuẩn " + kyTu.Count + (mau == null ? "" : " | sai mẫu " + saiMau.Count));
  if (khongDI.Count > 0) sb.AppendLine("    chưa DI_: " + string.Join(" ; ", khongDI.Take(MAXLIST)) + (khongDI.Count > MAXLIST ? " …" : ""));
  if (kyTu.Count > 0) sb.AppendLine("    ký tự: " + string.Join(" ; ", kyTu.Take(MAXLIST).Select(n => n + " [" + new string(n.Where(c => !RX_CHAR.IsMatch(c.ToString())).Distinct().ToArray()) + "]")) + (kyTu.Count > MAXLIST ? " …" : ""));
  if (saiMau.Count > 0) sb.AppendLine("    sai mẫu: " + string.Join(" ; ", saiMau.Take(MAXLIST)) + (saiMau.Count > MAXLIST ? " …" : ""));
};
Func<Type, List<string>> ten = t => new FilteredElementCollector(document).OfClass(t).Select(e => e.Name).Distinct().OrderBy(n => n).ToList();

// 1. Family (bỏ family hệ thống: chỉ lấy Family nạp được)
var fams = new FilteredElementCollector(document).OfClass(typeof(Family)).Cast<Family>().Where(f => f.IsEditable).ToList();
nhom("Family (nạp được)", fams.Select(f => f.Name).OrderBy(n => n).ToList(), null);
sb.AppendLine("    chưa DI_ theo category: " + string.Join(" | ", fams.Where(f => !f.Name.StartsWith(PREFIX)).GroupBy(f => f.FamilyCategory != null ? f.FamilyCategory.Name : "?").OrderByDescending(g => g.Count()).Take(8).Select(g => g.Key + "=" + g.Count())));
// 2. View template
nhom("View template", new FilteredElementCollector(document).OfClass(typeof(View)).Cast<View>().Where(v => v.IsTemplate).Select(v => v.Name).OrderBy(n => n).ToList(), null);
// 3. Filter
nhom("Filter", ten(typeof(ParameterFilterElement)), RX_FILTER);
// 4. Kiểu chữ / dim
nhom("Kiểu chữ (TextNoteType)", ten(typeof(TextNoteType)), RX_TEXT);
nhom("Kiểu dim (Linear)", new FilteredElementCollector(document).OfClass(typeof(DimensionType)).Cast<DimensionType>().Where(d => d.StyleType == DimensionStyleType.Linear && !string.IsNullOrEmpty(d.Name)).Select(d => d.Name).Distinct().OrderBy(n => n).ToList(), RX_DIM);
// 5. Kiểu ống / ống gió / máng
nhom("Pipe Type", ten(typeof(Autodesk.Revit.DB.Plumbing.PipeType)), null);
nhom("Duct Type", ten(typeof(Autodesk.Revit.DB.Mechanical.DuctType)), null);
nhom("Cable Tray Type", ten(typeof(Autodesk.Revit.DB.Electrical.CableTrayType)), null);
// 6. Vật liệu hệ thống + system type
var sts = new FilteredElementCollector(document).OfClass(typeof(MEPSystemType)).Cast<MEPSystemType>().ToList();
var mats = new FilteredElementCollector(document).OfClass(typeof(Material)).Cast<Material>().ToDictionary(m => m.Id, m => m);
Func<Color, string> cs = c => c == null || !c.IsValid ? "-" : c.Red + "," + c.Green + "," + c.Blue;
var loiHe = new List<string>();
foreach (var s in sts) { if (s.LineColor == null || !s.LineColor.IsValid) { loiHe.Add(s.Name + ": không có màu"); continue; } Material m; if (!mats.TryGetValue(s.MaterialId, out m)) { loiHe.Add(s.Name + ": không gán vật liệu"); continue; } if (m.Name != "DI_MAT_" + s.Name) loiHe.Add(s.Name + ": vật liệu '" + m.Name + "' ≠ DI_MAT_" + s.Name); else if (cs(m.Color) != cs(s.LineColor)) loiHe.Add(s.Name + ": màu vật liệu " + cs(m.Color) + " ≠ màu hệ " + cs(s.LineColor)); if (string.IsNullOrEmpty(s.Abbreviation)) loiHe.Add(s.Name + ": trống mã viết tắt"); }
var trungAbb = sts.Where(s => !string.IsNullOrEmpty(s.Abbreviation)).GroupBy(s => s.Abbreviation).Where(g => g.Count() > 1).Select(g => g.Key + " ← " + string.Join(", ", g.Select(s => s.Name))).ToList();
var trungMau = sts.Where(s => s.LineColor != null && s.LineColor.IsValid).GroupBy(s => cs(s.LineColor)).Where(g => g.Count() > 1).Select(g => g.Key + " ← " + string.Join(", ", g.Select(s => s.Name))).ToList();
tongLoi += loiHe.Count + trungAbb.Count;
sb.AppendLine("■ System Type: tổng " + sts.Count + " | lỗi hệ↔vật liệu " + loiHe.Count + " | trùng MÃ VIẾT TẮT " + trungAbb.Count + " | trùng màu " + trungMau.Count + " (cảnh báo)");
foreach (var l in loiHe.Take(MAXLIST)) sb.AppendLine("    " + l);
foreach (var l in trungAbb) sb.AppendLine("    trùng mã: " + l);
foreach (var l in trungMau.Take(MAXLIST)) sb.AppendLine("    trùng màu: " + l);
if (trungMau.Count > MAXLIST) sb.AppendLine("    … còn " + (trungMau.Count - MAXLIST) + " cặp");
// 7. Level — chốt: LEVEL_{2 chữ số}[_HẬU TỐ] IN HOA, không dấu cách (LEVEL_01 · LEVEL_25_A · LEVEL_B01 · LEVEL_RF).
//    KHÁC mã tầng trong TÊN TỆP (Guide_02: L02 · B01 · RF) — hai thứ này không buộc trùng nhau.
//    Level là nhánh con của Browser nên lệch hoa/thường là lộ ngay.
var RX_LEVEL = new System.Text.RegularExpressions.Regex(@"^(?:LEVEL_(?:\d{2}|B\d{2}|GF|RF|MZ\d{0,2})|DI_CATALOG_\d{2})(?:_[A-Z0-9]+)*$");
var lvs = new FilteredElementCollector(document).OfClass(typeof(Level)).Cast<Level>().OrderBy(l => l.Elevation).Select(l => l.Name).ToList();
var lvThuong = lvs.Where(n => n != n.ToUpperInvariant()).ToList(); var lvCach = lvs.Where(n => n.Contains(" ")).ToList(); var lvMau = lvs.Where(n => !RX_LEVEL.IsMatch(n)).ToList();
tongLoi += lvMau.Count;
sb.AppendLine("■ Level: tổng " + lvs.Count + " | có chữ thường " + lvThuong.Count + " | có dấu cách " + lvCach.Count + " | sai mẫu mã tầng " + lvMau.Count);
if (lvMau.Count > 0) sb.AppendLine("    sai mẫu: " + string.Join(" ; ", lvMau.Take(MAXLIST)) + (lvMau.Count > MAXLIST ? " … (" + lvMau.Count + ")" : ""));
sb.AppendLine("    kiểu viết đang dùng: " + string.Join(" | ", lvs.GroupBy(n => System.Text.RegularExpressions.Regex.Replace(n, @"\d+", "#")).OrderByDescending(g => g.Count()).Select(g => "'" + g.Key + "' x" + g.Count())));
sb.AppendLine("TỔNG vi phạm (không tính cảnh báo trùng màu): " + tongLoi);
return sb.ToString();
