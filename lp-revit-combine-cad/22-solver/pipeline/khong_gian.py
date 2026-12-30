# -*- coding: utf-8 -*-
"""Không gian của căn về một khuôn: [{loai, id, ten, day, dinh, p}] trong hệ trục cục bộ. Nhận khuôn đó, hoặc thẳng kết quả cad_reader.space_map."""
import math


def ve_cuc_bo(khung):
    """khung = {origin_mm: [x, y], angle_deg}: toạ độ Revit → cục bộ (u, v)."""
    if not khung:
        return lambda p: (float(p[0]), float(p[1]))
    ox, oy = khung["origin_mm"]
    a = math.radians(khung.get("angle_deg", 0))
    c, s = math.cos(a), math.sin(a)
    return lambda p: ((p[0] - ox) * c + (p[1] - oy) * s, -(p[0] - ox) * s + (p[1] - oy) * c)


def doc(d, khung=None):
    if isinstance(d, list):
        return d
    nut = d.get("nodes") or d.get("nut")
    if nut is None:
        raise ValueError("không gian phải là danh sách khối, hoặc kết quả cad_reader.space_map có nodes")
    f, ra = ve_cuc_bo(khung), []
    for n in nut:
        k = n.get("type")
        if k not in ("tuong", "cot", "san", "dam", "tran"):
            continue
        h = n.get("hinh") or []
        cac = h if h and isinstance(h[0][0], (list, tuple)) else [h]      # sàn, dầm, trần có nhiều vòng: lấy vòng ngoài lớn nhất
        cac = [v for v in cac if len(v) >= 3]
        if not cac:
            continue
        dt = lambda v: abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(v, v[1:] + v[:1])))
        day, dinh = (n.get("mat_duoi_z"), n.get("mat_tren_z")) if k in ("san", "dam", "tran") else (n.get("day_z"), n.get("dinh_z"))
        if day is None and dinh is None:
            continue
        ra.append({"loai": k, "id": n.get("id"), "ten": n.get("kieu") or k, "day": float(day if day is not None else dinh), "dinh": float(dinh if dinh is not None else day), "p": [list(f(p)) for p in max(cac, key=dt)]})
    return ra
