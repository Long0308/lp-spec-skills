# -*- coding: utf-8 -*-
"""Cổng kiểm kết quả trích Excel (trich.json). Exit 1 nếu có mục ĐỎ.

  py -3.13 kiem_trich.py --du-an da1 --trich "<thư mục có trich.json hoặc đường dẫn trich.json>"
                         [--go-tay <web/data/da1.js>] [--tai-lieu <dieu-khoan-va-don-gia.md>] [--nguon <json>]

G0  cảnh báo của bước trích (chỉ báo CHÚ Ý)
G1  tổng diện tích các tầng trích ra = ô tổng ghi trong chính file nguồn
G2  số tầng, tổng số căn từng tháp (cộng tầng = ô tổng = dòng tham chiếu), căn từng loại, hai sheet khớp nhau
G3  ĐỐI CHIẾU với dữ liệu đang gõ tay (web/data/da1.js): dt_san, dt_tmdv, dt_can_ho, dt_pccc, can_a, can_b
    từng tầng và đơn giá; liệt kê từng chỗ lệch kèm ô nguồn. KHÔNG sửa bên nào.
    Đơn giá chủ dự án đã chốt khác file nguồn thì khai "gia_chot" (gia_tri, ly_do) ở mục đó: số gõ tay phải bằng giá chốt.
G4  các bậc giá tham chiếu so với references/dieu-khoan-va-don-gia.md
G5  mốc điều phối đã đo tay (khai báo ở du_an/<mã>_nguon.json, mục moc_do_tay)
Chỉ đọc trich.json, không mở lại Excel. Mã thoát: 0 đạt · 1 có mục ĐỎ · 2 thiếu/hỏng đầu vào."""
import argparse
import json
import math
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Mapping

SKILL_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL_ROOT / "core"))

from lp_baogia.extract_excel import format_number_vn, is_number, normalize_text  # noqa: E402

DAT, DO, CHU_Y = "ĐẠT", "ĐỎ", "CHÚ Ý"
TITLES = {
    "G0": "G0 Cảnh báo của bước trích",
    "G1": "G1 Tổng diện tích các tầng = ô tổng trong nguồn",
    "G2": "G2 Số tầng, số căn từng tháp và từng loại căn",
    "G3": "G3 Đối chiếu dữ liệu đang gõ tay (không sửa bên nào)",
    "G4": "G4 Bậc giá tham chiếu so với tài liệu đơn giá",
    "G5": "G5 Mốc điều phối đo tay",
}


class GateInputError(Exception):
    """Đầu vào của cổng thiếu hoặc hỏng (không phải lỗi dữ liệu): thoát mã 2."""


@dataclass(frozen=True)
class Check:
    nhom: str
    ket_qua: str
    noi_dung: str


# ---------------------------------------------------------------------------
# Truy cập dữ liệu trích
# ---------------------------------------------------------------------------
def table(trich: Mapping[str, Any], key: str) -> Mapping[str, Any]:
    try:
        return trich["bang"][key]["du_lieu"]
    except KeyError as e:
        raise GateInputError(f"trich.json không có bảng '{key}' (có: {sorted(trich.get('bang', {}))})") from e


def val(entry: Mapping[str, Any] | None) -> Any:
    return None if entry is None else entry.get("gia_tri")


def where(entry: Mapping[str, Any] | None) -> str:
    if entry is None:
        return "(ô trống)"
    n = entry["nguon"]
    return f"'{n['sheet']}'!{n['o']} trong {Path(n['tep']).name}"


def same(a: Any, b: Any) -> bool:
    if isinstance(a, (list, tuple)) or isinstance(b, (list, tuple)):
        return isinstance(a, (list, tuple)) and isinstance(b, (list, tuple)) and len(a) == len(b) and all(same(x, y) for x, y in zip(a, b))
    if is_number(a) and is_number(b):
        return math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-9)
    return a == b


def flat(value: Any) -> list[Any]:
    return [x for v in value for x in flat(v)] if isinstance(value, (list, tuple)) else [value]


def distinct(values: list[Any]) -> Any:
    out: list[Any] = []
    for v in sorted(values, key=lambda x: (not is_number(x), x if is_number(x) else str(x))):
        if not out or not same(out[-1], v):
            out.append(v)
    return out[0] if len(out) == 1 else out


def shown(value: Any) -> str:
    if isinstance(value, (list, tuple)):
        return "[" + ", ".join(shown(v) for v in value) + "]"
    return format_number_vn(value)


# ---------------------------------------------------------------------------
# Lấy một giá trị theo khai báo "lay" (dùng chung cho mốc, đối chiếu gõ tay, tài liệu)
# ---------------------------------------------------------------------------
def _floors_with_area(trich: Mapping[str, Any], cfg: Mapping[str, Any], khoi: str | None = None) -> list[Mapping[str, Any]]:
    floors = table(trich, cfg["bang_chinh"]["dien_tich"])["tang"]
    keep = [f for f in floors if is_number(val(f.get("dt_san")))]
    return [f for f in keep if khoi is None or normalize_text(val(f.get("khoi"))) == normalize_text(khoi)]


def _tiers(trich: Mapping[str, Any], bang: str) -> list[Mapping[str, Any]]:
    return list(table(trich, bang)["bac"])


def _tier(trich: Mapping[str, Any], lay: Mapping[str, Any]) -> Mapping[str, Any]:
    found = [t for t in _tiers(trich, lay["bang"]) if t["bac"] == lay["bac"]]
    if not found:
        raise GateInputError(f"bảng {lay['bang']} không có bậc {lay['bac']}")
    return found[0]


def _lines_by_label(trich: Mapping[str, Any], lay: Mapping[str, Any]) -> list[float]:
    prices = [ln["don_gia_hieu_luc"]["gia_tri"] for ln in table(trich, lay["bang"])["dong"]
              if ln["nhan"] == lay["nhan"] and ln["don_gia_hieu_luc"]]
    if not prices:
        raise GateInputError(f"bảng {lay['bang']}: không có dòng nào mang nhãn '{lay['nhan']}'")
    return prices


def _lay_bac(trich: Mapping[str, Any], cfg: Mapping[str, Any], lay: Mapping[str, Any]) -> Any:
    tier = _tier(trich, lay)
    if lay["truong"] in tier["gia"]:
        return tier["gia"][lay["truong"]]
    return distinct([x["gia_tri"] for x in tier["gia_phu"].get(lay["truong"], [])])


def _lay_thanh_tien(trich: Mapping[str, Any], cfg: Mapping[str, Any], lay: Mapping[str, Any]) -> Any:
    prices = table(trich, cfg["bang_chinh"]["don_gia"])
    return (val(prices["KT"]) + val(prices["KC"])) * sum(val(f["dt_san"]) for f in _floors_with_area(trich, cfg))


def _lay_can_thap(trich: Mapping[str, Any], cfg: Mapping[str, Any], lay: Mapping[str, Any]) -> Any:
    rows = table(trich, cfg["bang_chinh"]["can_ho"])["tang"]
    return sum(val(r["thap"].get(lay["thap"])) or 0 for r in rows)


_LAY: dict[str, Callable[[Mapping[str, Any], Mapping[str, Any], Mapping[str, Any]], Any]] = {
    "so_tang": lambda t, c, y: len(_floors_with_area(t, c, y.get("khoi"))),
    "tong_tang": lambda t, c, y: sum(val(f.get(y["truong"])) or 0 for f in _floors_with_area(t, c, y.get("khoi"))),
    "tung_tang_khoi": lambda t, c, y: distinct([val(f.get(y["truong"])) for f in _floors_with_area(t, c, y.get("khoi"))]),
    "can_thap": _lay_can_thap,
    "tong_can": lambda t, c, y: sum(val(r["tong"]) or 0 for r in table(t, c["bang_chinh"]["can_ho"])["tang"]),
    "so_loai_can": lambda t, c, y: len(table(t, c["bang_chinh"]["can_ho"])["loai_can"]),
    "don_le": lambda t, c, y: val(table(t, y["bang"])[y["khoa"]]),
    "tong": lambda t, c, y: val(table(t, y["bang"])[y["khoa"]]),
    "thanh_tien_tinh": _lay_thanh_tien,
    "bac": _lay_bac,
    "bac_bo": lambda t, c, y: [_tier(t, y)["gia"][k] for k in table(t, y["bang"])["khoa_bac"]],
    "so_bac": lambda t, c, y: len(_tiers(t, y["bang"])),
    "gia_nhan": lambda t, c, y: distinct(_lines_by_label(t, y)),
    "gia_nhan_khoang": lambda t, c, y: [min(_lines_by_label(t, y)), max(_lines_by_label(t, y))],
    "gia_phu_tat_ca": lambda t, c, y: distinct([x["gia_tri"] for tier in _tiers(t, y["bang"]) for x in tier["gia_phu"].get(y["truong"], [])]),
    "gia_dong_phan_biet": lambda t, c, y: distinct([ln["don_gia"]["gia_tri"] for ln in table(t, y["bang"])["dong"] if ln["don_gia"]]),
}


def lay_value(trich: Mapping[str, Any], cfg: Mapping[str, Any], lay: Mapping[str, Any]) -> Any:
    if lay["kieu"] not in _LAY:
        raise GateInputError(f"khai báo lay.kieu '{lay['kieu']}' không hỗ trợ (có: {sorted(_LAY)})")
    return _LAY[lay["kieu"]](trich, cfg, lay)


# ---------------------------------------------------------------------------
# G0, G1, G2
# ---------------------------------------------------------------------------
def check_warnings(trich: Mapping[str, Any]) -> list[Check]:
    items = trich.get("canh_bao", [])
    return [Check("G0", CHU_Y, w) for w in items] or [Check("G0", DAT, "bước trích không có cảnh báo")]


def check_area_totals(trich: Mapping[str, Any], cfg: Mapping[str, Any]) -> list[Check]:
    area = table(trich, cfg["bang_chinh"]["dien_tich"])
    out: list[Check] = []
    for field, cell in area["tong"].items():
        got = sum(val(f.get(field)) for f in area["tang"] if is_number(val(f.get(field))))
        n = sum(1 for f in area["tang"] if is_number(val(f.get(field))))
        if cell is None:
            out.append(Check("G1", CHU_Y, f"{field}: nguồn không có ô tổng để so (cộng {n} tầng = {shown(got)})"))
        elif not is_number(val(cell)):
            out.append(Check("G1", DO, f"{field}: ô tổng không có số ({where(cell)}); cộng {n} tầng = {shown(got)}"))
        elif same(got, val(cell)):
            out.append(Check("G1", DAT, f"{field}: cộng {n} tầng = {shown(got)} = ô tổng {where(cell)}"))
        else:
            out.append(Check("G1", DO, f"{field}: cộng {n} tầng = {shown(got)} ≠ ô tổng {shown(val(cell))} ({where(cell)}); "
                                       f"lệch {shown(got - val(cell))}"))
    return out


def _tower_checks(trich: Mapping[str, Any], cfg: Mapping[str, Any]) -> list[Check]:
    mix = table(trich, cfg["bang_chinh"]["can_ho"])
    out: list[Check] = []
    for key in mix["tong"]["thap"]:
        got = sum(val(r["thap"].get(key)) or 0 for r in mix["tang"])
        total = mix["tong"]["thap"][key]
        ref = (mix["tham_chieu"] or {}).get("thap", {}).get(key)
        parts = [("ô tổng", total)] + ([("dòng tham chiếu", ref)] if ref else [])
        bad = [f"{label} {shown(val(c))} ({where(c)})" for label, c in parts if not same(got, val(c))]
        text = f"tháp {key}: cộng {len(mix['tang'])} tầng = {shown(got)}"
        out.append(Check("G2", DO, f"{text}; lệch với " + "; ".join(bad)) if bad
                   else Check("G2", DAT, f"{text} = " + " = ".join(f"{label} {shown(val(c))}" for label, c in parts)))
    return out


def _type_checks(trich: Mapping[str, Any], cfg: Mapping[str, Any]) -> list[Check]:
    mix = table(trich, cfg["bang_chinh"]["can_ho"])
    bad: list[str] = []
    for t in mix["loai_can"]:
        got = sum(val(r["theo_loai"].get(t["ma"])) or 0 for r in mix["tang"])
        cell = mix["tong"]["theo_loai"].get(t["ma"])
        if not same(got, val(cell)):
            bad.append(f"loại {t['ma']}: cộng tầng {shown(got)} ≠ ô tổng {shown(val(cell))} ({where(cell)})")
    for r in mix["tang"]:
        by_type = sum(val(c) or 0 for c in r["theo_loai"].values())
        if not same(by_type, val(r["tong"])):
            bad.append(f"{val(r['ten'])}: cộng các loại căn {shown(by_type)} ≠ cột Tổng {shown(val(r['tong']))} ({where(r['tong'])})")
        thap = sum(val(c) or 0 for c in r["thap"].values())
        if not same(thap, val(r["tong"])):
            bad.append(f"{val(r['ten'])}: tháp A + B = {shown(thap)} ≠ cột Tổng {shown(val(r['tong']))} ({where(r['tong'])})")
    head = f"{len(mix['loai_can'])} loại căn x {len(mix['tang'])} tầng"
    return [Check("G2", DO, f"{head}: {m}") for m in bad] or [Check("G2", DAT, f"{head}: cộng loại = ô tổng, cộng loại = cột Tổng, tháp A + B = cột Tổng")]


def _cross_sheet_checks(trich: Mapping[str, Any], cfg: Mapping[str, Any]) -> list[Check]:
    floors = {normalize_text(val(f["ten"])): f for f in table(trich, cfg["bang_chinh"]["dien_tich"])["tang"]}
    out: list[Check] = []
    compared = 0
    for r in table(trich, cfg["bang_chinh"]["can_ho"])["tang"]:
        f = floors.get(normalize_text(val(r["ten"])))
        if f is None:
            out.append(Check("G2", DO, f"{val(r['ten'])} có ở sheet cơ cấu căn hộ ({where(r['ten'])}) nhưng không có ở bảng diện tích"))
        elif f.get("so_can") is not None:
            compared += 1
            if not same(val(f["so_can"]), val(r["tong"])):
                out.append(Check("G2", DO, f"{val(r['ten'])}: cột Số căn {shown(val(f['so_can']))} ({where(f['so_can'])}) ≠ "
                                           f"cơ cấu căn hộ {shown(val(r['tong']))} ({where(r['tong'])})"))
    return out or [Check("G2", DAT, f"cột Số căn của bảng diện tích = cột Tổng của cơ cấu căn hộ ở {compared} tầng")]


def check_counts(trich: Mapping[str, Any], cfg: Mapping[str, Any]) -> list[Check]:
    area = table(trich, cfg["bang_chinh"]["dien_tich"])
    with_area = [f for f in area["tang"] if is_number(val(f.get("dt_san")))]
    out = [Check("G2", DAT, f"{len(area['tang'])} dòng tầng, {len(with_area)} tầng có diện tích")]
    for f in area["tang"]:
        if not is_number(val(f.get("dt_san"))):
            out.append(Check("G2", CHU_Y, f"{val(f['ten'])}: không có số diện tích (tên ở {where(f['ten'])}); không tính vào số tầng"))
    return out + _tower_checks(trich, cfg) + _type_checks(trich, cfg) + _cross_sheet_checks(trich, cfg)


# ---------------------------------------------------------------------------
# G3: đối chiếu dữ liệu gõ tay
# ---------------------------------------------------------------------------
def load_hand_coded(path: Path) -> Mapping[str, Any]:
    """web/data/<mã>.js sinh tự động có dạng `var d = {...};` rồi `if (typeof module ...`."""
    if not path.is_file():
        raise GateInputError(f"không thấy tệp dữ liệu gõ tay: {path}")
    m = re.search(r"var\s+d\s*=\s*(\{.*\})\s*;\s*\n\s*if\s*\(\s*typeof\s+module", path.read_text(encoding="utf-8"), re.S)
    if not m:
        raise GateInputError(f"{path}: không nhận ra khuôn `var d = {{...}};` của web/data")
    try:
        return json.loads(m.group(1))
    except json.JSONDecodeError as e:
        raise GateInputError(f"{path}: phần dữ liệu không phải JSON: {e}") from e


def _floor_numbers(text: Any) -> frozenset[str]:
    return frozenset(re.findall(r"\d+", re.sub(r"\([^)]*\)", "", str(text or ""))))


def _compare_one_floor(name: str, hf: Mapping[str, Any], sf: Mapping[str, Any], mix_row: Mapping[str, Any] | None,
                       cfg: Mapping[str, Any]) -> tuple[list[Check], int, int]:
    gate = cfg["doi_chieu_go_tay"]
    out: list[Check] = []
    compared = implied_zero = 0
    for field in gate["truong_so"]:
        compared += 1
        if not same(hf.get(field), val(sf.get(field))):
            out.append(Check("G3", DO, f"{name} · {field}: gõ tay {shown(hf.get(field))} ≠ nguồn {shown(val(sf.get(field)))} ({where(sf.get(field))})"))
    for field, thap in gate["truong_can"].items():
        cell = (mix_row or {}).get("thap", {}).get(thap)
        src = val(cell)
        implied_zero += src is None
        compared += 1
        if not same(hf.get(field), 0 if src is None else src):
            out.append(Check("G3", DO, f"{name} · {field}: gõ tay {shown(hf.get(field))} ≠ nguồn {shown(src)} ({where(cell)})"))
    compared += 1
    if normalize_text(hf.get("khoi")) != normalize_text(val(sf.get("khoi"))):
        out.append(Check("G3", DO, f"{name} · khoi: gõ tay '{hf.get('khoi')}' ≠ nguồn '{val(sf.get('khoi'))}' ({where(sf.get('khoi'))})"))
    return out, compared, implied_zero


def check_floors_vs_hand(trich: Mapping[str, Any], cfg: Mapping[str, Any], hand: Mapping[str, Any]) -> list[Check]:
    area = table(trich, cfg["bang_chinh"]["dien_tich"])["tang"]
    mix = {normalize_text(val(r["ten"])): r for r in table(trich, cfg["bang_chinh"]["can_ho"])["tang"]}
    src = {normalize_text(val(f["ten"])): f for f in area}
    out: list[Check] = []
    compared = implied = 0
    for hf in hand["tang"]:
        key = normalize_text(hf["ten"])
        if key not in src:
            out.append(Check("G3", DO, f"tầng '{hf['ten']}' có ở mã gõ tay nhưng không có trong Excel"))
            continue
        found, n, z = _compare_one_floor(hf["ten"], hf, src[key], mix.get(key), cfg)
        out, compared, implied = out + found, compared + n, implied + z
    hand_names = {normalize_text(hf["ten"]) for hf in hand["tang"]}
    for key, sf in src.items():
        if key not in hand_names:
            kind = DO if is_number(val(sf.get("dt_san"))) else CHU_Y
            out.append(Check("G3", kind, f"tầng '{val(sf['ten'])}' có trong Excel ({where(sf['ten'])}) nhưng không có ở mã gõ tay"
                                         + ("" if kind == DO else " (hàng không có số diện tích)")))
    mismatched = sum(1 for c in out if c.ket_qua == DO)
    summary = f"{len(hand['tang'])} tầng gõ tay x các trường: {compared} phép so, {mismatched} lệch; {implied} ô căn nguồn trống coi là 0 (sheet cơ cấu không có dòng)"
    return [Check("G3", DAT if mismatched == 0 else CHU_Y, summary + ("" if mismatched == 0 else " (các chỗ lệch ở dòng ĐỎ bên dưới)"))] + out


def check_group_info(trich: Mapping[str, Any], cfg: Mapping[str, Any], hand: Mapping[str, Any]) -> list[Check]:
    """Nhóm mặt bằng: mã gõ tay có trường `nhom`; Excel có hai cột KT và KC. Chỉ báo CHÚ Ý."""
    src = {normalize_text(val(f["ten"])): f for f in table(trich, cfg["bang_chinh"]["dien_tich"])["tang"]}
    out: list[Check] = []
    for hf in hand["tang"]:
        sf = src.get(normalize_text(hf["ten"]))
        if sf is None or sf.get("mat_bang_kt") is None:
            continue
        if _floor_numbers(hf.get("nhom")) != _floor_numbers(val(sf["mat_bang_kt"])):
            kc = val(sf.get("mat_bang_kc"))
            out.append(Check("G3", CHU_Y, f"{hf['ten']} · nhóm mặt bằng: gõ tay '{hf.get('nhom')}' khác Excel KT '{val(sf['mat_bang_kt'])}' "
                                          f"({where(sf['mat_bang_kt'])})" + (f", KC '{kc}'" if kc else "")))
    return out or [Check("G3", DAT, "nhóm mặt bằng gõ tay trùng cột Mặt bằng KT của Excel ở mọi tầng")]


def check_prices_vs_hand(trich: Mapping[str, Any], cfg: Mapping[str, Any], hand: Mapping[str, Any]) -> list[Check]:
    out: list[Check] = []
    for item in cfg["doi_chieu_go_tay"]["don_gia"]:
        hand_entry = hand["don_gia"].get(item["khoa"])
        if hand_entry is None:
            out.append(Check("G3", CHU_Y, f"đơn giá {item['khoa']}: mã gõ tay không có khoá này"))
            continue
        mine, got = hand_entry["gia_tri"], lay_value(trich, cfg, item["lay"])
        got = got * item.get("he_so", 1) if is_number(got) else got
        label = f"đơn giá {item['khoa']} ({hand_entry.get('trang_thai', '')})"
        agreed = item.get("gia_chot")  # giá đã chốt thay giá trong file nguồn: số gõ tay phải đúng bằng giá chốt, không phải bỏ qua phép so
        if agreed is not None:
            ok = same(mine, agreed["gia_tri"])
            out.append(Check("G3", DAT if ok else DO, f"{label}: gõ tay {shown(mine)} {'=' if ok else '≠'} giá chốt {shown(agreed['gia_tri'])} "
                             f"({agreed['ly_do']}); nguồn ghi {shown(got)}"))
        elif same(mine, got):
            out.append(Check("G3", DAT, f"{label}: gõ tay {shown(mine)} = nguồn {shown(got)}"))
        else:
            kind = DO if item.get("bat_buoc") else CHU_Y
            note = "" if item.get("bat_buoc") else " [tham khảo: mục này là giả định hoặc suy từ hợp đồng khác]"
            out.append(Check("G3", kind, f"{label}: gõ tay {shown(mine)} ≠ nguồn {shown(got)}{note}"))
    return out


# ---------------------------------------------------------------------------
# G4: tài liệu đơn giá tham chiếu
# ---------------------------------------------------------------------------
_TIER_RX = re.compile(r"bậc\s*(\d+)\s*\(([^)]*)\)", re.IGNORECASE)
_SUM_RX = re.compile(r"((?:[A-Z]\s*)?\d[\d.]*(?:\s*\+\s*(?:[A-Z]\s*)?\d[\d.]*)+)\s*=\s*(\d[\d.]*)")


def _to_int(text: str) -> int:
    return int(text.strip().rstrip(".").replace(".", ""))


def _expand_groups(text: str) -> frozenset[str]:
    tokens = [t.strip() for t in text.split(",") if t.strip()]
    first = re.match(r"[A-Za-z]+", tokens[0]) if tokens else None
    prefix = first.group(0) if first else ""
    return frozenset(prefix + t if t.isdigit() else t for t in tokens)


def parse_doc_tiers(lines: list[str]) -> list[dict[str, Any]]:
    tiers: list[dict[str, Any]] = []
    for line in lines:
        t, s = _TIER_RX.search(line), _SUM_RX.search(line)
        if t and s:
            parts = [_to_int(x) for x in re.findall(r"\d[\d.]*", s.group(1))]
            tiers.append({"bac": int(t.group(1)), "nhom": _expand_groups(t.group(2)), "gia": parts, "tong": _to_int(s.group(2))})
    return tiers


def check_doc_tiers(trich: Mapping[str, Any], cfg: Mapping[str, Any], lines: list[str]) -> list[Check]:
    bang = cfg["doi_chieu_tai_lieu"]["bac"]["bang"]
    keys = table(trich, bang)["khoa_bac"]
    mine = {t["bac"]: t for t in _tiers(trich, bang)}
    doc = parse_doc_tiers(lines)
    if not doc:
        return [Check("G4", DO, "tài liệu không có dòng nào dạng 'bậc N (...)' kèm phép cộng 'a + b + c + d = tổng'")]
    out: list[Check] = []
    for d in doc:
        t = mine.get(d["bac"])
        if t is None:
            out.append(Check("G4", DO, f"tài liệu có bậc {d['bac']} nhưng nguồn chỉ có bậc {sorted(mine)}"))
            continue
        prices = [t["gia"][k] for k in keys]
        problems = []
        if prices != d["gia"]:
            problems.append(f"giá {'/'.join(keys)} tài liệu {shown(d['gia'])} ≠ nguồn {shown(prices)}")
        if d["tong"] != t["tong"] or sum(d["gia"]) != d["tong"]:
            problems.append(f"tổng tài liệu {shown(d['tong'])}, cộng các số {shown(sum(d['gia']))}, nguồn {shown(t['tong'])}")
        if d["nhom"] != frozenset(t["nhom"]):
            problems.append(f"nhóm tầng tài liệu {sorted(d['nhom'])} ≠ nguồn {sorted(t['nhom'])}")
        origin = where(t["nhom_chi_tiet"][0]["gia"][keys[0]])
        out.append(Check("G4", DO if problems else DAT, f"bậc {d['bac']}: " + ("; ".join(problems) if problems
                         else f"{'/'.join(keys)} = {shown(prices)}, {len(t['nhom'])} nhóm tầng, tổng {shown(t['tong'])} (nguồn {origin})")))
    for n in sorted(set(mine) - {d["bac"] for d in doc}):
        out.append(Check("G4", CHU_Y, f"nguồn có bậc {n} ({'/'.join(keys)} = {shown([mine[n]['gia'][k] for k in keys])}) nhưng tài liệu chưa nêu"))
    return out


def _has_token(line: str, token: str) -> bool:
    return re.search(rf"(?<![\d.]){re.escape(token)}(?!\.?\d)", line) is not None


def check_doc_claims(trich: Mapping[str, Any], cfg: Mapping[str, Any], lines: list[str]) -> list[Check]:
    out: list[Check] = []
    for claim in cfg["doi_chieu_tai_lieu"]["gia_le"]:
        value = lay_value(trich, cfg, claim["lay"])
        tokens = [format_number_vn(v) for v in flat(value)]
        frag = [normalize_text(f) for f in claim["dong_chua"]]
        candidates = [ln for ln in lines if all(f in normalize_text(ln) for f in frag)]
        if not candidates:
            out.append(Check("G4", DO, f"{claim['ten']}: tài liệu không có dòng chứa {claim['dong_chua']} (nguồn: {shown(value)})"))
        elif any(all(_has_token(ln, tk) for tk in tokens) for ln in candidates):
            out.append(Check("G4", DAT, f"{claim['ten']}: nguồn {shown(value)} có trong tài liệu"))
        else:
            missing = [tk for tk in tokens if not any(_has_token(ln, tk) for ln in candidates)]
            out.append(Check("G4", DO, f"{claim['ten']}: nguồn {shown(value)} nhưng dòng tài liệu thiếu số {missing}"))
    return out


# ---------------------------------------------------------------------------
# G5: mốc đo tay
# ---------------------------------------------------------------------------
def check_milestones(trich: Mapping[str, Any], cfg: Mapping[str, Any]) -> list[Check]:
    out: list[Check] = []
    for m in cfg["moc_do_tay"]["muc"]:
        got = lay_value(trich, cfg, m["lay"])
        ok = same(got, m["gia_tri"])
        out.append(Check("G5", DAT if ok else DO, f"{m['ten']}: mốc {shown(m['gia_tri'])}" + (" = trích ra" if ok else f" ≠ trích ra {shown(got)}")))
    return out


# ---------------------------------------------------------------------------
# Chạy cổng
# ---------------------------------------------------------------------------
def run_checks(trich: Mapping[str, Any], cfg: Mapping[str, Any], hand: Mapping[str, Any], doc_lines: list[str]) -> list[Check]:
    return (check_warnings(trich) + check_area_totals(trich, cfg) + check_counts(trich, cfg)
            + check_floors_vs_hand(trich, cfg, hand) + check_group_info(trich, cfg, hand) + check_prices_vs_hand(trich, cfg, hand)
            + check_doc_tiers(trich, cfg, doc_lines) + check_doc_claims(trich, cfg, doc_lines) + check_milestones(trich, cfg))


def format_report(checks: list[Check]) -> list[str]:
    lines: list[str] = []
    for group in TITLES:
        mine = [c for c in checks if c.nhom == group]
        if not mine:
            continue
        lines += ["", f"== {TITLES[group]}"] + [f"[{c.ket_qua}] {c.noi_dung}" for c in mine]
    red = sum(c.ket_qua == DO for c in checks)
    note = sum(c.ket_qua == CHU_Y for c in checks)
    lines += ["", f"Tổng: {sum(c.ket_qua == DAT for c in checks)} đạt · {red} đỏ · {note} chú ý",
              "KẾT QUẢ: ĐẠT" if red == 0 else f"KẾT QUẢ: ĐỎ ({red} chỗ)"]
    return lines


def _load_json(path: Path, what: str) -> Any:
    if not path.is_file():
        raise GateInputError(f"không thấy {what}: {path}")
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise GateInputError(f"{what} {path} không phải JSON hợp lệ: {e}") from e


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--du-an", dest="code", required=True)
    parser.add_argument("--trich", required=True, help="thư mục có trich.json, hoặc đường dẫn trich.json")
    parser.add_argument("--go-tay", dest="hand_path", help="mặc định theo khai báo (web/data/<mã>.js)")
    parser.add_argument("--tai-lieu", dest="doc_path", help="mặc định references/dieu-khoan-va-don-gia.md")
    parser.add_argument("--nguon", dest="spec_path", help="mặc định du_an/<mã>_nguon.json")
    args = parser.parse_args(argv)
    try:
        trich_path = Path(args.trich)
        trich = _load_json(trich_path / "trich.json" if trich_path.is_dir() else trich_path, "trich.json")
        cfg = _load_json(Path(args.spec_path) if args.spec_path else SKILL_ROOT / "du_an" / f"{args.code}_nguon.json", "khai báo nguồn")
        hand = load_hand_coded(Path(args.hand_path) if args.hand_path else SKILL_ROOT / cfg["doi_chieu_go_tay"]["tep_js"])
        doc_path = Path(args.doc_path) if args.doc_path else SKILL_ROOT / cfg["doi_chieu_tai_lieu"]["tep"]
        if not doc_path.is_file():
            raise GateInputError(f"không thấy tài liệu đơn giá: {doc_path}")
        checks = run_checks(trich, cfg, hand, doc_path.read_text(encoding="utf-8").splitlines())
    except GateInputError as e:
        print(f"LỖI ĐẦU VÀO CỔNG: {e!s}", file=sys.stderr)
        return 2
    except KeyError as e:
        print(f"LỖI ĐẦU VÀO CỔNG: thiếu khoá {e!r} trong trich.json hoặc khai báo nguồn", file=sys.stderr)
        return 2
    print("\n".join(format_report(checks)).lstrip("\n"))
    return 1 if any(c.ket_qua == DO for c in checks) else 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8")
    sys.exit(main())
