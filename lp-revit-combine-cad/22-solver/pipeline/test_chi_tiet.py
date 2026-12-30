# -*- coding: utf-8 -*-
"""Cổng cho chi_tiet.py và cum_giam_ap.py: nhận phễu, đầu chờ nóng lạnh, trong và ngoài tường, cụm van giảm áp. Có phá thử."""
import json
import math
import sys

import chi_tiet as c
import cum_giam_ap as p
from lenh_dung import _nut_doan


def ong(ten, he, P, dn=15):
    return {"id": ten, "tuyen": ten, "he": he, "dn": dn, "od": c.OD_NUOC[dn], "bo": 0.0, "nhom": he, "diem": P}


def can(tb, tuong=(0, 0, 3000, 200), cot=None, pheu=(), canh=(), them=()):
    W = [{"id": "w", "type": "tuong", "hinh": [[tuong[0], tuong[1]], [tuong[2], tuong[1]], [tuong[2], tuong[3]], [tuong[0], tuong[3]]], "be_day_mm": min(tuong[2] - tuong[0], tuong[3] - tuong[1]), "dai_mm": 3000}]
    C = [{"id": "cot", "type": "cot_be_tong", "bb": list(cot)}] if cot else []
    return {"nodes": W + C + [dict(t, type="thiet_bi", id=t["ma"]) for t in tb] + [dict(f, type="pheu", id=f["ma"]) for f in pheu] + list(them), "edges": [{"type": "thiet_bi_ap_tuong", "from": t["ma"], "to": "w"} for t in tb] + list(canh)}


def dc(tl, ds, **k):
    kq = {"ong": ds, "khoi": k.pop("khoi", []), "thong_so": {"doi_khong_gian": [0, 0]}}
    r = c.dau_cho(tl, kq, {"cot_san": 0.0, **k}, _nut_doan)
    return r, {(x["thiet_bi"], x["he"], x["cao_ffl"]): x for x in r["dau_cho"]}


def cach(a, b):
    return math.dist(a, b)


def ca():
    ra = []
    kt = lambda ma, ok, ghi="": ra.append((ma, bool(ok), ghi))
    LAV = {"ma": "L", "loai": "lavabo", "bb": [500, 200, 2500, 700], "xy": [1500, 450], "so_chau": 2}
    goc = [("HW", 900), ("PW", 1100), ("HW", 1900), ("PW", 2100)]
    mang = [ong("%s%d" % (h, x), h, [[x, 1500 + x, 2800], [x, 100, 2800]]) for h, x in goc]
    r, d = dc(can([LAV]), mang)
    kt("C01 lavabo hai chậu: đủ 4 đầu chờ, đúng hệ, +550", len(d) == 4 and not r["thieu"] and all(x["diem"][1][2] == 550 for x in d.values()) and d["L.1", "HW", 550]["xy"] == [900, 100], r)
    kt("C02 âm tường, co ren quay ra mặt tường phía chậu", all(x["vi_tri"] == "trong_tuong" and x["ra_mat_tuong"][1] == 200 for x in d.values()), d)
    r, d = dc(can([LAV], cot=(800, 0, 1000, 200)), mang)
    kt("C03 trúng cột bê tông thì ngoài tường", d["L.1", "HW", 550]["vi_tri"] == "ngoai_tuong" and d["L.1", "PW", 550]["vi_tri"] == "trong_tuong", d)
    r, d = dc(can([dict(LAV, bb=[500, 45, 2500, 545], xy=[1500, 300])], tuong=(0, 0, 3000, 45)), [ong(o["id"], o["he"], [o["diem"][0], [o["diem"][1][0], 22, 2800]]) for o in mang])
    kt("C04 tường 45 không đủ chỗ cho ống 20 thì ngoài tường", len(d) == 4 and all(x["vi_tri"] == "ngoai_tuong" for x in d.values()), d)
    r, d = dc(can([LAV]), mang[1:])
    kt("C05 bản vẽ thiếu đầu nóng thì báo thiếu kèm vị trí, không mượn đầu của hệ khác", len(d) == 3 and [t["he"] for t in r["thieu"]] == ["HW"] and r["thieu"][0]["de_nghi_xy"] == [900, 160], r["thieu"])
    r, d = dc(can([dict(LAV, so_chau=1)]), [ong("P1", "PW", [[1400, 1500, 2800], [1400, 100, 2800]]), ong("P2", "PW", [[1600, 1500, 2800], [1600, 100, 2800]])])
    kt("C09 thừa đầu lạnh, thiếu nóng: vẫn báo thiếu nóng", [t["he"] for t in r["thieu"]] == ["HW"] and len(d) == 1, r)
    MG = {"ma": "M", "loai": "may_giat", "bb": [500, 200, 1100, 800], "xy": [800, 500], "so_chau": None}
    r, d = dc(can([MG]), [ong("P", "PW", [[800, 1500, 2800], [800, 100, 2800]])])
    o = c.ong_dung(r)
    kt("C06 máy giặt: vòi 1200 và HB 500 chung ống đứng, gãy nút ở vòi trên", sorted(x[2] for x in d) == [500, 1200] and [[q[2] for q in x["diem"]] for x in o] == [[2800, 1200], [1200, 500]], o)
    WC = {"ma": "W", "loai": "bon_cau", "bb": [600, 200, 1000, 900], "xy": [800, 550], "so_chau": None}
    r, d = dc(can([WC]), [ong("N", "CW", [[600, 1500, 2800], [600, 190, 2800]])], khoi=[])
    kt("C07 bồn cầu: van 150, bên trái tim cũng nhận", d["W", "CW", 150]["lech_chi_tiet"] <= 50, d)
    r, d = dc(can([WC]), [ong("N", "CW", [[600, 1500, 2800], [600, 190, 2800]]), ong("G", "WP", [[0, 190, 1500], [2000, 190, 1500]])])
    kt("C08 ống đứng đâm ống khác nằm dưới thì báo vướng", [v["voi"] for v in d["W", "CW", 150]["vuong"]] == ["G"], d)
    # phễu
    def ph(**k):
        return dict({"ma": "P", "xy": [0, 0], "he": "WP"}, **k)
    doan = [{"id": "d1", "type": "doan_tuyen", "tuyen": "W1", "vai": "lavabo_ve_pheu", "a": [900, 0], "b": [0, 0]}, {"id": "d2", "type": "doan_tuyen", "tuyen": "W2", "a": [0, 0], "b": [0, 800]}]
    vao, ra2 = {"type": "do_vao_pheu", "from": "d1", "to": "P"}, {"type": "pheu_do_ra", "from": "P", "to": "d2"}
    tl = can([], pheu=[ph()], canh=[vao, ra2], them=doan)
    f = c.nhan_pheu(tl)[0]
    n = next(x for x in tl["nodes"] if x["type"] == "pheu")
    kt("P01 không chữ, lavabo đổ vào: FT, có bẫy, đuôi bẫy trên ống ra", f["kieu"] == "FT" and n["co_bay"] and n["duoi_bay"] == [0, 175], n)
    kt("P02 không chữ, không lavabo: FD", c.nhan_pheu(can([], pheu=[ph()], canh=[ra2], them=doan))[0]["kieu"] == "FD")
    f = c.nhan_pheu(can([], pheu=[ph(chu="FD")], canh=[vao, ra2], them=doan))[0]
    kt("P03 chữ FD mà lavabo đổ vào: giữ chữ và báo", f["kieu"] == "FD" and f["canh_bao"], f)
    kt("P04 chữ FT thì theo chữ", c.nhan_pheu(can([], pheu=[ph(chu="FT")], canh=[ra2], them=doan))[0]["kieu"] == "FT")
    kt("P05 không chữ nhưng hình có đuôi bẫy: FT", c.nhan_pheu(can([], pheu=[ph(dau_hieu="pheu-co-bay")], canh=[ra2], them=doan))[0]["kieu"] == "FT")
    # thoát
    dau = {"id": "o", "type": "dau_ong", "he": "SP", "xy": [800, 420], "cua": "bon_cau"}
    noi = {"type": "thiet_bi_noi_dau_ong", "from": "W", "to": "o"}
    t = c.dau_thoat(can([WC], canh=[noi], them=[dau]))
    kt("T01 bồn cầu lệch 300 thì nhắc", t["thoat"][0]["cach_tuong"] == 220 and "300" in t["thoat"][0]["nhac"], t)
    t = c.dau_thoat(can([LAV]))
    kt("T02 lavabo không có đầu thoát: báo thiếu, đề nghị trong tường", t["thieu"] and t["thieu"][0]["de_nghi_xy"] == [1000, 100], t)
    # cụm giảm áp
    N = {"kieu": "ngang", "dn": 50, "dn_xa": 25, "goc": [0, 0, 1500], "huong": [1, 0, 0], "phia": [0, 1, 0], "ong_xa_ve": [-300, 0]}
    D = {"nguon": "trong_luc", "dn": 100, "dn_nho": 40, "dn_xa": 50, "goc": [0, 0, 4000], "phia": [1, 0, 0], "ong_xa_ve": [-250, 0]}
    a, b = p.lap(N), p.lap(D)
    thu = lambda r, nh: [v["loai"] for v in r["phan_tu"] if v["nhanh"] == nh]
    kt("V01 ngang đúng thứ tự chi tiết", thu(a, "chính") == ["PG", "VAN", "RC", "PRV", "RC", "PG", "VAN", "CB"] and thu(a, "vòng") == ["VAN"] and thu(a, "xả") == ["XA"], a["phan_tu"])
    kt("V02 đứng đúng thứ tự, nước đi xuống", thu(b, "chính") == ["PG", "VAN", "LOC", "PRV", "PG", "VAN", "CB"] and thu(b, "nhỏ") == ["PG", "VAN", "LOC", "PRV", "VAN", "PG"] and b["ra_mm"][2] < b["vao_mm"][2], b["phan_tu"])
    kt("V03 vòng ở dưới, xả áp ở trên (ngang)", all(v["a"][2] < 1500 for v in a["phan_tu"] if v["nhanh"] == "vòng") and all(v["a"][2] > 1500 for v in a["phan_tu"] if v["nhanh"] == "xả"))
    for ten, r in (("ngang", a), ("đứng", b)):
        kt("V04 %s: ống trong cụm không chạm nhau, không ống ngắn" % ten, r["dat"] and min(o["dai"] for o in r["ong"]) >= 59.9, [r["vuong"], min(o["dai"] for o in r["ong"])])
        nut, ke = r["lenh"]["tham_so"]["nodes"], {}
        for s in r["lenh"]["tham_so"]["segments"] + r["lenh"]["tham_so"]["inline"]:
            ke.setdefault(s["a"], set()).add(s["b"]), ke.setdefault(s["b"], set()).add(s["a"])
        tham, q = set(), [next(iter(nut))]
        while q:
            x = q.pop()
            if x not in tham:
                tham.add(x)
                q += ke[x]
        kt("V05 %s: mạng liền một khối" % ten, tham == set(nut), len(tham))
    r = p.lap({**N, "kich_thuoc": {"PRV-50": 300}})
    kt("V06 chiều dài thật thay số ước", next(v for v in r["phan_tu"] if v["loai"] == "PRV")["dai"] == 300 and not any("giảm áp" in g for g in r["gia_dinh"]) and any("giảm áp" in g for g in a["gia_dinh"]), r["gia_dinh"])
    kt("V07 vật cản trong khung bao thì không đạt", not p.lap({**N, "vat_can": [{"ten": "dầm", "min": [500, -50, 1700], "max": [700, 50, 2500]}]})["dat"])
    try:
        p.lap({k: v for k, v in D.items() if k != "dn_nho"})
        kt("V08 kiểu đứng thiếu nhánh nhỏ thì từ chối", False)
    except p.Loi as e:
        kt("V08 kiểu đứng thiếu nhánh nhỏ thì từ chối", e.ma == "missing")
    json.dumps([a, b])
    return ra


PHA = [
    (c, 'suy, chu = "FT" if tu_lav else "FD"', 'suy, chu = "FD"', "P01"), (c, '"từ"' if False else 'if chu in ("FT", "FD"):', "if False:", "P03"), (c, 'elif n.get("dau_hieu") == "pheu-co-bay":', "elif False:", "P05"),
    (c, 'if c["type"] == "cot_be_tong" and', "if False and", "C03"), (c, "if day >= can else", "if True else", "C04"), (c, "if len(ct[\"cap\"]) == 1 else [q]", "if False else [q]", "C07"),
    (c, "if c < 0 and z0 < z < z1", "if False and z0 < z < z1", "C08"), (c, "            tren = r[\"diem\"][1]\n", "", "C06"), (c, 'abs(r["cach_tuong"] - th["tuong"]) > 25', "False", "T01"),
    (c, 'if k is not None:\n                dung_c[i] = dung_c[k]', 'if False:\n                dung_c[i] = dung_c[k]', "C06"), (c, 'TUONG_DUONG = {"HW": ("HW", "HWS")', 'TUONG_DUONG = {"HW": ("HW", "PW")', "C05"),
    (p, "if any(_cach(g2, dich, p, q) <", "if False and any(_cach(g2, dich, p, q) <", "V04"), (p, "ra_vong, ra_xa = [0, 0, -1], [0, 0, 1]", "ra_vong, ra_xa = [0, 0, 1], [0, 0, 1]", "V03"), (p, "        if k in kt:", "        if False:", "V06"),
]


def main():
    dung = ca()
    for ma, ok, ghi in dung:
        print("  %s  %s%s" % ("ĐẠT " if ok else "HỎNG", ma, "" if ok else "  " + str(ghi)[:500]))
    if not all(ok for _, ok, _ in dung):
        return 1
    bat = 0
    for m, cu, moi, ca_bat in PHA:
        goc = open(m.__file__, encoding="utf-8").read()
        if goc.count(cu) != 1:
            print("  PHÁ THỬ lỗi thời:", cu, goc.count(cu))
            continue
        exec(compile(goc.replace(cu, moi), m.__file__, "exec"), m.__dict__)
        try:
            hong = [x for x, ok, _ in ca() if not ok]
        except Exception as e:
            hong = ["lỗi " + type(e).__name__]
        exec(compile(goc, m.__file__, "exec"), m.__dict__)
        bat += bool(hong)
        print("  %s  %s → %s" % ("BẮT " if hong else "SÓT ", cu[:48].strip(), ", ".join(x[:3] for x in hong) or "không ca nào đỏ (mong %s)" % ca_bat))
    print("%d/%d ca đạt · phá thử bắt %d/%d" % (len(dung), len(dung), bat, len(PHA)))
    return 0 if bat == len(PHA) else 1


if __name__ == "__main__":
    sys.exit(main())
