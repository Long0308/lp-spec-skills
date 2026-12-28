# -*- coding: utf-8 -*-
"""Tầng PHÂN TÍCH — đọc hiểu hồ sơ trước khi kết luận (theo quy trình 5 bước của skill boq):

  1. kiểm hồ sơ      danh mục, ký hiệu/ghi chú, sơ đồ nguyên lý, mặt bằng, điển hình
  2. từ điển dự án   mã hệ, mã thiết bị, chữ viết tắt lấy từ CHÍNH hồ sơ (legend + cách đặt tên)
  3. đối chiếu       loại phòng, hệ thống, sơ đồ nguyên lý, chuyển trục, độ đầy đủ

Mọi luật ở đây là tất định (regex + hình học). Chỗ nào chỉ là ứng viên thì gắn `can_ra=True`.
Sơ đồ nguyên lý và ghi chú chỉ cho NGỮ CẢNH, không tự làm tăng số lượng thiết bị.
"""
from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median

from . import diff, inventory, sheetname
from .config import cache_dir, tokens

_WS = re.compile(r"\s+")


def _items(row: dict) -> list:
    data = json.loads((cache_dir() / f"{row['sha256'][:24]}.json").read_text(encoding="utf-8"))
    return [it for it in data["pages"][0]["items"] if it[5] != "x"]


def load_profile() -> dict:
    return tokens()


# ------------------------------------------------------------------ phân loại nhãn

def classify_tokens(items: list, prof: dict, strip_x0: float | None) -> dict:
    """Đếm nhãn theo lớp: ống (cỡ + hệ), ống gió, mã thiết bị, aptomat, cáp. Bỏ vùng khung tên."""
    out = {k: Counter() for k in ("pipe", "duct", "equip", "breaker", "cable", "level")}
    pats = {k: [re.compile(p, re.I) for p in v] for k, v in prof["patterns"].items()}
    equip_prefix = set(prof["equipment_prefixes"])
    for it in items:
        if strip_x0 and (it[1] + it[3]) / 2 >= strip_x0:
            continue
        up = _WS.sub(" ", it[0]).strip().upper()
        if not up or len(up) > 60:
            continue
        for kind in ("pipe", "duct", "breaker", "cable"):
            for pat in pats[kind]:
                m = pat.search(up)
                if m:
                    out[kind][_WS.sub("", m.group(0))] += 1
                    break
        m = pats["equip"][0].match(up)
        if m and m.group(1) in equip_prefix:
            out["equip"][m.group(0)] += 1
        if pats["level"][0].fullmatch(up):
            out["level"][up] += 1
    return out


def _delta(co: Counter, cn: Counter) -> dict:
    keys = set(co) | set(cn)
    return {"added": sorted(k for k in keys if cn[k] and not co[k]),
            "removed": sorted(k for k in keys if co[k] and not cn[k]),
            "count_changed": sorted((k, co[k], cn[k]) for k in keys if co[k] and cn[k] and co[k] != cn[k])}


# ------------------------------------------------------------------ loại phòng

def room_types(rows: list[dict], prof: dict) -> dict:
    """Mã loại phòng CHỈ đếm trên mặt bằng của khu có phòng (tránh K1…K4 là contactor ở sơ đồ tủ)."""
    rx = re.compile(prof["room_type"]["code_regex"])
    zones = set(prof["room_type"]["zones"])
    exclude = set(prof["room_type"]["exclude_codes"])
    name_rx = re.compile(prof["room_type"]["name_regex"])
    codes: dict[str, dict] = {}
    names: dict[str, str] = {}
    for r in rows:
        if r.get("error") or r.get("plot_error"):
            continue
        items = _items(r)
        if r["kind"] == "dien_hinh":                       # tờ điển hình định nghĩa tên đầy đủ
            for it in items:
                m = name_rx.match(_WS.sub(" ", it[0]).strip().upper())
                if m:
                    code = re.sub(r"\s+", "", m.group("code")).replace("`", "'")
                    names.setdefault(code, m.group(0).strip())
        if r["kind"] != "mat_bang" or r["sid"]["zone"] not in zones:
            continue
        strip = r["tb"].get("strip_x0") or 1e9
        for it in items:
            if (it[1] + it[3]) / 2 >= strip:
                continue
            up = it[0].strip().upper().replace("`", "'")
            if rx.fullmatch(up) and up not in exclude:
                c = codes.setdefault(up, {"labels": 0, "sheets": set(), "levels": set()})
                c["labels"] += 1
                c["sheets"].add(r["key"])
                if r["levels"]:
                    c["levels"].add(r["levels"])
    return {"codes": {k: {"labels": v["labels"], "n_sheets": len(v["sheets"]),
                          "sheets": sorted(v["sheets"])[:40], "levels": sorted(v["levels"])[:30]}
                      for k, v in codes.items()},
            "names": names}


# ------------------------------------------------------------------ từ điển (legend)

LEGEND_STOP = {"INDEX", "DATE", "NOTE", "NOTES", "REMARKS", "MATERIAL", "DESCRIPTION", "SCALE", "NTS", "ITEM",
               "HOSE", "ORIFICE", "TYPE", "SIZE", "QTY", "SYMBOL", "LEGEND", "TOWER", "A", "B"}


def is_abbreviation(code: str, desc: str) -> bool:
    """Mã có phải chữ viết tắt của mô tả không: cùng chữ đầu, và các chữ của mã xuất hiện đúng thứ tự trong mô tả
    (PW ~ POTABLE WATER · HWR ~ HOT WATER RETURN PIPE · THV ~ THERMOSTATIC VALVE)."""
    c = re.sub(r"[^A-Z]", "", code.upper())
    d = re.sub(r"[^A-Z]", "", desc.upper())
    if not c or not d or c[0] != d[0]:
        return False
    pos = 0
    for ch in c:
        pos = d.find(ch, pos)
        if pos < 0:
            return False
        pos += 1
    return True


def legend_dictionary(rows: list[dict]) -> list[dict]:
    """Ứng viên (mã -> diễn giải) trên tờ ký hiệu / ghi chú: mã IN HOA ngắn + dòng mô tả cùng hàng.

    Mô tả nằm bên TRÁI hay bên PHẢI mã là tuỳ cách dàn bảng của từng tờ, và khoảng cách không phân biệt được (ở PRJ, mô tả
    đúng nằm bên trái cách 211 pt, còn bên phải cách 97 pt là mô tả của bảng kế bên). Nên mỗi tờ bỏ phiếu: phía nào có nhiều
    mã LÀ CHỮ VIẾT TẮT của mô tả hơn thì là phía đúng; hoà thì giữ bên phải. Mục không qua phép viết tắt mang `can_ra`."""
    code_rx = re.compile(r"^[A-Z][A-Z0-9/.&-]{1,7}$")
    out = []
    for r in rows:
        if r.get("error") or r["kind"] != "legend_ghi_chu" or r.get("plot_error"):
            continue
        items = [it for it in _items(r)]
        cand = []
        code_items = [c for c in items if code_rx.match(c[0].strip()) and c[0].strip() not in LEGEND_STOP]
        for it in items:
            code = it[0].strip()
            if not code_rx.match(code) or code.isdigit() or code.endswith("-") or code in LEGEND_STOP:
                continue
            h = max(it[4] - it[2], 4.0)
            mid = (it[2] + it[4]) / 2

            def pick(side):
                best = None
                for o in items:
                    t = o[0].strip()
                    if o is it or len(t) < 6 or code_rx.match(t):
                        continue
                    gap = (o[1] - it[3]) if side == "right" else (it[1] - o[3])
                    dy = abs((o[2] + o[4]) / 2 - mid)
                    if not (0 < gap < (260 if side == "right" else 330)) or dy > max(1.3 * h, 9.0):   # mã đặt giữa hai dòng Anh / Việt
                        continue
                    k = (round(gap / 12), dy, o[2])               # cột gần nhất, rồi hàng gần nhất, rồi dòng trên
                    if best is None or k < best[0]:
                        best = (k, o)
                if best is None:
                    return None
                o = best[1]
                # dòng thứ hai (bản dịch) = dòng sát bên cùng cột mà KHÔNG có mã riêng đứng ngang hàng với nó
                more = [x for x in items if x is not o and abs(x[1] - o[1]) <= 4 and 0 < abs(x[2] - o[2]) <= 2.4 * h
                        and len(x[0].strip()) >= 6 and not code_rx.match(x[0].strip())
                        and not any(c is not it and abs(c[1] - it[1]) <= 8 and abs((c[2] + c[4]) / 2 - (x[2] + x[4]) / 2) <= 4.5
                                    for c in code_items)]
                more.sort(key=lambda x: abs(x[2] - o[2]))
                lines = sorted([o] + more[:1], key=lambda x: x[2])
                return " / ".join(_WS.sub(" ", x[0]).strip() for x in lines)
            cand.append((it, code, pick("left"), pick("right")))
        votes = {side: sum(1 for _it, code, left, right in cand
                           if (left if side == "left" else right) and is_abbreviation(code, left if side == "left" else right))
                 for side in ("left", "right")}
        side = "left" if votes["left"] > votes["right"] else "right"
        for it, code, left, right in cand:
            desc = left if side == "left" else right
            if not desc:
                continue
            out.append({"code": code, "desc": desc, "sheet": r["key"], "group": r["group"], "box": it[1:5],
                        "side": side, "can_ra": not is_abbreviation(code, desc)})
    seen, uniq = set(), []
    for d in out:
        k = (d["group"], d["code"], d["desc"].upper())
        if k not in seen:
            seen.add(k); uniq.append(d)
    return uniq


# ------------------------------------------------------------------ sơ đồ nguyên lý

LEVEL_RX = re.compile(r"^(?:LEVEL|TẦNG|TANG)\s*(\d{1,2}[A-Z]?)$", re.I)
SIZE_RX = [re.compile(p, re.I) for p in (
    r"^DN\s*\d{2,4}\b", r"^\d{2,4}\s*[xX×]\s*\d{2,4}\b", r"^[ØD]\s*\d{2,4}\b")]


def level_ladder(items: list) -> dict | None:
    """Thang tầng của một sơ đồ: y của mỗi tầng = TRUNG VỊ các nhãn cùng tên; bước tầng = trung vị."""
    by = defaultdict(list)
    for it in items:
        m = LEVEL_RX.match(_WS.sub(" ", it[0]).strip())
        if m:
            by[m.group(1).upper()].append((it[2] + it[4]) / 2)
    if len(by) < 3:
        return None
    levels = sorted(((k, median(v)) for k, v in by.items()), key=lambda kv: kv[1])
    steps = [levels[i + 1][1] - levels[i][1] for i in range(len(levels) - 1)]
    steps = [s for s in steps if s > 1.0]
    if not steps:
        return None
    return {"levels": levels, "pitch": median(steps)}


def riser_table(items: list, strip_x0: float | None) -> dict | None:
    """Bảng chéo TẦNG × TRỤC từ nhãn kích thước. Dung sai đều suy từ bước tầng (không số cứng)."""
    lad = level_ladder(items)
    if lad is None:
        return None
    pitch = lad["pitch"]
    sizes = []
    for it in items:
        if strip_x0 and (it[1] + it[3]) / 2 >= strip_x0:
            continue
        s = _WS.sub("", it[0]).upper()
        if any(p.match(s) for p in SIZE_RX):
            sizes.append(((it[1] + it[3]) / 2, (it[2] + it[4]) / 2, it[0].strip(), it[1:5]))
    if len(sizes) < 3:
        return None
    cols: list[list] = []
    for s in sorted(sizes):
        if cols and s[0] - cols[-1][-1][0] <= pitch * 0.6:
            cols[-1].append(s)
        else:
            cols.append([s])
    cols = [c for c in cols if len(c) >= 3]
    cells, unassigned = [], 0
    for ci, col in enumerate(cols):
        cx = median(s[0] for s in col)
        for x, y, text, box in col:
            name, ly = min(lad["levels"], key=lambda L: abs(L[1] - y))
            if abs(ly - y) > pitch * 0.75:
                unassigned += 1
                continue
            cells.append({"level": name, "col": ci, "col_x": round(cx, 1), "value": text, "box": box})
    total = sum(len(c) for c in cols)
    return {"n_levels": len(lad["levels"]), "pitch_pt": round(pitch, 2), "n_cols": len(cols),
            "n_labels": total, "assigned_pct": round(100.0 * (total - unassigned) / total, 1) if total else 0.0,
            "cells": cells}


def riser_transfers(items: list, strip_x0: float | None) -> list[dict]:
    """CHUYỂN TRỤC trên sơ đồ: một trục (cột nhãn cỡ) có hoành độ đổi theo tầng.

    Dấu hiệu đo được: trong cùng một cột trục, các nhãn ở dải tầng trên nằm quanh x1, dải tầng dưới
    nằm quanh x2, |x2 - x1| vượt 25 % bước tầng và mỗi phía có >= 2 nhãn. Trả tầng xảy ra + bbox.
    """
    tab = riser_table(items, strip_x0)
    if tab is None:
        return []
    lad = level_ladder(items)
    order = {name: i for i, (name, _) in enumerate(lad["levels"])}
    by_col = defaultdict(list)
    for c in tab["cells"]:
        by_col[c["col"]].append(c)
    found = []
    for col, cells in by_col.items():
        cells = sorted(cells, key=lambda c: order[c["level"]])
        xs = [(c["box"][0] + c["box"][2]) / 2 for c in cells]
        best = None
        for k in range(2, len(cells) - 1):
            a, b = median(xs[:k]), median(xs[k:])
            spread = max(max(abs(x - a) for x in xs[:k]), max(abs(x - b) for x in xs[k:]))
            jump = abs(b - a)
            if jump > 0.25 * tab["pitch_pt"] and jump > 3 * max(spread, 1.0):
                if best is None or jump > best[0]:
                    best = (jump, k, a, b)
        if best:
            jump, k, a, b = best
            up, dn = cells[k - 1], cells[k]
            found.append({"col": col, "between": [up["level"], dn["level"]],
                          "x_from": round(a, 1), "x_to": round(b, 1), "jump_pt": round(jump, 1),
                          "size_above": up["value"], "size_below": dn["value"],
                          "box": [min(up["box"][0], dn["box"][0]), min(up["box"][1], dn["box"][1]),
                                  max(up["box"][2], dn["box"][2]), max(up["box"][3], dn["box"][3])],
                          "can_ra": True})
    return found


def _real_m(dist_pt: float, scale: str) -> float | None:
    m = re.search(r"1\s*[:/]\s*(\d{2,4})", scale or "")
    return round(dist_pt * 25.4 / 72 * int(m.group(1)) / 1000.0, 2) if m else None


def plan_riser_shifts(rows: list[dict], prof: dict) -> list[dict]:
    """CHUYỂN TRỤC giữa hai mặt bằng tầng kề nhau của cùng một bộ: cùng mã trục, toạ độ (đã khử
    lệch trang bằng các nhãn duy nhất) dời quá dung sai trong khi phần lớn nhãn khác đứng yên."""
    tag_rx = re.compile(prof["riser_tag_regex"])
    series = defaultdict(list)
    for r in rows:
        if r.get("error") or r.get("plot_error") or r["kind"] != "mat_bang":
            continue
        m = re.match(r"(\d{3})(\d{2})", r["sid"]["number"])
        if m and r["levels"]:
            series[(r["group"], r["sid"]["letter"], r["sid"]["zone"], m.group(1))].append(r)
    out = []
    for key, lst in series.items():
        lst.sort(key=lambda r: r["sid"]["number"])
        for a, b in zip(lst, lst[1:]):
            if a["levels"] == b["levels"]:
                continue                                   # hai tờ cùng tầng (khác hệ) — nhãn lệch không phải chuyển trục
            ia, ib = _items(a), _items(b)
            strip = min(a["tb"].get("strip_x0") or 1e9, b["tb"].get("strip_x0") or 1e9)
            ia = [i for i in ia if (i[1] + i[3]) / 2 < strip]
            ib = [i for i in ib if (i[1] + i[3]) / 2 < strip]
            td = diff.diff_text(ia, ib)
            if td["n_anchor"] < 15 or td["n_same"] < 0.3 * max(1, min(len(ia), len(ib))):
                continue                                   # hai tờ không cùng nền -> không kết luận
            for mv in td["moved"]:
                t = mv["text"].strip().upper()
                if tag_rx.fullmatch(t) and mv["dist"] >= prof["riser_shift_min_pt"]:
                    out.append({"group": a["group"], "tag": t, "from_sheet": a["key"], "to_sheet": b["key"],
                                "from_level": a["levels"], "to_level": b["levels"],
                                "shift_pt": mv["dist"], "shift_mm_paper": round(mv["dist"] * 25.4 / 72, 1),
                                "shift_m": _real_m(mv["dist"], b["tb"].get("scale", "")),
                                "box": mv["new"], "can_ra": True})
    return out


# ------------------------------------------------------------------ độ đầy đủ

def completeness(old: list[dict], new: list[dict], roots: dict | None = None) -> dict:
    def ok(rows):
        return [r for r in rows if not r.get("error")]
    ocr_log = []
    new_keys = {r["key"] for r in ok(new)}
    new_zones = {r["sid"]["zone"] for r in ok(new)}

    def listed(rows):
        got = {}
        for r in ok(rows):
            if r["kind"] != "danh_muc":
                continue
            n_before = len(got)
            for it in _items(r):
                for k in sheetname.find_all(it[0]):
                    got.setdefault(k, r["key"])
            if roots and len(got) - n_before < 5:          # bậc 0–1 không đọc ra bảng -> bậc 3
                from . import ocr
                try:
                    items = ocr.ocr_pdf_cached(Path(roots[r["release"]]) / r["rel"], r["sha256"])
                except Exception as e:                      # thiếu OCR chỉ mất phần đọc danh mục dạng ảnh, không được làm hỏng cả bước
                    ocr_log.append({"release": r["release"], "sheet": r["key"], "n_ocr_items": 0, "n_sheet_numbers": 0, "error": f"{type(e).__name__}: {e}"[:200]})
                    print(f"CẢNH BÁO: không đọc được danh mục dạng ảnh {r['key']}: {type(e).__name__}")
                    continue
                keys = ocr.sheet_keys_from_ocr(items)
                for k in keys:
                    got.setdefault(k, r["key"])
                ocr_log.append({"release": r["release"], "sheet": r["key"], "n_ocr_items": len(items),
                                "n_sheet_numbers": len(keys)})
        return got

    old_list, new_list = listed(old), listed(new)
    in_scope_old_list = {k: v for k, v in old_list.items() if k.rsplit("-", 1)[-1] in new_zones}
    # khoảng trống trong dãy số: cùng bộ môn + khu + 3 chữ số đầu, thiếu số ở giữa
    gaps = []
    series = defaultdict(list)
    for r in ok(new):
        m = re.fullmatch(r"(\d{3,4})(\d{2})", r["sid"]["number"].split(".")[0])
        if m:
            series[(r["group"], r["sid"]["letter"], r["sid"]["zone"], m.group(1))].append(int(m.group(2)))
    old_keys = {r["key"]: r for r in ok(old)}
    for (group, letter, zone, head), nums in sorted(series.items()):
        have = set(nums)
        for n in range(min(nums), max(nums) + 1):
            if n not in have:
                key = f"{letter}-{head}{n:02d}-{zone}"
                gaps.append({"group": group, "key": key, "in_old": key in old_keys,
                             "old_title": old_keys[key]["tb"]["title"] if key in old_keys else ""})
    # "TỜ x/y": thiếu tờ nào trong bộ
    sheet_sets = defaultdict(dict)
    for r in ok(new):
        m = re.search(r"(.*?)[-–]?\s*(?:TỜ|SHEET)\s*(\d+)\s*(?:/|OF)\s*(\d+)", r["tb"]["title_vi"].upper())
        if m:
            sheet_sets[(r["group"], _WS.sub(" ", m.group(1)).strip(), int(m.group(3)))][int(m.group(2))] = r["key"]
    missing_sheets = [{"group": g, "title": t, "total": tot, "have": sorted(v), "missing": [i for i in range(1, tot + 1) if i not in v]}
                      for (g, t, tot), v in sheet_sets.items() if any(i not in v for i in range(1, tot + 1))]
    # tham chiếu chéo trong ghi chú: "REFER TO DRAWING NO. PRJ-M-00001-GEN-00"
    refs = defaultdict(set)
    for r in ok(new):
        for note in r["tb"].get("notes", []):
            for k in sheetname.find_all(note):
                refs[k].add(r["key"])
    broken_refs = [{"ref": k, "n_sheets": len(v), "example": sorted(v)[0]} for k, v in sorted(refs.items())
                   if k not in new_keys]
    return {
        "new_has_drawing_list": bool(new_list), "n_new_list_sheets": sum(1 for r in ok(new) if r["kind"] == "danh_muc"),
        "n_old_list_sheets": sum(1 for r in ok(old) if r["kind"] == "danh_muc"),
        "n_listed_old": len(old_list),
        "listed_old_missing_in_new": sorted(({"key": k, "list_sheet": v, "old_has_file": k in old_keys,
                                              "old_title": old_keys[k]["tb"]["title"] if k in old_keys else ""}
                                             for k, v in in_scope_old_list.items() if k not in new_keys),
                                            key=lambda d: d["key"]),
        "new_not_in_old_list": sorted(k for k in new_keys if old_list and k not in old_list),
        "number_gaps": gaps, "missing_sheets_of_set": missing_sheets, "broken_refs": broken_refs,
        "ocr_log": ocr_log,
        # đối chứng OCR: số hiệu đọc từ danh mục CŨ có bao nhiêu cái trùng file thật của bộ CŨ
        "old_list_hits_old_files": sum(1 for k in old_list if k in old_keys),
        "old_files_not_in_old_list": sorted(k for k in old_keys if old_list and k not in old_list)[:400],
        "n_old_files": len(old_keys),
    }


# ------------------------------------------------------------------ chạy

def run(job_dir: Path) -> dict:
    job_dir = Path(job_dir)
    old, new = ([r for r in inventory.load(job_dir / f"inventory_{s}.json") if not r.get("error")] for s in ("old", "new"))
    m = json.loads((job_dir / "pairs.json").read_text(encoding="utf-8"))
    prof = load_profile()
    roots = json.loads((job_dir / "job.json").read_text(encoding="utf-8"))
    by_rel = {"old": {r["rel"]: r for r in old}, "new": {r["rel"]: r for r in new}}

    # hệ thống: so trên các CẶP đã ghép (cùng phạm vi), cộng theo nhóm
    sys_group = defaultdict(lambda: {k: [Counter(), Counter()] for k in ("pipe", "duct", "equip", "breaker", "cable")})
    schematics = []
    for p in m["pairs"]:
        if not (p["old"] and p["new"]) or (p.get("diff") or {}).get("broken_plot"):
            continue
        ro, rn = by_rel["old"][p["old"]["rel"]], by_rel["new"][p["new"]["rel"]]
        io, in_ = _items(ro), _items(rn)
        to = classify_tokens(io, prof, ro["tb"].get("strip_x0"))
        tn = classify_tokens(in_, prof, rn["tb"].get("strip_x0"))
        p["tokens"] = {k: _delta(to[k], tn[k]) for k in ("pipe", "duct", "equip", "breaker", "cable")}
        p["token_changes"] = sum(len(v["added"]) + len(v["removed"]) + len(v["count_changed"]) for v in p["tokens"].values())
        for k in sys_group[p["group"]]:
            sys_group[p["group"]][k][0].update(to[k]); sys_group[p["group"]][k][1].update(tn[k])
        if p["kind"] == "so_do_nguyen_ly":
            tab_o, tab_n = riser_table(io, ro["tb"].get("strip_x0")), riser_table(in_, rn["tb"].get("strip_x0"))
            cell_changes = []
            if tab_o and tab_n:
                co, cn = Counter(), Counter()
                for c in tab_o["cells"]:
                    co[(c["level"], _WS.sub("", c["value"]).upper())] += 1
                for c in tab_n["cells"]:
                    cn[(c["level"], _WS.sub("", c["value"]).upper())] += 1
                for k in sorted(set(co) | set(cn)):
                    if co[k] != cn[k]:
                        cell_changes.append({"level": k[0], "value": k[1], "old": co[k], "new": cn[k]})
            d = p.get("diff") or {}
            schematics.append({
                "id": p["id"], "key": p["key"], "group": p["group"], "title": p["title"],
                "verdict": d.get("verdict", ""), "body": (d.get("text") or {}).get("body"),
                "body_change_pct": (d.get("raster") or {}).get("body_change_pct"),
                "table_old": {k: tab_o[k] for k in ("n_levels", "n_cols", "n_labels", "assigned_pct")} if tab_o else None,
                "table_new": {k: tab_n[k] for k in ("n_levels", "n_cols", "n_labels", "assigned_pct")} if tab_n else None,
                "cell_changes": cell_changes[:120], "n_cell_changes": len(cell_changes),
                "transfers_old": riser_transfers(io, ro["tb"].get("strip_x0")),
                "transfers_new": riser_transfers(in_, rn["tb"].get("strip_x0")),
                "token_changes": p["token_changes"], "highlight_pdf": d.get("highlight_pdf", ""),
            })

    systems = {g: {k: {"n_codes_old": len(v[0]), "n_codes_new": len(v[1]),
                       "n_labels_old": sum(v[0].values()), "n_labels_new": sum(v[1].values()), **_delta(v[0], v[1])}
                   for k, v in d.items()} for g, d in sys_group.items()}

    rooms_o, rooms_n = room_types(old, prof), room_types(new, prof)
    names = {**rooms_o["names"], **rooms_n["names"]}
    codes = sorted(set(rooms_o["codes"]) | set(rooms_n["codes"]))
    rooms = [{"code": c, "name": names.get(c, ""),
              "old_labels": rooms_o["codes"].get(c, {}).get("labels", 0), "old_sheets": rooms_o["codes"].get(c, {}).get("n_sheets", 0),
              "new_labels": rooms_n["codes"].get(c, {}).get("labels", 0), "new_sheets": rooms_n["codes"].get(c, {}).get("n_sheets", 0),
              "new_levels": rooms_n["codes"].get(c, {}).get("levels", []),
              "status": "moi" if c not in rooms_o["codes"] else "bo" if c not in rooms_n["codes"] else "giu",
              "family": re.match(r"[A-Z]+", c).group(0)} for c in codes]

    dict_o, dict_n = legend_dictionary(old), legend_dictionary(new)
    ko = {(d["group"], d["code"]): d for d in dict_o}
    kn = {(d["group"], d["code"]): d for d in dict_n}
    dictionary = [{"group": k[0], "code": k[1], "old": ko.get(k, {}).get("desc", ""), "new": kn.get(k, {}).get("desc", ""),
                   "old_sheet": ko.get(k, {}).get("sheet", ""), "new_sheet": kn.get(k, {}).get("sheet", ""),
                   "status": "moi" if k not in ko else "bo" if k not in kn else
                   ("sua" if ko[k]["desc"].upper() != kn[k]["desc"].upper() else "giu")}
                  for k in sorted(set(ko) | set(kn))]

    out = {
        "systems": systems, "rooms": rooms, "room_names": names, "dictionary": dictionary,
        "schematics": schematics,
        "plan_riser_shifts": {"old": plan_riser_shifts(old, prof), "new": plan_riser_shifts(new, prof)},
        "completeness": completeness(old, new, roots),
        "pending_notes": [{"release": r["release"], "file": r["file"], "key": r["key"], "group": r["group"],
                           "levels": r["levels"], "n": len(r["tb"].get("pending_notes", [])),
                           "text": " | ".join(sorted({x["text"] for x in r["tb"].get("pending_notes", [])}))[:300]}
                          for r in old + new if r["tb"].get("pending_notes")],
        "missing_titleblock": [{"release": r["release"], "file": r["file"], "key": r["key"], "group": r["group"],
                                "missing": r["tb"].get("missing", [])}
                               for r in old + new if "khung_ten" in r["tb"].get("missing", []) or "title" in r["tb"].get("missing", [])],
        "plot_errors": [{"release": r["release"], "file": r["file"], "rel": r["rel"], "group": r["group"],
                         "reason": r["plot_error"]} for r in old + new if r.get("plot_error")],
        "name_mismatch": [{"release": r["release"], "file": r["file"], "group": r["group"],
                           "file_key": r["key"], "titleblock_no": r["tb"]["drawing_no"]}
                          for r in old + new if r.get("name_mismatch")],
    }
    (job_dir / "pairs.json").write_text(json.dumps(m, ensure_ascii=False), encoding="utf-8")   # kèm tokens theo cặp
    (job_dir / "analysis.json").write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    return out
