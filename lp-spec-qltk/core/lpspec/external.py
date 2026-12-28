# -*- coding: utf-8 -*-
"""Lớp bọc các công cụ so sánh PDF mã nguồn mở (đã cài trong vendor/ và venv).

Vai trò của từng công cụ trong pipeline — lõi KHÔNG phụ thuộc kết luận của chúng, chúng là
ĐỐI CHỨNG ĐỘC LẬP cho bộ so của lõi (người làm không tự chấm):

  diff-pdf      vslavik/diff-pdf 0.6.0      GPL-2.0   exit 0 = giống, 1 = khác; xuất PDF chồng lệch
  pdf-diff      JoshData/pdf-diff 0.9.3     CC0       khối chữ đổi + bbox (dựa pdftotext của Poppler)
  pdfcompare    red6/pdfcompare 1.2.3       Apache-2  so điểm ảnh bằng PDFBox; xuất PDF diff (cần Java)
  compare-pdf   Formartha/compare-pdf 0.2   MIT       mở cửa sổ cv2.imshow -> chỉ dùng soi tay
  PDFComp       wiera987/PDFComp 3.3.0      Apache-2  giao diện Windows soi hai tờ cạnh nhau
  diff-pdf-action nowsprinting v1.2.3       MIT       bọc diff-pdf cho GitHub Actions (.github/workflows)

Mọi công cụ dòng lệnh nhận đường dẫn ASCII: diff-pdf KHÔNG mở được đường dẫn có dấu tiếng Việt
(đo 22/12/2026: "Error opening ... So S?nh Thi?t K?"), nên luôn gọi qua file đã đưa vào stage/.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import time
from pathlib import Path

from .config import DIFF_PDF_EXE, PDFCOMP_EXE, PDFCOMPARE_JAR


def _use_poppler() -> bool:
    """Git for Windows kèm một pdftotext khác (Xpdf, không có -bbox) và hay đứng trước trên PATH: đưa thư mục Poppler lên đầu PATH của tiến trình này."""
    for d in os.environ.get("PATH", "").split(os.pathsep):
        exe = shutil.which("pdftotext", path=d) if d else None
        if exe and b"oppler" in subprocess.run([exe, "-v"], capture_output=True, timeout=20).stderr:
            os.environ["PATH"] = d + os.pathsep + os.environ["PATH"]
            return True
    return False


def available() -> dict:
    return {
        "diff-pdf": DIFF_PDF_EXE.is_file(),
        "pdfcompare": PDFCOMPARE_JAR.is_file() and shutil.which("java") is not None,
        "pdf-diff": _has_module("pdf_diff") and _use_poppler(),
        "compare-pdf": _has_module("compare_pdf"),
        "PDFComp": PDFCOMP_EXE.is_file(),
    }


def _has_module(name: str) -> bool:
    import importlib.util
    return importlib.util.find_spec(name) is not None


def diff_pdf(old: Path, new: Path, out_pdf: Path | None = None, dpi: int = 150, timeout: int = 300) -> dict:
    """exit 0 = hai file giống hệt về hình, 1 = có khác, >1 = lỗi công cụ."""
    cmd = [str(DIFF_PDF_EXE)]
    if out_pdf is not None:
        cmd += [f"--output-diff={out_pdf}", "--mark-differences", f"--dpi={dpi}"]
    cmd += [str(old), str(new)]
    t0 = time.perf_counter()
    cp = subprocess.run(cmd, capture_output=True, timeout=timeout)
    return {"tool": "diff-pdf", "exit": cp.returncode, "seconds": round(time.perf_counter() - t0, 2),
            "out": str(out_pdf) if out_pdf and Path(out_pdf).is_file() else ""}


def pdf_diff_changes(old: Path, new: Path) -> dict:
    """Khối chữ đổi theo JoshData/pdf-diff. Trả số khối mỗi bên và danh sách (chữ, bbox)."""
    if not _use_poppler():
        raise RuntimeError("không thấy pdftotext của Poppler trên PATH")
    import pdf_diff.command_line as pd
    t0 = time.perf_counter()
    changes = [c for c in pd.compute_changes(str(old), str(new)) if c != "*"]
    side = {0: [], 1: []}
    for c in changes:
        side[c["pdf"]["index"]].append({"text": c["text"].strip(),
                                        "box": [c["x"], c["y"], c["x"] + c["width"], c["y"] + c["height"]]})
    return {"tool": "pdf-diff", "seconds": round(time.perf_counter() - t0, 2),
            "n_old": len(side[0]), "n_new": len(side[1]), "old": side[0], "new": side[1]}


def pdfcompare(old: Path, new: Path, out_prefix: Path, timeout: int = 600) -> dict:
    """exit 0 = giống, 1 = khác. File kết quả: <out_prefix>.pdf"""
    t0 = time.perf_counter()
    cp = subprocess.run(["java", "-jar", str(PDFCOMPARE_JAR), str(old), str(new), "-o", str(out_prefix)],
                        capture_output=True, timeout=timeout)
    out = Path(str(out_prefix) + ".pdf")
    return {"tool": "pdfcompare", "exit": cp.returncode, "seconds": round(time.perf_counter() - t0, 2),
            "out": str(out) if out.is_file() else ""}


def open_pdfcomp(old: Path, new: Path) -> bool:
    """Mở PDFComp để người rà soi tay hai tờ cạnh nhau (không chặn)."""
    if not PDFCOMP_EXE.is_file():
        return False
    subprocess.Popen([str(PDFCOMP_EXE), str(old), str(new)])
    return True
