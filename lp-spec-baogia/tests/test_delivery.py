# -*- coding: utf-8 -*-
"""Giao file: cất bản cũ, không ghi đè, dừng trước khi đụng tệp nào nếu có tệp đang mở hoặc khai báo sai."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from lp_baogia.delivery import DeliveryError, deliver, plan_delivery

DAY, STAMP = "20261223", "20261223-140000"


@pytest.fixture()
def rig(tmp_path: Path) -> dict[str, Path]:
    run, out, old = tmp_path / "run", tmp_path / "giao", tmp_path / "giao" / "ban-cu"
    run.mkdir()
    out.mkdir()
    (run / "x_a.xlsx").write_bytes(b"moi-a")
    (run / "x_b.html").write_bytes(b"moi-b")
    config = tmp_path / "x_giao.json"
    config.write_text(json.dumps({"thu_muc_ban_cu": str(old), "tep": [
        {"tu": "{code}_a.xlsx", "den": str(out / "Gia_{ngay}.xlsx")}, {"tu": "{code}_b.html", "den": str(out / "Web_{ngay}.html")}]}), encoding="utf-8")
    return {"run": run, "out": out, "old": old, "config": config}


def _plan(rig: dict[str, Path]):
    return plan_delivery(rig["config"], rig["run"], "x", DAY, STAMP)


def _files(folder: Path) -> dict[str, bytes]:
    return {p.name: p.read_bytes() for p in folder.iterdir() if p.is_file()} if folder.is_dir() else {}


def test_old_versions_of_any_day_are_archived_and_unrelated_files_stay(rig: dict[str, Path]) -> None:
    (rig["out"] / "Gia_20261222.xlsx").write_bytes(b"cu-22")
    (rig["out"] / "Gia_20261223.xlsx").write_bytes(b"cu-23")
    (rig["out"] / "Gia_goc.xlsx").write_bytes(b"khong lien quan")
    deliver(_plan(rig))
    assert _files(rig["out"]) == {"Gia_20261223.xlsx": b"moi-a", "Web_20261223.html": b"moi-b", "Gia_goc.xlsx": b"khong lien quan"}
    assert sorted(_files(rig["old"]).values()) == [b"cu-22", b"cu-23"]


def test_planning_touches_nothing_and_second_run_is_a_no_op(rig: dict[str, Path]) -> None:
    _plan(rig)
    assert _files(rig["out"]) == {} and not rig["old"].exists()
    deliver(_plan(rig))
    again = _plan(rig)
    assert all(item.unchanged and not item.archived for item in again)
    deliver(again)
    assert not rig["old"].exists()


def test_archive_never_overwrites_an_existing_copy(rig: dict[str, Path]) -> None:
    rig["old"].mkdir()
    (rig["old"] / f"Gia_20261223_cat-{STAMP}.xlsx").write_bytes(b"da cat truoc")
    (rig["out"] / "Gia_20261223.xlsx").write_bytes(b"cu")
    deliver(_plan(rig))
    assert sorted(_files(rig["old"]).values()) == [b"cu", b"da cat truoc"]


def test_open_workbook_stops_everything_before_any_change(rig: dict[str, Path]) -> None:
    (rig["out"] / "Gia_20261223.xlsx").write_bytes(b"cu")
    (rig["out"] / "~$Gia_20261223.xlsx").write_bytes(b"khoa")
    with pytest.raises(DeliveryError, match="đang mở"):
        deliver(_plan(rig))
    assert _files(rig["out"]) == {"Gia_20261223.xlsx": b"cu", "~$Gia_20261223.xlsx": b"khoa"}


def test_missing_source_and_broken_config_are_refused(rig: dict[str, Path]) -> None:
    (rig["run"] / "x_b.html").unlink()
    with pytest.raises(DeliveryError, match="chạy chuỗi trước"):
        _plan(rig)
    rig["config"].write_text("{}", encoding="utf-8")
    with pytest.raises(DeliveryError, match="thiếu hoặc hỏng"):
        _plan(rig)


def test_cli_refuses_when_the_chain_has_not_run(skill_root: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    import importlib.util

    spec = importlib.util.spec_from_file_location("giao_file_test", skill_root / "scripts" / "giao_file.py")
    assert spec is not None and spec.loader is not None
    cli = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cli)
    assert cli.main(["--du-an", "da1", "--tu", str(tmp_path / "trong"), "--lam"]) == 1
    text = capsys.readouterr().out
    assert "TỪ CHỐI" in text and "doi_chieu" in text and "ĐÃ GIAO" not in text


def test_failed_final_rename_puts_the_old_version_back(rig: dict[str, Path], monkeypatch: pytest.MonkeyPatch) -> None:
    """Đặt bản mới hỏng (ổ mạng rớt, tệp bị chiếm) thì nơi giao vẫn còn bản cũ, không trống."""
    import os

    (rig["out"] / "Gia_20261223.xlsx").write_bytes(b"cu")
    plan, real = _plan(rig), os.rename

    def failing(src, dst):
        if Path(dst).name == "Gia_20261223.xlsx" and Path(src).parent == rig["out"]:
            raise PermissionError("gia lap")
        real(src, dst)

    monkeypatch.setattr("lp_baogia.delivery.os.rename", failing)
    with pytest.raises(DeliveryError, match="trả bản cũ"):
        deliver(plan)
    assert (rig["out"] / "Gia_20261223.xlsx").read_bytes() == b"cu" and _files(rig["old"]) == {}
    assert [n for n in _files(rig["out"]) if "Gia" not in n] == []  # không để lại tệp tạm
