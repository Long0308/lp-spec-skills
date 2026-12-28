# -*- coding: utf-8 -*-
"""Xếp lịch gói việc dựng mô hình BIM: tìm kiếm BRKGA cho bài lớn, MILP rời rạc theo ngày (scipy HiGHS) cho bài vừa và nhỏ.

Mô-đun thuần: nhận gói việc (thời lượng nguyên theo ngày làm việc, bộ môn, số người
chiếm), số người từng bộ môn và quan hệ trước–sau; trả lịch LUÔN kèm trạng thái,
cận dưới tính độc lập với bộ giải, và bộ kiểm lịch không dùng lại mô hình.
Không đọc tệp, không biết dự án nào.

Mô hình MILP: biến nhị phân x[j, t] = 1 nếu gói j bắt đầu ngày làm việc t (t trong cửa sổ
[bắt đầu sớm nhất theo quan hệ, chân trời − đuôi dài nhất]). Mỗi gói chiếm `crew`
người của bộ môn mình suốt `duration` ngày liên tục, không chia nhỏ, không tăng ca.
Mục tiêu: W·makespan + Σ ngày bắt đầu, với W = số gói × chân trời + 1 để makespan luôn thắng.

Quy trình `solve_schedule`: (1) lịch tham lam làm cận trên khả thi; (2) tìm kiếm BRKGA — quần thể khoá
ưu tiên, mỗi cá thể giải mã bằng SGS tuần tự rồi dồn lịch hai chiều (justification) — luôn giữ lịch khả thi
tốt nhất; (3) MILP đầy đủ với chân trời = lịch tốt nhất, CHỈ khi số biến theo ngày không vượt
`exact_variable_limit` (MILP đầy đủ ở ~28.000 biến không ra lời giải trong 120 giây, còn tìm kiếm ra lịch
tốt hơn trong vài giây). Nguồn lịch trả về: "milp", "brkga" hoặc "tham lam"; không gọi là tối ưu khi chưa
chứng minh (một cận dưới độc lập, hoặc cận đối ngẫu của bộ giải, hoặc MILP đầy đủ chạm makespan).

Cận dưới độc lập, tách riêng từng loại (`BoundBreakdown`): cận tải (ngày·người của bộ môn nút thắt), đường găng,
cận đầu–đuôi (`head_tail_bound`), cận năng lượng (`energetic_bound`, dùng đầu/đuôi đã hiệu chỉnh theo tranh chấp nhân lực của
tổ tiên/hậu duệ cùng bộ môn). Cả bốn đã được phép kiểm ĐỘC LẬP `tests/test_scheduling_bound.py` đối chiếu với tối ưu thật
(nhánh cận tự viết + MILP tự dựng) trên bài nhỏ: không loại nào lớn hơn tối ưu. Trạng thái "tối ưu" chỉ khai khi makespan chạm
một cận trong số đó, hoặc MILP đầy đủ/cận đối ngẫu của bộ giải chứng minh; `Schedule.proof` nói là cái nào.
"""
from __future__ import annotations

import heapq
import math
import random
import time
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from enum import Enum
from typing import Iterable, Mapping, Sequence

import numpy as np
from scipy import sparse
from scipy.optimize import Bounds, LinearConstraint, milp

Interval = tuple[int, int]  # (ngày bắt đầu, ngày kết thúc không gồm) theo chỉ số ngày làm việc

# Số biến nhị phân theo ngày tối đa để còn chạy MILP đầy đủ sau bước tìm kiếm. Đo 22/12 trên bài con của dự án đo (số thử):
# tới ~3.200 biến MILP chứng minh tối ưu trong vài giây; 4.500–6.500 biến dùng hết 40 s; ~22.000–26.000 biến (PA3, PA1)
# MILP đầy đủ không ra lời giải trong 120 s trong khi tìm kiếm ra lịch tốt hơn trong 13–17 s.
EXACT_VARIABLE_LIMIT = 5000
SEARCH_TIME_FRACTION = 0.4  # phần tối đa của giới hạn thời gian dành cho bước tìm kiếm BRKGA
DEFAULT_STALL_GENERATIONS = 60  # dừng khi chừng ấy thế hệ liền không cải thiện lịch tốt nhất
# Hiệu chỉnh đầu/đuôi chỉ xét một bộ môn khi gói có không quá chừng này hậu duệ (tổ tiên) cùng bộ môn đó; vượt thì bỏ qua bộ môn ấy
# (cận yếu hơn nhưng vẫn đúng). Mỗi cặp (gói, bộ môn) tốn O(m² log m).
_ENERGY_ITEM_LIMIT = 80
# Lập luận năng lượng một bộ môn tốn O(n³) số phép tính numpy mỗi lần thử một makespan (n = số gói của bộ môn); bộ môn có nhiều hơn chừng này
# gói bị bỏ qua. Đo 22/12: dự án đo (≤ 25 gói mỗi bộ môn) 0,02 s; 1.200 gói chia 5 bộ môn dưới 0,3 s.
_ENERGY_DISCIPLINE_LIMIT = 150

# Tham số BRKGA (cố định để kết quả tất định theo hạt giống).
_POPULATION = 60
_ELITE = 12  # 20 %
_MUTANTS = 9  # 15 %
_INHERIT_ELITE = 0.7
_SEED_NOISE = (0.05, 0.1, 0.2, 0.3)  # biên độ nhiễu quanh khoá của ba luật ưu tiên khi dựng quần thể đầu


class SolveStatus(str, Enum):
    """Trạng thái lời giải; mọi lịch trả ra đều mang một giá trị này."""

    OPTIMAL = "tối ưu đã chứng minh"
    FEASIBLE = "khả thi, chưa chứng minh tối ưu"
    INFEASIBLE = "không khả thi"
    TIMEOUT_NO_SOLUTION = "hết giờ, bộ giải chưa có lời giải"


@dataclass(frozen=True)
class Task:
    """Một gói việc. `duration` là số ngày làm việc nguyên (≥ 1); `crew` là số người
    của bộ môn bị chiếm đồng thời suốt gói. `person_days`, `label`, `zone` chỉ để báo cáo."""

    id: str
    discipline: str
    duration: int
    crew: int = 1
    label: str = ""
    zone: str = ""
    person_days: float | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.duration, int) or self.duration < 1:
            raise ValueError(f"Gói {self.id!r}: thời lượng phải là số nguyên ≥ 1, đang là {self.duration!r}")
        if not isinstance(self.crew, int) or self.crew < 1:
            raise ValueError(f"Gói {self.id!r}: số người chiếm phải là số nguyên ≥ 1, đang là {self.crew!r}")


@dataclass(frozen=True)
class Problem:
    """Bài toán: gói việc, số người từng bộ môn, quan hệ (trước, sau): gói sau chỉ bắt đầu
    khi gói trước xong. `horizon` = chân trời (số ngày làm việc tối đa); None = lấy từ lịch tốt nhất đã tìm được."""

    tasks: tuple[Task, ...]
    capacities: Mapping[str, int]
    precedences: tuple[tuple[str, str], ...] = ()
    horizon: int | None = None

    def __post_init__(self) -> None:
        ids = [t.id for t in self.tasks]
        if len(set(ids)) != len(ids):
            dup = sorted({i for i in ids if ids.count(i) > 1})
            raise ValueError(f"Mã gói trùng: {dup}")
        for t in self.tasks:
            cap = self.capacities.get(t.discipline)
            if cap is None or cap < 1:
                raise ValueError(f"Gói {t.id!r}: bộ môn {t.discipline!r} không có số người (≥ 1)")
            if t.crew > cap:
                raise ValueError(f"Gói {t.id!r} cần {t.crew} người, bộ môn {t.discipline!r} chỉ có {cap}")
        known = set(ids)
        for before, after in self.precedences:
            if before not in known or after not in known:
                raise ValueError(f"Quan hệ ({before!r} → {after!r}) nhắc tới gói không có trong bài")
        topological_order(self)  # ném lỗi nếu có vòng

    def task(self, task_id: str) -> Task:
        for t in self.tasks:
            if t.id == task_id:
                return t
        raise KeyError(task_id)


@dataclass(frozen=True)
class LowerBound:
    """Cận dưới của makespan tính độc lập với bộ giải."""

    value: int
    by_resource: Mapping[str, int]  # bộ môn -> ceil(tổng ngày·người ÷ số người)
    critical_path: int  # đường găng theo quan hệ trước–sau (tổng thời lượng dài nhất)

    @property
    def binding(self) -> str:
        """Yếu tố quyết định cận dưới: tên bộ môn nút thắt, hoặc "đường găng"."""
        for k, v in self.by_resource.items():
            if v == self.value:
                return k
        return "đường găng"


@dataclass(frozen=True)
class BoundBreakdown:
    """Các cận dưới ĐỘC LẬP với bộ giải, tách riêng từng loại: `load` = cận tải (ngày·người của bộ môn nút thắt ÷ số người,
    `load_discipline` là bộ môn đó), `critical_path` = đường găng, `head_tail` = cận đầu–đuôi, `energetic` = cận năng lượng.
    Mỗi loại là cận dưới hợp lệ của makespan (phép kiểm độc lập tests/test_scheduling_bound.py); `best` là lớn nhất."""

    load: int
    load_discipline: str
    critical_path: int
    head_tail: int
    energetic: int

    @property
    def parts(self) -> tuple[tuple[str, int], ...]:
        """Từng cận kèm tên, theo thứ tự rẻ → đắt."""
        return (("cận tải", self.load), ("đường găng", self.critical_path), ("cận đầu–đuôi", self.head_tail), ("cận năng lượng", self.energetic))

    @property
    def best(self) -> int:
        return max(value for _, value in self.parts)

    @property
    def cheap(self) -> int:
        """Lớn nhất trong ba cận rẻ (tải, đường găng, đầu–đuôi): đủ để loại ngay một chân trời bằng phân tích."""
        return max(self.load, self.critical_path, self.head_tail)

    def source_of(self, value: int) -> str:
        """Tên cận rẻ nhất đã đạt tới `value` (rỗng nếu không cận nào đạt)."""
        return next((name for name, v in self.parts if v >= value), "")

    def first_exceeding(self, horizon: int) -> tuple[str, int]:
        """Cận rẻ nhất lớn hơn `horizon` (tên, giá trị); ném StopIteration nếu không cận nào lớn hơn."""
        return next((name, v) for name, v in self.parts if v > horizon)

    def describe(self) -> str:
        return (f"cận tải {self.load} ngày (bộ môn {self.load_discipline}) · đường găng {self.critical_path} · cận đầu–đuôi {self.head_tail} · "
                f"cận năng lượng {self.energetic} ⇒ tốt nhất {self.best} ({self.source_of(self.best)})")


@dataclass(frozen=True)
class Schedule:
    """Kết quả xếp lịch. `starts` rỗng khi không khả thi. `source` nói lịch đến từ đâu:
    "milp", "brkga" (tìm kiếm) hoặc "tham lam". `lower_bound` là cận dưới độc lập thô; `best_bound` là cận
    dưới tốt nhất đã chứng minh (độc lập kể cả cận đầu–đuôi, cận đối ngẫu của bộ giải, hoặc chính makespan
    khi tối ưu đã chứng minh). `solve_seconds` là tổng thời gian giải (tìm kiếm + MILP); `search_seconds`,
    `evaluations`, `seed` mô tả bước tìm kiếm BRKGA (0 khi không chạy). `solver_status`: mã của HiGHS,
    −1 = chân trời loại bằng phân tích, −2 = không dựng MILP vì quá lớn hoặc hết giờ. `bounds` tách từng loại cận dưới độc lập
    (cận tải, đường găng, đầu–đuôi, năng lượng); `proof` nói vì sao khai tối ưu: tên cận mà makespan chạm, "MILP đầy đủ" hoặc
    "cận đối ngẫu của bộ giải", rỗng khi chưa chứng minh."""

    status: SolveStatus
    starts: Mapping[str, int]
    makespan: int | None
    lower_bound: LowerBound
    best_bound: int
    source: str
    horizon: int
    bucket_days: int
    n_variables: int
    n_constraints: int
    solve_seconds: float
    solver_status: int
    notes: tuple[str, ...] = ()
    search_seconds: float = 0.0
    evaluations: int = 0
    seed: int = 0
    bounds: BoundBreakdown | None = None
    proof: str = ""

    @property
    def gap_days(self) -> int | None:
        """Khoảng cách makespan − cận dưới tốt nhất (0 khi tối ưu đã chứng minh)."""
        return None if self.makespan is None else self.makespan - self.best_bound


@dataclass(frozen=True)
class SearchResult:
    """Kết quả bước tìm kiếm BRKGA. `starts` luôn là lịch khả thi đã qua `verify_schedule`: lịch tìm được nếu
    ngắn hơn lịch tham lam, nếu không thì chính lịch tham lam. `stopped_by` nói vì sao dừng."""

    starts: Mapping[str, int]
    makespan: int
    greedy_makespan: int
    generations: int
    evaluations: int
    seconds: float
    stopped_by: str
    seed: int

    @property
    def improved(self) -> bool:
        return self.makespan < self.greedy_makespan


@dataclass(frozen=True)
class VerifyResult:
    ok: bool
    errors: tuple[str, ...]


# ---------------------------------------------------------------- đồ thị quan hệ
def topological_order(problem: Problem) -> tuple[str, ...]:
    """Thứ tự tô-pô (Kahn), ổn định theo thứ tự khai báo; ném ValueError nếu có vòng."""
    indeg = {t.id: 0 for t in problem.tasks}
    succ: dict[str, list[str]] = defaultdict(list)
    for before, after in problem.precedences:
        succ[before].append(after)
        indeg[after] += 1
    ready = [t.id for t in problem.tasks if indeg[t.id] == 0]
    out: list[str] = []
    while ready:
        node = ready.pop(0)
        out.append(node)
        for s in succ[node]:
            indeg[s] -= 1
            if indeg[s] == 0:
                ready.append(s)
    if len(out) != len(problem.tasks):
        stuck = sorted(i for i, d in indeg.items() if d > 0)
        raise ValueError(f"Quan hệ trước–sau có vòng, liên quan các gói: {stuck}")
    return tuple(out)


def earliest_starts(problem: Problem) -> dict[str, int]:
    """Ngày bắt đầu sớm nhất của mỗi gói chỉ theo quan hệ trước–sau (bỏ qua nhân lực)."""
    dur = {t.id: t.duration for t in problem.tasks}
    preds: dict[str, list[str]] = defaultdict(list)
    for before, after in problem.precedences:
        preds[after].append(before)
    es: dict[str, int] = {}
    for node in topological_order(problem):
        es[node] = max((es[p] + dur[p] for p in preds[node]), default=0)
    return es


def tail_lengths(problem: Problem) -> dict[str, int]:
    """Đuôi dài nhất từ lúc gói bắt đầu tới hết chuỗi sau nó (gồm chính nó)."""
    dur = {t.id: t.duration for t in problem.tasks}
    succ: dict[str, list[str]] = defaultdict(list)
    for before, after in problem.precedences:
        succ[before].append(after)
    tail: dict[str, int] = {}
    for node in reversed(topological_order(problem)):
        tail[node] = dur[node] + max((tail[s] for s in succ[node]), default=0)
    return tail


def lower_bound(problem: Problem) -> LowerBound:
    """Cận dưới = max(ceil(tổng ngày·người của bộ môn ÷ số người), đường găng)."""
    load: dict[str, int] = defaultdict(int)
    for t in problem.tasks:
        load[t.discipline] += t.duration * t.crew
    by_resource = {k: math.ceil(v / problem.capacities[k]) for k, v in load.items()}
    critical = max(tail_lengths(problem).values(), default=0)
    return LowerBound(max([critical, *by_resource.values()]), by_resource, critical)


def head_tail_bound(problem: Problem) -> int:
    """Cận dưới "đầu–đuôi" theo từng bộ môn, chặt hơn `lower_bound` khi nút thắt phải chờ gói trước và gánh gói sau.

    Với bộ môn D (c người) và tập con S bất kỳ các gói của D: mọi gói của S nằm trọn trong [min r, C − min q],
    trong đó r = ngày bắt đầu sớm nhất theo quan hệ, q = chuỗi dài nhất SAU gói (đuôi trừ chính nó); công của S
    (Σ thời lượng·người) không thể vượt c·(C − min q − min r) ⇒ C ≥ min r + min q + ceil(công(S) ÷ c).
    Duyệt S = {r ≥ ρ, q ≥ θ} cho mọi ngưỡng; hợp lệ với mọi lịch khả thi nên dùng được làm cận dưới."""
    es = earliest_starts(problem)
    tail = tail_lengths(problem)
    return _head_tail_value(problem, es, {t.id: tail[t.id] - t.duration for t in problem.tasks})


def _threshold_sweep(rows: Sequence[tuple[int, int, int]], capacity: int) -> int:
    """max trên mọi tập S = {a ≥ α, b ≥ β} của α + β + ceil(công(S) ÷ capacity); `rows` = (a, b, công). Là lõi chung của
    cận đầu–đuôi (a = đầu, b = đuôi) và của bước hiệu chỉnh đuôi/đầu (a = khoảng cách tới gói đang xét, b = đuôi/đầu của gói kia)."""
    best = 0
    for beta in sorted({b for _, b, _ in rows}):
        ordered = sorted(((a, w) for a, b, w in rows if b >= beta), reverse=True)  # a giảm dần
        work = 0
        for k, (a, w) in enumerate(ordered):
            work += w
            if k + 1 == len(ordered) or ordered[k + 1][0] != a:  # đủ mọi gói có a' ≥ a
                best = max(best, a + beta + math.ceil(work / capacity))
    return best


def _head_tail_value(problem: Problem, heads: Mapping[str, int], tails: Mapping[str, int]) -> int:
    """Cận đầu–đuôi cho đầu `heads` (ngày bắt đầu sớm nhất) và đuôi `tails` (thời gian tối thiểu SAU khi gói kết thúc) cho trước."""
    rows_by_discipline: dict[str, list[tuple[int, int, int]]] = defaultdict(list)
    for t in problem.tasks:
        rows_by_discipline[t.discipline].append((heads[t.id], tails[t.id], t.duration * t.crew))
    return max((_threshold_sweep(rows, problem.capacities[d]) for d, rows in rows_by_discipline.items()), default=0)


# ---------------------------------------------------------------- cận năng lượng và đầu/đuôi hiệu chỉnh
def _descendant_lags(start: str, later: Sequence[str], preds: Mapping[str, Sequence[str]], dur: Mapping[str, int]) -> dict[str, int]:
    """Từ lúc gói `start` KẾT THÚC tới lúc mỗi hậu duệ BẮT ĐẦU: đường dài nhất qua các gói trung gian (≥ 0).
    `later` = các gói đứng sau `start` theo thứ tự tô-pô."""
    reach = {start: 0}  # reach[x] = từ lúc `start` kết thúc tới lúc x kết thúc
    lags: dict[str, int] = {}
    for node in later:
        ends = [reach[p] + dur[node] for p in preds[node] if p in reach]
        if ends:
            reach[node] = max(ends)
            lags[node] = reach[node] - dur[node]
    return lags


def extended_tails(problem: Problem) -> dict[str, int]:
    """Đuôi hiệu chỉnh: thời gian tối thiểu từ lúc gói KẾT THÚC tới hết dự án, tính cả việc các hậu duệ CÙNG BỘ MÔN phải chia nhau số người.

    Với gói j và tập S bất kỳ hậu duệ của j cùng bộ môn D (c người): mỗi i ∈ S bắt đầu ≥ (j kết thúc) + lag(j, i) và kết thúc ≤ C − q_i
    (q_i = đuôi đã hiệu chỉnh của i), nên công(S) ≤ c·(C − min q − (j kết thúc) − min lag) ⇒ C − (j kết thúc) ≥ min lag + min q +
    ceil(công(S) ÷ c). Lấy lớn nhất với đuôi theo quan hệ trực tiếp (max(thời lượng + đuôi) của gói liền sau). Hậu duệ tính trước nên
    dùng được đuôi đã hiệu chỉnh của chúng. Bộ môn có quá `_ENERGY_ITEM_LIMIT` hậu duệ bị bỏ qua (cận yếu hơn, vẫn đúng)."""
    order = topological_order(problem)
    position = {tid: k for k, tid in enumerate(order)}
    tasks = {t.id: t for t in problem.tasks}
    dur = {tid: t.duration for tid, t in tasks.items()}
    preds: dict[str, list[str]] = defaultdict(list)
    succs: dict[str, list[str]] = defaultdict(list)
    for before, after in problem.precedences:
        preds[after].append(before)
        succs[before].append(after)
    after_end: dict[str, int] = {}
    for tid in reversed(order):
        value = max((dur[s] + after_end[s] for s in succs[tid]), default=0)
        grouped: dict[str, list[tuple[int, int, int]]] = defaultdict(list)
        for other, lag in _descendant_lags(tid, order[position[tid] + 1:], preds, dur).items():
            grouped[tasks[other].discipline].append((lag, after_end[other], tasks[other].duration * tasks[other].crew))
        for discipline, rows in grouped.items():
            if len(rows) <= _ENERGY_ITEM_LIMIT:
                value = max(value, _threshold_sweep(rows, problem.capacities[discipline]))
        after_end[tid] = value
    return after_end


def extended_heads(problem: Problem) -> dict[str, int]:
    """Đầu hiệu chỉnh: ngày bắt đầu sớm nhất của gói tính cả việc các tổ tiên CÙNG BỘ MÔN phải chia nhau số người. Đối xứng của
    `extended_tails`: đảo chiều quan hệ rồi dùng lại (thời gian "sau khi kết thúc" của bài đảo = thời gian "trước khi bắt đầu" của bài gốc)."""
    mirrored = Problem(problem.tasks, problem.capacities, tuple((after, before) for before, after in problem.precedences))
    return extended_tails(mirrored)


def _energy_fits(release: np.ndarray, deadline: np.ndarray, duration: np.ndarray, crew: np.ndarray, capacity: int) -> bool:
    """Lập luận năng lượng một bộ môn: mọi khoảng [a, b], phần BẮT BUỘC của các gói rơi vào [a, b] (dù đặt sớm nhất hay muộn nhất trong
    cửa sổ [release, deadline]) nhân số người không được vượt capacity·(b − a). Sai ⇒ không có lịch nào với các hạn `deadline`."""
    if np.any(deadline - release < duration):
        return False
    latest = deadline - duration
    starts = np.unique(np.concatenate((release, latest, release + duration)))
    ends = np.unique(np.concatenate((deadline, release + duration, latest)))
    for a in starts:
        bs = ends[ends > a]
        if bs.size == 0:
            continue
        overlap = np.minimum(np.minimum(duration, release + duration - a)[None, :], np.minimum(bs[:, None] - a, bs[:, None] - latest[None, :]))
        energy = (np.maximum(overlap, 0) * crew[None, :]).sum(axis=1)
        if np.any(energy > capacity * (bs - a)):
            return False
    return True


def energetic_bound(problem: Problem, start_at: int = 0) -> int:
    """Cận dưới "năng lượng": makespan C nhỏ nhất (≥ `start_at`, một cận dưới đã biết là đúng) mà lập luận năng lượng của từng bộ môn
    (`_energy_fits`) với đầu/đuôi hiệu chỉnh (`extended_heads`, `extended_tails`) chưa bác bỏ. Không tăng C thì bác bỏ đơn điệu
    (cửa sổ chỉ nới ra), nên tìm bằng nhảy gấp đôi rồi chia đôi. Chặt hơn hoặc bằng cận đầu–đuôi vì khoảng [min r, C − min q] của mọi
    tập S nằm trong các khoảng được thử."""
    heads, tails = extended_heads(problem), extended_tails(problem)
    groups: dict[str, list[Task]] = defaultdict(list)
    for t in problem.tasks:
        groups[t.discipline].append(t)
    arrays = [(np.array([heads[t.id] for t in ts], dtype=np.int64), np.array([tails[t.id] for t in ts], dtype=np.int64),
               np.array([t.duration for t in ts], dtype=np.int64), np.array([t.crew for t in ts], dtype=np.int64), problem.capacities[d])
              for d, ts in groups.items() if len(ts) <= _ENERGY_DISCIPLINE_LIMIT]  # bộ môn quá lớn bị bỏ qua: cận yếu hơn, vẫn đúng

    def fits(c: int) -> bool:
        return all(_energy_fits(r, c - q, d, w, cap) for r, q, d, w, cap in arrays)

    ceiling = sum(t.duration for t in problem.tasks)  # lịch tuần tự từng gói một luôn khả thi ⇒ mọi lập luận hợp lệ phải chấp nhận C = ceiling
    low = start_at
    if low >= ceiling or fits(low):
        return low
    step = 1
    while low + step < ceiling and not fits(low + step):
        low += step  # fits(low) sai: makespan ≥ low + 1 (đã biết fits(low) sai từ vòng trước hoặc từ đầu)
        step *= 2
    high = min(low + step, ceiling)  # fits(low) sai; fits(high) đúng (ceiling thì kiểm ngay dưới đây)
    if high == ceiling and not fits(ceiling):
        raise RuntimeError("Cận năng lượng bác cả lịch tuần tự từng gói một: lỗi lập trình, không dùng được cận này")
    while high - low > 1:
        mid = (low + high) // 2
        low, high = (low, mid) if fits(mid) else (mid, high)
    return high


def independent_bounds(problem: Problem) -> BoundBreakdown:
    """Bốn cận dưới độc lập, tính tách riêng (xem `BoundBreakdown`); cận năng lượng bắt đầu dò từ max của ba cận rẻ hơn."""
    lb = lower_bound(problem)
    load_discipline, load = max(lb.by_resource.items(), key=lambda kv: kv[1], default=("", 0))
    head_tail = head_tail_bound(problem)
    return BoundBreakdown(load, load_discipline, lb.critical_path, head_tail, energetic_bound(problem, max(lb.value, head_tail)))


# ---------------------------------------------------------------- lịch tham lam (cận trên)
def _serial_sgs(problem: Problem, priority: Mapping[str, tuple[float, ...]]) -> dict[str, int]:
    """Xếp tuần tự: trong các gói đã đủ điều kiện trước–sau, lấy gói có ưu tiên cao nhất,
    đặt vào ngày sớm nhất mà bộ môn còn đủ người suốt thời lượng. Luôn khả thi."""
    tasks = {t.id: t for t in problem.tasks}
    preds: dict[str, list[str]] = defaultdict(list)
    for before, after in problem.precedences:
        preds[after].append(before)
    usage: dict[str, dict[int, int]] = defaultdict(lambda: defaultdict(int))
    starts: dict[str, int] = {}
    remaining = [t.id for t in problem.tasks]
    while remaining:
        ready = [j for j in remaining if all(p in starts for p in preds[j])]
        chosen = max(ready, key=lambda j: (*priority[j], -remaining.index(j)))
        task = tasks[chosen]
        cap = problem.capacities[task.discipline]
        used = usage[task.discipline]
        t = max((starts[p] + tasks[p].duration for p in preds[chosen]), default=0)
        while any(used[d] + task.crew > cap for d in range(t, t + task.duration)):
            t += 1
        for d in range(t, t + task.duration):
            used[d] += task.crew
        starts[chosen] = t
        remaining.remove(chosen)
    return starts


def _priority_rules(problem: Problem) -> tuple[dict[str, tuple[float, ...]], ...]:
    """Ba luật ưu tiên của lịch tham lam: đuôi dài nhất (đường găng), tải bộ môn nặng nhất (nút thắt nhân lực),
    thời lượng dài nhất. Ưu tiên cao hơn = số lớn hơn, so sánh theo thứ tự các phần tử."""
    tail = tail_lengths(problem)
    load = lower_bound(problem).by_resource
    return (
        {t.id: (tail[t.id], t.duration) for t in problem.tasks},
        {t.id: (load[t.discipline], tail[t.id], t.duration) for t in problem.tasks},
        {t.id: (t.duration, tail[t.id]) for t in problem.tasks},
    )


def greedy_schedule(problem: Problem) -> dict[str, int]:
    """Lịch tham lam tốt nhất trong ba luật ưu tiên: đuôi dài nhất (đường găng), tải bộ môn
    nặng nhất (nút thắt nhân lực), thời lượng dài nhất. Kết quả là cận trên khả thi."""
    candidates = [_serial_sgs(problem, rule) for rule in _priority_rules(problem)]
    return min(candidates, key=lambda s: makespan_of(problem, s))


def makespan_of(problem: Problem, starts: Mapping[str, int]) -> int:
    return max(starts[t.id] + t.duration for t in problem.tasks)


def intervals_of(problem: Problem, starts: Mapping[str, int]) -> dict[str, Interval]:
    """Đổi ngày bắt đầu thành (bắt đầu, kết thúc không gồm) theo thời lượng của bài."""
    return {t.id: (starts[t.id], starts[t.id] + t.duration) for t in problem.tasks if t.id in starts}


# ---------------------------------------------------------------- tìm kiếm BRKGA (cận trên tốt cho bài lớn)
@dataclass(frozen=True)
class _Net:
    """Bài toán đánh chỉ số nguyên để SGS chạy nhanh (≈ 0,3 ms mỗi lịch với 163 gói)."""

    ids: tuple[str, ...]
    duration: tuple[int, ...]
    crew: tuple[int, ...]
    discipline: tuple[int, ...]  # chỉ số bộ môn của từng gói
    capacity: tuple[int, ...]  # số người theo chỉ số bộ môn
    preds: tuple[tuple[int, ...], ...]
    succs: tuple[tuple[int, ...], ...]
    length: int  # độ dài hồ sơ nhân lực: Σ thời lượng + 2 ≥ mọi makespan do SGS dựng

    @property
    def size(self) -> int:
        return len(self.ids)


def _build_net(problem: Problem) -> _Net:
    ids = tuple(t.id for t in problem.tasks)
    index = {tid: k for k, tid in enumerate(ids)}
    disciplines = sorted({t.discipline for t in problem.tasks})
    d_index = {d: k for k, d in enumerate(disciplines)}
    preds: list[list[int]] = [[] for _ in ids]
    succs: list[list[int]] = [[] for _ in ids]
    for before, after in problem.precedences:
        preds[index[after]].append(index[before])
        succs[index[before]].append(index[after])
    duration = tuple(t.duration for t in problem.tasks)
    return _Net(ids, duration, tuple(t.crew for t in problem.tasks), tuple(d_index[t.discipline] for t in problem.tasks),
                tuple(problem.capacities[d] for d in disciplines), tuple(tuple(p) for p in preds), tuple(tuple(s) for s in succs),
                sum(duration) + 2)


def _fit_forward(row: list[int], limit: int, crew: int, duration: int, ready: int) -> int:
    """Đặt gói vào ngày sớm nhất ≥ `ready` mà mọi ngày còn chỗ (hồ sơ ≤ limit); ghi nhận chỗ chiếm, trả ngày bắt đầu.
    Gặp ngày kín thì nhảy qua ngày kín CUỐI CÙNG của cửa sổ."""
    t = ready
    while True:
        k = t + duration - 1
        while k >= t and row[k] <= limit:
            k -= 1
        if k < t:
            break
        t = k + 1
    for k in range(t, t + duration):
        row[k] += crew
    return t


def _fit_backward(row: list[int], limit: int, crew: int, duration: int, end: int) -> int:
    """Đối xứng của `_fit_forward`: đặt gói vào ngày KẾT THÚC muộn nhất ≤ `end`; trả ngày bắt đầu."""
    e = end
    while True:
        k = e - duration
        while k < e and row[k] <= limit:
            k += 1
        if k >= e:
            break
        e = k
    if e < duration:  # lý thuyết: dồn phải không bao giờ đẩy gói trước ngày 0; nếu xảy ra là lỗi, không để chỉ số âm lặng lẽ cuộn vòng
        raise RuntimeError("Dồn lịch về bên phải đẩy gói trước ngày 0")
    for k in range(e - duration, e):
        row[k] += crew
    return e - duration


def _decode(net: _Net, keys: Sequence[float]) -> list[int]:
    """Giải mã khoá ưu tiên thành lịch: trong các gói đủ điều kiện trước–sau lấy gói có khoá NHỎ nhất,
    đặt vào ngày sớm nhất đủ người (SGS tuần tự). Luôn khả thi."""
    indeg = [len(p) for p in net.preds]
    heap = [(keys[j], j) for j in range(net.size) if indeg[j] == 0]
    heapq.heapify(heap)
    usage = [[0] * net.length for _ in net.capacity]
    starts = [0] * net.size
    while heap:
        _, j = heapq.heappop(heap)
        ready = max((starts[p] + net.duration[p] for p in net.preds[j]), default=0)
        d = net.discipline[j]
        starts[j] = _fit_forward(usage[d], net.capacity[d] - net.crew[j], net.crew[j], net.duration[j], ready)
        for s in net.succs[j]:
            indeg[s] -= 1
            if indeg[s] == 0:
                heapq.heappush(heap, (keys[s], s))
    return starts


def _span(net: _Net, starts: Sequence[int]) -> int:
    return max(starts[j] + net.duration[j] for j in range(net.size))


def _justify(net: _Net, starts: Sequence[int]) -> list[int]:
    """Một vòng dồn lịch hai chiều: dồn phải (gói kết thúc muộn xếp trước, đặt muộn nhất) rồi dồn trái
    (theo ngày bắt đầu của lịch đã dồn phải, đặt sớm nhất). Không bao giờ làm makespan dài hơn."""
    n = net.size
    end = [starts[j] + net.duration[j] for j in range(n)]
    horizon = max(end)
    usage = [[0] * (horizon + 1) for _ in net.capacity]
    late_start = [0] * n
    for j in sorted(range(n), key=lambda i: (-end[i], -i)):
        limit_end = min((late_start[s] for s in net.succs[j]), default=horizon)
        d = net.discipline[j]
        late_start[j] = _fit_backward(usage[d], net.capacity[d] - net.crew[j], net.crew[j], net.duration[j], limit_end)
    usage = [[0] * net.length for _ in net.capacity]
    out = [0] * n
    for j in sorted(range(n), key=lambda i: (late_start[i], i)):
        ready = max((out[p] + net.duration[p] for p in net.preds[j]), default=0)
        d = net.discipline[j]
        out[j] = _fit_forward(usage[d], net.capacity[d] - net.crew[j], net.crew[j], net.duration[j], ready)
    return out


def _compact(net: _Net, starts: list[int], rounds: int = 3) -> list[int]:
    """Lặp dồn lịch hai chiều tới khi makespan không giảm nữa (tối đa `rounds` vòng)."""
    best, best_span = starts, _span(net, starts)
    for _ in range(rounds):
        candidate = _justify(net, best)
        span = _span(net, candidate)
        if span < best_span:
            best, best_span = candidate, span
            continue
        if span == best_span:
            best = candidate
        break
    return best


def _rule_keys(net: _Net, rule: Mapping[str, tuple[float, ...]]) -> list[float]:
    """Khoá ưu tiên (nhỏ = trước) tái tạo đúng thứ tự chọn của một luật tham lam: ưu tiên giảm dần, hoà thì theo khai báo."""
    order = sorted(range(net.size), key=lambda j: (*(-v for v in rule[net.ids[j]]), j))
    keys = [0.0] * net.size
    for rank, j in enumerate(order):
        keys[j] = rank / net.size
    return keys


@dataclass(frozen=True)
class _Outcome:
    starts: list[int]
    makespan: int
    generations: int
    evaluations: int
    stopped_by: str


class _Population:
    """Quần thể BRKGA: khoá ưu tiên, lịch đã giải mã và thích nghi (makespan, Σ ngày kết thúc) của từng cá thể."""

    def __init__(self) -> None:
        self.keys: list[list[float]] = []
        self.solutions: list[list[int]] = []
        self.fits: list[tuple[int, int]] = []

    def __len__(self) -> int:
        return len(self.keys)

    def add(self, keys: list[float], starts: list[int], fit: tuple[int, int]) -> None:
        self.keys.append(keys)
        self.solutions.append(starts)
        self.fits.append(fit)

    def best_index(self) -> int:
        return min(range(len(self)), key=lambda i: self.fits[i])


def _evaluate(net: _Net, keys: Sequence[float]) -> tuple[list[int], tuple[int, int]]:
    """Khoá → lịch (SGS + dồn lịch hai chiều) và thích nghi (makespan, Σ ngày kết thúc); nhỏ hơn là tốt hơn."""
    starts = _compact(net, _decode(net, keys))
    return starts, (_span(net, starts), sum(starts[j] + net.duration[j] for j in range(net.size)))


def _initial_population(net: _Net, rule_keys: Sequence[Sequence[float]], rng: random.Random, deadline: float) -> _Population:
    """Ba cá thể đầu = đúng khoá của ba luật tham lam (nên không kém tham lam); nửa đầu còn lại = khoá luật + nhiễu; phần còn lại ngẫu nhiên.
    Hết giờ ngay khi dựng thì giữ phần đã đánh giá (luôn ≥ ba luật tham lam)."""
    population = _Population()
    for k in range(_POPULATION):
        if k < len(rule_keys):
            keys = list(rule_keys[k])
        elif k < _POPULATION // 2:
            base = rule_keys[k % len(rule_keys)]
            amp = _SEED_NOISE[(k // len(rule_keys)) % len(_SEED_NOISE)]
            keys = [min(1.0, max(0.0, b + (2.0 * rng.random() - 1.0) * amp)) for b in base]
        else:
            keys = [rng.random() for _ in range(net.size)]
        if k >= len(rule_keys) and time.perf_counter() >= deadline:
            break
        starts, fit = _evaluate(net, keys)
        population.add(keys, starts, fit)
    return population


def _next_generation(net: _Net, current: _Population, rng: random.Random) -> _Population:
    """Giữ nguyên nhóm ưu tú; thêm đột biến (khoá ngẫu nhiên hoàn toàn); phần còn lại là con lai: mỗi gen lấy từ cha ưu tú với xác suất _INHERIT_ELITE."""
    order = sorted(range(len(current)), key=lambda i: current.fits[i])
    elites = [current.keys[i] for i in order[:_ELITE]]
    others = [current.keys[i] for i in order[_ELITE:]]
    nxt = _Population()
    for i in order[:_ELITE]:
        nxt.add(current.keys[i], current.solutions[i], current.fits[i])
    for _ in range(_MUTANTS):
        keys = [rng.random() for _ in range(net.size)]
        nxt.add(keys, *_evaluate(net, keys))
    while len(nxt) < _POPULATION:
        elite = elites[int(rng.random() * len(elites))]
        other = others[int(rng.random() * len(others))]
        keys = [elite[j] if rng.random() < _INHERIT_ELITE else other[j] for j in range(net.size)]
        nxt.add(keys, *_evaluate(net, keys))
    return nxt


def _brkga(net: _Net, rule_keys: Sequence[Sequence[float]], seed: int, deadline: float, stall_generations: int,
           max_generations: int | None, target: int) -> _Outcome:
    """BRKGA: quần thể khoá ưu tiên; mỗi cá thể = SGS giải mã + dồn lịch hai chiều; thích nghi (makespan, Σ ngày kết thúc).
    Quần thể đầu chứa đúng khoá của ba luật tham lam nên không bao giờ kém lịch tham lam. Chỉ dùng `random()` để tất định."""
    rng = random.Random(seed)
    population = _initial_population(net, rule_keys, rng, deadline)
    evaluations = len(population)
    best_k = population.best_index()
    best_fit, best_starts = population.fits[best_k], population.solutions[best_k]
    generations = 0
    stall = 0
    while True:
        if best_fit[0] <= target:
            stopped = "đạt cận dưới"
        elif stall >= stall_generations:
            stopped = f"đứng yên {stall} thế hệ"
        elif max_generations is not None and generations >= max_generations:
            stopped = f"đủ {generations} thế hệ"
        elif len(population) < _POPULATION or time.perf_counter() >= deadline:
            stopped = "hết giờ"
        else:
            stopped = ""
        if stopped:
            break
        generations += 1
        population = _next_generation(net, population, rng)
        evaluations += _POPULATION - _ELITE  # chỉ cá thể mới (đột biến + lai) phải đánh giá, ưu tú giữ nguyên
        best_k = population.best_index()
        if population.fits[best_k] < best_fit:
            best_fit, best_starts = population.fits[best_k], population.solutions[best_k]
            stall = 0
        else:
            stall += 1
    return _Outcome(best_starts, best_fit[0], generations, evaluations, stopped)


def _search(problem: Problem, greedy: Mapping[str, int], time_limit: float, seed: int, stall_generations: int,
            max_generations: int | None, target: int) -> SearchResult:
    t0 = time.perf_counter()
    greedy_mk = makespan_of(problem, greedy)
    net = _build_net(problem)
    rule_keys = [_rule_keys(net, rule) for rule in _priority_rules(problem)]
    outcome = _brkga(net, rule_keys, seed, t0 + max(0.0, time_limit), stall_generations, max_generations, target)
    seconds = time.perf_counter() - t0
    if outcome.makespan >= greedy_mk:
        return SearchResult(dict(greedy), greedy_mk, greedy_mk, outcome.generations, outcome.evaluations, seconds, outcome.stopped_by, seed)
    starts = {net.ids[j]: outcome.starts[j] for j in range(net.size)}
    check = verify_schedule(problem, intervals_of(problem, starts))
    if not check.ok:  # lỗi lập trình, không phải kết quả hợp lệ: báo to thay vì trả lịch sai
        raise RuntimeError(f"Lịch BRKGA trượt kiểm độc lập: {list(check.errors[:3])}")
    return SearchResult(starts, outcome.makespan, greedy_mk, outcome.generations, outcome.evaluations, seconds, outcome.stopped_by, seed)


def search_schedule(problem: Problem, time_limit: float = 10.0, seed: int = 0, stall_generations: int = DEFAULT_STALL_GENERATIONS,
                    max_generations: int | None = None, target: int | None = None) -> SearchResult:
    """Tìm lịch tốt hơn tham lam bằng BRKGA. Lịch trả về khả thi (đã qua `verify_schedule`) và không bao giờ dài hơn lịch tham lam.
    Dừng khi: đạt `target` (mặc định cận dưới độc lập tốt nhất, `independent_bounds`), lịch tốt nhất đứng yên `stall_generations` thế hệ,
    đủ `max_generations`, hoặc hết `time_limit` giây. Tất định theo `seed` khi dừng bằng ba lý do đầu; dừng vì hết giờ
    thì phụ thuộc tốc độ máy (chỉ cắt dãy thế hệ, không đổi thứ tự thế hệ)."""
    if stall_generations < 1:
        raise ValueError("stall_generations phải ≥ 1")
    floor = independent_bounds(problem).best if target is None else target
    return _search(problem, greedy_schedule(problem), time_limit, seed, stall_generations, max_generations, floor)


# ---------------------------------------------------------------- mô hình MILP
def start_windows(problem: Problem, horizon: int, step: int = 1) -> dict[str, range] | None:
    """Cửa sổ ngày bắt đầu hợp lệ của từng gói; `step` > 1 chỉ giữ các ngày chia hết cho step
    (lưới thưa). None nếu không gói nào có chỗ (với step = 1: chân trời ngắn hơn đường găng)."""
    es = earliest_starts(problem)
    tail = tail_lengths(problem)
    windows: dict[str, range] = {}
    for t in problem.tasks:
        first = math.ceil(es[t.id] / step) * step
        latest = horizon - tail[t.id]
        if latest < first:
            return None
        windows[t.id] = range(first, latest + 1, step)
    return windows


def estimate_variables(problem: Problem, horizon: int, step: int = 1) -> int:
    """Số biến nhị phân với chân trời và bước lưới đã cho (0 nếu không có cửa sổ hợp lệ)."""
    windows = start_windows(problem, horizon, step)
    return 0 if windows is None else sum(len(w) for w in windows.values())


class _Rows:
    """Gom hệ số ma trận thưa theo hàng: mỗi hàng là lo ≤ Σ hệ số·biến ≤ hi."""

    def __init__(self) -> None:
        self.rows: list[int] = []
        self.cols: list[int] = []
        self.vals: list[float] = []
        self.lo: list[float] = []
        self.hi: list[float] = []

    @property
    def count(self) -> int:
        return len(self.lo)

    def add(self, entries: Iterable[tuple[int, float]], lo: float, hi: float) -> None:
        r = self.count
        for col, val in entries:
            self.rows.append(r)
            self.cols.append(col)
            self.vals.append(val)
        self.lo.append(lo)
        self.hi.append(hi)

    def matrix(self, n_cols: int) -> sparse.csr_matrix:
        return sparse.csr_matrix((self.vals, (self.rows, self.cols)), shape=(self.count, n_cols))


@dataclass(frozen=True)
class _Model:
    c: np.ndarray
    constraints: LinearConstraint
    integrality: np.ndarray
    bounds: Bounds
    columns: tuple[tuple[str, int], ...]  # (mã gói, ngày bắt đầu) theo chỉ số cột
    weight: int
    start_sum_max: int
    n_rows: int


def _resource_rows(problem: Problem, windows: Mapping[str, range], col_of: Mapping[tuple[str, int], int], horizon: int, rows: _Rows) -> None:
    """Mỗi (bộ môn, ngày): Σ crew·x của các gói đang chạy ≤ số người. Bỏ hàng không thể vi phạm."""
    per_day: dict[str, dict[int, list[tuple[int, float]]]] = defaultdict(lambda: defaultdict(list))
    for t in problem.tasks:
        for tau in windows[t.id]:
            col = col_of[(t.id, tau)]
            for day in range(tau, min(tau + t.duration, horizon)):
                per_day[t.discipline][day].append((col, float(t.crew)))
    for disc, days in per_day.items():
        cap = problem.capacities[disc]
        for day in sorted(days):
            entries = days[day]
            if sum(crew for _, crew in entries) > cap:
                rows.add(entries, -np.inf, float(cap))


def _build_model(problem: Problem, windows: Mapping[str, range], horizon: int, lb: int) -> _Model:
    dur = {t.id: t.duration for t in problem.tasks}
    columns = tuple((tid, t) for tid in windows for t in windows[tid])
    col_of = {key: k for k, key in enumerate(columns)}
    n_x = len(columns)
    c_idx = n_x  # cột cuối: biến makespan (liên tục)
    rows = _Rows()
    for tid, w in windows.items():  # mỗi gói bắt đầu đúng một lần
        rows.add(((col_of[(tid, t)], 1.0) for t in w), 1.0, 1.0)
    for tid, w in windows.items():  # kết thúc gói ≤ makespan
        rows.add([*((col_of[(tid, t)], float(t + dur[tid])) for t in w), (c_idx, -1.0)], -np.inf, 0.0)
    for before, after in problem.precedences:  # kết thúc gói trước ≤ bắt đầu gói sau
        entries = [(col_of[(before, t)], float(t + dur[before])) for t in windows[before]]
        entries += [(col_of[(after, t)], -float(t)) for t in windows[after]]
        rows.add(entries, -np.inf, 0.0)
    _resource_rows(problem, windows, col_of, horizon, rows)
    weight = len(problem.tasks) * horizon + 1
    c = np.array([float(t) for _, t in columns] + [float(weight)])
    integrality = np.array([1] * n_x + [0])
    bounds = Bounds(np.array([0.0] * n_x + [float(lb)]), np.array([1.0] * n_x + [float(horizon)]))
    constraints = LinearConstraint(rows.matrix(n_x + 1), np.array(rows.lo), np.array(rows.hi))
    start_sum_max = sum(w[-1] for w in windows.values())
    return _Model(c, constraints, integrality, bounds, columns, weight, start_sum_max, rows.count)


def _starts_from_solution(x: np.ndarray, columns: tuple[tuple[str, int], ...]) -> dict[str, int]:
    return {tid: t for k, (tid, t) in enumerate(columns) if x[k] > 0.5}


def _bound_from_solver(res: object, model: _Model) -> int | None:
    """Cận dưới makespan suy từ cận đối ngẫu: obj* = W·C* + S* với S* ≤ S_max ⇒ C* ≥ (dual − S_max)/W."""
    dual = getattr(res, "mip_dual_bound", None)
    if dual is None or not np.isfinite(dual):
        return None
    return math.ceil((dual - model.start_sum_max) / model.weight - 1e-9)


@dataclass(frozen=True)
class _Incumbent:
    """Lịch khả thi tốt nhất đang giữ và nguồn của nó ("tham lam" hoặc "brkga")."""

    starts: Mapping[str, int]
    makespan: int
    source: str


@dataclass(frozen=True)
class _Context:
    """Những gì mọi nhánh kết quả của `solve_schedule` cùng cần."""

    lb: LowerBound
    breakdown: BoundBreakdown  # từng loại cận dưới độc lập, tính trước khi giải
    floor: int  # cận dưới độc lập tốt nhất trước khi giải = breakdown.best
    incumbent: _Incumbent
    horizon: int
    bucket: int
    seed: int
    started: float
    search_seconds: float
    evaluations: int
    tail_notes: tuple[str, ...]  # ghi chú về cận và tìm kiếm, xếp sau mọi ghi chú khác

    def result(self, status: SolveStatus, starts: Mapping[str, int], makespan: int, best_bound: int, source: str, n_vars: int, n_rows: int,
               code: int, notes: Sequence[str], proof: str = "") -> Schedule:
        return Schedule(status, dict(starts), makespan, self.lb, best_bound, source, self.horizon, self.bucket, n_vars, n_rows,
                        time.perf_counter() - self.started, code, (*notes, *self.tail_notes), self.search_seconds, self.evaluations, self.seed,
                        self.breakdown, proof)

    def from_incumbent(self, status: SolveStatus, n_vars: int, n_rows: int, code: int, notes: Sequence[str]) -> Schedule:
        """Trả lịch đang giữ (luôn khả thi); tối ưu nếu đã chạm một cận dưới độc lập (ghi tên cận vào `proof`), ngược lại giữ `status`."""
        inc = self.incumbent
        proof = ""
        if inc.makespan <= self.floor:
            status, proof = SolveStatus.OPTIMAL, self.breakdown.source_of(inc.makespan)
            notes = (*notes, f"Tối ưu: makespan {inc.makespan} ngày chạm {proof} (cận đã qua phép kiểm độc lập tests/test_scheduling_bound.py).")
        best = inc.makespan if status is SolveStatus.OPTIMAL else self.floor
        return self.result(status, inc.starts, inc.makespan, best, inc.source, n_vars, n_rows, code, notes, proof)


def _infeasible(lb: LowerBound, horizon: int, bucket: int, n_vars: int, n_rows: int, seconds: float, code: int, note: str,
                bounds: BoundBreakdown | None = None) -> Schedule:
    return Schedule(SolveStatus.INFEASIBLE, {}, None, lb, lb.value, "không có", horizon, bucket, n_vars, n_rows, seconds, code, (note,), bounds=bounds)


def _run_milp(model: _Model, time_limit: float, mip_rel_gap: float) -> object:
    """Chạy HiGHS. Báo "không khả thi" thì chạy lại KHÔNG presolve để xác nhận: đo 22/12 (scipy 1.16.2) presolve của HiGHS từng báo sai
    "không khả thi" trên mô hình cùng dạng khi lịch hợp lệ có thật (tests/test_scheduling_bound.py, hạt giống 264, chân trời 14)."""
    started = time.perf_counter()
    options = {"disp": False, "time_limit": float(time_limit), "mip_rel_gap": mip_rel_gap}
    res = milp(model.c, constraints=model.constraints, integrality=model.integrality, bounds=model.bounds, options=options)
    left = time_limit - (time.perf_counter() - started)
    if res.status == 2 and left > 0:
        res = milp(model.c, constraints=model.constraints, integrality=model.integrality, bounds=model.bounds,
                   options={**options, "time_limit": float(left), "presolve": False})
    return res


def solve_schedule(problem: Problem, time_limit: float = 60.0, horizon: int | None = None, bucket_days: int = 1,
                   mip_rel_gap: float = 1e-6, seed: int = 0, exact_variable_limit: int = EXACT_VARIABLE_LIMIT,
                   search_fraction: float = SEARCH_TIME_FRACTION, stall_generations: int = DEFAULT_STALL_GENERATIONS) -> Schedule:
    """Giải bài xếp lịch. Chân trời: `horizon` → `problem.horizon` → makespan lịch tốt nhất đã tìm được (tham lam rồi BRKGA).
    `time_limit` là tổng giây cho cả tìm kiếm (tối đa `search_fraction` của nó) lẫn MILP; tìm kiếm có thể dừng sớm.
    MILP đầy đủ chỉ chạy khi số biến theo ngày ≤ `exact_variable_limit`, hoặc khi người gọi đòi rõ (chân trời ngắn hơn lịch
    đã tìm được, hoặc `bucket_days` > 1); ngược lại trả lịch tìm kiếm kèm cận dưới, KHÔNG gọi là tối ưu khi chưa chứng minh.
    `bucket_days` > 1: lưới thưa — gói chỉ được bắt đầu ở ngày chia hết cho bucket_days (thời lượng
    giữ nguyên theo ngày) để giảm số biến chừng ấy lần; chân trời nới thêm bucket_days ngày cho vừa lưới.
    Lịch trả về luôn khả thi theo ngày và không bao giờ kém lịch tham lam; "không khả thi" hay
    "tối ưu" trên lưới thưa KHÔNG suy ra cho lưới ngày — khi đó trả lịch đang giữ kèm ghi chú.
    Tất định theo (đầu vào, `seed`) khi tìm kiếm dừng vì đạt cận / đứng yên, và MILP kết thúc trước giới hạn thời gian."""
    if bucket_days < 1:
        raise ValueError("bucket_days phải ≥ 1")
    started = time.perf_counter()
    lb = lower_bound(problem)
    bounds = independent_bounds(problem)
    floor = bounds.best
    explicit = horizon if horizon is not None else problem.horizon
    if explicit is not None:
        if start_windows(problem, explicit) is None:
            return _infeasible(lb, explicit, bucket_days, 0, 0, 0.0, -1, f"Chân trời {explicit} ngày ngắn hơn đường găng {lb.critical_path} ngày.", bounds)
        if bounds.cheap > explicit:  # chỉ cận năng lượng mới vượt chân trời thì để MILP xác nhận (mã 2) thay vì kết luận ngay
            name, value = bounds.first_exceeding(explicit)
            return _infeasible(lb, explicit, bucket_days, 0, 0, 0.0, -1,
                               f"Chân trời {explicit} ngày ngắn hơn cận dưới {value} ngày ({name}, độc lập với bộ giải).", bounds)
    greedy = greedy_schedule(problem)
    incumbent = _Incumbent(dict(greedy), makespan_of(problem, greedy), "tham lam")
    tail_notes: list[str] = [f"Cận dưới độc lập, tách theo loại: {bounds.describe()}."]
    search_seconds, evaluations = 0.0, 0
    if incumbent.makespan > floor:
        found = _search(problem, greedy, max(0.0, search_fraction * time_limit), seed, stall_generations, None, floor)
        search_seconds, evaluations = found.seconds, found.evaluations
        if found.improved:
            incumbent = _Incumbent(found.starts, found.makespan, "brkga")
        tail_notes.append(f"Tìm kiếm BRKGA (hạt giống {seed}): {found.generations} thế hệ, {found.evaluations} lần đánh giá, {found.seconds:.1f} s, "
                          f"dừng vì {found.stopped_by}; lịch tham lam {found.greedy_makespan} → {found.makespan} ngày.")
    t_horizon = explicit if explicit is not None else incumbent.makespan
    grid_horizon = t_horizon if bucket_days == 1 else t_horizon + bucket_days
    ctx = _Context(lb, bounds, floor, incumbent, grid_horizon, bucket_days, seed, started, search_seconds, evaluations, tuple(tail_notes))
    sparse_note = f"Lưới thưa {bucket_days} ngày: gói chỉ bắt đầu ở ngày chia hết cho {bucket_days}; kết luận không khả thi/tối ưu trên lưới này không suy ra cho lưới ngày."
    lead = (sparse_note,) if bucket_days > 1 else ()
    windows = start_windows(problem, grid_horizon, bucket_days)
    if windows is None:
        return ctx.from_incumbent(SolveStatus.FEASIBLE, 0, 0, -1, (sparse_note, "Lưới thưa không có chỗ bắt đầu hợp lệ; trả lịch đang giữ."))
    n_est = sum(len(w) for w in windows.values())
    must_run = bucket_days > 1 or (explicit is not None and explicit < incumbent.makespan)
    remaining = time_limit - (time.perf_counter() - started)
    if not must_run and n_est > exact_variable_limit:
        return ctx.from_incumbent(SolveStatus.FEASIBLE, 0, 0, -2, (f"Bài có khoảng {n_est} biến MILP theo ngày, vượt giới hạn {exact_variable_limit}: "
                                                                    f"không dựng MILP đầy đủ; lịch từ {incumbent.source}, chưa chứng minh tối ưu.",))
    if remaining <= 0:
        return ctx.from_incumbent(SolveStatus.FEASIBLE, 0, 0, -2, (*lead, f"Hết {time_limit:g} giây sau bước tìm kiếm; không chạy MILP.",))
    model = _build_model(problem, windows, grid_horizon, floor)
    res = _run_milp(model, remaining, mip_rel_gap)
    n_vars = len(model.columns)
    if res.status == 2 and bucket_days == 1 and t_horizon >= incumbent.makespan:  # lịch đang giữ nằm trong chân trời ⇒ "không khả thi" là sai
        return ctx.from_incumbent(SolveStatus.FEASIBLE, n_vars, model.n_rows, 2,
                                  (f"Bộ giải báo không khả thi dù lịch {incumbent.source} {incumbent.makespan} ngày nằm trong chân trời {t_horizon}: bỏ kết luận của bộ giải.",))
    if res.status == 2:
        if bucket_days == 1:
            return _infeasible(lb, t_horizon, 1, n_vars, model.n_rows, time.perf_counter() - started, 2,
                               f"Bộ giải chứng minh không có lịch nào trong chân trời {t_horizon} ngày.", bounds)
        return ctx.from_incumbent(SolveStatus.FEASIBLE, n_vars, model.n_rows, 2,
                                  (sparse_note, f"Không khả thi trên lưới thưa trong {grid_horizon} ngày; trả lịch đang giữ ({incumbent.makespan} ngày)."))
    if res.x is None:
        if res.status == 1:
            note = f"Hết {time_limit:g} giây chưa có lời giải MILP; lịch kèm theo là lịch {incumbent.source} (cận trên {incumbent.makespan} ngày)."
            status = SolveStatus.TIMEOUT_NO_SOLUTION if incumbent.source == "tham lam" else SolveStatus.FEASIBLE
            return ctx.from_incumbent(status, n_vars, model.n_rows, 1, (*lead, note))
        raise RuntimeError(f"Bộ giải trả trạng thái {res.status}: {res.message}")
    return _interpret(problem, res, model, ctx, time_limit, lead)


def _interpret(problem: Problem, res: object, model: _Model, ctx: _Context, time_limit: float, lead: tuple[str, ...]) -> Schedule:
    """Đọc lời giải: ngày bắt đầu, makespan, cận dưới tốt nhất, trạng thái; không trả lịch kém lịch đang giữ."""
    starts = _starts_from_solution(res.x, model.columns)  # type: ignore[attr-defined]
    mk = makespan_of(problem, starts)
    inc = ctx.incumbent
    status_code = int(res.status)  # type: ignore[attr-defined]
    notes: list[str] = list(lead)
    source = "milp"
    if mk > inc.makespan:
        notes.append(f"Lịch MILP dài {mk} ngày, kém lịch {inc.source} {inc.makespan} ngày; trả lịch {inc.source}.")
        starts, mk, source = dict(inc.starts), inc.makespan, inc.source
    best = ctx.floor
    solver_lb = _bound_from_solver(res, model) if ctx.bucket == 1 else None  # cận đối ngẫu trên lưới thưa không dùng được cho lưới ngày
    if solver_lb is not None and solver_lb > best:
        notes.append(f"Cận dưới nâng từ {best} lên {min(solver_lb, mk)} ngày nhờ cận đối ngẫu của bộ giải.")
        best = min(solver_lb, mk)
    proven = ctx.bucket == 1 and status_code == 0 and source == "milp"
    proof = ""
    if proven or mk == best:
        status = SolveStatus.OPTIMAL
        proof = ctx.breakdown.source_of(mk) if mk <= ctx.floor else ("MILP đầy đủ" if proven else "cận đối ngẫu của bộ giải")
        notes.append(f"Tối ưu {mk} ngày; chứng minh bằng: {proof}.")
        best = mk
    else:
        status = SolveStatus.FEASIBLE
        reason = f"hết {time_limit:g} giây" if status_code == 1 else "chưa chứng minh được trên lưới ngày"
        notes.append(f"Lời giải cách cận dưới {mk - best} ngày ({reason}).")
    return ctx.result(status, starts, mk, best, source, len(model.columns), model.n_rows, status_code, notes, proof)


# ---------------------------------------------------------------- bộ kiểm độc lập
def verify_schedule(problem: Problem, intervals: Mapping[str, Interval], horizon: int | None = None) -> VerifyResult:
    """Kiểm lịch không dùng mô hình: đủ gói, đúng thời lượng, đúng quan hệ trước–sau,
    từng ngày không vượt số người, nằm trong chân trời (nếu cho)."""
    errors: list[str] = []
    tasks = {t.id: t for t in problem.tasks}
    for extra in sorted(set(intervals) - set(tasks)):
        errors.append(f"Lịch có gói lạ {extra!r} không thuộc bài")
    for t in problem.tasks:
        iv = intervals.get(t.id)
        if iv is None:
            errors.append(f"Thiếu gói {t.id!r} trong lịch")
            continue
        start, end = iv
        if start < 0:
            errors.append(f"Gói {t.id!r} bắt đầu trước ngày 0 ({start})")
        if end - start != t.duration:
            kind = "thiếu" if end - start < t.duration else "thừa"
            errors.append(f"Gói {t.id!r} {kind} thời lượng: lịch {end - start} ngày, cần {t.duration}")
        if horizon is not None and end > horizon:
            errors.append(f"Gói {t.id!r} kết thúc ngày {end} vượt chân trời {horizon}")
    for before, after in problem.precedences:
        if before in intervals and after in intervals and intervals[before][1] > intervals[after][0]:
            errors.append(f"Phá quan hệ: {before!r} xong ngày {intervals[before][1]} nhưng {after!r} bắt đầu ngày {intervals[after][0]}")
    usage: dict[str, dict[int, int]] = defaultdict(lambda: defaultdict(int))
    for tid, (start, end) in intervals.items():
        if tid in tasks:
            for day in range(start, end):
                usage[tasks[tid].discipline][day] += tasks[tid].crew
    for disc, days in usage.items():
        over = sorted(d for d, u in days.items() if u > problem.capacities[disc])
        if over:
            more = " …" if len(over) > 10 else ""
            errors.append(f"Bộ môn {disc!r} vượt {problem.capacities[disc]} người ở các ngày {over[:10]}{more}")
    return VerifyResult(not errors, tuple(errors))


# ---------------------------------------------------------------- lịch dương
def is_working_day(day: date, holidays: Iterable[date] = ()) -> bool:
    """Ngày làm việc = thứ hai tới thứ sáu và không nằm trong danh sách nghỉ."""
    return day.weekday() < 5 and day not in set(holidays)


def working_day_on_or_after(day: date, holidays: Iterable[date] = ()) -> date:
    hol = frozenset(holidays)
    while not is_working_day(day, hol):
        day += timedelta(days=1)
    return day


def add_working_days(day: date, n: int, holidays: Iterable[date] = ()) -> date:
    """Ngày làm việc thứ `n` sau `day` (n = 0 trả về ngày làm việc đầu tiên kể từ `day`).
    Thứ sáu + 1 = thứ hai; ngày nghỉ bị nhảy qua."""
    if n < 0:
        raise ValueError("n phải ≥ 0")
    hol = frozenset(holidays)
    current = working_day_on_or_after(day, hol)
    for _ in range(n):
        current = working_day_on_or_after(current + timedelta(days=1), hol)
    return current


def working_calendar(start: date, n_days: int, holidays: Iterable[date] = ()) -> tuple[date, ...]:
    """Dãy `n_days` ngày làm việc liên tiếp kể từ ngày làm việc đầu tiên ≥ `start`."""
    hol = frozenset(holidays)
    out: list[date] = []
    current = working_day_on_or_after(start, hol)
    while len(out) < n_days:
        out.append(current)
        current = working_day_on_or_after(current + timedelta(days=1), hol)
    return tuple(out)


__all__ = [
    "BoundBreakdown",
    "DEFAULT_STALL_GENERATIONS",
    "EXACT_VARIABLE_LIMIT",
    "Interval",
    "LowerBound",
    "Problem",
    "Schedule",
    "SearchResult",
    "SolveStatus",
    "Task",
    "VerifyResult",
    "add_working_days",
    "earliest_starts",
    "energetic_bound",
    "estimate_variables",
    "extended_heads",
    "extended_tails",
    "greedy_schedule",
    "head_tail_bound",
    "independent_bounds",
    "intervals_of",
    "is_working_day",
    "lower_bound",
    "makespan_of",
    "search_schedule",
    "solve_schedule",
    "start_windows",
    "tail_lengths",
    "topological_order",
    "verify_schedule",
    "working_calendar",
    "working_day_on_or_after",
]
