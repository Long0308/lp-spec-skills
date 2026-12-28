# -*- coding: utf-8 -*-
"""Luật rút từ sửa tay (rules.py): mỗi luật Excel có một ca đạt trên file DA1 dựng ra thư mục
tạm và một ca cố ý phá đúng luật đó trên bản sao — luật đó phải ĐỎ và CHỈ luật đó đổi trạng thái.

S11 (một danh sách loại trừ): TONG_HOP chỉ dẫn sang DIEU_KIEN; ca phá chép lại danh sách vào TONG_HOP."""
from __future__ import annotations

import shutil
from copy import copy
from pathlib import Path
from typing import Callable

import openpyxl
import pytest
from openpyxl.workbook.workbook import Workbook

from lp_baogia import build_workbook, default_logo_path, load_project
from lp_baogia.rules import EXCLUSION_SIGNATURE, CheckContext, RuleResult, rule_ids, run_rules

EXCEL_RULES = ("S1", "S2", "S3", "S4", "S5", "S6", "S10", "S11", "S12", "S13", "S14", "S15", "S16", "S17", "S18", "S19", "S20", "S21", "S22")
CODE_RULES = ("S7", "S8")


@pytest.fixture(scope="module")
def built(tmp_path_factory: pytest.TempPathFactory) -> Path:
    out = tmp_path_factory.mktemp("luat") / "DA1_luat.xlsx"
    return build_workbook(load_project("da1"), out, default_logo_path())


@pytest.fixture(scope="module")
def baseline(built: Path, skill_root: Path) -> dict[str, RuleResult]:
    return {r.rule_id: r for r in run_rules(CheckContext(built, skill_root))}


def _statuses(results: list[RuleResult]) -> dict[str, bool | None]:
    return {r.rule_id: r.passed for r in results}


def _mutate(src: Path, dst: Path, fn: Callable[[Workbook], None]) -> Path:
    wb = openpyxl.load_workbook(src)
    fn(wb)
    wb.save(dst)
    return dst


def _payment_line(ws, no: int) -> int:
    for r in range(1, ws.max_row + 1):
        g = ws[f"G{r}"].value
        if isinstance(g, str) and g.startswith(f"{no}.   "):
            return r
    raise AssertionError(f"không thấy dòng ({no})")


def _row_with_prefix(ws, col: str, prefix: str) -> int:
    for r in range(1, ws.max_row + 1):
        v = ws[f"{col}{r}"].value
        if isinstance(v, str) and v.startswith(prefix):
            return r
    raise AssertionError(f"không thấy ô {col} bắt đầu bằng {prefix!r}")


def _copy_exclusion_list(wb: Workbook) -> None:
    """Chép lại danh sách loại trừ vào TONG_HOP (ca phá của S11: hai nơi cùng liệt kê)."""
    wb["TONG_HOP"]["B60"] = "Loại trừ chung: " + EXCLUSION_SIGNATURE + "; nội thất rời"


BREAKERS: dict[str, Callable[[Workbook], None]] = {
    "S1": lambda wb: wb["Option 01"].__setitem__("B11", "PHAM VI"),
    "S2": lambda wb: wb["Option 02"]._images.clear(),
    "S3": lambda wb: wb["Option 03"].__setitem__("H20", 123456),
    "S4": lambda wb: wb["DON_GIA"].__setitem__("C5", "=2500"),
    "S5": lambda wb: wb["THANH_TOAN"].__setitem__(f"N{_payment_line(wb['THANH_TOAN'], 8)}", f"=N{_payment_line(wb['THANH_TOAN'], 3)}+N{_payment_line(wb['THANH_TOAN'], 5)}"),
    "S6": lambda wb: wb.remove(wb["CHI_TIET_KHU_VUC"]),
    "S10": lambda wb: wb["DON_GIA"].__setitem__("F7", "Anh đã nêu"),
    "S11": _copy_exclusion_list,
    "S12": lambda wb: wb["DON_GIA"].__setitem__(f"F{_row_with_prefix(wb['DON_GIA'], 'A', 'TD')}", "Anh đã nêu"),
    "S13": lambda wb: wb["DIEU_KIEN"].__setitem__("A20", "Thanh toán: [tạm ứng %]"),
    "S14": lambda wb: wb["LO_TRINH"].__setitem__("J5", '=IF(OR(I5="",G5=""),"",WORKDAY(I5,G5-1))'),
    # (7) thành công thức như bản cũ (trước T25) — đúng form Bill thì (7) phải là ô nhập
    "S15": lambda wb: wb["THANH_TOAN"].__setitem__(f"N{_payment_line(wb['THANH_TOAN'], 7)}", f"=N{_payment_line(wb['THANH_TOAN'], 6)}"),
    "S16": lambda wb: wb["DON_GIA"].__setitem__(f"C{_row_with_prefix(wb['DON_GIA'], 'A', 'VAT')}", 8),
    "S17": lambda wb: wb["THANH_TOAN"].__setitem__(f"N{_row_with_prefix(wb['THANH_TOAN'], 'G', 'Kiểm 5')}", "Hợp lệ"),
    "S18": lambda wb: wb["DON_GIA"].__setitem__(f"C{_row_with_prefix(wb['DON_GIA'], 'B', 'Kiểm:')}", "=ROUND(C11-13000,0)"),
    "S19": lambda wb: wb["THONG_BAO_TT"].__setitem__("A24", "Ghi chú:"),
    # Kiểm thuế suất chỉ bắt số âm: mất chặn trên VAT_MAX và câu 'Chờ chốt' (không có số gõ cứng để S18 vẫn xanh)
    "S20": lambda wb: wb["DON_GIA"].__setitem__(f"C{_row_with_prefix(wb['DON_GIA'], 'B', 'Kiểm thuế suất')}", f'=IF(DON_GIA!$C${_row_with_prefix(wb["DON_GIA"], "A", "VAT")}<0,"LỆCH: thuế suất âm","Hợp lệ")'),
    # Kiểm đơn giá chỉ bắt số âm: ô trống hay 0 lọt
    "S21": lambda wb: wb["DON_GIA"].__setitem__(f"C{_row_with_prefix(wb['DON_GIA'], 'B', 'Kiểm đơn giá')}",
                                                '=IF(MIN(C5:C25)<0,"LỆCH: có đơn giá bắt buộc trống, bằng 0 hoặc âm","Hợp lệ")'),
    # một ô nhập mới không khai loại: cổng thử sai sẽ không biết tới nó
    "S22": lambda wb: setattr(wb["TONG_HOP"]["H2"], "fill", copy(wb["DON_GIA"]["C5"].fill)),
}


def test_all_rules_have_an_id_and_run(built: Path, skill_root: Path, baseline: dict[str, RuleResult]) -> None:
    assert set(baseline) == set(rule_ids()) == set(EXCEL_RULES) | set(CODE_RULES) | {"S9"}
    assert baseline["S9"].passed is None  # luật quy trình: không đo bằng máy


@pytest.mark.parametrize("rule_id", EXCEL_RULES)
def test_excel_rule_passes_on_built_da1(rule_id: str, baseline: dict[str, RuleResult]) -> None:
    assert baseline[rule_id].passed is True, baseline[rule_id]


@pytest.mark.parametrize("rule_id", sorted(BREAKERS))
def test_breaking_one_rule_turns_only_that_rule_red(rule_id: str, built: Path, skill_root: Path, tmp_path: Path, baseline: dict[str, RuleResult]) -> None:
    broken = _mutate(built, tmp_path / f"pha_{rule_id}.xlsx", BREAKERS[rule_id])
    after = _statuses(run_rules(CheckContext(broken, skill_root)))
    before = _statuses(list(baseline.values()))
    changed = sorted(k for k in before if before[k] != after[k])
    assert after[rule_id] is False
    assert changed == [rule_id], f"đổi trạng thái: {changed}"


# Tệp do core này sở hữu; tệp của agent khác trong scripts/ được kiểm bằng kiem_luat.py trên cả cây, không trong test này.
OWNED_SCRIPTS = ("lap_bao_gia.py", "kiem_bao_gia.py", "quet_ho_so.py", "xuat_web.py", "kiem_luat.py", "kiem_nhap_sai.py")
OWNED_CORE = ("__init__.py", "builder.py", "context.py", "drawings.py", "gate.py", "names.py", "payment_logic.py", "project.py", "rules.py",
              "styles.py", "web_export.py", "bad_input.py", "shape.py", "input_kinds.py")  # T37: thêm shape.py, input_kinds.py (rules.py và context.py nhập chúng)


def _copy_code_tree(skill_root: Path, dst: Path) -> Path:
    """Bản sao cây mã chỉ gồm tệp core này sở hữu (core, sheets, du_an, scripts riêng, references, assets, README)."""
    core_src = skill_root / "core" / "lp_baogia"
    core_dst = dst / "core" / "lp_baogia"
    core_dst.mkdir(parents=True)
    for name in OWNED_CORE:
        shutil.copy(core_src / name, core_dst / name)
    shutil.copytree(core_src / "sheets", core_dst / "sheets", ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copytree(skill_root / "du_an", dst / "du_an", ignore=shutil.ignore_patterns("__pycache__", "*.json"))
    (dst / "scripts").mkdir()
    for name in OWNED_SCRIPTS:
        shutil.copy(skill_root / "scripts" / name, dst / "scripts" / name)
    shutil.copytree(skill_root / "references", dst / "references")
    shutil.copytree(skill_root / "assets", dst / "assets")
    shutil.copy(skill_root / "README.md", dst / "README.md")
    return dst


def test_code_rules_pass_on_owned_tree(skill_root: Path, tmp_path: Path, baseline: dict[str, RuleResult]) -> None:
    assert baseline["S8"].passed is True, baseline["S8"]
    tree = _copy_code_tree(skill_root, tmp_path / "skill_so_huu")
    res = {r.rule_id: r for r in run_rules(CheckContext(None, tree), only=CODE_RULES)}
    for rule_id in CODE_RULES:
        assert res[rule_id].passed is True, res[rule_id]


def test_s8_red_without_readme(skill_root: Path, tmp_path: Path) -> None:
    tree = _copy_code_tree(skill_root, tmp_path / "skill_s8")
    (tree / "README.md").unlink()
    res = {r.rule_id: r for r in run_rules(CheckContext(None, tree), only=("S7", "S8"))}
    assert res["S8"].passed is False and res["S7"].passed is True


def test_s7_red_with_module_level_code(skill_root: Path, tmp_path: Path) -> None:
    tree = _copy_code_tree(skill_root, tmp_path / "skill_s7")
    target = tree / "core" / "lp_baogia" / "styles.py"
    target.write_text(target.read_text(encoding="utf-8") + '\nprint("chay o muc module")\n', encoding="utf-8")
    res = {r.rule_id: r for r in run_rules(CheckContext(None, tree), only=("S7", "S8"))}
    assert res["S7"].passed is False and res["S8"].passed is True
    assert any("styles.py" in d for d in res["S7"].detail)
