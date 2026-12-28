# -*- coding: utf-8 -*-
"""Mô tả dữ liệu một dự án báo giá BIM và hàm nạp `du_an/<mã>.py`.

Mọi số liệu và câu chữ riêng của dự án nằm trong các dataclass dưới đây; core chỉ
biết bố cục form. Một số ô là MẪU CÔNG THỨC: chuỗi có chỗ trống kiểu
`{DT_TONG}`, `{DG[KT]}`, `{DT_KHOI[Khối đế]}`, `{DT_KHOI_E[Khối đế]}`; core điền địa
chỉ ô thật khi dựng (xem `BuildContext.resolve`).

Ví dụ: dự án mã `da1` nằm ở `du_an/da1.py`, module phải có biến `PROJECT`.
"""
from __future__ import annotations

import importlib.util
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal, Mapping

from .names import sheet_order

PROJECT_ATTR = "PROJECT"
STATUS_NOT_INCLUDED = "Chưa gồm trong giá"  # đơn giá 0 vì việc đó CHƯA tính (khác với 0 vì đã gồm trong đơn giá khác)
STATUS_ASSUMED = "GIẢ ĐỊNH"  # nhãn trạng thái của số chưa đo; cổng kiểm đếm chữ này


@dataclass(frozen=True)
class SheetText:
    """Tiêu đề và dòng phụ của một sheet."""

    title: str
    subtitle: str | None = None


# ---------------------------------------------------------------- DON_GIA
@dataclass(frozen=True)
class UnitPriceRow:
    code: str
    name: str
    value: float | str  # số hoặc công thức Excel (bắt đầu bằng "=")
    unit: str
    source: str
    status: str


@dataclass(frozen=True)
class UnitPriceCheck:
    """Dòng kiểm dưới bảng đơn giá: nhãn + công thức (phải = 0)."""

    label: str
    formula: str


@dataclass(frozen=True)
class BlockPrice:
    """Đơn giá cơ điện riêng của một khối (ví dụ tầng hầm). Mã riêng của một hệ phải là `<mã hệ>_<hậu tố>` (P → P_HAM):
    máy đọc ngược file dựa vào dạng này để không nhầm đơn giá riêng thành một hệ mới."""

    block: str
    suffix: str  # "HAM" → P_HAM, M_HAM…
    total_code: str  # mã dòng công thức cộng các hệ của khối (dùng ở bảng diễn giải)

    def code_of(self, system_code: str) -> str:
        return f"{system_code}_{self.suffix}"


@dataclass(frozen=True)
class UnitPriceSpec:
    text: SheetText
    rows: tuple[UnitPriceRow, ...]
    check: UnitPriceCheck
    confirmed_status: str  # trạng thái được tô xanh (số đã được chốt)
    extra_checks: tuple[UnitPriceCheck, ...] = ()  # kiểm thêm, ví dụ tổng đơn giá riêng của một khối trừ số chốt của khối đó
    block_prices: tuple["BlockPrice", ...] = ()  # khối có đơn giá cơ điện riêng; khối không khai dùng đơn giá chung


# ---------------------------------------------------------------- DIEN_TICH
@dataclass(frozen=True)
class FloorRow:
    name: str
    block: str
    mep_plan: str  # nhóm mặt bằng cơ điện
    sub_areas: tuple[float, float, float]  # ba cột diện tích thành phần (E, F, G)
    total: float
    units: int | None


@dataclass(frozen=True)
class BlockRow:
    name: str
    plan_count: int  # số mặt bằng, chỉ để đối chiếu; ô trong file tính bằng công thức


@dataclass(frozen=True)
class AreaSpec:
    text: SheetText
    headers: tuple[str, ...]  # 9 cột: STT, Tầng, Khối, Mặt bằng, 3 diện tích thành phần, Tổng, Số căn
    floors: tuple[FloorRow, ...]
    blocks: tuple[BlockRow, ...]
    tower_block: str  # tên khối có nhóm mặt bằng điển hình (hành lang)
    tower_names: tuple[str, ...]
    units_by_tower: Mapping[str, tuple[int, ...]]  # tầng -> số căn từng tháp
    notes: tuple[str, ...]
    source: str = ""  # tờ bản vẽ / tài liệu lấy diện tích (dùng khi xuất dữ liệu web)
    podium_block: str = ""  # khối có giảm trừ theo diện tích thương mại dịch vụ ở phương án giảm trừ; để trống nếu dự án không giảm trừ kiểu này

    def __post_init__(self) -> None:
        if len(self.headers) != 9:
            raise ValueError(f"DIEN_TICH cần đúng 9 tiêu đề cột, đang có {len(self.headers)}")
        for fl in self.floors:
            if len(fl.sub_areas) != 3:
                raise ValueError(f"Tầng {fl.name!r}: cần đúng 3 diện tích thành phần")


# ---------------------------------------------------------------- DIEN_GIAI_OPx
@dataclass(frozen=True)
class Discipline:
    """Một bộ môn: mã (trùng mã đơn giá), tên, phạm vi, hồ sơ căn cứ."""

    code: str
    name: str
    scope: str
    documents: str


@dataclass(frozen=True)
class BreakdownItem:
    """Một dòng có thành tiền trong bảng diễn giải; quantity/price là mẫu công thức."""

    stt: str
    name: str
    scope: str
    basis: str
    unit: str
    quantity: str
    price: str
    note: str


@dataclass(frozen=True)
class PendingItem:
    """Dòng chưa tính trong giá (mục D)."""

    name: str
    scope: str
    basis: str
    unit: str
    note: str


@dataclass(frozen=True)
class BreakdownTexts:
    lod_mep: str
    mep_basis_prefix: str
    construction_items: tuple[BreakdownItem, ...]  # A1, A2
    service_items: tuple[BreakdownItem, ...]  # C1..C3 (chỉ phương án có dịch vụ phối hợp)
    package_items: tuple[BreakdownItem, ...] = ()  # chi phí theo gói (phần cứng, phần mềm…), mọi phương án; khối lượng và đơn giá là "={DG[mã]}"


@dataclass(frozen=True)
class OptionSpec:
    sheet_name: str
    title: str
    subtitle: str
    mep_area_text: str
    has_services: bool
    pending_items: tuple[PendingItem, ...]
    deductions: tuple[BreakdownItem, ...] = ()
    deduction_title: str | None = None
    block_scope: tuple[str, ...] = ()  # phương án chỉ dựng mô hình ở các khối này của DIEN_TICH; rỗng = mọi khối
    package_quantities: Mapping[str, str] = field(default_factory=dict)  # số lượng gói riêng của phương án: mã số lượng chung -> mã riêng ở DON_GIA
    services_by_ratio: bool = False  # xung đột, bản vẽ combine nhân cùng tỷ lệ % của khối với cơ điện (chỉ tính trên phần có dựng); phải kèm dòng giảm trừ tương ứng
    has_riser: bool | None = None  # có combine trục đứng (dòng TD × SL_TD) không; None = đi cùng has_services; False = có bản vẽ combine mà không có trục đứng

    @property
    def includes_riser(self) -> bool:
        """Phương án có combine trục đứng không (mặc định đi cùng bản vẽ combine, `has_services`)."""
        return self.has_services if self.has_riser is None else self.has_riser

    def covers(self, block: str) -> bool:
        """Khối có thuộc phạm vi dựng mô hình của phương án không."""
        return not self.block_scope or block in self.block_scope

    def __post_init__(self) -> None:
        if self.block_scope and (self.deductions or self.includes_riser):
            raise ValueError(f"{self.sheet_name}: phương án chỉ dựng một số khối chưa hỗ trợ kèm giảm trừ hay combine trục đứng "
                             "(bản vẽ combine thì được: tính trên các khối trong phạm vi)")
        if self.services_by_ratio and not (self.has_services and self.deductions):
            raise ValueError(f"{self.sheet_name}: services_by_ratio chỉ dùng cho phương án có bản vẽ combine và có giảm trừ")
        if self.deductions and not self.deduction_title:
            raise ValueError(f"{self.sheet_name}: có giảm trừ thì phải có tiêu đề nhóm giảm trừ")


# ---------------------------------------------------------------- TONG_HOP
@dataclass(frozen=True)
class SummaryRow:
    name: str
    item_codes: tuple[str, ...]  # STT các dòng trong sheet diễn giải được cộng lại
    note: str


@dataclass(frozen=True)
class SummarySpec:
    text: SheetText
    rows: tuple[SummaryRow, ...]
    average_note: str
    scope_rows: tuple[tuple[str, str, str, str, str], ...]
    decisions: tuple[str, ...]


@dataclass(frozen=True)
class ComparisonSpec:
    """Lời giải trình của sheet SO_SANH (sheet này có trong bản gửi Chủ đầu tư nên không ghi chữ nội bộ)."""

    price_notes: Mapping[str, str] = field(default_factory=dict)  # mã mục của form, hoặc phong_kt / xung_dot / combine -> giải trình
    steps: tuple[str, ...] = ()  # lý do chênh từ phương án k lên k+1; để trống thì không có bảng 3


# ---------------------------------------------------------------- phụ lục
@dataclass(frozen=True)
class QuestionRow:
    topic: str
    question: str
    reason: str
    impact: str
    assumption: str
    basis: str
    group: str = ""  # nhóm câu hỏi; đổi nhóm thì sheet có một dòng tiêu đề nhóm, rỗng thì không chia nhóm


@dataclass(frozen=True)
class ProcessRow:
    step: str
    task: str
    content: str
    product: str
    actor: str
    reference: str


@dataclass(frozen=True)
class CheckRow:
    item: str
    result: str
    detail: str
    action: str


@dataclass(frozen=True)
class TableSheet:
    """Sheet dạng bảng đơn giản: tiêu đề + các dòng."""

    text: SheetText
    rows: tuple[QuestionRow, ...] | tuple[ProcessRow, ...] | tuple[CheckRow, ...]


@dataclass(frozen=True)
class DrawingSetRow:
    name: str
    pdf_sheets: int | None
    dwg: int | None
    diagrams: int | None
    plans: int | None
    unit_details: int | None
    install_details: int | None
    remark: str


@dataclass(frozen=True)
class RoomRow:
    floor: str
    rooms: str


@dataclass(frozen=True)
class PlanSheetRow:
    plan: str  # trùng FloorRow.mep_plan
    sheets: tuple[str, ...]  # số hiệu theo đúng thứ tự PlanSheetTable.sets; "" = hồ sơ không có tờ này
    remark: str = ""


@dataclass(frozen=True)
class PlanSheetTable:
    title: str
    sets: tuple[str, ...]  # tên bộ bản vẽ, tối đa 6 (cột B–G)
    rows: tuple[PlanSheetRow, ...]
    notes: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not 1 <= len(self.sets) <= 6:
            raise ValueError(f"Bảng số hiệu bản vẽ cần 1–6 bộ, đang có {len(self.sets)}")
        for row in self.rows:
            if len(row.sheets) != len(self.sets):
                raise ValueError(f"Bảng số hiệu bản vẽ, {row.plan!r}: cần {len(self.sets)} ô, đang có {len(row.sheets)}")


@dataclass(frozen=True)
class DrawingsSpec:
    text: SheetText
    rows: tuple[DrawingSetRow, ...]
    sum_label: str
    sum_count: int  # số dòng đầu bảng được cộng
    sum_note: str
    rooms_title: str
    rooms: tuple[RoomRow, ...]
    plan_sheets: "PlanSheetTable | None" = None  # bảng nhóm mặt bằng ↔ số hiệu bản vẽ; None = không ghi bảng


@dataclass(frozen=True)
class ConditionsSpec:
    text: SheetText
    items: tuple[str, ...]  # chuỗi; mục bắt đầu bằng "=" là mẫu công thức (có {DG[...]}, {LICH_K[n]}…)


@dataclass(frozen=True)
class TierRow:
    source: str
    item: str
    unit: str
    tier1: float | str | None
    tier2: float | str | None
    tier3: float | str | None
    note: str


@dataclass(frozen=True)
class PackageRow:
    source: str
    item: str
    unit: str
    price: float
    qty: float
    note: str


@dataclass(frozen=True)
class PackageSection:
    title: str
    headers: tuple[str, ...]
    rows: tuple[PackageRow, ...]
    total_label: str
    total_from_index: int  # cộng từ dòng thứ mấy của bảng (0 = tất cả)
    footnote: str | None = None


@dataclass(frozen=True)
class PriceRefSpec:
    text: SheetText
    tier_title: str
    tier_headers: tuple[str, ...]
    tier_rows: tuple[TierRow, ...]
    package_sections: tuple[PackageSection, ...]


# ---------------------------------------------------------------- CHI_TIET_KHU_VUC
@dataclass(frozen=True)
class AreaDetailSpec:
    text: SheetText
    system_columns: tuple[tuple[str, str], ...]  # (mã đơn giá, tiêu đề cột); 2 cột đầu là xây dựng
    notes: tuple[str, ...]


# ---------------------------------------------------------------- Option 01..03 (form báo giá)
AreaKind = Literal["total", "block", "floor", "group"]


@dataclass(frozen=True)
class AreaRef:
    """Tham chiếu diện tích theo nghĩa, core đổi ra địa chỉ ô trong DIEN_TICH."""

    kind: AreaKind
    key: str = ""


@dataclass(frozen=True)
class FormBlock:
    name: str
    prefix: str
    area: AreaRef | None
    rooms: str | None
    kind: Literal["xd", "mep", "td", "goi"]  # "goi" = các dòng BreakdownTexts.package_items
    room_rate_code: str = ""  # mã tỷ lệ ở DON_GIA: phòng kỹ thuật tính thêm = tỷ lệ × giá trị các dòng cơ điện của chính khối này


@dataclass(frozen=True)
class FormSection:
    code: str
    title: str
    short_name: str
    block: str | None  # khối trong DIEN_TICH (quyết định cột % diện tích)
    area: AreaRef | None  # diện tích để tính đ/m² trong khối kiểm soát giá
    blocks: tuple[FormBlock, ...] = ()
    from_tower_groups: bool = False  # sinh khối từ nhóm mặt bằng của khối tháp
    generated_rooms: str | None = None


@dataclass(frozen=True)
class QuoteOption:
    title: str
    short_name: str  # tên ngắn (cột TONG_HOP, dữ liệu web)
    scope: str
    extra_note: str
    sheet_name: str = ""  # tên sheet báo giá theo form; trống thì lấy tên mặc định "Option 01", "Option 02"… theo thứ tự phương án
    extra_notes: tuple[str, ...] = ()  # ghi chú riêng của phương án, mỗi câu một dòng, đứng ngay sau extra_note


@dataclass(frozen=True)
class OptionCompare:
    """Hai phương án được tô các dòng khác nhau trên form báo giá và ở PHAM_VI, kèm một câu chú thích ở mỗi phương án."""

    options: tuple[int, int]  # số thứ tự 1..số phương án
    notes: tuple[str, str]  # câu ghi chú trên form của từng phương án, cùng thứ tự với `options`


@dataclass(frozen=True)
class QuoteFormSpec:
    heading: str
    project_line: str
    address_line: str
    date_line: str
    model_level_label: str
    systems: tuple[tuple[str, str], ...]  # (mã đơn giá, nhãn dòng) theo thứ tự trên form
    sections: tuple[FormSection, ...]
    riser_item_name: str  # tên dòng combine trục đứng (khối kiểu "td")
    options: tuple[QuoteOption, ...]  # một phần tử mỗi phương án, cùng số lượng và thứ tự với Project.options
    scope_note_suffix: str
    area_note_formula: str  # mẫu công thức, có {DT_TONG}
    input_note: str
    ratio_labels: Mapping[str, str]  # khối -> nhãn dòng trong bảng tỷ lệ % diện tích (thiếu thì dùng tên khối)
    ratio_formulas: Mapping[str, str]  # khối -> mẫu công thức tỷ lệ ở phương án có giảm trừ
    ratio_option: int  # phương án (1..số phương án) dùng ratio_formulas; phương án khác để 100 %; 0 = không phương án nào
    ratio_note: str
    common_notes: tuple[str, ...] = ()  # ghi chú ghi ở mọi sheet báo giá (ví dụ ranh giới công việc), đứng sau dòng hồ sơ đầu vào
    compare: OptionCompare | None = None  # None: không tô dòng nào


# ---------------------------------------------------------------- THANH_TOAN / THONG_BAO_TT
@dataclass(frozen=True)
class ScheduleRow:
    content: str | None
    kind: str  # "Tạm ứng" | "Thanh toán"
    threshold: float | None  # % thực hiện tối thiểu
    share: float  # % giá trị hợp đồng


@dataclass(frozen=True)
class PaymentSpec:
    project_line: str
    notice_project_line: str
    notice_package_prefix: str
    default_option: int  # phương án chọn sẵn ở ô P2 của THANH_TOAN (1..số phương án)
    default_period: int
    schedule_note: str  # câu riêng của dự án về lịch đợt (core thêm phần nhãn chung phía trước)
    schedule: tuple[ScheduleRow, ...]


# ---------------------------------------------------------------- PHAM_VI
@dataclass(frozen=True)
class ScopeRegion:
    name: str  # phải trùng tên tầng trong DrawingsSpec.rooms
    floors: tuple[str, ...]  # tầng đầu (và tầng cuối) trong DIEN_TICH
    kind: str


@dataclass(frozen=True)
class ScopeBoundary:
    """Một dòng ranh giới công việc: phần đã gồm và phần không gồm đặt cạnh nhau."""

    item: str
    included: str
    excluded: str
    basis: str


@dataclass(frozen=True)
class ScopeSpec:
    text: SheetText
    table1_title: str
    table2_title: str
    regions: tuple[ScopeRegion, ...]
    texts_by_kind: Mapping[str, tuple[str, ...]]  # kind -> mô tả ở từng phương án (đúng số phương án của dự án)
    riser_row: tuple[str, ...]  # tên, mô tả, rồi mô tả ở từng phương án
    table3_title: str = ""
    boundaries: tuple[ScopeBoundary, ...] = ()  # bảng 3: ranh giới công việc; rỗng thì không có bảng


# ---------------------------------------------------------------- LO_TRINH
RoadmapWorkload = Literal["area", "package"]  # khối lượng của bước: m² sàn hay số gói (trục đứng)


@dataclass(frozen=True)
class StaffingDiscipline:
    """Một bộ môn trong bảng NHÂN LỰC của LO_TRINH. `code` trùng mã bộ môn của scripts/xep_lich.py (KT, KC, P, M, F, E, XD)."""

    code: str
    name: str


@dataclass(frozen=True)
class RoadmapRow:
    name: str
    basis: str
    quantity: str | None  # mẫu công thức (không có dấu "=")
    unit: str | None
    section_code: str | None  # mục A, B… trên form báo giá
    predecessor: int | None
    payment_index: int | None  # chỉ số đợt trong lịch thanh toán (0 = đợt 1)
    staffing_codes: tuple[str, ...] = ()  # bộ môn làm song song ở bước này; rỗng = bước không tính số ngày từ nhân lực
    workload: RoadmapWorkload = "area"  # "area": ngày = khối lượng m² ÷ (năng suất × số người); "package": ngày = số gói × ngày công một gói ÷ số người


@dataclass(frozen=True)
class RoadmapSpec:
    text: SheetText
    rows: tuple[RoadmapRow, ...]
    notes: tuple[str, ...]
    staffing: tuple[StaffingDiscipline, ...] = ()  # bảng NHÂN LỰC; rỗng = dự án chưa khai, sheet giữ dạng cũ (số ngày chỉ nhập tay)

    def __post_init__(self) -> None:
        codes = [d.code for d in self.staffing]
        if len(set(codes)) != len(codes):
            raise ValueError(f"LO_TRINH: mã bộ môn nhân lực bị lặp: {codes}")
        for row in self.rows:
            unknown = [c for c in row.staffing_codes if c not in codes]
            if unknown:
                raise ValueError(f"LO_TRINH bước {row.name!r}: bộ môn {unknown} chưa khai trong RoadmapSpec.staffing {codes}")
            if row.staffing_codes and not row.quantity:
                raise ValueError(f"LO_TRINH bước {row.name!r}: gắn bộ môn nhân lực thì phải có khối lượng (quantity)")


# ---------------------------------------------------------------- KE_HOACH_PHOI_HOP
@dataclass(frozen=True)
class CoordinationRound:
    """Một vòng họp phối hợp của dự án: khu vực, tầng/nhóm mặt bằng, lưu ý, căn cứ sổ tay. Ngày họp là công thức."""

    area: str
    floors: str
    note: str
    basis: str


@dataclass(frozen=True)
class CoordinationSpec:
    rounds: tuple[CoordinationRound, ...]  # các vòng đã dự kiến theo khu vực; dòng còn lại để trống cho người nhập


# ---------------------------------------------------------------- dự án
@dataclass(frozen=True)
class Project:
    code: str
    name: str
    address: str
    unit_price: UnitPriceSpec
    area: AreaSpec
    construction: tuple[Discipline, ...]  # Kiến trúc, Kết cấu
    mep_systems: tuple[Discipline, ...]
    breakdown: BreakdownTexts
    options: tuple[OptionSpec, ...]  # một phần tử mỗi phương án; số phương án = len(options) = len(quote_form.options)
    summary: SummarySpec
    questions: TableSheet
    process: TableSheet
    check_ktkc: TableSheet
    drawings: DrawingsSpec
    conditions: ConditionsSpec
    price_refs: PriceRefSpec
    area_detail: AreaDetailSpec
    quote_form: QuoteFormSpec
    payment: PaymentSpec
    scope: ScopeSpec
    roadmap: RoadmapSpec
    coordination: CoordinationSpec = CoordinationSpec(rounds=())
    confidential_names: tuple[str, ...] = ()  # tên dự án, đối tác khác được dẫn trong bản nội bộ; cấm có trong bản gửi
    client_rewrites: tuple[tuple[str, str | None], ...] = ()  # (mẫu regex, câu thay; None = xoá ô) viết lại câu của dự án cho bản gửi; câu do lõi sinh đã có quy tắc riêng
    comparison: ComparisonSpec = ComparisonSpec()
    extra: Mapping[str, object] = field(default_factory=dict)
    reference_option: int | None = None  # phương án "đủ nhất, không giảm trừ, không phối hợp" làm gốc tính chênh và đối chiếu CHI_TIET_KHU_VUC; None = phương án cuối

    def __post_init__(self) -> None:
        problems = consistency_problems(self)
        if problems:
            raise ValueError(f"Dự án {self.code!r}: dữ liệu phương án và hệ cơ điện không nhất quán:\n- " + "\n- ".join(problems))

    @property
    def n_options(self) -> int:
        return len(self.quote_form.options)

    @property
    def reference_number(self) -> int:
        """Số thứ tự (1..n) của phương án gốc tính chênh."""
        return self.reference_option or len(self.options)

    @property
    def system_codes(self) -> tuple[str, ...]:
        """Mã đơn giá các hệ cơ điện theo thứ tự dòng ở DON_GIA (cùng thứ tự file đọc ngược được từ sổ ô nhập); mã chưa có dòng đơn giá xếp cuối."""
        wanted = [code for code, _label in self.quote_form.systems]
        in_table = [r.code for r in self.unit_price.rows if r.code in wanted]
        return (*in_table, *(c for c in wanted if c not in in_table))

    @property
    def has_block_scopes(self) -> bool:
        """Dự án có ít nhất một phương án chỉ dựng một số khối."""
        return any(option.block_scope for option in self.options)

    def is_priced_separately(self, code: str) -> bool:
        """Đơn giá khai trong dự án khác 0. Bằng 0 nghĩa là đã gồm trong đơn giá khác (ví dụ xung đột), trừ khi trạng thái ghi là chưa gồm: xem `is_left_out`."""
        return any(row.value != 0 for row in self.unit_price.rows if row.code == code)

    def is_left_out(self, code: str) -> bool:
        """Phần việc CHƯA tính trong giá: dòng đơn giá mang trạng thái STATUS_NOT_INCLUDED."""
        return any(row.status == STATUS_NOT_INCLUDED for row in self.unit_price.rows if row.code == code)

    def block_price(self, block: str | None) -> BlockPrice | None:
        """Đơn giá riêng của khối; None = khối dùng đơn giá chung."""
        return next((bp for bp in self.unit_price.block_prices if bp.block == block), None)

    def system_price_code(self, system_code: str, block: str | None) -> str:
        """Mã đơn giá của một hệ cơ điện tại một khối."""
        own = self.block_price(block)
        return own.code_of(system_code) if own else system_code

    @property
    def room_rate_codes(self) -> tuple[str, ...]:
        """Các mã tỷ lệ phòng kỹ thuật tính thêm đang dùng trên form."""
        return tuple(b.room_rate_code for s in self.quote_form.sections for b in s.blocks if b.room_rate_code)

    def service_items_of(self, option: OptionSpec) -> tuple[BreakdownItem, ...]:
        """Các dòng phối hợp (mục C của bảng diễn giải) thuộc một phương án: xung đột và bản vẽ combine theo `has_services`,
        combine trục đứng (dòng có đơn giá ={DG[TD]}) theo `includes_riser`."""
        return tuple(it for it in self.breakdown.service_items if (option.includes_riser if is_riser_item(it) else option.has_services))

    def breakdown_codes(self) -> tuple[str, ...]:
        """STT mọi dòng có thành tiền của các bảng diễn giải: A (xây dựng), B (từng hệ cơ điện), G (giảm trừ), C (phối hợp)."""
        codes = [it.stt for it in self.breakdown.construction_items]
        codes += [f"{MEP_ITEM_PREFIX}{k}" for k in range(1, len(self.mep_systems) + len(self.unit_price.block_prices) + 1)]
        codes += [it.stt for option in self.options for it in option.deductions]
        codes += [it.stt for it in self.breakdown.service_items if any(it in self.service_items_of(option) for option in self.options)]
        codes += [it.stt for it in self.breakdown.package_items]
        return tuple(dict.fromkeys(codes))

    @property
    def package_price_codes(self) -> tuple[tuple[str, str], ...]:
        """(mã số lượng, mã giá gói) ở DON_GIA của từng dòng chi phí theo gói."""
        out = []
        for it in self.breakdown.package_items:
            qty, price = PRICE_TEMPLATE.fullmatch(str(it.quantity)), PRICE_TEMPLATE.fullmatch(str(it.price))
            if not qty or not price:
                raise ValueError(f"BREAKDOWN.package_items {it.stt}: khối lượng và đơn giá phải có dạng ={{DG[mã]}}")
            out.append((qty[1], price[1]))
        return tuple(out)


PRICE_TEMPLATE = re.compile(r"=\{DG\[(\w+)\]\}")  # khối lượng hay đơn giá lấy thẳng một tham số của DON_GIA
MEP_ITEM_PREFIX = "B"  # STT dòng bảng diễn giải của hệ cơ điện thứ k: B1, B2, …
RISER_PRICE_CODE = "TD"  # đơn giá một gói combine trục đứng (quy ước form: dòng kiểu "td" trên form và dòng C tương ứng của bảng diễn giải)


def is_riser_item(item: BreakdownItem) -> bool:
    """Dòng phối hợp là combine trục đứng: đơn giá lấy thẳng tham số TD."""
    m = PRICE_TEMPLATE.fullmatch(str(item.price))
    return bool(m) and m[1] == RISER_PRICE_CODE


EXCEL_SHEET_NAME_MAX = 31  # Excel không nhận tên sheet dài hơn
EXCEL_SHEET_NAME_FORBIDDEN = "[]:*?/\\"


def _sheet_name_problems(project: "Project") -> list[str]:
    """Tên sheet báo giá (QuoteOption.sheet_name) và sheet diễn giải (OptionSpec.sheet_name): Excel chấp nhận, không trùng sheet cố định của lõi."""
    fixed = set(sheet_order((), ()))
    quote = [o.sheet_name or f"Option {k:02d}" for k, o in enumerate(project.quote_form.options, 1)]
    out: list[str] = []
    for label, names in (("QUOTE_FORM.options.sheet_name", quote), ("OPTIONS.sheet_name", [o.sheet_name for o in project.options])):
        for name in names:
            if not name or len(name) > EXCEL_SHEET_NAME_MAX or any(ch in name for ch in EXCEL_SHEET_NAME_FORBIDDEN):
                out.append(f"{label} {name!r} không hợp lệ: 1–{EXCEL_SHEET_NAME_MAX} ký tự, không chứa {EXCEL_SHEET_NAME_FORBIDDEN}")
            elif name in fixed:
                out.append(f"{label} {name!r} trùng tên sheet cố định của lõi")
    clash = set(quote) & {o.sheet_name for o in project.options}
    if clash:
        out.append(f"tên sheet báo giá trùng tên sheet diễn giải: {sorted(clash)}")
    return out


def _option_count_problems(project: "Project") -> list[str]:
    n = len(project.quote_form.options)
    out: list[str] = []
    if n < 1:
        return ["QUOTE_FORM.options phải có ít nhất một phương án"]
    if len(project.options) != n:
        out.append(f"OPTIONS có {len(project.options)} phương án nhưng QUOTE_FORM.options có {n}")
    names = [o.sheet_name for o in project.options]
    quote_names = [o.sheet_name for o in project.quote_form.options if o.sheet_name]
    for label, values in (("OPTIONS.sheet_name", names), ("QUOTE_FORM.options.sheet_name", quote_names)):
        if len(set(values)) != len(values):
            out.append(f"{label} bị lặp: {values}")
    out += _sheet_name_problems(project)
    for k, row in enumerate(project.summary.scope_rows, 1):
        if len(row) != n + 2:
            out.append(f"SUMMARY.scope_rows dòng {k} có {len(row)} ô, cần {n + 2} (tên hạng mục, {n} phương án, căn cứ)")
    for kind, texts in project.scope.texts_by_kind.items():
        if len(texts) != n:
            out.append(f"SCOPE.texts_by_kind[{kind!r}] có {len(texts)} mô tả, cần {n} (mỗi phương án một)")
    if len(project.scope.riser_row) != n + 2:
        out.append(f"SCOPE.riser_row có {len(project.scope.riser_row)} ô, cần {n + 2} (tên, mô tả, {n} phương án)")
    for label, value, low in (("PAYMENT.default_option", project.payment.default_option, 1), ("QUOTE_FORM.ratio_option", project.quote_form.ratio_option, 0),
                              ("reference_option", project.reference_option, 1)):
        if value is not None and not low <= value <= n:
            out.append(f"{label} = {value} ngoài khoảng {low}..{n}")
    return out


def _system_problems(project: "Project") -> list[str]:
    form = [code for code, _label in project.quote_form.systems]
    mep = [d.code for d in project.mep_systems]
    detail = [code for code, _label in project.area_detail.system_columns[2:]]  # hai cột đầu của CHI_TIET_KHU_VUC là KT, KC
    out: list[str] = []
    for label, codes in (("QUOTE_FORM.systems", form), ("mep_systems", mep), ("AREA_DETAIL.system_columns (sau KT, KC)", detail)):
        if len(set(codes)) != len(codes):
            out.append(f"{label} có mã hệ bị lặp: {codes}")
    if len({frozenset(form), frozenset(mep), frozenset(detail)}) != 1:
        out.append(f"mã hệ cơ điện không khớp: QUOTE_FORM.systems {form}, mep_systems {mep}, AREA_DETAIL.system_columns {detail}")
    return out


def _block_price_problems(project: "Project") -> list[str]:
    """Đơn giá riêng theo khối và tỷ lệ phòng kỹ thuật: mã phải có ở DON_GIA; khối phải có thật và không thuộc diện giảm trừ
    (công thức giảm trừ đang nhân với đơn giá chung)."""
    have = {r.code for r in project.unit_price.rows}
    blocks = {b.name for b in project.area.blocks}
    out: list[str] = []
    seen: set[str] = set()
    for bp in project.unit_price.block_prices:
        if bp.block not in blocks:
            out.append(f"UNIT_PRICE.block_prices: khối {bp.block!r} không có trong AREA.blocks {sorted(blocks)}")
        if bp.block in seen:
            out.append(f"UNIT_PRICE.block_prices: khối {bp.block!r} khai hai lần")
        seen.add(bp.block)
        if bp.block in project.quote_form.ratio_formulas:
            out.append(f"UNIT_PRICE.block_prices: khối {bp.block!r} có công thức giảm trừ theo đơn giá chung, chưa hỗ trợ đơn giá riêng")
        missing = [c for c in (*(bp.code_of(s) for s in project.system_codes), bp.total_code) if c not in have]
        if missing:
            out.append(f"UNIT_PRICE.block_prices khối {bp.block!r}: thiếu mã {missing} ở DON_GIA")
    for code in project.room_rate_codes:
        if code not in have or not code.startswith("K_"):
            out.append(f"FormBlock.room_rate_code {code!r} phải là một mã tỷ lệ K_* có ở DON_GIA")
    return out


def _package_problems(project: "Project") -> list[str]:
    """Chi phí theo gói phải vừa có dòng diễn giải vừa có đúng một mục trên form, nếu không tổng hai nơi lệch nhau."""
    blocks = sum(1 for s in project.quote_form.sections for b in s.blocks if b.kind == "goi")
    want = 1 if project.breakdown.package_items else 0
    out = [] if blocks == want else [f"QUOTE_FORM có {blocks} khối kiểu 'goi', cần {want} (BREAKDOWN.package_items có {len(project.breakdown.package_items)} dòng)"]
    have = {r.code for r in project.unit_price.rows}
    try:
        missing = sorted({c for pair in project.package_price_codes for c in pair} - have)
    except ValueError as exc:
        return [*out, str(exc)]
    return [*out, f"BREAKDOWN.package_items: thiếu mã {missing} ở DON_GIA"] if missing else out


def _block_scope_problems(project: "Project") -> list[str]:
    """Phạm vi khối và số lượng gói riêng của từng phương án phải trỏ tới khối, mã có thật; phương án gốc phải dựng mọi khối."""
    blocks = {b.name for b in project.area.blocks}
    have = {r.code for r in project.unit_price.rows}
    shared = {qty for qty, _price in project.package_price_codes}
    out: list[str] = []
    for k, option in enumerate(project.options, 1):
        unknown = sorted(set(option.block_scope) - blocks)
        if unknown:
            out.append(f"OPTIONS[{k}].block_scope: khối {unknown} không có trong AREA.blocks {sorted(blocks)}")
        bad = sorted({c for c in option.package_quantities if c not in shared} | {c for c in option.package_quantities.values() if c not in have})
        if bad:
            out.append(f"OPTIONS[{k}].package_quantities: mã {bad} không phải mã số lượng gói hoặc không có ở DON_GIA")
    reference = project.options[project.reference_number - 1] if project.options else None
    if reference and (reference.block_scope or reference.package_quantities):
        out.append(f"phương án gốc {project.reference_number} phải dựng mọi khối và dùng số lượng gói chung")
    return out


def _compare_problems(project: "Project") -> list[str]:
    out: list[str] = []
    steps = project.comparison.steps
    if steps and len(steps) != len(project.options) - 1:
        out.append(f"comparison.steps có {len(steps)} câu, cần {len(project.options) - 1} (mỗi bước giữa hai phương án liền nhau một câu)")
    unknown = sorted(set(project.comparison.price_notes) - {s.code for s in project.quote_form.sections} - {"phong_kt", "xung_dot", "combine"})
    if unknown:
        out.append(f"comparison.price_notes: khoá {unknown} không phải mã mục của form hay phong_kt, xung_dot, combine")
    pair = project.quote_form.compare
    if pair is None or (len(set(pair.options)) == 2 and all(1 <= k <= len(project.options) for k in pair.options)):
        return out
    return [*out, f"QUOTE_FORM.compare.options = {pair.options}: phải là hai phương án khác nhau trong khoảng 1..{len(project.options)}"]


def _summary_problems(project: "Project") -> list[str]:
    have = set(project.breakdown_codes())
    used = {code for row in project.summary.rows for code in row.item_codes}
    out: list[str] = []
    if have - used:
        out.append(f"SUMMARY.rows không cộng các dòng diễn giải {sorted(have - used)}; TONG_HOP sẽ thiếu tiền ở các dòng đó")
    if used - have:
        out.append(f"SUMMARY.rows nhắc các STT {sorted(used - have)} không có trong bảng diễn giải")
    return out


def consistency_problems(project: "Project") -> list[str]:
    """Các chỗ dữ liệu dự án tự mâu thuẫn về số phương án và hệ cơ điện; rỗng khi nhất quán. Lập file mà để lọt thì tổng lệch hay mất cột mà không ô nào báo."""
    problems = _option_count_problems(project)
    if problems and len(project.quote_form.options) < 1:
        return problems
    return (problems + _system_problems(project) + _block_price_problems(project) + _package_problems(project)
                       + _block_scope_problems(project) + _compare_problems(project) + _summary_problems(project))


def skill_root() -> Path:
    """Thư mục gốc của skill (chứa core/, du_an/, assets/, scripts/)."""
    return Path(__file__).resolve().parents[2]


def project_file(code: str, root: Path | None = None) -> Path:
    return (root or skill_root()) / "du_an" / f"{code}.py"


def load_project(code: str, root: Path | None = None) -> Project:
    """Nạp `du_an/<code>.py` và trả về biến PROJECT trong đó. Thiếu tệp hoặc thiếu
    biến thì báo lỗi kèm đường dẫn."""
    path = project_file(code, root)
    if not path.is_file():
        raise FileNotFoundError(f"Không thấy dữ liệu dự án {code!r}: {path}")
    module_name = f"lp_baogia_du_an_{code}"
    spec = importlib.util.spec_from_file_location(module_name, path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Không nạp được module dự án: {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    spec.loader.exec_module(module)
    project = getattr(module, PROJECT_ATTR, None)
    if not isinstance(project, Project):
        raise AttributeError(f"{path} phải định nghĩa biến {PROJECT_ATTR} kiểu Project")
    return project
