# -*- coding: utf-8 -*-
"""Kiểm thử bộ xếp lịch (core/lp_baogia/scheduling.py: MILP + tìm kiếm BRKGA) và CLI scripts/xep_lich.py.

Chỉ chạy tệp này: `py -3.13 -m pytest tests/test_scheduling.py -q`. Các bài nhỏ có lời giải
tối ưu tính tay; bộ kiểm độc lập phải bắt được ba kiểu lịch sai; lịch dương phải nhảy qua
cuối tuần và ngày nghỉ; tìm kiếm BRKGA phải thắng tham lam, không thắng được tối ưu đã chứng minh
và tất định theo hạt giống. Module nạp theo tệp nếu gói core đang dở (import lỗi ở module khác)."""
from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
from datetime import date
from pathlib import Path
from types import ModuleType

import pytest

SKILL_ROOT = Path(__file__).resolve().parents[1]
TIME_LIMIT = 30.0


def _load_by_path(name: str, path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module  # dataclass với `from __future__ import annotations` cần module trong sys.modules
    spec.loader.exec_module(module)
    return module


def _load_scheduling() -> ModuleType:
    try:
        from lp_baogia import scheduling  # conftest đã thêm core/ vào sys.path

        return scheduling
    except ImportError:
        return _load_by_path("lp_baogia_scheduling_test", SKILL_ROOT / "core" / "lp_baogia" / "scheduling.py")


sched = _load_scheduling()
xep_lich = _load_by_path("xep_lich_test", SKILL_ROOT / "scripts" / "xep_lich.py")
Task, Problem, Status = sched.Task, sched.Problem, sched.SolveStatus


def _solve(problem, **kwargs):
    return sched.solve_schedule(problem, time_limit=TIME_LIMIT, **kwargs)


def _verify(problem, schedule) -> None:
    result = sched.verify_schedule(problem, sched.intervals_of(problem, schedule.starts), schedule.horizon)
    assert result.ok, result.errors


# ---------------------------------------------------------------- (a) bài nhỏ tính tay
def test_three_tasks_two_people_optimal_is_6() -> None:
    """3 gói × 3 ngày, 2 người, không chia gói: 2 gói song song (0–3) rồi gói thứ ba (3–6) = 6.
    Cận dưới thô ceil(9/2) = 5 không đạt được vì gói không chia nhỏ."""
    p = Problem((Task("A", "KT", 3), Task("B", "KT", 3), Task("C", "KT", 3)), {"KT": 2})
    s = _solve(p)
    assert s.status is Status.OPTIMAL
    assert s.makespan == 6
    assert s.lower_bound.value == 5
    assert s.best_bound == 6 and s.gap_days == 0
    _verify(p, s)


def test_chain_optimal_is_6_and_starts_are_earliest() -> None:
    """Chuỗi A(2) → B(3) → C(1), nhân lực dư: makespan 6; mục tiêu phụ dồn sớm ⇒ bắt đầu 0, 2, 5."""
    p = Problem((Task("A", "KT", 2), Task("B", "KT", 3), Task("C", "KT", 1)), {"KT": 5}, (("A", "B"), ("B", "C")))
    s = _solve(p)
    assert s.status is Status.OPTIMAL
    assert s.makespan == 6
    assert dict(s.starts) == {"A": 0, "B": 2, "C": 5}
    assert s.lower_bound.critical_path == 6
    _verify(p, s)


def test_two_disciplines_linked_optimal_is_11() -> None:
    """Hai khu vực: KT(4) và KC(2) xong trước P(3) cùng khu; KT, KC, P mỗi bộ môn 1 người.
    KT làm tuần tự 0–4, 4–8; P của khu thứ hai chỉ bắt đầu được ở ngày 8 ⇒ xong ngày 11.
    Cận dưới thô: KT 8 ngày, đường găng 7 ⇒ 8; tối ưu thật 11 (bộ giải phải chứng minh)."""
    tasks = (Task("KT1", "KT", 4), Task("KT2", "KT", 4), Task("KC1", "KC", 2), Task("KC2", "KC", 2), Task("P1", "P", 3), Task("P2", "P", 3))
    prec = (("KT1", "P1"), ("KC1", "P1"), ("KT2", "P2"), ("KC2", "P2"))
    p = Problem(tasks, {"KT": 1, "KC": 1, "P": 1}, prec)
    s = _solve(p)
    assert s.status is Status.OPTIMAL
    assert s.makespan == 11
    assert s.lower_bound.value == 8 and s.lower_bound.binding == "KT"
    assert s.best_bound == 11
    _verify(p, s)


def test_crew_two_occupies_two_people() -> None:
    """Hai gói mỗi gói chiếm 2 người × 2 ngày, bộ môn 2 người ⇒ phải nối tiếp: 4 ngày."""
    p = Problem((Task("A", "KT", 2, crew=2), Task("B", "KT", 2, crew=2)), {"KT": 2})
    s = _solve(p)
    assert s.status is Status.OPTIMAL and s.makespan == 4
    assert s.lower_bound.by_resource["KT"] == 4
    _verify(p, s)


# ---------------------------------------------------------------- (b) không khả thi
def test_horizon_shorter_than_critical_path_is_infeasible() -> None:
    p = Problem((Task("A", "KT", 2), Task("B", "KT", 3), Task("C", "KT", 1)), {"KT": 5}, (("A", "B"), ("B", "C")))
    s = _solve(p, horizon=5)
    assert s.status is Status.INFEASIBLE
    assert s.makespan is None and dict(s.starts) == {}
    assert "đường găng" in s.notes[0]


def test_horizon_too_short_for_people_is_proved_infeasible_by_solver() -> None:
    """3 gói × 3 ngày, 2 người, chân trời 5: cận dưới thô 5 không loại được, bộ giải phải chứng minh."""
    p = Problem((Task("A", "KT", 3), Task("B", "KT", 3), Task("C", "KT", 3)), {"KT": 2})
    s = _solve(p, horizon=5)
    assert s.status is Status.INFEASIBLE
    assert s.solver_status == 2
    assert s.n_variables > 0


# ---------------------------------------------------------------- (c) bộ kiểm độc lập bắt lịch sai
@pytest.fixture
def chain_problem():
    return Problem((Task("A", "KT", 2), Task("B", "KT", 3), Task("C", "KT", 1)), {"KT": 1}, (("A", "B"), ("B", "C")))


def test_verify_accepts_correct_schedule(chain_problem) -> None:
    assert sched.verify_schedule(chain_problem, {"A": (0, 2), "B": (2, 5), "C": (5, 6)}).ok


def test_verify_catches_overload() -> None:
    p = Problem((Task("A", "KT", 3), Task("B", "KT", 3), Task("C", "KT", 3)), {"KT": 2})
    r = sched.verify_schedule(p, {"A": (0, 3), "B": (0, 3), "C": (0, 3)})
    assert not r.ok
    assert any("vượt 2 người" in e for e in r.errors)


def test_verify_catches_broken_precedence(chain_problem) -> None:
    r = sched.verify_schedule(chain_problem, {"A": (0, 2), "B": (1, 4), "C": (4, 5)})
    assert not r.ok
    assert any("Phá quan hệ" in e and "'A'" in e and "'B'" in e for e in r.errors)


def test_verify_catches_missing_duration(chain_problem) -> None:
    r = sched.verify_schedule(chain_problem, {"A": (0, 2), "B": (2, 4), "C": (5, 6)})
    assert not r.ok
    assert any("thiếu thời lượng" in e and "'B'" in e for e in r.errors)


def test_verify_catches_missing_task_and_horizon(chain_problem) -> None:
    r = sched.verify_schedule(chain_problem, {"A": (0, 2), "B": (2, 5)}, horizon=4)
    assert not r.ok
    assert any("Thiếu gói 'C'" in e for e in r.errors)
    assert any("vượt chân trời 4" in e for e in r.errors)


# ---------------------------------------------------------------- (d) lịch dương
def test_friday_plus_one_working_day_is_monday() -> None:
    friday = date(2027, 1, 8)
    assert friday.weekday() == 4
    assert sched.add_working_days(friday, 1) == date(2027, 1, 11)


def test_holiday_is_skipped() -> None:
    friday = date(2027, 1, 8)
    assert sched.add_working_days(friday, 1, [date(2027, 1, 11)]) == date(2027, 1, 12)
    assert sched.working_calendar(friday, 3, [date(2027, 1, 11)]) == (date(2027, 1, 8), date(2027, 1, 12), date(2027, 1, 13))


def test_start_on_weekend_moves_to_monday() -> None:
    saturday = date(2027, 1, 9)
    assert sched.working_calendar(saturday, 1)[0] == date(2027, 1, 11)
    assert not sched.is_working_day(saturday)


# ---------------------------------------------------------------- cận dưới, tham lam, lưới bó, kiểm đầu vào
def _medium_problem():
    """4 khu vực × (KT, KC, P); KT 2 người, KC 1, P 2; P sau KT và KC cùng khu."""
    tasks, prec = [], []
    for k, (kt, kc, pp) in enumerate(((5, 3, 4), (6, 2, 5), (4, 4, 3), (7, 3, 6)), 1):
        tasks += [Task(f"KT{k}", "KT", kt), Task(f"KC{k}", "KC", kc), Task(f"P{k}", "P", pp)]
        prec += [(f"KT{k}", f"P{k}"), (f"KC{k}", f"P{k}")]
    return Problem(tuple(tasks), {"KT": 2, "KC": 1, "P": 2}, tuple(prec))


def test_greedy_is_feasible_and_not_below_lower_bound() -> None:
    p = _medium_problem()
    starts = sched.greedy_schedule(p)
    assert sched.verify_schedule(p, sched.intervals_of(p, starts)).ok
    assert sched.makespan_of(p, starts) >= sched.lower_bound(p).value


def test_milp_not_worse_than_greedy_and_bucket_mode_still_valid() -> None:
    p = _medium_problem()
    greedy_mk = sched.makespan_of(p, sched.greedy_schedule(p))
    s = _solve(p)
    assert s.status in (Status.OPTIMAL, Status.FEASIBLE)
    assert s.makespan <= greedy_mk
    _verify(p, s)
    b = _solve(p, bucket_days=2)
    assert b.bucket_days == 2 and "Lưới thưa 2 ngày" in b.notes[0]
    assert s.makespan <= b.makespan <= greedy_mk  # không kém tham lam, không hơn tối ưu lưới ngày
    if b.source == "milp":
        assert all(v % 2 == 0 for v in b.starts.values())
    _verify(p, b)


def test_problem_validation() -> None:
    with pytest.raises(ValueError, match="trùng"):
        Problem((Task("A", "KT", 1), Task("A", "KT", 1)), {"KT": 1})
    with pytest.raises(ValueError, match="không có số người"):
        Problem((Task("A", "P", 1),), {"KT": 1})
    with pytest.raises(ValueError, match="vòng"):
        Problem((Task("A", "KT", 1), Task("B", "KT", 1)), {"KT": 1}, (("A", "B"), ("B", "A")))
    with pytest.raises(ValueError, match="thời lượng"):
        Task("A", "KT", 0)


# ---------------------------------------------------------------- cận đầu–đuôi và tìm kiếm BRKGA
def _zone_problem(n_zones: int):
    """Bài thu nhỏ theo hình DA1, thời lượng sinh bằng số học (không ngẫu nhiên): mỗi khu vực KT, KC → P, M → XD; XD chỉ 1 người.
    Với 3–9 khu vực, tham lam kém tối ưu rõ (vd 5 khu vực: 51 ngày, tối ưu 42) nên tìm kiếm phải làm việc thật."""
    tasks, prec = [], []
    for z in range(n_zones):
        spec = (("KT", 1 + (z * 5 + 2) % 9), ("KC", 1 + (z * 3 + 1) % 7), ("P", 2 + (z * 7 + 3) % 13), ("M", 1 + (z * 4 + 5) % 11), ("XD", 1 + (z * 2) % 5))
        tasks += [Task(f"{disc}{z}", disc, duration) for disc, duration in spec]
        prec += [(f"KT{z}", f"P{z}"), (f"KC{z}", f"P{z}"), (f"KT{z}", f"M{z}"), (f"KC{z}", f"M{z}"), (f"P{z}", f"XD{z}"), (f"M{z}", f"XD{z}")]
    return Problem(tuple(tasks), {"KT": 2, "KC": 1, "P": 2, "M": 1, "XD": 1}, tuple(prec))


def _greedy_makespan(problem) -> int:
    return sched.makespan_of(problem, sched.greedy_schedule(problem))


def test_head_tail_bound_is_tighter_than_resource_bound_and_equals_optimum_here() -> None:
    """KT làm 8 ngày liền (1 người) rồi còn P 3 ngày phía sau: cận thô 8, cận đầu–đuôi 0 + 3 + 8 = 11 = tối ưu đã chứng minh."""
    tasks = (Task("KT1", "KT", 4), Task("KT2", "KT", 4), Task("KC1", "KC", 2), Task("KC2", "KC", 2), Task("P1", "P", 3), Task("P2", "P", 3))
    prec = (("KT1", "P1"), ("KC1", "P1"), ("KT2", "P2"), ("KC2", "P2"))
    p = Problem(tasks, {"KT": 1, "KC": 1, "P": 1}, prec)
    assert sched.lower_bound(p).value == 8
    assert sched.head_tail_bound(p) == 11


@pytest.mark.parametrize("n_zones", [3, 4, 5])
def test_head_tail_bound_never_exceeds_proven_optimum(n_zones: int) -> None:
    """Cận dưới hợp lệ thì không bao giờ vượt tối ưu do MILP chứng minh (nếu vượt, nó sẽ chứng minh nhầm tối ưu)."""
    for p in (_medium_problem(), _zone_problem(n_zones)):
        exact = _solve(p, exact_variable_limit=10**9)
        assert exact.status is Status.OPTIMAL
        assert sched.lower_bound(p).value <= sched.head_tail_bound(p) <= exact.makespan


def test_search_beats_greedy_and_reaches_proven_optimum() -> None:
    p = _zone_problem(5)
    greedy_mk = _greedy_makespan(p)
    found = sched.search_schedule(p, time_limit=30.0, seed=0)
    assert found.improved and found.makespan < greedy_mk == found.greedy_makespan
    assert sched.verify_schedule(p, sched.intervals_of(p, found.starts)).ok
    assert sched.makespan_of(p, found.starts) == found.makespan
    exact = _solve(p, exact_variable_limit=10**9)
    assert exact.status is Status.OPTIMAL
    assert exact.makespan <= found.makespan == 42  # không thể thắng tối ưu đã chứng minh; ở bài này tìm kiếm bắt đúng tối ưu


def test_search_is_deterministic_for_same_seed() -> None:
    """Dừng bằng số thế hệ (không bằng đồng hồ) ⇒ cùng đầu vào, cùng hạt giống ⇒ cùng lịch, cùng số lần đánh giá."""
    p = _zone_problem(9)  # đủ khó để kết quả sau vài thế hệ còn phụ thuộc các lần bốc ngẫu nhiên
    runs = [sched.search_schedule(p, time_limit=120.0, seed=7, max_generations=3, target=0) for _ in range(3)]
    assert dict(runs[0].starts) == dict(runs[1].starts) == dict(runs[2].starts)
    assert runs[0].evaluations == runs[1].evaluations == runs[2].evaluations
    assert runs[0].generations == 3 and "đủ 3 thế hệ" in runs[0].stopped_by


def test_search_never_returns_worse_than_greedy_even_with_no_time() -> None:
    """Hết giờ ngay từ đầu: chỉ còn ba luật tham lam được đánh giá, lịch vẫn khả thi và không dài hơn lịch tham lam."""
    p = _zone_problem(6)
    found = sched.search_schedule(p, time_limit=0.0, seed=0, target=0)
    assert found.makespan <= _greedy_makespan(p)
    assert found.stopped_by == "hết giờ"
    assert sched.verify_schedule(p, sched.intervals_of(p, found.starts)).ok


def test_solve_runs_search_then_exact_milp_when_small_enough() -> None:
    """Bài nhỏ: tìm kiếm thu hẹp chân trời rồi MILP đầy đủ chứng minh tối ưu; lịch tốt hơn tham lam rõ rệt."""
    p = _zone_problem(5)
    s = _solve(p)
    assert s.status is Status.OPTIMAL and s.makespan == 42 < _greedy_makespan(p)
    assert s.best_bound == 42 and s.gap_days == 0
    assert s.search_seconds > 0 and s.evaluations > 0
    assert any("BRKGA" in n for n in s.notes)
    _verify(p, s)


def test_solve_skips_exact_milp_when_too_large_and_stays_honest() -> None:
    """Quá giới hạn biến: không dựng MILP, trả lịch BRKGA kèm cận dưới; chỉ gọi là tối ưu khi makespan chạm cận."""
    p = _zone_problem(8)
    greedy_mk = _greedy_makespan(p)
    s = _solve(p, exact_variable_limit=10, stall_generations=20)
    assert s.solver_status == -2 and s.n_variables == 0
    assert s.source == "brkga" and s.makespan < greedy_mk
    assert s.lower_bound.value <= s.best_bound <= s.makespan
    assert (s.status is Status.OPTIMAL) == (s.gap_days == 0)
    assert any("không dựng MILP đầy đủ" in n for n in s.notes)
    _verify(p, s)


def test_solve_is_deterministic_for_same_seed() -> None:
    p = _zone_problem(8)
    a, b = (_solve(p, exact_variable_limit=10, stall_generations=20, seed=3) for _ in range(2))
    assert dict(a.starts) == dict(b.starts) and a.makespan == b.makespan and a.evaluations == b.evaluations
    assert a.seed == b.seed == 3


def test_horizon_below_independent_bound_is_infeasible_without_solver() -> None:
    """Cận đầu–đuôi 30 > chân trời 28: loại bằng phân tích (mã −1); chân trời bằng tối ưu 31 thì vẫn khả thi (cận không chặt quá)."""
    p = _zone_problem(4)
    assert sched.lower_bound(p).value < 28 < sched.head_tail_bound(p) == 30
    s = _solve(p, horizon=28)
    assert s.status is Status.INFEASIBLE and s.solver_status == -1 and s.makespan is None
    assert "cận dưới 30" in s.notes[0]
    ok = _solve(p, horizon=31)
    assert ok.status is Status.OPTIMAL and ok.makespan == 31
    _verify(p, ok)


def test_solve_reports_each_independent_bound_separately_and_the_proof_of_optimality() -> None:
    """Ghi chú bộ giải nêu RIÊNG cận tải, đường găng, cận đầu–đuôi, cận năng lượng; tối ưu luôn kèm tên bằng chứng (cận hoặc MILP/đối ngẫu)."""
    p = _zone_problem(5)
    s = _solve(p)
    assert s.status is Status.OPTIMAL and s.bounds is not None and s.proof
    note = next(n for n in s.notes if n.startswith("Cận dưới độc lập, tách theo loại:"))
    assert all(label in note for label in ("cận tải", "đường găng", "cận đầu–đuôi", "cận năng lượng"))
    assert (s.bounds.load, s.bounds.critical_path, s.bounds.head_tail) == (sched.lower_bound(p).by_resource[s.bounds.load_discipline],
                                                                          sched.lower_bound(p).critical_path, sched.head_tail_bound(p))
    assert s.bounds.best <= s.makespan and s.lower_bound.value <= s.bounds.best
    assert s.proof in {name for name, _ in s.bounds.parts} | {"MILP đầy đủ", "cận đối ngẫu của bộ giải"}
    assert any(s.proof in n for n in s.notes)


def test_optimal_status_always_carries_a_proof_and_feasible_never_does() -> None:
    """Khai "tối ưu" ⇔ có bằng chứng: bài lớn bỏ MILP thì hoặc makespan chạm một cận (proof = tên cận) hoặc FEASIBLE với proof rỗng."""
    for n_zones, limit in ((8, 10), (5, 10), (3, 10**9)):
        s = _solve(_zone_problem(n_zones), exact_variable_limit=limit, stall_generations=20)
        assert (s.status is Status.OPTIMAL) == bool(s.proof), (n_zones, s.status, s.proof)
        assert (s.status is Status.OPTIMAL) == (s.gap_days == 0)
        if s.proof in {name for name, _ in s.bounds.parts}:
            assert s.makespan == dict(s.bounds.parts)[s.proof]  # chạm đúng cận được nêu tên


def test_infeasible_horizon_note_names_the_cheap_bound_that_rejects_it() -> None:
    p = _zone_problem(4)
    s = _solve(p, horizon=28)
    assert s.status is Status.INFEASIBLE and "cận đầu–đuôi" in s.notes[0] and "cận dưới 30" in s.notes[0]
    assert s.bounds is not None and s.bounds.head_tail == 30


# ---------------------------------------------------------------- CLI xep_lich.py
def _run_cli(*args: str, tmp_path: Path) -> subprocess.CompletedProcess[str]:
    env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
    cmd = [sys.executable, str(SKILL_ROOT / "scripts" / "xep_lich.py"), *args, "--ra", str(tmp_path)]
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", env=env, cwd=str(SKILL_ROOT), timeout=120, check=False)


def test_cli_exits_2_and_lists_missing_fields_when_staffing_is_null(tmp_path: Path) -> None:
    """Tệp nhân lực toàn null (bản sao cấu trúc của du_an/da1_nhan_luc.json) ⇒ mã 2, in đúng trường thiếu, không ghi gì."""
    null_staffing = {"ghi_chu": "chờ nhập", "nang_suat_m2_nguoi_ngay": {c: None for c in ("KT", "KC", "P", "M", "F", "E", "XD")},
                     "so_nguoi": {c: None for c in ("KT", "KC", "P", "M", "F", "E", "XD")}, "ngay_bat_dau": None, "ngay_nghi": None, "he_so_lap": None,
                     "truc_dung_ngay_cong": None, "quan_he_them": []}
    staffing_path = tmp_path / "nhan_luc_null.json"
    staffing_path.write_text(json.dumps(null_staffing, ensure_ascii=False), encoding="utf-8")
    # 25/12/2026: cả ba phương án có bản vẽ combine nên đều cần tổ phối hợp XD; phương án 2 và 3 có trục đứng nên cần ngày công trục đứng, phương án 1 thì không
    for option, needs_riser in (("1", False), ("2", True), ("3", True)):
        r = _run_cli("--du-an", "da1", "--phuong-an", option, "--nhan-luc", str(staffing_path), tmp_path=tmp_path)
        assert r.returncode == 2, r.stdout + r.stderr
        assert "nang_suat_m2_nguoi_ngay.KT" in r.stdout and "so_nguoi.E" in r.stdout and "ngay_bat_dau" in r.stdout
        assert "so_nguoi.XD" in r.stdout and ("truc_dung_ngay_cong" in r.stdout) == needs_riser, option
    assert not (tmp_path / "lich.json").exists()


def test_cli_trial_refuses_non_temp_output_dir() -> None:
    outside = SKILL_ROOT / "tests" / "khong_phai_thu_muc_tam_t17"
    r = _run_cli("--du-an", "da1", "--phuong-an", "3", "--thu", tmp_path=outside)
    assert r.returncode == 2, r.stdout + r.stderr
    assert "thư mục tạm" in r.stdout and xep_lich.TRIAL_LABEL in r.stdout
    assert not outside.exists()


def test_build_problem_counts_for_da1_shape() -> None:
    """23 khu vực × 6 bộ môn = 138 gói (PA 3); PA 1 thêm 23 gói XD + 2 trục đứng = 163.
    Quan hệ PA 3: 23 × (2 × 4) = 184; PA 1 thêm 23 × 4 (cơ điện → XD) + 2 × 92 (cơ điện → trục đứng) = 460."""
    floors, towers, _ = xep_lich.load_floors("da1")
    staffing = xep_lich.staffing_from_raw(xep_lich.TRIAL_STAFFING, 1)
    zones = xep_lich.zones_from_floors(floors, staffing.repeat_factor)
    assert len(zones) == 23 and towers == ("A", "B")
    p3 = xep_lich.build_problem(zones, staffing, 3, towers)
    p1 = xep_lich.build_problem(zones, staffing, 1, towers)
    assert len(p3.tasks) == 138 and len(p3.precedences) == 184
    assert len(p1.tasks) == 163 and len(p1.precedences) == 460
    assert sched.lower_bound(p3).value >= 1


def test_cli_trial_phuong_an_2_beats_greedy_with_verified_schedule(tmp_path: Path) -> None:
    """Bài DA1 phương án 2 (dựng mọi khối, có tổ phối hợp và hai trục đứng) với SỐ THỬ (163 gói): lịch ngắn hơn tham lam, nguồn brkga, verify đạt, tệp ra mang nhãn số thử."""
    r = _run_cli("--du-an", "da1", "--phuong-an", "2", "--thu", "--gioi-han-giay", "30", "--hat-giong", "5", tmp_path=tmp_path)
    assert r.returncode == 0, r.stdout + r.stderr
    report = json.loads((tmp_path / "lich.json").read_text(encoding="utf-8"))
    floors, towers, _ = xep_lich.load_floors("da1")
    plan = xep_lich.load_plan("da1")
    staffing = xep_lich.staffing_from_raw(xep_lich.TRIAL_STAFFING, 2, plan)
    problem = xep_lich.build_problem(xep_lich.zones_from_floors(floors, staffing.repeat_factor), staffing, 2, towers, plan)  # đúng bài lệnh đã giải, không phải kế hoạch mặc định
    assert len(problem.tasks) == 23 * 7 + 2  # 23 khu × (6 bộ môn + tổ phối hợp) + 2 trục đứng
    assert report["nhan"] == xep_lich.TRIAL_LABEL and report["hat_giong"] == 5
    assert report["kiem_doc_lap"]["dat"] is True
    assert report["nguon_lich"] == "brkga"
    assert report["makespan_ngay_lam_viec"] < _greedy_makespan(problem)
    assert report["can_duoi_tot_nhat"] <= report["makespan_ngay_lam_viec"]
    assert report["khoang_cach_ngay"] == report["makespan_ngay_lam_viec"] - report["can_duoi_tot_nhat"]


def test_repeat_factor_applies_to_repeated_floors_only() -> None:
    floors = (xep_lich.FloorRecord("Tầng 15", "Khối tháp", "Tầng 15, 18", 2000.0), xep_lich.FloorRecord("Tầng 18", "Khối tháp", "Tầng 15, 18", 2000.0),
              xep_lich.FloorRecord("Mái", "Mái", "Mái", 234.0))
    zones = xep_lich.zones_from_floors(floors, 0.5)
    assert [z.area_effective for z in zones] == [3000.0, 234.0]
    assert zones[0].floors == ("Tầng 15", "Tầng 18")
