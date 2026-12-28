# -*- coding: utf-8 -*-
"""BỘ SHOP ĐIỆN của một tờ thiết kế: một tệp nhiều layout, dựng theo cách trình bày rút từ các bộ shop điện mẫu.

Thứ tự tờ (khối `electrical.shop` trong profile, sửa được):
  BIA                         bìa
  01  DANH MỤC BẢN VẼ
  02  KÝ HIỆU BẢN VẼ          hình ký hiệu, tên, số lượng của từng loại thiết bị trên tờ
  03  BẢNG MẠCH               mỗi mạch một dòng: tủ, hệ, số thiết bị, mét ống, dây đi trong ống
  04  BỐ TRÍ THIẾT BỊ         nền kiến trúc, lưới trục và kích thước trục, thiết bị, cao độ lắp nếu dự án khai, chuỗi kích thước định vị thiết bị theo hàng, cột khép vào mặt tường
  05  BỐ TRÍ THIẾT BỊ TRÊN TƯỜNG (DI-35, `wall_sheet`, khi có thiết bị gắn tường bám được mặt tường): chuỗi kích thước dọc tường qua tâm từng thiết bị, khung phóng to từng cụm
                              với mặt đứng thiết bị xếp theo cao độ `FFL + …`, nhãn ống đứng `PVC nxD20`, bong bóng số mặt cắt (electrical_wall.draw_plan)
  rồi theo từng hệ có mặt (chiếu sáng, cấp nguồn, điện nhẹ):
      PHÂN LINE               dây của thiết kế theo mạch, số mạch cạnh thiết bị
      ỐNG + KÉO DÂY           tuyến ống thi công (kiểu nét mang cỡ ống), hộp đấu nối là khối theo số nhánh, chuỗi kích thước dọc tuyến ống bám lưới trục, nhãn dây trên từng đoạn ống, bảng chú thích
      PHẦN 1…n                khi tờ lớn: cùng nội dung ở tỉ lệ lớn hơn, kèm mặt bằng vị trí khoanh phần đang xem
  MẶT CẮT n,m             (DI-24, `wall_sections`, cuối bộ) mỗi bức tường đủ thiết bị một hình: khung tường, mặt đứng thiết bị, ống thẳng đứng từ trần, nhãn dây có mũi dẫn,
                          bó ống khoanh elip, chuỗi kích thước ngang và cao độ; hai hình một tờ; cần `wall_sections.storey_mm` (electrical_wall.draw_sections)
  `route_sheets: "split"` (DI-28, như hai loại tờ của bộ cấp nguồn hầm mẫu): thay ỐNG + KÉO DÂY bằng TỜ ỐNG (tuyến kiểu nét cỡ ống, hộp đấu nối, chuỗi kích thước; không nhãn dây)
  và TỜ KÉO DÂY (cùng tuyến chép sang lớp dây kéo: nét trơn bề rộng 0 bo góc, nhãn cáp có mũi dẫn gãy một lần, nhãn về tủ; không kích thước), mỗi loại có tờ chia phần riêng.

Mỗi hệ có lớp dây, lớp ống, lớp số mạch, lớp nhãn, lớp kích thước riêng; mỗi tờ đóng băng lớp không thuộc nó ngay trong khung nhìn. Nền kiến trúc là nét
của các lớp không phải điện trong PDF thiết kế, gom vào một khối đặt trên lớp nền của mẫu.
  `model_layout: "shared"` (mặc định trong mã): MỘT Model cho mọi tờ, chỉ đóng băng lớp theo khung nhìn.
  `model_layout: "frames"` (DI-32, như bộ shop mẫu của nhà thầu): mỗi tờ có khung nhìn nhận MỘT BẢN CHÉP riêng của phần Model nó hiện (lớp bị đóng băng thì không
  chép), các bản xếp thành hàng `frames.per_row` bản, cách nhau `frames.gap_mm` giấy, mỗi bản có khung chữ nhật và tên tờ phía trên; nền kiến trúc vẫn là một khối
  chèn lại ở mỗi bản; bản gốc bỏ đi, trừ lớp không tờ nào hiện (giữ tại chỗ bản đầu). Khung nhìn vẫn đóng băng lớp như cũ (không đổi hình, cho chắc).
  `conduit_sizes.pattern` (DI-33): kiểu nét cỡ ống theo mm THẬT (bộ mẫu: bước 575, gạch 300, hở 75, chữ 50), `$PSLTSCALE` 0 nên Model và mọi tờ đều một cỡ.
  `routing` (DI-41, electrical_route): hình tuyến dựng lại theo mặt tường đọc từ PDF: không xuyên tường tuỳ tiện, chỗ xuyên vuông góc có ký hiệu ống lót, thiết bị gắn
  tường nhận ống từ phía phòng và có ký hiệu ống đi xuống, mạch đi cùng hướng đi chung tuyến (trục); mạch và thiết bị được nối giữ như dữ liệu bốc. `routing.on: false` tắt.

  shop_cfg()                              quy định bộ shop điện đang dùng
  background(page, cfg, limit_x)          nét nền kiến trúc của tờ PDF (điểm PDF)
  grid_axes(items, w, h)                  trục đứng, trục ngang đọc từ tên trục ở hai đầu
  wall_faces(page, cfg, limit_x)          mặt tường, cột trong nền: nét thẳng ngang hoặc dọc của các lớp nền khớp `background.walls`
  split_faces(segments, min_mm)           tách mặt tường thành (mặt đứng, mặt ngang) để tra nhanh
  circuit_groups(s, items, shop)          mạch thuộc hệ nào
  symbol_plan(items, shop, have, legend)  loại thiết bị nào dùng khối nào của thư viện khối CAD: mẫu tên > bảng ký hiệu của thư viện (.json kèm) > loại
  line_code(circuit)                      số mạch theo tủ: "DB-H-23/L8" -> "L8"
  conduit_runs(legs, tol, gap)            gộp các đoạn ống thẳng hàng, chạm nhau thành tuyến có các nút
  chain_marks(run, axes, min, reach)      các mốc của chuỗi kích thước dọc một tuyến: nút, trục cắt qua, hai trục ở hai đầu
  offset_mark(run, axes, min, reach)      kích thước định vị từ tuyến tới trục song song gần nhất
  device_marks(devices, faces, …)         chuỗi kích thước định vị thiết bị: theo hàng, theo cột, khép vào mặt tường gần nhất, ngắt ở tường ngăn (tờ bố trí thiết bị)
  place_chain(placed, hor, line, marks…)  chỗ đặt đường ghi để chuỗi không đè nhau; chuỗi trùng mốc với tuyến song song ở gần thì bỏ
  wire_label(codes, pattern)              nhãn dây của một đoạn ống theo các mạch đi trong ống
  conduit_size(n, cfg)                    cỡ ống của một đoạn theo số mạch đi chung (quy định `conduit_sizes`)
  node_ways(node, legs, tol)              hướng các nhánh ống đi ra khỏi một nút: tập con của {0, 90, 180, 270}
  block_arms(outline)                     hướng các nhánh của một khối hộp đấu nối
  junction_fit(dirs, info, arms)          khối hộp đấu nối và góc xoay cho một nút theo tệp .json kèm thư viện
  rounded(pts, radius)                    đỉnh (x, y, bulge) của tuyến bo góc trên tờ kéo dây
  tiles(extent, room_mm, scale, limit)    chia phần vẽ thành các phần vừa khung nhìn
  build(path, s, items, page_pt, head, opts, nen, axes)   dựng tệp .dxf, trả bảng kê tờ và số đo
"""
from __future__ import annotations

import math
import re
from collections import Counter
from pathlib import Path

from . import cad_shopdrawing_sheet as sheet
from .engines import PT_MM

ROLES = ("wire", "conduit", "num", "note", "dim")
EXTRA_ROLES = ("jbox", "wiring")                                        # DI-27/28: lớp khối hộp đấu nối, lớp tuyến trên tờ kéo dây; chỉ có khi profile khai trong `layers`


# ------------------------------------------------------------------ quy định
def shop_cfg(over: dict | None = None) -> dict:
    """Khối `electrical.shop` của profile đang dùng; `over` đè thêm (thiết lập `shop` của tờ trong cad-shop.json)."""
    from . import equipment
    from .config import _merge
    cfg = equipment.load_profile()["electrical"].get("shop")
    if not cfg:
        raise KeyError("profile chưa có khối 'electrical.shop' (cách dựng bộ shop điện)")
    return _merge(cfg, over) if over else cfg


def roles_of(shop: dict) -> tuple:
    """Các vai trò lớp của một hệ theo profile đang dùng: năm vai cũ và các vai thêm (hộp đấu nối, dây kéo) mà `layers` có khai."""
    return (*ROLES, *(r for r in EXTRA_ROLES if r in (shop.get("layers") or {})))


def layers_of(group: dict, shop: dict) -> dict:
    """{vai trò: tên lớp} của một hệ: dây, ống, số mạch, nhãn dây, kích thước; thêm hộp đấu nối, dây kéo khi profile khai."""
    return {role: shop["layers"][role].format(id=group["id"]) for role in roles_of(shop)}


def group_of_kind(kind: str, shop: dict) -> str | None:
    return next((g["id"] for g in shop["groups"] if kind in g["kinds"]), None)


def circuit_groups(s: dict, items: dict, shop: dict) -> dict:
    """{mã mạch: hệ}: hệ chiếm đa số trong các thiết bị của mạch. Mạch chỉ gồm thiết bị dùng chung (tủ) hoặc chưa có tên thì không thuộc hệ nào."""
    out = {}
    for c in s["circuits"]:
        votes = Counter(g for g in (group_of_kind(items[s["devices"][i]["g"]]["kind"], shop) for i in c["devices"]) if g)
        if votes:
            out[c["id"]] = votes.most_common(1)[0][0]
    return out


def symbol_plan(items: dict, shop: dict, have=None, legend: dict | None = None) -> dict:
    """{nhóm thiết bị: tên khối} theo khối `symbols` của quy định: mẫu tên trong `names` (so với tên ở bảng ký hiệu của tờ) thắng bảng ký hiệu của thư viện,
    bảng ký hiệu của thư viện thắng loại trong `kinds`.

    legend: {mô tả đã chuẩn hoá: tên khối} đọc từ tệp .json kèm thư viện (`sheet.legend_names`); tên thiết bị ở bảng ký hiệu của tờ tra bằng `sheet.legend_block`
    (khớp nguyên câu hoặc nằm trọn trong đúng một tên). have: tên các khối có trong thư viện; đưa vào thì chỉ giữ nhóm có khối thật. Tắt `symbols.on` thì không nhóm nào dùng khối.
    """
    sym = shop.get("symbols") or {}
    if not sym.get("on", True):
        return {}
    names, kinds, out = sym.get("names") or {}, sym.get("kinds") or {}, {}
    for g, it in items.items():
        name = it.get("name") or ""
        block = next((b for rule, b in names.items() if re.search(rule, name, re.I)), None) or (sheet.legend_block(legend, name) if legend else None) or kinds.get(it.get("kind"))
        if block and (have is None or block in have):
            out[g] = block
    return out


def line_code(circuit: dict) -> str:
    """Số mạch theo tủ cấp: "DB-H-23/L8" -> "L8". Mạch chưa tìm được tủ thì dùng mã mạch của tờ."""
    for panel in circuit.get("panels") or []:
        if "/" in panel and panel.rsplit("/", 1)[1].strip():
            return panel.rsplit("/", 1)[1].strip()
    return circuit["id"]


# ------------------------------------------------------------------ đọc thêm từ PDF thiết kế
def background(page, cfg: dict, limit_x: float = 1e9) -> list:
    """Nét nền kiến trúc: mọi nét của các lớp KHÔNG phải điện, bên trái khung tên, bỏ lớp khung tên và mây hiệu chỉnh. Trả [danh sách điểm PDF]."""
    from . import electrical as el
    names = [*cfg["layers"].values(), *(v for lane in cfg.get("lanes") or [] for v in (lane.get("layers") or {}).values())]
    elec = re.compile("|".join(f"(?:{v})" for v in names))
    skip = re.compile(cfg["shop"]["background"]["skip"], re.I)
    keep = lambda la: not elec.search(la) and not skip.search(la)
    return [s["pts"] for s in el.read_strokes(page, keep) if s["box"][2] < limit_x and len(s["pts"]) >= 2]


def grid_axes(items: list, w: float, h: float, skew: float = 0.02) -> tuple:
    """(trục đứng, trục ngang): {tên: (đầu 1, đầu 2)} theo điểm PDF, đọc từ tên trục đứng ở hai đầu đối diện. Bỏ cặp tên lệch quá `skew` so với phương của trục."""
    from . import arch
    ver, hor = arch.axes([(str(i[0]).strip(), (i[1], i[2], i[3], i[4])) for i in items], w, h)
    ver = {k: v for k, v in ver.items() if abs(v[0][0] - v[1][0]) <= skew * abs(v[0][1] - v[1][1])}
    hor = {k: v for k, v in hor.items() if abs(v[0][1] - v[1][1]) <= skew * abs(v[0][0] - v[1][0])}
    return ver, hor


def wall_faces(page, cfg: dict, limit_x: float = 1e9) -> list:
    """Mặt tường, cột trong nền kiến trúc: các đoạn thẳng ngang hoặc dọc của lớp nền có tên khớp `shop.background.walls`. Trả [(đầu, cuối)] theo điểm PDF.

    Tên lớp do đơn vị thiết kế đặt nên mẫu tên nằm trong profile; chưa khai thì trả danh sách rỗng và chuỗi kích thước chỉ bám lưới trục.
    """
    from . import electrical as el
    pattern = cfg["shop"]["background"].get("walls")
    if not pattern:
        return []
    names = re.compile(pattern, re.I)
    out = []
    for s in el.read_strokes(page, lambda la: bool(names.search(la))):
        if s["box"][2] >= limit_x:
            continue
        for a, b in zip(s["pts"], s["pts"][1:]):
            dx, dy = abs(a[0] - b[0]), abs(a[1] - b[1])
            if min(dx, dy) <= 0.3 < max(dx, dy):
                out.append(((a[0], a[1]), (b[0], b[1])))
    return out


def split_faces(segments: list, min_mm: float) -> tuple:
    """(mặt đứng, mặt ngang) từ các đoạn mặt tường theo mm: mặt đứng = [(x, y dưới, y trên)], mặt ngang = [(y, x trái, x phải)]; bỏ đoạn ngắn hơn `min_mm`."""
    ver, hor = [], []
    for a, b in segments:
        if math.dist(a, b) < min_mm:
            continue
        if abs(a[0] - b[0]) <= abs(a[1] - b[1]):
            ver.append(((a[0] + b[0]) / 2, min(a[1], b[1]), max(a[1], b[1])))
        else:
            hor.append(((a[1] + b[1]) / 2, min(a[0], b[0]), max(a[0], b[0])))
    return sorted(ver), sorted(hor)


# ------------------------------------------------------------------ đi dây: tuyến ống, nhãn dây, chuỗi kích thước
def conduit_runs(legs: list, tol: float = 10.0, gap: float = 20.0) -> tuple:
    """Gộp các đoạn ống thẳng hàng, chạm nhau thành TUYẾN, như cách nhà thầu vẽ một trục ống đi qua nhiều hộp nối.

    legs: [(đầu, cuối)] theo mm. Đoạn ngang, dọc nằm trên cùng một đường (lệch không quá `tol`) và hở nhau không quá `gap` thuộc một tuyến.
    Trả (tuyến, số đoạn xiên): tuyến = [{"hor": ngang?, "line": toạ độ đường, "lo", "hi", "nodes": [mốc dọc tuyến, tăng dần]}]. Đoạn xiên không vào tuyến nào.
    """
    rows, oblique = {}, 0
    for a, b in legs:
        dx, dy = abs(a[0] - b[0]), abs(a[1] - b[1])
        if dy <= tol < dx:
            rows.setdefault((True, round((a[1] + b[1]) / 2 / tol)), []).append((min(a[0], b[0]), max(a[0], b[0]), (a[1] + b[1]) / 2))
        elif dx <= tol < dy:
            rows.setdefault((False, round((a[0] + b[0]) / 2 / tol)), []).append((min(a[1], b[1]), max(a[1], b[1]), (a[0] + b[0]) / 2))
        elif dx > tol and dy > tol:
            oblique += 1
    runs = []
    for (hor, _), spans in sorted(rows.items()):
        spans.sort()
        cur = None
        for lo, hi, line in spans:
            if cur and lo <= cur["hi"] + gap:
                cur["hi"], cur["nodes"], cur["lines"] = max(cur["hi"], hi), cur["nodes"] | {lo, hi}, cur["lines"] + [line]
            else:
                cur = {"hor": hor, "lo": lo, "hi": hi, "nodes": {lo, hi}, "lines": [line]}
                runs.append(cur)
    for r in runs:
        r["line"], r["nodes"] = sum(r["lines"]) / len(r["lines"]), sorted(r["nodes"])
        del r["lines"]
    return runs, oblique


def _axis_at(axis: tuple, hor_run: bool, line: float) -> float:
    """Toạ độ của một trục vuông góc với tuyến, lấy tại đúng đường của tuyến (trục có thể hơi nghiêng)."""
    (x0, y0), (x1, y1) = axis
    if hor_run:                                                        # trục đứng: x tại y = line
        return x0 if abs(y1 - y0) < 1e-9 else x0 + (x1 - x0) * (line - y0) / (y1 - y0)
    return y0 if abs(x1 - x0) < 1e-9 else y0 + (y1 - y0) * (line - x0) / (x1 - x0)


def _faces_at(faces: tuple | None, vertical: bool, where: float, tol: float) -> list:
    """Vị trí các mặt tường đứng (hoặc ngang) có đi qua toạ độ `where` của phương kia, dung sai `tol`."""
    if not faces:
        return []
    return [pos for pos, lo, hi in (faces[0] if vertical else faces[1]) if lo - tol <= where <= hi + tol]


def chain_marks(run: dict, axes: tuple | None, min_mm: float, reach_mm: float, faces: tuple | None = None, wall_reach_mm: float = 0.0, tol: float = 50.0, cross_axes: bool = True) -> list:
    """Các mốc của chuỗi kích thước dọc một tuyến ống, tăng dần: [(toạ độ, là mốc cố định?)]. Mốc cố định là trục hoặc mặt tường.

    Gồm mọi nút của tuyến, mọi trục cắt ngang tuyến (khi `cross_axes`), và ở mỗi đầu một mốc cố định gần nhất: trục trong tầm `reach_mm` hoặc mặt tường
    vuông góc với tuyến trong tầm `wall_reach_mm` (`faces` = (mặt đứng, mặt ngang) từ `split_faces`). Chuỗi khép giữa hai trục thì tổng của nó bằng khoảng cách trục.
    Nút cách mốc đã giữ dưới `min_mm` thì bỏ; nút sát một mốc cố định thì giữ mốc cố định.
    `cross_axes=False` (khoá `chain_cross_axes` của profile): trục cắt ngang giữa tuyến KHÔNG là mốc, chuỗi chỉ đi qua nút và hai mốc đầu. Đo trên bộ shop
    chiếu sáng hầm mẫu (DI-19, 24/12/2026): nhà thầu không ngắt chuỗi ở trục giữa tuyến, 22 kích thước gốc bị lõi chia đôi vì mốc trục.
    """
    cross = sorted(_axis_at(a, run["hor"], run["line"]) for a in ((axes[0] if run["hor"] else axes[1]).values() if axes else []))
    walls = _faces_at(faces, run["hor"], run["line"], tol) if wall_reach_mm else []
    before = [x for x in cross if x <= run["lo"] + min_mm and run["lo"] - x <= reach_mm] + [x for x in walls if x <= run["lo"] + min_mm and run["lo"] - x <= wall_reach_mm]
    after = [x for x in cross if x >= run["hi"] - min_mm and x - run["hi"] <= reach_mm] + [x for x in walls if x >= run["hi"] - min_mm and x - run["hi"] <= wall_reach_mm]
    left, right = max(before, default=None), min(after, default=None)                # mốc cố định gần đầu tuyến nhất, dù là trục hay mặt tường
    lo, hi = left if left is not None else run["lo"], right if right is not None else run["hi"]
    fixed = sorted(({x for x in cross if lo - 1e-6 <= x <= hi + 1e-6} if cross_axes else set()) | {x for x in (left, right) if x is not None})
    marks = [(x, True) for x in fixed]
    for x in run["nodes"]:
        if lo <= x <= hi and all(abs(x - g) >= min_mm for g in fixed):
            marks.append((x, False))
    marks.sort()
    kept = []
    for x, is_fixed in marks:
        if kept and not is_fixed and x - kept[-1][0] < min_mm:
            continue
        if kept and is_fixed and not kept[-1][1] and x - kept[-1][0] < min_mm:
            kept.pop()
        if kept and is_fixed and kept[-1][1] and x - kept[-1][0] < min_mm:                 # hai mốc cố định sát nhau (trục nằm trong tường): giữ mốc đầu
            continue
        kept.append((x, is_fixed))
    return kept if len(kept) >= 2 else []


def offset_mark(run: dict, axes: tuple | None, min_mm: float, reach_mm: float, faces: tuple | None = None, wall_reach_mm: float = 0.0, tol: float = 50.0) -> tuple | None:
    """Kích thước định vị của tuyến: (toạ độ mốc song song gần nhất, toạ độ tuyến). Mốc là trục trong tầm `reach_mm` hoặc mặt tường song song đi qua đầu tuyến
    trong tầm `wall_reach_mm`. Không có mốc nào trong tầm, hoặc tuyến nằm sát mốc (dưới `min_mm`), thì trả None."""
    at = (run["lo"] + run["hi"]) / 2
    side = [v for v in (_axis_at(a, not run["hor"], at) for a in ((axes[1] if run["hor"] else axes[0]).values() if axes else [])) if abs(v - run["line"]) <= reach_mm]
    if wall_reach_mm:
        side += [v for v in _faces_at(faces, not run["hor"], run["lo"], tol) if abs(v - run["line"]) <= wall_reach_mm]
    near = min(side, key=lambda v: abs(v - run["line"]), default=None)
    if near is None or abs(near - run["line"]) < min_mm:
        return None
    return near, run["line"]


def device_marks(devices: list, faces: tuple | None, min_mm: float, reach_mm: float, row_mm: float, tol: float = 50.0, same: float = 30.0) -> list:
    """Chuỗi kích thước ĐỊNH VỊ THIẾT BỊ của tờ bố trí thiết bị, theo cách nhà thầu ghi trên ba bộ shop căn hộ mẫu (DI-23, 25/12/2026):
    thiết bị cùng HÀNG (toạ độ y lệch nhau không quá `row_mm`, gom theo quét) ghi một chuỗi ngang đi qua tâm từng thiết bị; thiết bị cùng CỘT ghi một
    chuỗi dọc; mỗi đầu chuỗi khép vào mặt tường vuông góc gần nhất cắt qua hàng (`faces` từ `split_faces`, tầm `reach_mm`, dung sai cắt `tol`).
    Mặt tường nằm GIỮA hai thiết bị của hàng là tường ngăn phòng: chuỗi ngắt ở đó, mỗi phòng một chuỗi khép vào hai mặt của phòng. Thiết bị đứng
    một mình không có mặt tường nào trong tầm thì không ghi (không sinh kích thước bừa). Hai chuỗi song song có cùng bộ mốc (từng mốc lệch không
    quá `same`) chỉ giữ chuỗi gặp trước: nhà thầu ghi một hàng đại diện cho các hàng giống nhau. Mốc sát nhau dưới `min_mm` gộp như `chain_marks`.

    devices: [(x, y)] tâm thiết bị theo mm. Trả [{"hor": ngang?, "line": toạ độ hàng (cột), "marks": [(toạ độ, là mặt tường?)], "n_dev": số thiết bị}],
    mốc tăng dần, mỗi chuỗi có ít nhất hai mốc. Không có `faces` thì chuỗi chỉ đi qua các thiết bị của hàng.
    """
    out = []
    for hor in (True, False):
        k = 1 if hor else 0                                            # toạ độ chung của một hàng (y) hoặc một cột (x)
        rows, cur = [], []
        for p in sorted(devices, key=lambda p: (p[k], p[1 - k])):
            if cur and p[k] - cur[-1][k] > row_mm:
                rows.append(cur)
                cur = []
            cur.append(p)
        if cur:
            rows.append(cur)
        for row in rows:
            line = sorted(p[k] for p in row)[len(row) // 2]            # trung vị: một thiết bị hơi lệch hàng không kéo đường đo đi
            xs = sorted({p[1 - k] for p in row})
            walls = sorted(_faces_at(faces, hor, line, tol))           # mặt tường vuông góc cắt qua hàng
            group = [xs[0]]
            for x in xs[1:] + [None]:
                if x is not None and not any(group[-1] < w < x for w in walls):
                    group.append(x)
                    continue
                run = {"hor": hor, "line": line, "lo": group[0], "hi": group[-1], "nodes": group}
                marks = chain_marks(run, None, min_mm, 0.0, faces, reach_mm, tol, cross_axes=False)
                if len(marks) >= 2 and not any(c["hor"] == hor and len(c["marks"]) == len(marks) and all(abs(a[0] - b[0]) <= same for a, b in zip(c["marks"], marks)) for c in out):
                    out.append({"hor": hor, "line": line, "marks": marks, "n_dev": sum(1 for _, fixed in marks if not fixed)})
                group = [x]
    return out


def place_chain(placed: list, hor: bool, line: float, marks: list, away: float, gap: float, same: float, first: float = 1.0, tiers: int = 3, strict: bool = False, cost=None) -> tuple | None | bool:
    """Chọn chỗ đặt đường ghi của một chuỗi kích thước để không đè chuỗi đã đặt: trả (phía, bậc), hoặc None khi chuỗi này thừa.

    placed: các chuỗi đã đặt [{"hor", "run", "pos", "lo", "hi", "marks"}], hàm tự thêm chuỗi mới vào. marks: toạ độ các mốc. away: khoảng lệch một bậc của đường ghi.
    Một chuỗi song song cách không quá `gap` đã có đủ mọi mốc của chuỗi này (từng mốc lệch không quá `same`) thì chuỗi này thừa và bị bỏ:
    hai tuyến sát nhau cùng mốc chỉ ghi một lần, kích thước định vị trùng một mắt của chuỗi bên cạnh không ghi lại.
    Còn lại thì thử lần lượt: phía `first` bậc 1 (+1 là trên hoặc trái), phía kia bậc 1, rồi bậc 2, bậc 3, lấy chỗ đầu tiên cách mọi đường ghi song song đang chồng khoảng đo ít nhất `gap`.
    `tiers` là số bậc thử tối đa (mặc định 3). Hết chỗ thì mặc định vẫn đặt ở chỗ thử đầu tiên (đè); `strict=True` thì không đặt và trả False, người gọi quyết định bỏ chuỗi.
    `cost` (mặc định None: giữ nguyên cách chọn cũ) là hàm `cost(phía, bậc) -> số`: mức vướng của chữ kích thước nếu đặt ở chỗ đó (0 là sạch). Có `cost` thì chỉ xét các chỗ đã qua phép thử
    đè đường ghi ở trên, lấy chỗ đầu tiên có mức 0; không chỗ nào sạch thì lấy chỗ có mức thấp nhất (hoà thì chỗ thử trước). Không đổi điều kiện hết chỗ (strict, trả False).
    """
    for q in placed:
        if q["hor"] == hor and abs(q["run"] - line) <= gap and all(any(abs(a - b) <= same for b in q["marks"]) for a in marks):
            return None
    choice, pos, best, found = (first, 1.0), None, None, False
    for side, tier in ((s, float(t)) for t in range(1, tiers + 1) for s in (first, -first)):
        at = line + away * tier * side if hor else line - away * tier * side
        if pos is None:
            pos = at
        if not any(q["hor"] == hor and abs(q["pos"] - at) < gap and q["lo"] < marks[-1] and q["hi"] > marks[0] for q in placed):
            if cost is None:
                choice, pos, found = (side, tier), at, True
                break
            worst = cost(side, tier)
            if best is None or worst < best[0]:
                best = (worst, side, tier, at)
            if worst <= 0:
                break
    if best is not None:
        choice, pos, found = (best[1], best[2]), best[3], True
    if not found and strict:
        return False
    placed.append({"hor": hor, "run": line, "pos": pos, "lo": marks[0], "hi": marks[-1], "marks": list(marks)})
    return choice


def wire_label(codes: list, pattern: str) -> str:
    """Nhãn dây của một đoạn ống: mỗi mạch đi trong ống một cụm theo `pattern`; cùng một mạch đi hai lượt thì ghi hệ số nhân. ["L1", "L4", "L4"] -> "(L1+N+E) 2x(L4+N+E)"."""
    count = Counter(codes)
    return " ".join((f"{n}x" if n > 1 else "") + pattern.format(line=code) for code, n in sorted(count.items()))


# ------------------------------------------------------------------ cỡ ống, hộp đấu nối (DI-27), tuyến bo góc của tờ kéo dây (DI-28)
def conduit_size(n_circuits: int, cfg: dict | None) -> str:
    """Cỡ ống của một đoạn theo số mạch đi chung trong đoạn (quy định `conduit_sizes`): luật có `min_circuits` lớn nhất mà không vượt số mạch thắng; không luật nào
    thì `default` (D20). Luật chọn D20/D25 của nhà thầu chưa đo được nên `rules` mặc định rỗng: mọi đoạn D20."""
    cfg = cfg or {}
    best = None
    for rule in cfg.get("rules") or []:
        least = rule.get("min_circuits", 0)
        if n_circuits >= least and (best is None or least > best.get("min_circuits", 0)):
            best = rule
    return str((best or {}).get("size") or cfg.get("default") or "D20")


def _cardinal(dx: float, dy: float) -> int:
    """Hướng chuẩn gần nhất của một vectơ: 0 đông, 90 bắc, 180 tây, 270 nam."""
    return int(round(math.degrees(math.atan2(dy, dx)) / 90.0) * 90) % 360


def node_ways(node: tuple, legs: list, tol: float = 20.0) -> set:
    """Hướng các nhánh ống đi ra khỏi một nút: tập con của {0, 90, 180, 270} (hướng chuẩn gần nhất), nhánh trùng hướng gộp một;
    đoạn đi thẳng xuyên qua nút (nút nằm trong lòng đoạn, cách tim không quá `tol`) cho hai nhánh đối nhau. legs: [(đầu, cuối)] theo mm."""
    dirs = set()
    for a, b in legs:
        length = math.dist(a, b)
        if length <= tol:
            continue
        if math.dist(a, node) <= tol:
            dirs.add(_cardinal(b[0] - a[0], b[1] - a[1]))
        elif math.dist(b, node) <= tol:
            dirs.add(_cardinal(a[0] - b[0], a[1] - b[1]))
        else:
            t = ((node[0] - a[0]) * (b[0] - a[0]) + (node[1] - a[1]) * (b[1] - a[1])) / (length * length)
            if 0 < t < 1 and math.dist(node, (a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1]))) <= tol:
                dirs |= {_cardinal(b[0] - a[0], b[1] - a[1]), _cardinal(a[0] - b[0], a[1] - b[1])}
    return dirs


def block_arms(outline: list, ratio: float = 0.8) -> set:
    """Hướng các nhánh của một khối hộp đấu nối, trong hệ toạ độ của khối (gốc khối là tâm hộp, như các khối rút từ bảng ký hiệu của nhà thầu): hướng chuẩn nào mà nét
    vươn xa từ `ratio` tầm vươn xa nhất trở lên là một nhánh. Khối tròn đều cho cả bốn hướng; khối không có nét cho tập rỗng."""
    pts = [p for q in outline for p in q]
    if not pts:
        return set()
    reach = {0: max(p[0] for p in pts), 90: max(p[1] for p in pts), 180: max(-p[0] for p in pts), 270: max(-p[1] for p in pts)}
    far = max(reach.values())
    return {d for d, r in reach.items() if far > 0 and r >= ratio * far}


def junction_fit(dirs: set, info: dict, arms: dict | None = None) -> tuple | None:
    """(tên khối, góc xoay) của hộp đấu nối cho một nút có các nhánh `dirs` (`node_ways`), theo `junction_ways` (tên khối -> số nhánh) và `junction_straight`
    (khối hai nhánh thẳng) của tệp .json kèm thư viện (`sheet.legend_info`). Hai nhánh đối nhau lấy khối thẳng, hai nhánh vuông góc lấy khối chữ L.
    arms = {tên khối: hướng các nhánh của khối} (`block_arms`): lấy khối đầu tiên xoay được (bội 90°) cho các nhánh trùng hướng tuyến; không khối nào xoay khớp
    thì khối đầu tiên đúng số nhánh, góc 0. Không khối nào đúng số nhánh thì None: nút giữ chấm tròn."""
    ways, straight = (info or {}).get("junction_ways") or {}, set((info or {}).get("junction_straight") or [])
    n = len(dirs)
    opposite = n == 2 and max(dirs) - min(dirs) == 180
    names = [name for name, w in ways.items() if w == n and (n != 2 or (name in straight) == opposite)]
    if not names:
        return None
    for name in names:
        have = (arms or {}).get(name)
        for rot in (0, 90, 180, 270) if have else ():
            if {(a + rot) % 360 for a in have} == set(dirs):
                return name, float(rot)
    return names[0], 0.0


def rounded(pts: list, radius: float) -> list:
    """Đỉnh (x, y, bulge) của đa tuyến đi qua `pts` với mọi chỗ đổi hướng bo cung bán kính `radius` (tuyến trên tờ kéo dây của nhà thầu: cung R100 mm thật ở 1:200).
    Đoạn kề góc ngắn thì bán kính thu lại cho tiếp điểm không quá nửa đoạn; đoạn thẳng hàng hoặc gập ngược không bo; bán kính 0 trả đỉnh gốc, bulge 0."""
    pts = [(p[0], p[1]) for i, p in enumerate(pts) if i == 0 or (p[0], p[1]) != (pts[i - 1][0], pts[i - 1][1])]
    out = [(pts[0][0], pts[0][1], 0.0)] if pts else []
    for i in range(1, len(pts) - 1):
        a, v, b = pts[i - 1], pts[i], pts[i + 1]
        la, lb = math.dist(a, v), math.dist(v, b)
        d1, d2 = ((v[0] - a[0]) / la, (v[1] - a[1]) / la), ((b[0] - v[0]) / lb, (b[1] - v[1]) / lb)
        cross, dot = d1[0] * d2[1] - d1[1] * d2[0], d1[0] * d2[0] + d1[1] * d2[1]
        turn = math.atan2(abs(cross), dot)
        t = min(radius * math.tan(turn / 2), la / 2, lb / 2) if radius > 0 and turn < math.radians(179) else 0.0
        if t <= 1e-9 or turn < math.radians(1):
            out.append((v[0], v[1], 0.0))
            continue
        out.append((v[0] - d1[0] * t, v[1] - d1[1] * t, math.tan(turn / 4) * (1 if cross > 0 else -1)))
        out.append((v[0] + d2[0] * t, v[1] + d2[1] * t, 0.0))
    if len(pts) > 1:
        out.append((pts[-1][0], pts[-1][1], 0.0))
    return out


# ------------------------------------------------------------------ chia phần
def tiles(extent: tuple, room_mm: tuple, scale: float, limit: int = 12) -> list:
    """Chia phần vẽ thành lưới các phần bằng nhau, mỗi phần vừa khung nhìn ở tỉ lệ `scale`. Trả [(x0, y0, x1, y1)] từ trái sang phải, trên xuống dưới; quá `limit` phần thì trả []."""
    w, h = extent[2] - extent[0], extent[3] - extent[1]
    nx, ny = max(1, math.ceil(w / (room_mm[0] * scale) - 1e-9)), max(1, math.ceil(h / (room_mm[1] * scale) - 1e-9))
    if nx * ny > limit:
        return []
    out = []
    for j in range(ny):
        for i in range(nx):
            out.append((extent[0] + i * w / nx, extent[3] - (j + 1) * h / ny, extent[0] + (i + 1) * w / nx, extent[3] - j * h / ny))
    return out


def detail_scale(scale: float, shop: dict, std: dict) -> float | None:
    """Tỉ lệ của các tờ chia phần: tỉ lệ chuẩn gần nhất không nhỏ hơn tỉ lệ tổng chia cho `detail_factor`. Tờ đã đủ lớn (<= detail_when_over) thì không chia phần."""
    if scale <= shop["detail_when_over"]:
        return None
    want = scale / shop["detail_factor"]
    return next((x for x in sorted(std["scales"]) if x >= want and x < scale), None)


# ------------------------------------------------------------------ dựng tệp
def _extent(rows: list) -> tuple | None:
    xs, ys = [p[0] for q in rows for p in q], [p[1] for q in rows for p in q]
    return (min(xs), min(ys), max(xs), max(ys)) if xs else None


def _angle(a: tuple, b: tuple) -> float:
    """Góc của đoạn, đưa về (-90, 90] để chữ không lộn ngược."""
    deg = math.degrees(math.atan2(b[1] - a[1], b[0] - a[0]))
    return deg - 180 if deg > 90 else deg + 180 if deg <= -90 else deg


def _segments(pts: list) -> list:
    return [(a, b) for a, b in zip(pts, pts[1:]) if a != b]


def _symbol(space, polys: list, at: tuple, size: float, attribs: dict) -> None:
    """Vẽ hình ký hiệu thu vào ô vuông cạnh `size` có tâm `at` (trục y của PDF hướng xuống nên lật lại)."""
    x0, y0, x1, y1 = _extent(polys)
    k = size / max(x1 - x0, y1 - y0, 1e-6)
    for q in polys[:80]:
        space.add_lwpolyline([(at[0] + (p[0] - (x0 + x1) / 2) * k, at[1] - (p[1] - (y0 + y1) / 2) * k) for p in q], dxfattribs=attribs)


def build(path: Path, s: dict, items: dict, page_pt: tuple, head: dict, opts: dict | None = None, nen: list | None = None, axes: tuple | None = None, walls: list | None = None) -> dict | None:
    """Dựng bộ shop điện của một tờ thành tệp .dxf nhiều layout. Tờ không có gì để vẽ thì không ghi tệp và trả None.

    s: kết quả bốc điện của tờ (thiết bị kèm `polys`, dây, mạch, tuyến thi công, về tủ), toạ độ điểm PDF. items: danh mục ký hiệu {nhóm: {kind, name…}}.
    page_pt: (rộng, cao) trang PDF. head: {no, title}. opts: thiết lập của tờ trong cad-shop.json. nen: nét nền kiến trúc. axes: (trục đứng, trục ngang).
    walls: mặt tường, cột [(đầu, cuối)] theo điểm PDF, làm mốc cho chuỗi kích thước.
    """
    from . import equipment
    opts = opts or {}
    cad = equipment.load_profile()["electrical"].get("cad") or {}
    std, shop = sheet.standard(opts.get("std")), shop_cfg(opts.get("shop"))
    table, of_kind, extra = cad.get("layers") or {}, cad.get("kind") or {}, cad.get("extra") or {}
    width, height = page_pt
    k = PT_MM * s["scale"]
    at = lambda p: (p[0] * k, (height - p[1]) * k)
    devs = [{"polys": [[at(p) for p in q] for q in d["polys"]], "kind": items[d["g"]]["kind"], "g": d["g"], "raw": d["polys"]} for d in s["devices"]]
    wires = [[at(p) for p in w["pts"]] for w in s["wires"]]
    routes = [{"pts": [at(p) for p in q["pts"]], "new": q["new"], "circuit": q.get("circuit")} for q in s["shop"]]
    homes = [{"pts": [at(p) for p in h["pts"]], **{key: h[key] for key in ("circuit", "to")}} for h in s["homes"]]
    # DI-41: dựng lại HÌNH tuyến theo mặt tường (electrical_route) trước khi tính khung bao: tuyến không xuyên tường tuỳ tiện, chỗ xuyên vuông góc, thiết bị gắn tường nhận
    # ống từ phía phòng, mạch đi cùng hướng đi chung tuyến; mạch và thiết bị được nối giữ nguyên. faces_all: mặt tường theo mm, dùng lại làm mốc kích thước khi wall_ties
    from . import electrical_route as route
    by_circuit = circuit_groups(s, items, shop)
    faces_all = split_faces([(at(a), at(b)) for a, b in walls or []], shop["wall_min_mm"])
    dev_info = [{"centre": ((b[0] + b[2]) / 2, (b[1] + b[3]) / 2), "box": b, "kind": d["kind"], "mount": (items.get(d["g"]) or {}).get("mount"), "size": max(b[2] - b[0], b[3] - b[1])}
                for d in devs if d["polys"] for b in [_extent(d["polys"])]]
    routes, homes, routing = route.reroute(routes, homes, faces_all, dev_info, shop, by_circuit.get)
    drawn = wires + [q["pts"] for q in routes] + [h["pts"] for h in homes] + [q for d in devs for q in d["polys"]]
    if not drawn:                                                      # tờ không đọc được thiết bị hay dây nào: không xuất bản shop rỗng, dọn tệp của lượt trước
        for old in (path, path.with_suffix(".dwg")):
            old.unlink(missing_ok=True)
        return None
    plan = sheet.fit((width * PT_MM, height * PT_MM), s["scale"], _extent(drawn), std, paper=opts.get("paper"), force_scale=opts.get("scale"))
    paper, overall, ext = plan["paper"], plan["scale"], plan["extent"]
    room = (sheet.view_box(paper, std)[2] - sheet.view_box(paper, std)[0], sheet.view_box(paper, std)[3] - sheet.view_box(paper, std)[1])
    fine = detail_scale(overall, shop, std) if shop.get("parts", True) else None
    parts = tiles(ext, room, fine, shop["max_parts"]) if fine else []
    if len(parts) < 2:
        fine, parts = None, []
    ann = fine or overall                                              # chữ, kích thước, chấm trong Model đọc ở tỉ lệ này

    doc = sheet.new_document(std)
    msp = doc.modelspace()
    on = lambda name, aci=8, weight=15: sheet.layer(doc, name, aci, weight, table)
    groups, circuits = {g["id"]: g for g in shop["groups"]}, {c["id"]: c for c in s["circuits"]}
    lay = {gid: layers_of(g, shop) for gid, g in groups.items()}
    color = lambda gid, role: (shop["colors"].get(gid) or {}).get(role, 7)
    stats = Counter()

    # nền kiến trúc: một khối trên lớp nền của mẫu
    bg = shop["background"]
    if nen and bg.get("on", True):
        blk = doc.blocks.new(bg["block"])
        for q in nen:
            blk.add_lwpolyline([at(p) for p in q], dxfattribs={"layer": "0"})
        msp.add_blockref(bg["block"], (0, 0), dxfattribs=on(bg["layer"], 8))
        stats["background"] = len(nen)

    # lưới trục: đường trục và đầu trục ở hai đầu
    if axes and shop.get("grid", True):
        grid, heads = std["layers"]["grid"], std["layers"]["grid_head"]
        block = shop["grid_head"][sheet.group_of(paper, std)]
        ltype = next((n for n in shop["grid_linetypes"] if n in doc.linetypes), "Continuous")
        for name in (grid, heads):                                     # lưới trục là nền tham chiếu: màu 8 như bộ shop mẫu (khoá grid_color), in mờ, không tranh với nét của hệ
            on(name, 234)
            doc.layers.get(name).color = shop.get("grid_color", 8)
        for name, (a, b) in sorted({**axes[0], **axes[1]}.items()):
            pa, pb = at(a), at(b)
            msp.add_line(pa, pb, dxfattribs={**on(grid, 234), "linetype": ltype, "ltscale": overall * shop["grid_ltscale"]})
            for p in (pa, pb):
                if block in doc.blocks:
                    msp.add_blockref(block, p, dxfattribs={**on(heads, 234), "xscale": overall, "yscale": overall}).add_auto_attribs({"X": name})
                else:
                    msp.add_circle(p, 4.0 * overall, dxfattribs=on(heads, 234))
                    sheet.add_note(doc, msp, name, (p[0] - 1.5 * overall, p[1] - 1.5 * overall), paper, overall, heads, std, role="mid", color=234)
            stats["axes"] += 1

    # thiết bị trên lớp chuẩn theo loại: loại có khối trong thư viện khối CAD thì CHÈN KHỐI, xoay và thu phóng cho trùng hình của bản thiết kế;
    # loại chưa có khối thì giữ nét vẽ lại từ bản thiết kế
    sym = shop.get("symbols") or {}
    library = sheet.symbol_library(sym)
    info = sheet.legend_info(library)                                  # tệp .json kèm thư viện: tên khối theo bảng ký hiệu, khối hộp đấu nối theo số nhánh; thư viện không có tệp thì {}
    sym_of = symbol_plan(items, shop, legend=info.get("names") or None)
    jcfg = shop.get("junction") or {}
    junction_ways = (info.get("junction_ways") or {}) if jcfg.get("on", True) else {}
    blocks = sheet.import_symbols(doc, library, [*sym_of.values(), *junction_ways])
    views = {name: sheet.symbol_views(blocks[name], sym.get("angles", 24)) for name in set(sym_of.values()) if name in blocks}   # 24 hướng của mỗi khối thiết bị tính một lần cho cả tờ
    shapes = {name: sheet.visible_outline(doc.blocks.get(name)) for name in junction_ways if name in blocks}                  # nét đang hiện của từng khối hộp đấu nối (khối động)
    arms = {name: block_arms(q) for name, q in shapes.items() if q}                                                            # hướng các nhánh của từng khối, tính một lần
    span = {name: max(b[2] - b[0], b[3] - b[1], 1e-6) for name, q in shapes.items() if q for b in [_extent(q)]}             # cạnh dài hộp bao của khối: thu về cỡ trên giấy
    worst = 0.0
    for d in devs:
        la = on(of_kind[d["kind"]], 7) if d["kind"] in of_kind else on(extra.get("unnamed", "LP-E-TB-CHUA-CO-TEN"), 8, 5)
        name = sym_of.get(d["g"])
        if name in views and d["polys"]:
            fit = sheet.symbol_fit(views[name], d["polys"])
            sheet.add_symbol(doc, msp, name, fit, la["layer"])
            worst = max(worst, fit["score"])
            stats["symbols"] += 1
            continue
        stats["traced"] += 1
        for q in d["polys"]:
            msp.add_lwpolyline(q, dxfattribs=la)

    # phân line: dây của thiết kế theo hệ của mạch; dây không thuộc mạch nào nằm ở lớp dây gốc
    wire_group = {i: by_circuit.get(c["id"]) for c in s["circuits"] for i in c["wires"]}
    for i, q in enumerate(wires):
        gid = wire_group.get(i)
        msp.add_lwpolyline(q, dxfattribs=on(lay[gid]["wire"], color(gid, "wire")) if gid else on(extra.get("wire", "LP-E-DAY-GOC"), 8, 5))
        stats[f"wire:{gid or '-'}"] += 1

    # số mạch cạnh từng thiết bị
    small = sheet.text_height(paper, "small", std) * ann
    for c in s["circuits"]:
        gid = by_circuit.get(c["id"])
        if not gid:
            continue
        code = line_code(c)
        for i in c["devices"]:
            x0, y0, x1, y1 = _extent(devs[i]["polys"])
            sheet.add_note(doc, msp, code, (x1 + .3 * small, y1 + .3 * small), paper, ann, lay[gid]["num"], std, color=color(gid, "num"))
            stats["numbers"] += 1

    # ống + kéo dây: tuyến thi công bề rộng 0 mang kiểu nét cỡ ống (DI-27a), hộp đấu nối là khối theo số nhánh (DI-27b), nhãn dây theo mạch đi trong ống, chuỗi kích thước
    # dọc tuyến ống bám lưới trục; route_sheets "split" (DI-28): nhãn có mũi dẫn, tuyến chép sang lớp dây kéo bo góc cho TỜ KÉO DÂY
    split = shop.get("route_sheets", "merged") == "split" and "wiring" in shop["layers"]
    csz = shop.get("conduit_sizes") or {}
    typed = csz.get("on", True)                                        # tắt: nét liền có bề rộng như trước, không kiểu nét
    pattern = (csz.get("pattern") or None) if typed else None          # DI-33: kiểu nét theo mm THẬT của bộ mẫu (bước 575, chữ 50); None thì theo mm giấy như trước
    if pattern:
        doc.header["$PSLTSCALE"] = 0                                   # nét tính theo đơn vị Model trong mọi khung nhìn: lưới trục (ltscale = tỉ lệ × grid_ltscale) cũng hiện đúng nét tim
    ltscale = sheet.linetype_scale(doc, ann, pattern)
    wcfg = shop.get("wiring") or {}
    fillet = wcfg.get("fillet_mm", 0.5) * ann
    wcolor = lambda gid: (shop["colors"].get(gid) or {}).get("wiring") or color(gid, "conduit")
    nodes, seen_label, legs, branches, owners = {}, set(), {gid: [] for gid in groups}, {gid: [] for gid in groups}, {}
    snap = lambda p, step: (round(p[0] / step), round(p[1] / step))
    leg_key = lambda a, b: tuple(sorted((snap(a, 10), snap(b, 10))))
    dedupe = lambda pts: [p for i, p in enumerate(pts) if i == 0 or p != pts[i - 1]]
    for q in routes:                                                   # mạch nào đi trong đoạn ống nào (đoạn trùng nhau của nhiều mạch là một ống chung)
        if not q["new"] and by_circuit.get(q["circuit"]):
            for a, b in _segments(q["pts"]):
                owners.setdefault((by_circuit[q["circuit"]], leg_key(a, b)), []).append(line_code(circuits[q["circuit"]]))

    def conduit(pts: list, gid: str, sizes: list, wide: bool = True) -> int:
        """Một tuyến ống của hệ `gid` theo các đỉnh `pts` (đã bỏ điểm trùng), `sizes` là cỡ ống của từng đoạn: mỗi dải đoạn liền nhau cùng cỡ là một đa tuyến bề rộng 0
        mang kiểu nét cỡ đó; tắt kiểu nét thì một đa tuyến như trước (nét liền có bề rộng khi `wide`, tuyến về tủ không bề rộng). Trả số đa tuyến đã vẽ."""
        attribs = on(lay[gid]["conduit"], color(gid, "conduit"), shop["conduit_weight"])
        if not typed or len(pts) < 2:
            msp.add_lwpolyline(pts, dxfattribs={**attribs, "const_width": shop.get("conduit_width_mm", 0.35) * ann} if wide else attribs)   # bề rộng nét trên giấy: bảng nét in đặt nét theo màu nên phải dùng bề rộng của đa tuyến
            return 1
        n, start = 0, 0
        for i in range(1, len(sizes) + 1):
            if i == len(sizes) or sizes[i] != sizes[start]:
                msp.add_lwpolyline(pts[start:i + 1], dxfattribs={**attribs, "const_width": 0.0, "linetype": sheet.conduit_linetype(doc, sizes[start], std, pattern), "ltscale": ltscale,
                                                                 "flags": 128})          # plinegen: nét chạy liền qua các đỉnh; AutoCAD vẽ liền cả đa tuyến ngắn hơn một bước nét (575 mm thật)
                stats[f"size:{sizes[start]}"] += 1
                n, start = n + 1, i
        return n

    def label(gid: str, a: tuple, b: tuple, text: str) -> None:
        """Nhãn của một đoạn ống. Chế độ gộp: chữ cạnh đoạn, xoay theo đoạn hoặc nằm ngang (`label_rotate`). Chế độ tách (tờ kéo dây): chữ nằm ngang trên kệ của một
        mũi dẫn gãy một lần, đầu mũi chạm giữa đoạn, đi lên khỏi đoạn ngang (hoặc chếch 45° lên phải khỏi đoạn dọc, để kệ ngang vẫn là một chỗ gãy) rồi kệ chữ sang phải,
        như mũi dẫn của bộ cấp nguồn hầm mẫu."""
        mid, leg_rot = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2), _angle(a, b)
        nx, ny = -math.sin(math.radians(leg_rot)), math.cos(math.radians(leg_rot))
        wide = sheet.text_width(text, small, std)
        if split:
            if ny < -1e-9 or (abs(ny) <= 1e-9 and nx < 0):
                nx, ny = -nx, -ny
            rise, up = wcfg.get("leader_mm", 4.0) * ann, math.hypot(nx, ny + 1.0)
            elbow = (mid[0] + nx / up * rise, mid[1] + (ny + 1.0) / up * rise)
            sheet.add_leader(doc, msp, mid, elbow, (elbow[0] + wide + small, elbow[1]), paper, ann, lay[gid]["note"], std, color(gid, "note"))
            sheet.add_note(doc, msp, text, (elbow[0] + .5 * small, elbow[1] + .3 * small), paper, ann, lay[gid]["note"], std, color=color(gid, "note"))
            stats["leaders"] += 1
            return
        if shop.get("label_rotate", True) or abs(leg_rot) < 45:               # chữ xoay theo đoạn ống, hoặc đoạn gần nằm ngang: đặt song song cạnh đoạn
            rot = leg_rot if shop.get("label_rotate", True) else 0.0
            base = (mid[0] - wide / 2 * math.cos(math.radians(rot)) - nx * 1.6 * small, mid[1] - wide / 2 * math.sin(math.radians(rot)) - ny * 1.6 * small)
        else:                                                                  # nhà thầu giữ chữ nằm ngang cả trên ống dọc (đo trên bộ cấp nguồn hầm mẫu: 129 nhãn, 100 % xoay 0°): đặt bên cạnh ống, cách tim 1,6 cỡ chữ
            rot = 0.0
            base = (mid[0] + 1.6 * small if nx < 0 else mid[0] - 1.6 * small - wide, mid[1] - small / 2)
        sheet.add_note(doc, msp, text, base, paper, ann, lay[gid]["note"], std, rotation=rot, color=color(gid, "note"))

    for q in routes:
        gid = by_circuit.get(q["circuit"])
        if q["new"] or not gid:
            msp.add_lwpolyline(q["pts"], dxfattribs=on(extra.get("new", "LP-E-DE-XUAT-NOI"), 6, 5) if q["new"] else on(cad.get("route", "NTC-E-CONDUIT"), 5))
            stats["route:-"] += 1
            continue
        pts = dedupe(q["pts"])
        segs = list(zip(pts, pts[1:]))
        stats[f"route:{gid}"] += conduit(pts, gid, [conduit_size(len(owners.get((gid, leg_key(a, b)), ())), csz) for a, b in segs])
        if split:
            msp.add_lwpolyline(rounded(pts, fillet), format="xyb", dxfattribs={**on(lay[gid]["wiring"], wcolor(gid)), "const_width": 0.0})
            stats[f"wiring:{gid}"] += 1
        for p in (pts[0], pts[-1]):
            nodes.setdefault(snap(p, 20), (p, gid))
        for a, b in segs:
            key = (gid, leg_key(a, b))
            if key in seen_label:
                continue
            seen_label.add(key)
            legs[gid].append((a, b))
            if math.dist(a, b) >= shop["label_min_mm"]:
                label(gid, a, b, wire_label(owners[key], groups[gid]["wire"]))
                stats["labels"] += 1
    mm_axes = ({n_: (at(a), at(b)) for n_, (a, b) in axes[0].items()}, {n_: (at(a), at(b)) for n_, (a, b) in axes[1].items()}) if axes else None
    away, dim_gap = std["dim"]["line_offset_mm"] * ann, shop.get("dim_gap_mm", 6.0) * ann
    dim_colors = shop.get("dim_colors") or None                        # màu riêng của đường kích thước, đường gióng, chữ kích thước (bộ shop mẫu: 9, 9, 31)
    faces = faces_all if shop.get("wall_ties", True) else ([], [])
    wall_reach, wall_tol = (shop["wall_reach_mm"] if faces[0] or faces[1] else 0.0), shop.get("wall_tol_mm", 50.0)
    stats["wall_faces"] = len(faces[0]) + len(faces[1])
    least_run = shop.get("chain_min_run_mm", 0.0)                      # tuyến ngắn hơn mức này không có chuỗi: nhà thầu không ghi kích thước cho đoạn rẽ ngắn tới thiết bị
    for gid in groups:
        runs, oblique = conduit_runs(legs[gid], shop["run_tol_mm"], shop["run_gap_mm"])
        stats[f"runs:{gid}"], stats[f"oblique:{gid}"] = len(runs), oblique
        placed = []                                                    # đường ghi đã đặt của hệ này, để kích thước sau không đè lên, không ghi lại
        for run in runs:                                               # lượt một: chuỗi dọc từng tuyến
            if run["hi"] - run["lo"] < least_run:
                stats[f"short:{gid}"] += 1
                continue
            marks = chain_marks(run, mm_axes, shop["dim_min_mm"], shop["grid_reach_mm"], faces, wall_reach, wall_tol, shop.get("chain_cross_axes", True))
            spot = place_chain(placed, run["hor"], run["line"], [x for x, _ in marks], away, dim_gap, shop["run_gap_mm"]) if marks else None
            if marks and spot is None:
                stats[f"merged:{gid}"] += 1                            # tuyến song song ở gần đã ghi đúng chuỗi này
            if spot:
                stats[f"dims:{gid}"] += sheet.add_chain(doc, msp, [x for x, _ in marks], run["hor"], run["line"], paper, ann, lay[gid]["dim"], std, color(gid, "dim"), side=spot[0], tier=spot[1], colors=dim_colors)
                stats[f"tied:{gid}"] += sum(1 for _, is_axis in (marks[0], marks[-1]) if is_axis)
        for run in runs:                                               # lượt hai: mỗi tuyến dài một kích thước định vị vuông góc, đặt ở đầu tuyến, bỏ nếu một chuỗi sát bên đã ghi đúng khoảng đó
            off = offset_mark(run, mm_axes, shop["dim_min_mm"], shop["grid_reach_mm"], faces, wall_reach, wall_tol) if run["hi"] - run["lo"] >= shop["offset_min_run_mm"] else None
            spot = place_chain(placed, not run["hor"], run["lo"], sorted(off), away, dim_gap, shop["run_gap_mm"], first=1.0 if run["hor"] else -1.0) if off else None
            if off and spot is None:
                stats[f"merged:{gid}"] += 1
            if spot:
                stats[f"dims:{gid}"] += sheet.add_chain(doc, msp, sorted(off), not run["hor"], run["lo"], paper, ann, lay[gid]["dim"], std, color(gid, "dim"), side=spot[0], tier=spot[1], colors=dim_colors)
                stats[f"offsets:{gid}"] += 1

    # kích thước định vị thiết bị trên tờ BỐ TRÍ THIẾT BỊ (DI-23): chuỗi theo hàng, cột thiết bị khép vào mặt tường, trên lớp riêng chỉ hiện ở tờ thiết bị;
    # đường ghi của tờ này không vướng chuỗi của các tờ ống nên có danh sách đã đặt riêng
    dev_cfg = shop.get("device_dims") or {}
    dev_layer = dev_cfg.get("layer") if dev_cfg.get("on") else None
    if dev_layer:
        centres = [((b[0] + b[2]) / 2, (b[1] + b[3]) / 2) for d in devs if d["kind"] in (dev_cfg.get("kinds") or []) and d["polys"] for b in [_extent(d["polys"])]]
        placed_dev, dev_same = [], dev_cfg.get("same_mm", 30.0)
        for ch in device_marks(centres, faces, dev_cfg["min_mm"], dev_cfg["reach_mm"], dev_cfg["row_mm"], wall_tol, dev_same):
            xs = [x for x, _ in ch["marks"]]
            spot = place_chain(placed_dev, ch["hor"], ch["line"], xs, away, dim_gap, dev_same)
            if spot:
                stats["device_dims"] += sheet.add_chain(doc, msp, xs, ch["hor"], ch["line"], paper, ann, dev_layer, std, dev_cfg.get("color", 111), side=spot[0], tier=spot[1], colors=dim_colors)
                stats["device_chains"] += 1

    # kích thước lưới trục: chuỗi giữa các trục và kích thước tổng, ở phía đầu trục
    if mm_axes and shop.get("grid_dims", True):
        inset = shop["grid_dim_inset_mm"] * overall
        for hor, table in ((True, mm_axes[0]), (False, mm_axes[1])):   # trục đứng cho chuỗi ngang, trục ngang cho chuỗi dọc
            if len(table) < 2:
                continue
            ends = [max(a, b, key=lambda p: p[1 if hor else 0]) for a, b in table.values()]                # đầu trên của trục đứng, đầu phải của trục ngang
            line = min(p[1 if hor else 0] for p in ends) - inset
            marks = sorted(_axis_at(a, hor, line) for a in table.values())
            stats["grid_dims"] += sheet.add_chain(doc, msp, marks, hor, line, paper, overall, shop["grid_dim_layer"], std, 111, side=-1.0 if hor else 1.0, tier=.6, colors=dim_colors)
            if len(marks) > 2:
                stats["grid_dims"] += sheet.add_chain(doc, msp, [marks[0], marks[-1]], hor, line, paper, overall, shop["grid_dim_layer"], std, 111, side=1.0 if hor else -1.0, tier=.6, colors=dim_colors)

    # thiết bị trên tường (DI-35): chuỗi kích thước dọc tường, khung phóng to cụm với `FFL + …`, nhãn ống đứng, bong bóng mặt cắt; mặt cắt tường (DI-24) vẽ ở phần tờ
    from types import SimpleNamespace

    from . import electrical_wall as wall
    wall_cfg, sec_cfg = shop.get("wall_sheet") or {}, shop.get("wall_sections") or {}
    wall_ctx = SimpleNamespace(doc=doc, msp=msp, on=on, std=std, paper=paper, ann=ann, overall=overall, small=small, shop=shop, items=items, devs=devs, s=s, faces=faces, tol=wall_tol,
                               dim_colors=dim_colors, csz=csz, pattern=pattern, typed=typed, routes=routes, by_circuit=by_circuit, owners=owners, leg_key=leg_key, extent=_extent,
                               line_code=line_code, group_of=lambda kd: group_of_kind(kd, shop))
    wall_plan = wall.prepare(wall_ctx) if wall_cfg.get("on") and wall_cfg.get("layers") else None
    wall_on = bool(wall_plan and wall_plan["walls"])
    wall_stats = wall.draw_plan(wall_ctx, wall_plan) if wall_on else {}
    if wall_on:
        stats["heights"] = wall_stats.get("heights", 0)                # cao độ ghi theo cụm trên tờ thiết bị trên tường, không lặp cạnh từng thiết bị
        for la in (sec_cfg.get("layers") or {}).values() if wall_plan["sections"] else ():     # lớp mặt cắt phải có trước khi dựng khung nhìn các tờ khác: đóng băng chỉ nhận lớp đã có
            on(la, sec_cfg.get("color", 7))

    # cao độ lắp của thiết bị gắn tường, khi dự án khai trong `heights` và không có tờ thiết bị trên tường
    for d in devs if not wall_on else ():
        mm = (shop.get("heights") or {}).get(d["kind"])
        if mm is not None:
            x0, y0, x1, y1 = _extent(d["polys"])
            sheet.add_note(doc, msp, shop["height_label"].format(mm=f"{mm:g}"), (x1 + .3 * small, y0 - 1.2 * small), paper, ann, std["layers"]["text"], std)
            stats["heights"] += 1

    # tuyến về tủ: ống của hệ (kiểu nét cỡ ống mặc định), kèm tên mạch và tủ; chế độ tách: thêm bản chép bo góc trên lớp dây kéo và nhãn `wiring.home_label` có mũi dẫn
    for h in homes:
        gid = by_circuit.get(h["circuit"])
        pts = dedupe(h["pts"])
        if not gid:
            msp.add_lwpolyline(pts, dxfattribs=on(cad.get("route", "NTC-E-CONDUIT"), 5))
            sheet.add_note(doc, msp, f"{h['circuit']} · {h['to']}", pts[0], paper, ann, cad.get("text", "NTC-ANNO-TEXT"), std)
            stats["homes"] += 1
            continue
        segs = list(zip(pts, pts[1:]))
        conduit(pts, gid, [conduit_size(0, csz) for _ in segs], wide=False)
        branches[gid] += segs
        if split:
            msp.add_lwpolyline(rounded(pts, fillet), format="xyb", dxfattribs={**on(lay[gid]["wiring"], wcolor(gid)), "const_width": 0.0})
            stats[f"wiring:{gid}"] += 1
            code = line_code(circuits[h["circuit"]]) if h["circuit"] in circuits else h["circuit"]
            a, b = max(segs, key=lambda s_: math.dist(*s_)) if segs else (pts[0], pts[0])
            label(gid, a, b, wcfg.get("home_label", "TỚI {to}/{line}").format(to=h["to"], line=code))
        else:
            sheet.add_note(doc, msp, f"{h['circuit']} · {h['to']}", pts[0], paper, ann, lay[gid]["note"], std)
        stats["homes"] += 1

    # DI-41: ký hiệu XUYÊN TƯỜNG (ống lót) ở mỗi chỗ tuyến xuyên tường vuông góc, ký hiệu ỐNG ĐI XUỐNG ở thiết bị gắn tường có ống chạm (bảng ký hiệu của bộ hầm mẫu: hai vòng
    # tròn nhỏ cạnh nhau; thư viện có khối `routing.drop.block` thì chèn khối), trên lớp hộp đấu nối của hệ (tờ ống và tờ kéo dây đều hiện, tờ khác ẩn); không có lớp đó thì bỏ, đếm skipped
    rcfg = route.cfg_of(shop)
    jcolor0 = (shop.get("junction") or {}).get("color", 6)
    drop_block = rcfg["drop"].get("block") if rcfg["drop"].get("on", True) else None
    if drop_block and drop_block not in blocks:
        blocks.update(sheet.import_symbols(doc, library, [drop_block]))
    drop_shape = "block" if drop_block and drop_block in blocks else "two_circles"
    if routing["on"] and not routing["skipped"]:
        for c in routing["sleeves"] if rcfg["sleeve"].get("on", True) else ():
            la = lay[c["gid"]].get("jbox")
            if not la:
                stats["sleeves_skipped"] += 1
                continue
            u, n_, p = c["dir"], (-c["dir"][1], c["dir"][0]), c["pt"]
            hl, hw = c["thick"] / 2 + rcfg["sleeve"].get("extend_mm", 1.0) * ann, rcfg["sleeve"].get("width_mm", 1.5) / 2 * ann
            msp.add_lwpolyline([(p[0] + sx * u[0] * hl + sy * n_[0] * hw, p[1] + sx * u[1] * hl + sy * n_[1] * hw) for sx, sy in ((1, 1), (-1, 1), (-1, -1), (1, -1))], close=True, dxfattribs=on(la, jcolor0))
            stats["sleeves"] += 1
        for d in routing["drops"] if rcfg["drop"].get("on", True) else ():
            la = lay[d["gid"]].get("jbox") if d["gid"] in lay else None
            if not la:
                stats["drops_skipped"] += 1
                continue
            u, r = d["dir"], rcfg["drop"].get("size_mm", 1.5) / 2 * ann
            p = (d["centre"][0] + u[0] * rcfg["drop"].get("offset_mm", 2.0) * ann, d["centre"][1] + u[1] * rcfg["drop"].get("offset_mm", 2.0) * ann)
            if drop_shape == "block":
                bx = _extent(blocks[drop_block])
                kk = 2 * r / max(bx[2] - bx[0], bx[3] - bx[1], 1e-6)
                msp.add_blockref(drop_block, (p[0] - (bx[0] + bx[2]) / 2 * kk, p[1] - (bx[1] + bx[3]) / 2 * kk), dxfattribs={**on(la, jcolor0), "xscale": kk, "yscale": kk})
            else:
                for sgn in (-1, 1):                                    # hai vòng tròn tiếp xúc, xếp ngang qua tim ống, tâm cặp nằm trên ống cách thiết bị offset_mm giấy
                    msp.add_circle((p[0] - sgn * u[1] * r, p[1] + sgn * u[0] * r), r, dxfattribs=on(la, jcolor0))
            stats["drops"] += 1

    # hộp đấu nối ở mỗi nút của tuyến (hai đầu mỗi tuyến, gộp theo lưới 20 mm): khối của thư viện theo số nhánh đi ra khỏi nút (hai nhánh: thẳng hay chữ L), xoay bội 90°
    # cho nhánh trùng hướng tuyến, cỡ `junction.size_mm` trên giấy nhân tỉ lệ đọc, trên lớp hộp đấu nối của hệ; không có khối cho số nhánh đó thì giữ chấm tròn như trước
    jsize, jcolor, jtol = jcfg.get("size_mm", 3.0) * ann, jcfg.get("color", 6), jcfg.get("tol_mm", 20.0)
    for p, gid in nodes.values():
        pick = junction_fit(node_ways(p, legs[gid] + branches[gid], jtol), info, arms) if junction_ways and "jbox" in lay[gid] else None
        if pick and pick[0] in span:
            msp.add_blockref(pick[0], p, dxfattribs={**on(lay[gid]["jbox"], jcolor), "rotation": pick[1], "xscale": jsize / span[pick[0]], "yscale": jsize / span[pick[0]]})
            stats["junctions"] += 1
        else:
            sheet.add_dot(doc, msp, p, shop["dot_mm"] * ann, lay[gid]["conduit"], color(gid, "conduit"))
            stats["dots"] += 1

    # ---------------- các tờ
    present = [gid for gid in groups if any(group_of_kind(d["kind"], shop) == gid for d in devs) or stats[f"wire:{gid}"] or stats[f"route:{gid}"]]
    roles = roles_of(shop)
    every = {role: [lay[gid][role] for gid in groups] for role in roles}
    all_roles = [x for role in roles for x in every[role]]
    device_layers = {gid: {of_kind[kd] for kd in groups[gid]["kinds"] if kd in of_kind} for gid in groups}
    loose = [extra.get("wire", "LP-E-DAY-GOC"), extra.get("new", "LP-E-DE-XUAT-NOI"), cad.get("route", "NTC-E-CONDUIT")]
    wall_layers = [*(wall_cfg.get("layers") or {}).values(), *(sec_cfg.get("layers") or {}).values()]     # lớp của tờ thiết bị trên tường và tờ mặt cắt: mọi tờ khác ẩn
    titles, design = shop["titles"], str(head.get("title", "")).split(" / ")[0].strip()
    no, rows, n = opts.get("no") or head.get("no", ""), [], [0]
    base_head = {"rev": opts.get("rev"), "date": opts.get("date", ""), "title_block": opts.get("title_block")}
    notes = opts.get("notes") if opts.get("notes") is not None else [x.format(no=head.get("no", "")) for x in cad.get("notes") or []]
    hide = lambda *names: tuple(dict.fromkeys(x for x in names if x))

    # DI-32 model_layout "frames": mỗi tờ có khung nhìn nhận một BẢN CHÉP riêng của những đối tượng nó hiện (lớp đóng băng thì không chép), như bộ shop mẫu của nhà thầu
    # (mỗi tờ nhìn một bản chép đặt cạnh nhau trong Model). Ô của một bản phải chứa cả khung bao mọi thứ đã vẽ (cộng lề) lẫn khung nhìn của tờ tổng (cộng dải tên tờ ở trên),
    # bản sau cách bản trước một ô cộng khe; bản đầu (tờ thiết bị) nằm đúng chỗ bản gốc nên mặt bằng vị trí không phải dời. Bản gốc bỏ đi ở cuối (xem `drop_home`).
    layout_mode = shop.get("model_layout") or "shared"
    framed = layout_mode == "frames"
    fcfg = shop.get("frames") or {}
    frame_layer, frame_color = (fcfg.get("layer") or "LP-KHUNG-BAN") if framed else None, int(fcfg.get("color", 8))
    home, shown, rect0, cell0, pitch, per_row, title_h = [], set(), None, None, (0.0, 0.0), 1, 0.0
    if framed:
        from ezdxf import bbox as _bbox
        on(frame_layer, frame_color)
        home = list(msp)                                               # bản gốc: mọi đối tượng đã vẽ tới đây
        box_all = _bbox.extents(home, fast=True)
        margin, title_h = fcfg.get("margin_mm", 10.0) * overall, fcfg.get("title_mm", 10.0) * overall
        rect0 = (box_all.extmin.x - margin, box_all.extmin.y - margin, box_all.extmax.x + margin, box_all.extmax.y + margin)
        cx, cy, win = (ext[0] + ext[2]) / 2, (ext[1] + ext[3]) / 2, (room[0] * overall / 2, room[1] * overall / 2)
        cell0 = (min(rect0[0], cx - win[0]), min(rect0[1], cy - win[1]), max(rect0[2], cx + win[0]), max(rect0[3], cy + win[1]) + 3.5 * title_h)
        gap = fcfg.get("gap_mm", 30.0) * overall
        pitch, per_row = (cell0[2] - cell0[0] + gap, cell0[3] - cell0[1] + gap), max(1, int(fcfg.get("per_row", 4)))
    moved = lambda quad, shift: [round(v + shift[j % 2], 1) for j, v in enumerate(quad)]

    def slot_shift() -> tuple:
        """Độ dời của ô kế tiếp trong Model (hàng `per_row` ô), và tính ô đó là đã dùng."""
        i = stats["frames"]
        stats["frames"] += 1
        return ((i % per_row) * pitch[0], -(i // per_row) * pitch[1])

    def frame_box(shift: tuple, name: str, title: str) -> None:
        """Khung chữ nhật và tên tờ (tối đa hai dòng) phía trên khung của một ô."""
        x0, y0, x1, y1 = moved(rect0, shift)
        msp.add_lwpolyline([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], close=True, dxfattribs=on(frame_layer, frame_color))
        caption = sheet._wrap(f"{name} · {title}".upper(), x1 - x0, title_h, std)
        if len(caption) > 2:
            caption = caption[:1] + [" ".join(caption[1:])]
        for j, line in enumerate(reversed(caption)):                   # dòng cuối sát khung, dòng đầu ở trên
            msp.add_text(line, height=title_h, dxfattribs={**on(frame_layer, frame_color), **sheet.text_attribs(doc, paper, "small", std)}).set_placement((x0, y1 + (0.5 + 1.5 * j) * title_h))

    def frame_copy(name: str, title: str, frozen: tuple) -> tuple:
        """Bản chép của một tờ: đối tượng của bản gốc không nằm trên lớp đóng băng, dời sang ô kế tiếp; khung chữ nhật và tên tờ phía trên khung. Trả độ dời."""
        shift = slot_shift()
        hidden = set(frozen)
        for e in home:
            if e.dxf.layer in hidden:
                continue
            c = e.copy()
            msp.add_entity(c)
            if shift != (0.0, 0.0):
                c.translate(shift[0], shift[1], 0)
            shown.add(e.dxf.layer)
        frame_box(shift, name, title)
        return shift

    def drop_home() -> None:
        """Bỏ bản gốc sau khi mọi tờ đã có bản chép; đối tượng trên lớp không tờ nào hiện thì giữ tại chỗ (nằm trong ô bản đầu, khung nhìn vẫn đóng băng lớp đó)."""
        for e in home:
            if e.dxf.layer in shown:
                geo = e.dxf.get("geometry") if e.dxftype() == "DIMENSION" else None
                msp.delete_entity(e)
                if geo and geo in doc.blocks:                          # ezdxf không tự bỏ khối hình học của kích thước đã xoá
                    doc.blocks.delete_block(geo, safe=False)
            else:
                stats["kept"] += 1

    def add(kind: str, title: str, scale=None, extent=None, frozen=(), keyplan=None, body=True, lines=None, mark="", group="", copy=True, shift=(0.0, 0.0)):
        """Một tờ. copy=False (tờ mặt cắt): hình đã vẽ thẳng vào chỗ của tờ, không chép bản gốc; `extent` khi đó là toạ độ cuối, `shift` chỉ để ghi ô vào bảng kê (frames)."""
        n[0] += 1
        name = "BIA" if kind == "cover" else f"{n[0] - 1:02d}"
        number = f"{no}-{name}" if no else name
        full = f"{title} - {design}" if design and kind not in ("cover", "list", "legend") else title
        if framed and body:
            frozen = hide(*frozen, frame_layer)                         # khung và tên tờ chỉ để xem trong Model, không in
            if copy:
                shift = frame_copy(name, title, frozen)
            else:
                frame_box(shift, name, title)
        pl = {**plan, "scale": scale or overall, "extent": moved(extent or ext, shift) if copy else [round(v, 1) for v in extent]}
        hd = {**base_head, "no": number, "title": full, "notes": notes if body else [], "mark": mark}
        psp = sheet.add_cover(doc, pl, hd, lines, std, name=name) if kind == "cover" else sheet.add_layout(doc, pl, {**hd, "title": title if body else full}, std, name=name, frozen=frozen, keyplan=keyplan, body=body)
        if body:                                                       # tên đầy đủ nằm ở khung tên, tên ngắn nằm dưới hình
            for ref in (e for e in psp if e.dxftype() == "INSERT" and e.dxf.name == sheet.title_block(doc, paper, std)):
                values, heights = sheet._attribs(sheet.title_fields({**hd, "title": full}, pl, std), paper, std)
                for a in ref.attribs:
                    if a.dxf.tag in values:
                        a.dxf.text = values[a.dxf.tag]
                        a.dxf.height = heights.get(a.dxf.tag, a.dxf.height)
        rows.append({"layout": name, "no": number, "kind": kind, "group": group, "title": full, "scale": pl["scale"] if body else None, "paper": paper,
                     "extent": [round(v, 1) for v in pl["extent"]] if body else None, "frozen": sorted(x for x in frozen if x in doc.layers)})
        if framed and body:                                            # bản của tờ: độ dời so với bản gốc, khung chữ nhật, ô (khung + khung nhìn + dải tên) để cổng gán đối tượng về tờ
            rows[-1].update({"offset": [round(v, 1) for v in shift], "frame": moved(rect0, shift), "slot": moved(cell0, shift)})
        return psp

    add("cover", titles["cover"], body=False, lines=[x for x in (("SHOP DRAWING", "large"), (titles["cover"], "large"), (design, "mid"), (f"SỐ HIỆU: {no}" if no else "", "mid")) if x[0]])
    list_psp = add("list", titles["list"], body=False)
    legend_psp = add("legend", titles["legend"], body=False)
    circuits_psp = add("circuits", titles["circuits"], body=False)

    add("devices", titles["devices"], frozen=hide(*all_roles, *loose, *wall_layers))
    if wall_on:                                                        # DI-35: tờ thiết bị trên tường ngay sau tờ thiết bị (bộ căn hộ mẫu: 1.1 trần, 1.2 tường); ẩn lớp thiết bị không có thiết bị gắn tường nào
        ceiling_only = [la for la in set(of_kind.values()) if la not in {of_kind.get(d["kind"]) for d in wall_plan["devices"]}]
        add("wall", titles.get("wall", "MẶT BẰNG BỐ TRÍ THIẾT BỊ TRÊN TƯỜNG"), frozen=hide(*all_roles, *loose, dev_layer, *sorted(ceiling_only), *(sec_cfg.get("layers") or {}).values()))
    for gid in present:
        g, mine = groups[gid], lay[gid]
        others = [x for other in groups if other != gid for x in (*device_layers[other], *(lay[other][r] for r in roles))] + [dev_layer, *wall_layers]   # kích thước thiết bị chỉ ở tờ thiết bị; chú thích tường, mặt cắt chỉ ở tờ của chúng
        jb, wr = mine.get("jbox"), mine.get("wiring")
        add("line", titles["line"].format(group=g["name"].upper()), frozen=hide(*others, mine["conduit"], mine["note"], mine["dim"], jb, wr, loose[1], loose[2]), group=gid)
        title = (titles.get("conduit_only") or titles["conduit"]).format(group=g["name"].upper()) if split else titles["conduit"].format(group=g["name"].upper())
        spec = (shop.get("wire_spec") or {}).get(gid) or {}
        blank = shop["wire_spec_blank"]
        note_rows = [[shop["note_title"], ""], [g["wire"].format(line="Lx"), "MẠCH x CỦA TỦ: DÂY PHA, TRUNG TÍNH, TIẾP ĐỊA"], ["DÂY", spec.get("cable") or blank], ["ỐNG", spec.get("conduit") or blank]]
        sheets_here = []
        keyplan = lambda part: {"extent": ext, "mark": part, "frozen": hide(*all_roles, *loose, dev_layer, frame_layer, *wall_layers)}   # frames: nhìn bản đầu (tờ thiết bị, không dời)
        off_c = (mine["wire"], wr, loose[0], *((mine["note"],) if split else ()))                    # tờ ống: ẩn dây thiết kế, tuyến dây kéo; chế độ tách ẩn cả nhãn dây
        if parts:
            sheets_here.append(add("conduit", title, frozen=hide(*others, *off_c, mine["note"], mine["dim"]), group=gid))
            for i, part in enumerate(parts):
                sheets_here.append(add("part", titles["part"].format(title=title, n=i + 1), scale=fine, extent=part, frozen=hide(*others, *off_c), mark=f"{i + 1:02d}", group=gid, keyplan=keyplan(part)))
        else:
            sheets_here.append(add("conduit", title, frozen=hide(*others, *off_c), group=gid))
        if split:                                                      # TỜ KÉO DÂY (DI-28): tuyến dây kéo bo góc, hộp đấu nối, nhãn có mũi dẫn; ẩn dây thiết kế, tuyến ống, kích thước
            title_w = (titles.get("wiring") or titles["conduit"]).format(group=g["name"].upper())
            off_w = (mine["wire"], mine["conduit"], mine["dim"], loose[0])
            if parts:
                sheets_here.append(add("wiring", title_w, frozen=hide(*others, *off_w, mine["note"]), group=gid))
                for i, part in enumerate(parts):
                    sheets_here.append(add("wiring_part", titles["part"].format(title=title_w, n=i + 1), scale=fine, extent=part, frozen=hide(*others, *off_w), mark=f"{i + 1:02d}", group=gid, keyplan=keyplan(part)))
            else:
                sheets_here.append(add("wiring", title_w, frozen=hide(*others, *off_w), group=gid))
        ax0, ay0, ax1, ay1 = sheet.drawing_area(paper, std)
        note_w = min(.22 * (ax1 - ax0), 110.0)
        small, mid = sheet.text_height(paper, "small", std), sheet.text_height(paper, "mid", std)
        fit = lambda col: max(sheet.text_width(str(r[col]).upper(), mid if i == 0 else small, std) for i, r in enumerate(note_rows)) + 4.0
        note_cols = [max(note_w * .3, fit(0)), max(note_w * .7, fit(1))]         # cột rộng theo chữ dài nhất: tiêu đề và dòng giải thích không bị cắt thành "CHÚ T…"
        for psp in sheets_here:                                        # bảng chú thích ở góc trái trên của vùng vẽ, như bộ shop mẫu
            sheet.add_table(doc, psp, (ax0 + std["viewport_pad_mm"], ay1 - std["viewport_pad_mm"]), note_cols, note_rows, paper, std, mask=True)

    # DI-24: tờ MẶT CẮT TƯỜNG ở cuối bộ như bộ căn hộ mẫu (1.12–1.15), hai hình một tờ, vẽ thẳng vào chỗ của tờ: cạnh phải phần vẽ (Model dùng chung) hay ô kế tiếp (frames)
    sec_rows = []
    if wall_on and wall_plan["sections"]:
        def sec_window(j: int, k: float) -> tuple:
            """(khung nhìn của tờ mặt cắt thứ j ở tỉ lệ 1:k theo mm Model, độ dời ô)."""
            win = ((room[0] - 2 * std["viewport_pad_mm"]) * k, (room[1] - 2 * std["viewport_pad_mm"]) * k)
            if framed:
                shift = slot_shift()
                c = moved(cell0, shift)
                cx, cy = (c[0] + c[2]) / 2, (c[1] + c[3] - 3.5 * title_h) / 2
            else:
                gap = fcfg.get("gap_mm", 30.0) * overall
                cx, cy, shift = ext[2] + gap + win[0] / 2, ext[3] - win[1] / 2 - j * (win[1] + gap), (0.0, 0.0)
            return (cx - win[0] / 2, cy - win[1] / 2, cx + win[0] / 2, cy + win[1] / 2), shift
        sec_rows = wall.draw_sections(wall_ctx, wall_plan, sec_window)
        hide_all = [*all_roles, *loose, dev_layer, *(wall_cfg.get("layers") or {}).values(), *sorted(set(of_kind.values())), extra.get("unnamed", "LP-E-TB-CHUA-CO-TEN"), bg["layer"],
                    std["layers"]["grid"], std["layers"]["grid_head"], shop["grid_dim_layer"]]
        for r_ in sec_rows:
            add("section", r_["title"], scale=r_["scale"], extent=r_["extent"], frozen=hide(*hide_all), copy=False, shift=tuple(r_["shift"]))
    if framed:
        drop_home()

    # danh mục bản vẽ
    x0, y0, x1, y1 = sheet.drawing_area(paper, std)
    pad, wide = std["viewport_pad_mm"], min(x1 - x0 - 2 * std["viewport_pad_mm"], std["table_width_mm"])
    cols = [wide * f for f in (.06, .26, .50, .09, .09)]
    body_rows = [[i + 1, r["no"], r["title"], f"1:{r['scale']:g}" if r["scale"] else "-", r["paper"]] for i, r in enumerate(rows)]
    sheet.add_table(doc, list_psp, (x0 + pad, y1 - pad), cols, [["STT", "SỐ HIỆU BẢN VẼ", "TÊN BẢN VẼ", "TỶ LỆ", "KHỔ"], *body_rows], paper, std)

    # bảng mạch: mỗi mạch một dòng; mét ống theo tuyến ĐÃ VẼ (sau khi dựng lại hình, DI-41): từng mạch tính các đoạn nó đi qua (đoạn chung tính cho mỗi mạch đi trong đó),
    # tổng tính mỗi đoạn một lần; mét theo dữ liệu bốc (trước khi dựng lại) ghi ở bảng kê `conduit_m_design` để so
    circuit_m = Counter()
    for q in routes:
        if not q["new"] and by_circuit.get(q["circuit"]):
            circuit_m[q["circuit"]] += sum(math.dist(a, b) for a, b in _segments(q["pts"])) / 1000
    conduit_total = sum(math.dist(a, b) for gid in groups for a, b in legs[gid]) / 1000
    design_total = sum(c.get("shop_m") or 0 for c in s["circuits"] if by_circuit.get(c["id"]))
    ordered = sorted((c for c in s["circuits"] if by_circuit.get(c["id"])), key=lambda c: (list(groups).index(by_circuit[c["id"]]), line_code(c)))
    room_rows = max(1, int((y1 - y0 - 2 * pad) / (2.6 * sheet.text_height(paper, "mid", std))) - 2)
    circuit_rows = [[i + 1, line_code(c), next((p_.split("/", 1)[0] for p_ in c.get("panels") or []), "-"), groups[by_circuit[c["id"]]]["name"], len(c["devices"]), f"{circuit_m[c['id']]:.1f}",
                     wire_label([line_code(c)], groups[by_circuit[c["id"]]]["wire"]), ((shop.get("wire_spec") or {}).get(by_circuit[c["id"]]) or {}).get("cable") or shop["wire_spec_blank"]]
                    for i, c in enumerate(ordered[:room_rows])]
    ccols = [wide * f for f in (.05, .10, .13, .14, .10, .12, .16, .20)]
    foot = sheet.add_table(doc, circuits_psp, (x0 + pad, y1 - pad), ccols, [["STT", "MẠCH", "TỦ", "HỆ", "THIẾT BỊ", "ỐNG (M)", "DÂY TRONG ỐNG", "QUY CÁCH DÂY"], *circuit_rows], paper, std)
    total_m = conduit_total
    tail_c = [f"TỔNG {len(ordered)} MẠCH, {total_m:.1f} M ỐNG ĐO TRÊN MẶT BẰNG (CHƯA GỒM ĐOẠN ĐỨNG).", f"Còn {len(ordered) - room_rows} mạch chưa in trong bảng." if len(ordered) > room_rows else ""]
    for i, line in enumerate(x for x in tail_c if x):
        circuits_psp.add_text(line.upper(), height=sheet.text_height(paper, "small", std), dxfattribs={**sheet.layer(doc, std["layers"]["text"], 254), **sheet.text_attribs(doc, paper, "small", std)}
                              ).set_placement((x0 + pad, foot - (1.6 + 1.6 * i) * sheet.text_height(paper, "mid", std)))

    # bảng ký hiệu: mỗi loại thiết bị có trên tờ một dòng, kèm hình của chính nó
    count, first = Counter(d["g"] for d in devs), {}
    for d in devs:
        first.setdefault(d["g"], d)
    order = sorted(count, key=lambda g: (items[g]["kind"] or "~", items[g].get("name") or "", g))
    cell = 2.6 * sheet.text_height(paper, "mid", std)
    fit_rows = max(1, int((y1 - y0 - 2 * pad) / cell) - 2)
    legend_rows = [[i + 1, "", items[g].get("name") or shop["unnamed"], items[g]["kind"] or "-", count[g]] for i, g in enumerate(order[:fit_rows])]
    lcols = [wide * f for f in (.06, .12, .52, .18, .12)]
    sheet.add_table(doc, legend_psp, (x0 + pad, y1 - pad), lcols, [["STT", "KÝ HIỆU", "TÊN THIẾT BỊ", "LOẠI", "SỐ LƯỢNG"], *legend_rows], paper, std, row_mm=cell)
    for i, g in enumerate(order[:fit_rows]):
        d = first[g]
        la = on(of_kind[d["kind"]], 7) if d["kind"] in of_kind else on(extra.get("unnamed", "LP-E-TB-CHUA-CO-TEN"), 8, 5)
        mid = (x0 + pad + lcols[0] + lcols[1] / 2, y1 - pad - (i + 1.5) * cell)
        if sym_of.get(g) in blocks:                                    # bảng ký hiệu dùng đúng khối đã chèn trên mặt bằng
            bx = _extent(blocks[sym_of[g]])
            kk = .7 * cell / max(bx[2] - bx[0], bx[3] - bx[1], 1e-6)
            legend_psp.add_blockref(sym_of[g], (mid[0] - (bx[0] + bx[2]) / 2 * kk, mid[1] - (bx[1] + bx[3]) / 2 * kk), dxfattribs={**la, "xscale": kk, "yscale": kk})
        else:
            _symbol(legend_psp, d["raw"], mid, .7 * cell, la)
    tail = [f"Còn {len(order) - fit_rows} loại chưa in trong bảng." if len(order) > fit_rows else "", *shop["legend_notes"]]
    for i, line in enumerate(x for x in tail if x):
        legend_psp.add_text(line.upper(), height=sheet.text_height(paper, "small", std), dxfattribs={**sheet.layer(doc, std["layers"]["text"], 254), **sheet.text_attribs(doc, paper, "small", std)}
                            ).set_placement((x0 + pad, y1 - pad - (len(legend_rows) + 1.8 + .9 * i) * cell))

    doc.layouts.set_active_layout(next(r["layout"] for r in rows if r["kind"] == "devices"))
    sheet.fit_model_view(doc)                                          # tab Model mở ra thấy ngay bản vẽ
    doc.saveas(path)
    return {**{key: plan[key] for key in ("paper", "scale", "design_paper", "design_scale", "fits", "notes")}, "layout": next(r["layout"] for r in rows if r["kind"] == "devices"), "dxf": path.name,
            "detail_scale": fine, "n_parts": len(parts), "groups": present, "page_pt": [width, height], "extent": [round(v, 1) for v in ext], "layouts": rows, "legend_rows": len(legend_rows), "legend_total": len(order),
            "counts": {key: stats[key] for key in ("background", "axes", "numbers", "dots", "labels", "homes", "grid_dims", "heights", "wall_faces", "sleeves", "drops")}, "dims": {gid: stats[f"dims:{gid}"] for gid in present},
            "routing": {"on": routing["on"], "skipped": routing["skipped"], "before": routing["before"], "after": routing["after"], "groups": routing["groups"], "terminals": routing["terminals"],
                        "max_wall_crossings": routing["max_wall_crossings"], "crossings": len(routing["sleeves"]), "sleeves": stats["sleeves"], "sleeves_skipped": stats["sleeves_skipped"],
                        "wall_devices_touched": len(routing["drops"]), "drops": stats["drops"], "drops_skipped": stats["drops_skipped"], "drop_shape": drop_shape if stats["drops"] else None},
            "runs": {gid: {"n": stats[f"runs:{gid}"], "oblique": stats[f"oblique:{gid}"], "tied": stats[f"tied:{gid}"], "offsets": stats[f"offsets:{gid}"], "merged": stats[f"merged:{gid}"]} for gid in present},
            "short_runs": {gid: stats[f"short:{gid}"] for gid in present},
            "device_dims": {"n": stats["device_dims"], "chains": stats["device_chains"], "layer": dev_layer},
            "wall_sheet": {"on": bool(wall_cfg.get("on")), "layout": next((r["layout"] for r in rows if r["kind"] == "wall"), None), "devices": len(wall_plan["devices"]) if wall_plan else 0,
                           "attached": sum(len(w_["devices"]) for w_ in wall_plan["walls"]) if wall_plan else 0, "unattached": len(wall_plan["loose"]) if wall_plan else 0,
                           "walls": len(wall_plan["walls"]) if wall_plan else 0, "clusters": wall_stats.get("clusters", 0), "chains": wall_stats.get("chains", 0), "dims": wall_stats.get("dims", 0),
                           "dim_mm": round(wall_stats.get("dim_mm", 0.0), 1), "zoom_frames": wall_stats.get("frames", 0), "heights": wall_stats.get("heights", 0), "leaders": wall_stats.get("leaders", 0),
                           "pvc_labels": wall_stats.get("pvc_labels", 0), "bubbles": wall_stats.get("bubbles", 0), "shapes": wall_stats.get("shapes", {}),
                           "missing_heights": dict(wall_plan["missing"]) if wall_plan else {}},
            "wall_sections": {"on": bool(sec_cfg.get("on", True)), "storey_mm": wall_plan["storey"] if wall_plan else None, "min_devices": sec_cfg.get("min_devices", 2), "per_sheet": sec_cfg.get("per_sheet", 2),
                              "n": sum(len(r_["items"]) for r_ in sec_rows), "sheets": [{k_: r_[k_] for k_ in ("title", "extent", "scale", "items")} for r_ in sec_rows],
                              "layouts": [r["layout"] for r in rows if r["kind"] == "section"],
                              "skipped": None if sec_rows else ("chưa có chiều cao tầng (wall_sections.storey_mm)" if wall_on and not isinstance(wall_plan["storey"], (int, float)) else
                                                                 "không bức tường nào đủ thiết bị có cao độ" if wall_on else "không có tờ thiết bị trên tường")},
            "symbols": {"library": library.name if library else None, "blocks": sorted(views), "inserted": stats["symbols"], "traced": stats["traced"], "worst_fit": round(worst, 4),
                        "junction_blocks": sorted(arms)},
            "circuit_rows": len(circuit_rows), "circuit_total": len(ordered), "conduit_m": round(total_m, 1), "conduit_m_design": round(design_total, 1),
            "routes": {gid: stats[f"route:{gid}"] for gid in present}, "wires": {gid: stats[f"wire:{gid}"] for gid in present},
            "route_sheets": "split" if split else "merged", "junctions": stats["junctions"], "leaders": stats["leaders"],
            "model_layout": layout_mode, "n_frames": stats["frames"], "frames_kept": stats["kept"], "linetype_pattern": pattern,
            "sizes": {key[5:]: n for key, n in sorted(stats.items()) if key.startswith("size:")}, "wiring": {gid: stats[f"wiring:{gid}"] for gid in present}}
