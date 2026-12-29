// AUDIT MÀU HỆ ⇄ REGISTRY — so mọi System Type ống/gió trong document với bảng đăng ký hệ (TSV).
// Dán nguyên file vào mcp send_code_to_revit. CHỈ ĐỌC. Giữ < 8 KB (plugin cổng 8080 treo khi mã lớn hơn).
// Thước: REG = bảng đăng ký hệ dạng TSV, cột: system_type · category · code · color(#RRGGBB) · material · in_template(1/0) — đổi theo tệp của bạn.
// Kiểm 6 điều: hệ thừa (có trong model, không có trong registry) · hệ thiếu (registry in_template=1, model không có)
// · mã viết tắt lệch · màu nét (LineColor) lệch · vật liệu sai tên DI_MAT_{hệ} · màu vật liệu ≠ màu nét.
string TARGET = "";   // "" = document đang active; điền Title của document khi mở nhiều tệp — đổi theo tệp của bạn
string REG = @"";   // đường dẫn tệp .tsv của bảng đăng ký hệ — đổi theo tệp của bạn
int MAXLIST = 25;
Document doc = document; if (TARGET != "") { doc = null; foreach (Document d in document.Application.Documents) if (!d.IsLinked && d.Title == TARGET) doc = d; if (doc == null) return "KHÔNG THẤY document '" + TARGET + "'"; }
if (REG == "") return "Chưa điền REG (đường dẫn bảng đăng ký hệ .tsv) ở đầu script";
if (!System.IO.File.Exists(REG)) return "KHÔNG THẤY registry: " + REG;
var reg = new Dictionary<string, string[]>();
foreach (var line in System.IO.File.ReadAllLines(REG, System.Text.Encoding.UTF8).Skip(1)) { var c = line.Split('\t'); if (c.Length >= 6 && c[1] != "CableTray") reg[c[0]] = c; }
Func<Color, string> hx = c => c == null || !c.IsValid ? "-" : "#" + c.Red.ToString("X2") + c.Green.ToString("X2") + c.Blue.ToString("X2");
var sb = new System.Text.StringBuilder();
sb.AppendLine("AUDIT MÀU HỆ ⇄ REGISTRY | " + doc.Title + " | registry " + reg.Count + " hệ ống/gió (" + reg.Values.Count(c => c[5] == "1") + " in_template)");
var loi = new Dictionary<string, List<string>>();
Action<string, string> ghi = (k, s) => { if (!loi.ContainsKey(k)) loi[k] = new List<string>(); loi[k].Add(s); };
var live = new FilteredElementCollector(doc).OfClass(typeof(Autodesk.Revit.DB.Plumbing.PipingSystemType)).Cast<MEPSystemType>()
  .Concat(new FilteredElementCollector(doc).OfClass(typeof(Autodesk.Revit.DB.Mechanical.MechanicalSystemType)).Cast<MEPSystemType>()).ToList();
int ok = 0; var seen = new HashSet<string>();
foreach (var s in live) {
  seen.Add(s.Name);
  string abb = s.Abbreviation ?? ""; string col = hx(s.LineColor);
  var mat = s.MaterialId == ElementId.InvalidElementId ? null : doc.GetElement(s.MaterialId) as Material;
  string matName = mat == null ? "(không có)" : mat.Name; string matCol = mat == null ? "-" : hx(mat.Color);
  string[] r; bool good = true;
  if (!reg.TryGetValue(s.Name, out r)) { ghi("1 Hệ có trong model, KHÔNG có trong registry", s.Name + " [" + abb + "] " + col); continue; }
  if (!string.Equals(abb, r[2], StringComparison.OrdinalIgnoreCase)) { ghi("3 Mã viết tắt lệch", s.Name + ": model '" + abb + "' ≠ registry '" + r[2] + "'"); good = false; }
  if (r[3].StartsWith("#") && !string.Equals(col, r[3], StringComparison.OrdinalIgnoreCase)) { ghi("4 Màu nét lệch", s.Name + ": model " + col + " ≠ registry " + r[3]); good = false; }
  if (matName != "DI_MAT_" + s.Name) { ghi("5 Vật liệu sai tên", s.Name + ": '" + matName + "' (chuẩn DI_MAT_" + s.Name + ")"); good = false; }
  else if (!string.Equals(matCol, col, StringComparison.OrdinalIgnoreCase)) { ghi("6 Màu vật liệu ≠ màu nét", s.Name + ": VL " + matCol + " · nét " + col); good = false; }
  if (good) ok++;
}
// 8–9: line style legend (subcategory OST_Lines tên = mã) phải có và cùng màu hệ
var LS_ALIAS = new Dictionary<string, string> { { "CHWS", "CHS" }, { "CHWR", "CHR" }, { "CWS", "CDS" }, { "CWR", "CDR" } }; // line style legend còn tên mã CŨ (module 08 §12), màu khớp
var lineSub = new Dictionary<string, Category>(StringComparer.OrdinalIgnoreCase);
foreach (Category c in doc.Settings.Categories.get_Item(BuiltInCategory.OST_Lines).SubCategories) lineSub[c.Name] = c;
foreach (var s in live.Where(x => !string.IsNullOrEmpty(x.Abbreviation))) { Category lc;
  string key = LS_ALIAS.ContainsKey(s.Abbreviation) && !lineSub.ContainsKey(s.Abbreviation) ? LS_ALIAS[s.Abbreviation] : s.Abbreviation;
  if (!lineSub.TryGetValue(key, out lc)) ghi("8 Thiếu line style legend theo mã", s.Abbreviation + " (" + s.Name + ")");
  else if (!string.Equals(hx(lc.LineColor), hx(s.LineColor), StringComparison.OrdinalIgnoreCase)) ghi("9 Màu line style legend ≠ màu hệ", s.Abbreviation + ": nét " + hx(lc.LineColor) + " · hệ " + hx(s.LineColor)); }
foreach (var kv in reg) if (kv.Value[5] == "1" && !seen.Contains(kv.Key)) ghi("2 Registry in_template, model KHÔNG có", kv.Key + " [" + kv.Value[2] + "] " + kv.Value[3]);
// mã viết tắt trùng trong model (filter bắt theo mã)
foreach (var g in live.Where(x => !string.IsNullOrEmpty(x.Abbreviation)).GroupBy(x => x.Abbreviation.ToUpperInvariant()).Where(g => g.Count() > 1))
  ghi("7 Mã trùng trong model", g.Key + ": " + string.Join(", ", g.Select(x => x.Name)));
sb.AppendLine("Model: " + live.Count + " hệ · khớp đủ 4 điều: " + ok + " · có lỗi: " + loi.Values.Sum(l => l.Count) + " dòng");
foreach (var kv in loi.OrderBy(k => k.Key)) { sb.AppendLine("■ " + kv.Key + " : " + kv.Value.Count); foreach (var s in kv.Value.Take(MAXLIST)) sb.AppendLine("    " + s); if (kv.Value.Count > MAXLIST) sb.AppendLine("    … còn " + (kv.Value.Count - MAXLIST)); }
return sb.ToString();
