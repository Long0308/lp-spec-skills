# -*- coding: utf-8 -*-
"""Tô VỊ TRÍ loại căn trên mặt bằng và kiểm nhãn mã căn có dời chỗ giữa hai bộ không.

Đầu vào (chỉ đọc):  <job>/room_schedule.json (scripts/thong_ke_can.py) · inventory_{old,new}.json · job.json · kho/<sha>.json
Đầu ra:             <job>/pdf_can/tang-<tầng>.pdf       BẢN CŨ (trái) | BẢN MỚI (phải), tờ gốc giữ vector, khung màu theo HỌ mã
                    <job>/pdf_can/vi_tri.json           kết quả kiểm vị trí từng tầng
                    <job>/pdf_can/tong-hop-loai-can.pdf A3 ngang: kết luận · bảng theo căn · ma trận tầng × mã · kiểm vị trí

Luật (tất định, không suy diễn):
  - Chỉ lấy nhãn trên tờ `kind == "mat_bang"` của khu trong profiles/tokens.json › room_type.zones, bỏ chữ trong dải
    khung tên (x >= tb.strip_x0). Chuẩn hoá mã bằng `norm_code` của thong_ke_can.py — không có luật thứ hai.
  - Mỗi tầng chọn ở mỗi bộ MỘT tờ đại diện: tờ có số nhãn từng mã trùng đúng số đa số (`*_by_floor`); trong các tờ thoả
    thì theo thứ tự nhóm HVAC → Cấp thoát nước → Điện → ELV → Chữa cháy. Nếu có tờ CÙNG SỐ HIỆU thoả ở cả hai bộ thì lấy
    cặp đó (mặt bằng các bộ môn in khác hướng / khác tỉ lệ nên chỉ so được vị trí trên cùng một số hiệu tờ).
  - Vị trí: khử lệch trang bằng lpspec.diff.estimate_offset rồi ghép nhãn cùng mã gần nhau nhất; dời quá MOVE_PT thì báo.

Dùng:  python scripts/to_loai_can.py --job <tên job>
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "core"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import pymupdf  # noqa: E402

from lpspec import fastpdf, inventory  # noqa: E402
from lpspec.config import OUT_DIR  # noqa: E402
from lpspec.diff import estimate_offset  # noqa: E402
from lpspec.report import (COUNT_RULE, NO_NAME, RELEASE_LABEL, _set_name, code_family, floor_sort_key,  # noqa: E402
                           room_conclusions, room_summary)
from thong_ke_can import BARE_EXCLUDED, _items, floors_of, norm_code, tag_codes, zones_of_project  # noqa: E402

MOVE_PT = 20.0                      # nhãn dời quá ngưỡng này (pt, sau khi khử lệch trang) thì báo DỜI VỊ TRÍ
SHEET_GROUP_PRIORITY = ("HVAC", "Cấp thoát nước", "Điện", "ELV", "Chữa cháy")

# ---- bảng màu Blue Web (cấm cam / vàng / be)
def _rgb(h: str) -> tuple[float, float, float]:
    return tuple(int(h[i:i + 2], 16) / 255 for i in (1, 3, 5))


PAPER, WHITE, INK, MUTED = _rgb("#F7FAFD"), _rgb("#FFFFFF"), _rgb("#0A2540"), _rgb("#5C6795")
ACCENT, SUB1, SUB2, TAG_BG, TAG_INK = _rgb("#0B4FD9"), _rgb("#5B9BF5"), _rgb("#9D9BF5"), _rgb("#96E072"), _rgb("#134611")
BAD, GOOD = _rgb("#D00000"), _rgb("#3E8914")
BAD_TINT = tuple(1 - 0.10 * (1 - v) for v in BAD)            # đỏ 10 % trên nền trắng — nền ô / dòng khác nhau
LINE = tuple(1 - 0.18 * (1 - v) for v in INK)

# màu + kiểu nét theo HỌ mã: hết màu thì lặp lại bảng màu với nét đứt. Đỏ để dành cho chỗ hai bộ KHÁC nhau.
FAMILY_COLORS = (ACCENT, GOOD, SUB2, SUB1, TAG_INK, INK)
FAMILY_DASHES = (None, "[7 3] 0", "[2 3] 0")
FAMILY_ORDER = ("K", "D", "DK", "SK", "DS", "DD", "DDA", "SD", "PS")
DASH_LABEL = {None: "nét liền", "[7 3] 0": "nét đứt dài", "[2 3] 0": "nét chấm"}

_FONT_CANDIDATES = ((r"C:\Windows\Fonts\arial.ttf", r"C:\Windows\Fonts\arialbd.ttf"),
                    (r"C:\Windows\Fonts\segoeui.ttf", r"C:\Windows\Fonts\segoeuib.ttf"),
                    ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"))


def _fonts() -> tuple[str, str]:
    for regular, bold in _FONT_CANDIDATES:
        if os.path.isfile(regular) and os.path.isfile(bold):
            return regular, bold
    raise FileNotFoundError("Không tìm thấy font Unicode (Arial / Segoe UI / DejaVu) để in tiếng Việt có dấu: "
                            + ", ".join(r for r, _ in _FONT_CANDIDATES))


FONT_R, FONT_B = _fonts()
_MEASURE = {False: pymupdf.Font(fontfile=FONT_R), True: pymupdf.Font(fontfile=FONT_B)}


def text_w(s: str, size: float, bold: bool = False) -> float:
    return _MEASURE[bold].text_length(s, fontsize=size)


def put(page, x: float, y: float, s: str, size: float, bold: bool = False, color=INK) -> None:
    """Một dòng chữ, (x, y) là chân chữ bên trái. Font Arial nhúng để tiếng Việt có dấu in đúng."""
    page.insert_text((x, y), s, fontsize=size, fontname="lpunib" if bold else "lpuni",
                     fontfile=FONT_B if bold else FONT_R, color=color)


def fit(s: str, size: float, width: float, bold: bool = False) -> str:
    """Cắt chữ cho vừa bề ngang (thêm …) — chỉ dùng cho ô bảng một dòng."""
    if text_w(s, size, bold) <= width:
        return s
    while s and text_w(s + "…", size, bold) > width:
        s = s[:-1]
    return s + "…"


def wrap(s: str, size: float, width: float, bold: bool = False) -> list[str]:
    lines, cur = [], ""
    for word in s.split():
        trial = f"{cur} {word}".strip()
        if cur and text_w(trial, size, bold) > width:
            lines.append(cur)
            cur = word
        else:
            cur = trial
    return lines + [cur] if cur else lines or [""]


def family_style(families: list[str]) -> dict[str, tuple[tuple, str | None]]:
    """Họ mã -> (màu, kiểu nét). Thứ tự cố định theo FAMILY_ORDER rồi tới họ lạ, nên cùng họ luôn cùng màu ở mọi tầng."""
    ordered = [f for f in FAMILY_ORDER] + sorted(set(families) - set(FAMILY_ORDER))
    return {f: (FAMILY_COLORS[i % len(FAMILY_COLORS)], FAMILY_DASHES[(i // len(FAMILY_COLORS)) % len(FAMILY_DASHES)])
            for i, f in enumerate(ordered)}


# ---------------------------------------------------------------- đọc nhãn mã căn

def code_labels(row: dict) -> list[dict]:
    """Nhãn mã căn có toạ độ của một tờ. Vòng lọc PHẢI trùng thong_ke_can.release_schedule (bỏ dải khung tên, bỏ nhãn
    trần trùng ký hiệu khác, chuẩn hoá bằng norm_code); main() đối chiếu lại số đếm với room_schedule.json."""
    strip = row["tb"].get("strip_x0") or 1e9
    tags = tag_codes(_items(row), strip, info={"floors": floors_of(row["levels"])})
    if tags:                                                 # có thẻ phòng: mã căn = chữ trong ô mã của thẻ (kể cả D, PS, RCS)
        return [{"code": t["code"], "box": t["box"]} for t in tags if t["code"]]
    if zones_of_project()[1]:
        return []
    out = []
    for it in _items(row):
        if (it[1] + it[3]) / 2 >= strip:
            continue
        raw = it[0].strip().upper()
        if raw in BARE_EXCLUDED:
            continue
        code = norm_code(raw)
        if code and code not in BARE_EXCLUDED:
            out.append({"code": code, "box": [float(v) for v in it[1:5]]})
    return out


def plan_sheets(rows: list[dict], zones: set[str]) -> list[dict]:
    out = []
    for r in rows:
        if r.get("error") or r.get("plot_error"):
            continue
        if r["kind"] != "mat_bang" or r["sid"]["zone"] not in zones or not r["levels"]:
            continue
        labels = code_labels(r)
        out.append({"row": r, "key": r["key"], "group": r["group"], "floors": floors_of(r["levels"]),
                    "labels": labels, "count": Counter(x["code"] for x in labels)})
    return out


def _prio(group: str) -> int:
    return SHEET_GROUP_PRIORITY.index(group) if group in SHEET_GROUP_PRIORITY else len(SHEET_GROUP_PRIORITY)


def choose(floor: str, sheets: dict[str, list[dict]], want: dict[str, dict[str, int]]) -> dict:
    """Chọn tờ đại diện của một tầng ở hai bộ. Trả {"old": tờ|None, "new": tờ|None, "exact": {...}, "same_sheet": bool}."""
    cand = {s: [x for x in sheets[s] if floor in x["floors"]] for s in ("old", "new")}
    exact = {s: {x["key"]: x for x in cand[s] if dict(x["count"]) == want[s]} for s in ("old", "new")}
    both = sorted(set(exact["old"]) & set(exact["new"]), key=lambda k: (_prio(exact["new"][k]["group"]), k))
    if both:
        k = both[0]
        return {"old": exact["old"][k], "new": exact["new"][k], "exact": {"old": True, "new": True}, "same_sheet": True}
    picked, is_exact = {}, {}
    for s in ("old", "new"):
        def miss(x: dict, s=s) -> int:
            return sum(abs(x["count"].get(c, 0) - want[s].get(c, 0)) for c in set(x["count"]) | set(want[s]))
        ranked = sorted(cand[s], key=lambda x: (miss(x), _prio(x["group"]), x["key"]))
        picked[s] = ranked[0] if ranked and (want[s] or ranked[0]["labels"]) else None
        is_exact[s] = bool(picked[s]) and dict(picked[s]["count"]) == want[s]
    same = bool(picked["old"] and picked["new"] and picked["old"]["key"] == picked["new"]["key"])
    return {"old": picked["old"], "new": picked["new"], "exact": is_exact, "same_sheet": same}


# ---------------------------------------------------------------- kiểm vị trí

def _center(box) -> tuple[float, float]:
    return (box[0] + box[2]) / 2.0, (box[1] + box[3]) / 2.0


def check_positions(floor: str, pick: dict) -> dict:
    old, new = pick["old"], pick["new"]
    res = {"floor": floor, "old_sheet": old["key"] if old else "", "new_sheet": new["key"] if new else "",
           "old_group": old["group"] if old else "", "new_group": new["group"] if new else "",
           "old_file": old["row"]["file"] if old else "", "new_file": new["row"]["file"] if new else "",
           "old_exact": pick["exact"]["old"], "new_exact": pick["exact"]["new"],
           "n_old": len(old["labels"]) if old else 0, "n_new": len(new["labels"]) if new else 0,
           "same_sheet": pick["same_sheet"], "comparable": False, "reason": "", "offset": [0.0, 0.0], "n_anchor": 0,
           "n_matched": 0, "max_dist_pt": None, "move_pt": MOVE_PT, "moved": [], "only_old": [], "only_new": []}
    o_lab, n_lab = (old["labels"] if old else []), (new["labels"] if new else [])
    for lab in o_lab + n_lab:                                # một tờ phủ nhiều tầng: xoá cờ của tầng trước
        lab.pop("moved", None); lab.pop("lone", None)
    if not (old and new):
        res["reason"] = "một bộ không có tờ mặt bằng phủ tầng này"
    elif not pick["same_sheet"]:
        res["reason"] = "hai tờ đại diện khác số hiệu (khác hướng / tỉ lệ in)"
    if not (old and new and pick["same_sheet"]):
        co, cn = Counter(x["code"] for x in o_lab), Counter(x["code"] for x in n_lab)
        res["only_old"] = [{"code": c, "n": co[c] - cn.get(c, 0)} for c in sorted(co) if co[c] > cn.get(c, 0)]
        res["only_new"] = [{"code": c, "n": cn[c] - co.get(c, 0)} for c in sorted(cn) if cn[c] > co.get(c, 0)]
        return res
    dx, dy, n_anchor = estimate_offset(_items(old["row"]), _items(new["row"]))
    res.update(comparable=True, offset=[dx, dy], n_anchor=n_anchor)
    if n_anchor < 5:
        res["reason"] = f"chỉ có {n_anchor} nhãn neo — không khử được lệch trang, so theo toạ độ thô"
    for code in sorted({x["code"] for x in o_lab} | {x["code"] for x in n_lab}):
        o_list = [x for x in o_lab if x["code"] == code]
        n_list = [x for x in n_lab if x["code"] == code]
        cand = []
        for i, o in enumerate(o_list):
            xo, yo = _center(o["box"])
            for j, n in enumerate(n_list):
                xn, yn = _center(n["box"])
                cand.append((((xn - xo - dx) ** 2 + (yn - yo - dy) ** 2) ** 0.5, i, j))
        used_o, used_n = set(), set()
        for d, i, j in sorted(cand):                         # ghép tham lam theo khoảng cách, mỗi nhãn dùng một lần
            if i in used_o or j in used_n:
                continue
            used_o.add(i); used_n.add(j)
            res["n_matched"] += 1
            res["max_dist_pt"] = round(max(d, res["max_dist_pt"] or 0.0), 1)
            if d > MOVE_PT:
                o_xy, n_xy = _center(o_list[i]["box"]), _center(n_list[j]["box"])
                o_list[i]["moved"] = n_list[j]["moved"] = round(d, 1)
                res["moved"].append({"code": code, "dist_pt": round(d, 1), "old_xy": [round(v, 1) for v in o_xy],
                                     "new_xy": [round(v, 1) for v in n_xy]})
        for i, o in enumerate(o_list):
            if i not in used_o:
                o["lone"] = True
                res["only_old"].append({"code": code, "xy": [round(v, 1) for v in _center(o["box"])]})
        for j, n in enumerate(n_list):
            if j not in used_n:
                n["lone"] = True
                res["only_new"].append({"code": code, "xy": [round(v, 1) for v in _center(n["box"])]})
    return res


# ---------------------------------------------------------------- PDF một tầng

PAGE_W, MARGIN, HEADER_H, BAND_H = 2384.0, 24.0, 74.0, 34.0      # trang ngang rộng bằng A1; mỗi nửa một tờ gốc


def _source_path(job: dict, job_dir: Path, side: str, row: dict) -> Path:
    p = Path(job[side]) / row["rel"]
    if p.is_file():
        return p
    staged = job_dir / "stage" / f"{row['sha256'][:20]}.pdf"
    if staged.is_file():
        return staged
    raise FileNotFoundError(f"Không thấy tờ gốc {row['key']} ({RELEASE_LABEL[side]}): {p}")


def floor_pdf(out_path: Path, floor: str, pick: dict, pos: dict, want: dict, totals: dict, by_code: dict,
              styles: dict, job: dict, job_dir: Path) -> dict[str, int]:
    """Một trang: BẢN CŨ | BẢN MỚI. Trả số khung đã tô ở mỗi nửa."""
    codes = sorted(set(want["old"]) | set(want["new"]) | {x["code"] for s in ("old", "new") if pick[s] for x in pick[s]["labels"]},
                   key=lambda c: (list(styles).index(code_family(c)) if code_family(c) in styles else 99, c))
    found = {s: Counter(x["code"] for x in pick[s]["labels"]) if pick[s] else Counter() for s in ("old", "new")}
    # mã khác nhau giữa hai bộ ở tầng này: theo số đa số (room_schedule) hoặc theo chính hai tờ đại diện
    bad = {c for c in codes if want["old"].get(c, 0) != want["new"].get(c, 0) or found["old"].get(c, 0) != found["new"].get(c, 0)}
    review = [c for c in codes if "cần rà" in (by_code.get(c, {}).get("note") or "")]

    half_w = (PAGE_W - 3 * MARGIN) / 2
    geo, srcs = {}, {}
    for s in ("old", "new"):
        if not pick[s]:
            continue
        src = pymupdf.open(_source_path(job, job_dir, s, pick[s]["row"]))
        sp = src[0]
        if sp.rotation:
            sp.remove_rotation()                              # cùng hệ toạ độ với kho chữ (extract.read_page)
        strip = pick[s]["row"]["tb"].get("strip_x0") or sp.rect.width
        clip = pymupdf.Rect(0, 0, min(strip, sp.rect.width), sp.rect.height)
        scale = half_w / clip.width
        geo[s] = (clip, scale)
        srcs[s] = src
    half_h = max([clip.height * scale for clip, scale in geo.values()] or [half_w * 0.75])
    n_cols = 3
    n_rows = -(-len(codes) // n_cols)
    row_h, legend_head = 27.0, 34.0
    legend_h = legend_head + n_rows * row_h + (24.0 if review else 0.0) + 14.0
    page_h = MARGIN + HEADER_H + BAND_H + half_h + 14 + legend_h + MARGIN

    doc = pymupdf.open()
    page = doc.new_page(width=PAGE_W, height=page_h)
    page.draw_rect(page.rect, color=None, fill=WHITE)

    # --- dải tiêu đề
    tot = totals.get(floor) or {"old": 0, "new": 0}
    head = pymupdf.Rect(MARGIN, MARGIN, PAGE_W - MARGIN, MARGIN + HEADER_H - 8)
    page.draw_rect(head, color=ACCENT, fill=PAPER, width=1.5)
    put(page, head.x0 + 16, head.y0 + 30, f"TẦNG {floor} — vị trí loại căn trên mặt bằng", 26, True)
    sheets_txt = (f"Bản cũ: {pos['old_sheet'] or 'không có tờ'}   |   Bản mới: {pos['new_sheet'] or 'không có tờ'}"
                  f"   ·   Tổng số căn của tầng: cũ {tot['old']} / mới {tot['new']}")
    put(page, head.x1 - 16 - text_w(sheets_txt, 22, True), head.y0 + 30, sheets_txt, 22, True,
        BAD if tot["old"] != tot["new"] else INK)
    if not pos["comparable"]:
        pos_txt, pos_color = f"Vị trí nhãn: không so được — {pos['reason']}.", MUTED
    elif pos["moved"] or pos["only_old"] or pos["only_new"]:
        bits = [f"{m['code']} dời {m['dist_pt']:.0f} pt" for m in pos["moved"]]
        bits += [f"{m['code']} chỉ bản cũ" for m in pos["only_old"]] + [f"{m['code']} chỉ bản mới" for m in pos["only_new"]]
        pos_txt, pos_color = "Vị trí nhãn KHÁC giữa hai bộ: " + "; ".join(bits) + ".", BAD
    else:
        pos_txt = (f"Vị trí nhãn: {pos['n_matched']} / {pos['n_new']} nhãn đứng đúng chỗ cũ (ngưỡng {MOVE_PT:.0f} pt, đã khử lệch "
                   f"trang {pos['offset'][0]:+.1f} / {pos['offset'][1]:+.1f} pt theo {pos['n_anchor']} nhãn neo).")
        pos_color = TAG_INK
    put(page, head.x0 + 16, head.y0 + 54, fit(pos_txt + f"   Cách đếm: {COUNT_RULE}.", 14, head.width - 32), 14, False, pos_color)

    counts = {"old": 0, "new": 0}
    top = MARGIN + HEADER_H
    for idx, s in enumerate(("old", "new")):
        x0 = MARGIN + idx * (half_w + MARGIN)
        band = pymupdf.Rect(x0, top, x0 + half_w, top + BAND_H - 6)
        page.draw_rect(band, color=None, fill=ACCENT if s == "new" else MUTED)
        area = pymupdf.Rect(x0, top + BAND_H, x0 + half_w, top + BAND_H + half_h)
        if not pick[s]:
            put(page, band.x0 + 12, band.y0 + 20, f"{RELEASE_LABEL[s].upper()} — không có tờ mặt bằng phủ tầng {floor}", 17, True, WHITE)
            page.draw_rect(area, color=LINE, fill=PAPER, width=1)
            continue
        sheet, (clip, scale) = pick[s], geo[s]
        exact = "số nhãn trùng số đa số" if pick["exact"][s] else "SỐ NHÃN KHÔNG TRÙNG số đa số — tờ gần nhất"
        label = (f"{'BẢN MỚI' if s == 'new' else 'BẢN CŨ'} — {sheet['key']} · {sheet['group']} · tờ phủ tầng "
                 f"{sheet['row']['levels']} · {sheet['row']['file']} · {len(sheet['labels'])} khung tô · {exact}")
        put(page, band.x0 + 12, band.y0 + 20, fit(label, 17, band.width - 24, True), 17, True, WHITE)
        target = pymupdf.Rect(x0, area.y0, x0 + clip.width * scale, area.y0 + clip.height * scale)
        page.show_pdf_page(target, srcs[s], 0, clip=clip)     # nhúng tờ gốc dạng form XObject — giữ nguyên vector
        page.draw_rect(target, color=LINE, width=1)

        def frame_of(b) -> "pymupdf.Rect":
            cx, cy = x0 + ((b[0] + b[2]) / 2 - clip.x0) * scale, area.y0 + ((b[1] + b[3]) / 2 - clip.y0) * scale
            hw, hh = max((b[2] - b[0]) * scale / 2 + 7, 20.0), max((b[3] - b[1]) * scale / 2 + 7, 15.0)
            return pymupdf.Rect(cx - hw, cy - hh, cx + hw, cy + hh)

        frames = [frame_of(lab["box"]) for lab in sheet["labels"]]
        taken: list = []                                      # nhãn chữ to đã đặt — nhãn sau phải tránh
        for lab, frame in zip(sheet["labels"], frames):
            code = lab["code"]
            color, dashes = styles[code_family(code)]
            is_bad = code in bad or lab.get("lone")
            moved = lab.get("moved")
            stroke = BAD if is_bad else color
            page.draw_rect(frame, color=stroke, width=4.5 if is_bad else 3.4, dashes=None if is_bad else dashes, radius=0.18)
            if is_bad or moved:                               # khoanh đỏ: vòng ngoài thứ hai
                page.draw_rect(frame + (-7, -7, 7, 7), color=BAD, width=2.2, dashes="[5 3] 0" if moved and not is_bad else None,
                               radius=0.2)
            t = type_line = by_code.get(code, {})
            n_o, n_n = want["old"].get(code, 0), want["new"].get(code, 0)
            an = page.add_rect_annot(frame)                   # bấm khung trong trình xem PDF: thấy mã · tên · số căn
            an.set_colors(stroke=stroke)
            an.set_border(width=0.6)
            an.set_opacity(0.01)                              # nét nhìn thấy là nét vẽ ở trên; chú thích chỉ mang thông tin
            an.set_info(title=f"LOẠI CĂN · {s}", subject=code,
                        content=f"{code} — {t.get('name') or NO_NAME}\nTầng {floor}: bộ cũ {n_o} căn · bộ mới {n_n} căn"
                                + (f"\nNhãn dời {moved:.0f} pt so với bản cũ" if moved else "")
                                + (f"\n{type_line.get('note')}" if type_line.get("note") else ""))
            an.set_flags(pymupdf.PDF_ANNOT_IS_PRINT)
            an.update()
            counts[s] += 1
            # nhãn chữ to cạnh khung (in ra vẫn đọc được)
            txt = code + (f"  dời {moved:.0f} pt" if moved else "")
            size = 18.0
            tw, th = text_w(txt, size, True) + 10, size + 6
            cx, cy = (frame.x0 + frame.x1) / 2, (frame.y0 + frame.y1) / 2
            # thử lần lượt: trên · phải · trái · dưới; lấy chỗ đầu tiên không đè khung khác và nhãn đã đặt
            spots = [pymupdf.Rect(cx - tw / 2, frame.y0 - th - 6, cx + tw / 2, frame.y0 - 6),
                     pymupdf.Rect(frame.x1 + 6, cy - th / 2, frame.x1 + 6 + tw, cy + th / 2),
                     pymupdf.Rect(frame.x0 - 6 - tw, cy - th / 2, frame.x0 - 6, cy + th / 2),
                     pymupdf.Rect(cx - tw / 2, frame.y1 + 6, cx + tw / 2, frame.y1 + 6 + th)]
            others = [f + (-3, -3, 3, 3) for f in frames if f is not frame] + taken
            free = [r for r in spots if target.contains(r) and not any(r.intersects(o) for o in others)]
            tag = free[0] if free else next((r for r in spots if target.contains(r)), spots[0])
            taken.append(tag)
            page.draw_rect(tag, color=stroke, fill=WHITE, width=1.6, radius=0.2)
            put(page, tag.x0 + 5, tag.y1 - 6.5, txt, size, True, BAD if is_bad else INK)
        srcs[s].close()

    # --- bảng chú giải: mã · tên đầy đủ · số căn cũ · số căn mới
    ly = top + BAND_H + half_h + 14
    legend = pymupdf.Rect(MARGIN, ly, PAGE_W - MARGIN, ly + legend_h)
    page.draw_rect(legend, color=LINE, fill=WHITE, width=1.2)
    put(page, legend.x0 + 14, legend.y0 + 23,
        f"CHÚ GIẢI TẦNG {floor} — khung màu theo họ mã · mã · tên đầy đủ · số căn bộ cũ · số căn bộ mới "
        f"(dòng đỏ + khoanh đỏ hai vòng = hai bộ khác nhau)", 15, True)
    col_w = (legend.width - 28) / n_cols
    for i, code in enumerate(codes):
        col, r = divmod(i, n_rows)
        x = legend.x0 + 14 + col * col_w
        y = legend.y0 + legend_head + r * row_h
        color, dashes = styles[code_family(code)]
        is_bad = code in bad
        if is_bad:
            page.draw_rect(pymupdf.Rect(x - 4, y + 2, x + col_w - 10, y + row_h - 1), color=None, fill=BAD_TINT)
        page.draw_rect(pymupdf.Rect(x, y + 6, x + 34, y + row_h - 5), color=BAD if is_bad else color, width=3.0,
                       dashes=None if is_bad else dashes, radius=0.2)
        ink = BAD if is_bad else INK
        put(page, x + 44, y + 20, code, 16, True, ink)
        t = by_code.get(code, {})
        name = (t.get("name") or NO_NAME) + ("  (CẦN RÀ)" if code in review else "")
        n_txt = f"cũ {want['old'].get(code, 0)}  ·  mới {want['new'].get(code, 0)}"
        nw = text_w(n_txt, 15, True)
        put(page, x + 112, y + 20, fit(name, 15, col_w - 112 - nw - 34), 15, False, ink if t.get("name") else MUTED)
        put(page, x + col_w - nw - 20, y + 20, n_txt, 15, True, ink)
    if review:
        notes = " · ".join(f"{c}: {by_code[c].get('note')}" for c in review)
        put(page, legend.x0 + 14, legend.y1 - 12, fit("CẦN RÀ — " + notes, 13.5, legend.width - 28), 13.5, False, ACCENT)
    doc.set_metadata({"title": f"Loại căn tầng {floor} — bản cũ | bản mới", "producer": "lp-spec-qltk · to_loai_can.py"})
    fastpdf.searchable(doc)
    doc.save(out_path, garbage=3, deflate=True)
    doc.close()
    return counts


# ---------------------------------------------------------------- PDF tổng hợp (A3 ngang)

class Pager:
    """Trang A3 ngang có bảng tự xuống trang, lặp lại dòng tiêu đề bảng."""

    def __init__(self, doc, footer: str):
        self.doc, self.footer = doc, footer
        self.w, self.h = pymupdf.paper_size("a3-l")
        self.m = 34.0
        self.page, self.y, self.head = None, 0.0, None
        self.new_page()

    def new_page(self) -> None:
        self.page = self.doc.new_page(width=self.w, height=self.h)
        self.page.draw_rect(self.page.rect, color=None, fill=WHITE)
        put(self.page, self.m, self.h - 16, f"{self.footer} · trang {self.doc.page_count}", 8, False, MUTED)
        self.y = self.m
        if self.head:
            self.row(**self.head)

    def need(self, h: float) -> None:
        if self.y + h > self.h - self.m - 6:
            self.new_page()

    def title(self, s: str, size: float = 15, gap: float = 8, color=INK) -> None:
        self.need(size + gap + 40)
        self.y += size + gap
        put(self.page, self.m, self.y, s, size, True, color)
        self.y += 8

    def para(self, s: str, size: float = 10.5, bold: bool = False, color=INK, bar=None) -> None:
        lines = wrap(s, size, self.w - 2 * self.m - (14 if bar else 0), bold)
        self.need(len(lines) * size * 1.35 + 6)
        y0 = self.y
        for ln in lines:
            self.y += size * 1.35
            put(self.page, self.m + (14 if bar else 0), self.y, ln, size, bold, color)
        if bar:
            self.page.draw_rect(pymupdf.Rect(self.m, y0 + 3, self.m + 4, self.y + 4), color=None, fill=bar)
        self.y += 6

    def row(self, cells, widths, size=8.5, bold=False, fill=None, colors=None, aligns=None, fills=None, wrap_cols=(),
            is_head=False, x0=None) -> None:
        pad = 4.0
        lines = [wrap(str(c), size, w - 2 * pad, bold) if i in wrap_cols else [fit(str(c), size, w - 2 * pad, bold)]
                 for i, (c, w) in enumerate(zip(cells, widths))]
        h = max(len(ln) for ln in lines) * size * 1.3 + 5
        if not is_head:
            self.need(h)
        x = self.m if x0 is None else x0
        for i, (ln, w) in enumerate(zip(lines, widths)):
            cell = pymupdf.Rect(x, self.y, x + w, self.y + h)
            f = (fills[i] if fills and fills[i] is not None else fill)
            self.page.draw_rect(cell, color=LINE, fill=f, width=0.5)
            col = colors[i] if colors and colors[i] is not None else (WHITE if is_head else INK)
            for k, t in enumerate(ln):
                tw = text_w(t, size, bold)
                al = aligns[i] if aligns else "l"
                tx = x + pad if al == "l" else x + w - pad - tw if al == "r" else x + (w - tw) / 2
                put(self.page, tx, self.y + size * 1.05 + 1.5 + k * size * 1.3, t, size, bold, col)
            x += w
        self.y += h

    def table_head(self, cells, widths, aligns=None, size=8.5) -> None:
        self.head = None
        self.need(60)
        self.head = dict(cells=cells, widths=widths, size=size, bold=True, fill=ACCENT, aligns=aligns, is_head=True)
        self.row(**self.head)

    def end_table(self) -> None:
        self.head = None
        self.y += 10


def summary_pdf(out_path: Path, s: dict, positions: list[dict], job: dict, job_name: str, styles: dict) -> int:
    doc = pymupdf.open()
    names = f"{_set_name(job, 'old')}  →  {_set_name(job, 'new')}"
    pg = Pager(doc, f"lp-spec-qltk · tổng hợp loại căn · job {job_name} · {names}")
    pg.title("TỔNG HỢP LOẠI CĂN — bộ cũ so với bộ mới", 20, 6)
    pg.para(names, 11, False, MUTED)

    # 1. kết luận
    pg.title("1. Kết luận", 14)
    for o, n, lab, text in room_conclusions(s):
        pg.para(f"{lab.upper()}: {o} → {n}.  {text}", 12.5, True, INK, bar=BAD if o != n else ACCENT)
    for w in s["warnings"]:
        pg.para(f"CẢNH BÁO: {w}", 12.5, True, BAD, bar=BAD)
    pg.para(f"Cách đếm: {COUNT_RULE}. Tên đầy đủ chỉ lấy từ tờ điển hình. Dòng / ô nền đỏ = hai bộ khác nhau.", 10, False, MUTED)

    # 2. bảng theo căn
    pg.title("2. Theo CĂN — mỗi dòng một mã, gom theo họ (có dòng cộng họ)", 14)
    widths = [62, 250, 96, 62, 62, 52, 208, 330]
    aligns = ["l", "l", "l", "r", "r", "r", "l", "l"]
    pg.table_head(["Mã", "Tên đầy đủ", "Tờ đặt tên", "Số căn cũ", "Số căn mới", "Chênh", "Các tầng có căn này", "Ghi chú"], widths, aligns)
    label = {"moi_them": "MỚI THÊM", "bi_bo": "BỊ BỎ", "lech": "SỐ CĂN KHÁC", "chi_co_ten": "KHÔNG CÓ TRÊN MẶT BẰNG", "khop": ""}

    def sign(v: int) -> str:
        return f"+{v}" if v > 0 else str(v)

    for g in s["groups"]:
        diff = g["old"] != g["new"]
        on_plan = sum(1 for r in g["rows"] if r["old_total"] or r["new_total"])
        pg.row([f"Họ {g['label']}", f"cộng họ — {on_plan} mã có trên mặt bằng", "", g["old"], g["new"], sign(g["new"] - g["old"]), "", ""],
               widths, bold=True, fill=BAD_TINT if diff else PAPER, aligns=aligns,
               colors=[BAD if diff else None] * len(widths))
        for r in g["rows"]:
            bad = r["status"] in ("moi_them", "bi_bo", "lech")
            note = " · ".join(x for x in (label[r["status"]], "CẦN RÀ" if r["review"] else "", r.get("note") or "") if x)
            src = (r.get("name_sheet") or "") + ("".join(f" ({RELEASE_LABEL[x].lower()})" for x in r["name_release"]))
            fam_color = styles[r["family"]][0]
            pg.row([r["code"], r.get("name") or NO_NAME, src or "—", r["old_total"], r["new_total"], sign(r["delta"]),
                    r["floors_text"] or "—", note or "—"], widths, fill=BAD_TINT if bad else None, aligns=aligns,
                   colors=[BAD if bad else fam_color, None if r.get("name") else MUTED, None, None, None,
                           BAD if r["delta"] else MUTED, None, ACCENT if r["review"] and not bad else None],
                   wrap_cols=(1, 6, 7))
    for x in s["names_without_code"]:
        pg.row(["(không có mã)", x.get("name") or "", x.get("name_sheet") or "—", "—", "—", "—", "—",
                "tên có ở tờ điển hình nhưng không gắn mã nên không đếm được trên mặt bằng"], widths, aligns=aligns,
               colors=[MUTED] + [None] * 7, wrap_cols=(1, 7))
    tot = s["total"]
    pg.row([f"TỔNG", f"{len(s['matrix_codes'])} mã có trên mặt bằng", "", tot["old"], tot["new"], sign(tot["new"] - tot["old"]), "", ""],
           widths, bold=True, fill=PAPER, aligns=aligns)
    pg.end_table()

    # 3. ma trận tầng × mã
    pg.new_page()
    pg.title("3. Theo TẦNG — hàng là tầng, cột là mã căn, ô là số căn bộ mới (ô “cũ→mới” nền đỏ = khác bộ cũ)", 14)
    codes = s["matrix_codes"]
    w_floor, w_tot = 54.0, 44.0
    w_code = (pg.w - 2 * pg.m - w_floor - 2 * w_tot) / max(1, len(codes))
    widths = [w_floor] + [w_code] * len(codes) + [w_tot, w_tot]
    aligns = ["l"] + ["c"] * (len(codes) + 2)
    size = 8.0 if w_code >= 26 else 6.8
    pg.table_head(["Tầng"] + codes + ["Σ cũ", "Σ mới"], widths, aligns, size)
    for f in s["floors"]:
        cells, fills, colors = [f"Tầng {f}"], [PAPER], [None]
        for code in codes:
            o, n = s["matrix"][f][code]
            cells.append(f"{o}→{n}" if o != n else (str(n) if n else "·"))
            fills.append(BAD_TINT if o != n else None)
            colors.append(BAD if o != n else (styles[code_family(code)][0] if n else LINE))
        ft = s["floor_totals"][f]
        cells += [ft["old"], ft["new"]]
        fills += [PAPER, BAD_TINT if ft["old"] != ft["new"] else PAPER]
        colors += [None, BAD if ft["old"] != ft["new"] else None]
        pg.row(cells, widths, size=size, bold=True, aligns=aligns, fills=fills, colors=colors)
    pg.row(["Σ mới"] + [sum(s["matrix"][f][c][1] for f in s["floors"]) for c in codes] + [tot["old"], tot["new"]],
           widths, size=size, bold=True, fill=PAPER, aligns=aligns)
    pg.end_table()
    dashed = [f"họ {fam} vẽ {DASH_LABEL[styles[fam][1]]}" for fam in dict.fromkeys(code_family(c) for c in codes)
              if styles[fam][1]]
    pg.para("Màu chữ theo họ mã, trùng màu khung trên các file tang-<tầng>.pdf"
            + (" (" + ", ".join(dashed) + " để phân biệt khi trùng màu)" if dashed else "")
            + ". Đỏ chỉ dùng cho chỗ hai bộ khác nhau.", 9.5, False, MUTED)

    # 4. kiểm vị trí
    pg.title("4. Kiểm vị trí nhãn mã căn theo tầng (tờ đại diện mỗi bộ)", 14)
    widths = [50, 130, 130, 60, 60, 692]
    aligns = ["l", "l", "l", "r", "r", "l"]
    pg.table_head(["Tầng", "Tờ bộ cũ", "Tờ bộ mới", "Khung cũ", "Khung mới", f"Kết quả so vị trí (ngưỡng dời {MOVE_PT:.0f} pt)"], widths, aligns)
    for p in positions:
        bits = [f"{m['code']} dời {m['dist_pt']:.0f} pt" for m in p["moved"]]
        bits += [f"{m['code']} chỉ bản cũ" for m in p["only_old"]] + [f"{m['code']} chỉ bản mới" for m in p["only_new"]]
        if not p["comparable"]:
            txt, bad = f"không so được vị trí — {p['reason']}" + ("; " + "; ".join(bits) if bits else ""), bool(bits)
        elif bits:
            txt, bad = "; ".join(bits), True
        else:
            txt, bad = (f"{p['n_matched']} / {p['n_new']} nhãn đúng chỗ (lệch trang {p['offset'][0]:+.1f} / {p['offset'][1]:+.1f} pt, "
                        f"{p['n_anchor']} nhãn neo)"), False
        pg.row([f"Tầng {p['floor']}", f"{p['old_sheet']} ({p['old_group']})", f"{p['new_sheet']} ({p['new_group']})",
                p["n_old"], p["n_new"], txt], widths, aligns=aligns, fill=BAD_TINT if bad else None,
               colors=[None] * 5 + [BAD if bad else (MUTED if not p["comparable"] else TAG_INK)], wrap_cols=(5,))
    pg.end_table()
    n = doc.page_count
    doc.set_metadata({"title": "Tổng hợp loại căn — bộ cũ so với bộ mới", "producer": "lp-spec-qltk · to_loai_can.py"})
    fastpdf.searchable(doc)
    doc.save(out_path, garbage=3, deflate=True)
    doc.close()
    return n


# ---------------------------------------------------------------- chạy

def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--job", required=True)
    a = ap.parse_args()
    job_dir = OUT_DIR / a.job
    rs_path = job_dir / "room_schedule.json"
    if rs_path.is_file():                                     # đọc mã căn theo thẻ phòng, cùng tiền tố với thong_ke_can
        import thong_ke_can
        thong_ke_can.ROOM_PREFIX = json.loads(rs_path.read_text(encoding="utf-8")).get("room_prefix", "")
    if not rs_path.is_file():
        print(f"Thiếu {rs_path} — chạy scripts/thong_ke_can.py --job {a.job} trước.", file=sys.stderr)
        return 2
    rs = json.loads(rs_path.read_text(encoding="utf-8"))
    job = json.loads((job_dir / "job.json").read_text(encoding="utf-8"))
    zones = zones_of_project()[0]
    sheets = {s: plan_sheets(inventory.load(job_dir / f"inventory_{s}.json"), zones) for s in ("old", "new")}
    summary = room_summary(rs)
    by_code = {t["code"]: t for t in rs["types"]}
    styles = family_style([code_family(t["code"]) for t in rs["types"]])
    out_dir = job_dir / "pdf_can"
    out_dir.mkdir(exist_ok=True)
    for stale in out_dir.glob("tang-*.pdf"):                 # không để sót file của lần chạy trước
        stale.unlink()

    positions, problems = [], []
    print(f"tầng có căn: {len(summary['floors'])} · tờ mặt bằng{" khu " + ", ".join(sorted(zones)) if any(zones) else ""}: cũ {len(sheets['old'])} · mới {len(sheets['new'])}")
    for floor in summary["floors"]:
        want = {s: {t["code"]: t[f"{s}_by_floor"][floor] for t in rs["types"] if t[f"{s}_by_floor"].get(floor)}
                for s in ("old", "new")}
        pick = choose(floor, sheets, want)
        pos = check_positions(floor, pick)
        out = out_dir / f"tang-{floor}.pdf"
        counts = floor_pdf(out, floor, pick, pos, want, rs["floor_totals"], by_code, styles, job, job_dir)
        pos.update(n_frames_old=counts["old"], n_frames_new=counts["new"], pdf=f"pdf_can/{out.name}")
        positions.append(pos)
        tot = rs["floor_totals"][floor]
        ok = counts["old"] == tot["old"] and counts["new"] == tot["new"]
        if not ok:
            problems.append(f"tầng {floor}: khung cũ {counts['old']} / tổng {tot['old']} · khung mới {counts['new']} / tổng {tot['new']}")
        flag = "" if pos["comparable"] else f"  [không so vị trí: {pos['reason']}]"
        print(f"  tầng {floor:>3}: cũ {pos['old_sheet']:<14} ({pos['old_group']}, {'khớp' if pos['old_exact'] else 'LỆCH'} đa số) "
              f"{counts['old']:>2} khung | mới {pos['new_sheet']:<14} ({pos['new_group']}, {'khớp' if pos['new_exact'] else 'LỆCH'} đa số) "
              f"{counts['new']:>2} khung | dời {len(pos['moved'])} · chỉ cũ {len(pos['only_old'])} · chỉ mới {len(pos['only_new'])}{flag}")
    for lst in sheets.values():                              # cờ tạm trên nhãn không ghi ra JSON
        for sh in lst:
            for lab in sh["labels"]:
                lab.pop("moved", None); lab.pop("lone", None)
    (out_dir / "vi_tri.json").write_text(json.dumps(positions, ensure_ascii=False, indent=1), encoding="utf-8")
    n_pages = summary_pdf(out_dir / "tong-hop-loai-can.pdf", summary, positions, job, job_dir.name, styles)
    print(f"{out_dir}: {len(positions)} file tang-*.pdf · vi_tri.json · tong-hop-loai-can.pdf ({n_pages} trang)")
    print(f"vị trí: dời > {MOVE_PT:.0f} pt: {sum(len(p['moved']) for p in positions)} nhãn · chỉ bản cũ: "
          f"{sum(len(p['only_old']) for p in positions)} · chỉ bản mới: {sum(len(p['only_new']) for p in positions)} · "
          f"tầng không so được vị trí: {sum(1 for p in positions if not p['comparable'])}")
    if problems:
        print("CẢNH BÁO — số khung tô khác tổng số căn của room_schedule.json:")
        for p in problems:
            print("   ", p)
        return 3                                              # có sản phẩm, nhưng số khung lệch số đếm
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
