# -*- coding: utf-8 -*-
"""Các sheet báo giá theo form (mỗi phương án một sheet: Option 01, 02… theo dữ liệu dự án): cùng bố cục dòng, chỉ khác dòng ẩn và
bảng tỷ lệ % diện tích ở khối kiểm soát (cột K–M, ngoài vùng in).

Mọi con số trên bảng là công thức: số lượng từ DIEN_TICH, đơn giá từ DON_GIA, cột
% Diện Tích trỏ về bảng tỷ lệ; ô nào là hằng (1 hay 0) thì nằm trong bảng tỷ lệ và
là ô nhập nền xanh."""
from __future__ import annotations

from dataclasses import dataclass

from openpyxl.drawing.image import Image as XlImage
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

from ..context import KIND_NON_NEGATIVE, KIND_RATIO, KIND_TEXT, BuildContext, LayoutRow, QuoteFormResult
from ..names import SHEET_AREA, SHEET_UNIT_PRICE
from ..project import AreaRef, FormBlock, FormSection, OptionSpec, QuoteFormSpec
from ..styles import ACCENT, BAD, BORDER, FILL_DIFF, FILL_HEADER, FILL_INPUT, FILL_SECTION, FILL_TOTAL, MUTED, NUM0, PCT, PCT1, PCT2, TEXT, WHITE, put
from .unit_price import CHECK_OK, CHECK_VAT_RATE, red_if_mismatch

OPTION_INPUT_MISMATCH = "LỆCH: có số lượng âm hoặc tỷ lệ % diện tích ngoài 0–100 %"  # Kiểm đầu vào của khối kiểm soát (L18)
OPTION_INPUT_LABEL = "Kiểm đầu vào: số lượng (cột E) không âm; tỷ lệ % diện tích trong 0–100 %"


def option_input_check_key(opt_no: int) -> str:
    return f"OPTION_INPUT_{opt_no}"

TABLE_HEADERS = ("STT", "PHẠM VI CÔNG VIỆC", "ĐỐI TƯỢNG MÔ HÌNH", "ĐƠN VỊ", "SỐ LƯỢNG", "ĐƠN GIÁ ( VNĐ)", "% Diện Tích", "TỔNG GIÁ (VNĐ)", "GHI CHÚ")
CONTACT_ROWS = (("Người gửi", "Người nhận:"), ("Liên hệ", "Liên hệ:"), ("Email:", "Email:"), ("Đơn vị", "Đơn vị"))
COLUMN_WIDTHS = (13.9, 64.3, 22.7, 12.0, 13.4, 18.3, 18.3, 32.1, 25.1, 3, 56, 19, 18)
FIRST_ITEM_ROW = 13
LOGO_HEIGHT = 46
FLOOR_LABEL_PREFIX = "Tầng "  # bỏ khi tạo mã tầng "T8, 11" từ nhóm "Tầng 8, 11"
TECH_ROOM_MARK = "Technical Room modeling"  # chuỗi nhận diện dòng phòng kỹ thuật (SUMIF ở khối kiểm soát và TONG_HOP)
TECH_ROOM_PRICE_CODE = "PKT"
NOTE_PAYMENT = "- Thanh toán theo đợt: lịch đợt, khối lượng và giá trị từng kỳ ở sheet THANH_TOAN; thông báo thanh toán ở sheet THONG_BAO_TT."
NOTE_CONDITIONS = "- Hạng mục không dựng và chưa gồm trong giá: theo sheet DIEU_KIEN."
CLASH_ROW_MARK, COMBINE_ROW_MARK = "MEPF clash detection", "MEPF combine drawing submission"
NOTE_CHARS_PER_LINE = 185  # số ký tự vừa một dòng của ô ghi chú gộp B..I
NOTE_HIDDEN = ("- Các dòng MEPF clash detection, MEPF combine drawing submission và combine trục đứng không thuộc phương án này nên được ẩn "
               "(tỷ lệ 0 ở bảng tỷ lệ % diện tích bên phải); muốn tính thêm thì bỏ ẩn dòng và đặt tỷ lệ đó bằng 1.")
# Dự án có đơn giá xung đột (XD) bằng 0: xử lý xung đột đã gồm trong giá dựng mô hình ở MỌI phương án, chỉ hai sản phẩm còn lại là không thuộc phương án
NOTE_HIDDEN_CLASH_INCLUDED = ("- Các dòng MEPF combine drawing submission và combine trục đứng không thuộc phương án này nên được ẩn "
                              "(tỷ lệ 0 ở bảng tỷ lệ % diện tích bên phải); muốn tính thêm thì bỏ ẩn dòng, đặt tỷ lệ đó bằng 1 và nhập đơn giá ở sheet DON_GIA nếu đang bằng 0.")
# Phương án có trục đứng mà không có xung đột, bản vẽ combine (OptionSpec.has_riser=True, has_services=False); câu đầu "Hai dòng"/"Dòng" để bản gửi viết lại đúng
NOTE_HIDDEN_SERVICES = ("- Hai dòng MEPF clash detection, MEPF combine drawing submission không thuộc phương án này nên được ẩn "
                        "(tỷ lệ 0 ở bảng tỷ lệ % diện tích bên phải); muốn tính thêm thì bỏ ẩn dòng và đặt tỷ lệ đó bằng 1.")
NOTE_HIDDEN_DRAWING_CLASH_INCLUDED = ("- Dòng MEPF combine drawing submission không thuộc phương án này nên được ẩn "
                                      "(tỷ lệ 0 ở bảng tỷ lệ % diện tích bên phải); muốn tính thêm thì bỏ ẩn dòng, đặt tỷ lệ đó bằng 1 và nhập đơn giá ở sheet DON_GIA nếu đang bằng 0.")
# Phương án có bản vẽ combine mà không có trục đứng (OptionSpec.has_riser=False)
NOTE_HIDDEN_RISER = ("- Dòng combine trục đứng không thuộc phương án này nên được ẩn (tỷ lệ 0 ở bảng tỷ lệ % diện tích bên phải); "
                     "muốn tính thêm thì bỏ ẩn dòng và đặt tỷ lệ đó bằng 1.")
RATIO_SERVICES_LABEL_CLASH_INCLUDED = "Bản vẽ combine (1 = thuộc phương án; xung đột đã gồm sẵn)"
RATIO_SERVICES_LABEL_DRAWING_LEFT_OUT = "Bản vẽ combine (1 = thuộc phương án; xung đột đã gồm sẵn; bản vẽ combine chưa tính)"
NOTE_BLOCK_SCOPE = "- Không dựng mô hình ở {blocks}: các phần này không thuộc phương án và chưa nằm trong giá."
LEFT_OUT_NOTE_FORMULA = '=IF(F{row}=0,"Chưa tính trong giá, báo riêng khi có yêu cầu.","")'
INCLUDED_NOTE_FORMULA = '=IF(F{row}=0,"Đã gồm trong đơn giá dựng mô hình.","")'
TECH_ROOM_NOTE_FORMULA = ('=IF(F{row}=0,"Đã gồm trong đơn giá m² của tầng, không tính riêng.",'
                          '"Tách gói riêng theo tham số PKT ở sheet DON_GIA.")')

# Phòng kỹ thuật tính thêm theo tỷ lệ: đơn giá gói = PKT + tỷ lệ × tổng các dòng cơ điện phía trên của chính khối đó ({above})
TECH_ROOM_RATE_PRICE = "={pkt}+{rate}*SUM({{above}})"
TECH_ROOM_RATE_NOTE = ('=IF({rate}>0,"Tính thêm "&TEXT({rate},"0%")&" giá trị các dòng cơ điện của khu vực này.",'
                       'IF(F{{row}}=0,"Đã gồm trong đơn giá m² của tầng, không tính riêng.","Tách gói riêng theo tham số PKT ở sheet DON_GIA."))')

# Khoá các dòng của bảng tỷ lệ % diện tích (ngoài các khối lấy từ DIEN_TICH)
RATIO_CONSTRUCTION = "xd"
CONSTRUCTION_BLOCK_KEY = "xd:"  # tiền tố khoá tỷ lệ kiến trúc, kết cấu theo từng khối (dự án có phương án chỉ dựng một số khối)
RATIO_SERVICES = "services"  # xung đột, bản vẽ combine (OptionSpec.has_services)
RATIO_RISER = "riser"  # combine trục đứng (OptionSpec.includes_riser): dòng riêng để phương án có bản vẽ combine mà không có trục đứng
RATIO_TECH_ROOM = "techroom"
RATIO_PACKAGE = "package"  # chỉ có khi dự án khai chi phí theo gói
NO_MODEL_LEVEL = "–"  # dòng không phải mô hình thì không có mức LOD
RATIO_LABELS = {
    RATIO_CONSTRUCTION: "Kiến trúc, kết cấu (mọi khối)",
    RATIO_SERVICES: "Kiểm soát xung đột, bản vẽ combine (1 = thuộc phương án)",
    RATIO_RISER: "Combine trục đứng (1 = thuộc phương án)",
    RATIO_TECH_ROOM: "Phòng kỹ thuật tách gói riêng (nhân với tham số PKT)",
    RATIO_PACKAGE: "Chi phí theo gói: phần cứng, phần mềm (1 = thuộc phương án)",
}


@dataclass(frozen=True)
class FormRow:
    name: str
    unit: str
    qty: object
    price: object
    pct: str  # công thức trỏ về bảng tỷ lệ
    note: str | None  # có thể chứa {row}
    hidden: bool
    qty_input: bool = False
    differs: bool = False  # khác giữa hai phương án của QUOTE_FORM.compare: tô nền
    has_model_level: bool = True


class _ControlLayout:
    """Dòng của khối kiểm soát giá (cột K–M): tổng, theo mục, bảng tỷ lệ % diện tích."""

    SUMMARY_LABELS = (("total", "Tổng báo giá, chưa VAT (đ)"), ("breakdown", None), ("techroom", "Phòng kỹ thuật tách gói riêng (đ)"),
                      ("diff", "Chênh lệch (0 = khớp; khác 0 khi sửa tay ở sheet này)"), ("average", "Bình quân trước thuế (đ/m² sàn)"))
    SUMMARY_FIRST = 13

    def __init__(self, sections: tuple[FormSection, ...], ratio_keys: tuple[str, ...]) -> None:
        self.control_rows = {key: self.SUMMARY_FIRST + k for k, (key, _label) in enumerate(self.SUMMARY_LABELS)}
        self.input_check_row = self.SUMMARY_FIRST + len(self.SUMMARY_LABELS)  # 18: Kiểm đầu vào (T27)
        self.section_header = self.SUMMARY_FIRST + len(self.SUMMARY_LABELS) + 1  # 19
        self.section_rows = {s.code: self.section_header + 1 + k for k, s in enumerate(sections)}  # 20..25
        self.ratio_header = self.section_header + len(sections) + 2  # 27 với 6 mục
        self.ratio_rows = {key: self.ratio_header + 1 + k for k, key in enumerate(ratio_keys)}  # 28..
        self.ratio_note_row = self.ratio_header + 1 + len(ratio_keys)

    def ratio_ref(self, key: str) -> str:
        return f"=$L${self.ratio_rows[key]}"


def ratio_keys_of(ctx: BuildContext) -> tuple[str, ...]:
    """Thứ tự dòng của bảng tỷ lệ: xây dựng, từng khối của DIEN_TICH, dịch vụ phối hợp, combine trục đứng, phòng kỹ thuật, chi phí theo gói (nếu có)."""
    blocks = tuple(b.name for b in ctx.project.area.blocks)
    construction = tuple(CONSTRUCTION_BLOCK_KEY + b for b in blocks) if ctx.project.has_block_scopes else (RATIO_CONSTRUCTION,)
    return (*construction, *blocks, RATIO_SERVICES, RATIO_RISER, RATIO_TECH_ROOM,
            *((RATIO_PACKAGE,) if ctx.project.breakdown.package_items else ()))


def build(ctx: BuildContext) -> None:
    forms = tuple(build_form(ctx, idx) for idx in range(ctx.project.n_options))
    if any(form.layout != forms[0].layout for form in forms):
        raise RuntimeError("Các sheet báo giá phải cùng bố cục dòng")
    ctx.quote_forms = forms


def build_form(ctx: BuildContext, idx: int) -> QuoteFormResult:
    spec = ctx.project.quote_form
    opt_no = idx + 1
    option = ctx.require_options()[idx]
    spec_option = ctx.project.options[idx]
    name = ctx.shape.quote_sheets[idx]
    ws = ctx.wb.create_sheet(name)
    control = _ControlLayout(spec.sections, ratio_keys_of(ctx))
    _write_heading(ctx, ws, idx)
    layout, r, section_rows = _write_items(ctx, ws, spec_option, control)
    r_last = r - 1
    r_tot = r + 1
    _write_totals(ctx, ws, r_tot, r_last)
    n_notes = _write_notes(ctx, ws, idx, r_tot + 3, spec_option)
    _write_control_block(ctx, ws, opt_no, spec_option, r_tot, r_last, option.subtotal_ref, section_rows, control)
    for col, w in zip("ABCDEFGHIJKLM", COLUMN_WIDTHS):
        ws.column_dimensions[col].width = w
    ws.print_area = f"A1:I{r_tot + 3 + n_notes - 1}"
    ws.print_title_rows = "11:12"
    ws.freeze_panes = f"A{FIRST_ITEM_ROW}"
    return QuoteFormResult(
        ws=ws, total_ref=f"'{name}'!$H${r_tot}", techroom_total_ref=f"'{name}'!$L${control.control_rows['techroom']}",
        layout=tuple(sorted(layout)), last_row=r_last, section_rows=section_rows,
        section_control_rows=control.section_rows, ratio_rows=control.ratio_rows, control_rows=control.control_rows,
    )


# ---------------------------------------------------------------- phần đầu trang
def _write_heading(ctx: BuildContext, ws: Worksheet, idx: int) -> None:
    spec = ctx.project.quote_form
    ws.merge_cells("A2:I2")
    put(ws, "A2", spec.heading, bold=True, color=ACCENT, size=14, align="center", border=False, wrap=False)
    ws.row_dimensions[2].height = 26
    _add_logo(ctx, ws)
    for r, text in ((3, spec.project_line), (4, spec.address_line), (5, spec.date_line)):
        ws.merge_cells(f"A{r}:I{r}")
        put(ws, f"A{r}", text, bold=r == 3, border=False, wrap=False)
    for r, (left, right) in zip((6, 7, 8, 9), CONTACT_ROWS):
        ws.merge_cells(f"B{r}:D{r}")
        ws.merge_cells(f"E{r}:F{r}")
        ws.merge_cells(f"H{r}:I{r}")
        put(ws, f"A{r}", left, bold=True, wrap=False)
        for col in "BCD":
            put(ws, f"{col}{r}", None, fill=FILL_INPUT)
        put(ws, f"E{r}", right, bold=True, wrap=False)
        put(ws, f"F{r}", None)
        for col in "GHI":
            put(ws, f"{col}{r}", None, fill=FILL_INPUT)
    ctx.register_input(ws.title, "B6:D9", KIND_TEXT, "Người gửi: tên, liên hệ, email, đơn vị")
    ctx.register_input(ws.title, "G6:I9", KIND_TEXT, "Người nhận: tên, liên hệ, email, đơn vị")
    ws.merge_cells("A10:I10")
    put(ws, "A10", spec.options[idx].title, bold=True, color=ACCENT, border=False)
    ws.row_dimensions[10].height = 30
    for j, text in enumerate(TABLE_HEADERS, 1):
        col = get_column_letter(j)
        ws.merge_cells(f"{col}11:{col}12")
        put(ws, f"{col}11", text, bold=True, color=WHITE, fill=FILL_HEADER, align="center")
        put(ws, f"{col}12", None, fill=FILL_HEADER)


def _add_logo(ctx: BuildContext, ws: Worksheet) -> None:
    logo = XlImage(str(ctx.logo_path))
    ratio = logo.width / logo.height
    logo.height = LOGO_HEIGHT
    logo.width = round(LOGO_HEIGHT * ratio)
    ws.add_image(logo, "A1")
    ws.row_dimensions[1].height = 38


# ---------------------------------------------------------------- bảng hạng mục
def _tower_block_name(ctx: BuildContext, group: str) -> str:
    """Tiêu đề khối nhóm tầng tháp: số tầng và số căn lấy bằng công thức từ DIEN_TICH.

    Tầng không có căn (sàn hồ bơi, tầng kỹ thuật) thì không ghi số căn, tránh câu "0 căn" trên bản gửi.
    """
    d0, d1 = ctx.floor_first_row, ctx.floor_last_row
    count = f'COUNTIF({SHEET_AREA}!$D${d0}:$D${d1},"{group}")'
    units = f'SUMIF({SHEET_AREA}!$D${d0}:$D${d1},"{group}",{SHEET_AREA}!$I${d0}:$I${d1})'
    return f'="{group.upper()} ("&IF({count}>1,"hành lang điển hình, "&{count}&" tầng","tầng riêng")&IF({units}>0,", "&{units}&" căn","")&")"'


def _blocks_of(ctx: BuildContext, section: FormSection) -> tuple[FormBlock, ...]:
    if not section.from_tower_groups:
        return section.blocks
    return tuple(
        FormBlock(name=_tower_block_name(ctx, group), prefix="T" + group.replace(FLOOR_LABEL_PREFIX, ""),
                  area=AreaRef("group", group), rooms=section.generated_rooms, kind="mep")
        for group in ctx.tower_groups()
    )


def _construction_ratio(ctx: BuildContext, option: OptionSpec, block: FormBlock, control: _ControlLayout) -> tuple[str, bool]:
    """Tỷ lệ kiến trúc, kết cấu của một khối form và khối đó có nằm ngoài phạm vi phương án không."""
    if not ctx.project.has_block_scopes:
        return control.ratio_ref(RATIO_CONSTRUCTION), False
    if block.area is None or block.area.kind != "block":
        raise ValueError(f"Khối form {block.name!r}: dự án có phương án chỉ dựng một số khối thì khối kiến trúc, kết cấu phải ứng với một khối của DIEN_TICH")
    return control.ratio_ref(CONSTRUCTION_BLOCK_KEY + block.area.key), not option.covers(block.area.key)


def _scoped_ratio(ctx: BuildContext, block: str, control: _ControlLayout, key: str) -> str:
    """Tỷ lệ của dòng không gắn khối (phòng kỹ thuật, xung đột, bản vẽ combine) đặt trong một khối: khối có tỷ lệ 0 (ngoài phạm vi phương án)
    thì dòng đó cũng bằng 0; dự án không có phương án theo khối thì trỏ thẳng dòng tỷ lệ."""
    ref = control.ratio_ref(key)
    if not ctx.project.has_block_scopes:
        return ref
    return f"=IF({control.ratio_ref(block)[1:]}=0,0,{ref[1:]})"


def _services_ratio(ctx: BuildContext, option: OptionSpec, block: str, control: _ControlLayout) -> str:
    """Tỷ lệ của xung đột, bản vẽ combine trong một khối: 1/0 theo phương án, nhân thêm tỷ lệ % của khối khi phương án chỉ tính trên phần có dựng."""
    if option.services_by_ratio:
        return f"{control.ratio_ref(RATIO_SERVICES)}*{control.ratio_ref(block)[1:]}"
    return _scoped_ratio(ctx, block, control, RATIO_SERVICES)


def _clash_included(ctx: BuildContext) -> bool:
    return not ctx.project.is_priced_separately("XD") and not ctx.project.is_left_out("XD")


def _included_note(ctx: BuildContext, code: str) -> str | None:
    """Ghi chú của dòng có đơn giá 0: chưa tính trong giá, hay đã gồm trong đơn giá khác."""
    if ctx.project.is_priced_separately(code):
        return None
    return LEFT_OUT_NOTE_FORMULA if ctx.project.is_left_out(code) else INCLUDED_NOTE_FORMULA


@dataclass(frozen=True)
class Differences:
    """Phần nào của form khác nhau giữa hai phương án được so (theo phạm vi, tỷ lệ giảm và phối hợp tính riêng)."""

    services: bool = False  # xung đột, bản vẽ combine
    riser: bool = False  # combine trục đứng
    packages: bool = False
    scope_blocks: frozenset[str] = frozenset()  # khối chỉ một trong hai phương án dựng
    reduced_blocks: frozenset[str] = frozenset()  # khối cơ điện chỉ một trong hai phương án có tỷ lệ giảm
    service_blocks: frozenset[str] = frozenset()  # khối mà bản vẽ combine chỉ giảm theo tỷ lệ ở một trong hai phương án

    def mep(self, block: str) -> bool:
        return block in self.scope_blocks | self.reduced_blocks


def _differences(ctx: BuildContext, option: OptionSpec) -> Differences:
    """Phần khác nhau cần tô trên form của một phương án; phương án không được so thì không khác gì."""
    pair = ctx.project.quote_form.compare
    return option_differences(ctx, *pair.options) if pair and ctx.project.options.index(option) + 1 in pair.options else Differences()


def option_differences(ctx: BuildContext, first: int, second: int) -> Differences:
    """So hai phương án theo số thứ tự (từ 1)."""
    spec = ctx.project.quote_form
    a, b = ctx.project.options[first - 1], ctx.project.options[second - 1]
    reduced = frozenset(spec.ratio_formulas) if spec.ratio_option in (first, second) else frozenset()
    return Differences(services=a.has_services != b.has_services, riser=a.includes_riser != b.includes_riser,
                       packages=dict(a.package_quantities) != dict(b.package_quantities),
                       scope_blocks=frozenset(bl.name for bl in ctx.project.area.blocks if a.covers(bl.name) != b.covers(bl.name)),
                       reduced_blocks=reduced, service_blocks=reduced if a.services_by_ratio != b.services_by_ratio else frozenset())


def _block_rows(ctx: BuildContext, option: OptionSpec, section: FormSection, block: FormBlock, control: _ControlLayout) -> list[FormRow]:
    """Các dòng của một khối: xây dựng (KT, KC), cơ điện (các hệ + xung đột + combine + phòng KT) hay trục đứng."""
    spec = ctx.project.quote_form
    price = ctx.price_refs
    area = "=" + ctx.area_ref(block.area) if block.area else None
    pfx = block.prefix
    has_services = option.has_services
    diff = _differences(ctx, option)
    rows: list[FormRow] = []
    if block.kind == "xd":
        pct, out = _construction_ratio(ctx, option, block, control)
        differs = bool(block.area and block.area.kind == "block" and block.area.key in diff.scope_blocks)
        rows.append(FormRow(f"{pfx} - Architecture modeling (mô hình Kiến trúc)", "m2", area, "=" + price["KT"], pct, None, out, differs=differs))
        rows.append(FormRow(f"{pfx} - Structure modeling (mô hình Kết cấu)", "m2", area, "=" + price["KC"], pct, None, out, differs=differs))
        return rows
    if block.kind == "mep":
        if section.block is None:
            raise ValueError(f"Mục {section.code}: khối cơ điện phải gắn với một khối của DIEN_TICH")
        pct, out = control.ratio_ref(section.block), not option.covers(section.block)
        services_pct = _services_ratio(ctx, option, section.block, control)  # khối ngoài phạm vi phương án: bản vẽ combine cũng 0
        differs = diff.mep(section.block)
        services_differ = diff.services or section.block in diff.service_blocks
        for code, label in spec.systems:
            rows.append(FormRow(f"{pfx} - {label}", "m2", area, "=" + price[ctx.project.system_price_code(code, section.block)], pct, None, out, differs=differs))
        # xung đột đã gồm trong đơn giá dựng mô hình: dòng 0 đ hiện ở MỌI phương án để người nhận thấy việc này có làm
        shown = _clash_included(ctx) and not has_services
        clash_pct = f"=IF({price['XD']}=0,{pct[1:]},{services_pct[1:]})" if shown else services_pct
        rows.append(FormRow(f"{pfx} - {CLASH_ROW_MARK}, report and fixing", "m2", area, "=" + price["XD"], clash_pct, _included_note(ctx, "XD"),
                            out if (shown or has_services) else True, differs=services_differ and ctx.project.is_priced_separately("XD")))
        rows.append(FormRow(f"{pfx} - {COMBINE_ROW_MARK}", "m2", area, "=" + price["CB"], services_pct, _included_note(ctx, "CB"), out or not has_services,
                            differs=services_differ and ctx.project.is_priced_separately("CB")))
        if block.rooms:
            room_price, room_note = "=" + price[TECH_ROOM_PRICE_CODE], TECH_ROOM_NOTE_FORMULA
            if block.room_rate_code:
                rate = price[block.room_rate_code]
                room_price = TECH_ROOM_RATE_PRICE.format(pkt=price[TECH_ROOM_PRICE_CODE], rate=rate)
                room_note = TECH_ROOM_RATE_NOTE.format(rate=rate)
            rows.append(FormRow(f"{pfx} - {TECH_ROOM_MARK} ({block.rooms})", "gói", 1, room_price,
                                _scoped_ratio(ctx, section.block, control, RATIO_TECH_ROOM), room_note, out, qty_input=True,
                                differs=bool(block.room_rate_code) and (differs or services_differ)))
        return rows
    if block.kind == "goi":
        pct = control.ratio_ref(RATIO_PACKAGE)
        return [FormRow(it.name, it.unit, ctx.resolve_package(it.quantity, option), ctx.resolve(it.price), pct, None, False, has_model_level=False, differs=diff.packages)
                for it in ctx.project.breakdown.package_items]
    rows.append(FormRow(spec.riser_item_name, "gói", "=" + price["SL_TD"], "=" + price["TD"], control.ratio_ref(RATIO_RISER), None, not option.includes_riser,
                        differs=diff.riser))
    return rows


def _write_items(ctx: BuildContext, ws: Worksheet, option: OptionSpec, control: _ControlLayout) -> tuple[list[LayoutRow], int, dict[str, int]]:
    """Ghi các mục A..F với khối và dòng; trả về (bố cục, dòng kế tiếp, dòng từng mục)."""
    spec = ctx.project.quote_form
    r = FIRST_ITEM_ROW
    layout: list[LayoutRow] = []
    section_rows: dict[str, int] = {}
    for section in spec.sections:
        r_sec = r
        r += 1
        section_hidden = True
        for block in _blocks_of(ctx, section):
            r_blk = r
            r += 1
            block_hidden = True
            for item in _block_rows(ctx, option, section, block, control):
                block_hidden = block_hidden and item.hidden
                _write_item(ctx, ws, r, r_blk, item)
                layout.append(LayoutRow(r, "dong"))
                r += 1
            for col in "ACDEFGHI":
                put(ws, f"{col}{r_blk}", None, fill=FILL_TOTAL)
            put(ws, f"B{r_blk}", block.name, bold=True, fill=FILL_TOTAL)
            if block_hidden:
                ws.row_dimensions[r_blk].hidden = True
            layout.append(LayoutRow(r_blk, "khoi"))
            section_hidden = section_hidden and block_hidden
        put(ws, f"A{r_sec}", section.code, bold=True, color=ACCENT, fill=FILL_SECTION, align="center")
        put(ws, f"B{r_sec}", section.title, bold=True, color=ACCENT, fill=FILL_SECTION)
        for col in "CDEFGI":
            put(ws, f"{col}{r_sec}", None, fill=FILL_SECTION)
        put(ws, f"H{r_sec}", f"=SUBTOTAL(9,H{r_sec + 1}:H{r - 1})", bold=True, color=ACCENT, fill=FILL_SECTION, fmt=NUM0, align="right")
        if section_hidden:
            ws.row_dimensions[r_sec].hidden = True
        layout.append(LayoutRow(r_sec, "muc", r_sec + 1, r - 1))
        section_rows[section.code] = r_sec
    return layout, r, section_rows


def _write_item(ctx: BuildContext, ws: Worksheet, r: int, block_row: int, item: FormRow) -> None:
    # STT đếm các dòng có % ≠ 0 từ đầu khối tới dòng này; dòng % = 0 để trống
    put(ws, f"A{r}", f'=IF(G{r}=0,"",COUNTIF(G${block_row + 1}:G{r},"<>0"))', align="center")
    put(ws, f"B{r}", item.name)
    put(ws, f"C{r}", ctx.project.quote_form.model_level_label if item.has_model_level else NO_MODEL_LEVEL, align="center")
    put(ws, f"D{r}", item.unit, align="center")
    put(ws, f"E{r}", item.qty, fill=FILL_INPUT if item.qty_input else None, fmt=NUM0, align="right")
    if item.qty_input:
        ctx.register_input(ws.title, f"E{r}", KIND_NON_NEGATIVE, f"Số gói: {item.name}")
    price = item.price.format(above=f"H{block_row + 1}:H{r - 1}") if isinstance(item.price, str) else item.price
    put(ws, f"F{r}", price, fmt=NUM0, align="right")
    put(ws, f"G{r}", item.pct, fmt=PCT1, align="right")
    put(ws, f"H{r}", f"=E{r}*F{r}*G{r}", fmt=NUM0, align="right")
    put(ws, f"I{r}", item.note.format(row=r) if item.note else None, color=MUTED, size=9)
    n = len(item.name)
    height = 16 if n <= 62 else (30 if n <= 124 else 44)
    ws.row_dimensions[r].height = max(height, 28) if item.note else height  # ghi chú cột I dài hai dòng
    if item.hidden:
        ws.row_dimensions[r].hidden = True
    if item.differs:
        for col in "ABCDFGHI" if item.qty_input else "ABCDEFGHI":  # ô nhập giữ màu ô nhập
            ws[f"{col}{r}"].fill = FILL_DIFF


# ---------------------------------------------------------------- tổng và ghi chú
def _write_totals(ctx: BuildContext, ws: Worksheet, r_tot: int, r_last: int) -> None:
    vat_check = ctx.check_refs[CHECK_VAT_RATE]
    lines = (
        (r_tot, "TỔNG ( CHƯA BAO GỒM VAT)", f"=SUBTOTAL(9,H{FIRST_ITEM_ROW}:H{r_last})"),
        (r_tot + 1, "THUẾ GTGT", f"=H{r_tot}*G{r_tot + 1}"),
        (r_tot + 2, "TỔNG ( ĐÃ BAO GỒM VAT)", f"=H{r_tot}+H{r_tot + 1}"),
    )
    for r, label, formula in lines:
        is_vat = r == r_tot + 1
        ws.merge_cells(f"A{r}:F{r}")
        put(ws, f"A{r}", label, bold=True, fill=FILL_TOTAL, color=TEXT if is_vat else ACCENT, wrap=False)
        for col in "BCDEF":
            ws[f"{col}{r}"].border = BORDER
        put(ws, f"G{r}", f"={ctx.price_refs['VAT']}" if is_vat else None, fill=FILL_TOTAL, fmt=PCT, align="right")
        put(ws, f"H{r}", formula, bold=True, fill=FILL_TOTAL, color=TEXT if is_vat else ACCENT, fmt=NUM0, align="right")
        # ghi chú dòng thuế: chữ của ô Kiểm thuế suất (DON_GIA) khi không "Hợp lệ" — thuế sai hay chưa chốt hiện ngay trên tờ gửi đi
        put(ws, f"I{r}", f'=IF({vat_check}="{CHECK_OK}","",{vat_check})' if is_vat else None, fill=FILL_TOTAL,
            color=BAD if is_vat else TEXT, size=9 if is_vat else 10)
        ws.row_dimensions[r].height = 18


def _hidden_note(ctx: BuildContext, option: OptionSpec) -> str | None:
    """Câu nói các dòng phối hợp không thuộc phương án (ẩn, tỷ lệ 0); None khi phương án có đủ xung đột, bản vẽ combine và trục đứng."""
    clash_priced = ctx.project.is_priced_separately("XD")
    if not option.has_services and not option.includes_riser:
        return NOTE_HIDDEN if clash_priced else NOTE_HIDDEN_CLASH_INCLUDED
    if not option.has_services:
        return NOTE_HIDDEN_SERVICES if clash_priced else NOTE_HIDDEN_DRAWING_CLASH_INCLUDED
    return None if option.includes_riser else NOTE_HIDDEN_RISER


def _notes(ctx: BuildContext, idx: int, option: OptionSpec) -> list[str]:
    spec = ctx.project.quote_form
    quote = spec.options[idx]
    notes = [
        "- Phạm vi công việc : " + quote.scope + spec.scope_note_suffix,
        ctx.resolve(spec.area_note_formula.replace("{DT_TONG}", ctx.option_area_ref(option))),
        spec.input_note,
        *spec.common_notes,
        NOTE_PAYMENT,
        NOTE_CONDITIONS,
        quote.extra_note,
        *quote.extra_notes,
    ]
    if option.block_scope:
        notes.append(NOTE_BLOCK_SCOPE.format(blocks=", ".join(b.name.lower() for b in ctx.project.area.blocks if not option.covers(b.name))))
    hidden = _hidden_note(ctx, option)
    if hidden:
        notes.append(hidden)
    if spec.compare and idx + 1 in spec.compare.options:
        notes.append(spec.compare.notes[spec.compare.options.index(idx + 1)])  # câu cuối, _write_notes tô cùng màu với các dòng khác nhau
    return notes


def _write_notes(ctx: BuildContext, ws: Worksheet, idx: int, n0: int, option: OptionSpec) -> int:
    notes = _notes(ctx, idx, option)
    ws.merge_cells(f"A{n0}:A{n0 + len(notes) - 1}")
    put(ws, f"A{n0}", "Ghi chú: ", bold=True)
    for k, text in enumerate(notes):
        ws.merge_cells(f"B{n0 + k}:I{n0 + k}")
        put(ws, f"B{n0 + k}", text)
        for col in "CDEFGHI":
            ws[f"{col}{n0 + k}"].border = BORDER
        ws[f"A{n0 + k}"].border = BORDER
        lines = -(-len(text) // NOTE_CHARS_PER_LINE)
        ws.row_dimensions[n0 + k].height = 16 if lines <= 1 else 15 * lines  # ô gộp không tự giãn: thiếu chiều cao là chữ bị cắt khi in
    if ctx.project.quote_form.compare and idx + 1 in ctx.project.quote_form.compare.options:
        for col in "BCDEFGHI":
            ws[f"{col}{n0 + len(notes) - 1}"].fill = FILL_DIFF
    return len(notes)


# ---------------------------------------------------------------- khối kiểm soát giá
def _write_control_summary(ctx: BuildContext, ws: Worksheet, opt_no: int, r_tot: int, r_last: int, breakdown_ref: str, control: _ControlLayout) -> None:
    rows = control.control_rows
    breakdown_sheet = ctx.shape.breakdown_sheets[opt_no - 1]
    formulas = {
        "total": f"=H{r_tot}",
        "breakdown": f"={breakdown_ref}",
        "techroom": f'=SUMIF($B${FIRST_ITEM_ROW}:$B${r_last},"*{TECH_ROOM_MARK}*",$H${FIRST_ITEM_ROW}:$H${r_last})',
        "diff": f"=ROUND(L{rows['total']}-L{rows['breakdown']}-L{rows['techroom']},0)",
        "average": f"=L{rows['total']}/{ctx.option_area_ref(ctx.project.options[opt_no - 1])}",
    }
    put(ws, "K12", "KIỂM SOÁT GIÁ (ngoài vùng in)", bold=True, color=ACCENT, border=False, wrap=False)
    for key, label in control.SUMMARY_LABELS:
        r = rows[key]
        text = label if label else f"Tổng theo bảng diễn giải, sheet {breakdown_sheet} (đ)"
        put(ws, f"K{r}", text, wrap=False)
        put(ws, f"L{r}", formulas[key], bold=True, fmt=NUM0, align="right")


def _write_input_check(ctx: BuildContext, ws: Worksheet, opt_no: int, r_last: int, control: _ControlLayout) -> None:
    """Kiểm đầu vào của sheet Option (ngoài vùng in): số lượng âm hay tỷ lệ % diện tích ngoài 0–1 → LỆCH (cổng G3 đỏ)."""
    r = control.input_check_row
    ratios = f"L{min(control.ratio_rows.values())}:L{max(control.ratio_rows.values())}"
    qty = f"E{FIRST_ITEM_ROW}:E{r_last}"
    put(ws, f"K{r}", OPTION_INPUT_LABEL, wrap=False)
    put(ws, f"L{r}", f'=IF(OR(MIN({qty})<0,MIN({ratios})<0,MAX({ratios})>1,SUMPRODUCT(--ISTEXT({ratios}))>0),"{OPTION_INPUT_MISMATCH}","{CHECK_OK}")', bold=True)
    ctx.register_check(option_input_check_key(opt_no), ws.title, f"L{r}", CHECK_OK, f"{ws.title} đầu vào")
    red_if_mismatch(ws, f"L{r}")


def _write_control_sections(ctx: BuildContext, ws: Worksheet, opt_no: int, section_rows: dict[str, int], control: _ControlLayout) -> None:
    h = control.section_header
    put(ws, f"K{h}", "Theo mục", bold=True, color=WHITE, fill=FILL_HEADER, wrap=False)
    put(ws, f"L{h}", "Giá trị (đ)", bold=True, color=WHITE, fill=FILL_HEADER, align="center", wrap=False)
    put(ws, f"M{h}", "đ/m² sàn của khối", bold=True, color=WHITE, fill=FILL_HEADER, align="center", wrap=False)
    for section in ctx.project.quote_form.sections:
        r = control.section_rows[section.code]
        area = ctx.area_ref(section.area) if section.area else None
        if section.area and section.area.kind == "total":
            area = ctx.option_area_ref(ctx.project.options[opt_no - 1])
        put(ws, f"K{r}", section.short_name, wrap=False)
        put(ws, f"L{r}", f"=H{section_rows[section.code]}", fmt=NUM0, align="right")
        put(ws, f"M{r}", f"=L{r}/{area}" if area else None, fmt=NUM0, align="right")


def _ratio_label(spec: QuoteFormSpec, key: str) -> str:
    if key.startswith(CONSTRUCTION_BLOCK_KEY):
        block = key.removeprefix(CONSTRUCTION_BLOCK_KEY)
        return f"Kiến trúc, kết cấu: {spec.ratio_labels.get(block, block)}"
    return RATIO_LABELS.get(key) or spec.ratio_labels.get(key, key)


def _scope_ratio(ctx: BuildContext, opt_no: int, key: str) -> int:
    """1 khi khối của khoá thuộc phạm vi phương án (khoá không gắn khối: luôn 1), 0 khi ngoài phạm vi."""
    block = key.removeprefix(CONSTRUCTION_BLOCK_KEY)
    names = {b.name for b in ctx.project.area.blocks}
    return 0 if block in names and not ctx.project.options[opt_no - 1].covers(block) else 1


def _service_ratio(option: OptionSpec, key: str) -> int:
    """1/0 của hai dòng dịch vụ phối hợp: xung đột và bản vẽ combine theo has_services, combine trục đứng theo includes_riser."""
    return int(option.includes_riser if key == RATIO_RISER else option.has_services)


def _write_ratio_table(ctx: BuildContext, ws: Worksheet, opt_no: int, option: OptionSpec, control: _ControlLayout) -> None:
    """Bảng tỷ lệ % diện tích: hằng 1/0 là ô nhập nền xanh; khối có giảm trừ ở phương án tương ứng là công thức."""
    spec = ctx.project.quote_form
    rh = control.ratio_header
    put(ws, f"K{rh}", "Tỷ lệ % diện tích tính giá (cột G trỏ về đây)", bold=True, color=WHITE, fill=FILL_HEADER, wrap=False)
    put(ws, f"L{rh}", "Tỷ lệ", bold=True, color=WHITE, fill=FILL_HEADER, align="center", wrap=False)
    use_formulas = opt_no == spec.ratio_option
    for key, r in control.ratio_rows.items():
        label = _ratio_label(spec, key)
        if key == RATIO_SERVICES and not ctx.project.is_priced_separately("XD"):
            label = RATIO_SERVICES_LABEL_DRAWING_LEFT_OUT if ctx.project.is_left_out("CB") else RATIO_SERVICES_LABEL_CLASH_INCLUDED
        put(ws, f"K{r}", label, wrap=False)
        if use_formulas and key in spec.ratio_formulas:
            put(ws, f"L{r}", ctx.resolve(spec.ratio_formulas[key]), bold=True, fmt=PCT2, align="right")
            continue
        value = _service_ratio(option, key) if key in (RATIO_SERVICES, RATIO_RISER) else _scope_ratio(ctx, opt_no, key)
        put(ws, f"L{r}", value, bold=True, color=ACCENT, fill=FILL_INPUT, fmt=PCT2, align="right")
        ctx.register_input(ws.title, f"L{r}", KIND_RATIO, f"Tỷ lệ % diện tích: {label}")
    if use_formulas:
        put(ws, f"K{control.ratio_note_row}", spec.ratio_note, color=BAD, size=9, border=False)
        ws.row_dimensions[control.ratio_note_row].height = 16


def _write_control_block(ctx: BuildContext, ws: Worksheet, opt_no: int, option: OptionSpec, r_tot: int, r_last: int,
                         breakdown_ref: str, section_rows: dict[str, int], control: _ControlLayout) -> None:
    _write_control_summary(ctx, ws, opt_no, r_tot, r_last, breakdown_ref, control)
    _write_input_check(ctx, ws, opt_no, r_last, control)
    _write_control_sections(ctx, ws, opt_no, section_rows, control)
    _write_ratio_table(ctx, ws, opt_no, option, control)
    # DON_GIA giữ tham số PKT; nhắc ở đây để người đọc biết dòng phòng kỹ thuật lấy giá từ đâu
    put(ws, f"M{control.control_rows['techroom']}", f"={SHEET_UNIT_PRICE}!$A${ctx.unit_price_rows[TECH_ROOM_PRICE_CODE]}", color=MUTED, size=9, align="center")
