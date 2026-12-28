# -*- coding: utf-8 -*-
"""ỐNG GIÓ, THANG MÁNG vẽ HAI MÉP -> đường TIM và bề rộng đo được. Tất định, chỉ dùng hình học và nhãn cỡ.

  1. Gom nét theo hướng, rồi theo trục (cùng đường thẳng), nối nét đứt. Bỏ HOA VĂN: từ 6 nét song song dài bằng nhau, cách đều và dày.
  2. Cắt theo chiều dọc thành từng lát ở các đầu nét. Trong mỗi lát, các mép xếp thứ tự theo chiều ngang; quy hoạch động chọn cách ghép
     cặp KHÔNG cắt nhau có điểm cao nhất. Điểm: có cặp hơn lẻ loi, bề rộng khớp nhãn cỡ gần đó, hai mép dài xấp xỉ nhau, ống hẹp hơn ống rộng.
     Ghép tham lam theo khoảng cách thì hai ống chạy sát nhau bị ghép nhầm thành "khe giữa hai ống".
  3. Nối các lát cùng cặp thành đường tim. Quãng một mép bị nhánh cắt mà mép kia chạy liền thì tính liền.
  4. Bỏ cặp ngắn nằm gọn trong lòng ống khác (thanh ngang của thang cáp, nắp, ký hiệu), cặp ngang ống ở co và côn, hộp gen đứng.

Đầu vào là NÉT GỐC của lớp, không phải mạng của opentakeoff: opentakeoff tự gộp hai mép cách nhau dưới khoảng 5 pt thành một đường nên
nhánh nhỏ mất bề rộng (PRJ M-10112: nhánh 150x100 ở 1/100).

Nét không ghép được trả về riêng (`le`), không cộng vào mét tim. Co, tê, côn vẽ xiên hoặc cong nên không nằm trong mét tim."""
from __future__ import annotations

import math
import re
from bisect import bisect_left
from collections import defaultdict

MIN_MM, MAX_MM = 45.0, 2600.0        # bề rộng chấp nhận được
MAX_FREE = {"thang_mang": 1200.0}    # bề rộng tối đa khi KHÔNG có nhãn khớp
HATCH_N = 6                          # số nét song song bằng nhau, dày, thì là hoa văn
AXIS_PT = 0.6                        # hai nét lệch ngang dưới chừng này là cùng một mép
MIN_EDGE_PT = 1.5                    # nét ngắn hơn là đầu nét, chấm
BRIDGE_MM = 1500.0                   # một mép bị nhánh rẽ cắt quãng tối đa chừng này
LABEL_PT = 140.0                     # như quantity.SIZE_R
ANGLE = math.radians(1.0)
_NUM = re.compile(r"\d{2,4}")


def dims(size: str) -> tuple:
    """Kích thước có thể là bề rộng nhìn từ trên: ống gió cả hai cạnh, thang máng WxH chỉ W."""
    n = tuple(int(v) for v in _NUM.findall(size))
    return n[:1] if size.startswith("W") else n


def fits(mm: float, d: int) -> bool:
    """Bề rộng đo được có phải kích thước d không: nét in dày và làm tròn khi xuất làm lệch vài mm."""
    return abs(mm - d) <= max(18.0, 0.04 * d)


def _merge(iv: list, gap: float = 0.0) -> list:
    out = []
    for a, b in sorted(iv):
        if out and a <= out[-1][1] + gap:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return out


def _directions(lines: list) -> list:
    """[(góc, [số nét])] — gom nét theo hướng, sai khác tối đa 1 độ; hướng nhiều mét làm chuẩn trước."""
    ang = [math.atan2(y1 - y0, x1 - x0) % math.pi for x0, y0, x1, y1 in lines]
    ln = [math.hypot(x1 - x0, y1 - y0) for x0, y0, x1, y1 in lines]
    bins = defaultdict(float)
    for a, n in zip(ang, ln):
        bins[round(a / ANGLE * 2) % 360] += n
    left, out = set(range(len(lines))), []
    for b in sorted(bins, key=lambda b: (-bins[b], b)):
        base = b * ANGLE / 2
        ids = [i for i in sorted(left) if abs((ang[i] - base + math.pi / 2) % math.pi - math.pi / 2) <= ANGLE]
        if ids:
            w = sum(ln[i] for i in ids)
            mean = base + sum(ln[i] * ((ang[i] - base + math.pi / 2) % math.pi - math.pi / 2) for i in ids) / w
            out.append((mean, ids))
            left -= set(ids)
    return out


def _axes(lines: list, ids: list, c: float, s: float) -> list:
    """[(lệch ngang, [[t0, t1]])] của các mép cùng hướng."""
    raw = sorted(((-(x0 + x1) / 2 * s + (y0 + y1) / 2 * c), *sorted((x0 * c + y0 * s, x1 * c + y1 * s))) for x0, y0, x1, y1 in (lines[i] for i in ids))
    out = []
    for off, a, b in raw:
        if out and off - out[-1][0] <= AXIS_PT:
            out[-1][1].append((a, b))
        else:
            out.append([off, [(a, b)]])
    out = [(off, _merge(iv, 0.7)) for off, iv in out]
    return [(off, _solid(iv)) for off, iv in out if not _dotted(iv)]


def _dotted(iv: list) -> bool:
    """Hàng vạch li ti cách xa nhau (lỗ thang cáp, bọc cách nhiệt) là hoa văn, không phải mép vẽ nét đứt."""
    dash = sorted(b - a for a, b in iv)
    gaps = sorted(b[0] - a[1] for a, b in zip(iv, iv[1:]))
    return len(iv) >= 5 and dash[-1] <= 2.5 and gaps[len(gaps) // 2] >= dash[len(dash) // 2]


def _solid(iv: list) -> list:
    """Nối kiểu nét đứt: khe dưới 24 pt, không dài hơn vạch, lặp lại cùng cỡ từ 3 lần trên một trục. Khe dài hơn vạch là đầu bịt của dãy nhánh xếp thẳng hàng."""
    dash = sorted(b - a for a, b in iv)[len(iv) // 2] if iv else 0.0
    gaps = [b[0] - a[1] for a, b in zip(iv, iv[1:])]
    out = [list(iv[0])] if iv else []
    for g, cur in zip(gaps, iv[1:]):
        if g <= min(24.0, dash + 0.3) and sum(abs(g - h) <= 0.3 for h in gaps) >= 3:
            out[-1][1] = cur[1]
        else:
            out.append(list(cur))
    return out


def _evenly(offs: list, at: float, limit: float) -> int:
    """Số nét cách đều liên tiếp quanh nét `at`."""
    k, best = offs.index(at), 1
    for g in {offs[k + 1] - at if k + 1 < len(offs) else 0.0, at - offs[k - 1] if k else 0.0}:
        if not 0 < g <= limit:
            continue
        lo = hi = k
        while lo and abs(offs[lo] - offs[lo - 1] - g) <= 0.15 * g + 0.05:
            lo -= 1
        while hi + 1 < len(offs) and abs(offs[hi + 1] - offs[hi] - g) <= 0.15 * g + 0.05:
            hi += 1
        best = max(best, hi - lo + 1)
    return best


def _no_hatch(ax: list) -> list:
    """Bỏ các nét hoa văn: nó nằm trong dãy từ HATCH_N nét cùng hướng, dài bằng nhau, CÁCH ĐỀU LIÊN TIẾP không quá 0,35 lần chiều dài.
    Dãy nhánh ống bằng nhau (cửa xả vệ sinh, thang cáp song song) có khe trong ống khác khe giữa hai ống nên không phải hoa văn."""
    segs = [(off, a, b, k) for k, (off, iv) in enumerate(ax) for a, b in iv]
    drop, lo = set(), 0
    offs = [s[0] for s in segs]
    for n, (off, a, b, k) in enumerate(segs):
        ln, mid = b - a, (a + b) / 2
        i, near = bisect_left(offs, off - 1.5 * ln), []
        while i < len(segs) and offs[i] <= off + 1.5 * ln:
            o, p, q, _ = segs[i]
            if abs((q - p) - ln) <= 0.12 * ln and abs((p + q) / 2 - mid) <= 1.5 * ln:
                near.append(o)
            i += 1
        if _evenly(sorted(set(near)), off, 0.35 * ln) >= HATCH_N:
            drop.add((k, a, b))
    if len(drop) >= HATCH_N:                                      # hướng này có hoa văn: bỏ nốt vạch bị xén ngắn ở co, tê
        cap = 2.5 * sorted(b - a for _k, a, b in drop)[len(drop) // 2]
        for off, a, b, k in segs:
            if b - a <= cap and (k, a, b) not in drop:
                r = max(b - a, cap / 2.5)
                i = bisect_left(offs, off - 1.5 * r)
                j = bisect_left(offs, off + 1.5 * r)
                if sum(abs((s[1] + s[2]) / 2 - (a + b) / 2) <= 1.5 * r for s in segs[i:j]) >= 4:
                    drop.add((k, a, b))
    return [(off, kept) for k, (off, iv) in enumerate(ax) if (kept := [v for v in iv if (k, *v) not in drop])]


def centerlines(lines: list, labels: list, mm: float, cls: str = "ong_gio") -> dict:
    """lines = [(x0, y0, x1, y1)] ở điểm PDF, CÙNG một layer; labels = [(x, y, cỡ)]; mm = số mm thật của một điểm.
    Trả {"runs": [{"line", "w": bề rộng mm, "size": cỡ của nhãn khớp hoặc ""}], "le": số điểm mép không ghép được, "n": số nét}."""
    lines = [tuple(q) for q in lines if math.hypot(q[2] - q[0], q[3] - q[1]) >= MIN_EDGE_PT]
    boxes, total = [], 0.0
    for ang, ids in _directions(lines):
        c, s = math.cos(ang), math.sin(ang)
        tags = [(x * c + y * s, -x * s + y * c, z) for x, y, z in labels]
        ax = _no_hatch(_axes(lines, ids, c, s))
        total += sum(b - a for _off, iv in ax for a, b in iv)
        for r in _pair(ax, tags, mm, MAX_FREE.get(cls, MAX_MM)):
            t0, t1, off, w, size = r
            boxes.append({"t": (t0, t1), "off": off, "c": c, "s": s, "w": w, "size": size,
                          "line": (t0 * c - off * s, t0 * s + off * c, t1 * c - off * s, t1 * s + off * c)})
    boxes = _drop_caps(_drop_inner(_drop_risers(boxes, lines, mm), mm), mm)
    used = sum(2 * (b["t"][1] - b["t"][0]) for b in boxes)
    return {"runs": [{k: b[k] for k in ("line", "w", "size")} for b in boxes], "le": max(0.0, total - used), "n": len(lines)}


def _pair(ax: list, tags: list, mm: float, free: float) -> list:
    """Ghép mép trong một hướng. Trả [(t0, t1, lệch tim, bề rộng mm, cỡ)]."""
    n, cand = len(ax), {}
    order = [a[0] for a in ax]
    for i in range(n):
        for j in range(i + 1, n):
            w = (order[j] - order[i]) * mm
            if w > MAX_MM:
                break
            if w < MIN_MM:
                continue
            ov = _overlap(ax[i][1], ax[j][1])
            if ov:
                cand[(i, j)] = (w, ov)
    if not cand:
        return []
    # điểm của từng quãng chung, chấm một lần
    scored = defaultdict(list)                                    # i -> [(t0, t1, j, điểm, cỡ)]
    sure = defaultdict(list)                                      # mép đã thuộc ống có nhãn ngay trên nó
    for (i, j), (w, ov) in cand.items():
        mid = (order[i] + order[j]) / 2
        core = [ax[k][1] for k in range(i + 1, j) if abs(order[k] - mid) <= 0.4]      # nét tim vẽ sẵn giữa hai mép
        for a, b, la, lb in ov:
            near = [(max(a - t, 0, t - b) ** 2 + (o - mid) ** 2, z) for t, o, z in tags if a - LABEL_PT <= t <= b + LABEL_PT and abs(o - mid) <= LABEL_PT]
            hit = min(((d, z) for d, z in near if any(fits(w, v) for v in dims(z)) and d <= LABEL_PT ** 2), default=None)
            if hit and hit[0] <= (w / mm + 25.0) ** 2:            # nhãn nằm ngay trên ống
                sure[i].append((a, b))
                sure[j].append((a, b))
            if not hit and w > free:
                continue
            even = (b - a) / max(la, lb, 1e-6)
            tim = 0.5 if any(_covers(iv, a + 0.1 * (b - a), b - 0.1 * (b - a)) for iv in core) else 0.0
            if (hit or tim) and any(abs(order[p] + order[q] - 2 * mid) <= 0.8 and _covers(ax[p][1], a + 0.1 * (b - a), b - 0.1 * (b - a)) for p in range(i + 1, j) for q in range(p + 1, j)):
                tim = 1.8                                         # nét trong đối xứng (kèm nhãn khớp hoặc nét tim): lòng thang cáp, thành trong của ống bọc
            slim = min(1.0, (b - a) * mm / w)                     # quãng chung ngắn hơn bề rộng: khó là ống
            scored[i].append((a, b, j, 1.0 + tim + (0.8 if hit else 0.0) + 0.5 * even + 0.3 * slim - 0.4 * w / MAX_MM, hit[1] if hit else ""))
    for i, g in scored.items():                                   # dải hẹp giữa thành ống và lớp bọc: mép đã có chủ thì không ghép với nét lạ
        for k, (a, b, j, sc, z) in enumerate(g):
            if not z and any(min(b, q) - max(a, p) > 0.5 * (b - a) for p, q in sure[i] + sure[j]):
                g[k] = (a, b, j, 0.2, z)
    cuts = sorted({round(v, 2) for g in scored.values() for a, b, *_ in g for v in (a, b)})
    events, live = defaultdict(list), {}
    for i, g in scored.items():
        for k, (a, b, j, sc, z) in enumerate(g):
            events[round(a, 2)].append((1, i, j, sc, z, k))
            events[round(b, 2)].append((0, i, j, sc, z, k))
    won: dict = defaultdict(list)                                 # (i, j) -> [(t0, t1, cỡ)]
    for t0, t1 in zip(cuts, cuts[1:]):
        for on, i, j, sc, z, k in sorted(events[t0]):
            if on:
                live[(i, k)] = (i, j, sc, z)
            else:
                live.pop((i, k), None)
        for i, j, z in _best(list(live.values())):
            won[(i, j)].append((t0, t1, z))
    out = []
    for (i, j), parts in sorted(won.items()):
        out += _join(parts, ax[i], ax[j], order, i, j, mm)
    return out


def _overlap(a: list, b: list) -> list:
    """[(t0, t1, dài mép a, dài mép b)] của các quãng chung."""
    out, i, j = [], 0, 0
    while i < len(a) and j < len(b):
        lo, hi = max(a[i][0], b[j][0]), min(a[i][1], b[j][1])
        if hi - lo > 0.5:
            out.append((lo, hi, a[i][1] - a[i][0], b[j][1] - b[j][0]))
        if a[i][1] < b[j][1]:
            i += 1
        else:
            j += 1
    return out


def _best(live: list) -> list:
    """Chọn các cặp (i, j) rời nhau theo chiều ngang, tổng điểm cao nhất. Quy hoạch động trên các mép đã xếp thứ tự."""
    if len(live) == 1:
        return [(live[0][0], live[0][1], live[0][3])]
    if not live:
        return []
    live = sorted(live, key=lambda v: (v[1], v[0]))
    ends = sorted({v[1] for v in live})
    best, take = {-1: (0.0, None)}, -1
    top: list = [(-1, 0.0, None, None)]                            # (mép cuối, điểm, cặp, chỉ số trước)
    for e in ends:
        cur = (e, top[-1][1], None, len(top) - 1)
        for i, j, sc, z in (v for v in live if v[1] == e):
            k = len(top) - 1
            while top[k][0] >= i:
                k -= 1
            if top[k][1] + sc > cur[1] + 1e-9:
                cur = (e, top[k][1] + sc, (i, j, z), k)
        top.append(cur)
    out, k = [], len(top) - 1
    while k > 0:
        if top[k][2]:
            out.append(top[k][2])
        k = top[k][3]
    return out


def _covers(iv: list, a: float, b: float) -> bool:
    return any(p <= a + 0.5 and q >= b - 0.5 for p, q in iv)


def _join(parts: list, ea: tuple, eb: tuple, order: list, i: int, j: int, mm: float) -> list:
    parts, runs = sorted(parts), []
    for a, b, z in parts:
        if runs:
            r = runs[-1]
            gap = a - r[1]
            if gap <= 0.05 or gap * mm <= BRIDGE_MM and (_covers(ea[1], r[1], a) or _covers(eb[1], r[1], a)):
                r[1] = b
                r[2][z] += b - a
                continue
        runs.append([a, b, defaultdict(float, {z: b - a})])
    w, off, out = (order[j] - order[i]) * mm, (order[i] + order[j]) / 2, []
    for a, b, zs in runs:
        named = {z: v for z, v in zs.items() if z}
        out.append((a, b, off, w, max(sorted(named), key=named.get) if named else ""))
    return out


def _drop_risers(boxes: list, lines: list, mm: float) -> list:
    """Bỏ hộp gen đứng: hình chữ nhật ngắn có nét chéo nối hai góc."""
    grid = defaultdict(list)
    for x0, y0, x1, y1 in lines:
        grid[(round((x0 + x1) / 2 / 8), round((y0 + y1) / 2 / 8))].append((x0, y0, x1, y1))
    out = []
    for b in boxes:
        ln, w = b["t"][1] - b["t"][0], b["w"] / mm
        cx, cy = (b["line"][0] + b["line"][2]) / 2, (b["line"][1] + b["line"][3]) / 2
        tol = max(1.0, 0.1 * w)
        if ln <= 3.0 * w and any(abs(math.hypot(x1 - x0, y1 - y0) - math.hypot(ln, w)) <= 2 * tol and math.hypot((x0 + x1) / 2 - cx, (y0 + y1) / 2 - cy) <= tol
                                 and abs((x1 - x0) * b["s"] - (y1 - y0) * b["c"]) > 0.5 * w
                                 for gx in (-1, 0, 1) for gy in (-1, 0, 1) for x0, y0, x1, y1 in grid[(round(cx / 8) + gx, round(cy / 8) + gy)]):
            continue
        out.append(b)
    return out


def _drop_caps(boxes: list, mm: float) -> list:
    """Bỏ cặp NGANG ống ở co, côn, đầu bịt: dài đúng bằng bề rộng một ống vuông góc, tâm nằm trên trục và ngay đầu (hoặc trong) ống đó.
    Nhánh rẽ thật bắt đầu từ mép ống chính nên tâm của nó không nằm trên trục."""
    out = []
    for b in boxes:
        ln, (x0, y0, x1, y1) = (b["t"][1] - b["t"][0]) * mm, b["line"]
        cx, cy, cap = (x0 + x1) / 2, (y0 + y1) / 2, False
        for g in boxes:
            if g is b or abs(b["c"] * g["c"] + b["s"] * g["s"]) > 0.05 or (g["t"][1] - g["t"][0]) * mm < ln * 0.8 or abs(ln - g["w"]) > max(40.0, 0.12 * g["w"]):
                continue
            t, o = cx * g["c"] + cy * g["s"], -cx * g["s"] + cy * g["c"]
            if abs(o - g["off"]) * mm <= 0.2 * g["w"] and max(g["t"][0] - t, t - g["t"][1], 0) * mm <= max(b["w"], g["w"]):
                cap = True
                break
        if not cap:
            out.append(b)
    return out


def _drop_inner(boxes: list, mm: float) -> list:
    """Bỏ cặp ngắn nằm trong lòng một ống dài hơn: thanh ngang của thang cáp, nắp ống, ký hiệu van. Bỏ cả mẩu ngắn hơn nửa bề rộng mà không có nhãn."""
    order = sorted(range(len(boxes)), key=lambda k: -(boxes[k]["t"][1] - boxes[k]["t"][0]))
    keep, cell, grid = [], 60.0, defaultdict(list)
    for k in order:
        b = boxes[k]
        ln = b["t"][1] - b["t"][0]
        x0, y0, x1, y1 = b["line"]
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        if ln * mm < (0.5 if b["size"] else 1.2) * b["w"]:
            continue
        if ln * mm < 1.2 * b["w"] and len(d := [int(v) for v in _NUM.findall(b["size"])]) == 2 and (fits(ln * mm, d[0]) and fits(b["w"], d[1]) or fits(ln * mm, d[1]) and fits(b["w"], d[0])):
            continue                                              # hình chữ nhật đúng bằng tiết diện ghi trên nhãn: ống đứng trong hộp gen
        inside = False
        for g in grid[(int(cx // cell), int(cy // cell))]:
            t, o = cx * g["c"] + cy * g["s"], -cx * g["s"] + cy * g["c"]
            cross = abs(b["c"] * g["s"] - b["s"] * g["c"]) > 0.05
            if g["t"][0] <= t <= g["t"][1] and abs(o - g["off"]) * mm < g["w"] / 2 and (ln * mm <= 1.15 * g["w"] if cross else b["w"] < g["w"]):
                inside = True
                break
        if inside:
            continue
        keep.append(k)
        n = max(1, math.ceil(math.hypot(x1 - x0, y1 - y0) / (cell / 2)))
        r = int(b["w"] / 2 / mm // cell) + 1
        seen = set()
        for q in range(n + 1):
            gx, gy = int((x0 + (x1 - x0) * q / n) // cell), int((y0 + (y1 - y0) * q / n) // cell)
            for dx in range(-r, r + 1):
                for dy in range(-r, r + 1):
                    if (gx + dx, gy + dy) not in seen:
                        seen.add((gx + dx, gy + dy))
                        grid[(gx + dx, gy + dy)].append(b)
    return [boxes[k] for k in sorted(keep)]
