"""Phần chạy nhanh khi đọc và ghép PDF: đọc nét kẻ thẳng, chép trang, nén luồng.

`segments` có hai đường, kết quả như nhau (cổng cong/gauntlet_loi_nhanh.py so từng đoạn):
  - lõi Rust `native/lpfast.dll` đọc thẳng luồng nội dung trang; mã nguồn ở native/lpfast, không dùng thư viện ngoài;
  - numpy trên `page.get_cdrawings()` khi không có dll hoặc lõi Rust từ chối (khối Form, lớp đang tắt, màu lạ, trang xoay).
"""
from __future__ import annotations

import ctypes
import os
import zlib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pymupdf

DLL = Path(__file__).with_name("native") / "lpfast.dll"
_lib = None


def core():
    """Thư viện Rust, hoặc None. Đặt LPSPEC_NO_NATIVE=1 để ép chạy đường numpy."""
    global _lib
    if _lib is None:
        _lib = False
        if DLL.is_file() and not os.environ.get("LPSPEC_NO_NATIVE"):
            try:
                lib = ctypes.CDLL(str(DLL))
                lib.lp_segments.restype = ctypes.c_int64
                lib.lp_segments.argtypes = [ctypes.c_char_p, ctypes.c_size_t, ctypes.POINTER(ctypes.c_float * 6), ctypes.c_double, ctypes.c_char_p, ctypes.c_size_t, ctypes.POINTER(ctypes.POINTER(ctypes.c_double))]
                lib.lp_free.argtypes = [ctypes.POINTER(ctypes.c_double), ctypes.c_size_t]
                lib.lp_free.restype = None
                if hasattr(lib, "lp_quantize"):                       # dll bản cũ chưa có hàm này: quantize tự quay về Pillow
                    lib.lp_quantize.restype = ctypes.c_int32
                    lib.lp_quantize.argtypes = [ctypes.c_char_p, ctypes.c_size_t, ctypes.c_uint32, ctypes.POINTER(ctypes.c_ubyte), ctypes.POINTER(ctypes.c_ubyte)]
                _lib = lib
            except OSError:                                           # máy chặn dll hoặc khác kiến trúc: vẫn chạy, chỉ chậm hơn
                pass
    return _lib or None


def quantize(samples: bytes, width: int, height: int, colors: int = 12) -> tuple[bytes, np.ndarray]:
    """Bảng màu `colors` màu cho ảnh RGB (3 byte mỗi điểm): trả (bảng màu 3 byte mỗi màu, mảng chỉ số cao × rộng kiểu uint8).

    Lõi Rust cắt hộp màu theo sai số lớn nhất nên nét mảnh giữ được mức xám riêng và nền trắng giữ đúng trắng; đo trên bốn tờ A1 ở 170 DPI:
    0,08 đến 0,11 s mỗi ảnh (Pillow 0,83 đến 1,16 s), sai số trung bình 0,5 đến 1,2 mức (Pillow 1,6 đến 5,1). Không có dll thì dùng Pillow.
    """
    lib, n = core(), width * height
    if len(samples) != n * 3:
        raise ValueError(f"ảnh {width}×{height} cần {n * 3} byte RGB, nhận {len(samples)}")
    if lib is not None and hasattr(lib, "lp_quantize") and 0 < colors <= 256:
        pal = (ctypes.c_ubyte * (colors * 3))()
        idx = np.empty(n, dtype=np.uint8)
        used = lib.lp_quantize(samples, n, colors, pal, idx.ctypes.data_as(ctypes.POINTER(ctypes.c_ubyte)))
        if used > 0:
            return bytes(pal)[:used * 3], idx.reshape(height, width)
    from PIL import Image
    im = Image.frombytes("RGB", (width, height), samples).quantize(colors, dither=0)
    return bytes(im.getpalette()[:colors * 3]), np.asarray(im, dtype=np.uint8)


def content(page) -> bytes:
    doc = page.parent
    return b"\n".join(doc.xref_stream(x) or b"" for x in page.get_contents())


def _plain(page) -> bytes | None:
    """Tên các ảnh của trang (cách nhau bằng byte 0) nếu trang đủ đơn giản cho lõi Rust, không thì None."""
    doc = page.parent
    if page.rotation or page.first_annot or page.first_widget or any(not v["on"] for v in doc.get_ocgs().values()):
        return None
    if any(f[2] == "Type3" for f in page.get_fonts()):
        return None
    forms = {x[1] for x in page.get_xobjects()}
    return b"\0".join(i[7].encode("latin-1", "replace") for i in page.get_images() if i[7] not in forms)


def segments(page, least: float) -> np.ndarray:
    """N×4 (x0, y0, x1, y1): đoạn thẳng nhìn thấy được, dài từ `least` pt. Nét cong (mây, cánh cửa, bo góc) đã bỏ."""
    lib = core()
    images = _plain(page) if lib else None
    if images is not None:
        raw, t = content(page), page.transformation_matrix
        out = ctypes.POINTER(ctypes.c_double)()
        n = lib.lp_segments(raw, len(raw), ctypes.byref((ctypes.c_float * 6)(t.a, t.b, t.c, t.d, t.e, t.f)), least, images, len(images), ctypes.byref(out))
        if n >= 0:
            S = np.ctypeslib.as_array(out, (n, 4)).copy() if n else np.zeros((0, 4))
            lib.lp_free(out, n)
            return S
    return _from_drawings(page, least)


def _from_drawings(page, least: float) -> np.ndarray:
    rows, single = [], []
    for d in page.get_cdrawings():
        col = d.get("color")
        if d["type"] == "f" or not col or min(col) > 0.92:
            continue
        for it in d["items"]:
            if it[0] == "l":
                rows.append((*it[1], *it[2]))
                single.append(False)
            elif it[0] == "re":
                x0, y0, x1, y1 = it[1]
                rows += ((x0, y0, x1, y0), (x1, y0, x1, y1), (x0, y1, x1, y1), (x0, y0, x0, y1))
                single += (True, True, True, True)
    if not rows:
        return np.zeros((0, 4))
    S, one = np.array(rows, float), np.array(single)
    d = S[:, 2:] - S[:, :2]
    keep = np.hypot(d[:, 0], d[:, 1]) >= least
    if len(S) > 1:
        joined = ~(one[1:] | one[:-1]) & (np.abs(S[1:, 0] - S[:-1, 2]) <= 0.3) & (np.abs(S[1:, 1] - S[:-1, 3]) <= 0.3)
        a = np.arctan2(d[:, 1], d[:, 0])
        t = (np.degrees(a[1:] - a[:-1]) + 180) % 360 - 180
        g = np.where(joined & (np.abs(t) > 3) & (np.abs(t) < 50), np.sign(t), 0)      # rẽ nhẹ về một phía; 0 là đứt quãng
        cut = np.flatnonzero(np.diff(g)) + 1
        lo, hi = np.r_[0, cut], np.r_[cut, len(g)]
        for i, j in zip(lo, hi):
            if g[i] and j - i >= 3:                                   # ba lần rẽ liền cùng phía: nét cong
                keep[i:j + 1] = False
    return S[keep]


def pack(raw: bytes, level: int = 3, threads: int = 4) -> bytes:
    """Nén Flate theo khúc, mỗi khúc một luồng, nối lại thành MỘT luồng zlib hợp lệ (cách của pigz)."""
    step = max(len(raw) // threads + 1, 1 << 20)
    cut = [raw[i:i + step] for i in range(0, len(raw), step)] or [b""]

    def one(k: int) -> bytes:
        c = zlib.compressobj(level, zlib.DEFLATED, -15, 9)
        return c.compress(cut[k]) + c.flush(zlib.Z_FINISH if k == len(cut) - 1 else zlib.Z_SYNC_FLUSH)
    with ThreadPoolExecutor(threads) as pool:
        body = b"".join(pool.map(one, range(len(cut))))
    return b"\x78\x9c" + body + zlib.adler32(raw).to_bytes(4, "big")


def set_stream(doc, xref: int, raw: bytes) -> None:
    doc.update_stream(xref, pack(raw), new=True, compress=False)
    doc.xref_set_key(xref, "Filter", "/FlateDecode")
    doc.xref_set_key(xref, "DecodeParms", "null")


_LOOKALIKE = ((b"00a0", b"0020"), (b"00ad", b"002d"), (b"037e", b"003b"), (b"a78f", b"00b7"))


def searchable(doc) -> None:
    """Gọi ngay trước khi lưu. Phông Arial dùng chung một hình cho `-` và gạch mềm, `·` và U+A78F, `;` và dấu hỏi Hy Lạp; MuPDF ghi mã sau, nên tìm "0151-01" trong PDF không ra. Trả bảng chữ về ký tự thường."""
    done = set()
    for pg in doc:
        for f in pg.get_fonts():
            if f[0] in done or f[2] != "Type0":
                continue
            done.add(f[0])
            kind, ref = doc.xref_get_key(f[0], "ToUnicode")
            raw = doc.xref_stream(int(ref.split()[0])) if kind == "xref" else b""
            if b"<a78f>" not in raw:                                  # phông của bản vẽ gốc: để nguyên
                continue
            for a, b in _LOOKALIKE:
                raw = raw.replace(b"> <" + a + b">\n", b"> <" + b + b">\n")
            doc.update_stream(int(ref.split()[0]), raw)


def show_page(pg, at, src) -> None:
    """Như `pg.show_pdf_page(at, src, 0)`. MuPDF nén lại cả trang ở mức cao nhất (6,6 s cho trang 107 MB lệnh vẽ): đưa trang rỗng vào rồi tự ghi nội dung."""
    page, raw = src[0], content(src[0])
    if len(raw) < 1 << 20 or not page.get_contents():
        pg.show_pdf_page(at, src, 0)
        return
    x = page.get_contents()[0]
    src.update_stream(x, b" ")
    page.set_contents(x)
    outer = pg.show_pdf_page(at, src, 0)
    kind, ref = pg.parent.xref_get_key(outer, "Resources/XObject/fullpage")
    form = int(ref.split()[0]) if kind == "xref" else outer
    set_stream(pg.parent, form, raw)
