// AUDIT ĐỘ PHỦ TEMPLATE — 16 hạng mục (bim-skills template-setup §1, MIT, chuongmep/bim-skills@eddbf9c1) + 5 hạng mục DI_.
// PHẦN A (hạng mục 01–08). Phần B: audit_template_coverage_b.cs. Tách đôi vì plugin MCP cổng 8080 TREO khi mã > ~8 KB (script 9,8 KB hết giờ 2 phút; tách đôi thì mỗi nửa chạy dưới 1 giây).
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

// 1 Đơn vị
var u = doc.GetUnits(); Func<ForgeTypeId, string> fu = s => { var fo = u.GetFormatOptions(s); return fo.GetUnitTypeId().TypeId.Split(':').Last().Split('-')[0] + "/" + fo.Accuracy; };
ghi("01 Đơn vị", null, "dài " + fu(SpecTypeId.Length) + " · diện tích " + fu(SpecTypeId.Area) + " · thể tích " + fu(SpecTypeId.Volume) + " · góc " + fu(SpecTypeId.Angle) + " · dốc " + fu(SpecTypeId.Slope) + " · lưu lượng gió " + fu(SpecTypeId.AirFlow) + " · đường kính ống " + fu(SpecTypeId.PipeSize), "chưa có bảng đơn vị DI_ — so tay với BEP Guide_00");
// 2 Browser
var bo = BrowserOrganization.GetCurrentBrowserOrganizationForViews(doc); var bs = BrowserOrganization.GetCurrentBrowserOrganizationForSheets(doc);
ghi("02 Browser", bo != null, "views='" + (bo == null ? "-" : bo.Name) + "' · sheets='" + (bs == null ? "-" : bs.Name) + "'", "audit_browser_tree.cs (L1–L10)");
// 3 View template
var vts = all(typeof(View)).Cast<View>().Where(v => v.IsTemplate).ToList(); int vtF = vts.Count(v => v.AreGraphicsOverridesAllowed() && v.GetFilters().Count > 0);
ghi("03 View template", vts.Count >= MIN["VT"], vts.Count + " VT · " + vts.Count(v => v.Name.StartsWith("DI_")) + " DI_ · " + vtF + " có filter", "bảng Excel chuẩn (không kèm) · audit_legend_filter.cs");
// 4 Object styles
var cats = doc.Settings.Categories.Cast<Category>().ToList();
ghi("04 Object styles", null, cats.Count(c => c.CategoryType == CategoryType.Model) + " category model · " + cats.Count(c => c.CategoryType == CategoryType.Annotation) + " annotation", "chưa có bảng nét/màu category DI_");
// 5 Line style / line pattern
var lineCat = doc.Settings.Categories.get_Item(BuiltInCategory.OST_Lines); int ls = lineCat == null ? 0 : lineCat.SubCategories.Size;
ghi("05 Nét", ls >= MIN["LINESTYLE"], ls + " line style · " + all(typeof(LinePatternElement)).Count + " line pattern", "legend dùng line style theo mã ABB (module 08 §5a)");
// 6 Fill pattern
var fps = all(typeof(FillPatternElement)).Cast<FillPatternElement>().ToList();
ghi("06 Fill pattern", fps.Count >= MIN["FILL"], fps.Count(f => f.GetFillPattern().Target == FillPatternTarget.Drafting) + " drafting · " + fps.Count(f => f.GetFillPattern().Target == FillPatternTarget.Model) + " model · " + fps.Count(f => f.Name.StartsWith("DI_")) + " DI_", "bảng Excel chuẩn (không kèm), hatch lớp bọc · audit_guide_duct_hatch.cs");
// 7 Annotation
var tts = all(typeof(TextNoteType)); var dts = all(typeof(DimensionType)).Where(d => ((DimensionType)d).StyleType == DimensionStyleType.Linear).ToList();
var tags = all(typeof(FamilySymbol)).Cast<FamilySymbol>().Where(s => s.Category != null && s.Category.CategoryType == CategoryType.Annotation && s.Category.Name.EndsWith("Tags")).ToList();
ghi("07 Chú thích", tts.Count >= MIN["TEXT"] && dts.Count >= MIN["DIM"], tts.Count + " kiểu chữ (" + tts.Count(t => t.Name.StartsWith("DI_Text_")) + " DI_Text_) · " + dts.Count + " dim tuyến tính (" + dts.Count(d => d.Name.StartsWith("DI_Dim")) + " DI_) · " + tags.Count + " type tag", "bảng Excel chuẩn (không kèm) · audit_di_naming.cs");
// 8 Title block
var tb = new FilteredElementCollector(doc).OfCategory(BuiltInCategory.OST_TitleBlocks).WhereElementIsElementType().Cast<FamilySymbol>().ToList();
ghi("08 Khung tên", tb.Count >= MIN["TB"], tb.Count + " type: " + mau(tb.Select(t => t.FamilyName + ":" + t.Name), 4), "Guide_02/05");
sb.AppendLine("PHẦN A: " + (8 - thieu - xem) + " CÓ · " + thieu + " THIẾU · " + xem + " XEM tay / 8");
return sb.ToString();
