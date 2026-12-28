"""THIẾT BỊ THEO MÃ — quạt, FCU, VRV, AHU, tủ điện… : mỗi mã thiết bị ở đâu, thông số gì, gắn với đoạn ống nào, cũ khác mới ra sao.

Giải thuật (tất định, không đoán):
  1. Nhãn thiết bị = chữ khớp  <TIỀN TỐ>-<khu>-<tầng>-<số>  với tiền tố khai trong hồ sơ dự án (profiles/tokens.json ›
     equipment_prefixes). Chữ có dấu cách như "PAU ROOM", "CDU PANEL" không phải mã thiết bị.
     Hai dạng xuất hiện:
       ĐẶT       cả dòng chữ là một mã, kể cả mã gộp `FCU-O-22-1~5`, `CEAF-G-B1-1A,1B`, `BP-H-LMR-01/02/03/04`
                 (giữ nguyên như bản vẽ ghi; `units` = số thiết bị mà mã gộp đó chỉ tới);
       NHẮC TỚI  mã nằm trong một câu dẫn — `TO MSB-2-C`, `BUSDUCT AL 2500A FROM MSB-6-H1 TO LEVEL 22` (`ref: true`).
                 Mã nhắc tới vẫn tính là CÓ trên tờ, nhưng không nhận thông số / đoạn ống / mây.
  2. THÔNG SỐ của một thiết bị = các dòng chữ có đơn vị (l/s, Pa, kW, kVA…) nằm trong bán kính ATTR_R quanh nhãn.
  3. ĐOẠN của một thiết bị = các nhãn cỡ ống gió / ống nước (hồ sơ dự án + hồ sơ của các Revit agent trong
     profiles/agents/) mà thiết bị đó là thiết bị GẦN NHẤT, trong bán kính SEG_R. Mỗi nhãn cỡ thuộc đúng một thiết bị.
  3b. LUỒNG GIÓ của một thiết bị = các nhãn E/A, O/A, S/A… nằm trong ATTR_R (sơ đồ PRJ không ghi lưu lượng cạnh quạt,
     chỉ ghi loại gió). NGUỒN CẤP = mã tủ có số lộ (DB-H-23/P7) gần nhất trong FEED_R trên bản vẽ điện.
  3c. PHỐI HỢP BỘ MÔN: thiết bị cơ có trên bản vẽ cơ mà không có trên bản vẽ điện của cùng bộ phát hành, và ngược lại.
  4. So cũ | mới theo MÃ: mã thêm, mã bỏ, mã đổi thông số, mã đổi đoạn — ở mức từng cặp tờ và mức cả bộ phát hành.

Bước 3 là gán theo khoảng cách trên giấy, không phải theo tuyến ống thật: trên sơ đồ nguyên lý nó đúng với nhãn đặt
cạnh thiết bị; trên mặt bằng dày đặc phải coi là gợi ý.
"""
from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from pathlib import Path

from . import extract
from .config import PROFILE_DIR, tokens

ATTR_R = 70.0        # pt — thông số đặt sát nhãn thiết bị
SEG_R = 150.0        # pt — nhãn cỡ ống xa hơn nữa thì không gán cho thiết bị nào
FEED_R = 45.0        # pt — mã tủ có số lộ đặt sát thiết bị trên mặt bằng điện
_STREAM = re.compile(r"^[A-Z]{1,3}/[A-Z]$")          # E/A · O/A · S/A · F/A · T/A · K/A
PANEL_FAMILY = "Tủ điện"
ELEC_GROUP = "Điện"
IN_SCOPE = ("co_thay_doi", "doi_so", "khong_doi_noi_dung")   # tờ có ở cả hai bộ
_WS = re.compile(r"\s+")


def load_profile() -> dict:
    prof = tokens()
    pre = sorted(prof["equipment_prefixes"], key=len, reverse=True)
    alt = "|".join(map(re.escape, pre))
    prof["_tag"] = re.compile(r"^(" + alt + r")((?:-[A-Z0-9/.~,]{1,14}){1,6})$")
    prof["_tag_in"] = re.compile(r"(?<![A-Z0-9/.~,-])(" + alt + r")((?:-[A-Z0-9/.]{1,14}){1,6})(?![A-Z0-9-])")   # mã nằm trong câu
    prof["_attr"] = re.compile(prof.get("equipment_attr_regex") or r"\d\s*(?:L/S|KW|PA|KVA)\b", re.I)
    fam = {}
    for name, pres in (prof.get("equipment_families") or {}).items():
        if not name.startswith("_"):
            fam.update({p: name for p in pres})
    prof["_family"] = fam
    # nhãn cỡ ống: mẫu của dự án + mẫu của các Revit agent (pdf-drawing-extract/profiles), mã hệ lấy từ alias của agent
    size, alias = [re.compile(p, re.I) for k in ("pipe", "duct") for p in prof["patterns"].get(k, [])], {}
    for f in sorted((PROFILE_DIR / "agents").glob("*.json")):
        if f.name == "NGUON.json":
            continue
        d = json.loads(f.read_text(encoding="utf-8"))
        size += [re.compile(r["pattern"], re.I) for r in d.get("label_rules", []) if "size" in r]
        alias.update({k.upper(): v.get("code") or k for k, v in (d.get("aliases") or {}).items()})
    prof["_size"], prof["_alias"] = size, alias
    return prof


def _txt(i) -> str:
    return _WS.sub(" ", i[0]).strip().upper()


def system_of(label: str, alias: dict) -> str:
    """Mã hệ của một nhãn cỡ ống: 'DN20-HW' -> HW · '600x400 SAD' -> SA (alias của agent ACMV) · '' nếu nhãn không ghi hệ."""
    for tok in re.findall(r"[A-Z]{2,5}(?:-[A-Z]{1,2})?", label):
        if tok != "DN" and tok in alias:                     # "DN" là đơn vị cỡ ống của mọi hệ, không phải mã hệ
            return alias[tok]
    m = re.search(r"DN\s*\d{2,4}\s*-\s*((?:EX-)?[A-Z]{2,5})", label)
    return m.group(1) if m else ""


def units_of(tag: str) -> int:
    """Số thiết bị mà một mã (có thể là mã gộp) chỉ tới: `…-1~5` và `…-1...8` là dải, `…-1A,1B` và `…-01/02/03` là danh sách."""
    last = tag.rsplit("-", 1)[-1]
    m = re.fullmatch(r"(\d+)(?:~|\.\.\.)(\d+)", last)
    if m and 0 < int(m.group(2)) - int(m.group(1)) < 200:
        return int(m.group(2)) - int(m.group(1)) + 1
    parts = [x for x in re.split(r"[,/]", last) if x]
    return len(parts) if len(parts) > 1 and "/P" not in tag and all(len(x) <= 4 for x in parts) else 1


def read_sheet(items: list, prof: dict, limit_x: float = 1e9) -> list[dict]:
    """Mọi thiết bị trên một tờ: mã, tiền tố, họ, vị trí, thông số, đoạn (nhãn cỡ ống gán theo thiết bị gần nhất)."""
    body = [i for i in items if (i[1] + i[3]) / 2 < limit_x]
    eq, sizes, attrs, streams = [], [], [], []
    refs = []
    for i in body:
        t = _txt(i)
        cx, cy = (i[1] + i[3]) / 2, (i[2] + i[4]) / 2
        m = prof["_tag"].match(t) if len(t) <= 60 else None
        if m is None and len(t) <= 200:                      # mã nằm trong câu dẫn: ghi là NHẮC TỚI, rồi xét tiếp dòng đó như thường
            for r in prof["_tag_in"].finditer(t):
                refs.append({"tag": r.group(0), "prefix": r.group(1), "family": prof["_family"].get(r.group(1), "Khác"),
                             "x": round(cx, 1), "y": round(cy, 1), "attrs": [], "segments": [], "streams": [], "feed": "",
                             "units": units_of(r.group(0)), "ref": True, "context": t[:80]})
        if len(t) > 60:
            continue
        if m:
            eq.append({"tag": t, "prefix": m.group(1), "family": prof["_family"].get(m.group(1), "Khác"),
                       "x": round(cx, 1), "y": round(cy, 1), "attrs": [], "segments": [], "streams": [], "feed": "",
                       "units": units_of(t), "ref": False})
        elif any(p.search(t) for p in prof["_size"]):
            sizes.append((t, cx, cy))
        elif _STREAM.match(t):
            streams.append((t, cx, cy))
        elif prof["_attr"].search(t):
            attrs.append((t, cx, cy))
    if not eq:
        return refs
    for pool, key, radius in ((attrs, "attrs", ATTR_R), (sizes, "segments", SEG_R), (streams, "streams", ATTR_R)):
        for t, x, y in pool:                                 # mỗi nhãn thuộc về đúng MỘT thiết bị: thiết bị gần nhất
            d, e = min((((e["x"] - x) ** 2 + (e["y"] - y) ** 2) ** 0.5, n) for n, e in enumerate(eq))
            if d <= radius:
                eq[e][key].append({"size": t, "system": system_of(t, prof["_alias"])} if key == "segments" else t)
    feeders = [e for e in eq if e["family"] == PANEL_FAMILY and "/" in e["tag"]]
    for e in eq:
        if feeders and e["family"] != PANEL_FAMILY:
            d, f = min((((f["x"] - e["x"]) ** 2 + (f["y"] - e["y"]) ** 2) ** 0.5, f["tag"]) for f in feeders)
            if d <= FEED_R:
                e["feed"] = f
        e["streams"] = sorted(set(e["streams"]))
        e["attrs"].sort()
        e["segments"].sort(key=lambda s: (s["system"], s["size"]))
    return eq + refs


def _merge(instances: list[dict]) -> dict:
    """Gộp các lần xuất hiện của cùng một mã trên một tờ / một bộ: số lần, thông số, đoạn (đếm theo cỡ)."""
    out: dict = {}
    for e in instances:
        o = out.setdefault(e["tag"], {"tag": e["tag"], "prefix": e["prefix"], "family": e["family"], "n": 0,
                                      "attrs": Counter(), "segments": Counter(), "feeds": set(), "streams": set()})
        if e.get("ref"):                                     # nhắc tới: có mặt, không tính vào số lần đặt
            continue
        o["n"] += 1
        o["streams"].update(e.get("streams") or [])
        if e.get("feed"):
            o["feeds"].add(e["feed"])
        o["attrs"].update(e["attrs"])
        o["segments"].update(f'{s["size"]}' for s in e["segments"])
    return out


def diff_tags(old: dict, new: dict) -> dict:
    """So hai bảng thiết bị (đã gộp theo mã)."""
    added = sorted(set(new) - set(old))
    removed = sorted(set(old) - set(new))
    changed = []
    for tag in sorted(set(old) & set(new)):
        o, n = old[tag], new[tag]
        da = {"old": sorted((o["attrs"] - n["attrs"]).elements()), "new": sorted((n["attrs"] - o["attrs"]).elements())}
        ds = {"old": sorted((o["segments"] - n["segments"]).elements()), "new": sorted((n["segments"] - o["segments"]).elements())}
        df = {"old": sorted(o["feeds"] - n["feeds"]), "new": sorted(n["feeds"] - o["feeds"])}
        if da["old"] or da["new"] or ds["old"] or ds["new"] or df["old"] or df["new"] or (o["n"] != n["n"] and o["n"] and n["n"]):
            changed.append({"tag": tag, "family": n["family"], "n_old": o["n"], "n_new": n["n"], "attrs": da, "segments": ds, "feeds": df})
    return {"added": added, "removed": removed, "changed": changed, "n_old": len(old), "n_new": len(new),
            "n_same": len(set(old) & set(new)) - len(changed)}


def nearest_tag(eqs: list[dict], box, radius: float = SEG_R) -> str:
    """Mã thiết bị gần tâm một khung nhất (để gắn điểm thay đổi / mây đánh dấu vào thiết bị). '' nếu không có trong bán kính."""
    eqs = [e for e in eqs or [] if not e.get("ref")]         # chỉ thiết bị ĐẶT trên tờ mới có vị trí của riêng nó
    if not eqs:
        return ""
    x, y = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
    d, tag = min((((e["x"] - x) ** 2 + (e["y"] - y) ** 2) ** 0.5, e["tag"]) for e in eqs)
    return tag if d <= radius else ""


def coordination(sheets_side: dict, group_of: dict) -> list[dict]:
    """Thiết bị cơ (không phải tủ điện) của MỘT bộ phát hành: có trên bản vẽ bộ môn nào. Chỉ trả mã lệch giữa cơ và điện."""
    seen: dict = {}
    for key, eqs in sheets_side.items():
        for e in eqs:
            if e["family"] in (PANEL_FAMILY, "ELV / điều khiển", "Khác"):
                continue
            s = seen.setdefault(e["tag"], {"tag": e["tag"], "family": e["family"], "groups": defaultdict(set)})
            s["groups"][group_of.get(key, "")].add(key)
    out = []
    for s in seen.values():
        elec = sorted(s["groups"].get(ELEC_GROUP, ()))
        mech = sorted(k for g, ks in s["groups"].items() if g != ELEC_GROUP for k in ks)
        if bool(elec) != bool(mech):
            out.append({"tag": s["tag"], "family": s["family"], "missing": "dien" if mech else "co",
                        "sheets": (mech or elec)[:6]})
    return sorted(out, key=lambda r: (r["family"], r["tag"]))


def _items(root: str, row: dict) -> list:
    data = extract.read_pdf(Path(root) / row["rel"], sha=row["sha256"])
    return [i for i in data["pages"][0]["items"] if i[5] != extract.SRC_XREF]


def run(job_dir: Path) -> dict:
    """Dựng <job>/equipment.json: thiết bị từng tờ, so từng cặp tờ, và sổ thiết bị cả bộ cũ | mới theo họ hệ thống."""
    job_dir = Path(job_dir)
    prof = load_profile()
    meta = json.loads((job_dir / "job.json").read_text(encoding="utf-8"))
    pairs = json.loads((job_dir / "pairs.json").read_text(encoding="utf-8"))["pairs"]
    sheets, register = {"old": {}, "new": {}}, {"old": defaultdict(list), "new": defaultdict(list)}
    for p in pairs:
        for side in ("old", "new"):
            row = p.get(side)
            if not row or row.get("plot_error") or p["group"] == "Kiến trúc":      # RCP trên tờ kiến trúc là mặt bằng trần, không phải tủ điều khiển; tờ cũ ngoài phạm vi vẫn vào SỔ bộ cũ, để không báo "thêm" oan
                continue
            eq = read_sheet(_items(meta[side], row), prof, row.get("strip_x0") or 1e9)
            if eq:
                sheets[side][p["key"]] = eq
                for e in eq:
                    register[side][e["tag"]].append(p["key"])
    status = {p["key"]: p["status"] for p in pairs}
    by_pair = {}
    for p in pairs:
        if p.get("old") and p.get("new") and (p["key"] in sheets["old"] or p["key"] in sheets["new"]):
            d = diff_tags(_merge(sheets["old"].get(p["key"], [])), _merge(sheets["new"].get(p["key"], [])))
            if d["added"] or d["removed"] or d["changed"]:
                by_pair[p["key"]] = {**d, "group": p["group"], "kind": p["kind"], "levels": p.get("levels", "")}
    # sổ thiết bị cả bộ: mã có ở bất kỳ tờ nào của bộ đó (trong phạm vi so)
    fam_of = {}
    for side in ("old", "new"):
        for eqs in sheets[side].values():
            for e in eqs:
                fam_of[e["tag"]] = (e["family"], e["prefix"])
    families: dict = {}
    for tag, (fam, pre) in fam_of.items():
        f = families.setdefault(fam, {"family": fam, "prefixes": Counter(), "n_old": 0, "n_old_in_scope": 0, "n_new": 0, "added": [], "removed": []})
        o, n = tag in register["old"], tag in register["new"]
        f["prefixes"][pre] += 1
        f["n_old"] += o
        f["n_new"] += n
        if o and any(status.get(k) != "ngoai_pham_vi" for k in register["old"][tag]):
            f["n_old_in_scope"] += 1
        if n and not o:
            where = sorted(set(register["new"][tag]))
            if all(status.get(k) == "khong_doc_duoc" for k in where):      # tờ ứng ở bộ cũ hỏng: không biết có mới thật không
                continue
            f["added"].append({"tag": tag, "sheets": where[:6],
                               "where": "to_da_ghep" if any(status.get(k) in IN_SCOPE for k in where) else "to_moi"})
        if o and not n:
            where = sorted(set(register["old"][tag]))
            st = {status.get(k) for k in where}
            if st == {"khong_doc_duoc"}:
                continue
            f["removed"].append({"tag": tag, "sheets": where[:6],
                                 "where": "to_da_ghep" if st & set(IN_SCOPE) else "to_bo" if "bo" in st else "ngoai_pham_vi"})
    for f in families.values():
        f["prefixes"] = dict(f["prefixes"].most_common())
        f["added"].sort(key=lambda x: x["tag"])
        f["removed"].sort(key=lambda x: x["tag"])
        f["added_where"] = dict(Counter(x["where"] for x in f["added"]))
        f["removed_where"] = dict(Counter(x["where"] for x in f["removed"]))
        f["changed"] = sorted(({"sheet": k, **c} for k, d in by_pair.items() for c in d["changed"] if c["family"] == f["family"]),
                              key=lambda c: (c["tag"], c["sheet"]))
    out = {"params": {"attr_radius_pt": ATTR_R, "segment_radius_pt": SEG_R, "n_prefixes": len(prof["equipment_prefixes"])},
           "n_sheets": {s: len(v) for s, v in sheets.items()},
           "n_tags": {s: len(register[s]) for s in ("old", "new")},
           "families": sorted(families.values(), key=lambda f: -(f["n_old"] + f["n_new"])),
           "by_pair": by_pair,
           "coordination": {s: coordination(sheets[s], {p["key"]: p["group"] for p in pairs}) for s in ("old", "new")},
           "sheets": {s: {k: v for k, v in d.items()} for s, d in sheets.items()}}
    (job_dir / "equipment.json").write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    return out
