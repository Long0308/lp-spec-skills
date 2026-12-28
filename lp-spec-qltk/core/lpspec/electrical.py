# -*- coding: utf-8 -*-
"""BÓC ĐIỆN từ PDF vector: bảng ký hiệu -> thiết bị -> dây -> mạch -> tuyến thi công đề xuất.

  read_legend   tờ ký hiệu của chính hồ sơ -> từng dòng: hình ký hiệu, nhãn kèm (D2, WP…), mô tả, loại, kiểu lắp, cao độ nếu có ghi
  read_sheet    mặt bằng -> thiết bị (cụm nét trên lớp thiết bị), dây (tim nét, nối qua chữ kiểu nét), mã tủ, máng cáp
  name_devices  so hình với bảng ký hiệu ở mọi góc xoay và lật; hình không khớp thì để tên trống, không đoán
  circuits      nối dây - thiết bị - mã tủ - máng thành mạch: nối tiếp, phân nhánh, mạch vòng, có về tủ hay chưa
  shop_routes   vẽ lại từng đoạn nối theo hai phương của toà nhà, có trục chính chung; đây là ĐỀ XUẤT, tách khỏi mét đo trên bản vẽ

Mọi độ dài trong mô-đun là pt trên giấy; quy đổi mét ở electrical_job với tỉ lệ đã kiểm. Không có bước nào gọi mô hình.
"""
from __future__ import annotations

import math
import re
from collections import Counter, defaultdict

import numpy as np

from .takeoffview import _Union

CODE_RX = re.compile(r"^\(?[A-Z]{1,3}\)?$")
CODE_PT = 4.6
GAP_PT = 30.0                        # khe dài nhất do một chữ kiểu nét tạo ra
TOUCH_PT = 2.0                       # đầu dây cách nét thiết bị trong khoảng này là nối vào thiết bị
SAMPLES = 96


# ───────────────────────── hình học cơ bản
def _bezier(p0, p1, p2, p3, n=6):
    out = []
    for i in range(1, n + 1):
        t = i / n
        a, b, c, d = (1 - t) ** 3, 3 * (1 - t) ** 2 * t, 3 * (1 - t) * t * t, t ** 3
        out.append((a * p0.x + b * p1.x + c * p2.x + d * p3.x, a * p0.y + b * p1.y + c * p2.y + d * p3.y))
    return out


def polylines(drawing: dict) -> list:
    """Các đường gấp khúc liền nhau của một nét vẽ PyMuPDF; cung Bezier được chia đoạn."""
    out, cur = [], []

    def push(pts):
        nonlocal cur
        if cur and math.hypot(cur[-1][0] - pts[0][0], cur[-1][1] - pts[0][1]) < 0.05:
            cur.extend(pts[1:])
        else:
            if len(cur) > 1:
                out.append(cur)
            cur = list(pts)

    for it in drawing["items"]:
        if it[0] == "l":
            push([(it[1].x, it[1].y), (it[2].x, it[2].y)])
        elif it[0] == "c":
            push([(it[1].x, it[1].y)] + _bezier(*it[1:5]))
        elif it[0] == "re":
            r = it[1]
            push([(r.x0, r.y0), (r.x1, r.y0), (r.x1, r.y1), (r.x0, r.y1), (r.x0, r.y0)])
        elif it[0] == "qu":
            q = it[1]
            push([(p.x, p.y) for p in (q.ul, q.ur, q.lr, q.ll, q.ul)])
    if len(cur) > 1:
        out.append(cur)
    return out


def length(pts) -> float:
    return sum(math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(pts, pts[1:]))


def box_of(pts) -> tuple:
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    return min(xs), min(ys), max(xs), max(ys)


def grow(b, d):
    return b[0] - d, b[1] - d, b[2] + d, b[3] + d


def hits(a, b) -> bool:
    return a[0] <= b[2] and b[0] <= a[2] and a[1] <= b[3] and b[1] <= a[3]


def inside(p, b) -> bool:
    return b[0] <= p[0] <= b[2] and b[1] <= p[1] <= b[3]


def seg_dist(p, a, b) -> float:
    dx, dy = b[0] - a[0], b[1] - a[1]
    n = dx * dx + dy * dy
    t = 0.0 if n == 0 else max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / n))
    return math.hypot(p[0] - a[0] - t * dx, p[1] - a[1] - t * dy)


def poly_dist(p, pts) -> float:
    return min(seg_dist(p, a, b) for a, b in zip(pts, pts[1:]))


def read_strokes(page, keep) -> list:
    """[{layer, w, fill, pts, box}] của các lớp keep(tên lớp bỏ tiền tố xref) nhận."""
    out = []
    for d in page.get_drawings():
        layer = (d.get("layer") or "").split("|")[-1]
        if not keep(layer):
            continue
        white = d["type"] in ("f", "fs") and all(c > 0.97 for c in (d.get("fill") or (0,)))
        if white:                                                   # mảng trắng che nền sau mã tủ, không phải nét
            continue
        for pts in polylines(d):
            out.append({"layer": layer, "w": round(d.get("width") or 0, 2), "fill": d["type"] != "s", "pts": pts, "box": box_of(pts)})
    return _thin_strips(out)


def _thin_strips(strokes: list) -> list:
    """Nét có bề rộng được in thành dải tô đặc (một đa giác, hoặc hai tam giác chung cạnh chéo): đổi về tim nét."""
    near = lambda p, q: math.hypot(p[0] - q[0], p[1] - q[1]) < 0.05
    out, skip = [], False
    for i, s in enumerate(strokes):
        if skip:
            skip = False
            continue
        nxt = strokes[i + 1] if i + 1 < len(strokes) else None
        poly = None
        if s["fill"] and len(s["pts"]) == 4 and near(s["pts"][0], s["pts"][3]) and nxt and nxt["fill"] and nxt["layer"] == s["layer"] and len(nxt["pts"]) == 4:
            a, b = s["pts"][:3], nxt["pts"][:3]
            common = [p for p in a if any(near(p, q) for q in b)]
            if len(common) == 2:
                lone_a = next(p for p in a if p not in common)
                lone_b = [q for q in b if not any(near(q, p) for p in common)]
                if lone_b:
                    poly, skip = [lone_a, common[0], lone_b[0], common[1]], True
        elif s["fill"] and len(s["pts"]) >= 5:
            poly = s["pts"]
        c = _centerline(poly) if poly else None
        if c and length(c[0]) >= 5:
            out.append({"layer": s["layer"], "w": round(c[1], 2), "fill": False, "pts": c[0], "box": box_of(c[0])})
        else:
            skip = False
            out.append(s)
    return out


# ───────────────────────── cụm nét thành ký hiệu, so hình
def clusters(strokes: list, pad: float) -> list:
    """Gom nét có khung chạm nhau (nới pad) -> [[chỉ số nét]]."""
    u, grid = _Union(len(strokes)), defaultdict(list)
    for i, s in enumerate(strokes):
        b = grow(s["box"], pad / 2)
        for gx in range(int(b[0] // 12), int(b[2] // 12) + 1):
            for gy in range(int(b[1] // 12), int(b[3] // 12) + 1):
                for j in grid[(gx, gy)]:
                    if u.find(i) != u.find(j) and hits(b, grow(strokes[j]["box"], pad / 2)):
                        u.join(i, j)
                grid[(gx, gy)].append(i)
    out = defaultdict(list)
    for i in range(len(strokes)):
        out[u.find(i)].append(i)
    return list(out.values())


def sample(polys: list, n: int = SAMPLES) -> np.ndarray:
    """n điểm cách đều theo chiều dài nét, đưa về trọng tâm và bán kính 1."""
    seg = [(a, b, math.hypot(b[0] - a[0], b[1] - a[1])) for p in polys for a, b in zip(p, p[1:])]
    seg = [s for s in seg if s[2] > 0]
    total = sum(s[2] for s in seg)
    if not total:
        return np.zeros((0, 2))
    out, k, acc = [], 0, 0.0
    for i in range(n):
        want = (i + 0.5) * total / n
        while k < len(seg) - 1 and acc + seg[k][2] < want:
            acc += seg[k][2]
            k += 1
        a, b, ln = seg[k]
        t = min(1.0, (want - acc) / ln)
        out.append((a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])))
    q = np.array(out)
    box = box_of([p for poly in polys for p in poly])
    q -= ((box[0] + box[2]) / 2, (box[1] + box[3]) / 2)
    return q / (np.hypot(q[:, 0], q[:, 1]).max() or 1.0)


def radial(q: np.ndarray) -> np.ndarray:
    return np.sort(np.hypot(q[:, 0], q[:, 1]))


_ANG = np.deg2rad(np.arange(0, 360, 7.5))
_ROT = np.stack([np.stack([np.cos(_ANG), -np.sin(_ANG)], -1), np.stack([np.sin(_ANG), np.cos(_ANG)], -1)], -2)
_ROT = np.concatenate([_ROT, _ROT @ np.array([[-1.0, 0.0], [0.0, 1.0]])])


def shape_gap(a: np.ndarray, b: np.ndarray) -> float:
    """Khoảng cách hình trung bình hai chiều, nhỏ nhất qua 48 góc xoay và lật; 0 là trùng khít, đơn vị là bán kính ký hiệu."""
    if not len(a) or not len(b):
        return 9.0
    d = (a * a).sum(1)[None, :, None] + (b * b).sum(1) - 2 * np.einsum("kij,nj->kni", _ROT, a) @ b.T          # bình phương khoảng cách mọi cặp điểm
    near = lambda axis: np.sqrt(np.maximum(d.min(axis), 0)).mean(1)
    return float(((near(2) + near(1)) / 2).min())


# ───────────────────────── bảng ký hiệu
def _mount(text: str, cfg: dict) -> str:
    for name, rx in cfg["mount"]:
        if re.search(rx, text, re.I):
            return name
    return ""


def _kind(text: str, cfg: dict) -> str:
    for name, rx in cfg["kind"]:
        if re.search(rx, text, re.I):
            return name
    return ""


def read_legend(page, items: list, cfg: dict) -> list:
    """Mỗi dòng của mọi bảng có cột 'SYMBOL' và 'DESCRIPTION'."""
    txt = [{"t": " ".join(str(i[0]).split()), "x0": i[1], "y0": i[2], "x1": i[3], "y1": i[4], "cx": (i[1] + i[3]) / 2, "cy": (i[2] + i[4]) / 2} for i in items if str(i[0]).strip()]
    strokes = [k for k in read_strokes(page, lambda la: not re.search(cfg["legend_skip"], la)) if k["box"][3] - k["box"][1] < 60 and k["box"][2] - k["box"][0] < 90]
    sym, des, num = (re.compile(f"^({v})$") for v in cfg["legend_heads"])
    heads = [(s, d) for s in txt if sym.match(s["t"].upper())
             for d in [min((d for d in txt if des.match(d["t"].upper()) and d["x0"] > s["x1"] and abs(d["cy"] - s["cy"]) < 6), key=lambda d: d["x0"], default=None)] if d]
    rows = []
    for s, d in heads:
        sn = min((t for t in txt if num.match(t["t"].upper()) and t["x1"] < s["x0"] and abs(t["cy"] - s["cy"]) < 6), key=lambda t: s["x0"] - t["x1"], default=None)
        if not sn:
            continue
        nums = sorted((t for t in txt if re.fullmatch(r"\d{1,2}", t["t"]) and abs(t["cx"] - sn["cx"]) < 9 and t["cy"] > s["cy"]), key=lambda t: t["cy"])
        run, pitch = [], None
        for t in nums:                                              # dừng khi hết bảng: số không tăng nữa hoặc nhảy xa
            if run and (int(t["t"]) < int(run[-1]["t"]) or t["cy"] - run[-1]["cy"] > 2.6 * (pitch or 40)):
                break
            if run:
                pitch = min(pitch or 1e9, t["cy"] - run[-1]["cy"])
            run.append(t)
        title = max((t for t in txt if s["cy"] - 70 < t["cy"] < s["cy"] - 8 and sn["x0"] - 25 < t["x0"] < s["x1"] + 40 and re.search(r"SYMBOL|KÝ HIỆU", t["t"], re.I)), key=lambda t: t["cy"], default=None)
        # cột mô tả: sát cột ký hiệu như bảng của hồ sơ gốc; bảng kẻ rộng hơn thì lấy theo ô tiêu đề mô tả
        rows_y, near = [t["cy"] for t in run], lambda x: s["cx"] + 25 < x["x0"] < s["cx"] + 60 and len(x["t"]) > 3
        in_desc = near if any(near(x) and any(abs(x["cy"] - y) < (pitch or 34) / 2 for y in rows_y) for x in txt) else lambda x: s["x1"] + 3 < x["x0"] < d["x1"] + 3 and len(x["t"]) > 3
        for i, t in enumerate(run):
            up = (t["cy"] - run[i - 1]["cy"]) / 2 if i else (pitch or 34) / 2
            dn = (run[i + 1]["cy"] - t["cy"]) / 2 if i + 1 < len(run) else (pitch or 34) / 2
            y0, y1 = t["cy"] - up, t["cy"] + dn
            desc = sorted((x for x in txt if y0 <= x["cy"] < y1 and in_desc(x)), key=lambda x: (x["cy"], x["x0"]))
            if not desc:
                continue
            right = min(x["x0"] for x in desc) - 3
            cell = [x for x in strokes if y0 - 1 <= (x["box"][1] + x["box"][3]) / 2 < y1 + 1 and sn["x1"] + 2 < x["box"][0] and x["box"][2] < right]
            tags = [x["t"] for x in txt if y0 <= x["cy"] < y1 and sn["x1"] + 2 < x["x0"] and x["x1"] < right]
            text = " · ".join(x["t"] for x in desc)
            h = re.search(r"H\s*[=:]\s*(\d{3,4})\s*MM", text, re.I)
            shapes = []
            for c in clusters(cell, cfg["cluster_pt"]):
                polys = [cell[j]["pts"] for j in c]
                b = box_of([p for q in polys for p in q])
                if max(b[2] - b[0], b[3] - b[1]) >= 2.5:
                    shapes.append({"polys": polys, "box": b, "layers": sorted({cell[j]["layer"] for j in c}), "q": sample(polys), "ink": sum(length(q) for q in polys)})
            rows.append({"id": f"{len(rows) + 1}", "no": t["t"], "table": (title or {}).get("t", ""), "tags": tags, "en": desc[0]["t"], "vi": desc[-1]["t"], "kind": _kind(text, cfg),
                         "mount": _mount(text, cfg), "height_mm": int(h.group(1)) if h else None, "shapes": shapes, "y": [round(y0, 1), round(y1, 1)], "x": [round(sn["x1"], 1), round(right, 1)]})
    return rows


# ───────────────────────── mặt bằng
def _centerline(pts: list) -> tuple | None:
    """Dây có bề rộng in ra thành đa giác tô đặc: trả (tim, bề rộng) khi đa giác là một dải mảnh, None khi là mũi tên hay mảng."""
    q = pts[:-1] if math.hypot(pts[0][0] - pts[-1][0], pts[0][1] - pts[-1][1]) < 0.05 else pts
    if len(q) < 4 or len(q) % 2:
        return None
    n = len(q) // 2
    best = None
    for k in range(len(q)):                                         # điểm bắt đầu của đa giác có thể ở giữa cạnh dài
        r = q[k:] + q[:k]
        ends = [math.hypot(r[i][0] - r[-1 - i][0], r[i][1] - r[-1 - i][1]) for i in range(n)]
        if best is None or max(ends) < best[0]:
            best = (max(ends), r)
    w, r = best
    mid = [((r[i][0] + r[-1 - i][0]) / 2, (r[i][1] + r[-1 - i][1]) / 2) for i in range(n)]
    return (mid, w) if w <= 2.2 and length(mid) >= 3 * w else None


def _join_codes(wires: list, codes: list) -> list:
    """Nối các đoạn dây bị ngắt bởi chữ kiểu nét: hai đầu nhìn vào nhau và có chữ ngắn nằm giữa khe."""
    ends = []
    for i, w in enumerate(wires):
        p = w["pts"]
        for e, (a, b) in enumerate(((p[0], p[1]), (p[-1], p[-2]))):
            ln = math.hypot(a[0] - b[0], a[1] - b[1]) or 1.0
            ends.append((i, e, a, ((a[0] - b[0]) / ln, (a[1] - b[1]) / ln)))
    cand = []
    for m, (i, e, a, da) in enumerate(ends):
        for (j, f, b, db) in ends[m + 1:]:
            if i == j or wires[i]["layer"] != wires[j]["layer"]:
                continue
            gx, gy = b[0] - a[0], b[1] - a[1]
            g = math.hypot(gx, gy)
            if not 0.5 < g <= GAP_PT:
                continue
            if (gx * da[0] + gy * da[1]) / g < 0.8 or -(gx * db[0] + gy * db[1]) / g < 0.8:
                continue
            mid = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
            if any(math.hypot(c[0] - mid[0], c[1] - mid[1]) <= max(3.0, 0.3 * g) for c in codes):
                cand.append((g, i, e, j, f))
    cand.sort()
    used, link = set(), defaultdict(dict)
    for g, i, e, j, f in cand:
        if (i, e) in used or (j, f) in used:
            continue
        used |= {(i, e), (j, f)}
        link[i][e], link[j][f] = (j, f), (i, e)
    out, seen = [], set()
    for start in range(len(wires)):
        if start in seen:
            continue
        i, e, n = start, 0, 0                                       # lùi về một đầu tự do rồi đi xuôi
        while e in link[i] and n <= len(wires):
            j, f = link[i][e]
            i, e, n = j, 1 - f, n + 1
            if i == start:
                break
        pts, gaps, first = [], 0.0, i
        while i not in seen:
            seen.add(i)
            seg = wires[i]["pts"] if e == 0 else wires[i]["pts"][::-1]
            if pts:
                gaps += math.hypot(seg[0][0] - pts[-1][0], seg[0][1] - pts[-1][1])
            pts = pts + list(seg)
            nxt = link[i].get(1 - e)
            if not nxt:
                break
            i, e = nxt
        out.append({"layer": wires[first]["layer"], "pts": pts, "gap_pt": round(gaps, 2), "w": wires[first]["w"]})
    return out


def device_layers(legend: list, cfg: dict) -> set:
    """Lớp vẽ thiết bị lấy từ chính bảng ký hiệu (đèn D2 của hồ sơ này nằm ở I-LITE), trừ các lớp dùng chung."""
    return {la for r in legend for s in r["shapes"] for la in s["layers"] if la and not re.search(cfg["shared_layers"], la)}


def _is_ring(s: dict) -> bool:
    """Vòng tròn (cảm biến gắn trần) hoặc nửa vòng (cảm biến gắn tường)."""
    p, b = s["pts"], s["box"]
    w, h = b[2] - b[0], b[3] - b[1]
    lo, hi = min(w, h), max(w, h)
    if not s["fill"] and len(p) >= 7 and 8 <= hi <= 14 and abs(lo - hi / 2) < 0.6 and min(abs(length(p) - math.pi * hi / 2), abs(length(p) - (math.pi / 2 + 1) * hi)) < 0.06 * length(p):
        return True
    return not s["fill"] and len(p) >= 12 and math.hypot(p[0][0] - p[-1][0], p[0][1] - p[-1][1]) < 0.3 and 5 <= w <= 16 and abs(w - h) < 0.8


def _arrow(s: dict):
    """Tam giác mũi tên của đường dóng -> (đỉnh, giữa đáy)."""
    p = s["pts"]
    if len(p) not in (3, 4) or (len(p) == 4 and math.hypot(p[0][0] - p[3][0], p[0][1] - p[3][1]) > 0.3):
        return None
    q = p[:3]
    side = [(math.hypot(q[(i + 1) % 3][0] - q[(i + 2) % 3][0], q[(i + 1) % 3][1] - q[(i + 2) % 3][1]), i) for i in range(3)]
    base, apex = min(side)
    others = [d for d, i in side if i != apex]
    if not (4 <= min(others) <= 12 and max(others) - min(others) < 0.8 and base < 0.6 * min(others) and base > 0.5):
        return None
    m = [q[i] for i in range(3) if i != apex]
    return q[apex], ((m[0][0] + m[1][0]) / 2, (m[0][1] + m[1][1]) / 2)


def _coded_lines(strokes: list, free: list, codes: list) -> set:
    """Nét trên lớp chữ mà một đầu nhìn thẳng vào mã dây của bảng ký hiệu (EX, EL, P…): đó là dây vẽ nhầm lớp. Kéo theo nét chạm đầu với nó."""
    def faces(s):
        for a, b in ((s["pts"][0], s["pts"][1]), (s["pts"][-1], s["pts"][-2])):
            ln = math.hypot(a[0] - b[0], a[1] - b[1]) or 1.0
            ux, uy = (a[0] - b[0]) / ln, (a[1] - b[1]) / ln
            for c in codes:
                dx, dy = c[0] - a[0], c[1] - a[1]
                if 0 < dx * ux + dy * uy <= GAP_PT / 2 and abs(dx * uy - dy * ux) <= 1.5:
                    return True
        return False
    got = {i for i in free if length(strokes[i]["pts"]) >= 6 and faces(strokes[i])}
    todo = list(got)
    while todo:
        s = strokes[todo.pop()]
        for i in free:
            t = strokes[i]
            if i not in got and t["layer"] == s["layer"] and hits(grow(s["box"], 1), t["box"]) and any(
                    math.hypot(a[0] - b[0], a[1] - b[1]) < 0.7 for a in (s["pts"][0], s["pts"][-1]) for b in (t["pts"][0], t["pts"][-1])):
                got.add(i)
                todo.append(i)
    return got


def _dashed(strokes: list, free: list) -> list:
    """Dây nét đứt (cảm biến kéo sang cảm biến, tủ sang van MFD) in ra thành từng gạch rời: nối các gạch thẳng hàng thành một dây -> [(chỉ số nét, tim)]."""
    ids = [i for i in free if not strokes[i]["fill"] and 1.0 <= length(strokes[i]["pts"]) <= 12]
    grid = defaultdict(list)
    for i in ids:
        p = strokes[i]["pts"]
        for e, (a, b) in enumerate(((p[0], p[1]), (p[-1], p[-2]))):
            ln = math.hypot(a[0] - b[0], a[1] - b[1]) or 1.0
            grid[(int(a[0] // 5), int(a[1] // 5))].append((i, e, a, ((a[0] - b[0]) / ln, (a[1] - b[1]) / ln)))
    cand = []
    for (gx, gy), here in grid.items():
        around = [q for dx in (-1, 0, 1) for dy in (-1, 0, 1) for q in grid.get((gx + dx, gy + dy), ())]
        for i, e, a, da in here:
            for j, f, b, db in around:
                g = math.hypot(b[0] - a[0], b[1] - a[1])
                if i < j and strokes[i]["layer"] == strokes[j]["layer"] and strokes[i]["w"] == strokes[j]["w"] and 0.2 < g <= 5 and da[0] * db[0] + da[1] * db[1] < -0.85 \
                        and ((b[0] - a[0]) * da[0] + (b[1] - a[1]) * da[1]) / g > 0.85:
                    cand.append((g, i, e, j, f))
    link = defaultdict(dict)
    for _g, i, e, j, f in sorted(cand):
        if e not in link[i] and f not in link[j]:
            link[i][e], link[j][f] = (j, f), (i, e)
    out, seen = [], set()
    for start in ids:
        if start in seen or len(link[start]) != 1:
            continue
        i, e, pts, got = start, 1 - next(iter(link[start])), [], []
        while i not in seen:
            seen.add(i)
            got.append(i)
            pts += strokes[i]["pts"] if e == 0 else strokes[i]["pts"][::-1]
            nxt = link[i].get(1 - e)
            if not nxt:
                break
            i, e = nxt
        if len(got) >= 3:
            out.append((got, pts))
    return out


def _clean_wires(wires: list) -> tuple:
    """Bỏ nét không phải dây -> (dây, số nét đã bỏ): đa giác khớp nối nhỏ, nét nằm trọn trên dây dài hơn, chùm nét vụn của một hình chi tiết."""
    keep = [w for w in _unique(wires) if not (length(w["pts"]) < 14 and math.hypot(w["pts"][0][0] - w["pts"][-1][0], w["pts"][0][1] - w["pts"][-1][1]) < 0.3)]
    for w in keep:
        w["box"] = box_of(w["pts"])
    drop = set()
    for c in clusters(keep, 1.0):
        b = box_of([p for i in c for p in keep[i]["pts"]])
        if len(c) >= 8 and max(b[2] - b[0], b[3] - b[1]) <= 45 and sum(length(keep[i]["pts"]) for i in c) / len(c) < 9:
            drop |= set(c)
    order = sorted((i for i in range(len(keep)) if i not in drop), key=lambda i: -length(keep[i]["pts"]))
    kept = []
    for i in order:
        w = keep[i]
        if any(hits(grow(k["box"], 0.6), w["box"]) and all(poly_dist(p, k["pts"]) < 0.6 for p in w["pts"]) for k in kept):
            drop.add(i)
        else:
            kept.append(w)
    return [w for i, w in enumerate(keep) if i not in drop], len(wires) - len(keep) + len(drop)


def read_sheet(page, items: list, limit_x: float, cfg: dict, legend: list = ()) -> dict:
    rx = {k: re.compile(v) for k, v in cfg["layers"].items()}
    dev_layers, wire_codes = device_layers(legend, cfg), {t for r in legend if r["kind"] == "dây" for t in r["tags"]}
    every = [s for s in read_strokes(page, lambda la: not re.search(cfg["legend_skip"], la)) if s["box"][2] < limit_x]
    txt = [{"t": " ".join(str(i[0]).split()), "box": (i[1], i[2], i[3], i[4]), "c": ((i[1] + i[3]) / 2, (i[2] + i[4]) / 2)} for i in items if str(i[0]).strip() and i[3] < limit_x]
    # Mã tủ và khung của nó, trên bất kỳ lớp nào
    panels = [{"t": t["t"], "box": t["box"], "c": t["c"]} for t in txt if re.search(cfg["panel_text"], t["t"]) and len(t["t"]) < 60]
    frames = [s["box"] for s in every if not s["fill"] and len(s["pts"]) == 7 and s["box"][3] - s["box"][1] < 40]
    for p in panels:
        f = [b for b in frames if inside(p["c"], b)]
        p["framed"] = bool(f)
        if f:
            p["box"] = min(f, key=lambda b: (b[2] - b[0]) * (b[3] - b[1]))
    # Mũi tên và đường dóng về tủ
    arrows = [(s, a) for s in every if len(s["pts"]) in (3, 4) for a in [_arrow(s)] if a]
    leaders, taken = [], set()
    for s, (tip, base) in arrows:
        p = next((k for k, q in enumerate(panels) if inside(tip, grow(q["box"], 3))), None)
        if p is None:
            continue
        for i, w in enumerate(every):
            if i in taken or w["fill"] or w is s or len(w["pts"]) > 12 or not re.search(cfg["leader_layers"], w["layer"]):
                continue
            e = min((0, -1), key=lambda e: math.hypot(w["pts"][e][0] - base[0], w["pts"][e][1] - base[1]))
            if math.hypot(w["pts"][e][0] - base[0], w["pts"][e][1] - base[1]) < 1.3 and length(w["pts"]) > 4:
                leaders.append({"panel": p, "pts": w["pts"] if e == 0 else w["pts"][::-1], "layer": w["layer"]})
                taken.add(i)
                break
    # Thiết bị: gom riêng từng lớp để dây hay ký hiệu lớp khác chạm vào không dính
    is_dev = lambda la: bool(rx["device"].search(la)) or la in dev_layers
    lines = [i for i, s in enumerate(every) if rx["wire"].search(s["layer"]) or rx["text"].search(s["layer"])]
    ring_ids = set()
    for i in lines:                                                 # ký hiệu tròn vẽ trên lớp dây (cảm biến MS)
        if _is_ring(every[i]):
            ring_ids |= {j for j in lines if j not in taken and all(inside(p, grow(every[i]["box"], 0.6)) for p in every[j]["pts"])}
    dashed = _dashed(every, [i for i, s in enumerate(every) if is_dev(s["layer"]) and i not in taken and i not in ring_ids])
    dashed += _dashed(every, [i for i in lines if rx["wire"].search(every[i]["layer"]) and i not in taken and i not in ring_ids])
    in_dash = {i for ids, _p in dashed for i in ids}
    by_layer = defaultdict(list)
    for i, s in enumerate(every):
        if i in in_dash:
            continue
        if i in ring_ids:
            by_layer["(ký hiệu tròn trên lớp dây)"].append(s)
        elif is_dev(s["layer"]) and i not in taken:
            by_layer[s["layer"]].append(s)
    devices = []
    for layer, group in sorted(by_layer.items()):
        for c in clusters(group, cfg["cluster_pt"]):
            polys = [group[i]["pts"] for i in c]
            b = box_of([p for q in polys for p in q])
            if max(b[2] - b[0], b[3] - b[1]) < cfg["device_min_pt"]:
                continue
            near = [t for t in txt if len(t["t"]) <= 6 and hits(grow(b, cfg["tag_pt"]), t["box"])]
            devices.append({"box": b, "layer": layer, "polys": polys, "ink": sum(length(q) for q in polys),
                            "inner": sorted({t["t"] for t in near if inside(t["c"], grow(b, 1))}), "tags": sorted({t["t"] for t in near if not inside(t["c"], grow(b, 1))}), "marks": [t["c"] for t in near if inside(t["c"], grow(b, 1))]})
    # Dây
    wires = []
    free = [i for i in lines if i not in ring_ids and i not in taken and not every[i]["fill"] and not rx["wire"].search(every[i]["layer"])]
    coded = _coded_lines(every, free, [t["c"] for t in txt if t["t"] in wire_codes])
    for i in lines:
        s = every[i]
        if i in ring_ids or i in taken or i in in_dash or not (i in coded or rx["wire"].search(s["layer"])):
            continue
        if s["fill"]:
            c = _centerline(s["pts"])
            if c:
                wires.append({"layer": s["layer"], "pts": c[0], "w": round(c[1], 2)})
        elif length(s["pts"]) >= 1.0:
            wires.append({"layer": s["layer"], "pts": s["pts"], "w": s["w"]})
    wires += [{"layer": every[ids[0]]["layer"], "pts": pts, "w": every[ids[0]]["w"]} for ids, pts in dashed]
    wires, n_ignored = _clean_wires(wires)
    wires = _join_codes(wires, [t["c"] for t in txt if CODE_RX.match(t["t"])])
    on = defaultdict(Counter)
    for w in wires:
        w["box"] = box_of(w["pts"])
    for t in txt:                                                   # mã dây in trên tuyến (EL, EX, (E), P…): thuộc sợi gần nhất; chữ quay ngược có hộp lệch khoảng 4 pt
        if t["t"] in wire_codes:
            d, i = min(((poly_dist(t["c"], w["pts"]), i) for i, w in enumerate(wires) if inside(t["c"], grow(w["box"], CODE_PT))), default=(9e9, 0))
            if d <= CODE_PT:
                on[i][t["t"]] += 1
    for i, w in enumerate(wires):
        w["code"] = on[i].most_common(1)[0][0] if on[i] else ""
    trays = [s for s in every if rx["tray"].search(s["layer"])]
    return {"devices": devices, "wires": wires, "panels": panels, "leaders": leaders, "trays": trays, "n_ignored": n_ignored, "texts": txt}


def _unique(wires: list) -> list:
    """Bỏ nét in chồng y hệt."""
    seen, out = set(), []
    for w in wires:
        k = tuple(sorted((round(p[0], 1), round(p[1], 1)) for p in w["pts"]))
        if k not in seen:
            seen.add(k)
            out.append(w)
    return out


# ───────────────────────── gọi tên thiết bị
def _templates(legend: list) -> list:
    """Mẫu hình của từng dòng. Nhiều mảnh cỡ ngang nhau là các kiểu vẽ của cùng một món; mảnh chênh cỡ là một ký hiệu ghép (đèn EXIT kèm mũi tên)."""
    out = []
    for r in legend:
        if r["kind"] == "dây" or not r["shapes"]:
            continue
        big = max(s["ink"] for s in r["shapes"])
        if min(s["ink"] for s in r["shapes"]) >= 0.6 * big:
            cand = [s["polys"] for s in r["shapes"]]
        else:
            cand = [[q for s in r["shapes"] for q in s["polys"]]]
        for polys in cand:
            q, b = sample(polys), box_of([p for k in polys for p in k])
            out.append({"row": r["id"], "q": q, "rad": radial(q), "ink": sum(length(k) for k in polys), "size": max(b[2] - b[0], b[3] - b[1]),
                        "layers": {la for s in r["shapes"] for la in s["layers"]}, "tags": set(r["tags"])})
    return out


def _best(polys: list, tpl: list, cfg: dict) -> list:
    """[(khoảng cách hình, tỉ lệ cỡ, id dòng)] tăng dần, mỗi dòng một lần."""
    q = sample(polys)
    b = box_of([p for k in polys for p in k])
    size, ink, rad, got = max(b[2] - b[0], b[3] - b[1]), sum(length(k) for k in polys), radial(q), {}
    for t in tpl:
        k = size / t["size"]
        if not 0.6 <= k <= 1.7 or not 0.55 <= (ink / t["ink"]) / k <= 1.8 or np.abs(rad - t["rad"]).mean() > cfg["radial_max"]:
            continue
        g = shape_gap(q, t["q"])
        if t["row"] not in got or g < got[t["row"]][0]:
            got[t["row"]] = (g, k)
    return sorted((round(g, 4), round(k, 2), r) for r, (g, k) in got.items())


def _same(p, q, tol=0.4) -> bool:
    return all(poly_dist(e, q) < tol for e in p)


def _peel(polys: list, tpl: list, cfg: dict, marks: list = ()) -> tuple:
    """Gỡ dần nét có một đầu tự do (dây vẽ nhầm lớp dính vào ký hiệu) tới khi hình khớp -> (nét còn lại, nét đã gỡ, kết quả so)."""
    for mark in marks:                                              # chữ nằm trong khung kín (HDB): giữ khung đó và nét ngắn sát khung
        ring = [p for p in polys if len(p) >= 4 and math.hypot(p[0][0] - p[-1][0], p[0][1] - p[-1][1]) < 0.3 and inside(mark, box_of(p))]
        for b in sorted((box_of(p) for p in ring), key=lambda b: (b[2] - b[0]) * (b[3] - b[1])):
            g = grow(b, 0.5 * max(b[2] - b[0], b[3] - b[1]))
            rest = [q for q in polys if all(inside(e, g) for e in q)]
            m = _best(rest, tpl, cfg)
            if m and m[0][0] <= cfg["shape_ok"]:
                return rest, [q for q in polys if q not in rest], m
    left, gone = list(polys), []
    for _ in range(8):
        cand = []
        for p in left:
            if length(p) < 3 or any(_same(p, c) for c in cand):
                continue
            others = [q for q in left if q is not p and not _same(q, p)]
            free = [min((poly_dist(e, q) for q in others), default=99) > 0.8 for e in (p[0], p[-1])]
            if sum(free) == 1 or (len(p) > 2 and all(free)):
                cand.append(p)
        best = None
        for p in cand:
            rest = [q for q in left if not _same(q, p)]
            if not rest:
                continue
            m = _best(rest, tpl, cfg)
            score = m[0][0] if m else 1.0 - 1e-4 * length(p)            # chưa khớp thì gỡ nét dài trước
            if best is None or score < best[0]:
                best = (score, p, rest, m)
        if best is None:
            break
        gone.append(best[1])
        left = best[2]
        if best[3] and best[3][0][0] <= cfg["shape_ok"]:
            return left, gone, best[3]
    return polys, [], []


def _shape_groups(devices: list, cfg: dict) -> list:
    """Cụm giống nhau về lớp, cỡ, hình thì thành một nhóm; so bảng và hỏi người theo nhóm, không theo từng cái."""
    groups = []
    for d in devices:
        q, size = sample(d["polys"]), max(d["box"][2] - d["box"][0], d["box"][3] - d["box"][1])
        rad, key = radial(q), tuple(sorted(d["inner"]))
        for g in groups:
            if g["layer"] == d["layer"] and g["inner"] == key and abs(size / g["size"] - 1) < 0.06 and abs(d["ink"] / g["ink"] - 1) < 0.08 and np.abs(rad - g["rad"]).mean() < 0.05 and shape_gap(q, g["q"]) < cfg["shape_same"]:
                g["items"].append(d)
                break
        else:
            groups.append({"layer": d["layer"], "inner": key, "size": size, "ink": d["ink"], "q": q, "rad": rad, "items": [d]})
    return groups


def _refit(d: dict, polys: list) -> dict:
    return {**d, "polys": polys, "box": box_of([p for q in polys for p in q]), "ink": sum(length(q) for q in polys)}


def name_devices(sheet: dict, legend: list, cfg: dict) -> None:
    """Ghi vào từng thiết bị: shape (nhóm hình), row (dòng bảng ký hiệu), status, cands. Bốn luật:
    chữ nằm trong ký hiệu (HDB, SP, TP) quyết định dòng; chỉ so với ký hiệu cùng lớp khi bảng có lớp đó;
    cụm dính dây hoặc nhiều ký hiệu sát nhau được tách ra; hình không khớp dòng nào thì để trống và hỏi."""
    tpl, rows, good = _templates(legend), {r["id"]: r for r in legend}, cfg["shape_ok"]
    owned_tags = {t for r in legend if r["kind"] != "dây" for t in r["tags"]}
    known = {la for t in tpl for la in t["layers"]}

    def pool(d):
        own = set(d["inner"]) & owned_tags
        if own:
            return [t for t in tpl if t["tags"] & own]
        return [t for t in tpl if d["layer"] in t["layers"]] if d["layer"] in known else tpl

    # 1. Mảnh nhỏ rời sát ký hiệu cùng lớp nhập vào ký hiệu đó
    host = []
    for d in sorted(sheet["devices"], key=lambda d: -d["ink"]):
        side = lambda b: max(b[2] - b[0], b[3] - b[1])
        h = next((e for e in host if e["layer"] == d["layer"] and d["ink"] < 0.5 * e["ink"] and side(d["box"]) <= side(e["core"]) and hits(grow(e["core"], cfg["piece_pt"]), d["box"])
                  and (_best(d["polys"], pool(d), cfg) or [(9,)])[0][0] > good), None)
        if h:
            h["pieces"].append(d)
        else:
            host.append({**d, "core": d["box"], "pieces": []})
    side = lambda b: max(b[2] - b[0], b[3] - b[1])
    # 2. So bảng theo nhóm hình
    devices = []
    for g in _shape_groups([_refit(d, d["polys"] + [q for e in d["pieces"] for q in e["polys"]]) for d in host], cfg):
        rep = g["items"][0]
        use = pool(rep)
        m = _best(rep["polys"], use, cfg)
        if m and m[0][0] <= good:
            devices += [{**d, "m": m} for d in g["items"]]
            continue
        for d in g["items"]:
            split = None
            for vert in (True, False):
                span = d["box"][3] - d["box"][1] if vert else d["box"][2] - d["box"][0]
                for n in range(2, 7):
                    part = [[q for q in d["polys"] if _slot(q, d["box"], vert, span / n) == k] for k in range(n)]
                    mm = [_best(p, use, cfg) if p else [] for p in part]
                    if all(x and x[0][0] <= good for x in mm) and len({x[0][2] for x in mm}) == 1:
                        split = split or [{**_refit(d, p), "m": x} for p, x in zip(part, mm)]
            if split:
                devices += split
                continue
            left, gone, m2 = _peel(d["polys"], use, cfg, d.get("marks") or ())
            if m2:
                sheet["wires"] += [{"layer": d["layer"], "pts": p, "gap_pt": 0.0, "w": 0, "code": "", "from_device": True} for p in (u["pts"] for u in _unique([{"pts": p} for p in gone])) if length(p) >= 4]
                devices.append({**_refit(d, left), "m": m2})
                continue
            if all(length(q) >= 4 and _is_open(q) for q in d["polys"]) and (len(_unique([{"pts": q} for q in d["polys"]])) == 1 or side(d["box"]) > 25) and len(d["polys"]) <= 4:
                sheet["wires"] += [{"layer": d["layer"], "pts": q["pts"], "gap_pt": 0.0, "w": 0, "code": "", "from_device": True} for q in _unique([{"pts": q} for q in d["polys"]])]
                continue                                            # nét hở đứng một mình trên lớp thiết bị là dây, không phải ký hiệu
            devices.append({**d, "m": m})
    odd = [d for d in devices if not (d["m"] and d["m"][0][0] <= good) and side(d["box"]) >= 8]
    solo = [{"row": k, "q": sample(d["polys"]), "rad": radial(sample(d["polys"])), "ink": d["ink"], "size": side(d["box"]), "layers": {d["layer"]}, "tags": set()} for k, d in enumerate(odd)]
    for d in odd:
        b, got = d["box"], None
        vert = b[3] - b[1] > b[2] - b[0]
        for n in range(2, 7):
            part = [[q for q in d["polys"] if _slot(q, b, vert, side(b) / n) == k] for k in range(n)]
            small = [t for t in solo if t["ink"] < 0.7 * d["ink"] and t["layers"] == {d["layer"]}]
            if all(part) and small and all((_best(p, small, cfg) or [(9,)])[0][0] <= good for p in part):
                got = [{**_refit(d, p), "m": []} for p in part]
        if got:
            devices = [e for e in devices if e is not d] + got
    lone = [d for d in devices if side(d["box"]) <= 6 and not (d["m"] and d["m"][0][0] <= good)]
    devices = [d for d in devices if not any(d is e for e in lone)]
    for e in lone:                                                  # chân gắn tường của đèn vẽ ở lớp khác: mảnh nhỏ không tên sát một ký hiệu thì thuộc ký hiệu đó
        if not any(hits(grow(d["box"], cfg["piece_pt"]), e["box"]) for d in devices):
            devices.append(e)
    # 3. Chốt tên theo nhóm
    order = 0
    for g in _shape_groups(devices, cfg):
        order += 1
        n_ok = Counter()
        for d in g["items"]:
            m, have = [x for x in d["m"] if x[0] <= good], set(d["inner"]) | set(d["tags"])
            close = [x for x in m if x[0] <= m[0][0] + cfg["shape_tie"]]
            pick = [x for x in close if set(rows[x[2]]["tags"]) & have] or [x for x in close if not rows[x[2]]["tags"]] or close
            same = [x for x in pick if 0.85 <= x[1] <= 1.18]
            d["cands"] = [x[2] for x in (same or pick)]
            d["fit"] = bool(same)
            d["gap"] = d["m"][0][0] if d["m"] else None
            n_ok[tuple(sorted(d["cands"]))] += 1
        for d in g["items"]:
            c = d["cands"]
            if not c:
                d["row"], d["status"] = None, "không có trong bảng"
            elif len(c) == 1 and d["fit"]:
                d["row"], d["status"] = c[0], "khớp"
            else:
                d["row"], d["status"] = c[0], "cần chọn"
            d["shape"] = f"H{order}"
            for k in ("m", "fit", "core", "pieces", "marks"):
                d.pop(k, None)
        rowset = {(d["row"], d["status"]) for d in g["items"]}
        if len(rowset) > 1 and any(s != "khớp" for _, s in rowset):   # cùng hình mà kết luận lệch nhau: cả nhóm chờ người chọn
            cands = [r for r, _ in Counter(r for d in g["items"] for r in d["cands"]).most_common()]
            for d in g["items"]:
                if d["status"] != "khớp":
                    d["row"], d["status"], d["cands"] = cands[0] if cands else None, "cần chọn" if cands else "không có trong bảng", cands
    sheet["devices"] = devices


def _is_open(q) -> bool:
    return math.hypot(q[0][0] - q[-1][0], q[0][1] - q[-1][1]) > 2



def _slot(poly, box, vert, step) -> int:
    b = box_of(poly)
    c = (b[1] + b[3]) / 2 - box[1] if vert else (b[0] + b[2]) / 2 - box[0]
    return int(c // step) if step else 0


# ───────────────────────── mạch
def _attach(p, devices, panels, trays, wires, skip) -> tuple | None:
    """Đầu dây p nối vào đâu: thiết bị > khung mã tủ > thân dây khác > máng."""
    best = None
    for i, d in enumerate(devices):
        if inside(p, grow(d["box"], TOUCH_PT)):
            g = 0.0 if inside(p, d["box"]) else min(poly_dist(p, q) for q in d["polys"])
            if g <= TOUCH_PT and (best is None or g < best[0]):
                best = (g, ("d", i))
    if best:
        return best[1]
    for i, q in enumerate(panels):
        if inside(p, grow(q["box"], 2.5)):
            return ("p", i)
    for i, w in enumerate(wires):
        if i != skip and inside(p, grow(w["box"], 1.2)) and poly_dist(p, w["pts"]) <= 1.2:
            return ("w", i)
    for i, t in enumerate(trays):
        if inside(p, grow(t["box"], 3)) and poly_dist(p, t["pts"]) <= 3:
            return ("t", i)
    return None


def circuits(sheet: dict) -> list:
    """Mỗi mạch: thiết bị, dây, mã tủ, các đoạn nối (đầu, cuối, pt), kiểu đi dây, có về tủ hoặc vào máng chưa."""
    dev, wires, panels = sheet["devices"], sheet["wires"], sheet["panels"]
    for w in wires:
        w["box"] = box_of(w["pts"])
    nd, nw = len(dev), len(wires)
    u = _Union(nd + nw)
    wire_ends, homes = [], defaultdict(set)
    trays = sheet["trays"]
    for i, w in enumerate(wires):
        ends = [_attach(p, dev, panels, trays, wires, i) for p in (w["pts"][0], w["pts"][-1])]
        mids = []
        for j, d in enumerate(dev):                                 # dây đi xuyên qua thiết bị: vào rồi ra, vẫn là nối tiếp
            if hits(d["box"], w["box"]) and ("d", j) not in ends:
                c = ((d["box"][0] + d["box"][2]) / 2, (d["box"][1] + d["box"][3]) / 2)
                if poly_dist(c, w["pts"]) <= 0.3 * min(d["box"][2] - d["box"][0], d["box"][3] - d["box"][1]) + 0.5:
                    mids.append(j)
        for e in ends:
            if e and e[0] == "d":
                u.join(e[1], nd + i)
            elif e and e[0] == "w":
                u.join(nd + e[1], nd + i)
        for j in mids:
            u.join(j, nd + i)
        wire_ends.append((ends, mids))
    for ld in sheet["leaders"]:                                     # đường dóng: đuôi chạm thiết bị hoặc dây nào thì mạch đó về tủ ấy
        e = _attach(ld["pts"][-1], dev, [], [], wires, -1)
        if e:
            homes[u.find(e[1] if e[0] == "d" else nd + e[1])].add(ld["panel"])
            ld["to"] = e
    for i, (ends, _m) in enumerate(wire_ends):
        for e in ends:
            if e and e[0] == "p":
                homes[u.find(nd + i)].add(e[1])
    home2 = defaultdict(set)
    for k, v in homes.items():
        home2[u.find(k)] |= v
    comp = defaultdict(lambda: {"devices": [], "wires": []})
    for i in range(nd):
        comp[u.find(i)]["devices"].append(i)
    for i in range(nw):
        comp[u.find(nd + i)]["wires"].append(i)
    out = []
    for root, c in sorted(comp.items()):
        edges, deg, open_ends, tray, per = [], Counter(), 0, False, []
        for i in c["wires"]:
            ends, mids = wire_ends[i]
            w = wires[i]
            stops = []
            for e, p in ((ends[0], w["pts"][0]), (ends[1], w["pts"][-1])):
                if e is None:
                    open_ends += 1
                if e and e[0] == "t":
                    tray = True
            stops.append(ends[0] if ends[0] else ("x", (i, 0)))
            stops += [("d", j) for j in sorted(mids, key=lambda j: _along(dev[j], w["pts"]))]
            stops.append(ends[1] if ends[1] else ("x", (i, 1)))
            per.append(len(stops) - 1)
            for a, b in zip(stops, stops[1:]):
                edges.append((a, b))
                deg[a] += 1
                deg[b] += 1
        nodes = set(deg)
        loops = len(edges) - len(nodes) + 1 if edges else 0
        n_dev = len(c["devices"])
        kind = "chưa có dây" if not edges else "mạch vòng" if loops > 0 else "phân nhánh" if any(v > 2 for v in deg.values()) or any(n[0] == "w" for n in nodes) else "nối tiếp" if n_dev > 1 else "một điểm"
        out.append({"id": f"M{len(out) + 1}", "devices": c["devices"], "wires": c["wires"], "edges": edges, "_per_wire": per, "panels": sorted(home2.get(root, ())), "tray": tray, "open_ends": open_ends, "topology": kind,
                    "pt": round(sum(length(wires[i]["pts"]) for i in c["wires"]), 2)})
    return out


def _along(d, pts) -> float:
    c, acc, best = ((d["box"][0] + d["box"][2]) / 2, (d["box"][1] + d["box"][3]) / 2), 0.0, (9e9, 0.0)
    for a, b in zip(pts, pts[1:]):
        g = seg_dist(c, a, b)
        if g < best[0]:
            best = (g, acc + math.hypot(c[0] - a[0], c[1] - a[1]))
        acc += math.hypot(b[0] - a[0], b[1] - a[1])
    return best[1]


# ───────────────────────── tuyến thi công đề xuất
def main_angle(sheet: dict) -> float:
    """Phương chính của mặt bằng (độ, 0..90) theo tổng chiều dài nét máng, dây, thiết bị thẳng."""
    v = Counter()
    for s in sheet["trays"] + sheet["wires"] + [{"pts": q} for d in sheet["devices"] for q in d["polys"]]:
        for a, b in zip(s["pts"], s["pts"][1:]):
            ln = math.hypot(b[0] - a[0], b[1] - a[1])
            if ln > 4:
                v[round(math.degrees(math.atan2(b[1] - a[1], b[0] - a[0])) % 90) % 90] += ln
    return float(v.most_common(1)[0][0]) if v else 0.0


def shop_routes(sheet: dict, circ: list, angle: float = 0.0, reach: float = 1e9) -> list:
    """Vẽ lại dây của từng mạch theo hai phương nhà. Giữ nguyên thiết kế nối cái nào với cái nào; chỉ đổi đường đi: đoạn vuông góc, dùng lại đoạn đã có của
    chính mạch đó. Thiết bị chưa có dây được nối vào thiết bị cùng tuyến cấp (feed) gần nhất trong tầm reach, đánh dấu new=True để người duyệt;
    ngoài tầm đó thì để trống, không kéo bừa ngang nhà."""
    ca, sa = math.cos(math.radians(angle)), math.sin(math.radians(angle))
    fwd = lambda p: (p[0] * ca + p[1] * sa, -p[0] * sa + p[1] * ca)
    back = lambda p: (p[0] * ca - p[1] * sa, p[0] * sa + p[1] * ca)
    dev, wires = sheet["devices"], sheet["wires"]
    mid = lambda i: fwd(((dev[i]["box"][0] + dev[i]["box"][2]) / 2, (dev[i]["box"][1] + dev[i]["box"][3]) / 2))
    out = []

    def lay(done, a, b, tag, cid):
        """Hai cách rẽ; lấy cách phải kéo thêm ít nhất."""
        best = None
        for turn in ((b[0], a[1]), (a[0], b[1])):
            legs = [(p, q) for p, q in ((a, turn), (turn, b)) if math.hypot(q[0] - p[0], q[1] - p[1]) > 0.2]
            fresh = [r for leg in legs for r in _minus(leg, done)]
            n = sum(math.hypot(q[0] - p[0], q[1] - p[1]) for p, q in fresh)
            if best is None or n < best[0] - 1e-6:
                best = (n, fresh)
        for p, q in best[1]:
            done.append((p, q))
            out.append({"circuit": cid, "pts": [back(p), back(q)], "pt": math.hypot(q[0] - p[0], q[1] - p[1]), "new": tag})

    laid = {}
    for c in circ:
        if not c["edges"]:
            continue
        done = laid.setdefault(c["id"], [])
        spot = {}
        for i in c["wires"]:
            spot[("x", (i, 0))], spot[("x", (i, 1))] = fwd(wires[i]["pts"][0]), fwd(wires[i]["pts"][-1])
        for (a, b), i in zip(c["edges"], [i for i in c["wires"] for _ in range(_n_edges(c, i))]):
            ends = []
            for e, p in ((a, wires[i]["pts"][0]), (b, wires[i]["pts"][-1])):
                ends.append(mid(e[1]) if e[0] == "d" else fwd(p))
            lay(done, ends[0], ends[1], False, c["id"])
    wired = {i for c in circ if c["edges"] for i in c["devices"]}
    owner = {i: c["id"] for c in circ if c["edges"] for i in c["devices"]}
    pending = [i for i in range(len(dev)) if i not in wired and dev[i].get("needs_wire")]
    while pending:                                                  # cây nối ngắn nhất, mỗi lượt thêm thiết bị gần nhất
        pick = None
        for i in pending:
            for j in wired:
                if dev[j].get("needs_wire") and dev[j]["feed"] == dev[i]["feed"]:
                    a, b = mid(i), mid(j)
                    g = abs(a[0] - b[0]) + abs(a[1] - b[1])
                    if g <= reach and (pick is None or g < pick[0]):
                        pick = (g, i, j)
        if pick is None:                                            # nhóm này chưa có thiết bị nào có dây: bắt đầu từ một cái
            i = pending[0]
            wired.add(i)
            owner[i] = next(c["id"] for c in circ if i in c["devices"])
            pending.remove(i)
            continue
        _g, i, j = pick
        lay(laid.setdefault(owner[j], []), mid(j), mid(i), True, owner[j])
        wired.add(i)
        owner[i] = owner[j]
        pending.remove(i)
    return out


def _n_edges(c: dict, wire: int) -> int:
    return c["_per_wire"][c["wires"].index(wire)] if "_per_wire" in c else 1


def _minus(leg, done) -> list:
    """Phần của đoạn leg chưa trùng với các đoạn đã đi (cùng phương, cách dưới 0,6 pt)."""
    (x0, y0), (x1, y1) = leg
    horiz = abs(y1 - y0) < abs(x1 - x0)
    lo, hi = (min(x0, x1), max(x0, x1)) if horiz else (min(y0, y1), max(y0, y1))
    at = y0 if horiz else x0
    cover = []
    for (a, b) in done:
        h = abs(b[1] - a[1]) < abs(b[0] - a[0])
        if h == horiz and abs((a[1] if h else a[0]) - at) < 0.6:
            cover.append((min(a[0], b[0]), max(a[0], b[0])) if h else (min(a[1], b[1]), max(a[1], b[1])))
    free, cur = [], lo
    for a, b in sorted(cover):
        if a > cur:
            free.append((cur, min(a, hi)))
        cur = max(cur, b)
        if cur >= hi:
            break
    if cur < hi:
        free.append((cur, hi))
    return [((a, at), (b, at)) if horiz else ((at, a), (at, b)) for a, b in free if b - a > 0.2]
