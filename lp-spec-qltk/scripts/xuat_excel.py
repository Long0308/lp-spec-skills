# -*- coding: utf-8 -*-
"""Xuất MỘT file Excel thống kê + danh sách thay đổi từ kết quả của một job.

Dùng:  python scripts/xuat_excel.py --job <tên job>   ->  <job>/thay-doi.xlsx

Các sheet: TONG_HOP · SO_BAN_VE · THAY_DOI_CHU · TO_MOI · TO_BI_BO · NGOAI_PHAM_VI · HE_THONG ·
LOAI_PHONG · CHUYEN_TRUC · CANH_BAO.  Mọi số lấy thẳng từ pairs.json / analysis.json.
Có room_schedule.json (scripts/thong_ke_can.py) thì thêm: LOAI_CAN (4 dòng tóm tắt + bảng theo căn, gom theo họ) ·
CAN_THEO_TANG (mỗi dòng tầng × mã) · TANG_x_MA (ma trận) · TO_DIEN_HINH.  Số căn đếm theo đa số tờ của mỗi tầng.
Có loai_can_goc.json (scripts/doi_chieu_loai_can.py) thì thêm: LOAI_GOC (loại ở phát hành đầu -> mã hai bộ) · LOAI_GOC_x_MA · CAN_TUNG_PHONG.
Có quantity.json thì thêm KHOI_LUONG, và PHU_KIEN · ONG_MEM_BAO_ON khi có khoá fittings (KL-07).  Có dien.json thì thêm: DIEN_KHOI_LUONG (thiết bị, dây) · DIEN_THEO_TO · DIEN_CAN_TRA_LOI.  Sheet NGUON ghi giờ của từng tệp nguồn để biết bảng nào cũ hơn dữ liệu.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "core"))

from openpyxl import Workbook  # noqa: E402
from openpyxl.styles import Alignment, Font, PatternFill  # noqa: E402
from openpyxl.utils import get_column_letter  # noqa: E402

from lpspec.config import OUT_DIR  # noqa: E402
from lpspec.report import COUNT_RULE, NO_NAME, RELEASE_LABEL, floor_ranges, room_conclusions, room_summary  # noqa: E402
from lpspec.titleblock import KIND_LABEL  # noqa: E402

STATUS_LABEL = {"co_thay_doi": "Có thay đổi", "khong_doi_noi_dung": "Không đổi nội dung", "khong_doi": "Trùng file",
                "doi_so": "Đổi số hiệu", "moi": "Tờ mới", "bo": "Bị bỏ", "ngoai_pham_vi": "Ngoài phạm vi bộ mới",
                "khong_doc_duoc": "Tệp bộ kia không đọc được"}
HEAD_FILL = PatternFill("solid", fgColor="0B4FD9")
HEAD_FONT = Font(bold=True, color="FFFFFF")
KIND_FONT = {"SỬA": Font(color="0B4FD9", bold=True), "THÊM": Font(color="3E8914", bold=True),
             "BỎ": Font(color="D00000", bold=True)}
PAPER_FILL = PatternFill("solid", fgColor="F7FAFD")
BAD_FILL = PatternFill("solid", fgColor="FAE6E6")            # đỏ #D00000 pha 10 % trên nền trắng: hai bộ khác nhau
BAD_FONT = Font(color="D00000", bold=True)
BOLD = Font(bold=True)
ROOM_STATUS = {"moi_them": "MỚI THÊM", "bi_bo": "BỊ BỎ", "lech": "SỐ CĂN KHÁC", "khop": "Giữ nguyên",
               "chi_co_ten": "Chỉ có tên ở tờ điển hình, không có trên mặt bằng"}


def sheet(wb: Workbook, title: str, header: list[str], rows: list[list], widths: list[int] | None = None,
          pre_rows: list[list] | None = None):
    """Một sheet bảng: dòng tiêu đề tô xanh + lọc + cố định tiêu đề. `pre_rows` = các dòng tóm tắt đặt TRƯỚC tiêu đề
    (sau chúng có một dòng trống)."""
    ws = wb.create_sheet(title)
    for r in pre_rows or []:
        ws.append(r)
    if pre_rows:
        ws.append([])
    head = len(pre_rows) + 2 if pre_rows else 1
    ws.append(header)
    for c in ws[head]:
        c.fill, c.font = HEAD_FILL, HEAD_FONT
        c.alignment = Alignment(vertical="center", wrap_text=True)
    for r in rows:
        ws.append(r)
    ws.freeze_panes = f"A{head + 1}"
    for line in ws.iter_rows(min_row=head + 1):                 # chữ trên bản vẽ bắt đầu bằng "=" là chữ, không phải công thức
        for c in line:
            if c.data_type == "f":
                c.data_type = "s"
    if rows:
        ws.auto_filter.ref = f"A{head}:{get_column_letter(len(header))}{head + len(rows)}"
    for i, w in enumerate(widths or [], 1):
        ws.column_dimensions[get_column_letter(i)].width = w
    return ws


def _floor_cell(f: str):
    return int(f) if str(f).isdigit() else f


def room_sheets(wb: Workbook, job: Path) -> dict | None:
    """Bốn sheet loại căn từ room_schedule.json. Không có file thì bỏ qua (trả None)."""
    path = job / "room_schedule.json"
    if not path.is_file():
        return None
    rs = json.loads(path.read_text(encoding="utf-8"))
    s = room_summary(rs)
    pos_path = job / "pdf_can" / "vi_tri.json"
    pos = {str(p["floor"]): p for p in json.loads(pos_path.read_text(encoding="utf-8"))} if pos_path.is_file() else {}
    concl = room_conclusions(s)

    # ---- LOAI_CAN: 4 dòng tóm tắt (cột F / G là hai con số của từng dòng) rồi bảng theo căn, gom theo họ
    width = 12
    blank = [None] * 4
    review = ", ".join(f"{r['code']}: {r.get('note')}" for r in s["review"])
    pre = [
        ["Số loại căn có TÊN trong tờ điển hình — F: bộ cũ · G: bộ mới", *blank, s["n_named"]["old"], s["n_named"]["new"], concl[0][3]],
        ["Số mã căn có trên mặt bằng — F: bộ cũ · G: bộ mới", *blank, len(s["codes_old"]), len(s["codes_new"]), concl[1][3]],
        ["Mã căn của bộ mới — F: trùng mã bộ cũ · G: chỉ bộ mới có (mới thêm)", *blank, len(s["common"]), len(s["added"]),
         f"Mã MỚI THÊM: {', '.join(s['added']) or 'không có'} · Mã BỊ BỎ: {', '.join(s['removed']) or 'không có'}"],
        ["Tổng số căn — F: bộ cũ · G: bộ mới", *blank, s["total"]["old"], s["total"]["new"],
         concl[2][3] + f" Cách đếm: {COUNT_RULE}." + (f" Cờ cần rà — {review}." if review else "")],
    ]
    if s["warnings"]:
        pre.append(["CẢNH BÁO", *blank, None, None, "; ".join(s["warnings"])])
    rows, marks = [], []                                     # marks: (chỉ số dòng, "fam" | "bad")
    for g in s["groups"]:
        on_plan = sum(1 for r in g["rows"] if r["old_total"] or r["new_total"])
        marks.append((len(rows), "fam_bad" if g["old"] != g["new"] else "fam"))
        rows.append([f"Họ {g['label']}", "CỘNG HỌ", f"{on_plan} mã có trên mặt bằng", "", "", g["old"], g["new"],
                     g["new"] - g["old"], "", "", "", ""])
        for r in g["rows"]:
            if r["status"] in ("moi_them", "bi_bo", "lech"):
                marks.append((len(rows), "bad"))
            src = (r.get("name_sheet") or "") + "".join(f" ({RELEASE_LABEL[x].lower()})" for x in r["name_release"])
            note = "; ".join(x for x in ("CẦN RÀ" if r["review"] else "", r.get("note") or "") if x)
            rows.append([g["label"], r["code"], r.get("name") or NO_NAME, src, r.get("variant") or "",
                         r["old_total"], r["new_total"], r["delta"], floor_ranges(r.get("old_floors") or []),
                         floor_ranges(r.get("new_floors") or []), ROOM_STATUS[r["status"]], note])
    for x in s["names_without_code"]:
        rows.append(["(không có mã)", "", x.get("name") or "", x.get("name_sheet") or "", "", None, None, None, "", "",
                     "Chỉ có tên", "tên có ở tờ điển hình nhưng không gắn mã nên không đếm được trên mặt bằng"])
    marks.append((len(rows), "fam_bad" if s["total"]["old"] != s["total"]["new"] else "fam"))
    rows.append(["TỔNG", "", f"{len(s['matrix_codes'])} mã có trên mặt bằng", "", "", s["total"]["old"], s["total"]["new"],
                 s["total"]["new"] - s["total"]["old"], "", "", "", ""])
    ws = sheet(wb, "LOAI_CAN",
               ["Họ", "Mã", "Tên đầy đủ", "Tờ định nghĩa tên", "Biến thể", "Số căn cũ", "Số căn mới", "Chênh",
                "Tầng (cũ)", "Tầng (mới)", "Trạng thái", "Ghi chú"],
               rows, [14, 10, 34, 24, 10, 11, 11, 9, 20, 20, 22, 70], pre_rows=pre)
    for i in range(1, len(pre) + 1):
        ws.merge_cells(start_row=i, start_column=1, end_row=i, end_column=5)
        ws.merge_cells(start_row=i, start_column=8, end_row=i, end_column=width)
        ws.cell(i, 1).font = BOLD
        ws.cell(i, 6).font = ws.cell(i, 7).font = BAD_FONT if (i != 3 and pre[i - 1][5] != pre[i - 1][6]) else BOLD
        ws.cell(i, 8).alignment = Alignment(wrap_text=True, vertical="top")
        ws.row_dimensions[i].height = 46
        for col in range(1, width + 1):
            ws.cell(i, col).fill = PAPER_FILL
    first = len(pre) + 3
    for idx, kind in marks:
        for cell in ws[first + idx]:
            cell.fill = BAD_FILL if kind in ("bad", "fam_bad") else PAPER_FILL
            if kind != "bad":
                cell.font = BAD_FONT if kind == "fam_bad" else BOLD
            elif cell.column in (2, 6, 7, 8, 11):
                cell.font = BAD_FONT

    # ---- CAN_THEO_TANG: mỗi dòng một (tầng, mã) có căn ở ít nhất một bộ
    fam_of = {r["code"]: g["label"] for g in s["groups"] for r in g["rows"]}
    name_of = {r["code"]: r.get("name") or NO_NAME for r in s["rows"]}
    rows = []
    for f in s["floors"]:
        for code in s["matrix_codes"]:
            o, n = s["matrix"][f][code]
            if o or n:
                rows.append([_floor_cell(f), fam_of[code], code, name_of[code], o, n, n - o])
        ft = s["floor_totals"][f]
        rows.append([_floor_cell(f), "", "TỔNG TẦNG", "", ft["old"], ft["new"], ft["new"] - ft["old"]])
    ws = sheet(wb, "CAN_THEO_TANG", ["Tầng", "Họ", "Mã", "Tên đầy đủ", "Số căn cũ", "Số căn mới", "Chênh"], rows,
               [8, 10, 12, 36, 11, 11, 9])
    for row in ws.iter_rows(min_row=2):
        total, diff = row[2].value == "TỔNG TẦNG", bool(row[6].value)
        for cell in row:
            if diff:
                cell.fill, cell.font = BAD_FILL, BAD_FONT
            elif total:
                cell.fill, cell.font = PAPER_FILL, BOLD

    # ---- TANG_x_MA: hàng = tầng, cột = mã, ô = số căn bộ mới ("cũ→mới" nếu khác bộ cũ)
    codes = s["matrix_codes"]
    rows, bad_cells = [], []
    for f in s["floors"]:
        line = [_floor_cell(f)]
        for j, code in enumerate(codes):
            o, n = s["matrix"][f][code]
            if o != n:
                bad_cells.append((len(rows), j + 2))
                line.append(f"{o}→{n}")
            else:
                line.append(n or None)
        ft, p = s["floor_totals"][f], pos.get(f) or {}
        if ft["old"] != ft["new"]:
            bad_cells.append((len(rows), len(codes) + 3))
        bits = [f"{m['code']} dời {m['dist_pt']:.0f} pt" for m in p.get("moved") or []]
        bits += [f"{m['code']} chỉ bản cũ" for m in p.get("only_old") or []] + [f"{m['code']} chỉ bản mới" for m in p.get("only_new") or []]
        where = ("chưa kiểm" if not p else f"không so được: {p.get('reason')}" if not p.get("comparable") else
                 "; ".join(bits) if bits else f"{p.get('n_matched')} / {p.get('n_new')} nhãn đúng chỗ")
        if bits:
            bad_cells.append((len(rows), len(codes) + 6))
        line += [ft["old"], ft["new"], p.get("old_sheet", ""), p.get("new_sheet", ""), where, p.get("pdf", "")]
        rows.append(line)
    rows.append(["Σ mới"] + [sum(s["matrix"][f][c][1] for f in s["floors"]) for c in codes]
                + [s["total"]["old"], s["total"]["new"], "", "", "", ""])
    ws = sheet(wb, "TANG_x_MA", ["Tầng"] + codes + ["Σ căn cũ", "Σ căn mới", "Tờ đại diện cũ", "Tờ đại diện mới",
                                                   "Vị trí nhãn cũ ↔ mới", "PDF mặt bằng đã tô"],
               rows, [8] + [6.5] * len(codes) + [9, 9, 16, 16, 34, 26])
    ws.freeze_panes = "B2"
    for r, col in bad_cells:
        ws.cell(r + 2, col).fill, ws.cell(r + 2, col).font = BAD_FILL, BAD_FONT
    for cell in ws[len(rows) + 1]:
        cell.fill, cell.font = PAPER_FILL, BOLD
    for row in ws.iter_rows(min_row=1, max_col=len(codes) + 3):
        for cell in row[1:]:
            cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=cell.row == 1)

    # ---- TO_DIEN_HINH
    rows = []
    for side in ("old", "new"):
        lst = (rs.get("typical_sheets") or {}).get(side) or []
        for t in lst:
            rows.append([RELEASE_LABEL[side], t.get("key"), t.get("file"), t.get("group"), t.get("title"), t.get("n_types")])
        if not lst:
            rows.append([RELEASE_LABEL[side], "(không có tờ điển hình nào)", "", "", "", 0])
    sheet(wb, "TO_DIEN_HINH", ["Bộ", "Số hiệu", "File", "Nhóm", "Tên bản vẽ", "Số loại căn đọc được"], rows,
          [10, 26, 30, 16, 90, 12])
    return s


def origin_sheets(wb: Workbook, job: Path) -> None:
    """Ba sheet nối loại căn của phát hành đầu với mã trên hai bộ đang so, từ loai_can_goc.json."""
    path = job / "loai_can_goc.json"
    if not path.is_file():
        return
    d = json.loads(path.read_text(encoding="utf-8"))
    plan = d.get("plans_lan0") or {}
    first = {r["orig"]: r for r in plan.get("by_orig") or []}
    codes = lambda r: ", ".join(f"{n['code']} ({n['new']})" for n in r["now"])
    rows = [[r["name"], (first.get(r["name"]) or {}).get("rooms", 0), r["old_total"], r["new_total"], r["new_total"] - r["old_total"],
             (first.get(r["name"]) or {}).get("floors", ""), r["old_floors"], r["new_floors"], len(r["now"]), codes(r) or "không còn trên mặt bằng", r["how"]] for r in d["rows"]]
    lost = d.get("not_in_original") or []
    n0 = sum((first.get(r["name"]) or {}).get("rooms", 0) for r in d["rows"])
    rows.append(["(không truy được về loại gốc)", plan.get("n_rooms", 0) - n0 if plan else None, sum(x["old"] for x in lost), sum(x["new"] for x in lost),
                 sum(x["new"] - x["old"] for x in lost), "", "", "", len(lost), ", ".join(f"{x['code']} ({x['new']})" for x in lost), "mã không có ở tờ điển hình phát hành đầu"])
    rows.append(["TỔNG", plan.get("n_rooms"), sum(r[2] for r in rows), sum(r[3] for r in rows), sum(r[4] for r in rows), plan.get("floors", ""), "", "", sum(r[8] for r in rows), "", ""])
    ws = sheet(wb, "LOAI_GOC", ["Loại căn ở phát hành đầu (11/2025)", "Số căn phát hành đầu", "Số căn bộ cũ", "Số căn bộ mới", "Chênh mới − cũ", "Tầng phát hành đầu", "Tầng (cũ)", "Tầng (mới)",
                                "Số mã hiện nay", "Thành mã (số căn bộ mới)", "Căn cứ nối"], rows, [34, 13, 11, 11, 11, 18, 18, 18, 10, 90, 36])
    for row in ws.iter_rows(min_row=2):
        row[9].alignment = Alignment(wrap_text=True, vertical="top")
        if row[1].value != row[3].value:
            row[1].font = row[3].font = BAD_FONT
        if row[0].value == "TỔNG":
            for c in row:
                c.fill = PAPER_FILL
                c.font = BAD_FONT if c.column in (2, 4) and row[1].value != row[3].value else BOLD
    rows = []
    for name, items in [(r["name"], r["now"]) for r in d["rows"]] + [("(không truy được)", lost)]:
        for n in items:
            cad = n.get("cad") or {}
            rows.append([name, n["code"], n.get("name") or NO_NAME, n["old"], n["new"], n["new"] - n["old"], n["old_floors"], n["new_floors"],
                         "" if not cad else ("hình chính" if cad.get("role") == "chinh" else f"dùng chung hình {cad.get('with')}"), ", ".join(cad.get("sheets") or []) or "chưa có tờ điển hình DWG"])
    sheet(wb, "LOAI_GOC_x_MA", ["Loại căn ở phát hành đầu", "Mã", "Tên đầy đủ", "Số căn bộ cũ", "Số căn bộ mới", "Chênh", "Tầng (cũ)", "Tầng (mới)", "Trong DWG điển hình bộ mới", "Tờ DWG điển hình"],
          rows, [30, 9, 34, 11, 11, 8, 18, 18, 28, 48])
    rows = []
    for s in plan.get("sheets") or []:
        fl = floor_ranges(s["floors"]) if s.get("floors") else ""
        for r in s["rooms"]:
            o, n = r.get("old_code") or "", r.get("new_code") or ""
            state = "tờ bộ mới không so được vị trí" if n in ("", "—") else "giữ mã" if o == n else "đổi mã"
            rows.append([fl, r["no"], r.get("area", ""), r.get("orig") or "chưa xác nhận", o, "" if n == "—" else n, state, r.get("orig_how") or "", s["number"]])
    if rows:
        sheet(wb, "CAN_TUNG_PHONG", ["Tầng của tờ", "Số phòng (phát hành đầu)", "Diện tích ghi trên tờ", "Loại ở 6.TYPICAL phát hành đầu", "Mã bộ cũ tại vị trí đó", "Mã bộ mới tại vị trí đó", "So cũ | mới", "Căn cứ gán loại phát hành đầu", "Tờ phát hành đầu"], rows, [16, 16, 16, 32, 18, 18, 30, 60, 20])


def quantity_sheet(wb: Workbook, job: Path) -> None:
    path = job / "quantity.json"
    if not path.is_file():
        return
    q = json.loads(path.read_text(encoding="utf-8"))
    label = {"ong": "Ống", "ong_gio": "Ống gió", "thang_mang": "Thang máng"}
    rows = [[t["flow"], label.get(t["cls"], t["cls"]), t["size"] or "(chưa rõ cỡ)", t["old"], t["new"], t["paired_old"], t["paired_new"], round(t["paired_new"] - t["paired_old"], 1)] for t in q["totals"]]
    err = ", ".join(f"{e['key']} ({RELEASE_LABEL[e['side']].lower()})" for e in q["errors"]) or "không có"
    pre = [["Mét tim đo trên PDF mặt bằng, SƠ BỘ. Chưa có ống đứng, phụ kiện, hao hụt. Cột 'cả bộ' của hai bộ KHÔNG so trực tiếp được vì bộ cũ có cả tháp và khối đế không phát hành ở bộ mới; so sánh bằng hai cột 'tờ có đủ hai bộ'."],
           [f"Tờ đo: cũ {q['n_sheets']['old']} · mới {q['n_sheets']['new']}. Tờ lỗi chưa đo: {err}."]]
    ws = sheet(wb, "KHOI_LUONG", ["Hệ", "Loại", "Cỡ", "Cũ, cả bộ (m)", "Mới, cả bộ (m)", "Cũ, tờ có đủ hai bộ (m)", "Mới, tờ có đủ hai bộ (m)", "Chênh trên tờ có đủ hai bộ (m)"], rows, [26, 14, 16, 14, 14, 18, 18, 20], pre_rows=pre)
    for i in (1, 2):
        ws.merge_cells(start_row=i, start_column=1, end_row=i, end_column=8)
        ws.cell(i, 1).alignment = Alignment(wrap_text=True, vertical="top")
        ws.row_dimensions[i].height = 34
    fittings_sheets(wb, q, label)


def fittings_sheets(wb: Workbook, q: dict, label: dict) -> None:
    """PHU_KIEN (co, tê, côn, chữ thập suy từ mạng tuyến) và ONG_MEM_BAO_ON (ống mềm, bảo ôn, ống đứng) từ quantity.json › fittings (KL-07).
    Ô không đo được ghi 'chưa đo' kèm lý do, không ghi 0."""
    f = q.get("fittings")
    if not f:
        return
    cols = ("old", "new", "paired_old", "paired_new", "old_x", "new_x")
    nd = lambda v: "chưa đo" if v is None else v
    rows = [[r["flow"], label.get(r["cls"], r["cls"]), r["kind"], r["size"], *(nd(r[c]) for c in cols)] for r in f.get("fittings", [])]
    pre = [["Phụ kiện SUY TỪ MẠNG TUYẾN đã đo, không đo lại nét: co tại nút hai tuyến đổi hướng (45°, 90° hoặc góc khác), côn tại chỗ đổi cỡ thẳng hàng, tê tại nút ba tuyến (khác cỡ là tê thu, không cộng thêm côn), "
            "chữ thập tại nút bốn tuyến hoặc hai tuyến cắt nhau vẽ chạm (cần soi), nút nhiều nhánh cần soi và không vào BOQ. Tuyến ngắn hơn %s mm thật được gộp vào nút. Cột 'đã nhân tầng' theo fittings.floors của profile (mặc định 1 tầng)." % q.get("fittings_params", {}).get("short_mm", 300)]]
    ws = sheet(wb, "PHU_KIEN", ["Hệ", "Loại tuyến", "Phụ kiện", "Cỡ", "Cũ, cả bộ", "Mới, cả bộ", "Cũ, tờ có đủ hai bộ", "Mới, tờ có đủ hai bộ", "Cũ, đã nhân tầng", "Mới, đã nhân tầng"], rows,
               [26, 12, 16, 22, 11, 11, 14, 14, 14, 14], pre_rows=pre)
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=10)
    ws.cell(1, 1).alignment = Alignment(wrap_text=True, vertical="top")
    ws.row_dimensions[1].height = 48
    rows = []
    for r in f.get("flex", []):
        rows.append(["Ống mềm", r["kind"], r["flow"], label.get(r["cls"], r["cls"]), "", r["unit"], *(nd(r[c]) for c in cols), "giả định đoạn cuối nối miệng gió là ống mềm" if "giả định" in r["kind"] else "theo tên lớp"])
    for r in f.get("insulation", []):
        unit = {"m": "m", "bare_m2": "m² mặt trần", "m2": "m² mặt ngoài lớp bảo ôn"}[r["what"]]
        rows.append(["Bảo ôn", r["name"], r["flow"], label.get(r["cls"], r["cls"]), r["size"], unit, *(nd(r[c]) for c in cols), r.get("reason", "")])
    for r in f.get("risers", []):
        rows.append(["Ống đứng", r["name"], "", "", "", "m" if r["what"] == "m" else "trục", *(nd(r.get(c)) for c in cols), r.get("reason", "")])
    pre = [["Ống mềm theo tên lớp (nếu bản vẽ có) hoặc GIẢ ĐỊNH đoạn ống gió cụt ngắn nối vào miệng gió đã đếm. Bảo ôn: mét luôn đo được; m² mặt ngoài chỉ khi profile cho độ dày (fittings.insulation[].thickness_mm), "
            "m² mặt trần cần cỡ đọc được. Ống đứng: số trục theo nhãn; mét chỉ khi profile cho chiều cao tầng (fittings.riser.floor_height_mm). Ô 'chưa đo' là chưa đo, không phải 0."]]
    ws = sheet(wb, "ONG_MEM_BAO_ON", ["Nhóm", "Mục", "Hệ", "Loại tuyến", "Cỡ", "Đơn vị", "Cũ, cả bộ", "Mới, cả bộ", "Cũ, tờ có đủ hai bộ", "Mới, tờ có đủ hai bộ", "Cũ, đã nhân tầng", "Mới, đã nhân tầng", "Ghi chú"], rows,
               [10, 30, 26, 12, 14, 24, 11, 11, 14, 14, 14, 14, 70], pre_rows=pre)
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=13)
    ws.cell(1, 1).alignment = Alignment(wrap_text=True, vertical="top")
    ws.row_dimensions[1].height = 48


def electrical_sheets(wb: Workbook, job: Path) -> None:
    path = job / "dien.json"
    if not path.is_file():
        return
    d = json.loads(path.read_text(encoding="utf-8"))
    tot, off_wire = d["totals"], set(d["answers"].get("off_wire") or [])
    legend_sheet = next((v["sheet"] for s, v in d["legend"].items() if s == "new"), "")
    rows = []
    for c in d["catalog"]:
        old, new = (tot[s]["devices"].get(c["id"], 0) for s in ("old", "new"))
        if old or new:
            rows.append(["Thiết bị", c["name"] or "(chưa có tên)", c["kind"], c["mount"] or "không ghi", c["height_mm"], c["no"], "cái", old, new, new - old, "chờ chọn tên" if c["by"] in ("chờ chọn", "chưa có tên") else c["by"], ", ".join(c["sheets"])])
    rows.sort(key=lambda r: (r[2], r[1]))
    for code in sorted({k for s in tot.values() for k in s["wire"]} - off_wire):
        old, new = (tot[s]["wire"].get(code, 0) for s in ("old", "new"))
        rows.append(["Dây trên bản vẽ", code, "", "", None, "", "m", old, new, round(new - old, 1), "đo trên PDF", ""])
    for k, name, note in (("shop_m", "Tuyến thi công vuông góc", "máy vẽ lại theo dây gốc"), ("proposed_m", "Đề xuất nối thêm", "máy đề xuất cho thiết bị chưa có dây, chưa duyệt"),
                          ("home_m", "Kéo về tủ trên mặt bằng", "chỉ mạch có tủ vẽ trên cùng tờ"), ("vertical_m", "Đoạn lên xuống", "chỉ các đầu dây đã biết cao độ")):
        rows.append(["Mét tính thêm", name, "", "", None, "", "m", tot["old"][k], tot["new"][k], round(tot["new"][k] - tot["old"][k], 1), note, ""])
    pre = [[f"Mặt bằng chiếu sáng và cấp nguồn, SƠ BỘ từ PDF, đã nhân số tầng. Bộ cũ {d['n_sheets'].get('old', 0)} tờ, bộ mới {d['n_sheets'].get('new', 0)} tờ nên chênh lệch gồm cả tờ chỉ có ở một bộ."],
           [f"Đầu dây chưa biết cao độ nên CHƯA cộng đoạn lên xuống: cũ {tot['old']['unknown_ends']} · mới {tot['new']['unknown_ends']}. Dòng ký hiệu theo tờ {legend_sheet}. Trả lời và sửa tại dien/index.html."]]
    ws = sheet(wb, "DIEN_KHOI_LUONG", ["Nhóm", "Mục", "Loại", "Kiểu lắp", "Cao độ lắp (mm)", "Dòng ký hiệu", "Đơn vị", "Cũ", "Mới", "Mới trừ cũ", "Căn cứ", "Các tờ"], rows, [18, 60, 16, 14, 12, 12, 8, 11, 11, 11, 26, 60], pre_rows=pre)
    for i in (1, 2):
        ws.merge_cells(start_row=i, start_column=1, end_row=i, end_column=12)
        ws.cell(i, 1).alignment = Alignment(wrap_text=True, vertical="top")
        ws.row_dimensions[i].height = 34
    rows = [[s["key"], RELEASE_LABEL[s["side"]], s["levels"], s["floors"], f"1/{s['scale']}", s["run_mm"], s["run_from"], sum(s["devices"].values()), s["wire_m"], s["shop_m"], s["proposed_m"], s["home_m"], s["vertical_m"], s["no_home"], ", ".join(s["homes_elsewhere"])] for s in d["sheets"]]
    sheet(wb, "DIEN_THEO_TO", ["Tờ", "Bộ", "Tầng", "Số tầng", "Tỉ lệ", "Cao độ đi dây (mm)", "Cao độ lấy từ", "Thiết bị trên tờ", "Dây (m)", "Tuyến thi công (m)", "Đề xuất nối thêm (m)", "Về tủ (m)", "Lên xuống (m)", "Mạch chưa thấy nguồn", "Tủ không vẽ trên tờ"], rows,
          [16, 10, 14, 9, 8, 12, 44, 11, 10, 12, 12, 10, 11, 12, 60])
    name = {c["id"]: c for c in d["catalog"]}
    rows = [[q["type"], q["text"], (name[q["group"]]["name"] or "(không có dòng gần giống)") if q.get("group") else q.get("kind") or ", ".join(q.get("codes") or []), q["n"], ", ".join(q.get("sheets") or (name[q["group"]]["sheets"] if q.get("group") else []))] for q in d["questions"]]
    sheet(wb, "DIEN_CAN_TRA_LOI", ["Loại câu hỏi", "Cần làm gì", "Đối tượng (tên gần nhất, chưa chốt)", "Số lượng", "Các tờ"], rows, [16, 60, 60, 10, 80])


SOURCES = [("pairs.json", "ghép cặp và so từng tờ", ""), ("analysis.json", "hệ thống, chuyển trục, cảnh báo", "pairs.json"), ("room_schedule.json", "đếm căn trên mặt bằng", "pairs.json"),
           ("loai_can_goc.json", "nối loại căn phát hành đầu với hai bộ", "room_schedule.json"), ("quantity.json", "khối lượng sơ bộ", "pairs.json"),
           ("dien.json", "bốc điện: thiết bị, dây, mạch", "pairs.json")]


def geometry_sheets(wb: Workbook, pairs: list[dict]) -> None:
    """THAY_DOI_TUYEN: tuyến / thiết bị dời, thêm, bớt (đổi màu hay độ đậm nét không tính). MAY_THIET_KE: mây thiết kế khoanh đợt này,
    đối chiếu với chỗ máy tìm ra."""
    from lpspec import markcloud
    from lpspec.diff import cloud_text, geo_text
    geo, may = [], []
    for p in pairs:
        d = p.get("diff") or {}
        if not d.get("text") or d.get("error") or d.get("broken_plot"):
            continue
        points, meta = markcloud.plan_points(p)
        base = [p["key"], p["group"], p["levels"]]
        for pt in points:
            if pt["geo"]:
                where = " ; ".join(cloud_text(c) for c in pt["clouds"]) or ("ngoài mây thiết kế" if meta["clouds"] else "tờ không có mây mới")
                geo.append(base + [pt["no"], geo_text(pt["geo"]), " · ".join(markcloud.cards.line_of(r) for r in markcloud.cards.summarize(pt["items"])[:4]), where])
        for c in meta["clouds"]:
            inside = [pt for pt in points if any(x["box"] == c["box"] for x in pt["clouds"]) and pt["kind"] != "may"]
            said = " · ".join(dict.fromkeys(markcloud.cards.line_of(r) for pt in inside for r in markcloud.cards.summarize(pt["items"])))
            may.append(base + [c["rev"], c["date"], c["tag"], c["layer"], len(inside), said[:600],
                               " · ".join(geo_text(pt["geo"]) for pt in inside if pt["geo"])[:400],
                               "có đổi trong mây" if inside else "KHÔNG THẤY ĐỔI: xem bằng mắt"])
    sheet(wb, "THAY_DOI_TUYEN", ["Số hiệu", "Nhóm", "Tầng", "Điểm số", "Tuyến / thiết bị đổi", "Chữ đổi cùng điểm", "So với mây thiết kế"], geo, [20, 16, 14, 8, 80, 60, 44])
    sheet(wb, "MAY_THIET_KE", ["Số hiệu", "Nhóm", "Tầng", "REV", "Ngày", "Tam giác", "Lớp CAD", "Số điểm đổi trong mây", "Chữ đổi trong mây", "Tuyến / thiết bị đổi trong mây", "Kết luận"],
          may, [20, 16, 14, 8, 12, 10, 36, 10, 80, 60, 30])


def cad_sheets(wb: Workbook, job: Path) -> None:
    """CAD_TEP (mỗi cặp tệp .dwg / .dxf) và CAD_THAY_DOI (từng đối tượng, từng dòng chữ)."""
    f = job / "cad.json"
    if not f.is_file():
        return
    from lpspec.caddiff import STATUS
    d, rows, items = json.loads(f.read_text(encoding="utf-8")), [], []
    lab = {"added": "THÊM", "removed": "BỎ", "modified": "SỬA"}
    for r in d["files"]:
        sp = r.get("spaces") or []
        add, gone = r.get("text_added") or [], r.get("text_removed") or []
        note = "; ".join(x for x in (r["error"], "tệp vẽ lại: số thực thể không dùng để so" if any(s["redrawn"] for s in sp) else "",
                                      "danh sách đối tượng bị cắt ở 500 mục" if any(s["truncated"] and not s["redrawn"] for s in sp) else "",
                                      f"công cụ báo thiếu: {', '.join(r['missing'])}" if r.get("missing") else "") if x)
        rows.append([r["key"], r["group"], STATUS[r["status"]], r["old"], r["new"], *[sum(s[k] or 0 for s in sp if not s["redrawn"]) for k in ("added", "removed", "modified")],
                     len(add), len(gone), "có" if r["pdf_old"] else "", "có" if r["pdf_new"] else "", note])
        items += [[r["key"], lab.get(c["kind"], c["kind"]), s["space"], c["layer"], c["entity"], c["detail"]] for s in sp for c in s["changes"]]
        items += [[r["key"], k, "", "", "dòng chữ", t + (f" (x{n})" if n > 1 else "")] for k, lst in (("THÊM", add), ("BỎ", gone)) for t, n in lst] if r["status"] in ("ve_lai", "tach_to") else []
    x = d["xref"]
    pre = [[f"Thư mục cũ: {d['old']}"], [f"Thư mục mới: {d['new']}"], [f"Xref: {x['n_old']} tệp cũ, {x['n_new']} tệp mới; đổi {len(x['changed'])}, thêm {len(x['added'])}, bỏ {len(x['removed'])}"]]
    sheet(wb, "CAD_TEP", ["Bản vẽ", "Nhóm", "Tình trạng", "Tệp cũ", "Tệp mới", "Đối tượng thêm", "Đối tượng bỏ", "Đối tượng sửa", "Dòng chữ thêm", "Dòng chữ bỏ", "Bộ cũ có PDF", "Bộ mới có PDF", "Ghi chú"],
          rows, [24, 16, 24, 50, 50, 10, 10, 10, 10, 10, 10, 10, 60], pre_rows=pre)
    ws = sheet(wb, "CAD_THAY_DOI", ["Bản vẽ", "Loại", "Không gian", "Lớp", "Đối tượng", "Chi tiết"], items, [24, 9, 24, 30, 14, 100])
    for line in ws.iter_rows(min_row=2, min_col=2, max_col=2):
        line[0].font = KIND_FONT.get(line[0].value, Font())


def cad_quantity_sheet(wb: Workbook, job: Path) -> None:
    """CAD_KHOI_LUONG: mét nét theo lớp (lớp tuyến) và số khối của từng cặp tệp CAD."""
    f = job / "khoi_luong_cad.json"
    if not f.is_file():
        return
    rows = []
    for r in json.loads(f.read_text(encoding="utf-8"))["files"]:
        diff = lambda a, b, d: round(b - a, d) if a is not None and b is not None and r["unit"] != "khác đơn vị" else None
        rows += [[r["key"], r["group"], "Lớp", n, r["unit"], a, b, diff(a, b, 1)] for n, a, b, run in r["layers"] if run]
        rows += [[r["key"], r["group"], "Khối", n, "cái", a, b, round(b - a) if a is not None and b is not None else None] for n, a, b in r["blocks"]]
    sheet(wb, "CAD_KHOI_LUONG", ["Bản vẽ", "Nhóm", "Loại", "Tên lớp hoặc khối", "Đơn vị", "Bộ cũ", "Bộ mới", "Mới trừ cũ"], rows, [26, 16, 8, 44, 16, 12, 12, 12],
          pre_rows=[["Đo trên không gian Model của tệp CAD, SƠ BỘ. Lớp vẽ hai mép (ống gió, thang máng) tính cả hai mép. Ô trống là bộ đó không có tệp."]])


def source_sheet(wb: Workbook, job: Path) -> list:
    """Giờ của từng tệp nguồn; tệp cũ hơn đầu vào của nó thì báo phải chạy lại."""
    import time
    stamp = lambda n: (job / n).stat().st_mtime if (job / n).is_file() else None
    rows, stale = [], []
    for name, what, need in SOURCES:
        t, u = stamp(name), stamp(need) if need else None
        state = "chưa có" if t is None else "CŨ HƠN đầu vào, cần chạy lại" if u and t < u else "khớp đầu vào"
        if t is None or (u and t < u):
            stale.append(f"{name}: {state}")
        rows.append([name, what, time.strftime("%d/%m/%Y %H:%M", time.localtime(t)) if t else "", need, state])
    ws = sheet(wb, "NGUON", ["Tệp nguồn", "Nội dung", "Cập nhật lúc", "Dựa trên", "Trạng thái"], rows, [24, 42, 18, 22, 32])
    for row in ws.iter_rows(min_row=2):
        if row[4].value != "khớp đầu vào":
            row[4].font = BAD_FONT
    return stale


def latest_rev(side: dict | None) -> str:
    revs = (side or {}).get("revisions") or []
    return revs[-1]["date"] if revs else ""


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--job", required=True)
    a = ap.parse_args()
    job = OUT_DIR / a.job
    m = json.loads((job / "pairs.json").read_text(encoding="utf-8"))
    an = json.loads((job / "analysis.json").read_text(encoding="utf-8"))
    pairs = m["pairs"]
    wb = Workbook()
    wb.remove(wb.active)

    # ---- TONG_HOP
    groups = sorted({p["group"] for p in pairs})
    statuses = [s for s in STATUS_LABEL if any(p["status"] == s for p in pairs)]
    cnt = Counter((p["group"], p["status"]) for p in pairs)
    rows = [[g] + [cnt[(g, s)] for s in statuses] + [sum(cnt[(g, s)] for s in statuses)] for g in groups]
    rows.append(["TỔNG"] + [sum(cnt[(g, s)] for g in groups) for s in statuses] + [len(pairs)])
    ws = sheet(wb, "TONG_HOP", ["Nhóm hệ thống"] + [STATUS_LABEL[s] for s in statuses] + ["Tổng"], rows, [22] + [16] * 8)
    body = Counter()
    by_group = {g: Counter() for g in groups}
    for p in pairs:
        d = p.get("diff")
        if d and not d.get("error"):
            for k in ("changed", "added", "removed"):
                body[k] += d["text"]["body"][k]
                by_group[p["group"]][k] += d["text"]["body"][k]
    ws.append([])
    ws.append(["Chữ đổi trong vùng vẽ (các cặp đã ghép)", "SỬA", "THÊM", "BỎ"])
    for g in groups:
        ws.append([g, by_group[g]["changed"], by_group[g]["added"], by_group[g]["removed"]])
    ws.append(["TỔNG", body["changed"], body["added"], body["removed"]])

    # ---- SO_BAN_VE
    rows = []
    for p in pairs:
        d = p.get("diff") or {}
        t = (d.get("text") or {}).get("body") or {}
        r = d.get("raster") or {}
        o, n = p["old"] or {}, p["new"] or {}
        rows.append([p["key"], p["group"], KIND_LABEL.get(p["kind"], p["kind"]), p["levels"], p["zone"],
                     STATUS_LABEL.get(p["status"], p["status"]), p["title"], o.get("file", ""), n.get("file", ""),
                     o.get("rev", ""), n.get("rev", ""), latest_rev(n) or latest_rev(o),
                     t.get("changed"), t.get("added"), t.get("removed"), (d.get("text") or {}).get("n_moved"),
                     r.get("body_change_pct"), r.get("n_body_regions"), len((d.get("clouds") or {}).get("new", ())),
                     len(n.get("rev_tags") or []), len(n.get("pending_notes") or []),
                     n.get("plot_error", ""), d.get("highlight_pdf", "")])
    sheet(wb, "SO_BAN_VE",
          ["Số hiệu", "Nhóm", "Loại tờ", "Tầng", "Khu", "Trạng thái", "Tên bản vẽ", "File cũ", "File mới", "PH cũ",
           "PH mới", "Ngày nộp mới nhất", "Chữ SỬA", "Chữ THÊM", "Chữ BỎ", "Nhãn dời chỗ", "% nét hệ đổi (vùng vẽ)",
           "Số vùng tuyến / thiết bị đổi", "Mây thiết kế khoanh đợt này", "Số nhãn tam giác (mới)", "Ghi chú treo (mới)", "Tờ in hỏng", "PDF tô sai khác"],
          rows, [20, 16, 20, 14, 8, 20, 60, 34, 34, 7, 7, 14, 9, 9, 9, 9, 10, 9, 11, 9, 9, 16, 30])

    geometry_sheets(wb, pairs)

    # ---- THAY_DOI_CHU (mỗi dòng một thay đổi; danh sách mỗi cặp lưu tối đa 400 mục mỗi loại)
    rows, truncated = [], []
    for p in pairs:
        d = p.get("diff")
        if not d or d.get("error"):
            continue
        t = d["text"]
        base = [p["key"], p["group"], KIND_LABEL.get(p["kind"], p["kind"]), p["levels"]]
        for c in t["changed"]:
            rows.append(base + ["SỬA", c["zone"], c["old_text"], c["new_text"], round(c["new"][0]), round(c["new"][1]), c.get("src", "")])
        for c in t["added"]:
            rows.append(base + ["THÊM", c["zone"], "", c["text"], round(c["box"][0]), round(c["box"][1]), c.get("src", "")])
        for c in t["removed"]:
            rows.append(base + ["BỎ", c["zone"], c["text"], "", round(c["box"][0]), round(c["box"][1]), c.get("src", "")])
        for k, total in (("changed", t["n_changed"]), ("added", t["n_added"]), ("removed", t["n_removed"])):
            if total > len(t[k]):
                truncated.append((p["key"], k, len(t[k]), total))
    ws = sheet(wb, "THAY_DOI_CHU",
               ["Số hiệu", "Nhóm", "Loại tờ", "Tầng", "Loại", "Vùng", "Chữ cũ", "Chữ mới", "x (pt, tờ mới)", "y (pt)", "Nguồn chữ"],
               rows, [20, 16, 20, 14, 8, 11, 46, 46, 9, 9, 8])
    for row in ws.iter_rows(min_row=2, min_col=5, max_col=5):
        row[0].font = KIND_FONT.get(row[0].value, Font())
    n_text_rows = len(rows)

    for status, name in (("moi", "TO_MOI"), ("bo", "TO_BI_BO"), ("ngoai_pham_vi", "NGOAI_PHAM_VI")):
        rows = []
        for p in pairs:
            if p["status"] != status:
                continue
            s = p["new"] or p["old"]
            rows.append([p["key"], p["group"], KIND_LABEL.get(p["kind"], p["kind"]), p["levels"], p["zone"], p["title"],
                         s["file"], s.get("rev", ""), latest_rev(s), s["rel"]])
        sheet(wb, name, ["Số hiệu", "Nhóm", "Loại tờ", "Tầng", "Khu", "Tên bản vẽ", "File", "PH", "Ngày nộp", "Đường dẫn"],
              rows, [20, 16, 20, 14, 8, 62, 36, 6, 12, 60])

    # ---- HE_THONG
    label = {"pipe": "Ống (cỡ - hệ)", "duct": "Ống gió", "equip": "Mã thiết bị", "breaker": "Aptomat", "cable": "Cáp"}
    rows = []
    for g, d in sorted(an["systems"].items()):
        for k, v in d.items():
            for code in v["added"]:
                rows.append([g, label[k], "THÊM", code, "", ""])
            for code in v["removed"]:
                rows.append([g, label[k], "BỎ", code, "", ""])
            for code, o, n in v["count_changed"]:
                rows.append([g, label[k], "ĐỔI SỐ LƯỢNG", code, o, n])
    ws = sheet(wb, "HE_THONG", ["Nhóm", "Lớp nhãn", "Thay đổi", "Mã", "Số nhãn cũ", "Số nhãn mới"], rows, [16, 16, 16, 34, 11, 11])
    for row in ws.iter_rows(min_row=2, min_col=3, max_col=3):
        row[0].font = KIND_FONT.get(row[0].value, Font(color="0B4FD9"))

    sheet(wb, "LOAI_PHONG", ["Mã", "Tên đầy đủ", "Họ", "Nhãn cũ", "Số tờ cũ", "Nhãn mới", "Số tờ mới", "Tầng (bộ mới)", "Trạng thái"],
          [[r["code"], r["name"], r["family"], r["old_labels"], r["old_sheets"], r["new_labels"], r["new_sheets"],
            ", ".join(r["new_levels"]), {"giu": "Giữ", "moi": "Mới", "bo": "Bỏ"}[r["status"]]] for r in an["rooms"]],
          [10, 34, 6, 9, 9, 9, 9, 60, 10])

    room = room_sheets(wb, job)                              # LOAI_CAN · CAN_THEO_TANG · TANG_x_MA · TO_DIEN_HINH
    origin_sheets(wb, job)

    sheet(wb, "CHUYEN_TRUC", ["Nhóm", "Mã trục", "Từ tờ", "Tầng", "Đến tờ", "Tầng", "Dời (mm giấy)", "Dời (m thật)", "Ghi chú"],
          [[t["group"], t["tag"], t["from_sheet"], t["from_level"], t["to_sheet"], t["to_level"], t["shift_mm_paper"],
            t.get("shift_m"), "ỨNG VIÊN — đo theo vị trí nhãn, cần rà"]
           for t in sorted(an["plan_riser_shifts"]["new"], key=lambda t: -t["shift_pt"])], [16, 12, 18, 10, 18, 10, 12, 12, 40])

    # ---- CANH_BAO
    rows = [["Tờ in hỏng", x["release"], x["file"], x["group"], x["reason"]] for x in an["plot_errors"]]
    rows += [["Thiếu khung tên", x["release"], x["file"], x["group"], ", ".join(x["missing"])] for x in an["missing_titleblock"]]
    rows += [["Tên file ≠ khung tên", x["release"], x["file"], x["group"], x["titleblock_no"]] for x in an["name_mismatch"]]
    rows += [["Ghi chú treo", x["release"], x["file"], x["group"], x["text"]] for x in an["pending_notes"]]
    rows += [["Khoảng trống dãy số", "new", g["key"], g["group"], ("có ở bộ cũ: " + g["old_title"]) if g["in_old"] else "không có ở bộ cũ"]
             for g in an["completeness"]["number_gaps"]]
    if not an["completeness"]["new_has_drawing_list"]:
        rows.insert(0, ["Không có tờ danh mục bản vẽ", "new", "", "", f"bộ cũ có {an['completeness']['n_old_list_sheets']} tờ danh mục"])
    rows += [["Danh sách bị cắt ở 400 mục", "", k, kind, f"lưu {kept}/{total} — xem PDF tô sai khác"] for k, kind, kept, total in truncated]
    sheet(wb, "CANH_BAO", ["Loại", "Bộ", "File / số hiệu", "Nhóm", "Chi tiết"], rows, [28, 7, 40, 16, 90])

    # ---- DOI_CHUNG (nếu đã chạy scripts/chay_doi_chung.py): lõi đặt cạnh opentakeoff và maiyulao-cad
    ext_summary = job / "ext" / "summary.json"
    if ext_summary.is_file():
        ext = json.loads(ext_summary.read_text(encoding="utf-8"))
        rows = []
        for p in pairs:
            e = ext.get(p["key"])
            if not e:
                continue
            t = ((p.get("diff") or {}).get("text") or {})
            b = t.get("body") or {}
            ot, my = e.get("opentakeoff") or {}, e.get("maiyulao") or {}
            kinds = ot.get("by_kind") or {}
            rows.append([p["key"], p["group"], KIND_LABEL.get(p["kind"], p["kind"]), p["levels"],
                         b.get("changed"), b.get("added"), b.get("removed"),
                         ((p.get("diff") or {}).get("raster") or {}).get("n_body_regions"),
                         ot.get("n_changes"), kinds.get("added"), kinds.get("removed"), kinds.get("modified"),
                         kinds.get("title_block"), ot.get("n_hints"), ot.get("confidence"), ot.get("seconds"),
                         my.get("total_a"), my.get("total_b"), my.get("added"), my.get("removed"), my.get("modified"),
                         my.get("unchanged"), ot.get("error") or my.get("error") or ""])
        sheet(wb, "DOI_CHUNG",
              ["Số hiệu", "Nhóm", "Loại tờ", "Tầng", "Lõi: SỬA", "Lõi: THÊM", "Lõi: BỎ", "Lõi: vùng tuyến / thiết bị",
               "OT: tổng vùng", "OT: thêm", "OT: bỏ", "OT: sửa", "OT: khung tên", "OT: đám mây gợi ý",
               "OT: độ tin căn chỉnh", "OT: giây", "MYL: thực thể cũ", "MYL: thực thể mới", "MYL: thêm",
               "MYL: bỏ", "MYL: sửa (gồm đổi màu)", "MYL: giữ", "Lỗi công cụ"],
              rows, [20, 16, 20, 12] + [10] * 18 + [40])

    quantity_sheet(wb, job)
    electrical_sheets(wb, job)
    cad_sheets(wb, job)
    cad_quantity_sheet(wb, job)
    stale = source_sheet(wb, job)
    out = job / "thay-doi.xlsx"
    try:
        wb.save(out)
    except PermissionError:                      # file đang mở trong Excel: ghi sang tên có giờ, không đè
        import time
        out = job / f"thay-doi-{time.strftime('%H%M')}.xlsx"
        wb.save(out)
    print(f"{out}")
    print("  nguồn: " + ("; ".join(stale) if stale else "mọi tệp nguồn khớp đầu vào"))
    print(f"  sổ bản vẽ: {len(pairs)} dòng · thay đổi chữ: {n_text_rows} dòng (vùng vẽ: SỬA {body['changed']} · THÊM {body['added']} · BỎ {body['removed']}) · "
          f"cặp bị cắt danh sách: {len({t[0] for t in truncated})}")
    if room:
        print(f"  loại căn: tờ điển hình cũ {room['n_typical']['old']} · mới {room['n_typical']['new']} | mã trên mặt bằng cũ "
              f"{len(room['codes_old'])} · mới {len(room['codes_new'])} (trùng {len(room['common'])}, mới thêm {len(room['added'])}, "
              f"bị bỏ {len(room['removed'])}) | tổng căn cũ {room['total']['old']} · mới {room['total']['new']}")
    else:
        print("  loại căn: chưa có room_schedule.json — bỏ qua 4 sheet LOAI_CAN / CAN_THEO_TANG / TANG_x_MA / TO_DIEN_HINH")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
