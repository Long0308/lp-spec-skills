# -*- coding: utf-8 -*-
"""ĐẾM KÝ HIỆU THEO HÌNH (KL-09): thiết bị vệ sinh vẽ bằng hình, van và phụ kiện trên ống không ghi mã.

Dùng chung lõi nhận diện hình của electrical.py (read_strokes, clusters, sample, shape_gap, _shape_groups, read_legend, _templates, _best),
không viết lõi thứ hai. Mỗi "họ" ký hiệu khai trong `quantity.symbols.families` của profile: lớp vẽ, cỡ thật (mm), có phải nằm trên ống không.

  1. Nét trên lớp của họ, bỏ nét to hơn cỡ ký hiệu lớn nhất (khung, tường, đường dài: hộp của chúng trùm cả trang nên gom cụm sẽ dính hết).
  2. Gom nét chạm nhau thành cụm (electrical.clusters); giữ cụm có cỡ trong [min_mm, max_mm] theo tỉ lệ tờ.
     Cụm có chữ ngắn nằm bên trong là bóng trục, thẻ, nhãn: bỏ. Họ đòi "closed" thì cụm phải có một đường khép kín bao gần hết cụm.
  3. Gom cụm cùng hình thành nhóm (electrical._shape_groups, mọi góc xoay và lật), rồi gộp nhóm sát nhau (merge_gap, merge_size): một
     lavabo có vòi và không vòi là một nhóm. Nhóm ít hơn min_repeat cái không phải ký hiệu lặp, không đếm (ghi số cụm đơn lẻ).
  4. Tên: so hình đại diện của nhóm với bảng ký hiệu của bộ môn (electrical.read_legend trên tờ legend_ghi_chu cùng nhóm tờ). Không khớp
     dòng nào thì ghi "chưa có tên" kèm số nhóm và cỡ thật; KHÔNG tự đặt tên thiết bị.
  5. Họ `on_pipe`: chỉ tính cụm có tâm nằm trên một đoạn ống đã đo (van vẽ chèn trên tuyến).

Kết quả là mục đếm cùng cấu trúc với counts.of_sheet: {"name", "sheet", "pts": [[x, y, "", 1]]}, thêm khoá "hinh" để truy nguồn (lớp, cỡ,
mực, số nét, bao nhiêu cái trên ống, khoảng cách hình tới dòng bảng ký hiệu). Mục chưa có tên có sheet rỗng: chỉ hiện trên trang, không vào BOQ.

Đo 24/12/2026 (hồ sơ mẫu P-105, P-106 và tờ thoát nước thật tầng nhà hàng): xem references/khoi-luong-phu-kien.md mục KL-09.
"""
from __future__ import annotations

import math
import re
from collections import Counter

from . import config
from . import electrical as el

UNNAMED = "chưa có tên"
LEGEND_KIND = "legend_ghi_chu"

DEFAULTS = {
    "_ghi_chu": "Đếm ký hiệu theo hình (symbols.py). Ngưỡng hình học đo trên hồ sơ mẫu và một tờ thoát nước thật 24/12/2026: cluster_pt như electrical; "
                "merge_gap 0,10 và merge_size 1,15 gộp 5 nhóm lavabo (gap 0,046–0,095, cỡ lệch ≤ 8 %) mà vẫn tách WC (gap ≥ 0,102, cỡ lệch 26 %) và tiểu nam. "
                "Họ nào chưa chứng minh được độ đúng trên bản vẽ thật thì `on: false`.",
    "cluster_pt": 0.8,                  # pt — nét có hộp chạm nhau (nới từng này) là một cụm, như electrical.cluster_pt
    "text_in_pt": 1.0,                  # pt — chữ có tâm nằm trong hộp cụm (nới từng này) thì cụm là bóng trục, thẻ, không phải thiết bị
    "text_max_chars": 6,
    "closed_share": 0.5,                # đường khép kín phải bao ít nhất từng này bề rộng và bề cao của cụm
    "shape_same": 0.05,                 # electrical.shape_same: cùng nhóm khi khoảng cách hình dưới mức này
    "merge_gap": 0.10,                  # gộp hai nhóm khi khoảng cách hình đại diện dưới mức này ...
    "merge_size": 1.15,                 # ... và cỡ lệch không quá từng này lần
    "on_pipe_pt": 1.5,                  # pt — tâm cụm cách đoạn ống không quá mức này (cộng 0,3 nửa cỡ) là nằm trên ống
    "end_reach_pt": 15.0,               # pt — đầu ống cách hộp cụm không quá mức này là ống nối vào thiết bị (chỉ để truy nguồn)
    "shape_ok": 0.06,                   # electrical.shape_ok: khớp dòng bảng ký hiệu
    "radial_max": 0.09,                 # electrical.radial_max
    "families": [
        # closed: false vì thiết bị vệ sinh xuất từ Revit vẽ bằng nhiều cung rời, không có đường khép kín (đo 24/12: bật closed thì mất 6/6 bồn cầu, 2/2 tiểu nam)
        {"name": "Thiết bị vệ sinh", "on": True, "groups": ["Cấp thoát nước"], "layer_rx": "^(KT-Others|)$", "min_mm": 250, "max_mm": 1500,
         "min_repeat": 2, "closed": False, "fill": False, "on_pipe": False, "sheet": "PLUMBING FIXTURES", "sheet_unnamed": ""},
        {"name": "Van, phụ kiện trên ống không ghi mã", "on": False, "groups": ["Cấp thoát nước", "Chữa cháy"], "layer_rx": "FITT?I?N?G|FITNG|VALVE|(^|[-_ ])VAN([-_ ]|$)|COUPLING",
         "min_mm": 100, "max_mm": 1000, "min_repeat": 2, "closed": False, "fill": True, "on_pipe": True, "sheet": "PIPE ACCESSORY", "sheet_unnamed": ""},
    ],
}


def settings(prof: dict | None = None) -> dict:
    """Ngưỡng và họ ký hiệu đang dùng = DEFAULTS + khoá `quantity.symbols` của profile (trộn sâu; `families` thay cả danh sách)."""
    prof = config.tokens() if prof is None else prof
    return config._merge(DEFAULTS, (prof.get("quantity") or {}).get("symbols") or {})


def families_for(cfg: dict, group: str) -> list:
    """Các họ đang bật cho nhóm tờ `group` (Cấp thoát nước, Chữa cháy, …)."""
    return [f for f in cfg.get("families") or [] if f.get("on") and group in (f.get("groups") or [])]


# ------------------------------------------------------------------ bảng ký hiệu

def legend_pair(pairs: list, group: str) -> tuple:
    """(cặp tờ, bộ) của tờ bảng ký hiệu cùng bộ môn; ưu tiên bộ mới. Không có thì (None, '')."""
    for p in pairs:
        if p.get("kind") == LEGEND_KIND and p.get("group") == group:
            for side in ("new", "old"):
                if p.get(side) and not p[side].get("plot_error"):
                    return p, side
    return None, ""


def legend_rows(job_dir, pairs: list, meta: dict, group: str, ecfg: dict) -> dict:
    """Dòng bảng ký hiệu của bộ môn, đọc bằng electrical.read_legend trên tờ legend_ghi_chu cùng nhóm tờ.
    Trả {"sheet", "side", "rows", "error"}: không có tờ thì rows rỗng; bảng không có cột SYMBOL/DESCRIPTION/S/N (legend_heads) thì rows rỗng, ghi rõ."""
    import pymupdf

    from pathlib import Path

    from . import extract
    p, side = legend_pair(pairs, group)
    if not p:
        return {"sheet": "", "side": "", "rows": [], "error": f"nhóm {group} không có tờ {LEGEND_KIND}"}
    row = p[side]
    pdf = Path(meta[side]) / row["rel"]
    try:
        items = extract.read_pdf(pdf, sha=row["sha256"])["pages"][0]["items"]
        with pymupdf.open(pdf) as doc:
            page = doc[0]
            if page.rotation:
                page.remove_rotation()
            rows = el.read_legend(page, items, ecfg)
    except Exception as exc:                                        # tờ ký hiệu hỏng không được làm hỏng cả bước khối lượng; lỗi ghi ra quantity.json
        return {"sheet": p["key"], "side": side, "rows": [], "error": f"{type(exc).__name__}: {exc}"}
    err = "" if rows else f"tờ {p['key']} không có bảng với cột {' / '.join(ecfg.get('legend_heads') or [])}: không đọc được dòng nào"
    return {"sheet": p["key"], "side": side, "rows": rows, "error": err}


# ------------------------------------------------------------------ cụm và nhóm hình

def _closed(polys: list, box: tuple, share: float) -> bool:
    w, h = box[2] - box[0], box[3] - box[1]
    for q in polys:
        if len(q) >= 4 and math.hypot(q[0][0] - q[-1][0], q[0][1] - q[-1][1]) < 0.3:
            b = el.box_of(q)
            if b[2] - b[0] >= share * w and b[3] - b[1] >= share * h:
                return True
    return False


def clusters_of(strokes: list, texts: list, fam: dict, cfg: dict, min_pt: float, max_pt: float) -> tuple[list, Counter]:
    """Cụm ký hiệu ứng viên của một họ -> ([{box, layer, polys, ink, inner, n, closed}], số cụm bị loại theo lý do).
    `texts` = [(chữ, x, y)] chữ ngắn trên tờ. Nét đưa vào đã bỏ nét to hơn `max_pt`."""
    if not fam.get("fill", True):
        strokes = [s for s in strokes if not s["fill"]]
    out, dropped = [], Counter()
    for c in el.clusters(strokes, cfg["cluster_pt"]):
        polys = [strokes[j]["pts"] for j in c]
        b = el.box_of([p for q in polys for p in q])
        size = max(b[2] - b[0], b[3] - b[1])
        if size < min_pt or size > max_pt:
            dropped["ngoài cỡ"] += 1
            continue
        g = el.grow(b, cfg["text_in_pt"])
        inner = [t for t, x, y in texts if el.inside((x, y), g)]
        if inner:
            dropped["có chữ bên trong"] += 1
            continue
        closed = _closed(polys, b, cfg["closed_share"])
        if fam.get("closed") and not closed:
            dropped["không có đường khép kín"] += 1
            continue
        out.append({"box": b, "layer": strokes[c[0]]["layer"], "polys": polys, "ink": sum(el.length(q) for q in polys), "inner": [], "n": len(c), "closed": closed})
    return out, dropped


def merge_groups(groups: list, cfg: dict) -> list:
    """Gộp nhóm cùng lớp, cỡ lệch không quá merge_size lần, khoảng cách hình đại diện dưới merge_gap (lavabo có vòi và không vòi)."""
    out = []
    for g in sorted(groups, key=lambda g: (-len(g["items"]), -g["size"])):
        for h in out:
            ratio = max(g["size"], h["size"]) / max(min(g["size"], h["size"]), 1e-9)
            if h["layer"] == g["layer"] and ratio <= cfg["merge_size"] and el.shape_gap(g["q"], h["q"]) < cfg["merge_gap"]:
                h["items"] += g["items"]
                h["merged"] += 1
                break
        else:
            out.append({**g, "items": list(g["items"]), "merged": 0})
    return out


def _pipe_relation(devices: list, lines: list, cfg: dict) -> list:
    """[(trên ống?, sát đầu ống?)] của từng cụm so với các đoạn ống đã đo (điểm PDF)."""
    import numpy as np
    if not devices or not lines:
        return [(False, False)] * len(devices)
    L = np.asarray(lines, dtype=float)
    A, D = L[:, :2], L[:, 2:] - L[:, :2]
    dd = np.maximum((D ** 2).sum(1), 1e-9)
    E = np.concatenate([L[:, :2], L[:, 2:]])
    out = []
    for d in devices:
        b = d["box"]
        c = np.asarray(((b[0] + b[2]) / 2, (b[1] + b[3]) / 2))
        half = max(b[2] - b[0], b[3] - b[1]) / 2
        t = np.clip(((c - A) * D).sum(1) / dd, 0, 1)
        dist = float(np.sqrt(((A + D * t[:, None] - c) ** 2).sum(1).min()))
        de = float(np.sqrt(((E - c) ** 2).sum(1).min()))
        out.append((dist <= cfg["on_pipe_pt"] + 0.3 * half, de <= half + cfg["end_reach_pt"]))
    return out


def name_of(group: dict, templates: list, rows: dict, cfg: dict) -> tuple[str, float | None]:
    """(tên theo bảng ký hiệu, khoảng cách hình) của nhóm; không khớp dòng nào thì ('', khoảng cách gần nhất hoặc None)."""
    if not templates:
        return "", None
    m = el._best(group["items"][0]["polys"], templates, {"radial_max": cfg["radial_max"]})
    if not m:
        return "", None
    gap, _k, rid = m[0]
    if gap <= cfg["shape_ok"]:
        r = rows[rid]
        return r.get("vi") or r.get("en") or "", gap
    return "", gap


def groups_of(strokes: list, texts: list, lines: list, fam: dict, cfg: dict, mm_pt: float) -> tuple[list, Counter]:
    """Nhóm hình của một họ trên một tờ. mm_pt = mm thật của một điểm PDF. Trả (nhóm đã lọc theo min_repeat và on_pipe, số cụm bị loại)."""
    min_pt, max_pt = fam["min_mm"] / mm_pt, fam["max_mm"] / mm_pt
    rx = re.compile(fam["layer_rx"], re.I)
    mine = [s for s in strokes if rx.search(s["layer"]) and max(s["box"][2] - s["box"][0], s["box"][3] - s["box"][1]) <= max_pt]
    devices, dropped = clusters_of(mine, texts, fam, cfg, min_pt, max_pt)
    rel = _pipe_relation(devices, lines, cfg)
    for d, (on, near) in zip(devices, rel):
        d["on_pipe"], d["near_end"] = on, near
    groups = merge_groups(el._shape_groups(devices, {"shape_same": cfg["shape_same"]}), cfg)
    kept = []
    for g in groups:
        items = [d for d in g["items"] if d["on_pipe"]] if fam.get("on_pipe") else g["items"]
        if fam.get("on_pipe"):
            dropped["rời ống"] += len(g["items"]) - len(items)
        if len(items) < fam["min_repeat"]:
            dropped["nhóm ít hơn min_repeat"] += len(items)
            continue
        kept.append({**g, "items": items})
    return sorted(kept, key=lambda g: (-g["size"], -len(g["items"]))), dropped


def of_sheet(pdf, items: list, group: str, scale: int, limit_x: float, lines: list, cfg: dict | None = None, legend: dict | None = None, ecfg: dict | None = None) -> list:
    """Mục đếm theo hình của một tờ, cùng cấu trúc counts.of_sheet. `items` = chữ của tờ (extract), `lines` = [(x0, y0, x1, y1)] đoạn ống đã đo,
    `scale` = mẫu số tỉ lệ đã kiểm, `legend` = legend_rows(...) của bộ môn (có thể None). Tờ không có tỉ lệ thì không đếm được: trả []."""
    import pymupdf

    from .engines import PT_MM
    cfg = cfg or settings()
    fams = families_for(cfg, group)
    if not fams or not scale:
        return []
    mm_pt = PT_MM * scale
    rxs = [re.compile(f["layer_rx"], re.I) for f in fams]
    max_pt = max(f["max_mm"] for f in fams) / mm_pt
    with pymupdf.open(pdf) as doc:
        page = doc[0]
        if page.rotation:
            page.remove_rotation()                                  # cùng hệ toạ độ với chữ (extract) và tuyến đã đo
        strokes = [s for s in el.read_strokes(page, lambda la: any(rx.search(la) for rx in rxs))
                   if s["box"][2] < limit_x and max(s["box"][2] - s["box"][0], s["box"][3] - s["box"][1]) <= max_pt]
    texts = [(t, (i[1] + i[3]) / 2, (i[2] + i[4]) / 2) for i in items for t in [" ".join(str(i[0]).split())] if t and len(t) <= cfg["text_max_chars"] and i[3] < limit_x]
    rows = {r["id"]: r for r in (legend or {}).get("rows") or []}
    templates = el._templates(list(rows.values())) if rows else []
    out = []
    for fam in fams:
        groups, dropped = groups_of(strokes, texts, lines, fam, cfg, mm_pt)
        for k, g in enumerate(groups, 1):
            name, gap = name_of(g, templates, rows, cfg)
            size_mm = int(round(g["size"] * mm_pt / 50.0) * 50)
            label = name or f"{UNNAMED} · nhóm H{k} (≈{size_mm} mm)"
            pts = sorted([round((d["box"][0] + d["box"][2]) / 2, 1), round((d["box"][1] + d["box"][3]) / 2, 1), "", 1] for d in g["items"])
            out.append({"name": f"{fam['name']} · {label}", "sheet": fam["sheet"] if name else fam.get("sheet_unnamed", ""), "pts": pts,
                        "hinh": {"family": fam["name"], "layer": g["layer"], "size_pt": round(g["size"], 1), "size_mm": size_mm, "ink_pt": round(g["ink"], 1),
                                 "n_strokes": g["items"][0]["n"], "merged": g["merged"], "on_pipe": sum(d["on_pipe"] for d in g["items"]),
                                 "near_end": sum(d["near_end"] for d in g["items"]), "legend_gap": None if gap is None else round(gap, 4),
                                 "legend_sheet": (legend or {}).get("sheet", ""), "dropped": dict(dropped)}})
    return out
