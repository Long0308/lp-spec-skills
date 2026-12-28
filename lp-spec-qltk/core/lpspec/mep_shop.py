# -*- coding: utf-8 -*-
"""BỘ SHOP CHỮA CHÁY VÀ ACMV của một tờ thiết kế: một tệp nhiều layout, cùng cơ chế với bộ shop điện (`electrical_shop`).

Dữ liệu vào là kết quả bước khối lượng (`<job>/tuyen/<bộ>/<khoá>.json`): tuyến ống đã đo kèm cỡ, hệ, mét; đầu phun, thiết bị, van, miệng gió đã đếm kèm vị trí.
Không đo lại gì: số mét, số cái trên tờ shop lấy đúng từ đó, cổng `cong/gauntlet_mep_shop.py` cộng lại độc lập để so.

Thứ tự tờ (khối `mep_shop` của profile, sửa được):
  BIA                         bìa
  01  DANH MỤC BẢN VẼ
  02  KÝ HIỆU BẢN VẼ          hình ký hiệu, tên, số lượng; mẫu nét của từng hệ ống
  03  BẢNG THỐNG KÊ           ống theo hệ và cỡ (mét), thiết bị theo tên
  04  BỐ TRÍ THIẾT BỊ         nền kiến trúc, lưới trục và kích thước trục, đầu phun hoặc thiết bị, mã thiết bị, kích thước định vị thiết bị
  rồi theo từng hệ ống có mặt:
      ỐNG + CỠ ỐNG            tuyến ống theo cỡ (bề dày nét theo cỡ), nhãn cỡ trên từng đoạn, chuỗi kích thước dọc tuyến bám trục và mặt tường
      PHẦN 1…n                khi tờ lớn: cùng nội dung ở tỉ lệ lớn hơn, kèm mặt bằng vị trí

Chữa cháy (`fp`): tuyến ống theo cỡ DN, đầu phun (tô đặc, rỗng), tủ họng chữa cháy; chuỗi kích thước giữa các đầu phun dọc nhánh, kích thước định vị ra trục, mặt tường.
ACMV (`acmv`): ống gió hai mép kèm cỡ rộng x cao và nét tim mảnh (kiểu Center, lớp `<lớp ống>-CENTER` như bộ shop mẫu của nhà thầu; kích thước neo ở tim ống nên tim phải có nét, và chữ tránh nét tim),
ống nước lạnh, nước ngưng, gas theo cỡ, thiết bị (FCU, quạt, van gió, miệng gió) theo mã; kích thước định vị tuyến ống và thiết bị.

Một Model dùng cho mọi tờ: mỗi hệ có lớp ống (lớp của mẫu của nhà thầu), lớp ký hiệu, lớp nhãn, lớp kích thước riêng; mỗi tờ đóng băng lớp không thuộc nó.

  shop_cfg(discipline, over)            quy định đang dùng: ngưỡng chung lấy từ `electrical.shop`, phần của bộ shop này lấy từ khoá `mep_shop` của profile
  system_of(run, dcfg) · layer_of(run, system)   hệ và lớp của một tuyến
  pipe_weight(size, cfg) · duct_width(size)      bề dày nét theo cỡ ống (mm trên giấy) · bề rộng ống gió trên mặt bằng (mm thật)
  centre_layer(layer, cfg) · centre_vertices(a, b, anchors, tol)   lớp nét tim của một lớp ống gió (`<lớp ống>-CENTER`) · các đỉnh của nét tim: hai đầu và mọi chân gióng nằm trên tim (DI-20)
  size_text(run, cfg)                    chữ nhãn cỡ của một tuyến; tuyến chưa gắn cỡ thì không có nhãn
  prepare_runs(runs, at, dcfg, cfg)      tuyến của tờ đổi sang mm của Model, kèm hệ, lớp, bề rộng
  prepare_devices(dem, at, dcfg, cfg)    thiết bị, đầu phun đổi sang mm, kèm hệ, hình ký hiệu
  attach_nodes(runs_merged, points, snap) mỗi điểm bám vào tuyến gần nhất: thành nút của chuỗi kích thước
  merge_labels(runs, cfg)                gộp các đoạn cùng hệ, cùng cỡ, thẳng hàng thành đoạn để ghi một nhãn
  place_label(...)                       chỗ đặt nhãn để không đè nhãn, mã thiết bị đã đặt; có `keep` thì còn tránh nét ống và chữ kích thước (DI-15)
  Keepout                                vật cản chữ của một hệ trên tờ ống: nét ống kèm bề dày, khung chữ đã đặt; đo lại số chữ vướng bằng hình học thật (`audit`)
  dim_boxes(...)                         khung chữ của chuỗi kích thước nếu đặt ở (phía, bậc): đúng chỗ `sheet.add_chain` ghi chữ
  locate_marks(point, axes, faces, ...)  kích thước định vị một thiết bị ra trục hoặc mặt tường
  main_cluster(items, cell, keep)        cờ "thuộc cụm chính" của tuyến, ký hiệu: loại mẫu nét, ký hiệu của bảng chú thích ra khỏi vùng vẽ
  stats_rows(runs, devs, discipline, cfg) số liệu của bảng thống kê, tính từ dữ liệu vào
  build(path, s, page_pt, head, discipline, opts, nen, axes, walls)   dựng tệp .dxf, trả bảng kê tờ và số đo; kích thước hết chỗ ở mọi bậc (`dim_tiers`) thì bỏ và ghi `runs.<hệ>.unplaced`;
                                         chữ kích thước và nhãn cỡ còn cắt nét ống hay chữ khác (ống dày đặc, không tránh được) được đếm ở `text_clash.<hệ>`
  background(page, qcfg, cfg, limit_x)   nét nền kiến trúc: mọi lớp không phải ống, ống gió đã đo
"""
from __future__ import annotations

import math
import re
from collections import Counter, defaultdict
from pathlib import Path

from . import cad_shopdrawing_sheet as sheet
from . import electrical_shop as es
from .config import _merge, tokens
from .engines import PT_MM

UNSIZED = "chưa gắn cỡ"                 # quantity.UNSIZED: giữ cùng chữ để so với kết quả bước khối lượng
ROLES = ("tag", "note", "dim")          # vai trò lớp dựng theo hệ: mã thiết bị, nhãn cỡ, kích thước (lớp ống và lớp ký hiệu do hệ khai)
GENERIC_KEYS = ("background", "grid", "grid_head", "grid_linetypes", "grid_ltscale", "detail_when_over", "detail_factor", "max_parts", "parts", "run_tol_mm", "run_gap_mm",
                "grid_reach_mm", "dim_min_mm", "offset_min_run_mm", "grid_dims", "grid_dim_layer", "grid_dim_inset_mm", "wall_ties", "wall_min_mm", "wall_reach_mm",
                "wall_tol_mm", "dim_gap_mm", "label_min_mm", "dot_mm", "titles", "unnamed", "note_title")

DEFAULTS = {
    "_ghi_chu": "Cách dựng bộ shop chữa cháy và ACMV (DI-13, 24/12/2026), cùng cơ chế với electrical.shop. Ngưỡng chung (run_tol_mm, run_gap_mm, grid_reach_mm, dim_min_mm, wall_*, "
                "dim_gap_mm, detail_*, max_parts, background.on, background.walls, grid_*) lấy từ electrical.shop trừ khi khoá cùng tên được khai ở đây. Tên lớp ống theo mẫu CAD "
                "của nhà thầu (NTC-F-*, NTC-M-*); lớp mới dùng màu có số cuối là 5. Diễn giải: references/cach-shop-co-dien.md.",
    "label_min_mm": 1500,
    "chain_min_run_mm": 1500,
    "dim_tiers": 6,
    "locate_reach_mm": 6000,
    "cluster_cell_mm": 8000,
    "cluster_keep": 0.1,
    "cluster_device_mm": 300,
    "node_snap_mm": {"head": 150, "device": 600},
    "pipe_weight_mm": [[25, 0.30], [50, 0.45], [100, 0.60], [1e9, 0.80]],
    "edge_weight_mm": 0.2,
    "centre": {"on": True, "suffix": "-CENTER", "color": 8, "weight": 9, "width_mm": 0.1, "linetypes": ["Center", "CENTER2"], "ltscale": 0.25},
    "symbol_mm": 3.0,
    "text_pad": 0.3,
    "dim_slide": True,
    "dim_slide_step": 0.5,
    "label_slots": [0.5, 0.35, 0.65, 0.2, 0.8, 0.1, 0.9],
    "text_clash_max": 0.10,
    "second_reader": {"on": True, "wrong_max": 0, "chain_max": None, "anchor_max": 0, "anchor_ignore": ["low"]},   # chain_max None: chuỗi hở chỉ báo số, không làm đỏ (công cụ gom hai chuỗi song song độc lập thành tổng và phần; nền đo trên hồ sơ thật 167/2.708 kích thước ACMV trước mọi sửa)
    "head_dot_mm": 1.4,
    "no_code_label": ["FP"],
    "layer_table": {},
    "colors": {"note": 254, "dim": 111},
    "layers": {"note": "NTC-ANNO-TEXT-{id}", "dim": "NTC-ANNO-DIM-{id}", "tag": "NTC-TAG-{id}"},
    "head_name": "Đầu phun",
    "legend_notes": ["Nét ống đậm theo cỡ; ống gió vẽ hai mép theo bề rộng ghi trên cỡ rộng x cao, cỡ đo trên hình ghi (ĐO).",
                     "Kích thước ghi theo chuỗi dọc tuyến, tính từ trục hoặc mặt tường, đơn vị mm. Tuyến chưa gắn cỡ thì không có nhãn.",
                     "Tuyến ống lấy từ số đo trên bản vẽ thiết kế, kỹ sư phải duyệt trước khi thi công."],
    "background": {"skip": "Update|TITLE|Defpoints|hatch|HATCH|TXT|TEXT|IDEN|ANNO|DIM|CLOUD|INSUL|FITT|FITNG|EQUIP|SIGNAL|Ong-mem|^MEP-|^M-|^F-|^P-|^E-|SPE_|Duct System|Pipe System"},
    "shapes": [["Đầu phun.*tô đặc", "dot"], ["Đầu phun.*rỗng", "ring"], ["FCU|dàn lạnh|dàn nóng|AHU|PAU|VRV|CDU|Chiller|họng|FH|Tủ", "box_x"],
               ["Quạt", "ring_x"], ["Van|VCD|FD|NRD|PRD|OBD", "diamond"], ["Miệng gió", "box"]],
    "default_shape": "ring",
    "locate_sheets": ["MECHANICAL EQUIPMENT"],
    "tag_gap_mm": 0.6,
    "stats_total": "TỔNG",
    "notes": ["Bản dựng tự động từ hồ sơ thiết kế {no}, chưa duyệt", "Tuyến ống, cỡ và số lượng lấy từ số đo trên bản vẽ thiết kế; chưa gắn cỡ thì không có nhãn"],
    "disciplines": {
        "fp": {
            "group": "Chữa cháy",
            "cover": "BẢN VẼ THI CÔNG HỆ THỐNG CHỮA CHÁY",
            "devices": "MẶT BẰNG BỐ TRÍ ĐẦU PHUN VÀ THIẾT BỊ CHỮA CHÁY",
            "pipes": "MẶT BẰNG ỐNG VÀ CỠ ỐNG {system}",
            "stats": "BẢNG THỐNG KÊ ĐẦU PHUN VÀ ỐNG THEO CỠ",
            "systems": [
                {"id": "FP", "name": "chữa cháy", "flows": ["Chữa cháy"], "classes": ["ong"], "layer": "NTC-F-SPRINKLER", "by_layer": [["DRAIN", "NTC-F-DRAIN"], ["HOSE|HOSEREEL", "NTC-F-HOSEREEL"]],
                 "sym": "NTC-F-DEVICE-FP", "sym_color": 15},
                {"id": "OTHER", "name": "chưa xếp hệ", "flows": ["chưa xếp hệ"], "classes": None, "layer": "LP-F-CHUA-XEP-HE", "sym": "NTC-F-DEVICE-OTHER", "sym_color": 105, "layer_color": 9},
            ],
            "device_system": [],
        },
        "acmv": {
            "group": "HVAC",
            "cover": "BẢN VẼ THI CÔNG HỆ THỐNG ĐIỀU HOÀ THÔNG GIÓ",
            "devices": "MẶT BẰNG BỐ TRÍ THIẾT BỊ ĐIỀU HOÀ THÔNG GIÓ",
            "pipes": "MẶT BẰNG TUYẾN {system} VÀ CỠ ỐNG",
            "stats": "BẢNG THỐNG KÊ ỐNG GIÓ, ỐNG NƯỚC VÀ THIẾT BỊ",
            "systems": [
                {"id": "DUCT", "name": "ống gió", "flows": ["HVAC · ống gió"], "classes": ["ong_gio"], "layer": "NTC-M-SUPPLY AIR",
                 "by_code": {"SAD": "NTC-M-SUPPLY AIR", "RAD": "NTC-M-RETURN AIR", "TED": "NTC-M-EXHAUST-AIR", "EAD": "NTC-M-EXHAUST-AIR", "KED": "NTC-M-EXHAUST-KITCHEN",
                             "FAD": "NTC-M-FRESH AIR", "OAD": "NTC-M-OUT AIR", "SMD": "NTC-M-SMOKE AIR", "PAD": "NTC-M-PRESSURE AIR"},
                 "sym": "NTC-M-DEVICE-DUCT", "sym_color": 145},
                {"id": "CHW", "name": "nước lạnh", "flows": ["HVAC · nước lạnh"], "classes": ["ong"], "layer": "NTC-M-CHILLER-SUPPLY",
                 "by_code": {"CHWS": "NTC-M-CHILLER-SUPPLY", "CHWR": "NTC-M-CHILLER-RETURN", "CDWS": "NTC-M-COND-SUPPLY", "CDWR": "NTC-M-COND-RETURN"},
                 "sym": "NTC-M-DEVICE-CHW", "sym_color": 135},
                {"id": "CDP", "name": "nước ngưng", "flows": ["HVAC · nước ngưng"], "classes": ["ong"], "layer": "NTC-M-COND-DRAIN", "sym": "NTC-M-DEVICE-CDP", "sym_color": 25},
                {"id": "GAS", "name": "gas lạnh", "flows": ["HVAC · VRV / gas lạnh"], "classes": ["ong"], "layer": "NTC-M-GAS", "sym": "NTC-M-DEVICE-GAS", "sym_color": 65},
                {"id": "OTHER", "name": "chưa xếp hệ", "flows": ["chưa xếp hệ", "HVAC · ống nước (nhãn không ghi hệ)"], "classes": None, "layer": "LP-M-CHUA-XEP-HE",
                 "sym": "NTC-M-DEVICE-OTHER", "sym_color": 105, "layer_color": 9},
            ],
            "device_system": [["FCU|dàn lạnh|Chiller|bơm nước lạnh", "CHW"], ["VRV|dàn nóng|CDU", "GAS"]],
        },
    },
}


# ------------------------------------------------------------------ quy định
def shop_cfg(discipline: str, over: dict | None = None) -> dict:
    """Quy định của bộ shop một bộ môn (`fp` | `acmv`): ngưỡng chung từ `electrical.shop`, rồi mặc định của mô-đun, rồi khoá `mep_shop` của profile, rồi `over` (mục `shop` của tờ).

    Trả bảng đã gộp, thêm khoá `d` = phần của bộ môn đó. Bộ môn lạ thì KeyError nêu các bộ môn có.
    """
    base = es.shop_cfg()
    cfg = _merge(_merge({k: base[k] for k in GENERIC_KEYS if k in base}, DEFAULTS), tokens().get("mep_shop") or {})
    if over:
        cfg = _merge(cfg, over)
    if discipline not in cfg["disciplines"]:
        raise KeyError(f"bộ môn '{discipline}' không có trong mep_shop.disciplines, chỉ có {sorted(cfg['disciplines'])}")
    return {**cfg, "d": cfg["disciplines"][discipline], "discipline": discipline}


def system_of(run: dict, dcfg: dict) -> str:
    """Hệ của một tuyến: hệ đầu tiên có luồng (`flow` của bước khối lượng) và loại tuyến khớp; không hệ nào khớp thì hệ `OTHER`."""
    for sys_ in dcfg["systems"]:
        if run["flow"] in sys_["flows"] and (sys_.get("classes") is None or run["cls"] in sys_["classes"]):
            return sys_["id"]
    return "OTHER"


def layer_of(run: dict, system: dict) -> str:
    """Lớp ống của một tuyến: theo mã hệ trên nhãn (`by_code`), rồi theo tên lớp gốc của bản vẽ (`by_layer`), rồi lớp mặc định của hệ."""
    code = (run.get("code") or "").upper()
    if code in (system.get("by_code") or {}):
        return system["by_code"][code]
    for pattern, layer in system.get("by_layer") or []:
        if re.search(pattern, run.get("layer") or "", re.I):
            return layer
    return system["layer"]


_NUM = re.compile(r"\d+(?:[.,]\d+)?")


def _numbers(size: str) -> list:
    return [float(x.replace(",", ".")) for x in _NUM.findall(size or "")]


def pipe_weight(size: str, cfg: dict) -> float:
    """Bề dày nét của ống trên giấy (mm) theo cỡ: số lớn nhất trong nhãn cỡ (DN25 -> 25; Ø15.9/28.6 -> 28.6), tra bảng `pipe_weight_mm`. Chưa có cỡ thì lấy nét mỏng nhất."""
    nums = _numbers(size) if size != UNSIZED else []
    key = max(nums) if nums else 0.0
    return next(w for upper, w in cfg["pipe_weight_mm"] if key <= upper)


def duct_width(size: str) -> float | None:
    """Bề rộng ống gió nhìn từ trên (mm thật): số đầu của cỡ `rộng x cao` ("1000x300" -> 1000) hoặc của cỡ đo trên hình ("rộng 100" -> 100). Không đọc được thì None."""
    nums = _numbers(size) if size != UNSIZED else []
    return nums[0] if nums and nums[0] >= 50 else None


def size_text(run: dict, cfg: dict) -> str:
    """Chữ nhãn cỡ của một tuyến. Ống gió: `MÃ rộng x cao` (mã ở tên lớp, như "RAD 450x200"); cỡ đo trên hình ghi `W100 (ĐO)`. Ống: `MÃ - DN25`; mã trong `no_code_label` thì chỉ ghi cỡ.
    Tuyến chưa gắn cỡ thì trả chuỗi rỗng: không bịa nhãn."""
    size = run["size"]
    if size == UNSIZED or not size:
        return ""
    code = (run.get("code") or "").strip()
    if size.startswith("rộng"):
        size = f"W{_numbers(size)[0]:g} (ĐO)"
    if not code or code in cfg["no_code_label"]:
        return size
    return f"{code} {size}" if run["cls"] == "ong_gio" else f"{code} - {size}"


def centre_layer(layer: str, cfg: dict) -> str:
    """Lớp nét tim của một lớp ống gió: tên lớp ống cộng hậu tố `centre.suffix` (mẫu của nhà thầu: `NTC-M-…-CENTER`)."""
    return layer + cfg["centre"]["suffix"]


def centre_vertices(a: tuple, b: tuple, anchors: list, tol: float) -> list:
    """Các đỉnh của nét tim ống gió đi từ `a` tới `b` (mm của Model): hai đầu và mọi điểm neo của kích thước (`anchors`) nằm giữa hai đầu, cách đường tim không quá `tol`.

    Kích thước neo vào đúng một đỉnh của nét vẽ thì bộ đọc CAD thứ hai mới coi điểm neo là nằm trên hình; nét tim nối thẳng qua đỉnh nên hình không đổi.
    Điểm neo ở giữa tuyến cách tim dưới 1 mm thì đỉnh là hình chiếu của nó, xa hơn (tối đa `tol`: tuyến gộp từ vài đoạn lệch nhau vài mm) thì đỉnh là chính điểm neo để nét tim đi qua đúng nó.
    Điểm neo trong 1 mm của một đầu thì đầu đó dời về điểm neo (gần nhất nếu có nhiều), vì chân gióng ở đầu tuyến nằm trên tuyến gộp chứ không nằm đúng đầu của đoạn.
    """
    length = math.dist(a, b)
    ux, uy = (b[0] - a[0]) / length, (b[1] - a[1]) / length
    mids, ends = [], {0: (tol + 1.0, a), 1: (tol + 1.0, b)}
    for q in anchors:
        t, off = (q[0] - a[0]) * ux + (q[1] - a[1]) * uy, abs(-(q[0] - a[0]) * uy + (q[1] - a[1]) * ux)
        if off > tol:
            continue
        if abs(t) <= 1.0 or abs(t - length) <= 1.0:
            end = 0 if abs(t) <= 1.0 else 1
            if off < ends[end][0]:
                ends[end] = (off, q)
        elif 1.0 < t < length - 1.0:
            mids.append((t, q if off > 1.0 else (a[0] + t * ux, a[1] + t * uy)))
    out = [ends[0][1]]
    for _, p in sorted(mids):
        if math.dist(p, out[-1]) > 1.0 and math.dist(p, ends[1][1]) > 1.0:
            out.append(p)
    return out + [ends[1][1]]


# ------------------------------------------------------------------ đổi dữ liệu bước khối lượng sang mm của Model
def prepare_runs(runs: list, at, dcfg: dict, cfg: dict) -> list:
    """[{sid, layer, cls, size, code, m, a, b, hor, width, edge, flow, src}]: tuyến của tờ, hai đầu đã đổi sang mm của Model (y lật như tờ PDF). Tuyến dài 0 bỏ.

    width: bề dày nét trên giấy (ống). edge: bề rộng ống gió thật (mm) khi đọc được từ cỡ, để vẽ hai mép.
    """
    systems = {x["id"]: x for x in dcfg["systems"]}
    out = []
    for r in runs:
        x0, y0, x1, y1 = r["line"]
        a, b = at((x0, y0)), at((x1, y1))
        if math.dist(a, b) < 1e-6:
            continue
        sid = system_of(r, dcfg)
        sys_ = systems.get(sid) or systems["OTHER"]
        dx, dy = abs(a[0] - b[0]), abs(a[1] - b[1])
        out.append({"sid": sid, "layer": layer_of(r, sys_), "cls": r["cls"], "size": r["size"], "code": r.get("code") or "", "m": float(r["m"]), "a": a, "b": b,
                    "hor": dy <= cfg["run_tol_mm"] < dx, "ver": dx <= cfg["run_tol_mm"] < dy, "width": pipe_weight(r["size"], cfg),
                    "edge": duct_width(r["size"]) if r["cls"] == "ong_gio" else None, "flow": r["flow"], "src": r.get("layer") or ""})
    return out


def _shape_of(name: str, cfg: dict) -> str:
    return next((shape for pattern, shape in cfg["shapes"] if re.search(pattern, name, re.I)), cfg["default_shape"])


def prepare_devices(dem: list, at, dcfg: dict, cfg: dict) -> list:
    """[{name, sheet, tag, n, p, sid, shape, head, locate}]: mỗi cái đếm được một dòng, vị trí đã đổi sang mm. Hệ theo `device_system`, không khớp thì hệ đầu tiên của bộ môn.

    head: là đầu phun (tên khớp `head_name`), bám vào tuyến ống ở tầm hẹp. locate: thiết bị cơ (`locate_sheets`) được ghi kích thước định vị ra trục, mặt tường.
    """
    first = dcfg["systems"][0]["id"]
    out = []
    for item in dem:
        sid = next((s for pattern, s in dcfg["device_system"] if re.search(pattern, item["name"], re.I)), first)
        shape = _shape_of(item["name"], cfg)
        for x, y, tag, n in item["pts"]:
            out.append({"name": item["name"], "sheet": item.get("sheet") or "", "tag": tag or "", "n": int(n), "p": at((x, y)), "sid": sid, "shape": shape,
                        "head": bool(re.search(cfg["head_name"], item["name"])), "locate": item.get("sheet") in cfg["locate_sheets"]})
    return out


# ------------------------------------------------------------------ nút của chuỗi kích thước, nhãn, kích thước định vị
def attach_nodes(runs: list, points: list, snap_mm: float) -> int:
    """Mỗi điểm [(x, y)] bám vào tuyến NGANG hoặc DỌC gần nhất cách không quá `snap_mm` và có hình chiếu nằm trong tuyến: hình chiếu thành nút của tuyến. Trả số điểm đã bám.

    `runs` là kết quả `es.conduit_runs` (có "hor", "line", "lo", "hi", "nodes"); nút thêm vào "nodes" (vẫn tăng dần). Hoà thì lấy tuyến đứng trước.
    """
    n = 0
    for x, y in points:
        best = None
        for i, r in enumerate(runs):
            off, along = (abs(y - r["line"]), x) if r["hor"] else (abs(x - r["line"]), y)
            if off <= snap_mm and r["lo"] - 1e-6 <= along <= r["hi"] + 1e-6 and (best is None or off < best[0]):
                best = (off, i, along)
        if best:
            runs[best[1]]["nodes"] = sorted(set(runs[best[1]]["nodes"]) | {best[2]})
            n += 1
    return n


def merge_labels(runs: list, cfg: dict) -> list:
    """Các đoạn để ghi nhãn cỡ: đoạn thẳng ngang hoặc dọc cùng (hệ, cỡ, mã) nằm trên một đường, chạm nhau thì gộp thành một đoạn; đoạn xiên đứng riêng.

    Trả [{sid, text, a, b, length, half}] chỉ gồm đoạn dài từ `label_min_mm` và có chữ nhãn (tuyến chưa gắn cỡ không có nhãn). half: nửa bề rộng ống gió (mm thật, 0 với ống nước), để đặt nhãn
    trong lòng ống thay vì đè lên hai mép.
    """
    out, groups, half_of = [], defaultdict(list), {}
    for r in runs:
        text = size_text(r, cfg)
        if not text:
            continue
        half = (r["edge"] or 0.0) / 2
        if r["hor"] or r["ver"]:
            groups[(r["sid"], text)].append((r["a"], r["b"]))
            half_of[(r["sid"], text)] = half                          # cùng chữ nhãn thì cùng cỡ, nên cùng bề rộng
        elif math.dist(r["a"], r["b"]) >= cfg["label_min_mm"]:
            out.append({"sid": r["sid"], "text": text, "a": r["a"], "b": r["b"], "length": math.dist(r["a"], r["b"]), "half": half})
    for (sid, text), legs in sorted(groups.items()):
        merged, _ = es.conduit_runs(legs, cfg["run_tol_mm"], cfg["run_gap_mm"])
        for m in merged:
            if m["hi"] - m["lo"] >= cfg["label_min_mm"]:
                a, b = ((m["lo"], m["line"]), (m["hi"], m["line"])) if m["hor"] else ((m["line"], m["lo"]), (m["line"], m["hi"]))
                out.append({"sid": sid, "text": text, "a": a, "b": b, "length": m["hi"] - m["lo"], "half": half_of[(sid, text)]})
    return out


def _corners(base: tuple, rot: float, wide: float, high: float) -> list:
    c, s = math.cos(math.radians(rot)), math.sin(math.radians(rot))
    nx, ny = -s, c
    return [(base[0] + i * wide * c + j * high * nx, base[1] + i * wide * s + j * high * ny) for i in (0, 1) for j in (0, 1)]


def _hit(box: tuple, taken: list) -> bool:
    return any(box[0] < q[2] and box[2] > q[0] and box[1] < q[3] and box[3] > q[1] for q in taken)


def _box_of(corners: list, pad: float = 0.0) -> tuple:
    xs, ys = [p[0] for p in corners], [p[1] for p in corners]
    return min(xs) - pad, min(ys) - pad, max(xs) + pad, max(ys) + pad


def place_label(seg: dict, wide: float, high: float, taken: list, keep=None, cfg: dict | None = None) -> tuple | None:
    """Chỗ đặt nhãn của một đoạn: (điểm đặt, góc quay), hoặc None khi mọi chỗ thử đều đè nhãn hay mã thiết bị đã đặt (`taken` = các hộp (x0, y0, x1, y1), hàm tự thêm hộp mới).

    Không có `keep`: thử lần lượt giữa đoạn phía trên, giữa đoạn phía dưới, rồi 35 % và 65 % đoạn ở hai phía. Chữ nằm sát đường, song song với đoạn, không bao giờ lộn ngược.
    Có `keep` (một `Keepout` của hệ, kèm `cfg` để lấy `text_pad`, `label_slots`): thêm các chỗ ở xa đường hơn và dọc đoạn (không tràn ra ngoài đoạn), ống gió đủ rộng thì đặt chữ giữa lòng ống;
    chữ không bao giờ đè khung chữ đã đặt (`taken` và chữ trong `keep`), và lấy chỗ đầu tiên không cắt nét ống nào; không chỗ nào sạch thì lấy chỗ cắt ít nét nhất (nét ống đông, không tránh được).
    seg["half"] là nửa bề rộng ống gió, seg["inner"] là nửa bề rộng lòng ống (đã trừ nét mép), cả hai mm của Model.
    """
    a, b = seg["a"], seg["b"]
    rot = es._angle(a, b)
    c, s = math.cos(math.radians(rot)), math.sin(math.radians(rot))
    nx, ny = -s, c
    if keep is None:
        for t, side in ((0.5, 1), (0.5, -1), (0.35, 1), (0.35, -1), (0.65, 1), (0.65, -1)):
            mid = (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)
            off = 0.6 * high if side > 0 else -1.6 * high
            base = (mid[0] - wide / 2 * c + nx * off, mid[1] - wide / 2 * s + ny * off)
            box = _box_of(_corners(base, rot, wide, high), 0.3 * high)
            if not _hit(box, taken):
                taken.append(box)
                return base, rot
        return None
    pad, length, half = cfg["text_pad"] * high, seg.get("length") or math.dist(a, b), seg.get("half", 0.0)
    inner = seg.get("inner", 0.0)
    centre = seg.get("centre", 0.0) if half else 0.0                   # nửa bề dày nét tim ống gió (0: ống không có nét tim): chữ không được cắt nó
    near, far = [], []                                                 # độ lệch của đáy chữ so với tim đường, theo pháp tuyến (+: lên trên hoặc sang trái)
    if half and inner >= 0.5 * high + pad:                             # lòng ống gió đủ chứa chữ: chữ nằm giữa lòng ống (có nét tim thì lệch một phía của nét tim, xem `side`)
        room = min(inner - 0.5 * high - pad, high)
        near = [-0.5 * high]
        far = [-0.5 * high + room, -0.5 * high - room] if room >= 0.25 * high else []
        if half <= 1.2 * high:
            far += [half + 0.4 * high, -(half + 0.4 * high) - high]
    elif half:                                                         # ống gió hẹp: chữ nằm ngoài mép
        near = [half + 0.4 * high, -(half + 0.4 * high) - high]
        far = [half + 1.0 * high, -(half + 1.0 * high) - high] if half + 1.5 * high <= 2.1 * high else []
    else:
        near, far = [0.6 * high, -1.6 * high], [1.2 * high, -2.2 * high]
    slots = list(cfg["label_slots"])
    best = None
    for level in (pad, pad / 2, 0.0):                                  # khoảng hở đủ trước; chật quá mới hạ xuống nửa, rồi không hở (khung đặt vẫn rộng hơn chữ thật 25 %)
        side = [centre + level + 0.01, -(centre + level + 0.01) - high] if centre and inner >= high + centre + 2 * level + 0.02 else []   # có nét tim: chữ trong lòng ống, sát một bên nét tim
        for offs in (side, near, far):
            for t in slots:
                if t not in (0.5, 0.35, 0.65) and not (wide / 2 + pad <= t * length <= length - wide / 2 - pad):
                    continue                                           # chỗ thêm chỉ lấy khi cả chữ nằm trong đoạn
                for off in offs:
                    mid = (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)
                    base = (mid[0] - wide / 2 * c + nx * off, mid[1] - wide / 2 * s + ny * off)
                    box = _box_of(_corners(base, rot, wide, high), 0.3 * high)
                    fit = _Box.at_base(base, rot, wide, high)
                    if _hit(box, taken) or keep.text_hits(fit, level):
                        continue
                    n = keep.crossings(fit, level)
                    if n == 0:
                        taken.append(box)
                        return base, rot
                    if level == 0.0 and (best is None or n < best[0]):
                        best = (n, base, box)
    if best is None:
        return None
    taken.append(best[2])
    return best[1], rot


# ------------------------------------------------------------------ chữ không đè nét ống và chữ khác
EPS_MM = 0.01                                                          # chồng hay xuyên dưới 0,01 mm coi như chỉ chạm; khi ĐẶT chữ dùng `sheet.text_width` (nở 25 %), khi đo lại dùng `text_extent` (bề rộng thật)
_FONTS: dict = {}


def text_extent(text: str, high: float, std: dict) -> float:
    """Bề rộng THẬT (mm) của một dòng chữ cao `high` theo phông và hệ số bề rộng của mẫu; thiếu phông thì ước 0,52 chiều cao mỗi chữ (bằng `sheet.text_width` chia 1,25)."""
    key = (std["font"], round(high, 6), std["text_width"])
    try:
        if key not in _FONTS:
            from ezdxf.fonts import fonts
            _FONTS[key] = fonts.make_font(*key)
        return _FONTS[key].text_width(text)
    except Exception:
        return 0.52 * high * len(text)


class _Box:
    """Khung chữ nhật có hướng: tâm, góc quay (độ), bề rộng dọc chữ, chiều cao."""
    __slots__ = ("cx", "cy", "rot", "wide", "high")

    def __init__(self, cx: float, cy: float, rot: float, wide: float, high: float):
        self.cx, self.cy, self.rot, self.wide, self.high = cx, cy, rot, wide, high

    @classmethod
    def at_base(cls, base: tuple, rot: float, wide: float, high: float) -> "_Box":
        """Khung của dòng chữ có điểm đặt ở góc dưới trái (TEXT mặc định của bản vẽ)."""
        c, s = math.cos(math.radians(rot)), math.sin(math.radians(rot))
        return cls(base[0] + wide / 2 * c - high / 2 * s, base[1] + wide / 2 * s + high / 2 * c, rot, wide, high)

    def poly(self, grow: float = 0.0) -> list:
        """4 đỉnh theo vòng, nở thêm `grow` mỗi phía."""
        c, s = math.cos(math.radians(self.rot)), math.sin(math.radians(self.rot))
        w, h = self.wide / 2 + grow, self.high / 2 + grow
        return [(self.cx + sx * w * c - sy * h * s, self.cy + sx * w * s + sy * h * c) for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]


def _overlap(a: list, b: list) -> bool:
    """Hai khung có hướng chồng nhau quá EPS_MM (định lý trục phân cách); chỉ chạm cạnh thì không tính."""
    for poly in (a, b):
        for i in range(4):
            (x0, y0), (x1, y1) = poly[i], poly[(i + 1) % 4]
            ax, ay = y1 - y0, x0 - x1
            length = math.hypot(ax, ay) or 1.0
            pa = [(ax * p[0] + ay * p[1]) / length for p in a]
            pb = [(ax * p[0] + ay * p[1]) / length for p in b]
            if max(pa) <= min(pb) + EPS_MM or max(pb) <= min(pa) + EPS_MM:
                return False
    return True


def _seg_box_dist(p: tuple, q: tuple, box: _Box, grow: float = 0.0) -> float:
    """Khoảng cách (mm) từ đoạn p-q tới khung `box` nở thêm `grow`; 0 khi đoạn xuyên hoặc nằm trong khung."""
    c, s = math.cos(math.radians(box.rot)), math.sin(math.radians(box.rot))
    hw, hh = box.wide / 2 + grow, box.high / 2 + grow
    loc = lambda pt: ((pt[0] - box.cx) * c + (pt[1] - box.cy) * s, -(pt[0] - box.cx) * s + (pt[1] - box.cy) * c)
    (x0, y0), (x1, y1) = loc(p), loc(q)
    if abs(x0) <= hw and abs(y0) <= hh or abs(x1) <= hw and abs(y1) <= hh:
        return 0.0
    dx, dy, t0, t1, parallel_out = x1 - x0, y1 - y0, 0.0, 1.0, False
    for num, den in ((x0 + hw, -dx), (hw - x0, dx), (y0 + hh, -dy), (hh - y0, dy)):
        if abs(den) < 1e-12:
            parallel_out = parallel_out or num < 0
        elif den < 0:
            t0 = max(t0, num / den)
        else:
            t1 = min(t1, num / den)
    if not parallel_out and t0 <= t1:
        return 0.0

    def to_seg(x: float, y: float) -> float:
        l2 = dx * dx + dy * dy
        t = 0.0 if l2 < 1e-12 else max(0.0, min(1.0, ((x - x0) * dx + (y - y0) * dy) / l2))
        return math.hypot(x - (x0 + t * dx), y - (y0 + t * dy))

    to_box = lambda x, y: math.hypot(max(abs(x) - hw, 0.0), max(abs(y) - hh, 0.0))
    return min(to_box(x0, y0), to_box(x1, y1), *(to_seg(cx, cy) for cx, cy in ((-hw, -hh), (hw, -hh), (hw, hh), (-hw, hh))))


def dim_boxes(marks: list, hor: bool, line: float, side: float, tier: float, ann: float, paper: str, std: dict, keep=None, clear: float = 0.0, slide: float = 0.0) -> list:
    """Khung chữ của một chuỗi kích thước nếu đặt ở (phía, bậc): [{true, fit, text, shift, clash, rank}], mỗi mắt một bộ, đúng chỗ `sheet.add_chain` và AutoCAD ghi chữ.

    Đường ghi lệch khỏi `line` một khoảng `line_offset_mm` x tỉ lệ x bậc, về phía `side`; chữ nằm TRÊN đường ghi (kích thước ngang) hoặc bên TRÁI đường ghi (kích thước dọc, chữ quay 90 độ),
    cách đường ghi `gap_mm` x tỉ lệ cộng nửa chiều cao chữ; chữ làm tròn tới `round_mm`, mặc định nằm giữa mắt. Khung khi đặt dùng bề rộng nở 25 % của `sheet.text_width`.
    Có `keep` (`Keepout` của hệ): mỗi chữ bị vướng (cắt nét ống, đè chữ đã đặt hay chữ khác của chính chuỗi, với khoảng hở `clear`) thì được thử trượt dọc đường ghi, từng bước
    `slide` (mm; 0 là không trượt) về hai phía theo thứ tự gần giữa trước, tới khi cả chữ còn cách hai đầu mắt ít nhất một chiều cao chữ. shift là độ trượt (mm, + là sang phải hoặc lên trên),
    rank là mức khoảng hở phải dùng (0 đủ `clear`, 1 nửa, 2 không hở); clash cho biết chữ còn vướng ở mọi mức (khi đó giữ chỗ giữa mắt).
    """
    away, gap = std["dim"]["line_offset_mm"] * ann * tier * side, std["dim"]["gap_mm"] * ann
    high, rnd = sheet.text_height(paper, "small", std) * ann, std["dim"]["round_mm"]
    out = []
    for a, b in zip(marks, marks[1:]):
        if b - a <= 1e-6:
            continue
        text = f"{math.floor(abs(b - a) / rnd + 0.5) * rnd:.0f}"
        mid = (a + b) / 2
        true_w, fit_w = text_extent(text, high, std), sheet.text_width(text, high, std)
        make = lambda shift: ((_Box(mid + shift, line + away + gap + high / 2, 0.0, true_w, high), _Box(mid + shift, line + away + gap + high / 2, 0.0, fit_w, high)) if hor
                              else (_Box(line - away - gap - high / 2, mid + shift, 90.0, true_w, high), _Box(line - away - gap - high / 2, mid + shift, 90.0, fit_w, high)))
        own = [o["fit"] for o in out]
        clean = lambda fit, gap_mm: keep is None or not (keep.crossings(fit, gap_mm) or keep.text_hits(fit, gap_mm) or any(_overlap(fit.poly(gap_mm), o.poly()) for o in own))
        true, fit = make(0.0)
        shift, ok, rank = 0.0, clean(fit, clear), 0
        if not ok and keep is not None:
            room = (b - a - fit_w) / 2 - high
            step = max(slide, room / 40) if slide > 0 and room > 0 else 0.0
            for rank, gap_mm in enumerate((clear, clear / 2, 0.0)):    # khoảng hở đủ trước, chật quá mới hạ xuống nửa rồi không hở; mỗi mức thử giữa mắt rồi trượt
                found = clean(fit, gap_mm)
                k = 1
                while not found and step and k * step <= room:
                    for sign in (1.0, -1.0):
                        cand_true, cand_fit = make(sign * k * step)
                        if clean(cand_fit, gap_mm):
                            true, fit, shift, found = cand_true, cand_fit, sign * k * step, True
                            break
                    k += 1
                if found:
                    ok = True
                    break
        out.append({"true": true, "fit": fit, "text": text, "shift": shift, "clash": not ok, "rank": rank})
    return out


class Keepout:
    """Vật cản chữ của MỘT hệ trên tờ ống của nó: nét ống (đoạn kèm nửa bề dày, ống gió là hai mép) và khung chữ đã đặt (mã thiết bị, chữ kích thước, nhãn cỡ).

    Mỗi tờ ống chỉ hiện một hệ nên chữ chỉ có thể vướng nét và chữ của chính hệ đó. `crossings`, `text_hits` dùng khi chọn chỗ; `audit` đo lại bằng khung thật, không nở.
    """
    CELL = 2000.0

    def __init__(self, strokes: list):
        self.strokes, self.texts, self.grid = strokes, [], defaultdict(list)
        for i, (a, b, half) in enumerate(strokes):
            for cell in self._cells(min(a[0], b[0]) - half, min(a[1], b[1]) - half, max(a[0], b[0]) + half, max(a[1], b[1]) + half):
                self.grid[cell].append(i)

    @classmethod
    def _cells(cls, x0: float, y0: float, x1: float, y1: float) -> list:
        return [(gx, gy) for gx in range(int(x0 // cls.CELL), int(x1 // cls.CELL) + 1) for gy in range(int(y0 // cls.CELL), int(y1 // cls.CELL) + 1)]

    def crossings(self, box: _Box, clear: float = 0.0) -> int:
        """Số nét ống mà khung `box` cắt hoặc ở gần hơn nửa bề dày nét cộng `clear` (mm; âm là cho phép chạm sâu thêm)."""
        poly = box.poly(max(clear, 0.0))
        xs, ys = [p[0] for p in poly], [p[1] for p in poly]
        n, seen = 0, set()
        for cell in self._cells(min(xs), min(ys), max(xs), max(ys)):
            for i in self.grid.get(cell, ()):
                if i in seen:
                    continue
                seen.add(i)
                a, b, half = self.strokes[i]
                if (min(a[0], b[0]) - half > max(xs) or max(a[0], b[0]) + half < min(xs) or min(a[1], b[1]) - half > max(ys) or max(a[1], b[1]) + half < min(ys)):
                    continue
                if _seg_box_dist(a, b, box) < half + clear:
                    n += 1
        return n

    def text_hits(self, box: _Box, clear: float = 0.0) -> list:
        """Chỉ số các khung chữ đã đặt (khung khi đặt) mà `box` nở thêm `clear` chồng lên."""
        mine = box.poly(clear)
        return [k for k, t in enumerate(self.texts) if _near(mine, t["fit_poly"]) and _overlap(mine, t["fit_poly"])]

    def add(self, kind: str, true: _Box, fit: _Box, text: str = "", where=None) -> None:
        """Ghi một khung chữ đã đặt. kind: tag | dim | label. text, where: chữ và nơi đặt (chuỗi kích thước: (ngang?, đường, phía, bậc)), để báo chữ vướng."""
        self.texts.append({"kind": kind, "true": true, "true_poly": true.poly(), "fit_poly": fit.poly(), "text": text, "where": where})

    def audit(self) -> dict:
        """Đo lại bằng khung THẬT: {"dim": {n, a, b, c, any}, "label": {...}}. a = chữ cắt nét ống; b = chữ đè nhãn cỡ hoặc mã thiết bị khác; c = chữ đè chữ kích thước khác; any = số chữ vướng ít nhất một loại.
        Mã thiết bị chỉ làm vật cản, không tính vào số chữ."""
        spot = defaultdict(list)
        for j, t in enumerate(self.texts):
            xs, ys = [p[0] for p in t["true_poly"]], [p[1] for p in t["true_poly"]]
            for cell in self._cells(min(xs), min(ys), max(xs), max(ys)):
                spot[cell].append(j)
        rows = defaultdict(list)
        for j, t in enumerate(self.texts):
            mine = set()
            if self.crossings(t["true"], -EPS_MM):
                mine.add("a")
            xs, ys = [p[0] for p in t["true_poly"]], [p[1] for p in t["true_poly"]]
            for k in {k for cell in self._cells(min(xs), min(ys), max(xs), max(ys)) for k in spot.get(cell, ())} - {j}:
                other = self.texts[k]
                if _overlap(t["true_poly"], other["true_poly"]):
                    mine.add("c" if other["kind"] == "dim" else "b")
            rows[t["kind"]].append(mine)
        return {kind: {"n": len(rows[kind]), "a": sum("a" in m for m in rows[kind]), "b": sum("b" in m for m in rows[kind]), "c": sum("c" in m for m in rows[kind]),
                       "any": sum(1 for m in rows[kind] if m)} for kind in ("dim", "label")}


def _near(a: list, b: list) -> bool:
    """Hộp bao của hai đa giác có chồng nhau không (lọc nhanh trước khi so chính xác)."""
    return not (max(p[0] for p in a) < min(p[0] for p in b) or max(p[0] for p in b) < min(p[0] for p in a)
                or max(p[1] for p in a) < min(p[1] for p in b) or max(p[1] for p in b) < min(p[1] for p in a))


def main_cluster(items: list, cell_mm: float, keep: float) -> list:
    """Cờ "thuộc cụm chính" của từng phần tử [(x, y, trọng số)] theo mm.

    Chia mặt phẳng thành ô vuông `cell_mm`; các ô có phần tử nối nhau (kể cả chéo) thành một cụm, trọng số cụm là tổng trọng số (mét ống, mỗi ký hiệu một ít).
    Cụm có trọng số từ `keep` lần cụm nặng nhất trở lên được giữ: tờ có hai cánh nhà cách xa nhau vẫn giữ cả hai, còn mẫu nét trong bảng chú thích của bản thiết kế thì ra ngoài.
    """
    cells = defaultdict(float)
    for x, y, w in items:
        cells[(math.floor(x / cell_mm), math.floor(y / cell_mm))] += w
    label, weights = {}, []
    for start in sorted(cells):
        if start in label:
            continue
        label[start], todo, total = len(weights), [start], 0.0
        while todo:
            cx, cy = todo.pop()
            total += cells[(cx, cy)]
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    nb = (cx + dx, cy + dy)
                    if nb in cells and nb not in label:
                        label[nb] = len(weights)
                        todo.append(nb)
        weights.append(total)
    top = max(weights, default=0.0)
    return [weights[label[(math.floor(x / cell_mm), math.floor(y / cell_mm))]] >= keep * top for x, y, _ in items]


def locate_marks(point: tuple, axes: tuple | None, faces: tuple | None, reach_mm: float, min_mm: float, tol: float = 50.0) -> dict:
    """Kích thước định vị một thiết bị: {"x": (mốc, toạ độ x) | None, "y": (mốc, toạ độ y) | None}.

    Mốc x là trục đứng hoặc mặt tường đứng gần nhất trong tầm `reach_mm` tính tại đúng hàng của thiết bị; mốc y là trục ngang hoặc mặt tường ngang. Thiết bị sát mốc (dưới `min_mm`) thì không ghi.
    `axes` = (trục đứng, trục ngang) theo mm; `faces` = kết quả `es.split_faces`.
    """
    x, y = point
    out = {}
    for key, hor, here, there in (("x", True, x, y), ("y", False, y, x)):
        cand = [es._axis_at(a, hor, there) for a in ((axes[0] if hor else axes[1]).values() if axes else [])]
        cand += es._faces_at(faces, hor, there, tol)
        cand = [v for v in cand if abs(v - here) <= reach_mm]
        near = min(cand, key=lambda v: abs(v - here), default=None)
        out[key] = (near, here) if near is not None and abs(near - here) >= min_mm else None
    return out


# ------------------------------------------------------------------ nền kiến trúc từ PDF thiết kế
def background(page, qcfg: dict, cfg: dict, limit_x: float = 1e9) -> list:
    """Nét nền kiến trúc của tờ MEP: mọi nét của các lớp KHÔNG phải ống, ống gió, thang máng mà bước khối lượng đã đo (`quantity.is_candidate`) và không khớp `background.skip`.

    Trang xoay thì xoay về hướng nhìn trước khi đọc, để cùng hệ toạ độ với tuyến đo. Trả [danh sách điểm PDF].
    """
    from . import electrical as el
    from . import quantity
    skip = re.compile(cfg["background"]["skip"])
    keep = lambda la: not skip.search(la) and not quantity.is_candidate(la, qcfg)
    if page.rotation:
        page.remove_rotation()
    return [s["pts"] for s in el.read_strokes(page, keep) if s["box"][2] < limit_x and len(s["pts"]) >= 2]


# ------------------------------------------------------------------ bảng thống kê
def _size_key(size: str) -> tuple:
    return tuple(_numbers(size)) or (1e9,), size


def stats_rows(runs: list, devs: list, discipline: str, cfg: dict) -> dict:
    """Số liệu của bảng thống kê, tính từ dữ liệu vào (không đọc lại tệp đã vẽ).

    Trả {"pipes": [[hệ, mã, cỡ, số đoạn, mét, diện tích m2 | None]], "devices": [[tên, số cái]], "total_m": mét, "heads": {tô đặc, rỗng}}.
    Mét là tổng `m` của bước khối lượng (mét tim). Diện tích ống gió = chu vi x chiều dài của cỡ `rộng x cao`; cỡ đo trên hình không có chiều cao thì None (chưa đo).
    """
    names = {x["id"]: x["name"] for x in cfg["d"]["systems"]}
    order = list(names)
    agg = defaultdict(lambda: [0, 0.0, 0.0, True])
    for r in runs:
        key = (r["sid"], r["code"], r["size"])
        a = agg[key]
        a[0] += 1
        a[1] += r["m"]
        nums = _numbers(r["size"]) if r["cls"] == "ong_gio" and not r["size"].startswith("rộng") and r["size"] != UNSIZED else []
        if len(nums) >= 2:
            a[2] += 2 * (nums[0] + nums[1]) / 1000 * r["m"]
        elif r["cls"] == "ong_gio":
            a[3] = False
    pipes = []
    for (sid, code, size), (n, m, area, known) in sorted(agg.items(), key=lambda kv: (order.index(kv[0][0]) if kv[0][0] in order else 99, kv[0][1], _size_key(kv[0][2]))):
        duct = any(r["cls"] == "ong_gio" for r in runs if (r["sid"], r["code"], r["size"]) == (sid, code, size))
        pipes.append([names.get(sid, sid), code, size, n, round(m, 2), round(area, 2) if duct and known else None])
    units = Counter()
    for d in devs:
        units[d["name"]] += d["n"]
    heads = {"solid": sum(d["n"] for d in devs if d["head"] and d["shape"] == "dot"), "hollow": sum(d["n"] for d in devs if d["head"] and d["shape"] != "dot")}
    return {"pipes": pipes, "devices": sorted([n, c] for n, c in units.items()), "total_m": round(sum(r["m"] for r in runs), 2), "heads": heads}


# ------------------------------------------------------------------ ký hiệu
def draw_marker(space, shape: str, at: tuple, radius: float, attribs: dict, fill_radius: float | None = None) -> int:
    """Vẽ ký hiệu tại `at`: dot (chấm đặc, bề rộng `fill_radius`), ring (vòng tròn), box (ô vuông), box_x (ô vuông có đường chéo), ring_x (vòng tròn có dấu x), diamond (thoi). Trả số đối tượng đã ghi."""
    x, y = at
    if shape == "dot":
        sheet.add_dot(space.doc, space, at, fill_radius or radius, attribs["layer"])
        return 1
    if shape in ("ring", "ring_x"):
        space.add_circle(at, radius, dxfattribs=attribs)
        if shape == "ring_x":
            d = radius * math.sqrt(0.5)
            space.add_line((x - d, y - d), (x + d, y + d), dxfattribs=attribs)
            space.add_line((x - d, y + d), (x + d, y - d), dxfattribs=attribs)
            return 3
        return 1
    if shape == "diamond":
        space.add_lwpolyline([(x - radius, y), (x, y + radius), (x + radius, y), (x, y - radius)], close=True, dxfattribs=attribs)
        return 1
    space.add_lwpolyline([(x - radius, y - radius), (x + radius, y - radius), (x + radius, y + radius), (x - radius, y + radius)], close=True, dxfattribs=attribs)
    if shape == "box_x":
        space.add_line((x - radius, y - radius), (x + radius, y + radius), dxfattribs=attribs)
        space.add_line((x - radius, y + radius), (x + radius, y - radius), dxfattribs=attribs)
        return 3
    return 1


# ------------------------------------------------------------------ dựng tệp
def _mm_axes(axes: tuple | None, at) -> tuple | None:
    return ({n: (at(a), at(b)) for n, (a, b) in axes[0].items()}, {n: (at(a), at(b)) for n, (a, b) in axes[1].items()}) if axes else None


def build(path: Path, s: dict, page_pt: tuple, head: dict, discipline: str, opts: dict | None = None, nen: list | None = None, axes: tuple | None = None, walls: list | None = None) -> dict | None:
    """Dựng bộ shop chữa cháy hoặc ACMV của một tờ thành tệp .dxf nhiều layout. Tờ không có tuyến, thiết bị nào của bộ môn thì không ghi tệp và trả None.

    s: dữ liệu bước khối lượng của tờ ({"scale", "runs": [...], "dem": [...]}, toạ độ điểm PDF, đúng dạng `tuyen/<bộ>/<khoá>.json`). Chỉ phần của bộ môn được vẽ:
    tuyến và thiết bị của hệ khác bộ môn (không khớp hệ nào, kể cả `OTHER`) vẫn vào hệ `OTHER`, không bỏ lặng.
    page_pt: (rộng, cao) trang PDF. head: {no, title}. discipline: `fp` | `acmv`. opts: thiết lập của tờ trong cad-shop.json (paper, scale, no, rev, date, notes, title_block, std, và `shop`).
    nen: nét nền kiến trúc (điểm PDF). axes: (trục đứng, trục ngang). walls: mặt tường, cột [(đầu, cuối)] theo điểm PDF, làm mốc cho chuỗi kích thước.
    """
    opts = opts or {}
    cfg = shop_cfg(discipline, opts.get("shop"))
    dcfg = cfg["d"]
    std = sheet.standard(opts.get("std"))
    width, height = page_pt
    k = PT_MM * s["scale"]
    at = lambda p: (p[0] * k, (height - p[1]) * k)
    systems = {x["id"]: x for x in dcfg["systems"]}
    runs = prepare_runs(s.get("runs") or [], at, dcfg, cfg)
    devs = prepare_devices(s.get("dem") or [], at, dcfg, cfg)
    items = [((r["a"][0] + r["b"][0]) / 2, (r["a"][1] + r["b"][1]) / 2, math.dist(r["a"], r["b"])) for r in runs] + [(d["p"][0], d["p"][1], cfg["cluster_device_mm"] * d["n"]) for d in devs]
    main = main_cluster(items, cfg["cluster_cell_mm"], cfg["cluster_keep"])   # cụm chính của bản vẽ; mẫu nét, ký hiệu trong bảng chú thích của bản thiết kế nằm ngoài cụm: vẫn vẽ và vẫn đếm, nhưng không kéo rộng vùng vẽ
    in_runs, in_devs = main[: len(runs)], main[len(runs):]
    outside_runs, outside = sum(1 for k in in_runs if not k), sum(d["n"] for d, k in zip(devs, in_devs) if not k)
    drawn = [[r["a"], r["b"]] for r, k in zip(runs, in_runs) if k] + [[d["p"]] for d, k in zip(devs, in_devs) if k]
    if not drawn:                                                      # tờ không có gì của bộ môn: không xuất bản shop rỗng, dọn tệp của lượt trước
        for old in (path, path.with_suffix(".dwg")):
            old.unlink(missing_ok=True)
        return None
    plan = sheet.fit((width * PT_MM, height * PT_MM), s["scale"], es._extent(drawn), std, paper=opts.get("paper"), force_scale=opts.get("scale"))
    paper, overall, ext = plan["paper"], plan["scale"], plan["extent"]
    vb = sheet.view_box(paper, std)
    room = (vb[2] - vb[0], vb[3] - vb[1])
    fine = es.detail_scale(overall, cfg, std) if cfg.get("parts", True) else None
    parts = es.tiles(ext, room, fine, cfg["max_parts"]) if fine else []
    if len(parts) < 2:
        fine, parts = None, []
    ann = fine or overall                                              # chữ, kích thước, ký hiệu trong Model đọc ở tỉ lệ này

    doc = sheet.new_document(std)
    msp = doc.modelspace()
    table = cfg["layer_table"]
    on = lambda name, aci=8, weight=15: sheet.layer(doc, name, aci, weight, table)
    present = [sid for sid in systems if any(r["sid"] == sid for r in runs) or any(d["sid"] == sid for d in devs)]
    lay = {sid: {**{role: cfg["layers"][role].format(id=sid) for role in ROLES}, "sym": systems[sid]["sym"]} for sid in systems}
    small = sheet.text_height(paper, "small", std) * ann
    stats = Counter()
    cen = cfg["centre"]
    cen_on, cen_half = bool(cen.get("on", True)), cen["width_mm"] * ann / 2   # nét tim ống gió: bật hay tắt, nửa bề dày (mm của Model)
    anchors = defaultdict(list)                                        # chân gióng của mọi kích thước, theo hệ: nét tim ống gió phải có đỉnh ở đây
    strokes = defaultdict(list)                                        # nét ống của từng hệ, đúng như vẽ ở dưới: vật cản khi đặt chữ
    for r in runs:
        length = math.dist(r["a"], r["b"])
        if r["edge"]:
            nx, ny, half = -(r["b"][1] - r["a"][1]) / length, (r["b"][0] - r["a"][0]) / length, r["edge"] / 2
            strokes[r["sid"]] += [((r["a"][0] + sg * half * nx, r["a"][1] + sg * half * ny), (r["b"][0] + sg * half * nx, r["b"][1] + sg * half * ny), cfg["edge_weight_mm"] * ann / 2) for sg in (1, -1)]
            if cen_on:                                                 # nét tim cũng là nét ống: chữ phải tránh nó
                strokes[r["sid"]].append((r["a"], r["b"], cen_half))
        else:
            strokes[r["sid"]].append((r["a"], r["b"], r["width"] * ann / 2))
    keeps = {sid: Keepout(strokes[sid]) for sid in systems}
    clear = cfg["text_pad"] * small                                    # khoảng hở tối thiểu giữa chữ với nét ống và chữ khác

    slide = cfg["dim_slide_step"] * small if cfg["dim_slide"] else 0.0

    def chain_cost(sid: str, marks: list, hor: bool, line: float):
        return lambda side, tier: sum(100 * b["clash"] + b["rank"] for b in dim_boxes(marks, hor, line, side, tier, ann, paper, std, keeps[sid], clear, slide))

    def chain_put(sid: str, marks: list, hor: bool, line: float, spot: tuple) -> int:
        """Ghi chuỗi kích thước (như `sheet.add_chain`); chữ bị trượt khỏi giữa mắt thì đặt bằng `location` để AutoCAD giữ đúng chỗ."""
        boxes = dim_boxes(marks, hor, line, spot[0], spot[1], ann, paper, std, keeps[sid], clear, slide)
        style, attribs = sheet.dim_style(doc, paper, ann, std), sheet.layer(doc, lay[sid]["dim"], cfg["colors"]["dim"])
        away, spans = std["dim"]["line_offset_mm"] * ann * spot[1] * spot[0], [(a, b) for a, b in zip(marks, marks[1:]) if b - a > 1e-6]
        for (a, b), box in zip(spans, boxes):
            anchors[sid] += [(a, line), (b, line)] if hor else [(line, a), (line, b)]   # hai chân gióng của kích thước này
            where = (box["true"].cx, box["true"].cy) if box["shift"] else None
            if hor:
                msp.add_linear_dim(base=(a, line + away), p1=(a, line), p2=(b, line), angle=0, location=where, dimstyle=style, dxfattribs=attribs).render()
            else:
                msp.add_linear_dim(base=(line - away, a), p1=(line, a), p2=(line, b), angle=90, location=where, dimstyle=style, dxfattribs=attribs).render()
            keeps[sid].add("dim", box["true"], box["fit"], box["text"], (hor, round(line), spot[0], spot[1], box["shift"]))
            stats["dim_slid"] += 1 if box["shift"] else 0
        return len(spans)

    # nền kiến trúc: một khối trên lớp nền của mẫu
    bg = cfg["background"]
    if nen and bg.get("on", True):
        blk = doc.blocks.new(bg["block"])
        for q in nen:
            blk.add_lwpolyline([at(p) for p in q], dxfattribs={"layer": "0"})
        msp.add_blockref(bg["block"], (0, 0), dxfattribs=on(bg["layer"], 8))
        stats["background"] = len(nen)

    # lưới trục: đường trục và đầu trục ở hai đầu
    if axes and cfg.get("grid", True):
        grid, heads_layer = std["layers"]["grid"], std["layers"]["grid_head"]
        block = cfg["grid_head"][sheet.group_of(paper, std)]
        ltype = next((n for n in cfg["grid_linetypes"] if n in doc.linetypes), "Continuous")
        for name, (a, b) in sorted({**axes[0], **axes[1]}.items()):
            pa, pb = at(a), at(b)
            msp.add_line(pa, pb, dxfattribs={**on(grid, 234), "linetype": ltype, "ltscale": overall * cfg["grid_ltscale"]})
            for p in (pa, pb):
                if block in doc.blocks:
                    msp.add_blockref(block, p, dxfattribs={**on(heads_layer, 234), "xscale": overall, "yscale": overall}).add_auto_attribs({"X": name})
                else:
                    msp.add_circle(p, 4.0 * overall, dxfattribs=on(heads_layer, 234))
                    sheet.add_note(doc, msp, name, (p[0] - 1.5 * overall, p[1] - 1.5 * overall), paper, overall, heads_layer, std, role="mid", color=234)
            stats["axes"] += 1

    # tuyến ống: ống một nét đậm theo cỡ; ống gió hai mép theo bề rộng đọc từ cỡ
    pipe_m, size_m = Counter(), defaultdict(Counter)
    for r in runs:
        sys_ = systems[r["sid"]] if r["sid"] in systems else systems["OTHER"]
        la = on(r["layer"], sys_.get("layer_color", 7), 15)
        a, b = r["a"], r["b"]
        length = math.dist(a, b)
        if r["edge"]:
            nx, ny = -(b[1] - a[1]) / length, (b[0] - a[0]) / length
            half = r["edge"] / 2
            for sign in (1, -1):
                msp.add_lwpolyline([(a[0] + sign * half * nx, a[1] + sign * half * ny), (b[0] + sign * half * nx, b[1] + sign * half * ny)],
                                   dxfattribs={**la, "const_width": cfg["edge_weight_mm"] * ann})
            stats["duct_edges"] += 2
        else:
            msp.add_lwpolyline([a, b], dxfattribs={**la, "const_width": r["width"] * ann})
        stats["runs"] += 1
        stats[f"runs:{r['sid']}"] += 1
        pipe_m[r["sid"]] += r["m"]
        size_m[r["sid"]][r["size"]] += r["m"]
        if r["size"] == UNSIZED:
            stats[f"unsized:{r['sid']}"] += 1

    # ký hiệu: đầu phun, thiết bị, van, miệng gió; mã thiết bị cạnh ký hiệu
    radius, dot = cfg["symbol_mm"] / 2 * ann, cfg["head_dot_mm"] * ann
    taken = []
    for d in devs:
        la = on(lay[d["sid"]]["sym"], systems[d["sid"]].get("sym_color", 15), 15)
        draw_marker(msp, d["shape"], d["p"], radius, la, dot)
        stats["devices"] += 1
        stats[f"dev:{d['sid']}"] += d["n"]
        stats["drawn_" + d["shape"]] += 1
        if d["tag"]:
            wide = sheet.text_width(d["tag"].upper(), small, std)
            where = (d["p"][0] + radius + cfg["tag_gap_mm"] * ann, d["p"][1] + radius * 0.4)
            sheet.add_note(doc, msp, d["tag"], where, paper, ann, lay[d["sid"]]["tag"], std, color=cfg["colors"]["note"])
            taken.append(_box_of(_corners(where, 0.0, wide, small), 0.3 * small))
            keeps[d["sid"]].add("tag", _Box.at_base(where, 0.0, text_extent(d["tag"].upper(), small, std), small), _Box.at_base(where, 0.0, wide, small), d["tag"].upper())
            stats["tags"] += 1

    # nhãn cỡ trên từng đoạn: đặt trước kích thước vì nhãn phải nằm sát đoạn của nó (ít chỗ thử hơn kích thước); tránh nét ống, mã thiết bị và nhãn đã đặt, kích thước tránh nhãn
    spans = merge_labels(runs, cfg)
    for seg in spans:
        stats[f"qualifying:{seg['sid']}"] += 1
        wide = sheet.text_width(seg["text"].upper(), small, std)
        seg["inner"] = max(0.0, seg["half"] - cfg["edge_weight_mm"] * ann / 2) if seg["half"] else 0.0
        seg["centre"] = cen_half if cen_on and seg["half"] else 0.0
        spot = place_label(seg, wide, small, taken, keeps[seg["sid"]], cfg)
        if spot is None:
            stats[f"label_skipped:{seg['sid']}"] += 1
            continue
        sheet.add_note(doc, msp, seg["text"], spot[0], paper, ann, lay[seg["sid"]]["note"], std, rotation=spot[1], color=cfg["colors"]["note"])
        keeps[seg["sid"]].add("label", _Box.at_base(spot[0], spot[1], text_extent(seg["text"].upper(), small, std), small), _Box.at_base(spot[0], spot[1], wide, small), seg["text"].upper())
        stats[f"labels:{seg['sid']}"] += 1

    # kích thước: chuỗi dọc tuyến bám nút (đầu phun, thiết bị trên tuyến), trục, mặt tường; rồi kích thước định vị
    mm_axes = _mm_axes(axes, at)
    away, dim_gap = std["dim"]["line_offset_mm"] * ann, cfg.get("dim_gap_mm", 6.0) * ann
    faces = es.split_faces([(at(a), at(b)) for a, b in walls or []], cfg["wall_min_mm"]) if cfg.get("wall_ties", True) else ([], [])
    wall_reach, wall_tol = (cfg["wall_reach_mm"] if faces[0] or faces[1] else 0.0), cfg.get("wall_tol_mm", 50.0)
    stats["wall_faces"] = len(faces[0]) + len(faces[1])
    for sid in present:
        legs = [(r["a"], r["b"]) for r in runs if r["sid"] == sid]
        merged, oblique = es.conduit_runs(legs, cfg["run_tol_mm"], cfg["run_gap_mm"])
        stats[f"chain_runs:{sid}"], stats[f"oblique:{sid}"] = len(merged), oblique
        for want, snap in (("head", cfg["node_snap_mm"]["head"]), ("device", cfg["node_snap_mm"]["device"])):
            mine = [d["p"] for d in devs if d["sid"] == sid and d["head"] == (want == "head")]
            stats[f"attached:{sid}"] += attach_nodes(merged, mine, snap)
        long_runs = [r for r in merged if r["hi"] - r["lo"] >= cfg["chain_min_run_mm"]]
        stats[f"short_runs:{sid}"] = len(merged) - len(long_runs)
        placed = []                                                    # đường ghi đã đặt của hệ này, để kích thước sau không đè lên, không ghi lại
        for run in long_runs:                                          # lượt một: chuỗi dọc từng tuyến
            marks = es.chain_marks(run, mm_axes, cfg["dim_min_mm"], cfg["grid_reach_mm"], faces, wall_reach, wall_tol)
            xs = [x for x, _ in marks]
            spot = es.place_chain(placed, run["hor"], run["line"], xs, away, dim_gap, cfg["run_gap_mm"], tiers=cfg["dim_tiers"], strict=True, cost=chain_cost(sid, xs, run["hor"], run["line"])) if marks else None
            if marks and spot is None:
                stats[f"merged:{sid}"] += 1
            elif spot is False:                                        # hết chỗ ở mọi bậc: bỏ chuỗi này thay vì ghi đè lên chuỗi khác
                stats[f"unplaced:{sid}"] += len(marks) - 1
            if spot:
                stats[f"dims:{sid}"] += chain_put(sid, xs, run["hor"], run["line"], spot)
                stats[f"tied:{sid}"] += sum(1 for _, is_axis in (marks[0], marks[-1]) if is_axis)
        for run in long_runs:                                          # lượt hai: kích thước định vị vuông góc của tuyến dài
            off = es.offset_mark(run, mm_axes, cfg["dim_min_mm"], cfg["grid_reach_mm"], faces, wall_reach, wall_tol) if run["hi"] - run["lo"] >= cfg["offset_min_run_mm"] else None
            spot = es.place_chain(placed, not run["hor"], run["lo"], sorted(off), away, dim_gap, cfg["run_gap_mm"], first=1.0 if run["hor"] else -1.0, tiers=cfg["dim_tiers"], strict=True,
                                  cost=chain_cost(sid, sorted(off), not run["hor"], run["lo"])) if off else None
            if off and spot is None:
                stats[f"merged:{sid}"] += 1
            elif spot is False:
                stats[f"unplaced:{sid}"] += 1
            if spot:
                stats[f"dims:{sid}"] += chain_put(sid, sorted(off), not run["hor"], run["lo"], spot)
                stats[f"offsets:{sid}"] += 1
        for d in (d for d in devs if d["sid"] == sid and d["locate"]):  # lượt ba: định vị thiết bị có mã ra trục hoặc mặt tường, hai phương
            found = locate_marks(d["p"], mm_axes, faces if wall_reach else None, cfg["locate_reach_mm"], cfg["dim_min_mm"], wall_tol)
            for way, hor in (("x", True), ("y", False)):
                mark = found[way]
                if not mark:
                    continue
                line = d["p"][1] if hor else d["p"][0]
                two = sorted(mark)
                spot = es.place_chain(placed, hor, line, two, away, dim_gap, cfg["run_gap_mm"], tiers=cfg["dim_tiers"], strict=True, cost=chain_cost(sid, two, hor, line))
                if spot is None:
                    stats[f"merged:{sid}"] += 1
                    continue
                if spot is False:
                    stats[f"unplaced:{sid}"] += 1
                    continue
                stats[f"dims:{sid}"] += chain_put(sid, two, hor, line, spot)
                stats[f"located:{sid}"] += 1

    # nét tim ống gió (DI-20): ống gió chỉ vẽ hai mép nên ở tim không có nét nào, mà kích thước neo ở tim; bộ đọc CAD thứ hai báo điểm neo lơ lửng. Vẽ nét tim mảnh, kiểu Center, lớp `<lớp ống>-CENTER`
    # như bộ shop mẫu của nhà thầu; mỗi tuyến một nét có đỉnh ở mọi chân gióng nằm trên nó. Vẽ sau cùng vì chân gióng chỉ biết sau khi kích thước đã đặt.
    if cen_on:
        ltype = next((n for n in cen["linetypes"] if n in doc.linetypes), "Continuous")
        for r in runs:
            if r["edge"]:
                la = on(centre_layer(r["layer"], cfg), cen["color"], cen["weight"])
                cline = msp.add_lwpolyline(centre_vertices(r["a"], r["b"], anchors[r["sid"]], cfg["run_tol_mm"]),
                                          dxfattribs={**la, "const_width": cen["width_mm"] * ann, "linetype": ltype, "ltscale": cen["ltscale"]})   # mẫu đặt PSLTSCALE = 1: bước nét tính theo mm GIẤY, không nhân tỉ lệ
                cline.dxf.flags |= 128                                  # nét đứt chạy liền qua các đỉnh
                stats["duct_centre"] += 1

    clash = {sid: keeps[sid].audit() for sid in present}               # chữ còn cắt nét ống hay chữ khác sau khi đã tránh hết mức: đếm, không giấu
    n_clash = sum(v["any"] for c in clash.values() for v in c.values())

    # kích thước lưới trục: chuỗi giữa các trục và kích thước tổng, ở phía đầu trục
    if mm_axes and cfg.get("grid_dims", True):
        inset = cfg["grid_dim_inset_mm"] * overall
        for hor, tab in ((True, mm_axes[0]), (False, mm_axes[1])):
            if len(tab) < 2:
                continue
            ends = [max(a, b, key=lambda p: p[1 if hor else 0]) for a, b in tab.values()]
            line = min(p[1 if hor else 0] for p in ends) - inset
            marks = sorted(es._axis_at(a, hor, line) for a in tab.values())
            stats["grid_dims"] += sheet.add_chain(doc, msp, marks, hor, line, paper, overall, cfg["grid_dim_layer"], std, 111, side=-1.0 if hor else 1.0, tier=.6)
            if len(marks) > 2:
                stats["grid_dims"] += sheet.add_chain(doc, msp, [marks[0], marks[-1]], hor, line, paper, overall, cfg["grid_dim_layer"], std, 111, side=1.0 if hor else -1.0, tier=.6)

    # ---------------- các tờ
    sys_layers = {sid: sorted({r["layer"] for r in runs if r["sid"] == sid} | ({centre_layer(r["layer"], cfg) for r in runs if r["sid"] == sid and r["edge"]} if cen_on else set())) for sid in systems}
    every = {"pipe": [x for sid in systems for x in sys_layers[sid]], **{role: [lay[sid][role] for sid in systems] for role in (*ROLES, "sym")}}
    titles, design = {**cfg["titles"], **{x: dcfg[x] for x in ("cover", "devices", "pipes", "stats")}}, str(head.get("title", "")).split(" / ")[0].strip()
    no, rows, n = opts.get("no") or head.get("no", ""), [], [0]
    base_head = {"rev": opts.get("rev"), "date": opts.get("date", ""), "title_block": opts.get("title_block")}
    notes = opts.get("notes") if opts.get("notes") is not None else [x.format(no=head.get("no", "")) for x in cfg["notes"]]

    def add(kind: str, title: str, scale=None, extent=None, frozen=(), keyplan=None, body=True, lines=None, mark="", group=""):
        n[0] += 1
        name = "BIA" if kind == "cover" else f"{n[0] - 1:02d}"
        number = f"{no}-{name}" if no else name
        full = f"{title} - {design}" if design and kind not in ("cover", "list", "legend", "stats") else title
        pl = {**plan, "scale": scale or overall, "extent": list(extent or ext)}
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
        return psp

    add("cover", titles["cover"], body=False, lines=[x for x in (("SHOP DRAWING", "large"), (titles["cover"], "large"), (design, "mid"), (f"SỐ HIỆU: {no}" if no else "", "mid")) if x[0]])
    list_psp = add("list", titles["list"], body=False)
    legend_psp = add("legend", titles["legend"], body=False)
    stats_psp = add("stats", titles["stats"], body=False)

    hide = lambda *names: tuple(dict.fromkeys(x for x in names if x))
    add("devices", titles["devices"], frozen=hide(*every["pipe"], *every["note"], *every["dim"]))
    for sid in present:
        if not any(r["sid"] == sid for r in runs):
            continue                                                   # hệ chỉ có thiết bị: đã nằm ở tờ bố trí thiết bị
        others = [x for other in systems if other != sid for x in (*sys_layers[other], *(lay[other][role] for role in (*ROLES, "sym")))]
        title = titles["pipes"].format(system=systems[sid]["name"].upper())
        if parts:
            add("pipes", title, frozen=hide(*others), group=sid)
            for i, part in enumerate(parts):
                add("part", titles["part"].format(title=title, n=i + 1), scale=fine, extent=part, frozen=hide(*others), mark=f"{i + 1:02d}", group=sid,
                    keyplan={"extent": ext, "mark": part, "frozen": hide(*every["pipe"], *every["sym"], *every["tag"], *every["note"], *every["dim"])})
        else:
            add("pipes", title, frozen=hide(*others), group=sid)

    # danh mục bản vẽ
    x0, y0, x1, y1 = sheet.drawing_area(paper, std)
    pad, wide = std["viewport_pad_mm"], min(x1 - x0 - 2 * std["viewport_pad_mm"], std["table_width_mm"])
    cols = [wide * f for f in (.06, .26, .50, .09, .09)]
    body_rows = [[i + 1, r["no"], r["title"], f"1:{r['scale']:g}" if r["scale"] else "-", r["paper"]] for i, r in enumerate(rows)]
    sheet.add_table(doc, list_psp, (x0 + pad, y1 - pad), cols, [["STT", "SỐ HIỆU BẢN VẼ", "TÊN BẢN VẼ", "TỶ LỆ", "KHỔ"], *body_rows], paper, std)

    # bảng thống kê: ống theo hệ và cỡ, rồi thiết bị theo tên
    st = stats_rows(runs, devs, discipline, cfg)
    cell = 2.6 * sheet.text_height(paper, "mid", std)
    room_rows = max(2, int((y1 - y0 - 2 * pad) / cell) - 4)
    duct = any(r["cls"] == "ong_gio" for r in runs)
    head_row = ["STT", "HỆ", "MÃ", "CỠ", "SỐ ĐOẠN", "CHIỀU DÀI (M)"] + (["DIỆN TÍCH (M2)"] if duct else [])
    pipe_rows = [[i + 1, p[0], p[1] or "-", p[2], p[3], f"{p[4]:.2f}"] + ([f"{p[5]:.2f}" if p[5] is not None else "CHƯA ĐO"] if duct else []) for i, p in enumerate(st["pipes"])]
    total_row = ["", cfg["stats_total"], "", "", len(runs), f"{st['total_m']:.2f}"] + ([""] if duct else [])
    take = min(len(pipe_rows), max(1, room_rows - len(st["devices"]) - 4))
    pcols = [wide * f for f in ((.06, .20, .10, .16, .12, .16, .20) if duct else (.06, .26, .12, .20, .16, .20))]
    foot = sheet.add_table(doc, stats_psp, (x0 + pad, y1 - pad), pcols, [head_row, *pipe_rows[:take], total_row], paper, std)
    dev_rows = [[i + 1, d[0], d[1]] for i, d in enumerate(st["devices"])][: max(1, int((foot - y0 - pad) / cell) - 2)]
    if dev_rows:
        sheet.add_table(doc, stats_psp, (x0 + pad, foot - cell), [wide * .06, wide * .74, wide * .20], [["STT", "THIẾT BỊ, ĐẦU PHUN, VAN, MIỆNG GIÓ", "SỐ LƯỢNG"], *dev_rows], paper, std)
    cut = (len(pipe_rows) - take) + (len(st["devices"]) - len(dev_rows))
    if cut:
        stats_psp.add_text(f"CÒN {cut} DÒNG CHƯA IN TRONG BẢNG.", height=sheet.text_height(paper, "small", std), dxfattribs={**sheet.layer(doc, std["layers"]["text"], 254), **sheet.text_attribs(doc, paper, "small", std)}).set_placement((x0 + pad, y0 + pad))
    stats["stats_cut"] = cut

    # bảng ký hiệu: mỗi loại ký hiệu và mỗi mẫu nét ống một dòng, kèm hình của chính nó
    count = Counter()
    first = {}
    for d in devs:
        count[d["name"]] += d["n"]
        first.setdefault(d["name"], d)
    order = sorted(count)
    line_rows = sorted({(r["layer"], r["sid"]) for r in runs})
    fit_rows = max(1, int((y1 - y0 - 2 * pad) / cell) - 2)
    legend_rows = [[i + 1, "", name, systems[first[name]["sid"]]["name"], count[name]] for i, name in enumerate(order)]
    legend_rows += [[len(legend_rows) + i + 1, "", f"ỐNG THEO LỚP {lay_name}", systems[sid]["name"], "-"] for i, (lay_name, sid) in enumerate(line_rows)]
    legend_total, legend_rows = len(legend_rows), legend_rows[:fit_rows]
    lcols = [wide * f for f in (.06, .12, .52, .18, .12)]
    sheet.add_table(doc, legend_psp, (x0 + pad, y1 - pad), lcols, [["STT", "KÝ HIỆU", "TÊN", "HỆ", "SỐ LƯỢNG"], *legend_rows], paper, std, row_mm=cell)
    for i, row in enumerate(legend_rows):
        centre = (x0 + pad + lcols[0] + lcols[1] / 2, y1 - pad - (i + 1.5) * cell)
        if i < len(order):
            d = first[order[i]]
            la = on(lay[d["sid"]]["sym"], systems[d["sid"]].get("sym_color", 15), 15)
            draw_marker(legend_psp, d["shape"], centre, .25 * cell, la, .18 * cell)
        else:
            lay_name, sid = line_rows[i - len(order)]
            legend_psp.add_lwpolyline([(centre[0] - .35 * lcols[1], centre[1]), (centre[0] + .35 * lcols[1], centre[1])], dxfattribs={**on(lay_name, 7, 15), "const_width": 0.45})
    tail = [f"Còn {legend_total - len(legend_rows)} dòng chưa in trong bảng." if legend_total > len(legend_rows) else "",
            f"Còn {n_clash} chữ kích thước, nhãn cỡ chạm nét ống hay chữ khác (ống dày đặc), đã đếm trong bảng kê." if n_clash else "",
            *(cfg.get("legend_notes") or [])]
    for i, line in enumerate(x for x in tail if x):
        legend_psp.add_text(line.upper(), height=sheet.text_height(paper, "small", std), dxfattribs={**sheet.layer(doc, std["layers"]["text"], 254), **sheet.text_attribs(doc, paper, "small", std)}
                            ).set_placement((x0 + pad, y1 - pad - (len(legend_rows) + 1.8 + .9 * i) * cell))

    doc.layouts.set_active_layout(next(r["layout"] for r in rows if r["kind"] == "devices"))
    sheet.fit_model_view(doc)                                          # tab Model mở ra thấy ngay bản vẽ
    doc.saveas(path)
    out_stats = {key: stats[key] for key in stats}
    return {**{key: plan[key] for key in ("paper", "scale", "design_paper", "design_scale", "fits", "notes")}, "discipline": discipline, "layout": next(r["layout"] for r in rows if r["kind"] == "devices"),
            "dxf": path.name, "detail_scale": fine, "n_parts": len(parts), "systems": present, "page_pt": [width, height], "extent": [round(v, 1) for v in ext], "layouts": rows,
            "legend_rows": len(legend_rows), "legend_total": legend_total, "stats_cut": stats["stats_cut"],
            "counts": {**{key: stats[key] for key in ("background", "axes", "runs", "duct_edges", "duct_centre", "devices", "tags", "grid_dims", "wall_faces")}, "outside_extent": outside, "outside_runs": outside_runs},
            "runs": {sid: {"n": stats[f"runs:{sid}"], "m": round(pipe_m[sid], 2), "unsized": stats[f"unsized:{sid}"], "chain_runs": stats[f"chain_runs:{sid}"], "oblique": stats[f"oblique:{sid}"],
                           "short": stats[f"short_runs:{sid}"], "attached": stats[f"attached:{sid}"], "tied": stats[f"tied:{sid}"], "offsets": stats[f"offsets:{sid}"],
                           "located": stats[f"located:{sid}"], "merged": stats[f"merged:{sid}"], "unplaced": stats[f"unplaced:{sid}"]} for sid in present},
            "dims": {sid: stats[f"dims:{sid}"] for sid in present}, "text_clash": clash, "dim_slid": stats["dim_slid"],
            "labels": {sid: {"n": stats[f"labels:{sid}"], "skipped": stats[f"label_skipped:{sid}"], "qualifying": stats[f"qualifying:{sid}"]} for sid in present},
            "pipe_m": {sid: {z: round(v, 2) for z, v in sorted(size_m[sid].items())} for sid in present},
            "devices": {sid: stats[f"dev:{sid}"] for sid in present}, "heads": st["heads"], "total_m": st["total_m"], "stats": st, "all_counters": out_stats}
