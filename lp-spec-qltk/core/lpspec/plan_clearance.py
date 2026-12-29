# -*- coding: utf-8 -*-
"""Chồng các hệ trên mặt TOP theo đường kính ngoài, chia ba loại: TRÙNG LÀN (lỗi), GIAO CẮT (được phép, xét cao độ), SÁT NHAU (cảnh báo).

Luật khoang trần: xét trần tầng N thì ống THOÁT là của tầng N+1 (treo dưới sàn tầng N+1), mọi hệ khác là của chính tầng N. Mặt bằng thoát của tầng N chỉ được dùng thay
mặt bằng tầng N+1 khi hồ sơ khai hai tầng đó giống nhau (`tang_dien_hinh`, có ghi nguồn). Không khai thì không chồng ống thoát với hệ khác và báo thiếu.

Đây là số đo trên mặt bằng, CHƯA có cao độ: hai tuyến đè nhau trên TOP chưa chắc va chạm. Đầu ra giữ id, hệ, đường kính ngoài, tim tuyến để lõi tính khoảng hở trong Revit dùng.
"""
from __future__ import annotations

import math
import re
from collections import defaultdict

from .plan_graph import r1
from .plan_source import LINES, bbox, centre, digest
from .plan_symbols import angle, seg_dist, turn

DEFAULTS = {"bao_mm": 120.0, "bao_mm_theo_bo_mon": {}, "bo_qua_trong_bo_mon": [], "gop_mm": 420.0, "song_song_do": 5.0, "trung_lan_mm": 60.0, "khe_mm": 25.0, "bao_on_mm": 0.0, "giu_lan": []}


def typical(prof: dict, level) -> tuple[bool, str]:
    """(mặt bằng thoát tầng N dùng được cho tầng N+1?, nguồn hoặc lý do)."""
    if level is None:
        return False, "bản vẽ không ghi tầng"
    for g in prof.get("tang_dien_hinh") or []:
        if level in g["tang"] and level + 1 in g["tang"]:
            if not g.get("nguon"):
                return False, f"hồ sơ khai tầng {level} và {level + 1} giống nhau nhưng không ghi nguồn"
            return True, g["nguon"]
    return False, f"hồ sơ chưa khai tầng {level} và {level + 1} có mặt bằng thoát giống nhau (tang_dien_hinh)"


def intersect(a, b, c, d) -> tuple | None:
    n = (b[0] - a[0]) * (d[1] - c[1]) - (b[1] - a[1]) * (d[0] - c[0])
    if abs(n) < 1e-6:
        return None
    t = ((c[0] - a[0]) * (d[1] - c[1]) - (c[1] - a[1]) * (d[0] - c[0])) / n
    u = ((c[0] - a[0]) * (b[1] - a[1]) - (c[1] - a[1]) * (b[0] - a[0])) / n
    return (a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])) if -1e-6 <= t <= 1 + 1e-6 and -1e-6 <= u <= 1 + 1e-6 else None


def nearest(a, b, c, d) -> tuple:
    """(khoảng cách hai đoạn, điểm)."""
    x = intersect(a, b, c, d)
    if x:
        return 0.0, x
    return min((seg_dist(p, *s)[0], p) for p, s in ((a, (c, d)), (b, (c, d)), (c, (a, b)), (d, (a, b))))


def in_polygon(p, poly) -> bool:
    hit = False
    for i in range(len(poly)):
        (x0, y0), (x1, y1) = poly[i - 1], poly[i]
        if (y1 > p[1]) != (y0 > p[1]) and p[0] < (x0 - x1) * (p[1] - y1) / (y0 - y1) + x1:
            hit = not hit
    return hit


def shapes(ents: list, prof: dict, disc_of) -> list:
    """Vật chiếm chỗ không phải ống: [{"ma", "ten", "bo_mon", "p" đa giác}]. `hinh`: da_giac (polyline khép), bao_khoi (hình bao từng block), hai_mep (ghép hai mép bằng `twoedge`), hop_cheo (tiết diện ống gió đứng: một đường chéo và nửa đường chéo kia)."""
    from . import twoedge
    out = []
    for rule in prof.get("vat_the") or []:
        rx = re.compile(rule["lop_rx"])
        mine = [e for e in ents if not e["nen"] and disc_of(e["k"]) == rule["bo_mon"] and rx.search(e["lop"]) and len(e["p"]) >= 2]
        polys = []
        if rule["hinh"] == "da_giac":
            polys = [e["p"] for e in mine if e["t"] in ("LWPOLYLINE", "POLYLINE") and len(e["p"]) > 3 and not e["khoi"]]
        elif rule["hinh"] == "bao_khoi":
            by = defaultdict(list)
            for e in mine:
                if e["khoi"]:
                    by[(e["k"], e["chen"][0])] += e["p"]
            for pts in by.values():
                x0, y0, x1, y1 = bbox(pts)
                polys.append([(x0, y0), (x1, y0), (x1, y1), (x0, y1)])
        elif rule["hinh"] == "hai_mep":
            mm = 50 * 25.4 / 72
            lines = [(*(v / mm for v in a), *(v / mm for v in b)) for e in mine if e["t"] in LINES and not e["khoi"] for a, b in zip(e["p"], e["p"][1:])]
            for run in (twoedge.centerlines(lines, [], mm)["runs"] if lines else []):
                (x0, y0, x1, y1), w = [v * mm for v in run["line"]], run["w"] / 2
                n = math.hypot(x1 - x0, y1 - y0) or 1.0
                ux, uy = -(y1 - y0) / n * w, (x1 - x0) / n * w
                polys.append([(x0 + ux, y0 + uy), (x1 + ux, y1 + uy), (x1 - ux, y1 - uy), (x0 - ux, y0 - uy)])
        elif rule["hinh"] == "hop_cheo":
            polys = _crossed([(a, b) for e in mine if e["t"] in LINES and not e["khoi"] for a, b in zip(e["p"], e["p"][1:])])
        out += [{"ma": rule["ma"], "ten": rule.get("ten", rule["ma"]), "bo_mon": rule["bo_mon"], "nua_cao": rule.get("nua_cao_mm"), "p": p} for p in sorted(polys, key=lambda p: centre(bbox(p)))]
    return out


def _crossed(lines: list) -> list:
    """Hộp từ một nét chéo và một nét bắt đầu ở góc KHÁC của hộp đó, đi tới tâm hoặc tới góc đối."""
    out = []
    for a, b in lines:
        x0, y0, x1, y1 = bbox([a, b])
        if min(x1 - x0, y1 - y0) < 20:
            continue
        mid, rest = ((x0 + x1) / 2, (y0 + y1) / 2), [q for q in ((x0, y0), (x1, y0), (x1, y1), (x0, y1)) if min(math.dist(q, a), math.dist(q, b)) > 5]
        if any(any(math.dist(p, r) <= 5 for r in rest) and min(math.dist(q, mid), *(math.dist(q, r) for r in rest if math.dist(p, r) > 5)) <= 5 for s in lines if s != (a, b) for p, q in (s, s[::-1])):
            box = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
            if box not in out:
                out.append(box)
    return out


def silent(ents: list, prof: dict, disc_of, found: list) -> list:
    """Vật có nét trên bản vẽ mà không luật nào dựng ra hình: [(mã, tên, số nét)]. Không báo thì nó biến mất khỏi bản chồng mà không ai biết."""
    have, strokes = {z["ma"] for z in found}, defaultdict(int)
    names = {}
    for rule in prof.get("vat_the") or []:
        names.setdefault(rule["ma"], rule.get("ten", rule["ma"]))
        rx = re.compile(rule["lop_rx"])
        strokes[rule["ma"]] = max(strokes[rule["ma"]], sum(not e["nen"] and disc_of(e["k"]) == rule["bo_mon"] and bool(rx.search(e["lop"])) and len(e["p"]) >= 2 for e in ents))
    return [(ma, names[ma], n) for ma, n in strokes.items() if n and ma not in have]


def straight(tim: list) -> list:
    """Nối các đoạn thẳng hàng, chạm đầu nhau của một tuyến thành một: [(a, b, [id đoạn])]. Tuyến bị cắt ở mỗi chỗ rẽ nhánh, không nối lại thì chiều dài trùng bị đếm vụn."""
    out = [(a, b, [i]) for a, b, i in tim]
    grew = True
    while grew:
        grew = False
        for x in range(len(out)):
            for y in range(x + 1, len(out)):
                a, b, i = out[x]
                c, d, k = out[y]
                if turn(angle(a, b), angle(c, d)) > 0.5 or min(math.dist(p, q) for p in (a, b) for q in (c, d)) > 6:
                    continue
                ends = sorted((a, b, c, d), key=lambda p: ((p[0] - a[0]) * (b[0] - a[0]) + (p[1] - a[1]) * (b[1] - a[1])))
                if math.dist(ends[0], ends[-1]) < math.dist(a, b) + math.dist(c, d) - 6:
                    continue                                             # hai đoạn gập ngược lên nhau, không phải nối tiếp
                out[x] = (ends[0], ends[-1], i + k)
                del out[y]
                grew = True
                break
            if grew:
                break
    return out


def same_lane(a, b, c, d, least: float) -> tuple | None:
    """(đầu, cuối, tim–tim) của quãng hai đoạn cùng chạy dọc trục X hoặc cùng chạy dọc trục Y, chung nhau từ `least`; không thì None. Đoạn được lệch trục tới 2 % (ống nối từ đầu hở tới tâm
    phễu hay xiên chừng đó); tim–tim đo ở giữa quãng chung."""
    for k in (0, 1):                                                   # k: trục mà hai đoạn chạy dọc theo
        o = 1 - k
        if all(p[k] != q[k] and abs(p[o] - q[o]) < max(2.0, 0.02 * abs(p[k] - q[k])) for p, q in ((a, b), (c, d))):
            lo, hi = max(min(a[k], b[k]), min(c[k], d[k])), min(max(a[k], b[k]), max(c[k], d[k]))
            if hi - lo >= least:
                off = [p[o] + (q[o] - p[o]) * ((lo + hi) / 2 - p[k]) / (q[k] - p[k]) for p, q in ((a, b), (c, d))]
                m = sum(off) / 2
                return ((lo, m), (hi, m), abs(off[0] - off[1])) if k == 0 else ((m, lo), (m, hi), abs(off[0] - off[1]))
    return None


def measure(routes: list, solids: list, linked, cfg: dict | None = None) -> dict:
    """{"trung_lan", "giao_cat", "sat"}. `routes` = [{"ten", "he", "bo_mon", "od", "tim": [(a, b, id đoạn)]}]; `linked(tên, tên, điểm)` đúng khi hai tuyến nối nhau.

    trung_lan  hai tuyến song song trục X hoặc Y chồng lên nhau (mép–mép âm) trên quãng chung từ `trung_lan_mm`: LỖI, kể cả khác cao độ
    giao_cat   hai tuyến cắt nhau hoặc chạm mép: được phép, chỉ xét cao độ; điểm nằm trong quãng trùng làn của chính cặp đó không đếm lại
    sat        song song, khác làn, mép–mép dưới `bao_mm`: cảnh báo"""
    cfg = {**DEFAULTS, **(cfg or {})}
    mute, near_by = set(cfg["bo_qua_trong_bo_mon"]), cfg["bao_mm_theo_bo_mon"]
    limit = lambda *disc: min([near_by.get(d, cfg["bao_mm"]) for d in disc])
    S = [(r, a, b, i) for r in routes for a, b, i in straight(r["tim"])]
    hits, tight, lanes = [], {}, {}

    def tighten(key, row):
        old = tight.get(key)
        rank = lambda x: x["mep_mep"] if x["mep_mep"] is not None else x["tim_tim"]
        if old is None or rank(row) < rank(old):
            tight[key] = row

    for i, (r, a, b, ia) in enumerate(S):
        for q, c, d, ib in S[:i]:
            if r is q or r["bo_mon"] == q["bo_mon"] and r["bo_mon"] in mute:
                continue
            both = r["od"] is not None and q["od"] is not None
            half = (r["od"] + q["od"]) / 2 if both else None
            lane = same_lane(a, b, c, d, cfg["trung_lan_mm"])
            if lane and both and lane[2] < half:
                lanes.setdefault((q["ten"], r["ten"]), []).append({"a": lane[0], "b": lane[1], "tim_tim": round(lane[2], 1), "mep_mep": round(lane[2] - half, 1), "dai_mm": round(math.dist(lane[0], lane[1]), 1), "doan": sorted({*ib, *ia})})
                continue
            g, p = nearest(a, b, c, d)
            e = g - half if both else None
            joined = linked(q["ten"], r["ten"], p)
            if (g == 0 or (both and e < 0)) and not joined:
                hits.append({"a": q["ten"], "b": r["ten"], "p": p, "cat_tim": g == 0, "od": [q["od"], r["od"]], "doan": sorted({*ib, *ia}), "vat": None})
            elif turn(angle(a, b), angle(c, d)) <= cfg["song_song_do"] and not (joined and g < 1):
                if (e if both else g) < limit(r["bo_mon"], q["bo_mon"]) and _facing(a, b, c, d):
                    tighten(frozenset((q["ten"], r["ten"])), {"a": q["ten"], "b": r["ten"], "tim_tim": round(g, 1), "mep_mep": None if e is None else round(e, 1), "p": p, "doan": sorted({*ib, *ia})})
    for r, a, b, ia in S:
        for n, z in enumerate(solids):
            poly = z["p"]
            steps = max(2, int(math.dist(a, b) // 20))
            pts = [(a[0] + (b[0] - a[0]) * t / steps, a[1] + (b[1] - a[1]) * t / steps) for t in range(steps + 1)]
            inner = [p for p in pts if in_polygon(p, poly)]
            if inner:
                hits.append({"a": r["ten"], "b": z["ten"], "p": centre(bbox(inner)), "cat_tim": True, "od": [r["od"], None], "doan": sorted(ia), "vat": n})
                continue
            g, p = min((nearest(a, b, poly[i - 1], poly[i]) for i in range(len(poly)) if poly[i - 1] != poly[i]), key=lambda x: x[0])
            e = g - (r["od"] or 0) / 2
            if e < 0:
                hits.append({"a": r["ten"], "b": z["ten"], "p": p, "cat_tim": False, "od": [r["od"], None], "doan": sorted(ia), "vat": n})
            elif e < limit(r["bo_mon"]):
                tighten((r["ten"], z["ten"]), {"a": r["ten"], "b": z["ten"], "tim_tim": None, "mep_mep": round(e, 1), "p": p, "doan": sorted(ia)})
    kept = []
    for h in hits:                                                     # một chỗ cắt qua nhiều đoạn, nhiều mảnh của cùng một vật: ghi một lần
        pair = {h["a"], h["b"]}
        if any({*k} == pair and any(seg_dist(h["p"], x["a"], x["b"])[0] < 70 for x in v) for k, v in lanes.items()):
            continue
        twin = next((o for o in kept if {o["a"], o["b"]} == pair and math.dist(o["p"], h["p"]) < cfg["gop_mm"]), None)
        if twin:
            twin["doan"] = sorted({*twin["doan"], *h["doan"]})
            continue
        halves = [None if v is None else v / 2 for v in h["od"]]
        if h["vat"] is not None:
            halves[1] = solids[h["vat"]].get("nua_cao")
        need = None if None in halves else math.ceil(sum(halves) + cfg["khe_mm"] + cfg["bao_on_mm"])
        kept.append({**h, "id": f"giao_cat-{digest(h['a'], h['b'], round(h['p'][0]), round(h['p'][1]))}", "chenh_tim_toi_thieu_mm": need, "trang_thai": "cho_cao_do" if need is not None else "cho_cao_do_va_kich_thuoc"})
    rows = [{"id": f"trung_lan-{digest(*k, *(round(v) for x in xs for v in (*x['a'], *x['b'])))}", "a": k[0], "b": k[1], "quang": sorted(xs, key=lambda x: x["mep_mep"]), "tim_tim": min(x["tim_tim"] for x in xs), "mep_mep": min(x["mep_mep"] for x in xs),
             "dai_mm": round(sum(x["dai_mm"] for x in xs), 1), "muc": "loi", **_yields(k, routes, cfg["giu_lan"])} for k, xs in lanes.items()]
    done = {frozenset((r["a"], r["b"])) for r in rows}
    near = [t for t in tight.values() if frozenset((t["a"], t["b"])) not in done]
    return {"trung_lan": sorted(rows, key=lambda r: (r["mep_mep"], r["a"], r["b"])), "giao_cat": kept,
            "sat": sorted(near, key=lambda t: (t["mep_mep"] is None, t["mep_mep"] if t["mep_mep"] is not None else t["tim_tim"], t["a"], t["b"]))}


def _yields(pair: tuple, routes: list, order: list) -> dict:
    """{"giu", "nhuong"}: bộ môn đứng trước trong `giu_lan` giữ làn, bên kia nhường. Cùng bộ môn hoặc không bên nào có trong thứ tự thì để trống, không tự quyết."""
    disc = {r["ten"]: r["bo_mon"] for r in routes}
    rank = [order.index(disc[n]) if disc[n] in order else len(order) for n in pair]
    if rank[0] == rank[1]:
        return {"giu": None, "nhuong": None}
    return {"giu": pair[0], "nhuong": pair[1]} if rank[0] < rank[1] else {"giu": pair[1], "nhuong": pair[0]}


def _facing(a, b, c, d) -> bool:
    """Hai đoạn gần song song có quãng chạy cạnh nhau (chiếu lên nhau từ 1 mm), không phải nối đuôi."""
    n = math.dist(a, b)
    if n < 1e-6:
        return False
    ux, uy = (b[0] - a[0]) / n, (b[1] - a[1]) / n
    t = sorted((q[0] - a[0]) * ux + (q[1] - a[1]) * uy for q in (c, d))
    return min(n, t[1]) - max(0.0, t[0]) >= 1.0


def export(routes: list, solids: list, found: dict, about: dict) -> dict:
    """Khối `khoang_ho` của tài liệu căn, cũng là tệp giao cho lõi khoảng hở trong Revit."""
    clean = lambda rows: [{k: r1(v) if k in ("p", "a_xy", "b_xy") else v for k, v in x.items()} for x in rows]
    return {**about, "co_cao_do": False, "canh_bao_cao_do": "chưa có cao độ: giao cắt chờ cao độ; trùng làn là lỗi dù khác cao độ",
            "tuyen": [{"ten": r["ten"], "he": r["he"], "bo_mon": r["bo_mon"], "od_mm": r["od"], "od_nguon": r["od_nguon"], "dn": r["dn"], "tang_phuc_vu": r["tang_phuc_vu"], "khoang_tran": r["khoang_tran"], "mat_bang_doc": r["mat_bang_doc"], "am_nen": r["am_nen"],
                       "day_ong_cach_san_mm": r["day_ong_cach_san_mm"], "tim": [{"id": i, "a": r1(a), "b": r1(b), "z": None} for a, b, i in r["tim"]]} for r in routes],
            "vat_the": [{"ma": z["ma"], "ten": z["ten"], "bo_mon": z["bo_mon"], "hinh": r1(z["p"]), "nua_cao_mm": z["nua_cao"], "z": None} for z in solids],
            "trung_lan": [{**t, "quang": [{**x, "a": r1(x["a"]), "b": r1(x["b"])} for x in t["quang"]]} for t in found["trung_lan"]],
            "giao_cat": [{**x, "so": n} for n, x in enumerate(clean(found["giao_cat"]), 1)], "sat": clean(found["sat"])}
