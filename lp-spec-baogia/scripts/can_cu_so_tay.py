# -*- coding: utf-8 -*-
"""Sinh references/can-cu-so-tay.md TỪ DỮ LIỆU của gói Sổ tay BIM của đơn vị (không chép theo trí nhớ).

  py -3.13 can_cu_so_tay.py [--so-tay "<thư mục So_Tay_BIM_HST_AI>"] [--ra "<tệp .md>"]

Phần 1: các bảng của sổ tay dùng khi viết phạm vi, điều khoản, lộ trình — tên bảng, mục, trang lấy từ sotay_tables.jsonl.
Phần 2: văn bản pháp lý sổ tay viện dẫn — lấy từ quan hệ VIEN_DAN trong sotay_relations.jsonl.
Thiếu tệp dữ liệu hoặc thiếu một bảng trong danh sách thì thoát mã 1, nêu rõ thiếu gì."""
import argparse
import collections
import io
import json
import os
import sys

SO_TAY_MAC_DINH = r"D:\61.SetupAgent-cde\Data Governance\So_Tay_BIM_HST_AI"
# số bảng → dùng để làm gì khi báo giá (tên bảng thật được đọc từ dữ liệu, in ở cột bên cạnh)
BANG_DUNG = [
    ("46", "Ghi mức LOD-G của từng bộ môn trong phạm vi"),
    ("48", "Liệt kê hạng mục không xét chính xác"),
    ("49", "Liệt kê hạng mục loại trừ, không dựng"),
    ("50", "Đối tượng mô hình Kiến trúc → cột phạm vi"),
    ("51", "Đối tượng mô hình Kết cấu → cột phạm vi"),
    ("52", "Đối tượng mô hình cơ điện → cột phạm vi"),
    ("53", "Kế hoạch phối hợp → sheet lộ trình"),
    ("55", "Kiểm soát xung đột: tầng hầm"),
    ("56", "Kiểm soát xung đột: khối đế, tầng gom, tầng chuyển"),
    ("57", "Kiểm soát xung đột: tầng điển hình"),
    ("58", "Kiểm soát xung đột: tầng mái"),
    ("59", "Kiểm soát xung đột: phòng kỹ thuật hệ thống chính"),
    ("70", "Thông tin phi hình học LOD-I, khi chủ đầu tư yêu cầu dữ liệu hoàn công"),
    ("74", "Sản phẩm bàn giao → điều khoản bàn giao"),
    ("86", "Việc BIM phải làm ở giai đoạn đấu thầu"),
    ("88", "Đánh giá yêu cầu BIM của hồ sơ mời thầu trước khi ra giá"),
    ("89", "Các khoản chi phí BIM phải nêu khi báo giá"),
    ("90", "Câu hỏi làm rõ với chủ đầu tư"),
    ("93", "Tiêu chí chất lượng mô hình: thiết kế cơ sở"),
    ("94", "Tiêu chí chất lượng mô hình: thiết kế kỹ thuật"),
    ("95", "Tiêu chí chất lượng mô hình: thi công"),
    ("96", "Tiêu chí chất lượng mô hình: hoàn công, bàn giao"),
]


def doc_jsonl(duong: str) -> list[dict]:
    if not os.path.isfile(duong):
        sys.exit(f"Thiếu tệp dữ liệu sổ tay: {duong}")
    with open(duong, encoding="utf-8") as f:
        return [json.loads(dong) for dong in f if dong.strip()]


def phan_bang(thu_muc: str) -> list[str]:
    bang = {str(b["no"]): b for b in doc_jsonl(os.path.join(thu_muc, "sotay_tables.jsonl")) if b.get("no")}
    thieu = [so for so, _ in BANG_DUNG if so not in bang]
    if thieu:
        sys.exit("Sổ tay không có các bảng: " + ", ".join(thieu) + " — sửa danh sách BANG_DUNG cho khớp bản sổ tay đang dùng.")
    ra = ["| Bảng | Tên bảng trong sổ tay | Mục | Trang | Dùng khi báo giá |", "|---|---|---|---|---|"]
    for so, dung in BANG_DUNG:
        b = bang[so]
        trang = b["page_start"] if b["page_start"] == b["page_end"] else f"{b['page_start']}–{b['page_end']}"
        ra.append(f"| {so} | {b['title']} | {b['section_id']} | {trang} | {dung} |")
    return ra


def phan_van_ban(thu_muc: str) -> list[str]:
    thuc_the = {e["id"]: e for e in doc_jsonl(os.path.join(thu_muc, "sotay_entities.jsonl")) if e.get("type") == "van_ban"}
    vien_dan = collections.defaultdict(list)
    for q in doc_jsonl(os.path.join(thu_muc, "sotay_relations.jsonl")):
        if q["p"] == "VIEN_DAN":
            vien_dan[q["o"]].append(q["s"].split("::", 1)[1])
    ra = ["| Văn bản | Loại | Số lần sổ tay viện dẫn | Viện dẫn tại (mã chunk của sổ tay) |", "|---|---|---|---|"]
    for ma, ds in sorted(vien_dan.items(), key=lambda x: (-len(x[1]), x[0])):
        e = thuc_the.get(ma, {})
        noi = ", ".join(f"`{x}`" for x in ds[:6]) + (" …" if len(ds) > 6 else "")
        ra.append(f"| {e.get('name', ma.replace('VB::', ''))} | {e.get('loai', '')} | {len(ds)} | {noi} |")
    return ra


def main() -> int:
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--so-tay", default=os.environ.get("SOTAY_DIR", SO_TAY_MAC_DINH))
    ap.add_argument("--ra", default=os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "references", "can-cu-so-tay.md"))
    a = ap.parse_args()
    if not os.path.isdir(a.so_tay):
        sys.exit(f"Không thấy thư mục dữ liệu sổ tay: {a.so_tay}")
    d = ["# Căn cứ từ Sổ tay BIM của đơn vị", "",
         f"Tệp này do `scripts/can_cu_so_tay.py` sinh từ dữ liệu ở `{a.so_tay}`. Không sửa tay; sổ tay đổi bản thì chạy lại.", "",
         "## 1. Bảng của sổ tay dùng khi viết phạm vi, điều khoản, lộ trình", ""]
    d += phan_bang(a.so_tay)
    d += ["", "Đọc nguyên văn một bảng: `py -3.13 \"<thư mục sổ tay>\\sotay_search.py\" \"Bảng 46\" --type table`, hoặc công cụ MCP `sotay_get_table`.", "",
          "## 2. Văn bản pháp lý sổ tay viện dẫn", "",
          "Gói dữ liệu chỉ có phần sổ tay trích dẫn các văn bản này. VĂN BẢN GỐC (kể cả quyết định BIM mới của Bộ Xây dựng) KHÔNG nằm trong gói: "
          "khi báo giá cần dẫn một điều khoản cụ thể thì phải có bản gốc, không suy từ phần trích.", ""]
    d += phan_van_ban(a.so_tay)
    d.append("")
    with open(a.ra, "w", encoding="utf-8") as f:
        f.write("\n".join(d))
    print("\n".join(d))
    return 0


if __name__ == "__main__":
    sys.exit(main())
