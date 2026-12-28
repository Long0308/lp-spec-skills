# -*- coding: utf-8 -*-
"""Sinh tài liệu kiến trúc của skill từ chính mã, hoặc kiểm tài liệu có còn khớp mã không.

  py -3.13 ve_kien_truc.py            # cập nhật các khối tự động trong references/KIEN-TRUC.md và vẽ lại references/kien-truc.html
  py -3.13 ve_kien_truc.py --kiem     # không ghi gì; mã thoát 1 nếu tài liệu hoặc trang hình lệch mã

Khối tự động (giữa hai dòng đánh dấu `tu-dong:<tên>`): module lõi, lệnh, pipeline, dataflow giữa các bước, sheet nào đọc sheet nào.
Phần viết tay ngoài các khối được giữ nguyên. Bảng sheet lấy từ công thức của một bản dựng trong bộ nhớ (`--du-an`, mặc định dự án mẫu).
Mã thoát: 0 xong hoặc khớp · 1 lệch (chỉ với --kiem) · 2 lỗi đầu vào.
"""
from __future__ import annotations

import argparse
import sys
import tempfile
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL_ROOT / "core"))

from lp_baogia import build_workbook, load_project, resolve_logo_path  # noqa: E402
from lp_baogia import arch_doc, arch_figure  # noqa: E402
from lp_baogia.workflow import DEFAULT_STEPS  # noqa: E402

DOC = SKILL_ROOT / "references" / "KIEN-TRUC.md"
PAGE = SKILL_ROOT / "references" / "kien-truc.html"
TITLE = "Kiến trúc skill lp-spec-baogia"


def generate(code: str) -> tuple[dict[str, str], str]:
    """(các khối Markdown, trang HTML) sinh từ cây mã hiện tại."""
    modules = arch_doc.collect_modules(SKILL_ROOT, "core/lp_baogia")
    scripts = arch_doc.collect_modules(SKILL_ROOT, "scripts")
    steps = arch_doc.collect_steps(DEFAULT_STEPS)
    with tempfile.TemporaryDirectory() as folder:
        links = arch_doc.sheet_links(build_workbook(load_project(code), Path(folder) / "kien_truc.xlsx", resolve_logo_path()))
    blocks = {
        "module": arch_doc.render_modules(modules),
        "lenh": arch_doc.render_modules(scripts),
        "pipeline": arch_doc.render_pipeline(steps),
        "dataflow": arch_doc.render_dataflow(steps),
        "sheet": arch_doc.render_sheets(links),
    }
    project_files = sum(1 for p in (SKILL_ROOT / "du_an").iterdir() if p.is_file())
    columns = arch_figure.default_columns(project_files, modules, len(scripts) + 1, len(steps))  # +1: tinh_lai.ps1
    return blocks, arch_figure.render_page(TITLE, columns, steps, links, modules)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--kiem", dest="check", action="store_true", help="chỉ kiểm, không ghi")
    parser.add_argument("--du-an", dest="code", default="mau", help="dự án dùng để dựng bản trong bộ nhớ lấy bảng sheet (mặc định mau)")
    args = parser.parse_args(argv)
    if not DOC.is_file():
        print(f"LỖI: chưa có {DOC}")
        return 2
    blocks, page = generate(args.code)
    text = DOC.read_text(encoding="utf-8")
    if args.check:
        stale = list(arch_doc.stale_blocks(text, blocks))
        if not PAGE.is_file() or PAGE.read_text(encoding="utf-8") != page:
            stale.append("kien-truc.html")
        print("KẾT QUẢ: ĐẠT — tài liệu kiến trúc khớp mã" if not stale else f"KẾT QUẢ: LỆCH — chạy lại ve_kien_truc.py; khối lệch: {', '.join(stale)}")
        return 1 if stale else 0
    try:
        DOC.write_text(arch_doc.refresh_markdown(text, blocks), encoding="utf-8", newline="\n")
    except ValueError as error:
        print(f"LỖI: {error}")
        return 2
    PAGE.write_text(page, encoding="utf-8", newline="\n")
    print(f"da ghi {DOC.name} ({len(blocks)} khối) và {PAGE.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
