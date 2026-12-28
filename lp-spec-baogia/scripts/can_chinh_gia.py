# -*- coding: utf-8 -*-
"""Cân chỉnh đơn giá theo tổng mục tiêu bằng MILP (core/lp_baogia/calibration.py).

  py -3.13 scripts/can_chinh_gia.py --du-an da1 --ra "<thư mục ra>"
  py -3.13 scripts/can_chinh_gia.py --du-an da1 --thu --ra "<thư mục tạm>"

Chọn đơn giá KT, KC và từng hệ cơ điện của dự án (tuỳ chọn riêng từng khối) sao cho tổng phương án mục tiêu đạt
TỔNG MỤC TIÊU ± dung sai, mỗi đơn giá trong biên [thấp, cao], là bội số của bước làm tròn, lệch
ít nhất so với hiện tại (tổng lệch tuyệt đối có trọng số). Đầu vào đọc ở du_an/<mã>_can_chinh.json
(hoặc --can-chinh); trường còn null thì dừng, mã thoát 2, in đúng trường thiếu — không tự điền.
Cờ --thu dùng BỘ SỐ THỬ trong tệp này, mọi dòng in và tệp ra mang nhãn "SỐ THỬ" và chỉ ghi vào
thư mục tạm. Đơn giá riêng của khối (tầng hầm) đi theo giá chung khi hai giá đang bằng nhau; `theo_khoi` thì thành biến riêng.
Cờ --excel dựng thêm <ra>/<mã>_de_xuat.xlsx theo giá đề xuất (mọi công thức còn sống), cho Excel tính lại và so tổng với MILP.
Script chỉ ĐỀ XUẤT: ghi can_chinh.json, can_chinh.md vào --ra; không sửa du_an/<mã>.py
hay file Excel đã giao. Mã thoát: 0 có lời giải; 1 lời giải trượt kiểm độc lập hoặc Excel ra tổng khác MILP; 2 thiếu đầu vào; 3 không khả thi
(báo cáo vẫn ghi, kèm khoảng tổng đạt được).
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
from dataclasses import dataclass, replace
from pathlib import Path
from types import ModuleType
from typing import Any, Mapping, Sequence

SKILL_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL_ROOT / "core"))


def _import_calibration() -> ModuleType:
    """Ưu tiên gói core; core đang dở (lỗi import ở module khác) thì nạp thẳng tệp calibration.py."""
    try:
        from lp_baogia import calibration  # noqa: WPS433

        return calibration
    except ImportError:
        path = SKILL_ROOT / "core" / "lp_baogia" / "calibration.py"
        spec = importlib.util.spec_from_file_location("lp_baogia_calibration_standalone", path)
        if spec is None or spec.loader is None:
            raise
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)
        return module


cal = _import_calibration()

TRIAL_LABEL = "SỐ THỬ — KHÔNG PHẢI MỤC TIÊU HAY BIÊN THẬT"
EXIT_VERIFY_FAILED = 1
EXIT_MISSING_INPUT = 2
EXIT_INFEASIBLE = 3
# DỮ LIỆU WEB DỰ PHÒNG (chỉ dùng khi không nạp được du_an/<mã>.py): web/data/<mã>.js không ghi khối nào là khối đế, khối tháp, hệ cơ điện nào,
# phương án nào có phối hợp hay giảm trừ, vì lõi JS web/core/bao-gia-core.js gắn cứng đúng 3 phương án và 4 hệ P M F E (web nằm ngoài đợt
# gỡ gắn cứng T37). Dữ liệu từ du_an/<mã>.py đọc mọi thứ này từ Project nên không dùng các hằng dưới đây.
FALLBACK_PODIUM = "Khối đế"
FALLBACK_TOWER = "Khối tháp"
FALLBACK_MEP_CODES: tuple[str, ...] = ("P", "M", "F", "E")
FALLBACK_NAMES = {"KT": "Kiến trúc", "KC": "Kết cấu", "P": "Cấp thoát nước", "M": "ĐHKK và thông gió", "F": "Phòng cháy chữa cháy", "E": "Điện, điện nhẹ, BMS"}

# Bộ số thử: chỉ để chứng minh cơ chế; KHÔNG phải tổng mục tiêu hay biên thật của dự án nào. Dự án có bộ mã khác thì `trial_raw` dựng bộ thử từ giá hiện tại.
MAX_RESOLVE = 6  # số lần giải lại tối đa khi tổng có phần không tuyến tính
TRIAL_STEP = 100  # bước làm tròn (đồng) của bộ số thử


@dataclass(frozen=True)
class CalibrationInput:
    option: int
    target: float
    tolerance: float
    step: float
    by_block: bool
    bounds: Mapping[str, tuple[float, float, float]]  # mã -> (thấp, cao, trọng số)


# ---------------------------------------------------------------- dữ liệu dự án
def _quote_data_from_floors(floors: Sequence[Mapping[str, Any]], prices: Mapping[str, float], tower: str, podium: str,
                            mep_codes: Sequence[str], options: Mapping[int, Any]) -> Any:
    """Gom tầng theo khối (thứ tự xuất hiện): diện tích sàn, TMDV, số khu vực cơ điện (nhóm mặt bằng).
    `podium` là khối có giảm trừ theo diện tích TMDV ở phương án 2 ("" = dự án không giảm trừ kiểu này)."""
    order: list[str] = []
    agg: dict[str, list[Any]] = {}
    for f in floors:
        block = f["khoi"]
        if block not in agg:
            order.append(block)
            agg[block] = [0.0, 0.0, set()]
        agg[block][0] += float(f["dt_san"])
        agg[block][1] += float(f.get("dt_tmdv") or 0.0)
        agg[block][2].add(f["nhom"])
    blocks = tuple(cal.BlockArea(b, agg[b][0], agg[b][1], len(agg[b][2])) for b in order)
    return cal.QuoteData(blocks, dict(prices), podium, tower, tuple(mep_codes), dict(options))


def read_web_data(path: Path) -> dict[str, Any]:
    text = path.read_text(encoding="utf-8")
    head = "var d = "
    start = text.index(head) + len(head)
    end = text.index("\n  if (typeof module", start)
    return json.loads(text[start:end].rstrip().rstrip(";"))


def option_rules_of(project: Any) -> dict[int, Any]:
    """Quy tắc từng phương án của dự án: có phối hợp (xung đột, bản vẽ combine) khi OptionSpec.has_services; có trục đứng khi OptionSpec.includes_riser;
    có giảm trừ khi OptionSpec.deductions không rỗng."""
    return {k: cal.OptionRule(combine=o.has_services, vertical=o.includes_riser, deduct=bool(o.deductions),
                               blocks=o.block_scope, package_quantities=tuple(o.package_quantities.items()),
                               services_by_ratio=o.services_by_ratio) for k, o in enumerate(project.options, 1)}


def discipline_names(code: str) -> dict[str, str]:
    """Tên bộ môn theo mã (KT, KC và từng hệ cơ điện) của dự án; không nạp được dự án thì dùng tên của dữ liệu web dự phòng."""
    try:
        from lp_baogia import load_project

        project = load_project(code)
        return {d.code: d.name for d in (*project.construction, *project.mep_systems)}
    except Exception:  # noqa: BLE001 — chỉ để có nhãn đẹp trong báo cáo; mã bộ môn vẫn đúng
        return dict(FALLBACK_NAMES)


def load_quote_data(code: str) -> tuple[Any, str]:
    """Trả (QuoteData, nguồn). Thử core trước; core hỏng thì đọc web/data/<mã>.js (xem ghi chú FALLBACK_*)."""
    try:
        from lp_baogia import load_project

        project = load_project(code)
        floors = [{"khoi": f.block, "nhom": f.mep_plan, "dt_san": f.total, "dt_tmdv": f.sub_areas[0]} for f in project.area.floors]
        prices = {r.code: float(r.value) for r in project.unit_price.rows if not isinstance(r.value, str)}
        data = _quote_data_from_floors(floors, prices, project.area.tower_block, project.area.podium_block, project.system_codes, option_rules_of(project))
        data = replace(data, **cal.own_price_fields(project))
        return data, f"du_an/{code}.py"
    except Exception as e:  # noqa: BLE001 — core đang được agent khác sửa; ghi lý do rồi dùng dự phòng
        web = SKILL_ROOT / "web" / "data" / f"{code}.js"
        if not web.is_file():
            raise FileNotFoundError(f"Không nạp được du_an/{code}.py ({e}) và không có {web}") from e
        d = read_web_data(web)
        prices = {k: float(v["gia_tri"]) for k, v in d["don_gia"].items()}
        rules = {1: cal.OptionRule(True, True, False), 2: cal.OptionRule(False, False, True), 3: cal.OptionRule(False, False, False)}
        data = _quote_data_from_floors(d["tang"], prices, FALLBACK_TOWER, FALLBACK_PODIUM, FALLBACK_MEP_CODES, rules)
        return data, f"web/data/{code}.js (dự phòng, core lỗi: {type(e).__name__})"


def calibration_codes(data: Any) -> tuple[str, ...]:
    """Mã đơn giá cân chỉnh: KT, KC và từng hệ cơ điện của dự án."""
    return (*cal.CONSTRUCTION_CODES, *data.mep_codes)


# ---------------------------------------------------------------- đầu vào cân chỉnh
def required_fields(codes: Sequence[str]) -> list[str]:
    fields = ["phuong_an_muc_tieu", "tong_muc_tieu", "dung_sai", "buoc_lam_tron", "theo_khoi"]
    for code in codes:
        fields += [f"bien.{code}.thap", f"bien.{code}.cao"]
    return fields


def missing_fields(raw: Mapping[str, Any], codes: Sequence[str]) -> list[str]:
    missing: list[str] = []
    for field in required_fields(codes):
        node: Any = raw
        for part in field.split("."):
            node = node.get(part) if isinstance(node, Mapping) else None
        if node is None:
            missing.append(field)
    return missing


def _list_words(items: Sequence[int]) -> str:
    texts = [str(x) for x in items]
    return texts[0] if len(texts) == 1 else f"{', '.join(texts[:-1])} hoặc {texts[-1]}"


def input_from_raw(raw: Mapping[str, Any], codes: Sequence[str], options: Mapping[int, Any]) -> CalibrationInput:
    option = int(raw["phuong_an_muc_tieu"])
    if option not in options:
        raise ValueError(f"phuong_an_muc_tieu phải là {_list_words(sorted(options))}, đang là {option}")
    bounds: dict[str, tuple[float, float, float]] = {}
    for code in codes:
        b = raw["bien"][code]
        weight = 1.0 if b.get("trong_so") is None else float(b["trong_so"])
        bounds[code] = (float(b["thap"]), float(b["cao"]), weight)
    return CalibrationInput(option, float(raw["tong_muc_tieu"]), float(raw["dung_sai"]), float(raw["buoc_lam_tron"]), bool(raw["theo_khoi"]), bounds)


def build_problem(data: Any, inp: CalibrationInput, names: Mapping[str, str] | None = None, mep_rate: float | None = None) -> Any:
    """Biến = các bộ môn của dự án (KT, KC, từng hệ cơ điện; × khối nếu theo_khoi); biên theo mã bộ môn áp cho mọi khối của mã đó."""
    codes = calibration_codes(data)
    names = names or {}
    current = cal.expand_prices(data, codes, inp.by_block, tie_own=True)
    variables = []
    for key, cur in current.items():
        code = key.split("|")[0]
        lo, hi, w = inp.bounds[code]
        label = names.get(code, code) + (f" — {key.split('|')[1]}" if "|" in key else "")
        variables.append(cal.PriceVar(key, cur, lo, hi, w, label))
    total = cal.linear_total(data, inp.option, codes, inp.by_block, tie_own=True, mep_rate=mep_rate)
    return cal.CalibrationProblem(tuple(variables), total, inp.target, inp.tolerance, inp.step)


def solve_exact(data: Any, inp: CalibrationInput, names: Mapping[str, str], time_limit: float) -> tuple[Any, Any, bool]:
    """Giải, rồi giải lại với đơn giá cơ điện vừa tìm được tới khi tổng tính đúng cũng nằm trong dung sai: phương án có bản vẽ combine giảm theo tỷ lệ
    khối tháp có một phần không tuyến tính nhỏ. Trả (bài toán, lời giải, tổng tính đúng có đạt không)."""
    codes, rate = calibration_codes(data), None
    problem = result = None
    for _ in range(MAX_RESOLVE):
        problem = build_problem(data, inp, names, rate)
        result = cal.solve_calibration(problem, time_limit=time_limit)
        if not result.prices:
            return problem, result, True
        if abs(cal.totals_for(data, result.prices, codes, inp.by_block, tie_own=True)[inp.option] - inp.target) <= inp.tolerance + 1:  # +1 đ: làm tròn tổng
            return problem, result, True
        rate = cal.tower_mep_rate(data, result.prices, codes, inp.by_block, tie_own=True)
    return problem, result, False


# ---------------------------------------------------------------- báo cáo
def _vnd(x: float | None) -> str:
    return "—" if x is None else f"{round(x):,}".replace(",", ".")


def build_report(data: Any, inp: CalibrationInput, problem: Any, result: Any, verify: Any, meta: Mapping[str, Any]) -> dict[str, Any]:
    current = {v.code: v.current for v in problem.variables}
    codes = calibration_codes(data)
    old_totals = cal.totals_for(data, current, codes, inp.by_block, tie_own=True)
    new_totals = cal.totals_for(data, result.prices, codes, inp.by_block, tie_own=True) if result.prices else None
    rows = []
    for v in problem.variables:
        new = result.prices.get(v.code) if result.prices else None
        rows.append({"ma": v.code, "ten": v.label, "hien_tai": v.current, "moi": new, "chenh": None if new is None else new - v.current,
                     "bien_thap": v.low, "bien_cao": v.high, "trong_so": v.weight,
                     "cham_bien": "thấp" if v.code in result.binding_low else ("cao" if v.code in result.binding_high else "")})
    report: dict[str, Any] = {"nhan": meta.get("label")}
    report.update({
        "du_an": meta["code"], "nguon_du_lieu": meta["source"], "phuong_an_muc_tieu": inp.option,
        "tong_muc_tieu": inp.target, "dung_sai": inp.tolerance, "buoc_lam_tron": inp.step, "theo_khoi": inp.by_block,
        "trang_thai": result.status.value, "giay_giai": round(result.solve_seconds, 3), "ghi_chu": list(result.notes),
        "tong_dat_duoc_trong_bien": {"nho_nhat": result.achievable_min, "lon_nhat": result.achievable_max},
        "tong_moi_phuong_an_muc_tieu": new_totals[inp.option] if new_totals else result.total, "lech_co_trong_so": result.deviation,
        "kiem_doc_lap": None if verify is None else {"dat": verify.ok, "loi": list(verify.errors)},
        "don_gia": rows,
        "tong_cac_phuong_an": {"cu": {str(k): v for k, v in old_totals.items()}, "moi": None if new_totals is None else {str(k): v for k, v in new_totals.items()}},
        "he_so_tong": {"phuong_an": inp.option, "coef": dict(problem.total.coef), "hang_so": problem.total.constant},
        "khoi": [{"ten": b.name, "dien_tich_m2": b.area, "tmdv_m2": b.tmdv, "so_khu_vuc": b.zones} for b in data.blocks],
        "luu_y": "Chỉ là đề xuất: không sửa du_an/<mã>.py hay file Excel; anh Long quyết định rồi mới cập nhật DON_GIA.",
    })
    return report


def render_markdown(report: Mapping[str, Any]) -> str:
    label = report.get("nhan")
    title = f"Cân chỉnh đơn giá — {report['du_an'].upper()} — phương án {report['phuong_an_muc_tieu']}"
    out = [f"# [{label}] {title}" if label else f"# {title}", ""]
    if label:
        out += [f"> {label}. Tổng mục tiêu, biên và trọng số dưới đây là số đặt ra để thử cơ chế; không dùng để báo giá.", ""]
    rng = report["tong_dat_duoc_trong_bien"]
    out += ["## Kết quả", "", "| Chỉ tiêu | Giá trị |", "|---|---|",
            f"| Trạng thái bộ giải | {report['trang_thai']} ({report['giay_giai']} s) |",
            f"| Tổng mục tiêu ± dung sai | {_vnd(report['tong_muc_tieu'])} ± {_vnd(report['dung_sai'])} đ |",
            f"| Tổng mới của phương án mục tiêu | {_vnd(report['tong_moi_phuong_an_muc_tieu'])} đ |",
            f"| Khoảng tổng đạt được trong biên | {_vnd(rng['nho_nhat'])} → {_vnd(rng['lon_nhat'])} đ |",
            f"| Tổng lệch có trọng số (Σ trọng số × \\|mới − cũ\\|) | {_vnd(report['lech_co_trong_so'])} |",
            f"| Kiểm độc lập | {'—' if report['kiem_doc_lap'] is None else ('ĐẠT' if report['kiem_doc_lap']['dat'] else 'TRƯỢT')} |",
            f"| Bước làm tròn / theo khối | {report['buoc_lam_tron']:g} đ / {'có' if report['theo_khoi'] else 'không'} |",
            f"| Nguồn dữ liệu | {report['nguon_du_lieu']} |", ""]
    out += [f"- {n}" for n in report["ghi_chu"]]
    out += ["", "## Đơn giá cũ → mới" + (f" — {label}" if label else ""), "",
            "| Mã | Bộ môn | Hiện tại | Mới | Chênh | Biên thấp | Biên cao | Trọng số | Chạm biên |", "|---|---|---:|---:|---:|---:|---:|---:|---|"]
    for r in report["don_gia"]:
        out.append(f"| {r['ma']} | {r['ten']} | {_vnd(r['hien_tai'])} | {_vnd(r['moi'])} | {_vnd(r['chenh'])} | {_vnd(r['bien_thap'])} | {_vnd(r['bien_cao'])} | {r['trong_so']:g} | {r['cham_bien']} |")
    t = report["tong_cac_phuong_an"]
    out += ["", "## Tổng các phương án cũ → mới (chưa VAT)", "", "| Phương án | Cũ | Mới | Chênh |", "|---|---:|---:|---:|"]
    for k in t["cu"]:
        new = None if t["moi"] is None else t["moi"][k]
        out.append(f"| {k}{' (mục tiêu)' if int(k) == report['phuong_an_muc_tieu'] else ''} | {_vnd(t['cu'][k])} | {_vnd(new)} | {_vnd(None if new is None else new - t['cu'][k])} |")
    out += ["", f"_{report['luu_y']}_", ""]
    return "\n".join(out)


# ---------------------------------------------------------------- CLI
def is_temp_path(path: Path) -> bool:
    roots = {Path(tempfile.gettempdir()).resolve()}
    for key in ("TEMP", "TMP"):
        if os.environ.get(key):
            roots.add(Path(os.environ[key]).resolve())
    target = path.resolve()
    return any(target == r or r in target.parents for r in roots)


def _parse(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--du-an", dest="code", required=True)
    parser.add_argument("--ra", dest="out_dir", required=True, help="thư mục ghi can_chinh.json, can_chinh.md")
    parser.add_argument("--can-chinh", dest="input_path", default=None, help="tệp JSON đầu vào (mặc định du_an/<mã>_can_chinh.json)")
    parser.add_argument("--thu", dest="trial", action="store_true", help=f"dùng bộ số thử trong tệp này ({TRIAL_LABEL}); chỉ ghi vào thư mục tạm")
    parser.add_argument("--excel", action="store_true", help="dựng thêm file Excel theo giá đề xuất và so tổng Excel với MILP")
    parser.add_argument("--gioi-han-giay", dest="time_limit", type=float, default=30.0)
    return parser.parse_args(argv)


def trial_raw(data: Any) -> dict[str, Any]:
    """Bộ SỐ THỬ suy từ giá hiện tại: biên ±25 % (làm tròn theo bước), mục tiêu = tổng hiện tại của phương án đầu cộng 1 %.
    Vẫn là số thử mang nhãn, không phải biên hay mục tiêu thật; không gắn cứng con số của dự án nào nên đổi đơn giá không làm hỏng."""
    codes = calibration_codes(data)
    step = TRIAL_STEP
    bien = {c: {"thap": step * round(0.75 * data.prices[c] / step), "cao": step * round(1.25 * data.prices[c] / step), "trong_so": 1} for c in codes}
    option = min(data.options)
    current = cal.totals_for(data, cal.expand_prices(data, codes, False), codes, False)[option]
    return {"phuong_an_muc_tieu": option, "tong_muc_tieu": round(current * 1.01), "dung_sai": max(round(current * 0.002), step), "buoc_lam_tron": step,
            "theo_khoi": False, "bien": bien}


def _load_input(args: argparse.Namespace, say: Any, data: Any) -> CalibrationInput | None:
    codes = calibration_codes(data)
    if args.trial:
        return input_from_raw(trial_raw(data), codes, data.options)
    path = Path(args.input_path) if args.input_path else SKILL_ROOT / "du_an" / f"{args.code}_can_chinh.json"
    if not path.is_file():
        say(f"Không thấy tệp đầu vào: {path}")
        return None
    raw = json.loads(path.read_text(encoding="utf-8"))
    missing = missing_fields(raw, codes)
    if missing:
        say(f"Tệp {path} còn {len(missing)} trường chưa nhập (ghi_chu: {raw.get('ghi_chu', '')!s}). Không tự điền. Trường thiếu:")
        for m in missing:
            say(f"  - {m}")
        say("Muốn xem cơ chế chạy với số thử có nhãn: thêm cờ --thu và --ra trỏ vào thư mục tạm.")
        return None
    return input_from_raw(raw, codes, data.options)


def _write_excel(code: str, prices: Mapping[str, float], totals: Mapping[str, float], out_dir: Path, label: str | None, say: Any) -> int:
    """Dựng Excel theo giá đề xuất, cho Excel thật tính lại rồi so ba tổng với MILP: hai đường tính độc lập phải ra cùng số."""
    from lp_baogia import build_workbook, load_project, resolve_logo_path
    from lp_baogia.price_proposal import apply_prices
    from lp_baogia.shape import shape_of_project
    from lp_baogia.totals_check import excel_totals

    out = out_dir / f"{code}_de_xuat.xlsx"
    try:
        project = apply_prices(load_project(code), prices, label)
        build_workbook(project, out, resolve_logo_path())
    except ValueError as e:
        say(f"Không dựng được Excel đề xuất: {e}")
        return EXIT_VERIFY_FAILED
    done = subprocess.run(["powershell", "-NoProfile", "-File", str(SKILL_ROOT / "scripts" / "tinh_lai.ps1"), "-Path", str(out.resolve()), "-Luu"],
                          capture_output=True, text=True, encoding="utf-8", errors="replace", check=False)
    if done.returncode != 0:
        say(f"Excel không tính lại được {out.name}: {done.stdout.strip()[-200:]}")
        return EXIT_VERIFY_FAILED
    excel = [round(t[0]) for t in excel_totals(out, shape_of_project(project).quote_sheets)]
    want = [round(totals[k]) for k in sorted(totals, key=int)]
    say(f"Đã dựng {out}; tổng Excel {' / '.join(_vnd(x) for x in excel)} {'KHỚP' if excel == want else 'LỆCH'} MILP.")
    return 0 if excel == want else EXIT_VERIFY_FAILED


def main(argv: Sequence[str] | None = None) -> int:
    args = _parse(argv)
    label = TRIAL_LABEL if args.trial else None
    prefix = f"[{label}] " if label else ""

    def say(msg: str) -> None:
        print(prefix + msg)

    out_dir = Path(args.out_dir)
    if args.trial and not is_temp_path(out_dir):
        say(f"Với --thu chỉ được ghi vào thư mục tạm ({tempfile.gettempdir()}); --ra đang là {out_dir}")
        return EXIT_MISSING_INPUT
    data, source = load_quote_data(args.code)
    inp = _load_input(args, say, data)
    if inp is None:
        return EXIT_MISSING_INPUT
    problem, result, exact = solve_exact(data, inp, discipline_names(args.code), args.time_limit)
    current = {v.code: v.current for v in problem.variables}
    old_totals = cal.totals_for(data, current, calibration_codes(data), inp.by_block, tie_own=True)
    say(f"Dự án {args.code}; dữ liệu từ {source}; {len(problem.variables)} đơn giá biến; tổng hiện tại " + " · ".join(f"PA{k} {_vnd(v)}" for k, v in old_totals.items()) + " đ.")
    say(f"Mục tiêu: phương án {inp.option} = {_vnd(inp.target)} ± {_vnd(inp.tolerance)} đ; bước {inp.step:g} đ; theo khối: {'có' if inp.by_block else 'không'}.")
    say(f"Trạng thái: {result.status.value}; khoảng tổng đạt được trong biên [{_vnd(result.achievable_min)}, {_vnd(result.achievable_max)}] đ.")
    for n in result.notes:
        say(f"  - {n}")
    verify = None
    if result.prices:
        verify = cal.verify_calibration(problem, result.prices)
        new_total = cal.totals_for(data, result.prices, calibration_codes(data), inp.by_block, tie_own=True)[inp.option]
        if not verify.ok:
            say(f"verify_calibration TRƯỢT: {list(verify.errors)}")
            return EXIT_VERIFY_FAILED
        say(f"verify_calibration ĐẠT; tổng mới {_vnd(new_total)} đ; lệch có trọng số {result.deviation:,.0f}; chạm biên thấp {list(result.binding_low)}, cao {list(result.binding_high)}.")
    if not exact:
        say(f"Giải lại {MAX_RESOLVE} lần mà tổng tính đúng vẫn ngoài dung sai: nới dung sai hoặc biên.")
        return EXIT_VERIFY_FAILED
    report = build_report(data, inp, problem, result, verify, {"label": label, "code": args.code, "source": source})
    for r in report["don_gia"]:
        say(f"  {r['ma']:<14} {_vnd(r['hien_tai']):>10} → {_vnd(r['moi']):>10}  ({_vnd(r['chenh'])}) {r['cham_bien']}")
    t = report["tong_cac_phuong_an"]
    say(f"  Tổng {len(t['cu'])} phương án cũ → mới: " + "; ".join(f"PA{k} {_vnd(t['cu'][k])} → {_vnd(None if t['moi'] is None else t['moi'][k])}" for k in t["cu"]))
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "can_chinh.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    (out_dir / "can_chinh.md").write_text(render_markdown(report), encoding="utf-8")
    say(f"Đã ghi {out_dir / 'can_chinh.json'} và {out_dir / 'can_chinh.md'} (chỉ đề xuất, không sửa dữ liệu dự án).")
    if not result.prices:
        return EXIT_INFEASIBLE
    return _write_excel(args.code, result.prices, t["moi"], out_dir, label, say) if args.excel else 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
