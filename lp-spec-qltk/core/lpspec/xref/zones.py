# -*- coding: utf-8 -*-
"""Vùng cắt (ranh giới căn hộ, hành lang) theo toạ độ mặt bằng kiến trúc, đơn vị mm.

Bốn cách khai trong hồ sơ, mục "zones":
  {"poly": [[x, y], ...]}                                       đa giác ghi sẵn
  {"rects": [[x0, y0, x1, y1], ...], "polys": [...], "shafts": {...}, "close": 350}
                                                                ghép nhiều hình; "shafts" tự tìm trục kỹ thuật (ô chữ nhật gạch chéo) sát vùng;
                                                                "apart": true giữ cả các mảnh rời (trục kỹ thuật đứng tách khỏi hành lang)
  {"dwg": "đường dẫn", "layer": "RANH-CAT", "at": [x, y]}       đường khép kín người dùng vẽ trên một lớp; "at" là điểm nằm trong đường cần lấy
  {"clip": {"source": khoá nguồn, "insert": [x, y]}}            khung XCLIP của tư vấn trên xref mặt bằng (bản điển hình từng căn)
"""
from __future__ import annotations

import hashlib
import json
import re
import shutil

import numpy as np
from shapely.geometry import Point, Polygon, box
from shapely.ops import unary_union

from . import cad, geom
from .project import Project, ProfileError


def plan_segments(J: Project, plan: str) -> tuple:
    """Đoạn thẳng nhìn thấy của mặt bằng kiến trúc, cất kho theo mã băm."""
    key = "=" + plan
    c = J.catalogs([key])[key]
    f = J.stem(key).with_suffix(".npz")
    if f.is_file():
        z = np.load(f)
        if str(z["sha"]) == c["sha"]:
            return z["seg"], z["lay"]
    seg, lay = geom.segments(geom.read(J.stem(key).with_suffix(".dxf")))
    np.savez_compressed(f, seg=seg, lay=lay, sha=c["sha"])
    return seg, lay


def shafts(J: Project, plan: str, near, spec: dict) -> list:
    """Trục kỹ thuật: hai đường chéo cùng khung bao, trong `box`, kích thước `size`, cách vùng dưới `near` mm."""
    seg, _ = plan_segments(J, plan)
    b = np.stack([np.minimum(seg[:, 0], seg[:, 2]), np.minimum(seg[:, 1], seg[:, 3]), np.maximum(seg[:, 0], seg[:, 2]), np.maximum(seg[:, 1], seg[:, 3])], 1)
    w, h, (lo, hi), (x0, y0, x1, y1) = b[:, 2] - b[:, 0], b[:, 3] - b[:, 1], spec.get("size", [280, 3200]), spec.get("box", [-1e9, -1e9, 1e9, 1e9])
    m = (w > lo) & (h > lo) & (w < hi) & (h < hi) & (b[:, 0] > x0) & (b[:, 2] < x1) & (b[:, 1] > y0) & (b[:, 3] < y1)
    up = (seg[:, 2] - seg[:, 0]) * (seg[:, 3] - seg[:, 1]) > 0
    A, B, R = b[m & up], b[m & ~up], []
    for a in A:
        if len(B) and np.abs(B - a).max(1).min() < 3:
            q = box(*a)
            if q.distance(near) < spec.get("near", 700):
                R.append(q)
    return list({tuple(np.round(r.bounds, -1)): r for r in R}.values())


def clips(J: Project, source: str) -> list:
    """Khung XCLIP trên các xref trong một nguồn: [{"name", "insert", "poly"}], đa giác đã đổi về toạ độ mặt bằng."""
    c = J.catalogs([source])[source]
    f = J.stem(source).with_suffix(".clip.json")
    if f.is_file():
        d = json.loads(f.read_text(encoding="utf-8"))
        if d["sha"] == c["sha"]:
            return d["clips"]
    tmp = J.work / "tam" / f"clip_{source}.dwg"
    shutil.copyfile(J.stem(source).with_suffix(".dwg"), tmp)
    L = ['(setq s (ssget "_X" (list (cons 0 "INSERT") (cons 410 "Model"))) i 0)',
         '(if s (repeat (sslength s) (setq e (ssname s i) i (1+ i) d (entget e) x (cdr (assoc 360 d))) (if x (progn (setq f (dictsearch x "ACAD_FILTER")) (if f (setq f (dictsearch (cdr (assoc -1 f)) "SPATIAL")))'
         ' (if f (progn (princ (strcat "\\nCL " (cdr (assoc 5 d)) " |")) (foreach g f (if (member (car g) (list 10 40)) (progn (princ " ") (princ (car g)) (princ "=") (if (listp (cdr g)) (princ (strcat (rtos (cadr g) 2 4) "," (rtos (caddr g) 2 4))) (princ (rtos (cdr g) 2 6)))))))))))))']
    r = cad.run(tmp, L, tmp.stem, 120).need()
    E, out = {e["h"]: e for e in c["e"]}, []
    for h, s in r.find(r"^CL (\w+) \|(.*)$"):
        p = [tuple(map(float, m)) for m in re.findall(r"10=(-?[\d.]+),(-?[\d.]+)", s)]
        m = [float(x) for x in re.findall(r"40=(-?[\d.eE+-]+)", s)][-24:]
        if h not in E or not E[h].get("x") or len(m) < 24:
            continue
        dx, dy = m[3], m[7]                      # ma trận đảo của phép chèn: đưa khung về toạ độ mặt bằng
        q = [(a + dx, b + dy) for a, b in p]
        if len(q) == 2:
            (a, b), (e, g) = q
            q = [(a, b), (e, b), (e, g), (a, g)]
        out.append(dict(name=E[h]["n"], insert=[round(v, 4) for v in E[h]["i"]], poly=[[round(a, 2), round(b, 2)] for a, b in q]))
    f.write_text(json.dumps(dict(sha=c["sha"], clips=out), ensure_ascii=False), encoding="utf-8")
    return out


def closed_lines(J: Project, rel: str, layer: str) -> list:
    """Đường khép kín trên một lớp của tệp DWG do người dùng vẽ ranh."""
    from . import catalog
    key = "ranh-" + hashlib.md5(rel.encode()).hexdigest()[:8]
    c = catalog.ensure([(key, J.file(rel), J.work / "nguon", [])])[key]
    R = []
    for e in c["e"]:
        v = e.get("f") or e.get("v")
        if e["l"].lower() == layer.lower() and v and len(v) > 2 and (e.get("closed") or np.hypot(v[0][0] - v[-1][0], v[0][1] - v[-1][1]) < 1):
            R.append(Polygon(v))
    return R


def resolve(J: Project, name: str, plan: str):
    """Đa giác (hoặc nhiều đa giác rời) của vùng `name` trên mặt bằng `plan`."""
    z = J.P.get("zones", {}).get(name)
    if z is None:
        raise ProfileError(f"Chưa khai vùng '{name}'")
    k = (name, plan)
    if k in resolve.cache and resolve.cache[k][0] is J:
        return resolve.cache[k][1]
    if "poly" in z:
        p = Polygon(z["poly"])
    elif "dwg" in z:
        got = closed_lines(J, z["dwg"], z["layer"])
        got = [g for g in got if g.contains(Point(z["at"]))] if "at" in z else got
        if len(got) != 1:
            raise ProfileError(f"Vùng '{name}': lớp {z['layer']} có {len(got)} đường khép kín phù hợp, cần đúng 1 (dùng 'at' để chỉ điểm bên trong)")
        p = got[0]
    elif "clip" in z:
        w = z["clip"]
        got = [c for c in clips(J, w["source"]) if max(abs(a - b) for a, b in zip(c["insert"], w["insert"])) < 1]
        if len(got) != 1:
            raise ProfileError(f"Vùng '{name}': có {len(got)} khung XCLIP tại {w['insert']}")
        p = Polygon(got[0]["poly"])
    else:
        core = unary_union([box(*r) for r in z.get("rects", [])] + [Polygon(q) for q in z.get("polys", [])])
        parts = [core]
        if "shafts" in z:
            parts += [s.buffer(z["shafts"].get("grow", 180), join_style=2) for s in shafts(J, plan, core, z["shafts"])]
        c = z.get("close", 350)
        u = unary_union(parts).buffer(c, join_style=2).buffer(-c, join_style=2)
        u = list(getattr(u, "geoms", [u]))
        p = unary_union([Polygon(g.exterior).simplify(1) for g in (u if z.get("apart") else [max(u, key=lambda g: g.area)])])
    if not p.is_valid or p.area < 1e5:
        raise ProfileError(f"Vùng '{name}' không hợp lệ (tự cắt hoặc quá nhỏ)")
    resolve.cache[k] = (J, p)
    return p


resolve.cache = {}
