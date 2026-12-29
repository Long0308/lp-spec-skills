# -*- coding: utf-8 -*-
"""Sinh bản vẽ MẪU TỔNG HỢP của bước mat-bang: một căn bịa ở tầng 12, bốn khung bộ môn, kèm đáp án tính tay (`DAP_AN`). Không lấy gì từ dự án thật.

  python scripts/tao_mau_mat_bang.py <thư mục ra>        ghi can-mau.dxf, can-mau.pdf, so-do.pdf, ho-so.json (chép profiles/mat-bang/mau.json), bang-co.json, tien-do.json

Chỗ cài bẫy, nơi cách làm đúng và cách làm dễ dãi cho kết quả KHÁC nhau:
  - ống từ phễu không bẫy bị ngắt nét ở y = 3900; nút gần nhất là góc ống ra của phễu dưới (cách 400), chỗ nối đúng là tâm lưới phễu đó (cách 900);
  - nhãn DN80-WP đứng cách ống SP 100, cách ống WP 400: của ống WP, nhưng xa quá nên chỉ là gợi ý;
  - hai đầu ống của căn bên kia tường đứng cạnh lavabo nhưng không dẫn về đâu trong căn;
  - một lưới phễu thiếu một nét: không được nhận;
  - phễu cạnh lavabo không có chữ; một chữ FT không có hình;
  - ống nước lạnh song song ống SP cách tim 40 (trùng làn), cắt ống VP và WP (giao cắt); một nhánh nước lạnh khác có ghi chú đi trên sàn;
  - phần ống khuất dưới ký hiệu ngắt nét chạy trùng tim 325 mm với ống ra của phễu dưới: trùng làn, dù không có nét nào vẽ ở đó;
  - một nét WP ngắn vẽ chồng trên ống chính, một nét WP lạc sang khung cấp nước: không được đếm;
  - hai nét chéo của ống gió đứng trên lớp riêng.

Ba căn chung hộc trục (`trio`): C1 và C2 vẽ kèm ống của nhau, đoạn cuối ống của C2 chỉ có trên bản C1; C3 có cụm trục riêng nhưng tiến độ ghi chung trục với C1. Đáp án: `DAP_AN_BA_CAN`.
"""
from __future__ import annotations

import json
import math
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
PROFILE = HERE / "profiles" / "mat-bang" / "mau.json"
FRAMES = {"THOAT": ((0, 0), "THOÁT NƯỚC", "KHÔNG CẦN DỜI"), "CAP": ((15000, 0), "CẤP NƯỚC", "DỜI X = -15000, Y = 0"),
          "GIO": ((0, 11000), "ĐIỀU HOÀ THÔNG GIÓ", "DỜI X = 0, Y = -11000"), "CHAY": ((15000, 11000), "CHỮA CHÁY", "DỜI X = -15000, Y = -11000")}
WP, SP, VP, RP = "ONG-THAI", "ONG-PHAN", "ONG-HOI", "ONG-MUA"
PIPES = {
    WP: [[(2500, 5000), (2500, 2700), (1500, 1700), (1500, 1000)],                       # ống chính, từ thông tắc
         [(5500, 4500), (3500, 4500), (2500, 3500)],                                    # bồn tắm
         [(1200, 3175), (1200, 3500), (1900, 3500), (2500, 2900)],                      # ống ra của phễu cạnh sen
         [(1200, 5100), (1200, 3900)],                                                  # từ phễu cạnh bồn cầu, bị ngắt nét
         [(3600, 1875), (3600, 2100), (3400, 2300), (2100, 2300)],                      # ống ra của phễu lavabo
         [(5500, 1400), (5200, 1700), (3600, 1700)], [(4500, 1400), (4200, 1700)],       # hai đầu lavabo
         [(4500, 1200), (4700, 1000)], [(5500, 1200), (5700, 1000)]],                    # hai đầu của căn bên
    SP: [[(2000, 5350), (2000, 2700), (1000, 1700), (1000, 1000)]],
    VP: [[(2000, 4000), (2500, 4000)], [(2160, 4000), (2160, 2510), (1350, 1700), (1350, 1100)], [(1350, 1100), (1250, 1000)]],
}
ARROWS = {WP: [((2500, 4600), (0, -1)), ((4500, 4500), (-1, 0)), ((1200, 4500), (0, -1)), ((1600, 3500), (1, 0)), ((2800, 2300), (-1, 0)), ((4800, 1700), (-1, 0))], SP: [((2000, 3000), (0, -1))], VP: [((2160, 3000), (0, -1))]}
RISERS = {SP: (1000, 1000), VP: (1250, 1000), WP: (1500, 1000), RP: (1750, 1000)}
HEADS = [(SP, (2000, 5200), 57), (WP, (5500, 4500), 30), (WP, (5500, 1400), 30), (WP, (4500, 1400), 30), (WP, (4500, 1200), 30), (WP, (5500, 1200), 30)]
DRAINS = [("PHEU-A", (1200, 5100), 0), ("PHEU-B", (1200, 3000), 90), ("PHEU-B", (3600, 1700), 90)]
LABELS = [("DN80-WP", (2100, 4500), 90), ("SP-DN100", (1880, 3700), 90), ("DN50", (4300, 4600), 0), ("DN50-VP", (2260, 3000), 90), ("DN40-WP", (4600, 1780), 0), ("DN50-WP", (3000, 2380), 0)]
LAYERS = [WP, SP, VP, RP, "CHU-ONG", "KHUNG-BM", "TEN-KHUNG", "GOC-TRUC", "MUI-TEN", "PHU-KIEN", "CAP-LANH-20", "CHAY-25", "GIO-HOI", "GIO-THAI", "NEN-TUONG", "NEN-NET", "NEN-COT", "NEN-TB"]
SIZES = {"upvc": {"rule": "giữ đúng DN trên bản vẽ"}, "pp": [{"role": r, "design_dn": f"DN{d}", "od_mm": o, "dn_pp": p, "status": "do"} for r, d, o, p in (
    ("lavabo_ve_pheu", 40, 50, "DN50"), ("pheu_ve_ong_chinh", 50, 75, "DN65"), ("pheu_tam_ve_ong_chinh", 80, 75, "DN65"), ("pheu_ve_pheu", 50, 75, "DN65"), ("bon_tam_ve_ong_chinh", 50, 75, "DN65"),
    ("ong_chinh_wp", 80, 90, "DN80"), ("ong_sp", 100, 110, "DN100"), ("thong_hoi", 50, 60, "DN50 uPVC"))]}


def _length(*path) -> float:
    return sum(math.dist(a, b) for a, b in zip(path, path[1:]))


_END = ((2500, 2700), (1500, 1700), (1500, 1000))
_SHOWER = _length((1200, 3000), (1200, 3500), (1900, 3500), (2500, 2900), *_END)
_BASIN = _length((3600, 1700), (3600, 2100), (3400, 2300), (2100, 2300), (1500, 1700), (1500, 1000))
DAP_AN = {
    "net": {"WP": 17, "SP": 3, "VP": 5}, "nhan": 7, "truc": ["RP", "SP", "VP", "WP"], "pheu": (3, 2), "thong_tac": 2,
    "tuyen": ["SP-0", "VP-0", "WP-0", "WP-1", "WP-2", "WP-2.1", "WP-3", "WP-3.1", "WP-3.2", "WPb-0", "WPc-0"],
    "nhan_tuyen": sorted([("DN80-WP", "WP-0"), ("SP-DN100", "SP-0"), ("DN50", "WP-1"), ("DN50-VP", "VP-0"), ("DN40-WP", "WP-3.2"), ("DN50-WP", "WP-3"), ("DN50-WP", "WP-2.1")]),
    "vai": {"WP-0": "ong_chinh_wp", "WP-1": "bon_tam_ve_ong_chinh", "WP-2": "pheu_tam_ve_ong_chinh", "WP-2.1": "pheu_ve_pheu", "WP-3": "pheu_ve_ong_chinh", "WP-3.1": "lavabo_ve_pheu", "WP-3.2": "lavabo_ve_pheu", "SP-0": "ong_sp", "VP-0": "thong_hoi"},
    "od": {"WP-0": 90, "WP-1": 75, "WP-2": 75, "WP-2.1": 75, "WP-3": 75, "WP-3.1": 50, "WP-3.2": 50, "SP-0": 110, "VP-0": 60},
    "de_tim": 1, "trung_lan": [("WP-2", "WP-2.1", 0.0, 325.0), ("LANH DN20", "SP-0", 40.0, 1500.0)], "doc_duoc": 6, "dai_ma": {"WP-3.1": _length((4500, 1400), (4200, 1700)), "WP-3.2": _length((5500, 1400), (5200, 1700), (3600, 1700))},
    "giao_cat": sorted([("SP-0", "WP-2"), ("VP-0", "WP-2"), ("CHAY DN25", "WP-1"), ("WP-1", "ống gió hồi"), ("LANH DN20", "WP-2"), ("LANH DN20", "VP-0")]),
    "chenh": {("SP-0", "WP-2"): math.ceil((110 + 75) / 2 + 25), ("WP-1", "ống gió hồi"): math.ceil(75 / 2 + 100 + 25)},
    "sat": {("SP-0", "VP-0"): 160 - 85, ("VP-0", "WP-0"): 150 / math.sqrt(2) - 75, ("LANH DN20", "VP-0"): 120 - (25 + 60) / 2},
    "xuyen": (5, 1), "phong": {"ngăn vệ sinh": 9.2, "phòng tắm": 15.44}, "trong_phong": sorted([("bồn cầu", "ngăn vệ sinh"), ("sen tắm", "ngăn vệ sinh"), ("bồn tắm", "phòng tắm"), ("lavabo", "phòng tắm")]),
    "bon_cau": [300.0], "huong_bon_cau": [-1000.0, -4200.0], "chua_ro": 2, "tuong": (6, 1), "am_nen": 1, "nuoc_vao_pheu": [("FD", False, []), ("FT", False, ["lavabo", "lavabo"]), ("FT", True, ["FD"])],
    "dai": {("WP-0", "thong_tac"): _length((2500, 5000), *_END), ("WP-1", "dau_ong"): _length((5500, 4500), (3500, 4500), (2500, 3500), *_END), ("WP-2", "pheu"): _SHOWER, ("WP-2.1", "pheu"): 2100 + _SHOWER, ("WP-3", "pheu"): _BASIN,
            ("WP-3.2", "dau_ong"): _length((5500, 1400), (5200, 1700), (3600, 1700)) + _BASIN, ("WP-3.1", "dau_ong"): _length((4500, 1400), (4200, 1700), (3600, 1700)) + _BASIN,
            ("SP-0", "dau_ong"): _length((2000, 5200), (2000, 2700), (1000, 1700), (1000, 1000)), ("SP-0", "thong_tac"): _length((2000, 5350), (2000, 2700), (1000, 1700), (1000, 1000))},
}


def _blocks(doc) -> None:
    ang = lambda i, n: math.radians(360 * i / n)
    for name, n, trap in (("PHEU-A", 12, False), ("PHEU-B", 12, True), ("PHEU-GIA", 11, False)):      # PHEU-GIA thiếu một nét: không phải phễu
        b = doc.blocks.new(name)
        b.add_lwpolyline([(-60, -60), (60, -60), (60, 60), (-60, 60)], close=True)
        b.add_lwpolyline([(-52, -52), (52, -52), (52, 52), (-52, 52)], close=True)
        for i in range(12):
            c = (30 * math.cos(ang(i, 12)), 30 * math.sin(ang(i, 12)))
            b.add_arc(c, 4, 0, 180)
            if i < n:
                b.add_line((12 * math.cos(ang(i, 12)), 12 * math.sin(ang(i, 12))), c)
        if trap:                                                      # đuôi bẫy đi theo +x của block
            b.add_line((40, 0), (150, 0))
            b.add_arc((175, 0), 25, 90, 270)
    for r, name in ((57, "ONG-LON"), (30, "ONG-NHO")):
        b = doc.blocks.new(name)
        b.add_circle((0, 0), r)
        b.add_arc((0, r / 2), r / 2, 90, 270)
        b.add_arc((0, -r / 2), r / 2, 270, 90)
        b.add_hatch(color=7).paths.add_polyline_path([(0, -r), (r * .7, -r * .7), (r, 0), (r * .7, r * .7), (0, r)], is_closed=True)
    b = doc.blocks.new("MUI")
    b.add_lwpolyline([(0, 20), (0, -20), (90, 0)], close=True)
    b.add_hatch(color=7).paths.add_polyline_path([(0, 20), (0, -20), (90, 0)], is_closed=True)
    for name, w, h in (("TB-BONCAU", 400, 650), ("TB-BONTAM", 1700, 800), ("TB-SEN", 500, 400)):
        b = doc.blocks.new(name)
        b.add_lwpolyline([(0, 0), (w, 0), (w, h), (0, h)], close=True)
        b.add_line((w * .1, h * .5), (w * .9, h * .5))
    inner = doc.blocks.new("TB-LAVABO-CHAU")
    inner.add_lwpolyline([(0, 0), (500, 0), (500, 350), (0, 350)], close=True)
    b = doc.blocks.new("TB-LAVABO-DOI")                              # một khối hai chậu, chậu là khối con cũng mang chữ LAVABO: không được đếm ba lần
    b.add_lwpolyline([(0, 0), (2000, 0), (2000, 450), (0, 450)], close=True)
    b.add_blockref("TB-LAVABO-CHAU", (250, 50))
    b.add_blockref("TB-LAVABO-CHAU", (1250, 50))


def _hatch(ms, layer, pts):
    h = ms.add_hatch(dxfattribs={"layer": layer})
    h.set_pattern_fill("ANSI31", scale=10)
    h.paths.add_polyline_path(pts, is_closed=True)


def _rect(x0, y0, x1, y1) -> list:
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def _sheet(doc, can: str, note: str | None = None, only=None) -> None:
    """Khung bộ môn, tiêu đề, giao trục mốc."""
    ms = doc.modelspace()
    at = lambda layer, **k: {"layer": layer, **k}
    for code, ((ox, oy), title, shift) in FRAMES.items():
        if only and code not in only:
            continue
        ms.add_lwpolyline([(ox + x, oy + y) for x, y in _rect(0, 0, 12000, 9000)], close=True, dxfattribs=at("KHUNG-BM"))
        for y, s, h in ((8500, title, 300), (8000, f"CĂN {can} (TẦNG 12)", 200), (7700, note if note and code == "CAP" else shift, 120)):
            ms.add_text(s, height=h, dxfattribs=at("TEN-KHUNG")).set_placement((ox + 200, oy + y))
        ms.add_circle((ox + 11000, oy + 8000), 150, dxfattribs=at("GOC-TRUC"))
        ms.add_text("A / 1", height=120, dxfattribs=at("GOC-TRUC")).set_placement((ox + 11200, oy + 8000))


def _new():
    import ezdxf
    doc = ezdxf.new("R2018", setup=True)
    doc.header["$INSUNITS"] = 4
    for n, la in enumerate(LAYERS):
        doc.layers.add(la, color=n % 6 + 1, linetype="DASHED" if la == VP else "CONTINUOUS")
    _blocks(doc)
    return doc


def _clean_out(ms, layer, x, y, deg=0) -> None:
    """Thông tắc: hai nét song song dài 130 và 90, cách 45, vuông góc với ống. deg = 0: ống chạy đứng, thông tắc ở đầu trên."""
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    P = lambda u, v: (x + u * c - v * s, y + u * s + v * c)
    ms.add_line(P(-65, 0), P(65, 0), dxfattribs={"layer": layer})
    ms.add_line(P(-45, 45), P(45, 45), dxfattribs={"layer": layer})


TRUNK = [(1500, 1500), (1500, 1000)]                                  # đoạn cuối, nhận nước của cả C1 và C2
TRIO = {                                                              # ống vẽ trên từng bản: (lớp, các điểm)
    "C1": [(WP, [(1500, 4000), (1500, 1500)]), (WP, [(4000, 3000), (2000, 3000), (1500, 2500)]), (WP, TRUNK),
           (WP, [(4000, 2000), (2300, 2000), (2300, 3000)]), (WP, [(3500, 1700), (3200, 2000)])],                        # hai dòng cuối là ống của C2, nhập vào NHÁNH bồn tắm của C1
    "C2": [(WP, [(7000, 2000), (3000, 2000)]), (WP, [(6000, 2600), (5400, 2000)]), (WP, [(3500, 1700), (3200, 2000)]), (WP, TRUNK)],
    "C3": [(WP, TRUNK), (WP, [(9000, 5000), (9000, 1000)]), (WP, [(7000, 4600), (8600, 4600), (9000, 4200)])],
}
_C2_END = [(3000, 2000), (2300, 2000), (2300, 3000), (2000, 3000), (1500, 2500), (1500, 1000)]
_SHARED = _length((2300, 3000), (2000, 3000), (1500, 2500), (1500, 1000))                          # từ chỗ ống C2 nhập vào nhánh của C1 tới trục
DAP_AN_BA_CAN = {
    "tuyen": {"C1": ["WP-0", "WP-1"], "C2": ["WP-0", "WP-1", "WP-2"], "C3": ["WP-0", "WP-1"]},
    "dai_dung": {"C1": 2500 + _length((4000, 3000), (2000, 3000), (1500, 2500)) + 500, "C2": 4700 + 1000 + _length((6000, 2600), (5400, 2000)) + _length((3500, 1700), (3200, 2000)),
                 "C3": 4000 + _length((7000, 4600), (8600, 4600), (9000, 4200))},
    "dai_ben": {"C1": 1700 + 1000 + _length((3500, 1700), (3200, 2000)), "C2": _SHARED, "C3": 500},          # của căn khác, hoặc đoạn chung do căn kia dựng
    "bon_tam_C2": _length((6000, 2600), (5400, 2000), *_C2_END), "lavabo_C2": _length((3500, 1700), (3200, 2000), *_C2_END),
}


def trio(root: Path) -> dict:
    """Ba căn chung hộc trục, cùng toạ độ. Trả {mã: tệp}."""
    out = {}
    for can, pipes in TRIO.items():
        doc = _new()
        ms = doc.modelspace()
        at = lambda layer, **k: {"layer": layer, **k}
        _sheet(doc, can, only=("THOAT", "CAP"))
        for layer, p in pipes:
            for a, b in zip(p, p[1:]):
                ms.add_line(a, b, dxfattribs=at(layer))
        for layer, p in RISERS.items():
            ms.add_blockref("ONG-LON", p, dxfattribs=at(layer))
            if can == "C3":
                ms.add_blockref("ONG-LON", (p[0] + 7500, p[1]), dxfattribs=at(layer))
        heads = {"C1": [(4000, 3000), (3500, 1700)], "C2": [(6000, 2600), (3500, 1700)], "C3": [(7000, 4600)]}[can]                # (3500, 1700) là lavabo của C2, bản C1 vẽ kèm
        for p in heads:
            ms.add_blockref("ONG-NHO", p, dxfattribs=at(WP))
        for x, y, deg in {"C1": [(1500, 4000, 0)], "C2": [(7000, 2000, -90)], "C3": [(9000, 5000, 0)]}[can]:
            _clean_out(ms, WP, x, y, deg)
        for name, p in {"C1": [("TB-BONTAM", (3500, 2900))], "C2": [("TB-BONTAM", (5500, 2500)), ("TB-LAVABO-DOI", (3300, 1500))], "C3": [("TB-BONTAM", (5500, 4300))]}[can]:
            ms.add_blockref(name, p, dxfattribs=at("NEN-TB"))
        for s, p, turn in {"C1": [("DN80-WP", (1600, 3300), 90)], "C2": [("DN80-WP", (4300, 2080), 0), ("DN50-WP", (6300, 2700), 0)], "C3": [("DN80-WP", (9100, 2500), 90)]}[can]:
            ms.add_text(s, height=100, rotation=turn, dxfattribs=at("CHU-ONG")).set_placement(p)
        ox, oy = FRAMES["CAP"][0]
        cold = {"C1": [((2200, 2030), (2900, 2030)), ((3500, 5000), (3000, 5000))], "C2": [((5000, 5000), (3000, 5000))], "C3": []}[can]   # C1: nét đầu của C1, nằm trên ống của C2; nét sau là một mẩu ống lạnh của C2
        for a, b in cold:
            ms.add_line((ox + a[0], oy + a[1]), (ox + b[0], oy + b[1]), dxfattribs=at("CAP-LANH-20"))
        out[can] = root / f"{can}.dxf"
        doc.saveas(str(out[can]))
    return out


def build(path: Path, **opt) -> Path:
    """Các biến thể: thieu_truc (bỏ cụm trục), ho_goc (hở 100 ở góc tường), bon_cau_lech (tường sau lùi 40), doi_chu (ghi FD cạnh phễu có bẫy), bo_rp (bỏ trục nước mưa), khong_dn_sp (bỏ nhãn SP),
    hai_co (thêm một thông tắc ở đầu nhánh bồn tắm, xa trục hơn thông tắc của ống chính), thieu_co (bỏ thông tắc của ống WP), pheu_cut (bỏ ống ra của phễu lavabo), cap_net_gia (thêm cặp nét song song cách 70), can (mã căn trên bản vẽ),
    mui_ten_nguoc (quay ngược một mũi tên), nhan_trai (thêm nhãn DN65 cạnh ống đã ghi DN50), doi_co (thêm một ống nhập vào nhánh bồn tắm: từ đó nhánh thành ống gom, đổi đường kính), doi_sai (ghi chú dời khung cấp nước sai 100), rp_xa (trục nước mưa xa thêm 70), hai_he (hộc trục chỉ còn WP, SP),
    don_vi (tệp vẽ bằng mét), doi (dời cả bản vẽ đi (x, y): hai căn không cùng toạ độ), hop_lech (hai đường chéo của hộp trục lệch nhau 33)."""
    doc = _new()
    ms = doc.modelspace()
    at = lambda layer, **k: {"layer": layer, **k}
    _sheet(doc, opt.get("can", "MẪU-1"), "DỜI X = -15100, Y = 0" if opt.get("doi_sai") else None)
    # ---- thoát nước
    for layer, paths in PIPES.items():
        for p in paths:
            if opt.get("pheu_cut") and p[0] == (3600, 1875):
                continue
            for a, b in zip(p, p[1:]):
                ms.add_line(a, b, dxfattribs=at(layer))
    ms.add_line((2500, 4800), (2500, 4200), dxfattribs=at(WP))                                                     # nét vẽ chồng trên ống chính
    ms.add_line((FRAMES["CAP"][0][0] + 9000, 700), (FRAMES["CAP"][0][0] + 9600, 700), dxfattribs=at(WP))           # nét thoát nước lạc trong khung cấp nước
    ms.add_spline([(1100, 3900), (1150, 3930), (1200, 3900), (1250, 3870), (1300, 3900)], dxfattribs=at(WP))
    if not opt.get("thieu_truc"):
        for layer, p in RISERS.items():
            if not (opt.get("bo_rp") and layer == RP or opt.get("hai_he") and layer in (RP, VP)):
                ms.add_blockref("ONG-LON", (p[0] + (70 if opt.get("rp_xa") and layer == RP else 0), p[1]), dxfattribs=at(layer))
        ms.add_blockref("ONG-LON", RISERS[SP], dxfattribs=at(SP))                                                  # hai khối chồng khít: một trục
    for layer, p, r in HEADS:
        ms.add_blockref("ONG-LON" if r > 40 else "ONG-NHO", p, dxfattribs=at(layer))
    for name, p, turn in DRAINS:
        ms.add_blockref(name, p, dxfattribs=at("PHU-KIEN", rotation=turn))
    ms.add_blockref("PHEU-GIA", (6200, 3000), dxfattribs=at("PHU-KIEN"))
    for layer, (x, y) in ((WP, (2500, 5000)), (SP, (2000, 5350))):                                               # thông tắc: hai nét song song dài 130 và 90, cách 45
        if opt.get("thieu_co") and layer == WP:
            continue
        ms.add_line((x - 65, y), (x + 65, y), dxfattribs=at(layer))
        ms.add_line((x - 45, y + 45), (x + 45, y + 45), dxfattribs=at(layer))
    if opt.get("doi_co"):
        ms.add_line((5000, 5000), (4500, 4500), dxfattribs=at(WP))
        ms.add_blockref("ONG-NHO", (5000, 5000), dxfattribs=at(WP))
    if opt.get("hai_co"):
        ms.add_line((5500, 4500), (6900, 4500), dxfattribs=at(WP))
        ms.add_line((6900, 4435), (6900, 4565), dxfattribs=at(WP))
        ms.add_line((6945, 4455), (6945, 4545), dxfattribs=at(WP))
    for spots in ARROWS.values():
        for p, d in spots:
            d = (-d[0], -d[1]) if opt.get("mui_ten_nguoc") and p == (4500, 4500) else d
            ms.add_blockref("MUI", p, dxfattribs=at("MUI-TEN", rotation=math.degrees(math.atan2(d[1], d[0]))))
    for p in ((2000, 4000), (2500, 4000), (1350, 1100)):
        ms.add_circle(p, 28, dxfattribs=at("PHU-KIEN"))
    for s, p, turn in LABELS:
        if not (opt.get("khong_dn_sp") and "SP" in s):
            ms.add_text(s, height=100, rotation=turn, dxfattribs=at("CHU-ONG")).set_placement(p)
    if opt.get("nhan_trai"):
        ms.add_text("DN65-WP", height=100, dxfattribs=at("CHU-ONG")).set_placement((3600, 4600))
    ms.add_text("DN50-WP", height=100, dxfattribs=at("CHU-ONG")).set_placement((100, 4600))                        # nhãn có đường dóng tới ống ngắt nét
    ms.add_leader([(1200, 4300), (900, 4550), (650, 4650)], dxfattribs=at("CHU-ONG"))
    for s, p in (("FD", (1300, 5150)), ("FD" if opt.get("doi_chu") else "FT", (1000, 2830)), ("CO", (2600, 5050)), ("CO", (2100, 5400)), ("FT", (6200, 3900))):
        ms.add_text(s, height=100, dxfattribs=at("CHU-ONG")).set_placement(p)
    if opt.get("cap_net_gia"):                                                                                    # đúng hai độ dài của thông tắc nhưng cách 70 thay vì 45
        ms.add_line((6300, 2500), (6430, 2500), dxfattribs=at(WP))
        ms.add_line((6320, 2570), (6410, 2570), dxfattribs=at(WP))
    # ---- nền kiến trúc, vẽ trong khung thoát nước
    top = 5500 + (40 if opt.get("bon_cau_lech") else 0)
    low = 1600 if opt.get("ho_goc") else 1300
    for box in ((500, 1300, 7200, 1500), (500, top, 7200, top + 200), (500, low, 700, 5740), (7000, 1300, 7200, 5740), (3000, 1500, 3100, 2600), (3000, 3400, 3100, top)):
        _hatch(ms, "NEN-TUONG", _rect(*box))
    for x in (3000, 3100):
        ms.add_line((x, 2600), (x, 3400), dxfattribs=at("NEN-NET"))
    _hatch(ms, "NEN-COT", _rect(6600, 5100, 7000, 5500))
    b = _rect(850, 850, 1900, 1150)
    lean = 33 if opt.get("hop_lech") else 0
    for p, q in (*zip(b, b[1:] + b[:1]), (b[0], (b[2][0] - lean, b[2][1])), ((b[1][0], b[1][1]), (b[3][0] + lean, b[3][1]))):
        ms.add_line(p, q, dxfattribs=at("NEN-NET"))
    for name, p in (("TB-BONCAU", (1800, 4850)), ("TB-BONTAM", (4700, 4100)), ("TB-SEN", (900, 2500)), ("TB-LAVABO-DOI", (4000, 1500))):
        ms.add_blockref(name, p, dxfattribs=at("NEN-TB"))
    # ---- cấp nước, gió, chữa cháy
    ox, oy = FRAMES["CAP"][0]
    ms.add_line((ox + 2040, oy + 3000), (ox + 2040, oy + 4500), dxfattribs=at("CAP-LANH-20"))
    ms.add_line((ox + 3300, oy + 1800), (ox + 5300, oy + 1800), dxfattribs=at("CAP-LANH-20"))
    ms.add_line((ox + 5300, oy + 1800), (ox + 5300, oy + 2600), dxfattribs=at("CAP-LANH-20"))                      # đoạn nối tiếp: cùng nhánh đi trên sàn
    ms.add_text("ỐNG ĐI TRÊN SÀN", height=100, dxfattribs=at("CHU-ONG")).set_placement((ox + 4400, oy + 2300))
    ms.add_leader([(ox + 4000, oy + 1800), (ox + 4000, oy + 2350), (ox + 4350, oy + 2350)], dxfattribs=at("CHU-ONG"))
    ox, oy = FRAMES["CHAY"][0]
    ms.add_line((ox + 4000, oy + 2500), (ox + 4000, oy + 5400), dxfattribs=at("CHAY-25"))
    ox, oy = FRAMES["GIO"][0]
    ms.add_lwpolyline([(ox + x, oy + y) for x, y in _rect(4600, 4000, 6500, 5000)], close=True, dxfattribs=at("GIO-HOI"))
    for x0, y0 in ((8000, 3000), (8000, 4000)):                                                                      # ống gió đứng 200 x 100: một đường chéo, nửa đường chéo kia
        ms.add_line((ox + x0, oy + y0), (ox + x0 + 200, oy + y0 + 100), dxfattribs=at("GIO-THAI"))
        ms.add_line((ox + x0, oy + y0 + 100), (ox + x0 + 100, oy + y0 + 50), dxfattribs=at("GIO-THAI"))
    if opt.get("doi") or opt.get("don_vi"):
        from ezdxf import transform
        if opt.get("doi"):
            transform.translate(ms, (*opt["doi"], 0))
        if opt.get("don_vi"):
            transform.scale_uniform(ms, 0.001)
            doc.header["$INSUNITS"] = 6
    doc.saveas(str(path))
    return path


def pdf(path: Path) -> Path:
    """Cùng căn đó in ra PDF 1:50, xoay trang 90°, không còn lớp: hệ chỉ nhận được theo màu nét. Chỉ có ống, thông tắc và nhãn."""
    import pymupdf
    k = 72 / 25.4 / 50
    doc = pymupdf.open()
    pg = doc.new_page(width=842, height=1191)
    P = lambda p: ((p[0] + 300) * k, (6500 - p[1]) * k)
    for layer, colour in ((WP, (0, 0, 1)), (SP, (1, 0, 0)), (VP, (0, .6, 0))):
        for q in PIPES[layer]:
            for a, b in zip(q, q[1:]):
                pg.draw_line(P(a), P(b), color=colour, width=.7)
    for colour, (x, y) in (((0, 0, 1), (2500, 5000)), ((1, 0, 0), (2000, 5350))):
        pg.draw_line(P((x - 65, y)), P((x + 65, y)), color=colour, width=.7)
        pg.draw_line(P((x - 45, y + 45)), P((x + 45, y + 45)), color=colour, width=.7)
    for s, p, turn in LABELS:
        pg.insert_text(P(p), s, fontsize=5, rotate=turn)
    pg.insert_text((400, 1150), "SCALE 1:50", fontsize=8)
    pg.set_rotation(90)
    doc.save(str(path))
    return path


def schematic(path: Path) -> Path:
    """Sơ đồ nguyên lý mẫu: năm mốc tầng L10–L14; trục T1 có ống WP DN100 và SP DN150, thêm một trục WP thứ hai tên T2."""
    import pymupdf
    doc = pymupdf.open()
    pg = doc.new_page(width=600, height=700)
    for n in range(5):
        y = 620 - 120 * n
        pg.insert_text((30, y), f"LEVEL {10 + n}", fontsize=9)
        pg.draw_line((80, y), (560, y), width=.3)
    for x, code, dn, name in ((180, "WP", 100, "TRUC: T1"), (300, "SP", 150, "TRUC: T1"), (440, "WP", 80, "TRUC: T2")):
        pg.draw_line((x, 110), (x, 650), width=1.2)
        pg.insert_text((x - 20, 100), name, fontsize=9)
        for n in range(4):
            pg.insert_text((x + 5, 565 - 120 * n), f"{code}-DN{dn}", fontsize=9)
    doc.save(str(path))
    return path


def main() -> int:
    out = Path(sys.argv[1] if len(sys.argv) > 1 else "mau-mat-bang")
    out.mkdir(parents=True, exist_ok=True)
    build(out / "can-mau.dxf")
    pdf(out / "can-mau.pdf")
    schematic(out / "so-do.pdf")
    shutil.copy(PROFILE, out / "ho-so.json")
    (out / "bang-co.json").write_text(json.dumps(SIZES, ensure_ascii=False, indent=1), encoding="utf-8")
    (out / "tien-do.json").write_text(json.dumps({"du_an": "DU-AN-MAU", "goc": ".", "ho_so": "ho-so.json", "bang_co": "bang-co.json", "kho": "kho", "can": [{"thu_tu": 1, "ma": "MAU-1", "tep": "can-mau.dxf", "truc": "T1"}]}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(out.resolve())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
