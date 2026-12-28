"""Publish a reviewed legend index and its linked IDs as one offline HTML file."""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import math
import struct
import sys
from collections import defaultdict
from contextlib import closing
from html import escape
from pathlib import Path

import openpyxl

STYLE = """
*{box-sizing:border-box}body{font:16px/1.55 'Segoe UI',Arial,sans-serif;margin:0;color:#0a2540;background:white}
main,header,nav{width:min(1160px,94vw);margin:auto}header{padding:34px 0 12px}
h1{line-height:1.15;font-size:clamp(27px,4vw,42px);margin:8px 0 15px;letter-spacing:-1px}
small,summary{color:#345674}summary{cursor:pointer;color:#0b4fd9;font-weight:600}
nav{display:flex;gap:10px;flex-wrap:wrap;padding:10px 0 18px}a{color:#0b4fd9;text-decoration:none}
nav a{padding:6px 15px;border:1px solid #c4d5f5;border-radius:7px;font-weight:600}
a:hover,summary:hover{text-decoration:underline}h2{margin-top:38px;border-top:2px solid #123a68;padding-top:15px}
table{border-collapse:collapse;width:100%;min-width:730px;text-align:left;font-variant-numeric:tabular-nums}
th,td{padding:9px 12px;border-bottom:1px solid #d7e1ec}th{background:#edf4ff;font-size:14px}
td:nth-child(n+4),th:nth-child(n+4){text-align:right}td:nth-child(2){width:34%}td:first-child{width:104px}
.mismatch{color:#963048;background:#fff4f7;font-weight:700}.frame{overflow-x:auto}.ref{margin:12px 0}
.badge{font-weight:bold;color:#0b4fd9;text-transform:uppercase;font-size:13px;letter-spacing:1.6px}
.symbol{height:64px;width:82px;background-repeat:no-repeat;background-color:white;border-radius:5px}
.codes{font:13px/1.7 Consolas,monospace;overflow-wrap:anywhere;max-height:140px;overflow-y:auto;margin:7px 0}
img{display:block;max-width:100%;height:auto}.callout{background:#f1f6fe;padding:14px 20px;border-left:3px solid #0b4fd9}
footer{padding:30px 0 50px;color:#43617b;font-size:14px}section{scroll-margin-top:12px}
@media print{nav{display:none}section{break-before:page}section:first-of-type{break-before:auto}.symbol{print-color-adjust:exact}}
"""


def format_specs(kind):
    k, temp = kind["k"], kind["temperature_c"]
    if k is None and temp is None:
        return "—"
    if any(type(v) not in (float, int) or not math.isfinite(v) or v <= 0 for v in (k, temp)):
        raise ValueError("Expected positive numeric K and temperature for a sprinkler")
    return f"K{k:g} · {temp:g}°C"


def render(index, folder, audit, output):
    manifest = json.loads(index.read_text(encoding="utf-8"))
    if manifest["version"] != 1 or output.exists() or output.suffix.lower() != ".html":
        raise ValueError("Expected index v1 and a new .html output")
    by_key = defaultdict(list)
    seen = set()
    with closing(openpyxl.load_workbook(audit, read_only=True, data_only=True)) as book:
        tab, = [s for s in book.sheetnames if s.endswith(" ID") and s[:-3].isdigit()]
        for row in book[tab].iter_rows(min_row=5, values_only=True):
            if not row[0] or row[6] == "Khác":
                continue
            eid = int(row[0])
            if eid in seen:
                raise ValueError(f"Duplicate audit ID {eid}")
            seen.add(eid)
            by_key[row[2], row[7]].append(eid)
    sections, nav, styles = [], [], []
    all_ids, totals = set(), [0, 0]
    entry_count = 0
    for i, sheet in enumerate(manifest["sheets"]):
        name, level = sheet["sheet"], escape(sheet["level"])
        nav.append(f'<a href="#s{i}">{level}</a>')
        path = (folder / sheet["png"]).resolve()
        if path.parent != folder.resolve():
            raise ValueError("Legend must be a file in the provided folder")
        data = path.read_bytes()
        if data[:8] != b"\x89PNG\r\n\x1a\n":
            raise ValueError(path)
        width, height = struct.unpack(">II", data[16:24])
        fingerprint = hashlib.sha256(data).hexdigest()
        if fingerprint != sheet["sha256"]:
            raise ValueError(f"Legend image differs from reviewed revision {name}")
        png = "data:image/png;base64," + base64.b64encode(data).decode("ascii")
        styles.append(f".s{i}{{background-image:url({png})}}")
        table = []
        for pos, row in enumerate(sheet["rows"], 1):
            entry_count += 1
            kind = manifest["types"][row["kind"]]
            text, count = escape(kind["label"]), int(row["qty"])
            x, y, w, h = row["symbolBox"]
            if min(x, y) < 0 or min(w, h) <= 0 or x + w > width or y + h > height:
                raise ValueError(f"Invalid symbol box at {name} #{pos}")
            scale = min(82 / w, 64 / h)
            # Fit the source cell and clip its exact bounds, preserving the original legend pixels.
            style = (f"width:{w*scale:.2f}px;height:{h*scale:.2f}px;margin:auto;"
                     f"background-size:{width*scale:.2f}px {height*scale:.2f}px;"
                     f"background-position:{-x*scale:.2f}px {-y*scale:.2f}px")
            image = f'<div role="img" aria-label="{text}" class="symbol s{i}" style="{style}"></div>'
            specs = format_specs(kind)
            model, delta, cls, detail = "—", "—", "", ""
            if kind["group"]:
                matching = by_key[name, kind["group"]]
                if all_ids.intersection(matching):
                    raise ValueError(f"IDs matched twice in {name}")
                all_ids.update(matching)
                totals[0] += count
                totals[1] += len(matching)
                model = str(len(matching))
                diff = len(matching) - count
                delta, cls = (f"{diff:+d}", "mismatch") if diff else ("0", "")
                if matching:
                    values = ", ".join(map(str, matching))
                    detail = f'<details><summary>{model} ID theo nhóm mặt bằng</summary><div class="codes">{values}</div></details>'
            table.append(f'<tr><td>{image}</td><td><b>{text}</b><br><small>Dòng {pos}</small>{detail}</td>'
                         f'<td>{specs}</td><td>{count}</td><td>{model}</td><td class="{cls}">{delta}</td></tr>')
        source = (f'<details class="ref"><summary>Xem ảnh gốc và nguồn · {escape(name)}</summary>'
                  f'<img src="{png}" loading="lazy" alt="Bảng thiết bị {level}">'
                  f'<small>{escape(path.name)} · SHA-256 {fingerprint}</small></details>')
        sections.append(f'<section id="s{i}"><h2>{level} &nbsp;·&nbsp; {escape(name)}</h2><div class="frame"><table>'
                        '<thead><tr><th>Ký hiệu</th><th>Thiết bị</th><th>Chú giải</th><th>Số ghi</th>'
                        '<th>ID Revit</th><th>Chênh</th></tr></thead><tbody>' + "".join(table)
                        + '</tbody></table></div>' + source + '<a href="#top">↑ Về đầu trang</a></section>')
    covered = {s["sheet"] for s in manifest["sheets"]}
    expected = {eid for (sheet, _), group in by_key.items() if sheet in covered for eid in group}
    if expected != all_ids:
        raise ValueError(f"Unmapped model IDs on selected sheets: {len(expected - all_ids)}")
    project = escape(manifest["project"])
    summary = (f'{len(sections)} tờ có ảnh nguồn · {entry_count} dòng thiết bị · '
               f'{totals[1]:,} ID sprinkler trên tờ chính · {totals[0]:,} đầu ghi trong chú giải').replace(",", ".")
    html = (f'<!doctype html><html lang="vi"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'; img-src data:">'
            f'<title>{project} · Ký hiệu thiết bị</title><style>{STYLE}{"".join(styles)}</style>'
            f'<header id="top"><div class="badge">{project} / Phòng cháy chữa cháy</div>'
            f'<h1>Ký hiệu và khối lượng thiết bị</h1><b>{summary}</b></header><nav>{"".join(nav)}</nav><main>'
            '<div class="callout">Hình ký hiệu hiển thị trực tiếp từ ảnh chú giải Revit. Dòng thiết bị và vùng ảnh đã được đọc, '
            'đánh dấu và đối chiếu theo nhóm mặt bằng. K và nhiệt độ thuộc chú giải. Chênh bằng số ID trừ số ghi. '
            'Dấu — là chưa đối chiếu. Tờ dưới dầm được tính riêng. Nhãn dưới ống gió chưa xác định hệ hút khói.</div>'
            + "".join(sections) +
            '<footer>Phạm vi chỉ gồm các tờ có ảnh nguồn đã kiểm. Số bình trong bảng thiết bị là dòng bình rời. '
            'Không cộng lại bình ghi trong cấu hình tủ. Nhóm ID dùng để tra cứu mô hình, chưa ghép từng handle DWG.</footer></main></html>')
    with output.open("x", encoding="utf-8") as stream:
        stream.write(html)
    print(summary)


if __name__ == "__main__":
    sys.stdout.reconfigure(errors="backslashreplace")
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("index", "folder", "audit", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    render(**vars(parser.parse_args()))
