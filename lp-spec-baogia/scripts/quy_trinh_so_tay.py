# -*- coding: utf-8 -*-
"""Sinh references/quy-trinh-trien-khai.md TỪ DỮ LIỆU của gói Sổ tay BIM của đơn vị.

  py -3.13 quy_trinh_so_tay.py [--so-tay "<thư mục So_Tay_BIM_HST_AI>"] [--ra "<tệp .md>"]

Với từng quy trình trong QUY_TRINH: in cây mục theo đúng thứ tự sổ tay (sotay_sections.json),
mỗi mục một dòng gồm tên nguyên văn, trang, mã chunk, bảng và hình gắn kèm (quan hệ CO_BANG,
CO_HINH). Quy trình nào có lưu đồ thì chèn danh sách ô, mũi tên, trách nhiệm từ
sotay_flowcharts.jsonl kèm nhãn "AI đọc ảnh, chưa có người duyệt".
Thứ tự bước được đối chiếu với quan hệ LA_BUOC_CUA và BUOC_KE_TIEP; lệch thì thoát mã 1.
Không có diễn giải riêng của script: chữ trong tệp là tên mục, câu trích nguyên văn, hoặc chữ
chép từ lưu đồ. Thiếu tệp dữ liệu thì thoát mã 1, nêu rõ thiếu gì.

Đường dẫn sổ tay: --so-tay, hoặc biến môi trường SOTAY_DIR, hoặc SO_TAY_MAC_DINH."""
from __future__ import annotations

import argparse
import collections
import io
import json
import os
import re
import sys
from dataclasses import dataclass, field
from typing import Iterable

SO_TAY_MAC_DINH = r"D:\61.SetupAgent-cde\Data Governance\So_Tay_BIM_HST_AI"
NHAN_LUU_DO = "AI đọc ảnh, chưa có người duyệt"
# mục gốc của từng quy trình, theo thứ tự chương; tên hiển thị lấy từ dữ liệu, không viết tay
QUY_TRINH: tuple[str, ...] = ("3.3.2", "4.3.2", "5.3.1", "5.3.2", "5.3.3", "5.3.5", "5.3.6", "6.3", "7.2", "7.3.2")
# tệp bắt buộc để dựng tệp này; lap_bep.py chỉ cần các tệp không có lưu đồ
TEP_DU_LIEU: tuple[str, ...] = (
    "sotay_sections.json",
    "sotay_chunks.jsonl",
    "sotay_tables.jsonl",
    "sotay_figures.jsonl",
    "sotay_relations.jsonl",
    "sotay_flowcharts.jsonl",
)
RE_BUOC_TIEU_DE = re.compile(r"^Bước\s+(\d+(?:\.\d+)*)\.")
RE_BUOC_TRONG_CHUNK = re.compile(r"^[-+ ]*(Bước\s+(\d+(?:\.\d+)*)\.\s.*)$")


@dataclass(frozen=True)
class SoTay:
    """Dữ liệu sổ tay đã nạp, chỉ đọc."""

    thu_muc: str
    doc_id: str
    sections: dict[str, dict]
    chunks: dict[str, dict]  # khoá = mã chunk rút gọn (bỏ tiền tố doc_id)
    chunks_by_section: dict[str, list[dict]]
    tables: dict[int, dict]
    figures: dict[int, dict]
    rels: list[dict]
    flowcharts: list[dict] = field(default_factory=list)

    def short(self, chunk: dict) -> str:
        return chunk["id"].split("::", 1)[1]


def doc_jsonl(duong: str) -> list[dict]:
    with open(duong, encoding="utf-8") as f:
        return [json.loads(dong) for dong in f if dong.strip()]


def load_so_tay(thu_muc: str, bat_buoc: Iterable[str] = TEP_DU_LIEU) -> SoTay:
    """Nạp dữ liệu sổ tay. Thiếu thư mục hoặc tệp thì thoát mã 1, liệt kê đủ các tệp thiếu."""
    if not os.path.isdir(thu_muc):
        sys.exit(f"Không thấy thư mục dữ liệu sổ tay: {thu_muc}")
    bat_buoc = tuple(bat_buoc)
    thieu = [t for t in bat_buoc if not os.path.isfile(os.path.join(thu_muc, t))]
    if thieu:
        sys.exit(f"Thiếu tệp dữ liệu sổ tay trong {thu_muc}: " + ", ".join(thieu))

    def p(ten: str) -> str:
        return os.path.join(thu_muc, ten)

    with open(p("sotay_sections.json"), encoding="utf-8") as f:
        s = json.load(f)
    chunks_list = doc_jsonl(p("sotay_chunks.jsonl"))
    chunks = {c["id"].split("::", 1)[1]: c for c in chunks_list}
    by_section: dict[str, list[dict]] = collections.defaultdict(list)
    for c in chunks_list:
        by_section[c["section_id"]].append(c)
    tables = {int(t["no"]): t for t in doc_jsonl(p("sotay_tables.jsonl")) if t.get("no")}
    figures = {int(x["no"]): x for x in doc_jsonl(p("sotay_figures.jsonl"))}
    rels = doc_jsonl(p("sotay_relations.jsonl"))
    flowcharts = doc_jsonl(p("sotay_flowcharts.jsonl")) if "sotay_flowcharts.jsonl" in bat_buoc else []
    return SoTay(thu_muc, s["doc_id"], {x["id"]: x for x in s["sections"]}, chunks, dict(by_section), tables, figures, rels, flowcharts)


def tron_trang(a: int, b: int) -> str:
    return f"{a}" if a == b else f"{a}–{b}"


def buoc_theo_quan_he(st: SoTay) -> dict[str, list[str]]:
    """Mục chứa các bước → thứ tự bước theo chuỗi BUOC_KE_TIEP (mã mục rút gọn)."""
    tien = f"{st.doc_id}::S::"
    thuoc = collections.defaultdict(list)
    for r in st.rels:
        if r["p"] == "LA_BUOC_CUA":
            thuoc[r["o"].replace(tien, "")].append(r["s"].replace(tien, ""))
    ke_tiep = {r["s"].replace(tien, ""): r["o"].replace(tien, "") for r in st.rels if r["p"] == "BUOC_KE_TIEP"}
    ket_qua: dict[str, list[str]] = {}
    for cha, ds in thuoc.items():
        dau = [b for b in ds if b not in set(ke_tiep.values())]
        chuoi: list[str] = []
        cur = dau[0] if dau else None
        while cur is not None and cur not in chuoi:
            chuoi.append(cur)
            cur = ke_tiep.get(cur)
        ket_qua[cha] = chuoi if set(chuoi) == set(ds) else sorted(ds)
    return ket_qua


def kiem_thu_tu_buoc(st: SoTay) -> list[str]:
    """Thứ tự các mục Bước trong cây mục phải trùng chuỗi BUOC_KE_TIEP. Trả về danh sách lỗi."""
    loi = []
    for cha, chuoi in buoc_theo_quan_he(st).items():
        trong_cay = [c for c in st.sections[cha]["children"] if c in chuoi]
        if trong_cay != chuoi:
            loi.append(f"{cha}: cây mục {trong_cay} khác chuỗi BUOC_KE_TIEP {chuoi}")
    return loi


def bang_hinh_gan_kem(st: SoTay) -> tuple[dict[str, list[int | str]], dict[str, list[int]]]:
    """Mục → các Bảng (CO_BANG) và số Hình (CO_HINH) gắn với mục đó.
    Bảng có số thì là số nguyên; bảng không đánh số (mã BX1…) giữ nguyên mã chuỗi, không đổi thành số."""
    tien = f"{st.doc_id}::"
    bang: dict[str, list[int | str]] = collections.defaultdict(list)
    hinh: dict[str, list[int]] = collections.defaultdict(list)
    for r in st.rels:
        if r["p"] in ("CO_BANG", "CO_HINH"):
            sec = r["s"].replace(tien + "S::", "")
            doi_tuong = r["o"].replace(tien, "")
            if r["p"] == "CO_HINH":
                hinh[sec].append(int(re.sub(r"\D", "", doi_tuong)))
            else:
                m = re.fullmatch(r"B(\d+)", doi_tuong)
                bang[sec].append(int(m.group(1)) if m else doi_tuong)
    return bang, hinh


def cay_muc(st: SoTay, goc: str) -> list[tuple[int, str]]:
    """Duyệt tiền thứ tự cây mục từ gốc: (độ sâu, mã mục), đúng thứ tự `children` của sổ tay."""
    ra: list[tuple[int, str]] = []

    def di(ma: str, sau: int) -> None:
        ra.append((sau, ma))
        for con in st.sections[ma]["children"]:
            di(con, sau + 1)

    di(goc, 0)
    return ra


def dong_buoc_trong_chunk(st: SoTay, ma: str) -> list[tuple[dict, str]]:
    """Các dòng "Bước N. …" nằm trong chữ của chunk (không phải mục riêng); trả (chunk, dòng nguyên văn).
    Bỏ dòng mang đúng số bước của chính mục đó (đã có ở tên mục)."""
    sec = st.sections[ma]
    m_tieu_de = RE_BUOC_TIEU_DE.match(sec["title"])
    so_cua_muc = m_tieu_de.group(1) if m_tieu_de else None
    ra = []
    for c in st.chunks_by_section.get(ma, []):
        if c["type"] != "text":
            continue
        for dong in c["text"].split("\n"):
            m = RE_BUOC_TRONG_CHUNK.match(dong)
            if m and m.group(2) != so_cua_muc:
                ra.append((c, m.group(1).strip()))
    return ra


def so_nguyen_van(s: str) -> str:
    """Dòng trích đặt trong dấu nháy kép thẳng: dữ liệu sổ tay không có nháy kép thẳng nên không cần thoát."""
    if '"' in s:
        raise ValueError(f"Câu trích có nháy kép thẳng, không đặt vào mẫu trích được: {s[:60]}")
    return s


def nhan_bang(x: int | str) -> str:
    return f"Bảng {x}" if isinstance(x, int) else f"bảng không đánh số {x}"


def dong_muc(st: SoTay, ma: str, sau: int, bang: dict[str, list[int | str]], hinh: dict[str, list[int]]) -> list[str]:
    sec = st.sections[ma]
    chunks = st.chunks_by_section.get(ma, [])
    ds = ", ".join(f"`{st.short(c)}`" for c in chunks) if chunks else "không có chunk riêng"
    tieu_de = re.sub(r"^\*", r"\\*", sec["title"])  # tên mục dạng "* …" thoát dấu * để Markdown không hiểu nhầm là in đậm
    phan = [f"**{tieu_de}**", f"mục `{ma}`", f"tr.{tron_trang(sec['page_start'], sec['page_end'])}", f"chunk: {ds}"]
    if bang.get(ma):
        phan.append(", ".join(nhan_bang(n) for n in sorted(set(bang[ma]), key=lambda x: (isinstance(x, str), x if isinstance(x, int) else 0, str(x)))))
    if hinh.get(ma):
        phan.append(", ".join(f"Hình {n}" for n in sorted(set(hinh[ma]))))
    thut = "  " * sau
    ra = [f"{thut}- " + " · ".join(phan)]
    for c, dong in dong_buoc_trong_chunk(st, ma):
        ra.append(f"{thut}  - Bước nằm trong chữ của chunk (Trích `{st.short(c)}` tr.{tron_trang(c['page_start'], c['page_end'])}): \"{so_nguyen_van(dong)}\"")
    return ra


def thuoc_cay(st: SoTay, ma: str, goc: str) -> bool:
    while ma:
        if ma == goc:
            return True
        ma = st.sections[ma]["parent"]
    return False


def khoi_luu_do(st: SoTay, lu: dict) -> list[str]:
    nodes = {n["id"]: n for n in lu["nodes"]}
    ra = [f"### Lưu đồ Bảng {lu['no']} — {lu['title']} (tr.{tron_trang(lu['pages'][0], lu['pages'][-1])})", "",
          f"**{NHAN_LUU_DO}.** Nguồn dữ liệu `{lu['id'].split('::', 1)[1]}`; ảnh: " + ", ".join(f"`{a}`" for a in lu["images"]) + f"; bảng nằm ở mục `{st.tables[lu['no']]['section_id']}`.", ""]
    ra += ["| Ô | Loại | Chữ trong ô | TT | Trách nhiệm |", "|---|---|---|---|---|"]
    for n in lu["nodes"]:
        ra.append(f"| {n['id']} | {n['kind']} | «{n['text']}» | {n.get('tt') or ''} | {n.get('owner') or ''} |")
    ra += ["", "Mũi tên:", ""]
    for e in lu["edges"]:
        mui = f"—[{e['label']}]→" if e["label"] else "→"
        ra.append(f"- {e['from']} «{nodes[e['from']]['text']}» {mui} {e['to']} «{nodes[e['to']]['text']}»")
    cho_khong_doc = list(lu.get("unreadable") or []) + [f"ô {n['id']} chưa chắc" for n in lu["nodes"] if n.get("unsure")] + [f"mũi tên {e['from']}→{e['to']} chưa chắc" for e in lu["edges"] if e.get("unsure")]
    if cho_khong_doc:
        ra += ["", "Ghi chú của người chép (nguyên văn trong `unreadable` hoặc cờ `unsure`):", ""] + [f"- {x}" for x in cho_khong_doc]
    ra.append("")
    return ra


@dataclass
class ThongKe:
    goc: str
    so_muc: int = 0
    so_buoc: int = 0
    so_chunk: int = 0
    so_luu_do: int = 0


def dung_tai_lieu(st: SoTay) -> tuple[list[str], list[ThongKe]]:
    bang, hinh = bang_hinh_gan_kem(st)
    thong_ke: list[ThongKe] = []
    than: list[str] = []
    da_dung_luu_do: set[int] = set()
    for stt, goc in enumerate(QUY_TRINH, 1):
        if goc not in st.sections:
            sys.exit(f"Sổ tay không có mục {goc} — sửa QUY_TRINH cho khớp bản sổ tay đang dùng.")
        g = st.sections[goc]
        tk = ThongKe(goc)
        than += [f"## {stt}. {g['title']}", "",
                 f"Mục gốc `{goc}`, tr.{tron_trang(g['page_start'], g['page_end'])}; đường dẫn: {' › '.join(duong_muc(st, goc))}.", ""]
        ds_cay = cay_muc(st, goc)
        for sau, ma in ds_cay:
            than += dong_muc(st, ma, sau, bang, hinh)
            tk.so_muc += 1
            sec = st.sections[ma]
            if RE_BUOC_TIEU_DE.match(sec["title"]):
                tk.so_buoc += 1
            tk.so_buoc += len(dong_buoc_trong_chunk(st, ma))
            tk.so_chunk += len(st.chunks_by_section.get(ma, []))
        than.append("")
        for lu in st.flowcharts:
            sec_bang = st.tables[lu["no"]]["section_id"]
            if thuoc_cay(st, sec_bang, goc) and lu["no"] not in da_dung_luu_do:
                than += khoi_luu_do(st, lu)
                da_dung_luu_do.add(lu["no"])
                tk.so_luu_do += 1
        thong_ke.append(tk)
    chua = [lu["no"] for lu in st.flowcharts if lu["no"] not in da_dung_luu_do]
    if chua:
        sys.exit(f"Lưu đồ Bảng {chua} không thuộc quy trình nào trong QUY_TRINH — thêm mục gốc chứa bảng đó.")
    return than, thong_ke


def duong_muc(st: SoTay, ma: str) -> list[str]:
    """Tên các mục từ chương xuống tới mục `ma` (nguyên văn tên mục trong sổ tay)."""
    duong = []
    while ma:
        duong.append(st.sections[ma]["title"])
        ma = st.sections[ma]["parent"]
    return list(reversed(duong))


def main() -> int:
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--so-tay", default=os.environ.get("SOTAY_DIR", SO_TAY_MAC_DINH))
    ap.add_argument("--ra", default=os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "references", "quy-trinh-trien-khai.md"))
    a = ap.parse_args()
    st = load_so_tay(a.so_tay)
    loi = kiem_thu_tu_buoc(st)
    if loi:
        sys.exit("Thứ tự bước trong cây mục lệch quan hệ BUOC_KE_TIEP:\n" + "\n".join(loi))
    than, tk = dung_tai_lieu(st)
    dau = ["# Quy trình triển khai BIM theo Sổ tay BIM của đơn vị", "",
           f"Tệp này do `scripts/quy_trinh_so_tay.py` sinh từ dữ liệu ở `{a.so_tay}`. Không sửa tay; sổ tay đổi bản thì chạy lại.", "",
           f"Cách đọc: mỗi dòng là một mục của sổ tay, đúng thứ tự trong sổ tay (cây mục, đối chiếu quan hệ `LA_BUOC_CUA` và `BUOC_KE_TIEP`). Tên mục in đậm là nguyên văn. Mã chunk viết rút gọn, bỏ tiền tố `{st.doc_id}::`. "
           "Câu đặt trong dấu nháy kép thẳng, đứng sau chữ **Trích** và mã chunk, là câu nguyên văn của chunk đó. Chữ nằm giữa hai dấu ngoặc kép góc là chữ chép từ ảnh lưu đồ.", "",
           f"Lưu đồ: **{NHAN_LUU_DO}**. Ô, mũi tên và trách nhiệm trong lưu đồ do mô hình ngôn ngữ chép từ ảnh (`sotay_flowcharts.jsonl`), chưa ai đối chiếu với ảnh; khi trích dẫn ra ngoài phải kèm nhãn này.", "",
           "## Tóm tắt", "", "| # | Quy trình (mục gốc) | Trang | Số mục | Số bước | Số chunk | Lưu đồ |", "|---|---|---|---|---|---|---|"]
    for stt, t in enumerate(tk, 1):
        g = st.sections[t.goc]
        dau.append(f"| {stt} | {g['title']} (`{t.goc}`) | {tron_trang(g['page_start'], g['page_end'])} | {t.so_muc} | {t.so_buoc} | {t.so_chunk} | {t.so_luu_do} |")
    dau.append(f"| | **Cộng** | | {sum(t.so_muc for t in tk)} | {sum(t.so_buoc for t in tk)} | {sum(t.so_chunk for t in tk)} | {sum(t.so_luu_do for t in tk)} |")
    dau.append("")
    noi_dung = "\n".join(dau + than) + "\n"
    with open(a.ra, "w", encoding="utf-8", newline="\n") as f:
        f.write(noi_dung)
    for t in tk:
        print(f"{t.goc:7} mục {t.so_muc:3}  bước {t.so_buoc:2}  chunk {t.so_chunk:3}  lưu đồ {t.so_luu_do}")
    print(f"Cộng    mục {sum(t.so_muc for t in tk)}  bước {sum(t.so_buoc for t in tk)}  chunk {sum(t.so_chunk for t in tk)}  lưu đồ {sum(t.so_luu_do for t in tk)}")
    print(f"đã ghi {a.ra} ({len(noi_dung.splitlines())} dòng)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
