// AUDIT LEGEND ⇄ FILTER ⇄ SYSTEM TYPE (màu hệ + hatch lớp bọc ống gió) — dán vào mcp send_code_to_revit. CHỈ ĐỌC.
// A. MÀU: mỗi System Type ↔ ô màu legend (FilledRegionType tên = tên hệ, hoặc DI_SYS_{abb}) ↔ màu override của filter
//    DI_VT_{PIPE|DUCT|CT}_… trong MỌI view template đang dùng filter đó.
// B. HATCH: mỗi hàng legend lớp bọc ống gió ↔ pattern override của filter META tương ứng trong mọi view template.
// Đổi chuẩn: sửa bảng HATCH dưới (legend fill type → filter).
int MAXLIST = 6;
var HATCH = new[] {
  new[] { "DI_LEG_DUCT_INS_25", "DI_VT_META_DUCT_INSULATION_25MM" }, new[] { "DI_LEG_DUCT_INS_50", "DI_VT_META_DUCT_INSULATION_50MM" },
  new[] { "DI_LEG_DUCT_LIN_25", "DI_VT_META_DUCT_LINING_25MM" }, new[] { "DI_LEG_DUCT_LIN_50", "DI_VT_META_DUCT_LINING_50MM" },
  new[] { "DI_LEG_DUCT_FIRE", "DI_VT_META_DUCT_FIREPROOF" }, new[] { "DI_LEG_DUCT_FIRE_EI30", "DI_VT_META_DUCT_FIRE_EI30" },
  new[] { "DI_LEG_DUCT_FIRE_EI120_LIN", "DI_VT_META_DUCT_FIRE_EI120_LINING" } };
// View template tô XÁM có chủ đích (ngữ cảnh) — không so màu hệ ở đây
var CONTEXT_VT = new[] { "DI_SLEEVE" };
var sb = new System.Text.StringBuilder(); int loi = 0;
sb.AppendLine("AUDIT LEGEND⇄FILTER | " + document.Title + " | Revit " + document.Application.VersionNumber);
Func<Color, string> cs = c => c == null || !c.IsValid ? "-" : c.Red + "," + c.Green + "," + c.Blue;
Func<ElementId, string> pn = id => id == null || id == ElementId.InvalidElementId ? "-" : document.GetElement(id).Name;
var vts = new FilteredElementCollector(document).OfClass(typeof(View)).Cast<View>().Where(v => v.IsTemplate && v.AreGraphicsOverridesAllowed()).ToList();
var vtsMau = vts.Where(v => !CONTEXT_VT.Contains(v.Name)).ToList();
// mã viết tắt → filter: đọc LUẬT bên trong filter (RBS_DUCT_PIPE_SYSTEM_ABBREVIATION_PARAM = X), không đoán theo tên filter
var pAbb = new ElementId(BuiltInParameter.RBS_DUCT_PIPE_SYSTEM_ABBREVIATION_PARAM);
var abbMap = new Dictionary<string, List<ParameterFilterElement>>();
foreach (var f in new FilteredElementCollector(document).OfClass(typeof(ParameterFilterElement)).Cast<ParameterFilterElement>()) {
  ElementFilter ef; try { ef = f.GetElementFilter(); } catch { continue; } if (ef == null) continue;
  var stack = new Stack<ElementFilter>(); stack.Push(ef);
  while (stack.Count > 0) { var x = stack.Pop();
    if (x is ElementLogicalFilter) { foreach (var c in ((ElementLogicalFilter)x).GetFilters()) stack.Push(c); continue; }
    var epf = x as ElementParameterFilter; if (epf == null) continue;
    foreach (var r in epf.GetRules()) { var sr = (r is FilterInverseRule ? null : r) as FilterStringRule; if (sr == null || sr.GetRuleParameter() != pAbb) continue;
      string k = sr.RuleString.ToUpperInvariant(); if (!abbMap.ContainsKey(k)) abbMap[k] = new List<ParameterFilterElement>(); if (!abbMap[k].Contains(f)) abbMap[k].Add(f); } } }
var filters = new FilteredElementCollector(document).OfClass(typeof(ParameterFilterElement)).Cast<ParameterFilterElement>().ToList();
var frts = new FilteredElementCollector(document).OfClass(typeof(FilledRegionType)).Cast<FilledRegionType>().ToList();
var usedFrt = new HashSet<ElementId>(new FilteredElementCollector(document).OfClass(typeof(FilledRegion)).Select(r => r.GetTypeId()));
// override của 1 filter trên mọi VT dùng nó → tập giá trị khác nhau
Func<ParameterFilterElement, Func<OverrideGraphicSettings, string>, bool, Dictionary<string, List<string>>> ovr = (f, get, chiMau) => {
  var d = new Dictionary<string, List<string>>();
  foreach (var v in (chiMau ? vtsMau : vts)) { ICollection<ElementId> ids; try { ids = v.GetFilters(); } catch { continue; } if (!ids.Contains(f.Id)) continue;
    string k = get(v.GetFilterOverrides(f.Id)); if (!d.ContainsKey(k)) d[k] = new List<string>(); d[k].Add(v.Name); }
  return d; };

// ── A. MÀU HỆ ──
var sts = new FilteredElementCollector(document).OfClass(typeof(MEPSystemType)).Cast<MEPSystemType>().Where(s => s.LineColor != null && s.LineColor.IsValid && !string.IsNullOrEmpty(s.Abbreviation)).ToList();
int okA = 0; var loiA = new List<string>(); var khongFilter = new List<string>(); var khongLegend = new List<string>();
foreach (var s in sts) {
  string mau = cs(s.LineColor); var e = new List<string>();
  var sw = frts.Where(t => (t.Name == s.Name || t.Name == "DI_SYS_" + s.Abbreviation) && usedFrt.Contains(t.Id)).ToList();
  if (sw.Count == 0) khongLegend.Add(s.Name);
  foreach (var t in sw) if (cs(t.ForegroundPatternColor) != mau) e.Add("ô legend '" + t.Name + "' " + cs(t.ForegroundPatternColor));
  var abb = s.Abbreviation.ToUpperInvariant();
  var fs = abbMap.ContainsKey(abb) ? abbMap[abb].Where(f => f.Name.StartsWith("DI_VT_") && !f.Name.Contains("_META_")).ToList() : new List<ParameterFilterElement>();
  if (fs.Count == 0) khongFilter.Add(s.Name + " [mã " + abb + "]");
  if (fs.Count > 1) e.Add("mã " + abb + " nằm trong " + fs.Count + " filter: " + string.Join(", ", fs.Select(f => f.Name)));
  foreach (var f in fs) { var d = ovr(f, o => cs(o.SurfaceForegroundPatternColor.IsValid ? o.SurfaceForegroundPatternColor : o.ProjectionLineColor), true); foreach (var kv in d.Where(k => k.Key != mau && k.Key != "-")) e.Add("filter " + f.Name + " = " + kv.Key + " ở " + kv.Value.Count + " VT (vd " + kv.Value[0] + ")"); }
  if (e.Count == 0) okA++; else loiA.Add(s.Name + " (" + mau + "): " + string.Join(" ; ", e));
}
loi += loiA.Count;
sb.AppendLine("■ A. MÀU HỆ: " + sts.Count + " hệ | khớp " + okA + " | lệch " + loiA.Count + " | không có ô legend " + khongLegend.Count + " | không tìm thấy filter " + khongFilter.Count);
foreach (var l in loiA.Take(MAXLIST)) sb.AppendLine("    LỆCH " + l); if (loiA.Count > MAXLIST) sb.AppendLine("    … còn " + (loiA.Count - MAXLIST));
if (khongFilter.Count > 0) sb.AppendLine("    không filter: " + string.Join(", ", khongFilter.Take(10)) + (khongFilter.Count > 10 ? " …" : ""));
if (khongLegend.Count > 0) sb.AppendLine("    không ô legend: " + string.Join(", ", khongLegend.Take(10)) + (khongLegend.Count > 10 ? " …" : ""));

// ── B. HATCH LỚP BỌC ỐNG GIÓ ──
sb.AppendLine("■ B. HATCH ỐNG GIÓ (legend ⇄ filter):");
foreach (var h in HATCH) {
  var t = frts.FirstOrDefault(x => x.Name == h[0]); var f = filters.FirstOrDefault(x => x.Name == h[1]);
  if (t == null || f == null) { loi++; sb.AppendLine("    THIẾU " + (t == null ? "legend " + h[0] : "") + (f == null ? " filter " + h[1] : "")); continue; }
  string pl = pn(t.ForegroundPatternId); bool coTrenLegend = usedFrt.Contains(t.Id);
  var d = ovr(f, o => pn(o.SurfaceForegroundPatternId), false);
  int nVT = d.Values.Sum(x => x.Count); var lech = d.Where(k => k.Key != pl).ToList();
  // thứ tự: filter riêng phải đứng TRƯỚC filter chống cháy chung (ưu tiên hiển thị cao hơn)
  string thuTu = "";
  if (h[1] != "DI_VT_META_DUCT_FIREPROOF" && h[1].Contains("FIRE")) { var chung = filters.FirstOrDefault(x => x.Name == "DI_VT_META_DUCT_FIREPROOF"); int sai = 0;
    if (chung != null) foreach (var v in vts) { IList<ElementId> o; try { o = v.GetOrderedFilters(); } catch { continue; } int a = o.IndexOf(f.Id), b = o.IndexOf(chung.Id); if (a >= 0 && b >= 0 && a > b) sai++; }
    if (sai > 0) { thuTu = " | SAI THỨ TỰ ở " + sai + " VT (đứng sau FIREPROOF)"; loi++; } }
  if (lech.Count > 0 || !coTrenLegend || nVT == 0) loi++;
  sb.AppendLine("    " + (lech.Count == 0 && coTrenLegend && nVT > 0 ? "OK " : "LỖI ") + h[0] + " '" + pl + "'" + (coTrenLegend ? "" : " [KHÔNG có trên legend]") + " ⇄ " + h[1] + " ở " + nVT + " VT" + (lech.Count == 0 ? "" : " | lệch: " + string.Join(" ; ", lech.Select(k => "'" + k.Key + "' x" + k.Value.Count))) + thuTu);
}
sb.AppendLine("TỔNG lỗi: " + loi);
return sb.ToString();
