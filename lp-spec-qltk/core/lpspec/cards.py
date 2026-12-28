"""Thẻ thay đổi — mỗi ĐIỂM thay đổi một ảnh cắt phóng to: BẢN CŨ | BẢN MỚI + mây + chữ "đổi gì".

Đầu vào là kết quả so sánh đã lưu trong pairs.json (không so lại). Mọi khung tô lấy đúng bbox mà
bước so chữ / so hình đã ghi, nên thẻ không thể chỉ vào chỗ mà bảng số liệu không có.

Đầu ra cho một cặp tờ:
    cards/<safe key>/NNN.png      ảnh thẻ (dùng cho báo cáo HTML)
    pdf_cards/<safe key>.pdf      trang 1 = toàn tờ có đánh số điểm + bảng tóm tắt, sau đó mỗi thẻ một trang
"""
from __future__ import annotations

import html
import json
import os
from collections import Counter
from pathlib import Path

import pymupdf

from . import fastpdf, marker
from .diff import cloud_text, geo_text, is_revision_mark, to_new, to_old

SCHEMA = 1

# ---- gom điểm (đơn vị pt trên trang đã bỏ xoay, hệ toạ độ BẢN MỚI)
GAP = 34.0              # pt trên khổ A1, khổ nhỏ hơn thì nhỏ theo (diff.paper); hai mục cách nhau không quá ngần này thì cùng một điểm
MAX_W, MAX_H = 430.0, 290.0     # một điểm không được rộng hơn khung này (tránh dính chuỗi thành cả tờ)
VIEW_PAD = 42.0         # lề quanh điểm khi cắt ảnh
VIEW_MIN_W = 330.0      # cắt hẹp hơn nữa thì mất ngữ cảnh
ASPECT = 1.5            # rộng / cao của mỗi nửa ảnh
MAX_RASTER_ONLY = 400   # số điểm "chỉ đổi tuyến / thiết bị" tối đa cho một tờ (xếp theo độ dài nét đổi); phần dư đếm ở not_listed
CLOUD_PAD = 8.0         # điểm nằm trong khung mây nới thêm ngần này thì tính là trong mây

# ---- dựng ảnh (px)
SIDE_W = 860
SIDE_H = int(SIDE_W / ASPECT)
MARGIN, GUTTER = 34, 26
HEAD_H, LABEL_H = 92, 40
LINE_H = 30
MAX_LINES = 9

# màu khung chữ, nền, đường kẻ của thẻ (không phải màu đánh dấu)
C_INK = (0x0A, 0x25, 0x40)
C_DIM = (0x5C, 0x67, 0x95)
C_PAPER = (0xF7, 0xFA, 0xFD)
C_LINE = (0xD5, 0xDF, 0xEC)
WHITE = (255, 255, 255)
C_CHG = marker.rgb255(marker.DEFAULT["types"]["sua"])          # màu nhấn của phần "BẢN MỚI" trên thẻ

KIND_VI = {"sua": "SỬA", "them": "THÊM", "bo": "BỎ", "net": "TUYẾN / THIẾT BỊ", "may": "MÂY THIẾT KẾ"}
DISCIPLINE = "co_dien"


def _kc(kind: str) -> tuple:
    """Màu khung, mây, nét đứt của một loại điểm (0..255) từ bảng dùng chung marker.palette — cùng bảng với tờ kiến trúc và mây PDF."""
    return marker.rgb255(marker.colors(kind, None, DISCIPLINE)["frame"])

_FONT_DIR = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"


def _font(size: int, bold: bool = False):
    from PIL import ImageFont
    for name in (("arialbd.ttf", "segoeuib.ttf") if bold else ("arial.ttf", "segoeui.ttf")):
        p = _FONT_DIR / name
        if p.is_file():
            return ImageFont.truetype(str(p), size)
    return ImageFont.load_default()


# ------------------------------------------------------------------ gom điểm

def _union(a, b):
    return [min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3])]


def _gap(a, b) -> float:
    dx = max(a[0] - b[2], b[0] - a[2], 0.0)
    dy = max(a[1] - b[3], b[1] - a[3], 0.0)
    return max(dx, dy)


def collect_items(diff: dict, strip_x0: float | None) -> tuple[list[dict], dict]:
    """Đổi kết quả so sánh thành danh sách mục có bbox ở hệ BẢN MỚI. Chỉ lấy VÙNG VẼ."""
    td = diff["text"]
    items: list[dict] = []
    cl = diff.get("clouds") or {}
    cn, co = [c["box"] for c in cl.get("new", ())], cl.get("old_boxes", ())
    n_mark = {"changed": 0, "added": 0, "removed": 0}

    def mark(kind, ok):
        n_mark[kind] += bool(ok)
        return ok
    for c in td["changed"]:
        if c.get("zone") != "vung_ve":
            continue
        if mark("changed", is_revision_mark(c["old_text"], c["old"], co) and is_revision_mark(c["new_text"], c["new"], cn)):
            continue
        o = c["old"]
        # cbox = chỗ chữ MỚI hợp với chỗ chữ CŨ (đã khử lệch trang): gom điểm theo khung này để
        # ảnh cắt luôn chứa cả hai, kể cả khi chữ bị thay nằm lệch nhau
        items.append({"kind": "sua", "box": list(c["new"]), "box_old": list(o),
                      "cbox": _union(c["new"], to_new(o, td)),
                      "old_text": c["old_text"], "new_text": c["new_text"]})
    for a in td["added"]:
        if a.get("zone") != "vung_ve" or mark("added", is_revision_mark(a["text"], a["box"], cn)):
            continue
        b = list(a["box"])
        items.append({"kind": "them", "box": b, "box_old": to_old(b, td),
                      "old_text": "", "new_text": a["text"]})
    for r in td["removed"]:
        if r.get("zone") != "vung_ve" or mark("removed", is_revision_mark(r["text"], r["box"], co)):
            continue
        b = list(r["box"])
        items.append({"kind": "bo", "box": to_new(b, td), "box_old": b,
                      "old_text": r["text"], "new_text": ""})
    geo = []
    for g in (diff.get("raster") or {}).get("regions", []):
        b = g["box"]
        if g.get("zone") == "khung_ten" or strip_x0 and (b[0] + b[2]) / 2 >= strip_x0:
            continue
        geo.append({**g, "kind": "net", "box": list(b), "box_old": to_old(b, td),
                    "type": g["type"], "px": g["added_px"] + g["removed_px"]})
    body = td.get("body") or {}
    capped = {k: max(0, body.get(k, 0) - n_mark[k] - sum(1 for i in items if i["kind"] == v))
              for k, v in (("changed", "sua"), ("added", "them"), ("removed", "bo"))}
    clouds = [{**c, "box_old": to_old(c["box"], td)} for c in (diff.get("clouds") or {}).get("new", ())
              if not strip_x0 or (c["box"][0] + c["box"][2]) / 2 < strip_x0]
    return items + geo, {"offset": td["offset"], "td": td, "not_listed": capped, "clouds": clouds, "size": (diff.get("raster") or {}).get("size", 1.0)}


def cluster(items: list[dict], clouds=(), not_listed: dict | None = None, size: float = 1.0) -> list[dict]:
    """clouds = mây thiết kế khoanh đợt này: gắn vào điểm nằm trong mây; mây không có điểm nào thành một điểm riêng.
    Gom tham lam theo thứ tự đọc (trên xuống, trái sang). Tất định: cùng đầu vào ra cùng số điểm."""
    near, cap = GAP * size, (MAX_W * size, MAX_H * size)

    def cb(i):
        return i.get("cbox") or i["box"]

    text = sorted((i for i in items if i["kind"] != "net"), key=lambda i: (round(cb(i)[1] / 24), cb(i)[0]))
    geo = sorted((i for i in items if i["kind"] == "net"), key=lambda i: -i["px"])
    pts: list[dict] = []
    for it in text:
        best, best_d = None, None
        for p in pts:
            d = _gap(p["box"], cb(it))
            if d > near:
                continue
            u = _union(p["box"], cb(it))
            if u[2] - u[0] > cap[0] or u[3] - u[1] > cap[1]:
                continue
            if best is None or d < best_d:
                best, best_d = p, d
        if best is None:
            pts.append({"box": list(cb(it)), "items": [it], "geo": []})
        else:
            best["box"] = _union(best["box"], cb(it))
            best["items"].append(it)
    rest = []
    for g in geo:                                           # vùng nét: bám vào điểm chữ gần nó, nếu có
        if not _join(pts, g, near * 0.5, cap):
            rest.append(g)
    only: list[dict] = []
    for g in rest:
        if not _join(only, g, near, cap):
            only.append({"box": list(g["box"]), "items": [], "geo": [g]})
    only.sort(key=lambda p: -sum(g["px"] for g in p["geo"]))
    if not_listed is not None:
        not_listed["geometry"] = max(0, len(only) - MAX_RASTER_ONLY)
    pts += only[:MAX_RASTER_ONLY]
    for p in pts:
        p["clouds"] = [c for c in clouds if any(_inside(i["box"], c["box"]) for i in p["items"] + p["geo"])]
    seen = {id(c) for p in pts for c in p["clouds"]}
    pts += [{"box": list(c["box"]), "items": [], "geo": [], "clouds": [c]} for c in clouds if id(c) not in seen]
    pts.sort(key=lambda p: (round(p["box"][1] / 60), p["box"][0]))
    for no, p in enumerate(pts, 1):
        p["no"] = no
    return pts


def _join(pts: list[dict], g: dict, gap: float, cap: tuple) -> bool:
    """Nhập vùng hình vào điểm gần nó, miễn điểm không phình quá khung cho phép."""
    for p in pts:
        if _gap(p["box"], g["box"]) <= gap:
            u = _union(p["box"], g["box"])
            if (u[2] - u[0] <= cap[0] and u[3] - u[1] <= cap[1]) or u == p["box"]:
                p["box"] = u
                p["geo"].append(g)
                return True
    return False


def _inside(b, cloud) -> bool:
    x, y = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
    return cloud[0] - CLOUD_PAD <= x <= cloud[2] + CLOUD_PAD and cloud[1] - CLOUD_PAD <= y <= cloud[3] + CLOUD_PAD


def _count_blocks(point: dict, blocks: list[dict], td: dict) -> int:
    """Số nhãn thuộc KHỐI DỜI CHỖ có tâm (chỗ cũ hoặc chỗ mới) nằm trong vùng nét đổi của điểm này."""
    def inside(b):
        x, y = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
        return any(g["box"][0] <= x <= g["box"][2] and g["box"][1] <= y <= g["box"][3] for g in point["geo"])
    return sum(1 for m in blocks if inside(m["new"]) or inside(to_new(m["old"], td)))


def view_of(box, page_w: float, page_h: float) -> list[float]:
    """Khung cắt ảnh: điểm + lề, ép đúng tỉ lệ ASPECT, không ra ngoài trang."""
    w = max(box[2] - box[0] + 2 * VIEW_PAD, VIEW_MIN_W)
    h = max(box[3] - box[1] + 2 * VIEW_PAD, VIEW_MIN_W / ASPECT)
    if w / h < ASPECT:
        w = h * ASPECT
    else:
        h = w / ASPECT
    w, h = min(w, page_w), min(h, page_h)
    cx, cy = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
    x0 = min(max(cx - w / 2, 0.0), page_w - w)
    y0 = min(max(cy - h / 2, 0.0), page_h - h)
    return [x0, y0, x0 + w, y0 + h]


def summarize(items: list[dict]) -> list[dict]:
    """Gộp các mục giống hệt nhau thành một dòng có số lần (PENTRY -> PANTRY ×14)."""
    c: Counter = Counter()
    for i in items:
        if i["kind"] == "net":
            continue
        c[(i["kind"], i["old_text"], i["new_text"])] += 1
    order = {"sua": 0, "them": 1, "bo": 2}
    return [{"kind": k, "old": o, "new": n, "n": v}
            for (k, o, n), v in sorted(c.items(), key=lambda kv: (order[kv[0][0]], -kv[1], kv[0][1], kv[0][2]))]


def line_of(row: dict, limit: int = 96) -> str:
    def cut(s):
        s = " ".join(s.split())
        return s if len(s) <= limit else s[:limit - 1] + "…"
    times = f"  (×{row['n']})" if row["n"] > 1 else ""
    if row["kind"] == "sua":
        return f"{cut(row['old'])}  →  {cut(row['new'])}{times}"
    return f"{cut(row['new'] or row['old'])}{times}"


# ------------------------------------------------------------------ vẽ

def _render(dl, view, width_px: int):
    from PIL import Image
    r = pymupdf.Rect(view)
    z = width_px / r.width
    pix = dl.get_pixmap(matrix=pymupdf.Matrix(z, z), clip=r, alpha=False)
    img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
    if img.size != (width_px, int(round(r.height * z))):
        img = img.resize((width_px, int(round(r.height * z))))
    return img, z


def _to_px(box, view, z, pad=3):
    return [int((box[0] - view[0]) * z) - pad, int((box[1] - view[1]) * z) - pad,
            int((box[2] - view[0]) * z) + pad, int((box[3] - view[1]) * z) + pad]


# bốn nét vẽ đánh dấu của thẻ đều là của lõi dùng chung (marker): mây, nét đứt, số tròn, ô chữ có đường dẫn
def _dashed(draw, b, color, width=3, dash=10, gap=7):
    marker.pil_dashed(draw, b, color, width, dash, gap)


def _cloud(draw, b, color, width=3, r=9):
    marker.pil_frame(draw, b, color, width, r)


def _badge(draw, x, y, text, color, font):
    """Số tròn: nền theo bảng dùng chung (mặc định đỏ cho mọi loại; chế độ by_type mới dùng `color` của loại), chữ trắng."""
    return marker.pil_badge(draw, x, y, text, font, kind_color=color)


def _callout(draw, anchor, text, color, font, taken: list, bounds):
    return marker.pil_callout(draw, anchor, text, color, font, taken, bounds, ink=C_INK)


def draw_card(dl_old, dl_new, point: dict, td: dict, page_size, head: dict) -> "Image.Image":
    from PIL import Image, ImageDraw
    pw, ph = page_size
    view_n = view_of(point["box"], pw, ph)
    view_o = to_old(view_n, {"offset": td["offset"], "scale": td.get("scale")})
    img_o, zo = _render(dl_old, view_o, SIDE_W)
    img_n, z = _render(dl_new, view_n, SIDE_W)
    side_h = img_n.height

    rows = summarize(point["items"])
    n_geo = len(point["geo"])
    lines = rows[:MAX_LINES]
    clouds = point.get("clouds") or []
    n_lines = len(lines) + (1 if len(rows) > MAX_LINES else 0) + (1 if n_geo else 0) + (1 if clouds or head.get("has_clouds") else 0)
    cap_h = 22 + max(1, n_lines) * LINE_H + 18
    W = MARGIN * 2 + SIDE_W * 2 + GUTTER
    H = HEAD_H + LABEL_H + side_h + cap_h + 16
    card = Image.new("RGB", (W, H), WHITE)
    d = ImageDraw.Draw(card)
    f_h, f_b, f_s, f_n = _font(26, True), _font(20, True), _font(19), _font(16, True)

    # tiêu đề
    d.rectangle([0, 0, W, HEAD_H], fill=C_PAPER)
    d.line([(0, HEAD_H), (W, HEAD_H)], fill=C_LINE, width=2)
    d.text((MARGIN, 16), f"{head['key']}   ·   điểm {point['no']}/{head['n_points']}", fill=C_INK, font=f_h)
    d.text((MARGIN, 54), head["title"][:150], fill=C_DIM, font=f_s)

    xo, xn, y0 = MARGIN, MARGIN + SIDE_W + GUTTER, HEAD_H + LABEL_H
    d.text((xo, HEAD_H + 9), f"BẢN CŨ  ·  {head['old_set']}  ·  {head['old_file']}", fill=C_DIM, font=f_b)
    d.text((xn, HEAD_H + 9), f"BẢN MỚI  ·  {head['new_set']}  ·  {head['new_file']}", fill=C_CHG, font=f_b)
    card.paste(img_o, (xo, y0))
    card.paste(img_n, (xn, y0))
    d.rectangle([xo - 1, y0 - 1, xo + SIDE_W, y0 + side_h], outline=C_LINE, width=2)
    d.rectangle([xn - 1, y0 - 1, xn + SIDE_W, y0 + side_h], outline=C_CHG, width=2)

    def clip(b, ox):
        """Kẹp khung vào nửa ảnh. Khung nằm NGOÀI vùng cắt thì trả None (không vẽ), không trả khung lộn ngược."""
        cx0, cy0, cx1, cy1 = max(b[0], 2), max(b[1], 2), min(b[2], SIDE_W - 2), min(b[3], side_h - 2)
        if cx1 - cx0 < 2 or cy1 - cy0 < 2:
            return None
        return [cx0 + ox, cy0 + y0, cx1 + ox, cy1 + y0]

    for c in clouds:                                        # mây thiết kế khoanh: khung xanh đậm ngoài cùng, hai bên
        for gb in (clip(_to_px(c["box_old"], view_o, zo, 6), xo), clip(_to_px(c["box"], view_n, z, 6), xn)):
            if gb:
                d.rectangle(gb, outline=_kc("may"), width=3)
    for g in point["geo"]:                                  # vùng nét: tím nét đứt, ở cả hai bên
        for gb in (clip(_to_px(g["box_old"], view_o, zo, 4), xo), clip(_to_px(g["box"], view_n, z, 4), xn)):
            if gb:
                _dashed(d, gb, _kc("net"), width=3, dash=9, gap=5)

    # số thứ tự dòng chú giải cho từng mục
    row_no = {(r["kind"], r["old"], r["new"]): i + 1 for i, r in enumerate(rows)}
    bounds_n = [xn, y0, xn + SIDE_W, y0 + side_h]
    few = len(point["items"]) <= 5
    drawn = []
    for it in point["items"]:
        col = _kc(it["kind"])
        bo, bn = clip(_to_px(it["box_old"], view_o, zo), xo), clip(_to_px(it["box"], view_n, z), xn)
        big = [bn[0] - 7, bn[1] - 7, bn[2] + 7, bn[3] + 7] if bn else None   # mây nằm NGOÀI chữ
        if it["kind"] == "sua":
            if bo:
                d.rectangle(bo, outline=col, width=3)
            if big:
                _cloud(d, big, col, width=2, r=7)
        elif it["kind"] == "them":
            if bo:
                _dashed(d, bo, col)                         # bản cũ: chỗ này CHƯA có
            if big:
                _cloud(d, big, col, width=2, r=7)
        else:
            if bo:
                d.rectangle(bo, outline=col, width=3)       # bản cũ: có
            if bn:
                _dashed(d, bn, col)                         # bản mới: đã mất
            big = bn
        drawn.append((it, col, bo, big))
    taken: list = [[b[0] - 8, b[1] - 8, b[2] + 8, b[3] + 8] for _, _, _, b in drawn if b]
    for it, col, bo, big in drawn:
        no = str(row_no[(it["kind"], it["old_text"], it["new_text"])])
        for b, ox in ((bo, xo), (big, xn)):
            if not b:
                continue
            bx, by = max(b[0] - 30, ox + 2), max(b[1] - 28, y0 + 2)
            w = _badge(d, bx, by, no, col, f_n)
            if ox == xn:
                taken.append([bx, by, bx + w, by + 26])
    if few:
        for it, col, bo, big in drawn:
            if not big:
                continue
            txt = (f"{it['old_text']} → {it['new_text']}" if it["kind"] == "sua"
                   else f"THÊM: {it['new_text']}" if it["kind"] == "them" else f"BỎ: {it['old_text']}")
            txt = " ".join(txt.split())
            if len(txt) > 64:
                txt = txt[:63] + "…"
            _callout(d, big, txt, col, f_s, taken, bounds_n)

    # bảng "đổi gì"
    y = y0 + side_h + 22
    for i, r in enumerate(lines, 1):
        col = _kc(r["kind"])
        w = _badge(d, MARGIN, y, str(i), col, f_n)
        d.text((MARGIN + w + 10, y + 13), KIND_VI[r["kind"]], fill=col, font=f_b, anchor="lm")
        d.text((MARGIN + w + 92, y + 13), line_of(r), fill=C_INK, font=f_s, anchor="lm")
        y += LINE_H
    if len(rows) > MAX_LINES:
        d.text((MARGIN, y + 13), f"… và {len(rows) - MAX_LINES} dòng nữa (xem bảng Excel, sheet THAY_DOI_CHU)",
               fill=C_DIM, font=f_s, anchor="lm")
        y += LINE_H
    if n_geo:
        note = geo_text(point["geo"]) + "  (khung tím nét đứt)"
        if point.get("n_block"):
            note = f"Khối chữ DỜI CHỖ, nội dung giữ nguyên: {point['n_block']} nhãn (khung tím nét đứt)"
        d.text((MARGIN, y + 13), note, fill=C_DIM, font=f_s, anchor="lm")
        y += LINE_H
    if clouds:
        note = " ; ".join(cloud_text(c) for c in clouds[:3]) + "  (khung xanh đậm)"
        if not rows and not n_geo:
            note += ": không thấy đổi chữ hay tuyến trong mây, cần xem bằng mắt"
        d.text((MARGIN, y + 13), note, fill=_kc("may"), font=f_b, anchor="lm")
    elif head.get("has_clouds"):
        d.text((MARGIN, y + 13), "Nằm NGOÀI mây hiệu chỉnh của thiết kế.", fill=C_DIM, font=f_s, anchor="lm")
    return card


def draw_overview(dl_new, points: list[dict], page_size, head: dict, width_px: int = 1700):
    """Toàn tờ bản mới + khung đánh số từng điểm."""
    from PIL import Image, ImageDraw
    pw, ph = page_size
    img, z = _render(dl_new, [0, 0, pw, ph], width_px)
    d = ImageDraw.Draw(img)
    f = _font(17, True)
    for p in points:
        kinds = {i["kind"] for i in p["items"]}
        col = _kc("sua" if "sua" in kinds else "them" if "them" in kinds else "bo" if "bo" in kinds else "net" if p["geo"] else "may")
        b = [int(p["box"][0] * z) - 5, int(p["box"][1] * z) - 5, int(p["box"][2] * z) + 5, int(p["box"][3] * z) + 5]
        d.rectangle(b, outline=col, width=2)
        _badge(d, max(b[0] - 4, 0), max(b[1] - 26, 0), str(p["no"]), col, f)
    return img


def _set_name(root: str) -> str:
    """Tên bộ phát hành = thư mục chứa PDF (bỏ thư mục con tên 'PDF')."""
    p = Path(root)
    name = p.parent.name if p.name.lower() == "pdf" else p.name
    return name[:38]


def build_pair(pair: dict, old_root: str, new_root: str, job_dir: str, max_cards: int = 0) -> dict:
    """Dựng toàn bộ thẻ cho một cặp tờ. Trả về bản ghi cho index.json."""
    from .pipeline import safe_name
    key = pair["key"]
    out = {"key": key, "error": "", "n_cards": 0}
    diff = pair.get("diff") or {}
    if not diff.get("text") or diff.get("error"):
        out["error"] = "chưa có kết quả so sánh"
        return out
    if diff.get("broken_plot"):
        out["error"] = "tờ in hỏng — không định vị được từng điểm"
        return out
    job = Path(job_dir)
    safe = safe_name(key)
    items, meta = collect_items(diff, pair["new"].get("strip_x0"))
    points = cluster(items, meta["clouds"], meta["not_listed"], meta["size"])
    blocks = [m for m in diff["text"].get("moved") or [] if m.get("block")]
    for p in points:
        p["n_block"] = _count_blocks(p, blocks, meta["td"])
    out.update({"n_points": len(points), "not_listed": meta["not_listed"]})
    if not points:
        out["error"] = "không có điểm thay đổi nào trong vùng vẽ"
        return out
    shown = points if not max_cards else points[:max_cards]

    do, dn = pymupdf.open(Path(old_root) / pair["old"]["rel"]), pymupdf.open(Path(new_root) / pair["new"]["rel"])
    po, pn = do[0], dn[0]
    if po.rotation:
        po.remove_rotation()
    if pn.rotation:
        pn.remove_rotation()
    size = (pn.rect.width, pn.rect.height)
    dl_o, dl_n = po.get_displaylist(annots=False), pn.get_displaylist(annots=False)
    head = {"key": key, "title": pair.get("title") or pair["new"].get("title") or "", "n_points": len(points),
            "old_file": pair["old"]["file"], "new_file": pair["new"]["file"],
            "old_set": _set_name(old_root), "new_set": _set_name(new_root), "has_clouds": bool(meta["clouds"])}

    card_dir = job / "cards" / safe
    card_dir.mkdir(parents=True, exist_ok=True)
    for stale in card_dir.glob("*.png"):
        stale.unlink()
    pdf = pymupdf.open()
    font = str(_FONT_DIR / "arial.ttf")
    kw = {"fontname": "lpuni", "fontfile": font} if os.path.isfile(font) else {"fontname": "helv"}

    # trang 1 — toàn tờ + bảng tóm tắt
    ov = draw_overview(dl_n, points, size, head).quantize(colors=48)
    ov_path = card_dir / "000-toan-to.png"
    ov.save(ov_path, optimize=True)
    pg = pdf.new_page(width=1190, height=842)
    pg.insert_textbox(pymupdf.Rect(30, 18, 1160, 40),
                      f"{key} — {len(points)} điểm thay đổi trong vùng vẽ   |   CŨ {head['old_file']}  →  MỚI {head['new_file']}",
                      fontsize=12, color=(0.04, 0.15, 0.25), **kw)
    pg.insert_textbox(pymupdf.Rect(30, 38, 1160, 56),
                      "Số trong ô = số điểm; mỗi điểm có một trang ảnh cắt CŨ | MỚI ở sau.   "
                      "xanh dương = SỬA · xanh lá = THÊM · đỏ = BỎ · tím = đổi tuyến / thiết bị · xanh đậm = mây thiết kế khoanh",
                      fontsize=9, color=(0.36, 0.40, 0.58), **kw)
    pg.insert_image(pymupdf.Rect(30, 60, 1160, 60 + 1130 * ov.height / ov.width), filename=str(ov_path))

    cards = []
    for p in shown:
        img = draw_card(dl_o, dl_n, p, meta["td"], size, head)
        name = f"{p['no']:03d}.png"
        img.quantize(colors=64).save(card_dir / name, optimize=True)
        pg = pdf.new_page(width=1190, height=1190 * img.height / img.width)
        pg.insert_image(pg.rect, filename=str(card_dir / name))
        rows = summarize(p["items"])
        cards.append({"no": p["no"], "png": f"cards/{safe}/{name}", "box": [round(v, 1) for v in p["box"]],
                      "n_items": len(p["items"]), "n_geo": len(p["geo"]), "n_block": p["n_block"], "clouds": [cloud_text(c) for c in p["clouds"]], "geo": geo_text(p["geo"]) if p["geo"] else "",
                      "rows": [{"kind": r["kind"], "old": r["old"], "new": r["new"], "n": r["n"]} for r in rows]})
    (job / "pdf_cards").mkdir(exist_ok=True)
    fastpdf.searchable(pdf)
    pdf.save(job / "pdf_cards" / f"{safe}.pdf", garbage=3, deflate=True)
    pdf.close(); do.close(); dn.close()
    out.update({"pdf": f"pdf_cards/{safe}.pdf", "overview": f"cards/{safe}/000-toan-to.png",
                "n_cards": len(cards), "cards": cards, "group": pair.get("group", ""),
                "title": head["title"], "old_file": head["old_file"], "new_file": head["new_file"]})
    return out


# ------------------------------------------------------------------ trang xem mọi thẻ

PAGE = """<!doctype html>
<html lang="vi"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>So sánh từng điểm — cũ | mới</title>
<style>
:root{--paper:#F7FAFD;--bg:#FFFFFF;--ink:#0A2540;--dim:#5C6795;--acc:#0B4FD9;--line:#D5DFEC;
--add:#3E8914;--rem:#D00000;--geo:#9D9BF5}
*{box-sizing:border-box}
html,body{margin:0;background:#FFFFFF;color:var(--ink);font:15px/1.5 "Segoe UI",Arial,sans-serif}
header{padding:18px 24px;background:var(--paper);border-bottom:1px solid var(--line)}
h1{margin:0 0 4px;font-size:22px}
header p{margin:0;color:var(--dim)}
.legend span{display:inline-block;margin-right:18px;font-weight:600}
.wrap{display:grid;grid-template-columns:340px 1fr;min-height:calc(100vh - 96px)}
aside{border-right:1px solid var(--line);padding:14px;position:sticky;top:0;height:100vh;overflow:auto}
aside input,aside select{width:100%;padding:8px 10px;border:1px solid var(--line);border-radius:8px;
font:inherit;margin-bottom:8px;background:#FFFFFF;color:var(--ink)}
.sheet{display:block;width:100%;text-align:left;border:1px solid transparent;border-radius:8px;
background:none;padding:7px 9px;font:inherit;color:var(--ink);cursor:pointer}
.sheet:hover{background:var(--paper)}
.sheet.on{border-color:var(--acc);background:var(--paper)}
.sheet b{font-family:Consolas,monospace}
.sheet small{display:block;color:var(--dim);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.n{float:right;color:var(--acc);font-weight:700}
main{padding:18px 24px}
.top{display:flex;gap:14px;align-items:baseline;flex-wrap:wrap;margin-bottom:6px}
.top h2{margin:0;font-size:20px;font-family:Consolas,monospace}
.top a{color:var(--acc);font-weight:600;text-decoration:none;border:1px solid var(--acc);
border-radius:8px;padding:3px 10px}
.sum{border-collapse:collapse;margin:10px 0 18px;width:100%}
.sum td,.sum th{border-bottom:1px solid var(--line);padding:5px 8px;text-align:left;vertical-align:top}
.sum th{color:var(--dim);font-weight:600}
.k-sua{color:var(--acc);font-weight:700}.k-them{color:var(--add);font-weight:700}
.k-bo{color:var(--rem);font-weight:700}
figure{margin:0 0 22px;border:1px solid var(--line);border-radius:10px;overflow:hidden}
figure img{display:block;width:100%;height:auto}
.note{color:var(--dim)}
.empty{color:var(--dim);padding:40px 0}
</style></head><body>
<header>
<h1>So sánh từng điểm — bản cũ | bản mới</h1>
<p>__SUB__</p>
<p class="legend"><span style="color:var(--acc)">xanh dương = SỬA (mây)</span>
<span style="color:var(--add)">xanh lá = THÊM (mây)</span>
<span style="color:var(--rem)">đỏ = BỎ</span>
<span style="color:#6f6cd6">tím nét đứt = tuyến / thiết bị đổi</span> <span style="color:#134611">xanh đậm = mây thiết kế khoanh</span>
Nét đứt ở một bên = bên đó KHÔNG có mục này.</p>
</header>
<div class="wrap">
<aside>
<input id="q" placeholder="Tìm số bản vẽ hoặc chữ đã đổi (vd DN65, P-00101)">
<select id="g"><option value="">Tất cả hệ</option></select>
<div id="list"></div>
</aside>
<main id="main"><p class="empty">Chọn một tờ ở cột trái.</p></main>
</div>
<script>
const DATA = __DATA__;
const KIND = {sua:"SỬA", them:"THÊM", bo:"BỎ"};
const $ = s => document.querySelector(s);
const esc = s => String(s).replace(/[&<>"]/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
const groups = [...new Set(DATA.map(d => d.group))].sort();
for (const g of groups) { const o = document.createElement("option"); o.value = o.textContent = g; $("#g").append(o); }
let current = null;
function hay(d){ return (d.key+" "+d.title+" "+d.cards.map(c=>c.rows.map(r=>r.old+" "+r.new).join(" ")).join(" ")).toLowerCase(); }
DATA.forEach(d => d._hay = hay(d));
function list(){
  const q = $("#q").value.trim().toLowerCase(), g = $("#g").value;
  const rows = DATA.filter(d => (!g || d.group===g) && (!q || d._hay.includes(q)));
  $("#list").innerHTML = rows.map(d => `<button class="sheet${d.key===current?" on":""}" data-k="${esc(d.key)}">
    <span class="n">${d.n_cards}</span><b>${esc(d.key)}</b><small>${esc(d.title)}</small></button>`).join("")
    || '<p class="note">Không có tờ nào khớp.</p>';
}
function show(key){
  const d = DATA.find(x => x.key===key); if(!d) return;
  current = key; list();
  const q = $("#q").value.trim().toLowerCase();
  const all = {};
  for (const c of d.cards) for (const r of c.rows) {
    const id = r.kind+"|"+r.old+"|"+r.new; (all[id] ||= {...r, n:0, at:[]}); all[id].n += r.n; all[id].at.push(c.no);
  }
  const order = {sua:0, them:1, bo:2};
  const sum = Object.values(all).sort((a,b)=>order[a.kind]-order[b.kind] || b.n-a.n);
  const cards = d.cards.filter(c => !q || d.key.toLowerCase().includes(q) || d.title.toLowerCase().includes(q)
      || c.rows.some(r => (r.old+" "+r.new).toLowerCase().includes(q)));
  $("#main").innerHTML = `<div class="top"><h2>${esc(d.key)}</h2>
    <a href="${esc(d.pdf)}" target="_blank">Mở PDF từng điểm (${d.n_cards} trang)</a>
    ${d.hl?`<a href="${esc(d.hl)}" target="_blank">PDF tô sai khác toàn tờ</a>`:""}</div>
    <p class="note">${esc(d.title)} · cũ ${esc(d.old_file)} → mới ${esc(d.new_file)}</p>
    <table class="sum"><tr><th>Loại</th><th>Bản cũ</th><th>Bản mới</th><th>Số lần</th><th>Ở điểm</th></tr>
    ${sum.map(r=>`<tr><td class="k-${r.kind}">${KIND[r.kind]}</td><td>${esc(r.old)||"—"}</td><td>${esc(r.new)||"—"}</td>
      <td>${r.n}</td><td>${r.at.slice(0,14).join(", ")}${r.at.length>14?" …":""}</td></tr>`).join("")}</table>
    <figure><img loading="lazy" src="${esc(d.overview)}" alt="Toàn tờ ${esc(d.key)} có đánh số điểm"></figure>
    ${cards.map(c=>`<figure id="p${c.no}"><img loading="lazy" src="${esc(c.png)}" alt="${esc(d.key)} điểm ${c.no}"></figure>`).join("")}
    ${cards.length<d.cards.length?`<p class="note">Đang lọc theo ô tìm: hiện ${cards.length}/${d.cards.length} điểm.</p>`:""}`;
  window.scrollTo(0,0);
}
$("#list").addEventListener("click", e => { const b = e.target.closest(".sheet"); if (b) show(b.dataset.k); });
$("#q").addEventListener("input", () => { list(); if (current) show(current); });
$("#g").addEventListener("change", list);
list();
if (location.hash.length>1) show(decodeURIComponent(location.hash.slice(1))); else if (DATA.length) show(DATA[0].key);
</script></body></html>
"""


def write_gallery(job: Path, index: dict, pairs: list) -> Path:
    by_key = {p["key"]: p for p in pairs}
    data = []
    for key in sorted(index):
        r = index[key]
        if r.get("error") or not r.get("n_cards"):
            continue
        hl = (by_key.get(key, {}).get("diff") or {}).get("highlight_pdf") or ""
        data.append({"key": key, "group": r.get("group", ""), "title": r.get("title", ""),
                     "old_file": r.get("old_file", ""), "new_file": r.get("new_file", ""),
                     "pdf": r["pdf"], "overview": r["overview"], "n_cards": r["n_cards"], "hl": hl,
                     "cards": [{"no": c["no"], "png": c["png"], "rows": c["rows"]} for c in r["cards"]]})
    n_cards = sum(d["n_cards"] for d in data)
    sub = (f"{len(data)} tờ có thay đổi trong vùng vẽ · {n_cards} điểm · mỗi điểm một ảnh cắt phóng to "
           f"hai bên, khung tô lấy đúng toạ độ mà bước so sánh đã ghi")
    out = job / "so-sanh-tung-diem.html"
    blob = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    out.write_text(PAGE.replace("__SUB__", html.escape(sub)).replace("__DATA__", blob), encoding="utf-8")
    return out
