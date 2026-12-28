# -*- coding: utf-8 -*-
"""Quét một gói hồ sơ bản vẽ thành sổ đăng ký (dict → JSON + Markdown).

Mỗi thư mục con cấp 1 là một bộ môn. Với từng bộ môn: đếm PDF (số trang), DWG, RVT,
tệp khác; lấy mã tờ từ tên DWG (vd PD-101, BMS-201, dải BMS-001~003,101~105) và tìm
cùng họ mã trong chữ của PDF; báo mã có trong PDF mà thiếu DWG và ngược lại.
Chỉ đọc; không sửa gói hồ sơ. Khoá trong dict giữ tiếng Việt vì là định dạng
đầu ra đã có người dùng (so_dang_ky.json)."""
from __future__ import annotations

import datetime
import json
import os
import re
from pathlib import Path
from typing import Any

CODE_RE = re.compile(r"([A-Z]{2,6})-(\d{3})(?!\d)")
RANGE_RE = re.compile(r"([A-Z]{2,6})-((?:\d{3}(?:~\d{3})?)(?:,\d{3}(?:~\d{3})?)+|\d{3}~\d{3})")
JSON_NAME = "so_dang_ky.json"
MD_NAME = "so_dang_ky.md"
COUNT_KEYS = ("so_pdf", "so_trang_pdf", "so_dwg", "so_rvt", "so_khac")


def sheet_codes_from_name(name: str) -> list[str]:
    """Mã tờ trong tên tệp; mở dải kiểu BMS-001~003,101~105; mã đứng cuối tên thắng
    (DA1-FF-BMS-201 → BMS-201)."""
    stem = os.path.splitext(name)[0].upper()
    m = RANGE_RE.search(stem)
    if m:
        out: list[str] = []
        for part in m.group(2).split(","):
            a, _, b = part.partition("~")
            for n in range(int(a), int(b or a) + 1):
                out.append(f"{m.group(1)}-{n:03d}")
        return out
    found = CODE_RE.findall(stem)
    if found:
        family, number = found[-1]
        return [f"{family}-{number}"]
    return []


def read_pdf(path: str, families: set[str]) -> dict[str, Any]:
    """Số trang và các mã tờ cùng họ tìm thấy trong chữ của PDF."""
    try:
        import fitz
    except ImportError:
        return {"trang": None, "ma": [], "loi": "thiếu PyMuPDF (pip install pymupdf)"}
    try:
        doc = fitz.open(path)
    except Exception as e:  # tệp hỏng: ghi lại, không dừng cả lượt quét
        return {"trang": None, "ma": [], "loi": f"không mở được: {e}"}
    codes: set[str] = set()
    if families:
        pattern = re.compile(r"(?<![A-Z0-9])(" + "|".join(sorted(families)) + r")\s?-\s?(\d{3})(?!\d)")
        for page in doc:
            for family, number in pattern.findall(page.get_text()):
                codes.add(f"{family}-{number}")
    return {"trang": len(doc), "ma": sorted(codes)}


def _list_files(root: str, folder: str) -> list[dict[str, Any]]:
    files: list[dict[str, Any]] = []
    for parent, _dirs, names in os.walk(folder):
        for f in sorted(names):
            if f.startswith("~$"):
                continue
            p = os.path.join(parent, f)
            st = os.stat(p)
            files.append({
                "ten": os.path.relpath(p, root).replace("\\", "/"),
                "duoi": os.path.splitext(f)[1].lower(),
                "kb": round(st.st_size / 1024, 1),
                "sua": datetime.datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M"),
            })
    return files


def scan_discipline(root: str, folder_name: str) -> dict[str, Any]:
    """Kê khai một thư mục bộ môn: đếm tệp, mã tờ DWG, đối chiếu với PDF."""
    files = _list_files(root, os.path.join(root, folder_name))
    dwg = [t for t in files if t["duoi"] == ".dwg"]
    for t in dwg:
        t["ma"] = sheet_codes_from_name(os.path.basename(t["ten"]))
    dwg_codes = sorted({m for t in dwg for m in t["ma"]})
    families = {m.split("-")[0] for m in dwg_codes}
    pdf = [t for t in files if t["duoi"] == ".pdf"]
    pdf_codes: set[str] = set()
    for t in pdf:
        t.update(read_pdf(os.path.join(root, t["ten"]), families))
        pdf_codes.update(t["ma"])
    return {
        "thu_muc": folder_name,
        "so_pdf": len(pdf),
        "so_trang_pdf": sum(t["trang"] or 0 for t in pdf),
        "so_dwg": len(dwg),
        "so_rvt": sum(1 for t in files if t["duoi"] == ".rvt"),
        "so_khac": sum(1 for t in files if t["duoi"] not in (".pdf", ".dwg", ".rvt")),
        "so_ma_dwg": len(dwg_codes),
        "dwg_khong_ma": [t["ten"] for t in dwg if not t["ma"]],
        "pdf_co_ma_thieu_dwg": sorted(pdf_codes - set(dwg_codes)),
        "dwg_co_ma_khong_thay_trong_pdf": sorted(set(dwg_codes) - pdf_codes) if pdf and pdf_codes else [],
        "tep": files,
    }


def scan_package(root: str) -> list[dict[str, Any]]:
    """Quét mọi thư mục con cấp 1 của gói hồ sơ, theo thứ tự tên."""
    return [scan_discipline(root, name) for name in sorted(os.listdir(root)) if os.path.isdir(os.path.join(root, name))]


def compare_registers(old: dict[str, Any], new: dict[str, Any]) -> dict[str, list[str]]:
    """Tệp thêm, mất, đổi (kích thước hoặc ngày sửa) giữa hai sổ đăng ký."""
    a = {t["ten"]: t for b in old["bo_mon"] for t in b["tep"]}
    b = {t["ten"]: t for b in new["bo_mon"] for t in b["tep"]}
    return {
        "them": sorted(set(b) - set(a)),
        "mat": sorted(set(a) - set(b)),
        "doi": sorted(k for k in set(a) & set(b) if (a[k]["kb"], a[k]["sua"]) != (b[k]["kb"], b[k]["sua"])),
    }


def build_register(root: str, previous_json: str | None = None, now: datetime.datetime | None = None) -> dict[str, Any]:
    """Sổ đăng ký đầy đủ của một gói hồ sơ; có `previous_json` thì kèm so sánh với lần trước."""
    if not os.path.isdir(root):
        raise FileNotFoundError(f"Không thấy thư mục gói hồ sơ: {root}")
    stamp = (now or datetime.datetime.now()).strftime("%Y-%m-%d %H:%M")
    register: dict[str, Any] = {"goi": os.path.abspath(root), "ngay_quet": stamp, "bo_mon": scan_package(root)}
    register["tong"] = {k: sum(b[k] for b in register["bo_mon"]) for k in COUNT_KEYS}
    if previous_json:
        with open(previous_json, encoding="utf-8") as f:
            register["so_voi_lan_truoc"] = compare_registers(json.load(f), register)
    return register


def render_markdown(register: dict[str, Any]) -> list[str]:
    """Các dòng Markdown của sổ đăng ký (bảng theo bộ môn, dòng cộng, ghi chú, so sánh)."""
    d = [
        "# Sổ đăng ký hồ sơ bản vẽ", "", f"Gói: `{register['goi']}`  ", f"Quét lúc: {register['ngay_quet']}", "",
        "| Bộ môn (thư mục) | PDF | Trang PDF | DWG | Mã tờ theo DWG | RVT | Tệp khác | Mã có trong PDF, thiếu DWG | DWG không thấy mã trong PDF |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for b in register["bo_mon"]:
        d.append(f"| {b['thu_muc']} | {b['so_pdf']} | {b['so_trang_pdf']} | {b['so_dwg']} | {b['so_ma_dwg']} | {b['so_rvt']} | {b['so_khac']} | "
                 f"{', '.join(b['pdf_co_ma_thieu_dwg']) or '—'} | {', '.join(b['dwg_co_ma_khong_thay_trong_pdf']) or '—'} |")
    t = register["tong"]
    d.append(f"| **Cộng** | {t['so_pdf']} | {t['so_trang_pdf']} | {t['so_dwg']} |  | {t['so_rvt']} | {t['so_khac']} |  |  |")
    d += ["", "Cách đọc: mã tờ lấy từ tên DWG; cột “thiếu DWG” là mã cùng họ tìm thấy trong chữ của PDF mà không có tệp DWG tương ứng. "
          "PDF dạng ảnh quét thì không tìm được mã — khi đó hai cột cuối để trống, không có nghĩa là đủ.", ""]
    no_code = [x for b in register["bo_mon"] for x in b["dwg_khong_ma"]]
    if no_code:
        d += ["DWG không đọc được mã tờ từ tên: " + ", ".join(f"`{x}`" for x in no_code), ""]
    if "so_voi_lan_truoc" in register:
        s = register["so_voi_lan_truoc"]
        d += [
            "## So với lần quét trước", "",
            f"- Thêm {len(s['them'])}: " + (", ".join(s["them"][:40]) or "—"),
            f"- Mất {len(s['mat'])}: " + (", ".join(s["mat"][:40]) or "—"),
            f"- Đổi kích thước hoặc ngày sửa {len(s['doi'])}: " + (", ".join(s["doi"][:40]) or "—"),
            "",
        ]
    return d


def write_register(register: dict[str, Any], out_dir: str | Path) -> list[str]:
    """Ghi so_dang_ky.json và so_dang_ky.md vào `out_dir`; trả về các dòng Markdown."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    with open(out / JSON_NAME, "w", encoding="utf-8") as f:
        json.dump(register, f, ensure_ascii=False, indent=1)
    lines = render_markdown(register)
    with open(out / MD_NAME, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    return lines
