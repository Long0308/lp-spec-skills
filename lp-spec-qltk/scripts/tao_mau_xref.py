# -*- coding: utf-8 -*-
"""Sinh dự án mẫu nhỏ (không có dữ liệu khách hàng) để thử toàn bộ lõi: 2 tầng, 2 căn mỗi tầng, 1 hành lang, 2 bản MEP.

    python scripts/tao_mau_xref.py <thư mục không dấu>

Cài sẵn các bẫy đã gặp thật: khối `gv` trùng tên khác hình, lớp trùng tên khác màu, LTSCALE hai nguồn khác nhau, cửa nằm vắt ranh căn,
ống chạy dài qua hành lang, mây hiệu chỉnh, nhãn có đường dẫn, mặt bằng nằm ở gốc khác nhau trong từng bản MEP.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import ezdxf
from ezdxf.math import Vec2
from ezdxf.render.mleader import ConnectionSide

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "core"))
from lpspec.xref import cad  # noqa: E402

W, H, C = 8000, 6000, 2000                       # căn rộng, sâu; hành lang sâu


def _doc(lts: float):
    d = ezdxf.new("R2018", setup=["linetypes"])
    d.header["$INSUNITS"], d.header["$LTSCALE"] = 4, lts
    d.styles.new("CHU", dxfattribs={"font": "arial.ttf", "width": .8})
    return d


def _rect(m, x0, y0, x1, y1, layer):
    m.add_lwpolyline([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], close=True, dxfattribs={"layer": layer})


def plan(k: int):
    d = _doc(1)
    for n, c in (("TUONG", 7), ("CUA", 3), ("KT-DIENTICH", 2), ("TRUC", 8), ("HATCH", 8)):
        d.layers.add(n, color=c)
    m = d.modelspace()
    for i in (0, 1):
        _rect(m, i * W, 0, (i + 1) * W, H, "TUONG")
        m.add_text(f"CAN A{i + 1}", height=250, dxfattribs={"layer": "KT-DIENTICH", "style": "CHU"}).set_placement((i * W + 3000, 3000))
    _rect(m, 0, H, 2 * W, H + C, "TUONG")
    b = d.blocks.new("CUA-DI")                   # cửa vắt qua ranh căn và hành lang
    b.add_line((0, -900), (0, 900), dxfattribs={"layer": "CUA"})
    b.add_arc((0, 0), 900, 0, 90, dxfattribs={"layer": "CUA"})
    m.add_blockref("CUA-DI", (3000, H), dxfattribs={"layer": "CUA"})
    m.add_blockref("CUA-DI", (3000 + W, H), dxfattribs={"layer": "CUA"})
    m.add_line((-2000, 3000), (2 * W + 2000, 3000), dxfattribs={"layer": "TRUC"})   # đường cùng lớp nhưng không có tên: không phải trục
    axis = [(n, (x, -4000), (x, 14000)) for n, x in (("1", 0), ("2", W), ("3", 2 * W))] + [(n, (-4000, y), (2 * W + 4000, y)) for n, y in (("A", 0), ("B", H))] + [("X.1", (-4000, 12000), (2 * W + 4000, 5000))]
    for n, p, q in axis:                         # bóng trục đứng cách đầu đường trục một bán kính
        m.add_line(p, q, dxfattribs={"layer": "TRUC"})
        z = (p[0], p[1] - 400) if p[0] == q[0] else (p[0] - 400, p[1])
        m.add_circle(z, 400, dxfattribs={"layer": "TRUC"})
        m.add_text(n, height=350, dxfattribs={"layer": "TRUC", "style": "CHU"}).set_placement(z, align=ezdxf.enums.TextEntityAlignment.MIDDLE_CENTER)
    h = m.add_hatch(color=8, dxfattribs={"layer": "HATCH"})   # hatch kéo qua hai căn
    h.set_pattern_fill("ANSI31", scale=50)
    h.paths.add_polyline_path([(6000, 0), (10000, 0), (10000, 300), (6000, 300)], is_closed=True)
    x = 14000                                    # trục kỹ thuật gạch chéo, sát hành lang
    _rect(m, x, H + C, x + 800, H + C + 600, "TUONG")
    m.add_line((x, H + C), (x + 800, H + C + 600), dxfattribs={"layer": "TUONG"})
    m.add_line((x, H + C + 600), (x + 800, H + C), dxfattribs={"layer": "TUONG"})
    if k == 2:
        m.add_line((1000, 1000), (1000, 4000), dxfattribs={"layer": "TUONG"})
    return d


def _base(lts: float, color: int, gv: str, at: list):
    d = _doc(lts)
    d.layers.add("ONG", color=color, linetype="DASHED")
    d.layers.add("CHU-MEP", color=2)
    d.layers.add("REV CLOUD", color=1)
    d.layers.add("AN", color=6).off()
    b = d.blocks.new("gv")
    if gv == "tron":
        b.add_circle((0, 0), 100, dxfattribs={"layer": "ONG"})
    else:
        b.add_lwpolyline([(-100, -100), (100, -100), (100, 100), (-100, 100)], close=True, dxfattribs={"layer": "ONG"})
    d.xrefs = at                                 # AutoCAD gắn xref thật ở bước lưu
    return d


def _tag(m, d, x, y, ax, ay, s):
    m.add_text(s, height=125, dxfattribs={"layer": "CHU-MEP", "style": "CHU"}).set_placement((ax, ay))
    m.add_leader([(x, y), (ax, ay)], dxfattribs={"layer": "CHU-MEP"})


def water(extra: bool = False):
    at = [(1, (100000, 0)), (2, (100000, 50000))]
    d = _base(100, 4, "tron", at)
    m = d.modelspace()
    for k, (ox, oy) in at:
        m.add_line((ox - 5000, oy + 7000), (ox + 30000, oy + 7000), dxfattribs={"layer": "ONG"})   # trục chính chạy suốt hành lang
        for i in (0, 1):
            x = ox + i * W
            m.add_lwpolyline([(x + 2000, oy + 5600), (x + 2000, oy + 2000), (x + 5000, oy + 2000)], dxfattribs={"layer": "ONG"})
            m.add_blockref("gv", (x + 2000, oy + 4000), dxfattribs={"layer": "ONG"})
            m.add_text("DN25", height=125, dxfattribs={"layer": "CHU-MEP", "style": "CHU"}).set_placement((x + 2200, oy + 3000))
            m.add_blockref("gv", (x + 6000, oy + 7000), dxfattribs={"layer": "ONG"})
        _tag(m, d, ox + 4000, oy + 7000, ox + 4500, oy + 9500, "DN50-CW")
        m.add_text("KHONG LAY", height=125, dxfattribs={"layer": "AN", "style": "CHU"}).set_placement((ox + 3000, oy + 4000))
        q = [(ox + 1500 + 300 * j, oy + 3600, .5) for j in range(5)] + [(ox + 2700 - 300 * j, oy + 4400, .5) for j in range(5)]
        m.add_lwpolyline(q, format="xyb", close=True, dxfattribs={"layer": "REV CLOUD"})
    if extra:                                    # bản phát hành sau: chỉ căn A1 tầng 2 thêm một van và đổi cỡ một ống
        m.add_blockref("gv", (100000 + 3500, 50000 + 2000), dxfattribs={"layer": "ONG"})
        next(t for t in m.query("TEXT") if t.dxf.text == "DN25" and t.dxf.insert.y > 50000 and t.dxf.insert.x < 100000 + W).dxf.text = "DN32"
    return d


def air():
    at = [(1, (0, 0)), (2, (0, 50000))]
    d = _base(50, 5, "vuong", at)
    d.styles.get("Standard").dxf.font, d.styles.get("Standard").dxf.width = "times.ttf", .6     # Standard của nguồn này khác Standard của khung
    m = d.modelspace()
    for k, (ox, oy) in at:
        _rect(m, ox - 1000, oy + 7400, ox + 20000, oy + 7700, "ONG")
        for i in (0, 1):
            x = ox + i * W
            _rect(m, x + 5500, oy + 3500, x + 6500, oy + 4500, "ONG")
            m.add_blockref("gv", (x + 6000, oy + 4000), dxfattribs={"layer": "ONG"})
            ml = m.add_multileader_mtext("Standard", dxfattribs={"layer": "CHU-MEP"})     # nhãn mũi tên: kiểu chữ giữ bằng tham chiếu, không bằng tên
            ml.set_content("MIENG GIO 1000x250", char_height=125, style="Standard")
            ml.add_leader_line(ConnectionSide.left, [Vec2(x + 5000, oy + 1500)])
            ml.build(insert=Vec2(x + 5600, oy + 2200))
            m.add_text("FCU-01", height=125, dxfattribs={"layer": "CHU-MEP", "style": "CHU"}).set_placement((x + 5600, oy + 3200))
        if k == 1:
            m.add_blockref("gv", (ox + 9000, oy + 7550), dxfattribs={"layer": "ONG"})
    return d


def profile(root: Path) -> dict:
    s = dict(tile=[2, 1], scales=[50, 75, 100, 125], border=[12, 10, 829, 584], strip=42)
    row = lambda src, mode: [dict(src=src, at="auto", mode=mode)]
    SY = [["N", "CẤP NƯỚC"], ["G", "THÔNG GIÓ"]]
    return dict(name="Mau thu", root=str(root), issue="Bản mẫu", protected=["TANG 9"], ltscale=100, plans={"1": "Xref/MB TANG 1.dwg", "2": "Xref/MB TANG 2.dwg"}, sources=dict(NUOC=dict(file="Nuoc/NUOC.dwg", label="NUOC-01"), GIO=dict(file="Gio/GIO.dwg", label="GIO-01")),
                grid=dict(x={"1": 0, "2": W, "3": 2 * W}, y={"A": 0, "B": H}), rules=dict(arch_drop_layers=["KT-DIENTICH"]),
                zones={"A1": dict(poly=[[0, 0], [W, 0], [W, H], [0, H]]), "A2": dict(poly=[[W, 0], [2 * W, 0], [2 * W, H], [W, H]]), "HL": dict(rects=[[0, H, 2 * W, H + C]], shafts=dict(size=[280, 3200], near=700, grow=100))},
                sets={"can-ho": dict(folder="TANG {level}/Căn {unit}", file="Căn {unit}", xref="KT {unit}", title="CĂN {unit} (TẦNG {level})", systems=SY, frame=dict(cols=2, limits="auto", min=[12000, 9000], strip=1000, text=[550, 320, 180], mark=[150, 160], layer="KHUNG-HE"), sheet=s,
                                     items={f"{k}/{u}": dict(plan=str(k), zone=u, vars=dict(level=str(k), unit=u), pick=dict(N=row("NUOC", "lev"), G=row("GIO", "typ"))) for k in (1, 2) for u in ("A1", "A2")}),
                      "hanh-lang": dict(folder="HANH LANG/TANG {level}", file="Hành lang - TẦNG {level}", xref="KT hành lang - TẦNG {level}", title="HÀNH LANG TẦNG {level}", systems=SY, frame=dict(cols=2, axes="day-du", limits=[-3000, 3000, 19000, 13000], pitch=[30000, 20000], strip=1000, text=[550, 320, 180], mark=[150, 160], layer="KHUNG-HE"), sheet=s,
                                        compare=dict(ref="1", scope="Hành lang mẫu."), items={str(k): dict(plan=str(k), zone="HL", vars=dict(level=str(k)), pick=dict(N=row("NUOC", "zone"), G=row("GIO", "zone"))) for k in (1, 2)})})


def save(jobs: list):
    """[(tài liệu ezdxf, tệp DWG đích)]: AutoCAD mở DXF rồi lưu thành DWG thật."""
    J = []
    for i, (d, out) in enumerate(jobs):
        out.parent.mkdir(parents=True, exist_ok=True)
        x = out.parent / f"mau{i}.dxf"           # nằm đúng thư mục đích để đường dẫn xref tương đối có thật
        d.saveas(x)
        out.unlink(missing_ok=True)
        L = []
        for k, (a, b) in getattr(d, "xrefs", []):
            f = out.parents[1] / "Xref" / f"MB TANG {k}.dwg"
            L += [cad.cmd("_.-XREF", "_A", str(f), "_non", f"{a},{b}", "1", "1", "0"), cad.cmd("_.-XREF", "_P", f.stem, f"..\\Xref\\{f.name}")]
        J.append((x, ['(setvar "CTAB" "Model")', *L, cad.cmd("_.SAVEAS", "2018", str(out))], f"mau{i}", 90))
    for r, (_, out) in zip(cad.many(J), jobs):
        r.need()
        if not out.is_file():
            raise cad.CadError(f"Không tạo được {out}\n{r.tail()}")
        for f in out.parent.glob("mau?.*"):
            f.unlink()


def make(base: Path) -> Path:
    """Tạo dự án mẫu trong `base`, trả đường dẫn hồ sơ."""
    root, tmp = base / "CAD", base / "tam"
    tmp.mkdir(parents=True, exist_ok=True)
    save([(plan(1), root / "Xref/MB TANG 1.dwg"), (plan(2), root / "Xref/MB TANG 2.dwg")])
    save([(water(), root / "Nuoc/NUOC.dwg"), (air(), root / "Gio/GIO.dwg")])
    p = base / "mau-thu.json"
    p.write_text(json.dumps(profile(root), ensure_ascii=False, indent=1), encoding="utf-8")
    return p


if __name__ == "__main__":
    print(make(Path(sys.argv[1])))
