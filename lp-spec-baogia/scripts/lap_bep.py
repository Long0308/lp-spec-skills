# -*- coding: utf-8 -*-
"""Dựng KHUNG BEP của một dự án từ Sổ tay BIM của đơn vị và dữ liệu dự án (du_an/<mã>.py).

  py -3.13 lap_bep.py --du-an da1 --ra "<tệp .md ra>" [--so-tay "<thư mục So_Tay_BIM_HST_AI>"]

Đề mục lấy đúng theo những gì sổ tay nêu BEP phải có, đọc từ chunk:
  Phần A  mục 5.3.1 tiểu mục b "Cập nhật BEP dự án" (giai đoạn thi công): các tiểu mục đánh dấu *
  Phần B  chunk 3.3.2/b/B4 "Lập kế hoạch triển khai BIM (BEP)": các nội dung phải thống nhất
  Phần C  chunk 9.1.1: nội dung BEP khi yêu cầu BIM của chủ đầu tư chưa rõ
  Phần D  các chỗ khác sổ tay nói là khai báo, thống nhất hoặc nộp trong BEP (câu chọn sẵn, script kiểm có trong chunk)
  Phần E  "Ngoài sổ tay (đề xuất, chưa có căn cứ)": BEP thường có mà sổ tay không nêu, không trộn vào thân
Dưới mỗi đề mục: (1) câu trích nguyên văn kèm mã chunk; (2) phần điền của dự án lấy từ du_an/<mã>.py khi có số liệu;
(3) chỗ dự án chưa có dữ liệu ghi [CHƯA CÓ — cần <ai> cung cấp], không tự điền.
Thiếu tệp dữ liệu sổ tay hoặc dữ liệu dự án thì thoát mã 1, nêu rõ thiếu gì.

Đường dẫn sổ tay: --so-tay, hoặc biến môi trường SOTAY_DIR, hoặc SO_TAY_MAC_DINH."""
from __future__ import annotations

import argparse
import io
import os
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

sys.dont_write_bytecode = True  # không ghi __pycache__ vào du_an/ và core/
RAT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(RAT_DIR))
sys.path.insert(0, str(RAT_DIR.parent / "core"))

from quy_trinh_so_tay import SO_TAY_MAC_DINH, SoTay, bang_hinh_gan_kem, load_so_tay, tron_trang  # noqa: E402

from lp_baogia import load_project  # noqa: E402
from lp_baogia.project import Project  # noqa: E402

TEP_CAN = ("sotay_sections.json", "sotay_chunks.jsonl", "sotay_tables.jsonl", "sotay_figures.jsonl", "sotay_relations.jsonl")
CHUA_CO = "CHƯA CÓ"
# số đề mục tối thiểu phải đọc ra từ sổ tay; ít hơn nghĩa là sổ tay đổi bản hoặc chunk đổi chữ
TOI_THIEU_A, TOI_THIEU_B, TOI_THIEU_C = 6, 9, 5


@dataclass(frozen=True)
class Trich:
    """Một câu trích nguyên văn: mã chunk rút gọn, trang, câu."""

    chunk: str
    trang: str
    cau: str


@dataclass
class Fill:
    """Phần điền của dự án: dòng Markdown và danh sách chỗ chưa có dữ liệu (nội dung, ai cung cấp)."""

    dong: list[str] = field(default_factory=list)
    thieu: list[tuple[str, str]] = field(default_factory=list)


@dataclass
class DeMuc:
    ma: str
    ten: str
    nguon: list[str]  # mã chunk nguồn (rút gọn)
    muc: str | None = None  # mã mục của sổ tay
    trich: list[Trich] = field(default_factory=list)
    ghi_chu_bang: list[str] = field(default_factory=list)
    fill: Fill = field(default_factory=Fill)
    nhan: str | None = None  # ghi chú đặt cạnh tiêu đề (vd đề xuất, chưa có căn cứ)


def nw(s: str) -> str:
    return re.sub(r"\s+", " ", s or "").strip()


def vn(x: float) -> str:
    return f"{x:,.0f}".replace(",", ".")


def sach(s: str) -> str:
    """Chữ lấy từ dữ liệu dự án: gộp xuống dòng, đổi nháy kép thẳng thành nháy cong để không lẫn với câu trích."""
    s = nw(s)
    while '"' in s:
        s = s.replace('"', "“", 1)
        s = s.replace('"', "”", 1)
    return s


# ---------------------------------------------------------------- đọc câu trích từ chunk
def chunk_cua(st: SoTay, ma: str) -> dict:
    c = st.chunks.get(ma)
    if c is None:
        sys.exit(f"Sổ tay không có chunk {ma} — sổ tay đổi bản hoặc mã sai.")
    return c


def trang_chunk(c: dict) -> str:
    return tron_trang(c["page_start"], c["page_end"])


def trich_cac_dong(st: SoTay, ma: str) -> list[Trich]:
    """Mọi dòng chữ của chunk văn bản, bỏ dấu đầu dòng '- ' và dòng nhãn hình '[Hình …]'."""
    c = chunk_cua(st, ma)
    ra = []
    for dong in c["text"].split("\n"):
        d = re.sub(r"^[-+ ]+", "", dong).strip() if dong.lstrip().startswith(("-", "+")) else dong.strip()
        if d and not d.startswith("[Hình"):
            ra.append(Trich(ma, trang_chunk(c), d))
    return ra


def trich_dong_chua(st: SoTay, ma: str, needle: str) -> Trich:
    """Dòng của chunk có chứa needle (bỏ dấu đầu dòng)."""
    c = chunk_cua(st, ma)
    for dong in c["text"].split("\n"):
        if needle in dong:
            return Trich(ma, trang_chunk(c), re.sub(r"^[-+ ]+", "", dong).strip())
    sys.exit(f"Chunk {ma} không có dòng chứa: {needle}")


def trich_cum(st: SoTay, ma: str, needle: str) -> Trich:
    """Cụm chữ nguyên văn (dùng cho chunk bảng, nơi cả dòng là một hàng bảng quá dài)."""
    c = chunk_cua(st, ma)
    if nw(needle) not in nw(c["text"]):
        sys.exit(f"Chunk {ma} không chứa cụm: {needle}")
    return Trich(ma, trang_chunk(c), nw(needle))


def cot_bang(st: SoTay, so: int) -> list[str]:
    """Tên các cột của bảng, đọc từ hàng tiêu đề Markdown của chunk đầu tiên."""
    c = st.chunks.get(f"B{so}::r1")
    if c is None:
        return []
    for dong in c["text"].split("\n"):
        if dong.startswith("|"):
            return [nw(x) for x in dong.strip().strip("|").split("|") if nw(x)]
    return []


def thong_tin_bang(st: SoTay, so: int) -> tuple[list[Trich], str]:
    c = chunk_cua(st, f"B{so}::r1")
    cau_dau = c["text"].split("\n")[0].strip()
    cot = cot_bang(st, so)
    ghi = f"Bảng {so} (tr.{trang_chunk(c)}), chunk " + ", ".join(f"`{k}`" for k in st.chunks if k.startswith(f"B{so}::r")) + (f"; cột: {' · '.join(cot)}" if cot else "")
    return [trich_cum(st, f"B{so}::r1", cau_dau)], ghi


# ---------------------------------------------------------------- bộ truy cập dữ liệu dự án
@dataclass(frozen=True)
class Ctx:
    p: Project
    ma: str

    def nguon(self, truong: str) -> str:
        return f"_(nguồn: du_an/{self.ma}.py · {truong})_"

    def du_lieu(self, chu: str, truong: str) -> str:
        return f"  - {sach(chu)} {self.nguon(truong)}"

    def hoi(self, chu_de: str):
        return next((q for q in self.p.questions.rows if q.topic == chu_de), None)

    def quy_trinh(self, *dau: str):
        """Hàng của bảng quy trình trong báo giá có cột căn cứ bắt đầu bằng một trong các mục sổ tay `dau`."""
        return [r for r in self.p.process.rows if r.reference.startswith(dau)]

    def dieu_kien(self, dau: str) -> str | None:
        return next((x for x in self.p.conditions.items if x.startswith(dau)), None)

    def khoi(self) -> list[tuple[str, str, str, float, int]]:
        nhom: dict[str, list] = {}
        for f in self.p.area.floors:
            nhom.setdefault(f.block, []).append(f)
        return [(k, v[0].name, v[-1].name, sum(x.total for x in v), len(v)) for k, v in nhom.items()]

    def don_gia(self, ma: str):
        return next((r for r in self.p.unit_price.rows if r.code == ma), None)


def thieu(chu: str, ai: str) -> str:
    return f"  - {chu}: [{CHUA_CO} — cần {ai} cung cấp]"


# ---------------------------------------------------------------- phần điền theo đề mục
def f_muc_tieu(c: Ctx) -> Fill:
    f = Fill([c.du_lieu(f"Dự án: {c.p.name} — {c.p.address}", "name, address")])
    for i, o in enumerate(c.p.options, 1):
        f.dong.append(c.du_lieu(f"Phương án báo giá {i}: {o.title}", f"options[{i - 1}].title"))
    q = c.hoi("Phạm vi áp dụng BIM")
    if q:
        f.dong.append(c.du_lieu(f"Hiện trạng yêu cầu BIM của CĐT: {q.reason}", "questions › Phạm vi áp dụng BIM › reason"))
    ai = "Ban chỉ huy công trường và Phòng/Ban BIM"
    chu = "Mục đích, mục tiêu, điều kiện đạt, người chịu trách nhiệm và tiến độ của từng mục tiêu BIM (các cột của Bảng 47)"
    f.dong.append(thieu(chu, ai))
    f.thieu.append((chu, ai))
    return f


def f_lod_g(c: Ctx) -> Fill:
    f = Fill()
    for d in tuple(c.p.construction) + tuple(c.p.mep_systems):
        f.dong.append(f"  - {sach(d.name)} ({d.code}): {sach(d.scope)}")
        f.dong.append(f"    - Hồ sơ và căn cứ trong báo giá: {sach(d.documents)} {c.nguon(f'construction / mep_systems · {d.code}')}")
    for dau, truong in (("3. LOD-G 350", "conditions · điều 3"), ("4. Không dựng", "conditions · điều 4")):
        x = c.dieu_kien(dau)
        if x:
            f.dong.append(c.du_lieu(x, truong))
    q = c.hoi("Yêu cầu LOD 350")
    if q:
        f.dong.append(c.du_lieu(f"Tiêu chuẩn LOD đang giả định trong báo giá, chưa chốt với CĐT: {q.assumption}", "questions › Yêu cầu LOD 350 › assumption"))
    for chu, ai in (("Danh mục hạng mục không xem xét độ chính xác kích thước và vị trí (Bảng 48)", "Phòng/Ban BIM, thống nhất với CĐT"),
                    ("Bảng LOD-G chi tiết từng cấu kiện kèm hình minh hoạ và tiêu chuẩn viện dẫn (Bảng 50, 51, 52)", "Phòng/Ban BIM")):
        f.dong.append(thieu(chu, ai))
        f.thieu.append((chu, ai))
    return f


def f_quy_trinh_phoi_hop(c: Ctx) -> Fill:
    f = Fill()
    for r in c.quy_trinh("5.3.1", "5.3.2"):
        f.dong.append(c.du_lieu(f"{r.step} — {r.task}: {r.content} Bên làm: {r.actor}. Căn cứ trong báo giá: {r.reference}.", f"process › {r.step}"))
    chu, ai = "Vai trò các bên trong quy trình phối hợp BIM của dự án (Hình 52)", "CĐT và Ban chỉ huy công trường"
    f.dong.append(thieu(chu, ai))
    f.thieu.append((chu, ai))
    return f


def f_cde(c: Ctx) -> Fill:
    f = Fill()
    q = c.hoi("CDE")
    if q:
        f.dong.append(c.du_lieu(f"Ghi nhận trong báo giá (giả định, chưa chốt): {q.assumption}", "questions › CDE › assumption"))
    chu, ai = "Nền tảng CDE của dự án theo hợp đồng, hoặc xác nhận dùng hướng dẫn CDE đơn vị khi CĐT không quy định", "CĐT"
    f.dong.append(thieu(chu, ai))
    f.thieu.append((chu, ai))
    return f


def f_ke_hoach_phoi_hop(c: Ctx) -> Fill:
    f = Fill(["  - Khu vực và tầng lấy từ bảng diện tích của dự án, nhóm theo khối " + c.nguon("area.floors"), "",
              "    | TT | Khu vực | Tầng | Ngày họp | Lưu ý |", "    |---|---|---|---|---|"])
    for i, (ten, dau, cuoi, _, _) in enumerate(c.khoi(), 1):
        tang = dau if dau == cuoi else f"{dau} → {cuoi}"
        f.dong.append(f"    | {i} | {sach(ten)} | {sach(tang)} | [{CHUA_CO} — cần Ban chỉ huy công trường cung cấp] | |")
    chu, ai = f"Ngày họp phối hợp BIM của từng khu vực, tầng (cột Ngày họp của Bảng 53, {len(c.khoi())} dòng)", "Ban chỉ huy công trường, theo tiến độ thi công"
    f.thieu.append((chu, ai))
    return f


def f_dat_ten(c: Ctx) -> Fill:
    f = Fill()
    q = c.hoi("Định dạng và tiêu chuẩn tệp")
    if q:
        f.dong.append(c.du_lieu(f"Tên tệp mô hình hiện có trong hồ sơ: {q.reason}", "questions › Định dạng và tiêu chuẩn tệp › reason"))
    chu, ai = "Quy định đặt tên tệp, mô hình, bản vẽ của dự án (theo hợp đồng hoặc hướng dẫn của đơn vị)", "CĐT"
    f.dong.append(thieu(chu, ai))
    f.thieu.append((chu, ai))
    return f


def f_chung_thieu(chu: str, ai: str):
    def ham(_: Ctx) -> Fill:
        return Fill([thieu(chu, ai)], [(chu, ai)])

    return ham


def f_phoi_hop_mo_hinh(c: Ctx) -> Fill:
    f = Fill()
    for r in c.quy_trinh("5.3.2"):
        f.dong.append(c.du_lieu(f"{r.step} — {r.task}: {r.content} Bên làm: {r.actor}.", f"process › {r.step}"))
    return f


def f_phan_mem(c: Ctx) -> Fill:
    f = Fill()
    q = c.hoi("Định dạng và tiêu chuẩn tệp")
    if q:
        f.dong.append(c.du_lieu(f"Mô hình hiện có: {q.reason}", "questions › Định dạng và tiêu chuẩn tệp › reason"))
        f.dong.append(c.du_lieu(f"Giả định trong báo giá, chưa chốt: {q.assumption}", "questions › Định dạng và tiêu chuẩn tệp › assumption"))
    chu, ai = "Danh sách phần mềm và phiên bản dự án thống nhất sử dụng, kể cả phần mềm của các bên", "Phòng/Ban BIM và CĐT"
    f.dong.append(thieu(chu, ai))
    f.thieu.append((chu, ai))
    return f


def f_pham_vi_mo_hinh(c: Ctx) -> Fill:
    f = Fill()
    tong = sum(x.total for x in c.p.area.floors)
    f.dong.append(c.du_lieu(f"Diện tích sàn tính giá {vn(tong)} m² (nguồn diện tích: {c.p.area.source})", "area.floors, area.source"))
    for ten, dau, cuoi, t, n in c.khoi():
        f.dong.append(c.du_lieu(f"Khối {ten}: {dau}" + ("" if dau == cuoi else f" → {cuoi}") + f", {n} tầng, {vn(t)} m²", "area.floors"))
    so_can = sum(sum(v) for v in c.p.area.units_by_tower.values())
    f.dong.append(c.du_lieu(f"Số căn hộ {so_can} ({', '.join(c.p.area.tower_names)} là tên các tháp)", "area.units_by_tower"))
    f.dong.append(c.du_lieu("Bộ môn: " + "; ".join(f"{d.name} ({d.code})" for d in tuple(c.p.construction) + tuple(c.p.mep_systems)), "construction, mep_systems"))
    for i, o in enumerate(c.p.options, 1):
        f.dong.append(c.du_lieu(f"Phương án {i}: {o.title}", f"options[{i - 1}].title"))
    return f


def f_quy_trinh_trien_khai(c: Ctx) -> Fill:
    f = Fill()
    for r in c.p.process.rows:
        if r.step.startswith(("Thi công", "Hoàn công")):
            f.dong.append(c.du_lieu(f"{r.step} — {r.task}. Căn cứ trong báo giá: {r.reference}.", f"process › {r.step}"))
    return f


def f_kiem_tra_nghiem_thu(c: Ctx) -> Fill:
    f = Fill()
    for r in c.p.process.rows:
        if r.step == "Xuyên suốt":
            f.dong.append(c.du_lieu(f"{r.task}: {r.content} Sản phẩm: {r.product}. Căn cứ trong báo giá: {r.reference}.", f"process › {r.step}"))
    return f


def f_tien_do_san_pham(c: Ctx) -> Fill:
    f = Fill()
    x = c.dieu_kien("2. Scope bàn giao")
    if x:
        f.dong.append(c.du_lieu(x, "conditions · điều 2"))
    for r in c.p.roadmap.rows:
        f.dong.append(c.du_lieu(f"Bước lộ trình: {r.name} (căn cứ: {r.basis})", "roadmap.rows"))
    chu, ai = "Ngày bắt đầu và số ngày làm việc từng bước lộ trình, mốc bàn giao theo khu", "nhóm thực hiện BIM (số ngày) và CĐT (mốc bàn giao)"
    f.dong.append(thieu(chu, ai))
    f.thieu.append((chu, ai))
    return f


def f_lod_i(c: Ctx) -> Fill:
    f = Fill()
    q = c.hoi("Dữ liệu LOD-I")
    if q:
        f.dong.append(c.du_lieu(f"Hiện trạng trong hồ sơ: {q.reason}", "questions › Dữ liệu LOD-I › reason"))
    chu, ai = "Nội dung LOD-I và danh mục tham số của từng bộ môn (tham khảo Bảng 70)", "CĐT, hoặc các bên cùng trao đổi để thống nhất nếu hợp đồng không quy định"
    f.dong.append(thieu(chu, ai))
    f.thieu.append((chu, ai))
    return f


def f_thong_tin_chung(c: Ctx) -> Fill:
    f = Fill([c.du_lieu(f"Tên dự án: {c.p.name}", "name"), c.du_lieu(f"Địa chỉ: {c.p.address}", "address")])
    chu, ai = "Đầu mối liên hệ và vai trò từng bên tham gia dự án", "CĐT và Ban chỉ huy công trường"
    f.dong.append(thieu(chu, ai))
    f.thieu.append((chu, ai))
    return f


def f_thay_doi(c: Ctx) -> Fill:
    f = Fill()
    r = c.don_gia("SO_LAN_SUA")
    if r:
        f.dong.append(c.du_lieu(f"Số lần chỉnh sửa theo ý kiến trình duyệt đã gồm trong giá: {r.value} {r.unit} (trạng thái trong báo giá: {r.status})", "unit_price · SO_LAN_SUA"))
    chu, ai = "Quy trình tiếp nhận bản vẽ phát hành lại, cập nhật mô hình và ghi nhận phiên bản", "CĐT và Ban chỉ huy công trường"
    f.dong.append(thieu(chu, ai))
    f.thieu.append((chu, ai))
    return f


# khoá = cụm chữ trong tên đề mục của sổ tay → hàm điền; không khớp thì để [CHƯA CÓ] chung
FILL_A = {"Xác định mục tiêu BIM": f_muc_tieu, "Làm rõ mức độ chi tiết hình học": f_lod_g, "Xây dựng quy trình phối hợp BIM": f_quy_trinh_phoi_hop,
          "Thống nhất môi trường dữ liệu chung": f_cde, "Kế hoạch phối hợp BIM": f_ke_hoach_phoi_hop, "Quy định đặt tên tệp": f_dat_ten}
FILL_B = {"Cấu trúc thư mục": f_chung_thieu("Cấu trúc thư mục trên CDE của dự án", "CĐT và Phòng/Ban BIM"),
          "Quy ước đặt tên": f_dat_ten,
          "Quy trình tải lên": f_chung_thieu("Quy trình tải lên, tải xuống hồ sơ", "CĐT và Phòng/Ban BIM"),
          "Phân quyền truy cập": f_chung_thieu("Phân quyền truy cập theo từng bên", "CĐT và Phòng/Ban BIM"),
          "Trạng thái hồ sơ": f_chung_thieu("Xác nhận áp dụng các trạng thái hồ sơ nêu ở trên cho dự án", "CĐT và Phòng/Ban BIM"),
          "Quy trình review": f_chung_thieu("Quy trình review, comment, issue", "CĐT và Phòng/Ban BIM"),
          "Cách phản hồi": f_chung_thieu("Cách phản hồi và đóng issue", "CĐT và Phòng/Ban BIM"),
          "Quy trình phối hợp mô hình": f_phoi_hop_mo_hinh,
          "Các phần mềm": f_phan_mem}
FILL_C = {"Phạm vi thực hiện mô hình": f_pham_vi_mo_hinh,
          "Quy định BIM dự án": f_chung_thieu("Quy định BIM dự án: quy định đặt tên tệp, quy định đặt tên đối tượng", "CĐT và Phòng/Ban BIM"),
          "Quy trình triển khai BIM": f_quy_trinh_trien_khai, "Checklist kiểm tra": f_kiem_tra_nghiem_thu, "Tiến độ thực hiện": f_tien_do_san_pham}


def chon_fill(bang: dict, ten: str):
    for khoa, ham in bang.items():
        if khoa.lower() in ten.lower():
            return ham
    return f_chung_thieu(f"Nội dung dự án cho đề mục «{ten}»", "bên được giao lập BEP")


# ---------------------------------------------------------------- dựng các đề mục
def dung_phan_a(st: SoTay, c: Ctx, bang: dict[str, list[int]]) -> tuple[list[DeMuc], str]:
    goc = "5.3.1/b"
    sec = st.sections[goc]
    ra = []
    for i, ma in enumerate([x for x in sec["children"] if st.sections[x]["title"].startswith("*")], 1):
        ten = st.sections[ma]["title"].lstrip("* ").strip()
        chunks = [k for k, v in st.chunks.items() if v["section_id"] == ma]
        trich = []
        for k in chunks:
            if st.chunks[k]["type"] == "text":
                trich += trich_cac_dong(st, k)
        ghi = []
        for so in sorted({x for x in bang.get(ma, []) if isinstance(x, int)}):  # bảng không đánh số (BX…) không có ảnh chụp số, bỏ qua ở đây
            tr, g = thong_tin_bang(st, so)
            trich += tr
            ghi.append(g)
        d = DeMuc(f"A{i}", ten, chunks, ma, trich, ghi, chon_fill(FILL_A, ten)(c))
        ra.append(d)
    gioi_thieu = " › ".join(chunk_cua(st, f"{goc}/s~1::t1")["section_path"][1:-1])
    return ra, gioi_thieu


EXTRA_A = {  # câu bổ sung từ chunk khác, gắn vào đề mục theo cụm chữ trong tên đề mục
    "Làm rõ mức độ chi tiết hình học": [("7.3.2/b/s~1::t1", "dong", "Cập nhật BEP dự án, trong đó đệ trình bảng LOD-G")],
    "Quy định đặt tên tệp": [("B94::r1", "cum", "Tên tệp đúng quy ước 7 trường theo BEP")],
}
EXTRA_B = {"Các phần mềm": [("B94::r1", "cum", "Mọi mô hình cùng phiên bản phần mềm theo BEP")]}


def them_extra(st: SoTay, d: DeMuc, bang: dict) -> None:
    for khoa, ds in bang.items():
        if khoa.lower() in d.ten.lower():
            for ma, kieu, needle in ds:
                d.trich.append(trich_dong_chua(st, ma, needle) if kieu == "dong" else trich_cum(st, ma, needle))
                if ma not in d.nguon:
                    d.nguon.append(ma)


def dung_phan_b(st: SoTay, c: Ctx) -> tuple[list[DeMuc], list[Trich], str, str]:
    ma = "3.3.2/b/B4::t1"
    ck = chunk_cua(st, ma)
    dong = ck["text"].split("\n")
    ai = next((re.sub(r"^[-+ ]*Trách nhiệm:\s*", "", d).rstrip(";. ") for d in dong if "Trách nhiệm:" in d), "")
    chung = [trich_dong_chua(st, ma, "Trách nhiệm:"), trich_dong_chua(st, ma, "Các nội dung phải thống nhất")]
    ra = []
    for d in dong:
        m = re.match(r"^\s*(\d+)\)\s+(.+?)[;.]?\s*$", d)
        if m:
            ten = m.group(2)
            fl = chon_fill(FILL_B, ten)(c)
            # chunk B4 ghi sẵn "Trách nhiệm: …" cho cả nhóm nội dung này: dùng đúng chữ đó cho mọi chỗ thiếu của phần B
            fl.dong = [re.sub(rf"\[{CHUA_CO} — cần .+? cung cấp\]", f"[{CHUA_CO} — cần {ai} cung cấp]", x) for x in fl.dong]
            fl.thieu = [(a, ai) for a, _ in fl.thieu]
            ra.append(DeMuc(f"B{m.group(1)}", ten, [ma], "3.3.2/b/B4", [Trich(ma, trang_chunk(ck), d.strip())], [], fl))
    for d in ra:
        them_extra(st, d, EXTRA_B)
    return ra, chung, " › ".join(ck["section_path"][1:]), ai


def dung_phan_c(st: SoTay, c: Ctx) -> tuple[list[DeMuc], list[Trich], str]:
    ma = "9.1.1::t1"
    ck = chunk_cua(st, ma)
    gt = trich_dong_chua(st, ma, "tiến hành lập Kế hoạch thực hiện BIM (BEP)")
    ra = []
    for d in ck["text"].split("\n"):
        m = re.match(r"^\s*(\d+)\)\s+(.+?)[;.]?\s*$", d)
        if m:
            ten = m.group(2)
            ra.append(DeMuc(f"C{m.group(1)}", ten, [ma], "9.1.1", [Trich(ma, trang_chunk(ck), d.strip())], [], chon_fill(FILL_C, ten)(c)))
    return ra, [gt], " › ".join(ck["section_path"][1:])


def dung_phan_d(st: SoTay, c: Ctx) -> list[DeMuc]:
    spec = [
        ("D1", "LOD-I (thông tin phi hình học)", f_lod_i,
         [("5.3.6/b::t1", "dong", "các bên cùng trao đổi để thống nhất nội dung LOD-I"), ("7.3.2/b/s~2::t1", "dong", "đệ trình bảng LOD-I")]),
        ("D2", "Đơn vị đo độ dài", f_chung_thieu("Đơn vị đo độ dài của dự án (mét hay milimét)", "CĐT và Phòng/Ban BIM"),
         [("B40::r1", "cum", "Đơn vị đo độ dài do dự án thống nhất trong BEP, áp dụng đồng nhất cho các mô hình trao đổi với nhau"),
          ("B40::r1", "cum", "khuyến nghị mét (m) đối với công trình giao thông, hạ tầng kỹ thuật, công trình tuyến và milimét (mm) đối với công trình nhà")]),
        ("D3", "Hệ tọa độ", f_chung_thieu("Hệ tọa độ, điểm gốc dự án, điểm khảo sát và hướng Bắc thật", "CĐT"),
         [("B93::r1", "cum", "Tất cả mô hình dùng chung hệ tọa độ (Shared Coordinates) theo hệ quy chiếu VN-2000 khai báo trong BEP")]),
        ("D4", "Thời điểm nộp, duyệt và cập nhật BEP", f_chung_thieu("Mốc nộp BEP sơ bộ và BEP chi tiết, chu kỳ cập nhật, người duyệt (Tư vấn và CĐT)", "Phòng Đấu thầu và CĐT"),
         [("B84::r2", "cum", "Bảng 84 - Nội dung yêu cầu BIM trong EIR (tham khảo)"), ("B84::r2", "cum", "BEP sơ bộ khi dự thầu; BEP chi tiết trong 1 tháng sau trao thầu"),
          ("B84::r2", "cum", "Cập nhật 6 tháng một lần hoặc khi cần"), ("7.3.2/a::t1", "dong", "Đệ trình BEP thi công")]),
    ]
    ra = []
    for ma, ten, ham, trs in spec:
        trich = [trich_dong_chua(st, k, n) if kd == "dong" else trich_cum(st, k, n) for k, kd, n in trs]
        ra.append(DeMuc(ma, ten, sorted({t.chunk for t in trich}), None, trich, [], ham(c)))
    return ra


def dung_phan_e(c: Ctx) -> list[DeMuc]:
    ra = []
    for ma, ten, ham in (("E1", "Thông tin chung dự án và đầu mối liên hệ các bên", f_thong_tin_chung),
                         ("E2", "Nhân sự BIM của dự án và năng lực yêu cầu", f_chung_thieu("Danh sách nhân sự BIM (điều phối, dựng mô hình) và năng lực yêu cầu", "Phòng/Ban BIM và CĐT")),
                         ("E3", "An toàn, bảo mật và bản quyền dữ liệu mô hình", f_chung_thieu("Quy định bảo mật, bản quyền và quyền sử dụng mô hình, tài liệu", "CĐT")),
                         ("E4", "Quản lý thay đổi thiết kế và phát hành lại mô hình", f_thay_doi)):
        ra.append(DeMuc(ma, ten, [], None, [], [], ham(c), "đề xuất, chưa có căn cứ trong sổ tay"))
    return ra


# ---------------------------------------------------------------- xuất Markdown
def dong_trich(t: Trich) -> str:
    if '"' in t.cau:
        raise ValueError(f"Câu trích có nháy kép thẳng: {t.cau[:60]}")
    return f"  - Trích `{t.chunk}` tr.{t.trang}: \"{t.cau}\""


def xuat_de_muc(d: DeMuc, st: SoTay) -> list[str]:
    tieu = f"### {d.ma}. {d.ten}" + (f" ({d.nhan})" if d.nhan else "")
    ra = [tieu, ""]
    if d.nguon:
        ds = ", ".join(f"`{k}` (tr.{trang_chunk(chunk_cua(st, k))})" for k in d.nguon)
        ra.append("- **Nguồn sổ tay:** " + (f"mục `{d.muc}`; " if d.muc else "") + f"chunk {ds}")
        ra.append("- **Yêu cầu của sổ tay (nguyên văn):**")
        ra += [dong_trich(t) for t in d.trich]
        ra += [f"  - Bảng kèm theo: {g}" for g in d.ghi_chu_bang]
    else:
        ra.append("- **Nguồn sổ tay:** không có (nội dung do script đề xuất, chưa có căn cứ trong sổ tay)")
    ra.append("- **Dự án điền:**")
    ra += d.fill.dong if d.fill.dong else [f"  - (chưa có dữ liệu dự án cho đề mục này)"]
    ra.append("")
    return ra


def main() -> int:
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--du-an", required=True, help="mã dự án, trùng tên tệp trong du_an/")
    ap.add_argument("--ra", required=True, help="đường dẫn tệp .md ghi ra")
    ap.add_argument("--so-tay", default=os.environ.get("SOTAY_DIR", SO_TAY_MAC_DINH))
    a = ap.parse_args()
    st = load_so_tay(a.so_tay, TEP_CAN)
    try:
        project = load_project(a.du_an)
    except (FileNotFoundError, AttributeError, ImportError, KeyError, ValueError) as e:
        sys.exit(f"Không nạp được dữ liệu dự án {a.du_an}: {e}")
    c = Ctx(project, a.du_an)
    bang, _ = bang_hinh_gan_kem(st)

    pa, duong_a = dung_phan_a(st, c, bang)
    for d in pa:
        them_extra(st, d, EXTRA_A)
    pb, chung_b, duong_b, ai_b = dung_phan_b(st, c)
    pc, chung_c, duong_c = dung_phan_c(st, c)
    pd = dung_phan_d(st, c)
    pe = dung_phan_e(c)
    for ten, ds, toi_thieu in (("A (mục 5.3.1/b)", pa, TOI_THIEU_A), ("B (chunk 3.3.2/b/B4)", pb, TOI_THIEU_B), ("C (chunk 9.1.1)", pc, TOI_THIEU_C)):
        if len(ds) < toi_thieu:
            sys.exit(f"Phần {ten} chỉ đọc được {len(ds)} đề mục, kỳ vọng ít nhất {toi_thieu} — sổ tay đổi bản hoặc chữ đổi.")

    tong = sum(x.total for x in project.area.floors)
    khoi = c.khoi()
    o = [f"# Khung BEP — {sach(project.name)}", "",
         f"Tệp này do `scripts/lap_bep.py` sinh từ Sổ tay BIM của đơn vị (`{a.so_tay}`) và dữ liệu dự án `du_an/{a.du_an}.py`. Đây là KHUNG để các bên điền, chưa phải BEP đã duyệt. Không sửa tay phần sinh; chạy lại khi sổ tay hoặc dữ liệu dự án đổi.", "",
         f"Cách đọc mỗi đề mục: (1) **Yêu cầu của sổ tay**: câu nguyên văn kèm mã chunk (mã viết rút gọn, bỏ tiền tố `{st.doc_id}::`); (2) **Dự án điền**: số liệu lấy từ `du_an/{a.du_an}.py`, ghi rõ nguồn; (3) chỗ dự án chưa có dữ liệu ghi `[{CHUA_CO} — cần <ai> cung cấp]` và KHÔNG được tự điền. "
         "Câu trong dấu nháy kép thẳng, đứng sau chữ **Trích** và mã chunk, là nguyên văn chunk đó. Tên đề mục ở phần A, B, C lấy từ chữ của sổ tay; tên đề mục ở phần D và E do script đặt.", "",
         "## Dữ liệu dự án đã nạp", "",
         f"- Tên: {sach(project.name)}", f"- Địa chỉ: {sach(project.address)}",
         f"- Diện tích sàn tính giá: {vn(tong)} m² (nguồn diện tích: {sach(project.area.source)})",
         "- Khối: " + "; ".join(f"{sach(k)} {vn(t)} m² ({n} tầng)" for k, _, _, t, n in khoi),
         f"- Số căn hộ: {sum(sum(v) for v in project.area.units_by_tower.values())}",
         "- Bộ môn: " + "; ".join(sach(d.name) for d in tuple(project.construction) + tuple(project.mep_systems)),
         "- Phương án báo giá: " + "; ".join(sach(x.title) for x in project.options), ""]
    o += ["## Phần A — Đề mục BEP theo mục 5.3.1 tiểu mục b, giai đoạn thi công", "",
          f"Đường dẫn trong sổ tay: {duong_a}. Sổ tay đặt tên mục là \"Cập nhật BEP dự án\" và liệt kê các tiểu mục dưới đây theo thứ tự.".replace('"', "“", 1).replace('"', "”", 1), ""]
    for d in pa:
        o += xuat_de_muc(d, st)
    o += ["## Phần B — Nội dung phải thống nhất khi lập kế hoạch triển khai BIM (BEP), giai đoạn thiết kế cơ sở", "",
          f"Đường dẫn trong sổ tay: {duong_b}.", ""]
    o += [dong_trich(t).strip() for t in chung_b] + [""]
    for d in pb:
        o += xuat_de_muc(d, st)
    o += ["## Phần C — Nội dung BEP khi yêu cầu BIM của chủ đầu tư chưa rõ ràng", "", f"Đường dẫn trong sổ tay: {duong_c}.", ""]
    o += [dong_trich(t).strip() for t in chung_c] + [""]
    for d in pc:
        o += xuat_de_muc(d, st)
    o += ["## Phần D — Chỗ khác sổ tay nói là khai báo, thống nhất hoặc nộp trong BEP", "",
          "Câu trích do script chọn sẵn, mỗi câu được kiểm là có nguyên văn trong chunk. Tên đề mục do script đặt.", ""]
    for d in pd:
        o += xuat_de_muc(d, st)
    o += ["## Phần E — Ngoài sổ tay (đề xuất, chưa có căn cứ)", "",
          "BEP thường có các nội dung dưới đây nhưng sổ tay không nêu chúng là nội dung của BEP. Không trộn vào phần A–D; chỉ giữ nếu các bên muốn.", ""]
    for d in pe:
        o += xuat_de_muc(d, st)
    tat_ca = pa + pb + pc + pd + pe
    chua = [(d.ma, x, ai) for d in tat_ca for x, ai in d.fill.thieu]
    o += ["## Danh sách chỗ chưa có dữ liệu", "", f"{len(chua)} chỗ ghi [{CHUA_CO}] (không tính ô Ngày họp từng dòng của bảng ở A5, đã gộp thành một chỗ).", "",
          "| Đề mục | Nội dung còn thiếu | Cần ai cung cấp |", "|---|---|---|"]
    o += [f"| {m} | {sach(x)} | {sach(ai)} |" for m, x, ai in chua]
    o.append("")
    noi_dung = "\n".join(o) + "\n"
    ra = Path(a.ra)
    ra.parent.mkdir(parents=True, exist_ok=True)
    ra.write_text(noi_dung, encoding="utf-8", newline="\n")
    print(f"Đề mục: A {len(pa)}, B {len(pb)}, C {len(pc)}, D {len(pd)}, E {len(pe)}; cộng {len(tat_ca)}")
    so_cho_dien = sum(x.count(f"[{CHUA_CO} — cần") for d in tat_ca for x in d.fill.dong)
    print(f"Chỗ [{CHUA_CO}]: {len(chua)} mục trong danh sách cuối tệp; {so_cho_dien} dấu [{CHUA_CO}] ở phần điền (ô Ngày họp của bảng A5 mỗi dòng một dấu, danh sách gộp thành một mục)")
    print(f"Câu trích: {noi_dung.count('  - Trích `')}")
    print(f"đã ghi {ra} ({len(noi_dung.splitlines())} dòng)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
