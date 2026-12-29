# -*- coding: utf-8 -*-
"""Ống của căn nào: hai căn chung trục thường vẽ kèm ống của nhau, và đoạn cuối ống của căn này có khi chỉ nằm trên bản của căn kia.

Cách làm: chồng nét, ký hiệu của các bản có chung toạ độ thành một mạng (`merge`), để `plan_network.Net` tìm trục và hướng chảy trên mạng đủ, rồi đi ngược dòng xem nước trong từng
đoạn đến từ thiết bị của căn nào (`owners`). Sau đó tách lại phần của một căn (`own_part`): căn đó có đủ ống tới trục, không còn ống của căn bên.

  thuoc_can  căn DỰNG đoạn đó; None khi không suy được (thành câu hỏi, không tự gán)
  chung_cua  các căn có nước đi qua, chỉ ghi khi từ hai căn trở lên; lúc đó thuoc_can là căn có thứ tự tiến độ nhỏ nhất trong số này
  ve_tren    các bản vẽ có vẽ đoạn đó

Bản chép nét của một căn (`pack`) là dữ liệu JSON thuần, cất ở `<CĂN>.mang.json`, nên so hai căn không phải đọc lại CAD.
"""
from __future__ import annotations

import json
import math
from collections import defaultdict

from .plan_source import bbox
from .plan_symbols import angle, seg_dist, turn

SAME_MM = 2.0                                                          # hai bản cùng toạ độ thì ống vẽ kèm trùng khít; đo trên bản vẽ thật lệch dưới 0,1
SYM_MM = 3.0
SHARED = "chung"


def pack(name: str, lines: list, others: list, syms: list, fix: list, order: int = 0) -> dict:
    """Bản chép của một căn, chụp TRƯỚC khi dựng mạng. `dau`, `nhan` thêm sau bằng `seal`."""
    keep = lambda d: json.loads(json.dumps(d, ensure_ascii=False, default=list))
    return keep({"can": name, "thu_tu": order, "net": lines, "net_khac": others, "ky_hieu": syms, "thiet_bi": fix})


def seal(p: dict, net, syms: list, labels: list) -> dict:
    """Thêm kết quả đọc riêng căn: đầu ống nào của thiết bị nào, nhãn nào gắn vào đâu."""
    p["dau"] = [{"xy": list(s["xy"]), "he": s["he"], "tb": (net.device.get(i) or {}).get("tb")} for i, s in enumerate(syms) if s["loai"] == "dau_ong" and i not in net.shaft_of]
    p["nhan"] = [{**{k: lb[k] for k in ("chu", "dn", "he", "he_ghi", "goc", "handle", "lop", "cach_mm", "gan_theo", "do_chac")}, "xy": list(lb["xy"]), "bb": list(lb["bb"]), "diem": _mid(net.pieces[lb["doan"]])} for lb in labels if lb["doan"] is not None]
    return p


def _mid(p: dict) -> list:
    return [(p["a"][0] + p["b"][0]) / 2, (p["a"][1] + p["b"][1]) / 2]


# ------------------------------------------------------------------ hai bản có chung toạ độ không

def _span(a, b, c, d) -> tuple | None:
    """Quãng (t0, t1) tính theo mm dọc a→b mà đoạn c–d phủ lên, khi hai đoạn nằm trên cùng một đường thẳng."""
    n = math.dist(a, b)
    if n < 1 or math.dist(c, d) < 1:
        return None
    ux, uy = (b[0] - a[0]) / n, (b[1] - a[1]) / n
    if any(abs((q[0] - a[0]) * uy - (q[1] - a[1]) * ux) > SAME_MM for q in (c, d)):
        return None
    if turn(angle(a, b), angle(c, d)) > 1.0 and min(n, math.dist(c, d)) > 100:
        return None
    t = sorted((q[0] - a[0]) * ux + (q[1] - a[1]) * uy for q in (c, d))
    return t[0], t[1]


def _overlaid(a, b, segs: list) -> list:
    """Các quãng [t0, t1] (mm dọc a→b) có nét trong `segs` nằm trùng lên, đã gộp."""
    n, out = math.dist(a, b), []
    for lo, hi in sorted((max(0.0, s[0]), min(n, s[1])) for c, d in segs if (s := _span(a, b, c, d)) and min(n, s[1]) > max(0.0, s[0])):
        if out and lo <= out[-1][1] + 1:
            out[-1][1] = max(out[-1][1], hi)
        else:
            out.append([lo, hi])
    return out


def cover(a, b, segs: list) -> float:
    """Phần chiều dài đoạn a–b có nét trong `segs` nằm trùng lên."""
    n = math.dist(a, b)
    return sum(hi - lo for lo, hi in _overlaid(a, b, segs)) / n if n else 0.0


def alike(p: dict, q: dict) -> dict:
    """Bằng chứng hai bản cùng toạ độ: chiều dài ống trùng khít, số ký hiệu ống đứng trùng chỗ."""
    segs = defaultdict(list)
    for ln in q["net"]:
        segs[ln["he"]].append((ln["a"], ln["b"]))
    mm = sum(math.dist(ln["a"], ln["b"]) * cover(ln["a"], ln["b"], segs[ln["he"]]) for ln in p["net"])
    heads = lambda x: [s for s in x["ky_hieu"] if s["loai"] == "dau_ong"]
    twins = sum(any(o["he"] == s["he"] and math.dist(o["xy"], s["xy"]) <= SYM_MM for o in heads(q)) for s in heads(p))
    return {"ong_mm": round(mm), "dau_ong": twins, "cung_toa_do": mm >= 100 or twins >= 3}


def neighbours(packs: dict) -> dict:
    """{căn: {căn bên: bằng chứng}} cho mọi cặp có chung toạ độ và vẽ chồng lên nhau. Không dựa vào tên trục trong tiến độ."""
    out, names = {u: {} for u in packs}, sorted(packs)
    for i, u in enumerate(names):
        for v in names[i + 1:]:
            r = alike(packs[u], packs[v])
            if r["cung_toa_do"]:
                out[u][v] = out[v][u] = r
    return out


# ------------------------------------------------------------------ chồng các bản

def merge(own: dict, beside: list, k0: int) -> dict:
    """Mạng chồng: nét trùng khít thành một, nét nối dài nhau trên cùng đường và chồng một phần thì hợp lại. `k0` là khung thoát nước của căn, gán cho thứ chỉ có trên bản bên."""
    sheets, lines = [own, *beside], []
    for p in sheets:
        for ln in p["net"]:
            a, b = tuple(ln["a"]), tuple(ln["b"])
            mark = [(p["can"], a, b)]
            hit = True
            new = {**ln, "a": a, "b": b, "k": ln["k"] if p is own else k0, "id": ln["id"] if p is own else f"{p['can']}:{ln['id']}"}
            while hit:                                                  # hợp với nét của bản khác tới khi không còn nét nào chồng lên
                hit = next((o for o in lines if o["he"] == new["he"] and (s := _span(o["a"], o["b"], new["a"], new["b"])) and min(math.dist(o["a"], o["b"]), s[1]) - max(0.0, s[0]) > 1.0
                            and {m[0] for m in o["ve"]} != {m[0] for m in mark}), None)
                if hit:
                    lines.remove(hit)
                    ends = [hit["a"], hit["b"], new["a"], new["b"]]
                    a, b = max(((x, y) for i, x in enumerate(ends) for y in ends[i + 1:]), key=lambda e: math.dist(*e))
                    if (b[0] - a[0]) * (hit["b"][0] - hit["a"][0]) + (b[1] - a[1]) * (hit["b"][1] - hit["a"][1]) < 0:
                        a, b = b, a
                    mark = hit["ve"] + mark
                    new = {**hit, "a": a, "b": b}
            lines.append({**new, "ve": mark})
    syms, where = [], {}
    for p in sheets:
        for n, s in enumerate(p["ky_hieu"]):
            i = next((i for i, o in enumerate(syms) if p["can"] not in o["ve"] and o["loai"] == s["loai"] and (o["he"] == s["he"] or not o["he"] or not s["he"]) and math.dist(o["xy"], s["xy"]) <= SYM_MM), None)
            if i is None:
                i = len(syms)
                syms.append({**s, "xy": tuple(s["xy"]), "k": s["k"] if p is own else k0, "ve": [], "so": n if p is own else None})
            syms[i]["ve"].append(p["can"])
            where[(p["can"], n)] = i
    fix, fix_at = [], {}
    for p in sheets:
        for n, f in enumerate(p["thiet_bi"]):
            size = lambda b: (b[2] - b[0]) * (b[3] - b[1])
            hit = next((g for g in fix if g["loai"] == f["loai"] and p["can"] not in g["cua"] and _touch(g["bb"], f["bb"])), None)
            if hit is None:
                fix.append({**f, "k": f["k"] if p is own else k0, "cua": {p["can"]: size(f["bb"])}, "so": n if p is own else None})
                hit = fix[-1]
            else:                                                       # bản bên chỉ vẽ một phần thiết bị ở mép: bản nào vẽ đủ thì thiết bị của căn đó
                hit["cua"][p["can"]] = size(f["bb"])
                if size(f["bb"]) > size(hit["bb"]):
                    hit["bb"] = f["bb"]
                if p is own:
                    hit["so"] = n
            fix_at[(p["can"], n)] = fix.index(hit)
    device, clash = {}, []
    for i, s in enumerate(syms):
        if s["loai"] != "dau_ong":
            continue
        got = {}
        for p in sheets:
            for d in p.get("dau") or []:
                if d["he"] == s["he"] and d["tb"] is not None and math.dist(d["xy"], s["xy"]) <= SYM_MM:
                    got[p["can"]] = fix_at[(p["can"], d["tb"])]
        if len(set(got.values())) == 1:
            device[i] = next(iter(got.values()))
        elif got:
            clash.append(i)
    return {"net": lines, "ky_hieu": syms, "thiet_bi": fix, "may": device, "may_trai": clash, "bang": sheets}


def _touch(a, b) -> bool:
    return min(a[2], b[2]) > max(a[0], b[0]) and min(a[3], b[3]) > max(a[1], b[1])


def home(f: dict) -> str | None:
    """Căn có thiết bị này: bản duy nhất vẽ nó, hoặc bản vẽ nó lớn hơn hẳn."""
    top = sorted(f["cua"].items(), key=lambda x: -x[1])
    return top[0][0] if len(top) == 1 or top[0][1] > 1.05 * top[1][1] else None


# ------------------------------------------------------------------ nước của căn nào

def owners(net, m: dict) -> list:
    """[(thuoc_can, do_chac, lý do, các căn có nước đi qua)] cho từng đoạn của mạng chồng."""
    syms, vents = m["ky_hieu"], set(net.prof["mang"]["he_thong_hoi"])

    def of_symbol(i: int) -> set:
        s = syms[i]
        if s["loai"] == "dau_ong":
            if i in net.shaft_of:
                return set()
            if i in m["may"]:
                who = home(m["thiet_bi"][m["may"][i]])
                return {who} if who else set()
        return {s["ve"][0]} if len(s["ve"]) == 1 and s["loai"] in ("dau_ong", "pheu", "thong_tac") else set()

    kids = defaultdict(list)
    for a, x in net.par.items():
        if x:
            kids[x[0]].append(a)
    carry = {}

    def sweep(tags_of):
        for n in reversed(list(net.par)):
            carry[n] = set(tags_of(n)).union(*(carry[c] for c in kids[n]))
    sweep(lambda n: {w for kind, i in net.at[n] if kind != "ngat_net" for w in of_symbol(i)} if net.he[n] not in vents else ())
    who = {k: carry[a] for k, (a, _) in net.way.items() if net.he[a] not in vents}
    taps = defaultdict(set)                                             # điểm trích thông hơi theo ống mà nó trích
    for i, s in enumerate(syms):
        if s["loai"] == "thong_hoi" and s.get("trich_tu") is not None:
            for n, tags in net.at.items():
                if ("thong_hoi", i) in tags:
                    taps[n] |= who.get(s["trich_tu"], set())
    sweep(lambda n: taps[n])
    who.update({k: carry[a] for k, (a, _) in net.way.items() if net.he[a] in vents})
    out = []
    for k, p in enumerate(net.pieces):
        have, sheets = who.get(k, set()), drawn_on(net, k)
        if len(have) == 1:
            out.append((next(iter(have)), "do", "nước từ thiết bị của căn này", tuple(have)))
        elif have:
            out.append((SHARED, "do", "nhận nước của " + ", ".join(sorted(have)), tuple(sorted(have))))
        else:                                                           # đầu ống không có nguồn nào (đoạn trước nhánh đầu tiên): theo đoạn xuôi dòng, rồi theo bản vẽ
            n, down = (net.way[k][1] if k in net.way else None), set()
            while n is not None and not down:
                x = net.par.get(n)
                if x is None:
                    break
                if x[1][0] == "p":
                    down = who.get(x[1][1], set())
                n = x[0]
            if len(down) == 1:
                out.append((next(iter(down)), "suy", "nối vào ống của căn này", tuple(down)))
            elif len(sheets) == 1:
                out.append((sheets[0], "suy", "chỉ có trên bản vẽ của căn này", tuple(sheets)))
            else:
                out.append((None, "", "vẽ trên nhiều bản, không thấy nước từ thiết bị của căn nào", ()))
    return out


def drawn_on(net, k: int) -> list:
    """Các bản vẽ có đoạn k; đoạn suy qua ký hiệu ngắt nét theo bản có nét liền trước nó."""
    p, ln = net.pieces[k], net.lines[net.pieces[k]["line"]]
    if p.get("suy"):
        return list(dict.fromkeys(m[0] for m in ln["ve"]))
    seg = defaultdict(list)
    for can, a, b in ln["ve"]:
        seg[can].append((a, b))
    return [c for c, s in seg.items() if cover(p["a"], p["b"], s) > 0.5]


def builder(who, users: tuple, sheets: list) -> str | None:
    """Căn dựng đoạn này. Đoạn chung thì trong các căn có nước đi qua, căn có thứ tự tiến độ nhỏ nhất dựng, để không dựng hai lần."""
    if who != SHARED:
        return who
    return min((p for p in sheets if p["can"] in users), key=lambda p: (p["thu_tu"], p["can"]))["can"]


def own_part(net, m: dict, who: list, own: str) -> dict:
    """Phần của căn `own`: nét, ký hiệu, thiết bị để dựng mạng lần hai; và phần của căn khác đang nằm trên bản vẽ của nó."""
    lines, foreign, asks = [], [], []
    mine = {k for k, w in enumerate(who) if own in w[3] or w[0] is None and own in drawn_on(net, k)}
    for n, ln in enumerate(net.lines):
        ks = sorted((k for k, p in enumerate(net.pieces) if p["line"] == n and not p.get("suy")), key=lambda k: math.dist(ln["a"], net.pieces[k]["a"]))
        runs = []
        for k in ks:                                                    # các đoạn liền nhau cùng chủ, cùng bản vẽ thành một nét
            key = (who[k], tuple(drawn_on(net, k)), net.role[k] if who[k][0] == SHARED else None)
            if k in mine and runs and runs[-1][0] == key and runs[-1][1][-1] == ks[ks.index(k) - 1]:
                runs[-1][1].append(k)
            elif k in mine:
                runs.append((key, [k]))
        for x, (((w, sure, why, users), sheets, role), run) in enumerate(runs):
            a, b = net.pieces[run[0]]["a"], net.pieces[run[-1]]["b"]
            lines.append({**{q: v for q, v in ln.items() if q != "ve"}, "id": ln["id"] if len(run) == len(ks) else f"{ln['id']}#{x + 1}", "a": a, "b": b, "ve_tren": list(sheets), "thuoc_can": builder(w, users, m["bang"]), "thuoc_do_chac": sure, "thuoc_ly_do": why,
                          "chung_cua": list(users) if w == SHARED else None, "vai_chung": role})         # vai của đoạn chung tính theo nước của CẢ HAI căn, không theo phần của một căn
        for k in ks:
            if k not in mine:                                           # chỉ phần thật sự có trên bản vẽ này
                a, b = net.pieces[k]["a"], net.pieces[k]["b"]
                n_, P = math.dist(a, b), lambda t: (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)
                for lo, hi in _overlaid(a, b, [(c, d) for can, c, d in ln["ve"] if can == own]):
                    if hi - lo > SYM_MM:
                        foreign.append({"he": ln["he"], "a": P(lo / n_), "b": P(hi / n_), "thuoc_can": builder(who[k][0], who[k][3], m["bang"]), "chung_cua": list(who[k][3]) if who[k][0] == SHARED else None, "ve_tren": list(dict.fromkeys([own, *drawn_on(net, k)])), "id": f"{ln['id']}#{k}"})
    at = defaultdict(set)
    for k, p in enumerate(net.pieces):
        at[p["u"]].add(k)
        at[p["v"]].add(k)

    def near(i: int, s: dict) -> set | None:
        """Các đoạn gắn với một ký hiệu; None khi ký hiệu không chạm đoạn nào."""
        if s["loai"] == "mui_ten":
            k = next((k for a, k in zip(net.arrows, net.arrow_at) if a is s), None)
            return None if k is None else {k}
        if s["loai"] == "ngat_net":
            return {s["doan_suy"]} if s.get("doan_suy") is not None else None
        if s["loai"] == "thong_hoi":
            return {s["trich_tu"]} if s.get("trich_tu") is not None else {s["ong_hoi"]} if s.get("ong_hoi") is not None else None
        nodes = {n for n, tags in net.at.items() if (s["loai"], i) in tags}
        nodes |= {e["v"] if e["u"] in nodes else e["u"] for e in net.links if e["u"] in nodes or e["v"] in nodes}
        return {k for n in nodes for k in at[n]} or None

    keep, away = [], []
    used = {net.root_of[c][1] for c in {net.comp[net.pieces[k]["u"]] for k in mine} if c in net.root_of and net.root_of[c][0] == "truc"}
    for i, s in enumerate(net.sym):
        ks = near(i, s)
        if i in net.shaft_of:
            yes = own in s["ve"] or i in used
        elif s["loai"] == "dau_ong" and i in m["may"] and home(m["thiet_bi"][m["may"][i]]):
            yes = home(m["thiet_bi"][m["may"][i]]) == own
        else:
            yes = bool(ks & mine) if ks else own in s["ve"]
        if yes:
            keep.append(s)
        elif own in s["ve"]:
            other = {builder(who[k][0], who[k][3], m["bang"]) for k in ks or ()} - {own, None}
            away.append({**s, "thuoc_can": home(m["thiet_bi"][m["may"][i]]) if i in m["may"] else next(iter(other)) if len(other) == 1 else None})
    fix = [f for f in m["thiet_bi"] if f["so"] is not None and home(f) in (own, None)]
    gone = [f for f in m["thiet_bi"] if f["so"] is not None and home(f) not in (own, None)]
    unsure = [k for k in mine if who[k][0] is None]
    if unsure:
        asks.append({"ma": "ong_chua_ro_chu", "chu": f"{len(unsure)} đoạn ống ({sum(net.pieces[k]['dai'] for k in unsure) / 1000:.2f} m) vẽ trên nhiều bản mà không biết của căn nào, ví dụ {net.pieces[unsure[0]]['he']} tại ({net.pieces[unsure[0]]['a'][0]:.0f}, {net.pieces[unsure[0]]['a'][1]:.0f})"})
    for i in m["may_trai"]:
        if own in net.sym[i]["ve"]:
            asks.append({"ma": "dau_ong_trai", "chu": f"đầu ống {net.sym[i]['he']} tại ({net.sym[i]['xy'][0]:.0f}, {net.sym[i]['xy'][1]:.0f}): hai bản vẽ gán cho hai thiết bị khác nhau"})
    return {"net": lines, "ky_hieu": keep, "thiet_bi": fix, "ong_ben": foreign, "ky_hieu_ben": away, "thiet_bi_ben": gone, "mine": mine, "canh_bao": asks}


def labels_for(net, m: dict, part: dict, own: str, read: list) -> list:
    """Nhãn cỡ cho phần của căn: nhãn trên bản của căn (đã gắn vào mạng chồng, ở `read`), cộng nhãn trên bản bên cho đoạn mà bản của căn không ghi. Mỗi nhãn mang `diem` trên đoạn của nó."""
    out = [{**lb, "diem": _mid(net.pieces[lb["doan"]])} if lb["doan"] is not None else lb for lb in read if lb["doan"] is None or lb["doan"] in part["mine"]]
    told = {lb["doan"] for lb in out}
    for p in m["bang"][1:]:
        for lb in p.get("nhan") or []:
            d, k = min(((seg_dist(lb["diem"], q["a"], q["b"])[0], k) for k, q in enumerate(net.pieces) if q["he"] == (lb["he"] or q["he"])), default=(1e18, -1))
            if d <= 5 and k in part["mine"] and k not in told:
                out.append({**lb, "k": None, "doan": k, "gan_theo": f"{lb['gan_theo']}, đọc trên bản {p['can']}"})
    return out


def place_labels(labels: list, pieces: list) -> None:
    """Đổi chỉ số đoạn của nhãn từ mạng chồng sang mạng riêng của căn, theo điểm giữa đoạn."""
    for lb in labels:
        if lb["doan"] is not None:
            d, k = min(((seg_dist(lb["diem"], p["a"], p["b"])[0], k) for k, p in enumerate(pieces) if not lb["he"] or p["he"] == lb["he"]), default=(1e18, None))
            lb["doan"] = k if d <= 5 else None


# ------------------------------------------------------------------ hệ chưa dựng mạng

def other_lines(others: list, own: str, beside: list, tol: float) -> dict:
    """{chỉ số nét: căn bên} cho nét của hệ chưa dựng mạng (cấp nước, chữa cháy…) thật ra là của căn bên: cả cụm nét nối nhau trên bản này nằm trọn trong một cụm DÀI HƠN trên bản kia.
    Hai cụm dài bằng nhau thì không biết của ai: để nguyên ở cả hai và trả ở khoá None."""
    out, tie = {}, []
    mine = _clumps(others, tol)
    for p in beside:
        theirs = _clumps(p["net_khac"], tol)
        for c in mine:
            he, size = others[c[0]]["he"], sum(math.dist(others[i]["a"], others[i]["b"]) for i in c)
            for d in theirs:
                if p["net_khac"][d[0]]["he"] != he:
                    continue
                segs = [(p["net_khac"][j]["a"], p["net_khac"][j]["b"]) for j in d]
                if all(cover(others[i]["a"], others[i]["b"], segs) > 0.98 for i in c):
                    big = sum(math.dist(*s) for s in segs)
                    if big > size + 100:
                        out.update({i: p["can"] for i in c})
                    else:
                        tie += [i for i in c if i not in out]
    return {**out, None: [i for i in tie if i not in out]}


def _clumps(lines: list, tol: float) -> list:
    up = list(range(len(lines)))

    def root(i):
        while up[i] != i:
            up[i] = up[up[i]]
            i = up[i]
        return i
    box = [bbox([ln["a"], ln["b"]]) for ln in lines]
    for i, s in enumerate(lines):
        for j in range(i):
            o = lines[j]
            if (o["he"], o["bo_mon"]) != (s["he"], s["bo_mon"]) or min(box[i][2], box[j][2]) + tol < max(box[i][0], box[j][0]) or min(box[i][3], box[j][3]) + tol < max(box[i][1], box[j][1]):
                continue
            if min(*(seg_dist(q, o["a"], o["b"])[0] for q in (s["a"], s["b"])), *(seg_dist(q, s["a"], s["b"])[0] for q in (o["a"], o["b"]))) <= tol:
                up[root(i)] = root(j)
    bag = defaultdict(list)
    for i in range(len(lines)):
        bag[root(i)].append(i)
    return [bag[r] for r in sorted(bag)]


# ------------------------------------------------------------------ giữa hai căn

def between(a: dict, b: dict, prof: dict) -> dict:
    """Trùng làn, giao cắt, sát nhau giữa ống của căn a và ống, vật của căn b (và ngược lại). Chỉ trả cặp khác căn; đoạn chung nằm ở một căn nên không tự đè chính nó."""
    from . import plan_clearance
    netd = set(prof["mang"]["bo_mon"])
    routes, solids, home_of = [], [], {}
    for d in (a, b):
        u = d["key"]["can"]
        for r in d["khoang_ho"]["tuyen"]:
            if not r["am_nen"]:
                routes.append({"ten": f"{u} · {r['ten']}", "he": r["he"], "bo_mon": r["bo_mon"], "od": r["od_mm"], "tim": [(tuple(t["a"]), tuple(t["b"]), t["id"]) for t in r["tim"]]})
                home_of[routes[-1]["ten"]] = u
        for z in d["khoang_ho"]["vat_the"]:
            solids.append({"ma": z["ma"], "ten": f"{u} · {z['ten']}", "bo_mon": z["bo_mon"], "nua_cao": z["nua_cao_mm"], "p": [tuple(q) for q in z["hinh"]]})
            home_of[solids[-1]["ten"]] = u
    ends = defaultdict(list)                                            # nơi hai căn cùng đổ vào: trục đứng cùng hệ
    for d in (a, b):
        for n in d["nodes"]:
            if n["type"] == "truc_riser":
                ends[n["he"]].append((n["xy"], n["co_ky_hieu_mm"] / 2 + 100))
    he = {r["ten"]: r["he"] for r in routes}
    joined = lambda x, y, p: he.get(x) == he.get(y) and any(math.dist(p, q) <= r for q, r in ends[he[x]])
    cfg = {"giu_lan": sorted(netd), **{k: v for k, v in (prof.get("chong_he") or {}).items() if k in plan_clearance.DEFAULTS}}
    got = plan_clearance.measure(routes, solids, joined, cfg)
    cross = {k: [x for x in v if home_of[x["a"]] != home_of[x["b"]]] for k, v in got.items()}
    slim = lambda x: {k: x[k] for k in ("a", "b", "tim_tim", "mep_mep", "dai_mm", "chenh_tim_toi_thieu_mm") if k in x} | ({"tai": [round(v) for v in x["p"]]} if "p" in x else {"tai": [round(v) for v in x["quang"][0]["a"]]})
    return {k: [slim(x) for x in v] for k, v in cross.items()}
