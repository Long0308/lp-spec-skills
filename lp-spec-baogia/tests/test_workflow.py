# -*- coding: utf-8 -*-
"""Bộ chạy workflow (core/lp_baogia/workflow.py, scripts/chay_workflow.py).

Dùng bước giả: một tệp python nhỏ ghép các tệp đầu vào thành tệp đầu ra và ghi mỗi lần được gọi vào một tệp đếm.
Không mở Excel, không đụng dữ liệu thật; chỉ một ca kế hoạch (--ke-hoach) đọc dữ liệu DA1 để đo dấu vân."""
from __future__ import annotations

import dataclasses
import importlib.util
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

TOOL = '''
import sys, pathlib
counter, out, *ins = sys.argv[1:]
with open(counter, "a", encoding="utf-8") as f:
    f.write(pathlib.Path(out).name + "\\n")
text = "".join(pathlib.Path(p).read_text(encoding="utf-8") for p in ins)
if "CRASH" in text:
    raise RuntimeError("sap")
if "FAIL" in text:
    for i in range(30):
        print("dong", i)
    sys.exit(1)
if "BLOCK" in text:
    print("thieu du lieu")
    sys.exit(2)
pathlib.Path(out).write_text(text + "|" + pathlib.Path(out).stem, encoding="utf-8")
print("xong", out)
'''


@pytest.fixture(scope="module")
def wf(skill_root: Path) -> ModuleType:
    """Nạp workflow.py độc lập, giống scripts/chay_workflow.py (không kéo cả gói lp_baogia)."""
    spec = importlib.util.spec_from_file_location("lp_baogia_workflow_under_test", skill_root / "core" / "lp_baogia" / "workflow.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


class Rig:
    """Một skill giả (in1.txt, in2.txt), thư mục làm việc và chuỗi ba bước giả s1 -> s2 -> s3."""

    def __init__(self, wf: ModuleType, base: Path) -> None:
        self.wf = wf
        self.skill, self.run = base / "skill", base / "run"
        self.skill.mkdir()
        (self.skill / "in1.txt").write_text("a", encoding="utf-8")
        (self.skill / "in2.txt").write_text("b", encoding="utf-8")
        self.tool, self.counter = base / "tool.py", base / "calls.txt"
        self.tool.write_text(TOOL, encoding="utf-8")
        self.ctx = wf.WorkflowContext(skill_root=self.skill, run_dir=self.run, code="x")

    def steps(self, **s2: Any) -> tuple[Any, ...]:
        def cmd(out: str, *ins: str) -> tuple[str, ...]:
            return ("{python}", str(self.tool), str(self.counter), "{run}/" + out, *ins)

        wf = self.wf
        return (
            wf.StepDef("s1", "bước một", cmd("s1.out", "{skill}/in1.txt"), inputs=("file:in1.txt",), outputs=("s1.out",), timeout_seconds=60),
            wf.StepDef("s2", "bước hai", cmd("s2.out", "{run}/s1.out", "{skill}/in2.txt"), needs=("s1",),
                       inputs=("outfile:s1", "file:in2.txt"), outputs=("s2.out",), timeout_seconds=60, **s2),
            wf.StepDef("s3", "bước ba", cmd("s3.out", "{run}/s2.out"), needs=("s2",), inputs=("outfile:s2",), outputs=("s3.out",),
                       timeout_seconds=60),
        )

    def go(self, steps: tuple[Any, ...] | None = None, ctx: Any = None, **kw: Any) -> Any:
        return self.wf.run_workflow(steps or self.steps(), ctx or self.ctx, **kw)

    def quet_step(self) -> Any:
        """Bước giả kiểu quét hồ sơ: đầu vào là danh sách tệp của thư mục {hoso}, đọc a.txt trong đó."""
        return self.wf.StepDef("q", "quét hồ sơ", ("{python}", str(self.tool), str(self.counter), "{run}/q.out", "{hoso}/a.txt"),
                               inputs=("tree:{hoso}",), outputs=("q.out",), needs_dossier=True, timeout_seconds=60)

    def calls(self) -> list[str]:
        return self.counter.read_text(encoding="utf-8").split() if self.counter.exists() else []


def statuses(result: Any) -> dict[str, str]:
    return {r.step_id: r.status for r in result.results}


@pytest.fixture()
def rig(wf: ModuleType, tmp_path: Path) -> Rig:
    return Rig(wf, tmp_path)


# ---------------------------------------------------------------------------
# (a) bốn hành vi bắt buộc
# ---------------------------------------------------------------------------
def test_second_run_skips_every_step(rig: Rig, wf: ModuleType) -> None:
    first = rig.go()
    assert statuses(first) == {"s1": wf.RAN, "s2": wf.RAN, "s3": wf.RAN} and first.exit_code == 0
    assert rig.calls() == ["s1.out", "s2.out", "s3.out"]
    second = rig.go()
    assert statuses(second) == {"s1": wf.SKIPPED, "s2": wf.SKIPPED, "s3": wf.SKIPPED} and second.exit_code == 0
    assert rig.calls() == ["s1.out", "s2.out", "s3.out"]  # lượt hai không gọi thêm lệnh nào
    state = json.loads((rig.run / wf.STATE_FILE).read_text(encoding="utf-8"))
    assert set(state["buoc"]) == {"s1", "s2", "s3"} and all(len(e["fingerprint"]) == 64 for e in state["buoc"].values())
    assert state["buoc"]["s2"]["dau_vao"]["file:in2.txt"] != "MISSING"
    history = json.loads((rig.run / wf.RUN_FILE).read_text(encoding="utf-8"))["luot"]
    assert len(history) == 2 and [b["trang_thai"] for b in history[1]["buoc"]] == [wf.SKIPPED] * 3


def test_changing_input_of_step_two_skips_one_and_reruns_two_onwards(rig: Rig, wf: ModuleType) -> None:
    rig.go()
    (rig.skill / "in2.txt").write_text("b2", encoding="utf-8")
    result = rig.go()
    assert statuses(result) == {"s1": wf.SKIPPED, "s2": wf.RAN, "s3": wf.RAN}
    assert rig.calls() == ["s1.out", "s2.out", "s3.out", "s2.out", "s3.out"]
    assert "dấu vân đầu vào đổi" in result.results[1].reason and "bước trước chạy lại" in result.results[2].reason
    assert "b2|s2" in (rig.run / "s3.out").read_text(encoding="utf-8")  # đầu ra bước 3 phản ánh in2.txt mới


def test_red_step_stops_chain_and_later_steps_do_not_run(rig: Rig, wf: ModuleType) -> None:
    (rig.skill / "in2.txt").write_text("FAIL", encoding="utf-8")
    result = rig.go()
    assert statuses(result) == {"s1": wf.RAN, "s2": wf.FAILED, "s3": wf.NOT_RUN} and result.exit_code == 1
    assert rig.calls() == ["s1.out", "s2.out"] and not (rig.run / "s3.out").exists()  # s3 không được gọi
    red = result.results[1]
    assert red.exit_code == 1 and len(red.tail) == wf.TAIL_LINES and red.tail[-1] == "dong 29"
    problems = "\n".join(wf.format_problems(result.results))
    assert "ĐỎ: bước 's2', mã thoát 1" in problems and "dong 29" in problems and "dong 9" not in problems
    (rig.skill / "in2.txt").write_text("b", encoding="utf-8")  # sửa lại: bước đỏ lần trước phải chạy lại, rồi bước sau chạy
    assert statuses(rig.go()) == {"s1": wf.SKIPPED, "s2": wf.RAN, "s3": wf.RAN}


def test_deleting_output_reruns_that_step_and_its_followers(rig: Rig, wf: ModuleType) -> None:
    rig.go()
    (rig.run / "s1.out").unlink()
    result = rig.go()
    assert statuses(result) == {"s1": wf.RAN, "s2": wf.RAN, "s3": wf.RAN} and "đầu ra thiếu" in result.results[0].reason
    (rig.run / "s3.out").unlink()
    assert statuses(rig.go()) == {"s1": wf.SKIPPED, "s2": wf.SKIPPED, "s3": wf.RAN}  # bước cuối mất đầu ra chỉ chạy lại chính nó


# ---------------------------------------------------------------------------
# Bị chặn, bước tuỳ chọn, dấu hiệu bắt buộc
# ---------------------------------------------------------------------------
def test_blocked_exit_code_is_not_red_and_blocks_followers(rig: Rig, wf: ModuleType) -> None:
    (rig.skill / "in2.txt").write_text("BLOCK", encoding="utf-8")
    result = rig.go(rig.steps(blocked_exit_codes=((2, "thiếu dữ liệu nhân lực"),)))
    assert statuses(result) == {"s1": wf.RAN, "s2": wf.BLOCKED, "s3": wf.BLOCKED} and result.exit_code == 2
    assert result.results[1].reason == "thiếu dữ liệu nhân lực" and "bị chặn" in result.results[2].reason
    assert rig.calls().count("s3.out") == 0  # bước phụ thuộc bước bị chặn không được chạy
    assert "BỊ CHẶN: bước 's2': thiếu dữ liệu nhân lực" in "\n".join(wf.format_problems(result.results))


def test_optional_step_that_cannot_run_is_blocked_but_real_red_is_red(rig: Rig, wf: ModuleType) -> None:
    (rig.skill / "in2.txt").write_text("CRASH", encoding="utf-8")
    crashed = rig.go(rig.steps(optional=True))
    assert statuses(crashed)["s2"] == wf.BLOCKED and crashed.exit_code == 2 and "không chạy được" in crashed.results[1].reason
    (rig.skill / "in2.txt").write_text("FAIL", encoding="utf-8")
    red = rig.go(rig.steps(optional=True))
    assert statuses(red)["s2"] == wf.FAILED and red.exit_code == 1  # bước tuỳ chọn chạy được mà đỏ thì vẫn là đỏ


def test_missing_required_marker_in_output_is_red(rig: Rig, wf: ModuleType) -> None:
    result = rig.go(rig.steps(must_match=("KHÔNG BAO GIỜ CÓ",)))
    assert statuses(result)["s2"] == wf.FAILED and "dấu hiệu bắt buộc" in result.results[1].reason and result.exit_code == 1
    assert statuses(rig.go(rig.steps(must_match=(r"xong .*s2\.out",))))["s2"] == wf.RAN


# ---------------------------------------------------------------------------
# --tu, --den, --ep, kế hoạch
# ---------------------------------------------------------------------------
def test_range_and_force_options(rig: Rig, wf: ModuleType) -> None:
    only_first = rig.go(end="s1")
    assert list(statuses(only_first)) == ["s1"]
    needs_s1 = rig.go(start="s2")  # s1 đã có đầu ra xanh nên s2, s3 chạy được
    assert statuses(needs_s1) == {"s2": wf.RAN, "s3": wf.RAN}
    assert statuses(rig.go(start="2", end="2")) == {"s2": wf.SKIPPED}  # chọn theo số thứ tự
    assert statuses(rig.go(force=True)) == {"s1": wf.RAN, "s2": wf.RAN, "s3": wf.RAN}
    (rig.run / "s1.out").unlink()
    blocked = rig.go(start="s2")
    assert statuses(blocked)["s2"] == wf.BLOCKED and "thiếu đầu ra của bước 's1'" in blocked.results[0].reason


def test_bad_arguments_raise_workflow_error(rig: Rig, wf: ModuleType) -> None:
    with pytest.raises(wf.WorkflowError, match="không có bước 'zzz'"):
        rig.go(start="zzz")
    with pytest.raises(wf.WorkflowError, match="đứng sau --den"):
        rig.go(start="s3", end="s1")
    bad = (wf.StepDef("a", "a", ("x",), needs=("b",)), wf.StepDef("b", "b", ("x",)))
    with pytest.raises(wf.WorkflowError, match="phải là bước đứng trước"):
        rig.go(bad)


def test_dry_run_plans_without_running_or_writing(rig: Rig, wf: ModuleType) -> None:
    plan = rig.go(dry_run=True)
    assert statuses(plan) == {"s1": wf.RAN, "s2": wf.RAN, "s3": wf.RAN} and "(kế hoạch)" in plan.results[0].reason
    assert not rig.run.exists() and rig.calls() == []
    rig.go()
    again = rig.go(dry_run=True)
    assert statuses(again) == {"s1": wf.SKIPPED, "s2": wf.SKIPPED, "s3": wf.SKIPPED}
    table = "\n".join(wf.format_table(plan.results, dry_run=True))
    assert "| s1 | chạy (kế hoạch) |" in table and table.startswith("| Bước | Trạng thái | Giây |")


def test_children_run_without_bytecode_and_nothing_is_written_outside_run_dir(rig: Rig, wf: ModuleType) -> None:
    before = sorted(p.relative_to(rig.skill) for p in rig.skill.rglob("*"))
    probe = (wf.StepDef("env", "đọc môi trường", ("{python}", "-c", "import os;print('BC=' + os.environ['PYTHONDONTWRITEBYTECODE'])"),
                        outputs=("logs/env.log",), must_match=(r"BC=1",), timeout_seconds=60),)
    assert statuses(rig.go(probe))["env"] == wf.RAN
    rig.go()
    assert sorted(p.relative_to(rig.skill) for p in rig.skill.rglob("*")) == before
    written = {p.relative_to(rig.run).as_posix() for p in rig.run.rglob("*") if p.is_file()}
    assert {"workflow_state.json", "workflow_run.json", "s1.out", "s2.out", "s3.out", "logs/env.log"} <= written


# ---------------------------------------------------------------------------
# Khai báo đầu vào của chuỗi thật
# ---------------------------------------------------------------------------
def _step(wf: ModuleType, step_id: str) -> Any:
    return next(s for s in wf.DEFAULT_STEPS if s.step_id == step_id)


def test_default_chain_order_and_dependencies(wf: ModuleType) -> None:
    ids = [s.step_id for s in wf.DEFAULT_STEPS]
    assert ids == ["quet", "trich", "kiem_trich", "dung", "tinh_lai", "cong", "luat", "nhap_sai", "kich_ban", "ban_gui",
                   "web", "web_thu", "dong_goi", "doi_chieu", "lich"]
    assert all(set(s.needs) <= set(ids[:i]) for i, s in enumerate(wf.DEFAULT_STEPS))
    assert _step(wf, "quet").needs_dossier and not any("quet" in s.needs for s in wf.DEFAULT_STEPS)  # không bước nào phụ thuộc quet
    assert not _step(wf, "luat").optional and "luat" in _step(wf, "ban_gui").needs  # chưa qua luật thì không tách bản gửi
    assert set(_step(wf, "doi_chieu").needs) == {"ban_gui", "dong_goi"}
    assert _step(wf, "lich").blocked_exit_codes == ((2, "thiếu dữ liệu nhân lực"),)
    assert "{run}/web/{code}.js" in _step(wf, "web").argv  # xuất web vào thư mục làm việc, không vào web/data


def test_build_step_fingerprint_covers_core_sources_and_project_data(wf: ModuleType, skill_root: Path, tmp_path: Path) -> None:
    ctx = wf.WorkflowContext(skill_root=skill_root, run_dir=tmp_path / "run", code="da1")
    labels = wf.resolve_inputs(_step(wf, "dung"), ctx, {})
    assert "file:du_an/da1.py" in labels and "file:core/lp_baogia/workflow.py" in labels and "file:core/lp_baogia/project.py" in labels
    assert any(k.startswith("file:core/lp_baogia/sheets/") for k in labels)  # cả thư mục con của core
    assert all(len(v) == 64 for k, v in labels.items() if k.startswith("file:"))
    sources = [e["tep"] for e in json.loads((skill_root / "du_an" / "da1_nguon.json").read_text(encoding="utf-8"))["nguon"]]
    extract_labels = wf.resolve_inputs(_step(wf, "trich"), ctx, {})
    assert all(f"file:{p}" in extract_labels for p in sources) and len(sources) == 4  # đủ 4 tệp Excel nguồn khai trong JSON


def test_digest_reacts_to_core_code_project_file_and_excel_source(wf: ModuleType, tmp_path: Path) -> None:
    skill = tmp_path / "skill"
    (skill / "core" / "lp_baogia" / "sheets").mkdir(parents=True)
    (skill / "du_an").mkdir()
    (skill / "core" / "lp_baogia" / "a.py").write_text("A = 1\n", encoding="utf-8")
    (skill / "core" / "lp_baogia" / "sheets" / "b.py").write_text("B = 1\n", encoding="utf-8")
    (skill / "du_an" / "x.py").write_text("PROJECT = 1\n", encoding="utf-8")
    excel = tmp_path / "nguon.xlsx"
    excel.write_bytes(b"excel-v1")
    (skill / "du_an" / "x_nguon.json").write_text(json.dumps({"nguon": [{"id": "n", "tep": str(excel)}]}), encoding="utf-8")
    ctx = wf.WorkflowContext(skill_root=skill, run_dir=tmp_path / "run", code="x")

    def digests() -> dict[str, str]:
        return wf.step_digests(wf.DEFAULT_STEPS, ctx)

    base = digests()
    assert digests() == base  # xác định
    (skill / "core" / "lp_baogia" / "sheets" / "b.py").write_text("B = 2\n", encoding="utf-8")
    core_changed = digests()
    assert core_changed["dung"] != base["dung"] and core_changed["trich"] == base["trich"]  # mã core đổi -> dựng lại
    (skill / "du_an" / "x.py").write_text("PROJECT = 2\n", encoding="utf-8")
    assert digests()["dung"] != core_changed["dung"]  # dữ liệu dự án đổi -> dựng lại
    assert digests() != {}
    before_excel = digests()
    excel.write_bytes(b"excel-v2")
    after_excel = digests()
    assert after_excel["trich"] != before_excel["trich"]
    assert after_excel["kiem_trich"] != before_excel["kiem_trich"] and after_excel["dung"] != before_excel["dung"]  # lan theo chuỗi phụ thuộc
    assert after_excel["luat"] != before_excel["luat"] and after_excel["lich"] != before_excel["lich"]


# ---------------------------------------------------------------------------
# CLI mỏng: chỉ lập kế hoạch trên dữ liệu thật (không chạy Excel, không ghi gì)
# ---------------------------------------------------------------------------
def _cli(skill_root: Path, *args: str) -> subprocess.CompletedProcess[str]:
    env = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONDONTWRITEBYTECODE": "1"}
    return subprocess.run([sys.executable, str(skill_root / "scripts" / "chay_workflow.py"), *args], capture_output=True, text=True,
                          encoding="utf-8", env=env, check=False, timeout=120)


def test_cli_plan_prints_table_and_writes_nothing(skill_root: Path, tmp_path: Path) -> None:
    run = tmp_path / "run"
    done = _cli(skill_root, "--du-an", "da1", "--ra", str(run), "--ke-hoach")
    assert done.returncode == 2, done.stderr  # không có --ho-so: bước quet bị chặn (không đỏ) nên mã thoát 2
    assert "| Bước | Trạng thái | Giây |" in done.stdout and "| trich | chạy (kế hoạch) |" in done.stdout and "| lich |" in done.stdout
    assert "| quet | bị chặn |" in done.stdout and "BỊ CHẶN: bước 'quet': chưa khai gói hồ sơ" in done.stdout
    assert not run.exists()  # kế hoạch không tạo thư mục làm việc


def test_cli_plan_with_dossier_plans_quet_without_running_it(skill_root: Path, tmp_path: Path) -> None:
    dossier, run = tmp_path / "hoso", tmp_path / "run"
    (dossier / "bo mon").mkdir(parents=True)
    (dossier / "bo mon" / "PD-101.dwg").write_bytes(b"dwg")
    done = _cli(skill_root, "--du-an", "da1", "--ra", str(run), "--ho-so", str(dossier), "--ke-hoach")
    assert done.returncode == 0, done.stderr
    assert "| quet | chạy (kế hoạch) |" in done.stdout and not run.exists()
    missing = _cli(skill_root, "--du-an", "da1", "--ra", str(run), "--ho-so", str(tmp_path / "khong_co"), "--ke-hoach")
    assert missing.returncode == 2 and "không thấy thư mục gói hồ sơ" in missing.stdout


def test_cli_usage_errors_exit_64_not_2(skill_root: Path, tmp_path: Path) -> None:
    assert _cli(skill_root, "--du-an", "da1", "--ra", str(tmp_path / "r"), "--tu", "khong_co_buoc_nay", "--ke-hoach").returncode == 64
    assert _cli(skill_root, "--du-an", "da1").returncode == 64


# ---------------------------------------------------------------------------
# Bước quet: đầu vào là danh sách tệp + kích thước + mtime (không băm nội dung), cần --ho-so
# ---------------------------------------------------------------------------
def _put(path: Path, text: str, mtime_ns: int = 1_700_000_000_000_000_000) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    os.utime(path, ns=(mtime_ns, mtime_ns))


def test_quet_without_dossier_is_blocked_not_red_and_blocks_no_other_step(rig: Rig, wf: ModuleType) -> None:
    result = rig.go((rig.quet_step(), *rig.steps()))
    assert statuses(result) == {"q": wf.BLOCKED, "s1": wf.RAN, "s2": wf.RAN, "s3": wf.RAN}
    assert result.exit_code == 2 and result.results[0].reason == "chưa khai gói hồ sơ (--ho-so)"
    assert "q.out" not in rig.calls() and not (rig.run / "q.out").exists()
    assert "BỊ CHẶN: bước 'q': chưa khai gói hồ sơ (--ho-so)" in "\n".join(wf.format_problems(result.results))
    missing = rig.go((rig.quet_step(),), dataclasses.replace(rig.ctx, dossier=rig.skill / "khong_co"))
    assert statuses(missing) == {"q": wf.BLOCKED} and "không thấy thư mục gói hồ sơ" in missing.results[0].reason


def test_quet_second_run_skips_and_listing_changes_rerun_but_content_is_not_hashed(rig: Rig, wf: ModuleType, tmp_path: Path) -> None:
    dossier = tmp_path / "hoso"
    _put(dossier / "a.txt", "abc")
    _put(dossier / "bo mon" / "PD-101.dwg", "dwg-1")
    ctx = dataclasses.replace(rig.ctx, dossier=dossier)
    steps = (rig.quet_step(),)
    assert statuses(rig.go(steps, ctx)) == {"q": wf.RAN}
    assert statuses(rig.go(steps, ctx)) == {"q": wf.SKIPPED}
    state = json.loads((rig.run / wf.STATE_FILE).read_text(encoding="utf-8"))["buoc"]["q"]["dau_vao"]
    assert state["tree:bo mon/PD-101.dwg"] == f"5:{1_700_000_000_000_000_000}" and state["tree:@root"] == str(dossier)
    _put(dossier / "bo mon" / "PD-101.dwg", "dwg-X")  # cùng kích thước, cùng mtime, KHÁC nội dung: cố ý không phát hiện
    assert statuses(rig.go(steps, ctx)) == {"q": wf.SKIPPED}
    _put(dossier / "bo mon" / "PD-101.dwg", "dwg-XY")  # đổi kích thước
    assert statuses(rig.go(steps, ctx)) == {"q": wf.RAN}
    _put(dossier / "bo mon" / "PD-101.dwg", "dwg-XY", 1_700_000_100_000_000_000)  # chỉ đổi mtime
    assert statuses(rig.go(steps, ctx)) == {"q": wf.RAN}
    _put(dossier / "bo mon" / "PD-102.dwg", "dwg-2")  # thêm tệp
    assert statuses(rig.go(steps, ctx)) == {"q": wf.RAN}
    _put(dossier / "bo mon" / "~$PD-102.dwg", "khoa")  # tệp tạm của Office bị bỏ qua
    assert statuses(rig.go(steps, ctx)) == {"q": wf.SKIPPED}
    (dossier / "bo mon" / "PD-102.dwg").unlink()  # mất tệp
    assert statuses(rig.go(steps, ctx)) == {"q": wf.RAN}
    (rig.run / "q.out").unlink()  # mất đầu ra
    assert statuses(rig.go(steps, ctx)) == {"q": wf.RAN}


def test_quet_digest_depends_on_dossier_path_and_nothing_downstream_depends_on_quet(rig: Rig, wf: ModuleType, tmp_path: Path) -> None:
    one, two = tmp_path / "goi_1", tmp_path / "goi_2"
    _put(one / "a.txt", "abc")
    shutil.copytree(one, two, copy_function=shutil.copy2)  # cùng danh sách, cùng kích thước, cùng mtime, KHÁC đường dẫn
    steps = (rig.quet_step(), *rig.steps())
    d1 = wf.step_digests(steps, dataclasses.replace(rig.ctx, dossier=one))
    d2 = wf.step_digests(steps, dataclasses.replace(rig.ctx, dossier=two))
    assert d1["q"] != d2["q"] and d1["s1"] == d2["s1"] and d1["s3"] == d2["s3"]
    none = wf.step_digests(steps, rig.ctx)
    assert none["q"] not in (d1["q"], d2["q"])


def test_default_quet_step_inputs_are_listing_plus_code_not_content(wf: ModuleType, skill_root: Path, tmp_path: Path) -> None:
    dossier = tmp_path / "goi"
    _put(dossier / "bo mon" / "PD-101.dwg", "x" * 40_000)
    ctx = wf.WorkflowContext(skill_root=skill_root, run_dir=tmp_path / "run", code="da1", dossier=dossier)
    labels = wf.resolve_inputs(_step(wf, "quet"), ctx, {})
    assert labels["tree:bo mon/PD-101.dwg"] == "40000:1700000000000000000"  # kích thước:mtime, không phải sha256
    assert len(labels["file:core/lp_baogia/drawings.py"]) == 64 and len(labels["file:scripts/quet_ho_so.py"]) == 64
    assert "file:scripts/quet_ho_so.py" in labels and not any("PD-101" in k and len(v) == 64 for k, v in labels.items())
    assert wf.resolve_inputs(_step(wf, "quet"), dataclasses.replace(ctx, dossier=None), {}) == {
        "tree:<chưa khai gói hồ sơ>": "NONE", **{k: v for k, v in labels.items() if k.startswith("file:")}}
