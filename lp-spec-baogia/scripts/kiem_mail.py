# -*- coding: utf-8 -*-
"""Kiểm mail báo giá trước khi gửi: mọi số tiền trong mail phải có trong file Excel đính kèm, hoặc tính ra được từ số trong file.

  py -3.13 kiem_mail.py --mail <mail.html> --file <bản gửi.xlsx> [--tinh "2072748400=3211573400-1138825000"] [--nhap]

Số suy ra (tổng con, chênh lệch) khai bằng --tinh, mỗi phép một lần; vế phải chỉ gồm cộng, trừ các số đã có trong file
hoặc đã khai trước đó. Chỗ còn "<cần bổ sung: …>" làm mail bị từ chối; --nhap (đang soạn) thì chỉ cảnh báo.
Mã thoát: 0 đạt · 1 có số không khớp hoặc còn chỗ trống · 2 thiếu tệp, khai sai."""
import argparse
import html
import re
import sys
from pathlib import Path
from zipfile import BadZipFile

import openpyxl
from openpyxl.utils.exceptions import InvalidFileException

MONEY = re.compile(r"(?<![\d.])\d{1,3}(?:\.\d{3})+(?![\d.]*\d)")
OTHER_MONEY = re.compile(
    r"(?<![\w.,+])(?:(?P<plain>[1-9]\d{6,})(?![.,]?\d)|(?P<unit>[1-9]\d{3,}) ?(?:đ|vnd|vnđ|đồng)\b"
    r"|(?P<comma>\d{1,3}(?:,\d{3})+)(?![\d,])|(?P<space>[1-9]\d{0,2}(?: \d{3}){2,})(?!\d))",
    re.IGNORECASE,
)
WORD_MONEY = re.compile(r"(?<![\w.,])(\d+(?:[.,]\d+)?) ?(tỷ|tỉ|triệu|tr)\b(?! (?:lệ|số|trọng|giá))", re.IGNORECASE)
WORD_SCALE = {"tỷ": 10**9, "tỉ": 10**9, "triệu": 10**6, "tr": 10**6}
BLANK = "cần bổ sung"
MIN_TERM = 1000  # số hạng nhỏ hơn mức này không phải tiền; cho qua thì --tinh cộng bừa số lượng cũng "khớp"


class MailCheckError(ValueError):
    """Khai báo sai hoặc thiếu tệp."""


def visible_text(source: str) -> str:
    """Chữ người nhận thấy. Thẻ khối (đoạn, ô bảng, dòng) thành xuống dòng; thẻ trong dòng (đậm, màu) bỏ hẳn để không cắt đôi con số."""
    body = re.sub(r"(?is)<(script|style)\b.*?</\1>|<!--.*?-->", "\n", source)
    body = re.sub(r"(?i)</?(?:p|div|li|ul|ol|table|tbody|thead|tr|td|th|br|h[1-6]|main|body|html|head|title|button)\b[^>]*>", "\n", body)
    return html.unescape(re.sub(r"</?[a-zA-Z][^>]*>", "", body)).replace("\xa0", " ")


def amounts(text: str) -> set[int]:
    """Các số viết có dấu chấm ngăn nghìn (1.067.208.400, 14.802)."""
    return {int(match.replace(".", "")) for match in MONEY.findall(text)}


def mail_amounts(text: str) -> set[int]:
    """Mọi cách viết tiền trong mail quy về một số: 3.500.000, 3500000đ, 3,500,000, 3 500 000, 3,5 triệu, 3,5tr."""
    found = amounts(text)
    for match in OTHER_MONEY.finditer(text):
        found.add(int(re.sub(r"[ ,]", "", next(value for value in match.groups() if value))))
    for number, word in WORD_MONEY.findall(text):
        found.add(round(float(number.replace(",", ".")) * WORD_SCALE[word.lower()]))
    return found


def count_blanks(source: str) -> int:
    """Đếm chỗ chưa điền ở cả chữ hiện ra (thẻ đậm chen giữa) lẫn mã nguồn (dấu < > chưa đổi thành &lt; &gt; nên trình duyệt giấu mất)."""
    raw = html.unescape(re.sub(r"(?s)<!--.*?-->", " ", source))
    return max(" ".join(text.split()).casefold().count(BLANK) for text in (raw, visible_text(source)))


def _hidden_columns(sheet) -> set[int]:
    return {
        column
        for dimension in sheet.column_dimensions.values()
        if dimension.hidden
        for column in range(dimension.min or 0, (dimension.max or 0) + 1)
    }


def _require_calculated(path: Path, values) -> None:
    """File chưa qua Excel tính lại thì mọi ô công thức đều trống: không được coi là số không khớp."""
    formulas = openpyxl.load_workbook(path)
    cells = [(sheet.title, cell.coordinate) for sheet in formulas.worksheets for row in sheet.iter_rows() for cell in row if cell.data_type == "f"]
    if cells and all(values[title][address].value is None for title, address in cells):
        raise MailCheckError("File Excel chưa được tính lại; mở bằng Excel, lưu rồi kiểm lại (tinh_lai.ps1 -Luu).")


def workbook_amounts(path: Path) -> set[int]:
    """Số trong ô và số viết trong chữ mà người nhận nhìn thấy: bỏ sheet, dòng, cột ẩn. Lấy trị tuyệt đối vì giảm trừ ghi số âm."""
    book = openpyxl.load_workbook(path, data_only=True)
    _require_calculated(path, book)
    found: set[int] = set()
    for sheet in book.worksheets:
        if sheet.sheet_state != "visible":
            continue
        hidden_columns = _hidden_columns(sheet)
        for row in sheet.iter_rows():
            if sheet.row_dimensions[row[0].row].hidden:
                continue
            for cell in row:
                if cell.column in hidden_columns or cell.value is None or isinstance(cell.value, bool):
                    continue
                if isinstance(cell.value, (int, float)):
                    found.add(int(abs(cell.value) + 0.5))
                else:
                    found |= amounts(str(cell.value))
    return found


def derived_amounts(formulas: list[str], known: set[int]) -> set[int]:
    """Kiểm từng phép --tinh; mọi số hạng phải có trong file hoặc ở phép khai trước."""
    result: set[int] = set()
    for formula in formulas:
        clean = formula.replace(".", "").replace(" ", "")
        match = re.fullmatch(r"(\d+)=(\d+(?:[+-]\d+)+)", clean)
        if not match:
            raise MailCheckError(f"--tinh sai dạng: {formula!r}; cần A=B-C hoặc A=B+C")
        terms = [int(term) for term in re.findall(r"[+-]?\d+", match[2])]
        unknown = [abs(term) for term in terms if abs(term) not in known | result]
        if any(abs(term) < MIN_TERM for term in terms):
            raise MailCheckError(f"--tinh {formula!r}: số hạng phải từ {MIN_TERM} trở lên")
        if unknown:
            raise MailCheckError(f"--tinh {formula!r}: số hạng không có trong file: {unknown}")
        if sum(terms) != int(match[1]):
            raise MailCheckError(f"--tinh {formula!r}: vế phải ra {sum(terms)}")
        result.add(int(match[1]))
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--mail", required=True, type=Path)
    parser.add_argument("--file", required=True, type=Path)
    parser.add_argument("--tinh", action="append", default=[], metavar="A=B-C")
    parser.add_argument("--nhap", action="store_true", help="mail đang soạn: chỗ trống chỉ cảnh báo")
    args = parser.parse_args(argv)
    missing = [str(path) for path in (args.mail, args.file) if not path.is_file()]
    if missing:
        print("THIẾU TỆP:", ", ".join(missing))
        return 2
    try:
        source = args.mail.read_text(encoding="utf-8-sig")
        known = workbook_amounts(args.file)
        known |= derived_amounts(args.tinh, known)
    except UnicodeDecodeError:
        print("Mail phải lưu dạng UTF-8.")
        return 2
    except (BadZipFile, InvalidFileException, MailCheckError) as error:
        print("KHÔNG KIỂM ĐƯỢC:", error)
        return 2
    text = visible_text(source)
    in_mail = mail_amounts(text)
    if not in_mail:
        print("KẾT QUẢ: HỎNG. Không đọc được số tiền nào trong mail.")
        return 1
    wrong = sorted(in_mail - known)
    blanks = count_blanks(source)
    for value in wrong:
        print(f"SỐ KHÔNG KHỚP: {value:,}".replace(",", "."))
    if blanks:
        print(f"CÒN CHỖ TRỐNG: {blanks} chỗ ghi “{BLANK}”")
    failed = bool(wrong) or (blanks > 0 and not args.nhap)
    print(f"KẾT QUẢ: {'HỎNG' if failed else 'ĐẠT'} · {len(in_mail)} số trong mail, {len(wrong)} số không khớp")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
