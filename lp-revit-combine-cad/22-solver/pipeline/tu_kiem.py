"""Tự kiểm bộ lập và chạy kế hoạch: đáp án tính tay trên căn giả định, máy chủ REST giả, phá thử.

    python -X utf8 tu_kiem.py            chạy mọi ca, rồi phá thử từng cách; mã 0 khi mọi ca đạt và mọi cách phá bị bắt
    python -X utf8 tu_kiem.py --nhanh    chỉ chạy ca
"""
import contextlib
import io
import json
import math
import multiprocessing
import os
import re
import shutil
import sys
import tempfile
import threading
import types
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.dont_write_bytecode = True
GOC = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, GOC)
import mau_thu  # noqa: E402

TEP = ("luat", "mang", "cao_do", "kiem", "lap_ke_hoach", "lap_tang", "chay_ke_hoach", "ve_ke_hoach")


def nap(pha=None):
    """Nạp lại toàn bộ mô-đun, thay một chuỗi trong một tệp nếu có `pha` = (tệp, cũ, mới)."""
    ra = {}
    for t in TEP:
        with open(os.path.join(GOC, t + ".py"), encoding="utf-8") as f:
            ma = f.read()
        if pha and pha[0] == t:
            if ma.count(pha[1]) != 1:
                raise RuntimeError("chuỗi phá thử không còn đúng một chỗ trong %s.py: %r" % (t, pha[1]))
            ma = ma.replace(pha[1], pha[2])
        m = types.ModuleType(t)
        m.__file__ = os.path.join(GOC, t + ".py")
        sys.modules[t] = m
        exec(compile(ma, m.__file__, "exec"), m.__dict__)
        ra[t] = m
    return types.SimpleNamespace(**ra)


class MayRieng(ThreadingHTTPServer):
    allow_reuse_address = False      # Windows: để True thì hai tiến trình thử có thể nhận cùng một cổng và trả lời thay nhau


# ── Revit giả sau cổng REST ─────────────────────────────────────────────────────────────
class MayChu:
    def __init__(self, ten="UAT_CAN_GIA_DINH", cho_ghi=True, workshared=False, http=True):
        self.ten, self.cho_ghi, self.workshared = ten, cho_ghi, workshared
        self.ong, self.goi, self.hong, self.dut, self.so, self.noi_doi = {}, [], {}, set(), 5000, False
        self.may, self.base = None, "http://trong-tien-trinh"
        if not http:
            return
        ngoai = self

        class X(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def tra(self, ma, d):
                b = json.dumps(d).encode()
                self.send_response(ma)
                self.send_header("Content-Length", str(len(b)))
                self.end_headers()
                self.wfile.write(b)

            def do_GET(self):
                self.tra(200, {"ok": True, "allow_write": ngoai.cho_ghi})

            def do_POST(self):
                _, _, mod, op = self.path.split("/")
                ts = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                r = ngoai.xu_ly(mod, op, ts)
                if r is None:
                    self.connection.close()
                    return
                self.tra(403 if (r.get("error") or {}).get("code") == "write_disabled" else 200, r)
        self.may = MayRieng(("127.0.0.1", 0), X)
        threading.Thread(target=self.may.serve_forever, args=(0.02,), daemon=True).start()
        self.base = "http://127.0.0.1:%d" % self.may.server_port

    def tat(self):
        if self.may:
            self.may.shutdown()
            self.may.server_close()

    # cửa gọi thẳng, cùng giao diện với RestTransport
    def call(self, mod, op, ts, allow_write=False):
        r = self.xu_ly(mod, op, json.loads(json.dumps(ts)))
        return {"ok": False, "error": {"code": "transport", "message": "đứt kết nối"}} if r is None else json.loads(json.dumps(r))

    def server_allows_write(self):
        return self.cho_ghi

    def moi(self):
        self.so += 1
        return self.so

    def dat_ong(self, he, a, b):
        i = self.moi()
        self.ong[i] = {"id": i, "ok": True, "system_abbrev": he, "orientation": "vertical" if math.dist(a[:2], b[:2]) < 1 else "horizontal", "start": dict(zip("xyz", a)), "end": dict(zip("xyz", b))}
        return i

    def cat(self, i, p):
        """Y hoặc tê cắt ống: khúc phía start giữ id, khúc kia là id mới mà lệnh KHÔNG trả về, như Revit."""
        o = self.ong[i]
        a, b = o["start"], o["end"]
        l = math.hypot(b["x"] - a["x"], b["y"] - a["y"])
        t = math.hypot(p[0] - a["x"], p[1] - a["y"]) / l
        q = [p[0], p[1], a["z"] + t * (b["z"] - a["z"])]
        self.dat_ong(o["system_abbrev"], q, [b[k] for k in "xyz"])
        o["end"] = dict(zip("xyz", q))

    def xu_ly(self, mod, op, ts):
        self.goi.append((op, ts))
        ghi = "dry_run" in ts
        if ts.get("expect_document") not in (None, self.ten):
            return {"ok": False, "error": {"code": "wrong_document", "message": "khác tài liệu"}}
        if op in self.hong:
            self.hong[op] -= 1
            if not self.hong[op]:
                del self.hong[op]
            return {"ok": False, "transaction_group": "RolledBack", "error": {"code": "readback_failed", "message": "hỏng theo kịch bản"}}
        if op == "catalog":
            return json.load(open(os.path.join(GOC, "../modules", mod, "catalog.json"), encoding="utf-8"))
        if op == "status":
            return {"ok": True, "document": self.ten, "path": "C:/uat/x.rvt", "paths": ["C:/uat/x.rvt"], "workshared": self.workshared, "view_info": {"id": 77}}
        if op == "pipe_info":
            return dict(self.ong[ts["pipe_id"]]) if ts["pipe_id"] in self.ong else {"ok": False, "error": {"code": "not_pipe", "message": ""}}
        if op == "pipes_list":
            return {"ok": True, "pipes": [o for o in self.ong.values() if o["system_abbrev"] == ts["system_abbrev"] and o["orientation"] == ts["orientation"]]}
        if op == "zone_scan":
            return {"ok": True, "floor_bot_z_min_mm": 3000.0, "floor_top_z_max_mm": 3200.0, "beam_count": 1, "beam_bot_z_min_mm": 2700.0, "beams": [{"id": 1, "bot_z_mm": 2700.0}]}
        if not ghi:
            return {"ok": True, "ms": 2}
        if not self.cho_ghi:
            return {"ok": False, "error": {"code": "write_disabled", "message": "chưa bật ghi"}}
        if not ts["dry_run"] and not ts.get("uat_run"):
            return {"ok": False, "error": {"code": "uat_required", "message": "thiếu uat_run"}}
        if ts["dry_run"]:
            return {"ok": True, "dry_run": True, "committed": False, "created_ids_valid": False, "transaction_group": "RolledBack", "created_ids": [999999]}
        ids = [self.moi(), self.moi()]
        if op in ("wye_drain_connect", "vent_connect"):
            chinh = ts["main_id"] if op == "wye_drain_connect" else ts["pipe_b_id"]
            nhanh = self.ong[ts["branch_id"] if op == "wye_drain_connect" else ts["pipe_a_id"]]
            o = self.ong[chinh]
            self.cat(chinh, [(o["start"]["x"] + o["end"]["x"]) / 2, (o["start"]["y"] + o["end"]["y"]) / 2])
            ids.append(self.dat_ong(nhanh["system_abbrev"], [-9e4, -9e4, 0], [-9e4 + 50, -9e4, 0]))
        if op in self.dut:
            self.dut.discard(op)
            return None
        if self.noi_doi:
            return {"ok": True, "dry_run": False, "transaction_group": "Committed", "created_ids": ids}
        return {"ok": True, "dry_run": False, "committed": True, "created_ids_valid": True, "transaction_group": "Committed", "created_ids": ids}


def bo_ca(M, ra=None, http=True):
    """http=False: phá thử gọi thẳng máy chủ giả, vì mỗi lệnh REST tốn một cổng tạm của Windows và hàng chục lượt là cạn.
    Trả [(mã, nội dung, đạt, chi tiết)]; ghi dần vào `ra` để khi chương trình vỡ vẫn biết ca nào đã hỏng."""
    ra = [] if ra is None else ra

    def ca(ma, chu, dat, ct=""):
        ra.append((ma, chu, bool(dat), str(ct)[:220]))
    L, gan = M.luat, lambda a, b, s=0.06: a is not None and abs(a - b) <= s

    # A. công thức, số lấy từ selftest của module 03
    v = L.cao_do_thong_hoi(3000, [2850, 2700], 56)
    ca("A01", "V02 (D-01): đà 2700 khống chế, đỉnh 2650, tim 2622, đáy 2594", (v["luat"], v["dinh"], v["tim"], v["day"]) == ("V02", 2650, 2622, 2594), v)
    v = L.cao_do_thong_hoi(3000, [], 56)
    ca("A02", "V01 (D-02): không đà, đỉnh 2950, tim 2922", (v["luat"], v["dinh"], v["tim"]) == ("V01", 2950, 2922), v)
    ca("A03", "đà lật (D-03) kẹp về đáy sàn", L.cao_do_thong_hoi(3000, [3100], 56)["dinh"] == 2950)
    v = L.khoang_tran(3000, 2600, 110, 8000)
    ca("A04", "TR-02: tim 2895, 2815, đáy 2760, cần 320", (v["tim_dau_xa"], v["tim_dau_truc"], v["day_dau_truc"], v["can"], v["lot"]) == (2895, 2815, 2760, 320, True), v)
    ca("A05", "TR-03: trần 2700 không lọt", not L.khoang_tran(3000, 2700, 110, 8000)["lot"])
    v = L.tha_hai_loi((0, 0, 1000), (1, 0), 365.6, 91.9, 84.3, 1.0, (17, 65))
    ca("A06", "LV-01…05: lơi 1 hạ 242,7; hai tâm cách 122,9; ống đứng 177,6; ống ngang 67,3", gan(1000 - v["loi_1"][2], 242.7, .3) and gan(v["lech"], 122.9, .2) and gan(v["ong_dung"], 177.6, .3) and gan(v["ong_ngang"], 67.3) and not v["loi"], v)
    ca("A07", "LV-07: tổng hạ 150 không đủ, cần 192,8", gan(L.tha_hai_loi((0, 0, 1000), (1, 0), 150, 92, 450, 1.0, (17, 65))["ha_toi_thieu"], 192.8), "")
    v = L.pheu_do_pheu((0, 0, 950.4), (1855.7, 0), 691.7, 1470, 1.0, 95, 49, 49, 75)
    ca("A08", "PH-10: nhập ở 931,84; được phép 791,5 tới 1416,2", gan(v["z"], 931.84, .01) and gan(v["thap"], 791.5, .01) and gan(v["cao"], 1416.2, .01) and not v["loi"], v)
    B = json.load(open(os.path.join(GOC, "../modules/drainage/config/co-ong-theo-vai.json"), encoding="utf-8"))["pp"]

    def ma_loi(*a):
        try:
            L.tra_co(B, *a)
        except L.LoiLuat as e:
            return e.ma
    ca("A09", "CO-01…06: PP DN50 ra DN65 OD75; uPVC giữ DN50; chưa chọn thì từ chối; VP bằng PP từ chối; DN lạ từ chối",
       L.tra_co(B, "pheu_ve_ong_chinh", "PP") == {"dn": 65, "od": 75, "vat_lieu": "PP"} and L.tra_co(B, "pheu_ve_ong_chinh", "uPVC")["dn"] == 50 and L.tra_co(B, "pheu_ve_ong_chinh", "uPVC")["od"] is None
       and (ma_loi("ong_sp", None), ma_loi("thong_hoi", "PP"), ma_loi("pheu_tam_ve_ong_chinh", "PP", 65)) == ("material_required", "bad_material", "size_not_in_table"))
    cs = open(os.path.join(GOC, "../modules/drainage/DrainageRules.cs"), encoding="utf-8-sig").read()
    hang = {"CeilingBottomClearanceMm": L.HO_TRAN, "SoffitTopClearanceMm": L.HO_TREN, "VentDrainClampMm": L.KEP_VENT, "ShortestPipeSeenMm": L.MIN_ONG, "TrapOutletAboveInletMm": L.BAY_CAO_THEM}
    doc = {k: float((re.search(r"const double %s = ([\d.]+)" % k, cs) or [0, "nan"])[1]) for k in hang}
    ca("A10", "hằng số trùng DrainageRules.cs hiện tại", doc == hang, doc)
    ca("A11", "trần tầng 5: WP là của tầng 6, nước cấp là của tầng 5", L.tang_phuc_vu("WP", 5) == 6 and L.tang_phuc_vu("PW", 5) == 5)

    # B. mạng và cao độ của căn giả định, tính tay
    tl = mau_thu.can()
    ts, cao = mau_thu.THONG_SO, mau_thu.cao_do(tl)
    K = M.lap_ke_hoach.KeHoach(tl, ts, cao)
    kh = K.ra()
    B_ = {b["id"]: b for b in kh["buoc"]}
    m = K.m
    o = {x.ten: x for x in m.ong}
    ca("B01", "ống liền: WP-0 từ CO qua bốn đoạn thẳng hàng; WP-1 đảo đầu đoạn vẫn đúng chiều", o["WP-0"].dau_loai == "thong_tac" and len(o["WP-0"].doan) == 4 and o["WP-1"].diem == [(2600, 3500), (1100, 3500), (600, 3000)], o["WP-1"].diem)
    ca("B02", "bồn tắm về trục 1500 + 707,1 + 3000 = 5207,1", gan(o["WP-1"].doan[0].l((2600, 3500)), 5207.1))
    ca("B03", "lavabo qua phễu: 282,8 + 1300 + 175 + 1025 + 424,3 + 700 = 3907,1", gan(o["WP-3.1"].doan[0].l((3600, 800)), 3907.1))
    g = K.giai
    z = {K._ten_mp(k): v for k, v in g["z0"].items()}
    ca("B04", "WP: thông hơi −80, chênh 155 gồm dư 5 ⇒ −235 ở 2500 mm ⇒ gốc −260", gan(g["z_vp"], -80) and gan(z["trục WP"], -260), z)
    ca("B05", "SP nhường WP: −238,34 − 117,5 − 18 = −373,8", gan(z["trục SP"], -373.84), z)
    ca("B06", "ống lavabo trên phễu treo cao nhất: −50 − 25 − 39,07 = −114,1", gan(z["phễu P1"], -114.07), z)
    ca("B07", "mép hộp y=150: WP 258+50+90/√2+80=451,6; SP 371,84+50+110/√2+80=579,6; VP 190", gan(g["khoang_can"]["WP"], 451.6) and gan(g["khoang_can"]["SP"], 579.6) and gan(g["khoang_can"]["VP"], 190), g["khoang_can"])
    ca("B08", "bẫy P1: 80 + 238,51 + 53,3 + 53,03 = 424,8; P2: 421,4", gan(K.bay["P1"], 424.8) and gan(K.bay["P2"], 421.4), K.bay)
    x = B_["WP-0.ONG"]
    ca("B09", "WP-0: đáy sàn 3000 không đà ⇒ đầu CO 2776, đầu trục (cách trục 200) 2742", x["dau"]["z"] == 2776 and x["cuoi"]["z"] == 2742 and x["cuoi"]["xy"] == [600, 200], (x["dau"], x["cuoi"]))
    ca("B10", "hạ đúng 1 %% trên chiều dài phần dựng 3400", gan(x["dau"]["z"] - x["cuoi"]["z"], 34) and x["chieu_dai_mm"] == 3400)
    ca("B11", "có đà 2700 thì mọi cao độ hạ 300", M.lap_ke_hoach.KeHoach(tl, ts, dict(cao, day_dam_z=[2850, 2700])).ra()["cao_do_giai"]["mat_khong_che_z"] == 2700)
    trong = M.lap_ke_hoach.lap(tl, ts)
    ca("B12", "không có cao độ: mọi z để trống, nêu phải đọc gì, vẫn có số so với mặt khống chế", all(p["z"] is None for b in trong["buoc"] for p in b["diem"]) and {"day_san_tren_z", "day_dam_z", "mat_tren_tran_z"} <= {t["truong"] for t in trong["can_doc_tu_revit"]} and trong["cao_do_giai"]["mat_phang"])
    ca("B13", "chưa đọc đà (null) khác với đã đọc và không có đà ([])", M.lap_ke_hoach.lap(tl, ts, dict(cao, day_dam_z=None))["cao_do_giai"]["mat_khong_che_z"] is None and kh["cao_do_giai"]["luat"] == "V01")
    lv = B_["WP-3.1.THA"]["tham_so"]
    ca("B14", "lavabo: ngang 282,84 − 123,04 = 159,8; tâm lơi 2 ở 3000 − 114,07 + 37,84 = 2923,8", gan(lv["horizontal_mm"], 159.8) and gan(lv["bend2_z_mm"], 2923.8), lv)

    # C. toạ độ Revit: dời khung (−1000, −300), quay +90°, gốc (5000, 7000): (x, y) → (5300 − y, 6000 + x)
    ca("C01", "đầu lavabo (3600, 800) → (4500, 9600)", (lv["x_mm"], lv["y_mm"]) == (4500, 9600), (lv["x_mm"], lv["y_mm"]))
    ca("C02", "hướng chảy (−200, 200) là 135° trên TOP, quay thành 225°", gan(lv["dir_deg"], 225, .01), lv["dir_deg"])
    khong = M.lap_ke_hoach.lap(tl, {k: v for k, v in ts.items() if k != "phep_doi"}, cao)
    kb = {b["id"]: b for b in khong["buoc"]}
    ca("C03", "không có phép dời thì không gửi toạ độ CAD thay toạ độ Revit", kb["WP-3.1.THA"]["tham_so"]["x_mm"] is None and kb["WP-3.1.THA"]["trang_thai"] == "thieu_du_lieu" and "phep_doi" in {t["truong"] for t in kb["WP-3.1.THA"]["thieu"]})

    def tu_choi(tl_, ts_, cao_=None):
        try:
            M.lap_ke_hoach.lap(tl_, ts_, cao_)
        except M.lap_ke_hoach.TuChoi as e:
            return e.ma
    ca("C04", "phép dời có tỉ lệ hoặc lật bị từ chối", tu_choi(tl, dict(ts, phep_doi={"goc_mm": [0, 0], "truc_x": [2, 0], "truc_y": [0, 2]})) == "bad_transform" and tu_choi(tl, dict(ts, phep_doi={"goc_mm": [0, 0], "truc_x": [1, 0], "truc_y": [0, -1]})) == "bad_transform")

    # D. thứ tự và trạng thái
    vt = {b["id"]: b["thu_tu"] for b in kh["buoc"]}
    ca("D01", "mọi bước đứng sau bước nó phụ thuộc", all(vt[p] < b["thu_tu"] for b in kh["buoc"] for p in b["phu_thuoc"]))
    dau = lambda f: min(b["thu_tu"] for b in kh["buoc"] if f(b))
    vai = [dau(lambda b, v=v: b["vai"] == v) for v in ("TRUC", "VP", "WP", "SP")]
    nh = [dau(lambda b, n=n: b["vai"] == "WP" and b["nhom"] == n) for n in ("lavabo", "phễu", "bồn tắm", "trục chính", "CO")]
    dung = [b for b in kh["buoc"] if b["vai"] in ("VP", "WP", "SP")]
    ca("D02", "vai: trục, VP, WP (lavabo, phễu, bồn tắm, trục chính, CO), SP; bồn cầu sau cùng", vai == sorted(vai) and nh == sorted(nh) and dung[-1]["nhom"] == "bồn cầu", (vai, nh, dung[-1]["id"]))
    ca("D03", "lệnh có sẵn đi đúng chi tiết", [B_[k]["lenh"]["id"] for k in ("WP-3.1.THA", "WP-1.NHAP", "WP-0.VAO-TRUC", "WP-0.CO", "VP-0.LEN-TRUC")] == ["03.27", "03.25", "03.21", "03.28", "03.24"])
    ca("D04", "phần chưa có lệnh vẫn có bước và nói thiếu gì", all(B_[k]["trang_thai"] == "chua_co_lenh" and len(B_[k]["thieu_lenh"]) > 30 for k in ("TRUC-WP", "GIA-DO.TRUC", "WP-1.TAM", "SP-0.BON-CAU", "PHEU-P1", "KHAC.PW", "WP-3.1.NOI-THA")))
    ca("D05", "ống tuyến dùng route_build đang mở, nối trục vẫn phụ thuộc trục chưa mở", B_["WP-0.ONG"]["lenh"]["op"] == "drainage.route_build" and B_["WP-0.ONG"]["co_lenh"] and "TRUC-WP" in B_["WP-0.VAO-TRUC"]["bi_chan_boi"] and not kh["dung_duoc"])
    ca("D06", "không lệnh nào thừa tham số hay sai kiểu so với catalog", not any(b.get("loi_tham_so") for b in kh["buoc"]))
    ca("D07", "Y của WP-1: nhánh dừng ở chỗ gãy (1100, 3500), Y tại (600, 3000) như bản vẽ", [p["xy"] for p in B_["WP-1.NHAP"]["diem"]] == [[1100, 3500], [600, 3000]] and B_["WP-1.ONG"]["cuoi"]["xy"] == [1100, 3500])
    b0, b1, m0, m1 = (tuple(p["xy"]) + (p["z"],) for p in (B_["WP-1.ONG"]["dau"], B_["WP-1.ONG"]["cuoi"], B_["WP-0.ONG"]["dau"], B_["WP-0.ONG"]["cuoi"]))
    v = L.y_tam_giac(m0, m1, b0, b1)
    ca("D08", "đưa hai ống đã lập vào công thức của 03.25: Y rơi đúng chỗ bản vẽ, lơi 45° ± 2", not v["loi"] and math.dist(v["y"][:2], (600, 3000)) < 1 and abs(v["goc_co"] - 45) < 2, v)
    r = L.noi_truc((600, 0), m0, m1)
    ca("D09", "đưa WP-0 vào công thức của 03.21: L 200, lệch tâm 0", gan(r["l"], 200) and gan(r["lech_tam"], 0) and not r["loi"], r)
    t = [tuple(p["xy"]) + (p["z"],) for p in B_["VP-0-b.ONG" if "VP-0-b.ONG" in B_ else "VP-0-c.ONG"]["diem"]]
    sp = [tuple(p["xy"]) + (p["z"],) for p in B_["SP-0.ONG"]["diem"]]
    nv = [L.noi_vent(*x, *t) for x in ((m0, m1), (sp[0], sp[-1]))]
    ca("D10", "đưa ống thông hơi vào công thức của 03.26: ít nhất một ống thoát nối được, chênh ≥ 150", any(not n["loi"] and n["ha"] >= 150 and gan(n["kc"], 155) for n in nv), nv)
    ca("D11", "chiều dốc giảm dần về trục ở mọi bước ống thoát", all(p["z"] > q["z"] for b in kh["buoc"] if b["chi_tiet"] == "ong_tuyen" and b["vai"] != "VP" for p, q in zip(b["diem"], b["diem"][1:])))

    # E. phép kiểm bắt đúng lỗi
    muc = lambda d, ma, mc: [k["chu"] for k in d["kiem"] if k["ma"] == ma and k["muc"] == mc]
    ca("E01", "căn đúng: không có lỗi", not [k for k in kh["kiem"] if k["muc"] == "loi"], [k for k in kh["kiem"] if k["muc"] == "loi"])
    ca("E02", "thiếu vật liệu thì từ chối, không tự chọn", tu_choi(tl, {}) == "material_required" and tu_choi(tl, {"vat_lieu": {"WP": "PP"}}) == "material_required")
    ca("E03", "ống chính thiếu CO là lỗi", muc(M.lap_ke_hoach.lap(mau_thu.can(bo_co_wp=1), ts, cao), "K02", "loi"))
    ca("E04", "phễu không về trục là lỗi, gọi đúng tên", any("P9" in c for c in muc(M.lap_ke_hoach.lap(mau_thu.can(mo_coi=1), ts, cao), "K03", "loi")))
    ca("E05", "trùng làn: chỉ PW với WP-0 dài 800, tim–tim 10, PW nhường; ống âm nền không tính", K.trung_lan == [{"giu": "WP-0", "nhuong": "PW DN20", "he": "PW", "tim_tim": 10.0, "dai_mm": 800.0}], K.trung_lan)
    ca("E06", "giao cắt SP–WP chênh 117,5 đúng mức cần; nước lạnh tránh −227 ± 83 so với mặt khống chế", any(g["tren"] == "WP-2" and g["duoi"] == "SP-0" and gan(g["chenh"], 117.5) for g in kh["cao_do_giai"]["giao_cat"]) and gan(K.giao_khac["PW DN20"][0]["tren_toi_thieu"], -144) and gan(K.giao_khac["PW DN20"][0]["duoi_toi_da"], -310), K.giao_khac)
    thap = M.lap_ke_hoach.lap(tl, ts, mau_thu.cao_do(tl, 2540.0))
    ca("E07", "trần 2540: SP cách trần 38 ở mép hộp trục, thiếu 42; WP vẫn đủ", any("SP-0" in c and "thiếu 4" in c for c in muc(thap, "K07", "loi")) and not any(c.startswith("WP-0") for c in muc(thap, "K07", "loi")), muc(thap, "K07", "loi"))
    ca("E08", "trần 2300 đủ cho mọi ống và bẫy", not muc(kh, "K07", "loi") and any("≥ 80" in c for c in muc(kh, "K07", "dat")))
    ca("E09", "bồn cầu cách tường 320 thì cảnh báo", muc(M.lap_ke_hoach.lap(mau_thu.can(cach_tuong=320.0), ts, cao), "K11", "canh_bao"))
    ho = M.lap_ke_hoach.lap(mau_thu.can(nhanh_dau_ho=1), ts, cao)
    ca("E10", "đoạn chưa rõ vai: báo chờ, không gán cỡ, không tính cao độ giả", any("WP-4" in c for c in muc(ho, "K08", "cho")) and ho["cao_do_giai"] is None)
    upvc = M.lap_ke_hoach.lap(tl, dict(ts, vat_lieu={"WP": "uPVC", "SP": "uPVC"}), cao)
    ca("E11", "uPVC: giữ DN thiết kế, chưa có đường kính ngoài thì để trống z", {b["id"]: b for b in upvc["buoc"]}["WP-0.ONG"]["co"] == {"dn": 80, "od": None, "vat_lieu": "uPVC", "dn_thiet_ke": 80, "vai": "ong_chinh_wp", "nguon": "bản vẽ"} and upvc["cao_do_giai"] is None)
    hai = M.lap_ke_hoach.lap(mau_thu.can(cum_2=1), ts, cao)
    ca("E12", "hai cụm trục: nêu điểm phải chốt, khoá mọi lệnh ghi, không tự chọn", [c["ma"] for c in hai["can_nguoi_chot"] if c["chan"]] == ["CUM-TRUC"] and {b["trang_thai"] for b in hai["buoc"] if b["co_lenh"] and b["lenh"]["ghi"]} == {"cho_nguoi_chot"} and {x["cum"]: x["ong_nhan_nuoc_thiet_bi"] for x in hai["can_nguoi_chot"][0]["so_do"]} == {1: 5, 2: 0}, hai["can_nguoi_chot"][:1])
    ca("E13", "chốt cụm 1 thì mở khoá; chốt cụm không có ống thiết bị thì từ chối", not M.lap_ke_hoach.lap(mau_thu.can(cum_2=1), dict(ts, cum_truc=[1]), cao)["can_nguoi_chot"] and tu_choi(mau_thu.can(cum_2=1), dict(ts, cum_truc=[2]), cao) == "cum_truc_khong_co_ong")
    ca("E14", "tầng trên không khai giống tầng này: khoá lệnh ghi", any(c["ma"] == "MAT-BANG-TANG-TREN" and c["chan"] for c in M.lap_ke_hoach.lap(mau_thu.can(khong_dien_hinh=1), ts, cao)["can_nguoi_chot"]))
    ca("E15", "dốc 2 % bị từ chối", tu_choi(tl, dict(ts, doc_phan_tram=2.0)) == "bad_slope")
    ca("E16", "cùng đầu vào ra cùng mã băm", M.lap_ke_hoach.lap(mau_thu.can(), ts, cao)["ma_bam"] == kh["ma_bam"])
    ca("E17", "thiếu chân lơi OD90: bước CO chờ số đo, không ép", "chan_loi" in {t["truong"] for t in {b["id"]: b for b in M.lap_ke_hoach.lap(tl, {k: v for k, v in ts.items() if k != "chan_loi"}, cao)["buoc"]}["WP-0.CO"]["thieu"]})

    # H. nét của căn kề, nguồn cỡ ống, lập cả tầng
    kem = M.lap_ke_hoach.lap(mau_thu.can(ve_kem=1), ts, cao)
    ca("H01", "đoạn có thuoc_can là căn khác thì không vào kế hoạch, nêu tên căn", not any(b["ong"] == "WPk-0" for b in kem["buoc"]) and any("WPk-0" in c and "CAN-KE" in c for c in muc(kem, "K03", "dat")), muc(kem, "K03", "dat"))
    gy = M.lap_ke_hoach.lap(mau_thu.can(goi_y=("WP-0",)), ts, cao)
    x = gy["co_can_xac_nhan"]
    ca("H02", "cỡ gợi ý: liệt kê đủ bốn đoạn WP-0 kèm nguồn, khoá ghi thật nhưng không khoá dry run", [d["ong"] for d in x] == ["WP-0"] * 4 and all(d["dn"] == 80 and "ca thử" in d["nguon"] for d in x) and [c["ma"] for c in gy["can_nguoi_chot"]] == ["CO-ONG"] and gy["can_nguoi_chot"][0]["chan"]
       and {b["id"]: b for b in gy["buoc"]}["WP-3.1.THA"]["trang_thai"] == "san_sang", (x, gy["can_nguoi_chot"]))
    ca("H03", "bước ghi rõ nguồn cỡ: bản vẽ hay gợi ý", {b["id"]: b for b in gy["buoc"]}["WP-0.ONG"]["co"]["nguon"] == "gợi ý" and B_["WP-0.ONG"]["co"]["nguon"] == "bản vẽ")
    ca("H04", "người xác nhận cỡ thì hết chờ", not M.lap_ke_hoach.lap(mau_thu.can(goi_y=("WP-0",)), dict(ts, co_da_xac_nhan=True), cao)["can_nguoi_chot"])
    ke = mau_thu.can()
    ke["key"] = dict(ke["key"], can="CAN-KE")
    for n in ke["nodes"]:
        if "a" in n:
            n["a"] = [v + 0.9 for v in n["a"]]          # vẽ lại lệch dưới 3 mm vẫn là một ống
    ke["nodes"] = [n for n in ke["nodes"] if n["type"] not in ("pheu", "dau_ong", "thiet_bi")]        # căn kề vẽ kèm toàn bộ ống của căn này, không có thiết bị nào
    con = {n["id"] for n in ke["nodes"]}
    for n in ke["nodes"]:
        if n["type"] == "doan_tuyen" and n["ve_dau"]["id"] not in con:
            n["ve_dau"] = None
    ke["edges"] = [e for e in ke["edges"] if e["from"] in con and e["to"] in con]
    tang = M.lap_tang.lap_tang([(tl, ts, cao), (ke, ts, cao)])
    t1, t2 = tang["can"]
    ca("H05", "lập cả tầng: ống vẽ trùng ở hai căn chỉ dựng một lần, ở căn có thiết bị", sum(b["chi_tiet"] == "ong_tuyen" for b in t1["buoc"]) == 9 and not any(b["chi_tiet"] == "ong_tuyen" for b in t2["buoc"]) and tang["trung"]["doan_dung_mot_lan"] == len(m.doan), (tang["trung"], [b["id"] for b in t2["buoc"] if b["chi_tiet"] == "ong_tuyen"]))
    guong = json.loads(json.dumps(mau_thu.can()))                  # căn đối xứng qua hàng trục: ống riêng, trục chung
    guong["key"]["can"] = "CAN-GUONG"
    for n in guong["nodes"]:
        for k in ("xy", "a", "b", "duoi_bay"):
            if n.get(k):
                n[k][1] = -n[k][1]
    t1, t2 = M.lap_tang.lap_tang([(tl, ts, cao), (guong, ts, cao)])["can"]
    ca("H06", "trục dùng chung chỉ dựng ở căn đứng trước; căn sau ghi rõ dựng ở đâu", {b["trang_thai"] for b in t2["buoc"] if b["chi_tiet"] == "truc_riser"} == {"dung_o_can_khac"} and all(b["o_can"] == "CAN-GIA-DINH" for b in t2["buoc"] if b["chi_tiet"] == "truc_riser") and not any(b["trang_thai"] == "dung_o_can_khac" for b in t1["buoc"]), [(b["id"], b["trang_thai"]) for b in t2["buoc"] if b["chi_tiet"] == "truc_riser"])

    # F. bộ chạy với máy chủ giả
    tam = tempfile.mkdtemp()
    may, cuoi = [], []
    try:
        tep = os.path.join(tam, "kh.json")
        nguon = os.path.join(tam, "nguon.json")
        with open(nguon, "w", encoding="utf-8") as f:
            json.dump(tl, f)
        for plan in (kh, hai, khong):
            M.lap_ke_hoach.gan_nguon(plan, M.lap_ke_hoach.bam_nguon([nguon]))
        json.dump(kh, open(tep, "w", encoding="utf-8"), ensure_ascii=False)

        def chay(s, log, *them):
            f = io.StringIO()
            ghim = [] if "--ghi" in them else ["--expect-doc", s.ten, "--expect-path", "C:/uat/x.rvt"]
            with contextlib.redirect_stdout(f):
                ma = M.chay_ke_hoach.main(["--ke-hoach", tep, "--base", s.base, "--log", os.path.join(tam, log), "--timeout", "10"] + ghim + list(them), cua=None if http else s, so_ben=os.path.join(tam, "so-%d" % may.index(s)))
            cuoi[:] = [log, ma, f.getvalue()[-500:]]
            return ma, f.getvalue()

        def moi(**k):
            s = MayChu(http=http, **k)
            may.append(s)
            san = {}
            for b in kh["buoc"]:
                if b["chi_tiet"] == "ong_tuyen":
                    p = [[q["x_mm"], q["y_mm"], q["z_mm"]] for q in b["tham_so"]["points"]]
                    san[b["id"]] = [s.dat_ong(b["vai"], x, y) for x, y in zip(p, p[1:])]
                elif b["id"].startswith("TRUC-"):
                    san[b["id"]] = [s.dat_ong(b["vai"], [0, 0, 0], [0, 0, 9000])]
                elif not b["co_lenh"]:
                    san[b["id"]] = [s.moi()]
            s.tep = os.path.join(tam, "san-%d.json" % len(may))
            json.dump(san, open(s.tep, "w"))
            return s

        def doc(log, kieu):
            p = os.path.join(tam, log, "trang-thai.%s.json" % kieu)
            if not os.path.isfile(p):
                raise AssertionError("lượt %s không để lại trạng thái: mã %s, in ra: %s" % tuple(cuoi))
            with open(p, encoding="utf-8") as f:
                return json.load(f)
        GHI = ["--ghi", "--expect-doc", "UAT_CAN_GIA_DINH", "--expect-path", "C:/uat/x.rvt"]
        ghi_that = lambda s: [op for op, t in s.goi if t.get("dry_run") is False]

        s = moi()
        ma, chu = chay(s, "a")
        tt = doc("a", "dry-run")
        ca("F01", "mặc định dry run: không ghi thật, bước nối thiếu lệnh bị bỏ rõ lý do, mã 3", ma == 3 and not ghi_that(s) and tt["buoc"]["WP-3.1.NOI-THA"]["ket_qua"] == "bo_qua" and "chưa có lệnh" in tt["buoc"]["WP-3.1.NOI-THA"]["ly_do"], (ma, tt["ket"]))
        ca("F02", "dry run vẫn gửi lavabo_drop kèm dry_run=true và ghim tài liệu, view", [(t["dry_run"], t["expect_document"], t["expect_view_id"]) for op, t in s.goi if op == "lavabo_drop"] == [(True, "UAT_CAN_GIA_DINH", 77)])
        ca("F03", "có log từng bước kèm thời gian", sum("ms_khu_hoi" in x for x in open(os.path.join(tam, "a", "nhat-ky.jsonl"), encoding="utf-8")) >= 5 and tt["buoc"]["DOC-01"]["ms_khu_hoi"] >= 0 and tt["ket"]["tong_ms"] >= 0)
        s = moi()
        s.hong["lavabo_drop"] = 1
        ma, _ = chay(s, "b")
        tt = doc("b", "dry-run")
        ca("F04", "bước hỏng thì dừng, bước sau không chạy; mã 1", ma == 1 and tt["ket"]["dung_tai"] == "WP-3.1.THA" and "WP-3.1.ONG" not in tt["buoc"], tt["ket"])
        truoc = len(s.goi)
        ma, _ = chay(s, "b", "--tiep")
        ca("F05", "chạy tiếp: không gửi lại bước đã đạt, gửi lại bước hỏng", ma == 3 and [op for op, _ in s.goi[truoc:]].count("size_lookup") == 0 and [op for op, _ in s.goi[truoc:]].count("lavabo_drop") == 1)
        for i, (k, them, ten) in enumerate(((dict(ten="SITUATION"), ["--ghi", "--expect-doc", "SITUATION", "--expect-path", "C:/uat/x.rvt"], "tên chỉ chứa UAT trong một chữ khác"), (dict(workshared=True), GHI, "workshared"), (dict(cho_ghi=False), GHI, "máy chủ chưa bật ghi"),
                                            ({}, ["--ghi"], "không ghim tài liệu"), ({}, ["--ghi", "--expect-doc", "KHAC", "--expect-path", "C:/uat/x.rvt"], "khác tài liệu"), ({}, GHI[:3], "không ghim đường dẫn"))):
            s = moi(**k)
            ma, _ = chay(s, "c%d" % i, *them, "--id-san", s.tep)
            ca("F06.%d" % (i + 1), "ghi thật bị từ chối trước khi gửi: %s" % ten, ma == 2 and not ghi_that(s), ma)
        s = moi()
        ma, chu = chay(s, "d", *GHI)
        ca("F07", "ghi thật mà còn bước chưa có lệnh và chưa khai id: từ chối, không dựng lẻ tẻ", ma == 2 and not ghi_that(s) and "chưa chạy được" in chu, chu)
        s = moi()
        ma, chu = chay(s, "e", *GHI, "--id-san", s.tep)
        tt = doc("e", "ghi")
        dk = {op for op, t in s.goi if t.get("dry_run") is False}
        ca("F08", "ghi thật trên bản sao UAT: đủ các lệnh nối, mọi bước đạt, mã 0", ma == 0 and dk == {"vent_to_riser", "lavabo_drop", "vent_connect", "wye_drain_connect", "riser_tap", "cleanout_add"} and all(b["ket_qua"] in ("dat", "co_san") for b in tt["buoc"].values()), (ma, chu[-600:]))
        co = next((t["pipe_id"] for op, t in s.goi if op == "cleanout_add"), None)
        ong = s.ong.get(co) or {}
        q = {k: v for k, v in ong.items()}
        ca("F09", "ống chính đã bị Y cắt khúc: CO vẫn tìm đúng khúc đầu cao (y TOP 3600 → x Revit 1700)", ong and min(ong["start"]["x"], ong["end"]["x"]) == 1700.0 and ong["system_abbrev"] in ("WP",), q)
        s = moi()
        s.dut.add("riser_tap")
        ma, _ = chay(s, "f", *GHI, "--id-san", s.tep)
        tt = doc("f", "ghi")
        n = ghi_that(s).count("riser_tap")
        ma2, chu2 = chay(s, "f", *GHI, "--id-san", s.tep, "--tiep")
        ca("F10", "đứt kết nối giữa lệnh ghi: ghi 'không rõ', chạy tiếp bị từ chối cho tới khi người kiểm xác nhận", ma == 1 and tt["buoc"]["WP-0.VAO-TRUC"]["ket_qua"] == "khong_ro" and ma2 == 2 and ghi_that(s).count("riser_tap") == n == 1, (ma, ma2, chu2))
        ma3, chu3 = chay(s, "f", *GHI, "--id-san", s.tep, "--tiep", "--xac-nhan", "WP-0.VAO-TRUC=%d" % s.moi())
        ca("F11", "khai id đã dựng rồi chạy tiếp tới hết, không gửi lại bước đó", ma3 == 0 and sum(op == "riser_tap" and t["riser_id"] == json.load(open(s.tep))["TRUC-WP"][0] for op, t in s.goi if t.get("dry_run") is False) == 1, (ma3, chu3[-400:]))
        ma4, _ = chay(s, "f", *GHI, "--id-san", s.tep)
        ca("F12", "đã có lượt ghi trước thì không chạy lại từ đầu", ma4 == 2)
        sua = json.loads(json.dumps(kh))
        sua["buoc"][0]["viec"] = "sửa tay"
        json.dump(sua, open(tep, "w", encoding="utf-8"), ensure_ascii=False)
        s = moi()
        ca("F13", "kế hoạch bị sửa tay thì từ chối", chay(s, "g")[0] == 2 and not s.goi)
        json.dump(hai, open(tep, "w", encoding="utf-8"), ensure_ascii=False)
        ma, chu = chay(s, "h", *GHI, "--id-san", s.tep)
        ca("F14", "còn điểm chờ người chốt thì không ghi, nêu đúng điểm", ma == 2 and not ghi_that(s) and "CUM-TRUC" in chu, chu)
        json.dump(kh, open(tep, "w", encoding="utf-8"), ensure_ascii=False)
        cd_ = os.path.join(tam, "cd.json")
        chay(s, "i", "--ghi-cao-do", cd_)
        d = json.load(open(cd_, encoding="utf-8")) if os.path.isfile(cd_) else {}
        ca("F15", "lấy cao độ từ lượt đọc rồi lập lại: đà 2700, trần vẫn để trống", d.get("day_san_tren_z") == 3000 and d.get("day_dam_z") == [2700] and d.get("mat_tren_tran_z", 0) is None and M.lap_ke_hoach.lap(tl, ts, d)["cao_do_giai"]["luat"] == "V02", d)
        s = moi()
        s.noi_doi = True
        ma, _ = chay(s, "k", *GHI, "--id-san", s.tep)
        ca("F16", "lệnh ghi báo ok mà không xác nhận đã ghi: không coi là đạt, dừng", ma == 1 and "khong_ro" in {b["ket_qua"] for b in doc("k", "ghi")["buoc"].values()})
        s = moi()
        ma, _ = chay(s, "m", *GHI, "--id-san", s.tep, "--chi", "WP-3.1.THA")
        ca("F17", "--chi chỉ gửi đúng bước được chọn", ma == 0 and ghi_that(s) == ["lavabo_drop"], ghi_that(s))
        json.dump(khong, open(tep, "w", encoding="utf-8"), ensure_ascii=False)
        s = moi()
        chay(s, "n")
        x = doc("n", "dry-run")["buoc"]["DOC-03"]
        ca("F18", "bước còn thiếu dữ liệu thì không gửi lệnh, ghi rõ thiếu gì", not {"zone_scan", "lavabo_drop"} & {op for op, _ in s.goi} and x["ket_qua"] == "bo_qua" and "phep_doi" in x["ly_do"], x)
        r = M.chay_ke_hoach.BoChay(kh, s, os.path.join(tam, "unknown"), so_ben=os.path.join(tam, "unknown-so"))
        json.dump(dict(r.tt, buoc={"WP-0.ONG": {"ket_qua": "khong_ro"}}), open(r.tep, "w", encoding="utf-8"))
        try:
            r.mo_lai({})
            bi_chan = False
        except M.chay_ke_hoach.TuChoi:
            bi_chan = True
        ca("F19", "đọc lượt dở từ chối bước không rõ trước khi mở cổng tài liệu", bi_chan)
    finally:
        for s in may:
            s.tat()
        shutil.rmtree(tam, ignore_errors=True)

    # G. trang xem
    mau = {"WP": "#4C2626", "SP": "#FF7F00", "VP": "#FFBF00", "RP": "#8000FF"}
    h = M.ve_ke_hoach.trang(kh, tl, mau)
    goc = sorted({float(x) % 360 for x in re.findall(r'class="doc"[^>]*rotate\((-?[\d.]+)\)', h)})
    ca("G01", "mũi tên theo chiều chảy trên giấy: phải 0, xiên xuống 45 và 135, xuống 90, trái 180, lavabo xiên lên 225; không có 270", goc == [0, 45, 90, 135, 180, 225], goc)
    ca("G02", "nền trắng, không khối giao diện tối, đủ số thứ tự các bước có toạ độ", "background:#fff" in h and "prefers-color-scheme" not in h and h.count('class="so"') == sum(bool(b["diem"]) for b in kh["buoc"]))
    ca("G03", "màu hệ lấy từ bảng truyền vào", all(c in h for c in mau.values()))
    ca("G04", "bảng thiếu có đủ 22 chi tiết, 9 ống tuyến và nối đầu thiết bị", len(kh["bang_thieu"]) == 22 and next(t for t in kh["bang_thieu"] if t["chi_tiet"] == "ong_tuyen")["so_trong_can"] == 9 and next(t for t in kh["bang_thieu"] if t["chi_tiet"] == "noi_dau_thiet_bi")["so_trong_can"] > 0, [(t["chi_tiet"], t["so_trong_can"]) for t in kh["bang_thieu"]])
    return ra


PHA = [          # (tệp, chuỗi cũ, chuỗi mới): mỗi dòng là một lỗi thật có thể xảy ra
    ("luat", 'HO_TRAN = 80.0', 'HO_TRAN = 70.0'),
    ("luat", '"tim": dinh - od / 2', '"tim": dinh - od'),
    ("luat", 'if he in ("WP", "SP", "VP") else tang_tran', 'if he == "SP" else tang_tran'),
    ("luat", 'if not luon_upvc and not vl:', 'if False:'),
    ("luat", 'chieu = 1 if m1[2] < m0[2] else -1', 'chieu = -1 if m1[2] < m0[2] else 1'),
    ("mang", 'dao = n.get("huong_chay") == "b_toi_a"', 'dao = False'),
    ("mang", 'math.dist(d.b, f["xy"]) + math.dist(f["xy"], ra.a) + ra.dai + c', 'ra.dai + c'),
    ("mang", 'u) > 0.99]', 'u) > 0.5]'),
    ("cao_do", 'z_vp - luat.NGUONG_VENT - DU_VENT - s * d.l', 'z_vp - s * d.l'),
    ("cao_do", 't[mp] = min(t[mp], zy - g["can"] - s * px)', 'pass'),
    ("cao_do", 'thap[mp] = max(thap.get(mp, -1e9), zy + g["can"] - s * px)', 'pass'),
    ("cao_do", 'else z0[m.mat_phang(d)] + s * d.l(cat(d, p))', 'else z0[m.mat_phang(d)] - s * d.l(cat(d, p))'),
    ("lap_ke_hoach", 'or x[0] * y[1] - x[1] * y[0] < 0', ''),
    ("lap_ke_hoach", '(p[0] - doi[0]) * x[0] + (p[1] - doi[1]) * y[0]', 'p[0] * x[0] + p[1] * y[0]'),
    ("lap_ke_hoach", 'if self.doi else [None, None]', 'if self.doi else [round(v, 1) for v in p]'),
    ("lap_ke_hoach", 'elif chan and b["lenh"]["ghi"]:', 'elif False:'),
    ("lap_ke_hoach", 'elif not b["co_lenh"]:', 'elif False:'),
    ("lap_ke_hoach", 'if san is not None and da is not None:', 'if san is not None:\n            da = da or []'),
    ("lap_ke_hoach", 'p[-1] = (t[0] - v[0] * self.l_truc, t[1] - v[1] * self.l_truc)', 'p[-1] = tuple(t)'),
    ("lap_ke_hoach", 'self._vp(theo("VP"))\n        self._wp(theo("WP"))', 'self._wp(theo("WP"))\n        self._vp(theo("VP"))'),
    ("lap_ke_hoach", 'if chon and not any(co_nguon.get(k) for k in chon):', 'if False:'),
    ("kiem", '("loi", "ống chính %s không có CO', '("dat", "ống chính %s không có CO'),
    ("kiem", 'elif n.get("cua") != "chua_ro":', 'elif False:'),
    ("kiem", ' and not t["am_nen"]', ''),
    ("kiem", 'elif r and r[0] < (x[4] + y[4]) / 2:', 'elif r and r[0] < 0:'),
    ("kiem", 'if ho < luat.HO_TRAN - 1e-6 and', 'if False and'),
    ("kiem", 'if lech <= 10 else', 'if lech <= 100 else'),
    ("kiem", '"tren_toi_thieu": round(z + x', '"tren_toi_thieu": round(z - x'),
    ("chay_ke_hoach", 'ts["dry_run"] = not self.ghi', 'ts["dry_run"] = False'),
    ("chay_ke_hoach", 'if not DAU_UAT.search(ten):', 'if "UAT" not in ten:'),
    ("chay_ke_hoach", 'if st.get("workshared") is not False:', 'if False:'),
    ("chay_ke_hoach", 'if self.cua.server_allows_write() is not True:', 'if False:'),
    ("chay_ke_hoach", 'if kq["ket_qua"] in ("loi", "khong_ro"):', 'if False:'),
    ("chay_ke_hoach", 'if cu and cu["ket_qua"] in XONG:', 'if False:'),
    ("chay_ke_hoach", 'if b["ket_qua"] in ("dang_ghi", "khong_ro"):', 'if False:'),
    ("chay_ke_hoach", 'or bam(self.kh) != self.kh.get("ma_bam")', ''),
    ("chay_ke_hoach", ' or self._tim_quanh(t)', ''),
    ("chay_ke_hoach", 'if loi or chot:', 'if loi:'),
    ("chay_ke_hoach", '            if ket:\n', '            if False:\n'),
    ("chay_ke_hoach", 'if b["thieu"]:', 'if False:'),
    ("chay_ke_hoach", 'if r.get("committed") is not True or', 'if False and'),
    ("lap_ke_hoach", 'if self.chu.get(d.id) not in (None, self.ten):', 'if False:'),
    ("lap_ke_hoach", 'if xac is not True and d.id not in (xac or []) and', 'if False and'),
    ("lap_tang", 'da.append((n, ma))', 'pass'),
    ("ve_ke_hoach", '-math.degrees(math.atan2(u[1], u[0]))', '180 - math.degrees(math.atan2(u[1], u[0]))'),
]


def mot_pha(p):
    M, ra = nap(p), []                       # chuỗi phá không còn khớp mã thì nap() ném lỗi ra ngoài: phải sửa bảng PHA
    try:
        bo_ca(M, ra, http=False)
        vo = []
    except Exception as e:
        vo = ["rồi vỡ: %s %s" % (type(e).__name__, str(e)[:330] if p is None else "")]
    return [k[0] for k in ra if not k[2]] + vo


def main():
    M = nap()
    kq = bo_ca(M)
    for ma, chu, dat, ct in kq:
        print("  %s %-6s %s%s" % ("ĐẠT " if dat else "HỎNG", ma, chu, "" if dat else "\n         " + ct))
    hong = [k for k in kq if not k[2]]
    print("CA: %d/%d đạt" % (len(kq) - len(hong), len(kq)))
    if hong or "--nhanh" in sys.argv:
        return 1 if hong else 0
    lot = 0
    with multiprocessing.Pool(min(6, os.cpu_count() or 2)) as bo:
        kq = bo.map(mot_pha, [None] * 12 + PHA, chunksize=1)
    nhieu, kq = [k for k in kq[:12] if k], kq[12:]
    print("ĐỐI CHỨNG: 12 lượt song song không phá gì, %d lượt có ca hỏng %s" % (len(nhieu), nhieu[:3] or ""))
    for i, (p, bat) in enumerate(zip(PHA, kq), 1):
        lot += not bat
        print("  %s phá %02d %s: %s → %s" % ("BẮT " if bat else "LỌT ", i, p[0], p[1].strip().split("\n")[0][:60], ", ".join(bat[:5]) or "không ca nào hỏng"))
    print("PHÁ THỬ: bắt %d/%d" % (len(PHA) - lot, len(PHA)))
    return 1 if lot or nhieu else 0


if __name__ == "__main__":
    sys.exit(main())
