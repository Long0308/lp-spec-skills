# -*- coding: utf-8 -*-
"""THIẾT BỊ TRÊN TƯỜNG (DI-35) và MẶT CẮT TƯỜNG (DI-24) của bộ shop điện, theo tờ 1.2 và 1.12–1.15 của bộ shop căn hộ mẫu và tờ 03, 04 của bộ thiết bị trên tường hầm mẫu.

Đọc trên tờ mẫu (26/12/2026, PDF in từ bản sao, đọc bằng mắt; ghi chú đo ở C:/dev/tmp-lpspec/di40/do-mau.md):
  - TỜ THIẾT BỊ TRÊN TƯỜNG: thiết bị gắn tường (ổ cắm, công tắc, bộ điều khiển, hộp nối) có CHUỖI KÍCH THƯỚC DỌC TƯỜNG nối tiếp từ góc tường qua tâm từng thiết bị
    (căn hộ: 300 · 680 · 200 · 100 · 4150; hầm: 200 · 620 · 40 · 190 · 200 · 200). Căn hộ: mỗi cụm thiết bị sát nhau có KHUNG NÉT ĐỨT phóng to đặt cạnh, trong khung
    vẽ mặt đứng từng thiết bị xếp theo cao độ, mỗi hàng ghi `FFL + 300` kèm tam giác cao độ (cao nhất ở trên), một đường dẫn nối khung với cụm; cạnh cụm ghi nhãn ống
    đứng trong tường `PVC 2xD20`; bong bóng số mặt cắt đặt ở bức tường được vẽ mặt cắt. Hầm: ghi `H=FFL+300` cạnh từng thiết bị, không khung phóng to.
  - TỜ MẶT CẮT: hai hình một tờ; mỗi hình là một bức tường nhìn từ trong phòng: khung tường, mặt đứng thiết bị đúng vị trí dọc tường và cao độ, mỗi thiết bị một ống
    THẲNG ĐỨNG từ trần xuống hộp, hai hộp cạnh nhau nối bằng đoạn ngang, mỗi ống một nhãn dây có mũi dẫn, bó ống sát trần khoanh elip ghi `PVC D20`, chuỗi kích thước
    ngang dưới chân tường (480 · 1900 · 480 · 1310), các cao độ lắp ở bên phải (300 · 650 · 810), tiêu đề `MẶT CẮT 1`. Nền nội thất mờ của mẫu KHÔNG có nguồn trong hồ sơ
    cơ điện: lõi chỉ vẽ khung tường.

Quy định: khối `electrical.shop.wall_sheet` và `electrical.shop.wall_sections` của profile (ghi chú `_wall_sheet`, `_wall_sections` trong tokens.json). Cao độ lắp theo loại lấy ở
`electrical.shop.heights` (người dùng trả lời qua shop_questions); loại chưa có cao độ thì KHÔNG ghi và đếm vào `missing_heights`. Chiều cao tầng `wall_sections.storey_mm` cũng
do người dùng trả lời; chưa có thì không vẽ mặt cắt và ghi lý do trong bảng kê.

  is_wall(kind, mount, kinds)                 thiết bị gắn tường: loại trong danh sách, hoặc kiểu lắp ghi "tường"
  attach(devices, faces, snap_mm, tol)        gán từng thiết bị vào mặt tường gần nhất; tường = đoạn mặt tường giữa hai mặt vuông góc cắt qua, theo phía phòng
  clusters(wall, cluster_mm)                  gom thiết bị cùng tường sát nhau thành cụm
  wall_chain(wall, faces, min_mm, reach, tol) mốc chuỗi kích thước dọc tường (dùng lại electrical_shop.chain_marks)
  height_rows(devices, heights)               (các hàng cao độ giảm dần, loại thiếu cao độ)
  conduits_to(cluster, …)                     số ống đi xuống cụm theo cỡ
  section_plan(walls, heights, min_devices)   các bức tường được vẽ mặt cắt
  fit_scale(figs, per_sheet, room, std)       tỉ lệ tờ mặt cắt
  prepare(ctx) · draw_plan(ctx, plan) · draw_sections(ctx, plan, window)   dùng trong electrical_shop.build
"""
from __future__ import annotations

import math
from collections import Counter

from . import cad_shopdrawing_sheet as sheet

OFF_WALL_MOUNTS = ("âm sàn", "âm trần", "gắn trần")                   # như shop_questions.OFF_WALL_MOUNTS
DASHED = ("DASHED", "HIDDEN", "DASHED2", "ACAD_ISO02W100")


# ------------------------------------------------------------------ thiết bị gắn tường và bức tường của nó
def is_wall(kind: str, mount: str | None, kinds) -> bool:
    """Thiết bị có gắn tường không: loại thuộc `kinds` (quy định `wall_sheet.kinds`), hoặc kiểu lắp ở bảng ký hiệu có chữ "tường"; kiểu lắp âm sàn, âm trần, gắn trần thì không."""
    mount = (mount or "").lower()
    if any(m in mount for m in OFF_WALL_MOUNTS):
        return False
    return kind in (kinds or ()) or "tường" in mount


def attach(devices: list, faces: tuple | None, snap_mm: float, tol: float = 50.0) -> tuple:
    """Gán thiết bị gắn tường vào mặt tường gần nhất (đứng hoặc ngang, đi qua toạ độ của thiết bị trong dung sai `tol`, cách không quá `snap_mm`).

    devices: [{"centre": (x, y), …}]. faces: (mặt đứng [(x, y0, y1)], mặt ngang [(y, x0, x1)]) từ `electrical_shop.split_faces`.
    Một BỨC TƯỜNG là đoạn của mặt tường giữa hai mặt vuông góc cắt qua nó ở hai bên thiết bị (tường ngăn phòng; không có thì đầu mút của mặt), về một phía phòng.
    Trả ([{"hor", "face", "lo", "hi", "side", "devices": [thiết bị + "along", "across"]}], [thiết bị không gần mặt tường nào]); tường xếp theo (ngang trước, toạ độ mặt, đầu đoạn).
    """
    ver, hor = faces if faces else ([], [])
    walls, loose = {}, []
    for d in devices:
        cx, cy = d["centre"]
        near = [(abs(cx - x), False, x, (y0, y1)) for x, y0, y1 in ver if y0 - tol <= cy <= y1 + tol] + [(abs(cy - y), True, y, (x0, x1)) for y, x0, x1 in hor if x0 - tol <= cx <= x1 + tol]
        best = min(near, default=None)
        if best is None or best[0] > snap_mm:
            loose.append(d)
            continue
        _, is_hor, face, span = best
        along, across = (cx, cy) if is_hor else (cy, cx)
        cross = [x for x, a, b in (ver if is_hor else hor) if a - tol <= face <= b + tol and span[0] - tol <= x <= span[1] + tol]
        lo = max([x for x in cross if x < along - 1.0], default=span[0])
        hi = min([x for x in cross if x > along + 1.0], default=span[1])
        side = 1 if across >= face else -1
        key = (not is_hor, round(face), round(lo), round(hi), side)
        w = walls.setdefault(key, {"hor": is_hor, "face": face, "lo": lo, "hi": hi, "side": side, "devices": []})
        w["devices"].append({**d, "along": along, "across": across})
    out = [walls[k] for k in sorted(walls)]
    for w in out:
        w["devices"].sort(key=lambda d: d["along"])
    return out, loose


def clusters(wall: dict, cluster_mm: float) -> list:
    """Cụm thiết bị trên một bức tường: thiết bị kế tiếp cách nhau dọc tường không quá `cluster_mm` thì cùng cụm (mẫu: thiết bị trong cụm cách nhau 100–200 mm, hai cụm cách
    nhau từ 680 mm). Trả [{"devices", "along", "across", "centre"}], theo thứ tự dọc tường."""
    out, cur = [], []
    for d in sorted(wall["devices"], key=lambda d: d["along"]):
        if cur and d["along"] - cur[-1]["along"] > cluster_mm:
            out.append(cur)
            cur = []
        cur.append(d)
    if cur:
        out.append(cur)
    result = []
    for group in out:
        along = sum(d["along"] for d in group) / len(group)
        across = sum(d["across"] for d in group) / len(group)
        result.append({"devices": group, "along": along, "across": across, "centre": (along, across) if wall["hor"] else (across, along)})
    return result


def wall_chain(wall: dict, faces: tuple | None, min_mm: float, reach_mm: float, tol: float = 50.0) -> tuple:
    """Mốc chuỗi kích thước dọc một bức tường: đường ghi theo toạ độ trung vị của các thiết bị (vuông góc tường), mốc là tâm từng thiết bị và hai mặt tường vuông góc gần
    nhất trong tầm `reach_mm` (như chuỗi định vị thiết bị trên trần). Trả (đường, [(toạ độ, là mặt tường?)]); dưới hai mốc thì danh sách rỗng."""
    from . import electrical_shop as es
    devs = sorted(wall["devices"], key=lambda d: d["along"])
    line = sorted(d["across"] for d in devs)[len(devs) // 2]
    nodes = sorted({d["along"] for d in devs})
    run = {"hor": wall["hor"], "line": line, "lo": nodes[0], "hi": nodes[-1], "nodes": nodes}
    return line, es.chain_marks(run, None, min_mm, 0.0, faces, reach_mm, tol, cross_axes=False)


def height_rows(devices: list, heights: dict) -> tuple:
    """([(cao độ mm, [thiết bị])] cao nhất trước, Counter loại chưa có cao độ). Cao độ tra theo LOẠI thiết bị trong `heights` (số dương hoặc 0)."""
    rows, missing = {}, Counter()
    for d in devices:
        mm = (heights or {}).get(d["kind"])
        if isinstance(mm, (int, float)) and not isinstance(mm, bool):
            rows.setdefault(float(mm), []).append(d)
        else:
            missing[d["kind"] or "chưa có tên"] += 1
    return sorted(rows.items(), key=lambda kv: -kv[0]), missing


def conduits_to(cluster: dict, routes: list, by_circuit: dict, owners: dict, leg_key, csz: dict | None, tol: float = 50.0, devices: list | None = None) -> Counter:
    """Số ống đi xuống một cụm, theo cỡ: mỗi đầu tuyến ống (không phải đoạn đề xuất, có hệ) chạm thiết bị gắn tường GẦN NHẤT (trong `devices`, mặc định các thiết bị của cụm)
    là một ống của thiết bị đó, cỡ theo số mạch đi chung đoạn cuối (`electrical_shop.conduit_size`); hai thiết bị sát nhau không đếm trùng một đầu tuyến. Thiết bị không có
    tuyến nào chạm thì mỗi mạch của nó một ống cỡ mặc định. routes: [{"pts": [mm], "new", "circuit"}]."""
    from . import electrical_shop as es
    out, hit = Counter(), Counter()
    pool = devices or cluster["devices"]
    mine = {id(d) for d in cluster["devices"]}
    for q in routes:
        gid = by_circuit.get(q.get("circuit"))
        if q.get("new") or not gid or len(q["pts"]) < 2:
            continue
        pts = q["pts"]
        for p, nxt in ((pts[0], pts[1]), (pts[-1], pts[-2])):
            d = min(pool, key=lambda d_: math.dist(p, d_["centre"]))
            if id(d) in mine and math.dist(p, d["centre"]) <= d.get("size", 0.0) / 2 + tol:
                out[es.conduit_size(len(owners.get((gid, leg_key(p, nxt)), ())), csz)] += 1
                hit[id(d)] += 1
    for d in cluster["devices"]:
        if not hit[id(d)]:
            out[es.conduit_size(0, csz)] += max(1, len(d.get("codes") or ()))
    return out


def section_plan(walls: list, heights: dict, min_devices: int) -> list:
    """Bức tường nào được vẽ mặt cắt: có từ `min_devices` thiết bị gắn tường trở lên và ít nhất một thiết bị có cao độ. Trả [{"n", "wall", "devices" (có cao độ), "missing"}],
    đánh số 1… theo thứ tự tường."""
    out = []
    for w in walls:
        if len(w["devices"]) < min_devices:
            continue
        rows, missing = height_rows(w["devices"], heights)
        drawn = [d for _, ds in rows for d in ds]
        if not drawn:
            continue
        out.append({"n": len(out) + 1, "wall": w, "devices": sorted(drawn, key=lambda d: (d["along"], -(heights or {}).get(d["kind"], 0))), "missing": missing})
    return out


def fit_scale(figs: list, per_sheet: int, room: tuple, std: dict, forced: float | None = None, fallback: float = 100.0) -> float:
    """Tỉ lệ (mẫu số) của tờ mặt cắt: người ép thì theo người; không thì tỉ lệ lớn nhất trong dãy chuẩn mà hình rộng nhất lọt bề ngang khung nhìn và `per_sheet` hình
    xếp dọc lọt bề cao (figs = [(rộng, cao)] mm thật, room = (rộng, cao) khung nhìn mm giấy trừ lề). Không tỉ lệ nào lọt thì `fallback`."""
    if forced:
        return float(forced)
    if not figs:
        return fallback
    w, h = max(f[0] for f in figs), max(f[1] for f in figs)
    for k in sorted(std["scales"]):
        if w / k <= room[0] and per_sheet * h / k <= room[1]:
            return float(k)
    return fallback


# ------------------------------------------------------------------ vẽ
def dashed_linetype(doc) -> str | None:
    """Kiểu nét đứt có trong tài liệu cho khung phóng to; thiếu thì nạp DASHED từ bộ chuẩn của ezdxf. Không có thì None (nét liền)."""
    for name in DASHED:
        if name in doc.linetypes:
            return name
    try:
        from ezdxf.tools.standards import linetypes
        for name, desc, pattern in linetypes():
            if name == "DASHED":
                doc.linetypes.add(name, pattern, description=desc)
                return name
    except Exception:                                                  # bộ chuẩn thiếu: khung vẽ nét liền, không dừng việc dựng
        return None
    return None


def _rect(msp, x0: float, y0: float, x1: float, y1: float, attribs: dict):
    return msp.add_lwpolyline([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], close=True, dxfattribs=attribs)


def _shape(ctx, msp, centre: tuple, w: float, h: float, kind: str, attribs: dict, blocks: dict, scale: float) -> str:
    """Mặt đứng một thiết bị: khối `blocks[kind]` của thư viện (đã nạp vào tài liệu) thu về bề rộng `w`; không có khối thì hình chữ nhật `w` × `h` có nhãn loại bên trong.
    Trả "block" hoặc "rect"."""
    name = (blocks or {}).get(kind)
    if name and name in ctx.doc.blocks:
        from ezdxf import bbox
        box = bbox.extents(ctx.doc.blocks.get(name), fast=True)
        if box.has_data and box.size.x > 0:
            k = w / box.size.x
            msp.add_blockref(name, (centre[0] - box.center.x * k, centre[1] - box.center.y * k), dxfattribs={**attribs, "xscale": k, "yscale": k})
            return "block"
    _rect(msp, centre[0] - w / 2, centre[1] - h / 2, centre[0] + w / 2, centre[1] + h / 2, attribs)
    text = (kind or "?").upper()
    th = 0.45 * h
    if sheet.text_width(text, th, ctx.std) > 0.9 * w:                  # chữ dài hơn hình: hạ cỡ chữ tới một phần ba chiều cao, còn dài nữa mới cắt
        th = max(0.3 * h, th * 0.9 * w / sheet.text_width(text, th, ctx.std))
    while len(text) > 1 and sheet.text_width(text, th, ctx.std) > 0.9 * w:
        text = text[:-1]
    e = msp.add_text(text, height=th, dxfattribs={**attribs, **sheet.text_attribs(ctx.doc, ctx.paper, "small", ctx.std)})
    e.set_placement((centre[0] - sheet.text_width(text, th, ctx.std) / 2.5, centre[1] - th / 2))
    return "rect"


def _triangle(msp, at: tuple, size: float, attribs: dict):
    """Tam giác cao độ (đỉnh xuống) đứng trước chữ `FFL + …` như mẫu."""
    return msp.add_lwpolyline([(at[0] - size / 2, at[1] + size), (at[0] + size / 2, at[1] + size), (at[0], at[1])], close=True, dxfattribs=attribs)


def prepare(ctx) -> dict:
    """Những gì tờ thiết bị trên tường và tờ mặt cắt cần, tính một lần từ thiết bị, mặt tường và quy định trong `ctx` (xem electrical_shop.build):
    tường, cụm, chuỗi, hàng cao độ, số ống, mặt cắt. Trả bảng kê thô; `walls` rỗng khi không thiết bị nào bám được mặt tường."""
    cfg, scfg = ctx.shop.get("wall_sheet") or {}, ctx.shop.get("wall_sections") or {}
    kinds = cfg.get("kinds") or ()
    devices = []
    for i, d in enumerate(ctx.devs):
        it = ctx.items.get(d["g"]) or {}
        if not d["polys"] or not is_wall(d["kind"], it.get("mount"), kinds):
            continue
        x0, y0, x1, y1 = ctx.extent(d["polys"])
        codes = [ctx.line_code(c) for c in ctx.s["circuits"] if i in c["devices"]]
        devices.append({"i": i, "kind": d["kind"], "g": d["g"], "centre": ((x0 + x1) / 2, (y0 + y1) / 2), "size": max(x1 - x0, y1 - y0), "codes": codes, "gid": ctx.group_of(d["kind"])})
    walls, loose = attach(devices, ctx.faces, cfg.get("snap_mm", 1500.0), ctx.tol)
    heights = ctx.shop.get("heights") or {}
    plan = {"devices": devices, "walls": walls, "loose": loose, "clusters": [], "missing": Counter(), "sections": [], "storey": scfg.get("storey_mm")}
    for w in walls:
        w["line"], w["marks"] = wall_chain(w, ctx.faces, cfg.get("min_mm", 100.0), cfg.get("reach_mm", 3000.0), ctx.tol)
        w["clusters"] = clusters(w, cfg.get("cluster_mm", 600.0))
        for c in w["clusters"]:
            c["wall"] = w
            c["rows"], miss = height_rows(c["devices"], heights)
            c["conduits"] = conduits_to(c, ctx.routes, ctx.by_circuit, ctx.owners, ctx.leg_key, ctx.csz, ctx.tol, devices)
            plan["missing"] += miss
            plan["clusters"].append(c)
    if scfg.get("on", True) and isinstance(plan["storey"], (int, float)) and not isinstance(plan["storey"], bool) and plan["storey"] > 0:
        plan["sections"] = section_plan(walls, heights, int(scfg.get("min_devices", 2)))
    return plan


def draw_plan(ctx, plan: dict) -> dict:
    """Vẽ phần của TỜ THIẾT BỊ TRÊN TƯỜNG vào Model: chuỗi kích thước dọc tường, khung phóng to từng cụm (mặt đứng xếp theo cao độ, `FFL + …` kèm tam giác, đường dẫn về cụm),
    nhãn ống đứng `PVC nxD20`, bong bóng số mặt cắt. Trả số đếm cho bảng kê."""
    from . import electrical_shop as es
    cfg, lay = ctx.shop.get("wall_sheet") or {}, (ctx.shop.get("wall_sheet") or {}).get("layers") or {}
    zoom = cfg.get("zoom") or {}
    small, ann, msp = ctx.small, ctx.ann, ctx.msp
    L = {role: ctx.on(lay[role], cfg.get("color", 7)) for role in ("dim", "note", "mark", "device")}
    away, gap = ctx.std["dim"]["line_offset_mm"] * ann, ctx.shop.get("dim_gap_mm", 6.0) * ann
    dashed = dashed_linetype(ctx.doc)
    frame_attr = {**L["mark"], **({"linetype": dashed, "ltscale": zoom.get("ltscale", 10.0) * ann} if dashed else {})}   # DASHED của ezdxf dài 0,6 đơn vị: nhân 10 × tỉ lệ cho gạch 6 mm giấy
    stats, placed = Counter(), []
    blocks = zoom.get("blocks") or {}
    have = sheet.import_symbols(ctx.doc, sheet.symbol_library(ctx.shop.get("symbols") or {}), blocks.values()) if blocks else {}
    blocks = {k: v for k, v in blocks.items() if v in have}
    ew, eh = (zoom.get("elev_mm") or [4.0, 3.0])[0] * ann, (zoom.get("elev_mm") or [4.0, 3.0])[1] * ann
    pad, row_h = zoom.get("gap_mm", 1.5) * ann, max(eh, small) + zoom.get("gap_mm", 1.5) * ann
    label_w = sheet.text_width(cfg.get("height_label", "FFL + {mm}").format(mm="9999"), small, ctx.std) + 1.5 * small
    shapes = Counter()
    for w in plan["walls"]:
        hor, room = w["hor"], w["side"]
        if len(w["marks"]) >= 2:                                       # chuỗi dọc tường, đường ghi về phía tường
            xs = [x for x, _ in w["marks"]]
            spot = es.place_chain(placed, hor, w["line"], xs, away, gap, cfg.get("same_mm", 30.0), first=-float(room) if hor else float(room))
            if spot:
                stats["dims"] += sheet.add_chain(ctx.doc, msp, xs, hor, w["line"], ctx.paper, ann, lay["dim"], ctx.std, cfg.get("color", 7), side=spot[0], tier=spot[1], colors=ctx.dim_colors)
                stats["chains"] += 1
                stats["dim_mm"] += xs[-1] - xs[0]
        for c in w["clusters"]:
            stats["clusters"] += 1
            if c["conduits"]:                                          # nhãn ống đứng trong tường, cạnh cụm về phía phòng
                text = "  ".join(cfg.get("pvc_label", "PVC {n}x{size}").format(n=n, size=size) for size, n in sorted(c["conduits"].items()))
                cx, cy = c["centre"]
                at = (cx + .8 * small, cy + room * 1.6 * small - small / 2) if hor else (cx + room * 1.6 * small - (0 if room > 0 else sheet.text_width(text, small, ctx.std)), cy + .8 * small)
                sheet.add_note(ctx.doc, msp, text, at, ctx.paper, ann, lay["note"], ctx.std, color=cfg.get("color", 7))
                stats["pvc_labels"] += 1
            if not c["rows"]:
                continue
            n_max = max(len(ds) for _, ds in c["rows"])
            fw, fh = 2 * pad + label_w + n_max * (ew + pad), 2 * pad + len(c["rows"]) * row_h
            off = zoom.get("offset_mm", 12.0) * ann
            if hor:
                fcx, fcy = c["along"], c["across"] + room * (off + fh / 2)
                tip, end = c["centre"], (fcx, fcy - room * fh / 2)
            else:
                fcx, fcy = c["across"] + room * (off + fw / 2), c["along"]
                tip, end = c["centre"], (fcx - room * fw / 2, fcy)
            x0, y0, x1, y1 = fcx - fw / 2, fcy - fh / 2, fcx + fw / 2, fcy + fh / 2
            _rect(msp, x0, y0, x1, y1, frame_attr)
            stats["frames"] += 1
            sheet.add_leader(ctx.doc, msp, tip, ((tip[0] + end[0]) / 2, (tip[1] + end[1]) / 2), end, ctx.paper, ann, lay["note"], ctx.std, cfg.get("color", 7))
            stats["leaders"] += 1
            for r, (mm, ds) in enumerate(c["rows"]):
                yr = y1 - pad - (r + .5) * row_h
                _triangle(msp, (x0 + pad + .4 * small, yr - .4 * small), .8 * small, L["mark"])
                sheet.add_note(ctx.doc, msp, cfg.get("height_label", "FFL + {mm}").format(mm=f"{mm:g}"), (x0 + pad + 1.2 * small, yr - small / 2), ctx.paper, ann, lay["note"], ctx.std, color=cfg.get("color", 7))
                stats["heights"] += 1
                for j, d in enumerate(ds):
                    shapes[_shape(ctx, msp, (x0 + pad + label_w + j * (ew + pad) + ew / 2, yr), ew, eh, d["kind"], L["device"], blocks, ann)] += 1
    r = cfg.get("bubble_mm", 4.0) * ann
    for sec in plan["sections"]:                                       # bong bóng số mặt cắt: ngoài mặt tường (phía không có thiết bị), vạch chỉ hướng nhìn vào tường
        w = sec["wall"]
        mid, out = (w["lo"] + w["hi"]) / 2, w["face"] - w["side"] * 2.5 * r
        centre = (mid, out) if w["hor"] else (out, mid)
        foot = (mid, w["face"]) if w["hor"] else (w["face"], mid)
        rim = (mid, out + w["side"] * r) if w["hor"] else (out + w["side"] * r, mid)
        msp.add_circle(centre, r, dxfattribs=L["mark"])
        msp.add_line(rim, foot, dxfattribs=L["mark"])
        sheet.add_note(ctx.doc, msp, str(sec["n"]), (centre[0] - sheet.text_width(str(sec["n"]), small, ctx.std) / 2, centre[1] - small / 2), ctx.paper, ann, lay["note"], ctx.std, color=cfg.get("color", 7))
        stats["bubbles"] += 1
    return {**stats, "shapes": dict(shapes)}


def draw_sections(ctx, plan: dict, window) -> list:
    """Vẽ các hình MẶT CẮT TƯỜNG vào Model, `per_sheet` hình một tờ xếp trên dưới. `window(j)` -> ((x0, y0, x1, y1) khung nhìn của tờ j theo mm Model, độ dời) do người gọi
    quyết (cạnh phải phần vẽ ở Model dùng chung, hay ô kế tiếp ở cách xếp frames). Trả [{"title", "extent", "scale", "shift", "items": [bảng kê từng hình]}]."""
    from . import electrical_shop as es
    scfg = ctx.shop.get("wall_sections") or {}
    lay = scfg.get("layers") or {}
    if not plan["sections"]:
        return []
    H, per = float(plan["storey"]), max(1, int(scfg.get("per_sheet", 2)))
    heights = ctx.shop.get("heights") or {}
    zoom = (ctx.shop.get("wall_sheet") or {}).get("zoom") or {}
    color = scfg.get("color", 7)
    L = {role: ctx.on(lay[role], color) for role in ("conduit", "device", "note", "dim", "mark")}
    box = sheet.view_box(ctx.paper, ctx.std)
    pad_mm = ctx.std["viewport_pad_mm"]
    room = (box[2] - box[0] - 2 * pad_mm, box[3] - box[1] - 2 * pad_mm)
    small0, ldo = sheet.text_height(ctx.paper, "small", ctx.std), ctx.std["dim"]["line_offset_mm"]
    figs = [(sec["wall"]["hi"] - sec["wall"]["lo"], H) for sec in plan["sections"]]
    k = fit_scale([(w + (ldo + 12 * small0) * ctx.overall, h + (ldo + 12 * small0) * ctx.overall) for w, h in figs], per, room, ctx.std, scfg.get("scale"), fallback=ctx.overall)
    small, away = small0 * k, ldo * k
    ew, eh = (zoom.get("elev_mm") or [4.0, 3.0])[0] * k, (zoom.get("elev_mm") or [4.0, 3.0])[1] * k
    blocks = zoom.get("blocks") or {}
    have = sheet.import_symbols(ctx.doc, sheet.symbol_library(ctx.shop.get("symbols") or {}), blocks.values()) if blocks else {}
    blocks = {kk: v for kk, v in blocks.items() if v in have}
    ltscale = sheet.linetype_scale(ctx.doc, k, ctx.pattern)
    cluster_mm, msp = (ctx.shop.get("wall_sheet") or {}).get("cluster_mm", 600.0), ctx.msp
    out = []
    for j in range(0, len(plan["sections"]), per):
        batch = plan["sections"][j:j + per]
        (wx0, wy0, wx1, wy1), shift = window(j // per, k)
        slot_h = (wy1 - wy0) / per
        items = []
        for i, sec in enumerate(batch):
            w, Lw = sec["wall"], sec["wall"]["hi"] - sec["wall"]["lo"]
            ox = (wx0 + wx1) / 2 - Lw / 2                                 # gốc hình: mép trái tường tại sàn hoàn thiện
            bottom = wy1 - (i + 1) * slot_h
            oy = bottom + (slot_h - H) / 2 + 2 * small
            att = L["conduit"]
            drops, links, labels, leaders = 0, 0, 0, 0
            _rect(msp, ox, oy, ox + Lw, oy + H, L["mark"])                # khung tường: dài thật, cao bằng chiều cao tầng
            for c in w["clusters"]:                                     # bó ống của cụm sát trần: elip + nhãn PVC
                ds = [d for d in sec["devices"] if any(d is e for e in c["devices"])]
                if not ds:
                    continue
                xs = [ox + d["along"] - w["lo"] for d in ds]
                half = max((max(xs) - min(xs)) / 2 + .8 * small, 1.2 * small)
                msp.add_ellipse(((min(xs) + max(xs)) / 2, oy + H), major_axis=(half, 0), ratio=min(1.0, .7 * small / half), dxfattribs=L["mark"])
                sizes = sorted(c["conduits"]) or [es.conduit_size(0, ctx.csz)]
                text = scfg.get("bundle_label", "PVC {size}").format(size=", ".join(sizes))
                sheet.add_note(ctx.doc, msp, text, ((min(xs) + max(xs)) / 2 - sheet.text_width(text, small, ctx.std) / 2, oy + H + 1.2 * small), ctx.paper, k, lay["note"], ctx.std, color=color)
            prev = None
            for n, d in enumerate(sec["devices"]):
                x, h = ox + d["along"] - w["lo"], oy + float(heights[d["kind"]])
                _shape(ctx, msp, (x, h), ew, eh, d["kind"], L["device"], blocks, k)
                size = es.conduit_size(0, ctx.csz)
                if ctx.typed:
                    msp.add_lwpolyline([(x, oy + H), (x, h + eh / 2)], dxfattribs={**att, "const_width": 0.0, "linetype": sheet.conduit_linetype(ctx.doc, size, ctx.std, ctx.pattern), "ltscale": ltscale, "flags": 128})
                else:
                    msp.add_lwpolyline([(x, oy + H), (x, h + eh / 2)], dxfattribs={**att, "const_width": ctx.shop.get("conduit_width_mm", 0.35) * k})
                drops += 1
                if prev is not None and abs(x - prev[0]) <= cluster_mm and abs(x - prev[0]) > ew:      # hai hộp cạnh nhau: nối bằng đoạn ngang ở cao độ hộp trước, lên tới hộp sau nếu hộp sau cao hơn
                    px, ph = prev
                    msp.add_lwpolyline([(px + ew / 2, ph), (x, ph)], dxfattribs={**att, "const_width": 0.0})
                    links += 1
                    if h - eh / 2 > ph + 1e-6:
                        msp.add_lwpolyline([(x, ph), (x, h - eh / 2)], dxfattribs={**att, "const_width": 0.0})
                        links += 1
                prev = (x, h)
                gid = d.get("gid")
                pattern = next((g["wire"] for g in ctx.shop["groups"] if g["id"] == gid), "({line})")
                text = es.wire_label(d["codes"], pattern) if d["codes"] else scfg.get("no_circuit", "CHƯA RÕ MẠCH")
                tip_y = oy + H - (.18 + .14 * (n % 4)) * (H - float(heights[d["kind"]]))            # đầu mũi chạm ống, so le theo thiết bị để nhãn không đè nhau
                tip = (x, tip_y)
                rise = (ctx.shop.get("wiring") or {}).get("leader_mm", 4.0) * k
                elbow = (x + rise, tip_y + rise)
                wide = sheet.text_width(text, small, ctx.std)
                sheet.add_leader(ctx.doc, msp, tip, elbow, (elbow[0] + wide + small, elbow[1]), ctx.paper, k, lay["note"], ctx.std, color)
                sheet.add_note(ctx.doc, msp, text, (elbow[0] + .5 * small, elbow[1] + .3 * small), ctx.paper, k, lay["note"], ctx.std, color=color)
                labels, leaders = labels + 1, leaders + 1
            xs = sorted({round(ox + d["along"] - w["lo"], 1) for d in sec["devices"]})
            marks = [ox]
            for x in xs + [ox + Lw]:
                if x - marks[-1] >= (ctx.shop.get("wall_sheet") or {}).get("min_mm", 100.0):
                    marks.append(x)
                elif x == ox + Lw:
                    marks[-1] = x
            n_dims = sheet.add_chain(ctx.doc, msp, marks, True, oy, ctx.paper, k, lay["dim"], ctx.std, color, side=-1.0, tier=1.0, colors=ctx.dim_colors)
            levels = [oy] + sorted({oy + float(heights[d["kind"]]) for d in sec["devices"]})
            n_dims += sheet.add_chain(ctx.doc, msp, levels, False, ox + Lw, ctx.paper, k, lay["dim"], ctx.std, color, side=-1.0, tier=1.0, colors=ctx.dim_colors)
            title = scfg.get("title", "MẶT CẮT {n}").format(n=sec["n"])
            sheet.add_note(ctx.doc, msp, title, (ox + Lw / 2 - sheet.text_width(title, 1.5 * small, ctx.std) / 2, oy - away - 3.2 * small), ctx.paper, k, lay["note"], ctx.std, role="mid", color=color)
            fig = [ox - 2 * small, oy - away - 4.5 * small, ox + Lw + away + 6 * small, oy + H + 3 * small]
            _rect(msp, *fig, L["mark"])
            items.append({"n": sec["n"], "key": [w["hor"], round(w["face"], 1), round(w["lo"], 1), round(w["hi"], 1), w["side"]], "origin": [round(ox, 1), round(oy, 1)], "length": round(Lw, 1),
                          "box": [round(v, 1) for v in fig], "devices": len(sec["devices"]), "missing": dict(sec["missing"]), "drops": drops, "links": links, "labels": labels, "leaders": leaders, "dims": n_dims})
        out.append({"title": (scfg.get("sheet_title") or "MẶT CẮT {list}").format(list=",".join(str(s_["n"]) for s_ in batch)), "extent": [round(v, 1) for v in (wx0, wy0, wx1, wy1)],
                    "scale": k, "shift": shift, "items": items})
    return out
