// TẠO LEGEND HỆ CÓ MÀU từ System Type thật + mô tả trong registry — dán vào cổng gửi mã C# vào Revit (kiểu send_code_to_revit). GHI MODEL.
// 5 cột chuẩn (SKILL §0): COLOR nét (line style = mã ABB) · COLOR ô đặc (FilledRegionType tên = FILL_PREFIX + ABB) · ABB · SYSTEM TYPE · HỆ THỐNG.
// Legend không tạo mới được qua API ⇒ nhân bản rỗng một legend mẫu (SEED). Có legend trùng NEW_NAME thì DỪNG (không vẽ chồng).
// ===== CẤU HÌNH — đổi theo template của bạn =====
// TARGET: tiêu đề document đích ("" = document đang active). SEED: tên legend mẫu để nhân bản. NEW_NAME: tên legend sẽ tạo.
string TARGET = "", SEED = "LEGEND_MAU", NEW_NAME = "LEGEND_MOI";
// TITLE: tiêu đề bảng. KIND = "Pipe" | "Duct". PREFIX lọc tên hệ ("P-", "M-", "F-"; "" = tất cả). CODES ghi đè lọc (danh sách mã).
string TITLE = "LEGEND - HỆ THỐNG CẤP THOÁT NƯỚC", KIND = "Pipe", PREFIX = "P-"; var CODES = new string[0];
// REG: tệp TSV registry (cột 1 = tên System Type, cột 7 = mô tả tiếng Việt). "" hoặc không có tệp ⇒ dùng tên System Type làm mô tả.
string REG = "";
// FILL_PREFIX: tiền tố FilledRegionType ô màu theo mã hệ (tên = FILL_PREFIX + ABB); template có tiền tố chuẩn thì ghi kèm, ví dụ "<TP>_SYS_".
string FILL_PREFIX = "SYS_";
// TT_*: chuỗi dò tên kiểu chữ (Contains) cho tiêu đề / header / hàng; không thấy thì dò theo cỡ, không thấy nữa thì dùng kiểu mặc định.
string TT_TITLE = "4.0mm_red", TT_HEAD = "2.5mm_black", TT_ROW = "2.0mm_black";
// LS_ALIAS: line style legend còn mang mã CŨ (SKILL §12) — mã hệ hiện tại ⇒ tên line style cũ; màu phải khớp. Các cặp dưới là ví dụ.
var LS_ALIAS = new Dictionary<string, string> { { "CHWS", "CHS" }, { "CHWR", "CHR" }, { "CWS", "CDS" }, { "CWR", "CDR" } };
double[] COLW = { 720, 760, 540, 1480, 2638 }; double ROWH = 260, HEADH = 300, TITLEH = 420; // mm model ở tỉ lệ 1:35
// ===== HẾT CẤU HÌNH =====
Document doc = document; if (TARGET != "") { doc = null; foreach (Document d in document.Application.Documents) if (!d.IsLinked && d.Title == TARGET) doc = d; if (doc == null) return "KHÔNG THẤY " + TARGET; }
var views = new FilteredElementCollector(doc).OfClass(typeof(View)).Cast<View>().Where(v => v.ViewType == ViewType.Legend && !v.IsTemplate).ToList();
if (views.Any(v => v.Name == NEW_NAME)) return "ĐÃ CÓ legend '" + NEW_NAME + "' — dừng, không vẽ chồng.";
var seed = views.FirstOrDefault(v => v.Name == SEED); if (seed == null) return "KHÔNG THẤY legend mẫu " + SEED;
var desc = new Dictionary<string, string>();
if (REG != "" && System.IO.File.Exists(REG)) foreach (var l in System.IO.File.ReadAllLines(REG, System.Text.Encoding.UTF8).Skip(1)) { var c = l.Split('\t'); if (c.Length >= 7 && c[6] != "") desc[c[0]] = c[6]; }
Type T = KIND == "Duct" ? typeof(Autodesk.Revit.DB.Mechanical.MechanicalSystemType) : typeof(Autodesk.Revit.DB.Plumbing.PipingSystemType);
var sys = new FilteredElementCollector(doc).OfClass(T).Cast<MEPSystemType>().Where(s => !string.IsNullOrEmpty(s.Abbreviation))
  .Where(s => CODES.Length > 0 ? CODES.Contains(s.Abbreviation) : s.Name.StartsWith(PREFIX)).OrderBy(s => s.Name).ToList();
if (sys.Count == 0) return "Không có hệ nào khớp bộ lọc " + KIND + " " + PREFIX;
Func<string, TextNoteType> tt = k => new FilteredElementCollector(doc).OfClass(typeof(TextNoteType)).Cast<TextNoteType>().FirstOrDefault(t => t.Name.Contains(k));
var tTitle = tt(TT_TITLE) ?? tt("4.0mm"); var tHead = tt(TT_HEAD) ?? tt("2.5mm"); var tRow = tt(TT_ROW) ?? tt("2.0mm");
var lineCat = doc.Settings.Categories.get_Item(BuiltInCategory.OST_Lines);
Func<string, GraphicsStyle> gs = n => { foreach (Category c in lineCat.SubCategories) if (c.Name == n) return c.GetGraphicsStyle(GraphicsStyleType.Projection); return null; };
var thin = gs("Thin Lines") ?? gs("<Thin Lines>");
var frt = new FilteredElementCollector(doc).OfClass(typeof(FilledRegionType)).Cast<FilledRegionType>().ToDictionary(f => f.Name, f => f);
Transaction tx = null; if (!doc.Equals(document)) { tx = new Transaction(doc, "Tạo legend " + NEW_NAME); tx.Start(); }
var sb = new System.Text.StringBuilder(); var thieu = new List<string>();
try {
  var v = doc.GetElement(seed.Duplicate(ViewDuplicateOption.Duplicate)) as View; v.Name = NEW_NAME;
  Func<double, double> f = mm => mm / 304.8; double W = COLW.Sum();
  Action<double, double, double, double, GraphicsStyle> ln = (x1, y1, x2, y2, g) => { var dc = doc.Create.NewDetailCurve(v, Line.CreateBound(new XYZ(f(x1), f(y1), 0), new XYZ(f(x2), f(y2), 0))); if (g != null) dc.LineStyle = g; };
  Action<double, double, double, string, TextNoteType> tx2 = (x, y, w, s, t) => { var o = new TextNoteOptions(t == null ? doc.GetDefaultElementTypeId(ElementTypeGroup.TextNoteType) : t.Id); o.VerticalAlignment = VerticalTextAlignment.Middle; TextNote.Create(doc, v.Id, new XYZ(f(x + 40), f(y), 0), f(w - 80) / v.Scale, s, o); };
  tx2(0, TITLEH / 2, W, TITLE.ToUpperInvariant(), tTitle);
  double y = 0; string[] head = { "COLOR", "COLOR", "ABB", "SYSTEM TYPE", "HỆ THỐNG" }; double x = 0;
  for (int i = 0; i < 5; i++) { tx2(x, y - HEADH / 2, COLW[i], head[i], tHead); x += COLW[i]; }
  ln(0, y, W, y, thin); y -= HEADH; ln(0, y, W, y, thin);
  foreach (var s in sys) {
    double yc = y - ROWH / 2, x0 = 0;
    var g = gs(s.Abbreviation) ?? (LS_ALIAS.ContainsKey(s.Abbreviation) ? gs(LS_ALIAS[s.Abbreviation]) : null); if (g == null) thieu.Add("line style " + s.Abbreviation);
    if (KIND == "Duct") { ln(60, yc + 50, COLW[0] - 60, yc + 50, g); ln(60, yc - 50, COLW[0] - 60, yc - 50, g); } else ln(60, yc, COLW[0] - 60, yc, g);
    x0 = COLW[0]; FilledRegionType ft;
    if (frt.TryGetValue(FILL_PREFIX + s.Abbreviation, out ft)) {
      var cl = new CurveLoop(); var p = new[] { new XYZ(f(x0 + 80), f(yc - 70), 0), new XYZ(f(x0 + COLW[1] - 80), f(yc - 70), 0), new XYZ(f(x0 + COLW[1] - 80), f(yc + 70), 0), new XYZ(f(x0 + 80), f(yc + 70), 0) };
      for (int k = 0; k < 4; k++) cl.Append(Line.CreateBound(p[k], p[(k + 1) % 4])); FilledRegion.Create(doc, ft.Id, v.Id, new List<CurveLoop> { cl });
    } else thieu.Add(FILL_PREFIX + s.Abbreviation);
    x0 += COLW[1]; tx2(x0, yc, COLW[2], s.Abbreviation.ToUpperInvariant(), tRow); x0 += COLW[2];
    tx2(x0, yc, COLW[3], s.Name.ToUpperInvariant(), tRow); x0 += COLW[3];
    string ds; tx2(x0, yc, COLW[4], (desc.TryGetValue(s.Name, out ds) ? ds : s.Name).ToUpperInvariant(), tRow);
    y -= ROWH; ln(0, y, W, y, thin);
  }
  x = 0; ln(0, 0, 0, y, thin); foreach (var w in COLW) { x += w; ln(x, 0, x, y, thin); }
  if (tx != null) tx.Commit();
  sb.AppendLine("ĐÃ TẠO " + NEW_NAME + " (id " + v.Id + ") trong " + doc.Title + " | " + sys.Count + " hệ: " + string.Join(", ", sys.Select(s => s.Abbreviation)));
  sb.AppendLine("Kiểu chữ: tiêu đề=" + (tTitle == null ? "(mặc định)" : tTitle.Name) + " · header=" + (tHead == null ? "(mặc định)" : tHead.Name) + " · hàng=" + (tRow == null ? "(mặc định)" : tRow.Name));
  sb.AppendLine(thieu.Count == 0 ? "Đủ line style + ô màu " + FILL_PREFIX + "* cho mọi hàng." : "THIẾU " + thieu.Count + ": " + string.Join(", ", thieu));
} catch (Exception ex) { if (tx != null && tx.HasStarted()) tx.RollBack(); return "LỖI, đã rollback: " + ex.Message; }
return sb.ToString();
