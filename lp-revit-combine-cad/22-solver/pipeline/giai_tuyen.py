# -*- coding: utf-8 -*-
"""Tìm tuyến trên mặt bằng TOP: nối hai điểm (đầu chờ ↔ máy, trục), và gỡ đoạn ống còn sát hoặc chồng ống khác sau khi chia làn.

Lưới thoát: chỉ xét các đường đứng, ngang đi qua hai đầu và qua đúng vị trí "mép cách mép = khe" của từng ống, tường, cột. Trên lưới đó Dijkstra
có trạng thái hướng: giá = mét + mỗi co + mỗi chỗ cắt ống khác + xuyên tường vuông góc; chạy dọc trong tường, trong cột, hoặc sát ống khác dưới khe
thì tính phạt theo mm nên luôn có lời giải và chỗ chưa đạt hiện ra bằng số. Ống tự chảy: mỗi góc 90° vát thành hai lơi 45°.
"""
import heapq
import math

import numpy as np

GIA = {"co": 450.0, "cat": 120.0, "tuong": 80.0, "phat_sat": 40.0, "phat_cam": 25.0, "phat_doc_tuong": 60.0, "vuon": 1500.0, "vat_45": 150.0}
KHE_TOP = 50.0
HANG = {"SP": 0, "WP": 0, "RP": 0, "VP": 0.5, "CD": 1, "SA": 2, "RA": 2, "CHWS": 3, "CHWR": 3, "TE": 4, "FA": 4, "EA": 4, "SPK": 5, "FP": 5, "HWR": 6, "HW": 6, "HWS": 6, "PW": 7, "CW": 7}


def ban(d):
    """Nửa bề rộng ngoài trên mặt bằng, kể bảo ôn."""
    return d["od"] / 2 + d["bo"]


def _huong(a, b):
    """0 = ngang (theo x), 1 = đứng (theo y), None = xiên."""
    dx, dy = abs(b[0] - a[0]), abs(b[1] - a[1])
    return 0 if dy <= 0.09 * dx else 1 if dx <= 0.09 * dy else None


def sat_nhau(p, q, khe=KHE_TOP):
    """Hai đoạn song song trên mặt bằng gần nhau dưới khe: (khe hở mép–mép, dài chung) hoặc None."""
    ux, uy = p["b"][0] - p["a"][0], p["b"][1] - p["a"][1]
    vx, vy = q["b"][0] - q["a"][0], q["b"][1] - q["a"][1]
    lu, lv = math.hypot(ux, uy), math.hypot(vx, vy)
    if lu < 1 or lv < 1 or abs(ux * vy - uy * vx) > 0.09 * lu * lv:
        return None
    ux, uy = ux / lu, uy / lu
    t = sorted((c[0] - p["a"][0]) * ux + (c[1] - p["a"][1]) * uy for c in (q["a"], q["b"]))
    chung = min(lu, t[1]) - max(0.0, t[0])
    n = abs((q["a"][0] + q["b"][0] - 2 * p["a"][0]) / 2 * -uy + (q["a"][1] + q["b"][1] - 2 * p["a"][1]) / 2 * ux)
    ho = n - ban(p) - ban(q)
    return (ho, chung) if chung > 30 and ho < khe - 0.5 else None


def mat_top(doan, truc=(), khe=KHE_TOP, quanh=700.0, cong=(), quanh_cong=350.0, chi=None):
    """Mọi cặp khác hệ song song dưới khe. Để riêng: cặp trong vùng quanh trục (cụm trục hẹp hơn khe), và hai ống nước lạnh rời máy trên dưới cùng trục ở cổng máy."""
    ra, gan = [], []
    for i, p in enumerate(doan):
        for q in doan[i + 1:]:
            if p["he"] == q["he"] or chi is not None and p["id"] not in chi and q["id"] not in chi:
                continue
            s = sat_nhau(p, q, khe)
            if s:
                L = math.dist(p["a"], p["b"])                  # chỉ miễn đúng phần nằm trong vùng quanh trục, cổng máy; phần chồng thò ra ngoài vẫn tính
                u = [(p["b"][k] - p["a"][k]) / L for k in (0, 1)]
                t = sorted((c[0] - p["a"][0]) * u[0] + (c[1] - p["a"][1]) * u[1] for c in (q["a"], q["b"]))
                t0, t1 = max(0.0, t[0]), min(L, t[1])
                n = max(1, int((t1 - t0) // 20))
                ngoai = 0.0
                for j in range(n):
                    m = [p["a"][k] + u[k] * (t0 + (t1 - t0) * (j + 0.5) / n) for k in (0, 1)]
                    if all(math.dist(m, x["xy"]) >= quanh for x in truc) and all(math.dist(m, c) >= quanh_cong for c in cong):
                        ngoai += (t1 - t0) / n
                (ra if ngoai > 30 else gan).append({"a": p["id"], "b": q["id"], "ten": "%s × %s" % (p["tuyen"], q["tuyen"]), "ho_mm": round(s[0], 1), "dai_mm": round(ngoai if ngoai > 30 else s[1])})
    return ra, gan


def tach_ngoai_le(con, gan, ngoai_le):
    """ngoai_le = [[tuyến, tuyến, lý do]]: cặp do vị trí thiết bị cố định theo thiết kế, người đã duyệt. Không có lý do thì không nhận."""
    bo = {frozenset(x[:2]): x[2] for x in ngoai_le if len(x) > 2 and x[2]}
    k = lambda h: frozenset(h["ten"].split(" × "))
    return [h for h in con if k(h) not in bo], gan, [{**h, "ly_do": bo[k(h)]} for h in con if k(h) in bo]


class BanDo:
    def __init__(self, tuong=(), cam=(), gia=None):
        self.tuong, self.cam, self.gia = list(tuong), list(cam), {**GIA, **(gia or {})}      # hộp (x0, y0, x1, y1)

    def tim(self, a, b, r, ong, khe=KHE_TOP):
        """a, b điểm; r nửa bề rộng ngoài; ong = đoạn phải né. → (điểm gãy, giá) hoặc None."""
        g = self.gia
        X, Y = {a[0], b[0], (a[0] + b[0]) / 2}, {a[1], b[1], (a[1] + b[1]) / 2}
        x0, x1 = min(a[0], b[0]) - g["vuon"], max(a[0], b[0]) + g["vuon"]
        y0, y1 = min(a[1], b[1]) - g["vuon"], max(a[1], b[1]) + g["vuon"]
        for h in self.tuong + self.cam:
            if h[0] < x1 and h[2] > x0 and h[1] < y1 and h[3] > y0:
                X |= {h[0] - r - 20, h[2] + r + 20}
                Y |= {h[1] - r - 20, h[3] + r + 20}
        gan = [o for o in ong if min(o["a"][0], o["b"][0]) < x1 and max(o["a"][0], o["b"][0]) > x0 and min(o["a"][1], o["b"][1]) < y1 and max(o["a"][1], o["b"][1]) > y0]
        for o in gan:
            k, w = _huong(o["a"], o["b"]), r + ban(o) + khe
            if k == 1:
                X |= {o["a"][0] - w, o["a"][0] + w}
            elif k == 0:
                Y |= {o["a"][1] - w, o["a"][1] + w}
        def gon(s, u, v, giu):
            c = sorted(t for t in s if u <= t <= v)
            return [t for i, t in enumerate(c) if t in giu or i == 0 or t - c[i - 1] > 0.5]
        X, Y = np.array(gon(X, x0, x1, (a[0], b[0])), float), np.array(gon(Y, y0, y1, (a[1], b[1])), float)
        nx, ny = len(X), len(Y)
        H, V = np.diff(X)[:, None].repeat(ny, 1), np.diff(Y)[None, :].repeat(nx, 0)      # H[i, j]: (i, j)→(i+1, j) · V[i, j]: (i, j)→(i, j+1)

        def chong(u, v, c, d):
            return np.clip(np.minimum(v, d) - np.maximum(u, c), 0, None)
        for h, phat in [(h, None) for h in self.tuong] + [(h, g["phat_cam"]) for h in self.cam]:
            tx, ty = chong(X[:-1], X[1:], h[0], h[2]), chong(Y[:-1], Y[1:], h[1], h[3])
            iy, ix = (Y > h[1] - r) & (Y < h[3] + r), (X > h[0] - r) & (X < h[2] + r)
            rong, cao = h[2] - h[0], h[3] - h[1]
            if phat is not None:
                H += tx[:, None] * iy * phat
                V += ty[None, :] * ix[:, None] * phat
            else:                                              # tường: xuyên theo bề dày được, chạy dọc trong tường thì không
                H += (tx[:, None] * iy) * (g["phat_doc_tuong"] if rong > cao else g["tuong"] / max(rong, 1))
                V += (ty[None, :] * ix[:, None]) * (g["phat_doc_tuong"] if cao >= rong else g["tuong"] / max(cao, 1))
        for o in gan:
            k, w = _huong(o["a"], o["b"]), r + ban(o) + khe
            u, v = sorted((o["a"][0], o["b"][0])), sorted((o["a"][1], o["b"][1]))
            if k == 0:
                H += chong(X[:-1], X[1:], u[0], u[1])[:, None] * (np.abs(Y - o["a"][1]) < w - 0.6) * g["phat_sat"]
                V += ((Y[:-1] <= o["a"][1]) & (Y[1:] > o["a"][1]))[None, :] * ((X > u[0]) & (X < u[1]))[:, None] * g["cat"]
            elif k == 1:
                V += chong(Y[:-1], Y[1:], v[0], v[1])[None, :] * (np.abs(X - o["a"][0]) < w - 0.6)[:, None] * g["phat_sat"]
                H += ((X[:-1] <= o["a"][0]) & (X[1:] > o["a"][0]))[:, None] * ((Y > v[0]) & (Y < v[1]))[None, :] * g["cat"]
        s, e = (int(np.argmin(abs(X - a[0]))), int(np.argmin(abs(Y - a[1])))), (int(np.argmin(abs(X - b[0]))), int(np.argmin(abs(Y - b[1]))))
        H, V = H.tolist(), V.tolist()
        q, xa, tu = [(0.0, s[0], s[1], k) for k in (0, 1)], {(s[0], s[1], k): 0.0 for k in (0, 1)}, {}
        dich = None
        while q:
            c, i, j, k = heapq.heappop(q)
            if c > xa[(i, j, k)] + 1e-9:
                continue
            if (i, j) == e:
                dich = (i, j, k)
                break
            for ii, jj, kk, w in ((i + 1, j, 0, H[i][j] if i + 1 < nx else None), (i - 1, j, 0, H[i - 1][j] if i else None), (i, j + 1, 1, V[i][j] if j + 1 < ny else None), (i, j - 1, 1, V[i][j - 1] if j else None)):
                if w is None:
                    continue
                cc, t = c + w + (g["co"] if kk != k else 0), (ii, jj, kk)
                if cc < xa.get(t, math.inf) - 1e-9:
                    xa[t], tu[t] = cc, (i, j, k)
                    heapq.heappush(q, (cc, *t))
        if dich is None:
            return None
        P, t = [], dich
        while t:
            P.append((float(X[t[0]]), float(Y[t[1]])))
            t = tu.get(t)
        P.reverse()
        P[0], P[-1] = (float(a[0]), float(a[1])), (float(b[0]), float(b[1]))
        ra = [P[0]]
        for u, m, v in zip(P, P[1:], P[2:]):
            if abs((m[0] - u[0]) * (v[1] - m[1]) - (m[1] - u[1]) * (v[0] - m[0])) > 1:
                ra.append(m)
        ra.append(P[-1])
        return ra, xa[dich]


def vat_goc(P, c=150.0):
    """Mỗi góc 90° thành hai lơi 45° (đoạn xiên giữa hai lơi); đoạn ngắn thì vát nhỏ lại."""
    ra = [P[0]]
    for i in range(1, len(P) - 1):
        a, m, b = P[i - 1], P[i], P[i + 1]
        la, lb = math.dist(a, m), math.dist(m, b)
        k = min(c, la * 0.45, lb * 0.45)
        ra += [tuple(m[t] + (a[t] - m[t]) * k / la for t in (0, 1)), tuple(m[t] + (b[t] - m[t]) * k / lb for t in (0, 1))]
    return ra + [P[-1]]


def noi_them(noi, doan, bd, bao_on, tu_chay=("CD",)):
    """noi = [{ten, he, od, dn, tu, den, (rong, cao)}] → đoạn mới, theo hạng (tự chảy trước). Ống sau né ống trước."""
    ra, bao = [], []
    for n in sorted(noi, key=lambda n: (HANG.get(n["he"], 5), n["ten"])):
        r = (n.get("rong") or n["od"]) / 2 + float(bao_on.get(n["he"], 0))
        kq = bd.tim(tuple(n["tu"][:2]), tuple(n["den"][:2]), r, doan + ra)
        if kq is None:
            bao.append(n["ten"])
            continue
        P = vat_goc(kq[0], bd.gia["vat_45"]) if n["he"] in tu_chay else kq[0]
        for i, (a, b) in enumerate(zip(P, P[1:])):
            if math.dist(a, b) > 1:
                ra.append({"id": "%s#%d" % (n["ten"], i), "tuyen": n["ten"], "he": n["he"], "dn": n.get("dn"), "od": float(n.get("rong") or n["od"]), "cao": n.get("cao"), "bo": float(bao_on.get(n["he"], 0)), "a": a, "b": b, "tu_tim": True})
    return ra, bao


def _xuoi_dong(doan, truc, he, no=30.0):
    """{id đoạn: (đầu trên dòng, đầu dưới dòng)} của một hệ thoát, theo quãng đường về trục cùng hệ gần nhất."""
    ds = [d for d in doan if d["he"] == he]
    nut = []

    def so(p):
        for i, q in enumerate(nut):
            if math.dist(p, q) <= no:
                return i
        nut.append(p)
        return len(nut) - 1
    dau = {d["id"]: (so(d["a"]), so(d["b"])) for d in ds}
    xa = {i: 0.0 for i, p in enumerate(nut) if any(t["he"] == he and math.dist(p, t["xy"]) < 100 for t in truc)}
    q = [(0.0, i) for i in xa]
    while q:
        c, i = heapq.heappop(q)
        if c > xa[i]:
            continue
        for u, v in dau.values():
            if i in (u, v):
                j = v if u == i else u
                w = c + math.dist(nut[i], nut[j])
                if w < xa.get(j, math.inf) - 1e-9:
                    xa[j] = w
                    heapq.heappush(q, (w, j))
    return {d["id"]: (d["a"], d["b"]) if xa[dau[d["id"]][0]] > xa[dau[d["id"]][1]] else (d["b"], d["a"]) for d in ds if dau[d["id"]][0] in xa and dau[d["id"]][1] in xa}


def so_co(doan, no=5.0):
    """Số chỗ gãy hướng giữa hai đoạn cùng tuyến nối đầu với đầu."""
    n = 0
    for i, p in enumerate(doan):
        for q in doan[i + 1:]:
            if p["tuyen"] == q["tuyen"] and min(math.dist(u, v) for u in (p["a"], p["b"]) for v in (q["a"], q["b"])) < no:
                ux, uy, vx, vy = p["b"][0] - p["a"][0], p["b"][1] - p["a"][1], q["b"][0] - q["a"][0], q["b"][1] - q["a"][1]
                n += abs(ux * vy - uy * vx) > 0.09 * math.hypot(ux, uy) * math.hypot(vx, vy)
    return n


def noi_thang(doan, bay, truc, chan_y=1.6):
    """Ống ra của phễu có bẫy đang vòng (chạy ngược chiều về trục rồi quay lại): xoay bẫy cho ống đi một mạch thẳng 45° xuôi dòng vào ống chính cùng hệ.
    Chỉ nhận khi vừa ngắn hơn vừa ít co hơn, và từ đuôi bẫy tới tim ống chính còn đủ chỗ lắp chân Y (chan_y × đường kính ống chính)."""
    doan, ghi = list(doan), []
    for y in bay:
        F, D = y["xy"], y.get("duoi")
        dau = D and next((d for d in doan if d["he"] == y["he"] and min(math.dist(d["a"], D), math.dist(d["b"], D)) < 5), None)
        if not dau:
            continue
        chuoi, P = [dau], [D, dau["b"] if math.dist(dau["a"], D) < 5 else dau["a"]]
        while True:                                            # theo ống xuôi dòng tới chỗ nhập ống khác
            ke = [d for d in doan if d not in chuoi and d["he"] == dau["he"] and min(math.dist(d["a"], P[-1]), math.dist(d["b"], P[-1])) < 5]
            if len(ke) != 1 or ke[0]["tuyen"] != dau["tuyen"]:
                break
            chuoi.append(ke[0])
            P.append(ke[0]["b"] if math.dist(ke[0]["a"], P[-1]) < 5 else ke[0]["a"])
        bk, cu = math.dist(F, D), sum(math.dist(p, q) for p, q in zip([F] + P, P))
        tot, xd = None, _xuoi_dong([d for d in doan if d not in chuoi], truc, dau["he"])
        for i, (tr, du) in xd.items():
            o = next(d for d in doan if d["id"] == i)
            L = math.dist(tr, du)
            if o["tuyen"] == dau["tuyen"] or L < 1 or o["od"] < dau["od"]:
                continue
            u = [(du[k] - tr[k]) / L for k in (0, 1)]
            s = (F[0] - tr[0]) * u[0] + (F[1] - tr[1]) * u[1]
            c = math.dist(F, [tr[k] + u[k] * s for k in (0, 1)])
            dai = c * math.sqrt(2)
            if not (o["od"] <= s + c <= L - o["od"]) or dai < bk + chan_y * o["od"] or dai > cu - 100:
                continue
            if tot is None or dai < tot[0]:
                tot = (dai, [tr[k] + u[k] * (s + c) for k in (0, 1)], o)
        if tot is None or len(P) < 3:
            continue
        dai, X, o = tot
        nhap = next((v for d in doan if d not in chuoi and d["he"] == dau["he"] and _tren(P[-1], d["a"], d["b"]) < 30 for v in [xd.get(d["id"])] if v and math.dist(v[1], P[-1]) > 30), None)
        if nhap is None or ((P[1][0] - P[0][0]) * (nhap[1][0] - nhap[0][0]) + (P[1][1] - P[0][1]) * (nhap[1][1] - nhap[0][1])) > -0.5 * math.dist(P[0], P[1]) * math.dist(*nhap):
            continue                                           # ống ra không chạy ngược chiều ống chính: giữ đúng bản vẽ
        E = tuple(F[k] + (X[k] - F[k]) * bk / dai for k in (0, 1))
        nua = [{**o, "id": o["id"] + "~t0", "b": tuple(X)}, {**o, "id": o["id"] + "~t1", "a": tuple(X)}]
        doan = [d for d in doan if d not in chuoi and d is not o] + nua + [{**dau, "id": dau["id"] + "~t", "a": E, "b": tuple(X)}]
        y["duoi"] = E
        ghi.append({"pheu": y.get("ma"), "tuyen": dau["tuyen"], "vao": o["tuyen"], "duoi_bay_moi": [round(v, 1) for v in E], "tai": [round(v, 1) for v in X], "dai_cu_mm": round(cu), "dai_moi_mm": round(dai)})
    return doan, ghi


def dau_vao(doan, gan=600.0, no=30.0):
    """Đầu ống hở nằm trong cụm từ ba hệ nước trở lên: chỗ ống từ hành lang vào căn. Đầu ở thiết bị chỉ có một, hai hệ."""
    ho = [(d["he"], d[e]) for d in doan if d["he"] in HE_NUOC for e in ("a", "b") if not any(o is not d and o["he"] == d["he"] and _tren(d[e], o["a"], o["b"]) < no for o in doan)]
    return [p for _, p in ho if len({h for h, q in ho if math.dist(p, q) < gan}) >= 3]


def _dich(doan, d, k, c, no=30.0, vao=(), truc=()):
    """Dời song song đoạn d tới toạ độ c theo trục k; đầu ống nối, tê trên thân trượt theo. None khi có đầu nào không theo được mà không thêm co."""
    thay = {}

    def giao(o, p):                                            # chỗ đường mới gặp ống o; ống nối ở góc được dài thêm ra
        t = o["b"][k] - o["a"][k]
        if abs(t) <= 1:
            return None
        w = (c - o["a"][k]) / t
        thang = abs(o["b"][1 - k] - o["a"][1 - k]) < 5
        if not (thang and min(math.dist(o["a"], p), math.dist(o["b"], p)) < no) and not -1e-6 <= w <= 1 + 1e-6:      # ở góc: dài thêm, ngắn lại, hay sang phía bên kia đều được
            return None
        q = [0.0, 0.0]
        q[k], q[1 - k] = c, o["a"][1 - k] + (o["b"][1 - k] - o["a"][1 - k]) * w
        return tuple(q)
    cung = [o for o in doan if o is not d and o["he"] == d["he"]]
    moi = {}
    for ten in ("a", "b"):
        p = d[ten]
        ke = [o for o in cung if _tren(p, o["a"], o["b"]) < no]
        q = next((q for q in (giao(o, p) for o in ke) if q), None)
        if not ke and any(math.dist(p, v) < 1 for v in vao):   # đầu từ hành lang vào: trượt được, đầu ở thiết bị thì không
            q = (c, p[1]) if k == 0 else (p[0], c)
        if q is None:
            return None
        moi[ten] = q
        thang = [o for o in ke if min(math.dist(o["a"], p), math.dist(o["b"], p)) < no]
        for o in thang:
            dau = min((o["a"], o["b"]), key=lambda x: math.dist(x, p))      # co, tê: đầu ống nối trượt theo; đầu đang cắm vào trục đứng thì giữ nguyên
            if len(thang) > 1 or not any(math.dist(dau, x["xy"]) < 100 for x in truc):
                thay[(o["id"], "a" if math.dist(o["a"], p) < math.dist(o["b"], p) else "b")] = q
    if (moi["b"][1 - k] - moi["a"][1 - k]) * (d["b"][1 - k] - d["a"][1 - k]) <= 0:
        return None
    for o in cung:                                             # nhánh nhập vào thân: kéo dài hoặc thu ngắn, không được đảo chiều
        for e, f in (("a", "b"), ("b", "a")):
            if (o["id"], e) in thay or _tren(o[e], d["a"], d["b"]) >= no or min(math.dist(o[e], d["a"]), math.dist(o[e], d["b"])) < no:
                continue
            if abs(o["b"][1 - k] - o["a"][1 - k]) > 5 or (c - o[f][k]) * (o[e][k] - o[f][k]) <= 0 or not min(moi["a"][1 - k], moi["b"][1 - k]) <= o[e][1 - k] <= max(moi["a"][1 - k], moi["b"][1 - k]):
                return None
            q = list(o[e])
            q[k] = c
            thay[(o["id"], e)] = tuple(q)
    ra = [{**d, **moi} if o is d else {**o, **{e: thay[(o["id"], e)] for e in ("a", "b") if (o["id"], e) in thay}} if (o["id"], "a") in thay or (o["id"], "b") in thay else o for o in doan]
    ra = [o for o in ra if math.dist(o["a"], o["b"]) > 1]
    dai_cu = {o["id"]: math.dist(o["a"], o["b"]) for o in doan}
    if any(o["he"] == d["he"] and math.dist(o["a"], o["b"]) < min(2.6 * o["od"], dai_cu[o["id"]] - 1) for o in ra):
        return None                                            # khúc còn lại ngắn hơn hai co liền nhau: không lắp được
    return ra


def _vuong_cam(d, cam, tuong):
    """Đoạn đi qua cột, hoặc chạy dọc trong tường quá bề dày tường."""
    n = 0
    for h, la_tuong in [(h, False) for h in cam] + [(h, True) for h in tuong]:
        u = min(max(d["a"][0], d["b"][0]), h[2]) - max(min(d["a"][0], d["b"][0]), h[0])
        v = min(max(d["a"][1], d["b"][1]), h[3]) - max(min(d["a"][1], d["b"][1]), h[1])
        if u >= 0 and v >= 0 and (not la_tuong or max(u, v) > min(h[2] - h[0], h[3] - h[1]) + 50):
            n += 1
    return n


def truot(doan, truc, khoa=("SP", "WP", "RP", "CD"), khe=KHE_TOP, cong=(), cot=(), xa=600.0, cam=(), tuong=(), rong=6):
    """Đoạn còn sát, chồng hoặc đè ống đứng: dời song song chính nó hoặc đoạn nối liền nó, hai đầu trượt dọc ống nối vào. Ống vẫn thẳng, không thêm co.
    Chọn chỗ hết kẹt nhất, rồi ít co nhất, rồi dời ít nhất."""
    def do(ds, chi=None):                                      # chỗ quanh trục được miễn vẫn mang theo để tính điểm: không được dồn ống vào đó cho xong
        r, g = mat_top(ds, truc, khe, cong=cong, chi=chi)
        return r + xuyen_cot([d for d in ds if chi is None or d["id"] in chi], cot) + [{**x, "gan": True} for x in g]

    def dem(h):
        return sum("gan" not in x for x in h)

    def diem(ds, h):
        return dem(h) + len(cheo_cap(ds)), sum(x["dai_mm"] for x in h), so_co(ds)

    def buoc(ds, hong, goc):
        """Mọi cách dời một đoạn làm bớt kẹt: [(điểm, độ dời, đoạn mới, đoạn đã dời, chỗ kẹt)]."""
        ket, vao = {i for h in hong if "gan" not in h for i in (h["a"], h["b"])}, dau_vao(ds)
        ung = [d for d in ds if d["id"] in ket and d["he"] not in khoa]
        ung += [o for o in ds if o not in ung and o["he"] not in khoa and any(o["he"] == d["he"] and min(math.dist(p, q) for p in (o["a"], o["b"]) for q in (d["a"], d["b"])) < 30 for d in ung)]
        ra = []
        for d in ung:
            h = _huong(d["a"], d["b"])
            if h is None:
                continue
            k = 1 - h                                          # trục dời: ống đứng dời theo x, ống ngang dời theo y
            c0 = (d["a"][k] + d["b"][k]) / 2
            cs = {c["xy"][k] + v * (ban(d) + c["od"] / 2 + khe) for c in cot for v in (1, -1)}
            for o in ds:
                if o is not d and _huong(o["a"], o["b"]) == h:
                    cs |= {o["a"][k]} if o["he"] == d["he"] else {o["a"][k] + v * (ban(d) + ban(o) + khe) for v in (1, -1)}
                elif _huong(o["a"], o["b"]) == k and o["he"] != d["he"]:      # dừng trước đầu ống chạy vuông góc: đoạn nối của d hết chạy song song với nó
                    cs |= {o[e][k] + v * (ban(d) + khe) for e in ("a", "b") for v in (1, -1)}
            for c in cs:
                if not 1 < abs(c - c0) < xa:
                    continue
                thu = _dich(ds, d, k, c, vao=vao, truc=truc)
                if thu is None:
                    continue
                m = next(o for o in thu if o["id"] == d["id"])
                if _vuong_cam(m, cam, tuong) > _vuong_cam(d, cam, tuong) or len(xuyen_cot([m], cot, he=(d["he"],))) > len(xuyen_cot([d], cot, he=(d["he"],))) or any(o["he"] == d["he"] and o is not m and sat_nhau(m, o, 0.0) for o in thu):
                    continue
                cu = {o["id"]: o for o in ds}                  # chỉ tính lại cặp có đoạn vừa đổi
                doi, con = {o["id"] for o in thu if o is not cu[o["id"]]}, {o["id"] for o in thu}
                h2 = [x for x in hong if x["a"] in con and x["a"] not in doi and (x["b"] is None or x["b"] in con and x["b"] not in doi)]
                h2 += do(thu, doi)
                if dem(h2) > goc[0]:
                    continue
                e = diem(thu, h2)
                if e[0] <= goc[0]:                             # bằng nhau cũng giữ: dời ống này đẩy chỗ kẹt sang ống nhỏ hơn, bước sau dời tiếp ống đó
                    ra.append((e, abs(c - c0), thu, {"tuyen": d["tuyen"], "doan": d["id"], "doi_mm": round(c - c0, 1), "cap_truoc": goc[0], "cap_sau": e[0]}, h2))
        return ra
    hong = do(doan)
    tot = (diem(doan, hong), 0.0, list(doan), [], hong)
    chum, da = [tot], set()                                    # giữ vài phương án tốt nhất song song: chọn tham lam từng bước dễ dồn ống khác vào thế kẹt
    for _ in range(12):
        moi = [(e, tong + dai, thu, ghi + [g], h2) for goc, tong, ds, ghi, h in chum if goc[0] for e, dai, thu, g, h2 in buoc(ds, h, goc)]
        moi.sort(key=lambda x: (x[0], x[1]))
        chum = []
        for x in moi:
            dau = tuple(sorted((d["id"], round(d["a"][0]), round(d["a"][1]), round(d["b"][0]), round(d["b"][1])) for d in x[2]))
            if dau not in da and len(chum) < rong:
                da.add(dau)
                chum.append(x)
        if not chum:
            break
        tot = min([tot] + chum, key=lambda x: (x[0], x[1]))
        if not tot[0][0]:
            break
    return tot[2], tot[3]


HE_NUOC = ("PW", "CW", "HW", "HWS", "HWR")


def cheo_cap(doan, he=HE_NUOC, gan=450.0, no=30.0):
    """Cặp nhánh nước đi cùng nhau tới một thiết bị (hai đầu chờ gần nhau) phải song song: nhánh nào cắt nhánh kia là lỗi. Hai nhánh bất kỳ cắt nhau từ hai lần cũng là lỗi."""
    nhanh = []
    ds = [d for d in doan if d["he"] in he]
    for d in ds:
        for e, f in (("a", "b"), ("b", "a")):
            cung = [o for o in ds if o is not d and o["he"] == d["he"]]
            if any(_tren(d[e], o["a"], o["b"]) < no for o in cung):
                continue
            chuoi, p, ve_te = [d], d[f], False                 # từ đầu chờ đi ngược về chỗ nhập ống lớn hơn
            while True:
                ke = [o for o in ds if o not in chuoi and o["he"] == d["he"] and _tren(p, o["a"], o["b"]) < no]
                if len(ke) != 1 or min(math.dist(ke[0]["a"], p), math.dist(ke[0]["b"], p)) >= no or any(_tren(t, ke[0]["a"], ke[0]["b"]) < no and min(math.dist(t, ke[0]["a"]), math.dist(t, ke[0]["b"])) >= no for o in ds if o["he"] == d["he"] and o is not ke[0] for t in (o["a"], o["b"])):
                    ve_te = bool(ke)
                    break
                chuoi.append(ke[0])
                p = ke[0]["b"] if math.dist(ke[0]["a"], p) < no else ke[0]["a"]
            nhanh.append({"he": d["he"], "tuyen": d["tuyen"], "dau": d[e], "chuoi": chuoi, "ve_te": ve_te})
    ra = []
    for i, p in enumerate(nhanh):
        for q in nhanh[i + 1:]:
            if p["he"] == q["he"]:
                continue
            cat = [x for u in p["chuoi"] for v in q["chuoi"] for x in [_cat(u, v)] if x and all(math.dist(x, w) > no for w in (u["a"], u["b"], v["a"], v["b"]))]      # chạm đầu ống là mối nối, không phải cắt
            if len(cat) >= 2 or cat and p["ve_te"] and q["ve_te"] and math.dist(p["dau"], q["dau"]) < gan:
                ra.append({"ten": "%s × %s" % (p["tuyen"], q["tuyen"]), "so_lan_cat": len(cat), "tai": [[round(c, 1) for c in x] for x in cat], "thiet_bi_tai": [round(c, 1) for c in p["dau"]]})
    return ra


def _cat(p, q):
    ux, uy, vx, vy = p["b"][0] - p["a"][0], p["b"][1] - p["a"][1], q["b"][0] - q["a"][0], q["b"][1] - q["a"][1]
    D = ux * vy - uy * vx
    if abs(D) < 1e-6:
        return None
    wx, wy = q["a"][0] - p["a"][0], q["a"][1] - p["a"][1]
    s, t = (wx * vy - wy * vx) / D, (wx * uy - wy * ux) / D
    return (p["a"][0] + ux * s, p["a"][1] + uy * s) if 0 <= s <= 1 and 0 <= t <= 1 else None


def _tren(p, a, b):
    L2 = (b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2
    t = max(0.0, min(1.0, ((p[0] - a[0]) * (b[0] - a[0]) + (p[1] - a[1]) * (b[1] - a[1])) / L2)) if L2 else 0.0
    return math.dist(p, (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t))


def xoay_bay(doan, bay, truc, khe=KHE_TOP, cong=(), chan=50.0):
    """Ống ra của phễu có bẫy còn sát ống khác vì đuôi bẫy quay song song với nó: xoay đuôi bẫy 45° về phía tuyến sẽ rẽ, đi song song ở làn mới rồi
    nhập lại tuyến cũ. bay = [{ma, xy, duoi}]. Chỉ xét với ống tự chảy, thông hơi: ống áp lực hạng thấp hơn sẽ nhường ở bước go_ket sau đó."""
    doan, ghi = list(doan), []
    diem = lambda ds: (len(ds), sum(h["dai_mm"] for h in ds))

    def mat_top_cung(ds):
        he = {d["id"]: HANG.get(d["he"], 5) for d in ds}
        return [h for h in mat_top(ds, truc, khe, cong=cong)[0] if max(he[h["a"]], he[h["b"]]) <= 1]
    for y in bay:
        F, D = y["xy"], y.get("duoi")
        hong = mat_top_cung(doan)
        if not D or not hong:
            continue
        dau = next((d for d in doan if d["he"] == y["he"] and min(math.dist(d["a"], D), math.dist(d["b"], D)) < 5), None)
        if dau is None or not any(dau["id"] in (h["a"], h["b"]) for h in hong):
            continue
        # tuyến từ đuôi bẫy xuôi dòng: nối đầu với đầu, tới nút rẽ thì dừng
        chuoi, P = [dau], [D, dau["b"] if math.dist(dau["a"], D) < 5 else dau["a"]]
        while True:
            ke = [d for d in doan if d not in chuoi and d["he"] == dau["he"] and min(math.dist(d["a"], P[-1]), math.dist(d["b"], P[-1])) < 5]
            if len(ke) != 1 or ke[0]["tuyen"] != dau["tuyen"]:
                break
            chuoi.append(ke[0])
            P.append(ke[0]["b"] if math.dist(ke[0]["a"], P[-1]) < 5 else ke[0]["a"])
        if len(P) < 3:
            continue
        L0 = math.dist(P[0], P[1])
        u = [(P[1][k] - P[0][k]) / L0 for k in (0, 1)]
        re = (P[2][0] - P[1][0]) * -u[1] + (P[2][1] - P[1][1]) * u[0]
        s = [-u[1] * (1 if re > 0 else -1), u[0] * (1 if re > 0 else -1)]
        bk = math.dist(F, D)
        a = bk / math.sqrt(2) + chan                           # đuôi bẫy dài như cũ, cộng một đoạn đủ chân lơi
        A = [F[k] + a * (u[k] + s[k]) for k in (0, 1)]
        tot = None
        for i, (p, q) in enumerate(zip(P[1:], P[2:]), 1):      # đường thẳng qua A theo u gặp lại tuyến cũ ở đâu
            m = (q[0] - p[0]) * s[0] + (q[1] - p[1]) * s[1]
            la = (A[0] - p[0]) * s[0] + (A[1] - p[1]) * s[1]
            if m > 1 and -1e-6 <= la <= m + 1e-6:
                X = [p[k] + (q[k] - p[k]) * la / m for k in (0, 1)]
                tot = (i, X, q)
                break
        if tot is None:
            continue
        i, X, q = tot
        dai, con_lai = (X[0] - A[0]) * u[0] + (X[1] - A[1]) * u[1], math.dist(X, q)
        if dai < 2 * chan or con_lai < chan:
            continue
        cos = ((q[0] - X[0]) * u[0] + (q[1] - X[1]) * u[1]) / con_lai
        moi = [[F[k] + bk / math.sqrt(2) * (u[k] + s[k]) for k in (0, 1)], A]
        if cos > 0.9:
            continue
        if cos > 0.6:                                          # gặp đoạn xiên: một lơi 45°
            moi += [X]
        else:                                                  # gặp đoạn vuông góc: hai lơi 45°
            k0 = min(150.0, dai * 0.45, con_lai * 0.45)
            moi += [[X[k] - u[k] * k0 for k in (0, 1)], [X[k] + (q[k] - X[k]) * k0 / con_lai for k in (0, 1)]]
        moi += [list(p) for p in P[i + 1:]]
        thay = [{**dau, "id": "%s~x%d" % (dau["id"], j), "a": tuple(p), "b": tuple(r)} for j, (p, r) in enumerate(zip(moi, moi[1:])) if math.dist(p, r) > 1]
        thu = [d for d in doan if d not in chuoi] + thay
        sau = mat_top_cung(thu)
        cu = {frozenset((h["a"], h["b"])) for h in hong}
        if diem(sau) < diem(hong) and all(frozenset((h["a"], h["b"])) in cu for h in sau):
            doan = thu
            ghi.append({"pheu": y.get("ma"), "tuyen": dau["tuyen"], "duoi_bay_moi": [round(v, 1) for v in moi[0]], "cap_truoc": len(hong), "cap_sau": len(sau)})
    return doan, ghi


def xuyen_cot(doan, cot, khe=25.0, he=("VP",)):
    """Ống thông hơi (luôn nằm trên ống thoát) đi ngang qua ống đứng của phễu hay thiết bị từ sàn xuống. cot = [{ten, he, xy, od}]."""
    ra = []
    for d in doan:
        if d["he"] not in he:
            continue
        L2 = (d["b"][0] - d["a"][0]) ** 2 + (d["b"][1] - d["a"][1]) ** 2
        for c in cot:
            t = max(0.0, min(1.0, ((c["xy"][0] - d["a"][0]) * (d["b"][0] - d["a"][0]) + (c["xy"][1] - d["a"][1]) * (d["b"][1] - d["a"][1])) / L2)) if L2 else 0.0
            ho = math.dist(c["xy"], [d["a"][k] + (d["b"][k] - d["a"][k]) * t for k in (0, 1)]) - ban(d) - c["od"] / 2
            if ho < khe - 0.5:
                ra.append({"a": d["id"], "b": None, "ten": "%s × ống đứng %s" % (d["tuyen"], c["ten"]), "ho_mm": round(ho, 1), "dai_mm": 1000})
    return ra


def go_ket(doan, bd, truc, khoa=("SP", "WP", "RP", "CD"), vong=60, cong=(), cot=()):
    """Đoạn còn sát hoặc chồng: bên hạng thấp hơn đi tuyến mới giữa đúng hai đầu cũ. Chỉ nhận khi tổng số cặp hỏng giảm."""
    doan, da_thu, ghi = list(doan), set(), []
    for _ in range(vong):
        doc_lai = lambda ds: mat_top(ds, truc, cong=cong)[0] + xuyen_cot(ds, cot)
        hong = doc_lai(doan)
        theo = {d["id"]: d for d in doan}
        ung = [theo[h["a"]] for h in hong if h["b"] is None]
        hong_2 = [h for h in hong if h["b"] is not None]
        ung += [max((theo[h["a"]], theo[h["b"]]), key=lambda d: (HANG.get(d["he"], 5), -d["od"], d["id"])) for h in sorted(hong_2, key=lambda h: -h["dai_mm"])]
        ung += [min((theo[h["a"]], theo[h["b"]]), key=lambda d: (HANG.get(d["he"], 5), -d["od"], d["id"])) for h in hong_2]
        d = next((d for d in ung if d["id"] not in da_thu and d["he"] not in khoa), None)
        if d is None:
            break
        da_thu.add(d["id"])
        khac = [o for o in doan if o is not d]                 # kể cả chính hệ nó: tuyến mới không được chạy đè lên ống cũ cùng hệ
        kq = bd.tim(d["a"], d["b"], ban(d), khac)
        if not kq or len(kq[0]) < 3:
            continue
        moi = [{**d, "id": "%s~%d" % (d["id"], i), "a": a, "b": b} for i, (a, b) in enumerate(zip(kq[0], kq[0][1:])) if math.dist(a, b) > 1]
        thu = [o for o in doan if o is not d] + moi
        sau = doc_lai(thu)
        if (len(sau), sum(h["dai_mm"] for h in sau)) < (len(hong), sum(h["dai_mm"] for h in hong)) and len(cheo_cap(thu)) <= len(cheo_cap(doan)):
            doan = thu
            ghi.append({"tuyen": d["tuyen"], "doan": d["id"], "them_co": len(moi) - 1, "cap_truoc": len(hong), "cap_sau": len(sau)})
    return doan, ghi
