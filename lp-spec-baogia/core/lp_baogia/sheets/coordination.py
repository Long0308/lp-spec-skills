# -*- coding: utf-8 -*-
"""Sheet KE_HOACH_PHOI_HOP: kế hoạch phối hợp BIM theo Sổ tay BIM của đơn vị.

Bảng 1 — kế hoạch phối hợp tham khảo của sổ tay (Bảng 53, tr.158), chữ trích nguyên văn
từ dữ liệu `sotay_tables.jsonl`. Bảng 2 — kế hoạch của dự án: ngày họp đầu, chu kỳ, số
vòng là ô nhập; ngày các vòng là công thức WORKDAY trừ ngày lễ của LO_TRINH. Bảng 3 —
các bước phối hợp theo lưu đồ Bảng 54 (tr.159), chép từ `sotay_flowcharts.jsonl`,
nguồn AI đọc ảnh, chưa có người duyệt."""
from __future__ import annotations

from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.worksheet.worksheet import Worksheet

from ..context import KIND_DATE, KIND_NON_NEGATIVE, KIND_TEXT, BuildContext
from ..names import SHEET_COORDINATION, SHEET_ROADMAP
from ..styles import ACCENT, BAD, DATE, FILL_INPUT, MUTED, fit_height, header, put, title, widths
from .roadmap import HOLIDAY_RANGE, START_CELL
from .unit_price import CHECK_OK, red_if_mismatch

CHECK_COORDINATION_INPUT = "COORDINATION_INPUT"  # khoá trong ctx.check_refs
COORDINATION_INPUT_MISMATCH = "LỆCH: ngày họp đầu tiên, chu kỳ hoặc số vòng nhập sai"

# ---- Bảng 53 (nguyên văn từ sotay_tables.jsonl, id …::B53) ---------------------------------
HANDBOOK_TABLE_NO = 53
HANDBOOK_TABLE_PAGE = 158
HANDBOOK_TABLE_SECTION = "5.3.1/b/s~5"
HANDBOOK_TABLE_TITLE = "Kế hoạch phối hợp BIM (tham khảo)"
HANDBOOK_HEADER = ("TT", "Khu vực", "Tầng", "Ngày họp", "Lưu ý")
HANDBOOK_ROWS: tuple[tuple[str, str, str, str, str], ...] = (
    ("", "", "", "(dự kiến)", ""),
    ("1", "Podium", "Level 01", "14/05/2026", "Podium"),
    ("2", "Podium", "Level 02", "28/05/2026", "Podium"),
    ("3", "Podium", "Level 03", "15/06/2026", "Podium"),
    ("4", "Podium", "Level 04", "10/07/2026", "Podium"),
    ("5", "Podium", "Level 05", "20/07/2026", "Final Podium"),
    ("6", "Podium", "Level 05", "20/07/2026", "Pool"),
    ("7", "Tower", "6–20", "30/07/2026", "Typical floor"),
    ("8", "Tower", "21", "10/12/2026", "Refuge"),
    ("9", "Tower", "Landscape", "10/12/2026", "Typical floor"),
    ("10", "Tower", "22–38", "25/12/2026", "Penthouse"),
    ("11", "Tower", "39", "25/04/2027", "Pool"),
    ("12", "Tower", "39", "25/04/2027", "Final Coordinate"),
)
HANDBOOK_BASIS = f"Bảng {HANDBOOK_TABLE_NO}, tr.{HANDBOOK_TABLE_PAGE}, mục {HANDBOOK_TABLE_SECTION}"

# ---- Bảng 54 (lưu đồ, nguyên văn từ sotay_flowcharts.jsonl, id …::B54::LD) ---------------
FLOWCHART_TABLE_NO = 54
FLOWCHART_PAGE = 159
FLOWCHART_SECTION = "5.3.2/a"
FLOWCHART_TITLE = "Lưu đồ phối hợp và phân quyền trách nhiệm trong thi công"
FLOWCHART_WARNING = "LƯU ĐỒ DO AI ĐỌC ẢNH, CHƯA CÓ NGƯỜI DUYỆT"
FLOWCHART_NODES: tuple[tuple[str, str, str, str, str], ...] = (  # (ô, loại, chữ trong ô, TT, trách nhiệm)
    ("n1", "bat_dau", "Mô hình BIM các bộ môn", "1", "PQLTK"),
    ("n2", "buoc", "Kiểm tra và cập nhật mô hình", "2", "BCH"),
    ("n3", "buoc", "Phối hợp mô hình đa bộ môn", "3", "BCH"),
    ("n4", "quyet_dinh", "Kiểm tra xung đột", "5", "BCH, BIM"),
    ("n5", "buoc", "Tạo Report", "5", "BCH, BIM"),
    ("n6", "buoc", "Họp phối hợp mô hình", "4", "CĐT, TVTK, TVGS, BCH, BIM"),
    ("n7", "buoc", "Đệ trình RFI", "3", "BCH"),
    ("n8", "ket_thuc", "Mô hình Combine", "6", "BCH"),
)
FLOWCHART_EDGES: tuple[tuple[str, str, str | None], ...] = (  # (từ, tới, nhãn mũi tên)
    ("n1", "n2", None), ("n2", "n3", None), ("n3", "n4", None), ("n4", "n5", "Không đạt"),
    ("n4", "n8", "Đạt"), ("n5", "n6", None), ("n6", "n7", None), ("n7", "n2", None),
)
FLOWCHART_BASIS = f"Bảng {FLOWCHART_TABLE_NO}, tr.{FLOWCHART_PAGE}, mục {FLOWCHART_SECTION} — AI đọc ảnh, chưa duyệt"
KIND_LABELS = {"bat_dau": "Bắt đầu", "buoc": "Bước", "quyet_dinh": "Quyết định", "ket_thuc": "Kết thúc"}

# ---- bố cục ------------------------------------------------------------------------------
ROUND_ROWS = 12  # số dòng vòng họp của dự án (bằng số dòng của Bảng 53)
PENDING = "Chờ chốt"
PLAN_HEADER = ("TT", "Khu vực", "Tầng / nhóm mặt bằng", "Ngày họp (công thức)", "Lưu ý", "Căn cứ sổ tay")
FLOW_HEADER = ("Ô", "Loại", "Bước (chữ trong ô)", "TT", "Trách nhiệm", "Bước kế tiếp (mũi tên)", "Căn cứ")
WIDTHS = (6, 22, 30, 20, 30, 44, 40)


def build(ctx: BuildContext) -> None:
    ws = ctx.wb.create_sheet(SHEET_COORDINATION)
    title(ws, "KẾ HOẠCH PHỐI HỢP BIM — THEO SỔ TAY BIM CỦA ĐƠN VỊ (Bảng 53, Bảng 54)",
          "Bảng 1: kế hoạch phối hợp tham khảo của sổ tay, chữ trích nguyên văn. Bảng 2: kế hoạch của dự án — ô nền xanh là ô nhập; "
          f"ngày họp tính bằng WORKDAY từ ngày họp đầu tiên (mặc định = ngày bắt đầu {SHEET_ROADMAP}), trừ ngày nghỉ lễ ở {SHEET_ROADMAP} cột M. "
          "Bảng 3: các bước phối hợp theo lưu đồ Bảng 54 (lưu đồ do AI đọc ảnh, chưa có người duyệt).", "G")
    r = _write_handbook_table(ws, 4)
    r = _write_project_plan(ctx, ws, r + 2)
    _write_flowchart(ws, r + 2)
    widths(ws, WIDTHS)
    ws.freeze_panes = "B6"


def _write_handbook_table(ws: Worksheet, r: int) -> int:
    """Bảng 1: Bảng 53 nguyên văn + cột Căn cứ. Trả về dòng cuối."""
    put(ws, f"A{r}", f"BẢNG 1 — {HANDBOOK_TABLE_TITLE.upper()} — Sổ tay {HANDBOOK_BASIS}", bold=True, color=ACCENT, border=False, wrap=False)
    header(ws, r + 1, (*HANDBOOK_HEADER, "Căn cứ"))
    for k, row in enumerate(HANDBOOK_ROWS):
        rr = r + 2 + k
        for col, text in zip("ABCDE", row):
            put(ws, f"{col}{rr}", text or None, align="center" if col in "AD" else "left")
        put(ws, f"F{rr}", HANDBOOK_BASIS, color=MUTED, size=9)
    return r + 1 + len(HANDBOOK_ROWS)


def _write_project_plan(ctx: BuildContext, ws: Worksheet, r: int) -> int:
    """Bảng 2: ô nhập (ngày đầu, chu kỳ, số vòng) và các vòng họp với ngày là công thức WORKDAY. Trả về dòng cuối."""
    put(ws, f"A{r}", "BẢNG 2 — KẾ HOẠCH PHỐI HỢP CỦA DỰ ÁN (khu vực theo mục 5.3.2/b bước 3.1–3.5; ngày là công thức)", bold=True, color=ACCENT, border=False, wrap=False)
    start, cycle, rounds = r + 1, r + 2, r + 3
    put(ws, f"B{start}", f"Ngày họp phối hợp đầu tiên (nhập; mặc định = ngày bắt đầu {SHEET_ROADMAP}!{START_CELL})", bold=True)
    put(ws, f"C{start}", f'=IF({SHEET_ROADMAP}!${START_CELL[0]}${START_CELL[1:]}="","",{SHEET_ROADMAP}!${START_CELL[0]}${START_CELL[1:]})',
        fill=FILL_INPUT, fmt=DATE, align="center")
    put(ws, f"B{cycle}", "Chu kỳ họp phối hợp (số ngày làm việc giữa hai vòng) — nhập", bold=True)
    put(ws, f"C{cycle}", None, fill=FILL_INPUT, align="center")
    put(ws, f"D{cycle}", PENDING, color=BAD, bold=True, border=False, wrap=False)
    put(ws, f"B{rounds}", "Số vòng họp phối hợp dự kiến — nhập", bold=True)
    put(ws, f"C{rounds}", None, fill=FILL_INPUT, align="center")
    put(ws, f"D{rounds}", PENDING, color=BAD, bold=True, border=False, wrap=False)
    h = rounds + 2
    header(ws, h, PLAN_HEADER)
    plan = ctx.project.coordination.rounds
    n_rows = max(ROUND_ROWS, len(plan))
    for k in range(n_rows):
        rr = h + 1 + k
        item = plan[k] if k < len(plan) else None
        put(ws, f"A{rr}", k + 1, align="center")
        put(ws, f"B{rr}", item.area if item else None, fill=None if item else FILL_INPUT, bold=bool(item))
        put(ws, f"C{rr}", item.floors if item else None, fill=None if item else FILL_INPUT)
        put(ws, f"D{rr}", _meeting_date_formula(rr, start, cycle, rounds), fmt=DATE, align="center")
        put(ws, f"E{rr}", item.note if item else None, fill=None if item else FILL_INPUT, color=MUTED, size=9)
        put(ws, f"F{rr}", item.basis if item else None, color=MUTED, size=9)
        if item:
            fit_height(ws, rr, (item.area, item.floors, item.note, item.basis), (22, 30, 30, 44))
    last = h + n_rows
    put(ws, f"B{last + 1}", "Số vòng đã có ngày họp", color=MUTED)
    put(ws, f"D{last + 1}", f"=COUNT(D{h + 1}:D{last})", align="center", color=MUTED)
    _add_validations(ws, start, cycle, rounds)
    _register_inputs(ctx, ws, start, cycle, rounds, h + 1 + len(plan), last)
    _write_input_check(ctx, ws, last + 2, start, cycle, rounds, n_rows)
    return last + 2


def _register_inputs(ctx: BuildContext, ws: Worksheet, start: int, cycle: int, rounds: int, first_free: int, last: int) -> None:
    ctx.register_input(ws.title, f"C{start}", KIND_DATE, "Ngày họp phối hợp đầu tiên")
    ctx.register_input(ws.title, f"C{cycle}", KIND_NON_NEGATIVE, "Chu kỳ họp phối hợp (ngày làm việc)")
    ctx.register_input(ws.title, f"C{rounds}", KIND_NON_NEGATIVE, "Số vòng họp phối hợp")
    if first_free <= last:
        ctx.register_input(ws.title, f"B{first_free}:C{last}", KIND_TEXT, "Khu vực, tầng của vòng họp thêm")
        ctx.register_input(ws.title, f"E{first_free}:E{last}", KIND_TEXT, "Lưu ý của vòng họp thêm")


def _write_input_check(ctx: BuildContext, ws: Worksheet, r: int, start: int, cycle: int, rounds: int, n_rows: int) -> None:
    """Ngày họp đầu tiên là ngày; chu kỳ là số nguyên từ 1; số vòng từ 1 tới số dòng của bảng (để trống = chưa chốt)."""
    s, c, n = f"C{start}", f"C{cycle}", f"C{rounds}"
    put(ws, f"B{r}", f"Kiểm đầu vào: ngày họp đầu tiên là ngày; chu kỳ là số nguyên từ 1; số vòng từ 1 đến {n_rows}; để trống = chưa chốt", color=MUTED)
    bad_start = f'AND({s}<>"",IFERROR(OR(NOT(ISNUMBER({s})),{s}<1,{s}<>INT({s})),TRUE))'  # ngày là số nguyên từ 1
    bad_cycle = f'AND({c}<>"",IFERROR(OR({c}<1,{c}<>INT({c})),TRUE))'
    bad_rounds = f'AND({n}<>"",IFERROR(OR({n}<1,{n}>ROWS(D{r - 1 - n_rows}:D{r - 2}),{n}<>INT({n})),TRUE))'
    put(ws, f"D{r}", f'=IF(OR({bad_start},{bad_cycle},{bad_rounds}),"{COORDINATION_INPUT_MISMATCH}","{CHECK_OK}")', bold=True, align="center")
    ctx.register_check(CHECK_COORDINATION_INPUT, ws.title, f"D{r}", CHECK_OK, "KE_HOACH_PHOI_HOP đầu vào")
    red_if_mismatch(ws, f"D{r}")
    ws.row_dimensions[r].height = 30


def _meeting_date_formula(row: int, start: int, cycle: int, rounds: int) -> str:
    """Ngày vòng k = WORKDAY(ngày đầu, (k − 1) × chu kỳ, ngày lễ của LO_TRINH); trống khi thiếu đầu vào hoặc k > số vòng."""
    s, c, n = f"$C${start}", f"$C${cycle}", f"$C${rounds}"
    return f'=IF(OR({s}="",{c}="",{n}="",A{row}>{n}),"",WORKDAY({s},(A{row}-1)*{c},{SHEET_ROADMAP}!{HOLIDAY_RANGE}))'


def _add_validations(ws: Worksheet, start: int, cycle: int, rounds: int) -> None:
    dv_date = DataValidation(type="date", operator="greaterThan", formula1="36526", allow_blank=True, showErrorMessage=True, errorTitle="Ngày họp đầu tiên",
                             error="Nhập ngày dạng dd/mm/yyyy.")
    dv_whole = DataValidation(type="whole", operator="greaterThanOrEqual", formula1="1", allow_blank=True, showErrorMessage=True, errorTitle="Số nguyên",
                              error="Nhập số nguyên từ 1 trở lên.")
    ws.add_data_validation(dv_date)
    ws.add_data_validation(dv_whole)
    dv_date.add(f"C{start}")
    dv_whole.add(f"C{cycle}")
    dv_whole.add(f"C{rounds}")


def _next_steps(node_id: str) -> str:
    texts = {n[0]: n[2] for n in FLOWCHART_NODES}
    parts = []
    for src, dst, label in FLOWCHART_EDGES:
        if src == node_id:
            parts.append((f"{label} → " if label else "→ ") + f"{dst} «{texts[dst]}»")
    return "; ".join(parts) or "—"


def _write_flowchart(ws: Worksheet, r: int) -> int:
    """Bảng 3: 8 ô của lưu đồ Bảng 54 với TT, trách nhiệm và mũi tên; nhãn AI đọc ảnh."""
    put(ws, f"A{r}", f"BẢNG 3 — CÁC BƯỚC PHỐI HỢP VÀ TRÁCH NHIỆM — {FLOWCHART_TITLE} (Sổ tay Bảng {FLOWCHART_TABLE_NO}, tr.{FLOWCHART_PAGE}, mục {FLOWCHART_SECTION})",
        bold=True, color=ACCENT, border=False, wrap=False)
    put(ws, f"A{r + 1}", FLOWCHART_WARNING + " — ô, mũi tên và trách nhiệm do mô hình ngôn ngữ chép từ ảnh tables_img/B54-tr159.png; đối chiếu ảnh gốc trước khi dùng.",
        color=BAD, bold=True, border=False, wrap=False)
    header(ws, r + 2, FLOW_HEADER)
    for k, (node_id, kind, text, tt, owner) in enumerate(FLOWCHART_NODES):
        rr = r + 3 + k
        put(ws, f"A{rr}", node_id, align="center")
        put(ws, f"B{rr}", KIND_LABELS.get(kind, kind), align="center")
        put(ws, f"C{rr}", text, bold=True)
        put(ws, f"D{rr}", tt, align="center")  # chuỗi nguyên văn, không phải số
        put(ws, f"E{rr}", owner)
        put(ws, f"F{rr}", _next_steps(node_id), color=MUTED, size=9)
        put(ws, f"G{rr}", FLOWCHART_BASIS, color=MUTED, size=9)
        fit_height(ws, rr, (text, owner, _next_steps(node_id)), (30, 30, 44))
    return r + 2 + len(FLOWCHART_NODES)
