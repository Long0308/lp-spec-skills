# -*- coding: utf-8 -*-
"""Bản đồ không gian của căn từ nền kiến trúc: tường, vách, cửa, bê tông, hộp trục, phòng, và hướng từ từng điểm đấu ống về trục đứng cùng hệ.

  tường     vùng HATCH mà hồ sơ khai là tường, rồi cặp nét song song cách nhau bằng bề dày tường ở chỗ không có hatch. Không dựa vào tên lớp của nét.
  phòng     tô loang trên lưới ô: tường, bê tông và mọi nét nằm ngay trên nền là vật chắn; ô thông ra mép bản vẽ là ngoài căn. Nét trong khối nội thất không chắn.
  hộp trục  khung chữ nhật có hai đường chéo bằng nhau cắt nhau ở giữa.

Chỉ ĐO và ghi quan hệ, không định tuyến. Mặt bằng không có cao độ: `tran_z`, `day_san_z`, `day_dam_z` để null kèm lý do, bước Revit điền.
"""
from __future__ import annotations

import math
import re
from collections import Counter, defaultdict

from .plan_graph import r1
from .plan_source import LINES, bbox, centre, gap_to_box, inside
from .plan_symbols import angle, seg_dist, turn

DEFAULTS = {"o_luoi_mm": 20.0, "tuong_day_mm": [60.0, 350.0], "tuong_dai_mm": 300.0, "phong_nho_nhat_m2": 0.8, "phong_hep_nhat_mm": 400.0, "ap_tuong_mm": 150.0, "ke_nhau_mm": 300.0, "bit_khe_mm": 180.0,
            "hop_truc_mm": [150.0, 3000.0], "hop_truc_lech": 0.04, "tim_bon_cau_mm": 300.0, "tim_bon_cau_lech_mm": 10.0, "le_mm": 400.0}
NO_Z = "mặt bằng CAD không ghi cao độ; chờ bước Revit đo"


def _depth(e) -> int:
    """Độ sâu block tính từ nền: 0 là nét vẽ ngay trên nền, từ 1 trở lên là nằm trong một khối (cửa, nội thất, thiết bị)."""
    return len(e["trong"])


def _unwrap(ents: list, shell: str | None) -> list:
    """Ghi `trong` = [(tên khối, handle)] không kể tệp nền và các khối chỉ là vỏ bọc cả bản vẽ (`khoi_vo_rx`, ví dụ bản xuất Revit chèn nguyên khối)."""
    rx = re.compile(shell, re.I) if shell else None
    out = []
    for e in ents:
        pairs = list(zip(e["khoi"], e["chen"]))[1 if e["nen"] else 0:]
        out.append({**e, "trong": [p for p in pairs if not (rx and rx.search(p[0]))]})
    return out


def area(p) -> float:
    return abs(sum(p[i - 1][0] * p[i][1] - p[i][0] * p[i - 1][1] for i in range(len(p)))) / 2


def edges_of(p) -> list:
    return [(p[i - 1], p[i]) for i in range(len(p)) if math.dist(p[i - 1], p[i]) > 1]


def thickness(p) -> tuple:
    """(bề dày, dài nhất) của một đa giác tường: khoảng cách nhỏ nhất giữa hai cạnh song song đối diện có quãng chồng nhau dài hơn khoảng cách đó."""
    best, E = None, edges_of(p)
    for i, (a, b) in enumerate(E):
        for c, d in E[:i]:
            if turn(angle(a, b), angle(c, d)) > 2:
                continue
            n = math.dist(a, b)
            ux, uy = (b[0] - a[0]) / n, (b[1] - a[1]) / n
            t = sorted((q[0] - a[0]) * ux + (q[1] - a[1]) * uy for q in (c, d))
            lap = min(n, t[1]) - max(0.0, t[0])
            gap = abs((c[0] - a[0]) * uy - (c[1] - a[1]) * ux)
            if gap > 10 and lap >= 0.8 * gap and (best is None or gap < best[0]):
                best = (gap, lap)
    return best or (0.0, 0.0)


def shafts(lines: list, lo: float, hi: float, slack: float = 0.04) -> list:
    """Hộp có hai đường chéo: hai nét xiên dài bằng nhau, trung điểm trùng nhau, bốn đầu là bốn góc một hình chữ nhật. Người vẽ hay kéo đường chéo từ mép ô khác nên trung điểm được lệch
    `slack` lần đường chéo (không dưới 15 mm)."""
    out = []
    S = [(a, b) for a, b in lines if min(turn(angle(a, b), 0), turn(angle(a, b), 90)) > 3 and lo <= math.dist(a, b) <= hi * 1.5]
    for i, (a, b) in enumerate(S):
        for c, d in S[:i]:
            off = max(15.0, slack * math.dist(a, b))
            if abs(math.dist(a, b) - math.dist(c, d)) > 15 or math.dist(centre(bbox([a, b])), centre(bbox([c, d]))) > off or turn(angle(a, b), angle(c, d)) < 5:
                continue
            box = bbox([a, b, c, d])
            if not any(math.dist(box[:2], o[:2]) < 15 and math.dist(box[2:], o[2:]) < 15 for o in out):
                out.append(box)
    return sorted(out)


def pair_walls(lines: list, taken, cfg: dict) -> list:
    """Vách vẽ bằng hai nét song song, không có hatch: hai nét cùng phương cách nhau trong dải bề dày, chồng nhau đủ dài, không có nét song song nào ở giữa.
    `taken(điểm)` đúng khi chỗ đó đã là tường."""
    lo, hi = cfg["tuong_day_mm"]
    S = sorted(((a, b) if tuple(a) <= tuple(b) else (b, a) for a, b in lines if math.dist(a, b) >= cfg["tuong_dai_mm"]), key=lambda s: (-math.dist(*s), s))
    out = []
    for i, (a, b) in enumerate(S):
        n = math.dist(a, b)
        ux, uy = (b[0] - a[0]) / n, (b[1] - a[1]) / n
        same = [o for o in S if o is not S[i] and turn(angle(*o), angle(a, b)) <= 1]
        off = lambda q: (q[1] - a[1]) * ux - (q[0] - a[0]) * uy
        span = lambda o: sorted((q[0] - a[0]) * ux + (q[1] - a[1]) * uy for q in o)
        for c, d in S[i + 1:]:
            if turn(angle(a, b), angle(c, d)) > 1:
                continue
            gap = off(c)
            if not lo <= abs(gap) <= hi:
                continue
            t = span((c, d))
            t0, t1 = max(0.0, t[0]), min(n, t[1])
            if t1 - t0 < max(cfg["tuong_dai_mm"], 1.5 * abs(gap)):
                continue
            P = lambda t, s: (a[0] + ux * t - uy * s, a[1] + uy * t + ux * s)
            mid = P((t0 + t1) / 2, gap / 2)
            if taken(mid) or any(_in(mid, o["p"]) for o in out):
                continue
            sign = math.copysign(1, gap)
            if any(lo <= off(o[0]) * sign <= abs(gap) - 5 and min(t1, span(o)[1]) - max(t0, span(o)[0]) > 0.5 * (t1 - t0) for o in same if o is not (c, d)):
                continue
            out.append({"p": [P(t0, 0), P(t1, 0), P(t1, gap), P(t0, gap)], "day": abs(gap), "dai": t1 - t0})
    return out


def _in(p, poly) -> bool:
    from .plan_clearance import in_polygon
    return in_polygon(p, poly)


def build(g, ents: list, fr: list, prof: dict, net, nsyms: list, nfix: list, ids: dict, flat: list, owner, warn: list) -> dict:
    """Thêm nút và cạnh không gian vào đồ thị `g`; trả phần tóm tắt."""
    from . import electrical_route, electrical_shop
    kt = prof["kien_truc"]
    cfg = {**DEFAULTS, **{k: v for k, v in (kt.get("khong_gian") or {}).items() if not k.startswith("_")}}
    netd = set(prof["mang"]["bo_mon"])
    ks = [i for i, f in enumerate(fr) if f["bo_mon"] in netd or not f["bo_mon"]]
    skip, own = kt.get("bo_lop_rx"), kt.get("lop_nen_rx")
    base = [e for e in ents if e["k"] in ks[:1] and (e["nen"] or (own and re.search(own, e["lop"]))) and not (skip and re.search(skip, e["lop"]))]
    base = _unwrap(base, kt.get("khoi_vo_rx"))
    if not base:
        warn.append({"ma": "khong_nen", "chu": "không có nền kiến trúc: không dựng được bản đồ không gian, không đếm được chỗ xuyên tường"})
        return {"tuong": 0, "tuong_cap_net": 0, "phong": [], "cua": 0, "cot_be_tong": 0, "hop_truc": 0, "xuyen_tuong": 0, "xuyen_xien": 0, "tuyen_xuyen_tuong": 0, "qua_be_tong": 0, "bon_cau_cach_tuong": []}

    # ---- vật chắn
    meaning = [(re.compile(h["lop_rx"]), h["nghia"]) for h in kt.get("vung_hatch") or []]
    walls, concrete = [], []
    for e in base:
        if e["t"] != "HATCH" or not e["hatch"] or _depth(e) > 0:
            continue
        kind = next((m for rx, m in meaning if rx.search(e["lop"])), None)
        for loop in e["hatch"]["vong"][:1]:
            if kind == "be_tong":
                concrete.append((e, loop))
            elif kind == "tuong" and area(loop) > 2500:
                walls.append((e, loop))
    loose = [(a, b) for e in base if e["t"] in LINES and _depth(e) == 0 for a, b in zip(e["p"], e["p"][1:]) if math.dist(a, b) > 1]
    axis = kt.get("lop_truc_rx")
    solid = [(a, b) for e in base if e["t"] in LINES and _depth(e) == 0 and not (axis and re.search(axis, e["lop"])) for a, b in zip(e["p"], e["p"][1:]) if math.dist(a, b) >= 30]
    boxes = shafts(loose, *cfg["hop_truc_mm"], cfg["hop_truc_lech"])
    diag = lambda a, b: any(inside(x, a, 5) and inside(x, b, 5) and turn(angle(a, b), 0) > 3 and turn(angle(a, b), 90) > 3 for x in boxes)
    solid = [s for s in solid if not diag(*s)]
    known = [p for _, p in walls] + [p for _, p in concrete]
    pairs = pair_walls(solid, lambda q: any(inside(bbox(p), q) and _in(q, p) for p in known) or any(inside(x, q) for x in boxes), cfg)

    wall_id = []
    for e, p in walls:
        d, n = thickness(p)
        wall_id.append((g.node("tuong", e["hatch"]["mau"], [tuple(map(round, q)) for q in p], hinh=r1(p), be_day_mm=round(d, 1), dai_mm=round(n, 1), nguon="hatch", mau_hatch=e["hatch"]["mau"], lop=e["lop"], do_chac="do"), p))
    for w in pairs:
        wall_id.append((g.node("tuong", "cap_net", [tuple(map(round, q)) for q in w["p"]], hinh=r1(w["p"]), be_day_mm=round(w["day"], 1), dai_mm=round(w["dai"], 1), nguon="cap_net", mau_hatch=None, lop="", do_chac="suy"), w["p"]))
    for e, p in concrete:
        g.node("cot_be_tong", [tuple(map(round, q)) for q in p], hinh=r1(p), bb=r1(bbox(p)), lop=e["lop"], cam_di_ong=True)

    # ---- hộp trục
    risers = list(net.shaft_of)
    home = {i: min(((gap_to_box(x, nsyms[i]["xy"]), n) for n, x in enumerate(boxes)), default=(1e18, -1)) for i in risers}
    for n, x in enumerate(boxes):
        mine = [i for i in risers if home[i] <= (60, n) and home[i][1] == n]
        b = g.node("hop_truc", tuple(map(round, x)), bb=r1(x), so_truc=len(mine), cam_di_ong=not mine, nguon="khung có hai đường chéo")
        for i in mine:
            g.edge("truc_trong_hop", ids["sym"][i], b)
    lone = [i for i in risers if home[i][0] > 60]
    for c in sorted({net.shaft_of[i] for i in lone}):                    # cụm trục mà nền không vẽ hộp: lấy hình bao cụm, ghi là suy
        pts = [nsyms[i] for i in lone if net.shaft_of[i] == c]
        x = bbox([(s["xy"][0] + d * (s["ban_kinh"] + 50), s["xy"][1] + d * (s["ban_kinh"] + 50)) for s in pts for d in (-1, 1)])
        b = g.node("hop_truc", tuple(map(round, x)), bb=r1(x), so_truc=len(pts), cam_di_ong=False, nguon="suy: hình bao cụm trục, nền không vẽ hộp quanh trục")
        for i in lone:
            if net.shaft_of[i] == c:
                g.edge("truc_trong_hop", ids["sym"][i], b)

    # ---- cửa
    doors = _doors(base, kt)
    door_id = {n: g.node("cua", d["khoi"], tuple(map(round, centre(d["bb"]))), bb=r1(d["bb"]), khoi=d["khoi"], rong_mm=round(d["rong"], 1), kieu=d["kieu"]) for n, d in enumerate(doors)}

    # ---- phòng
    rooms, label_at, touch = _rooms(solid, known + [w["p"] for w in pairs], boxes, _screens(base, kt), cfg)
    room_id = {}
    for n, rm in rooms.items():
        have = Counter(f["loai"] for f in nfix if label_at(centre(f["bb"])) == n)
        name, why = _room_name(have, kt, base, label_at, n)
        room_id[n] = g.node("phong", tuple(map(round, centre(rm["bb"]))), round(rm["m2"], 1), ten=name, ten_theo=why, hinh=r1(rm["p"]), bb=r1(rm["bb"]), dien_tich_m2=round(rm["m2"], 2), duoc_di_ong=True)
        g.edge("tran_cua_phong", g.node("vung_tran", tuple(map(round, centre(rm["bb"]))), round(rm["m2"], 1), hinh=r1(rm["p"]), tran_z=None, day_san_z=None, day_dam_z=None, ly_do=NO_Z), room_id[n])
    for j, f in enumerate(nfix):
        n = label_at(centre(f["bb"]))
        if n in room_id:
            g.edge("thiet_bi_thuoc_phong", ids["fix"][j], room_id[n])
        d, w = min(((min((_seg_box(a, b, f["bb"]) for a, b in edges_of(p)), default=1e18), i) for i, p in wall_id), default=(1e18, None))
        if d <= cfg["ap_tuong_mm"]:
            g.edge("thiet_bi_ap_tuong", ids["fix"][j], w, cach_mm=round(d, 1))
    for i, p in wall_id:
        sides = sorted(n for n in touch(p) if n in room_id)
        for x, a in enumerate(sides):
            for b in sides[x + 1:]:
                g.edge("phong_ke_phong", room_id[a], room_id[b], qua=i)
    for n, d in enumerate(doors):
        for r in sorted(m for m in touch(_box(d["bb"])) if m in room_id):
            g.edge("cua_cua_phong", door_id[n], room_id[r])
    open_fix = [f["ten"] for f in nfix if label_at(centre(f["bb"])) not in room_id and f["loai"] in ("bon_cau", "bon_tam", "lavabo")]
    if open_fix:
        warn.append({"ma": "phong_ho", "chu": f"không khép được phòng quanh: {', '.join(sorted(set(open_fix)))}"})

    # ---- tuyến xuyên tường (electrical_route), tuyến qua bê tông
    level = lambda a, b: min(turn(angle(a, b), 0), turn(angle(a, b), 90)) <= 1
    faces = electrical_shop.split_faces(sorted({(tuple(map(round, a)), tuple(map(round, b))) for _, p in wall_id for a, b in edges_of(p) if level(a, b)}), prof["nguong"]["tuong_ngan_nhat_mm"])
    W, n_cross, skew = electrical_route.Walls(faces, 1.0), 0, 0
    rcfg = {**electrical_route.DEFAULTS, "tol_mm": 1.0}
    for n, ln in enumerate(flat):
        for h in electrical_route.crossings([ln["a"], ln["b"]], W, rcfg):
            if h["thick"] < 30:
                continue                                                 # một mặt lẻ: nét chạm mép tường, không phải xuyên
            d = turn(angle(ln["a"], ln["b"]), 0)
            i = g.node("cho_xuyen_tuong", ln["he"], tuple(map(round, h["pt"])), xy=r1(h["pt"]), he=ln["he"], day_mm=round(h["thick"], 1), vuong_goc=h["perp"], goc_do=90.0 if h["perp"] else round(min(d, 90 - d), 1))
            g.edge("xuyen_tuong", owner(n, h["pt"]), i)
            w = min(((0.0 if _in(h["pt"], p) else min(seg_dist(h["pt"], a, b)[0] for a, b in edges_of(p)), k) for k, p in wall_id), default=(1e18, None))
            if w[0] <= 60:
                g.edge("cho_xuyen_cua_tuong", i, w[1])
            n_cross += 1
            skew += not h["perp"]
    routes = electrical_route.summary([[ln["a"], ln["b"]] for ln in flat], W, rcfg)
    through = 0
    for n, ln in enumerate(flat):
        for c in g.of("cot_be_tong"):
            steps = max(2, int(math.dist(ln["a"], ln["b"]) // 25))
            hit = [q for q in ((ln["a"][0] + (ln["b"][0] - ln["a"][0]) * t / steps, ln["a"][1] + (ln["b"][1] - ln["a"][1]) * t / steps) for t in range(steps + 1)) if _in(q, c["hinh"])]
            if hit:
                g.edge("di_qua_be_tong", owner(n, hit[0]), c["id"], dai_mm=round(math.dist(hit[0], hit[-1]), 1))
                through += 1

    _to_risers(g, net, nsyms, ids["sym"], wall_id)
    toilets = _toilets(nfix, net, nsyms, ids["fix"], g, wall_id, solid, cfg, warn)
    return {"tuong": len(wall_id), "tuong_cap_net": len(pairs), "phong": [{"ten": g.by[i]["ten"], "m2": g.by[i]["dien_tich_m2"]} for i in room_id.values()], "cua": len(doors), "cot_be_tong": len(concrete), "hop_truc": len(g.of("hop_truc")),
            "xuyen_tuong": n_cross, "xuyen_xien": skew, "tuyen_xuyen_tuong": routes["crossing"], "qua_be_tong": through, "bon_cau_cach_tuong": toilets, "dam": kt.get("lop_dam_rx") or "hồ sơ không khai lớp dầm: chưa đọc dầm",
            "vung_di_ong": {"duoc_di": list(room_id.values()), "cam": [n["id"] for n in g.nodes if n.get("cam_di_ong")], "ghi_chu": "tuyến đã có của mọi hệ nằm ở khoang_ho.tuyen"}}


def _box(b) -> list:
    return [(b[0], b[1]), (b[2], b[1]), (b[2], b[3]), (b[0], b[3])]


def _seg_box(a, b, box) -> float:
    """Khoảng cách từ hình bao tới một cạnh tường (0 khi chạm)."""
    n = max(1, int(math.dist(a, b) // 50))
    return min(gap_to_box(box, (a[0] + (b[0] - a[0]) * t / n, a[1] + (b[1] - a[1]) * t / n)) for t in range(n + 1))


def _grouped(base: list, rx: str | None) -> list:
    """[(tên khối, [thực thể])] của khối ngoài cùng khớp tên."""
    out = defaultdict(list)
    if rx:
        r = re.compile(rx, re.I)
        for e in base:
            if e["trong"] and r.search(e["trong"][0][0]):
                out[e["trong"][0]].append(e)
    return [(k[0], es) for k, es in sorted(out.items(), key=lambda x: str(x[0]))]


def _doors(base: list, kt: dict) -> list:
    """Cửa: khối khớp `cua_rx`, và cung mở cánh vẽ rời ngay trên nền (ARC bán kính 500–1300). Bề rộng là bán kính cung mở lớn nhất, không có cung thì cạnh dài hình bao."""
    from .plan_symbols import arc_centre

    def radius(e) -> float:
        """Bán kính của cung mở cánh; cung quét dưới 60° (móc áo, bo góc) trả 0."""
        c = arc_centre(e["p"])
        r = math.dist(c, e["p"][0]) if c else 0.0
        return r if r and math.dist(e["p"][0], e["p"][-1]) >= r else 0.0
    out = []
    for name, es in _grouped(base, kt.get("cua_rx")):
        b = bbox([q for e in es for q in (e["bb"][:2], e["bb"][2:])])
        arcs = [radius(e) for e in es if e["t"] == "ARC" and len(e["p"]) > 2 and 300 <= radius(e) <= 1300]
        out.append({"khoi": name, "bb": b, "rong": max(arcs) if arcs else max(b[2] - b[0], b[3] - b[1]), "kieu": "mở quay" if arcs else "trượt hoặc không có cung mở"})
    for e in base:
        if e["t"] == "ARC" and _depth(e) == 0 and len(e["p"]) > 2 and 500 <= radius(e) <= 1300:
            out.append({"khoi": "", "bb": e["bb"], "rong": radius(e), "kieu": "mở quay"})
    return out


def _screens(base: list, kt: dict) -> list:
    """Nét của vách kính, khung nhôm đặt dưới dạng khối: cũng là vật chắn."""
    return [(a, b) for _, es in _grouped(base, kt.get("vach_khoi_rx")) for e in es if e["t"] in LINES for a, b in zip(e["p"], e["p"][1:])]


def _rooms(solid: list, polys: list, boxes: list, screens: list, cfg: dict):
    """({số: {"p", "bb", "m2"}}, hàm điểm -> số phòng, hàm đa giác -> các phòng chạm nó)."""
    import cv2
    import numpy as np
    pts = [q for s in solid for q in s] + [q for p in polys for q in p]
    if not pts:
        return {}, lambda q: 0, lambda p: set()
    c, m = cfg["o_luoi_mm"], cfg["le_mm"]
    x0, y0, x1, y1 = bbox(pts)
    x0, y0 = x0 - m, y0 - m
    w, h = int((x1 + m - x0) / c) + 1, int((y1 + m - y0) / c) + 1
    img = np.zeros((h, w), np.uint8)
    px = lambda q: (int(round((q[0] - x0) / c)), int(round((q[1] - y0) / c)))
    for p in polys:
        cv2.fillPoly(img, [np.array([px(q) for q in p], np.int32)], 255)
    for b in boxes:
        cv2.fillPoly(img, [np.array([px(q) for q in _box(b)], np.int32)], 255)
    for a, b in (*solid, *screens):
        cv2.line(img, px(a), px(b), 255, 1)
    shut = int(cfg["bit_khe_mm"] / c) | 1                                 # bịt khe hở nhỏ ở góc, chỗ hai nét không chạm; cửa rộng hơn nhiều nên không bị bịt nhầm
    if shut > 1:
        img = cv2.morphologyEx(img, cv2.MORPH_CLOSE, np.ones((shut, shut), np.uint8))
    n, lab, stat, _ = cv2.connectedComponentsWithStats(cv2.bitwise_not(img), connectivity=4)
    outside, rooms = {int(v) for v in np.unique(np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]]))}, {}
    k = max(3, int(cfg["phong_hep_nhat_mm"] / c))
    for i in range(1, n):
        m2 = float(stat[i, cv2.CC_STAT_AREA]) * c * c / 1e6
        if i in outside or m2 < cfg["phong_nho_nhat_m2"]:
            continue
        x, y, ww, hh = (int(stat[i, j]) for j in range(4))
        mask = np.pad((lab[y:y + hh, x:x + ww] == i).astype(np.uint8), 1)
        if not cv2.erode(mask, np.ones((k, k), np.uint8)).any():          # khe giữa hai lớp hoàn thiện, lòng tủ: dài nhưng hẹp, không phải phòng
            continue
        cs, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        big = cv2.approxPolyDP(max(cs, key=cv2.contourArea), 1.5, True)[:, 0, :]
        p = [((float(q[0]) - 1 + x) * c + x0, (float(q[1]) - 1 + y) * c + y0) for q in big]
        rooms[i] = {"p": p, "bb": bbox(p), "m2": m2}
    order = {old: new for new, old in enumerate(sorted(rooms, key=lambda i: (round(rooms[i]["bb"][0]), round(rooms[i]["bb"][1]))), 1)}
    rooms = {order[i]: v for i, v in rooms.items()}

    def label_at(q) -> int:
        a, b = px(q)
        for r in range(0, 16):                                            # tâm rơi đúng nét chắn (vách mỏng, mép chậu): nhìn sang ô kề trong 300 mm
            ring = lab[max(0, b - r):b + r + 1, max(0, a - r):a + r + 1]
            vals, cnt = np.unique(ring, return_counts=True)
            hit = [(int(k), -order[int(v)]) for v, k in zip(vals, cnt) if int(v) in order]
            if hit:
                return -max(hit)[1]
        return 0

    def touch(p) -> set:
        one = np.zeros((h, w), np.uint8)
        cv2.fillPoly(one, [np.array([px(q) for q in p], np.int32)], 1)
        r = max(2, int(60 / c))
        near = cv2.dilate(one, np.ones((2 * r + 1, 2 * r + 1), np.uint8))
        vals, cnt = np.unique(lab[near > 0], return_counts=True)
        return {order[int(v)] for v, k in zip(vals, cnt) if int(v) in order and k * c >= cfg["ke_nhau_mm"]}
    return dict(sorted(rooms.items())), label_at, touch


def _room_name(have: Counter, kt: dict, base: list, label_at, n: int) -> tuple:
    """Tên phòng: chữ trên nền nằm trong phòng, rồi luật theo thứ có trong phòng (hồ sơ `ten_phong`: "co" thiết bị hoặc "khoi_rx" nội thất)."""
    for e in base:
        if e["t"] in ("TEXT", "MTEXT", "ATTRIB") and e["chu"] and _depth(e) == 0 and re.search(kt.get("chu_phong_rx") or r"[A-ZÀ-Ỹ]{3,}", e["chu"]) and label_at(centre(e["bb"])) == n:
            return e["chu"], "chữ trên nền"
    for rule in kt.get("ten_phong") or []:
        if rule.get("co") and all(have.get(x) for x in rule["co"]):
            return rule["ten"], "suy từ thiết bị trong phòng"
        if rule.get("khoi_rx") and any(label_at(centre(bbox([q for e in es for q in (e["bb"][:2], e["bb"][2:])]))) == n for _, es in _grouped(base, rule["khoi_rx"])):
            return rule["ten"], "suy từ nội thất trong phòng"
    return "chưa rõ", ""


def _to_risers(g, net, nsyms: list, sym_id: dict, wall_id: list) -> None:
    """Từ từng điểm đấu (đầu ống thiết bị, phễu) tới trục đứng CÙNG HỆ gần nhất: vectơ phải đi, khoảng cách thẳng, các tường chắn trên đường thẳng, chiều dài theo ống đang vẽ."""
    from .plan_clearance import intersect
    for i, s in enumerate(nsyms):
        if s["loai"] not in ("dau_ong", "pheu") or i in net.shaft_of or i not in sym_id:
            continue
        cand = [(math.dist(s["xy"], nsyms[j]["xy"]), j) for j in net.shaft_of if nsyms[j]["he"] == s["he"]]
        if not cand:
            continue
        d, j = min(cand)
        a, b = s["xy"], nsyms[j]["xy"]
        walls = [w for w, p in wall_id if sum(intersect(a, b, *e) is not None for e in edges_of(p)) >= 2]
        n = net.hub.get(i)
        along = round(net.far[n], 1) if n in net.far and net.root_of.get(net.comp[n]) == ("truc", j) else None
        g.edge("huong_ve_truc", sym_id[i], sym_id[j], vecto=r1((b[0] - a[0], b[1] - a[1])), thang_mm=round(d, 1), tuong_chan=walls, theo_ong_mm=along)


def _toilets(nfix: list, net, nsyms: list, fix_id: dict, g, wall_id: list, solid: list, cfg: dict, warn: list) -> list:
    """Tim thoát bồn cầu tới mặt tường sau lưng: đo dọc trục dài của bồn, về phía đầu bồn gần tim hơn, tới mặt chắn vuông góc gần lưng bồn nhất."""
    out = []
    planes = [e for _, p in wall_id for e in edges_of(p)] + list(solid)
    for i, d in sorted(net.device.items()):
        if d["tb"] is None or nfix[d["tb"]]["loai"] != "bon_cau":
            continue
        b, c = nfix[d["tb"]]["bb"], nsyms[i]["xy"]
        ax = 0 if b[2] - b[0] > b[3] - b[1] else 1
        back, sg = min((c[ax] - b[ax], -1), (b[ax + 2] - c[ax], 1))
        rays = set()
        for p, q in planes:
            if abs(p[ax] - q[ax]) < 2 and min(p[1 - ax], q[1 - ax]) - 1 <= c[1 - ax] <= max(p[1 - ax], q[1 - ax]) + 1:
                r = (p[ax] - c[ax]) * sg
                if back - 40 <= r <= back + 250:
                    rays.add(round(r, 1))
        node = g.by[fix_id[d["tb"]]]
        if not rays:
            node["tim_cach_tuong_mm"] = None
            warn.append({"ma": "bon_cau", "chu": f"không thấy mặt tường sau lưng bồn cầu tại ({c[0]:.0f}, {c[1]:.0f}): chưa đo được tim thoát"})
            continue
        v = min(rays, key=lambda r: (abs(r - back), r))
        node["tim_cach_tuong_mm"] = v
        out.append(v)
        if abs(v - cfg["tim_bon_cau_mm"]) > cfg["tim_bon_cau_lech_mm"]:
            warn.append({"ma": "bon_cau", "chu": f"tim thoát bồn cầu cách tường sau {v:.0f}, lệch {abs(v - cfg['tim_bon_cau_mm']):.0f} so với {cfg['tim_bon_cau_mm']:.0f}", "nut": [node["id"]]})
    return out
