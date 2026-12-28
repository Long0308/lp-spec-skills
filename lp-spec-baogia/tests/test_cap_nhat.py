# -*- coding: utf-8 -*-
"""cap_nhat.py: bước bị chặn ngoài dự kiến không được coi là xanh; lượt không xanh thì mốc dấu vân cũ được trả lại."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path
from types import ModuleType

import pytest

from conftest import SKILL_ROOT


@pytest.fixture(scope="module")
def cli() -> ModuleType:
    spec = importlib.util.spec_from_file_location("cap_nhat_cli", SKILL_ROOT / "scripts" / "cap_nhat.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _run_file(folder: Path, *blocked: str) -> Path:
    steps = [{"id": b, "trang_thai": "bi_chan" if b in blocked else "chay", "ly_do": "thiếu"} for b in ("quet", "web_thu", "lich")]
    (folder / "workflow_run.json").write_text(json.dumps({"luot": [{"buoc": []}, {"buoc": steps}]}), encoding="utf-8")
    return folder


def test_only_schedule_and_missing_dossier_may_be_blocked(cli: ModuleType, tmp_path: Path) -> None:
    assert cli.unexpected_blocks(_run_file(tmp_path, "lich", "quet"), has_dossier=False) == []
    assert cli.unexpected_blocks(_run_file(tmp_path, "lich", "quet"), has_dossier=True) == ["quet: thiếu"]
    assert cli.unexpected_blocks(_run_file(tmp_path, "web_thu", "lich"), has_dossier=False) == ["web_thu: thiếu"]


@pytest.mark.parametrize(("exit_code", "kept"), [(0, "mới"), (1, "cũ"), (2, "cũ")])
def test_baseline_is_restored_unless_green(cli: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, exit_code: int, kept: str) -> None:
    path = tmp_path / "moc.txt"
    path.write_text("cũ", encoding="utf-8")

    def fake_update(_args: object) -> int:
        path.write_text("mới", encoding="utf-8")
        return exit_code

    monkeypatch.setattr(cli, "baseline_path", lambda _code: path)
    monkeypatch.setattr(cli, "update_all", fake_update)
    assert cli.main(["--du-an", "da1", "--ra", str(tmp_path), "--cap-moc"]) == exit_code
    assert path.read_text(encoding="utf-8") == kept
