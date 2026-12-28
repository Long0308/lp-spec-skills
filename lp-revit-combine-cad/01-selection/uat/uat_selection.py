"""UAT 01.Selection qua REST trên model Revit ĐANG MỞ.

Chạy:
    lp-revit-combine-cad serve --allow-write --http 8795        (cửa sổ khác)
    set PYTHONUTF8=1 && python uat_selection.py [--base http://127.0.0.1:8795] [--out report.json]
                                                [--max-systems N] [--max-levels N] [--skip-crop]

Luật của script:
  * Mọi phép KIỂM đọc lại bằng đường ĐỘC LẬP với thứ đang thử: mã C# gửi thẳng vào Revit
    (send_code_to_revit, cổng 8080), không dùng chính API đang thử để tự chấm.
  * Chỉ chạy khi view ban đầu KHÔNG có gì đang ẩn và không Temporary Isolate — nếu có thì dừng,
    vì bước trả nguyên trạng dùng "hiện tất cả" sẽ xoá mất trạng thái ẩn của người dùng.
  * Kết thúc (kể cả khi hỏng giữa chừng) trả view về trạng thái ban đầu rồi ĐO LẠI.
Mã thoát: 0 = mọi ca đạt, 1 = có ca hỏng, 2 = không chạy được.
"""
import argparse
import json
import socket
import sys
import time
import urllib.error
import urllib.request

NO_SYSTEM = "(không thuộc hệ)"


class WrongDocument(Exception):
    """Revit đã chuyển sang tài liệu hoặc VIEW khác giữa lượt UAT — phải dừng, không được gọi tiếp."""


# Ghim tài liệu VÀ view: đặt sau khi đọc status đầu tiên. Mọi lệnh và mọi lần đọc lại đều kiểm trước.
# Chỉ ghim tài liệu là chưa đủ: người dùng bấm sang một mặt bằng của cùng tài liệu thì "hiện tất cả"
# ở bước trả nguyên trạng xoá luôn trạng thái ẩn của mặt bằng đó.
PIN = {"base": None, "doc": None, "view": None}


def check_document():
    """Hỏi lệnh gốc (không mở giao dịch) xem tài liệu và view đang active có đúng thứ đã ghim không."""
    if not PIN["doc"]:
        return
    st = rest(PIN["base"], "/v1/selection/status", {})
    if st.get("document") != PIN["doc"]:
        raise WrongDocument("Revit đang mở '%s', không phải '%s'" % (st.get("document"), PIN["doc"]))
    vid = (st.get("view_info") or {}).get("id")
    if PIN["view"] and vid != PIN["view"]:
        raise WrongDocument("View đang mở là '%s' (id %s), không phải view đã ghim id %s"
                            % (st.get("view"), vid, PIN["view"]))


def guard_code():
    """Đoạn C# chèn ĐẦU mọi mã gửi vào Revit: kiểm tài liệu và view ngay trong lệnh, không còn khe hở
    giữa lúc hỏi status và lúc mã chạy."""
    if not PIN["doc"]:
        return ""
    title = PIN["doc"].replace("\\", "\\\\").replace('"', '\\"')
    return ('{ var __ui = new Autodesk.Revit.UI.UIApplication(document.Application); var __v = __ui.ActiveUIDocument.ActiveView; '
            'if (document.Title != "%s" || (%d > 0 && __v.Id.IntegerValue != %d)) '
            'return "__WRONG__ " + document.Title + " / " + __v.Name + " (id " + __v.Id.IntegerValue + ")"; }\n'
            % (title, PIN["view"] or 0, PIN["view"] or 0))


def rest(base, path, body=None, timeout=180):
    data = None if body is None else json.dumps(body).encode("utf-8")
    req = urllib.request.Request(base + path, data=data, method="GET" if body is None else "POST",
                                 headers={"Content-Type": "application/json"})
    t = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            out = json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        out = json.loads(e.read().decode("utf-8"))
    out["_wall_ms"] = round((time.perf_counter() - t) * 1000, 1)
    return out


def revit_code(code, port=8080, timeout=180):
    """Đường đọc lại độc lập: chạy C# trong Revit, trả chuỗi kết quả.

    send_code luôn bọc một giao dịch lên tài liệu ĐANG MỞ (kể cả khi mã chỉ đọc), làm tài liệu đó mang cờ
    "đã sửa". Vì vậy phải chắc đang đúng tài liệu TRƯỚC khi gửi mã.
    """
    check_document()
    code = guard_code() + code
    s = socket.create_connection(("127.0.0.1", port), timeout=5)
    s.settimeout(timeout)
    s.sendall(json.dumps({"jsonrpc": "2.0", "method": "send_code_to_revit",
                          "params": {"code": code, "parameters": []}, "id": "uat"}).encode("utf-8"))
    buf = b""
    while True:
        chunk = s.recv(65536)
        if not chunk:
            break
        buf += chunk
        try:
            json.loads(buf.decode("utf-8"))
            break
        except ValueError:
            continue
    s.close()
    res = json.loads(buf.decode("utf-8")).get("result") or {}
    if not res.get("success"):
        raise RuntimeError("send_code hỏng: " + str(res.get("errorMessage")))
    val = res.get("result")
    out = json.loads(val) if isinstance(val, str) else val
    if isinstance(out, str) and out.startswith("__WRONG__"):
        raise WrongDocument("mã đọc lại bị chặn trong Revit: đang ở " + out[len("__WRONG__ "):])
    return out


STATE_CODE = r'''
var uiapp = new Autodesk.Revit.UI.UIApplication(document.Application);
var view = uiapp.ActiveUIDocument.ActiveView;
int hid = 0;
foreach (var e in new FilteredElementCollector(document).WhereElementIsNotElementType()) { try { if (e.IsHidden(view)) hid++; } catch { } }
var v3 = view as View3D;
string box = "\"box_active\":false";
if (v3 != null && v3.IsSectionBoxActive)
{
    var b = v3.GetSectionBox(); var t = b.Transform;
    double z0 = System.Math.Min(t.OfPoint(b.Min).Z, t.OfPoint(b.Max).Z) * 304.8, z1 = System.Math.Max(t.OfPoint(b.Min).Z, t.OfPoint(b.Max).Z) * 304.8;
    box = "\"box_active\":true,\"z0\":" + z0.ToString("F1", System.Globalization.CultureInfo.InvariantCulture) + ",\"z1\":" + z1.ToString("F1", System.Globalization.CultureInfo.InvariantCulture)
        + ",\"sx\":" + ((b.Max.X - b.Min.X) * 304.8).ToString("F1", System.Globalization.CultureInfo.InvariantCulture) + ",\"sy\":" + ((b.Max.Y - b.Min.Y) * 304.8).ToString("F1", System.Globalization.CultureInfo.InvariantCulture);
}
int inView = new FilteredElementCollector(document, view.Id).WhereElementIsNotElementType().GetElementCount();
int keepView = 0, keepDoc = 0;
try { foreach (var fid in view.GetFilters()) { var f = document.GetElement(fid); if (f != null && f.Name.StartsWith("LPO_SEL_KEEP_")) keepView++; } } catch { }
foreach (var f in new FilteredElementCollector(document).OfClass(typeof(ParameterFilterElement))) if (f.Name.StartsWith("LPO_SEL_KEEP_")) keepDoc++;
return "{\"view\":\"" + view.Name.Replace("\"", "'") + "\",\"view_id\":" + view.Id.IntegerValue + ",\"view_type\":\"" + view.ViewType + "\",\"hidden\":" + hid + ",\"in_view\":" + inView
     + ",\"keep_view\":" + keepView + ",\"keep_doc\":" + keepDoc
     + ",\"temp\":" + (view.IsTemporaryHideIsolateActive() ? "true" : "false") + ",\"selected\":" + uiapp.ActiveUIDocument.Selection.GetElementIds().Count + "," + box + "}";
'''

LEVELS_CODE = r'''
var sb = new System.Text.StringBuilder("[");
bool first = true;
foreach (var l in new FilteredElementCollector(document).OfClass(typeof(Level)).Cast<Level>().OrderBy(x => x.ProjectElevation))
{
    if (!first) sb.Append(","); first = false;
    sb.Append("{\"name\":\"" + l.Name.Replace("\"", "'") + "\",\"z\":" + (l.ProjectElevation * 304.8).ToString("F1", System.Globalization.CultureInfo.InvariantCulture)
        + ",\"ze\":" + (l.Elevation * 304.8).ToString("F1", System.Globalization.CultureInfo.InvariantCulture) + "}");
}
return sb.Append("]").ToString();
'''

IDS_CODE = r'''
var uiapp = new Autodesk.Revit.UI.UIApplication(document.Application);
var view = uiapp.ActiveUIDocument.ActiveView;
document.Regenerate();
var sb = new System.Text.StringBuilder();
foreach (var id in new FilteredElementCollector(document, view.Id).WhereElementIsNotElementType().ToElementIds()) { sb.Append(id.IntegerValue); sb.Append(','); }
return sb.ToString();
'''

# Không dùng khoá hệ của lõi: đọc thẳng tham số System Type (ống, gió) / Service Type (máng) của từng phần tử
# đang thuộc view. "(trống)" = phần tử ĐỘC LẬP có tham số nhưng chưa gán hệ; "other" = không mang tham số hệ
# (kiến trúc, CAD…); "sub" = phần tử CON chưa gán hệ (family lồng trong family mẹ, đường tâm): chúng ẩn / hiện theo
# vật chủ nên không dùng để chấm (đo 2026-12-28: 307 phụ kiện 'Var. (nested)' biến mất khi family mẹ bị filter ẩn).
VIS_CODE = r'''
var uiapp = new Autodesk.Revit.UI.UIApplication(document.Application);
var view = uiapp.ActiveUIDocument.ActiveView;
document.Regenerate();
var d = new System.Collections.Generic.Dictionary<string, int>();
int other = 0, sub = 0;
System.Collections.Generic.IEnumerable<Element> src;
if (__SEL__) src = uiapp.ActiveUIDocument.Selection.GetElementIds().Select(i => document.GetElement(i));
else src = new FilteredElementCollector(document, view.Id).WhereElementIsNotElementType();
foreach (var e in src)
{
    if (e is MEPSystem) continue;   // hệ lô-gic: không phải vật nhìn thấy, vào/ra tập view theo thành viên; ca Z-01 so riêng từng id
    // Collector theo view còn trả vật VỪA BỊ ẨN theo phần tử một lúc lâu (đo 2026-12-28: 1.353 vật IsHidden=true vẫn
    // nằm trong collector sau khi "chỉ giữ"). "Đang thấy trong view" = thuộc collector VÀ không IsHidden.
    if (!__SEL__) { bool hid = false; try { hid = e.IsHidden(view); } catch { } if (hid) continue; }
    string k = null; bool hasParam = false;
    foreach (var bip in new[] { BuiltInParameter.RBS_PIPING_SYSTEM_TYPE_PARAM, BuiltInParameter.RBS_DUCT_SYSTEM_TYPE_PARAM })
    {
        var p = e.get_Parameter(bip); if (p == null) continue;
        hasParam = true;
        var t = document.GetElement(p.AsElementId()); if (t != null) { k = t.Name; break; }
    }
    if (k == null) { var p = e.get_Parameter(BuiltInParameter.RBS_CTC_SERVICE_TYPE); if (p != null) { hasParam = true; var sv = p.AsString(); if (!string.IsNullOrWhiteSpace(sv)) k = sv.Trim(); } }
    if (k == null)
    {
        var fi0 = e as FamilyInstance;
        bool child = (fi0 != null && fi0.SuperComponent != null)
            || (e.Category != null && ((BuiltInCategory)e.Category.Id.IntegerValue).ToString().Contains("CenterLine"));
        if (child) { sub++; continue; }
    }
    if (k == null && hasParam) k = "(trống)";
    if (k == null) { other++; continue; }
    int n; d.TryGetValue(k, out n); d[k] = n + 1;
}
var sb = new System.Text.StringBuilder("{\"other\":" + other + ",\"sub\":" + sub + ",\"sys\":{");
bool first = true;
foreach (var kv in d) { if (!first) sb.Append(","); first = false; sb.Append("\"" + kv.Key.Replace("\\", "/").Replace("\"", "'") + "\":" + kv.Value); }
return sb.Append("}}").ToString();
'''

# Đọc lại độc lập theo HỆ CỦA CONNECTOR (không dùng lõi): với danh sách hệ được giữ __KEEP__ (ngăn bằng '|'),
#   mine    = vật đang thấy thuộc ÍT NHẤT một hệ giữ (ống theo MEPSystem, thiết bị theo mọi connector)
#   foreign = vật đang thấy có hệ nhưng KHÔNG thuộc hệ giữ nào (phải = 0 sau "chỉ giữ")
#   left    = vật đang thấy, ẩn được, không phải CAD nền, không thuộc hệ giữ (phải = 0 sau "chỉ giữ" kiểu phần tử)
CONN_CODE = r'''
var uiapp = new Autodesk.Revit.UI.UIApplication(document.Application);
var view = uiapp.ActiveUIDocument.ActiveView;
document.Regenerate();
var keep = new System.Collections.Generic.HashSet<string>("__KEEP__".Split('|'));
System.Func<Element, int> cls = null;
cls = e =>
{
    var mc = e as MEPCurve; var fi = e as FamilyInstance; bool any = false;
    if (mc != null && mc.MEPSystem != null) { var t = document.GetElement(mc.MEPSystem.GetTypeId()); if (t != null) { any = true; if (keep.Contains(t.Name)) return 1; } }
    if (fi != null && fi.MEPModel != null && fi.MEPModel.ConnectorManager != null)
        foreach (Connector c in fi.MEPModel.ConnectorManager.Connectors) { MEPSystem sy = null; try { sy = c.MEPSystem; } catch { } if (sy == null) continue; var t = document.GetElement(sy.GetTypeId()); if (t == null) continue; any = true; if (keep.Contains(t.Name)) return 1; }
    if (!any)
    {
        string k = null;
        foreach (var bip in new[] { BuiltInParameter.RBS_PIPING_SYSTEM_TYPE_PARAM, BuiltInParameter.RBS_DUCT_SYSTEM_TYPE_PARAM }) { var p = e.get_Parameter(bip); if (p == null) continue; var t = document.GetElement(p.AsElementId()); if (t != null) { k = t.Name; break; } }
        if (k == null) { var p = e.get_Parameter(BuiltInParameter.RBS_CTC_SERVICE_TYPE); if (p != null && !string.IsNullOrWhiteSpace(p.AsString())) k = p.AsString().Trim(); }
        if (k != null) { any = true; if (keep.Contains(k)) return 1; }
    }
    if (!any && fi != null && fi.SuperComponent != null) return cls(fi.SuperComponent);
    return any ? 2 : 0;
};
int mine = 0, foreign = 0, left = 0; string sample = "";
foreach (var e in new FilteredElementCollector(document, view.Id).WhereElementIsNotElementType())
{
    if (e is MEPSystem || e.Category == null) continue;
    bool hid = false, can = false; try { hid = e.IsHidden(view); can = e.CanBeHidden(view); } catch { }
    if (hid) continue;
    int c = cls(e);
    if (c == 1) { mine++; continue; }
    if (c == 2) { foreign++; if (sample.Length < 300) sample += e.Id.IntegerValue + ":" + e.Category.Name + " "; }
    if (can && !(e is ImportInstance)) left++;
}
return "{\"mine\":" + mine + ",\"foreign\":" + foreign + ",\"left\":" + left + ",\"sample\":\"" + sample.Replace("\\", "/").Replace("\"", "'") + "\"}";
'''

# Thành viên từng hệ, đọc độc lập theo connector trên các category MEP: {hệ: [chỉ thuộc hệ này, nối cả hệ khác]} cho vật
# đang thấy trong view; "union" = số vật thuộc ÍT NHẤT một hệ trong __NAMES__ (ngăn bằng '|').
MEMB_CODE = r'''
var uiapp = new Autodesk.Revit.UI.UIApplication(document.Application);
var view = uiapp.ActiveUIDocument.ActiveView;
var cats = new System.Collections.Generic.List<BuiltInCategory> { BuiltInCategory.OST_DuctCurves, BuiltInCategory.OST_FlexDuctCurves, BuiltInCategory.OST_DuctFitting, BuiltInCategory.OST_DuctAccessory, BuiltInCategory.OST_DuctTerminal, BuiltInCategory.OST_PipeCurves, BuiltInCategory.OST_FlexPipeCurves, BuiltInCategory.OST_PipeFitting, BuiltInCategory.OST_PipeAccessory, BuiltInCategory.OST_Sprinklers, BuiltInCategory.OST_CableTray, BuiltInCategory.OST_CableTrayFitting, BuiltInCategory.OST_Conduit, BuiltInCategory.OST_ConduitFitting, BuiltInCategory.OST_MechanicalEquipment, BuiltInCategory.OST_PlumbingFixtures };
var names = new System.Collections.Generic.HashSet<string>("__NAMES__".Split('|'));
var d = new System.Collections.Generic.Dictionary<string, int[]>(); int union = 0;
foreach (var e in new FilteredElementCollector(document, view.Id).WherePasses(new ElementMulticategoryFilter(cats)).WhereElementIsNotElementType())
{
    bool hid = false; try { hid = e.IsHidden(view); } catch { } if (hid) continue;
    var set = new System.Collections.Generic.HashSet<string>();
    var mc = e as MEPCurve; var fi = e as FamilyInstance;
    if (mc != null) { if (mc.MEPSystem != null) { var t = document.GetElement(mc.MEPSystem.GetTypeId()); if (t != null) set.Add(t.Name); } }
    else if (fi != null && fi.MEPModel != null && fi.MEPModel.ConnectorManager != null)
        foreach (Connector c in fi.MEPModel.ConnectorManager.Connectors) { MEPSystem sy = null; try { sy = c.MEPSystem; } catch { } if (sy == null) continue; var t = document.GetElement(sy.GetTypeId()); if (t != null) set.Add(t.Name); }
    if (set.Count == 0) { var p = e.get_Parameter(BuiltInParameter.RBS_CTC_SERVICE_TYPE); if (p != null && !string.IsNullOrWhiteSpace(p.AsString())) set.Add(p.AsString().Trim()); }
    if (set.Count == 0) continue;
    if (set.Overlaps(names)) union++;
    foreach (var k in set) { int[] a; if (!d.TryGetValue(k, out a)) d[k] = a = new int[2]; a[set.Count > 1 ? 1 : 0]++; }
}
var sb = new System.Text.StringBuilder("{\"union\":" + union + ",\"sys\":{"); bool first = true;
foreach (var kv in d) { if (!first) sb.Append(","); first = false; sb.Append("\"" + kv.Key.Replace("\\", "/").Replace("\"", "'") + "\":[" + kv.Value[0] + "," + kv.Value[1] + "]"); }
return sb.Append("}}").ToString();
'''

# Một thiết bị đang thấy trong view nối ÍT NHẤT hai hệ (đọc theo connector), kèm tên các hệ đó.
SHARED_ID_CODE = r'''
var uiapp = new Autodesk.Revit.UI.UIApplication(document.Application);
var view = uiapp.ActiveUIDocument.ActiveView;
foreach (var e in new FilteredElementCollector(document, view.Id).OfCategory(BuiltInCategory.OST_MechanicalEquipment).WhereElementIsNotElementType())
{
    var fi = e as FamilyInstance; if (fi == null || fi.MEPModel == null || fi.MEPModel.ConnectorManager == null) continue;
    bool hid = false; try { hid = e.IsHidden(view); } catch { } if (hid) continue;
    var set = new System.Collections.Generic.SortedSet<string>();
    foreach (Connector c in fi.MEPModel.ConnectorManager.Connectors) { MEPSystem sy = null; try { sy = c.MEPSystem; } catch { } if (sy == null) continue; var t = document.GetElement(sy.GetTypeId()); if (t != null) set.Add(t.Name); }
    if (set.Count >= 2) return "{\"id\":" + e.Id.IntegerValue + ",\"systems\":[\"" + string.Join("\",\"", set.Select(x => x.Replace("\\", "/").Replace("\"", "'"))) + "\"]}";
}
return "{}";
'''

# Một ống / ống gió đang thấy trong view thuộc đúng hệ __NAME__ (đọc tham số System Type).
ID_OF_CODE = r'''
var uiapp = new Autodesk.Revit.UI.UIApplication(document.Application);
var view = uiapp.ActiveUIDocument.ActiveView;
foreach (var e in new FilteredElementCollector(document, view.Id).OfClass(typeof(MEPCurve)))
{
    var mc = e as MEPCurve; if (mc.MEPSystem == null) continue;
    var t = document.GetElement(mc.MEPSystem.GetTypeId());
    bool hid = false; try { hid = e.IsHidden(view); } catch { }
    if (t != null && t.Name == "__NAME__" && !hid) return e.Id.IntegerValue.ToString();
}
return "0";
'''

# Nhân bản view 3D đang mở (mang theo filter) thành view tạm.
DUP3D_CODE = r'''
var uiapp = new Autodesk.Revit.UI.UIApplication(document.Application);
var v = uiapp.ActiveUIDocument.ActiveView;
if (!v.CanViewBeDuplicated(ViewDuplicateOption.Duplicate)) return "0";
var d = document.GetElement(v.Duplicate(ViewDuplicateOption.Duplicate)) as View;
d.Name = "LPO_UAT_TMP_3D_" + System.DateTime.Now.Ticks;
return d.Id.IntegerValue.ToString();
'''

# Xoá mọi mặt bằng tạm LPO_UAT_TMP_* còn sót (không xoá view đang mở).
TMP_VIEWS_CODE = r'''
var uiapp = new Autodesk.Revit.UI.UIApplication(document.Application);
var act = uiapp.ActiveUIDocument.ActiveView.Id;
var del = new FilteredElementCollector(document).OfClass(typeof(View)).Cast<View>().Where(v => !v.IsTemplate && v.Name.StartsWith("LPO_UAT_TMP_") && v.Id != act).Select(v => v.Id).ToList();
if (del.Count > 0) document.Delete(del);
return del.Count.ToString();
'''

DESCRIBE_CODE = r'''
var sb = new System.Text.StringBuilder();
foreach (var s in "__IDS__".Split(','))
{
    int v; if (!int.TryParse(s, out v)) continue;
    var e = document.GetElement(new ElementId(v));
    sb.Append(v + ":" + (e == null ? "(đã xoá)" : ((e.Category != null ? e.Category.Name : "?") + "/" + e.Name)) + "; ");
}
return sb.ToString();
'''


def vis(selection=False):
    """Đếm theo tham số hệ các phần tử thuộc view (hoặc đang được chọn). Đọc hai lần cách 1 s, lấy lần sau."""
    code = VIS_CODE.replace("__SEL__", "true" if selection else "false")
    if not selection:
        revit_code(code)
        time.sleep(1.0)
    return json.loads(revit_code(code))


def conn(keep_names):
    """Đọc lại theo hệ của connector. Đọc hai lần cách 1 s, lấy lần sau."""
    code = CONN_CODE.replace("__KEEP__", "|".join(keep_names).replace("\\", "\\\\").replace('"', '\\"'))
    revit_code(code)
    time.sleep(1.0)
    return json.loads(revit_code(code))


def memb(names=()):
    """Thành viên từng hệ theo connector (độc lập với lõi)."""
    code = MEMB_CODE.replace("__NAMES__", "|".join(names).replace("\\", "\\\\").replace('"', '\\"'))
    return json.loads(revit_code(code))


def view_ids():
    """Id thuộc view. Đọc hai lần cách nhau 1 s và lấy lần sau: collector theo view cập nhật trễ sau khi đổi ẩn/hiện."""
    revit_code(IDS_CODE)
    time.sleep(1.0)
    return {int(x) for x in revit_code(IDS_CODE).split(",") if x}


BOX_OFF_CODE = r'''
var uiapp = new Autodesk.Revit.UI.UIApplication(document.Application);
var v3 = uiapp.ActiveUIDocument.ActiveView as View3D;
if (v3 != null && v3.IsSectionBoxActive) v3.IsSectionBoxActive = false;
return "ok";
'''


INV = 'System.Globalization.CultureInfo.InvariantCulture'

# Một ống THẲNG nằm ngang trong view đang mở; ưu tiên ống chạy chéo (kiểm xoay khung rõ hơn).
PIPE_CODE = r'''
var uiapp = new Autodesk.Revit.UI.UIApplication(document.Application);
var view = uiapp.ActiveUIDocument.ActiveView;
Element best = null; XYZ bd = null;
foreach (var e in new FilteredElementCollector(document, view.Id).OfCategory(BuiltInCategory.OST_PipeCurves).WhereElementIsNotElementType())
{
    var lc = e.Location as LocationCurve; var ln = lc != null ? lc.Curve as Line : null;
    if (ln == null || ln.Length < 3) continue;
    var d = ln.Direction; if (System.Math.Abs(d.Z) > 0.1) continue;
    if (best == null) { best = e; bd = d; }
    if (System.Math.Abs(d.X) > 0.25 && System.Math.Abs(d.Y) > 0.25) { best = e; bd = d; break; }
}
if (best == null) return "{}";
return "{\"id\":" + best.Id.IntegerValue + ",\"dx\":" + bd.X.ToString("F6", INV) + ",\"dy\":" + bd.Y.ToString("F6", INV) + "}";
'''.replace("INV", INV)

# Hướng, tâm và kích thước Section Box (3D) hoặc Crop Region (mặt bằng) của view đang mở.
FRAME_CODE = r'''
var uiapp = new Autodesk.Revit.UI.UIApplication(document.Application);
var view = uiapp.ActiveUIDocument.ActiveView;
BoundingBoxXYZ b = null; bool on = false; string kind = "";
var v3 = view as View3D; var vp = view as ViewPlan;
if (v3 != null) { on = v3.IsSectionBoxActive; if (on) b = v3.GetSectionBox(); kind = "section_box"; }
else if (vp != null) { on = vp.CropBoxActive; b = vp.CropBox; kind = "crop_region"; }
if (b == null) return "{\"kind\":\"" + kind + "\",\"active\":false}";
var t = b.Transform; var c = t.OfPoint((b.Min + b.Max) * 0.5);
System.Func<double, string> f = x => x.ToString("F4", INV);
return "{\"kind\":\"" + kind + "\",\"active\":" + (on ? "true" : "false") + ",\"view_id\":" + view.Id.IntegerValue
     + ",\"bx\":" + f(t.BasisX.X) + ",\"by\":" + f(t.BasisX.Y)
     + ",\"cx\":" + f(c.X * 304.8) + ",\"cy\":" + f(c.Y * 304.8) + ",\"cz\":" + f(c.Z * 304.8)
     + ",\"sx\":" + f((b.Max.X - b.Min.X) * 304.8) + ",\"sy\":" + f((b.Max.Y - b.Min.Y) * 304.8) + ",\"sz\":" + f((b.Max.Z - b.Min.Z) * 304.8) + "}";
'''.replace("INV", INV)

# Nhân bản MỘT mặt bằng có ống (không view template) thành view tạm để thử xoay Crop Region:
# không đụng mặt bằng thật của dự án. View tạm bị xoá ở cuối.
PLAN_DUP_CODE = r'''
var uiapp = new Autodesk.Revit.UI.UIApplication(document.Application);
int orig = uiapp.ActiveUIDocument.ActiveView.Id.IntegerValue;
ViewPlan pick = null; Element pipe = null; XYZ pd = null; int tried = 0;
foreach (ViewPlan vp in new FilteredElementCollector(document).OfClass(typeof(ViewPlan)))
{
    if (vp.IsTemplate || vp.ViewType != ViewType.FloorPlan || vp.ViewTemplateId != ElementId.InvalidElementId || !vp.CropBoxActive) continue;
    if (!vp.CanViewBeDuplicated(ViewDuplicateOption.Duplicate)) continue;
    if (++tried > 40) break;
    foreach (var e in new FilteredElementCollector(document, vp.Id).OfCategory(BuiltInCategory.OST_PipeCurves).WhereElementIsNotElementType())
    {
        var lc = e.Location as LocationCurve; var ln = lc != null ? lc.Curve as Line : null;
        if (ln == null || ln.Length < 3) continue;
        var d = ln.Direction; if (System.Math.Abs(d.Z) > 0.1) continue;
        if (pipe == null) { pipe = e; pd = d; }
        if (System.Math.Abs(d.X) > 0.25 && System.Math.Abs(d.Y) > 0.25) { pipe = e; pd = d; break; }
    }
    if (pipe != null) { pick = vp; break; }
}
if (pick == null) return "{\"orig\":" + orig + "}";
var dup = document.GetElement(pick.Duplicate(ViewDuplicateOption.Duplicate)) as ViewPlan;
dup.Name = "LPO_UAT_TMP_" + System.DateTime.Now.Ticks;
return "{\"orig\":" + orig + ",\"dup\":" + dup.Id.IntegerValue + ",\"plans_tried\":" + tried + ",\"pipe\":" + pipe.Id.IntegerValue
     + ",\"dx\":" + pd.X.ToString("F6", INV) + ",\"dy\":" + pd.Y.ToString("F6", INV) + "}";
'''.replace("INV", INV)

DELETE_VIEW_CODE = r'''
var v = document.GetElement(new ElementId(__ID__)) as View;
if (v == null) return "gone";
if (!v.Name.StartsWith("LPO_UAT_TMP_")) return "refuse";
document.Delete(v.Id);
return document.GetElement(new ElementId(__ID__)) == null ? "deleted" : "still";
'''


def state():
    return json.loads(revit_code(STATE_CODE))


def mcp_call(base, tool, arguments):
    """Gọi đúng đường của agent: MCP tools/call qua HTTP. Trả structuredContent."""
    arguments = dict(arguments)
    if PIN["doc"]:
        arguments["expect_document"] = PIN["doc"]
    if PIN["view"]:
        arguments["expect_view_id"] = PIN["view"]
    r = rest(base, "/mcp", {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": tool, "arguments": arguments}})
    return (r.get("result") or {}).get("structuredContent") or {"ok": False, "error": r.get("error") or r}


def frame():
    return json.loads(revit_code(FRAME_CODE))


def parallel(fr, dx, dy):
    """|tích có hướng| giữa trục X của khung và hướng ống trên mặt bằng (0 = song song)."""
    import math
    ln = math.hypot(dx, dy) or 1.0
    lb = math.hypot(fr["bx"], fr["by"]) or 1.0
    return abs(fr["bx"] / lb * dy / ln - fr["by"] / lb * dx / ln)


class Uat:
    def __init__(self, base):
        self.base = base
        self.cases = []

    def case(self, cid, name, ok, **info):
        info = {k: v for k, v in info.items() if v is not None}
        self.cases.append({"id": cid, "name": name, "pass": bool(ok), **info})
        print(("  ĐẠT  " if ok else "  HỎNG ") + cid + " · " + name + (" · " + json.dumps(info, ensure_ascii=False) if info else ""))
        return ok

    def skip(self, cid, name, why):
        """Ca KHÔNG KIỂM ĐƯỢC trên model này: ghi rõ, không tính đạt, không lặng lẽ biến mất."""
        self.cases.append({"id": cid, "name": name, "pass": None, "skipped": why})
        print("  BỎ   " + cid + " · " + name + " · " + why)

    def op(self, name, body=None, pin_view=True):
        body = dict(body or {})
        if PIN["doc"]:
            body["expect_document"] = PIN["doc"]   # lõi từ chối khi tab khác đang active
        if PIN["view"] and pin_view:
            body["expect_view_id"] = PIN["view"]   # … và khi view khác của cùng tài liệu đang active
        r = rest(self.base, "/v1/selection/" + name, body)
        if (r.get("error") or {}).get("code") in ("wrong_document", "wrong_view"):
            raise WrongDocument(r["error"].get("message"))
        return r

    def wait_view(self, view_id, tries=20):
        """Chờ Revit đổi sang view CHỦ ĐÍCH rồi ghim view đó."""
        for _ in range(tries):
            st = self.op("status", pin_view=False)
            if (st.get("view_info") or {}).get("id") == view_id:
                PIN["view"] = view_id
                return True
            time.sleep(0.5)
        return False

    def systems(self):
        r = self.op("systems")
        return {x["system"]: x for x in r.get("systems", [])}, r


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:8795")
    ap.add_argument("--out", default="uat_report.json")
    ap.add_argument("--max-systems", type=int, default=0)
    ap.add_argument("--max-levels", type=int, default=0)
    ap.add_argument("--skip-crop", action="store_true")
    ap.add_argument("--restore-only", action="store_true",
                    help="chỉ trả view đang mở về sạch (hiện tất cả, gỡ filter của tool, bỏ cô lập, tắt Section Box, "
                         "xoá mặt bằng tạm) rồi thoát; phải kèm --confirm-view")
    ap.add_argument("--confirm-view", default="", help="tên view đang mở, bắt buộc với --restore-only")
    ap.add_argument("--skip-plan", action="store_true", help="bỏ ca xoay Crop Region trên mặt bằng tạm")
    ap.add_argument("--spec", default="", help="TSV registry hệ của template (cột system_type) để đối chiếu")
    a = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    u = Uat(a.base)
    report = {"started": time.strftime("%Y-%m-%d %H:%M:%S"), "base": a.base}

    # ── 0. Cửa REST + trạng thái ban đầu ────────────────────────────────────────────────
    health = rest(a.base, "/health")
    ops = rest(a.base, "/v1/ops")
    report["health"] = health
    if not health.get("ok"):
        print("Không tới được Revit:", health)
        return 2
    u.case("R-01", "GET /health tới được Revit", health.get("ok"), via=health.get("via"), wall_ms=health["_wall_ms"])
    u.case("R-02", "GET /v1/ops trả danh sách thao tác", len(ops.get("ops", [])) >= 29, ops=len(ops.get("ops", [])), api=ops.get("api"))
    bad = u.op("khong_co_op")
    u.case("R-03", "op lạ bị từ chối (404 unknown_op)", bad.get("error", {}).get("code") == "unknown_op")

    st = u.op("status")
    report["document"] = st.get("document")
    PIN["base"], PIN["doc"] = a.base, st.get("document")
    PIN["view"] = (st.get("view_info") or {}).get("id")
    base_state = state()
    report["baseline"] = base_state
    print("Tài liệu:", st.get("document"), "| view:", base_state["view"], base_state["view_type"], "| baseline:", base_state)
    if base_state.get("view_id") != PIN["view"]:
        print("DỪNG: view đổi ngay lúc bắt đầu (status id %s, đọc lại id %s)." % (PIN["view"], base_state.get("view_id")))
        return 2
    if a.restore_only:
        if a.confirm_view != base_state["view"]:
            print("DỪNG: --restore-only sẽ HIỆN TẤT CẢ, gỡ filter LPO_SEL_KEEP_*, bỏ cô lập và TẮT Section Box của view '%s'. "
                  "Chạy lại với --confirm-view \"%s\" nếu đúng là view cần dọn." % (base_state["view"], base_state["view"]))
            return 2
        r_un = u.op("unhide", {"all": True})
        revit_code(BOX_OFF_CODE)
        u.op("select", {"element_ids": []})
        print("Xoá mặt bằng tạm LPO_UAT_TMP_*:", revit_code(TMP_VIEWS_CODE))
        end = state()
        print("Đã trả view về sạch:", end, "| unhide:", r_un.get("ok"), r_un.get("error"))
        return 0 if end["hidden"] == 0 and not end["temp"] and not end["box_active"] and end["keep_view"] == 0 else 1
    if base_state["view_type"] != "ThreeD":
        print("DỪNG: UAT này cần view 3D đang active.")
        return 2
    # Bước trả nguyên trạng dùng "hiện tất cả", tắt Section Box, gỡ filter của tool và bỏ chọn. Bất cứ thứ gì
    # trong đó người dùng đang có sẵn đều sẽ MẤT ⇒ không chạy, không cố "nhớ rồi dựng lại".
    blockers = []
    if base_state["hidden"] != 0:
        blockers.append("%d phần tử đang ẩn" % base_state["hidden"])
    if base_state["temp"]:
        blockers.append("đang cô lập / ẩn tạm")
    if base_state["box_active"]:
        blockers.append("đang có Section Box")
    if base_state["keep_view"] or base_state["keep_doc"]:
        blockers.append("còn %d filter LPO_SEL_KEEP_* trong tài liệu (%d gắn view này)" % (base_state["keep_doc"], base_state["keep_view"]))
    if base_state["selected"]:
        blockers.append("%d phần tử đang được chọn" % base_state["selected"])
    if blockers:
        print("DỪNG, không chạy để khỏi làm mất trạng thái của người dùng:", "; ".join(blockers) + ".",
              "Mở một view 3D sạch (không ẩn, không Section Box, không chọn gì) rồi chạy lại.")
        return 2

    ids0 = view_ids()
    sys0, r0 = u.systems()
    targets = [k for k, v in sys0.items() if v.get("in_view", 0) > 0 and k != NO_SYSTEM]
    targets.sort(key=lambda k: -sys0[k]["in_view"])
    if a.max_systems:
        targets = targets[: a.max_systems]
    report["systems_in_view"] = len(targets)
    report["system_types_defined"] = r0.get("system_types_defined")
    u.case("S-00", "systems: liệt kê hệ", r0.get("ok") and len(targets) > 0, he_trong_view=len(targets),
           system_type_da_khai=r0.get("system_types_defined"), ms=r0.get("ms"))

    memb0 = memb()
    lech_dem = {k: [v.get("in_view"), sum(memb0["sys"].get(k, [0, 0])), v.get("shared"), memb0["sys"].get(k, [0, 0])[1]]
                for k, v in sys0.items() if k != NO_SYSTEM and v.get("in_view", 0) > 0
                and (v.get("in_view") != sum(memb0["sys"].get(k, [0, 0])))}
    u.case("S-00b", "systems khớp phép đếm độc lập theo connector (số đang thấy của từng hệ)", not lech_dem,
           so_he=len(targets), lech=lech_dem or None)

    try:
        # ── 0b. Luồng agent: "chọn hệ SA và RA" → skill → tool MCP → Revit ──────────────────
        tl = rest(a.base, "/mcp", {"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
        tool_names = [t["name"] for t in (tl.get("result") or {}).get("tools", [])]
        u.case("W-01", "MCP có tool selection_system_visibility và selection_systems",
               "selection_system_visibility" in tool_names and "selection_systems" in tool_names, so_tool=len(tool_names))
        by_abbr = {}
        for k, v in sys0.items():
            if v.get("abbreviation") and v.get("in_view", 0) > 0:
                by_abbr.setdefault(v["abbreviation"].upper(), []).append(k)
        want = [x for x in ("SA", "RA") if x in by_abbr] or sorted(by_abbr)[:2]
        if want:
            names_exp = sorted(nm for ab in want for nm in by_abbr[ab])
            n_exp = sum(sys0[nm]["in_view"] for nm in names_exp)
            union_exp = memb(names_exp)["union"]
            w = mcp_call(a.base, "selection_system_visibility", {"systems": want, "mode": "select"})
            s_w = state()
            sel_v = vis(selection=True)   # đọc lại độc lập: vùng chọn thật gồm những hệ nào (theo tham số của phần tử)
            la = sorted(k for k in sel_v["sys"] if k not in names_exp and k != "(trống)")
            u.case("W-02", "agent: chọn hệ %s bằng mã viết tắt qua MCP" % " và ".join(want),
                   w.get("ok") is True and sorted(w.get("matched_systems", [])) == names_exp
                   and w.get("elements") == union_exp
                   and s_w["selected"] == w.get("selected") and s_w["hidden"] == 0
                   and not la and sum(sel_v["sys"].values()) > 0,
                   he_khop=w.get("matched_systems"), phan_tu=w.get("elements"), mong_doc_lap=union_exp, dung_chung=w.get("shared_elements"),
                   cach_nhiet=w.get("insulation"),
                   da_chon=w.get("selected"), revit_dang_chon=s_w["selected"], vung_chon_theo_tham_so=sel_v["sys"],
                   khong_mang_tham_so_he=sel_v["other"], tham_so_he_de_trong=sel_v["sys"].get("(trống)"), he_la_trong_vung_chon=la or None, ms=w.get("ms"), loi=w.get("error"))
            wn = mcp_call(a.base, "selection_system_visibility", {"systems": names_exp[:1], "mode": "select"})
            u.case("W-03", "agent: chọn hệ bằng tên đầy đủ " + names_exp[0],
                   wn.get("ok") is True and wn.get("elements") == sys0[names_exp[0]]["in_view"] and state()["selected"] == wn.get("selected"),
                   phan_tu=wn.get("elements"), da_chon=wn.get("selected"), loi=wn.get("error"))
            u.op("select", {"element_ids": []})
            u.case("W-04", "bỏ chọn", state()["selected"] == 0)
        else:
            u.case("W-02", "agent: chọn hệ bằng mã viết tắt qua MCP", False, loi="model không có hệ nào có mã viết tắt trong view")

        # ── 1. Ẩn rồi hiện TỪNG hệ ──────────────────────────────────────────────────────
        rows = []
        for i, name in enumerate(targets):
            n0 = sys0[name]["in_view"]
            h = u.op("system_visibility", {"systems": [name], "mode": "hide"})
            after, _ = u.systems()
            sk = memb0["sys"].get(name, [0, 0])[1]   # vật nối cả hệ khác (đếm ĐỘC LẬP theo connector): phải Ở LẠI
            ok_hide = (h.get("ok") is True and after[name]["in_view"] == sk and after[name]["hidden"] == n0 - sk
                       and all(after[k]["in_view"] == sys0[k]["in_view"] for k in sys0 if k != name))
            # đọc lại độc lập cho MỌI hệ: số phần tử ẩn thật trong Revit = số API báo đã ẩn (phần tử + lớp bọc + đường tâm)
            indep = state()["hidden"]
            ok_hide = ok_hide and indep == h.get("hidden_now")
            s = u.op("system_visibility", {"systems": [name], "mode": "show"})
            back, _ = u.systems()
            ok_show = (s.get("ok") is True and back[name]["in_view"] == n0 and back[name]["hidden"] == 0
                       and all(back[k]["in_view"] == sys0[k]["in_view"] for k in sys0))
            rows.append({"system": name, "elements": n0, "insulation": h.get("insulation"),
                         "hide_ms": h.get("ms"), "show_ms": s.get("ms"), "hide": ok_hide, "show": ok_show,
                         "independent_hidden": indep, "msg": None if ok_hide and ok_show else [h.get("message"), s.get("message")]})
            u.case("S-%02d" % (i + 1), "ẩn/hiện hệ " + name, ok_hide and ok_show, n=n0, dung_chung_o_lai=sk or None, cach_nhiet=h.get("insulation"),
                   an_ms=h.get("ms"), hien_ms=s.get("ms"), doc_lap=indep,
                   loi=None if ok_hide and ok_show else {"an": h.get("error") or h.get("message"), "hien": s.get("error") or s.get("message"),
                                                          "sau_an": [after[name].get("in_view"), after[name].get("hidden")],
                                                          "sau_hien": [back[name].get("in_view"), back[name].get("hidden")],
                                                          "he_khac_doi": [k for k in sys0 if k != name and after[k]["in_view"] != sys0[k]["in_view"]][:5]})
        report["per_system"] = rows
        mid = state()
        u.case("S-99", "sau vòng ẩn/hiện: không còn phần tử nào ẩn (đọc lại độc lập)",
               mid["hidden"] == 0 and mid["in_view"] == base_state["in_view"], hidden=mid["hidden"], in_view=mid["in_view"])

        # ── 2. Tên hệ sai / khớp chứa ───────────────────────────────────────────────────
        nf = u.op("system_visibility", {"systems": ["HE-KHONG-TON-TAI"], "mode": "hide"})
        u.case("N-01", "tên hệ không tồn tại bị từ chối, không ẩn gì",
               nf.get("ok") is False and state()["hidden"] == 0, code=nf.get("error", {}).get("code"))

        # ── 3. Cô lập một hệ ────────────────────────────────────────────────────────────
        iso_name = targets[min(len(targets) - 1, len(targets) // 2)]
        iso = u.op("system_visibility", {"systems": [iso_name], "mode": "isolate", "pad_mm": 500})
        s_iso = state()
        u.case("I-01", "cô lập hệ " + iso_name + " (Temporary Isolate + Section Box)",
               iso.get("ok") is True and s_iso["temp"] is True and s_iso["box_active"] is True,
               ms=iso.get("ms"), temp=s_iso["temp"], box=s_iso.get("box_active"), msg=iso.get("message"))
        un = u.op("unhide", {"all": True})
        s_un = state()
        u.case("I-02", "bỏ cô lập (unhide all)", un.get("ok") is True and s_un["temp"] is False and s_un["hidden"] == 0,
               ms=un.get("ms"), loi=un.get("error"))
        # cô lập hệ A rồi cô lập hệ B: B phải thay A (không báo "không có gì")
        # Lúc này view đang có Section Box (I-01 dựng): collector theo view bị khung cắt, nên số mong đợi
        # là số phần tử của hệ B NẰM TRONG KHUNG, đọc ngay trước khi thử.
        a_name, b_name = targets[0], targets[min(1, len(targets) - 1)]
        in_box, _ = u.systems()
        u.op("system_visibility", {"systems": [a_name], "mode": "isolate"})
        ib = u.op("system_visibility", {"systems": [b_name], "mode": "isolate"})
        sb_ = state()
        u.case("I-03", "cô lập %s rồi cô lập %s (thay thế, trong khung)" % (a_name, b_name),
               ib.get("ok") is True and sb_["temp"] is True and ib.get("elements") == in_box[b_name]["in_view"]
               and ib.get("limited_to_view_bounds") is True,
               phan_tu=ib.get("elements"), mong=in_box[b_name]["in_view"], ca_he=sys0[b_name]["in_view"], loi=ib.get("error"))
        un = u.op("unhide", {"all": True})
        u.case("I-04", "bỏ cô lập lần hai", un.get("ok") is True and state()["temp"] is False, loi=un.get("error"))
        # Ẩn hệ khi ĐANG CÓ Section Box: phải ẩn cả phần ngoài khung. Kiểm bằng cách tắt khung rồi đếm.
        hb = u.op("system_visibility", {"systems": [b_name], "mode": "hide"})
        revit_code(BOX_OFF_CODE)
        nobox, _ = u.systems()
        u.case("H-01", "ẩn hệ %s lúc có Section Box: tắt khung vẫn không lòi" % b_name,
               hb.get("ok") is True and nobox[b_name]["in_view"] == memb0["sys"].get(b_name, [0, 0])[1]
               and nobox[b_name]["hidden"] == sys0[b_name]["in_view"] - memb0["sys"].get(b_name, [0, 0])[1],
               an=hb.get("hidden_now"), con_hien_sau_khi_tat_khung=nobox[b_name]["in_view"], loi=hb.get("error"))
        sh = u.op("system_visibility", {"systems": [b_name], "mode": "show"})
        u.case("H-02", "hiện lại hệ %s" % b_name, sh.get("ok") is True and state()["hidden"] == 0, loi=sh.get("error"))
        # dựng lại khung cho phần crop theo tầng
        u.op("system_visibility", {"systems": [iso_name], "mode": "isolate", "pad_mm": 500})
        u.op("unhide", {"all": True})

        # Cô lập nhanh (không khung): phải cô lập đúng số phần tử và KHÔNG bật Section Box.
        revit_code(BOX_OFF_CODE)
        fz = u.op("system_visibility", {"systems": [targets[0]], "mode": "isolate", "box": False})
        s_fz = state()
        u.case("I-05", "cô lập nhanh %s (không dựng khung)" % targets[0],
               fz.get("ok") is True and s_fz["temp"] is True and s_fz["box_active"] is False
               and fz.get("isolated", 0) >= sys0[targets[0]]["in_view"],
               ms=fz.get("ms"), co_lap=fz.get("isolated"), he=sys0[targets[0]]["in_view"], loi=fz.get("error"))
        un = u.op("unhide", {"all": True})
        u.case("I-06", "bỏ cô lập nhanh", un.get("ok") is True and state()["temp"] is False, ms=un.get("ms"), loi=un.get("error"))
        u.op("system_visibility", {"systems": [iso_name], "mode": "isolate", "pad_mm": 500})   # dựng lại khung cho phần crop
        u.op("unhide", {"all": True})

        # ── 4. Crop theo từng tầng trên Section Box hiện có ─────────────────────────────
        if not a.skip_crop:
            levels = json.loads(revit_code(LEVELS_CODE))
            report["levels"] = len(levels)
            # Section Box tính theo toạ độ nội bộ (ProjectElevation). Tool đang đọc Level.Elevation: hai số này
            # tách nhau khi Elevation Base của Level = Shared/Survey ⇒ trên model như thế các ca C-xx sẽ ĐỎ đúng.
            shift = max((abs(l["z"] - l["ze"]) for l in levels), default=0.0)
            report["level_elevation_vs_project_mm"] = shift
            print("Level.Elevation lệch ProjectElevation tối đa: %.1f mm%s" % (shift, "" if shift > 1 else " (model này không phân biệt được hai cách đọc)"))
            crop_rows = []
            picks = list(range(len(levels)))
            if a.max_levels:
                picks = picks[: a.max_levels]
            box0 = state()
            for i in picks:
                lv = levels[i]
                r = u.op("crop_by_level", {"level": lv["name"], "offset_mm": 0})
                s = state()
                z0e = lv["z"]
                z1e = levels[i + 1]["z"] if i + 1 < len(levels) else lv["z"] + 4000.0
                ok = (r.get("ok") is True and s.get("box_active") and abs(s["z0"] - z0e) <= 1.0 and abs(s["z1"] - z1e) <= 1.0
                      and abs(s["sx"] - box0["sx"]) <= 1.0 and abs(s["sy"] - box0["sy"]) <= 1.0)
                crop_rows.append({"level": lv["name"], "expect": [z0e, z1e], "got": [s.get("z0"), s.get("z1")],
                                  "ms": r.get("ms"), "pass": ok, "msg": None if ok else r.get("message")})
                u.case("C-%02d" % (i + 1), "crop tầng " + lv["name"], ok, mong=[z0e, z1e], do=[s.get("z0"), s.get("z1")], ms=r.get("ms"))
            report["per_level"] = crop_rows
            # mode bám sàn kết cấu: chỉ kiểm chạy được và khung vẫn nằm trong dải tầng ± 1 tầng
            if levels:
                mid_lv = levels[len(levels) // 2]
                r = u.op("crop_by_level", {"level": mid_lv["name"], "by_structural_slab": True, "offset_mm": 0})
                s = state()
                u.case("C-90", "crop bám sàn kết cấu tại " + mid_lv["name"], r.get("ok") is True and s.get("box_active"),
                       do=[s.get("z0"), s.get("z1")], msg=r.get("message"))

            # ── 4b. Tầng hầm 1 · dải hầm 2 → hầm 1 · dải tầng trên tháp ────────────────────
            neg = [i for i, l in enumerate(levels) if l["z"] < -1.0]
            ranges = []
            if neg:
                b1 = neg[-1]
                ranges.append(("C-B1", "tầng hầm trên cùng " + levels[b1]["name"], b1, b1))
            else:
                u.skip("C-B1", "crop tầng hầm trên cùng", "model không có Level nào dưới cốt 0")
            if len(neg) >= 2:
                ranges.append(("C-B12", "dải hầm %s → %s" % (levels[neg[-2]]["name"], levels[neg[-1]]["name"]), neg[-2], neg[-1]))
            else:
                u.skip("C-B12", "crop dải hai tầng hầm", "model có %d Level dưới cốt 0, cần 2" % len(neg))
            k = int(len(levels) * 2 / 3)
            if k + 3 < len(levels):
                ranges.append(("C-T1", "một tầng tháp " + levels[k]["name"], k, k))
                ranges.append(("C-T13", "dải 3 tầng tháp %s → %s" % (levels[k]["name"], levels[k + 2]["name"]), k, k + 2))
            else:
                u.skip("C-T13", "crop dải 3 tầng tháp", "model chỉ có %d Level" % len(levels))
            rng_rows = []
            for cid, label, lo, hi in ranges:
                body = {"level": levels[lo]["name"], "offset_mm": 0}
                if hi != lo:
                    body["to_level"] = levels[hi]["name"]
                r = u.op("crop_by_level", body)
                s = state()
                z0e = levels[lo]["z"]
                z1e = levels[hi + 1]["z"] if hi + 1 < len(levels) else levels[hi]["z"] + 4000.0
                ok = (r.get("ok") is True and s.get("box_active") and abs(s["z0"] - z0e) <= 1.0 and abs(s["z1"] - z1e) <= 1.0
                      and abs(s["sx"] - box0["sx"]) <= 1.0 and abs(s["sy"] - box0["sy"]) <= 1.0)
                rng_rows.append({"case": cid, "label": label, "expect": [z0e, z1e], "got": [s.get("z0"), s.get("z1")], "ms": r.get("ms"), "pass": ok})
                u.case(cid, "crop " + label, ok, mong=[z0e, z1e], do=[s.get("z0"), s.get("z1")], ms=r.get("ms"), loi=r.get("error"))
            report["level_ranges"] = rng_rows

            # ── 4c. Chọn ống rồi xoay Section Box song song ống (giữ tâm và kích thước) ────
            pipe = json.loads(revit_code(PIPE_CODE))
            f_pre = frame() if pipe.get("id") else {}
            if pipe.get("id") and f_pre.get("bx") is not None and parallel(f_pre, pipe["dx"], pipe["dy"]) <= 0.1:
                # Ống vốn đã song song khung: lệnh không cần xoay gì mà ca vẫn xanh ⇒ không chứng minh được.
                u.skip("R-3D", "xoay Section Box song song ống (3D)", "ống tìm được đã song song khung từ đầu (không có ống chéo trong khung)")
            elif pipe.get("id"):
                f0 = f_pre
                r = u.op("rotate_box_to_element", {"element_id": pipe["id"]})
                f1 = frame()
                dev = parallel(f1, pipe["dx"], pipe["dy"])
                keep = all(abs(f1[k2] - f0[k2]) <= 1.0 for k2 in ("cx", "cy", "cz", "sx", "sy", "sz"))
                sel_after = state()["selected"]
                u.case("R-3D", "xoay Section Box song song ống (3D)", r.get("ok") is True and dev < 1e-3 and keep and sel_after == 0,
                       lech_truoc=round(parallel(f0, pipe["dx"], pipe["dy"]), 5),
                       lech=round(dev, 5), giu_tam_va_kich_thuoc=keep, ms=r.get("ms"), con_chon=sel_after, loi=r.get("error"),
                       truoc=[f0["bx"], f0["by"]], sau=[f1["bx"], f1["by"]], ong=[pipe["dx"], pipe["dy"]])
                report["rotate_3d"] = {"pipe": pipe, "before": f0, "after": f1, "deviation": dev, "ms": r.get("ms")}
            else:
                u.skip("R-3D", "xoay Section Box song song ống (3D)", "không tìm được ống thẳng nằm ngang trong khung")

        # ── 5. Chỉ giữ một hệ (ẩn từng phần tử) — đọc lại bằng tham số hệ của từng phần tử thuộc view ──
        revit_code(BOX_OFF_CODE)
        v0 = vis()
        report["vis_baseline"] = v0
        named = [k for k in sorted(v0["sys"], key=lambda k: -v0["sys"][k]) if k != "(trống)" and k in sys0]
        keep = named[0] if named else targets[0]
        keep_b = named[1] if len(named) > 1 else None

        def others_left(v, kept):
            return {k2: n2 for k2, n2 in v["sys"].items() if k2 not in kept and k2 != "(trống)" and n2 > 0}

        c0 = conn([keep])
        k = u.op("system_visibility", {"systems": [keep], "mode": "keep_only"})
        v1 = vis()
        c1 = conn([keep])
        s_k = state()
        # Đọc lại theo connector: vật của hệ giữ (kể cả thiết bị nối nhiều hệ) còn đủ; không còn vật hệ khác;
        # không còn gì ẩn được mà chưa ẩn (kiến trúc…), trừ CAD nền; không tự dựng Section Box.
        u.case("K-01", "chỉ giữ hệ " + keep + " (ẩn mọi thứ khác theo phần tử)",
               k.get("ok") is True and v1["sys"].get(keep, 0) == v0["sys"].get(keep, 0) and not others_left(v1, [keep])
               and c1["mine"] == c0["mine"] and c1["foreign"] == 0 and c1["left"] == 0 and s_k["box_active"] is False,
               giu=v1["sys"].get(keep, 0), mong=v0["sys"].get(keep, 0), he_khac_con=others_left(v1, [keep]) or None,
               theo_connector={"cua_he_giu": [c0["mine"], c1["mine"]], "he_khac_con": c1["foreign"], "con_an_duoc": c1["left"], "mau": c1["sample"] or None},
               tu_dung_khung=s_k["box_active"], ms=k.get("ms"), msg=k.get("message"), loi=k.get("error"))
        grp = u.op("hidden_groups")
        u.case("K-02", "hidden_groups liệt kê nhóm đang ẩn", grp.get("ok") is True and len(grp.get("systems", [])) > 0,
               so_he=len(grp.get("systems", [])), ms=grp.get("ms"))
        if keep_b:
            # Chỗ hai bản TÁCH nhau: bản cũ dò hệ theo view nên hệ B (đang ẩn) báo "không hệ nào khớp".
            kb = u.op("system_visibility", {"systems": [keep_b], "mode": "keep_only"})
            v1b = vis()
            u.case("K-04", "chỉ giữ %s rồi chỉ giữ %s (thay thế)" % (keep, keep_b),
                   kb.get("ok") is True and v1b["sys"].get(keep_b, 0) == v0["sys"].get(keep_b, 0) and not others_left(v1b, [keep_b]),
                   giu=v1b["sys"].get(keep_b, 0), mong=v0["sys"].get(keep_b, 0), he_khac_con=others_left(v1b, [keep_b]) or None,
                   hien_lai=kb.get("reshown"), ms=kb.get("ms"), loi=kb.get("error"))
        else:
            u.skip("K-04", "chỉ giữ A rồi chỉ giữ B", "view chỉ có một hệ mang tham số hệ")
        un = u.op("unhide", {"all": True})
        revit_code(BOX_OFF_CODE)   # "chỉ giữ" kiểu phần tử dựng Section Box quanh vùng giữ; mốc v0 đo lúc không khung
        v2 = vis()
        u.case("K-03", "hiện tất cả sau khi chỉ giữ: mọi hệ trở lại đủ", un.get("ok") is True and state()["hidden"] == 0 and v2 == v0,
               ms=un.get("ms"), loi=un.get("error"),
               lech={k2: [v0["sys"].get(k2, 0), v2["sys"].get(k2, 0)] for k2 in set(v0["sys"]) | set(v2["sys"])
                     if v0["sys"].get(k2, 0) != v2["sys"].get(k2, 0)} or None)

        # ── 5a. Op keep_only THEO VÙNG CHỌN (01.25), A rồi B — bản 1.8.3 còn chạy đường cũ ở đây ─────
        id_a = int(revit_code(ID_OF_CODE.replace("__NAME__", keep)))
        id_b = int(revit_code(ID_OF_CODE.replace("__NAME__", keep_b))) if keep_b else 0
        if id_a and id_b:
            ka = u.op("keep_only", {"element_ids": [id_a]})
            va = vis()
            kb2 = u.op("keep_only", {"element_ids": [id_b]})
            vb = vis()
            cb = conn([keep_b])
            s_b2 = state()
            u.case("K-05", "op keep_only theo một ống của %s rồi một ống của %s (thay thế, không dựng khung)" % (keep, keep_b),
                   ka.get("ok") is True and va["sys"].get(keep, 0) == v0["sys"].get(keep, 0) and not others_left(va, [keep])
                   and kb2.get("ok") is True and vb["sys"].get(keep_b, 0) == v0["sys"].get(keep_b, 0) and not others_left(vb, [keep_b])
                   and cb["foreign"] == 0 and cb["left"] == 0 and s_b2["box_active"] is False,
                   giu_a=[va["sys"].get(keep, 0), v0["sys"].get(keep, 0)], giu_b=[vb["sys"].get(keep_b, 0), v0["sys"].get(keep_b, 0)],
                   he_khac_con=others_left(vb, [keep_b]) or None, con_an_duoc=cb["left"], tu_dung_khung=s_b2["box_active"],
                   he_giu=kb2.get("kept_systems"), ms=[ka.get("ms"), kb2.get("ms")], loi=ka.get("error") or kb2.get("error"))
            un5 = u.op("unhide", {"all": True})
            u.case("K-06", "hiện tất cả sau op keep_only", un5.get("ok") is True and vis() == v0 and state()["hidden"] == 0, ms=un5.get("ms"))
        else:
            u.skip("K-05", "op keep_only theo vùng chọn, A rồi B", "không lấy được ống của hai hệ trong view")

        # ── 5a2. Hệ có thiết bị dùng chung với hệ khác: "chỉ giữ" không được ẩn thiết bị của hệ được giữ ──
        shared_sys = sorted((k2 for k2, v2 in sys0.items() if v2.get("shared", 0) > 0 and v2.get("in_view", 0) > 0 and k2 != NO_SYSTEM),
                            key=lambda k2: -sys0[k2]["shared"])
        if shared_sys:
            ss = shared_sys[0]
            cs0 = conn([ss])
            for cid, mth in (("K-07", "elements"), ("KF-07", "filter")):
                kk = u.op("system_visibility", {"systems": [ss], "mode": "keep_only", "method": mth})
                cs1 = conn([ss])
                u.case(cid, "chỉ giữ %s (%d vật dùng chung với hệ khác) bằng %s: thiết bị của hệ giữ còn đủ" % (ss, sys0[ss]["shared"], mth),
                       kk.get("ok") is True and cs1["mine"] == cs0["mine"] and cs1["foreign"] == 0,
                       cua_he_giu=[cs0["mine"], cs1["mine"]], he_khac_con=cs1["foreign"], mau=cs1["sample"] or None,
                       an_theo_phan_tu=kk.get("hidden_by_element"), ms=kk.get("ms"), loi=kk.get("error"))
                unk = u.op("unhide", {"all": True})
                if not (unk.get("ok") is True and vis() == v0):
                    u.case(cid + "-X", "hiện tất cả sau " + cid, False, loi=unk.get("error"))
        else:
            u.skip("K-07", "chỉ giữ hệ có thiết bị dùng chung", "model không có hệ nào có vật nối nhiều hệ trong view")

        # ── 5a3. Op keep_only với seed là THIẾT BỊ nối nhiều hệ: giữ đúng mọi hệ của thiết bị đó ─────
        sh = json.loads(revit_code(SHARED_ID_CODE))
        if sh.get("id"):
            ck0 = conn(sh["systems"])
            k8 = u.op("keep_only", {"element_ids": [sh["id"]]})
            ck1 = conn(sh["systems"])
            u.case("K-08", "op keep_only theo một thiết bị nối %d hệ: giữ đúng các hệ đó" % len(sh["systems"]),
                   k8.get("ok") is True and sorted(k8.get("kept_systems") or []) == sorted(sh["systems"])
                   and ck1["mine"] == ck0["mine"] and ck1["foreign"] == 0 and ck1["left"] == 0,
                   he_cua_thiet_bi=sh["systems"], he_giu=k8.get("kept_systems"), cua_he_giu=[ck0["mine"], ck1["mine"]],
                   he_khac_con=ck1["foreign"], con_an_duoc=ck1["left"], ms=k8.get("ms"), loi=k8.get("error"))
            un8 = u.op("unhide", {"all": True})
            if not (un8.get("ok") is True and vis() == v0):
                u.case("K-08-X", "hiện tất cả sau K-08", False, loi=un8.get("error"))
        else:
            u.skip("K-08", "op keep_only theo thiết bị nối nhiều hệ", "view không có thiết bị nào nối từ hai hệ trở lên")

        # ── 5a4. Giữ A bằng FILTER rồi giữ B bằng PHẦN TỬ (đường chuyển filter → elements) ─────
        if keep_b:
            kfa = u.op("system_visibility", {"systems": [keep], "mode": "keep_only", "method": "filter"})
            keb = u.op("system_visibility", {"systems": [keep_b], "mode": "keep_only", "method": "elements"})
            v10 = vis()
            c10 = conn([keep_b])
            s10 = state()
            u.case("KF-10", "giữ %s bằng filter rồi giữ %s bằng phần tử: không sót hệ khác, filter cũ đã gỡ" % (keep, keep_b),
                   kfa.get("ok") is True and keb.get("ok") is True and v10["sys"].get(keep_b, 0) == v0["sys"].get(keep_b, 0)
                   and not others_left(v10, [keep_b]) and c10["foreign"] == 0 and c10["left"] == 0 and s10["keep_view"] == 0,
                   giu=[v10["sys"].get(keep_b, 0), v0["sys"].get(keep_b, 0)], he_khac_con=others_left(v10, [keep_b]) or None,
                   theo_connector=[c10["foreign"], c10["left"]], filter_con=s10["keep_view"], go_filter=keb.get("keep_filters_removed"),
                   ms=[kfa.get("ms"), keb.get("ms")], loi=kfa.get("error") or keb.get("error"))
            un10 = u.op("unhide", {"all": True})
            u.case("KF-11", "hiện tất cả sau filter → phần tử: về đủ, không còn filter", un10.get("ok") is True and vis() == v0
                   and state()["keep_doc"] == 0, ms=un10.get("ms"), loi=un10.get("error"))
        else:
            u.skip("KF-10", "giữ bằng filter rồi giữ bằng phần tử", "view chỉ có một hệ mang tham số hệ")

        # ── 5b. Chỉ giữ hệ bằng VIEW FILTER (ẩn các hệ MEP khác, lưu theo view) ─────────
        kf = u.op("system_visibility", {"systems": [keep], "mode": "keep_only", "method": "filter"})
        vf = vis()
        cf = conn([keep])
        s_f = state()
        extra = kf.get("hidden_by_element") or 0
        u.case("KF-01", "chỉ giữ hệ %s bằng view filter" % keep,
               kf.get("ok") is True and vf["sys"].get(keep, 0) == v0["sys"].get(keep, 0) and not others_left(vf, [keep])
               and s_f["keep_view"] > 0 and s_f["hidden"] == extra and cf["mine"] == c0["mine"] and cf["foreign"] == 0,
               theo_connector={"cua_he_giu": [c0["mine"], cf["mine"]], "he_khac_con": cf["foreign"], "mau": cf["sample"] or None},
               giu=vf["sys"].get(keep, 0), mong=v0["sys"].get(keep, 0), he_khac_con=others_left(vf, [keep]) or None,
               filter_tren_view=s_f["keep_view"], thiet_bi_an_theo_phan_tu=extra, an_theo_phan_tu_doc_lai=s_f["hidden"],
               ms=kf.get("ms"), filters=kf.get("filters"), loi=kf.get("error"))
        # Vật CÓ tham số hệ nhưng chưa gán hệ, và vật không mang tham số hệ (kiến trúc, CAD): không được đổi.
        # Vật ĐỘC LẬP chưa gán hệ và vật không mang tham số hệ chỉ được vắng đi đúng bằng số thiết bị của hệ khác
        # mà lõi báo đã ẩn theo phần tử (thiết bị thường để trống tham số System Type).
        blank0, blank1 = v0["sys"].get("(trống)", 0), vf["sys"].get("(trống)", 0)
        d_blank, d_other = blank0 - blank1, v0["other"] - vf["other"]
        u.case("KF-02", "view filter không ẩn vật chưa gán hệ, kiến trúc, CAD",
               d_blank >= 0 and d_other >= 0 and d_blank + d_other <= extra,
               chua_gan_he=[blank0, blank1], khong_mang_tham_so_he=[v0["other"], vf["other"]],
               vang_di=d_blank + d_other, toi_da_la_thiet_bi_an_theo_phan_tu=extra,
               phan_tu_con_khong_cham=[v0["sub"], vf["sub"]])
        if keep_b:
            kfb = u.op("system_visibility", {"systems": [keep_b], "mode": "keep_only", "method": "filter"})
            vfb = vis()
            u.case("KF-03", "view filter: chỉ giữ %s rồi chỉ giữ %s (thay thế)" % (keep, keep_b),
                   kfb.get("ok") is True and vfb["sys"].get(keep_b, 0) == v0["sys"].get(keep_b, 0) and not others_left(vfb, [keep_b]),
                   giu=vfb["sys"].get(keep_b, 0), mong=v0["sys"].get(keep_b, 0), he_khac_con=others_left(vfb, [keep_b]) or None,
                   ms=kfb.get("ms"), loi=kfb.get("error"))
            blk = next((x for x in shared_sys if x != keep_b), keep)   # hệ có thiết bị dùng chung: thiết bị của nó đang ẩn theo phần tử
            sh_f = u.op("system_visibility", {"systems": [blk], "mode": "show"})
            un_s = u.op("unhide", {"systems": [blk]})
            u.case("KF-04", "show hệ đang bị filter che thì báo rõ, không trả ok",
                   sh_f.get("ok") is False and (sh_f.get("error") or {}).get("code") == "blocked_by_keep_filter"
                   and un_s.get("ok") is False and (un_s.get("error") or {}).get("code") == "blocked_by_keep_filter",
                   he_thu=blk, code_show=(sh_f.get("error") or {}).get("code"), code_unhide=(un_s.get("error") or {}).get("code"))
        else:
            u.skip("KF-03", "view filter: chỉ giữ A rồi chỉ giữ B", "view chỉ có một hệ mang tham số hệ")
            u.skip("KF-04", "show hệ đang bị filter che", "view chỉ có một hệ mang tham số hệ")
        v_before_bad = vis()
        bad_k = u.op("system_visibility", {"systems": [keep, "HE-KHONG-TON-TAI"], "mode": "keep_only", "method": "filter"})
        u.case("KF-05", "chỉ giữ kèm một tên hệ sai thì từ chối, view không đổi",
               bad_k.get("ok") is False and (bad_k.get("error") or {}).get("code") == "not_found" and vis() == v_before_bad,
               code=(bad_k.get("error") or {}).get("code"))
        un_f = u.op("unhide", {"all": True})
        v3 = vis()
        s_b = state()
        u.case("KF-06", "unhide all gỡ và xoá filter của tool, mọi thứ trở lại đủ",
               un_f.get("ok") is True and (un_f.get("keep_filters_removed") or 0) > 0 and v3 == v0
               and s_b["keep_view"] == 0 and s_b["keep_doc"] == 0 and s_b["hidden"] == 0,
               ms=un_f.get("ms"), go_filter=un_f.get("keep_filters_removed"), filter_con_trong_tai_lieu=s_b["keep_doc"],
               an_con=s_b["hidden"], loi=un_f.get("error"),
               lech={k2: [v0["sys"].get(k2, 0), v3["sys"].get(k2, 0)] for k2 in set(v0["sys"]) | set(v3["sys"])
                     if v0["sys"].get(k2, 0) != v3["sys"].get(k2, 0)} or None)

        # ── 5c. View NHÂN BẢN thừa hưởng filter của view gốc (review lần ba, H3) ─────────
        if keep_b:
            orig_id = base_state["view_id"]
            k1 = u.op("system_visibility", {"systems": [keep], "mode": "keep_only", "method": "filter"})
            dup_id = int(revit_code(DUP3D_CODE)) if k1.get("ok") is True else 0
            if dup_id:
                tmp_view = {"dup": dup_id, "orig": orig_id}
            if k1.get("ok") is not True:
                u.case("KF-08", "view nhân bản thừa hưởng filter", False, loi=k1.get("error") or k1.get("message"))
                u.op("unhide", {"all": True})
            elif dup_id:
                u.op("activate_view", {"view": str(dup_id)})
                on_dup = u.wait_view(dup_id)
                inherited = state()["keep_view"] if on_dup else None
                k2 = u.op("system_visibility", {"systems": [keep_b], "mode": "keep_only", "method": "filter"}) if on_dup else {}
                vd = vis() if on_dup else {"sys": {}}
                un_d = u.op("unhide", {"all": True}) if on_dup else {}
                s_d = state() if on_dup else {}
                u.op("activate_view", {"view": str(orig_id)})
                back = u.wait_view(orig_id)
                vo = vis() if back else {"sys": {}}
                u.case("KF-08", "view nhân bản: chỉ giữ %s ở bản nhân không bị filter của view gốc che, view gốc vẫn giữ %s" % (keep_b, keep),
                       on_dup and back and (inherited or 0) > 0 and k2.get("ok") is True
                       and vd["sys"].get(keep_b, 0) == v0["sys"].get(keep_b, 0) and not others_left(vd, [keep_b])
                       and un_d.get("ok") is True and s_d.get("keep_view") == 0
                       and vo["sys"].get(keep, 0) == v0["sys"].get(keep, 0) and not others_left(vo, [keep]),
                       filter_thua_huong=inherited, ban_nhan_giu=[vd["sys"].get(keep_b, 0), v0["sys"].get(keep_b, 0)],
                       ban_nhan_he_khac=others_left(vd, [keep_b]) or None, filters=k2.get("filters"),
                       view_goc_giu=[vo["sys"].get(keep, 0), v0["sys"].get(keep, 0)], view_goc_he_khac=others_left(vo, [keep]) or None,
                       loi=k2.get("error") or un_d.get("error"))
                gone = revit_code(DELETE_VIEW_CODE.replace("__ID__", str(dup_id))) if back else "chưa xoá"
                tmp_view = None if gone in ("deleted", "gone") else tmp_view
                un_o = u.op("unhide", {"all": True})
                s_o = state()
                u.case("KF-09", "xoá view nhân bản, gỡ filter ở view gốc: tài liệu không còn filter của tool",
                       gone in ("deleted", "gone") and un_o.get("ok") is True and s_o["keep_doc"] == 0 and vis() == v0,
                       xoa=gone, filter_con=s_o["keep_doc"], loi=un_o.get("error"))
            else:
                u.op("unhide", {"all": True})
                u.skip("KF-08", "view nhân bản thừa hưởng filter", "không nhân bản được view 3D đang mở")
        else:
            u.skip("KF-08", "view nhân bản thừa hưởng filter", "view chỉ có một hệ mang tham số hệ")

        # ── 6. Mặt bằng: chọn ống rồi xoay Crop Region (trên một bản nhân tạm) ───────────
        if not a.skip_plan:
            revit_code(BOX_OFF_CODE)
            dupinfo = json.loads(revit_code(PLAN_DUP_CODE))
            tmp_plan = dupinfo
            if dupinfo.get("dup"):
                u.op("activate_view", {"view": str(dupinfo["dup"])})
                switched = u.wait_view(dupinfo["dup"])   # ghim sang mặt bằng tạm
                f0 = frame() if switched else {}
                dev0 = parallel(f0, dupinfo["dx"], dupinfo["dy"]) if f0.get("bx") is not None else 0
                can_test = switched and f0.get("active") is True and dev0 > 0.1
                r = u.op("rotate_box_to_element", {"element_id": dupinfo["pipe"]}) if can_test else {}
                f1 = frame() if can_test else {}
                dev = parallel(f1, dupinfo["dx"], dupinfo["dy"]) if f1.get("bx") is not None else 9
                # Bản cũ vừa không xoay vừa dời khung đi hơn 1 km ⇒ phải kiểm cả tâm và kích thước.
                keep_pl = bool(f1.get("cx") is not None and all(abs(f1[k2] - f0[k2]) <= 1.0 for k2 in ("cx", "cy", "sx", "sy")))
                if switched and not can_test:
                    u.skip("R-PL", "xoay Crop Region song song ống (mặt bằng tạm)",
                           "ống tìm được đã song song khung crop từ đầu (lệch %.3f) hoặc crop đang tắt" % dev0)
                else:
                    u.case("R-PL", "xoay Crop Region song song ống, giữ tâm và kích thước (mặt bằng tạm)",
                           switched and r.get("ok") is True and f1.get("kind") == "crop_region" and f1.get("active") is True
                           and dev < 1e-3 and keep_pl,
                           doi_view=switched, lech_truoc=round(dev0, 5), lech=round(dev, 5), giu_tam_va_kich_thuoc=keep_pl,
                           ms=r.get("ms"), loi=r.get("error"),
                           truoc=[f0.get("bx"), f0.get("by")], sau=[f1.get("bx"), f1.get("by")], ong=[dupinfo["dx"], dupinfo["dy"]])
                report["rotate_plan"] = {"before": f0, "after": f1, "deviation": dev, "ms": r.get("ms")}
                u.op("activate_view", {"view": str(dupinfo["orig"])})
                back = u.wait_view(dupinfo["orig"])
                gone = revit_code(DELETE_VIEW_CODE.replace("__ID__", str(dupinfo["dup"]))) if back else "chưa xoá"
                tmp_plan = None if gone in ("deleted", "gone") else dupinfo
                u.case("R-PL-X", "trở lại view cũ và xoá mặt bằng tạm", back and gone in ("deleted", "gone"), ve_view_cu=back, xoa=gone)
            else:
                u.skip("R-PL", "xoay Crop Region song song ống (mặt bằng tạm)",
                       "không tìm được mặt bằng không template, đang bật crop, có ống thẳng nằm ngang")
    except WrongDocument as e:
        print("\nDỪNG GIỮA CHỪNG:", e)
        print("Không gọi thêm lệnh nào vào tài liệu khác. Việc CÒN DỞ trên '%s': có thể còn hệ đang ẩn, cô lập tạm, "
              "Section Box hoặc mặt bằng tạm LPO_UAT_TMP_*. Mở lại đúng view 3D của tài liệu đó rồi chạy lại script "
              "với --restore-only." % PIN["doc"])
        report["aborted"] = str(e)
        report["cases"] = u.cases
        with open(a.out, "w", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False, indent=1)
        return 2
    finally:
        # ── Trả nguyên trạng + đo lại ───────────────────────────────────────────────────
        tvs = [t for t in (locals().get("tmp_view"), locals().get("tmp_plan")) if t and t.get("dup")]
        tv = next((t for t in tvs if PIN["view"] == t["dup"]), None)
        try:
            # Đang đứng ở mặt bằng tạm (đã ghim có chủ đích) thì quay về view ban đầu trước; view lạ thì dừng.
            if tv:
                u.op("activate_view", {"view": str(tv["orig"])})
                if not u.wait_view(tv["orig"]):
                    raise WrongDocument("không quay về được view ban đầu id %s" % tv["orig"])
            PIN["view"] = base_state["view_id"]
            check_document()
        except WrongDocument as e:
            print("\nKHÔNG TRẢ NGUYÊN TRẠNG ĐƯỢC:", e)
            print("Không chạy 'hiện tất cả' trên view khác. Mở lại view '%s' rồi chạy: --restore-only --confirm-view \"%s\""
                  % (base_state["view"], base_state["view"]))
            report["aborted"] = report.get("aborted") or str(e)
            report["cases"] = u.cases
            with open(a.out, "w", encoding="utf-8") as f:
                json.dump(report, f, ensure_ascii=False, indent=1)
            return 2
        try:
            for t in tvs:
                print("Dọn view tạm:", revit_code(DELETE_VIEW_CODE.replace("__ID__", str(t["dup"]))))
        except Exception as e:  # noqa: BLE001
            print("Lỗi khi dọn mặt bằng tạm:", e)
        try:
            u.op("unhide", {"all": True})
            revit_code(BOX_OFF_CODE)   # view ban đầu chắc chắn không có Section Box (đã chặn ở đầu)
            u.op("select", {"element_ids": []})
        except Exception as e:  # noqa: BLE001
            print("Lỗi khi trả nguyên trạng:", e)
        end = state()
        report["final"] = end
        ids1 = view_ids()
        lost, gained = sorted(ids0 - ids1)[:8], sorted(ids1 - ids0)[:8]
        diff = ""
        if lost or gained:
            diff = revit_code(DESCRIBE_CODE.replace("__IDS__", ",".join(str(x) for x in lost + gained)))
        report["id_diff"] = {"lost": len(ids0 - ids1), "gained": len(ids1 - ids0), "sample": diff}
        same = (all(end[k] == base_state[k] for k in ("view_id", "hidden", "temp", "box_active", "selected", "keep_view", "keep_doc"))
                and ids0 == ids1)
        u.case("Z-01", "view trở về đúng trạng thái ban đầu (so từng id, đọc lại độc lập)", same,
               dau=base_state, cuoi=end, mat=len(ids0 - ids1), them=len(ids1 - ids0), mau=diff)

    report["cases"] = u.cases
    passed = sum(1 for c in u.cases if c["pass"] is True)
    failed = sum(1 for c in u.cases if c["pass"] is False)
    skipped = [c for c in u.cases if c["pass"] is None]
    report["passed"], report["failed"], report["skipped"], report["total"] = passed, failed, len(skipped), len(u.cases)
    # ── Bảng theo dõi từng hệ (CSV + Markdown) — dùng lại cho mọi model ─────────────────
    spec = set()
    if a.spec:
        import csv
        with open(a.spec, encoding="utf-8-sig", newline="") as f:
            for row in csv.DictReader(f, delimiter="\t"):
                if (row.get("system_type") or "").strip():
                    spec.add(row["system_type"].strip())
    done = {r["system"]: r for r in report.get("per_system", [])}
    lines = ["system\tabbreviation\ttotal\tin_view\tin_spec\telements\tinsulation\thide_ms\tshow_ms\tresult"]
    tracked = []
    for name in sorted(sys0, key=lambda k: (-sys0[k]["total"], k)):
        v = sys0[name]
        if name == NO_SYSTEM or (v["total"] == 0 and name not in spec):
            continue
        r = done.get(name)
        res = "không có phần tử" if v["total"] == 0 else ("không thuộc view" if v.get("in_view", 0) == 0 else
              ("chưa chạy" if r is None else ("ĐẠT" if r["hide"] and r["show"] else "HỎNG")))
        tracked.append((name, v, r, res))
        lines.append("\t".join(str(x) for x in (
            name, v.get("abbreviation", ""), v["total"], v.get("in_view", 0),
            ("có" if name in spec else "không") if spec else "", r["elements"] if r else "", r["insulation"] if r else "",
            r["hide_ms"] if r else "", r["show_ms"] if r else "", res)))
    base = a.out[:-5] if a.out.endswith(".json") else a.out
    with open(base + ".systems.tsv", "w", encoding="utf-8-sig", newline="\n") as f:
        f.write("\n".join(lines) + "\n")
    used = [t for t in tracked if t[1]["total"] > 0]
    summary = {
        "he_co_phan_tu": len(used),
        "he_trong_view": sum(1 for t in used if t[1].get("in_view", 0) > 0),
        "dat": sum(1 for t in tracked if t[3] == "ĐẠT"),
        "hong": sum(1 for t in tracked if t[3] == "HỎNG"),
        "system_type_da_khai": report.get("system_types_defined"),
    }
    if spec:
        summary["spec"] = len(spec)
        summary["khop_spec"] = sum(1 for t in used if t[0] in spec)
        summary["ngoai_spec"] = sorted(t[0] for t in used if t[0] not in spec)
        summary["spec_chua_dung"] = sum(1 for t in tracked if t[1]["total"] == 0)
    report["tracking"] = summary
    md = ["# UAT 01.Selection · bảng theo dõi", "",
          "- Tài liệu: `%s` · bắt đầu %s" % (report.get("document"), report["started"]),
          "- Ca: **%d đạt · %d hỏng · %d không kiểm được** (tổng %d)" % (passed, failed, len(skipped), len(u.cases)),
          "- Hệ: " + json.dumps(summary, ensure_ascii=False), "",
          "## Từng hệ", "", "| Hệ | Mã | Tổng | Trong view | Spec | Phần tử ẩn | Cách nhiệt | Ẩn ms | Hiện ms | Kết quả |", "|---|---|---|---|---|---|---|---|---|---|"]
    for ln in lines[1:]:
        md.append("| " + " | ".join(ln.split("\t")) + " |")
    md += ["", "## Các ca khác", "", "| ID | Ca | Kết quả |", "|---|---|---|"]
    for c in u.cases:
        if not c["id"].startswith("S-") or c["id"] in ("S-00", "S-99"):
            md.append("| %s | %s | %s |" % (c["id"], c["name"], "ĐẠT" if c["pass"] is True else
                                             ("HỎNG" if c["pass"] is False else "KHÔNG KIỂM ĐƯỢC: " + c.get("skipped", ""))))
    with open(base + ".md", "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(md) + "\n")
    print("Theo dõi hệ:", json.dumps(summary, ensure_ascii=False))
    print("Bảng:", base + ".systems.tsv", "·", base + ".md")

    with open(a.out, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=1)
    print("\nKẾT QUẢ: %d đạt · %d hỏng · %d không kiểm được (tổng %d) · báo cáo: %s" % (passed, failed, len(skipped), len(u.cases), a.out))
    for c in skipped:
        print("  không kiểm được:", c["id"], "·", c["name"], "·", c["skipped"])
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
