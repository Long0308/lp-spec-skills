# -*- coding: utf-8 -*-
"""KIỂM SOÁT THIẾT KẾ KIẾN TRÚC — bước `kien-truc`. Không dùng mô hình: chỉ luật và phép đo.

Khác `diff.diff_text` ở chỗ so theo VẬT chứ không theo chỗ đứng của chữ:
  1. objects()   chữ trên tờ -> phòng (mã, tên, diện tích, cao độ, cấu tạo, hoàn thiện), dòng bảng diện tích, cửa (mã + chống cháy + cách âm),
                 vách kính / lam / lan can, cao độ, ký hiệu cấu tạo, độ dốc, tham chiếu chi tiết, kích thước, ghi chú.
  2. compare()   phòng và dòng bảng ghép theo MÃ; vật khác ghép cùng loại, gần nhau nhất. Hình dời cả khối trên tờ thì không tính là đổi.
                 Chữ còn nguyên mà đứng xa chỗ cũ quá MOVE thì là "dời": mây ở cả chỗ cũ lẫn chỗ mới.
  3. geometry()  đoạn thẳng vector có ở bản này mà bản kia không có mực tại chỗ đó (đọc nét bằng fastpdf, lõi Rust). Nét cong (mây, cánh cửa), hoa văn chéo, nét đứt lệch pha không tính.
  4. points()    gom thành điểm, đánh số từ trên xuống, trái sang phải: mã điểm <số tờ>-<nn> dùng chung cho PDF, Excel, báo cáo. Chỗ một hai chữ hay nét ngắn mang mã <số tờ>-n<nn>.
  5. draw()      một trang: CŨ | MỚI cạnh nhau, mọi điểm và mọi chỗ nhỏ đều có mây, nhãn ở hai bên và một ô ghi chú cũ | mới bên dưới.
Sinh ra: kien-truc.json · pdf_kien_truc/<khoá>.pdf · kiem-soat-thiet-ke.pdf (gộp, theo thứ tự số bản vẽ). Bảng Excel và trang báo cáo: scripts/xuat_kien_truc.py. Tài liệu: references/kiem-soat-kien-truc.md.
"""
from __future__ import annotations

import json
import math
import re
import time
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor

from . import parallel
from difflib import SequenceMatcher
from pathlib import Path

import pymupdf

from . import extract, fastpdf, markcloud, marker
from .config import tokens, use_job

TOPICS = {1: "Mặt bằng, mặt đứng, mặt cắt", 2: "Cấu tạo sàn, tường, trần", 3: "Chi tiết vệ sinh, thang bộ, thang máy",
          4: "Định vị cửa, ký hiệu cửa, vách kính", 5: "Vị trí và chi tiết chống thấm"}
KIND_VI = {"phong": "Phòng", "bang": "Bảng diện tích", "cua": "Cửa", "vach": "Vách / lam / lan can", "cao_do": "Cao độ", "cau_tao": "Ký hiệu cấu tạo", "hoan_thien": "Hoàn thiện",
           "do_doc": "Độ dốc", "chi_tiet": "Tham chiếu chi tiết", "ghi_chu": "Ghi chú", "truc": "Tên trục", "chu": "Chữ khác", "kich_thuoc": "Kích thước", "net": "Nét vẽ"}
ORDER = list(KIND_VI)
# mẫu mặc định; hồ sơ dự án ghi đè từng khoá ở mục "arch"
RX = {
    "room": r"^\(?([A-Z0-9]{1,6}[.\-][A-Za-z0-9]{2,6}(?:\.\d{1,2})?)\)?\s*(?:S\s*[=:]\s*)?(\d+(?:[.,]\d+)?)\s*m[²2]$",
    "code": r"^[A-Z0-9]{1,6}[.\-][A-Za-z0-9]{2,6}(?:\.\d{1,2})?$",
    "area": r"^(\d+(?:[.,]\d+)?)\s*m[²2]$",
    "door_head": r"^(?:F?D[A-Z]?|FD[A-Z]{1,2}|SD|WD|MD|GD)$",
    "door_tail": r"^-[A-Z]?\d{1,3}[a-zA-Z]?$",
    "door": r"^(?:F?D[A-Z]?|FD[A-Z]{1,2}|SD|WD|MD|GD)-[A-Z]?\d{1,3}[a-zA-Z]?$",
    "door_sub": r"^(?:E[I]?W?[- ]?\d{2,3}|STC[- ]?\d{2}|AP|CR|CR ?\+ ?AP|FRP?[- ]?\d+)$",
    "facade": r"^(?:CW|FW|LV|RL|GW|CL)\.?[A-Z]?-?\d{1,3}[A-Za-z]{0,2}$",
    "level": r"^\+?(?:FFL|SSL|FCL|FFFL|TOS|COS)\b.*$|^(?:\+-|[+±\-])\d{1,3}[.,]\d{3}$",
    "floor": r"^(?:S[a-z]{1,3}\d{0,2}[a-z]?|RKT\d|RT\d|MT\d)$",
    "finish": r"^(?:L\w?\d|G\d{1,2}[a-z]?|P\d\d|TU\d{1,2}|TR\d{1,2}(?: ?\+ ?TR\d{1,2})?|---)$",
    "slope": r"^(?:i ?= ?)?\d{1,2}(?:[.,]\d+)? ?%$|^1/\d{1,2}$",
    "sheet_ref": r"^[A-Z]{1,3}\d{0,2}[- ]\d{3,5}$",
    "dim": r"^\d{2,6}$",
}
NEAR = {"cua": 45.0, "vach": 45.0, "cao_do": 22.0, "cau_tao": 26.0, "hoan_thien": 34.0, "do_doc": 26.0, "chi_tiet": 30.0, "ghi_chu": 70.0, "truc": 24.0, "chu": 20.0, "kich_thuoc": 13.0}      # pt — xa hơn thì là bỏ + thêm
SAME = {"kich_thuoc": 32.0}
SAME_DEF = 95.0
MOVE = 28.0               # pt — chữ còn nguyên mà đứng xa chỗ cũ hơn mức này thì báo "dời"; gần hơn là né chữ, né nét
_HIDE = re.compile(r"[\u200b-\u200f\u202a-\u202e\u2060-\u206f\ufeff]")      # ký tự điều hướng ẩn trước con số kích thước
_AXIS = re.compile(r"^(?:[A-Z]{1,2}\d{0,2}|\d{1,2})(?:\.\d)?'?$")
_VI = re.compile(r"[ăâđêôơưáàảãạắằẳẵặấầẩẫậéèẻẽẹếềểễệíìỉĩịóòỏõọốồổỗộớờởỡợúùủũụứừửữựýỳỷỹỵ]", re.I)
SEG_MIN, SEG_KEEP, GEO_MIN = 6.0, 0.6, 14.0      # pt — đoạn ngắn hơn bỏ · tỷ lệ mẫu không có mực ở bản kia · tổng nét của một vùng
LINES_MAX, POINTS_MAX = 40, 40
HATCH = (2, 5)             # tờ hoàn thiện, chống thấm: chính mảng gạch chéo là nội dung
PT_MM = 25.4 / 72
SCALES = (1, 2, 5, 10, 20, 25, 50, 75, 100, 125, 150, 200, 250, 500)
# việc của điểm chỉ có nét (`what`): tên gọi ngắn để trang, Excel và agent lọc; mây điều chỉnh của thiết kế là thuộc tính kèm (`cloud_tk`), không phải một loại riêng
WHAT_VI = {"tuong": "Nét đôi (dạng tường, vách, rãnh, bệ) thêm hoặc bớt", "net": "Nét thẳng thêm hoặc bớt", "day": "Dãy nét song song cách đều (lan can, bậc, hoa văn)", "gach_cheo": "Mảng gạch chéo", "duong_dong": "Đường dóng của ghi chú", "duong_dai": "Đường thẳng dài chạy suốt hình (đường ranh, đường cắt, khung nhìn)", "dau_cheo": "Dấu chéo ô trống, lỗ mở", "doi_cho": "Hình dời chỗ nguyên dạng", "dai_kich_thuoc": "Dải kích thước vẽ lại", "dau_tk": "Dấu điều chỉnh của thiết kế (tam giác, mây)"}


def arch_cfg(name: str, default):
    """Một khoá trong mục `arch` của profile (profiles/tokens.json; hồ sơ dự án ghi đè)."""
    v = (tokens().get("arch") or {}).get(name)
    return default if v is None else v


def rx(name: str) -> re.Pattern:
    return re.compile((tokens().get("arch") or {}).get(name) or RX[name])


def quiet_small() -> bool:
    """Chỗ nhỏ chỉ là nét vẽ lại, dải kích thước vẽ lại hoặc chữ dời chỗ thì không khoanh mây trên PDF, chỉ ghi ở bảng CHO_NHO.
    Mặc định bật; hồ sơ dự án đặt "arch": {"quiet_small": false} để khoanh hết như trước."""
    return bool((tokens().get("arch") or {}).get("quiet_small", True))


def _c(b) -> tuple:
    return (b[0] + b[2]) / 2, (b[1] + b[3]) / 2


def _join(a, b) -> list:
    return [min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3])]


def _num(s: str) -> float:
    return float(s.replace(",", "."))


def area_vi(v) -> str:
    return "chưa ghi" if v is None else f"{v:.2f}".replace(".", ",") + " m²"


# ------------------------------------------------------------------ 1. vật trên tờ

def axes(items: list, w: float, h: float) -> tuple:
    """(trục đứng, trục ngang): {tên: (đầu 1, đầu 2)} — cùng một tên đứng ở hai đầu đối diện của bản vẽ."""
    pos = defaultdict(list)
    for t, b in items:
        if _AXIS.match(t):
            pos[t].append(_c(b))
    ver, hor = {}, {}
    for t, p in pos.items():
        if not 2 <= len(p) <= 6:
            continue
        a, b = min(p, key=lambda q: q[1]), max(p, key=lambda q: q[1])
        if b[1] - a[1] > 0.3 * h and abs(b[0] - a[0]) < 0.35 * (b[1] - a[1]):
            ver[t] = (a, b)
            continue
        a, b = min(p), max(p)
        if b[0] - a[0] > 0.25 * w and abs(b[1] - a[1]) < 0.3 * (b[0] - a[0]):
            hor[t] = (a, b)

    def family(d: dict, i: int) -> dict:                              # bóng trục đứng thành hàng; mã hoàn thiện, số chi tiết trùng dạng thì không
        return {t: p for t, p in d.items() if any(sum(abs(q[e][i] - p[e][i]) < 5 for q in d.values()) >= 4 for e in (0, 1))}
    return family(ver, 1), family(hor, 0)


def views(items: list, strip: float, with_scale: bool = False) -> list:
    """[(tên hình, khung tên hình)] — dòng tên nằm ngay trên dòng ghi tỉ lệ. `with_scale`: thêm mẫu số tỉ lệ đọc từ dòng đó (0 khi không đọc được)."""
    out = []
    for t, b in items:
        if not re.search(r"SCALE|TỈ LỆ|TỶ LỆ", t, re.I) or b[0] > strip:
            continue
        h, (_, sy) = b[3] - b[1], _c(b)
        up = [(q[3] - q[1], -q[0], s, q) for s, q in items if -4 * h < _c(q)[1] - sy < 0.4 * h and b[0] - 330 < q[0] < b[0] + 60 and re.search(r"[^\W\d_]{2}", s) and not re.search(r"SCALE|TỈ LỆ|TỶ LỆ", s, re.I)]
        if up:
            top = max(up)
            out.append((top[2], _join(top[3], b), scale_in(t, items, b)) if with_scale else (top[2], _join(top[3], b)))
    return out


def scale_in(t: str, items: list = (), b=None) -> int:
    """Mẫu số tỉ lệ trong dòng 'TỈ LỆ/SCALE: 1 : 100' (hoặc ở chữ đứng ngay bên phải dòng đó); không đọc được thì 0."""
    m = re.search(r"\b1\s*[:/]\s*(\d{1,4})\b", t)
    if not m and b is not None:
        right = [u for u, q in items if abs(q[1] - b[1]) < 6 and 0 <= q[0] - b[2] < 120]
        m = next((x for x in (re.search(r"^1\s*[:/]\s*(\d{1,4})$", u) for u in right) if x), None)
    return int(m[1]) if m and int(m[1]) in SCALES else 0                # "1 : 1500" trong một ghi chú không phải tỉ lệ hình


def scale_by_axes(ax: tuple, dims: list) -> int:
    """Mẫu số tỉ lệ ĐO trên bản vẽ (bài 23: khung tên hay ghi sai tỉ lệ): khoảng cách hai trục kề nhau trên giấy so với con số kích thước ghi giữa hai trục ở hàng bóng trục.
    `dims` = [(mm, (x, y))]. Lấy trung vị của ít nhất ba cặp rồi làm tròn về tỉ lệ chuẩn (sai dưới 6 %); không đủ thì 0."""
    got = []
    for d, i in ((ax[0], 0), (ax[1], 1)):                             # trục đứng so theo x, trục ngang so theo y
        line = sorted(((a[i] + b[i]) / 2, a, b) for a, b in d.values())
        for (p, a, b), (q, *_) in zip(line, line[1:]):
            s = q - p
            if s < 20:
                continue
            for val, (x, y) in dims:
                u, v = (x, y) if i == 0 else (y, x)
                if p + 0.15 * s < u < q - 0.15 * s and min(abs(v - a[1 - i]), abs(v - b[1 - i])) < 90:
                    got.append(val / (s * PT_MM))
    if len(got) < 3:
        return 0
    m = sorted(got)[len(got) // 2]
    if sum(abs(g / m - 1) < 0.08 for g in got) < 0.6 * len(got):      # số bậc thang 1..23 bị nhận làm trục cho mẫu [47, 47, 192, 250]: không đồng thuận thì không tin
        return 0
    best = min(SCALES, key=lambda k: abs(k / m - 1))
    return best if abs(best / m - 1) < 0.06 else 0


def view_of(vs: list, box, loose: bool = False) -> str:
    """Hình chứa vật: tên hình đặt dưới hình, nên lấy tên gần nhất ở phía dưới và ngang tầm."""
    if len(vs) < 2:
        return ""
    x, y = _c(box)
    if loose:
        cost = [((b[1] - y) + 1.5 * max(0, b[0] - 60 - x) + 0.8 * max(0, x - b[2] - 60), n) for n, b in vs if b[3] > y - 6]
    else:                                                              # để ghi ra giấy: hàng tên hình đầu tiên nằm dưới vật, rồi tên bắt đầu gần nhất về bên trái
        rows, near = [], max(70, 0.06 * max(b[3] for _, b in vs))      # tên các hình cùng hàng có thể lệch nhau vài phần trăm chiều cao tờ
        for v in sorted(vs, key=lambda v: v[1][1]):
            if rows and v[1][1] - rows[-1][-1][1][1] < near:
                rows[-1].append(v)
            else:
                rows.append([v])
        for row in rows:
            row.sort(key=lambda v: v[1][0])
            x0 = [b[0] - 100 for _, b in row]
            k = sum(q <= x for q in x0) - 1
            same = [b for _, b in row if abs(b[1] - row[k][1][1]) < 70]                      # bề rộng hình cuối hàng đoán theo các hình thẳng hàng với nó
            wide = max([b[0] - a[0] for a, b in zip(same, same[1:])] + [1.5 * (b[2] - b[0]) for b in same])
            if row[k][1][3] > y - 6 and k >= 0 and (k + 1 < len(row) or x < x0[k] + wide):
                return row[k][0]
        return ""
    return min(cost)[1] if cost else ""


def shifts(io: list, in_: list, vo: list, vn: list) -> list:
    """[(dx, dy, khung ở bản cũ)] — hình được đặt sang chỗ khác trên tờ. Đo bằng mọi chữ trùng của hình (bóng trục, kích thước, tên phòng, tên hình), rồi dò tiếp các vùng dời riêng."""
    pos, region = [], {}
    for k, (items, vs) in enumerate(((io, vo), (in_, vn))):
        d = defaultdict(lambda: defaultdict(list))
        for t, b in items:
            v = view_of(vs, b, True) or (vs[0][0] if vs else "")
            d[v][t.strip()].append(_c(b))
            if not k:
                region[v] = _join(region[v], b) if v in region else list(b)
        pos.append(d)
    sheet = defaultdict(list)                                         # chữ của CẢ tờ mới: tên hình dời chỗ thì chữ đứng yên bị xếp sang hình khác
    for d in pos[1].values():
        for t, p in d.items():
            sheet[t] += p
    stays = lambda t, o: any(abs(n[0] - o[0]) < 3 and abs(n[1] - o[1]) < 3 for n in sheet.get(t, ()))
    out, name = [], [{n: _c(b) for n, b in vs if sum(m == n for m, _ in vs) == 1} for vs in (vo, vn)]
    for v in sorted(pos[0].keys() & pos[1].keys()):
        pair = [(t, n[0] - o[0], n[1] - o[1], o) for t, p in pos[0][v].items() if len(p) <= 4 and len(pos[1][v].get(t, ())) <= 4 for o in p for n in pos[1][v].get(t, ())]
        near = lambda x, y: [p for p in pair if abs(p[1] - x) < 3 and abs(p[2] - y) < 3]
        many = lambda *q: len({p[0] for p in near(*q)})
        votes = Counter((a, b) for _, a, b in {(t, round(x / 3), round(y / 3)) for t, x, y, _ in pair})
        tries = [(3 * a, 3 * b, 8) for (a, b), _ in votes.most_common(3)]                    # không theo tên hình thì cần tám chữ, theo tên hình thì năm
        if v in name[0] and v in name[1]:
            tries.insert(0, (name[1][v][0] - name[0][v][0], name[1][v][1] - name[0][v][1], 5))
        for x, y, least in tries:
            if max(abs(x), abs(y)) < 6 or many(x, y) < least:
                continue
            r = region[v]
            kept = len({t for t, p in pos[0][v].items() if len(p) <= 4 and any(stays(t, o) for o in p)})
            if kept > 0.2 * many(x, y):                                                # có phần đứng yên thì chỉ lấy phần đã dời
                xs, ys = [p[3][0] for p in near(x, y)], [p[3][1] for p in near(x, y)]
                r = [min(xs), min(ys), max(xs), max(ys)]
            here = [(t, o) for t, at in pos[0][v].items() for o in at if r[0] - 9 < o[0] < r[2] + 9 and r[1] - 9 < o[1] < r[3] + 9]
            fit, still = sum(any(abs(n[0] - o[0] - x) < 3 and abs(n[1] - o[1] - y) < 3 for n in pos[1][v].get(t, ())) for t, o in here), sum(stays(t, o) for t, o in here)
            if fit > still and (least == 5 or fit > 0.4 * len(here) and still < 0.2 * fit and min(r[2] - r[0], r[3] - r[1]) > 80):      # thẻ hay dải kích thước nhích đi không phải hình dời
                out.append((*_middle([p[1:3] for p in near(x, y)]), r))
                break
    return _apart(io, in_, out)


def _middle(ds: list) -> tuple:
    return tuple(round(sorted(d[i] for d in ds)[len(ds) // 2], 2) for i in (0, 1))


def _apart(io: list, in_: list, sh: list) -> list:
    """Vùng có từ tám chữ khác nhau cùng dời một vectơ mà độ dời của cả hình không giải thích được; vùng chiếm quá nửa hình thì thay luôn độ dời của hình đó."""
    a, b = defaultdict(list), defaultdict(list)
    for d, items in ((a, io), (b, in_)):
        for t, q in items:
            if len(t.strip()) > 1:
                d[t.strip()].append(_c(q))
    bins = defaultdict(list)
    for t in a.keys() & b.keys():
        if len(a[t]) <= 4 and len(b[t]) <= 4:
            for o in a[t]:
                for n in b[t]:
                    bins[round((n[0] - o[0]) / 3), round((n[1] - o[1]) / 3)].append((t, o, n[0] - o[0], n[1] - o[1]))
    fits = lambda t, o, d: any(abs(n[0] - o[0] - d[0]) < 3 and abs(n[1] - o[1] - d[1]) < 3 for n in b.get(t, ()))
    out = list(sh)
    for (i, j), g in sorted(bins.items(), key=lambda z: (-len(z[1]), z[0])):
        if len(g) < 5:
            break
        g = [p for u in (-1, 0, 1) for w in (-1, 0, 1) for p in bins.get((i + u, j + w), ()) if abs(p[2] - 3 * i) < 2.6 and abs(p[3] - 3 * j) < 2.6]
        left = [p for p in g if _far(p, shift_at(out, (*p[1], *p[1])))]
        while left:
            c, k = [left.pop()], 0
            while k < len(c):
                hit = [q for q in left if abs(q[1][0] - c[k][1][0]) < 150 and abs(q[1][1] - c[k][1][1]) < 150]
                left = [q for q in left if q not in hit]
                c, k = c + hit, k + 1
            xs, ys = [p[1][0] for p in c], [p[1][1] for p in c]
            r = [min(xs), min(ys), max(xs), max(ys)]
            if len({p[0] for p in c}) < 8 or min(r[2] - r[0], r[3] - r[1]) < 80:
                continue
            d = _middle([p[2:] for p in c])
            here = [(t, o) for t, at in a.items() for o in at if r[0] - 9 < o[0] < r[2] + 9 and r[1] - 9 < o[1] < r[3] + 9]
            fit, was = sum(fits(t, o, d) for t, o in here), sum(fits(t, o, shift_at(out, (*o, *o))) for t, o in here)
            if fit < 0.6 * len(here) or was > 0.2 * fit:
                continue
            for q in sh:
                w = max(0, min(q[2][2], r[2]) - max(q[2][0], r[0])) * max(0, min(q[2][3], r[3]) - max(q[2][1], r[1]))
                if w > 0.5 * (q[2][2] - q[2][0]) * (q[2][3] - q[2][1]):
                    r = _join(r, q[2])
            out.insert(0, (*d, r))
    return out


def _far(p: tuple, s: tuple) -> bool:
    return max(abs(p[2] - s[0]), abs(p[3] - s[1])) > 3


def shift_at(sh: list, box) -> tuple:
    x, y = _c(box)
    return next(((dx, dy) for dx, dy, r in sh if r[0] - 9 < x < r[2] + 9 and r[1] - 9 < y < r[3] + 9), (0.0, 0.0))


def locate(ax: tuple, box) -> str:
    x, y = _c(box)
    out = []
    for d, i in ((ax[0], 0), (ax[1], 1)):
        at = []
        for name, (a, b) in d.items():
            j = 1 - i
            t = ((y, x)[i] - a[j]) / (b[j] - a[j])
            at.append((a[i] + (b[i] - a[i]) * t, name))
        v = (x, y)[i]
        lo, hi = [n for p, n in sorted(at) if p <= v], [n for p, n in sorted(at) if p > v]
        out.append("–".join(lo[-1:] + hi[:1]))
    return " / ".join(s for s in out if s)


def objects(items: list, strip: float) -> list[dict]:
    """[{kind, key, val, box, ...}] — mỗi chữ thuộc đúng một vật."""
    R = {k: rx(k) for k in RX}
    L = [(_HIDE.sub("", t), b) for t, b in items if (b[0] + b[2]) / 2 < strip]
    for i, (t, b) in enumerate(L):                                     # "FCL" một dòng, trị số ngay dưới hoặc ngay cạnh: đọc thành một
        if re.match(r"^(?:FFL|FCL|SSL|TOS|COS)$", t):
            h = b[3] - b[1]
            j = min((j for j, (v, q) in enumerate(L) if re.match(r"^(?:\+-|[+±\-])\d{1,3}[.,]\d{3}$", v) and -h < q[0] - b[0] < 5 * h and -0.4 * h < q[1] - b[1] < 1.6 * h), default=None, key=lambda j: math.dist(L[j][1][:2], b[:2]))
            if j is not None:
                L[i], L[j] = (f"{t} {L[j][0]}", _join(b, L[j][1])), ("", L[j][1])
    used, out = set(), []
    cell = defaultdict(list)
    for i, (t, b) in enumerate(L):
        x, y = _c(b)
        cell[int(x // 60), int(y // 60)].append(i)

    def near(box, dx, dy0, dy1):
        x, y = _c(box)
        for cx in range(int((x - dx) // 60), int((x + dx) // 60) + 1):
            for cy in range(int((y + dy0) // 60), int((y + dy1) // 60) + 1):
                for i in cell.get((cx, cy), ()):
                    a, b = _c(L[i][1])
                    if abs(a - x) <= dx and dy0 <= b - y <= dy1:
                        yield i, a - x, b - y

    # phòng: "(B8.0116) S=332.81 m²" + các dòng tên phía trên, cao độ, cấu tạo, hoàn thiện quanh thẻ
    rooms = [(i, R["room"].match(t)) for i, (t, _) in enumerate(L) if R["room"].match(t)]
    for i, m in rooms:
        box, h = L[i][1], L[i][1][3] - L[i][1][1]
        name, extra, used_here, vbox, lab = [], defaultdict(list), {i}, list(box), {}
        for j, dx, dy in near(box, 50, -3.2 * h, 4.2 * h):
            t, b = L[j]
            if j == i or j in used or R["room"].match(t):
                continue
            kind = next((k for k in ("level", "floor", "finish") if R[k].match(t)), "")
            if kind:
                extra[kind].append((round(b[1] / 4), b[0], t))
                lab[kind] = _join(lab[kind], b) if kind in lab else list(b)
            elif dy < -0.4 * h and abs(dx) < 34 and re.search(r"[^\W\d_]{2}", t) and not R["door"].match(t) and not R["facade"].match(t) and not R["sheet_ref"].match(t) and not R["door_head"].match(t) and not R["door_sub"].match(t):
                name.append((b[1], t))
            else:
                continue
            used_here.add(j)
            vbox = _join(vbox, b)
        used |= used_here
        name = [t for _, t in sorted(name)]
        vi = [t for t in name if _VI.search(t)] or name[:1]
        out.append({"kind": "phong", "key": m[1], "area": _num(m[2]), "name": " ".join(vi), "en": " ".join(t for t in name if t not in vi), "ffl": " ".join(t for *_, t in sorted(extra["level"])),
                    "st": " ".join(t for *_, t in sorted(extra["floor"])), "fin": "·".join(t for *_, t in sorted(extra["finish"])), "box": vbox, "_lab": {"ffl": lab.get("level"), "st": lab.get("floor")}, "_at": box})

    # bảng diện tích: hàng có mã phòng và diện tích, mã không nằm trong ngoặc
    for i, (t, b) in enumerate(L):
        if i in used or not R["code"].match(t) or not re.search(r"\d", t):
            continue
        h = b[3] - b[1]
        row = sorted((L[j][1][0], j) for j, dx, dy in near(b, 520, -0.45 * h, 0.45 * h) if j != i and j not in used and L[j][1][0] > b[2] - 2)
        ar = next((j for _, j in row if R["area"].match(L[j][0])), None)
        if ar is None:
            continue
        mid = [j for x, j in row if x < L[ar][1][0] and not R["dim"].match(L[j][0])]
        vi = [L[j][0] for j in mid if _VI.search(L[j][0])] or [L[j][0] for j in mid[:1]]
        used |= {i, ar, *mid}
        out.append({"kind": "bang", "key": t, "area": _num(R["area"].match(L[ar][0])[1]), "name": " ".join(vi), "box": _join(b, L[ar][1])})

    def take(kind, i, val, box=None, **more):
        used.add(i)
        out.append({"kind": kind, "key": val, "val": val, "box": list(box or L[i][1]), **more})

    # cửa: vòng tròn "FDS" + "-D01a" + dòng chống cháy, cách âm bên dưới
    for i, (t, b) in enumerate(L):
        if i in used:
            continue
        h, code, box = b[3] - b[1], "", list(b)
        if R["door"].match(t):
            code = t
        elif R["door_head"].match(t):
            tail = next((j for j, dx, dy in sorted(near(b, 4.5 * h, -0.4 * h, 1.4 * h), key=lambda q: abs(q[1]) + 3 * abs(q[2])) if j not in used and R["door_tail"].match(L[j][0])), None)
            if tail is None:
                continue
            code, box = t + L[tail][0], _join(b, L[tail][1])
            used.add(tail)
        else:
            continue
        sub = sorted((dy, L[j][0], j) for j, dx, dy in near(box, 2.2 * h + 8, 0.3 * h, 3.6 * h) if j not in used and R["door_sub"].match(L[j][0]))
        for _, _, j in sub:
            used.add(j)
            box = _join(box, L[j][1])
        take("cua", i, " ".join([code, *(re.sub(r"\s+", "", s) for _, s, _ in sub)]), box, code=code, sub=[re.sub(r"\s+", "", s) for _, s, _ in sub])

    # tham chiếu chi tiết: số hình ở trên, số tờ ở dưới
    for i, (t, b) in enumerate(L):
        if i in used or not R["sheet_ref"].match(t):
            continue
        h = b[3] - b[1]
        up = next((j for j, dx, dy in sorted(near(b, 1.6 * h, -2.2 * h, -0.5 * h), key=lambda q: abs(q[1]) - q[2]) if j not in used and len(L[j][0]) <= 6), None)
        if up is not None:
            used.add(up)
        take("chi_tiet", i, (L[up][0] + " / " if up is not None else "") + t, _join(b, L[up][1]) if up is not None else b, sheet=t)

    # thẻ hoàn thiện: các ô L1 | G19 | P01 | TR1 cùng hàng đọc thành một
    fin = sorted((round(_c(b)[1] / 3), b[0], i) for i, (t, b) in enumerate(L) if i not in used and R["finish"].match(t))
    group: list = []

    def flush():
        if group:
            box = L[group[0]][1]
            for j in group:
                box = _join(box, L[j][1])
            for j in group[1:]:
                used.add(j)
            take("hoan_thien", group[0], "·".join(L[j][0] for j in group), box)
        group.clear()
    for row, x, i in fin:
        if group and (abs(_c(L[group[-1]][1])[1] - _c(L[i][1])[1]) > 4 or not -6 < x - L[group[-1]][1][2] <= 22):
            flush()
        group.append(i)
    flush()

    note = []
    for i, (t, b) in enumerate(L):
        if i in used:
            continue
        for kind, name in (("vach", "facade"), ("cao_do", "level"), ("cau_tao", "floor"), ("do_doc", "slope"), ("kich_thuoc", "dim")):
            if R[name].match(t):
                take(kind, i, re.sub(r"\s+", " ", re.sub(r"(?<=\d)\s+(?=[.,]\d)", "", t.replace("FFL:", "FFL").replace("+ ", "+"))))
                break
        else:
            if _AXIS.match(t):
                take("truc", i, t)
            elif len(t) >= 3 and re.search(r"[^\W\d_]{2}", t):
                note.append((b[1], b[0], t, b))
            elif re.search(r"\w|[Ø°%]", t):                              # chữ không thuộc loại nào ở trên vẫn phải so: chuỗi kích thước ghép, góc, ký hiệu một chữ
                take("chu", i, re.sub(r"\s+", " ", t))
    # chữ xuống dòng là một câu: nối lại trước khi so, để xuống dòng khác chỗ không thành "đổi"
    para: list = []
    for _, _, t, b in sorted(note, key=lambda q: q[:2]):
        h = b[3] - b[1]
        for p in reversed(para[-400:]):
            q = p["last"]
            if p["n"] < 5 and 0.6 * h < b[1] - q[1] < 1.75 * h and abs((q[3] - q[1]) - h) < 0.2 * h and bool(_VI.search(t)) == p["vi"] \
                    and min(abs(b[0] - q[0]), abs(b[2] - q[2]), abs(b[0] + b[2] - q[0] - q[2]) / 2) < 0.7 * h:
                p.update(last=b, n=p["n"] + 1, t=p["t"] + " " + t, box=_join(p["box"], b))
                break
        else:
            para.append({"last": b, "n": 1, "t": t, "box": list(b), "vi": bool(_VI.search(t))})
    for p in para:
        v = re.sub(r"\s+", " ", p["t"])
        out.append({"kind": "ghi_chu", "key": v, "val": v, "box": p["box"]})
    return out


# ------------------------------------------------------------------ 2. so vật

def _key(v: str) -> str:
    return re.sub(r"[\s:.,;/\-()\[\]]+", "", v).upper()              # thêm hay bớt dấu ngoặc quanh mã không phải thay đổi


def _moved_blocks(rem: list, add: list) -> list:
    """Hình dời cả khối trên tờ: nhiều chữ giống hệt cùng một vectơ. Trả [(dx, dy, khung ở bản mới)] và gạt các chữ đó khỏi hai danh sách."""
    blocks = []
    for _ in range(10):
        by = defaultdict(list)
        for n in add:
            by[n["kind"], _key(n.get("val") or n["key"])].append(n)
        votes = Counter()
        for o in rem:
            hits = by.get((o["kind"], _key(o.get("val") or o["key"])), ())
            if len(hits) > 12:
                continue
            for n in hits:
                (a, b), (x, y) = _c(o["box"]), _c(n["box"])
                votes[round((x - a) / 4), round((y - b) / 4)] += 1
        if not votes:
            break
        (vx, vy), _ = votes.most_common(1)[0]
        dx, dy = vx * 4, vy * 4
        got = []
        for o in rem:
            a, b = _c(o["box"])
            hit = min((n for n in by.get((o["kind"], _key(o.get("val") or o["key"])), ()) if not n.get("_m")), default=None,
                      key=lambda n: abs(_c(n["box"])[0] - a - dx) + abs(_c(n["box"])[1] - b - dy))
            if hit is not None and abs(_c(hit["box"])[0] - a - dx) + abs(_c(hit["box"])[1] - b - dy) < 9:
                hit["_m"] = True
                got.append((o, hit))
        if len(got) < 8 or len({_key(o.get("val") or o["key"]) for o, _ in got}) < 5:
            for _, n in got:
                n.pop("_m")
            break
        box = got[0][1]["box"]
        for _, n in got[1:]:
            box = _join(box, n["box"])
        blocks.append([dx, dy, [round(v, 1) for v in box], len(got)])
        gone = {id(o) for o, _ in got} | {id(n) for _, n in got}
        rem[:] = [o for o in rem if id(o) not in gone]
        add[:] = [n for n in add if id(n) not in gone]
    return blocks


def _mirrored(rem: list, add: list) -> list:
    """Hình vẽ lại theo chiều ngược (lật gương trái phải): chữ giữ nguyên cao độ, hoành độ đối xứng qua một trục. Trả [(tổng hoành độ, dy, số chữ)] và gạt các chữ đó khỏi hai danh sách."""
    out = []
    for _ in range(3):
        by = defaultdict(list)
        for n in add:
            by[n["kind"], _key(n["val"])].append(n)
        votes: dict = defaultdict(set)
        for o in rem:
            hits = by.get((o["kind"], _key(o["val"])), ())
            if len(hits) <= 12:
                for n in hits:
                    (a, b), (x, y) = _c(o["box"]), _c(n["box"])
                    votes[round((x + a) / 12), round((y - b) / 6)].add(_key(o["val"]))
        if not votes:
            break
        mx, my = (q * s for q, s in zip(max(votes, key=lambda k: len(votes[k])), (12, 6)))
        got, taken = [], set()
        for o in rem:
            a, b = _c(o["box"])
            err = lambda n: math.dist(_c(n["box"]), (mx - a, b + my))
            hit = min((n for n in by.get((o["kind"], _key(o["val"])), ()) if id(n) not in taken), default=None, key=err)
            if hit is not None and err(hit) < 24:
                taken.add(id(hit))
                got.append((o, hit))
        xs, ys = [_c(o["box"])[0] for o, _ in got], [_c(o["box"])[1] for o, _ in got]
        if len({_key(o["val"]) for o, _ in got}) < 8 or len(got) < 12 or max(xs) - min(xs) < 80 or max(ys) - min(ys) < 80:      # chữ đứng một cột thì dời hay lật không phân biệt được
            break
        out.append((mx, my, len(got)))
        gone = {id(o) for o, _ in got} | taken
        rem[:] = [o for o in rem if id(o) not in gone]
        add[:] = [n for n in add if id(n) not in gone]
    return out


def _resplit(rem: list, add: list) -> None:
    """Một ghi chú ở bản này là hai chữ rời ở bản kia (chữ to nhỏ khác nhau nên nối dòng khác nhau): cùng nội dung, gạt khỏi hai danh sách."""
    for whole, parts in ((rem, add), (add, rem)):
        for w in [w for w in whole if w["kind"] == "ghi_chu"]:
            k, near = _key(w["val"]), sorted((p for p in parts if p["kind"] == "ghi_chu" and _key(p["val"]) and _key(p["val"]) in _key(w["val"]) and math.dist(_c(p["box"]), _c(w["box"])) < 45), key=lambda p: (round(p["box"][1] / 4), p["box"][0]))
            if len(near) > 1 and "".join(_key(p["val"]) for p in near) == k:
                gone = {id(w), *map(id, near)}
                whole[:] = [x for x in whole if id(x) not in gone]
                parts[:] = [x for x in parts if id(x) not in gone]


def bare_tags(full: list, short: list, sh: list, sign: int = 1) -> list:
    """Thẻ phòng ở một bản chỉ còn tên, bỏ mã và diện tích: vẫn là phòng đó. Thay chữ tên trong `short` bằng một thẻ cùng mã; trả danh sách mã."""
    have, got = {o["key"] for o in short if o["kind"] == "phong"}, []
    notes = [o for o in short if o["kind"] == "ghi_chu"]
    for o in [o for o in full if o["kind"] == "phong" and o["key"] not in have]:
        s = shift_at(sh, o["box"])
        x, y = (v + sign * d for v, d in zip(_c(o["box"]), s))
        at = lambda n: math.dist(_c(n["box"]), (x, y))
        same = lambda n: max(SequenceMatcher(None, _key(n["val"]), _key(q), autojunk=False).ratio() for q in (o["name"], f"{o['name']} {o.get('en', '')}")) > 0.88
        hit = min((n for n in notes if not n.get("_tag") and at(n) < 95 and same(n)), default=None, key=at)
        if hit is None:
            continue
        hit["_tag"] = True
        for n in notes:                                               # dòng tiếng Anh đi kèm
            if o.get("en") and not n.get("_tag") and len(_key(n["val"])) > 2 and _key(n["val"]) in _key(o["en"]) and math.dist(_c(n["box"]), _c(hit["box"])) < 40:
                n["_tag"] = True
        tag = {**o, "box": hit["box"], "_at": hit["box"], "_lab": {"ffl": None, "st": None}}
        for f, kind in (("ffl", "cao_do"), ("st", "cau_tao")):         # cao độ, cấu tạo quanh thẻ: giống thì thôi, khác thì để compare nói
            by = sorted((n for n in short if n["kind"] == kind and not n.get("_tag") and math.dist(_c(n["box"]), _c(hit["box"])) < 75), key=lambda n: math.dist(_c(n["box"]), _c(hit["box"])))
            keep = [n for n in by if o[f] and _key(n["val"]) in _key(o[f])] or by[:1] * bool(o[f])
            for n in keep:
                n["_tag"] = True
            if keep and _key(keep[0]["val"]) not in _key(o[f]):
                tag[f] = keep[0]["val"]
        short.append(tag)
        got.append(o["key"])
    short[:] = [o for o in short if not o.get("_tag")]
    return sorted(set(got))


def compare(old: list, new: list, sh: list = (), nudged: list | None = None) -> tuple[list[dict], list, list]:
    """([{kind, old, new, box}], khối dời, hình lật gương). old / new = chữ để đọc ("" nếu không có). Mọi khung tính theo toạ độ bản MỚI.
    `nudged` nhận khung (chỗ cũ gộp chỗ mới) của các nhãn chỉ nhích đi, dưới ngưỡng gọi là dời."""
    out = []
    if sh:
        old = [{**o, "shift": s, "box": [v + s[k % 2] for k, v in enumerate(o["box"])]} for o in old for s in [shift_at(sh, o["box"])]]
        back = [(dx, dy, [v + (dx, dy)[k % 2] for k, v in enumerate(r)]) for dx, dy, r in sh]
        new = [{**n, "shift": shift_at(back, n["box"])} for n in new]

    def emit(kind, o, n, to, tn, **more):
        box = n["box"] if n else o["box"]
        out.append({"kind": kind, "old": to, "new": tn, "box_old": (o or n)["box"], "box": box, "has_old": bool(o or to), "has_new": bool(n or tn), "shift": (o or n).get("shift", (0.0, 0.0)), **more})

    def moved(kind, o, to, tn, bo, bn):
        """Cùng chữ, đặt ở chỗ khác: mây ở cả chỗ cũ lẫn chỗ mới. `bo` đã cộng độ dời của hình."""
        (x0, y0), (x1, y1), s = _c(bo), _c(bn), o.get("shift", (0.0, 0.0))
        d = math.dist((x0, y0), (x1, y1))
        if d > MOVE:
            v = (s[0] + round((x1 - x0) / 4) * 4.0, s[1] + round((y1 - y0) / 4) * 4.0)
            out.append({"kind": kind, "old": to, "new": tn, "box_old": bn, "box": bn, "has_old": True, "has_new": True, "shift": v, "move": round(d)})
        elif d > 2 and nudged is not None:
            nudged.append(_join(bo, bn))

    total = [Counter((o["kind"], _key(o["val"])) for o in v if "val" in o) for v in (old, new)]      # số chỗ ghi trên CẢ TỜ: nói "bỏ" hay "thêm" chỉ khi con số này đổi
    tot = lambda o: tuple(c[o["kind"], _key(o["val"])] for c in total)
    for kind in ("phong", "bang"):
        A, B = [o for o in old if o["kind"] == kind], [n for n in new if n["kind"] == kind]
        by = defaultdict(list)
        for n in B:
            by[n["key"]].append(n)
        first = {n["key"]: n for n in B[::-1]}
        spare = {o["key"]: o for o in A[::-1]}
        for o in A:
            mates = by.get(o["key"])
            if not mates and kind == "phong" and o["key"] in first and _key(first[o["key"]]["name"]) == _key(o["name"]):      # phòng ghi hai nhãn, nay còn một
                emit(kind, o, None, f"{o['key']} {o['name']} {area_vi(o['area'])}", f"{o['key']} {o['name']} {area_vi(first[o['key']]['area'])} (nhãn ở chỗ khác)", code=o["key"], area_old=o["area"])
                continue
            if not mates:
                emit(kind, o, None, f"{o['key']} {o['name']} {area_vi(o['area'])}", "", code=o["key"], area_old=o["area"])
                continue
            n = min(mates, key=lambda m: (_key(m["name"]) != _key(o["name"]), math.dist(_c(m["box"]), _c(o["box"]))))      # một mã dùng cho hai phòng: tên trùng đi với nhau
            mates.remove(n)
            a, b, fin = [], [], False
            if _key(o["name"]) != _key(n["name"]):
                a.append(o["name"]); b.append(n["name"])
            if o["area"] != n["area"]:
                a.append(area_vi(o["area"])); b.append(area_vi(n["area"]))
            if kind == "phong":
                s = o.get("shift", (0.0, 0.0))
                old_at = [q + s[k % 2] for k, q in enumerate(o["_at"])]
                far = [q - p for p, q in zip(_c(old_at), _c(n["_at"]))]                          # cả thẻ dời thì cao độ, cấu tạo đi theo, chỉ nói một lần
                far = far if math.hypot(*far) > MOVE else [0.0, 0.0]
                for f, lab, sub in (("ffl", "", "cao_do"), ("st", "sàn ", "cau_tao")):
                    v, at = [o[f], n[f]], [o["_lab"][f] and [q + s[k % 2] for k, q in enumerate(o["_lab"][f])], n["_lab"][f]]
                    for q, pool, me in ((0, old, o), (1, new, n)):               # thẻ đặt xa chữ phòng: tìm quanh đó trước khi nói "không ghi"
                        if not v[q] and v[1 - q]:
                            hit = min((x for x in pool if x["kind"] == sub and math.dist(_c(x["box"]), _c(me["box"])) < 75), default=None, key=lambda x: math.dist(_c(x["box"]), _c(me["box"])))
                            if hit is not None:
                                v[q] = hit["val"]
                                hit["_used"] = True
                                at[q] = hit["box"]
                    if _key(v[0]) != _key(v[1]) and any(v):
                        a.append(f"{lab}{v[0] or 'không ghi'}"); b.append(f"{lab}{v[1] or 'không ghi'}")
                    elif all(at):                                      # nhãn rời khỏi thẻ phòng, hoặc về lại
                        if math.dist([p + d for p, d in zip(_c(at[0]), far)], _c(at[1])) > MOVE:
                            moved(sub, o, v[0], v[1], *at)
                fin = _key(o["fin"]) != _key(n["fin"])
            if a:
                emit(kind, o, n, f"{o['key']} " + " · ".join(a), f"{n['key']} " + " · ".join(b), code=o["key"], area_old=o["area"], area_new=n["area"])
            if kind == "phong" and not a and not fin and any(far):     # có đổi nội dung thì mây của nội dung đã nằm đúng hai chỗ
                moved(kind, o, *(f"{q['key']} {q['name']} {area_vi(q['area'])}" for q in (o, n)), old_at, n["_at"])
            if fin:
                emit("hoan_thien", o, n, f"{o['key']} hoàn thiện {o['fin'] or 'không ghi'}", f"{n['key']} hoàn thiện {n['fin'] or 'không ghi trên tờ'}", code=o["key"], dropped=not n["fin"])
        for n in (x for v in by.values() for x in v):
            was = spare.get(n["key"]) if kind == "phong" else None
            emit(kind, None, n, f"{n['key']} {n['name']} {area_vi(was['area'])} (nhãn ở chỗ khác)" if was and _key(was["name"]) == _key(n["name"]) else "", f"{n['key']} {n['name']} {area_vi(n['area'])}" + (f" · {n['ffl']}" if n.get("ffl") else ""), code=n["key"], area_new=n["area"])

    rem, add = [], []
    for kind in ORDER[2:-1]:
        A, B = [o for o in old if o["kind"] == kind and not o.get("_used")], [n for n in new if n["kind"] == kind and not n.get("_used")]
        by = defaultdict(list)
        for j, n in enumerate(B):
            by[_key(n["val"])].append(j)
        cand = sorted((math.dist(_c(o["box"]), _c(B[j]["box"])), i, j) for i, o in enumerate(A) for j in by.get(_key(o["val"]), ()))
        ua, ub = set(), set()
        for d, i, j in cand:
            if d > SAME.get(kind, SAME_DEF):
                break
            if i not in ua and j not in ub:
                ua.add(i); ub.add(j)
                if kind != "kich_thuoc":
                    moved(kind, A[i], A[i]["val"], B[j]["val"], A[i]["box"], B[j]["box"])
        rem += [o for i, o in enumerate(A) if i not in ua]
        add += [n for j, n in enumerate(B) if j not in ub]
    blocks = _moved_blocks(rem, add)
    mirrors = _mirrored(rem, add)
    _resplit(rem, add)
    for kind in ORDER[2:-1]:
        A, B = [o for o in rem if o["kind"] == kind], [n for n in add if n["kind"] == kind]
        cand = []
        for i, o in enumerate(A):
            for j, n in enumerate(B):
                d = math.dist(_c(o["box"]), _c(n["box"]))
                if d > NEAR[kind]:
                    continue
                if kind == "ghi_chu":
                    r = SequenceMatcher(None, o["val"].upper(), n["val"].upper(), autojunk=False).ratio()
                    if r < 0.6:
                        continue
                    d += 60 * (1 - r)
                cand.append((d, i, j))
        ua, ub = set(), set()
        for d, i, j in sorted(cand):
            if i in ua or j in ub:
                continue
            ua.add(i); ub.add(j)
            emit(kind, A[i], B[j], A[i]["val"], B[j]["val"])
        for i, o in enumerate(A):
            if i not in ua:
                emit(kind, o, None, o["val"], "", tot=tot(o))
        for j, n in enumerate(B):
            if j not in ub:
                emit(kind, None, n, "", n["val"], tot=tot(n))
    return out, blocks, mirrors


# ------------------------------------------------------------------ 2b. mây điều chỉnh của thiết kế: vỏ sò + tam giác số

def _arcs(page, cfg: dict, zoom: float = 1.0, drawings: list | None = None) -> list:
    """Cung của mây đã bung thành gấp khúc trong PDF (hồ sơ đo được không còn nét cong nào): một đường 4..16 đoạn, mỗi đoạn ngắn, mọi đỉnh rẽ cùng chiều một góc vừa phải,
    cộng lại thành một cung lớn hơn nửa vòng cung tròn nhỏ. Trả [{a, b, sign, ha, hb, pts}] = hai đầu, chiều rẽ, hướng vào, hướng ra, các đỉnh."""
    lo, hi = (v / zoom for v in cfg.get("seg_pt", (0.8, 9.0)))     # ngưỡng đo ở tờ in đúng khổ; tờ thu nhỏ thì cung cũng nhỏ theo
    t0, t1 = (math.radians(v) for v in cfg.get("turn_deg", (8, 60)))
    a0, a1 = (math.radians(v) for v in cfg.get("arc_deg", (50, 230)))
    out = []
    for d in (page.get_cdrawings() if drawings is None else drawings):
        its = d["items"]
        if d["type"] == "f" or not d.get("color") or min(d["color"]) > 0.92 or not 4 <= len(its) <= 16 or any(it[0] != "l" for it in its):
            continue
        pts = [its[0][1]]
        for it in its:
            if abs(it[1][0] - pts[-1][0]) > 0.3 or abs(it[1][1] - pts[-1][1]) > 0.3:
                break
            pts.append(it[2])
        else:
            L = [math.dist(pts[i], pts[i + 1]) for i in range(len(pts) - 1)]
            if min(L) < lo or max(L) > hi:
                continue
            ang = [math.atan2(pts[i + 1][1] - pts[i][1], pts[i + 1][0] - pts[i][0]) for i in range(len(pts) - 1)]
            turn = [((ang[i + 1] - ang[i] + math.pi) % (2 * math.pi)) - math.pi for i in range(len(ang) - 1)]
            if len({t > 0 for t in turn}) != 1 or any(not t0 <= abs(t) <= t1 for t in turn) or not a0 <= abs(sum(turn)) <= a1:
                continue
            out.append({"a": tuple(pts[0]), "b": tuple(pts[-1]), "sign": 1 if turn[0] > 0 else -1, "ha": ang[0], "hb": ang[-1], "pts": [tuple(p) for p in pts]})
    return out


def _triangles(page, words: list, zoom: float, drawings: list | None = None) -> list:
    """Tam giác có chữ số bên trong (dấu lần điều chỉnh của thiết kế): ba đoạn 3..60 pt nối nhau thành vòng kín (tìm theo kề đỉnh, sai 1 pt), chữ số nằm trong khung của chúng.
    `words` = page.get_text("words") của trang (toạ độ chưa nhân zoom)."""
    digits = [(int(w[4]), w[:4]) for w in words if re.fullmatch(r"\d{1,2}", w[4])]
    if not digits:
        return []
    key = lambda p: (round(p[0]), round(p[1]))
    cells = {(i, j) for _, b in digits for x, y in [_c(b)] for r in [3 * max(b[3] - b[1], 4) + 4]                      # mọi ô 40 pt trong tầm r quanh chữ số (bản đầu chỉ đánh dấu 9 điểm và tra bằng ô 80 pt: tam giác của bảng điều chỉnh bị lọt)
             for i in range(int((x - r) // 40), int((x + r) // 40) + 1) for j in range(int((y - r) // 40), int((y + r) // 40) + 1)}
    at, segs = defaultdict(set), []
    for d in (page.get_cdrawings() if drawings is None else drawings):
        if d["type"] == "f":
            continue
        for it in d["items"]:
            if it[0] == "l" and 3 / zoom < math.dist(it[1], it[2]) < 60 / zoom and (int((it[1][0] + it[2][0]) / 2 // 40), int((it[1][1] + it[2][1]) / 2 // 40)) in cells:      # chỉ giữ đoạn quanh một chữ số
                segs.append((tuple(it[1]), tuple(it[2])))
                for p in (it[1], it[2]):
                    at[key(p)].add(len(segs) - 1)
    touch = lambda p: {j for dx in (-1, 0, 1) for dy in (-1, 0, 1) for j in at.get((key(p)[0] + dx, key(p)[1] + dy), ()) if min(math.dist(p, segs[j][0]), math.dist(p, segs[j][1])) < 1.0}
    other = lambda j, p: segs[j][1] if math.dist(segs[j][0], p) < 1.0 else segs[j][0]
    out = []
    for no, b in digits:
        (cx, cy), h = _c(b), max(b[3] - b[1], 4)
        r = 3 * h + 4
        found = None
        for i, (p, q) in enumerate(segs):
            if abs((p[0] + q[0]) / 2 - cx) > r or abs((p[1] + q[1]) / 2 - cy) > r:
                continue
            for j in touch(p) - {i}:
                v = other(j, p)
                for k in touch(v) - {i, j}:
                    if math.dist(other(k, v), q) < 1.0:
                        pts = [p, q, v]
                        xs, ys = [u[0] for u in pts], [u[1] for u in pts]
                        if min(xs) < cx < max(xs) and min(ys) < cy < max(ys) and 1.2 * h < max(xs) - min(xs) < 12 * h:
                            found = (segs[i], segs[j], segs[k], [min(xs), min(ys), max(xs), max(ys)])
                            break
                if found:
                    break
            if found:
                break
        if found:
            out.append({"no": no, "box": [v * zoom for v in found[3]], "segs": [tuple(v * zoom for v in (*s[0], *s[1])) for s in found[:3]]})
    return out


def _dots(page, zoom: float, drawings: list | None = None) -> list:
    """Chấm tròn đặc ở chân dấu tam giác (đường kín 5..12 đoạn rất ngắn, quay trọn vòng, nhỏ hơn 6 pt): tâm chấm nằm trên đường mây mà dấu đó thuộc về."""
    out = []
    for d in (page.get_cdrawings() if drawings is None else drawings):
        its = d["items"]
        if d["type"] == "f" or not 5 <= len(its) <= 12 or any(it[0] != "l" for it in its):
            continue
        pts = [its[0][1]] + [it[2] for it in its]
        L = [math.dist(pts[i], pts[i + 1]) for i in range(len(pts) - 1)]
        if min(L) < 0.3 / zoom or max(L) > 3.0 / zoom:
            continue
        ang = [math.atan2(pts[i + 1][1] - pts[i][1], pts[i + 1][0] - pts[i][0]) for i in range(len(pts) - 1)]
        turn = [((ang[i + 1] - ang[i] + math.pi) % (2 * math.pi)) - math.pi for i in range(len(ang) - 1)]
        if len({t > 0 for t in turn}) != 1 or abs(sum(turn)) < math.radians(280):
            continue
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        if max(xs) - min(xs) <= 6 / zoom and max(ys) - min(ys) <= 6 / zoom:
            out.append(((min(xs) + max(xs)) / 2 * zoom, (min(ys) + max(ys)) / 2 * zoom))
    return out


def _edge_gap(box, x: float, y: float) -> float:
    """Khoảng cách từ điểm tới MÉP khung (điểm nằm trong khung cũng tính tới mép gần nhất): dấu tam giác đứng trên đường mây, không đứng giữa mây."""
    if box[0] <= x <= box[2] and box[1] <= y <= box[3]:
        return min(x - box[0], box[2] - x, y - box[1], box[3] - y)
    return math.hypot(max(box[0] - x, x - box[2], 0), max(box[1] - y, y - box[3], 0))


def rev_clouds(page, items: list, zoom: float = 1.0) -> dict:
    """Mây điều chỉnh do thiết kế tự khoanh trên tờ: {"clouds": [{box, n, no}], "triangles": [{no, box}], "skip": [đoạn thuộc mây hoặc tam giác]}.
    Mây = chuỗi từ `arcs_min` cung cùng chiều rẽ nối đầu nhau, và ở hầu hết chỗ nối hướng đi gãy ngược lại từ `cusp_deg` (vỏ sò). Đường cong trơn chia khúc,
    vòng tròn ghép bốn cung, đa giác nhiều cạnh không có chỗ gãy đó nên không phải mây. Số lần điều chỉnh là chữ số trong tam giác đứng sát mép mây (`triangle_pt`).
    Dấu tam giác gán cho mây bằng chấm tròn ở chân nó (chấm nằm trên đường mây); không có chấm thì lấy mây có mép gần nhất. Tam giác không thuộc mây nào mà bên phải có chữ
    "ĐIỀU CHỈNH / UPDATED / REVISION" là bảng chú thích lần điều chỉnh (`legend`). `items` chỉ để tương thích, chữ số lấy từ chính trang.
    Mọi toạ độ trả về đã nhân `zoom` để cùng hệ với chữ và nét của tờ. Nét của mây và tam giác đưa vào `skip` để geometry() không đếm chúng là thay đổi hình học."""
    cfg = arch_cfg("rev_cloud", {})
    drawings = page.get_cdrawings()
    arcs = _arcs(page, cfg, zoom, drawings)
    tol, least, cusp = cfg.get("join_pt", 0.8) / zoom, int(cfg.get("arcs_min", 6)), math.radians(cfg.get("cusp_deg", 60))
    key = lambda p: (round(p[0] / 2), round(p[1] / 2))
    grid = defaultdict(list)
    for i, a in enumerate(arcs):
        grid[key(a["a"])].append(i)
        grid[key(a["b"])].append(i)

    def near(p):
        kx, ky = key(p)
        return {j for dx in (-1, 0, 1) for dy in (-1, 0, 1) for j in grid.get((kx + dx, ky + dy), ()) if min(math.dist(p, arcs[j]["a"]), math.dist(p, arcs[j]["b"])) <= tol}
    seen, clouds, skip = set(), [], []
    for i in range(len(arcs)):
        if i in seen:
            continue
        comp, todo = [], [i]
        seen.add(i)
        while todo:
            k = todo.pop()
            comp.append(k)
            for p in (arcs[k]["a"], arcs[k]["b"]):
                for j in near(p):
                    if j not in seen and arcs[j]["sign"] == arcs[k]["sign"]:
                        seen.add(j)
                        todo.append(j)
        if len(comp) < least:
            continue
        inside, seen_pair, joints = set(comp), set(), []
        for k1 in comp:
            for e1 in ("a", "b"):
                p = arcs[k1][e1]
                for k2 in near(p):
                    if k2 == k1 or k2 not in inside:
                        continue
                    e2 = "a" if math.dist(p, arcs[k2]["a"]) <= tol else "b"
                    pair = tuple(sorted(((k1, e1), (k2, e2))))
                    if pair not in seen_pair:
                        seen_pair.add(pair)
                        joints.append(pair)
        cusps = 0
        for (k1, e1), (k2, e2) in joints:
            h1 = arcs[k1]["hb"] if e1 == "b" else arcs[k1]["ha"] + math.pi      # hướng đi ra khỏi cung thứ nhất
            h2 = arcs[k2]["ha"] if e2 == "a" else arcs[k2]["hb"] + math.pi      # hướng đi vào cung thứ hai
            cusps += abs(((h2 - h1 + math.pi) % (2 * math.pi)) - math.pi) >= cusp
        if len(joints) < least - 1 or cusps < 0.8 * len(joints):
            continue
        xs = [q[0] for k in comp for q in (arcs[k]["a"], arcs[k]["b"])]
        ys = [q[1] for k in comp for q in (arcs[k]["a"], arcs[k]["b"])]
        clouds.append({"box": [round(min(xs) * zoom, 1), round(min(ys) * zoom, 1), round(max(xs) * zoom, 1), round(max(ys) * zoom, 1)], "n": len(comp), "no": None, "votes": Counter(),
                       "_pts": [(p[0] * zoom, p[1] * zoom) for k in comp for p in arcs[k]["pts"]]})
        skip += [tuple(v * zoom for v in (*p, *q)) for k in comp for p, q in zip(arcs[k]["pts"], arcs[k]["pts"][1:])]
    words = page.get_text("words")
    tri, dots = _triangles(page, words, zoom, drawings), _dots(page, zoom, drawings)
    reach = cfg.get("triangle_pt", 30) * zoom
    legend = []
    # bảng điều chỉnh của thiết kế: từ hai tam giác KHÁC số xếp thành cột (tâm lệch ngang không quá một bề rộng tam giác, cách dọc không quá sáu chiều cao), bên phải mỗi tam giác có chữ.
    # Nhận trước khi gán tam giác cho mây: bảng thường nằm trong một mây (chính nó là nội dung mới), tam giác của bảng không phải dấu của mây đó.
    def _lines_right(col):
        """Các dòng chữ bên phải một cột tam giác (toạ độ trang): mỗi dòng cắt ở khoảng hở ngang lớn hơn ba lần cỡ chữ, để nhãn trục hay khung tên ở xa không dính vào."""
        bs = [[v / zoom for v in t["box"]] for t in col]
        h = max(b[3] - b[1] for b in bs)
        x0, top, bot = max(b[2] for b in bs), min(b[1] for b in bs) - 0.25 * h, max(b[3] for b in bs) + h      # dòng tiêu đề của bảng nằm trên hàng đầu: không lấy
        rows = defaultdict(list)
        for w in words:
            if x0 <= w[0] < x0 + 420 and top < (w[1] + w[3]) / 2 < bot:
                rows[round((w[1] + w[3]) / 2 / max(2.0, 0.5 * (w[3] - w[1])))].append(w)
        out = []
        for ws in rows.values():
            ws.sort(key=lambda w: w[0])
            if ws[0][0] - x0 > 6 * (ws[0][3] - ws[0][1]):                # dòng không bắt đầu sát cột tam giác: không thuộc bảng
                continue
            keep = [ws[0]]
            for w in ws[1:]:
                if w[0] - keep[-1][2] > 5 * (w[3] - w[1]):
                    break
                keep.append(w)
            out.append((sum((w[1] + w[3]) / 2 for w in keep) / len(keep), " ".join(w[4] for w in keep)))
        return sorted(out)
    in_table, row_text = set(), {}
    for i, t in enumerate(tri):
        w_, h_ = t["box"][2] - t["box"][0], t["box"][3] - t["box"][1]
        col = [j for j, u in enumerate(tri) if abs(_c(u["box"])[0] - _c(t["box"])[0]) <= w_ and abs(_c(u["box"])[1] - _c(t["box"])[1]) <= 6 * h_]
        if len({tri[j]["no"] for j in col}) < 2 or i in in_table:
            continue
        lines = _lines_right([tri[j] for j in col])
        mine = defaultdict(list)
        for yc, text in lines:                                           # mỗi dòng thuộc tam giác có tâm gần nó nhất theo chiều dọc
            j = min(col, key=lambda j: abs(_c(tri[j]["box"])[1] / zoom - yc))
            mine[j].append(text)
        if sum(len(v[0].split()) >= 2 for v in mine.values()) >= 2:      # ít nhất hai hàng có chữ: đúng là bảng
            for j in col:
                if mine.get(j):
                    in_table.add(j)
                    row_text[j] = mine[j][0]                             # dòng trên cùng của hàng là câu tiếng Việt; các dòng dưới là bản dịch
    for i, t in enumerate(tri):
        skip += t.pop("segs")
        if i in in_table:
            legend.append({"no": t["no"], "text": row_text[i][:140]})
            t["legend"] = True
            continue
        x, y = _c(t["box"])
        dot = min(dots, default=None, key=lambda p: _edge_gap(t["box"], *p))
        c = None
        if dot is not None and _edge_gap(t["box"], *dot) <= 14 * zoom:          # chấm ở chân tam giác nằm trên đường mây: lấy mây có đỉnh cung gần chấm nhất
            near_pt = lambda c: min((math.dist(p, dot) for p in c["_pts"] if abs(p[0] - dot[0]) < 24 * zoom and abs(p[1] - dot[1]) < 24 * zoom), default=1e9)
            c = min(clouds, default=None, key=near_pt)
            c = c if c is not None and near_pt(c) <= 20 * zoom else None
        if c is None:
            c = min(clouds, default=None, key=lambda c: _edge_gap(c["box"], x, y))
            c = c if c is not None and _edge_gap(c["box"], x, y) <= reach else None
        if c is not None:
            c["votes"][t["no"]] += 1
            t["cloud"] = c["box"]
        else:
            near = [text for _, text in _lines_right([t])]             # tam giác đứng riêng: bảng một hàng, nhận bằng từ khoá; lấy dòng trên cùng (câu tiếng Việt)
            if near and re.search(r"ĐIỀU CHỈNH|DIEU CHINH|UPDATED|REVIS|SỬA ĐỔI", " ".join(near), re.I):
                legend.append({"no": t["no"], "text": near[0][:140]})
    legend = sorted({l["no"]: l for l in legend}.values(), key=lambda l: l["no"])
    for c in clouds:
        votes = c.pop("votes")
        c.pop("_pts")
        c["no"] = votes.most_common(1)[0][0] if votes else None
    return {"clouds": clouds, "triangles": tri, "skip": skip, "legend": legend}


def _skip_mask(S, skip: list):
    """Đoạn nào có cả hai đầu trùng đỉnh của mây hoặc tam giác (sai 1 pt) thì là nét của dấu điều chỉnh, không phải thay đổi hình học."""
    import numpy as np
    if not len(S) or not skip:
        return np.zeros(len(S), bool)
    keys = set()
    for s in skip:
        for x, y in ((s[0], s[1]), (s[2], s[3])):
            x, y = round(x), round(y)
            keys.update((x + dx, y + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1))
    P0, P1 = np.round(S[:, :2]).astype(int), np.round(S[:, 2:]).astype(int)
    return np.array([(a[0], a[1]) in keys and (b[0], b[1]) in keys for a, b in zip(P0, P1)])


# ------------------------------------------------------------------ 3. nét vẽ

def _ink(dl, zoom: float = 1.0, dpi: int = 144):
    import cv2
    import numpy as np
    z = dpi / 72
    pm = dl.get_pixmap(matrix=pymupdf.Matrix(z * zoom, z * zoom), colorspace=pymupdf.csGRAY, alpha=0)
    a = (np.frombuffer(pm.samples, np.uint8).reshape(pm.h, pm.w) < 250).astype(np.uint8)      # mọi mức xám: bản in đậm hơn hay nhạt hơn vẫn là cùng một nét
    r = int(round(2.2 * z)) * 2 + 1
    return cv2.dilate(a, np.ones((r, r), np.uint8)), cv2.dilate(a, np.ones((3, 3), np.uint8)), z


def _angle(S):
    import numpy as np
    return np.degrees(np.arctan2(S[:, 3] - S[:, 1], S[:, 2] - S[:, 0])) % 180


def _course(segs, w: float, h: float):
    """12 mặt nạ 72 DPI, mỗi mặt nạ giữ các nét cùng hướng (±15° quanh hướng đó). Nền gạch chéo dày có mực ở khắp nơi, chỉ hướng nét mới nói được nét kia còn hay mất."""
    import cv2
    import numpy as np
    M = np.zeros((12, int(h) + 2, int(w) + 2), np.uint8)
    ends, way = np.round(segs).astype(np.int32).reshape(-1, 2, 2), np.round(_angle(segs) / 15).astype(int) % 12
    for b in range(12):
        cv2.polylines(M[b], list(ends[way == b]), False, 1, 5)
    return np.maximum(M, np.maximum(np.roll(M, 1, 0), np.roll(M, -1, 0)))


def geometry(po, pn, strip: float, blocks: list, sh: list = (), hatch: bool = False, mirrors: list = (), dls: tuple = (), nudged: list = (), zoom: tuple = (1.0, 1.0), skip: tuple = ((), ())) -> list[dict]:
    """`skip` = (nét của mây và tam giác điều chỉnh ở bản cũ, ở bản mới): dấu do thiết kế khoanh, không tính là thay đổi hình học."""
    import cv2
    import numpy as np
    io, in_ = map(_ink, dls or [p.get_displaylist(annots=0) for p in (po, pn)], zoom)
    fine = [s[np.maximum(s[:, 0], s[:, 2]) < strip] for s in (fastpdf.segments(p, 1.0 / k) * k for p, k in zip((po, pn), zoom))]
    co, cn = (_course(s, p.rect.width * k, p.rect.height * k) for s, p, k in zip(fine, (po, pn), zoom))
    found = []
    for side, S, own, other, way, mine, sign, drop in (("old", fine[0], io, in_, cn, co, 1, skip[0]), ("new", fine[1], in_, io, co, cn, -1, skip[1])):
        S = S[np.hypot(S[:, 2] - S[:, 0], S[:, 3] - S[:, 1]) >= SEG_MIN]
        if not len(S):
            continue
        tk = _skip_mask(S, drop) if len(drop) else np.zeros(len(S), bool)      # nét của dấu điều chỉnh: vẫn gom như mọi nét (giữ nguyên số điểm, mã điểm), nhưng không được mô tả là thay đổi
        ang = _angle(S)
        if not hatch:                                                  # tờ chống thấm: chính mảng gạch chéo là nội dung
            keep = ~(((ang > 24) & (ang < 66)) | ((ang > 114) & (ang < 156)))                       # gạch chéo 45° là hoa văn, không phải tường
            S, tk = S[keep], tk[keep]
        if not len(S):
            continue
        T = np.linspace(0.04, 0.96, 14)
        X, Y = S[:, :1] + (S[:, 2:3] - S[:, :1]) * T, S[:, 1:2] + (S[:, 3:4] - S[:, 1:2]) * T

        turn = np.round(_angle(S) / 15).astype(int) % 12

        def still(dx=0.0, dy=0.0, flip=1):
            """Mẫu còn ở bản kia: gần đó có nét cùng hướng; hoặc mực phủ gần kín cả đoạn (nét đó được vẽ bằng mảng tô, chữ). Lưới gạch chéo cắt ngang chỉ phủ từng quãng."""
            i, j = (Y + dy).astype(int), (flip * X + dx).astype(int)
            ok = (i >= 0) & (j >= 0) & (i < way.shape[1]) & (j < way.shape[2])
            same = np.where(ok, way[(turn if flip > 0 else -turn % 12)[:, None], i.clip(0, way.shape[1] - 1), j.clip(0, way.shape[2] - 1)], 0) > 0
            return (hit((other[1], other[2]), dx, dy, flip).mean(1) >= 0.9)[:, None] | same & hit((other[0], other[2]), dx, dy, flip)

        def hit(mask, dx=0.0, dy=0.0, flip=1):
            m, z = mask
            i, j = ((Y + dy) * z).astype(int), ((flip * X + dx) * z).astype(int)
            ok = (i >= 0) & (j >= 0) & (i < m.shape[0]) & (j < m.shape[1])
            return np.where(ok, m[i.clip(0, m.shape[0] - 1), j.clip(0, m.shape[1] - 1)], 0) > 0
        seen = hit((own[1], own[2])).mean(1) > 0.5                                                 # bị mảng trắng che thì không ai nhìn thấy
        there = still()
        for dx, dy, *_ in blocks:
            there |= still(sign * dx, sign * dy)
        for mx, my, _ in mirrors:                                      # tổng hoành độ đo từ tâm chữ nên lệch vài pt: dò quanh đó, lấy chỗ khớp nhiều nét nhất
            tall = np.abs(S[:, 2] - S[:, 0]) < 1
            there |= max((still(mx + e, sign * (my + f), -1) for e in range(-12, 13, 2) for f in (-4, -2, 0, 2, 4)), key=lambda q: int((q[tall].mean(1) > 0.8).sum()))
        off = np.zeros((len(S), 2))
        for dx, dy, r in sh:
            r = r if side == "old" else [v + (dx, dy)[k % 2] for k, v in enumerate(r)]
            mx, my = (S[:, 0] + S[:, 2]) / 2, (S[:, 1] + S[:, 3]) / 2
            inn = (mx > r[0] - 9) & (mx < r[2] + 9) & (my > r[1] - 9) & (my < r[3] + 9)
            there[inn] = still(sign * dx, sign * dy)[inn]
            off[inn] = dx, dy
        miss = seen & ((~there).mean(1) >= SEG_KEEP)

        def runs_on(mask, dx, dy, a, b):
            """Trên đường kéo dài của đoạn, quãng từ a tới b lần chiều dài, có nét cùng hướng ở ít nhất ba phần mười."""
            u = np.linspace(a, b, 16)
            i, j = (S[:, 1:2] + (S[:, 3:4] - S[:, 1:2]) * u + dy[:, None]).astype(int), (S[:, :1] + (S[:, 2:3] - S[:, :1]) * u + dx[:, None]).astype(int)
            ok = (i >= 0) & (j >= 0) & (i < mask.shape[1]) & (j < mask.shape[2])
            return (np.where(ok, mask[turn[:, None], i.clip(0, mask.shape[1] - 1), j.clip(0, mask.shape[2] - 1)], 0) > 0).mean(1) >= 0.3
        zero = np.zeros(len(S))
        dash = np.hypot(S[:, 2] - S[:, 0], S[:, 3] - S[:, 1]) < 45      # nét đứt lệch pha: hai đầu đều nối tiếp cùng một đường, ở cả hai bản
        for a, b in ((-1.6, -0.15), (1.15, 2.6)):
            dash &= runs_on(mine, zero, zero, a, b) & runs_on(way, sign * off[:, 0], sign * off[:, 1], a, b)
        miss &= ~dash
        if side == "old":
            S = S + off[:, [0, 1, 0, 1]]
        found += [(side, *s, *o, bool(t)) for s, o, t in zip(S[miss], off[miss], tk[miss])]
    if not found:
        return []
    w, h = int(pn.rect.width * zoom[1] // 7) + 3, int(pn.rect.height * zoom[1] // 7) + 3
    grid = np.zeros((h, w), np.uint8)
    for _, a, b, c, d, *_ in found:
        cv2.line(grid, (int(a // 7), int(b // 7)), (int(c // 7), int(d // 7)), 1, 1)
    _, comp = cv2.connectedComponents(cv2.dilate(grid, np.ones((3, 3), np.uint8)), connectivity=8)
    parts = defaultdict(list)
    for s in found:
        mx, my = (s[1] + s[3]) / 2, (s[2] + s[4]) / 2
        parts[int(comp[min(int(s[2] // 7), h - 1), min(int(s[1] // 7), w - 1)]), int(mx // 420), int(my // 420), s[5], s[6]].append(s)      # nét chạy vòng cả nhà thì chia theo ô để mây không phủ kín tờ
    out = []
    for (*_, dx, dy), v in parts.items():
        ln = {k: sum(math.hypot(s[3] - s[1], s[4] - s[2]) for s in v if s[0] == k) for k in ("old", "new")}
        if ln["old"] + ln["new"] < GEO_MIN:
            continue
        xs, ys = [q for s in v for q in (s[1], s[3])], [q for s in v for q in (s[2], s[4])]
        if any(b[0] - 12 < min(xs) and b[1] - 12 < min(ys) and max(xs) < b[2] + 12 and max(ys) < b[3] + 12 for b in nudged):      # khung, gạch chân của nhãn nhích theo chữ
            continue
        dg = {k: sum(math.hypot(s[3] - s[1], s[4] - s[2]) for s in v if s[0] == k and min(abs(s[3] - s[1]), abs(s[4] - s[2])) > 0.4 * max(abs(s[3] - s[1]), abs(s[4] - s[2]))) for k in ("old", "new")}
        way, bits = {k: [0.0, 0.0, 0.0] for k in ln}, {}
        for s in v:
            a, b = abs(s[3] - s[1]), abs(s[4] - s[2])
            way[s[0]][0 if b < 0.1 * a else 1 if a < 0.1 * b else 2] += math.hypot(a, b) / zoom[s[0] == "new"]       # chiều dài thật trên giấy, để ghi vào mô tả
            q = [min(s[1], s[3]), min(s[2], s[4]), max(s[1], s[3]), max(s[2], s[4])]
            cell = (int((q[0] + q[2]) // 280), int((q[1] + q[3]) // 280)) if max(a, b) < 140 else id(s)
            bits[cell] = _join(bits[cell], q) if cell in bits else q
        out.append({"kind": "net", "way_old": way["old"], "way_new": way["new"], "bits": [*bits.values()], "hatch_old": round(dg["old"], 1), "hatch_new": round(dg["new"], 1), "box": [min(xs), min(ys), max(xs), max(ys)], "len_old": round(ln["old"], 1), "len_new": round(ln["new"], 1), "n": len(v), "n_old": sum(s[0] == "old" for s in v), "n_new": sum(s[0] == "new" for s in v), "shift": (float(dx), float(dy)),
                    "segs_old": [[round(float(q), 1) for q in s[1:5]] for s in v if s[0] == "old" and not s[7]], "segs_new": [[round(float(q), 1) for q in s[1:5]] for s in v if s[0] == "new" and not s[7]],      # toạ độ bản mới, để gọi tên việc
                    "tk_old": sum(s[0] == "old" and s[7] for s in v), "tk_new": sum(s[0] == "new" and s[7] for s in v)})                                                      # nét thuộc dấu điều chỉnh của thiết kế, không mô tả
    return out


# ------------------------------------------------------------------ 4. gom điểm, đánh số

def sheet_topic(title: str) -> int:
    from .numbering import plain
    t = plain(title)
    for rx_, topic in ((r"CHONG THAM|WATERPROOF", 5), (r"\bWC\b|WC\d|VE SINH|LOCKER|TOILET|THANG|STAIR|LIFT", 3), (r"DINH VI CUA|\bCUA\b|DOOR|VACH KINH", 4),
                       (r"HOAN THIEN|\bTRAN\b|CEILING|FINISH|CAU TAO|LAT GACH", 2)):
        if re.search(rx_, t):
            return topic
    return 1


_BUILD = re.compile(r"TRÁT|TƯỜNG|VÁCH NGĂN|THẠCH CAO|TRẦN|LÁT|ỐP|GẠCH|VỮA|CÁCH NHIỆT|CÁCH ÂM|BÊ TÔNG|KÍNH|NHÔM|THÉP|INOX", re.I)


def topic_of(ch: dict, base: int) -> int:
    if base in (3, 5):
        return base
    if ch["kind"] in ("cua", "vach"):
        return 4
    if ch["kind"] in ("cau_tao", "hoan_thien") or ch["kind"] == "ghi_chu" and _BUILD.search(ch["old"] + ch["new"]):
        return 2
    return base


def points(changes: list, geo: list, w: float, h: float, base: int, ax: tuple, short: str, vs: list = (), dims: list = (), vo: list | None = None, ctx: dict | None = None) -> tuple:
    """`ctx` (xem `_describe_net`): tỉ lệ từng hình, vật hai bên, mây điều chỉnh của thiết kế — có nó thì mỗi điểm chỉ có nét được gọi tên việc, kích thước thật và vị trí."""
    def strip_of_dims(g):                                             # chuỗi kích thước dời chỗ: dải mỏng có từ ba con số
        b = g["box"]
        a, z = sorted((b[2] - b[0], b[3] - b[1]))
        n = sum(b[0] - 8 < x < b[2] + 8 and b[1] - 8 < y < b[3] + 8 for x, y in dims) if a < 60 else 0
        return a < 18 and n >= 3 or z > 5 * a and n >= 8
    strips = [g for g in geo if strip_of_dims(g)]
    geo = [g for g in geo if not strip_of_dims(g)]
    items = [{**c, "box": _join(c["box"], c["box_old"]) if math.dist(_c(c["box"]), _c(c["box_old"])) < 60 else c["box"]} for c in changes] + geo
    for i in items:
        i["view"] = view_of(vs, i["box"])
    for grow in (1, 1.3, 1.7, 2.2, 2.8):                               # tờ dày đặc thì gom rộng dần cho tới khi còn đọc được
        big, small = _gather(items, 0.15 * w * grow, 0.2 * h * grow, 0.006 * w * grow, w)
        if len(big) <= POINTS_MAX:
            break
    big = _number(big, w, h, base, ax, short, vs, vs if vo is None else vo)
    for p in big:
        _split_cloud(p, 0.025 * w * h)
    small += [{"box": list(g["box"]), "items": [g], "table": False, "shift": g["shift"], "view": view_of(vs, g["box"]), "strip": True} for g in strips]
    small = _number(small, w, h, base, ax, short, vs, vs if vo is None else vo, "n")
    # Chỗ nhỏ không mang nội dung thiết kế (chỉ nét, dải kích thước vẽ lại, chữ dời chỗ) xếp sau và không khoanh mây: người soát đọc thay đổi thiết kế trước.
    hide = quiet_small()
    for g in small:
        g["quiet"] = hide and all(i["kind"] == "net" or i.get("move") or _stay(i) for i in g["items"])
    small = [g for g in small if not g["quiet"]] + [g for g in small if g["quiet"]]
    for n, g in enumerate(small, 1):
        g["no"], g["id"] = f"n{n}", f"{short}-n{n:02d}"
    if ctx is not None:
        for g in big + small:
            if all(i["kind"] == "net" for i in g["items"]):
                _describe_net(g, ctx)
            elif any(i["kind"] == "net" for i in g["items"]) and any(t.startswith("Hình vẽ") for t in g["old_lines"] + g["new_lines"]):
                _describe_mixed(g, ctx)
    return big, small


def _describe_mixed(g: dict, ctx: dict) -> None:
    """Điểm có cả chữ lẫn nét: dòng 'Hình vẽ: N nét … mm trên giấy' thay bằng mô tả thật của riêng phần nét (cùng luật với điểm chỉ có nét, bỏ phần vị trí vì điểm đã có)."""
    t = {**g, "items": [i for i in g["items"] if i["kind"] == "net"], "old_lines": [], "new_lines": [], "strip": False}
    _describe_net(t, ctx)
    cut = lambda s: s.split(" · ")[0]
    for side in ("old_lines", "new_lines"):
        g[side] = ["Nét vẽ: " + cut(t[side][0]) if line.startswith("Hình vẽ") else line for line in g[side]]
    g["net_what"] = t.get("what")


def _split_cloud(p: dict, area: float) -> None:
    """Mây phủ quá rộng thì khoanh từng cụm bên trong, cùng một số: `clouds` theo toạ độ bản mới, `clouds_old` theo bản cũ."""
    size = lambda b: (b[2] - b[0]) * (b[3] - b[1])
    if p["table"] or size(p["box"]) <= area:
        return
    pad, every = 6.0, [list(b) for i in p["items"] for b in i.get("bits") or [i["box"]]]
    while True:
        out: list = []
        for b in every:
            while True:
                hit = next((o for o in out if b[0] - pad < o[2] and o[0] - pad < b[2] and b[1] - pad < o[3] and o[1] - pad < b[3]), None)
                if hit is None:
                    break
                out.remove(hit)
                b = _join(b, hit)
            out.append(b)
        if len(out) <= 12:
            break
        pad *= 1.6
    if len(out) > 1:
        out.sort(key=size, reverse=True)
        p["clouds"] = [[round(v, 1) for v in b] for b in out]
        p["clouds_old"] = [[round(v - p["shift"][k % 2], 1) for k, v in enumerate(b)] for b in out]


def _beside(objs: list, box) -> str:
    """Vật có tên đứng gần nhất, để nói nét vẽ đổi ở đâu."""
    gap = lambda b: math.hypot(max(b[0] - box[2], box[0] - b[2], 0), max(b[1] - box[3], box[1] - b[3], 0))
    lead = {"phong": "phòng ", "cua": "cửa ", "vach": "vách ", "chi_tiet": "ký hiệu chi tiết "}
    near = min((o for o in objs if o["kind"] in lead), key=lambda o: gap(o["box"]), default=None)
    if near is None or gap(near["box"]) > 120:
        return ""
    return lead[near["kind"]] + (f"{near['key']} {near['name']}".strip() if near["kind"] == "phong" else near["val"])


def _strokes(its: list, side: str) -> str:
    """'nét đứng, tổng 56 mm trên giấy': hướng và chiều dài của các nét chỉ có ở một bản."""
    way = [sum(i.get(f"way_{side}", (0, 0, 0))[k] for i in its) for k in range(3)]
    if not sum(way):
        return ""
    k = max(range(3), key=way.__getitem__)
    return f"{('ngang', 'đứng', 'chéo')[k] if way[k] > 0.8 * sum(way) else 'nhiều hướng'}, tổng {max(1, round(sum(way) * 25.4 / 72))} mm trên giấy"


def _dedupe(segs: list) -> list:
    """Nét đậm trong PDF hay là nhiều nét mảnh chồng lên nhau (đo được một nét 26 pt vẽ 33 lần trong hộp cao 0,1 pt): gộp các đoạn cùng đường mà chồng hoặc nối nhau thành một đoạn."""
    rows = defaultdict(list)
    for x0, y0, x1, y1 in segs:
        dx, dy = x1 - x0, y1 - y0
        if math.hypot(dx, dy) < 1e-6:
            continue
        a = math.atan2(dy, dx) % math.pi
        a = 0.0 if a > math.pi - 0.01 else a
        ux, uy = math.cos(a), math.sin(a)
        off = -uy * x0 + ux * y0
        t0, t1 = sorted((ux * x0 + uy * y0, ux * x1 + uy * y1))
        rows[round(math.degrees(a)), round(off / 0.6)].append((t0, t1, ux, uy, off))
    out = []
    for v in rows.values():
        v.sort()
        cur = list(v[0])
        for t0, t1, ux, uy, off in v[1:]:
            if t0 <= cur[1] + 0.6:
                cur[1] = max(cur[1], t1)
            else:
                out.append(cur)
                cur = [t0, t1, ux, uy, off]
        out.append(cur)
    return [[round(ux * t0 - uy * off, 1), round(uy * t0 + ux * off, 1), round(ux * t1 - uy * off, 1), round(uy * t1 + ux * off, 1)] for t0, t1, ux, uy, off in out]


def _same_shape(old: list, new: list, tol: float = 1.5, least: int = 3):
    """Tập nét cũ trùng tập nét mới sau MỘT phép tịnh tiến: từng nét cũ có đúng một nét mới cùng hai đầu (sai `tol` pt), không thừa, không thiếu. Trả (dx, dy) hay None.
    Cần từ `least` nét và ít nhất hai hướng: vài đoạn song song dời đi (một bức tường đẩy sang) không đủ để gọi là hình dời chỗ."""
    if len(old) != len(new) or not least <= len(old) <= 120:         # nhóm quá lớn (hatch, lưới) không phải một hình dời chỗ; phép so cũng bậc ba theo số nét
        return None
    if len({round(math.degrees(math.atan2(s[3] - s[1], s[2] - s[0])) % 180 / 10) % 18 for s in old}) < 2:
        return None
    same = lambda s, n, dx, dy: max(abs(n[0] - s[0] - dx), abs(n[1] - s[1] - dy), abs(n[2] - s[2] - dx), abs(n[3] - s[3] - dy)) <= tol or max(abs(n[2] - s[0] - dx), abs(n[3] - s[1] - dy), abs(n[0] - s[2] - dx), abs(n[1] - s[3] - dy)) <= tol
    a = max(old, key=lambda s: math.hypot(s[2] - s[0], s[3] - s[1]))
    for b in new:
        for p in (b, (b[2], b[3], b[0], b[1])):
            dx, dy = p[0] - a[0], p[1] - a[1]
            if math.hypot(dx, dy) < 2 or not same(a, p, dx, dy):
                continue
            used = set()
            for s in old:
                hit = next((j for j, n in enumerate(new) if j not in used and same(s, n, dx, dy)), None)
                if hit is None:
                    break
                used.add(hit)
            else:
                return round(dx, 1), round(dy, 1)
    return None


def _series(segs: list) -> set:
    """Chỉ số các nét thuộc một mảng từ 4 HÀNG nét song song cách đều (hatch ngang của lớp tường cắt, lan can, bậc thang, hoa văn): cùng hướng (±2°), các nét cùng khoảng cách
    tới gốc là một hàng, hàng kề nhau chồng lên nhau theo chiều dài và khe lệch dưới 15 %."""
    by = defaultdict(list)
    for i, s in enumerate(segs):
        dx, dy = s[2] - s[0], s[3] - s[1]
        if math.hypot(dx, dy) < 4:
            continue
        a = math.atan2(dy, dx) % math.pi
        ux, uy = math.cos(a), math.sin(a)
        by[round(math.degrees(a) / 2) % 90].append((-uy * s[0] + ux * s[1], sorted((ux * s[0] + uy * s[1], ux * s[2] + uy * s[3])), i))
    out = set()
    for v in by.values():
        v.sort()
        rows: list = []                                                  # [offset, [(t0, t1)], [chỉ số]]
        for off, t, i in v:
            if rows and off - rows[-1][0] < 0.5:
                rows[-1][1].append(t)
                rows[-1][2].append(i)
            else:
                rows.append([off, [t], [i]])
        meets = lambda A, B: any(min(a[1], b[1]) - max(a[0], b[0]) >= 4 for a in A for b in B)
        k = 0
        while k < len(rows):
            run = [rows[k]]
            while k + len(run) < len(rows):                            # hàng kề: khe dưới 3 pt (mảng tô kín, không cần đều) hoặc khe đều như hàng trước (dãy cách đều)
                nxt, prev = rows[k + len(run)], run[-1]
                gap = nxt[0] - prev[0]
                if not 0.5 <= gap <= 60 or not meets(nxt[1], prev[1]) or (gap > 3 and len(run) > 1 and abs(gap - (run[-1][0] - run[-2][0])) > 0.15 * gap):
                    break
                run.append(nxt)
            gaps = sorted(b[0] - a[0] for a, b in zip(run, run[1:]))
            if len(run) >= 8 and gaps[len(gaps) // 2] <= 3 or len(run) >= 4 and gaps and gaps[-1] - gaps[0] <= 0.3 * gaps[len(gaps) // 2]:
                out |= {i for r in run for i in r[2]}
            k += len(run) - 1 if len(run) >= 4 else 1
    return out


def _walls(segs: list, mm) -> dict | None:
    """Cặp nét song song cách nhau một bề dày tường (`arch.wall_mm`, mm thật) và chồng lên nhau theo chiều dài; mỗi nét vào tối đa một cặp; nét trong dãy cách đều (`_series`) không tính.
    {"mm": bề dày trung vị, "len": tổng dài (pt), "pairs": n} hay None."""
    lo, hi = arch_cfg("wall_mm", (50, 600))
    grid = _series(segs)
    S = sorted((s for i, s in enumerate(segs) if i not in grid), key=lambda s: -math.hypot(s[2] - s[0], s[3] - s[1]))
    used, thick, tot = set(), [], 0.0
    for i, a in enumerate(S):
        la = math.hypot(a[2] - a[0], a[3] - a[1])
        if i in used or la < 4:
            continue
        ux, uy = (a[2] - a[0]) / la, (a[3] - a[1]) / la
        best = None
        for j in range(i + 1, len(S)):
            b = S[j]
            lb = math.hypot(b[2] - b[0], b[3] - b[1])
            if j in used or lb < 4 or abs(ux * (b[2] - b[0]) + uy * (b[3] - b[1])) / lb < math.cos(math.radians(2)):
                continue
            d = abs(-uy * (b[0] - a[0]) + ux * (b[1] - a[1]))
            if not lo <= mm(d) <= hi:
                continue
            t = sorted((ux * (b[0] - a[0]) + uy * (b[1] - a[1]), ux * (b[2] - a[0]) + uy * (b[3] - a[1])))
            over = min(la, t[1]) - max(0.0, t[0])
            if over >= max(6.0, 0.5 * min(la, lb)) and (best is None or over > best[0]):
                best = (over, j, d)
        if best:
            used |= {i, best[1]}
            tot += best[0]
            thick.append(best[2])
    return {"mm": mm(sorted(thick)[len(thick) // 2]), "len": tot, "pairs": len(thick)} if thick else None


def _leaders(segs: list, notes: list) -> tuple:
    """(tổng dài các đường dóng, tổng dài mọi nét, ghi chú được dóng nhiều nhất). Đường dóng = một đầu chạm khung ghi chú (sai 5 pt, nới 16 pt hai bên cho gạch ngang ngắn trước chữ),
    đầu kia đi ra xa khung từ 15 pt; nét chạy dọc theo chữ hay nằm gọn cạnh chữ không phải đường dóng."""
    hit, total, who = 0.0, 0.0, Counter()
    for s in segs:
        L = math.hypot(s[2] - s[0], s[3] - s[1])
        total += L
        ends = ((s[0], s[1]), (s[2], s[3]))
        for t, b in notes:
            on = [b[0] - 16 <= x <= b[2] + 16 and b[1] - 5 <= y <= b[3] + 5 for x, y in ends]
            if on[0] != on[1]:
                fx, fy = ends[on.index(False)]
                if math.hypot(max(b[0] - fx, fx - b[2], 0), max(b[1] - fy, fy - b[3], 0)) >= 15:
                    hit += L
                    who[t] += L
                    break
    return hit, total, (who.most_common(1)[0][0] if who else "")


def _size_vi(pt: float, den: int, why: str = "tỉ lệ hình chưa đọc được") -> str:
    """Kích thước thật từ chiều dài trên giấy và mẫu số tỉ lệ của hình: '≈ 8,9 m thật'; không có tỉ lệ thì nói rõ là mm trên giấy và vì sao."""
    if not den:
        return f"{max(1, round(pt * PT_MM))} mm trên giấy ({why})"
    v = pt * PT_MM * den
    return (f"≈ {v / 1000:.1f} m thật" if v >= 1000 else f"≈ {max(10, round(v / 10) * 10)} mm thật").replace(".", ",")


def _where(g: dict, ctx: dict) -> str:
    """Vị trí theo thứ người đọc bản vẽ dùng: tên hình, trục, rồi phòng / cửa / vách / ký hiệu gần nhất, không có thì ghi chú gần nhất."""
    loc, view = g.get("loc") or "", g.get("view") or ""
    near = next((i["near"] for i in g["items"] if i.get("near")), "")
    if not near:
        box = g["box"]
        gap = lambda b: math.hypot(max(b[0] - box[2], box[0] - b[2], 0), max(b[1] - box[3], box[1] - b[3], 0))
        note = min((o for o in ctx["objs"]["new"] if o["kind"] == "ghi_chu"), key=lambda o: gap(o["box"]), default=None)
        if note is not None and gap(note["box"]) <= 80:
            near = "cạnh ghi chú “" + (note["val"][:40] + ("…" if len(note["val"]) > 40 else "")) + "”"
    return " · ".join(q for q in (view if view and view not in loc else "", loc, near) if q)


def _cloud_at(ctx: dict, g: dict) -> dict | None:
    """Mây điều chỉnh của thiết kế bao quanh tâm điểm: lấy mây nhỏ nhất ở bản mới; `both` khi chỗ cũ cũng nằm trong một mây của bản cũ (mây có từ lần phát hành trước).
    Mây trùm cả hình (`whole`, từ 25 % vùng vẽ) chỉ ghi một lần ở đầu tờ, không lặp ở từng điểm."""
    inside = lambda clouds, box: [c for c in clouds if c["box"][0] <= (box[0] + box[2]) / 2 <= c["box"][2] and c["box"][1] <= (box[1] + box[3]) / 2 <= c["box"][3]]
    new = inside(ctx["clouds"]["new"], g["box"])
    if not new:
        return None
    c = min(new, key=lambda c: (bool(c.get("whole")), (c["box"][2] - c["box"][0]) * (c["box"][3] - c["box"][1])))
    return {"no": c["no"], "box": c["box"], "both": bool(inside(ctx["clouds"]["old"], g["box_old"])), **({"whole": True} if c.get("whole") else {})}


def _cross(S: list) -> tuple | None:
    """Dấu chéo của ô trống, lỗ mở: hai đường chéo ngược chiều (mỗi đường có thể là nét đứt, gom theo đường thẳng), dài gần bằng nhau (lệch ≤ 25 %), tâm trùng nhau (≤ 15 % chiều dài).
    Trả (rộng, cao) pt của ô, không có thì None."""
    lines = defaultdict(list)
    for x in S:
        a = math.degrees(math.atan2(x[3] - x[1], x[2] - x[0])) % 180
        if 12 < a < 78 or 102 < a < 168:
            n = (-math.sin(math.radians(a)), math.cos(math.radians(a)))
            lines[(round(a / 4), round((x[0] * n[0] + x[1] * n[1]) / 3))].append(x)
    got = []
    for (a4, _), v in lines.items():
        xs, ys = [q for x in v for q in (x[0], x[2])], [q for x in v for q in (x[1], x[3])]
        span = math.hypot(max(xs) - min(xs), max(ys) - min(ys))
        if span >= 20 and sum(math.hypot(x[2] - x[0], x[3] - x[1]) for x in v) >= 0.3 * span:
            got.append((a4 * 4 < 90, (min(xs), min(ys), max(xs), max(ys)), span))
    for i, a in enumerate(got):
        for b in got[i + 1:]:
            if a[0] != b[0] and abs(a[2] - b[2]) <= 0.25 * max(a[2], b[2]) and math.dist(_c(a[1]), _c(b[1])) <= 0.15 * max(a[2], b[2]):
                return max(a[1][2], b[1][2]) - min(a[1][0], b[1][0]), max(a[1][3], b[1][3]) - min(a[1][1], b[1][1])
    return None


def repeats(sheets: list) -> int:
    """Cùng một thay đổi chỉ có nét lặp ở nhiều tờ (một đường ranh bị bỏ ở mọi mặt bằng): điểm mang `same_as` = các tờ khác có điểm cùng việc, cùng nhãn, cùng chỗ theo trục. Trả số điểm được gắn."""
    key = lambda p: (p.get("what"), re.sub(r"^△\d* · ", "", p.get("say") or ""), (re.search(r"trục [^·]+", p.get("where") or "") or [""])[0].strip())
    at = defaultdict(list)
    for s in sheets:
        for p in s.get("points") or ():
            p.pop("same_as", None)
            if p.get("type") == "net" and p.get("what") in ("duong_dai", "dau_cheo", "tuong", "net") and key(p)[1] and key(p)[2]:
                at[key(p)].append((s["short"], p))
    n = 0
    for rows in at.values():
        shorts = sorted({a for a, _ in rows})
        if len(shorts) >= 2:
            for a, p in rows:
                p["same_as"] = [x for x in shorts if x != a]
                n += 1
    return n


def _describe_net(g: dict, ctx: dict) -> None:
    """Điểm chỉ có nét: gọi tên VIỆC (`what`), kích thước THẬT theo tỉ lệ của hình, vị trí người đọc bản vẽ dùng, và mây điều chỉnh của thiết kế nếu điểm nằm trong đó.
    Luật theo thứ tự: dải kích thước → hình dời chỗ nguyên dạng (không khoanh) → đường dóng của ghi chú → mảng gạch chéo ở tờ hoàn thiện, chống thấm → cặp nét song song dạng tường → nét thẳng.
    `say` / `say_old`: một dòng ngắn đặt cạnh mây; chi tiết nằm ở `old_lines` / `new_lines` và bảng."""
    its = g["items"]
    old, new = _dedupe([s for i in its for s in i.get("segs_old", ())]), _dedupe([s for i in its for s in i.get("segs_new", ())])
    L = lambda S: sum(math.hypot(s[2] - s[0], s[3] - s[1]) for s in S)
    lo, ln = L(old), L(new)
    view, (cx, cy), ab = g.get("view") or "", _c(g["box"]), ctx.get("ax_box")
    in_ax = bool(ab) and ab[0] - 0.04 * (ab[2] - ab[0]) <= cx <= ab[2] + 0.04 * (ab[2] - ab[0]) and ab[1] - 0.04 * (ab[3] - ab[1]) <= cy <= ab[3] + 0.04 * (ab[3] - ab[1])
    if view and ctx["scales"].get(view):                               # hình có tên và dòng tỉ lệ
        den, why = ctx["scales"][view], ""
    elif in_ax:                                                        # trong vùng lưới trục của mặt bằng
        den, why = ctx.get("scale_axes") or ctx.get("scale_sheet") or 0, "tỉ lệ hình chưa đọc được"
    elif not ab and ctx.get("scale_sheet") and view_of(ctx["vs"], g["box"], True):
        den, why = ctx["scale_sheet"], ""
    else:
        den, why = 0, "ngoài hình vẽ có tỉ lệ" if ab or ctx["scales"] else "tỉ lệ hình chưa đọc được"
    mm = lambda pt: pt * PT_MM * den
    size = lambda pt: _size_vi(pt, den, why)
    where = _where(g, ctx)
    cl = _cloud_at(ctx, g)
    g.update(scale=den, where=where, cloud_tk=cl, geo_old=old[:80], geo_new=new[:80], n_old=len(old), n_new=len(new))
    tag_cl = cl and not cl.get("whole")
    why_tk = (ctx.get("legend") or {}).get(cl.get("no")) if cl else ""      # bảng điều chỉnh của thiết kế nói lần này sửa gì: đây là tên việc do chính thiết kế ghi
    g["tk_note"] = why_tk or ""
    head = f"Thiết kế khoanh mây điều chỉnh{' lần ' + str(cl['no']) if cl and cl.get('no') else ''}{' (mây có ở cả hai bản)' if cl and cl.get('both') else ''}{' — bảng điều chỉnh ghi: “' + why_tk + '”' if why_tk else ''}. " if tag_cl else ""
    pre = (f"△{cl['no']} · " if cl.get("no") else "△ · ") if tag_cl else ""
    tail = f" · {where}" if where else ""
    way = lambda S: ("ngang", "đứng", "chéo", "nhiều hướng")[_way(S)]
    if g.get("strip"):
        g.update(what="dai_kich_thuoc", say=pre + "dải kích thước vẽ lại", say_old=pre + "dải kích thước")
        return
    tk = sum(i.get("tk_old", 0) + i.get("tk_new", 0) for i in its)
    if tk and not old and not new:                                     # chỉ có nét của tam giác, mây điều chỉnh: dấu của thiết kế, không phải thay đổi hình học
        g.update(what="dau_tk", quiet=True, cloud=False, say="dấu điều chỉnh của thiết kế", say_old="dấu điều chỉnh của thiết kế")
        g["old_lines"] = [head + f"Dấu điều chỉnh của thiết kế (tam giác, mây): {tk} nét, không tính là thay đổi; không khoanh{tail}"]
        g["new_lines"] = [head + f"Dấu điều chỉnh của thiết kế (tam giác, mây): {tk} nét, không tính là thay đổi; không khoanh{tail}"]
        return
    mv = _same_shape(old, new, float(arch_cfg("moved", {}).get("tol_pt", 1.5)), int(arch_cfg("moved", {}).get("segs_min", 3)))
    if mv:
        d = math.hypot(*mv)
        dir_ = "ngang" if abs(mv[1]) < 0.2 * abs(mv[0]) else "đứng" if abs(mv[0]) < 0.2 * abs(mv[1]) else "chéo"
        g.update(what="doi_cho", quiet=True, cloud=False, move=[*mv], say=pre + f"dời {size(d).split(' (')[0].replace(' thật', '')} {dir_}", say_old=pre + "chỗ cũ, hình không đổi")
        g["old_lines"] = [head + f"Hình dời chỗ nguyên dạng ({len(old)} nét, không thừa không thiếu): chỗ cũ{tail}"]
        g["new_lines"] = [head + f"Dời {size(d)}" + (f" ({max(1, round(d * PT_MM))} mm trên giấy)" if den else "") + f" theo phương {dir_}; không khoanh vì hình không đổi{tail}"]
        return
    notes = [(o["val"], o["box"]) for o in ctx["objs"]["new"] if o["kind"] == "ghi_chu"]
    hit_n, _, who_n = _leaders(new, notes)
    hit_o, _, who_o = _leaders(old, [(o["val"], o["box"]) for o in ctx["objs"]["old"] if o["kind"] == "ghi_chu"])
    if lo + ln > 0 and len(old) + len(new) <= 8 and hit_o + hit_n >= 0.6 * (lo + ln) and (who_n or who_o):
        who = (who_n or who_o)[:40]
        g.update(what="duong_dong", say=pre + f"dóng ghi chú {who[:22]}", say_old=pre + f"dóng cũ: {who[:22]}", note_of=who_n or who_o)
        g["old_lines"] = [head + (f"Đường dóng của ghi chú “{who}”: {len(old)} nét ({size(lo)}) ở đây không còn{tail}" if old else f"Chưa có đường dóng này{tail}")]
        g["new_lines"] = [head + (f"Đường dóng của ghi chú “{who}” vẽ lại hoặc chỉ sang chỗ khác: {len(new)} nét ({size(ln)}){tail}" if new else f"Đường dóng cũ của ghi chú “{who}” không còn{tail}")]
        return
    do, dn = sum(i.get("hatch_old", 0) for i in its), sum(i.get("hatch_new", 0) for i in its)
    if ctx.get("wet") and max(do, dn) > 120 and max(do, dn) > 3 * min(do, dn):
        area = sum((b[2] - b[0]) * (b[3] - b[1]) for i in its for b in (i.get("bits") or [i["box"]]))
        m2 = f" ≈ {area * PT_MM * PT_MM * den * den / 1e6:.1f} m² thật".replace(".", ",") if den else f" ({max(1, round(area * PT_MM * PT_MM / 100))} cm² trên giấy, tỉ lệ hình chưa đọc được)"
        add = dn > do
        g.update(what="gach_cheo", say=pre + ("thêm" if add else "bỏ") + " gạch chéo" + (m2.split(" thật")[0].replace(" ≈", " ≈") if den else ""), say_old=pre + ("chưa có gạch chéo" if add else "có gạch chéo"))
        g["old_lines"] = [head + ("Mảng gạch chéo chống thấm: chưa có" if add else f"Mảng gạch chéo chống thấm: CÓ{m2}") + tail]
        g["new_lines"] = [head + (f"Mảng gạch chéo chống thấm: THÊM{m2}" if add else "Mảng gạch chéo chống thấm: ĐÃ BỎ") + tail]
        return
    w_n, w_o = (_walls(new, mm) if den and new else None), (_walls(old, mm) if den and old else None)
    s_n, s_o = _series(new), _series(old)
    ser = lambda S, idx: sum(math.hypot(S[i][2] - S[i][0], S[i][3] - S[i][1]) for i in idx)
    said = []
    for side, S, tot, wl, idx, verb in (("new", new, ln, w_n, s_n, "Thêm"), ("old", old, lo, w_o, s_o, "Bỏ")):
        if not S:
            said.append("")
            continue
        if ser(S, idx) >= 0.5 * tot:
            bx = [min(S[i][0], S[i][2]) for i in idx], [min(S[i][1], S[i][3]) for i in idx], [max(S[i][0], S[i][2]) for i in idx], [max(S[i][1], S[i][3]) for i in idx]
            bw, bh = max(bx[2]) - min(bx[0]), max(bx[3]) - min(bx[1])
            step = max(bw, bh) / max(1, len(idx) - 1) if _way([S[i] for i in idx]) in (0, 1) else 0
            dense = step and step <= 3
            said.append(f"{verb} mảng {len(idx)} nét {way([S[i] for i in idx])} song song " + ("tô kín (hatch)" if dense else "cách đều" + (f" ≈ {max(10, round(step * PT_MM * den / 10) * 10)} mm" if den and step else "") + " (lan can, bậc, hoa văn)") + f", rộng {size(bw)} × cao {size(bh)}")
        elif wl and wl["len"] >= 0.5 * tot / 2:
            said.append(f"{verb} nét đôi cách nhau ≈ {max(10, round(wl['mm'] / 10) * 10)} mm (dạng tường, vách, rãnh, bệ), dài {size(wl['len'])} ({wl['pairs']} cặp nét song song, {len(S)} nét)")
        else:
            said.append(f"{verb} {size(tot)} nét thẳng {way(S)} ({len(S)} nét)")
    grid = ser(new, s_n) >= 0.5 * ln and ln >= lo or ser(old, s_o) >= 0.5 * lo and lo > ln
    wall = not grid and ((w_n and w_n["len"] >= 0.25 * ln) or (w_o and w_o["len"] >= 0.25 * lo))
    g["what"] = "day" if grid else "tuong" if wall else "net"
    if grid:
        S_, idx_ = (new, s_n) if ln >= lo else (old, s_o)
        bw_, bh_ = max(max(S_[i][0], S_[i][2]) for i in idx_) - min(min(S_[i][0], S_[i][2]) for i in idx_), max(max(S_[i][1], S_[i][3]) for i in idx_) - min(min(S_[i][1], S_[i][3]) for i in idx_)
        dense_ = max(bw_, bh_) / max(1, len(idx_) - 1) <= 3
        g["say"] = pre + ("thêm" if ln >= lo else "bỏ") + (" mảng hatch " if dense_ else " dãy nét cách đều ") + size(bw_).split(" (")[0].replace(" thật", "").replace("≈ ", "") + "×" + size(bh_).split(" (")[0].replace(" thật", "").replace("≈ ", "")
        g["say_old"] = pre + ("chưa có mảng nét này" if ln >= lo else "mảng nét bị bỏ")
        g["old_lines"] = [head + (said[1] or "Chưa có các nét mới") + tail]
        g["new_lines"] = [head + (said[0] or "Các nét cũ không còn") + tail]
        return
    big = lambda a, b: a >= 0.3 * b
    short = lambda pt: size(pt).split(" (")[0].replace(" thật", "")
    twin = lambda wl: f"nét đôi {max(10, round(wl['mm'] / 10) * 10)} " if wl else "nét đôi "   # nhãn ngắn không gọi là "tường": cặp nét song song còn là rãnh, bệ, chi tiết cột (soi ảnh 25/12: 3 trên 8 không phải tường); bề dày thật để người đọc tự nhận
    named = ""                                                         # hai vật nhận được bằng hình trong nhóm nét thẳng: một đường rất dài chạy suốt hình, và dấu chéo của ô trống
    if g["what"] == "net":
        far = arch_cfg("long_line_m", 15.0)
        for k, (S, other, verb) in enumerate(((new, old, "Thêm"), (old, new, "Bỏ"))):
            top = max((math.hypot(x[2] - x[0], x[3] - x[1]) for x in S), default=0.0)
            if S and len(S) <= 2 and den and mm(top) / 1000 >= far and L(other) < 0.2 * L(S):
                g["what"], said[k] = "duong_dai", f"{verb} một đường thẳng dài {size(top)} chạy suốt hình (dạng đường ranh, đường cắt, khung nhìn; {len(S)} nét)"
                named = verb.lower() + " đường dài " + short(top)
                break
            x = _cross(S)
            if x and not _cross(other):
                g["what"], said[k] = "dau_cheo", f"{verb} dấu chéo ô trống, rộng {size(x[0])} × cao {size(x[1])} (ô có dấu chéo là lỗ mở hoặc ô trống; {len(S)} nét)"
                named = verb.lower() + " dấu chéo ô " + short(x[0]) + "×" + short(x[1]).replace("≈ ", "")
                break
    if new and (not old or ln > lo):
        g["say"] = pre + ("thêm " + twin(w_n) if wall else "thêm nét ") + (short(w_n["len"]) if wall and w_n else short(ln))
        g["say_old"] = pre + ("chưa có nét đôi này" if wall else "chưa có nét này")
    else:
        g["say"] = pre + ("bỏ " + twin(w_o) if wall else "bỏ nét ") + (short(w_o["len"]) if wall and w_o else short(lo))
        g["say_old"] = pre + ("nét đôi bị bỏ ở bản mới" if wall else "nét bị bỏ ở bản mới")
    if old and new and big(min(lo, ln), max(lo, ln)):
        g["say"] = pre + ("đổi " + twin(w_n or w_o).rstrip() + ", " if wall else "đổi nét, ") + short(max((w_n or {}).get("len", 0), (w_o or {}).get("len", 0)) if wall else max(lo, ln))
    if named:
        g["say"], g["say_old"] = pre + named, pre + ("chưa có ở bản cũ" if named.startswith("thêm") else "bị bỏ ở bản mới")
    lead = f" (có đường dóng của ghi chú “{(who_n or who_o)[:40]}”)" if (hit_n or hit_o) and (who_n or who_o) else ""
    g["old_lines"] = [head + (said[1] or "Chưa có các nét mới") + lead + tail]
    g["new_lines"] = [head + (said[0] or "Các nét cũ không còn") + lead + tail]


def _way(S: list) -> int:
    """0 ngang, 1 đứng, 2 chéo, 3 nhiều hướng — theo tổng chiều dài."""
    w = [0.0, 0.0, 0.0]
    for s in S:
        a, b = abs(s[2] - s[0]), abs(s[3] - s[1])
        w[0 if b < 0.1 * a else 1 if a < 0.1 * b else 2] += math.hypot(a, b)
    k = max(range(3), key=w.__getitem__)
    return k if w[k] > 0.8 * sum(w) else 3


def _place(ax: tuple, vs: list, box) -> str:
    at = locate(ax, box)
    return " · ".join(q for q in ("" if " / " in at else view_of(vs, box), f"trục {at}" if at else "") if q)


def _spot(box, w: float, h: float) -> str:
    """Vùng trên tờ, dùng khi quanh đó không có bóng trục lẫn tên hình (mặt đứng, mặt cắt cả tờ)."""
    x, y = _c(box)
    row, col = min(2, max(0, int(3 * y / h))), min(2, max(0, int(3 * x / w)))
    return "giữa tờ" if row == col == 1 else " ".join(q for q in (("phía trên", "", "phía dưới")[row], ("bên trái", "", "bên phải")[col]) if q) + " tờ"


def _gather(items: list, cap_w: float, cap_h: float, pad: float, w: float) -> tuple:
    groups = [{"box": list(i["box"]), "items": [i], "table": i["kind"] == "bang", "shift": i.get("shift", (0.0, 0.0)), "view": i["view"]} for i in sorted(items, key=lambda i: (ORDER.index(i["kind"]), i["box"][1], i["box"][0]))]
    changed = True
    while changed:
        changed, out = False, []
        for g in groups:
            for o in out:
                a, b = g["box"], o["box"]
                t = o if o["table"] else g
                if g["table"] != o["table"]:                           # chữ, nét nằm trong bảng thì thuộc về bảng
                    x, y = _c((g if t is o else o)["box"])
                    whole = t["box"][0] - 20 < x < t["box"][2] + 20 and t["box"][1] - 20 < y < t["box"][3] + 20
                else:
                    whole = g["table"]
                if not whole and (g["table"] != o["table"] or g["shift"] != o["shift"] or g["view"] and o["view"] and g["view"] != o["view"]):
                    continue
                if not whole and (a[0] - pad > b[2] or b[0] - pad > a[2] or a[1] - pad > b[3] or b[1] - pad > a[3]):
                    continue
                u = _join(a, b)
                inside = (u[2] - u[0]) * (u[3] - u[1]) <= 1.05 * max((q[2] - q[0]) * (q[3] - q[1]) for q in (a, b))
                if whole or inside or u[2] - u[0] <= cap_w and u[3] - u[1] <= cap_h:
                    o["box"], changed = u, True
                    o["items"] += g["items"]
                    o["table"], o["view"] = o["table"] or g["table"], o["view"] or g["view"]
                    break
            else:
                out.append(g)
        groups = out
    # điểm chỉ có vài kích thước hoặc vài nét lẻ, đứng một mình: gom về dòng "chi tiết nhỏ" của tờ, không khoanh mây riêng
    big, small = [], []
    for g in groups:
        ln = sum(i.get("len_old", 0) + i.get("len_new", 0) for i in g["items"])
        if all(i["kind"] in ("kich_thuoc", "net", "chu") or i.get("move") or i["kind"] == "truc" and not (i["old"] and i["new"]) for i in g["items"]) and sum(i["kind"] != "net" for i in g["items"]) < 3 and ln < 0.05 * w:
            small.append(g)
        else:
            big.append(g)
    return big, small


def _number(big: list, w: float, h: float, base: int, ax: tuple, short: str, vs: list, vo: list, pre: str = "") -> list:
    band = 0.11 * h
    big.sort(key=lambda g: (g["table"], int(g["box"][1] // band), g["box"][0]))
    for n, g in enumerate(big, 1):
        its = sorted(g["items"], key=lambda i: (ORDER.index(i["kind"]), i["box"][1], i["box"][0]))
        g["items"] = its
        cnt = Counter(topic_of(i, base) for i in its if i["kind"] != "net") or Counter([base])
        g["topics"] = sorted(cnt)
        g["topic"] = base if base in cnt else cnt.most_common(1)[0][0]
        g["no"], g["id"] = f"{pre}{n}" if pre else n, f"{short}-{pre}{n:02d}"
        g["loc"] = "" if g["table"] else _place(ax, vs, g["box"]) or _spot(g["box"], w, h)
        g["box_old"] = [round(v - g["shift"][k % 2], 1) for k, v in enumerate(g["box"])]
        g["loc_old"] = "" if g["table"] else _place(ax, vo, g["box_old"]) or _spot(g["box_old"], w, h)     # bên cũ gọi theo tên hình của bản cũ
        least = min(20.0, 0.3 * max(sum(i.get(k, 0) for i in its) for k in ("len_old", "len_new")))
        has_o = any(i.get("has_old") or _stay(i) or i.get("len_old", 0) > least for i in its)
        has_n = any(i.get("has_new") or _stay(i) or i.get("len_new", 0) > least for i in its)
        only_net = all(i["kind"] == "net" for i in its)
        g["type"] = "net" if only_net else "sua" if has_o and has_n else "bo" if has_o else "them"
        g["old_lines"], g["new_lines"] = (["Dải đường kích thước" + "".join(f" (bớt nét {q})" for q in [_strokes(its, "old")] if q)], ["Dải đường kích thước vẽ lại hoặc dời" + "".join(f" (thêm nét {q})" for q in [_strokes(its, "new")] if q)]) if g.get("strip", False) else _lines(its, base == 5)
        g["info_only"] = all(i["kind"] == "hoan_thien" and i.get("dropped") for i in its)
    return big


def _stay(i: dict) -> bool:
    """Chữ chỉ thấy ở một bên tại chỗ này, nhưng số chỗ ghi trên cả tờ không giảm (hoặc không tăng) theo chiều đó: dời chỗ, không phải bỏ hay thêm."""
    a, b = i.get("tot") or (0, 0)
    return bool(i["kind"] != "kich_thuoc" and a and b and (b >= a if i["old"] else a >= b))


def _lines(its: list, wet: bool = False) -> tuple[list, list]:
    """Ghi chú hai bên, cùng số dòng: thứ đổi thì dòng i bên cũ ứng với dòng i bên mới; thứ chỉ có một bên thì gom thành một dòng."""
    has_vi = any(i["kind"] == "ghi_chu" and _VI.search(i["old"] + i["new"]) for i in its)
    lead = {"cua": "Cửa ", "bang": "Bảng: ", "chi_tiet": "Xem ", "cau_tao": "Cấu tạo ", "hoan_thien": "Hoàn thiện ", "truc": "Trục, số hiệu "}
    pairs, gone, more, drop, slid = Counter(), Counter(), Counter(), [], []
    z_of = lambda i: "" if i.get("code") and i["kind"] == "hoan_thien" else lead.get(i["kind"], "")
    left, come, note = {}, {}, {}
    span = lambda i: f" (cả tờ {i['tot'][0]}→{i['tot'][1]})" if all(i.get("tot") or (0,)) else ""
    for i in its:
        if i["kind"] in ("kich_thuoc", "net") or i["kind"] == "ghi_chu" and has_vi and not _VI.search(i["old"] + i["new"]):      # dòng dịch tiếng Anh đi kèm thì thôi
            continue
        if i.get("move"):
            slid.append(z_of(i) + i["old"])
            continue
        if i.get("dropped"):
            drop.append(i["code"])
            continue
        z = z_of(i)
        if i["old"] and i["new"]:
            pairs[z + i["old"], z + i["new"]] += 1
        elif i["old"]:
            if _stay(i):
                left[z + i["old"]] = z + i["old"] + span(i)
            else:
                gone[z + i["old"]] += 1
                note[z + i["old"]] = span(i)
        elif _stay(i):
            come[z + i["new"]] = z + i["new"] + span(i)
        else:
            more[z + i["new"]] += 1
            note[z + i["new"]] = span(i)
    moved = [left.pop(t) for t in [t for t in left if t in come] if come.pop(t)]
    same = {_key(t) for t in gone} & {_key(t) for t in more}
    moved += [t for t in more if _key(t) in same]
    for d in (gone, more):
        for t in [t for t in d if _key(t) in same]:
            other = more if d is gone else gone
            rest = d[t] - sum(n for q, n in other.items() if _key(q) == _key(t))
            d[t] = rest if d is gone and rest > 0 else 0
    gone, more = +gone, +more
    mul = lambda t, n: t + (f" (×{n})" if n > 1 else "")
    a, b = [mul(o, n) for (o, _), n in pairs.items()], [mul(v, n) for (_, v), n in pairs.items()]
    some = lambda v: "; ".join(v[:15]) + (f" … (+{len(v) - 15})" if len(v) > 15 else "")
    if slid:
        a.append("Chỗ cũ của: " + some(slid)); b.append("Dời sang đây: " + some(slid))
    if moved:
        a.append("Dời chỗ: " + some(moved)); b.append("Vẫn còn, đứng chỗ khác")
    if left:
        a.append("Ghi ở đây: " + some([*left.values()])); b.append("Không ghi ở đây nữa, trên tờ vẫn còn")
    if come:
        a.append("Đã có trên tờ, chưa ghi ở đây"); b.append("Ghi thêm ở đây: " + some([*come.values()]))
    if drop:
        a.append("Có thẻ hoàn thiện: " + ", ".join(drop)); b.append("Gỡ thẻ hoàn thiện các phòng này")
    dims = [i for i in its if i["kind"] == "kich_thuoc"]
    cut = lambda v: ", ".join(v[:15]) + (f" … (+{len(v) - 15})" if len(v) > 15 else "")
    ch = [i for i in dims if i["old"] and i["new"]]
    if ch:
        a.append("Kích thước " + cut([i["old"] for i in ch])); b.append("Kích thước " + cut([i["new"] for i in ch]))
    o, n = [i["old"] for i in dims if not i["new"]], [i["new"] for i in dims if not i["old"]]
    both = [*(Counter(o) & Counter(n)).elements()]                    # cùng con số, đứng chỗ khác trong cùng một mây
    if both:
        a.append("Kích thước dời chỗ: " + cut(both)); b.append("Vẫn còn, đứng chỗ khác")
        o, n = ([*(Counter(x) - Counter(both)).elements()] for x in (o, n))
    if o or n:
        a.append(f"Bỏ kích thước {cut(o)}" if o else ""); b.append(f"Thêm kích thước {cut(n)}" if n else "")
    lo, ln = sum(i.get("len_old", 0) for i in its), sum(i.get("len_new", 0) for i in its)
    do, dn = sum(i.get("hatch_old", 0) for i in its), sum(i.get("hatch_new", 0) for i in its)
    G, M = [mul(t, n) + note.get(t, "") for t, n in gone.items()], [mul(t, n) + note.get(t, "") for t, n in more.items()]
    if wet and max(do, dn) > 120 and max(do, dn) > 3 * min(do, dn):
        a.append("Mảng gạch chéo chống thấm: CÓ" if do > dn else "Mảng gạch chéo chống thấm: chưa có"); b.append("Mảng gạch chéo chống thấm: ĐÃ BỎ" if do > dn else "Mảng gạch chéo chống thấm: THÊM")
    elif lo + ln > 0 and (not a and not G and not M or lo + ln > 280):
        few = min(40.0, 0.3 * max(lo, ln))
        no, nn = (sum(i.get(k, 0) for i in its) for k in ("n_old", "n_new"))
        at = next((f", gần {i['near']}" for i in sorted(its, key=lambda i: -i.get("len_old", 0) - i.get("len_new", 0)) if i.get("near")), "")
        a.append(f"Hình vẽ: {no} nét ở đây không còn ở bản mới ({_strokes(its, 'old')}{at})" if lo > few else "Hình vẽ: chưa có các nét mới"); b.append(f"Hình vẽ: thêm {nn} nét ({_strokes(its, 'new')}{at})" if ln > few else "Hình vẽ: các nét cũ không còn")
    for k in range(max(len(G), len(M))):                               # không có đôi: xếp cuối, đầu dòng nói rõ là bỏ hay thêm
        a.append("Bỏ: " + G[k] if k < len(G) else ""); b.append("Thêm: " + M[k] if k < len(M) else "")
    if a and not any(a):
        a[0] = "(chưa có)"
    if b and not any(b):
        b[0] = "(đã bỏ)"
    return a, b


# ------------------------------------------------------------------ 5. một cặp tờ

TEXT_PT = 10.9            # pt — chiều cao khung chữ giữa của một tờ in đúng khổ (đo 69 tờ: 10,5–11,5). Mọi ngưỡng pt ở tệp này đo ở cỡ đó


def zooms(io: list, in_: list, size_o: tuple, size_n: tuple) -> tuple:
    """(hệ số cho bản cũ, hệ số cho bản mới) đưa hai tờ về cỡ chữ chuẩn: A1 in ra A3 thì chữ còn một nửa, hệ số 2. Tờ in đúng khổ giữ nguyên 1.
    Hai bản in khác tỉ lệ (cũ A1, mới A3) thì lấy tỉ số khổ giấy hoặc tỉ số khổ chuẩn khớp với tỉ số cỡ chữ."""
    tall = [sorted(min(b[2] - b[0], b[3] - b[1]) for t, b in v if len(t) > 1) for v in (io, in_)]
    ho, hn = (v[len(v) // 2] if len(v) >= 20 else 0.0 for v in tall)
    if not (ho or hn):
        return 1.0, 1.0
    k = TEXT_PT / (hn or ho)
    k = 1.0 if 0.8 < k < 1.25 else min(max(k, 0.25), 4.0)
    r, ways = (hn / ho if ho and hn else 1.0), [size_n[i] / size_o[i] for i in (0, 1)]
    same = max(abs(w - 1) for w in ways) < 0.02                      # cùng khổ giấy thì cùng tỉ lệ in; cỡ chữ giữa lệch là do nội dung
    r = 1.0 if same else min((1.0, *ways, 0.5, 0.5 ** 0.5, 2 ** 0.5, 2.0), key=lambda q: abs(q / r - 1))
    return k * r, k


def _read(sha: str) -> tuple:
    page = extract.read_pdf(Path(""), sha=sha)["pages"][0]
    return [(it[0].strip(), it[1:5]) for it in page["items"] if it[5] in "ts" and it[0].strip()], page["w"], page["h"]


def bilingual(obj: list) -> list:
    """Ghi chú tiếng Việt và dòng tiếng Anh ngay dưới nó ghi hai số mm khác nhau."""
    mm = lambda t: sorted(set(re.findall(r"\d+(?=\s*mm\b)", t, re.I)))
    notes = [(o["val"], o["box"], mm(o["val"])) for o in obj if o["kind"] == "ghi_chu"]
    out = []
    for t, b, v in notes:
        if v and _VI.search(t):
            en = [(q[1] - b[3], e, u) for e, q, u in notes if u and not _VI.search(e) and -2 < q[1] - b[3] < 12 and q[0] < b[2] and b[0] < q[2]]
            if en and len(min(en)[2]) == len(v) and min(en)[2] != v:
                out.append([t, min(en)[1], [round(q, 1) for q in b]])      # phần tử thứ ba: chỗ đứng của dòng tiếng Việt
    return out[:20]


def short_no(key: str) -> str:
    return key.rsplit("-", 1)[-1] if re.search(r"\d", key.rsplit("-", 1)[-1]) else key


def _rev(r: dict | None) -> str:
    return "" if not r else " ".join(x for x in (f"Rev{int(r['rev']):02d}" if str(r["rev"]).isdigit() else str(r["rev"] or ""), str(r["issue_date"] or ""), f"· {r['file']}") if x)


def _one(job: str, roots: dict, pair: dict) -> dict:
    use_job(Path(job))
    from .pipeline import safe_name
    t0, key = time.perf_counter(), pair["key"]
    res = {"key": key, "short": short_no(key), "title": pair["title"], "status": pair["status"], "error": "", "points": [], "small": 0, "old_rev": _rev(pair["old"]), "new_rev": _rev(pair["new"])}
    try:
        side = {}
        raw = {s: _read(pair[s]["sha256"]) for s in ("old", "new") if pair[s]}
        a, b = raw.get("old") or raw["new"], raw.get("new") or raw["old"]
        zoom = dict(zip(("old", "new"), zooms(a[0], b[0], a[1:], b[1:])))
        res["zoom"] = [round(z, 4) for z in zoom.values()]              # khác 1: toạ độ mọi điểm tính trên tờ đã quy về cỡ chữ chuẩn, cũng là cỡ của PDF xuất ra
        for s in ("old", "new"):
            r, z = pair[s], zoom[s]
            if r:
                items, w, h = raw[s]
                strip = (r.get("strip_x0") or w) * z
                items, w, h = [(t, [v * z for v in q]) for t, q in items] if z != 1 else items, w * z, h * z
                obj = objects(items, strip)
                mark = {o["key"].split(" / ")[0] for o in obj if o["kind"] == "chi_tiet"}      # số trong bóng chi tiết không phải tên trục
                ax = axes([i for i in items if (i[1][0] + i[1][2]) / 2 < strip and i[0] not in mark], w, h)
                vsc = views(items, strip, True)
                side[s] = {"obj": obj, "w": w, "h": h, "items": items, "strip": strip, "ax": ax, "views": [v[:2] for v in vsc], "scales": {n: d for n, _, d in vsc if d}, "path": Path(roots[s]) / r["rel"]}
                res[f"objects_{s}"] = [{**{k: v for k, v in o.items() if k[0] != "_"}, "loc": locate(ax, o["box"])} for o in obj if o["kind"] in ("phong", "bang", "cua", "vach", "chi_tiet")]
                odd = [(t, b) for t, b in items if re.search(r"\?{2,}|\+\?|\bTBC\b|\bTBD\b|Redundant Room", t) and (b[0] + b[2]) / 2 < strip][:20]
                res[f"odd_{s}"] = [t for t, _ in odd]
                res[f"odd_at_{s}"] = {t: [round(v, 1) for v in b] for t, b in odd}      # chỗ đứng của chữ bỏ dở, để trang HTML phóng tới
                res[f"mixed_{s}"] = bilingual(obj)
        base = sheet_topic(pair["title"])
        res["topic"] = base
        pts, small = [], []
        if len(side) == 2:
            o, n = side["old"], side["new"]
            sh = shifts(o["items"], n["items"], o["views"], n["views"])
            back = [(dx, dy, [v + (dx, dy)[k % 2] for k, v in enumerate(r)]) for dx, dy, r in sh]
            res["bare_new"], res["bare_old"] = bare_tags(o["obj"], n["obj"], sh), bare_tags(n["obj"], o["obj"], back, -1)
            nudged: list = []
            ch, blocks, mirrors = compare(o["obj"], n["obj"], sh, nudged)
            names = [list(dict.fromkeys(v for v, _ in s["views"])) for s in (o, n)]
            say = []
            if any(names) and len(names[0]) != len(names[1]):
                words = [v.split() for v in names[0] + names[1]]
                cut = next((k for k in range(min(map(len, words))) if len({w[k] for w in words}) > 1), 0)      # "KHỐI B8 -" lặp ở mọi tên hình thì bỏ
                short = lambda v: " ".join(v.split()[cut:])
                say = [f"{lab}: {', '.join(map(short, v))}" for lab, v in (("Hình mới", [v for v in names[1] if _key(v) not in map(_key, names[0])]), ("Hình không còn", [v for v in names[0] if _key(v) not in map(_key, names[1])])) if v]
            say += [f"Có hình vẽ lật ngược trái phải ({k} chữ trùng khi lật)" for *_, k in mirrors]
            if say:
                say.append("Hình trên tờ đã xếp lại: xem theo tên hình, mây cùng số ở hai bên chưa chắc cùng một hình")
            if say:                                                    # tờ xếp lại hình: chữ chung mà cả tờ không thêm không bớt thì không phải thay đổi; cửa, vách vẫn nói
                stray = sum(bool(c.get("move")) for c in ch) <= max(6, 0.03 * len(n["obj"]))      # vài chữ dời lẻ thì vẫn nói; dời hàng loạt là do xếp lại hình
                ch = [c for c in ch if (stray or not c.get("move")) and (c.get("move") or c["kind"] in ("cua", "vach", "kich_thuoc") or not c.get("tot") or not c["tot"][0] == c["tot"][1] > 0)]
            with pymupdf.open(o["path"]) as do, pymupdf.open(n["path"]) as dn:
                for d in (do, dn):
                    if d[0].rotation:
                        d[0].remove_rotation()
                o["dl"], n["dl"] = (d[0].get_displaylist(annots=0) for d in (do, dn))      # dựng trang một lần, dùng cho cả so nét lẫn ảnh nền
                rc = {s: rev_clouds(d[0], side[s]["items"], zoom[s]) for s, d in (("old", do), ("new", dn))}      # mây điều chỉnh do thiết kế tự khoanh: không đếm là nét đổi
                geo = geometry(do[0], dn[0], min(o["strip"], n["strip"]), blocks, sh, base in HATCH, mirrors, (o["dl"], n["dl"]), nudged, (zoom["old"], zoom["new"]), (rc["old"]["skip"], rc["new"]["skip"]))
            for g in geo:
                g["near"] = _beside(n["obj"], g["box"]) or _beside(o["obj"], [v - g["shift"][k % 2] for k, v in enumerate(g["box"])])
            ax_use = n["ax"] if any(n["ax"]) else o["ax"]
            dims_mm = [(int(q["val"]), _c(q["box"])) for q in n["obj"] if q["kind"] == "kich_thuoc" and q["val"].isdigit() and 100 <= int(q["val"]) <= 99999]
            measured = scale_by_axes(ax_use, dims_mm)
            bubble = next((b for d in ax_use for a, b in d.values()), None)
            v_ax = view_of(n["views"], [*bubble, *bubble], True) if bubble else ""
            dens = {d for d in n["scales"].values() if d}
            ends = [p for d in ax_use for a, b in d.values() for p in (a, b)]
            ax_box = [min(p[0] for p in ends), min(p[1] for p in ends), max(p[0] for p in ends), max(p[1] for p in ends)] if ends else None
            iou = lambda a, b: (lambda i: i / ((a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - i) if i else 0.0)(max(0.0, min(a[2], b[2]) - max(a[0], b[0])) * max(0.0, min(a[3], b[3]) - max(a[1], b[1])))
            for c in rc["new"]["clouds"]:                               # mây trùm cả hình: nói một lần ở đầu tờ, không lặp ở từng điểm; mây đã có ở bản cũ cùng chỗ là dấu của lần phát hành trước
                c["whole"] = (c["box"][2] - c["box"][0]) * (c["box"][3] - c["box"][1]) >= 0.25 * n["strip"] * n["h"]
                c["both"] = any(iou(c["box"], o["box"]) > 0.8 for o in rc["old"]["clouds"])
            ctx = {"vs": n["views"], "scales": n["scales"], "scale_sheet": next(iter(dens)) if len(dens) == 1 else 0, "scale_axes": n["scales"].get(v_ax) or measured, "objs": {"old": o["obj"], "new": n["obj"]},
                   "clouds": {s: rc[s]["clouds"] for s in rc}, "wet": base == 5, "ax_box": ax_box, "legend": {l["no"]: l["text"] for l in rc["new"]["legend"]}}
            if measured and n["scales"].get(v_ax) and measured != n["scales"][v_ax]:      # bài 23: số đo trên bản vẽ thắng chữ ghi tỉ lệ
                ctx["scales"] = {**n["scales"], v_ax: measured}
            res["scale"] = {"views": n["scales"], "measured": measured, "axes_view": v_ax, "text_axes_view": n["scales"].get(v_ax, 0)}
            pts, small = points(ch, geo, n["w"], n["h"], base, ax_use, res["short"], n["views"], [_c(q["box"]) for s in side.values() for q in s["obj"] if q["kind"] == "kich_thuoc"], o["views"], ctx)
            meets = lambda a, b: a[0] <= b[2] and b[0] <= a[2] and a[1] <= b[3] and b[1] <= a[3]
            for c in rc["new"]["clouds"]:
                c["covered"] = [q["id"] for q in [*pts, *small] if meets(q["box"], c["box"])][:12]
                c["loc"] = _place(ax_use, n["views"], c["box"]) or _spot(c["box"], n["w"], n["h"])
            res["rev_clouds"] = {s: [{k: c[k] for k in c if k != "votes"} for c in rc[s]["clouds"]] for s in rc}
            res["rev_triangles"] = {s: len(rc[s]["triangles"]) for s in rc}
            res["rev_legend"] = rc["new"]["legend"]
            whole = [c for c in rc["new"]["clouds"] if c.get("whole")]
            if whole:
                say = say + [f"Thiết kế khoanh mây điều chỉnh{' lần ' + ', '.join(str(c['no']) for c in whole if c.get('no')) if any(c.get('no') for c in whole) else ''} trùm cả hình ({len(whole)} mây lớn): từng điểm bên trong không nhắc lại"]
            res.update(blocks=blocks, mirrors=mirrors, shifts=[[*s[:2]] for s in sh], small=len(small), small_items=[{**{k: q[k] for k in ("id", "no", "type", "topic", "loc", "loc_old", "box", "box_old", "old_lines", "new_lines")}, "old": "; ".join(t for t in q["old_lines"] if t), "new": "; ".join(t for t in q["new_lines"] if t), "cloud": not q.get("quiet"),
                                                                                                           **{k: q[k] for k in ("what", "say", "where", "scale", "move", "cloud_tk", "geo_old", "geo_new") if k in q}} for q in small], small_quiet=sum(bool(q.get("quiet")) for q in small), view_note=". ".join(say))
        res["thumb"] = f"pdf_kien_truc/{safe_name(key)}.jpg"
        res["pdf"] = draw(Path(job), roots, pair, side, [p for p in pts if not p.get("quiet")], [q for q in small if not q.get("quiet")], say=res.get("view_note", ""), quiet=sum(bool(q.get("quiet")) for q in small), moved=sum(bool(p.get("quiet")) for p in pts))
        img = {s: side_image(key, s) for s in side if (Path(job) / side_image(key, s)).is_file()}
        res["view"] = {"w": round(max(s["w"] for s in side.values()), 1), "h": round(max(s["h"] for s in side.values()), 1), "img": img}      # khổ tờ (pt, đã quy về cỡ chữ chuẩn) và ảnh hai bên cho trang HTML
        res["points"] = [{k: ([{a: b for a, b in i.items() if a in ("kind", "old", "new", "code", "dropped", "len_old", "len_new", "area_old", "area_new")} for i in v] if k == "items" else
                              [round(q, 1) for q in v] if k in ("box", "box_old") else v) for k, v in p.items()} for p in pts]
    except Exception as exc:
        import traceback
        res["error"] = f"{type(exc).__name__}: {exc} · {traceback.format_exc().splitlines()[-3].strip()}"
    res["seconds"] = round(time.perf_counter() - t0, 1)
    return res


# ------------------------------------------------------------------ 6. vẽ: CŨ | MỚI, mây, ghi chú hai bên

INK, DIM, WHITE = markcloud.INK, markcloud.DIM, (1, 1, 1)
TYPE_VI = {"sua": "SỬA", "them": "THÊM", "bo": "BỎ", "net": "ĐỔI NÉT VẼ"}
SIDE_PX = 2400            # px — bề ngang ảnh từng bên (cũ, mới) cho trang HTML phóng tới điểm; A1 ra khoảng 1 px/pt
# màu mây, số tròn, nền ô ghi chú: một bảng cho mọi bộ môn, xem marker.palette (profiles/tokens.json › marker)


def _wrap(font, text: str, size: float, width: float) -> list[str]:
    out, line = [], ""
    for word in text.split():
        t = f"{line} {word}".strip()
        if line and marker.text_width(font, t, size) > width:
            out.append(line)
            line = word
        else:
            line = t
    return out + [line] if line else out or [""]


def _tag(own: list, other: list) -> str:
    """Chữ trên nhãn cạnh mây. Đứng riêng một bên vẫn phải biết vật nào: '(đã bỏ)' thành 'đã bỏ: FFL +4.980'."""
    bare = lambda t: re.sub(r"^(?:Bỏ|Thêm|Ghi ở đây|Ghi thêm ở đây|Dời chỗ|Kích thước dời chỗ|Hình vẽ|Nét vẽ):\s*|^(?:Bỏ|Thêm) (?=kích thước)", "", t)
    t, u = (next((q for q in v if q), "") for v in (own, other))
    for start, say in (("(chưa có)", "chưa có"), ("(đã bỏ)", "đã bỏ"), ("Không ghi ở đây nữa", "không còn ghi"), ("Đã có trên tờ, chưa ghi", "chưa ghi"), ("Vẫn còn, đứng chỗ khác", "đã dời")):
        if t.startswith(start):
            return f"{say}: {bare(u)}" if u else say
    return bare(t)


def _flat(doc, pg, at, dl) -> None:
    """Đặt ảnh nền 170 DPI, bảng 12 màu, 4 bit mỗi điểm: nét mảnh vẫn sắc (tờ 0504 của hồ sơ thử: 1,19 MB; JPEG 130 DPI 2,83 MB). insert_image tự bung ra 24 bit nên ghi thẳng luồng ảnh.
    Bảng màu do fastpdf.quantize (lõi Rust) chọn."""
    import io

    import numpy as np
    from PIL import Image
    z = 170 / 72 * at.width / dl.rect.width
    pm = dl.get_pixmap(matrix=pymupdf.Matrix(z, z), colorspace=pymupdf.csRGB, alpha=0)
    pal, a = fastpdf.quantize(pm.samples, pm.w, pm.h, 12)
    one = io.BytesIO()
    Image.new("RGB", (2, 2), (pm.w % 251, pm.h % 251, int(at.x0) % 251)).save(one, "PNG")       # ảnh giữ chỗ: hai bên phải khác nhau, không thì dùng chung một đối tượng
    xref = pg.insert_image(at, stream=one.getvalue(), keep_proportion=False)
    a = np.pad(a, ((0, 0), (0, a.shape[1] % 2)))
    pal = pal.ljust(36, b"\0")
    doc.update_object(xref, f"<</Type/XObject/Subtype/Image/Width {pm.w}/Height {pm.h}/BitsPerComponent 4/ColorSpace[/Indexed/DeviceRGB 11<{pal.hex()}>]>>")
    fastpdf.set_stream(doc, xref, ((a[:, 0::2] << 4) | a[:, 1::2]).tobytes())


LIGHT = 3_000_000          # byte — tờ nặng hơn thì trong tập gộp dùng nền ảnh, mây và chữ vẫn là chú thích bấm được


def side_image(key: str, side: str) -> str:
    """Đường dẫn (so với thư mục job) của ảnh một bên: <khoá>.cu.jpg hoặc <khoá>.moi.jpg."""
    from .pipeline import safe_name
    return f"pdf_kien_truc/{safe_name(key)}.{'cu' if side == 'old' else 'moi'}.jpg"


def draw(job: Path, roots: dict, pair: dict, side: dict, pts: list, small: list = (), light: bool = False, say: str = "", quiet: int = 0, moved: int = 0) -> str:
    from .pipeline import safe_name
    marks = [*pts, *small]
    w, h = max(s["w"] for s in side.values()), max(s["h"] for s in side.values())
    font = pymupdf.Font(fontfile=str(markcloud._ARIAL)) if markcloud._ARIAL.is_file() else pymupdf.Font("helv")
    bold = markcloud._ARIAL.with_name("arialbd.ttf")
    fb = pymupdf.Font(fontfile=str(bold)) if bold.is_file() else font
    k = (w * h) ** 0.5 / 1000                                        # khổ giấy lớn thì chữ lớn theo
    fs, gap, band = 11.0 * k, 20 * k, 66 * k
    n_col = 3
    cw = (w - (n_col - 1) * 12 * k) / n_col
    dot = fs * 1.4                                                    # đường kính số tròn đứng đầu mỗi ô ghi chú, cùng số với số tròn trên mây
    tag_w = max((fb.text_length(p["id"], fs) for p in marks), default=0) + dot + 15 * k
    rows = []
    for p in marks:
        cells = {}
        for s, lines in (("old", p["old_lines"]), ("new", p["new_lines"])):
            show = lines[:LINES_MAX] + ([f"… còn {len(lines) - LINES_MAX} dòng, xem Excel"] if len(lines) > LINES_MAX else [])
            cells[s] = [_wrap(font, t, fs, cw - tag_w - 12 * k) for t in show]
        both = [max(len(a), len(b)) for a, b in zip(cells["old"], cells["new"])]
        rows.append((p, cells, both, (sum(both) + 1) * fs * 1.28 + 9 * k))
    total = sum(r[3] for r in rows)
    col_h = max(total / n_col, max((r[3] for r in rows), default=0)) + 4 * k
    while rows:                                                       # chiều cao cột nhỏ nhất đủ chứa mọi điểm theo đúng thứ tự
        c, y = 0, 0.0
        for r in rows:
            if y + r[3] > col_h:
                c, y = c + 1, 0.0
            y += r[3]
        if c < n_col:
            break
        col_h *= 1.04
    foot = col_h + 34 * k if rows else 0
    doc = pymupdf.open()
    pg = doc.new_page(width=2 * w + gap, height=band + h + foot)
    pg.draw_rect(pg.rect, color=None, fill=WHITE)
    R, B, Wt = pymupdf.TextWriter(pg.rect, color=INK), pymupdf.TextWriter(pg.rect, color=INK), pymupdf.TextWriter(pg.rect, color=WHITE)
    x_of = {"old": 0.0, "new": w + gap}
    rev = lambda r: f"Rev{int(r['rev']):02d}" if str(r["rev"]).isdigit() else r["rev"]
    head = f"{pair['key']}   {pair['title']}"
    B.append((14 * k, 24 * k), head, font=fb, fontsize=min(18 * k, 18 * k * (w - 28 * k) / fb.text_length(head, 18 * k)))
    cnt = Counter(p["type"] for p in pts)
    note = f"{len(pts) + moved} điểm thay đổi" + "".join(f" · {TYPE_VI[t]} {cnt[t]}" for t in TYPE_VI if cnt[t]) + (f" · {len(small)} chỗ nhỏ (n1, n2…: một hai chữ hoặc kích thước)" if small else "") + (f" · {quiet} chỗ chỉ là nét vẽ lại hoặc chữ dời chỗ không khoanh, xem bảng CHO_NHO" if quiet else "") + (f" · {moved} điểm hình dời chỗ nguyên dạng không khoanh, xem bảng" if moved else "")
    R.append((w + gap + 14 * k, 24 * k), note + ". Số trong ô trùng số ghi chú bên dưới.", font=font, fontsize=min(13 * k, 13 * k * (w - 30 * k) / max(font.text_length(note, 13 * k) * 1.5, 1)))
    for s, lab in (("old", "BẢN CŨ"), ("new", "BẢN MỚI")):
        r = pair[s]
        x = x_of[s]
        B.append((x + 14 * k, 54 * k), lab, font=fb, fontsize=22 * k)
        text = f"{r['file']} · {rev(r)} · {r['issue_date']}" if r else ("Tờ này CHƯA CÓ ở bản cũ" if s == "old" else "Tờ này KHÔNG CÒN ở bản mới")
        R.append((x + 14 * k + fb.text_length(lab, 22 * k) + 14 * k, 54 * k), text, font=font, fontsize=13 * k)
        if s == "new" and say:
            left = 14 * k + fb.text_length(lab, 22 * k) + 28 * k + font.text_length(text, 13 * k) + 14 * k
            B.append((x + left, 54 * k), say, font=fb, fontsize=min(13 * k, 13 * k * (w - left - 14 * k) / fb.text_length(say, 13 * k)))
        if s in side:
            with pymupdf.open(side[s]["path"]) as src:
                if src[0].rotation:
                    src[0].remove_rotation()
                at = pymupdf.Rect(x, band, x + side[s]["w"], band + side[s]["h"])
                if light:
                    _flat(doc, pg, at, side[s].get("dl") or src[0].get_displaylist(annots=0))
                else:
                    fastpdf.show_page(pg, at, src)
        pg.draw_rect(pymupdf.Rect(x + 1, band, x + w - 1, band + h), color=DIM, width=0.8 * k)
    pg.insert_font(fontname="lpuni", fontfile=str(markcloud._ARIAL)) if markcloud._ARIAL.is_file() else None
    c, y = 0, 0.0
    y0 = band + h + 30 * k
    if rows:
        for s, lab in (("old", "GHI CHÚ — BẢN CŨ"), ("new", "GHI CHÚ — BẢN MỚI")):
            B.append((x_of[s] + 2, band + h + 20 * k), lab, font=fb, fontsize=14 * k)
    hue = {t: marker.colors(t) for t in TYPE_VI}                        # một bảng màu cho mây, số tròn, ô ghi chú (marker.palette)
    for p, cells, both, ht in rows:
        if y + ht > col_h:
            c, y = c + 1, 0.0
        for s in ("old", "new"):
            x = x_of[s] + c * (cw + 12 * k)
            box = pymupdf.Rect(x, y0 + y, x + cw, y0 + y + ht - 3 * k)
            pg.draw_rect(box, color=marker.rgb(hue[p["type"]]["frame"]), fill=marker.rgb(hue[p["type"]]["pale"]), width=0.6 * k)
            yy = y0 + y + fs * 1.2
            cx, cy = x + 5 * k + dot / 2, yy - fs * 0.36              # số tròn cùng số với số trên mây, đứng đầu dòng ghi chú
            pg.draw_circle((cx, cy), dot / 2, color=None, fill=marker.rgb(hue[p["type"]]["badge_fill"]))
            no = str(p["no"])
            fz = fs * (0.8 if len(no) < 2 else 0.66 if len(no) < 3 else 0.52)
            Wt.append((cx - fb.text_length(no, fz) / 2, cy + fz * 0.36), no, font=fb, fontsize=fz)
            B.append((x + 5 * k + dot + 3 * k, yy), p["id"], font=fb, fontsize=fs)
            R.append((x + tag_w, yy), f"{TYPE_VI[p['type']]}" + (f" · {p['loc_old' if s == 'old' else 'loc']}" if p["loc_old" if s == "old" else "loc"] else " · bảng thống kê" if p["table"] else ""), font=font, fontsize=fs * 0.92)
            for lines, room in zip(cells[s], both):
                for q, t in enumerate(lines):
                    R.append((x + tag_w, yy + (q + 1) * fs * 1.28), t, font=font, fontsize=fs)
                yy += room * fs * 1.28
        y += ht
    R.write_text(pg)
    B.write_text(pg)
    Wt.write_text(pg)
    helv = pg.insert_font(fontname="helv")                              # phông cho con số trong số tròn (ASCII, nằm trong appearance stream của chú thích)
    taken = {"old": [], "new": []}
    for p in marks:
        fine = str(p["no"])[0] == "n"
        for s in ("old", "new"):
            x = x_of[s]
            bounds = pymupdf.Rect(x + 3, band + 3, x + w - 3, band + h - 3)
            lines, other = (p["old_lines"], p["new_lines"]) if s == "old" else (p["new_lines"], p["old_lines"])
            for q, b in enumerate(p.get("clouds" if s == "new" else "clouds_old") or [p["box"] if s == "new" else p["box_old"]]):
                r = pymupdf.Rect(b[0] + x, b[1] + band, b[2] + x, b[3] + band) + ((-4 * k, -4 * k, 4 * k, 4 * k) if fine else (-7 * k, -7 * k, 7 * k, 7 * k))
                r &= bounds
                if r.width < 4 or r.height < 4:
                    continue
                text = "" if q else (p.get("say_old" if s == "old" else "say") or _tag(lines, other))      # mây thứ hai trở đi của cùng một điểm chỉ mang số, không có số tròn; điểm chỉ có nét mang một dòng ngắn nói việc
                marker.pdf_mark(pg, r, p["no"], p["type"], text if len(text) <= 40 else text[:38] + "…", font, taken[s], bounds,
                                size=(6.6 if fine else 8.2) * k, width=(0.9 if fine else 1.5) * k, clouds=1 if fine else 2, fine=fine, badge=not q,
                                content="\n".join(lines[:30]), subject=f"{p['id']} {TYPE_VI[p['type']]}", font_xref=helv, discipline="kien_truc")
    (job / "pdf_kien_truc").mkdir(exist_ok=True)
    name = f"pdf_kien_truc/{safe_name(pair['key'])}{'.nhe' if light else ''}.pdf"
    if light:
        doc.subset_fonts()
    else:
        (job / f"pdf_kien_truc/{safe_name(pair['key'])}.nhe.pdf").unlink(missing_ok=True)      # bản nhẹ của lượt trước
    fastpdf.searchable(doc)
    doc.save(job / name, garbage=1, deflate=True)                     # không đặt compression_effort: mức dưới 12 của MuPDF là KHÔNG nén, một tờ phình tới 217 MB
    heavy = not light and (job / name).stat().st_size > LIGHT
    if not heavy:                                                     # ảnh nhỏ cho trang báo cáo, phần bản vẽ, không gồm ghi chú
        pg.get_pixmap(matrix=pymupdf.Matrix(1800 / pg.rect.width, 1800 / pg.rect.width), clip=pymupdf.Rect(0, 0, pg.rect.width, band + h)).save(job / "pdf_kien_truc" / f"{safe_name(pair['key'])}.jpg", jpg_quality=72)
        for s in side:                                                # ảnh từng bên, có mây và số tròn, cho trang HTML phóng tới điểm
            z = SIDE_PX / w
            pg.get_pixmap(matrix=pymupdf.Matrix(z, z), clip=pymupdf.Rect(x_of[s], band, x_of[s] + w, band + h)).save(job / "pdf_kien_truc" / side_image(pair["key"], s).split("/")[-1], jpg_quality=70)
    doc.close()
    if heavy:
        draw(job, roots, pair, side, pts, small, True, say, quiet, moved)
    return name


# ------------------------------------------------------------------ 7. cả hồ sơ

def quantities(sheets: list) -> dict:
    """Khối lượng cửa: đếm ký hiệu cửa trên tờ ĐỊNH VỊ CỬA; hồ sơ không có loại tờ đó thì đếm trên mặt bằng. Mỗi ký hiệu = 1 bộ."""
    from .numbering import plain
    is_plan = lambda s: re.search(r"DINH VI CUA|DOOR.*(PLAN|SETTING)", plain(s["title"]))
    src = [s for s in sheets if is_plan(s)] or [s for s in sheets if re.search(r"MAT BANG|\bMB\b|PLAN", plain(s["title"])) and any(o["kind"] == "cua" for v in ("old", "new") for o in s.get(f"objects_{v}", ()))]
    rows, each = {}, []
    for s in src:
        for v in ("old", "new"):
            for o in s.get(f"objects_{v}", ()):
                if o["kind"] != "cua":
                    continue
                fire = next((x for x in o["sub"] if x.startswith("E")), "")
                stc = next((x for x in o["sub"] if x.startswith("STC")), "")
                acc = "+".join(x for x in o["sub"] if x[0] in "AC")
                k = (s["short"], s["title"], o["code"], fire, stc, acc)
                rows.setdefault(k, {"old": 0, "new": 0})[v] += 1
                each.append({"side": v, "sheet": s["short"], "code": o["code"], "fire": fire, "stc": stc, "access": acc, "loc": o["loc"]})
    return {"sheets": [s["short"] for s in src], "rows": [dict(zip(("sheet", "title", "code", "fire", "stc", "access"), k), **v) for k, v in sorted(rows.items())], "doors": each}


def checks(sheets: list) -> list[dict]:
    """Điều cần hỏi thiết kế, tìm trong bản MỚI: tham chiếu tới tờ không có, bảng diện tích lệch thẻ phòng, chữ bỏ dở.
    Mỗi điều kèm `boxes` (chỗ đứng trên tờ mới, pt) và `view` (vùng nhìn hai bên, marker.view_of_point) khi biết chỗ, để trang HTML bấm vào là phóng tới."""
    live = {s["short"]: s for s in sheets if s["status"] != "bo"}
    heads = {s["key"].rsplit("-", 2)[-2] for s in sheets if s["key"].count("-") >= 2}
    out = []

    def row(s: dict, kind: str, text: str, boxes: list = ()) -> dict:
        r = {"sheet": s["short"], "type": kind, "text": text}
        boxes = [b for b in boxes if b][:12]
        if boxes:
            v = s.get("view") or {}
            page = (v["w"], v["h"]) if v else None
            u = marker.union(boxes)
            r.update(boxes=boxes, view=marker.view_of_point({"box": u, "box_old": u}, page if (v.get("img") or {}).get("old") else None, page if (v.get("img") or {}).get("new") else None))
        return r
    for s in sheets:
        if s["status"] == "bo":
            continue
        obj = s.get("objects_new", ())
        refs = defaultdict(list)
        for o in obj:
            if o["kind"] == "chi_tiet" and (m := re.match(r"^([A-Z]{1,3}\d{0,2})[- ](\d{3,5})$", o["sheet"])) and m[1] in heads and m[2] not in live:
                refs[o["sheet"]].append(o.get("box"))
        for ref, bs in sorted(refs.items()):
            out.append(row(s, "Tham chiếu gãy", f"Ký hiệu chi tiết trỏ tới {ref} ({len(bs)} chỗ), tờ này không có trong bộ mới.", bs))
        tag, tab = {o["key"]: o for o in obj if o["kind"] == "phong"}, {o["key"]: o for o in obj if o["kind"] == "bang"}
        if len(tab) >= 5:
            same = defaultdict(dict)
            for o in obj:
                if o["kind"] == "bang":
                    same[o["key"]][_key(o["name"])] = o
            dup = {c: v for c, v in same.items() if len(v) > 1}
            for c, v in sorted(dup.items()):
                out.append(row(s, "Trùng mã phòng", f"{c} dùng cho {len(v)} phòng khác nhau: " + "; ".join(f"{o['name']} ({area_vi(o['area'])})" for o in v.values()) + ".", [o.get("box") for o in v.values()]))
            codes = sorted((set(tag) | set(tab)) - set(dup))
            for kind, src, other, text in (("Bảng thiếu phòng", tag, tab, "Có thẻ trên mặt bằng, không có trong bảng diện tích"),
                                           ("Mặt bằng thiếu thẻ", tab, tag, "Có trong bảng diện tích, không thấy thẻ trên mặt bằng")):
                miss = [c for c in codes if c in src and c not in other]
                if miss:
                    name = lambda c: f"{c} {src[c]['name']}" + (f" ({area_vi(src[c]['area'])})" if src is tab else "")
                    out.append(row(s, kind, f"{text}: {'; '.join(map(name, miss))}.", [src[c].get("box") for c in miss]))
            for c in codes:
                if c in tab and c in tag and tab[c]["area"] != tag[c]["area"]:
                    out.append(row(s, "Diện tích lệch", f"{c} {tag[c]['name']}: bảng {area_vi(tab[c]['area'])}, thẻ {area_vi(tag[c]['area'])}.", [tab[c].get("box"), tag[c].get("box")]))
        if s.get("bare_new"):
            out.append(row(s, "Thẻ phòng rút gọn", f"{len(s['bare_new'])} thẻ phòng ở bản mới chỉ còn tên, bỏ mã và diện tích: {', '.join(s['bare_new'])}."))
        for vi, en, *at in s.get("mixed_new", ()):
            out.append(row(s, "Tiếng Việt lệch tiếng Anh", f"“{vi}” nhưng dòng tiếng Anh ghi “{en}”.", at[:1]))
        for t in dict.fromkeys(s.get("odd_new", ())):
            out.append(row(s, "Chữ bỏ dở", f"Trên tờ còn ghi “{t}”.", [(s.get("odd_at_new") or {}).get(t)]))
        for c in (s.get("rev_clouds") or {}).get("new", ()):          # thiết kế tự khoanh mây mà lõi không thấy khác bên trong: không được im lặng
            if not c.get("covered"):
                out.append(row(s, "Mây điều chỉnh chưa có điểm", f"Thiết kế khoanh mây điều chỉnh{' lần ' + str(c['no']) if c.get('no') else ''} ở {c.get('loc') or 'trên tờ'} ({c['n']} cung, {'mây đã có ở bản cũ cùng chỗ' if c.get('both') else 'mây mới'}), lõi chưa thấy khác bên trong: mở hai bản soát bằng mắt.", [c["box"]]))
    return out


def run(job_dir: Path, workers: int = 4, only: list | None = None) -> dict:
    job_dir = Path(job_dir)
    use_job(job_dir)
    t0 = time.perf_counter()
    meta = json.loads((job_dir / "job.json").read_text(encoding="utf-8"))
    pairs = [p for p in json.loads((job_dir / "pairs.json").read_text(encoding="utf-8"))["pairs"] if p["group"] in ("Kiến trúc", "Khác") and p["status"] != "khong_doc_duoc"]
    if not any(p["group"] == "Kiến trúc" for p in pairs):
        pairs = []
    want = {str(x).upper() for x in only or ()}
    todo = [p for p in pairs if not want or p["key"].upper() in want or short_no(p["key"]).upper() in want]
    with parallel.pool(workers) as ex:
        roots = {"old": meta["old"], "new": meta["new"]}
        size = lambda p: sum(f.stat().st_size for s in roots if p[s] for f in [Path(roots[s]) / p[s]["rel"]] if f.is_file())
        wait = {p["key"]: ex.submit(_one, str(job_dir), roots, p) for p in sorted(todo, key=size, reverse=True)}      # tờ nặng chạy trước để cuối lượt không phải đợi một tờ
        res = [wait[p["key"]].result() for p in todo]                  # đúng thứ tự số bản vẽ
    f = job_dir / "kien-truc.json"
    if want and f.is_file():
        got = {r["key"]: r for r in [*json.loads(f.read_text(encoding="utf-8"))["sheets"], *res]}
        res = [got[p["key"]] for p in pairs if p["key"] in got]
    repeats(res)
    data = {"sheets": res, "doors": quantities(res), "checks": checks(res), "topics": TOPICS}
    f.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    (job_dir / "pdf_kien_truc").mkdir(exist_ok=True)                  # toạ độ + vùng nhìn từng điểm cho trang HTML (tệp JS vì trang mở bằng file://, không fetch được JSON)
    (job_dir / "pdf_kien_truc" / "toa-do.js").write_text("window.LPSPEC_KT=" + json.dumps(marker.sidecar(res), ensure_ascii=False).replace("</", "<\\/") + ";\n", encoding="utf-8")
    out = pymupdf.open()
    toc = []
    for r in res:
        if r.get("pdf") and not r["error"]:
            nhe = job_dir / (r["pdf"][:-4] + ".nhe.pdf")
            with pymupdf.open(nhe if nhe.is_file() else job_dir / r["pdf"]) as d:
                out.insert_pdf(d)
            toc.append([1, f"{r['short']} {r['title']} ({len(r['points'])} điểm)", len(out)])
    if len(out):
        out.set_toc(toc)
        out.save(job_dir / "kiem-soat-thiet-ke.pdf", garbage=1)      # từng tờ đã nén; garbage=4 dò trùng mất 83 s để bớt 3 % dung lượng
    out.close()
    d = data["doors"]["rows"]
    return {"sheets": len(res), "points": sum(len(r["points"]) for r in res), "errors": [f"{r['key']}: {r['error']}" for r in res if r["error"]],
            "doors": {v: sum(x[v] for x in d) for v in ("old", "new")}, "checks": len(data["checks"]), "seconds": round(time.perf_counter() - t0, 1)}
