# -*- coding: utf-8 -*-
"""Luật rút từ các lần chủ dự án sửa tay kết quả của AI (22/12/2026), mỗi luật có
tham số và một hàm kiểm thuần đo được trên file Excel đã dựng hoặc trên cây mã skill.

Phương pháp theo skill `revit-fix-journal-milp-loop`: một lần sửa tay → một luật có
tham số → một cổng nhị phân; thêm đúng một luật mỗi vòng; luật không có ca phá
được là luật chưa kiểm. Module này KHÔNG sửa file; chỉ đo và báo."""
from __future__ import annotations

import ast
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Literal, Mapping

import openpyxl
from openpyxl.workbook.workbook import Workbook
from openpyxl.worksheet.worksheet import Worksheet

from .bad_input import PROBES, build_plan
from .context import INPUT_KINDS
from .gate import has_input_fill, is_plain_number, registered_input_ranges
from .names import (
    DATA_SHEETS, SHEET_AREA, SHEET_AREA_DETAIL, SHEET_CONDITIONS, SHEET_INPUTS, SHEET_NOTICE, SHEET_PAYMENT, SHEET_ROADMAP, SHEET_SUMMARY,
    SHEET_UNIT_PRICE,
)
from .project import STATUS_ASSUMED
from .shape import ProjectShape, shape_of_workbook
from .sheets.area import AREA_MISMATCH_PREFIX, FIRST_ROW as AREA_FIRST_ROW
from .sheets.payment import LINE7_LABEL, SECTION_E_MARK, SECTION_E_ROWS
from .sheets.unit_price import PRICE_MISSING_TEXT, VAT_CODE, VAT_MAX_CODE, VAT_OUT_OF_RANGE_PREFIX, VAT_UNSET_TEXT

MAX_DETAILS = 20
Scope = Literal["excel", "code", "process"]


@dataclass(frozen=True)
class RuleResult:
    rule_id: str
    passed: bool | None  # None = luật không đo được bằng máy
    measured: str
    detail: tuple[str, ...] = ()

    @property
    def label(self) -> str:
        return "KHÔNG ĐO" if self.passed is None else ("XANH" if self.passed else "ĐỎ")


class CheckContext:
    """Đầu vào của mọi hàm kiểm: đường dẫn file báo giá và thư mục skill; workbook nạp một lần."""

    def __init__(self, workbook_path: str | Path | None, skill_dir: str | Path | None) -> None:
        self.workbook_path = Path(workbook_path) if workbook_path else None
        self.skill_dir = Path(skill_dir) if skill_dir else None
        self._wb: Workbook | None = None
        self._shape: ProjectShape | None = None

    @property
    def wb(self) -> Workbook:
        if self.workbook_path is None:
            raise FileNotFoundError("Luật kiểm trên Excel cần đường dẫn file báo giá")
        if self._wb is None:
            self._wb = openpyxl.load_workbook(self.workbook_path)
        return self._wb

    @property
    def shape(self) -> ProjectShape:
        """Số phương án, tên sheet báo giá và hệ cơ điện của file, đọc ngược từ chính file (không gõ cứng 3 phương án, 4 hệ)."""
        if self._shape is None:
            self._shape = shape_of_workbook(self.wb)
        return self._shape

    def sheet(self, name: str) -> Worksheet | None:
        return self.wb[name] if name in self.wb.sheetnames else None

    def require_skill_dir(self) -> Path:
        if self.skill_dir is None or not self.skill_dir.is_dir():
            raise FileNotFoundError(f"Luật kiểm trên mã cần thư mục skill: {self.skill_dir}")
        return self.skill_dir


@dataclass(frozen=True)
class Rule:
    rule_id: str
    statement: str
    source: str
    scope: Scope
    check: Callable[[CheckContext], RuleResult]
    params: Mapping[str, object] = field(default_factory=dict)
    gate: str = ""  # cổng kiểm, nói bằng lời ngắn


# ---------------------------------------------------------------- tiện ích
def _formulas(ws: Worksheet):
    for row in ws.iter_rows():
        for cell in row:
            v = cell.value
            if isinstance(v, str) and v.startswith("="):
                yield cell, v


def _texts(ws: Worksheet):
    for row in ws.iter_rows():
        for cell in row:
            if isinstance(cell.value, str):
                yield cell, cell.value


def _price_rows(ws: Worksheet) -> dict[str, int]:
    return {ws[f"A{r}"].value: r for r in range(5, ws.max_row + 1) if isinstance(ws[f"A{r}"].value, str)}


def _result(rule_id: str, ok: bool, measured: str, detail: list[str]) -> RuleResult:
    return RuleResult(rule_id, ok, measured, tuple(detail[:MAX_DETAILS]))


def _missing_sheet(rule_id: str, name: str) -> RuleResult:
    return RuleResult(rule_id, False, f"thiếu sheet {name}", (f"không có sheet {name}",))


def _normalize(formula: str) -> str:
    return formula.replace(" ", "").replace("$", "").upper()


# ---------------------------------------------------------------- S1 form mẫu chuẩn
FORM_HEADERS = ("STT", "PHẠM VI CÔNG VIỆC", "ĐỐI TƯỢNG MÔ HÌNH", "ĐƠN VỊ", "SỐ LƯỢNG", "ĐƠN GIÁ ( VNĐ)", "% Diện Tích", "TỔNG GIÁ (VNĐ)", "GHI CHÚ")
HEADER_ROW = 11
FIRST_ITEM_ROW = 13
CONTACT_CELLS = (("A6", "Người gửi"), ("E6", "Người nhận:"), ("A7", "Liên hệ"), ("E7", "Liên hệ:"), ("A8", "Email:"), ("E8", "Email:"))


def _is_section_code(value: object) -> bool:
    """Dòng mục của form: ô cột A là đúng một chữ cái in hoa (A, B, C…); số mục do dự án khai."""
    return isinstance(value, str) and len(value) == 1 and value.isalpha() and value.isupper()


def check_form_the_one(ctx: CheckContext) -> RuleResult:
    """9 tiêu đề cột đúng chữ, dòng mục cộng bằng SUBTOTAL, khối người gửi/người nhận, ô Ghi chú — ở mọi sheet Option (mỗi phương án một sheet)."""
    detail: list[str] = list(ctx.shape.problems())
    headers_ok = sections = sections_ok = contact_ok = notes_ok = 0
    for name in ctx.shape.quote_sheets:
        ws = ctx.sheet(name)
        if ws is None:
            detail.append(f"thiếu sheet {name}")
            continue
        for j, text in enumerate(FORM_HEADERS, 1):
            cell = ws.cell(row=HEADER_ROW, column=j)
            if cell.value == text:
                headers_ok += 1
            else:
                detail.append(f"{name}!{cell.coordinate} = {cell.value!r} (phải là {text!r})")
        for r in range(FIRST_ITEM_ROW, ws.max_row + 1):
            if _is_section_code(ws[f"A{r}"].value):
                sections += 1
                h = ws[f"H{r}"].value
                if isinstance(h, str) and h.startswith("=SUBTOTAL(9,"):
                    sections_ok += 1
                else:
                    detail.append(f"{name}!H{r} không phải SUBTOTAL: {h!r}")
        for ref, text in CONTACT_CELLS:
            if ws[ref].value == text:
                contact_ok += 1
            else:
                detail.append(f"{name}!{ref} = {ws[ref].value!r} (phải là {text!r})")
        if any(v == "Ghi chú: " for _c, v in _texts(ws)):
            notes_ok += 1
        else:
            detail.append(f"{name}: không có ô 'Ghi chú: '")
    n = len(ctx.shape.quote_sheets)
    ok = n > 0 and not ctx.shape.problems() and headers_ok == 9 * n and sections > 0 and sections_ok == sections and contact_ok == len(CONTACT_CELLS) * n and notes_ok == n
    measured = f"tiêu đề đúng {headers_ok}/{9 * n}; mục SUBTOTAL {sections_ok}/{sections}; khối người gửi/nhận {contact_ok}/{len(CONTACT_CELLS) * n}; ghi chú {notes_ok}/{n}"
    return _result("S1", ok, measured, detail)


# ---------------------------------------------------------------- S2 logo
LOGO_ANCHOR = "A1"
LOGO_FILE = Path("assets") / "logo-ngang.png"


def check_logo(ctx: CheckContext) -> RuleResult:
    """Mỗi sheet Option có một ảnh neo ở A1; tệp logo đi theo skill (assets/logo-ngang.png)."""
    detail: list[str] = []
    with_logo = 0
    for name in ctx.shape.quote_sheets:
        ws = ctx.sheet(name)
        if ws is None:
            detail.append(f"thiếu sheet {name}")
            continue
        anchored = [img for img in ws._images if img.anchor._from.col == 0 and img.anchor._from.row == 0]
        if anchored:
            with_logo += 1
        else:
            detail.append(f"{name}: không có ảnh neo ở {LOGO_ANCHOR} ({len(ws._images)} ảnh)")
    logo_file = (ctx.skill_dir / LOGO_FILE) if ctx.skill_dir else None
    file_ok = bool(logo_file and logo_file.is_file())
    if not file_ok:
        detail.append(f"thiếu tệp {logo_file}")
    n = len(ctx.shape.quote_sheets)
    return _result("S2", n > 0 and with_logo == n and file_ok, f"logo ở {LOGO_ANCHOR}: {with_logo}/{n} sheet; tệp {LOGO_FILE.as_posix()}: {'có' if file_ok else 'thiếu'}", detail)


# ---------------------------------------------------------------- S3 số sống
def check_live_numbers(ctx: CheckContext) -> RuleResult:
    """Ở sheet tính toán, mọi số ngoài cột A là công thức hoặc ô nhập nền xanh (cùng tiêu chí cổng G5)."""
    detail: list[str] = []
    for ws in ctx.wb.worksheets:
        if ws.title in DATA_SHEETS:
            continue
        for row in ws.iter_rows():
            for cell in row:
                if cell.column > 1 and is_plain_number(cell.value) and not has_input_fill(cell):
                    detail.append(f"{ws.title}!{cell.coordinate} = {cell.value}")
    return _result("S3", not detail, f"số gõ sẵn ngoài ô nhập: {len(detail)}", detail)


# ---------------------------------------------------------------- S4 đơn giá là ô nhập và được dùng
UNREADABLE_CODES = "không đọc được danh sách đơn giá bắt buộc từ sổ ô nhập O_NHAP (file dựng bằng bản mã cũ hay sổ bị xoá)"


def price_input_codes(shape: ProjectShape) -> tuple[str, ...]:
    """Mã đơn giá phải là ô nhập: các đơn giá bắt buộc (KT, KC, từng hệ cơ điện đọc từ sổ O_NHAP) và VAT."""
    return (*shape.required_codes, VAT_CODE)


def check_price_inputs(ctx: CheckContext) -> RuleResult:
    """KT, KC, từng hệ MEPF của dự án, VAT ở DON_GIA là ô nhập (số, nền xanh) và mỗi sheet Option có công thức trỏ về ô đó."""
    ws = ctx.sheet(SHEET_UNIT_PRICE)
    if ws is None:
        return _missing_sheet("S4", SHEET_UNIT_PRICE)
    if SHEET_INPUTS not in ctx.wb.sheetnames:
        return RuleResult("S4", None, f"KHÔNG ĐO: {UNREADABLE_CODES}")
    codes = price_input_codes(ctx.shape)
    rows = _price_rows(ws)
    detail: list[str] = []
    inputs_ok = refs_ok = 0
    quote_formulas = {name: [v for _c, v in _formulas(ctx.wb[name])] for name in ctx.shape.quote_sheets if name in ctx.wb.sheetnames}
    for code in codes:
        r = rows.get(code)
        if r is None:
            detail.append(f"{SHEET_UNIT_PRICE}: thiếu mã {code}")
            continue
        cell = ws[f"C{r}"]
        if is_plain_number(cell.value) and has_input_fill(cell):
            inputs_ok += 1
        else:
            detail.append(f"{SHEET_UNIT_PRICE}!C{r} ({code}) không phải ô nhập số: {cell.value!r}")
        ref = re.compile(rf"{SHEET_UNIT_PRICE}!\$C\${r}(?!\d)")
        for name, formulas in quote_formulas.items():
            if any(ref.search(f) for f in formulas):
                refs_ok += 1
            else:
                detail.append(f"{name}: không công thức nào trỏ về {SHEET_UNIT_PRICE}!$C${r} ({code})")
    n_codes = len(codes)
    n_refs = n_codes * len(quote_formulas)
    return _result("S4", inputs_ok == n_codes and refs_ok == n_refs and n_refs > 0, f"ô nhập {inputs_ok}/{n_codes}; tham chiếu từ sheet Option {refs_ok}/{n_refs}", detail)


# ---------------------------------------------------------------- S5 thanh toán kiểu QS
PAYMENT_LINE_COUNT = 10


def _payment_lines(ws: Worksheet) -> dict[int, int]:
    lines: dict[int, int] = {}
    for r in range(1, ws.max_row + 1):
        g = ws[f"G{r}"].value
        if isinstance(g, str):
            m = re.match(r"^(\d{1,2})\.\s", g)
            if m and 1 <= int(m.group(1)) <= PAYMENT_LINE_COUNT and int(m.group(1)) not in lines:
                lines[int(m.group(1))] = r
    return lines


def check_qs_payment(ctx: CheckContext) -> RuleResult:
    """10 dòng thanh toán; (8) = (3)+(5)−(6)−(7); (10) = (8)−(9); (3) chỉ cộng đợt Thanh toán đã đạt mốc (SUMPRODUCT có mốc)."""
    ws = ctx.sheet(SHEET_PAYMENT)
    if ws is None:
        return _missing_sheet("S5", SHEET_PAYMENT)
    lines = _payment_lines(ws)
    detail: list[str] = []
    if len(lines) != PAYMENT_LINE_COUNT:
        detail.append(f"tìm thấy {len(lines)}/{PAYMENT_LINE_COUNT} dòng thanh toán")
        return _result("S5", False, f"dòng thanh toán {len(lines)}/{PAYMENT_LINE_COUNT}", detail)
    f8 = _normalize(str(ws[f"N{lines[8]}"].value))
    f10 = _normalize(str(ws[f"N{lines[10]}"].value))
    k3 = str(ws[f"K{lines[3]}"].value or "")
    want8 = f"=N{lines[3]}+N{lines[5]}-N{lines[6]}-N{lines[7]}"
    want10 = f"=N{lines[8]}-N{lines[9]}"
    ok8, ok10 = f8 == want8, f10 == want10
    ok3 = "SUMPRODUCT" in k3.upper() and "Thanh toán" in k3 and ">=" in k3
    if not ok8:
        detail.append(f"N{lines[8]} = {ws[f'N{lines[8]}'].value!r} (phải là {want8})")
    if not ok10:
        detail.append(f"N{lines[10]} = {ws[f'N{lines[10]}'].value!r} (phải là {want10})")
    if not ok3:
        detail.append(f"K{lines[3]} không chặn theo mốc: {k3[:80]!r}")
    measured = f"10 dòng: có; (8)={'đúng' if ok8 else 'sai'}; (10)={'đúng' if ok10 else 'sai'}; (3) chặn theo mốc: {'có' if ok3 else 'không'}"
    return _result("S5", ok8 and ok10 and ok3, measured, detail)


# ---------------------------------------------------------------- S6 bảng chi tiết khu vực
# Cột cố định của bảng chi tiết; số cột "Căn tháp X" (một cột mỗi tháp) và nhãn "Cộng N hệ cơ điện (đ)" theo dự án nên khớp bằng mẫu.
AREA_DETAIL_HEADERS = ("Tầng", "Khối", "Nhóm mặt bằng cơ điện", "m² sàn", "Kiến trúc (đ)", "Kết cấu (đ)", "Cộng tầng (đ)")
TOWER_HEADER = re.compile(r"^Căn tháp \S+$")
SYSTEM_SUM_HEADER = re.compile(r"^Cộng \d+ hệ cơ điện \(đ\)$")
TOWER_GROUP_MARK = "HÀNH LANG ĐIỂN HÌNH"


def _area_blocks(area: Worksheet) -> list[str]:
    """Khối theo thứ tự xuất hiện ở cột C của các dòng tầng DIEN_TICH (dòng tầng có STT số ở cột A; dòng TỔNG CỘNG không có)."""
    out: list[str] = []
    for r in range(AREA_FIRST_ROW, area.max_row + 1):
        if not isinstance(area[f"A{r}"].value, int):
            break
        block = area[f"C{r}"].value
        if isinstance(block, str) and block and block not in out:
            out.append(block)
    return out


def check_area_detail(ctx: CheckContext) -> RuleResult:
    """Có bảng chi tiết theo tầng/khối/nhóm hành lang điển hình với số căn, m² sàn và tiền từng hệ; mọi khối của DIEN_TICH
    (tên do dự án đặt, không gõ cứng) đều có dòng ở bảng theo khối của CHI_TIET_KHU_VUC."""
    ws = ctx.sheet(SHEET_AREA_DETAIL)
    area = ctx.sheet(SHEET_AREA)
    if ws is None:
        return _missing_sheet("S6", SHEET_AREA_DETAIL)
    detail: list[str] = []
    headers = {c.value for c in ws[4] if isinstance(c.value, str)}
    found = [h for h in AREA_DETAIL_HEADERS if h in headers]
    towers = [h for h in headers if TOWER_HEADER.match(h)]
    system_sums = [h for h in headers if SYSTEM_SUM_HEADER.match(h)]
    for h in AREA_DETAIL_HEADERS:
        if h not in headers:
            detail.append(f"{SHEET_AREA_DETAIL} dòng 4 thiếu cột {h!r}")
    if not towers:
        detail.append(f"{SHEET_AREA_DETAIL} dòng 4 thiếu cột 'Căn tháp <tên>'")
    if not system_sums:
        detail.append(f"{SHEET_AREA_DETAIL} dòng 4 thiếu cột 'Cộng <số> hệ cơ điện (đ)'")
    n_found = len(found) + len(towers) + min(len(system_sums), 1)
    n_expected = len(AREA_DETAIL_HEADERS) + max(len(towers), 1) + 1
    groups = any(TOWER_GROUP_MARK in v for _c, v in _texts(ws))
    if not groups:
        detail.append(f"{SHEET_AREA_DETAIL}: không có bảng nhóm {TOWER_GROUP_MARK}")
    blocks = _area_blocks(area) if area is not None else []
    listed = {c.value for c in ws["B"]}
    missing = [b for b in blocks if b not in listed]
    blocks_ok = bool(blocks) and not missing
    if not blocks:
        detail.append(f"{SHEET_AREA}: không đọc được khối nào ở cột Khối")
    if missing:
        detail.append(f"{SHEET_AREA_DETAIL}: bảng theo khối thiếu khối {missing}")
    measured = f"cột {n_found}/{n_expected}; nhóm hành lang điển hình: {'có' if groups else 'không'}; khối {len(blocks) - len(missing)}/{len(blocks)}"
    return _result("S6", n_found == n_expected and groups and blocks_ok, measured, detail)


# ---------------------------------------------------------------- S7 core module
ALLOWED_TOP_LEVEL = (ast.Import, ast.ImportFrom, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Assign, ast.AnnAssign)
MAX_FUNCTION_LINES = 80
# Lời gọi được phép ở mức module của script CLI: nối đường dẫn core và đặt mã hoá stdout
ALLOWED_SCRIPT_CALLS = (("sys", "path", "insert"), ("sys", "stdout", "reconfigure"))


def project_marks(root: Path) -> tuple[str, ...]:
    """Mã các dự án có trong du_an/ (tên tệp viết hoa); core không được chứa chữ này ngoài docstring."""
    folder = root / "du_an"
    return tuple(sorted(p.stem.upper() for p in folder.glob("*.py"))) if folder.is_dir() else ()


def _is_docstring(node: ast.stmt) -> bool:
    return isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str)


def _dotted(node: ast.AST) -> tuple[str, ...]:
    if isinstance(node, ast.Attribute):
        return (*_dotted(node.value), node.attr)
    return (node.id,) if isinstance(node, ast.Name) else ()


def _is_main_guard(node: ast.stmt) -> bool:
    return isinstance(node, ast.If) and isinstance(node.test, ast.Compare) and _dotted(node.test.left) == ("__name__",)


def _is_allowed_script_call(node: ast.stmt) -> bool:
    return isinstance(node, ast.Expr) and isinstance(node.value, ast.Call) and _dotted(node.value.func) in ALLOWED_SCRIPT_CALLS


def _docstrings(tree: ast.AST) -> list[str]:
    out: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            doc = ast.get_docstring(node, clean=False)
            if doc:
                out.append(doc)
    return out


def _scan_module(path: Path, root: Path, marks: tuple[str, ...], detail: list[str], script: bool = False) -> None:
    """Một tệp .py: không mã chạy ở mức module (script được thêm `if __name__`, sys.path.insert, sys.stdout),
    hàm ≤ 80 dòng, không mã dự án ngoài docstring (chỉ áp cho core)."""
    source = path.read_text(encoding="utf-8")
    tree = ast.parse(source)
    rel = path.relative_to(root).as_posix()
    for node in tree.body:
        if isinstance(node, ALLOWED_TOP_LEVEL) or _is_docstring(node):
            continue
        if script and (_is_main_guard(node) or _is_allowed_script_call(node)):
            continue
        detail.append(f"{rel}:{node.lineno} mã chạy ở mức module ({type(node).__name__})")
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.end_lineno:
            n = node.end_lineno - node.lineno + 1
            if n > MAX_FUNCTION_LINES:
                detail.append(f"{rel}:{node.lineno} hàm {node.name} dài {n} dòng")
    if script:
        return
    stripped = source
    for doc in _docstrings(tree):
        stripped = stripped.replace(doc, "")
    for mark in marks:
        if mark in stripped:
            detail.append(f"{rel}: có mã dự án {mark} ngoài docstring")


def check_core_modules(ctx: CheckContext) -> RuleResult:
    """Core là gói module có hàm (không mã chạy từ trên xuống, hàm ≤ 80 dòng, không số liệu dự án); dữ liệu dự án ở du_an/; CLI mỏng."""
    root = ctx.require_skill_dir()
    detail: list[str] = []
    core = root / "core" / "lp_baogia"
    for required in (core / "builder.py", core / "project.py", core / "sheets"):
        if not required.exists():
            detail.append(f"thiếu {required.relative_to(root).as_posix()}")
    projects = sorted((root / "du_an").glob("*.py")) if (root / "du_an").is_dir() else []
    if not projects:
        detail.append("du_an/ không có tệp dự án nào")
    marks = project_marks(root)
    modules = sorted(core.rglob("*.py")) if core.is_dir() else []
    for path in modules:
        _scan_module(path, root, marks, detail)
    scripts = sorted((root / "scripts").glob("*.py")) if (root / "scripts").is_dir() else []
    for path in scripts:
        _scan_module(path, root, marks, detail, script=True)
    measured = f"module core {len(modules)}; script {len(scripts)}; dự án {len(projects)}; vi phạm {len(detail)}"
    return _result("S7", not detail, measured, detail)


# ---------------------------------------------------------------- S8 tài liệu
DOCS = (("README.md", ("G5", "lap_bao_gia.py")), (Path("references") / "GUIDELINE.md", ("THANH_TOAN", STATUS_ASSUMED)))
MIN_DOC_LINES = 30


def check_docs(ctx: CheckContext) -> RuleResult:
    """README.md và references/GUIDELINE.md có mặt, đủ dài và nhắc các mục bắt buộc."""
    root = ctx.require_skill_dir()
    detail: list[str] = []
    ok_count = 0
    for rel, marks in DOCS:
        path = root / rel
        if not path.is_file():
            detail.append(f"thiếu {Path(rel).as_posix()}")
            continue
        text = path.read_text(encoding="utf-8")
        lines = len(text.splitlines())
        missing = [m for m in marks if m not in text]
        if lines >= MIN_DOC_LINES and not missing:
            ok_count += 1
        else:
            detail.append(f"{Path(rel).as_posix()}: {lines} dòng, thiếu {missing}")
    return _result("S8", ok_count == len(DOCS), f"tài liệu đạt {ok_count}/{len(DOCS)}", detail)


# ---------------------------------------------------------------- S9 quy trình (không đo trên file)
def check_no_rerun(ctx: CheckContext) -> RuleResult:
    return RuleResult("S9", None, "luật quy trình: không đo được trên file; xem TIEN_DO.md / sổ việc của phiên",
                      ("Cách tuân thủ: ghi dấu vân đầu vào từng bước; đầu vào không đổi thì không chạy lại cổng (T18b).",))


# ---------------------------------------------------------------- S10 nhãn nguồn đơn giá
INFERRED_STATUS = "Suy từ hợp đồng cũ"
CONFIRMED_STATUS = "Anh đã nêu"
# Nhãn được phép của đơn giá từng hệ: suy từ nguồn khác, giả định hoặc chờ chốt. Nhãn "đã chốt/đã nêu" là nhãn bị cấm.
ESTIMATE_STATUSES = (INFERRED_STATUS, STATUS_ASSUMED, "Chờ chốt")


def check_price_source_labels(ctx: CheckContext) -> RuleResult:
    """Đơn giá từng hệ cơ điện suy từ nguồn khác phải mang nhãn suy diễn / giả định / chờ chốt, không được ghi là số chủ dự án đã nêu.
    Dự án không có hệ cơ điện nào thì luật không có đối tượng để đo: KHÔNG ĐO."""
    ws = ctx.sheet(SHEET_UNIT_PRICE)
    if ws is None:
        return _missing_sheet("S10", SHEET_UNIT_PRICE)
    codes = ctx.shape.system_codes
    if not codes:
        return RuleResult("S10", None, "KHÔNG ĐO: file không có hệ cơ điện nào ở sổ ô nhập O_NHAP, luật không có đối tượng",
                          ("Luật chỉ có nghĩa khi dự án khai ít nhất một hệ cơ điện (đơn giá bắt buộc ngoài KT, KC).",))
    rows = _price_rows(ws)
    detail: list[str] = []
    ok_count = 0
    for code in codes:
        r = rows.get(code)
        status = ws[f"F{r}"].value if r else None
        if status in ESTIMATE_STATUSES:
            ok_count += 1
        else:
            detail.append(f"{SHEET_UNIT_PRICE}!F{r} ({code}) = {status!r} (phải là một trong {list(ESTIMATE_STATUSES)})")
    return _result("S10", ok_count == len(codes), f"nhãn đúng {ok_count}/{len(codes)}", detail)


# ---------------------------------------------------------------- S11 một danh sách loại trừ
EXCLUSION_SIGNATURE = "cốt thép, bu lông, chi tiết gắn ốp; chi tiết nhôm kính"


def check_single_exclusion_list(ctx: CheckContext) -> RuleResult:
    """Danh sách loại trừ đầy đủ chỉ nằm ở DIEU_KIEN; sheet khác dẫn tới, không chép lại."""
    sig = EXCLUSION_SIGNATURE.lower()
    where = sorted({ws.title for ws in ctx.wb.worksheets for _c, v in _texts(ws) if sig in v.lower()})
    detail = [f"danh sách loại trừ xuất hiện ở {name}" for name in where if name != SHEET_CONDITIONS]
    if SHEET_CONDITIONS not in where:
        detail.append(f"{SHEET_CONDITIONS} không có danh sách loại trừ")
    return _result("S11", where == [SHEET_CONDITIONS], f"sheet chứa danh sách loại trừ: {len(where)} ({', '.join(where) or 'không'})", detail)


# ---------------------------------------------------------------- S12 nhãn GIẢ ĐỊNH / chưa đo
UNMEASURED_MARKS = ("GIẢ ĐỊNH", "CHƯA ĐO", "chưa đo")
UNMEASURED_STATUSES = (STATUS_ASSUMED, "Chờ chốt")


def check_assumption_labels(ctx: CheckContext) -> RuleResult:
    """Dòng DON_GIA mà nguồn nói GIẢ ĐỊNH / chưa đo thì trạng thái phải là GIẢ ĐỊNH (hoặc Chờ chốt), không được là số đã chốt."""
    ws = ctx.sheet(SHEET_UNIT_PRICE)
    if ws is None:
        return _missing_sheet("S12", SHEET_UNIT_PRICE)
    detail: list[str] = []
    checked = 0
    for code, r in _price_rows(ws).items():
        source = str(ws[f"E{r}"].value or "")
        status = ws[f"F{r}"].value
        if any(mark in source for mark in UNMEASURED_MARKS):
            checked += 1
            if status not in UNMEASURED_STATUSES:
                detail.append(f"{SHEET_UNIT_PRICE}!F{r} ({code}) = {status!r} nhưng nguồn nói chưa đo/giả định")
    return _result("S12", not detail, f"dòng có nguồn chưa đo: {checked}; sai nhãn: {len(detail)}", detail)


# ---------------------------------------------------------------- S13 không còn chỗ chờ điền
PLACEHOLDER = re.compile(r"\[[^\]\n]{0,40}\]")


def check_no_placeholders(ctx: CheckContext) -> RuleResult:
    """Không ô chữ nào còn ngoặc vuông chờ điền kiểu [ ], [số lần], [thuế suất]."""
    detail = [f"{ws.title}!{c.coordinate}: {PLACEHOLDER.search(v).group(0)}" for ws in ctx.wb.worksheets for c, v in _texts(ws) if PLACEHOLDER.search(v)]
    return _result("S13", not detail, f"ô còn ngoặc vuông: {len(detail)}", detail)


# ---------------------------------------------------------------- S14 ngày lễ trong lộ trình
WORKDAY_CALL = re.compile(r"WORKDAY\(((?:[^()]|\([^()]*\))*)\)")


def _top_level_args(args: str) -> int:
    depth = 0
    count = 1
    for ch in args:
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        elif ch == "," and depth == 0:
            count += 1
    return count


def check_holiday_workday(ctx: CheckContext) -> RuleResult:
    """Mọi WORKDAY trong LO_TRINH có tham số thứ ba (vùng ngày nghỉ lễ)."""
    ws = ctx.sheet(SHEET_ROADMAP)
    if ws is None:
        return _missing_sheet("S14", SHEET_ROADMAP)
    total = ok = 0
    detail: list[str] = []
    for cell, formula in _formulas(ws):
        for m in WORKDAY_CALL.finditer(formula):
            total += 1
            if _top_level_args(m.group(1)) >= 3:
                ok += 1
            else:
                detail.append(f"{SHEET_ROADMAP}!{cell.coordinate}: WORKDAY({m.group(1)[:50]}) thiếu vùng ngày lễ")
    return _result("S14", total > 0 and ok == total, f"WORKDAY có vùng ngày lễ: {ok}/{total}", detail)


# ---------------------------------------------------------------- S15 phát sinh và mục E (đúng form Bill)
VO_MARK = "CÔNG TÁC PHÁT SINH"
SECTION_E_LABELS = tuple(label for label, _sign in SECTION_E_ROWS)


def _section_e_rows(ws: Worksheet) -> list[int]:
    """Các dòng con của mục E: 6 dòng ngay dưới dòng tiêu đề bắt đầu bằng SECTION_E_MARK."""
    head = next((r for r in range(1, ws.max_row + 1) if isinstance(ws[f"G{r}"].value, str) and ws[f"G{r}"].value.startswith(SECTION_E_MARK)), None)
    return [] if head is None else [head + 1 + k for k in range(len(SECTION_E_ROWS))]


def check_vo_and_section_e(ctx: CheckContext) -> RuleResult:
    """THANH_TOAN có mục phát sinh (VO) và mục E 6 dòng của Bill trong thân bảng (nhãn nguyên văn, Thành tiền là ô nhập,
    Giá trị thực hiện = ±Thành tiền); dòng (7) là MỘT ô nhập (nền ô nhập, không công thức) với nhãn nguyên văn Bill.
    Trước T25 luật này đòi bảng khấu trừ riêng làm nguồn công thức của (7) — giám khảo vòng 9 đối chiếu Bill gốc thấy sai form nên sửa luật."""
    ws = ctx.sheet(SHEET_PAYMENT)
    if ws is None:
        return _missing_sheet("S15", SHEET_PAYMENT)
    detail: list[str] = []
    has_vo = any(v.startswith(VO_MARK) for _c, v in _texts(ws))
    if not has_vo:
        detail.append(f"không có mục {VO_MARK}")
    e_rows = _section_e_rows(ws)
    if not e_rows:
        detail.append(f"không có mục E '{SECTION_E_MARK}' trong thân bảng")
    for r, (label, sign) in zip(e_rows, SECTION_E_ROWS):
        n = str(ws[f"N{r}"].value or "")
        want_n = f"=-L{r}" if sign < 0 else f"=L{r}"
        if ws[f"G{r}"].value != label or not has_input_fill(ws[f"L{r}"]) or _normalize(n) != want_n:
            detail.append(f"{SHEET_PAYMENT} dòng {r}: nhãn {ws[f'G{r}'].value!r} (phải {label!r}), L nền ô nhập: {has_input_fill(ws[f'L{r}'])}, N = {n!r} (phải {want_n})")
    lines = _payment_lines(ws)
    row7 = lines.get(7)
    g7 = str(ws[f"G{row7}"].value) if row7 else ""
    n7 = ws[f"N{row7}"].value if row7 else None
    line7_ok = row7 is not None and LINE7_LABEL in g7 and has_input_fill(ws[f"N{row7}"]) and not (isinstance(n7, str) and n7.startswith("="))
    if not line7_ok:
        detail.append(f"dòng (7) phải là một ô nhập nhãn {LINE7_LABEL!r}: G = {g7[:60]!r}, N = {n7!r}")
    e_ok = bool(e_rows) and not any(d.startswith(f"{SHEET_PAYMENT} dòng") for d in detail)
    measured = f"mục VO: {'có' if has_vo else 'không'}; mục E 6 dòng đúng nhãn/dấu: {'có' if e_ok else 'không'}; (7) là ô nhập: {'có' if line7_ok else 'không'}"
    return _result("S15", not detail, measured, detail)


# ---------------------------------------------------------------- S16 VAT một quy ước
def check_vat_ratio(ctx: CheckContext) -> RuleResult:
    """VAT ở DON_GIA là tỷ lệ (≤ 1) định dạng %, và không công thức nào chia VAT cho 100."""
    ws = ctx.sheet(SHEET_UNIT_PRICE)
    if ws is None:
        return _missing_sheet("S16", SHEET_UNIT_PRICE)
    r = _price_rows(ws).get("VAT")
    if r is None:
        return _result("S16", False, "thiếu mã VAT", [f"{SHEET_UNIT_PRICE}: không có dòng VAT"])
    cell = ws[f"C{r}"]
    ratio_ok = is_plain_number(cell.value) and 0 <= float(cell.value) <= 1 and "%" in cell.number_format
    ref = re.compile(rf"{SHEET_UNIT_PRICE}!\$C\${r}(?!\d)\s*/\s*100")
    divided = [f"{w.title}!{c.coordinate}" for w in ctx.wb.worksheets for c, f in _formulas(w) if ref.search(f)]
    detail = []
    if not ratio_ok:
        detail.append(f"{SHEET_UNIT_PRICE}!C{r} = {cell.value!r} định dạng {cell.number_format!r} (phải là tỷ lệ ≤ 1, định dạng %)")
    detail += [f"{a}: chia VAT cho 100" for a in divided]
    return _result("S16", ratio_ok and not divided, f"VAT tỷ lệ định dạng %: {'đúng' if ratio_ok else 'sai'}; công thức chia 100: {len(divided)}", detail)


# ---------------------------------------------------------------- S17 Kiểm 5: đã thanh toán không vượt
OVERPAID_MARK = "ĐÃ THANH TOÁN VƯỢT"
CHECK5_LABEL = "Kiểm 5"


def check_overpaid_guard(ctx: CheckContext) -> RuleResult:
    """THANH_TOAN có dòng Kiểm 5 so (9) với (8); công thức báo chuỗi làm cổng G3 đỏ khi vượt."""
    ws = ctx.sheet(SHEET_PAYMENT)
    if ws is None:
        return _missing_sheet("S17", SHEET_PAYMENT)
    lines = _payment_lines(ws)
    row = next((r for r in range(1, ws.max_row + 1) if isinstance(ws[f"G{r}"].value, str) and ws[f"G{r}"].value.startswith(CHECK5_LABEL)), None)
    if row is None or 8 not in lines or 9 not in lines:
        return _result("S17", False, "không có dòng Kiểm 5 hoặc thiếu dòng (8)/(9)", [f"{SHEET_PAYMENT}: không thấy '{CHECK5_LABEL}'"])
    f = str(ws[f"N{row}"].value or "")
    ok = f.startswith("=") and OVERPAID_MARK in f and f"N{lines[9]}" in f and f"N{lines[8]}" in f
    detail = [] if ok else [f"{SHEET_PAYMENT}!N{row} = {f[:90]!r} (phải so N{lines[9]} với N{lines[8]} và báo '{OVERPAID_MARK}')"]
    return _result("S17", ok, f"Kiểm 5 ở dòng {row}: {'đúng' if ok else 'sai'}", detail)


# ---------------------------------------------------------------- S18 ô kiểm không gõ số cứng
CELL_REF = re.compile(r"(?:'[^']+'!|[A-Za-z_][A-Za-z0-9_]*!)?\$?[A-Z]{1,3}\$?\d+")
NUMBER = re.compile(r"\d+(?:\.\d+)?")
ALLOWED_LITERALS = ("0", "1")  # ROUND(…, 0); biên 0 và 1 (= 100 %) của tỷ lệ


def check_no_hardcoded_check_number(ctx: CheckContext) -> RuleResult:
    """Dòng Kiểm của DON_GIA chỉ trỏ ô (số chốt là tham số), không gõ số cứng trong công thức."""
    ws = ctx.sheet(SHEET_UNIT_PRICE)
    if ws is None:
        return _missing_sheet("S18", SHEET_UNIT_PRICE)
    detail: list[str] = []
    checked = 0
    for r in range(1, ws.max_row + 1):
        label = ws[f"B{r}"].value
        if not (isinstance(label, str) and label.startswith("Kiểm")):
            continue
        checked += 1
        formula = str(ws[f"C{r}"].value or "")
        literals = [n for n in NUMBER.findall(CELL_REF.sub("", formula)) if n not in ALLOWED_LITERALS]
        if not formula.startswith("=") or literals:
            detail.append(f"{SHEET_UNIT_PRICE}!C{r} = {formula!r}: số gõ cứng {literals}")
    return _result("S18", checked > 0 and not detail, f"dòng Kiểm: {checked}; có số gõ cứng: {len(detail)}", detail)


# ---------------------------------------------------------------- S19 tờ thông báo mang cảnh báo của ô Kiểm
NOTICE_REMARK_CELL = "A24"
NOTICE_LINE10_LABEL_CELL = "B23"
NOTICE_NEGATIVE_MARK = "số âm"


def _unit_price_check_row(ws: Worksheet, label_prefix: str) -> int | None:
    """Dòng Kiểm ra chữ của DON_GIA theo đầu nhãn ở cột B (ví dụ 'Kiểm thuế suất')."""
    return next((r for r in range(1, ws.max_row + 1) if isinstance(ws[f"B{r}"].value, str) and ws[f"B{r}"].value.startswith(label_prefix)), None)


def check_notice_carries_warnings(ctx: CheckContext) -> RuleResult:
    """THONG_BAO_TT: ô Ghi chú là công thức nối chữ của các ô Kiểm ở THANH_TOAN và ô Kiểm thuế suất ở DON_GIA
    (T25: thuế 0 % 'Chờ chốt' cũng phải hiện trên tờ gửi đi); nhãn dòng 10 báo khi số âm."""
    ws = ctx.sheet(SHEET_NOTICE)
    pay = ctx.sheet(SHEET_PAYMENT)
    prices = ctx.sheet(SHEET_UNIT_PRICE)
    if ws is None or pay is None or prices is None:
        return _missing_sheet("S19", SHEET_NOTICE if ws is None else (SHEET_PAYMENT if pay is None else SHEET_UNIT_PRICE))
    check_rows = [r for r in range(1, pay.max_row + 1) if isinstance(pay[f"G{r}"].value, str) and pay[f"G{r}"].value.startswith("Kiểm ")]
    remark = str(ws[NOTICE_REMARK_CELL].value or "")
    label10 = str(ws[NOTICE_LINE10_LABEL_CELL].value or "")
    linked = [r for r in check_rows if f"{SHEET_PAYMENT}!$N${r}" in remark]
    vat_row = _unit_price_check_row(prices, CHECK_VAT_LABEL_PREFIX)
    vat_linked = vat_row is not None and f"{SHEET_UNIT_PRICE}!$C${vat_row}" in remark
    remark_ok = remark.startswith("=") and len(linked) >= 4 and vat_linked
    label_ok = label10.startswith("=") and NOTICE_NEGATIVE_MARK in label10
    detail = []
    if not remark_ok:
        detail.append(f"{SHEET_NOTICE}!{NOTICE_REMARK_CELL} = {remark[:80]!r}: phải là công thức nối ≥ 4 ô Kiểm của {SHEET_PAYMENT} (đang {len(linked)}) "
                      f"và ô Kiểm thuế suất {SHEET_UNIT_PRICE}!C{vat_row} (nối: {vat_linked})")
    if not label_ok:
        detail.append(f"{SHEET_NOTICE}!{NOTICE_LINE10_LABEL_CELL} = {label10[:80]!r}: nhãn dòng 10 phải có cảnh báo '{NOTICE_NEGATIVE_MARK}'")
    return _result("S19", remark_ok and label_ok,
                   f"ô Ghi chú nối {len(linked)}/{len(check_rows)} ô Kiểm + Kiểm thuế suất: {'có' if vat_linked else 'không'}; nhãn dòng 10 có cảnh báo số âm: {'có' if label_ok else 'không'}", detail)


# ---------------------------------------------------------------- S20 thuế suất sai phải có người báo
CHECK_VAT_LABEL_PREFIX = "Kiểm thuế suất"
CHECK_PRICES_LABEL_PREFIX = "Kiểm đơn giá"


def _validation_for(ws: Worksheet, coordinate: str):
    for dv in ws.data_validations.dataValidation:
        if coordinate in str(dv.sqref).split():
            return dv
    return None


def check_vat_rate_guard(ctx: CheckContext) -> RuleResult:
    """DON_GIA có kiểm tra nhập VAT 0…VAT_MAX và dòng Kiểm thuế suất (LỆCH ngoài khoảng; 'Chờ chốt' khi 0 %);
    chữ của ô Kiểm được chiếu sang ghi chú dòng THUẾ GTGT của 3 sheet Option và TONG_HOP (THONG_BAO_TT: luật S19)."""
    ws = ctx.sheet(SHEET_UNIT_PRICE)
    if ws is None:
        return _missing_sheet("S20", SHEET_UNIT_PRICE)
    rows = _price_rows(ws)
    detail: list[str] = []
    vat_r, max_r = rows.get(VAT_CODE), rows.get(VAT_MAX_CODE)
    if vat_r is None or max_r is None:
        return _result("S20", False, "thiếu dòng VAT hoặc VAT_MAX", [f"{SHEET_UNIT_PRICE}: VAT dòng {vat_r}, VAT_MAX dòng {max_r}"])
    check_r = _unit_price_check_row(ws, CHECK_VAT_LABEL_PREFIX)
    formula = str(ws[f"C{check_r}"].value or "") if check_r else ""
    vat_ref, max_ref = f"{SHEET_UNIT_PRICE}!$C${vat_r}", f"{SHEET_UNIT_PRICE}!$C${max_r}"
    formula_ok = formula.startswith("=") and VAT_OUT_OF_RANGE_PREFIX in formula and VAT_UNSET_TEXT in formula and vat_ref in formula and max_ref in formula
    if not formula_ok:
        detail.append(f"{SHEET_UNIT_PRICE}!C{check_r} = {formula[:90]!r}: phải so {vat_ref} với 0 và {max_ref}, báo '{VAT_OUT_OF_RANGE_PREFIX}…' và '{VAT_UNSET_TEXT}'")
    dv = _validation_for(ws, f"C{vat_r}")
    # Excel lưu lại bỏ thuộc tính operator khi là "between" (mặc định của XML) → openpyxl đọc None
    dv_ok = (dv is not None and dv.type == "decimal" and dv.operator in (None, "between") and str(dv.formula1) == "0"
             and str(dv.formula2).replace("$", "") == f"C{max_r}")
    if not dv_ok:
        detail.append(f"{SHEET_UNIT_PRICE}!C{vat_r}: kiểm tra nhập phải là decimal between 0 và $C${max_r} (đang {None if dv is None else (dv.type, dv.operator, dv.formula1, dv.formula2)})")
    check_ref = f"{SHEET_UNIT_PRICE}!$C${check_r}" if check_r else "<không có>"
    mirrored = 0
    mirror_sheets = (*ctx.shape.quote_sheets, SHEET_SUMMARY)
    for name in mirror_sheets:
        sheet = ctx.sheet(name)
        hit = sheet is not None and any(check_ref in f for _c, f in _formulas(sheet))
        mirrored += hit
        if not hit:
            detail.append(f"{name}: không ô nào chiếu chữ của {check_ref}")
    measured = f"Kiểm thuế suất dòng {check_r}: {'đúng' if formula_ok else 'sai'}; kiểm tra nhập VAT 0…VAT_MAX: {'có' if dv_ok else 'không'}; chiếu sang Option/TONG_HOP: {mirrored}/{len(mirror_sheets)}"
    return _result("S20", not detail, measured, detail)


# ---------------------------------------------------------------- S21 đơn giá bắt buộc trống/0/âm phải có người báo
def check_required_price_guard(ctx: CheckContext) -> RuleResult:
    """DON_GIA có dòng Kiểm đơn giá: đơn giá bắt buộc trống (ISNUMBER) hoặc ≤ 0, hay tham số nào âm → LỆCH; TONG_HOP hiện dòng kiểm đó."""
    ws = ctx.sheet(SHEET_UNIT_PRICE)
    if ws is None:
        return _missing_sheet("S21", SHEET_UNIT_PRICE)
    if SHEET_INPUTS not in ctx.wb.sheetnames:
        return RuleResult("S21", None, f"KHÔNG ĐO: {UNREADABLE_CODES}")
    required = ctx.shape.required_codes
    rows = _price_rows(ws)
    detail: list[str] = []
    missing = [c for c in required if c not in rows]
    if missing:
        return _result("S21", False, f"thiếu mã {missing}", [f"{SHEET_UNIT_PRICE}: không có dòng {missing}"])
    req = [rows[c] for c in required]
    required_range = f"C{min(req)}:C{max(req)}"
    check_r = _unit_price_check_row(ws, CHECK_PRICES_LABEL_PREFIX)
    formula = str(ws[f"C{check_r}"].value or "") if check_r else ""
    formula_ok = (formula.startswith("=") and PRICE_MISSING_TEXT in formula and "ISNUMBER" in formula and "<=0" in formula.replace(" ", "")
                  and required_range in formula and f"C{min(rows.values())}:C{max(rows.values())}" in formula)
    if not formula_ok:
        detail.append(f"{SHEET_UNIT_PRICE}!C{check_r} = {formula[:100]!r}: phải kiểm ISNUMBER và ≤ 0 trên {required_range}, âm trên cả bảng, báo '{PRICE_MISSING_TEXT}'")
    check_ref = f"{SHEET_UNIT_PRICE}!$C${check_r}" if check_r else "<không có>"
    summary = ctx.sheet(SHEET_SUMMARY)
    shown = summary is not None and any(check_ref in f for _c, f in _formulas(summary))
    if not shown:
        detail.append(f"{SHEET_SUMMARY}: không có dòng chiếu {check_ref}")
    return _result("S21", not detail, f"Kiểm đơn giá dòng {check_r}: {'đúng' if formula_ok else 'sai'}; TONG_HOP hiện: {'có' if shown else 'không'}", detail)


# ---------------------------------------------------------------- S22 mọi ô nhập có loại và có ô Kiểm bắt giá trị sai
INPUT_CHECK_ROW_PREFIX = "KIỂM ĐẦU VÀO"


def check_every_input_guarded(ctx: CheckContext) -> RuleResult:
    """Phần tĩnh của cổng thử sai: mọi ô nền ô nhập có trong sổ O_NHAP với loại biết trước; DIEN_TICH có Kiểm diện tích;
    TONG_HOP có dòng KIỂM ĐẦU VÀO trỏ tới MỌI ô Kiểm đã khai. Phần động (đặt giá trị sai thật): scripts/kiem_nhap_sai.py."""
    book, summary, area = ctx.sheet(SHEET_INPUTS), ctx.sheet(SHEET_SUMMARY), ctx.sheet(SHEET_AREA)
    if book is None or summary is None or area is None:
        return _missing_sheet("S22", SHEET_INPUTS if book is None else (SHEET_SUMMARY if summary is None else SHEET_AREA))
    ranges = registered_input_ranges(ctx.wb)
    loose = [f"{ws.title}!{c.coordinate}: ô nhập chưa khai loại" for ws in ctx.wb.worksheets for row in ws.iter_rows() for c in row
             if has_input_fill(c) and not any(a <= c.column <= x and b <= c.row <= y for a, b, x, y in ranges.get(ws.title, []))]
    kinds = {k for (k,) in book.iter_rows(min_row=5, min_col=3, max_col=3, values_only=True) if k}
    detail = loose + [f"{SHEET_INPUTS}: loại lạ {k!r}" for k in sorted(kinds - set(INPUT_KINDS))]
    if not any(AREA_MISMATCH_PREFIX in f for _c, f in _formulas(area)):
        detail.append(f"{SHEET_AREA}: thiếu ô Kiểm diện tích")
    checks = [(s, c) for s, c in book.iter_rows(min_row=5, min_col=6, max_col=7, values_only=True) if s and c]
    row = next((r for r in range(1, summary.max_row + 1) if str(summary[f"B{r}"].value or "").startswith(INPUT_CHECK_ROW_PREFIX)), None)
    formula = str(summary[f"C{row}"].value or "").replace("$", "").replace("'", "") if row else ""
    missing = [f"{SHEET_SUMMARY}: dòng {INPUT_CHECK_ROW_PREFIX} không trỏ {s}!{c}" for s, c in checks if not re.search(rf"\b{re.escape(s.split()[-1])}!{c}\b", formula)]
    detail += missing
    n_probes = len(build_plan(ctx.workbook_path).probes) if not detail else 0
    return _result("S22", not detail, f"ô nhập chưa khai loại: {len(loose)}; ô Kiểm đầu vào gom về TONG_HOP: {len(checks) - len(missing)}/{len(checks)}; "
                   f"phép thử sai của kiem_nhap_sai.py: {n_probes}", detail)


# ---------------------------------------------------------------- bảng luật
SOURCE_DATE = "anh Long 22/12/2026"
RULES: tuple[Rule, ...] = (
    Rule("S1", "Sheet báo giá đúng form mẫu chuẩn: 9 cột đúng chữ, dòng mục cộng bằng SUBTOTAL, khối người gửi/người nhận, ô Ghi chú.",
         f"{SOURCE_DATE}: “làm theo form này 100 % … báo giá, thanh toán, phạm vi công việc”", "excel", check_form_the_one,
         {"headers": FORM_HEADERS, "header_row": HEADER_ROW, "sheets": "các sheet nằm giữa HUONG_DAN và PHAM_VI (một sheet mỗi phương án)", "contact_cells": CONTACT_CELLS},
         "9 tiêu đề dòng 11 đúng chữ ở mọi sheet báo giá; mọi dòng mục (một chữ cái in hoa ở cột A) có H = SUBTOTAL(9,…); 6 nhãn người gửi/nhận; ô 'Ghi chú: '; số sheet báo giá khớp số sheet diễn giải"),
    Rule("S2", "Logo thương hiệu ở góc trái trên mỗi sheet báo giá; ảnh logo đi theo skill.",
         f"{SOURCE_DATE}: “thêm logo thương hiệu bên góc trái … ảnh logo phải đi theo skill”", "excel", check_logo,
         {"anchor": LOGO_ANCHOR, "logo_file": LOGO_FILE.as_posix()}, "ảnh neo A1 ở mọi sheet Option; assets/logo-ngang.png tồn tại"),
    Rule("S3", "Mọi con số ở sheet tính toán là công thức sống hoặc ô nhập nền xanh.",
         f"{SOURCE_DATE} (T05): “mọi con số là công thức sống”", "excel", check_live_numbers,
         {"input_fill": "DCEBFF", "exempt_sheets": tuple(sorted(DATA_SHEETS))}, "số gõ sẵn ngoài cột A không nền ô nhập = 0 (tiêu chí cổng G5)"),
    Rule("S4", "Đơn giá KT, KC, từng hệ MEPF và VAT là ô nhập; đổi thì mọi tổng đổi theo.",
         f"{SOURCE_DATE}: “đã có chỗ nhập giá đối với kiến trúc, kết cấu /m², và cả MEPF /m² chưa thì các số đổi theo … VAT cũng phải nhập và vào công thức”",
         "excel", check_price_inputs, {"codes": "KT, KC, từng hệ cơ điện đọc từ sổ O_NHAP (đơn giá bắt buộc dương), VAT"},
         "mọi ô C của các mã đó ở DON_GIA là số có nền ô nhập; mỗi sheet Option có công thức trỏ về từng ô; không đọc được sổ O_NHAP thì KHÔNG ĐO"),
    Rule("S5", "Thanh toán theo đợt kiểu QS: 10 dòng, (8) = (3)+(5)−(6)−(7), (10) = (8)−(9); đợt chưa đạt mốc không được ra tiền.",
         f"{SOURCE_DATE}: “logic thanh toán theo đợt như QS trong form Excel” + giám khảo vòng 6 (kỳ chưa đạt mốc vẫn ra tiền)", "excel", check_qs_payment,
         {"lines": PAYMENT_LINE_COUNT, "line8": "N3+N5-N6-N7", "line10": "N8-N9", "line3": "SUMPRODUCT có điều kiện mốc"},
         "10 nhãn '1.'…'10.' ở cột G; công thức N(8), N(10) đúng chữ; K(3) là SUMPRODUCT có 'Thanh toán' và '>='"),
    Rule("S6", "Có bảng chi tiết khu vực: từng khối (hầm, đế, tháp, mái… theo tên dự án), nhóm hành lang điển hình, số căn, m² sàn, tiền từng hệ.",
         f"{SOURCE_DATE} (ghi chú phiên chính: bảng chi tiết khu vực theo tầng, nhóm mặt bằng điển hình)", "excel", check_area_detail,
         {"headers": AREA_DETAIL_HEADERS, "tower_header": TOWER_HEADER.pattern, "system_sum_header": SYSTEM_SUM_HEADER.pattern, "blocks": "khối đọc từ cột Khối của DIEN_TICH"},
         "tiêu đề cột cố định + một cột 'Căn tháp <tên>' mỗi tháp + 'Cộng <số> hệ cơ điện (đ)'; bảng 'HÀNH LANG ĐIỂN HÌNH'; mọi khối của DIEN_TICH có dòng ở bảng theo khối của CHI_TIET_KHU_VUC"),
    Rule("S7", "Mã skill là core module có hàm (core/ và scripts/), số liệu dự án tách riêng ở du_an/.",
         f"{SOURCE_DATE}: “kiểm tra toàn bộ phải có core code module function”", "code", check_core_modules,
         {"max_function_lines": MAX_FUNCTION_LINES, "allowed_script_calls": ALLOWED_SCRIPT_CALLS, "project_marks": "tên tệp trong du_an/ viết hoa"},
         "AST trên core/ và scripts/: không mã chạy ở mức module ngoài import/định nghĩa/hằng (script được thêm if __name__, sys.path.insert, sys.stdout); "
         "hàm ≤ 80 dòng; core không chứa mã dự án (du_an/*) ngoài docstring; du_an/*.py có"),
    Rule("S8", "Skill có README và GUIDELINE nghiệp vụ.", f"{SOURCE_DATE} (T05: README, GUIDELINE)", "code", check_docs,
         {"docs": tuple(str(d[0]) for d in DOCS), "min_lines": MIN_DOC_LINES}, "hai tệp tồn tại, ≥ 30 dòng, có các từ khoá bắt buộc"),
    Rule("S9", "Không chạy lại phép kiểm khi đầu vào không đổi.", f"{SOURCE_DATE}: “tại sao bạn lại chạy node phân tích lại hồi nãy chạy rồi mà”", "process", check_no_rerun,
         {}, "không đo được trên file; theo dõi bằng dấu vân đầu vào từng bước (T18b)"),
    Rule("S10", "Nhãn nguồn đơn giá đúng: đơn giá từng hệ cơ điện suy từ nguồn khác mang nhãn “Suy từ hợp đồng cũ”, GIẢ ĐỊNH hoặc Chờ chốt, không phải nhãn số đã nêu/đã chốt.",
         "giám khảo T13 + phiên chính 22/12 (sửa web/data/da1.js); mở rộng nhãn GIẢ ĐỊNH khi lập dự án mẫu, T29", "excel", check_price_source_labels,
         {"codes": "các hệ cơ điện đọc từ sổ O_NHAP", "statuses": ESTIMATE_STATUSES},
         "F của dòng từng hệ cơ điện ∈ {'Suy từ hợp đồng cũ', 'GIẢ ĐỊNH', 'Chờ chốt'}; dự án không có hệ cơ điện nào thì KHÔNG ĐO"),
    Rule("S11", "Chỉ một danh sách loại trừ, ở DIEU_KIEN; nơi khác dẫn tới.", "SKILL.md mục CẤM (ca hai sheet liệt kê khác nhau), 22/12/2026", "excel",
         check_single_exclusion_list, {"signature": EXCLUSION_SIGNATURE}, "chuỗi nhận diện danh sách xuất hiện đúng ở một sheet = DIEU_KIEN"),
    Rule("S12", "Số không đo được phải mang nhãn GIẢ ĐỊNH hoặc “chưa đo”, không được ghi là đã chốt.",
         "SKILL.md mục CẤM “Đưa số không có nguồn”, 22/12/2026", "excel", check_assumption_labels,
         {"marks": UNMEASURED_MARKS, "statuses": UNMEASURED_STATUSES}, "dòng DON_GIA có nguồn nói GIẢ ĐỊNH/chưa đo thì trạng thái ∈ {GIẢ ĐỊNH, Chờ chốt}"),
    Rule("S13", "Không còn chỗ chờ điền trong ngoặc vuông.", f"{SOURCE_DATE} (T05: “hết ngoặc vuông”)", "excel", check_no_placeholders,
         {"pattern": PLACEHOLDER.pattern}, "số ô chữ khớp \\[…\\] = 0"),
    Rule("S14", "Lộ trình trừ ngày nghỉ lễ: WORKDAY có tham số thứ ba.", f"{SOURCE_DATE} (T05: ngày lễ)", "excel", check_holiday_workday,
         {"sheet": SHEET_ROADMAP}, "mọi WORKDAY trong LO_TRINH có ≥ 3 tham số"),
    Rule("S15", "Bảng thanh toán đúng form Bill: mục phát sinh (VO) và mục E 'KHẤU TRỪ VT, BHLĐ, THƯỞNG, PHẠT, HỖ TRỢ' 6 dòng trong thân bảng "
         "(nhập số dương chưa VAT, dấu theo loại); dòng (7) 'Khấu trừ khác (tiền phạt, tiện ích, …)' là một ô nhập ≥ 0.",
         f"{SOURCE_DATE} (T05: mục phát sinh và khấu trừ) + giám khảo vòng 9 G3 (đối chiếu Bill gốc A120:G126: 6 dòng mục E trong SUBTOTAL, (7) là ô nhập) — sửa luật, lý do ghi ở docstring",
         "excel", check_vo_and_section_e, {"vo_mark": VO_MARK, "section_e_mark": SECTION_E_MARK, "section_e_rows": SECTION_E_LABELS, "line7_label": LINE7_LABEL},
         "có mục VO; 6 dòng dưới tiêu đề mục E đúng nhãn, L nền ô nhập, N = ±L; N của dòng (7) là ô nhập không công thức"),
    Rule("S16", "VAT một quy ước: tỷ lệ định dạng %, không chia 100 trong công thức.", "giám khảo T13 (gõ 1 bị hiểu 100 %) + T14, 22/12/2026", "excel",
         check_vat_ratio, {"code": "VAT"}, "C của VAT là số ≤ 1 định dạng %; không công thức nào có DON_GIA!$C$n/100"),
    Rule("S17", "Có Kiểm 5: đã thanh toán các kỳ trước (9) không được vượt số được thanh toán đến kỳ này (8); vượt thì báo và cổng G3 đỏ.",
         "giám khảo vòng 7 ca R4 (nhập đè đã thanh toán, không ô kiểm nào báo) + người điều phối T22, 22/12/2026", "excel", check_overpaid_guard,
         {"label": CHECK5_LABEL, "mark": OVERPAID_MARK}, "dòng G bắt đầu 'Kiểm 5'; N là công thức so N(9) với N(8) và có chuỗi 'ĐÃ THANH TOÁN VƯỢT'"),
    Rule("S18", "Ô kiểm của DON_GIA không gõ số cứng: số chốt là tham số trong bảng, công thức chỉ trỏ ô.",
         "giám khảo vòng 7 ca R7 (đổi P → ô kiểm ra 500 vì 13000 gõ cứng) + người điều phối T22, 22/12/2026", "excel", check_no_hardcoded_check_number,
         {"allowed_literals": ALLOWED_LITERALS}, "công thức dòng Kiểm sau khi bỏ tham chiếu ô không còn số nào ngoài 0 của ROUND và biên 0, 1 của tỷ lệ"),
    Rule("S19", "Tờ THONG_BAO_TT (gửi đi) tự mang cảnh báo của các ô Kiểm ở THANH_TOAN và Kiểm thuế suất ở DON_GIA (kể cả 'Chờ chốt: thuế suất đang 0 %'); "
         "nhãn dòng 10 báo khi số đề nghị âm.",
         "giám khảo vòng 8 G1 (chỉ THANH_TOAN báo, tờ gửi đi không có cảnh báo) + phiên chính T24; vòng 9 G1 (thuế suất sai/chưa chốt phải hiện trên tờ gửi) T25, 22/12/2026",
         "excel", check_notice_carries_warnings,
         {"remark_cell": NOTICE_REMARK_CELL, "line10_label_cell": NOTICE_LINE10_LABEL_CELL, "vat_check_label": CHECK_VAT_LABEL_PREFIX},
         "A24 là công thức nối ≥ 4 ô Kiểm của THANH_TOAN và ô Kiểm thuế suất của DON_GIA; B23 là công thức có chữ 'số âm'"),
    Rule("S20", "Thuế suất sai phải có người báo: kiểm tra nhập VAT 0…VAT_MAX; dòng Kiểm thuế suất ở DON_GIA ra 'LỆCH…' ngoài khoảng (cổng G3 đỏ), "
         "'Chờ chốt: thuế suất đang 0 %' khi chưa nhập; chữ đó hiện ở ghi chú dòng thuế của mọi sheet Option, TONG_HOP và THONG_BAO_TT.",
         "giám khảo vòng 9 G1 (C21 = 1 → tổng gồm VAT 2.554.692.000, tờ thông báo sạch; = 10 → 14.050.806.000) + phiên chính T25, 22/12/2026", "excel", check_vat_rate_guard,
         {"vat_code": VAT_CODE, "vat_max_code": VAT_MAX_CODE, "out_of_range": VAT_OUT_OF_RANGE_PREFIX + "<VAT_MAX>", "unset": VAT_UNSET_TEXT},
         "C của VAT có validation decimal between 0 và $C$<VAT_MAX>; dòng 'Kiểm thuế suất' là công thức trỏ VAT và VAT_MAX với hai chuỗi báo; "
         "mỗi sheet Option và TONG_HOP có công thức trỏ ô Kiểm đó"),
    Rule("S21", "Đơn giá bắt buộc trống, bằng 0 hoặc tham số âm không được làm tổng tụt im lặng: dòng Kiểm đơn giá ở DON_GIA ra 'LỆCH…' và TONG_HOP hiện dòng kiểm đó.",
         "giám khảo vòng 9 G2 (C5 = 0 → Option 01 tụt còn 1.507.622.000, không ô nào báo) + phiên chính T25, 22/12/2026", "excel", check_required_price_guard,
         {"required_codes": "KT, KC, từng hệ cơ điện đọc từ sổ O_NHAP", "mark": PRICE_MISSING_TEXT},
         "dòng 'Kiểm đơn giá' là công thức có ISNUMBER và ≤ 0 trên vùng C của các mã bắt buộc, < 0 trên cả bảng, báo 'LỆCH…'; TONG_HOP có công thức trỏ ô đó"),
    Rule("S22", "Mọi ô nhập số có loại và có ô Kiểm bắt giá trị sai; TONG_HOP có một dòng KIỂM ĐẦU VÀO gom mọi ô Kiểm; diện tích sàn so với số chốt DT_CHOT.",
         "giám khảo vòng 8, 9, 10 mỗi vòng bắt một ô nhập không có chặn (% thực hiện, thuế, đơn giá, diện tích H7 = 0 làm hai phương án tụt 92.650.000) + phiên chính T27, 22/12/2026",
         "excel", check_every_input_guarded, {"probes": {k: tuple(str(v) for v in vals) for k, vals in PROBES.items()}},
         "mọi ô nền ô nhập có trong O_NHAP; dòng KIỂM ĐẦU VÀO trỏ mọi ô Kiểm đã khai; phần động: kiem_nhap_sai.py 0 phép im lặng"),
)


def rule_ids() -> tuple[str, ...]:
    return tuple(r.rule_id for r in RULES)


def run_rules(ctx: CheckContext, upto: str | None = None, only: tuple[str, ...] | None = None) -> list[RuleResult]:
    """Chạy các luật theo thứ tự; `upto` dừng sau luật đó (vòng lặp thêm một luật); `only` lọc theo id."""
    out: list[RuleResult] = []
    for rule in RULES:
        if only and rule.rule_id not in only:
            continue
        try:
            out.append(rule.check(ctx))
        except FileNotFoundError as e:  # thiếu đầu vào cho phạm vi luật → báo rõ, không dừng các luật khác
            out.append(RuleResult(rule.rule_id, False, f"không kiểm được: {e}", (str(e),)))
        if rule.rule_id == upto:
            break
    return out


def format_results(results: list[RuleResult]) -> list[str]:
    lines: list[str] = []
    for r in results:
        lines.append(f"{r.label:<8} {r.rule_id:<4} {r.measured}")
        if r.passed is False:
            lines.extend(f"         {d}" for d in r.detail)
    red = sum(1 for r in results if r.passed is False)
    unmeasured = sum(1 for r in results if r.passed is None)
    lines.append("KẾT QUẢ: " + ("ĐẠT" if red == 0 else f"CHƯA ĐẠT — {red} luật đỏ") + (f" ({unmeasured} luật không đo bằng máy)" if unmeasured else ""))
    return lines


def rules_markdown() -> str:
    """Bảng luật cho references/luat-tu-sua-tay.md."""
    rows = ["| ID | Luật | Nguồn (lời chủ dự án) | Phạm vi | Cổng kiểm | Tham số |", "|---|---|---|---|---|---|"]
    for r in RULES:
        params = "; ".join(f"{k} = {v}" for k, v in r.params.items()) or "—"
        rows.append(f"| {r.rule_id} | {r.statement} | {r.source} | {r.scope} | {r.gate} | {params} |")
    return "\n".join(rows)
