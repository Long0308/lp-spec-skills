# -*- coding: utf-8 -*-
"""Phép kiểm ĐỘC LẬP các cận dưới của bộ xếp lịch (core/lp_baogia/scheduling.py) trên bài nhỏ có tối ưu biết chắc.

Vì sao cần: `head_tail_bound` mới chỉ được người viết so với MILP trên vài bài. Nếu cận lớn hơn tối ưu thật thì bộ giải
khai "tối ưu" nhầm và loại nhầm chân trời hợp lệ. Tệp này KHÔNG dùng lại mã của cận đang kiểm: bộ sinh bài, bộ tìm tối ưu và
bộ kiểm lịch đều viết riêng ở đây. Hai cách tìm tối ưu độc lập nhau và đòi bằng nhau:

  1. nhánh cận tự viết (`exact_optimum`): duyệt mọi lịch "tích cực" bằng SGS tuần tự theo thứ tự (ngày bắt đầu, chỉ số) không giảm;
  2. MILP theo ngày tự dựng (`milp_optimum`) với chân trời = nghiệm của (1); nghiệm MILP phải bằng chính nó.
Với bài ≤ 7 gói còn thêm cách 3: vét mọi hoán vị (`brute_force_optimum`) để chấm chính bộ nhánh cận.

Đòi cho mỗi bài: lower_bound ≤ tối ưu, head_tail_bound ≤ tối ưu, search_schedule ≥ tối ưu và lịch qua bộ kiểm; với `--giai` thêm
solve_schedule: "tối ưu" chỉ khi makespan = tối ưu thật, best_bound ≤ tối ưu.

Chạy nhanh (pytest, ≤ 20 s):   py -3.13 -m pytest tests/test_scheduling_bound.py -q -p no:cacheprovider
Chạy tay phần lớn (có hạt giống): py -3.13 tests/test_scheduling_bound.py --tu 0 --so-bai 3000 --giai --luong 4
Chạy trên bản sao đã đột biến:    py -3.13 tests/test_scheduling_bound.py --tu 0 --so-bai 300 --mo-dun <đường dẫn>/scheduling.py
Leo đồi đối kháng (săn phản ví dụ): py -3.13 tests/test_scheduling_bound.py --doi-khang 40 --buoc 1500 --luong 4
Đột biến `scheduling.py` rồi chạy lệnh thứ ba trên bản sao: phải thoát mã 1 và in "VI PHẠM" (xem test_checker_bites_*)."""
from __future__ import annotations

import argparse
import importlib.util
import itertools
import math
import random
import sys
import time
import types
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from types import ModuleType
from typing import Any, Iterable, Sequence

import numpy as np
import pytest
from scipy import sparse
from scipy.optimize import Bounds, LinearConstraint, milp

SKILL_ROOT = Path(__file__).resolve().parents[1]
SCHEDULING_PATH = SKILL_ROOT / "core" / "lp_baogia" / "scheduling.py"
NODE_LIMIT = 300_000


# ---------------------------------------------------------------- nạp mô-đun cần kiểm
def load_scheduling(path: Path | str | None = None) -> ModuleType:
    """Nạp scheduling.py thẳng từ tệp (mô-đun không import tương đối) để chạy được cả trên bản sao đã đột biến."""
    target = Path(path) if path else SCHEDULING_PATH
    name = f"lp_sched_bound_{abs(hash(str(target.resolve())))}"
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, target)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module  # dataclass với `from __future__ import annotations` cần mô-đun trong sys.modules
    spec.loader.exec_module(module)
    return module


# ---------------------------------------------------------------- bài toán thô (không dùng kiểu của mô-đun cần kiểm)
@dataclass(frozen=True)
class Instance:
    seed: int
    mode: str
    dur: tuple[int, ...]
    crew: tuple[int, ...]
    disc: tuple[int, ...]
    caps: tuple[int, ...]
    preds: tuple[tuple[int, ...], ...]

    @property
    def n(self) -> int:
        return len(self.dur)

    def edges(self) -> list[tuple[int, int]]:
        return [(p, j) for j in range(self.n) for p in self.preds[j]]

    def to_problem(self, sched: Any) -> Any:
        tasks = tuple(sched.Task(f"T{j}", f"D{self.disc[j]}", self.dur[j], self.crew[j]) for j in range(self.n))
        caps = {f"D{k}": c for k, c in enumerate(self.caps)}
        return sched.Problem(tasks, caps, tuple((f"T{p}", f"T{j}") for p, j in self.edges()))


def _durations(rng: random.Random, n: int, style: str) -> list[int]:
    if style == "short":
        return [rng.randint(1, 4) for _ in range(n)]
    if style == "bimodal":
        return [rng.choice((1, 2, 8, 9)) for _ in range(n)]
    return [rng.randint(1, 9) for _ in range(n)]


def _dag_preds(rng: random.Random, n: int, density: float) -> list[list[int]]:
    """DAG ngẫu nhiên: xáo thứ tự rồi nối mỗi cặp (đứng trước → đứng sau) với xác suất `density`."""
    order = list(range(n))
    rng.shuffle(order)
    preds: list[list[int]] = [[] for _ in range(n)]
    for a in range(n):
        for b in range(a + 1, n):
            if rng.random() < density:
                preds[order[b]].append(order[a])
    return preds


def _layered(rng: random.Random, n: int, n_disc: int) -> tuple[list[list[int]], list[int]]:
    """Dạng giống bài thật: các tầng việc nối tầng liền sau (KT, KC → cơ điện → xung đột); bộ môn bám theo tầng."""
    layers = rng.randint(2, 4)
    layer_of = sorted(rng.randrange(layers) for _ in range(n))
    preds: list[list[int]] = [[] for _ in range(n)]
    for j in range(n):
        for p in range(n):
            if layer_of[p] + 1 == layer_of[j] and rng.random() < 0.55:
                preds[j].append(p)
    disc = [layer_of[j] % n_disc if rng.random() < 0.75 else rng.randrange(n_disc) for j in range(n)]
    return preds, disc


def make_instance(seed: int) -> Instance:
    """Bài 3–12 gói, 1–3 bộ môn, 1–3 người mỗi bộ môn, thời lượng 1–9, quan hệ là DAG; hoàn toàn theo `seed`."""
    rng = random.Random(seed)
    n = rng.randint(3, 12)
    n_disc = rng.randint(1, 3)
    caps = tuple(rng.randint(1, 3) for _ in range(n_disc))
    dur = _durations(rng, n, rng.choice(("uniform", "bimodal", "short")))
    if rng.random() < 0.45:
        preds, disc = _layered(rng, n, n_disc)
        mode = "layered"
    else:
        preds = _dag_preds(rng, n, rng.choice((0.0, 0.06, 0.12, 0.25, 0.4)))
        disc = [rng.randrange(n_disc) for _ in range(n)]
        mode = "dag"
    crew = tuple(rng.randint(1, caps[disc[j]]) if rng.random() < 0.5 else 1 for j in range(n))
    return Instance(seed, mode, tuple(dur), crew, tuple(disc), caps, tuple(tuple(sorted(p)) for p in preds))


# ---------------------------------------------------------------- bộ kiểm lịch riêng (không gọi verify_schedule)
def own_check(inst: Instance, starts: Sequence[int]) -> list[str]:
    """Lịch hợp lệ: ngày ≥ 0, đúng thứ tự trước–sau, mỗi ngày mỗi bộ môn không vượt số người."""
    errors: list[str] = []
    horizon = max(starts[j] + inst.dur[j] for j in range(inst.n))
    usage = [[0] * (horizon + 1) for _ in inst.caps]
    for j in range(inst.n):
        if starts[j] < 0:
            errors.append(f"T{j} bắt đầu âm")
        for p in inst.preds[j]:
            if starts[p] + inst.dur[p] > starts[j]:
                errors.append(f"T{p} → T{j} bị phá")
        for day in range(starts[j], starts[j] + inst.dur[j]):
            usage[inst.disc[j]][day] += inst.crew[j]
    for k, row in enumerate(usage):
        if any(u > inst.caps[k] for u in row):
            errors.append(f"bộ môn D{k} vượt {inst.caps[k]} người")
    return errors


def _tails(inst: Instance) -> list[int]:
    """Đuôi dài nhất từ lúc gói bắt đầu (gồm chính nó), tính theo thứ tự chỉ số giảm dần của một thứ tự tô-pô."""
    succs: list[list[int]] = [[] for _ in range(inst.n)]
    for p, j in inst.edges():
        succs[p].append(j)
    tail = [0] * inst.n
    for j in reversed(_topo(inst)):
        tail[j] = inst.dur[j] + max((tail[s] for s in succs[j]), default=0)
    return tail


def _topo(inst: Instance) -> list[int]:
    indeg = [len(p) for p in inst.preds]
    succs: list[list[int]] = [[] for _ in range(inst.n)]
    for p, j in inst.edges():
        succs[p].append(j)
    ready = [j for j in range(inst.n) if indeg[j] == 0]
    out: list[int] = []
    while ready:
        j = ready.pop()
        out.append(j)
        for s in succs[j]:
            indeg[s] -= 1
            if indeg[s] == 0:
                ready.append(s)
    return out


def sgs_place(inst: Instance, order: Iterable[int]) -> list[int]:
    """SGS tuần tự: mỗi gói theo thứ tự đặt vào ngày sớm nhất ≥ (hết gói trước) mà bộ môn còn đủ người suốt thời lượng."""
    length = sum(inst.dur) + 2
    usage = [[0] * length for _ in inst.caps]
    starts = [0] * inst.n
    for j in order:
        row, cap = usage[inst.disc[j]], inst.caps[inst.disc[j]]
        t = max((starts[p] + inst.dur[p] for p in inst.preds[j]), default=0)
        while any(row[d] + inst.crew[j] > cap for d in range(t, t + inst.dur[j])):
            t += 1
        for d in range(t, t + inst.dur[j]):
            row[d] += inst.crew[j]
        starts[j] = t
    return starts


def span(inst: Instance, starts: Sequence[int]) -> int:
    return max(starts[j] + inst.dur[j] for j in range(inst.n))


# ---------------------------------------------------------------- cách 3: vét mọi hoán vị (chỉ bài rất nhỏ)
def brute_force_optimum(inst: Instance) -> int:
    """Tối ưu bằng cách thử MỌI hoán vị hợp quan hệ qua SGS tuần tự (đủ để chứa một lịch tối ưu: mọi lịch tích cực sinh được từ một hoán vị)."""
    best = 10**9
    for order in itertools.permutations(range(inst.n)):
        pos = {j: k for k, j in enumerate(order)}
        if any(pos[p] > pos[j] for p, j in inst.edges()):
            continue
        best = min(best, span(inst, sgs_place(inst, order)))
    return best


# ---------------------------------------------------------------- cách 1: nhánh cận tự viết
@dataclass
class ExactResult:
    optimum: int | None  # None = chạm giới hạn nút, chưa vét cạn
    starts: list[int]
    nodes: int
    best_found: int = 0  # makespan tốt nhất đã thấy (cận trên; bằng optimum khi vét cạn xong)


class _BranchAndBound:
    """Duyệt SGS tuần tự theo thứ tự (ngày bắt đầu, chỉ số) KHÔNG giảm. Mọi lịch tích cực đều sinh được từ đúng một thứ tự như thế
    (xếp gói theo ngày bắt đầu; nếu một gói còn dịch trái được khi chỉ xét các gói đứng trước thì nó cũng dịch trái được trong lịch gốc —
    gói đứng sau đều bắt đầu muộn hơn, chỉ chiếm chỗ từ ngày bắt đầu của chính nó trở đi — trái với giả thiết tích cực). Cắt nhánh bằng cận:
    (1) mọi gói chưa xếp bắt đầu ≥ ngày bắt đầu gói vừa xếp; (2) đường găng theo ngày sớm nhất đã cập nhật; (3) công còn lại của từng bộ môn
    trong [ngày vừa xếp, C)."""

    def __init__(self, inst: Instance, limit: int) -> None:
        self.inst, self.limit, self.nodes = inst, limit, 0
        self.tail = _tails(inst)
        self.topo = _topo(inst)
        self.length = sum(inst.dur) + 2
        self.usage = [[0] * self.length for _ in inst.caps]
        self.starts = [-1] * inst.n
        self.work_left = [0] * len(inst.caps)
        for j in range(inst.n):
            self.work_left[inst.disc[j]] += inst.dur[j] * inst.crew[j]
        order = sorted(range(inst.n), key=lambda j: -self.tail[j])
        self.best_starts = sgs_place(inst, [j for j in self._respect_precedence(order)])
        self.best = span(inst, self.best_starts)
        self.aborted = False

    def _respect_precedence(self, order: Sequence[int]) -> list[int]:
        """Thứ tự ưu tiên theo `order` nhưng gói chỉ được xếp khi mọi gói trước nó đã xếp."""
        done: set[int] = set()
        out: list[int] = []
        pending = list(order)
        while pending:
            j = next(x for x in pending if all(p in done for p in self.inst.preds[x]))
            pending.remove(j)
            done.add(j)
            out.append(j)
        return out

    def _bound(self, last_t: int, current: int) -> int:
        inst = self.inst
        est = [0] * inst.n
        best = current
        for j in self.topo:
            if self.starts[j] >= 0:
                est[j] = self.starts[j]
                continue
            est[j] = max([last_t, *(est[p] + inst.dur[p] for p in inst.preds[j])])
            best = max(best, est[j] + self.tail[j])
        for k, cap in enumerate(inst.caps):
            placed = sum(self.usage[k][last_t:])
            best = max(best, last_t + math.ceil((placed + self.work_left[k]) / cap))
        return best

    def _earliest(self, j: int) -> int:
        inst = self.inst
        row, cap = self.usage[inst.disc[j]], inst.caps[inst.disc[j]]
        t = max((self.starts[p] + inst.dur[p] for p in inst.preds[j]), default=0)
        while any(row[d] + inst.crew[j] > cap for d in range(t, t + inst.dur[j])):
            t += 1
        return t

    def _toggle(self, j: int, t: int, sign: int) -> None:
        inst = self.inst
        row = self.usage[inst.disc[j]]
        for d in range(t, t + inst.dur[j]):
            row[d] += sign * inst.crew[j]
        self.work_left[inst.disc[j]] -= sign * inst.dur[j] * inst.crew[j]
        self.starts[j] = t if sign > 0 else -1

    def run(self) -> ExactResult:
        self._descend(0, 0, -1, 0)
        return ExactResult(None if self.aborted else self.best, self.best_starts, self.nodes, self.best)

    def _descend(self, placed: int, last_t: int, last_j: int, current: int) -> None:
        inst = self.inst
        if self.aborted:
            return
        self.nodes += 1
        if self.nodes > self.limit:
            self.aborted = True
            return
        if placed == inst.n:
            if current < self.best:
                self.best, self.best_starts = current, list(self.starts)
            return
        if self._bound(last_t, current) >= self.best:
            return
        options: list[tuple[int, int]] = []
        for j in range(inst.n):
            if self.starts[j] < 0 and all(self.starts[p] >= 0 for p in inst.preds[j]):
                t = self._earliest(j)
                if (t, j) > (last_t, last_j):
                    options.append((t, j))
        options.sort(key=lambda o: (o[0], -self.tail[o[1]], o[1]))
        for t, j in options:
            self._toggle(j, t, +1)
            self._descend(placed + 1, t, j, max(current, t + inst.dur[j]))
            self._toggle(j, t, -1)


def exact_optimum(inst: Instance, limit: int = NODE_LIMIT) -> ExactResult:
    return _BranchAndBound(inst, limit).run()


# ---------------------------------------------------------------- cách 2: MILP theo ngày tự dựng
@dataclass(frozen=True)
class MilpResult:
    value: int | None  # makespan tìm được, None nếu không có lời giải trong chân trời
    proved: bool  # HiGHS báo tối ưu (trạng thái 0)
    rescued: bool = False  # lần đầu HiGHS báo "không khả thi" sai, chạy lại không presolve mới ra lời giải


def _milp_rows(inst: Instance, horizon: int) -> tuple[list[tuple[int, int]], sparse.csr_matrix, np.ndarray, np.ndarray]:
    """Ma trận ràng buộc của MILP x[j,t] (cửa sổ thô [0, horizon − thời lượng], không dùng ngày sớm/đuôi); cột cuối là makespan."""
    n = inst.n
    cols = [(j, t) for j in range(n) for t in range(horizon - inst.dur[j] + 1)]
    index = {c: k for k, c in enumerate(cols)}
    c_col = len(cols)
    rows: list[int] = []
    cs: list[int] = []
    vs: list[float] = []
    lo: list[float] = []
    hi: list[float] = []

    def add(entries: list[tuple[int, float]], low: float, high: float) -> None:
        r = len(lo)
        for col, val in entries:
            rows.append(r)
            cs.append(col)
            vs.append(val)
        lo.append(low)
        hi.append(high)

    for j in range(n):
        add([(index[(j, t)], 1.0) for t in range(horizon - inst.dur[j] + 1)], 1.0, 1.0)
        add([(index[(j, t)], float(t + inst.dur[j])) for t in range(horizon - inst.dur[j] + 1)] + [(c_col, -1.0)], -np.inf, 0.0)
    for p, j in inst.edges():
        add([(index[(p, t)], float(t + inst.dur[p])) for t in range(horizon - inst.dur[p] + 1)]
            + [(index[(j, t)], -float(t)) for t in range(horizon - inst.dur[j] + 1)], -np.inf, 0.0)
    for k, cap in enumerate(inst.caps):
        for day in range(horizon):
            entries = [(index[(j, t)], float(inst.crew[j])) for j in range(n) if inst.disc[j] == k
                       for t in range(max(0, day - inst.dur[j] + 1), min(day, horizon - inst.dur[j]) + 1)]
            if entries:
                add(entries, -np.inf, float(cap))
    return cols, sparse.csr_matrix((vs, (rows, cs)), shape=(len(lo), c_col + 1)), np.array(lo), np.array(hi)


def milp_optimum(inst: Instance, horizon: int, time_limit: float = 30.0) -> MilpResult:
    """Tối ưu bằng MILP tự dựng trong chân trời `horizon`. HiGHS (scipy 1.16.2, presolve bật) đôi khi báo "không khả thi" SAI trên mô hình
    này (đo 22/12: hạt giống 264 ở chân trời 14 trong khi có lịch 14 ngày hợp lệ); khi đó chạy lại không presolve và ghi `rescued`."""
    cols, matrix, lo, hi = _milp_rows(inst, horizon)
    c_col = len(cols)
    cost = np.zeros(c_col + 1)
    cost[c_col] = 1.0
    constraints = LinearConstraint(matrix, lo, hi)
    integrality = np.array([1] * c_col + [0])
    bounds = Bounds(np.zeros(c_col + 1), np.array([1.0] * c_col + [float(horizon)]))
    options: dict[str, Any] = {"disp": False, "time_limit": time_limit, "mip_rel_gap": 0.0}
    res = milp(cost, constraints=constraints, integrality=integrality, bounds=bounds, options=options)
    rescued = False
    if res.x is None and res.status == 2:
        res = milp(cost, constraints=constraints, integrality=integrality, bounds=bounds, options={**options, "presolve": False})
        rescued = res.x is not None
    if res.x is None:
        return MilpResult(None, False)
    return MilpResult(int(round(res.x[c_col])), res.status == 0, rescued)


# ---------------------------------------------------------------- phép kiểm một bài
@dataclass
class Outcome:
    seed: int
    n: int
    mode: str
    optimum: int | None = None
    lb: int = 0
    ht: int = 0
    en: int = 0
    best_independent: int = 0
    search_mk: int | None = None
    solve_status: str = ""
    solve_mk: int | None = None
    solve_bound: int | None = None
    milp_checked: bool = False
    milp_rescued: bool = False
    solve_generations: int = 8
    method: str = ""
    exact_nodes: int = 0
    seconds: float = 0.0
    violations: list[str] = field(default_factory=list)


def find_optimum(inst: Instance, out: Outcome, with_milp: bool, node_limit: int) -> int | None:
    """Tối ưu của một bài bằng nhánh cận tự viết, đối chiếu MILP tự dựng khi chứng minh được; hết giới hạn nút thì tin MILP (đã chứng minh).
    Ghi cách tìm vào `out.method`, vi phạm vào `out.violations`; trả None khi không có tối ưu đáng tin."""
    exact = exact_optimum(inst, node_limit)
    out.exact_nodes = exact.nodes
    if exact.optimum is None:
        fallback = milp_optimum(inst, exact.best_found)
        out.milp_rescued = fallback.rescued
        if not fallback.proved or fallback.value is None:
            out.violations.append("không tìm được tối ưu đáng tin (nhánh cận hết giới hạn nút, MILP chưa chứng minh)")
            return None
        out.milp_checked, out.method = True, "MILP"
        return fallback.value
    out.method = "nhánh cận"
    if own_check(inst, exact.starts) or span(inst, exact.starts) != exact.optimum:
        out.violations.append("lịch tối ưu của nhánh cận tự sai")
    if with_milp:
        result = milp_optimum(inst, exact.optimum)
        out.milp_checked, out.milp_rescued = result.proved, result.rescued
        if result.value is None or result.value < exact.optimum or (result.proved and result.value != exact.optimum):
            out.violations.append(f"nhánh cận {exact.optimum} ≠ MILP {result.value}")
        elif result.proved:
            out.method = "nhánh cận + MILP"
    return exact.optimum


def check_instance(sched: Any, inst: Instance, search_generations: int = 8, with_milp: bool = True, with_solve: bool = False,
                   solve_limit: float = 10.0, node_limit: int = NODE_LIMIT) -> Outcome:
    """Một bài: tối ưu độc lập (xem `find_optimum`), rồi đòi các bất đẳng thức; mọi vi phạm ghi vào `violations`."""
    t0 = time.perf_counter()
    out = Outcome(inst.seed, inst.n, inst.mode, solve_generations=search_generations)
    optimum = find_optimum(inst, out, with_milp, node_limit)
    if optimum is None:
        return out
    out.optimum = optimum
    problem = inst.to_problem(sched)
    out.lb = sched.lower_bound(problem).value
    out.ht = sched.head_tail_bound(problem)
    if out.lb > optimum:
        out.violations.append(f"lower_bound {out.lb} > tối ưu {optimum}")
    if out.ht > optimum:
        out.violations.append(f"head_tail_bound {out.ht} > tối ưu {optimum}")
    _check_extended_bounds(sched, inst, problem, optimum, out)
    _check_search(sched, inst, problem, optimum, search_generations, out)
    if with_solve:
        _check_solve(sched, problem, optimum, solve_limit, out)
    out.seconds = time.perf_counter() - t0
    return out


def _check_extended_bounds(sched: Any, inst: Instance, problem: Any, optimum: int, out: Outcome) -> None:
    """Cận năng lượng (một mình và trong `independent_bounds`) ≤ tối ưu; đầu/đuôi hiệu chỉnh đúng trên nhiều lịch khả thi bất kỳ."""
    if not hasattr(sched, "energetic_bound"):
        return
    out.en = sched.energetic_bound(problem)
    breakdown = sched.independent_bounds(problem)
    out.best_independent = breakdown.best
    if out.en > optimum:
        out.violations.append(f"energetic_bound {out.en} > tối ưu {optimum}")
    for name, value in breakdown.parts:
        if value > optimum:
            out.violations.append(f"independent_bounds[{name}] {value} > tối ưu {optimum}")
    if breakdown.best < max(out.lb, out.ht):
        out.violations.append("independent_bounds.best nhỏ hơn cận rẻ")
    heads, tails = sched.extended_heads(problem), sched.extended_tails(problem)
    rng = random.Random(inst.seed)
    for k in range(12):
        order = _random_topological(inst, rng)
        starts = sgs_place(inst, order)
        makespan = span(inst, starts)
        for j in range(inst.n):
            if starts[j] < heads[f"T{j}"] or makespan - (starts[j] + inst.dur[j]) < tails[f"T{j}"]:
                out.violations.append(f"đầu/đuôi hiệu chỉnh vượt một lịch khả thi: T{j} bắt đầu {starts[j]} (đầu {heads[f'T{j}']}), "
                                      f"còn {makespan - starts[j] - inst.dur[j]} ngày sau (đuôi {tails[f'T{j}']})")
                return


def _random_topological(inst: Instance, rng: random.Random) -> list[int]:
    """Một thứ tự tô-pô ngẫu nhiên của bài (để sinh các lịch khả thi đủ kiểu bằng SGS)."""
    indeg = [len(p) for p in inst.preds]
    succs: list[list[int]] = [[] for _ in range(inst.n)]
    for p, j in inst.edges():
        succs[p].append(j)
    ready = [j for j in range(inst.n) if indeg[j] == 0]
    out: list[int] = []
    while ready:
        j = ready.pop(rng.randrange(len(ready)))
        out.append(j)
        for s in succs[j]:
            indeg[s] -= 1
            if indeg[s] == 0:
                ready.append(s)
    return out


def _check_search(sched: Any, inst: Instance, problem: Any, optimum: int, generations: int, out: Outcome) -> None:
    found = sched.search_schedule(problem, time_limit=10.0, seed=inst.seed, stall_generations=generations)
    out.search_mk = found.makespan
    starts = [found.starts[f"T{j}"] for j in range(inst.n)]
    if found.makespan < optimum:
        out.violations.append(f"search_schedule {found.makespan} < tối ưu {optimum}")
    if span(inst, starts) != found.makespan:
        out.violations.append("search_schedule khai makespan khác lịch thật")
    if own_check(inst, starts) or not sched.verify_schedule(problem, sched.intervals_of(problem, found.starts)).ok:
        out.violations.append("lịch search_schedule trượt bộ kiểm")


def _check_solve(sched: Any, problem: Any, optimum: int, limit: float, out: Outcome) -> None:
    """solve_schedule hai kiểu: đầy đủ (tìm kiếm + MILP) và "chỉ cận" (tìm kiếm yếu, không dựng MILP) — kiểu sau buộc lời khai tối ưu
    chỉ dựa vào việc makespan chạm một cận độc lập, nên bắt được cận hoặc điều kiện khai tối ưu quá tay."""
    variants = ({"stall_generations": max(1, out.solve_generations)}, {"stall_generations": 1, "exact_variable_limit": 1})
    for kwargs in variants:
        s = sched.solve_schedule(problem, time_limit=limit, seed=out.seed, search_fraction=0.2, **kwargs)
        if "exact_variable_limit" not in kwargs:
            out.solve_status, out.solve_mk, out.solve_bound = s.status.value, s.makespan, s.best_bound
        _check_solve_result(sched, problem, optimum, s, out, "chỉ cận" if "exact_variable_limit" in kwargs else "đầy đủ")


def _check_solve_result(sched: Any, problem: Any, optimum: int, s: Any, out: Outcome, kind: str) -> None:
    if s.makespan is None or s.makespan < optimum:
        out.violations.append(f"solve_schedule[{kind}] makespan {s.makespan} < tối ưu {optimum}")
        return
    if s.best_bound > optimum:
        out.violations.append(f"solve_schedule[{kind}] best_bound {s.best_bound} > tối ưu {optimum}")
    if s.status is sched.SolveStatus.OPTIMAL and s.makespan != optimum:
        out.violations.append(f"solve_schedule[{kind}] khai TỐI ƯU {s.makespan} nhưng tối ưu thật {optimum}")
    if hasattr(s, "proof") and s.status is sched.SolveStatus.OPTIMAL and not s.proof:
        out.violations.append("solve_schedule khai tối ưu mà không nêu bằng chứng (proof rỗng)")
    if hasattr(s, "proof") and s.proof in {n for n, _ in (s.bounds.parts if s.bounds else ())} and s.makespan != s.bounds.best:
        out.violations.append(f"solve_schedule nêu bằng chứng '{s.proof}' nhưng makespan {s.makespan} không chạm cận tốt nhất {s.bounds.best}")
    if not sched.verify_schedule(problem, sched.intervals_of(problem, s.starts)).ok:
        out.violations.append("lịch solve_schedule trượt bộ kiểm")


# ---------------------------------------------------------------- chạy hàng loạt và báo số
_WORKER_CACHE: dict[str, ModuleType] = {}


def _run_one(args: tuple[int, str | None, dict[str, Any]]) -> Outcome:
    seed, module_path, kwargs = args
    key = module_path or ""
    if key not in _WORKER_CACHE:
        _WORKER_CACHE[key] = load_scheduling(module_path)
    inst = make_instance(seed)
    try:
        return check_instance(_WORKER_CACHE[key], inst, **kwargs)
    except Exception as error:  # noqa: BLE001 — mô-đun đột biến có thể nổ; ghi thành vi phạm thay vì làm sập cả lượt chạy
        return Outcome(seed, inst.n, inst.mode, violations=[f"ngoại lệ {type(error).__name__}: {error}"[:200]])


def run_batch(seeds: Sequence[int], module_path: str | None = None, workers: int = 1, **kwargs: Any) -> list[Outcome]:
    jobs = [(s, module_path, kwargs) for s in seeds]
    if workers <= 1:
        return [_run_one(j) for j in jobs]
    with ProcessPoolExecutor(max_workers=workers) as pool:
        return list(pool.map(_run_one, jobs, chunksize=8))


def summarize(outcomes: Sequence[Outcome]) -> dict[str, Any]:
    """Đếm số bài, số bài mỗi cách tìm tối ưu và số vi phạm từng bất đẳng thức."""
    ok = [o for o in outcomes if o.optimum is not None]
    kinds = ("ngoại lệ", "lower_bound", "head_tail_bound", "energetic_bound", "independent_bounds", "đầu/đuôi hiệu chỉnh", "search_schedule", "≠ MILP", "khai TỐI ƯU", "best_bound", "solve_schedule[", "bằng chứng", "trượt bộ kiểm",
             "không tìm được tối ưu")
    return {
        "so_bai": len(outcomes), "co_toi_uu_doc_lap": len(ok),
        "cach_tim_toi_uu": {m: sum(o.method == m for o in ok) for m in ("nhánh cận + MILP", "nhánh cận", "MILP")},
        "milp_chung_minh_toi_uu": sum(o.milp_checked for o in ok), "milp_phai_chay_lai_khong_presolve": sum(o.milp_rescued for o in outcomes),
        "lb_la_toi_uu": sum(o.lb == o.optimum for o in ok), "ht_la_toi_uu": sum(o.ht == o.optimum for o in ok),
        "ht_chat_hon_lb": sum(o.ht > o.lb for o in ok), "nang_luong_la_toi_uu": sum(o.en == o.optimum for o in ok),
        "nang_luong_chat_hon_dau_duoi": sum(o.en > max(o.lb, o.ht) for o in ok),
        "can_doc_lap_tot_nhat_la_toi_uu": sum(o.best_independent == o.optimum for o in ok),
        "search_dat_toi_uu": sum(o.search_mk == o.optimum for o in ok),
        "vi_pham": {k: sum(any(k in v for v in o.violations) for o in outcomes) for k in kinds},
        "bai_vi_pham": [o.seed for o in outcomes if o.violations], "giay_cong_don": round(sum(o.seconds for o in outcomes), 1),
        "nut_toi_da": max((o.exact_nodes for o in outcomes), default=0),
    }


# ---------------------------------------------------------------- leo đồi đối kháng: săn phản ví dụ của cận
def mutate_instance(inst: Instance, rng: random.Random) -> Instance:
    """Đổi một chỗ của bài (thời lượng, số người, bộ môn, một quan hệ — giữ DAG theo thứ tự tô-pô cũ, hoặc số người của bộ môn)."""
    dur, crew, disc, caps = list(inst.dur), list(inst.crew), list(inst.disc), list(inst.caps)
    preds = [set(p) for p in inst.preds]
    kind, j = rng.randrange(6), rng.randrange(inst.n)
    if kind == 0:
        dur[j] = max(1, min(9, dur[j] + rng.choice((-2, -1, 1, 2))))
    elif kind == 1:
        crew[j] = rng.randint(1, caps[disc[j]])
    elif kind == 2:
        disc[j] = rng.randrange(len(caps))
        crew[j] = min(crew[j], caps[disc[j]])
    elif kind in (3, 4):
        order = _topo(inst)
        pos = {x: k for k, x in enumerate(order)}
        a, b = sorted(rng.sample(range(inst.n), 2), key=lambda x: pos[x])
        preds[b].symmetric_difference_update({a})
    else:
        k = rng.randrange(len(caps))
        caps[k] = max(1, min(3, caps[k] + rng.choice((-1, 1))))
        crew = [min(c, caps[disc[x]]) for x, c in enumerate(crew)]
    return Instance(inst.seed, "doi-khang", tuple(dur), tuple(crew), tuple(disc), tuple(caps), tuple(tuple(sorted(q)) for q in preds))


def adversarial_chain(args: tuple[str | None, int, int]) -> dict[str, Any]:
    """Một chuỗi leo đồi: giữ bài mà (cận năng lượng − cận thô) càng lớn càng tốt khi cận vẫn chạm tối ưu — tức dồn vào vùng cận chặt nhất,
    nơi nếu chứng minh sai thì cận sẽ vượt tối ưu. Dừng ngay khi có phản ví dụ (cận > tối ưu thật)."""
    module_path, seed, steps = args
    sched = load_scheduling(module_path)
    rng = random.Random(seed)

    def score(inst: Instance) -> tuple[int, int, int] | None:
        exact = exact_optimum(inst, 60_000)
        if exact.optimum is None:
            return None
        problem = inst.to_problem(sched)
        cheap = max(sched.lower_bound(problem).value, sched.head_tail_bound(problem))
        return exact.optimum, cheap, sched.independent_bounds(problem).best

    inst = make_instance(seed)
    current = score(inst)
    while current is None:
        inst = make_instance(rng.randrange(10**6))
        current = score(inst)
    tested = tight = skipped = 0
    for _ in range(steps):
        candidate = mutate_instance(inst, rng)
        result = score(candidate)
        tested += 1
        if result is None:
            skipped += 1
            continue
        optimum, cheap, best = result
        if best > optimum:
            return {"phan_vi_du": candidate, "diem": result, "da_thu": tested}
        tight += best == optimum
        if best - cheap >= current[2] - current[1]:  # giữ bài mà cận mạnh hơn cận rẻ nhiều nhất (đi vào vùng cận chặt)
            inst, current = candidate, result
    return {"phan_vi_du": None, "da_thu": tested, "chat": tight, "bo_qua": skipped, "diem_cuoi": current}


def run_adversary(module_path: str | None, chains: int, steps: int, workers: int) -> list[dict[str, Any]]:
    jobs = [(module_path, 1000 + c, steps) for c in range(chains)]
    if workers <= 1:
        return [adversarial_chain(j) for j in jobs]
    with ProcessPoolExecutor(max_workers=workers) as pool:
        return list(pool.map(adversarial_chain, jobs))


# ---------------------------------------------------------------- pytest: phần chạy nhanh
FAST_SEEDS = range(0, 70)
TINY_SEEDS = [s for s in range(400, 460) if make_instance(s).n <= 7][:25]


def test_oracle_matches_hand_solved_instances() -> None:
    """Bộ tìm tối ưu tự viết phải ra đúng các đáp án tính tay: 3 gói × 3 ngày 2 người = 6; KT(4)+KT(4) một người rồi P(3) = 11."""
    three = Instance(0, "tay", (3, 3, 3), (1, 1, 1), (0, 0, 0), (2,), ((), (), ()))
    assert exact_optimum(three).optimum == 6 == brute_force_optimum(three)
    linked = Instance(0, "tay", (4, 4, 2, 2, 3, 3), (1,) * 6, (0, 0, 1, 1, 2, 2), (1, 1, 1), ((), (), (), (), (0, 2), (1, 3)))
    assert exact_optimum(linked).optimum == 11 == brute_force_optimum(linked)


@pytest.mark.parametrize("seed", TINY_SEEDS)
def test_branch_and_bound_equals_brute_force_on_tiny_instances(seed: int) -> None:
    """Chấm chính bộ nhánh cận: trên bài ≤ 7 gói nó phải ra đúng tối ưu của vét mọi hoán vị (bằng chứng cho luật thứ tự không giảm)."""
    inst = make_instance(seed)
    assert inst.n <= 7
    assert exact_optimum(inst).optimum == brute_force_optimum(inst)


def test_generator_is_deterministic_and_within_spec() -> None:
    a = [make_instance(s) for s in range(60)]
    assert a == [make_instance(s) for s in range(60)]
    for inst in a:
        assert 3 <= inst.n <= 12 and 1 <= len(inst.caps) <= 3 and all(1 <= c <= 3 for c in inst.caps)
        assert all(1 <= d <= 9 for d in inst.dur) and all(1 <= inst.crew[j] <= inst.caps[inst.disc[j]] for j in range(inst.n))
        assert len(_topo(inst)) == inst.n  # là DAG
    assert {i.mode for i in a} == {"dag", "layered"}


def test_bounds_never_exceed_independent_optimum_fast() -> None:
    """Phần chạy nhanh của phép kiểm: 70 bài; cận ≤ tối ưu (độc lập cả hai cách), tìm kiếm ≥ tối ưu và lịch qua bộ kiểm."""
    sched = load_scheduling()
    outcomes = run_batch(list(FAST_SEEDS))
    stats = summarize(outcomes)
    assert stats["so_bai"] == 70 and stats["co_toi_uu_doc_lap"] == 70, stats
    assert not stats["bai_vi_pham"], [(o.seed, o.violations) for o in outcomes if o.violations]
    assert stats["milp_chung_minh_toi_uu"] >= 65, stats  # MILP độc lập phải chứng minh được đa số bài, và đều bằng nhánh cận
    assert stats["ht_chat_hon_lb"] >= 5, stats  # có bài mà cận đầu–đuôi thật sự chặt hơn cận thô, nếu không phép kiểm này vô nghĩa
    assert sched is not None


def test_energetic_bound_beats_head_tail_and_equals_optimum_on_known_seeds() -> None:
    """Cận năng lượng chặt hơn max(cận tải/đường găng, đầu–đuôi) và chạm đúng tối ưu ở các bài nhỏ này (số đo 22/12, đối chiếu nhánh cận)."""
    sched = load_scheduling()
    for seed, cheap, optimum in ((4, 13, 18), (54, 17, 18), (100, 11, 12), (21, 6, 7), (66, 16, 17)):
        inst = make_instance(seed)
        problem = inst.to_problem(sched)
        breakdown = sched.independent_bounds(problem)
        assert max(sched.lower_bound(problem).value, sched.head_tail_bound(problem)) == cheap
        assert breakdown.energetic == breakdown.best == optimum == exact_optimum(inst).optimum
        assert breakdown.source_of(optimum) == "cận năng lượng"


def test_extended_tails_and_heads_count_shared_people_of_same_discipline() -> None:
    """j → Z1, Z2, Z3 (bộ môn Z, 1 người, 4 ngày mỗi gói): sau khi j xong còn ít nhất 12 ngày (chia đều 1 người), không phải 4 như đuôi theo quan hệ;
    đối xứng: Y1, Y2, Y3 → k thì k không thể bắt đầu trước ngày 12."""
    sched = load_scheduling()
    task, problem = sched.Task, sched.Problem
    down = problem((task("j", "A", 1), task("Z1", "Z", 4), task("Z2", "Z", 4), task("Z3", "Z", 4)), {"A": 1, "Z": 1},
                   (("j", "Z1"), ("j", "Z2"), ("j", "Z3")))
    assert sched.tail_lengths(down)["j"] - 1 == 4 and sched.extended_tails(down)["j"] == 12
    up = problem((task("Y1", "Z", 4), task("Y2", "Z", 4), task("Y3", "Z", 4), task("k", "A", 1)), {"A": 1, "Z": 1},
                 (("Y1", "k"), ("Y2", "k"), ("Y3", "k")))
    assert sched.earliest_starts(up)["k"] == 4 and sched.extended_heads(up)["k"] == 12
    plain = problem((task("A1", "A", 2), task("A2", "A", 3)), {"A": 1}, (("A1", "A2"),))  # chuỗi thuần: hiệu chỉnh không đổi gì
    assert sched.extended_tails(plain) == {"A1": 3, "A2": 0} and sched.extended_heads(plain) == {"A1": 0, "A2": 2}


def test_extended_bounds_never_below_plain_ones_on_fast_seeds() -> None:
    sched = load_scheduling()
    for seed in FAST_SEEDS:
        problem = make_instance(seed).to_problem(sched)
        es, tail = sched.earliest_starts(problem), sched.tail_lengths(problem)
        heads, tails = sched.extended_heads(problem), sched.extended_tails(problem)
        assert all(heads[t.id] >= es[t.id] and tails[t.id] >= tail[t.id] - t.duration for t in problem.tasks), seed
        breakdown = sched.independent_bounds(problem)
        assert breakdown.best == max(v for _, v in breakdown.parts) >= sched.head_tail_bound(problem)


def test_milp_oracle_survives_highs_false_infeasible_on_seed_264() -> None:
    """Hạt giống 264 ở chân trời 14: HiGHS (scipy 1.16.2, presolve bật) từng báo SAI "không khả thi" trong khi lịch 14 ngày có thật.
    MILP tự dựng phải chạy lại không presolve và ra 14; nếu bản scipy khác không còn lỗi, chân trời 14 vẫn phải ra 14."""
    inst = make_instance(264)
    assert exact_optimum(inst).optimum == 14
    result = milp_optimum(inst, 14)
    assert result.value == 14 and result.proved


def test_run_milp_retries_without_presolve_when_highs_reports_infeasible(monkeypatch: pytest.MonkeyPatch) -> None:
    """`_run_milp` chỉ xác nhận "không khả thi" sau khi chạy lại không presolve; lần đầu giả vờ báo sai thì kết quả phải lấy từ lần hai."""
    sched = load_scheduling()
    problem = make_instance(5).to_problem(sched)
    model = sched._build_model(problem, sched.start_windows(problem, 40), 40, 0)
    real, calls = sched.milp, []

    def lying_milp(*args: Any, **kwargs: Any) -> Any:
        calls.append(kwargs["options"].get("presolve", True))
        if len(calls) == 1:
            return types.SimpleNamespace(status=2, x=None, message="giả: không khả thi")
        return real(*args, **kwargs)

    monkeypatch.setattr(sched, "milp", lying_milp)
    res = sched._run_milp(model, 20.0, 1e-6)
    assert calls == [True, False] and res.status == 0 and res.x is not None


def test_solve_schedule_does_not_report_infeasible_when_incumbent_fits_the_horizon(monkeypatch: pytest.MonkeyPatch) -> None:
    """Bộ giải nói dối "không khả thi" (status 2) trong khi lịch đang giữ nằm trong chân trời ⇒ KHÔNG được trả INFEASIBLE rỗng."""
    sched = load_scheduling()
    tasks, prec = [], []
    for z in range(5):
        spec = (("KT", 1 + (z * 5 + 2) % 9), ("KC", 1 + (z * 3 + 1) % 7), ("P", 2 + (z * 7 + 3) % 13), ("M", 1 + (z * 4 + 5) % 11), ("XD", 1 + (z * 2) % 5))
        tasks += [sched.Task(f"{d}{z}", d, n) for d, n in spec]
        prec += [(f"KT{z}", f"P{z}"), (f"KC{z}", f"P{z}"), (f"KT{z}", f"M{z}"), (f"KC{z}", f"M{z}"), (f"P{z}", f"XD{z}"), (f"M{z}", f"XD{z}")]
    problem = sched.Problem(tuple(tasks), {"KT": 2, "KC": 1, "P": 2, "M": 1, "XD": 1}, tuple(prec))
    monkeypatch.setattr(sched, "milp", lambda *a, **k: types.SimpleNamespace(status=2, x=None, message="giả: không khả thi"))
    s = sched.solve_schedule(problem, time_limit=20.0, search_fraction=0.0, exact_variable_limit=10**9)
    assert s.solver_status == 2 and s.status is not sched.SolveStatus.INFEASIBLE and s.makespan is not None
    assert any("bỏ kết luận của bộ giải" in n for n in s.notes)
    assert sched.verify_schedule(problem, sched.intervals_of(problem, s.starts)).ok


def test_da1_trial_bounds_regression_pa1_pa3() -> None:
    """Hồi quy đo 22/12 trên dự án đo với SỐ THỬ (không phải năng suất thật): PA1 cận đầu–đuôi 188 → cận năng lượng 191 (lịch 193);
    PA3 178 → 179 = lịch 179 ⇒ PA3 tối ưu được chứng minh bằng cận độc lập."""
    sched = load_scheduling()
    spec = importlib.util.spec_from_file_location("xep_lich_bound_test", SKILL_ROOT / "scripts" / "xep_lich.py")
    assert spec is not None and spec.loader is not None
    xep_lich = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = xep_lich
    spec.loader.exec_module(xep_lich)
    floors, towers, _ = xep_lich.load_floors("da1")
    expected = {1: (173, "P", 188, 191), 3: (173, "P", 178, 179)}
    for option, (load, discipline, head_tail, energetic) in expected.items():
        staffing = xep_lich.staffing_from_raw(xep_lich.TRIAL_STAFFING, option)
        problem = xep_lich.build_problem(xep_lich.zones_from_floors(floors, staffing.repeat_factor), staffing, option, towers)
        b = sched.independent_bounds(problem)
        assert (b.load, b.load_discipline, b.head_tail, b.energetic) == (load, discipline, head_tail, energetic), (option, b)


def _mutated(sched: Any, **overrides: Any) -> Any:
    namespace = types.SimpleNamespace(**{k: getattr(sched, k) for k in dir(sched) if not k.startswith("__")})
    for key, value in overrides.items():
        setattr(namespace, key, value)
    return namespace


def test_checker_bites_when_head_tail_bound_is_inflated() -> None:
    """Phép kiểm phải ĐỎ khi cận bị cộng 1 (cận lớn hơn tối ưu ở mọi bài mà cận chạm tối ưu)."""
    sched = load_scheduling()
    wrong = _mutated(sched, head_tail_bound=lambda p: sched.head_tail_bound(p) + 1)
    outcomes = run_batch_local(wrong, list(range(0, 40)))
    assert any("head_tail_bound" in v for o in outcomes for v in o.violations)


def test_checker_bites_when_lower_bound_is_inflated() -> None:
    sched = load_scheduling()
    real = sched.lower_bound
    inflated = lambda p: types.SimpleNamespace(value=real(p).value + 1)  # noqa: E731
    wrong = _mutated(sched, lower_bound=inflated)
    outcomes = run_batch_local(wrong, list(range(0, 40)))
    assert any("lower_bound" in v for o in outcomes for v in o.violations)


def test_checker_bites_when_energetic_bound_is_inflated() -> None:
    """Cận năng lượng bị cộng 1 (và một đột biến tinh vi: đầu hiệu chỉnh lố thêm 1 ngày) phải làm phép kiểm đỏ."""
    sched = load_scheduling()
    real_energetic = sched.energetic_bound
    wrong = _mutated(sched, energetic_bound=lambda p, start_at=0: real_energetic(p, start_at) + 1)
    assert any("energetic_bound" in v for o in run_batch_local(wrong, list(range(0, 40))) for v in o.violations)
    real_heads = sched.extended_heads
    off_by_one = _mutated(sched, extended_heads=lambda p: {k: v + 1 for k, v in real_heads(p).items()})
    assert any("đầu/đuôi hiệu chỉnh" in v for o in run_batch_local(off_by_one, list(range(0, 40))) for v in o.violations)


def run_batch_local(sched: Any, seeds: Sequence[int]) -> list[Outcome]:
    return [check_instance(sched, make_instance(s), with_milp=False) for s in seeds]


# ---------------------------------------------------------------- chạy tay
def _parse(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Kiểm độc lập cận dưới của bộ xếp lịch trên bài nhỏ có tối ưu biết chắc.")
    parser.add_argument("--tu", type=int, default=0, help="hạt giống đầu của dãy bài")
    parser.add_argument("--so-bai", type=int, default=300)
    parser.add_argument("--mo-dun", default=None, help="đường dẫn scheduling.py cần kiểm (mặc định: bản trong core/)")
    parser.add_argument("--luong", type=int, default=1, help="số tiến trình chạy song song")
    parser.add_argument("--giai", action="store_true", help="kiểm cả solve_schedule (chậm hơn: thêm MILP của bộ giải)")
    parser.add_argument("--khong-milp", action="store_true", help="bỏ MILP độc lập (chỉ nhánh cận)")
    parser.add_argument("--the-he", type=int, default=8, help="stall_generations của search_schedule")
    parser.add_argument("--doi-khang", type=int, default=0, help="số chuỗi leo đồi đối kháng (săn phản ví dụ); 0 = không chạy")
    parser.add_argument("--buoc", type=int, default=1500, help="số bước mỗi chuỗi leo đồi")
    return parser.parse_args(argv)


def _main_adversary(args: argparse.Namespace) -> int:
    t0 = time.perf_counter()
    results = run_adversary(args.mo_dun, args.doi_khang, args.buoc, args.luong)
    found = [r for r in results if r["phan_vi_du"] is not None]
    print(f"mô-đun: {args.mo_dun or SCHEDULING_PATH}; {args.doi_khang} chuỗi × {args.buoc} bước; {time.perf_counter() - t0:.1f} s")
    print(f"  bài đã thử: {sum(r['da_thu'] for r in results)}; bài mà cận tốt nhất chạm đúng tối ưu: {sum(r.get('chat', 0) for r in results)}; "
          f"bỏ vì vượt giới hạn nút: {sum(r.get('bo_qua', 0) for r in results)}; PHẢN VÍ DỤ: {len(found)}")
    for r in found:
        print(f"  PHẢN VÍ DỤ (tối ưu, cận rẻ, cận tốt nhất) = {r['diem']}: {r['phan_vi_du']}")
    return 1 if found else 0


def main(argv: Sequence[str] | None = None) -> int:
    args = _parse(argv)
    if args.doi_khang:
        return _main_adversary(args)
    seeds = list(range(args.tu, args.tu + args.so_bai))
    t0 = time.perf_counter()
    outcomes = run_batch(seeds, args.mo_dun, args.luong, search_generations=args.the_he, with_milp=not args.khong_milp, with_solve=args.giai)
    stats = summarize(outcomes)
    print(f"mô-đun: {args.mo_dun or SCHEDULING_PATH}; hạt giống {args.tu}..{args.tu + args.so_bai - 1}; tổng {time.perf_counter() - t0:.1f} s")
    for key, value in stats.items():
        print(f"  {key}: {value}")
    for o in outcomes:
        if o.violations:
            print(f"  VI PHẠM hạt giống {o.seed} (n={o.n}, {o.mode}, tối ưu={o.optimum}, lb={o.lb}, ht={o.ht}): {o.violations}")
    return 1 if stats["bai_vi_pham"] else 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
