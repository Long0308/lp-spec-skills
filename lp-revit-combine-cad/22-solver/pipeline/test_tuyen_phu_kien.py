# -*- coding: utf-8 -*-
"""Kiểm tìm tuyến, phụ kiện, giá treo, tách CAD: ca tính tay và phá thử. python -X utf8 test_tuyen_phu_kien.py"""
import math
import os
import sys
import tempfile

from shapely.geometry import box

import bo_tri_fp as bf
import giai_tuyen as t
import phu_kien as p
import tach_cad as c


def d(i, he, a, b, od=50.0, bo=0.0):
    return {"id": i, "tuyen": i, "he": he, "od": od, "bo": bo, "a": a, "b": b, "dn": 50}


def o3(ten, he, *P, od=50.0, dn=50):
    return {"id": ten, "tuyen": ten, "he": he, "od": od, "bo": 0.0, "dn": dn, "diem": [list(map(float, q)) for q in P]}


def ca():
    ra = []

    def kt(ma, dk, ghi=""):
        ra.append((ma, bool(dk), ghi))
    # ── tuyến ──
    b = t.BanDo()
    P, gia = b.tim((0, 0), (3000, 2000), 25, [])
    kt("R01 trống thì đúng một co, tính giá co", len(P) == 3 and abs(gia - 5450) < 0.1, (P, gia))
    # đường thẳng bị ống song song chiếm: phải ra làn mép–mép 50 đúng tới mm
    P, _ = b.tim((0, 0), (6000, 0), 25, [d("x", "SP", (1000, 0), (5000, 0))])
    y = max(abs(q[1]) for q in P)
    kt("R02 làn cách đúng 25+25+50", abs(y - 100) < 0.6 and len(P) == 6 or abs(y - 100) < 0.6, P)
    # cột chắn: vòng qua, cách mặt cột ≥ r + 20
    P, _ = t.BanDo(cam=[(1000, -300, 1500, 300)]).tim((0, 0), (3000, 0), 25, [])
    kt("R03 vòng qua cột", all(not (1000 - 25 < q[0] < 1500 + 25 and abs(q[1]) < 325) for q in P) and len(P) > 2, P)
    # tường dày 200 đứng chắn: xuyên thẳng góc, không vòng
    P, _ = t.BanDo(tuong=[(1000, -2000, 1200, 2000)]).tim((0, 0), (3000, 0), 25, [])
    kt("R04 xuyên tường vuông góc", len(P) == 2, P)
    # tường chạy dọc theo đường đi: ra khỏi tường
    P, _ = t.BanDo(tuong=[(500, -100, 3500, 100)]).tim((0, 0), (4000, 0), 25, [])
    kt("R05 không chạy dọc trong tường", any(abs(q[1]) >= 125 for q in P), P)
    Q = t.vat_goc([(0, 0), (1000, 0), (1000, 1000)], 150)
    kt("R06 góc 90 thành hai lơi 45", len(Q) == 4 and abs(math.degrees(math.atan2(Q[2][1] - Q[1][1], Q[2][0] - Q[1][0])) - 45) < 0.01, Q)
    x = [d("A", "WP", (0, 0), (4000, 0)), d("B", "PW", (500, 30), (3500, 30))]
    con, _ = t.mat_top(x)
    kt("R07 bắt cặp chồng", len(con) == 1 and abs(con[0]["ho_mm"] + 20) < 0.1, con)
    y, ghi = t.go_ket(x, b, ())
    kt("R08 gỡ: nước nhường, thoát đứng yên", not t.mat_top(y)[0] and any(q["id"] == "A" and q["a"] == (0, 0) for q in y) and ghi and ghi[0]["tuyen"] == "B", ghi)
    kt("R09 hai đầu ống được đổi không xê dịch", y[1]["a"] == (500, 30) and y[-1]["b"] == (3500, 30), y)
    kt("R10 xiên nhau không phải song song", not t.mat_top([x[0], d("C", "PW", (0, 30), (1000, 1030))])[0])
    m, ko = t.noi_them([{"ten": "CD-1", "he": "CD", "od": 27, "tu": (0, 0), "den": (2000, 1500)}, {"ten": "HW", "he": "HW", "od": 20, "tu": (0, 300), "den": (2000, 300)}], [], b, {})
    kt("R11 nước ngưng chỉ dùng lơi 45", not ko and all(min(abs(g % 90), 90 - abs(g % 90)) < 0.1 or abs(g % 90 - 45) < 0.1 for g in (math.degrees(math.atan2(q["b"][1] - q["a"][1], q["b"][0] - q["a"][0])) for q in m if q["he"] == "CD")) and sum(q["he"] == "CD" for q in m) >= 3, m)
    kt("R12 ngoại lệ phải có lý do", len(t.tach_ngoai_le(con, [], [["A", "B"]])[0]) == 1 and not t.tach_ngoai_le(con, [], [["B", "A", "vị trí phễu cố định"]])[0])
    # ── đi thẳng trước, đi vòng sau ──
    n = lambda ma, tuyen, he, a, b, od=20.0: {**d(ma, he, a, b, od), "tuyen": tuyen}
    vong = [n("m1", "M", "WP", (250, 2200), (250, 1050), 90), n("m2", "M", "WP", (250, 1050), (250, -600), 90), n("r1", "R", "WP", (0, 175), (0, 800), 75), n("r2", "R", "WP", (0, 800), (250, 1050), 75)]
    ph = lambda: [{"ma": "P", "he": "WP", "xy": (0, 0), "duoi": (0, 175)}]
    y, ghi = t.noi_thang(vong, ph(), [{"he": "WP", "xy": (250, -600)}])
    r = [q for q in y if q["tuyen"] == "R"]
    kt("S01 ống ra phễu chạy ngược dòng: một mạch 45° xuôi dòng vào ống chính", len(r) == 1 and math.dist(r[0]["b"], (250, -250)) < 1 and abs(math.dist(r[0]["a"], (0, 0)) - 175) < 1, r)
    kt("S02 ống chính chảy cùng chiều: giữ đúng bản vẽ", t.noi_thang(vong, ph(), [{"he": "WP", "xy": (250, 2200)}]) == (vong, []))
    vp = [n("h1", "V", "VP", (0, 3000), (300, 3000), 60), n("h2", "V", "VP", (300, 3000), (900, 3000), 60), n("v", "V", "VP", (300, 3000), (300, 0), 60), n("x", "V", "VP", (300, 0), (900, -300), 60)]
    y, ghi = t.truot(vp, [], cot=[{"ten": "P", "he": "WP", "xy": (290, 1500), "od": 75.0}])
    v = next(q for q in y if q["id"] == "v")
    kt("S03 ống thông hơi trượt khỏi phễu, vẫn thẳng, không thêm co", ghi and len(y) == 4 and v["a"][0] == v["b"][0] and abs(v["a"][0] - 290) >= 30 + 37.5 + 25 and t.so_co(y) == t.so_co(vp) and math.dist(v["b"], next(q for q in y if q["id"] == "x")["a"]) < 1, y)
    sp = n("sp", "S", "SP", (0, 0), (0, 3000), 110)
    kt("S04 đầu ở thiết bị không được dời", t.truot([sp, n("w", "W", "PW", (20, 500), (20, 2500))], [])[1] == [])
    y, ghi = t.truot([sp, n("w", "W", "PW", (20, 0), (20, 2500)), n("w2", "W", "PW", (20, 2500), (900, 2500)), n("c", "C", "CW", (400, 0), (400, 300)), n("h", "H", "HW", (550, 0), (550, 300))], [])
    kt("S05 đầu ở cụm vào căn thì dời được", len(ghi) == 1 and not t.mat_top(y)[0], ghi)
    chinh = [n("pc", "PW", "PW", (0, 1000), (3000, 1000)), n("hc", "HW", "HW", (0, 800), (3000, 800))]
    kt("S06 cặp nhánh song song: sạch", t.cheo_cap(chinh + [n("p1", "p", "PW", (1500, 1000), (1500, 0)), n("h1", "h", "HW", (1650, 800), (1650, 0))]) == [])
    kt("S07 nhánh lạnh vòng qua nhánh nóng: lỗi", len(t.cheo_cap(chinh + [n("p1", "p", "PW", (1800, 1000), (1800, 400)), n("p2", "p", "PW", (1800, 400), (1500, 400)), n("p3", "p", "PW", (1500, 400), (1500, 0)), n("h1", "h", "HW", (1650, 800), (1650, 0))])) == 1)
    dai = [d("A", "WP", (0, 0), (0, 3000)), d("B", "PW", (0, 0), (0, 1300))]
    con, gan = t.mat_top(dai, [{"xy": (0, 0)}])
    kt("S08 quanh trục chỉ miễn phần trong 700, phần thò ra vẫn tính", len(con) == 1 and abs(con[0]["dai_mm"] - 600) <= 20 and not gan, (con, gan))
    y = t._dich(chinh[:1] + [n("e1", "PW", "PW", (0, 1000), (0, 3000)), n("e2", "PW", "PW", (3000, 1000), (3000, 3000)), n("p1", "p", "PW", (1500, 1000), (1500, 0))], chinh[0], 1, 1200) 
    kt("S09 dời ống chính thì tê trên thân đi theo", y and next(q for q in y if q["id"] == "p1")["a"] == (1500, 1200), y)
    # ── chữa cháy ──
    dp = [(1000, -700), (4000, -700), (4000, -3700)]
    r = bf.bo_tri((0, 0), dp, [])
    ngang = [(a, b) for _, _, a, b in r["doan"] if a[1] == b[1] == 0]
    kt("F01 trống thì ống chính thẳng từ đầu chờ", r["chinh"] == 0 and r["cat"] == 0 and ngang, r)
    kt("F02 nhánh hai đầu phun lệch 200, không chạy trên đầu phun", any(abs(abs(u - 4000) - 200) < 1 and n == 2 for u, n in r["nhanh"]) and all(any(math.dist(b, h) < 1 for _, _, _, b in r["doan"]) for h in dp), r)
    r = bf.bo_tri((0, 0), dp, [box(1500, -200, 2500, 200)])
    kt("F03 ống gió chắn: dời ống chính qua chỗ trống, hết cắt", r["cat"] == 0 and r["chinh"] != 0, r)
    r = bf.bo_tri((0, 0), [(1000, -900), (2000, -900), (3000, -900), (4000, -900)], [box(5000, -500, 6000, -300)])
    kt("F05 còn trống thì giữ thẳng, không bẻ để ngắn hơn", r["chinh"] == 0, r["chinh"])
    kt("F04 cỡ ống theo số đầu phun phía sau", [bf.co(n)[0] for n in (1, 2, 3, 5, 7)] == [25, 25, 32, 40, 50])
    # ── phụ kiện ──
    tl, ts = {"nodes": [{"type": "truc_riser", "he": "WP", "xy": [0, 0]}, {"type": "pheu", "he": "WP", "xy": [3000, 0], "co_bay": True}, {"type": "ky_hieu", "loai": "thong_tac", "he": "WP", "xy": [2000, 1000]}]}, {"doi_khong_gian": [0, 0], "noi": []}
    f = lambda *ds: sorted(k["loai"] for k in p.phan_loai(list(ds), tl, ts))
    kt("P01 trục, bẫy", f(o3("W", "WP", (0, 0, 100), (3000, 0, 130))) == ["bay_p", "vao_truc"], f(o3("W", "WP", (0, 0, 100), (3000, 0, 130))))
    v = f(o3("W", "WP", (0, 0, 100), (3000, 0, 100)), o3("N", "WP", (2000, 1000, 100), (1000, 0, 100)))
    kt("P02 nhánh 45 vào giữa thân là Y, đầu có thông tắc", v == ["bay_p", "thong_tac", "vao_truc", "y_45"], v)
    v = f(o3("A", "SPK", (0, 0, 0), (1000, 0, 0), dn=40), o3("B", "SPK", (1000, 0, 0), (2000, 0, 0), dn=25, od=33), o3("C", "SPK", (1000, 0, 0), (1000, 900, 0), dn=25, od=33))
    kt("P03 tê kèm nối giảm, đầu phun ở cuối", v == ["dau_cho", "dau_phun", "dau_phun", "noi_giam", "te"], v)
    v = f(o3("A", "HWR", (0, 0, 0), (1000, 0, 0), (1000, 0, 200), (2000, 0, 200)))
    kt("P04 hai co 90 ở chỗ nhấc", v.count("co_90") == 2 and "co_goc" not in v, v)
    v = [k for k in p.phan_loai([o3("A", "VP", (0, 0, 0), (1000, 0, 0), (1700, 700, 0))], tl, ts) if k["loai"] == "loi_45"]
    kt("P05 lơi 45 có hình khép kín", len(v) == 1 and len(p.hinh(v[0])[1]) > 100, v)
    # ── giá treo ──
    tr = [(box(-1e5, -1e5, 1e5, 1e5), 3000.0)]
    g = p.gia_treo([o3("A", "PW", (0, 0, 2500), (6000, 0, 2500), od=20)], [], tr, {})
    xs = [k["tai"][0] for k in g]
    kt("H01 cách đầu 300, bước ≤ 1400", xs[0] == 300 and xs[-1] == 5700 and max(v - u for u, v in zip(xs, xs[1:])) <= 1400 and len(xs) == 5, xs)
    kt("H02 ty dài tới đáy sàn", all(abs(k["ty_mm"] - (3000 - 2500 - 10)) < 0.2 for k in g), g[:1])
    kt("H03 ống đứng, đoạn ngắn không treo", not p.gia_treo([o3("A", "PW", (0, 0, 0), (0, 0, 2000)), o3("B", "PW", (0, 0, 0), (300, 0, 0))], [], tr, {}))
    g = p.gia_treo([], [{"id": "FCU", "he": "FCU", "hinh": [[0, 0], [1000, 0], [1000, 600], [0, 600]], "z": 2500.0, "nc": 125.0, "bo": 0.0}], tr, {})
    kt("H04 máy bốn ty lò xo", len(g) == 4 and all(k["loai"] == "ty lò xo treo máy" for k in g), g)
    # ── CAD ──
    kq = {"ong": [o3("A", "PW", (0, 0, 2500), (2000, 0, 2500)), o3("B", "WP", (0, 500, 2400), (2000, 500, 2400))], "khoi": []}
    with tempfile.TemporaryDirectory() as tm:
        ds = c.xuat(tm, "T", kq, [], [], [{"loai": "tuong", "p": [[0, 0], [1, 0], [1, 1]]}], lambda h: "#FF0000", 0)
        s = {x["he"]: open(x["tep"], encoding="ascii").read() for x in ds}
        kt("C01 một tệp phối hợp và mỗi hệ một tệp", sorted(s) == ["PHOI-HOP", "PW", "WP"] and all(os.path.isfile(x["tep"]) for x in ds))
        kt("C02 tệp hệ chỉ có hệ đó và nền", "\nPW-CENTER\n" in s["PW"] and "\nWP" not in s["PW"] and "\nKT-TUONG\n" in s["PW"] and "\nWP\n" in s["PHOI-HOP"])
        kt("C03 nhãn cỡ và đáy ống", "PW DN50 BOP +2475" in s["PW"])
    return ra


PHA = [(bf, "GIA[\"cat\"] if g.distance(L) < r else", "0.0 if g.distance(L) < r else", "F03"), (bf, "ds = [0.0] if len(c) == 1 else []", "ds = [0.0]", "F02"), (bf, "\"roi_dau_cho\": 2500.0", "\"roi_dau_cho\": -9e9", "F05"),
       (t, "> -0.5 * math.dist(P[0], P[1]) * math.dist(*nhap)", "> 9e9", "S02"), (t, "E = tuple(F[k] + (X[k] - F[k]) * bk / dai for k in (0, 1))", "E = tuple(F)", "S01"), (t, "if len({h for h, q in ho if math.dist(p, q) < gan}) >= 3", "", "S04"), (t, "if len(cat) >= 2 or cat and", "if False and", "S07"),
       (t, "ngoai += (t1 - t0) / n", "ngoai += 0", "S08"), (t, "+ xuyen_cot([d for d in ds if chi is None or d[\"id\"] in chi], cot)", "", "S03"), (t, "            thay[(o[\"id\"], e)] = tuple(q)\n    ra = ", "    ra = ", "S09"),
       (t, '+ (g["co"] if kk != k else 0)', "", "R01"), (t, "KHE_TOP = 50.0", "KHE_TOP = 20.0", "R02"), (t, 'H += tx[:, None] * iy * phat', "H += 0", "R03"), (t, '(g["phat_doc_tuong"] if rong > cao else g["tuong"] / max(rong, 1))', '(g["tuong"] / max(rong, 1))', "R05"),
       (t, 'if n["he"] in tu_chay else kq[0]', "if False else kq[0]", "R11"), (t, 'if len(x) > 2 and x[2]}', "}", "R12"), (t, "key=lambda d: (HANG.get(d[\"he\"], 5), -d[\"od\"], d[\"id\"])) for h in sorted", "key=lambda d: (-HANG.get(d[\"he\"], 5), -d[\"od\"], d[\"id\"])) for h in sorted", "R08"),
       (p, 'if f and f.get("co_bay")', "if False", "P01"), (p, "abs(g - 45) < 8", "False", "P02"), (p, "if len(dn) > 1:\n                them(\"noi_giam\")\n    # van", "if False:\n                them(\"noi_giam\")\n    # van", "P03"), (p, "(L - 600) / buoc", "(L - 600) / buoc / 2", "H01"), (p, "h - p[2] - cao", "h - p[2]", "H02"),
       (c, "[(h, [h]) for h in he]", "[(h, he) for h in he]", "C02")]


def main():
    dung = ca()
    for ma, ok, ghi in dung:
        print("  %s  %s%s" % ("ĐẠT " if ok else "HỎNG", ma, "" if ok else "  " + str(ghi)[:400]))
    if not all(x[1] for x in dung):
        return 1
    bat = 0
    for mod, cu, moi, mong in PHA:
        goc = open(mod.__file__, encoding="utf-8").read()
        if goc.count(cu) != 1:
            print("  PHÁ THỬ lỗi thời (%d):" % goc.count(cu), cu[:60])
            continue
        exec(compile(goc.replace(cu, moi), mod.__file__, "exec"), mod.__dict__)
        try:
            hong = [m[:3] for m, ok, _ in ca() if not ok]
        except Exception as e:
            hong = [type(e).__name__]
        exec(compile(goc, mod.__file__, "exec"), mod.__dict__)
        bat += bool(hong)
        print("  %s  %s → %s" % ("BẮT " if hong else "SÓT ", cu[:48].replace("\n", " "), ", ".join(hong) or "không ca nào đỏ (mong %s)" % mong))
    print("%d/%d ca đạt · phá thử bắt %d/%d" % (len(dung), len(dung), bat, len(PHA)))
    return 0 if bat == len(PHA) else 1


if __name__ == "__main__":
    sys.exit(main())
