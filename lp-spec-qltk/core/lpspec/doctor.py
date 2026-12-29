# -*- coding: utf-8 -*-
"""Máy này chạy được chưa:  python -m lpspec kiem-may   ->  mỗi dòng một thứ, thiếu thì nói mất chức năng gì. Mã thoát 1 khi thiếu thứ bắt buộc."""
from __future__ import annotations

import importlib
import os
import sys
import tempfile
from pathlib import Path

from . import engines, ext_revision, external, fastpdf, quantity, vni
from .config import OUT_DIR

NEED = {"pymupdf": "đọc và ghi PDF", "cv2": "so nét vẽ", "numpy": "so nét vẽ", "PIL": "ảnh cắt", "openpyxl": "sổ Excel"}
MAYBE = {"rapidocr": "đọc danh mục bản vẽ dạng ảnh", "onnxruntime": "đọc danh mục bản vẽ dạng ảnh", "fastapi": "trang web và REST API", "uvicorn": "trang web và REST API",
         "pyarrow": "bảng dữ liệu dạng Parquet", "mcp": "nối với trợ lý AI qua MCP", "ezdxf": "xuất DXF của bước điện, đọc bản vẽ cho lệnh xref", "shapely": "vùng cắt của lệnh xref", "pdf_diff": "đối chứng chữ", "reportlab": "đo khối lượng tuyến bằng opentakeoff"}


def _fonts() -> bool:
    d = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"
    return (d / "arial.ttf").is_file() and (d / "arialbd.ttf").is_file()


def _writable() -> bool:
    try:
        OUT_DIR.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryFile(dir=OUT_DIR):
            return True
    except OSError:
        return False


def checks() -> list:
    """[(tên, có không, bắt buộc không, dùng để làm gì)]"""
    def has(m: str) -> bool:                    # nạp thật: thiếu msvcp140.dll thì gói vẫn "có" mà không chạy được
        try:
            importlib.import_module(m)
            return True
        except Exception:
            return False

    tools = {**external.available(), **ext_revision.available()}
    out = [("Python 3.11 trở lên", sys.version_info >= (3, 11), True, sys.version.split()[0]),
           *[(m, has(m), True, use) for m, use in NEED.items()], *[(m, has(m), False, use) for m, use in MAYBE.items()],
           ("phông Arial", _fonts(), True, "chữ tiếng Việt trên PDF"), ("bảng giải mã VNI", bool(vni.source_path()), True, "chữ VNI trong bản vẽ AutoCAD"),
           (f"ghi được vào {OUT_DIR}", _writable(), True, "nơi để kết quả"),
           ("maiyulao-cad", ext_revision.maiyulao_exe() is not None, True, "so .dwg / .dxf"),
           ("lõi nhanh lpfast.dll", fastpdf.core() is not None, False, "đọc nét bản vẽ; thiếu thì vẫn chạy, chậm hơn"),
           ("opentakeoff", bool(tools.get("opentakeoff")), False, "đo khối lượng tuyến"),
           ("diff-pdf", bool(tools.get("diff-pdf")), False, "đối chứng độc lập cho phần so PDF"),
           ("bảng hệ BOQ", quantity.mepf_settings().is_file(), False, "xếp tuyến vào hệ theo tên lớp; thiếu thì tuyến ghi 'chưa xếp hệ'"),
           ("CadVectorExtractor", engines.CADVECTOR_EXE.is_file(), False, "chỉ dùng cho cổng kiểm khối lượng với DWG")]
    from . import cad_shopdrawing_sheet as sheet
    cad = sheet.bundle_status()
    out += [("bộ mẫu CAD của nhà thầu", cad["ok"], True, "lớp, kiểu chữ, khung tên của bản shop" + (f"; thiếu {', '.join(cad['template_missing'][:4])}" if cad["template_missing"] else "")),
            ("AutoCAD (accoreconsole)", bool(cad["converter"]), False, "xuất bản shop ra .dwg và in thử; thiếu thì chỉ có .dxf"),
            ("bảng nét in trong AutoCAD", cad["style_sheet_installed"], False, "in bản shop đúng nét; thiếu thì chép profiles\\cad\\*.ctb vào thư mục Plot Styles")]
    return out


def main() -> int:
    rows = checks()
    for name, ok, must, use in rows:
        print(f"  [{'CÓ' if ok else 'THIẾU' if must else 'không có'}] {name} — {use}")
    bad = [n for n, ok, must, _ in rows if must and not ok]
    print("KẾT QUẢ: " + ("chạy được" if not bad else f"chưa chạy được, thiếu: {', '.join(bad)}"))
    return 1 if bad else 0
