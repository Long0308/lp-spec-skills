// PHẦN B (hạng mục 09–16 + D1–D5). Phần A: audit_template_coverage.cs.
// AUDIT ĐỘ PHỦ TEMPLATE — 16 hạng mục (bim-skills template-setup §1, MIT, chuongmep/bim-skills@eddbf9c1) + 5 hạng mục DI_.
// Dán nguyên file vào mcp send_code_to_revit. CHỈ ĐỌC. Mỗi dòng: [mục] trạng thái | số đo | chuẩn DI_ ở đâu.
// Trạng thái: CÓ = đo thấy đủ ngưỡng · THIẾU = 0 hoặc dưới ngưỡng · XEM = API không đo hết, phải mở tay.
// Đổi ngưỡng/chuẩn: sửa bảng MIN dưới đây.
// TARGET = tên document cần audit ("" = document đang active). MCP chạy trên tab ACTIVE — mở 2 file thì phải chỉ đích danh.
string TARGET = "";   // "" = document đang active; điền Title của document khi mở nhiều tệp — đổi theo tệp của bạn
Document doc = document; if (TARGET != "") { doc = null; foreach (Document d in document.Application.Documents) if (!d.IsLinked && d.Title == TARGET) doc = d; if (doc == null) return "KHÔNG THẤY document '" + TARGET + "' đang mở"; }
var MIN = new Dictionary<string, int> { { "VT", 20 }, { "LINESTYLE", 10 }, { "FILL", 10 }, { "TEXT", 5 }, { "DIM", 5 }, { "TB", 1 },
  { "SCHED", 1 }, { "SHPARAM", 1 }, { "PHASE", 1 }, { "DWG", 1 }, { "MAT_DI", 60 }, { "SYS", 60 }, { "FILTER_DI", 60 }, { "LEGEND_DI", 5 }, { "GUIDE", 8 } };
var sb = new System.Text.StringBuilder(); int thieu = 0, xem = 0;
sb.AppendLine("AUDIT ĐỘ PHỦ TEMPLATE | " + doc.Title + " | Revit " + doc.Application.VersionNumber + " | " + (doc.IsWorkshared ? "workshared" : "non-workshared"));
Action<string, bool?, string, string> ghi = (muc, ok, so, chuan) => {
  string tt = ok == null ? "XEM " : (ok.Value ? "CÓ  " : "THIẾU"); if (ok == false) thieu++; if (ok == null) xem++;
  sb.AppendLine("[" + muc + "] " + tt + " | " + so + (chuan == null ? "" : " | chuẩn: " + chuan)); };
Func<Type, List<Element>> all = t => new FilteredElementCollector(doc).OfClass(t).ToList();
Func<IEnumerable<string>, int, string> mau = (xs, n) => string.Join(", ", xs.Take(n)) + (xs.Count() > n ? " …" : "");

// 9 Sheet + revision
var sheets = all(typeof(ViewSheet)).Cast<ViewSheet>().Where(s => !s.IsPlaceholder).ToList(); var revs = all(typeof(Revision)); var seq = all(typeof(RevisionNumberingSequence));
ghi("09 Sheet/revision", seq.Count > 0, sheets.Count + " sheet · " + revs.Count + " revision · " + seq.Count + " dãy đánh số: " + mau(seq.Select(s => s.Name), 4), "công cụ quản lý sheet của đơn vị (không kèm)");
// 10 Schedule
var sch = all(typeof(ViewSchedule)).Cast<ViewSchedule>().Where(s => !s.IsTemplate && !s.IsTitleblockRevisionSchedule && !s.IsInternalKeynoteSchedule).ToList();
ghi("10 Schedule", sch.Count >= MIN["SCHED"], sch.Count + " schedule (" + sch.Count(s => s.Name.StartsWith("DI_")) + " DI_): " + mau(sch.Select(s => s.Name), 5), "bảng Excel chuẩn (không kèm)");
// 11 Tham số
int bind = 0; var it = doc.ParameterBindings.ForwardIterator(); while (it.MoveNext()) bind++;
var shp = all(typeof(SharedParameterElement)); string spf = doc.Application.SharedParametersFilename;
ghi("11 Tham số", shp.Count >= MIN["SHPARAM"], shp.Count + " shared param · " + bind + " project binding · " + shp.Count(p => p.Name.StartsWith("DI_")) + " DI_ · " + shp.Count(p => p.Name.StartsWith("OLD_")) + " OLD_ · file: " + (string.IsNullOrEmpty(spf) ? "(chưa đặt)" : System.IO.Path.GetFileName(spf)), "Guide_05");
// 12 Phase
var ph = doc.Phases.Cast<Phase>().Select(p => p.Name).ToList();
ghi("12 Phase", ph.Count >= MIN["PHASE"], ph.Count + " phase: " + mau(ph, 5) + " · " + all(typeof(PhaseFilter)).Count + " phase filter", "chưa có trong guide DI_");
// 13 Workset
if (doc.IsWorkshared) { var ws = new FilteredWorksetCollector(doc).OfKind(WorksetKind.UserWorkset).Select(w => w.Name).ToList(); ghi("13 Workset", ws.Count >= 6, ws.Count + ": " + mau(ws, 8), "Guide01 bảng 6B (trang trong template, không kèm)"); }
else ghi("13 Workset", null, "file non-workshared — Workset tạo khi bật cộng tác; tên chuẩn ở Guide01 bảng 6B", "Guide01 6B");
// 14 Bộ xuất
var dwg = all(typeof(ExportDWGSettings)).Select(e => e.Name).ToList();
ghi("14 Bộ xuất DWG/IFC", dwg.Count >= MIN["DWG"], dwg.Count + " DWG setup: " + mau(dwg, 4) + " · IFC setup: lưu trong exporter, API không đọc — mở tay", "chưa có bảng layer DI_");
// 15 Vật liệu
var mats = all(typeof(Material)); int matDi = mats.Count(m => m.Name.StartsWith("DI_MAT_"));
ghi("15 Vật liệu", matDi >= MIN["MAT_DI"], mats.Count + " vật liệu · " + matDi + " DI_MAT_", "DI_MAT_{System Type} = màu hệ");
// 16 View mở đầu
var sv = StartingViewSettings.GetStartingViewSettings(doc); var svv = sv == null || sv.ViewId == ElementId.InvalidElementId ? null : doc.GetElement(sv.ViewId);
ghi("16 View mở đầu", svv != null, svv == null ? "(chưa đặt)" : svv.Name, "nên là DI_GUIDE_00 (phiên bản template + link hướng dẫn)");
// DI_ riêng
var sys = all(typeof(Autodesk.Revit.DB.Plumbing.PipingSystemType)).Concat(all(typeof(Autodesk.Revit.DB.Mechanical.MechanicalSystemType))).ToList();
ghi("D1 System Type", sys.Count >= MIN["SYS"], sys.Count + " (" + all(typeof(Autodesk.Revit.DB.Plumbing.PipingSystemType)).Count + " ống · " + all(typeof(Autodesk.Revit.DB.Mechanical.MechanicalSystemType)).Count + " gió)", "bảng Excel chuẩn (không kèm) · audit_registry_colors.cs");
var flt = all(typeof(ParameterFilterElement)); ghi("D2 Filter DI_VT_", flt.Count(f => f.Name.StartsWith("DI_VT_")) >= MIN["FILTER_DI"], flt.Count + " filter · " + flt.Count(f => f.Name.StartsWith("DI_VT_")) + " DI_VT_", "bảng Excel chuẩn (không kèm)");
var views = all(typeof(View)).Cast<View>().Where(v => !v.IsTemplate).ToList();
ghi("D3 Legend", views.Count(v => v.ViewType == ViewType.Legend && v.Name.StartsWith("DI_Legend_")) >= MIN["LEGEND_DI"], views.Count(v => v.ViewType == ViewType.Legend) + " legend · " + views.Count(v => v.ViewType == ViewType.Legend && v.Name.StartsWith("DI_Legend_")) + " DI_Legend_", "module 08 §12");
ghi("D4 Trang hướng dẫn", views.Count(v => v.Name.StartsWith("DI_GUIDE_")) >= MIN["GUIDE"], views.Count(v => v.Name.StartsWith("DI_GUIDE_")) + " DI_GUIDE_ · " + views.Count(v => v.Name.StartsWith("DI_CATALOG_")) + " DI_CATALOG_", "Guide_00…07");
var fams = all(typeof(Family)).Cast<Family>().ToList();
ghi("D5 Family", null, fams.Count + " family · " + fams.Count(f => f.Name.StartsWith("DI_")) + " DI_ · " + fams.Count(f => f.Name.StartsWith("OLD_")) + " OLD_", "bảng Excel chuẩn (không kèm) · kiểm family ⇄ bóc khối lượng: việc sau");
sb.AppendLine("PHẦN B: " + (13 - thieu - xem) + " CÓ · " + thieu + " THIẾU · " + xem + " XEM tay / 13");
return sb.ToString();
