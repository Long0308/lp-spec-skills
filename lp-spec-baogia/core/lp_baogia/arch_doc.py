# -*- coding: utf-8 -*-
"""Sinh tài liệu kiến trúc của skill TỪ CHÍNH MÃ: bảng module lõi, bảng lệnh, pipeline, dataflow giữa các bước
và sheet nào đọc sheet nào trong file Excel. Tài liệu viết tay giữ các khối đánh dấu; cổng so khối với mã."""
from __future__ import annotations

import ast
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Mapping, Sequence

from openpyxl import load_workbook

from .workflow import StepDef

BLOCK = "<!-- tu-dong:{name} -->\n{body}\n<!-- /tu-dong:{name} -->"
BLOCK_PATTERN = r"<!-- tu-dong:{name} -->\n(?:.*?\n)?<!-- /tu-dong:{name} -->"  # khối rỗng (chưa sinh lần nào) cũng nhận
PUBLIC_LIMIT = 6
SHEET_REFERENCE = re.compile(r"(?:'([^'\[\]]+)'|([A-Za-z_][A-Za-z0-9_]*))!")
INPUT_LABELS = (
    ("tree:", "gói hồ sơ bản vẽ (`--ho-so`)"),
    ("jsonpaths:", "các tệp Excel nguồn khai trong `du_an/<mã>_nguon.json`"),
    ("envfile:", "logo khác nếu đặt biến môi trường"),
)


@dataclass(frozen=True)
class ModuleInfo:
    path: str
    summary: str
    lines: int
    public: tuple[str, ...]


@dataclass(frozen=True)
class StepInfo:
    index: int
    step_id: str
    title: str
    command: str
    needs: tuple[str, ...]
    reads: tuple[str, ...]
    writes: tuple[str, ...]
    passes_when: tuple[str, ...]
    blocked_when: tuple[str, ...]
    optional: bool


def _summary(docstring: str | None) -> str:
    """Câu đầu của docstring, gộp các dòng bị ngắt; không có thì ghi rõ là chưa có."""
    if not docstring:
        return "(chưa có mô tả)"
    first = " ".join(line.strip() for line in docstring.strip().split("\n\n")[0].splitlines())
    return first.split(". ")[0].rstrip(".").replace("|", "/")


def collect_modules(root: Path, relative: str) -> tuple[ModuleInfo, ...]:
    """Mọi tệp .py dưới `root/relative`: mô tả, số dòng, tên công khai (hàm, lớp không bắt đầu bằng gạch dưới)."""
    found: list[ModuleInfo] = []
    for path in sorted((root / relative).rglob("*.py")):
        if "__pycache__" in path.parts:
            continue
        source = path.read_text(encoding="utf-8")
        tree = ast.parse(source)
        public = tuple(node.name for node in tree.body
                       if isinstance(node, (ast.FunctionDef, ast.ClassDef)) and not node.name.startswith("_"))
        found.append(ModuleInfo(path.relative_to(root).as_posix(), _summary(ast.get_docstring(tree)), len(source.splitlines()), public))
    return tuple(found)


def _placeholders(text: str) -> str:
    return text.replace("{code}", "<mã>").replace("{run}/", "").replace("{run}", "").replace("{skill}/", "").replace("{option}", "<phương án>")


def _read_label(item: str) -> str | None:
    """Đổi một khai báo đầu vào của bước thành chữ đọc được; mã lõi và chính script của bước thì bỏ (bước nào cũng có)."""
    for prefix, label in INPUT_LABELS:
        if item.startswith(prefix):
            return label
    kind, _, value = item.partition(":")
    if kind == "outfile":
        return f"đầu ra của bước `{value}`"
    if "core/lp_baogia" in value or value.startswith("scripts/"):
        return None
    return f"`{_placeholders(value)}`"


def collect_steps(steps: Sequence[StepDef]) -> tuple[StepInfo, ...]:
    infos: list[StepInfo] = []
    for index, step in enumerate(steps, start=1):
        command = next((_placeholders(a) for a in step.argv if a.endswith((".py", ".ps1", ".js"))), step.argv[0])
        reads = tuple(dict.fromkeys(label for label in map(_read_label, step.inputs) if label))
        writes = tuple(f"`{_placeholders(o)}`" for o in step.outputs)
        blocked = tuple(reason for _, reason in step.blocked_exit_codes) + (("chưa khai gói hồ sơ",) if step.needs_dossier else ())
        infos.append(StepInfo(index, step.step_id, step.title, command, tuple(step.needs), reads, writes,
                              tuple(step.must_match), blocked, step.optional))
    return tuple(infos)


def sheet_links(xlsx_path: Path) -> dict[str, tuple[str, ...]]:
    """Với mỗi sheet của file: các sheet KHÁC mà công thức của nó đọc (đọc công thức, không cần Excel tính lại)."""
    workbook = load_workbook(xlsx_path, data_only=False)
    names = set(workbook.sheetnames)
    links: dict[str, tuple[str, ...]] = {}
    for sheet in workbook.worksheets:
        seen: set[str] = set()
        for row in sheet.iter_rows():
            for cell in row:
                if isinstance(cell.value, str) and cell.value.startswith("="):
                    for quoted, plain in SHEET_REFERENCE.findall(cell.value):
                        seen.add(quoted or plain)
        links[sheet.title] = tuple(name for name in workbook.sheetnames if name in seen & names and name != sheet.title)
    return links


def _row(cells: Iterable[str]) -> str:
    return "| " + " | ".join(cells) + " |"


def render_modules(modules: Sequence[ModuleInfo]) -> str:
    lines = [_row(("Tệp", "Dòng", "Làm gì", "Hàm, lớp công khai")), "|---|---:|---|---|"]
    for module in modules:
        shown = ", ".join(f"`{name}`" for name in module.public[:PUBLIC_LIMIT])
        more = f" … (+{len(module.public) - PUBLIC_LIMIT})" if len(module.public) > PUBLIC_LIMIT else ""
        lines.append(_row((f"`{module.path}`", str(module.lines), module.summary, (shown + more) or "—")))
    lines.append(_row((f"**{len(modules)} tệp**", f"**{sum(m.lines for m in modules)}**", "", "")))
    return "\n".join(lines)


def render_pipeline(steps: Sequence[StepInfo]) -> str:
    lines = [_row(("#", "Bước", "Việc", "Lệnh", "Chạy sau bước", "Đạt khi đầu ra có", "Bị chặn (không đỏ) khi")), "|---:|---|---|---|---|---|---|"]
    for step in steps:
        title = step.title + (" *(tuỳ chọn: hỏng thì bỏ qua)*" if step.optional else "")
        lines.append(_row((str(step.index), f"`{step.step_id}`", title, f"`{step.command}`", ", ".join(f"`{n}`" for n in step.needs) or "—",
                           ", ".join(f"`{m}`" for m in step.passes_when) or "mã thoát 0", "; ".join(step.blocked_when) or "—")))
    return "\n".join(lines)


def render_dataflow(steps: Sequence[StepInfo]) -> str:
    lines = [_row(("Bước", "Đọc (ngoài mã lõi và script của chính nó)", "Ghi vào thư mục làm việc")), "|---|---|---|"]
    for step in steps:
        lines.append(_row((f"`{step.step_id}`", "; ".join(step.reads) or "—", "; ".join(step.writes) or "—")))
    return "\n".join(lines)


def render_sheets(links: Mapping[str, Sequence[str]]) -> str:
    lines = [_row(("Sheet", "Công thức của nó đọc các sheet", "Được các sheet đọc")), "|---|---|---|"]
    for name, reads in links.items():
        readers = [other for other, targets in links.items() if name in targets]
        lines.append(_row((f"`{name}`", ", ".join(f"`{r}`" for r in reads) or "— (chỉ có ô nhập và chữ)", ", ".join(f"`{r}`" for r in readers) or "—")))
    return "\n".join(lines)


def refresh_markdown(text: str, blocks: Mapping[str, str]) -> str:
    """Thay nội dung từng khối đánh dấu bằng bản sinh từ mã. Thiếu khối nào trong tài liệu thì báo lỗi, không tự chèn."""
    for name, body in blocks.items():
        pattern = re.compile(BLOCK_PATTERN.format(name=re.escape(name)), re.DOTALL)
        if len(pattern.findall(text)) != 1:
            raise ValueError(f"Tài liệu phải có đúng một khối đánh dấu tu-dong:{name}.")
        text = pattern.sub(lambda _m, n=name, b=body: BLOCK.format(name=n, body=b), text)
    return text


def stale_blocks(text: str, blocks: Mapping[str, str]) -> tuple[str, ...]:
    """Tên các khối trong tài liệu đang khác bản sinh từ mã (hoặc không có)."""
    return tuple(name for name, body in blocks.items() if BLOCK.format(name=name, body=body) not in text)
