# -*- coding: utf-8 -*-
"""Tài liệu kiến trúc sinh từ mã: bộ sinh đọc đúng cây mã, và tài liệu trong references/ đang khớp mã hiện tại."""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

SKILL_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL_ROOT / "core"))

from lp_baogia import arch_doc, arch_figure  # noqa: E402
from lp_baogia.workflow import DEFAULT_STEPS  # noqa: E402

SCRIPT = SKILL_ROOT / "scripts" / "ve_kien_truc.py"


def _run(*args: str) -> subprocess.CompletedProcess[str]:
    env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONDONTWRITEBYTECODE="1")
    return subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True, encoding="utf-8", env=env, check=False)


def test_documents_match_the_code() -> None:
    """Cổng chính: thêm, bớt module hay đổi bước pipeline mà quên chạy ve_kien_truc.py thì ca này đỏ."""
    result = _run("--kiem")
    assert result.returncode == 0, result.stdout + result.stderr
    assert "KẾT QUẢ: ĐẠT" in result.stdout


def test_modules_table_lists_every_core_file() -> None:
    modules = arch_doc.collect_modules(SKILL_ROOT, "core/lp_baogia")
    on_disk = {p.relative_to(SKILL_ROOT).as_posix() for p in (SKILL_ROOT / "core" / "lp_baogia").rglob("*.py") if "__pycache__" not in p.parts}
    assert {m.path for m in modules} == on_disk
    table = arch_doc.render_modules(modules)
    assert all(f"`{path}`" in table for path in on_disk)
    assert f"**{len(on_disk)} tệp**" in table
    assert all(m.summary != "(chưa có mô tả)" for m in modules if not m.path.endswith("__init__.py")), "module lõi nào cũng phải có docstring"


def test_steps_follow_the_workflow_definition() -> None:
    steps = arch_doc.collect_steps(DEFAULT_STEPS)
    assert [s.step_id for s in steps] == [s.step_id for s in DEFAULT_STEPS]
    assert [s.index for s in steps] == list(range(1, len(DEFAULT_STEPS) + 1))
    by_id = {s.step_id: s for s in steps}
    for step in DEFAULT_STEPS:
        assert by_id[step.step_id].needs == tuple(step.needs)
        assert by_id[step.step_id].optional == step.optional
    pipeline = arch_doc.render_pipeline(steps)
    assert all(f"`{s.step_id}`" in pipeline for s in DEFAULT_STEPS)
    assert not any("{code}" in text or "{run}" in text for text in (pipeline, arch_doc.render_dataflow(steps)))


def test_pipeline_figure_draws_one_box_per_step_and_one_arrow_per_dependency() -> None:
    steps = arch_doc.collect_steps(DEFAULT_STEPS)
    svg = arch_figure.pipeline_svg(steps)
    assert svg.count("<rect ") == len(steps)
    assert svg.count('marker-end="url(#mui)"') == sum(len(s.needs) for s in steps)
    assert svg.count("stroke-dasharray") == sum(1 for s in steps if s.optional)


def test_refresh_replaces_only_marked_blocks_and_detects_staleness() -> None:
    text = "đầu\n<!-- tu-dong:a -->\ncũ\n<!-- /tu-dong:a -->\ngiữa\n<!-- tu-dong:b -->\n<!-- /tu-dong:b -->\ncuối\n"
    blocks = {"a": "MỚI A", "b": "MỚI B"}
    assert arch_doc.stale_blocks(text, blocks) == ("a", "b")
    fresh = arch_doc.refresh_markdown(text, blocks)
    assert fresh.startswith("đầu\n") and "\ngiữa\n" in fresh and fresh.endswith("cuối\n") and "cũ" not in fresh
    assert arch_doc.stale_blocks(fresh, blocks) == ()
    assert arch_doc.stale_blocks(fresh, {"a": "MỚI A", "b": "khác"}) == ("b",)
    with pytest.raises(ValueError, match="tu-dong:c"):
        arch_doc.refresh_markdown(text, {"c": "x"})


def test_page_is_white_and_self_contained() -> None:
    html = (SKILL_ROOT / "references" / "kien-truc.html").read_text(encoding="utf-8")
    assert "background: #FFFFFF" in html and "prefers-color-scheme" not in html
    assert "<script" not in html and "http://" not in html and "https://" not in html
