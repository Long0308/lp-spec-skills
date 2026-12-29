// AUDIT CÂY PROJECT BROWSER (chuẩn DI) — dán nguyên file này vào mcp send_code_to_revit.
// CHỈ ĐỌC: không sửa gì trong model. Trả về bảng đếm theo luật + tối đa MAXLIST view vi phạm mỗi luật.
// Muốn đổi chuẩn: sửa 3 bảng STAGES / TYPES / TPL_PREFIX ngay dưới — luật phía sau không cần đụng.
int MAXLIST = 8;
var STAGES = new[] { "I.DRAFTING_VIEW", "II.WORKING", "III.EXPORT" };
var TYPES = new[] { "00_0_DRAFTING VIEW", "00_C_COORDINATION", "01_M_MECHANICAL", "02_E_ELECTRICAL", "03_P_PLUMBING", "04_F_FIRE PROTECTION", "05_3D VIEW", "06_SECTION" };
// tiền tố view template → TYPE bộ môn mong đợi (chỉ áp cho mặt bằng)
var TPL_PREFIX = new[] { new[] { "DI_M_", "01_M_MECHANICAL" }, new[] { "DI_ELC_", "02_E_ELECTRICAL" }, new[] { "DI_E_", "02_E_ELECTRICAL" }, new[] { "DI_P_", "03_P_PLUMBING" }, new[] { "DI_F_", "04_F_FIRE PROTECTION" } };
string P_STAGE = "DI_VIEW_STAGE", P_TYPE = "TYPE", P_CAT = "VIEW_CATEGORY", EX = "_EX";

var sb = new System.Text.StringBuilder();
var treeTypes = new HashSet<ViewType> { ViewType.FloorPlan, ViewType.CeilingPlan, ViewType.ThreeD, ViewType.Section, ViewType.Elevation, ViewType.Detail, ViewType.DraftingView, ViewType.EngineeringPlan, ViewType.AreaPlan };
var planTypes = new HashSet<ViewType> { ViewType.FloorPlan, ViewType.CeilingPlan, ViewType.EngineeringPlan, ViewType.AreaPlan };
var views = new FilteredElementCollector(document).OfClass(typeof(View)).Cast<View>().Where(v => !v.IsTemplate && treeTypes.Contains(v.ViewType)).ToList();
Func<View, string, string> gs = (v, n) => { var p = v.LookupParameter(n); return p == null ? null : (p.AsString() ?? ""); };
sb.AppendLine("AUDIT BROWSER | " + document.Title + " | Revit " + document.Application.VersionNumber + " | view trong cây: " + views.Count);
if (views.Count > 0 && gs(views[0], P_STAGE) == null) sb.AppendLine("!! File KHÔNG có tham số " + P_STAGE + " — luật L1, L4, L6 sẽ báo toàn bộ.");
var bo = BrowserOrganization.GetCurrentBrowserOrganizationForViews(document);
var capNhom = views.Count > 0 ? string.Join(" > ", bo.GetFolderItems(views[0].Id).Select(f => { var e = document.GetElement(f.ElementId); return e != null ? e.Name : "?"; })) : "";
sb.AppendLine("Browser '" + bo.Name + "' nhóm theo: " + capNhom);

var viPham = new Dictionary<string, List<string>>();
Action<string, View, string> ghi = (luat, v, ly) => { if (!viPham.ContainsKey(luat)) viPham[luat] = new List<string>(); viPham[luat].Add(v.Name + (ly == null ? "" : "  ← " + ly)); };
var rxTen = new System.Text.RegularExpressions.Regex(@"^[A-Za-z0-9_\-]+$");
var byName = new Dictionary<string, View>(); foreach (var v in views) byName[v.Name] = v;

foreach (var v in views) {
  string st = gs(v, P_STAGE) ?? "", ty = gs(v, P_TYPE) ?? "", ca = gs(v, P_CAT) ?? "";
  if (st == "") ghi("L1 trống " + P_STAGE, v, null); else if (!STAGES.Contains(st)) ghi("L1 " + P_STAGE + " ngoài chuẩn", v, "'" + st + "'");
  if (ty == "") ghi("L2 trống " + P_TYPE, v, null); else if (!TYPES.Contains(ty)) ghi("L2 " + P_TYPE + " ngoài chuẩn", v, "'" + ty + "'");
  if (ca == "") ghi("L3 trống " + P_CAT, v, null);
  // L4: tầng I ⇔ TYPE drafting
  if (st == "I.DRAFTING_VIEW" && ty != "00_0_DRAFTING VIEW") ghi("L4 I.DRAFTING_VIEW nhưng TYPE khác", v, "'" + ty + "'");
  if (st != "I.DRAFTING_VIEW" && st != "" && ty == "00_0_DRAFTING VIEW") ghi("L4 TYPE drafting nằm ngoài I", v, st);
  // L5: TYPE ⇔ loại view
  if (ty == "05_3D VIEW" && v.ViewType != ViewType.ThreeD) ghi("L5 TYPE 05_3D VIEW nhưng không phải 3D", v, v.ViewType.ToString());
  if (ty == "06_SECTION" && v.ViewType != ViewType.Section && v.ViewType != ViewType.Elevation && v.ViewType != ViewType.Detail) ghi("L5 TYPE 06_SECTION nhưng không phải mặt cắt", v, v.ViewType.ToString());
  if (v.ViewType == ViewType.ThreeD && ty != "" && ty != "05_3D VIEW") ghi("L5 view 3D nằm ngoài 05_3D VIEW", v, "'" + ty + "'");
  if (v.ViewType == ViewType.Section && ty != "" && ty != "06_SECTION") ghi("L5 mặt cắt nằm ngoài 06_SECTION", v, "'" + ty + "'");
  // L6: cặp II.WORKING ⇄ III.EXPORT
  if (st == "II.WORKING") { View ex; if (!byName.TryGetValue(v.Name + EX, out ex)) ghi("L6 II.WORKING thiếu bản " + EX, v, null); else { if (gs(ex, P_STAGE) != "III.EXPORT") ghi("L6 bản " + EX + " không nằm ở III.EXPORT", ex, gs(ex, P_STAGE)); if (gs(ex, P_TYPE) != ty || gs(ex, P_CAT) != ca) ghi("L6 bản " + EX + " lệch TYPE/VIEW_CATEGORY với bản gốc", ex, gs(ex, P_TYPE) + " / " + gs(ex, P_CAT)); } }
  if (st == "III.EXPORT") { if (!v.Name.EndsWith(EX)) ghi("L6 III.EXPORT nhưng tên không có đuôi " + EX, v, null); else { View g; if (!byName.TryGetValue(v.Name.Substring(0, v.Name.Length - EX.Length), out g)) ghi("L6 bản " + EX + " mồ côi (không còn bản gốc)", v, null); else if (gs(g, P_STAGE) != "II.WORKING") ghi("L6 bản gốc của " + EX + " không nằm ở II.WORKING", v, gs(g, P_STAGE)); } }
  // L7: ký tự tên theo Hướng dẫn BIM của Bộ Xây dựng mục 3.3.4a
  if (!rxTen.IsMatch(v.Name)) ghi("L7 tên có ký tự ngoài a-z A-Z 0-9 - _", v, "'" + new string(v.Name.Where(c => !(char.IsLetterOrDigit(c) && c < 128) && c != '_' && c != '-').Distinct().ToArray()) + "'");
  // L8: mặt bằng — bộ môn theo view template
  if (planTypes.Contains(v.ViewType) && v.ViewTemplateId != ElementId.InvalidElementId && ty != "" && ty != "00_C_COORDINATION" && ty != "00_0_DRAFTING VIEW") { string tn = document.GetElement(v.ViewTemplateId).Name; var m = TPL_PREFIX.FirstOrDefault(a => tn.StartsWith(a[0])); if (m != null && m[1] != ty) ghi("L8 mặt bằng sai nhánh bộ môn so với view template", v, "template " + tn + " ⇒ " + m[1] + ", đang " + ty); }
  // L10: DI_VIEW_LEVEL (cấp nhóm thứ 4, thay Associated Level để view không level khỏi rơi vào '???')
  //      mặt bằng = đúng tên Level đang gắn · view khác = NO_LEVEL. Giá trị là BẢN CHÉP ⇒ đổi tên Level là lệch, luật này bắt.
  { string lv = gs(v, "DI_VIEW_LEVEL"); if (lv != null) { bool plan = planTypes.Contains(v.ViewType) && v.GenLevel != null;
      if (lv == "") ghi("L10 trống DI_VIEW_LEVEL", v, null);
      else if (plan && lv != v.GenLevel.Name) ghi("L10 DI_VIEW_LEVEL lệch tên Level đang gắn", v, "'" + lv + "' ≠ '" + v.GenLevel.Name + "'");
      else if (!plan && ca == "00_GUIDE" && lv != "DATA GOVERNANCE") ghi("L10 trang hướng dẫn nhưng DI_VIEW_LEVEL khác DATA GOVERNANCE", v, "'" + lv + "'");
      else if (!plan && ca != "00_GUIDE" && lv != "NO_LEVEL") ghi("L10 view không có level nhưng DI_VIEW_LEVEL khác NO_LEVEL", v, "'" + lv + "'"); } }
  // L9: thực tế Browser xếp vào '???'
  var path = bo.GetFolderItems(v.Id).Select(f => f.Name).ToList(); if (path.Any(x => x == "???" || x == "")) ghi("L9 Browser xếp vào ???", v, string.Join(" > ", path));
}
int tong = viPham.Values.Sum(l => l.Count), soView = viPham.Values.SelectMany(l => l).Select(s => s.Split(new[] { "  ← " }, StringSplitOptions.None)[0]).Distinct().Count();
sb.AppendLine("KẾT QUẢ: " + (tong == 0 ? "SẠCH — 0 vi phạm" : tong + " vi phạm trên " + soView + " view") + " | số luật có vi phạm: " + viPham.Count + "/9 nhóm");
foreach (var kv in viPham.OrderBy(k => k.Key)) { sb.AppendLine("■ " + kv.Key + " : " + kv.Value.Count); foreach (var s in kv.Value.Take(MAXLIST)) sb.AppendLine("    " + s); if (kv.Value.Count > MAXLIST) sb.AppendLine("    … còn " + (kv.Value.Count - MAXLIST)); }
sb.AppendLine("PHÂN BỐ: " + string.Join(" | ", views.GroupBy(v => (gs(v, P_STAGE) ?? "") == "" ? "(trống)" : gs(v, P_STAGE)).OrderBy(g => g.Key).Select(g => g.Key + "=" + g.Count())));
return sb.ToString();
