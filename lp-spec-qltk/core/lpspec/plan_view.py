# -*- coding: utf-8 -*-
"""Bản vẽ mặt TOP của một căn, SVG nền trắng, dựng từ tài liệu nút + cạnh:

  thoat   một hệ thoát nước: mã tuyến, thiết bị, hộp trục, phễu, mũi tên dốc, độ cao phải có thêm, tim bồn cầu
  chong   chồng các hệ đúng đường kính ngoài: trùng làn khung đỏ có chữ, giao cắt chấm có số, cặp sát nhau
  khong-gian  phòng, tường, cửa, bê tông, hộp trục, hướng từ điểm đấu về trục

Màu hệ là dữ liệu: bảng màu truyền vào ({"override": {mã: màu}, "systems": [{"ma": "WP,WW", "mau"}]}), rồi `mau` của hệ trong hồ sơ. Mã không giữ màu của hệ nào.
"""
from __future__ import annotations

import math
import re
from collections import defaultdict
from html import escape

from .plan_source import bbox, centre

INK, SOFT, ACCENT, BAD, PLAIN = "#0A2540", "#5C6795", "#0B4FD9", "#D00000", "#8A97A8"
SHEETS = ("thoat", "chong", "khong-gian")


def colours(prof: dict, table: dict | None) -> dict:
    """{mã hệ: màu}. Bảng màu thắng hồ sơ; `ma_mau` của hệ cho biết mã nào trong bảng (khi mã trên bản vẽ khác mã trong bảng)."""
    book = {}
    for s in (table or {}).get("systems") or []:
        for c in re.split(r"[,;/\s]+", s.get("ma") or ""):
            book.setdefault(c.upper(), s.get("mau"))
    book.update({k.upper(): v for k, v in ((table or {}).get("override") or {}).items()})
    return {h["ma"]: book.get((h.get("ma_mau") or h["ma"]).upper()) or h.get("mau") or PLAIN for h in [*prof["he"], *({"ma": z["ma"], "ma_mau": z.get("ma_mau"), "mau": z.get("mau")} for z in prof.get("vat_the") or [])]}


class Sheet:
    def __init__(self, box, title: str, sub: str = "", width: int = 1700, side: int = 0):
        self.x0, self.y0, self.x1, self.y1 = box
        self.k = width / (self.x1 - self.x0)
        self.w, self.h, self.side, self.top, self.out = width, round((self.y1 - self.y0) * self.k), side, 92, []
        self.title, self.sub, self.taken = title, sub, []

    def at(self, p) -> tuple:
        return round((p[0] - self.x0) * self.k, 1), round((self.y1 - p[1]) * self.k + self.top, 1)

    def seen(self, b) -> bool:
        return b[0] < self.x1 and b[2] > self.x0 and b[1] < self.y1 and b[3] > self.y0

    def line(self, pts, colour, width, extra=""):
        self.out.append(f'<polyline points="{" ".join("%s,%s" % self.at(p) for p in pts)}" fill="none" stroke="{colour}" stroke-width="{width}" stroke-linejoin="round" {extra}/>')

    def poly(self, pts, fill, stroke, width=1.0, opacity=0.25, extra=""):
        self.out.append(f'<polygon points="{" ".join("%s,%s" % self.at(p) for p in pts)}" fill="{fill}" fill-opacity="{opacity}" stroke="{stroke}" stroke-width="{width}" {extra}/>')

    def text(self, p, s, colour=INK, size=15, anchor="start", dx=0, dy=0, weight=700):
        x, y = self.at(p)
        base = f'<text x="{x + dx}" y="{y + dy}" font-size="{size}" font-weight="{weight}" text-anchor="{anchor}"'
        self.out.append(f'{base} fill="#FFFFFF" stroke="#FFFFFF" stroke-width="4">{escape(str(s))}</text>{base} fill="{colour}">{escape(str(s))}</text>')      # quầng trắng là chữ riêng ở dưới: trình xem nào cũng hiểu

    def tag(self, spots, s, colour):
        """Nhãn mã tuyến: thử lần lượt các điểm, lấy điểm đầu tiên không đè nhãn đã đặt."""
        w = 14 + len(s) * 10
        for p in spots:
            x, y = self.at(p)
            box = (x - w / 2, y - 14, x + w / 2, y + 14)
            if not any(box[0] < b[2] and box[2] > b[0] and box[1] < b[3] and box[3] > b[1] for b in self.taken):
                break
        self.taken.append(box)
        ink = INK if _light(colour) else "#FFFFFF"
        self.out.append(f'<rect x="{x - w / 2:.1f}" y="{y - 13:.1f}" width="{w}" height="26" rx="6" fill="{colour}" stroke="#FFFFFF" stroke-width="2"/><text x="{x}" y="{y + 6}" font-size="16" font-weight="700" fill="{ink}" text-anchor="middle">{escape(s)}</text>')

    def circle(self, p, r_mm, colour, width=3.0, fill="none", least=0.0):
        x, y = self.at(p)
        self.out.append(f'<circle cx="{x}" cy="{y}" r="{max(least, r_mm * self.k):.1f}" fill="{fill}" stroke="{colour}" stroke-width="{width}"/>')

    def arrow(self, a, b, colour, t=0.5, size=11):
        x, y = self.at((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t))
        d = math.degrees(math.atan2(-(b[1] - a[1]), b[0] - a[0]))
        self.out.append(f'<path transform="translate({x},{y}) rotate({d:.1f})" d="M{-size},{-size * .8:.0f} L{size},0 L{-size},{size * .8:.0f} Z" fill="{colour}" stroke="#FFFFFF" stroke-width="1.5"/>')

    def box(self, b, colour, dash="9 6", width=2.5):
        self.line([(b[0], b[1]), (b[2], b[1]), (b[2], b[3]), (b[0], b[3]), (b[0], b[1])], colour, width, f'stroke-dasharray="{dash}"')

    def background(self, lines):
        for p in lines:
            if len(p) > 1 and self.seen(bbox(p)):
                self.line(p, "#C9D2DD", 1)

    def legend(self, items: list):
        x = 14
        for name, colour in items:
            self.out.append(f'<rect x="{x}" y="66" width="34" height="7" fill="{colour}"/><text x="{x + 42}" y="75" font-size="14" fill="{INK}">{escape(name)}</text>')
            x += 62 + 8.2 * len(name)

    def svg(self, extra: str = "", extra_h: float = 0) -> str:
        w, h = self.w + self.side, max(self.h + self.top, extra_h) + 14
        return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h:.0f}" width="{w}" height="{h:.0f}" font-family="Segoe UI, Arial, sans-serif">'
                f'<rect width="100%" height="100%" fill="#FFFFFF"/><clipPath id="khung"><rect x="0" y="{self.top}" width="{self.w}" height="{self.h}"/></clipPath>'
                f'<text x="14" y="30" font-size="23" font-weight="700" fill="{INK}">{escape(self.title)}</text><text x="14" y="52" font-size="14" fill="{SOFT}">{escape(self.sub)}</text>'
                + "".join(o for o in self.out if 'y="66"' in o) + f'<g clip-path="url(#khung)">' + "".join(o for o in self.out if 'y="66"' not in o) + f'</g><rect x="0.5" y="{self.top}" width="{self.w - 1}" height="{self.h}" fill="none" stroke="#C9D2DD"/>{extra}</svg>')


def _letter(n: int) -> str:
    return chr(65 + n) if n < 26 else f"{chr(65 + n // 26 - 1)}{chr(65 + n % 26)}"


def _light(c: str) -> bool:
    r, g, b = (int(c[i:i + 2], 16) for i in (1, 3, 5))
    return 0.299 * r + 0.587 * g + 0.114 * b > 140


def _name(doc: dict) -> str:
    return f"Căn {doc['key']['can']}" + (f", tầng {doc['key']['tang']}" if doc["key"]["tang"] is not None else "")


def _window(doc: dict, margin: float = 500.0) -> tuple:
    """Vùng nhìn: thiết bị, trục và mọi ống đã đánh mã của căn, kể cả đoạn chỉ có trên bản vẽ của căn bên."""
    keep = [p for n in doc["nodes"] if n["type"] in ("thiet_bi", "hop_truc") and n.get("bb") and n.get("nguon") != "chu" and n.get("so_truc", 1) for p in (n["bb"][:2], n["bb"][2:])]
    keep += [n["xy"] for n in doc["nodes"] if n["type"] in ("pheu", "dau_ong", "truc_riser") or n["type"] == "ky_hieu" and n["loai"] == "thong_tac"]
    keep += [p for n in doc["nodes"] if n["type"] == "doan_tuyen" and n.get("tuyen") for p in (n["a"], n["b"])]
    if not keep:
        keep = [p for n in doc["nodes"] if n["type"] == "doan_tuyen" for p in (n["a"], n["b"])] or [(0, 0), (1000, 1000)]
    b = bbox(keep)
    return b[0] - margin, b[1] - margin, b[2] + margin, b[3] + margin


def _spots(pieces: list) -> list:
    out = []
    for n in sorted(pieces, key=lambda n: -n["dai_mm"]):
        out += [(n["a"][0] + (n["b"][0] - n["a"][0]) * t, n["a"][1] + (n["b"][1] - n["a"][1]) * t) for t in (0.5, 0.3, 0.7, 0.15, 0.85)]
    return out


def drain(doc: dict, prof: dict, colour: dict, background: list) -> str:
    """Bản chi tiết hệ thoát nước."""
    netd, runs = set(prof["mang"]["bo_mon"]), {r["tu"]: r for r in doc["chieu_dai_ve_truc"]["dau"]}
    s = Sheet(_window(doc), f"{_name(doc)}: thoát nước theo bản thiết kế", f"Mũi tên: chiều chảy, dốc {doc['chieu_dai_ve_truc']['doc'] * 100:g}% về trục đứng. Số +N: độ cao (mm) phải có thêm do dốc, tính theo chiều dài ống tới trục; đầu chưa nối tới trục thì không có số." + (" Nét đứt xám: ống của căn bên, hoặc đoạn chung do căn bên dựng." if any(n["type"] == "doan_tuyen_can_ben" for n in doc["nodes"]) else ""))
    s.background(background)
    here = [h for h in prof["he"] if h["bo_mon"] in netd]
    s.legend([(f"{h['ma']} {h.get('mo_ta', '').split('/')[-1].strip().lower()}", colour[h["ma"]]) for h in here])
    by, N = defaultdict(list), {n["id"]: n for n in doc["nodes"]}
    for n in doc["nodes"]:
        if n["type"] == "doan_tuyen" and n["bo_mon"] in netd:
            by[n["tuyen"]].append(n)
            s.line([n["a"], n["b"]], colour[n["he"]], 4.5, 'stroke-dasharray="3 6"' if n.get("do_chac") == "suy" else "")
        elif n["type"] == "doan_tuyen_can_ben" and n["he"] in {h["ma"] for h in here}:
            s.line([n["a"], n["b"]], PLAIN, 2.2, 'stroke-dasharray="8 6"')
    for n in doc["nodes"]:
        c = colour.get(n.get("he") or "", INK)
        if n["type"] == "pheu":
            q = 60
            s.poly([(n["xy"][0] - q, n["xy"][1] - q), (n["xy"][0] + q, n["xy"][1] - q), (n["xy"][0] + q, n["xy"][1] + q), (n["xy"][0] - q, n["xy"][1] + q)], "#FFFFFF", c, 3, 0.9)
            s.circle(n["xy"], 34, c, 3, c)
            if n["duoi_bay"]:
                s.line([n["xy"], n["duoi_bay"]], c, 3)
                s.circle(n["duoi_bay"], 34, c, 3)
        elif n["type"] in ("truc_riser", "dau_ong"):
            s.circle(n["xy"], n["co_ky_hieu_mm"] / 2, c, 4, "#FFFFFF" if n["type"] == "truc_riser" else c)
        elif n["type"] == "ky_hieu" and n["loai"] == "thong_hoi":
            s.circle(n["xy"], 30, colour.get(next(iter(prof["mang"]["he_thong_hoi"]), ""), INK), 3)
        elif n["type"] == "ky_hieu" and n["loai"] == "thong_tac" and n["nguon"] != "chu":
            s.circle(n["xy"], 45, colour.get(n.get("he_ong") or n["he"], INK), 4, "#FFFFFF")
            s.text(n["xy"], "CO", size=14, dx=12, dy=-10)
    for code, ps in sorted(by.items()):
        for n in ps:
            if n["huong_chay"] and n["dai_mm"] * s.k > 60:
                s.arrow(n["a"], n["b"], colour[n["he"]], 0.78)
    shown = 0
    for n in doc["nodes"]:
        if n["type"] == "thiet_bi" and n["bb"] and n.get("ma"):
            s.box(n["bb"], ACCENT)
            s.text((n["bb"][0], n["bb"][3]), f"{'–'.join([n['ma'][0], n['ma'][-1]]) if isinstance(n['ma'], list) and len(n['ma']) > 1 else n['ma'][0] if isinstance(n['ma'], list) else n['ma']} {n['ten']}", ACCENT, 14, dx=4, dy=-6)
            if n.get("tim_cach_tuong_mm"):
                e = next((N[x["to"]] for x in doc["edges"] if x["type"] == "thiet_bi_noi_dau_ong" and x["from"] == n["id"]), None)
                if e:
                    v = n["tim_cach_tuong_mm"]
                    ax = 0 if n["bb"][2] - n["bb"][0] > n["bb"][3] - n["bb"][1] else 1
                    sg = -1 if e["xy"][ax] - n["bb"][ax] < n["bb"][ax + 2] - e["xy"][ax] else 1
                    far = [e["xy"][0], e["xy"][1]]
                    far[ax] += sg * v
                    s.line([e["xy"], far], BAD, 2.5)
                    s.text(centre(bbox([e["xy"], far])), f"{v:.0f}", BAD, 15, "middle", dy=-7)
        elif n["type"] == "hop_truc" and n["so_truc"]:
            s.box(n["bb"], ACCENT, width=3)
            shown += 1
            s.text((n["bb"][0], n["bb"][1]), f"Hộp trục {shown}", ACCENT, 15, dx=4, dy=20)
    for n in doc["nodes"]:
        if n["type"] == "pheu":
            s.text(n["xy"], f"{n['ma']} ({n['kieu']})" + (f" +{runs[n['id']]['cao_them_mm']:.0f}" if (runs.get(n["id"]) or {}).get("cao_them_mm") is not None else ""), size=14, dx=16, dy=30)
        elif n["type"] == "dau_ong" and (runs.get(n["id"]) or {}).get("cao_them_mm") is not None:
            s.text(n["xy"], f"+{runs[n['id']]['cao_them_mm']:.0f}", SOFT, 14, dx=14, dy=20)
    for code, ps in sorted(by.items()):
        s.tag([p for p in _spots(ps) if s.x0 < p[0] < s.x1 and s.y0 < p[1] < s.y1] or _spots(ps)[:1], code, colour[ps[0]["he"]])
    return s.svg()


def overlay(doc: dict, prof: dict, colour: dict, background: list) -> str:
    """Bản chồng các hệ, ống vẽ đúng đường kính ngoài."""
    k = doc["khoang_ho"]
    b = _window(doc, 900.0)
    s = Sheet(b, f"{_name(doc)}: chồng các hệ trên mặt TOP, {k['khoang_tran_xet'] or 'chưa rõ tầng'}", "Ống vẽ đúng đường kính ngoài" + (f" (cỡ {k['vat_lieu_gia_dinh'].upper()} giả định)" if k["vat_lieu_gia_dinh"] else "") + ", chưa kể bảo ôn, CHƯA CÓ CAO ĐỘ. Khung đỏ có chữ: trùng làn. Chấm có số: giao cắt. Nét đứt: ống âm trong nền, không tính.", 1500, 470)
    s.background(background)
    used = sorted({t["he"] for t in k["tuyen"]} | {z["ma"] for z in k["vat_the"]}, key=lambda c: list(colour).index(c) if c in colour else 99)
    names = {z["ma"]: z["ten"] for z in k["vat_the"]}
    s.legend([(names.get(c, c), colour.get(c, PLAIN)) for c in used])
    for z in k["vat_the"]:
        s.poly(z["hinh"], colour.get(z["ma"], PLAIN), colour.get(z["ma"], PLAIN), 2, 0.2)
    for t in sorted(k["tuyen"], key=lambda t: -(t["od_mm"] or 0)):
        for x in t["tim"]:
            c = colour.get(t["he"], PLAIN)
            if t["am_nen"]:
                s.line([x["a"], x["b"]], c, 1.6, 'stroke-dasharray="7 5"')
            else:
                s.line([x["a"], x["b"]], c, max(1.6, (t["od_mm"] or 0) * s.k), 'stroke-opacity="0.72" stroke-linecap="round"')
    netd = set(prof["mang"]["bo_mon"])
    for t in k["tuyen"]:
        if t["bo_mon"] in netd:
            s.tag([p for p in _spots([{"a": x["a"], "b": x["b"], "dai_mm": math.dist(x["a"], x["b"])} for x in t["tim"]]) if s.x0 < p[0] < s.x1 and s.y0 < p[1] < s.y1][:12] or [t["tim"][0]["a"]], t["ten"], colour.get(t["he"], PLAIN))
    for h in k["giao_cat"]:
        x, y = s.at(h["p"])
        s.out.append(f'<circle cx="{x}" cy="{y}" r="8" fill="#FFFFFF" stroke="{INK}" stroke-width="1.3"/><text x="{x}" y="{y + 3.5}" font-size="9.5" font-weight="700" fill="{INK}" text-anchor="middle">{h["so"]}</text>')
    for n, t in enumerate(k["trung_lan"]):
        for q in t["quang"]:
            (x0, y0), (x1, y1) = s.at(q["a"]), s.at(q["b"])
            s.out.append(f'<rect x="{min(x0, x1) - 17:.1f}" y="{min(y0, y1) - 17:.1f}" width="{abs(x1 - x0) + 34:.1f}" height="{abs(y1 - y0) + 34:.1f}" rx="6" fill="{BAD}" fill-opacity="0.10" stroke="{BAD}" stroke-width="3"/>')
        x, y = s.at(t["quang"][0]["b"])
        s.out.append(f'<circle cx="{x + 19}" cy="{y - 19}" r="12" fill="{BAD}"/><text x="{x + 19}" y="{y - 14}" font-size="14" font-weight="700" fill="#FFFFFF" text-anchor="middle">{_letter(n)}</text>')
    y, rows, x = s.top + 18, [], s.w + 16

    def put(text, size=13, weight=400, colour_=INK, gap=18):
        nonlocal y
        rows.append(f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{weight}" fill="{colour_}">{escape(text)}</text>')
        y += gap
    put(f"Trùng làn, phải tách: {len(k['trung_lan'])} cặp", 16, 700, BAD, 22)
    for n, t in enumerate(k["trung_lan"]):
        put(f"{_letter(n)}. {t['a']} và {t['b']}: tim {t['tim_tim']:.0f}, dài {t['dai_mm']:.0f}", 13, 700, BAD, 15)
        if t["nhuong"]:
            put(f"    {t['nhuong']} nhường làn", 12, 400, INK, 17)
    y += 12
    put(f"Giao cắt, chờ cao độ: {len(k['giao_cat'])}", 16, 700, gap=17)
    put("(số sau dấu / là chênh tim tối thiểu, mm)", 12, 400, SOFT, 18)
    for h in k["giao_cat"]:
        put(f"{h['so']}. {h['a']} × {h['b']} / {h['chenh_tim_toi_thieu_mm'] if h['chenh_tim_toi_thieu_mm'] is not None else 'chưa đủ kích thước'}", 12, gap=15.5)
    y += 12
    put("Song song khác làn, sát nhau", 16, 700, gap=22)
    for t in k["sat"]:
        tight = t["mep_mep"] is not None and t["mep_mep"] < 50
        put(f"{t['a']} và {t['b']}: " + (f"tim {t['tim_tim']:.0f}, " if t["tim_tim"] is not None else "") + (f"mép {t['mep_mep']:.0f}" if t["mep_mep"] is not None else "chưa có đường kính ngoài"), 12, 700 if tight else 400, gap=15.5)
    y += 12
    put("Giả định", 16, 700, gap=20)
    for a in k["gia_dinh"]:
        for part in re.findall(r".{1,68}(?:\s|$)", a):
            put(part.strip(), 12, 400, SOFT, 15)
    return s.svg("".join(rows), y)


def space(doc: dict, prof: dict, colour: dict, background: list) -> str:
    """Bản đồ không gian."""
    pts = [p for n in doc["nodes"] if n["type"] in ("phong", "tuong", "cot_be_tong") for p in n["hinh"]]
    b = bbox(pts) if pts else _window(doc)
    s = Sheet((b[0] - 300, b[1] - 300, b[2] + 300, b[3] + 300), f"{_name(doc)}: bản đồ không gian mặt TOP", "Xám đậm: tường có hatch. Xám nhạt: vách suy từ cặp nét. Tím: bê tông. Khung xanh: hộp trục. Mũi tên: từ điểm đấu tới trục đứng cùng hệ gần nhất (đường thẳng, chưa phải tuyến). Cao độ trần, sàn, dầm: chờ Revit.")
    s.background(background)
    tint, N = ["#5B9BF5", "#96E072", "#9D9BF5", "#7FD1D8", "#B7C9E8", "#C7E8B0"], {n["id"]: n for n in doc["nodes"]}
    for i, n in enumerate(n for n in doc["nodes"] if n["type"] == "phong"):
        s.poly(n["hinh"], tint[i % len(tint)], tint[i % len(tint)], 1.5, 0.28)
    for n in doc["nodes"]:
        if n["type"] == "tuong":
            s.poly(n["hinh"], "#4A5568" if n["nguon"] == "hatch" else "#AAB4C2", "#4A5568", 0.8, 0.75 if n["nguon"] == "hatch" else 0.5)
        elif n["type"] == "cot_be_tong":
            s.poly(n["hinh"], "#7A3FC2", "#7A3FC2", 1.5, 0.45)
    for n in doc["nodes"]:
        if n["type"] == "hop_truc":
            s.box(n["bb"], ACCENT, "none" if n["so_truc"] else "5 5", 3)
            s.text((n["bb"][0], n["bb"][1]), f"hộp trục, {n['so_truc']} ống" if n["so_truc"] else "hộp kỹ thuật", ACCENT, 13, dx=2, dy=16)
        elif n["type"] == "cua":
            s.box(n["bb"], "#3E8914", "4 4", 1.5)
        elif n["type"] == "thiet_bi" and n["bb"] and n.get("ma"):
            s.box(n["bb"], INK, "6 4", 1.8)
            s.text(centre(n["bb"]), n["ten"], INK, 13, "middle")
        elif n["type"] == "truc_riser":
            s.circle(n["xy"], n["co_ky_hieu_mm"] / 2, colour.get(n["he"], INK), 3, "#FFFFFF", 5)
    for e in doc["edges"]:
        if e["type"] == "huong_ve_truc":
            a, c = N[e["from"]], N[e["to"]]
            s.line([a["xy"], c["xy"]], colour.get(a["he"], INK), 1.8, 'stroke-dasharray="6 5"')
            s.arrow(a["xy"], c["xy"], colour.get(a["he"], INK), 0.45, 8)
            s.circle(a["xy"], 25, colour.get(a["he"], INK), 2, colour.get(a["he"], INK), 4)
        elif e["type"] == "xuyen_tuong":
            p = s.at(N[e["to"]]["xy"])
            s.out.append(f'<path d="M{p[0] - 4},{p[1] - 4} l8,8 m0,-8 l-8,8" stroke="{BAD}" stroke-width="1.6"/>')
    for n in doc["nodes"]:
        if n["type"] == "phong":
            s.text(centre(n["bb"]), f"{n['ten']} {n['dien_tich_m2']:.1f} m²", ACCENT, 17, "middle", dy=26)
    return s.svg()


def sheet(kind: str, doc: dict, prof: dict, colour: dict, background: list) -> str:
    return {"thoat": drain, "chong": overlay, "khong-gian": space}[kind](doc, prof, colour, background)
