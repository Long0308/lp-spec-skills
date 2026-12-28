# -*- coding: utf-8 -*-
"""PHỤ KIỆN, ỐNG MỀM, BẢO ÔN, ỐNG ĐỨNG, NHÂN TẦNG — suy từ mạng tuyến ĐÃ ĐO bằng luật hình học tất định, không mô hình đoán.

Đầu vào là các tuyến của một tờ (takeoffview.runs_of: layer, cls, flow, size, m, line) và phần đếm (counts). Không đo lại nét nào,
nên số mét tim trong quantity.json không đổi; cổng cong/gauntlet_khoi_luong.py vẫn là thước của mét tim.

  nodes_of       nút = các đầu ống chạm nhau (trong node_pt, cộng 3/4 tổng bề rộng với ống gió, thang máng); đầu ống chạm THÂN ống khác (nhánh);
                 hai đầu ống hướng vào nhau cách một khe ngắn dưới gap_pt (co vẽ bằng cung tròn đã bị bỏ ở bước đo).
  items_of       tuyến ngắn hơn short_mm (mm thật) co rút vào nút (_contract), nút chỉ xét cánh là tuyến dài: bậc 2 đổi hướng -> co 45°, co 90°
                 hoặc co góc khác; bậc 2 thẳng mà tim lệch -> lơi (hai co); bậc 2 thẳng khác cỡ -> côn; bậc 3 -> tê (khác cỡ là tê thu, KHÔNG
                 cộng thêm côn); bậc 4 -> chữ thập; từ 5 -> nút nhiều nhánh (cần soi, không vào BOQ).
  flex_of        ống mềm theo lớp (tên lớp trúng flex.layer_rx) và đoạn ống gió cụt, ngắn, kết thúc sát miệng gió đã đếm (ghi rõ là GIẢ ĐỊNH).
  insulation_of  bảo ôn: mét và diện tích theo luật fittings.insulation của profile; thiếu độ dày hoặc thiếu cỡ thì diện tích là "chưa đo".
  risers_of      ống đứng: số trục theo nhãn đã đếm; mét = số trục × chiều cao tầng × số tầng, CHỈ khi profile cho chiều cao tầng.
  floors_of      số tầng của tờ: fittings.floors.by_sheet > from_levels (đọc cột levels của tờ) > default 1. Luôn ghi cả số một tầng và số đã nhân.

Mỗi phụ kiện truy được nguồn: khoá tờ và bộ (tệp tuyen/<bộ>/<khoá>.json), toạ độ trên trang (x, y điểm PDF) và chỉ số các tuyến liên quan (runs).
Ngưỡng và luật đọc từ khoá `fittings` của profile (profiles/tokens.json, hồ sơ dự án ghi đè); mặc định ở DEFAULTS.
"""
from __future__ import annotations

import math
import re
from collections import defaultdict

from . import config

UNSIZED = "chưa gắn cỡ"
NOT_MEASURED = "chưa đo"
KIND_SHEET = {"ong": "PIPE FITTING", "ong_gio": "DUCT FITTING", "thang_mang": "CABLE TRAY FITTING"}        # BoqMenuCatalog.cs
MENU = {"PIPE FITTING": 10, "DUCT FITTING": 4, "CABLE TRAY FITTING": 2}
ELBOW_45, ELBOW_90, ELBOW_OTHER, REDUCER, TEE, TEE_RED, CROSS, MANY = "co 45°", "co 90°", "co góc khác", "côn", "tê", "tê thu", "chữ thập", "nút nhiều nhánh"
FLEX_LAYER, FLEX_TERMINAL = "ống mềm theo lớp", "ống mềm nối miệng gió (giả định)"
_NUM = re.compile(r"\d+(?:\.\d+)?")

DEFAULTS = {
    "_ghi_chu": "Phụ kiện suy từ mạng tuyến đã đo (fittings.py). node_pt: đầu ống chạm nhau; gap_pt: khe co vẽ cung tròn; straight_deg: lệch hướng dưới mức này là thẳng; "
                "elbow_tol_deg: nhận co 45/90 khi lệch góc chuẩn không quá mức này; short_mm: tuyến ngắn hơn (mm thật) co rút vào nút.",
    "node_pt": 1.5,                     # pt — như takeoffview.NET_PT
    "gap_pt": 12.0,                     # pt — như ngưỡng mạng ngắn của quantity: khe do cung tròn bị bỏ ở co
    "straight_deg": 8.0,
    "elbow_tol_deg": 12.0,
    "short_mm": 300.0,                  # mm THẬT — tuyến ngắn hơn được co rút vào nút: chữ của kiểu nét, ký hiệu, cung tròn vẽ nhiều đoạn, đoạn nối giữa hai phụ kiện
    "flex": {"layer_rx": r"FLEX|ONG[-_ ]?MEM", "max_m": 3.0, "reach_pt": 30.0},
    "insulation": [                     # độ dày để null: mét vẫn đo, diện tích "chưa đo" cho tới khi hồ sơ dự án điền độ dày theo spec
        {"name": "Nước lạnh", "flows": ["HVAC · nước lạnh"], "cls": "ong", "thickness_mm": None},
        {"name": "Nước ngưng", "flows": ["HVAC · nước ngưng"], "cls": "ong", "thickness_mm": None},
        {"name": "Gas lạnh", "flows": ["HVAC · VRV / gas lạnh"], "cls": "ong", "thickness_mm": None},
        {"name": "Ống gió cấp, gió tươi", "flows": ["HVAC · ống gió"], "cls": "ong_gio", "layer_rx": r"-S-DUCT|-F-DUCT|SAD|FAD|SUPPLY|FRESH|GIO[-_ ]?(CAP|TUOI)", "thickness_mm": None},
    ],
    "pipe_od_mm": {"DN15": 21.3, "DN20": 26.9, "DN25": 33.7, "DN32": 42.4, "DN40": 48.3, "DN50": 60.3, "DN65": 76.1, "DN80": 88.9, "DN100": 114.3,
                   "DN125": 139.7, "DN150": 168.3, "DN200": 219.1, "DN250": 273.0, "DN300": 323.9, "DN350": 355.6, "DN400": 406.4},   # ISO 4200 ống thép
    "riser": {"floor_height_mm": None},
    "floors": {"default": 1, "from_levels": False, "by_sheet": {}},
}


def settings(prof: dict | None = None) -> dict:
    """Ngưỡng và luật đang dùng = DEFAULTS + khoá `fittings` của profile (trộn sâu)."""
    prof = config.tokens() if prof is None else prof
    return config._merge(DEFAULTS, prof.get("fittings") or {})


# ------------------------------------------------------------------ số tầng

def floors_from_levels(levels: str) -> int:
    """Số tầng đọc từ cột levels của tờ: '12-20 & 22-24' -> 12, '11,12,14' -> 3, '22M' -> 1, '' -> 1. Phần sau dấu ';' là cách đọc của bộ kia, bỏ."""
    text = (levels or "").split(";")[0].upper()
    floors: set = set()
    for a, b in re.findall(r"(\d+)\s*-\s*(\d+)", text):
        lo, hi = sorted((int(a), int(b)))
        if hi - lo < 200:
            floors.update(range(lo, hi + 1))
    text = re.sub(r"\d+\s*-\s*\d+", " ", text)
    floors.update(int(n) if n.isdigit() else n for n in re.findall(r"\d+[A-Z]?", text))
    return max(1, len(floors))


def floors_of(key: str, levels: str, cfg: dict) -> dict:
    """{"n": số tầng áp cho tờ, "source": cau_hinh | levels | mac_dinh, "levels": cột levels}."""
    f = cfg["floors"]
    if key in (f.get("by_sheet") or {}):
        return {"n": max(1, int(f["by_sheet"][key])), "source": "cau_hinh", "levels": levels or ""}
    if f.get("from_levels"):
        return {"n": floors_from_levels(levels), "source": "levels", "levels": levels or ""}
    return {"n": max(1, int(f.get("default") or 1)), "source": "mac_dinh", "levels": levels or ""}


# ------------------------------------------------------------------ nút của mạng tuyến

class _Union:
    def __init__(self, n: int):
        self.p = list(range(n))

    def find(self, i: int) -> int:
        while self.p[i] != i:
            self.p[i] = self.p[self.p[i]]
            i = self.p[i]
        return i

    def join(self, a: int, b: int) -> None:
        a, b = self.find(a), self.find(b)
        self.p[max(a, b)] = min(a, b)


def _widths(runs: list) -> list:
    """Bề rộng (pt) của từng tuyến: ống gió, thang máng lấy từ cỡ như takeoffview._wide; ống nước là 0."""
    from .takeoffview import _wide
    out = [0.0] * len(runs)
    by: dict = defaultdict(list)
    for i, r in enumerate(runs):
        by[r["cls"]].append(i)
    for cls, ids in by.items():
        w = _wide([runs[i] for i in ids])
        if w:
            for i, v in zip(ids, w):
                out[i] = v
    return out


def _sign(a: float) -> int:
    return 1 if a > 1e-9 else -1 if a < -1e-9 else 0


def nodes_of(runs: list, ids: list, cfg: dict) -> list:
    """Nút của các tuyến `ids` (cùng hệ, cùng loại). Trả [{"x", "y", "arms": [(chỉ số tuyến, ux, uy, kiểu)], "ends": [chỉ số tuyến có đầu ở nút]}];
    kiểu = "dau" (đầu tuyến ở nút) | "qua" (thân tuyến đi qua nút, hai cánh). Đoạn thẳng nối hai đầu lọt qua khe (co cung tròn đã bỏ) cũng thành nút."""
    import numpy as np
    n = len(ids)
    if not n:
        return []
    L = np.asarray([runs[i]["line"] for i in ids], dtype=float)
    A, B = L[:, :2], L[:, 2:]
    D = B - A
    ln = np.maximum(np.hypot(D[:, 0], D[:, 1]), 1e-9)
    U = D / ln[:, None]
    wd = _widths(runs)
    W = np.asarray([wd[i] for i in ids], dtype=float) * 0.75
    tol_run = cfg["node_pt"] + W                                    # tol giữa tuyến k và j = node_pt + 0.75 (w_k + w_j) = tol_run[k] + W[j]
    P = np.concatenate([A, B])                                       # đầu 0..n-1 là A, n..2n-1 là B
    owner = np.concatenate([np.arange(n), np.arange(n)])
    u = _Union(2 * n)
    through: dict = defaultdict(set)                                 # đầu k -> {tuyến j đi qua chỗ đó}
    for k in range(2 * n):
        i = owner[k]
        tol = tol_run[i] + W
        d = np.hypot(P[:, 0] - P[k, 0], P[:, 1] - P[k, 1])
        for q in np.nonzero(d <= np.concatenate([tol, tol]))[0]:
            if owner[q] != i:
                u.join(k, int(q))
        # đầu chạm THÂN tuyến khác: hình chiếu nằm trong lòng tuyến, cách đầu tuyến đó hơn tol
        t = np.clip(((P[k] - A) * D).sum(1) / (ln ** 2), 0.0, 1.0)
        perp = np.hypot(*(A + D * t[:, None] - P[k]).T)
        for j in np.nonzero((perp <= tol) & (np.arange(n) != i))[0]:
            j = int(j)
            if abs(U[i, 0] * U[j, 1] - U[i, 1] * U[j, 0]) < 0.05:                # song song: nét chồng còn sót, không phải nhánh
                continue
            along = t[j] * ln[j]
            if along <= tol[j] or ln[j] - along <= tol[j]:                       # sát đầu tuyến j: là nút đầu - đầu
                u.join(k, j if along <= tol[j] else n + j)
            else:
                through[k].add(j)
    # khe ngắn giữa hai đầu CỤT hướng vào nhau: co vẽ bằng cung tròn đã bị bỏ khi đo
    root = [u.find(k) for k in range(2 * n)]
    alone = defaultdict(int)
    for k in range(2 * n):
        alone[root[k]] += 1
    dead = sorted(k for k in range(2 * n) if alone[root[k]] == 1 and not through[k])
    if len(dead) > 1:
        Pd = P[dead]
        Od = np.asarray([U[owner[k]] if k >= n else -U[owner[k]] for k in dead])                      # hướng đi ra khỏi tuyến tại đầu cụt
        Wd = W[owner[dead]]
        for a_i, k in enumerate(dead[:-1]):
            i = owner[k]
            rest = slice(a_i + 1, None)
            dist = np.hypot(*(Pd[rest] - Pd[a_i]).T)
            for b_i in np.nonzero(dist <= cfg["gap_pt"] + Wd[a_i] + Wd[rest])[0]:
                b_i = int(b_i) + a_i + 1
                q, j = dead[b_i], owner[dead[b_i]]
                if j == i:
                    continue
                out_i, out_j, v = Od[a_i], Od[b_i], Pd[b_i] - Pd[a_i]
                cross = out_i[0] * out_j[1] - out_i[1] * out_j[0]
                if abs(cross) < 0.05:                               # thẳng hàng hoặc song song: nối thẳng khi hướng vào nhau, không phải co
                    if np.dot(out_i, out_j) < 0 and abs(v[0] * out_i[1] - v[1] * out_i[0]) <= cfg["node_pt"] + Wd[a_i] + Wd[b_i]:
                        u.join(k, q)
                    continue
                # giao điểm hai đường kéo dài phải nằm PHÍA TRƯỚC cả hai đầu, trong tầm khe
                s = (v[0] * out_j[1] - v[1] * out_j[0]) / cross
                r = (v[0] * out_i[1] - v[1] * out_i[0]) / cross
                if -0.5 <= s <= cfg["gap_pt"] + Wd[a_i] + Wd[b_i] and -0.5 <= r <= cfg["gap_pt"] + Wd[a_i] + Wd[b_i]:
                    u.join(k, q)
    groups: dict = defaultdict(list)
    for k in range(2 * n):
        groups[u.find(k)].append(k)
    nodes = []
    for ks in groups.values():
        runs_at = [owner[k] for k in ks]
        if len(ks) == 1 and not through[ks[0]]:
            nodes.append({"x": float(P[ks[0], 0]), "y": float(P[ks[0], 1]), "arms": [(ids[owner[ks[0]]], *(U[owner[ks[0]]] if ks[0] < n else -U[owner[ks[0]]]), "dau")], "ends": [ids[owner[ks[0]]]]})
            continue
        arms, ends, pts = [], [], [P[k] for k in ks]
        for k in ks:
            i = owner[k]
            if runs_at.count(i) > 1:                                 # tuyến tí hon có cả hai đầu trong một nút: không có hướng, bỏ
                continue
            ux, uy = (U[i] if k < n else -U[i])                      # hướng từ nút đi vào tuyến
            arms.append((ids[i], float(ux), float(uy), "dau"))
            ends.append(ids[i])
        passing = sorted({j for k in ks for j in through[k]} - set(runs_at))
        c = np.mean(pts, axis=0)
        if passing:                                                  # tê: đặt ở hình chiếu của các đầu nhánh lên ống chính
            j = passing[0]
            t = np.clip(((np.asarray(pts) - A[j]) * D[j]).sum(1) / ln[j] ** 2, 0.0, 1.0)
            c = (A[j] + D[j] * t[:, None]).mean(axis=0)
        for j in passing:
            arms += [(ids[j], float(U[j, 0]), float(U[j, 1]), "qua"), (ids[j], float(-U[j, 0]), float(-U[j, 1]), "qua")]
        if len(arms) == 2 and all(a[3] == "dau" for a in arms):     # co: đặt ở giao điểm hai đường kéo dài nếu có
            (i1, x1, y1, _), (i2, x2, y2, _) = arms
            cross = x1 * y2 - y1 * x2
            if abs(cross) > 0.05:
                p1, p2 = P[ks[0]], P[ks[1]]
                v = p2 - p1
                s = (v[0] * y2 - v[1] * x2) / cross                  # p1 + s·a1 = p2 + r·a2
                g = p1 + np.array([x1, y1]) * s
                if math.hypot(*(g - c)) <= cfg["gap_pt"] + 2 * max(W):
                    c = g
        nodes.append({"x": float(c[0]), "y": float(c[1]), "arms": arms, "ends": ends})
    return nodes


# ------------------------------------------------------------------ phân loại nút

def turn_of(a1: tuple, a2: tuple) -> tuple:
    """(góc quay độ, dấu) giữa hai cánh đi ra từ nút: cánh thẳng tiếp nhau -> 0; vuông góc -> 90."""
    dot = max(-1.0, min(1.0, a1[1] * a2[1] + a1[2] * a2[2]))
    return 180.0 - math.degrees(math.acos(dot)), _sign(a1[1] * a2[2] - a1[2] * a2[1])


def elbow_kind(turn: float, cfg: dict) -> str:
    """Loại co theo góc quay: trong elbow_tol_deg quanh 45 hoặc 90 thì là co 45, co 90; nhỏ hơn straight_deg thì không phải co (trả '')."""
    eps = 1e-6                                                       # 180 - acos(...) cho 77,999999 ở góc 78: ranh phải tính theo số ghi trong cấu hình
    if turn <= cfg["straight_deg"] + eps:
        return ""
    for std, kind in ((45.0, ELBOW_45), (90.0, ELBOW_90)):
        if abs(turn - std) <= cfg["elbow_tol_deg"] + eps:
            return kind
    return ELBOW_OTHER


def _known(size: str) -> bool:
    return bool(size) and size != UNSIZED and not size.startswith("rộng")


def _order(size: str) -> float:
    return max((float(v) for v in _NUM.findall(size)), default=0.0)


def _pair_size(a: str, b: str) -> str:
    return " / ".join(sorted({a, b}, key=lambda z: -_order(z)))


def _contract(nodes: list, runs: list, limit_pt: float) -> list:
    """Co rút mọi tuyến ngắn hơn `limit_pt` vào nút: hai nút ở hai đầu của nó thành một nút; nút gộp chỉ giữ cánh của tuyến DÀI (kể cả cánh "qua").
    Vì sao: trên tờ thật 68–72 % số tuyến là đoạn dưới 3 pt (chữ của kiểu nét `CHWR` chạy dọc ống, ký hiệu vẽ trên lớp ống, cung tròn vẽ thành nhiều đoạn);
    xét từng đoạn thì ra hàng trăm co, chữ thập giả. Đoạn nối thật ngắn hơn ngưỡng (nipple, lơi) nằm trong nút gộp và được nhận ở _degree2 (lơi chữ S).
    Trả [{"x", "y", "arms": [(tuyến, ux, uy, kiểu, nút gốc)], "members": [nút gốc], "short": [tuyến ngắn đã gộp]}]."""
    size = {}
    at: dict = defaultdict(list)
    for k, nd in enumerate(nodes):
        for i, _ux, _uy, kind in nd["arms"]:
            if i not in size:
                size[i] = math.dist(runs[i]["line"][:2], runs[i]["line"][2:])
            if kind == "dau":
                at[i].append(k)
    u = _Union(len(nodes))
    for i, ks in at.items():
        if size[i] <= limit_pt and len(ks) == 2:
            u.join(ks[0], ks[1])
    merged: dict = defaultdict(lambda: {"arms": [], "members": [], "seen": set(), "short": set()})
    for k, nd in enumerate(nodes):
        m = merged[u.find(k)]
        m["members"].append(k)
        for i, ux, uy, kind in nd["arms"]:
            if size[i] <= limit_pt:
                m["short"].add(i)                                    # giữ để phụ kiện truy được cả đoạn ngắn đã gộp
                continue
            key = (i, kind, round(ux, 3), round(uy, 3))             # tuyến dài đi QUA hai nút thành viên: chỉ giữ một cặp cánh
            if key in m["seen"]:
                continue
            m["seen"].add(key)
            m["arms"].append((i, ux, uy, kind, k))
    out = []
    for m in merged.values():
        ks = m["members"]
        on_main = [k for k in ks if any(a[3] == "qua" and a[4] == k for a in m["arms"])] or ks
        out.append({"x": sum(nodes[k]["x"] for k in on_main) / len(on_main), "y": sum(nodes[k]["y"] for k in on_main) / len(on_main), "arms": m["arms"], "members": ks, "short": sorted(m["short"])})
    return out


def items_of(runs: list, cfg: dict, mm_pt: float | None = None) -> tuple[list, list]:
    """Phụ kiện của một tờ từ các tuyến. Trả (items, ends): items = [{"kind", "cls", "flow", "layer", "size", "size2", "angle", "x", "y", "runs", "note"}],
    ends = [(chỉ số tuyến, x, y)] các đầu cụt (bậc 1) để tìm ống mềm. `mm_pt` = mm thật của một điểm PDF, để đổi short_mm ra điểm; không cho thì suy từ tuyến."""
    by: dict = defaultdict(list)
    flex_rx = re.compile(cfg["flex"]["layer_rx"], re.I) if (cfg.get("flex") or {}).get("layer_rx") else None
    for i, r in enumerate(runs):
        if flex_rx and flex_rx.search(r["layer"]):                  # ống mềm vẽ gãy khúc: chỗ gãy không phải co, chỗ nối vào ống cứng không phải tê
            continue
        by[(r["flow"], r["cls"])].append(i)
    if mm_pt is None:
        mm_pt = next((r["m"] * 1000 / d for r in runs if (d := math.dist(r["line"][:2], r["line"][2:])) > 1), 0.0)
    limit = cfg["short_mm"] / mm_pt if mm_pt else 0.0
    items, ends = [], []
    for (flow, cls), ids in sorted(by.items()):
        raw = nodes_of(runs, ids, cfg)
        for nd in _contract(raw, runs, limit):
            arms = nd["arms"]
            if not arms:                                             # cụm toàn đoạn ngắn (ký hiệu): không có cánh dài nào
                continue
            if len(arms) == 1:
                ends.append((arms[0][0], nd["x"], nd["y"]))
            elif len(arms) == 2:
                items += _degree2(nd, raw, runs, flow, cls, cfg)
            else:
                items.append(_junction(nd, runs, flow, cls))
    return [{**it, "id": n} for n, it in enumerate(sorted(items, key=lambda it: (it["y"], it["x"])), 1)], ends


def _elbow(kind: str, turn: float, x: float, y: float, run_ids: list, sizes: list, runs: list, flow: str, cls: str, note: str = "") -> dict:
    known = [z for z in sizes if _known(z)]
    size = known[0] if len(set(known)) == 1 else _pair_size(*known[:2]) if len(known) >= 2 else next(iter(sizes), UNSIZED)
    return {"kind": kind, "cls": cls, "flow": flow, "layer": runs[run_ids[0]]["layer"], "size": size, "size2": "", "angle": round(turn, 1),
            "x": round(x, 1), "y": round(y, 1), "runs": run_ids, "note": note}


def _degree2(nd: dict, raw: list, runs: list, flow: str, cls: str, cfg: dict) -> list:
    """Nút hai cánh dài: đổi hướng -> co (đặt ở giao điểm hai đường kéo dài); thẳng mà tim hai cánh lệch nhau -> lơi, hai co ở hai đầu;
    hai cỡ đã biết khác nhau -> côn (co khác cỡ ra cả co lẫn côn). Tuyến dài chỉ đi QUA nút (hai cánh của chính nó) thì không có gì."""
    a1, a2 = nd["arms"]
    if a1[3] == "qua" and a2[3] == "qua":
        return []
    (i1, x1, y1, _k1, n1), (i2, x2, y2, _k2, n2) = a1, a2
    s1, s2 = runs[i1]["size"], runs[i2]["size"]
    ids = sorted({i1, i2} | set(nd["short"]))
    out, note = [], "" if len(nd["members"]) == 1 else f"gộp {len(nd['members'])} nút"
    turn, _sign = turn_of(a1, a2)
    kind = elbow_kind(turn, cfg)
    p1, p2 = (raw[n1]["x"], raw[n1]["y"]), (raw[n2]["x"], raw[n2]["y"])
    if kind:
        x, y = nd["x"], nd["y"]
        cross = x1 * y2 - y1 * x2
        if abs(cross) > 0.05:
            v = (p2[0] - p1[0], p2[1] - p1[1])
            s = (v[0] * y2 - v[1] * x2) / cross                      # p1 + s·a1 = p2 + r·a2
            gx, gy = p1[0] + x1 * s, p1[1] + y1 * s
            if math.hypot(gx - x, gy - y) <= cfg["gap_pt"] + 2 * max(_widths([runs[i1], runs[i2]])):
                x, y = gx, gy
        out.append(_elbow(kind, turn, x, y, ids, [s1, s2], runs, flow, cls, note))
    elif n1 != n2:                                                   # thẳng hàng nhưng đi qua một đoạn nối ngắn: lệch tim là lơi (hai co), không lệch là nối thẳng
        d = (p2[0] - p1[0], p2[1] - p1[1])
        off = abs(d[0] * y1 - d[1] * x1)
        ln = math.hypot(*d)
        if ln > 1e-6 and off > cfg["node_pt"] + sum(_widths([runs[i1], runs[i2]])):
            ang = math.degrees(math.acos(max(-1.0, min(1.0, abs(d[0] * x1 + d[1] * y1) / ln))))
            jog = elbow_kind(ang, cfg)
            if jog:
                out.append(_elbow(jog, ang, p1[0], p1[1], ids, [s1], runs, flow, cls, "lơi"))
                out.append(_elbow(jog, ang, p2[0], p2[1], ids, [s2], runs, flow, cls, "lơi"))
    if _known(s1) and _known(s2) and s1 != s2:
        out.append({"kind": REDUCER, "cls": cls, "flow": flow, "layer": runs[i1]["layer"], "size": _pair_size(s1, s2), "size2": "", "angle": 0.0,
                    "x": round(nd["x"], 1), "y": round(nd["y"], 1), "runs": ids, "note": note})
    return out


def _junction(nd: dict, runs: list, flow: str, cls: str) -> dict:
    """Nút ba cánh dài là tê, bốn là chữ thập (hoặc hai tuyến cắt nhau vẽ chạm: cần soi), hơn nữa là nút nhiều nhánh (cần soi, không vào BOQ)."""
    arms = nd["arms"]
    through = [a[0] for a in arms if a[3] == "qua"]
    main = through[0] if through else max((a[0] for a in arms), key=lambda i: (_order(runs[i]["size"]), runs[i]["m"]))
    sizes = sorted({runs[a[0]]["size"] for a in arms})
    known = [z for z in sizes if _known(z)]
    kind = TEE if len(arms) == 3 else CROSS if len(arms) == 4 else MANY
    size, size2 = runs[main]["size"], ""
    if kind == TEE and len(known) >= 2:
        kind, size2 = TEE_RED, next(z for z in known if z != size) if size in known else known[0]
    note = "" if kind == TEE or kind == TEE_RED else f"{len(arms)} nhánh" if kind == MANY else "hoặc hai tuyến cắt nhau vẽ chạm"
    if len(nd["members"]) > 1:
        note = (note + " · " if note else "") + f"gộp {len(nd['members'])} nút"
    return {"kind": kind, "cls": cls, "flow": flow, "layer": runs[main]["layer"], "size": size, "size2": size2, "angle": 0.0,
            "x": round(nd["x"], 1), "y": round(nd["y"], 1), "runs": sorted({a[0] for a in arms} | set(nd["short"])), "note": note}

# ------------------------------------------------------------------ ống mềm, bảo ôn, ống đứng

def flex_of(runs: list, ends: list, dem: list, cfg: dict) -> dict:
    """Ống mềm: (1) tuyến trên lớp trúng flex.layer_rx — mỗi mạng nối nhau là một ống; (2) GIẢ ĐỊNH: đoạn ống gió cụt dài không quá flex.max_m,
    đầu cụt cách một miệng gió đã đếm không quá flex.reach_pt. Hai nguồn ghi riêng, không trộn."""
    rx = re.compile(cfg["flex"]["layer_rx"], re.I) if cfg["flex"].get("layer_rx") else None
    items = []
    by_layer = {i for i, r in enumerate(runs) if rx and rx.search(r["layer"])}
    nets: dict = defaultdict(list)
    for i in sorted(by_layer):
        nets[(runs[i]["flow"], runs[i]["cls"], runs[i]["net"])].append(i)
    for (flow, cls, _net), ids in sorted(nets.items()):
        x = sum(runs[i]["line"][0] + runs[i]["line"][2] for i in ids) / (2 * len(ids))
        y = sum(runs[i]["line"][1] + runs[i]["line"][3] for i in ids) / (2 * len(ids))
        items.append({"kind": FLEX_LAYER, "cls": cls, "flow": flow, "layer": runs[ids[0]]["layer"], "size": runs[ids[0]]["size"], "m": round(sum(runs[i]["m"] for i in ids), 3),
                      "x": round(x, 1), "y": round(y, 1), "runs": ids, "assumed": False})
    terminals = [(p[0], p[1]) for it in dem or [] if it.get("sheet") == "AIR TERMINAL" for p in it["pts"]]
    if terminals:
        reach, taken = cfg["flex"]["reach_pt"], set()
        for i, x, y in ends:
            r = runs[i]
            if i in by_layer or i in taken or r["cls"] != "ong_gio" or r["m"] > cfg["flex"]["max_m"]:
                continue
            if any(math.hypot(x - tx, y - ty) <= reach for tx, ty in terminals):
                taken.add(i)
                items.append({"kind": FLEX_TERMINAL, "cls": r["cls"], "flow": r["flow"], "layer": r["layer"], "size": r["size"], "m": round(r["m"], 3),
                              "x": round(x, 1), "y": round(y, 1), "runs": [i], "assumed": True})
    note = "" if items else ("bản vẽ không có lớp ống mềm" + ("" if terminals else " và không có nhãn miệng gió để suy đoạn nối") + ": " + NOT_MEASURED)
    return {"items": [{**it, "id": n} for n, it in enumerate(items, 1)], "note": note}


def dims_mm(size: str) -> list:
    return [float(v) for v in _NUM.findall(size or "")]


def perimeter_mm(cls: str, size: str, od: dict, thickness_mm: float | None) -> tuple:
    """(chu vi trần, chu vi ngoài lớp bảo ôn) mm; (None, lý do) khi không tính được."""
    if not _known(size):
        return None, "cỡ chưa đọc được trên bản vẽ"
    t = thickness_mm or 0.0
    if cls == "ong_gio":
        d = dims_mm(size)
        if len(d) != 2:
            return None, "ống gió không ghi đủ hai cạnh"
        return 2 * (d[0] + d[1]), 2 * (d[0] + d[1] + 4 * t)
    if size.startswith("Ø"):                                       # cặp ống gas: hai ống, đường kính ngoài ghi thẳng trên nhãn
        d = dims_mm(size)
        return math.pi * sum(d), math.pi * sum(v + 2 * t for v in d)
    if size in od:
        return math.pi * od[size], math.pi * (od[size] + 2 * t)
    return None, f"không có đường kính ngoài cho {size} trong fittings.pipe_od_mm"


def insulation_of(runs: list, cfg: dict) -> list:
    """[{name, flow, cls, size, layer_rx, thickness_mm, m, bare_m2, m2, reason, runs}] — mỗi luật một nhóm theo cỡ; diện tích null kèm lý do."""
    out: dict = {}
    for rule in cfg.get("insulation") or []:
        rx = re.compile(rule["layer_rx"], re.I) if rule.get("layer_rx") else None
        t = rule.get("thickness_mm")
        for i, r in enumerate(runs):
            if r["flow"] not in rule["flows"] or r["cls"] != rule.get("cls", r["cls"]) or (rx and not rx.search(r["layer"])):
                continue
            key = (rule["name"], r["flow"], r["cls"], r["size"])
            if key not in out:
                bare, outer = perimeter_mm(r["cls"], r["size"], cfg["pipe_od_mm"], t)
                out[key] = {"name": rule["name"], "flow": r["flow"], "cls": r["cls"], "size": r["size"], "layer_rx": rule.get("layer_rx", ""), "thickness_mm": t,
                            "m": 0.0, "bare_m2": 0.0 if bare else None, "m2": 0.0 if bare and t else None,
                            "reason": outer if bare is None else "" if t else "chưa có độ dày bảo ôn trong profile (fittings.insulation[].thickness_mm): diện tích ngoài " + NOT_MEASURED,
                            "_bare": bare, "_outer": outer if bare else None, "runs": []}
            g = out[key]
            g["m"] += r["m"]
            g["runs"].append(i)
            if g["_bare"]:
                g["bare_m2"] += g["_bare"] / 1000 * r["m"]
                if t:
                    g["m2"] += g["_outer"] / 1000 * r["m"]
    rows = []
    for g in out.values():
        g.pop("_bare"), g.pop("_outer")
        rows.append({**g, "m": round(g["m"], 2), "bare_m2": None if g["bare_m2"] is None else round(g["bare_m2"], 2), "m2": None if g["m2"] is None else round(g["m2"], 2)})
    return sorted(rows, key=lambda g: (g["name"], g["flow"], -_order(g["size"]), g["size"]))


def risers_of(dem: list, floors: int, cfg: dict) -> list:
    """Ống đứng theo nhãn đã đếm (mục không có sheet BOQ, tên bắt đầu 'Ống đứng'): số trục; mét chỉ khi profile cho chiều cao tầng."""
    h = cfg["riser"].get("floor_height_mm")
    out = []
    for it in dem or []:
        if it.get("sheet") or not it["name"].startswith("Ống đứng"):
            continue
        tags = sorted({p[2] for p in it["pts"]} or {""})
        n = len(tags)
        out.append({"name": it["name"], "tags": tags, "n": n, "floors": floors, "floor_height_mm": h,
                    "m": round(n * h / 1000 * floors, 2) if h else None,
                    "reason": "" if h else NOT_MEASURED + ": bản vẽ mặt bằng không ghi cao độ tầng, profile chưa đặt fittings.riser.floor_height_mm"})
    return out


# ------------------------------------------------------------------ một tờ, cả hồ sơ

def of_sheet(runs: list, key: str, side: str, group: str, dem: list, levels: str, cfg: dict | None = None, mm_pt: float | None = None) -> dict:
    """Phụ kiện, ống mềm, bảo ôn, ống đứng và số tầng của một tờ. Ghi vào tuyen/<bộ>/<khoá>.json (khoá phu_kien) và tổng vào quantity.json.
    `mm_pt` = mm thật của một điểm PDF (K_MM × tỉ lệ); không cho thì suy từ tuyến."""
    cfg = cfg or settings()
    fl = floors_of(key, levels, cfg)
    items, ends = items_of(runs, cfg, mm_pt)
    flex = flex_of(runs, ends, dem, cfg)
    by_kind: dict = defaultdict(int)
    for it in items:
        by_kind[it["kind"]] += 1
    return {"schema": 1, "key": key, "side": side, "group": group, "floors": fl, "items": items, "flex": flex, "insulation": insulation_of(runs, cfg),
            "risers": risers_of(dem, fl["n"], cfg), "n_ends": len(ends), "by_kind": dict(sorted(by_kind.items())),
            "params": {k: cfg[k] for k in ("node_pt", "gap_pt", "straight_deg", "elbow_tol_deg", "short_mm")}}


def totals(per_sheet: list, sheets: dict) -> dict:
    """Tổng cả hồ sơ từ phần của từng tờ. Mọi bảng có cột một tầng (old, new, paired_*) và cột đã nhân số tầng (*_x)."""
    both = set(sheets["old"]) & set(sheets["new"])
    cols = ("old", "new", "paired_old", "paired_new", "old_x", "new_x", "paired_old_x", "paired_new_x")

    def bump(agg: dict, k: tuple, side: str, key: str, v: float, f: int) -> None:
        a = agg.setdefault(k, {c: 0.0 for c in cols})
        for c, mul in ((side, 1), (side + "_x", f)):
            a[c] += v * mul
            if key in both:
                a["paired_" + c] += v * mul

    fit, flex, ins, ris, ris_tags = {}, {}, {}, {}, defaultdict(set)
    for pk in per_sheet:
        side, key, f = pk["side"], pk["key"], pk["floors"]["n"]
        for it in pk["items"]:
            bump(fit, (it["flow"], it["cls"], it["kind"], it["size"] + (" / " + it["size2"] if it["size2"] else "")), side, key, 1, f)
        for it in pk["flex"]["items"]:
            bump(flex, (it["flow"], it["cls"], it["kind"], "cái"), side, key, 1, f)
            bump(flex, (it["flow"], it["cls"], it["kind"], "m"), side, key, it["m"], f)
        for g in pk["insulation"]:
            for what, v in (("m", g["m"]), ("bare_m2", g["bare_m2"]), ("m2", g["m2"])):
                if v is not None:
                    bump(ins, (g["name"], g["flow"], g["cls"], g["size"], what), side, key, v, f)
                else:
                    ins.setdefault((g["name"], g["flow"], g["cls"], g["size"], what), None)
        for r in pk["risers"]:
            ris_tags[(r["name"], side)].update(r["tags"])
            if key in both:
                ris_tags[(r["name"], "paired_" + side)].update(r["tags"])
            if r["m"] is not None:
                bump(ris, (r["name"], "m"), side, key, r["m"], 1)      # mét ống đứng đã nhân số tầng trong risers_of
            else:
                ris.setdefault((r["name"], "m"), None)

    def rows(agg: dict, names: tuple) -> list:
        out = []
        for k, a in sorted(agg.items(), key=lambda kv: tuple(str(x) for x in kv[0])):
            row = dict(zip(names, k))
            row.update({c: (None if a is None else round(a[c], 2)) for c in cols})
            if a is None:
                row["reason"] = NOT_MEASURED
            out.append(row)
        return out

    riser_rows = rows(ris, ("name", "what"))
    for name in sorted({k[0] for k in ris_tags}):
        riser_rows.append({"name": name, "what": "số trục", **{c: len(ris_tags.get((name, c), ())) for c in ("old", "new", "paired_old", "paired_new")},
                           **{c + "_x": None for c in ("old", "new", "paired_old", "paired_new")}})
    return {"fittings": rows(fit, ("flow", "cls", "kind", "size")), "flex": rows(flex, ("flow", "cls", "kind", "unit")),
            "insulation": rows(ins, ("name", "flow", "cls", "size", "what")), "risers": sorted(riser_rows, key=lambda r: (r["name"], r["what"])),
            "floors": {s: {pk["key"]: pk["floors"] for pk in per_sheet if pk["side"] == s} for s in ("old", "new")}}


def summary(tot: dict, side: str = "new") -> str:
    """Một dòng cho báo cáo: 'co 123 · tê 45 · côn 6 · ống mềm 0 · bảo ôn 230 m'."""
    n: dict = defaultdict(float)
    for r in tot["fittings"]:
        n[r["kind"].split(" ")[0]] += r[side] or 0
    flex = sum(r[side] or 0 for r in tot["flex"] if r["unit"] == "cái")
    ins = sum(r[side] or 0 for r in tot["insulation"] if r["what"] == "m")
    return " · ".join([f"co {int(n['co'])}", f"tê {int(n['tê'])}", f"côn {int(n['côn'])}", f"chữ thập {int(n['chữ'])}", f"ống mềm {int(flex)}", f"bảo ôn {ins:.1f} m"])


def boq_rows(per_sheet: list, side: str, sheets: dict, start: int) -> list:
    """Dòng BoqRowDto cho phụ kiện: mỗi tờ, mỗi (hệ, loại, cỡ) một dòng, số lượng MỘT tầng; số tầng và số đã nhân ghi ở remark.
    Ống mềm, bảo ôn, ống đứng không có sheet trong BoqMenuCatalog nên không thành dòng BOQ, chỉ nằm ở quantity.json và Excel."""
    out = []
    for pk in per_sheet:
        if pk["side"] != side:
            continue
        agg: dict = defaultdict(int)
        for it in pk["items"]:
            if it["kind"] == MANY:                                   # nút nhiều nhánh là chỗ cần soi, không thành dòng BOQ
                continue
            agg[(it["cls"], it["flow"], it["kind"], it["size"] + (" / " + it["size2"] if it["size2"] else ""), it["layer"])] += 1
        f = pk["floors"]["n"]
        for (cls, flow, kind, size, layer), n in sorted(agg.items()):
            flags = ["sơ bộ từ PDF", f"tờ {pk['key']}", "suy từ mạng tuyến đã đo"]
            if f > 1:
                flags.append(f"× {f} tầng = {n * f}")
            if not _known(size.split(" / ")[0]):
                flags.append(UNSIZED)
            out.append({"rowIndex": start + len(out), "codeMain": "", "codeFloor": sheets[pk["key"]]["levels"], "codeSize": size if _known(size.split(' / ')[0]) else "",
                        "description": f"{kind} · {flow}", "typeOfItem": KIND_SHEET[cls], "quantity": n, "layer": layer, "remark": " · ".join(flags), "elementIds": []})
    return out
