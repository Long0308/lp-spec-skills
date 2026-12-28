# -*- coding: utf-8 -*-
"""Xuất "PDF SO SÁNH HAI BÊN" cho một cặp tờ: TỜ CŨ bên trái · TỜ MỚI bên phải · tô chỗ đổi · bảng nói rõ đổi gì.

Trang 1   khổ ngang, rộng = 2 × bề ngang tờ + lề. Hai tờ gốc nhúng NGUYÊN VECTOR (show_pdf_page sau
          remove_rotation), không raster hoá. Khung tô là chú thích PDF (bấm vào thấy "Cũ: … / Mới: …"),
          số thứ tự VẼ THẲNG lên trang nên in ra giấy vẫn thấy.
              tờ CŨ    đỏ nét đứt = chữ BỊ BỎ · xanh dương = chữ cũ của mục SỬA · tím nét đứt = tuyến / thiết bị đổi
              tờ MỚI   xanh lá = chữ THÊM · xanh dương = chữ mới của mục SỬA · tím nét đứt = tuyến / thiết bị đổi
Trang 2+  A3 ngang, "BẢNG THAY ĐỔI": STT · Loại · Chữ cũ · Chữ mới · Vị trí (mm trên tờ mới).

Toạ độ   mọi bbox trong pairs.json là điểm PDF của trang ĐÃ BỎ XOAY. Mỗi nửa có một phép
         tỉ lệ + tịnh tiến riêng (`_Half.map`); vùng nét (toạ độ tờ mới) dịch ngược `offset` khi vẽ lên tờ cũ.
Màu      chỉ bốn màu tô của config + chữ #0A2540 trên nền trắng (cấm cam/vàng/be).
"""
from __future__ import annotations

import os
from collections import defaultdict
from pathlib import Path

import pymupdf

from . import fastpdf
from .config import COLOR_ADDED, COLOR_CHANGED, COLOR_CLOUD, COLOR_GEOMETRY, COLOR_REMOVED, PT2MM
from .diff import cloud_text, geo_text, to_new, to_old

INK = (0x0A / 255, 0x25 / 255, 0x40 / 255)          # chữ #0A2540
WHITE = (1.0, 1.0, 1.0)
FONT_REGULAR = os.environ.get("LPSPEC_FONT", r"C:\Windows\Fonts\arial.ttf")
FONT_BOLD = os.environ.get("LPSPEC_FONT_BOLD", r"C:\Windows\Fonts\arialbd.ttf")

MAX_NUMBERED = 2000             # số mục vùng vẽ được đánh số; vượt thì vẫn tô nhưng không đánh số
DENSE_SHEET = 150               # quá bấy nhiêu mục đánh số thì ô số thu nhỏ (13 -> 10,5 pt ở khổ A1)
BIG_REGION_RATIO = 0.5          # vùng nét phủ từ nửa tờ trở lên thì không khoanh (khung quanh cả tờ không chỉ ra gì)
BASE_W = 2384.0                 # bề ngang A1 (pt) — mọi cỡ chữ trang 1 tính theo tỉ lệ với khổ này
TABLE_W, TABLE_H = 1190.55, 841.89          # A3 ngang
TABLE_FS = 9.5                  # cỡ chữ bảng (yêu cầu >= 9 pt)
TABLE_MAX_LINES = 8             # mỗi ô tối đa bấy nhiêu dòng, dài hơn thì cắt bằng "…" (đủ chữ nằm trong chú thích)

KIND_NAME = {"SUA": "SỬA", "THEM": "THÊM", "BO": "BỎ"}
KIND_COLOR = {"SUA": COLOR_CHANGED, "THEM": COLOR_ADDED, "BO": COLOR_REMOVED}
KIND_ORDER = {"SUA": 0, "THEM": 1, "BO": 2}
SHEET_KIND = {"danh_muc": "Danh mục bản vẽ", "legend_ghi_chu": "Ký hiệu / ghi chú chung",
              "so_do_nguyen_ly": "Sơ đồ nguyên lý", "bang_thiet_bi": "Bảng thiết bị / phụ tải",
              "dien_hinh": "Điển hình (phòng / căn)", "mat_cat": "Mặt cắt", "chi_tiet": "Chi tiết",
              "mat_bang": "Mặt bằng", "khac": "Khác / chưa phân loại"}


# ---------------------------------------------------------------- chữ

class _Fonts:
    """Font Unicode nhúng từ file. Thiếu font thì DỪNG, không in ra ô vuông."""

    def __init__(self):
        if not os.path.isfile(FONT_REGULAR):
            raise FileNotFoundError(
                f"Thiếu font Unicode để in tiếng Việt: {FONT_REGULAR}. "
                "Đặt biến môi trường LPSPEC_FONT (và LPSPEC_FONT_BOLD) trỏ tới một file .ttf có đủ dấu tiếng Việt.")
        self.regular = pymupdf.Font(fontfile=FONT_REGULAR)
        self.bold = pymupdf.Font(fontfile=FONT_BOLD) if os.path.isfile(FONT_BOLD) else self.regular
        for font, path in ((self.regular, FONT_REGULAR), (self.bold, FONT_BOLD)):
            missing = [c for c in "ẢŨỨỞỆđươẵ" if not font.has_glyph(ord(c))]
            if missing:
                raise RuntimeError(f"Font {path} thiếu chữ tiếng Việt {''.join(missing)} — đổi font khác.")
        self._adv: dict = {id(self.regular): {}, id(self.bold): {}}
        self.used: dict = {id(self.regular): set(), id(self.bold): set()}      # ký tự đã ghi ra, theo font
        self.n_replaced = 0             # số ký tự font không có, đã thay bằng "?"

    def _advance(self, font, ch: str) -> float:
        """Bề ngang một ký tự ở cỡ 1 pt; âm = font không có ký tự này."""
        table = self._adv[id(font)]
        a = table.get(ch)
        if a is None:
            a = font.glyph_advance(ord(ch)) if font.has_glyph(ord(ch)) else -1.0
            table[ch] = a
        return a

    def clean(self, text, font) -> str:
        """Gộp khoảng trắng; ký tự font không có thì thay bằng "?" (và đếm lại)."""
        out = []
        for ch in " ".join(str(text or "").split()):
            if self._advance(font, ch) < 0:
                self.n_replaced += 1
                ch = "?"
            out.append(ch)
        return "".join(out)

    def width(self, text: str, font, fs: float) -> float:
        return fs * sum(max(self._advance(font, c), 0.0) for c in text)

    def fit(self, text: str, font, fs: float, max_w: float) -> str:
        """Cắt bằng "…" cho vừa một dòng."""
        if self.width(text, font, fs) <= max_w:
            return text
        while text and self.width(text + "…", font, fs) > max_w:
            text = text[:-1]
        return text.rstrip() + "…"

    def wrap(self, text: str, font, fs: float, max_w: float, max_lines: int) -> list[str]:
        """Ngắt dòng theo từ (từ dài quá một dòng thì ngắt theo ký tự); quá max_lines thì kết bằng "…"."""
        lines, cur = [], ""
        for word in text.split(" "):
            while self.width(word, font, fs) > max_w:               # từ dài hơn cả dòng
                if cur:
                    lines.append(cur)
                    cur = ""
                k = len(word)
                while k > 1 and self.width(word[:k], font, fs) > max_w:
                    k -= 1
                lines.append(word[:k])
                word = word[k:]
            trial = f"{cur} {word}" if cur else word
            if self.width(trial, font, fs) <= max_w:
                cur = trial
            else:
                lines.append(cur)
                cur = word
        if cur:
            lines.append(cur)
        if len(lines) > max_lines:
            lines = lines[:max_lines]
            if not lines[-1].endswith("…"):
                lines[-1] = self.fit(lines[-1] + " …", font, fs, max_w)      # vừa thì giữ " …", không vừa thì fit cắt rồi thêm "…"
        return lines or [""]


class _Text:
    """Gom chữ của một trang vào một TextWriter rồi ghi một lần (chữ luôn nằm trên hình)."""

    def __init__(self, page, fonts: _Fonts):
        self.page = page
        self.fonts = fonts
        self.writer = None

    def put(self, x: float, y: float, text: str, font, fs: float) -> None:
        """y = đường chân chữ."""
        if not text:
            return
        if self.writer is None:
            self.writer = pymupdf.TextWriter(self.page.rect)
        self.writer.append((x, y), text, font=font, fontsize=fs)
        self.fonts.used[id(font)].update(text)

    def flush(self) -> None:
        if self.writer is not None:
            self.writer.write_text(self.page, color=INK)
            self.writer = None


# ---------------------------------------------------------------- hình học

class _Half:
    """Một nửa trang ghép: phép tỉ lệ + tịnh tiến đưa toạ độ tờ gốc (đã bỏ xoay) về trang ghép."""

    def __init__(self, src_w: float, src_h: float, slot: "pymupdf.Rect"):
        self.s = min(slot.width / src_w, slot.height / src_h)
        self.ox = slot.x0 + (slot.width - self.s * src_w) / 2.0
        self.oy = slot.y0 + (slot.height - self.s * src_h) / 2.0
        self.rect = pymupdf.Rect(self.ox, self.oy, self.ox + self.s * src_w, self.oy + self.s * src_h)

    def map(self, box, pad: float = 0.0) -> "pymupdf.Rect":
        s = self.s
        return pymupdf.Rect(self.ox + s * box[0] - pad, self.oy + s * box[1] - pad,
                            self.ox + s * box[2] + pad, self.oy + s * box[3] + pad)


class _Grid:
    """Chỉ mục ô lưới để hỏi nhanh "chỗ này đã có khung / ô số nào chưa"."""

    def __init__(self, cell: float = 48.0):
        self.cell = cell
        self.cells: dict = defaultdict(list)

    def _keys(self, r):
        c = self.cell
        for ix in range(int(r.x0 // c), int(r.x1 // c) + 1):
            for iy in range(int(r.y0 // c), int(r.y1 // c) + 1):
                yield ix, iy

    def add(self, r) -> None:
        for k in self._keys(r):
            self.cells[k].append(r)

    def hits(self, r, skip=None) -> bool:
        for k in self._keys(r):
            for o in self.cells.get(k, ()):
                if o is not skip and o.x0 < r.x1 and r.x0 < o.x1 and o.y0 < r.y1 and r.y0 < o.y1:
                    return True
        return False


def _collect(td: dict, broken: bool, sheet_h: float) -> tuple[list[dict], dict]:
    """Gom mọi mục chữ thành một danh sách, chọn mục được đánh số và gán STT.

    Chọn tối đa MAX_NUMBERED mục vùng vẽ theo ưu tiên SỬA -> THÊM -> BỎ, rồi đánh số theo thứ tự ĐỌC
    (trên xuống, trái sang) trên tờ mới để số gần nhau nằm gần nhau.
    """
    items: list[dict] = []
    for c in td.get("changed", ()):
        items.append({"kind": "SUA", "old_text": c["old_text"], "new_text": c["new_text"],
                      "old_box": c["old"], "new_box": c["new"], "ref": c["new"], "zone": c.get("zone", "vung_ve")})
    for a in td.get("added", ()):
        items.append({"kind": "THEM", "old_text": "", "new_text": a["text"],
                      "old_box": None, "new_box": a["box"], "ref": a["box"], "zone": a.get("zone", "vung_ve")})
    for r in td.get("removed", ()):
        b = r["box"]
        items.append({"kind": "BO", "old_text": r["text"], "new_text": "",
                      "old_box": b, "new_box": None, "ref": to_new(b, td),
                      "zone": r.get("zone", "vung_ve")})
    for it in items:
        it["no"] = 0
    body = [it for it in items if it["zone"] == "vung_ve"]
    title = [it for it in items if it["zone"] != "vung_ve"]
    numbered: list[dict] = []
    if not broken:
        chosen = sorted(body, key=lambda it: KIND_ORDER[it["kind"]])[:MAX_NUMBERED]      # sorted() ổn định
        band = max(sheet_h / 24.0, 1.0)
        numbered = sorted(chosen, key=lambda it: (int(((it["ref"][1] + it["ref"][3]) / 2) // band),
                                                  (it["ref"][0] + it["ref"][2]) / 2))
        for i, it in enumerate(numbered, 1):
            it["no"] = i
    unnumbered = [it for it in body if not it["no"]]
    unnumbered.sort(key=lambda it: KIND_ORDER[it["kind"]])
    return items, {"body": body, "title": title, "numbered": numbered, "unnumbered": unnumbered}


def _popup(it: dict) -> tuple[str, str]:
    """Tiêu đề + nội dung chú thích của một mục (đủ chữ, không cắt)."""
    name = KIND_NAME[it["kind"]]
    head = f"{name} #{it['no']}" if it["no"] else (f"{name} (khung tên)" if it["zone"] != "vung_ve" else name)
    if it["kind"] == "SUA":
        body = f"Cũ: {it['old_text']}\nMới: {it['new_text']}"
    elif it["kind"] == "THEM":
        body = f"Cũ: (không có)\nMới: {it['new_text']}"
    else:
        body = f"Cũ: {it['old_text']}\nMới: (đã bỏ)"
    return head, body


# ---------------------------------------------------------------- trang 1

def _draw_split_page(out, src_old, src_new, pair: dict, td: dict, raster, broken: bool, groups: dict,
                     fonts: _Fonts) -> dict:
    po, pn = src_old[0], src_new[0]
    wo, ho, wn, hn = po.rect.width, po.rect.height, pn.rect.width, pn.rect.height
    sw, sh = max(wo, wn), max(ho, hn)
    u = max(sw, sh) / BASE_W                         # hệ số cỡ chữ theo khổ tờ
    margin, gap, head_h, label_h = 30 * u, 40 * u, 150 * u, 84 * u
    page = out.new_page(width=2 * margin + 2 * sw + gap, height=margin + head_h + label_h + sh + margin)
    top = margin + head_h + label_h
    left = _Half(wo, ho, pymupdf.Rect(margin, top, margin + sw, top + sh))
    right = _Half(wn, hn, pymupdf.Rect(margin + sw + gap, top, margin + 2 * sw + gap, top + sh))
    page.show_pdf_page(left.rect, src_old, 0)        # nguyên vector
    page.show_pdf_page(right.rect, src_new, 0)

    shape = page.new_shape()
    text = _Text(page, fonts)
    reg, bold = fonts.regular, fonts.bold
    o, n = pair.get("old") or {}, pair.get("new") or {}

    # --- dải tiêu đề
    full_w = page.rect.width - 2 * margin
    fs1, fs2 = 40 * u, 26 * u
    line1 = fonts.clean(f"{pair.get('key', '')}  ·  {pair.get('title') or n.get('title') or ''}", bold)
    while fs1 > 24 * u and fonts.width(line1, bold, fs1) > full_w:
        fs1 -= 2 * u
    y = margin + 40 * u
    text.put(margin, y, fonts.fit(line1, bold, fs1, full_w), bold, fs1)
    kind = SHEET_KIND.get(pair.get("kind") or "", pair.get("kind") or "—")
    line2 = fonts.clean(f"Nhóm: {pair.get('group') or '—'}   ·   Tầng: {pair.get('levels') or '—'}   ·   "
                        f"Loại tờ: {kind}   ·   Trái = BẢN CŨ, phải = BẢN MỚI; số trong ô = STT ở bảng trang 2", reg)
    y += 42 * u
    text.put(margin, y, fonts.fit(line2, reg, fs2, full_w), reg, fs2)
    # dòng đếm, mỗi loại kèm một ô màu
    n_regions = (raster or {}).get("n_regions", 0)
    clouds = ((pair.get("diff") or {}).get("clouds") or {}).get("new", ())
    counts = [(COLOR_CHANGED, None, f"SỬA {td.get('n_changed', 0)}"),
              (COLOR_ADDED, None, f"THÊM {td.get('n_added', 0)}"),
              (COLOR_REMOVED, [3 * u, 2 * u], f"BỎ {td.get('n_removed', 0)}"),
              (COLOR_GEOMETRY, [3 * u, 2 * u], f"tuyến / thiết bị đổi {n_regions}"),
              (COLOR_CLOUD, None, f"mây thiết kế {len(clouds)}")]
    y += 46 * u
    x = margin
    for color, dashes, label in counts:
        shape.draw_rect(pymupdf.Rect(x, y - 22 * u, x + 30 * u, y + 2 * u))
        shape.finish(color=color, fill=None, width=3 * u, dashes=_dash(dashes))
        x += 42 * u
        text.put(x, y, label, bold, fs2)
        x += fonts.width(label, bold, fs2) + 50 * u
    tail = (f"(vùng vẽ: {len(groups['body'])} mục, đánh số {len(groups['numbered'])}   ·   "
            f"khung tên: {len(groups['title'])} mục, tô mờ, không đánh số)")
    if broken:
        tail = "TỜ IN HỎNG — KHÔNG SO ĐƯỢC VỊ TRÍ: không tô theo vị trí, xem bảng chữ ở trang 2"
    text.put(x, y, fonts.fit(fonts.clean(tail, reg), reg, fs2, margin + full_w - x), reg, fs2)
    shape.draw_line((margin, margin + head_h - 6 * u), (page.rect.width - margin, margin + head_h - 6 * u))
    shape.finish(color=INK, width=1.5 * u)

    # --- nhãn lớn từng nửa
    fs_big, fs_file = 56 * u, 26 * u
    base_y = margin + head_h + 58 * u
    for half, big, tag, info in ((left, "BẢN CŨ", "CŨ", o), (right, "BẢN MỚI", "MỚI", n)):
        x0 = half.rect.x0
        text.put(x0, base_y, big, bold, fs_big)
        bx = x0 + fonts.width(big, bold, fs_big) + 30 * u
        label = fonts.clean(f"{tag}: {info.get('file') or '—'} (PH {info.get('rev') or '—'})", reg)
        text.put(bx, base_y, fonts.fit(label, reg, fs_file, half.rect.x1 - bx), reg, fs_file)
    mid_x = margin + sw + gap / 2.0
    shape.draw_line((mid_x, margin + head_h), (mid_x, page.rect.height - margin))
    shape.finish(color=INK, width=1.0 * u, dashes=_dash([6 * u, 4 * u]))

    stats = {"n_annots": 0, "n_big_regions": 0, "n_off_sheet": 0, "n_badges": 0, "n_leader": 0, "n_badge_on_frame": 0}
    if broken:
        shape.commit()
        text.flush()
        return stats

    def frame(half: _Half, box, color, title, content, pad, width, dashes, opacity):
        r = half.map(box, pad) & half.rect
        if r.is_empty or r.width < 0.5 or r.height < 0.5:
            stats["n_off_sheet"] += 1
            return None
        an = page.add_rect_annot(r)
        an.set_colors(stroke=color)
        an.set_border(width=width, dashes=dashes)
        an.set_info(title=title, content=content)
        an.set_opacity(opacity)
        an.set_flags(pymupdf.PDF_ANNOT_IS_PRINT)         # in ra giấy vẫn thấy khung
        an.update()
        stats["n_annots"] += 1
        return r

    # --- vùng nét vẽ đổi: tím nét đứt, trên CẢ HAI nửa (toạ độ tờ mới; tờ cũ dịch ngược offset)
    for c in clouds:
        title, content = "Mây thiết kế", cloud_text(c)
        frame(right, c["box"], COLOR_CLOUD, title, content, 6.0, 2.2, None, 0.95)
        frame(left, to_old(c["box"], td), COLOR_CLOUD, title, content, 6.0, 2.2, None, 0.6)
    sheet_area = wn * hn
    for g in (raster or {}).get("regions", ()):
        b = g["box"]
        if (b[2] - b[0]) * (b[3] - b[1]) >= BIG_REGION_RATIO * sheet_area:
            stats["n_big_regions"] += 1
            continue
        content = geo_text([g])
        frame(right, b, COLOR_GEOMETRY, "Hình học", content, 3.0, 1.3, [4, 3], 0.95)
        frame(left, to_old(b, td), COLOR_GEOMETRY, "Hình học", content,
              3.0, 1.3, [4, 3], 0.95)

    # --- khung chữ
    placed: list[tuple[_Half, "pymupdf.Rect", dict]] = []          # (nửa, khung, mục) của mục có số
    frames = {id(left): _Grid(), id(right): _Grid()}
    for it in groups["title"] + groups["body"]:
        in_body = it["zone"] == "vung_ve"
        width, opacity = (1.3, 0.95) if in_body else (0.7, 0.45)
        title, content = _popup(it)
        color = KIND_COLOR[it["kind"]]
        sides = []
        if it["old_box"] is not None:
            sides.append((left, it["old_box"], [2, 2] if it["kind"] == "BO" else None))
        if it["new_box"] is not None:
            sides.append((right, it["new_box"], None))
        for half, box, dashes in sides:
            r = frame(half, box, color, title, content, 2.0, width, dashes, opacity)
            if r is not None:
                frames[id(half)].add(r)
                if it["no"]:
                    placed.append((half, r, it))

    # --- ô số: vẽ thẳng lên trang, cạnh khung; tránh đè ô số khác, khung khác và CHỮ của tờ gốc
    fs_b = (13.0 if len(groups["numbered"]) <= DENSE_SHEET else 10.5) * u      # tờ dày đặc thì ô số nhỏ lại
    bh = fs_b * 1.28
    badges = {id(left): _Grid(), id(right): _Grid()}
    texts = {id(left): _Grid(), id(right): _Grid()}
    if placed:
        for half, src_page in ((left, po), (right, pn)):
            for w in src_page.get_text("words"):                 # lớp chữ
                texts[id(half)].add(half.map(w[:4]))
            for a in src_page.annots() or []:                    # chữ SHX (AutoCAD ghi thành chú thích)
                ar = a.rect
                if ar.width * ar.height < 0.25 * src_page.rect.width * src_page.rect.height:
                    texts[id(half)].add(half.map(ar))
    n_badges = n_leader = n_on_frame = 0

    def ring(r, bw: float, k: int) -> list:
        """Các chỗ đặt ô số quanh khung r, vòng k (0 = sát khung; k >= 1 = lùi ra k bậc, có nét dẫn)."""
        g = 1.0 + k * (bh + 2.0)
        my, mx = (r.y0 + r.y1 - bh) / 2.0, (r.x0 + r.x1 - bw) / 2.0
        pts = [(r.x0, r.y0 - bh - g), (r.x1 - bw, r.y0 - bh - g), (r.x0 - bw - g, my), (r.x1 + g, my),
               (r.x0, r.y1 + g), (r.x1 - bw, r.y1 + g), (r.x0 - bw - g, r.y0 - bh - g), (r.x1 + g, r.y0 - bh - g),
               (r.x0 - bw - g, r.y1 + g), (r.x1 + g, r.y1 + g)]
        if k:
            pts += [(mx, r.y0 - bh - g), (mx, r.y1 + g), (r.x0 - bw - g, r.y0), (r.x1 + g, r.y0),
                    (r.x0 - bw - g, r.y1 - bh), (r.x1 + g, r.y1 - bh)]
        return [pymupdf.Rect(cx, cy, cx + bw, cy + bh) for cx, cy in pts]

    for half, r, it in placed:
        label = str(it["no"])
        bw = fonts.width(label, bold, fs_b) + fs_b * 0.55
        hb, hf, ht = badges[id(half)], frames[id(half)], texts[id(half)]

        def ok(b, level: int) -> bool:
            """level 2 = không đè ô số, khung khác, chữ tờ gốc · 1 = không đè ô số, khung khác · 0 = không đè ô số."""
            if not half.rect.contains(b) or hb.hits(b):
                return False
            if level >= 1 and hf.hits(b, skip=r):
                return False
            return level < 2 or not ht.hits(b)

        # thứ tự thử: sát khung và sạch hẳn -> lùi 1-2 bậc và sạch hẳn -> sát khung, chịu đè chữ tờ gốc
        #             -> lùi tới 6 bậc, không đè khung khác -> sát khung, chịu đè khung khác -> lùi, chịu đè khung khác
        plan = [(0, 2), (1, 2), (2, 2), (0, 1)] + [(k, 1) for k in range(1, 7)] + [(k, 0) for k in range(0, 7)]
        pick, pick_k, pick_level = None, 0, 0
        for k, level in plan:
            pick = next((b for b in ring(r, bw, k) if ok(b, level)), None)
            if pick is not None:
                pick_k, pick_level = k, level
                break
        if pick is None:                                 # hết chỗ: đặt trên-trái, ép vào trong tờ
            b = ring(r, bw, 0)[0]
            sx = min(max(b.x0, half.rect.x0), half.rect.x1 - bw) - b.x0
            sy = min(max(b.y0, half.rect.y0), half.rect.y1 - bh) - b.y0
            pick = pymupdf.Rect(b.x0 + sx, b.y0 + sy, b.x1 + sx, b.y1 + sy)
        n_on_frame += int(pick_level == 0 and hf.hits(pick, skip=r))
        hb.add(pick)
        color = KIND_COLOR[it["kind"]]
        if pick_k:                                       # ô số nằm xa khung: kẻ nét dẫn về khung của nó
            cx, cy = (pick.x0 + pick.x1) / 2.0, (pick.y0 + pick.y1) / 2.0
            fx, fy = min(max(cx, r.x0), r.x1), min(max(cy, r.y0), r.y1)
            bx, by = min(max(fx, pick.x0), pick.x1), min(max(fy, pick.y0), pick.y1)
            shape.draw_line((fx, fy), (bx, by))
            shape.finish(color=color, width=0.6 * u, stroke_opacity=0.8)
            n_leader += 1
        shape.draw_rect(pick)
        shape.finish(color=color, fill=WHITE, width=0.9 * u, fill_opacity=0.72)       # nét bên dưới còn thấy mờ
        text.put(pick.x0 + fs_b * 0.275, pick.y0 + fs_b * 0.98, label, bold, fs_b)
        n_badges += 1
    stats["n_leader"], stats["n_badge_on_frame"] = n_leader, n_on_frame
    stats["n_badges"] = n_badges
    shape.commit()
    text.flush()
    return stats


def _dash(dashes) -> str | None:
    """Mẫu nét đứt cho Shape.finish (chuỗi kiểu PDF)."""
    return None if not dashes else "[" + " ".join(f"{d:.2f}" for d in dashes) + "] 0"


# ---------------------------------------------------------------- bảng thay đổi

def _table_rows(broken: bool, groups: dict, fonts: _Fonts, col_w: list[float]) -> list[dict]:
    """Dựng danh sách hàng (đã ngắt dòng) của bảng."""
    reg, bold = fonts.regular, fonts.bold
    pad = 4.0
    w_old, w_new = col_w[2] - 2 * pad, col_w[3] - 2 * pad
    rows: list[dict] = []

    def item_row(it: dict) -> dict:
        if broken:
            pos = "—"
        else:
            b = it["ref"]
            pos = f"{(b[0] + b[2]) / 2 * PT2MM:.0f}, {(b[1] + b[3]) / 2 * PT2MM:.0f}"
        return {"t": "item", "no": str(it["no"]) if it["no"] else "–", "kind": it["kind"],
                "old": fonts.wrap(fonts.clean(it["old_text"], reg), reg, TABLE_FS, w_old, TABLE_MAX_LINES),
                "new": fonts.wrap(fonts.clean(it["new_text"], reg), reg, TABLE_FS, w_new, TABLE_MAX_LINES),
                "pos": pos}

    def span(msg: str) -> dict:
        return {"t": "span", "lines": fonts.wrap(fonts.clean(msg, bold), bold, TABLE_FS, sum(col_w) - 2 * pad, 4)}

    if broken:
        rows.append(span("Tờ in hỏng — không so được vị trí: các mục dưới đây chỉ so theo NỘI DUNG chữ, "
                         "không có khung tô và không có toạ độ."))
    for it in groups["numbered"]:
        rows.append(item_row(it))
    rest = groups["unnumbered"]
    if rest:
        if broken:
            rows.append(span(f"Chữ vùng vẽ khác nhau giữa hai bản: {len(rest)} mục."))
        else:
            by = {k: sum(1 for it in rest if it["kind"] == k) for k in KIND_ORDER}
            rows.append(span(f"Vùng vẽ có {len(groups['body'])} mục — vượt {MAX_NUMBERED}: {len(rest)} mục dưới đây "
                             f"ĐÃ TÔ trên trang 1 nhưng KHÔNG ĐÁNH SỐ (ưu tiên đánh số SỬA, rồi THÊM, rồi BỎ) — "
                             f"SỬA {by['SUA']} · THÊM {by['THEM']} · BỎ {by['BO']}; tra theo cột Vị trí."))
        rows.extend(item_row(it) for it in rest)
    title = groups["title"]
    if title:
        by = {k: sum(1 for it in title if it["kind"] == k) for k in KIND_ORDER}
        olds = "; ".join(it["old_text"] for it in title if it["old_text"])
        news = "; ".join(it["new_text"] for it in title if it["new_text"])
        head = f"khung tên: {len(title)} thay đổi (SỬA {by['SUA']} · THÊM {by['THEM']} · BỎ {by['BO']})."
        rows.append({"t": "item", "no": "–", "kind": "KHUNG",
                     "old": fonts.wrap(fonts.clean(f"{head} Cũ: {olds or '—'}", reg), reg, TABLE_FS, w_old, TABLE_MAX_LINES),
                     "new": fonts.wrap(fonts.clean(f"Mới: {news or '—'}", reg), reg, TABLE_FS, w_new, TABLE_MAX_LINES),
                     "pos": "khung tên"})
    if not rows:
        rows.append(span("Không có thay đổi chữ; tờ này chỉ khác ở tuyến / thiết bị hoặc mây thiết kế (xem khung tím, khung xanh đậm trên trang 1)."))
    return rows


def _legend_lines(td: dict, raster, broken: bool, groups: dict, stats: dict) -> list[tuple]:
    """Các dòng chú giải cuối bảng: (màu | None, nét đứt?, chữ)."""
    lines: list[tuple] = [
        (COLOR_CHANGED, False, "Xanh dương = SỬA: khung quanh chữ cũ (nửa trái) và chữ mới (nửa phải), cùng một số ở hai nửa."),
        (COLOR_ADDED, False, "Xanh lá = THÊM: chữ chỉ có ở bản mới (khung ở nửa phải)."),
        (COLOR_REMOVED, True, "Đỏ nét đứt = BỎ: chữ chỉ có ở bản cũ (khung ở nửa trái)."),
        (COLOR_GEOMETRY, True, "Tím nét đứt = tuyến / thiết bị đổi (dời, thêm, bớt), khoanh ở cả hai nửa. Chỉ đổi màu hay độ đậm nét thì không tính."),
        (COLOR_CLOUD, False, "Xanh đậm = mây hiệu chỉnh do thiết kế khoanh trong đợt phát hành này (mây của đợt trước không khoanh)."),
    ]
    if raster:
        kept = len(raster.get("regions", ()))
        msg = f"Tuyến / thiết bị đổi: {raster.get('n_regions', 0)} vùng"
        if kept < raster.get("n_regions", 0):
            msg += f" (lưu và khoanh {kept} vùng lớn nhất)"
        if stats.get("n_big_regions"):
            msg += f"; {stats['n_big_regions']} vùng phủ từ nửa tờ trở lên không khoanh"
        lines.append((None, False, msg + f". Tỉ lệ nét hệ đổi cả tờ {raster.get('change_pct', 0)} %."))
    else:
        lines.append((None, False, "Tuyến / thiết bị đổi: không so hình được (tờ in hỏng)." if broken
                      else "Tuyến / thiết bị đổi: không có dữ liệu so hình."))
    listed = {"SUA": len(td.get("changed", ())), "THEM": len(td.get("added", ())), "BO": len(td.get("removed", ()))}
    real = {"SUA": td.get("n_changed", listed["SUA"]), "THEM": td.get("n_added", listed["THEM"]),
            "BO": td.get("n_removed", listed["BO"])}
    if any(real[k] > listed[k] for k in real):
        lines.append((None, False, f"Danh sách lưu tối đa 400 mục mỗi loại; tổng thật: SỬA {real['SUA']} · "
                                   f"THÊM {real['THEM']} · BỎ {real['BO']} (trong bảng và trên trang 1 chỉ có "
                                   f"SỬA {listed['SUA']} · THÊM {listed['THEM']} · BỎ {listed['BO']})."))
    if len(groups["body"]) > len(groups["numbered"]) and not broken:
        lines.append((None, False, f"Vùng vẽ có {len(groups['body'])} mục: tô hết, chỉ đánh số {len(groups['numbered'])} "
                                   f"mục đầu (ưu tiên SỬA, rồi THÊM, rồi BỎ)."))
    if td.get("n_moved"):
        lines.append((None, False, f"Chữ dời chỗ nhưng không đổi nội dung: {td['n_moved']} mục — không tô, không liệt kê."))
    if stats.get("n_off_sheet"):
        lines.append((None, False, f"{stats['n_off_sheet']} khung nằm ngoài mép tờ nên không vẽ được."))
    if not broken:
        lines.append((None, False, "Vị trí = tâm khung, mm tính từ góc trên-trái của tờ MỚI (x sang phải, y xuống dưới); "
                                   "mục BỎ lấy vị trí trên tờ cũ quy về tờ mới. Ô dài bị cắt bằng “…”: bấm khung trên "
                                   "trang 1 để đọc đủ chữ."))
    return lines


def _draw_table(out, pair: dict, td: dict, raster, broken: bool, groups: dict, stats: dict, fonts: _Fonts) -> int:
    """Vẽ các trang bảng (A3 ngang). Trả số trang bảng."""
    reg, bold = fonts.regular, fonts.bold
    margin, pad = 36.0, 4.0
    usable = TABLE_W - 2 * margin
    col_w = [44.0, 64.0, 0.0, 0.0, 112.0]
    col_w[2] = col_w[3] = (usable - col_w[0] - col_w[1] - col_w[4]) / 2.0
    xs = [margin]
    for w in col_w:
        xs.append(xs[-1] + w)
    line_h = TABLE_FS * 1.32
    rows = _table_rows(broken, groups, fonts, col_w)
    for r in rows:
        n_lines = len(r["lines"]) if r["t"] == "span" else max(len(r["old"]), len(r["new"]), 1)
        r["h"] = n_lines * line_h + 2 * pad
    legend = [(c, d, fonts.wrap(fonts.clean(t, reg), reg, TABLE_FS, usable - 34.0, 3))
              for c, d, t in _legend_lines(td, raster, broken, groups, stats)]
    legend_h = 22.0 + sum(len(ls) * line_h + 3.0 for _, _, ls in legend)

    top, bottom, head_h = margin + 46.0, TABLE_H - margin - 14.0, line_h + 2 * pad
    # chia trang
    pages: list[list[dict]] = [[]]
    y = top + head_h
    for r in rows:
        if y + r["h"] > bottom and pages[-1]:
            pages.append([])
            y = top + head_h
        pages[-1].append(r)
        y += r["h"]
    legend_on_new_page = y + legend_h > bottom
    n_pages = len(pages) + (1 if legend_on_new_page else 0)

    o, n = pair.get("old") or {}, pair.get("new") or {}
    title = fonts.clean(f"BẢNG THAY ĐỔI  —  {pair.get('key', '')}  ·  {pair.get('title') or ''}", bold)
    sub = fonts.clean(f"CŨ: {o.get('file') or '—'} (PH {o.get('rev') or '—'})   |   MỚI: {n.get('file') or '—'} "
                      f"(PH {n.get('rev') or '—'})   ·   SỬA {td.get('n_changed', 0)} · THÊM {td.get('n_added', 0)} · "
                      f"BỎ {td.get('n_removed', 0)} · tuyến / thiết bị đổi {(raster or {}).get('n_regions', 0)}", reg)
    heads = ["STT", "Loại", "Chữ cũ", "Chữ mới", "Vị trí (x, y mm)"]

    def new_table_page(index: int):
        page = out.new_page(width=TABLE_W, height=TABLE_H)
        shape, text = page.new_shape(), _Text(page, fonts)
        text.put(margin, margin + 14.0, fonts.fit(title, bold, 14.0, usable - 110.0), bold, 14.0)
        tag = f"Trang {index + 2}/{n_pages + 1}"
        text.put(TABLE_W - margin - fonts.width(tag, reg, 10.0), margin + 14.0, tag, reg, 10.0)
        text.put(margin, margin + 31.0, fonts.fit(sub, reg, 10.0, usable), reg, 10.0)
        return page, shape, text

    def head_row(shape, text, y0: float) -> float:
        shape.draw_rect(pymupdf.Rect(xs[0], y0, xs[-1], y0 + head_h))
        shape.finish(color=INK, fill=INK, width=0.6, fill_opacity=0.07)
        for i, h in enumerate(heads):
            text.put(xs[i] + pad, y0 + pad + TABLE_FS * 0.95, h, bold, TABLE_FS)
        return y0 + head_h

    def grid(shape, y0: float, y1: float, span_rows: list[tuple[float, float]]):
        """Kẻ viền ngoài + vạch cột (bỏ qua các hàng gộp cột)."""
        shape.draw_rect(pymupdf.Rect(xs[0], y0, xs[-1], y1))
        shape.finish(color=INK, width=0.6)
        cuts = sorted(span_rows)
        for x in xs[1:-1]:
            ya = y0
            for a, b in cuts + [(y1, y1)]:
                if a > ya:
                    shape.draw_line((x, ya), (x, a))
                ya = max(ya, b)
        shape.finish(color=INK, width=0.3, stroke_opacity=0.45)

    page = shape = text = None
    y = 0.0
    for index, chunk in enumerate(pages):
        page, shape, text = new_table_page(index)
        y_top = top
        y = head_row(shape, text, y_top)
        spans = []
        for r in chunk:
            base = y + pad + TABLE_FS * 0.95
            if r["t"] == "span":
                spans.append((y, y + r["h"]))
                shape.draw_rect(pymupdf.Rect(xs[0], y, xs[-1], y + r["h"]))
                shape.finish(color=None, fill=INK, fill_opacity=0.04)
                for k, ln in enumerate(r["lines"]):
                    text.put(xs[0] + pad, base + k * line_h, ln, bold, TABLE_FS)
            else:
                color = KIND_COLOR.get(r["kind"])
                if color is not None:                    # ô Loại tô màu của loại
                    shape.draw_rect(pymupdf.Rect(xs[1], y, xs[2], y + r["h"]))
                    shape.finish(color=None, fill=color, fill_opacity=0.16)
                    shape.draw_rect(pymupdf.Rect(xs[1], y, xs[1] + 4.0, y + r["h"]))
                    shape.finish(color=None, fill=color)
                name = KIND_NAME.get(r["kind"], "KH. TÊN")
                text.put(xs[0] + pad, base, r["no"], bold, TABLE_FS)
                text.put(xs[1] + pad + 5.0, base, name, bold, TABLE_FS)
                for k, ln in enumerate(r["old"]):
                    text.put(xs[2] + pad, base + k * line_h, ln, reg, TABLE_FS)
                for k, ln in enumerate(r["new"]):
                    text.put(xs[3] + pad, base + k * line_h, ln, reg, TABLE_FS)
                text.put(xs[4] + pad, base, r["pos"], reg, TABLE_FS)
            y += r["h"]
            shape.draw_line((xs[0], y), (xs[-1], y))
            shape.finish(color=INK, width=0.3, stroke_opacity=0.45)
        grid(shape, y_top, y, spans)
        if index < len(pages) - 1:
            shape.commit()
            text.flush()

    # chú giải cuối bảng
    if legend_on_new_page:
        shape.commit()
        text.flush()
        page, shape, text = new_table_page(len(pages))
        y = top - 10.0
    y += 20.0
    text.put(margin, y, "Chú giải", bold, TABLE_FS + 1.0)
    y += 6.0
    for color, dashed, ls in legend:
        base = y + TABLE_FS * 1.05
        if color is not None:
            shape.draw_rect(pymupdf.Rect(margin + 2.0, base - 8.0, margin + 22.0, base + 1.5))
            shape.finish(color=color, width=1.5, dashes=_dash([3, 2]) if dashed else None)
        else:
            shape.draw_circle((margin + 12.0, base - 3.2), 1.4)
            shape.finish(color=INK, fill=INK)
        for k, ln in enumerate(ls):
            text.put(margin + 30.0, base + k * line_h, ln, reg, TABLE_FS)
        y += len(ls) * line_h + 3.0
    shape.commit()
    text.flush()
    return n_pages


# ---------------------------------------------------------------- bảng ToUnicode

def _add_tounicode(doc, fonts: _Fonts) -> int:
    """Gắn bảng ToUnicode cho font của CHÍNH các trang này (không đụng font của tờ gốc). Trả số font đã gắn.

    Thiếu bảng này thì trình đọc PDF suy ngược mã chữ từ font và ra nhầm: dấu cách thành U+00A0, gạch nối
    thành U+00AD, "·" thành U+A78F (đo ngày 22/12/2026 với arial.ttf) — tìm "DN80-CW" trong bảng sẽ không thấy.
    Font nhúng kiểu Identity-H nên mã trong PDF chính là số glyph.
    """
    n = 0
    for font in {id(f): f for f in (fonts.regular, fonts.bold)}.values():
        glyphs = {font.has_glyph(ord(ch)): ch for ch in sorted(fonts.used[id(font)], reverse=True)}
        glyphs.pop(0, None)
        if not glyphs:
            continue
        rows = [f"<{gid:04X}> <{ch.encode('utf-16-be').hex().upper()}>" for gid, ch in sorted(glyphs.items())]
        parts = ["/CIDInit /ProcSet findresource begin", "12 dict begin", "begincmap",
                 "/CIDSystemInfo << /Registry (Adobe) /Ordering (UCS) /Supplement 0 >> def",
                 "/CMapName /Adobe-Identity-UCS def", "/CMapType 2 def",
                 "1 begincodespacerange", "<0000> <FFFF>", "endcodespacerange"]
        for i in range(0, len(rows), 100):
            chunk = rows[i:i + 100]
            parts += [f"{len(chunk)} beginbfchar", *chunk, "endbfchar"]
        parts += ["endcmap", "CMapName currentdict /CMap defineresource pop", "end", "end"]
        cmap_xref = doc.get_new_xref()
        doc.update_object(cmap_xref, "<<>>")
        doc.update_stream(cmap_xref, "\n".join(parts).encode("ascii"))
        done = set()
        for page in doc:
            for f in page.get_fonts(full=True):
                xref, basefont, referencer = f[0], f[3], f[-1]
                if referencer == 0 and xref not in done and basefont.split("+")[-1] == font.name:
                    doc.xref_set_key(xref, "ToUnicode", f"{cmap_xref} 0 R")
                    done.add(xref)
        n += len(done)
    return n


# ---------------------------------------------------------------- hàm chính

def write_split_pdf(old_pdf, new_pdf, out_path, pair: dict) -> dict:
    """Ghi một file PDF so sánh hai bên cho một cặp tờ.

    old_pdf, new_pdf   đường dẫn hai tờ gốc (1 trang; lấy trang đầu)
    out_path           file PDF kết quả (ghi qua file tạm rồi đổi tên, nên file dở dang không lọt ra)
    pair               một phần tử của pairs.json["pairs"] có `diff` không lỗi

    Trả {"pages", "n_numbered", "n_annots", "bytes", ...}.
    """
    d = pair.get("diff") or {}
    if d.get("error") or "text" not in d:
        raise ValueError(f"Cặp {pair.get('key')} không có kết quả so sánh dùng được: {d.get('error') or 'thiếu diff.text'}")
    td, raster = d["text"], d.get("raster")
    broken = bool(d.get("broken_plot"))
    fonts = _Fonts()

    src_old, src_new = pymupdf.open(old_pdf), pymupdf.open(new_pdf)
    out = pymupdf.open()
    try:
        for doc in (src_old, src_new):
            if doc[0].rotation:
                doc[0].remove_rotation()                 # bbox trong pairs.json là của trang đã bỏ xoay
        items, groups = _collect(td, broken, src_new[0].rect.height)
        stats = _draw_split_page(out, src_old, src_new, pair, td, raster, broken, groups, fonts)
        n_table_pages = _draw_table(out, pair, td, raster, broken, groups, stats, fonts)
        out.set_metadata({"title": f"So sánh hai bên — {pair.get('key', '')}",
                          "subject": "Trái: bản cũ · Phải: bản mới · Trang 2+: bảng thay đổi",
                          "creator": "lp-spec-qltk · splitpdf"})
        out.subset_fonts()                               # chỉ giữ các chữ đã dùng, không nhúng cả file font
        _add_tounicode(out, fonts)                       # để tìm kiếm / chép chữ ra đúng dấu cách và gạch nối
        out_path = Path(out_path)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = out_path.with_name(out_path.name + ".tmp")
        fastpdf.searchable(out)
        out.save(tmp, garbage=3, deflate=True)
        n_pages = len(out)
    finally:
        out.close()
        src_old.close()
        src_new.close()
    os.replace(tmp, out_path)
    return {"pages": n_pages, "table_pages": n_table_pages, "n_numbered": len(groups["numbered"]),
            "n_annots": stats["n_annots"], "n_items": len(items), "n_body": len(groups["body"]),
            "n_titleblock": len(groups["title"]), "n_big_regions": stats["n_big_regions"],
            "n_off_sheet": stats["n_off_sheet"], "n_glyph_replaced": fonts.n_replaced, "broken_plot": broken,
            "n_badges": stats["n_badges"], "n_leader": stats["n_leader"], "n_badge_on_frame": stats["n_badge_on_frame"],
            "bytes": out_path.stat().st_size}
