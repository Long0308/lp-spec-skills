# -*- coding: utf-8 -*-
"""Cờ `OptionSpec.has_riser`: combine trục đứng tách khỏi xung đột + bản vẽ combine (`has_services`).

Anh Long chốt 25/12/2026: bản vẽ combine MEPF đệ trình ở cả ba phương án DA1, trục đứng chỉ ở phương án làm toàn bộ.
Ở đây thử cả chiều ngược (trục đứng có, bản vẽ combine không) để lõi không gắn hai cờ vào nhau."""
from __future__ import annotations

import dataclasses

import openpyxl
import pytest

from lp_baogia import build_workbook, default_logo_path, load_project
from lp_baogia.client_edition import rewrite_text
from lp_baogia.project import Project, is_riser_item
from lp_baogia.sheets.quote_form import NOTE_HIDDEN_DRAWING_CLASH_INCLUDED, NOTE_HIDDEN_RISER, NOTE_HIDDEN_SERVICES


@pytest.fixture(scope="module")
def project() -> Project:
    return load_project("da1")


def _ratios(ws) -> dict[str, object]:
    return {ws[f"K{r}"].value: ws[f"L{r}"].value for r in range(29, 45) if ws[f"K{r}"].value}


def test_has_riser_defaults_to_services_and_can_be_split(project: Project) -> None:
    full = project.options[2]
    assert full.has_riser is True and full.includes_riser
    assert dataclasses.replace(full, has_riser=None).includes_riser is True
    assert dataclasses.replace(full, has_riser=None, has_services=False).includes_riser is False
    assert [is_riser_item(it) for it in project.breakdown.service_items] == [False, False, True]
    riser_only = dataclasses.replace(full, has_services=False, has_riser=True)
    assert [it.stt for it in project.service_items_of(riser_only)] == ["C3"]
    assert [it.stt for it in project.service_items_of(project.options[0])] == ["C1", "C2"]  # bản vẽ combine, không trục đứng
    assert [it.stt for it in project.service_items_of(project.options[1])] == ["C1", "C2", "C3"]
    assert [it.stt for it in project.service_items_of(dataclasses.replace(full, has_services=False, has_riser=False))] == []


def test_riser_only_option_builds_with_riser_row_shown_and_combine_rows_hidden(project: Project, tmp_path) -> None:
    """Phương án 3 đổi thành: không bản vẽ combine, có trục đứng — dòng, tỷ lệ, bảng diễn giải và ghi chú phải theo đúng hai cờ."""
    riser_only = dataclasses.replace(project.options[2], has_services=False, has_riser=True)
    changed = dataclasses.replace(project, options=(*project.options[:2], riser_only))
    wb = openpyxl.load_workbook(build_workbook(changed, tmp_path / "da1_riser.xlsx", default_logo_path()))
    ws = wb["Option 03"]
    ratios = _ratios(ws)
    assert ratios["Bản vẽ combine (1 = thuộc phương án; xung đột đã gồm sẵn)"] == 0 and ratios["Combine trục đứng (1 = thuộc phương án)"] == 1
    rows = {str(ws[f"B{r}"].value): r for r in range(13, ws.max_row + 1) if ws[f"B{r}"].value}
    drawing = [r for name, r in rows.items() if name.endswith("MEPF combine drawing submission")]
    assert len(drawing) == 23 and all(ws.row_dimensions[r].hidden for r in drawing)
    clash = [r for name, r in rows.items() if "MEPF clash detection" in name]
    assert len(clash) == 23 and not any(ws.row_dimensions[r].hidden for r in clash)  # xung đột đã gồm: vẫn hiện 0 đ
    riser = next(r for name, r in rows.items() if name.startswith("Combine trục đứng"))
    assert not ws.row_dimensions[riser].hidden
    texts = [str(c.value) for row in ws.iter_rows(max_col=9) for c in row if c.value is not None]
    assert NOTE_HIDDEN_DRAWING_CLASH_INCLUDED in texts and NOTE_HIDDEN_RISER not in texts
    breakdown = {wb["DIEN_GIAI_OP3"][f"A{r}"].value for r in range(5, 40)}
    assert "C3" in breakdown and "C1" not in breakdown and "C2" not in breakdown
    # phương án 1 và 2 (bản vẽ combine, không trục đứng) không đổi
    assert NOTE_HIDDEN_RISER in [str(c.value) for row in wb["Option 01"].iter_rows(max_col=9) for c in row if c.value is not None]


def test_hidden_notes_are_rewritten_for_the_client() -> None:
    """Bản gửi không được còn chữ "bỏ ẩn" hay tên dòng kỹ thuật; mỗi kiểu ghi chú ẩn có câu thay riêng."""
    for note, expected in (
        (NOTE_HIDDEN_RISER, "- Combine trục đứng chưa gồm trong phương án này, báo riêng khi có yêu cầu."),
        (NOTE_HIDDEN_SERVICES, "- Kiểm soát xung đột và bản vẽ combine MEPF không thuộc phương án này."),
        (NOTE_HIDDEN_DRAWING_CLASH_INCLUDED, "- Bản vẽ combine MEPF chưa gồm trong phương án này, báo riêng khi có yêu cầu."),
    ):
        assert rewrite_text(note) == expected
        assert "bỏ ẩn" not in str(rewrite_text(note))
