# -*- coding: utf-8 -*-
"""Xếp lịch lộ trình dựng mô hình BIM bằng MILP (core/lp_baogia/scheduling.py).

  py -3.13 scripts/xep_lich.py --du-an da1 --phuong-an 3 --ra "<thư mục ra>"
  py -3.13 scripts/xep_lich.py --du-an da1 --phuong-an 1 --thu --ra "<thư mục tạm>"

Gói việc = khu vực × bộ môn. Khu vực: từng tầng hầm, từng tầng khối đế, từng NHÓM mặt
bằng khối tháp (tầng đầu tính đủ, tầng lặp nhân hệ số lặp), mái. Bộ môn: KT, KC và từng hệ
cơ điện của dự án (Project.mep_systems); mọi phương án CÓ PHỐI HỢP (OptionSpec.has_services) thêm gói XD mỗi khu vực,
phương án có combine trục đứng (OptionSpec.includes_riser) thêm
gói xung đột + combine (XD) mỗi khu vực và gói trục đứng (TD) mỗi tháp. `--phuong-an` nhận 1..số
phương án của dự án (dự án 2 phương án thì 3 bị từ chối).
Quan hệ: KT và KC của khu vực xong trước khi các hệ cơ điện của khu vực đó bắt đầu; XD của khu
vực sau các hệ cơ điện của khu vực; TD sau cơ điện mọi khu vực; thêm quan hệ tuỳ ý qua JSON.

Nhân lực đọc ở du_an/<mã>_nhan_luc.json (hoặc --nhan-luc), hoặc ngay từ file Excel báo giá đã tính lại
bằng --tu-excel "<xlsx>" (bảng NHÂN LỰC, ngày bắt đầu, ngày nghỉ ở sheet LO_TRINH). Trường còn null/để trống
thì dừng, mã thoát 2, in đúng các trường thiếu — không tự điền. Cờ --thu dùng BỘ SỐ THỬ ghi trong tệp này
để chứng minh cơ chế: mọi dòng in và tệp ra mang nhãn "SỐ THỬ — KHÔNG PHẢI NĂNG SUẤT THẬT"
và chỉ được ghi vào thư mục tạm của máy. Lịch luôn qua verify_schedule trước khi ghi; trượt
kiểm thì mã thoát 1. Ngày lịch bỏ thứ bảy, chủ nhật và danh sách ngày nghỉ.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import math
import os
import sys
import tempfile
import zipfile
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from types import ModuleType
from typing import Any, Mapping, Sequence

SKILL_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL_ROOT / "core"))


def _import_scheduling() -> ModuleType:
    """Ưu tiên gói core; core đang dở (lỗi import ở module khác) thì nạp thẳng tệp scheduling.py."""
    try:
        from lp_baogia import scheduling  # noqa: WPS433

        return scheduling
    except ImportError:
        path = SKILL_ROOT / "core" / "lp_baogia" / "scheduling.py"
        spec = importlib.util.spec_from_file_location("lp_baogia_scheduling_standalone", path)
        if spec is None or spec.loader is None:
            raise
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)
        return module


sched = _import_scheduling()

TRIAL_LABEL = "SỐ THỬ — KHÔNG PHẢI NĂNG SUẤT THẬT"
EXIT_VERIFY_FAILED = 1
EXIT_MISSING_INPUT = 2

CLASH = "XD"  # xung đột + combine theo khu vực (phương án có phối hợp), nhân lực bộ môn XD
RISER = "TD"  # combine trục đứng mỗi tháp (phương án có combine trục đứng), dùng nhân lực bộ môn XD
DEFAULT_TOWER_NAMES = ("A", "B")
TRIAL_DEFAULT_PRODUCTIVITY = 250  # SỐ THỬ cho bộ môn chưa có trong bộ số thử dưới đây (mã hệ cơ điện do dự án đặt)
TRIAL_DEFAULT_PEOPLE = 2

# DỮ LIỆU WEB DỰ PHÒNG (chỉ khi không nạp được du_an/<mã>.py): web/data/<mã>.js chỉ có dạng 3 phương án, 4 hệ P M F E của lõi JS web
# (web nằm ngoài đợt gỡ gắn cứng T37). Dữ liệu từ du_an/<mã>.py đọc bộ môn và phương án từ Project nên không dùng hằng này.
FALLBACK_NAMES = {"KT": "Kiến trúc", "KC": "Kết cấu", "P": "Cấp thoát nước", "M": "ĐHKK và thông gió", "F": "Phòng cháy chữa cháy", "E": "Điện, điện nhẹ, BMS"}
FALLBACK_MEP = ("P", "M", "F", "E")

# Bộ số thử: chỉ để chứng minh cơ chế chạy; KHÔNG phải năng suất hay nhân lực thật của dự án nào.
TRIAL_STAFFING: dict[str, Any] = {
    "nang_suat_m2_nguoi_ngay": {"KT": 300, "KC": 400, "P": 200, "M": 250, "F": 300, "E": 250, "XD": 500},
    "so_nguoi": {"KT": 3, "KC": 2, "P": 2, "M": 2, "F": 2, "E": 2, "XD": 2},
    "ngay_bat_dau": "2027-01-04",
    "ngay_nghi": ["2027-02-08", "2027-02-09", "2027-02-10", "2027-02-11", "2027-02-12"],
    "he_so_lap": 0.5,
    "truc_dung_ngay_cong": 10,
    "quan_he_them": [],
}


@dataclass(frozen=True)
class FloorRecord:
    name: str
    block: str
    group: str  # nhóm mặt bằng cơ điện
    area: float


@dataclass(frozen=True)
class Zone:
    name: str
    block: str
    floors: tuple[str, ...]
    area_total: float
    area_effective: float  # tầng đầu đủ + các tầng lặp × hệ số lặp


@dataclass(frozen=True)
class Plan:
    """Bộ môn và phương án của dự án: lấy từ Project (không gõ cứng 4 hệ cơ điện hay 3 phương án)."""

    construction: tuple[str, ...]  # mã bộ môn xây dựng (KT, KC)
    mep: tuple[str, ...]  # mã từng hệ cơ điện
    names: Mapping[str, str]  # mã bộ môn -> tên (gồm XD, TD)
    service_options: frozenset[int]  # các phương án có phối hợp (thêm gói XD mỗi khu vực và TD mỗi tháp)
    n_options: int
    option_blocks: Mapping[int, tuple[str, ...]] = field(default_factory=dict)  # phương án chỉ dựng một số khối -> các khối đó
    riser_options: frozenset[int] | None = None  # các phương án có combine trục đứng (gói TD mỗi tháp); None = như service_options

    @property
    def disciplines(self) -> tuple[str, ...]:
        return (*self.construction, *self.mep)

    def has_services(self, option: int) -> bool:
        return option in self.service_options

    def has_riser(self, option: int) -> bool:
        return option in (self.service_options if self.riser_options is None else self.riser_options)


def _plan_names(construction: Sequence[str], mep: Sequence[str], names: Mapping[str, str]) -> dict[str, str]:
    return {**{c: names.get(c, c) for c in (*construction, *mep)}, CLASH: "Xung đột + combine", RISER: "Combine trục đứng"}


# Mặc định của lời gọi hàm KHÔNG truyền `plan` (test cũ, mã ngoài): dạng dữ liệu web dự phòng (3 phương án, phương án 1 có phối hợp, 4 hệ P M F E).
# Đường chạy chính (`main`) luôn truyền `load_plan(mã dự án)`, nên dự án khác hình dạng đó không dùng mặc định này.
DEFAULT_PLAN = Plan(("KT", "KC"), FALLBACK_MEP, _plan_names(("KT", "KC"), FALLBACK_MEP, FALLBACK_NAMES), frozenset({1}), 3)


@dataclass(frozen=True)
class Staffing:
    productivity: Mapping[str, float]
    people: Mapping[str, int]
    start: date
    holidays: tuple[date, ...]
    repeat_factor: float
    riser_person_days: float | None
    extra_precedences: tuple[tuple[str, str], ...]


# ---------------------------------------------------------------- đọc dữ liệu dự án
def read_web_floors(path: Path) -> tuple[tuple[FloorRecord, ...], tuple[str, ...]]:
    """Đọc web/data/<mã>.js (JSON bọc trong hàm JS) — nguồn dự phòng khi du_an/<mã>.py đang dở."""
    text = path.read_text(encoding="utf-8")
    head = "var d = "
    start = text.index(head) + len(head)
    end = text.index("\n  if (typeof module", start)
    data = json.loads(text[start:end].rstrip().rstrip(";"))
    floors = tuple(FloorRecord(f["ten"], f["khoi"], f["nhom"], float(f["dt_san"])) for f in data["tang"])
    towers = tuple(k[len("can_"):].upper() for k in data["tang"][0] if k.startswith("can_")) or DEFAULT_TOWER_NAMES
    return floors, towers


def load_plan(code: str) -> Plan:
    """Bộ môn và phương án của dự án. Thử core trước; core hỏng thì dùng dạng dữ liệu web dự phòng (3 phương án, phương án 1 có phối hợp)."""
    try:
        from lp_baogia import load_project

        project = load_project(code)
        construction = tuple(d.code for d in project.construction)
        mep = tuple(d.code for d in project.mep_systems)
        names = {d.code: d.name for d in (*project.construction, *project.mep_systems)}
        services = frozenset(k for k, o in enumerate(project.options, 1) if o.has_services)
        risers = frozenset(k for k, o in enumerate(project.options, 1) if o.includes_riser)
        return Plan(construction, mep, _plan_names(construction, mep, names), services, project.n_options,
                    {k: o.block_scope for k, o in enumerate(project.options, 1) if o.block_scope}, risers)
    except Exception:  # noqa: BLE001 — core đang được sửa bởi agent khác; dùng dạng dự phòng của dữ liệu web
        return DEFAULT_PLAN


def load_floors(code: str) -> tuple[tuple[FloorRecord, ...], tuple[str, ...], str]:
    """Trả (tầng, tên tháp, nguồn). Thử core trước; core hỏng thì đọc web/data/<mã>.js."""
    try:
        from lp_baogia import load_project

        project = load_project(code)
        floors = tuple(FloorRecord(f.name, f.block, f.mep_plan, float(f.total)) for f in project.area.floors)
        return floors, tuple(project.area.tower_names), f"du_an/{code}.py"
    except Exception as e:  # noqa: BLE001 — core đang được sửa bởi agent khác; ghi lý do rồi dùng dự phòng
        web = SKILL_ROOT / "web" / "data" / f"{code}.js"
        if not web.is_file():
            raise FileNotFoundError(f"Không nạp được du_an/{code}.py ({e}) và không có {web}") from e
        floors, towers = read_web_floors(web)
        return floors, towers, f"web/data/{code}.js (dự phòng, core lỗi: {type(e).__name__})"


def zones_from_floors(floors: Sequence[FloorRecord], repeat_factor: float) -> tuple[Zone, ...]:
    """Gom tầng theo nhóm mặt bằng (thứ tự xuất hiện); tầng đầu tính đủ, tầng lặp nhân hệ số."""
    order: list[str] = []
    members: dict[str, list[FloorRecord]] = defaultdict(list)
    for f in floors:
        if f.group not in members:
            order.append(f.group)
        members[f.group].append(f)
    zones: list[Zone] = []
    for name in order:
        fls = members[name]
        total = sum(f.area for f in fls)
        effective = fls[0].area + sum(f.area for f in fls[1:]) * repeat_factor
        zones.append(Zone(name, fls[0].block, tuple(f.name for f in fls), total, effective))
    return tuple(zones)


# ---------------------------------------------------------------- nhân lực
def required_codes(option: int, plan: Plan = DEFAULT_PLAN) -> list[str]:
    """Mã bộ môn cần năng suất và số người: KT, KC và từng hệ cơ điện của dự án; phương án có phối hợp hay trục đứng thêm XD (xung đột + combine)."""
    return [*plan.disciplines, *([CLASH] if plan.has_services(option) or plan.has_riser(option) else [])]


def required_fields(option: int, plan: Plan = DEFAULT_PLAN) -> list[str]:
    codes = required_codes(option, plan)
    fields = [f"nang_suat_m2_nguoi_ngay.{c}" for c in codes] + [f"so_nguoi.{c}" for c in codes]
    fields += ["ngay_bat_dau", "ngay_nghi", "he_so_lap"]
    if plan.has_riser(option):
        fields.append("truc_dung_ngay_cong")
    return fields


def missing_fields(raw: Mapping[str, Any], option: int, plan: Plan = DEFAULT_PLAN) -> list[str]:
    """Các trường bắt buộc cho phương án còn null hoặc chưa có."""
    missing: list[str] = []
    for field in required_fields(option, plan):
        node: Any = raw
        for part in field.split("."):
            node = node.get(part) if isinstance(node, Mapping) else None
        if node is None:
            missing.append(field)
    return missing


def staffing_from_raw(raw: Mapping[str, Any], option: int, plan: Plan = DEFAULT_PLAN) -> Staffing:
    codes = required_codes(option, plan)
    productivity = {c: float(raw["nang_suat_m2_nguoi_ngay"][c]) for c in codes}
    people = {c: int(raw["so_nguoi"][c]) for c in codes}
    bad = [c for c in codes if productivity[c] <= 0 or people[c] < 1]
    if bad:
        raise ValueError(f"Năng suất phải > 0 và số người ≥ 1; sai ở bộ môn: {bad}")
    holidays = tuple(date.fromisoformat(d) for d in raw["ngay_nghi"])
    extra = tuple((str(a), str(b)) for a, b in raw.get("quan_he_them") or [])
    riser = raw.get("truc_dung_ngay_cong")
    return Staffing(productivity, people, date.fromisoformat(raw["ngay_bat_dau"]), holidays, float(raw["he_so_lap"]),
                    None if riser is None else float(riser), extra)


# ---------------------------------------------------------------- dựng bài toán
def task_id(discipline: str, zone: str) -> str:
    return f"{discipline}|{zone}"


def _area_task(discipline: str, zone: Zone, staffing: Staffing, plan: Plan) -> Any:
    person_days = zone.area_effective / staffing.productivity[discipline]
    return sched.Task(task_id(discipline, zone.name), discipline, max(1, math.ceil(person_days)), 1,
                      plan.names[discipline], zone.name, round(person_days, 2))


def build_problem(zones: Sequence[Zone], staffing: Staffing, option: int, tower_names: Sequence[str], plan: Plan = DEFAULT_PLAN) -> Any:
    """Gói việc và quan hệ theo phương án. Phương án giảm trừ dùng cùng diện tích như phương án đủ (hành lang, lõi chưa đo)."""
    tasks: list[Any] = []
    prec: list[tuple[str, str]] = []
    for zone in zones:
        for code in plan.disciplines:
            tasks.append(_area_task(code, zone, staffing, plan))
        for c in plan.construction:
            for m in plan.mep:
                prec.append((task_id(c, zone.name), task_id(m, zone.name)))
    if plan.has_services(option):
        for zone in zones:
            tasks.append(_area_task(CLASH, zone, staffing, plan))
            prec.extend((task_id(m, zone.name), task_id(CLASH, zone.name)) for m in plan.mep)
    if plan.has_riser(option):
        if staffing.riser_person_days is None:
            raise ValueError(f"Phương án {option} cần truc_dung_ngay_cong")
        all_mep = [task_id(m, z.name) for z in zones for m in plan.mep]
        for tower in tower_names:
            riser_id = task_id(RISER, f"Tháp {tower}")
            tasks.append(sched.Task(riser_id, CLASH, max(1, math.ceil(staffing.riser_person_days)), 1,
                                    plan.names[RISER], f"Tháp {tower}", staffing.riser_person_days))
            prec.extend((m, riser_id) for m in all_mep)
    prec.extend(staffing.extra_precedences)
    return sched.Problem(tuple(tasks), dict(staffing.people), tuple(prec))


# ---------------------------------------------------------------- xuất kết quả
def _calendar(staffing: Staffing, n_days: int) -> tuple[date, ...]:
    return sched.working_calendar(staffing.start, max(n_days, 1), staffing.holidays)


def _task_rows(problem: Any, schedule: Any, cal: Sequence[date], zones: Sequence[Zone]) -> list[dict[str, Any]]:
    zone_area = {z.name: z for z in zones}
    rows: list[dict[str, Any]] = []
    for t in problem.tasks:
        start = schedule.starts[t.id]
        end = start + t.duration
        zone = zone_area.get(t.zone)
        rows.append({
            "ma": t.id, "khu_vuc": t.zone, "bo_mon": t.discipline, "ten_bo_mon": t.label,
            "dien_tich_hieu_dung_m2": None if zone is None else round(zone.area_effective, 1),
            "ngay_cong": t.person_days, "thoi_luong_ngay": t.duration,
            "bat_dau_chi_so": start, "ket_thuc_chi_so": end,
            "bat_dau": cal[start].isoformat(), "ket_thuc": cal[end - 1].isoformat(),
        })
    rows.sort(key=lambda r: (r["bat_dau_chi_so"], r["ket_thuc_chi_so"], r["ma"]))
    return rows


def build_report(problem: Any, schedule: Any, verify: Any, staffing: Staffing, zones: Sequence[Zone], meta: Mapping[str, Any]) -> dict[str, Any]:
    """Dict ghi ra lich.json; nhãn số thử (nếu có) là khoá đầu tiên."""
    cal = _calendar(staffing, schedule.makespan)
    lb = schedule.lower_bound
    report: dict[str, Any] = {"nhan": meta.get("label")}
    report.update({
        "du_an": meta["code"], "phuong_an": meta["option"], "nguon_du_lieu_tang": meta["source"], "nguon_nhan_luc": meta.get("staffing_source"),
        "trang_thai": schedule.status.value, "nguon_lich": schedule.source,
        "makespan_ngay_lam_viec": schedule.makespan, "ngay_bat_dau": cal[0].isoformat(), "ngay_ket_thuc": cal[schedule.makespan - 1].isoformat(),
        "can_duoi_doc_lap": {"gia_tri": lb.value, "yeu_to": lb.binding, "theo_bo_mon": dict(lb.by_resource), "duong_gang": lb.critical_path},
        "can_duoi_tot_nhat": schedule.best_bound, "khoang_cach_ngay": schedule.gap_days,
        # can_duoi_doc_lap ở trên chỉ gồm cận tải và đường găng; hai trường dưới tách đủ bốn loại cận và nêu bằng chứng tối ưu.
        "can_duoi_theo_loai": dict(schedule.bounds.parts) if schedule.bounds is not None else {},
        "bang_chung_toi_uu": schedule.proof,
        "so_goi": len(problem.tasks), "so_quan_he": len(problem.precedences), "so_bien": schedule.n_variables,
        "so_rang_buoc": schedule.n_constraints, "giay_giai": round(schedule.solve_seconds, 2), "chan_troi_ngay": schedule.horizon,
        "buoc_luoi_ngay": schedule.bucket_days, "gioi_han_giay": meta["time_limit"],
        "hat_giong": schedule.seed, "giay_tim_kiem": round(schedule.search_seconds, 2), "so_lan_danh_gia": schedule.evaluations,
        "ghi_chu_bo_giai": list(schedule.notes),
        "kiem_doc_lap": {"dat": verify.ok, "loi": list(verify.errors)},
        "nhan_luc": {
            "nang_suat_m2_nguoi_ngay": dict(staffing.productivity), "so_nguoi": dict(staffing.people),
            "ngay_bat_dau": staffing.start.isoformat(), "ngay_nghi": [d.isoformat() for d in staffing.holidays],
            "he_so_lap": staffing.repeat_factor, "truc_dung_ngay_cong": staffing.riser_person_days,
            "quan_he_them": [list(p) for p in staffing.extra_precedences],
        },
        "khu_vuc": [{"ten": z.name, "khoi": z.block, "tang": list(z.floors), "dien_tich_m2": z.area_total, "dien_tich_hieu_dung_m2": round(z.area_effective, 1)} for z in zones],
        "goi": _task_rows(problem, schedule, cal, zones),
        "quan_he": [list(p) for p in problem.precedences],
    })
    return report


def _gantt_lines(problem: Any, schedule: Any, cal: Sequence[date]) -> list[str]:
    """Biểu đồ Gantt dạng chữ theo tuần (5 ngày làm việc một cột)."""
    weeks = math.ceil(schedule.makespan / 5)
    width = max(len(t.id) for t in problem.tasks) + 1
    legend = "; ".join(f"cột {w + 1} = tuần từ {cal[w * 5].strftime('%d/%m/%Y')}" for w in range(0, weeks, 4))
    lines = [f"Mỗi cột một tuần (5 ngày làm việc), dấu | mỗi 4 tuần. {legend}.", ""]
    tick = "".join(("|" if w % 4 == 0 else ".") for w in range(weeks))
    lines.append(f"{'Gói':<{width}}{tick}")
    ordered = sorted(problem.tasks, key=lambda t: (schedule.starts[t.id], t.zone, t.id))
    for t in ordered:
        s, e = schedule.starts[t.id], schedule.starts[t.id] + t.duration
        cells = "".join("#" if (w * 5 < e and (w + 1) * 5 > s) else "." for w in range(weeks))
        lines.append(f"{t.id:<{width}}{cells}")
    return lines


def render_markdown(report: Mapping[str, Any], problem: Any, schedule: Any, staffing: Staffing, plan: Plan = DEFAULT_PLAN) -> str:
    label = report.get("nhan")
    title = f"Lịch dựng mô hình BIM — {report['du_an'].upper()} — phương án {report['phuong_an']}"
    out: list[str] = []
    if label:
        out += [f"# [{label}] {title}", "", f"> {label}. Năng suất, số người, ngày nghỉ dưới đây là số đặt ra để thử cơ chế, không dùng để báo giá hay cam kết tiến độ.", ""]
    else:
        out += [f"# {title}", ""]
    lb = report["can_duoi_doc_lap"]
    out += ["## Tóm tắt", "", "| Chỉ tiêu | Giá trị |", "|---|---|",
            f"| Trạng thái | {report['trang_thai']} (lịch từ: {report['nguon_lich']}) |",
            f"| Thời gian hoàn thành | {report['makespan_ngay_lam_viec']} ngày làm việc, {report['ngay_bat_dau']} → {report['ngay_ket_thuc']} |",
            f"| Cận dưới độc lập | {lb['gia_tri']} ngày (yếu tố: {lb['yeu_to']}; đường găng {lb['duong_gang']}) |",
            f"| Cận dưới tốt nhất / khoảng cách | {report['can_duoi_tot_nhat']} ngày / {report['khoang_cach_ngay']} ngày |",
            f"| Cận dưới theo loại | {'; '.join(f'{name} {value}' for name, value in report['can_duoi_theo_loai'].items()) or 'không có'} |",
            f"| Bằng chứng tối ưu | {report['bang_chung_toi_uu'] or 'chưa chứng minh tối ưu'} |",
            f"| Kiểm độc lập (verify_schedule) | {'ĐẠT' if report['kiem_doc_lap']['dat'] else 'TRƯỢT'} |",
            f"| Số gói / quan hệ / biến / ràng buộc | {report['so_goi']} / {report['so_quan_he']} / {report['so_bien']} / {report['so_rang_buoc']} |",
            f"| Thời gian giải / giới hạn | {report['giay_giai']} s / {report['gioi_han_giay']} s; chân trời {report['chan_troi_ngay']} ngày; bước lưới {report['buoc_luoi_ngay']} ngày |",
            f"| Tìm kiếm BRKGA (hạt giống {report['hat_giong']}) | {report['so_lan_danh_gia']} lần đánh giá, {report['giay_tim_kiem']} s |",
            f"| Nguồn diện tích tầng | {report['nguon_du_lieu_tang']} |",
            f"| Nguồn nhân lực | {report.get('nguon_nhan_luc') or '—'} |", ""]
    for note in report["ghi_chu_bo_giai"]:
        out.append(f"- {note}")
    out += ["", "## Nhân lực và năng suất (đầu vào)" + (f" — {label}" if label else ""), "",
            "| Bộ môn | Năng suất (m²/người/ngày) | Số người | Tổng ngày công | Cận dưới theo bộ môn (ngày) |", "|---|---|---|---|---|"]
    load: dict[str, float] = defaultdict(float)
    for t in problem.tasks:
        load[t.discipline] += t.person_days or 0.0
    for code, prod in staffing.productivity.items():
        out.append(f"| {code} — {plan.names.get(code, code)} | {prod:g} | {staffing.people[code]} | {load[code]:.1f} | {lb['theo_bo_mon'].get(code, '—')} |")
    out += ["", f"Ngày bắt đầu {staffing.start.isoformat()}; hệ số lặp {staffing.repeat_factor:g}; ngày nghỉ: {', '.join(d.isoformat() for d in staffing.holidays) or 'không'}.", ""]
    out += ["## Lịch từng gói", "", "| # | Gói | Khu vực | Bộ môn | DT hiệu dụng (m²) | Ngày công | Thời lượng (ngày) | Bắt đầu | Kết thúc |", "|---|---|---|---|---|---|---|---|---|"]
    for k, r in enumerate(report["goi"], 1):
        out.append(f"| {k} | {r['ma']} | {r['khu_vuc']} | {r['ten_bo_mon']} | {r['dien_tich_hieu_dung_m2'] if r['dien_tich_hieu_dung_m2'] is not None else '—'} | {r['ngay_cong']} | {r['thoi_luong_ngay']} | {r['bat_dau']} | {r['ket_thuc']} |")
    cal = _calendar(staffing, schedule.makespan)
    out += ["", "## Biểu đồ Gantt theo tuần (# = gói đang chạy trong tuần)" + (f" — {label}" if label else ""), "", "```text", *_gantt_lines(problem, schedule, cal), "```", ""]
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
    parser.add_argument("--du-an", dest="code", required=True, help="mã dự án (du_an/<mã>.py hoặc web/data/<mã>.js)")
    parser.add_argument("--phuong-an", dest="option", type=int, required=True, help="phương án (1..số phương án của dự án; số ngoài dải bị từ chối)")
    parser.add_argument("--ra", dest="out_dir", required=True, help="thư mục ghi lich.json, lich.md")
    parser.add_argument("--nhan-luc", dest="staffing_path", default=None, help="tệp JSON nhân lực (mặc định du_an/<mã>_nhan_luc.json)")
    parser.add_argument("--tu-excel", dest="from_excel", default=None,
                        help="đọc nhân lực (năng suất, số người, ngày bắt đầu, ngày nghỉ, hệ số lặp, ngày công trục đứng) từ bảng NHÂN LỰC và các ô nhập của sheet LO_TRINH "
                             "trong file Excel báo giá đã tính lại; thay cho tệp JSON nhân lực")
    parser.add_argument("--thu", dest="trial", action="store_true", help=f"dùng bộ số thử trong tệp này ({TRIAL_LABEL}); chỉ ghi vào thư mục tạm")
    parser.add_argument("--gap-doi", dest="double", default=None, help="(chỉ với --thu) gấp đôi số người của bộ môn này để đối chứng độ nhạy")
    parser.add_argument("--gioi-han-giay", dest="time_limit", type=float, default=120.0)
    parser.add_argument("--buoc-ngay", dest="bucket", type=int, default=0,
                        help="bước lưới ngày (0 hoặc 1 = lưới ngày; N > 1 = lưới thưa N ngày, luôn chạy MILP)")
    parser.add_argument("--gioi-han-bien", dest="variable_limit", type=int, default=sched.EXACT_VARIABLE_LIMIT,
                        help="số biến MILP theo ngày tối đa để còn chạy MILP đầy đủ sau bước tìm kiếm; lớn hơn thì chỉ trả lịch tìm kiếm BRKGA")
    parser.add_argument("--hat-giong", dest="seed", type=int, default=0, help="hạt giống của bước tìm kiếm BRKGA (cùng đầu vào + cùng hạt giống → cùng lịch)")
    return parser.parse_args(argv)


def _say_result(schedule: Any, say: Any) -> None:
    say(f"Trạng thái: {schedule.status.value}; lịch từ {schedule.source}; makespan {schedule.makespan}; cận dưới độc lập {schedule.lower_bound.value} "
        f"({schedule.lower_bound.binding}); cận dưới tốt nhất {schedule.best_bound}; khoảng cách {schedule.gap_days}; "
        f"biến MILP {schedule.n_variables}; ràng buộc {schedule.n_constraints}; tìm kiếm {schedule.search_seconds:.1f} s; tổng {schedule.solve_seconds:.1f} s.")
    for note in schedule.notes:
        say(f"  - {note}")


def _solve(problem: Any, args: argparse.Namespace, say: Any) -> Any:
    """Tham lam → tìm kiếm BRKGA → MILP đầy đủ khi đủ nhỏ (xem sched.solve_schedule). Không còn thử lưới thô hơn: đo 22/12 trên
    dự án đo (phương án 1, số thử), lưới 2, 3, 5 ngày đều không ra lời giải MILP trong 120 s, còn tìm kiếm ra lịch tốt hơn trong vài giây."""
    greedy_h = sched.makespan_of(problem, sched.greedy_schedule(problem))
    n_daily = sched.estimate_variables(problem, greedy_h)
    say(f"Lịch tham lam {greedy_h} ngày làm việc; MILP theo ngày ước tính {n_daily} biến (chạy MILP đầy đủ khi ≤ {args.variable_limit} biến); "
        f"hạt giống {args.seed}; tổng giới hạn {args.time_limit:g} s.")
    schedule = sched.solve_schedule(problem, time_limit=args.time_limit, bucket_days=max(args.bucket, 1), seed=args.seed,
                                    exact_variable_limit=args.variable_limit)
    _say_result(schedule, say)
    return schedule


def trial_raw(plan: Plan) -> dict[str, Any]:
    """Bộ SỐ THỬ cho mọi bộ môn của dự án: TRIAL_STAFFING cho mã đã có, mã còn lại lấy TRIAL_DEFAULT_* (vẫn là số thử mang nhãn)."""
    raw = json.loads(json.dumps(TRIAL_STAFFING))
    for code in (*plan.disciplines, CLASH):
        raw["nang_suat_m2_nguoi_ngay"].setdefault(code, TRIAL_DEFAULT_PRODUCTIVITY)
        raw["so_nguoi"].setdefault(code, TRIAL_DEFAULT_PEOPLE)
    return raw


def _staffing_from_excel(args: argparse.Namespace, say: Any, plan: Plan) -> Staffing | None:
    """Đọc nhân lực từ chính các ô của file Excel báo giá. Thiếu hay sai trường nào thì in đủ từng trường rồi trả None (mã thoát 2); không tự điền."""
    path = Path(args.from_excel)
    if not path.is_file():
        say(f"Không thấy file Excel: {path}")
        return None
    try:
        from lp_baogia.staffing_excel import read_staffing_excel  # noqa: WPS433

        data = read_staffing_excel(path)
    except (ImportError, ValueError, OSError, KeyError, zipfile.BadZipFile) as e:
        say(f"Không đọc được nhân lực từ {path}: {type(e).__name__}: {e}")
        return None
    if not data.has_table:
        say(f"File {path} chưa có bảng NHÂN LỰC ở sheet LO_TRINH (dựng bằng bản mã cũ): dựng lại bằng lap_bao_gia.py rồi cho Excel tính lại và lưu.")
        return None
    raw = data.to_raw()
    missing = missing_fields(raw, args.option, plan)
    problems = data.problems(required_codes(args.option, plan), need_riser=plan.has_riser(args.option))
    if missing or problems:
        say(f"File Excel {path}: còn {len(missing)} trường chưa nhập, {len(problems)} trường nhập sai ở sheet LO_TRINH. Không tự điền.")
        for m in missing:
            say(f"  - thiếu {m}" + (f" (ô {data.where(m)})" if data.where(m) else ""))
        for pr in problems:
            say(f"  - sai {pr}" + (f" (ô {data.where(pr.split(':')[0])})" if data.where(pr.split(':')[0]) else ""))
        say("Nhập các ô trên trong Excel, cho Excel tính lại và lưu, rồi chạy lại. Muốn xem cơ chế chạy với số thử có nhãn: cờ --thu.")
        return None
    return staffing_from_raw(raw, args.option, plan)


def _load_staffing(args: argparse.Namespace, say: Any, plan: Plan) -> Staffing | None:
    """Trả Staffing, hoặc None sau khi in danh sách trường thiếu (mã thoát 2 ở main)."""
    if args.from_excel:
        return _staffing_from_excel(args, say, plan)
    if args.trial:
        raw = trial_raw(plan)
        if args.double:
            if args.double not in raw["so_nguoi"]:
                say(f"--gap-doi {args.double!r} không phải bộ môn trong bộ số thử: {list(raw['so_nguoi'])}")
                return None
            raw["so_nguoi"][args.double] *= 2
            say(f"Đối chứng độ nhạy: số người {args.double} × 2 = {raw['so_nguoi'][args.double]}")
        return staffing_from_raw(raw, args.option, plan)
    path = Path(args.staffing_path) if args.staffing_path else SKILL_ROOT / "du_an" / f"{args.code}_nhan_luc.json"
    if not path.is_file():
        say(f"Không thấy tệp nhân lực: {path}")
        return None
    raw = json.loads(path.read_text(encoding="utf-8"))
    missing = missing_fields(raw, args.option, plan)
    if missing:
        say(f"Tệp nhân lực {path} còn {len(missing)} trường chưa nhập (ghi_chu: {raw.get('ghi_chu', '')!s}). Không tự điền. Trường thiếu:")
        for m in missing:
            say(f"  - {m}")
        say("Muốn xem cơ chế chạy với số thử có nhãn: thêm cờ --thu và --ra trỏ vào thư mục tạm.")
        return None
    return staffing_from_raw(raw, args.option, plan)


def _staffing_source(args: argparse.Namespace) -> str:
    """Ghi vào lich.json: nhân lực lấy từ đâu."""
    if args.from_excel:
        return f"Excel: {Path(args.from_excel).name} (sheet LO_TRINH)"
    if args.trial:
        return "bộ số thử trong scripts/xep_lich.py"
    return f"JSON: {Path(args.staffing_path).name if args.staffing_path else args.code + '_nhan_luc.json'}"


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
    if args.double and not args.trial:
        say("--gap-doi chỉ dùng kèm --thu")
        return EXIT_MISSING_INPUT
    if args.from_excel and (args.trial or args.staffing_path):
        say("--tu-excel không dùng chung với --thu hay --nhan-luc: mỗi lần chỉ một nguồn nhân lực")
        return EXIT_MISSING_INPUT
    plan = load_plan(args.code)
    if not 1 <= args.option <= plan.n_options:
        say(f"Dự án {args.code} có {plan.n_options} phương án (1..{plan.n_options}); --phuong-an {args.option} không có trong dự án này.")
        return EXIT_MISSING_INPUT
    staffing = _load_staffing(args, say, plan)
    if staffing is None:
        return EXIT_MISSING_INPUT
    floors, towers, source = load_floors(args.code)
    scope = plan.option_blocks.get(args.option)
    zones = zones_from_floors([f for f in floors if not scope or f.block in scope], staffing.repeat_factor)
    problem = build_problem(zones, staffing, args.option, towers, plan)
    say(f"Dự án {args.code}, phương án {args.option}; tầng đọc từ {source}; {len(zones)} khu vực, {len(problem.tasks)} gói, {len(problem.precedences)} quan hệ.")
    schedule = _solve(problem, args, say)
    if schedule.status is sched.SolveStatus.INFEASIBLE or schedule.makespan is None:
        say("Không có lịch để ghi.")
        return EXIT_VERIFY_FAILED
    verify = sched.verify_schedule(problem, sched.intervals_of(problem, schedule.starts))
    if not verify.ok:
        say(f"verify_schedule TRƯỢT ({len(verify.errors)} lỗi); không ghi kết quả:")
        for err in verify.errors[:20]:
            say(f"  - {err}")
        return EXIT_VERIFY_FAILED
    say("verify_schedule ĐẠT: đủ gói, đúng thời lượng, đúng quan hệ, không ngày nào vượt số người.")
    meta = {"label": label, "code": args.code, "option": args.option, "source": source, "time_limit": args.time_limit,
            "staffing_source": _staffing_source(args)}
    report = build_report(problem, schedule, verify, staffing, zones, meta)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "lich.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    (out_dir / "lich.md").write_text(render_markdown(report, problem, schedule, staffing, plan), encoding="utf-8")
    say(f"Đã ghi {out_dir / 'lich.json'} và {out_dir / 'lich.md'}; hoàn thành {report['ngay_bat_dau']} → {report['ngay_ket_thuc']}.")
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
