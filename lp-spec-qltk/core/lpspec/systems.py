"""BÓC NHÃN THEO HỆ — cỡ ống nước, ống gió, thang máng cáp, busduct, tủ điện trên sơ đồ nguyên lý, thiết bị lớn; cũ | mới.

Mỗi nhãn trên bản vẽ -> một dòng (luồng hệ, loại, mã hệ, cỡ). Luồng hệ khai trong profiles/tokens.json › system_flows.

  ong          DN20-CW · CHWS DN100 · DN50 (không ghi hệ -> xếp theo bộ môn của tờ)
  gas_lanh     Ø9.5/15.9 (cặp ống lỏng / hơi của VRV)
  ong_gio      600x400 · 600x400 SAD · 600x400 EI 30                       (chỉ trên tờ HVAC)
  thang_mang   máng cáp / cable tray · thang cáp / cable ladder · trunking  W700xH100
  busduct      BUSDUCT AL 2500A
  tu_dien      mã tủ (bỏ số lộ sau dấu /) — đếm riêng trên SƠ ĐỒ NGUYÊN LÝ ĐIỆN
  thiet_bi     mã thiết bị theo họ (lõi equipment); thiết bị LỚN = tiền tố trong major_prefixes

Đây là đếm NHÃN, không phải đo mét ống: một tuyến dài có thể mang nhiều nhãn hoặc một nhãn. Thang máng và busduct được
ghi song ngữ (một dòng Việt, một dòng Anh) nên số nhãn = max(số dòng Việt, số dòng Anh) theo từng cỡ trên từng tờ.
"""
from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from pathlib import Path

from . import equipment

PAIRED = equipment.IN_SCOPE                       # tờ có ở cả hai bộ -> so ngang hàng được
_PIPE_SYS = re.compile(r"\bDN\s*(\d{2,4})\s*-\s*((?:EX-)?[A-Z]{1,5}(?:-[A-Z])?)\b")
_PIPE_PRE = re.compile(r"\b(CHWS|CHWR|CDWS|CDWR|CDP|PCW|NPCW)\s*-?\s*DN\s*(\d{2,4})\b")
_PIPE_BARE = re.compile(r"^DN\s*(\d{2,4})$")
_REFRIG = re.compile(r"^Ø\s*(\d{1,2}(?:\.\d+)?)\s*/\s*Ø?\s*(\d{1,2}(?:\.\d+)?)$")
_DUCT = re.compile(r"^(\d{3,4})\s*[xX×]\s*(\d{3,4})(?:\s*(SAD|RAD|FAD|OAD|TED|KED|EAD|KOD|T/A|F/B|EI\s*\d{2,3}))?$")
_TRAY = re.compile(r"(MÁNG CÁP|THANG CÁP|CABLE TRAY|CABLE LADDER|(?:CABLE )?TRUNKING)\s*W\s*(\d{2,4})\s*[xX×]\s*H\s*(\d{2,4})")
_BUS = re.compile(r"\b(?:BUSDUCT|BUSWAY)\s*(?:AL|NHÔM|CU|ĐỒNG)?\s*(\d{3,4})\s*A\b|\b(?:AL|CU)\s*BUSWAY\s*(\d{3,4})\s*A\b")
_TRAY_KIND = {"MÁNG CÁP": ("Máng cáp", "vi"), "CABLE TRAY": ("Máng cáp", "en"), "THANG CÁP": ("Thang cáp", "vi"),
              "CABLE LADDER": ("Thang cáp", "en"), "TRUNKING": ("Trunking", "en"), "CABLE TRUNKING": ("Trunking", "en")}
_VI = re.compile(r"[ÀÁÂÃÈÉÊÌÍÒÓÔÕÙÚÝĂĐƠƯẠ-Ỹ]")
NO_FLOW = "Chưa xếp hệ"
_DEF = re.compile(r"^([A-Z]{1,6}(?:-[A-Z]{1,3})?)\s*:\s*(.{6,110})$")          # dòng ghi chú 'KWP: KITCHEN WASTE PIPE/ ỐNG …'
_DEF_PIPE = re.compile(r"PIPE|ỐNG|WATER|NƯỚC|VENT|DRAIN")


def flow_of_description(desc: str, flows: dict) -> str:
    for pattern, flow in flows.get("flow_keywords", []):
        if re.search(pattern, desc.upper()):
            return flow
    return ""


def pipe_dictionary(job_dir: Path, pairs: list, meta: dict, flows: dict) -> dict:
    """Nghĩa của mã hệ ống, ĐỌC TỪ BẢN VẼ: bảng ký hiệu của tờ legend (lõi analyze) + dòng ghi chú 'MÃ: MÔ TẢ' trên mọi tờ.
    Tách theo BỘ MÔN vì một mã nhiều nghĩa (WP = WASTE PIPE ở cấp thoát nước, = WATER PROOF ở điện).
    Trả {bộ môn: {mã: {desc, source, sheets, flow}}}. Bộ mới được ưu tiên; mã chỉ có ở bộ cũ vẫn giữ."""
    from . import analyze
    out: dict = {}
    for side in ("old", "new"):                                   # 'new' chạy sau nên ghi đè
        rows = [{**p[side], "key": p["key"], "group": p["group"]} for p in pairs if p.get(side)]
        for d in analyze.legend_dictionary(rows):
            if not d["can_ra"] and _DEF_PIPE.search(d["desc"].upper()):
                out.setdefault(d["group"], {})[d["code"]] = {"desc": d["desc"], "source": "bang_ky_hieu", "sheets": [d["sheet"]], "side": side}
        notes: dict = {}
        for p in pairs:
            row = p.get(side)
            if not row or row.get("plot_error"):
                continue
            for i in equipment._items(meta[side], row):
                m = _DEF.match(equipment._txt(i))
                if m and _DEF_PIPE.search(m.group(2)):
                    notes.setdefault((p["group"], m.group(1), m.group(2).strip()), []).append(p["key"])
        best: dict = {}
        for (group, code, desc), keys in notes.items():           # cùng mã nhiều câu: lấy câu có trên nhiều tờ nhất
            if (group, code) not in best or len(keys) > len(best[(group, code)][1]):
                best[(group, code)] = (desc, keys)
        for (group, code), (desc, keys) in best.items():
            g = out.setdefault(group, {})
            if code not in g or g[code]["source"] != "bang_ky_hieu":
                g[code] = {"desc": desc, "source": "ghi_chu", "sheets": sorted(set(keys))[:6], "side": side}
    for g in out.values():
        for v in g.values():
            v["flow"] = flow_of_description(v["desc"], flows)
    return out


def resolve_code(code: str, group: str, dictionary: dict, fallback: dict) -> tuple[str, str]:
    """(luồng, cách giải) của một mã hệ ghi trên nhãn của một tờ thuộc bộ môn `group`.
    Thử lần lượt: đúng mã trong bản vẽ -> mã gốc trước dấu - hoặc . -> họ mã (mọi mã `GỐC-x` của bản vẽ cùng một luồng) -> hồ sơ dự án."""
    g = dictionary.get(group) or {}
    base = re.split(r"[-.]", code)[0]
    for cand, how in ((code, "ban_ve"), (base, "ban_ve_ma_goc")):
        d = g.get(cand)
        if d and d["flow"]:
            return d["flow"], how
    family = {v["flow"] for k, v in g.items() if k.startswith(base + "-") and v["flow"]}
    if len(family) == 1:
        return family.pop(), "ban_ve_ho_ma"
    if code in fallback:
        return fallback[code], "ho_so"
    return "", ""


def read_sheet(items: list, group: str, flows: dict, limit_x: float = 1e9, dictionary: dict | None = None) -> Counter:
    """Đếm nhãn một tờ. Khoá = (luồng hệ, loại, mã hệ, cỡ)."""
    out: Counter = Counter()
    bi: dict = defaultdict(Counter)                       # nhãn song ngữ: (khoá) -> {vi: n, en: n}
    fallback, default, dictionary = flows.get("pipe_system", {}), flows.get("pipe_default_by_group", {}), dictionary or {}
    duct_flow = flows.get("duct_by_group", {}).get(group)
    cont_flow = flows.get("containment_by_group", {}).get(group)
    for i in items:
        if (i[1] + i[3]) / 2 >= limit_x:
            continue
        t = equipment._txt(i)
        if len(t) > 120:
            continue
        hit = False
        for m in _PIPE_SYS.finditer(t):
            code = m.group(2)
            out[(resolve_code(code, group, dictionary, fallback)[0] or default.get(group) or NO_FLOW, "ong", code, f"DN{m.group(1)}")] += 1
            hit = True
        if hit:
            continue
        m = _PIPE_PRE.search(t)
        if m:
            out[(resolve_code(m.group(1), group, dictionary, fallback)[0] or NO_FLOW, "ong", m.group(1), f"DN{m.group(2)}")] += 1
            continue
        m = _PIPE_BARE.match(t)
        if m:
            out[(default.get(group, NO_FLOW), "ong", "", f"DN{m.group(1)}")] += 1
            continue
        m = _REFRIG.match(t)
        if m and group == "HVAC":
            out[(flows.get("refrigerant_flow", NO_FLOW), "gas_lanh", "", f"Ø{m.group(1)}/{m.group(2)}")] += 1
            continue
        m = _DUCT.match(t)
        if m and duct_flow:
            out[(duct_flow, "ong_gio", (m.group(3) or "").replace(" ", ""), f"{m.group(1)}x{m.group(2)}")] += 1
            continue
        if cont_flow:
            m = _TRAY.search(t)
            if m:
                kind, lang = _TRAY_KIND[m.group(1)]
                bi[(cont_flow, "thang_mang", kind, f"W{m.group(2)}xH{m.group(3)}")][lang] += 1
                continue
            m = _BUS.search(t)
            if m:
                bi[(cont_flow, "busduct", "Busduct", f"{m.group(1) or m.group(2)}A")]["vi" if _VI.search(t) else "en"] += 1
    for k, c in bi.items():
        out[k] += max(c.values())
    return out


def _panel(tag: str) -> str:
    return tag.split("/")[0]


def run(job_dir: Path) -> dict:
    """Dựng <job>/systems.json. Cần equipment.json (chạy lõi equipment trước; thiếu thì tự chạy)."""
    job_dir = Path(job_dir)
    prof = equipment.load_profile()
    flows = prof.get("system_flows") or {}
    meta = json.loads((job_dir / "job.json").read_text(encoding="utf-8"))
    pairs = json.loads((job_dir / "pairs.json").read_text(encoding="utf-8"))["pairs"]
    eq_path = job_dir / "equipment.json"
    eq = json.loads(eq_path.read_text(encoding="utf-8")) if eq_path.is_file() else equipment.run(job_dir)
    by_key = {p["key"]: p for p in pairs}
    fam_flow, major = flows.get("family_flow", {}), set(flows.get("major_prefixes", []))

    dictionary = pipe_dictionary(job_dir, pairs, meta, flows)
    sheet_rows: dict = {"old": {}, "new": {}}
    for p in pairs:
        for side in ("old", "new"):
            row = p.get(side)
            if not row or row.get("plot_error"):
                continue
            c = read_sheet(equipment._items(meta[side], row), p["group"], flows, row.get("strip_x0") or 1e9, dictionary)
            for e in eq["sheets"][side].get(p["key"], []):                 # thiết bị: mỗi mã một dòng, n = số lần xuất hiện
                c[(fam_flow.get(e["family"], NO_FLOW), "thiet_bi", e["family"], _panel(e["tag"]) if e["family"] == equipment.PANEL_FAMILY else e["tag"])] += 1
            if c:
                sheet_rows[side][p["key"]] = c

    # 1. bảng dòng phẳng (cho dataset) + tổng theo luồng: 'paired' = chỉ tờ có ở cả hai bộ, 'all' = mọi tờ của bộ đó
    rows, tot = [], defaultdict(lambda: {"paired": {"old": 0, "new": 0}, "all": {"old": 0, "new": 0}})
    for side in ("old", "new"):
        for key, c in sheet_rows[side].items():
            paired = by_key[key]["status"] in PAIRED
            for (flow, cls, system, size), n in sorted(c.items()):
                rows.append({"side": side, "key": key, "flow": flow, "cls": cls, "system": system, "size": size, "n": n})
                t = tot[(flow, cls, system, size)]
                t["all"][side] += n
                if paired:
                    t["paired"][side] += n

    flows_out: dict = {}
    for (flow, cls, system, size), t in tot.items():
        f = flows_out.setdefault(flow, {"flow": flow, "classes": {}, "sheets": {"old": set(), "new": set()}})
        c = f["classes"].setdefault(cls, {"n_labels": {"paired_old": 0, "paired_new": 0, "all_old": 0, "all_new": 0}, "sizes": []})
        if cls == "thiet_bi":                                              # thiết bị: đếm MÃ, không liệt kê từng mã ở đây
            for scope in ("paired", "all"):
                for side in ("old", "new"):
                    c["n_labels"][f"{scope}_{side}"] += 1 if t[scope][side] else 0
            continue
        for scope in ("paired", "all"):
            for side in ("old", "new"):
                c["n_labels"][f"{scope}_{side}"] += t[scope][side]
        c["sizes"].append({"system": system, "size": size, "paired_old": t["paired"]["old"], "paired_new": t["paired"]["new"],
                           "all_old": t["all"]["old"], "all_new": t["all"]["new"]})
    for r in rows:
        flows_out[r["flow"]]["sheets"][r["side"]].add(r["key"])
    for f in flows_out.values():
        f["n_sheets"] = {s: len(v) for s, v in f.pop("sheets").items()}
        for c in f["classes"].values():
            c["sizes"].sort(key=lambda s: (s["system"], int(re.search(r"\d+", s["size"]).group()), s["size"]))
            c["n_sizes_changed"] = sum(1 for s in c["sizes"] if s["paired_old"] != s["paired_new"])

    # 2. từng cặp tờ: dòng nào đổi số nhãn
    by_pair = {}
    for p in pairs:
        if p["status"] not in PAIRED:
            continue
        o, n = sheet_rows["old"].get(p["key"], Counter()), sheet_rows["new"].get(p["key"], Counter())
        d = [{"flow": k[0], "cls": k[1], "system": k[2], "size": k[3], "old": o.get(k, 0), "new": n.get(k, 0)}
             for k in sorted(set(o) | set(n)) if o.get(k, 0) != n.get(k, 0) and k[1] != "thiet_bi"]
        if d:
            by_pair[p["key"]] = d

    # 3. tủ điện trên SƠ ĐỒ NGUYÊN LÝ ĐIỆN
    sld = {}
    for side in ("old", "new"):
        per, allp, placed = {}, set(), set()
        for key, eqs in eq["sheets"][side].items():
            p = by_key[key]
            if p["group"] != equipment.ELEC_GROUP or p["kind"] != "so_do_nguyen_ly" or p["status"] == "ngoai_pham_vi":
                continue
            pan = {_panel(e["tag"]) for e in eqs if e["family"] == equipment.PANEL_FAMILY}
            if pan:
                per[key] = len(pan)
                allp.update(pan)
                placed.update(_panel(e["tag"]) for e in eqs if e["family"] == equipment.PANEL_FAMILY and not e.get("ref"))
        sld[side] = {"n_sheets": len(per), "n_panels": len(allp), "n_placed": len(placed), "n_ref_only": len(allp - placed),
                     "per_sheet": per, "panels": sorted(allp)}
    panels = {"old": {k: v for k, v in sld["old"].items() if k != "panels"}, "new": {k: v for k, v in sld["new"].items() if k != "panels"},
              "added": sorted(set(sld["new"]["panels"]) - set(sld["old"]["panels"])),
              "removed": sorted(set(sld["old"]["panels"]) - set(sld["new"]["panels"])),
              "prefix_new": dict(Counter(t.split("-")[0] for t in sld["new"]["panels"]).most_common()),
              "prefix_old": dict(Counter(t.split("-")[0] for t in sld["old"]["panels"]).most_common())}

    # 4. thiết bị lớn: mã, họ, có ở bộ nào, trên tờ nào
    reg: dict = {}
    for side in ("old", "new"):
        for key, eqs in eq["sheets"][side].items():
            if by_key[key]["status"] == "ngoai_pham_vi":
                continue
            for e in eqs:
                if e["prefix"] in major:
                    r = reg.setdefault(e["tag"], {"tag": e["tag"], "prefix": e["prefix"], "family": e["family"],
                                                  "flow": fam_flow.get(e["family"], NO_FLOW), "old": set(), "new": set()})
                    r[side].add(key)
    major_rows = []
    for r in sorted(reg.values(), key=lambda r: (r["family"], r["tag"])):
        r["change"] = "giu" if r["old"] and r["new"] else "them" if r["new"] else "bo"
        r["old"], r["new"] = sorted(r["old"])[:8], sorted(r["new"])[:8]
        major_rows.append(r)

    codes, how_used = Counter(), {}
    for r in rows:
        if r["cls"] == "ong" and r["system"]:
            flow, how = resolve_code(r["system"], by_key[r["key"]]["group"], dictionary, flows.get("pipe_system", {}))
            if not flow:
                codes[r["system"]] += r["n"]
            else:
                h = how_used.setdefault(r["system"], {"code": r["system"], "flow": flow, "how": how, "n_labels": 0})
                h["n_labels"] += r["n"]
    out = {"flows": sorted(flows_out.values(), key=lambda f: f["flow"]), "by_pair": by_pair, "panels_sld": panels,
           "major": major_rows, "major_summary": dict(Counter((r["family"], r["change"]) for r in major_rows).most_common()) and
           [{"family": f, "change": c, "n": n} for (f, c), n in sorted(Counter((r["family"], r["change"]) for r in major_rows).items())],
           "unclassified_pipe_codes": dict(codes.most_common()), "rows": rows,
           "pipe_dictionary": dictionary, "pipe_codes_resolved": sorted(how_used.values(), key=lambda h: -h["n_labels"]),
           "n_rows": len(rows), "n_sheets": {s: len(v) for s, v in sheet_rows.items()}}
    (job_dir / "systems.json").write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    return out
