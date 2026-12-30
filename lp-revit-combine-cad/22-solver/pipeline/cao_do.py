"""Giải cao độ xuôi dòng cho cả căn: VP giữ cao độ V01/V02, WP dốc 1 % về trục, SP nhường WP.

Mọi z tính so với MẶT KHỐNG CHẾ (đáy đà thấp nhất, hoặc đáy sàn khi căn không đà), nên giải được cả khi chưa có
cao độ Revit; có cao độ thì cộng vào. Mỗi MẶT PHẲNG DỐC là phần ống cùng đổ về một trục hoặc một phễu có bẫy:
z(p) = z0 + dốc · (chiều dài ống từ p về trục). Phần trên phễu được nâng riêng, không thấp hơn phần dưới phễu.
"""
import itertools
import math

import luat
from mang import cach_doan, giao, huong, cham

DU_VENT = 5.0                # dư sau làm tròn toạ độ, giữ chênh thật >= ngưỡng 03.26


def gan_nhat(a, b, c, d):
    """(khoảng cách, điểm) gần nhất giữa hai đoạn trên mặt bằng."""
    p = giao(a, b, c, d, 0)
    if p:
        return 0.0, p
    ds = [(cach_doan(p, x, y)[0], p) for p, x, y in ((a, c, d), (b, c, d), (c, a, b), (d, a, b))]
    return min(ds, key=lambda t: t[0])


def cho_giao(m, od, bo=()):
    """Chỗ hai ống thoát khác mặt phẳng chồng thân lên nhau trên mặt TOP, trừ chỗ chúng nối nhau."""
    trich = [t[0]["xy"] for t in m.diem_trich()]
    ds = [d for d in m.doan.values() if d.con is not None and d.id not in bo]
    ra = {}
    for x, y in itertools.combinations(ds, 2):
        if m.mat_phang(x) == m.mat_phang(y) or od.get(x.id) is None or od.get(y.id) is None:
            continue
        g, p = gan_nhat(x.a, x.b, y.a, y.b)
        if g >= (od[x.id] + od[y.id]) / 2 or ("VP" in (x.he, y.he) and any(math.dist(p, t) < 60 for t in trich)):
            continue
        song = abs(cham(huong(x.a, x.b), huong(y.a, y.b))) > 0.995
        k = tuple(sorted((x.ong.ten, y.ong.ten)))
        moi = {"a": x, "b": y, "p": p, "tim_tim": g, "can": luat.chenh_tim(od[x.id], od[y.id]), "song_song": song}
        for cu in ra.setdefault(k, []):
            if math.dist(cu["p"], p) < 200:
                if g < cu["tim_tim"]:
                    cu.update(moi)
                break
        else:
            ra[k].append(moi)
    return [c for v in ra.values() for c in v]


def _giai_he(tran, tren_duoi):
    """Nghiệm lớn nhất của z ≤ tran và z[dưới] ≤ z[trên] − k. None nếu vòng mâu thuẫn."""
    z = dict(tran)
    for _ in range(len(z) + 1):
        doi = False
        for tren, duoi, k in tren_duoi:
            if z[duoi] > z[tren] - k + 1e-9:
                z[duoi], doi = z[tren] - k, True
        if not doi:
            return z
    return None


def giai(m, od, doc=luat.DOC, bo=(), thu_tu=("WP", "SP")):
    """thu_tu: hệ giải trước giữ cao độ, hệ sau nhường. Mặc định SP nhường WP là giả định từ thứ tự dựng, chưa được chốt cho từng căn. od: {id đoạn: đường kính ngoài}. bo: id đoạn không dựng (cụm trục khác, chưa rõ nguồn). Trả dict hoặc {'thieu': [...]}"""
    ds = [d for d in m.doan.values() if d.con is not None and d.id not in bo and d.he in ("WP", "SP", "VP")]
    if not ds:
        return {"thieu": ["không còn ống nào phải dựng ở căn này"]}
    thieu = sorted({"%s %s" % (d.ong.ten, d.vai or "chưa rõ vai") for d in ds if od.get(d.id) is None})
    if thieu:
        return {"thieu": thieu}
    s = doc / 100
    od_vp = max([od[d.id] for d in ds if d.he == "VP"], default=None)
    z_vp = None if od_vp is None else -luat.HO_TREN - od_vp / 2
    giao_cat = cho_giao(m, od, bo)
    trich = [(k, d, o) for k, d, o in m.diem_trich() if d.id not in bo]

    tran, vi_sao = {}, {}

    def chan(mp, gia_tri, ly_do):
        if mp not in tran or gia_tri < tran[mp] - 1e-9:
            tran[mp], vi_sao[mp] = gia_tri, ly_do
    for d in ds:
        if d.he == "VP":
            continue
        mp = m.mat_phang(d)
        chan(mp, -luat.HO_TREN - od[d.id] / 2 - s * d.l(d.a), "đỉnh %s cách mặt khống chế %.0f" % (d.ong.ten, luat.HO_TREN))
    for g in giao_cat:
        v, x = (g["a"], g["b"]) if g["a"].he == "VP" else (g["b"], g["a"])
        if v.he == "VP" and x.he != "VP":
            chan(m.mat_phang(x), z_vp - g["can"] - s * x.l(cat(x, g["p"])), "%s chui dưới %s, chênh tim %.1f" % (x.ong.ten, v.ong.ten, g["can"]))
    for k, d, o in trich:
        if z_vp is not None:
            chan(m.mat_phang(d), z_vp - luat.NGUONG_VENT - DU_VENT - s * d.l(cat(d, k["xy"])), "chỗ trích thông hơi trên %s: ống thông hơi cao hơn %.0f (03.26, gồm dư làm tròn)" % (d.ong.ten, luat.NGUONG_VENT + DU_VENT))

    he_mp = {m.mat_phang(d): d.he for d in ds if d.he != "VP"}
    lien = []                                    # (mặt trên phễu, mặt dưới phễu)
    for f in m.pheu:
        ra = m.ra_pheu.get(f["id"])
        if f["id"] in he_mp and ra is not None and ra.id not in bo and ra.con is not None:
            lien.append((f["id"], m.mat_phang(ra)))

    def day_thap(z, he):
        return min((z[m.mat_phang(d)] + s * d.con - od[d.id] / 2 for d in ds if d.he == he), default=0)

    z0, kieu = {}, []
    for he in thu_tu:
        mps = [k for k, v in he_mp.items() if v == he]
        if not mps:
            continue
        lua, co_dinh = [], [(a, b, 0.0) for a, b in lien if he_mp.get(a) == he]
        cha = {a: b for a, b in lien}

        def duoi_cua(a, b):
            while a in cha:
                a = cha[a]
                if a == b:
                    return True
            return False
        for g in giao_cat:
            x, y = g["a"], g["b"]
            if "VP" in (x.he, y.he) or he not in (x.he, y.he):
                continue
            if x.he != y.he:
                if y.he not in thu_tu[:thu_tu.index(he)] and x.he not in thu_tu[:thu_tu.index(he)]:
                    continue                     # hệ kia chưa giải: để hệ sau nhường
                if x.he != he:
                    x, y = y, x
                lua.append((g, "ngoai", x, y))
            else:
                mx, my = m.mat_phang(x), m.mat_phang(y)
                if duoi_cua(my, mx):
                    x, y, mx, my = y, x, my, mx
                dk = (mx, my, g["can"] + s * (y.l(cat(y, g["p"])) - x.l(cat(x, g["p"]))))
                if duoi_cua(mx, my):
                    co_dinh.append(dk)
                    kieu.append((g, x, y))
                else:
                    lua.append((g, "trong", x, y))
        if len(lua) > 12:
            return {"thieu": ["quá nhiều chỗ giao cắt để chọn trên/dưới: %d" % len(lua)]}
        tot = None
        for chon in itertools.product((True, False), repeat=len(lua)):       # True: x đi TRÊN y
            t, dk, thap, bo_qua = {k: tran[k] for k in mps}, list(co_dinh), {}, []
            for tren, (g, loai, x, y) in zip(chon, lua):
                px, py = x.l(cat(x, g["p"])), y.l(cat(y, g["p"]))
                if loai == "trong":
                    a, b = (x, y) if tren else (y, x)
                    dk.append((m.mat_phang(a), m.mat_phang(b), g["can"] + s * (b.l(cat(b, g["p"])) - a.l(cat(a, g["p"])))))
                else:
                    zy = z0[m.mat_phang(y)] + s * py
                    mp = m.mat_phang(x)
                    if tren:
                        thap[mp] = max(thap.get(mp, -1e9), zy + g["can"] - s * px)
                    else:
                        t[mp] = min(t[mp], zy - g["can"] - s * px)
                bo_qua.append((g, x, y) if tren else (g, y, x))
            z = _giai_he(t, dk)
            if z is None or any(z[k] < v - 1e-6 for k, v in thap.items()):
                continue
            diem = (round(day_thap({**z0, **z}, he), 3), round(sum(z.values()), 3))
            if tot is None or diem > tot[0]:
                tot = (diem, z, bo_qua)
        if tot is None:
            return {"thieu": ["không có cách xếp trên/dưới nào thoả mọi chỗ giao cắt của %s" % he]}
        z0.update(tot[1])
        kieu += tot[2]

    def z_cua(d, p):
        return z_vp if d.he == "VP" else z0[m.mat_phang(d)] + s * d.l(cat(d, p))
    for g in giao_cat:
        if "VP" in (g["a"].he, g["b"].he):
            v, x = (g["a"], g["b"]) if g["a"].he == "VP" else (g["b"], g["a"])
            kieu.append((g, v, x))
    sau = {}
    for d in ds:
        for p in (d.a, d.b):
            day = z_cua(d, p) - od[d.id] / 2
            if d.he not in sau or day < sau[d.he]["day"]:
                sau[d.he] = {"day": day, "ong": d.ong.ten, "p": p}
    for k, v in z0.items():
        if v < tran[k] - 0.05:                    # giá trị do chỗ giao cắt hoặc phần ống phía trên kéo xuống
            ds_g = [(t, u, g) for g, t, u in kieu if m.mat_phang(u) == k and abs(z_cua(t, g["p"]) - z_cua(u, g["p"]) - g["can"]) < 0.1]
            vi_sao[k] = ("%s chui dưới %s, chênh tim %.1f" % (ds_g[0][1].ong.ten, ds_g[0][0].ong.ten, ds_g[0][2]["can"])) if ds_g else "không cao hơn phần ống phía trên phễu"
    return {"z0": z0, "z_vp": z_vp, "od_vp": od_vp, "z": z_cua, "vi_sao": {k: vi_sao[k] for k in z0},
            "giao_cat": [{"tren": t.ong.ten, "duoi": u.ong.ten, "p": [round(v, 1) for v in g["p"]], "can": round(g["can"], 1), "song_song": g["song_song"],
                          "chenh": round(z_cua(t, g["p"]) - z_cua(u, g["p"]), 1), "doan": [t.id, u.id]} for g, t, u in kieu],
            "sau_nhat": sau, "khoang_can": {h: round(luat.HO_TRAN - v["day"], 1) for h, v in sau.items()}}



def cap_nhat_khoang(kh, g):
    """Khoang tối thiểu ngoài hộp trục, kể cả tiết diện ống xiên và cổng vào bẫy.

    Thân bẫy chưa có số đo thì kết quả là cận dưới, không chứng nhận lọt trần.
    Có thể gọi trước _lap, chỉ dùng dữ liệu hình học đã đọc.
    """
    if "z" not in g:
        return
    ong = [o for o in kh.m.ong if o.doan[-1].id not in kh.bo]
    ids = {e["to"] for e in kh.m.cua("truc_trong_hop")}
    hop = [n["bb"] for n in kh.m.tl["nodes"] if n["type"] == "hop_truc" and n["id"] in ids]

    def trong_hop(p):
        return any(a <= p[0] <= c and b <= p[1] <= d for a, b, c, d in hop)

    def ra_khoi_hop(t, u, l):
        """Giao chính xác tia t - u*x với hợp các hộp liên tiếp quanh tim trục."""
        if not trong_hop(t):
            return 0.0
        ds = []
        for bb in hop:
            lo, hi = 0.0, l
            for i in (0, 1):
                if abs(u[i]) < 1e-12:
                    if not bb[i] <= t[i] <= bb[i + 2]:
                        hi = -1.0
                        break
                else:
                    a, b = sorted(((t[i] - bb[i]) / u[i], (t[i] - bb[i + 2]) / u[i]))
                    lo, hi = max(lo, a), min(hi, b)
            if hi >= lo:
                ds.append((lo, hi))
        edge = 0.0
        for lo, hi in sorted(ds):
            if lo > edge + 1e-9:
                break
            edge = max(edge, hi)
        return edge

    chi = []
    for o in ong:
        for d in o.doan:
            od = kh.od.get(d.id)
            if od is None:
                continue
            for p in (d.a, d.b):
                chi.append({"he": o.he, "ong": o.ten, "loai": "ong_ngang", "day": g["z"](d, p) - od / 2, "p": p, "day_du": True})
        if o.cuoi_loai == "truc" and o.he in ("WP", "SP"):
            t, u = o.cuoi_nut["xy"], huong(o.diem[-2], o.diem[-1])
            l = kh.l_truc
            ngoai = ra_khoi_hop(t, u, l)
            if ngoai < l:
                p1 = (t[0] - u[0] * l, t[1] - u[1] * l)
                d, _ = o.tim(p1)
                od = kh.od.get(d.id)
                if od is not None:
                    p = (t[0] - u[0] * ngoai, t[1] - u[1] * ngoai)
                    chi.append({"he": o.he, "ong": o.ten, "loai": "mep_hop_truc",
                                "day": g["z"](d, p1) - (l - ngoai) - od / math.sqrt(2),
                                "p": p, "day_du": bool(hop)})
        if o.dau_loai == "pheu" and o.dau_nut.get("co_bay"):
            c = kh.co.get(o.doan[0].id) or {}
            if c.get("vat_lieu") == "PP" and c.get("od") == 75:
                p = o.doan[0].a
                chi.append({"he": o.he, "ong": o.ten, "loai": "cong_vao_bay",
                            "day": luat.cong_vao_bay(g["z"](o.doan[0], p)), "p": p, "day_du": False})
    sau = {}
    for v in chi:
        if v["he"] not in sau or v["day"] < sau[v["he"]]["day"]:
            sau[v["he"]] = v
    g["sau_nhat"] = sau
    g["khoang_can"] = {h: round(luat.HO_TRAN - v["day"], 1) for h, v in sau.items()}
    g["chi_tiet_khoang"] = [{**v, "p": list(v["p"]), "can_mm": round(luat.HO_TRAN - v["day"], 1)}
                            for v in chi if v["loai"] != "ong_ngang"]
    g["khoang_day_du"] = all(v["day_du"] for v in chi)


def cat(d, p):
    """Chiếu p về đoạn d."""
    t = cach_doan(p, d.a, d.b)[1]
    return (d.a[0] + t * (d.b[0] - d.a[0]), d.a[1] + t * (d.b[1] - d.a[1]))
