# -*- coding: utf-8 -*-
"""Cấu hình dùng chung của lõi lp-spec-qltk.

Mọi đường dẫn đều đổi được bằng biến môi trường để skill đóng gói mang sang máy khác.
"""
from __future__ import annotations

import json
import os
from functools import lru_cache
from pathlib import Path

PKG_DIR = Path(__file__).resolve().parent            # .../core/lpspec
SKILL_DIR = PKG_DIR.parent.parent                    # .../lp-spec-qltk
VENDOR_DIR = SKILL_DIR / "vendor"
PROFILE_DIR = SKILL_DIR / "profiles"

# Thư mục kết quả (kho trích xuất, PDF tô sai khác, báo cáo HTML)
def _default_out() -> Path:
    """Cạnh thư mục skill (…/lp-spec-qltk -> …/_out). Skill nằm trong kho skill của IDE thì để ở thư mục người dùng, không rải kết quả vào kho skill."""
    return Path.home() / "lp-spec-qltk-out" if SKILL_DIR.parent.name.lower() == "skills" else SKILL_DIR.parent / "_out"


OUT_DIR = Path(os.environ.get("LPSPEC_OUT") or _default_out())

# Công cụ ngoài (đã cài vào vendor/, xem references/cong-cu-ngoai.md)
DIFF_PDF_EXE = Path(os.environ.get("LPSPEC_DIFF_PDF", VENDOR_DIR / "diff-pdf" / "diff-pdf.exe"))
PDFCOMPARE_JAR = Path(os.environ.get("LPSPEC_PDFCOMPARE", VENDOR_DIR / "pdfcompare" / "pdfcompare-1.2.3-full.jar"))
PDFCOMP_EXE = VENDOR_DIR / "PDFComp" / "PDFComp.3.3.0" / "PDFComp.exe"

# Bảng giải mã VNI — CHỖ DUY NHẤT là lpopenbim-ai/core/vni.py (luật của skill pdf-drawing-extract §6.1).
# vendor/vni.py là bản sao NGUYÊN BYTE, cổng cong/kiem_vni.py so SHA với nguồn.
# Lõi không ghi sẵn đường dẫn của máy nào: nguồn chỉ được dùng khi LPSPEC_VNI_SOURCE trỏ tới, còn lại dùng bản vendor.
VNI_VENDORED = VENDOR_DIR / "vni.py"
VNI_SOURCE = Path(os.environ.get("LPSPEC_VNI_SOURCE") or VENDOR_DIR / "chua-dat-LPSPEC_VNI_SOURCE")

PT2MM = 25.4 / 72.0

# Bảng màu tô sai khác (dùng chung cho PDF highlight và báo cáo HTML — Blue Web, cấm cam/vàng)
COLOR_ADDED = (0x3E / 255, 0x89 / 255, 0x14 / 255)      # xanh lá  = thêm mới
COLOR_REMOVED = (0xD0 / 255, 0x00 / 255, 0x00 / 255)    # đỏ       = bị bỏ
COLOR_CHANGED = (0x0B / 255, 0x4F / 255, 0xD9 / 255)    # xanh dương = sửa giá trị
COLOR_GEOMETRY = (0x9D / 255, 0x9B / 255, 0xF5 / 255)   # tím nhạt = tuyến / thiết bị đổi
COLOR_CLOUD = (0x13 / 255, 0x46 / 255, 0x11 / 255)      # xanh đậm = mây hiệu chỉnh của thiết kế


class Skip(RuntimeError):
    """Bước không áp dụng được cho hồ sơ này (thiếu loại tờ, thiếu công cụ tuỳ chọn). Khác với hỏng: chuỗi chạy tiếp và ghi rõ lý do."""


PROJECT_ENV = "LPSPEC_PROJECT_FILE"          # biến môi trường: tiến trình con của mọi bước đều thừa hưởng


def use_job(job_dir: Path) -> None:
    """Chọn hồ sơ dự án của job (<job>/du-an.json) cho tiến trình này và mọi tiến trình con. Job cũ không có tệp đó thì dùng tokens.json nguyên bản."""
    f = Path(job_dir) / "du-an.json"
    os.environ[PROJECT_ENV] = str(f) if f.is_file() else ""


def _merge(base: dict, over: dict) -> dict:
    out = dict(base)
    for k, v in over.items():
        out[k] = _merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


@lru_cache(maxsize=8)
def _tokens(project: str, _stamp: float) -> str:
    base = json.loads((PROFILE_DIR / "tokens.json").read_text(encoding="utf-8"))
    return json.dumps(_merge(base, json.loads(Path(project).read_text(encoding="utf-8"))) if project else base, ensure_ascii=False)


def tokens() -> dict:
    """Từ điển nhận nhãn đang dùng = profiles/tokens.json + phần dự án ghi đè."""
    p = os.environ.get(PROJECT_ENV) or ""
    return json.loads(_tokens(p, os.path.getmtime(p) if p else 0.0))


def cache_dir() -> Path:
    d = OUT_DIR / "kho"
    d.mkdir(parents=True, exist_ok=True)
    return d
