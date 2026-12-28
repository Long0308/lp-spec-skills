# -*- coding: utf-8 -*-
"""Tách bản gửi Chủ đầu tư từ file báo giá nội bộ.

  py -3.13 xuat_ban_gui.py --du-an da1 --tu "<xlsx nội bộ>" --ra "<xlsx bản gửi>" [--nhap]

Từ chối (mã 1) khi file nội bộ chưa qua cổng, thuế suất chưa chốt hoặc còn chữ nội bộ.
--nhap: vẫn ghi bản NHÁP khi lý do duy nhất là thuế suất chưa chốt (tên tệp phải có chữ NHAP). Script không gửi đi đâu."""
import argparse
import io
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "core"))

from lp_baogia import check_workbook, load_project  # noqa: E402
from lp_baogia.client_edition import UNSET_TAX, find_blockers, hidden_sheet_names, make_client_workbook, quote_totals  # noqa: E402
from lp_baogia.shape import shape_of_project  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Tách bản gửi Chủ đầu tư")
    parser.add_argument("--du-an", dest="code", required=True)
    parser.add_argument("--tu", dest="source", required=True, help="file nội bộ đã tính lại")
    parser.add_argument("--ra", dest="out", required=True)
    parser.add_argument("--nhap", action="store_true", help="cho ghi bản nháp khi thuế suất chưa chốt")
    args = parser.parse_args(argv)
    source, out = Path(args.source), Path(args.out)
    if source.resolve() == out.resolve():
        parser.error("--ra trùng file nội bộ")
    if not check_workbook(source).passed:
        print("TỪ CHỐI: file nội bộ chưa qua cổng, chạy kiem_bao_gia.py")
        return 1
    project = load_project(args.code)
    shape = shape_of_project(project)  # số phương án và tên sheet lấy từ dữ liệu dự án
    wb = make_client_workbook(source, project.client_rewrites, shape.quote_sheets)  # quy tắc viết lại của lõi + của dự án
    blockers = find_blockers(wb, project.confidential_names, hidden_sheet_names(shape.quote_sheets, shape.breakdown_sheets))
    tax = [b for b in blockers if UNSET_TAX in b]
    for b in blockers:
        print("  CHẶN  " + b)
    draft_ok = args.nhap and len(tax) == len(blockers) and "NHAP" in out.stem.upper()
    if blockers and not draft_ok:
        print(f"TỪ CHỐI: {len(blockers)} ô chặn ({len(tax)} ô do thuế suất chưa chốt)")
        return 1
    out.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out)
    print(f"{'BẢN NHÁP' if blockers else 'BẢN GỬI'}: {out} · {len(wb.sheetnames)} sheet · tổng chưa VAT " + " / ".join(f"{t:,.0f}" for t in quote_totals(wb)))
    return 0


if __name__ == "__main__":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
    sys.exit(main())
