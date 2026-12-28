# -*- coding: utf-8 -*-
"""CỔNG phụ kiện (KL-07): co, tê, côn, chữ thập, ống mềm, bảo ôn, ống đứng, nhân tầng suy từ mạng tuyến (lpspec.fittings).

    python cong/gauntlet_phu_kien.py [--n 40] [--job <thư mục job có tuyen/>]

Đáp án KHÔNG lấy từ lõi: mỗi ca được DỰNG từ danh sách phụ kiện đã định (tê ở đây, co 45° ở kia, côn, chữ thập, cung tròn vẽ ba đoạn, khe co,
lơi chữ S, khúc gãy 4° không phải co, chữ của kiểu nét và ký hiệu tí hon bám trên ống) rồi cả mạng được xoay một góc ngẫu nhiên; lõi phải đếm ra đúng
danh sách đó. Số bảo ôn, ống đứng, số tầng tính tay từ kích thước đã dựng.

  F1  mọi ca dựng sẵn: số từng loại phụ kiện theo hệ bằng đáp án (chính xác, không dung sai)
  F2  ống mềm (theo lớp, nối miệng gió), bảo ôn (m, m² ngoài với độ dày 25), ống đứng (m với cao độ tầng 3.300), nhân 3 tầng: bằng số tính tay
  F3  lỗi cấy, mỗi kiểu phải làm F1 hoặc F2 ĐỎ: bỏ ngưỡng thẳng · dung sai co 1° · không gộp đoạn ngắn · không nối khe · bỏ bề rộng ống gió ·
      đổi cỡ tại tê đếm hai lần · bỏ nhân tầng · bỏ độ dày bảo ôn
  F4  chỉ báo trên tờ thật (nếu có job): bảng số, thời gian, bất biến (mỗi phụ kiện trỏ tới từ hai tuyến có thật, toạ độ trong trang); không có mốc
      độc lập trên bản vẽ thật nên KHÔNG chấm số, chỉ in
Thoát 0 = xanh.
"""
from __future__ import annotations

import argparse
import json
import math
import random
import sys
import time
from collections import Counter
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "core"))
from lpspec import fittings  # noqa: E402
from lpspec.quantity import K_MM  # noqa: E402

SCALE = 100
MM_PT = K_MM * SCALE
CFG = fittings.settings({"fittings": {"floors": {"by_sheet": {"CASE": 3}}, "riser": {"floor_height_mm": 3300},
                                      "insulation": [{"name": "Nước lạnh", "flows": ["HVAC · nước lạnh"], "cls": "ong", "thickness_mm": 25}]}})
DUCT = dict(flow="HVAC · ống gió", cls="ong_gio", layer="MEP-M-S-DUCT-50")


def rot(v: tuple, deg: float) -> tuple:
    a = math.radians(deg)
    return (v[0] * math.cos(a) - v[1] * math.sin(a), v[0] * math.sin(a) + v[1] * math.cos(a))


def add(p: tuple, v: tuple, k: float = 1.0) -> tuple:
    return (p[0] + v[0] * k, p[1] + v[1] * k)


class Case:
    """Một ca: danh sách đoạn + đáp án theo (hệ, loại). Toạ độ dựng trong hệ trục thẳng, xoay và tịnh tiến khi xuất."""

    def __init__(self, seed: int):
        self.rng = random.Random(seed)
        self.segs, self.want, self.dem, self.points = [], Counter(), [], []
        self.turn = self.rng.uniform(0, 90)
        self.flex_want = Counter()

    def seg(self, p, q, size="DN100", flow="F", cls="ong", layer="L-PIPE", net=0):
        self.segs.append((p, q, size, flow, cls, layer, net))

    def expect(self, flow, kind, n=1):
        self.want[(flow, kind)] += n

    def runs(self) -> list:
        out = []
        for p, q, size, flow, cls, layer, net in self.segs:
            a, b = add(rot(p, self.turn), (800, 800)), add(rot(q, self.turn), (800, 800))
            out.append({"layer": layer, "cls": cls, "flow": flow, "code": "", "size": size, "m": math.dist(a, b) * MM_PT / 1000, "line": [*a, *b], "net": net})
        return out

    def dem_rotated(self) -> list:
        out = []
        for it in self.dem:
            pts = [[*add(rot((x, y), self.turn), (800, 800)), tag, n] for x, y, tag, n in it["pts"]]
            out.append({**it, "pts": pts})
        return out


def build(seed: int) -> Case:
    c, r = Case(seed), random.Random(seed)
    n = r.randint(3, 6)
    xs = [80 * (i + 1) for i in range(n)]
    L = 80 * (n + 2)
    split_main = r.random() < 0.5                                  # ống chính vẽ liền (đi QUA nút) hay bị cắt tại nhánh: đều phải ra tê
    cuts = sorted(xs) if split_main else []
    prev = 0.0
    for x in cuts + [L]:
        c.seg((prev, 0), (x, 0), "DN100")
        prev = x
    variants = ["arc", "gap", "jog", "kink", "reducer", "plain"]
    r.shuffle(variants)
    for i, x in enumerate(xs):
        up = i % 2 == 0
        d1 = (0, 1) if up else (0, -1)
        theta = r.choice([45, 90]) + r.uniform(-3, 3)
        if i == 0:
            theta = r.choice([45, 90]) + r.choice([-3, 3])         # ít nhất một co lệch đúng 3°: dung sai 1° phải hỏng
        bsize = r.choice(["DN50", "DN100"])
        c.expect("F", fittings.TEE_RED if bsize != "DN100" else fittings.TEE)
        d2 = rot(d1, -theta if up else theta)
        corner = add((x, 0), d1, 40)
        kind = fittings.ELBOW_45 if abs(theta - 45) <= 12 else fittings.ELBOW_90
        v = variants[i % len(variants)]
        if v == "arc":                                                   # cung tròn vẽ 3 đoạn 4 pt: một co
            p = add((x, 0), d1, 36)
            c.seg((x, 0), p, bsize)
            for k in range(1, 4):
                q = add(p, rot(d1, (-theta if up else theta) * k / 3), 4)
                c.seg(p, q, bsize)
                p = q
            c.seg(p, add(p, d2, 25), bsize)
        elif v == "gap":                                                 # khe 3 + 3 pt tại góc (cung tròn đã bị bỏ khi đo)
            c.seg((x, 0), add(corner, d1, -3), bsize)
            c.seg(add(corner, d2, 3), add(corner, d2, 28), bsize)
        else:
            c.seg((x, 0), corner, bsize)
            if v == "jog":                                               # lơi: chéo 4 pt lệch 45° giữa hai đoạn song song -> hai co 45
                a = add(corner, d2, 12)
                side = rot(d2, 90)
                b = add(add(a, d2, 4 * math.cos(math.radians(45))), side, 4 * math.sin(math.radians(45)))
                c.seg(corner, a, bsize)
                c.seg(a, b, bsize)
                c.seg(b, add(b, d2, 12), bsize)
                c.expect("F", fittings.ELBOW_45, 2)
            elif v == "kink":                                            # gãy 4° giữa hai đoạn dài: không phải co
                a = add(corner, d2, 12)
                c.seg(corner, a, bsize)
                c.seg(a, add(a, rot(d2, 4), 13), bsize)
            elif v == "reducer":                                         # đổi cỡ thẳng hàng: một côn
                a = add(corner, d2, 12.5)
                c.seg(corner, a, bsize)
                c.seg(a, add(a, d2, 12.5), "DN40" if bsize != "DN40" else "DN32")
                c.expect("F", fittings.REDUCER)
            else:
                c.seg(corner, add(corner, d2, 25), bsize)
        c.expect("F", kind)
        if v == "jog" or v == "kink" or v == "reducer":
            pass
        # nhiễu tí hon bám ống chính giữa hai nhánh: chữ của kiểu nét, ký hiệu khép kín, vạch cụt
        m = x + 40
        c.seg((m, 0), (m + 2, 2), "DN100"); c.seg((m + 2, 2), (m + 4, 0), "DN100"); c.seg((m + 4, 0), (m + 6, 2), "DN100")
        for a, b in (((m, 20), (m + 3, 20)), ((m + 3, 20), (m + 3, 23)), ((m + 3, 23), (m, 23)), ((m, 23), (m, 20))):
            c.seg(a, b, "DN100")
        c.seg((m + 20, 0), (m + 20, 3), "DN100")
    # chữ thập: hai nhánh đối nhau trên ống chính liền (hoặc tại chỗ cắt)
    xc = L - 40
    c.seg((xc, 0), (xc, 40), "DN50"); c.seg((xc, 0), (xc, -40), "DN50")
    c.expect("F", fittings.CROSS)
    # hệ khác: một co 90, không được nối với hệ F dù ở gần
    c.seg((0, 20), (60, 20), "DN50", flow="G", layer="L-G"); c.seg((60, 20), (60, 80), "DN50", flow="G", layer="L-G")
    c.expect("G", fittings.ELBOW_90)
    # ống gió: tim nhánh dừng ở mép ống chính; co hai tim dừng trước góc
    w_main, w_br = 600 / MM_PT, 300 / MM_PT
    c.seg((0, -300), (300, -300), "600x400", **DUCT)
    c.seg((150, -300 + w_main / 2), (150, -200), "300x300", **DUCT)
    c.expect("HVAC · ống gió", fittings.TEE_RED)
    c.seg((400, -300), (500 - w_main / 2, -300), "600x400", **DUCT)
    c.seg((500, -300 + w_main / 2), (500, -200), "600x400", **DUCT)
    c.expect("HVAC · ống gió", fittings.ELBOW_90)
    # bảo ôn: đúng 10 m DN50 nước lạnh
    ten = 10 * 1000 / MM_PT
    c.seg((0, -500), (ten, -500), "DN50", flow="HVAC · nước lạnh", layer="MEP-M-CHILLED F-25")
    # ống mềm: lớp FLEX (hai đoạn một mạng) và đoạn cụt 15 pt cạnh miệng gió
    c.seg((0, -600), (20, -590), "Ø200", flow="HVAC · ống gió", cls="ong_gio", layer="MEP-M-FLEX-DUCT", net=99)
    c.seg((20, -590), (40, -600), "Ø200", flow="HVAC · ống gió", cls="ong_gio", layer="MEP-M-FLEX-DUCT", net=99)
    c.seg((200, -600), (200, -585), "200x200", **DUCT)
    c.dem = [{"name": "Miệng gió có ghi cỡ và tên", "sheet": "AIR TERMINAL", "pts": [[200, -575, "", 1]]},
             {"name": "Ống đứng · CW", "sheet": "", "pts": [[1, 1, "CW-01", 1], [2, 2, "CW-02", 1]]}]
    c.flex_want = Counter({fittings.FLEX_LAYER: 1, fittings.FLEX_TERMINAL: 1})
    return c


def grade_case(c: Case, cfg: dict = CFG) -> tuple[dict, Counter, list]:
    pk = fittings.of_sheet(c.runs(), "CASE", "new", "HVAC", c.dem_rotated(), "", cfg, MM_PT)
    got = Counter((it["flow"], it["kind"]) for it in pk["items"])
    diff = [f"{flow} · {kind}: muốn {c.want[(flow, kind)]} được {got[(flow, kind)]}" for flow, kind in sorted(set(c.want) | set(got)) if c.want[(flow, kind)] != got[(flow, kind)]]
    return pk, got, diff


def grade_extras(c: Case, pk: dict) -> list:
    bad = []
    flex = Counter(it["kind"] for it in pk["flex"]["items"])
    if flex != c.flex_want:
        bad.append(f"ống mềm: muốn {dict(c.flex_want)} được {dict(flex)}")
    ins = {(g["name"], g["size"]): g for g in pk["insulation"]}
    g = ins.get(("Nước lạnh", "DN50"))
    want_m2 = math.pi * (0.0603 + 0.05) * 10
    if not g or abs(g["m"] - 10) > 0.02 or g["m2"] is None or abs(g["m2"] - want_m2) > 0.02:
        bad.append(f"bảo ôn: muốn 10 m và {want_m2:.2f} m², được {g and (g['m'], g['m2'])}")
    rs = pk["risers"]
    if len(rs) != 1 or rs[0]["n"] != 2 or rs[0]["m"] is None or abs(rs[0]["m"] - 2 * 3.3 * 3) > 1e-6:
        bad.append(f"ống đứng: muốn 2 trục · 19,8 m, được {rs}")
    tot = fittings.totals([pk], {"old": {}, "new": {"CASE": {}}})
    tee = [r for r in tot["fittings"] if r["kind"] in (fittings.TEE, fittings.TEE_RED) and r["flow"] == "F"]
    if pk["floors"]["n"] != 3 or not tee or any(r["new_x"] != 3 * r["new"] for r in tee):
        bad.append(f"nhân tầng: floors={pk['floors']}, tê new/new_x={[(r['new'], r['new_x']) for r in tee]}")
    return bad


def planted(cases: list) -> dict:
    """Mỗi kiểu lỗi cấy -> số ca bị lệch (phải > 0)."""
    out = {}

    def count(cfg=CFG, extra=False):
        n = 0
        for c in cases:
            pk, _got, diff = grade_case(c, cfg)
            n += bool(diff) or (extra and bool(grade_extras(c, pk)))
        return n

    out["bỏ ngưỡng thẳng (straight_deg = 0)"] = count({**CFG, "straight_deg": 0.0})
    out["dung sai co 1°"] = count({**CFG, "elbow_tol_deg": 1.0})
    out["không gộp đoạn ngắn (short_mm = 0)"] = count({**CFG, "short_mm": 0.0})
    out["không nối khe (gap_pt = 0)"] = count({**CFG, "gap_pt": 0.0})
    with mock.patch.object(fittings, "_widths", lambda runs: [0.0] * len(runs)):
        out["bỏ bề rộng ống gió"] = count()
    real = fittings.items_of

    def double(runs, cfg, mm_pt=None):
        items, ends = real(runs, cfg, mm_pt)
        extra = [{**it, "kind": fittings.REDUCER} for it in items if it["kind"] == fittings.TEE_RED]
        return items + extra, ends
    with mock.patch.object(fittings, "items_of", double):
        out["đổi cỡ tại tê đếm hai lần"] = count()
    with mock.patch.object(fittings, "floors_of", lambda key, levels, cfg: {"n": 1, "source": "mac_dinh", "levels": levels}):
        out["bỏ nhân tầng"] = count(extra=True)
    real_p = fittings.perimeter_mm
    with mock.patch.object(fittings, "perimeter_mm", lambda cls, size, od, t: real_p(cls, size, od, None)):
        out["bỏ độ dày bảo ôn"] = count(extra=True)
    return out


def real_sheets(job: Path, keys: list) -> list:
    rows = []
    pairs = {p["key"]: p for p in json.loads((job / "pairs.json").read_text(encoding="utf-8"))["pairs"]}
    for key in keys:
        for side in ("new", "old"):
            f = job / "tuyen" / side / f"{key}.json"
            if not f.is_file():
                continue
            d = json.loads(f.read_text(encoding="utf-8"))
            t0 = time.perf_counter()
            pk = fittings.of_sheet(d["runs"], key, side, d["group"], d.get("dem", []), pairs[key].get("levels", ""), fittings.settings(), K_MM * d["scale"])
            dt = time.perf_counter() - t0
            bad = [it for it in pk["items"] if len(it["runs"]) < 2 or any(not 0 <= i < len(d["runs"]) for i in it["runs"]) or not (0 <= it["x"] <= 4000 and 0 <= it["y"] <= 3000)]
            rows.append((key, side, len(d["runs"]), dt, Counter(it["kind"] for it in pk["items"]), len(pk["flex"]["items"]), sum(g["m"] for g in pk["insulation"]), len(bad)))
    return rows


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=40)
    ap.add_argument("--job", default=r"D:\66.QLTK-SPEC\_out\prj-30_7-vs-30_11")
    a = ap.parse_args()
    fails: list = []

    def check(ok: bool, text: str) -> None:
        print(("  đạt  " if ok else "  HỎNG ") + text, flush=True)
        if not ok:
            fails.append(text)

    t0 = time.perf_counter()
    cases = [build(seed) for seed in range(a.n)]
    print(f"F1 {a.n} ca dựng sẵn, xoay ngẫu nhiên, đáp án theo cấu tạo")
    bad, total = [], Counter()
    for seed, c in enumerate(cases):
        pk, got, diff = grade_case(c)
        total += got
        if diff:
            bad.append(f"ca {seed} (xoay {c.turn:.0f}°): " + "; ".join(diff))
    print("         tổng đếm được: " + " · ".join(f"{k[1]} {v}" for k, v in sorted(total.items(), key=lambda kv: str(kv[0]))))
    check(not bad, f"{a.n - len(bad)}/{a.n} ca đúng từng loại" + ("\n         " + "\n         ".join(bad[:6]) if bad else ""))
    print("F2 ống mềm, bảo ôn, ống đứng, nhân tầng")
    extra = [f"ca {seed}: " + "; ".join(e) for seed, c in enumerate(cases) if (e := grade_extras(c, grade_case(c)[0]))]
    check(not extra, f"{a.n - len(extra)}/{a.n} ca đúng số tính tay" + ("\n         " + "\n         ".join(extra[:4]) if extra else ""))
    print("F3 lỗi cấy phải bị bắt")
    for name, n in planted(cases).items():
        check(n > 0, f"{name}: {n}/{a.n} ca lệch")
    job = Path(a.job)
    if (job / "tuyen" / "new").is_dir():
        print("F4 chỉ báo trên tờ thật (không chấm số, chỉ in; bất biến phải đạt)")
        print("         tờ               bộ   tuyến   giây  co45 co90 khác  côn   tê têthu chữT nhiều  mềm  bảo ôn m")
        rows = real_sheets(job, ["R-10113-ZNA", "P-10124-ZNA", "M-10120-ZNA", "M-10112-ZNA", "E-10205-ZNA"])
        for key, side, n, dt, k, flex, ins, nbad in rows:
            print(f"         {key:16s} {side:4s} {n:6d} {dt:6.2f} {k[fittings.ELBOW_45]:5d} {k[fittings.ELBOW_90]:4d} {k[fittings.ELBOW_OTHER]:4d} {k[fittings.REDUCER]:4d} {k[fittings.TEE]:4d} {k[fittings.TEE_RED]:5d} {k[fittings.CROSS]:4d} {k[fittings.MANY]:5d} {flex:4d} {ins:9.1f}" + (f"   BẤT BIẾN HỎNG {nbad}" if nbad else ""))
        check(all(r[-1] == 0 for r in rows) and bool(rows), f"bất biến trên {len(rows)} tờ: mọi phụ kiện trỏ tới từ hai tuyến có thật, toạ độ trong trang")
    else:
        print("F4 không có job thật để in chỉ báo")
    print(f"\n{'XANH' if not fails else f'ĐỎ — {len(fails)} mục hỏng'} · {time.perf_counter() - t0:.0f} s")
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
