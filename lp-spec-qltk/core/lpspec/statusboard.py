"""Các trang TÌNH TRẠNG BẢN VẼ trong bang-layout-loai-can.pdf (dữ liệu: tinh_trang.json của drawstatus.py).

    1. Kết luận từng hệ: cũ 13/11/2025 · cũ 30/7/2026 · mới 30/11/2026 · còn thiếu gì
    2. 36 loại căn × từng hệ: Có / Một phần / Thiếu ở cả ba mốc, kèm số đầu phun và thiết bị điện trong căn cũ → mới
    3. Từng tầng: số lượng cũ → mới, số vùng đổi trên mặt bằng, tờ bỏ / tờ mới, ghi chú TO BE UPDATED
    4. Layout chỗ sai khác theo loại căn (hình điển hình ba mốc + cấp + thoát)
    5. Layout chỗ sai khác trên mặt bằng từng tầng (chỉ tờ có vùng đổi)
"""
from __future__ import annotations

import io
import json
import re
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor

from . import parallel
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np
import pymupdf
from PIL import Image

from . import drawstatus as ds
from . import fastpdf
from . import layoutboard as lb
from . import unitzones as uz

HVAC = [("fcu", "FCU"), ("ong_cap_hoi", "Ống cấp / hồi"), ("gio_tuoi", "Gió tươi"), ("gio_thai", "Gió thải WC"), ("nuoc_lanh", "Nước lạnh"), ("nuoc_ngung", "Nước ngưng"), ("nap_tham", "Nắp thăm A/P")]
WORD = {ds.FULL: "Có", ds.PART: "1 phần", ds.NONE: "Không vẽ", ds.NOFIG: "k.hình"}
FILL = {ds.FULL: (.588, .878, .447), ds.PART: (.80, .795, .98), ds.NONE: lb.BAD, ds.NOFIG: (.90, .92, .95)}
TEXT = {ds.FULL: (.075, .275, .067), ds.PART: lb.INK, ds.NONE: (1, 1, 1), ds.NOFIG: lb.DIM}
GONE_RX = r"M-O-(DUCT|ARROWS)|M-E-(DUCT|ARROWS)|CHILLED|CONDENSATE|Ong-mem"
W, M = lb.W, lb.M


@lru_cache(maxsize=None)
def _src(path, page=0):                                      # mỗi tờ gốc chỉ mở một lần trong một tiến trình
    return lb._open_page(Path(path), page)


@lru_cache(maxsize=None)
def _strokes(path, page, rx):
    return [g for g in _src(path, page)[page].get_cdrawings() if re.search(rx, uz.layer(g))]


def _title(pg, text, sub=""):
    pg.draw_rect(pymupdf.Rect(0, 0, W, 56), color=None, fill=lb.PAPER)
    lb._put(pg, M, 27, text, 19, True)
    lb._put(pg, M, 46, lb._fit(sub, 10.5, W - 2 * M), 10.5, False, lb.DIM)


def _wrap(s, size, width, bold=False):
    if "\n" in str(s):
        return [x for part in str(s).split("\n") for x in _wrap(part, size, width, bold)]
    out, cur = [], ""
    for w in str(s).split():
        t = f"{cur} {w}".strip()
        if cur and lb._tw(t, size, bold) > width:
            out.append(cur)
            cur = w
        else:
            cur = t
    return out + [cur]


def _grid(pg, x, y, heads, rows, size=9.5, pad=4):
    """Bảng có chữ tự xuống dòng. heads = [(tên, rộng)]; ô = chữ | (chữ, đậm, màu chữ[, màu nền]). Trả y cuối bảng."""
    total = sum(w for _, w in heads)
    lines = [_wrap(t, size, w - 2 * pad, True) for t, w in heads]
    h = max(map(len, lines)) * (size + 2.5) + 7
    pg.draw_rect(pymupdf.Rect(x, y, x + total, y + h), color=None, fill=lb.ACC)
    cx = x
    for ls, (_, w) in zip(lines, heads):
        for i, t in enumerate(ls):
            lb._put(pg, cx + pad, y + size + 3 + i * (size + 2.5), t, size, True, (1, 1, 1))
        cx += w
    y += h
    for row in rows:
        cells = [c if isinstance(c, tuple) else (c, False, lb.INK) for c in row]
        ls = [_wrap(c[0], size, w - 2 * pad, c[1]) for c, (_, w) in zip(cells, heads)]
        h = max(map(len, ls)) * (size + 2.5) + 6
        cx = x
        for c, t, (_, w) in zip(cells, ls, heads):
            if len(c) > 3 and c[3]:
                pg.draw_rect(pymupdf.Rect(cx + 1, y + 1, cx + w - 1, y + h - 1), color=None, fill=c[3])
            for i, s in enumerate(t):
                lb._put(pg, cx + pad, y + size + 2 + i * (size + 2.5), s, size, c[1], c[2])
            cx += w
        pg.draw_line((x, y + h), (x + total, y + h), color=lb.LINE, width=.5)
        y += h
    return y


def _mark(st, text=None):
    return (text or WORD[st], st == ds.NONE, TEXT[st], FILL[st])


# ------------------------------------------------------------------ gom theo loại căn

def spec_diff(a, b) -> str:
    """So cỡ FCU, ống, miệng gió ghi trong hình hai bộ. Theo tập cỡ, vì một cỡ có khi được ghi hai lần trên cùng hình."""
    if not (a and b and a.get("spec") and b.get("spec")):
        return "chưa có hình để so"
    out = []
    for k, n in (("fcu", "FCU"), ("ong", "ống"), ("mieng", "miệng")):
        x, y = set(a["spec"][k]), set(b["spec"][k])
        if x != y:
            out.append(f"{n}: {', '.join(sorted(x - y)) or '—'} → {', '.join(sorted(y - x)) or '—'}")
    return " · ".join(out) or "không đổi"


def tray_diff(a, b) -> str:
    """Nhãn máng cáp, busduct trên tờ cấp nguồn: 'W500xH100 → W700xH100'. Ghép theo phần chữ còn lại của nhãn."""
    if not a or not b:
        return ""
    cut, add = Counter(a["tray"]) - Counter(b["tray"]), Counter(b["tray"]) - Counter(a["tray"])
    rx, use = r"W\d+\s*x\s*H\d+", lambda t: re.sub(r"W\d+\s*x\s*H\d+|CABLE|FOR POWER|mm|[, ]+", " ", t).strip().replace("GO TO LEVEL", "lên tầng").replace("AFFL:", "cao độ")
    out = []
    for t in sorted(cut):
        m = next((u for u in sorted(add) if re.sub(rx, "", u) == re.sub(rx, "", t) and u != t), None)
        if m:
            out.append(f"{use(t)}: {re.search(rx, t)[0]} → {re.search(rx, m)[0]}")
            del add[m]
        else:
            out.append(f"bỏ {t} ×{cut[t]}")
    out += [f"{'busduct' if 'BUSDUCT' in t else t}{' ' + re.search(r'[0-9]+A', t)[0] + ' ' + re.search(r'MSB-[A-Z0-9-]+', t)[0] if 'BUSDUCT' in t else ''}: {a['tray'].get(t, 0)} → {b['tray'][t]} nhãn" for t in sorted(add)]
    return " · ".join(re.sub(r"\s+", " ", x.replace("TRAY", "máng cáp")).strip() for x in out)


def by_code(job: Path) -> dict:
    """{mã loại mới: {orig, name, n, hvac: [facts|None ×3], shared, water: {kind: [bool ×3]}, heads, light, board, switch, socket}}"""
    d, lc = ds._load(job / "tinh_trang.json"), ds._load(job / "loai_can_goc.json")
    fig = {s: {ds.code_of_name(f["name"]) or f["name"]: f for f in d["hvac"][s]} for s in ("dau", "cu", "moi")}
    water = {}
    for f in d["water"]:
        first = "-ZNA-0_" in f["path"]                       # P-23103-ZNA-0 = tệp DWG đợt 13/11/2025
        for c in f["codes"] or [f["name"]]:
            water.setdefault((first, f["kind"], c), f)
    alias = {r["new_code"]: r["old_code"] or "D'" for r in lc["rename"]}
    room = {}
    for s in lc["plans_lan0"]["sheets"]:
        for r in s["rooms"]:
            for fl in s["floors"]:
                room[fl, r["no"]] = r.get("new_code") or r.get("old_code")

    def unit(rows, pick, leak=()):
        got = defaultdict(lambda: ([], []))
        for sh in rows:
            same = "change" in sh and not sh["change"]["them"] and not sh["change"]["bot"]
            for no, (a, b) in sh["unit"].items():
                a = b if same else a                         # đầu phun trùng vị trí 100 %: khác số chỉ do ranh vùng căn, không phải thêm bớt
                if any((v or {}).get(k) for v in (a, b) for k in leak):       # đèn thoát hiểm chỉ ở hành lang: có trong "căn" là vùng loang sai
                    continue
                if any((v or {}).get("tủ", 0) > 1 for v in (a, b)):       # mỗi căn một tủ (nhãn HDB): vùng có hơn một tủ là loang sang căn bên
                    continue
                code = room.get((sh["floors"][0], no)) if sh["floors"] else None
                if code:
                    for i, v in enumerate((a, b)):
                        if v is not None:
                            got[code][i].append(pick(v))
        return got
    heads = unit(d["fire"], lambda v: sum(v.values()))
    lit = [r for r in d["power"] if r["key"].startswith("E-101")]
    pwr = [r for r in d["power"] if r["key"].startswith("E-102")]
    leak = ("đèn thoát hiểm", "cảm biến")
    light, switch = unit(lit, lambda v: v.get("đèn", 0), leak), unit(lit, lambda v: v.get("công tắc", 0), leak)
    socket = unit(pwr, lambda v: v.get("ổ cắm", 0), leak)
    # tủ điện: nhãn HDB-<tầng>-<loại>. Chỉ ghi 1 → 1 khi tầng nào cũng có số nhãn bằng số căn, ở cả hai bộ
    n_room = {fl: len(s["rooms"]) for s in lc["plans_lan0"]["sheets"] for fl in s["floors"]}
    typ = [r for r in pwr if r["floors"] and r["floors"][0] in n_room]
    one = bool(typ) and all(sum(x["hdb"].values()) == n_room[r["floors"][0]] for r in typ for x in (r["old"], r["new"]) if x)
    origs = {"": {"PRESIDENTIAL SUITE": ("PS", "HOTEL-PRESIDENTIAL SUITE", ("PRESINDENTIAL SUITE", "PRESIDENTIAL SUITE")), "RC SUITE": ("RC", "RCS", ("RC SUITE",))}}
    out = {}
    for r in lc["rows"]:
        short, f0, w0 = origs[""].get(r["name"], (r["code"], r["code"], (r["code"],)))
        f0 = {"S1": "HOTEL-SUITE 2 - S1", "S2": "HOTEL-SUITE 2 - S2"}.get(f0, f0)
        for t in r["now"]:
            if not t["new"]:
                continue
            c = t["code"]
            key = ds.code_of_name(t["name"]) if t["name"] else ""
            key = key if key in fig["cu"] else c if c in fig["cu"] else ""
            shared = "" if key else alias.get(c, "")
            pick = key or shared
            w = {k: [any((True, k, x) in water for x in w0), False, (False, k, c) in water] for k in ds.PIPES}
            out[c] = {"orig": short, "orig_name": r["name"], "name": t["name"], "n": t["new"], "shared": shared, "hvac": [fig["dau"].get(f0), fig["cu"].get(pick), fig["moi"].get(pick)],
                      "water": w, "water_fig": {k: [next((water[True, k, x] for x in w0 if (True, k, x) in water), None), None, water.get((False, k, c))] for k in ds.PIPES},
                      "heads": heads.get(c), "light": light.get(c), "switch": switch.get(c), "board": "1 → 1" if one else "chưa tách", "spec": spec_diff(fig["cu"].get(pick), fig["moi"].get(pick)), "socket": socket.get(c)}
    return out


def _span(pair, note="chưa tách", most="") -> str:
    """'7 → 7' · nhiều căn khác số thì ghi khoảng '7–8 → 7–8'."""
    if not pair or not (pair[0] or pair[1]):
        return note
    if most and not (pair[0] and pair[1]):
        return note
    if most:                                                 # thiết bị điện: vùng căn loang chỉ làm số tăng, nên lấy số nhỏ nhất giữa các tầng
        pair = [[min(v)] if v else [] for v in pair]
        if most == "đèn" and not any(sum(v) for v in pair):
            return note
    t = [f"{min(v)}" if v and min(v) == max(v) else f"{min(v)}–{max(v)}" if v else "—" for v in pair]
    return f"{t[0]} → {t[1]}"


# ------------------------------------------------------------------ các trang bảng

def summary_page(doc, d, codes):
    fire = [r for r in d["fire"] if r["floors"] and 25 <= int(r["floors"][0]) <= 46]
    keep = sum(r["change"]["giu"] * len(r["floors"]) for r in fire)
    add, cut = (sum(len(r["change"][k]) * len(r["floors"]) for r in fire) for k in ("them", "bot"))
    off = [r for r in fire if r["new"]["schedule"].get("xuong") != sum(h[2] == "xuong" for h in r["new"]["heads"])]
    offup = [r for r in fire if r["new"]["schedule"].get("len") != sum(h[2] == "len" for h in r["new"]["heads"])]
    nw = [c for c, v in codes.items() if not v["water"]["cap_nuoc"][2]]
    nh = [c for c, v in codes.items() if not v["hvac"][2]]
    cmp = {c: v["spec"] for c, v in codes.items() if v["spec"] != "chưa có hình để so"}
    same, diff = sum(t == "không đổi" for t in cmp.values()), [f"{c} ({t})" for c, t in cmp.items() if t != "không đổi"]
    lit = [r for r in d["power"] if r["key"].startswith("E-101") and r["floors"] and 25 <= int(r["floors"][0]) <= 46]
    dl = sorted({r["new"]["total"].get("đèn", 0) - r["old"]["total"].get("đèn", 0) for r in lit})
    pw = [r for r in d["power"] if r["key"].startswith("E-102") and r["old"] and r["new"] and r["floors"] and 25 <= int(r["floors"][0]) <= 46]
    td = Counter(part for r in pw for part in tray_diff(r["old"], r["new"]).split(" · ") if part)
    tray = "; ".join(f"{t} ({n}/{len(pw)} tờ)" for t, n in td.most_common(2)) + "." if td else "Nhãn máng cáp, busduct không đổi."
    R, G, P = _mark(ds.NONE), _mark(ds.FULL), ds.PART
    pg = doc.new_page(width=W, height=760)
    _title(pg, "TÌNH TRẠNG BẢN VẼ: từng hệ còn thiếu gì, cũ → mới", "Căn hộ tháp A, tầng 25–46. Cũ = hai đợt nằm trong bộ 30/7/2026 (điển hình 13/11/2025 và bản 30/7/2026). Mới = bộ 30/11/2026.")
    rows = [
        [("ACMV · FCU, ống cấp / hồi, miệng gió", True, lb.INK), G, G, G, f"Mã FCU, cỡ ống, cỡ miệng gió bản 30/11 so với 30/7: {same}/{len(cmp)} loại có hình ở cả hai bộ giữ nguyên" + (f"; khác: {'; '.join(diff)}" if diff else "") + ".", "Hỏi thời điểm phát hành: cả 8 tờ bộ mới còn ghi “UPDATED LATER FOR COORDINATE WITH ID”, chỉ có DWG, chưa có PDF."],
        [("ACMV · gió thải toilet", True, lb.INK), G, _mark(ds.NONE, "Chỉ ô miệng"), _mark(ds.NONE, "Chỉ ô miệng"), "Bản 13/11/2025 có quạt TEF-H-TYP… (l/s @ Pa), ống 150x100 / Ø150, EG1, FD, NRD, VCD. Hai bản sau chỉ còn ô miệng (D3-C không có cả ô miệng).", "Bổ sung tuyến ống thải, quạt, lưu lượng, FD / NRD / VCD trong căn. Mặt bằng hiện dừng nhánh 150x100 + FD ở cửa căn."],
        [("ACMV · gió tươi vào căn", True, lb.INK), G, R, R, "Bản 13/11/2025 có tuyến 150x100 nối vào ống cấp.", "Bổ sung tuyến gió tươi từ cửa căn tới FCU / ống cấp."],
        [("ACMV · nước lạnh, nước ngưng", True, lb.INK), G, R, R, "Bản 13/11/2025 có DN25 / DN32 tới FCU và ống ngưng.", "Bổ sung tuyến CHS / CHR và nước ngưng từ trục tới FCU."],
        [("Nắp thăm A/P", True, lb.INK), _mark(P, "Tại FCU"), _mark(P, "FCU + WC"), _mark(P, "FCU + WC"), "Chỉ vẽ trên tờ căn điển hình HVAC, không ghi cỡ (DD bản 13/11/2025 không có).", "Không có trên mặt bằng nào, không có ở tờ nước, chữa cháy, điện. Cần cỡ nắp và vị trí trên mặt bằng trần."],
        [("Cấp nước trong căn", True, lb.INK), G, _mark(ds.NONE, "Không có tờ"), _mark(P, f"{len(codes) - len(nw)}/{len(codes)} loại"), "Bộ mới vẽ lại tuyến theo loại mới, có ghi chú DOUBLE-LAYER, WATER PIPE ON THE FLOOR. Chỉ có DWG.", f"Chưa có hình cho: {', '.join(nw)}. Cỡ trục PW / CW / HW / HWR vẫn ghi “DNxx”."],
        [("Thoát nước trong căn", True, lb.INK), G, _mark(ds.NONE, "Không có tờ"), _mark(P, f"{len(codes) - len(nw)}/{len(codes)} loại"), "Có CO, FT, FD và cỡ ống; ghi chú BEAM CLASH, DRAIN PIPE THROUGH BEAM ở một số loại.", f"Chưa có hình cho: {', '.join(nw)}. Chỗ xuyên dầm cần kết cấu xác nhận."],
        [("Cấp thoát trên mặt bằng tầng", True, lb.INK), _mark(P, "Chỉ trục"), _mark(P, "Chỉ trục"), _mark(P, "Chỉ trục"), "Nét ống giống nhau giữa hai bộ; chỉ P-10137 (tầng 45–46) có 1 vùng khác.", "P-10126, P-10127 bộ mới thêm “TO BE UPDATED (LATER)”."],
        [("Chữa cháy · đầu phun, hướng tuyến", True, lb.INK), ("chưa có tờ để so", False, lb.DIM), G, G, f"{keep:,} đầu phun tính cả 22 tầng: thêm {add}, bớt {cut}, dời 0. Nét ống trong 12 tờ không đổi.".replace(",", "."),
         f"Bảng thống kê in trên tờ lệch với số vẽ, cả hai bộ: đầu hướng xuống lệch ở {len(off)}/{len(fire)} tờ, hướng lên {len(offup)}/{len(fire)} tờ. Cần thiết kế sửa bảng."],
        [("Chữa cháy · họng nước (tờ R-111xx)", True, lb.INK), ("chưa có tờ để so", False, lb.DIM), G, _mark(ds.NONE, "Tờ bị bỏ"), "Bộ 30/7 có tờ FHC riêng cho từng tầng, bộ mới không còn.", "Hỏi thiết kế: gộp vào tờ R-101xx hay thiếu tờ."],
        [("Điện · đèn, công tắc trong căn", True, lb.INK), ("chưa có tờ để so", False, lb.DIM), _mark(ds.NONE, "Chỉ 1 đèn cửa"), _mark(ds.NONE, "Chỉ 1 đèn cửa"), "Mỗi căn chỉ có 1 đèn ở cửa và 1 tủ điện (số nhãn HDB bằng số căn ở mọi tầng). Không có công tắc, chưa có bố trí đèn trong phòng.", "Nhãn tủ còn theo mã khác bảng loại căn (HDB-…-S1, SK1, SD, K.1, KE). Cần tờ chiếu sáng, ổ cắm, công tắc trong căn. Mặt bằng còn ghi “TO BE UPDATED LATER”."],
        [("Điện · máng cáp, busduct", True, lb.INK), ("chưa có tờ để so", False, lb.DIM), G, G, tray, "Tờ E-10221 (tầng 46) đổi thêm hai nhánh máng, xem bảng từng tầng. Cập nhật khối lượng máng, giá đỡ, lỗ chờ trục."],
        [("Điện · hành lang, khu phụ trợ", True, lb.INK), ("chưa có tờ để so", False, lb.DIM), G, G, f"Chiếu sáng mỗi tầng thêm {dl[0]}–{dl[-1]} đèn downlight và 2 cảm biến; ổ cắm 6 → 8 ở đa số tầng.", "Xem bảng từng tầng và trang layout."],
    ]
    y = _grid(pg, M, 74, [("Hệ", 300), ("CŨ 13/11/2025", 116), ("CŨ 30/7/2026", 116), ("MỚI 30/11/2026", 116), ("Hiện trạng đo được", 780), ("Còn thiếu / cần thiết kế trả lời", W - 2 * M - 1428)], rows, 11)
    lb._put(pg, M, y + 20, f"Không có hình HVAC ghi đúng mã: {', '.join(c for c, v in codes.items() if v['shared'])} (dùng chung hình loại khác) · {', '.join(nh)} (chưa có hình nào).", 11, False, lb.DIM)
    pg.set_cropbox(pymupdf.Rect(0, 0, W, y + 40))
    return pg


def types_page(doc, codes):
    heads = [("Loại cũ", 54), ("LOẠI MỚI", 66), ("Số căn", 42)]
    bands = [n for _, n in HVAC] + ["Cấp nước", "Thoát nước"]
    heads += [("11/25", 54), ("7/26", 54), ("11/26", 54)] * len(bands)
    heads += [("Đầu phun mỗi căn cũ → mới", 92), ("Đèn cũ → mới", 56), ("Tủ điện cũ → mới", 56), ("Công tắc", 56), ("Ổ cắm", 56), ("Cỡ FCU, ống, miệng gió 7/26 → 11/26", 150)]
    heads.append(("Ghi chú", W - 2 * M - sum(w for _, w in heads)))
    rows, last = [], None
    for c, v in codes.items():
        row = [(v["orig"] if v["orig"] != last else "", True, lb.INK), (c, True, lb.ACC), str(v["n"])]
        last = v["orig"]
        for k, _ in HVAC:
            for i, f in enumerate(v["hvac"]):
                st = f["facts"][k]["st"] if f else ds.NOFIG
                miss = k == "gio_thai" and st == ds.PART
                row.append(_mark(ds.NONE) if miss else _mark(st))
        for k in ds.PIPES:
            row += [_mark(ds.FULL if x else ds.NONE) for x in v["water"][k]]
        row += [_span(v["heads"]), _span(v["light"], most="đèn"), v["board"], _span(v["switch"], most="x"), _span(v["socket"], most="x"), (v["spec"], v["spec"].startswith(("FCU", "ống", "miệng")), lb.ACC if v["spec"].startswith(("FCU", "ống", "miệng")) else lb.INK)]
        note = f"HVAC dùng hình {v['shared']}" if v["shared"] else "" if v["hvac"][2] else "chưa có hình HVAC"
        row.append((note, False, lb.DIM))
        rows.append(row)
    pg = doc.new_page(width=W, height=150 + len(rows) * 32 + 120)
    _title(pg, f"TÌNH TRẠNG THIẾU / ĐỦ THEO {len(codes)} LOẠI CĂN, cũ → mới",
           "11/25 = điển hình 13/11/2025 (12 loại cũ) · 7/26 = bộ cũ 30/7/2026 · 11/26 = bộ mới 30/11/2026. Mỗi ô đọc từ nét và chữ trong hình căn tương ứng.")
    x = M + 162
    for i, n in enumerate(bands):                            # dải tên hệ trên ba cột mốc
        pg.draw_rect(pymupdf.Rect(x + 1, 66, x + 161, 86), color=None, fill=lb.INK if i % 2 else (.36, .40, .58))
        lb._put(pg, x + (162 - lb._tw(n, 11, True)) / 2, 80, n, 11, True, (1, 1, 1))
        x += 162
    y = _grid(pg, M, 86, heads, rows, 9.5)
    for i, t in enumerate(("Gió thải WC “Không vẽ” ở 7/26 và 11/26: trong căn chỉ có ô miệng hút, không có ống, quạt, lưu lượng. Nắp thăm “1 phần”: có ô A/P nhưng không ghi cỡ.",
                           "“k.hình”: tờ điển hình không có hình ghi mã này. Loại dùng chung hình được ghi ở cột cuối.",
                           "Đầu phun, đèn, tủ: đếm trên mặt bằng tầng theo vùng căn (tường, cửa làm ranh), sai số ±1 ở căn có đầu phun sát ranh. Khoảng 7–10: các tầng có số khác nhau (tầng 34–36 thêm dãy đầu phun dọc mặt kính).",
                           "Tủ điện: đếm theo nhãn HDB-<tầng>-<loại>. “chưa tách”: vùng căn chưa chia được chắc nên không ghi số.")):
        lb._put(pg, M, y + 20 + i * 15, t, 10, False, lb.DIM)
    pg.set_cropbox(pymupdf.Rect(0, 0, W, min(y + 90, pg.rect.height)))
    return pg


def floors_page(doc, d):
    S = {(s["key"]): s for s in d["sheets"]}
    fire = {tuple(r["floors"]): r for r in d["fire"] if r["floors"]}
    lit = {tuple(r["floors"]): r for r in d["power"] if r["key"].startswith("E-101")}
    pwr = [r for r in d["power"] if r["key"].startswith("E-102")]
    rows = []
    arrow = lambda a, b: (f"{a} → {b}", a != b, lb.ACC if a != b else lb.INK)
    for fl in sorted((f for f in fire if 25 <= int(f[0]) <= 46), key=lambda f: int(f[0])):
        f, e = fire[fl], lit.get(fl)
        num = int(f["key"][2:7])
        m, p1 = S.get(f"M-{num - 3:05d}-ZNA"), [s for k, s in S.items() if k.startswith(f"P-{num + 14:05d}")]
        up = lambda s, k: sum(h[2] == k for h in f[s]["heads"])
        sch = f["new"]["schedule"]
        po = next((r for r in pwr if r["floors"] and r["floors"][0] == fl[0]), None)
        # nhóm tầng có hơn một tờ cấp nguồn (45–46): ghi thêm phần chỉ có ở tờ sau
        tray = [tray_diff(po["old"], po["new"])] if po else [""]
        for x in pwr:
            if x is not po and x["floors"] and x["floors"][0] in fl:
                more = [t for t in tray_diff(x["old"], x["new"]).split(" · ") if t and t not in tray[0].split(" · ")]
                tray += [f"riêng tầng {lb._floors_label(x['floors'])} ({x['key']}): {' · '.join(more)}"] if more else []
        reg = lambda s: ("—", False, lb.DIM) if not s else ("bỏ tờ", True, lb.BAD) if not s["new"] else ("tờ mới", True, lb.ACC) if not s["old"] else (f"{len(s['regions'])} vùng" if s["regions"] else "không đổi", bool(s["regions"]), lb.ACC if s["regions"] else lb.INK)
        t = lambda r, s, k: (r[s] or {"total": {}})["total"].get(k, 0) if r else 0
        bad = sch.get("xuong") != up("new", "xuong")
        rows.append([(lb._floors_label(list(fl)), True, lb.INK), m["key"] if m else "—", ("tờ phóng to, bị cắt mép: không so được", True, lb.BAD) if m and m["key"] == "M-10120-ZNA" else reg(m),
                     ("Chỉ trục + hành lang", False, lb.INK), " · ".join(s["key"][:-4] for s in p1), (" · ".join(reg(s)[0] for s in p1), False, lb.INK),
                     f["key"], arrow(up("old", "xuong"), up("new", "xuong")), arrow(up("old", "len"), up("new", "len")),
                     (f"+{len(f['change']['them'])} / −{len(f['change']['bot'])}", False, lb.INK), (f"{sch.get('xuong')} / {sch.get('len')}", True, lb.BAD) if bad or sch.get("len") != up("new", "len") else f"{sch.get('xuong')} / {sch.get('len')}",
                     e["key"] if e else "—", arrow(t(e, "old", "đèn"), t(e, "new", "đèn")), arrow(t(e, "old", "đèn thoát hiểm"), t(e, "new", "đèn thoát hiểm")), arrow(t(e, "old", "cảm biến"), t(e, "new", "cảm biến")),
                     arrow(t(e, "old", "công tắc"), t(e, "new", "công tắc")), ((po["key"] if po else "—") + ("" if not po or po["old"] else " (tờ mới)"), False, lb.INK),
                     arrow(t(po, "old", "ổ cắm"), t(po, "new", "ổ cắm")) if po and po["old"] else (f"— → {t(po, 'new', 'ổ cắm')}", True, lb.ACC),
                     reg(next((x for k, x in S.items() if k.startswith("E-103") and ds._floors(x["levels"])[:1] == [fl[0]]), None)),
                     (" · ".join(tray) if po and po["old"] else "tờ mới", True, lb.ACC),
                     ("TO BE UPDATED" if e and (e["new"] or {}).get("pending") else "", True, lb.BAD)])
    heads = [("Tầng", 54), ("HVAC: tờ", 92), ("HVAC: nét hệ thống đổi", 150), ("HVAC trên mặt bằng", 110), ("Nước: tờ", 128), ("Nước: nét ống", 130), ("Chữa cháy: tờ", 92), ("Đầu phun xuống", 82), ("Đầu phun lên", 74), ("Thêm / bớt", 62),
             ("Bảng in trên tờ (xuống / lên)", 100), ("Chiếu sáng: tờ", 92), ("Đèn", 72), ("Đèn thoát hiểm", 72), ("Cảm biến", 66), ("Công tắc", 62), ("Cấp nguồn: tờ", 150), ("Ổ cắm", 66), ("Điện nhẹ E-103xx: nét đổi", 92), ("Máng cáp, busduct trên tờ cấp nguồn", 380)]
    heads.append(("Ghi chú", W - 2 * M - sum(w for _, w in heads)))
    pg = doc.new_page(width=W, height=560)
    _title(pg, "TÌNH TRẠNG THEO TỪNG TẦNG: số lượng cũ (30/7) → mới (30/11)", "Số là của MỘT tầng. Đếm từ ký hiệu vẽ trên mặt bằng cả tầng (gồm hành lang, khu phụ trợ). Chữ xanh đậm = có đổi. Đổi nét, đổi màu, khung tên, mây không tính.")
    y = _grid(pg, M, 74, heads, rows, 10)
    for i, t in enumerate(("Chữ đỏ ở cột “Bảng in trên tờ”: bảng thống kê PCCC in trên tờ khác số đầu phun vẽ trên chính tờ đó. Bóc khối lượng nên dùng số vẽ.",
                           "Tờ có ở bộ cũ, bộ mới không còn: R-11111…R-11122 (họng nước), E-10505…E-10512 (chống sét). Tờ chỉ có ở bộ mới: E-10209 (cấp nguồn tầng 25), E-10611…E-10622 (van MFD).",
                           "Nắp thăm A/P: không có trên bất kỳ mặt bằng nào trong bảng, cả hai bộ.")):
        lb._put(pg, M, y + 20 + i * 15, t, 10, False, lb.DIM)
    pg.set_cropbox(pymupdf.Rect(0, 0, W, min(y + 90, pg.rect.height)))
    return pg


# ------------------------------------------------------------------ layout theo loại căn

def _place(pg, fig, rect, grow=(8, 8, 8, 8), under=None):
    """Đặt hình (giữ vector) vào ô, trả (tỉ lệ, gốc x, gốc y, vùng cắt). under = hình cùng căn ở bộ khác, chỉ lấy nền kiến trúc xám."""
    src = _src(fig["path"], fig["page"])
    b = fig["box"]
    clip = pymupdf.Rect(b[0] - grow[0], b[1] - grow[1], b[2] + grow[2], b[3] + grow[3]) & src[fig["page"]].rect
    k = min(rect.width / clip.width, rect.height / clip.height)
    w, h = clip.width * k, clip.height * k
    x, y = rect.x0 + (rect.width - w) / 2, rect.y0 + (rect.height - h) / 2
    if under:
        s2 = _src(under["path"], under["page"])
        r = (under["box"][2] - under["box"][0]) / (b[2] - b[0])
        c2 = pymupdf.Rect(under["box"][0] - grow[0] * r, under["box"][1] - grow[1] * r, under["box"][2] + grow[2] * r, under["box"][3] + grow[3] * r)
        px = s2[under["page"]].get_pixmap(matrix=pymupdf.Matrix(2 * w / c2.width, 2 * w / c2.width), clip=c2)
        a = np.frombuffer(px.samples, np.uint8).reshape(px.height, px.width, 3).copy()
        g = a.min(2)
        dark = cv2.dilate((a.max(2) < 95).astype(np.uint8), np.ones((5, 5), np.uint8)) > 0
        g[dark] = 255                                        # bỏ nét hệ (đen) của tờ kia cùng viền mờ quanh nét, chỉ giữ nét kiến trúc xám
        buf = io.BytesIO()                                   # tờ DWG có nền trắng đặc nên lớp xám phải nằm trên, phần trắng để trong suốt
        Image.merge("LA", (Image.new("L", g.shape[::-1], 120), Image.fromarray(np.clip((255 - g.astype(int)) * 1.8, 0, 255).astype(np.uint8)))).save(buf, "PNG", optimize=True)
    pg.show_pdf_page(pymupdf.Rect(x, y, x + w, y + h), src, fig["page"], clip=clip)
    if under:
        pg.insert_image(pymupdf.Rect(x, y, x + w, y + h), stream=buf.getvalue())
    return k, x, y, clip


def _trace(pg, fig, clip, k, x, y, rx, color):
    """Vẽ đè màu lên các nét thuộc lớp `rx` nằm trong vùng cắt."""
    sh = pg.new_shape()
    for g in _strokes(fig["path"], fig["page"], rx):
        if not clip.contains(pymupdf.Rect(g["rect"])) or g["rect"][2] - g["rect"][0] + g["rect"][3] - g["rect"][1] < 1:
            continue
        P = lambda p: pymupdf.Point(x + (p[0] - clip.x0) * k, y + (p[1] - clip.y0) * k)
        for it in g["items"]:
            if it[0] == "l":
                sh.draw_line(P(it[1]), P(it[2]))
            elif it[0] == "c":
                sh.draw_bezier(*(P(p) for p in it[1:5]))
            elif it[0] == "re":
                r = pymupdf.Rect(it[1])
                sh.draw_rect(pymupdf.Rect(P(r.tl), P(r.br)))
            elif it[0] == "qu":
                sh.draw_quad(pymupdf.Quad(*(P(p) for p in it[1])))
        sh.finish(color=color, width=1.3, closePath=False)
    sh.commit()


def _cell(pg, rect, title, fig, miss="", under=None, water=False):
    pg.draw_rect(rect, color=lb.LINE, width=.8)
    lb._put(pg, rect.x0 + 6, rect.y0 + 14, lb._fit(title, 10.5, rect.width - 12, True), 10.5, True, lb.ACC)
    inner = pymupdf.Rect(rect.x0 + 4, rect.y0 + 20, rect.x1 - 4, rect.y1 - (18 if miss else 4))
    if fig:
        _place(pg, fig, inner, (46, 26, 60, 26) if water else (8, 8, 8, 8), under)
    else:
        pg.draw_rect(inner, color=None, fill=(1, .955, .955))
        lb._put(pg, inner.x0 + 12, (inner.y0 + inner.y1) / 2, "THIẾU: chưa có hình trong bộ này", 13, True, lb.BAD)
    if miss:
        lb._put(pg, rect.x0 + 6, rect.y1 - 6, lb._fit(miss, 10, rect.width - 12, True), 10, True, lb.BAD)


def type_pages(doc, codes, per=4, only=None):
    groups = defaultdict(list)
    for c, v in codes.items():
        groups[v["orig"]].append(c)
    cw, top, rh = (W - 2 * M - 30) / 4, 470, 330
    names = {"gio_tuoi": "gió tươi", "gio_thai": "gió thải WC", "nuoc_lanh": "nước lạnh", "nuoc_ngung": "nước ngưng"}
    for o, cs in groups.items():
        if only and o != only:
            continue
        for part in range(0, len(cs), per):
            sub = cs[part:part + per]
            v0 = codes[cs[0]]
            head = 64 + (top + 34 if not part else 0)
            pg = doc.new_page(width=W, height=head + len(sub) * (rh + 34) + 16)
            _title(pg, f"CHỖ SAI KHÁC THEO LOẠI CĂN: {o} ({v0['orig_name']}) → {', '.join(cs)}" + (f"   · trang {part // per + 1}" if len(cs) > per else ""),
                   "Nét ĐỎ trên hình 13/11/2025 = phần có ở bản cũ đầu, hai bản sau không còn vẽ (gió thải, gió tươi, nước lạnh, nước ngưng). Nền kiến trúc ở hình 30/11 mượn từ tờ 30/7 vì DWG mới không kèm nền.")
            y = 66
            if not part:
                lb._put(pg, M, y + 14, "BẢN CŨ 13/11/2025", 13, True)
                y += 22
                big = pymupdf.Rect(M, y, M + 2 * cw + 10, y + top)
                pg.draw_rect(big, color=lb.LINE, width=.8)
                f = v0["hvac"][0]
                lb._put(pg, big.x0 + 6, y + 14, f"HVAC · {f['sheet']}" if f else "HVAC", 10.5, True, lb.ACC)
                if f:
                    k, x, yy, clip = _place(pg, f, pymupdf.Rect(big.x0 + 4, y + 20, big.x1 - 4, big.y1 - 4), (20, 20, 60, 20))
                    _trace(pg, f, clip, k, x, yy, GONE_RX, lb.BAD)
                for i, (kind, lab) in enumerate((("cap_nuoc", "Cấp nước"), ("thoat_nuoc", "Thoát nước"))):
                    g = v0["water_fig"][kind][0]
                    r = pymupdf.Rect(M + (2 + i) * (cw + 10), y, M + (2 + i) * (cw + 10) + cw, y + top)
                    _cell(pg, r, f"{lab} · {g['sheet']}" if g else lab, g, water=True)
                y += top + 12
            for c in sub:
                v = codes[c]
                lb._put(pg, M, y + 14, f"{c}   {v['name'] or ('dùng chung hình ' + v['shared'] if v['shared'] else '')}   · {v['n']} căn · đầu phun mỗi căn {_span(v['heads'])} · đèn {_span(v['light'], most='đèn')} · tủ điện {v['board']}", 12, True)
                y += 22
                for i, (rel, tag) in enumerate(((1, "CŨ 30/7"), (2, "MỚI 30/11"))):
                    f = v["hvac"][rel]
                    gone = "Không vẽ: " + ", ".join(t for k, t in names.items() if f["facts"][k]["st"] != ds.FULL) if f else ""
                    ref = v["hvac"][1] if rel == 2 else None
                    neck = ", ".join(k.lower().replace("x", " x ") for k in ((f or {}).get("spec") or {}).get("mieng", {}))
                    if rel == 2 and neck:                    # bản dựng từ DWG chỉ in dòng đầu của chữ nhiều dòng
                        gone += f" · Cổ miệng gió trong DWG: {neck} mm"
                    _cell(pg, pymupdf.Rect(M + i * (cw + 10), y, M + i * (cw + 10) + cw, y + rh), f"HVAC · {tag} · {f['sheet'] if f else 'không có hình ghi mã ' + c}", f, gone, ref)
                for i, (kind, lab) in enumerate((("cap_nuoc", "Cấp nước"), ("thoat_nuoc", "Thoát nước"))):
                    g = v["water_fig"][kind][2]
                    _cell(pg, pymupdf.Rect(M + (2 + i) * (cw + 10), y, M + (2 + i) * (cw + 10) + cw, y + rh), f"{lab} · MỚI 30/11 · {g['sheet'] + ' · hình ' + g['name'] if g else 'không có hình cho ' + c}",
                          g, "Bộ 30/7 không có tờ này" if g else "", water=True)
                y += rh + 12


# ------------------------------------------------------------------ layout mặt bằng chỗ đổi

def floor_pages(doc, job, d, only=None):
    meta, pairs = ds._load(job / "job.json"), ds._load(job / "pairs.json")["pairs"]
    by = {p["key"]: p for p in pairs}
    groups = defaultdict(list)
    for s in d["sheets"]:
        fl = ds._floors((s["levels"] or "").split(";")[0])
        if fl and 25 <= int(fl[0]) <= 46 and s["regions"] and re.match(r"M-101|P-101|E-10[12]", s["key"]):
            groups[int(fl[0])].append((s, fl))
    if only is None:
        return sorted(groups)
    pw = (W - 2 * M - 16) / 2
    for items in [groups[only]]:
        items.sort(key=lambda i: "MPE".index(i[0]["key"][0]))
        plan = []
        for s, fl in items:
            p = by[s["key"]]
            docs = [_src(str(Path(meta[x]) / p[x]["rel"])) for x in ("old", "new")]
            r = pymupdf.Rect(docs[0][0].rect)
            boxes = [b["box"] for b in s["regions"]]
            clip = pymupdf.Rect(min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes)) + (-60, -60, 60, 60)
            clip = pymupdf.Rect(max(clip.x0, r.x0), max(clip.y0, r.y0), min(clip.x1, r.width * .87), min(clip.y1, r.y1))
            want = pw / 760                                  # ô không cao quá 760: nới bề ngang vùng cắt cho đủ
            if clip.width / clip.height < want:
                dx = (clip.height * want - clip.width) / 2
                clip = pymupdf.Rect(max(clip.x0 - dx, 0), clip.y0, min(clip.x1 + dx, r.width * .87), clip.y1)
            k = min(pw / clip.width, 760 / clip.height)
            plan.append((s, fl, docs, clip, k, clip.height * k))
        pg = doc.new_page(width=W, height=66 + sum(h + 44 for *_, h in plan) + 10)
        label = lb._floors_label(items[0][1])
        _title(pg, f"CHỖ SAI KHÁC TRÊN MẶT BẰNG TẦNG {label}: cũ 30/7 | mới 30/11", "Khung đỏ = chỗ nét hệ thống bớt đi ở bản mới · khung xanh lá = thêm · khung xanh dương = sửa. Chỉ nêu tờ có nét hệ thống đổi; tờ gió, nước, chữa cháy, chiếu sáng, cấp nguồn khác của tầng này không đổi. Điện nhẹ (E-103xx) có đổi nhưng chưa vẽ ở đây.")
        y = 70
        for s, fl, docs, clip, k, h in plan:
            n = Counter(b["type"] for b in s["regions"])
            lb._put(pg, M, y + 14, f"{s['key']} · tầng {lb._floors_label(fl)} · {s['title'].split(' / ')[0]}   ({', '.join(f'{v} chỗ {t}' for t, v in ((dict(them='thêm', bot='bớt', sua='sửa')[a], b) for a, b in n.items()))})"
                    + ("   · bản mới bị phóng to và cắt mép, vị trí khung chỉ đúng trên bản cũ" if s["key"] == "M-10120-ZNA" else ""), 12, True)
            y += 22
            for i, dc in enumerate(docs):
                x = M + i * (pw + 16)
                w = clip.width * k
                rr = pymupdf.Rect(x, y, x + w, y + h)
                px = dc[0].get_pixmap(matrix=pymupdf.Matrix(1.8 * k, 1.8 * k), clip=clip)
                pg.insert_image(rr, stream=px.tobytes("jpeg", jpg_quality=72))
                pg.draw_rect(rr, color=lb.LINE, width=.8)
                if not (i and s["key"] == "M-10120-ZNA"):
                    for b in s["regions"]:
                        q = b["box"]
                        pg.draw_rect(pymupdf.Rect(x + (q[0] - clip.x0) * k - 3, y + (q[1] - clip.y0) * k - 3, x + (q[2] - clip.x0) * k + 3, y + (q[3] - clip.y0) * k + 3),
                                     color={"them": lb.GOOD, "bot": lb.BAD}.get(b["type"], lb.ACC), width=1.6)
            y += h + 22


def _part(a) -> bytes:
    kind, key, job = a
    doc = pymupdf.open()
    if kind == "loai":
        type_pages(doc, by_code(job), only=key)
    else:
        floor_pages(doc, job, ds._load(job / "tinh_trang.json"), only=key)
    fastpdf.searchable(doc)
    return doc.tobytes(garbage=3, deflate=True)


def cover_table(pg, y, split, codes):
    """Bảng 12 loại cũ → loại mới ở trang đầu, kèm cột tình trạng từng hệ, mỗi ô hai dòng Cũ / Mới."""
    by = defaultdict(list)
    for c, v in codes.items():
        by[v["orig_name"]].append(v)

    def word(vs, i, get):
        st = [get(v, i) for v in vs]
        ok = sum(x == ds.FULL for x in st)
        if ok == len(st):
            return "có", ds.FULL
        if ok:
            return f"{ok}/{len(st)} loại", ds.PART
        return ("1 phần", ds.PART) if any(x == ds.PART for x in st) else ("không vẽ", ds.NONE)

    def cell(vs, *keys, strict=False):
        def get(v, i):
            f = v["hvac"][i]
            st = [f["facts"][k]["st"] if f else ds.NONE for k in keys]
            st = [ds.NONE if strict and x == ds.PART else x for x in st]
            return ds.FULL if all(x == ds.FULL for x in st) else ds.PART if any(x != ds.NONE for x in st) else ds.NONE
        return mark([word(vs, i, get) for i in range(3)])

    def mark(ws):
        """Hai dòng Cũ / Mới. Bộ cũ gồm hai đợt: chỉ một đợt có vẽ thì ghi rõ tờ của đợt nào."""
        (a, sa), (b, sb), (n, st) = ws
        cu = a if a == b else f"{b} (tờ 30/7/26)" if sa == ds.NONE else f"{a} (tờ 13/11/25)" if sb == ds.NONE else f"{a}; tờ 30/7: {b}"
        return (f"Cũ: {cu}\nMới: {n}", False, TEXT[st], FILL[st])

    heads = [("", 24), ("LOẠI CŨ (6.TYPICAL)", 206), ("Số căn cũ", 44), ("Thành mấy loại mới", 66), ("Phát sinh", 52), ("LOẠI MỚI (số căn)", 440),
             ("FCU, ống cấp / hồi", 132), ("Gió thải toilet", 132), ("Gió tươi", 132), ("Nước lạnh, nước ngưng", 132), ("Nắp thăm A/P (chưa ghi cỡ)", 160),
             ("Cấp nước", 136), ("Thoát nước", 136), ("Đầu phun mỗi căn, 7/26 → 11/26", 118), ("Đèn mỗi căn", 66), ("Tủ điện", 58), ("Công tắc, ổ cắm trong căn", 90)]
    heads.append(("Loại mới còn thiếu hình", W - 2 * M - sum(w for _, w in heads)))
    rows = []
    for r in split:
        vs = by.get(r[1][0] if isinstance(r[1], tuple) else r[1], [])
        if not vs:
            rows.append(list(r) + [""] * (len(heads) - len(r)))
            continue
        wat = lambda k: mark([word(vs, i, lambda v, i: ds.FULL if v["water"][k][i] else ds.NONE) for i in range(3)])
        hs = [n for v in vs if v["heads"] for side in v["heads"] for n in side]
        lights = {_span(v["light"], most="đèn") for v in vs} - {"chưa tách"}
        miss = [f"{n}: {', '.join(c)}" for n, c in (("nước", [k for k, v in codes.items() if v in vs and not v["water"]["cap_nuoc"][2]]), ("HVAC", [k for k, v in codes.items() if v in vs and not v["hvac"][2]])) if c]
        t = f"{min(hs)}" + (f"–{max(hs)}" if max(hs) > min(hs) else "") if hs else ""
        rows.append(list(r) + [cell(vs, "fcu", "ong_cap_hoi"), cell(vs, "gio_thai", strict=True), cell(vs, "gio_tuoi"), cell(vs, "nuoc_lanh", "nuoc_ngung"), cell(vs, "nap_tham"),
                               wat("cap_nuoc"), wat("thoat_nuoc"), f"{t} → {t}" if hs else "chưa tách", " / ".join(sorted(lights)) or "chưa tách", vs[0]["board"], ("Chưa vẽ", True, TEXT[ds.NONE], FILL[ds.NONE]), (" · ".join(miss) or "—", bool(miss), lb.BAD if miss else lb.DIM)])
    y = _grid(pg, M, y, heads, rows, 10)
    lb._put(pg, M, y + 16, "Cũ = các tờ trong bộ cũ, gồm tờ điển hình 13/11/2025 và bản 30/7/2026 · Mới = bộ 30/11/2026. “Không vẽ” = tờ căn điển hình không có tuyến đó. Màu nền theo bộ mới: xanh = có, tím nhạt = một phần, đỏ = không vẽ. Gió thải tính là không vẽ khi chỉ còn ô miệng hút. Chi tiết 36 loại ở trang 3, từng tầng ở trang 4.", 10, False, lb.DIM)
    return y + 16


def build(job_dir, workers: int = 5, codes=None) -> tuple:
    """-> (tài liệu các trang bảng, tài liệu các trang layout) để layoutboard ghép."""
    job = Path(job_dir)
    d, codes = ds._load(job / "tinh_trang.json"), codes or by_code(job)
    a, b = pymupdf.open(), pymupdf.open()
    summary_page(a, d, codes)
    types_page(a, codes)
    floors_page(a, d)
    todo = [("loai", o, job) for o in dict.fromkeys(v["orig"] for v in codes.values())] + [("tang", f, job) for f in floor_pages(None, job, d)]
    with parallel.pool(workers) as ex:
        for part in ex.map(_part, todo):
            b.insert_pdf(pymupdf.open("pdf", part))
    return a, b
