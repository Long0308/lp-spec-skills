"""CHIA MẶT BẰNG THÀNH VÙNG CĂN và đếm đầu phun trong từng căn. Tất định: chỉ dùng nét, lớp CAD và chữ có sẵn trên tờ.

    seeds(page)       {số phòng: (x, y)} — đầu đường dóng của thẻ phòng, đơn vị thiết kế đặt nó NẰM TRONG căn
    zones(page, …)    ảnh nhãn (1 px = 1 pt): loang từ các điểm đó, tường chặn lại; hành lang/sảnh/lõi có vùng riêng
    sprinklers(page)  [(x, y, "xuong" | "len")] — đầu phun hướng xuống (tròn đặc) / hướng lên (tròn rỗng)
    schedule(page)    {"xuong": n, "len": n} — số in ở BẢNG THỐNG KÊ THIẾT BỊ PCCC của chính tờ, dùng để kiểm phép đếm

Căn không có đường dóng thì không có trong seeds; số của nó để trống chứ không đoán.
"""
from __future__ import annotations

import re
from collections import Counter

import cv2
import numpy as np

ROOM_RX = r"KS\d+[A-Z]?"
WALLS = {"KT-Tuong", "KT-Betong", "KT-hatch"}
DOORS_ON = {"KT-Cua", "KT-CuaKinh"}                          # cửa và kính: loang qua được nhưng sau khi đã hết chỗ trống
LEADERS = {"", "KT-AREA-TAG", "KT-TAG"}
COMMON_RX = r"LIFT LOBBY|CORRIDOR|TECHNICAL ROOM|HÀNH LANG|SẢNH|KỸ THUẬT|^OP-\d|PANTRY|ICT|THANG|STAIR|OFFICE|VĂN PHÒNG"
HEAD_LAYER = r"F-N-FITTING"
HEAD_D = (6.4, 7.8)                                          # đường kính ký hiệu đầu phun trên tờ 1/100, điểm
DOORS = (41, 46)                                             # khe hở được khép, điểm (~1,5 – 1,6 m ở tỉ lệ 1/100): cửa đôi vào căn hẹp hơn, hành lang 1,7 m rộng hơn
COMMON = 1                                                   # nhãn vùng chung; căn bắt đầu từ 2


def layer(g) -> str:
    return (g.get("layer") or "").split("|")[-1]


def _outline(page, drawings, names=WALLS) -> np.ndarray:
    """Ảnh tường, 1 px = 1 pt."""
    H, W = int(page.rect.height) + 1, int(page.rect.width) + 1
    wall = np.zeros((H, W), np.uint8)
    for g in drawings:
        if layer(g) not in names:
            continue
        for it in g["items"]:
            if it[0] == "l":
                cv2.line(wall, tuple(round(v) for v in it[1]), tuple(round(v) for v in it[2]), 255, 1)
            elif it[0] == "re":
                cv2.rectangle(wall, (round(it[1][0]), round(it[1][1])), (round(it[1][2]), round(it[1][3])), 255, 1)
    return wall


def seeds(page, drawings=None) -> dict:
    drawings = drawings if drawings is not None else page.get_cdrawings()
    _, comp = cv2.connectedComponents((cv2.dilate(_outline(page, drawings, WALLS | DOORS_ON), np.ones((9, 9), np.uint8)) == 0).astype(np.uint8), connectivity=4)
    inside = lambda p: 0 <= p[0] < comp.shape[1] and 0 <= p[1] < comp.shape[0] and comp[int(p[1]), int(p[0])] != comp[2, 2]
    dots, tags = [], {}
    for g in drawings:                                       # chấm tròn cuối đường dóng
        b = g["rect"]
        if g["type"] == "s" and len(g["items"]) == 4 and all(i[0] == "c" for i in g["items"]) and 3.4 < b[2] - b[0] < 5 and abs(b[2] - b[0] - b[3] + b[1]) < .3:
            dots.append(((b[0] + b[2]) / 2, (b[1] + b[3]) / 2))
    for w in page.get_text("words"):
        if re.fullmatch(ROOM_RX, w[4]):
            tags[w[4]] = ((w[0] + w[2]) / 2, (w[1] + w[3]) / 2)
    lines = []
    for g in drawings:
        if layer(g) not in LEADERS or g["type"] != "s" or len(g["items"]) > 2 or g["items"][0][0] != "l":
            continue
        pts = [p for it in g["items"] if it[0] == "l" for p in it[1:3]]
        if max(abs(p[0] - q[0]) + abs(p[1] - q[1]) for p in pts for q in pts) > 14:
            lines.append(pts)
    out = {}
    for no, (x, y) in tags.items():
        best = None
        for pts in lines:
            if not any((abs(p[0] - x) < 75 and abs(p[1] - y) < 16) or (abs(p[1] - y) < 75 and abs(p[0] - x) < 16)
                       or (abs(p[0] - x) < 100 and abs(p[1] - y) < 30) for p in pts):
                continue
            q = max(pts, key=lambda q: (q[0] - x) ** 2 + (q[1] - y) ** 2)
            d = ((q[0] - x) ** 2 + (q[1] - y) ** 2) ** .5
            if d > 45 and (best is None or d > best[0]):
                best = (d, (float(q[0]), float(q[1])))
        end = best and best[1]
        for _ in range(3):                                   # đường dóng gãy khúc: nối tiếp đoạn bắt đầu ngay chỗ đoạn trước dừng
            if not end or inside(end):
                break
            nxt = [max(pts, key=lambda q: abs(q[0] - end[0]) + abs(q[1] - end[1])) for pts in lines if any(abs(p[0] - end[0]) + abs(p[1] - end[1]) < 2.5 for p in pts)]
            nxt = [q for q in nxt if abs(q[0] - x) + abs(q[1] - y) > abs(end[0] - x) + abs(end[1] - y) + 5]
            end = nxt[0] if nxt else None
        if not (end and inside(end)):                        # tờ không vẽ đường dóng: chấm trong nhà gióng thẳng hàng với thẻ
            row = [(max(abs(q[0] - x), abs(q[1] - y)), q) for q in dots if min(abs(q[0] - x), abs(q[1] - y)) < 14 and inside(q)]
            end = min(row)[1] if row else None
        if end:
            out[no] = (float(end[0]), float(end[1]))
    return out


def zones(page, pts: dict, drawings=None) -> tuple:
    """-> (ảnh nhãn int32, {số phòng: nhãn}). Nhãn 1 = vùng chung, 0/-1 = ngoài nhà hoặc trên tường."""
    drawings = drawings if drawings is not None else page.get_cdrawings()
    wall, door_lines = _outline(page, drawings), _outline(page, drawings, DOORS_ON)
    H, W = wall.shape
    shell, spots = cv2.max(wall, _outline(page, drawings, {"KT-CuaKinh"})), []
    for b in page.get_text("dict")["blocks"]:
        for ln in b.get("lines", []):
            if re.search(COMMON_RX, " ".join(s["text"] for s in ln["spans"])):
                x, y = round((ln["bbox"][0] + ln["bbox"][2]) / 2), round((ln["bbox"][1] + ln["bbox"][3]) / 2)
                if 0 <= x < W and 0 <= y < H:
                    spots.append((x, y))
    for door in DOORS:
        box = np.ones((door, door), np.uint8)
        _, comp = cv2.connectedComponents((cv2.dilate(shell, box) == 0).astype(np.uint8), connectivity=4)
        taken = {comp[round(y), round(x)] for x, y in pts.values()} - {0}
        if any(comp[y, x] and comp[y, x] != comp[2, 2] and comp[y, x] not in taken for x, y in spots):
            break
    mark, ids = np.zeros((H, W), np.int32), {no: i for i, no in enumerate(sorted(pts), 2)}
    barrier = cv2.dilate(wall, np.ones((2, 2), np.uint8))
    outside = comp[2, 2]
    for x, y in spots:
        c = comp[y, x]
        if c == outside:
            continue
        if c and c not in taken:                              # sảnh + hành lang: chỗ một ô vuông rộng `door` đi lọt, không qua được cửa căn
            mark[(cv2.dilate((comp == c).astype(np.uint8), box) > 0) & (wall == 0)] = COMMON
        else:
            cv2.circle(mark, (x, y), 2, COMMON, -1)
    barrier[(door_lines > 0) & (barrier == 0)] = 100
    barrier[mark == COMMON] = 255
    mark[comp == outside] = 999
    for no, (x, y) in pts.items():
        cv2.circle(mark, (round(x), round(y)), 3, ids[no], -1)
    img = cv2.merge([barrier] * 3)
    lab = cv2.watershed(img, mark)
    lab[lab == 999] = 0
    return lab, ids


def sprinklers(page, drawings=None, limit_x: float = 1e9, left: float = 0.0) -> list:
    dr = drawings if drawings is not None else page.get_cdrawings()
    out = []
    rings = [((g["rect"][0] + g["rect"][2]) / 2, (g["rect"][1] + g["rect"][3]) / 2) for g in dr       # viền dày của tròn rỗng
             if g.get("fill") and len(g["items"]) > 40 and HEAD_D[0] < g["rect"][2] - g["rect"][0] < HEAD_D[1] and re.search(HEAD_LAYER, layer(g))]
    for g in dr:
        b = g["rect"]
        w, h = b[2] - b[0], b[3] - b[1]
        if not (g["type"] == "s" and re.search(HEAD_LAYER, layer(g)) and len(g["items"]) == 4 and all(i[0] == "c" for i in g["items"])
                and HEAD_D[0] < w < HEAD_D[1] and abs(w - h) < .3):
            continue
        x, y = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
        if not left <= x <= limit_x or any(abs(x - q[0]) < .6 and abs(y - q[1]) < .6 for q in out):
            continue
        out.append((x, y, "len" if any(abs(x - q[0]) < 1 and abs(y - q[1]) < 1 for q in rings) else "xuong"))
    return out


def schedule(page) -> dict:
    """Số đầu phun in ở bảng thống kê của tờ + ô ký hiệu của bảng (x < số) để loại hình mẫu khỏi phép đếm."""
    lines = [(" ".join(s["text"] for s in ln["spans"]).strip(), ln["bbox"]) for b in page.get_text("dict")["blocks"] for ln in b.get("lines", [])]
    out = {}
    for key, rx in (("len", r"ĐẦU PHUN HƯỚNG LÊN"), ("xuong", r"ĐẦU PHUN HƯỚNG XUỐNG")):
        for t, b in lines:
            if re.search(rx, t):
                n = [(q[0], s) for s, q in lines if re.fullmatch(r"\d+", s) and abs((q[1] + q[3]) / 2 - (b[1] + b[3]) / 2) < 9 and q[0] > b[2]]
                if n:
                    out[key] = int(min(n)[1])
                    out["right"] = max(out.get("right", 0), min(n)[0])
    return out


def count_units(heads: list, lab, ids: dict) -> tuple:
    """-> ({số phòng: Counter}, Counter vùng chung, Counter ngoài mọi vùng)."""
    name, unit, common, lost = {v: k for k, v in ids.items()}, {k: Counter() for k in ids}, Counter(), Counter()
    for x, y, k in heads:
        win = lab[max(int(y) - 4, 0):int(y) + 5, max(int(x) - 4, 0):int(x) + 5]
        v = Counter(int(i) for i in win.ravel() if i > 0).most_common(1)
        v = v[0][0] if v else 0
        (unit[name[v]] if v in name else common if v == COMMON else lost)[k] += 1
    return unit, common, lost
