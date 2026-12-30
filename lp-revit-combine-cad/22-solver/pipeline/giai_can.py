# -*- coding: utf-8 -*-
"""Giải phối hợp cả căn bằng MILP: từ tệp căn đọc ở xref + không gian (trần, dầm, sàn) ra tuyến 3D mọi hệ.

  python -X utf8 giai_can.py --can can.json --khong-gian kg.json --thong-so ts.json [--lan lan.json] --ra ket-qua.json

Biến: mỗi nhóm (hệ, mạng) một cao độ chính; mỗi cụm giao cắt trên một đoạn một biến 0/1 "nhấc qua" kèm độ nhấc.
Luật nằm trong hàm mục tiêu nên không cần liệt kê từng ca:
  · ống tự chảy, thông hơi, ống gió, máy: không được nhấc (CL-06);
  · một lần nhấc qua cả cụm chỉ tính một giá, nên 1 ống né 4 ống rẻ hơn 4 ống né 1 ống (CL-13);
  · giá nhấc tăng theo đường kính, nên ống nhỏ né ống lớn.
Kết quả được chấm lại bằng khoảng cách 3D thật, độc lập với mô hình MILP. Không chạm Revit.
"""
import argparse
import heapq
import json
import math
import sys

import numpy as np

import giai_tuyen
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse import coo_matrix
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import nearest_points

MAC_DINH = {
    "khe": 25.0, "khe_nuoc": 10.0, "tang_min": 70.0, "chan_co": 2.6, "nuoc_di_duoi": 3000.0, "he_nuoc": ["PW", "CW", "HW", "HWS", "HWR"], "khe_tren": 50.0, "khe_tran": 50.0, "doc": 0.01, "gom_cum": 600.0, "nhac_max": 400.0, "nhac_min_od": 2.2, "ngoai_le": [],
    "he_co_dinh": ["WP", "SP", "VP", "RP", "CD"], "he_doc": ["WP", "SP", "CD"],
    "bao_on": {}, "nua_cao": {"FCU": 125.0, "QUAT": 75.0, "EA": 50.0}, "cao_do_co_dinh": {}, "bo_he": [],
    "uu_tien_cao": {"VP": 5.0, "WP": 3.0, "SP": 2.0, "RP": 2.0, "CD": 1.0}, "bay_sau": 230.0, "bay_sau_min": 175.0, "phat": 50.0, "go_ket": True, "buoc_ong_gio": 60.0, "lech_ong_gio_max": 200.0, "khoi_nho_nhat_m2": 0.05, "doi_khong_gian": [0.0, 0.0],
}
M = 3000.0


class Loi(Exception):
    pass


def _xy(p):
    return (float(p[0]), float(p[1]))


def doc_can(tl, ts, lan=None):
    """Đoạn ống (tim) và khối ống gió, thiết bị (đa giác). lan = {id đoạn: [a, b]} tim mới sau khi chia làn."""
    dx, dy = ts["doi_khong_gian"]
    doan, khoi, bo = [], [], []
    kh = tl.get("khoang_ho")
    if not kh:
        raise Loi("tệp căn không có khoang_ho: đọc lại bằng cad_reader.read_unit")
    for t in kh["tuyen"]:
        if t["am_nen"] or t["he"] in ts["bo_he"]:
            continue
        if not t["od_mm"]:
            raise Loi("tuyến %s chưa có đường kính ngoài" % t["ten"])
        for s in t["tim"]:
            a, b = (lan or {}).get(s["id"], (s["a"], s["b"]))
            a, b = (a[0] + dx, a[1] + dy), (b[0] + dx, b[1] + dy)
            if math.dist(a, b) > 1:
                doan.append({"id": s["id"], "tuyen": t["ten"], "he": t["he"], "dn": t["dn"], "od": float(t["od_mm"]), "bo": float(ts["bao_on"].get(t["he"], 0)), "a": a, "b": b})
    for t in ts.get("them_tuyen", []):      # hệ không có trong xref của căn, đã ở hệ trục không gian
        for i, (a, b) in enumerate(zip(t["diem"], t["diem"][1:])):
            doan.append({"id": "%s#%d" % (t["ten"], i), "tuyen": t["ten"], "he": t["he"], "dn": t.get("dn"), "od": float(t["od"]), "bo": float(ts["bao_on"].get(t["he"], 0)), "a": _xy(a), "b": _xy(b)})
    for i, v in enumerate(kh["vat_the"]):
        if v["ma"] in ts["bo_he"]:
            continue
        g = Polygon([(p[0] + dx, p[1] + dy) for p in v["hinh"]]).buffer(0)
        if g.area < ts["khoi_nho_nhat_m2"] * 1e6:      # mũi tên, ký hiệu vẽ trên lớp ống gió
            bo.append(v["ma"])
        else:
            khoi.append({"id": "%s@%d" % (v["ma"], i), "he": v["ma"], "g": g, "nc": float(ts["nua_cao"].get(v["ma"]) or v["nua_cao_mm"] or 125.0), "bo": float(ts["bao_on"].get(v["ma"], 0))})
    truc = [{"he": n["he"], "xy": (n["xy"][0] + dx, n["xy"][1] + dy)} for n in tl["nodes"] if n["type"] == "truc_riser"]
    bay = [{"he": n["he"], "ma": n["ma"], "xy": (n["xy"][0] + dx, n["xy"][1] + dy), "duoi": n.get("duoi_bay") and (n["duoi_bay"][0] + dx, n["duoi_bay"][1] + dy)} for n in tl["nodes"] if n["type"] == "pheu" and n.get("co_bay")]
    return doan, khoi, truc, bay, sorted(set(bo))


def noi_thang_can(tl, ts):
    """Bản sao tệp căn với ống ra phễu đang chạy vòng được nối thẳng vào ống chính. Làm TRƯỚC khi chia làn: chia làn xong mới sửa thì ống khác đã né theo đường vòng cũ."""
    ts0 = {**MAC_DINH, **ts, "doi_khong_gian": [0.0, 0.0], "bo_he": [], "them_tuyen": []}
    doan, _, truc, bay, _ = doc_can(tl, ts0)
    moi, ghi = giai_tuyen.noi_thang(doan, bay, truc)
    if not ghi:
        return tl, []
    tl = json.loads(json.dumps(tl))
    cu, con = {d["id"]: d for d in doan}, {d["id"]: d for d in moi}
    lay = lambda ds, khoa: [x for x in ds if x.get(khoa) not in cu or x[khoa] in con]
    for t in tl["khoang_ho"]["tuyen"]:
        t["tim"] = lay(t["tim"], "id") + [{"id": i, "a": list(d["a"]), "b": list(d["b"]), "z": None} for i, d in con.items() if i not in cu and d["tuyen"] == t["ten"]]
    nut = {n["id"]: n for n in tl["nodes"]}
    tl["nodes"] = lay(tl["nodes"], "id") + [{**nut[i.split("~")[0]], "id": i, "a": list(d["a"]), "b": list(d["b"]), "dai_mm": round(math.dist(d["a"], d["b"]), 1)} for i, d in con.items() if i not in cu and i.split("~")[0] in nut]
    for y in bay:
        for n in tl["nodes"]:
            if n["type"] == "pheu" and n["ma"] == y["ma"] and y["duoi"]:
                n["duoi_bay"] = list(y["duoi"])
    return tl, ghi


def doc_khong_gian(ds, day_san=None):
    tran, tren = [], []
    if day_san is not None:                                    # sàn chính của tầng: phủ khắp, dầm và sàn hạ cốt thấp hơn vẫn thắng
        tren.append((Polygon([(-1e6, -1e6), (1e6, -1e6), (1e6, 1e6), (-1e6, 1e6)]), float(day_san)))
    for x in ds:
        try:
            g = Polygon(x["p"]).buffer(0)
        except Exception:
            continue
        if g.is_empty:
            continue
        if x["loai"] == "tran":
            tran.append((g, float(x["dinh"])))
        elif x["loai"] in ("dam", "san"):
            tren.append((g, float(x["day"])))
    return tran, tren


def _tren_doan(p, a, b):
    vx, vy = b[0] - a[0], b[1] - a[1]
    l2 = vx * vx + vy * vy
    t = max(0.0, min(1.0, ((p[0] - a[0]) * vx + (p[1] - a[1]) * vy) / l2))
    return t, math.dist(p, (a[0] + vx * t, a[1] + vy * t))


def nhom_mang(doan, truc, ts, no=30.0):
    """Gán nhóm cao độ và quãng đường về gốc (s) hai đầu mỗi đoạn. Mạng thoát rời trục (sau phễu) thành nhóm riêng."""
    theo_he = {}
    for d in doan:
        theo_he.setdefault(d["he"], []).append(d)
    treo = []
    for he, ds in theo_he.items():
        nut, canh = [], {}

        def them(p):
            for i, q in enumerate(nut):
                if math.dist(p, q) <= no:
                    return i
            nut.append(p)
            return len(nut) - 1
        for d in ds:
            d["n"] = (them(d["a"]), them(d["b"]))
        for d in ds:                                           # nút của đoạn khác nằm giữa đoạn này: chỗ nhập nhánh
            giua = sorted((t, i) for i, q in enumerate(nut) for t, c in [_tren_doan(q, d["a"], d["b"])] if c <= no)
            for (t0, i), (t1, j) in zip(giua, giua[1:]):
                if i != j:
                    w = math.dist(nut[i], nut[j])
                    canh.setdefault(i, []).append((j, w))
                    canh.setdefault(j, []).append((i, w))
        xa = [math.inf] * len(nut)
        nhan = [None] * len(nut)

        def lan_toa(goc, ten):
            q = [(0.0, i) for i in goc]
            for i in goc:
                xa[i] = 0.0
            while q:
                s, i = heapq.heappop(q)
                if s > xa[i]:
                    continue
                nhan[i] = ten
                for j, w in canh.get(i, []):
                    if s + w < xa[j] - 1e-9:
                        xa[j] = s + w
                        heapq.heappush(q, (xa[j], j))
        goc = {min(range(len(nut)), key=lambda i: math.dist(nut[i], t["xy"])) for t in truc if t["he"] == he}
        goc = {i for i in goc if any(math.dist(nut[i], t["xy"]) < 400 for t in truc if t["he"] == he)}
        if goc and he in ts["he_co_dinh"]:
            lan_toa(goc, he)
        k = 0
        while he in ts["he_co_dinh"] and None in nhan:
            con = [i for i, n in enumerate(nhan) if n is None]
            chinh = [d for d in ds if nhan[d["n"][0]] is not None and nhan[d["n"][1]] is not None]
            # gốc của mạng rời = nút gần mạng đã biết nhất (miệng phễu)
            c, i, dg = min(((_tren_doan(nut[i], d["a"], d["b"])[1], i, d) for i in con for d in chinh), key=lambda x: x[0], default=(0, con[0], None))
            k += 1
            ten = "%s.%d" % (he, k)
            lan_toa({i}, ten)
            if dg is not None and c < 600:
                treo.append((ten, dg, nut[i]))
        for d in ds:
            i, j = d["n"]
            if he in ts["he_co_dinh"]:
                d["nhom"] = nhan[i]
                doc = ts["doc"] if he in ts["he_doc"] else 0.0
                d["s"] = (xa[i] * doc, xa[j] * doc)
            else:
                d["nhom"], d["s"] = he, (0.0, 0.0)
            d["nhac"] = he not in ts["he_co_dinh"]
    return treo


def tach_nhanh(doan, he_nuoc, no=30.0):
    """Cắt đoạn ống nước tại chỗ nhánh cùng hệ nhập vào: mỗi khúc có tầng riêng, chỗ nhấc không trùm lên tê. Khúc giữ `goc` để ghép lại sau khi giải."""
    ra = []
    for d in doan:
        L, cat = math.dist(d["a"], d["b"]), []
        for o in doan:
            if o is d or o["he"] != d["he"] or d["he"] not in he_nuoc:
                continue
            for p in (o["a"], o["b"]):
                t, c = _tren_doan(p, d["a"], d["b"])
                if c <= no and no < t * L < L - no and all(abs(t * L - x) > no for x in cat):
                    cat.append(t * L)
        moc = [0.0] + sorted(cat) + [L]
        f = lambda t: tuple(d["a"][c] + (d["b"][c] - d["a"][c]) * t / L for c in (0, 1))
        for i, (t0, t1) in enumerate(zip(moc, moc[1:])):
            ra.append({**d, "goc": d["id"], "khuc": i, "id": "%s#%d" % (d["id"], i), "a": f(t0), "b": f(t1)} if cat else d)
    return ra


def nut_tang(doan, he_nuoc, no=30.0):
    """Nút của mạng nước: [(khúc làm chuẩn, [khúc khác])]. Hai khúc khác tầng tại nút là một đoạn ống đứng."""
    nut = []
    for d in doan:
        for p in (d["a"], d["b"]) if d["he"] in he_nuoc else ():
            n = next((n for n in nut if n["he"] == d["he"] and math.dist(n["p"], p) <= no), None)
            if n is None:
                nut.append({"he": d["he"], "p": p, "ds": [d]})
            elif all(x is not d for x in n["ds"]):
                n["ds"].append(d)
    ra = []
    for n in nut:
        if len(n["ds"]) > 1:
            huong = [(d, [(d["b"][c] - d["a"][c]) / math.dist(d["a"], d["b"]) * (1 if math.dist(d["a"], n["p"]) <= math.dist(d["b"], n["p"]) else -1) for c in (0, 1)]) for d in n["ds"]]
            thang = next(((d["id"], e["id"]) for i, (d, u) in enumerate(huong) for e, v in huong[i + 1:] if u[0] * v[0] + u[1] * v[1] < -0.98), None)
            ds = sorted(n["ds"], key=lambda d: (not (thang and d["id"] in thang), -d["od"]))
            ra.append({"p": n["p"], "chuan": ds[0], "khac": ds[1:], "thang": thang})
    return ra


def _phu(g, tren):
    return any(q.intersects(g) for q, _ in tren)


def khong_che(g, tran, tren):
    """(mặt trên trần cao nhất, đáy kết cấu thấp nhất) trong vùng g."""
    lo = [z for q, z in tran if q.intersects(g)]
    hi = [z for q, z in tren if q.intersects(g)]
    if not hi and not _phu(g, tren):
        raise Loi("không gian không có đáy sàn, dầm tại %s: đọc lại không gian, hoặc khai thong_so.day_san" % ([round(c) for c in g.representative_point().coords[0]],))
    return (max(lo) if lo else None), (min(hi) if hi else None)


def khe_cap(ts, a, b):
    """Khe sạch giữa hai hệ: cấp nước xếp lớp sát hơn (WT-01), còn lại theo khe chung."""
    return ts["khe_nuoc"] if a in ts["he_nuoc"] or b in ts["he_nuoc"] else ts["khe"]


def _cat_giua(a, b, no=30.0):
    """Hai đoạn cắt nhau ở giữa thân cả hai, không phải tại nút."""
    la, lb = LineString([a["a"], a["b"]]), LineString([b["a"], b["b"]])
    if not la.crosses(lb):
        return False
    p = la.intersection(lb)
    return all(math.dist((p.x, p.y), q) > no for q in (a["a"], a["b"], b["a"], b["b"]))


def tim_giao(doan, khoi, ts):
    """Mọi chỗ hai nhóm đè nhau trên mặt bằng. Đoạn × đoạn, đoạn × khối, khối × khối."""
    ra = []
    for i, a in enumerate(doan):
        for b in doan[i + 1:]:
            if a["nhom"] == b["nhom"]:
                if a["he"] not in ts["he_nuoc"] or not _cat_giua(a, b):
                    continue
            tong = a["od"] / 2 + b["od"] / 2 + a["bo"] + b["bo"] + khe_cap(ts, a["he"], b["he"])
            la, lb = LineString([a["a"], a["b"]]), LineString([b["a"], b["b"]])
            if la.distance(lb) >= tong:
                continue
            vung = la.intersection(lb.buffer(tong, cap_style=2)) if la.intersects(lb.buffer(tong, cap_style=2)) else None
            p, q = nearest_points(la, lb)
            diem = [(p, q)]
            if vung is not None and vung.length > 3 * tong:     # chạy dọc chồng nhau: ràng cả hai đầu
                diem += [(Point(c), lb.interpolate(lb.project(Point(c)))) for c in (vung.coords[0], vung.coords[-1])]
            for p, q in diem:
                ra.append({"a": a, "b": b, "pa": (p.x, p.y), "pb": (q.x, q.y), "ho": tong})
        for k in khoi:
            la, kh = LineString([a["a"], a["b"]]), khe_cap(ts, a["he"], k["he"])
            g = k["g"].buffer(a["od"] / 2 + a["bo"] + kh, join_style=2)
            c = la.intersection(g)
            if c.is_empty or c.length < 1:
                continue
            m = c.interpolate(0.5, normalized=True)
            ra.append({"a": a, "b": k, "pa": (m.x, m.y), "pb": None, "ho": a["od"] / 2 + a["bo"] + k["nc"] + k["bo"] + kh, "dai": c.length})
    return ra


def giai(doan, khoi, treo, bay, tran, tren, ts, gio=60.0):
    ten, chi, gia, lo, hi, ng = [], {}, [], [], [], []

    def bien(t, c=0.0, a=-np.inf, b=np.inf, nguyen=0):
        chi[t] = len(ten)
        ten.append(t); gia.append(c); lo.append(a); hi.append(b); ng.append(nguyen)
        return chi[t]
    hang, cot, val, duoi, trenv = [], [], [], [], []

    def rang(hs, a=-np.inf, b=np.inf):
        r = len(duoi)
        for t, v in hs:
            hang.append(r); cot.append(chi[t]); val.append(v)
        duoi.append(a); trenv.append(b)
    goc0 = min([z for _, z in tren] or [0.0])                 # quy về đáy kết cấu thấp nhất cho số đẹp
    nhom = sorted({d["nhom"] for d in doan}) + [k["id"] for k in khoi]
    for n in nhom:
        he = n.split(".")[0].split("@")[0]
        cd = ts["cao_do_co_dinh"].get(he)
        # cao tới mức có thể: ống tự chảy trước, hệ khác chỉ để ty ngắn. Mạng sau phễu thì nằm sát trên mạng nó đổ vào.
        uu = -0.05 if "." in n else ts["uu_tien_cao"].get(he, 0.01)
        bien("z:" + n, -uu, -2000 if cd is None else cd - goc0, 800 if cd is None else cd - goc0)
    thieu = {}

    def bu(t, g=None):                                        # biến bù: lời giải luôn có, chỗ không đạt hiện ra bằng số
        if t not in chi:
            bien(t, ts["phat"] if g is None else g, 0, 5000)
        return t
    # tầng riêng của từng khúc ống nước: đổi tầng ngay tại tê hoặc co bằng một đoạn đứng, mỗi chỗ đổi tính giá hai co
    nuoc = {d["id"]: d for d in doan if d["he"] in ts["he_nuoc"] and d["nhac"] and d["he"] not in ts["cao_do_co_dinh"]}      # hệ người dùng khoá cao độ thì đứng yên
    for i in nuoc:
        bien("w:" + i, 0.0, -ts["nhac_max"], ts["nhac_max"])
        bien("q:" + i, 0.05, 0)
        rang([("q:" + i, 1), ("w:" + i, -1)], a=0)
        rang([("q:" + i, 1), ("w:" + i, 1)], a=0)
    for j, n in enumerate(nut_tang(doan, ts["he_nuoc"])):
        a = n["chuan"]["id"]
        thang = n["thang"]
        if thang and len(n["khac"]) > 1:                       # có nhánh: hai khúc thẳng hàng cùng tầng, chỉ nhánh được đổi tầng (tê phải có một cặp thẳng)
            rang([("w:" + thang[0], 1), ("w:" + thang[1], -1)], a=0, b=0)
        for b in n["khac"]:
            t, m, X = "%d:%s" % (j, b["id"]), max(ts["nhac_min_od"] * max(b["od"], n["chuan"]["od"]), ts["tang_min"]), 2 * ts["nhac_max"]
            bien("y:" + t, 60 + b["od"], 0, 1, 1)
            bien("k:" + t, 0.0, 0, 1, 1)
            hs = [("w:" + b["id"], 1), ("w:" + a, -1)]
            am = [("w:" + b["id"], -1), ("w:" + a, 1)]
            rang(hs + [("y:" + t, -X)], b=0)
            rang(am + [("y:" + t, -X)], b=0)
            rang(hs + [("y:" + t, -m), ("k:" + t, M)], a=0)
            rang(am + [("y:" + t, -m), ("k:" + t, -M)], a=-M)
    # cụm nhấc
    giao = tim_giao(doan, khoi, ts)
    ve = {}
    for c in giao:
        for ph, kia, p in (("a", "b", c["pa"]), ("b", "a", c["pb"])):
            d = c[ph]
            if p is None or not d.get("nhac"):
                continue
            t, _ = _tren_doan(p, d["a"], d["b"])
            ve.setdefault(d["id"], []).append((t * math.dist(d["a"], d["b"]), c, ph))
    cum = []
    theo = {d["id"]: d for d in doan}
    for k, ds in ve.items():
        d, ds = theo[k], sorted(ds, key=lambda x: x[0])
        dai = math.dist(d["a"], d["b"])
        nh = [[ds[0]]]
        for x in ds[1:]:
            (nh[-1].append(x) if x[0] - nh[-1][-1][0] <= ts["gom_cum"] else nh.append([x]))
        for g in nh:
            rong = [(max(x[1]["ho"] + 5, x[1].get("dai", 0) / 2 + 40)) for x in g]
            t0, t1 = min(x[0] - r for x, r in zip(g, rong)), max(x[0] + r for x, r in zip(g, rong))
            le = d["od"] * (ts["chan_co"] if d["he"] in ts["he_nuoc"] else 1)
            if t0 < le or t1 > dai - le:                      # không đủ chỗ cho chân hai co ở hai đầu
                continue
            i = len(cum)
            cum.append({"d": d, "t0": t0, "t1": t1, "so": len({x[1]["b" if x[2] == "a" else "a"]["id"] for x in g})})
            bien("u:%d" % i, 100 + d["od"], 0, 1, 1)
            bien("d:%d" % i, 0.0, -ts["nhac_max"], ts["nhac_max"])
            bien("e:%d" % i, 0.05, 0, ts["nhac_max"])
            rang([("d:%d" % i, 1), ("u:%d" % i, -ts["nhac_max"])], b=0)
            rang([("d:%d" % i, 1), ("u:%d" % i, ts["nhac_max"])], a=0)
            m = ts["nhac_min_od"] * d["od"]                       # hai co liền nhau phải lắp được: độ nhấc tối thiểu theo đường kính
            bien("g:%d" % i, 0.0, 0, 1, 1)
            rang([("d:%d" % i, 1), ("u:%d" % i, -m), ("g:%d" % i, M)], a=0)
            rang([("d:%d" % i, -1), ("u:%d" % i, -m), ("g:%d" % i, -M)], a=-M)
            rang([("e:%d" % i, 1), ("d:%d" % i, -1)], a=0)
            rang([("e:%d" % i, 1), ("d:%d" % i, 1)], a=0)
            for x in g:
                x[1]["cum_" + x[2]] = i

    def cao(d, p, i=None):
        t, _ = _tren_doan(p, d["a"], d["b"])
        hs = [("z:" + d["nhom"], 1.0)] + ([("w:" + d["id"], 1.0)] if d["id"] in nuoc else [])
        if i is not None:
            hs.append(("d:%d" % i, 1.0))
        return hs, d["s"][0] + (d["s"][1] - d["s"][0]) * t
    co_dau = {"%s@%s#0" % (n["he"], n["ten"]) for n in ts.get("noi", []) if n.get("z_dau") is not None}
    # giới hạn trên dưới theo từng quãng
    for d in doan:
        r = d["od"] / 2 + d["bo"]
        dai = math.dist(d["a"], d["b"])
        n = max(1, int(dai // 250))
        for j in range(n):
            p, q = [tuple(d["a"][c] + (d["b"][c] - d["a"][c]) * x / n for c in (0, 1)) for x in (j, j + 1)]
            l, h = khong_che(LineString([p, q]).buffer(r + 1, cap_style=2), tran, tren)
            cac = [None] + [i for i, c in enumerate(cum) if c["d"] is d and c["t0"] < dai * (j + 1) / n and c["t1"] > dai * j / n]
            for i in cac:
                for w in (p, q):
                    hs, s = cao(d, w, i)
                    if h is not None:
                        rang(hs + [(bu("tren:%s" % d["nhom"]), -1)], b=h - goc0 - ts["khe_tren"] - r - s)
                    if l is not None:
                        rang(hs + [(bu("duoi:%s" % d["nhom"]), 1)], a=l - goc0 + ts["khe_tran"] + r - s)
    for i, k in enumerate(khoi):
        # mép khối chạm mép dầm hay mép trần vài chục mm là chỗ chuyển vùng, không phải chui dưới
        g = k["g"].buffer(-60)
        l, h = khong_che(g if not g.is_empty else k["g"], tran, tren)
        for m in khoi[i + 1:]:                                 # khúc liền nhau: đổi cao độ được nhưng tính giá mỗi lần
            if m["g"].distance(k["g"]) < 150 and (m["he"] == k["he"] or {m["he"], k["he"]} & {"FCU", "QUAT"}):
                t = "%s~%s" % (k["id"], m["id"])
                bien("b:" + t, ts["buoc_ong_gio"], 0, 1, 1)
                for v in (1, -1):
                    rang([("z:" + k["id"], v), ("z:" + m["id"], -v), ("b:" + t, -ts["lech_ong_gio_max"]), (bu("lech:" + t), -1)], b=0)
                bien("h:" + t, 0.3, 0)
                for v in (1, -1):
                    rang([("h:" + t, 1), ("z:" + k["id"], v), ("z:" + m["id"], -v)], a=0)
        if k["id"] in co_dau:                                 # đoạn ngay sau đầu chờ nằm đúng cao độ đầu chờ thật, chỉ chấm chạm
            continue
        if h is not None:
            rang([("z:" + k["id"], 1), (bu("tren:" + k["id"]), -1)], b=h - goc0 - ts["khe_tren"] - k["nc"] - k["bo"])
        if l is not None:
            rang([("z:" + k["id"], 1), (bu("duoi:" + k["id"]), 1)], a=l - goc0 + ts["khe_tran"] + k["nc"] + k["bo"])
    for n in ts.get("noi", []):
        if n.get("z_dau") is not None and "z:%s@%s#0" % (n["he"], n["ten"]) in chi:      # đầu chờ có cao độ thật
            rang([("z:%s@%s#0" % (n["he"], n["ten"]), 1)], a=n["z_dau"] - goc0, b=n["z_dau"] - goc0)
        if n.get("duoi_may") is not None:                      # nước ngưng ra khỏi máy ở cổng thấp hơn tâm máy, chỉ được đi xuống
            d = next((d for d in doan if d["tuyen"] == n["ten"]), None)
            may = min((k for k in khoi if k["he"] == "FCU"), key=lambda k: k["g"].distance(Point(n["tu"][:2])), default=None)
            if d and may:
                hs, s = cao(d, tuple(n["tu"][:2]))
                rang(hs + [("z:" + may["id"], -1), (bu("cong:" + n["ten"]), -1)], b=-n["duoi_may"] - s)
    for t, dg, p in treo:                                     # mạng sau phễu phải cao hơn mạng nó đổ vào
        hs, s = cao(dg, p)
        rang([("z:" + t, 1), ("z:" + dg["nhom"], -1)], a=s)
    for y in bay:                                             # thân bẫy thấp hơn tim ống, không được chạm trần
        d = min((d for d in doan if d["he"] == y["he"]), key=lambda d: _tren_doan(y["xy"], d["a"], d["b"])[1], default=None)
        l, _ = khong_che(Point(y["xy"]).buffer(60), tran, tren)
        if d is not None and l is not None:
            hs, s = cao(d, y["xy"])
            if "rut:" + y["ma"] not in chi:                    # chật thì rút đoạn đứng của bẫy tới mức phụ kiện còn lắp được, nước chặn mùi không đổi
                bien("rut:" + y["ma"], 1.0, 0, max(0.0, ts["bay_sau"] - ts["bay_sau_min"]))
            rang(hs + [("rut:" + y["ma"], 1), (bu("bay:" + y["ma"]), 1)], a=l - goc0 + ts["khe_tran"] + ts["bay_sau"] - s)
    for j, c in enumerate(giao):
        a, b = c["a"], c["b"]
        ha, sa = cao(a, c["pa"], c.get("cum_a"))
        hb, sb = cao(b, c["pb"], c.get("cum_b")) if c["pb"] else ([("z:" + b["id"], 1.0)], 0.0)
        o = "o:%d" % j
        # WT-02: cấp nước nhường mọi ống hệ khác, tại chỗ cắt nhau phải đi dưới (o = 1: a trên b). Để mềm: hết chỗ mới đi trên và bị báo ở `nuoc_tren`.
        na, nb = a["he"] in ts["he_nuoc"], b["he"] in ts["he_nuoc"]
        bien(o, 0 if c["pb"] is None or na == nb else ts["nuoc_di_duoi"] if na else -ts["nuoc_di_duoi"], 0, 1, 1)
        s = bu("va:%d" % j, 2 * ts["phat"])
        hs = ha + [(t, -v) for t, v in hb]
        rang(hs + [(o, -M), (s, 1)], a=c["ho"] - M - sa + sb)
        rang([(t, -v) for t, v in hs] + [(o, M), (s, 1)], a=c["ho"] + sa - sb)
    # đoạn đứng tại nút: hai khúc hai đầu phải cùng nằm trên hoặc cùng nằm dưới vật mà cột đứng đi sát
    ke = {}
    for j, c in enumerate(giao):
        for ph, kia, p in (("a", "b", c["pa"]), ("b", "a", c["pb"])):
            if c[ph]["id"] in nuoc:
                ke.setdefault(c[ph]["id"], []).append((c[kia], j, 1 if ph == "a" else -1, p, c["ho"]))
    for n in nut_tang(doan, ts["he_nuoc"]):
        P = Point(n["p"])
        for b in n["khac"]:
            for v, j, dau, _, ho in ke.get(n["chuan"]["id"], []):
                h = v["g"] if "g" in v else LineString([v["a"], v["b"]])
                can = n["chuan"]["od"] / 2 + n["chuan"]["bo"] + khe_cap(ts, n["chuan"]["he"], v["he"]) if "g" in v else ho
                doi = [(math.dist(p, n["p"]), i, d2) for w, i, d2, p, _ in ke.get(b["id"], []) if w is v]
                if h.distance(P) >= can or not doi:
                    continue
                _, i, d2 = min(doi)
                if i != j:                                     # o tính theo chiều a trên b, đổi về "khúc nước nằm trên vật"
                    rang([("o:%d" % j, 1), ("o:%d" % i, -1 if dau == d2 else 1)], a=0 if dau == d2 else 1, b=0 if dau == d2 else 1)
    A = coo_matrix((val, (hang, cot)), shape=(len(duoi), len(ten)))
    kq = milp(np.array(gia), constraints=LinearConstraint(A, duoi, trenv), integrality=np.array(ng), bounds=Bounds(lo, hi), options={"time_limit": gio, "mip_rel_gap": 1e-4})
    if kq.x is None:
        raise Loi("MILP không ra lời giải: " + str(kq.message))
    x = lambda t: float(kq.x[chi[t]])
    z = {n: x("z:" + n) + goc0 for n in nhom}
    nhac = [{"doan": c["d"]["id"], "he": c["d"]["he"], "tuyen": c["d"]["tuyen"], "t0": c["t0"], "t1": c["t1"], "nhac": x("d:%d" % i), "qua": c["so"]} for i, c in enumerate(cum) if x("u:%d" % i) > 0.5]
    thieu = {t: round(x(t), 1) for t in ten if t.split(":")[0] in ("tren", "duoi", "bay", "lech", "cong", "va") and x(t) > 0.5}
    va = [{"a": c["a"]["tuyen"], "b": c["b"].get("tuyen", c["b"]["he"]), "tai": [round(v, 1) for v in c["pa"]], "thieu_mm": thieu["va:%d" % j]} for j, c in enumerate(giao) if "va:%d" % j in thieu]
    return {"z": z, "tang": {i: x("w:" + i) for i in nuoc}, "nhac": nhac, "rut_bay": {y["ma"]: round(ts["bay_sau"] - x("rut:" + y["ma"]), 1) for y in bay if "rut:" + y["ma"] in chi and x("rut:" + y["ma"]) > 0.5}, "bu": {k: v for k, v in thieu.items() if not k.startswith("va")}, "va_mo_hinh": va, "so_giao": len(giao), "so_bien": len(ten), "so_rang_buoc": len(duoi), "toi_uu": kq.status == 0, "khoang_cach_toi_uu": float(kq.mip_gap or 0)}


def dung_3d(doan, khoi, kq):
    """Polyline 3D từng đoạn, kể cả chỗ nhấc (xiên 45°)."""
    theo, ra = {}, []
    for n in kq["nhac"]:
        theo.setdefault(n["doan"], []).append(n)
    for d in doan:
        L, z = math.dist(d["a"], d["b"]), kq["z"][d["nhom"]] + kq["tang"].get(d["id"], 0.0)
        f = lambda t: (d["a"][0] + (d["b"][0] - d["a"][0]) * t / L, d["a"][1] + (d["b"][1] - d["a"][1]) * t / L, z + d["s"][0] + (d["s"][1] - d["s"][0]) * t / L)
        P = [f(0)]
        for n in sorted(theo.get(d["id"], []), key=lambda n: n["t0"]):
            h = n["nhac"]
            c = abs(h) if n["t0"] - abs(h) > d["od"] and L - n["t1"] - abs(h) > d["od"] else 0.0      # đủ chỗ: xiên 45°; thiếu chỗ: hai co 90°, đoạn đứng
            for t, dz in ((n["t0"] - c, 0), (n["t0"], h), (n["t1"], h), (n["t1"] + c, 0)):
                p = f(t)
                P.append((p[0], p[1], p[2] + dz))
        P.append(f(L))
        truoc = ra[-1] if ra else {}
        if d.get("goc") and truoc.get("id") == d["goc"]:       # các khúc của một đoạn: ghép lại, khác tầng thì tự có đoạn đứng tại tê
            q = [[round(v, 1) for v in p] for p in P]
            truoc["diem"] = truoc["diem"][:-1] + q if math.dist(truoc["diem"][-1], q[0]) < 1 else truoc["diem"] + q
            if len(truoc["diem"]) == 3 and _tren_doan(truoc["diem"][1][:2], truoc["diem"][0][:2], truoc["diem"][2][:2])[1] < 1 and len({p[2] for p in truoc["diem"]}) == 1:
                del truoc["diem"][1]
            continue
        ra.append({"id": d.get("goc", d["id"]), "tuyen": d["tuyen"], "he": d["he"], "dn": d["dn"], "od": d["od"], "bo": d["bo"], "nhom": d["nhom"], "diem": [[round(v, 1) for v in p] for p in P]})
    # co và tê nối hai đoạn khác tầng: thêm đoạn đứng vào đầu đoạn nhỏ hơn
    theo_id = {o["id"]: o for o in ra}
    for n in nut_tang(doan, {d["he"] for d in doan if d["id"] in kq["tang"]}):
        tang = lambda d: kq["z"][d["nhom"]] + kq["tang"][d["id"]]
        ds = [n["chuan"]] + n["khac"]
        goc = next((d.get("goc") for d in ds if d.get("goc") and sum(e.get("goc") == d["goc"] for e in ds) > 1), None)      # ống chạy suốt qua nút
        co = [tang(d) for d in ds if d.get("goc") == goc] if goc else [tang(ds[0])]
        lo, hi = min(co), max(co)
        for d in ds[0 if goc else 1:]:
            z = tang(d)
            if (goc and d.get("goc") == goc) or lo - 1 <= z <= hi + 1:
                continue
            o, dich = theo_id[d.get("goc", d["id"])], round(lo if z < lo else hi, 1)
            dau = math.dist(o["diem"][0][:2], n["p"]) <= math.dist(o["diem"][-1][:2], n["p"])
            m = o["diem"][0 if dau else -1]
            o["diem"].insert(0 if dau else len(o["diem"]), [m[0], m[1], dich])
            lo, hi = min(lo, z), max(hi, z)
    kr = [{"id": k["id"], "he": k["he"], "hinh": [[round(v, 1) for v in p] for p in k["g"].exterior.coords[:-1]], "z": round(kq["z"][k["id"]], 1), "nc": k["nc"], "bo": k["bo"]} for k in khoi]
    return ra, kr


def _kc(p1, q1, p2, q2):
    """Khoảng cách hai đoạn thẳng 3D."""
    p1, q1, p2, q2 = map(np.asarray, (p1, q1, p2, q2))
    d1, d2, r = q1 - p1, q2 - p2, p1 - p2
    a, e, f = d1 @ d1, d2 @ d2, d2 @ r
    c, b = d1 @ r, d1 @ d2
    den = a * e - b * b
    s = min(1, max(0, (b * f - c * e) / den)) if den > 1e-9 else 0.0
    t = (b * s + f) / e if e > 1e-9 else 0.0
    if t < 0:
        t, s = 0.0, min(1, max(0, -c / a)) if a > 1e-9 else 0.0
    elif t > 1:
        t, s = 1.0, min(1, max(0, (b - c) / a)) if a > 1e-9 else 0.0
    return float(np.linalg.norm(p1 + d1 * s - p2 - d2 * t))


def cham(ong, khoi, tran, tren, ts):
    """Chấm lại độc lập: khoảng hở 3D mặt ngoài tới mặt ngoài, trần và kết cấu. Trả mọi chỗ dưới 0 (chạm) và dưới khe (sát)."""
    va, sat, gh = [], [], []
    for i, a in enumerate(ong):
        for b in ong[i + 1:]:
            if a["nhom"] == b["nhom"] and not (a["he"] in ts["he_nuoc"] and _cat_giua({"a": a["diem"][0][:2], "b": a["diem"][-1][:2]}, {"a": b["diem"][0][:2], "b": b["diem"][-1][:2]})):
                continue
            h = min(_kc(p, q, u, v) for p, q in zip(a["diem"], a["diem"][1:]) for u, v in zip(b["diem"], b["diem"][1:])) - a["od"] / 2 - b["od"] / 2 - a["bo"] - b["bo"]
            if h < khe_cap(ts, a["he"], b["he"]) - 0.5:
                (va if h < -0.5 else sat).append({"a": a["tuyen"], "b": b["tuyen"], "ho_mm": round(h, 1)})
        for k in khoi:
            g, xau = Polygon(k["hinh"]), None
            for p, q in zip(a["diem"], a["diem"][1:]):
                n = max(1, int(math.dist(p, q) // 20))
                for j in range(n + 1):
                    w = [p[c] + (q[c] - p[c]) * j / n for c in range(3)]
                    ng, dg = g.distance(Point(w[0], w[1])), abs(w[2] - k["z"]) - k["nc"]
                    h = (math.hypot(ng, max(0, dg)) if ng > 0 or dg > 0 else max(dg, -1e3)) - a["od"] / 2 - a["bo"] - k["bo"]
                    xau = h if xau is None else min(xau, h)
            if xau < khe_cap(ts, a["he"], k["he"]) - 0.5:
                (va if xau < -0.5 else sat).append({"a": a["tuyen"], "b": k["id"], "ho_mm": round(xau, 1)})
        r = a["od"] / 2 + a["bo"]
        for p, q in zip(a["diem"], a["diem"][1:]):
            if math.dist(p[:2], q[:2]) < 1:
                continue
            for m in range(int(math.dist(p, q) // 100) + 1):
                t = min(1.0, m * 100 / max(1.0, math.dist(p, q)))
                w = [p[c] + (q[c] - p[c]) * t for c in range(3)]
                l, h = khong_che(Point(w[0], w[1]).buffer(1), tran, tren)
                for ten, ho, can in (("trần", w[2] - r - l if l is not None else None, ts["khe_tran"]), ("kết cấu", h - w[2] - r if h is not None else None, ts["khe_tren"])):
                    if ho is not None and ho < can - 0.5:
                        gh.append((a["tuyen"], ten, round(ho, 1)))
    # WT-02 chấm lại độc lập trên tuyến 3D: chỗ ống nước cắt ống ngang hệ khác mà nằm trên
    nt = {}
    for a in ong:
        for b in ong:
            if a["he"] not in ts["he_nuoc"] or b["he"] in ts["he_nuoc"]:
                continue
            for p, q in zip(a["diem"], a["diem"][1:]):
                for u, v in zip(b["diem"], b["diem"][1:]):
                    if math.dist(p[:2], q[:2]) < 1 or math.dist(u[:2], v[:2]) < 1:
                        continue
                    la, lb = LineString([p[:2], q[:2]]), LineString([u[:2], v[:2]])
                    if la.distance(lb) >= a["od"] / 2 + a["bo"] + b["od"] / 2 + b["bo"]:
                        continue
                    m, n = nearest_points(la, lb)
                    za, zb = (x[2] + (y[2] - x[2]) * l.project(w, normalized=True) for x, y, l, w in ((p, q, la, m), (u, v, lb, n)))
                    if za > zb:
                        nt[(a["tuyen"], b["tuyen"])] = max(nt.get((a["tuyen"], b["tuyen"]), 0), round(za - zb, 1))
    xau = {}
    for t, n, h in gh:
        xau[(t, n)] = min(h, xau.get((t, n), 1e9))
    return {"cham": va, "sat": sat, "nuoc_tren": [{"nuoc": a, "he_khac": b, "cao_hon_mm": h} for (a, b), h in sorted(nt.items())], "gioi_han": [{"tuyen": t, "mat": n, "ho_mm": h} for (t, n), h in sorted(xau.items())]}


def cham_cot(ong, khoi, cot):
    """Chấm độc lập trên tuyến 3D: ống, ống gió nằm giữa ống thoát và sàn mà đâm vào ống đứng của phễu, thiết bị."""
    ra = []
    for c in cot:
        gan = [p[2] for o in ong if o["he"] == c["he"] for p in o["diem"] if math.dist(p[:2], c["xy"]) < 260]      # 260: kể cả đuôi bẫy
        if not gan:
            continue
        z = min(gan)
        for o in ong:
            if o["he"] == c["he"]:
                continue
            for a, b in zip(o["diem"], o["diem"][1:]):
                t, k = _tren_doan(c["xy"], a[:2], b[:2]) if math.dist(a[:2], b[:2]) > 1 else (0.0, math.dist(a[:2], c["xy"]))
                ho = k - (o["od"] + c["od"]) / 2 - o["bo"]
                if ho < -0.5 and a[2] + (b[2] - a[2]) * t + o["od"] / 2 > z:
                    ra.append({"a": o["tuyen"], "b": "ống đứng " + c["ten"], "ho_mm": round(ho, 1)})
        for k in khoi:
            ho = Polygon(k["hinh"]).distance(Point(c["xy"])) - c["od"] / 2 - k["bo"]
            if ho < -0.5 and k["z"] + k["nc"] > z:
                ra.append({"a": k["id"], "b": "ống đứng " + c["ten"], "ho_mm": round(ho, 1)})
    return ra


def chay(tl, kg, ts, lan=None, gio=60.0):
    ts = {**MAC_DINH, **ts, "nua_cao": {**MAC_DINH["nua_cao"], **ts.get("nua_cao", {})}}
    doan, khoi, truc, bay, bo = doc_can(tl, ts, lan)
    hop = lambda h: (min(p[0] for p in h) + ts["doi_khong_gian"][0], min(p[1] for p in h) + ts["doi_khong_gian"][1], max(p[0] for p in h) + ts["doi_khong_gian"][0], max(p[1] for p in h) + ts["doi_khong_gian"][1])
    dxy = ts["doi_khong_gian"]                                # ống đứng từ sàn xuống phễu, thiết bị: không ống nào đi xuyên qua được
    cot = [{"ten": n.get("ma") or n.get("cua") or n["he"], "he": n["he"], "xy": (n["xy"][0] + dxy[0], n["xy"][1] + dxy[1]), "od": 110.0 if n["he"] == "SP" else 75.0 if n["type"] == "pheu" else 50.0} for n in tl["nodes"] if n["type"] in ("pheu", "dau_ong") and n.get("xy")]
    bd = giai_tuyen.BanDo([hop(n["hinh"]) for n in tl["nodes"] if n["type"] == "tuong" and n.get("hinh")], [hop(n["hinh"]) for n in tl["nodes"] if n["type"] == "cot_be_tong"] + [(c["xy"][0] - c["od"] / 2, c["xy"][1] - c["od"] / 2, c["xy"][0] + c["od"] / 2, c["xy"][1] + c["od"] / 2) for c in cot], ts.get("gia_tuyen"))
    truc += [{"he": n["he"], "xy": tuple(n["den"][:2])} for n in ts.get("noi", []) if n["he"] in ts["he_co_dinh"]]
    cong = [tuple(n["den"][:2]) for n in ts.get("noi", []) if n["he"].startswith("CHW")]
    truoc_top = len(giai_tuyen.mat_top(doan, truc)[0])
    them, khong_noi = giai_tuyen.noi_them(ts.get("noi", []), doan, bd, ts["bao_on"], ts["he_doc"])
    doan += [d for d in them if not d["cao"]]
    for d in them:                                             # ống gió chữ nhật: mỗi đoạn thẳng là một khối, đổi cao độ được giữa hai khối
        if d["cao"]:
            khoi.append({"id": "%s@%s" % (d["he"], d["id"]), "he": d["he"], "g": LineString([d["a"], d["b"]]).buffer(d["od"] / 2, cap_style=3), "nc": d["cao"] / 2, "bo": d["bo"]})
    pa = [(None, doan, [], [], [])]
    if ts["go_ket"]:
        khoa = [h for h in ts["he_co_dinh"] if h != "VP"]
        def diem(ds):                                          # hết kẹt trước, rồi ít chồng (kể cả quanh trục), ít co, ngắn
            con, gan = giai_tuyen.mat_top(ds, truc, cong=cong)
            h = con + giai_tuyen.xuyen_cot(ds, cot)
            return len(h) + len(giai_tuyen.cheo_cap(ds, ts["he_nuoc"])), sum(x["dai_mm"] for x in h + gan), giai_tuyen.so_co(ds), sum(math.dist(d["a"], d["b"]) for d in ds)

        def thu(ds):                                           # ống thẳng trước: trượt song song, còn kẹt mới đi vòng
            ds, t = giai_tuyen.truot(ds, truc, khoa, cong=cong, cot=cot, cam=bd.cam[:len(bd.cam) - len(cot)], tuong=bd.tuong)
            ds, g = giai_tuyen.go_ket(ds, bd, truc, khoa, cong=cong, cot=cot)
            return diem(ds), ds, t, g
        d_x, g_x = giai_tuyen.xoay_bay(doan, bay, truc, cong=cong)
        pa = [thu(doan) + ([],)]
        if lan:                                                # chia làn dời cả tuyến; có khi chỉ cần trượt vài đoạn từ vị trí bản vẽ là đủ và ít co hơn
            pa.append(thu(doc_can(tl, ts, None)[0] + [d for d in them if not d["cao"]]) + ([],))
        if g_x and min(p[0][0] for p in pa):                   # xoay đuôi bẫy mà vẫn đi vòng: chỉ khi các cách trên còn chỗ hở dưới 50
            pa.append(thu(d_x) + (g_x,))
        pa.sort(key=lambda p: p[0])
        pa = [p for p in pa if p[0][0] == pa[0][0][0]]         # sạch như nhau trên mặt bằng thì tính cao độ từng cách, lấy cách đạt 3D
    tran, tren = doc_khong_gian(kg, ts.get("day_san"))
    if not tran or not tren:
        raise Loi("không gian thiếu trần hoặc thiếu sàn, dầm phía trên")

    def tinh(p):
        ds = tach_nhanh(p[1], ts["he_nuoc"])
        kq = giai(ds, khoi, nhom_mang(ds, truc, ts), bay, tran, tren, ts, gio)
        ong, kh = dung_3d(ds, khoi, kq)
        c = cham(ong, kh, tran, tren, ts)
        c["cham"] += cham_cot(ong, kh, cot)
        return len(c["cham"]) + len(c["nuoc_tren"]) + len(kq["va_mo_hinh"]) + len(kq["bu"]), ds, kq, ong, kh, c
    tot = None
    for p in pa:
        r = tinh(p)
        if tot is None or r[0] < tot[0][0]:
            tot = (r, p)
        if not r[0]:
            break
    (loi, doan, kq, ong, kh, c), (_, goc, doi, go, xoay) = tot
    cheo = giai_tuyen.cheo_cap(goc, ts["he_nuoc"])
    z = {k["id"]: k["z"] for k in kh}
    gio = {}
    for d in them:                                             # tuyến gió tự tìm, giữ dạng tim để ra lệnh dựng
        if d["cao"]:
            g = gio.setdefault(d["tuyen"], {"tuyen": d["tuyen"], "he": d["he"], "rong": d["od"], "cao": d["cao"], "doan": []})
            g["doan"].append({"a": [round(c, 1) for c in d["a"]] + [z["%s@%s" % (d["he"], d["id"])]], "b": [round(c, 1) for c in d["b"]] + [z["%s@%s" % (d["he"], d["id"])]]})
    return {"schema": "lp-revit-combine-cad/giai-can", "schema_version": "1.0.0", "can": tl["key"], "khoa_doc": tl.get("khoa_doc"), "thong_so": ts,
            "dat": not loi, "cao_do": {k: round(v, 1) for k, v in kq["z"].items()}, "nhac": kq["nhac"], "bay_rut_mm": kq["rut_bay"], "bu": kq["bu"], "ky_hieu_bo_qua": bo,
            "mat_top": dict(zip(("con", "quanh_truc", "ngoai_le"), giai_tuyen.tach_ngoai_le(*giai_tuyen.mat_top(goc, truc, cong=cong), ts["ngoai_le"])), truoc=truoc_top, doi_tuyen=go, cheo_cap=cheo, truot=doi, xoay_bay=xoay, khong_noi_duoc=khong_noi), "cham": c,
            "mo_hinh": {k: kq[k] for k in ("so_giao", "so_bien", "so_rang_buoc", "toi_uu", "khoang_cach_toi_uu", "va_mo_hinh")}, "ong": ong, "khoi": kh, "tuyen_gio": list(gio.values())}


def main(argv=None):
    p = argparse.ArgumentParser(description="Giải phối hợp cả căn (MILP)")
    for a, b in (("--can", True), ("--khong-gian", True), ("--thong-so", False), ("--lan", False), ("--ra", True)):
        p.add_argument(a, required=b)
    p.add_argument("--gio", type=float, default=60.0)
    a = p.parse_args(argv)
    doc = lambda t: json.load(open(t, encoding="utf-8-sig")) if t else None
    try:
        r = chay(doc(a.can), doc(a.khong_gian), doc(a.thong_so) or {}, doc(a.lan), a.gio)
    except Loi as e:
        print(json.dumps({"ok": False, "error": str(e)}, ensure_ascii=False))
        return 2
    with open(a.ra, "w", encoding="utf-8", newline="\n") as f:
        json.dump(r, f, ensure_ascii=False, indent=1)
    print(json.dumps({"ok": True, "dat": r["dat"], "cao_do": r["cao_do"], "nhac": len(r["nhac"]), "cham": len(r["cham"]["cham"]), "sat": len(r["cham"]["sat"]), "gioi_han": len(r["cham"]["gioi_han"]), **r["mo_hinh"]}, ensure_ascii=False))
    return 0 if r["dat"] else 1


if __name__ == "__main__":
    sys.exit(main())
