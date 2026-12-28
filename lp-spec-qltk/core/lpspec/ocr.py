# -*- coding: utf-8 -*-
"""Bậc 3 — RapidOCR cục bộ theo ô (không gọi mạng, $0).

CHỈ dùng khi bậc 0–1 không cho chữ có toạ độ tin được (tờ scan, hoặc lớp chữ có bbox suy biến).
Mỗi kết quả giữ: chữ gốc, độ tin cậy, bbox trên trang (điểm PDF). Không sửa chữ cho đẹp.
"""
from __future__ import annotations

import json
import os
import re
from functools import lru_cache
from pathlib import Path

import numpy as np
import pymupdf

from .config import cache_dir
from .extract import SRC_OCR


@lru_cache(maxsize=1)
def _engine():
    from rapidocr import RapidOCR
    font = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts" / "arial.ttf"          # không chỉ phông thì RapidOCR tự tải một tệp từ mạng, dù chỉ dùng để vẽ ảnh minh hoạ
    return RapidOCR(params={"Global.font_path": str(font)} if font.is_file() else None)


def ocr_region(page: "pymupdf.Page", clip: tuple[float, float, float, float], dpi: int = 200,
               tile: int = 1600, overlap: int = 160, min_score: float = 0.5) -> list[list]:
    """OCR một vùng của trang (toạ độ điểm PDF của trang đã bỏ xoay). Trả items cùng dạng extract."""
    rect = pymupdf.Rect(clip)
    pix = page.get_pixmap(dpi=dpi, clip=rect, colorspace=pymupdf.csRGB, annots=False)
    img = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, pix.n)[:, :, :3]
    scale = 72.0 / dpi
    engine = _engine()
    found: list[list] = []
    step = tile - overlap
    for ty in range(0, max(1, img.shape[0] - overlap), step):
        for tx in range(0, max(1, img.shape[1] - overlap), step):
            sub = np.ascontiguousarray(img[ty:ty + tile, tx:tx + tile])
            if sub.size == 0 or sub.min() > 235:              # ô trắng
                continue
            res = engine(sub)
            boxes, txts, scores = getattr(res, "boxes", None), getattr(res, "txts", None), getattr(res, "scores", None)
            if boxes is None or txts is None:
                continue
            for box, txt, sc in zip(boxes, txts, scores):
                if sc < min_score or not str(txt).strip():
                    continue
                xs = [float(p[0]) for p in box]              # numpy.float32 không ghi được JSON
                ys = [float(p[1]) for p in box]
                x0 = rect.x0 + (tx + min(xs)) * scale
                y0 = rect.y0 + (ty + min(ys)) * scale
                x1 = rect.x0 + (tx + max(xs)) * scale
                y1 = rect.y0 + (ty + max(ys)) * scale
                found.append([str(txt).strip(), round(x0, 1), round(y0, 1), round(x1, 1), round(y1, 1),
                              SRC_OCR, round(y1 - y0, 1), None, round(float(sc), 3)])
    return _dedupe(found)


def _dedupe(items: list[list]) -> list[list]:
    """Ô chồng mép đọc một chữ hai lần: giữ bản điểm cao hơn khi CÙNG chữ và bbox chồng > 50 %."""
    out: list[list] = []
    for it in sorted(items, key=lambda i: -i[8]):
        dup = False
        for o in out:
            if o[0] != it[0]:
                continue
            ix = max(0.0, min(o[3], it[3]) - max(o[1], it[1]))
            iy = max(0.0, min(o[4], it[4]) - max(o[2], it[2]))
            small = min((o[3] - o[1]) * (o[4] - o[2]), (it[3] - it[1]) * (it[4] - it[2])) or 1.0
            if ix * iy / small > 0.5:
                dup = True
                break
        if not dup:
            out.append(it)
    return out


def ocr_pdf_cached(pdf_path: Path, sha: str, dpi: int = 200) -> list[list]:
    """OCR toàn trang, lưu kho theo SHA + dpi. Chỉ gọi cho tờ mà bậc 0–1 thiếu đúng thứ đang cần."""
    cache = cache_dir() / f"{sha[:24]}.ocr{dpi}.json"
    if cache.is_file():
        return json.loads(cache.read_text(encoding="utf-8"))
    doc = pymupdf.open(pdf_path)
    try:
        page = doc[0]
        if page.rotation:
            page.remove_rotation()
        items = ocr_region(page, tuple(page.rect), dpi=dpi)
    finally:
        doc.close()
    cache.write_text(json.dumps(items, ensure_ascii=False), encoding="utf-8")
    return items


# Số hiệu đọc bằng OCR hay mất gạch nối / lẫn O với 0 — mẫu nới, kết quả phải ghi rõ nguồn "ocr"
OCR_SHEET_RE = re.compile(
    r"(?:PRJ)?[-\s.]?([EMPR])[-\s.]?([0-9O]{5,6}(?:\.[0-9])?)[-\s.]?(GEN|ZNA|ZNB|BAS|POD)(\.O)?", re.I)


_ZONE_CELL = re.compile(r"^(GEN|ZNA|ZNB|BAS|POD)(?:\.?(O))?$")
_NUM_CELL = re.compile(r"^[0-9O]{1,6}(?:\.[0-9])?$")


def _digits(cell: str) -> str:
    """Ô số trong bảng: OCR hay đọc 1 thành I / l / |. Chỉ đổi khi CẢ ô chỉ gồm chữ số và các ký tự đó."""
    c = cell.strip()
    return c.replace("I", "1").replace("l", "1").replace("|", "1").upper() if re.fullmatch(r"[0-9OIl|.]+", c) else c.upper()


def sheet_keys_from_ocr(items: list[list]) -> dict[str, float]:
    """Số hiệu trong BẢNG DANH MỤC đọc bằng OCR. Trả {khoá số hiệu: độ tin cậy thấp nhất của các ô}.

    Bảng tách số hiệu thành từng ô trên một hàng (đo 22/12/2026):
        PRJ | P | 10116.2 | POD            ->  P-10116.2-POD
        PRJ | E | 00 | 2 | 36 | GEN        ->  E-00236-GEN
    nên phải gom ô theo HÀNG rồi ghép; ngoài ra vẫn nhận chuỗi viết liền.
    """
    out: dict[str, float] = {}
    for it in items:                                    # dạng viết liền
        for m in OCR_SHEET_RE.finditer(it[0].upper()):
            letter, number, zone, dot_o = m.groups()
            key = f"{letter}-{number.replace('O', '0')}-{zone}{dot_o or ''}"
            out[key] = max(out.get(key, 0.0), it[8])
    rows: list[list] = []                               # dạng tách ô
    for it in sorted(items, key=lambda i: (i[2] + i[4]) / 2):
        mid, h = (it[2] + it[4]) / 2, max(it[4] - it[2], 3.0)
        if rows and abs(mid - rows[-1][0]) <= 0.6 * h:
            rows[-1][1].append(it)
        else:
            rows.append([mid, [it]])
    for _, row in rows:
        cells = sorted(row, key=lambda i: i[1])
        i = 0
        while i < len(cells):
            if cells[i][0].strip().upper() != "PRJ" or i + 2 >= len(cells):
                i += 1
                continue
            letter = cells[i + 1][0].strip().upper()
            if letter not in ("E", "M", "P", "R"):
                i += 1
                continue
            parts, conf, j = [], [cells[i][8], cells[i + 1][8]], i + 2
            while j < len(cells) and _NUM_CELL.match(_digits(cells[j][0])) and len(parts) < 4:
                parts.append(_digits(cells[j][0]).replace("O", "0"))
                conf.append(cells[j][8])
                j += 1
            zone = _ZONE_CELL.match(cells[j][0].strip().upper()) if j < len(cells) else None
            number = "".join(parts)
            digits = number.split(".")[0]
            if zone and parts and 5 <= len(digits) <= 6:
                key = f"{letter}-{number}-{zone.group(1)}{'.O' if zone.group(2) else ''}"
                out[key] = max(out.get(key, 0.0), min(conf + [cells[j][8]]))
                i = j + 1
            else:
                i += 1
    return out
