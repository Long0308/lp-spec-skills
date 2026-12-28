# -*- coding: utf-8 -*-
"""ĐÁNH DẤU THỐNG NHẤT — một lõi cho mọi bộ môn (kiến trúc, kết cấu, cơ điện): số tròn nền đặc chữ trắng · khung hoặc mây quanh
vùng đổi · nhãn ngắn có đường dẫn · dòng bảng kê cùng số cùng màu · vùng nhìn khi phóng tới một điểm trên bản cũ và bản mới.

Màu lấy từ MỘT bảng: `profiles/tokens.json › marker` (hồ sơ dự án `du-an.json › marker` ghi đè từng khoá, biến môi trường
`LPSPEC_MARKER` chứa JSON ghi đè tiếp, tham số `over` ghi đè sau cùng). Mặc định số tròn đỏ `#D00000` cho mọi điểm; khung và mây
theo loại thay đổi (`types`), bộ môn nào muốn chia theo hệ thì khai `systems` và đặt `scheme.<bộ môn> = "systems"`.

Hàm thuần — nhận dữ liệu, trả dữ liệu, không mở tệp, không phụ thuộc bộ môn:
    palette(over=None) -> dict                                       bảng màu đã gộp: badge · types · text · systems · scheme · pale
    colors(kind, system=None, discipline=None, over=None) -> dict    {"frame", "text", "badge_fill", "badge_text", "pale"} mã hex của một loại điểm
    rgb(hex) -> (r, g, b) 0..1 · rgb255(hex) -> (R, G, B) 0..255 · pale(hex, mix=0.92) -> hex pha trắng
    view_of_point(point, page_old, page_new, pad=0.35, min_size=220.0) -> {"old": [x0,y0,x1,y1] | None, "new": [...] | None}
    fit_view(view, pane_w, pane_h, max_scale=8.0) -> (scale, tx, ty)   đặt một vùng nhìn (pt) vào một khung (px); trang HTML tính đúng công thức này
    viewport(scale, tx, ty, pane_w, pane_h) -> [x0,y0,x1,y1]           phần tờ (pt) đang thấy trong khung
    contains(outer, inner, tol=0.5) -> bool · union(boxes) -> [x0,y0,x1,y1]
    badge_spot(rect, size, taken, bounds) -> [x0,y0,x1,y1]             chỗ đặt số tròn ở góc khung, tránh chỗ đã chiếm, luôn nằm trong bounds
    label_spot(rect, w, h, taken, bounds, gap=9.0) -> [x0,y0,x1,y1] | None
    leader_of(label, frame, gap=9.0) -> [[x1,y1],[x2,y2]] | None       đường dẫn nhãn -> khung khi nhãn đứng xa khung
    sidecar(sheets, over=None) -> dict                                 toạ độ + vùng nhìn từng điểm cho trang HTML (từ kien-truc.json › sheets)
Bộ vẽ mỏng (gọi hàm thuần rồi vẽ; mọi thứ trên PDF là CHÚ THÍCH sửa được):
    pdf_frame(page, rect, color, *, width=1.4, clouds=2, content="", subject="") -> Annot          Polygon viền mây (clouds=0: khung thẳng)
    pdf_badge(page, rect, no, fill, text=(1,1,1), font_xref=None) -> Annot                          Circle nền đặc, con số ghi trong appearance stream
    pdf_label(page, rect, no, text, color, font, taken, bounds, size, *, leader=True) -> Annot      FreeText "no · text" + Line dẫn khi xa
    pdf_mark(page, rect, no, kind, text, font, taken, bounds, *, size, ...) -> dict                 cả ba thứ trên cho một điểm, màu theo `colors`
    pil_frame · pil_dashed · pil_badge · pil_callout                                                 bản PIL cho ảnh thẻ (cards)
Số tròn là một chú thích Circle, KHÔNG thêm FreeText: cổng `cong/kiem_may.py` M3 đòi số FreeText = số Polygon trên trang mây.
"""
from __future__ import annotations

import json
import os
import re

from .config import tokens

DEFAULT = {
    "badge": {"fill": "#D00000", "text": "#FFFFFF", "mode": "fixed"},        # mode: fixed (mọi số tròn một màu) | by_type (theo màu khung)
    "types": {"sua": "#0B4FD9", "them": "#3E8914", "bo": "#D00000", "net": "#9D9BF5", "may": "#134611"},
    "text": {"net": "#4A47C9"},                                                # chữ nhãn: tím nhạt khó đọc trên nền trắng nên đậm hơn khung
    "systems": {},                                                             # cơ điện: mã hệ -> màu khung; dùng khi scheme của bộ môn là "systems"
    "scheme": {"kien_truc": "types", "ket_cau": "types", "co_dien": "types"},
    "pale": 0.92,                                                              # nền ô ghi chú = màu khung pha trắng theo tỉ lệ này
}
ENV = "LPSPEC_MARKER"
_HEX = re.compile(r"^#[0-9A-Fa-f]{6}$")


# ------------------------------------------------------------------ 1. bảng màu

def _merge(base: dict, over: dict) -> dict:
    out = dict(base)
    for k, v in (over or {}).items():
        out[k] = _merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


def palette(over: dict | None = None) -> dict:
    """Bảng màu đã gộp theo thứ tự: mặc định < tokens.json › marker (đã gộp du-an.json) < env LPSPEC_MARKER (JSON) < over. Màu sai dạng #RRGGBB thì báo lỗi ngay."""
    p = _merge(DEFAULT, (tokens().get("marker") or {}))
    env = os.environ.get(ENV) or ""
    if env:
        p = _merge(p, json.loads(env))
    p = _merge(p, over or {})
    bad = [f"{k}.{a}={v!r}" for k in ("types", "text", "systems") for a, v in p[k].items() if not (isinstance(v, str) and _HEX.match(v))]
    bad += [f"badge.{a}={p['badge'][a]!r}" for a in ("fill", "text") if not _HEX.match(str(p["badge"][a]))]
    if bad:
        raise ValueError("marker: màu phải là #RRGGBB: " + ", ".join(bad))
    return p


def rgb(h: str) -> tuple:
    return tuple(int(h[i:i + 2], 16) / 255 for i in (1, 3, 5))


def rgb255(h: str) -> tuple:
    return tuple(int(h[i:i + 2], 16) for i in (1, 3, 5))


def pale(h: str, mix: float = 0.92) -> str:
    return "#" + "".join(f"{round(c + (255 - c) * mix):02X}" for c in rgb255(h))


def colors(kind: str, system: str | None = None, discipline: str | None = None, over: dict | None = None) -> dict:
    """Màu của một điểm: khung theo loại (hoặc theo hệ nếu bộ môn chọn scheme "systems" và hệ có trong bảng), chữ nhãn, số tròn, nền ô."""
    p = palette(over)
    frame = None
    if system and p["scheme"].get(discipline or "", "types") == "systems":
        frame = p["systems"].get(system)
    frame = frame or p["types"].get(kind) or p["types"]["sua"]
    return {"frame": frame, "text": p["text"].get(kind, frame), "badge_fill": frame if p["badge"]["mode"] == "by_type" else p["badge"]["fill"],
            "badge_text": p["badge"]["text"], "pale": pale(frame, p["pale"])}


# ------------------------------------------------------------------ 2. hình học thuần

def union(boxes: list) -> list:
    """Hợp của các hộp [x0,y0,x1,y1]."""
    b = list(boxes[0])
    for o in boxes[1:]:
        b = [min(b[0], o[0]), min(b[1], o[1]), max(b[2], o[2]), max(b[3], o[3])]
    return b


def _meets(a, b) -> bool:
    return not (a[2] < b[0] or b[2] < a[0] or a[3] < b[1] or b[3] < a[1])


def _inside(a, bounds) -> bool:
    return a[0] >= bounds[0] and a[1] >= bounds[1] and a[2] <= bounds[2] and a[3] <= bounds[3]


def view_of_point(point: dict, page_old: tuple | None, page_new: tuple | None, pad: float = 0.35, min_size: float = 220.0) -> dict:
    """Vùng nhìn của một điểm trên hai bản, cùng kích thước để hai khung cùng tỉ lệ: hợp các mây (hay khung) của điểm, nới `pad` lần cạnh lớn,
    không nhỏ hơn `min_size` pt, kẹp vào khổ tờ. `point`: box, box_old, clouds, clouds_old, shift (toạ độ pt của tờ). `page_*`: (w, h) hoặc None nếu không có tờ."""
    new = [b for b in (point.get("clouds") or [point.get("box")]) if b]
    old = [b for b in (point.get("clouds_old") or [point.get("box_old")]) if b]
    bn = union(new) if new else None
    bo = union(old) if old else None
    if bn is None and bo is None:
        return {"old": None, "new": None}
    sh = point.get("shift") or (0.0, 0.0)
    if bo is None:                                                     # điểm chỉ có ở bản mới: bên cũ nhìn cùng chỗ (trừ độ dời của hình)
        bo = [v - sh[k % 2] for k, v in enumerate(bn)]
    if bn is None:
        bn = [v + sh[k % 2] for k, v in enumerate(bo)]
    ref = bn
    m = max(ref[2] - ref[0], ref[3] - ref[1]) * pad
    vw, vh = max(ref[2] - ref[0] + 2 * m, min_size), max(ref[3] - ref[1] + 2 * m, min_size)

    def around(b, page):
        if not page:
            return None
        W, H = page[0], page[1]
        ww, hh = min(vw, W), min(vh, H)
        cx, cy = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
        x0, y0 = min(max(cx - ww / 2, 0.0), W - ww), min(max(cy - hh / 2, 0.0), H - hh)
        return [round(x0, 1), round(y0, 1), round(x0 + ww, 1), round(y0 + hh, 1)]
    return {"old": around(bo, page_old), "new": around(bn, page_new)}


def fit_view(view: list, pane_w: float, pane_h: float, max_scale: float = 8.0) -> tuple:
    """(scale px/pt, tx, ty): phép biến đổi `translate(tx, ty) scale(scale)` đặt `view` nằm trọn và ở giữa khung pane_w × pane_h."""
    vw, vh = max(view[2] - view[0], 1e-6), max(view[3] - view[1], 1e-6)
    s = min(pane_w / vw, pane_h / vh, max_scale)
    cx, cy = (view[0] + view[2]) / 2, (view[1] + view[3]) / 2
    return s, pane_w / 2 - cx * s, pane_h / 2 - cy * s


def viewport(scale: float, tx: float, ty: float, pane_w: float, pane_h: float) -> list:
    return [-tx / scale, -ty / scale, (pane_w - tx) / scale, (pane_h - ty) / scale]


def contains(outer: list, inner: list, tol: float = 0.5) -> bool:
    return outer[0] - tol <= inner[0] and outer[1] - tol <= inner[1] and inner[2] <= outer[2] + tol and inner[3] <= outer[3] + tol


def badge_spot(rect, size: float, taken: list, bounds) -> list:
    """Hình vuông cạnh `size` chứa số tròn, tâm đặt lên góc của khung (trên-trái trước, rồi các góc khác, rồi trượt dọc cạnh trên);
    bỏ qua chỗ đè lên `taken`; không chỗ nào trống thì lấy góc trên-trái kẹp vào `bounds`."""
    x0, y0, x1, y1 = (float(v) for v in rect)
    r = size / 2
    spots = [(x0, y0), (x1, y0), (x0, y1), (x1, y1)]
    for k in range(1, 5):
        spots += [(x0 + k * size * 1.1, y0), (x1 - k * size * 1.1, y0), (x0, y0 + k * size * 1.1), (x1, y0 + k * size * 1.1)]
    for cx, cy in spots:
        c = [cx - r, cy - r, cx + r, cy + r]
        if _inside(c, bounds) and not any(_meets(c, t) for t in taken):
            return c
    cx, cy = min(max(x0, bounds[0] + r), bounds[2] - r), min(max(y0, bounds[1] + r), bounds[3] - r)
    return [cx - r, cy - r, cx + r, cy + r]


def label_spot(rect, w: float, h: float, taken: list, bounds, gap: float = 9.0) -> list | None:
    """Ô nhãn w × h quanh khung: sát trên, sát dưới, bên phải, bên trái, rồi cách ra từng hàng; None nếu hết chỗ."""
    x0, y0, x1, y1 = (float(v) for v in rect)
    spots = [(x0, y0 - h - gap), (x0, y1 + gap), (x1 + gap, y0), (x0 - w - gap, y0), (x1 - w, y0 - h - gap), (x1 - w, y1 + gap)]
    for k in range(1, 4):
        spots += [(x1 + gap, y0 + k * h), (x0 - w - gap, y0 + k * h), (x0, y0 - (k + 1) * h - gap), (x0, y1 + gap + k * h),
                  (x1 - w, y0 - (k + 1) * h - gap), (x1 - w, y1 + gap + k * h)]
    for x, y in spots:
        c = [x, y, x + w, y + h]
        if _inside(c, bounds) and not any(_meets(c, t) for t in taken):
            return c
    return None


def leader_of(label, frame, gap: float = 9.0) -> list | None:
    """Đường dẫn từ mép ô nhãn tới điểm gần nhất trên khung, chỉ khi ô nhãn không chạm khung (đã nới `gap` + 2)."""
    lx0, ly0, lx1, ly1 = (float(v) for v in label)
    fx0, fy0, fx1, fy1 = (float(v) for v in frame)
    g = gap + 2
    if _meets((lx0, ly0, lx1, ly1), (fx0 - g, fy0 - g, fx1 + g, fy1 + g)):
        return None
    cx, cy = (lx0 + lx1) / 2, (ly0 + ly1) / 2
    px, py = min(max(cx, fx0), fx1), min(max(cy, fy0), fy1)             # điểm trên khung gần tâm nhãn nhất
    qx, qy = min(max(px, lx0), lx1), min(max(py, ly0), ly1)             # điểm trên mép nhãn gần nó nhất
    return [[round(qx, 2), round(qy, 2)], [round(px, 2), round(py, 2)]]


def sidecar(sheets: list, over: dict | None = None) -> dict:
    """Dữ liệu cho trang HTML phóng tới điểm: mỗi tờ có khổ (w, h), ảnh hai bên, và từng điểm (kể cả chỗ nhỏ n…) với khung, mây và vùng nhìn đã tính; `q` = 1 là chỗ không khoanh mây trên PDF (trang chỉ hiện khung khi được chọn).
    Tờ chưa có `view` (lượt chạy cũ) thì bỏ qua."""
    p = palette(over)
    out = {"palette": {"badge": p["badge"], "types": p["types"], "text": p["text"]}, "sheets": {}}
    for s in sheets:
        v = s.get("view")
        if not v:
            continue
        page = (v["w"], v["h"])
        pts = {}
        for q in [*s.get("points", ()), *s.get("small_items", ())]:
            if not q.get("box") or not q.get("id"):
                continue
            vw = view_of_point(q, page if v["img"].get("old") else None, page if v["img"].get("new") else None)
            pts[q["id"]] = {"no": q["no"], "t": q["type"], "b": q["box"], "o": q.get("box_old"), "c": q.get("clouds"), "co": q.get("clouds_old"), "v": vw, **({"q": 1} if q.get("cloud") is False else {})}      # q: chỗ không khoanh mây trên PDF
        out["sheets"][s["short"]] = {"key": s["key"], "w": v["w"], "h": v["h"], "img": v["img"], "pts": pts}
    return out


# ------------------------------------------------------------------ 3. bộ vẽ PDF (PyMuPDF) — mọi thứ là chú thích sửa được

TITLE = "lp-spec-qltk"
_HELV = None


def _helv():
    global _HELV
    if _HELV is None:
        import pymupdf
        _HELV = pymupdf.Font("helv")
    return _HELV


_ADVANCE: dict = {}                     # tên phông -> {ký tự: bề rộng ở cỡ 1}


def text_width(font, text: str, size: float) -> float:
    """Bề rộng chuỗi, bằng đúng `font.text_length(text, size)`. Hàm gốc đi qua lớp bọc cho từng ký tự (đo: 1,45 s mỗi tờ kiến trúc,
    152 nghìn ký tự); ở đây bề rộng mỗi ký tự của mỗi phông chỉ hỏi thư viện một lần rồi nhớ lại."""
    table = _ADVANCE.setdefault(font.name, {})
    total = 0.0
    for ch in text:
        w = table.get(ch)
        if w is None:
            w = table[ch] = font.glyph_advance(ord(ch))
        total += w
    return total * size


def pdf_frame(page, rect, color, *, width: float = 1.4, clouds: int = 2, content: str = "", subject: str = ""):
    import pymupdf
    r = pymupdf.Rect(rect)
    a = page.add_polygon_annot([r.tl, r.tr, r.br, r.bl])
    a.set_colors(stroke=color)
    a.set_border(width=width, clouds=clouds)
    a.set_info(title=TITLE, subject=subject, content=content)
    a.update()
    return a


def pdf_badge(page, rect, no, fill, text=(1.0, 1.0, 1.0), font_xref: int | None = None):
    """Số tròn = một chú thích Circle nền đặc; con số (Helvetica, ASCII) ghi thêm vào appearance stream của chính chú thích đó.
    Không thêm FreeText (cổng M3 đếm FreeText = Polygon). Dời chú thích trong Acrobat thì trình xem dựng lại hình và con số mất; xoá thì mất cả."""
    import pymupdf
    r = pymupdf.Rect(rect)
    d = r.width
    a = page.add_circle_annot(r)
    a.set_colors(stroke=fill, fill=fill)
    a.set_border(width=0)
    a.set_info(title=TITLE, subject=f"số điểm {no}")
    a.update()
    doc = page.parent
    kind, ref = doc.xref_get_key(a.xref, "AP/N")
    if kind != "xref":
        return a
    ap = int(ref.split()[0])
    bbox = doc.xref_get_key(ap, "BBox")[1].strip("[]").split()
    bx0, by0 = float(bbox[0]), float(bbox[1])
    s = str(no)
    fs = d * (0.62 if len(s) < 2 else 0.5 if len(s) < 3 else 0.4)
    tw = text_width(_helv(), s, fs)
    tx, ty = bx0 + (d - tw) / 2, by0 + (d - fs * 0.72) / 2             # Helvetica: chữ hoa và số cao 0,72 em
    if font_xref is None:
        font_xref = page.insert_font(fontname="helv")
    doc.update_stream(ap, doc.xref_stream(ap) + f"\nq BT /F0 {fs:.2f} Tf {text[0]:.3f} {text[1]:.3f} {text[2]:.3f} rg {tx:.2f} {ty:.2f} Td ({s}) Tj ET Q\n".encode())
    doc.xref_set_key(ap, "Resources/Font/F0", f"{font_xref} 0 R")
    return a


def pdf_label(page, rect, no, text: str, color, font, taken: list, bounds, size: float, *, leader: bool = True, gap: float = 9.0):
    """Nhãn "no · text" = FreeText (bấm vào sửa được chữ, kéo, xoá). Đặt sát khung ở chỗ trống đầu tiên; chật thì rút ngắn chữ; hết chỗ chỉ ghi số ở góc.
    Nhãn đứng cách khung thì thêm một chú thích Line dẫn về khung. `taken` nhận thêm ô nhãn; trả FreeText."""
    import pymupdf
    h = size * 1.25 + 4.5
    width = lambda t: text_width(font, t, size) * 1.08 + 9              # dư 8 % cho ký tự có dấu dùng phông thay thế
    box = None
    for cut in (len(text), 22, 12):
        full = f"{no} · {text if len(text) <= cut else text[:cut].rstrip() + '…'}" if text else str(no)
        box = label_spot(rect, width(full), h, taken, bounds, gap)
        if box is not None or not text:
            break
    if box is None:
        full = str(no)
        y0 = max(rect[1] - h, bounds[1])
        box = [rect[0], y0, rect[0] + width(full), y0 + h]
    taken.append(pymupdf.Rect(box))
    a = page.add_freetext_annot(pymupdf.Rect(box), full, fontsize=size, fontname="helv", text_color=color, fill_color=(1, 1, 1), border_width=0.6)
    a.set_info(title=TITLE, subject=f"nhãn điểm {no}")
    a.update()
    ld = leader_of(box, rect, gap) if leader else None
    if ld:
        ln = page.add_line_annot(pymupdf.Point(*ld[0]), pymupdf.Point(*ld[1]))
        ln.set_colors(stroke=color)
        ln.set_border(width=0.6)
        ln.set_info(title=TITLE, subject=f"dẫn điểm {no}")
        ln.update()
    return a


def pdf_mark(page, rect, no, kind: str, text: str, font, taken: list, bounds, *, size: float, width: float = 1.4, clouds: int = 2, content: str = "",
             subject: str = "", fine: bool = False, badge: bool = True, leader: bool = True, font_xref: int | None = None,
             system: str | None = None, discipline: str | None = None, over: dict | None = None) -> dict:
    """Một điểm trên PDF: mây (hoặc khung) + số tròn + nhãn, màu theo `colors(kind, system, discipline)`. Số tròn đặt trước để nhãn tránh nó."""
    import pymupdf
    c = colors(kind, system, discipline, over)
    out = {"frame": pdf_frame(page, rect, rgb(c["frame"]), width=width, clouds=clouds, content=content, subject=subject), "badge": None}
    if badge:
        spot = badge_spot(rect, (1.7 if fine else 2.3) * size, taken, bounds)
        taken.append(pymupdf.Rect(spot))
        out["badge"] = pdf_badge(page, spot, no, rgb(c["badge_fill"]), rgb(c["badge_text"]), font_xref)
    out["label"] = pdf_label(page, rect, no, text, rgb(c["text"]), font, taken, bounds, size, leader=leader)
    return out


# ------------------------------------------------------------------ 4. bộ vẽ ảnh (PIL) cho thẻ từng điểm

def pil_frame(draw, b, color, width: int = 3, r: int = 9) -> None:
    """Mây sửa đổi (revision cloud) quanh khung: các cung tròn nối nhau."""
    x0, y0, x1, y1 = b
    w, h = max(x1 - x0, 2 * r), max(y1 - y0, 2 * r)
    nx, ny = max(1, round(w / (2 * r))), max(1, round(h / (2 * r)))
    sx, sy = w / nx, h / ny
    for i in range(nx):
        cx = x0 + sx * (i + 0.5)
        draw.arc([cx - sx / 2, y0 - r, cx + sx / 2, y0 + r], 180, 360, fill=color, width=width)
        draw.arc([cx - sx / 2, y1 - r, cx + sx / 2, y1 + r], 0, 180, fill=color, width=width)
    for j in range(ny):
        cy = y0 + sy * (j + 0.5)
        draw.arc([x0 - r, cy - sy / 2, x0 + r, cy + sy / 2], 90, 270, fill=color, width=width)
        draw.arc([x1 - r, cy - sy / 2, x1 + r, cy + sy / 2], 270, 450, fill=color, width=width)


def pil_dashed(draw, b, color, width: int = 3, dash: int = 10, gap: int = 7) -> None:
    x0, y0, x1, y1 = b
    for (ax, ay, bx, by) in ((x0, y0, x1, y0), (x1, y0, x1, y1), (x1, y1, x0, y1), (x0, y1, x0, y0)):
        length = max(abs(bx - ax), abs(by - ay))
        if length <= 0:
            continue
        ux, uy = (bx - ax) / length, (by - ay) / length
        t = 0.0
        while t < length:
            e = min(t + dash, length)
            draw.line([(ax + ux * t, ay + uy * t), (ax + ux * e, ay + uy * e)], fill=color, width=width)
            t += dash + gap


def pil_badge(draw, x, y, text: str, font, kind_color=None, over: dict | None = None, h: int = 26) -> int:
    """Số tròn nền đặc, chữ trắng; màu nền theo bảng (mặc định đỏ; chế độ by_type thì lấy `kind_color`). Trả bề rộng đã vẽ."""
    p = palette(over)
    fill = tuple(kind_color) if p["badge"]["mode"] == "by_type" and kind_color else rgb255(p["badge"]["fill"])
    w = max(h, int(draw.textlength(text, font=font)) + 14)
    draw.rounded_rectangle([x, y, x + w, y + h], radius=h // 2, fill=fill)
    draw.text((x + w / 2, y + h / 2), text, fill=rgb255(p["badge"]["text"]), font=font, anchor="mm")
    return w


def pil_callout(draw, anchor, text: str, color, font, taken: list, bounds, ink=(0x0A, 0x25, 0x40)) -> bool:
    """Ô chữ gắn vào khung bằng một đường dẫn; không đè lên khung tô hay ô chữ khác. Trả False khi hết chỗ."""
    tw = int(draw.textlength(text, font=font)) + 20
    th = 30
    bx0, by0, bx1, by1 = bounds
    ax0, ay0, ax1, ay1 = anchor
    if tw > bx1 - bx0 - 8:
        return False
    acx = (ax0 + ax1) / 2
    for dist in (20, 58, 96, 134, 172):
        for above in (True, False):
            y = ay0 - dist - th if above else ay1 + dist
            if y < by0 + 4 or y + th > by1 - 4:
                continue
            for x in (acx - tw / 2, ax0, ax1 - tw, ax1 + 14, ax0 - tw - 14, acx - tw / 2 + 90, acx - tw / 2 - 90):
                x = min(max(x, bx0 + 4), bx1 - tw - 4)
                r = [x, y, x + tw, y + th]
                if any(_meets(r, t) for t in taken):
                    continue
                taken.append(r)
                cx = min(max(acx, r[0] + 12), r[2] - 12)
                draw.line([(cx, r[3] if above else r[1]), (acx, ay0 if above else ay1)], fill=color, width=2)
                draw.rounded_rectangle(r, radius=8, fill=(255, 255, 255), outline=color, width=2)
                draw.text((r[0] + 10, r[1] + th / 2), text, fill=ink, font=font, anchor="lm")
                return True
    return False
