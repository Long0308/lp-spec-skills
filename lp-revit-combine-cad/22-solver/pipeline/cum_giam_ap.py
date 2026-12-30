# -*- coding: utf-8 -*-
"""Cụm van giảm áp cấp nước: lắp ngang (sau bơm tăng áp) hoặc trên trục đứng (nước chảy trọng lực).

Vào: điểm nối vào ống chính, hướng nước, hướng phía đặt cụm, cỡ ống. Ra: từng thiết bị có hai đầu 3D, ống nối giữa, khung bao,
chỗ vướng, và tham số cho water.network_build. Kích thước thiết bị lấy từ kich_thuoc; thiếu thì ước theo hình chi tiết và ghi vào gia_dinh.
"""
import math

import chi_tiet

OD = {15: 20.0, 20: 25.0, 25: 32.0, 32: 40.0, 40: 50.0, 50: 63.0, 65: 75.0, 80: 90.0, 100: 110.0, 125: 140.0, 150: 160.0}
ONG_MIN = 60.0


class Loi(ValueError):
    def __init__(self, ma, chu):
        super().__init__(chu)
        self.ma = ma


def _dv(v, ten):
    l = math.sqrt(sum(float(x) ** 2 for x in v)) if v and len(v) == 3 else 0
    if l < 1e-9:
        raise Loi("bad_argument", ten + " phải là vectơ 3 số khác 0")
    return [float(x) / l for x in v]


def _cach(a, b, c, d):
    """Khoảng cách ngắn nhất giữa hai đoạn thẳng 3D."""
    u, v, w = ([y - x for x, y in zip(p, q)] for p, q in ((a, b), (c, d), (c, a)))
    tich = lambda x, y: sum(i * j for i, j in zip(x, y))
    A, B, C, D, E = tich(u, u), tich(u, v), tich(v, v), tich(u, w), tich(v, w)
    kep, m = (lambda x: max(0.0, min(1.0, x))), A * C - B * B
    s = kep((B * E - C * D) / m) if m > 1e-9 else 0.0
    t = kep((B * s + E) / C) if C else 0.0
    s = kep((B * t - D) / A) if A else 0.0
    return math.dist([a[k] + u[k] * s for k in range(3)], [c[k] + v[k] * t for k in range(3)])


def _di(p, *buoc):
    p = list(p)
    for v, l in buoc:
        p = [p[k] + v[k] * l for k in range(3)]
    return p


def lap(a):
    kieu, bg = a.get("kieu"), chi_tiet.bang(a.get("chi_tiet"))["cum_giam_ap"]
    if not kieu:
        kieu = {"bom_tang_ap": "ngang", "trong_luc": "dung"}.get(a.get("nguon"))
    if kieu not in ("ngang", "dung"):
        raise Loi("bad_argument", "cần kieu = ngang | dung, hoặc nguon = bom_tang_ap | trong_luc")
    dn = int(a["dn"])
    dn_vong, dn_nho, dn_xa = int(a.get("dn_vong") or dn), int(a.get("dn_nho") or 0), int(a.get("dn_xa") or 0)
    if kieu == "dung" and not dn_nho:
        raise Loi("missing", "kiểu trục đứng cần dn_nho (nhánh lưu lượng thấp)")
    if not dn_xa:
        raise Loi("missing", "cần dn_xa (đường xả áp)")
    for d in (dn, dn_vong, dn_nho or dn, dn_xa):
        if d not in OD:
            raise Loi("bad_argument", "chưa có đường kính ngoài cho DN%d" % d)
    od = {**OD, **{int(k): float(v) for k, v in (a.get("od") or {}).items()}}
    f = _dv(a.get("huong") or ([0, 0, -1] if kieu == "dung" else None), "huong")
    n = _dv(a.get("phia"), "phia")
    if abs(sum(x * y for x, y in zip(f, n))) > 1e-6:
        raise Loi("bad_argument", "phia phải vuông góc với huong")
    if kieu == "ngang" and abs(f[2]) > 1e-6 or kieu == "dung" and abs(f[2]) < 1 - 1e-6:
        raise Loi("bad_argument", "huong phải nằm ngang với kiểu ngang, thẳng đứng với kiểu dung")
    goc, kt, gd = [float(x) for x in a["goc"]], a.get("kich_thuoc") or {}, []

    def dai(ma, d):
        k = "%s-%d" % (ma, d)
        if k in kt:
            return float(kt[k])
        v = bg["dai_theo_od"]["TE" if ma.startswith("TE") else ma] * od[d]
        gd.append("%s DN%d dài %.0f mm (ước theo hình, chưa có số của family)" % (bg["ten"].get(ma, ma), d, v))
        return round(v, 1)
    pt, nut, doan, giua = [], {}, [], []
    len_tren = [0, 0, 1] if kieu == "ngang" else n               # đồng hồ, cảm biến quay lên hoặc quay ra phía thao tác

    def them_nut(p):
        for t, q in nut.items():
            if math.dist(p, q) < 0.5:
                return t
        nut["n%d" % len(nut)] = [round(x, 1) for x in p]
        return "n%d" % (len(nut) - 1)

    def ong(p, q, d):
        if math.dist(p, q) > 0.5:
            doan.append({"a": them_nut(p), "b": them_nut(q), "dn": d})

    def dat(ma, p, v, d, nhanh):
        l = dai(ma, d)
        q = _di(p, (v, l))
        pt.append({"loai": ma, "ten": bg["ten"][ma], "dn": d, "nhanh": nhanh, "a": [round(x, 1) for x in p], "b": [round(x, 1) for x in q], "dai": l})
        return q

    def chuoi(ds, p, v, d, nhanh, den=None):
        """Đặt chuỗi thiết bị từ p theo v, giữa hai thứ chừa ONG_MIN. den = điểm cuối: chia đều phần dư."""
        ngat = [m for m in ds if m not in ("PG", "CB")]
        tong = sum(dai(m, d) for m in ngat)
        ho = ONG_MIN
        if den is not None:
            ho = (math.dist(p, den) - tong) / (len(ds) + 1)
            if ho < ONG_MIN - 0.5:
                raise Loi("too_short", "nhánh %s chỉ có %.0f mm, cần %.0f" % (nhanh, math.dist(p, den), tong + ONG_MIN * (len(ds) + 1)))
        dau = p
        for m in ds:
            p = _di(p, (v, ho))
            if m in ("PG", "CB"):                               # gắn trên thân ống, không cắt ống
                pt.append({"loai": m, "ten": bg["ten"][m], "dn": 15, "nhanh": nhanh, "a": [round(x, 1) for x in p], "b": [round(x, 1) for x in _di(p, (len_tren, od[d] / 2 + 120))], "dai": 0, "tren_than": True})
                continue
            q = dat(m, p, v, d, nhanh)
            ong(dau, p, d)
            giua.append({"a": them_nut(p), "b": them_nut(q), "name": "%s DN%d" % (bg["ten"][m], d)})
            p = dau = q
        return dau, _di(p, (v, ho))

    C = bg[kieu]
    te = {d: dai("TE", d) for d in {dn}}[dn]
    lech_vong = float(a.get("lech_vong") or max(300.0, od[dn] / 2 + od[dn_vong] / 2 + 200))
    # ngang: trục phụ là phương đứng (vòng ở dưới, xả ở trên); đứng: vòng một phía, nhánh nhỏ và xả phía kia
    if kieu == "ngang":
        ra_vong, ra_xa = [0, 0, -1], [0, 0, 1]
    else:
        ra_vong, ra_xa = [-x for x in n], n
    tv1 = goc if kieu == "ngang" else _di(goc, (f, te / 2))        # ngang: goc là tâm tê đầu đường vòng trên ống nhánh; đứng: điểm trên trục, bắt đầu cụm
    if kieu == "ngang":
        dau, cuoi = chuoi(["VAN", "RC", "PRV", "RC", "PG", "VAN"], _di(tv1, (f, te / 2)), f, dn, "chính")
        pt.insert(0, {"loai": "PG", "ten": bg["ten"]["PG"], "dn": 15, "nhanh": "chính", "a": [round(x, 1) for x in _di(tv1, (f, -te))], "b": [round(x, 1) for x in _di(tv1, (f, -te), ([0, 0, 1], od[dn] / 2 + 120))], "dai": 0, "tren_than": True})
        tv2 = _di(cuoi, (f, te / 2))
        ong(tv1, _di(tv1, (f, te / 2)), dn)
        ong(dau, tv2, dn)
    else:
        lech_nho = float(a.get("lech_nho") or max(300.0, od[dn] / 2 + od[dn_nho] / 2 + 200))
        tn1 = _di(tv1, (f, te + ONG_MIN))
        can_nho = sum(dai(m, dn_nho) for m in ("VAN", "LOC", "PRV", "VAN")) + ONG_MIN * 7
        can_to = sum(dai(m, dn) for m in ("VAN", "LOC", "PRV", "VAN")) + ONG_MIN * 7
        L = max(can_nho - te, can_to)
        d0 = _di(tn1, (f, te / 2))
        d1 = _di(d0, (f, L))
        dau, _ = chuoi(["PG", "VAN", "LOC", "PRV", "PG", "VAN"], d0, f, dn, "chính", d1)
        tn2 = _di(d1, (f, te / 2))
        tv2 = _di(tn2, (f, te + ONG_MIN))
        ong(tv1, tn1, dn), ong(tn1, d0, dn), ong(dau, tn2, dn), ong(tn2, tv2, dn)
        b1, b2 = _di(tn1, (n, lech_nho)), _di(tn2, (n, lech_nho))
        ong(tn1, b1, dn_nho)
        dau, _ = chuoi(["PG", "VAN", "LOC", "PRV", "VAN", "PG"], b1, f, dn_nho, "nhỏ", b2)
        ong(dau, b2, dn_nho), ong(b2, tn2, dn_nho)
    # đường vòng
    v1, v2 = _di(tv1, (ra_vong, lech_vong)), _di(tv2, (ra_vong, lech_vong))
    ong(tv1, v1, dn_vong)
    dau, _ = chuoi(["VAN"], v1, f, dn_vong, "vòng", v2)
    ong(dau, v2, dn_vong), ong(v2, tv2, dn_vong)
    # cảm biến, xả áp
    cb = _di(tv2, (f, te / 2 + ONG_MIN))
    pt.append({"loai": "CB", "ten": bg["ten"]["CB"], "dn": 15, "nhanh": "chính", "a": [round(x, 1) for x in cb], "b": [round(x, 1) for x in _di(cb, (len_tren, od[dn] / 2 + 150))], "dai": 0, "tren_than": True})
    tx = _di(tv2, (f, te + 2 * ONG_MIN))
    x1 = _di(tx, (ra_xa, od[dn] / 2 + te / 2 + ONG_MIN))
    ong(tv2, tx, dn), ong(tx, x1, dn_xa)
    x2 = dat("XA", x1, ra_xa, dn_xa, "xả")
    giua.append({"a": them_nut(x1), "b": them_nut(x2), "name": "%s DN%d" % (bg["ten"]["XA"], dn_xa)})
    ra_nuoc = _di(tx, (f, te / 2 + ONG_MIN))
    ong(tx, ra_nuoc, dn)
    xa_ve = a.get("ong_xa_ve")
    if xa_ve:                                                   # trục thoát nước đi xuống: đường xả chạy song song cụm về trục
        g = _di(x2, (ra_xa, ONG_MIN + od[dn_xa]))
        ong(x2, g, dn_xa)
        t = sum((float(xa_ve[k]) - g[k]) * f[k] for k in (0, 1)) if kieu == "ngang" else od[dn_xa] * 2
        g2 = _di(g, (f, t))
        ong(g, g2, dn_xa)
        dich = [float(xa_ve[0]), float(xa_ve[1]), g2[2]]
        chinh = [[nut[d["a"]], nut[d["b"]], od[d["dn"]]] for d in doan if d["dn"] != dn_xa]
        ben = [f[1] * n[2] - f[2] * n[1], f[2] * n[0] - f[0] * n[2], f[0] * n[1] - f[1] * n[0]]
        if any(_cach(g2, dich, p, q) < (o + od[dn_xa]) / 2 + 25 for p, q, o in chinh):      # trục xả nằm phía bên kia ống chính: đi vòng ra ngoài
            ne = (od[dn] + od[dn_xa]) / 2 + 50
            lech = sum((dich[k] - g2[k]) * ben[k] for k in range(3))
            ne = lech if abs(lech) >= ne else math.copysign(ne, lech or 1.0)
            g3 = _di(g2, (ben, ne))
            g4 = _di(dich, (ben, ne - lech))
            ong(g2, g3, dn_xa), ong(g3, g4, dn_xa), ong(g4, dich, dn_xa)
        else:
            ong(g2, dich, dn_xa)
    tat = [p for v in pt for p in (v["a"], v["b"])] + list(nut.values())
    r = max(od[dn], od[dn_vong]) / 2 + 60                       # nửa thân van và mặt bích
    bao = [[round(min(p[k] for p in tat) - r) for k in range(3)], [round(max(p[k] for p in tat) + r) for k in range(3)]]
    vuong, than = [], [(d["a"], d["b"], nut[d["a"]], nut[d["b"]], od[d["dn"]]) for d in doan]
    for i, x in enumerate(than):                                # tự kiểm trong cụm: hai ống không chung nút phải hở
        for y in than[i + 1:]:
            if not {x[0], x[1]} & {y[0], y[1]} and not any({x[0], x[1]} & {g["a"], g["b"]} and {y[0], y[1]} & {g["a"], g["b"]} for g in giua) and _cach(x[2], x[3], y[2], y[3]) < (x[4] + y[4]) / 2:
                vuong.append("ống trong cụm chạm nhau: %s-%s và %s-%s" % (x[0], x[1], y[0], y[1]))
    for v in a.get("vat_can") or []:
        if all(bao[0][k] < float(v["max"][k]) and bao[1][k] > float(v["min"][k]) for k in range(3)):
            vuong.append(v.get("ten") or v)
    truoc = float(a.get("khoang_thao_tac") or 600)
    return {"kieu": kieu, "ten": C["ten"], "chi_tiet": C["ghi"], "dat": not vuong, "phan_tu": pt, "ong": [{**d, "a_mm": nut[d["a"]], "b_mm": nut[d["b"]], "dai": round(math.dist(nut[d["a"]], nut[d["b"]]), 1)} for d in doan],
            "dai_cum": round(math.dist(tv1, ra_nuoc), 1), "khung_bao_mm": bao, "khoang_thao_tac_mm": truoc, "vuong": vuong, "gia_dinh": sorted(set(gd)),
            "vao_mm": [round(x, 1) for x in tv1], "ra_mm": [round(x, 1) for x in ra_nuoc],
            "lenh": {"op": "water.network_build", "tham_so": {"system": a.get("he", "CW"), "nodes": nut, "segments": doan, "inline": giua, "label": a.get("nhan", "PRV-%s" % kieu)}, "thieu": ["template_pipe_id", "level_id", "family van, lọc, đồng hồ, cảm biến"]}}


def mo_hinh(kq, he="CW"):
    """Cùng khuôn với kết quả giải căn, để xuất IFC và xem 3D."""
    ong = [{"id": "o%d" % i, "tuyen": "PRV", "he": he, "dn": d["dn"], "od": OD[d["dn"]], "bo": 0.0, "diem": [d["a_mm"], d["b_mm"]]} for i, d in enumerate(kq["ong"])]
    for i, v in enumerate(kq["phan_tu"]):
        r = 25.0 if v.get("tren_than") else OD[v["dn"]] * (1.0 if v["loai"] in ("PRV", "XA") else 0.8)
        ong.append({"id": "v%d-%s" % (i, v["loai"]), "tuyen": v["ten"], "he": "VAN" if not v.get("tren_than") else "THIET_BI", "dn": v["dn"], "od": 2 * r, "bo": 0.0, "diem": [v["a"], v["b"]]})
    return {"ong": ong, "khoi": [], "phu_kien": [], "gia_treo": []}
