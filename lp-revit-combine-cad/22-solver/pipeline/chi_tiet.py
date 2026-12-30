# -*- coding: utf-8 -*-
"""Chi tiết lắp đặt điển hình → điểm lên xuống của từng thiết bị: đầu chờ cấp nước, ống thoát, loại phễu, trong tường hay ngoài tường.

Vị trí trên mặt bằng lấy từ đầu ống bản vẽ đã đặt; bảng chi-tiet-lap-dat.json chỉ cho cao độ, cỡ và cách đi. Bản vẽ thiếu
đầu ống thì đề nghị điểm theo chi tiết và ghi vào `thieu`, không tự thêm vào mạng.
"""
import json
import math
import os

DAY = os.path.dirname(os.path.abspath(__file__))
OD_NUOC = {15: 20.0, 20: 25.0, 25: 32.0}
TUONG_DUONG = {"HW": ("HW", "HWS"), "PW": ("PW", "CW"), "CW": ("CW", "PW")}      # bản vẽ thiếu hệ thứ nhất thì nhận hệ thứ hai


def _tron(a, b):
    return {**a, **{k: _tron(a[k], v) if isinstance(v, dict) and isinstance(a.get(k), dict) else v for k, v in b.items()}} if b else a


def bang(rieng=None):
    """Bảng chung, đè bằng số của dự án. rieng = {thiet_bi: {lavabo: {cap: [...]}}, trong_tuong: {...}, …}: chỉ khai chỗ khác, danh sách thì thay cả danh sách."""
    with open(os.path.join(DAY, "chi-tiet-lap-dat.json"), encoding="utf-8") as f:
        return _tron(json.load(f), rieng or {})


def _bb(n):
    if n.get("bb"):
        return n["bb"]
    x, y = [p[0] for p in n["hinh"]], [p[1] for p in n["hinh"]]
    return [min(x), min(y), max(x), max(y)]


def _cach_bb(b, p):
    return math.hypot(max(b[0] - p[0], 0, p[0] - b[2]), max(b[1] - p[1], 0, p[1] - b[3]))


def nhan_pheu(tl):
    """FT hay FD. Có chữ trên bản vẽ thì theo chữ; không có thì nhìn đường nước: lavabo đổ vào ⇒ FT (có bẫy), còn lại là FD.
    Sửa ngay trong tl (kieu, co_bay) cho phễu không có chữ; chữ trái với đường nước thì giữ chữ và báo."""
    N, ra = {n["id"]: n for n in tl["nodes"]}, []
    lav = {t for n in tl["nodes"] if n["type"] == "dau_ong" and n.get("cua") == "lavabo" for e in tl["edges"] if e["type"] == "dau_ong_noi_doan" and e["from"] == n["id"] for t in [N[e["to"]].get("tuyen")]}
    for n in tl["nodes"]:
        if n["type"] != "pheu":
            continue
        vao = [N[e["from"]] for e in tl["edges"] if e["type"] == "do_vao_pheu" and e["to"] == n["id"]]
        tu_lav = sorted({d.get("tuyen") or "?" for d in vao if d.get("vai") == "lavabo_ve_pheu" or d.get("tuyen") in lav})
        suy, chu = "FT" if tu_lav else "FD", (n.get("chu") or "").strip().upper()
        cu = n.get("kieu")
        if chu in ("FT", "FD"):
            kieu, theo = chu, "chữ trên bản vẽ"
        elif n.get("dau_hieu") == "pheu-co-bay":
            kieu, theo = "FT", "hình bẫy trên bản vẽ"
        else:
            kieu, theo = suy, "có ống lavabo %s đổ vào" % ", ".join(tu_lav) if tu_lav else "không có ống lavabo đổ vào"
        n["kieu"], n["co_bay"] = kieu, kieu == "FT"
        if n["co_bay"] and not n.get("duoi_bay"):               # đuôi bẫy nằm trên ống ra, cách tim phễu 175 như phễu có bẫy vẽ sẵn
            d = next((N[e["to"]] for e in tl["edges"] if e["type"] == "pheu_do_ra" and e["from"] == n["id"]), None)
            if d:
                a, b = sorted((d["a"], d["b"]), key=lambda p: math.dist(p, n["xy"]))
                l = math.dist(a, b) or 1.0
                n["duoi_bay"] = [n["xy"][k] + (b[k] - a[k]) / l * 175.0 for k in (0, 1)]
        ra.append({"ma": n.get("ma"), "xy": n["xy"], "kieu": kieu, "theo": theo, "lavabo": tu_lav, "doi": cu != kieu and cu is not None,
                   "canh_bao": "chữ ghi FD nhưng có ống lavabo %s đổ vào: hỏi thiết kế, thường phải là FT" % ", ".join(tu_lav) if kieu == "FD" and tu_lav else None})
    return ra


def _tuong_chua(tl, p):
    ds = [w for w in tl["nodes"] if w["type"] == "tuong" and _cach_bb(_bb(w), p) < 1]
    return max(ds, key=lambda w: w.get("dai_mm") or 0, default=None)


def _tuong_ap(tl, n):
    """Tường áp lưng thiết bị: tường chứa đầu thoát, rồi tường dọc theo cạnh dài của chậu, rồi quan hệ đã đọc từ bản vẽ."""
    N = {x["id"]: x for x in tl["nodes"]}
    for e in tl["edges"]:
        if e["type"] == "thiet_bi_noi_dau_ong" and e["from"] == n["id"]:
            w = _tuong_chua(tl, N[e["to"]]["xy"])
            if w is not None:
                return w
    a, b = n["bb"][2] - n["bb"][0], n["bb"][3] - n["bb"][1]
    if n["loai"] in ("lavabo", "chau_bep") and max(a, b) > 1.3 * min(a, b):
        doc = 0 if a > b else 1
        ds = []
        for w in tl["nodes"]:
            if w["type"] == "tuong":
                q = _bb(w)
                chung = min(q[doc + 2], n["bb"][doc + 2]) - max(q[doc], n["bb"][doc])
                ho = max(q[1 - doc] - n["bb"][3 - doc], n["bb"][1 - doc] - q[3 - doc])
                if chung > 0.5 * max(a, b) and ho <= 250:
                    ds.append((max(ho, 0.0), -chung, w["id"]))
        if ds:
            return N[min(ds)[2]]
    ds = [N[e["to"]] for e in tl["edges"] if e["type"] == "thiet_bi_ap_tuong" and e["from"] == n["id"]]
    if ds:
        return ds[0]
    gan = sorted((max(0.0, _cach_bb(_bb(w), n["xy"]) - max(n["bb"][2] - n["bb"][0], n["bb"][3] - n["bb"][1]) / 2), w["id"]) for w in tl["nodes"] if w["type"] == "tuong")
    return N[gan[0][1]] if gan and gan[0][0] <= 250 else None


def _di(tl, p, od, tuong, b):
    """Điểm p nằm trong tường hay ngoài tường, vì sao."""
    for c in tl["nodes"]:
        if c["type"] == "cot_be_tong" and _cach_bb(_bb(c), p) < 1:
            return "ngoai_tuong", "trúng cột bê tông, không đục"
    day = max([w.get("be_day_mm") or 0 for w in tl["nodes"] if w["type"] == "tuong" and _cach_bb(_bb(w), p) < 1], default=0)
    can = od + 2 * b["trong_tuong"]["lop_trat_min"]
    if day:
        return ("trong_tuong", "tường dày %g" % day) if day >= can else ("ngoai_tuong", "tường dày %g, cần %g" % (day, can))
    if tuong is None:
        return "ngoai_tuong", "không thấy tường cạnh thiết bị"
    return "ngoai_tuong", "đầu ống trên bản vẽ cách tường %.0f" % _cach_bb(_bb(tuong), p)


def _huong(tuong, n):
    """Trục dọc tường, hướng từ tường ra phòng, toạ độ mặt tường phía thiết bị."""
    w, c = _bb(tuong), n["xy"]
    doc = 0 if (w[2] - w[0]) >= (w[3] - w[1]) else 1
    ng = 1 - doc
    ra = 1 if c[ng] >= (w[ng] + w[ng + 2]) / 2 else -1
    return doc, ng, ra, w[ng + 2] if ra > 0 else w[ng]


def _tim_chau(n, doc):
    k = max(1, n.get("so_chau") or 1)
    a, b = n["bb"][doc], n["bb"][doc + 2]
    return [a + (b - a) * (2 * i + 1) / (2 * k) for i in range(k)]


def _dau_ho(ong, nut_doan):
    """Đầu hở của mạng một hệ: [(xyz, dn, tuyen)]."""
    n, d = nut_doan(ong)
    bac = {}
    for s in d:
        for m in (s["a"], s["b"]):
            bac.setdefault(m, []).append(s["dn"])
    ra = []
    for m, dn in bac.items():
        if len(dn) == 1:
            o = min(ong, key=lambda o: min(math.dist(o["diem"][i], n[m]) for i in (0, -1)))
            ra.append({"p": n[m], "dn": dn[0], "tuyen": o["tuyen"], "od": o["od"], "bo": o["bo"]})
    return ra


def dau_cho(tl, kq, ts, nut_doan, xa=700.0):
    """Mỗi thiết bị → từng đầu chờ cấp nước: điểm, cao độ, trong hay ngoài tường, đoạn đứng để nối vào mạng."""
    b = bang(ts.get("chi_tiet"))
    dx, dy = kq["thong_so"]["doi_khong_gian"]
    ffl, kieu = ts.get("ffl", ts.get("cot_san")), ts.get("kieu_thiet_bi", {})
    truc = [((n["xy"][0]), n["xy"][1]) for n in tl["nodes"] if n["type"] == "truc_riser"]
    ho = {}
    for he in {o["he"] for o in kq["ong"]} & {"CW", "PW", "HW", "HWS"}:
        for h in _dau_ho([o for o in kq["ong"] if o["he"] == he], nut_doan):
            h["xy"] = (h["p"][0] - dx, h["p"][1] - dy)
            if all(math.dist(h["xy"], t) > 150 for t in truc):
                ho.setdefault(he, []).append(h)
    can, thieu = [], []
    for n in tl["nodes"]:
        if n["type"] != "thiet_bi" or not n.get("bb"):
            continue
        ma = n.get("ma") if isinstance(n.get("ma"), str) else "+".join(n.get("ma") or []) or n["id"]
        loai = kieu.get(ma, n["loai"])
        ct = b["thiet_bi"].get(loai)
        if not ct:
            continue
        w = _tuong_ap(tl, n)
        if w is None:
            thieu.append({"thiet_bi": ma, "loai": loai, "ly_do": "không thấy tường áp lưng, chưa đặt được đầu chờ"})
            continue
        doc, ng, ra, mat = _huong(w, n)
        for i, tim in enumerate(_tim_chau(n, doc)):
            for c in ct["cap"]:
                q = [0.0, 0.0]
                q[doc], q[ng] = tim + c["lech"], mat - ra * min(40.0, (w.get("be_day_mm") or 80) / 2)
                q2 = list(q)
                q2[doc] = tim - c["lech"]                        # một ống cấp thì đặt bên nào của tim cũng được
                can.append({"ly_ds": [q, q2] if len(ct["cap"]) == 1 else [q], "thiet_bi": ma + ("" if (n.get("so_chau") or 1) < 2 else ".%d" % (i + 1)), "loai": loai, "ct": c, "ly": q, "tuong": w, "doc": doc, "ng": ng, "ra": ra, "mat": mat, "bb": n["bb"]})
    ghep = []
    for i, c in enumerate(can):
        for uu, he in enumerate(TUONG_DUONG[c["ct"]["he"]]):
            for j, h in enumerate(ho.get(he, [])):
                d = min(math.dist(h["xy"], q) for q in c["ly_ds"])
                if d <= xa:
                    ghep.append((0, uu, d, i, he, j))
                elif _cach_bb(c["bb"], h["xy"]) <= 1200:         # bản vẽ đặt vòi xa vị trí điển hình: chỉ nhận khi không còn thiết bị nào gần hơn
                    ghep.append((1, uu, d, i, he, j))
    dung_c, dung_h, ra_ds = {}, set(), []
    for _, uu, d, i, he, j in sorted(ghep):
        anh = [t for t in dung_c if can[t]["thiet_bi"] == can[i]["thiet_bi"] and can[t]["ct"]["he"] == can[i]["ct"]["he"] and can[t]["ct"]["lech"] == can[i]["ct"]["lech"]]
        if i not in dung_c and (he, j) not in dung_h and not anh:      # vòi cùng ống đứng dùng chung đầu ống, không chiếm đầu khác
            dung_c[i] = (he, j)
            dung_h.add((he, j))
    for i, c in enumerate(can):                                  # vòi thứ hai trên cùng ống đứng (máy giặt + vòi rửa) nhận chung đầu ống
        if i not in dung_c:
            k = next((t for t in dung_c if can[t]["thiet_bi"] == c["thiet_bi"] and can[t]["ct"]["he"] == c["ct"]["he"] and can[t]["ct"]["lech"] == c["ct"]["lech"]), None)
            if k is not None:
                dung_c[i] = dung_c[k]
    for i, c in enumerate(can):
        ct, z = c["ct"], None if ffl is None else ffl + c["ct"]["z"]
        goc = {"thiet_bi": c["thiet_bi"], "loai": c["loai"], "ten": b["thiet_bi"][c["loai"]]["ten"], "he": ct["he"], "dn": ct["dn"], "cao_ffl": ct["z"], "ghi": ct.get("ghi")}
        if i not in dung_c:
            thieu.append({**goc, "ly_do": "bản vẽ không có đầu ống %s trong %g mm quanh vị trí này" % (ct["he"], xa), "de_nghi_xy": [round(v, 1) for v in c["ly"]]})
            continue
        he, j = dung_c[i]
        h = ho[he][j]
        vt, vi = _di(tl, h["xy"], h["od"], c["tuong"], b)
        r = {**goc, "he": he, "tuyen": h["tuyen"], "dn": h["dn"], "od": h["od"], "bo": h["bo"], "vi_tri": vt, "ly_do": vi, "xy": [round(v, 1) for v in h["xy"]], "lech_chi_tiet": round(min(math.dist(h["xy"], q) for q in c["ly_ds"]))}
        nhac = []
        if r["lech_chi_tiet"] > xa:
            nhac.append("đầu ống cách thiết bị %.0f, xa vị trí điển hình: xem lại vị trí vòi" % _cach_bb(c["bb"], h["xy"]))
        if h["dn"] != ct["dn"]:
            nhac.append("bản vẽ DN%s, chi tiết DN%s" % (h["dn"], ct["dn"]))
        if nhac:
            r["nhac"] = "; ".join(nhac)
        if z is not None and z < h["p"][2] - 50:
            m, wt = [h["p"][0], h["p"][1]], _tuong_chua(tl, h["xy"])
            if vt == "trong_tuong":                              # từ tim ống đứng âm tường ra mặt hoàn thiện phía thiết bị
                _, ng, _, mat = _huong(wt, {"xy": [(c["bb"][0] + c["bb"][2]) / 2, (c["bb"][1] + c["bb"][3]) / 2]})
                m[ng] = mat + (dx, dy)[ng]
            r["diem"] = [[round(v, 1) for v in h["p"]], [round(h["p"][0], 1), round(h["p"][1], 1), round(z, 1)]]
            r["ra_mat_tuong"] = [round(m[0], 1), round(m[1], 1), round(z, 1)]          # co ren của đầu chờ quay về điểm này
            r["vuong"] = _vuong(kq, r)
        ra_ds.append(r)
    con = [{"he": he, "xy": [round(v, 1) for v in h["xy"]], "tuyen": h["tuyen"]} for he, ds in ho.items() for j, h in enumerate(ds) if (he, j) not in dung_h]
    return {"dau_cho": ra_ds, "thieu": thieu, "dau_ong_chua_ro": con}


def _vuong(kq, r):
    """Ống đứng thả từ trần xuống có đâm vào ống, ống gió khác nằm dưới nó không."""
    from shapely.geometry import Point, Polygon
    (x, y, z1), z0 = r["diem"][0], r["diem"][1][2]
    ra = []
    for o in kq["ong"]:
        if o["tuyen"] == r["tuyen"] and o["he"] == r["he"]:
            continue
        for a, b in zip(o["diem"], o["diem"][1:]):
            l2 = (b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2
            t = max(0.0, min(1.0, ((x - a[0]) * (b[0] - a[0]) + (y - a[1]) * (b[1] - a[1])) / l2)) if l2 else 0.0
            c = math.hypot(a[0] + (b[0] - a[0]) * t - x, a[1] + (b[1] - a[1]) * t - y) - (o["od"] + r["od"]) / 2 - o["bo"] - r["bo"]
            z = a[2] + (b[2] - a[2]) * t
            if c < 0 and z0 < z < z1 - r["od"] / 2:
                ra.append({"voi": o["tuyen"], "he": o["he"], "lan": round(-c)})
    for k in kq["khoi"]:
        if z0 < k["z"] < z1 and Polygon(k["hinh"]).distance(Point(x, y)) < r["od"] / 2 + r["bo"]:
            ra.append({"voi": k["id"], "he": k["he"]})
    return list({v["voi"]: v for v in ra}.values())


def dau_thoat(tl, ts=None):
    """Mỗi thiết bị phải có đường thoát: đối chiếu đầu ống bản vẽ với chi tiết, nêu trong tường, ngoài tường, qua sàn và chỗ thiếu."""
    b, N, ra, thieu = bang((ts or {}).get("chi_tiet")), {n["id"]: n for n in tl["nodes"]}, [], []
    for n in tl["nodes"]:
        if n["type"] != "thiet_bi" or not n.get("bb"):
            continue
        ma = n.get("ma") if isinstance(n.get("ma"), str) else "+".join(n.get("ma") or []) or n["id"]
        ct = b["thiet_bi"].get(n["loai"])
        if not ct:
            continue
        th, w = ct["thoat"], _tuong_ap(tl, n)
        dau = [N[e["to"]] for e in tl["edges"] if e["type"] == "thiet_bi_noi_dau_ong" and e["from"] == n["id"]]
        if th["vi_tri"] == "pheu":
            f = sorted((_cach_bb(n["bb"], p["xy"]), p.get("ma")) for p in tl["nodes"] if p["type"] == "pheu")
            (ra if f and f[0][0] <= 1500 else thieu).append({"thiet_bi": ma, "loai": n["loai"], "thoat": "phễu %s" % f[0][1] if f and f[0][0] <= 1500 else None, **({} if f and f[0][0] <= 1500 else {"ly_do": "không có phễu thu trong 1500 mm quanh sen"})})
            continue
        so = max(1, n.get("so_chau") or 1)
        for d in dau:
            od = {40: 42.0, 50: 60.0, 100: 114.0}.get(th["dn"], 60.0)
            vt, vi = _di(tl, d["xy"], od, w, b)
            r = {"thiet_bi": ma, "loai": n["loai"], "he": d["he"], "xy": d["xy"], "dn_chi_tiet": th["dn"], "vi_tri": vt if th["vi_tri"] in ("trong_tuong", "ngoai_tuong") else th["vi_tri"], "ly_do": vi, "ghi": th.get("ghi")}
            if th["vi_tri"] == "trong_tuong" and vt != "trong_tuong":
                r["nhac"] = "chi tiết đi âm tường nhưng %s" % vi
            if th.get("tuong") and w is not None:
                _, ng, chieu, mat = _huong(w, n)
                r["cach_tuong"] = round((d["xy"][ng] - mat) * chieu)
                if abs(r["cach_tuong"] - th["tuong"]) > 25:
                    r["nhac"] = "tim cách tường %d, chi tiết %d" % (r["cach_tuong"], th["tuong"])
            ra.append(r)
        if len(dau) < so:
            q = None
            if w is not None:
                doc, ng, chieu, mat = _huong(w, n)
                q = [0.0, 0.0]
                q[doc] = _tim_chau(n, doc)[len(dau)]
                q[ng] = mat + chieu * (th.get("tuong") or 0) if th["vi_tri"] != "trong_tuong" else mat - chieu * (w.get("be_day_mm") or 0) / 2
            thieu.append({"thiet_bi": ma, "loai": n["loai"], "he": th["he"], "dn": th["dn"], "vi_tri": th["vi_tri"], "ly_do": "bản vẽ có %d đầu thoát, cần %d" % (len(dau), so), "de_nghi_xy": q and [round(v, 1) for v in q]})
    return {"thoat": ra, "thieu": thieu}


def ong_dung(dc):
    """Đoạn đứng của đầu chờ, cùng khuôn với ống đã giải: vào mạng nước, mô hình 3D và lệnh dựng.
    Hai vòi trên cùng ống đứng (máy giặt, vòi rửa): ống xuống tới vòi thấp, gãy nút tại vòi cao để đặt tê."""
    nhom = {}
    for r in dc["dau_cho"]:
        if r.get("diem"):
            nhom.setdefault((r["he"], tuple(r["diem"][0])), []).append(r)
    ra = []
    for ds in nhom.values():
        ds.sort(key=lambda r: -r["cao_ffl"])
        tren = ds[0]["diem"][0]
        for r in ds:
            ra.append({"id": "cho-%s-%s-%d" % (r["thiet_bi"], r["he"], r["cao_ffl"]), "tuyen": r["tuyen"], "he": r["he"], "dn": r["dn"], "od": r["od"], "bo": r["bo"], "nhom": r["he"], "diem": [tren, r["diem"][1]], "dau_cho": r["thiet_bi"], "cao_ffl": r["cao_ffl"]})
            tren = r["diem"][1]
    return ra
