# -*- coding: utf-8 -*-
"""project_draft — sinh NHÁP phần số liệu của `du_an/<mã>.py` từ bản trích Excel (`trich.json`).

Hàm thuần, không đọc Excel, không ghi tệp, không biết tên dự án nào. Đầu vào là kết quả của
`extract_excel.extract_project` (mỗi giá trị kèm tệp, sheet, ô) và khai báo nguồn `du_an/<mã>_nguon.json`.

Phần sinh được (chỉ những gì bản trích có):
  FLOORS          bảng tầng: tên, khối, nhóm mặt bằng, 3 diện tích thành phần, m² sàn, số căn
  BLOCKS          khối theo thứ tự xuất hiện, số nhóm mặt bằng khác nhau trong khối (chỉ để đối chiếu)
  TOWER_BLOCK     khối có các tầng tháp (tầng nào có dòng ở sheet cơ cấu căn hộ)
  TOWER_NAMES     tên các tháp (cột Tháp ... của sheet cơ cấu căn hộ)
  UNITS_BY_TOWER  số căn từng tháp theo tầng
  UNIT_PRICE_ROWS các dòng đơn giá có trong nguồn (mã, giá trị, ô nguồn)

Nguyên tắc: giá trị bản trích không có thì để `None  # CHƯA CÓ NGUỒN` và ghi vào danh sách cuối tệp,
KHÔNG bịa. Nhóm mặt bằng lấy theo cột KIẾN TRÚC của Excel, đánh dấu cần người soát theo bản vẽ cơ điện;
nhóm cơ điện không có trong Excel nên không được đoán.

Đối chiếu: `compare_with_hand(draft, hand)` so bản nháp với số liệu đang gõ tay (`HandCoded`, lấy từ
`Project` bằng `hand_from_project`) và trả từng chỗ khác kèm ô nguồn. Không sửa bên nào.
"""
from __future__ import annotations

import dataclasses
import json
import math
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import PureWindowsPath
from typing import Any, Callable, Mapping, Sequence

from .extract_excel import format_number_vn, is_number, normalize_text
from .project import AreaSpec, BlockRow, FloorRow, Project, UnitPriceSpec

NO_SOURCE_MARK = "CHƯA CÓ NGUỒN"
PLAN_REVIEW_NOTE = "NHÓM THEO CỘT KIẾN TRÚC của Excel, cần người soát theo bản vẽ cơ điện"
PLAN_LINE_NOTE = "NHÓM KT, cần soát theo bản vẽ cơ điện"  # bản ngắn cho chú thích từng dòng
SUB_AREA_FIELDS = ("dt_tmdv", "dt_can_ho", "dt_pccc")
SUB_AREA_LABELS = ("TMDV", "căn hộ", "PCCC")
# Khối của dataclass `Project` mà bản nháp đã phủ (một phần); phần còn lại phải gõ tay.
COVERED_PROJECT_FIELDS = frozenset({"area", "unit_price"})
COVERED_AREA_FIELDS = frozenset({"floors", "blocks", "tower_block", "tower_names", "units_by_tower"})

FAM_AREA, FAM_SUB, FAM_UNITS, FAM_TOWER = "m2_san", "dt_thanh_phan", "so_can_tang", "so_can_thap"
FAM_SHAPE, FAM_PLAN, FAM_PRICE = "danh_sach", "nhom_mat_bang", "don_gia"
FAMILY_TITLES = {
    FAM_AREA: "m² sàn từng tầng",
    FAM_SUB: "3 diện tích thành phần (TMDV, căn hộ, PCCC)",
    FAM_UNITS: "số căn từng tầng",
    FAM_TOWER: "số căn từng tháp (theo tầng và tổng)",
    FAM_SHAPE: "danh sách tầng, khối, tháp",
    FAM_PLAN: "nhóm mặt bằng (nguồn: cột KIẾN TRÚC; gõ tay: theo bản vẽ cơ điện)",
    FAM_PRICE: "đơn giá",
}


class DraftError(Exception):
    """Lỗi sinh nháp: bản trích hay khai báo nguồn thiếu bảng chính. Thông điệp nêu khoá thiếu."""


# ---------------------------------------------------------------------------
# Mô hình dữ liệu của bản nháp
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class CellRef:
    """Ô nguồn: tệp, sheet, địa chỉ ô (hoặc dải ô)."""

    tep: str
    sheet: str
    o: str

    @property
    def file_name(self) -> str:
        return PureWindowsPath(self.tep).name

    def label(self) -> str:
        return f"{self.file_name} · {self.sheet}!{self.o}"


@dataclass(frozen=True)
class SourceFile:
    id: str
    tep: str
    sha256: str
    size: int


@dataclass(frozen=True)
class DraftFloor:
    """Một tầng có diện tích sàn. `refs` là (trường -> ô nguồn), ô trống thì None."""

    name: str
    block: str | None
    plan_kt: str | None
    plan_kc: str | None
    sub_areas: tuple[float | None, float | None, float | None]
    total: float
    units: float | None
    row: int
    refs: tuple[tuple[str, CellRef | None], ...]

    def ref(self, key: str) -> CellRef | None:
        return next((r for k, r in self.refs if k == key), None)


@dataclass(frozen=True)
class DraftTowerUnits:
    """Số căn từng tháp của một tầng (theo thứ tự `tower_names`)."""

    floor: str
    counts: tuple[float | None, ...]
    refs: tuple[CellRef | None, ...]
    name_ref: CellRef | None


@dataclass(frozen=True)
class DraftBlock:
    name: str
    plan_count: int
    floor_names: tuple[str, ...]
    first_ref: CellRef | None = None  # ô Khối của tầng đầu và tầng cuối trong khối (để chú thích nguồn)
    last_ref: CellRef | None = None


@dataclass(frozen=True)
class DraftPrice:
    """Một dòng đơn giá lấy từ nguồn. `value` None khi nguồn không có hoặc có nhiều giá trị (người chọn)."""

    code: str
    value: float | None
    label: str | None
    source: CellRef | None
    how: str
    required: bool


@dataclass(frozen=True)
class Gap:
    """Một chỗ bản trích không có hoặc không chắc: ghi cuối tệp nháp."""

    where: str
    what: str
    why: str

    def text(self) -> str:
        return f"{self.where}: {self.what} — {self.why}"


@dataclass(frozen=True)
class ProjectDraft:
    code: str
    sources: tuple[SourceFile, ...]
    floors: tuple[DraftFloor, ...]
    blocks: tuple[DraftBlock, ...]
    tower_block: str | None
    tower_names: tuple[str, ...]
    tower_units: tuple[DraftTowerUnits, ...]
    prices: tuple[DraftPrice, ...]
    gaps: tuple[Gap, ...]
    tower_block_ref: CellRef | None = None


# ---------------------------------------------------------------------------
# Đọc bản trích
# ---------------------------------------------------------------------------
def _entry_value(entry: Mapping[str, Any] | None) -> Any:
    return None if entry is None else entry.get("gia_tri")


def _cell_ref(entry: Mapping[str, Any] | None) -> CellRef | None:
    if entry is None:
        return None
    n = entry["nguon"]
    return CellRef(n["tep"], n["sheet"], n["o"])


def _table(trich: Mapping[str, Any], key: str) -> Mapping[str, Any]:
    tables = trich.get("bang", {})
    if key not in tables:
        raise DraftError(f"trich.json không có bảng '{key}' (các bảng có: {sorted(tables)})")
    return tables[key]["du_lieu"]


def plan_key(text: Any) -> tuple[frozenset[str], frozenset[str]]:
    """Khoá so sánh nhóm mặt bằng: các số tầng và các chữ còn lại, bỏ ngoặc, hoa thường, chữ đệm.

    "TẦNG ĐIỂN HÌNH 8, 11" và "Tầng 8, 11" cùng khoá; "MẶT BẰNG TẦNG HẦM 3" và "Hầm 3" cùng khoá;
    "TẦNG 15" khác "Tầng 15, 18, 19, 22"."""
    plain = normalize_text(re.sub(r"\([^)]*\)", " ", "" if text is None else str(text)))
    noise = {"mặt", "bằng", "tầng", "điển", "hình"}
    numbers = frozenset(re.findall(r"\d+", plain))
    words = frozenset(w for w in re.findall(r"[^\W\d_]+", plain) if w not in noise)
    return numbers, words


# ---------------------------------------------------------------------------
# Bảng tầng
# ---------------------------------------------------------------------------
def _pick_units(row: Mapping[str, Any], mix_row: Mapping[str, Any] | None) -> tuple[float | None, CellRef | None, str]:
    """(số căn, ô nguồn, mô tả lệch). Ưu tiên cột Số căn của bảng diện tích, rồi cột Tổng của sheet cơ cấu căn hộ."""
    own, mix_total = row.get("so_can"), (mix_row or {}).get("tong")
    own_v, mix_v = _entry_value(own), _entry_value(mix_total)
    if is_number(own_v):
        conflict = ""
        if is_number(mix_v) and not math.isclose(own_v, mix_v):
            conflict = f"cột Số căn {format_number_vn(own_v)} ({_cell_ref(own).label()}) ≠ " \
                       f"sheet cơ cấu căn hộ {format_number_vn(mix_v)} ({_cell_ref(mix_total).label()})"
        return own_v, _cell_ref(own), conflict
    if is_number(mix_v):
        return mix_v, _cell_ref(mix_total), ""
    return None, None, ""


def _floor_refs(row: Mapping[str, Any], units_ref: CellRef | None) -> tuple[tuple[str, CellRef | None], ...]:
    keys = ("ten", "khoi", "mat_bang_kt", "mat_bang_kc", *SUB_AREA_FIELDS, "dt_san")
    return tuple((k, _cell_ref(row.get(k))) for k in keys) + (("so_can", units_ref),)


def _build_floors(area: Mapping[str, Any], mix_by_name: Mapping[str, Mapping[str, Any]], gaps: list[Gap]) -> tuple[DraftFloor, ...]:
    floors: list[DraftFloor] = []
    skipped: list[str] = []
    no_units: list[str] = []
    no_plan: list[str] = []
    no_block: list[str] = []
    sub_missing: list[str] = []
    conflicts: list[str] = []
    for row in area["tang"]:
        name = _entry_value(row["ten"])
        total = _entry_value(row.get("dt_san"))
        if not is_number(total):
            skipped.append(f"'{name}' (dòng {row['dong']}, ô tên {_cell_ref(row['ten']).o})")
            continue
        units, units_ref, conflict = _pick_units(row, mix_by_name.get(normalize_text(name)))
        subs = tuple(_entry_value(row.get(k)) for k in SUB_AREA_FIELDS)
        plan_kt, plan_kc, block = (_entry_value(row.get(k)) for k in ("mat_bang_kt", "mat_bang_kc", "khoi"))
        if units is None:
            no_units.append(name)
        if conflict:
            conflicts.append(f"'{name}': {conflict}")
        if plan_kt is None:
            no_plan.append(name)
        if block is None:
            no_block.append(name)
        sub_missing += [f"'{name}': {k} (ô trống ở dòng {row['dong']})" for k, v in zip(SUB_AREA_FIELDS, subs) if v is None]
        floors.append(DraftFloor(name, block, plan_kt, plan_kc, subs, total, units, row["dong"], _floor_refs(row, units_ref)))
    if skipped:
        gaps.append(Gap("FLOORS", "; ".join(skipped), "không có diện tích sàn (ô trống) nên KHÔNG đưa vào FLOORS"))
    if no_units:
        gaps.append(Gap("FLOORS.units", f"{len(no_units)} tầng ({', '.join(no_units)})",
                        "không có số căn ở cột Số căn của bảng diện tích lẫn sheet cơ cấu căn hộ — để None"))
    if conflicts:
        gaps.append(Gap("FLOORS.units", "; ".join(conflicts), "hai nguồn lệch nhau — lấy cột Số căn của bảng diện tích, cần người xác nhận"))
    if sub_missing:
        gaps.append(Gap("FLOORS.sub_areas", "; ".join(sub_missing), "diện tích thành phần trống — để None"))
    if no_block:
        gaps.append(Gap("FLOORS.block", f"{len(no_block)} tầng ({', '.join(no_block)})", "ô Khối trống — để None"))
    if no_plan:
        gaps.append(Gap("FLOORS.mep_plan", f"{len(no_plan)} tầng ({', '.join(no_plan)})", "ô nhóm mặt bằng kiến trúc trống hoặc nguồn không có cột — để None"))
    gaps.append(Gap("FLOORS.mep_plan", f"{len(floors)} tầng", f"{PLAN_REVIEW_NOTE}; nhóm cơ điện không có trong Excel nên không đoán"))
    return tuple(floors)


def _build_blocks(floors: Sequence[DraftFloor]) -> tuple[DraftBlock, ...]:
    by_block: dict[str, list[DraftFloor]] = {}
    for f in floors:
        if f.block is not None:
            by_block.setdefault(f.block, []).append(f)
    return tuple(DraftBlock(name, len({plan_key(f.plan_kt) for f in members if f.plan_kt is not None}), tuple(f.name for f in members),
                            members[0].ref("khoi"), members[-1].ref("khoi"))
                 for name, members in by_block.items())


# ---------------------------------------------------------------------------
# Số căn từng tháp
# ---------------------------------------------------------------------------
def _tower_names(mix: Mapping[str, Any]) -> tuple[str, ...]:
    total_row = (mix.get("tong") or {}).get("thap")
    if total_row:
        return tuple(total_row)
    return tuple(mix["tang"][0]["thap"]) if mix.get("tang") else ()


def _build_tower_units(mix: Mapping[str, Any], names: Sequence[str], gaps: list[Gap]) -> tuple[DraftTowerUnits, ...]:
    out: list[DraftTowerUnits] = []
    for row in mix["tang"]:
        cells = [row["thap"].get(k) for k in names]
        counts = tuple(_entry_value(c) for c in cells)
        floor = _entry_value(row["ten"])
        blanks = [f"tháp {k} (ô trống ở dòng {row['dong']})" for k, v in zip(names, counts) if v is None]
        if blanks:
            gaps.append(Gap("UNITS_BY_TOWER", f"'{floor}' · {', '.join(blanks)}", "ô số căn trống — để None"))
        total = _entry_value(row.get("tong"))
        if all(is_number(c) for c in counts) and is_number(total) and not math.isclose(sum(counts), total):
            gaps.append(Gap("UNITS_BY_TOWER", f"'{floor}': cộng các tháp {format_number_vn(sum(counts))} ≠ cột Tổng {format_number_vn(total)}",
                            "sheet cơ cấu căn hộ tự mâu thuẫn — cần người soát"))
        out.append(DraftTowerUnits(floor, counts, tuple(_cell_ref(c) for c in cells), _cell_ref(row["ten"])))
    return tuple(out)


def _tower_block(floors: Sequence[DraftFloor], tower_units: Sequence[DraftTowerUnits], gaps: list[Gap]) -> tuple[str | None, CellRef | None]:
    by_name = {normalize_text(f.name): f for f in floors}
    unknown = [tu.floor for tu in tower_units if normalize_text(tu.floor) not in by_name]
    if unknown:
        gaps.append(Gap("UNITS_BY_TOWER", f"{len(unknown)} tầng ({', '.join(map(str, unknown))})",
                        "có ở sheet cơ cấu căn hộ nhưng không có (hoặc không có diện tích) ở bảng tầng — vẫn ghi theo tên ở sheet cơ cấu căn hộ"))
    blocks = Counter(by_name[normalize_text(tu.floor)].block for tu in tower_units
                     if normalize_text(tu.floor) in by_name and by_name[normalize_text(tu.floor)].block)
    if not blocks:
        gaps.append(Gap("TOWER_BLOCK", "khối có tầng tháp", "không tầng nào của sheet cơ cấu căn hộ khớp bảng tầng — để None"))
        return None, None
    if len(blocks) > 1:
        gaps.append(Gap("TOWER_BLOCK", f"các tầng tháp nằm ở {len(blocks)} khối ({dict(blocks)})", "lấy khối nhiều tầng nhất, cần người xác nhận"))
    chosen = blocks.most_common(1)[0][0]
    first = next(by_name[normalize_text(tu.floor)] for tu in tower_units
                 if normalize_text(tu.floor) in by_name and by_name[normalize_text(tu.floor)].block == chosen)
    return chosen, first.ref("khoi")


# ---------------------------------------------------------------------------
# Đơn giá: ánh xạ "lay" (cùng ngôn ngữ với doi_chieu_go_tay.don_gia của scripts/kiem_trich.py)
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class _Found:
    value: float | None
    label: str | None
    source: CellRef | None
    how: str


def _distinct_numbers(values: Sequence[float]) -> list[float]:
    out: list[float] = []
    for v in values:
        if not any(math.isclose(v, w, rel_tol=1e-9, abs_tol=1e-9) for w in out):
            out.append(v)
    return out


def _find_single(trich: Mapping[str, Any], main: Mapping[str, Any], lay: Mapping[str, Any]) -> _Found:
    entry = _table(trich, lay["bang"]).get(lay["khoa"])
    if entry is None:
        raise DraftError(f"bảng {lay['bang']} không có mục '{lay['khoa']}'")
    return _Found(entry["gia_tri"], entry.get("nhan"), _cell_ref(entry), f"ô đơn lẻ '{lay['khoa']}' của {lay['bang']}")


def _find_type_count(trich: Mapping[str, Any], main: Mapping[str, Any], lay: Mapping[str, Any]) -> _Found:
    mix = _table(trich, main["can_ho"])
    types = mix["loai_can"]
    if not types or not mix["tang"]:
        raise DraftError("sheet cơ cấu căn hộ không có cột loại căn")
    first = _cell_ref(mix["tang"][0]["ten"])
    h = mix["dong_tieu_de"]
    ref = CellRef(first.tep, first.sheet, f"{types[0]['cot']}{h}:{types[-1]['cot']}{h}")
    return _Found(len(types), None, ref, f"đếm {len(types)} cột loại căn ở dòng tiêu đề của sheet cơ cấu căn hộ")


def _find_tier(trich: Mapping[str, Any], main: Mapping[str, Any], lay: Mapping[str, Any]) -> _Found:
    tier = next((t for t in _table(trich, lay["bang"])["bac"] if t["bac"] == lay["bac"]), None)
    if tier is None:
        raise DraftError(f"bảng {lay['bang']} không có bậc {lay['bac']}")
    cells = [(g["nhom"], g["gia"][lay["truong"]]) for g in tier["nhom_chi_tiet"] if lay["truong"] in g["gia"]]
    if not cells:
        raise DraftError(f"bậc {lay['bac']} của {lay['bang']} không có giá '{lay['truong']}'")
    values = _distinct_numbers([c["gia_tri"] for _, c in cells])
    where = f"bậc {lay['bac']} của {lay['bang']}, trường {lay['truong']}"
    if len(values) > 1:
        return _Found(None, None, _cell_ref(cells[0][1]), f"{where}: nhiều giá trị khác nhau {[format_number_vn(v) for v in values]} — người chọn")
    return _Found(values[0], None, _cell_ref(cells[0][1]), f"{where}, nhóm {cells[0][0]} (+{len(cells) - 1} nhóm cùng giá)")


def _find_label_lines(trich: Mapping[str, Any], main: Mapping[str, Any], lay: Mapping[str, Any]) -> _Found:
    lines = [ln for ln in _table(trich, lay["bang"])["dong"] if ln["nhan"] == lay["nhan"] and ln["don_gia_hieu_luc"]]
    if not lines:
        raise DraftError(f"bảng {lay['bang']} không có dòng nào mang nhãn '{lay['nhan']}'")
    values = _distinct_numbers([ln["don_gia_hieu_luc"]["gia_tri"] for ln in lines])
    first = lines[0]
    how = f"dòng {first['dong']} nhãn {lay['nhan']} của {lay['bang']}"
    ref = CellRef(**{k: first["don_gia_hieu_luc"]["nguon"][k] for k in ("tep", "sheet", "o")})
    if len(values) > 1:
        return _Found(None, first["ten"]["gia_tri"], ref, f"{how}: nhiều giá trị khác nhau {[format_number_vn(v) for v in values]} — người chọn")
    if first["don_gia_hieu_luc"]["cach"] != "o_don_gia":
        how += " (đơn giá = thành tiền / số lượng, ô đơn giá trống)"
    return _Found(values[0], first["ten"]["gia_tri"], ref, how)


_PRICE_FINDERS: dict[str, Callable[[Mapping[str, Any], Mapping[str, Any], Mapping[str, Any]], _Found]] = {
    "don_le": _find_single,
    "tong": _find_single,
    "so_loai_can": _find_type_count,
    "bac": _find_tier,
    "gia_nhan": _find_label_lines,
}


def _resolve_price(trich: Mapping[str, Any], main: Mapping[str, Any], item: Mapping[str, Any]) -> DraftPrice:
    code, lay, required = item["khoa"], item["lay"], bool(item.get("bat_buoc", False))
    finder = _PRICE_FINDERS.get(lay.get("kieu", ""))
    if finder is None:
        return DraftPrice(code, None, None, None, f"kiểu lấy '{lay.get('kieu')}' chưa hỗ trợ ở bước sinh nháp", required)
    try:
        found = finder(trich, main, lay)
    except (DraftError, KeyError) as e:
        return DraftPrice(code, None, None, None, f"không lấy được từ bản trích: {e}", required)
    value, how = found.value, found.how
    if item.get("he_so") is not None and is_number(value):
        value, how = round(value * item["he_so"], 10), f"{how} x {item['he_so']}"
    return DraftPrice(code, value, found.label, found.source, how, required)


def _price_map(spec: Mapping[str, Any]) -> list[Mapping[str, Any]]:
    """Ánh xạ mã đơn giá -> nơi lấy: `sinh_du_an.don_gia` nếu có, không thì `doi_chieu_go_tay.don_gia` của cổng."""
    own = (spec.get("sinh_du_an") or {}).get("don_gia")
    if own is not None:
        return list(own)
    return list((spec.get("doi_chieu_go_tay") or {}).get("don_gia", []))


def _build_prices(trich: Mapping[str, Any], spec: Mapping[str, Any], gaps: list[Gap]) -> tuple[DraftPrice, ...]:
    main = spec.get("bang_chinh") or {}
    items = _price_map(spec)
    if not items:
        gaps.append(Gap("UNIT_PRICE_ROWS", "toàn bộ dòng đơn giá",
                        "khai báo nguồn không có ánh xạ mã đơn giá -> ô nguồn (sinh_du_an.don_gia hoặc doi_chieu_go_tay.don_gia) — gõ tay"))
        return ()
    prices = tuple(_resolve_price(trich, main, item) for item in items)
    for p in prices:
        if p.value is None:
            gaps.append(Gap(f"UNIT_PRICE_ROWS · {p.code}", "value", p.how))
    gaps.append(Gap("UNIT_PRICE_ROWS", f"name, unit, status của {len(prices)} dòng ({', '.join(p.code for p in prices)})",
                    "tên gọi, đơn vị, trạng thái (GIẢ ĐỊNH / đã chốt) do người viết và người chốt, không có trong Excel"))
    gaps.append(Gap("UNIT_PRICE_ROWS", "các dòng đơn giá ngoài ánh xạ (tổng, số gói, giảm trừ, tỷ lệ, ngưỡng kiểm...)", "không có trong bản trích — gõ tay"))
    return prices


# ---------------------------------------------------------------------------
# Dựng bản nháp
# ---------------------------------------------------------------------------
def _uncovered_fields() -> list[Gap]:
    project_rest = [f.name for f in dataclasses.fields(Project) if f.name not in COVERED_PROJECT_FIELDS]
    area_rest = [f.name for f in dataclasses.fields(AreaSpec) if f.name not in COVERED_AREA_FIELDS]
    price_rest = [f.name for f in dataclasses.fields(UnitPriceSpec) if f.name != "rows"]
    return [Gap("Project", ", ".join(project_rest), "không có trong bản trích Excel — gõ tay"),
            Gap("AreaSpec", ", ".join(area_rest), "chữ và ghi chú do người viết — gõ tay"),
            Gap("UnitPriceSpec", ", ".join(price_rest), "chữ, dòng kiểm và trạng thái chốt do người viết — gõ tay")]


def build_draft(trich: Mapping[str, Any], spec: Mapping[str, Any]) -> ProjectDraft:
    """Sinh bản nháp từ `trich.json` (dict) và khai báo nguồn (dict, chứa `bang_chinh`). Không đọc Excel."""
    main = spec.get("bang_chinh") or {}
    if not main.get("dien_tich"):
        raise DraftError("khai báo nguồn thiếu bang_chinh.dien_tich: không biết bảng nào là bảng diện tích theo tầng")
    area = _table(trich, main["dien_tich"])
    mix = _table(trich, main["can_ho"]) if main.get("can_ho") else None
    gaps: list[Gap] = []
    if mix is None:
        gaps.append(Gap("UNITS_BY_TOWER", "số căn từng tháp", "khai báo nguồn không có bang_chinh.can_ho — gõ tay"))
    mix_by_name = {normalize_text(_entry_value(r["ten"])): r for r in mix["tang"]} if mix else {}
    floors = _build_floors(area, mix_by_name, gaps)
    names = _tower_names(mix) if mix else ()
    tower_units = _build_tower_units(mix, names, gaps) if mix else ()
    tower_block, tower_block_ref = _tower_block(floors, tower_units, gaps) if mix else (None, None)
    prices = _build_prices(trich, spec, gaps)
    sources = tuple(SourceFile(s["id"], s["tep"], s["sha256"], s["kich_thuoc"]) for s in trich.get("tep_nguon", []))
    return ProjectDraft(str(trich.get("ma_du_an") or spec.get("ma_du_an") or ""), sources, floors, _build_blocks(floors), tower_block,
                        names, tower_units, prices, tuple(gaps + _uncovered_fields()), tower_block_ref)


# ---------------------------------------------------------------------------
# Viết tệp Python nháp
# ---------------------------------------------------------------------------
def _lit(value: Any) -> str:
    """Chữ Python của một giá trị: số nguyên giữ nguyên, số thực nguyên bỏ phần .0, chuỗi theo JSON (an toàn với ký tự lạ)."""
    if value is None:
        return "None"
    if isinstance(value, bool):
        return repr(value)
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        return str(int(value)) if value.is_integer() else repr(value)
    return json.dumps(str(value), ensure_ascii=False)


def _tuple_lit(values: Sequence[Any]) -> str:
    """Chữ Python của một tuple: `(a, b)`, một phần tử thì `(a,)`, rỗng thì `()`."""
    return "(" + ", ".join(_lit(v) for v in values) + ("," if len(values) == 1 else "") + ")"


def _note(text: Any) -> str:
    """Chú thích một dòng: gộp mọi khoảng trắng và xuống dòng."""
    return " ".join(str(text).split())


def _refs_text(items: Sequence[tuple[str, CellRef | None]]) -> str:
    """`<tệp> · <sheet>!<ô> (nhãn), <ô> (nhãn)`; nhiều sheet thì nối bằng ` ; `."""
    groups: dict[tuple[str, str], list[str]] = {}
    for tag, ref in items:
        if ref is not None:
            groups.setdefault((ref.tep, ref.sheet), []).append(f"{ref.o} ({tag})" if tag else ref.o)
    return " ; ".join(f"{PureWindowsPath(tep).name} · {sheet}!" + ", ".join(cells) for (tep, sheet), cells in groups.items())


def _comment(*parts: str) -> str:
    text = " · ".join(_note(p) for p in parts if p)
    return f"  # {text}" if text else ""


def _field_line(indent: str, literal: str, *parts: str) -> str:
    return f"{indent}{literal},{_comment(*parts)}"


def _block_ref_text(b: DraftBlock) -> str:
    if b.first_ref is None or b.last_ref is None:
        return ""
    if b.first_ref.o == b.last_ref.o:
        return b.first_ref.label()
    return f"{b.first_ref.label()} .. {b.last_ref.o}"


def _tower_names_text(draft: ProjectDraft) -> str:
    """Tiêu đề cột Tháp ...: suy ra cột từ ô số căn của dòng đầu (cùng cột với tiêu đề)."""
    first = next((tu for tu in draft.tower_units if all(r is not None for r in tu.refs)), None)
    if first is None:
        return NO_SOURCE_MARK
    letters = ", ".join(f"{re.match(r'[A-Z]+', r.o).group(0)} ({name})" for name, r in zip(draft.tower_names, first.refs))
    ref = first.refs[0]
    return f"cột {letters} của {ref.file_name} · {ref.sheet} (tiêu đề cột Tháp ...)"


def _render_floor(f: DraftFloor) -> list[str]:
    ind = "        "
    subs = f.sub_areas
    sub_text = _tuple_lit(subs)
    sub_note = _refs_text([(lab, f.ref(k)) for k, lab in zip(SUB_AREA_FIELDS, SUB_AREA_LABELS)])
    sub_missing = [lab for v, lab in zip(subs, SUB_AREA_LABELS) if v is None]
    units_note = _refs_text([("", f.ref("so_can"))]) if f.units is not None else f"{NO_SOURCE_MARK}: không có số căn ở nguồn"
    plan_note = _refs_text([("", f.ref("mat_bang_kt"))]) if f.plan_kt is not None else NO_SOURCE_MARK
    plan_kc = f.ref("mat_bang_kc")
    block_note = _refs_text([("", f.ref("khoi"))]) if f.block is not None else NO_SOURCE_MARK
    return ["    FloorRow(",
            _field_line(ind, _lit(f.name), _refs_text([("", f.ref("ten"))])),
            _field_line(ind, _lit(f.block), block_note),
            _field_line(ind, _lit(f.plan_kt), plan_note, PLAN_LINE_NOTE,
                        f"cột KC {_lit(f.plan_kc)} ({plan_kc.o})" if f.plan_kc is not None and plan_kc is not None else ""),
            _field_line(ind, sub_text, sub_note, f"{NO_SOURCE_MARK}: {', '.join(sub_missing)}" if sub_missing else ""),
            _field_line(ind, _lit(f.total), _refs_text([("", f.ref("dt_san"))])),
            _field_line(ind, _lit(f.units), units_note),
            "    ),"]


def _render_price(p: DraftPrice) -> list[str]:
    ind = "        "
    cell = _refs_text([("", p.source)]) if p.source is not None else ""
    label = f"nhãn Excel: {_lit(p.label)}" if p.label else ""
    source_lit = _lit(cell) if p.source is not None else "None"
    return ["    UnitPriceRow(",
            _field_line(ind, f"code={_lit(p.code)}"),
            _field_line(ind, "name=None", f"{NO_SOURCE_MARK} (tên gọi do người viết)", label),
            _field_line(ind, f"value={_lit(p.value)}", cell if p.value is not None else f"{NO_SOURCE_MARK}: {p.how}", p.how if p.value is not None else ""),
            _field_line(ind, "unit=None", f"{NO_SOURCE_MARK} (đơn vị do người viết)"),
            _field_line(ind, f"source={source_lit}", "" if p.source is not None else NO_SOURCE_MARK),
            _field_line(ind, "status=None", f"{NO_SOURCE_MARK} (người chốt: GIẢ ĐỊNH hay đã chốt)"),
            "    ),"]


def _render_header(draft: ProjectDraft) -> list[str]:
    code = _note(draft.code).replace('"', "'").replace("\\", "/")
    return ['# -*- coding: utf-8 -*-',
            f'"""NHÁP số liệu dự án {code} — SINH TỰ ĐỘNG từ bản trích Excel (scripts/sinh_du_an.py). KHÔNG phải du_an/{code}.py.',
            "",
            "Mỗi giá trị kèm chú thích nguồn `# <tệp> · <sheet>!<ô>`. Giá trị bản trích không có thì để",
            f"`None  # {NO_SOURCE_MARK}` (không bịa) và được liệt kê ở cuối tệp (NO_SOURCE).",
            "Nhóm mặt bằng (mep_plan) lấy theo cột KIẾN TRÚC của Excel — cần người soát theo bản vẽ CƠ ĐIỆN; nhóm cơ điện không có",
            "trong Excel nên không được đoán. Tên tệp nguồn, đường dẫn và sha256: xem SOURCE_FILES.",
            '"""',
            "from lp_baogia.project import BlockRow, FloorRow, UnitPriceRow",
            ""]


def render_module(draft: ProjectDraft) -> str:
    """Nội dung tệp Python nháp (UTF-8). Cùng đầu vào cho ra cùng byte (không ghi giờ)."""
    out = _render_header(draft)
    out += ["SOURCE_FILES = ("]
    out += [f"    ({_lit(s.id)}, {_lit(s.tep)}, {_lit(s.sha256)}, {_lit(s.size)})," for s in draft.sources]
    out += [")", f'PLAN_GROUP_BASIS = "mat_bang_kt"  # nhóm mặt bằng lấy theo cột kiến trúc; {PLAN_REVIEW_NOTE}', ""]
    out += ["FLOORS = ("]
    for f in draft.floors:
        out += _render_floor(f)
    out += [")", "", "BLOCKS = ("]
    out += [_field_line("    ", f"BlockRow({_lit(b.name)}, {_lit(b.plan_count)})", _block_ref_text(b),
                        f"{len(b.floor_names)} tầng; số nhóm mặt bằng đếm theo cột kiến trúc, cần soát") for b in draft.blocks]
    tower_block_note = _refs_text([("", draft.tower_block_ref)]) if draft.tower_block is not None else NO_SOURCE_MARK
    out += [")", f"TOWER_BLOCK = {_lit(draft.tower_block)}" + _comment(tower_block_note, "khối của các tầng có dòng ở sheet cơ cấu căn hộ"),
            f"TOWER_NAMES = {_tuple_lit(draft.tower_names)}" + _comment(_tower_names_text(draft)), ""]
    out += ["UNITS_BY_TOWER = {"]
    for tu in draft.tower_units:
        blank = [name for name, c in zip(draft.tower_names, tu.counts) if c is None]
        out.append(f"    {_lit(tu.floor)}: {_tuple_lit(tu.counts)},"
                   + _comment(_refs_text([(name, ref) for name, ref in zip(draft.tower_names, tu.refs)]),
                              f"{NO_SOURCE_MARK}: tháp {', '.join(blank)}" if blank else ""))
    out += ["}", "", "UNIT_PRICE_ROWS = ("]
    for p in draft.prices:
        out += _render_price(p)
    out += [")", "", "# " + "=" * 100, f"# CHỖ {NO_SOURCE_MARK} HOẶC KHÔNG CHẮC — {len(draft.gaps)} mục; người làm phải xử lý hoặc gõ tay", "# " + "=" * 100, "NO_SOURCE = ("]
    out += [f"    {_lit(g.text())}," for g in draft.gaps]
    out += [")"]
    return "\n".join(out) + "\n"


# ---------------------------------------------------------------------------
# Số liệu đang gõ tay và đối chiếu
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class HandCoded:
    """Phần số liệu của `du_an/<mã>.py` mà bản nháp so được."""

    floors: tuple[FloorRow, ...]
    units_by_tower: Mapping[str, tuple[int, ...]]
    tower_names: tuple[str, ...]
    tower_block: str
    blocks: tuple[BlockRow, ...]
    prices: Mapping[str, float | str]


def hand_from_project(project: Project) -> HandCoded:
    area = project.area
    return HandCoded(tuple(area.floors), dict(area.units_by_tower), tuple(area.tower_names), area.tower_block, tuple(area.blocks),
                     {r.code: r.value for r in project.unit_price.rows})


@dataclass(frozen=True)
class Check:
    """Một phép so. `hard` False là chỗ lệch dự kiến, chỉ báo CHÚ Ý (nhóm mặt bằng, giá không bắt buộc)."""

    family: str
    where: str
    field: str
    hand: Any
    draft: Any
    equal: bool
    source: str
    hard: bool = True
    extra: str = ""


@dataclass(frozen=True)
class CompareReport:
    checks: tuple[Check, ...]
    notes: tuple[str, ...]

    @property
    def diffs(self) -> tuple[Check, ...]:
        return tuple(c for c in self.checks if not c.equal)

    @property
    def hard_diffs(self) -> tuple[Check, ...]:
        return tuple(c for c in self.diffs if c.hard)

    def count(self, family: str) -> tuple[int, int]:
        """(số phép so, số khác) của một nhóm."""
        mine = [c for c in self.checks if c.family == family]
        return len(mine), sum(1 for c in mine if not c.equal)


def _same_number(a: Any, b: Any) -> bool:
    if a is None or b is None:
        return a is None and b is None
    return math.isclose(float(a), float(b), rel_tol=1e-9, abs_tol=1e-9)


def _same_count(a: Any, b: Any) -> bool:
    """Số căn: trống và 0 cùng nghĩa 'không có căn'."""
    return _same_number(0 if a is None else a, 0 if b is None else b)


def _src(ref: CellRef | None) -> str:
    return "(nguồn không có ô)" if ref is None else ref.label()


def _compare_floors(draft: ProjectDraft, hand: HandCoded) -> tuple[list[Check], list[str]]:
    hand_by = {normalize_text(f.name): f for f in hand.floors}
    draft_by = {normalize_text(f.name): f for f in draft.floors}
    checks = [Check(FAM_SHAPE, "toàn bộ", "số tầng", len(hand.floors), len(draft.floors), len(hand.floors) == len(draft.floors), "đếm FLOORS hai bên")]
    notes: list[str] = []
    for key, hf in hand_by.items():
        if key not in draft_by:
            checks.append(Check(FAM_SHAPE, hf.name, "tầng", "có ở gõ tay", "không có trong nguồn", False, "(không có ô)"))
    for key, df in draft_by.items():
        if key not in hand_by:
            checks.append(Check(FAM_SHAPE, df.name, "tầng", "không có ở gõ tay", "có trong nguồn", False, _src(df.ref("ten"))))
    zero_notes: list[str] = []
    for key, hf in hand_by.items():
        df = draft_by.get(key)
        if df is None:
            continue
        checks.append(Check(FAM_SHAPE, hf.name, "khối", hf.block, df.block, normalize_text(hf.block) == normalize_text(df.block or ""), _src(df.ref("khoi"))))
        checks.append(Check(FAM_AREA, hf.name, "total (m² sàn)", hf.total, df.total, _same_number(hf.total, df.total), _src(df.ref("dt_san"))))
        for i, (field, label) in enumerate(zip(SUB_AREA_FIELDS, SUB_AREA_LABELS)):
            hv = hf.sub_areas[i] if i < len(hf.sub_areas) else None
            checks.append(Check(FAM_SUB, hf.name, f"{field} ({label})", hv, df.sub_areas[i], _same_number(hv, df.sub_areas[i]), _src(df.ref(field))))
        checks.append(Check(FAM_UNITS, hf.name, "units (số căn)", hf.units, df.units, _same_count(hf.units, df.units), _src(df.ref("so_can"))))
        if hf.units is None and df.units == 0:
            zero_notes.append(hf.name)
        kc = f"cột kết cấu {_lit(df.plan_kc)} ({_src(df.ref('mat_bang_kc'))})" if df.plan_kc is not None else ""
        checks.append(Check(FAM_PLAN, hf.name, "mep_plan", hf.mep_plan, df.plan_kt, plan_key(hf.mep_plan) == plan_key(df.plan_kt),
                            _src(df.ref("mat_bang_kt")), hard=False, extra=kc))
    if zero_notes:
        notes.append(f"số căn: {len(zero_notes)} tầng gõ tay để None còn nguồn ghi 0 ({', '.join(zero_notes)}) — coi là cùng nghĩa 'không có căn', không tính là khác")
    notes.append(f"tổng m² sàn: gõ tay {format_number_vn(sum(f.total for f in hand.floors))} · nguồn {format_number_vn(sum(f.total for f in draft.floors))}")
    notes.append(f"tổng số căn (cột units): gõ tay {format_number_vn(sum(f.units or 0 for f in hand.floors))} · nguồn {format_number_vn(sum(f.units or 0 for f in draft.floors))}")
    return checks, notes


def _tower_total_source(draft: ProjectDraft, index: int) -> str:
    ref = next((tu.refs[index] for tu in draft.tower_units if index < len(tu.refs) and tu.refs[index] is not None), None)
    if ref is None:
        return "(nguồn không có ô)"
    col = re.match(r"[A-Z]+", ref.o)
    return f"cộng cột {col.group(0) if col else ref.o} của {ref.file_name} · {ref.sheet}"


def _compare_towers(draft: ProjectDraft, hand: HandCoded) -> tuple[list[Check], list[str]]:
    hand_by = {normalize_text(k): (k, v) for k, v in hand.units_by_tower.items()}
    draft_by = {normalize_text(tu.floor): tu for tu in draft.tower_units}
    checks = [Check(FAM_SHAPE, "tháp", "tên các tháp (tower_names)", list(hand.tower_names), list(draft.tower_names),
                    tuple(hand.tower_names) == tuple(draft.tower_names), "tiêu đề cột Tháp ... của sheet cơ cấu căn hộ"),
              Check(FAM_SHAPE, "tháp", "khối có tầng tháp (tower_block)", hand.tower_block, draft.tower_block,
                    normalize_text(hand.tower_block) == normalize_text(draft.tower_block or ""), "khối của các tầng có dòng ở sheet cơ cấu căn hộ")]
    for key, (name, _) in hand_by.items():
        if key not in draft_by:
            checks.append(Check(FAM_TOWER, name, "dòng số căn từng tháp", "có ở gõ tay", "không có trong nguồn", False, "(không có ô)"))
    for key, tu in draft_by.items():
        if key not in hand_by:
            checks.append(Check(FAM_TOWER, str(tu.floor), "dòng số căn từng tháp", "không có ở gõ tay", "có trong nguồn", False, _src(tu.name_ref)))
    for key, (name, counts) in hand_by.items():
        tu = draft_by.get(key)
        if tu is None:
            continue
        for i, tower in enumerate(draft.tower_names):
            hv = counts[i] if i < len(counts) else None
            checks.append(Check(FAM_TOWER, name, f"số căn tháp {tower}", hv, tu.counts[i], _same_count(hv, tu.counts[i]), _src(tu.refs[i])))
    notes: list[str] = []
    for i, tower in enumerate(draft.tower_names):
        hand_sum = sum((v[i] if i < len(v) else 0) or 0 for v in hand.units_by_tower.values())
        draft_sum = sum(tu.counts[i] or 0 for tu in draft.tower_units)
        checks.append(Check(FAM_TOWER, f"tháp {tower}", "tổng số căn", hand_sum, draft_sum, _same_number(hand_sum, draft_sum), _tower_total_source(draft, i)))
    return checks, notes


def _compare_blocks(draft: ProjectDraft, hand: HandCoded) -> list[Check]:
    hand_names, draft_names = [b.name for b in hand.blocks], [b.name for b in draft.blocks]
    checks = [Check(FAM_SHAPE, "khối", "tên các khối (BLOCKS)", hand_names, draft_names, hand_names == draft_names, "cột Khối của bảng tầng")]
    draft_by = {normalize_text(b.name): b for b in draft.blocks}
    for hb in hand.blocks:
        db = draft_by.get(normalize_text(hb.name))
        if db is not None:
            checks.append(Check(FAM_PLAN, hb.name, "số nhóm mặt bằng của khối (plan_count)", hb.plan_count, db.plan_count, hb.plan_count == db.plan_count,
                                f"đếm nhóm khác nhau ở cột kiến trúc trên {len(db.floor_names)} tầng", hard=False))
    return checks


def _compare_prices(draft: ProjectDraft, hand: HandCoded) -> tuple[list[Check], list[str]]:
    checks: list[Check] = []
    notes: list[str] = []
    for p in draft.prices:
        hv = hand.prices.get(p.code)
        if hv is None:
            notes.append(f"đơn giá {p.code}: bản gõ tay không có dòng này")
        elif isinstance(hv, str):
            notes.append(f"đơn giá {p.code}: bản gõ tay là công thức ({hv[:30]}...) — không so")
        elif p.value is None:
            notes.append(f"đơn giá {p.code}: nguồn không cho ra một giá trị duy nhất ({p.how}) — không so")
        else:
            checks.append(Check(FAM_PRICE, p.code, "value", hv, p.value, _same_number(hv, p.value), f"{_src(p.source)} ({p.how})", hard=p.required))
    return checks, notes


def compare_with_hand(draft: ProjectDraft, hand: HandCoded) -> CompareReport:
    """So bản nháp với số liệu gõ tay, từng phép so một. Không sửa bên nào."""
    floor_checks, floor_notes = _compare_floors(draft, hand)
    tower_checks, tower_notes = _compare_towers(draft, hand)
    price_checks, price_notes = _compare_prices(draft, hand)
    return CompareReport(tuple(floor_checks + tower_checks + _compare_blocks(draft, hand) + price_checks),
                         tuple(floor_notes + tower_notes + price_notes))


def _shown(value: Any) -> str:
    if value is None:
        return "(trống)"
    if isinstance(value, (list, tuple)):
        return "[" + ", ".join(_shown(v) for v in value) + "]"
    if is_number(value):
        return format_number_vn(value)
    return f"'{value}'"


def format_compare_report(code: str, report: CompareReport) -> list[str]:
    """Báo cáo đọc được: tóm tắt từng nhóm, từng chỗ khác (tầng, trường, hai giá trị, ô nguồn), ghi chú, kết quả."""
    lines = [f"Đối chiếu bản sinh từ bản trích với du_an/{code}.py (không sửa bên nào)", "", "== Tóm tắt theo nhóm"]
    for family, title in FAMILY_TITLES.items():
        total, bad = report.count(family)
        if total == 0:
            continue
        mine = [c for c in report.diffs if c.family == family]
        mark = "KHỚP" if bad == 0 else ("LỆCH" if any(c.hard for c in mine) else "CHÚ Ý")
        lines.append(f"[{mark}] {title}: {total} phép so, {bad} khác")
    lines += ["", "== Từng chỗ khác"]
    detail = [c for f in FAMILY_TITLES for c in report.diffs if c.family == f]
    for c in detail:
        mark = "LỆCH" if c.hard else "CHÚ Ý"
        extra = f" · {c.extra}" if c.extra else ""
        lines.append(f"[{mark}] {FAMILY_TITLES[c.family].split(' (')[0]} · {c.where} · {c.field}: gõ tay {_shown(c.hand)} ≠ nguồn {_shown(c.draft)} ({c.source}){extra}")
    if not detail:
        lines.append("(không có chỗ khác)")
    lines += ["", "== Ghi chú"] + [f"- {n}" for n in report.notes]
    hard, soft = len(report.hard_diffs), len(report.diffs) - len(report.hard_diffs)
    lines += ["", f"Tổng: {len(report.checks)} phép so · {hard} lệch bắt buộc · {soft} chỗ chú ý (nhóm mặt bằng, giá không bắt buộc)",
              "KẾT QUẢ: KHÔNG LỆCH SỐ LIỆU BẮT BUỘC" if hard == 0 else f"KẾT QUẢ: LỆCH ({hard} chỗ bắt buộc)"]
    return lines
