# -*- coding: utf-8 -*-
"""Kiểm bộ giải cả căn: ca tính tay, chấm độc lập, phá thử. Chạy: python -X utf8 test_giai_can.py"""
import copy
import math
import re
import sys

import giai_can as g
import ho_so_loai
import lenh_dung

TRAN, SAN = 1000.0, 2000.0


def kg(dam=()):
    v = [[-20000, -20000], [20000, -20000], [20000, 20000], [-20000, 20000]]
    return [{"loai": "tran", "p": v, "day": TRAN - 50, "dinh": TRAN}, {"loai": "san", "p": v, "day": SAN, "dinh": SAN + 200}] + [{"loai": "dam", "p": [[a, c], [b, c], [b, d], [a, d]], "day": z, "dinh": SAN} for a, b, c, d, z in dam]


def can(ong, khoi=(), truc=(), pheu=()):
    """ong = [(tên, hệ, od, [điểm…])]"""
    t = [{"ten": n, "he": h, "od_mm": od, "dn": od, "am_nen": False, "tim": [{"id": "%s/%d" % (n, i), "a": a, "b": b} for i, (a, b) in enumerate(zip(p, p[1:]))]} for n, h, od, p in ong]
    k = [{"ma": h, "nua_cao_mm": nc, "hinh": [[a, c], [b, c], [b, d], [a, d]]} for h, nc, a, b, c, d in khoi]
    return {"key": {"can": "THU"}, "nodes": [{"type": "truc_riser", "he": h, "xy": p} for h, p in truc] + [{"type": "pheu", "he": h, "ma": m, "xy": p, "co_bay": True} for h, m, p in pheu], "khoang_ho": {"tuyen": t, "vat_the": k}}


def chay(c, k=None, **ts):
    return g.chay(c, k or kg(), {"khe_nuoc": 25.0, "nhac_min_od": 0.0, "go_ket": False, **ts}, None, 20)


CD = {"cao_do_co_dinh": {"SPK": 1500, "PW": 1500, "CW": 1500}}


def ca():
    ra = []

    def kt(ma, dk, ghi=""):
        ra.append((ma, bool(dk), ghi))
    # 1 ống qua 4 ống cùng cao độ cố định: ống một mình nhấc MỘT lần qua cả bốn
    bon = [("B%d" % i, "SPK", 30, [(300 * i, -2000), (300 * i, 2000)]) for i in range(4)]
    mot = [("M", "PW", 30, [(-3000, 0), (4000, 0)])]
    r = chay(can(bon + mot), **CD)
    kt("G01 một né bốn", r["dat"] and len(r["nhac"]) == 1 and r["nhac"][0]["tuyen"] == "M" and r["nhac"][0]["qua"] == 4, r["nhac"])
    h = abs(r["nhac"][0]["nhac"]) if r["nhac"] else 0
    kt("G02 độ nhấc vừa đủ 30 + khe 25", abs(h - 55) < 1, h)
    # đảo vai: số ít vẫn là bên né dù hệ đổi
    r = chay(can([(n, "PW", o, p) for n, _, o, p in bon] + [("M", "SPK", 30, mot[0][3])]), **CD)
    kt("G03 đảo hệ vẫn số ít né", r["dat"] and [n["tuyen"] for n in r["nhac"]] == ["M"], r["nhac"])
    # một chọi một: ống nhỏ né ống lớn, cả hai chiều
    for ma, a, b in (("G04", 20, 60), ("G05", 60, 20)):
        r = chay(can([("A", "SPK", a, [(-3000, 0), (3000, 0)]), ("B", "PW", b, [(0, -3000), (0, 3000)])]), **CD)
        kt(ma + " nhỏ né lớn", r["dat"] and [n["tuyen"] for n in r["nhac"]] == ["A" if a < b else "B"], r["nhac"])
    # ống tự chảy đứng yên, hệ khác né dù là số nhiều
    r = chay(can([("W", "WP", 90, [(-3000, 0), (4000, 0)])] + bon, truc=[("WP", (-3000, 0))]), cao_do_co_dinh={"WP": 1500, "SPK": 1520})
    kt("G06 ống thoát không bao giờ nhấc", r["dat"] and len(r["nhac"]) == 4 and all(n["tuyen"] != "W" for n in r["nhac"]), r["nhac"])
    # cao độ tự do: tách lớp, không nhấc lần nào
    r = chay(can(bon + mot))
    kt("G07 tự do thì tách lớp", r["dat"] and not r["nhac"] and abs(r["cao_do"]["SPK"] - r["cao_do"]["PW"]) >= 54.9, r["cao_do"])
    # dốc 1 % tính từ trục
    r = chay(can([("W", "WP", 90, [(0, 0), (5000, 0)])], truc=[("WP", (0, 0))]))
    p = next(o for o in r["ong"] if o["tuyen"] == "W")["diem"]
    kt("G08 dốc 1 % về trục", abs((p[-1][2] - p[0][2]) - 50) < 0.2 and p[0][0] == 0, p)
    kt("G09 đỉnh cách sàn 50", abs(SAN - (p[-1][2] + 45) - 50) < 0.2, p[-1])
    # dầm hạ cả tuyến xuống, tính cả bảo ôn
    r = chay(can([("N", "HW", 20, [(0, 0), (5000, 0)])]), kg([(2000, 2500, -500, 500, 1700)]), bao_on={"HW": 25})
    kt("G10 chui dầm kể bảo ôn", abs(r["cao_do"]["HW"] - (1700 - 50 - 10 - 25)) < 0.2, r["cao_do"])
    # thân bẫy không chạm trần: dầm ép ống xuống, ống ngang 1300 chắn; chui dưới nó thì bẫy chạm trần nên phải báo thiếu chỗ
    bay = lambda **k: chay(can([("W", "WP", 50, [(0, 0), (1000, 0)]), ("S", "SPK", 30, [(500, -2000), (500, 2000)])], truc=[("WP", (0, 0))], pheu=[("WP", "P1", (1000, 0))]), kg([(-3000, 3000, -200, 200, 1400)]), cao_do_co_dinh={"SPK": 1300}, nhac_max=0.0, **k)
    r = bay(bay_sau_min=230.0)
    kt("G11 bẫy không cho rút, hết chỗ thì báo", not r["dat"] and any(k.startswith(("bay", "tren")) for k in r["bu"]), r["bu"])
    r = bay()
    kt("G29 chật thì rút đoạn đứng của bẫy, không dưới 175", r["dat"] and 175 <= r["bay_rut_mm"].get("P1", 0) < 230, (r["bay_rut_mm"], r["bu"]))
    # không có lời giải: phải nói ra, không báo đạt
    r = chay(can(mot, khoi=[("RA", 125, 0, 1000, -500, 500)]), kg([(-20000, 20000, -20000, 20000, 1200)]))
    kt("G12 hết chỗ thì không đạt", not r["dat"] and r["bu"], r["bu"])
    # hai khúc ống gió liền nhau: khúc trong ≤ 1350 vì dầm, khúc ngoài ≥ 1550 hoặc ≥ 1600 vì trần giật cấp
    for ma, dinh, dat in (("G13a", 1400, True), ("G13b", 1450, False)):
        k = kg([(0, 900, 0, 500, 1500)]) + [{"loai": "tran", "p": [[1100, 0], [2000, 0], [2000, 500], [1100, 500]], "day": dinh - 50, "dinh": dinh}]
        r = chay(can([], khoi=[("RA", 100, 0, 1000, 0, 500), ("RA", 100, 1000, 2000, 0, 500)]), k)
        kt(ma + " lệch hai khúc gió tối đa 200", r["dat"] == dat and (dat or r["bu"]), [r["cao_do"], r["bu"]])
    # chấm độc lập: dựng sai bằng tay thì phải bắt
    o = [{"id": n, "tuyen": n, "he": n, "nhom": n, "dn": 20, "od": 20.0, "bo": 0.0, "diem": d} for n, d in (("A", [[0, 0, 1500], [1000, 0, 1500]]), ("B", [[500, -500, 1515], [500, 500, 1515]]), ("C", [[0, 300, 1010], [1000, 300, 1010]]))]
    tr, tn = g.doc_khong_gian(kg())
    c = g.cham(o, [{"id": "RA@0", "he": "RA", "hinh": [[0, 280], [100, 280], [100, 400], [0, 400]], "z": 1050.0, "nc": 60.0, "bo": 0.0}], tr, tn, g.MAC_DINH)
    kt("G14 chấm bắt ống chạm ống", {(x["a"], x["b"]) for x in c["cham"]} == {("A", "B"), ("C", "RA@0")}, c["cham"])
    kt("G15 chấm bắt ống sát trần", [x["tuyen"] for x in c["gioi_han"]] == ["C"], c["gioi_han"])
    r = chay(can(bon + mot), khe_nuoc=10.0, **CD)
    kt("G17 cấp nước xếp lớp khe 10", r["dat"] and abs(abs(r["nhac"][0]["nhac"]) - 40) < 1, r["nhac"])
    r = chay(can(bon + mot), nhac_min_od=2.2, **CD)
    kt("G18 độ nhấc đủ cho hai co", r["dat"] and abs(abs(r["nhac"][0]["nhac"]) - 66) < 1, r["nhac"])
    z = [round(math.degrees(math.atan2(abs(b[2] - a[2]), math.dist(a[:2], b[:2])))) for o in r["ong"] for a, b in zip(o["diem"], o["diem"][1:]) if abs(b[2] - a[2]) > 1]
    r = chay(can([("B", "SPK", 40, bon[0][3]), ("M", "PW", 30, [(-150, 0), (4000, 0)])]), nhac_min_od=2.2, **CD)      # sát đầu ống: không đủ chỗ xiên
    z += [round(math.degrees(math.atan2(abs(b[2] - a[2]), math.dist(a[:2], b[:2])))) for o in r["ong"] for a, b in zip(o["diem"], o["diem"][1:]) if abs(b[2] - a[2]) > 1]
    kt("G19 nhấc chỉ 45° hoặc 90°", set(z) <= {45, 90} and z, z)
    try:
        g.chay(can(mot), [x for x in kg() if x["loai"] == "tran"] + [{"loai": "san", "p": [[0, 0], [10, 0], [10, 10]], "day": SAN, "dinh": SAN + 1}], {}, None, 20)
        kt("G20 thiếu đáy sàn thì từ chối", False)
    except g.Loi as e:
        kt("G20 thiếu đáy sàn thì từ chối", "đáy sàn" in str(e), str(e))
    # WT-02: cấp nước đi dưới ống hệ khác; hết chỗ mới đi trên và phải báo
    cat = [("W", "SPK", 90, [(-3000, 0), (3000, 0)]), ("N", "PW", 20, [(0, -3000), (0, 3000)])]
    r = chay(can(cat), cao_do_co_dinh={"SPK": 1500})
    kt("G21 nước đi dưới", r["dat"] and r["cao_do"]["PW"] < 1500 - 45 and not r["cham"]["nuoc_tren"], r["cao_do"])
    r = chay(can([("W", "WP", 90, cat[0][3]), cat[1]], truc=[("WP", (-3000, 0))]), cao_do_co_dinh={"WP": 1000})
    kt("G22 hết chỗ thì đi trên và báo", not r["dat"] and [(x["nuoc"], x["he_khac"]) for x in r["cham"]["nuoc_tren"]] == [("N", "W")] and not r["cham"]["cham"], [r["cao_do"], r["cham"]])
    # chỗ cắt sát tê: nhánh đổi tầng bằng đoạn đứng ngay tại tê, ống chính giữ thẳng một tầng
    t = [("C", "PW", 30, [(-3000, 0), (3000, 0)]), ("NH", "PW", 30, [(0, 0), (0, 3000)])]
    r = chay(can(t, khoi=[("RA", 50, -1400, -1000, -100, 100), ("SA", 50, -400, 400, 60, 400)]), kg([(1000, 1400, -200, 200, 1290)]), cao_do_co_dinh={"RA": 1100, "SA": 1200})
    o = {x["tuyen"]: x["diem"] for x in r["ong"]}
    kt("G23 đổi tầng tại tê", r["dat"] and len({p[2] for p in o["C"]}) == 1 and len({p[2] for p in o["NH"]}) == 2 and any(p[:2] == q[:2] == [0, 0] for p, q in zip(o["NH"], o["NH"][1:])) and any(abs(p[2] - o["C"][0][2]) < 0.2 for p in o["NH"] if p[:2] == [0, 0]), [o, r["bu"], r["cham"]])
    r = chay(can([("A", "PW", 30, [(-3000, 0), (3000, 0)]), ("B", "PW", 30, [(0, -3000), (0, 3000)])]))
    o = {x["tuyen"]: x["diem"] for x in r["ong"]}
    kt("G24 cùng hệ cắt nhau không chung nút", r["dat"] and abs(o["A"][0][2] - o["B"][0][2]) + sum(abs(n["nhac"]) for n in r["nhac"]) >= 54.9, o)
    r = chay(can([("B", "SPK", 40, bon[0][3]), ("M", "PW", 30, [(-3000, 0), (100, 0)])]), **CD)
    d = [math.dist(a, b) for o in r["ong"] if o["he"] == "PW" for a, b in zip(o["diem"], o["diem"][1:]) if abs(a[2] - b[2]) < 1]
    kt("G25 không để lại đoạn ngắn hơn chân co", r["dat"] and min(d) >= 78, d)
    n, dn = lenh_dung._nut_doan([{"diem": [[0, 0, 0], [500, 0, 0]], "dn": 20}, {"diem": [[500, 0, 0], [900, 0, 0]], "dn": 20}, {"diem": [[900, 0, 0], [900, 300, 0]], "dn": 15}])
    kt("G26 hai nét nối đuôi thẳng hàng là một ống", len(n) == 3 and len(dn) == 2, [n, dn])
    k = lenh_dung._keo_khit([[[0, 0, 5], [100, 0, 5]], [[120, 10, 5], [120, 300, 5]]])
    kt("G29 hai đầu hở được kéo khít về giao điểm", k[0][1] == k[1][0] and math.dist(k[0][1], [120, 0, 5]) < 1e-6, k)
    cs = ho_so_loai.CoSan({"risers": [{"kind": "pipe", "system": "PW", "id": 1, "at_mm": [10, 0], "z_mm": [0, 1500]}, {"kind": "pipe", "system": "PW", "id": 2, "at_mm": [60, 0], "z_mm": [0, 3000]}]})
    kt("G27 tê vào trục, không nhận ống thả xuống thiết bị", cs.tru_gan("PW", [0, 0, 1500]) == 2 and cs.tru_gan("CW", [0, 0, 1500]) is None)
    cs = ho_so_loai.CoSan({"risers": [{"kind": "pipe", "system": "PW", "id": 1, "at_mm": [0, 0], "z_mm": [0, 1450]}, {"kind": "pipe", "system": "PW", "id": 2, "at_mm": [0, 0], "z_mm": [1495, 3000]}]})
    kt("G28 trục bị tê cắt đôi vẫn là một trục", cs.tru_gan("PW", [0, 0, 1500]) == 2 and cs.tru_gan("PW", [0, 0, 1455]) == 1 and cs.tru_gan("PW", [0, 0, 2990]) is None)
    # chạy lại ra cùng kết quả
    a, b = chay(can(bon + mot), **CD), chay(can(copy.deepcopy(bon) + mot), **CD)
    kt("G16 chạy lại như nhau", a["ong"] == b["ong"])
    return ra


PHA = [
    ('-m), ("g:%d" % i, -M)], a=-M)', '0), ("g:%d" % i, -M)], a=-M)', "G18"), ('else 0.0      # đủ chỗ', 'else abs(h) / 3      # đủ chỗ', "G19"), ("if not hi and not _phu(g, tren):", "if False:", "G20"),
    ('100 + d["od"]', "100", "G04"), ('ts["gom_cum"] else', "-1 else", "G01"), ('d["nhac"] = he not in ts["he_co_dinh"]', 'd["nhac"] = True', "G06"),
    ('d["s"] = (xa[i] * doc, xa[j] * doc)', 'd["s"] = (0.0, 0.0)', "G08"), ('b=h - goc0 - ts["khe_tren"] - r - s)', "b=h - goc0 - r - s)", "G09"),
    ('r = d["od"] / 2 + d["bo"]\n        dai', 'r = d["od"] / 2\n        dai', "G10"), ('ts["khe_tran"] + ts["bay_sau"] - s', 'ts["khe_tran"] - s', "G11"),
    (' + len(kq["bu"])', "", "G12"), ('max(0.0, ts["bay_sau"] - ts["bay_sau_min"])', "0.0", "G29"), ('-ts["lech_ong_gio_max"]', "-3000", "G13"), ('if h < khe_cap(ts, a["he"], b["he"]) - 0.5:', "if False:", "G14"), ("ho < can - 0.5", "ho < -1e9", "G15"),
    ('else ts["nuoc_di_duoi"] if na else -ts["nuoc_di_duoi"]', "else 0", "G21"), ("if za > zb:", "if False:", "G22"), ('+ ([("w:" + d["id"], 1.0)] if d["id"] in nuoc else [])', "", "G23"),
    ('if thang and len(n["khac"]) > 1:', "if False:", "G23"), ('if a["he"] not in ts["he_nuoc"] or not _cat_giua(a, b):', "if True:", "G24"), ('ts["chan_co"] if d["he"]', '1 if d["he"]', "G25"),
    ('+ a["bo"] + b["bo"] + khe_cap(ts, a["he"], b["he"])', '+ a["bo"] + b["bo"]', "G02"),
]


def main():
    dung = ca()
    for ma, ok, ghi in dung:
        print("  %s  %s%s" % ("ĐẠT " if ok else "HỎNG", ma, "" if ok else "  " + str(ghi)[:300]))
    if not all(ok for _, ok, _ in dung):
        return 1
    goc = open(g.__file__, encoding="utf-8").read()
    bat = 0
    for cu, moi, ca_bat in PHA:
        if goc.count(cu) != 1:
            print("  PHÁ THỬ lỗi thời:", cu, goc.count(cu))
            continue
        exec(compile(goc.replace(cu, moi), g.__file__, "exec"), g.__dict__)
        try:
            hong = [m for m, ok, _ in ca() if not ok]
        except Exception as e:
            hong = ["lỗi " + type(e).__name__]
        bat += bool(hong)
        print("  %s  %s → %s" % ("BẮT " if hong else "SÓT ", cu[:44], ", ".join(x[:3] for x in hong) or "không ca nào đỏ (mong %s)" % ca_bat))
    exec(compile(goc, g.__file__, "exec"), g.__dict__)
    print("%d/%d ca đạt · phá thử bắt %d/%d" % (len(dung), len(dung), bat, len(PHA)))
    return 0 if bat == len(PHA) else 1


if __name__ == "__main__":
    sys.exit(main())
