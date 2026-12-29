# -*- coding: utf-8 -*-
"""Ký hiệu và thiết bị trên mặt bằng cơ điện, nhận theo HÌNH; chữ cạnh ký hiệu chỉ để đối chiếu.

Dấu hiệu hình là dữ liệu trong hồ sơ dự án (khoá `ky_hieu`), mỗi mục có `ma`, `loai`, `khop` và các số đo. Số đo chỉ gồm thứ không đổi khi xoay, lật, dời:
số thực thể từng loại, tổng chiều dài nét, bán kính, khoảng cách giữa hai nét.

  khop = "khoi"        một block (DWG) hoặc một cụm nét chạm nhau (PDF): `dem` {loại: số | {"min", "max"}}, `dai_mm` {loại: tổng dài}, `sai_so` {"dem", "dai"}
  khop = "net_roi"     hai nét rời song song: `dai_mm` [ngắn, dài], `cach_mm`, `sai_so_mm`, `goc_do`
  khop = "vong_tron"   một CIRCLE rời: `ban_kinh_mm` [nhỏ nhất, lớn nhất]
  khop = "duong_cong"  một SPLINE rời trên lớp của một hệ, dài không quá `dai_max_mm`

`loai`: pheu | dau_ong | thong_tac | thong_hoi | ngat_net | mui_ten. Phễu là MỘT loại; `kieu` (FD, FT) và `co_bay` là thuộc tính của nó.
"""
from __future__ import annotations

import math
import re
from collections import Counter, defaultdict

from .plan_source import TEXTS, bbox, centre, gap_to_box, inside

IGNORE = {"WIPEOUT", "ATTDEF", *TEXTS}
KINDS = ("pheu", "dau_ong", "thong_tac", "thong_hoi", "ngat_net", "mui_ten")


def seg_dist(p, a, b) -> tuple:
    """(khoảng cách, tham số 0..1, điểm chiếu) từ điểm tới đoạn thẳng."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    n = dx * dx + dy * dy
    t = 0.0 if n == 0 else max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / n))
    q = (a[0] + dx * t, a[1] + dy * t)
    return math.dist(p, q), t, q


def angle(a, b) -> float:
    return math.degrees(math.atan2(b[1] - a[1], b[0] - a[0])) % 180.0


def turn(x: float, y: float) -> float:
    d = abs(x - y) % 180.0
    return min(d, 180.0 - d)


def mid(e) -> tuple:
    p = e["p"]
    return p[len(p) // 2] if e["t"] == "ARC" else centre(bbox(p))


def arc_centre(pts) -> tuple | None:
    """Tâm đường tròn đi qua đầu, giữa, cuối của một cung."""
    (ax, ay), (bx, by), (cx, cy) = pts[0], pts[len(pts) // 2], pts[-1]
    d = 2 * (ax * (by - cy) + bx * (cy - ay) + cx * (ay - by))
    if abs(d) < 1e-9:
        return None
    a, b, c = ax * ax + ay * ay, bx * bx + by * by, cx * cx + cy * cy
    return (a * (by - cy) + b * (cy - ay) + c * (ay - by)) / d, (a * (cx - bx) + b * (ax - cx) + c * (bx - ax)) / d


def groups(ents: list) -> list:
    """[(khoá INSERT, [thực thể])] — mỗi block trong cùng là một nhóm; không lấy khối của nền kiến trúc."""
    out = defaultdict(list)
    for e in ents:
        if e["khoi"] and not e["nen"]:
            out[(e["k"], *e["chen"])].append(e)
    return list(out.items())


def measure(es: list) -> dict:
    """Số đo bất biến của một nhóm nét: số thực thể, tổng dài từng loại."""
    es = [e for e in es if e["t"] not in IGNORE]
    long = defaultdict(float)
    for e in es:
        long[e["t"]] += e["dai"]
    return {"dem": dict(Counter(e["t"] for e in es)), "dai_mm": {k: round(v, 1) for k, v in long.items() if k != "HATCH"}}


def fits(m: dict, sig: dict) -> bool:
    slack, want = (sig.get("sai_so") or {}), sig["dem"]
    if set(m["dem"]) - set(want):
        return False
    for kind, n in want.items():
        have = m["dem"].get(kind, 0)
        lo, hi = (n.get("min", 0), n.get("max", 10 ** 9)) if isinstance(n, dict) else (n - slack.get("dem", 0), n + slack.get("dem", 0))
        if not lo <= have <= hi:
            return False
    return all(abs(m["dai_mm"].get(k, 0.0) - v) <= max(1.0, slack.get("dai", 0.03) * v) for k, v in (sig.get("dai_mm") or {}).items())


def _median_point(pts: list) -> tuple:
    xs, ys = sorted(p[0] for p in pts), sorted(p[1] for p in pts)
    n = len(pts)
    return (xs[n // 2] + xs[(n - 1) // 2]) / 2, (ys[n // 2] + ys[(n - 1) // 2]) / 2


def _hub(es: list, kind: str = "ARC") -> tuple:
    """Tâm lưới phễu: các cung của lưới đối xứng quanh tâm nên trung bình tâm các cung là tâm lưới, ở mọi góc xoay. Cung nằm xa hẳn (đuôi bẫy) bị loại trước.
    Trung vị toạ độ không dùng được: nó đổi theo góc xoay của ký hiệu (ca xoay của cổng)."""
    pts = [(arc_centre(e["p"]) if e["t"] == "ARC" and len(e["p"]) >= 3 else None) or mid(e) for e in es if e["t"] == kind] or [mid(e) for e in es]
    m = _median_point(pts)
    far = sorted(math.dist(m, p) for p in pts)
    ring = [p for p in pts if math.dist(m, p) <= 2.0 * far[len(far) // 2] + 20]
    return sum(p[0] for p in ring) / len(ring), sum(p[1] for p in ring) / len(ring)


def _shape(sig: dict, es: list) -> dict:
    """Vị trí của ký hiệu và phần riêng của từng loại."""
    es = [e for e in es if e["t"] not in IGNORE]
    if sig["loai"] == "pheu":
        c = _hub(es, sig.get("tam_theo", "ARC"))
        out = {"xy": c, "co_bay": bool(sig.get("co_bay")), "kieu": sig.get("kieu", "")}
        if out["co_bay"]:
            tail = max((e for e in es if e["t"] == "ARC"), key=lambda e: math.dist(c, mid(e)))
            out["bay"] = arc_centre(tail["p"]) or mid(tail)
        return out
    if sig["loai"] == "dau_ong":
        rings = [e for e in es if e["t"] == "CIRCLE"]
        big = max(rings, key=lambda e: e["bb"][2] - e["bb"][0])
        return {"xy": centre(big["bb"]), "ban_kinh": (big["bb"][2] - big["bb"][0]) / 2, "co_hatch": any(e["t"] == "HATCH" for e in es)}
    if sig["loai"] == "mui_ten":
        tri = next((e for e in es if e["t"] in ("LWPOLYLINE", "POLYLINE") and len(e["p"]) >= 3), None)
        if tri is None:
            return {}
        p = tri["p"][:3]
        _, i, j = min((math.dist(p[i], p[j]), i, j) for i, j in ((0, 1), (1, 2), (0, 2)))
        tip, m = p[3 - i - j], ((p[i][0] + p[j][0]) / 2, (p[i][1] + p[j][1]) / 2)
        n = math.dist(m, tip) or 1.0
        return {"xy": m, "huong": ((tip[0] - m[0]) / n, (tip[1] - m[1]) / n)}
    return {"xy": centre(bbox([q for e in es for q in e["p"]]))}


def find(ents: list, prof: dict, systems) -> tuple[list, set]:
    """([ký hiệu], {id thực thể đã dùng làm ký hiệu rời}). `systems(e)` -> (bộ môn, hệ) của một thực thể.
    Ký hiệu trùng khít (hai block chồng nhau) giữ một, ưu tiên cái có HATCH, ghi số bản chồng ở `trung`."""
    out, used = [], set()
    sigs = prof["ky_hieu"]
    for key, es in groups(ents):
        m = measure(es)
        sig = next((s for s in sigs if s["khop"] == "khoi" and fits(m, s)), None)
        if sig is None:
            continue
        body = [e for e in es if e["t"] not in IGNORE]
        sh = _shape(sig, es)
        if "xy" in sh:
            out.append({"ma": sig["ma"], "loai": sig["loai"], "ten": sig.get("ten", ""), "chu_mau": sig.get("chu") or [], "k": key[0], "handle": es[0]["chen"][-1], "khoi": es[0]["khoi"][-1],
                        "lop": body[0]["lop"], "he": systems(body[0])[1], "bang_chung": m, **sh})
    loose = [e for e in ents if not e["khoi"] and not e["nen"]]
    for sig in sigs:
        if sig["khop"] == "net_roi":
            out += _pairs(loose, sig, systems, used)
        elif sig["khop"] == "vong_tron":
            lo, hi = sig["ban_kinh_mm"]
            for e in loose:
                r = (e["bb"][2] - e["bb"][0]) / 2
                if e["t"] == "CIRCLE" and lo <= r <= hi and re.search(sig.get("lop_rx") or "", e["lop"]):
                    out.append(_loose(sig, e, systems, xy=centre(e["bb"]), ban_kinh=r))
                    used.add(e["id"])
        elif sig["khop"] == "duong_cong":
            for e in loose:
                if e["t"] == sig.get("etype", "SPLINE") and systems(e)[1] and e["dai"] <= sig.get("dai_max_mm", 300):
                    out.append(_loose(sig, e, systems, xy=centre(e["bb"])))
                    used.add(e["id"])
    kept = []
    for s in sorted(out, key=lambda s: (not s.get("co_hatch", True), s["k"], s["xy"][0], s["xy"][1])):
        twin = next((o for o in kept if o["loai"] == s["loai"] and o["k"] == s["k"] and o["he"] == s["he"] and math.dist(o["xy"], s["xy"]) <= 2.0), None)
        if twin:
            twin["trung"] = twin.get("trung", 0) + 1
        else:
            kept.append(s)
    return sorted(kept, key=lambda s: (s["k"], s["loai"], round(s["xy"][0]), round(s["xy"][1]))), used


def _loose(sig: dict, e: dict, systems, **kw) -> dict:
    return {"ma": sig["ma"], "loai": sig["loai"], "ten": sig.get("ten", ""), "chu_mau": sig.get("chu") or [], "k": e["k"], "handle": e["id"], "khoi": "", "lop": e["lop"], "he": systems(e)[1], **kw}


def _pairs(loose: list, sig: dict, systems, used: set) -> list:
    """Hai nét rời song song nhau (thông tắc): đúng hai độ dài, đúng khoảng cách tâm, không nối tiếp trên một đường thẳng."""
    tol, (short, long_) = sig["sai_so_mm"], sorted(sig["dai_mm"])
    S = [e for e in loose if e["t"] == "LINE" and systems(e)[1]]
    A, B, out = [e for e in S if abs(e["dai"] - short) <= tol], [e for e in S if abs(e["dai"] - long_) <= tol], []
    for a in A:
        for b in B:
            if a is b or a["k"] != b["k"] or a["id"] in used or b["id"] in used or turn(angle(*a["p"][:2]), angle(*b["p"][:2])) > sig.get("goc_do", 3):
                continue
            ma, mb = centre(a["bb"]), centre(b["bb"])
            if abs(math.dist(ma, mb) - sig["cach_mm"]) > tol or abs(seg_dist(ma, *b["p"][:2])[0] - sig["cach_mm"]) > tol:
                continue
            used |= {a["id"], b["id"]}
            out.append({**_loose(sig, b, systems, xy=mb), "handles": [b["id"], a["id"]],
                        "bang_chung": {"dai_mm": [round(a["dai"], 1), round(b["dai"], 1)], "cach_mm": round(math.dist(ma, mb), 1)}})
    return out


def match_text(symbols: list, texts: list, prof: dict) -> tuple[list, list]:
    """Đối chiếu chữ với hình. Ghi `nguon` (hinh | ca_hai), `chu` vào ký hiệu; trả (chữ không có hình, cảnh báo).

    Ghép một-một theo khoảng cách tăng dần giữa chữ và ký hiệu CÙNG LOẠI. Chữ khác kiểu với hình (ghi FD cạnh phễu có bẫy) thì tin hình và cảnh báo."""
    words = defaultdict(set)
    for s in prof["ky_hieu"]:
        for w in s.get("chu") or []:
            words[w.upper()].add(s["loai"])
    marks = [t for t in texts if t["chu"].upper() in words and not t["khoi"]]
    for s in symbols:
        s["nguon"] = "hinh"
    pairs = sorted((gap_to_box(t["bb"], s["xy"]), i, j) for i, t in enumerate(marks) for j, s in enumerate(symbols) if s["k"] == t["k"] and s["loai"] in words[t["chu"].upper()])
    done_t, done_s, warn = set(), set(), []
    for d, i, j in pairs:
        if d > prof["nguong"]["chu_ky_hieu_mm"] or i in done_t or j in done_s:
            continue
        done_t.add(i)
        done_s.add(j)
        s, w = symbols[j], marks[i]["chu"].upper()
        s.update(nguon="ca_hai", chu=w, chu_cach_mm=round(d, 1), chu_handle=marks[i]["id"])
        if s["chu_mau"] and w not in [x.upper() for x in s["chu_mau"]]:
            warn.append({"ma": "chu_sai_kieu", "chu": f"chữ '{w}' cạnh ký hiệu hình {s['ten'] or s['ma']} tại {_at(s['xy'])}: lấy theo hình", "ky_hieu": j})
    lonely = [{"loai": sorted(words[t["chu"].upper()])[0], "chu": t["chu"].upper(), "xy": centre(t["bb"]), "k": t["k"], "handle": t["id"]} for i, t in enumerate(marks) if i not in done_t]
    warn += [{"ma": "chu_khong_hinh", "chu": f"chữ '{t['chu']}' tại {_at(t['xy'])} không có hình ký hiệu nào gần"} for t in lonely]
    warn += [{"ma": "hinh_khong_chu", "chu": f"{s['ten'] or s['ma']} tại {_at(s['xy'])} có hình mà không có chữ", "ky_hieu": j} for j, s in enumerate(symbols) if s["chu_mau"] and s["nguon"] == "hinh"]
    return lonely, warn


def _at(p) -> str:
    return f"({p[0]:.0f}, {p[1]:.0f})"


# ------------------------------------------------------------------ thiết bị trên nền kiến trúc

def fixtures(ents: list, prof: dict) -> list:
    """Thiết bị vệ sinh từ tên block của nền: lấy block NGOÀI CÙNG khớp từ khoá, nên block lồng (mặt bàn, vòi, chậu trong một cụm) không bị đếm lại."""
    rules = [(d, re.compile(d["rx"], re.I), re.compile(d["tru_rx"], re.I) if d.get("tru_rx") else None) for d in prof["thiet_bi"]]
    found, seen = {}, {}

    def kind_of(name: str):
        if name not in seen:
            seen[name] = next((d for d, rx, no in rules if rx.search(name) and not (no and no.search(name))), None)
        return seen[name]

    for e in ents:
        for i, name in enumerate(e["khoi"]):
            d = kind_of(name)
            if d:
                found.setdefault((e["k"], tuple(e["chen"][:i + 1]), d["loai"], name), []).append(e)
                break
    out = []
    for (k, path, kind, name), es in sorted(found.items(), key=lambda x: str(x[0])):
        d = kind_of(name)
        b = bbox([q for e in es for q in (e["bb"][:2], e["bb"][2:])])
        out.append({"loai": kind, "ten": d.get("ten", kind), "he": d.get("he") or [], "khoi": name, "handle": path[-1], "k": k, "bb": b, "n": len(es), "huong": _facing(es)})
    out.sort(key=lambda f: -(f["bb"][2] - f["bb"][0]) * (f["bb"][3] - f["bb"][1]))
    kept = []
    for f in out:                                                    # hai INSERT chồng khít cùng loại: một thiết bị
        if not any(o["loai"] == f["loai"] and o["k"] == f["k"] and inside(o["bb"], f["bb"][:2], 20) and inside(o["bb"], f["bb"][2:], 20) for o in kept):
            kept.append(f)
    return sorted(_bundle(kept, prof), key=lambda f: (f["k"], f["loai"], f["bb"]))


def _bundle(items: list, prof: dict) -> list:
    """Loại khai `gom_mm`: các khối cùng loại gần nhau là MỘT thiết bị (bát sen, tay sen, củ sen của một chỗ tắm). Khối trong cùng giữ trong `bo_phan`."""
    reach = {d["loai"]: d["gom_mm"] for d in prof["thiet_bi"] if d.get("gom_mm")}
    out = []
    for f in items:
        mate = next((o for o in out if o["loai"] == f["loai"] and o["k"] == f["k"] and f["loai"] in reach and math.dist(centre(o["bb"]), centre(f["bb"])) <= reach[f["loai"]]), None)
        if mate:
            mate["bb"], mate["n"] = bbox([mate["bb"][:2], mate["bb"][2:], f["bb"][:2], f["bb"][2:]]), mate["n"] + f["n"]
            mate["bo_phan"] = mate.get("bo_phan", [mate["khoi"]]) + [f["khoi"]]
        else:
            out.append(f)
    return out


def _facing(es: list) -> float | None:
    """Phương của thiết bị (độ, 0..180): phương có tổng nét thẳng dài nhất. Không có nét thẳng thì None. Chỉ là phương, chưa biết mặt trước."""
    tot = Counter()
    for e in es:
        if e["t"] in ("LINE", "LWPOLYLINE"):
            for a, b in zip(e["p"], e["p"][1:]):
                if math.dist(a, b) > 1:
                    tot[round(angle(a, b)) % 180] += math.dist(a, b)
    return float(tot.most_common(1)[0][0]) if tot else None


# ------------------------------------------------------------------ học dấu hiệu

def learn(ents: list, handle: str = "", at: tuple | None = None, kind: str = "pheu", code: str = "", words: list | None = None) -> dict:
    """Đo một ký hiệu mẫu do người dùng chỉ (handle của INSERT hoặc của một nét, hay toạ độ TOP) thành một dòng cho khoá `ky_hieu` của hồ sơ."""
    if kind not in KINDS:
        raise ValueError(f"loại ký hiệu phải là một trong: {', '.join(KINDS)}")
    if not handle and at is None:
        raise ValueError("cần handle hoặc toạ độ của ký hiệu mẫu")
    base = {"ma": code or f"{kind}-mau", "loai": kind, "ten": code or kind, "chu": [w.upper() for w in words or []]}
    best = None
    for _key, es in groups(ents):
        body = [e for e in es if e["t"] not in IGNORE]
        if not body:
            continue
        b = bbox([q for e in body for q in (e["bb"][:2], e["bb"][2:])])
        hit = bool(handle) and (handle in es[0]["chen"] or any(e["id"] == handle for e in es))
        d = 0.0 if hit else gap_to_box(b, at) if at else 1e18
        area = (b[2] - b[0]) * (b[3] - b[1])
        if d <= 50 and (best is None or (d, area) < best[:2]):
            best = (d, area, es)
    if best:
        m = measure(best[2])
        sig = {**base, "khop": "khoi", "dem": m["dem"], "dai_mm": m["dai_mm"], "sai_so": {"dem": 0, "dai": 0.03}}
        if kind == "pheu":
            arcs = [mid(e) for e in best[2] if e["t"] == "ARC"]
            far = sorted(math.dist(_median_point(arcs), q) for q in arcs) if arcs else []
            sig["co_bay"] = bool(far) and far[-1] > 2.0 * far[len(far) // 2] + 20          # một cung nằm xa hẳn lưới: đuôi bẫy
            sig["kieu"] = "FT" if sig["co_bay"] else "FD"
        return sig
    loose = [e for e in ents if not e["khoi"] and not e["nen"] and e["p"]]
    reach = lambda e: 0.0 if handle and e["id"] == handle else min((seg_dist(at, p, q)[0] for p, q in zip(e["p"], e["p"][1:])), default=math.dist(at, e["p"][0])) if at else 1e18
    near = min(((reach(e), n) for n, e in enumerate(loose)), default=(1e18, -1))
    if near[0] > 200:
        raise ValueError("không thấy nét hay block nào ở chỗ đã chỉ")
    e = loose[near[1]]
    if e["t"] == "CIRCLE":
        r = (e["bb"][2] - e["bb"][0]) / 2
        return {**base, "khop": "vong_tron", "ban_kinh_mm": [round(r * 0.9, 1), round(r * 1.1, 1)], "lop_rx": ""}
    if e["t"] == "SPLINE":
        return {**base, "khop": "duong_cong", "etype": "SPLINE", "dai_max_mm": round(e["dai"] * 1.5, 1)}
    if e["t"] == "LINE":
        mates = [x for x in loose if x is not e and x["t"] == "LINE" and x["k"] == e["k"] and turn(angle(*x["p"][:2]), angle(*e["p"][:2])) <= 3 and x["dai"] <= 3 * e["dai"]]
        if mates:
            o = min(mates, key=lambda x: math.dist(centre(x["bb"]), centre(e["bb"])))
            gap = math.dist(centre(o["bb"]), centre(e["bb"]))
            if gap <= 2 * max(e["dai"], o["dai"]):
                return {**base, "khop": "net_roi", "dai_mm": sorted([round(e["dai"], 1), round(o["dai"], 1)]), "cach_mm": round(gap, 1), "sai_so_mm": 3.0, "goc_do": 3.0}
    raise ValueError(f"nét {e['t']} {e['id']} không thuộc kiểu ký hiệu nào học được")
