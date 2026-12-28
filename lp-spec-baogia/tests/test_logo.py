# -*- coding: utf-8 -*-
"""Thiếu logo thì dừng, báo đúng đường dẫn, không ghi file."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

from lp_baogia import build_workbook, default_logo_path, load_project, resolve_logo_path


def test_build_raises_with_missing_logo_path(tmp_path: Path) -> None:
    missing = tmp_path / "khong_co_logo.png"
    out = tmp_path / "x.xlsx"
    with pytest.raises(FileNotFoundError) as exc:
        build_workbook(load_project("da1"), out, missing)
    assert str(missing) in str(exc.value)
    assert "LP_LOGO" in str(exc.value)
    assert not out.exists()


def test_resolve_logo_path_prefers_env(tmp_path: Path) -> None:
    assert resolve_logo_path({}) == default_logo_path()
    assert resolve_logo_path({"LP_LOGO": str(tmp_path / "a.png")}) == tmp_path / "a.png"


def test_cli_exits_nonzero_when_logo_missing(skill_root: Path, tmp_path: Path, utf8_env: dict[str, str]) -> None:
    missing = tmp_path / "khong_co_logo.png"
    out = tmp_path / "x.xlsx"
    result = subprocess.run(
        [sys.executable, str(skill_root / "scripts" / "lap_bao_gia.py"), "--du-an", "da1", "--ra", str(out)],
        capture_output=True, text=True, encoding="utf-8", env={**utf8_env, "LP_LOGO": str(missing)}, check=False,
    )
    assert result.returncode != 0
    assert str(missing) in result.stderr
    assert not out.exists()


def test_cli_rejects_unknown_project(skill_root: Path, tmp_path: Path, utf8_env: dict[str, str]) -> None:
    result = subprocess.run(
        [sys.executable, str(skill_root / "scripts" / "lap_bao_gia.py"), "--du-an", "khong_co", "--ra", str(tmp_path / "x.xlsx")],
        capture_output=True, text=True, encoding="utf-8", env=utf8_env, check=False,
    )
    assert result.returncode != 0
    assert "khong_co.py" in result.stderr
