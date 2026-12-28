# -*- coding: utf-8 -*-
"""Tầng GHÉP CẶP — tờ nào của bộ cũ ứng với tờ nào của bộ mới.

Hai tầng, mỗi tờ chỉ được dùng MỘT lần (học từ BoqCompareService của skill boq):
  Tầng 1  cùng khoá số hiệu  bộ môn-số-khu  (bỏ tiền tố PRJ và lần phát hành)
  Tầng 2  số hiệu đã đổi nhưng TÊN BẢN VẼ trùng (đổi số) — chỉ trong cùng bộ môn
  Tầng 3  (chỉ khi hồ sơ dự án bật match_by_content) số và tên đều khác nhưng CHỮ trên tờ trùng phần lớn

Trạng thái của một dòng:
  khong_doi      cùng SHA-256
  co_thay_doi    cùng số hiệu, nội dung khác (so chi tiết ở diff.py)
  doi_so         ghép được bằng tên, số hiệu khác
  moi            chỉ có ở bộ mới
  bo             chỉ có ở bộ cũ, khu của nó VẪN nằm trong phạm vi bộ mới
  ngoai_pham_vi  chỉ có ở bộ cũ, khu của nó KHÔNG có trong bộ mới (không coi là bị bỏ)
  khong_doc_duoc tệp cùng số ở bộ kia hỏng hoặc có mật khẩu nên không so được; trường `unreadable` ghi tệp và lý do

Dự án tự suy số bản vẽ (có words_of): nhiều tờ cùng số thì xét bộ môn, tên tệp và chữ trên tờ rồi mới ghép (same_number); trang PDF gộp không đọc được số thì
căn theo thứ tự trang và chữ (in_order).
"""
from __future__ import annotations

import re
from collections import Counter, defaultdict
from difflib import SequenceMatcher
from functools import lru_cache
from pathlib import Path

import numpy as np

from .numbering import _code, plain

_WS = re.compile(r"\s+")
_NOISE = re.compile(r"[^0-9A-ZÀ-Ỹ ]+")


def norm_title(s: str) -> str:
    return _WS.sub(" ", _NOISE.sub(" ", (s or "").upper())).strip()


def _title_of(row: dict) -> str:
    return norm_title(row.get("tb", {}).get("title", ""))


def word_set(texts) -> set:
    """Tập chữ của một tờ để ghép theo nội dung: giữ nguyên mã có gạch nối (GRILLE-42-0), bỏ số thuần và chữ ngắn hơn 3 ký tự."""
    return {w for t in texts for w in (x.strip(".,;:()[]\"'") for x in t.upper().split()) if len(w) >= 3 and any(c.isalpha() for c in w)}


def own_words(r: dict, words) -> set:
    """Chữ của tờ, bỏ số bản vẽ của chính nó: hai tờ khác số thì chữ này luôn khác, giữ lại là làm lệch phép so các tờ điển hình.
    Chỉ bỏ cụm mã đứng đầu tên tệp: mã còn lại trong tên ("M-101 So do tu DB-01") là thứ phân biệt tờ này với tờ kia."""
    stem = r.get("stem") or ""
    own = {r["sid"].get("number") or r.get("key") or "", r["tb"].get("drawing_no") or "", _code(plain(stem)), stem if len(stem.split()) == 1 else ""}
    return set(words) - {w.strip(".,;:()[]\"'") for x in own for w in x.upper().split()}


def same_ratio(a, b):
    """Tỉ lệ chữ chung / hợp của hai tập chữ. None = một trong hai tờ gần như không có chữ, không kết luận được."""
    return len(a & b) / len(a | b) if len(a) >= 8 and len(b) >= 8 else None


def _same_group(a: dict, b: dict) -> bool:
    return a["group"] == b["group"] or "Khác" in (a["group"], b["group"])


def by_content(rest_old: list, rest_new: list, words_of, least: float = 0.5, margin: float = 0.1, sim=None) -> list:
    """Cặp tờ có tập chữ giống nhau nhất ở cả hai chiều: tỉ lệ chung / hợp ≥ least và hơn tờ giống thứ nhì ít nhất margin.
    Không đủ chắc thì để riêng thành tờ mới / tờ bỏ, không ghép bừa."""
    sim = sim or (lambda o, n: same_ratio(words_of(o), words_of(n)))
    row = [[(sim(o, n) or 0.0) if _same_group(o, n) else 0.0 for n in rest_new] for o in rest_old]
    col = [sorted((line[k] for line in row), reverse=True) for k in range(len(rest_new))]
    out = []
    for o, line in zip(rest_old, row):
        top = sorted(range(len(line)), key=lambda k: -line[k])[:2]
        if not top or line[top[0]] < least or (len(top) > 1 and line[top[0]] - line[top[1]] < margin):
            continue
        s, back = line[top[0]], col[top[0]]
        if back[0] > s or (len(back) > 1 and back[0] - back[1] < margin) or not _same_topic(o, rest_new[top[0]]):
            continue
        out.append((round(s, 3), o, rest_new[top[0]]))
    return out


def _day(r: dict) -> tuple:
    m = re.search(r"(\d{1,2})[-/.](\d{1,2})[-/.](\d{2,4})", r["tb"].get("issue_date") or "")
    return (int(m[3]) % 100, int(m[2]), int(m[1])) if m else tuple(r["sid"].get("day") or (0, 0, 0))


def _newest(r: dict) -> tuple:
    """Bản nào thay bản nào khi một bộ có nhiều tệp cùng số: lần phát hành lớn hơn, rồi ngày ghi trên khung tên muộn hơn, rồi tệp riêng hơn trang trong PDF gộp."""
    rev = str(r["sid"].get("rev") or "").upper()
    rank = (1, int(rev)) if rev.isdigit() else (0, ord(rev[0])) if rev else (-1, 0)
    return rank, _day(r), not r.get("page_no")


# ------------------------------------------------------------------ nhiều tờ mang cùng một số (dự án tự suy số, dùng chung cho PDF và CAD)

def _supersedes(a: dict, b: dict, sim) -> bool:
    """a, b cùng số trong MỘT bộ. True = hai bản của cùng một tờ, chỉ cần giữ bản mới hơn. Bỏ nhầm là mất tờ, so thừa chỉ tốn công, nên phải đủ bằng chứng:
    cùng thư mục, cùng tên tệp sau khi bỏ REV / ngày, chữ giống nhau, VÀ lần phát hành ghi rõ REV khác nhau hoặc ngày khác nhau. Trang của PDF gộp và tệp riêng chỉ là một khi chữ trùng hết, khác một chữ là phải so cả hai. Đuôi mơ hồ (R1, V2, "(1)") không phải bằng chứng: có thể là khối nhà R1, chi tiết (1)."""
    if not _same_group(a, b):
        return False
    if a["sha256"] and a["sha256"] == b["sha256"]:
        return True
    s = sim(a, b)
    if bool(a.get("page_no")) != bool(b.get("page_no")):
        return s == 1.0
    if _folder(a) != _folder(b) or any(a["sid"].get(k, "") != b["sid"].get(k, "") for k in ("name", "tail")):
        return False
    if (a["sid"].get("rev_sure") or b["sid"].get("rev_sure")) and a["sid"]["rev"] != b["sid"]["rev"]:
        return s is None or s >= 0.5
    return s is not None and s >= 0.5 and _day(a) != _day(b) and any(_day(a)) and any(_day(b))


def newest_only(rows: list, sim) -> tuple:
    """(các tờ được giữ, [(bản giữ, [bản cũ hơn bị thay])]) trong các tờ cùng số của một bộ."""
    keep: list = []
    for r in sorted(rows, key=_newest, reverse=True):
        boss = next((k for k in keep if _supersedes(k[0], r, sim)), None)
        boss[1].append(r) if boss else keep.append((r, []))
    return [k for k, _ in keep], [(k, rest) for k, rest in keep if rest]


def same_number(olds: list, news: list, sim) -> tuple:
    """Ghép các tờ mang CÙNG một số. Trả ([(cũ, mới, xung_đột)], cũ còn lại, mới còn lại). Bản cũ hơn trong cùng một bộ đã được newest_only gạt ra trước.
    Xếp theo điểm: cùng tên tệp, chữ giống nhau, cùng thư mục, cùng bộ môn, cùng lần phát hành; mỗi tờ dùng một lần."""
    olds, news = (sorted(rows, key=_newest, reverse=True) for rows in (olds, news))
    single = len(olds) == 1 and len(news) == 1

    def allowed(o, n):
        s = sim(o, n) if not _same_group(o, n) or not single or o["sid"].get("tail", "") != n["sid"].get("tail", "") else None
        if not _same_group(o, n):                           # hai bộ môn dùng chung dãy số: chỉ là một tờ khi chữ gần như trùng
            return s is not None and s >= 0.5
        return s is None or s >= 0.5 or _stem(o) == _stem(n)

    def score(o, n):
        return (2 * (_stem(o) == _stem(n)) + 3 * (sim(o, n) or 0.0) + (_folder(o) == _folder(n)) + (o["group"] == n["group"]) + 0.5 * (o["sid"]["rev"] == n["sid"]["rev"]))
    todo = [(o, n) for o in olds for n in news if allowed(o, n)]
    todo = todo if single else sorted(todo, key=lambda t: -score(*t))
    out, uo, un = [], set(), set()
    for o, n in todo:
        if o["rel"] not in uo and n["rel"] not in un:
            uo.add(o["rel"]); un.add(n["rel"])
            out.append((o, n, False))
    left = [n for n in news if n["rel"] not in un]
    if len(uo) == len(olds):                                # bộ mới dư tờ cùng số mà không biết tờ nào mới hơn: so cả hai với tờ cũ, để người xem quyết
        for n in left:
            near = max(((sim(o, n) or 0.0, k) for k, o in enumerate(olds) if _same_group(o, n)), default=(0.0, 0))
            if near[0] >= 0.5:
                un.add(n["rel"])
                out.append((olds[near[1]], n, True))
    return out, [o for o in olds if o["rel"] not in uo], [n for n in news if n["rel"] not in un]


def _best_pairs(w):
    """Ghép một-một có tổng điểm lớn nhất trên ma trận điểm ≥ 0 (thuật toán Hungary, đường tăng ngắn nhất). Trả [(hàng, cột)] có điểm > 0."""
    flip = w.shape[0] > w.shape[1]
    c = -(w.T if flip else w)
    n, m = c.shape
    u, v, at = np.zeros(n + 1), np.zeros(m + 1), np.zeros(m + 1, int)         # at[cột] = hàng đang giữ cột đó, đếm từ 1; cột 0 là chỗ tạm
    for i in range(1, n + 1):
        at[0], j = i, 0
        dist, via, done = np.full(m + 1, np.inf), np.zeros(m + 1, int), np.zeros(m + 1, bool)
        while at[j]:
            done[j] = True
            step = np.concatenate(([np.inf], c[at[j] - 1] - u[at[j]] - v[1:]))
            near = ~done & (step < dist)
            dist[near], via[near] = step[near], j
            k = int(np.argmin(np.where(done, np.inf, dist)))
            d = dist[k]
            u[at[done]] += d
            v[done] -= d
            dist[~done] -= d
            j = k
        while j:
            at[j] = at[via[j]]
            j = via[j]
    got = [(at[j] - 1, j - 1) for j in range(1, m + 1) if at[j]]
    return [(int(a), int(b)) for a, b in ((b, a) if flip else (a, b) for a, b in got) if w[a, b] > 0]


def renumbered(olds: list, news: list, number, sim, free: bool = False) -> list:
    """Dãy số bị dồn (chèn một tờ ở đầu, các tờ sau tăng một số) hoặc hoán đổi: số cũ nay thuộc về tờ khác nên không được ghép theo số.
    Trả [(cũ, mới, cách)]. Điểm một cặp = tỉ lệ chữ chung + 0,5 nếu trùng tên bản vẽ. Tìm cách ghép có tổng điểm lớn nhất cho CẢ BỘ rồi so với cách giữ theo số;
    hai cách chỉ khác nhau ở vài chuỗi tờ rời nhau, mỗi chuỗi xét riêng: tổng điểm phải hơn cách giữ theo số ít nhất 0,03 mới dời cả chuỗi, không đủ thì giữ theo số.
    Chuỗi chỉ dời một tờ thì bằng chứng yếu hơn: cặp đó phải hơn hẳn mọi cặp khác của cả hai tờ, và số này không được là số kia thêm đuôi (bản sao).
    free = True: nhận cả cặp mà số cũ đã mất và số mới chưa từng có (bên PDF các cặp này do tầng 2, tầng 3 lo)."""
    n_old, n_new = (Counter((r["group"], _name(r)) for r in rows) for rows in (olds, news))
    named = lambda o, n: bool(_name(o)) and _name(o) == _name(n)
    only = lambda o, n: named(o, n) and n_old[o["group"], _name(o)] == 1 == n_new[n["group"], _name(n)]
    same = lambda o, n: bool(o["sha256"]) and o["sha256"] == n["sha256"]
    near = lambda o, n: s if (s := sim(o, n)) is not None else 1.0 if same(o, n) else None
    weigh = lambda o, n: (near(o, n) or 0.0) + 0.5 * named(o, n) if _same_group(o, n) else 0.0
    new_of, old_of = defaultdict(list), defaultdict(list)
    for d, rows in ((new_of, news), (old_of, olds)):
        for r in rows:
            d[number(r)].append(r)
    if not free and not set(new_of) & set(old_of):
        return []
    sure = {id(r) for k in set(new_of) & set(old_of) for o in old_of[k] for n in new_of[k] if _same_group(o, n) and (only(o, n) or _name(o) == _name(n) and near(o, n) == 1.0) for r in (o, n)}
    extra = lambda a, b: a != b and bool(re.search(rf"(?<!\d){re.escape(b)}(?!\d)", a))         # "M-101-CU", "M-101X", "OLD-M-101" là số "M-101" thêm chữ
    copies = {id(r) for d in (old_of, new_of) for k in d if (b := _OLD_COPY.sub("", k)) != k and b in d for r in d[k]}       # bản sao cũ còn sót không được tham gia dồn số
    all_old, all_new = olds, news
    olds, news = ([r for r in rows if id(r) not in sure and id(r) not in copies] for rows in (olds, news))
    if not olds or not news:
        return []
    raw, score = np.zeros((len(olds), len(news))), np.zeros((len(olds), len(news)))        # raw: mọi cặp, để đo chênh lệch; score: chỉ cặp được phép ghép
    text = np.zeros_like(raw)
    keep = np.array([[number(o) == number(n) for n in news] for o in olds])
    for i, o in enumerate(olds):
        for j, n in enumerate(news):
            if not _same_group(o, n):
                continue
            s = near(o, n)
            text[i, j], raw[i, j] = s or 0.0, (s or 0.0) + 0.5 * named(o, n)
            if keep[i, j]:
                score[i, j] = raw[i, j] + 1e-3              # bằng điểm thì giữ theo số
            elif (only(o, n) if s is None else s >= 0.5) and (_same_topic(o, n) or s == 1.0 and same(o, n)):
                score[i, j] = raw[i, j]
    best, stay = _best_pairs(score), _best_pairs(np.where(keep, score, 0.0))
    link = defaultdict(list)                                # chuỗi = các cặp nối nhau qua một tờ chung, lấy xen kẽ từ hai cách ghép
    for tag, pairs in (("best", set(best) - set(stay)), ("stay", set(stay) - set(best))):
        for i, j in pairs:
            link["o", i].append((tag, i, j)); link["n", j].append((tag, i, j))
    out, seen = [], set()
    for start in list(link):
        todo, chain = [start], set()
        while todo:
            x = todo.pop()
            if x in seen:
                continue
            seen.add(x)
            for tag, i, j in link[x]:
                chain.add((tag, i, j)); todo += [("o", i), ("n", j)]
        move, was = [(i, j) for t, i, j in chain if t == "best"], [(i, j) for t, i, j in chain if t == "stay"]
        if not move or not free and not any(number(olds[i]) in new_of or number(news[j]) in old_of for i, j in move):
            continue
        more = max(0, len(move) - len(was)) * max(raw[c] for c in move)         # ghép thêm được một tờ chưa phải bằng chứng là tờ đó đúng
        gain = sum(raw[c] for c in move) - sum(raw[c] for c in was) - more
        exact = all(text[c] == 1.0 for c in move)
        ok = gain >= (1e-9 if exact else 0.03)
        if len(move) == 1:
            i, j = move[0]
            a, b = number(olds[i]), number(news[j])
            fits = lambda o, n: (extra(a, b) or extra(b, a)) and _same_topic(o, n) and _same_group(o, n) and (near(o, n) or 0.0) >= 0.5       # "M-101-X" giống tờ cũ hơn cả "M-101" đã sửa: bản sao, không được giành cặp cùng số
            rest = max([weigh(olds[i], n) for n in all_new if n is not news[j]] + [weigh(o, news[j]) for o in all_old if o is not olds[i]], default=0.0)
            ok = raw[i, j] - rest >= (1e-9 if exact else 0.1) and not any(fits(olds[i], n) for n in new_of[number(olds[i])]) and not any(fits(o, news[j]) for o in old_of[number(news[j])])
        if ok:
            out += [(olds[i], news[j], "ten_ban_ve" if named(olds[i], news[j]) else "noi_dung") for i, j in move if not keep[i, j]]
    return out


_OLD_COPY = re.compile(r"[-_. ]+(?:(?:BAN[-_ ])?CU|OLD|BAK|BACKUP|COPY|SAO|HUY|VOID|SUPERSEDED|PREV(?:IOUS)?)$|^(?:(?:BAN[-_ ])?CU|OLD|BAK|BACKUP|COPY(?:[-_. ]+OF)?|BAN[-_ ]SAO)[-_. ]+")
_ISSUE = re.compile(r"[(\[]\s*(?:(?:PHÁT HÀNH\s*)?(?:LẦN|LAN)[ ._-]*\d{1,2}|REV(?:ISION)?[ ._-]*(?:\d{1,2}|[A-Z]))\s*[)\]]|(?<!\w)(?:PHÁT HÀNH\s*)?LẦN\s*\d{1,2}\s*$|(?<!\w)REV(?:ISION)?[ ._-]*(?:\d{1,2}|[A-Z])\s*$")


@lru_cache(maxsize=None)
def _norm_name(title: str) -> str:
    t = plain(norm_title(_ISSUE.sub(" ", title.upper())))
    return re.sub(r"\bMB\b", "MAT BANG", re.sub(r"\b0+(?=\d)", "", t))


def _name(r: dict) -> str:
    """Tên bản vẽ để so: bỏ dấu tiếng Việt, lần phát hành ghi trong tên và số 0 đứng đầu ("TẦNG 01 (LẦN 2)" = "TẦNG 1")."""
    return _norm_name(r.get("tb", {}).get("title") or "")


def _same_topic(o: dict, n: dict) -> bool:
    """Hai tờ KHÁC SỐ có thể là một tờ không, xét theo tên: thiếu tên, trùng tên, hoặc tên này chỉ thêm chữ so với tên kia. Có chữ bị thay ("CHÁY" | "KHÓI", "TẦNG 10" | "TẦNG 11",
    "LIGHTING" | "LIGHTNING") là hai tờ khác nhau: báo nhầm một tờ đổi số là giấu mất một tờ bị bỏ, còn tách riêng thì người xem vẫn thấy cả hai."""
    a, b = _name(o).split(), _name(n).split()
    ops = {op for op, *_ in SequenceMatcher(None, a, b, autojunk=False).get_opcodes()} - {"equal"}
    return not a or not b or not ops or len(ops) == 1 and "replace" not in ops


def _stem(r: dict) -> tuple:
    return (r.get("stem") or "").upper(), r.get("page_no") or 0


def _folder(r: dict) -> str:
    return str(Path(r.get("src_rel") or r["rel"]).parent).upper()


def in_order(olds: list, news: list, words_of, least: float = 0.15) -> list:
    """Trang PDF gộp không đọc được số: căn hai dãy trang theo thứ tự sao cho tổng độ giống lớn nhất (như so hai chuỗi), nên chèn hay bỏ một trang không làm lệch các trang sau.
    Chữ có ở quá nửa số trang (khung tên, tên dự án) không tính. Trang không có chữ ở cả hai bên chỉ ghép theo vị trí còn lại."""
    if not olds or not news:
        return []
    wo, wn = [words_of(r) for r in olds], [words_of(r) for r in news]
    for w in (wo, wn):
        if len(w) >= 4:
            c = Counter(x for s in w for x in s)
            common = {x for x, k in c.items() if k * 2 > len(w)}
            w[:] = [s - common if len(s - common) >= 8 else s for s in w]

    def gain(i, j):
        s = same_ratio(wo[i], wn[j])
        if s is None:
            return 0.05 if len(wo[i]) < 8 and len(wn[j]) < 8 else 0.0
        t = _title_of(olds[i])
        return s + 0.1 * bool(t and t == _title_of(news[j])) if s >= least else 0.0
    g = [[gain(i, j) for j in range(len(news))] for i in range(len(olds))]
    best = [[0.0] * (len(news) + 1) for _ in range(len(olds) + 1)]
    for i in range(len(olds) - 1, -1, -1):
        for j in range(len(news) - 1, -1, -1):
            best[i][j] = max(best[i + 1][j], best[i][j + 1], g[i][j] + best[i + 1][j + 1] if g[i][j] else 0.0)
    out, i, j = [], 0, 0
    while i < len(olds) and j < len(news):
        if g[i][j] and best[i][j] == g[i][j] + best[i + 1][j + 1]:
            out.append((olds[i], news[j])); i += 1; j += 1
        elif best[i][j] == best[i + 1][j]:
            i += 1
        else:
            j += 1
    return out


def _named(rows: list, used: set, name: str, number, side: str) -> dict:
    """Tờ người dùng gọi bằng số bản vẽ. Số lấy cả tên tệp ("P-105 MAT BANG...") thì nhận phần mã đứng đầu, miễn chỉ một tờ khớp."""
    free = [r for r in rows if r["rel"] not in used]
    hit = [r for r in free if name.upper() in (number(r).upper(), r["key"].upper(), r["rel"].upper())] or [r for r in free if re.match(re.escape(name) + r"(?=[\s_-]+[^\W\d])", number(r), re.I)]
    if len(hit) != 1:
        raise ValueError(f"--ghep: {'không thấy tờ' if not hit else f'có {len(hit)} tờ cùng số'} {name} ở bộ {side}")
    return hit[0]


def pair(old_rows: list[dict], new_rows: list[dict], rename_threshold: float = 0.93, words_of=None, forced=()) -> dict:
    old_ok = [r for r in old_rows if not r.get("error")]
    new_ok = [r for r in new_rows if not r.get("error")]
    old_bad, new_bad = [r for r in old_rows if r.get("error")], [r for r in new_rows if r.get("error")]
    pairs: list[dict] = []
    crowded: dict = {}                              # số có từ hai tờ trở lên trong một bộ: khoá phải thêm đuôi tên tệp hoặc bộ môn cho người đọc phân biệt
    duplicates = []                                 # tờ có nhiều bản trong một bộ: giữ bản mới nhất, các bản kia chỉ liệt kê, không thành "tờ bị bỏ"
    used_old, used_new = set(), set()
    number = (lambda r: r["sid"].get("number") or r["key"]) if words_of else (lambda r: r["key"])

    def add(key, o, n, status, how, **more):
        used_old.add(o["rel"]); used_new.add(n["rel"])
        pairs.append({**_row(key, o, n, status, how), **more})

    def same_key(o, n):
        return "khong_doi" if o["sha256"] == n["sha256"] else "co_thay_doi"

    for a, b in forced:                             # cặp người dùng chỉ định (--ghep CŨ=MỚI) đi trước mọi luật ghép
        o, n = _named(old_ok, used_old, a, number, "CŨ"), _named(new_ok, used_new, b, number, "MỚI")
        add(n["key"], o, n, "doi_so" if number(o) != number(n) else same_key(o, n), "chi_dinh")
    old_ok, new_ok = [r for r in old_ok if r["rel"] not in used_old], [r for r in new_ok if r["rel"] not in used_new]

    by_old, by_new = defaultdict(list), defaultdict(list)
    weak = [[r for r in rows if words_of and r["sid"].get("weak")] for rows in (old_ok, new_ok)]
    for d, rows in ((by_old, old_ok), (by_new, new_ok)):
        for r in rows:
            if not (words_of and r["sid"].get("weak")):
                d[number(r)].append(r)

    # Tầng 1 — cùng khoá
    if words_of:
        read = lru_cache(maxsize=None)(lambda i: own_words(seen_rows[i], words_of(seen_rows[i])))
        seen_rows = {id(r): r for r in old_ok + new_ok}
        sim = lambda a, b: same_ratio(read(id(a)), read(id(b)))
        gone = set()
        for side, d in (("old", by_old), ("new", by_new)):          # gạt bản cũ hơn trước khi xét dồn số, kẻo Rev A còn sót bị coi là một tờ đã đổi số
            for key in sorted(d):
                d[key], dropped = newest_only(d[key], sim)
                for kept, rest in dropped:
                    duplicates.append({"release": side, "key": key, "files": [_label(x) for x in [kept] + rest], "kept": _label(kept)})
                    gone |= {id(x) for x in rest}
        moved = renumbered([r for v in by_old.values() for r in v], [r for v in by_new.values() for r in v], number, sim)
        full = {k: len({r["group"] for r in v}) > 1 for k, v in by_new.items() if len(v) > 1}
        for o, n, how in moved:
            if number(n) in full:
                crowded[number(n)] = full[number(n)]
            add(long_key(n, full[number(n)], o) if number(n) in full else n["key"], o, n, "doi_so", how, same_content=o["sha256"] == n["sha256"])
            by_old[number(o)].remove(o); by_new[number(n)].remove(n)
        for key in sorted(set(by_old) | set(by_new)):
            hit, lost, fresh = same_number(by_old.get(key, []), by_new.get(key, []), sim)
            real = [n for _, n, clash in hit if not clash] + lost + fresh
            if len(real) > 1:
                crowded[key] = crowded.get(key) or len({r["group"] for r in real}) > 1
            for o, n, clash in hit:
                add(long_key(n, crowded[key], o) if key in crowded else key, o, n, same_key(o, n), "trung_so" if clash else "so_hieu")
                if clash:
                    duplicates.append({"release": "new", "key": key, "files": [_label(x) for x in by_new[key]], "kept": "", "conflict": True})
        for o, n in in_order(*weak, lambda r: read(id(r))):
            add(n["key"], o, n, same_key(o, n), "thu_tu_trang")
        old_ok, new_ok = [r for r in old_ok if id(r) not in gone], [r for r in new_ok if id(r) not in gone]
    else:
        for rel, d in (("old", by_old), ("new", by_new)):
            for k, v in d.items():
                if len(v) > 1:
                    v.sort(key=_newest, reverse=True)
                    duplicates.append({"release": rel, "key": k, "files": [_label(x) for x in v], "kept": _label(v[0])})
        old_ok, new_ok = [v[0] for v in by_old.values()], [v[0] for v in by_new.values()]
        for key in sorted(set(by_old) & set(by_new)):
            o, n = by_old[key][0], by_new[key][0]
            add(key, o, n, same_key(o, n), "so_hieu")
    new_zones = {r["sid"]["zone"] for r in new_ok if r["sid"]["ok"]}

    # Tệp hỏng: tờ cùng số ở bộ kia ghi "không đọc được", không báo là tờ mới / tờ bỏ. Hỏng mà không có tờ ứng: bảng kiểm kê đã liệt kê
    for side, bads, rows, used in (("new", new_bad, old_ok, used_old), ("old", old_bad, new_ok, used_new)):
        for r in bads:
            x = next((x for x in rows if x["rel"] not in used and "sid" in r and number(x) == number(r) and _same_group(x, r)), None)
            if x:
                used.add(x["rel"])
                o, n = (x, None) if side == "new" else (None, x)
                pairs.append({**_row(x["key"], o, n, "khong_doc_duoc", "so_hieu"), "unreadable": {"side": side, "file": _label(r), "error": r["error"]}})

    # Tầng 2 — đổi số: tên trùng, cùng chữ bộ môn, mỗi tờ dùng một lần
    rest_old = [r for r in old_ok if r["rel"] not in used_old and _title_of(r)]
    rest_new = [r for r in new_ok if r["rel"] not in used_new and _title_of(r)]
    cands = []
    for o in rest_old:
        to = _title_of(o)
        for n in rest_new:
            if o["sid"]["letter"] != n["sid"]["letter"]:
                continue
            tn = _title_of(n)
            if abs(len(to) - len(tn)) > 0.3 * max(len(to), len(tn)):
                continue
            score = 1.0 if to == tn else SequenceMatcher(None, to, tn).ratio()
            if score >= rename_threshold and (not words_of or _same_topic(o, n)):
                near = sim(o, n) if words_of else None
                if near is None or near >= 0.3:             # dự án lạ: tên chung chung ("MẶT BẰNG") trùng nhau chưa đủ, chữ trên tờ cũng phải gần nhau
                    cands.append((score, o["rel"], n["rel"], o, n, near or 0.0))
    for score, _, _, o, n, _ in sorted(cands, key=lambda c: (-c[0], -c[5], c[1], c[2])):
        if o["rel"] in used_old or n["rel"] in used_new:
            continue
        add(n["key"], o, n, "doi_so", "ten_ban_ve", rename_score=round(score, 3), same_content=o["sha256"] == n["sha256"])

    if words_of:
        for score, o, n in by_content([r for r in old_ok if r["rel"] not in used_old], [r for r in new_ok if r["rel"] not in used_new], lambda r: read(id(r))):
            add(n["key"], o, n, "doi_so", "noi_dung", content_score=score)

    for r in new_ok:
        if r["rel"] not in used_new:
            pairs.append(_row(long_key(r, crowded[number(r)]) if number(r) in crowded else r["key"], None, r, "moi", ""))
    for r in old_ok:
        if r["rel"] not in used_old:
            in_scope = (not r["sid"]["ok"]) or r["sid"]["zone"] in new_zones
            pairs.append(_row(long_key(r, crowded[number(r)]) if number(r) in crowded else r["key"], r, None, "bo" if in_scope else "ngoai_pham_vi", ""))

    seen: set = set()                               # khoá là tên tệp kết quả nên phải duy nhất, kể cả sau khi đổi ký tự lạ thành "_" và không phân biệt hoa thường
    for p in pairs:
        base, n = p["key"], 1
        while re.sub(r"[^A-Za-z0-9._-]+", "_", p["key"]).lower() in seen:
            n += 1
            p["key"] = f"{base}~{n}"
        seen.add(re.sub(r"[^A-Za-z0-9._-]+", "_", p["key"]).lower())

    pairs.sort(key=lambda p: (p["group"], [(0, int(t), "") if t.isdigit() else (1, 0, t) for t in re.findall(r"\d+|\D+", p["key"])]))      # đúng thứ tự số bản vẽ: 2 đứng trước 10
    for i, p in enumerate(pairs):
        p["id"] = i
    if words_of:                                    # các bước sau tra tờ theo khoá: dòng kiểm kê phải mang đúng khoá của cặp
        for side, rows in (("old", old_rows), ("new", new_rows)):
            key_of = {p[side]["rel"]: p["key"] for p in reversed(pairs) if p[side] and p["matched_by"] != "trung_so"}
            key_of.update({p[side]["rel"]: p["key"] for p in pairs if p[side] and p[side]["rel"] not in key_of})
            for r in rows:
                r["key"] = key_of.get(r["rel"], number(r)) if number(r) in crowded else number(r)
    return {"pairs": pairs, "duplicates": duplicates, "new_zones": sorted(new_zones),
            "old_zones": sorted({r["sid"]["zone"] for r in old_ok if r["sid"]["ok"]})}


GROUP_TAG = {"HVAC": "HVAC", "Cấp thoát nước": "CTN", "Chữa cháy": "PCCC", "Điện": "DIEN", "ELV": "ELV", "Kết cấu": "KC", "Kiến trúc": "KT"}


def long_key(r: dict, by_group: bool, other: dict | None = None) -> str:
    """MAT-BANG-BLOCK -> MAT-BANG-BLOCK-R1; các tờ cùng số khác bộ môn (by_group): 101 -> 101-HVAC."""
    tail = re.sub(r"[^A-Z0-9.]+", "-", r["sid"].get("tail") or (other or r)["sid"].get("tail") or "").strip("-")
    return "-".join(x for x in (r["sid"].get("number") or r["key"], tail or by_group and GROUP_TAG.get(r["group"], "")) if x)


def _label(r: dict) -> str:
    return r.get("file") or r["rel"]


def _row(key: str, o: dict | None, n: dict | None, status: str, matched_by: str) -> dict:
    ref = n or o
    title_o, title_n = (o or {}).get("tb", {}).get("title", ""), (n or {}).get("tb", {}).get("title", "")
    return {
        "key": key, "status": status, "matched_by": matched_by,
        "group": ref["group"], "letter": ref["sid"]["letter"], "zone": ref["sid"]["zone"],
        "kind": ref["kind"], "levels": ref["levels"],
        "old": _slim(o), "new": _slim(n),
        "title": title_n or title_o,
        "title_changed": bool(o and n and norm_title(title_o) != norm_title(title_n)),
        "rev_changed": bool(o and n and o["sid"]["rev"] != n["sid"]["rev"]),
    }


def _slim(r: dict | None) -> dict | None:
    if r is None:
        return None
    tb = r["tb"]
    return {"rel": r["rel"], "file": r["file"], "sha256": r["sha256"], "bytes": r["bytes"],
            "rev": r["sid"]["rev"], "drawing_no": tb["drawing_no"], "title": tb["title"],
            "issue_date": tb["issue_date"], "scale": tb["scale"],
            "revisions": tb["revisions"], "rev_tags": tb["rev_tags"],
            "has_cloud_marker": tb["has_cloud_marker"], "n_text": r["n_text"], "n_shx": r["n_shx"],
            "name_mismatch": r["name_mismatch"], "kind": r["kind"], "levels": r["levels"],
            "plot_error": r.get("plot_error", ""), "notes": tb["notes"],
            "pending_notes": tb.get("pending_notes", []), "tb_missing": tb.get("missing", []),
            "strip_x0": tb.get("strip_x0"), **({"stamp": tb["stamp"]} if tb.get("stamp") else {})}
