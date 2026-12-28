# -*- coding: utf-8 -*-
"""Trạng thái dùng chung giữa các bước dựng sheet.

Mỗi hàm `build(ctx)` đọc những gì bước trước đã ghi vào `BuildContext` (địa chỉ ô
đơn giá, dòng diện tích, kết quả các sheet diễn giải…) và ghi thêm kết quả của
mình. Không có biến toàn cục."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Mapping

from openpyxl import Workbook
from openpyxl.worksheet.worksheet import Worksheet

from .input_kinds import (  # noqa: F401 — KIND_* được các sheet và cổng nhập từ đây
    INPUT_KINDS, KIND_CHOICE, KIND_DATE, KIND_NON_NEGATIVE, KIND_POSITIVE, KIND_RATIO, KIND_TAX, KIND_TEXT, NUMERIC_KINDS,
)
from .names import SHEET_AREA, SHEET_PAYMENT
from .project import AreaRef, OptionSpec, Project
from .shape import ProjectShape, shape_of_project


@dataclass(frozen=True)
class OptionResult:
    """Kết quả một sheet DIEN_GIAI_OPx."""

    sheet_name: str
    ws: Worksheet
    subtotal_ref: str  # ô CỘNG TRƯỚC THUẾ
    total_ref: str  # ô TỔNG GIÁ TRỊ
    item_refs: Mapping[int, str]  # dòng -> địa chỉ ô thành tiền


@dataclass(frozen=True)
class SummaryResult:
    ws: Worksheet
    subtotal_row: int


@dataclass(frozen=True, order=True)
class LayoutRow:
    """Một dòng trong bố cục sheet báo giá: dòng hạng mục, dòng khối hay dòng mục."""

    row: int
    kind: str  # "dong" | "khoi" | "muc"
    first: int | None = None  # với "muc": dòng đầu và dòng cuối của mục
    last: int | None = None


@dataclass(frozen=True)
class QuoteFormResult:
    ws: Worksheet
    total_ref: str  # ô TỔNG (CHƯA BAO GỒM VAT), có tên sheet
    techroom_total_ref: str  # ô tổng các dòng Technical Room modeling trong khối kiểm soát, có tên sheet
    layout: tuple[LayoutRow, ...]
    last_row: int
    section_rows: Mapping[str, int]  # mã mục -> dòng mục trên sheet
    section_control_rows: Mapping[str, int]  # mã mục -> dòng trong khối kiểm soát giá (cột K-M)
    ratio_rows: Mapping[str, int]  # khoá tỷ lệ ("xd", tên khối, "services", "techroom") -> dòng cột L
    control_rows: Mapping[str, int]  # "total" | "breakdown" | "techroom" | "diff" | "average" -> dòng cột L


@dataclass(frozen=True)
class PaymentResult:
    ws: Worksheet
    total_row: int  # dòng "Tổng giá trị gói thầu (Chưa VAT)"
    line_rows: tuple[int, ...]  # 10 dòng giá trị thanh toán theo kỳ
    schedule_first_row: int
    schedule_last_row: int
    first_item_row: int = 0  # dòng đầu của phần chép từ báo giá
    last_quote_row: int = 0  # dòng cuối của phần chép từ báo giá
    vo_rows: tuple[int, ...] = ()  # các dòng nhập công tác phát sinh
    quote_total_row: int = 0  # dòng "Trong đó: các dòng theo báo giá"
    vo_total_row: int = 0  # dòng "Trong đó: công tác phát sinh"
    contract_total_row: int = 0  # dòng "Tổng giá trị gói thầu (gồm VAT)"
    section_e_rows: tuple[int, ...] = ()  # 6 dòng mục E của Bill trong thân bảng (Thành tiền là ô nhập)
    e_total_row: int = 0  # dòng "Trong đó: mục E" (chưa VAT, có dấu)
    e_contract_row: int = 0  # dòng "Mục E gồm VAT"
    check_rows: tuple[int, ...] = ()  # các dòng Kiểm 1–6
    quantity_check_row: int = 0  # dòng Kiểm 7: KL thực tế so với KL hợp đồng
    base_contract_row: int = 0  # dòng "Giá trị hợp đồng gốc gồm VAT" (phần báo giá)
    vo_contract_row: int = 0  # dòng "Phần phát sinh gồm VAT"
    vo_paid_row: int = 0  # ô nhập đã thanh toán phần phát sinh và mục E ở các kỳ trước
    progress_cell: str = ""  # ô % thực hiện phần báo giá (ví dụ K225)


# ---------------------------------------------------------------- sổ đăng ký ô nhập (cổng G6 thử sai mọi ô nhập)
@dataclass(frozen=True)
class InputCell:
    """Một ô nhập (hoặc một vùng ô nhập cùng loại) đã khai báo lúc dựng: sheet, địa chỉ (A1 hoặc A1:B9), loại, ý nghĩa."""

    sheet: str
    ref: str
    kind: str
    label: str


@dataclass(frozen=True)
class CheckCell:
    """Một ô Kiểm ra chữ; `ok_text` là chữ khi ổn. Dòng "Kiểm đầu vào" của TONG_HOP đếm các ô khác ok_text."""

    sheet: str
    ref: str  # dạng $C$28
    ok_text: str
    label: str

    @property
    def address(self) -> str:
        return f"'{self.sheet}'!{self.ref}" if " " in self.sheet else f"{self.sheet}!{self.ref}"


@dataclass
class BuildContext:
    wb: Workbook
    project: Project
    logo_path: Path
    price_refs: dict[str, str] = field(default_factory=dict)  # mã đơn giá -> DON_GIA!$C$n
    unit_price_rows: dict[str, int] = field(default_factory=dict)  # mã đơn giá -> dòng trong DON_GIA
    check_refs: dict[str, str] = field(default_factory=dict)  # mã ô kiểm ra chữ (unit_price.CHECK_*, area.CHECK_AREA…) -> Sheet!$C$n
    inputs: list[InputCell] = field(default_factory=list)  # sổ đăng ký ô nhập, ghi ra sheet O_NHAP ở bước finalize
    input_checks: list[CheckCell] = field(default_factory=list)  # các ô Kiểm ra chữ được gom về dòng "Kiểm đầu vào" của TONG_HOP
    total_area_ref: str = ""
    floor_first_row: int = 0
    floor_last_row: int = 0
    floor_total_row: int = 0
    block_rows: dict[str, int] = field(default_factory=dict)  # khối -> dòng bảng theo khối của DIEN_TICH
    options: tuple[OptionResult, ...] = ()
    summary: SummaryResult | None = None
    quote_forms: tuple[QuoteFormResult, ...] = ()
    payment: PaymentResult | None = None
    shape: ProjectShape = None  # type: ignore[assignment]  # hình dạng file (số phương án, tên sheet, hệ cơ điện); trống thì đọc từ dự án khi tạo

    def __post_init__(self) -> None:
        if self.shape is None:
            self.shape = shape_of_project(self.project)

    # ------------------------------------------------------------ sổ ô nhập / ô kiểm
    def register_input(self, sheet: str, ref: str, kind: str, label: str) -> None:
        """Khai một ô nhập (hoặc vùng cùng loại) cho cổng G6; loại phải nằm trong INPUT_KINDS."""
        if kind not in INPUT_KINDS:
            raise ValueError(f"Loại ô nhập không biết: {kind!r} ({sheet}!{ref}); dùng một trong {INPUT_KINDS}")
        self.inputs.append(InputCell(sheet, ref.replace("$", ""), kind, label))

    def register_check(self, key: str, sheet: str, ref: str, ok_text: str, label: str) -> str:
        """Khai một ô Kiểm ra chữ: ghi vào check_refs (khoá) và input_checks (gom về TONG_HOP). Trả về địa chỉ đầy đủ."""
        cell = CheckCell(sheet, ref if ref.startswith("$") else f"${ref[0]}${ref[1:]}", ok_text, label)
        self.input_checks.append(cell)
        self.check_refs[key] = cell.address
        return cell.address

    # ------------------------------------------------------------ diện tích
    def floor_names(self) -> list[str]:
        return [fl.name for fl in self.project.area.floors]

    def floor_row(self, name: str) -> int:
        """Dòng của một tầng trong DIEN_TICH; sai tên thì báo lỗi kèm tên."""
        names = self.floor_names()
        if name not in names:
            raise KeyError(f"Không có tầng {name!r} trong DIEN_TICH của dự án {self.project.code}")
        return self.floor_first_row + names.index(name)

    def block_total_ref(self, block: str) -> str:
        return self.block_col_ref(block, "H")

    def block_col_ref(self, block: str, col: str) -> str:
        if block not in self.block_rows:
            raise KeyError(f"Không có khối {block!r} trong DIEN_TICH của dự án {self.project.code}")
        return f"{SHEET_AREA}!${col}${self.block_rows[block]}"

    def group_area_formula(self, mep_plan: str) -> str:
        d0, d1 = self.floor_first_row, self.floor_last_row
        return f'SUMIF({SHEET_AREA}!$D${d0}:$D${d1},"{mep_plan}",{SHEET_AREA}!$H${d0}:$H${d1})'

    def tower_groups(self) -> list[str]:
        """Nhóm mặt bằng của khối tháp theo thứ tự xuất hiện, không trùng."""
        out: list[str] = []
        for fl in self.project.area.floors:
            if fl.block == self.project.area.tower_block and fl.mep_plan not in out:
                out.append(fl.mep_plan)
        return out

    def area_ref(self, ref: AreaRef) -> str:
        if ref.kind == "total":
            return self.total_area_ref
        if ref.kind == "block":
            return self.block_total_ref(ref.key)
        if ref.kind == "floor":
            return f"{SHEET_AREA}!$H${self.floor_row(ref.key)}"
        if ref.kind == "group":
            return self.group_area_formula(ref.key)
        raise ValueError(f"Loại tham chiếu diện tích không biết: {ref.kind!r}")

    def option_area_ref(self, option: OptionSpec) -> str:
        """Diện tích sàn thuộc phạm vi dựng của một phương án: tổng diện tích, hoặc cộng các khối trong `block_scope`."""
        if not option.block_scope:
            return self.total_area_ref
        return "(" + "+".join(self.block_total_ref(b) for b in option.block_scope) + ")"

    def resolve_package(self, template: str, option: OptionSpec) -> str:
        """Điền mẫu số lượng hay đơn giá của dòng chi phí theo gói, dùng mã số lượng riêng của phương án nếu có."""
        for shared, own in option.package_quantities.items():
            template = template.replace("{DG[" + shared + "]}", "{DG[" + own + "]}")
        return self.resolve(template)

    # ------------------------------------------------------------ mẫu công thức
    def resolve(self, template: str) -> str:
        """Điền địa chỉ ô vào mẫu: {DT_TONG}, {DG[mã]}, {DT_KHOI[khối]}, {DT_KHOI_E[khối]},
        {LICH_K[n]} (ô % GTHĐ của đợt n trong THANH_TOAN, chỉ có sau khi dựng sheet đó)…"""
        mapping = {
            "DT_TONG": self.total_area_ref,
            "DG": _StrictMap(self.price_refs, "đơn giá"),
            "DT_KHOI": _StrictMap({k: self.block_total_ref(k) for k in self.block_rows}, "khối"),
            "LICH_K": _StrictMap(self._schedule_share_refs(), "đợt thanh toán (THANH_TOAN chưa dựng?)"),
        }
        for col in "EFGI":
            mapping[f"DT_KHOI_{col}"] = _StrictMap({k: self.block_col_ref(k, col) for k in self.block_rows}, "khối")
        return template.format_map(mapping)

    def _schedule_share_refs(self) -> dict[int, str]:
        if self.payment is None:
            return {}
        first, last = self.payment.schedule_first_row, self.payment.schedule_last_row
        return {n: f"{SHEET_PAYMENT}!$K${first + n - 1}" for n in range(1, last - first + 2)}

    # ------------------------------------------------------------ kết quả bắt buộc
    def require_options(self) -> tuple[OptionResult, ...]:
        if len(self.options) != self.project.n_options:
            raise RuntimeError(f"Chưa dựng đủ {self.project.n_options} sheet diễn giải trước bước này")
        return self.options

    def require_summary(self) -> SummaryResult:
        if self.summary is None:
            raise RuntimeError("Chưa dựng sheet TONG_HOP trước bước này")
        return self.summary

    def require_quote_forms(self) -> tuple[QuoteFormResult, ...]:
        if len(self.quote_forms) != self.project.n_options:
            raise RuntimeError(f"Chưa dựng đủ {self.project.n_options} sheet báo giá theo form trước bước này")
        return self.quote_forms

    def require_payment(self) -> PaymentResult:
        if self.payment is None:
            raise RuntimeError("Chưa dựng sheet THANH_TOAN trước bước này")
        return self.payment


class _StrictMap(dict):
    """dict báo lỗi rõ khoá khi mẫu công thức tham chiếu mã không có."""

    def __init__(self, data: Mapping[str, str], what: str) -> None:
        super().__init__(data)
        self._what = what

    def __missing__(self, key: str) -> str:
        raise KeyError(f"Mẫu công thức tham chiếu {self._what} {key!r} không có trong dự án")
