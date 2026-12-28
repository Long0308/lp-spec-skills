# -*- coding: utf-8 -*-
"""Dựng file báo giá: gọi các `build(ctx)` đúng thứ tự rồi lưu.

Thứ tự tạo sheet ở đây đúng như bộ lập gốc; thứ tự sheet trong file cuối do
`finalize` sắp lại theo `names.sheet_order(shape.quote_sheets, shape.breakdown_sheets)`."""
from __future__ import annotations

import os
from pathlib import Path
from typing import Mapping

from openpyxl import Workbook

from .context import BuildContext
from .project import Project, skill_root
from .sheets import annexes, area, area_detail, breakdown, comparison, coordination, finalize, guide, payment, quote_form, roadmap, scope, summary, unit_price

LOGO_ENV = "LP_LOGO"
LOGO_FILE = Path("assets") / "logo-ngang.png"


def default_logo_path(root: Path | None = None) -> Path:
    return (root or skill_root()) / LOGO_FILE


def resolve_logo_path(env: Mapping[str, str] | None = None, root: Path | None = None) -> Path:
    """Logo lấy từ biến môi trường LP_LOGO, không có thì dùng assets/logo-ngang.png của skill."""
    env = os.environ if env is None else env
    override = env.get(LOGO_ENV)
    return Path(override) if override else default_logo_path(root)


def require_logo(logo_path: Path) -> Path:
    if not logo_path.is_file():
        raise FileNotFoundError(
            f"Thiếu tệp logo: {logo_path}. Đặt logo vào {LOGO_FILE.as_posix()} của skill hoặc trỏ biến {LOGO_ENV} tới tệp PNG."
        )
    return logo_path


BUILD_STEPS = (
    unit_price.build,
    area.build,
    breakdown.build,
    annexes.build,
    area_detail.build,
    quote_form.build,
    summary.build,  # cần ô phòng kỹ thuật của các sheet Option
    payment.build,
    annexes.build_conditions,  # cần tỷ lệ các đợt của THANH_TOAN
    scope.build,
    comparison.build,  # sau các sheet Option; trước build_reconciliation để dòng "phải = 0" vào KIỂM ĐẦU VÀO
    roadmap.build,
    coordination.build,  # kế hoạch phối hợp: dùng ngày bắt đầu và vùng ngày lễ của LO_TRINH
    guide.build,
    summary.build_reconciliation,
    finalize.build,
)


EXCEL_FORMULA_MAX = 8192  # trần độ dài một công thức của Excel


def build_context(project: Project, logo_path: Path) -> BuildContext:
    """Dựng workbook trong bộ nhớ (chưa lưu) và trả về ngữ cảnh để kiểm tra."""
    ctx = BuildContext(wb=Workbook(), project=project, logo_path=require_logo(Path(logo_path)))
    for step in BUILD_STEPS:
        step(ctx)
    return ctx


def check_formula_lengths(wb: Workbook) -> None:
    """Công thức quá trần thì Excel từ chối mở CẢ tệp mà không nói ô nào; chặn ngay lúc dựng và nêu ô."""
    too_long = [f"{ws.title}!{cell.coordinate} ({len(cell.value)} ký tự)" for ws in wb for row in ws.iter_rows() for cell in row
                if isinstance(cell.value, str) and cell.value.startswith("=") and len(cell.value) > EXCEL_FORMULA_MAX]
    if too_long:
        raise ValueError(f"công thức dài hơn {EXCEL_FORMULA_MAX} ký tự, Excel sẽ không mở được tệp: {', '.join(too_long)}")


def build_workbook(project: Project, out_path: str | Path, logo_path: str | Path) -> Path:
    """Dựng và lưu file báo giá; trả về đường dẫn đã ghi."""
    out = Path(out_path)
    ctx = build_context(project, Path(logo_path))
    check_formula_lengths(ctx.wb)
    out.parent.mkdir(parents=True, exist_ok=True)
    ctx.wb.save(out)
    return out
