# -*- coding: utf-8 -*-
"""Tầng SO SÁNH một cặp tờ: chữ (có toạ độ) + hình (điểm ảnh) -> danh sách sai khác có bbox.

So CHỮ   mỗi nhãn là một mục (chữ, bbox). Ghép theo nội dung + vị trí, dùng một lần:
         giu      cùng chữ, cùng chỗ (trong dung sai sau khi khử lệch trang)
         doi_cho  cùng chữ, dời vị trí (gần: trong MOVE_TOL · xa: cả KHỐI >= 3 mục dời cùng một vectơ)
         sua      chữ cũ bị thay bằng chữ khác ở cùng chỗ      (cũ -> mới)
         them     chỉ có ở bản mới
         bo       chỉ có ở bản cũ
So HÌNH  chỉ nét của HỆ (tuyến, thiết bị): có ở bản này mà bản kia không có mực nào tại chỗ đó.
         Đổi màu / độ đậm nét KHÔNG phải thay đổi. Mây hiệu chỉnh của thiết kế đọc riêng (revision_clouds).

Luật: so nhãn theo NỘI DUNG + BÁN KÍNH, không theo toạ độ tuyệt đối (pdf-drawing-extract §7b).
"""
from __future__ import annotations

import os
import re
from collections import Counter, defaultdict
from difflib import SequenceMatcher
from functools import lru_cache
from statistics import median

import numpy as np
import pymupdf

from . import fastpdf
from .config import COLOR_ADDED, COLOR_CHANGED, COLOR_CLOUD, COLOR_GEOMETRY, COLOR_REMOVED

_WS = re.compile(r"\s+")
SAME_TOL = 4.0          # pt — coi là cùng chỗ
MOVE_TOL = 90.0         # pt — xa hơn thì coi là bỏ + thêm chứ không phải dời
EDIT_RADIUS = 14.0      # pt — bán kính tìm chữ thay thế tại chỗ
BLOCK_TOL = 3.0         # pt — các mục cùng KHỐI phải dời cùng một vectơ, sai không quá ngần này
BLOCK_MIN = 3           # khối dời: ít nhất ngần này mục ĐỨNG LIỀN NHAU, với ngần này nội dung KHÁC NHAU
BLOCK_GAP = 60.0        # pt — hai mục cách nhau không quá ngần này thì cùng một khối
BLOCK_VOTE_MAX = 64     # nhãn lặp quá nhiều (DN20, GUEST ROOM…) không được BẦU vectơ, chỉ được đi theo


def norm(s: str) -> str:
    return _WS.sub(" ", s).strip().upper()


def _center(it):
    return (it[1] + it[3]) / 2.0, (it[2] + it[4]) / 2.0


def estimate_offset(old: list, new: list) -> tuple[float, float, int]:
    """Độ lệch trang (dx, dy) = trung vị dịch chuyển của các nhãn XUẤT HIỆN ĐÚNG MỘT LẦN ở cả hai bản."""
    co, cn = defaultdict(list), defaultdict(list)
    for it in old:
        co[norm(it[0])].append(it)
    for it in new:
        cn[norm(it[0])].append(it)
    dxs, dys = [], []
    for k, v in co.items():
        if len(v) == 1 and len(cn.get(k, ())) == 1 and len(k) >= 3:
            (xo, yo), (xn, yn) = _center(v[0]), _center(cn[k][0])
            dxs.append(xn - xo); dys.append(yn - yo)
    if len(dxs) < 5:
        return 0.0, 0.0, len(dxs)
    return round(median(dxs), 2), round(median(dys), 2), len(dxs)


_TOKEN_SPLIT = re.compile(r"[\s/,;]+")


def _tokens(s: str) -> list[str]:
    return [t for t in _TOKEN_SPLIT.split(norm(s)) if t]


def _cancel_regrouped(rem: list, add: list, dx: float, dy: float) -> int:
    """Gỡ khỏi (bỏ, thêm) các nhóm chỉ khác cách NGẮT DÒNG. Trả số mục nhỏ đã gỡ.

    Điều kiện: một mục LỚN (>= 2 từ) ở bên này; các mục NHỎ bên kia có tâm nằm trong bbox của mục
    lớn (đã khử lệch trang); túi từ của các mục nhỏ gộp lại BẰNG ĐÚNG túi từ của mục lớn.
    Ca thật do giám khảo độc lập bắt ngày 22/12/2026: bản cũ 4 dòng JANITOR / SINK / HANGER / MOP,
    bản mới một khối "JANITOR SINK HANGER MOP" — nội dung không đổi.
    """
    n = 0
    for big_list, small_list, sign in ((add, rem, 1.0), (rem, add, -1.0)):
        keep = []
        for big in big_list:
            want = sorted(_tokens(big[0]))
            if len(want) < 2:
                keep.append(big)
                continue
            pad = max(4.0, 0.5 * min(big[3] - big[1], big[4] - big[2]))
            x0, y0, x1, y1 = big[1] - pad, big[2] - pad, big[3] + pad, big[4] + pad
            inside = [sm for sm in small_list
                      if x0 <= (sm[1] + sm[3]) / 2 + sign * dx <= x1 and y0 <= (sm[2] + sm[4]) / 2 + sign * dy <= y1]
            # vùng đệm có thể ôm cả dòng hàng xóm: chỉ nhận mảnh mà MỌI từ của nó còn thiếu trong khối,
            # xét từ gần tâm khối ra; gom đủ đúng túi từ của khối thì mới gỡ
            need = Counter(want)
            bx, by = (big[1] + big[3]) / 2, (big[2] + big[4]) / 2
            chosen = []
            for sm in sorted(inside, key=lambda i: abs((i[1] + i[3]) / 2 + sign * dx - bx)
                             + abs((i[2] + i[4]) / 2 + sign * dy - by)):
                toks = Counter(_tokens(sm[0]))
                if toks and all(need[t] >= c for t, c in toks.items()):
                    need -= toks
                    chosen.append(sm)
            if len(chosen) >= 2 and not +need:           # 1 mảnh trùng nguyên chữ là DỜI CHỖ, không phải ngắt dòng
                inside = chosen
                ids = {id(sm) for sm in inside}
                small_list[:] = [sm for sm in small_list if id(sm) not in ids]
                n += len(inside)
            else:
                keep.append(big)
        big_list[:] = keep
    return n


def _compact_groups(picked: list) -> list:
    """Chỉ giữ cặp nằm trong cụm liền nhau (ở bản cũ) có >= BLOCK_MIN mục và >= BLOCK_MIN nội dung khác nhau."""
    left, keep = set(range(len(picked))), []
    while left:
        stack = [min(left)]
        left.discard(stack[0])
        group = []
        while stack:
            i = stack.pop()
            group.append(i)
            a = picked[i][0]
            near = [k for k in left if max(a[1] - picked[k][0][3], picked[k][0][1] - a[3],
                                           a[2] - picked[k][0][4], picked[k][0][2] - a[4]) <= BLOCK_GAP]
            left.difference_update(near)
            stack += near
        if len(group) >= BLOCK_MIN and len({norm(picked[i][0][0]) for i in group}) >= BLOCK_MIN:
            keep += [picked[i] for i in sorted(group)]
    return keep


def _match_moved_blocks(rem: list, add: list, dx: float, dy: float) -> list:
    """Nhận KHỐI chữ dời xa: >= BLOCK_MIN mục cùng nội dung dời cùng một vectơ (sai <= BLOCK_TOL).

    Ca thật 22/12/2026 (E-10310-ZNA): bảng chú giải dây dời sang trái ~150 pt và thêm một dòng.
    Bước dời chỗ chỉ nhận trong MOVE_TOL nên cả khối rơi xuống bước "sửa tại chỗ" và bị ghép nhầm
    thành 3 sửa + 4 thêm + 3 bỏ. Một hay hai nhãn trùng chữ ở xa nhau KHÔNG đủ để gọi là khối.
    Cùng vectơ mà nằm rải rác cũng không đủ: đối chứng âm xoay 180° trên 195 cặp cho 110 mục trùng
    ngẫu nhiên khi chỉ đòi cùng vectơ, và 0 mục khi đòi thêm cụm liền nhau (_compact_groups).
    Gỡ các mục đã ghép khỏi rem/add tại chỗ; trả [(mục cũ, mục mới, độ dời)].
    """
    out, rejected = [], []                                         # rejected: vectơ đã thử, không ra khối gọn
    while True:
        ro, rn = defaultdict(list), defaultdict(list)
        for it in rem:
            ro[norm(it[0])].append(it)
        for it in add:
            rn[norm(it[0])].append(it)
        votes = []
        for key, o_list in ro.items():
            n_list = rn.get(key)
            if not n_list or len(key) < 3 or len(o_list) * len(n_list) > BLOCK_VOTE_MAX:
                continue
            for o in o_list:
                xo, yo = _center(o)
                for n in n_list:
                    xn, yn = _center(n)
                    votes.append((xn - xo - dx, yn - yo - dy))
        if len(votes) < BLOCK_MIN:
            break
        grid = defaultdict(list)
        for v in votes:
            grid[(round(v[0] / BLOCK_TOL), round(v[1] / BLOCK_TOL))].append(v)
        best, best_n, cell = None, 0, None
        for (gx, gy), vs in sorted(grid.items()):                   # sorted: cùng đầu vào ra cùng kết quả
            cx, cy = median(v[0] for v in vs), median(v[1] for v in vs)
            if any(abs(cx - bx) <= BLOCK_TOL and abs(cy - by) <= BLOCK_TOL for bx, by in rejected):
                continue
            sup = [v for ax in (-1, 0, 1) for ay in (-1, 0, 1) for v in grid.get((gx + ax, gy + ay), ())
                   if abs(v[0] - cx) <= BLOCK_TOL and abs(v[1] - cy) <= BLOCK_TOL]
            if len(sup) > best_n:
                best, best_n, cell = (median(v[0] for v in sup), median(v[1] for v in sup)), len(sup), (cx, cy)
        if best_n < BLOCK_MIN:
            break
        vx, vy = best
        picked, used_n = [], set()
        for key in sorted(ro):                                      # mọi nhãn, kể cả nhãn lặp, đi theo vectơ đã bầu
            n_list = rn.get(key)
            if not n_list:
                continue
            for o in ro[key]:
                xo, yo = _center(o)
                cand = []
                for n in n_list:
                    if id(n) in used_n:
                        continue
                    xn, yn = _center(n)
                    ex, ey = abs(xn - xo - dx - vx), abs(yn - yo - dy - vy)
                    if ex <= BLOCK_TOL and ey <= BLOCK_TOL:
                        cand.append((ex + ey, n))
                if cand:
                    n = min(cand, key=lambda c: c[0])[1]
                    used_n.add(id(n))
                    picked.append((o, n))
        picked = _compact_groups(picked)
        if not picked:
            rejected += [best, cell]                                # thêm tâm ô để vòng lặp chắc chắn dừng
            continue
        used_n = {id(n) for _, n in picked}
        dist = round((vx * vx + vy * vy) ** 0.5, 1)
        out += [(o, n, dist) for o, n in picked]
        ids_o = {id(o) for o, _ in picked}
        rem[:] = [it for it in rem if id(it) not in ids_o]
        add[:] = [it for it in add if id(it) not in used_n]
    return out


def _mid_x(b) -> float:
    return (b[0] + b[2]) / 2


def to_new(box, td: dict) -> list[float]:
    """Khung trên tờ CŨ -> chỗ tương ứng trên tờ MỚI (lệch trang, và tỉ lệ khung nhìn nếu có đổi)."""
    (dx, dy), s = td.get("offset") or (0.0, 0.0), td.get("scale") or 1.0
    k = td.get("paper_scale", 1.0)
    if s != k and _mid_x(box) * k >= td.get("strip_x0", 1e9):     # khung tên không phóng theo khung nhìn, chỉ phóng theo khổ giấy
        return [v * k for v in box]
    return [box[0] * s + dx, box[1] * s + dy, box[2] * s + dx, box[3] * s + dy]


def to_old(box, td: dict) -> list[float]:
    """Ngược của to_new."""
    (dx, dy), s = td.get("offset") or (0.0, 0.0), td.get("scale") or 1.0
    k = td.get("paper_scale", 1.0)
    if s != k and _mid_x(box) >= td.get("strip_x0", 1e9):
        return [v / k for v in box]
    return [(box[0] - dx) / s, (box[1] - dy) / s, (box[2] - dx) / s, (box[3] - dy) / s]


def estimate_rescale(old: list, new: list, strip_x0: float) -> tuple[float, float, float] | None:
    """(tỉ lệ, dx, dy) khi tờ mới đặt CẢ khung nhìn ở tỉ lệ khác (1:150 -> 1:100). None nếu không đổi tỉ lệ.
    Bầu theo cặp nhãn chỉ xuất hiện một lần ở vùng vẽ; cần >= 20 nhãn và quá nửa số nhãn cùng đồng ý."""
    co, cn = defaultdict(list), defaultdict(list)
    for src, dst in ((old, co), (new, cn)):
        for it in src:
            if (it[1] + it[3]) / 2 < strip_x0 and len(norm(it[0])) >= 3:
                dst[norm(it[0])].append(_center(it))
    a = np.array([co[k][0] + cn[k][0] for k in sorted(co) if len(co[k]) == 1 and len(cn.get(k, ())) == 1], float)
    if len(a) < 20:
        return None
    d = a[:, 2:] - a[:, :2]
    if (np.abs(d - np.median(d, axis=0)).max(axis=1) < 6).mean() > 0.4:
        return None                                               # khung nhìn không phóng
    rng, best = np.random.default_rng(1), None
    for _ in range(1500):
        i, j = rng.choice(len(a), 2, replace=False)
        v, w = a[j, :2] - a[i, :2], a[j, 2:] - a[i, 2:]
        ll = float(v @ v)
        s = float(v @ w) / ll if ll > 150 ** 2 else 0.0
        if not 0.4 < s < 2.5:
            continue
        ok = np.abs(a[:, :2] * s + a[i, 2:] - s * a[i, :2] - a[:, 2:]).max(axis=1) < 5
        if best is None or ok.sum() > best.sum():
            best = ok
    if best is None or best.sum() < 20 or best.mean() < 0.5:
        return None
    p, q = a[best, :2], a[best, 2:]
    pc, qc = p.mean(axis=0), q.mean(axis=0)
    s = float(((p - pc) * (q - qc)).sum() / ((p - pc) ** 2).sum())
    t = qc - s * pc
    return (s, float(t[0]), float(t[1])) if abs(s - 1) > 0.02 else None


def paper_of(w: float, h: float) -> float:
    """Khổ tờ so với A1, tối đa 1. Bản A1 in ra A3 thì mọi thứ nhỏ đi một nửa: ngưỡng tính theo pt phải nhỏ theo."""
    k = max(w, h) / 2384
    return k if k < 0.97 else 1.0


def _sized(items: list, k: float) -> list:
    return [(i[0], *(v * k for v in i[1:5]), i[5], i[6] * k, *i[7:]) for i in items]


def diff_text(old: list, new: list, positional: bool = True, strip_x0: float | None = None, sizes: tuple = (1.0, 1.0)) -> dict:
    """old/new = items của extract (đã lọc Xref). positional=False khi bbox không tin được.
    strip_x0 = mép trái khung tên bản mới; có nó thì nhận ra và khử được việc đổi tỉ lệ khung nhìn.
    sizes = paper_of của tờ cũ, tờ mới: khác 1 thì so trên tờ đã đưa về khổ A1 rồi trả toạ độ về khổ thật."""
    ko, kn = sizes
    if ko != 1.0 or kn != 1.0:
        td = diff_text(_sized(old, 1 / ko), _sized(new, 1 / kn), positional, strip_x0 and strip_x0 / kn)
        back = lambda b, k: [round(v * k, 1) for v in b]
        for c in td["changed"] + td["moved"]:
            c["old"], c["new"] = back(c["old"], ko), back(c["new"], kn)
            if "dist" in c:
                c["dist"] = round(c["dist"] * kn, 1)
        for k, name in ((ko, "removed"), (kn, "added")):
            for i in td[name]:
                i["box"] = back(i["box"], k)
        td["offset"] = [round(v * kn, 2) for v in td["offset"]]
        if ko != kn or "scale" in td:
            td.update(scale=round(td.get("scale", 1.0) * kn / ko, 5), paper_scale=round(kn / ko, 5), strip_x0=strip_x0 or 1e9)
        return td
    sim = estimate_rescale(old, new, strip_x0) if positional and strip_x0 else None
    if sim is None:
        return _diff_text(old, new, positional)
    td = {"scale": round(sim[0], 5), "offset": [round(sim[1], 2), round(sim[2], 2)], "strip_x0": strip_x0}
    res = _diff_text([(o[0], *to_new(o[1:5], td), *o[5:]) for o in old], new, True)
    for c in res["changed"]:
        c["old"] = [round(v, 1) for v in to_old(c["old"], td)]
    for r in res["removed"]:
        r["box"] = [round(v, 1) for v in to_old(r["box"], td)]
    for m in res["moved"]:
        m["old"] = [round(v, 1) for v in to_old(m["old"], td)]
    return {**res, **td}


def _form(t: str) -> str:
    """Dạng của nhãn: số thành 9, chữ thành A. 'DN50' và 'DN100' cùng dạng, 'DN50' và 'WC' thì không."""
    return re.sub(r"[^\W\d_]+", "A", re.sub(r"\d+(?:[.,]\d+)*", "9", _WS.sub("", t)))


def _likeness(o, n, d: float, r: float, dx: float, dy: float) -> float:
    """Độ hợp của cặp (chữ cũ, chữ mới): gần nhau tới 1, giống nội dung tới 1,5. Hai chữ khác loại chỉ là "sửa" khi chồng tâm hoặc canh cùng một mép (trái, giữa hoặc phải) trên cùng một dòng, như một ô bảng ghi lại; không thì là bỏ + thêm."""
    a, b = norm(o[0]), norm(n[0])
    like = SequenceMatcher(None, a, b, autojunk=False).ratio()
    if a[:1].isalpha() and _form(a) == _form(b) and re.search(r"\d", a):
        like = max(like, 0.6 if re.match(r"[^\W\d_]+", a).group() == re.match(r"[^\W\d_]+", b).group() else 0.4)
    elif _form(a) == _form(b) == "9":
        like = max(like, 0.6)
    u, v = ({q for q in re.split(r"[\W_]+", t) if q[:1].isalpha() and len(q) > 1} for t in (a, b))
    if u and v:                                                       # cùng từ khoá: 'FCU' -> 'FCU-O-18-14', tên hệ thống viết dài thêm
        like = max(like, 0.8 * len(u & v) / min(len(u), len(v)))
    if like < 0.4 and d > SAME_TOL:
        if any(min(abs(n[k] - o[k] - t), abs(n[k + 2] - o[k + 2] - t), abs((n[k] + n[k + 2] - o[k] - o[k + 2]) / 2 - t)) > 2 for k, t in ((1, dx), (2, dy))):
            return 0.0
    return 1.001 - d / r + 1.5 * like


def _diff_text(old: list, new: list, positional: bool = True) -> dict:
    dx, dy, n_anchor = estimate_offset(old, new) if positional else (0.0, 0.0, 0)
    go, gn = defaultdict(list), defaultdict(list)
    for it in old:
        go[norm(it[0])].append(it)
    for it in new:
        gn[norm(it[0])].append(it)

    same = moved = 0
    moved_items, rem, add = [], [], []

    def greedy(o_list, n_list, tol):
        """Ghép tham lam theo khoảng cách (đã khử lệch trang), mỗi mục dùng một lần."""
        cand = []
        for i, o in enumerate(o_list):
            xo, yo = _center(o)
            for j, n in enumerate(n_list):
                xn, yn = _center(n)
                d = ((xn - xo - dx) ** 2 + (yn - yo - dy) ** 2) ** 0.5
                if d <= tol:
                    cand.append((d, i, j))
        used_o, used_n, picked = set(), set(), []
        for d, i, j in sorted(cand):
            if i in used_o or j in used_n:
                continue
            used_o.add(i); used_n.add(j)
            picked.append((d, i, j))
        return picked, used_o, used_n

    # Bước 1 — cùng chữ, CÙNG CHỖ
    for key in dict.fromkeys([*go, *gn]):                         # không dùng set: thứ tự của set đổi theo mỗi lần chạy
        o_list, n_list = list(go.get(key, ())), list(gn.get(key, ()))
        if not positional:
            k = min(len(o_list), len(n_list))
            same += k
            rem += o_list[k:]; add += n_list[k:]
            continue
        picked, used_o, used_n = greedy(o_list, n_list, SAME_TOL)
        same += len(picked)
        rem += [o for i, o in enumerate(o_list) if i not in used_o]
        add += [n for j, n in enumerate(n_list) if j not in used_n]

    # Bước 2 — cùng nội dung, chỉ khác cách ngắt dòng. Phải chạy TRƯỚC bước dời chỗ: nếu không,
    # một mảnh ("SINK") bị ghép dời chỗ với nhãn trùng chữ ở gần và nhóm không còn đủ để gộp.
    n_regrouped = 0
    if positional and rem and add:
        n_regrouped = _cancel_regrouped(rem, add, dx, dy)
        same += n_regrouped

    # Bước 3 — cùng chữ, DỜI CHỖ (trong bán kính MOVE_TOL)
    if positional and rem and add:
        ro, rn = defaultdict(list), defaultdict(list)
        for it in rem:
            ro[norm(it[0])].append(it)
        for it in add:
            rn[norm(it[0])].append(it)
        rem, add = [], []
        for key in dict.fromkeys([*ro, *rn]):
            o_list, n_list = ro.get(key, []), rn.get(key, [])
            picked, used_o, used_n = greedy(o_list, n_list, MOVE_TOL)
            for d, i, j in picked:
                moved += 1
                moved_items.append({"text": n_list[j][0], "old": o_list[i][1:5], "new": n_list[j][1:5],
                                    "dist": round(d, 1), "src": n_list[j][5]})
            rem += [o for i, o in enumerate(o_list) if i not in used_o]
            add += [n for j, n in enumerate(n_list) if j not in used_n]

    # Bước 4 — cả KHỐI dời xa hơn MOVE_TOL (bảng chú giải, cụm ghi chú bị chuyển chỗ)
    n_block = 0
    if positional and rem and add:
        for o, n, dist in _match_moved_blocks(rem, add, dx, dy):
            moved += 1
            n_block += 1
            moved_items.append({"text": n[0], "old": o[1:5], "new": n[1:5], "dist": dist, "src": n[5],
                                "block": True})

    # chữ bị thay tại chỗ: ghép (bỏ, thêm) theo độ hợp giảm dần, hợp = gần nhau + giống nội dung (đo 23/12: giải tối ưu cả tờ không hơn)
    changed = []
    if positional and rem and add:
        cand = []
        for i, o in enumerate(rem):
            xo, yo = _center(o)
            r = max(EDIT_RADIUS, 1.5 * (o[4] - o[2]))
            for j, n in enumerate(add):
                xn, yn = _center(n)
                d = ((xn - xo - dx) ** 2 + (yn - yo - dy) ** 2) ** 0.5
                if d <= r:
                    cand.append((d, r, i, j))
        uo, un = set(), set()
        for w, i, j in sorted(((_likeness(rem[i], add[j], d, r, dx, dy), i, j) for d, r, i, j in cand), key=lambda e: (-e[0], e[1], e[2])):
            if not w or i in uo or j in un:
                continue
            uo.add(i); un.add(j)
            changed.append({"old_text": rem[i][0], "new_text": add[j][0], "old": rem[i][1:5],
                            "new": add[j][1:5], "src": add[j][5]})
        rem = [o for i, o in enumerate(rem) if i not in uo]
        add = [n for j, n in enumerate(add) if j not in un]

    def slim(it):
        return {"text": it[0], "box": it[1:5], "src": it[5]}

    read = lambda b: (round(b[1] / 12), b[0], b[1])                  # thứ tự đọc: từ trên xuống, trái sang phải
    changed.sort(key=lambda c: read(c["new"]))
    rem.sort(key=lambda i: read(i[1:5]))
    add.sort(key=lambda i: read(i[1:5]))
    return {"offset": [dx, dy], "n_anchor": n_anchor, "positional": positional,
            "n_old": len(old), "n_new": len(new), "n_same": same, "n_moved": moved,
            "n_regrouped": n_regrouped, "n_block_moved": n_block,
            # khối dời xa giữ ĐỦ (để kiểm lại được), dời lẻ chỉ giữ 200 mục xa nhất
            "moved": [m for m in moved_items if m.get("block")]
            + sorted((m for m in moved_items if not m.get("block")), key=lambda m: (-m["dist"], read(m["new"])))[:200],
            "changed": changed, "removed": [slim(i) for i in rem], "added": [slim(i) for i in add]}


# ---------------------------------------------------------------- so hình

# Người dùng chốt 23/12/2026: đổi NÉT VẼ (màu, độ đậm) KHÔNG phải thay đổi. Thay đổi là hướng tuyến, kích thước,
# số lượng, cỡ ống. Nên chỉ so nét của HỆ (đen hoặc có màu); nền kiến trúc luôn là xám trung tính (đo 0.4-0.7).
_SKIP_LAYER = re.compile(r"TXT|TEXT|TITLE|BOR_|CLOUD|UPDATE\s*REV|LEADER|ANNO|GHICHU|KHUNG|DIM|SIZE|DEFPOINTS|VIEWPORT", re.I)
INK_ANY = 244           # kênh màu thấp nhất dưới ngưỡng này = có mực, kể cả vàng nhạt / xám nhạt
FILL_PT = 12            # mảng đặc rộng hơn ngần này là nền tô, không phải nét
LINE_TOL_PT = 1.5       # nét lệch trong khoảng này coi như trùng (0,5 mm trên giấy)
MIN_LINE_PT = 20.0      # vùng có tổng nét đổi ngắn hơn thì bỏ


def paper(page) -> float:
    return paper_of(page.rect.width, page.rect.height)


def _any_ink(page, dpi: float) -> np.ndarray:
    """Chỗ nào có mực, không phân biệt màu và độ đậm."""
    import cv2
    pix = page.get_pixmap(dpi=round(dpi), colorspace=pymupdf.csRGB, annots=False)
    img = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, 3)
    ink = (cv2.inRange(img, (INK_ANY,) * 3, (255,) * 3) == 0).astype(np.uint8)
    k = max(3, int(FILL_PT * paper(page) * dpi / 72))
    return ink & (1 - cv2.morphologyEx(ink, cv2.MORPH_OPEN, np.ones((k, k), np.uint8)))


def _drawings(page) -> list:
    """Nét của trang, đọc một lần rồi giữ trên chính trang đó (so hình và tìm mây dùng chung)."""
    if not hasattr(page, "_lp_drawings"):
        page._lp_drawings = page.get_cdrawings()
    return page._lp_drawings


@lru_cache(maxsize=None)
def _layer(name: str) -> str:
    return re.split(r"\||\$\d+\$", name)[-1]


@lru_cache(maxsize=None)
def is_system_stroke(color, layer: str) -> bool:
    """Nét của hệ cơ điện: đen hoặc có màu, không nằm ở lớp chữ / kích thước / khung tên / mây hiệu chỉnh."""
    if color is None or min(color) > 0.95:
        return False
    if max(color) - min(color) < 0.12 and max(color) > 0.3:
        return False
    return not _SKIP_LAYER.search(_layer(layer or ""))


def _system_lines(page, shape, s: float, text_boxes=()) -> tuple[np.ndarray, list[str]]:
    """Ảnh nhãn: mỗi điểm = 1 + chỉ số lớp của nét hệ vẽ qua đó, 0 = không có. Mọi nét rộng đúng 1 điểm ảnh."""
    import cv2
    lab = np.zeros(shape, np.int32)
    names: dict[str, int] = {}
    runs = []                                                    # [nhãn lớp, đoạn thẳng, đường nhiều đỉnh]; nét liền nhau cùng lớp vẽ một lượt
    for g in _drawings(page):
        layer = g.get("layer") or ""
        if not is_system_stroke(g.get("color") or g.get("fill"), layer):
            continue
        idx = names.setdefault(_layer(layer), len(names) + 1)
        if not runs or runs[-1][0] != idx:
            runs.append((idx, [], []))
        _, lines, segs = runs[-1]
        for it in g["items"]:
            if it[0] == "l":
                lines.append((*it[1], *it[2]))
            elif it[0] == "c":
                t = np.linspace(0, 1, 9)[:, None]
                p = [np.asarray(q, float) for q in it[1:5]]
                segs.append((1 - t) ** 3 * p[0] + 3 * (1 - t) ** 2 * t * p[1] + 3 * (1 - t) * t * t * p[2] + t ** 3 * p[3])
            elif it[0] == "re":
                x0, y0, x1, y1 = it[1]
                segs.append([(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)])
            elif it[0] == "qu":
                a, b, c, d = it[1]
                segs.append([a, b, d, c, a])
    grid = lambda q: np.round(np.clip(np.asarray(q, float) * s, -9999, 19999)).astype(np.int32)
    for idx, lines, segs in runs:
        if lines:
            cv2.polylines(lab, list(grid(lines).reshape(-1, 2, 2)), False, idx, 1)
        if segs:
            cv2.polylines(lab, [grid(q) for q in segs], False, idx, 1)
    for x0, y0, x1, y1 in text_boxes:
        lab[max(0, int(y0 * s)):int(y1 * s) + 1, max(0, int(x0 * s)):int(x1 * s) + 1] = 0
    return lab, list(names)


# ---------------------------------------------------------------- mây hiệu chỉnh của thiết kế

_CLOUD_LAYER = re.compile(r"CLOUD|UPDATE\s*REV", re.I)
_CLOUD_DATE = re.compile(r"(\d{1,2})\.(\d{1,2})\.(20\d\d)|(20\d\d)[. ](\d{1,2})[. ](\d{1,2})")
_CLOUD_REV = re.compile(r"REV\s*0*(\d+)", re.I)
_TRIANGLE = re.compile(r"0?\d|\d{6}\.\d+")


_REV_MARK = re.compile(r"REV\.?\s*\d+|\d{6}\.\d+", re.I)


def is_revision_mark(text: str, box, clouds: list) -> bool:
    """Chữ trong tam giác hiệu chỉnh (REV 01, 260518.1, hoặc 01 đứng cạnh một mây): dấu đợt phát hành, không phải nội dung."""
    t = text.strip()
    if _REV_MARK.fullmatch(t):
        return True
    x, y = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
    return bool(re.fullmatch(r"0\d", t)) and any(b[0] - 40 <= x <= b[2] + 40 and b[1] - 40 <= y <= b[3] + 40 for b in clouds)


def revision_clouds(page, items=()) -> list[dict]:
    """Mây thiết kế khoanh trên tờ: khung, REV và ngày ghi trong tên lớp CAD, số trong tam giác đứng cạnh."""
    import cv2
    parts = []
    for g in _drawings(page):
        layer = _layer(g.get("layer") or "")
        color = g.get("color") or g.get("fill")
        if _CLOUD_LAYER.search(layer) and color and min(color) < 0.95:
            parts.append(([float(v) for v in g["rect"]], layer))
    if not parts:
        return []
    h, w = int(page.rect.height) + 2, int(page.rect.width) + 2
    lab = np.zeros((h, w), np.uint8)
    for (x0, y0, x1, y1), _ in parts:
        cv2.rectangle(lab, (int(x0), int(y0)), (int(x1), int(y1)), 1, 1)
    _, comp = cv2.connectedComponents(cv2.dilate(lab, np.ones((9, 9), np.uint8)), connectivity=8)
    groups = defaultdict(lambda: [[1e9, 1e9, -1.0, -1.0], Counter()])
    for (x0, y0, x1, y1), layer in parts:
        b, c = groups[int(comp[min(max(int(y0), 0), h - 1), min(max(int(x0), 0), w - 1)])]
        b[:] = [min(b[0], x0), min(b[1], y0), max(b[2], x1), max(b[3], y1)]
        c[layer] += 1
    out = []
    for b, c in groups.values():
        if b[2] - b[0] < 20 or b[3] - b[1] < 12 or sum(c.values()) < 6:      # tam giác rời, vệt lẻ
            continue
        layer = c.most_common(1)[0][0]
        d, r = _CLOUD_DATE.search(layer), _CLOUD_REV.search(layer)
        date = ("" if not d else f"{int(d[1]):02d}/{int(d[2]):02d}/{d[3]}" if d[1] else f"{int(d[6]):02d}/{int(d[5]):02d}/{d[4]}")
        tags = [i for i in items if _TRIANGLE.fullmatch(i[0].strip())
                and b[0] - 30 <= (i[1] + i[3]) / 2 <= b[2] + 30 and b[1] - 30 <= (i[2] + i[4]) / 2 <= b[3] + 30]
        out.append({"box": [round(v, 1) for v in b], "layer": layer, "rev": f"REV{int(r[1]):02d}" if r else "", "date": date,
                    "tag": max((t[0].strip() for t in tags), key=len, default="")})
    return sorted(out, key=lambda c: (c["box"][1], c["box"][0]))


def diff_clouds(old: list[dict], new: list[dict], td: dict) -> dict:
    """Mây có ở cả hai bản (cùng chỗ) là của đợt TRƯỚC; mây chỉ có ở bản mới là chỗ thiết kế nói đã sửa đợt này."""
    boxes = [to_new(c["box"], td) for c in old]

    def seen(b):
        for o in boxes:
            iw, ih = min(b[2], o[2]) - max(b[0], o[0]), min(b[3], o[3]) - max(b[1], o[1])
            if iw > 0 and ih > 0:
                inter = iw * ih
                if inter / ((b[2] - b[0]) * (b[3] - b[1]) + (o[2] - o[0]) * (o[3] - o[1]) - inter) >= 0.7:
                    return True
        return False
    fresh = [c for c in new if not seen(c["box"])]
    return {"new": fresh, "old_boxes": [c["box"] for c in old], "n_old": len(old), "n_kept": len(new) - len(fresh)}


def diff_raster(page_old, page_new, offset=(0.0, 0.0), dpi: int = 144, min_line_pt: float = MIN_LINE_PT,
                max_regions: int = 1000, scale: float = 1.0, text_old=(), text_new=()) -> dict:
    """So HÌNH của hệ cơ điện: nét hệ có ở bản này mà bản kia không có mực nào tại chỗ đó.
    Đổi màu / độ đậm, nền kiến trúc, khung tờ, mây hiệu chỉnh, chữ: không tính (chữ có diff_text)."""
    import cv2
    size = paper(page_new)
    dpi = round(dpi / size)
    s, min_line_pt = dpi / 72.0, min_line_pt * size
    ink_o, ink_n = _any_ink(page_old, dpi), _any_ink(page_new, dpi)
    lab_o, names_o = _system_lines(page_old, ink_o.shape, s, text_old)
    lab_n, names_n = _system_lines(page_new, ink_n.shape, s, text_new)
    h, w = ink_n.shape
    k3, kt = np.ones((3, 3), np.uint8), int(2 * round(LINE_TOL_PT * size * s) + 1)
    lab_o[cv2.dilate(ink_o, k3) == 0] = 0                        # nét bị che / cắt khung nhìn thì coi như không có
    lab_n[cv2.dilate(ink_n, k3) == 0] = 0
    m = np.float32([[scale, 0, offset[0] * s], [0, scale, offset[1] * s]])      # đưa bản cũ về hệ bản mới
    warp = lambda a: cv2.warpAffine(a, m, (w, h), flags=cv2.INTER_NEAREST, borderValue=0)
    ink_o = warp(ink_o)
    lab_o = warp(lab_o.astype(np.float32)).astype(np.int32)
    near = np.ones((kt, kt), np.uint8)
    added = ((lab_n > 0) & (cv2.dilate(ink_o, near) == 0)).astype(np.uint8)
    removed = ((lab_o > 0) & (cv2.dilate(ink_n, near) == 0)).astype(np.uint8)
    if scale != 1.0:                                             # phóng to làm nét dày thêm: tính về 1 điểm
        removed_len = 1.0 / max(scale, 1.0)
    else:
        removed_len = 1.0
    union = int(((lab_n > 0) | (lab_o > 0)).sum()) or 1
    both = added | removed
    n, comp = cv2.connectedComponents(cv2.dilate(both, np.ones((int(9 * size * s) | 1, int(9 * size * s) | 1), np.uint8)), connectivity=8)
    ys, xs = np.nonzero(both)
    ids = comp[ys, xs]
    order = np.argsort(ids, kind="stable")
    ys, xs, ids = ys[order], xs[order], ids[order]
    cuts = np.flatnonzero(np.diff(ids)) + 1
    regions = []
    for yy, xx in zip(np.split(ys, cuts), np.split(xs, cuts)):
        if not len(yy):
            continue
        a, r = added[yy, xx] > 0, removed[yy, xx] > 0
        n_a, n_r = int(a.sum()), int(round(r.sum() * removed_len))
        if (n_a + n_r) / s < min_line_pt:
            continue
        lay = Counter(names_n[v - 1] for v in lab_n[yy[a], xx[a]] if v)
        lay.update(names_o[v - 1] for v in lab_o[yy[r], xx[r]] if v)
        regions.append({"box": [round(float(v) / s, 1) for v in (xx.min(), yy.min(), xx.max() + 1, yy.max() + 1)],
                        "added_px": n_a, "removed_px": n_r, "added_pt": round(n_a / s, 1), "removed_pt": round(n_r / s, 1),
                        "layers": [k for k, _ in lay.most_common(3)],
                        "type": "them" if n_a > 3 * n_r else "bot" if n_r > 3 * n_a else "sua"})
    regions.sort(key=lambda r: (-(r["added_px"] + r["removed_px"]), r["box"]))
    n_add, n_rem = sum(r["added_px"] for r in regions), sum(r["removed_px"] for r in regions)
    return {"dpi": dpi, "size": round(size, 3), "ink_union_px": union, "added_px": n_add, "removed_px": n_rem,
            "change_pct": round(100.0 * (n_add + n_rem) / union, 3),
            "n_regions": len(regions), "regions": regions[:max_regions]}


def geo_text(geo: list[dict]) -> str:
    """Một dòng nói tuyến / thiết bị đổi kiểu gì. Độ dài là NÉT VẼ, không phải mét ống (ống hai nét tính cả hai)."""
    add, rem = sum(g.get("added_pt", 0) for g in geo), sum(g.get("removed_pt", 0) for g in geo)
    k = next((g["m_per_pt"] for g in geo if g.get("m_per_pt")), None)
    fmt = (lambda v: f"{v * k:.1f} m".replace(".", ",")) if k else (lambda v: f"{v * 25.4 / 72:.0f} mm trên giấy")
    what = "THÊM" if add > 3 * rem else "BỎ" if rem > 3 * add else "DỜI / ĐỔI HƯỚNG"
    parts = [f"thêm {fmt(add)}"] * (add > 0) + [f"bỏ {fmt(rem)}"] * (rem > 0)
    layers = list(dict.fromkeys(x for g in geo for x in g.get("layers", ()) if x))[:3]
    return f"{what} tuyến / thiết bị (nét {', '.join(parts)})" + (f" · lớp {', '.join(layers)}" if layers else "")


def cloud_text(c: dict) -> str:
    bits = [x for x in (c.get("rev"), c.get("date"), f"tam giác {c['tag']}" if c.get("tag") else "") if x]
    return "Mây thiết kế" + (f" {' · '.join(bits)}" if bits else "")


# ---------------------------------------------------------------- tô PDF

def write_highlight_pdf(new_pdf_path, out_path, text_diff: dict, raster: dict | None, header: str,
                        max_marks: int = 600, clouds=()) -> int:
    """Xuất PDF = tờ MỚI (nguyên vector) + khung tô sai khác dạng chú thích (bấm vào thấy cũ -> mới)."""
    src = pymupdf.open(new_pdf_path)
    sp = src[0]
    if sp.rotation:
        sp.remove_rotation()
    out = pymupdf.open()
    page = out.new_page(width=sp.rect.width, height=sp.rect.height)
    fastpdf.show_page(page, page.rect, src)
    n = 0

    def mark(box, color, title, content, pad=2.0, dashes=None, width=1.2):
        nonlocal n
        if n >= max_marks:
            return
        r = pymupdf.Rect(box[0] - pad, box[1] - pad, box[2] + pad, box[3] + pad) & page.rect
        if r.is_empty or r.width < 0.5 or r.height < 0.5:
            return
        an = page.add_rect_annot(r)
        an.set_colors(stroke=color)
        an.set_border(width=width, dashes=dashes)
        an.set_info(title=title, content=content)
        an.set_opacity(0.9)
        an.update()
        n += 1

    if raster:
        for g in raster["regions"]:
            mark(g["box"], COLOR_GEOMETRY, "Tuyến / thiết bị", geo_text([g]), pad=3.0, dashes=[3, 2], width=0.8)
    for c in clouds:
        mark(c["box"], COLOR_CLOUD, "Mây thiết kế", cloud_text(c), pad=5.0, width=2.0)
    for c in text_diff["changed"]:
        mark(c["new"], COLOR_CHANGED, "SỬA", f"Cũ: {c['old_text']}\nMới: {c['new_text']}")
    for a in text_diff["added"]:
        mark(a["box"], COLOR_ADDED, "THÊM", a["text"])
    for r in text_diff["removed"]:
        mark(to_new(r["box"], text_diff), COLOR_REMOVED, "BỎ", f"Bản cũ có: {r['text']}",
             dashes=[2, 2])

    legend = (f"{header}   |   xanh lá = THÊM ({len(text_diff['added'])})   xanh dương = SỬA "
              f"({len(text_diff['changed'])})   đỏ nét đứt = BỎ ({len(text_diff['removed'])})   "
              f"tím = tuyến / thiết bị đổi ({raster['n_regions'] if raster else 0})   "
              f"xanh đậm = mây thiết kế khoanh đợt này ({len(clouds)})")
    box = pymupdf.Rect(20, 6, page.rect.width - 20, 24)
    page.draw_rect(box, color=(0.04, 0.31, 0.85), fill=(1, 1, 1), width=0.8)
    font = r"C:\Windows\Fonts\arial.ttf"            # cần font Unicode để in được tiếng Việt
    kw = {"fontname": "lpuni", "fontfile": font} if os.path.isfile(font) else {"fontname": "helv"}
    page.insert_textbox(box + (6, 3, -6, 0), legend, fontsize=8.5, color=(0.04, 0.15, 0.25), **kw)
    fastpdf.searchable(out)
    out.save(out_path, garbage=3, deflate=True)
    out.close(); src.close()
    return n
