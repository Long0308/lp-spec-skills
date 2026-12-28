# -*- coding: utf-8 -*-
"""Trích số liệu dự án từ các file Excel nguồn, mỗi giá trị kèm tệp, sheet, ô (và công thức).

  py -3.13 trich_excel.py --du-an da1 --ra "<thư mục>" [--thay-tep <id>=<đường dẫn> ...]

Đọc du_an/<mã>_nguon.json (tệp nguồn, sheet, chữ tiêu đề để neo, ánh xạ cột), ghi vào <thư mục>:
  trich.json   mọi giá trị trích, kèm nguồn gốc; sha256 từng tệp nguồn
  trich.md     bản tóm tắt đọc được, kèm mọi chỗ trích không chắc
`--thay-tep` đổi một tệp nguồn sang đường dẫn khác (thử cổng trên BẢN SAO). Excel nguồn chỉ được đọc.
Mã thoát: 0 xong · 2 lỗi trích hoặc lỗi dùng (thiếu tệp, thiếu tiêu đề, sai tham số). Bước kế: kiem_trich.py."""
import argparse
import json
import sys
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL_ROOT / "core"))

from lp_baogia.extract_excel import ExtractError, extract_project, load_source_spec, render_markdown  # noqa: E402


def parse_overrides(items: list[str]) -> dict[str, str]:
    """["kt_kc=D:\\a.xlsx", ...] -> {"kt_kc": "D:\\a.xlsx"}."""
    out: dict[str, str] = {}
    for item in items:
        key, sep, path = item.partition("=")
        if not sep or not key.strip() or not path.strip():
            raise ExtractError(f"--thay-tep phải có dạng <id>=<đường dẫn>, nhận '{item}'")
        out[key.strip()] = path.strip()
    return out


def write_outputs(trich: dict, out_dir: Path) -> tuple[Path, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    json_path, md_path = out_dir / "trich.json", out_dir / "trich.md"
    json_path.write_text(json.dumps(trich, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    md_path.write_text(render_markdown(trich), encoding="utf-8", newline="\n")
    return json_path, md_path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--du-an", dest="project_code", required=True, help="mã dự án, vd da1")
    parser.add_argument("--ra", dest="out_dir", required=True, help="thư mục ghi trich.json và trich.md")
    parser.add_argument("--thay-tep", dest="overrides", action="append", default=[], help="<id nguồn>=<đường dẫn> (lặp được)")
    parser.add_argument("--nguon", dest="spec_path", help="khai báo nguồn khác (mặc định du_an/<mã>_nguon.json)")
    args = parser.parse_args(argv)
    spec_path = Path(args.spec_path) if args.spec_path else SKILL_ROOT / "du_an" / f"{args.project_code}_nguon.json"
    try:
        trich = extract_project(load_source_spec(spec_path), thay_tep=parse_overrides(args.overrides))
    except ExtractError as e:
        print(f"LỖI TRÍCH: {e}", file=sys.stderr)
        return 2
    json_path, md_path = write_outputs(trich, Path(args.out_dir))
    tables = trich["bang"]
    print(f"da ghi {json_path}")
    print(f"da ghi {md_path}")
    print(f"{len(trich['tep_nguon'])} tệp nguồn · {len(tables)} bảng · {len(trich['canh_bao'])} cảnh báo trích")
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8")
    sys.exit(main())
