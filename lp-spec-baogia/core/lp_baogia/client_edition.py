# -*- coding: utf-8 -*-
"""Bản gửi Chủ đầu tư, tách từ file báo giá nội bộ đã được Excel tính lại.

File nội bộ chứa đơn giá, giả định và tên hợp đồng khác nên không gửi nguyên. Bản gửi chỉ giữ vài sheet,
chỉ GIÁ TRỊ (không công thức, không tên vùng), bỏ khối kiểm soát giá và cột phân tích nội bộ, viết lại các câu
dẫn tới sheet không có trong bản gửi. Cổng `find_blockers` quét lại toàn bộ ô: còn chữ nội bộ thì không cho gửi."""
from __future__ import annotations

import re
import unicodedata
from pathlib import Path
from typing import Sequence

import openpyxl
from openpyxl.cell.cell import MergedCell
from openpyxl.formatting.formatting import ConditionalFormattingList
from openpyxl.utils import range_boundaries
from openpyxl.workbook.workbook import Workbook
from openpyxl.worksheet.datavalidation import DataValidationList
from openpyxl.worksheet.worksheet import Worksheet

from .names import SHEET_COMPARE, SHEET_CONDITIONS, SHEET_QUESTIONS, SHEET_SCOPE, sheet_order
from .project import STATUS_ASSUMED
from .shape import shape_of_workbook

CLIENT_COMMON_SHEETS: tuple[str, ...] = (SHEET_SCOPE, SHEET_COMPARE, SHEET_CONDITIONS, SHEET_QUESTIONS)  # không có QUY_TRINH: tên phòng ban và cơ sở chi phí nội bộ


def client_sheets(quote_sheets: Sequence[str]) -> tuple[str, ...]:
    """Sheet của bản gửi: các sheet báo giá (mỗi phương án một sheet) rồi các sheet chung."""
    return (*quote_sheets, *CLIENT_COMMON_SHEETS)


def hidden_sheet_names(quote_sheets: Sequence[str], breakdown_sheets: Sequence[str]) -> tuple[str, ...]:
    """Tên sheet nội bộ KHÔNG có trong bản gửi (kể cả các sheet diễn giải theo phương án): chữ này không được lọt vào ô nào của bản gửi."""
    keep = client_sheets(quote_sheets)
    return tuple(name for name in sheet_order(quote_sheets, breakdown_sheets) if name not in keep)


def quote_sheets_of_client(wb: Workbook) -> tuple[str, ...]:
    """Sheet báo giá của một bản gửi: mọi sheet đứng trước PHAM_VI (make_client_workbook xếp sheet báo giá lên đầu)."""
    names = list(wb.sheetnames)
    return tuple(names[: names.index(SHEET_SCOPE)]) if SHEET_SCOPE in names else ()


QUOTE_LAST_COLUMN = 9  # I; từ J trở đi là khối kiểm soát giá nội bộ
QUESTION_INTERNAL_COLUMNS = ("D", "E")  # "Vì sao phải hỏi", "Ảnh hưởng tới giá": phân tích nội bộ
BINARY_NOISE = 1e-4
TOTAL_LABEL = "TỔNG ( CHƯA"
INTERNAL_WORDS: tuple[str, ...] = (STATUS_ASSUMED, "Chờ chốt", "LỆCH", "CHƯA ĐỦ", "CHƯA ĐẠT", "nội bộ", "thương lượng", "bỏ ẩn", "Phòng Đấu thầu", "man-month", ".py", ".ps1", "' + ")  # "' + ": mã nguồn lọt vào ô chữ
UNSET_TAX = "Chờ chốt: thuế suất"

# Quy tắc viết lại chữ: (mẫu regex, câu thay); None = xoá cả ô. Hai nguồn:
# - CORE_REWRITES: chỉ cho câu do LÕI sinh (ghi chú dựng ở quote_form, nhãn ở scope và annexes), dự án nào cũng gặp;
# - Project.client_rewrites: câu do DỰ ÁN tự viết (điều kiện, ghi chú, mô tả bộ môn…), khai ở du_an/<mã>.py.
# Thứ tự áp: lõi trước, dự án sau (dự án làm tinh lại được câu đã qua lõi); ô đã bị xoá (None) thì dừng.
CORE_REWRITES: tuple[tuple[str, str | None], ...] = (
    # NOTE_PAYMENT của quote_form; dự án nào chỉ rõ điều khoản thanh toán số mấy thì viết lại ở client_rewrites
    (r"^- Thanh toán theo đợt: lịch đợt, .*$", "- Thanh toán theo đợt: tỷ lệ từng đợt ở sheet DIEU_KIEN."),
    (r"^- Các dòng MEPF clash detection.*$", "- Kiểm soát xung đột, bản vẽ combine MEPF và combine trục đứng không thuộc phương án này."),  # NOTE_HIDDEN của quote_form
    (r"^- Các dòng MEPF combine drawing.*$", "- Bản vẽ combine MEPF và combine trục đứng chưa gồm trong phương án này, báo riêng khi có yêu cầu."),  # NOTE_HIDDEN_CLASH_INCLUDED
    (r"^- Hai dòng MEPF clash detection.*$", "- Kiểm soát xung đột và bản vẽ combine MEPF không thuộc phương án này."),  # NOTE_HIDDEN_SERVICES
    (r"^- Dòng MEPF combine drawing.*$", "- Bản vẽ combine MEPF chưa gồm trong phương án này, báo riêng khi có yêu cầu."),  # NOTE_HIDDEN_DRAWING_CLASH_INCLUDED
    (r"^- Dòng combine trục đứng.*$", "- Combine trục đứng chưa gồm trong phương án này, báo riêng khi có yêu cầu."),  # NOTE_HIDDEN_RISER
    (r"^Khớp sheet DIEN_TICH$", None),  # ô kiểm dòng Cộng của scope
    (r"^Giả định đang dùng nếu chưa có trả lời$", "Nhà thầu đang tính theo (khi chưa có trả lời)"),  # tiêu đề cột của annexes.QUESTION_HEADERS
)


def confidential_hits(text: str, names: Sequence[str]) -> list[str]:
    """Tên phải giấu còn nằm trong một đoạn chữ. Không phân biệt hoa thường; giữa các tiếng có thể là khoảng trắng bất kỳ, gạch, hoặc viết liền.
    Bỏ ký tự ẩn (dính khi chép từ Word) và quy chữ toàn chiều rộng về chữ thường dùng. Giới hạn: không nhận chữ Hy Lạp, Nga giả dạng chữ Latin."""
    text = "".join(c for c in unicodedata.normalize("NFKC", text) if unicodedata.category(c) != "Cf")
    return [n for n in names if re.search(r"(?<!\w)" + r"[\s_\-–—.]*".join(re.escape(part) for part in re.split(r"[\s\-]+", n)) + r"(?!\w)", text, re.IGNORECASE)]


def rewrite_text(text: str, project_rewrites: Sequence[tuple[str, str | None]] = ()) -> str | None:
    """Viết lại một ô chữ cho bản gửi: quy tắc lõi rồi quy tắc dự án. Trả None khi ô phải xoá."""
    for pattern, replacement in (*CORE_REWRITES, *project_rewrites):
        if re.search(pattern, text):
            if replacement is None:
                return None
            text = re.sub(pattern, replacement, text)
    return text


def _blank_hidden_rows(ws: Worksheet) -> None:
    """Dòng ẩn là hạng mục không thuộc phương án (thành tiền 0) nhưng vẫn mang đơn giá: xoá nội dung để bỏ ẩn cũng không thấy."""
    for r in range(1, ws.max_row + 1):
        if not ws.row_dimensions[r].hidden:
            continue
        if ws[f"H{r}"].value:
            raise ValueError(f"{ws.title}!H{r}: dòng ẩn có thành tiền {ws[f'H{r}'].value}, không được xoá")
        for col in range(1, QUOTE_LAST_COLUMN + 1):
            cell = ws.cell(r, col)
            if not isinstance(cell, MergedCell):
                cell.value = None


def _strip_sheet(ws: Worksheet, quote_sheets: Sequence[str]) -> None:
    ws.conditional_formatting = ConditionalFormattingList()
    ws.data_validations = DataValidationList()
    if ws.title in quote_sheets:
        for merged in [m for m in ws.merged_cells.ranges if range_boundaries(str(m))[0] > QUOTE_LAST_COLUMN]:
            ws.unmerge_cells(str(merged))
        _blank_hidden_rows(ws)
        ws.delete_cols(QUOTE_LAST_COLUMN + 1, max(ws.max_column - QUOTE_LAST_COLUMN, 1))
    if ws.title == SHEET_QUESTIONS:
        for col in QUESTION_INTERNAL_COLUMNS:
            for row in range(4, ws.max_row + 1):
                ws[f"{col}{row}"].value = None
            ws.column_dimensions[col].hidden = True


def _rewrite_sheet(ws: Worksheet, project_rewrites: Sequence[tuple[str, str | None]] = ()) -> None:
    for row in ws.iter_rows():
        for cell in row:
            if isinstance(cell.value, str):
                new = rewrite_text(cell.value, project_rewrites)
                if new != cell.value:
                    cell.value = new
            elif isinstance(cell.value, float) and abs(cell.value - round(cell.value)) < BINARY_NOISE:
                cell.value = round(cell.value)  # chỉ bỏ số lẻ nhị phân; tiền lẻ thật giữ nguyên để cộng dòng ra đúng tổng


def quote_totals(wb: Workbook, quote_sheets: Sequence[str] | None = None) -> tuple[float, ...]:
    """Dòng TỔNG (CHƯA BAO GỒM VAT) của từng sheet Option (mặc định: các sheet đứng trước PHAM_VI của bản gửi)."""
    out = []
    for name in quote_sheets if quote_sheets is not None else quote_sheets_of_client(wb):
        ws = wb[name]
        row = next(r for r in range(1, ws.max_row + 1) if str(ws[f"A{r}"].value or "").startswith(TOTAL_LABEL))
        out.append(ws[f"H{row}"].value)
    return tuple(out)


def find_blockers(wb: Workbook, confidential: tuple[str, ...], hidden_sheets: Sequence[str] | None = None) -> list[str]:
    """Ô còn chữ nội bộ, tên dự án khác, tên sheet không có trong bản gửi, công thức hay giá trị lỗi.
    `hidden_sheets`: tên sheet nội bộ đã bị bỏ (mặc định: mọi sheet cố định của lõi ngoài bản gửi; truyền `hidden_sheet_names(...)` để có cả sheet diễn giải)."""
    if hidden_sheets is None:
        hidden_sheets = hidden_sheet_names(quote_sheets_of_client(wb), ())
    words = (*INTERNAL_WORDS, *hidden_sheets)
    out: list[str] = []
    for ws in wb.worksheets:
        for row in ws.iter_rows():
            for cell in row:
                v = cell.value
                if not isinstance(v, str):
                    continue
                hits = [w for w in words if w.lower() in v.lower()] + confidential_hits(v, confidential) if not v.startswith(("=", "#")) else ["công thức hoặc ô lỗi"]
                if hits:
                    out.append(f"{ws.title}!{cell.coordinate}: {', '.join(hits)} — {v[:70]}")
    return out


def make_client_workbook(source: str | Path, project_rewrites: Sequence[tuple[str, str | None]] = (),
                         quote_sheets: Sequence[str] | None = None) -> Workbook:
    """Mở file nội bộ lấy giá trị, giữ các sheet gửi và làm sạch. File phải đã được Excel tính lại và lưu.
    `project_rewrites` là Project.client_rewrites của dự án; `quote_sheets` là các sheet báo giá (mặc định đọc ngược từ file)."""
    wb = openpyxl.load_workbook(source, data_only=True)
    quote = tuple(quote_sheets) if quote_sheets is not None else shape_of_workbook(wb).quote_sheets
    missing = [name for name in client_sheets(quote) if name not in wb.sheetnames]
    if not quote or missing:
        raise ValueError(f"{source}: không có đủ sheet cho bản gửi (báo giá {list(quote)}; thiếu {missing})")
    if any(t is None for t in quote_totals(wb, quote)):
        raise ValueError(f"{source}: chưa có giá trị tính sẵn — chạy tinh_lai.ps1 -Luu trước")
    keep = client_sheets(quote)
    for ws in list(wb.worksheets):
        if ws.title not in keep:
            wb.remove(ws)
    wb.defined_names.clear()
    for ws in wb.worksheets:
        _strip_sheet(ws, quote)
        _rewrite_sheet(ws, project_rewrites)
    wb._sheets = [wb[t] for t in keep]
    wb.active = 0
    wb.properties.creator = wb.properties.lastModifiedBy = ""
    return wb
