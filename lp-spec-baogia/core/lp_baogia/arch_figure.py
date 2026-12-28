# -*- coding: utf-8 -*-
"""Trang hình kiến trúc của skill (HTML nền trắng, SVG nội tuyến) vẽ từ số liệu thật do arch_doc thu được:
sơ đồ các tầng, sơ đồ pipeline theo quan hệ "chạy sau bước" và bảng sheet nào đọc sheet nào."""
from __future__ import annotations

from html import escape
from typing import Mapping, Sequence

from .arch_doc import ModuleInfo, StepInfo

INK, MUTED, ACCENT, PAPER, GOOD = "#0A2540", "#5C6795", "#0B4FD9", "#F7FAFD", "#3E8914"
BOX_W, BOX_H, COL_GAP, ROW_GAP, MARGIN = 176, 66, 36, 18, 20
WRAP = 27
STYLE = f"""
  :root {{ --ink: {INK}; --muted: {MUTED}; --accent: {ACCENT}; --paper: {PAPER}; }}
  body {{ margin: 0; background: #FFFFFF; color: var(--ink); font: 15px/1.5 "Segoe UI", Arial, sans-serif; }}
  main {{ max-width: 1280px; margin: 0 auto; padding: 28px 24px 56px; }}
  h1 {{ font-size: 24px; margin: 0 0 4px; }} h2 {{ font-size: 18px; margin: 34px 0 6px; }}
  p {{ margin: 6px 0; }} .muted {{ color: var(--muted); }}
  figure {{ margin: 12px 0 0; padding: 14px; border: 1px solid #D5DEEA; border-radius: 10px; background: var(--paper); overflow-x: auto; }}
  svg {{ display: block; min-width: 900px; width: 100%; height: auto; }}
  table {{ border-collapse: collapse; width: 100%; font-size: 13.5px; }}
  th, td {{ border: 1px solid #D5DEEA; padding: 6px 9px; text-align: left; vertical-align: top; }}
  th {{ background: var(--paper); }} code {{ font: 13px Consolas, monospace; }}
"""


def _thousands(number: int) -> str:
    return f"{number:,}".replace(",", ".")


def _wrap(text: str, width: int = WRAP) -> list[str]:
    lines: list[str] = []
    current = ""
    for word in text.split():
        if current and len(current) + 1 + len(word) > width:
            lines.append(current)
            current = word
        else:
            current = f"{current} {word}".strip()
    return (lines + [current])[:2] if current else lines[:2]


def _levels(steps: Sequence[StepInfo]) -> dict[str, int]:
    """Cột của mỗi bước = độ dài chuỗi "chạy sau bước" dài nhất dẫn tới nó."""
    level: dict[str, int] = {}
    for step in steps:  # các bước đã xếp theo thứ tự chạy nên bước cần luôn đứng trước
        level[step.step_id] = 1 + max((level[n] for n in step.needs), default=-1)
    return level


def _positions(steps: Sequence[StepInfo]) -> dict[str, tuple[int, int]]:
    level = _levels(steps)
    used: dict[int, int] = {}
    place: dict[str, tuple[int, int]] = {}
    for step in steps:
        column = level[step.step_id]
        row = used.get(column, 0)
        used[column] = row + 1
        place[step.step_id] = (MARGIN + column * (BOX_W + COL_GAP), MARGIN + row * (BOX_H + ROW_GAP))
    return place


def _step_box(step: StepInfo, x: int, y: int) -> str:
    dash = ' stroke-dasharray="6 4"' if step.optional else ""
    fill = "#FFFFFF" if not step.blocked_when else "#EEF3FB"
    parts = [f'<rect x="{x}" y="{y}" width="{BOX_W}" height="{BOX_H}" rx="8" fill="{fill}" stroke="{ACCENT}" stroke-width="1.6"{dash}/>',
             f'<text x="{x + 10}" y="{y + 20}" font-size="13" font-weight="700" fill="{INK}">{step.index}. {escape(step.step_id)}</text>']
    for k, line in enumerate(_wrap(step.title)):
        parts.append(f'<text x="{x + 10}" y="{y + 37 + k * 14}" font-size="11" fill="{MUTED}">{escape(line)}</text>')
    return "".join(parts)


def pipeline_svg(steps: Sequence[StepInfo]) -> str:
    place = _positions(steps)
    width = max(x for x, _ in place.values()) + BOX_W + MARGIN
    height = max(y for _, y in place.values()) + BOX_H + MARGIN + 26
    parts = [f'<svg viewBox="0 0 {width} {height}" role="img" aria-label="Pipeline {len(steps)} bước">',
             f'<defs><marker id="mui" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto">'
             f'<path d="M0 0 L10 5 L0 10 z" fill="{ACCENT}"/></marker></defs>']
    for step in steps:
        x, y = place[step.step_id]
        for need in step.needs:
            nx, ny = place[need]
            x1, y1, x2, y2 = nx + BOX_W, ny + BOX_H // 2, x, y + BOX_H // 2
            mid = (x1 + x2) // 2
            parts.append(f'<path d="M{x1} {y1} C{mid} {y1} {mid} {y2} {x2 - 2} {y2}" fill="none" stroke="{ACCENT}" stroke-width="1.4" marker-end="url(#mui)"/>')
    parts.extend(_step_box(step, *place[step.step_id]) for step in steps)
    note = "Mũi tên: bước sau chỉ chạy khi bước trước xanh. Viền đứt: bước tuỳ chọn. Nền xanh nhạt: bước có thể bị chặn vì thiếu dữ liệu (không tính là hỏng)."
    parts.append(f'<text x="{MARGIN}" y="{height - 10}" font-size="11.5" fill="{MUTED}">{escape(note)}</text></svg>')
    return "".join(parts)


def layers_svg(columns: Sequence[tuple[str, str, Sequence[str]]]) -> str:
    """Mỗi cột: (tên tầng, dòng phụ có số đếm, các dòng nội dung). Vẽ các cột nối nhau bằng mũi tên trái sang phải."""
    col_w, gap, top = 228, 26, 20
    rows = max(len(items) for _, _, items in columns)
    height = top + 58 + rows * 18 + 24
    width = MARGIN * 2 + len(columns) * col_w + (len(columns) - 1) * gap
    parts = [f'<svg viewBox="0 0 {width} {height}" role="img" aria-label="Các tầng của skill">',
             f'<defs><marker id="mui2" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="8" markerHeight="8" orient="auto">'
             f'<path d="M0 0 L10 5 L0 10 z" fill="{ACCENT}"/></marker></defs>']
    for k, (name, counted, items) in enumerate(columns):
        x = MARGIN + k * (col_w + gap)
        parts.append(f'<rect x="{x}" y="{top}" width="{col_w}" height="{height - top - 14}" rx="10" fill="#FFFFFF" stroke="{ACCENT}" stroke-width="1.6"/>')
        parts.append(f'<text x="{x + 12}" y="{top + 24}" font-size="14" font-weight="700" fill="{INK}">{escape(name)}</text>')
        parts.append(f'<text x="{x + 12}" y="{top + 42}" font-size="11.5" fill="{GOOD}">{escape(counted)}</text>')
        for row, item in enumerate(items):
            parts.append(f'<text x="{x + 12}" y="{top + 66 + row * 18}" font-size="12" fill="{MUTED}">{escape(item)}</text>')
        if k:
            y = top + (height - top - 14) // 2
            parts.append(f'<path d="M{x - gap + 3} {y} L{x - 3} {y}" stroke="{ACCENT}" stroke-width="1.8" marker-end="url(#mui2)"/>')
    parts.append("</svg>")
    return "".join(parts)


def _sheet_table(links: Mapping[str, Sequence[str]]) -> str:
    rows = []
    for name, reads in links.items():
        readers = [other for other, targets in links.items() if name in targets]
        rows.append(f"<tr><td><code>{escape(name)}</code></td><td>{escape(', '.join(reads)) or '— (chỉ có ô nhập và chữ)'}</td>"
                    f"<td>{escape(', '.join(readers)) or '—'}</td></tr>")
    return ("<table><thead><tr><th>Sheet</th><th>Công thức của nó đọc các sheet</th><th>Được các sheet đọc</th></tr></thead><tbody>"
            + "".join(rows) + "</tbody></table>")


def render_page(title: str, columns: Sequence[tuple[str, str, Sequence[str]]], steps: Sequence[StepInfo],
                links: Mapping[str, Sequence[str]], modules: Sequence[ModuleInfo]) -> str:
    """Trang HTML một tệp, nền trắng, không tải gì từ ngoài."""
    lines_total = sum(m.lines for m in modules)
    return (f'<!DOCTYPE html>\n<html lang="vi">\n<head>\n<meta charset="utf-8">\n<meta name="viewport" content="width=device-width, initial-scale=1">\n'
            f"<title>{escape(title)}</title>\n<style>{STYLE}</style>\n</head>\n<body>\n<main>\n"
            f"<h1>{escape(title)}</h1>\n"
            f'<p class="muted">Hình vẽ từ mã: {len(modules)} tệp lõi ({_thousands(lines_total)} dòng), {len(steps)} bước pipeline, {len(links)} sheet. '
            f"Sinh bằng <code>scripts/ve_kien_truc.py</code>; sửa mã rồi chạy lại, đừng sửa tay trang này.</p>\n"
            f"<h2>1. Các tầng: dữ liệu đi từ trái sang phải</h2>\n<figure>{layers_svg(columns)}</figure>\n"
            f"<h2>2. Pipeline của <code>chay_workflow.py</code></h2>\n<figure>{pipeline_svg(steps)}</figure>\n"
            f"<h2>3. Trong file Excel: sheet nào đọc sheet nào</h2>\n"
            f'<p class="muted">Lấy từ công thức của bản dựng. Đổi một ô nhập ở một sheet thì các sheet ghi ở cột “Được các sheet đọc” của dòng đó tính lại.</p>\n'
            f"{_sheet_table(links)}\n</main>\n</body>\n</html>\n")


def default_columns(project_files: int, modules: Sequence[ModuleInfo], script_count: int, step_count: int) -> tuple[tuple[str, str, tuple[str, ...]], ...]:
    """Năm cột của sơ đồ tầng, số đếm lấy từ cây thư mục thật."""
    return (
        ("Nguồn", "chỉ đọc, không sửa", ("Excel báo giá, hợp đồng cũ", "Gói hồ sơ bản vẽ (PDF, DWG)", "Sổ tay BIM (trích dẫn)", "Logo thương hiệu")),
        ("Số liệu dự án · du_an/", f"{project_files} tệp", ("<mã>.py: mọi số và câu chữ", "<mã>_nguon.json: Excel nguồn", "<mã>_kich_ban.json: số tính tay",
                                                             "<mã>_nhan_luc.json, _can_chinh.json")),
        ("Lõi · core/lp_baogia", f"{len(modules)} tệp, {_thousands(sum(m.lines for m in modules))} dòng", ("Dựng Excel công thức sống", "Cổng G1–G6, luật, thử sai",
                                                                                                  "Thanh toán, lộ trình, xếp lịch", "Trích nguồn, bản gửi, web")),
        ("Lệnh · scripts/", f"{script_count} lệnh, chuỗi {step_count} bước", ("chay_workflow.py chạy cả chuỗi", "Mỗi lệnh gọi một hàm lõi",
                                                                                  "tinh_lai.ps1 mở Excel tính lại", "Mã thoát 0 · 1 · 2 có nghĩa")),
        ("Kết quả", "trong thư mục làm việc", ("Excel bản nội bộ", "Bản gửi chủ đầu tư", "Trang web, bản một tệp", "Lịch, khung BEP, log cổng")),
    )
