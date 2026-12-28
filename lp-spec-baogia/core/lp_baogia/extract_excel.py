# -*- coding: utf-8 -*-
"""extract_excel — trích số liệu từ các file Excel nguồn, mỗi giá trị kèm nguồn gốc từng ô.

Hàm thuần, không biết tên dự án nào: bảng được tìm theo CHỮ TIÊU ĐỀ (không ghi cứng số dòng,
bảng bị dời xuống vài dòng vẫn trích đúng); khai báo nguồn nằm ở `du_an/<mã>_nguon.json`.

Mỗi giá trị trích ra có dạng
    {"gia_tri": 2500, "nguon": {"tep": "...", "sheet": "...", "o": "D3"}}
Ô là công thức thì "gia_tri" là giá trị Excel đã tính (data_only) và "nguon" có thêm
"cong_thuc" (chuỗi công thức). Ô trống thì trường là null. Không tìm thấy tiêu đề hay nhãn
cần neo thì ném `ExtractError` nêu tệp, sheet và chữ cần tìm — không im lặng trả rỗng.

Bảy loại bảng (khoá "loai" trong khai báo):
  dien_tich_tang   bảng diện tích theo tầng
  co_cau_can_ho    cơ cấu căn hộ theo tầng x tháp và theo loại căn
  don_gia_don_le   đơn giá đơn lẻ (nhãn ở một ô, giá trị ở ô bên phải)
  bac_gia          đơn giá theo nhóm tầng, gom thành các BẬC giá khác nhau
  goi              dòng gói (đơn vị gói/…): số lượng, đơn giá, thành tiền
  dong_gia         như goi nhưng lấy mọi dòng giá, không lọc theo đơn vị (vd đơn giá m²)
  tong             ô tổng của từng báo giá

Tệp Excel chỉ được đọc (openpyxl), không bao giờ lưu đè.
"""
from __future__ import annotations

import hashlib
import json
import re
import unicodedata
import warnings
import zipfile
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

import openpyxl
from openpyxl.utils import get_column_letter
from openpyxl.utils.exceptions import InvalidFileException

SCHEMA_VERSION = 1


class ExtractError(Exception):
    """Lỗi trích: không thấy tệp, sheet, tiêu đề, nhãn neo; ô sai kiểu. Thông điệp nêu tệp, sheet, chữ."""


# ---------------------------------------------------------------------------
# Mô hình dữ liệu
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class CellSource:
    """Nguồn gốc của một ô: tệp, sheet, địa chỉ ô, và chuỗi công thức nếu ô là công thức."""

    tep: str
    sheet: str
    o: str
    cong_thuc: str | None = None

    def to_dict(self) -> dict[str, str]:
        out = {"tep": self.tep, "sheet": self.sheet, "o": self.o}
        if self.cong_thuc is not None:
            out["cong_thuc"] = self.cong_thuc
        return out


@dataclass(frozen=True)
class Sourced:
    """Một giá trị kèm nguồn gốc."""

    gia_tri: Any
    nguon: CellSource

    def to_dict(self, **extra: Any) -> dict[str, Any]:
        return {"gia_tri": self.gia_tri, "nguon": self.nguon.to_dict(), **extra}


@dataclass(frozen=True)
class TableResult:
    """Kết quả trích một bảng: dữ liệu sẵn sàng ghi JSON và các cảnh báo (chỗ trích không chắc)."""

    du_lieu: dict[str, Any]
    canh_bao: tuple[str, ...] = ()


@dataclass(frozen=True)
class HeaderRow:
    """Dòng tiêu đề đã tìm thấy: số dòng, chữ chuẩn hoá và chữ gốc theo chỉ số cột (từ 1)."""

    row: int
    cot: dict[int, str]
    raw: dict[int, str]


@dataclass(frozen=True)
class SheetView:
    """Một sheet mở để đọc: lưới giá trị đã tính và bản sao công thức."""

    tep: str
    ten_sheet: str
    values: Any
    formulas: Any
    grid: tuple[tuple[Any, ...], ...]

    @property
    def max_row(self) -> int:
        return len(self.grid)

    def where(self) -> str:
        return f"tệp {self.tep} | sheet '{self.ten_sheet}'"


@dataclass(frozen=True)
class OpenedWorkbook:
    """Workbook mở hai lần (giá trị đã tính và công thức), chỉ đọc."""

    tep: str
    values: Any
    formulas: Any

    def sheet(self, ten_sheet: str) -> SheetView:
        names: list[str] = list(self.values.sheetnames)
        chosen = next((n for n in names if n == ten_sheet), None)
        if chosen is None:
            chosen = next((n for n in names if normalize_text(n) == normalize_text(ten_sheet)), None)
        if chosen is None:
            raise ExtractError(f"tệp {self.tep}: không có sheet '{ten_sheet}' (các sheet có: {names})")
        ws_values, ws_formulas = self.values[chosen], self.formulas[chosen]
        grid = tuple(ws_values.iter_rows(values_only=True))
        return SheetView(self.tep, chosen, ws_values, ws_formulas, grid)


# ---------------------------------------------------------------------------
# Chữ, số, ô
# ---------------------------------------------------------------------------
def normalize_text(value: Any) -> str:
    """Chuẩn hoá để so khớp chữ: NFC, không phân biệt hoa thường, bỏ khoảng trắng thừa và khoảng quanh ngoặc."""
    text = unicodedata.normalize("NFC", str(value)).casefold()
    text = re.sub(r"\s+", " ", text).strip()
    return re.sub(r"\s*([()])\s*", r"\1", text)


def format_number_vn(value: Any) -> str:
    """Số kiểu Việt Nam: dấu chấm ngăn nghìn, dấu phẩy thập phân (40000000 -> 40.000.000)."""
    if value is None:
        return "null"
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, int) or float(value).is_integer():
        return f"{int(value):,}".replace(",", ".")
    text = f"{value:,.4f}".rstrip("0").rstrip(".")
    return text.translate({ord(","): ".", ord("."): ","})


def is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _clean(value: Any) -> Any:
    if isinstance(value, bool):
        return value
    if isinstance(value, float) and value.is_integer() and abs(value) < 1e15:
        return int(value)
    if isinstance(value, date):
        return value.isoformat()
    return value


def _formula_text(raw: Any) -> str | None:
    if isinstance(raw, str):
        return raw if raw.startswith("=") else None
    text = getattr(raw, "text", None)  # ArrayFormula
    if isinstance(text, str):
        return text if text.startswith("=") else "=" + text
    return None


def _value_at(view: SheetView, row: int, col: int) -> Any:
    if 1 <= row <= len(view.grid):
        line = view.grid[row - 1]
        if 1 <= col <= len(line):
            return line[col - 1]
    return None


def _coord(row: int, col: int) -> str:
    return f"{get_column_letter(col)}{row}"


def read_cell(view: SheetView, row: int, col: int, canh_bao: list[str]) -> Sourced | None:
    """Đọc một ô kèm nguồn. Ô trống trả None. Ô công thức chưa có giá trị lưu thì ghi cảnh báo."""
    value = _value_at(view, row, col)
    formula = _formula_text(view.formulas.cell(row, col).value)
    if formula is None and (value is None or (isinstance(value, str) and not value.strip())):
        return None
    if formula is not None and value is None:
        canh_bao.append(f"{view.where()} ô {_coord(row, col)}: công thức {formula} chưa có giá trị đã tính "
                        "(tệp chưa được Excel lưu lại sau khi tính)")
    return Sourced(_clean(value), CellSource(view.tep, view.ten_sheet, _coord(row, col), formula))


def _sd(cell: Sourced | None) -> dict[str, Any] | None:
    return None if cell is None else cell.to_dict()


def _text_matches(cell_norm: str, anchor_norm: str, mode: str) -> bool:
    if mode == "bang":
        return cell_norm == anchor_norm
    if mode == "chua":
        return anchor_norm in cell_norm
    return cell_norm.startswith(anchor_norm)


# ---------------------------------------------------------------------------
# Neo theo chữ
# ---------------------------------------------------------------------------
def find_text_cells(view: SheetView, text: str, *, tu_dong: int = 1, mode: str = "bat_dau") -> list[tuple[int, int]]:
    """Mọi ô chữ khớp `text` (mặc định: bắt đầu bằng), theo thứ tự đọc, từ dòng `tu_dong`."""
    anchor = normalize_text(text)
    hits: list[tuple[int, int]] = []
    for r in range(max(tu_dong, 1), view.max_row + 1):
        for c, v in enumerate(view.grid[r - 1], start=1):
            if isinstance(v, str) and v.strip() and _text_matches(normalize_text(v), anchor, mode):
                hits.append((r, c))
    return hits


def require_text_cell(view: SheetView, text: str, tu_dong: int, mo_ta: str, mode: str = "bat_dau") -> tuple[int, int]:
    hits = find_text_cells(view, text, tu_dong=tu_dong, mode=mode)
    if not hits:
        raise ExtractError(f"{view.where()}: không tìm thấy {mo_ta} có chữ '{text}' (tìm từ dòng {tu_dong})")
    return hits[0]


def find_header_row(view: SheetView, anchors: Sequence[str], *, tu_dong: int = 1) -> HeaderRow:
    """Dòng đầu tiên chứa ĐỦ mọi chữ trong `anchors` (khớp chứa, không phân biệt hoa thường)."""
    needed = [normalize_text(a) for a in anchors]
    for r in range(max(tu_dong, 1), view.max_row + 1):
        raw = {c: v for c, v in enumerate(view.grid[r - 1], start=1) if isinstance(v, str) and v.strip()}
        norm = {c: normalize_text(v) for c, v in raw.items()}
        if all(any(n in t for t in norm.values()) for n in needed):
            return HeaderRow(r, norm, raw)
    absent = [a for a, n in zip(anchors, needed) if not find_text_cells(view, n, mode="chua")]
    why = f"chữ không có ở đâu trong sheet: {absent}" if absent else "các chữ đều có nhưng không cùng một dòng"
    raise ExtractError(f"{view.where()}: không tìm thấy dòng tiêu đề chứa đủ các chữ {list(anchors)}; {why}")


def _find_column(view: SheetView, header: HeaderRow, text: str) -> tuple[int | None, str | None]:
    """(cột, cảnh báo). Ưu tiên khớp nguyên chữ; chỉ khớp chứa khi duy nhất, mơ hồ thì lỗi."""
    target = normalize_text(text)
    exact = sorted(c for c, t in header.cot.items() if t == target)
    if exact:
        warn = None
        if len(exact) > 1:
            warn = (f"{view.where()}: tiêu đề '{text}' trùng ở các cột "
                    f"{[get_column_letter(c) for c in exact]}; lấy cột đầu {get_column_letter(exact[0])}")
        return exact[0], warn
    partial = sorted(c for c, t in header.cot.items() if target in t)
    if len(partial) > 1:
        raise ExtractError(f"{view.where()}: chữ tiêu đề '{text}' khớp nhiều cột "
                           f"{[get_column_letter(c) for c in partial]} (dòng {header.row}); khai báo chữ đầy đủ hơn")
    return (partial[0] if partial else None), None


def resolve_columns(view: SheetView, header: HeaderRow, spec: Mapping[str, Any]) -> tuple[dict[str, int], list[str], list[str]]:
    """Ánh xạ trường -> cột từ chữ tiêu đề ("cot" bắt buộc, "cot_tuy_chon" thiếu thì bỏ qua).

    Trả (cột tìm được, trường tuỳ chọn không có trong nguồn, cảnh báo)."""
    cols: dict[str, int] = {}
    warns: list[str] = []
    for field, text in spec.get("cot", {}).items():
        col, warn = _find_column(view, header, text)
        if col is None:
            raise ExtractError(f"{view.where()}: không có cột tiêu đề '{text}' (trường '{field}') ở dòng {header.row}")
        cols[field] = col
        if warn:
            warns.append(warn)
    missing_optional: list[str] = []
    for field, text in spec.get("cot_tuy_chon", {}).items():
        col, warn = _find_column(view, header, text)
        if col is None:
            missing_optional.append(field)
            warns.append(f"{view.where()}: cột tuỳ chọn '{text}' (trường '{field}') không có trong nguồn -> null")
        else:
            cols[field] = col
            if warn:
                warns.append(warn)
    return cols, missing_optional, warns


def _need_number(view: SheetView, cell: Sourced, mo_ta: str) -> None:
    if not is_number(cell.gia_tri):
        hint = f" (công thức {cell.nguon.cong_thuc} chưa có giá trị đã tính)" if cell.nguon.cong_thuc and cell.gia_tri is None else ""
        raise ExtractError(f"{view.where()} ô {cell.nguon.o}: {mo_ta} phải là số, thấy {cell.gia_tri!r}{hint}")


# ---------------------------------------------------------------------------
# (a) Bảng diện tích theo tầng
# ---------------------------------------------------------------------------
def _read_floor_row(view: SheetView, r: int, cols: Mapping[str, int], fields: Sequence[str],
                    numeric: Sequence[str], canh_bao: list[str]) -> dict[str, Any] | None:
    ten = read_cell(view, r, cols["ten"], canh_bao)
    if ten is None:
        return None
    row: dict[str, Any] = {"dong": r}
    for f in fields:
        cell = read_cell(view, r, cols[f], canh_bao) if f in cols else None
        if cell is not None and f in numeric:
            _need_number(view, cell, f"trường '{f}' của '{ten.gia_tri}'")
        row[f] = _sd(cell)
    return row


def extract_floor_area_table(view: SheetView, spec: Mapping[str, Any]) -> TableResult:
    """Bảng diện tích theo tầng: mỗi dòng là một tầng, dừng ở dòng tổng (`neo_cuoi`)."""
    header = find_header_row(view, spec["neo_tieu_de"])
    cols, missing_optional, canh_bao = resolve_columns(view, header, spec)
    stop_row, _ = require_text_cell(view, spec["neo_cuoi"], header.row + 1, "dòng tổng cuối bảng")
    fields = list(spec.get("cot", {})) + list(spec.get("cot_tuy_chon", {}))
    numeric = list(spec.get("truong_so", []))
    floors: list[dict[str, Any]] = []
    for r in range(header.row + 1, stop_row):
        row = _read_floor_row(view, r, cols, fields, numeric, canh_bao)
        if row is not None:
            floors.append(row)
    tong = {f: _sd(read_cell(view, stop_row, cols[f], canh_bao)) for f in numeric if f in cols}
    groups = list(spec.get("nhom_mat_bang", []))
    du_lieu = {"dong_tieu_de": header.row, "dong_tong": stop_row, "tang": floors, "tong": tong,
               "nhom_mat_bang": {"truong": groups, "co_trong_excel": bool(groups) and not any(g in missing_optional for g in groups)}}
    return TableResult(du_lieu, tuple(canh_bao))


# ---------------------------------------------------------------------------
# (b) Cơ cấu căn hộ theo tầng x tháp và theo loại căn
# ---------------------------------------------------------------------------
def _unit_type_columns(view: SheetView, header: HeaderRow, after_col: int) -> list[dict[str, Any]]:
    types: list[dict[str, Any]] = []
    seen: set[str] = set()
    for col in sorted(c for c in header.raw if c > after_col):
        raw = header.raw[col]
        parts = [p.strip() for p in raw.splitlines() if p.strip()]
        ma = parts[0] if parts else raw.strip()
        if ma in seen:
            raise ExtractError(f"{view.where()}: loại căn '{ma}' xuất hiện ở hai cột tiêu đề (dòng {header.row})")
        seen.add(ma)
        types.append({"ma": ma, "mo_ta": " ".join(parts[1:]), "cot": get_column_letter(col), "col": col, "tieu_de": raw})
    if not types:
        raise ExtractError(f"{view.where()}: không có cột loại căn nào bên phải cột chữ '{header.raw.get(after_col, '?')}'")
    return types


def _read_mix_row(view: SheetView, r: int, cols: Mapping[str, int], thap: Mapping[str, int],
                  types: Sequence[Mapping[str, Any]], canh_bao: list[str]) -> dict[str, Any]:
    row: dict[str, Any] = {"dong": r, "ten": _sd(read_cell(view, r, cols["ten"], canh_bao)),
                           "tong": _sd(read_cell(view, r, cols["tong"], canh_bao)), "thap": {}, "theo_loai": {}}
    if "mat_bang" in cols:
        row["mat_bang"] = _sd(read_cell(view, r, cols["mat_bang"], canh_bao))
    for key, col in thap.items():
        cell = read_cell(view, r, col, canh_bao)
        if cell is not None:
            _need_number(view, cell, f"số căn tháp {key}")
        row["thap"][key] = _sd(cell)
    for t in types:
        cell = read_cell(view, r, t["col"], canh_bao)
        if cell is not None:
            _need_number(view, cell, f"số căn loại {t['ma']}")
        row["theo_loai"][t["ma"]] = _sd(cell)
    return row


def extract_unit_mix(view: SheetView, spec: Mapping[str, Any]) -> TableResult:
    """Cơ cấu căn hộ: số căn từng tháp, tổng, và từng loại căn theo tầng; kèm dòng tổng và dòng tham chiếu."""
    header = find_header_row(view, spec["neo_tieu_de"])
    base_spec = {"cot": {**spec["cot"], "tong": spec["cot_tong"]}}
    cols, _, canh_bao = resolve_columns(view, header, base_spec)
    thap, _, warn = resolve_columns(view, header, {"cot": spec["cot_thap"]})
    canh_bao += warn
    types = _unit_type_columns(view, header, cols["tong"])
    stop_row, _ = require_text_cell(view, spec["neo_tong"], header.row + 1, "dòng tổng")
    rows = [_read_mix_row(view, r, cols, thap, types, canh_bao) for r in range(header.row + 1, stop_row)
            if read_cell(view, r, cols["ten"], canh_bao) is not None]
    total = _read_mix_row(view, stop_row, cols, thap, types, canh_bao)
    reference = None
    if spec.get("neo_tham_chieu"):
        ref_row, _ = require_text_cell(view, spec["neo_tham_chieu"], stop_row + 1, "dòng tham chiếu")
        reference = _read_mix_row(view, ref_row, cols, thap, types, canh_bao)
    du_lieu = {"dong_tieu_de": header.row, "loai_can": [{k: v for k, v in t.items() if k != "col"} for t in types],
               "tang": rows, "tong": total, "tham_chieu": reference}
    return TableResult(du_lieu, tuple(canh_bao))


# ---------------------------------------------------------------------------
# (c) Đơn giá đơn lẻ
# ---------------------------------------------------------------------------
def _value_right_of(view: SheetView, row: int, col: int, canh_bao: list[str]) -> Sourced | None:
    width = max((len(line) for line in view.grid), default=0)
    for c in range(col + 1, width + 1):
        cell = read_cell(view, row, c, canh_bao)
        if cell is not None:
            return cell
    return None


def extract_single_values(view: SheetView, spec: Mapping[str, Any]) -> TableResult:
    """Mỗi mục: tìm ô nhãn theo chữ, lấy ô có giá trị đầu tiên bên phải nhãn. Nhãn mơ hồ thì lỗi."""
    canh_bao: list[str] = []
    out: dict[str, Any] = {}
    for muc in spec["muc"]:
        hits = find_text_cells(view, muc["nhan"], mode=muc.get("khop", "bat_dau"))
        if not hits:
            raise ExtractError(f"{view.where()}: không tìm thấy nhãn '{muc['nhan']}' (mục '{muc['khoa']}')")
        if len(hits) > 1 and not muc.get("lay_dau", False):
            cells = [_coord(r, c) for r, c in hits]
            raise ExtractError(f"{view.where()}: nhãn '{muc['nhan']}' khớp nhiều ô {cells}; khai báo nhãn dài hơn hoặc lay_dau")
        row, col = hits[0]
        cell = _value_right_of(view, row, col, canh_bao)
        if cell is None:
            raise ExtractError(f"{view.where()}: nhãn '{muc['nhan']}' ở {_coord(row, col)} không có giá trị bên phải")
        if muc.get("kieu", "so") == "so":
            _need_number(view, cell, f"giá trị của nhãn '{muc['nhan']}'")
        out[muc["khoa"]] = cell.to_dict(nhan=_value_at(view, row, col))
    return TableResult(out, tuple(canh_bao))


# ---------------------------------------------------------------------------
# Bảng dòng giá (nền của (d), (e), (f))
# ---------------------------------------------------------------------------
def _read_price_line(view: SheetView, r: int, cols: Mapping[str, int], canh_bao: list[str]) -> dict[str, Any] | None:
    ten = read_cell(view, r, cols["ten"], canh_bao)
    if ten is None:
        return None
    cells = {f: read_cell(view, r, cols[f], canh_bao) if f in cols else None
             for f in ("stt", "don_vi", "so_luong", "don_gia", "thanh_tien")}
    if cells["don_vi"] is not None or cells["don_gia"] is not None:
        kind = "dong"
        for f in ("so_luong", "don_gia", "thanh_tien"):
            if cells[f] is not None:
                _need_number(view, cells[f], f"'{f}' của dòng '{ten.gia_tri}'")
    elif cells["thanh_tien"] is not None:
        kind = "nhom"
    else:
        kind = "khong_gia"
    return {"dong": r, "loai": kind, "ten": ten.to_dict(), **{f: _sd(c) for f, c in cells.items()}}


def scan_priced_lines(view: SheetView, spec: Mapping[str, Any]) -> tuple[list[dict[str, Any]], list[str]]:
    """Mọi dòng có tên giữa dòng tiêu đề và dòng kết thúc. Loại: dong (có đơn vị/đơn giá),
    nhom (chỉ có tiền, thường là tổng phụ), khong_gia (không có số tiền)."""
    header = find_header_row(view, spec["neo_tieu_de"])
    cols, _, canh_bao = resolve_columns(view, header, spec)
    stop_row, _ = require_text_cell(view, spec["neo_cuoi"], header.row + 1, "dòng kết thúc bảng")
    lines = [ln for ln in (_read_price_line(view, r, cols, canh_bao) for r in range(header.row + 1, stop_row)) if ln]
    return lines, canh_bao


def _value(entry: Mapping[str, Any] | None) -> Any:
    return None if entry is None else entry["gia_tri"]


# ---------------------------------------------------------------------------
# (d) Bậc giá theo nhóm tầng
# ---------------------------------------------------------------------------
def _group_tier_lines(lines: Sequence[Mapping[str, Any]], spec: Mapping[str, Any], canh_bao: list[str]) -> dict[str, dict[str, Any]]:
    name_rx = re.compile(spec["mau_ten"], re.IGNORECASE)
    rules = [(re.compile(rule["khop"], re.IGNORECASE), rule["truong"]) for rule in spec["truong"]]
    groups: dict[str, dict[str, Any]] = {}
    for ln in lines:
        if ln["loai"] != "dong" or ln["don_gia"] is None:
            continue
        m = name_rx.match(str(ln["ten"]["gia_tri"]))
        if not m:
            continue
        field = next((t for rx, t in rules if rx.search(m.group("hang_muc"))), None)
        if field is None:
            canh_bao.append(f"dòng {ln['dong']}: '{ln['ten']['gia_tri']}' có dạng nhóm - hạng mục nhưng hạng mục không nhận ra: bỏ qua")
            continue
        group = groups.setdefault(m.group("nhom"), {"nhom": m.group("nhom"), "dong": ln["dong"], "gia": {}})
        if field in group["gia"]:
            canh_bao.append(f"dòng {ln['dong']}: nhóm {m.group('nhom')} có hai dòng cho '{field}'; giữ dòng {group['gia'][field]['nguon']['o']}")
        else:
            group["gia"][field] = ln["don_gia"]
    return groups


def _build_tiers(groups: Mapping[str, Mapping[str, Any]], spec: Mapping[str, Any], canh_bao: list[str]) -> list[dict[str, Any]]:
    key_fields, extra_fields = list(spec["khoa_bac"]), list(spec.get("phu", []))
    buckets: dict[tuple[Any, ...], list[Mapping[str, Any]]] = {}
    for g in groups.values():
        missing = [k for k in key_fields if k not in g["gia"]]
        if missing:
            canh_bao.append(f"nhóm {g['nhom']} (dòng {g['dong']}) thiếu {missing}: không xếp vào bậc nào")
            continue
        buckets.setdefault(tuple(g["gia"][k]["gia_tri"] for k in key_fields), []).append(g)
    ordered = sorted(enumerate(buckets.items()), key=lambda it: (sum(it[1][0]), it[0]))
    tiers: list[dict[str, Any]] = []
    for n, (_, (prices, members)) in enumerate(ordered, start=1):
        phu: dict[str, list[dict[str, Any]]] = {}
        for f in extra_fields:
            by_value: dict[Any, list[str]] = {}
            for g in members:
                if f in g["gia"]:
                    by_value.setdefault(g["gia"][f]["gia_tri"], []).append(g["nhom"])
            phu[f] = [{"gia_tri": v, "nhom": names} for v, names in by_value.items()]
            if len(by_value) > 1:
                canh_bao.append(f"bậc {n}: giá phụ '{f}' không đồng nhất giữa các nhóm: {by_value}")
        tiers.append({"bac": n, "gia": dict(zip(key_fields, prices)), "tong": sum(prices),
                      "nhom": [g["nhom"] for g in members], "gia_phu": phu,
                      "nhom_chi_tiet": [{"nhom": g["nhom"], "dong": g["dong"], "gia": g["gia"]} for g in members]})
    return tiers


def extract_tier_prices(view: SheetView, spec: Mapping[str, Any]) -> TableResult:
    """Gom đơn giá theo nhóm tầng; tổ hợp giá khoá (vd P/M/F/E) trùng nhau là một BẬC, kèm danh sách nhóm."""
    lines, canh_bao = scan_priced_lines(view, spec)
    groups = _group_tier_lines(lines, spec, canh_bao)
    if not groups:
        raise ExtractError(f"{view.where()}: không dòng nào khớp mẫu tên nhóm '{spec['mau_ten']}' trong bảng dòng giá")
    tiers = _build_tiers(groups, spec, canh_bao)
    return TableResult({"khoa_bac": list(spec["khoa_bac"]), "so_nhom": len(groups), "bac": tiers}, tuple(canh_bao))


# ---------------------------------------------------------------------------
# (e) Dòng gói
# ---------------------------------------------------------------------------
def _effective_unit_price(ln: Mapping[str, Any]) -> dict[str, Any] | None:
    if ln["don_gia"] is not None:
        return {"gia_tri": ln["don_gia"]["gia_tri"], "cach": "o_don_gia", "nguon": ln["don_gia"]["nguon"]}
    qty, money = _value(ln["so_luong"]), ln["thanh_tien"]
    if money is not None and is_number(qty) and qty > 0:
        return {"gia_tri": money["gia_tri"] / qty, "cach": "thanh_tien/so_luong", "nguon": money["nguon"]}
    return None


def extract_package_lines(view: SheetView, spec: Mapping[str, Any]) -> TableResult:
    """Dòng có đơn vị thuộc `don_vi_goi` (vd gói; bỏ khai báo thì lấy mọi dòng giá): số lượng, đơn giá,
    thành tiền, nhãn nhận ra theo chữ."""
    lines, canh_bao = scan_priced_lines(view, spec)
    units = {normalize_text(u) for u in spec.get("don_vi_goi", [])}
    rules = [(re.compile(r["khop"], re.IGNORECASE), r["ma"]) for r in spec.get("nhan", [])]
    out: list[dict[str, Any]] = []
    for ln in lines:
        unit = _value(ln["don_vi"])
        if ln["loai"] != "dong" or (units and (unit is None or normalize_text(unit) not in units)):
            continue
        name = str(ln["ten"]["gia_tri"])
        qty = _value(ln["so_luong"])
        if units and ln["don_gia"] is not None and is_number(qty) and qty != 1:
            canh_bao.append(f"dòng {ln['dong']} '{name}': đơn vị ghi '{unit}' nhưng số lượng {format_number_vn(qty)} và có đơn giá "
                            "(giống kiểu đơn giá theo m²); trích đúng như nguồn, cần người xác nhận đơn vị")
        out.append({**{k: ln[k] for k in ("dong", "stt", "ten", "don_vi", "so_luong", "don_gia", "thanh_tien")},
                    "nhan": next((ma for rx, ma in rules if rx.search(name)), None),
                    "don_gia_hieu_luc": _effective_unit_price(ln)})
    return TableResult({"dong": out, "so_dong": len(out)}, tuple(canh_bao))


# ---------------------------------------------------------------------------
# (f) Tổng của báo giá
# ---------------------------------------------------------------------------
def extract_totals(view: SheetView, spec: Mapping[str, Any]) -> TableResult:
    """Ô tổng: tìm dòng theo chữ nhãn (sau dòng tiêu đề), đọc ở cột có chữ tiêu đề khai báo."""
    header = find_header_row(view, spec["neo_tieu_de"])
    cols, _, canh_bao = resolve_columns(view, header, spec)
    out: dict[str, Any] = {}
    for muc in spec["muc"]:
        row, col = require_text_cell(view, muc["neo"], header.row + 1, f"nhãn tổng '{muc['khoa']}'")
        cell = read_cell(view, row, cols[muc["cot"]], canh_bao)
        if cell is None:
            raise ExtractError(f"{view.where()}: dòng {row} (nhãn '{muc['neo']}') không có giá trị ở cột '{spec['cot'][muc['cot']]}'")
        _need_number(view, cell, f"tổng '{muc['khoa']}'")
        out[muc["khoa"]] = cell.to_dict(nhan=_value_at(view, row, col))
    return TableResult(out, tuple(canh_bao))


# ---------------------------------------------------------------------------
# Điều phối: nhiều tệp, nhiều bảng
# ---------------------------------------------------------------------------
_EXTRACTORS: dict[str, Callable[[SheetView, Mapping[str, Any]], TableResult]] = {
    "dien_tich_tang": extract_floor_area_table,
    "co_cau_can_ho": extract_unit_mix,
    "don_gia_don_le": extract_single_values,
    "bac_gia": extract_tier_prices,
    "goi": extract_package_lines,
    "dong_gia": extract_package_lines,
    "tong": extract_totals,
}


def load_source_spec(path: str | Path) -> dict[str, Any]:
    """Đọc khai báo nguồn (JSON UTF-8)."""
    p = Path(path)
    if not p.is_file():
        raise ExtractError(f"không thấy tệp khai báo nguồn: {p}")
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise ExtractError(f"tệp khai báo nguồn {p} không phải JSON hợp lệ: {e}") from e


def open_workbook(tep: str | Path) -> OpenedWorkbook:
    """Mở tệp Excel chỉ để đọc; không bao giờ lưu."""
    path = Path(tep)
    if not path.is_file():
        raise ExtractError(f"không thấy tệp nguồn: {path}")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            values = openpyxl.load_workbook(path, data_only=True)
            formulas = openpyxl.load_workbook(path, data_only=False)
    except (OSError, zipfile.BadZipFile, InvalidFileException, KeyError, ValueError) as e:
        raise ExtractError(f"không mở được tệp nguồn {path}: {e}") from e
    return OpenedWorkbook(str(path), values, formulas)


def file_fingerprint(tep: str | Path) -> dict[str, Any]:
    """Dấu vân của tệp nguồn: sha256 và kích thước (để biết nguồn có đổi so với lần trích trước)."""
    data = Path(tep).read_bytes()
    return {"sha256": hashlib.sha256(data).hexdigest(), "kich_thuoc": len(data)}


def _resolve_table_spec(bang: Mapping[str, Any], templates: Mapping[str, Any]) -> dict[str, Any]:
    name = bang.get("mau")
    if name is None:
        return dict(bang)
    if name not in templates:
        raise ExtractError(f"bảng '{bang.get('id')}': mẫu '{name}' không có trong khai báo (có: {sorted(templates)})")
    return {**templates[name], **{k: v for k, v in bang.items() if k != "mau"}}


def extract_project(spec: Mapping[str, Any], *, thay_tep: Mapping[str, str] | None = None) -> dict[str, Any]:
    """Trích mọi bảng khai báo trong `spec["nguon"]`. `thay_tep` (id nguồn -> đường dẫn) thay tệp để thử trên bản sao."""
    override = dict(thay_tep or {})
    known = {n["id"] for n in spec["nguon"]}
    if set(override) - known:
        raise ExtractError(f"thay_tep có id lạ {sorted(set(override) - known)}; id nguồn hợp lệ: {sorted(known)}")
    tep_nguon: list[dict[str, Any]] = []
    tables: dict[str, Any] = {}
    all_warnings: list[str] = []
    for nguon in spec["nguon"]:
        opened = open_workbook(override.get(nguon["id"], nguon["tep"]))
        tep_nguon.append({"id": nguon["id"], "tep": opened.tep, **file_fingerprint(opened.tep)})
        for bang in nguon["bang"]:
            key = f"{nguon['id']}.{bang['id']}"
            tspec = _resolve_table_spec(bang, nguon.get("mau", {}))
            if tspec["loai"] not in _EXTRACTORS:
                raise ExtractError(f"bảng {key}: loại '{tspec['loai']}' không hỗ trợ (có: {sorted(_EXTRACTORS)})")
            try:
                result = _EXTRACTORS[tspec["loai"]](opened.sheet(tspec["sheet"]), tspec)
            except ExtractError as e:
                raise ExtractError(f"[{key}] {e}") from e
            notes = list(tspec.get("luu_y", []))
            tables[key] = {"loai": tspec["loai"], "sheet": tspec["sheet"], "du_lieu": result.du_lieu,
                           "canh_bao": list(result.canh_bao), "luu_y": notes}
            all_warnings += [f"[{key}] {w}" for w in result.canh_bao]
    return {"schema": SCHEMA_VERSION, "ma_du_an": spec.get("ma_du_an", ""), "tep_nguon": tep_nguon,
            "bang": tables, "canh_bao": all_warnings}


# ---------------------------------------------------------------------------
# Bản tóm tắt đọc được (trich.md)
# ---------------------------------------------------------------------------
def _esc(value: Any) -> str:
    return str(value).replace("|", "\\|").replace("\n", " ").strip()


def _floor_sums(du_lieu: Mapping[str, Any]) -> tuple[int, int | float]:
    floors = [f for f in du_lieu["tang"] if f.get("dt_san") is not None]
    return len(floors), sum(f["dt_san"]["gia_tri"] for f in floors)


def _summary_row(table: Mapping[str, Any]) -> tuple[str, str]:
    """(số bản ghi, tổng/giá trị chính) của một bảng, dạng chữ."""
    d, kind = table["du_lieu"], table["loai"]
    if kind == "dien_tich_tang":
        n, total = _floor_sums(d)
        cell = (d["tong"].get("dt_san") or {}).get("gia_tri")
        return f"{len(d['tang'])} dòng, {n} tầng có diện tích", f"DT sàn tổng các tầng {format_number_vn(total)} m²; ô tổng nguồn {format_number_vn(cell)}"
    if kind == "co_cau_can_ho":
        thap = {k: sum((f["thap"][k] or {}).get("gia_tri", 0) for f in d["tang"]) for k in d["tong"]["thap"]}
        text = ", ".join(f"tháp {k} {format_number_vn(v)}" for k, v in thap.items())
        return f"{len(d['tang'])} tầng, {len(d['loai_can'])} loại căn", f"{text}; cộng {format_number_vn(sum(thap.values()))} căn"
    if kind == "don_gia_don_le":
        return f"{len(d)} giá trị", "; ".join(f"{k} = {format_number_vn(v['gia_tri'])}" for k, v in d.items())
    if kind == "bac_gia":
        tiers = "; ".join(f"bậc {t['bac']} = " + "/".join(format_number_vn(t["gia"][k]) for k in d["khoa_bac"]) for t in d["bac"])
        return f"{d['so_nhom']} nhóm, {len(d['bac'])} bậc", tiers
    if kind in ("goi", "dong_gia"):
        money = sum(g["thanh_tien"]["gia_tri"] for g in d["dong"] if g["thanh_tien"] and is_number(g["thanh_tien"]["gia_tri"]))
        return f"{d['so_dong']} dòng", f"cộng thành tiền {format_number_vn(money)} đ"
    return f"{len(d)} ô tổng", "; ".join(f"{k} = {format_number_vn(v['gia_tri'])}" for k, v in d.items())


def _md_sources(trich: Mapping[str, Any]) -> list[str]:
    rows = ["## 1. Tệp nguồn", "", "| Nguồn | Tệp | Kích thước (byte) | sha256 (16 ký tự đầu) |", "|---|---|---:|---|"]
    rows += [f"| {_esc(s['id'])} | {_esc(s['tep'])} | {format_number_vn(s['kich_thuoc'])} | `{s['sha256'][:16]}` |" for s in trich["tep_nguon"]]
    return rows + [""]


def _md_summary(trich: Mapping[str, Any]) -> list[str]:
    rows = ["## 2. Tóm tắt từng bảng", "", "| Bảng | Loại | Sheet | Số bản ghi | Tổng / giá trị chính | Cảnh báo |", "|---|---|---|---|---|---:|"]
    for key, table in trich["bang"].items():
        count, main = _summary_row(table)
        rows.append(f"| {_esc(key)} | {table['loai']} | {_esc(table['sheet'])} | {_esc(count)} | {_esc(main)} | {len(table['canh_bao'])} |")
    return rows + [""]


def _md_floors(trich: Mapping[str, Any]) -> list[str]:
    area = next((t for t in trich["bang"].values() if t["loai"] == "dien_tich_tang"), None)
    if area is None:
        return []
    mix = next((t for t in trich["bang"].values() if t["loai"] == "co_cau_can_ho"), None)
    by_name = {normalize_text(r["ten"]["gia_tri"]): r for r in mix["du_lieu"]["tang"]} if mix else {}
    rows = ["## 3. Chi tiết theo tầng", "", "| Tầng | Khối | Mặt bằng KT | Mặt bằng KC | DT sàn (m²) | Ô DT sàn | Tháp A | Tháp B |",
            "|---|---|---|---|---:|---|---:|---:|"]
    for f in area["du_lieu"]["tang"]:
        mix_row = by_name.get(normalize_text(f["ten"]["gia_tri"]))
        a = _value(mix_row["thap"].get("A")) if mix_row else None
        b = _value(mix_row["thap"].get("B")) if mix_row else None
        area_cell = f.get("dt_san")
        rows.append("| " + " | ".join([_esc(f["ten"]["gia_tri"]), _esc(_value(f.get("khoi")) or ""), _esc(_value(f.get("mat_bang_kt")) or "null"),
                                       _esc(_value(f.get("mat_bang_kc")) or "null"),
                                       format_number_vn(area_cell["gia_tri"]) if area_cell else "(trống)",
                                       area_cell["nguon"]["o"] if area_cell else f"{f['ten']['nguon']['o']} (hàng không có số)",
                                       "" if a is None else format_number_vn(a), "" if b is None else format_number_vn(b)]) + " |")
    return rows + [""]


def _md_tiers_and_packages(trich: Mapping[str, Any]) -> list[str]:
    rows: list[str] = []
    for key, t in trich["bang"].items():
        d = t["du_lieu"]
        if t["loai"] == "bac_gia":
            rows += [f"## Bậc giá — {key}", "", "| Bậc | " + " / ".join(d["khoa_bac"]) + " | Cộng | Nhóm tầng | Giá phụ |", "|---:|---|---:|---|---|"]
            for tier in d["bac"]:
                extra = "; ".join(f"{k}: " + " | ".join(format_number_vn(x["gia_tri"]) for x in v) for k, v in tier["gia_phu"].items())
                rows.append(f"| {tier['bac']} | " + " / ".join(format_number_vn(tier["gia"][k]) for k in d["khoa_bac"])
                            + f" | {format_number_vn(tier['tong'])} | {_esc(', '.join(tier['nhom']))} | {_esc(extra)} |")
            rows.append("")
        elif t["loai"] in ("goi", "dong_gia"):
            rows += [f"## Dòng giá — {key}", "", "| Dòng | Tên | Đơn vị | SL | Đơn giá hiệu lực | Cách | Thành tiền | Nhãn |", "|---:|---|---|---:|---:|---|---:|---|"]
            for g in d["dong"]:
                eff = g["don_gia_hieu_luc"] or {}
                rows.append(f"| {g['dong']} | {_esc(g['ten']['gia_tri'])} | {_esc(_value(g['don_vi']))} | {format_number_vn(_value(g['so_luong']))} | "
                            f"{format_number_vn(eff.get('gia_tri'))} | {eff.get('cach', '')} | {format_number_vn(_value(g['thanh_tien']))} | {g['nhan'] or ''} |")
            rows.append("")
    return rows


def _md_uncertain(trich: Mapping[str, Any]) -> list[str]:
    rows = ["## Chỗ trích không chắc", ""]
    items: list[str] = []
    for key, t in trich["bang"].items():
        group = t["du_lieu"].get("nhom_mat_bang") if t["loai"] == "dien_tich_tang" else None
        if group is not None and not group["co_trong_excel"]:
            items.append(f"[{key}] NHÓM MẶT BẰNG: nguồn không có cột nhóm mặt bằng (trường {group['truong']} = null). "
                         "Nhóm mặt bằng điển hình hiện đến từ bản vẽ, không từ Excel; không suy từ tên tầng.")
        items += [f"[{key}] CẢNH BÁO: {w}" for w in t["canh_bao"]]
        items += [f"[{key}] KHAI BÁO: {n}" for n in t["luu_y"]]
    rows += [f"- {_esc(i)}" for i in items] or ["- (không có)"]
    return rows + [""]


def render_markdown(trich: Mapping[str, Any]) -> str:
    """Bản tóm tắt đọc được của kết quả trích: nguồn, số bản ghi, tổng, chi tiết và mọi chỗ không chắc."""
    head = [f"# Trích dữ liệu từ Excel nguồn — {trich['ma_du_an']}", "",
            "Mỗi giá trị trong `trich.json` có tệp, sheet, ô (và công thức nếu là ô công thức). Bản này chỉ tóm tắt.", ""]
    parts = head + _md_sources(trich) + _md_summary(trich) + _md_floors(trich) + _md_tiers_and_packages(trich) + _md_uncertain(trich)
    return "\n".join(parts).rstrip() + "\n"
