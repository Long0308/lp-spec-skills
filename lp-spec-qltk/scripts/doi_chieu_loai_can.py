"""Đối chiếu LOẠI CĂN qua các mốc phát hành, đọc cả tờ điển hình chỉ có ở dạng DWG.

    python scripts/doi_chieu_loai_can.py --job <thư mục job>
        --goc-dwg "<DWG điển hình lần 0>" --goc-pdf "<PDF điển hình lần 0>"
        --moi-dwg "<DWG điển hình bộ mới>" [--moi-dwg ...] [--doi-ten "<Typical.xlsx>"]

Ba mốc được đặt cạnh nhau:
    GỐC      tờ điển hình lần phát hành 0 (DWG và/hoặc PDF)             -> danh sách loại căn ban đầu
    BỘ CŨ    room_schedule.json: tên ở tờ điển hình PDF + mã trên mặt bằng
    BỘ MỚI   room_schedule.json (mã trên mặt bằng) + DWG điển hình bộ mới (mỗi hình áp dụng cho mã nào)

Trong DWG, mỗi layout là một tờ; tên / mã loại căn là dòng chữ cỡ lớn đặt trên GIẤY ngay dưới hình của nó,
chữ trong khung nhìn là nhãn ống, trục, thiết bị của chính hình đó. Hai kiểu đặt tên đã gặp:
    "STANDARD 2 BED - D"                                             một hình = một loại
    "HOTEL - TYPICAL WATER SUPPLY LAYOUT  K (D2, K-C) + K1 (D-C)"    một hình = nhiều mã, trong ngoặc là mã dùng chung
DWG đọc bằng `maiyulao-cad` (AGPL-3.0) qua tiến trình con — không chép mã của nó vào lõi.

Đầu ra: <job>/loai_can_goc.json · <job>/loai-can-goc.html · <job>/dwg/<tên>/{dien_hinh.json, to-N.png, *.pdf}
"""
from __future__ import annotations

import argparse
import html
import json
import re
import shutil
import subprocess
import sys
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "core"))

from lpspec import ext_revision, extract  # noqa: E402

SUPPLY = ("PW", "CW", "HW", "HWR")
DRAIN = ("WP", "VP", "SP", "RWP")
SIZE_RE = re.compile(r"^DN\s*(\d{2,3}|xx)(?:-([A-Z]{1,3}))?$", re.I)
RISER_RE = re.compile(r"^([A-Z]{1,3})-([A-Z])\.?(\d{1,2})$")
PENDING_RE = re.compile(r"UPDATED? LATER|CẬP NHẬT SAU|TO BE CONFIRMED|\bTBC\b", re.I)
CODE_RE = re.compile(r"^[A-Z]{1,3}\d{0,2}'?(?:-C)?$")
# từ mở đầu tên loại căn của dự án (đổi theo dự án) + lỗi gõ đã gặp trên chính bản vẽ
NAME_RE = re.compile(r"^(?:HOTEL\s*-\s*)?((?:STANDAR[DK]|CLUB|SUITE|DELUXE|DULUXE|PRESIDENTIAL|PRESINDENTIAL|RC|RITZ)\b.*)$", re.I)
TYPOS = {"DULUXE": "DELUXE", "DOUBEL": "DOUBLE", "PRESINDENTIAL": "PRESIDENTIAL", "STANDARK": "STANDARD"}
GROUP_KEYS = ("LAYOUT", "ĐIỂN HÌNH")            # sau các từ này là biểu thức mã: "K (D2, K-C) + K1 (D-C, K1-C)"
KIND_VI = {"cap_nuoc": "cấp nước", "thoat_nuoc": "thoát nước", "hon_hop": "cấp + thoát", "khong_ro": "chưa rõ hệ"}
_SAFE = re.compile(r"[^A-Za-z0-9._-]+")


def run(exe: Path, *args: str) -> dict:
    cp = subprocess.run([str(exe), *args, "--json"], capture_output=True, timeout=600)
    if cp.returncode != 0:
        raise RuntimeError(f"maiyulao-cad {args[0]} thoát {cp.returncode}: {cp.stderr.decode('utf-8', 'replace')[:300]}")
    return json.loads(cp.stdout.decode("utf-8"))


def clean(s: str) -> str:
    return " ".join(s.replace("`", "'").split())


def canon_name(name: str) -> str:
    """Tên chuẩn để ghép giữa các nguồn: bỏ 'HOTEL-', sửa lỗi gõ đã biết, gạch nối viết đều."""
    s = re.sub(r"^HOTEL\s*-\s*", "", clean(name).upper())
    for a, b in TYPOS.items():
        s = s.replace(a, b)
    return re.sub(r"\s*-\s*", " - ", s).strip()


def norm_code(raw: str) -> str:
    """'DK-1' -> DK1 · 'SK - 2' -> SK2 · 'd`-c' -> D'-C · 'K-C' giữ nguyên."""
    c = clean(raw).upper().replace(" ", "")
    return re.sub(r"-(?=\d)", "", c)


def code_of(name: str) -> str:
    """'STANDARD 2 BED - D' -> D · 'SUITE KING SK - 2' -> SK2 · 'SUITE DELUXE -DS' -> DS · không có mã -> ''."""
    s = canon_name(name)
    m = re.search(r"\b([A-Z]{1,3})\s*-\s*(\d{1,2})$", s)
    if m:
        return m.group(1) + m.group(2)
    m = re.search(r"-\s*([A-Z]{1,3}\d{0,2})$", s)
    return m.group(1) if m else ""


def base_of(code: str) -> str:
    """Họ của một mã: bỏ số, dấu ' và hậu tố -C.  K3' -> K · D'-C -> D · DK1 -> DK · DDA -> DDA."""
    return re.sub(r"\d", "", re.sub(r"-C$", "", code.upper().replace("'", ""))).rstrip("-")


def parse_groups(expr: str) -> list[dict]:
    """'K (D2, K-C) + K1 (D-C, K1-C)' -> [{main: K, similar: [D2, K-C]}, {main: K1, similar: [D-C, K1-C]}]."""
    out = []
    for part in expr.split("+"):
        m = re.match(r"^\s*([^()]+?)\s*(?:\(([^()]*)\))?\s*$", part)
        if not m:
            continue
        main = norm_code(m.group(1))
        sim = [norm_code(x) for x in (m.group(2) or "").split(",") if x.strip()]
        if main:
            out.append({"main": main, "similar": sim, "ok": bool(CODE_RE.match(main)) and all(CODE_RE.match(x) for x in sim)})
    return out


def read_title(text: str) -> dict | None:
    """Một dòng chữ trên giấy -> tiêu đề hình (kiểu tên hoặc kiểu nhóm mã), hoặc None nếu không phải tiêu đề."""
    t = clean(text)
    up = t.upper()
    for key in GROUP_KEYS:
        i = up.rfind(key)
        if i >= 0 and up[i + len(key):].strip():
            groups = parse_groups(t[i + len(key):])
            if groups and all(g["ok"] for g in groups):
                hint = ("cap_nuoc" if re.search(r"SUPPLY|CẤP NƯỚC", up) else
                        "thoat_nuoc" if re.search(r"DRAINAGE|THOÁT NƯỚC", up) else "")
                codes = [c for g in groups for c in [g["main"], *g["similar"]]]
                return {"style": "nhom_ma", "name": " + ".join(g["main"] + (f" ({', '.join(g['similar'])})" if g["similar"] else "")
                                                             for g in groups),
                        "codes": codes, "groups": groups, "hint": hint}
    return {"style": "ten", "name": t, "codes": [c for c in [code_of(t)] if c], "groups": [], "hint": ""}


def read_layout(exe: Path, dwg: Path, layout: str) -> dict:
    tb = (run(exe, "inspect", str(dwg), "--layout", layout, "--full")["inspect"].get("title_block") or {})
    fields = {k: v for k, v in (tb.get("fields") or {}).items() if k != v and "%<" not in str(v)}
    ents = run(exe, "query", str(dwg), "--layout", layout, "--type", "TEXT,MTEXT", "--limit", "8000")["entities"]
    paper = [e for e in ents if ":VP" not in e["space"] and e["text"].strip()]
    views = defaultdict(list)
    for e in ents:
        if ":VP" in e["space"]:
            views[e["space"].split(":")[1]].append(e)
    boxes = {v: [min(e["bbox"][0] for e in es), min(e["bbox"][1] for e in es),
                 max(e["bbox"][2] for e in es), max(e["bbox"][3] for e in es)] for v, es in views.items()}
    pending = [clean(e["text"]) for e in paper if PENDING_RE.search(e["text"])]
    lines = [e for e in paper if e["etype"] == "TEXT" and not PENDING_RE.search(e["text"])]
    hmax = max((e["height"] for e in lines), default=0.0)
    titles = [e for e in lines if e["height"] >= 0.95 * hmax]         # tiêu đề hình = chữ một dòng cỡ lớn nhất trên giấy
    rooms: dict = {}
    for t in sorted(titles, key=lambda e: (-e["bbox"][1], e["bbox"][0])):
        info = read_title(t["text"])
        tx, ty = (t["bbox"][0] + t["bbox"][2]) / 2, (t["bbox"][1] + t["bbox"][3]) / 2
        cand = [(((b[0] + b[2]) / 2 - tx) ** 2 + (b[1] - ty) ** 2, v) for v, b in boxes.items() if b[3] > ty]
        if not info or not cand:
            continue
        v = min(cand)[1]
        if v in rooms:                                        # dòng thứ hai (tiếng Việt) của cùng một hình
            if info["style"] == "nhom_ma" and rooms[v]["style"] != "nhom_ma":
                rooms[v].update(info)
            continue
        labels = Counter(clean(e["text"]) for e in views[v])
        sizes, systems, risers, other = Counter(), Counter(), [], Counter()
        for lab, n in labels.items():
            m, r = SIZE_RE.match(lab), RISER_RE.match(lab)
            if m:
                sizes[lab.upper().replace(" ", "")] += n
                if m.group(2):
                    systems[m.group(2).upper()] += n
            elif r:
                risers.append(lab)
            else:
                other[lab] += n
        kind = ("cap_nuoc" if any(s in SUPPLY for s in systems) and not any(s in DRAIN for s in systems)
                else "thoat_nuoc" if any(s in DRAIN for s in systems) and not any(s in SUPPLY for s in systems)
                else "hon_hop" if systems else info["hint"] or "khong_ro")
        rooms[v] = {**info, "view": v, "kind": kind, "n_labels": sum(labels.values()),
                    "systems": dict(sorted(systems.items())), "sizes": dict(sorted(sizes.items())),
                    "risers": sorted(risers), "other": dict(other.most_common(10))}
    return {"layout": layout, "number": fields.get("NUMBER", ""), "scale": fields.get("SCALE", ""),
            "title_en": clean(fields.get("DRAWING_NAME_EN1", "")),
            "title_vn": clean(fields.get("DRAWING_NAME_VN2") or fields.get("DRAWING_NAME_VN1") or ""),
            "n_views": len(views), "pending": pending, "views_without_name": sorted(set(views) - set(rooms)),
            "rooms": list(rooms.values())}


def read_dwg(exe: Path, src: Path, job: Path, render: bool = True) -> dict:
    import pymupdf
    name = _SAFE.sub("_", src.stem)[:60]
    out = job / "dwg" / name
    out.mkdir(parents=True, exist_ok=True)
    dwg = out / "nguon.dwg"                                  # tên ASCII: công cụ ngoài hay vấp đường dẫn có dấu
    shutil.copyfile(src, dwg)
    ins = run(exe, "inspect", str(dwg), "--full")["inspect"]
    layouts = [l["name"] for l in ins["layouts"] if l["name"].lower() != "model"]
    sheets, merged = [], pymupdf.open()
    for i, lay in enumerate(layouts, 1):
        s = read_layout(exe, dwg, lay)
        s["png"] = ""
        if render:
            pdf = out / f"to-{i}.pdf"
            run(exe, "render", str(dwg), "--layout", lay, "-o", str(pdf))
            d = pymupdf.open(pdf)
            d[0].get_pixmap(matrix=pymupdf.Matrix(1800 / d[0].rect.width, 1800 / d[0].rect.width)).save(out / f"to-{i}.png")
            merged.insert_pdf(d)
            d.close()
            s["png"] = f"dwg/{name}/to-{i}.png"
        sheets.append(s)
    if render and sheets:
        merged.save(out / f"{name}.pdf")
    merged.close()
    dwg.unlink()                                              # không giữ bản sao bản vẽ trong job
    data = {"file": src.name, "source": str(src), "bytes": src.stat().st_size, "dir": f"dwg/{name}",
            "pdf": f"dwg/{name}/{name}.pdf" if render and sheets else "",
            "xrefs": ins.get("xrefs", []), "degraded": ins.get("degraded_reasons", []), "sheets": sheets}
    (out / "dien_hinh.json").write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    return data


def read_pdf_typical(src: Path) -> dict:
    """PDF nhiều trang, mỗi trang một tờ điển hình: lấy số hiệu tờ và các dòng là tên loại căn."""
    import pymupdf
    doc, sheets = pymupdf.open(src), []
    for pg in doc:
        if pg.rotation:
            pg.remove_rotation()
        items = [i for i in extract.read_page(pg)["items"] if i[5] != extract.SRC_XREF]
        texts = [clean(i[0]) for i in items]
        nos = Counter(m for t in texts for m in re.findall(r"\b[A-Z]-\d{5}(?:\.\d)?-[A-Z]{2,3}(?:-\d+)?\b", t))
        own = [n for n in nos if not n.endswith(("GEN-0", "GEN"))] or list(nos)
        names = sorted({canon_name(m.group(1)) for t in texts for m in [NAME_RE.match(t)] if m and len(t) < 60})
        sheets.append({"layout": own[0] if own else f"trang {pg.number + 1}", "number": own[0] if own else "",
                       "rooms": [{"style": "ten", "name": n, "codes": [c for c in [code_of(n)] if c], "kind": ""} for n in names]})
    return {"file": src.name, "source": str(src), "bytes": src.stat().st_size, "created": doc.metadata.get("creationDate", ""),
            "sheets": sheets}


ROOM_TAG_RE = re.compile(r"^[A-Z]{1,3}\d{2}[A-Z]?$")
AREA_RE = re.compile(r"^\d{2,3}[.,]\d{2} ?m²$")
MATCH_PT = 60.0          # thẻ phòng lần 0 và nhãn mã căn về sau nằm cách nhau 32–36 pt trên cùng tờ (đo ca PRJ)


def floors_in(title: str) -> list[str]:
    """'LEVEL 26-30 FLOOR PLAN' -> 26..30 · 'LEVEL 36-34' -> 34..36 · 'LEVEL 12,14,16,20' -> 4 tầng."""
    m = re.search(r"LEVEL\s+([0-9M ,&\-]+)", title.upper())
    out: list[str] = []
    for part in re.split(r"[,&]", m.group(1) if m else ""):
        r = re.fullmatch(r"\s*(\d{1,2})\s*-\s*(\d{1,2})\s*", part)
        if r:
            a, b = sorted((int(r.group(1)), int(r.group(2))))
            out += [str(i) for i in range(a, b + 1)]
        elif re.fullmatch(r"\s*\d{1,2}M?\s*", part):
            out.append(part.strip())
    return list(dict.fromkeys(out))


def read_plans_lan0(src: Path) -> dict:
    """PDF mặt bằng lần 0, mỗi trang một tờ: số hiệu, tầng, và các THẺ PHÒNG (số phòng đứng ngay trên diện tích)."""
    import pymupdf
    doc, sheets = pymupdf.open(src), []
    for pg in doc:
        if pg.rotation:
            pg.remove_rotation()
        items = [i for i in extract.read_page(pg)["items"] if i[5] != extract.SRC_XREF]
        strip = pg.rect.width * 0.86
        tb = [clean(i[0]) for i in items if i[1] > strip]
        number = next((t for t in tb if re.fullmatch(r"[A-Z]-\d{5}(?:\.\d)?-[A-Z]{2,3}-\d+", t)), "")
        title = next((t for t in tb if re.match(r"LEVEL|LIFT|TECHNICAL|ROOF", t)), "")
        areas = [i for i in items if i[1] < strip and AREA_RE.match(clean(i[0]))]
        rooms = []
        for i in items:
            t = clean(i[0])
            if i[1] >= strip or not ROOM_TAG_RE.match(t):
                continue
            cx, cy = (i[1] + i[3]) / 2, (i[2] + i[4]) / 2
            a = min(areas, key=lambda b: abs((b[1] + b[3]) / 2 - cx) + abs((b[2] + b[4]) / 2 - cy), default=None)
            if a is not None and abs((a[1] + a[3]) / 2 - cx) < 25 and 0 < (a[2] + a[4]) / 2 - cy < 30:   # diện tích ngay dưới số phòng
                rooms.append({"no": t, "area": clean(a[0]), "x": round(cx, 1), "y": round(cy, 1)})
        sheets.append({"number": number, "key": re.sub(r"-\d+$", "", number), "title": title, "floors": floors_in(title),
                       "page": pg.number, "w": round(pg.rect.width, 1), "h": round(pg.rect.height, 1), "strip": round(strip, 1),
                       "rooms": sorted(rooms, key=lambda r: r["no"]), "_items": items})
    pref = Counter(re.match(r"[A-Z]+", r["no"]).group(0) for s in sheets for r in s["rooms"])
    main = pref.most_common(1)[0][0] if pref else ""              # tiền tố số phòng của dự án (PRJ: KS)
    for s in sheets:
        s["rooms"] = [r for r in s["rooms"] if r["no"].startswith(main)]
    return {"file": src.name, "source": str(src), "created": doc.metadata.get("creationDate", ""), "room_prefix": main, "sheets": sheets}


def match_plans(plans: dict, job: Path) -> None:
    """Nối từng phòng lần 0 với nhãn mã căn ở cùng vị trí trên tờ CÙNG SỐ HIỆU của bộ cũ và bộ mới."""
    import thong_ke_can as tk
    from lpspec import diff
    from lpspec import diff
    meta = json.loads((job / "job.json").read_text(encoding="utf-8"))
    rs_path = job / "room_schedule.json"
    tk.ROOM_PREFIX = json.loads(rs_path.read_text(encoding="utf-8")).get("room_prefix", "") if rs_path.is_file() else ""
    for side in ("old", "new"):
        inv = json.loads((job / f"inventory_{side}.json").read_text(encoding="utf-8"))
        rows = {r["key"]: r for r in (inv["rows"] if isinstance(inv, dict) else inv)}
        for s in plans["sheets"]:
            row = rows.get(s["key"])
            s[f"{side}_file"] = row["file"] if row else ""
            s[f"{side}_rel"] = row["rel"] if row else ""
            s[f"{side}_strip"] = (row["tb"].get("strip_x0") or 0) if row else 0
            if not row or not s["rooms"]:
                s[f"{side}_only"] = []
                continue
            later = [i for i in extract.read_pdf(Path(meta[side]) / row["rel"], sha=row["sha256"])["pages"][0]["items"] if i[5] != "x"]
            lim = row["tb"].get("strip_x0") or 1e9
            tags = [t for t in tk.tag_codes(later, lim) if t["code"]]
            labs = [(t["code"], (t["box"][0] + t["box"][2]) / 2, (t["box"][1] + t["box"][3]) / 2) for t in tags]
            if not tags:                                     # dự án không có thẻ phòng: nhận mã theo mẫu chữ
                labs = [(tk.norm_code(i[0]), (i[1] + i[3]) / 2, (i[2] + i[4]) / 2) for i in later
                        if (i[1] + i[3]) / 2 < lim and i[0].strip().upper() not in tk.BARE_EXCLUDED
                        and tk.norm_code(i[0]) and tk.norm_code(i[0]) not in tk.BARE_EXCLUDED]
            # ô mã căn nằm sát ô số phòng (32–36 pt ở ca PRJ); khử lệch in của tờ bằng các nhãn chỉ xuất hiện một lần
            dx, dy, _ = diff.estimate_offset(s["_items"], later)
            cand = sorted((((lx - r["x"] - dx) ** 2 + (ly - r["y"] - dy) ** 2) ** 0.5, ri, li)
                          for ri, r in enumerate(s["rooms"]) for li, (_, lx, ly) in enumerate(labs))
            used_r, used_l = set(), set()
            for dist, ri, li in cand:
                if dist > MATCH_PT or ri in used_r or li in used_l:
                    continue
                used_r.add(ri); used_l.add(li)
                s["rooms"][ri][f"{side}_code"] = labs[li][0]
                s["rooms"][ri][f"{side}_dist"] = round(dist, 1)
                s["rooms"][ri][f"{side}_xy"] = [round(labs[li][1], 1), round(labs[li][2], 1)]
            # thẻ bị kéo lệch khỏi chỗ cũ (ca PRJ: CH03 tầng 43–44): phòng chưa có mã thì ghép theo chính SỐ PHÒNG ghi trên thẻ
            tag_room = {li: t["room"] for li, t in enumerate(tags)} if tags else {}
            for ri, r in enumerate(s["rooms"]):
                if ri in used_r:
                    continue
                li = next((li for li, name in tag_room.items() if name == r["no"] and li not in used_l), None)
                if li is not None:
                    used_r.add(ri); used_l.add(li)
                    r[f"{side}_code"] = labs[li][0]
                    r[f"{side}_xy"] = [round(labs[li][1], 1), round(labs[li][2], 1)]
                    r[f"{side}_by"] = "so_phong"
            # tờ về sau vẽ lại khác bố cục (đổi tỉ lệ / dời mặt bằng) thì vị trí không còn so được: bỏ kết quả của tờ đó
            if labs and len(used_r) < 0.6 * min(len(labs), len(s["rooms"])):
                for r in s["rooms"]:
                    r.pop(f"{side}_code", None); r.pop(f"{side}_dist", None); r.pop(f"{side}_xy", None)
                s[f"{side}_layout_differs"] = True
                used_l = set(range(len(labs)))
            s[f"{side}_only"] = sorted(labs[li][0] for li in range(len(labs)) if li not in used_l)
            s[f"{side}_labels"] = len(labs)
            s[f"{side}_labs"] = [{"code": c, "x": round(x, 1), "y": round(y, 1)} for c, x, y in labs]
    for s in plans["sheets"]:
        s.pop("_items", None)


def read_rename_table(src: Path) -> list[dict]:
    """Bảng 'Cũ | Mới' của đơn vị thiết kế (Typical.xlsx): tên loại cũ -> mã mới dùng chung hình điển hình."""
    import openpyxl
    rows, on = [], False
    for r in openpyxl.load_workbook(src, data_only=True).worksheets[0].iter_rows(values_only=True):
        a, b = (clean(str(r[0])) if r[0] else ""), (clean(str(r[1])) if len(r) > 1 and r[1] else "")
        if a.lower().startswith("cũ") and b.lower().startswith("mới"):
            on = True
        elif on and a and b:
            rows.append({"old_name": canon_name(a), "old_code": code_of(a), "new_code": norm_code(b)})
    return rows


def floor_ranges(floors) -> str:
    """['25','26','27','41'] -> '25–27, 41' (tầng có chữ như 22M đứng riêng)."""
    nums = sorted({int(f) for f in floors if str(f).isdigit()})
    out: list[list[int]] = []
    for n in nums:
        if out and out[-1][1] == n - 1:
            out[-1][1] = n
        else:
            out.append([n, n])
    rest = sorted(str(f) for f in floors if not str(f).isdigit())
    return ", ".join([str(a) if a == b else f"{a}–{b}" for a, b in out] + rest)


def same_room(a: str, b: str) -> bool:
    """Cùng loại không: trùng >= 2 từ, hoặc tên này là chữ đầu của tên kia (RC = RITZ CARLTON)."""
    wa = [w for w in re.findall(r"[A-Z]+", canon_name(a)) if len(w) > 1]
    wb = [w for w in re.findall(r"[A-Z]+", canon_name(b)) if len(w) > 1]
    if len(set(wa) & set(wb)) >= 2:
        return True
    ini = lambda ws: "".join(w[0] for w in ws)                      # noqa: E731
    return any(len(x) >= 2 and x in (ini(ws), ini(ws[:-1])) for x, ws in ((wa[0] if wa else "", wb), (wb[0] if wb else "", wa)))


def plans_summary(plans: dict | None, schedule: dict) -> dict | None:
    if not plans:
        return None
    ft = schedule.get("floor_totals", {})
    by_floor, flows = {}, Counter()
    for s in plans["sheets"]:
        for f in s["floors"]:
            if s["rooms"] or ft.get(f, {}).get("old") or ft.get(f, {}).get("new"):
                by_floor[f] = {"sheet": s["number"], "lan0": len(s["rooms"]), "cu": ft.get(f, {}).get("old", 0),
                               "moi": ft.get(f, {}).get("new", 0),
                               "hvac_cu": s.get("old_labels", 0), "hvac_moi": s.get("new_labels", 0),
                               "moi_khong_so_duoc": bool(s.get("new_layout_differs")),
                               "khong_con_nhan": [r["no"] for r in s["rooms"] if not r.get("old_code")],
                               "nhan_khong_co_phong_lan0": s.get("old_only", []),
                               "moi_khac_cu": [f'{r["no"]}: {r.get("old_code") or "—"} → {r.get("new_code") or "—"}' for r in s["rooms"]
                                               if not s.get("new_layout_differs") and r.get("old_code") != r.get("new_code")]}
        for r in s["rooms"]:
            flows[(r.get("old_code") or "—", r.get("new_code") or "—")] += len(s["floors"])
    hotel = [f for f, v in by_floor.items() if v["lan0"]]
    return {"file": plans["file"], "source": plans["source"], "created": plans["created"], "room_prefix": plans["room_prefix"],
            "n_sheets": len(plans["sheets"]), "by_floor": by_floor,
            "n_floors": len(hotel), "floors": floor_ranges(hotel), "n_rooms": sum(by_floor[f]["lan0"] for f in hotel),
            "by_code": [{"old_code": a, "new_code": b, "rooms": n} for (a, b), n in sorted(flows.items(), key=lambda kv: (-kv[1], kv[0]))],
            "sheets": [{k: v for k, v in s.items()} for s in plans["sheets"] if s["rooms"]]}


def apply_confirmed(plans: dict | None, confirmed: dict) -> None:
    """Gắn loại gốc đã xác nhận bằng HÌNH VẼ cho từng phòng bản đầu; thêm phòng có vẽ mà tờ không in thẻ (bị cắt mép giấy)."""
    for s in (plans or {}).get("sheets", []):
        by_no = confirmed.get("phong", {}).get(s["number"], {})
        for r in s["rooms"]:
            if r["no"] in by_no:
                r["orig"], r["orig_how"] = by_no[r["no"]]
        for u in confirmed.get("phong_khong_the", {}).get(s["number"], []):
            r = {"no": u["no"], "area": u["area"], "x": u["x"], "y": u["y"], "orig": u["orig"], "orig_how": u["how"],
                 "old_code": u["code"], "untagged": True}
            if not s.get("new_layout_differs"):
                r["new_code"] = u["code"]
            s["rooms"].append(r)


def build(goc: list[dict], moi: list[dict], schedule: dict, rename: list[dict], plans: dict | None = None,
          confirmed: dict | None = None) -> dict:
    confirmed = confirmed or {}
    apply_confirmed(plans, confirmed)
    # ---- GỐC: gộp loại căn từ mọi nguồn lần 0
    orig: dict = {}
    for src in goc:
        for s in src["sheets"]:
            for r in s["rooms"]:
                if r["style"] != "ten":
                    continue
                o = orig.setdefault(canon_name(r["name"]), {"name": canon_name(r["name"]), "code": (r["codes"] or [""])[0],
                                                           "spellings": [], "in": []})
                if clean(r["name"]) not in o["spellings"]:
                    o["spellings"].append(clean(r["name"]))
                ref = f"{src['file']} · {s['layout']}"
                if ref not in o["in"]:
                    o["in"].append(ref)
    types = schedule.get("types", [])
    nameless = schedule.get("names_without_code", [])
    # ---- BỘ MỚI (CAD): mã nào được hình điển hình nào nhắc tới
    cad: dict = {}
    details = []
    for src in moi:
        for s in src["sheets"]:
            for r in s["rooms"]:
                if r["style"] != "nhom_ma":
                    continue
                details.append({"file": src["file"], "sheet": s["layout"], "number": s["number"], "name": r["name"],
                                "kind": r["kind"], "codes": r["codes"], "groups": r["groups"]})
                for g in r["groups"]:
                    for c, role in [(g["main"], "chinh")] + [(x, "dung_chung") for x in g["similar"]]:
                        e = cad.setdefault(c, {"code": c, "role": role, "with": g["main"], "sheets": [], "kinds": []})
                        if role == "chinh":
                            e["role"], e["with"] = "chinh", g["main"]
                        if s["layout"] not in e["sheets"]:
                            e["sheets"].append(s["layout"])
                        if r["kind"] not in e["kinds"]:
                            e["kinds"].append(r["kind"])
    # ---- ghép loại gốc -> mã trên mặt bằng
    found, taken = {}, set()
    sure = defaultdict(list)                                   # 0) mã đã xác nhận bằng hình + thông số thiết bị: thắng cách ghép theo tên
    for code, (name, _) in confirmed.get("ma", {}).items():
        sure[canon_name(name)] += [t for t in types if t["code"] == code]
    taken.update(t["code"] for ts in sure.values() for t in ts)
    for k, o in orig.items():                                  # 1) mã gốc có số, mặt bằng có đúng mã đó
        hit = [t for t in types if re.search(r"\d", o["code"]) and t["code"].upper() == o["code"] and t["code"] not in taken]
        if hit:
            found[k] = (hit, "trùng mã")
            taken.update(t["code"] for t in hit)
    for k, o in orig.items():                                  # 2) bảng đổi tên của đơn vị thiết kế
        if k in found:
            continue
        hit = [t for r in rename if (r["old_code"] and r["old_code"] == o["code"]) and same_room(r["old_name"], o["name"])
               for t in types if t["code"].upper() == r["new_code"] and t["code"] not in taken]
        if hit:
            found[k] = (hit, "theo bảng đổi tên của đơn vị thiết kế")
            taken.update(t["code"] for t in hit)
    for k, o in orig.items():                                  # 3) cùng họ mã, rồi mới tới ghép theo tên
        if k in found:
            continue
        now, how = [], ""
        if o["code"] and not re.search(r"\d", o["code"]):
            now = [t for t in types if base_of(t["code"]) == o["code"] and t["code"] not in taken]
            how = f"cùng họ mã {o['code']}" if now else ""
        if not now:
            now = [t for t in types if t.get("name") and t["code"] not in taken and same_room(o["name"], t["name"])]
            how = "ghép theo tên" if now else ""
        found[k] = (now, how)
        taken.update(t["code"] for t in now)
    for k, ts in sure.items():
        if k in found:
            now, how = found[k]
            why = "; ".join(f"{t['code']}: {confirmed['ma'][t['code']][1]}" for t in ts)
            found[k] = (ts + [t for t in now if t not in ts], f"{how}; {why}" if how else why)

    def slim(t):
        c = cad.get(t["code"].upper())
        return {"code": t["code"], "name": t.get("name") or "", "old": t["old_total"], "new": t["new_total"],
                "old_floors": floor_ranges(t.get("old_by_floor") or {}), "new_floors": floor_ranges(t.get("new_by_floor") or {}),
                "cad": ({"role": c["role"], "with": c["with"], "sheets": c["sheets"]} if c else None)}
    rows = []
    for k, o in orig.items():
        now, how = found[k]
        extra = [n["name"] for n in nameless if same_room(o["name"], n["name"])]
        rows.append({**o, "how": how or ("ghép theo tên (bộ cũ có tên, không có mã)" if extra else "không thấy ở hai bộ"),
                     "now": [slim(t) for t in now], "now_names_only": extra,
                     "old_floors": floor_ranges({f for t in now for f in (t.get("old_by_floor") or {})}),
                     "new_floors": floor_ranges({f for t in now for f in (t.get("new_by_floor") or {})}),
                     "n_old_floors": len({f for t in now for f in (t.get("old_by_floor") or {})}),
                     "n_new_floors": len({f for t in now for f in (t.get("new_by_floor") or {})}),
                     "old_total": sum(t["old_total"] for t in now), "new_total": sum(t["new_total"] for t in now)})
    live = [t for t in types if t["old_total"] or t["new_total"]]
    plan_codes = {t["code"].upper() for t in live}
    code_to_orig = {t["code"]: r["name"] for r in rows for t in r["now"]}
    ps = plans_summary(plans, schedule)
    if ps:                                                     # phòng lần 0 -> mã bộ mới -> loại gốc (theo họ mã)
        agg: dict = {}
        for s in ps["sheets"]:
            for r in s["rooms"]:
                o = r.get("orig") or code_to_orig.get(r.get("old_code") or "", "(mã không truy về loại gốc)" if r.get("old_code") else "(không còn nhãn)")
                a = agg.setdefault(o, {"orig": o, "rooms": 0, "floors": set()})
                a["rooms"] += len(s["floors"]); a["floors"].update(s["floors"])
        ps["by_orig"] = [{"orig": a["orig"], "rooms": a["rooms"], "n_floors": len(a["floors"]), "floors": floor_ranges(a["floors"])}
                         for a in sorted(agg.values(), key=lambda a: -a["rooms"])]
    return {
        "plans_lan0": ps,
        "rows": rows,
        "not_in_original": [slim(t) for t in live if t["code"] not in taken],
        "cad_details": details,
        "cad_codes": sorted(cad),
        "plan_without_cad_detail": [slim(t) for t in live if t["code"].upper() not in cad] if cad else [],
        "cad_not_on_plan": sorted(c for c in cad if c not in plan_codes),
        "rename": rename,
        "goc_floor_hints": sorted({m for src in goc for x in src.get("xrefs", [])
                                   for m in re.findall(r"LEVEL\s+([0-9][0-9M\-–]*)", x.upper()) if not x.upper().startswith("BEAM")}),
        "floors": {"cu": floor_ranges({f for t in types for f in (t.get("old_by_floor") or {})}),
                   "moi": floor_ranges({f for t in types for f in (t.get("new_by_floor") or {})}),
                   "n_cu": len({f for t in types for f in (t.get("old_by_floor") or {})}),
                   "n_moi": len({f for t in types for f in (t.get("new_by_floor") or {})})},
        "counts": {"goc": len(orig), "cu_named": schedule.get("n_named_types", {}).get("old", 0),
                   "cu_plan": sum(1 for t in types if t["old_total"]), "moi_plan": sum(1 for t in types if t["new_total"]),
                   "cu_units": sum(t["old_total"] for t in types), "moi_units": sum(t["new_total"] for t in types),
                   "moi_cad_details": len({(d["sheet"], d["name"]) for d in details}), "moi_cad_codes": len(cad),
                   "moi_cad_covered": sum(1 for c in plan_codes if c in cad)},
    }


CSS = """:root{--paper:#F7FAFD;--ink:#0A2540;--dim:#5C6795;--acc:#0B4FD9;--line:#D5DFEC;--add:#3E8914;--rem:#D00000}
*{box-sizing:border-box}html,body{margin:0;background:#FFFFFF;color:var(--ink);font:15px/1.55 "Segoe UI",Arial,sans-serif}
main{max-width:1560px;margin:0 auto;padding:26px 28px 60px}h1{font-size:28px;margin:0 0 4px}h2{font-size:20px;margin:36px 0 8px}
.sub{color:var(--dim);margin:0 0 18px}.kl{border-left:5px solid var(--acc);background:var(--paper);padding:10px 16px;margin:8px 0;font-size:16px}
.kl.do{border-color:var(--rem)}.kl b{font-size:18px}table{border-collapse:collapse;width:100%}
th{background:var(--acc);color:#FFFFFF;text-align:left;padding:7px 9px;font-weight:600}
td{border-bottom:1px solid var(--line);padding:7px 9px;vertical-align:top}td.n{text-align:right;font-weight:700}
.moc{display:grid;grid-template-columns:repeat(3,1fr);gap:14px;margin:14px 0}
.moc div{border:1px solid var(--line);border-radius:10px;padding:14px 16px}.moc b{display:block;font-size:34px;line-height:1.1}
.moc span{color:var(--dim)}.moc .mid{border-color:var(--acc)}
.code{display:inline-block;border:1px solid var(--acc);color:var(--acc);border-radius:6px;padding:0 7px;margin:1px 3px 1px 0;
font-family:Consolas,monospace;font-weight:700;white-space:nowrap}.code small{color:var(--dim);font-weight:400}
.code.zero{border-color:var(--line);color:var(--dim)}table.tach tr.grp td{border-top:2px solid var(--acc)}
table.tach td[rowspan]{background:var(--paper)}.code.thieu{border-color:var(--rem);color:var(--rem)}
.code.dc{border-style:dashed}.note{color:var(--dim)}.moi{color:var(--add);font-weight:700}.do{color:var(--rem);font-weight:700}
figure{margin:14px 0;border:1px solid var(--line);border-radius:10px;overflow:hidden}figure img{display:block;width:100%}
figcaption{background:var(--paper);padding:8px 12px;border-bottom:1px solid var(--line);font-weight:600}a{color:var(--acc)}"""


def boards_html(lay: dict | None) -> str:
    if not lay:
        return ""
    e = html.escape
    figs = "".join(f'<figure><figcaption>Tầng {e(b["label"])} · cũ: {b["n_cu"]} căn → mới: {b["n_moi"]} căn · '
                   f'<a href="{e(b["pdf"])}" target="_blank">mở PDF phóng to được</a></figcaption>'
                   f'<a href="{e(b["pdf"])}" target="_blank"><img loading="lazy" src="{e(b["png"])}" alt="Bảng layout tầng {e(b["label"])}"></a></figure>'
                   for b in lay["boards"])
    return f"""<h2>0c. Bảng layout theo tầng: bản cũ | bản mới</h2>
<p class="note">{e(lay["old_tag"])} bên trái, {e(lay["new_tag"])} bên phải. Mỗi căn có một khung tại vị trí thẻ của nó và một nhãn chữ to
vẽ lại từ chữ đọc trên chính bản vẽ đó; dưới mỗi tầng là bảng thống kê (cũ bao nhiêu căn, mới bao nhiêu căn, thuộc loại gì).
Khung là khung quanh thẻ, không phải ranh tường của căn. <a href="bang-layout-loai-can.pdf" target="_blank">Mở PDF gộp {lay["pages"]} trang</a></p>
<figure><figcaption>Thống kê mọi tầng · cũ {lay["total_old"]} căn → mới {lay["total_new"]} căn</figcaption>
<img loading="lazy" src="{e(lay["cover_png"])}" alt="Bảng thống kê loại căn theo tầng"></figure>{figs}"""


def plans_html(d: dict, labels: dict) -> str:
    ps, e = d.get("plans_lan0"), html.escape
    if not ps:
        return ""
    fl = sorted(ps["by_floor"].items(), key=lambda kv: int(re.sub(r"\D", "", kv[0]) or 0))
    rows = "".join(f'<tr><td>{e(f)}</td><td>{e(v["sheet"])}</td><td class="n">{v["lan0"] or "—"}</td><td class="n">{v["cu"]}</td>'
                   f'<td class="n">{v["moi"]}</td><td class="n note">{v["hvac_cu"]} / {v["hvac_moi"]}</td><td class="{"do" if v["moi"] != v["lan0"] else "note"}">'
                   f'{"%+d" % (v["moi"] - v["lan0"]) if v["moi"] != v["lan0"] else "="}</td>'
                   f'<td>{e(", ".join(v["khong_con_nhan"])) or "—"}</td><td>{e(", ".join(v["nhan_khong_co_phong_lan0"])) or "—"}</td>'
                   f'<td>{"tờ bộ mới vẽ lại khác bố cục — không so được theo vị trí" if v["moi_khong_so_duoc"] else e("; ".join(v["moi_khac_cu"])) or "trùng bộ cũ"}</td></tr>'
                   for f, v in fl)
    orig = "".join(f'<tr><td>{e(o["orig"])}</td><td class="n">{o["rooms"]}</td><td class="n">{o["n_floors"]}</td><td>{e(o["floors"])}</td></tr>'
                   for o in ps.get("by_orig", []))
    return f"""<h2>0. Mặt bằng bản phát hành đầu: bao nhiêu phòng, ở những tầng nào</h2>
<div class="kl"><b>{ps["n_rooms"]} phòng trên {ps["n_floors"]} tầng ({e(ps["floors"])}).</b> Nguồn: <code>{e(ps["file"])}</code>, {ps["n_sheets"]} tờ.
Mặt bằng bản phát hành đầu chỉ ghi SỐ PHÒNG và DIỆN TÍCH (thẻ <code>{e(ps["room_prefix"])}xx</code>), <b>không ghi phòng nào thuộc loại nào</b>;
{d["counts"]["goc"]} loại chỉ xuất hiện ở tờ điển hình.</div>
<table><tr><th>Tầng</th><th>Tờ bản đầu</th><th>Phòng bản đầu</th><th>Căn {e(labels["cu"])}</th><th>Căn {e(labels["moi"])}</th><th>Nhãn trên tờ HVAC cùng số (cũ / mới)</th><th>Chênh</th>
<th>Phòng bản đầu không còn nhãn mã căn tại chỗ (bộ cũ)</th><th>Nhãn bộ cũ không có phòng bản đầu tại chỗ</th><th>Bộ mới so với bộ cũ tại cùng phòng</th></tr>{rows}</table>
<p class="note">Ba cột cuối so trên tờ HVAC cùng số hiệu; cột "Căn" lấy số nhãn mà đa số tờ của tầng đó thống nhất, nên có tầng hai cách đếm lệch nhau một nhãn.</p>
<h2>0b. Bản phát hành đầu: mỗi loại có bao nhiêu căn</h2>
<table><tr><th>Loại ở 6.TYPICAL</th><th>Số phòng bản đầu</th><th>Số tầng</th><th>Tầng</th></tr>{orig}</table>
<p class="note">Mặt bằng bản đầu không in tên loại. Phòng đã xác nhận thì loại lấy từ hình vẽ của chính phòng đó so với tờ điển hình; phòng chưa xác nhận thì theo mã hiện nay ở cùng vị trí. Căn cứ từng phòng nằm trong bảng layout.</p>"""


def write_html(job: Path, goc: list[dict], moi: list[dict], d: dict, labels: dict, boards: list | None = None) -> Path:
    e, c = html.escape, d["counts"]

    def chip(t):
        cls = " zero" if not (t["new"] or t["old"]) else " thieu" if d["cad_codes"] and not t["cad"] else \
              " dc" if t["cad"] and t["cad"]["role"] == "dung_chung" else ""
        return f'<span class="code{cls}">{e(t["code"])} <small>{t["new"]}</small></span>'
    ren_of = {r["new_code"]: r["old_name"] for r in d["rename"]}

    def sheet_no(x):
        return re.sub(r"^PRJ-", "", x)

    def code_cells(t):
        """Các ô của MỘT mã bản mới: mã · tên · số căn · tầng · số bản vẽ điển hình mới · ghi chú."""
        name = e(t["name"]) if t["name"] else (f'<span class="note">chưa có tên riêng — dùng hình của {e(ren_of[t["code"]])}</span>'
                                                 if t["code"] in ren_of else '<span class="note">chưa có tên ở tờ điển hình nào</span>')
        cad = t["cad"]
        if cad:
            sheets = e(", ".join(sheet_no(x) for x in cad["sheets"]))
            tk = sheets + ("" if cad["role"] == "chinh" else f'<br><span class="note">dùng chung hình của mã {e(cad["with"])}</span>')
        elif d["cad_codes"] and (t["new"] or t["old"]):
            tk = '<span class="do">CHƯA CÓ hình điển hình cấp thoát nước</span>'
        else:
            tk = "—"
        note = "" if (t["new"] or t["old"]) else '<span class="note">có tên ở tờ điển hình nhưng 0 căn trên mặt bằng</span>'
        if t["old"] != t["new"]:
            note += f' <span class="do">bộ {e(labels["cu"])}: {t["old"]} căn</span>'
        return (f'<td><span class="code{"" if (t["new"] or t["old"]) else " zero"}">{e(t["code"])}</span></td><td>{name}</td>'
                f'<td class="n">{t["new"]}</td><td>{e(t["new_floors"]) or "—"}</td><td>{tk}</td><td>{note}</td>')
    rows = []
    for r in d["rows"]:
        live = [t for t in r["now"] if t["old"] or t["new"]]
        verdict = (f'<span class="moi">tách thành {len(live)} mã</span>' if len(live) > 1 else
                   ("đổi mã" if live and live[0]["code"].upper() != r["code"] else "giữ một mã") if live else
                   '<span class="do">bản mới không còn căn nào mang loại này</span>')
        old_sheets = list(dict.fromkeys(sheet_no(x.split(" · ")[-1]) for x in r["in"]))
        n = max(len(r["now"]), 1)
        left = (f'<td rowspan="{n}"><b>{e(r["name"])}</b>'
                + (f'<br><span class="note">bản vẽ viết: {e(" / ".join(r["spellings"]))}</span>' if [x for x in r["spellings"] if canon_name(x) != x.upper()] else "")
                + f'<br>{verdict} · <span class="note">{r["new_total"]} căn · {e(r["how"])}</span></td>'
                f'<td rowspan="{n}"><b>{e(r["code"]) or "—"}</b></td><td rowspan="{n}">{"<br>".join(e(x) for x in old_sheets)}</td>')
        if not r["now"]:
            extra = (" Bộ giữa còn ghi tên: " + e(", ".join(r["now_names_only"])) + ".") if r["now_names_only"] else ""
            rows.append(f'<tr class="grp">{left}<td colspan="6"><span class="do">Không còn nhãn mã căn nào thuộc loại này trên mặt bằng.</span>{extra}</td></tr>')
            continue
        for i, t in enumerate(r["now"]):
            rows.append(f'<tr{" class=grp" if i == 0 else ""}>{left if i == 0 else ""}{code_cells(t)}</tr>')
    rest_rows = d["not_in_original"]
    for i, t in enumerate(rest_rows):
        left = (f'<td rowspan="{len(rest_rows)}"><b>(không truy được về loại cũ nào)</b><br><span class="note">mã không cùng họ với mã cũ nào '
                f'và không có trong bảng đổi tên</span></td><td rowspan="{len(rest_rows)}">—</td><td rowspan="{len(rest_rows)}">—</td>') if i == 0 else ""
        rows.append(f'<tr{" class=grp" if i == 0 else ""}>{left}{code_cells(t)}</tr>')
    det = "".join(f'<tr><td>{e(x["sheet"])}</td><td>{KIND_VI.get(x["kind"], "")}</td><td>'
                  + " + ".join(f'<span class="code">{e(g["main"])}</span>'
                               + ("(" + "".join(f'<span class="code dc">{e(s)}</span>' for s in g["similar"]) + ")" if g["similar"] else "")
                               for g in x["groups"]) + "</td></tr>"
                  for x in sorted(d["cad_details"], key=lambda x: (x["sheet"], x["kind"])))
    missing = "".join(f'<span class="code thieu">{e(t["code"])} <small>{t["new"]} căn</small></span>' for t in d["plan_without_cad_detail"])
    rest = "".join(f'<span class="code">{e(t["code"])} <small>{t["new"]} căn</small></span>' for t in d["not_in_original"])
    ren = "".join(f'<tr><td>{e(r["old_name"])}</td><td><span class="code">{e(r["new_code"])}</span></td></tr>' for r in d["rename"])
    pend = [(s2["file"], s["layout"], s["pending"][0]) for s2 in moi for s in s2["sheets"] if s["pending"]]
    figs = "".join(f'<figure><figcaption>{e(lab)} · {e(s["layout"])} · {e(s["title_vn"] or s["title_en"])} · '
                   f'{e(", ".join(r["name"] for r in s["rooms"]) or (s["pending"][0] if s["pending"] else ""))}</figcaption>'
                   f'<img loading="lazy" src="{e(s["png"])}" alt="{e(s["layout"])}"></figure>'
                   for lab, srcs in (("GỐC", goc), ("BỘ MỚI", moi)) for src in srcs for s in src["sheets"] if s.get("png"))
    srcs = "".join(f'<tr><td>{lab}</td><td><code>{e(s["file"])}</code></td><td class="n">{len(s["sheets"])}</td>'
                   f'<td>{e(", ".join(x["layout"] for x in s["sheets"]))}</td></tr>'
                   for lab, group in (("Gốc", goc), ("Bộ mới (CAD)", moi)) for s in group)
    lost = ", ".join(f"<b>{e(r['name'])}</b>" for r in d["rows"] if not r["new_total"])
    lost_html = f"Loại gốc không còn căn nào trên mặt bằng: {lost}." if lost else ""
    page = f"""<!doctype html><html lang="vi"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Loại căn qua ba mốc phát hành</title><style>{CSS}</style></head><body><main>
<h1>Loại căn khách sạn qua ba mốc phát hành</h1>
<p class="sub">{e(labels["goc"])} → {e(labels["cu"])} → {e(labels["moi"])}. Số căn lấy từ nhãn trên mặt bằng (<code>room_schedule.json</code>).</p>
<div class="moc">
<div><span>{e(labels["goc"])}</span><b>{c["goc"]} loại{(" · " + str(d["plans_lan0"]["n_rooms"]) + " phòng") if d.get("plans_lan0") else ""}</b>
<span>{(str(d["plans_lan0"]["n_floors"]) + " tầng (" + e(d["plans_lan0"]["floors"]) + ") · mặt bằng chỉ ghi số phòng; loại của từng phòng xác định theo hình vẽ") if d.get("plans_lan0") else "không có mặt bằng bản phát hành đầu để đếm tầng và số phòng"}</span></div>
<div class="mid"><span>{e(labels["cu"])}</span><b>{c["cu_plan"]} mã · {c["cu_units"]} căn</b><span>{d["floors"]["n_cu"]} tầng ({e(d["floors"]["cu"])}) · {c["cu_named"]} tên ở tờ điển hình PDF</span></div>
<div class="mid"><span>{e(labels["moi"])}</span><b>{c["moi_plan"]} mã · {c["moi_units"]} căn</b>
<span>{d["floors"]["n_moi"]} tầng ({e(d["floors"]["moi"])}) · {c["moi_cad_details"]} hình điển hình CAD nhắc {c["moi_cad_codes"]} mã</span></div></div>
<div class="kl"><b>{c["goc"]} loại cũ nay thành {c["moi_plan"]} loại, phát sinh thêm {c["moi_plan"] - c["goc"]}.</b>
Giữa bộ cũ và bộ mới số mã không đổi ({c["cu_plan"]} → {c["moi_plan"]}).</div>
<div class="kl">{"; ".join(f"<b>{e(r['code'] or r['name'])}</b> → {len([t for t in r['now'] if t['old'] or t['new']])} mã" for r in d["rows"] if len([t for t in r["now"] if t["old"] or t["new"]]) > 1)}.</div>
{'<div class="kl do">' + lost_html + (" Mã không truy được về loại gốc nào: " + rest if rest else "") + "</div>" if lost_html or rest else ""}
{f'<div class="kl do"><b>{len(d["plan_without_cad_detail"])} mã trên mặt bằng chưa được hình điển hình cấp thoát nước nào của bộ mới nhắc tới:</b> {missing}</div>' if d["cad_codes"] else ""}
{plans_html(d, labels)}
{boards_html(boards)}
<h2>1. Loại căn cũ nay thành những mã nào — kèm số bản vẽ cũ và mới</h2>
<p class="note">Mỗi dòng bên phải là MỘT mã căn của bản mới. <b>Số bản vẽ cũ</b> = tờ điển hình của bản phát hành đầu có vẽ loại đó.
<b>Số bản vẽ điển hình mới</b> = tờ cấp thoát nước điển hình trong CAD bộ mới có hình của mã đó.
<span class="do">Chữ đỏ</span> chỉ có hai nghĩa: (1) mã có căn trên mặt bằng nhưng <b>chưa có hình điển hình cấp thoát nước</b> ở bộ mới;
(2) loại cũ mà bản mới <b>không còn căn nào</b> mang mã đó.</p>
<table class="tach"><tr><th>Loại căn CŨ</th><th>Mã cũ</th><th>Số bản vẽ cũ</th><th>Mã MỚI</th><th>Tên căn MỚI</th>
<th>Số căn mới</th><th>Ở tầng</th><th>Số bản vẽ điển hình mới</th><th>Ghi chú</th></tr>{"".join(rows)}</table>
<p class="note">Tên căn mới lấy từ tờ điển hình của bộ {e(labels["cu"])} (bộ mới không phát hành tờ điển hình dạng PDF) và bảng đổi tên <code>Typical.xlsx</code>.
Ghép loại cũ với mã mới theo cách đặt tên mã (bỏ số, dấu ' và -C để ra họ) — không phải bằng chứng căn nào được chia từ căn nào.</p>
<h2>2. CAD bộ mới: mỗi hình điển hình cấp thoát nước áp dụng cho mã nào</h2>
<table><tr><th>Tờ</th><th>Hệ</th><th>Mã chính (mã dùng chung hình)</th></tr>{det or '<tr><td colspan="3">Không có DWG điển hình bộ mới.</td></tr>'}</table>
{f'<p class="note">Mã có trong tiêu đề hình nhưng không có nhãn trên mặt bằng: {e(", ".join(d["cad_not_on_plan"]))}.</p>' if d["cad_not_on_plan"] else ""}
{f'<h2>3. Bảng đổi tên của đơn vị thiết kế</h2><table><tr><th>Loại cũ</th><th>Mã mới dùng hình đó</th></tr>{ren}</table>' if ren else ""}
{('<h2>4. Tờ điển hình còn để trống</h2><table><tr><th>File</th><th>Tờ</th><th>Ghi trên tờ</th></tr>' + "".join(f"<tr><td>{e(a)}</td><td>{e(b)}</td><td>{e(t)}</td></tr>" for a, b, t in pend) + "</table>") if pend else ""}
<h2>5. Nguồn đã đọc</h2><table><tr><th>Mốc</th><th>File</th><th>Số tờ</th><th>Tờ</th></tr>{srcs}</table>
<h2>6. Hình dựng từ DWG</h2><p class="note">Nền kiến trúc là xref ngoài nên không hiện; ống, nhãn, tiêu đề là của chính DWG.</p>{figs}
</main></body></html>"""
    out = job / "loai-can-goc.html"
    out.write_text(page, encoding="utf-8")
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--job", required=True)
    ap.add_argument("--goc-dwg", action="append", default=[])
    ap.add_argument("--goc-pdf", action="append", default=[])
    ap.add_argument("--goc-mat-bang", default="", help="PDF mặt bằng lần 0 (mỗi trang một tờ)")
    ap.add_argument("--moi-dwg", action="append", default=[])
    ap.add_argument("--doi-ten", default="")
    ap.add_argument("--nhan-goc", default="Phát hành đầu (rev 00)")
    ap.add_argument("--nhan-cu", default="Bộ cũ")
    ap.add_argument("--nhan-moi", default="Bộ mới")
    a = ap.parse_args()
    exe = ext_revision.maiyulao_exe()
    if not exe and (a.goc_dwg or a.moi_dwg):
        print("Chưa có maiyulao-cad — chạy scripts\\cai_cong_cu.ps1")
        return 2
    job = Path(a.job)
    with ThreadPoolExecutor(4) as ex:
        dwgs = list(ex.map(lambda p: read_dwg(exe, Path(p), job), a.goc_dwg + a.moi_dwg))
    goc = dwgs[:len(a.goc_dwg)] + [read_pdf_typical(Path(p)) for p in a.goc_pdf]
    moi = dwgs[len(a.goc_dwg):]
    rs = job / "room_schedule.json"
    if not rs.is_file():
        print("Thiếu room_schedule.json — chạy scripts/thong_ke_can.py trước")
        return 2
    plans = None
    if a.goc_mat_bang:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        plans = read_plans_lan0(Path(a.goc_mat_bang))
        match_plans(plans, job)
    d = build(goc, moi, json.loads(rs.read_text(encoding="utf-8")), read_rename_table(Path(a.doi_ten)) if a.doi_ten else [], plans,
              json.loads(sure.read_text(encoding="utf-8")) if (sure := job / "loai_goc_xac_nhan.json").is_file() else None)
    d["sources"] = {"goc": [{k: s.get(k) for k in ("file", "source", "bytes", "created", "pdf")} for s in goc],
                    "moi": [{k: s.get(k) for k in ("file", "source", "bytes", "pdf")} for s in moi]}
    d["pending_sheets"] = [{"file": s2["file"], "layout": s["layout"], "note": s["pending"][0]}
                           for s2 in moi for s in s2["sheets"] if s["pending"]]
    d["number_mismatch"] = [{"file": s2["file"], "layout": s["layout"], "number": s["number"]} for s2 in goc + moi
                            for s in s2["sheets"] if s.get("number") and s["layout"].upper().replace("PRJ-", "")[:9]
                            not in s["number"].upper()]
    (job / "loai_can_goc.json").write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    boards = None
    if d["plans_lan0"]:
        from lpspec import layoutboard
        boards = layoutboard.build(job)
    page = write_html(job, goc, moi, d, {"goc": a.nhan_goc, "cu": a.nhan_cu, "moi": a.nhan_moi}, boards)
    c = d["counts"]
    print(f"GỐC {c['goc']} loại · BỘ CŨ {c['cu_plan']} mã / {c['cu_units']} căn ({c['cu_named']} tên) · "
          f"BỘ MỚI {c['moi_plan']} mã / {c['moi_units']} căn · CAD mới: {c['moi_cad_details']} hình nhắc {c['moi_cad_codes']} mã, "
          f"phủ {c['moi_cad_covered']}/{c['moi_plan']} mã mặt bằng · {page.name}")
    if d["plans_lan0"]:
        ps = d["plans_lan0"]
        print(f"MẶT BẰNG LẦN 0: {ps['n_rooms']} phòng · {ps['n_floors']} tầng ({ps['floors']}) · thẻ {ps['room_prefix']}xx")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
