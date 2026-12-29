"""UAT 06.Spec-template qua REST trên model Revit ĐANG MỞ.

Chạy:
    lp-revit-combine-cad serve --allow-write --http 8795        (cửa sổ khác)
    set PYTHONUTF8=1 && python uat_spec_template.py [--base http://127.0.0.1:8795] [--out report.json]
                                                    [--spec <tệp spec JSON, cấu trúc như references/spec/spec.sample.json>] [--registry <bảng đăng ký hệ .tsv>]
                                                    [--independent]
                                                    [--apply --expect-doc "<Title>" --expect-path "<đường dẫn đầy đủ .rvt>"]

Luật của script:
  * Ghim tài liệu VÀ view: mọi lệnh truyền expect_document (+ expect_view_id); Revit chuyển tab ⇒ lõi từ chối
    (wrong_document / wrong_view) ⇒ script dừng ngay, không gọi thêm.
  * Lượt MẶC ĐỊNH chỉ gọi lệnh gốc qua REST — KHÔNG gửi send_code_to_revit (nó mở một giao dịch lên tài liệu đang
    mở). Đối chiếu độc lập bằng mã C# chỉ chạy khi có --independent, bị từ chối trên tài liệu workshared, và mọi mã
    gửi đi có đoạn chặn tài liệu + view ở đầu (guard_code) như uat_selection.py.
  * Ca không kiểm được (không có trang hướng dẫn, kế hoạch rỗng, chỉ so với chính lõi) ghi BỎ, không tính đạt.
  * Ca GHI (nhóm W) CHỈ chạy khi có --apply kèm --expect-doc và --expect-path; từ chối khi tài liệu workshared,
    đường dẫn khác, status.ok khác true, không lấy được document, hoặc có ca S/P nào hỏng. Chạy trên BẢN SAO.
Mã thoát: 0 = không ca nào hỏng, 1 = có ca hỏng, 2 = không chạy được / dừng giữa chừng.
"""
import argparse
import json
import socket
import sys
import time
import traceback
import urllib.error
import urllib.request

MODULE = "spec_template"
TREE_PARAMS = ("DI_VIEW_STAGE", "TYPE", "VIEW_CATEGORY", "DI_VIEW_LEVEL")
MIN_OPS = 11


class WrongDocument(Exception):
    """Revit đã chuyển sang tài liệu hoặc VIEW khác giữa lượt UAT — phải dừng, không được gọi tiếp."""


# Ghim tài liệu và view: đặt sau khi đọc status đầu tiên. Mọi lệnh và mọi lần đọc lại đều kiểm trước.
PIN = {"base": None, "doc": None, "view": None, "independent": False, "workshared": None}


def rest(base, path, body=None, timeout=300):
    data = None if body is None else json.dumps(body).encode("utf-8")
    req = urllib.request.Request(base + path, data=data, method="GET" if body is None else "POST",
                                 headers={"Content-Type": "application/json"})
    t = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            out = json.loads(r.read().decode("utf-8"))
            status = r.status
    except urllib.error.HTTPError as e:
        out = json.loads(e.read().decode("utf-8"))
        status = e.code
    if isinstance(out, dict):
        out["_wall_ms"] = round((time.perf_counter() - t) * 1000, 1)
        out["_http"] = status
    return out


def check_document():
    """Hỏi lệnh gốc (không mở giao dịch) xem tài liệu và view đang active có đúng thứ đã ghim không."""
    if not PIN["doc"]:
        return
    st = rest(PIN["base"], "/v1/%s/status" % MODULE, {})
    if st.get("document") != PIN["doc"]:
        raise WrongDocument("Revit đang mở '%s', không phải '%s'" % (st.get("document"), PIN["doc"]))
    vid = (st.get("view_info") or {}).get("id")
    if PIN["view"] and vid != PIN["view"]:
        raise WrongDocument("View đang mở là '%s' (id %s), không phải view đã ghim id %s" % (st.get("view"), vid, PIN["view"]))


def guard_code():
    """Đoạn C# chèn ĐẦU mọi mã gửi vào Revit: kiểm tài liệu và view ngay trong lệnh, không còn khe hở
    giữa lúc hỏi status và lúc mã chạy."""
    if not PIN["doc"]:
        return ""
    title = PIN["doc"].replace("\\", "\\\\").replace('"', '\\"')
    return ('{ var __ui = new Autodesk.Revit.UI.UIApplication(document.Application); var __v = __ui.ActiveUIDocument.ActiveView; '
            'if (document.IsWorkshared) return "__WRONG__ tài liệu workshared, không gửi mã"; '
            'if (document.Title != "%s" || (%d > 0 && __v.Id.IntegerValue != %d)) '
            'return "__WRONG__ " + document.Title + " / " + __v.Name + " (id " + __v.Id.IntegerValue + ")"; }\n'
            % (title, PIN["view"] or 0, PIN["view"] or 0))


def revit_code(code, port=8080, timeout=300):
    """Đường đọc lại độc lập: chạy C# trong Revit, trả giá trị đã parse (chuỗi hoặc object).

    CHỈ chạy khi --independent. send_code bọc một giao dịch lên tài liệu ĐANG MỞ (kể cả khi chỉ đọc) ⇒ từ chối
    trên tài liệu workshared và kiểm tài liệu/view TRƯỚC khi gửi lẫn NGAY TRONG mã (guard_code).
    """
    if not PIN["independent"]:
        raise RuntimeError("revit_code bị gọi khi không có --independent — lỗi script, không phải lỗi Revit")
    if PIN["workshared"]:
        raise RuntimeError("tài liệu workshared: không gửi send_code (nó mở giao dịch lên central/local)")
    check_document()
    code = guard_code() + code
    s = socket.create_connection(("127.0.0.1", port), timeout=5)
    s.settimeout(timeout)
    s.sendall(json.dumps({"jsonrpc": "2.0", "method": "send_code_to_revit",
                          "params": {"code": code, "parameters": []}, "id": "uat-spec"}).encode("utf-8"))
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
        raise WrongDocument("mã đọc lại bị chặn trong Revit: " + out[len("__WRONG__ "):])
    return out


# Đếm độc lập: view trong cây (cùng bộ loại view mà lõi dùng), trang DI_GUIDE_, Level, MEPSystemType.
COUNT_CODE = r'''
var tree = new HashSet<ViewType> { ViewType.FloorPlan, ViewType.CeilingPlan, ViewType.ThreeD, ViewType.Section, ViewType.Elevation, ViewType.Detail, ViewType.DraftingView, ViewType.EngineeringPlan, ViewType.AreaPlan };
int views = 0, guides = 0;
foreach (View v in new FilteredElementCollector(document).OfClass(typeof(View)).Cast<View>()) { if (v.IsTemplate || !tree.Contains(v.ViewType)) continue; views++; if (v.ViewType == ViewType.DraftingView && v.Name.StartsWith("DI_GUIDE_")) guides++; }
int levels = new FilteredElementCollector(document).OfClass(typeof(Level)).GetElementCount();
int systems = new FilteredElementCollector(document).OfClass(typeof(MEPSystemType)).GetElementCount();
return "{\"views\":" + views + ",\"guides\":" + guides + ",\"levels\":" + levels + ",\"systems\":" + systems + ",\"title\":\"" + document.Title.Replace("\"", "'") + "\"}";
'''

# Đọc 4 tham số cây của các view theo id — độc lập với lõi đang thử. Trả CHUỖI JSON.
PARAMS_CODE = r'''
var sb = new System.Text.StringBuilder("{");
bool first = true;
foreach (var s in "__IDS__".Split(','))
{
    int id; if (!int.TryParse(s, out id)) continue;
    var v = document.GetElement(new ElementId(id)) as View; if (v == null) continue;
    if (!first) sb.Append(","); first = false;
    sb.Append("\"" + id + "\":{");
    string[] names = { "DI_VIEW_STAGE", "TYPE", "VIEW_CATEGORY", "DI_VIEW_LEVEL" };
    for (int i = 0; i < names.Length; i++)
    {
        var p = v.LookupParameter(names[i]);
        string val = p == null ? null : (p.AsString() ?? "");
        sb.Append("\"" + names[i] + "\":" + (val == null ? "null" : "\"" + val.Replace("\\", "\\\\").Replace("\"", "\\\"") + "\"") + (i < names.Length - 1 ? "," : ""));
    }
    sb.Append("}");
}
return sb.Append("}").ToString();
'''


def read_params(ids):
    """{id(str): {tham số: giá trị}} đọc độc lập. revit_code trả CHUỖI JSON của mã C# ⇒ phải json.loads."""
    ids = [int(x) for x in ids]
    if not ids:
        return {}
    out = revit_code(PARAMS_CODE.replace("__IDS__", ",".join(str(x) for x in ids)))
    return json.loads(out) if isinstance(out, str) else out


class Uat:
    def __init__(self, base):
        self.base = base
        self.cases = []

    def case(self, cid, name, ok, **info):
        info = {k: v for k, v in info.items() if v is not None}
        self.cases.append({"id": cid, "name": name, "pass": bool(ok), **info})
        print(("  ĐẠT  " if ok else "  HỎNG ") + cid + " · " + name + (" · " + json.dumps(info, ensure_ascii=False)[:400] if info else ""))
        return ok

    def skip(self, cid, name, why):
        """Ca KHÔNG KIỂM ĐƯỢC trên model này: ghi rõ, không tính đạt, không lặng lẽ biến mất."""
        self.cases.append({"id": cid, "name": name, "pass": None, "skipped": why})
        print("  BỎ   " + cid + " · " + name + " · " + why)

    def failed(self, prefixes):
        return [c["id"] for c in self.cases if c["pass"] is False and c["id"].split("-")[0] in prefixes]

    def op(self, name, body=None, pin_view=True):
        body = dict(body or {})
        if PIN["doc"]:
            body["expect_document"] = PIN["doc"]   # lõi từ chối khi tab khác đang active
        if PIN["view"] and pin_view:
            body["expect_view_id"] = PIN["view"]
        r = rest(self.base, "/v1/%s/%s" % (MODULE, name), body)
        if (r.get("error") or {}).get("code") in ("wrong_document", "wrong_view"):
            raise WrongDocument(r["error"].get("message"))
        return r


def mcp_call(base, tool, arguments):
    arguments = dict(arguments)
    if PIN["doc"]:
        arguments["expect_document"] = PIN["doc"]
    if PIN["view"]:
        arguments["expect_view_id"] = PIN["view"]
    r = rest(base, "/mcp", {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": tool, "arguments": arguments}})
    return (r.get("result") or {}).get("structuredContent") or {"ok": False, "error": r.get("error") or r}


def write_report(a, report, u):
    report["cases"] = u.cases
    with open(a.out, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:8795")
    ap.add_argument("--out", default="uat_spec_template_report.json")
    ap.add_argument("--spec", default="", help="tệp spec JSON của đơn vị bạn (cấu trúc như references/spec/spec.sample.json của skill)")
    ap.add_argument("--registry", default="", help="bảng đăng ký hệ .tsv của đơn vị bạn (không kèm trong kho)")
    ap.add_argument("--independent", action="store_true",
                    help="bật đối chiếu độc lập bằng mã C# (send_code_to_revit 8080) — mở giao dịch lên tài liệu đang mở; từ chối khi workshared")
    ap.add_argument("--apply", action="store_true", help="CHẠY CA GHI (browser_rebuild dry_run=false, view_set_params) — chỉ trên bản sao")
    ap.add_argument("--expect-doc", default="", help="--apply: tên tài liệu (status → document) phải khớp")
    ap.add_argument("--expect-path", default="", help="--apply: đường dẫn đầy đủ của tài liệu (status → path) phải khớp")
    a = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    u = Uat(a.base)
    PIN["base"], PIN["independent"] = a.base, a.independent
    report = {"started": time.strftime("%Y-%m-%d %H:%M:%S"), "base": a.base, "apply": a.apply, "independent": a.independent}

    if a.apply and (not a.expect_doc or not a.expect_path):
        print("DỪNG: --apply bắt buộc kèm --expect-doc \"<Title>\" và --expect-path \"<đường dẫn đầy đủ>\".")
        return 2

    try:
        # ── 0. Cửa REST ───────────────────────────────────────────────────────────────────
        health = rest(a.base, "/health")
        report["health"] = health
        if not health.get("ok"):
            print("Không tới được Revit:", health)
            return 2
        spec_health = (health.get("modules") or {}).get(MODULE) or {}
        u.case("R-01", "GET /health: module spec_template tới được Revit", spec_health.get("ok") is True, via=spec_health.get("via"), loi=spec_health.get("error"))
        if spec_health.get("ok") is not True:
            print("Module spec_template chưa tới được — dừng.")
            write_report(a, report, u)
            return 2
        ops = rest(a.base, "/v1/ops")
        mods = {m.get("module"): m for m in ops.get("modules", []) if isinstance(m, dict)}
        spec_cat = mods.get(MODULE) or {}
        u.case("R-02", "GET /v1/ops trả cả hai module, spec_template ≥ %d thao tác, giữ nguyên ops/api của selection ở gốc" % MIN_OPS,
               "selection" in mods and len(spec_cat.get("ops", [])) >= MIN_OPS and len(ops.get("ops", [])) >= 29 and "api" in ops and spec_cat.get("module_id") == "06",
               so_op_spec=len(spec_cat.get("ops", [])), so_op_sel=len(ops.get("ops", [])), api_spec=spec_cat.get("api"), unavailable=ops.get("unavailable"))
        cat2 = rest(a.base, "/v1/spec_template")
        op_names = [o.get("op") for o in cat2.get("ops", [])]
        u.case("R-03", "GET /v1/spec_template: mọi op có id 06.NN, có browser_plan (đọc) và browser_rebuild (ghi)",
               cat2.get("module") == MODULE and all(str(o.get("id", "")).startswith("06.") for o in cat2.get("ops", []))
               and "browser_plan" in op_names and any(o.get("op") == "browser_rebuild" and o.get("write") is True for o in cat2.get("ops", [])),
               ids=[o.get("id") for o in cat2.get("ops", [])])
        bad = rest(a.base, "/v1/%s/khong_co_op" % MODULE, {})
        u.case("R-04", "op lạ bị từ chối (404 unknown_op)", bad.get("error", {}).get("code") == "unknown_op" and bad.get("_http") == 404, http=bad.get("_http"))
        tl = rest(a.base, "/mcp", {"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
        tool_names = [t["name"] for t in (tl.get("result") or {}).get("tools", [])]
        u.case("R-05", "MCP tools/list có spec_template_browser_audit, spec_template_browser_plan và vẫn có selection_status",
               "spec_template_browser_audit" in tool_names and "spec_template_browser_plan" in tool_names and "selection_status" in tool_names, so_tool=len(tool_names))

        # ── 1. Trạng thái + ghim tài liệu / view ─────────────────────────────────────────
        st = rest(a.base, "/v1/%s/status" % MODULE, {})
        report["document"] = st.get("document")
        if st.get("ok") is not True or not st.get("document"):
            u.case("S-00", "status trả ok=true và có document", False, status=st.get("error") or st.get("message"))
            write_report(a, report, u)
            print("DỪNG: không lấy được tài liệu từ status.")
            return 2
        PIN["doc"] = st["document"]
        PIN["view"] = (st.get("view_info") or {}).get("id")
        PIN["workshared"] = bool(st.get("workshared"))
        report["status"] = {k: st.get(k) for k in ("document", "path", "paths", "workshared", "read_only", "tree_views", "guides", "browser", "view_info")}
        print("Tài liệu:", st.get("document"), "| path:", st.get("path"), "| workshared:", st.get("workshared"), "| Revit", st.get("revit"),
              "| Browser:", (st.get("browser") or {}).get("name"), (st.get("browser") or {}).get("levels"), "| view ghim:", PIN["view"])
        u.case("S-00", "status: ok=true, có document, có view_info.id để ghim", True, document=PIN["doc"], view_id=PIN["view"])
        if a.independent and PIN["workshared"]:
            print("Tài liệu workshared ⇒ TẮT --independent (send_code mở giao dịch lên central/local).")
            PIN["independent"] = False
            report["independent"] = False
        cnt = None
        if PIN["independent"]:
            cnt = revit_code(COUNT_CODE)
            cnt = json.loads(cnt) if isinstance(cnt, str) else cnt
            report["independent_counts"] = cnt
            u.case("S-01", "status: số view trong cây = đếm độc lập; tài liệu đúng", st.get("tree_views") == cnt["views"] and cnt["title"] == st.get("document"),
                   tree_views=st.get("tree_views"), doc_lap=cnt["views"], ms=st.get("ms"))
        else:
            u.skip("S-01", "status: số view trong cây = đếm độc lập", "không có --independent — so với chính lõi không phải phép kiểm")
        u.case("S-02", "status: báo đủ 4 tham số cây", all(k in (st.get("tree_parameters") or {}) for k in TREE_PARAMS), tham_so=list((st.get("tree_parameters") or {}).keys()))
        wrong = rest(a.base, "/v1/%s/status" % MODULE, {"expect_document": "__KHONG_PHAI_TAI_LIEU_NAY__"})
        u.case("S-03", "expect_document sai bị từ chối (wrong_document)", (wrong.get("error") or {}).get("code") == "wrong_document")
        wrong_v = rest(a.base, "/v1/%s/status" % MODULE, {"expect_document": PIN["doc"], "expect_view_id": -12345})
        u.case("S-04", "expect_view_id sai bị từ chối (wrong_view)", (wrong_v.get("error") or {}).get("code") == "wrong_view")
        typo = u.op("browser_plan", {"onlymissing": True})
        u.case("S-05", "tham số gõ sai (onlymissing) bị từ chối bad_argument, nêu tên", (typo.get("error") or {}).get("code") == "bad_argument" and "onlymissing" in (typo.get("error") or {}).get("message", ""))
        no_doc = rest(a.base, "/v1/%s/browser_rebuild" % MODULE, {"dry_run": True})
        u.case("S-06", "thao tác ghi thiếu expect_document bị từ chối (expect_document_required)", (no_doc.get("error") or {}).get("code") == "expect_document_required", code=(no_doc.get("error") or {}).get("code"))

        # ── 2. Trang hướng dẫn ───────────────────────────────────────────────────────────
        g = u.op("guides")
        if cnt is not None:
            u.case("G-01", "guides: số trang DI_GUIDE_ = đếm độc lập", g.get("ok") is True and g.get("count") == cnt["guides"], count=g.get("count"), doc_lap=cnt["guides"], ms=g.get("ms"))
        else:
            u.case("G-01", "guides: chạy được, trả danh sách", g.get("ok") is True and isinstance(g.get("guides"), list), count=g.get("count"), ms=g.get("ms"))
        if g.get("count"):
            first = g["guides"][0]
            gt = u.op("guide_text", {"guide": str(first["id"]), "limit": 50})
            ys = [c["y_mm"] for c in gt.get("cells", [])]
            u.case("G-02", "guide_text: tổng ô = text_count của guides, 50 ô đầu xếp từ trên xuống",
                   gt.get("ok") is True and gt.get("total") == first["text_count"] and ys == sorted(ys, reverse=True),
                   guide=first["name"], total=gt.get("total"), text_count=first["text_count"], ms=gt.get("ms"))
            gt2 = u.op("guide_text", {"guide": first["name"], "offset": 10, "limit": 5})
            u.case("G-03", "guide_text theo tên + offset/limit", gt2.get("ok") is True and gt2.get("returned") == min(5, max(0, gt.get("total", 0) - 10)), returned=gt2.get("returned"))
        else:
            u.skip("G-02", "guide_text trên trang đầu", "tài liệu không có trang DI_GUIDE_")
            u.skip("G-03", "guide_text theo tên + offset/limit", "tài liệu không có trang DI_GUIDE_")

        # ── 3. Cây Browser ───────────────────────────────────────────────────────────────
        tr = u.op("browser_tree", {"limit": 50})
        top = tr.get("tree") or {}
        u.case("T-01", "browser_tree: tổng đếm cấp 1 = số view = status.tree_views", tr.get("ok") is True and sum(v.get("count", 0) for v in top.values()) == tr.get("views") == st.get("tree_views"),
               cap1={k: v.get("count") for k, v in top.items()}, missing=tr.get("missing_count"), ms=tr.get("ms"))
        tra = u.op("browser_tree", {"include_actual": True, "limit": 20})
        if tra.get("l9_unavailable"):
            u.case("T-02", "browser_tree include_actual: L9 không đọc được ⇒ question_mark_count=null + l9_unavailable=true (không bịa 0)",
                   tra.get("ok") is True and tra.get("question_mark_count") is None, l9_error=tra.get("l9_error"))
        else:
            u.case("T-02", "browser_tree include_actual: có question_mark_count", tra.get("ok") is True and isinstance(tra.get("question_mark_count"), int),
                   question_mark=tra.get("question_mark_count"), ms=tra.get("ms"))
        report["browser_tree"] = {"views": tr.get("views"), "missing_count": tr.get("missing_count"), "missing_by_parameter": tr.get("missing_by_parameter"),
                                  "question_mark_count": tra.get("question_mark_count"), "l9_unavailable": tra.get("l9_unavailable")}

        # ── 4. Audit ─────────────────────────────────────────────────────────────────────
        au = u.op("browser_audit", {"limit": 2000})
        by_rule = au.get("by_rule") or {}
        if tra.get("l9_unavailable") or au.get("l9_unavailable"):
            u.case("A-01", "browser_audit: L9 không đọc được ⇒ l9_unavailable=true và message không ghi SẠCH",
                   au.get("ok") is True and au.get("l9_unavailable") is True and "SẠCH" not in (au.get("message") or ""), message=au.get("message"))
        else:
            u.case("A-01", "browser_audit: L9 = question_mark_count của browser_tree", au.get("ok") is True and by_rule.get("L9", 0) == tra.get("question_mark_count"),
                   by_rule=by_rule, findings=au.get("findings_count"), ms=au.get("ms"))
        au1 = u.op("browser_audit", {"rules": ["L1"], "skip_l9": True})
        u.case("A-02", "browser_audit rules=[L1]: chỉ trả L1, số khớp lượt trước",
               au1.get("ok") is True and all(f["rule"] == "L1" for f in au1.get("findings", [])) and au1.get("findings_count") == by_rule.get("L1", 0), L1=au1.get("findings_count"))
        report["browser_audit_before"] = by_rule
        na = u.op("naming_audit", {"limit": 5})
        if cnt is not None:
            u.case("N-01", "naming_audit: 8 nhóm tên + Level = đếm độc lập", na.get("ok") is True and len(na.get("groups", [])) == 8 and (na.get("levels") or {}).get("total") == cnt["levels"],
                   groups=[(x["group"], x["total"], x["errors"]) for x in na.get("groups", [])], levels=(na.get("levels") or {}).get("total"), doc_lap=cnt["levels"], errors=na.get("errors_total"))
        else:
            u.case("N-01", "naming_audit: chạy được, 8 nhóm tên", na.get("ok") is True and len(na.get("groups", [])) == 8,
                   groups=[(x["group"], x["total"], x["errors"]) for x in na.get("groups", [])], errors=na.get("errors_total"))
        report["naming_audit"] = {"errors_total": na.get("errors_total"), "file_name": na.get("file_name"), "levels": na.get("levels")}
        sy_args = {"limit": 10}
        if a.registry:
            sy_args["registry_tsv"] = a.registry
        elif a.spec:
            sy_args["spec_json"] = a.spec
        sy = u.op("systems_audit", sy_args)
        sy_ok = sy.get("ok") is True and ((not (a.registry or a.spec)) or isinstance(sy.get("registry"), dict))
        if cnt is not None:
            sy_ok = sy_ok and sy.get("system_types") == cnt["systems"]
        u.case("Y-01", "systems_audit: chạy được" + (" · số System Type = đếm độc lập" if cnt is not None else "") + (" · có so với " + ("registry" if a.registry else "spec_json") if (a.registry or a.spec) else ""),
               sy_ok, system_types=sy.get("system_types"), doc_lap=(cnt or {}).get("systems"), internal_ok=sy.get("internal_ok"), errors=sy.get("errors"),
               issues={k: v.get("count") for k, v in (sy.get("issues") or {}).items()}, registry=sy.get("registry"), ms=sy.get("ms"))
        report["systems_audit"] = {"system_types": sy.get("system_types"), "internal_ok": sy.get("internal_ok"), "errors": sy.get("errors"),
                                   "issues": {k: v.get("count") for k, v in (sy.get("issues") or {}).items()}, "registry": sy.get("registry")}

        # ── 5. Kế hoạch dựng lại cây — chỉ đọc, không được đổi gì ────────────────────────
        p1 = u.op("browser_plan", {"plan_limit": 5000})
        plan = p1.get("plan", [])
        u.case("P-01", "browser_plan (op đọc): có kế hoạch từ → thành kèm lý do và trạng thái từng dòng, transaction=dry_run",
               p1.get("ok") is True and p1.get("dry_run") is True and p1.get("transaction") == "dry_run" and p1.get("applied") == 0
               and all(k in row for row in plan for k in ("view_id", "view", "parameter", "from", "to", "reason", "status"))
               and all(row["status"] in ("planned", "locked", "no_param", "not_string", "owned_by_others") for row in plan)
               and p1.get("will_apply") == sum(1 for row in plan if row["status"] == "planned"),
               changes=p1.get("changes"), will_apply=p1.get("will_apply"), locked=p1.get("skipped_locked"), by_param=p1.get("changes_by_parameter"),
               unresolved=p1.get("unresolved_views"), views_scanned=p1.get("views_scanned"), ms=p1.get("ms"))
        pr = u.op("browser_rebuild", {"plan_limit": 5000})
        u.case("P-02", "browser_rebuild mặc định dry_run=true, không ghi, cùng số thay đổi với browser_plan",
               pr.get("ok") is True and pr.get("dry_run") is True and pr.get("transaction") == "dry_run" and pr.get("applied") == 0 and pr.get("changes") == p1.get("changes"),
               changes=pr.get("changes"))
        sample_ids = sorted({row["view_id"] for row in plan})[:6]
        before = {}
        if plan and PIN["independent"]:
            before = read_params(sample_ids)
            u.case("P-03", "kế hoạch khớp hiện trạng: 'from' của từng dòng = giá trị đọc độc lập",
                   all(before.get(str(row["view_id"]), {}).get(row["parameter"]) == row["from"] for row in plan if row["view_id"] in sample_ids), so_view_doi_chieu=len(sample_ids))
        elif not plan:
            u.skip("P-03", "kế hoạch khớp hiện trạng (đọc lại độc lập)", "kế hoạch rỗng — không có dòng nào để đối chiếu")
        else:
            u.skip("P-03", "kế hoạch khớp hiện trạng (đọc lại độc lập)", "không có --independent")
        p1b = u.op("browser_plan", {"plan_limit": 5000})
        if plan and PIN["independent"]:
            after_dry = read_params(sample_ids)
            u.case("P-04", "browser_plan lần hai cùng số thay đổi; tham số view không đổi (đọc lại độc lập)", p1b.get("changes") == p1.get("changes") and after_dry == before,
                   lan1=p1.get("changes"), lan2=p1b.get("changes"))
        else:
            u.case("P-04", "browser_plan lần hai cùng số thay đổi (đọc lại độc lập: bỏ)", p1b.get("changes") == p1.get("changes"), lan1=p1.get("changes"), lan2=p1b.get("changes"))
        if sample_ids:
            p2 = u.op("browser_plan", {"scope": "ids", "view_ids": sample_ids[:2] + [-777]})
            u.case("P-05", "scope=ids chỉ quét đúng số view truyền, id lạ trả ở ids_not_found", p2.get("ok") is True and p2.get("views_scanned") == len(sample_ids[:2])
                   and p2.get("ids_not_found") == [-777] and p2.get("changes") <= p1.get("changes"), views_scanned=p2.get("views_scanned"), ids_not_found=p2.get("ids_not_found"))
        else:
            u.skip("P-05", "scope=ids", "kế hoạch rỗng — không có view mẫu")
        pm = u.op("browser_plan", {"only_missing": True})
        u.case("P-06", "only_missing=true: mọi dòng có from = ''", pm.get("ok") is True and all(row["from"] == "" for row in pm.get("plan", [])), changes=pm.get("changes"))
        pw = mcp_call(a.base, "spec_template_browser_plan", {"plan_limit": 1})
        u.case("P-07", "đường agent (MCP tools/call spec_template_browser_plan) trả cùng số thay đổi", pw.get("ok") is True and pw.get("changes") == p1.get("changes"), changes=pw.get("changes"), via=pw.get("via"))
        if plan:
            row0 = plan[0]
            amb = u.op("view_set_params", {"view": "__KHONG_CO_VIEW_NAY__", "category": "X"})
            u.case("P-08", "view_set_params tên không có → not_found (không ghi)", (amb.get("error") or {}).get("code") == "not_found", code=(amb.get("error") or {}).get("code"))
            vb = u.op("view_set_params", {"view": str(row0["view_id"]), "stage": "IV.KHONG_CO"})
            u.case("P-09", "view_set_params từ chối stage ngoài chuẩn (bad_argument), không ghi", (vb.get("error") or {}).get("code") == "bad_argument")
        report["rebuild_plan"] = {"changes": p1.get("changes"), "will_apply": p1.get("will_apply"), "skipped_locked": p1.get("skipped_locked"),
                                  "changes_by_parameter": p1.get("changes_by_parameter"), "unresolved_views": p1.get("unresolved_views"), "sample": plan[:20]}

        # ── 6. GHI — chỉ khi --apply, trên bản sao, mọi điều kiện phải đủ ─────────────────
        if a.apply:
            blockers = []
            if st.get("ok") is not True:
                blockers.append("status.ok khác true")
            if PIN["workshared"]:
                blockers.append("tài liệu workshared")
            if st.get("document") != a.expect_doc:
                blockers.append("document '%s' khác --expect-doc '%s'" % (st.get("document"), a.expect_doc))
            paths = [p.lower().rstrip("\\/") for p in (st.get("paths") or [st.get("path") or ""])]
            if a.expect_path.lower().rstrip("\\/") not in paths:
                blockers.append("path %s khác --expect-path '%s'" % (paths, a.expect_path))
            bad_cases = u.failed({"S", "P", "R", "T", "A"})
            if bad_cases:
                blockers.append("có ca hỏng trước đó: " + ", ".join(bad_cases))
            if not plan:
                blockers.append("kế hoạch rỗng — không có gì để ghi")
            if blockers:
                print("\n== KHÔNG VÀO NHÓM GHI (--apply bị chặn):", "; ".join(blockers))
                u.skip("W-00", "điều kiện vào nhóm ghi", "; ".join(blockers))
            else:
                print("\n== CA GHI (--apply) trên tài liệu:", PIN["doc"], "·", a.expect_path, "==")
                views_to_write = p1.get("views_to_write", 0)
                w1 = u.op("browser_rebuild", {"dry_run": False, "plan_limit": 5000, "limit": max(1, views_to_write), "expect_path": a.expect_path})
                wplan = w1.get("plan", [])
                statuses = {}
                for row in wplan:
                    statuses[row.get("status")] = statuses.get(row.get("status"), 0) + 1
                u.case("W-01", "browser_rebuild dry_run=false: Transaction Committed, applied = will_apply, errors_count = 0, mọi dòng có trạng thái",
                       w1.get("ok") is True and w1.get("transaction") == "Committed" and w1.get("applied") == w1.get("will_apply") == p1.get("will_apply") and w1.get("errors_count") == 0
                       and sum(statuses.values()) == w1.get("changes"),
                       changes=w1.get("changes"), applied=w1.get("applied"), locked=w1.get("skipped_locked"), owned=w1.get("owned_by_others"), statuses=statuses, transaction=w1.get("transaction"), ms=w1.get("ms"))
                applied_rows = [row for row in wplan if row.get("status") == "applied"]
                if applied_rows and PIN["independent"]:
                    check_ids = sorted({row["view_id"] for row in applied_rows})[:8]
                    after = read_params(check_ids)
                    u.case("W-02", "đọc lại độc lập: view đã ghi mang đúng giá trị 'to'",
                           all(after.get(str(row["view_id"]), {}).get(row["parameter"]) == row["to"] for row in applied_rows if row["view_id"] in check_ids),
                           so_view=len(check_ids), so_dong=sum(1 for row in applied_rows if row["view_id"] in check_ids))
                else:
                    u.skip("W-02", "đọc lại độc lập giá trị đã ghi", "không có --independent" if applied_rows else "không có dòng applied")
                w2 = u.op("browser_plan", {"plan_limit": 5000})
                u.case("W-03", "browser_plan sau khi ghi: will_apply = 0, số dòng còn lại = số bị khoá / người khác giữ (= changes − applied)",
                       w2.get("ok") is True and w2.get("will_apply") == 0 and w2.get("changes") == w1.get("changes", 0) - w1.get("applied", 0),
                       con_lai=w2.get("changes"), will_apply=w2.get("will_apply"), mong=w1.get("changes", 0) - w1.get("applied", 0))
                au2 = u.op("browser_audit", {"limit": 2000})
                br2 = au2.get("by_rule") or {}
                worse = {r: (by_rule.get(r, 0), br2.get(r, 0)) for r in ("L1", "L2", "L3", "L4", "L5", "L10") if br2.get(r, 0) > by_rule.get(r, 0)}
                u.case("W-04", "browser_audit sau ghi: L1–L5, L10 không tăng", au2.get("ok") is True and not worse, truoc=by_rule, sau=br2, tang=worse or None)
                report["browser_audit_after"] = br2
                if applied_rows:
                    row = applied_rows[0]
                    key = {"DI_VIEW_STAGE": "stage", "TYPE": "type", "VIEW_CATEGORY": "category", "DI_VIEW_LEVEL": "level"}[row["parameter"]]
                    vs = u.op("view_set_params", {"view": str(row["view_id"]), key: row["to"], "expect_path": a.expect_path})
                    u.case("W-05", "view_set_params đặt lại đúng giá trị đã có → unchanged, transaction=no_changes (không commit rỗng)",
                           vs.get("ok") is True and vs.get("unchanged") == 1 and vs.get("applied") == 0 and vs.get("transaction") == "no_changes", results=vs.get("results"))
                    locked_rows = [r2 for r2 in wplan if r2.get("status") == "locked"]
                    if locked_rows:
                        lr = locked_rows[0]
                        key2 = {"DI_VIEW_STAGE": "stage", "TYPE": "type", "VIEW_CATEGORY": "category", "DI_VIEW_LEVEL": "level"}[lr["parameter"]]
                        vl = u.op("view_set_params", {"view": str(lr["view_id"]), key2: lr["to"], "expect_path": a.expect_path})
                        u.case("W-06", "view_set_params lên tham số bị view template khoá → ok=false not_writable, không ghi",
                               vl.get("ok") is False and (vl.get("error") or {}).get("code") == "not_writable" and vl.get("transaction") == "no_changes", results=vl.get("results"))
                    else:
                        u.skip("W-06", "view_set_params lên tham số bị khoá", "kế hoạch không có dòng locked")
                else:
                    u.skip("W-05", "view_set_params giá trị đã có", "không có dòng applied")
                    u.skip("W-06", "view_set_params lên tham số bị khoá", "không có dòng applied")
        else:
            print("\n(bỏ nhóm W: không có --apply — ca ghi chỉ chạy trên bản sao template, kèm --expect-doc và --expect-path)")

        try:
            check_document()
            u.case("Z-01", "tài liệu và view active không đổi suốt lượt", True, document=PIN["doc"], view_id=PIN["view"])
        except WrongDocument as e:
            u.case("Z-01", "tài liệu và view active không đổi suốt lượt", False, loi=str(e))
    except WrongDocument as e:
        print("\nDỪNG GIỮA CHỪNG:", e)
        print("Không gọi thêm lệnh nào vào tài liệu khác. Mở lại đúng tài liệu và view rồi chạy lại.")
        report["aborted"] = str(e)
        write_report(a, report, u)
        return 2
    except Exception as e:  # noqa: BLE001 — lỗi script / mạng: ghi báo cáo rồi thoát 2, không chết câm
        print("\nLỖI SCRIPT:", repr(e))
        traceback.print_exc()
        report["crashed"] = repr(e)
        report["traceback"] = traceback.format_exc()
        write_report(a, report, u)
        return 2

    # ── Kết ──────────────────────────────────────────────────────────────────────────────
    passed = sum(1 for c in u.cases if c["pass"] is True)
    failed = sum(1 for c in u.cases if c["pass"] is False)
    skipped = [c for c in u.cases if c["pass"] is None]
    report["passed"], report["failed"], report["skipped"], report["total"] = passed, failed, len(skipped), len(u.cases)
    base = a.out[:-5] if a.out.endswith(".json") else a.out
    md = ["# UAT 06.Spec-template", "",
          "- Tài liệu: `%s` · bắt đầu %s · apply=%s · independent=%s" % (report.get("document"), report["started"], a.apply, PIN["independent"]),
          "- Ca: **%d đạt · %d hỏng · %d không kiểm được** (tổng %d)" % (passed, failed, len(skipped), len(u.cases)), "",
          "## Luật cây Browser (số phát hiện)", "", "| Luật | Trước | Sau (nếu ghi) |", "|---|---|---|"]
    before_rules = report.get("browser_audit_before") or {}
    after_rules = report.get("browser_audit_after") or {}
    for r in ["L1", "L2", "L3", "L4", "L5", "L6", "L7", "L8", "L9", "L10"]:
        md.append("| %s | %s | %s |" % (r, before_rules.get(r, 0), after_rules.get(r, "") if after_rules else ""))
    md += ["", "## Các ca", "", "| ID | Ca | Kết quả |", "|---|---|---|"]
    for c in u.cases:
        md.append("| %s | %s | %s |" % (c["id"], c["name"], "ĐẠT" if c["pass"] is True else ("HỎNG" if c["pass"] is False else "KHÔNG KIỂM ĐƯỢC: " + c.get("skipped", ""))))
    with open(base + ".md", "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(md) + "\n")
    write_report(a, report, u)
    print("\nKẾT QUẢ: %d đạt · %d hỏng · %d không kiểm được (tổng %d) · báo cáo: %s · %s" % (passed, failed, len(skipped), len(u.cases), a.out, base + ".md"))
    for c in skipped:
        print("  không kiểm được:", c["id"], "·", c["name"], "·", c["skipped"])
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
