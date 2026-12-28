# -*- coding: utf-8 -*-
"""KHỐI LƯỢNG SƠ BỘ — lớp TÍCH HỢP: động cơ đo là opentakeoff (PDF) và maiyulao-cad (DWG), hệ lấy từ bản vẽ và bảng hệ BOQ.

Chuỗi xử lý (tất định, không mô hình đoán):
  1. TỈ LỆ thật   = số kích thước ghi trên bản vẽ / độ dài đường kích thước, bỏ phiếu về tỉ lệ chuẩn. Khung tên hay ghi sai
                    (PRJ P-10124 ghi 1/100, khung nhìn DWG là 1/125) nên chỉ dùng khi không đủ phiếu, và gắn cờ.
  2. ĐO           engines.pdf_networks: opentakeoff gom nét cùng bút thành mạng tuyến, nối khe nét đứt. Nhớ đệm theo SHA.
                    run_pieces làm sạch: bỏ cung tròn, nối khe lặp đều còn sót, bỏ nét chồng.
  3. HỆ của layer = nhãn ống gần nhất của từng đoạn bỏ phiếu mã hệ; mã đọc nghĩa từ bản vẽ (systems.pipe_dictionary).
                    Không đủ phiếu thì tra bảng hệ BOQ (MepfSettings.json) TRONG gói thầu của bộ môn; vẫn không có -> "chưa xếp hệ".
  4. CỠ của đoạn  = nhãn chọn ống trước: mỗi nhãn thuộc về ống nằm sát nó nhất (OWN_R), ống thẳng có nhãn riêng thì lấy nhãn của mình;
                    ống không có nhãn riêng mới lấy nhãn cùng loại, cùng hệ gần nhất trong SIZE_R; không có -> "chưa gắn cỡ".
  5. TUYẾN        takeoffview.save_runs giữ hình học từng tuyến (tuyen/*.json) để tô và tích chọn trên bản vẽ.
  6. XUẤT         quantity.json (theo tờ, theo hệ, cũ | mới) và boq_so_bo.json (dòng BoqRowDto cho công cụ BOQ).

Giới hạn, luôn in kèm số: chỉ tuyến NẰM NGANG trên mặt bằng, không ống đứng; một tờ điển hình tính cho MỘT tầng (cột levels).
Ống gió và thang máng vẽ hai mép: twoedge ghép hai mép thành đường tim, cỡ lấy ở nhãn có kích thước TRÙNG bề rộng đo được, không có nhãn
trùng thì ghi "rộng N" theo số đo. Nét lẻ (co, tê, côn, đầu bịt, ký hiệu) không cộng, số mét nét lẻ nằm ở sheets[..].le_m.
  7. PHỤ KIỆN     fittings.of_sheet: co, tê, côn, chữ thập suy từ các nút của chính mạng tuyến ở bước 5 (không đo lại nét); ống mềm, bảo ôn,
                    ống đứng, nhân số tầng theo khoá `fittings` của profile. Ra quantity.json › fittings, dòng BOQ (PIPE | DUCT | CABLE TRAY FITTING).
  8. KÝ HIỆU      symbols.of_sheet (KL-09): thiết bị vệ sinh, van không ghi mã đếm theo HÌNH bằng lõi nhận diện của electrical; vào cùng danh sách `dem`.
  9. CỤM CHÍNH    KL-10: đoạn đo và điểm đếm nằm ngoài cụm vẽ chính (mẫu nét, ký hiệu mẫu trong bảng chú thích của bản thiết kế) không cộng vào mét và
                    số cái, nhưng vẫn ghi trong tuyen/<bộ>/<khoá>.json với cờ `ngoai_cum` để truy được. Luật cụm chính là mep_shop.main_cluster (import).
"""
from __future__ import annotations

import json
import math
import os
import re
import time
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor

from . import parallel
from functools import lru_cache
from itertools import repeat
from pathlib import Path

from . import engines, fittings, symbols
from .config import PROFILE_DIR

K_MM = engines.PT_MM
OWN_R = 22.0                         # pt — nhãn sát ống từng này là nhãn của chính ống đó
CUT_PT = 40.0                        # pt — ống dài cắt khúc để mỗi khúc lấy nhãn gần mình; ống đổi cỡ giữa chừng vẫn đúng
RUN_GAP = 6.0                        # pt — ống bị phụ kiện hay chữ ngắt quãng ngắn thế này vẫn là một ống thẳng
SIZE_R = 140.0                       # pt — nhãn cỡ xa hơn nữa thì không gán cho đoạn
UNSIZED = "chưa gắn cỡ"
NO_SYSTEM = "chưa xếp hệ"
STD_SCALES = (20, 25, 50, 75, 100, 125, 150, 200, 250, 300, 400, 500)
MIN_SCALE_VOTES = 3
LONG_DIM_MM = 5000                   # khoảng cách trục: hai số nhất trí là đủ khi tờ chỉ có vài kích thước (PRJ P-10123.1)
VOTE_SHARE = 0.6                     # một mã hệ phải chiếm từng này số mét đã bỏ phiếu mới được đặt tên cho layer
VOTE_MIN_PT = 200.0
MENU = {"ong": 9, "ong_gio": 3, "thang_mang": 1}           # BoqMenuCatalog.cs: 9 PIPE · 3 DUCT · 1 CABLE TRAY
SHEET = {"ong": "PIPE", "ong_gio": "DUCT", "thang_mang": "CABLE TRAY"}
MEPF_SETTINGS = Path(os.environ.get("LPSPEC_MEPF_SETTINGS", os.path.expandvars(r"%APPDATA%\LPOpenBIM\MepfSettings.json")))
BOQ_COPY = PROFILE_DIR / "he-boq.json"               # bản trích chỉ gồm bảng hệ, đi theo gói cài khi máy không có công cụ BOQ
_FAMILY_CLS = {"pipeSystems": "ong", "ductSystems": "ong_gio", "cableTraySystems": "thang_mang", "ladderSystems": "thang_mang"}
_SCALE = re.compile(r"\b1\s*[:/]\s*(\d{1,4})\b")
_NUM = re.compile(r"^\d{3,5}$")


# ------------------------------------------------------------------ tỉ lệ

def scale_of(text: str) -> int | None:
    m = _SCALE.search(text or "")
    return int(m.group(1)) if m and 1 <= int(m.group(1)) <= 2000 else None


def vote_scale(numbers: list, horiz: list, vert: list) -> Counter:
    """numbers = [(giá trị mm, tâm x, tâm y)], horiz = [(x0, x1, y)], vert = [(y0, y1, x)] ở điểm PDF.
    Đường kích thước thường kéo quá chân gióng một chút nên tỉ lệ đo được hụt tới 5 %; nhận khoảng -5 % … +1 %."""
    votes: Counter = Counter()
    for v, cx, cy in numbers:
        for lines, along, across in ((horiz, cx, cy), (vert, cy, cx)):
            for lo, hi, pos in lines:
                if abs((lo + hi) / 2 - along) <= 3 and abs(pos - across) <= 12:
                    s = v / ((hi - lo) * K_MM)
                    for n in STD_SCALES:
                        if -0.05 <= (s - n) / n <= 0.01:
                            votes[n] += 1
    return votes


def scale_winner(votes: Counter, long_votes: Counter) -> int | None:
    """Đủ 3 phiếu và áp đảo 70 %; hoặc mọi phiếu nhất trí và có ít nhất 2 phiếu từ kích thước dài. Không thì None."""
    if not votes:
        return None
    scale, n = votes.most_common(1)[0]
    if n >= MIN_SCALE_VOTES and n >= 0.7 * sum(votes.values()):
        return scale
    return scale if len(votes) == 1 and long_votes[scale] >= 2 else None


def true_scale(pdf: Path, items: list, title_scale: int | None) -> dict:
    """{"scale", "source": kich_thuoc | khung_ten | "", "votes", "title"}. Tỉ lệ đo thắng khung tên khi đủ phiếu và áp đảo."""
    import pymupdf
    nums = [(int(t), (i[1] + i[3]) / 2, (i[2] + i[4]) / 2) for i in items for t in [str(i[0]).strip()] if _NUM.match(t) and int(t) >= 500]
    horiz, vert = [], []
    if nums:
        with pymupdf.open(pdf) as doc:
            pg = doc[0]
            if pg.rotation:
                pg.remove_rotation()
            for d in pg.get_drawings():
                if "DIM" not in (d.get("layer") or "").upper():
                    continue
                for it in d["items"]:
                    if it[0] != "l":
                        continue
                    a, b = it[1], it[2]
                    if abs(a.y - b.y) < 0.2 and abs(a.x - b.x) > 5:
                        horiz.append((min(a.x, b.x), max(a.x, b.x), a.y))
                    elif abs(a.x - b.x) < 0.2 and abs(a.y - b.y) > 5:
                        vert.append((min(a.y, b.y), max(a.y, b.y), a.x))
    votes = vote_scale(nums, horiz, vert)
    winner = scale_winner(votes, vote_scale([n for n in nums if n[0] >= LONG_DIM_MM], horiz, vert))
    if winner:
        return {"scale": winner, "source": "kich_thuoc", "votes": dict(votes), "title": title_scale}
    return {"scale": title_scale, "source": "khung_ten" if title_scale else "", "votes": dict(votes), "title": title_scale}


# ------------------------------------------------------------------ layer -> hệ

def base_layer(layer: str) -> str:
    """Tên layer gốc, bỏ tiền tố xref: 'ME-FPL|MEP-M-S-DUCT-50' và 'LMR$0$MEP-H-N-FITNG' -> phần cuối."""
    return re.split(r"\||\$\d+\$", layer)[-1].strip()


def is_candidate(layer: str, cfg: dict) -> bool:
    b = base_layer(layer)
    return bool(re.search(cfg["candidate"], b, re.I)) and not re.search(cfg["exclude"], b, re.I)


@lru_cache(maxsize=4)
def mepf_settings() -> Path:
    return MEPF_SETTINGS if MEPF_SETTINGS.is_file() else BOQ_COPY


@lru_cache(maxsize=4)
def boq_table(path: str = "") -> tuple:
    """Bảng hệ của công cụ BOQ, CHỈ ĐỌC: ((từ khoá, loại, mã hệ, tên hệ Revit, mô tả, vật liệu, gói thầu), …), từ khoá dài trước."""
    p = Path(path) if path else mepf_settings()
    if not p.is_file():
        return ()
    data = json.loads(p.read_text(encoding="utf-8-sig"))
    rows = []
    for fam, cls in _FAMILY_CLS.items():
        for r in data.get(fam) or []:
            for k in (r.get("layerKeywordsText") or "").split(","):
                if k.strip():
                    rows.append((k.strip().upper(), cls, r.get("systemAbbrev") or "", r.get("revitSystemName") or "",
                                 r.get("descriptionVi") or "", r.get("material") or "", r.get("tenderPackage") or ""))
    return tuple(sorted(rows, key=lambda t: -len(t[0])))


def boq_system(layer: str, group: str, cfg: dict, table: tuple) -> dict | None:
    """Tra bảng BOQ như MepfSettingsReader.ClassifyPipeLayer (từ khoá dài nhất thắng, neo đầu từ), nhưng chỉ trong gói thầu của
    bộ môn: không giới hạn thì `MEP-E-CS-TRAY` trúng từ khoá `E-` của Exhaust Air."""
    def flat(s: str) -> str:                                      # `CHILLED R-25`, `CHILLED_R-25` và từ khoá `CHILLED-R` là một
        return re.sub(r"[\s_]+", "-", s)

    packs, b = cfg["tender_by_group"].get(group) or [], flat(base_layer(layer).upper())
    for kw, cls, abbrev, name, desc, material, pack in table:
        if pack in packs and re.search(r"\b" + re.escape(flat(kw)), b):
            return {"cls": cls, "abbrev": abbrev, "revit": name, "desc": desc, "material": material, "pack": pack, "keyword": kw}
    return None


def layer_class(layer: str, cfg: dict) -> str:
    """Loại tuyến theo tên layer: ong | ong_gio | thang_mang. Không trúng mẫu nào thì là ống."""
    b = base_layer(layer)
    return next((cls for cls, rx in cfg["class_patterns"].items() if re.search(rx, b, re.I)), "ong")


def decide_layer(votes: dict, table_hit: dict | None, layer: str = "") -> dict:
    """votes = {mã hệ: pt}. Mã nhiều phiếu nhất mà trùng đuôi tên layer (`HWATR-50HWR` ↔ HWR) thì nhận luôn, không cần 60 %.
     Trả {"code", "source": nhan_ban_ve | bang_he_boq | "", "share", "voted_pt"}."""
    total = sum(votes.values())
    if total >= VOTE_MIN_PT:
        code, pt = max(votes.items(), key=lambda kv: (kv[1], kv[0]))
        if pt / total >= VOTE_SHARE or re.search(r"-\d+" + re.escape(code) + "$", layer, re.I):
            return {"code": code, "source": "nhan_ban_ve", "share": round(pt / total, 2), "voted_pt": round(total)}
    if table_hit:
        return {"code": table_hit["abbrev"].split(",")[0].strip(), "source": "bang_he_boq", "share": None, "voted_pt": round(total)}
    return {"code": "", "source": "", "share": None, "voted_pt": round(total)}


# ------------------------------------------------------------------ gán cỡ

def assign_nearest(points: list, labels: list, radius: float) -> list:
    """points, labels = [(x, y)] -> chỉ số nhãn gần nhất trong bán kính, -1 nếu không có. Hoà thì lấy chỉ số nhỏ."""
    import numpy as np
    out = [-1] * len(points)
    if not points or not labels:
        return out
    P, L = np.asarray(points, dtype=np.float64), np.asarray(labels, dtype=np.float64)
    for s in range(0, len(P), 4096):
        d2 = ((P[s:s + 4096, None, :] - L[None, :, :]) ** 2).sum(axis=2)
        j = d2.argmin(axis=1)
        for n in np.nonzero(d2[np.arange(len(j)), j] <= radius * radius)[0]:
            out[s + int(n)] = int(j[n])
    return out


def labels_of_pipes(pieces: list, labels: list, radius: float, allowed=None) -> list:
    """Chỉ số nhãn của từng khúc ống, -1 nếu không có. `allowed(layer, nhãn)` = nhãn có được dùng cho layer đó không.

    Lấy nhãn gần trung điểm thì ống dài mất nhãn, còn ống sát nhãn của ống bên cạnh thì nhận nhầm. Chấm trên 15 tờ chữa cháy PRJ
    (tên layer ghi cỡ): theo trung điểm đúng 91,8 % số mét, nhãn chọn ống trước đúng 97,1 %."""
    import numpy as np
    from .takeoffview import collinear
    out, by_layer, by_run = [-1] * len(pieces), defaultdict(list), {}
    if not pieces or not labels:
        return out
    for i, p in enumerate(pieces):
        by_layer[p[0]].append(i)
    ok = {lay: [n for n, la in enumerate(labels) if allowed is None or allowed(lay, la)] for lay in by_layer}
    for lay, ids in by_layer.items():
        for g in collinear([pieces[i][5] for i in ids], RUN_GAP):
            by_run.update({ids[k]: (lay, g[0]) for k in g})
    S = np.asarray([p[5] for p in pieces], dtype=float)
    a, d = S[:, :2], S[:, 2:] - S[:, :2]
    dd, lays = np.maximum((d ** 2).sum(1), 1e-9), list(by_layer)
    at = {lay: k for k, lay in enumerate(lays)}
    layer, usable = np.asarray([at[p[0]] for p in pieces]), np.zeros((len(labels), len(lays)), dtype=bool)
    for lay, ns in ok.items():
        usable[ns, at[lay]] = True
    own = defaultdict(list)
    for n, la in enumerate(labels):
        pt = np.asarray(la[:2], dtype=float)
        t = np.clip(((pt - a) * d).sum(1) / dd, 0, 1)
        r2 = ((a + d * t[:, None] - pt) ** 2).sum(1)
        r2[~usable[n][layer]] = np.inf
        i = int(r2.argmin())
        if r2[i] <= OWN_R ** 2:
            own[by_run[i]].append(n)
    for lay, ids in by_layer.items():
        near = assign_nearest([pieces[i][2:4] for i in ids], [labels[n][:2] for n in ok[lay]], radius)
        for i, j in zip(ids, near):
            mine = own.get(by_run[i])
            out[i] = min(mine, key=lambda n: (labels[n][0] - pieces[i][2]) ** 2 + (labels[n][1] - pieces[i][3]) ** 2) if mine else ok[lay][j] if j >= 0 else -1
    return out


def size_labels(items: list, limit_x: float) -> list:
    """Nhãn cỡ trên tờ: (x, y, loại, cỡ, mã hệ)."""
    from . import equipment, systems
    out = []
    for i in items:
        cx, cy = (i[1] + i[3]) / 2, (i[2] + i[4]) / 2
        t = equipment._txt(i)
        if cx >= limit_x or len(t) > 120:
            continue
        if m := systems._PIPE_SYS.search(t):
            out.append((cx, cy, "ong", f"DN{m.group(1)}", m.group(2)))
        elif m := systems._PIPE_PRE.search(t):
            out.append((cx, cy, "ong", f"DN{m.group(2)}", m.group(1)))
        elif m := systems._REFRIG.match(t):
            out.append((cx, cy, "ong", f"Ø{m.group(1)}/{m.group(2)}", ""))
        elif m := systems._PIPE_BARE.match(t):
            out.append((cx, cy, "ong", f"DN{m.group(1)}", ""))
        elif m := systems._DUCT.match(t):
            out.append((cx, cy, "ong_gio", f"{m.group(1)}x{m.group(2)}", ""))
        elif m := systems._TRAY.search(t):
            out.append((cx, cy, "thang_mang", f"W{m.group(2)}xH{m.group(3)}", ""))
    return out


# ------------------------------------------------------------------ một tờ

@lru_cache(maxsize=1)
def _equipment_profile() -> dict:
    from . import equipment
    return equipment.load_profile()


def measure_sheet(task: dict, cfg: dict) -> dict:
    """Tỉ lệ, nhãn và mạng tuyến của một tờ. Lỗi trả {"error"}, không đoán thay."""
    from . import counts, equipment, extract
    pdf = Path(task["pdf"])
    base = {"key": task["key"], "side": task["side"], "group": task["group"], "error": ""}
    try:
        items_all = extract.read_pdf(pdf, sha=task["sha"])["pages"][0]["items"]
        sc = true_scale(pdf, items_all, task["title_scale"])
        layers = [la for la in engines.pdf_layers(pdf) if is_candidate(la, cfg)]
        nets, two = [], []
        pipes = [la for la in layers if layer_class(base_layer(la), cfg) == "ong"]
        if sc["scale"] and len(pipes) < len(layers):
            two = edge_pieces(pdf, cfg, task["limit_x"])
        if pipes and sc["scale"]:
            r = engines.pdf_networks(pdf, pipes, sha=task["sha"])
            if r.get("error"):
                return {**base, "error": r["error"]}
            if r.get("truncated"):
                return {**base, "error": "tờ có quá nhiều nét, động cơ đo đã cắt bớt nên số mét sẽ thiếu"}
            nets = next(iter(r["runs"].values()))["networks"]
        items = [i for i in items_all if i[5] != extract.SRC_XREF]
        one = run_pieces(nets, task["limit_x"])
        heads = counts.heads_of(pdf, [p[4] for p in one], task["limit_x"]) if task["group"] == "Chữa cháy" and one else []
        # KL-09: ký hiệu đếm theo hình (thiết bị vệ sinh, van không ghi mã) đi cùng danh sách `dem`; bảng ký hiệu của bộ môn đọc một lần ở run()
        shapes = symbols.of_sheet(pdf, items, task["group"], sc["scale"], task["limit_x"], [p[4] for p in one], symbols.settings({"quantity": cfg}), task.get("legend"))
        return {**base, "scale": sc, "dem": counts.of_sheet(heads, equipment.read_sheet(items, _equipment_profile(), task["limit_x"]))
                + counts.labels_of(items, cfg.get("count_labels", []), task["group"], task["limit_x"]) + shapes, "labels": size_labels(items, task["limit_x"]), "limit_x": task["limit_x"], "n_layers": len(layers),
                "pieces": one + two}
    except Exception as exc:
        return {**base, "error": f"{type(exc).__name__}: {exc}"}


def edge_pieces(pdf: Path, cfg: dict, limit_x: float) -> list:
    """Như run_pieces, cho lớp ống gió và thang máng: nét GỐC của trang, chưa gộp hai mép. Cung tròn thật (Bezier) không lấy."""
    import pymupdf
    out = []
    with pymupdf.open(pdf) as doc:
        page = doc[0]
        turn = page.rotation_matrix if page.rotation else None
        for d in page.get_cdrawings():
            lay = base_layer(d.get("layer") or "")
            if not lay or d["type"] == "f" or not is_candidate(lay, cfg) or layer_class(lay, cfg) == "ong":
                continue
            for it in d["items"]:
                if it[0] == "l":
                    pts = [it[1], it[2]]
                elif it[0] == "re":
                    x0, y0, x1, y1 = it[1]
                    pts = [(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)]
                elif it[0] == "qu":
                    ul, ur, ll, lr = it[1]
                    pts = [ul, ur, lr, ll, ul]
                else:
                    continue
                if turn:
                    pts = [tuple(pymupdf.Point(p) * turn) for p in pts]
                for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
                    ln = math.hypot(x1 - x0, y1 - y0)
                    if ln >= 0.5 and (x0 + x1) / 2 < limit_x:
                        out.append((lay, (x0 + x1) / 2, (y0 + y1) / 2, ln, (x0, y0, x1, y1)))
    return out


def run_pieces(nets: list, limit_x: float) -> list:
    """[(layer gốc, x giữa, y giữa, dài pt, (x0, y0, x1, y1))] — mạng tuyến của opentakeoff sau ba bước làm sạch, mỗi bước có lỗi thật đứng sau
    (cong/gauntlet_khoi_luong.py G4 gỡ từng bước ra và phải thấy đỏ):
      bỏ CUNG TRÒN (khung nhãn), nối KHE NÉT ĐỨT lặp đều mà opentakeoff bỏ sót, bỏ nét CHỒNG để mỗi mét chỉ tính một lần.
    Không dùng cờ `why` (symbol, tag box, off the plan) của opentakeoff: cờ đó dành cho bản vẽ không có layer, ở đây layer đã lọc
    và nó loại nhầm ống thật (PRJ P-10129: hụt 13 %)."""
    by_layer = defaultdict(list)
    for n in nets:
        by_layer[base_layer(n["layer"])] += [p for p, curve in zip(n["pieces"], engines.curve_edges(n["pieces"])) if not curve]
    out = []
    for lay, ps in sorted(by_layer.items()):
        ps = [p for p in ps if (p[0] + p[2]) / 2 < limit_x]
        out += [(lay, (p[0] + p[2]) / 2, (p[1] + p[3]) / 2, p[4], tuple(p[:4])) for p in engines.drop_overlap(ps + engines.linetype_gaps(ps))]
    return out


def sheet_pieces(m: dict, cfg: dict) -> list:
    """[(layer gốc, loại, x, y, dài pt, (x0, y0, x1, y1))] của mọi đoạn được đo trên tờ."""
    cls = {la: layer_class(la, cfg) for la in {p[0] for p in m["pieces"]}}
    out = []
    for la, x, y, pt, (x0, y0, x1, y1) in m["pieces"]:
        n = math.ceil(pt / CUT_PT) if cls[la] == "ong" and pt > CUT_PT else 1
        for i in range(n):
            u, v = i / n, (i + 1) / n
            s = (x0 + (x1 - x0) * u, y0 + (y1 - y0) * u, x0 + (x1 - x0) * v, y0 + (y1 - y0) * v) if n > 1 else (x0, y0, x1, y1)
            out.append((la, cls[la], (s[0] + s[2]) / 2 if n > 1 else x, (s[1] + s[3]) / 2 if n > 1 else y, pt / n, s))
    return out


def votes_of_sheet(pieces: list, labels: list) -> dict:
    """{layer: {mã hệ: pt}} — mỗi khúc ống bỏ phiếu cho mã trên nhãn CÓ MÃ của nó (labels_of_pipes)."""
    coded = [la for la in labels if la[2] == "ong" and la[4]]
    pipes = [p for p in pieces if p[1] == "ong"]
    out: dict = defaultdict(lambda: defaultdict(float))
    for p, j in zip(pipes, labels_of_pipes(pipes, coded, SIZE_R / 2)):
        if j >= 0:
            out[p[0]][coded[j][4]] += p[4]
    return out


def size_pieces(m: dict, pieces: list, layer_info: dict, flow_of_code, size_rx: str = "") -> list:
    """[(layer, loại, cỡ, dài pt, (x0, y0, x1, y1))] — mỗi đoạn đo kèm cỡ. Bảng số và lớp tô trên bản vẽ cùng lấy từ đây.
    Ống gió, thang máng trả đường TIM; số mét nét lẻ của từng loại ghi vào m["le_m"]."""
    from . import twoedge
    out = []
    by_layer = defaultdict(list)
    for p in pieces:
        by_layer[p[0]].append(p)

    def allowed(lay: str, la: tuple) -> bool:
        """Nhãn có mã thuộc hệ khác thì không được đặt cỡ cho layer này. Mã mà hồ sơ dự án chưa khai vẫn dùng được cho layer đã bầu ra mã đó."""
        i = layer_info[(m["group"], lay)]
        return la[2] == i["cls"] and la[3].startswith("Ø") == i.get("gas", False) and (not la[4] or not i["flow"] or la[4] == i["code"] or flow_of_code(la[4], m["group"]) == i["flow"])

    pipes = [p for p in pieces if p[1] == "ong"]
    label_of = dict(zip(map(id, pipes), labels_of_pipes(pipes, m["labels"], SIZE_R, allowed)))
    for lay, ps in by_layer.items():
        cls = ps[0][1]
        usable = [la for la in m["labels"] if allowed(lay, la)]
        named = re.search(size_rx, lay, re.I) if size_rx else None                  # người vẽ tách layer theo cỡ: tên layer thắng nhãn lân cận
        if cls == "ong":
            found = [m["labels"][label_of[id(p)]][3] if label_of[id(p)] >= 0 else UNSIZED for p in ps]
        else:
            mm = K_MM * m["scale"]["scale"]
            c = twoedge.centerlines([p[5] for p in ps], [(la[0], la[1], la[3]) for la in usable], mm, cls)
            le = m.setdefault("le_m", {})
            le[cls] = round(le.get(cls, 0.0) + c["le"] * mm / 1000, 1)
            for r in c["runs"]:                                   # nhãn thang máng thường kéo ra xa bằng đường dóng: cả tờ chỉ một cỡ có bề rộng này thì là nó
                near = {la[3] for la in usable if twoedge.fits(r["w"], twoedge.dims(la[3])[0])} if cls == "thang_mang" and not r["size"] else ()
                r["size"] = r["size"] or (near.pop() if len(near) == 1 else "")
            out += [(lay, cls, r["size"] or f"rộng {round(r['w'] / 25) * 25}", math.dist(r["line"][:2], r["line"][2:]), r["line"]) for r in c["runs"]]
            continue
        out += [(lay, cls, f"DN{named.group(1)}" if named else z, p[4], p[5]) for p, z in zip(ps, found)]
    return out


def sheet_rows(m: dict, sized: list, layer_info: dict) -> list:
    """Dòng khối lượng của một tờ: [{key, side, group, layer, cls, code, flow, size, net_m, tim_m, n}]. Mọi loại đều là mét tim;
    `net_m` giữ lại cho chỗ đọc cũ, luôn bằng `tim_m`."""
    k = K_MM / 1000 * m["scale"]["scale"]
    agg: dict = defaultdict(lambda: [0.0, 0])
    for lay, cls, size, pt, _seg in sized:
        a = agg[(lay, cls, size)]
        a[0] += pt
        a[1] += 1
    rows = []
    for (lay, cls, size), (pt, n) in sorted(agg.items()):
        info = layer_info[(m["group"], lay)]
        rows.append({"key": m["key"], "side": m["side"], "group": m["group"], "layer": lay, "cls": cls, "code": info["code"],
                     "flow": info["flow"] or NO_SYSTEM, "size": size, "net_m": round(pt * k, 2),
                     "tim_m": round(pt * k, 2), "n": n})
    return rows


# ------------------------------------------------------------------ cụm vẽ chính (KL-10)

MAIN_CLUSTER_GROUPS = ("Chữa cháy", "Cấp thoát nước")           # nhóm tờ đã chứng minh phần ngoài cụm là bảng chú thích


def cluster_settings(prof: dict) -> dict:
    """Luật cụm chính dùng cho bước khối lượng: bật tắt ở `quantity.main_cluster.on`; ô lưới, ngưỡng giữ, trọng số ký hiệu lấy đúng khoá của `mep_shop`
    (cluster_cell_mm, cluster_keep, cluster_device_mm) để bản shop và bảng khối lượng cùng một vùng vẽ.
    Chỉ áp cho nhóm tờ kê ở `quantity.main_cluster.groups`. Đo 24/12/2026 trên hồ sơ cơ điện thật: tờ chữa cháy và cấp thoát nước thì phần ngoài cụm đúng là
    bảng chú thích; tờ điều hoà mất 30,5 m ống gas của một mặt bằng phụ vẽ cạnh mặt bằng chính, tờ điện mất một đoạn máng cáp 10,2 m ngay trong nhà (hệ thưa,
    cụm nhẹ hơn 10 % cụm nặng nhất). Hai nhóm đó vì vậy không áp."""
    from . import mep_shop
    q = (prof.get("quantity") or {}).get("main_cluster") or {}
    ms = {**mep_shop.DEFAULTS, **(prof.get("mep_shop") or {})}
    return {"on": bool(q.get("on", True)), "groups": list(q.get("groups", MAIN_CLUSTER_GROUPS)), "cell_mm": float(ms["cluster_cell_mm"]), "keep": float(ms["cluster_keep"]),
            "device_mm": float(ms["cluster_device_mm"])}


def main_cluster_flags(sized: list, dem: list, mm_pt: float, mcfg: dict) -> tuple[list, list]:
    """Cờ "thuộc cụm vẽ chính" cho từng đoạn đo (`sized`, theo size_pieces) và từng điểm đếm (`dem`), tính bằng mep_shop.main_cluster trên cùng một
    lưới: trọng số đoạn là mét, trọng số điểm đếm là cluster_device_mm × số cái. Tắt luật thì mọi thứ đều thuộc cụm chính."""
    from . import mep_shop
    n = len(sized)
    pts = [(it, p) for it in dem for p in it["pts"]]
    if not mcfg["on"] or not (n or pts):
        return [True] * n, [[True] * len(it["pts"]) for it in dem]
    items = [((s[0] + s[2]) / 2 * mm_pt, (s[1] + s[3]) / 2 * mm_pt, pt * mm_pt) for _la, _cls, _z, pt, s in sized]
    items += [(p[0] * mm_pt, p[1] * mm_pt, mcfg["device_mm"] * p[3]) for _it, p in pts]
    flags = mep_shop.main_cluster(items, mcfg["cell_mm"], mcfg["keep"])
    keep_d, k = [], n
    for it in dem:
        keep_d.append(flags[k:k + len(it["pts"])])
        k += len(it["pts"])
    return flags[:n], keep_d


# ------------------------------------------------------------------ dòng BOQ

def boq_row(r: dict, info: dict, sheet: dict, i: int) -> dict:
    """Một dòng BoqRowDto (camelCase, LP/Lib/Sync/BoqRowDto.cs). Không có uniqueId / elementIds: số đo từ bản vẽ, không từ mô hình."""
    boq = info.get("boq") or {}
    flags = ["sơ bộ từ PDF", f"tờ {r['key']}"]
    if sheet["scale_source"] != "kich_thuoc":
        flags.append("tỉ lệ theo khung tên, chưa kiểm")
    if r["size"] == UNSIZED:
        flags.append(UNSIZED)
    elif r["size"].startswith("rộng"):
        flags.append("bề rộng đo trên hình, bản vẽ không ghi cỡ khớp")
    return {"rowIndex": i, "codeMain": r["code"], "codeFloor": sheet["levels"], "codeSize": "" if r["size"] == UNSIZED else r["size"],
            "description": boq.get("desc") or r["flow"], "typeOfItem": SHEET[r.get("cls", "ong")], "lenPlanM": r["tim_m"], "lenM": r["tim_m"],
            "quantity": r["tim_m"], "layer": r["layer"], "remark": " · ".join(flags), "elementIds": []}


# ------------------------------------------------------------------ cả job

def plan_tasks(job_dir: Path, pairs: list, meta: dict, only=None) -> tuple[list, Counter]:
    tasks, skipped = [], Counter()
    for p in pairs:
        if only and p["key"] not in only:
            continue
        for side in ("old", "new"):
            row = p.get(side)
            if not row or row.get("plot_error") or p["group"] == "Kiến trúc":
                continue
            if p["kind"] != "mat_bang":
                skipped["không phải mặt bằng"] += 1
                continue
            tasks.append({"key": p["key"], "side": side, "group": p["group"], "pdf": str(Path(meta[side]) / row["rel"]), "sha": row["sha256"],
                          "limit_x": row.get("strip_x0") or 1e9, "title_scale": scale_of(row.get("scale", ""))})
    return tasks, skipped


def layer_table(measured: list, pieces: list, cfg: dict, flows: dict, table: tuple, flow_of_code) -> dict:
    """{(bộ môn, layer): {code, source, share, voted_pt, flow, cls, boq, conflict, votes}} — quyết định hệ cho từng layer, cả job một lần."""
    from . import systems
    votes: dict = defaultdict(lambda: defaultdict(float))
    seen = set()
    for m, ps in zip(measured, pieces):
        seen |= {(m["group"], p[0]) for p in ps}
        for lay, v in votes_of_sheet(ps, m["labels"]).items():
            for code, pt in v.items():
                votes[(m["group"], lay)][code] += pt
    info = {}
    for group, lay in sorted(seen):
        v, cls, hit = votes.get((group, lay), {}), layer_class(lay, cfg), boq_system(lay, group, cfg, table)
        d = decide_layer(v if cls == "ong" else {}, hit, lay)
        boq_flow = ""
        if hit:
            boq_flow = "Chữa cháy" if group == "Chữa cháy" else systems.flow_of_description(f"{hit['revit']} {hit['desc']}".upper(), flows)
        flow = flow_of_code(d["code"], group) if d["source"] == "nhan_ban_ve" else ""
        if not flow and cls == "ong":
            flow = boq_flow
        elif cls != "ong":
            flow = (flows["duct_by_group"] if cls == "ong_gio" else flows["containment_by_group"]).get(group, "")
        info[(group, lay)] = {**d, "flow": flow, "cls": cls, "boq": hit, "gas": bool(flow) and flow == flows.get("refrigerant_flow"),
                              "conflict": bool(d["source"] == "nhan_ban_ve" and boq_flow and boq_flow != flow),
                              "votes": {c: round(x) for c, x in sorted(v.items(), key=lambda kv: -kv[1])[:5]}}
    return info


def totals(rows: list, sheets: dict) -> list:
    """Tổng theo (luồng, loại, cỡ): cột paired_* chỉ gồm tờ đo được ở CẢ HAI bộ, để so ngang hàng."""
    both = set(sheets["old"]) & set(sheets["new"])
    agg: dict = defaultdict(lambda: {"old": 0.0, "new": 0.0, "paired_old": 0.0, "paired_new": 0.0})
    for r in rows:
        a = agg[(r["flow"], r["cls"], r["size"])]
        a[r["side"]] += r["net_m"]
        if r["key"] in both:
            a[f"paired_{r['side']}"] += r["net_m"]
    return [{"flow": f, "cls": c, "size": s, **{k: round(v, 1) for k, v in a.items()}} for (f, c, s), a in sorted(agg.items())]


def run(job_dir: Path, only=None, workers: int = 6, log=None) -> dict:
    """Dựng <job>/quantity.json và <job>/boq_so_bo.json. Tờ hỏng ghi vào `errors`, không làm hỏng cả lượt.
    Có `only`: ghi quantity-rieng.json và boq_so_bo-rieng.json, giữ nguyên số và tuyến của cả hồ sơ."""
    from . import counts, equipment, systems, takeoffview
    job_dir, t0, tail = Path(job_dir), time.perf_counter(), "-rieng" if only else ""
    prof = equipment.load_profile()
    cfg, flows, table = prof["quantity"], prof["system_flows"], boq_table()
    meta = json.loads((job_dir / "job.json").read_text(encoding="utf-8"))
    pairs = json.loads((job_dir / "pairs.json").read_text(encoding="utf-8"))["pairs"]
    by_key = {p["key"]: p for p in pairs}
    tasks, skipped = plan_tasks(job_dir, pairs, meta, only)
    # KL-09: bảng ký hiệu của từng bộ môn đọc một lần ở đây, gửi theo từng tờ; tờ không có bảng thì nhóm hình ghi "chưa có tên"
    scfg = symbols.settings(prof)
    legends = {g: symbols.legend_rows(job_dir, pairs, meta, g, prof["electrical"]) for g in sorted({t["group"] for t in tasks}) if symbols.families_for(scfg, g)}
    for t in tasks:
        t["legend"] = legends.get(t["group"])
    mcfg = cluster_settings(prof)

    measured, errors, heavy = [], [], []

    def take(m: dict) -> None:
        if m["error"]:
            errors.append({k: m[k] for k in ("key", "side", "error")})
        elif not m["scale"]["scale"]:
            skipped["không có tỉ lệ"] += 1
        else:
            measured.append(m)

    # tiến trình riêng, không phải luồng: phần làm sạch nét là Python thuần và PyMuPDF không an toàn đa luồng
    with parallel.pool(max(1, min(workers, len(tasks) or 1))) as ex:
        for done, m in enumerate(ex.map(measure_sheet, tasks, repeat(cfg)), 1):
            if m["error"].startswith("MemoryError"):
                heavy.append(tasks[done - 1])
            else:
                take(m)
            if log and done % 20 == 0:
                log(f"khối lượng: {done}/{len(tasks)} tờ, {len(errors)} lỗi, {time.perf_counter() - t0:.0f} s")

    for t in heavy:                                              # tờ hết bộ nhớ khi chạy chung: đo lại một mình trong tiến trình mới
        with parallel.pool(1) as ex:
            take(ex.submit(measure_sheet, t, cfg).result())

    dictionary = systems.pipe_dictionary(job_dir, pairs, meta, flows)

    @lru_cache(maxsize=None)
    def flow_of_code(code: str, group: str) -> str:
        return systems.resolve_code(code, group, dictionary, flows.get("pipe_system") or {})[0]

    pieces = [sheet_pieces(m, cfg) for m in measured]
    info = layer_table(measured, pieces, cfg, flows, table, flow_of_code)
    rows, sheets, fcfg, per_sheet = [], {"old": {}, "new": {}}, fittings.settings(prof), []
    for m, ps in zip(measured, pieces):
        sized = size_pieces(m, ps, info, flow_of_code, cfg.get("size_from_layer", ""))
        k_m, mm_pt = K_MM / 1000 * m["scale"]["scale"], K_MM * m["scale"]["scale"]
        # KL-10: mẫu nét và ký hiệu mẫu trong bảng chú thích của bản thiết kế nằm ngoài cụm vẽ chính: không cộng, vẫn ghi để truy được
        keep_s, keep_d = main_cluster_flags(sized, m.get("dem", []), mm_pt, {**mcfg, "on": mcfg["on"] and m["group"] in mcfg["groups"]})
        sized_in = [s for s, k in zip(sized, keep_s) if k]
        sized_out = [s for s, k in zip(sized, keep_s) if not k]
        m["dem"] = counts.split_outside(m.get("dem", []), keep_d)
        rows += sheet_rows(m, sized_in, info)
        # phụ kiện, ống mềm, bảo ôn, ống đứng suy từ chính các tuyến sẽ tô lên trang; không đo lại nét nên mét tim không đổi
        runs = takeoffview.runs_of(sized_in, info, m["group"], k_m)
        outside = takeoffview.runs_of(sized_out, info, m["group"], k_m)
        for r in outside:                                          # xếp sau các tuyến được cộng: chỉ số tuyến của phụ kiện không đổi; mạng riêng để bấm đúp không lan sang
            r["ngoai_cum"], r["net"] = True, r["net"] + 10 ** 7
        pk = fittings.of_sheet(runs, m["key"], m["side"], m["group"], m["dem"], by_key[m["key"]].get("levels", ""), fcfg, mm_pt)
        per_sheet.append(pk)
        if not only:
            takeoffview.save_runs(job_dir, m, sized, info, runs=runs + outside, phu_kien=pk)
        sc = m["scale"]
        sheets[m["side"]][m["key"]] = {"scale": sc["scale"], "scale_source": sc["source"], "scale_title": sc["title"], "votes": sc["votes"],
                                       "levels": by_key[m["key"]].get("levels", ""), "status": by_key[m["key"]]["status"],
                                       "n_labels": len(m["labels"]), "n_layers": m["n_layers"], "le_m": m.get("le_m", {}),
                                       "ngoai_cum": {"m": round(sum(s[3] for s in sized_out) * k_m, 2), "n_doan": len(sized_out),
                                                     "n_dem": sum(len(it.get("ngoai_cum") or []) for it in m["dem"])}}
    if not only:
        takeoffview.drop_stale(job_dir, sheets)
    mismatch = [{"key": k, "side": s, "title": v["scale_title"], "measured": v["scale"], "votes": v["votes"]} for s in sheets
                for k, v in sorted(sheets[s].items()) if v["scale_source"] == "kich_thuoc" and v["scale_title"] not in (None, v["scale"])]
    out = {"schema": 3, "engine": {"pdf": "opentakeoff", "commit": engines.OPENTAKEOFF_COMMIT}, "boq_table": bool(table),
           "params": {"size_radius_pt": SIZE_R, "vote_share": VOTE_SHARE, "main_cluster": mcfg}, "n_sheets": {s: len(v) for s, v in sheets.items()},
           # KL-10: phần nằm ngoài cụm vẽ chính đã bị loại khỏi tổng, cộng lại ở đây để đối chiếu; chi tiết từng tờ ở sheets[..].ngoai_cum
           "ngoai_cum": {s: {"m": round(sum(v["ngoai_cum"]["m"] for v in sheets[s].values()), 2), "n_dem": sum(v["ngoai_cum"]["n_dem"] for v in sheets[s].values())} for s in sheets},
           # KL-09: bảng ký hiệu đã đọc cho từng bộ môn (số dòng, lỗi); tên nhóm hình lấy từ đây
           "symbols_legend": {g: {"sheet": v["sheet"], "side": v["side"], "n_rows": len(v["rows"]), "error": v["error"]} for g, v in legends.items()},
           "skipped": dict(skipped), "errors": errors, "sheets": sheets, "rows": rows, "totals": totals(rows, sheets), "counts": counts.totals(measured), "scale_mismatch": mismatch,
           "layers": [{"group": g, "layer": la, **{k: v for k, v in i.items() if k != "boq"}, "boq": (i["boq"] or {}).get("revit", "")}
                      for (g, la), i in info.items()],
           # khoá mới (KL-07): tổng phụ kiện, ống mềm, bảo ôn, ống đứng; chi tiết từng cái nằm ở tuyen/<bộ>/<khoá>.json › phu_kien (có toạ độ và tuyến liên quan)
           "fittings": fittings.totals(per_sheet, sheets), "fittings_params": {k: fcfg[k] for k in ("node_pt", "gap_pt", "straight_deg", "elbow_tol_deg", "short_mm")},
           "fittings_sheets": {s: {pk["key"]: {**pk["by_kind"], "ống mềm": len(pk["flex"]["items"]), "tầng": pk["floors"]["n"]} for pk in per_sheet if pk["side"] == s} for s in ("old", "new")},
           **({"fittings_items": per_sheet} if only else {}),
           "seconds": round(time.perf_counter() - t0, 1)}
    (job_dir / f"quantity{tail}.json").write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")

    usable = [r for r in rows if r["tim_m"] and r["flow"] != NO_SYSTEM]
    commits = {}
    for s, name in (("old", "cũ"), ("new", "mới")):
        side_rows = [r for r in usable if r["side"] == s]
        body = [boq_row(r, info[(r["group"], r["layer"])], sheets[s][r["key"]], i) for i, r in enumerate(side_rows, 1)] + counts.boq_rows(measured, s, sheets[s], len(side_rows) + 1)
        commits[s] = {"sourceApp": "lp-spec-qltk", "message": f"Khối lượng sơ bộ từ PDF, bộ {name}",
                      "rows": body + fittings.boq_rows(per_sheet, s, sheets[s], len(body) + 1)}
    (job_dir / f"boq_so_bo{tail}.json").write_text(json.dumps(
        {"contract": "BoqCommitDto.rows = BoqRowDto (LP/Lib/Sync)", "menuIndex": {**{SHEET[c]: n for c, n in MENU.items()}, **counts.MENU, **fittings.MENU},
         "note": "Không có elementIds nên KHÔNG đưa vào /v1/boq/takeoff/reconcile (bắt buộc ID Revit). Phụ kiện là số MỘT tầng suy từ mạng tuyến; ống mềm, bảo ôn, ống đứng không có sheet BOQ nên chỉ ở quantity.json.", **commits}, ensure_ascii=False), encoding="utf-8")
    return {"file": f"quantity{tail}.json", "boq_file": f"boq_so_bo{tail}.json", "n_sheets": out["n_sheets"], "n_rows": len(rows),
            "n_boq_rows": {s: len(c["rows"]) for s, c in commits.items()}, "n_scale_mismatch": len(mismatch), "errors": len(errors),
            "n_fittings": {s: sum(sum(v for k, v in d.items() if k not in ("tầng",)) for d in out["fittings_sheets"][s].values()) for s in ("old", "new")},
            "skipped": dict(skipped), "seconds": out["seconds"]}
