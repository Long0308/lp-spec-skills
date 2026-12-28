# -*- coding: utf-8 -*-
"""BÓC ĐIỆN CẢ JOB: mọi mặt bằng điện hai bộ -> dien/<bộ>/<tờ>.json, dien.json, boq_dien.json.

  bước nặng   _raw_sheet    đọc PDF, nhận và gọi tên thiết bị; lưu dien/goc/<bộ>/<tờ>.json, chỉ làm lại khi PDF, mã hoặc cấu hình đổi
  bước nhẹ    _finish       gộp nhóm hình của mọi tờ, áp câu trả lời của người, dựng mạch, tuyến thi công, đoạn lên xuống, tổng

Câu trả lời của người nằm ở dien/tra-loi.json (xem ANSWERS_DOC). Chưa trả lời thì mục đó ghi "chưa nhập" hoặc "chờ chọn" và KHÔNG được cộng
vào tổng; mô-đun không tự giả định cao độ, số lõi hay tên ký hiệu. Mét đo trên bản vẽ và mét tuyến thi công đề xuất luôn là hai cột riêng.
"""
from __future__ import annotations

import hashlib
import inspect
import json
import math
import re
import time
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor

from . import parallel
from itertools import repeat
from pathlib import Path

from . import electrical as el
from .config import Skip
from .engines import PT_MM

SCHEMA = 1
NEEDS_WIRE = ("đèn", "đèn thoát hiểm", "ổ cắm", "cảm biến", "công tắc", "cầu dao")
# Tên sheet đúng như BoqMenuCatalog.cs (kể cả chính tả của tệp đó): 6 thiết bị điện, 7 phụ kiện điện, 14 thiết bị thông tin, 15 báo cháy
SHEET_OF = {"tủ": "ELECTRICAL EQUIPMENT", "cầu dao": "ELECTRICAL EQUIPMENT", "loa": "COMUNICATION DEVIVES", "camera": "COMUNICATION DEVIVES", "đầu đọc thẻ": "COMUNICATION DEVIVES",
            "ổ mạng điện thoại": "COMUNICATION DEVIVES", "kiểm soát cửa": "COMUNICATION DEVIVES", "đầu báo": "FIREALARM", "chuông còi báo cháy": "FIREALARM", "nút báo cháy": "FIREALARM"}
MENU = {"ELECTRICAL EQUIPMENT": 6, "ELECTRICAL FIXTURE": 7, "COMUNICATION DEVIVES": 14, "FIREALARM": 15}
ANSWERS_DOC = {"shapes": {"<mã nhóm hình>": {"row": "<id dòng bảng ký hiệu>"}, "<mã khác>": {"name": "tên tự đặt", "kind": "tủ"}, "<mã nữa>": {"skip": True}, "<mã nào cũng được>": {"mount": "âm tường", "height_mm": 300}},
               "run_mm": 2700, "run_by_sheet": {"<khoá tờ>": 2900}, "heights_mm": {"<loại>": 1200, "<loại · kiểu lắp>": 2700}, "cable": {"EL": "2x1C1.5mm²Cu/PVC + E1.5, PVC D20"},
               "floors": {"<khoá tờ>": 5}, "off": ["<mã nhóm hình không bốc>"], "off_wire": ["<mã dây không bốc>"], "off_route": ["<shop_m | proposed_m | home_m | vertical_m không bốc>"]}
ANSWER_TYPES = {"shapes": dict, "run_mm": (int, float), "run_by_sheet": dict, "heights_mm": dict, "cable": dict, "floors": dict, "off": list, "off_wire": list, "off_route": list}
ROUTES = ("shop_m", "proposed_m", "home_m", "vertical_m")
NO_CODE = "không ghi mã"


# ------------------------------------------------------------------ đầu vào

def _json(p: Path, default=None):
    return json.loads(p.read_text(encoding="utf-8")) if p.is_file() else default


def _write(p: Path, data) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def _stamp(cfg: dict, legend: list) -> str:
    """Dấu của cách đọc: cấu hình, mã nguồn và nội dung bảng ký hiệu. Khác một thứ là đọc lại tờ."""
    h = hashlib.sha1(json.dumps(cfg, sort_keys=True, ensure_ascii=False).encode())
    h.update(json.dumps([[r["id"], r["tags"], r["vi"], r["en"], r["kind"], r["mount"], r["height_mm"], [[s["layers"], s["polys"]] for s in r["shapes"]]] for r in legend], ensure_ascii=False).encode())
    from . import quantity                                          # tỉ lệ tờ lấy từ đây
    h.update(Path(el.__file__).read_bytes() + Path(quantity.__file__).read_bytes() + inspect.getsource(_raw_sheet).encode())
    return h.hexdigest()[:12]


def _open(meta: dict, side: str, row: dict):
    import pymupdf

    from . import extract
    pdf = Path(meta[side]) / row["rel"]
    return pdf, pymupdf.open(pdf)[0], extract.read_pdf(pdf, sha=row["sha256"])["pages"][0]["items"]


def _thumb(polys: list) -> dict:
    """Hình thu nhỏ: đường SVG trong khung của chính nó."""
    x0, y0, x1, y1 = el.box_of([p for q in polys for p in q])
    return {"w": round(x1 - x0, 1), "h": round(y1 - y0, 1), "d": "".join("M" + "L".join(f"{p[0] - x0:.1f} {p[1] - y0:.1f}" for p in q) for q in polys[:60])}


def lanes_of(cfg: dict) -> list:
    """Các tuyến bốc. Tuyến đầu là cfg (điện); mỗi mục của cfg["lanes"] (điện nhẹ: loa, camera, báo cháy…) ghi đè nhóm tờ, mẫu số tờ, mẫu lớp, và có bảng ký hiệu
    riêng của nhóm đó. Mọi ngưỡng hình học dùng chung."""
    return [cfg] + [{**cfg, **x, "layers": {**cfg["layers"], **(x.get("layers") or {})}} for x in cfg.get("lanes") or []]


def lane_of(p: dict, lanes: list, live) -> int | None:
    """Tuyến nhận một cặp tờ: tuyến đầu tiên còn bảng ký hiệu có đúng nhóm và khớp mẫu số tờ."""
    return next((i for i in live if p["group"] == lanes[i]["group"] and re.search(lanes[i]["key_regex"], p["key"])), None)


def merge_legends(legs: list, live) -> dict:
    """Bảng ký hiệu của mọi tuyến gộp lại cho phần tổng hợp. Mã dòng theo nội dung nên cùng một dòng ở hai tờ ký hiệu chỉ giữ một."""
    out = {}
    for side in ("new", "old"):
        rows = {}
        for i in live:
            for r in legs[i][side]["rows"]:
                rows.setdefault(r["id"], r)
        out[side] = {"sheet": " + ".join(dict.fromkeys(legs[i][side]["sheet"] for i in live if legs[i][side]["sheet"])), "borrowed": any(legs[i][side]["borrowed"] for i in live), "rows": list(rows.values())}
    return out


def read_legends(job: Path, pairs: list, meta: dict, cfg: dict) -> dict:
    """{bộ: bảng ký hiệu}. Bộ nào không đọc được bảng thì dùng bảng của bộ kia và ghi rõ."""
    out = {}
    for side in ("new", "old"):
        best = ("", [])
        for p in pairs:
            r = p.get(side)
            if r and p["group"] == cfg["group"] and re.search(cfg["legend_title"], (r.get("title") or "").upper()):
                rows = el.read_legend(*_open(meta, side, r)[1:], cfg)
                if len(rows) > len(best[1]):
                    best = (r.get("drawing_no") or p["key"], rows)
        out[side] = {"sheet": best[0], "rows": best[1], "borrowed": False}
    for a, b in (("new", "old"), ("old", "new")):
        if not out[a]["rows"]:
            out[a] = {**out[b], "borrowed": True}
    for side in out:
        if not out[side]["borrowed"]:
            _row_ids(out[side]["rows"])
    return out


def _row_ids(rows: list) -> None:
    """Mã dòng theo NỘI DUNG (nhãn, mô tả, kiểu lắp, cao độ ghi), không theo thứ tự: hai bộ có số dòng khác nhau (PRJ: 136 và 138) vẫn chung mã, và chèn một dòng ở đợt phát hành
    sau không làm câu trả lời cũ trỏ sang thiết bị khác."""
    seen = Counter()
    for r in rows:
        k = "|".join([*sorted(r["tags"]), " ".join(r["en"].upper().split()), r["mount"], str(r.get("height_mm") or "")])
        seen[k] += 1
        r["id"] = "R" + hashlib.sha1(f"{k}|{seen[k]}".encode()).hexdigest()[:7]


def _raw_sheet(task: dict, legend: list, meta: dict, cfg: dict, stamp: str, force: bool = False) -> dict:
    from . import quantity
    out, stamp = Path(task["out"]), f"{stamp}|{task['row'].get('scale')}|{task['row'].get('strip_x0')}"
    old = _json(out)
    if not force and old and old["stamp"] == stamp and old["sha"] == task["row"]["sha256"]:
        return {"key": task["key"], "side": task["side"], "error": "", "cached": True}
    try:
        pdf, page, items = _open(meta, task["side"], task["row"])
        sheet = el.read_sheet(page, items, task["row"].get("strip_x0") or 1e9, cfg, legend)
        el.name_devices(sheet, legend, cfg)
        sc = quantity.true_scale(pdf, items, quantity.scale_of(task["row"].get("scale", "")))
        levels = sorted({(int(m.group(1)), t["t"]) for t in sheet["texts"] for m in [re.search(cfg["tray_level"], t["t"], re.I)] if m})
        rnd = lambda pts: [[round(x, 2), round(y, 2)] for x, y in pts]
        _write(out, {"schema": SCHEMA, "stamp": stamp, "sha": task["row"]["sha256"], "key": task["key"], "side": task["side"], "scale": sc["scale"], "scale_source": sc["source"],
                     "scale_title": sc["title"], "levels": levels, "n_ignored": sheet["n_ignored"], "panels": sheet["panels"],
                     "devices": [{**d, "polys": [rnd(q) for q in d["polys"]], "box": [round(v, 2) for v in d["box"]]} for d in sheet["devices"]],
                     "wires": [{**w, "pts": rnd(w["pts"]), "box": [round(v, 2) for v in el.box_of(w["pts"])]} for w in sheet["wires"]],
                     "leaders": [{**v, "pts": rnd(v["pts"])} for v in sheet["leaders"]],
                     "trays": [{"layer": t["layer"], "pts": rnd(t["pts"]), "box": [round(v, 2) for v in t["box"]]} for t in sheet["trays"]]})
        return {"key": task["key"], "side": task["side"], "error": "", "cached": False}
    except Exception as exc:                                        # một tờ hỏng không được làm hỏng cả job; lỗi ghi vào dien.json
        return {"key": task["key"], "side": task["side"], "error": f"{type(exc).__name__}: {exc}", "cached": False}


# ------------------------------------------------------------------ nhóm hình cả job, câu trả lời của người

def shape_catalog(sheets: list, legends: dict, cfg: dict, known: list = ()) -> list:
    """Cùng một hình ở nhiều tờ là MỘT nhóm: người chọn tên một lần cho mọi tờ. Gắn d["group"] cho từng thiết bị.
    `known` = các nhóm của lượt trước (dien/nhom.json): hình giống nhóm cũ thì giữ mã cũ, dù tập tờ hay thứ tự tờ đã đổi, để câu trả lời của người không mất chỗ bám."""
    import numpy as np
    groups = [{**g, "inner": tuple(g["inner"]), "q": np.array(g["q"]), "rad": np.array(g["rad"]), "cands": [], "count": {"new": Counter(), "old": Counter()}} for g in known]
    for s in sorted(sheets, key=lambda s: (s["side"] == "old", s["key"])):
        reps = {}
        for d in s["devices"]:
            reps.setdefault((d["shape"], d["status"], d["row"], tuple(d["cands"])), []).append(d)
        for (_h, status, row, cands), ds in reps.items():
            d = ds[0]
            q, size, inner = el.sample(d["polys"]), max(d["box"][2] - d["box"][0], d["box"][3] - d["box"][1]), tuple(d["inner"])
            rad = el.radial(q)
            for g in groups:
                if g["status"] == status and g["row"] == row and (status == "khớp" or (
                        g["layer"] == d["layer"] and g["inner"] == inner and abs(size / g["size"] - 1) < 0.08 and np.abs(rad - g["rad"]).mean() < 0.05 and el.shape_gap(q, g["q"]) < cfg["shape_same"])):
                    break
            else:
                sig = f"{d['layer']}|{'+'.join(inner)}|{size:.0f}|{status}|{row or ''}|{sum(rad):.1f}"
                gid = next(x for n in range(99) if (x := "K" + hashlib.sha1((sig + "+" * n).encode()).hexdigest()[:6]) not in {g["id"] for g in groups})
                g = {"id": gid, "status": status, "row": row, "layer": d["layer"], "inner": inner, "size": size, "q": q, "rad": rad,
                     "cands": [], "count": {"new": Counter(), "old": Counter()}}
                groups.append(g)
            if "at" not in g:
                g.update(thumb=_thumb(d["polys"]), at=[s["side"], s["key"], [round(v) for v in d["box"]]])
            g["cands"] += [c for c in cands if c not in g["cands"]]
            g["count"][s["side"]][s["key"]] += len(ds)
            for d in ds:
                d["group"] = g["id"]
    return [g for g in groups if "at" in g]


def _remember(known: list, groups: list) -> list:
    """Sổ nhóm: nhóm cũ giữ nguyên, nhóm mới nối vào cuối; không xoá nhóm vắng mặt ở lượt này."""
    have = {g["id"] for g in known}
    return known + [{"id": g["id"], "status": g["status"], "row": g["row"], "layer": g["layer"], "inner": list(g["inner"]), "size": g["size"], "q": [[float(v) for v in p] for p in g["q"]], "rad": [float(v) for v in g["rad"]]}
                    for g in groups if g["id"] not in have]


def item_of(row: dict) -> dict:
    return {"row": row["id"], "no": row["no"], "name": row["vi"] if len(row["vi"]) > 6 else row["en"], "en": row["en"], "kind": row["kind"], "mount": row["mount"], "height_mm": row["height_mm"],
            "tag": next((t for t in row["tags"] if len(t) <= 5), "")}


def decide(group: dict, rows: dict, answers: dict) -> dict:
    """Tên cuối cùng của một nhóm: người trả lời thắng; hình khớp đúng một dòng thì lấy dòng đó; còn lại chờ. Kiểu lắp và cao độ người nhập riêng cho nhóm đè lên."""
    a = (answers.get("shapes") or {}).get(group["id"]) or {}
    out = _named(group, rows, a)
    if a.get("mount"):
        out["mount"] = a["mount"]
    if a.get("height_mm") is not None:
        out["height_mm"] = a["height_mm"]
    elif out["height_mm"] is None and out["mount"] == "âm sàn":
        out["height_mm"] = 0                                        # âm sàn là nằm ở mặt sàn, không phải số giả định
    return out


def _named(group: dict, rows: dict, a: dict) -> dict:
    if a.get("skip"):
        return {"by": "người", "skip": True, "name": "không phải thiết bị", "kind": "", "mount": "", "height_mm": None, "row": None, "no": "", "tag": "", "en": ""}
    if a.get("row") in rows:
        return {"by": "người", **item_of(rows[a["row"]])}
    if a.get("name"):
        return {"by": "người", "row": None, "no": "", "name": a["name"], "en": "", "kind": a.get("kind", ""), "mount": a.get("mount", ""), "height_mm": a.get("height_mm"), "tag": ""}
    if group["status"] == "khớp":
        return {"by": "bảng ký hiệu", **item_of(rows[group["row"]])}
    return {"by": "chờ chọn" if group["cands"] else "chưa có tên", **(item_of(rows[group["row"]]) if group["row"] else {"row": None, "no": "", "name": "", "en": "", "kind": "", "mount": "", "height_mm": None, "tag": ""})}


# ------------------------------------------------------------------ mạch, về tủ, lên xuống

def _panel_key(text: str) -> tuple:
    """'DB-CD-H-x/Lb' -> ('DB-CD-H-*', 'Lb'); x, X, Y ở cuối mã là tầng điển hình nên coi như một."""
    name, _s, line = text.partition("/")
    return re.sub(r"-[XxYy]$", "-*", name.strip()), line.strip()


def _center(b) -> tuple:
    return (b[0] + b[2]) / 2, (b[1] + b[3]) / 2


def height_key(item: dict) -> str:
    return " · ".join(x for x in (item["kind"] or "chưa có tên", item["mount"]) if x)


def height_of(item: dict, answers: dict):
    """Cao độ lắp: nhập riêng cho nhóm hoặc in trong bảng ký hiệu > người nhập theo 'loại · kiểu lắp' > theo loại > None (chưa biết)."""
    h = answers.get("heights_mm") or {}
    return next((v for v in (item["height_mm"], h.get(height_key(item)), h.get(item["kind"])) if v is not None), None)


def finish_sheet(s: dict, items: dict, legend: list, answers: dict, cfg: dict) -> dict:
    """Ghép mạch và tuyến cho một tờ đã đọc. items = {mã nhóm: tên cuối cùng}."""
    k = PT_MM / 1000 * (s["scale"] or 0)
    rows = {r["id"]: r for r in legend}
    s["devices"] = [d for d in s["devices"] if not items[d["group"]].get("skip")]
    for d in s["devices"]:
        it = items[d["group"]]
        text = " ".join((rows.get(it["row"]) or {"en": it["name"]})["en"].split()).upper()
        d["feed"] = next((name for name, rx in cfg["feed"] if re.search(rx, text)), it["kind"])
        d["needs_wire"] = it["kind"] in NEEDS_WIRE
    circ = el.circuits(s)
    ang = el.main_angle(s)
    shop = el.shop_routes(s, circ, ang, cfg["reach_m"] / k if k else 0)

    # Tủ nằm đâu trên tờ: mã tủ không kèm số lộ, đường dóng chạm ký hiệu tủ
    spots = {}
    for v in s["leaders"]:
        name, line = _panel_key(s["panels"][v["panel"]]["t"])
        if not line and v.get("to") and v["to"][0] == "d":
            spots[name] = v["to"][1]
    homes = defaultdict(list)
    for v in s["leaders"]:
        name, line = _panel_key(s["panels"][v["panel"]]["t"])
        if line and v.get("to"):
            homes[v["panel"]].append((name, line, v))
    ca, sa = math.cos(math.radians(ang)), math.sin(math.radians(ang))
    fwd, back = (lambda p: (p[0] * ca + p[1] * sa, -p[0] * sa + p[1] * ca)), (lambda p: (p[0] * ca - p[1] * sa, p[0] * sa + p[1] * ca))
    home_routes, seen = [], set()
    owner = {**{("d", i): c["id"] for c in circ for i in c["devices"]}, **{("w", i): c["id"] for c in circ for i in c["wires"]}}
    for vs in homes.values():
        for name, line, v in vs:
            cid = owner.get(tuple(v["to"]))
            if name not in spots or (cid, name, line) in seen:
                continue
            seen.add((cid, name, line))
            a, b = fwd(v["pts"][-1]), fwd(_center(s["devices"][spots[name]]["box"]))
            pts = [back(a), back((b[0], a[1])), back(b)]
            home_routes.append({"circuit": cid, "to": f"{name}/{line}", "g": s["devices"][spots[name]]["group"], "panel": spots[name], "pts": [[round(x, 1), round(y, 1)] for x, y in pts], "m": round(el.length(pts) * k, 2)})

    lv = sorted({v for v, _t in s["levels"]})                        # tờ ghi nhiều cao độ máng khác nhau thì không tự chọn, để người nhập
    own = (answers.get("run_by_sheet") or {}).get(s["key"])
    run, run_from = (own, "người nhập cho tờ này") if own else (lv[0], s["levels"][0][1]) if len(lv) == 1 else (answers.get("run_mm"), "người nhập chung" if answers.get("run_mm") else "")
    if len(lv) > 1 and not own:
        run_from = " · ".join(x for x in (run_from, "tờ ghi nhiều cao độ máng: " + ", ".join(map(str, lv))) if x)

    def climb(ends: dict) -> tuple:
        """{nhóm: số đầu dây} -> (mét lên xuống, {loại chưa biết cao độ: số đầu})."""
        m, unknown = 0.0, Counter()
        for g, n in ends.items():
            h = height_of(items[g], answers)
            if h is None or run is None:
                unknown[height_key(items[g]) if h is None else "cao độ đi dây"] += n
            else:
                m += n * abs(run - h) / 1000
        return m, unknown
    out_c = []
    for c in circ:
        at = Counter(e[1] for pair in c["edges"] for e in pair if e[0] == "d")       # mỗi đầu dây tới thiết bị là một lần lên hoặc xuống
        ends = Counter()
        for i, n in at.items():
            ends[s["devices"][i]["group"]] += n
        drops, unknown = climb(ends)
        ws = [s["wires"][i] for i in c["wires"]]
        out_c.append({"id": c["id"], "topology": c["topology"], "devices": c["devices"], "wires": c["wires"], "panels": sorted({s["panels"][i]["t"] for i in c["panels"]}), "tray": c["tray"],
                      "open_ends": c["open_ends"], "codes": sorted({w.get("code") for w in ws if w.get("code")}), "m": round(c["pt"] * k, 2),
                      "shop_m": round(sum(q["pt"] for q in shop if q["circuit"] == c["id"] and not q["new"]) * k, 2), "ends": dict(ends), "ends_at": sorted(at.items()), "vertical_m": round(drops, 3), "vertical_unknown": dict(unknown)})
    home_ends = Counter(h["g"] for h in home_routes)
    one = {g: climb({g: 1}) for g in {d["group"] for d in s["devices"]}}      # mét một lần lên hoặc xuống của từng nhóm, None = chưa biết cao độ
    return {"schema": SCHEMA, "sha": s.get("sha", ""), "climb": {g: None if unknown else round(m, 3) for g, (m, unknown) in one.items()}, "key": s["key"], "side": s["side"], "scale": s["scale"], "scale_source": s["scale_source"], "scale_title": s["scale_title"], "angle": ang,
            "run_mm": run, "run_from": run_from, "levels": s["levels"],
            "devices": [{"g": d["group"], "box": d["box"], "layer": d["layer"], "tags": sorted(set(d["tags"]) | set(d["inner"])), "feed": d["feed"]} for d in s["devices"]],
            "wires": [{"pts": w["pts"], "m": round(el.length(w["pts"]) * k, 3), "code": w.get("code", ""), "layer": w["layer"]} for w in s["wires"]],
            "circuits": out_c, "shop": [{"circuit": q["circuit"], "pts": [[round(x, 1), round(y, 1)] for x, y in q["pts"]], "m": round(q["pt"] * k, 3), "new": q["new"]} for q in shop],
            "panel_at": {n: [s["devices"][i]["group"], [round(v, 1) for v in _center(s["devices"][i]["box"])]] for n, i in spots.items()},
            "homes": home_routes, "home_ends": dict(home_ends), "home_vertical_m": round(climb(home_ends)[0], 3), "home_unknown": dict(climb(home_ends)[1]),
            "homes_elsewhere": sorted({f"{n}/{ln}" for vs in homes.values() for n, ln, _v in vs if n not in spots}),
            "to_equipment": sorted({s["panels"][v["panel"]]["t"] for v in s["leaders"] if not v.get("to")}), "n_ignored": s["n_ignored"]}


# ------------------------------------------------------------------ cả job

def _finish(args: tuple) -> dict:
    path, items, groups, legend, answers, cfg, out = args
    s = _json(Path(path))
    for d in s["devices"]:
        d["group"] = groups[(d["shape"], d["status"], d["row"], tuple(d["cands"]))]
    r = finish_sheet(s, items, legend, answers, cfg)
    _write(Path(out), r)
    return {k: v for k, v in r.items() if k not in ("wires", "shop")} | {"wire_by_code": _wire_by_code(r), "shop_m": round(sum(q["m"] for q in r["shop"] if not q["new"]), 1),
                                                                         "proposed_m": round(sum(q["m"] for q in r["shop"] if q["new"]), 1), "home_m": round(sum(h["m"] for h in r["homes"]), 1)}


def _wire_by_code(r: dict) -> dict:
    """Mét theo mã dây; đoạn không in mã lấy mã của mạch khi cả mạch chỉ có một mã."""
    out = Counter()
    for c in r["circuits"]:
        one = c["codes"][0] if len(c["codes"]) == 1 else ""
        for i in c["wires"]:
            w = r["wires"][i]
            out[w["code"] or one or NO_CODE] += w["m"]
    return {k: round(v, 2) for k, v in out.items()}


def read_answers(job_dir) -> dict:
    return _json(Path(job_dir) / "dien" / "tra-loi.json", {})


def check_answers(a) -> list:
    """Lỗi của bộ câu trả lời (rỗng = dùng được). Số phải là số, khoá lạ bị từ chối để gõ sai tên không bị bỏ qua im lặng."""
    if not isinstance(a, dict):
        return ["câu trả lời phải là một đối tượng JSON"]
    bad = [f"khoá lạ '{k}'" for k in a if k not in ANSWER_TYPES] + [f"'{k}' sai kiểu" for k, t in ANSWER_TYPES.items() if k in a and (not isinstance(a[k], t) or isinstance(a[k], bool))]
    if bad:
        return bad
    num = lambda v, lo, hi: isinstance(v, (int, float)) and not isinstance(v, bool) and lo <= v <= hi
    bad += [f"cao độ '{k}' = {v!r} không hợp lệ (mm, 0 đến 20000)" for d in ("heights_mm", "run_by_sheet") for k, v in a.get(d, {}).items() if not num(v, 0, 20000)]
    bad += [] if "run_mm" not in a or num(a["run_mm"], 1, 20000) else ["run_mm không hợp lệ"]
    bad += [f"số tầng '{k}' = {v!r} phải là số nguyên từ 0 đến 200" for k, v in a.get("floors", {}).items() if not (num(v, 0, 200) and v == int(v))]
    bad += [f"mục không bốc '{r}' không có" for r in a.get("off_route", []) if r not in ROUTES]
    for g, v in a.get("shapes", {}).items():
        if not isinstance(v, dict) or set(v) - {"row", "name", "kind", "mount", "height_mm", "skip"} or ("height_mm" in v and not num(v["height_mm"], 0, 20000)):
            bad.append(f"nhóm hình '{g}' sai: {v!r}")
    return bad


def save_answers(job_dir, answers) -> dict:
    bad = check_answers(answers)
    if bad:
        raise ValueError("; ".join(bad[:8]))
    _write(Path(job_dir) / "dien" / "tra-loi.json", answers)
    return {"file": "dien/tra-loi.json", "shapes": len(answers.get("shapes", {})), "heights": len(answers.get("heights_mm", {}))}


def floors_of(levels: str) -> int:
    """'26-30' -> 5; một tầng hoặc tên chữ -> 1."""
    m = re.fullmatch(r"\s*(\d+)\s*-\s*(\d+)\s*", levels or "")
    return int(m[2]) - int(m[1]) + 1 if m and int(m[2]) >= int(m[1]) else 1


def run(job_dir, only=None, workers: int = 12, force: bool = False, log=None) -> dict:
    from . import equipment
    job, t0 = Path(job_dir), time.perf_counter()
    cfg = equipment.load_profile()["electrical"]
    meta, pairs = _json(job / "job.json"), _json(job / "pairs.json")["pairs"]
    answers = read_answers(job)
    lanes = lanes_of(cfg)
    legs = [read_legends(job, pairs, meta, c) for c in lanes]
    live = [i for i, g in enumerate(legs) if g["new"]["rows"]]
    if not live:
        raise Skip(f"không đọc được bảng ký hiệu điện của bộ mới (tờ nhóm {', '.join(dict.fromkeys(c['group'] for c in lanes))} có tên chứa '{cfg['legend_title']}')")
    legends = merge_legends(legs, live)
    skipped, tasks, groups_all = Counter(), [], {c["group"] for c in lanes}
    for i, c in enumerate(lanes):
        if i not in live:
            skipped[f"tuyến {c.get('name', c['group'])}: không đọc được bảng ký hiệu của nhóm {c['group']}"] += 1
    for p in pairs:
        if p["group"] not in groups_all or p["kind"] != "mat_bang":
            continue
        lane = lane_of(p, lanes, live)
        if lane is None:
            skipped["mặt bằng điện khác (MFD, máy phát, chống sét, tuyến chưa bật)"] += 1
            continue
        if p["status"] == "ngoai_pham_vi":
            skipped["ngoài phạm vi bộ mới"] += 1
            continue
        for side in ("new", "old"):
            if p.get(side):
                tasks.append({"key": p["key"], "side": side, "row": p[side], "levels": p.get("levels", ""), "lane": lane, "out": str(job / "dien" / "goc" / side / f"{p['key']}.json")})
    rows_of = lambda t: legs[t["lane"]][t["side"]]["rows"]
    stamp = {(i, side): _stamp(lanes[i], legs[i][side]["rows"]) for i in live for side in ("new", "old")}
    # `only` chỉ giới hạn tờ bị ép đọc lại: mọi tờ vẫn được kiểm bản nhớ, vì tổng là của cả hồ sơ
    with parallel.pool(max(1, min(workers, len(tasks) or 1))) as ex:
        res = list(ex.map(_raw_sheet, tasks, [rows_of(t) for t in tasks], repeat(meta), [lanes[t["lane"]] for t in tasks], [stamp[(t["lane"], t["side"])] for t in tasks], [force and (not only or t["key"] in only) for t in tasks]))
    errors = [{k: r[k] for k in ("key", "side", "error")} for r in res if r["error"]]
    ready = [t for t in tasks if Path(t["out"]).is_file() and (t["key"], t["side"]) not in {(e["key"], e["side"]) for e in errors}]
    sheets = [_json(Path(t["out"])) for t in ready]

    known = _json(job / "dien" / "nhom.json", [])
    groups = shape_catalog(sheets, legends, cfg, known)
    _write(job / "dien" / "nhom.json", _remember(known, groups))
    rows = {side: {r["id"]: r for r in legends[side]["rows"]} for side in legends}
    base = {**rows["old"], **rows["new"]}
    items = {g["id"]: decide(g, base, answers) for g in groups}
    jobs = [(t["out"], items, {(d["shape"], d["status"], d["row"], tuple(d["cands"])): d["group"] for d in s["devices"]}, rows_of(t), answers, lanes[t["lane"]],
             str(job / "dien" / t["side"] / f"{t['key']}.json")) for t, s in zip(ready, sheets)]
    with parallel.pool(max(1, min(workers, len(jobs) or 1))) as ex:
        done = list(ex.map(_finish, jobs))
    out = _summary(done, groups, items, legends, answers, {t["key"]: t["levels"] for t in tasks}, dict(skipped), errors, cfg)
    out["lanes"] = {t["key"]: lanes[t["lane"]].get("name", lanes[t["lane"]]["group"]) for t in tasks}
    out["seconds"] = round(time.perf_counter() - t0, 1)
    _write(job / "dien.json", out)
    _write(job / "boq_dien.json", boq(out))
    return {"file": "dien.json", "boq_file": "boq_dien.json", "n_sheets": out["n_sheets"], "n_devices": out["n_devices"], "n_questions": len(out["questions"]), "errors": len(errors),
            "skipped": out["skipped"], "seconds": out["seconds"]}


def _panel_repeats(done: list, items: dict, levels: dict, cfg: dict) -> tuple:
    """Tủ cùng mã, hoặc cùng chỗ (≤ 0,5 m), trên hai loại tờ của cùng tầng -> ({(bộ, tờ): {nhóm: [các tờ cấp nguồn cùng tầng, mỗi tủ vẽ lặp một dòng]}}, [tủ cùng mã nằm hai chỗ khác nhau])."""
    def floors(key):
        m = re.fullmatch(r"\s*(\d+)(?:\s*-\s*(\d+))?\s*", levels.get(key, "") or "")
        return set(range(int(m[1]), int(m[2] or m[1]) + 1)) if m else {levels.get(key)} - {"", None}

    def same(a, b):
        (x, _, i), (y, _, j) = a.rpartition("-"), b.rpartition("-")
        return x == y and (i == j or "*" in (i, j))
    out, moved = defaultdict(lambda: defaultdict(list)), []
    for r in done:
        if re.search(cfg["panel_home"], r["key"]):
            continue
        homes = [q for q in done if q["side"] == r["side"] and re.search(cfg["panel_home"], q["key"]) and floors(r["key"]) & floors(q["key"]) and q["scale"] == r["scale"]]
        k, named = PT_MM / 1000 * (r["scale"] or 0), {tuple(at): name for name, (_g, at) in r["panel_at"].items()}
        for d in r["devices"]:
            if items[d["g"]]["kind"] != "tủ":
                continue
            at = [round(v, 1) for v in _center(d["box"])]
            name = named.get(tuple(at))
            hits = [(q, n, v[1]) for q in homes for n, v in q["panel_at"].items() if name and same(n, name)]
            near = [q["key"] for q in homes if any(items[e["g"]]["kind"] == "tủ" and math.dist(at, _center(e["box"])) * k <= 0.5 for e in q["devices"])]
            hit = hits[0] if hits else None
            if hit or near:
                out[r["side"], r["key"]][d["g"]].append(sorted({q["key"] for q in homes}))
            if hit and math.dist(at, hit[2]) * k > 0.5:
                moved.append({"side": r["side"], "panel": name, "sheet": r["key"], "home": hit[0]["key"], "m": round(math.dist(at, hit[2]) * k, 2), "at": at, "home_at": hit[2]})
    return {k: dict(v) for k, v in out.items()}, moved


def counted(s: dict, off, floors: dict) -> dict:
    """{nhóm: số cái cộng vào tổng, ĐÃ nhân số tầng} sau khi bỏ nhóm người không bốc và tủ đã đếm ở tờ cấp nguồn. floors = {tờ cùng bộ: số tầng}:
    mỗi tủ vẽ lặp chỉ trừ đúng số tầng mà các tờ cấp nguồn có bốc, tầng còn lại đếm ở tờ này."""
    f = s["floors"]
    again = lambda g: sum(min(f, sum(floors.get(k) or 0 for k in keys)) for keys in s["repeats"].get(g, []))
    return {g: n * f - again(g) for g, n in s["devices"].items() if g not in off and n * f > again(g)}


def totals_of(sheets: list, items: dict, answers: dict) -> dict:
    """Tổng một bộ, đã nhân số tầng. Trang dien/index.html tính lại đúng công thức này khi người đổi câu trả lời."""
    off, off_wire = set(answers.get("off") or []), set(answers.get("off_wire") or [])
    routes = [r for r in ROUTES if r not in (answers.get("off_route") or [])]
    dev, wire, out, floors = Counter(), Counter(), Counter(), {s["key"]: s["floors"] for s in sheets}
    for s in sheets:
        f = s["floors"]
        for g, n in counted(s, off, floors).items():
            dev[g] += n
        for code, m in s["wire"].items():
            if code not in off_wire:
                wire[code] += m * f
        for g, n in [*s["ends"].items(), *(s["home_ends"].items() if "home_m" in routes else ())]:      # bỏ tuyến về tủ thì bỏ luôn đoạn xuống tủ
            if g in off or "vertical_m" not in routes:
                continue
            h = height_of(items[g], answers)
            if h is None or s["run_mm"] is None:
                out["unknown_ends"] += n * f
            else:
                out["vertical_m"] += n * f * abs(s["run_mm"] - h) / 1000
        for k in ("shop_m", "proposed_m", "home_m"):
            out[k] += s[k] * f * (k in routes)
    return {"devices": dict(dev), "wire": {k: round(v, 1) for k, v in wire.items()}, **{k: round(out[k], 1) for k in ROUTES}, "unknown_ends": out["unknown_ends"]}


def _summary(done: list, groups: list, items: dict, legends: dict, answers: dict, levels: dict, skipped: dict, errors: list, cfg: dict) -> dict:
    count = defaultdict(Counter)
    for r in done:
        for d in r["devices"]:
            count[d["g"]][(r["side"], r["key"])] += 1
    side_n = lambda g, s: sum(n for (side, _k), n in count[g].items() if side == s)
    cat = [{"id": g["id"], **items[g["id"]], "raw_row": g["row"], "status": g["status"], "cands": g["cands"], "layer": g["layer"], "inner": list(g["inner"]), "thumb": g["thumb"], "at": g["at"], "new": side_n(g["id"], "new"),
            "old": side_n(g["id"], "old"), "sheets": sorted({k for _s, k in count[g["id"]]})} for g in groups]
    cat.sort(key=lambda c: (-c["new"] - c["old"], c["id"]))
    questions = [{"type": "ký hiệu", "group": c["id"], "n": c["new"] + c["old"], "text": "Chọn đúng dòng của bảng ký hiệu" if c["cands"] else "Hình này không có trong bảng ký hiệu, đặt tên hoặc bỏ"}
                 for c in cat if c["by"] in ("chờ chọn", "chưa có tên")]
    need = Counter()
    for r in done:
        for c in r["circuits"]:
            need.update(c["vertical_unknown"])
        need.update(r["home_unknown"])
    need.pop("cao độ đi dây", 0)
    questions += [{"type": "cao độ", "kind": k, "n": n, "text": "Cao độ lắp không ghi trên bản vẽ nên chưa tính được đoạn lên xuống"} for k, n in need.most_common()]
    repeats, moved = _panel_repeats(done, items, levels, cfg)

    no_run = [f"{r['side']}/{r['key']}" for r in done if r["run_mm"] is None]
    if no_run:
        questions.append({"type": "cao độ", "kind": "tuyến dây", "n": len(no_run), "text": "Cao độ đi dây không ghi trên các tờ này", "sheets": no_run})
    codes = sorted({c for r in done for c in r["wire_by_code"] if c != NO_CODE} - set(answers.get("cable") or {}))
    if codes:
        questions.append({"type": "quy cách dây", "codes": codes, "n": len(codes), "text": "Quy cách dây và ống luồn theo mã"})
    sheets = [{"side": r["side"], "key": r["key"], "levels": levels.get(r["key"], ""), "scale": r["scale"], "scale_source": r["scale_source"], "run_mm": r["run_mm"], "run_from": r["run_from"],
               "devices": dict(Counter(d["g"] for d in r["devices"])), "wire": r["wire_by_code"], "wire_m": round(sum(r["wire_by_code"].values()), 1), "shop_m": r["shop_m"], "proposed_m": r["proposed_m"],
               "home_m": r["home_m"], "vertical_m": round(sum(c["vertical_m"] for c in r["circuits"]) + r["home_vertical_m"], 2), "ends": dict(sum((Counter(c["ends"]) for c in r["circuits"]), Counter())), "home_ends": r["home_ends"],
               "tray_levels": sorted({v for v, _t in r["levels"]}), "floors": (answers.get("floors") or {}).get(r["key"], floors_of(levels.get(r["key"], ""))), "repeats": repeats.get((r["side"], r["key"]), {}), "topology": dict(Counter(c["topology"] for c in r["circuits"])),
               "no_home": sum(1 for c in r["circuits"] if c["wires"] and not c["panels"] and not c["tray"]), "open_ends": sum(c["open_ends"] for c in r["circuits"]), "homes_elsewhere": r["homes_elsewhere"], "to_equipment": r["to_equipment"]} for r in done]
    legend = {s: {"sheet": v["sheet"], "borrowed": v["borrowed"], "rows": [{**item_of(r), "tags": r["tags"], "table": r["table"], "thumb": _thumb([q for x in r["shapes"] for q in x["polys"]]) if r["shapes"] else None}
                                                                           for r in v["rows"]]} for s, v in legends.items()}
    ids, row_ids = {g["id"] for g in groups}, {r["id"] for v in legends.values() for r in v["rows"]}
    lost = [{"id": g, "name": v.get("name", ""), "why": "không còn hình này trên các tờ đang bốc" if g not in ids else "dòng ký hiệu đã chọn không còn trong bảng"} for g, v in (answers.get("shapes") or {}).items()
            if g not in ids or (v.get("row") and v["row"] not in row_ids)] + [{"id": g, "name": "", "why": "mục bỏ tích không còn trên các tờ đang bốc"} for g in answers.get("off") or [] if g not in ids]
    totals = {side: totals_of([s for s in sheets if s["side"] == side], items, answers) for side in ("new", "old")}
    return {"schema": SCHEMA, "sig": hashlib.sha1("|".join(sorted(r["sha"] for r in done)).encode()).hexdigest()[:8], "totals": totals, "n_sheets": dict(Counter(r["side"] for r in done)), "n_devices": dict(Counter(s for g in count.values() for (s, _k), n in g.items() for _ in range(n))), "skipped": skipped,
            "errors": errors, "answers": answers, "answers_lost": lost, "questions": questions, "catalog": cat, "panels_moved": moved, "sheets": sorted(sheets, key=lambda s: (s["key"], s["side"])), "legend": legend}


def boq(out: dict) -> dict:
    """Dòng BoqRowDto theo tờ. Chỉ nhóm đã có tên chắc (khớp bảng hoặc người chọn); nhóm đang chờ thì liệt kê riêng, không cộng."""
    cat = {c["id"]: c for c in out["catalog"]}
    res = {}
    for side in ("old", "new"):
        rows, wait, floors = [], Counter(), {s["key"]: s["floors"] for s in out["sheets"] if s["side"] == side}
        for s in (s for s in out["sheets"] if s["side"] == side):
            for g, n in sorted(counted(s, out["answers"].get("off") or [], floors).items()):
                c = cat[g]
                if c["by"] not in ("người", "bảng ký hiệu"):
                    wait[c["id"]] += n
                    continue
                rows.append({"rowIndex": len(rows) + 1, "codeMain": c["tag"], "codeFloor": s["levels"], "codeSize": "", "description": c["name"], "typeOfItem": SHEET_OF.get(c["kind"], "ELECTRICAL FIXTURE"),
                             "quantity": n, "remark": f"sơ bộ từ PDF · tờ {s['key']}" + ("" if s["floors"] == 1 else f" · {s['floors']} tầng, trừ tủ đã đếm ở tờ cấp nguồn" if n % s["floors"] else f" · {n // s['floors']}/tầng × {s['floors']} tầng") + (f" · {c['mount']}" if c["mount"] else ""), "elementIds": []})
        res[side] = {"sourceApp": "lp-spec-qltk", "message": f"Thiết bị điện sơ bộ từ PDF, bộ {'cũ' if side == 'old' else 'mới'}", "rows": rows, "waiting": dict(wait)}
    return {"contract": "BoqCommitDto.rows = BoqRowDto (LP/Lib/Sync)", "menuIndex": MENU,
            "note": "Tờ điển hình đã nhân số tầng (ghi trong remark). Tủ cùng mã vẽ trên cả tờ chiếu sáng và tờ cấp nguồn của một tầng chỉ đếm một lần. Mét dây nằm ở dien.json vì BOQ chưa có mục dây và ống luồn điện.", **res}
