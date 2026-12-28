# -*- coding: utf-8 -*-
"""Ba sheet DIEN_GIAI_OP1..3: bảng diễn giải từng phương án (hạng mục, khối lượng,
đơn giá, thành tiền), cộng trước thuế, thuế, tổng, và phần chưa tính trong giá."""
from __future__ import annotations

from ..context import BuildContext, OptionResult
from ..project import BreakdownItem, OptionSpec
from ..styles import ACCENT, BAD, FILL_SECTION, FILL_TOTAL, MUTED, NUM, NUM0, PCT, fit_height, header, put, title, widths

HEADERS = ("STT", "Hạng mục", "Scope / Phạm vi thực hiện", "Căn cứ (sổ tay BIM · hồ sơ)", "ĐVT", "Khối lượng", "Đơn giá (đ)", "Thành tiền (đ)", "Ghi chú / Logic")
WIDTHS = (6, 30, 62, 34, 8, 13, 14, 17, 46)
GROUP_CONSTRUCTION = "A. TRONG GIÁ — DỰNG MÔ HÌNH XÂY DỰNG (KIẾN TRÚC, KẾT CẤU)"
GROUP_MEP = "B. TRONG GIÁ — DỰNG MÔ HÌNH CƠ ĐIỆN ({n} HỆ)"
GROUP_SERVICES = "C. TRONG GIÁ — PHỐI HỢP THEO QUY TRÌNH SỔ TAY (GIAI ĐOẠN THI CÔNG)"
GROUP_PACKAGES = "E. TRONG GIÁ — CHI PHÍ THEO GÓI (PHẦN CỨNG, PHẦN MỀM)"
GROUP_PENDING = "D. CHƯA TÍNH TRONG GIÁ — CHỜ CĐT LÀM RÕ HOẶC CHỜ ĐƠN GIÁ"
MEP_NOTE_DEDUCTED = "Tính trên toàn bộ diện tích sàn; phần không dựng được trừ ở mục G bên dưới."
MEP_NOTE_FULL = "Khối lượng = toàn bộ diện tích sàn xây dựng."
MEP_AREA_LABEL = "Khu vực dựng: "
ROOM_RATE_SUFFIX = " (chưa gồm phòng kỹ thuật tính thêm; tổng báo giá xem TONG_HOP)"  # chỉ khi dự án tính phòng kỹ thuật theo tỷ lệ
NOT_COMPUTED = "chưa tính"
SCOPED_MEP_NOTE = "Khối lượng = diện tích sàn của {blocks} (khối trong phạm vi phương án, dùng đơn giá chung). Khối có đơn giá riêng ở dòng dưới."
OWN_PRICE_NOTE = "Khối có đơn giá riêng: cộng {n} hệ của khối này ở sheet DON_GIA; chi tiết từng hệ ở sheet báo giá."
ROOM_RATE_NOTE = "Chưa gồm phòng kỹ thuật tính thêm theo tỷ lệ (dòng Technical Room modeling của sheet báo giá, cộng ở TONG_HOP)."


class _OptionWriter:
    """Con trỏ dòng và danh sách dòng có thành tiền của một sheet diễn giải."""

    def __init__(self, ws) -> None:
        self.ws = ws
        self.row = 5
        self.item_rows: list[int] = []

    def group(self, name: str) -> None:
        ws, r = self.ws, self.row
        ws.merge_cells(f"A{r}:I{r}")
        put(ws, f"A{r}", name, bold=True, color=ACCENT, fill=FILL_SECTION)
        ws.row_dimensions[r].height = 18
        self.row += 1

    def item(self, stt: str, name: str, scope: str, basis: str, unit: str, qty: object, price: object, note: str,
             compute: bool = True) -> None:
        ws, r = self.ws, self.row
        put(ws, f"A{r}", stt, align="center")
        put(ws, f"B{r}", name, bold=True)
        put(ws, f"C{r}", scope)
        put(ws, f"D{r}", basis, color=MUTED, size=9)
        put(ws, f"E{r}", unit, align="center")
        put(ws, f"F{r}", qty, fmt=NUM, align="right")
        put(ws, f"G{r}", price, fmt=NUM0, align="right")
        if compute:
            put(ws, f"H{r}", f"=F{r}*G{r}", bold=True, fmt=NUM0, align="right")
            self.item_rows.append(r)
        else:
            put(ws, f"H{r}", NOT_COMPUTED, color=BAD, align="right")
        put(ws, f"I{r}", note, color=MUTED, size=9)
        fit_height(ws, r, [name, scope, basis, note], [WIDTHS[1], WIDTHS[2], WIDTHS[3], WIDTHS[8]])
        self.row += 1

    def resolved_item(self, ctx: BuildContext, it: BreakdownItem) -> None:
        self.item(it.stt, it.name, it.scope, it.basis, it.unit, ctx.resolve(it.quantity), ctx.resolve(it.price), it.note)

    def scoped_item(self, ctx: BuildContext, it: BreakdownItem, spec: OptionSpec) -> None:
        """Dòng xây dựng của phương án chỉ dựng một số khối: diện tích của các khối đó thay cho tổng diện tích."""
        qty = ctx.resolve(it.quantity.replace("{DT_TONG}", ctx.option_area_ref(spec)))
        self.item(it.stt, it.name, f"{MEP_AREA_LABEL}{', '.join(spec.block_scope)}.\n{it.scope}", it.basis, it.unit, qty, ctx.resolve(it.price), it.note)

    def package_item(self, ctx: BuildContext, it: BreakdownItem, spec: OptionSpec) -> None:
        self.item(it.stt, it.name, it.scope, it.basis, it.unit, ctx.resolve_package(it.quantity, spec), ctx.resolve(it.price), it.note)


def build(ctx: BuildContext) -> None:
    ctx.options = tuple(build_option(ctx, spec) for spec in ctx.project.options)


def build_option(ctx: BuildContext, spec: OptionSpec) -> OptionResult:
    texts = ctx.project.breakdown
    ws = ctx.wb.create_sheet(spec.sheet_name)
    title(ws, spec.title, spec.subtitle)
    header(ws, 4, HEADERS)
    w = _OptionWriter(ws)

    w.group(GROUP_CONSTRUCTION)
    for it in texts.construction_items:
        if spec.block_scope:
            w.scoped_item(ctx, it, spec)
        else:
            w.resolved_item(ctx, it)
    w.group(GROUP_MEP.format(n=len(ctx.project.mep_systems)))
    _write_mep_items(ctx, w, spec)
    if spec.deductions:
        w.group(spec.deduction_title or "")
        for it in spec.deductions:
            w.resolved_item(ctx, it)
    services = ctx.project.service_items_of(spec)  # xung đột, bản vẽ combine theo has_services; trục đứng theo includes_riser
    if services:
        w.group(GROUP_SERVICES)
        for it in services:
            if spec.block_scope:
                w.scoped_item(ctx, it, spec)  # bản vẽ combine chỉ tính trên các khối trong phạm vi
            else:
                w.resolved_item(ctx, it)
    if texts.package_items:
        w.group(GROUP_PACKAGES)
        for it in texts.package_items:
            w.package_item(ctx, it, spec)
    subtotal_row, total_row = _write_totals(ctx, w, spec)
    w.group(GROUP_PENDING)
    for k, it in enumerate(spec.pending_items, 1):
        w.item(f"D{k}", it.name, it.scope, it.basis, it.unit, None, None, it.note, compute=False)
    widths(ws, WIDTHS)
    ws.freeze_panes = "C5"
    name = spec.sheet_name
    return OptionResult(
        sheet_name=name, ws=ws,
        subtotal_ref=f"{name}!$H${subtotal_row}", total_ref=f"{name}!$H${total_row}",
        item_refs={x: f"{name}!$H${x}" for x in w.item_rows},
    )


def _write_mep_items(ctx: BuildContext, w: _OptionWriter, spec: OptionSpec) -> None:
    texts = ctx.project.breakdown
    own = ctx.project.unit_price.block_prices
    note = MEP_NOTE_DEDUCTED if spec.deductions else MEP_NOTE_FULL
    if own:
        note = f"Khối lượng = diện tích sàn trừ {', '.join(bp.block for bp in own)} (có đơn giá riêng, ở dòng dưới)." + (f" {MEP_NOTE_DEDUCTED}" if spec.deductions else "")
    base_qty = f"={ctx.total_area_ref}" + "".join(f"-{ctx.block_total_ref(bp.block)}" for bp in own)
    if spec.block_scope:
        base_qty, note = _scoped_mep_qty(ctx, spec), SCOPED_MEP_NOTE.format(blocks=", ".join(_common_price_blocks(ctx, spec)) or "không khối nào")
    for k, system in enumerate(ctx.project.mep_systems, 1):
        scope = f"{system.scope}\n{MEP_AREA_LABEL}{spec.mep_area_text}\n{texts.lod_mep}"
        basis = f"{texts.mep_basis_prefix} {system.documents}"
        w.item(f"B{k}", f"Mô hình {system.name}", scope, basis, "m²", base_qty,
               f"={ctx.price_refs[system.code]}", note)
    n = len(ctx.project.mep_systems)
    names = "; ".join(d.name for d in ctx.project.mep_systems)
    for k, bp in enumerate(own, n + 1):
        w.item(f"B{k}", f"Mô hình {n} hệ cơ điện — {bp.block}", f"{names}. Phạm vi từng hệ như các dòng trên.\n{texts.lod_mep}", texts.mep_basis_prefix, "m²",
               f"={ctx.block_total_ref(bp.block)}" if spec.covers(bp.block) else 0, f"={ctx.price_refs[bp.total_code]}", OWN_PRICE_NOTE.format(n=n))


def _common_price_blocks(ctx: BuildContext, spec: OptionSpec) -> list[str]:
    """Các khối trong phạm vi phương án dùng đơn giá cơ điện chung."""
    own = {bp.block for bp in ctx.project.unit_price.block_prices}
    return [b for b in spec.block_scope if b not in own]


def _scoped_mep_qty(ctx: BuildContext, spec: OptionSpec) -> object:
    blocks = _common_price_blocks(ctx, spec)
    return "=" + "+".join(ctx.block_total_ref(b) for b in blocks) if blocks else 0


def _write_totals(ctx: BuildContext, w: _OptionWriter, spec: OptionSpec) -> tuple[int, int]:
    """Cộng trước thuế, thuế GTGT, tổng, bình quân; trả về (dòng cộng, dòng tổng)."""
    ws = w.ws
    r = w.row
    subtotal_row = r
    suffix = ROOM_RATE_SUFFIX if ctx.project.room_rate_codes else ""
    put(ws, f"B{r}", "CỘNG TRƯỚC THUẾ" + suffix, bold=True, fill=FILL_TOTAL)
    for col in "ACDEFGI":
        put(ws, f"{col}{r}", None, fill=FILL_TOTAL)
    put(ws, f"H{r}", "=" + "+".join(f"H{x}" for x in w.item_rows), bold=True, fill=FILL_TOTAL, fmt=NUM, align="right")
    if ctx.project.room_rate_codes:
        put(ws, f"I{r}", ROOM_RATE_NOTE, color=MUTED, size=9, fill=FILL_TOTAL)
        ws.row_dimensions[r].height = 30
    r += 1
    put(ws, f"B{r}", "Thuế GTGT" + (" của phần trên" if suffix else ""), fill=FILL_TOTAL)
    for col in "ACDEFI":
        put(ws, f"{col}{r}", None, fill=FILL_TOTAL)
    put(ws, f"G{r}", f"={ctx.price_refs['VAT']}", fill=FILL_TOTAL, fmt=PCT, align="right")
    put(ws, f"H{r}", f"=H{subtotal_row}*G{r}", fill=FILL_TOTAL, fmt=NUM, align="right")
    r += 1
    put(ws, f"B{r}", "TỔNG GIÁ TRỊ" + suffix, bold=True, color=ACCENT, fill=FILL_TOTAL, size=11)
    for col in "ACDEFGI":
        put(ws, f"{col}{r}", None, fill=FILL_TOTAL)
    put(ws, f"H{r}", f"=H{subtotal_row}+H{r - 1}", bold=True, color=ACCENT, fill=FILL_TOTAL, fmt=NUM, align="right", size=11)
    total_row = r
    if suffix:
        ws.row_dimensions[subtotal_row].height = ws.row_dimensions[total_row].height = 44
    r += 1
    put(ws, f"B{r}", "Bình quân trên m² sàn được dựng" if spec.block_scope else "Bình quân trên m² sàn xây dựng", color=MUTED)
    for col in "ACDEFGI":
        put(ws, f"{col}{r}", None)
    put(ws, f"H{r}", f"=H{subtotal_row}/{ctx.option_area_ref(spec)}", fmt=NUM, align="right", color=MUTED)
    w.row = r + 2
    return subtotal_row, total_row
