# -*- coding: utf-8 -*-
"""ĐẾM SỐ LƯỢNG trên mặt bằng, có vị trí từng cái để bấm kiểm: đầu phun chữa cháy (theo hình) và thiết bị có mã (equipment.read_sheet).

  Đầu phun: vòng tròn nhỏ cùng lớp, cùng đường kính, từ một nửa số vòng trở lên có tâm nằm trên ống chữa cháy đã đo. Không dựa vào tên lớp của ký hiệu.
            Có tô bên trong thì là "tô đặc", không thì "rỗng"; hai kiểu nghĩa là gì phải đọc bảng ký hiệu của hồ sơ, lõi không đoán.
  Thiết bị: mã (FCU-…, EAF-…) đọc trên tờ. Một mã đọc nhiều lần, trên một tờ hay nhiều tờ của cùng bộ, tính một;
            mã chỉ được nhắc trong câu ghi chú thì không tính.
  Theo nhãn: van gió, tủ chữa cháy, ống đứng… là chữ đứng riêng khớp `count_labels` của profile, mỗi nhãn một cái. Mã gộp `1A,1B`, `01/02/03` tính đủ số máy.
"""
from __future__ import annotations

import math
import re
from collections import Counter, defaultdict

HEAD_PT = (2.5, 14.0)                # đường kính vòng, điểm PDF ở khổ A1
HEAD_MIN = 4                         # ít hơn từng này vòng cùng cỡ trên ống thì không phải đầu phun
HEAD_MAX_ON = 1.5                    # tâm vòng cách trục ống tối đa
_SHEET_OF = {"Tủ điện": "ELECTRICAL EQUIPMENT", "ELV / điều khiển": "ELECTRICAL EQUIPMENT"}      # tên sheet của BoqMenuCatalog.cs; còn lại là thiết bị cơ
MENU = {"AIR TERMINAL": 0, "DUCT ACCESSORY": 5, "PIPE ACCESSORY": 11, "ELECTRICAL EQUIPMENT": 6, "MECHANICAL EQUIPMENT": 8, "PLUMBING FIXTURES": 12, "SPRINKLERS": 13}
_CIRCUIT = re.compile(r"/[A-Z]+[\d.,]*$")        # DB-H-23/P7 là lộ P7 của tủ DB-H-23, không phải tủ khác


def circles(drawings, turn=None) -> tuple[list, list]:
    """([(x, y, đường kính, lớp)], [(x, y, cạnh lớn, lớp) của mảng tô nhỏ]) trên trang. Vòng: đa giác khép từ 4 cung Bezier, hoặc từ 12 cạnh trở lên cách đều tâm."""
    rings, fills = [], []
    for d in drawings:
        x0, y0, x1, y1 = d["rect"]
        w, h = x1 - x0, y1 - y0
        if max(w, h) > HEAD_PT[1]:
            continue
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        if turn:
            p = turn(cx, cy)
            cx, cy = p[0], p[1]
        if d["type"] != "s" and min(d.get("fill") or (0,)) < 0.98:                   # nền trắng che nét không phải tô đặc
            fills.append((cx, cy, max(w, h), d.get("layer") or ""))
        items = d["items"]
        if min(w, h) < HEAD_PT[0] or abs(w - h) > 0.06 * max(w, h):
            continue
        kinds = {i[0] for i in items}
        if kinds == {"c"} and len(items) >= 4:
            round_ = True
        elif kinds == {"l"} and len(items) >= 12:
            mx, my = (x0 + x1) / 2, (y0 + y1) / 2
            round_ = all(abs(math.hypot(i[1][0] - mx, i[1][1] - my) - w / 2) <= 0.06 * w for i in items)
        else:
            round_ = False
        if round_:
            rings.append((cx, cy, (w + h) / 2, d.get("layer") or ""))
    return rings, fills


def heads(rings: list, fills: list, lines: list) -> list:
    """[(x, y, tô đặc)] — vòng cùng lớp, cùng đường kính, tâm nằm trên ống. `lines` = [(x0, y0, x1, y1)] của ống chữa cháy."""
    import numpy as np
    if not rings or not lines:
        return []
    L = np.asarray(lines, dtype=float)
    a, d = L[:, :2], L[:, 2:] - L[:, :2]
    dd = np.maximum((d ** 2).sum(1), 1e-9)
    uniq: list = []                                               # vòng vẽ chồng (viền của mảng tô, nét lặp) tính một
    for x, y, w, la in sorted(rings):
        if not any(la == q[3] and abs(w - q[2]) <= 0.5 and math.hypot(x - q[0], y - q[1]) <= 0.25 * w for q in uniq[-40:]):
            uniq.append((x, y, w, la))
    on = []
    for x, y, w, la in uniq:
        p = np.asarray((x, y))
        t = np.clip(((p - a) * d).sum(1) / dd, 0, 1)
        if ((a + d * t[:, None] - p) ** 2).sum(1).min() <= max(HEAD_MAX_ON, 0.6 * w) ** 2:
            on.append((x, y, w, la))
    if not on:
        return []
    n = Counter((la, round(w * 2) / 2) for _x, _y, w, la in on)
    (layer, size), many = max(n.items(), key=lambda kv: (kv[1], kv[0]))
    if many < HEAD_MIN:
        return []
    cell = defaultdict(list)
    for x, y, w, la in fills:
        if la == layer and w >= 0.6 * size:                       # mảng tô kín hoặc các vạch tô dài gần bằng đường kính
            cell[(int(x // 15), int(y // 15))].append((x, y))
    same = [q for q in uniq if q[3] == layer and abs(q[2] - size) <= 0.5]
    if many < 0.5 * len(same):                                    # phần lớn vòng cỡ này không nằm trên ống: là ký hiệu khác
        return []
    out = []
    for x, y, w, la in same:                                      # đã chắc là đầu phun thì cái vẽ rời ống cũng tính
        near = [q for gx in (-1, 0, 1) for gy in (-1, 0, 1) for q in cell[(int(x // 15) + gx, int(y // 15) + gy)]]
        out.append((round(x, 1), round(y, 1), any(math.hypot(q[0] - x, q[1] - y) <= 0.35 * w for q in near)))
    return sorted(out)


def heads_of(pdf, lines: list, limit_x: float) -> list:
    import pymupdf
    with pymupdf.open(pdf) as doc:
        page = doc[0]
        turn = (lambda x, y, m=page.rotation_matrix: pymupdf.Point(x, y) * m) if page.rotation else None
        rings, fills = circles(page.get_cdrawings(), turn)
    return [h for h in heads(rings, fills, lines) if h[0] < limit_x]


def labels_of(items: list, rules: list, group: str, limit_x: float = 1e9) -> list:
    """Mục đếm theo nhãn đứng riêng (`count_labels` của profile): VCD, FD, FH1, ống đứng WP-H.01… Nhãn vẽ chồng tại chỗ tính một."""
    use = [(re.compile(r["regex"]), r) for r in rules if group in r["groups"]]
    by: dict = {}
    for i in items if use else []:
        text, x, y = re.sub(r"\s+", " ", i[0]).strip().upper(), (i[1] + i[3]) / 2, (i[2] + i[4]) / 2
        if x >= limit_x or len(text) > 90:
            continue
        for rx, r in use:
            m = rx.fullmatch(text)
            if not m:
                continue
            pts = by.setdefault((r["name"] + (f" · {m.group(1)}" if r["by_tag"] and rx.groups else ""), r["sheet"]), [])
            if not any(p[2] == text if r["by_tag"] else abs(p[0] - x) <= 4 and abs(p[1] - y) <= 4 for p in pts):
                pts.append([round(x, 1), round(y, 1), text if r["by_tag"] else "", 1])
            break
    return [{"name": n, "sheet": s, "pts": pts} for (n, s), pts in sorted(by.items())]


def of_sheet(head_pts: list, eqs: list) -> list:
    """Mục đếm của một tờ: [{"name", "sheet": tên sheet BOQ, "pts": [[x, y, mã, số cái]]}]. Mã rỗng là đếm theo hình."""
    from .equipment import units_of
    out = []
    for solid, name in ((True, "Đầu phun, ký hiệu tô đặc"), (False, "Đầu phun, ký hiệu rỗng")):
        pts = [[x, y, "", 1] for x, y, s in head_pts if s == solid]
        if pts:
            out.append({"name": name, "sheet": "SPRINKLERS", "pts": pts})
    by: dict = defaultdict(dict)
    for e in eqs:
        tag = _CIRCUIT.sub("", e["tag"])
        if not e.get("ref") and re.search(r"\d", tag):
            by[(e["family"], e["prefix"])].setdefault(tag, [round(e["x"], 1), round(e["y"], 1), tag, units_of(tag)])
    for (fam, pre), tags in sorted(by.items()):
        out.append({"name": f"{fam} · {pre}", "sheet": _SHEET_OF.get(fam, "MECHANICAL EQUIPMENT"), "pts": sorted(tags.values(), key=lambda p: p[2])})
    return out


def value_of(item: dict):
    """Giá trị của một mục trên một tờ: số cái, hoặc {mã: số cái} khi đếm theo mã (để cộng nhiều tờ mà không tính trùng).
    Mục chỉ còn điểm ngoài cụm vẽ chính (pts rỗng, xem split_outside) là 0."""
    if not item["pts"]:
        return 0
    return {p[2]: p[3] for p in item["pts"]} if item["pts"][0][2] else sum(p[3] for p in item["pts"])


def split_outside(dem: list, keep: list) -> list:
    """KL-10: tách điểm nằm ngoài cụm vẽ chính (ký hiệu mẫu trong bảng chú thích) ra khoá `ngoai_cum` của từng mục, `pts` chỉ còn điểm được cộng.
    `keep[i][j]` = điểm j của mục i thuộc cụm chính. Điểm ngoài cụm vẫn giữ toạ độ để truy được trên trang, không vào tổng và dòng BOQ."""
    out = []
    for it, ks in zip(dem, keep):
        inside = [p for p, k in zip(it["pts"], ks) if k]
        outside = [p for p, k in zip(it["pts"], ks) if not k]
        d = {**it, "pts": inside}
        if outside:
            d["ngoai_cum"] = outside
        out.append(d)
    return out


def add_up(values) -> int:
    """Cộng value_of của nhiều tờ: số thì cộng, mã thì mỗi mã một lần."""
    n, tags = 0, {}
    for v in values:
        if isinstance(v, dict):
            tags.update(v)
        else:
            n += v
    return n + sum(tags.values())


def total_name(it: dict) -> str:
    """Tên của một mục đếm trong bảng CẢ HỒ SƠ. Nhóm hình chưa có tên mang mã nhóm đặt theo từng tờ (H1 của tờ này không phải H1 của tờ kia), nên cả họ
    gộp thành một dòng; chi tiết từng nhóm xem ở trang của từng bản vẽ."""
    hinh = it.get("hinh")
    if hinh and " · nhóm H" in it["name"]:
        return f"{hinh['family']} · chưa có tên (hình lặp lại, mã nhóm theo từng tờ)"
    return it["name"]


def totals(measured: list) -> list:
    """[{name, sheet, old, new, paired_old, paired_new}] từ các tờ đã đo; paired_* chỉ gồm tờ đo được ở cả hai bộ."""
    keys = {s: {m["key"] for m in measured if m["side"] == s} for s in ("old", "new")}
    both, vals = keys["old"] & keys["new"], defaultdict(lambda: defaultdict(list))
    for m in measured:
        for it in m.get("dem", []):
            row = vals[(it["sheet"], total_name(it))]
            row[m["side"]].append(value_of(it))
            if m["key"] in both:
                row["paired_" + m["side"]].append(value_of(it))
    return [{"name": n, "sheet": s, **{k: add_up(v[k]) for k in ("old", "new", "paired_old", "paired_new")}} for (s, n), v in sorted(vals.items())]


def boq_rows(measured: list, side: str, sheets: dict, start: int) -> list:
    """Dòng BoqRowDto của phần đếm: đầu phun mỗi tờ một dòng, thiết bị mỗi mã một dòng ở tờ đầu tiên có mã đó."""
    out, seen = [], set()
    for m in measured:
        if m["side"] != side:
            continue
        for it in m.get("dem", []):
            if not it["sheet"] or not it["pts"]:                  # ống đứng: đếm số trục, chưa có chiều cao nên không thành dòng BOQ; mục chỉ còn điểm ngoài cụm vẽ chính: không có gì để cộng
                continue
            v = value_of(it)
            for tag, n in v.items() if isinstance(v, dict) else [("", v)]:
                if tag and tag in seen:
                    continue
                seen.add(tag)
                out.append({"rowIndex": start + len(out), "codeMain": tag, "codeFloor": sheets[m["key"]]["levels"], "codeSize": "", "description": it["name"],
                            "typeOfItem": it["sheet"], "quantity": n, "layer": "", "remark": f"sơ bộ từ PDF · tờ {m['key']}", "elementIds": []})
    return out
