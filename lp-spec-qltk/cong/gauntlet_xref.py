# -*- coding: utf-8 -*-
"""Cổng nghiệm thu: chạy cả chuỗi trên dự án mẫu, rồi CỐ TÌNH làm hỏng để chắc bộ kiểm bắt được.

    python cong/gauntlet_xref.py [thư mục không dấu]

Cần AutoCAD (accoreconsole). Không đụng dự án thật.
"""
from __future__ import annotations

import json
import shutil
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / "scripts"), str(HERE.parent / "core")]

FAIL, N = [], [0]


CLOCK = [time.time()]


def ok(name: str, cond, got=""):
    N[0] += 1
    took, CLOCK[0] = time.time() - CLOCK[0], time.time()
    print(("ĐẠT   " if cond else "HỎNG  ") + name + (f"  [{took:.0f} s]" if took >= 3 else "") + ("" if cond else f"   -> {str(got)[:600]}"), flush=True)
    if not cond:
        FAIL.append(name)


def main(base: Path) -> int:
    import tao_mau_xref as tao_mau
    from lpspec.parallel import safe_workers
    from lpspec.xref import cad
    from lpspec.xref.cad import cmd
    from lpspec.xref.project import ProfileError
    from lpspec.xref.service import XrefMep
    t0 = time.time()
    h = XrefMep.health()
    ok("máy đủ AutoCAD và thư viện", h["ok"], h)
    if not h["ok"]:
        return 2
    P = tao_mau.make(base)
    X = XrefMep(P, work=base / "lam-viec")
    J = X.J
    v = X.validate()
    ok("hồ sơ mẫu hợp lệ, gốc toạ độ tự tìm được", v["ok"] and not v["warnings"], v)
    ok("gốc tự tìm đúng điểm chèn xref", J.offset("NUOC", "2") == (100000.0, 50000.0), J.offset("NUOC", "2"))
    from lpspec.xref import zones
    z = zones.resolve(J, "HL", "1")
    ok("vùng hành lang ôm thêm trục kỹ thuật", z.bounds[3] > 8500 and z.area > 16000 * 2000, z.bounds)

    # ---- luật chọn ghi chú (không cần AutoCAD)
    from shapely.geometry import Polygon, box
    from lpspec.xref import pick
    E = lambda h, t, b, **k: dict(dict(h=h, t=t, l="ONG", n="", s="", b=b), **k)
    cat = dict(off=[], e=[E("ong-can", "LINE", [1000, 5000, 4000, 5000], v=[[1000, 5000], [4000, 5000]]), E("ong-ben", "LINE", [1000, 7400, 4000, 7400], v=[[1000, 7400], [4000, 7400]]),
                          E("sat-ranh-can", "TEXT", [2000, 5860, 2200, 6020], s="FT"), E("sat-ranh-ben", "TEXT", [6000, 5870, 6200, 6030], s="FT"), E("van-ben", "LINE", [6000, 6100, 6300, 6100], v=[[6000, 6100], [6300, 6100]]),
                          E("dan-xa", "LEADER", [-3000, 2000, 2000, 2000], v=[[2000, 2000], [-3000, 2000]]), E("chu-xa", "MTEXT", [-5000, 1900, -3050, 2100], s="CHO THONG TIN ID"),
                          E("khoi-an", "INSERT", [-4000, 4000, 3000, 5000], n="*U1", vb=[-4000, 4000, -3000, 5000]), E("dan-truc", "LEADER", [-6000, 3000, 2000, 3000], v=[[2000, 3000], [-6000, 3000]]), E("nhan-truc", "INSERT", [-7100, 2500, -6050, 3500], n="Prev", s="DN100|SP-01")])
    q = set(pick.Picker(J.rules).run(cat, "x", (0, 0), Polygon([(0, 0), (8000, 0), (8000, 6000), (0, 6000)]), "lev")["H"])
    ok("chữ sát ranh theo nét gần nhất, ghi chú xa theo mũi tên, nhãn trục xa để cho bộ hành lang, khối chỉ có phần ẩn chạm căn thì bỏ", q == {"ong-can", "sat-ranh-can", "dan-xa", "chu-xa"}, q)

    # ---- kiểu pipe: ống dài từ khu khác vào căn, đoạn vát ngắn, đường dẫn không gắn chữ
    cat = dict(off=[], e=[E("ong-dai", "LINE", [3000, -20000, 3000, 4000], v=[[3000, -20000], [3000, 4000]]), E("vat", "LINE", [3000, 4000, 3200, 4200], v=[[3000, 4000], [3200, 4200]]), E("ong-ngang", "LINE", [3200, 4200, 6000, 4200], v=[[3200, 4200], [6000, 4200]]),
                          E("ong-qua", "LINE", [7000, -20000, 7000, 30000], v=[[7000, -20000], [7000, 30000]]), E("dan", "LEADER", [3000, 2000, 5000, 2000], v=[[3000, 2000], [5000, 2000]]), E("chu", "TEXT", [5050, 1900, 5900, 2100], s="DN20-CW"), E("chu-la", "TEXT", [5050, 900, 5900, 1100], s="KHAC")])
    q = pick.Picker(J.rules).run(cat, "x", (0, 0), Polygon([(0, 0), (8000, 0), (8000, 6000), (0, 6000)]), "pipe", layers=["ONG"])
    ok("ống dài kết thúc trong căn được cắt tại ranh, kèm đoạn vát và nhãn; ống đi qua thì bỏ", set(q["H"]) == {"vat", "ong-ngang", "dan", "chu"} and q["trim"] == ["ong-dai"], q)

    # ---- vùng gồm hai mảnh rời
    J.P["zones"]["ROI"] = dict(rects=[[0, 0, 4000, 2000], [0, 9000, 1500, 10000]], apart=True)
    J.P["zones"]["GOP"] = dict(rects=[[0, 0, 4000, 2000], [0, 9000, 1500, 10000]])
    r, g = zones.resolve(J, "ROI", "1"), zones.resolve(J, "GOP", "1")
    ok("vùng khai 'apart' giữ cả mảnh rời, không khai thì chỉ giữ mảnh lớn", abs(r.area - 9.5e6) < 1e3 and abs(g.area - 8e6) < 1e3, (r.area, g.area))
    del J.P["zones"]["ROI"], J.P["zones"]["GOP"]

    # ---- chữ trong vùng nhưng mũi tên chỉ sang khu khác
    cat = dict(off=[], e=[E("dan-ngoai", "LEADER", [-3000, 1000, 1000, 1000], v=[[-3000, 1000], [1000, 1000]]), E("chu-ngoai", "TEXT", [1020, 900, 1900, 1100], s="DN100-SP"), E("chu-trong", "TEXT", [1020, 3000, 1900, 3200], s="DN50-WP")])
    q = set(pick.Picker(J.rules).run(cat, "x", (0, 0), box(0, 0, 8000, 6000), "zone")["H"])
    ok("chữ đứng trong vùng mà mũi tên chỉ sang khu khác thì để cho khu đó", q == {"chu-trong"}, q)

    # ---- lớp mây, lớp tắt, khối động nằm sát ranh
    M = dict(l="MEP-CLOUD_Rev01")
    cat = dict(off=["TAT", "DONG"], e=[E("ghi-chu", "MTEXT", [1000, 1000, 2000, 1200], s="PIPE THROUGH BEAM", **M), E("dan-ghi-chu", "LEADER", [2050, 1100, 4000, 1100], v=[[4000, 1100], [2050, 1100]], **M), E("so-lan", "TEXT", [3000, 3000, 3200, 3200], s="01", **M),
                                       E("rev", "TEXT", [3500, 3000, 3900, 3200], s="REV 01", **M), E("may", "LWPOLYLINE", [900, 900, 2100, 1300], v=[[900, 900], [2100, 1300]], **M),
                                       E("van-def", "INSERT", [5000, 5000, 5200, 5100], n="gv", vb=[5000, 5000, 5200, 5100], l="Defpoints"), E("van-tat", "INSERT", [5000, 4000, 5200, 4100], n="gv", vb=[5000, 4000, 5200, 4100], l="TAT"),
                                       E("van-dong", "INSERT", [5000, 3000, 5200, 3100], n="gv", vb=[5000, 3000, 5200, 3100], l="DONG", fz=1), E("net-tat", "LINE", [4000, 2000, 6000, 2000], v=[[4000, 2000], [6000, 2000]], l="TAT"),
                                       E("truc-sat-ranh", "INSERT", [6000, -170, 6200, 60], n="*U2", vb=[6050, -110, 6150, 5])])
    q = set(pick.Picker(dict(J.rules, cloud_layers="CLOUD")).run(cat, "x", (0, 0), box(0, 0, 8000, 6000), "lev")["H"])
    ok("ghi chú thiết kế ở lớp mây được giữ, dấu REV bị bỏ; khối ở lớp tắt mà còn nhìn thấy thì lấy, lớp đóng băng thì không", q == {"ghi-chu", "dan-ghi-chu", "van-def", "van-tat", "truc-sat-ranh"}, q)

    # ---- cắt nét tự chồng lên chính nó (ống gió mềm)
    from shapely.geometry import LineString
    from lpspec.xref import geom
    v = [(x, y) for i in range(60) for x, y in ((i * 40, 0), (i * 40 + 20, 30), (i * 40 + 40, 0), (i * 40 + 30, 200), (i * 40 + 40, 0))]
    Z = box(-10, -10, 2000, 300)
    full, c = LineString(v), geom.cut(v, Z)
    want = sum(LineString(s).intersection(Z).length for s in zip(v, v[1:]) if s[0] != s[1])
    ok("đường tự chồng: đo và cắt không mất đoạn nào, kể cả đoạn dưới 50 mm", abs(sum(LineString(p).length for p in c) - want) < 1 and abs(geom.inside(full, Z) - want) < 1 and full.intersection(Z).length < want - 1000, (len(c), want))

    # ---- dựng và kiểm
    A, B = X.build("can-ho"), X.build("hanh-lang")
    ok("dựng 4 căn và 2 hành lang", all(r["ok"] for r in A + B) and len(A + B) == 6, [r for r in A + B if not r["ok"]])
    q = {r["id"]: r["objects"] for r in A}
    ok("căn chỉ lấy đúng đối tượng của căn, bỏ mây và lớp tắt", all(o == {"N": 3, "G": 4} for o in q.values()), q)
    q = {r["id"]: r["objects"] for r in B}
    ok("hành lang lấy trục chính, van, nhãn, đường dẫn", q["1"]["N"] == 5 and q["1"]["G"] > q["2"]["G"], q)
    K = X.check("can-ho") + X.check("hanh-lang")
    ok("bộ kiểm độc lập cho qua cả 6 bộ", all(r["ok"] for r in K), [r for r in K if not r["ok"]])
    from lpspec.xref import build, catalog, grid
    m = build.ledger(J, "can-ho", "1/A1")
    ok("khối gv trùng tên khác hình được đổi tên", any("gv" in r["blk"] for r in m["rename"].values()), m["rename"])
    ok("lớp ONG trùng tên khác màu được đổi tên", any("ONG" in r["lay"] for r in m["rename"].values()), m["rename"])
    d = J.out() / m["names"]["dwg"]
    x = J.out() / m["names"]["ref"]
    cx = catalog.ensure([("thu_x", x, J.work / "kiem", [])])["thu_x"]
    ext = [e["b"] for e in cx["e"] if e["b"]]
    ok("xref kiến trúc chỉ còn căn A1", max(b[2] for b in ext) < 8200 and max(b[3] for b in ext) < 7100, max(b[2] for b in ext))
    ok("bỏ lớp nhãn diện tích trong xref", not any(e["l"] == "KT-DIENTICH" for e in cx["e"]))

    # ---- cố tình làm hỏng: mỗi lỗi một bản sao, bộ kiểm phải báo
    ok("mỗi khung có đủ trục 1, 2, A, B và trục xiên, không lấy đường không tên", {"1", "2", "A", "B"} <= {a["name"] for a in m["frame"]["axes"]} and all(r["axes"] >= 4 for r in K) and any(a["name"] == "X.1" for a in build.ledger(J, "hanh-lang", "1")["frame"]["axes"]), [a["name"] for a in m["frame"]["axes"]])
    a1, h1 = m["frame"], build.ledger(J, "hanh-lang", "1")["frame"]
    ok("căn: lưới rút gọn, mỗi trục một bóng ngay ngoài mép căn; hành lang khai day-du: trục chạy hết khung",
       a1["grid_mode"] == "gon" and all(len(a["at"]) == 1 and not (0 < a["at"][0][0] < 8000 and 0 < a["at"][0][1] < 6000) and max(abs(a["line"][0] - a["line"][2]), abs(a["line"][1] - a["line"][3])) < 2500 for a in a1["axes"])
       and h1["grid_mode"] == "day-du" and any(len(a["at"]) == 2 for a in h1["axes"]) and max(abs(a["line"][0] - a["line"][2]) for a in h1["axes"]) > 15000, (a1["axes"], h1["axes"]))
    try:
        grid.mode({"axes": "ngan"})
        ok("kiểu lưới lạ thì báo lỗi hồ sơ", False)
    except ProfileError:
        ok("kiểu lưới lạ thì báo lỗi hồ sơ", grid.mode({}) == "gon" and grid.mode({"axes": False}) == "" and grid.mode({"axes": True}) == "day-du")
    dg = geom.read(J.work / "kiem" / "thu_c.dxf") if catalog.ensure([("thu_c", d, J.work / "kiem", [])]) else None
    ok("nhãn mũi tên mang đúng kiểu chữ của nguồn, không lấy Standard của khung", [geom.leader_style(dg, e) for e in dg.modelspace().query("MULTILEADER")] == ["Standard-GIO"], [geom.leader_style(dg, e) for e in dg.modelspace().query("MULTILEADER")])
    ok("không sót ghi chú nào trong vùng", not any(r["missed"] for r in K), [r["missed"] for r in K])
    keep = base / "ban-tot.dwg"
    shutil.copyfile(d, keep)
    sel = '(setq s (ssget "_X" (list (cons 0 "{}") (cons 410 "Model")))) '
    faults = {
        "mất một đường ống": sel.format("LWPOLYLINE") + '(setq i 0) (repeat (sslength s) (setq e (ssname s i) i (1+ i)) (if (and (not k) (wcmatch (cdr (assoc 8 (entget e))) "ONG*")) (progn (entdel e) (setq k T))))',
        "một van bị dời 50 mm": '(setq s (ssget "_X" (list (cons 0 "INSERT") (cons 2 "gv*")))) (command "_.MOVE" (ssname s 0) "" "_non" "0,0" "_non" "50,0")',
        "đổi chữ cỡ ống": '(setq s (ssget "_X" (list (cons 0 "TEXT") (cons 1 "DN25")))) (setq g (entget (ssname s 0))) (entmod (subst (cons 1 "DN20") (assoc 1 g) g))',
        "van bị thay bằng khối khác hình": '(setq s (ssget "_X" (list (cons 0 "INSERT") (cons 2 "gv")))) (if (not s) (setq s (ssget "_X" (list (cons 0 "INSERT") (cons 2 "gv-NUOC"))))) (setq g (entget (ssname s 0)) n (cdr (assoc 2 g)) m nil b (tblnext "BLOCK" T)) (while b (if (and (wcmatch (cdr (assoc 2 b)) "gv*") (/= (cdr (assoc 2 b)) n)) (setq m (cdr (assoc 2 b)))) (setq b (tblnext "BLOCK"))) (entmod (subst (cons 2 m) (assoc 2 g) g))',
        "thêm nét lạ": '(entmake (list (cons 0 "LINE") (cons 8 "ONG") (list 10 1000.0 1000.0 0.0) (list 11 2000.0 1000.0 0.0)))',
        "mất một khung kiến trúc": '(setq s (ssget "_X" (list (cons 0 "INSERT") (cons 2 "KT*")))) (entdel (ssname s 0))',
        "mất lưới trục ở một khung": '(setq s (ssget "_X" (list (cons 0 "INSERT") (cons 2 "LUOI-TRUC")))) (entdel (ssname s 0))',
        "một trục bị dời 100 mm": '(setq e (cdr (assoc -2 (tblsearch "BLOCK" "LUOI-TRUC")))) (while (and e (/= "LINE" (cdr (assoc 0 (entget e))))) (setq e (entnext e))) (setq g (entget e) a (cdr (assoc 10 g)) b (cdr (assoc 11 g))) (entmod (subst (cons 11 (list (+ 100.0 (car b)) (+ 100.0 (cadr b)) 0.0)) (assoc 11 g) (subst (cons 10 (list (+ 100.0 (car a)) (+ 100.0 (cadr a)) 0.0)) (assoc 10 g) g)))',
        "đổi tên một trục": '(setq e (cdr (assoc -2 (tblsearch "BLOCK" "LUOI-TRUC")))) (while (and e (/= "TEXT" (cdr (assoc 0 (entget e))))) (setq e (entnext e))) (setq g (entget e)) (entmod (subst (cons 1 "9") (assoc 1 g) g))',
        "nhãn mũi tên bị đổi kiểu chữ": '(setq a (tblobjname "STYLE" "Standard-GIO") b (tblobjname "STYLE" "Standard") s (ssget "_X" (list (cons 0 "MULTILEADER")))) (entmod (mapcar (quote (lambda (x) (if (and (= (type (cdr x)) (quote ENAME)) (eq (cdr x) a)) (cons (car x) b) x))) (entget (ssname s 0))))',
        "lớp ống bị đổi màu": '(setq g (entget (tblobjname "LAYER" "ONG"))) (entmod (subst (cons 62 1) (assoc 62 g) g))',
    }
    faults["lưới rút gọn thừa một bóng trục"] = ('(setq G0 (entlast)) (command "_.-INSERT" "*LUOI-TRUC" "_non" "0,0" "1" "0") (setq GS (ssadd) e G0 tx nil) (while (setq e (entnext e)) (ssadd e GS) (if (= "TEXT" (cdr (assoc 0 (entget e)))) (setq tx e))) '
                                                 '(command "_.COPY" tx "" "_non" "0,0" "_non" "0,0" "") (ssadd (entlast) GS) (command "_.-BLOCK" "LUOI-TRUC" "_Y" "_non" "0,0" GS "")')
    WHERE = {n: ("can-ho", "1/A1") for n in faults}
    for n in ("mất lưới trục ở một khung", "một trục bị dời 100 mm", "đổi tên một trục"):
        faults[n + " (hành lang, lưới đầy đủ)"], WHERE[n + " (hành lang, lưới đầy đủ)"] = faults[n], ("hanh-lang", "1")

    def broken(k: int, lisp: str, at=("can-ho", "1/A1")) -> dict:
        """Làm hỏng một bản sao rồi kiểm trong thư mục làm việc riêng, để các lỗi chạy song song được."""
        W = XrefMep(P, work=base / f"hong-{k}")
        shutil.copytree(J.work, W.J.work, dirs_exist_ok=True)
        out, src = W.J.out() / build.ledger(J, *at)["names"]["dwg"], base / f"hong-{k}" / "hong.dwg"
        shutil.copyfile(out, src)
        out.unlink()
        cad.run(src, [lisp, cmd("_.SAVEAS", "2018", str(out))], "hong", 60).need()
        return W.check(at[0], [at[1]])[0]

    r = broken(99, "(princ)")
    ok("bản không bị làm hỏng, cũng đi qua đường đó, thì vẫn đạt", r["ok"], r)
    with ThreadPoolExecutor(safe_workers(4, each_gb=2.0)) as ex:
        for name, r in zip(faults, ex.map(broken, range(len(faults)), faults.values(), WHERE.values())):
            ok(f"bộ kiểm bắt được: {name}", not r["ok"] and r["problems"], r)
    d.write_bytes(d.read_bytes() + b" ")
    ok("bản đổi sau khi kiểm đạt thì không giao được", not X.deliver("can-ho", ["1/A1"], dry=True)["ok"])
    shutil.copyfile(sorted(base.glob("hong-0/*/ban-dung/" + m["names"]["dwg"].replace("\\", "/")))[0], d)
    X.check("can-ho", ["1/A1"])
    r = X.deliver("can-ho", ["1/A1"])
    ok("bộ kiểm không đạt thì không giao được", not r["ok"] and not r["copied"], r)
    shutil.copyfile(keep, d)
    ok("bản tốt lại qua kiểm", X.check("can-ho", ["1/A1"])[0]["ok"])

    # ---- giao
    r = X.deliver("can-ho", dry=True)
    ok("giao thử không chép gì", len(r["plan"]) == 8 and not (J.root / "TANG 1").exists(), r)
    r = X.deliver("can-ho")
    ok("giao 4 căn, mở lại tại chỗ thấy đủ khung", r["ok"] and r["copied"] == 8 and r["opened"] == 4, r)
    r = X.deliver("can-ho")
    ok("giao lại lần hai không chép gì", r["ok"] and r["copied"] == 0, r)
    t = J.root / m["names"]["dwg"]
    t.write_bytes(t.read_bytes() + b" ")
    r = X.deliver("can-ho", ["1/*"])
    ok("tệp đã giao bị người dùng sửa thì không ghi đè", not r["ok"] and not r["copied"], r)
    r = X.deliver("can-ho", ["1/*"], replace=True)
    ok("cho phép thay thì cất bản cũ trước", r["ok"] and r["copied"] == 1 and Path(r["backup"]).is_dir(), r)
    J.P["protected"] = ["TANG 2"]
    t2 = J.root / J.names("can-ho", J.items("can-ho")["2/A1"])["dwg"]
    t2.write_bytes(t2.read_bytes() + b" ")
    r = X.deliver("can-ho", ["2/*"], replace=True)
    ok("thư mục không được đụng thì chặn cả khi cho thay", not r["ok"] and not r["copied"], r)
    J.P["protected"] = []
    ok("kiểm được cả bộ đã giao", X.check("can-ho", ["1/A2"], delivered=True)[0]["ok"])

    # ---- mặt bằng tổng thể, so sánh
    f = X.floor("1", "can-ho")
    ok("mặt bằng tổng thể link xref tương đối", f["ok"] and len(f["layouts"]) == 3 and f["xref"].startswith("..\\Xref\\"), f)
    f = X.floor("1", "can-ho", bind=True)
    c = catalog.ensure([("thu_b", Path(f["dwg"]), J.work / "kiem", [])])["thu_b"]
    ok("mặt bằng độc lập không còn xref", f["ok"] and not c["xpath"], (f, c["xpath"]))
    r = X.compare("hanh-lang")
    ok("so hai tầng: cấp nước giống, thông gió khác một van", r["match"]["N"]["2"] == 100 and any(s == "G" and v == [1, 0] or s == "G" and v[0] == v[1] + 1 for s, _, _, v in r["counts"]), (r["match"], r["counts"]))
    ok("có Excel và PDF so sánh", all(Path(r[k]).stat().st_size > 3000 for k in ("xlsx", "pdf")))

    # ---- bản phát hành mới
    X.baseline()
    try:
        X.baseline()
        ok("không ghi đè mốc cũ", False)
    except ProfileError:
        ok("không ghi đè mốc cũ", True)
    r = X.review()
    ok("hồ sơ không đổi thì không báo gì", not r["files"] and not r["items"], r["items"])
    R2 = base / "CAD2"
    shutil.copytree(J.root, R2)
    tao_mau.save([(tao_mau.water(True), R2 / "Nuoc/NUOC.dwg"), (tao_mau.air(), R2 / "Gio/GIO.dwg")])
    Y = XrefMep(P, root=R2, work=base / "lam-viec")
    r = Y.review()
    ok("tư vấn lưu lại tệp gió nhưng không sửa: có báo tệp, không báo bộ", {f["key"] for f in r["files"]} == {"NUOC", "GIO"}, r["files"])
    ok("bản mới: chỉ căn A1 tầng 2 phải dựng lại, đúng hệ cấp nước", r["rebuild"] == {"can-ho": ["2/A1"]} and list(r["items"][0]["sys"]) == ["N"] and r["items"][0]["arch"] is None, (r["rebuild"], r["items"]))
    s = json.dumps(r["items"], ensure_ascii=False)
    ok("nêu đúng cỡ ống cũ, mới", "DN25" in s and "DN32" in s, s)
    k = Y.check("can-ho", ["2/A1"])[0]
    ok("bộ cũ kiểm với nguồn mới thì phải báo dựng lại", not k["ok"], k)
    b = Y.build("can-ho", ["2/A1"])[0]
    ok("dựng lại từ nguồn mới và qua kiểm", b["ok"] and b["objects"]["N"] == 4 and Y.check("can-ho", ["2/A1"])[0]["ok"], b)
    Y.accept()
    ok("chấp nhận xong, rà lại không còn gì", not Y.review()["items"])

    print(f"\n{N[0] - len(FAIL)}/{N[0]} mục đạt, {time.time() - t0:.0f} giây" + ("" if not FAIL else "\nHỎNG: " + "; ".join(FAIL)))
    return 1 if FAIL else 0


if __name__ == "__main__":
    for f in (sys.stdout, sys.stderr):
        f.reconfigure(encoding="utf-8")
    if len(sys.argv) > 1:
        B, tmp = Path(sys.argv[1]), None
    else:
        B = tmp = Path(tempfile.mkdtemp(prefix="xref-tu-kiem-"))
    code = main(B)
    if tmp and not code:
        shutil.rmtree(tmp, ignore_errors=True)   # chỉ dọn thư mục do lượt chạy này tạo; hỏng thì để lại cho người xem
    raise SystemExit(code)
