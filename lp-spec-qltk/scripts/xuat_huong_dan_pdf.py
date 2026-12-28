# -*- coding: utf-8 -*-
"""Xuất HUONG-DAN.pdf và HUONG-DAN-PROMPT.pdf từ trang .html cùng tên bằng Chrome hoặc Edge có sẵn trên máy.   python scripts/xuat_huong_dan_pdf.py

Dấu SHA-256 của trang và các hình được ghi vào PDF; dong_goi.py so dấu này nên không gói nhầm PDF cũ.
"""
from __future__ import annotations

import hashlib
import os
import re
import subprocess
import tempfile
from pathlib import Path

import pymupdf

SKILL = Path(__file__).resolve().parents[1]
PAGES = {"HUONG-DAN": "Hướng dẫn: so sánh bản vẽ cũ và mới", "HUONG-DAN-PROMPT": "Câu lệnh mẫu: so sánh hai bộ bản vẽ bằng Claude"}


def stamp(name: str) -> str:
    page = (SKILL / f"{name}.html").read_bytes().replace(b"\r\n", b"\n")
    h = hashlib.sha256(page)
    for rel in sorted(set(re.findall(r'<img src="([^"]+)"', page.decode("utf-8")))):
        h.update(rel.encode() + (SKILL / rel).read_bytes())
    return "nguon-" + h.hexdigest()


def stale() -> list[str]:
    """Tên các PDF còn thiếu hoặc cũ hơn trang nguồn."""
    out = []
    for name in PAGES:
        pdf = SKILL / f"{name}.pdf"
        if pdf.is_file():
            with pymupdf.open(pdf) as d:
                if d.metadata.get("keywords") == stamp(name):
                    continue
        out.append(pdf.name)
    return out


def main() -> int:
    roots = [os.environ.get(k, "") for k in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA")]
    exe = next((p for sub in ("Google/Chrome/Application/chrome.exe", "Microsoft/Edge/Application/msedge.exe") for r in roots if r and (p := Path(r) / sub).is_file()), None)
    if not exe:
        raise SystemExit("DỪNG: cần Chrome hoặc Edge để xuất PDF")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
        for name, title in PAGES.items():
            raw, pdf = Path(t) / f"{name}.pdf", SKILL / f"{name}.pdf"
            subprocess.run([str(exe), "--headless=new", "--disable-gpu", f"--user-data-dir={t}/ho-so", "--no-pdf-header-footer", f"--print-to-pdf={raw}", (SKILL / f"{name}.html").as_uri()], check=True, capture_output=True, timeout=90)
            with pymupdf.open(raw) as d:
                d.set_metadata({"title": title, "keywords": stamp(name)})
                d.save(pdf, garbage=4, deflate=True)
                print(f"{pdf} · {d.page_count} trang · {pdf.stat().st_size / 1024:.0f} KB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
