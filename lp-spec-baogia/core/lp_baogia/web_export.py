# -*- coding: utf-8 -*-
"""Xuất dữ liệu dự án (du_an/<mã>.py) sang khuôn JS của web (`web/data/<mã>.js`):
`LP_DU_AN[<mã>]` + `module.exports`. Một nguồn số: Excel và web cùng đọc từ Project.

Quy ước thống nhất với Excel: VAT là tỷ lệ (0,08 = 8 %), `dvt` = "tỷ lệ"; các mã có
giá trị là công thức trong DON_GIA (ví dụ MEP = tổng các hệ cơ điện) không xuất vì lõi JS tự tính.

Hình dạng dự án (số phương án, hệ cơ điện, khối, tháp, mục A..) xuất thành các trường riêng để lõi JS không phải đoán:
`khoi` (tên + vai trò), `thap`, `he_co_dien`, `muc`, `phuong_an[].phoi_hop/giam_tru` (và `truc_dung` khi dự án khai riêng), `phuong_an_goc`.
Đơn giá cơ điện riêng theo khối (`gia_rieng_khoi`), tỷ lệ phòng kỹ thuật theo khu vực (`ty_le_phong_kt`) và ranh giới công việc
(`ranh_gioi`) chỉ có trong dữ liệu khi dự án khai: dự án không khai thì dữ liệu ra y như trước.
Mô hình web chỉ hiểu một kiểu giảm trừ (đế: diện tích thương mại × tỷ lệ giảm; tháp: số loại căn và số gói sao chép);
dự án có kiểu khác thì xuất báo lỗi nêu chỗ lệch chứ không xuất số sai."""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from .client_edition import rewrite_text
from .project import STATUS_NOT_INCLUDED, FormBlock, FormSection, Project, RoadmapRow
from .roadmap_logic import SOURCE_BLOCK_AREA, SOURCE_PRICE, SOURCE_TOTAL_AREA

RATIO_UNIT = "tỷ lệ"
MAX_HOLIDAYS = 20  # số ô ngày nghỉ của sheet LO_TRINH (HOLIDAY_COUNT trong sheets/roadmap.py; tests/test_xuat_web.py giữ hai số bằng nhau)
_QUANTITY_TOTAL = re.compile(r"\{DT_TONG\}")
_QUANTITY_BLOCK = re.compile(r"\{DT_KHOI\[([^\]]+)\]\}")
_QUANTITY_PRICE = re.compile(r"\{DG\[([A-Za-z0-9_]+)\]\}")
HEADER_COMMENT = "// Dữ liệu dự án cho lõi báo giá. Sinh tự động từ du_an/<mã>.py bằng scripts/xuat_web.py — không sửa tay."


def _is_formula(value: object) -> bool:
    return isinstance(value, str) and value.startswith("=")


ROLE_BASEMENT, ROLE_PODIUM, ROLE_TOWER, ROLE_ROOF, ROLE_OTHER = "ham", "de", "thap", "mai", "khac"  # vai trò khối (cùng chữ với lõi JS)
KIND_ARCH, KIND_MEP, KIND_VERTICAL, KIND_PACKAGE = "kien_truc", "co_dien", "truc_dung", "goi"  # loại mục của form (cùng chữ với lõi JS)
# Công thức Excel mà lõi JS mô hình hoá (so nguyên văn): tỷ lệ đế, tỷ lệ tháp, ba dòng giảm trừ. Khác các mẫu này thì không xuất.
PODIUM_RATIO = "=1-{DT_KHOI_E[%s]}*{DG[K_THUE]}/{DT_KHOI[%s]}"
TOWER_RATIO = "=1-({DG[LOAI_CAN]}*{DG[GIA_CAN]}+{DG[SL_COPY]}*{DG[COPY_CAN]})/({DT_KHOI[%s]}*{DG[MEP]})"
TOWER_DEDUCTIONS = (("={DG[LOAI_CAN]}", "=-{DG[GIA_CAN]}"), ("={DG[SL_COPY]}", "=-{DG[COPY_CAN]}"))
PODIUM_DEDUCTION = ("={DT_KHOI_E[%s]}", "=-{DG[MEP]}*{DG[K_THUE]}")
# Hai dòng giảm trừ xung đột, bản vẽ combine của phương án khai services_by_ratio: khối đế trên diện tích thuê, khối tháp trên diện tích quy đổi (tiền trừ ÷ đơn giá các hệ)
SERVICES_PODIUM_PRICE = "=-({DG[XD]}+{DG[CB]})*{DG[K_THUE]}"
SERVICES_TOWER_DEDUCTION = ("=({DG[LOAI_CAN]}*{DG[GIA_CAN]}+{DG[SL_COPY]}*{DG[COPY_CAN]})/{DG[MEP]}", "=-({DG[XD]}+{DG[CB]})")
_PAREN_TAIL = re.compile(r"\s*\([^)]*\)\s*$")
_CHECK_FORMULA = re.compile(r"^=\{DG\[([A-Za-z0-9_]+)\]\}-\{DG\[([A-Za-z0-9_]+)\]\}$")  # dòng Kiểm "tổng các hệ của khối − số chốt"


def _block_roles(project: Project) -> dict[str, str]:
    """Vai trò từng khối của DIEN_TICH. Đế và tháp lấy từ AreaSpec; khối nằm TRƯỚC khối đế/tháp đầu tiên là hầm, SAU khối cuối là mái,
    còn lại là khác (đoán theo thứ tự khối, vì Project chưa khai hầm và mái: chỉ ảnh hưởng đường "Mặt đất" và màu của mặt cắt, không ảnh hưởng tiền)."""
    area = project.area
    names = [b.name for b in area.blocks]
    if len(set(names)) != len(names):
        raise ValueError(f"AREA.blocks có tên khối trùng: {names}")
    for label, value in (("tower_block", area.tower_block), ("podium_block", area.podium_block)):
        if value and value not in names:
            raise ValueError(f"AREA.{label} {value!r} không có trong AREA.blocks {names}")
    if area.podium_block and area.podium_block == area.tower_block:
        raise ValueError(f"AREA.podium_block và tower_block cùng là {area.tower_block!r}: web cần hai khối khác nhau")
    unknown = sorted({fl.block for fl in area.floors} - set(names))
    if unknown:
        raise ValueError(f"Có tầng thuộc khối {unknown} không khai trong AREA.blocks {names}")
    anchors = [k for k, n in enumerate(names) if n in (area.tower_block, area.podium_block) and n]
    roles: dict[str, str] = {}
    for k, name in enumerate(names):
        if name == area.tower_block:
            roles[name] = ROLE_TOWER
        elif area.podium_block and name == area.podium_block:
            roles[name] = ROLE_PODIUM
        elif anchors and k < min(anchors):
            roles[name] = ROLE_BASEMENT
        elif anchors and k > max(anchors):
            roles[name] = ROLE_ROOF
        else:
            roles[name] = ROLE_OTHER
    return roles


def _tower_field(name: str) -> str:
    return "can_" + re.sub(r"[^\w]+", "_", name.lower()).strip("_")


def _towers(project: Project) -> list[dict[str, str]]:
    """Các tháp theo thứ tự của AREA.tower_names; `truong` là khoá số căn trong từng tầng (can_a, can_b…)."""
    out = [{"ten": t, "truong": _tower_field(t)} for t in project.area.tower_names]
    fields = [t["truong"] for t in out]
    if len(set(fields)) != len(fields):
        raise ValueError(f"AREA.tower_names {list(project.area.tower_names)} cho trùng khoá số căn {fields}")
    return out


def _blocks(project: Project) -> list[dict[str, str]]:
    roles = _block_roles(project)
    return [{"ten": name, "vai_tro": role} for name, role in roles.items()]


def _floors(project: Project) -> list[dict[str, Any]]:
    area = project.area
    towers = _towers(project)
    out: list[dict[str, Any]] = []
    for fl in area.floors:
        units = area.units_by_tower.get(fl.name, ())
        row: dict[str, Any] = {
            "ten": fl.name, "khoi": fl.block, "nhom": fl.mep_plan,
            "dt_tmdv": fl.sub_areas[0], "dt_can_ho": fl.sub_areas[1], "dt_pccc": fl.sub_areas[2], "dt_san": fl.total,
        }
        for k, tower in enumerate(towers):
            row[tower["truong"]] = units[k] if k < len(units) else 0
        out.append(row)
    return out


def _systems(project: Project) -> list[dict[str, str]]:
    """Hệ cơ điện theo thứ tự dòng trên form: `ten` là nhãn dòng của form ("Layout - … modeling"), `nhan` là tên bộ môn bỏ phần viết tắt trong ngoặc cuối."""
    names = {d.code: d.name for d in project.mep_systems}
    out = []
    for code, label in project.quote_form.systems:
        if code not in names:
            raise ValueError(f"Hệ cơ điện {code!r} của QUOTE_FORM.systems không có trong mep_systems {sorted(names)}")
        out.append({"ma": code, "ten": label, "nhan": _PAREN_TAIL.sub("", names[code])})
    return out


def _prices(project: Project) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for row in project.unit_price.rows:
        if _is_formula(row.value):
            continue
        unit = RATIO_UNIT if row.code == "VAT" else row.unit
        out[row.code] = {"ten": row.name, "gia_tri": row.value, "dvt": unit, "trang_thai": row.status}
        if row.status == STATUS_NOT_INCLUDED:
            out[row.code]["chua_tinh"] = True  # web đọc cờ này, không so chữ nhãn
    return out


def _section_kind(section: FormSection) -> str:
    if any(b.kind == "goi" for b in section.blocks):
        return KIND_PACKAGE
    if any(b.kind == "td" for b in section.blocks):
        return KIND_VERTICAL
    return KIND_MEP if section.block is not None else KIND_ARCH


def _arch_covers_every_block(project: Project, section: FormSection) -> bool:
    covered = {b.area.key for b in section.blocks if b.kind == "xd" and b.area is not None and b.area.kind == "block"}
    return covered == {b.name for b in project.area.blocks}


def _sections(project: Project) -> list[dict[str, Any]]:
    """Mục A.. của form báo giá: loại (kiến trúc / cơ điện của một khối / trục đứng), khối của mục cơ điện, tên mục. Lõi JS dựng bảng chi tiết theo danh sách này."""
    names = {b.name for b in project.area.blocks}
    seen: dict[str, str] = {}
    out: list[dict[str, Any]] = []
    for sec in project.quote_form.sections:
        kind = _section_kind(sec)
        item: dict[str, Any] = {"ma": sec.code, "loai": kind, "ten": sec.title}
        if kind == KIND_MEP:
            if sec.block not in names:
                raise ValueError(f"Mục {sec.code}: khối cơ điện {sec.block!r} không có trong AREA.blocks {sorted(names)}")
            item["khoi"] = sec.block
        if kind in seen and kind != KIND_MEP:
            raise ValueError(f"QUOTE_FORM có hai mục {kind!r} ({seen[kind]} và {sec.code}): web chỉ dựng một mục mỗi loại này")
        if kind == KIND_MEP and any(o.get("khoi") == sec.block for o in out):
            raise ValueError(f"QUOTE_FORM có hai mục cơ điện cùng khối {sec.block!r}")
        if kind == KIND_ARCH and not _arch_covers_every_block(project, sec):
            raise ValueError(f"Mục {sec.code}: mục kiến trúc phải liệt kê đủ các khối của AREA.blocks (web tính kiến trúc, kết cấu trên mọi khối)")
        seen[kind] = sec.code
        out.append(item)
    if len({o["ma"] for o in out}) != len(out):
        raise ValueError(f"QUOTE_FORM.sections có mã mục trùng: {[o['ma'] for o in out]}")
    return out


def _zone_problems(project: Project) -> list[str]:
    """Web đếm một khu vực cơ điện cho mỗi nhóm mặt bằng của khối (mỗi khu vực một dòng phòng kỹ thuật); form Excel phải có cùng số khối."""
    problems: list[str] = []
    for sec in project.quote_form.sections:
        if _section_kind(sec) != KIND_MEP:
            continue
        groups = len({fl.mep_plan for fl in project.area.floors if fl.block == sec.block})
        listed = groups if sec.from_tower_groups else len([b for b in sec.blocks if b.kind == "mep"])
        if listed != groups:
            problems.append(f"mục {sec.code}: form có {listed} khối cơ điện nhưng khối {sec.block!r} có {groups} nhóm mặt bằng")
        elif not sec.from_tower_groups and any(not b.rooms for b in sec.blocks if b.kind == "mep"):
            problems.append(f"mục {sec.code}: có khối cơ điện không có dòng phòng kỹ thuật (web luôn có dòng này ở mọi khu vực)")
    return problems


def _deduction_problems(project: Project) -> list[str]:
    """Giảm trừ của web = đúng ba dòng G của dự án mẫu; công thức tỷ lệ của Excel phải là mẫu tương ứng và chỉ áp ở phương án có giảm trừ."""
    form = project.quote_form
    area = project.area
    problems: list[str] = []
    deducting = {k for k, o in enumerate(project.options, 1) if o.deductions}
    if deducting != ({form.ratio_option} if form.ratio_option else set()):
        problems.append(f"phương án có giảm trừ {sorted(deducting)} khác phương án áp tỷ lệ diện tích QUOTE_FORM.ratio_option = {form.ratio_option}")
    if not deducting:
        return problems
    allowed = {*TOWER_DEDUCTIONS, (PODIUM_DEDUCTION[0] % area.podium_block, PODIUM_DEDUCTION[1])}
    for opt in (project.options[k - 1] for k in sorted(deducting)):
        services = {(PODIUM_DEDUCTION[0] % area.podium_block, SERVICES_PODIUM_PRICE), SERVICES_TOWER_DEDUCTION} if opt.services_by_ratio else set()
        absent = services - {(item.quantity, item.price) for item in opt.deductions}
        if absent:
            problems.append(f"{opt.sheet_name}: services_by_ratio thiếu dòng giảm trừ bản vẽ combine {sorted(absent)}")
        for item in opt.deductions:
            if (item.quantity, item.price) not in {*allowed, *services}:
                problems.append(f"{opt.sheet_name} dòng {item.stt}: khối lượng {item.quantity!r}, đơn giá {item.price!r} không phải kiểu giảm trừ web hiểu")
    want = {area.tower_block: TOWER_RATIO % area.tower_block}
    if area.podium_block:
        want[area.podium_block] = PODIUM_RATIO % (area.podium_block, area.podium_block)
    if dict(form.ratio_formulas) != want:
        problems.append(f"QUOTE_FORM.ratio_formulas {dict(form.ratio_formulas)!r} khác công thức tỷ lệ đế và tháp web hiểu {want!r}")
    return problems


def _package_problems(project: Project) -> list[str]:
    """Chi phí theo gói của web = đúng một mục form chỉ gồm một khối kiểu "goi", mọi dòng có số lượng và đơn giá là một mã số ở DON_GIA
    (mẫu ={DG[mã]}); mục kiểu khác không được lẫn khối "goi". Dự án không khai (BREAKDOWN.package_items rỗng) thì không có gì để xét."""
    items = project.breakdown.package_items
    sections = [s for s in project.quote_form.sections if any(b.kind == "goi" for b in s.blocks)]
    if not items:
        return [f"mục {s.code}: có khối kiểu 'goi' nhưng BREAKDOWN.package_items rỗng" for s in sections]
    problems: list[str] = []
    if len(sections) != 1 or len(sections[0].blocks) != 1 or sections[0].blocks[0].kind != "goi":
        problems.append(f"chi phí theo gói phải nằm trong đúng một mục form chỉ có một khối kiểu 'goi' (đang có mục {[s.code for s in sections]})")
    try:
        numeric = _numeric_codes(project)
        absent = sorted({c for pair in project.package_price_codes for c in pair} - numeric)
    except ValueError as exc:
        return [*problems, str(exc)]
    if absent:
        problems.append(f"BREAKDOWN.package_items: mã {absent} không có số ở DON_GIA (dòng công thức không xuất sang web)")
    return problems


def _packages(project: Project) -> dict[str, Any]:
    """Chi phí theo gói (mọi phương án): tên khối trên form và từng dòng (tên, đơn vị, mã số lượng, mã giá gói). Thành tiền = số lượng × giá gói; mã đọc từ dữ liệu
    dự án, lõi JS không giữ mã nào. Dự án không khai thì dict rỗng (khoá không có trong dữ liệu xuất)."""
    items = project.breakdown.package_items
    if not items:
        return {}
    block = next(b for s in project.quote_form.sections for b in s.blocks if b.kind == "goi")
    return {"ten": block.name, "dong": [{"ten": it.name, "dvt": it.unit, "ma_sl": qty, "ma_gia": price}
                                          for it, (qty, price) in zip(items, project.package_price_codes)]}


def _shape_problems(project: Project) -> list[str]:
    return _zone_problems(project) + _deduction_problems(project) + _package_problems(project)


def _numeric_codes(project: Project) -> set[str]:
    """Mã đơn giá có số trong DON_GIA (dòng công thức như MEP, MEP_HAM không xuất sang web)."""
    return {r.code for r in project.unit_price.rows if not _is_formula(r.value)}


def _own_prices(project: Project) -> list[dict[str, Any]]:
    """Đơn giá cơ điện riêng theo khối: khối nào, mã hệ nào dùng mã đơn giá nào (theo thứ tự hệ trên form), mã dòng cộng, mã số chốt (đọc ở dòng Kiểm
    "tổng các hệ của khối trừ số chốt"; không có dòng Kiểm thì None)."""
    numeric = _numeric_codes(project)
    chot = {m[1]: m[2] for m in (_CHECK_FORMULA.match(c.formula) for c in (project.unit_price.check, *project.unit_price.extra_checks)) if m}
    deduct = any(o.deductions for o in project.options)
    roles = _block_roles(project)
    out: list[dict[str, Any]] = []
    for bp in project.unit_price.block_prices:
        codes = {code: bp.code_of(code) for code, _label in project.quote_form.systems}
        missing = sorted(c for c in codes.values() if c not in numeric)
        if missing or (chot.get(bp.total_code) and chot[bp.total_code] not in numeric):
            raise ValueError(f"Khối {bp.block!r}: mã đơn giá riêng {missing or [chot[bp.total_code]]} không có số ở DON_GIA (dòng công thức không xuất sang web)")
        if deduct and roles.get(bp.block) in (ROLE_PODIUM, ROLE_TOWER):
            raise ValueError(f"Khối {bp.block!r} có đơn giá riêng nhưng là khối đế hoặc tháp của phương án giảm trừ: web chưa mô hình hoá")
        out.append({"khoi": bp.block, "ma_he": codes, "ma_cong": bp.total_code, "ma_so_chot": chot.get(bp.total_code)})
    return out


def _zone_group(project: Project, section: FormSection, block: FormBlock) -> str:
    """Nhóm mặt bằng (khu vực cơ điện của trang) ứng với một khối của form; khối form phải đúng bằng một nhóm, không hơn không kém."""
    by_group: dict[str, list[str]] = {}
    for f in (f for f in project.area.floors if f.block == section.block):
        by_group.setdefault(f.mep_plan, []).append(f.name)
    ref = block.area
    group: str | None = None
    if ref is not None and ref.kind == "floor":
        group = next((g for g, names in by_group.items() if ref.key in names), None)
        ok = group is not None and by_group[group] == [ref.key]
    elif ref is not None and ref.kind == "group":
        group, ok = ref.key, ref.key in by_group
    elif ref is not None and ref.kind == "block":
        group = next(iter(by_group)) if len(by_group) == 1 else None
        ok = group is not None and ref.key == section.block
    else:
        ok = False
    if not ok or group is None:
        raise ValueError(f"Mục {section.code}, khối {block.name!r}: diện tích {ref.kind if ref else None} {ref.key if ref else ''!r} không đúng bằng một khu vực "
                         f"(nhóm mặt bằng) của khối {section.block!r}")
    return group


def _room_rates(project: Project) -> list[dict[str, str]]:
    """Tỷ lệ phòng kỹ thuật từng khu vực cơ điện: dòng Technical Room = PKT + tỷ lệ × tổng các dòng cơ điện của khu vực."""
    numeric = _numeric_codes(project)
    roles = _block_roles(project)
    deduct = any(o.deductions for o in project.options)
    out: list[dict[str, str]] = []
    for section in project.quote_form.sections:
        for block in (b for b in section.blocks if b.room_rate_code):
            if block.room_rate_code not in numeric or "PKT" not in numeric:
                raise ValueError(f"Mục {section.code}, khối {block.name!r}: mã tỷ lệ {block.room_rate_code!r} và mã PKT phải có số ở DON_GIA")
            if deduct and roles.get(section.block or "") in (ROLE_PODIUM, ROLE_TOWER):
                raise ValueError(f"Mục {section.code}: phòng kỹ thuật tính theo tỷ lệ ở khối đế hoặc tháp của phương án giảm trừ: web chưa mô hình hoá")
            out.append({"khoi": section.block or "", "nhom": _zone_group(project, section, block), "ma": block.room_rate_code})
    pairs = [(x["khoi"], x["nhom"]) for x in out]
    if len(set(pairs)) != len(pairs):
        raise ValueError(f"Hai khối của form dùng chung một khu vực cơ điện cho tỷ lệ phòng kỹ thuật: {pairs}")
    return out


def _boundaries(project: Project) -> dict[str, Any]:
    """Ranh giới công việc: ghi chú chung của form (bỏ dấu "- " đầu dòng) và bảng đã gồm | không gồm. Không khai thì dict rỗng."""
    notes = [n[2:] if n.startswith("- ") else n for n in project.quote_form.common_notes]
    if any(n.startswith("=") for n in notes):
        raise ValueError("QUOTE_FORM.common_notes có ghi chú là công thức Excel: web chỉ nhận chữ")
    table = [{"hang_muc": b.item, "gom": b.included, "khong_gom": b.excluded, "can_cu": b.basis} for b in project.scope.boundaries]
    if any(str(v).startswith("=") for row in table for v in row.values()):
        raise ValueError("SCOPE.boundaries có ô là công thức Excel: web chỉ nhận chữ")
    out: dict[str, Any] = {}
    if notes:
        out["ghi_chu"] = notes
    if table:
        out["bang"] = table
    return out


def _options(project: Project) -> list[dict[str, Any]]:
    """Phương án: tên và mô tả của form; `phoi_hop` = có xung đột và bản vẽ combine (OptionSpec.has_services); `giam_tru` = có dòng giảm trừ.
    Chỉ khi dự án khai: `truc_dung` = có combine trục đứng (OptionSpec.has_riser; không khai thì lõi JS lấy theo `phoi_hop`),
    `phoi_hop_theo_ty_le` = xung đột, bản vẽ combine chỉ tính trên phần có dựng (OptionSpec.services_by_ratio),
    `khoi` = các khối phương án dựng mô hình, `ma_sl_rieng` = mã số lượng gói riêng (mã chung → mã riêng)."""
    return [{"so": k, "ten": q.short_name, "mo_ta": q.scope, "phoi_hop": bool(o.has_services), "giam_tru": bool(o.deductions),
             **({"truc_dung": bool(o.includes_riser)} if o.has_riser is not None else {}),
             **({"phoi_hop_theo_ty_le": True} if o.services_by_ratio else {}),
             **({"khoi": list(o.block_scope)} if o.block_scope else {}), **({"ma_sl_rieng": dict(o.package_quantities)} if o.package_quantities else {})}
            for k, (q, o) in enumerate(zip(project.quote_form.options, project.options), 1)]


def _schedule(project: Project) -> list[dict[str, Any]]:
    """Chỉ các đợt có nội dung; đợt trống trong Excel để người dùng nhập thêm, web tự bù bằng padSchedule."""
    out: list[dict[str, Any]] = []
    for k, row in enumerate(project.payment.schedule, 1):
        if row.content is None:
            continue
        out.append({"dot": k, "noi_dung": row.content, "loai": row.kind, "nguong_thuc_hien": row.threshold or 0, "ty_le": row.share})
    return out


def _quantity_source(row: RoadmapRow, blocks: set[str], price_codes: set[str]) -> dict[str, str] | None:
    """Mẫu khối lượng của sheet LO_TRINH → nguồn có cấu trúc cho web. Mẫu lạ, khối hay mã đơn giá không có thì báo lỗi, không đoán."""
    text = row.quantity
    if not text:
        return None
    if _QUANTITY_TOTAL.fullmatch(text):
        return {"loai": SOURCE_TOTAL_AREA}
    by_block = _QUANTITY_BLOCK.fullmatch(text)
    if by_block:
        if by_block[1] not in blocks:
            raise ValueError(f"LO_TRINH bước {row.name!r}: khối {by_block[1]!r} không có tầng nào trong DIEN_TICH")
        return {"loai": SOURCE_BLOCK_AREA, "khoi": by_block[1]}
    by_price = _QUANTITY_PRICE.fullmatch(text)
    if by_price:
        if by_price[1] not in price_codes:
            raise ValueError(f"LO_TRINH bước {row.name!r}: mã đơn giá {by_price[1]!r} không xuất sang web (không có hoặc là công thức)")
        return {"loai": SOURCE_PRICE, "ma": by_price[1]}
    raise ValueError(f"LO_TRINH bước {row.name!r}: khối lượng {text!r} chưa có cách xuất sang web (nhận {{DT_TONG}}, {{DT_KHOI[khối]}}, {{DG[mã]}})")


def _roadmap(project: Project) -> dict[str, Any]:
    """Khối lộ trình: bước (khối lượng lấy từ đâu, bộ môn, bước đứng trước mặc định, đợt thanh toán) và bộ môn của bảng nhân lực.
    KHÔNG xuất năng suất, số người, ngày: các ô đó để trống tới khi người dùng nhập."""
    spec = project.roadmap
    blocks = {fl.block for fl in project.area.floors}
    price_codes = {row.code for row in project.unit_price.rows if not _is_formula(row.value)}
    steps: list[dict[str, Any]] = []
    for row in spec.rows:
        source = _quantity_source(row, blocks, price_codes)
        steps.append({
            "ten": row.name, "can_cu": row.basis, "dvt": row.unit,
            "loai_kl": row.workload if source else None, "nguon_kl": source,
            "bo_mon": list(row.staffing_codes), "buoc_truoc": row.predecessor,
            "dot_thanh_toan": None if row.payment_index is None else row.payment_index + 1,
        })
    return {"bo_mon": [{"ma": d.code, "ten": d.name} for d in spec.staffing], "buoc": steps, "ngay_nghi_toi_da": MAX_HOLIDAYS}


def export_project(project: Project) -> dict[str, Any]:
    """Dict theo khuôn `web/data/<mã>.js` (thứ tự khoá giữ như tệp web hiện có, trường hình dạng thêm sau). Dự án có chỗ web không mô hình hoá thì báo ValueError."""
    blocks = _blocks(project)  # khối, vai trò, tháp: lỗi khai báo cơ bản báo trước các lỗi mô hình hoá bên dưới
    towers = _towers(project)
    problems = _shape_problems(project)
    if problems:
        raise ValueError(f"Dự án {project.code!r} có chỗ trang web không biết tính, không xuất để khỏi ra số sai:\n- " + "\n- ".join(problems))
    data: dict[str, Any] = {
        "ma": project.code,
        "ten": project.name,
        "dia_diem": project.address,
        "lod": project.quote_form.model_level_label,
        "nguon_dien_tich": project.area.source,
        "khoi": blocks,
        "thap": towers,
        "tang": _floors(project),
        "he_co_dien": _systems(project),
        "don_gia": _prices(project),
        "muc": _sections(project),
        "ten_muc": {s.code: s.title for s in project.quote_form.sections},
        "phuong_an": _options(project),
        "phuong_an_goc": project.reference_number,
        "lich_thanh_toan": _schedule(project),
        "ghi_chu_lich": rewrite_text(project.payment.schedule_note, project.client_rewrites) or "",  # trang là một tệp dễ chuyển tiếp: bỏ tên hợp đồng khác
        "lo_trinh": _roadmap(project),
    }
    # khoá chỉ có khi dự án khai (dự án không khai thì dữ liệu ra y như trước); xếp cạnh trường cùng nhóm
    extra = {"gia_rieng_khoi": (_own_prices(project), "he_co_dien"), "ty_le_phong_kt": (_room_rates(project), "muc"), "chi_phi_goi": (_packages(project), "ten_muc"),
             "ranh_gioi": (_boundaries(project), "ghi_chu_lich")}
    for key, (value, after) in extra.items():
        if value:
            data = {k: v for item in data.items() for k, v in ([item] + ([(key, value)] if item[0] == after else []))}
    return data


def render_js(data: dict[str, Any]) -> str:
    body = json.dumps(data, ensure_ascii=False, indent=2).replace("\n", "\n  ")
    return (
        f"{HEADER_COMMENT}\n"
        "(function (g) {\n"
        f"  var d = {body};\n"
        "  if (typeof module !== 'undefined' && module.exports) { module.exports = d; }\n"
        "  g.LP_DU_AN = g.LP_DU_AN || {};\n"
        "  g.LP_DU_AN[d.ma] = d;\n"
        "})(typeof globalThis !== 'undefined' ? globalThis : this);\n"
    )


def write_web_data(project: Project, out_path: str | Path) -> Path:
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render_js(export_project(project)), encoding="utf-8")
    return out
