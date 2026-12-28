# -*- coding: utf-8 -*-
"""Thống kê LOẠI CĂN / PHÒNG: tên từng loại (lấy từ tờ điển hình) và SỐ CĂN theo từng tầng ở hai bộ.

Cách đếm (tất định, không suy diễn):
  - Mã loại căn là nhãn ngắn trên MẶT BẰNG của khu có phòng (profiles/tokens.json › room_type.zones).
  - Một căn xuất hiện trên mặt bằng của mọi bộ môn, nên KHÔNG cộng theo tờ. Với mỗi TẦNG, lấy mọi tờ
    mặt bằng phủ tầng đó; số căn của một mã = số nhãn mà ĐA SỐ các tờ thống nhất (mode).
  - Tờ ghi "26-30" phủ 5 tầng: mỗi tầng 26…30 đều nhận số đó.
  - Tên đầy đủ chỉ lấy từ tờ điển hình ("STANDARD KING - K1"). Mã không có tên thì để trống và ghi chú.

Dùng:  python scripts/thong_ke_can.py --job <tên job>   ->  <job>/room_schedule.json
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "core"))

from lpspec import inventory  # noqa: E402
from lpspec.config import OUT_DIR, cache_dir, tokens  # noqa: E402
from lpspec.numbering import plain  # noqa: E402

CODE_RE = re.compile(r"^(K|D|DK|SK|DS|SD|DD|PS)[ -]?(\d{0,2})('?)((?: ?- ?C)?)$|^(DDA)$")
NAME_RE = re.compile(r"^(STANDARD|CLUB|SUITE|DELUXE|PRESIDENTIAL)\s+(KING|DOUBLE|SUITE|2 BED)\s*-?\s*(.+)$")
BARE_EXCLUDED = {"D", "DC", "DCU", "SD", "PS", "DS", "SK", "DK"}     # nhãn trùng ký hiệu khác (cửa, đầu báo khói…)
REVIEW_CODES: set[str] = set()   # "DD" từng nằm đây; tờ điển hình lần 0 (DELUXE DOUBLE - DD) và CAD bộ mới xác nhận nó là loại căn
# trước 22/12/2026:                                                # có tên loại căn nhưng xuất hiện gần như mọi tờ


ROOM_TAG_RE = re.compile(r"^[A-Z]{1,3}\d{2}[A-Z]?$")     # số phòng trên thẻ (PRJ: CH01, CH05A); tiền tố thật do dự án quyết định
AREA_RE = re.compile(r"^\d{2,3}[.,]\d{2} ?m²$")
CODE_SHAPE = re.compile(r"^[A-Z]{1,3}(?:\s?-?\s?\d{1,2})?['`]?(?:\s?-\s?C)?$")   # hình dạng một mã căn, kể cả mã TRẦN: D, PS, RCS


# dự án không khai hồ sơ: số phòng "A501", "501", "A-05.12"; mã căn "B1", "2PN-A", "C2A". Rộng hơn nên luôn đòi có diện tích ngay dưới số phòng
FREE_ROOM_RE = re.compile(r"^(?:[A-Z]{1,3}[-.]?)?\d{1,2}[-.]?\d{2}[A-Z]?$")
FREE_CODE_RE = re.compile(r"^(?=.*[A-Z])[A-Z0-9](?:[A-Z0-9'.+\-]{0,7})$")
NOT_CODE = {"WC", "W.C", "TOILET", "BEP", "PN", "PK", "PA", "BC", "KT", "HL", "SANH", "LOGIA", "BAN", "KHO", "LV", "BED", "BATH", "LIVING", "KIT", "KITCHEN", "BALCONY", "NTS", "FFL", "M2"}      # tên khoang trong căn
FREE_AREA_RE = re.compile(r"^\d{2,3}(?:[.,]\d{1,2})? ?(?:m²|m2)$", re.I)


def _free_tags(body: list, info: dict) -> list[dict]:
    """Thẻ phòng của dự án không khai hồ sơ. Mỗi diện tích thuộc MỘT số phòng gần nó nhất, và ô mã căn đứng ở cùng một vị trí so với số phòng
    (bên phải hoặc bên dưới) trên đa số thẻ. Số phòng ghi dày thẳng cột chỉ bị coi là dòng của bảng khi nó trùng một thẻ khác trên tờ, hoặc khác tầng với các thẻ còn lại.
    info["floors"] = các tầng tờ này phủ (nếu biết); info nhận: table = số dòng bảng đã bỏ, other = ô thứ hai cũng giống mã căn."""
    txt = lambda i: " ".join(i[0].split())
    mid = lambda i: ((i[1] + i[3]) / 2, (i[2] + i[4]) / 2)
    below = lambda r, a: abs(mid(a)[0] - mid(r)[0]) < 40 and 0 < mid(a)[1] - mid(r)[1] < 32
    areas = [i for i in body if FREE_AREA_RE.match(txt(i))]
    rooms = [i for i in body if FREE_ROOM_RE.match(txt(i)) and any(below(i, a) for a in areas)]
    shape = lambda i: re.sub(r"\d", "9", re.sub(r"[A-Z]", "A", re.sub(r"(?<=\d)[A-Z]$", "", txt(i))))      # A505A cùng dạng A505
    level = lambda i: re.sub(r"\D", "", re.sub(r"\d{2}[A-Z]?$", "", txt(i)))                                # tầng ghi trong số phòng: A505 -> 5
    owner = {id(min(near, key=lambda r: mid(a)[1] - mid(r)[1] + abs(mid(a)[0] - mid(r)[0]))) for a in areas if (near := [r for r in rooms if below(r, a)])}
    rooms = [i for i in rooms if id(i) in owner]
    tight = {id(r) for r in rooms for q in rooms if q is not r and abs(q[1] - r[1]) < 3 and abs(q[2] - r[2]) < 50}      # thẳng cột, sát nhau: dòng của một bảng, hoặc căn nhỏ in dày
    loose = [r for r in rooms if id(r) not in tight]
    names, levels = {txt(r) for r in loose}, Counter(map(level, loose or rooms))
    levels = set(map(level, rooms)) & set(info.get("floors", ())) or {k for k, n in levels.items() if loose or n * 2 >= len(rooms)}      # tầng của tờ; tên tờ không giúp được thì lấy tầng chiếm quá nửa
    table = {id(r) for r in rooms if id(r) in tight and (txt(r) in names or levels and level(r) not in levels)}
    info["table"], rooms = len(table), [i for i in rooms if id(i) not in table]
    own, cands = {id(r) for r in rooms}, []
    texts = [(i, t) for i in body if id(i) not in own and FREE_CODE_RE.match(t := txt(i).upper()) and not FREE_AREA_RE.match(t)]
    for ri, r in enumerate(rooms):
        for i, _ in texts:
            dx, dy = mid(i)[0] - mid(r)[0], mid(i)[1] - mid(r)[1]
            if 10 < dx < 90 and abs(dy) < 9 or abs(dx) < 40 and 6 < dy < 45:
                cands += [(ri, "trai", i[1] - r[1], dy, i), (ri, "giua", dx, dy, i)]              # chữ canh trái hoặc canh giữa ô
    fit = lambda c, d: c[1] == d[1] and abs(c[2] - d[2]) <= 4 and abs(c[3] - d[3]) <= 4
    spots = {(c[1], round(c[2] / 2), round(c[3] / 2)): c for c in cands}.values()
    good = lambda c: txt(c[4]).upper() not in NOT_CODE                   # "WC", "PN" không giúp chọn ô mã; đã chọn được ô thì chữ gì trong ô cũng là mã ("PA")
    rank = sorted(((len({c[0] for c in cands if good(c) and fit(c, s)}), abs(s[3]) < 9, s[1] == "trai", -abs(s[2]), s) for s in spots), key=lambda x: x[:4], reverse=True)
    hits = {}
    if rank and rank[0][0] * 2 >= len(rooms):
        best = rank[0][4]
        for c in cands:
            if fit(c, best) and (c[0] not in hits or abs(c[2] - best[2]) < abs(hits[c[0]][2] - best[2])):
                hits[c[0]] = c
        used = {id(c[4]) for c in hits.values()}
        info["other"] = next((txt(s[4]).upper() for n, *_, s in rank if n * 5 >= len(rooms) * 4 and len(rooms) > 1 and not any(id(c[4]) in used for c in cands if fit(c, s))), "")
        info["code"] = txt(hits[min(hits)][4]).upper()
    out, count = [], Counter(map(shape, rooms))
    for ri, r in enumerate(rooms):
        if ri not in hits and count[shape(r)] < max(count.values()):      # con số khác dạng, không có mã: kích thước đứng trên một diện tích
            continue
        hit = hits[ri][4] if ri in hits else None
        raw = txt(hit).upper() if hit else ""
        out.append({"room": txt(r), "code": raw or None, "raw": raw, "x": round(mid(r)[0], 1), "y": round(mid(r)[1], 1), "box": [float(v) for v in hit[1:5]] if hit else None})
    return out


ROOM_PREFIX = ""          # tiền tố số phòng của dự án, một khi đã biết (room_schedule.json › room_prefix); rỗng = tự dò


def tag_codes(items: list, limit_x: float = 1e9, prefix: str | None = None, free: bool | None = None, info: dict | None = None) -> list[dict]:
    """Đọc mã căn theo CẤU TRÚC THẺ: thẻ phòng = ô số phòng + ô mã căn nằm ngay bên phải, diện tích ở dưới.

    Ca thật 22/12/2026: đếm bằng mẫu chữ phải loại các mã đứng một mình (D, PS, SD…) vì chúng trùng ký hiệu khác,
    nên phòng mang mã D / PS / RCS bị báo oan là "không có nhãn" (thiếu 6 căn ở bốn nhóm tầng). Neo vào ô số phòng thì
    không cần loại gì: chữ nào nằm đúng ô mã của thẻ thì là mã căn.
    Trả [{room, code, raw, x, y, box}] cho mọi thẻ phòng; code = None khi thẻ không có ô mã (tờ của bộ môn chỉ in số phòng).
    """
    def txt(i):
        return " ".join(i[0].split())
    body = [i for i in items if (i[1] + i[3]) / 2 < limit_x]
    free = zones_of_project()[1] if free is None else free
    if free:
        return _free_tags(body, {} if info is None else info)
    areas = [i for i in body if AREA_RE.match(txt(i))]
    prefix = prefix if prefix is not None else ROOM_PREFIX
    rooms = []
    for i in body:
        if not ROOM_TAG_RE.match(txt(i)):
            continue
        cx, cy = (i[1] + i[3]) / 2, (i[2] + i[4]) / 2
        if prefix:                                           # đã biết tiền tố: nhận mọi thẻ mang tiền tố đó
            if re.match(r"[A-Z]+", txt(i)).group(0) == prefix:
                rooms.append((i, cx, cy))
        elif any(abs((a[1] + a[3]) / 2 - cx) < 40 and 0 < (a[2] + a[4]) / 2 - cy < 32 for a in areas):
            rooms.append((i, cx, cy))                        # đang dò: chỉ nhận số phòng có diện tích ngay dưới
    if not rooms:
        return []
    cands = []
    is_code = lambda t: CODE_SHAPE.match(t) and not ROOM_TAG_RE.match(t)
    for ri, (rm, cx, cy) in enumerate(rooms):
        for i in body:
            dx, dy = (i[1] + i[3]) / 2 - cx, (i[2] + i[4]) / 2 - cy
            if i is not rm and 10 < dx < 90 and abs(dy) < 9 and is_code(txt(i).upper()):
                cands.append((ri, dx, i))
    # ô mã cách ô số phòng một khoảng GIỐNG NHAU trên cả tờ (đổi theo tỉ lệ in của tờ): lấy khoảng phổ biến nhất
    step = Counter(round(dx / 4) for _, dx, _ in cands).most_common(1)[0][0] * 4 if cands else None
    out = []
    for ri, (rm, cx, cy) in enumerate(rooms):
        hit = min((c for c in cands if c[0] == ri and abs(c[1] - step) <= 6), key=lambda c: abs(c[1] - step), default=None) if step is not None else None
        raw = txt(hit[2]).upper() if hit else ""
        code = (norm_code(raw) or re.sub(r"\s|-(?=\d)", "", raw.replace("`", "'"))) if raw else None
        out.append({"room": txt(rm), "code": code, "raw": raw, "x": round(cx, 1), "y": round(cy, 1),
                    "box": [float(v) for v in hit[2][1:5]] if hit else None})
    return out


def norm_code(raw: str) -> str | None:
    s = raw.strip().upper().replace("`", "'")
    s = re.sub(r"\(.*?\)", "", s).strip()
    m = CODE_RE.match(s)
    if not m:
        return None
    if m.group(5):
        return "DDA"
    fam, num, prime, suffix = m.group(1), m.group(2), m.group(3), m.group(4)
    return f"{fam}{int(num) if num else ''}{prime}{'-C' if suffix else ''}"


def floors_of(levels: str) -> list[str]:
    """'26-30' -> 26..30 · '37,38' -> 37, 38 · '34-36; 36-34' -> 34..36 · '22M' -> 22M."""
    out: list[str] = []
    for part in re.split(r"[;,&]", levels.upper()):
        part = part.strip()
        m = re.fullmatch(r"(\d{1,2})\s*-\s*(\d{1,2})", part)
        if m:
            a, b = sorted((int(m.group(1)), int(m.group(2))))
            out += [str(i) for i in range(a, b + 1)]
        elif re.fullmatch(r"\d{1,2}[A-Z]?", part):
            out.append(part)
    return list(dict.fromkeys(out))


def _items(row: dict) -> list:
    data = json.loads((cache_dir() / f"{row['sha256'][:24]}.json").read_text(encoding="utf-8"))
    return [i for i in data["pages"][0]["items"] if i[5] != "x"]


def zones_of_project() -> tuple[set[str], bool]:
    """(khu có phòng, chỉ tin thẻ phòng). Hồ sơ không khai khu thì xét mọi mặt bằng, nhưng chỉ nhận mã căn đọc được theo THẺ PHÒNG:
    mẫu chữ K1, D2… của dự án này có thể là ký hiệu khác ở dự án kia."""
    z = set(tokens()["room_type"]["zones"])
    return (z, False) if z else ({""}, True)


TOWER_RE = re.compile(r"\b(?:KHOI|THAP|TOA|BLOCK|TOWER|BLK)(?: NHA)?[ ._-]*((?:[A-Z]\d?|\d{1,2})\b(?: ?[&+,/] ?(?:[A-Z]\d?|\d{1,2})\b)*)")


def tower_of(r: dict) -> frozenset:
    """Các khối nhà ghi trong tên bản vẽ hoặc tên tệp ("THÁP A", "BLOCK A & B"); không ghi thì rỗng."""
    m = next((m for s in (r["tb"].get("title"), Path(r.get("file") or "").stem) if s and (m := TOWER_RE.search(plain(s).upper()))), None)
    return frozenset(re.findall(r"[A-Z]\d?\b|\d{1,2}\b", m.group(1))) if m else frozenset()


def other_tower(a: frozenset, b: frozenset) -> bool:
    """Hai tờ ghi hai khối khác nhau. "KHỐI A" và "TÒA 1" là hai cách gọi, không so được."""
    return bool(a and b) and not a & b and min(a)[0].isdigit() == min(b)[0].isdigit()


def release_schedule(rows: list[dict], zones: set[str], tags_only: bool = False) -> dict:
    names: dict[str, dict] = {}
    typical = []
    plans = []
    notes, both, why = [], defaultdict(list), defaultdict(set)     # why: tầng -> lý do có tờ mà không đếm được
    for r in rows:
        if r.get("error") or r.get("plot_error"):
            continue
        if r["kind"] == "dien_hinh":
            found = []
            for it in _items(r):
                t = re.sub(r"\s+", " ", it[0]).strip().upper()
                m = NAME_RE.match(t)
                if m:
                    code = norm_code(m.group(3))
                    variant = re.search(r"\((.*?)\)", t)
                    key = code or m.group(3).strip()
                    names.setdefault(key, {"name": t, "sheet": r["key"], "variant": variant.group(1).strip() if variant else ""})
                    found.append(t)
                elif t == "RITZ CARLTON SUITE":
                    names.setdefault("RCS", {"name": t, "sheet": r["key"], "variant": ""})     # thẻ trên mặt bằng ghi RCS
                    found.append(t)
            typical.append({"key": r["key"], "file": r["file"], "group": r["group"], "title": r["tb"]["title"], "n_types": len(found)})
        if r["kind"] != "mat_bang" or r["sid"]["zone"] not in zones or not r["levels"]:
            continue
        items, seen_on = _items(r), {"floors": floors_of(r["levels"])}
        plans.append((r, items, tag_codes(items, r["tb"].get("strip_x0") or 1e9, "", free=tags_only, info=seen_on)))
        if seen_on.get("table"):
            notes.append(f"tờ {r['key']}: bỏ {seen_on['table']} số phòng xếp thành bảng, không phải thẻ phòng")
        if seen_on.get("other"):
            both[seen_on["code"], seen_on["other"]].append(r["key"])

    per_floor: dict[str, list[tuple[str, Counter]]] = defaultdict(list)
    rooms_floor: dict[str, list[int]] = defaultdict(list)
    multi_plan, uncoded = [], []
    # lượt 1 (ở trên) dò thẻ có diện tích bên dưới để biết tiền tố số phòng của dự án; lượt 2 đọc lại mọi tờ theo tiền tố đó
    prefix = Counter(re.match(r"[A-Z]*", t["room"]).group(0) for _, _, tags in plans for t in tags)
    use_tags = sum(1 for _, _, tags in plans if tags) >= (1 if tags_only else 3)    # dự án có thẻ phòng thì CHỈ tin thẻ
    main = prefix.most_common(1)[0][0] if prefix and not tags_only else ""
    covered = sorted({f for r, _, _ in plans for f in floors_of(r["levels"])}, key=floor_key)
    if use_tags and not tags_only:
        plans = [(r, items, tag_codes(items, r["tb"].get("strip_x0") or 1e9, main)) for r, items, _ in plans]
    elif tags_only and not use_tags:
        plans = []
    towers = set()
    if tags_only:                                             # hai tờ cùng tầng mà không chung số phòng nào = hai khối nhà: không cộng, không bầu lẫn nhau
        seen: dict[str, list[set]] = defaultdict(list)
        for r, _, tags in plans:
            ids = {t["room"] for t in tags if t["code"]}
            for f in floors_of(r["levels"]) if ids else []:
                seen[f].append(ids)
        towers = {f for f, sets in seen.items() if any(not (a & b) for i, a in enumerate(sets) for b in sets[i + 1:])}
        named, same = defaultdict(set), defaultdict(list)
        for r, _, tags in plans:
            for f in floors_of(r["levels"]) if any(t["code"] for t in tags) else []:
                named[f].add(tower_of(r)); same[f, r["group"]].append(r["key"])
        towers |= {f for f, ks in named.items() if any(other_tower(a, b) for a in ks for b in ks)}
        if twice := sorted({f for (f, _), ks in same.items() if len(ks) > 1} - towers, key=floor_key):
            notes.append(f"tầng {', '.join(twice)}: có nhiều tờ cùng bộ môn mang cùng số phòng. Đang hiểu là cùng một khối nhà nên mỗi phòng tính một lần; nếu là hai khối thì số căn đang thiếu")
    for r, items, tags in plans:
        floors = [f for f in floors_of(r["levels"]) if f not in towers]
        if not use_tags:                                      # không có thẻ phòng: nhận mã theo mẫu chữ như trước
            strip = r["tb"].get("strip_x0") or 1e9
            c: Counter = Counter()
            for it in items:
                raw = it[0].strip().upper()
                if (it[1] + it[3]) / 2 >= strip or raw in BARE_EXCLUDED:
                    continue
                code = norm_code(raw)
                if code and code not in BARE_EXCLUDED:
                    c[code] += 1
            for f in floors:
                per_floor[f].append((r["key"], c))
            continue
        for f in floors:
            per_floor.setdefault(f, [])
        tags = [t for t in tags if t["room"].startswith(main)]   # thẻ tiền tố khác (H10…) không phải thẻ phòng
        if not tags:
            if len(floors) == 1:                              # tờ riêng của một tầng mà không có thẻ phòng nào = một phiếu "0 căn"
                rooms_floor[floors[0]].append(0)
            continue
        if len({t["room"] for t in tags}) < len(tags):        # một tờ vẽ hai mặt bằng: không biết thẻ nào của tầng nào
            multi_plan.append(r["key"])
            for f in floors:
                why[f].add("một tờ có số phòng lặp lại")
            continue
        for f in floors:
            rooms_floor[f].append(len(tags))
        coded = [t for t in tags if t["code"]]
        if len(coded) * 2 < len(tags):                        # tờ chỉ in số phòng, không in mã căn
            uncoded.append(r["key"])
            for f in floors:
                why[f].add("đọc được số phòng nhưng không thấy mã căn cạnh số phòng")
            continue
        for f in floors:
            per_floor[f].append((r["key"], Counter(t["code"] for t in coded)))

    table: dict[str, dict[str, dict]] = {}
    n_rooms = {f: Counter(v).most_common(1)[0][0] for f, v in rooms_floor.items() if v}
    for f, sheets in per_floor.items():
        if not sheets or n_rooms.get(f) == 0:                # đa số tờ của tầng không có thẻ phòng: tầng không có căn
            table[f] = {}
            continue
        # ưu tiên tờ có ĐỦ mã cho mọi phòng của tầng (số mã = số thẻ phòng mà đa số tờ thống nhất)
        full = [x for x in sheets if sum(x[1].values()) == n_rooms.get(f)]
        sheets = full or sheets
        row = {}
        for code in set().union(*(set(c) for _, c in sheets)):
            votes = Counter(c.get(code, 0) for _, c in sheets)
            mode, n_agree = votes.most_common(1)[0]
            if mode == 0:
                continue                         # đa số tờ của tầng này không có nhãn đó
            row[code] = {"n": mode, "agree": n_agree, "sheets": len(sheets)}
        table[f] = row
    if tags_only:
        for f, row in table.items():
            if row and (n := sum(v["n"] for v in row.values())) < n_rooms.get(f, 0):
                notes.append(f"tầng {f}: có {n_rooms[f]} thẻ phòng, chỉ đọc được mã của {n}")
    lost = {f: "có hai khối nhà trở lên, chưa tách được" for f in towers} | {f: " và ".join(sorted(v)) for f, v in why.items() if not table.get(f) and f not in towers}
    for reason in sorted(set(lost.values())):
        notes.insert(0, f"CHƯA ĐẾM tầng {', '.join(sorted((f for f in lost if lost[f] == reason), key=floor_key))}: {reason}")
    for (a, b), keys in both.items():
        notes.append(f"cạnh số phòng có hai ô giống mã căn ({a} và {b}), đang lấy {a}: {len(keys)} tờ, ví dụ {keys[0]}")
    return {"names": names, "lost_floors": sorted(lost, key=floor_key), "notes": notes, "plan_floors": covered, "typical": typical, "by_floor": table, "method": "the_phong" if use_tags else "mau_chu",
            "room_prefix": main if use_tags else "", "rooms_by_floor": n_rooms,
            "multi_plan_sheets": multi_plan, "uncoded_sheets": uncoded, "two_tower_floors": sorted(towers),
            "n_plan_sheets": {f: len(v) for f, v in per_floor.items()}}


def floor_key(f: str):
    m = re.match(r"(\d+)(.*)", f)
    return (int(m.group(1)), m.group(2)) if m else (999, f)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--job", required=True)
    a = ap.parse_args()
    job = OUT_DIR / a.job
    zones, tags_only = zones_of_project()
    old = release_schedule(inventory.load(job / "inventory_old.json"), zones, tags_only)
    new = release_schedule(inventory.load(job / "inventory_new.json"), zones, tags_only)
    if tags_only:                                             # tầng chỉ đếm được ở một bộ thì không so: ghi 0 cho bộ kia là báo oan "bị bỏ"
        total = lambda d, f: sum(v["n"] for v in d["by_floor"].get(f, {}).values())
        for a, b in ((old, new), (new, old)):
            if blind := [f for f in b["plan_floors"] if total(a, f) and not total(b, f) and f not in b["lost_floors"]]:
                b["lost_floors"] += blind
                b["notes"].insert(0, f"CHƯA ĐẾM tầng {', '.join(blind)}: có tờ mặt bằng nhưng không đọc được thẻ phòng nào, trong khi bộ kia đọc được")
        for f in set(old["lost_floors"]) | set(new["lost_floors"]):
            old["by_floor"].pop(f, None)
            new["by_floor"].pop(f, None)
    names = {**new["names"], **old["names"]}
    floors = sorted(set(old["by_floor"]) | set(new["by_floor"]), key=floor_key)
    codes = sorted({c for d in (old, new) for row in d["by_floor"].values() for c in row} | {k for k in names if norm_code(k) or k == "RCS"})
    types = []
    for code in codes:
        o = {f: old["by_floor"].get(f, {}).get(code, {}).get("n", 0) for f in floors}
        n = {f: new["by_floor"].get(f, {}).get(code, {}).get("n", 0) for f in floors}
        info = names.get(code, {})
        note = []
        if not info:
            note.append("không có tên trong tờ điển hình")
        if code in REVIEW_CODES:
            note.append("nhãn xuất hiện ở gần như mọi tờ — cần rà có phải loại căn không")
        if sum(o.values()) == 0 and sum(n.values()) == 0:
            note.append("có tên ở tờ điển hình nhưng không thấy nhãn trên mặt bằng")
        types.append({"code": code, "name": info.get("name", ""), "name_sheet": info.get("sheet", ""),
                      "variant": info.get("variant", ""), "old_total": sum(o.values()), "new_total": sum(n.values()),
                      "old_floors": [f for f in floors if o[f]], "new_floors": [f for f in floors if n[f]],
                      "old_by_floor": {f: v for f, v in o.items() if v}, "new_by_floor": {f: v for f, v in n.items() if v},
                      "note": "; ".join(note)})
    extra_names = [{"code": "", "name": v["name"], "name_sheet": v["sheet"]} for k, v in names.items() if not norm_code(k) and k != "RCS"]
    towers = sorted(set(old["two_tower_floors"]) | set(new["two_tower_floors"]), key=floor_key)
    warnings = [f"{'Hai bộ' if n in old['notes'] and n in new['notes'] else 'Bộ cũ' if n in old['notes'] else 'Bộ mới'}: {n}" for n in dict.fromkeys(old["notes"] + new["notes"])]
    out = {"types": types, "warnings": warnings, "floors": floors, "two_tower_floors": towers, "names_without_code": extra_names,
           "typical_sheets": {"old": old["typical"], "new": new["typical"]},
           "n_named_types": {"old": len(old["names"]), "new": len(new["names"])},
           "n_plan_sheets": {"old": old["n_plan_sheets"], "new": new["n_plan_sheets"]},
           "method": {"old": old["method"], "new": new["method"]},
           "rooms_by_floor": {"old": old["rooms_by_floor"], "new": new["rooms_by_floor"]},
           "room_prefix": new["room_prefix"] or old["room_prefix"],
           "multi_plan_sheets": {"old": old["multi_plan_sheets"], "new": new["multi_plan_sheets"]},
           "uncoded_sheets": {"old": len(old["uncoded_sheets"]), "new": len(new["uncoded_sheets"])},
           "floor_totals": {f: {"old": sum(v["n"] for v in old["by_floor"].get(f, {}).values()),
                                "new": sum(v["n"] for v in new["by_floor"].get(f, {}).values())} for f in floors},
           "weak_votes": [{"release": tag, "floor": f, "code": c, **v} for tag, d in (("old", old), ("new", new))
                          for f, row in d["by_floor"].items() for c, v in row.items() if v["agree"] * 2 <= v["sheets"]]}
    (job / "room_schedule.json").write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    print(f"tờ điển hình: cũ {len(old['typical'])} · mới {len(new['typical'])} | tên loại căn: cũ {len(old['names'])} · mới {len(new['names'])}")
    print(f"tổng số căn (mọi mã): cũ {sum(t['old_total'] for t in types)} · mới {sum(t['new_total'] for t in types)} | số mã: {len(types)} | phiếu yếu: {len(out['weak_votes'])}")
    for t in types:
        print(f"  {t['code']:7s} {t['name'][:30]:30s} cũ {t['old_total']:3d}  mới {t['new_total']:3d}  {t['note']}")
    for w in warnings:
        print("CẢNH BÁO:", w)
    print("tổng theo tầng (cũ/mới):", " ".join(f"{f}:{v['old']}/{v['new']}" for f, v in out["floor_totals"].items()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
