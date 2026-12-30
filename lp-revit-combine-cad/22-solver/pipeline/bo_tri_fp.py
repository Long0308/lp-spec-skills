# -*- coding: utf-8 -*-
"""Bố trí ống chữa cháy một căn từ đầu chờ và vị trí đầu phun: dời cả ống chính, nhánh để không cắt ống gió, thiết bị; rồi mới tới ngắn và ít co.

Luật: ống không chạy trên hàng đầu phun rồi cắm thẳng xuống. Nhánh có từ hai đầu phun trở lên chạy song song, cách hàng đầu phun `lech` (200), rẽ ngang ra
từng đầu. Đầu phun lẻ thì nhánh đi thẳng tới, hoặc rẽ ngang từ nhánh bên cạnh. Cỡ ống theo số đầu phun phía sau (NFPA 13, ống thép): 2 → DN25, 3 → 32, 5 → 40, 10 → 50.
"""
import itertools
import math

from shapely.geometry import LineString

CO = [(2, 25, 33.7), (3, 32, 42.4), (5, 40, 48.3), (10, 50, 60.3), (20, 65, 76.1)]
GIA = {"cat": 8000.0, "sat": 400.0, "nut": 300.0, "lech": 0.3, "roi_dau_cho": 2500.0}      # đường thẳng từ đầu chờ còn trống thì giữ, không bẻ để ngắn hơn


def co(n):
    return next(((dn, od) for m, dn, od in CO if n <= m), CO[-1][1:])


def bo_tri(dau_cho, dau_phun, khoi, lech=200.0, khe=50.0, giu_thang=False, chinh=None):
    """dau_cho (x, y); dau_phun [(x, y)]; khoi [đa giác shapely]. → {"doan": [(dn, od, a, b)], "cat": số chỗ còn cắt, "chinh": v, "nhanh": [...]}.
    Ống chính đi theo trục dài hơn của cụm đầu phun tính từ đầu chờ (u), nhánh vuông góc (v)."""
    k = 0 if max(abs(p[0] - dau_cho[0]) for p in dau_phun) >= max(abs(p[1] - dau_cho[1]) for p in dau_phun) else 1
    uv = lambda p: (p[k], p[1 - k])
    xy = lambda u, v: (u, v) if k == 0 else (v, u)
    g0, H = uv(dau_cho), sorted(uv(p) for p in dau_phun)
    nho = {}

    def gia(a, b, r=17.0):
        """Phạt theo số khối bị cắt; chạy sát mép dưới khe cũng phạt."""
        if math.dist(a, b) < 1:
            return 0.0
        m = (round(a[0]), round(a[1]), round(b[0]), round(b[1]))
        if m not in nho:
            L = LineString([xy(*a), xy(*b)])
            nho[m] = sum(GIA["cat"] if g.distance(L) < r else GIA["sat"] if g.distance(L) < r + khe else 0.0 for g in khoi)
        return nho[m]
    cot = []
    for h in H:                                                # hàng đầu phun cùng một u
        if cot and abs(h[0] - cot[-1][0][0]) <= 150:
            cot[-1].append(h)
        else:
            cot.append([h])
    mep = sorted({round(t, 1) for g in khoi for lo, hi in [(uv(g.bounds[:2])[1], uv(g.bounds[2:])[1])] for t in (lo - khe - 31, hi + khe + 31)})
    vs = [float(chinh)] if chinh is not None else [g0[1]] + ([] if giu_thang else [v for v in mep if 100 < abs(v - g0[1]) < 2000])
    tot = None
    for v0 in vs:
        # nhánh riêng cho từng hàng: u tốt nhất và giá
        rieng = []
        for c in cot:
            ds = [0.0] if len(c) == 1 else []
            ds += [s * d for d in range(int(lech), 1001, 100) for s in (1, -1)]
            ung = []
            for d in ds:
                u = c[0][0] + d
                xa = max((h[1] for h in c), key=lambda v: abs(v - v0))
                g = gia((u, v0), (u, xa)) + abs(xa - v0) + GIA["lech"] * abs(d) + GIA["nut"]
                g += sum(gia((u, h[1]), h) + abs(d) + (GIA["nut"] if d else 0) for h in c)
                ung.append((g, abs(d), u))
            rieng.append(min(ung))
        for chon in itertools.product((0, 1), repeat=len(cot)):      # 1: hàng này rẽ ngang từ nhánh khác, không có nhánh riêng
            if all(chon) or any(x and len(c) > 1 for x, c in zip(chon, cot)):
                continue
            nh = [(rieng[i][2], list(cot[i])) for i, x in enumerate(chon) if not x]
            g = sum(rieng[i][0] for i, x in enumerate(chon) if not x)
            for i, x in enumerate(chon):
                if x:
                    h = cot[i][0]
                    ds = []
                    for j, (u, hs) in enumerate(nh):
                        xa = max((q[1] for q in hs), key=lambda v: abs(v - v0))
                        them = max(0.0, abs(h[1] - v0) - abs(xa - v0)) if (h[1] - v0) * (xa - v0) >= 0 else abs(h[1] - v0)
                        ds.append((gia((u, h[1]), h) + abs(u - h[0]) + them + (gia((u, xa), (u, h[1])) if them else 0) + GIA["nut"], j))
                    gg, j = min(ds)
                    if abs(nh[j][0] - h[0]) < lech - 1:
                        gg += 1e6
                    g += gg
                    nh[j][1].append(h)
            us = [u for u, _ in nh]
            chinh = gia((g0[0], v0), (min(us), v0)) + gia((min(us), v0), (max(us), v0)) + max(us + [g0[0]]) - min(us + [g0[0]])
            g += chinh + (GIA["roi_dau_cho"] + abs(v0 - g0[1]) + gia(g0, (g0[0], v0)) if v0 != g0[1] else 0)
            if tot is None or g < tot[0]:
                tot = (g, v0, nh)
    v0, nh = tot[1], tot[2]
    nh = sorted(nh, key=lambda n: abs(n[0] - g0[0]))
    ra, con = [], sum(len(h) for _, h in nh)

    def them(n, a, b):
        if math.dist(a, b) > 1:
            ra.append((*co(n), xy(*a), xy(*b)))
    p = g0
    if v0 != g0[1]:
        q = (g0[0] + math.copysign(150.0, nh[0][0] - g0[0]), g0[1])      # ra khỏi đầu chờ một đoạn rồi mới bẻ
        them(con, p, q)
        them(con, q, (q[0], v0))
        p = (q[0], v0)
    for u, hs in nh:
        them(con, p, (u, v0))
        p = (u, v0)
        con -= len(hs)
        for s in (1, -1):
            ds = sorted((h for h in hs if (h[1] - v0) * s > 0), key=lambda h: abs(h[1] - v0))
            t, n = (u, v0), len(ds)
            for h in ds:
                them(n, t, (u, h[1]))
                them(1, (u, h[1]), h)
                t, n = (u, h[1]), n - 1
    cat = sum(any(g.distance(LineString([a, b])) < od / 2 for g in [x]) for x in khoi for _, od, a, b in ra)
    return {"gia": tot[0], "doan": ra, "cat": cat, "chinh": round(v0, 1), "nhanh": [(round(u, 1), len(h)) for u, h in nh]}


def cho_thu(f, khoi, buoc=100.0, rong=1500.0, so=12):
    """Vị trí ống chính khác để thử khi cách rẻ nhất trên mặt bằng làm hệ khác hết cao độ: quét hai phía đầu chờ, rẻ trước, cách nhau từ một bước."""
    dc, dp = tuple(f["dau_cho"][:2]), [tuple(p[:2]) for p in f["dau_phun"]]
    k = 0 if max(abs(p[0] - dc[0]) for p in dp) >= max(abs(p[1] - dc[1]) for p in dp) else 1
    v0 = dc[1 - k]
    n = int(rong // buoc)
    ds = sorted((bo_tri(dc, dp, khoi, float(f.get("lech", 200)), chinh=v0 + i * buoc)["gia"], abs(i), v0 + i * buoc) for i in range(-n, n + 1) if i)
    return [v for _, _, v in ds[:so]]


def ap_dung(tl, ts, khoi, giu_thang=False, chinh=None):
    """Bản sao tệp căn, thay tuyến chữa cháy của CAD. ts["fp"] = {"dau_cho": [x, y], "dau_phun": [[x, y], ...], "lech": 200} theo hệ trục không gian."""
    f = ts.get("fp")
    if not f:
        return tl, None
    import json
    dx, dy = ts.get("doi_khong_gian", [0.0, 0.0])
    r = bo_tri(tuple(f["dau_cho"][:2]), [tuple(p[:2]) for p in f["dau_phun"]], khoi, float(f.get("lech", 200)), giu_thang=giu_thang, chinh=chinh if chinh is not None else f.get("chinh"))
    tl = json.loads(json.dumps(tl))
    he = ("SPK", "FP")
    mau = next((t for t in tl["khoang_ho"]["tuyen"] if t["he"] in he), {"he": "SPK", "bo_mon": "CHUA_CHAY", "am_nen": False})
    nut = next((n for n in tl["nodes"] if n["type"] == "doan_tuyen" and n["he"] in he), {"type": "doan_tuyen", "he": mau["he"], "am_nen": False})
    tl["khoang_ho"]["tuyen"] = [t for t in tl["khoang_ho"]["tuyen"] if t["he"] not in he]
    tl["nodes"] = [n for n in tl["nodes"] if n.get("he") not in he or n["type"] not in ("doan_tuyen", "cho_xuyen_tuong")]
    theo = {}
    for i, (dn, od, a, b) in enumerate(r["doan"]):
        a, b, ma = [a[0] - dx, a[1] - dy], [b[0] - dx, b[1] - dy], "fp-%d" % i
        t = theo.setdefault(dn, {**mau, "ten": "SPK DN%d" % dn, "dn": dn, "od_mm": od, "od_nguon": "ống thép theo DN", "tim": []})
        t["tim"].append({"id": ma, "a": a, "b": b, "z": None})
        tl["nodes"].append({**nut, "id": ma, "a": a, "b": b, "dai_mm": round(math.dist(a, b), 1), "tuyen": t["ten"], "dn_thiet_ke": dn})
    tl["khoang_ho"]["tuyen"] += theo.values()
    v = f["dau_cho"][1 if abs(r["chinh"] - f["dau_cho"][1]) <= abs(r["chinh"] - f["dau_cho"][0]) else 0]
    return tl, {**{k: r[k] for k in ("cat", "chinh", "nhanh")}, "thang_tu_dau_cho": abs(r["chinh"] - v) < 1}
