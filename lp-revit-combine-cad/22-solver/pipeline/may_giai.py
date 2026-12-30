# -*- coding: utf-8 -*-
"""Module 22 `solver`: cửa vào chung của bộ giải căn hộ. Chạy trên máy, KHÔNG cần Revit và không chạm model.

  python -X utf8 may_giai.py <op>        tham số là một JSON object ở stdin, kết quả là một JSON ở stdout

CLI (`call solver.<op>`), REST (`POST /v1/solver/<op>`), MCP (`solver_<op>`) và tiện ích .mcpb (`lp_solver_<op>`) đều gọi tệp này.
"""
import importlib.util
import io
import json
import os
import shutil
import socket
import subprocess
import sys
import time
import traceback
from contextlib import redirect_stdout

DAY = os.path.dirname(os.path.abspath(__file__))
API = "0.1.0"
THU_VIEN = ("numpy", "scipy", "shapely")
CAI = "python -m pip install numpy scipy shapely"


def _s(mo_ta, **k):
    return {"type": k.pop("type", "string"), "description": mo_ta, **k}


CAN = {"unit_file": _s("Tệp căn đọc từ xref (cad_reader.read_unit cất; schema lp-spec-qltk/mat-bang). Bắt buộc."),
       "space_file": _s("Tệp không gian: danh sách khối tường, trần, dầm, sàn, cột; hoặc kết quả JSON của cad_reader.space_map. Bắt buộc, hoặc truyền thẳng space."),
       "space": _s("Không gian truyền thẳng, cùng khuôn space_file.", type=["object", "array"]),
       "settings": _s("Thông số: doi_khong_gian [dx, dy] (toạ độ bản vẽ → hệ không gian), day_san (đáy sàn chính, mm), cot_san, bao_on {hệ: mm}, noi [{ten, he, od, dn, tu, den, rong, cao, z_dau, duoi_may}] (tuyến tự tìm giữa đầu chờ và máy: CHW, CD, FA, TE…), "
                      "ngoai_le [[tuyến, tuyến, lý do]], cao_do_co_dinh {hệ: z}, khung_toa_do {origin_mm, angle_deg}, khe, khe_tren, khe_tran, doc, chi_tiet {thiet_bi: {lavabo: {cap: [...]}}} (số của DỰ ÁN này đè bảng chi tiết chung, chỉ khai chỗ khác). Xem solver.rules, solver.typical_details.", type="object"),
       "settings_file": _s("Tệp JSON thông số, thay cho settings."), "out_dir": _s("Thư mục ghi kết quả. Bắt buộc. Chỉ ghi trong thư mục này."),
       "colors_file": _s("Bảng màu theo filter của view trong dự án {hệ hoặc nhóm: #RRGGBB}. Bỏ trống = bảng màu template."), "profile_file": _s("Tệp JSON kết quả route.type_profile (học từ căn hoặc tầng đã dựng): tự điền ElementId loại ống, hệ, Level vào lệnh dựng và bảo ôn cho hệ chưa khai."), "existing_file": _s("Tệp JSON kết quả route.unit_existing (tham số lấy ở `hoi_co_san` của solver.commands): tự điền tê vào trục, đầu phun, thiết bị và báo phần đã dựng."), "time_limit_s": _s("Hạn giải MILP, giây (mặc định 60).", type="number")}
OPS = [
    ("00", "catalog", "Danh sách thao tác kèm JSON Schema.", {}),
    ("01", "status", "Bộ giải sẵn sàng chưa: phiên bản Python, thư viện, bộ chia làn, bộ đổi IFC, lõi xem 3D. Thiếu gì nói cách cài.", {}),
    ("02", "rules", "Mọi luật bộ giải đang áp và giá trị mặc định của từng thông số.", {}),
    ("10", "unit_solve", "GIẢI CẢ CĂN trong một lần gọi: chia làn mép–mép mặt TOP → tự tìm tuyến cho hệ chưa có nét (CHW, CD, FA, TE…) → gỡ chỗ còn chồng → MILP cao độ mọi hệ (1 ống né nhiều ống, nhỏ né lớn, ống dốc đứng yên, chui dầm, tránh trần và bẫy) → phụ kiện từng nút → giá treo → "
                         "CAD phối hợp và từng hệ → IFC → danh sách lệnh dựng Revit có thứ tự. Trả tóm tắt và đường dẫn tệp. Gọi thao tác này TRƯỚC khi tự nghĩ tuyến.", CAN),
    ("11", "commands", "Danh sách lệnh dựng của lần giải gần nhất trong out_dir, lọc theo bước hoặc trạng thái; mỗi lệnh có op, tham số, và tham số còn thiếu phải lấy từ model.",
     {"out_dir": CAN["out_dir"], "step": _s("Chỉ một bước, vd B18."), "state": _s("san_sang · co_tuyen · luc_chay.", enum=["san_sang", "co_tuyen", "luc_chay"]), "limit": _s("Số lệnh tối đa (mặc định 40).", type="integer")}),
    ("12", "result", "Đọc một phần kết quả giải: cao_do, nhac, mat_top, cham, phu_kien, gia_treo, ong, khoi, chia_lan, dau_cho (đầu chờ nước, thoát và loại phễu của từng thiết bị theo chi tiết điển hình).",
     {"out_dir": CAN["out_dir"], "part": _s("Phần cần đọc.", enum=["cao_do", "nhac", "mat_top", "cham", "phu_kien", "gia_treo", "ong", "khoi", "chia_lan", "dau_cho"]), "system": _s("Chỉ một hệ (ong, khoi, phu_kien, gia_treo)."), "limit": _s("Số dòng tối đa (mặc định 100).", type="integer")}),
    ("13", "route_find", "Tìm một tuyến trên mặt bằng giữa hai điểm, né ống, cột, không chạy dọc trong tường, mép–mép đủ khe. Trả điểm gãy, số co, chiều dài.",
     {"from": _s("[x, y] mm.", type="array"), "to": _s("[x, y] mm.", type="array"), "width_mm": _s("Bề rộng ngoài kể bảo ôn.", type="number"), "pipes": _s("Ống phải né: [{a: [x, y], b: [x, y], od, insulation}].", type="array"),
      "walls": _s("Tường: [[x0, y0, x1, y1]].", type="array"), "blocks": _s("Vùng cấm (cột, hộp kỹ thuật): [[x0, y0, x1, y1]].", type="array"), "gap_mm": _s("Khe mép–mép (mặc định 50).", type="number"), "bends_45": _s("true = đổi hướng bằng hai lơi 45°.", type="boolean")}),
    ("15", "typical_details", "Bảng chi tiết lắp đặt điển hình bộ giải đang dùng: đầu chờ nóng lạnh, ống thoát, trong tường hay ngoài tường của từng loại thiết bị, luật nhận FT và FD, thành phần cụm van giảm áp. unit_solve luôn áp bảng này; đọc khi cần trả lời hoặc đối chiếu bản vẽ.",
     {"fixture": _s("Chỉ một loại: bon_cau, bon_cau_ptrap, bon_cau_cong_cong, lavabo, bon_tam, sen, chau_bep, chau_tieu, may_giat."), "settings_file": _s("Tệp thông số dự án: có mục chi_tiet thì trả bảng đã đè số của dự án.")}),
    ("16", "prv_set", "Giải cụm van giảm áp cấp nước theo chi tiết điển hình: kieu=ngang (nhánh sau bơm tăng áp, đường vòng ở dưới, xả áp ở trên) hoặc kieu=dung (trên trục chảy trọng lực, thêm nhánh nhỏ cho lưu lượng thấp). Trả vị trí 3D từng van, lọc, đồng hồ, cảm biến, ống nối, khung bao, chỗ vướng và tham số water.network_build.",
     {"kieu": _s("Bỏ trống thì suy từ nguon.", enum=["ngang", "dung"]), "nguon": _s("bom_tang_ap → ngang; trong_luc → dung.", enum=["bom_tang_ap", "trong_luc"]), "dn": _s("Cỡ ống chính. Bắt buộc.", type="integer"), "dn_vong": _s("Cỡ đường vòng (mặc định = dn).", type="integer"),
      "dn_nho": _s("Cỡ nhánh lưu lượng thấp. Bắt buộc với kiểu dung.", type="integer"), "dn_xa": _s("Cỡ đường xả áp. Bắt buộc.", type="integer"), "goc": _s("[x, y, z] mm điểm bắt đầu cụm. Bắt buộc.", type="array"), "huong": _s("Hướng nước chảy [x, y, z]; kiểu dung mặc định đi xuống.", type="array"),
      "phia": _s("Vectơ vuông góc hướng nước, chỉ về phía thao tác. Bắt buộc.", type="array"), "ong_xa_ve": _s("[x, y] trục thoát nhận nước xả.", type="array"), "kich_thuoc": _s("Chiều dài thật của family {\"VAN-50\": 120, \"PRV-50\": 210, \"LOC-50\": …, \"RC-50\": …, \"TE-50\": …, \"XA-25\": …}; thiếu thì ước theo hình và ghi ở gia_dinh.", type="object"),
      "od": _s("Đường kính ngoài theo DN nếu khác PPR.", type="object"), "vat_can": _s("[{ten, min: [x, y, z], max: [x, y, z]}].", type="array"), "he": _s("Hệ (mặc định CW)."), "nhan": _s("Nhãn dựng."), "lech_vong": _s("Khoảng tim đường vòng, mm.", type="number"), "lech_nho": _s("Khoảng tim nhánh nhỏ, mm.", type="number"), "out_dir": _s("Có thì ghi thêm tệp IFC của cụm.")}),
    ("14", "view", "Mở mô hình 3D của lần giải trong trình duyệt (chỉ máy này). Trả địa chỉ.", {"out_dir": CAN["out_dir"], "port": _s("Cổng (mặc định 18960).", type="integer"), "open": _s("false = chỉ trả địa chỉ.", type="boolean")}),
]


class Loi(Exception):
    def __init__(self, ma, chu):
        super().__init__(chu)
        self.ma = ma


def _doc(t):
    if not os.path.isfile(t):
        raise Loi("not_found", "không có tệp " + t)
    with open(t, encoding="utf-8-sig") as f:
        return json.load(f)


def _ra(a):
    d = a.get("out_dir")
    if not d or not os.path.isabs(d):
        raise Loi("bad_argument", "out_dir phải là đường dẫn tuyệt đối")
    return d


# Lõi xem 3D cài riêng trên máy, không kèm trong gói phát hành.
XEM_APP = os.path.join(os.environ.get("LOCALAPPDATA", ""), "LPOpenBIM", "viewer", "app")


def _co(ten, bien, *cho):
    return next((p for p in (os.environ.get(bien), *cho) if p and os.path.exists(p)), None)


def ifc_exe():
    return _co("ifc", "LP_IFC_TO_VIEWER", os.path.join(DAY, "bin", "ifc_to_viewer.exe"))


def op_catalog(a):
    return {"module": "solver", "module_id": "22", "api": API, "needs_revit": False, "ops": [{"id": "22." + i, "op": o, "write": False, "status": "chuẩn", "description": m, "input_schema": {"type": "object", "properties": p, "additionalProperties": False}} for i, o, m, p in OPS]}


def op_status(a):
    tv = {}
    for t in THU_VIEN:
        tv[t] = importlib.util.find_spec(t) is not None
    lan = None
    if all(tv.values()):
        import can_ho
        lan = can_ho.exe_lan()
    ok = all(tv.values())
    return {"san_sang": ok, "python": sys.version.split()[0], "thu_vien": tv, "chia_lan": bool(lan), "doi_ifc": bool(ifc_exe()), "xem_3d": bool(_co("app", "LP_VIEWER_APP", XEM_APP)),
            "can_lam": ([] if ok else [CAI]) + ([] if lan else ["thiếu bộ chia làn: cần bin\\giai-lan.exe hoặc Visual Studio để tự biên dịch"]) + ([] if ifc_exe() else ["chưa có bộ đổi IFC: vẫn giải và xuất IFC, chỉ không dựng gói xem 3D (biến LP_IFC_TO_VIEWER)"])}


def op_rules(a):
    import giai_can
    import giai_tuyen
    import phu_kien
    return {"luat": [
        "Thứ tự giữ chỗ: ống tự chảy và thông hơi → ống gió, máy → nước lạnh máy → gió nhỏ → chữa cháy → cấp nước.",
        "Ống tự chảy, thông hơi, ống gió, máy không bao giờ nhấc lên hạ xuống; hệ khác nhường.",
        "Số ít né số nhiều: một lần nhấc qua cả cụm chỉ tính một giá, nên 1 ống qua 4 ống thay cho 4 ống qua 1 ống.",
        "Ống nhỏ né ống lớn: giá nhấc tăng theo đường kính.",
        "Mặt TOP: mọi cặp khác hệ song song cách mép–mép 50 kể cả bảo ôn, dù khác cao độ; vùng quanh trục và cổng máy nước lạnh xét riêng.",
        "Đổi cao độ chỉ bằng 45° hoặc 90°, độ nhấc đủ cho hai co liền nhau. Nước ngưng, thoát nước chỉ lơi 45°.",
        "Đỉnh cách đáy dầm, sàn; đáy cách mặt trên trần; thân bẫy không chạm trần. Thiếu đáy sàn thì từ chối giải.",
        "Hai khúc ống gió liền nhau lệch cao độ có giới hạn; đầu chờ giữ đúng cao độ thật."], "mac_dinh": giai_can.MAC_DINH, "gia_tuyen": giai_tuyen.GIA, "khe_mat_top": giai_tuyen.KHE_TOP, "hang": giai_tuyen.HANG,
        "giá_treo_ong": phu_kien.GIA_ONG[:-1], "giá_treo_gio": phu_kien.GIA_GIO[:-1]}


def op_unit_solve(a):
    import can_ho
    import khong_gian
    ra = _ra(a)
    if not a.get("unit_file"):
        raise Loi("bad_argument", "thiếu unit_file")
    ts = a.get("settings") or (_doc(a["settings_file"]) if a.get("settings_file") else {})
    kg = a.get("space") or (_doc(a["space_file"]) if a.get("space_file") else None)
    if kg is None:
        raise Loi("bad_argument", "thiếu space_file hoặc space")
    os.makedirs(ra, exist_ok=True)
    tep = {}
    for ten, d in (("khong-gian.json", khong_gian.doc(kg, ts.get("khung_toa_do"))), ("thong-so.json", ts)):
        tep[ten] = os.path.join(ra, ten)
        with open(tep[ten], "w", encoding="utf-8", newline="\n") as f:
            json.dump(d, f, ensure_ascii=False)
    lenh = ["--can", a["unit_file"], "--khong-gian", tep["khong-gian.json"], "--thong-so", tep["thong-so.json"], "--ra", ra, "--gio", str(a.get("time_limit_s", 60))]
    lenh += ["--ifc-exe", ifc_exe()] if ifc_exe() else []
    lenh += ["--ho-so-loai", a["profile_file"]] if a.get("profile_file") else []
    lenh += ["--co-san", a["existing_file"]] if a.get("existing_file") else []
    lenh += ["--mau", a["colors_file"]] if a.get("colors_file") else []
    b = io.StringIO()
    with redirect_stdout(b):
        can_ho.main(lenh)
    kq = json.loads(b.getvalue().strip().splitlines()[-1])
    if not kq.get("ok"):
        raise Loi("solve_failed", kq.get("error", "không rõ"))
    kq["tep"] = {"ket_qua": os.path.join(ra, "ket-qua.json"), "lenh": os.path.join(ra, "lenh.json"), "cad": os.path.join(ra, "cad"), "ifc": kq.pop("ifc")}
    kq["ket_luan"] = "đạt cả hai cổng: 0 va chạm, 0 cặp chồng mặt TOP" if kq["dat"] else "CHƯA đạt: xem mat_top.con, bu, cham bằng solver.result"
    return kq


def op_typical_details(a):
    import chi_tiet
    b = chi_tiet.bang(_doc(a["settings_file"]).get("chi_tiet") if a.get("settings_file") else None)
    if a.get("fixture"):
        if a["fixture"] not in b["thiet_bi"]:
            raise Loi("bad_argument", "không có loại %s; có: %s" % (a["fixture"], ", ".join(b["thiet_bi"])))
        return {"don_vi": b["don_vi"], a["fixture"]: b["thiet_bi"][a["fixture"]]}
    return b


def op_prv_set(a):
    import can_ho
    import cum_giam_ap
    thieu = [k for k in ("dn", "dn_xa", "goc", "phia") if not a.get(k)]
    if thieu:
        raise Loi("bad_argument", "thiếu " + ", ".join(thieu))
    try:
        kq = cum_giam_ap.lap(a)
    except cum_giam_ap.Loi as e:
        raise Loi(e.ma, str(e))
    if a.get("out_dir"):
        import xuat_ifc
        ra = _ra(a)
        os.makedirs(ra, exist_ok=True)
        kq["ifc"] = os.path.join(ra, "cum-giam-ap.ifc")
        xuat_ifc.ghi_ifc(kq["ifc"], kq["lenh"]["tham_so"]["label"], xuat_ifc.vat_can(cum_giam_ap.mo_hinh(kq, a.get("he", "CW")), can_ho.mau_he()))
    return {"ok": kq["dat"], **kq}


def op_commands(a):
    d = _doc(os.path.join(_ra(a), "lenh.json"))
    L = [x for x in d["lenh"] if a.get("step") in (None, x["buoc"]) and a.get("state") in (None, x["trang_thai"])]
    n = int(a.get("limit", 40))
    return {"tom_tat": d["tom_tat"], "so": len(L), "lenh": L[:n], "con_nua": max(0, len(L) - n)}


def op_result(a):
    d = _doc(os.path.join(_ra(a), "ket-qua.json"))
    p = a.get("part", "cao_do")
    if p not in d:
        raise Loi("bad_argument", "không có phần " + str(p))
    v, n = d[p], int(a.get("limit", 100))
    if isinstance(v, list):
        v = [x for x in v if a.get("system") in (None, x.get("he"))]
        return {"part": p, "so": len(v), "du_lieu": v[:n], "con_nua": max(0, len(v) - n)}
    return {"part": p, "dat": d["dat"], "du_lieu": v}


def op_route_find(a):
    import math

    import giai_tuyen
    if not a.get("from") or not a.get("to") or not a.get("width_mm"):
        raise Loi("bad_argument", "cần from, to, width_mm")
    ong = [{"id": str(i), "tuyen": str(i), "he": "?", "od": float(o["od"]), "bo": float(o.get("insulation", 0)), "a": tuple(o["a"][:2]), "b": tuple(o["b"][:2])} for i, o in enumerate(a.get("pipes") or [])]
    kq = giai_tuyen.BanDo(a.get("walls") or [], a.get("blocks") or []).tim(tuple(a["from"][:2]), tuple(a["to"][:2]), a["width_mm"] / 2, ong, a.get("gap_mm", giai_tuyen.KHE_TOP))
    if kq is None:
        raise Loi("no_route", "không tìm được tuyến")
    P = giai_tuyen.vat_goc(kq[0]) if a.get("bends_45") else kq[0]
    moi = [{"id": "m%d" % i, "tuyen": "mới", "he": "mới", "od": float(a["width_mm"]), "bo": 0.0, "a": p, "b": q} for i, (p, q) in enumerate(zip(P, P[1:]))]
    con = [h for h in giai_tuyen.mat_top(moi + ong, khe=a.get("gap_mm", giai_tuyen.KHE_TOP))[0] if h["a"].startswith("m") != h["b"].startswith("m")]
    return {"diem": [[round(c, 1) for c in p] for p in P], "so_co": len(P) - 2, "dai_mm": round(sum(math.dist(p, q) for p, q in zip(P, P[1:])), 1), "con_sat": con}


def op_view(a):
    ra, cong = _ra(a), int(a.get("port", 18960))
    app, node = _co("app", "LP_VIEWER_APP", XEM_APP), shutil.which("node")
    may = _co("serve", "LP_VIEWER_SERVE", os.path.join(os.path.dirname(XEM_APP), "serve.mjs"), os.path.join(os.path.expanduser("~"), ".claude", "skills", "lp-glb-viewer", "scripts", "serve.mjs"))
    if not os.path.isdir(os.path.join(ra, "mo-hinh")):
        raise Loi("not_found", "lần giải này chưa có gói 3D (solver.status nêu cách cài bộ đổi IFC)")
    if not (app and node and may):
        raise Loi("viewer_missing", "chưa có lõi xem 3D trên máy: cần Node.js và biến LP_VIEWER_APP trỏ tới thư mục app")
    with socket.socket() as s:
        if s.connect_ex(("127.0.0.1", cong)) == 0:
            raise Loi("port_busy", "cổng %d đang có chương trình khác dùng, truyền port khác" % cong)
    ten = os.path.basename(ra.rstrip("\\/")) or "can"
    p = subprocess.Popen([node, may, "--app", app, "--model", "%s=%s" % (ten, os.path.join(ra, "mo-hinh")), "--port", str(cong)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "DETACHED_PROCESS", 0))
    url = "http://127.0.0.1:%d/app/glb.html?job=%s" % (cong, ten)
    for _ in range(40):
        time.sleep(0.1)
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", cong)) == 0:
                break
    else:
        raise Loi("viewer_failed", "máy chủ xem 3D không lên")
    if a.get("open", True):
        import webbrowser
        webbrowser.open(url)
    return {"url": url, "pid": p.pid, "tat": "đóng tiến trình %d khi xem xong" % p.pid}


def goi(op, a):
    t0 = time.time()
    ten = {o for _, o, _, _ in OPS}
    if op not in ten:
        return {"ok": False, "op": op, "module": "solver", "error": {"code": "unknown_op", "message": "không có thao tác '%s'; có: %s" % (op, ", ".join(sorted(ten)))}}
    khai = next(p for _, o, _, p in OPS if o == op)
    la = sorted(set(a) - set(khai))
    try:
        if la:
            raise Loi("bad_argument", "tham số lạ: " + ", ".join(la))
        r = globals()["op_" + op](a)
        return {"ok": r.pop("ok", True), "op": op, "module": "solver", "api": API, "ms": round((time.time() - t0) * 1000), **r}
    except Loi as e:
        ma, chu = e.ma, str(e)
    except ModuleNotFoundError as e:
        ma, chu = "python_missing_package", "thiếu thư viện %s. Cài: %s" % (e.name, CAI)
    except Exception as e:
        print(traceback.format_exc(), file=sys.stderr)
        ma, chu = "internal", "%s: %s" % (type(e).__name__, e)
    return {"ok": False, "op": op, "module": "solver", "api": API, "ms": round((time.time() - t0) * 1000), "error": {"code": ma, "message": chu}}


def main():
    sys.path.insert(0, DAY)
    sys.stdout.reconfigure(encoding="utf-8")
    chu = sys.stdin.buffer.read().decode("utf-8-sig").strip() if not sys.stdin.isatty() else ""
    try:
        a = json.loads(chu) if chu else {}
        if not isinstance(a, dict):
            raise ValueError("tham số phải là JSON object")
    except ValueError as e:
        r = {"ok": False, "module": "solver", "error": {"code": "bad_json", "message": str(e)}}
    else:
        r = goi(sys.argv[1] if len(sys.argv) > 1 else "catalog", a)
    print(json.dumps(r, ensure_ascii=False, allow_nan=False, default=str))
    return 0 if r["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
