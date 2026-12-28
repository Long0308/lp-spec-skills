# -*- coding: utf-8 -*-
"""TUYẾN ỐNG VÀ TƯỜNG (DI-41, 26/12/2026): đếm chỗ tuyến ống thi công cắt mặt tường, dựng lại HÌNH tuyến cho không xuyên tường tuỳ tiện, chỗ phải xuyên thì
vuông góc và có ký hiệu ống lót; thiết bị gắn tường nhận ống từ phía phòng, vuông góc với mặt tường, đầu ống có ký hiệu ống đi xuống.

Đọc trên bộ shop mẫu (bản in PDF, đọc bằng mắt 26/12/2026; không tệp nào của mẫu nằm trong skill):
  - Hầm (tờ ống nổi tổng và phần 1 của bộ chiếu sáng, phần 1 của bộ cấp nguồn): một TRỤC ống D20 chạy dọc hành lang, từ trục rẽ VUÔNG GÓC vào từng phòng qua
    cửa hoặc qua tường tại một điểm; không tuyến nào chạy xiên hay chạy thẳng xuyên qua nhiều phòng. Chuỗi kích thước của bộ cấp nguồn đi qua chỗ xuyên tường và
    ghi cả bề dày tường (2230 · 230 · 6050 · 230 · 2390; số 230 là bề dày tường: đọc theo mắt).
  - Căn hộ (tổng thể ống của hai căn; ống + kéo dây cấp nguồn, chiếu sáng): tuyến trên trần đi ngang dọc theo phòng, sang phòng bên bằng MỘT chỗ xuyên tường vuông
    góc; tới ổ cắm, công tắc trên tường có một ký hiệu nhỏ ở đầu ống chỗ ống rời mặt bằng đi xuống; phần đứng trong tường thể hiện ở tờ mặt cắt (electrical_wall).
  - Bảng ký hiệu của bộ hầm: dòng ỐNG ĐI LÊN/XUỐNG là hai vòng tròn nhỏ đặt cạnh nhau (tiếp xúc); hộp đấu nối là năm khối theo số nhánh (electrical_shop).

Dữ liệu bốc (`dien/<bộ>/<tờ>.json`, bước `dien`) không biết tường: tuyến ở đó nối thiết bị này sang thiết bị kế tiếp của cùng mạch bằng đoạn ngang/dọc ngắn
nhất. Mô-đun này chạy ở bước `dien-cad` (electrical_shop.build), khi đã đọc được mặt tường từ PDF; chỉ đổi HÌNH tuyến: số mạch, thiết bị được nối, mã dây theo
mạch giữ nguyên. Quy định: khối `electrical.shop.routing` (ghi chú `_routing` trong tokens.json); `routing.on: false` thì giữ tuyến như dữ liệu bốc.

  Walls(faces, tol)                           mặt tường xếp sẵn để tra nhanh theo khoảng
  segment_hits(a, b, walls)                   mặt tường mà đoạn a→b đi XUYÊN qua: [(vị trí dọc đoạn, vuông góc?)]; song song, nằm trên nét, chạm đầu: không tính
  walls_crossed(hits, thick)                  gom các mặt cách nhau không quá `thick` dọc đoạn thành MỘT bức tường
  crossings(pts, walls, cfg)                  mọi chỗ một đa tuyến xuyên tường: điểm giữa bức tường, hướng đi, số mặt, bề dày, vuông góc?
  summary(polylines, walls, cfg)              số đo một tập tuyến: số tuyến, số tuyến có xuyên, số lần xuyên, số lần xiên, số đoạn thẳng xuyên quá mức, mét
  links_of(legs, is_terminal)                 gộp các đoạn hai điểm của MỘT mạch thành LINK giữa thiết bị và nút rẽ (đỉnh gãy giữa đường của cách vẽ cũ không là nút)
  Router(walls, cfg).route(a, b, circuit, term)   đường ngang dọc từ a tới b trên lưới cục bộ: phạt mỗi lần xuyên tường, giảm giá đoạn đi chung tuyến đã có (trục), phạt rẽ
  reroute(routes, homes, faces, devices, shop, gid_of)   dựng lại hình mọi tuyến có hệ của một tờ; trả (tuyến, tuyến về tủ, bảng kê trước/sau, ký hiệu cần vẽ)
"""
from __future__ import annotations

import bisect
import heapq
import math
from collections import Counter, defaultdict

TOL = 50.0                                                              # mặt tường "đi qua" một toạ độ khi hụt không quá chừng này (như wall_tol_mm)
FORBID = 1e7                                                            # phạt chỗ cấm: tới thiết bị gắn tường không từ phía phòng hoặc không vuông góc mặt tường
DEFAULTS = {"on": True, "cross_penalty_mm": 6000.0, "wall_thick_mm": 400.0, "max_wall_crossings": 1, "window_mm": 4000.0, "clearance_mm": 150.0,
            "share_factor": 0.5, "turn_penalty_mm": 300.0, "approach_mm": 300.0, "max_nodes": 6000, "merge_mm": 10.0, "tol_mm": TOL,
            "sleeve": {"on": True, "width_mm": 1.5, "extend_mm": 1.0}, "drop": {"on": True, "size_mm": 1.5, "offset_mm": 2.0, "block": None}}


def cfg_of(shop: dict | None) -> dict:
    """Quy định `routing` của khối `electrical.shop`, điền mặc định trong mã cho khoá thiếu (tokens.json ghi đè)."""
    over = (shop or {}).get("routing") or {}
    out = {**DEFAULTS, **over}
    for key in ("sleeve", "drop"):
        out[key] = {**DEFAULTS[key], **(over.get(key) or {})}
    return out


# ------------------------------------------------------------------ mặt tường và chỗ cắt
class Walls:
    """Mặt tường (mm) xếp theo toạ độ để tra nhanh: `ver` [(x, y0, y1)] theo x, `hor` [(y, x0, x1)] theo y; `faces` là kết quả của electrical_shop.split_faces."""

    def __init__(self, faces, tol: float = TOL):
        ver, hor = faces if faces else ([], [])
        self.ver, self.hor, self.tol = sorted(ver), sorted(hor), tol
        self.vx, self.hy = [f[0] for f in self.ver], [f[0] for f in self.hor]

    def __bool__(self) -> bool:
        return bool(self.ver or self.hor)

    def between(self, vertical: bool, lo: float, hi: float, at: float) -> list:
        """Vị trí các mặt (đứng nếu `vertical`, ngang nếu không) nằm HẲN trong (lo, hi) và đi qua toạ độ `at` của phương kia (dung sai `tol`)."""
        faces, keys = (self.ver, self.vx) if vertical else (self.hor, self.hy)
        i, out = bisect.bisect_right(keys, lo + 1e-6), []
        while i < len(faces) and faces[i][0] < hi - 1e-6:
            pos, c0, c1 = faces[i]
            if c0 - self.tol <= at <= c1 + self.tol:
                out.append(pos)
            i += 1
        return out


def _walls(faces) -> Walls:
    return faces if isinstance(faces, Walls) else Walls(faces)


def segment_hits(a: tuple, b: tuple, faces, tol: float | None = None) -> list:
    """[(vị trí dọc đoạn tính từ a, vuông góc?)] các mặt tường mà đoạn a→b đi xuyên qua, tăng dần. Đoạn song song với mặt (kể cả nằm trên nét) hay chỉ chạm đầu
    thì không tính; đoạn ngang hoặc dọc (lệch không quá `tol`) cắt vuông góc, đoạn xiên cắt không vuông góc."""
    w = _walls(faces)
    tol = w.tol if tol is None else tol
    dx, dy = b[0] - a[0], b[1] - a[1]
    length = math.hypot(dx, dy)
    if length < 1e-6:
        return []
    horizontal, vertical = abs(dy) <= tol, abs(dx) <= tol
    if horizontal and not vertical:
        return sorted((abs(x - a[0]), True) for x in w.between(True, min(a[0], b[0]), max(a[0], b[0]), a[1]))
    if vertical and not horizontal:
        return sorted((abs(y - a[1]), True) for y in w.between(False, min(a[1], b[1]), max(a[1], b[1]), a[0]))
    out = []
    for faces_, keys, idx in ((w.ver, w.vx, 0), (w.hor, w.hy, 1)):      # đoạn xiên: giao với từng đường mặt tường trong khoảng
        lo, hi = min(a[idx], b[idx]), max(a[idx], b[idx])
        i = bisect.bisect_right(keys, lo + 1e-6)
        while i < len(faces_) and faces_[i][0] < hi - 1e-6:
            pos, c0, c1 = faces_[i]
            t = (pos - a[idx]) / (dx if idx == 0 else dy)
            other = (a[1] + t * dy) if idx == 0 else (a[0] + t * dx)
            if 1e-6 < t < 1 - 1e-6 and c0 - tol <= other <= c1 + tol:
                out.append((t * length, False))
            i += 1
    return sorted(out)


def walls_crossed(hits: list, thick: float) -> list:
    """Gom các mặt cách nhau không quá `thick` dọc đoạn thành MỘT bức tường (hai mặt của một bức tường là một lần xuyên). Trả [{"at", "end", "faces", "perp"}]."""
    out = []
    for pos, perp in sorted(hits):
        if out and pos - out[-1]["at"] <= thick:
            out[-1].update(end=pos, faces=out[-1]["faces"] + 1, perp=out[-1]["perp"] and perp)
        else:
            out.append({"at": pos, "end": pos, "faces": 1, "perp": perp})
    return out


def crossings(pts: list, faces, cfg: dict | None = None) -> list:
    """Mọi chỗ một đa tuyến (mm) xuyên tường: [{"seg": chỉ số đoạn, "pt": điểm giữa bức tường trên đoạn, "dir": vectơ đơn vị hướng đi, "thick": khoảng giữa mặt đầu và
    mặt cuối, "faces": số mặt, "perp": vuông góc?}]."""
    cfg = cfg or DEFAULTS
    w, out = _walls(faces), []
    for i, (a, b) in enumerate(zip(pts, pts[1:])):
        length = math.dist(a, b)
        if length < 1e-6:
            continue
        u = ((b[0] - a[0]) / length, (b[1] - a[1]) / length)
        for x in walls_crossed(segment_hits(a, b, w, cfg.get("tol_mm")), cfg.get("wall_thick_mm", 400.0)):
            mid = (x["at"] + x["end"]) / 2
            out.append({"seg": i, "pt": (a[0] + u[0] * mid, a[1] + u[1] * mid), "dir": u, "thick": x["end"] - x["at"], "faces": x["faces"], "perp": x["perp"]})
    return out


def summary(polylines: list, faces, cfg: dict | None = None) -> dict:
    """Số đo của một tập tuyến: routes, crossing (tuyến có ít nhất một lần xuyên), walls (số lần xuyên), skew (không vuông góc), over (đoạn thẳng xuyên quá
    `max_wall_crossings` bức tường), m (mét)."""
    cfg = cfg or DEFAULTS
    w, limit = _walls(faces), int(cfg.get("max_wall_crossings", 1))
    out = Counter(routes=len(polylines))
    for pts in polylines:
        hits = crossings(pts, w, cfg)
        out["walls"] += len(hits)
        out["skew"] += sum(1 for h in hits if not h["perp"])
        out["crossing"] += bool(hits)
        out["over"] += sum(1 for _, n in Counter(h["seg"] for h in hits).items() if n > limit)
        out["m"] += sum(math.dist(a, b) for a, b in zip(pts, pts[1:])) / 1000
    return {k: (round(out[k], 2) if k == "m" else out[k]) for k in ("routes", "crossing", "walls", "skew", "over", "m")}


# ------------------------------------------------------------------ link của một mạch
def _axis(a: tuple, b: tuple, tol: float):
    """("h", y) đoạn ngang, ("v", x) đoạn dọc, None đoạn xiên hay quá ngắn."""
    dx, dy = abs(b[0] - a[0]), abs(b[1] - a[1])
    if dy <= tol < dx:
        return "h", a[1]
    if dx <= tol < dy:
        return "v", a[0]
    return None


def links_of(legs: list, is_terminal, tol: float = 1.0) -> list:
    """legs: [(a, b, cờ)] đoạn hai điểm (mm) của MỘT mạch. Hai đoạn gặp nhau ở một nút bậc hai không phải thiết bị (`is_terminal(điểm)` False) và cùng cờ thì nối thành
    một link: đỉnh gãy chữ L của cách vẽ cũ nằm giữa đường, không phải nút. Trả [{"pts": [...], "new": cờ}] theo thứ tự đoạn đầu."""
    key = lambda p: (round(p[0] / tol), round(p[1] / tol))
    at, where = defaultdict(list), {}
    for i, (a, b, _) in enumerate(legs):
        for p in (a, b):
            at[key(p)].append(i)
            where.setdefault(key(p), p)

    def passable(k) -> bool:
        return len(at[k]) == 2 and legs[at[k][0]][2] == legs[at[k][1]][2] and not is_terminal(where[k])

    used, out = set(), []
    for i in range(len(legs)):
        if i in used:
            continue
        used.add(i)
        a, b, flag = legs[i]
        pts = [a, b]
        for tail in (True, False):                                      # kéo dài về phía b rồi phía a
            while True:
                k = key(pts[-1] if tail else pts[0])
                j = next((x for x in at[k] if x not in used), None)
                if j is None or not passable(k):
                    break
                used.add(j)
                a2, b2, _ = legs[j]
                nxt = b2 if key(a2) == k else a2
                pts.append(nxt) if tail else pts.insert(0, nxt)
        out.append({"pts": pts, "new": flag})
    return out


def _covered(intervals: list, lo: float, hi: float) -> float:
    """Độ dài phần [lo, hi] được hợp các khoảng phủ."""
    total, cur = 0.0, None
    for x0, x1 in sorted((max(lo, p), min(hi, q)) for p, q in intervals if q > lo and p < hi):
        if cur is None or x0 > cur[1]:
            total += (cur[1] - cur[0]) if cur else 0.0
            cur = [x0, x1]
        else:
            cur[1] = max(cur[1], x1)
    return total + ((cur[1] - cur[0]) if cur else 0.0)


# ------------------------------------------------------------------ tìm đường trên lưới cục bộ
class Router:
    """Tìm đường ngang dọc cho từng link trên lưới Hanan cục bộ quanh hai đầu: đường lưới là hai đầu link, đầu các đoạn đã đặt (để đi chung), hai bên mỗi mặt tường
    và hai bên đầu mút của mặt (để đi dọc tường, qua cửa, vòng qua đầu tường), điểm tiếp cận thiết bị gắn tường. Giá một cạnh = chiều dài phần chưa có ống + phần đi
    chung ống của mạch khác × `share_factor` (đoạn của chính mạch: 0) + `cross_penalty_mm` × số bức tường cạnh đó xuyên qua; mỗi lần rẽ cộng `turn_penalty_mm`.
    Đoạn đã đặt: `lay(a, b, circuit)`; cùng hệ đi chung được, khác hệ không (mỗi Router một hệ)."""

    def __init__(self, walls: Walls, cfg: dict):
        self.walls, self.cfg = walls, cfg
        self.laid = defaultdict(list)                                   # (trục, toạ độ đường) -> [(lo, hi, mạch)]
        self.tol = float(cfg.get("tol_mm", TOL))

    @staticmethod
    def _line_key(v: float) -> float:
        return round(v, 1)

    def lay(self, a: tuple, b: tuple, circuit) -> None:
        ax = _axis(a, b, self.tol)
        if ax is None:
            return
        axis, line = ax
        i = 0 if axis == "h" else 1
        self.laid[(axis, self._line_key(line))].append((min(a[i], b[i]), max(a[i], b[i]), circuit))

    def coverage(self, axis: str, line: float, lo: float, hi: float, circuit) -> tuple:
        """(mm đã có ống của chính mạch, mm đã có ống của mạch khác cùng hệ) trên đoạn [lo, hi] của đường `line`."""
        spans = self.laid.get((axis, self._line_key(line))) or []
        own = _covered([(p, q) for p, q, c in spans if c == circuit], lo, hi)
        return own, _covered([(p, q) for p, q, _ in spans], lo, hi) - own

    def edge_cost(self, axis: str, line: float, lo: float, hi: float, circuit) -> tuple:
        """(giá, số bức tường xuyên) của cạnh ngang (axis "h": y = line, x từ lo tới hi) hoặc dọc ("v": x = line, y từ lo tới hi)."""
        own, other = self.coverage(axis, line, lo, hi, circuit)
        base = (hi - lo - own - other) + other * float(self.cfg.get("share_factor", 0.5))
        hits = [(p - lo, True) for p in self.walls.between(axis == "h", lo, hi, line)]
        n = len(walls_crossed(hits, float(self.cfg.get("wall_thick_mm", 400.0))))
        return base + n * float(self.cfg.get("cross_penalty_mm", 6000.0)), n

    @staticmethod
    def conforms(t: tuple, q: tuple, term: dict) -> bool:
        """Cạnh t–q ở thiết bị gắn tường `t` có hợp lệ không: vuông góc với mặt tường (mặt ngang thì cạnh dọc) và q nằm về phía phòng (`side`) so với t."""
        hor, side = term["hor"], term["side"]
        if hor:
            return abs(q[0] - t[0]) <= 1e-6 and (q[1] - t[1]) * side > 0
        return abs(q[1] - t[1]) <= 1e-6 and (q[0] - t[0]) * side > 0

    def _coords(self, a: tuple, b: tuple, term: dict, window: float) -> tuple:
        """(xs, ys) các đường lưới trong cửa sổ quanh a, b: toạ độ cứng (hai đầu, đoạn đã đặt, điểm tiếp cận thiết bị) giữ nguyên, toạ độ mềm (hai bên mặt tường, hai bên
        đầu mút) chỉ thêm khi cách mọi toạ độ đã có quá `merge_mm`; quá `max_nodes` nút thì nới bước gộp."""
        c, approach = float(self.cfg.get("clearance_mm", 150.0)), float(self.cfg.get("approach_mm", 300.0))
        x0, y0, x1, y1 = min(a[0], b[0]) - window, min(a[1], b[1]) - window, max(a[0], b[0]) + window, max(a[1], b[1]) + window
        hard_x, hard_y = {a[0], b[0]}, {a[1], b[1]}
        for t, info in term.items():
            if info["hor"]:
                hard_y.add(t[1] + info["side"] * approach)
            else:
                hard_x.add(t[0] + info["side"] * approach)
        for (axis, line), spans in self.laid.items():
            if axis == "h" and y0 <= line <= y1:
                hard_y.add(line)
                hard_x.update(v for lo, hi, _ in spans for v in (lo, hi) if x0 <= v <= x1)
            elif axis == "v" and x0 <= line <= x1:
                hard_x.add(line)
                hard_y.update(v for lo, hi, _ in spans for v in (lo, hi) if y0 <= v <= y1)
        soft_x, soft_y = set(), set()
        for x, ya, yb in self.walls.ver:
            if x0 - c <= x <= x1 + c and yb >= y0 and ya <= y1:
                soft_x.update((x - c, x + c))
                soft_y.update((ya - c, yb + c))
        for y, xa, xb in self.walls.hor:
            if y0 - c <= y <= y1 + c and xb >= x0 and xa <= x1:
                soft_y.update((y - c, y + c))
                soft_x.update((xa - c, xb + c))
        inside = lambda vals, lo, hi: {v for v in vals if lo <= v <= hi}
        hard_x, hard_y, soft_x, soft_y = inside(hard_x, x0, x1), inside(hard_y, y0, y1), inside(soft_x, x0, x1), inside(soft_y, y0, y1)

        def merge(hard: set, soft: set, step: float) -> list:
            out = sorted(hard)
            for v in sorted(soft):
                i = bisect.bisect_left(out, v)
                if (i < len(out) and abs(out[i] - v) <= step) or (i > 0 and abs(out[i - 1] - v) <= step):
                    continue
                out.insert(i, v)
            return out
        step, limit = float(self.cfg.get("merge_mm", 10.0)), int(self.cfg.get("max_nodes", 6000))
        for _ in range(6):
            xs, ys = merge(hard_x, soft_x, step), merge(hard_y, soft_y, step)
            if len(xs) * len(ys) <= limit:
                return xs, ys
            step *= 2
        return sorted(hard_x), sorted(hard_y)

    def route(self, a: tuple, b: tuple, circuit, term: dict | None = None, window: float | None = None) -> tuple | None:
        """Đường rẻ nhất từ a tới b: (các đỉnh đã gộp điểm thẳng hàng, giá). term = {điểm đầu: {"hor", "side"}} ràng buộc rời/tới thiết bị gắn tường. Không tìm được thì None."""
        term = term or {}
        window = float(window or self.cfg.get("window_mm", 4000.0))
        xs, ys = self._coords(a, b, term, window)
        ix, iy = {x: i for i, x in enumerate(xs)}, {y: j for j, y in enumerate(ys)}
        if a[0] not in ix or a[1] not in iy or b[0] not in ix or b[1] not in iy:
            return None
        start, goal = (ix[a[0]], iy[a[1]]), (ix[b[0]], iy[b[1]])
        if start == goal:
            return [a], 0.0
        turn, nx, ny = float(self.cfg.get("turn_penalty_mm", 300.0)), len(xs), len(ys)
        cache = {}

        def cost(axis, line, lo, hi) -> float:
            k = (axis, line, lo, hi)
            if k not in cache:
                cache[k] = self.edge_cost(axis, line, lo, hi, circuit)[0]
            return cache[k]
        dist, prev = {(*start, 2): 0.0}, {}
        heap = [(0.0, start[0], start[1], 2)]
        end_state = None
        while heap:
            d0, i, j, d = heapq.heappop(heap)
            if dist.get((i, j, d), math.inf) < d0:
                continue
            if (i, j) == goal:
                end_state = (i, j, d)
                break
            for di, dj, nd in ((1, 0, 0), (-1, 0, 0), (0, 1, 1), (0, -1, 1)):
                i2, j2 = i + di, j + dj
                if not (0 <= i2 < nx and 0 <= j2 < ny):
                    continue
                step = cost("h", ys[j], min(xs[i], xs[i2]), max(xs[i], xs[i2])) if nd == 0 else cost("v", xs[i], min(ys[j], ys[j2]), max(ys[j], ys[j2]))
                if d not in (nd, 2):
                    step += turn
                if (i, j) == start and a in term and not self.conforms(a, (xs[i2], ys[j2]), term[a]):
                    step += FORBID
                if (i2, j2) == goal and b in term and not self.conforms(b, (xs[i], ys[j]), term[b]):
                    step += FORBID
                nd0 = d0 + step
                if nd0 < dist.get((i2, j2, nd), math.inf):
                    dist[(i2, j2, nd)] = nd0
                    prev[(i2, j2, nd)] = (i, j, d)
                    heapq.heappush(heap, (nd0, i2, j2, nd))
        if end_state is None:
            return None
        pts, st = [], end_state
        while st is not None:
            pts.append((xs[st[0]], ys[st[1]]))
            st = prev.get(st)
        pts.reverse()
        return _straight(pts), dist[end_state]

    def cost_of(self, pts: list, circuit, term: dict | None = None) -> float:
        """Giá của một đường đã có (để so với đường tìm được): tổng giá cạnh, phạt rẽ, phạt chỗ cấm ở hai đầu; có đoạn xiên thì vô cùng."""
        term, total, turn = term or {}, 0.0, float(self.cfg.get("turn_penalty_mm", 300.0))
        pts = _straight(pts)
        for k, (p, q) in enumerate(zip(pts, pts[1:])):
            ax = _axis(p, q, self.tol)
            if ax is None:
                return math.inf
            axis, line = ax
            i = 0 if axis == "h" else 1
            total += self.edge_cost(axis, line, min(p[i], q[i]), max(p[i], q[i]), circuit)[0] + (turn if k else 0.0)
        if len(pts) >= 2:
            if pts[0] in term and not self.conforms(pts[0], pts[1], term[pts[0]]):
                total += FORBID
            if pts[-1] in term and not self.conforms(pts[-1], pts[-2], term[pts[-1]]):
                total += FORBID
        return total


def _straight(pts: list) -> list:
    """Bỏ điểm trùng và điểm nằm giữa hai điểm thẳng hàng."""
    out = []
    for p in pts:
        if out and math.dist(out[-1], p) < 1e-6:
            continue
        if len(out) >= 2 and abs((out[-1][0] - out[-2][0]) * (p[1] - out[-1][1]) - (out[-1][1] - out[-2][1]) * (p[0] - out[-1][0])) < 1e-3 \
                and (out[-1][0] - out[-2][0]) * (p[0] - out[-1][0]) + (out[-1][1] - out[-2][1]) * (p[1] - out[-1][1]) > 0:
            out[-1] = p
            continue
        out.append(p)
    return out


def _split(segs: list, tol: float) -> list:
    """Tách mỗi đoạn tại mọi đầu đoạn khác nằm trong lòng nó trên cùng đường (kể cả đầu của nhánh rẽ chữ T), để đoạn đi chung của nhiều mạch trùng nhau từng mắt
    và mỗi nút rẽ là đầu đoạn. segs: [(a, b, mạch, cờ)] ngang/dọc. Trả cùng dạng."""
    key = lambda v: round(v, 1)
    cuts = defaultdict(set)
    for a, b, _, _ in segs:
        for p in (a, b):
            cuts[("h", key(p[1]))].add(p[0])
            cuts[("v", key(p[0]))].add(p[1])
    out = []
    for a, b, circuit, flag in segs:
        ax = _axis(a, b, tol)
        if ax is None:
            out.append((a, b, circuit, flag))
            continue
        axis, line = ax
        i = 0 if axis == "h" else 1
        lo, hi = (a, b) if a[i] <= b[i] else (b, a)
        inner = sorted(v for v in cuts[(axis, key(line))] if lo[i] + 1.0 < v < hi[i] - 1.0)
        chain = [lo, *(((v, line) if axis == "h" else (line, v)) for v in inner), hi]
        for p, q in zip(chain, chain[1:]):
            out.append((p, q, circuit, flag))
    return out


# ------------------------------------------------------------------ cả tờ
def reroute(routes: list, homes: list, faces, devices: list, shop: dict | None, gid_of) -> tuple:
    """Dựng lại hình tuyến ống của một tờ theo luật đọc từ mẫu.

    routes: [{"pts": [(x, y) mm], "new": đề xuất?, "circuit"}] như `s["shop"]` đã đổi sang mm; homes: [{"pts", "circuit", "to"}]; faces: (mặt đứng, mặt ngang) từ
    electrical_shop.split_faces; devices: [{"centre", "box": (x0, y0, x1, y1), "kind", "mount", "size"}]; shop: khối `electrical.shop`; gid_of(mạch) -> hệ hoặc None.
    Trả (routes2, homes2, info): tuyến không có hệ giữ nguyên; tuyến có hệ tách thành đoạn hai điểm (mỗi mạch một bản của đoạn đi chung) để nơi vẽ gộp theo đoạn;
    info = {"on", "skipped", "groups": {hệ: {"before", "after", "links", "rerouted", "oblique", "m_before", "m_after"}}, "sleeves": [chỗ xuyên tường vuông góc cần ký hiệu],
    "drops": [(tâm thiết bị gắn tường có ống chạm, hướng ra phòng)], "terminals": số thiết bị gắn tường, tổng before/after}.
    """
    from . import electrical_wall as wall
    cfg = cfg_of(shop)
    walls = Walls(faces, float(cfg.get("tol_mm", TOL)))
    info = {"on": bool(cfg.get("on", True)), "skipped": None, "groups": {}, "sleeves": [], "drops": [], "terminals": 0, "max_wall_crossings": int(cfg.get("max_wall_crossings", 1)),
            "before": summary([q["pts"] for q in routes if gid_of(q.get("circuit"))] + [h["pts"] for h in homes if gid_of(h.get("circuit"))], walls, cfg)}
    if not info["on"] or not walls:
        info["skipped"] = "routing.on tắt" if not info["on"] else "không đọc được mặt tường"
        info["after"] = info["before"]
        return routes, homes, info
    tol = walls.tol
    # thiết bị gắn tường: bám mặt tường như tờ thiết bị trên tường (cùng ngưỡng), để biết hướng tiếp cận; mọi thiết bị: ô lưới để nhận đầu đoạn là thiết bị
    wcfg = (shop or {}).get("wall_sheet") or {}
    kinds = wcfg.get("kinds") or ()
    wall_devs = [{"centre": d["centre"], "size": d.get("size", 0.0)} for d in devices if wall.is_wall(d.get("kind"), d.get("mount"), kinds)]
    attached, _loose = wall.attach(wall_devs, (walls.ver, walls.hor), float(wcfg.get("snap_mm", 1500.0)), tol)
    snap = lambda p: (round(p[0] / 20.0), round(p[1] / 20.0))
    term_of = {}
    for w in attached:
        for d in w["devices"]:
            term_of[snap(d["centre"])] = {"hor": w["hor"], "side": w["side"], "centre": d["centre"], "size": d["size"]}
    info["terminals"] = len(term_of)
    cells = defaultdict(list)
    for d in devices:
        x0, y0, x1, y1 = d["box"]
        for cx in range(int((x0 - 20) // 1000), int((x1 + 20) // 1000) + 1):
            for cy in range(int((y0 - 20) // 1000), int((y1 + 20) // 1000) + 1):
                cells[(cx, cy)].append((x0 - 20, y0 - 20, x1 + 20, y1 + 20))
    is_terminal = lambda p: any(b[0] <= p[0] <= b[2] and b[1] <= p[1] <= b[3] for b in cells.get((int(p[0] // 1000), int(p[1] // 1000)), ()))
    pin = lambda p: (round(p[0], 1), round(p[1], 1))

    def terms(*pts) -> dict:
        return {p: term_of[snap(p)] for p in pts if snap(p) in term_of}

    out_routes = [q for q in routes if not gid_of(q.get("circuit"))]
    out_homes = []
    touched = {}                                                        # thiết bị gắn tường có đầu tuyến chạm -> hệ của tuyến đó
    all_sleeves = []
    groups = sorted({gid_of(q["circuit"]) for q in routes if gid_of(q.get("circuit"))} | {gid_of(h["circuit"]) for h in homes if gid_of(h.get("circuit"))}, key=str)
    for gid in groups:
        mine = [q for q in routes if gid_of(q.get("circuit")) == gid]
        my_homes = [h for h in homes if gid_of(h.get("circuit")) == gid]
        order = list(dict.fromkeys(q["circuit"] for q in mine))
        legs, seen = defaultdict(list), set()
        for q in mine:
            pts = _straight([pin(p) for p in q["pts"]])
            for a, b in zip(pts, pts[1:]):
                k = (q["circuit"], tuple(sorted((a, b))))
                if k not in seen:
                    seen.add(k)
                    legs[q["circuit"]].append((a, b, bool(q["new"])))
        before_polys = [[a, b] for cid in legs for a, b, _ in legs[cid]]
        router = Router(walls, cfg)
        g = Counter(links=0, rerouted=0, oblique=0)
        chosen = []                                                     # (đỉnh, mạch, cờ)
        todo = [(flag, order.index(cid), n, cid, link) for cid in order for n, link in enumerate(links_of(legs[cid], is_terminal)) for flag in [link["new"]]]
        for _, _, _, cid, link in sorted(todo, key=lambda t: t[:3]):     # tuyến bám dây gốc trước, tuyến đề xuất sau; theo thứ tự mạch
            g["links"] += 1
            pts = link["pts"]
            a, b = pts[0], pts[-1]
            if any(_axis(p, q, tol) is None for p, q in zip(pts, pts[1:])):
                g["oblique"] += 1
                chosen.append((pts, cid, link["new"]))
            elif math.dist(a, b) < 1e-6:
                chosen.append((pts, cid, link["new"]))
            else:
                tm = terms(a, b)
                old = router.cost_of(pts, cid, tm)
                best = router.route(a, b, cid, tm)
                if best and summary([best[0]], walls, cfg)["over"] and float(cfg.get("window_mm", 4000.0)) > 0:
                    wider = router.route(a, b, cid, tm, window=2 * float(cfg.get("window_mm", 4000.0)))
                    if wider and wider[1] < best[1]:
                        best = wider
                if best and best[1] < old - 1e-6:
                    g["rerouted"] += 1
                    pts = best[0]
                chosen.append((pts, cid, link["new"]))
            for p, q in zip(pts, pts[1:]):
                router.lay(p, q, cid)
            for p in (pts[0], pts[-1]):
                if snap(p) in term_of:
                    touched.setdefault(snap(p), gid)
        for h in my_homes:
            pts = _straight([pin(p) for p in h["pts"]])
            if len(pts) >= 2 and all(_axis(p, q, tol) is not None for p, q in zip(pts, pts[1:])) and math.dist(pts[0], pts[-1]) > 1e-6:
                tm = terms(pts[0], pts[-1])
                best = router.route(pts[0], pts[-1], h["circuit"], tm)
                if best and best[1] < router.cost_of(pts, h["circuit"], tm) - 1e-6:
                    g["rerouted"] += 1
                    pts = best[0]
            g["links"] += 1
            for p, q in zip(pts, pts[1:]):
                router.lay(p, q, h["circuit"])
            for p in (pts[0], pts[-1]):
                if snap(p) in term_of:
                    touched.setdefault(snap(p), gid)
            out_homes.append({**h, "pts": pts})
        segs, dup = [], set()
        for p, q, cid, flag in _split([(p, q, cid, flag) for pts, cid, flag in chosen for p, q in zip(pts, pts[1:])], tol):
            if (cid, tuple(sorted((p, q)))) not in dup:                # hai link của cùng mạch dùng chung đoạn tiếp cận thiết bị: một mạch chỉ đi một lượt trong đoạn
                dup.add((cid, tuple(sorted((p, q)))))
                segs.append((p, q, cid, flag))
        out_routes += [{"pts": [p, q], "new": flag, "circuit": cid} for p, q, cid, flag in segs]
        unique = {tuple(sorted((p, q))): (p, q) for p, q, _, _ in segs}
        after_polys = [list(v) for v in unique.values()] + [h["pts"] for h in out_homes if gid_of(h.get("circuit")) == gid]
        before, after = summary(before_polys + [_straight([pin(p) for p in h["pts"]]) for h in my_homes], walls, cfg), summary(after_polys, walls, cfg)
        info["groups"][gid] = {**dict(g), "before": before, "after": after, "m_before": before["m"], "m_after": after["m"]}
        for pts in after_polys:
            all_sleeves += [{**c, "gid": gid} for c in crossings(pts, walls, cfg) if c["perp"]]
    out_homes += [h for h in homes if not gid_of(h.get("circuit"))]
    seen_s, sleeves = set(), []
    for c in all_sleeves:                                               # một chỗ xuyên tường một ký hiệu, dù mấy mạch đi chung hay tuyến về tủ trùng đoạn
        k = (round(c["pt"][0] / 50.0), round(c["pt"][1] / 50.0))
        if k not in seen_s:
            seen_s.add(k)
            sleeves.append(c)
    info["sleeves"] = sleeves
    info["drops"] = [{"centre": term_of[k]["centre"], "dir": (0.0, float(term_of[k]["side"])) if term_of[k]["hor"] else (float(term_of[k]["side"]), 0.0), "gid": g_} for k, g_ in sorted(touched.items())]
    info["after"] = {key: (round(sum(x["after"][key] for x in info["groups"].values()), 2) if key == "m" else sum(x["after"][key] for x in info["groups"].values()))
                     for key in ("routes", "crossing", "walls", "skew", "over", "m")}
    return out_routes, out_homes, info
