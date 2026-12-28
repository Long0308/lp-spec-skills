# -*- coding: utf-8 -*-
"""Dự án BẤT KỲ — chọn hồ sơ dự án, tự suy quy tắc số bản vẽ, xếp bộ môn. Không dùng mô hình: chỉ đếm và luật.

Hai việc, mỗi việc một câu hỏi:
  1. choose()   hồ sơ này thuộc dự án nào?  Đếm tên tệp (và chữ trên vài tờ) khớp mẫu `detect` của profiles/du-an/*.json.
                Đa số khớp -> dùng hồ sơ đó. Không khớp -> hồ sơ `chung`.
  2. assign()   phần nào của tên tệp là SỐ BẢN VẼ, phần nào là lần phát hành?  Thử lần lượt vài cách cắt, đếm cách nào ghép
                được nhiều tờ cũ | mới nhất mà ít trùng số nhất. Cách được chọn cùng điểm của mọi cách ghi vào du-an.json
                để người đọc kiểm lại hoặc ghim cứng ("rule").
"""
from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from collections import Counter
from pathlib import Path

from . import titleblock
from .config import PROFILE_DIR

PROJECT_FILE = "du-an.json"
_COPY = re.compile(r"\s*(\(\d{1,2}\)|-\s*COPY(?:\s*\(\d+\))?)\s*$")
_SURE = re.compile(r"REV")                         # lần phát hành ghi rõ. R1, V2, VER 3, LAN 2, "(1)" là đuôi mơ hồ: có thể là khối nhà R1, mạng LAN 2, chi tiết (1)
_JUNK = re.compile(r"[^A-Z0-9.-]+")
_DATE = re.compile(r"[ _.-]+(?:20[12]\d[-_.]?[01]\d[-_.]?[0-3]\d|[0-3]\d[-_.][01]\d[-_.]20[12]\d|[0-3]\d[01]\d20[12]\d)$|[ _][0-3]\d[-_.][01]\d[-_.]2\d$")      # năm hai số chỉ nhận khi đứng riêng sau dấu cách: E-01-02-03 là số bản vẽ, không phải ngày
_REV = re.compile(r"[ _.-]*(?:\(|\[)?(?<![A-Z])(?:(?:REVISION|REV|VER|LAN)[ ._-]*(\d{1,2}|[A-Z])|[RV](\d{1,2}))(?:\)|\])?$")      # M-V-01, P-R-02 là số bản vẽ; chỉ R1, V2 viết liền mới có thể là lần phát hành
_TAIL = re.compile(r"[-_.](\d{1,2}|[A-Z]\d?|2[4-9][01]\d[0-3]\d)$")
_CODE = re.compile(r"^([A-Z0-9]+(?:[-_.][A-Z0-9]+)*)")
_WS = re.compile(r"\s+")

# bộ môn: (tên nhóm dùng khắp lõi, chữ cái, mẫu tìm trong tên thư mục / tên bản vẽ đã bỏ dấu, mã đầu số bản vẽ). Luật đầu trúng thì dừng.
DISCIPLINES = (
    ("ELV", "V", r"\bELV\b|EXTRA LOW|DIEN NHE|CCTV|CAMERA|STRUCTURED CABL|PUBLIC ADDRESS|ACCESS CONTROL", {"ELV", "EV", "ICT", "BMS"}),
    ("Chữa cháy", "R", r"FIRE|PCCC|CHUA CHAY|BAO CHAY|SPRINKLER|\bFP\b|\bFF\b|\bFA\b", {"F", "FP", "FF", "FA", "FS", "PCCC", "CC", "BC"}),
    ("HVAC", "M", r"HVAC|ACMV|\bAC\b|DIEU HOA|DIEU HOA KHONG KHI|DHKK|THONG GIO|VENTILATION|AIR[ -]?CON|MECHANICAL|HUT KHOI|SMOKE EXHAUST|DUCTWORK", {"M", "AC", "ACMV", "HVAC", "MV", "DH", "DHKK", "VAC"}),
    ("Cấp thoát nước", "P", r"PLUMBING|CAP THOAT|THOAT NUOC|CAP NUOC|\bCTN\b|DRAINAGE|SANITARY|WATER SUPPLY|SEWER", {"P", "PL", "WS", "WD", "CTN", "CN", "TN", "PD", "SAN"}),
    ("Điện", "E", r"ELECTRIC|\bDIEN\b|LIGHTING|CHIEU SANG|POWER LAYOUT|SOCKET|O CAM|SINGLE LINE|EARTHING|CHONG SET|LIGHTNING", {"E", "EL", "ELE", "ELEC", "DN", "CS", "DB"}),
    ("Kết cấu", "S", r"STRUCT|KET CAU|FORMWORK|REBAR|COT THEP|\bKC\b", {"S", "ST", "STR", "KC"}),
    ("Kiến trúc", "A", r"ARCHITECT|KIEN TRUC|\bKT\b", {"A", "AR", "ARC", "ARCH", "KT"}),
)


def plain(s: str) -> str:
    """Chữ hoa, bỏ dấu tiếng Việt, gộp khoảng trắng."""
    s = unicodedata.normalize("NFD", (s or "").replace("đ", "d").replace("Đ", "D"))
    return _WS.sub(" ", "".join(c for c in s if not unicodedata.combining(c)).upper()).strip()


# ------------------------------------------------------------------ 1. chọn hồ sơ

def profiles() -> dict:
    return {f.stem: json.loads(f.read_text(encoding="utf-8")) for f in sorted((PROFILE_DIR / "du-an").glob("*.json"))}


def _sample_text(paths: list, n: int = 4) -> str:
    import pymupdf
    out = []
    for p in paths[:: max(1, len(paths) // n)][:n]:
        try:
            with pymupdf.open(p) as d:
                out += [d[i].get_text() for i in range(min(2, d.page_count))]
        except Exception:                       # tệp hỏng sẽ được báo ở bước kiểm kê
            continue
    return "\n".join(out).upper()


def choose(files: list, wanted: str = "") -> dict:
    """Hồ sơ dự án cho danh sách tệp. wanted = tên hồ sơ hoặc đường dẫn .json do người dùng chỉ định."""
    known = profiles()
    if wanted:
        p = Path(wanted)
        if wanted in known:
            return {**known[wanted], "chosen_by": "người dùng chỉ định"}
        if p.suffix == ".json" and p.is_file():
            return {**json.loads(p.read_text(encoding="utf-8")), "chosen_by": f"người dùng chỉ định: {p.name}"}
        raise ValueError(f"không có hồ sơ dự án '{wanted}' — có sẵn: {', '.join(known)}")
    stems = [Path(f).stem.upper() for f in files]
    text = None
    for name, prof in known.items():
        rx = prof.get("detect")
        if not rx or not stems:
            continue
        hit = sum(1 for s in stems if re.match(rx, s))
        if hit * 2 >= len(stems):
            return {**prof, "chosen_by": f"{hit}/{len(stems)} tên tệp khớp mẫu của hồ sơ {name}"}
        if text is None:
            text = _sample_text([f for f in files if str(f).lower().endswith(".pdf")])
        if len(re.findall(rx, text)) >= 2:
            return {**prof, "chosen_by": f"số bản vẽ in trên tờ khớp mẫu của hồ sơ {name}"}
    return {**known.get("chung", {"name": "chung"}), "chosen_by": "không khớp hồ sơ nào có sẵn"}


# ------------------------------------------------------------------ 2. số bản vẽ

def _date_of(s: str) -> tuple:
    d = re.sub(r"\D+", " ", s).split()
    if len(d) == 1:
        d = [d[0][:4], d[0][4:6], d[0][6:]] if d[0].startswith("20") else [d[0][:2], d[0][2:4], d[0][4:]]
    elif len(d) == 2:
        return 0, 0, 0
    y, m, x = d if len(d[0]) == 4 else d[::-1]
    return int(y) % 100, int(m), int(x)


def split_name(stem: str) -> dict:
    """Tên tệp -> name (đã bỏ lần phát hành, ngày, số bản sao), rev, rev_sure (ghi rõ REV / LAN), tail (phần đuôi mơ hồ đã cắt), day."""
    s, out = plain(stem), {"rev": "", "rev_sure": False, "tail": "", "day": (0, 0, 0)}
    for _ in range(4):
        t, m = s, _COPY.search(s)
        if m:
            t, out["tail"] = t[:m.start()], m.group(1) + out["tail"]
        m = _DATE.search(t)
        if m:
            t, out["day"] = t[:m.start()], _date_of(m.group(0))
        m = _REV.search(t)
        if m and m.start() > 0:
            sure = bool(_SURE.search(m.group(0)))
            if not out["rev"]:
                out["rev"], out["rev_sure"] = m.group(1) or m.group(2), sure
            if not sure:
                out["tail"] = m.group(0).strip(" _.-") + out["tail"]
            t = t[:m.start()]
        if t == s:
            break
        s = t
    return {**out, "name": s.strip(" -_.")}


def split_rev(stem: str) -> tuple:
    """(tên đã bỏ lần phát hành và ngày ghi RÕ, lần phát hành)."""
    d = split_name(stem)
    return d["name"], d["rev"]


def _code(s: str) -> str:
    m = _CODE.match(s)
    c = m.group(1) if m else ""
    return c if any(ch.isdigit() for ch in c) else ""


def _full(name: str, _tb: str) -> str:
    return name


def _only_code(name: str, _tb: str) -> str:
    return _code(name) or name


def _code_no_tail(name: str, _tb: str) -> str:
    c = _code(name)
    cut = _TAIL.sub("", c)
    return cut if cut != c and any(ch.isdigit() for ch in cut) else (c or name)


def _titleblock(name: str, tb: str) -> str:
    return tb or name


def _titleblock_no_tail(name: str, tb: str) -> str:
    return _code_no_tail(tb, "") if tb else name


# thứ tự = độ ưu tiên khi bằng điểm: cách giữ nhiều thông tin nhất đứng trước
RULES = {"ten_tep": _full, "ma_dau_ten": _only_code, "ma_bo_duoi": _code_no_tail, "so_o_khung_ten": _titleblock, "so_khung_ten_bo_duoi": _titleblock_no_tail}
RULE_LABEL = {"ten_tep": "cả tên tệp, bỏ lần phát hành và ngày", "ma_dau_ten": "cụm mã đứng đầu tên tệp", "ma_bo_duoi": "cụm mã đứng đầu tên tệp, bỏ đuôi phát hành",
              "so_o_khung_ten": "số bản vẽ đọc ở khung tên", "so_khung_ten_bo_duoi": "số bản vẽ ở khung tên, bỏ đuôi phát hành"}


def clean_key(s: str) -> str:
    """Khoá = tên tệp kết quả: chỉ chữ, số, chấm, gạch nối; tối đa 80 ký tự. Chữ ngoài bảng Latin bị mất hoặc tên bị cắt thì thêm 6 ký tự băm để hai tên khác nhau vẫn khác khoá."""
    k = re.sub(r"-{2,}", "-", _JUNK.sub("-", s)).strip("-. ")
    if len(k) > 80 or any(ord(c) > 127 and c.isalnum() for c in s):
        k = f"{k[:72].strip('-. ')}-{hashlib.sha1(s.encode('utf-8')).hexdigest()[:6].upper()}".strip("-")
    return k or "TO"


def _keys(names: list, rule: str) -> list:
    return [clean_key(RULES[rule](n, tb)) for n, tb in names]


def infer(old: list, new: list) -> dict:
    """old, new = [(tên đã bỏ lần phát hành, số ở khung tên)]. Điểm = số khoá có đúng một tờ mỗi bên − số tờ bị trùng khoá trong cùng một bộ."""
    scores = {}
    for r in RULES:
        a, b = Counter(_keys(old, r)), Counter(_keys(new, r))
        pairs = sum(1 for k in a if a[k] == 1 and b.get(k) == 1)
        dup = sum(v - 1 for c in (a, b) for v in c.values())
        scores[r] = {"pairs": pairs, "duplicates": dup, "score": pairs - dup}
    best = max(RULES, key=lambda r: scores[r]["score"])        # max() giữ cách đứng trước khi bằng điểm
    return {"rule": best, "scores": scores}


def discipline(folder: str, code: str, title: str, item: str = "") -> tuple:
    """(nhóm, chữ cái). Thư mục nói trước, rồi ô HẠNG MỤC của khung tên, rồi mã đầu số bản vẽ, rồi tên bản vẽ."""
    path = plain(folder.replace("\\", " / ").replace("/", " / ").replace("_", " ").replace(".", " "))
    for text in (path, plain(item)):
        for name, letter, rx, _ in DISCIPLINES:
            if re.search(rx, text):
                return name, letter
    toks = [re.match(r"[A-Z]*", t).group(0) for t in re.split(r"[-_. ]+", code)[:4]]
    for t in toks:
        for name, letter, _, codes in DISCIPLINES:
            if t in codes:
                return name, letter
    for name, letter, rx, _ in DISCIPLINES:
        if re.search(rx, plain(title)):
            return name, letter
    return "Khác", ""


_KIND_PLAIN = (("legend_ghi_chu", r"KY HIEU|GHI CHU CHUNG"), ("danh_muc", r"DANH MUC BAN VE"), ("so_do_nguyen_ly", r"SO DO|NGUYEN LY"), ("bang_thiet_bi", r"BANG THONG KE|BANG THIET BI"),
               ("chi_tiet", r"CHI TIET"), ("dien_hinh", r"DIEN HINH"), ("mat_cat", r"MAT CAT"), ("mat_bang", r"MAT BANG|\bMB\b"))


def kind_of(text: str) -> str:
    k = titleblock.classify(text)
    return k if k != "khac" else next((n for n, rx in _KIND_PLAIN if re.search(rx, plain(text))), "khac")


def _titleblock_no(row: dict) -> str:
    tb = plain(row["tb"].get("drawing_no", "")).replace(" ", "")
    return tb if re.search(r"\d", tb) and len(tb) <= 40 else ""


GRID = 5.0                # pt — ô khung tên của mọi tờ nằm đúng một chỗ tính từ góc phải dưới; lệch quá ngần này là ô khác


def grid_numbers(rows: list) -> dict:
    """Khung tên KHÔNG có nhãn "số bản vẽ": số nằm trong ô rời, ví dụ ABC | DP | CD | B8 | 0151.
    Nhận bằng cách đếm trên cả bộ, không đoán: ô ở dải phải hoặc dải đáy, có mặt ở hầu hết các tờ, mỗi tờ một giá trị KHÁC NHAU, có chữ số, không phải ngày.
    Các ô cùng hàng bên trái có giá trị giống nhau ở mọi tờ (mã dự án, khối) ghép thành đầu mã. Trả {id(dòng): số bản vẽ}; không đủ chắc thì rỗng."""
    from . import extract
    todo = [r for r in rows if not r.get("error") and r.get("sha256")]
    if len(todo) < 5:
        return {}
    cells: dict = {}
    for r in todo:
        try:
            page = extract.read_pdf(Path(""), sha=r["sha256"])["pages"][0]      # đã nằm trong kho từ bước kiểm kê
        except Exception:
            continue
        w, h = page["w"], page["h"]
        for it in page["items"]:
            s = it[0].strip()
            if it[5] in "ts" and 0 < len(s) <= 40 and (it[3] > 0.85 * w and it[4] > 0.5 * h or it[4] > 0.92 * h):
                cells.setdefault((round((w - it[1]) / GRID), round((h - (it[2] + it[4]) / 2) / GRID)), {})[id(r)] = (s, it[4] - it[2], w - it[1])

    def near(col: int, row: int) -> dict:                        # giá trị rơi hai bên vạch làm tròn vẫn là một ô
        out: dict = {}
        for dx in (0, -1, 1):
            for dy in (0, -1, 1):
                for k, v in cells.get((col + dx, row + dy), {}).items():
                    out.setdefault(k, v)
        return out

    best = None
    for col, row in cells:
        got = near(col, row)
        vals = [v[0].upper() for v in got.values()]
        if len(got) < 0.9 * len(todo) or not all(re.search(r"\d", v) and _GRID_NO.fullmatch(v) and not titleblock.DATE_RE.search(v) for v in vals):
            continue
        if len(set(vals)) < 0.97 * len(vals):
            continue
        rank = (len(set(vals)), sum(v[1] for v in got.values()) / len(got), -col)      # nhiều tờ nhất, chữ to nhất, sát mép phải nhất
        if best is None or rank > best[0]:
            best = (rank, col, row, got)
    if best is None:
        return {}
    _, col, row, got = best
    head, seen = [], set()
    for c in sorted((c for c, y in cells if abs(y - row) <= 1 and c > col), reverse=True):
        v = near(c, row)
        common, n = Counter(x[0].upper() for x in v.values()).most_common(1)[0]
        x_right = sorted(x[2] for x in v.values())[len(v) // 2]
        if n >= 0.9 * len(todo) and re.fullmatch(r"[A-Z0-9.]{1,12}", common) and not any(abs(x_right - s) <= 2 * GRID for s in seen):
            head.append(common)
            seen.add(x_right)
    return {k: "-".join([*head, v[0].upper()]) for k, v in got.items()}


_GRID_NO = re.compile(r"[A-Z0-9][A-Z0-9._/-]{1,24}")


def fill_numbers(rows: list) -> int:
    """Điền số bản vẽ từ ô khung tên cho các tờ mà nhãn không cho ra số nào phân biệt được. Trả số tờ đã điền."""
    same = Counter(_titleblock_no(r) for r in rows)
    lack = [r for r in rows if not _titleblock_no(r) or same[_titleblock_no(r)] >= 3]
    if len(lack) < 0.5 * len(rows):
        return 0
    found = grid_numbers(rows)
    for r in rows:
        if id(r) in found:
            r["tb"]["drawing_no"], r["tb"]["drawing_no_from"] = found[id(r)], "ô khung tên"
            r["tb"]["missing"] = [k for k in r["tb"].get("missing", []) if k != "drawing_no"]
    return len(found)


def _names(rows: list) -> list:
    """Mỗi dòng: split_name + tb (số ở khung tên) + weak. Trang tách từ PDF nhiều trang lấy số ở khung tên làm tên; không có số, hoặc cả tệp in cùng một số
    (số dự án chứ không phải số tờ) thì khoá chỉ là số trang (weak): match.in_order ghép theo thứ tự và chữ, không theo số trang."""
    same = Counter((r.get("src_rel"), _titleblock_no(r)) for r in rows if r.get("page_no"))
    out = []
    for r in rows:
        d, tb = split_name(r["stem"]), _titleblock_no(r)
        weak = False
        if r.get("page_no"):
            if tb and same[(r.get("src_rel"), tb)] < 3:
                d.update(name=tb, rev="", rev_sure=False, tail="")
            else:
                d["name"], tb, weak = f"{d['name']}-TR{r['page_no']:03d}", "", True
        rev = str(r["tb"].get("rev") or "").upper()
        if rev and not d["rev"]:
            d.update(rev=rev, rev_sure=True)
        out.append({**d, "tb": tb, "weak": weak})
    return out


def assign(old: list, new: list, profile: dict) -> dict:
    """Ghi sid, key, group, kind, levels cho mọi dòng kiểm kê theo hồ sơ `chung`. Trả quy tắc đã chọn. Tờ trùng số giữ nguyên cùng một khoá: match.pair phân xử."""
    sides = {"old": old, "new": new}
    n_grid = {s: fill_numbers(rows) for s, rows in sides.items()}
    names = {s: _names(rows) for s, rows in sides.items()}
    known = {s: [(n["name"], n["tb"]) for n, r in zip(names[s], sides[s]) if not n["weak"] and not r.get("error")] for s in sides}
    pick = infer(known["old"], known["new"])
    fixed = (profile.get("numbering") or {}).get("rule")
    if fixed:
        if fixed not in RULES:
            raise ValueError(f"numbering.rule = '{fixed}' không có — các cách: {', '.join(RULES)}")
        pick["rule"], pick["fixed_by"] = fixed, "hồ sơ dự án"
    keys = {s: [clean_key(n["name"]) if n["weak"] or r.get("error") and pick["rule"].startswith("so_") else k for n, r, k in
                zip(names[s], sides[s], _keys([(n["name"], n["tb"]) for n in names[s]], pick["rule"]))] for s in sides}
    lone: dict = {}                                                 # "M-101" ở trang PDF gộp và "M-101-MAT-BANG" ở tệp riêng là cùng một tờ khi cụm mã đó chỉ có một tệp riêng mang
    for s, rows in sides.items():
        for r, k in zip(rows, keys[s]):
            if not r.get("page_no"):
                lone.setdefault(k, set()).add(k)
                for m in re.finditer(r"-(?=[A-Z]{2,})", k):
                    lone.setdefault(k[:m.start()], set()).add(k)
    for s, rows in sides.items():
        for r, n, key in zip(rows, names[s], keys[s]):
            if r.get("page_no") and not n["weak"] and len(lone.get(key, ())) == 1:
                key = next(iter(lone[key]))
            name, code = n["name"], _code(n["name"])
            rest = name[len(code):].strip(" -_") if code else name
            title = r["tb"].get("title") or rest
            group, letter = discipline(str(Path(r.get("src_rel") or r["rel"]).parent), code or key, title, r["tb"].get("item", ""))
            r["tb"]["title"] = title
            r["sid"] = {"raw": r["stem"], "prefix": "", "letter": letter, "number": key, "zone": "", "rev": n["rev"], "suffix": rest, "key": key, "ok": True,
                        "rev_sure": n["rev_sure"], "tail": n["tail"], "day": list(n["day"]), "weak": n["weak"], "name": n["name"]}
            r.update(key=key, group=group, kind=kind_of(f"{title} {rest}"), levels=titleblock.levels_of(f"{title} {rest}"), name_mismatch=False)
    cells = sum(n_grid.values())
    label = RULE_LABEL[pick["rule"]] if not cells else f"số bản vẽ ở ô khung tên ({cells}/{len(old) + len(new)} tờ đọc được)"
    return {**pick, "label": label, "n_old": len(old), "n_new": len(new), "n_from_cells": n_grid, "n_weak": sum(n["weak"] for v in names.values() for n in v)}
