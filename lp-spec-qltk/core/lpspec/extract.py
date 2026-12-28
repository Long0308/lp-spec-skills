# -*- coding: utf-8 -*-
"""Tầng ĐỌC — trích chữ có toạ độ từ PDF bản vẽ theo bậc thang miễn phí trước, OCR sau.

Bậc 0  lớp chữ (TrueType)            page.get_text("dict")
Bậc 1  chú thích "AutoCAD SHX Text"  page.annots()   <- chữ SHX, pypdf/get_text KHÔNG thấy
Bậc 3  RapidOCR theo ô               chỉ khi bậc 0+1 quá nghèo (xem ocr.py)

Mọi mục trả về đều có bbox trong hệ toạ độ TRANG ĐÃ BỎ XOAY (điểm PDF, gốc trên-trái),
tức là đúng với hình người đọc nhìn thấy. Đó là điều kiện để truy nguồn và tô sai khác.
"""
from __future__ import annotations

import hashlib
import unicodedata
import json
import os
import time
from pathlib import Path

import pymupdf

from . import vni
from .config import PT2MM, cache_dir

SCHEMA = 6                      # đổi cấu trúc cache thì tăng số này
SRC_TEXT, SRC_SHX, SRC_XREF, SRC_OCR = "t", "s", "x", "o"


def sha256_of(path: Path, chunk: int = 1 << 20) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            b = f.read(chunk)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


_INVISIBLE = str.maketrans({"\u00ad": "-", "\u2010": "-", "\u2011": "-", "\u00a0": " ", "\u200b": None, "\ufeff": None})


def clean(s: str) -> str:
    """Phông nhúng hay ghi dấu gạch nối thành U+00AD và khoảng trắng thành U+00A0: nhìn giống hệt nhưng so chữ thành khác, tìm số bản vẽ không ra."""
    return unicodedata.normalize("NFC", s.translate(_INVISIBLE))


def _round_box(r) -> list[float]:
    return [round(r[0], 1), round(r[1], 1), round(r[2], 1), round(r[3], 1)]


def read_page(page: "pymupdf.Page") -> dict:
    """Đọc một trang. Trả items = [[chữ, x0, y0, x1, y1, nguồn, cỡ_chữ, chữ_gốc|None], ...]."""
    rotation = page.rotation
    if rotation:
        page.remove_rotation()          # giữ nguyên hình hiển thị, đưa mọi toạ độ về một hệ
    rect = page.rect
    items: list[list] = []
    n_unresolved = 0

    # Bậc 0 — lớp chữ, gom theo DÒNG (một nhãn bản vẽ = một dòng)
    # TEXT_MEDIABOX_CLIP: bỏ chữ nằm ngoài trang và chữ bị một đường cắt che mất (chữ nằm ngoài khung nhìn của AutoCAD vẫn
    # có trong lớp chữ của PDF nhưng KHÔNG hiện trên giấy). Truyền `flags` mà quên cờ này thì chữ vô hình bị đọc như chữ thật:
    # ca PRJ có 656 dòng như vậy trên 144 tờ (giám khảo độc lập bắt ở M-10120-ZNA: nhãn "THÊM: E.1" mà trên giấy không có chữ đó).
    d = page.get_text("dict", flags=pymupdf.TEXT_PRESERVE_WHITESPACE | pymupdf.TEXT_MEDIABOX_CLIP)
    for blk in d.get("blocks", []):
        if blk.get("type") != 0:
            continue
        for line in blk.get("lines", []):
            spans = line.get("spans", [])
            text = clean("".join(s.get("text", "") for s in spans)).strip()
            if not text:
                continue
            size = max((s.get("size", 0.0) for s in spans), default=0.0)
            items.append([text, *_round_box(line["bbox"]), SRC_TEXT, round(size, 1), None])

    # Bậc 1 — chú thích SHX (Acrobat/AutoCAD ghi kèm chữ + rect thật)
    n_shx = 0
    for a in page.annots() or []:
        raw = ((a.info or {}).get("content") or "").strip()
        if not raw:
            continue
        r = a.rect
        box = _round_box((r.x0, r.y0, r.x1, r.y1))
        if raw.lower().startswith("xref "):
            items.append([raw[5:].strip(), *box, SRC_XREF, 0.0, None])
            continue
        text, unresolved = vni.decode(raw)
        text = text.strip()
        if not text:
            continue
        n_unresolved += int(unresolved)
        n_shx += 1
        items.append([text, *box, SRC_SHX, round(min(r.height, r.width), 1), raw if raw != text else None])

    plot_error = _rescue_shrunk(items, rect.width, rect.height)
    n_text = sum(1 for it in items if it[5] == SRC_TEXT)
    return {
        "plot_error": plot_error,
        "w": round(rect.width, 1), "h": round(rect.height, 1),
        "mm": [round(rect.width * PT2MM), round(rect.height * PT2MM)],
        "rotation": rotation,
        "n_text": n_text, "n_shx": n_shx, "n_images": len(page.get_images(full=True)),
        "n_vni_unresolved": n_unresolved,
        "items": items,
    }


def _rescue_shrunk(items: list[list], width: float, height: float) -> str:
    """Nhận diện TỜ IN HỎNG: thiếu file Xref khung in nên AutoCAD in theo extents, cả bản vẽ co
    lại thành một chấm và chỉ còn dòng "Xref ...dwg" khổng lồ (đã đối chứng MuPDF = Poppler).

    Khi gặp, phóng toạ độ chữ nhỏ về khổ trang để còn đọc được khung tên, và trả mã lỗi.
    Chữ vẫn đúng nội dung; toạ độ sau khi phóng chỉ là xấp xỉ.
    """
    texts = [it for it in items if it[5] == SRC_TEXT]
    if len(texts) < 20:
        return ""
    tiny = [it for it in texts if (it[4] - it[2]) < 2.0 and (it[3] - it[1]) < width * 0.2]
    if len(tiny) < 0.8 * len(texts):
        return ""
    x0 = min(it[1] for it in tiny)
    y0 = min(it[2] for it in tiny)
    x1 = max(it[3] for it in tiny)
    y1 = max(it[4] for it in tiny)
    bw, bh = max(x1 - x0, 1e-6), max(y1 - y0, 1e-6)
    if bw > width * 0.25 and bh > height * 0.25:
        return ""
    scale = min(width / bw, height / bh)
    giant = [it for it in items if (it[3] - it[1]) > width * 0.5]
    reason = "xref_thieu_khung_in" if any("xref" in it[0].lower() for it in giant) else "ban_ve_co_nho"
    giant_ids = {id(it) for it in giant}
    keep = []
    for it in items:
        if id(it) in giant_ids:
            continue
        for k in (1, 3):
            it[k] = round((it[k] - x0) * scale, 1)
        for k in (2, 4):
            it[k] = round((it[k] - y0) * scale, 1)
        it[6] = round(it[6] * scale, 1)
        keep.append(it)
    items[:] = keep
    return reason


def read_pdf(path: Path, sha: str | None = None, use_cache: bool = True) -> dict:
    """Đọc cả file, có kho theo SHA-256 (cùng nội dung chỉ đọc một lần)."""
    path = Path(path)
    sha = sha or sha256_of(path)
    cache = cache_dir() / f"{sha[:24]}.json"
    if use_cache and cache.is_file():
        try:
            data = json.loads(cache.read_text(encoding="utf-8"))
            if data.get("schema") == SCHEMA:
                return data
        except (json.JSONDecodeError, OSError):
            pass
    t0 = time.perf_counter()
    doc = pymupdf.open(path)
    try:
        meta = doc.metadata or {}
        pages = [read_page(doc[i]) for i in range(doc.page_count)]
    finally:
        doc.close()
    data = {
        "schema": SCHEMA, "sha256": sha, "bytes": path.stat().st_size,
        "producer": meta.get("producer", ""), "creator": meta.get("creator", ""),
        "mod_date": meta.get("modDate", ""), "creation_date": meta.get("creationDate", ""),
        "n_pages": len(pages), "pages": pages,
        "read_seconds": round(time.perf_counter() - t0, 3),
        "vni_source": vni.source_path(),
    }
    tmp = cache.with_suffix(f".{os.getpid()}.tmp")
    try:                                             # kho chỉ để chạy nhanh: ghi trọn rồi mới đổi tên, ghi không được thì vẫn trả dữ liệu đã đọc
        tmp.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        tmp.replace(cache)
    except OSError:
        tmp.unlink(missing_ok=True)
    return data
