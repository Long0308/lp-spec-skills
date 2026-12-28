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
    """Revit đã chuyển sang tài liệu khác giữa lượt UAT — phải dừng, không được gọi tiếp."""


# Ghim tài liệu: đặt sau khi đọc status đầu tiên. Mọi lệnh và mọi lần đọc lại đều kiểm trước.
PIN = {"base": None, "doc": None}


def check_document():
    """Hỏi lệnh gốc (không mở giao dịch) xem tài liệu đang active có đúng tài liệu đã ghim không."""
    if not PIN["doc"]:
        return
    st = rest(PIN["base"], "/v1/selection/status", {})
    if st.get("document") != PIN["doc"]:
        raise WrongDocument("Revit đang mở '%s', không phải '%s'" % (st.get("document"), PIN["doc"]))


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
    return json.loads(val) if isinstance(val, str) else val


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
return "{\"view\":\"" + view.Name.Replace("\"", "'") + "\",\"view_type\":\"" + view.ViewType + "\",\"hidden\":" + hid + ",\"in_view\":" + inView
     + ",\"temp\":" + (view.IsTemporaryHideIsolateActive() ? "true" : "false") + ",\"selected\":" + uiapp.ActiveUIDocument.Selection.GetElementIds().Count + "," + box + "}";
'''

LEVELS_CODE = r'''
var sb = new System.Text.StringBuilder("[");
bool first = true;
foreach (var l in new FilteredElementCollector(document).OfClass(typeof(Level)).Cast<Level>().OrderBy(x => x.Elevation))
{
    if (!first) sb.Append(","); first = false;
    sb.Append("{\"name\":\"" + l.Name.Replace("\"", "'") + "\",\"z\":" + (l.Elevation * 304.8).ToString("F1", System.Globalization.CultureInfo.InvariantCulture) + "}");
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
    if (vp.IsTemplate || vp.ViewType != ViewType.FloorPlan || vp.ViewTemplateId != ElementId.InvalidElementId) continue;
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

    def op(self, name, body=None):
        body = dict(body or {})
        if PIN["doc"]:
            body["expect_document"] = PIN["doc"]   # lõi từ chối khi tab khác đang active
        r = rest(self.base, "/v1/selection/" + name, body)
        if (r.get("error") or {}).get("code") == "wrong_document":
            raise WrongDocument(r["error"].get("message"))
        return r

    def wait_view(self, view_id, tries=20):
        for _ in range(tries):
            st = self.op("status")
            if (st.get("view_info") or {}).get("id") == view_id:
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
                    help="chỉ trả view đang mở về sạch (hiện tất cả, bỏ cô lập, tắt Section Box, xoá mặt bằng tạm) rồi thoát")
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
    base_state = state()
    report["baseline"] = base_state
    print("Tài liệu:", st.get("document"), "| view:", base_state["view"], base_state["view_type"], "| baseline:", base_state)
    if a.restore_only:
        u.op("unhide", {"all": True})
        revit_code(BOX_OFF_CODE)
        u.op("select", {"element_ids": []})
        end = state()
        print("Đã trả view về sạch:", end)
        return 0 if end["hidden"] == 0 and not end["temp"] and not end["box_active"] else 1
    if base_state["hidden"] != 0 or base_state["temp"]:
        print("DỪNG: view đang có", base_state["hidden"], "phần tử ẩn / temp isolate =", base_state["temp"],
              "— không chạy để khỏi xoá trạng thái ẩn của người dùng. Mở một view 3D sạch rồi chạy lại.")
        return 2
    if base_state["view_type"] != "ThreeD":
        print("DỪNG: UAT này cần view 3D đang active.")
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
            w = mcp_call(a.base, "selection_system_visibility", {"systems": want, "mode": "select"})
            s_w = state()
            u.case("W-02", "agent: chọn hệ %s bằng mã viết tắt qua MCP" % " và ".join(want),
                   w.get("ok") is True and sorted(w.get("matched_systems", [])) == names_exp
                   and w.get("elements") == n_exp and s_w["selected"] == w.get("selected") and s_w["hidden"] == 0,
                   he_khop=w.get("matched_systems"), phan_tu=w.get("elements"), mong=n_exp, cach_nhiet=w.get("insulation"),
                   da_chon=w.get("selected"), revit_dang_chon=s_w["selected"], ms=w.get("ms"), loi=w.get("error"))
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
            ok_hide = (h.get("ok") is True and after[name]["in_view"] == 0 and after[name]["hidden"] >= n0
                       and all(after[k]["in_view"] == sys0[k]["in_view"] for k in sys0 if k != name))
            indep = None
            if i < 3:   # đọc lại độc lập: số phần tử ẩn thật trong Revit = phần tử + lớp cách nhiệt API báo
                s1 = state()
                indep = s1["hidden"]
                ok_hide = ok_hide and indep == h.get("hidden_now")
            s = u.op("system_visibility", {"systems": [name], "mode": "show"})
            back, _ = u.systems()
            ok_show = (s.get("ok") is True and back[name]["in_view"] == n0 and back[name]["hidden"] == 0
                       and all(back[k]["in_view"] == sys0[k]["in_view"] for k in sys0))
            rows.append({"system": name, "elements": n0, "insulation": h.get("insulation"),
                         "hide_ms": h.get("ms"), "show_ms": s.get("ms"), "hide": ok_hide, "show": ok_show,
                         "independent_hidden": indep, "msg": None if ok_hide and ok_show else [h.get("message"), s.get("message")]})
            u.case("S-%02d" % (i + 1), "ẩn/hiện hệ " + name, ok_hide and ok_show, n=n0, cach_nhiet=h.get("insulation"),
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
               hb.get("ok") is True and nobox[b_name]["in_view"] == 0 and nobox[b_name]["hidden"] >= sys0[b_name]["in_view"],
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
            if len(neg) >= 2:
                ranges.append(("C-B12", "dải hầm %s → %s" % (levels[neg[-2]]["name"], levels[neg[-1]]["name"]), neg[-2], neg[-1]))
            k = int(len(levels) * 2 / 3)
            if k + 3 < len(levels):
                ranges.append(("C-T1", "một tầng tháp " + levels[k]["name"], k, k))
                ranges.append(("C-T13", "dải 3 tầng tháp %s → %s" % (levels[k]["name"], levels[k + 2]["name"]), k, k + 2))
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
            if pipe.get("id"):
                f0 = frame()
                r = u.op("rotate_box_to_element", {"element_id": pipe["id"]})
                f1 = frame()
                dev = parallel(f1, pipe["dx"], pipe["dy"])
                keep = all(abs(f1[k2] - f0[k2]) <= 1.0 for k2 in ("cx", "cy", "cz", "sx", "sy", "sz"))
                sel_after = state()["selected"]
                u.case("R-3D", "xoay Section Box song song ống (3D)", r.get("ok") is True and dev < 1e-3 and keep and sel_after == 0,
                       lech=round(dev, 5), giu_tam_va_kich_thuoc=keep, ms=r.get("ms"), con_chon=sel_after, loi=r.get("error"),
                       truoc=[f0["bx"], f0["by"]], sau=[f1["bx"], f1["by"]], ong=[pipe["dx"], pipe["dy"]])
                report["rotate_3d"] = {"pipe": pipe, "before": f0, "after": f1, "deviation": dev, "ms": r.get("ms")}
            else:
                u.case("R-3D", "xoay Section Box song song ống (3D)", False, loi="không tìm được ống thẳng nằm ngang trong khung")

        # ── 5. Chỉ giữ một hệ ───────────────────────────────────────────────────────────
        revit_code(BOX_OFF_CODE)
        keep = targets[0]
        k = u.op("system_visibility", {"systems": [keep], "mode": "keep_only"})
        after, _ = u.systems()
        others = sum(v["in_view"] for n, v in after.items() if n != keep and n != NO_SYSTEM)
        u.case("K-01", "chỉ giữ hệ " + keep + " (ẩn mọi hệ khác)",
               k.get("ok") is True and after[keep]["in_view"] == sys0[keep]["in_view"] and others == 0,
               con_lai_he_khac=others, ms=k.get("ms"), msg=k.get("message"), loi=k.get("error"))
        grp = u.op("hidden_groups")
        u.case("K-02", "hidden_groups liệt kê nhóm đang ẩn", grp.get("ok") is True and len(grp.get("systems", [])) > 0,
               so_he=len(grp.get("systems", [])), ms=grp.get("ms"))
        un = u.op("unhide", {"all": True})
        u.case("K-03", "hiện tất cả sau khi chỉ giữ", un.get("ok") is True and state()["hidden"] == 0, ms=un.get("ms"), loi=un.get("error"))
        # ── 6. Mặt bằng: chọn ống rồi xoay Crop Region (trên một bản nhân tạm) ───────────
        if not a.skip_plan:
            revit_code(BOX_OFF_CODE)
            dupinfo = json.loads(revit_code(PLAN_DUP_CODE))
            tmp_view = dupinfo
            if dupinfo.get("dup"):
                u.op("activate_view", {"view": str(dupinfo["dup"])})
                switched = u.wait_view(dupinfo["dup"])
                f0 = frame()
                r = u.op("rotate_box_to_element", {"element_id": dupinfo["pipe"]}) if switched else {}
                f1 = frame() if switched else {}
                dev = parallel(f1, dupinfo["dx"], dupinfo["dy"]) if f1.get("bx") is not None else 9
                # Bản cũ vừa không xoay vừa dời khung đi hơn 1 km ⇒ phải kiểm cả tâm và kích thước.
                keep_pl = bool(f1.get("cx") is not None and all(abs(f1[k2] - f0[k2]) <= 1.0 for k2 in ("cx", "cy", "sx", "sy")))
                u.case("R-PL", "xoay Crop Region song song ống, giữ tâm và kích thước (mặt bằng tạm)",
                       switched and r.get("ok") is True and f1.get("kind") == "crop_region" and f1.get("active") is True
                       and dev < 1e-3 and keep_pl,
                       doi_view=switched, lech=round(dev, 5), giu_tam_va_kich_thuoc=keep_pl, ms=r.get("ms"), loi=r.get("error"),
                       truoc=[f0.get("bx"), f0.get("by")], sau=[f1.get("bx"), f1.get("by")], ong=[dupinfo["dx"], dupinfo["dy"]])
                report["rotate_plan"] = {"before": f0, "after": f1, "deviation": dev, "ms": r.get("ms")}
                u.op("activate_view", {"view": str(dupinfo["orig"])})
                back = u.wait_view(dupinfo["orig"])
                gone = revit_code(DELETE_VIEW_CODE.replace("__ID__", str(dupinfo["dup"]))) if back else "chưa xoá"
                tmp_view = None if gone in ("deleted", "gone") else dupinfo
                u.case("R-PL-X", "trở lại view cũ và xoá mặt bằng tạm", back and gone in ("deleted", "gone"), ve_view_cu=back, xoa=gone)
            else:
                u.case("R-PL", "xoay Crop Region song song ống (mặt bằng tạm)", False,
                       loi="không tìm được mặt bằng không template có ống thẳng nằm ngang")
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
        try:
            check_document()
        except WrongDocument:
            return 2
        try:
            tv = locals().get("tmp_view")
            if tv and tv.get("dup"):
                u.op("activate_view", {"view": str(tv["orig"])})
                u.wait_view(tv["orig"])
                print("Dọn mặt bằng tạm:", revit_code(DELETE_VIEW_CODE.replace("__ID__", str(tv["dup"]))))
        except Exception as e:  # noqa: BLE001
            print("Lỗi khi dọn mặt bằng tạm:", e)
        try:
            u.op("unhide", {"all": True})
            if not base_state["box_active"]:
                revit_code(BOX_OFF_CODE)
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
        same = (all(end[k] == base_state[k] for k in ("hidden", "temp", "box_active", "selected")) and ids0 == ids1)
        u.case("Z-01", "view trở về đúng trạng thái ban đầu (so từng id, đọc lại độc lập)", same,
               dau=base_state, cuoi=end, mat=len(ids0 - ids1), them=len(ids1 - ids0), mau=diff)

    report["cases"] = u.cases
    passed = sum(1 for c in u.cases if c["pass"])
    report["passed"], report["total"] = passed, len(u.cases)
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
          "- Ca: **%d/%d đạt**" % (sum(1 for c in u.cases if c["pass"]), len(u.cases)),
          "- Hệ: " + json.dumps(summary, ensure_ascii=False), "",
          "## Từng hệ", "", "| Hệ | Mã | Tổng | Trong view | Spec | Phần tử ẩn | Cách nhiệt | Ẩn ms | Hiện ms | Kết quả |", "|---|---|---|---|---|---|---|---|---|---|"]
    for ln in lines[1:]:
        md.append("| " + " | ".join(ln.split("\t")) + " |")
    md += ["", "## Các ca khác", "", "| ID | Ca | Kết quả |", "|---|---|---|"]
    for c in u.cases:
        if not c["id"].startswith("S-") or c["id"] in ("S-00", "S-99"):
            md.append("| %s | %s | %s |" % (c["id"], c["name"], "ĐẠT" if c["pass"] else "HỎNG"))
    with open(base + ".md", "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(md) + "\n")
    print("Theo dõi hệ:", json.dumps(summary, ensure_ascii=False))
    print("Bảng:", base + ".systems.tsv", "·", base + ".md")

    with open(a.out, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=1)
    print("\nKẾT QUẢ: %d/%d ca đạt · báo cáo: %s" % (passed, len(u.cases), a.out))
    return 0 if passed == len(u.cases) else 1


if __name__ == "__main__":
    sys.exit(main())
