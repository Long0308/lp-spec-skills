# -*- coding: utf-8 -*-
"""Lưới trục: đọc từ bản kiến trúc của đúng tầng, vẽ lại suốt từng khung kèm bóng trục.

Xref kiến trúc cắt theo ranh nên trục chỉ còn một đoạn ngắn và mất tên. Ở đây lấy đường trục và tên trục gốc (kể cả trục xiên) rồi vẽ lại,
theo mục "axes" trong frame của bộ:
  "gon"     (mặc định, để link Revit) chỉ trục đi qua vùng và hai trục gốc; mỗi trục một bóng và một đoạn ngắn sát mép vùng. Revit đã có Grid
            của nó, chỉ cần đủ để đối chiếu: giao điểm gốc đánh dấu bằng một vòng tròn chữ thập (build).
  "day-du"  mọi trục chạy hết khung, bóng ở hai đầu: để in tờ riêng không kèm Revit.
  false     không vẽ.
Mọi khung dùng chung một khối LUOI-TRUC, chèn đúng độ dời của khung.
"""
from __future__ import annotations

import json
import math
import re

from shapely.geometry import LineString, Point, box
from shapely.strtree import STRtree

from . import geom
from .cad import cmd, lit, pt, text

BLOCK, LAYER, NAMES = "LUOI-TRUC", "LUOI-TRUC", "TEN-TRUC"
LABEL = re.compile(r"[A-Z]{0,2}\d{0,3}([.\-'/][A-Z0-9]{1,3})?'?", re.I)


def mode(F: dict) -> str:
    """Kiểu lưới của một khung: "gon" | "day-du" | "" (không vẽ)."""
    v = F.get("axes", "gon")
    v = {True: "day-du", False: "", None: ""}.get(v, v)
    if v not in ("gon", "day-du", ""):
        from .project import ProfileError
        raise ProfileError(f'frame.axes là {v!r}; chỉ nhận "gon", "day-du" hoặc false')
    return v


def _on(a, p) -> float:
    """Khoảng cách điểm tới đường thẳng chứa trục."""
    (x0, y0), (x1, y1) = a["p"], a["q"]
    return abs((x1 - x0) * (y0 - p[1]) - (x0 - p[0]) * (y1 - y0)) / math.hypot(x1 - x0, y1 - y0)


def axes(J, plan: str) -> list:
    """[{"name", "p", "q"}] theo toạ độ mặt bằng. Bản kiến trúc không có trục thì lấy "grid" trong hồ sơ."""
    c = J.catalogs(["=" + plan])["=" + plan]
    f = J.work / "kientruc" / f"truc_{c['sha'][:16]}.json"
    if f.is_file():
        A = json.loads(f.read_text(encoding="utf-8"))
    else:
        d = geom.read(J.stem("=" + plan).with_suffix(".dxf"))
        rx, L, T = re.compile(J.rules["grid_layers"], re.I), [], []
        for e in d.modelspace():
            t = e.dxftype()
            if t == "LINE" and rx.search(e.dxf.layer):
                L.append(((e.dxf.start.x, e.dxf.start.y), (e.dxf.end.x, e.dxf.end.y)))
            elif t == "LWPOLYLINE" and rx.search(e.dxf.layer):
                v = [(q[0], q[1]) for q in e.get_points("xy")]
                L += list(zip(v, v[1:]))
            elif t in ("TEXT", "MTEXT"):
                T.append((geom.text_of(e).strip(), geom.box(e)))
            elif t == "INSERT":
                T += [(a.dxf.text.strip(), [e.dxf.insert.x, e.dxf.insert.y] * 2) for a in e.attribs]
        T = [(s.upper(), ((b[0] + b[2]) / 2, (b[1] + b[3]) / 2)) for s, b in T if b and s and LABEL.fullmatch(s)]
        A = []
        for p, q in sorted(L, key=lambda s: -math.dist(*s)):
            n = min(((math.dist(z, e), s) for s, z in T for e in (p, q)), default=(9e9, ""))
            if math.dist(p, q) < J.rules["grid_min"] or n[0] > J.rules["grid_label"]:
                continue                         # đoạn gãy ở đầu trục, hoặc đường không có tên
            if not any(a["name"] == n[1] or (_on(a, p) < 1 and _on(a, q) < 1) for a in A):
                A.append(dict(name=n[1], p=list(p), q=list(q)))
        A.sort(key=lambda a: a["name"])
        f.write_text(json.dumps(A, ensure_ascii=False), encoding="utf-8")
    if not A and (G := J.P.get("grid")):
        A = [dict(name=k, p=[float(x), 0.0], q=[float(x), 1000.0]) for k, x in G["x"].items()] + [dict(name=k, p=[0.0, float(y)], q=[1000.0, float(y)]) for k, y in G["y"].items()]
    return A


def chord(a: dict, L):
    """Đoạn trục (kéo dài vô hạn) nằm trong khung L, None nếu trục chỉ sượt góc khung."""
    (x0, y0), (x1, y1) = a["p"], a["q"]
    n = math.hypot(x1 - x0, y1 - y0)
    ux, uy = (x1 - x0) / n * 1e6, (y1 - y0) / n * 1e6
    g = LineString([(x0 - ux, y0 - uy), (x0 + ux, y0 + uy)]).intersection(box(*L))
    return list(g.coords) if g.geom_type == "LineString" and g.length > .25 * min(L[2] - L[0], L[3] - L[1]) else None


def reference(A: list, cx: float, cy: float):
    """Điểm giao trục đứng và trục ngang gần tâm vùng nhất, dùng làm điểm gốc đối chiếu khi hồ sơ không khai "grid"."""
    V = [(abs(a["p"][0] - cx), a["name"], a["p"][0]) for a in A if abs(a["p"][0] - a["q"][0]) < .5]
    H = [(abs(a["p"][1] - cy), a["name"], a["p"][1]) for a in A if abs(a["p"][1] - a["q"][1]) < .5]
    return (min(V)[1], min(H)[1], min(V)[2], min(H)[2]) if V and H else None


def place(A: list, L, SC: float, busy: list) -> list:
    """Chọn chỗ bóng trục ở hai đầu: sát mép khung, vướng ghi chú thì lùi dần vào, không có chỗ trống thì bỏ đầu đó."""
    r, out, put = 3.5 * SC, [], []
    T = STRtree(busy) if busy else None
    inner = [L[0] + 1.5 * r, L[1] + 1.5 * r, L[2] - 1.5 * r, L[3] - 1.5 * r]
    hits = lambda z: (sum(1 for j in T.query(z.buffer(1.25 * r)) if busy[int(j)].distance(z) < 1.25 * r) if T else 0) + sum(5 for q in put if q.distance(z) < 2.3 * r)
    for a in A:
        c, full = chord(a, inner), chord(a, L)
        if not c or not full:
            continue
        g, ends = LineString(c), []
        for back in (False, True):
            best = None
            for k in range(int(.35 * g.length / r)):
                z = g.interpolate(g.length - k * r if back else k * r)
                n = hits(z)
                if best is None or n < best[0]:
                    best = (n, z)
                if not n:
                    break
            ends.append(best)
        ok = [e for e in ends if e and e[0] == 0] or [min((e for e in ends if e), key=lambda e: e[0])]
        put += [e[1] for e in ok]
        F, mid = LineString(full), g.interpolate(.5, normalized=True)
        tip = lambda e, end: F.interpolate(F.project(e[1]) + (r if F.project(e[1]) < F.project(mid) else -r)) if any(e is o for o in ok) else Point(end)
        near = (full[0], full[-1]) if F.project(ends[0][1]) < F.project(ends[1][1]) else (full[-1], full[0])
        s, t = tip(ends[0], near[0]), tip(ends[1], near[1])
        out.append(dict(name=a["name"], line=[s.x, s.y, t.x, t.y], at=[[e[1].x, e[1].y] for e in ok], r=r))
    return out


def _span(a: dict, zone, ref):
    """(điểm gốc, hướng đơn vị, t nhỏ nhất, t lớn nhất) của phần trục nằm trên vùng. Hướng dương là lên trên (trục đứng) hoặc sang trái (trục ngang).
    Trục không chạm vùng thì None, trừ hai trục gốc: lấy ngay tại giao điểm gốc."""
    (x0, y0), (x1, y1) = a["p"], a["q"]
    n = math.hypot(x1 - x0, y1 - y0)
    ux, uy = (x1 - x0) / n, (y1 - y0) / n
    if (uy < 0) if abs(uy) >= abs(ux) else (ux > 0):
        ux, uy = -ux, -uy
    g = LineString([(x0 - ux * 1e6, y0 - uy * 1e6), (x0 + ux * 1e6, y0 + uy * 1e6)]).intersection(zone.buffer(50, join_style=2))
    P = [c for q in getattr(g, "geoms", [g]) for c in q.coords] if not g.is_empty else [ref[2:4]] if ref and a["name"] in ref[:2] else []
    T = [(x - x0) * ux + (y - y0) * uy for x, y in P]
    return ((x0, y0), (ux, uy), min(T), max(T)) if T else None


def place_short(A: list, L, SC: float, busy: list, zone, ref) -> list:
    """Lưới rút gọn: một bóng trục mỗi trục, đứng ngay ngoài mép vùng (trên, trái; vướng ghi chú thì lùi ra hoặc sang đầu kia), nối vào vùng bằng một đoạn ngắn."""
    r, out, put = 3.5 * SC, [], []
    T, inner = STRtree(busy) if busy else None, box(L[0] + 1.5 * r, L[1] + 1.5 * r, L[2] - 1.5 * r, L[3] - 1.5 * r)
    hits = lambda z: (sum(1 for j in T.query(z.buffer(1.25 * r)) if busy[int(j)].distance(z) < 1.25 * r) if T else 0) + sum(5 for q in put if q.distance(z) < 2.3 * r)
    for a in A:
        s = _span(a, zone, ref)
        if s is None:
            continue
        (x0, y0), (ux, uy), lo, hi = s
        at = lambda t: Point(x0 + ux * t, y0 + uy * t)
        tries = []
        for sg, edge in ((1, hi), (-1, lo)):
            for k in range(400):
                z = at(edge + sg * r * (3.5 + k / 2))
                if not inner.covers(z):
                    break
                n = hits(z)
                tries.append((n, k + (0 if sg > 0 else 8), sg, edge, edge + sg * r * (3.5 + k / 2)))
                if not n:
                    break
        if not tries:                            # vùng sát mép khung: đặt bóng ở chỗ trục còn nằm trong khung
            c = chord(a, inner.bounds)
            if not c:
                continue
            t = max((x - x0) * ux + (y - y0) * uy for x, y in (c[0], c[-1]))
            tries = [(0, 0, 1, hi, t)]
        _, _, sg, edge, t = min(tries)
        end = min(edge - r, t - 4 * r) if sg > 0 else max(edge + r, t + 4 * r)
        z, p, q = at(t), at(t - sg * r), at(end)
        put.append(z)
        out.append(dict(name=a["name"], line=[p.x, p.y, q.x, q.y], at=[[z.x, z.y]], r=r))
    return out


def script(P: list, off: dict, SC: float) -> list:
    """Lệnh AutoCAD: tạo lớp, kiểu nét, khối lưới trục rồi chèn vào từng khung."""
    if not P:
        return []
    L = ['(if (not (tblsearch "LTYPE" "NET-TRUC")) (entmake (list (cons 0 "LTYPE") (cons 100 "AcDbSymbolTableRecord") (cons 100 "AcDbLinetypeTableRecord") (cons 2 "NET-TRUC") (cons 70 0) (cons 3 "Truc ____ _ ____") (cons 72 65) (cons 73 4) (cons 40 12.0) (cons 49 9.0) (cons 74 0) (cons 49 -1.2) (cons 74 0) (cons 49 0.6) (cons 74 0) (cons 49 -1.2) (cons 74 0))))',
         cmd("_.-LAYER", "_M", NAMES, "_C", "7", "", "_LW", "0.18", "", "_M", LAYER, "_C", "252", "", "_LW", "0.18", "", "_L", "NET-TRUC", "", ""), "(setq G0 (entlast))"]
    for a in P:
        x0, y0, x1, y1 = a["line"]
        L.append(cmd("_.LINE", "_non", pt(x0, y0), "_non", pt(x1, y1), ""))
    L.append(cmd("_.-LAYER", "_S", NAMES, ""))
    for a in P:
        for x, y in a["at"]:
            L += [cmd("_.CIRCLE", "_non", pt(x, y), f"{a['r']:g}"), text("TN_TITLE", "_MC", x, y, round(SC * (2.5 if len(a["name"]) < 4 else 1.9), 1), a["name"])]
    L += ["(setq GS (ssadd) e G0) (while (setq e (entnext e)) (ssadd e GS))", cmd("_.-LAYER", "_S", LAYER, ""), f'(command "_.-BLOCK" {lit(BLOCK)} "_non" "0,0" GS "")']
    return L + [cmd("_.-INSERT", BLOCK, "_non", f"{a:g},{b:g}", "1", "1", "0") for a, b in off.values()] + [cmd("_.-LAYER", "_S", "0", "")]


def verify(J, plan: str, F: dict, zone, doc) -> list:
    """So lưới trục trong bản đã ghép với bản kiến trúc gốc: đủ trục, đúng vị trí, đúng tên, đủ khung."""
    short, L = F.get("grid_mode", "day-du") == "gon", F["limits"]   # sổ cũ không ghi kiểu lưới là bộ dựng khi chỉ có lưới đầy đủ
    want = {a["name"]: a for a in axes(J, plan) if (_span(a, zone, F["grid"]) if short else chord(a, L))}
    r = max((a["r"] for a in F.get("axes") or []), default=0)
    edge = [L[0] + 1.5 * r, L[1] + 1.5 * r, L[2] - 1.5 * r, L[3] - 1.5 * r]
    for n in [n for n, a in want.items() if not short and not chord(a, edge)]:   # trục sát mép khung, không đủ chỗ cho bóng trục: chỉ được bỏ khi không đi qua vùng
        (x0, y0), (x1, y1) = want[n]["p"], want[n]["q"]
        k = 1e6 / math.hypot(x1 - x0, y1 - y0)
        if not LineString([(x0 - (x1 - x0) * k, y0 - (y1 - y0) * k), (x0 + (x1 - x0) * k, y0 + (y1 - y0) * k)]).intersects(zone):
            want.pop(n)
    ins = sorted((round(e.dxf.insert.x, 1), round(e.dxf.insert.y, 1)) for e in doc.modelspace().query("INSERT") if e.dxf.name.upper() == BLOCK)
    if not want:
        return [] if not ins else ["có lưới trục nhưng bản kiến trúc không có"]
    if ins != sorted((float(a), float(b)) for a, b in F["off"].values()):
        return [f"lưới trục chèn {len(ins)} lần hoặc sai chỗ, cần đúng {len(F['off'])} khung"]
    bad, B = [], doc.blocks.get(BLOCK)
    G = [((e.dxf.start.x, e.dxf.start.y), (e.dxf.end.x, e.dxf.end.y)) for e in B.query("LINE")]
    T = [(e.dxf.text, geom.anchor(e)) for e in B.query("TEXT")]
    for n, a in want.items():
        c = None if short else chord(a, L)
        least = 2.9 * r if short else .25 * math.dist(c[0], c[-1])
        j = next((k for k, (p, q) in enumerate(G) if _on(a, p) < 1 and _on(a, q) < 1 and math.dist(p, q) > least), None)
        if j is None:
            bad.append(f"trục {n}: thiếu hoặc sai vị trí")
        else:
            G.pop(j)
        z = [p for s, p in T if s == n]
        if not z or any(_on(a, p) > 1.5 for p in z):
            bad.append(f"trục {n}: thiếu tên hoặc tên không nằm trên trục")
        if short and len(z) > 1:
            bad.append(f"trục {n}: lưới rút gọn chỉ có một bóng trục, đang có {len(z)}")
    if G or {s for s, _ in T} - set(want):
        bad.append(f"thừa trục: {len(G)} đường, tên {sorted({s for s, _ in T} - set(want))}")
    off = {x.lower() for x in geom.off_layers(doc)}
    return bad + [f"lớp {x} đang tắt" for x in (LAYER, NAMES) if x.lower() in off]
