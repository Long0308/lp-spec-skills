# -*- coding: utf-8 -*-
"""CỔNG bộ shop điện dạng CAD: đọc lại từng tệp .dxf và .dwg đã ghi, đối chiếu với dữ liệu bốc và quy định của nhà thầu.

    python cong/gauntlet_cad_shop.py [--job <thư mục job>] [--workers 8] [--pdf 3]

Mốc không lấy từ chính hàm ghi: số đối tượng đếm lại từ dien/<bộ>/<tờ>.json và dien/goc/…, hệ của từng mạch tính lại từ loại thiết bị,
số hiệu và tên bản vẽ từ pairs.json, khổ giấy, lề, cỡ chữ từ khối `cad` của profile, nền và trục đọc lại từ PDF, tệp .dwg đọc bằng bộ đọc thứ hai.

  C1  bộ tờ: đủ bìa, danh mục, ký hiệu, bảng mạch, bố trí thiết bị, mỗi hệ có mặt một tờ phân line và một tờ ống + kéo dây (route_sheets merged) hoặc một tờ ống rồi một tờ
      kéo dây (split), mỗi loại đủ tờ chia phần; khổ giấy, thiết bị in, bảng nét in, in 1:1. DI-35/24: có thiết bị gắn tường bám được mặt tường (đếm lại) thì có tờ thiết bị
      trên tường ngay sau tờ thiết bị; có chiều cao tầng thì cuối bộ có đủ tờ mặt cắt (mỗi tờ `per_sheet` bức tường đủ `min_devices` thiết bị, đếm lại)
  C2  khung nhìn: khoá, trên lớp không in, đúng kích thước vùng vẽ và tỉ lệ; tờ thiết bị ẩn dây và ống, tờ phân line ẩn ống, tờ ống ẩn dây (split: ẩn cả nhãn dây và tuyến dây kéo),
      tờ kéo dây ẩn tuyến ống và kích thước, hệ khác bị ẩn; tờ chia phần có mặt bằng vị trí. model_layout frames (DI-32): mỗi tờ nhìn đúng vào ô của bản mình (khung nhìn nằm
      trọn trong ô), bản có khung chữ nhật và tên tờ phía trên, bản không chứa lớp tờ đó phải ẩn và có đủ lớp tờ đó hiện
  C3  phần vẽ nằm lọt khung nhìn của tờ tổng; các tờ chia phần phủ kín phần vẽ
  C4  khung tên từng tờ: số hiệu, tỉ lệ, khổ đúng; tên bản vẽ còn đủ chữ; không dòng chữ nào tràn ô
  C5  Model so với dữ liệu bốc: thiết bị theo lớp, dây, tuyến ống, hộp nối, số mạch, nền, trục; không đối tượng nào đặt màu riêng. Frames: mọi đối tượng Model nằm trong ô của
      một bản; mỗi lớp lấy bản đầu tiên có lớp đó làm bản gốc (dời về toạ độ gốc rồi kiểm như một Model), các bản khác có lớp đó phải trùng từng đối tượng (dấu vân: loại,
      lớp, toạ độ dời về gốc, chữ, kiểu nét, ltscale, góc). Kiểu nét cỡ ống theo mm thật (conduit_sizes.pattern, DI-33): đọc lại định nghĩa trong tệp, gạch, chữ, bước đúng số
      của mẫu, $PSLTSCALE 0.
      Tuyến ống bề rộng 0 mang kiểu nét đúng cỡ ống của đoạn (đếm lại từ số mạch đi chung), số đa tuyến bằng số dải cùng cỡ. Mỗi nút của tuyến có một khối hộp đấu nối đúng
      số nhánh (hai nhánh: thẳng hay chữ L), xoay cho nhánh trùng hướng tuyến, hoặc một chấm khi thư viện không có khối; khối + chấm = số nút. Split: tuyến dây kéo bề rộng 0,
      tuyến có góc thì bo cung; mỗi nhãn trên tờ kéo dây một mũi dẫn có đầu mũi tên chạm tuyến.
      Kích thước theo cách nhà thầu ghi: chỉ ngang hoặc dọc; chuỗi dọc tuyến ống đếm lại độc lập (số lượng và tổng chiều dài theo hệ); mỗi điểm đo bám một nút của tuyến
      hoặc một trục; chuỗi kích thước trục khép đúng bằng kích thước tổng; kích thước định vị thiết bị (lớp riêng của tờ thiết bị) đếm lại độc lập, mỗi điểm đo bám
      tâm một thiết bị thuộc loại được ghi hoặc một mặt tường. Tờ thiết bị trên tường (DI-35): chuỗi dọc tường đếm lại độc lập (số, tổng mm; điểm đo bám tâm thiết bị gắn
      tường hoặc mặt tường), nhãn cao độ `FFL + …` đúng số và đúng số cụm có cao độ, mỗi cụm có cao độ một khung nét đứt và một đường dẫn chạm cụm, mỗi cụm một nhãn ống.
      Mặt cắt tường (DI-24): mỗi bức tường đủ thiết bị một hình có đủ mặt đứng thiết bị có cao độ, mỗi thiết bị một ống thẳng đứng từ trần, không ống nào xiên, mỗi ống một
      nhãn một mũi dẫn chạm ống. Tuyến ống và tường (DI-41, routing.on): đếm lại từ đa tuyến ống trong tệp và mặt tường đọc lại từ PDF: không chỗ xuyên nào xiên, không
      đoạn thẳng nào xuyên quá routing.max_wall_crossings bức tường, mỗi chỗ xuyên vuông góc có một ký hiệu ống lót (hình chữ nhật kín trên lớp hộp đấu nối) trùm lên,
      số chỗ xuyên, số ký hiệu ống lót và số ký hiệu ống đi xuống khớp bảng kê
  C6  chữ: hệ số bề rộng và kiểu chữ của mẫu; chữ trong Model cao bằng cỡ giấy nhân tỉ lệ đọc; nhãn dây đúng mã mạch; split: nhãn về tủ đúng mẫu `wiring.home_label`
  C7  DWG: mỗi tờ có tệp .dwg; bộ đọc thứ hai thấy đủ layout và số đối tượng Model bằng tệp .dxf (cần AutoCAD lúc dựng)
  C8  lỗi cấy: ba mươi lăm kiểu hỏng trên bản sao của một tờ, mỗi kiểu phải làm đỏ đúng mục của nó; tờ đó khi chưa cấy phải xanh (kiểu cần khối hộp đấu nối, kiểu nét
      cỡ ống, tờ kéo dây, bản chép theo tờ, tờ thiết bị trên tường hay hình mặt cắt chỉ cấy khi tờ có thứ đó; kiểu bỏ qua được in kèm lý do)
Thoát 0 = xanh.
"""
from __future__ import annotations

import argparse
import bisect
import json
import math
import os
import re
import sys
import time
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "core"))
from lpspec import cad_shopdrawing_sheet as cs, config, electrical_route as er, engines, equipment   # noqa: E402
from lpspec.engines import PT_MM                                                     # noqa: E402

JOB = Path(r"D:\66.QLTK-SPEC\_out\prj-30_7-vs-30_11")
C8_MAX_MODEL = 30000                                                   # tệp cấy lỗi: tới chừng này đối tượng Model (đọc DXF 450.000 đối tượng mất vài phút mỗi lượt)
ROLES = ("wire", "conduit", "num", "note", "dim")
EXTRA = ("jbox", "wiring")                                            # lớp khối hộp đấu nối, lớp tuyến dây kéo (DI-27/28), chỉ khi profile khai


def roles(shop: dict) -> tuple:
    return (*ROLES, *(r for r in EXTRA if r in shop["layers"]))


def size_of(n: int, cfg: dict) -> str:
    """Cỡ ống của một đoạn có `n` mạch đi chung, đếm lại theo quy định `conduit_sizes` (luật min_circuits lớn nhất không vượt n; không có thì default)."""
    hit = [r for r in cfg.get("rules") or [] if n >= r.get("min_circuits", 0)]
    return str(max(hit, key=lambda r: r.get("min_circuits", 0))["size"] if hit else cfg.get("default") or "D20")


def ways_at(node: tuple, legs: list, tol: float) -> frozenset:
    """Hướng chuẩn (0, 90, 180, 270) của các nhánh ống đi ra khỏi một nút; đoạn xuyên qua nút cho hai hướng đối nhau."""
    deg = lambda dx, dy: int(round(math.degrees(math.atan2(dy, dx)) / 90) * 90) % 360
    out = set()
    for a, b in legs:
        n = math.dist(a, b)
        if n <= tol:
            continue
        if math.dist(a, node) <= tol:
            out.add(deg(b[0] - a[0], b[1] - a[1]))
        elif math.dist(b, node) <= tol:
            out.add(deg(a[0] - b[0], a[1] - b[1]))
        else:
            t = ((node[0] - a[0]) * (b[0] - a[0]) + (node[1] - a[1]) * (b[1] - a[1])) / n ** 2
            if 0 < t < 1 and math.dist(node, (a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1]))) <= tol:
                out |= {deg(b[0] - a[0], b[1] - a[1]), deg(a[0] - b[0], a[1] - b[1])}
    return frozenset(out)


def arms_of(outline: list) -> frozenset:
    """Hướng các nhánh của một khối hộp đấu nối: hướng chuẩn mà nét của khối vươn (từ gốc khối) tới ít nhất 80 % tầm xa nhất."""
    pts = [p for q in outline for p in q]
    if not pts:
        return frozenset()
    reach = {0: max(p[0] for p in pts), 90: max(p[1] for p in pts), 180: max(-p[0] for p in pts), 270: max(-p[1] for p in pts)}
    far = max(reach.values())
    return frozenset(d for d, r in reach.items() if far > 0 and r >= .8 * far)


def to_segment(p: tuple, a: tuple, b: tuple) -> float:
    """Khoảng cách từ điểm tới đoạn thẳng."""
    n = math.dist(a, b)
    if n < 1e-9:
        return math.dist(p, a)
    t = max(0.0, min(1.0, ((p[0] - a[0]) * (b[0] - a[0]) + (p[1] - a[1]) * (b[1] - a[1])) / n ** 2))
    return math.dist(p, (a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])))


def turns(pts: list) -> bool:
    """Đa tuyến có chỗ đổi hướng (góc giữa hai đoạn kề từ 1° trở lên) không."""
    pts = [p for i, p in enumerate(pts) if i == 0 or p != pts[i - 1]]
    for a, v, b in zip(pts, pts[1:], pts[2:]):
        d1, d2 = (v[0] - a[0], v[1] - a[1]), (b[0] - v[0], b[1] - v[1])
        if abs(math.degrees(math.atan2(d1[0] * d2[1] - d1[1] * d2[0], d1[0] * d2[0] + d1[1] * d2[1]))) >= 1.0:
            return True
    return False


def ref_point(e) -> tuple:
    """Một điểm đại diện của đối tượng Model để gán nó về ô của một bản (frames): đỉnh đầu, điểm chèn, điểm định nghĩa; khối chèn lấy tâm hộp bao (khối nền chèn ở gốc toạ độ)."""
    from ezdxf import bbox
    t = e.dxftype()
    if t == "LWPOLYLINE":
        p = next(iter(e.get_points("xy")))
        return float(p[0]), float(p[1])
    if t == "LINE":
        return float(e.dxf.start.x), float(e.dxf.start.y)
    if t == "TEXT":
        return float(e.dxf.insert.x), float(e.dxf.insert.y)
    if t == "DIMENSION":
        return float(e.dxf.defpoint.x), float(e.dxf.defpoint.y)
    if t == "LEADER" and e.vertices:
        v = tuple(e.vertices[0])
        return float(v[0]), float(v[1])
    if t == "CIRCLE":
        return float(e.dxf.center.x), float(e.dxf.center.y)
    if t == "INSERT" and not e.dxf.get("rotation", 0.0) and e.dxf.get("xscale", 1.0) == 1.0 and e.dxf.get("yscale", 1.0) == 1.0 and e.doc is not None:
        key = (id(e.doc), e.dxf.name)                                  # khối nền chèn nguyên cỡ ở mỗi bản: tâm hộp bao của khối tính một lần, cộng điểm chèn
        if key not in _BLOCK_CENTRE:
            blk = e.doc.blocks.get(e.dxf.name)
            box = bbox.extents(blk, fast=True) if blk is not None else None
            _BLOCK_CENTRE[key] = (float(box.center.x), float(box.center.y)) if box is not None and box.has_data else None
        c = _BLOCK_CENTRE[key]
        if c is not None:
            return float(e.dxf.insert.x) + c[0], float(e.dxf.insert.y) + c[1]
    c = bbox.extents([e], fast=True).center
    return float(c.x), float(c.y)


_BLOCK_CENTRE = {}                                                     # (id tài liệu, tên khối) -> tâm hộp bao của khối


def fingerprint(e, offset: tuple) -> tuple:
    """Dấu vân của một đối tượng sau khi dời về bản gốc: hai bản chép của cùng một tờ gốc phải cho cùng tập dấu vân (loại, lớp, toạ độ, chữ, kiểu nét, ltscale, góc, cỡ)."""
    dx, dy = offset
    at = lambda p: (round(float(p[0]) - dx, 1), round(float(p[1]) - dy, 1))
    t, la = e.dxftype(), e.dxf.layer
    if t == "LWPOLYLINE":
        return (t, la, tuple(at(p) for p in e.get_points("xy")), round(e.dxf.get("const_width", 0), 3), e.dxf.get("linetype", "BYLAYER"), round(e.dxf.get("ltscale", 1.0), 4), e.closed)
    if t == "LINE":
        return (t, la, at(e.dxf.start), at(e.dxf.end), e.dxf.get("linetype", "BYLAYER"), round(e.dxf.get("ltscale", 1.0), 4))
    if t == "TEXT":
        return (t, la, at(e.dxf.insert), e.dxf.text, round(e.dxf.height, 3), round(e.dxf.get("rotation", 0.0), 2))
    if t == "INSERT":
        return (t, la, e.dxf.name, at(e.dxf.insert), round(e.dxf.get("rotation", 0.0), 2), round(e.dxf.get("xscale", 1.0), 5), tuple(sorted((a.dxf.tag, a.dxf.text) for a in e.attribs)))
    if t == "DIMENSION":
        return (t, la, at(e.dxf.defpoint), at(e.dxf.defpoint2), at(e.dxf.defpoint3), round(e.dxf.get("angle", 0.0), 2), round(e.get_measurement(), 1))
    if t == "LEADER":
        return (t, la, tuple(at(v) for v in e.vertices), e.dxf.get("has_arrowhead", 1))
    if t == "CIRCLE":
        return (t, la, at(e.dxf.center), round(e.dxf.radius, 3))
    return (t, la)


def _close(a, b, tol: float = 0.3) -> bool:
    """Hai dấu vân trùng nhau: số lệch không quá `tol` (toạ độ dời về gốc lệch một ulp có thể làm round(…, 1) nhảy bậc), còn lại bằng nhau."""
    if isinstance(a, tuple) and isinstance(b, tuple):
        return len(a) == len(b) and all(_close(x, y, tol) for x, y in zip(a, b))
    if isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool) and not isinstance(b, bool):
        return abs(a - b) <= tol
    return a == b


def _shape(k):
    """Phần không phải số thực của một dấu vân (loại, lớp, chữ, kiểu nét, số nguyên): hai dấu vân `_close` phải có phần này bằng nhau."""
    if isinstance(k, tuple):
        return tuple(_shape(x) for x in k)
    return None if isinstance(k, float) else k


def _first(k) -> float:
    """Số thực đầu tiên trong dấu vân (toạ độ đầu); không có thì 0."""
    if isinstance(k, tuple):
        for x in k:
            v = _first(x)
            if v is not None:
                return v
        return None
    return k if isinstance(k, float) else None


def unmatched(a: Counter, b: Counter) -> int:
    """Số đối tượng không ghép được giữa hai tập dấu vân: so bằng trước; phần còn lại băm theo (phần không-số, toạ độ đầu làm tròn 1 mm) và chỉ so `_close` với
    ba ô lân cận (lệch dưới 0,3 mm không thể rơi xa hơn một ô), nên gần tuyến tính. Đo 26/12/2026: 5.000 dấu vân lệch hết, cách cũ từng cặp 36 s, cách này dưới 1 s."""
    left, right = list((a - b).elements()), list((b - a).elements())
    bins = defaultdict(list)
    for j, k2 in enumerate(right):
        bins[(_shape(k2), math.floor(_first(k2) or 0.0))].append(j)
    taken, lost = set(), 0
    for k in left:
        sh, f = _shape(k), math.floor(_first(k) or 0.0)
        j = next((j for off in (0, -1, 1) for j in bins.get((sh, f + off), ()) if j not in taken and _close(k, right[j])), None)
        if j is None:
            lost += 1
        else:
            taken.add(j)
    return lost + len(right) - len(taken)


def expected(job: Path, row: dict, items: dict, cfg: dict, faces: tuple = ((), ())) -> dict:
    """Số đo của Model tính lại từ dữ liệu bốc, không gọi mã dựng bản shop. `faces` (mặt tường theo mm, đọc lại từ PDF): khi quy định `routing.on`, hình tuyến lấy qua
    electrical_route.reroute (cùng hàm lõi dùng, vì tuyến vẽ ra không còn là tuyến của dữ liệu bốc); chỗ cắt tường thì check() đếm lại riêng từ tệp."""
    side, key = row["side"], row["key"]
    s = json.loads((job / "dien" / side / f"{key}.json").read_text(encoding="utf-8"))
    raw = json.loads((job / "dien" / "goc" / side / f"{key}.json").read_text(encoding="utf-8"))
    cad, shop = cfg["cad"], cfg["shop"]
    polys = {tuple(d["box"]): len(d["polys"]) for d in raw["devices"]}
    order = [g["id"] for g in shop["groups"]]
    kind_group = {k: g["id"] for g in shop["groups"] for k in g["kinds"]}
    group = {}
    for c in s["circuits"]:                                            # hệ của mạch: hệ có nhiều thiết bị nhất trong mạch
        votes = Counter(kind_group[items[s["devices"][i]["g"]]["kind"]] for i in c["devices"] if items[s["devices"][i]["g"]]["kind"] in kind_group)
        if votes:
            group[c["id"]] = votes.most_common(1)[0][0]
    k, height = PT_MM * s["scale"], row["page_pt"][1]
    at = lambda p: (p[0] * k, (height - p[1]) * k)
    snap = lambda p, step: (round(p[0] / step), round(p[1] / step))
    out = {"devices": Counter(), "symbols": [], "wires": len(s["wires"]), "routes": len(s["shop"]) + len(s["homes"]), "numbers": sum(len(c["devices"]) for c in s["circuits"] if c["id"] in group),
           "dims": Counter(), "dim_mm": Counter(), "dots": 0, "codes": set(), "groups": set(), "scale": s["scale"], "centres": []}
    dev_kinds = set((shop.get("device_dims") or {}).get("kinds") or []) if (shop.get("device_dims") or {}).get("on") else set()
    wall_kinds, off_wall = set((shop.get("wall_sheet") or {}).get("kinds") or []), ("âm sàn", "âm trần", "gắn trần")
    out["wall_devices"] = []                                           # ((x, y), loại, cỡ) của thiết bị gắn tường: loại trong wall_sheet.kinds hoặc kiểu lắp ghi "tường"
    sym = shop.get("symbols") or {}                                    # loại nào phải là khối chèn: tính lại từ quy định, bảng ký hiệu kèm thư viện và tên khối có trong tệp thư viện
    library = cs.symbol_library(sym)
    in_library, legend, info = set(cs.symbol_names(library)), cs.legend_names(library), cs.legend_info(library)
    def block_of(g: str):
        name = next((b for rule, b in (sym.get("names") or {}).items() if re.search(rule, items[g].get("name") or "", re.I)), None) or cs.legend_block(legend, items[g].get("name") or "") \
            or (sym.get("kinds") or {}).get(items[g]["kind"])
        return name if sym.get("on", True) and name in in_library else None
    for d in s["devices"]:
        kind = items[d["g"]]["kind"]
        if block_of(d["g"]) and polys[tuple(d["box"])]:
            (ax, ay), (bx, by) = at(d["box"][:2]), at(d["box"][2:])
            out["symbols"].append((cad["kind"].get(kind, cad["extra"]["unnamed"]), block_of(d["g"]), ((ax + bx) / 2, (ay + by) / 2), max(abs(bx - ax), abs(by - ay))))
        else:
            out["devices"][cad["kind"].get(kind, cad["extra"]["unnamed"])] += polys[tuple(d["box"])]
        if kind in kind_group:
            out["groups"].add(kind_group[kind])
        if kind in dev_kinds and polys[tuple(d["box"])]:                   # tâm hình thiết bị: mốc của chuỗi định vị thiết bị
            (ax, ay), (bx, by) = at(d["box"][:2]), at(d["box"][2:])
            out["centres"].append(((ax + bx) / 2, (ay + by) / 2))
        mount = (items[d["g"]].get("mount") or "").lower()
        if polys[tuple(d["box"])] and not any(m in mount for m in off_wall) and (kind in wall_kinds or "tường" in mount):
            (ax, ay), (bx, by) = at(d["box"][:2]), at(d["box"][2:])
            out["wall_devices"].append((((ax + bx) / 2, (ay + by) / 2), kind, max(abs(bx - ax), abs(by - ay))))
    wired = {i for c in s["circuits"] for i in c["wires"] if c["id"] in group}
    out["groups"] |= {group[c["id"]] for c in s["circuits"] if c["id"] in group and (set(c["wires"]) & wired)}
    out["groups"] |= {group[q["circuit"]] for q in s["shop"] if not q["new"] and q.get("circuit") in group}
    out["groups"] = [g for g in order if g in out["groups"]]
    for c in s["circuits"]:
        out["codes"].add(next((p.rsplit("/", 1)[1].strip() for p in c.get("panels") or [] if "/" in p and p.rsplit("/", 1)[1].strip()), c["id"]))
    nodes, segs, out["legs"], out["shared"], out["home_legs"] = {}, set(), defaultdict(list), defaultdict(list), defaultdict(list)
    code_of = {c["id"]: next((p.rsplit("/", 1)[1].strip() for p in c.get("panels") or [] if "/" in p and p.rsplit("/", 1)[1].strip()), c["id"]) for c in s["circuits"]}
    clean = lambda pts: [p for i, p in enumerate(pts) if i == 0 or p != pts[i - 1]]
    shop_mm = [{"pts": clean([at(p) for p in q["pts"]]), "new": q["new"], "circuit": q.get("circuit")} for q in s["shop"]]
    homes_mm = [{"pts": clean([at(p) for p in h["pts"]]), "circuit": h.get("circuit"), "to": h["to"]} for h in s["homes"]]
    rcfg, out["routing"] = er.cfg_of(shop), None                      # DI-41: tuyến dựng lại theo mặt tường khi routing.on và tờ có mặt tường
    if rcfg.get("on", True) and (faces[0] or faces[1]):
        dev_mm = []
        for d in s["devices"]:
            (ax_, ay_), (bx_, by_) = at(d["box"][:2]), at(d["box"][2:])
            box_ = (min(ax_, bx_), min(ay_, by_), max(ax_, bx_), max(ay_, by_))
            dev_mm.append({"centre": ((box_[0] + box_[2]) / 2, (box_[1] + box_[3]) / 2), "box": box_, "kind": items[d["g"]]["kind"], "mount": items[d["g"]].get("mount"),
                           "size": max(box_[2] - box_[0], box_[3] - box_[1])})
        shop_mm, homes_mm, out["routing"] = er.reroute(shop_mm, homes_mm, faces, dev_mm, shop, group.get)
    routes = []                                                        # (hệ, đỉnh) của tuyến có hệ, để đếm dải cỡ ống và tuyến dây kéo
    for q in shop_mm:
        gid = group.get(q.get("circuit"))
        if q["new"] or not gid:
            continue
        pts = q["pts"]
        routes.append((gid, pts))
        for p in (pts[0], pts[-1]):
            nodes.setdefault(snap(p, 20), (p, gid))
        for a, b in zip(pts, pts[1:]):
            key2 = (gid, tuple(sorted((snap(a, 10), snap(b, 10)))))
            out["shared"][key2].append(code_of[q["circuit"]])
            if key2 not in segs:
                segs.add(key2)
                out["legs"][gid].append((a, b))
    out["homes"] = []
    for h in homes_mm:
        gid = group.get(h.get("circuit"))
        pts = h["pts"]
        if gid:
            out["home_legs"][gid] += list(zip(pts, pts[1:]))
            out["homes"].append((gid, pts, (shop.get("wiring") or {}).get("home_label", "TỚI {to}/{line}").format(to=h["to"], line=code_of.get(h["circuit"], h["circuit"])).upper()))
    # tuyến ống: số đa tuyến = số dải đoạn liền nhau cùng cỡ ống (kiểu nét bật), mỗi tuyến một đa tuyến khi tắt; tuyến về tủ cỡ mặc định
    csz = shop.get("conduit_sizes") or {}
    out["typed"] = bool(csz.get("on", True))
    out["sizes"] = {}
    n_routes = sum(1 for q in shop_mm if q["new"] or not group.get(q.get("circuit"))) + len(homes_mm)
    for gid, pts in routes:
        sizes = [size_of(len(out["shared"][(gid, tuple(sorted((snap(a, 10), snap(b, 10)))))]), csz) for a, b in zip(pts, pts[1:])]
        for (a, b), size in zip(zip(pts, pts[1:]), sizes):
            out["sizes"][(gid, tuple(sorted((snap(a, 10), snap(b, 10)))))] = size
        n_routes += 1 + sum(1 for x, y in zip(sizes, sizes[1:]) if x != y) if out["typed"] and sizes else 1
    out["routes"] = n_routes
    out["wiring"] = Counter(gid for gid, _ in routes) + Counter(gid for gid, _, _ in out["homes"])
    out["curved"] = sum(1 for gid, pts in routes if turns(pts)) + sum(1 for _, pts, _ in out["homes"] if turns(pts))
    # hộp đấu nối: mỗi nút một khối đúng số nhánh (hai nhánh: thẳng hay chữ L) khi thư viện có, không thì một chấm
    jcfg = shop.get("junction") or {}
    ways = (info.get("junction_ways") or {}) if jcfg.get("on", True) and "jbox" in shop["layers"] else {}
    straight = set(info.get("junction_straight") or [])
    out["nodes"], out["junctions"], out["dots"] = [], 0, 0
    for p, gid in nodes.values():
        dirs = ways_at(p, out["legs"][gid] + out["home_legs"][gid], jcfg.get("tol_mm", 20.0))
        n = len(dirs)
        names = [name for name, w in ways.items() if w == n and name in in_library and (n != 2 or (name in straight) == (max(dirs) - min(dirs) == 180))]
        out["nodes"].append((p, gid, dirs, names))
        out["junctions" if names else "dots"] += 1
    return out


def wall_hits(a: tuple, b: tuple, faces: tuple, tol: float) -> list:
    """[(vị trí dọc đoạn từ a, vuông góc?)] các mặt tường mà đoạn a→b đi XUYÊN qua, viết riêng trong cổng: giao điểm nằm hẳn trong đoạn (không tính chạm đầu) và trong tầm
    mặt (dung sai `tol`); đoạn song song với mặt (kể cả nằm trên nét) không tính; đoạn ngang/dọc (lệch không quá `tol`) là vuông góc, còn lại là xiên."""
    ver, hor = faces
    dx, dy = b[0] - a[0], b[1] - a[1]
    length = math.hypot(dx, dy)
    out = []
    if length < 1e-6:
        return out
    for x, y0, y1 in ver if abs(dx) > tol else ():
        t = (x - a[0]) / dx
        if 1e-6 < t < 1 - 1e-6 and y0 - tol <= a[1] + t * dy <= y1 + tol:
            out.append((t * length, abs(dy) <= tol))
    for y, x0, x1 in hor if abs(dy) > tol else ():
        t = (y - a[1]) / dy
        if 1e-6 < t < 1 - 1e-6 and x0 - tol <= a[0] + t * dx <= x1 + tol:
            out.append((t * length, abs(dx) <= tol))
    return sorted(out)


def group_walls(hits: list, thick: float) -> list:
    """[(vị trí giữa bức tường dọc đoạn, số mặt, vuông góc?)]: các mặt cách nhau không quá `thick` dọc đoạn là MỘT bức tường (hai mặt của một bức tường là một lần xuyên)."""
    out = []
    for pos, perp in sorted(hits):
        if out and pos - out[-1][0] <= thick:
            first, n, ok = out[-1]
            out[-1] = (first, n + 1, ok and perp)
        else:
            out.append((pos, 1, perp))
    return [((first + first_end(hits, first, thick)) / 2, n, ok) for first, n, ok in out]


def first_end(hits: list, first: float, thick: float) -> float:
    """Vị trí mặt cuối của bức tường bắt đầu ở `first`."""
    return max(pos for pos, _ in hits if first <= pos <= first + thick)


def cut(axis: tuple, on_horizontal: bool, line: float) -> float:
    """Chỗ một trục cắt đường thẳng nằm ngang y = line (trả x) hoặc đường thẳng đứng x = line (trả y)."""
    (x0, y0), (x1, y1) = axis
    if on_horizontal:
        return x0 if y1 == y0 else x0 + (x1 - x0) * (line - y0) / (y1 - y0)
    return y0 if x1 == x0 else y0 + (y1 - y0) * (line - x0) / (x1 - x0)


def expect_dims(legs: list, axes: dict, shop: dict, ann: float = 1.0, faces: tuple = ((), ())) -> tuple:
    """Đếm lại chuỗi kích thước của một hệ theo quy định, viết riêng trong cổng: (số kích thước, tổng chiều dài, số tuyến, số đầu chuỗi khép vào trục).

    Quy định: đoạn ngang hoặc dọc cùng đường, chạm nhau thì gộp thành tuyến; mốc của chuỗi là nút của tuyến, trục cắt qua và hai trục gần nhất ở hai đầu;
    nút cách mốc trước dưới dim_min_mm thì bỏ, nút sát trục thì giữ trục; tuyến đủ dài có thêm một kích thước tới trục song song gần nhất.
    Hai tuyến song song cách nhau không quá dim_gap_mm trên giấy (nhân tỉ lệ đọc `ann`) có cùng mốc thì chỉ một chuỗi được ghi.
    Mặt tường (`faces` = (mặt đứng [(x, y0, y1)], mặt ngang [(y, x0, x1)])) cũng là mốc cố định: mỗi đầu chuỗi lấy mốc gần nhất giữa trục trong tầm
    grid_reach_mm và mặt tường vuông góc trong tầm wall_reach_mm; kích thước định vị lấy mốc song song gần nhất.
    """
    wall_reach = shop["wall_reach_mm"] if shop.get("wall_ties", True) and (faces[0] or faces[1]) else 0.0
    wtol = shop.get("wall_tol_mm", 50.0)
    through = lambda vertical, where: [pos for pos, a, b in (faces[0] if vertical else faces[1]) if a - wtol <= where <= b + wtol] if wall_reach else []
    tol, gap, least, reach, long_run = shop["run_tol_mm"], shop["run_gap_mm"], shop["dim_min_mm"], shop["grid_reach_mm"], shop["offset_min_run_mm"]
    lines = defaultdict(list)
    for a, b in legs:
        w, h = abs(a[0] - b[0]), abs(a[1] - b[1])
        if h <= tol < w:
            lines[("h", round((a[1] + b[1]) / 2 / tol))].append((min(a[0], b[0]), max(a[0], b[0]), (a[1] + b[1]) / 2))
        elif w <= tol < h:
            lines[("v", round((a[0] + b[0]) / 2 / tol))].append((min(a[1], b[1]), max(a[1], b[1]), (a[0] + b[0]) / 2))
    n, total, n_runs, tied, written, near, found = 0, 0.0, 0, 0, [], shop.get("dim_gap_mm", 6.0) * ann, []
    covered = lambda way, at, xs: any(w == way and abs(at2 - at) <= near and all(any(abs(a - b) <= gap for b in xs2) for a in xs) for w, at2, xs2 in written)
    for (way, _), spans in sorted(lines.items(), key=lambda kv: (kv[0][0] == "h", kv[0][1])):       # tuyến dọc trước, tuyến ngang sau, theo thứ tự đường
        merged = []
        for lo, hi, where in sorted(spans):
            if merged and lo <= merged[-1]["hi"] + gap:
                m = merged[-1]
                m["hi"], m["nodes"], m["at"] = max(m["hi"], hi), m["nodes"] | {lo, hi}, m["at"] + [where]
            else:
                merged.append({"lo": lo, "hi": hi, "nodes": {lo, hi}, "at": [where]})
        for m in merged:
            n_runs += 1
            if m["hi"] - m["lo"] < shop.get("chain_min_run_mm", 0.0):      # tuyến ngắn: không chuỗi, không định vị
                continue
            line = sum(m["at"]) / len(m["at"])
            across = sorted(cut(ax, way == "h", line) for ax in axes["v" if way == "h" else "h"])
            hits = through(way == "h", line)
            before = [x for x in across if x <= m["lo"] + least and m["lo"] - x <= reach] + [x for x in hits if x <= m["lo"] + least and m["lo"] - x <= wall_reach]
            after = [x for x in across if x >= m["hi"] - least and x - m["hi"] <= reach] + [x for x in hits if x >= m["hi"] - least and x - m["hi"] <= wall_reach]
            start, end = (max(before) if before else m["lo"]), (min(after) if after else m["hi"])
            mid_axes = {x for x in across if start - 1e-6 <= x <= end + 1e-6} if shop.get("chain_cross_axes", True) else set()     # trục cắt giữa tuyến chỉ là mốc khi profile bật
            on_grid = sorted(mid_axes | ({max(before)} if before else set()) | ({min(after)} if after else set()))
            marks = sorted([(x, 1) for x in on_grid] + [(x, 0) for x in m["nodes"] if start <= x <= end and all(abs(x - g) >= least for g in on_grid)])
            keep = []
            for x, grid in marks:
                if keep and not grid and x - keep[-1][0] < least:
                    continue
                if keep and grid and not keep[-1][1] and x - keep[-1][0] < least:
                    keep.pop()
                if keep and grid and keep[-1][1] and x - keep[-1][0] < least:
                    continue
                keep.append((x, grid))
            found.append((way, line, m["lo"], m["hi"]))
            xs = [x for x, _ in keep]
            if len(keep) >= 2 and not covered(way, line, xs):          # lượt một: chuỗi dọc tuyến; chuỗi sát bên đã có đủ các mốc này thì không ghi lại
                written.append((way, line, xs))
                spans_ = [b[0] - a[0] for a, b in zip(keep, keep[1:]) if b[0] - a[0] > 1e-6]
                n, total, tied = n + len(spans_), total + sum(spans_), tied + keep[0][1] + keep[-1][1]
    for way, line, lo, hi in found:                                    # lượt hai: kích thước định vị tới trục song song gần nhất, ghi ở đầu tuyến
        if hi - lo < long_run:
            continue
        side = [v for v in (cut(ax, way != "h", (lo + hi) / 2) for ax in axes["h" if way == "h" else "v"]) if abs(v - line) <= reach]
        side += [v for v in through(way != "h", lo) if abs(v - line) <= wall_reach]
        if not side:
            continue
        nearest = min(side, key=lambda v: abs(v - line))
        other = "v" if way == "h" else "h"
        if abs(nearest - line) >= least and not covered(other, lo, sorted((nearest, line))):
            written.append((other, lo, sorted((nearest, line))))
            n, total = n + 1, total + abs(nearest - line)
    return n, total, n_runs, tied


def expect_device_dims(centres: list, faces: tuple, shop: dict, ann: float = 1.0) -> tuple:
    """Đếm lại chuỗi kích thước định vị thiết bị theo quy định `device_dims`, viết riêng trong cổng: (số kích thước, tổng chiều dài).

    Quy định (đo trên ba bộ shop căn hộ mẫu, DI-23): thiết bị có toạ độ hàng lệch nhau không quá row_mm (quét theo thứ tự) là một hàng; chuỗi ngang qua tâm từng thiết bị
    của hàng, chuỗi dọc tương tự theo cột; mặt tường vuông góc cắt qua hàng (dung sai wall_tol_mm) nằm giữa hai thiết bị thì ngắt chuỗi; mỗi đầu khép vào mặt tường
    gần nhất trong tầm reach_mm; mốc sát nhau dưới min_mm gộp như chuỗi ống; chuỗi có cùng bộ mốc với chuỗi đã ghi (từng mốc lệch không quá same_mm) không ghi lại;
    chuỗi song song cách không quá dim_gap_mm trên giấy mà mọi mốc đã có ở chuỗi bên cạnh cũng không ghi lại. Thiết bị một mình không có tường trong tầm: không ghi.
    """
    cfg = shop.get("device_dims") or {}
    if not cfg.get("on") or not centres:
        return 0, 0.0
    least, reach, band, same, tol = cfg["min_mm"], cfg["reach_mm"], cfg["row_mm"], cfg.get("same_mm", 30.0), shop.get("wall_tol_mm", 50.0)
    near = shop.get("dim_gap_mm", 6.0) * ann
    written, n, total = [], 0, 0.0
    covered = lambda way, at, xs: any(w == way and abs(at2 - at) <= near and all(any(abs(a - b) <= same for b in xs2) for a in xs) for w, at2, xs2 in written)
    twin = lambda way, xs: any(w == way and len(xs2) == len(xs) and all(abs(a - b) <= same for a, b in zip(xs, xs2)) for w, _, xs2 in written)
    for way in ("h", "v"):
        k = 1 if way == "h" else 0
        rows, cur = [], []
        for p in sorted(centres, key=lambda p: (p[k], p[1 - k])):
            if cur and p[k] - cur[-1][k] > band:
                rows.append(cur)
                cur = []
            cur.append(p)
        if cur:
            rows.append(cur)
        for row in rows:
            line = sorted(p[k] for p in row)[len(row) // 2]
            xs_all = sorted({p[1 - k] for p in row})
            walls = sorted(pos for pos, a, b in (faces[0] if way == "h" else faces[1]) if a - tol <= line <= b + tol)
            groups, grp = [], [xs_all[0]]
            for x in xs_all[1:]:
                if any(grp[-1] < w < x for w in walls):
                    groups.append(grp)
                    grp = []
                grp.append(x)
            groups.append(grp)
            for grp in groups:
                before = [w for w in walls if w <= grp[0] + least and grp[0] - w <= reach]
                after = [w for w in walls if w >= grp[-1] - least and w - grp[-1] <= reach]
                ends = [v for v in (max(before) if before else None, min(after) if after else None) if v is not None]
                marks = sorted([(w, 1) for w in ends] + [(x, 0) for x in grp if all(abs(x - w) >= least for w in ends)])
                keep = []
                for x, fixed in marks:
                    if keep and not fixed and x - keep[-1][0] < least:
                        continue
                    if keep and fixed and not keep[-1][1] and x - keep[-1][0] < least:
                        keep.pop()
                    if keep and fixed and keep[-1][1] and x - keep[-1][0] < least:
                        continue
                    keep.append((x, fixed))
                xs = [x for x, _ in keep]
                if len(keep) >= 2 and not twin(way, xs) and not covered(way, line, xs):
                    written.append((way, line, xs))
                    spans = [b - a for a, b in zip(xs, xs[1:]) if b - a > 1e-6]
                    n, total = n + len(spans), total + sum(spans)
    return n, total


def wall_groups(devices: list, faces: tuple, shop: dict) -> list:
    """Thiết bị gắn tường gán vào BỨC TƯỜNG, viết riêng trong cổng theo quy định `wall_sheet`: mặt tường (đứng hoặc ngang) gần nhất đi qua toạ độ thiết bị (dung sai
    wall_tol_mm) và cách không quá snap_mm; bức tường là đoạn của mặt đó giữa hai mặt vuông góc cắt qua ở hai bên thiết bị (không có thì đầu mút), về một phía phòng.
    devices: [((x, y), loại, cỡ)]. Trả [{"hor", "face", "lo", "hi", "side", "devs": [(dọc tường, vuông góc, loại)]}] theo thứ tự ổn định."""
    cfg = shop.get("wall_sheet") or {}
    snap, tol = cfg.get("snap_mm", 1500.0), shop.get("wall_tol_mm", 50.0)
    ver, hor = faces
    groups = {}
    for (cx, cy), kind, _size in devices:
        cand = [(abs(cx - x), 0, x, a, b) for x, a, b in ver if a - tol <= cy <= b + tol] + [(abs(cy - y), 1, y, a, b) for y, a, b in hor if a - tol <= cx <= b + tol]
        if not cand or min(cand)[0] > snap:
            continue
        _, is_hor, face, a, b = min(cand)
        along, across = (cx, cy) if is_hor else (cy, cx)
        cross = [x for x, lo_, hi_ in (ver if is_hor else hor) if lo_ - tol <= face <= hi_ + tol and a - tol <= x <= b + tol]
        lo, hi = max([x for x in cross if x < along - 1.0], default=a), min([x for x in cross if x > along + 1.0], default=b)
        side = 1 if across >= face else -1
        groups.setdefault((not is_hor, round(face), round(lo), round(hi), side), {"hor": bool(is_hor), "face": face, "lo": lo, "hi": hi, "side": side, "devs": []})["devs"].append((along, across, kind))
    return [groups[k] for k in sorted(groups)]


def expect_wall(walls: list, faces: tuple, shop: dict, ann: float = 1.0) -> dict:
    """Đếm lại tờ thiết bị trên tường và các hình mặt cắt theo quy định, viết riêng trong cổng: chuỗi dọc từng bức tường (mốc là tâm thiết bị và hai mặt vuông góc gần nhất
    trong tầm reach_mm; mốc sát nhau dưới min_mm gộp; chuỗi song song ở gần cùng mốc không ghi lại), cụm (thiết bị kế tiếp dọc tường cách không quá cluster_mm), nhãn cao độ
    (mỗi cụm một nhãn cho mỗi cao độ có mặt trong `heights`), khung phóng to (cụm có cao độ), mặt cắt (tường có từ min_devices thiết bị, ít nhất một có cao độ).
    Trả {dims, dim_mm, points (điểm đo tâm thiết bị), labels Counter, frames, clusters, centres, sections [{key, n, heights, xs}]}."""
    cfg, scfg, heights = shop.get("wall_sheet") or {}, shop.get("wall_sections") or {}, shop.get("heights") or {}
    least, reach, same, tol = cfg.get("min_mm", 100.0), cfg.get("reach_mm", 3000.0), cfg.get("same_mm", 30.0), shop.get("wall_tol_mm", 50.0)
    near, span = shop.get("dim_gap_mm", 6.0) * ann, cfg.get("cluster_mm", 600.0)
    has_h = lambda kind: isinstance(heights.get(kind), (int, float)) and not isinstance(heights.get(kind), bool)
    written, out = [], {"dims": 0, "dim_mm": 0.0, "points": [], "labels": Counter(), "frames": 0, "clusters": 0, "centres": [], "sections": []}
    covered = lambda way, at, xs: any(w == way and abs(at2 - at) <= near and all(any(abs(a - b) <= same for b in xs2) for a in xs) for w, at2, xs2 in written)
    for w in walls:
        devs = sorted(w["devs"])
        line = sorted(d[1] for d in devs)[len(devs) // 2]
        nodes = sorted({d[0] for d in devs})
        perp = [pos for pos, a, b in (faces[0] if w["hor"] else faces[1]) if a - tol <= line <= b + tol]
        before = [x for x in perp if x <= nodes[0] + least and nodes[0] - x <= reach]
        after = [x for x in perp if x >= nodes[-1] - least and x - nodes[-1] <= reach]
        ends = [v for v in (max(before) if before else None, min(after) if after else None) if v is not None]
        marks = sorted([(v, 1) for v in ends] + [(x, 0) for x in nodes if all(abs(x - v) >= least for v in ends)])
        keep = []
        for x, fixed in marks:
            if keep and not fixed and x - keep[-1][0] < least:
                continue
            if keep and fixed and not keep[-1][1] and x - keep[-1][0] < least:
                keep.pop()
            if keep and fixed and keep[-1][1] and x - keep[-1][0] < least:
                continue
            keep.append((x, fixed))
        xs, way = [x for x, _ in keep], "h" if w["hor"] else "v"
        if len(xs) >= 2 and not covered(way, line, xs):
            written.append((way, line, xs))
            out["dims"] += len(xs) - 1
            out["dim_mm"] += xs[-1] - xs[0]
        out["points"] += [((x, line) if w["hor"] else (line, x)) for x in nodes]
        groups, cur = [], []
        for d in devs:
            if cur and d[0] - cur[-1][0] > span:
                groups.append(cur)
                cur = []
            cur.append(d)
        groups.append(cur)
        for g in groups:
            along, across = sum(d[0] for d in g) / len(g), sum(d[1] for d in g) / len(g)
            out["centres"].append((along, across) if w["hor"] else (across, along))
            out["clusters"] += 1
            hs = {float(heights[d[2]]) for d in g if has_h(d[2])}
            if hs:
                out["frames"] += 1
                for h in hs:
                    out["labels"][h] += 1
        drawn = [d for d in devs if has_h(d[2])]
        if len(devs) >= int(scfg.get("min_devices", 2)) and drawn:
            out["sections"].append({"key": [w["hor"], round(w["face"], 1), round(w["lo"], 1), round(w["hi"], 1), w["side"]], "n": len(drawn),
                                    "heights": sorted({float(heights[d[2]]) for d in drawn}), "xs": sorted({round(d[0] - w["lo"], 1) for d in drawn})})
    return out


def height_pattern(cfg: dict) -> str:
    """Mẫu regex (chữ hoa) của nhãn cao độ `wall_sheet.height_label`, nhóm 1 là con số."""
    return re.escape(str(cfg.get("height_label", "FFL + {mm}")).upper()).replace(re.escape("{MM}"), r"(\d+(?:\.\d+)?)")


def check(job: Path, row: dict, head: dict, items: dict, std: dict, cfg: dict, path: Path | None = None, source: tuple | None = None, info: dict | None = None, faces: tuple = ((), ()), doc=None) -> dict:
    """Các mục đỏ của một tờ thiết kế: {mục: [lý do]}. `path` thay tệp .dxf (dùng cho lỗi cấy). `source` = (số nét nền, số trục) đọc lại từ PDF. `info` nhận số đối tượng trong Model.
    `faces` = (mặt đứng, mặt ngang) của tường, cột đọc lại từ PDF, theo mm. `doc`: tài liệu đã mở (lỗi cấy trong bộ nhớ), không đọc lại tệp."""
    import ezdxf
    bad, fail = {}, lambda gate, why: bad.setdefault(gate, []).append(why)
    cad, shop = cfg["cad"], cfg["shop"]
    path = path or job / "dien" / row["dxf"]
    doc = doc or ezdxf.readfile(path)
    _BLOCK_CENTRE.clear()
    back, exp, paper = cs.read_back(path, doc), expected(job, row, items, cfg, faces), row["paper"]
    if info is not None:
        info["n_model"] = len(doc.modelspace())
    w, h = std["paper"][paper][:2]
    lay = {g["id"]: {r: shop["layers"][r].format(id=g["id"]) for r in roles(shop)} for g in shop["groups"]}
    have = {l.dxf.name for l in doc.layers}
    layouts = {l["name"]: l for l in back["layouts"]}
    split = shop.get("route_sheets", "merged") == "split" and "wiring" in shop["layers"]
    ann = row["detail_scale"] or row["scale"]
    framed = row.get("model_layout") == "frames"                       # DI-32: mỗi tờ một bản chép trong Model
    csz = shop.get("conduit_sizes") or {}
    pattern = (csz.get("pattern") or None) if csz.get("on", True) else None   # DI-33: kiểu nét cỡ ống theo mm thật
    frame_layer = (shop.get("frames") or {}).get("layer") or "LP-KHUNG-BAN"

    # C1 bộ tờ và trang in
    kinds, want_kinds = [r["kind"] for r in row["layouts"]], ["cover", "list", "legend", "circuits", "devices"]
    if kinds[:5] != want_kinds:
        fail("C1", f"năm tờ đầu là {kinds[:5]}, phải là {want_kinds}")
    for gid in exp["groups"]:
        got = [r["kind"] for r in row["layouts"] if r["group"] == gid]
        want = ["line", "conduit", *["part"] * row["n_parts"]] + (["wiring", *["wiring_part"] * row["n_parts"]] if split else [])
        if got != want:
            fail("C1", f"hệ {gid}: bộ tờ {got}, quy định route_sheets {'split' if split else 'merged'} với {row['n_parts']} phần cho {want}")
    if [r["layout"] for r in row["layouts"]] != [l["name"] for l in back["layouts"]]:
        fail("C1", f"layout trong tệp {[l['name'] for l in back['layouts']]} khác bảng kê {[r['layout'] for r in row['layouts']]}")
    wsh, wsec = shop.get("wall_sheet") or {}, shop.get("wall_sections") or {}                     # DI-35/24: tờ thiết bị trên tường và tờ mặt cắt, đếm lại từ thiết bị gắn tường và mặt tường
    wl, sl = (wsh.get("layers") or {}) if wsh.get("on") else {}, wsec.get("layers") or {}
    walls = wall_groups(exp["wall_devices"], faces, shop) if wl else []
    wall_rows, sec_rows = [r for r in row["layouts"] if r["kind"] == "wall"], [r for r in row["layouts"] if r["kind"] == "section"]
    if bool(walls) != bool(wall_rows) or (wall_rows and (len(wall_rows) != 1 or len(row["layouts"]) < 6 or row["layouts"][5]["kind"] != "wall")):
        fail("C1", f"tờ thiết bị trên tường: đếm lại {len(walls)} bức tường có thiết bị gắn tường bám mặt tường, bộ tờ có {len(wall_rows)} tờ loại này (phải đúng một, ngay sau tờ thiết bị)")
    ws = expect_wall(walls, faces, shop, ann) if walls else None
    storey = wsec.get("storey_mm")
    want_secs = ws["sections"] if ws and wsec.get("on", True) and isinstance(storey, (int, float)) and not isinstance(storey, bool) and storey > 0 else []
    per = max(1, int(wsec.get("per_sheet", 2)))
    info_s = row.get("wall_sections") or {}
    if len(sec_rows) != math.ceil(len(want_secs) / per) or info_s.get("n") != len(want_secs):
        fail("C1", f"tờ mặt cắt tường: đếm lại {len(want_secs)} bức tường đủ thiết bị có cao độ, bộ tờ có {len(sec_rows)} tờ ({per} hình một tờ), bảng kê ghi {info_s.get('n')} hình")
    if sec_rows and [r["kind"] for r in row["layouts"][-len(sec_rows):]] != ["section"] * len(sec_rows):
        fail("C1", "tờ mặt cắt tường phải nằm cuối bộ")
    page = {"paper_mm": [float(w), float(h)], "device": std["plot"]["device"], "style_sheet": std["plot"]["style_sheet"], "plot_scale": [1.0, 1.0],
            "media": f"{std['plot']['media'].format(paper=paper)}_({w:.2f}_x_{h:.2f}_MM)"}
    for l in back["layouts"]:
        for key, v in page.items():
            if l[key] != v:
                fail("C1", f"tờ {l['name']}: {key} = {l[key]!r}, quy định {v!r}")

    # C2 khung nhìn và lớp ẩn; C3 phần vẽ lọt khung
    box = cs.view_box(paper, std)
    size = [round(box[2] - box[0], 1), round(box[3] - box[1], 1)]
    device_layers = set(cad["kind"].values()) | {cad["extra"]["unnamed"]}
    every = lambda role: {lay[g][role] for g in lay if role in lay[g]} & have
    dev_cfg = shop.get("device_dims") or {}
    dev_layer = dev_cfg.get("layer") if dev_cfg.get("on") and dev_cfg.get("layer") in have else None      # lớp kích thước định vị thiết bị: chỉ tờ thiết bị thấy

    def wanted(r: dict) -> tuple:
        """(lớp tờ này PHẢI ẩn, lớp tờ này PHẢI hiện) theo loại tờ và hệ của nó."""
        gid, must, free = r["group"], set(), set()
        mine = lay.get(gid) or {}
        jbox, wiring = {mine["jbox"]} if "jbox" in mine else set(), {mine["wiring"]} if "wiring" in mine else set()
        if r["kind"] == "devices":
            must = every("wire") | every("conduit") | every("dim") | every("note") | every("num") | every("jbox") | every("wiring")
            free = {dev_layer} if dev_layer else set()
        elif r["kind"] == "line":
            must = every("conduit") | every("dim") | every("jbox") | every("wiring") | (every("wire") - {mine["wire"]}) | ({dev_layer} if dev_layer else set())
            free = {mine["wire"], mine["num"]}
        elif r["kind"] in ("conduit", "part"):                        # tờ ống: ẩn dây thiết kế, tuyến dây kéo; split ẩn cả nhãn dây (nhãn thuộc tờ kéo dây)
            must = every("wire") | every("wiring") | (every("conduit") - {mine["conduit"]}) | (every("jbox") - jbox) | ({dev_layer} if dev_layer else set())
            free = {mine["conduit"]} | jbox
            if split:
                must |= {mine["note"]} & have
            if r["kind"] == "part" or not row["n_parts"]:
                free |= {mine["dim"]} | ({mine["note"]} if not split else set())
        elif r["kind"] in ("wiring", "wiring_part"):                  # tờ kéo dây: ẩn dây thiết kế, tuyến ống, kích thước; hiện tuyến dây kéo, hộp đấu nối, nhãn có mũi dẫn
            must = every("wire") | every("conduit") | every("dim") | (every("wiring") - wiring) | (every("jbox") - jbox) | ({dev_layer} if dev_layer else set())
            free = wiring | jbox
            if r["kind"] == "wiring_part" or not row["n_parts"]:
                free |= {mine["note"]}
        elif r["kind"] in ("wall", "section"):                          # DI-35/24: tờ thiết bị trên tường chỉ hiện lớp của nó (ẩn mọi hệ, kích thước thiết bị trần, mặt cắt); tờ mặt cắt ngược lại
            own, other = (set(wl.values()), set(sl.values())) if r["kind"] == "wall" else (set(sl.values()), set(wl.values()))
            must = every("wire") | every("conduit") | every("dim") | every("note") | every("num") | every("jbox") | every("wiring") | ({dev_layer} if dev_layer else set()) | (other & have)
            free = own & have
        if r["kind"] not in ("wall", "section"):
            must |= (set(wl.values()) | set(sl.values())) & have         # chú thích tường và mặt cắt chỉ ở tờ của chúng
        return must, free

    # Frames: gán từng đối tượng Model về ô của một bản; mỗi lớp lấy bản đầu tiên có nó làm bản gốc, dời về toạ độ gốc thành Model ảo để kiểm như một Model;
    # các bản khác có lớp đó phải trùng từng đối tượng; bản không được chứa lớp tờ đó phải ẩn và phải có đủ lớp tờ đó hiện
    offset, msp, frame_items, sec_layers = {}, [], {}, set(sl.values())
    if framed:
        slots = [(r, r["slot"]) for r in row["layouts"] if r.get("slot") and r.get("offset")]
        offset = {r["layout"]: tuple(r["offset"]) for r, _ in slots}
        per, stray = {r["layout"]: [] for r, _ in slots}, 0
        for e in doc.modelspace():
            x, y = ref_point(e)
            name = next((r["layout"] for r, (x0, y0, x1, y1) in slots if x0 - 1 <= x <= x1 + 1 and y0 - 1 <= y <= y1 + 1), None)
            if name is None:
                stray += 1
            else:
                per[name].append(e)
        if not slots:
            fail("C2", "bảng kê ghi model_layout frames mà không tờ nào có ô của bản (slot, offset)")
        if stray:
            fail("C5", f"{stray} đối tượng Model nằm ngoài ô của mọi bản")
        prints = {name: Counter(fingerprint(e, offset[name]) for e in ents if e.dxf.layer != frame_layer) for name, ents in per.items()}
        layers_in = {name: {k[1] for k in c} for name, c in prints.items()}
        frame_items = {name: [e for e in ents if e.dxf.layer == frame_layer] for name, ents in per.items()}
        canon = {}
        for r, _ in slots:
            for la in sorted(layers_in[r["layout"]]):
                canon.setdefault(la, r["layout"])
        for r, _ in slots:
            name = r["layout"]
            must, free = wanted(r)
            wrong = sorted(layers_in[name] & must)
            if wrong:
                fail("C2", f"bản của tờ {name} ({r['kind']} {r['group']}) chứa lớp của tờ khác {wrong[:3]}")
            lack = sorted((free & set(canon)) - layers_in[name])
            if lack:
                fail("C2", f"bản của tờ {name} ({r['kind']} {r['group']}) thiếu lớp của chính nó {lack[:3]}")
            for la in sorted(layers_in[name]):
                if canon[la] == name or la in sec_layers:              # lớp mặt cắt: mỗi tờ mặt cắt vẽ những bức tường khác nhau, không phải bản chép của nhau
                    continue
                a = Counter({k: n for k, n in prints[name].items() if k[1] == la})
                b = Counter({k: n for k, n in prints[canon[la]].items() if k[1] == la})
                diff = unmatched(a, b) if a != b else 0
                if diff:
                    fail("C5", f"bản của tờ {name} khác bản gốc (tờ {canon[la]}) ở lớp {la}: {diff} đối tượng lệch ({sum(a.values())} so với {sum(b.values())})")
        for la, name in canon.items():                                 # Model ảo: đối tượng của bản gốc từng lớp, dời về toạ độ gốc; lớp mặt cắt lấy từ MỌI ô và GIỮ NGUYÊN CHỖ
            for src in ([r["layout"] for r, _ in slots if la in layers_in[r["layout"]]] if la in sec_layers else [name]):   # (mỗi tờ mặt cắt vẽ bức tường khác, dời về gốc thì chồng lên nhau)
                dx, dy = offset[src] if la not in sec_layers else (0.0, 0.0)
                for e in per[src]:
                    if e.dxf.layer == la:
                        if dx or dy:
                            e.translate(-dx, -dy, 0)
                        msp.append(e)
    else:
        msp = [e for e in doc.modelspace()]
    pts = [p for e in msp if e.dxftype() == "LWPOLYLINE" and e.dxf.layer in device_layers for p in e.get_points("xy")]
    pts += [tuple(e.dxf.insert)[:2] for e in msp if e.dxftype() == "INSERT" and e.dxf.layer in device_layers]
    windows = {}
    for r in row["layouts"]:
        l = layouts.get(r["layout"])
        if not l:
            continue
        if r["scale"] is None:
            if l["viewports"]:
                fail("C2", f"tờ {r['layout']} ({r['kind']}) không được có khung nhìn")
            continue
        if not l["viewports"]:
            fail("C2", f"tờ {r['layout']} không có khung nhìn")
            continue
        v = max(l["viewports"], key=lambda x: x["size_mm"][0] * x["size_mm"][1])
        if abs(v["scale"] - r["scale"]) > 1e-6 * r["scale"]:
            fail("C2", f"tờ {r['layout']}: tỉ lệ khung nhìn 1:{v['scale']:g}, phải 1:{r['scale']:g}")
        if not v["locked"] or v["layer"] != std["layers"]["viewport"] or v["size_mm"] != size:
            fail("C2", f"tờ {r['layout']}: khung nhìn {v['size_mm']} trên lớp {v['layer']}, khoá = {v['locked']}; quy định {size} trên {std['layers']['viewport']}, khoá")
        frozen, gid = set(v["frozen"]), r["group"]
        must, free = wanted(r)
        if must - frozen:
            fail("C2", f"tờ {r['layout']} ({r['kind']} {gid}) chưa ẩn lớp {sorted(must - frozen)[:3]}")
        if free & have & frozen:
            fail("C2", f"tờ {r['layout']} ({r['kind']} {gid}) ẩn nhầm lớp của chính nó {sorted(free & frozen)[:3]}")
        if r["kind"] in ("part", "wiring_part") and len(l["viewports"]) != 2:
            fail("C2", f"tờ chia phần {r['layout']} có {len(l['viewports'])} khung nhìn, phải có thêm mặt bằng vị trí")
        half = (v["size_mm"][0] * v["scale"] / 2, v["size_mm"][1] * v["scale"] / 2)
        centre = list(v["view_center"])
        if framed:                                                     # tờ nhìn đúng bản của mình: khung nhìn nằm trọn trong ô; ô có khung chữ nhật đúng chỗ và tên tờ phía trên khung
            fr, slot, off = r.get("frame"), r.get("slot"), r.get("offset")
            if not (fr and slot and off):
                fail("C2", f"tờ {r['layout']}: bảng kê thiếu khung, ô hay độ dời của bản")
            else:
                centre = [centre[0] - off[0], centre[1] - off[1]]
                if centre[0] + off[0] - half[0] < slot[0] - 1 or centre[0] + off[0] + half[0] > slot[2] + 1 or centre[1] + off[1] - half[1] < slot[1] - 1 or centre[1] + off[1] + half[1] > slot[3] + 1:
                    fail("C2", f"tờ {r['layout']}: khung nhìn tâm ({v['view_center'][0]:.0f}; {v['view_center'][1]:.0f}) không nằm trọn trong ô của bản mình {[round(x) for x in slot]}: nhìn sang bản khác")
                rects = [e for e in frame_items.get(r["layout"], []) if e.dxftype() == "LWPOLYLINE" and e.closed and len(e) == 4]
                corner = lambda e: [min(p[0] for p in e.get_points("xy")), min(p[1] for p in e.get_points("xy")), max(p[0] for p in e.get_points("xy")), max(p[1] for p in e.get_points("xy"))]
                if not any(all(abs(a - b) <= 1.0 for a, b in zip(corner(e), fr)) for e in rects):
                    fail("C2", f"tờ {r['layout']}: bản không có khung chữ nhật {[round(x) for x in fr]} trên lớp {frame_layer}")
                names = [e for e in frame_items.get(r["layout"], []) if e.dxftype() == "TEXT" and e.dxf.insert.y > fr[3] - 1 and e.dxf.text.startswith(r["layout"])]
                if not names:
                    fail("C2", f"tờ {r['layout']}: không có tên tờ (chữ bắt đầu bằng {r['layout']!r}) phía trên khung của bản")
        windows[r["layout"]] = (r, centre, half)
        if r["kind"] == "devices" and row["fits"] and pts:
            over = max(max(abs(p[0] - centre[0]) - half[0], abs(p[1] - centre[1]) - half[1]) for p in pts)
            if over > 1.0:
                fail("C3", f"tờ {r['layout']}: phần vẽ vượt khung nhìn {over / v['scale']:.1f} mm trên giấy")
    for gid in exp["groups"] if row["n_parts"] else []:
        mine = [(c, hf) for r, c, hf in windows.values() if r["kind"] == "part" and r["group"] == gid]
        lost = sum(1 for p in pts if not any(abs(p[0] - c[0]) <= hf[0] + 1 and abs(p[1] - c[1]) <= hf[1] + 1 for c, hf in mine))
        if lost:
            fail("C3", f"hệ {gid}: {lost} điểm thiết bị không nằm trong tờ chia phần nào")

    # C4 khung tên từng tờ
    for r in row["layouts"]:
        if r["layout"] not in layouts:
            continue
        f = layouts[r["layout"]]["fields"]
        for tag, value in (("SO_HIEU", r["no"].upper()), ("KHO_GIAY", paper), *((("TY_LE", f"1:{r['scale']:g}"),) if r["scale"] else ())):
            if f.get(tag) != value:
                fail("C4", f"tờ {r['layout']}: ô {tag} = {f.get(tag)!r}, phải là {value!r}")
        title = " ".join(v for k2, v in sorted(f.items()) if k2.startswith("TEN_BAN_VE_") and v)
        if title.split() != r["title"].upper().split():
            fail("C4", f"tờ {r['layout']}: tên bản vẽ trong khung tên {title!r} khác {r['title'].upper()!r}")
        over = cs.title_block_overflow(doc, r["layout"])
        if over:
            fail("C4", f"tờ {r['layout']}: {len(over)} dòng chữ tràn ô khung tên, ví dụ {over[0]['text']!r} tràn {over[0]['over_mm']} mm")
    dev = next((r for r in row["layouts"] if r["kind"] == "devices"), None)
    if dev and (head["no"].upper() not in dev["no"].upper() or head["title"].split(" / ")[0].strip().upper() not in dev["title"].upper()):
        fail("C4", f"tờ thiết bị ghi {dev['no']!r}, {dev['title']!r}; bản thiết kế là {head['no']!r}, {head['title']!r}")

    # C5 Model so với dữ liệu bốc (frames: trên Model ảo ghép từ bản gốc của từng lớp)
    is_dot = lambda e: e.dxftype() == "LWPOLYLINE" and e.closed and len(e) == 2
    by = Counter((e.dxf.layer, "dot" if is_dot(e) else e.dxftype()) for e in msp)
    got_dev = Counter({la: by[(la, "LWPOLYLINE")] for la in device_layers if by[(la, "LWPOLYLINE")]})
    if got_dev != exp["devices"]:
        diff = {la: (got_dev.get(la, 0), exp["devices"].get(la, 0)) for la in set(got_dev) | set(exp["devices"]) if got_dev.get(la, 0) != exp["devices"].get(la, 0)}
        fail("C5", f"thiết bị theo lớp (tệp, dữ liệu bốc): {diff}")
    # ký hiệu là khối chèn của thư viện: đúng khối, đúng lớp, tâm hình trùng tâm thiết bị của bản thiết kế
    placed, outlines = [], {}
    for e in msp:
        if e.dxftype() == "INSERT" and e.dxf.layer in device_layers:
            name = e.dxf.name
            if name not in outlines:
                outlines[name] = [p for q in cs.block_outline(doc.blocks.get(name)) for p in q]
            c, s_, k = math.cos(math.radians(e.dxf.get("rotation", 0))), math.sin(math.radians(e.dxf.get("rotation", 0))), e.dxf.get("xscale", 1)
            xy = [(e.dxf.insert[0] + k * (x * c - y * s_), e.dxf.insert[1] + k * (x * s_ + y * c)) for x, y in outlines[name]] or [tuple(e.dxf.insert)[:2]]
            xs, ys = [p[0] for p in xy], [p[1] for p in xy]
            placed.append((e.dxf.layer, name, ((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2)))
    if len(placed) != len(exp["symbols"]):
        fail("C5", f"khối ký hiệu: tệp có {len(placed)} khối chèn trên lớp thiết bị, quy định và dữ liệu bốc cho {len(exp['symbols'])}")
    free = list(placed)
    astray = 0
    for la, name, centre, size in exp["symbols"]:
        hit = next((p for p in free if p[0] == la and p[1] == name and math.dist(p[2], centre) <= max(2.0, .1 * size)), None)
        if hit:
            free.remove(hit)
        else:
            astray += 1
    if astray:
        fail("C5", f"khối ký hiệu: {astray} thiết bị không có khối đúng tên, đúng lớp nằm trùng tâm hình thiết kế")
    if info is not None:
        info["symbols"] = len(placed)
    count = lambda names, kind: sum(by[(la, kind)] for la in names)
    wire_layers, conduit_layers = [lay[g]["wire"] for g in lay] + [cad["extra"]["wire"]], [lay[g]["conduit"] for g in lay] + [cad["route"], cad["extra"]["new"]]
    jbox_layers = [lay[g]["jbox"] for g in lay if "jbox" in lay[g]]
    n_jbox = count(jbox_layers, "INSERT")
    for name, got, want in (("dây", count(wire_layers, "LWPOLYLINE"), exp["wires"]), ("tuyến ống (số dải cùng cỡ)", count(conduit_layers, "LWPOLYLINE"), exp["routes"]),
                            ("chấm hộp nối", count(conduit_layers, "dot"), exp["dots"]), ("khối hộp đấu nối", n_jbox, exp["junctions"]), ("khối hộp đấu nối ghi ở bảng kê", row.get("junctions", 0), exp["junctions"]),
                            ("số mạch cạnh thiết bị", count([lay[g]["num"] for g in lay], "TEXT"), exp["numbers"])):
        if got != want:
            fail("C5", f"{name}: tệp có {got}, dữ liệu bốc cho {want}")
    # từng nút: khối đúng tên theo số nhánh, nằm trên nút, xoay cho nhánh của khối trùng hướng tuyến; nút không có khối thì có chấm
    jtol = (shop.get("junction") or {}).get("tol_mm", 20.0)
    inserts = [(e.dxf.layer, e.dxf.name, tuple(e.dxf.insert)[:2], e.dxf.get("rotation", 0.0)) for e in msp if e.dxftype() == "INSERT" and e.dxf.layer in jbox_layers]
    dot_at = []
    for e in msp:
        if is_dot(e) and e.dxf.layer in conduit_layers:
            (x1, y1), (x2, y2) = [tuple(p)[:2] for p in e.get_points("xy")]
            dot_at.append((e.dxf.layer, ((x1 + x2) / 2, (y1 + y2) / 2)))
    arms_cache, bad_nodes = {}, []
    for p, gid, dirs, names in exp["nodes"]:
        if names:
            hit = next((i for i in inserts if i[0] == lay[gid]["jbox"] and math.dist(i[2], p) <= jtol), None)
            if not hit or hit[1] not in names:
                bad_nodes.append(f"nút {tuple(round(v) for v in p)} {len(dirs)} nhánh cần khối {names}, có {hit[1] if hit else 'không'}")
                continue
            if hit[1] not in arms_cache:
                arms_cache[hit[1]] = arms_of(cs.visible_outline(doc.blocks.get(hit[1])))
            arms = arms_cache[hit[1]]
            if len(arms) == len(dirs) and frozenset((a + round(hit[3])) % 360 for a in arms) != dirs and any(frozenset((a + r) % 360 for a in arms) == dirs for r in (0, 90, 180, 270)):
                bad_nodes.append(f"nút {tuple(round(v) for v in p)}: khối {hit[1]} xoay {hit[3]:g}° có nhánh {sorted((a + round(hit[3])) % 360 for a in arms)}, tuyến đi {sorted(dirs)}")
        elif not any(la == lay[gid]["conduit"] and math.dist(c, p) <= jtol for la, c in dot_at):
            bad_nodes.append(f"nút {tuple(round(v) for v in p)} {len(dirs)} nhánh không có khối trong thư viện mà cũng không có chấm")
    if bad_nodes:
        fail("C5", f"hộp đấu nối: {len(bad_nodes)} nút sai, ví dụ {bad_nodes[0]}")
    # tuyến ống bề rộng 0 mang kiểu nét đúng cỡ của đoạn; tuyến dây kéo (split) bề rộng 0, có góc thì bo cung; mũi dẫn chạm tuyến
    if exp["typed"]:
        want_lt = cs.linetype_scale(doc, ann, pattern)
        wrong_lt = []
        for gid in lay:
            for e in msp:
                if e.dxftype() != "LWPOLYLINE" or e.dxf.layer != lay[gid]["conduit"] or is_dot(e):
                    continue
                pts = [tuple(p) for p in e.get_points("xy")]
                sizes = {exp["sizes"].get((gid, tuple(sorted(((round(a[0] / 10), round(a[1] / 10)), (round(b[0] / 10), round(b[1] / 10)))))), size_of(0, shop.get("conduit_sizes") or {})) for a, b in zip(pts, pts[1:]) if a != b}
                if e.dxf.get("const_width", 0) != 0 or len(sizes) != 1 or e.dxf.get("linetype", "BYLAYER") not in sizes or abs(e.dxf.get("ltscale", 1.0) - want_lt) > 1e-6 or not e.dxf.get("flags", 0) & 128:
                    wrong_lt.append(f"bề rộng {e.dxf.get('const_width', 0):g}, kiểu nét {e.dxf.get('linetype', 'BYLAYER')!r}, ltscale {e.dxf.get('ltscale', 1.0):g}, plinegen {bool(e.dxf.get('flags', 0) & 128)};"
                                    f" đoạn cần {sorted(sizes)} ltscale {want_lt:g} plinegen")
        if wrong_lt:
            fail("C5", f"tuyến ống: {len(wrong_lt)} đa tuyến không mang kiểu nét cỡ ống đúng, ví dụ {wrong_lt[0]}")
        if pattern:                                                    # DI-33: định nghĩa kiểu nét đọc lại từ tệp phải ra đúng mm thật của mẫu, và tài liệu phải đặt PSLTSCALE 0
            if int(doc.header.get("$PSLTSCALE", 1)) != 0:
                fail("C5", f"kiểu nét cỡ ống theo mm thật mà $PSLTSCALE = {doc.header.get('$PSLTSCALE')}: khung nhìn sẽ nhân lại nét theo tỉ lệ")
            flagged = [l.name for l in doc.layouts if l.name != "Model" and int(l.dxf.get("layout_flags", 1)) & 1]      # AutoCAD đọc PSLTSCALE theo từng layout (bit 1 mã 70 của LAYOUT)
            if flagged:
                fail("C5", f"kiểu nét cỡ ống theo mm thật mà {len(flagged)} layout còn bật PSLTSCALE riêng (AutoCAD mở tab đó thấy tuyến ống nét liền, không chữ D20): {flagged[:4]}")
            g = float(doc.header.get("$LTSCALE", 1.0))
            want = (float(pattern.get("dash_mm", 300)), float(pattern.get("text_mm", 50)), float(pattern.get("step_mm") or 0))
            for size in sorted(set(exp["sizes"].values()) | {size_of(0, csz)}):
                if size not in doc.linetypes:
                    fail("C5", f"thiếu kiểu nét {size} trong tệp")
                    continue
                tags = [(t.code, t.value) for t in doc.linetypes.get(size).pattern_tags.tags]
                total = next((v for c, v in tags if c == 40), 0.0) * g
                dashes = [v for c, v in tags if c == 49]
                s_text = next((v for c, v in tags if c == 46), None)
                style = doc.entitydb.get(next((v for c, v in tags if c == 340), None))
                fixed = float(style.dxf.height or 0) if style is not None else 0.0
                text_h = ((s_text * fixed if fixed else s_text) if s_text is not None else 0.0) * g
                dash = (dashes[0] if dashes else 0.0) * g
                if abs(dash - want[0]) > .5 or abs(text_h - want[1]) > .5 or (want[2] and abs(total - want[2]) > .5):
                    fail("C5", f"kiểu nét {size}: gạch {dash:g}, chữ cao {text_h:g}, bước {total:g} mm thật; mẫu gạch {want[0]:g}, chữ {want[1]:g}, bước {want[2] or 'tự tính':}")
    if split:
        for gid in lay:
            lines = [e for e in msp if e.dxftype() == "LWPOLYLINE" and e.dxf.layer == lay[gid]["wiring"]]
            if len(lines) != exp["wiring"].get(gid, 0) or any(e.dxf.get("const_width", 0) != 0 for e in lines):
                fail("C5", f"tuyến dây kéo hệ {gid}: tệp có {len(lines)} đa tuyến ({sum(1 for e in lines if e.dxf.get('const_width', 0))} có bề rộng), dữ liệu bốc cho {exp['wiring'].get(gid, 0)} bề rộng 0")
        curved = sum(1 for gid in lay for e in msp if e.dxftype() == "LWPOLYLINE" and e.dxf.layer == lay[gid]["wiring"] and any(abs(p[4]) > 1e-9 for p in e.get_points("xyseb")))
        if curved != exp["curved"]:
            fail("C5", f"tuyến dây kéo: {curved} đa tuyến có cung bo góc, dữ liệu bốc có {exp['curved']} tuyến đổi hướng")
        for gid in lay:
            leaders = [e for e in msp if e.dxftype() == "LEADER" and e.dxf.layer == lay[gid]["note"]]
            labels_here = [e for e in msp if e.dxftype() == "TEXT" and e.dxf.layer == lay[gid]["note"]]
            if len(leaders) != len(labels_here) or row.get("leaders") is None:
                fail("C5", f"mũi dẫn hệ {gid}: {len(leaders)} mũi dẫn cho {len(labels_here)} nhãn trên tờ kéo dây, mỗi nhãn phải có đúng một")
            legs_all = exp["legs"][gid] + exp["home_legs"][gid]
            astray_tip = [e for e in leaders if not e.vertices or not e.dxf.get("has_arrowhead", 1) or min((to_segment(tuple(e.vertices[0])[:2], a, b) for a, b in legs_all), default=1e9) > 1.0]
            if astray_tip:
                fail("C5", f"mũi dẫn hệ {gid}: {len(astray_tip)} mũi dẫn không có đầu mũi tên hoặc đầu mũi không chạm tuyến nào (xa hơn 1 mm)")
    # DI-41: tuyến ống và mặt tường, đếm lại ĐỘC LẬP từ đa tuyến ống trong tệp (kể cả tuyến về tủ) và mặt tường đọc lại từ PDF: không chỗ xuyên nào xiên, không đoạn thẳng nào
    # xuyên quá max_wall_crossings bức tường, mỗi chỗ xuyên vuông góc có một ký hiệu ống lót (hình chữ nhật kín trên lớp hộp đấu nối) trùm lên; số chỗ xuyên, ký hiệu khớp bảng kê
    rcfg = er.cfg_of(shop)
    if rcfg.get("on", True) and (faces[0] or faces[1]) and exp.get("routing"):
        thick, rtol, limit = float(rcfg.get("wall_thick_mm", 400)), float(rcfg.get("tol_mm", 50)), int(rcfg.get("max_wall_crossings", 1))
        conduit_only, jbox_only = {lay[g]["conduit"] for g in lay}, {lay[g]["jbox"] for g in lay if "jbox" in lay[g]}
        spots, skew, over = {}, 0, 0
        for e in msp:
            if e.dxftype() != "LWPOLYLINE" or e.dxf.layer not in conduit_only or is_dot(e) or e.closed:
                continue
            pts = [tuple(p)[:2] for p in e.get_points("xy")]
            for a, b in zip(pts, pts[1:]):
                found = group_walls(wall_hits(a, b, faces, rtol), thick)
                skew += sum(1 for _, _, perp in found if not perp)
                over += len(found) > limit
                length = math.dist(a, b) or 1.0
                for pos, _, perp in found:
                    mid = (a[0] + (b[0] - a[0]) * pos / length, a[1] + (b[1] - a[1]) * pos / length)
                    spots.setdefault((round(mid[0] / 50), round(mid[1] / 50)), (mid, perp))
        sleeves = []
        for e in msp:
            if e.dxftype() == "LWPOLYLINE" and e.dxf.layer in jbox_only and e.closed and len(e) == 4:
                xs_, ys_ = [p[0] for p in e.get_points("xy")], [p[1] for p in e.get_points("xy")]
                sleeves.append(((min(xs_) + max(xs_)) / 2, (min(ys_) + max(ys_)) / 2))
        circles = sum(1 for e in msp if e.dxftype() == "CIRCLE" and e.dxf.layer in jbox_only)
        reach = thick / 2 + float((rcfg.get("sleeve") or {}).get("extend_mm", 1.0)) * ann + 1.0
        missing = sum(1 for mid, perp in spots.values() if perp and not any(math.dist(c, mid) <= reach for c in sleeves))
        info_r, n_perp = row.get("routing") or {}, sum(1 for _, perp in spots.values() if perp)
        if skew:
            fail("C5", f"tuyến ống xuyên tường KHÔNG vuông góc ở {skew} chỗ (quy định: chỉ xuyên vuông góc tại một điểm)")
        if over:
            fail("C5", f"{over} đoạn ống thẳng xuyên quá {limit} bức tường (chạy thẳng qua nhiều phòng)")
        if n_perp != info_r.get("crossings"):
            fail("C5", f"chỗ xuyên tường: đếm lại từ tệp {n_perp}, bảng kê ghi {info_r.get('crossings')}")
        if jbox_only and (rcfg.get("sleeve") or {}).get("on", True):
            if missing:
                fail("C5", f"{missing} chỗ xuyên tường không có ký hiệu ống lót trùm lên")
            if len(sleeves) != info_r.get("sleeves"):
                fail("C5", f"ký hiệu xuyên tường: tệp có {len(sleeves)}, bảng kê ghi {info_r.get('sleeves')}")
        if jbox_only and (rcfg.get("drop") or {}).get("on", True) and info_r.get("drop_shape", "two_circles") in (None, "two_circles"):
            want_drops = len(exp["routing"].get("drops") or [])
            if circles != 2 * want_drops or info_r.get("drops") != want_drops:
                fail("C5", f"ký hiệu ống đi xuống: tệp có {circles} vòng tròn trên lớp hộp đấu nối, bảng kê ghi {info_r.get('drops')} ký hiệu, đếm lại {want_drops} thiết bị gắn tường có ống chạm")
    grid_lines = [(tuple(e.dxf.start)[:2], tuple(e.dxf.end)[:2]) for e in msp if e.dxftype() == "LINE" and e.dxf.layer == std["layers"]["grid"]]
    grid = {"v": [g for g in grid_lines if abs(g[0][0] - g[1][0]) < abs(g[0][1] - g[1][1])], "h": [g for g in grid_lines if abs(g[0][0] - g[1][0]) >= abs(g[0][1] - g[1][1])]}

    def off_axis(p) -> float:                                          # khoảng cách từ điểm tới trục gần nhất
        best = 1e18
        for (x0, y0), (x1, y1) in grid_lines:
            length = math.hypot(x1 - x0, y1 - y0) or 1.0
            best = min(best, abs((x1 - x0) * (p[1] - y0) - (y1 - y0) * (p[0] - x0)) / length)
        return best

    slack = shop["run_tol_mm"] + 1.0
    for gid in lay:
        dims = [e for e in msp if e.dxftype() == "DIMENSION" and e.dxf.layer == lay[gid]["dim"]]
        total = sum(e.get_measurement() for e in dims)
        want_n, want_mm, n_runs, tied = expect_dims(exp["legs"][gid], grid, shop, row["detail_scale"] or row["scale"], faces)
        if len(dims) != want_n or abs(total - want_mm) > max(1.0, .002 * want_mm):
            fail("C5", f"kích thước hệ {gid}: tệp có {len(dims)} cái, tổng {total:.0f} mm; đếm lại theo quy định được {want_n} cái, {want_mm:.0f} mm trên {n_runs} tuyến")
        slanted = [e for e in dims if round(e.dxf.get("angle", 0)) % 90]
        if slanted:
            fail("C5", f"hệ {gid}: {len(slanted)} kích thước ghi xiên, quy định chỉ ghi ngang hoặc dọc")
        nodes = sorted({(round(p[0]), round(p[1])) for leg in exp["legs"][gid] for p in leg})
        xs = [p[0] for p in nodes]
        loose = 0
        for e in dims:
            for p in (tuple(e.dxf.defpoint2)[:2], tuple(e.dxf.defpoint3)[:2]):
                i, near = bisect.bisect_left(xs, p[0] - slack), False
                while i < len(nodes) and nodes[i][0] <= p[0] + slack:
                    if abs(nodes[i][1] - p[1]) <= slack:
                        near = True
                        break
                    i += 1
                reach_w = shop.get("wall_tol_mm", 50.0) + 1.0                 # mặt tường được coi là đi qua tuyến khi hụt không quá wall_tol_mm
                on_wall = any(abs(p[0] - x) <= 1.0 and a - reach_w <= p[1] <= b + reach_w for x, a, b in faces[0]) or any(abs(p[1] - y) <= 1.0 and a - reach_w <= p[0] <= b + reach_w for y, a, b in faces[1])
                if not near and off_axis(p) > 1.0 and not on_wall:
                    loose += 1
        if loose:
            fail("C5", f"hệ {gid}: {loose} điểm đo của kích thước không bám nút nào của tuyến ống, không nằm trên trục hay mặt tường nào")
    # kích thước định vị thiết bị (DI-23): số lượng và tổng chiều dài đếm lại độc lập, bảng kê khớp, mỗi điểm đo bám tâm một thiết bị thuộc loại được ghi hoặc một mặt tường
    ddims = [e for e in msp if e.dxftype() == "DIMENSION" and e.dxf.layer == dev_cfg.get("layer")] if dev_cfg.get("on") else []
    want_dev, want_dev_mm = expect_device_dims(exp["centres"], faces, shop, row["detail_scale"] or row["scale"])
    got_dev_mm = sum(e.get_measurement() for e in ddims)
    if len(ddims) != want_dev or abs(got_dev_mm - want_dev_mm) > max(1.0, .002 * want_dev_mm) or (row.get("device_dims") or {}).get("n", 0) != len(ddims):
        fail("C5", f"kích thước định vị thiết bị: tệp có {len(ddims)} cái, {got_dev_mm:.0f} mm; bảng kê ghi {(row.get('device_dims') or {}).get('n')}; đếm lại theo quy định được {want_dev} cái, {want_dev_mm:.0f} mm")
    reach_w = shop.get("wall_tol_mm", 50.0) + 1.0
    astray_dev = 0
    band_dev = 5.0 * (dev_cfg.get("row_mm") or 0.0) + 1.0      # hàng gom nối đuôi (bước row_mm) nên cả hàng trôi được xa hơn row_mm; bộ shop mẫu lệch tối đa 985 mm; đo trên hồ sơ thật: 201 đỏ, 600 xanh                                # thiết bị trong một hàng lệch nhau tới row_mm: điểm đo nằm trên đường của hàng, không nhất thiết đúng tâm
    for e in ddims:
        along = 1 if round(e.dxf.get("angle", 0)) % 180 else 0                     # chuỗi ngang đo theo x, chuỗi dọc đo theo y
        for p in (tuple(e.dxf.defpoint2)[:2], tuple(e.dxf.defpoint3)[:2]):
            on_dev = (any(abs(p[along] - c[along]) <= 1.0 and abs(p[1 - along] - c[1 - along]) <= band_dev for c in exp["centres"])       # dọc chuỗi: trùng tâm một thiết bị của hàng
                      and any(abs(p[1 - along] - c[1 - along]) <= 1.0 for c in exp["centres"]))                                            # ngang chuỗi: nằm đúng trên đường của hàng (toạ độ của thiết bị giữa hàng)
            on_wall = any(abs(p[0] - x) <= 1.0 and a - reach_w <= p[1] <= b + reach_w for x, a, b in faces[0]) or any(abs(p[1] - y) <= 1.0 and a - reach_w <= p[0] <= b + reach_w for y, a, b in faces[1])
            astray_dev += not on_dev and not on_wall
    if astray_dev:
        fail("C5", f"kích thước định vị thiết bị: {astray_dev} điểm đo không bám tâm thiết bị nào thuộc loại được ghi, không nằm trên mặt tường nào")
    if [e for e in ddims if round(e.dxf.get("angle", 0)) % 90]:
        fail("C5", "kích thước định vị thiết bị ghi xiên, quy định chỉ ghi ngang hoặc dọc")
    # tờ thiết bị trên tường (DI-35): chuỗi dọc tường, nhãn cao độ, khung phóng to, đường dẫn, nhãn ống đếm lại độc lập; mặt cắt tường (DI-24): từng hình
    if ws:
        info_w = row.get("wall_sheet") or {}
        wd = [e for e in msp if e.dxftype() == "DIMENSION" and e.dxf.layer == wl["dim"]]
        got_w = sum(e.get_measurement() for e in wd)
        if len(wd) != ws["dims"] or abs(got_w - ws["dim_mm"]) > max(1.0, .002 * ws["dim_mm"]) or info_w.get("dims") != len(wd):
            fail("C5", f"kích thước dọc tường: tệp có {len(wd)} cái, {got_w:.0f} mm; bảng kê ghi {info_w.get('dims')}; đếm lại theo quy định được {ws['dims']} cái, {ws['dim_mm']:.0f} mm trên {len(walls)} bức tường")
        astray_w = 0
        for e in wd:
            for p in (tuple(e.dxf.defpoint2)[:2], tuple(e.dxf.defpoint3)[:2]):
                on_dev = any(abs(p[0] - q[0]) <= 1.0 and abs(p[1] - q[1]) <= 1.0 for q in ws["points"])
                on_wall = any(abs(p[0] - x) <= 1.0 and a - reach_w <= p[1] <= b + reach_w for x, a, b in faces[0]) or any(abs(p[1] - y) <= 1.0 and a - reach_w <= p[0] <= b + reach_w for y, a, b in faces[1])
                astray_w += not on_dev and not on_wall
        if astray_w:
            fail("C5", f"kích thước dọc tường: {astray_w} điểm đo không bám tâm thiết bị gắn tường nào, không nằm trên mặt tường nào")
        if [e for e in wd if round(e.dxf.get("angle", 0)) % 90]:
            fail("C5", "kích thước dọc tường ghi xiên, quy định chỉ ghi ngang hoặc dọc")
        notes_w = [e for e in msp if e.dxftype() == "TEXT" and e.dxf.layer == wl["note"]]
        pat = height_pattern(wsh)
        got_h = Counter(float(m.group(1)) for e in notes_w for m in [re.fullmatch(pat, e.dxf.text)] if m)
        if got_h != ws["labels"] or info_w.get("heights") != sum(got_h.values()):
            fail("C5", f"nhãn cao độ tờ thiết bị trên tường: tệp có {dict(sorted(got_h.items()))}, bảng kê ghi {info_w.get('heights')}; đếm lại theo heights của từng cụm được {dict(sorted(ws['labels'].items()))}")
        boxes = [e for e in msp if e.dxftype() == "LWPOLYLINE" and e.dxf.layer == wl["mark"] and e.closed and len(e) == 4]
        dashed = [e for e in boxes if str(e.dxf.get("linetype", "BYLAYER")).upper() not in ("BYLAYER", "BYBLOCK", "CONTINUOUS")]
        leaders_w = [e for e in msp if e.dxftype() == "LEADER" and e.dxf.layer == wl["note"]]
        if len(dashed) != ws["frames"] or len(leaders_w) != ws["frames"] or info_w.get("zoom_frames") != len(dashed):
            fail("C5", f"khung phóng to cụm: tệp có {len(boxes)} khung ({len(dashed)} nét đứt) và {len(leaders_w)} đường dẫn, bảng kê ghi {info_w.get('zoom_frames')}; đếm lại được {ws['frames']} cụm có cao độ")
        far = [e for e in leaders_w if not e.vertices or min((math.dist(tuple(e.vertices[0])[:2], c) for c in ws["centres"]), default=1e9) > wsh.get("cluster_mm", 600.0)]
        if far:
            fail("C5", f"khung phóng to: {len(far)} đường dẫn không chạm cụm thiết bị nào")
        pvc = [e for e in notes_w if e.dxf.text.startswith("PVC")]
        if len(pvc) != ws["clusters"] or info_w.get("pvc_labels") != len(pvc):
            fail("C5", f"nhãn ống đứng: tệp có {len(pvc)}, bảng kê ghi {info_w.get('pvc_labels')}, đếm lại {ws['clusters']} cụm")
        items_s = [it for sh in info_s.get("sheets") or [] for it in sh["items"]]      # hộp và gốc của từng hình theo bảng kê (frames: lớp mặt cắt giữ nguyên chỗ trong Model ảo)
        inside = lambda e, b: b[0] - 1 <= ref_point(e)[0] <= b[2] + 1 and b[1] - 1 <= ref_point(e)[1] <= b[3] + 1
        bad_secs = []
        for sec in want_secs:
            it = next((i for i in items_s if i["key"] == sec["key"]), None)
            if not it:
                bad_secs.append(f"tường {sec['key']} không có hình mặt cắt trong bảng kê")
                continue
            b, (ox, oy) = it["box"], it["origin"]
            devs_in = [e for e in msp if e.dxf.layer == sl["device"] and inside(e, b) and (e.dxftype() == "INSERT" or (e.dxftype() == "LWPOLYLINE" and e.closed and len(e) == 4))]
            conds = [(e, [tuple(p)[:2] for p in e.get_points("xy")]) for e in msp if e.dxftype() == "LWPOLYLINE" and e.dxf.layer == sl["conduit"] and inside(e, b)]
            slanted = [e for e, pts in conds if any(abs(p[0] - q[0]) > 1e-6 and abs(p[1] - q[1]) > 1e-6 for p, q in zip(pts, pts[1:]))]
            drops = [pts for e, pts in conds if len(pts) == 2 and abs(pts[0][0] - pts[1][0]) <= 1e-6 and abs(max(pts[0][1], pts[1][1]) - (oy + float(storey))) <= 1.0]
            lds = [e for e in msp if e.dxftype() == "LEADER" and e.dxf.layer == sl["note"] and inside(e, b)]
            tpat = re.escape(str(wsec.get("title", "MẶT CẮT {n}")).upper()).replace(re.escape("{N}"), r"\d+")
            labels_s = [e for e in msp if e.dxftype() == "TEXT" and e.dxf.layer == sl["note"] and inside(e, b) and not re.fullmatch(tpat, e.dxf.text) and not e.dxf.text.startswith("PVC")]
            loose_tip = [e for e in lds if not e.vertices or min((to_segment(tuple(e.vertices[0])[:2], d[0], d[1]) for d in drops), default=1e9) > 1.0]
            if len(devs_in) != sec["n"]:
                bad_secs.append(f"mặt cắt {it['n']}: {len(devs_in)} mặt đứng thiết bị, bức tường có {sec['n']} thiết bị có cao độ")
            if slanted:
                bad_secs.append(f"mặt cắt {it['n']}: {len(slanted)} ống vẽ xiên, quy định ống đi thẳng đứng hoặc ngang")
            if len(drops) != sec["n"]:
                bad_secs.append(f"mặt cắt {it['n']}: {len(drops)} ống thẳng đứng từ trần, cần {sec['n']} (mỗi thiết bị một ống)")
            if len(lds) != len(drops) or len(labels_s) != len(drops):
                bad_secs.append(f"mặt cắt {it['n']}: {len(lds)} mũi dẫn, {len(labels_s)} nhãn dây cho {len(drops)} ống")
            if loose_tip:
                bad_secs.append(f"mặt cắt {it['n']}: {len(loose_tip)} mũi dẫn không chạm ống nào")
            xs_got = sorted({round(p[0][0] - ox, 1) for p in drops})
            if len(xs_got) != len(sec["xs"]) or any(abs(a - b) > .2 for a, b in zip(xs_got, sec["xs"])):
                bad_secs.append(f"mặt cắt {it['n']}: ống ở {xs_got[:4]}, thiết bị ở {sec['xs'][:4]} (mm từ mép tường)")
        if bad_secs:
            fail("C5", f"mặt cắt tường: {len(bad_secs)} lỗi, ví dụ {bad_secs[0]}")
    gdims = [e for e in msp if e.dxftype() == "DIMENSION" and e.dxf.layer == shop["grid_dim_layer"]]
    want_grid = sum((len(g) - 1) + (1 if len(g) > 2 else 0) for g in grid.values() if len(g) >= 2) if shop.get("grid_dims", True) else 0
    if len(gdims) != want_grid or row["counts"].get("grid_dims") != want_grid:
        fail("C5", f"kích thước trục: tệp có {len(gdims)}, bảng kê ghi {row['counts'].get('grid_dims')}, {len(grid['v'])} trục đứng và {len(grid['h'])} trục ngang cho {want_grid}")
    for way, angle in (("v", 0), ("h", 90)):                           # chuỗi giữa các trục phải khép đúng bằng kích thước tổng
        mine = sorted(e.get_measurement() for e in gdims if round(e.dxf.get("angle", 0)) % 180 == angle)
        if len(grid[way]) > 2 and mine and abs(sum(mine[:-1]) - mine[-1]) > 1.0:
            fail("C5", f"chuỗi kích thước trục {'ngang' if angle == 0 else 'dọc'} cộng lại {sum(mine[:-1]):.0f} mm, kích thước tổng ghi {mine[-1]:.0f} mm")
    nen = len(doc.blocks.get(shop["background"]["block"])) if shop["background"]["block"] in doc.blocks else 0
    axes = by[(std["layers"]["grid"], "LINE")]
    if len(faces[0]) + len(faces[1]) != row["counts"].get("wall_faces"):
        fail("C5", f"mặt tường làm mốc: đọc lại từ PDF được {len(faces[0]) + len(faces[1])}, bảng kê ghi {row['counts'].get('wall_faces')}")
    if nen != row["counts"]["background"] or axes != row["counts"]["axes"]:
        fail("C5", f"nền {nen} nét, {axes} trục; bảng kê ghi {row['counts']['background']} nét, {row['counts']['axes']} trục")
    if source and (nen, axes) != source:
        fail("C5", f"nền {nen} nét, {axes} trục; đọc lại từ PDF được {source[0]} nét, {source[1]} trục")
    if back["own_color"]:
        fail("C5", f"{back['own_color']} đối tượng đặt màu riêng")

    # C6 chữ
    texts = [e for e in msp if e.dxftype() == "TEXT"]
    for name in layouts:
        psp = doc.layouts.get(name)
        texts += [e for e in psp if e.dxftype() == "TEXT"] + [a for e in psp if e.dxftype() == "INSERT" for a in e.attribs]
    wrong = [e for e in texts if abs(e.dxf.get("width", 1.0) - std["text_width"]) > 1e-6]
    if wrong:
        fail("C6", f"{len(wrong)}/{len(texts)} dòng chữ có hệ số bề rộng khác {std['text_width']}")
    styles = set(std["style"]["small"].values()) | {std["style"]["title"].format(h=x) for g in std["text_mm"].values() for x in g} | {"NTC_2.0mm_Tiêu đề", "NTC_2.5mm_Tiêu đề"}
    odd = {e.dxf.style for e in texts} - styles
    if odd:
        fail("C6", f"kiểu chữ ngoài mẫu {sorted(odd)}")
    tall = cs.text_height(paper, "small", std) * ann
    off = [e.dxf.height for e in msp if e.dxftype() == "TEXT" and e.dxf.layer in {lay[g][r] for g in lay for r in ("num", "note")} and abs(e.dxf.height - tall) > 1e-6]
    if off:
        fail("C6", f"{len(off)} dòng chữ trong Model cao {off[0]:g}, phải {tall:g} (cỡ giấy nhân tỉ lệ 1:{ann:g})")
    for gid in lay:                                                    # nhãn dây: mỗi cụm là một mạch có thật, có thể kèm hệ số nhân; tập nhãn bằng đúng tập đếm lại từ các đoạn ống đủ dài
        pattern = next(g["wire"] for g in shop["groups"] if g["id"] == gid)
        ok = {pattern.format(line=c).upper() for c in exp["codes"]}
        texts_here = [e.dxf.text for e in msp if e.dxftype() == "TEXT" and e.dxf.layer == lay[gid]["note"] and " · " not in e.dxf.text]
        home_want = Counter(text for g2, _, text in exp["homes"] if g2 == gid) if split else Counter()
        home_got = Counter(t for t in texts_here if t in home_want)
        if home_got != home_want:                                      # split: mỗi đoạn về tủ một nhãn đúng mẫu wiring.home_label
            fail("C6", f"nhãn về tủ hệ {gid}: tệp có {dict(home_got)}, dữ liệu bốc cho {dict(home_want)}")
        labels = [t for t in texts_here if t not in home_want]
        stray = [x for x in labels if any(re.sub(r"^\d+X", "", part) not in ok for part in x.split())]
        if stray:
            fail("C6", f"nhãn dây hệ {gid} không ứng với mạch nào: {stray[:3]}")
        want = Counter()
        for (g2, _), codes in exp["shared"].items():
            if g2 == gid:
                want[" ".join((f"{n}x" if n > 1 else "") + pattern.format(line=c) for c, n in sorted(Counter(codes).items())).upper()] += 0
        long_legs = Counter()
        for a, b in exp["legs"][gid]:
            if math.dist(a, b) >= shop["label_min_mm"]:
                key2 = (gid, tuple(sorted(((round(a[0] / 10), round(a[1] / 10)), (round(b[0] / 10), round(b[1] / 10))))))
                long_legs[" ".join((f"{n}x" if n > 1 else "") + pattern.format(line=c) for c, n in sorted(Counter(exp["shared"][key2]).items())).upper()] += 1
        if Counter(labels) != long_legs:
            diff = {k: (Counter(labels)[k], long_legs[k]) for k in set(labels) | set(long_legs) if Counter(labels)[k] != long_legs[k]}
            fail("C6", f"nhãn dây hệ {gid} lệch số đếm lại từ các đoạn ống (tệp, đếm lại): {dict(list(diff.items())[:3])}")
    return bad


def check_dwg(job: Path, row: dict, n_model: int) -> list:
    if not row.get("dwg") or not (job / "dien" / row["dwg"]).is_file():
        return ["chưa có tệp .dwg"]
    d = engines._maiyulao(["inspect", str(job / "dien" / row["dwg"])])
    if d.get("error"):
        return [d["error"]]
    i = d.get("inspect", d)
    layouts = {(x.get("name") if isinstance(x, dict) else x): x for x in i.get("layouts", [])}
    out = []
    lost = [r["layout"] for r in row["layouts"] if r["layout"] not in layouts]
    if lost:
        out.append(f"bộ đọc thứ hai không thấy layout {lost[:4]}")
    model = layouts.get("Model")
    count = model.get("entities") if isinstance(model, dict) else None
    if count is not None and count != n_model:
        out.append(f"Model trong .dwg có {count} đối tượng, .dxf có {n_model}")
    return out


CTX = {}


def _init(job: str) -> None:
    """Nạp dữ liệu dùng chung của hồ sơ trong từng tiến trình kiểm."""
    path = Path(job)
    config.use_job(path)
    full = json.loads((path / "dien.json").read_text(encoding="utf-8"))
    CTX.update(job=path, items={c["id"]: c for c in full["catalog"]}, cfg=equipment.load_profile()["electrical"], custom=cs.settings(path),
               meta=json.loads((path / "job.json").read_text(encoding="utf-8")), pairs={p["key"]: p for p in json.loads((path / "pairs.json").read_text(encoding="utf-8"))["pairs"]})


def _source(row: dict) -> tuple:
    """(số nét nền, số trục) đọc lại từ PDF gốc của tờ."""
    import pymupdf

    from lpspec import electrical_shop as es, extract
    side = CTX["pairs"][row["key"]][row["side"]]
    pdf = Path(CTX["meta"][row["side"]]) / side["rel"]
    with pymupdf.open(pdf) as doc:
        page = doc[0]
        nen = es.background(page, CTX["cfg"], side.get("strip_x0") or 1e9)
        ver, hor = es.grid_axes(extract.read_pdf(pdf, sha=side["sha256"])["pages"][0]["items"], page.rect.width, page.rect.height)
    return len(nen), len(ver) + len(hor)


def _faces(row: dict) -> tuple:
    """(mặt đứng, mặt ngang) của tường, cột đọc lại từ PDF gốc của tờ, đổi sang mm của Model."""
    import pymupdf

    from lpspec import electrical_shop as es
    shop = CTX["cfg"]["shop"]
    if not shop.get("wall_ties", True):
        return [], []
    side = CTX["pairs"][row["key"]][row["side"]]
    scale = json.loads((CTX["job"] / "dien" / row["side"] / f"{row['key']}.json").read_text(encoding="utf-8"))["scale"]
    k, height = PT_MM * scale, row["page_pt"][1]
    with pymupdf.open(Path(CTX["meta"][row["side"]]) / side["rel"]) as doc:
        raw = es.wall_faces(doc[0], CTX["cfg"], side.get("strip_x0") or 1e9)
    return es.split_faces([((a[0] * k, (height - a[1]) * k), (b[0] * k, (height - b[1]) * k)) for a, b in raw], shop["wall_min_mm"])


def _one(task: tuple) -> tuple:
    t0 = time.time()
    row, recheck = task
    opts = cs.sheet_options(CTX["custom"], row["key"], row["side"])
    side = CTX["pairs"][row["key"]][row["side"]]
    head = {"no": opts.get("no") or side.get("drawing_no") or row["key"], "title": opts.get("title") or side.get("title") or ""}
    std, info = cs.standard(opts.get("std")), {}
    faces = _faces(row)
    bad = check(CTX["job"], row, head, CTX["items"], std, CTX["cfg"], source=_source(row) if recheck else None, info=info, faces=faces)
    dwg = check_dwg(CTX["job"], row, info["n_model"])
    if dwg:
        bad["C7"] = dwg
    return row, head, std, bad, faces, {"n_model": info["n_model"], "seconds": round(time.time() - t0, 1)}


FAULTS = {                                                             # tên lỗi cấy -> mục phải đỏ
    "chữ rộng 1,0 thay vì 0,85": "C6", "khung nhìn sai tỉ lệ": "C2", "một nét đặt màu riêng": "C5", "mất một thiết bị": "C5", "khung tên mất chữ cuối của tên bản vẽ": "C4",
    "khung nhìn tờ thiết bị lệch khỏi phần vẽ": "C3", "tên người vẽ dài tràn ô": "C4", "mất một kích thước": "C5", "tờ ống quên ẩn lớp dây": "C2", "mất nửa nền kiến trúc": "C5",
    "mất một tờ ống + kéo dây": "C1", "một kích thước ghi xiên": "C5", "một điểm đo rời khỏi nút của tuyến": "C5", "nhãn dây ghi sai mạch": "C6",
    "một khối ký hiệu dời 300 mm": "C5", "mất một khối ký hiệu": "C5",
    "một điểm đo kích thước thiết bị rời khỏi tâm": "C5", "mất một kích thước thiết bị": "C5",
    "một đoạn ống đổi kiểu nét về nét liền": "C5", "mất một khối hộp đấu nối": "C5", "một khối hộp đấu nối xoay sai 90°": "C5",
    "đầu một mũi dẫn rời khỏi tuyến": "C5", "tờ ống để lộ lớp nhãn dây": "C2",
    "ltscale một đoạn ống gấp đôi, chữ cỡ ống to gấp đôi": "C5",
    "một tờ nhìn nhầm sang bản của tờ khác": "C2", "một bản thiếu một tuyến ống": "C5", "bản của tờ phân line lẫn kích thước ống": "C2",
    "một điểm đo dọc tường rời khỏi tâm": "C5", "một nhãn cao độ ghi sai số": "C5", "một thiết bị thiếu trong mặt cắt": "C5", "một ống trong mặt cắt vẽ xiên": "C5",
    "một layout bật lại PSLTSCALE riêng": "C5",
    "một tuyến kéo xiên qua tường": "C5", "mất một ký hiệu xuyên tường": "C5", "một tuyến nối thẳng hai phòng qua hai vách": "C5"}
ROUTE_FAULTS = ("một tuyến kéo xiên qua tường", "một tuyến nối thẳng hai phòng qua hai vách")        # chỉ khi routing.on, tờ có mặt tường và tuyến ống (DI-41)
SLEEVE_FAULTS = ("mất một ký hiệu xuyên tường",)                                                   # chỉ khi tờ có ký hiệu ống lót
PATTERN_FAULTS = ("một layout bật lại PSLTSCALE riêng",)                                             # chỉ khi kiểu nét cỡ ống theo mm thật (conduit_sizes.pattern)
WALL_FAULTS = ("một điểm đo dọc tường rời khỏi tâm", "một nhãn cao độ ghi sai số")                 # chỉ khi tờ có tờ thiết bị trên tường với kích thước và nhãn cao độ (DI-35)
SECTION_FAULTS = ("một thiết bị thiếu trong mặt cắt", "một ống trong mặt cắt vẽ xiên")              # chỉ khi có hình mặt cắt tường (DI-24)
DEVICE_FAULTS = ("một điểm đo kích thước thiết bị rời khỏi tâm", "mất một kích thước thiết bị")      # chỉ cấy được khi tờ có kích thước định vị thiết bị
SYMBOL_FAULTS = ("một khối ký hiệu dời 300 mm", "mất một khối ký hiệu")                             # chỉ khi tờ có khối ký hiệu thiết bị chèn từ thư viện
TYPED_FAULTS = ("một đoạn ống đổi kiểu nét về nét liền", "ltscale một đoạn ống gấp đôi, chữ cỡ ống to gấp đôi")   # chỉ khi tuyến ống mang kiểu nét cỡ ống
FRAME_FAULTS = ("một tờ nhìn nhầm sang bản của tờ khác", "một bản thiếu một tuyến ống", "bản của tờ phân line lẫn kích thước ống")   # chỉ khi model_layout = frames (DI-32)
JUNCTION_FAULTS = ("mất một khối hộp đấu nối", "một khối hộp đấu nối xoay sai 90°")                  # chỉ khi tờ có khối hộp đấu nối
SPLIT_FAULTS = ("đầu một mũi dẫn rời khỏi tuyến", "tờ ống để lộ lớp nhãn dây")                      # chỉ khi route_sheets = split và tờ có nhãn


def plant(src: Path, out: Path, name: str, row: dict, cfg: dict, faces: tuple | None = None) -> None:
    """Cấy một lỗi vào bản sao: đọc `src`, cấy, ghi `out` (giữ cho nơi gọi cũ; main() dùng `plant_doc` trên tài liệu đã mở để khỏi ghi rồi đọc lại tệp lớn)."""
    import ezdxf
    doc = ezdxf.readfile(src)
    plant_doc(doc, name, row, cfg, faces)
    doc.saveas(out)


def plant_doc(doc, name: str, row: dict, cfg: dict, faces: tuple | None = None) -> None:
    """Cấy một lỗi `name` (khoá của FAULTS) thẳng vào tài liệu đã mở. `faces`: mặt tường theo mm Model (lỗi DI-41). Không có chỗ cấy thì ném LookupError."""
    shop, cad = cfg["shop"], cfg["cad"]
    devices, conduit = next(r for r in row["layouts"] if r["kind"] == "devices"), next(r for r in row["layouts"] if r["kind"] == "conduit")
    main = lambda name2: max((e for e in doc.layouts.get(name2) if e.dxftype() == "VIEWPORT" and e.dxf.get("id", 0) != 1), key=lambda e: e.dxf.width * e.dxf.height)
    lines = [e for e in doc.modelspace() if e.dxftype() == "LWPOLYLINE" and e.dxf.layer in set(cad["kind"].values())]
    if name.startswith("chữ rộng"):
        for e in doc.layouts.get(devices["layout"]):
            if e.dxftype() == "INSERT":
                for a in e.attribs:
                    a.dxf.width = 1.0
    elif name == "khung nhìn sai tỉ lệ":
        main(conduit["layout"]).dxf.view_height *= 1.5
    elif name == "một nét đặt màu riêng":
        lines[0].dxf.color = 1
    elif name == "mất một thiết bị":
        doc.modelspace().delete_entity(lines[-1])
    elif name in ("một khối ký hiệu dời 300 mm", "mất một khối ký hiệu"):
        e = next(e for e in doc.modelspace() if e.dxftype() == "INSERT" and e.dxf.layer in set(cad["kind"].values()))
        if name.startswith("mất"):
            doc.modelspace().delete_entity(e)
        else:
            e.dxf.insert = (e.dxf.insert[0] + 300, e.dxf.insert[1], 0)
    elif name.startswith("khung tên mất chữ"):
        last = [a for e in doc.layouts.get(devices["layout"]) if e.dxftype() == "INSERT" for a in e.attribs if a.dxf.tag.startswith("TEN_BAN_VE_") and a.dxf.text][-1]
        last.dxf.text = " ".join(last.dxf.text.split()[:-1])
    elif name.startswith("khung nhìn tờ thiết bị lệch"):
        v = main(devices["layout"])
        v.dxf.view_center_point = (v.dxf.view_center_point[0] + v.dxf.view_height, v.dxf.view_center_point[1])
    elif name == "tên người vẽ dài tràn ô":
        next(a for e in doc.layouts.get(devices["layout"]) if e.dxftype() == "INSERT" for a in e.attribs if a.dxf.tag == "NGUOI_VE").dxf.text = "NGUYỄN VĂN AN VÀ CỘNG SỰ PHÒNG KỸ THUẬT CƠ ĐIỆN CÔNG TRƯỜNG"
    elif name == "mất một kích thước":
        doc.modelspace().delete_entity(next(e for e in doc.modelspace() if e.dxftype() == "DIMENSION"))
    elif name == "tờ ống quên ẩn lớp dây":
        v = main(conduit["layout"])
        v.frozen_layers = [n for n in v.frozen_layers if n != shop["layers"]["wire"].format(id=conduit["group"])]
    elif name == "mất nửa nền kiến trúc":
        blk = doc.blocks.get(shop["background"]["block"])
        for e in list(blk)[: max(1, len(blk) // 2)]:
            blk.delete_entity(e)
    elif name == "mất một tờ ống + kéo dây":
        doc.layouts.delete(conduit["layout"])
    elif name in ("một kích thước ghi xiên", "một điểm đo rời khỏi nút của tuyến"):
        layer = shop["layers"]["dim"].format(id=conduit["group"])
        grid = cs.standard()["layers"]["grid"]
        ups = [e.dxf.start[0] for e in doc.modelspace() if e.dxftype() == "LINE" and e.dxf.layer == grid and abs(e.dxf.start[0] - e.dxf.end[0]) < abs(e.dxf.start[1] - e.dxf.end[1])]
        free = lambda e: all(abs(e.dxf.defpoint2[0] - x) > 500 for x in ups)      # điểm đo đầu không nằm trên trục đứng nào: dời dọc sẽ rời hẳn nút và trục
        conduit_layer = shop["layers"]["conduit"].format(id=conduit["group"])
        nodes = [tuple(p)[:2] for q in doc.modelspace() if q.dxftype() == "LWPOLYLINE" and q.dxf.layer == conduit_layer and not (q.closed and len(q) == 2) for p in q.get_points("xy")]
        on_node = lambda e: any(math.dist(tuple(e.dxf.defpoint2)[:2], p) <= 1.0 for p in nodes)   # điểm đo đầu là nút của tuyến ống (không phải mặt tường: kích thước định vị dời dọc theo tường vẫn hợp lệ, bài 132)
        e = next(e for e in doc.modelspace() if e.dxftype() == "DIMENSION" and e.dxf.layer == layer and round(e.dxf.get("angle", 0)) % 180 == 0 and (name == "một kích thước ghi xiên" or (free(e) and on_node(e))))
        if name == "một kích thước ghi xiên":
            e.dxf.angle = 30
        else:                                                          # dời điểm đo theo phương vuông góc với phương đo: số đo không đổi, chỉ phép bám bắt được
            e.dxf.defpoint2 = (e.dxf.defpoint2[0], e.dxf.defpoint2[1] + 777.0, 0)
    elif name in DEVICE_FAULTS:
        dims = [e for e in doc.modelspace() if e.dxftype() == "DIMENSION" and e.dxf.layer == shop["device_dims"]["layer"]]
        if name.startswith("mất"):
            doc.modelspace().delete_entity(dims[0])
        else:                                                          # dời điểm đo đầu của một mắt GIỮA chuỗi (mốc giữa chuỗi là tâm thiết bị, không phải mặt tường) theo phương vuông góc:
            ends = [tuple(f.dxf.defpoint3)[:2] for f in dims]          # số đo không đổi, chỉ phép bám tâm thiết bị bắt được; mắt đầu chuỗi bắt đầu ở mặt tường thì dời dọc tường vẫn hợp lệ
            e = next((e for e in dims if any(math.dist(tuple(e.dxf.defpoint2)[:2], q) <= 1.0 for q in ends)), dims[0])
            hor = round(e.dxf.get("angle", 0)) % 180 == 0
            e.dxf.defpoint2 = (e.dxf.defpoint2[0] + (0 if hor else 300.0), e.dxf.defpoint2[1] + (300.0 if hor else 0), 0)
    elif name == "nhãn dây ghi sai mạch":
        layer = shop["layers"]["note"].format(id=conduit["group"])
        next(e for e in doc.modelspace() if e.dxftype() == "TEXT" and e.dxf.layer == layer and " · " not in e.dxf.text and not e.dxf.text.startswith("TỚI ")).dxf.text = "(L999+N+E)"
    elif name in TYPED_FAULTS:                                         # một đa tuyến ống đang mang kiểu nét cỡ ống: về nét liền, hoặc ltscale gấp đôi (chữ cỡ ống to gấp đôi)
        layer = shop["layers"]["conduit"].format(id=conduit["group"])
        e = next(e for e in doc.modelspace() if e.dxftype() == "LWPOLYLINE" and e.dxf.layer == layer and not (e.closed and len(e) == 2) and e.dxf.get("linetype", "BYLAYER") not in ("BYLAYER", "Continuous"))
        if name.startswith("ltscale"):
            e.dxf.ltscale = 2.0 * e.dxf.get("ltscale", 1.0)
        else:
            e.dxf.linetype = "Continuous"
    elif name in FRAME_FAULTS:                                         # bản chép theo tờ (frames)
        inside = lambda e, slot: slot[0] - 1 <= ref_point(e)[0] <= slot[2] + 1 and slot[1] - 1 <= ref_point(e)[1] <= slot[3] + 1
        if name.startswith("một tờ nhìn nhầm"):                       # khung nhìn của tờ ống dời sang ô kế bên (một ô cộng khe)
            v, slot = main(conduit["layout"]), conduit["slot"]
            v.dxf.view_center_point = (v.dxf.view_center_point[0] + (slot[2] - slot[0]), v.dxf.view_center_point[1])
        elif name.startswith("một bản thiếu"):                        # bỏ một đa tuyến ống trong bản của tờ ống
            layer = shop["layers"]["conduit"].format(id=conduit["group"])
            e = next(e for e in doc.modelspace() if e.dxftype() == "LWPOLYLINE" and e.dxf.layer == layer and not (e.closed and len(e) == 2) and inside(e, conduit["slot"]))
            doc.modelspace().delete_entity(e)
        else:                                                          # chép một kích thước ống sang bản của tờ phân line (tờ đó phải ẩn kích thước)
            line = next(r for r in row["layouts"] if r["kind"] == "line" and r["group"] == conduit["group"])
            layer = shop["layers"]["dim"].format(id=conduit["group"])
            e = next(e for e in doc.modelspace() if e.dxftype() == "DIMENSION" and e.dxf.layer == layer)
            src = next(r for r in row["layouts"] if r.get("slot") and inside(e, r["slot"]))
            c = e.copy()
            doc.modelspace().add_entity(c)
            c.translate(line["offset"][0] - src["offset"][0], line["offset"][1] - src["offset"][1], 0)
    elif name in JUNCTION_FAULTS:
        layer = shop["layers"]["jbox"].format(id=conduit["group"])
        boxes = [e for e in doc.modelspace() if e.dxftype() == "INSERT" and e.dxf.layer == layer]
        if name.startswith("mất"):
            doc.modelspace().delete_entity(boxes[0])
        else:                                                          # khối có nhánh không đối xứng qua phép xoay 90° (chữ L, chữ T, một nhánh): xoay thêm 90° là nhánh lệch tuyến
            arms = {e.dxf.name: arms_of(cs.visible_outline(doc.blocks.get(e.dxf.name))) for e in boxes}
            e = next((e for e in boxes if frozenset((a + 90) % 360 for a in arms[e.dxf.name]) != arms[e.dxf.name]), boxes[0])
            e.dxf.rotation = (e.dxf.get("rotation", 0.0) + 90.0) % 360
    elif name == "đầu một mũi dẫn rời khỏi tuyến":                      # kéo dài mũi dẫn qua khỏi tuyến 777 mm: đầu mũi không còn chạm đoạn nào
        layer = shop["layers"]["note"].format(id=conduit["group"])
        e = next(e for e in doc.modelspace() if e.dxftype() == "LEADER" and e.dxf.layer == layer and len(e.vertices) >= 2)
        tip, elbow = tuple(e.vertices[0])[:2], tuple(e.vertices[1])[:2]
        n = math.dist(tip, elbow) or 1.0
        e.set_vertices([(tip[0] - (elbow[0] - tip[0]) / n * 777.0, tip[1] - (elbow[1] - tip[1]) / n * 777.0), *[tuple(v)[:2] for v in e.vertices[1:]]])
    elif name == "tờ ống để lộ lớp nhãn dây":
        v = main(conduit["layout"])
        v.frozen_layers = [n for n in v.frozen_layers if n != shop["layers"]["note"].format(id=conduit["group"])]
    elif name in PATTERN_FAULTS:                                       # bit PSLTSCALE của một layout tờ ống bật lại: AutoCAD mở tab đó nhân nét theo tỉ lệ, mất chữ D20
        psp = doc.layouts.get(conduit["layout"])
        psp.dxf.layout_flags = int(psp.dxf.get("layout_flags", 1)) | 1
    elif name in WALL_FAULTS:                                          # tờ thiết bị trên tường (DI-35)
        wl = shop["wall_sheet"]["layers"]
        if name.startswith("một điểm đo"):                              # mắt giữa chuỗi (điểm đầu trùng điểm cuối của mắt khác là tâm thiết bị): dời vuông góc phương đo
            dims = [e for e in doc.modelspace() if e.dxftype() == "DIMENSION" and e.dxf.layer == wl["dim"]]
            ends = [tuple(f.dxf.defpoint3)[:2] for f in dims]
            e = next((e for e in dims if any(math.dist(tuple(e.dxf.defpoint2)[:2], q) <= 1.0 for q in ends)), dims[0])
            hor = round(e.dxf.get("angle", 0)) % 180 == 0
            dx, dy = (0.0, 300.0) if hor else (300.0, 0.0)              # dời CẢ HAI điểm đo vuông góc phương đo: số đo giữ nguyên; đầu ở mặt tường vẫn trên tường, đầu ở tâm thiết bị rời khỏi đường tâm
            e.dxf.defpoint2 = (e.dxf.defpoint2[0] + dx, e.dxf.defpoint2[1] + dy, 0)
            e.dxf.defpoint3 = (e.dxf.defpoint3[0] + dx, e.dxf.defpoint3[1] + dy, 0)
        else:
            pat = height_pattern(shop["wall_sheet"])
            e = next(e for e in doc.modelspace() if e.dxftype() == "TEXT" and e.dxf.layer == wl["note"] and re.fullmatch(pat, e.dxf.text))
            e.dxf.text = re.sub(r"\d+(?:\.\d+)?", "9999", e.dxf.text, count=1)
    elif name in SECTION_FAULTS:                                       # hình mặt cắt tường (DI-24)
        sl = shop["wall_sections"]["layers"]
        if name.startswith("một thiết bị"):
            e = next(e for e in doc.modelspace() if e.dxf.layer == sl["device"] and (e.dxftype() == "INSERT" or (e.dxftype() == "LWPOLYLINE" and e.closed and len(e) == 4)))
            doc.modelspace().delete_entity(e)
        else:                                                          # chân một ống thẳng đứng lệch sang ngang 300 mm: ống thành xiên
            e = next(e for e in doc.modelspace() if e.dxftype() == "LWPOLYLINE" and e.dxf.layer == sl["conduit"] and len(e) == 2
                     and abs(e[0][0] - e[1][0]) < 1e-6 and abs(e[0][1] - e[1][1]) > 1.0)
            pts = [tuple(p)[:2] for p in e.get_points("xy")]
            low = 0 if pts[0][1] < pts[1][1] else 1
            pts[low] = (pts[low][0] + 300.0, pts[low][1])
            e.set_points(pts, format="xy")
    elif name in ROUTE_FAULTS or name in SLEEVE_FAULTS:                 # DI-41: tuyến ống và mặt tường; frames: cấy vào ô của tờ ống (bản gốc của lớp ống), mặt tường dời theo ô
        ver, _hor = faces or ([], [])
        dx_, dy_ = tuple(conduit.get("offset") or (0.0, 0.0))
        slot = conduit.get("slot")
        inside_ = lambda e: not slot or (slot[0] - 1 <= ref_point(e)[0] <= slot[2] + 1 and slot[1] - 1 <= ref_point(e)[1] <= slot[3] + 1)
        thick = float((shop.get("routing") or {}).get("wall_thick_mm", 400))
        if name in SLEEVE_FAULTS:
            jl = {shop["layers"]["jbox"].format(id=g["id"]) for g in shop["groups"]} if "jbox" in shop["layers"] else set()
            e = next((e for e in doc.modelspace() if e.dxftype() == "LWPOLYLINE" and e.dxf.layer in jl and e.closed and len(e) == 4 and inside_(e)), None)
            if e is None:
                raise LookupError("không có ký hiệu ống lót trong ô của tờ ống")
            doc.modelspace().delete_entity(e)
            return
        layer = shop["layers"]["conduit"].format(id=conduit["group"])
        segs = [e for e in doc.modelspace() if e.dxftype() == "LWPOLYLINE" and e.dxf.layer == layer and not e.closed and len(e) == 2 and inside_(e)]
        for e in segs:                                                 # chỉ đoạn ngang; toạ độ gốc = toạ độ trong ô trừ độ dời của ô
            (x0, y0), (x1, y1) = [tuple(p)[:2] for p in e.get_points("xy")]
            if abs(y0 - y1) > 1.0:
                continue
            y, lo, hi = y0 - dy_, min(x0, x1) - dx_, max(x0, x1) - dx_
            if name == "một tuyến kéo xiên qua tường":                   # kéo một đầu qua mặt tường đứng gần đó, lệch lên 300: đoạn xiên cắt mặt tường
                for x, ya, yb in ver:
                    if not (ya + 50 <= y and y + 300 <= yb - 50):
                        continue
                    if hi < x <= hi + 3000:
                        idx, end = (0 if x0 > x1 else 1), (x + 400 + dx_, y + 300 + dy_)
                    elif lo - 3000 <= x < lo:
                        idx, end = (0 if x0 < x1 else 1), (x - 400 + dx_, y + 300 + dy_)
                    else:
                        continue
                    pts = [(x0, y0), (x1, y1)]
                    pts[idx] = end
                    e.set_points(pts, format="xy")
                    return
            else:                                                      # kéo hai đầu qua hai bức tường đứng cùng đường y: một đoạn thẳng xuyên hai vách
                xs_, walls_ = sorted(x for x, ya, yb in ver if ya - 50 <= y <= yb + 50), []
                for x in xs_:
                    if walls_ and x - walls_[-1][-1] <= thick:
                        walls_[-1].append(x)
                    else:
                        walls_.append([x])
                for w1, w2 in zip(walls_, walls_[1:]):
                    if w2[-1] - w1[0] <= 15000:
                        e.set_points([(w1[0] - 300 + dx_, y0), (w2[-1] + 300 + dx_, y0)], format="xy")
                        return
        raise LookupError("không có đoạn ống ngang nào gần mặt tường đứng để cấy")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--job", default=str(JOB))
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--pdf", type=int, default=3, help="số tệp đọc lại nền và trục từ PDF gốc")
    ap.add_argument("--only", nargs="*", default=[], help="chỉ kiểm các tờ có khoá này (kiểm nhanh khi đang sửa); bỏ trống là kiểm cả hồ sơ")
    a = ap.parse_args()
    job, t0 = Path(a.job), time.time()
    config.use_job(job)
    index = json.loads((job / "dien" / "cad.json").read_text(encoding="utf-8"))
    full = json.loads((job / "dien.json").read_text(encoding="utf-8"))
    items, cfg = {c["id"]: c for c in full["catalog"]}, equipment.load_profile()["electrical"]
    rows = [r for r in index["sheets"] if not a.only or r["key"] in a.only]
    drawn = lambda s: sum(s["devices"].values()) or s["wire_m"] or s["shop_m"] or s["home_m"]          # tờ không có gì để vẽ thì không có bản shop
    scaled = [(s["key"], s["side"]) for s in full["sheets"] if s["scale"] and drawn(s)]
    missing = [] if a.only else sorted(set(scaled) - {(r["key"], r["side"]) for r in rows})
    recheck = {(r["key"], r["side"]) for r in sorted(rows, key=lambda r: -r["counts"]["background"])[: a.pdf]}

    print(f"kiểm {len(rows)} tệp, {a.workers} tiến trình…", flush=True)                      # in ngay (flush): chạy qua ống dẫn thì stdout bị đệm, nhìn như treo
    results = []
    with ProcessPoolExecutor(a.workers, initializer=_init, initargs=(str(job),)) as ex:
        for res in ex.map(_one, [(row, (row["key"], row["side"]) in recheck) for row in rows]):
            results.append(res)
            r0, _, _, bad_r, _, meta = res
            print(f"  [{len(results)}/{len(rows)}] {r0['key']} {r0['side']}: {meta['n_model']} đối tượng Model, {meta['seconds']} s, {'xanh' if not bad_r else 'đỏ ' + str(sorted(bad_r))}", flush=True)
    red = Counter(g for _r, _h, _s, bad, _f, _m in results for g in bad)
    n_dims = sum(sum(r["dims"].values()) for r in rows)
    n_faces = sum(len(r[4][0]) + len(r[4][1]) for r in results)
    print(f"mặt tường làm mốc đọc lại từ PDF: {n_faces} trên {sum(1 for r in results if r[4][0] or r[4][1])} tệp", flush=True)
    print(f"bộ shop điện: {len(rows)} tệp · {index['n_layouts']} tờ · {n_dims} kích thước · khổ {index['papers']} · tỉ lệ {index['scales']} · {sum(1 for r in rows if r['n_parts'])} tệp có tờ chia phần"
          f" · nền và trục đọc lại từ PDF ở {len(recheck)} tệp · bộ đổi DWG: {'có' if index['converter'] else 'không có'}", flush=True)
    modes = Counter(r.get("model_layout") or "shared" for r in rows)
    print(f"  cách xếp Model: {dict(modes)} · bản chép theo tờ: {sum(r.get('n_frames') or 0 for r in rows)} · kiểu nét cỡ ống: {'mm thật ' + str(rows[0].get('linetype_pattern')) if rows and rows[0].get('linetype_pattern') else 'mm giấy'}", flush=True)
    if missing:
        print(f"  C1  ĐỎ   {len(missing)} tờ có tỉ lệ mà chưa có bản shop: {missing[:5]}", flush=True)
    for gate in ("C1", "C2", "C3", "C4", "C5", "C6", "C7"):
        n = red.get(gate, 0) + (len(missing) if gate == "C1" else 0)
        print(f"  {gate}  {'XANH' if not n else 'ĐỎ  '}  {len(rows) - red.get(gate, 0)}/{len(rows)} tệp đạt", flush=True)
        for row, _, _, bad, _, _ in [r for r in results if gate in r[3]][:None if os.environ.get("LPSPEC_CONG_IN_HET") else 4]:      # LPSPEC_CONG_IN_HET=1: in mọi tờ hỏng, không chỉ bốn tờ đầu
            print(f"        {row['key']} {row['side']}: {bad[gate][0][:300]}", flush=True)
    ok = not red and not missing

    # C8: lỗi cấy trên tệp có nhiều kích thước nhất trong các tệp Model vừa phải (tới C8_MAX_MODEL đối tượng; hồ sơ thật có tệp 15.000 đối tượng × 30 bản, mỗi lượt đọc DXF
    # mất vài phút nên 32 lỗi cấy trên tệp đó là hàng giờ); không tệp nào vừa thì lấy tệp nhỏ nhất
    fit = [r for r in results if r[5]["n_model"] <= C8_MAX_MODEL] or [min(results, key=lambda r: r[5]["n_model"])]
    row, head, std, bad0, faces0, meta0 = max(fit, key=lambda r: (bool(r[0]["counts"]["axes"]), sum(r[0]["dims"].values())))
    print(f"  C8  cấy lỗi trên {row['key']} {row['side']} ({meta0['n_model']} đối tượng Model; {len(fit)} tệp vừa ngưỡng {C8_MAX_MODEL})", flush=True)
    caught = {}
    shop = cfg["shop"]
    has_dev = (row.get("device_dims") or {}).get("n", 0) > 0
    has_typed = (shop.get("conduit_sizes") or {}).get("on", True) and sum(row["routes"].values()) > 0
    has_jbox = row.get("junctions", 0) > 0
    has_split = shop.get("route_sheets", "merged") == "split" and "wiring" in shop["layers"] and row["counts"]["labels"] > 0
    has_sym = (row.get("symbols") or {}).get("inserted", 0) > 0
    has_frames = row.get("model_layout") == "frames" and sum(row["dims"].values()) > 0 and sum(row["routes"].values()) > 0
    has_wall = (row.get("wall_sheet") or {}).get("dims", 0) > 0 and (row.get("wall_sheet") or {}).get("heights", 0) > 0
    has_secs = (row.get("wall_sections") or {}).get("n", 0) > 0
    has_pattern = has_typed and bool(row.get("linetype_pattern"))
    has_route = bool(faces0[0] or faces0[1]) and er.cfg_of(shop).get("on", True) and sum(row["routes"].values()) > 0 and bool(row.get("routing"))
    has_sleeve = has_route and (row.get("routing") or {}).get("sleeves", 0) > 0
    skip = {*(() if has_dev else DEVICE_FAULTS), *(() if has_typed else TYPED_FAULTS), *(() if has_jbox else JUNCTION_FAULTS), *(() if has_split else SPLIT_FAULTS), *(() if has_sym else SYMBOL_FAULTS),
            *(() if has_frames else FRAME_FAULTS), *(() if has_wall else WALL_FAULTS), *(() if has_secs else SECTION_FAULTS), *(() if has_pattern else PATTERN_FAULTS),
            *(() if has_route else ROUTE_FAULTS), *(() if has_sleeve else SLEEVE_FAULTS)}
    if skip:
        print(f"        tờ {row['key']}: bỏ qua {len(skip)} lỗi cấy không áp dụng (kích thước thiết bị {'có' if has_dev else 'không'}, kiểu nét cỡ ống {'có' if has_typed else 'không'},"
              f" khối hộp đấu nối {'có' if has_jbox else 'không'}, tờ kéo dây {'có' if has_split else 'không'}, khối ký hiệu thiết bị {'có' if has_sym else 'không'},"
              f" bản chép theo tờ (model_layout frames, có kích thước và tuyến ống) {'có' if has_frames else 'không'},"
              f" tờ thiết bị trên tường có kích thước và cao độ {'có' if has_wall else 'không'}, hình mặt cắt tường {'có' if has_secs else 'không'},"
              f" mặt tường + tuyến dựng lại theo tường {'có' if has_route else 'không'}, ký hiệu ống lót {'có' if has_sleeve else 'không'})")
        for name in sorted(skip):
            print(f"        bỏ qua   {name}")
    import ezdxf
    src = job / "dien" / row["dxf"]
    for name, gate in FAULTS.items():                                  # mỗi lỗi: đọc DXF một lần, cấy trong bộ nhớ, kiểm ngay (không chép, không ghi, không đọc lại)
        if name in skip:
            continue
        t1 = time.time()
        doc = ezdxf.readfile(src)
        try:
            plant_doc(doc, name, row, cfg, faces0)
        except LookupError as why:                                     # tờ này không có chỗ để cấy kiểu lỗi đó (ví dụ không đoạn ống nào gần tường): bỏ qua, nói rõ
            skip.add(name)
            print(f"        bỏ qua   {name}: {why}", flush=True)
            continue
        caught[name] = (gate, sorted(check(job, row, head, items, std, cfg, src, faces=faces0, doc=doc)))
        print(f"        {'bắt được' if gate in caught[name][1] else 'LỌT':9} {name}: phải đỏ {gate}, đỏ {caught[name][1] or 'không mục nào'} ({time.time() - t1:.0f} s)", flush=True)
    clean = not {g for g in bad0 if g != "C7"}
    hit = all(gate in got for gate, got in caught.values())
    print(f"  C8  {'XANH' if clean and hit else 'ĐỎ  '}  lỗi cấy trên {row['key']} {row['side']} (chưa cấy: {'xanh' if clean else 'đỏ ' + str(sorted(bad0))}): {sum(1 for g, got in caught.values() if g in got)} bắt được,"
          f" {len(skip)} bỏ qua, {sum(1 for g, got in caught.values() if g not in got)} lọt", flush=True)
    ok = ok and clean and hit
    print(f"{'XANH' if ok else 'ĐỎ'} · {time.time() - t0:.0f} s", flush=True)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
