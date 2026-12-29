# -*- coding: utf-8 -*-
"""So sánh cùng một khu vực giữa các tầng, theo từng hệ. Ra một tệp Excel và một tệp PDF ảnh chồng.

Mức trùng khớp đo trên NÉT VẼ trong phần chung của hai vùng (dung sai khoảng 60 mm); chữ và nhãn không tính vào phần trăm mà được
đếm riêng. Nhóm "giống nhau" gồm các tầng trùng từng đôi một từ `group` (mặc định 95%).
Lời nhận xét và câu hỏi thiết kế lấy từ tệp ghi chú (nếu có); lõi chỉ tự viết phần đếm được, không tự kết luận kỹ thuật.
"""
from __future__ import annotations

import collections
import io
import json
import re
from pathlib import Path

import cv2
import numpy as np
from shapely.geometry import LineString

from . import build, geom, host, zones
from .project import Project, ProfileError

PX = 20.0                                        # mm mỗi điểm ảnh


def _inner(d, name: str, off: set, depth: int = 0) -> list:
    o = []
    if name not in d.blocks or depth > 3:
        return o
    for q in d.blocks.get(name):
        if q.dxf.get("invisible", 0) or q.dxf.layer in off:
            continue
        t = q.dxftype()
        if t in ("TEXT", "MTEXT"):
            o.append(geom.text_of(q).strip())
        elif t == "INSERT":
            o += ["{" + q.dxf.name + "}"] + (_inner(d, q.dxf.name, off, depth + 1) if q.dxf.name.startswith("*") else [])
    return [x for x in o if x]


def _extract(a: tuple) -> list:
    """Mọi thứ so được của MỘT nguồn: [(mã mục, hệ, [món], {lớp: [đường]})]."""
    prof, root, work, set_name, ids, key, drop, both = a
    J = Project(prof, root, work)
    c = J.catalogs([key])[key]
    d, off, rx, R = geom.read(J.stem(key).with_suffix(".dxf")), set(c["off"]), re.compile(drop or r"(?!)", re.I), []
    I = J.items(set_name)
    for i in ids:
        m = build.ledger(J, set_name, i)
        Z = zones.resolve(J, I[i]["zone"], I[i]["plan"])
        for s, v in m["picks"].items():
            for q in v:
                if q["key"] != key:
                    continue
                ox, oy = q["o"]
                T, G = [], collections.defaultdict(list)
                for h in q["H"] + q["trim"]:
                    e = d.entitydb[h]
                    t, la = e.dxftype(), e.dxf.layer
                    if (la in off and t != "INSERT") or rx.search(la) or h in both:   # khối ở lớp tắt mà bộ chọn đã giữ thì vẫn nhìn thấy
                        continue
                    if t in ("TEXT", "MTEXT"):
                        x, p = geom.text_of(e).strip(), e.dxf.insert
                        if x:
                            T.append(("chữ", "", x, la, round(p.x - ox), round(p.y - oy)))
                        continue
                    if t == "INSERT":
                        val = "/".join(q2.dxf.text.strip() for q2 in e.attribs if q2.dxf.text.strip() and not q2.dxf.get("invisible", 0))
                        n, p = e.dxf.name, e.dxf.insert
                        inn = _inner(d, n, off) if n.startswith("*") else []
                        T.append(("khối", n if not n.startswith("*") else "[" + " ".join(inn) + "]", val, la, round(p.x - ox), round(p.y - oy)))
                    if t in ("LEADER", "DIMENSION"):
                        continue
                    for g, gl in geom.visible(d, [e]):
                        if gl in off:
                            continue
                        w = geom.points(g, 5)
                        if w is None:
                            continue
                        y = LineString(w - np.array([ox, oy])).intersection(Z)
                        for k in getattr(y, "geoms", [y]):
                            if k.geom_type == "LineString" and k.length > 1:
                                G[la].append(np.array(k.coords))
                R.append((i, s, T, dict(G)))
    return R


class Compare:
    def __init__(self, J: Project, set_name: str, ids: list | None = None, ref: str | None = None):
        self.J, self.set, self.S = J, set_name, J.set(set_name)
        self.cfg = self.S.get("compare", {})
        I = J.items(set_name, ids)
        self.ids = list(I)
        if len(self.ids) < 2:
            raise ProfileError("Cần ít nhất hai mục để so")
        self.ref = ref or (self.cfg.get("ref") if self.cfg.get("ref") in self.ids else self.ids[0])
        if self.ref not in self.ids:
            raise ProfileError(f"Mục làm nền '{self.ref}' không nằm trong nhóm so sánh")
        self.lab = {i: (i if len({x.split("/")[-1] for x in self.ids}) > 1 or "/" not in i else i.split("/")[0]) for i in self.ids}
        self.sys = [tuple(x) for x in self.S["systems"]]
        self.Z = {i: zones.resolve(J, it["zone"], it["plan"]) for i, it in I.items()}
        by = collections.defaultdict(list)
        for i in self.ids:
            for k in {q["key"] for v in build.ledger(J, set_name, i)["picks"].values() for q in v}:
                by[k].append(i)
        a = [(str(J.path), str(J.root), str(J.work.parent), set_name, v, k, self.cfg.get("ignore_layers", ""), J.rules["both_classes"]["handles"]) for k, v in by.items()]
        self.D = {(i, s): ([], {}) for i in self.ids for s, _ in self.sys}
        for part in host.pmap(_extract, a, 6, 2.5):
            for i, s, T, G in part:
                q = self.D[i, s]
                q[0].extend(T)
                for la, g in G.items():
                    q[1].setdefault(la, []).extend(g)
        b = [z.bounds for z in self.Z.values()]
        self.box = [min(x[0] for x in b) - 300, min(x[1] for x in b) - 300, max(x[2] for x in b) + 300, max(x[3] for x in b) + 300]
        self._match()

    # ------------------------------------------------------------ trùng khớp
    def _px(self, v):
        return np.int32(np.round(np.stack([(v[:, 0] - self.box[0]) / PX * 8, (self.box[3] - v[:, 1]) / PX * 8], 1)))

    def _match(self):
        W, H = int((self.box[2] - self.box[0]) / PX), int((self.box[3] - self.box[1]) / PX)
        ker = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7))
        self.mask, self.ras, self.M = {}, {}, {}
        for i, z in self.Z.items():
            m = np.zeros((H, W), np.uint8)
            cv2.fillPoly(m, [self._px(r) for r in geom.rings(z)], 1, cv2.LINE_8, 3)
            self.mask[i] = m
            for s, _ in self.sys:
                r = np.zeros((H, W), np.uint8)
                for g in self.D[i, s][1].values():
                    for v in g:
                        cv2.polylines(r, [self._px(v)], False, 1, 1, cv2.LINE_8, 3)
                self.ras[i, s] = r
        self.dil = {k: cv2.dilate(v, ker) for k, v in self.ras.items()}
        for s, _ in self.sys:
            for a in self.ids:
                for b in self.ids:
                    z = self.mask[a] & self.mask[b]
                    A, B = self.ras[a, s] & z, self.ras[b, s] & z
                    n = int(A.sum()) + int(B.sum())
                    self.M[s, a, b] = 1.0 if not n else float((A & self.dil[b, s]).sum() + (B & self.dil[a, s]).sum()) / n

    def groups(self, s: str) -> list:
        th, G = self.cfg.get("group", .95), [[i] for i in self.ids]
        while len(G) > 1:
            b = max(((min(self.M[s, a, c] for a in g for c in h), -i, -j) for i, g in enumerate(G) for j, h in enumerate(G) if i < j))
            if b[0] < th:
                break
            G[-b[1]] += G[-b[2]]
            del G[-b[2]]
        return sorted([sorted(g, key=self.ids.index) for g in G], key=lambda g: self.ids.index(g[0]))

    def counts(self) -> list:
        """[(hệ, tên thiết bị, đơn vị, [số lượng từng mục])] theo danh sách khai trong hồ sơ; không khai thì đếm mọi khối có tên."""
        Q = self.cfg.get("counts")
        if Q:
            rx = [(q["sys"], q["name"], q.get("unit", "cái"), re.compile(q.get("block", "")), re.compile(q.get("value", ""))) for q in Q]
            return [(s, n, u, [sum(1 for k, b, v, *_ in self.D[i, s][0] if k == "khối" and rb.search(b) and rv.search(v)) for i in self.ids]) for s, n, u, rb, rv in rx]
        R = []
        for s, _ in self.sys:
            T = collections.defaultdict(collections.Counter)
            for i in self.ids:
                for k, b, v, *_ in self.D[i, s][0]:
                    if k == "khối" and b and not b.startswith("["):
                        T[b][i] += 1
            R += [(s, b, "cái", [c[i] for i in self.ids]) for b, c in sorted(T.items())]
        return R

    def labels(self, s: str) -> dict:
        """{chữ hoặc nhãn: {mục: số lần}} chỉ những cái khác nhau giữa các mục."""
        T = collections.defaultdict(collections.Counter)
        for i in self.ids:
            for k, b, v, la, *_ in self.D[i, s][0]:
                if v:
                    T[v][i] += 1
        return {k: c for k, c in T.items() if len({c[i] for i in self.ids}) > 1}

    def notes(self) -> dict:
        f = self.cfg.get("notes")
        p = self.J.path.parent / f if f else None
        return json.loads(p.read_text(encoding="utf-8-sig")) if p and p.is_file() else {}

    def cell(self, s: str, i: str):
        """Ảnh chồng của một mục lên mục nền: xám giống, đỏ chỉ có ở mục này, xanh chỉ có ở mục nền."""
        a, b = self.ras[i, s] > 0, self.ras[self.ref, s] > 0
        im = np.full((*a.shape, 3), 255, np.uint8)
        im[self.mask[i] > 0] = (246, 246, 246)
        cv2.polylines(im, [self._px(r) for r in geom.rings(self.Z[i])], True, (200, 200, 200), 1, cv2.LINE_AA, 3)
        th = np.ones((3, 3), np.uint8)
        fat = lambda m: cv2.dilate(m.astype(np.uint8), th) > 0
        im[a & (self.dil[self.ref, s] > 0)] = (150, 150, 150)
        im[fat(b & ~(self.dil[i, s] > 0) & (self.mask[i] > 0))] = (235, 120, 30)
        im[fat(a & ~(self.dil[self.ref, s] > 0))] = (40, 40, 230)
        return im


def _gt(C: Compare, g: list) -> str:
    one = [C.lab[x[0]] for x in g if len(x) == 1]
    return "\n".join(["• " + ", ".join(C.lab[i] for i in x) for x in g if len(x) > 1] + (["Riêng biệt: " + ", ".join(one)] if one else []))


def _auto(C: Compare, rows: list) -> tuple:
    """Lời tự động, chỉ nêu số đếm được: {hệ: (giống, khác)}, {mục: {hệ: ghi chú so với nền}}."""
    SUM, FL, r0 = {}, {i: {} for i in C.ids}, C.ids.index(C.ref)
    for s, _ in C.sys:
        same = [f"{n}: {v[0]}" for t, n, _, v in rows if t == s and len(set(v)) == 1 and v[0]]
        diff = [f"{n}: từ {min(v)} đến {max(v)}" for t, n, _, v in rows if t == s and len(set(v)) > 1]
        SUM[s] = ["; ".join(same[:12]) or "Không có thiết bị nào cùng số lượng ở mọi mục", "; ".join(diff[:12]) or "Số lượng thiết bị như nhau, khác ở vị trí hoặc tuyến (xem ảnh chồng)"]
        for k, i in enumerate(C.ids):
            q = [f"{n} {v[k]} (nền {v[r0]})" for t, n, _, v in rows if t == s and v[k] != v[r0]]
            FL[i][s] = "nền so sánh" if i == C.ref else "; ".join(q[:4]) + (f"; và {len(q) - 4} loại khác" if len(q) > 4 else "")
    return SUM, FL


def report(C: Compare, out_dir: Path, title: str, stem: str) -> dict:
    """Ghi <stem>.xlsx và <stem>.pdf vào out_dir."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter as CL
    out_dir.mkdir(parents=True, exist_ok=True)
    rows, nm, L, N = C.counts(), dict(C.sys), C.ids, C.notes()
    SUM, FL = _auto(C, rows)
    for s, v in N.get("summary", {}).items():
        SUM[s] = v
    for i, v in N.get("levels", {}).items():
        FL.setdefault(i, {}).update(v)
    ASK, k0 = N.get("questions", []), L.index(C.ref)
    F = lambda **k: Font(name="Arial", size=k.pop("size", 10), **k)
    th = Side(style="thin", color="BFBFBF")
    B, W, M = Border(th, th, th, th), Alignment(wrap_text=True, vertical="top"), Alignment(horizontal="center", vertical="center", wrap_text=True)
    fill = lambda c: PatternFill("solid", fgColor=c)
    col = lambda v: "C6E0B4" if v >= .95 else "E2EFDA" if v >= .9 else "FFF2CC" if v >= .75 else "F8CBAD"
    wb = Workbook()
    wb.remove(wb.active)

    def sheet(t, head, note, cols, wd):
        w = wb.create_sheet(t)
        w["A1"], w["A2"] = head, note
        w["A1"].font, w["A2"].font, w["A2"].alignment = F(size=14, bold=True), F(italic=True, color="595959"), W
        w.merge_cells(start_row=2, end_row=2, start_column=1, end_column=len(wd))
        w.row_dimensions[2].height = 15 * max(1, -(-len(note) // int(sum(wd) * 1.05))) + 3
        for i, x in enumerate(wd):
            w.column_dimensions[CL(i + 1)].width = x
        for i, x in enumerate(cols or []):
            c = w.cell(4, i + 1, x)
            c.font, c.fill, c.alignment, c.border = F(bold=True, color="FFFFFF"), fill("1F3864"), M, B
        if cols:
            w.row_dimensions[4].height = 32
        w.page_setup.orientation, w.page_setup.paperSize, w.page_setup.fitToWidth, w.page_setup.fitToHeight = "landscape", 8, 1, 0
        w.sheet_properties.pageSetUpPr.fitToPage, w.sheet_view.showGridLines = True, False
        return w

    def put(w, r, c, v, al=W, bg=None, **k):
        x = w.cell(r, c, v)
        x.font, x.alignment, x.border = F(**k), al, B
        if bg:
            x.fill = fill(bg)

    def high(w, r, cells, wd):
        w.row_dimensions[r].height = min(400, max(sum(max(1, -(-len(p) // max(1, int(wd[i] * 1.02)))) for p in str(v).split("\n")) for i, v in cells) * 13.5 + 5)

    wd = [20, 42, 46, 82]
    w = sheet("Tóm tắt", title, C.cfg.get("scope", "") + f" Các tầng trong cùng một nhóm trùng nhau từ {100 * C.cfg.get('group', .95):.0f}% nét vẽ trở lên. {C.J.P.get('issue', '')}", ["Hệ", "Nhóm giống nhau", "Phần giống nhau ở mọi tầng", "Khác nhau"], wd)
    for r, (s, n) in enumerate(C.sys, 5):
        t = _gt(C, C.groups(s))
        put(w, r, 1, n, bold=True)
        put(w, r, 2, t)
        put(w, r, 3, SUM[s][0])
        put(w, r, 4, SUM[s][1])
        high(w, r, [(1, t), (2, SUM[s][0]), (3, SUM[s][1])], wd)
    w.freeze_panes = "B5"
    wd = [10] + [27] * len(C.sys)
    w = sheet("Khác biệt theo tầng", f"TỪNG TẦNG SO VỚI NỀN {C.lab[C.ref]}", f"Phần trăm là tỉ lệ nét vẽ trùng với nền {C.lab[C.ref]} trong phần chung của hai vùng.", ["Tầng"] + [n for _, n in C.sys], wd)
    for r, i in enumerate(L, 5):
        put(w, r, 1, C.lab[i], M, bold=True)
        cs = []
        for j, (s, _) in enumerate(C.sys):
            t = (f"{100 * C.M[s, i, C.ref]:.0f}%\n" if i != C.ref else "") + FL[i].get(s, "")
            put(w, r, 2 + j, t, bg="D9D9D9" if i == C.ref else col(C.M[s, i, C.ref]))
            cs.append((1 + j, t))
        high(w, r, cs, wd)
    w.freeze_panes = "B5"
    w = sheet("Số lượng", "SỐ LƯỢNG THIẾT BỊ TRONG KHU VỰC", f"Đếm theo ký hiệu nằm trong phạm vi của từng bản vẽ. Ô vàng: khác nền {C.lab[C.ref]}.", ["Hệ", "Thiết bị", "ĐVT"] + [C.lab[i] for i in L], [24, 46, 8] + [8] * len(L))
    for r, (s, n, u, v) in enumerate(rows, 5):
        put(w, r, 1, nm[s])
        put(w, r, 2, n)
        put(w, r, 3, u, M)
        for k, x in enumerate(v):
            put(w, r, 4 + k, x, M, bg="FFF2CC" if x != v[k0] else None)
    w.freeze_panes = "D5"
    w = sheet("Nhãn khác nhau", "CHỮ VÀ NHÃN KHÔNG CÙNG SỐ LẦN Ở MỌI TẦNG", "Danh sách thô để soát: cỡ ống, mã thiết bị, ghi chú. Số trong ô là số lần xuất hiện.", ["Hệ", "Nội dung"] + [C.lab[i] for i in L], [24, 60] + [8] * len(L))
    r = 5
    for s, n in C.sys:
        for x, c in sorted(C.labels(s).items()):
            put(w, r, 1, n)
            w.cell(r, 2).data_type = "s"
            x = re.sub(r"%%[cC]", "Ø", x)
            put(w, r, 2, "'" + x if x[:1] in "=+-@" else x)
            for k, i in enumerate(L):
                put(w, r, 3 + k, c[i], M, bg="FFF2CC" if c[i] != c[C.ref] else None)
            r += 1
    w.freeze_panes = "C5"
    w = sheet("Ma trận trùng khớp", "MỨC TRÙNG KHỚP GIỮA TỪNG CẶP TẦNG (%)", "100 là trùng hoàn toàn. Dung sai vị trí khoảng 60 mm. Nhãn và chữ rời không tính.", None, [12] + [8] * len(L))
    r = 4
    for s, n in C.sys:
        c = w.cell(r, 1, n)
        c.font = F(bold=True, size=11)
        r += 1
        for k, x in enumerate([""] + [C.lab[i] for i in L]):
            put(w, r, 1 + k, x, M, bg="D9E2F3", bold=True)
        for a in L:
            r += 1
            put(w, r, 1, C.lab[a], M, bg="D9E2F3", bold=True)
            for k, b in enumerate(L):
                put(w, r, 2 + k, round(100 * C.M[s, a, b]), M, bg=col(C.M[s, a, b]))
        r += 2
    if ASK:
        wd = [5, 14, 22, 78, 34, 48]
        w = sheet("Cần hỏi thiết kế", "ĐIỂM CẦN HỎI HOẶC CẦN SỬA TRONG BẢN VẼ GỐC", "Bản cắt giữ nguyên nội dung gốc, không tự sửa.", ["STT", "Tầng", "Hệ", "Nội dung thấy trên bản vẽ", "Bản vẽ", "Câu hỏi hoặc đề nghị"], wd)
        for i, q in enumerate(ASK):
            put(w, 5 + i, 1, i + 1, M)
            for k, x in enumerate(q):
                put(w, 5 + i, 2 + k, x)
            high(w, 5 + i, [(1 + k, x) for k, x in enumerate(q)], wd)
        w.freeze_panes = "A5"
    xl, pd = out_dir / f"{stem}.xlsx", out_dir / f"{stem}.pdf"
    wb.save(xl)
    _pdf(C, pd, title, SUM)
    return dict(xlsx=str(xl), pdf=str(pd), counts=rows, groups={s: C.groups(s) for s, _ in C.sys})


def _pdf(C: Compare, path: Path, title: str, SUM: dict):
    import fitz
    from PIL import Image
    P, (W0, H0) = fitz.open(), (1190.55, 841.89)
    TX = 250                                     # bề rộng cột chữ bên phải
    for s, n in C.sys:
        pg = P.new_page(width=W0, height=H0)
        for f, p in (("ar", r"C:\Windows\Fonts\arial.ttf"), ("ab", r"C:\Windows\Fonts\arialbd.ttf")):
            pg.insert_font(f, p)
        T = lambda x, y, t, z=9, f="ar", c=(0, 0, 0): pg.insert_text((x, y), t, fontname=f, fontsize=z, color=c)
        T(28, 36, f"{title}: {n}", 15 if len(title) + len(n) < 75 else 12, "ab")
        T(28, 52, f"Nền so sánh: {C.lab[C.ref]}. Phần trăm là mức trùng nét vẽ trong phần chung.", 9.5, c=(.35, .35, .35))
        for x, c, t in ((560, (.59, .59, .59), "giống nền"), (665, (.9, .16, .16), "chỉ có ở tầng này"), (772, (.12, .47, .92), "chỉ có ở nền")):
            pg.draw_line((x, 49), (x + 16, 49), color=c, width=2.4)
            T(x + 20, 52, t, 8.5)
        im = [Image.fromarray(cv2.cvtColor(C.cell(s, i), cv2.COLOR_BGR2RGB)) for i in C.ids]
        ar, k = im[0].width / im[0].height, len(im)
        best = max(((min((W0 - 56 - TX) / c - 3, ((H0 - 100) / r - 22) * ar), c, r) for r in range(1, 6) for c in [-(-k // r)]))
        cw, nc = best[0], best[1]
        ch = cw / ar
        for j, (i, g) in enumerate(zip(C.ids, im)):
            x, y = 28 + (j % nc) * (cw + 3), 78 + (j // nc) * (ch + 22)
            b = io.BytesIO()
            g.convert("P", palette=Image.ADAPTIVE, colors=32).save(b, "PNG", optimize=True)
            T(x + 2, y - 4, f"{C.lab[i]}   " + ("nền so sánh" if i == C.ref else f"{100 * C.M[s, i, C.ref]:.0f}%"), 9.5, "ab")
            pg.insert_image(fitz.Rect(x, y, x + cw, y + ch), stream=b.getvalue())
            pg.draw_rect(fitz.Rect(x, y, x + cw, y + ch), color=(.8, .8, .8), width=.5)
        x, y = W0 - TX - 14, 78
        pg.draw_line((x - 8, 74), (x - 8, H0 - 30), color=(.8, .8, .8), width=.5)
        for h, b in (("Nhóm giống nhau", _gt(C, C.groups(s))), ("Giống nhau ở mọi tầng", SUM[s][0]), ("Khác nhau", SUM[s][1])):
            T(x, y + 4, h, 10.5, "ab")
            for z in (9.3, 8, 7, 6):
                left = pg.insert_textbox(fitz.Rect(x, y + 10, W0 - 24, H0 - 24), b, fontname="ar", fontsize=z, lineheight=1.35)
                if left >= 0:
                    y = H0 - 24 - left + 18
                    break
    P.save(path, deflate=True, garbage=4)
