# -*- coding: utf-8 -*-
"""Đọc KHUNG TÊN bằng nhãn có sẵn trên tờ — không ghi toạ độ cứng.

Khung tên của bộ hồ sơ này luôn có các nhãn song ngữ. Ta tìm nhãn, lấy dải x của khung tên
từ chính nhãn đó, rồi đọc giá trị nằm GIỮA hai nhãn kế nhau theo trục y.
"""
from __future__ import annotations

import re

from . import sheetname
from .config import tokens

LABELS = {
    "drawing_no": ("DRAWING NO",),
    "drawing_name": ("DRAWING NAME",),
    "item": ("HẠNG MỤC / ITEM", "/ ITEM:"),
    "scale": ("/ SCALE",),
    "issue_date": ("ISSUE DATE",),
    "note": ("GHI CHÚ / NOTE", "/ NOTE:"),
    "key_plan": ("KEY PLAN",),
    "rev_index": ("INDEX",),
    "project_name": ("PROJECT NAME",),
}
DATE_RE = re.compile(r"\b(\d{1,2})[-/.](\d{1,2})[-/.](\d{2,4})\b")
# nhãn tam giác đánh dấu vùng sửa trên bản vẽ: YYMMDD.n  (vd 260413.1 = 13/04/2026, lần 1)
REV_TAG_RE = re.compile(r"^(2[4-9])(0[1-9]|1[0-2])(0[1-9]|[12]\d|3[01])\.(\d{1,2})$")
CLOUD_RE = re.compile(r"khoanh[-_ ]?m[aâ]y|rev(?:ision)?[-_ ]?cloud", re.I)
# ghi chú TREO: chính bản vẽ tự nói phần này chưa chốt
PENDING_RE = re.compile(
    r"CẬP NHẬT SAU|CAP NHAT SAU|UPDATED? LATER|TO BE (?:UPDATED|CONFIRMED|ADVISED)|\bTBC\b|\bTBA\b|"
    r"CHỜ (?:CẬP NHẬT|XÁC NHẬN)|PENDING|WILL BE UPDATED", re.I)

KIND_RULES = (
    ("danh_muc", r"DRAWING LIST|DANH MỤC BẢN VẼ|LIST OF DRAWING"),
    ("legend_ghi_chu", r"LEGEND|LENGEND|KÝ HIỆU|GENERAL NOTE|GHI CHÚ CHUNG|ABBREVIATION|CHỮ VIẾT TẮT|SYMBOL"),
    ("so_do_nguyen_ly", r"SCHEMATIC|SƠ ĐỒ|DIAGRAM|SINGLE LINE|NGUYÊN LÝ|RISER"),
    ("bang_thiet_bi", r"SCHEDULE|BẢNG THỐNG KÊ|EQUIPMENT LIST|LOAD LIST|BẢNG TẢI|BẢNG TÍNH"),
    ("chi_tiet", r"DETAIL|CHI TIẾT"),
    ("dien_hinh", r"TYPICAL|ĐIỂN HÌNH|GUEST ?ROOM|PHÒNG KHÁCH SẠN|ROOM TYPE"),
    ("mat_cat", r"SECTION|MẶT CẮT"),
    ("mat_bang", r"PLAN|LAYOUT|MẶT BẰNG"),
)
KIND_LABEL = {
    "danh_muc": "Danh mục bản vẽ", "legend_ghi_chu": "Ký hiệu / ghi chú chung",
    "so_do_nguyen_ly": "Sơ đồ nguyên lý", "bang_thiet_bi": "Bảng thiết bị / phụ tải",
    "dien_hinh": "Điển hình (phòng / căn)", "mat_cat": "Mặt cắt", "chi_tiet": "Chi tiết",
    "mat_bang": "Mặt bằng", "khac": "Khác / chưa phân loại",
}
LEVEL_RE = re.compile(
    r"(?:LEVEL|TẦNG|TANG|LVL|L)\s*\.?\s*(\d{1,2}[A-Z]?(?:\s*(?:-|~|TO|ĐẾN|&|,)\s*(?:LEVEL|TẦNG|L)?\s*\d{1,2}[A-Z]?)*)"
    r"|(BASEMENT\s*\d|TẦNG HẦM\s*\d|ROOF|MÁI|TECHNICAL ROOF|TẦNG KỸ THUẬT(?:\s*MÁI)?|MEZZANINE|LỬNG)", re.I)


def _find_label(items: list, needles: tuple[str, ...]):
    best = None
    for it in items:
        if it[5] != "t":
            continue
        up = it[0].upper()
        if any(n in up for n in needles) and len(up) < 60:
            if best is None or it[1] > best[1]:          # nhãn khung tên nằm sát mép phải
                best = it
    return best


def classify(title: str) -> str:
    up = title.upper()
    for kind, pat in KIND_RULES:
        if re.search(pat, up):
            return kind
    return "khac"


def levels_of(text: str) -> str:
    found = []
    for m in LEVEL_RE.finditer(text.upper()):
        v = (m.group(1) or m.group(2) or "").strip()
        v = re.sub(r"\s+", " ", v)
        if v and v not in found:
            found.append(v)
    return "; ".join(found)


def blank() -> dict:
    return {"drawing_no": "", "drawing_no_key": "", "title_vi": "", "title_en": "", "title": "", "item": "", "scale": "", "issue_date": "", "revisions": [],
            "notes": [], "rev_tags": [], "has_cloud_marker": False, "missing": []}


def read(page: dict, file_key: str = "") -> dict:
    """Trả dict khung tên. Trường nào không đọc được thì để rỗng và ghi vào `missing`."""
    items = page["items"]
    if tokens().get("titleblock") == "generic":
        return _read_generic(page)
    lab = {k: _find_label(items, v) for k, v in LABELS.items()}
    out = blank()

    anchors = [l for k, l in lab.items() if l is not None and k in
               ("drawing_no", "drawing_name", "item", "issue_date", "note", "key_plan", "project_name")]
    if not anchors:
        out["missing"] = ["khung_ten"]
        return _marks(items, out)
    x0 = min(a[1] for a in anchors) - 12.0
    x0 = max(x0, page["w"] * 0.80)                 # nhãn trùng tên nằm trong vùng vẽ không được kéo dải sang trái
    strip = [it for it in items if it[1] >= x0]
    label_ids = {id(l) for l in lab.values() if l is not None}
    # mọi dòng kết thúc bằng ":" trong dải khung tên đều coi là nhãn chặn (tên dự án, chủ đầu tư…)
    stops = sorted({round(it[2], 1) for it in strip if it[5] == "t" and it[0].rstrip().endswith(":")})

    def between(label, x_from=None, x_to=None):
        if label is None:
            return []
        y_top = label[4] - 1.0
        nxt = [y for y in stops if y > label[2] + 2.0]
        y_bot = (nxt[0] - 0.5) if nxt else page["h"]
        vals = [it for it in strip if id(it) not in label_ids and y_top <= it[2] < y_bot
                and not it[0].rstrip().endswith(":")]
        if x_from is not None:
            vals = [it for it in vals if it[3] >= x_from]
        if x_to is not None:
            vals = [it for it in vals if it[1] < x_to]
        return sorted(vals, key=lambda it: (round(it[2]), it[1]))

    # số hiệu: ưu tiên chuỗi đúng mẫu số bản vẽ ngay dưới nhãn
    # số hiệu có thể bị tách thành nhiều mảnh trên cùng một hàng ("PRJ-" + "E-00236-GEN"):
    # gom theo hàng, ghép theo x rồi mới so mẫu
    cand = [it for it in between(lab["drawing_no"]) if it[5] != "x"]
    rows: list[list] = []
    for it in sorted(cand, key=lambda i: (i[2] + i[4]) / 2):
        mid = (it[2] + it[4]) / 2
        if rows and abs(mid - rows[-1][0]) <= max(6.0, 0.6 * (it[4] - it[2])):
            rows[-1][1].append(it)
        else:
            rows.append([mid, [it]])
    for _, row in rows:
        joined = "".join(i[0].strip() for i in sorted(row, key=lambda i: i[1]))
        keys = sheetname.find_all(joined)
        if keys:
            out["drawing_no"], out["drawing_no_key"] = joined, keys[0]
            break
    if not out["drawing_no"] and rows:
        out["drawing_no"] = "".join(i[0].strip() for i in sorted(rows[0][1], key=lambda i: i[1]))

    # tên bản vẽ: các dòng giữa nhãn DRAWING NAME và nhãn kế — tách Việt/Anh theo dấu
    name_lines = [it[0].strip() for it in between(lab["drawing_name"])]
    vi = [s for s in name_lines if _has_vietnamese(s)]
    en = [s for s in name_lines if not _has_vietnamese(s)]
    out["title_vi"], out["title_en"] = " ".join(vi), " ".join(en)
    out["title"] = " / ".join(s for s in (out["title_vi"], out["title_en"]) if s)
    out["item"] = " ".join(it[0].strip() for it in between(lab["item"]))

    sc = lab["scale"]
    if sc is not None:
        out["scale"] = " ".join(it[0].strip() for it in between(sc, x_from=sc[1] - 6.0))
    dt = lab["issue_date"]
    if dt is not None:
        x_to = (sc[1] - 6.0) if sc is not None and abs(sc[2] - dt[2]) < 6 else None
        out["issue_date"] = " ".join(it[0].strip() for it in between(dt, x_to=x_to))

    # bảng lần nộp: neo theo Ô NGÀY; số thứ tự và mô tả là chữ cùng hàng (±14 pt) bên trái ô ngày
    ri = lab["rev_index"]
    if ri is not None:
        nxt = [y for y in stops if y > ri[4] + 2.0]
        y_bot = nxt[0] if nxt else ri[4] + 300
        cells = [it for it in strip if it[5] == "t" and ri[4] <= it[2] < y_bot and id(it) not in label_ids
                 and it[0].strip().upper() not in ("DATE", "DESCRIPTION", "INDEX")]
        dates = sorted([it for it in cells if DATE_RE.fullmatch(it[0].strip())], key=lambda i: i[2])
        for d in dates:
            mid = (d[2] + d[4]) / 2
            near = [it for it in cells if it is not d and abs((it[2] + it[4]) / 2 - mid) <= 14.0
                    and it[3] <= d[1] + 2]
            idx = [it for it in near if re.fullmatch(r"\d{1,2}|[A-Z]", it[0].strip())]
            desc = [it for it in near if not any(it is j for j in idx)]
            out["revisions"].append({
                "index": idx[0][0].strip() if idx else "", "date": d[0].strip(),
                "desc": " / ".join(i[0].strip() for i in sorted(desc, key=lambda i: (i[2], i[1])))})

    nt = lab["note"]
    if nt is not None:
        kp = lab["key_plan"]
        y_bot = kp[2] if kp is not None and kp[2] > nt[2] else nt[4] + 400
        notes = [it for it in strip if id(it) not in label_ids
                 and ((nt[4] - 1 <= it[2] < y_bot) or (it[5] == "s" and it[2] < y_bot and it[4] > nt[2]))
                 and not it[0].rstrip().endswith(":") and it[5] != "x"]
        if ri is not None:                           # bỏ phần thuộc bảng lần nộp
            notes = [it for it in notes if it[2] > ri[4] + 40 or it[5] == "s"]
        out["notes"] = [it[0].strip() for it in sorted(notes, key=lambda it: (it[2], it[1]))][:30]

    for k in ("drawing_no", "title"):
        if not out[k]:
            out["missing"].append(k)
    out["strip_x0"] = round(x0, 1)
    return _marks(items, out)


# nhãn khung tên hay gặp ở hồ sơ Việt Nam và tiếng Anh; so với chữ đã bỏ dấu, bỏ dấu câu
GENERIC_LABELS = {
    "drawing_no": r"(?:DRAWING|DWG|SHEET) ?(?:NO|NUMBER)|(?:SO|KY HIEU|MA) (?:HIEU )?BAN VE|SO HIEU(?: BAN VE)?",
    "title": r"(?:DRAWING|SHEET|DWG) ?(?:TITLE|NAME)|TEN BAN VE|NOI DUNG BAN VE|TITLE",
    "scale": r"SCALE|T[IY] LE",
    "issue_date": r"(?:ISSUE )?DATE|NGAY(?: PHAT HANH)?",
    "project_name": r"PROJECT(?: NAME)?|(?:TEN )?(?:DU AN|CONG TRINH)",
    "item": r"ITEM|HANG MUC|WORK|DISCIPLINE|BO MON",
    "rev": r"REV(?:ISION)?|LAN(?: PHAT HANH)?",
}
_NO_VALUE = re.compile(r"[A-Z0-9][A-Z0-9 ._/-]{1,38}")


def _fold(s: str) -> str:
    from .numbering import plain
    return re.sub(r"\s+", " ", re.sub(r"[.:,/|()]+", " ", plain(s))).strip()


def _read_generic(page: dict) -> dict:
    """Khung tên của hồ sơ chưa biết: tìm nhãn theo GENERIC_LABELS, giá trị = phần sau dấu ":" cùng dòng, hoặc chữ gần nhất bên phải / bên dưới nhãn.

    Dải khung tên (strip_x0) chỉ khai khi các nhãn xếp thành CỘT ở mép phải. Khung tên nằm ngang dưới đáy, hoặc không thấy nhãn: không khai,
    cả tờ là vùng vẽ — thà báo thừa chữ ở khung tên còn hơn bỏ sót một thay đổi thật ở mép phải bản vẽ. Riêng ô REV và ô ngày của khung tên NẰM DƯỚI ĐÁY
    thì ghi vị trí vào `stamp`: tờ nào phát hành lại cũng đổi hai ô này. Chỉ nhận khi nhãn số và tên bản vẽ cùng nằm trong dải đáy và ĐỨNG CẠNH nó: "LAN: 24", "NGÀY: ..." hay cột REV
    của một bảng trên mặt bằng là nội dung, che đi là giấu mất thay đổi thật."""
    items, w, h = page["items"], page["w"], page["h"]
    out = blank()
    text = [it for it in items if it[5] in "ts" and it[0].strip()]
    found: dict = {}
    for it in text:
        head, _, tail = it[0].partition(":")
        if len(head) > 45:
            continue
        up = _fold(head)
        for k, rx in GENERIC_LABELS.items():
            if re.fullmatch(rf"(?:{rx})(?: (?:{rx}))*", up):                # nhãn song ngữ "SỐ BẢN VẼ / DRAWING NO"
                prev = found.get(k)
                if prev is None or it[1] + it[2] > prev[0][1] + prev[0][2]:     # khung tên ở góc phải dưới
                    found[k] = (it, tail.strip())
                break
    labels, at = {id(v[0]) for v in found.values()}, {}

    def value(k: str, ok=lambda s: True) -> str:
        if k not in found:
            return ""
        lab, tail = found[k]
        if tail and ok(tail):
            at[k] = lab[1:5]
            return tail
        lh, best = max(lab[4] - lab[2], 6.0), []
        for it in text:
            s = it[0].strip()
            if it is lab or id(it) in labels or s.endswith(":") or not ok(s):
                continue
            mid = (it[2] + it[4]) / 2
            if lab[2] - 2 <= mid <= lab[4] + 2 and 0 <= it[1] - lab[3] < 0.2 * w:
                best.append((it[1] - lab[3], s, it[1:5]))                                    # cùng hàng, bên phải
            elif 0 <= it[2] - lab[4] + 0.4 * lh < 6 * lh and it[1] < lab[3] + 0.12 * w and it[3] > lab[1] - 4:
                best.append((2 * (it[2] - lab[4]) + abs(it[1] - lab[1]) * .3, s, it[1:5]))     # ngay dưới
        if best:
            at[k] = min(best)[2]
        return min(best)[1] if best else ""

    out["drawing_no"] = value("drawing_no", lambda s: bool(re.search(r"\d", s)) and bool(_NO_VALUE.fullmatch(_fold(s).upper() or "?")))
    out["title"] = value("title", lambda s: len(s) > 3)
    if "title" in at:                                                         # tên bản vẽ dài xuống dòng: nối các dòng cùng cỡ chữ ngay bên dưới, dừng ở dòng tiếng Anh hoặc nhãn kế
        box = at["title"]
        for it in sorted(text, key=lambda i: i[2]):
            hgt = box[3] - box[1]
            if (0 < it[2] - box[1] < 1.6 * hgt and abs((it[4] - it[2]) - hgt) < 0.15 * hgt and it[1] < box[2] and it[3] > box[0] and not it[0].rstrip().endswith(":")
                    and (_has_vietnamese(it[0]) or it[2] - box[1] < 0.9 * hgt) and _has_vietnamese(out["title"]) and id(it) not in labels):
                out["title"], box = f"{out['title']} {it[0].strip()}", it[1:5]
    out["title_vi"], out["title_en"] = (out["title"], "") if _has_vietnamese(out["title"]) else ("", out["title"])
    out["scale"] = value("scale", lambda s: bool(re.search(r"1\s*[:/]\s*\d", s)))
    out["issue_date"] = value("issue_date", lambda s: bool(DATE_RE.search(s)))
    out["item"] = value("item")
    out["rev"] = value("rev", lambda s: bool(re.fullmatch(r"\d{1,2}|[A-Za-z]\d?", s.strip())))
    for it in text:                                                           # bảng lần phát hành: "Rev04 12/02/2026" cùng một ô, dòng cuối là lần hiện hành
        if it[1] <= 0.6 * w or not it[0].strip().upper().startswith("REV"):
            continue
        row = next((f" {i[0].strip()}" for i in text if i is not it and 0 <= i[1] - it[3] < 0.05 * w and abs(i[2] - it[2]) < 3 and DATE_RE.fullmatch(i[0].strip())), "")
        m = re.fullmatch(r"REV\.? ?0*(\d{1,2})\s+(\d{1,2}[-/.]\d{1,2}[-/.]\d{2,4})", it[0].strip().upper() + row)
        if m:
            desc = [i[0].strip() for i in sorted(text, key=lambda i: i[2]) if i[1] >= it[3] - 2 and it[2] - 3 <= (i[2] + i[4]) / 2 <= it[4] + 6 and i is not it]
            out["revisions"].append({"index": m[1], "date": m[2], "desc": " / ".join(desc)})
    out["revisions"].sort(key=lambda r: int(r["index"]))
    if out["revisions"] and not out["rev"]:
        out["rev"] = out["revisions"][-1]["index"]
    out["missing"] = [k for k in ("drawing_no", "title") if not out[k]] if found else ["khung_ten"]
    xs = [v[0][1] for k, v in found.items()]
    if len(xs) >= 3 and min(xs) >= 0.78 * w and max(v[0][4] for v in found.values()) - min(v[0][2] for v in found.values()) > 0.15 * h:
        out["strip_x0"] = round(min(xs) - 12.0, 1)
    elif all(k in found and found[k][0][2] >= 0.85 * h for k in ("drawing_no", "title")):
        top = min(found[k][0][2] for k in ("drawing_no", "title")) - 30.0
        spans = [(found[k][0][1], found[k][0][3]) for k in ("drawing_no", "title")]
        for x0, x1 in sorted((v[0][1], v[0][3]) for k, v in found.items() if k not in ("rev", "issue_date") and v[0][2] >= top) * 2:
            if min(s[0] for s in spans) - 0.15 * w <= x1 and x0 <= max(s[1] for s in spans) + 0.15 * w:      # ô kế bên cùng khung tên nối dài dải
                spans.append((x0, x1))
        near = lambda b: min(s[0] for s in spans) - 0.15 * w <= b[2] and b[0] <= max(s[1] for s in spans) + 0.15 * w
        sure = {"rev": r"REV|LẦN|PHÁT HÀNH", "issue_date": r""}               # "LAN" không dấu có thể là mạng LAN
        out["stamp"] = [[round(v, 1) for v in at[k]] for k in ("rev", "issue_date") if k in at and found[k][0][2] >= max(top, 0.85 * h) and at[k][1] >= max(top, 0.85 * h)
                        and near(found[k][0][1:5]) and near(at[k])
                        and re.search(sure[k], found[k][0][0].upper())]
    return _marks(items, out)


def _marks(items: list, out: dict) -> dict:
    """Dấu hiệu ghi chú thay đổi nằm trong vùng vẽ: nhãn tam giác YYMMDD.n và lớp khoanh mây."""
    tags = {}
    pending: list[dict] = []
    for it in items:
        s = it[0].strip()
        if REV_TAG_RE.match(s):
            tags[s] = tags.get(s, 0) + 1
        elif CLOUD_RE.search(s):
            out["has_cloud_marker"] = True
        if PENDING_RE.search(s) and len(s) < 160:
            pending.append({"text": s, "box": it[1:5]})
    out["rev_tags"] = [{"tag": k, "count": v} for k, v in sorted(tags.items())]
    out["pending_notes"] = pending[:20]
    return out


_VI_CHARS = set("ăâđêôơưáàảãạắằẳẵặấầẩẫậéèẻẽẹếềểễệíìỉĩịóòỏõọốồổỗộớờởỡợúùủũụứừửữựýỳỷỹỵ")


def _has_vietnamese(s: str) -> bool:
    return any(c in _VI_CHARS for c in s.lower())
