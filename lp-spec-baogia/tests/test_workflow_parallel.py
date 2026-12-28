# -*- coding: utf-8 -*-
"""Chuỗi chạy song song: bước độc lập chạy cùng lúc, thứ tự phụ thuộc giữ nguyên, mỗi lúc một bước Excel, bước đỏ vẫn dừng chuỗi."""
from __future__ import annotations

import threading
import time
from collections.abc import Mapping, Sequence
from pathlib import Path

import pytest

from lp_baogia import workflow as wf


class FakeExecutor:
    """Thay tiến trình con: ghi đầu ra của bước, nhớ khoảng thời gian chạy; bước trong `red` trả mã 1."""

    def __init__(self, seconds: float = 0.15, red: tuple[str, ...] = ()) -> None:
        self.seconds, self.red = seconds, red
        self.spans: dict[str, tuple[float, float]] = {}
        self._lock = threading.Lock()

    def __call__(self, argv: Sequence[str], cwd: Path, env: Mapping[str, str], timeout: int) -> wf.ExecResult:
        name, out = argv
        began = time.perf_counter()
        time.sleep(self.seconds)
        Path(out).write_text(name, encoding="utf-8")
        with self._lock:
            self.spans[name] = (began, time.perf_counter())
        return wf.ExecResult(1 if name in self.red else 0, name)

    def overlap(self, a: str, b: str) -> bool:
        return self.spans[a][0] < self.spans[b][1] and self.spans[b][0] < self.spans[a][1]


def step(name: str, *needs: str, excel: bool = False) -> wf.StepDef:
    return wf.StepDef(name, name, (name, "{run}/" + f"{name}.out"), needs=needs, inputs=tuple(f"outfile:{n}" for n in needs), outputs=(f"{name}.out",), uses_excel=excel)


@pytest.fixture()
def ctx(tmp_path: Path) -> wf.WorkflowContext:
    (tmp_path / "skill").mkdir()
    return wf.WorkflowContext(skill_root=tmp_path / "skill", run_dir=tmp_path / "run", code="x")


DIAMOND = (step("goc"), step("trai", "goc"), step("phai", "goc"), step("cuoi", "trai", "phai"))


def test_independent_steps_overlap_and_dependencies_hold(ctx: wf.WorkflowContext) -> None:
    fake = FakeExecutor()
    result = wf.run_workflow(DIAMOND, ctx, executor=fake, workers=3)
    assert [(r.step_id, r.status) for r in result.results] == [(s.step_id, wf.RAN) for s in DIAMOND]  # bảng kết quả theo thứ tự khai báo
    assert fake.overlap("trai", "phai")
    assert fake.spans["goc"][1] <= min(fake.spans["trai"][0], fake.spans["phai"][0]) and max(fake.spans["trai"][1], fake.spans["phai"][1]) <= fake.spans["cuoi"][0]
    assert result.wall_seconds < sum(r.seconds for r in result.results)


def test_sequential_run_reuses_parallel_state_and_back(ctx: wf.WorkflowContext) -> None:
    """Dấu vân không phụ thuộc cách chạy: lượt sau bỏ qua hết dù đổi số tiến trình."""
    wf.run_workflow(DIAMOND, ctx, executor=FakeExecutor(0.01), workers=3)
    again = wf.run_workflow(DIAMOND, ctx, executor=FakeExecutor(0.01), workers=1)
    assert {r.status for r in again.results} == {wf.SKIPPED}
    assert {r.status for r in wf.run_workflow(DIAMOND, ctx, executor=FakeExecutor(0.01), workers=2).results} == {wf.SKIPPED}


def test_one_worker_never_overlaps(ctx: wf.WorkflowContext) -> None:
    fake = FakeExecutor(0.03)
    wf.run_workflow(DIAMOND, ctx, executor=fake, workers=1)
    assert list(fake.spans) == ["goc", "trai", "phai", "cuoi"] and not fake.overlap("trai", "phai")


def test_excel_steps_take_turns_while_others_run(ctx: wf.WorkflowContext) -> None:
    fake = FakeExecutor()
    wf.run_workflow((step("e1", excel=True), step("e2", excel=True), step("web")), ctx, executor=fake, workers=3)
    assert not fake.overlap("e1", "e2") and fake.overlap("e1", "web")


def test_red_step_lets_running_steps_finish_and_starts_nothing_new(ctx: wf.WorkflowContext) -> None:
    class Slow(FakeExecutor):
        def __call__(self, argv: Sequence[str], cwd: Path, env: Mapping[str, str], timeout: int) -> wf.ExecResult:
            if argv[0] == "cham":
                time.sleep(0.2)
            return super().__call__(argv, cwd, env, timeout)

    fake = Slow(0.05, red=("hong",))
    steps = (step("hong"), step("cham"), step("sau_hong", "hong"), step("sau_cham", "cham"))
    result = wf.run_workflow(steps, ctx, executor=fake, workers=2)
    assert {r.step_id: r.status for r in result.results} == {"hong": wf.FAILED, "cham": wf.RAN, "sau_hong": wf.NOT_RUN, "sau_cham": wf.NOT_RUN}
    assert result.exit_code == wf.EXIT_RED and set(fake.spans) == {"hong", "cham"}


def test_bad_worker_count_is_refused(ctx: wf.WorkflowContext) -> None:
    with pytest.raises(wf.WorkflowError, match="từ 1"):
        wf.run_workflow(DIAMOND, ctx, executor=FakeExecutor(), workers=0)


def test_reading_a_later_step_is_refused_instead_of_waiting_forever(ctx: wf.WorkflowContext) -> None:
    first = wf.StepDef("dau", "dau", ("dau", "{run}/dau.out"), inputs=("outfile:sau",), outputs=("dau.out",))
    with pytest.raises(wf.WorkflowError, match="phải là bước đứng trước"):
        wf.run_workflow((first, step("sau")), ctx, executor=FakeExecutor())


def test_default_chain_marks_every_excel_step() -> None:
    excel = {s.step_id for s in wf.DEFAULT_STEPS if s.uses_excel}
    assert excel == {"tinh_lai", "nhap_sai", "kich_ban"}
