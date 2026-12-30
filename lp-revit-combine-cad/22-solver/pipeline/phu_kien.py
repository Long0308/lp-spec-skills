# -*- coding: utf-8 -*-
"""Tuyến 3D đã giải → danh sách phụ kiện từng nút (co, lơi 45°, tê, Y, nối giảm, bẫy, thông tắc, cổ cò, van, đầu chờ, đầu phun) và giá treo, kèm hình lưới.

Loại phụ kiện suy từ góc, số nhánh và cỡ tại nút; ký hiệu bẫy, thông tắc lấy từ bản vẽ. Không đoán khi thiếu: nút lạ ghi loại `khac` để người xem.
"""
import math

import numpy as np

HE_THOAT = ("WP", "SP", "RP", "CD")
HE_NUOC = ("PW", "CW", "HW", "HWS", "HWR")
TEN = {"co_90": "Co 90°", "loi_45": "Lơi 45°", "co_goc": "Co góc khác", "te": "Tê", "y_45": "Y 45°", "noi_giam": "Nối giảm", "bay_p": "Bẫy P", "thong_tac": "Thông tắc CO", "vao_truc": "Y vào trục", "co_co": "Cổ cò lên trục thông hơi", "te_truc": "Tê vào trục",
       "van_chan": "Van chặn", "dau_cho": "Đầu chờ thiết bị", "dau_phun": "Đầu phun", "cum_van": "Cụm van nước lạnh", "khac": "Nút cần xem"}
# khoảng cách giá tối đa theo đường kính ngoài (ống nước) và cạnh lớn (ống gió), mm; ghi đè bằng thong_so.gia_do
GIA_ONG = ((20, 1400), (25, 1500), (32, 1700), (40, 1800), (50, 2100), (63, 2200), (75, 2600), (90, 2800), (1e9, 3000))
GIA_GIO = ((300, 2400), (600, 2100), (1000, 1800), (1e9, 1500))


def _v(a, b):
    d = np.array(b, float) - np.array(a, float)
    n = np.linalg.norm(d)
    return d / n if n > 1e-6 else d


def _goc(u, v):
    return math.degrees(math.acos(max(-1.0, min(1.0, float(np.dot(u, v))))))


def nut_mang(ong, no=25.0):
    """Gom đầu đoạn cùng hệ thành nút; đầu nhánh chạm giữa thân cũng là nút của thân. → [{p, he, nhanh: [(hướng ra, đoạn)]}]"""
    ra = []
    for he in dict.fromkeys(o["he"] for o in ong):
        ds = [(o, a, b) for o in ong if o["he"] == he for a, b in zip(o["diem"], o["diem"][1:]) if math.dist(a, b) > 1]
        nut = []

        def lay(p):
            for n in nut:
                if math.dist(n["p"][:2], p[:2]) <= no and abs(n["p"][2] - p[2]) <= 60:
                    return n
            nut.append({"p": list(p), "he": he, "nhanh": []})
            return nut[-1]
        for o, a, b in ds:
            lay(a)["nhanh"].append((_v(a, b), o))
            lay(b)["nhanh"].append((_v(b, a), o))
        for n in nut:                                        # nhánh cắm vào giữa thân
            for o, a, b in ds:
                if any(x is o for _, x in n["nhanh"]):
                    continue
                L = math.dist(a, b)
                t = float(np.dot(np.array(n["p"][:2]) - np.array(a[:2]), _v(a[:2], b[:2])))
                if no < t < L - no:
                    q = [a[k] + (b[k] - a[k]) * t / L for k in range(3)]
                    if math.dist(q[:2], n["p"][:2]) <= no and abs(q[2] - n["p"][2]) <= 60:
                        n["nhanh"] += [(_v(a, b), o), (_v(b, a), o)]
        ra += nut
    return ra


def phan_loai(ong, tl, ts):
    dx, dy = ts["doi_khong_gian"]
    truc = [(n["he"], (n["xy"][0] + dx, n["xy"][1] + dy)) for n in tl["nodes"] if n["type"] == "truc_riser"] + [(n["he"], tuple(n["den"][:2])) for n in ts.get("noi", []) if n["he"] == "CD"]
    truc += [(n["he"], tuple(n["tu"][:2])) for n in ts.get("noi", []) if n["he"].startswith("CHW")]
    pheu = [((n["xy"][0] + dx, n["xy"][1] + dy), n) for n in tl["nodes"] if n["type"] == "pheu"]
    tt = [((n["xy"][0] + dx, n["xy"][1] + dy), n) for n in tl["nodes"] if n["type"] == "ky_hieu" and n.get("loai") == "thong_tac"]
    gan = lambda p, ds, r: next((x for q, x in ds if math.dist(q, p[:2]) < r), None)
    ra = []
    for n in nut_mang(ong):
        nh, he, p = n["nhanh"], n["he"], n["p"]
        od = [o["od"] for _, o in nh]
        dn = sorted({o["dn"] for _, o in nh if o["dn"]}, reverse=True)
        k = {"he": he, "tai": [round(c, 1) for c in p], "dn": dn, "od": max(od), "bo": max(o["bo"] for _, o in nh), "huong": [[round(float(c), 4) for c in u] for u, _ in nh], "tuyen": sorted({o["tuyen"] for _, o in nh})}

        def them(loai, **kw):
            ra.append({**k, "loai": loai, "ten": TEN[loai], **kw})
        if len(nh) == 1:
            if any(h == he and math.dist(q, p[:2]) < 120 for h, q in truc):
                them("co_co" if he == "VP" else "vao_truc" if he in HE_THOAT else "te_truc")
            elif he in HE_THOAT and gan(p, tt, 200):
                them("thong_tac")
            elif he in ("WP", "SP"):
                f = gan(p, pheu, 200)
                them("bay_p" if f and f.get("co_bay") else "dau_cho")
            elif he in ("SPK", "FP"):
                them("dau_phun" if (dn or [0])[0] <= 25 else "dau_cho")
            elif he in HE_NUOC or he == "VP" or he.startswith("CHW") or he == "CD":
                them("dau_cho")
            else:
                them("khac")
        elif len(nh) == 2:
            g = 180 - _goc(nh[0][0], nh[1][0])
            if g < 4:
                if len(dn) > 1:
                    them("noi_giam")
            else:
                them("co_90" if abs(g - 90) < 6 else "loi_45" if abs(g - 45) < 6 else "co_goc", goc=round(g, 1))
                if len(dn) > 1:
                    them("noi_giam")
        else:
            cap = max(((i, j) for i in range(len(nh)) for j in range(i)), key=lambda c: _goc(nh[c[0]][0], nh[c[1]][0]))
            le = [u for i, (u, _) in enumerate(nh) if i not in cap]
            for u in le:
                g = min(_goc(u, nh[cap[0]][0]), _goc(u, nh[cap[1]][0]))
                them("y_45" if abs(g - 45) < 8 else "te" if g > 80 else "khac", goc=round(g, 1), nhanh=[round(float(c), 4) for c in u])
            if len(dn) > 1:
                them("noi_giam")
    # van: mỗi hệ cấp nước một van chặn ngay sau trục; mỗi cặp nước lạnh một cụm van trước máy
    for he in dict.fromkeys(o["he"] for o in ong):
        if he not in HE_NUOC and he != "CHWS":
            continue
        ds = sorted((o for o in ong if o["he"] == he), key=lambda o: (-(o["dn"] or 0), -math.dist(o["diem"][0], o["diem"][-1])))
        o = ds[0]
        a, b = o["diem"][0], o["diem"][-1]
        ra.append({"he": he, "loai": "cum_van" if he == "CHWS" else "van_chan", "ten": TEN["cum_van" if he == "CHWS" else "van_chan"], "tai": [round((a[c] + b[c]) / 2, 1) for c in range(3)], "dn": [o["dn"]], "od": o["od"], "bo": o["bo"], "huong": [[round(float(c), 4) for c in _v(a, b)]], "tuyen": [o["tuyen"]], "de_nghi": True})
    return ra


def gia_treo(ong, khoi, tren, ts):
    """Giá treo ống ngang, ống gió: chia đều, không quá bước tối đa, cách hai đầu đoạn 300 (đoạn ngắn thì một giá ở giữa)."""
    from shapely.geometry import Point
    bang_ong, bang_gio = ts.get("gia_do", {}).get("ong", GIA_ONG), ts.get("gia_do", {}).get("gio", GIA_GIO)
    san = lambda x, y, z: min((h for g, h in tren if h > z and g.contains(Point(x, y))), default=None)
    ra = []

    def rai(he, tuyen, a, b, buoc, rong, cao, loai):
        L = math.dist(a, b)
        if L < 400 or abs(a[2] - b[2]) > 0.2 * L:
            return
        n = max(1, math.ceil((L - 600) / buoc) + 1) if L > 900 else 1
        for i in range(n):
            t = 0.5 if n == 1 else (300 + (L - 600) * i / (n - 1)) / L
            p = [a[k] + (b[k] - a[k]) * t for k in range(3)]
            h = san(*p)
            ra.append({"he": he, "tuyen": tuyen, "loai": loai, "tai": [round(c, 1) for c in p], "neo_z": h, "ty_mm": round(h - p[2] - cao, 1) if h else None, "rong": rong, "cao": cao, "huong": [round(float(c), 4) for c in _v(a, b)], "buoc_toi_da": buoc})
    for o in ong:
        for a, b in zip(o["diem"], o["diem"][1:]):
            rai(o["he"], o["tuyen"], a, b, next(s for g, s in bang_ong if o["od"] <= g), o["od"] + 2 * o["bo"], o["od"] / 2 + o["bo"], "cùm treo một ty")
    for k in khoi:
        x, y = [p[0] for p in k["hinh"]], [p[1] for p in k["hinh"]]
        w, l = max(x) - min(x), max(y) - min(y)
        m, h = ((min(x) + max(x)) / 2, (min(y) + max(y)) / 2), k["nc"] + k["bo"]
        a, b = ([min(x), m[1], k["z"]], [max(x), m[1], k["z"]]) if w >= l else ([m[0], min(y), k["z"]], [m[0], max(y), k["z"]])
        rong = min(w, l)
        if k["he"] in ("FCU", "QUAT"):
            for sx in (min(x) + 60, max(x) - 60):
                for sy in (min(y) + 60, max(y) - 60):
                    z = san(sx, sy, k["z"])
                    ra.append({"he": k["he"], "tuyen": k["id"], "loai": "ty lò xo treo máy", "tai": [round(sx, 1), round(sy, 1), k["z"]], "neo_z": z, "ty_mm": round(z - k["z"] - h, 1) if z else None, "rong": 20, "cao": h, "huong": [1, 0, 0], "buoc_toi_da": None})
        else:
            rai(k["he"], k["id"], a, b, next(s for g, s in bang_gio if rong <= g), rong, h, "giá U hai ty")
    return ra


# ── hình ──
def _ong(a, b, r, n=14):
    import xuat_ifc
    return xuat_ifc.ong_tru([float(c) for c in a], [float(c) for c in b], float(r), n)


def _gop(ds):
    P, T = [], []
    for p, t in ds:
        T += [tuple(i + len(P) for i in x) for x in t]
        P += p
    return P, T


def hinh(k):
    """Lưới một phụ kiện: thân dày hơn ống, có loe; co là cung thật."""
    p, r = np.array(k["tai"], float), (k["od"] / 2 + k["bo"]) * 1.12
    U = [np.array(u, float) for u in k["huong"]]
    D = max(k["od"], 30.0)
    if k["loai"] in ("co_90", "loi_45", "co_goc") and len(U) == 2:
        g = math.radians(k["goc"])
        chan = max(D * 0.9 * math.tan(g / 2), 12.0)                  # tâm nút tới mặt cổng, bán kính cong 0,9 D
        a, b = p + U[0] * chan, p + U[1] * chan
        cung = [(1 - t) ** 2 * a + 2 * t * (1 - t) * p + t * t * b for t in np.linspace(0, 1, 7)]
        return _gop([_ong(a + U[0] * D * 0.35, a, r)] + [_ong(x, y, r * 0.98) for x, y in zip(cung, cung[1:])] + [_ong(b, b + U[1] * D * 0.35, r)])
    if k["loai"] in ("te", "y_45"):
        n = np.array(k["nhanh"], float)
        t = next((u for u in U if abs(float(np.dot(u, n))) < 0.95), U[0])
        return _gop([_ong(p - t * D, p + t * D, r), _ong(p, p + n * D * (1.0 if k["loai"] == "te" else 1.5), r * 0.97)])
    if k["loai"] == "noi_giam":
        return _gop([_ong(p - U[0] * D * 0.3, p + U[0] * D * 0.3, r * 1.03)])
    z = np.array([0, 0, 1.0])
    u = U[0] if U else np.array([1.0, 0, 0])
    if k["loai"] == "bay_p":                                      # miệng phễu trên, chữ U dưới
        q = p - u * D * 1.6
        return _gop([_ong(p, p - z * 190, r), _ong(p - z * 190, q - z * 190, r), _ong(q - z * 190, q + z * 60, r), _ong(q + z * 60, q + z * 90, r * 1.5)])
    if k["loai"] == "thong_tac":
        c = p - u * D * 0.8 + z * D * 0.8
        return _gop([_ong(p, c, r), _ong(c, c - u * 25 + z * 25, r * 1.15)])
    if k["loai"] in ("vao_truc", "co_co"):
        s = 1 if k["loai"] == "co_co" else -1
        return _gop([_ong(p, p - u * D + z * D * s, r), _ong(p + u * D * 0.5, p, r)])
    if k["loai"] == "dau_phun":
        return _gop([_ong(p, p - z * 120, 13), _ong(p - z * 120, p - z * 135, 28)])
    if k["loai"] in ("van_chan", "cum_van"):
        l = 45 if k["loai"] == "van_chan" else 180
        return _gop([_ong(p - u * l, p + u * l, r * 1.35), _ong(p, p + z * (D + 45), 7), _ong(p + z * (D + 45), p + z * (D + 53), 26)])
    return _gop([_ong(p - u * D * 0.25, p + u * D * 0.25, r)])


def hinh_gia(g):
    if g["neo_z"] is None:
        return [], []
    x, y, z = g["tai"]
    u = np.array(g["huong"][:2], float)
    n = np.array([-u[1], u[0]])
    n = n / (np.linalg.norm(n) or 1)
    if g["loai"] != "giá U hai ty":
        v = [_ong((x, y, z + g["cao"]), (x, y, g["neo_z"]), 5, 8)]
        if g["loai"].startswith("cùm"):
            e = np.array([u[0], u[1], 0.0])
            v.append(_ong(np.array([x, y, z]) - e * 12, np.array([x, y, z]) + e * 12, g["cao"] * 1.08))
        return _gop(v)
    w, d = g["rong"] / 2 + 40, z - g["cao"] - 12
    a, b = np.array([x, y]) + n * w, np.array([x, y]) - n * w
    return _gop([_ong((*a, d), (*a, g["neo_z"]), 5, 8), _ong((*b, d), (*b, g["neo_z"]), 5, 8), _ong((*a, d), (*b, d), 14, 6)])
