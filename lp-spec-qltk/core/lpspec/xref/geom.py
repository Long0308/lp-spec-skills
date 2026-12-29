# -*- coding: utf-8 -*-
"""Hình học nhìn thấy được của bản vẽ: đi vào trong khối, bỏ nét ẩn, đổi mọi đường cong thành dãy điểm."""
from __future__ import annotations

import logging

import numpy as np

logging.getLogger("ezdxf").setLevel(logging.CRITICAL)
import ezdxf  # noqa: E402
from ezdxf import bbox, path as ep  # noqa: E402

FLAT = ("HATCH", "ATTDEF", "POINT", "WIPEOUT", "IMAGE", "VIEWPORT", "TEXT", "MTEXT", "ATTRIB")


def read(path):
    return ezdxf.readfile(path)


def off_layers(d) -> set:
    return {x.dxf.name for x in d.layers if x.is_off() or x.is_frozen()}


def is_xref(d, name: str) -> bool:
    return name in d.blocks and bool(d.blocks.get(name).block.is_xref)


def visible(d, ents, lay=None, skip=()):
    """(đối tượng, lớp thật) của mọi nét nhìn thấy được. Nét ở lớp 0 trong khối nhận lớp của khối."""
    for e in ents:
        if e.dxf.get("invisible", 0):
            continue
        la = e.dxf.layer if e.dxf.layer != "0" or lay is None else lay
        t = e.dxftype()
        if t in skip:
            continue
        if t == "INSERT":
            for a in e.attribs:
                if not a.dxf.get("invisible", 0):
                    yield a, la
        if t in ("INSERT", "DIMENSION", "MULTILEADER"):
            try:
                sub = list(e.virtual_entities())
            except Exception:
                sub = []
            yield from visible(d, sub, la, skip)
        else:
            yield e, la


def points(e, tol: float = 5.0):
    """Mảng điểm n x 2 của một đường, None nếu không phải đường."""
    t = e.dxftype()
    if t in FLAT:
        return None
    try:
        v = np.array([(p[0], p[1]) for p in e.vertices]) if t == "LEADER" else np.array([(p.x, p.y) for p in ep.make_path(e).flattening(tol)])
    except Exception:
        return None
    return v if len(v) > 1 else None


def box(e, cache=None):
    """[x0, y0, x1, y1] hoặc None."""
    try:
        q = bbox.extents([e], fast=True, cache=cache)
        if q.has_data:
            return [q.extmin.x, q.extmin.y, q.extmax.x, q.extmax.y]
    except Exception:
        pass
    p = e.dxf.get("insert") if e.dxf.is_supported("insert") else None
    return [p.x, p.y, p.x, p.y] if p is not None else None


def text_of(e) -> str:
    t = e.dxftype()
    if t in ("TEXT", "ATTRIB", "ATTDEF"):
        return e.dxf.text
    if t == "MTEXT":
        return e.plain_text()
    if t == "INSERT":
        return "|".join(a.dxf.text for a in e.attribs)
    if t == "MULTILEADER":
        try:
            return e.get_mtext_content()
        except Exception:
            return ""
    return ""


def anchor(e) -> tuple:
    """Điểm đặt chữ. Chữ canh giữa / canh phải lấy điểm canh, vì điểm chèn do AutoCAD tính lại theo phông."""
    x = e.dxf
    if e.dxftype() != "MTEXT" and (x.get("halign", 0) or x.get("valign", 0)) and x.hasattr("align_point"):
        return x.align_point.x, x.align_point.y
    return x.insert.x, x.insert.y


def inside(g, Z) -> float:
    """Chiều dài phần đường `g` nằm trong Z, cộng từng đoạn. `g.intersection(Z).length` đếm thiếu khi đường tự chồng (ống mềm)."""
    import shapely
    if Z.covers(g):
        return g.length
    p = np.asarray(g.coords)[:, :2]
    return float(shapely.length(shapely.intersection(shapely.linestrings(np.stack([p[:-1], p[1:]], 1)), Z)).sum())


def cut(v, Z) -> list:
    """Cắt đường theo vùng, giữ thứ tự đỉnh: [[(x, y), ...], ...]. Chỉ đứt ở chỗ ra khỏi vùng, không đứt ở chỗ đường tự cắt chính nó."""
    from shapely.geometry import LineString
    from shapely.prepared import prep
    pZ, out = prep(Z), []
    for a, b in zip(v[:-1], v[1:]):
        a, b = tuple(a[:2]), tuple(b[:2])
        if a == b:
            continue
        s = LineString([a, b])
        if pZ.covers(s):
            P = [(a, b)]
        else:
            g = s.intersection(Z)
            P = [tuple(c.coords) for c in getattr(g, "geoms", [g]) if c.geom_type == "LineString" and c.length > 1e-6]
            P = [q if np.hypot(q[0][0] - a[0], q[0][1] - a[1]) <= np.hypot(q[-1][0] - a[0], q[-1][1] - a[1]) else q[::-1] for q in P]
            P.sort(key=lambda q: np.hypot(q[0][0] - a[0], q[0][1] - a[1]))
        for q in P:
            if out and np.hypot(out[-1][-1][0] - q[0][0], out[-1][-1][1] - q[0][1]) < 1e-6:
                out[-1].append(q[-1])
            else:
                out.append([q[0], q[-1]])
    return out


def clipped(v, Q, pQ) -> float:
    """Chiều dài đường nằm trong Q, cộng từng đoạn (đường tự chồng lên chính nó vẫn đếm đủ)."""
    from shapely.geometry import LineString
    g = LineString(v)
    if not pQ.intersects(g):
        return 0.0
    if pQ.contains(g):
        return float(np.hypot(*np.diff(v, axis=0).T).sum())
    return sum(Q.intersection(LineString(s)).length for s in zip(v[:-1], v[1:]) if not np.array_equal(*s))


def leader_style(d, e) -> str:
    """Tên kiểu chữ của nhãn MULTILEADER: thực thể này giữ kiểu chữ bằng handle, không bằng tên như TEXT, MTEXT."""
    m = getattr(e.context, "mtext", None)
    h = (m.style_handle if m is not None else None) or e.dxf.get("text_style_handle")
    return next((s.dxf.name for s in d.styles if s.dxf.handle == h), "Standard")


def font(d, name: str) -> tuple:
    """(phông, hệ số rộng) của kiểu chữ; phông TrueType ghi trong dữ liệu mở rộng cũng đọc được."""
    s = d.styles.get(name) if name in d.styles else None
    if s is None:
        return "?", 0
    f = s.dxf.font.lower()
    if s.has_xdata("ACAD") and "arial" in str(s.get_xdata("ACAD")).lower():
        f = "arial"
    return "arial" if "arial" in f else f.replace(".shx", ""), round(s.dxf.width, 2)


def pattern(d, name: str):
    if name.upper() in ("BYLAYER", "BYBLOCK", "CONTINUOUS"):
        return name.upper()
    return [round(t.value, 2) for t in d.linetypes.get(name).pattern_tags.tags if t.code == 49] if name in d.linetypes else "?" + name


def segments(d) -> tuple:
    """Mọi đoạn thẳng nhìn thấy trong Model: mảng n x 4 và lớp của từng đoạn."""
    S, N = [], []
    for e, la in visible(d, d.modelspace()):
        v = points(e, 20)
        if v is not None:
            q = np.hstack([v[:-1], v[1:]])
            S.append(q)
            N += [la] * len(q)
    return (np.vstack(S) if S else np.zeros((0, 4))), np.array(N)


def rings(z) -> list:
    """Đường bao ngoài của từng mảnh trong vùng (vùng có thể gồm nhiều mảnh rời)."""
    return [np.array(p.exterior.coords) for p in getattr(z, "geoms", [z])]
