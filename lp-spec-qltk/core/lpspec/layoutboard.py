"""BẢNG LAYOUT LOẠI CĂN theo tầng — hai mặt bằng đặt cạnh nhau: bản CŨ | bản MỚI theo đợt phát hành.

    CŨ   bản phát hành đầu (mặt bằng ghi số phòng + diện tích)
    MỚI  bộ phát hành mới (mặt bằng ghi mã căn; tên căn lấy từ tờ điển hình)

Mỗi trang (một nhóm tầng) có: hai mặt bằng cùng vùng cắt · mỗi căn một KHUNG tại vị trí thẻ của nó và một NHÃN
chữ to vẽ lại từ chữ đọc trên chính bản vẽ đó · BẢNG THỐNG KÊ TẦNG (cũ bao nhiêu căn, mới bao nhiêu căn, thuộc
loại nào) · bảng đối chiếu từng phòng. Trang đầu là bảng thống kê mọi tầng.

Có <job>/tinh_trang.json (drawstatus.py) thì ghép thêm trang tình trạng thiếu / đủ từng hệ và layout chỗ sai khác (statusboard.py).

Đầu vào: <job>/loai_can_goc.json (scripts/doi_chieu_loai_can.py).
Đầu ra:  <job>/bang-layout-loai-can.pdf · <job>/pdf_layout/tang-<tầng>.pdf|png · <job>/pdf_layout/thong_ke.json

Khung là khung quanh THẺ phòng / NHÃN mã căn (toạ độ đọc từ bản vẽ), không phải ranh tường của căn.
Loại căn của bản cũ: lấy `orig` đã xác nhận bằng hình vẽ (loai_goc_xac_nhan.json); phòng chưa xác nhận thì suy theo mã X
đứng cùng chỗ ở bộ sau. NHÃN trên bản cũ là TÊN LOẠI, không phải số phòng.
"""
from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path

import pymupdf

from . import fastpdf

INK, DIM, LINE, PAPER, ACC = (0.04, 0.145, 0.25), (0.36, 0.40, 0.58), (0.835, 0.875, 0.925), (0.97, 0.98, 0.99), (0.043, 0.31, 0.85)
BAD, GOOD = (0.816, 0.0, 0.0), (0.243, 0.537, 0.078)
PALETTE = [(0.043, 0.31, 0.85), (0.243, 0.537, 0.078), (0.616, 0.608, 0.961), (0.04, 0.145, 0.25), (0.357, 0.608, 0.961),
           (0.075, 0.275, 0.067), (0.588, 0.878, 0.447), (0.36, 0.40, 0.58)]          # chỉ dùng bảng màu Blue Web
UNKNOWN = "(mã không truy về loại gốc)"
GONE = "(không còn nhãn mã căn)"
W, M, GAP = 2338.0, 24.0, 26.0
PW, PH, GUT = (W - 2 * M - GAP) / 2, 800.0, 215.0
HEAD, ROW = 84.0, 16.0
_F = {False: Path(r"C:\Windows\Fonts\arial.ttf"), True: Path(r"C:\Windows\Fonts\arialbd.ttf")}
_M = {b: pymupdf.Font(fontfile=str(p)) if p.is_file() else pymupdf.Font("helv") for b, p in _F.items()}


def _tw(s: str, size: float, bold: bool = False) -> float:
    return _M[bold].text_length(s, fontsize=size)


def _put(page, x, y, s, size, bold=False, color=INK):
    kw = {"fontname": "lpb" if bold else "lpr", "fontfile": str(_F[bold])} if _F[bold].is_file() else {"fontname": "helv"}
    page.insert_text((x, y), s, fontsize=size, color=color, **kw)


def _fit(s: str, size: float, width: float, bold: bool = False) -> str:
    if _tw(s, size, bold) <= width:
        return s
    while s and _tw(s + "…", size, bold) > width:
        s = s[:-1]
    return s + "…"


def _floors_label(floors: list[str]) -> str:
    n = sorted(int(f) for f in floors if f.isdigit())
    return (f"{n[0]}–{n[-1]}" if len(n) > 1 else str(n[0])) if n else ", ".join(floors)


def _release(path: str) -> str:
    """'...\\02. Thiết kế cũ 30_7_26\\PDF' -> '30/7/2026' (ngày ghi trong tên thư mục bộ phát hành)."""
    m = re.search(r"(\d{1,2})[_.\-](\d{1,2})[_.\-](\d{2,4})", str(path))
    return f"{int(m.group(1))}/{int(m.group(2))}/{('20' + m.group(3))[-4:]}" if m else ""


def _open_page(path: Path, page_no: int = 0):
    doc = pymupdf.open(path)
    if doc[page_no].rotation:
        doc[page_no].remove_rotation()
    return doc


def _clip_of(boxes, page_w, page_h, pad_x=46.0, pad_y=70.0):
    r = pymupdf.Rect(max(min(b[0] for b in boxes) - pad_x, 0), max(min(b[1] for b in boxes) - pad_y, 0),
                     min(max(b[2] for b in boxes) + pad_x, page_w), min(max(b[3] for b in boxes) + pad_y, page_h))
    want = (PW - 2 * GUT) / PH                               # nới cho đúng tỉ lệ ô để hình không bị bé đi
    if r.width / r.height < want:
        d = (r.height * want - r.width) / 2
        r = pymupdf.Rect(max(r.x0 - d, 0), r.y0, min(r.x1 + d, page_w), r.y1)
    return r


def _panel(out, origin, src_doc, src_page_no, clip, marks, title, note=""):
    """Một ô mặt bằng: hình gốc (giữ vector) trong vùng `clip`, khung + nhãn chữ to cho từng mục của `marks`."""
    ox, oy = origin
    out.draw_rect(pymupdf.Rect(ox, oy, ox + PW, oy + PH), color=LINE, width=0.8)
    _put(out, ox, oy - 8, title, 13, True, ACC)
    if note:
        _put(out, ox + _tw(title, 13, True) + 12, oy - 8, note, 10, False, BAD)
    if src_doc is None or not marks:
        _put(out, ox + 14, oy + 28, "Không có tờ cùng số hiệu ở bộ này." if src_doc is None else "Tờ này không có nhãn mã căn.", 11, False, DIM)
        return
    k = min((PW - 2 * GUT) / clip.width, PH / clip.height)
    w, h = clip.width * k, clip.height * k
    tx, ty = ox + (PW - w) / 2, oy + (PH - h) / 2
    out.show_pdf_page(pymupdf.Rect(tx, ty, tx + w, ty + h), src_doc, src_page_no, clip=clip)
    mid = (clip.x0 + clip.x1) / 2
    placed = {"L": [], "R": []}
    for m in sorted(marks, key=lambda m: m["box"][1]):
        b = m["box"]
        x0, y0 = tx + (b[0] - clip.x0) * k, ty + (b[1] - clip.y0) * k
        x1, y1 = tx + (b[2] - clip.x0) * k, ty + (b[3] - clip.y0) * k
        out.draw_rect(pymupdf.Rect(x0, y0, x1, y1), color=m["color"], width=2.0, dashes="[4 3] 0" if m.get("dashed") else None)
        side = "L" if (b[0] + b[2]) / 2 < mid else "R"
        t1, t2 = m["text"], m.get("sub", "")
        head = _tw(t1 + "  ", 12, True) if t2 else _tw(t1, 12, True)
        lw = min(head + (_tw(t2, 10) if t2 else 0) + 14, (x0 - ox - 8) if side == "L" else (ox + PW - x1 - 8))
        ly = (y0 + y1) / 2 - 8.5
        for py in placed[side]:                              # không để hai nhãn đè nhau: đẩy xuống
            if abs(py - ly) < 18.5:
                ly = py + 18.5
        placed[side].append(ly)
        lx = x0 - 7 - lw if side == "L" else x1 + 7
        box = pymupdf.Rect(lx, ly, lx + lw, ly + 17)
        out.draw_line((x0 if side == "L" else x1, (y0 + y1) / 2), (box.x1 if side == "L" else box.x0, ly + 8.5), color=m["color"], width=1.0)
        out.draw_rect(box, color=m["color"], fill=(1, 1, 1), width=1.2)
        _put(out, lx + 6, ly + 12.5, t1, 12, True, m["color"])
        if t2:
            _put(out, lx + 6 + head, ly + 12.2, _fit(t2, 10, lw - 11 - head), 10, False, INK)


def _table(pg, x, y, cols, rows, width, size=10.0):
    """Bảng đơn giản. cols = [(tên, rộng)] (rộng 0 = phần còn lại); ô = chữ | (chữ, đậm, màu) | {"color"} (ô màu). Trả y sau bảng."""
    xs, cx = [], x
    for _, w in cols:
        xs.append(cx)
        cx += w
    pg.draw_rect(pymupdf.Rect(x, y - 12, x + width, y + 5), color=None, fill=ACC)
    for (t, _), cx in zip(cols, xs):
        _put(pg, cx + 4, y, t, size, True, (1, 1, 1))
    y += ROW + 2
    for row in rows:
        for (_, w), cx, cell in zip(cols, xs, row):
            if cell is None:
                continue
            if isinstance(cell, dict):
                pg.draw_rect(pymupdf.Rect(cx + 3, y - 9, cx + 14, y + 1), color=cell["color"],
                             fill=None if cell.get("dashed") else cell["color"], width=1.2)
                continue
            t, bold, color = cell if isinstance(cell, tuple) else (cell, False, INK)
            _put(pg, cx + 4, y, _fit(str(t), size, (w or (x + width - cx)) - 8, bold), size, bold, color)
        pg.draw_line((x, y + 5), (x + width, y + 5), color=LINE, width=0.5)
        y += ROW
    return y


def _codes(counter) -> str:
    return " · ".join(f"{c}{' ×' + str(n) if n > 1 else ''}" for c, n in sorted(counter.items()))


def build(job_dir: Path) -> dict:
    job_dir = Path(job_dir)
    data = json.loads((job_dir / "loai_can_goc.json").read_text(encoding="utf-8"))
    ps = data.get("plans_lan0")
    if not ps:
        raise RuntimeError("loai_can_goc.json chưa có mặt bằng bản cũ — chạy doi_chieu_loai_can.py với --goc-mat-bang")
    meta = json.loads((job_dir / "job.json").read_text(encoding="utf-8"))
    rs = json.loads((job_dir / "room_schedule.json").read_text(encoding="utf-8"))
    names = {t["code"]: t.get("name") or "" for t in rs["types"]}
    for r in data.get("rename", []):                         # mã chưa có tên: theo bảng đổi tên của đơn vị thiết kế
        if not names.get(r["new_code"]):
            names[r["new_code"]] = f"dùng hình của {r['old_name']}"
    orig_of = {t["code"]: r["name"] for r in data["rows"] for t in r["now"]}
    order = [r["name"] for r in data["rows"]] + [UNKNOWN, GONE]
    color = {o: PALETTE[i % len(PALETTE)] for i, o in enumerate(order)}
    color[GONE] = BAD

    code_of_orig = {r["name"]: r["code"] for r in data["rows"]}

    def short(o):                                            # tên ngắn của loại gốc, viết như bản vẽ: K · DK · S1 · SK-1 · PS
        if o in (UNKNOWN, GONE):
            return "Khác" if o == UNKNOWN else "Mất nhãn"
        m = re.search(r"\b([A-Z]{1,3})\s*-\s*(\d)$", o)
        if m:
            return f"{m.group(1)}-{m.group(2)}"
        return code_of_orig.get(o) or ("RC" if o.startswith("RC ") else "".join(w[0] for w in re.findall(r"[A-Z]+", o)))

    def style(code):
        o = orig_of.get(code, UNKNOWN) if code else GONE
        return o, color[o], (o in (UNKNOWN, GONE))

    m = re.match(r"D:(\d{4})(\d{2})(\d{2})", ps.get("created") or "")
    old_tag = f"CŨ · phát hành {int(m.group(3))}/{int(m.group(2))}/{m.group(1)}" if m else "CŨ · bản phát hành đầu"
    new_tag = f"MỚI · phát hành {_release(meta['new'])}" if _release(meta["new"]) else "MỚI"
    mid_date = _release(meta["old"])
    ft = rs.get("floor_totals", {})
    out_dir = job_dir / "pdf_layout"
    out_dir.mkdir(exist_ok=True)
    src0 = Path(ps["source"])
    pages, stats, index = pymupdf.open(), [], []

    for s in ps["sheets"]:
        rooms = s["rooms"]
        if not rooms:
            continue
        label = _floors_label(s["floors"])
        differs = bool(s.get("new_layout_differs")) or not s.get("new_rel")
        new_labs = s.get("new_labs") or []
        d0 = _open_page(src0, s["page"])
        d1 = _open_page(Path(meta["new"]) / s["new_rel"]) if s.get("new_rel") else None

        def orig_at(r):                                      # loại của phòng ở bản cũ: đã xác nhận bằng hình > suy theo mã cùng chỗ
            return r.get("orig") or style(code_of(r))[0]

        def code_of(r, differs=differs):                      # mã bản mới tại vị trí phòng; tờ mới vẽ lại thì lấy theo bộ giữa
            return r.get("old_code") if differs else r.get("new_code")
        m0 = []
        for r in rooms:
            o = orig_at(r)
            m0.append({"box": [r["x"] - 54, r["y"] - 13, r["x"] + 54, r["y"] + 31], "text": short(o), "sub": o if short(o) != o else "",
                       "color": color[o], "dashed": o in (UNKNOWN, GONE) or bool(r.get("untagged"))})
        m1 = []
        for lab in new_labs:
            _, col, dash = style(lab["code"])
            m1.append({"box": [lab["x"] - 52, lab["y"] - 12, lab["x"] + 20, lab["y"] + 12], "text": lab["code"],
                       "sub": names.get(lab["code"], ""), "color": col, "dashed": dash})

        # ---- thống kê tầng theo loại căn gốc
        # số căn bản MỚI lấy theo đa số tờ các bộ môn (room_schedule); tờ đang hiển thị có thể in thiếu nhãn
        sheet_c = Counter(lab["code"] for lab in new_labs)
        offs = [Counter({t["code"]: t["new_by_floor"][f] for t in rs["types"] if t.get("new_by_floor", {}).get(f)}) for f in s["floors"]]
        official = offs[0] if offs and sum(offs[0].values()) and all(o == offs[0] for o in offs) else sheet_c
        missing = official - sheet_c
        groups = {o: {"old": [], "new": Counter()} for o in order}
        for r in rooms:
            groups[orig_at(r)]["old"].append(r["no"] or "(không in thẻ)")
        for code, k in official.items():
            groups[style(code)[0]]["new"][code] += k
        groups = {o: g for o, g in groups.items() if g["old"] or g["new"]}
        n_old, n_new, n_sheet = len(rooms), sum(official.values()), len(new_labs)
        maj = n_new

        def codes_txt(counter, missing=missing):
            return " · ".join(f"{c}{'*' if c in missing else ''}{' ×' + str(k) if k > 1 else ''}" for c, k in sorted(counter.items()))
        stats.append({"label": label, "floors": s["floors"], "old_sheet": s["number"], "new_sheet": s.get("new_file", ""),
                      "n_old": n_old, "n_new": n_new, "n_new_on_sheet": n_sheet, "missing_on_sheet": dict(missing),
                      "new_layout_differs": bool(s.get("new_layout_differs")),
                      "by_type": [{"orig": o, "old": len(g["old"]), "old_rooms": g["old"], "new": sum(g["new"].values()),
                                   "new_codes": dict(sorted(g["new"].items()))} for o, g in groups.items()],
                      "new_codes": dict(sorted(official.items())), "new_codes_txt": codes_txt(official)})

        # ---- trang
        extra = ([] if differs else (s.get("new_only") or [])) + [c for c in missing if c not in (s.get("new_only") or []) and not any(r.get("untagged") and code_of(r) == c for r in rooms)]
        H = HEAD + PH + 40 + 56 + (len(groups) + 2) * ROW + 48 + (len(rooms) + len(extra) + 2) * ROW + 50
        pg = pages.new_page(width=W, height=H)
        pg.draw_rect(pymupdf.Rect(0, 0, W, 56), color=None, fill=PAPER)
        _put(pg, M, 27, f"TẦNG {label} — bảng layout loại căn: bản cũ | bản mới", 19, True)
        _put(pg, M, 46, "Khung = vị trí thẻ phòng / nhãn mã căn trên bản vẽ · trái: LOẠI CĂN theo 6.TYPICAL đánh lên mặt bằng cũ · phải: loại mới (mã căn bộ mới) · "
                        "viền nét đứt = căn không có thẻ trên tờ. Mặt bằng cũ không in tên loại; căn cứ gán từng căn ở bảng dưới.", 10.5, False, DIM)
        clip = _clip_of([x["box"] for x in m0] + ([x["box"] for x in m1] if not differs else []), s["w"], s["h"])
        _panel(pg, (M, HEAD), d0, s["page"], clip, m0, f"{old_tag} · tờ {s['number']} · {n_old} căn")
        clip1 = clip
        if differs and d1 is not None and m1:
            clip1 = _clip_of([x["box"] for x in m1], d1[0].rect.width, d1[0].rect.height)
        _panel(pg, (M + PW + GAP, HEAD), d1, 0, clip1, m1, f"{new_tag} · tờ {Path(s.get('new_file', '')).stem[:36]} · " + (f"{n_new} căn" if n_sheet == n_new else f"{n_sheet} nhãn trên tờ này (bộ mới: {n_new} căn)"),
               "tờ vẽ lại khác bố cục — vị trí không gióng được với bản cũ" if s.get("new_layout_differs") else "")

        y = HEAD + PH + 40
        delta = n_new - n_old
        head = f"BẢNG THỐNG KÊ TẦNG {label}:  CŨ {n_old} căn  →  MỚI {n_new} căn   "
        _put(pg, M, y, head, 16, True)
        _put(pg, M + _tw(head, 16, True), y, "không đổi số căn" if not delta else f"{'tăng' if delta > 0 else 'giảm'} {abs(delta)} căn",
             14, True, GOOD if not delta else BAD)
        if len(s["floors"]) > 1:
            _put(pg, M, y + 17, f"Áp dụng cho từng tầng trong {len(s['floors'])} tầng {label}.", 10, False, DIM)
        if missing:
            _put(pg, M + 420, y + 17, f"* {', '.join(sorted(missing))}: tờ {Path(s.get('new_file', '')).stem} không in nhãn này — số căn lấy theo đa số tờ các bộ môn khác của bộ mới.",
                 10, False, BAD)
        y += 42
        rows = []
        for o, g in groups.items():
            d = sum(g["new"].values()) - len(g["old"])
            rows.append([{"color": color[o], "dashed": o in (UNKNOWN, GONE)}, (o, True, INK), (str(len(g["old"])), True, INK),
                         ", ".join(g["old"]), (str(sum(g["new"].values())), True, INK), codes_txt(g["new"]) or "—",
                         " · ".join(dict.fromkeys(names.get(c, "") for c in sorted(g["new"]) if names.get(c))),
                         ("=" if not d else f"{d:+d}", bool(d), BAD if d else DIM)])
        rows.append([None, ("TỔNG", True, INK), (str(n_old), True, INK), "", (str(n_new), True, INK), "", "",
                     ("=" if not delta else f"{delta:+d}", True, BAD if delta else DIM)])
        y = _table(pg, M, y, [("", 20), ("Loại căn cũ", 290), ("CŨ: số căn", 92), ("Thẻ phòng ở bản cũ", 400), ("MỚI: số căn", 98),
                              ("Mã căn ở bản mới", 320), ("Tên căn ở bản mới", 1010), ("Chênh", 0)], rows, W - 2 * M, 10.5)

        y += 30
        _put(pg, M, y, "Từng căn: loại cũ → loại mới", 13, True)
        y += 22
        prow = []
        for r in rooms:
            code = code_of(r)
            o = orig_at(r)
            col, dash, now = color[o], o in (UNKNOWN, GONE), style(code)[0]
            swap = bool(code) and now not in (o, UNKNOWN, GONE)
            mid_code = r.get("old_code") or "—"
            note = ("bản mới không còn nhãn mã căn tại vị trí này" if not code else
                    f"mã lấy theo bộ {mid_date}: tờ bộ mới vẽ lại, không gióng được vị trí" if differs else
                    f"bộ {mid_date} ghi {mid_code}" if mid_code != code else "")
            how = r.get("orig_how") or ("suy theo mã cùng vị trí" if o not in (UNKNOWN, GONE) else "")
            if swap:
                note = f"ĐỔI LOẠI {short(o)} → {short(now)}" + (f" · {note}" if note else "")
            prow.append([{"color": col, "dashed": dash}, (o, True, INK), (code or "—", True, BAD if swap or not code else col),
                         names.get(code or "", ""), r["area"], r["no"] or "không in thẻ", how, (note, True, BAD)])
        for c in extra:
            o, col, dash = style(c)
            prow.append([{"color": col, "dashed": dash}, ("—", True, INK), (c, True, col), names.get(c, ""), "", "", "",
                         ("chỉ có trên tờ các bộ môn khác của bộ mới, không in trên tờ này" if c in missing
                          else "bản mới có nhãn, bản cũ không có phòng tại vị trí này", False, BAD)])
        _table(pg, M, y, [("", 20), ("LOẠI CŨ (6.TYPICAL)", 270), ("LOẠI MỚI", 90), ("Tên loại mới", 330), ("Diện tích cũ", 100), ("Thẻ phòng cũ", 110),
                          ("Căn cứ gán loại cũ", 740), ("Ghi chú", 0)], prow, W - 2 * M)
        one = pymupdf.open()
        one.insert_pdf(pages, from_page=len(pages) - 1, to_page=len(pages) - 1)
        name = "tang-" + re.sub(r"[^0-9A-Za-z]+", "-", label)
        fastpdf.searchable(one)
        one.save(out_dir / f"{name}.pdf", garbage=3, deflate=True)
        one[0].get_pixmap(matrix=pymupdf.Matrix(2200 / W, 2200 / W)).save(out_dir / f"{name}.png")
        one.close()
        index.append({"floors": s["floors"], "label": label, "sheet": s["number"], "pdf": f"pdf_layout/{name}.pdf",
                      "png": f"pdf_layout/{name}.png", "n_cu": n_old, "n_moi": n_new, "n_moi_tren_to": n_sheet})

    # ---- trang đầu: thống kê mọi tầng
    fams = [o for o in order if any(o == b["orig"] for st in stats for b in st["by_type"])]

    cover = pymupdf.open()
    live = {r["name"]: [t for t in r["now"] if t["new"]] for r in data["rows"]}
    n_live = sum(len(v) for v in live.values()) + sum(1 for t in data.get("not_in_original", []) if t["new"])
    has_status = (job_dir / "tinh_trang.json").is_file()
    pg = cover.new_page(width=W, height=150 + (len(stats) + 3) * ROW + 100 + (len(live) + 8) * ROW + (420 if has_status else 0))
    pg.draw_rect(pymupdf.Rect(0, 0, W, 56), color=None, fill=PAPER)
    _put(pg, M, 27, f"{len(live)} LOẠI CĂN CŨ → {n_live} LOẠI MỚI: phát sinh thêm {n_live - len(live)} loại", 19, True)
    _put(pg, M, 46, f"{old_tag}: mặt bằng {ps['file']} ({ps['room_prefix']}xx = số phòng).   {new_tag}: số căn theo đa số tờ mặt bằng các bộ môn.   "
                    "Số ở mỗi dòng là của MỘT tầng trong nhóm; dòng TỔNG đã nhân số tầng.", 10.5, False, DIM)
    cols = [("Tầng", 80), ("Số tầng", 62), ("Tờ cũ", 150), ("Tờ mới", 124), ("CŨ: căn", 76), ("MỚI: căn", 84), ("Chênh", 60)] \
        + [(f"{short(o)} cũ→mới", 104) for o in fams] + [("Mã căn ở bản mới (mỗi tầng)", 0)]
    rows, tot_o, tot_n = [], 0, 0
    tot_f = {o: [0, 0] for o in fams}
    for st in stats:
        nf, d = len(st["floors"]), st["n_new"] - st["n_old"]
        tot_o += st["n_old"] * nf
        tot_n += st["n_new"] * nf
        by = {b["orig"]: b for b in st["by_type"]}
        cells = []
        for o in fams:
            a, c = (by[o]["old"], by[o]["new"]) if o in by else (0, 0)
            tot_f[o][0] += a * nf
            tot_f[o][1] += c * nf
            cells.append((f"{a} → {c}" if (a or c) else "·", a != c, BAD if a != c else (INK if (a or c) else DIM)))
        rows.append([(st["label"], True, INK), str(nf), st["old_sheet"], Path(st["new_sheet"]).stem, (str(st["n_old"]), True, INK),
                     (str(st["n_new"]), True, INK), ("=" if not d else f"{d:+d}", bool(d), BAD if d else DIM), *cells,
                     st["new_codes_txt"] + (f"   (* không in trên tờ này: {', '.join(sorted(st['missing_on_sheet']))})"
                                             if st["missing_on_sheet"] else "")])
    rows.append([("TỔNG", True, INK), str(sum(len(st["floors"]) for st in stats)), "", "", (str(tot_o), True, INK), (str(tot_n), True, INK),
                 ("=" if tot_n == tot_o else f"{tot_n - tot_o:+d}", True, BAD if tot_n != tot_o else DIM),
                 *[(f"{a} → {c}", True, BAD if a != c else INK) for a, c in (tot_f[o] for o in fams)], ""])
    split = [[(str(i), False, DIM), (name, True, INK), (str(tot_f.get(name, [0, 0])[0]), True, INK), (str(len(ts)), True, INK),
              (f"+{len(ts) - 1}" if len(ts) > 1 else "0", True, ACC if len(ts) > 1 else DIM),
              " · ".join(f"{t['code']} ({t['new']})" for t in ts) or "không còn"] for i, (name, ts) in enumerate(live.items(), 1)]
    rest = [t for t in data.get("not_in_original", []) if t["new"]]
    if rest:
        split.append(["", (UNKNOWN, True, BAD), "", (str(len(rest)), True, INK), (f"+{len(rest)}", True, BAD), " · ".join(f"{t['code']} ({t['new']})" for t in rest)])
    split.append(["", ("TỔNG", True, INK), (str(tot_o), True, INK), (str(n_live), True, INK), (f"+{n_live - len(live)}", True, ACC),
                  f"{tot_n} căn. Số trong ngoặc = số căn của loại mới đó."])
    if has_status:
        from . import statusboard as sb                      # statusboard dùng lại các hàm vẽ ở đây nên chỉ nạp khi cần
        codes = sb.by_code(job_dir)
        y = sb.cover_table(pg, 74, split, codes) + 40
    else:
        y = _table(pg, M, 92, [("", 26), ("LOẠI CŨ (6.TYPICAL)", 330), ("Số căn cũ", 90), ("Thành mấy loại mới", 150), ("Phát sinh", 90),
                               ("LOẠI MỚI (số căn)", 0)], split, W - 2 * M, 11) + 34
    _put(pg, M, y - 16, "Theo từng tầng", 14, True)
    y = _table(pg, M, y + 8, cols, rows, W - 2 * M, 10.5) + 18
    for i, o in enumerate(fams):
        x, yy = M + (i % 4) * 560, y + (i // 4) * 16
        pg.draw_rect(pymupdf.Rect(x, yy - 9, x + 11, yy + 1), color=color[o], fill=None if o in (UNKNOWN, GONE) else color[o], width=1.2)
        _put(pg, x + 17, yy, f"{short(o)} = {o}", 10, False, INK)
    _put(pg, M, y + 16 * ((len(fams) + 3) // 4) + 12,
         "Cột theo loại: số căn bản cũ → số căn bản mới của loại đó trên MỘT tầng. Loại của bản cũ gán theo hình vẽ của phòng "
         "so với 6.TYPICAL. \"Mất nhãn\" = phòng cũ mà bộ sau không còn nhãn mã căn tại vị trí đó.", 10, False, DIM)
    pg.set_cropbox(pymupdf.Rect(0, 0, W, min(y + 16 * ((len(fams) + 3) // 4) + 34, pg.rect.height)))
    tables, layouts = sb.build(job_dir, codes=codes) if has_status else (None, None)
    if has_status:
        cover.insert_pdf(tables)
    cover.insert_pdf(pages)
    if has_status:
        cover.insert_pdf(layouts)
    fastpdf.searchable(cover)
    cover.save(job_dir / "bang-layout-loai-can.pdf", garbage=4 if has_status else 3, deflate=True)
    cover[0].get_pixmap(matrix=pymupdf.Matrix(2200 / W, 2200 / W)).save(out_dir / "thong-ke-moi-tang.png")
    n = len(cover)
    cover.close()
    pages.close()
    (out_dir / "index.json").write_text(json.dumps(index, ensure_ascii=False, indent=1), encoding="utf-8")
    (out_dir / "thong_ke.json").write_text(json.dumps({"old_tag": old_tag, "new_tag": new_tag, "total_old": tot_o, "total_new": tot_n,
                                                       "floors": stats}, ensure_ascii=False, indent=1), encoding="utf-8")
    return {"pages": n, "pdf": "bang-layout-loai-can.pdf", "boards": index, "cover_png": "pdf_layout/thong-ke-moi-tang.png",
            "total_old": tot_o, "total_new": tot_n, "old_tag": old_tag, "new_tag": new_tag}
