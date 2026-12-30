"""Lập kế hoạch dựng cả căn từ JSON đọc CAD. Chạy offline, không cần Revit.

    python -X utf8 lap_ke_hoach.py --can can.json --thong-so thong-so.json [--cao-do cao-do.json] [--can-ke canh.json] --ra ke-hoach.json
Mã thoát: 0 lập xong · 2 bị từ chối (thiếu vật liệu, tệp sai). Xem README.md.
"""
import argparse
import hashlib
import json
import math
import os
import sys

import cao_do as cd
import kiem
import luat
from mang import Mang, cham, doc_tep, goc, huong

GOC = os.path.dirname(os.path.abspath(__file__))
TU_LENH = {"drainage": "../modules/drainage/catalog.json", "acmv": "../modules/acmv/catalog.json",
           "fp": "../modules/fp/catalog.json", "spacing": "../modules/spacing/catalog.json", "selection": "../catalog.json"}
def cung_cho(x, y, no=3.0):
    """Hai đoạn ống, hoặc hai trục, cùng hệ và nằm cùng chỗ (lệch dưới 3 mm), không kể chiều vẽ."""
    if x["he"] != y["he"]:
        return False
    if "xy" in x:
        return math.dist(x["xy"], y["xy"]) < no
    return any(math.dist(x["a"], p) < no and math.dist(x["b"], q) < no for p, q in ((y["a"], y["b"]), (y["b"], y["a"])))


TEN_TB = {"bon_cau": "bồn cầu", "lavabo": "lavabo", "bon_tam": "bồn tắm", "may_giat": "máy giặt", "sen": "sen", "chua_ro": "đầu ống chưa rõ", "ho": "đầu hở"}
DU = 5.0        # dư khi chừa đầu ống thông hơi, để làm tròn không rơi dưới ngưỡng 150 của 03.26
DOC_XY = "10.10 revit_link xác định link. Lấy phản hồi 10.12 link_check đã khớp nét và lưới trục vào link_check. Giữ riêng phep_doi cho phép dời thô của khung THOAT."
DOC_TRAN = "10.11 ceiling_levels đo mặt trên trần theo từng vùng trong Revit"


class TuChoi(Exception):
    def __init__(self, ma, chu, hoi=None):
        super().__init__(chu)
        self.ma, self.hoi = ma, hoi


def _so(v):
    return type(v) in (int, float) and math.isfinite(v)


def _xy(v, axis=False):
    if (not isinstance(v, (list, tuple)) or len(v) not in (2, 3) or not all(_so(n) for n in v)
            or (axis and len(v) == 3 and abs(v[2]) >= 1e-6)):
        raise TuChoi("bad_transform", "toạ độ không hợp lệ hoặc trục không nằm ngang")
    return v[:2]


def _truc(t):
    if not isinstance(t, dict):
        raise TuChoi("bad_transform", "thiếu phép đổi toạ độ")
    x, y = _xy(t.get("truc_x"), True), _xy(t.get("truc_y"), True)
    if (abs(math.hypot(*x) - 1) > 1e-6 or abs(math.hypot(*y) - 1) > 1e-6
            or abs(cham(x, y)) > 1e-6 or x[0] * y[1] - x[1] * y[0] < 0):
        raise TuChoi("bad_transform", "phép dời của bản link phải là quay và dời, không tỉ lệ, không lật")
    return _xy(t.get("goc_mm")), x, y


def nguon_cad(tl):
    """Ghim cả DWG và nền Xref khi đối chiếu với kho của 10.04."""
    files = []
    for n in tl.get("nodes") or []:
        if not isinstance(n, dict) or n.get("type") != "tep_nguon":
            continue
        digest = n.get("sha256")
        if not isinstance(digest, str) or len(digest) != 64 or any(c not in "0123456789abcdef" for c in digest.lower()):
            raise TuChoi("bad_source", "thiếu SHA-256 của tệp nguồn CAD")
        files.append([str(n.get("vai")), str(n.get("ten")), digest.lower()])
    if not tl.get("khoa_doc") or sum(f[0] == "ban-ve" for f in files) != 1:
        raise TuChoi("bad_source", "thiếu khóa đọc hoặc bản vẽ nguồn duy nhất")
    return sorted(files)


def kiem_link(r, can):
    """10.12 tự so nét và lưới. Chỉ nhận kết quả của đúng căn với sai số UAT tối đa 1 mm."""
    if (not isinstance(r, dict) or r.get("ok") is not True or r.get("id") != "10.12"
            or r.get("khop") is not True or r.get("can") != can
            or not _so(r.get("lech_lon_nhat_mm")) or not 0 <= r["lech_lon_nhat_mm"] <= 1
            or type(r.get("so_diem")) is not int or r["so_diem"] < 2):
        raise TuChoi("bad_transform", "10.12 chưa xác nhận đúng căn, số điểm hoặc dung sai 1 mm")
    link, frame = r.get("link"), r.get("khung_trung_model")
    if (not isinstance(link, dict) or link.get("dung_duoc") is not True or not link.get("path")
            or not isinstance(frame, dict) or not frame.get("id") or not frame.get("bo_mon")
            or not r.get("document") or any(type(i) is not int or i <= 0 for i in (link.get("id"), r.get("view_id")))):
        raise TuChoi("bad_transform", "10.12 thiếu tài liệu, view, link hoặc khung hợp lệ")
    # CadReaderMap.Solve đã trừ độ dời khung khi lập TOP. Đối chiếu rồi dùng trực tiếp.
    o, x, y = _truc(r.get("top_ra_revit"))
    g, u, v = _truc(link.get("transform"))
    dx, dy = _xy(frame.get("doi"))
    calculated = [g[i] - dx * u[i] - dy * v[i] for i in range(2)]
    if math.dist(o, calculated) > 1 or math.dist(x, u) > 1e-6 or math.dist(y, v) > 1e-6:
        raise TuChoi("bad_transform", "10.12 không nhất quán giữa TOP, phép dời link và khung")
    return o, x, y


def doc_lenh():
    ra = {}
    for mod, tep in TU_LENH.items():
        with open(os.path.join(GOC, tep), encoding="utf-8-sig") as f:
            for o in json.load(f)["ops"]:
                ra["%s.%s" % (mod, o["op"])] = o
    return ra


def lenh_mo(o):
    return bool(o) and o.get("opened", True) is not False and not str(o.get("status") or "").startswith(("chưa mở", "chỉ xem trước"))


def vat_lieu(ts):
    vl, thieu = ts.get("vat_lieu") or {}, []
    for he in ("WP", "SP"):
        v = str(vl.get(he) or "").strip().upper()
        if v not in ("PP", "UPVC"):
            thieu.append(he)
    if thieu:
        raise TuChoi("material_required", "chưa chọn vật liệu cho %s: PP hay uPVC. Bộ lập kế hoạch không tự chọn." % ", ".join(thieu),
                     {he: ["PP", "uPVC"] for he in thieu})
    return {he: "PP" if vl[he].upper() == "PP" else "uPVC" for he in ("WP", "SP")}


class KeHoach:
    def __init__(self, tai_lieu, ts, cao=None, can_ke=(), bang=None, chu=None, truc_da_dung=None):
        """chu: {id đoạn: tên căn sở hữu}, truc_da_dung: [(nút trục, căn đã dựng)]; cả hai do lap_tang tính khi lập cho cả tầng."""
        self.ts, self.cao, self.truc_da_dung = ts, cao or {}, truc_da_dung or []
        self.ten = tai_lieu["key"]["can"]
        self.vl = vat_lieu(ts)
        self.lenh = doc_lenh()
        self.chi_tiet = doc_tep(os.path.join(GOC, "chi-tiet-lenh.json"))
        self.bang = bang or doc_tep(os.path.join(GOC, "../modules/drainage/config/co-ong-theo-vai.json"))["pp"]
        self.m = Mang(tai_lieu)
        self.doc = float(ts.get("doc_phan_tram") or luat.DOC)
        if abs(self.doc - luat.DOC) > 0.1:
            raise TuChoi("bad_slope", "dốc %.2f %% sai luật 1 %% ± 0,1" % self.doc)
        self.l_truc = float(ts.get("l_truc_mm") or luat.MIN_L_TRUC)
        self.buoc, self.kiem, self.chot = [], [], [dict(c) for c in ts.get("cho_chot") or []]
        self.chu = {i: v for i, v in ((d, self.m.nut[d].get("thuoc_can")) for d in self.m.doan) if v and v != self.ten}
        self.chu.update({i: v for i, v in (chu or {}).items() if i in self.m.doan})
        self._cum(can_ke)
        self._co()
        self._z()
        self._phep_doi()
        self._lap()
        kiem.kiem_het(self)
        self._trang_thai()

    # ── đầu vào ──
    def them_kiem(self, ma, muc, chu, **k):
        self.kiem.append(dict({"ma": ma, "muc": muc, "chu": chu}, **k))

    def _cum(self, can_ke):
        """Cụm trục nào nhận nước thiết bị của căn. Nhiều cụm thì nêu thành điểm phải chốt, không tự chọn."""
        m, self.bo, dai = self.m, set(), {}
        vai_tay = self.ts.get("vai_doan") or {}
        for d in m.doan.values():
            if d.id in vai_tay:
                d.vai = vai_tay[d.id]
        co_nguon, bo_ke = {}, {}
        for d in m.doan.values():
            if self.chu.get(d.id) not in (None, self.ten):
                self.bo.add(d.id)
                bo_ke.setdefault(self.chu[d.id], []).append(d)
        for ten, ds in sorted(bo_ke.items()):
            self.them_kiem("K03", "dat", "không dựng %s (%.0f mm): ống của căn %s vẽ kèm" % (", ".join(sorted({d.ong.ten for d in ds})), sum(d.dai for d in ds), ten), doan=[d.id for d in ds])
        for o in m.ong:
            if o.doan[-1].id in self.bo:
                continue
            t = m.truc_cua(o)
            k = t and t["cum"]
            nguon = o.dau_loai in ("pheu", "bon_cau", "lavabo", "bon_tam", "may_giat") or bool(m.thiet_bi_giua(o))
            if k is None:
                self.bo |= {d.id for d in o.doan}
                self.them_kiem("K03", "canh_bao", "ống %s (%.0f mm) không về trục nào của căn: chưa rõ nối về đâu, không đưa vào kế hoạch" % (o.ten, o.dai), doan=[d.id for d in o.doan])
            else:
                dai[k] = dai.get(k, 0) + o.dai
                co_nguon[k] = co_nguon.get(k, 0) + bool(nguon)
        self.cum = sorted({t["cum"] for t in m.truc})
        chon = self.ts.get("cum_truc")
        lay = [k for k in dai if co_nguon[k]] if not chon else list(chon)
        ke = {}
        for ten, tl in can_ke:
            ke[ten] = [n for n in tl["nodes"] if n["type"] == "doan_tuyen" and n.get("bo_mon") == "THOAT"]
        self.trung_ke = {i: ten for i in m.doan for ten, ds in ke.items() if any(cung_cho(m.nut[i], n) for n in ds)}
        for o in m.ong:
            t = m.truc_cua(o)
            if t and t["cum"] not in lay:
                self.bo |= {d.id for d in o.doan}
        if chon and not any(co_nguon.get(k) for k in chon):
            raise TuChoi("cum_truc_khong_co_ong", "không ống thiết bị nào trên bản vẽ về cụm %s; kế hoạch không tự vẽ tuyến mới, cần bản vẽ khác" % chon)
        if len(self.cum) > 1 and not chon:
            trung = sorted({v for k, v in self.trung_ke.items() if k in self.bo})
            tong_bo = [d for d in m.doan.values() if d.id in self.bo]
            self.chot.append({
                "ma": "CUM-TRUC", "chan": True, "khoa_buoc": True,
                "cau_hoi": "Căn có %d cụm trục. Dựng ống của căn này về cụm nào?" % len(self.cum),
                "so_do": [{"cum": k, "truc": [{"he": t["he"], "xy": t["xy"]} for t in m.truc if t["cum"] == k], "ong_mm": round(dai.get(k, 0)),
                           "ong_nhan_nuoc_thiet_bi": co_nguon.get(k, 0)} for k in self.cum],
                "bang_chung": "%d/%d đoạn không đưa vào kế hoạch trùng khít toạ độ với bản vẽ căn %s" % (sum(d.id in self.trung_ke for d in tong_bo), len(tong_bo), ", ".join(trung)) if trung else "chưa so với căn kề",
                "tam_tinh": lay,
                "cach_chot": "điền cum_truc trong tệp thông số, ví dụ %s" % json.dumps(lay)})
        for k in lay:
            for he in ("SP", "VP", "WP", "RP"):
                ds = [t for t in m.truc if t["cum"] == k and t["he"] == he]
                if len(ds) > 1:
                    trong = [t for t in ds if not any(m.truc_cua(o) is t for o in m.ong)]
                    self.chot.append({"ma": "HAI-TRUC-%s" % he, "chan": False, "cau_hoi": "Cụm %d có %d trục %s; trục không có ống nào của căn đổ vào dùng làm gì?" % (k, len(ds), he),
                                      "so_do": [{"xy": t["xy"], "co_ong": t not in trong} for t in ds], "tam_tinh": "chỉ nối vào trục có ống trên bản vẽ",
                                      "cach_chot": "đối chiếu sơ đồ nguyên lý"})
        self.cum_lay = lay
        kh = tai_lieu_khoang(m.tl)
        if not kh.get("thoat_dung_chung"):
            self.chot.append({"ma": "MAT-BANG-TANG-TREN", "chan": True, "khoa_buoc": True, "cau_hoi": "Ống trong trần tầng %s là của tầng trên. Mặt bằng thoát hai tầng có giống nhau không?" % kh.get("tang"),
                              "so_do": [], "cach_chot": "khai tang_dien_hinh trong hồ sơ đọc bản vẽ rồi đọc lại, hoặc đưa bản vẽ tầng trên"})

    def _co(self):
        self.co, da = {}, set()
        for d in self.m.doan.values():
            if d.id in self.bo:
                continue
            try:
                c = luat.tra_co(self.bang, d.vai, self.vl.get(d.he), d.dn) if d.vai else None
            except luat.LoiLuat as e:
                c = None
                self.them_kiem("K08", "loi", "%s: %s" % (d.ong.ten, e), doan=[d.id])
            if c is None and d.vai is None:
                self.them_kiem("K08", "cho", "%s có đoạn %.0f mm chưa rõ vai và cỡ (%s): điền vai_doan" % (d.ong.ten, d.dai, TEN_TB.get(d.ong.dau_loai, d.ong.dau_loai)), doan=[d.id])
            if c and c["od"] is None:
                od = (self.ts.get("od_upvc") or {}).get(str(int(c["dn"])))
                c["od"] = float(od) if od else None
                if od is None and c["dn"] not in da:
                    da.add(c["dn"])
                    self.them_kiem("K08", "cho", "uPVC DN%g chưa có đường kính ngoài: đọc từ PipeType (03.09 options) rồi điền od_upvc" % c["dn"])
            self.co[d.id] = c or {"dn": None, "od": None, "vat_lieu": None}
        self.od = {k: v["od"] for k, v in self.co.items() if v["od"]}
        # nguồn của từng cỡ: nhãn gắn đúng đoạn là đọc được; còn lại là gợi ý, người phải xác nhận trước khi ghi thật
        xac, ds = self.ts.get("co_da_xac_nhan"), [d for d in self.m.doan.values() if d.id not in self.bo]
        self.nguon_co = {d.id: "bản vẽ" if d.dn_nguon == "nhãn" and not self.m.nut[d.id].get("suy") else "gợi ý" if d.dn else "chưa có" for d in ds}
        self.xac_nhan = [{"doan": d.id, "ong": d.ong.ten, "he": d.he, "a": [round(v, 1) for v in d.a], "b": [round(v, 1) for v in d.b], "dn": d.dn, "nguon": d.dn_nguon or "bộ đọc đánh dấu suy ra"}
                         for d in ds if xac is not True and d.id not in (xac or []) and self.nguon_co[d.id] != "bản vẽ"]
        if self.xac_nhan:
            self.chot.append({"ma": "CO-ONG", "chan": True, "cau_hoi": "%d/%d đoạn ống có cỡ do suy ra, không phải đọc trên bản vẽ. Các cỡ này có đúng không?" % (len(self.xac_nhan), len(ds)),
                              "so_do": [{o: ", ".join(sorted({"DN%s" % x["dn"] for x in self.xac_nhan if x["ong"] == o}))} for o in sorted({x["ong"] for x in self.xac_nhan})],
                              "tam_tinh": "dùng cỡ gợi ý", "cach_chot": "xem co_can_xac_nhan rồi điền co_da_xac_nhan: true, hoặc danh sách id đoạn"})

    def _z(self):
        self.giai = cd.giai(self.m, self.od, self.doc, self.bo)
        self.giai_khac = cd.giai(self.m, self.od, self.doc, self.bo, ("SP", "WP"))
        cd.cap_nhat_khoang(self, self.giai)
        cd.cap_nhat_khoang(self, self.giai_khac)
        if "z" in self.giai and "z" in self.giai_khac:
            a, b = (max(list(g["khoang_can"].values()) + list(self.can_bay(g).values())) for g in (self.giai, self.giai_khac))
            if a - b > 20:
                self.chot.append({"ma": "SP-NHUONG-WP", "chan": False, "cau_hoi": "Giả định SP đi dưới WP làm khoang trần sâu hơn. Chọn cách xếp cao độ nào ở căn này?",
                                  "so_do": [{"phuong_an": "SP nhường WP (giả định từ thứ tự dựng, chưa chốt)", "khoang_tran_can": self.giai["khoang_can"], "tai_bay": self.can_bay(self.giai)}, {"phuong_an": "WP nhường SP", "khoang_tran_can": self.giai_khac["khoang_can"], "tai_bay": self.can_bay(self.giai_khac)}],
                                  "tam_tinh": "SP nhường WP", "cach_chot": "chủ dự án chọn theo số đo khoảng trần và giao cắt"})
        san, da = self.cao.get("day_san_tren_z"), self.cao.get("day_dam_z")
        self.c0, self.thieu_z = None, []
        if san is None:
            self.thieu_z.append({"truong": "day_san_tren_z", "doc_tu": "03.06 zone_scan, floor_bot_z_min_mm"})
        if da is None:
            self.thieu_z.append({"truong": "day_dam_z", "doc_tu": "03.06 zone_scan, beams[].bot_z_mm; danh sách rỗng nghĩa là đã đọc và căn không có đà"})
        if san is not None and da is not None:
            v = luat.cao_do_thong_hoi(san, da, self.giai.get("od_vp") or 60.0)
            self.c0, self.luat_v = v["khong_che"], v["luat"]
        if "thieu" in self.giai:
            self.thieu_z.append({"truong": "duong_kinh_ngoai", "doc_tu": "; ".join(self.giai["thieu"])})

    def can_bay(self, g):
        """{phễu có bẫy: khoang trần tối thiểu tới cổng vào của bẫy}; phễu chưa có số đo bẫy thì không có trong bảng."""
        ra = {}
        for o in self.m.ong:
            c = self.co.get(o.doan[0].id) or {}
            if o.doan[0].id not in self.bo and o.dau_loai == "pheu" and o.dau_nut.get("co_bay") and c.get("vat_lieu") == "PP" and c.get("od") == 75:
                ra[o.dau_nut["ma"]] = round(luat.HO_TRAN - luat.cong_vao_bay(g["z"](o.doan[0], o.doan[0].a)), 1)
        return ra

    def _phep_doi(self):
        t = self.ts.get("phep_doi")
        self.doi = None
        if "link_check" in self.ts:
            if t is not None:
                raise TuChoi("bad_transform", "không dùng đồng thời link_check và phep_doi")
            r = self.ts["link_check"]
            origin, x, y = kiem_link(r, self.m.tl["key"])
            frame = r["khung_trung_model"]
            shifts = [e["doi"] for e in self.m.cua("doi_ve_goc") if e["from"] == frame["id"]]
            if (len(shifts) != 1 or self.m.nut[frame["id"]].get("bo_mon") != frame["bo_mon"]
                    or math.dist(_xy(shifts[0]), _xy(frame["doi"])) > 0.1):
                raise TuChoi("bad_transform", "khung 10.12 không trùng bản vẽ đã đọc")
            doi = (0, 0)
        elif t and self.m.doi_khung() is not None:
            origin, x, y = _truc(t)
            doi = _xy(self.m.doi_khung())
        else:
            return
        def sang_revit(p):
            return (origin[0] + (p[0] - doi[0]) * x[0] + (p[1] - doi[1]) * y[0],
                    origin[1] + (p[0] - doi[0]) * x[1] + (p[1] - doi[1]) * y[1])
        self.doi = sang_revit

    # ── toạ độ ──
    def rv(self, p):
        return [round(v, 1) for v in self.doi(p)] if self.doi else [None, None]

    def rv_goc(self, u):
        if not self.doi:
            return None
        a, b = self.doi((0, 0)), self.doi(u)
        return round(math.degrees(math.atan2(b[1] - a[1], b[0] - a[0])) % 360, 3)

    def diem(self, d, p):
        """Điểm có toạ độ TOP, cao hơn đầu trục bao nhiêu, z so với mặt khống chế và z tuyệt đối (null khi chưa đủ số)."""
        ra = {"xy": [round(p[0], 1), round(p[1], 1)], "z": None, "z_so_khong_che": None, "cao_hon_truc": None}
        if d.con is not None and d.he != "VP":
            ra["cao_hon_truc"] = round(d.l(cd.cat(d, p)) * self.doc / 100, 1)
        if "z" in self.giai and d.id not in self.bo:
            z = self.giai["z"](d, p)
            ra["z_so_khong_che"] = round(z, 1)
            if self.c0 is not None:
                ra["z"] = round(self.c0 + z, 1)
        return ra

    def zz(self, d, p):
        return self.diem(d, p)["z"]

    # ── bước ──
    def them(self, ma, chang, vai, nhom, viec, loai=None, op=None, tham_so=None, phu=(), ong=None, diem=None, thieu=(), luat_=(), nguon=(), co=None, doc=None, ghi_chu=(), xem=None):
        ct = self.chi_tiet.get(loai) if loai else None
        op = op or (ct or {}).get("ghi")
        o = self.lenh.get(op) if op else None
        co_lenh = lenh_mo(o)
        thieu = [dict(t) for t in thieu]
        ts = {k: v for k, v in (tham_so or {}).items()}
        if co_lenh:
            for k in [k for k, v in ts.items() if v is None]:
                if not any(k in t.get("tham_so", ()) for t in thieu):
                    thieu.append({"truong": k, "tham_so": [k], "doc_tu": "thông số dự án"})
        b = {"id": ma, "thu_tu": len(self.buoc) + 1, "chang": chang, "vai": vai, "nhom": nhom, "viec": viec, "chi_tiet": loai, "trang_thai": None,
             "lenh": {"op": op, "id": o["id"], "ghi": bool(o.get("write")), "trang_thai_catalog": o.get("status")} if o else None, "co_lenh": co_lenh,
             "xem_truoc": xem or (ct or {}).get("xem_truoc"), "tham_so": ts, "thieu": thieu, "thieu_lenh": None if co_lenh else (ct or {}).get("thieu") or "chưa có lệnh",
             "phu_thuoc": [p for p in phu if p], "ong": ong, "diem": diem or [], "dau": diem[0] if diem else None, "cuoi": diem[-1] if diem else None,
             "co": co, "doc_phan_tram": doc, "chieu_dai_mm": round(sum(math.dist(p["xy"], q["xy"]) for p, q in zip(diem, diem[1:])), 1) if diem and len(diem) > 1 and math.dist(diem[0]["xy"], diem[-1]["xy"]) > 1 else None,
             "luat": list(luat_), "nguon_cad": list(nguon), "ghi_chu": list(ghi_chu)}
        if any(x["id"] == ma for x in self.buoc):
            raise ValueError("trùng id bước %s" % ma)
        self.buoc.append(b)
        return ma

    def nguon(self, *ds):
        ra = []
        for d in ds:
            n = self.m.nut.get(d.id) if hasattr(d, "id") else d
            ra.append({"id": n["id"], "net": n.get("net_ve") or n.get("handle")})
        return ra

    def nhap(self, o):
        """Cách một ống nhập vào ống kia: y_nhanh (lơi + Y 45°), y_thang (đã xiên 45°), khác."""
        p, d, u = o.diem, o.nhap_vao, huong(o.nhap_vao.a, o.nhap_vao.b)
        v = huong(p[-2], p[-1])
        g = goc(v, u)
        if abs(g - 45) <= luat.SAI_GOC:
            if len(p) > 2:
                g0 = goc(huong(p[-3], p[-2]), u)
                if min(abs(g0), abs(g0 - 90)) <= luat.SAI_GOC:
                    return {"kieu": "y_nhanh", "ep": p[-2], "y": p[-1], "goc": g}
            return {"kieu": "y_thang", "ep": p[-1], "y": p[-1], "goc": g}
        return {"kieu": "goc_khac", "ep": p[-1], "y": p[-1], "goc": g}

    def phan_dung(self, o):
        """Các đỉnh của phần ống ngang phải dựng, đã trừ phần do lệnh nối hai đầu tạo ra."""
        p, ghi = list(o.diem), []
        if o.dau_loai == "lavabo":
            p = p[1:]
        if o.dau_loai == "trich":
            t = next((d for k, d, v in self.m.diem_trich() if k is o.dau_nut), None)
            v = huong(p[0], p[1])
            if t is not None:
                cat = cd.giao(p[0], (p[0][0] + v[0] * 1e4, p[0][1] + v[1] * 1e4), t.a, t.b, 100) or tuple(o.dau_nut["xy"])
                k = luat.NGUONG_VENT + DU
                con = math.dist(cat, p[1]) - k
                ghi.append("đầu ống chừa %.0f mm cách tim %s để 03.26 kéo tới" % (k, t.ong.ten))
                p[0] = (cat[0] + v[0] * k, cat[1] + v[1] * k)
                o.con_trich = con
        if o.cuoi_loai == "truc":
            if o.he == "VP":
                trich = {id(k) for k, _, _ in self.m.diem_trich()}
                e = [n for n in self.m.nut.values() if n.get("loai") == "thong_hoi" and id(n) not in trich and (math.dist(n["xy"], p[-2]) < 60 or cd.cach_doan(n["xy"], p[-2], p[-1])[0] < 60)]
                o.dau_len = tuple(e[0]["xy"]) if e else p[-2]
                if not e:
                    ghi.append("bản vẽ không có ký hiệu chỗ ống đi lên; tạm lấy chỗ gãy cuối")
                if math.dist(o.dau_len, p[-2]) < 60:
                    p = p[:-2] + [o.dau_len]
                else:
                    p[-1] = o.dau_len
            else:
                t, v = o.cuoi_nut["xy"], huong(p[-2], p[-1])
                p[-1] = (t[0] - v[0] * self.l_truc, t[1] - v[1] * self.l_truc)
                ghi.append("dừng cách tim trục %.0f mm, phần xiên do 03.21 dựng" % self.l_truc)
        elif o.cuoi_loai == "ong" and o.he != "VP":
            n = self.nhap(o)
            if n["kieu"] == "y_nhanh":
                p = p[:-1]
                ghi.append("đoạn xiên 45° cuối và lơi do 03.25 dựng")
        return p, ghi

    def co_chu(self, o):
        c = [self.co.get(d.id) or {} for d in o.doan]
        k = {(x.get("dn"), x.get("od"), x.get("vat_lieu")) for x in c}
        if len(k) > 1:
            self.them_kiem("K08", "canh_bao", "%s đổi cỡ giữa ống: %s" % (o.ten, sorted("DN%s" % x[0] for x in k)))
        dn, od, vl = max(k, key=lambda x: x[0] or 0)
        return {"dn": dn, "od": od, "vat_lieu": vl, "dn_thiet_ke": o.doan[-1].dn, "vai": o.doan[-1].vai, "nguon": (lambda n: n.pop() if len(n) == 1 else "một phần bản vẽ, còn lại gợi ý")({self.nguon_co[d.id] for d in o.doan})}

    def dai_diem(self, o, p):
        return [self.diem(o.tim(q)[0], q) for q in p]

    def tham_id(self, he):
        return {"system_type_id": (self.ts.get("he_ong") or {}).get(he), "pipe_type_id": (self.ts.get("kieu_ong") or {}).get(he)}

    def id_ong(self, o, p):
        return {"$ong": {"ong": o.ten, "he": o.he, "tai": self.rv(p), "z": self.zz(o.tim(p)[0], p)}}

    def id_truc(self, t):
        cs = (self.ts.get("truc_co_san") or {}).get(t["he"])
        return cs if cs else {"$truc": self.ma_truc(t)}

    def ma_truc(self, t):
        cung = [x for x in self.m.truc if x["he"] == t["he"] and x["cum"] == t["cum"]]
        return "TRUC-%s%s" % (t["he"], "" if len(cung) == 1 else "-%d" % (cung.index(t) + 1))

    def _lap(self):
        m, ts = self.m, self.ts
        ong = [o for o in m.ong if o.doan[-1].id not in self.bo]
        self.ong = ong
        theo = lambda he: [o for o in ong if o.he == he]
        THIEU_XY = {"truong": "phep_doi", "doc_tu": DOC_XY}
        txy = lambda *k: [] if self.doi else [dict(THIEU_XY, tham_so=list(k))]
        tz = lambda *k: [dict(t, tham_so=list(k)) for t in self.thieu_z]
        self.txy, self.tz = txy, tz
        if not ong:
            self.them_kiem("K03", "canh_bao", "không còn ống thoát nào phải dựng ở căn này")
            return

        # ── đọc Revit (W3) ──
        pts = [p for o in ong if o.he != "RP" for d in o.doan for p in (d.a, d.b)]
        b = (min(p[0] for p in pts) - 300, min(p[1] for p in pts) - 300, max(p[0] for p in pts) + 300, max(p[1] for p in pts) + 300)
        q = [self.doi(p) for p in ((b[0], b[1]), (b[2], b[1]), (b[2], b[3]), (b[0], b[3]))] if self.doi else None
        hop = {"x_min_mm": round(min(p[0] for p in q), 0), "y_min_mm": round(min(p[1] for p in q), 0), "x_max_mm": round(max(p[0] for p in q), 0), "y_max_mm": round(max(p[1] for p in q), 0)} if q else dict.fromkeys(("x_min_mm", "y_min_mm", "x_max_mm", "y_max_mm"))
        self.them("DOC-01", "W3", "DOC", "đọc Revit", "Tài liệu đang mở, view, hệ ống, loại ống", op="drainage.status")
        self.them("DOC-02", "W3", "DOC", "đọc Revit", "Danh sách PipingSystemType, PipeType, cỡ ống để điền thông số", op="drainage.options", phu=["DOC-01"])
        self.them("DOC-03", "W3", "DOC", "đọc Revit", "Quét đáy sàn tầng trên và đáy đà thấp nhất trong căn", op="drainage.zone_scan", phu=["DOC-01"], luat_=["V01", "V02"],
                  tham_so=dict(hop, level_id=ts.get("level_quet_id"), step_mm=500, max_points=1000, od_mm=self.giai.get("od_vp") or 60.0), thieu=txy(*hop))
        vung = [n for n in m.tl["nodes"] if n["type"] == "vung_tran" and any(kiem.trong(p, n["hinh"]) for p in self._mau_diem(ong))]
        for i, n in enumerate(vung, 1):
            c = kiem.diem_trong(n["hinh"])
            x, y = self.rv(c)
            self.them("DOC-04.%d" % i, "W3", "DOC", "đọc Revit", "Trần của %s: tham khảo số trần quanh một điểm" % self._ten_phong(n), op="selection.storey_info", phu=["DOC-01"],
                      tham_so={"scope": "point", "x_mm": x, "y_mm": y, "z_mm": ts.get("z_quet_mm")}, thieu=txy("x_mm", "y_mm"), nguon=self.nguon(n),
                      ghi_chu=["chưa rõ số trần trả về là mặt dưới hay mặt trên trần; phải xác nhận trước khi điền mat_tren_tran_z"])
        for vai in sorted({d.vai for d in m.doan.values() if d.id not in self.bo and d.vai}):
            dn = {d.dn for d in m.doan.values() if d.id not in self.bo and d.vai == vai}
            he = luat.HE_CUA_VAI.get(vai)
            for k in sorted(dn, key=lambda v: v or 0):
                self.them("DOC-05.%s%s" % (vai, "" if len(dn) == 1 else ".%s" % k), "W3", "DOC", "cỡ ống", "Cỡ ống vai %s" % vai, op="drainage.size_lookup", phu=["DOC-01"],
                          tham_so={x: y for x, y in {"role": vai, "material": self.vl.get(he) or "uPVC", "design_dn_mm": k}.items() if y is not None})
        for he in ("WP", "SP"):
            xa = [(d, d.con + d.dai) for o in theo(he) for d in o.doan[:1] if d.con is not None]
            if xa:
                d, dai = max(xa, key=lambda t: t[1])
                self.them("DOC-06.%s" % he, "W3", "DOC", "đọc Revit", "Khoang trần cho tuyến %s dài nhất (%s, %.0f mm)" % (he, d.ong.ten, dai), op="drainage.ceiling_zone", phu=["DOC-03"],
                          tham_so={"system_abbrev": he, "ceiling_floor": tai_lieu_khoang(m.tl).get("tang"), "control_z_mm": self.c0, "ceiling_z_mm": kiem.tran_thap(self), "od_mm": self.od.get(d.id), "run_mm": round(dai, 1), "slope_percent": self.doc},
                          thieu=[dict(t, tham_so=["control_z_mm", "od_mm"]) for t in self.thieu_z] + ([] if kiem.tran_thap(self) is not None else [{"truong": "mat_tren_tran_z", "tham_so": ["ceiling_z_mm"], "doc_tu": DOC_TRAN}]))

        # ── trục (W2) ──
        for k in self.cum_lay:
            truc = [t for t in m.truc if t["cum"] == k]
            sp = next((t for t in truc if t["he"] == "SP"), None)
            wp = next((t for t in truc if t["he"] == "WP" and any(m.truc_cua(o) is t for o in m.ong)), None)
            if sp and wp:
                u, od_t, ds, tb = huong(sp["xy"], wp["xy"]), ts.get("od_truc") or {}, [], []
                for t in truc:
                    if t["he"] == "WP" and t is not wp:
                        tb.append("bỏ trục WP thứ hai khỏi phép kiểm hàng: lệnh chỉ nhận một trục mỗi hệ")
                        continue
                    ds.append({"system": t["he"], "od_mm": od_t.get(t["he"]), "material": self.vl.get(t["he"], "uPVC"), "x_mm": round(cham(u, (t["xy"][0] - sp["xy"][0], t["xy"][1] - sp["xy"][1])), 1)})
                ds.sort(key=lambda r: r["x_mm"])
                thu = [r["system"] for r in ds]
                if thu != sorted(thu, key=luat.THU_TU_TRUC.index):
                    self.them_kiem("K12", "canh_bao", "thứ tự trục cụm %d là %s, mẫu là SP, VP, WP, RP" % (k, ", ".join(thu)))
                self.them("DOC-07.%d" % k, "W2", "DOC", "trục riser", "Kiểm hàng trục cụm %d theo tim bản vẽ" % k, op="drainage.riser_layout_preview", tham_so={"risers": ds}, phu=["DOC-01"], nguon=self.nguon(*truc),
                          thieu=[{"truong": "od_truc", "tham_so": ["risers"], "doc_tu": "cỡ trục đứng trên sơ đồ nguyên lý (mặt bằng chỉ có cỡ ống ngang)"}] if any(r["od_mm"] is None for r in ds) else [], ghi_chu=tb)
        self.b_truc = {}
        for t in sorted((t for t in m.truc if t["cum"] in self.cum_lay), key=lambda t: (luat.THU_TU_TRUC.index(t["he"]), t["id"])):
            ma = self.ma_truc(t)
            cs = (ts.get("truc_co_san") or {}).get(t["he"])
            self.b_truc[t["id"]] = ma
            self.them(ma, "W2", "TRUC", "trục riser", "Trục %s tại (%.0f, %.0f)" % (t["he"], *t["xy"]) + (", đã có trong model (%s)" % cs if cs else ""), loai="truc_riser", luat_=["LC04"], nguon=self.nguon(t),
                      diem=[{"xy": t["xy"], "z": None, "z_so_khong_che": None, "cao_hon_truc": 0.0}])
            if cs:
                self.buoc[-1]["da_co_san"] = [cs]
            self.buoc[-1]["o_can"] = next((c for n, c in self.truc_da_dung if cung_cho(n, t)), None)

        self._vp(theo("VP"))
        self._wp(theo("WP"))
        self._sp(theo("SP"))
        self._sau()

    def _mau_diem(self, ong):
        for o in ong:
            for d in o.doan:
                n = max(1, int(d.dai // 100))
                for i in range(n + 1):
                    yield (d.a[0] + (d.b[0] - d.a[0]) * i / n, d.a[1] + (d.b[1] - d.a[1]) * i / n)

    def _ten_phong(self, vung):
        for e in self.m.cua("tran_cua_phong"):
            if e["from"] == vung["id"]:
                return self.m.nut[e["to"]].get("ten") or "phòng chưa đặt tên"
        return "vùng trần"

    def _ong(self, o, chang, nhom, phu=()):
        p, ghi = self.phan_dung(o)
        if len(p) < 2 or math.dist(p[0], p[-1]) < 1:
            return None
        c = self.co_chu(o)
        doc = 0.0 if o.he == "VP" else self.doc
        if o.dau_loai in ("ho", "chua_ro"):
            ghi.append("đầu xa chưa rõ nguồn nước: %s" % TEN_TB[o.dau_loai])
        ghi.append("%d chỗ gãy trên mặt bằng, bằng %s" % (len(p) - 2, "co" if o.he == "VP" else "lơi 45°"))
        points = [dict(zip(("x_mm", "y_mm", "z_mm"), self.rv(q) + [self.zz(o.tim(q)[0], q)])) for q in p]
        thieu = [{"truong": "points[%d].%s" % (i, k), "tham_so": ["points"], "doc_tu": "phép đổi CAD sang Revit" if k != "z_mm" else "cao độ tuyệt đối từ Revit"}
                 for i, q in enumerate(points) for k, v in q.items() if v is None]
        return self.them("%s.ONG" % o.ten, chang, o.he, nhom, "Ống %s từ %s về %s" % (o.ten, self._ten_dau(o), self._ten_cuoi(o)), loai="ong_tuyen", ong=o.ten, diem=self.dai_diem(o, p), co=c, doc=doc,
                         luat_=["V01/V02", "V03"] if o.he == "VP" else ["LR04", "LR07 dốc 1 %", "LC06"], nguon=self.nguon(*o.doan), ghi_chu=ghi, phu=phu,
                         tham_so=dict(self.tham_id(o.he), diameter_mm=c["dn"], slope_percent=doc, level_id=self.ts.get("level_ong_id"),
                                      material=c["vat_lieu"], points=points), thieu=thieu)

    def _ten_dau(self, o):
        n = o.dau_nut or {}
        if o.dau_loai == "pheu":
            return "phễu %s" % n.get("ma")
        return {"thong_tac": "thông tắc CO", "trich": "chỗ trích thông hơi", "te": "tê"}.get(o.dau_loai) or TEN_TB.get(o.dau_loai, o.dau_loai)

    def _ten_cuoi(self, o):
        return "trục %s" % o.he if o.cuoi_loai == "truc" else "phễu %s" % o.cuoi_nut.get("ma") if o.cuoi_loai == "pheu" else o.nhap_vao.ong.ten

    def co_buoc(self, ma):
        return ma if any(b["id"] == ma for b in self.buoc) else None

    def _vp(self, ong):
        chinh = [o for o in ong if o.cuoi_loai == "truc"]
        for o in chinh + [o for o in ong if o not in chinh]:
            self._ong(o, "W4", "ống thông hơi", phu=["DOC-03"])
        nhom_te = {}
        for o in ong:
            if o.cuoi_loai == "ong":
                k = o.nhap_vao.ong
                key = (k.ten, tuple(round(v, 1) for v in o.diem[-1]))
                if key in nhom_te:
                    b = self.tim(nhom_te[key])
                    b["phu_thuoc"] = list(dict.fromkeys(b["phu_thuoc"] + [self.co_buoc(o.ten + ".ONG")]))
                    b["nguon_cad"] += self.nguon(o.doan[-1], o.nhap_vao)
                    b.setdefault("buoc_gop", []).append("%s.TE" % o.ten)
                    b["viec"] += ", %s" % o.ten
                else:
                    nhom_te[key] = self.them("%s.TE" % o.ten, "W4", "VP", "nối thông hơi", "Tê nối %s vào %s" % (o.ten, k.ten), loai="vent_te", ong=o.ten, diem=self.dai_diem(o, [o.diem[-1]]), phu=[self.co_buoc(o.ten + ".ONG"), self.co_buoc(k.ten + ".ONG")],
                                                luat_=["LR06 nhánh VP dùng tê"], nguon=self.nguon(o.doan[-1], o.nhap_vao))
        for o in chinh:
            t, h = o.cuoi_nut, math.dist(o.dau_len, o.cuoi_nut["xy"])
            self.them("%s.LEN-TRUC" % o.ten, "W4", "VP", "nối trục", "%s đi lên, nhập trục VP cách %.0f mm" % (o.ten, h), loai="vent_len_truc", ong=o.ten, phu=[self.co_buoc(o.ten + ".ONG"), self.b_truc.get(t["id"])], luat_=["V04"],
                      diem=self.dai_diem(o, [o.dau_len]) + [{"xy": t["xy"], "z": None, "z_so_khong_che": None, "cao_hon_truc": None}], nguon=self.nguon(o.doan[-1], t),
                      tham_so={"riser_id": self.id_truc(t), "branch_id": self.id_ong(o, self.lui(o, o.dau_len, -1)), "above_level_mm": 1200}, thieu=self.txy("branch_id"))

    def lui(self, o, p, dau, mm=20.0):
        """Điểm nằm trên phần ống dựng, lùi vào trong 20 mm từ đầu (dau=0) hoặc cuối (dau=-1), để tìm đúng ống trong model."""
        q = self.phan_dung(o)[0]
        a, b = (q[0], q[1]) if dau == 0 else (q[-1], q[-2])
        n = math.dist(a, b)
        t = min(mm, n / 2) / n
        return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)

    def _trich(self, he):
        for k, d, v in self.m.diem_trich():
            if d.he != he or d.id in self.bo:
                continue
            q = self.phan_dung(v)[0]
            te = cd.cat(d, k["xy"])
            self.them("%s.TRICH-%s" % (v.ten, d.ong.ten), "W5" if he == "WP" else "W6", "VP", "nối thông hơi", "Tê trên lưng %s, ống đứng lên %s" % (d.ong.ten, v.ten), loai="vent_trich", ong=v.ten,
                      phu=[self.co_buoc(v.ten + ".ONG"), self.co_buoc(d.ong.ten + ".ONG")], luat_=["V06", "V03"], nguon=self.nguon(k, d, v.doan[0]),
                      diem=[self.diem(d, te), dict(self.diem(v.doan[0], te), xy=[round(te[0], 1), round(te[1], 1)])],
                      tham_so={"pipe_a_id": self.id_ong(v, self.lui(v, q[0], 0)), "pipe_b_id": self.id_ong(d.ong, te), "threshold_mm": luat.NGUONG_VENT}, thieu=self.txy("pipe_a_id", "pipe_b_id"))

    def _nhap(self, o, chang, nhom):
        k, n = o.nhap_vao.ong, self.nhap(o)
        if n["kieu"] == "goc_khac":
            self.them_kiem("K13", "loi", "%s nhập %s góc %.1f°, luật chỉ cho Y 45° hoặc 135°" % (o.ten, k.ten, n["goc"]), doan=[o.doan[-1].id])
        loai = "y_nhanh" if n["kieu"] == "y_nhanh" else "y_thang"
        dau = "%s.%s" % (o.ten, "THA" if not self.co_buoc(o.ten + ".ONG") else "ONG")
        d = o.doan[-1]
        self.them("%s.NHAP" % o.ten, chang, o.he, nhom, "%s nhập %s bằng Y 45°" % (o.ten, k.ten), loai=loai, ong=o.ten, phu=[self.co_buoc(dau), self.co_buoc(k.ten + ".ONG"), self.co_buoc(k.ten + ".THA"), self.co_buoc(o.ten + ".NOI-THA")], luat_=["LR05 Y 45°"], nguon=self.nguon(d, o.nhap_vao),
                  diem=self.dai_diem(o, [n["ep"], n["y"]] if n["ep"] != n["y"] else [n["y"]]), co=self.co_chu(o), doc=self.doc,
                  tham_so={"main_id": self.id_ong(k, n["y"]), "branch_id": self.id_ong(o, self.lui(o, n["ep"], -1) if len(self.phan_dung(o)[0]) > 1 else n["ep"])}, thieu=self.txy("main_id", "branch_id"),
                  ghi_chu=[] if loai == "y_nhanh" else ["đoạn cuối đã xiên 45°, trước nó không có chỗ gãy trên mặt bằng"])

    def _nhap_pheu(self, o, chang="W5"):
        f = o.cuoi_nut
        self.them("%s.NHAP" % o.ten, chang, "WP", "phễu", "%s nhập ống đứng của phễu %s, trên bẫy" % (o.ten, f.get("ma")), loai="pheu_nhap_dung", ong=o.ten,
                  phu=[self.co_buoc(o.ten + ".ONG") or self.co_buoc(o.ten + ".THA"), self.co_buoc("PHEU-%s" % f.get("ma"))], diem=self.dai_diem(o, [o.diem[-1]]), co=self.co_chu(o), doc=self.doc,
                  luat_=["nhập phía trên bẫy, chủ dự án chốt nối phễu theo bản thiết kế"], nguon=self.nguon(o.doan[-1], f))

    def _truc(self, o, chang):
        t = o.cuoi_nut
        p = self.phan_dung(o)[0]
        z = self.diem(o.doan[-1], p[-1])
        y = {"xy": t["xy"], "z": None if z["z"] is None else round(z["z"] - self.l_truc, 1), "z_so_khong_che": None if z["z_so_khong_che"] is None else round(z["z_so_khong_che"] - self.l_truc, 1), "cao_hon_truc": None}
        self.them("%s.VAO-TRUC" % o.ten, chang, o.he, "trục chính", "%s nhập trục %s bằng Y 45°, xiên %.0f mm" % (o.ten, o.he, self.l_truc), loai="noi_truc", ong=o.ten, phu=[self.co_buoc(o.ten + ".ONG"), self.b_truc.get(t["id"])], luat_=["LR05 Y 45°", "LC04"],
                  diem=[z, y], co=self.co_chu(o), doc=self.doc, nguon=self.nguon(o.doan[-1], t), tham_so={"riser_id": self.id_truc(t), "branch_id": self.id_ong(o, self.lui(o, p[-1], -1)), "min_l_mm": luat.MIN_L_TRUC, "tee_angle_deg": 45}, thieu=self.txy("branch_id"))

    def _co_thong_tac(self, o, chang):
        c = self.co_chu(o)
        chan = luat.chan_loi(c["od"], c["vat_lieu"], self.ts.get("chan_loi")) if c["od"] else None
        ts = {"pipe_id": self.id_ong(o, self.lui(o, o.diem[0], 0)), "material": c["vat_lieu"]}
        thieu = self.txy("pipe_id")
        if chan:
            ts.update(leg_short_mm=chan[0], leg_long_mm=chan[1])
        else:
            ts["leg_short_mm"] = ts["leg_long_mm"] = None
            thieu.append({"truong": "chan_loi", "tham_so": ["leg_short_mm", "leg_long_mm"], "doc_tu": "đo lơi 45° %s OD%s có sẵn trong model (03.48 sample_measure) rồi điền chan_loi" % (c["vat_lieu"], "%g" % c["od"] if c["od"] else " chưa rõ")})
        if c["vat_lieu"] == "uPVC":
            f = self.ts.get("family_upvc") or {}
            ts.update(elbow_family=f.get("loi"), cap_family=f.get("bit"))
            if not f:
                thieu.append({"truong": "family_upvc", "tham_so": ["elbow_family", "cap_family"], "doc_tu": "chọn từ 03.42 cleanout_preview (elbow_candidates, cap_candidates); uPVC chưa chốt family"})
        self.them("%s.CO" % o.ten, chang, o.he, "CO", "Cửa thông tắc ở đầu cao của %s" % o.ten, loai="thong_tac", ong=o.ten, phu=[self.co_buoc(o.ten + ".ONG")], diem=self.dai_diem(o, [o.diem[0]]), co=c,
                  luat_=["ống chính kết thúc ở CO"], nguon=self.nguon(o.dau_nut, o.doan[0]), tham_so=ts, thieu=thieu)

    def _wp(self, ong):
        lv = [o for o in ong if o.dau_loai == "lavabo"]
        for o in lv:
            n, c = o.dau_nut, self.co_chu(o)
            v = huong(o.diem[0], o.diem[1])
            chan = luat.chan_loi(c["od"], c["vat_lieu"], self.ts.get("chan_loi")) if c["od"] else None
            xien = 92.0
            lech = (xien + sum(chan)) * luat.COS45 if chan else None
            ngang = math.dist(o.diem[0], o.diem[1]) - lech if chan else None
            z_dinh = (self.cao.get("dau_cho") or {}).get(n["id"])
            b2 = (o.diem[0][0] + v[0] * lech, o.diem[0][1] + v[1] * lech) if chan else o.diem[0]
            z2 = self.zz(o.doan[0], b2)
            x, y = self.rv(o.diem[0])
            ts = dict(self.tham_id("WP"), x_mm=x, y_mm=y, top_z_mm=z_dinh, dir_deg=self.rv_goc(v), bend2_z_mm=z2, slant_pipe_mm=xien, horizontal_mm=None if ngang is None else round(ngang, 1), slope_percent=self.doc,
                      level_id=self.ts.get("level_ong_id"), diameter_mm=c["dn"], od_mm=c["od"], material=c["vat_lieu"])
            thieu = self.txy("x_mm", "y_mm", "dir_deg") + self.tz("bend2_z_mm", "od_mm")
            if chan:
                ts.update(leg_short_mm=chan[0], leg_long_mm=chan[1])
            else:
                thieu.append({"truong": "chan_loi", "tham_so": ["horizontal_mm", "leg_short_mm"], "doc_tu": "đo lơi 45° cùng cỡ trong model rồi điền chan_loi"})
            if z_dinh is None:
                thieu.append({"truong": "dau_cho[%s]" % n["id"], "tham_so": ["top_z_mm"], "doc_tu": "cao độ đầu chờ thoát của lavabo trong Revit"})
            if chan and z_dinh is not None and z2 is not None:
                r = luat.tha_hai_loi((0, 0, z_dinh), (1, 0), z_dinh - z2, xien, ngang, self.doc, chan)
                for e in r["loi"]:
                    self.them_kiem("K10", "loi", "%s: %s" % (o.ten, e))
            elif chan and ngang < chan[0] + luat.MIN_ONG:
                self.them_kiem("K10", "loi", "%s: đoạn đầu dài %.0f, hai lơi cần ít nhất %.0f" % (o.ten, math.dist(o.diem[0], o.diem[1]), lech + chan[0] + luat.MIN_ONG))
            self.them("%s.THA" % o.ten, "W5", "WP", "lavabo", "Thả ống từ lavabo xuống %s bằng hai lơi" % o.ten, loai="lavabo_tha", ong=o.ten, phu=["DOC-03"], luat_=["LR04 hai lơi 45°", "LR07 dốc 1 %"], co=c, doc=self.doc, tham_so=ts, thieu=thieu,
                      diem=[dict(self.diem(o.doan[0], o.diem[0]), z=z_dinh, z_so_khong_che=None)] + self.dai_diem(o, [b2, o.diem[1]] if chan else [o.diem[1]]), nguon=self.nguon(n, o.doan[0]))
        for o in lv:
            self._ong(o, "W5", "lavabo", phu=["%s.THA" % o.ten])
            self._noi_dau(o, "W5", "%s.THA" % o.ten)
        for o in lv:
            if o.cuoi_loai == "ong" and o.nhap_vao.ong in lv:
                self._nhap(o, "W5", "lavabo")
        dung = {o.dau_nut["id"] for o in ong if o.dau_loai == "pheu"} | {o.cuoi_nut["id"] for o in ong if o.cuoi_loai == "pheu"}
        for f in sorted((f for f in self.m.pheu if f["id"] in dung), key=lambda f: f["ma"]):
            bay = "có bẫy" if f.get("co_bay") else "không có bẫy trên bản vẽ"
            ra = next((o for o in ong if o.dau_nut is f), None)
            self.them("PHEU-%s" % f["ma"], "W5", "WP", "phễu", "Đặt phễu %s (%s, %s)" % (f["ma"], f.get("kieu"), bay), loai="pheu", nguon=self.nguon(f), co=self.co_chu(ra) if ra else None,
                      diem=[dict(self.diem(ra.doan[0], f["xy"]), xy=f["xy"])] if ra else [{"xy": f["xy"], "z": None, "z_so_khong_che": None, "cao_hon_truc": None}])
        for o in ong:
            if o.dau_loai == "pheu":
                self._ong(o, "W5", "phễu", phu=["PHEU-%s" % o.dau_nut["ma"]])
                self._noi_dau(o, "W5", "PHEU-%s" % o.dau_nut["ma"])
        for o in ong:
            if o.cuoi_loai == "pheu":
                self._nhap_pheu(o)
        for loai, nhom in (("bon_tam", "bồn tắm"), ("may_giat", "máy giặt")):
            for o in ong:
                if o.dau_loai == loai:
                    self.them("%s.%s" % (o.ten, "TAM" if loai == "bon_tam" else "GIAT"), "W5", "WP", nhom, "Chi tiết thoát %s vào %s" % (nhom, o.ten), loai=loai, ong=o.ten, diem=self.dai_diem(o, [o.diem[0]]), co=self.co_chu(o), nguon=self.nguon(o.dau_nut), luat_=["LR04 hai lơi 45°"])
                    self._ong(o, "W5", nhom, phu=[self.buoc[-1]["id"]])
                    self._noi_dau(o, "W5", "%s.%s" % (o.ten, "TAM" if loai == "bon_tam" else "GIAT"))
        self._truc_chinh(ong, "W5", "WP", {o for o in lv if o.cuoi_loai == "ong" and o.nhap_vao.ong in lv})

    def _noi_dau(self, o, chang, dau):
        """Nêu rõ đầu chưa có thao tác nối để bộ chạy không dựng mạng dở."""
        if self.co_buoc(o.ten + ".ONG"):
            p = self.phan_dung(o)[0][0]
            self.them(o.ten + ".NOI-THA", chang, o.he, "nối đầu thiết bị", "Nối %s vào ống ngang %s tại đầu tuyến" % (dau, o.ten),
                      loai="noi_dau_thiet_bi", ong=o.ten, phu=[dau, o.ten + ".ONG"], diem=self.dai_diem(o, [p]),
                      nguon=self.nguon(o.doan[0]), ghi_chu=["Cần đọc hai cổng và dựng phụ kiện đúng góc trước khi coi mạng đã nối."])

    def _truc_chinh(self, ong, chang, he, da_nhap):
        con = [o for o in ong if not self.co_buoc(o.ten + ".ONG") and o.dau_loai not in ("lavabo", "bon_tam", "may_giat", "pheu")]
        for o in sorted(con, key=lambda o: (o.cuoi_loai != "truc", o.dau_loai != "thong_tac", o.ten)):
            self._ong(o, chang, "trục chính" if o.cuoi_loai == "truc" or o.dau_loai in ("thong_tac", "bon_cau") else "nhánh chưa rõ nguồn", phu=["DOC-03"])
        self._trich(he)
        for o in sorted((o for o in ong if o.cuoi_loai == "ong" and o not in da_nhap), key=lambda o: -(o.nhap_vao.con + math.dist(o.diem[-1], o.nhap_vao.b))):
            self._nhap(o, chang, "trục chính")
        for o in ong:
            if o.cuoi_loai == "truc":
                self._truc(o, chang)
        for o in ong:
            if o.dau_loai == "thong_tac":
                self._co_thong_tac(o, chang)

    def _sp(self, ong):
        self._truc_chinh(ong, "W6", "SP", set())
        for o in ong:
            for n in ([o.dau_nut] if o.dau_loai == "bon_cau" else []) + [n for n in self.m.thiet_bi_giua(o) if n.get("cua") == "bon_cau"]:
                giua = n is not o.dau_nut
                self.them("%s.BON-CAU" % o.ten, "W6", "SP", "bồn cầu", "Chi tiết thoát bồn cầu vào %s" % o.ten, loai="bon_cau", ong=o.ten, phu=[self.co_buoc(o.ten + ".ONG")], diem=self.dai_diem(o, [tuple(n["xy"])]), co=self.co_chu(o), nguon=self.nguon(n),
                          luat_=["bồn cầu vẽ sau cùng", "tim cách tường hoàn thiện 300"], ghi_chu=["bồn cầu nằm giữa ống chính, phía sau còn đoạn thông tắc: phải nhập bằng Y ngẩng" if giua else "bồn cầu ở đầu ống"])

    def _sau(self):
        m = self.m
        ong = [b["id"] for b in self.buoc if b["id"].endswith(".ONG")]
        self.them("GIA-DO.TRUC", "SAU", "GIA-DO", "giá đỡ", "Thép U và kẹp cho hàng trục", loai="gia_do_truc", phu=list(self.b_truc.values()))
        self.them("GIA-DO.NGANG", "SAU", "GIA-DO", "giá đỡ", "Giá treo ống ngang trong trần", loai="gia_do_ngang", phu=ong)
        nhom = {}
        for t in tai_lieu_khoang(m.tl).get("tuyen", []):
            if t["bo_mon"] != "THOAT":
                nhom.setdefault(t["he"], []).append(t)
        for he, ds in sorted(nhom.items()):
            loai = "chua_chay" if he in ("SPK", "FP", "HR", "FH") else "ong_gio" if he in ("SA", "RA", "EA", "FA") else "cap_nuoc"
            self.them("KHAC.%s" % he, "SAU", he, self.chi_tiet[loai]["ten"], "Hệ %s: %d tuyến trong khoang trần, dựng sau thoát nước" % (he, len([t for t in ds if not t["am_nen"]])), loai=loai, phu=["DOC-01"], luat_=["LC11 hệ dựng sau nhường thoát nước"],
                      nguon=[{"id": d["id"], "net": None} for t in ds for d in t["tim"]])
        gio = sorted({v["ten"] for v in tai_lieu_khoang(m.tl).get("vat_the", [])})
        if gio:
            self.them("KHAC.ACMV", "SAU", "ACMV", self.chi_tiet["ong_gio"]["ten"], "Ống gió và máy: %s" % ", ".join(gio), loai="ong_gio", phu=["DOC-01"], luat_=["LC11 hệ dựng sau nhường thoát nước"])
        self.them("KIEM-01", "SAU", "KIEM", "kiểm sau dựng", "Lần mạng WP từ trục ngược lên: ống chính, CO, dốc, thiết bị chưa nối", op="drainage.network_tree", phu=[b["id"] for b in self.buoc if b["vai"] == "WP" and b["chang"] == "W5"],
                  tham_so={"start_id": {"$ong": next((self.id_ong(o, self.lui(o, None, -1))["$ong"] for o in self.ong if o.he == "WP" and o.cuoi_loai == "truc"), None)}, "prefix": "WP"}, thieu=self.txy("start_id"))
        self.them("KIEM-02", "SAU", "KIEM", "kiểm sau dựng", "Kiểm luật tuyến: dốc, góc, thông hơi không chui xuống", op="drainage.route_check", phu=ong, tham_so={"pipe_ids": {"$moi_ong": True}, "slope_percent": self.doc})

    def _trang_thai(self):
        chan = any(c.get("khoa_buoc") for c in self.chot)
        thieu_lenh = {}
        for b in self.buoc:
            ref = json.dumps(b["tham_so"])
            if b.get("da_co_san"):
                tt = "da_co_san"
            elif b.get("o_can"):
                tt = "dung_o_can_khac"
            elif not b["co_lenh"]:
                tt = "chua_co_lenh"
            elif chan and b["lenh"]["ghi"]:
                tt = "cho_nguoi_chot"
            elif b["thieu"]:
                tt = "thieu_du_lieu"
            elif '"$' in ref:
                tt = "cho_buoc_truoc"
            else:
                tt = "san_sang"
            b["trang_thai"] = tt
            thieu_lenh[b["id"]] = sorted({x for p in b["phu_thuoc"] for x in ([p] if self.tim(p)["trang_thai"] == "chua_co_lenh" else []) + thieu_lenh[p]})
            b["bi_chan_boi"] = thieu_lenh[b["id"]]
            if b["co_lenh"]:
                b["loi_tham_so"] = kiem.kiem_tham_so(self.lenh[b["lenh"]["op"]], b["tham_so"])
                for e in b["loi_tham_so"]:
                    self.them_kiem("K16", "loi", "%s: %s" % (b["id"], e))

    def tim(self, ma):
        return next(b for b in self.buoc if b["id"] == ma)

    def bang_thieu(self):
        dem = {}
        for b in self.buoc:
            if b["chi_tiet"]:
                dem.setdefault(b["chi_tiet"], []).append(b)
        ra = []
        for k, ct in self.chi_tiet.items():
            if k.startswith("_"):
                continue
            o = self.lenh.get(ct.get("ghi") or "")
            ra.append({"chi_tiet": k, "ten": ct["ten"], "so_trong_can": len(dem.get(k, [])), "lenh_ghi": "%s %s" % (o["id"], ct["ghi"]) if o else None, "mo": lenh_mo(o), "xem_truoc": "%s %s" % (self.lenh[ct["xem_truoc"]]["id"], ct["xem_truoc"]) if ct.get("xem_truoc") else None,
                       "gan_nhat": ct.get("gan_nhat"), "thieu": ct["thieu"]})
        return ra

    def ra(self):
        tt = {}
        for b in self.buoc:
            tt[b["trang_thai"]] = tt.get(b["trang_thai"], 0) + 1
        g = self.giai
        kh = tai_lieu_khoang(self.m.tl)
        loi = [k for k in self.kiem if k["muc"] == "loi"]
        ghi = [b for b in self.buoc if not b["co_lenh"] or b["lenh"]["ghi"]]
        d = {"schema": "lp-revit-combine-cad/ke-hoach-dung", "schema_version": "1.0.0", "can": self.m.tl["key"], "khoa_doc": self.m.tl.get("khoa_doc"),
             "tang": {"tran": kh.get("tang"), "thoat_phuc_vu": luat.tang_phuc_vu("WP", kh["tang"]) if kh.get("tang") is not None else None, "nguon": kh.get("thoat_nguon")},
             "vat_lieu": self.vl, "doc_phan_tram": self.doc, "cum_truc": self.cum_lay, "thong_so": self.ts, "cao_do": self.cao or None,
             "dung_duoc": not loi and not any(k["muc"] == "cho" for k in self.kiem) and not self.chot and all(b["trang_thai"] in ("san_sang", "cho_buoc_truoc", "da_co_san") for b in ghi),
             "tom_tat": {"so_buoc": len(self.buoc), "theo_trang_thai": tt, "loi": len(loi), "canh_bao": sum(k["muc"] == "canh_bao" for k in self.kiem)},
             "can_nguoi_chot": self.chot,
             "can_doc_tu_revit": self.thieu_z + ([{"truong": "mat_tren_tran_z", "doc_tu": DOC_TRAN}] if self.cao.get("mat_tren_tran_z") is None else []) + ([] if self.doi else [{"truong": "phep_doi", "doc_tu": DOC_XY}]),
             "cao_do_giai": None if "thieu" in g else {"mat_khong_che_z": self.c0, "luat": getattr(self, "luat_v", None), "vp_tim_so_khong_che": g["z_vp"],
                                                     "mat_phang": [{"ve": self._ten_mp(k), "z0_so_khong_che": round(v, 1), "vi_sao": g["vi_sao"][k]} for k, v in g["z0"].items()],
                                                     "khoang_tran_can": g["khoang_can"], "chi_tiet_khoang": g.get("chi_tiet_khoang", []), "khoang_day_du": g.get("khoang_day_du", False),
                                                     "sau_nhat": {h: {"ong": v["ong"], "loai": v.get("loai"), "day_so_khong_che": round(v["day"], 1), "xy": [round(c, 1) for c in v["p"]]} for h, v in g["sau_nhat"].items()}, "khoang_can_tai_bay": getattr(self, "bay", None), "giao_cat": g["giao_cat"]},
             "co_can_xac_nhan": self.xac_nhan, "buoc": self.buoc, "kiem": self.kiem, "bang_thieu": self.bang_thieu(),
             "ong": [{"ten": o.ten, "he": o.he, "dau": self._ten_dau(o), "cuoi": self._ten_cuoi(o) if o.cuoi_loai != "ho" else "chưa rõ", "diem": [[round(v, 1) for v in p] for p in o.diem], "co": self.co_chu_im(o), "trong_ke_hoach": o.doan[-1].id not in self.bo, "mat_phang": self.m.mat_phang(o.doan[-1]), "tuyen_doc": sorted({d.tuyen for d in o.doan})} for o in self.m.ong]}
        if "link_check" in self.ts:
            d["nguon_cad"] = nguon_cad(self.m.tl)
        d["ma_bam"] = hashlib.sha256(json.dumps(d, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
        return d

    def _ten_mp(self, k):
        n = self.m.nut[k]
        return "trục %s" % n["he"] if n["type"] == "truc_riser" else "phễu %s" % n["ma"]

    def co_chu_im(self, o):
        c = self.co.get(o.doan[-1].id) or {}
        return {"dn": c.get("dn"), "od": c.get("od"), "vat_lieu": c.get("vat_lieu")}


def tai_lieu_khoang(tl):
    return tl.get("khoang_ho") or {}


def lap(tai_lieu, ts, cao=None, can_ke=(), bang=None, chu=None, truc_da_dung=None):
    return KeHoach(tai_lieu, ts, cao, can_ke, bang, chu, truc_da_dung).ra()


def bam_nguon(ds):
    """Ghim nội dung các tệp đầu vào bằng đường dẫn tuyệt đối và SHA-256."""
    ra = []
    for p in dict.fromkeys(os.path.abspath(p) for p in ds if p):
        with open(p, "rb") as f:
            ra.append({"duong": p, "sha256": hashlib.sha256(f.read()).hexdigest()})
    return ra


def gan_nguon(kh, nguon):
    kh["nguon_tep"] = nguon
    kh["ma_bam"] = hashlib.sha256(json.dumps({k: v for k, v in kh.items() if k != "ma_bam"}, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
    return kh


def main(argv=None):
    a = argparse.ArgumentParser(description="Lập kế hoạch dựng cả căn từ JSON đọc CAD")
    a.add_argument("--can", required=True)
    a.add_argument("--thong-so", required=True)
    a.add_argument("--cao-do")
    a.add_argument("--can-ke", action="append", default=[], help="JSON căn kề, để biết nét nào thuộc căn kề")
    a.add_argument("--ra", required=True)
    a = a.parse_args(argv)
    try:
        tep_nguon = [a.can, a.thong_so, a.cao_do] + a.can_ke
        nguon = bam_nguon(tep_nguon)
        tl = doc_tep(a.can)
        kh = lap(tl, doc_tep(a.thong_so), doc_tep(a.cao_do) if a.cao_do else None, [(os.path.splitext(os.path.basename(p))[0], doc_tep(p)) for p in a.can_ke])
        if nguon != bam_nguon(tep_nguon):
            raise TuChoi("source_changed", "đầu vào đã đổi trong lúc lập kế hoạch, cần lập lại")
        gan_nguon(kh, nguon)
    except TuChoi as e:
        print(json.dumps({"ok": False, "error": {"code": e.ma, "message": str(e), "hoi": e.hoi}}, ensure_ascii=False))
        return 2
    except (OSError, ValueError, KeyError) as e:
        print(json.dumps({"ok": False, "error": {"code": "bad_input", "message": "%s: %s" % (type(e).__name__, e)}}, ensure_ascii=False))
        return 2
    with open(a.ra, "w", encoding="utf-8", newline="\n") as f:
        json.dump(kh, f, ensure_ascii=False, indent=1)
    print(json.dumps({"ok": True, "ra": a.ra, "dung_duoc": kh["dung_duoc"], **kh["tom_tat"], "can_nguoi_chot": [c["ma"] for c in kh["can_nguoi_chot"]]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
