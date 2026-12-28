# -*- coding: utf-8 -*-
"""Sinh NHÁP phần số liệu của du_an/<mã>.py từ bản trích Excel (trich.json); hoặc đối chiếu bản nháp với số liệu gõ tay.

  py -3.13 sinh_du_an.py --du-an da1 --trich "<thư mục có trich.json>" --ra "<tệp nháp .py>"
  py -3.13 sinh_du_an.py --du-an da1 --trich "<thư mục có trich.json>" --doi-chieu [--ra "<tệp nháp .py>"]

Bước trước: trich_excel.py (ra trich.json, mỗi giá trị kèm tệp, sheet, ô). Bản nháp có FLOORS (bảng tầng), BLOCKS,
TOWER_BLOCK, TOWER_NAMES, UNITS_BY_TOWER (số căn từng tháp), UNIT_PRICE_ROWS (các dòng đơn giá có trong nguồn); mỗi dòng
kèm `# <tệp> · <sheet>!<ô>`. Giá trị nguồn không có thì `None  # CHƯA CÓ NGUỒN` và nằm trong NO_SOURCE ở cuối tệp.
Nhóm mặt bằng lấy theo cột KIẾN TRÚC của Excel, cần người soát theo bản vẽ cơ điện; không đoán nhóm cơ điện.
`--doi-chieu` so khối sinh ra với du_an/<mã>.py đang có và in từng chỗ khác (tầng, trường, hai giá trị, ô nguồn).

Không sửa du_an/<mã>.py hay tệp có sẵn nào; không ghi đè tệp đã có nếu thiếu --ghi-de; không bao giờ ghi đè du_an/<mã>.py.
Mã thoát: 0 xong (đối chiếu: không lệch số liệu bắt buộc) · 1 đối chiếu có chỗ lệch bắt buộc · 2 lỗi đầu vào hoặc lỗi dùng."""
import argparse
import json
import sys
from pathlib import Path
from typing import Any

SKILL_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL_ROOT / "core"))

from lp_baogia.project import load_project, project_file  # noqa: E402
from lp_baogia.project_draft import (  # noqa: E402
    DraftError,
    NO_SOURCE_MARK,
    build_draft,
    compare_with_hand,
    format_compare_report,
    hand_from_project,
    render_module,
)


class InputError(Exception):
    """Đầu vào thiếu hoặc hỏng (không phải lỗi dữ liệu): thoát mã 2."""


def load_json(path: Path, what: str) -> Any:
    if not path.is_file():
        raise InputError(f"không thấy {what}: {path}")
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise InputError(f"{what} {path} không phải JSON hợp lệ: {e}") from e


def resolve_output(out: Path, project_py: Path, overwrite: bool) -> Path:
    """Đường dẫn ghi nháp. Không bao giờ trùng du_an/<mã>.py; tệp đã có thì chỉ ghi đè khi có --ghi-de."""
    target = out.resolve()
    if target == project_py.resolve():
        raise InputError(f"từ chối ghi vào {project_py}: đó là số liệu thật của dự án, bản nháp phải ra tệp khác")
    if target.exists() and not overwrite:
        raise InputError(f"{target} đã có; thêm --ghi-de nếu muốn ghi đè bản nháp cũ")
    return target


def write_draft(text: str, target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8", newline="\n")


def run(args: argparse.Namespace) -> int:
    trich_path = Path(args.trich)
    trich = load_json(trich_path / "trich.json" if trich_path.is_dir() else trich_path, "trich.json")
    spec = load_json(Path(args.spec_path) if args.spec_path else SKILL_ROOT / "du_an" / f"{args.code}_nguon.json", "khai báo nguồn")
    draft = build_draft(trich, spec)
    if args.out:
        target = resolve_output(Path(args.out), project_file(args.code), args.overwrite)
        write_draft(render_module(draft), target)
        print(f"da ghi {target}")
        print(f"{len(draft.floors)} tầng · {len(draft.tower_names)} tháp · {len(draft.prices)} dòng đơn giá · "
              f"{len(draft.gaps)} mục {NO_SOURCE_MARK} hoặc cần soát (NO_SOURCE ở cuối tệp)")
    if not args.compare:
        return 0
    try:
        project = load_project(args.code)
    except (FileNotFoundError, ImportError, AttributeError, SyntaxError, TypeError, ValueError, NameError) as e:
        raise InputError(f"không nạp được du_an/{args.code}.py để đối chiếu: {type(e).__name__}: {e}") from e
    report = compare_with_hand(draft, hand_from_project(project))
    print("\n".join(format_compare_report(args.code, report)))
    return 1 if report.hard_diffs else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--du-an", dest="code", required=True, help="mã dự án, vd da1")
    parser.add_argument("--trich", required=True, help="thư mục có trich.json, hoặc đường dẫn trich.json")
    parser.add_argument("--ra", dest="out", help="tệp Python nháp sẽ ghi (bắt buộc nếu không có --doi-chieu)")
    parser.add_argument("--doi-chieu", dest="compare", action="store_true", help="so với du_an/<mã>.py đang có, in từng chỗ khác")
    parser.add_argument("--ghi-de", dest="overwrite", action="store_true", help="cho ghi đè tệp nháp cũ (không bao giờ ghi đè du_an/<mã>.py)")
    parser.add_argument("--nguon", dest="spec_path", help="khai báo nguồn khác (mặc định du_an/<mã>_nguon.json)")
    args = parser.parse_args(argv)
    if not args.out and not args.compare:
        print("LỖI DÙNG: cần --ra <tệp nháp> hoặc --doi-chieu (hoặc cả hai)", file=sys.stderr)
        return 2
    try:
        return run(args)
    except (InputError, DraftError) as e:
        print(f"LỖI SINH NHÁP: {e}", file=sys.stderr)
        return 2
    except KeyError as e:
        print(f"LỖI SINH NHÁP: thiếu khoá {e!r} trong trich.json hoặc khai báo nguồn", file=sys.stderr)
        return 2


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8")
    sys.exit(main())
