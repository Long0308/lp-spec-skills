# -*- coding: utf-8 -*-
"""ĐỌC MẶT BẰNG CƠ ĐIỆN của một căn (bước `mat-bang`): DWG, DXF hoặc PDF -> một JSON nút + cạnh, kèm mặt bằng TOP nhiều hệ (SVG).

  plan_source   đọc nguồn, tách khung bộ môn, dời về một gốc
  plan_symbols  ký hiệu theo hình, thiết bị trên nền kiến trúc
  plan_network  mạng tuyến, trục đứng, hướng chảy, vai, cỡ, chỗ đè
  plan_share    ống của căn nào khi hai căn chung trục vẽ kèm ống của nhau
  plan_space    bản đồ không gian: tường, phòng, cửa, bê tông, hộp trục, hướng về trục
  plan_graph    khuôn nút + cạnh
  plan_view     SVG, bảng tổng hợp
  plan_store    kho nhớ theo căn, chạy cả dự án, trục dùng chung

Lõi cũ được gọi: engines (đọc CAD), extract + fastpdf + electrical.clusters (đọc PDF), systems (mã hệ trong nhãn), electrical_shop.split_faces + electrical_route (tuyến
và tường), symbols (hình lặp chưa nhận), equipment (mã thiết bị trong chữ), fittings (phụ kiện suy từ mạng), riser_stack (sơ đồ nguyên lý, ở plan_store).
Tên lớp, màu, ký hiệu, thiết bị đều là dữ liệu của HỒ SƠ DỰ ÁN; mã không biết tên lớp nào.
"""
from __future__ import annotations

import json
import math
import re
import time
from collections import Counter, defaultdict
from functools import lru_cache
from pathlib import Path

from . import __version__, plan_graph, plan_network, plan_share, plan_source, plan_symbols
from .config import PROFILE_DIR, _merge, tokens
from .plan_graph import Graph, r1
from .plan_source import LINES, TEXTS, bbox, centre, gap_to_box, inside

DEFAULT_PROFILE = PROFILE_DIR / "mat-bang" / "mac-dinh.json"
SHEET_MM = 50 * 25.4 / 72             # mm thật trên một điểm giấy ở 1:50: các lõi cũ đặt ngưỡng bằng điểm PDF


def profile(path: str | Path | None) -> dict:
    """Hồ sơ dự án trộn đè lên mặc định. Thiếu mục `he` thì không biết nét nào là ống: báo lỗi, không đoán."""
    base = json.loads(DEFAULT_PROFILE.read_text(encoding="utf-8"))
    if not path:
        raise ValueError("cần hồ sơ dự án (tệp JSON khai lớp → hệ, ký hiệu); mẫu ở profiles/mat-bang/mau.json")
    own = json.loads(Path(path).read_text(encoding="utf-8"))
    prof = _merge(base, own)
    if not prof["he"]:
        raise ValueError(f"hồ sơ {Path(path).name} chưa khai mục 'he' (lớp, màu hoặc kiểu nét nào là hệ nào)")
    for s in prof["ky_hieu"]:
        if s.get("loai") not in plan_symbols.KINDS or s.get("khop") not in ("khoi", "net_roi", "vong_tron", "duong_cong"):
            raise ValueError(f"dấu hiệu '{s.get('ma')}' trong hồ sơ sai 'loai' hoặc 'khop'")
    prof["_sha"] = plan_source.digest(json.dumps(prof, ensure_ascii=False, sort_keys=True))
    return prof


def system_finder(prof: dict):
    """Hàm (thực thể) -> (bộ môn, hệ) theo luật của hồ sơ, luật khai trước thắng. Luật: `lop_rx`, `etype`, `mau_aci`, `mau_rgb`, `kieu_net_rx`; mọi điều kiện có mặt phải đúng."""
    rules = [(h["bo_mon"], h["ma"], r) for h in prof["he"] for r in h.get("luat") or []]

    @lru_cache(maxsize=None)
    def look(lop, t, mau, net):
        for disc, code, r in rules:
            if "lop_rx" in r and not re.search(r["lop_rx"], lop):
                continue
            if "etype" in r and t not in r["etype"]:
                continue
            if "mau_aci" in r and mau not in r["mau_aci"]:
                continue
            if "mau_rgb" in r and not _near_rgb(mau, r["mau_rgb"], r.get("sai_mau", 24)):
                continue
            if "kieu_net_rx" in r and not re.search(r["kieu_net_rx"], net or ""):
                continue
            return disc, code
        return "", ""
    return lambda e: look(e["lop"], e["t"], e["mau"], e["net"])


def _near_rgb(have, want: list, tol: int) -> bool:
    if not isinstance(have, str) or not have.startswith("#"):
        return False
    rgb = lambda s: [int(s[i:i + 2], 16) for i in (1, 3, 5)]
    return any(max(abs(a - b) for a, b in zip(rgb(have), rgb(w))) <= tol for w in want)


# ------------------------------------------------------------------ từng phần

def _lines(ents: list, systems, used: set) -> list:
    """Nét tim rời trên lớp của một hệ, tách từng đoạn thẳng; nét trùng khít bỏ một."""
    out, seen = [], set()
    for e in ents:
        if e["khoi"] or e["nen"] or e["t"] not in LINES or e["id"] in used:
            continue
        disc, code = systems(e)
        if not code:
            continue
        pts = e["p"] + (e["p"][:1] if e["kin"] and e["p"] and e["p"][0] != e["p"][-1] else [])
        for n, (a, b) in enumerate(zip(pts, pts[1:])):
            key = (e["k"], code, *sorted(((round(a[0]), round(a[1])), (round(b[0]), round(b[1])))))
            if math.dist(a, b) < 1 or key in seen:
                continue
            seen.add(key)
            out.append({"id": f"{e['id']}.{n}", "bo_mon": disc, "he": code, "a": a, "b": b, "lop": e["lop"], "mau": e["mau"], "net": e["net"], "k": e["k"]})
    near = plan_symbols.seg_dist                                        # nét nằm trọn trên một nét dài hơn cùng hệ là nét vẽ chồng: giữ nét dài
    return [s for n, s in enumerate(out) if not any(o is not s and o["k"] == s["k"] and o["he"] == s["he"] and near(s["a"], o["a"], o["b"])[0] < 1 and near(s["b"], o["a"], o["b"])[0] < 1
                                                    and (math.dist(o["a"], o["b"]), -m) > (math.dist(s["a"], s["b"]), -n) for m, o in enumerate(out))]


def _labels(ents: list, prof: dict) -> list:
    """Nhãn cỡ ống ngoài block, theo các mẫu chữ của hồ sơ (cỡ trước hệ hoặc hệ trước cỡ)."""
    pats, alias, out = [re.compile(p, re.I) for p in prof["nhan"]["mau"]], prof["nhan"]["doi_ma"], []
    for e in ents:
        if e["t"] not in TEXTS or e["khoi"] or e["nen"] or not e["chu"]:
            continue
        for line in re.split(r"[\r\n]+", e["chu"]):
            m = next((m for p in pats if (m := p.search(line.strip()))), None)
            if m:
                code = (m["he"] or "").upper()
                out.append({"chu": line.strip(), "dn": int(m["dn"]), "he": alias.get(code, code), "he_ghi": code, "xy": centre(e["bb"]), "bb": e["bb"], "goc": e["goc"], "k": e["k"], "handle": e["id"], "lop": e["lop"]})
    return out


def _codes(prof: dict, codes) -> tuple[dict, list]:
    """Mã hệ -> luồng, giải bằng `systems.resolve_code`: từ điển là phần mô tả hệ của hồ sơ, sau đó tới từ điển chung profiles/tokens.json."""
    from . import systems
    flows = tokens().get("system_flows") or {}
    group = prof["nhan"]["nhom_tu_dien"]
    words = {group: {h["ma"]: {"desc": h.get("mo_ta", ""), "flow": h.get("luong") or systems.flow_of_description(h.get("mo_ta", ""), flows)} for h in prof["he"]}}
    out, miss = {}, []
    for c in sorted({c for c in codes if c}):
        flow, how = systems.resolve_code(c, group, words, flows.get("pipe_system", {}))
        out[c] = {"luong": flow, "cach": how}
        if not flow:
            miss.append(c)
    return out, miss


def _tags(ents: list) -> list:
    """Mã thiết bị ghi bằng chữ (FCU, quạt…): `equipment.read_sheet` trên chữ của mặt bằng, toạ độ đổi sang điểm giấy 1:50."""
    from . import equipment
    items = [[e["chu"], *(v / SHEET_MM for v in e["bb"]), "t"] for e in ents if e["t"] in TEXTS and e["chu"] and not e["nen"]]
    return [{**t, "xy": (t["x"] * SHEET_MM, t["y"] * SHEET_MM)} for t in equipment.read_sheet(items, equipment.load_profile()) if not t["ref"]] if items else []


def _unknown_shapes(ents: list, symbols_found: list) -> list:
    """Hình lặp lại mà bảng ký hiệu chưa có, gom bằng `symbols.groups_of`: để người dùng chỉ một cái rồi học dấu hiệu."""
    from . import symbols
    known = {s["handle"] for s in symbols_found}
    strokes = []
    for e in ents:
        if e["khoi"] and not e["nen"] and not known & set(e["chen"]) and e["t"] not in plan_symbols.IGNORE and len(e["p"]) >= 2:
            pts = [(q[0] / SHEET_MM, q[1] / SHEET_MM) for q in e["p"]]
            strokes.append({"pts": pts, "box": bbox(pts), "layer": e["lop"], "fill": e["t"] == "HATCH"})
    if not strokes or len(strokes) > 20000:
        return []
    fam = {"layer_rx": "", "min_mm": 30, "max_mm": 1500, "min_repeat": 2, "fill": True, "closed": False, "on_pipe": False}
    found, _ = symbols.groups_of(strokes, [], [], fam, symbols.settings(), SHEET_MM)
    return [{"lop": g["layer"], "so_lan": len(g["items"]), "co_mm": round(g["size"] * SHEET_MM), "vi_du": r1(tuple(v * SHEET_MM for v in centre(g["items"][0]["box"])))} for g in found[:30]]


def _routes(prof: dict, net, piece_id: dict, others: list, other_id: dict, dn_other: dict, floor: set, level, table: dict | None, built, away: dict) -> tuple[list, dict]:
    """Tuyến cho bản chồng: gom đoạn cùng mã tuyến và cùng đường kính. Đường kính ngoài lấy theo bảng cỡ của vật liệu khai ở `chong_he.vat_lieu`, rồi bảng `chong_he.od_mm`."""
    from . import fittings, plan_clearance
    ov = prof.get("chong_he") or {}
    same, why = plan_clearance.typical(prof, level)
    up = set((prof.get("khoang_tran") or {}).get("bo_mon_tang_tren") or prof["mang"]["bo_mon"])
    od_dn = {int(k[2:]): v for k, v in fittings.settings()["pipe_od_mm"].items()}
    bed = (prof.get("khoang_tran") or {}).get("am_nen_day_ong_mm")
    routes = {}

    def add(name, he, disc, od, src, dn, a, b, i, on_floor):
        top = disc in up
        key = (name, od, on_floor)
        if key not in routes:
            routes[key] = {"ten": name, "he": he, "bo_mon": disc, "od": od, "od_nguon": src, "dn": dn, "tang_phuc_vu": None if level is None else level + 1 if top and same else level,
                           "khoang_tran": None if level is None or on_floor else level if same or not top else level - 1, "mat_bang_doc": level, "am_nen": on_floor, "day_ong_cach_san_mm": bed if on_floor else None, "tim": []}
        routes[key]["tim"].append((a, b, i))
    for k, p in enumerate(net.pieces):
        if not built(k):
            continue
        dn = net.dn[k][0] if k in net.dn else (net.hint.get(k) or {}).get("dn")
        size, _ = build_size(table, ov["vat_lieu"], net.role[k][0], net.dn[k][0] if k in net.dn else None, net.hint.get(k)) if table and ov.get("vat_lieu") else (None, "")
        od, src = (size["od_mm"], f"bảng cỡ {size['vat_lieu']}, vai {net.role[k][0]}") if size and size["od_mm"] else (None, "chưa có đường kính ngoài: thiếu bảng cỡ hoặc vai")
        ln = net.lines[p["line"]]
        add(net.code[k], p["he"], ln["bo_mon"], od, src, dn, p["a"], p["b"], piece_id[k], False)
    own_od = {disc: {int(k): v for k, v in t.items()} for disc, t in (ov.get("od_mm") or {}).items()}
    for i, ln in enumerate(others):
        if i in away or (next((h for h in prof["he"] if h["ma"] == ln["he"]), {})).get("net", "tim") != "tim":
            continue                                                    # ống gió vẽ hai mép: vào `vat_the`, không phải tim
        dn = dn_other.get(i)
        add(f"{ln['he']}" + (f" DN{dn}" if dn else ""), ln["he"], ln["bo_mon"], own_od.get(ln["bo_mon"], od_dn).get(dn), (f"DN{dn} theo bảng " + ("của hồ sơ" if ln["bo_mon"] in own_od else "ống thép ISO 4200")) if dn else "chưa đọc được cỡ", dn, ln["a"], ln["b"], other_id[i], i in floor)
    return list(routes.values()), {"tang": level, "khoang_tran_xet": f"trần tầng {level}" if level is not None else None, "thoat_dung_chung": same, "thoat_nguon": why, "vat_lieu_gia_dinh": ov.get("vat_lieu"),
                                   "gia_dinh": [f"ống thoát trong trần tầng {level} là của tầng {level + 1 if level is not None else 'trên'}; " + ("dùng mặt bằng thoát tầng này vì " + why if same else "KHÔNG chồng với hệ khác: " + why),
                                                "các hệ khác là của chính tầng này; nhánh có đường dóng tới ghi chú đi trên sàn nằm âm trong nền" + (f", đáy ống cách mặt sàn {bed:g}" if bed else "") + ", không tính trong khoang trần", "chưa cộng bảo ôn, chưa có cao độ"]}


def _fittings(net, codes: dict, built) -> list:
    """Co, tê, côn suy từ mạng: `fittings.items_of` trên từng đoạn, toạ độ đổi sang điểm giấy 1:50."""
    from . import fittings
    ks = [k for k in range(len(net.pieces)) if built(k)]
    runs = [{"flow": p["he"], "cls": "ong", "layer": net.lines[p["line"]]["lop"], "size": f"DN{net.dn[k][0]}" if k in net.dn else fittings.UNSIZED, "m": p["dai"] / 1000,
             "line": [v / SHEET_MM for v in (*p["a"], *p["b"])]} for k in ks for p in [net.pieces[k]]]
    if not runs:
        return []
    cfg = {**fittings.settings(), "short_mm": 60.0, "gap_pt": 1.5}       # mạng ở đây đã nối sẵn: không cần khe cung tròn, và đoạn lơi 45° ngắn vẫn là ống
    items, _ = fittings.items_of(runs, cfg, SHEET_MM)
    return [{**it, "runs": [ks[r] for r in it["runs"]], "xy": (it["x"] * SHEET_MM, it["y"] * SHEET_MM)} for it in items]


def build_size(table: dict | None, material: str, role: str | None, dn: int | None, hint: dict | None) -> tuple[dict | None, str]:
    """(cỡ dựng, lý do không có). Chưa chọn vật liệu thì không điền. Bảng: {vật liệu: {"rule"}} = giữ DN thiết kế; {vật liệu: [dòng theo vai]} = tra theo `role`."""
    if not material:
        return None, "chưa chọn vật liệu"
    if table is None:
        raise ValueError("chọn vật liệu thì phải truyền bảng cỡ (bang_co)")
    spec = next((v for k, v in table.items() if k.lower() == material.lower()), None)
    if spec is None or isinstance(spec, str):
        raise ValueError(f"bảng cỡ không có vật liệu '{material}'")
    if isinstance(spec, dict):
        if dn is None and not hint:
            return None, "giữ cỡ thiết kế nhưng bản vẽ không ghi cỡ đoạn này"
        return {"vat_lieu": material, "dn": f"DN{dn or hint['dn']}", "od_mm": None, "nguon": "giữ DN thiết kế", "do_chac": "do" if dn else "suy", "trang_thai": ""}, ""
    row = next((r for r in spec if r.get("role") == role), None) if role else None
    if row is None:
        return None, f"bảng cỡ không có vai '{role}'" if role else "đoạn chưa có vai"
    text = str(row.get("dn_pp") or row.get("dn") or "")
    design = int(m.group()) if (m := re.search(r"\d+", str(row.get("design_dn") or ""))) else None
    return {"vat_lieu": "uPVC" if "upvc" in text.lower() else material, "dn": text, "od_mm": row.get("od_mm"), "nguon": f"bảng cỡ, vai {role}", "do_chac": row.get("status", ""),
            "trang_thai": row.get("status", ""), "khop_thiet_ke": None if dn is None or design is None else dn == design}, ""


# ------------------------------------------------------------------ một căn

def read_unit(source, prof: dict, unit: str = "", project: str = "", page: int = 1, mm_pt: float | None = None, material: str = "", size_table: dict | None = None,
              linetypes: bool = True, _src: dict | None = None, keep: dict | None = None, beside: list | None = None, order: int = 0) -> dict:
    """Đọc một căn thành tài liệu nút + cạnh. `beside`: bản chép nét (`plan_share.pack`) của các căn có chung toạ độ; có nó thì ống của căn bên được tách ra và ống của căn này đi tiếp
    được sang bản kia tới trục. `keep` nhận nét nền đã dời về TOP (khoá "nen") để vẽ và bản chép nét của chính căn này (khoá "mang"), không đi vào tài liệu. `_src`: nguồn đã đọc sẵn (cổng kiểm dùng để khỏi đọc lại tệp)."""
    t0 = time.perf_counter()
    src = _src or plan_source.read(source, prof, page, mm_pt, linetypes)
    systems, T = system_finder(prof), prof["nguong"]
    warn = list(src["warnings"])
    fr, who, w = plan_source.frames(src["entities"], prof)
    warn += w
    ents, lost = plan_source.place(src["entities"], fr)
    name = unit or who["can"] or Path(source).stem
    if not who["can"]:
        warn.append({"ma": "ma_can", "chu": f"bản vẽ không ghi mã căn: lấy '{name}'"})
    g = Graph(f"{project}/{name}")
    apt = g.node("can", name, ma=name, ma_tren_ban_ve=who["can"] or None, tang=who["tang"], chu=who["chu"], du_an=project)
    for f in src["files"]:
        g.edge("doc_tu", apt, g.node("tep_nguon", f["vai"], f["ten"], **f))
        if f["sha256"] is None:
            warn.append({"ma": "thieu_nen", "chu": f"không thấy tệp nền '{f['ten']}' cạnh bản vẽ: có thể thiếu kiến trúc"})
    frame_id = []
    for f in fr:
        i = g.node("khung", f["bo_mon"], f["ten"], bo_mon=f["bo_mon"], ten=f["ten"], bb=r1(f["bb"]), goc=r1(f["goc"]), goc_ten=f["goc_ten"], handle=f["id"])
        g.edge("doi_ve_goc", i, apt, doi=r1(f["doi"]), doi_ghi_chu=r1(f["doi_ghi_chu"]), khop_ghi_chu=f["khop_ghi_chu"], goc_revit=None)
        frame_id.append(i)

    # ---- ký hiệu, nét, nhãn
    syms, used = plan_symbols.find(ents, prof, systems)
    fix = plan_symbols.fixtures(ents, prof)
    lines = _lines(ents, systems, used)
    labels = _labels(ents, prof)
    texts = [e for e in ents if e["t"] in TEXTS and not e["nen"]]
    disc_of = lambda k: fr[k]["bo_mon"]
    netd = set(prof["mang"]["bo_mon"])
    for ln in lines:
        ln["lac"] = bool(disc_of(ln["k"])) and disc_of(ln["k"]) != ln["bo_mon"]
    stray = [ln for ln in lines if ln["lac"]]
    for (lop, k), n in sorted(Counter((ln["lop"], disc_of(ln["k"])) for ln in stray).items()):
        warn.append({"ma": "lac_khung", "chu": f"{n} nét lớp '{lop}' nằm trong khung {k}: không đưa vào mạng"})
    in_net = lambda k: disc_of(k) in netd or not disc_of(k)
    drawn = [ln for ln in lines if ln["bo_mon"] in netd and not ln["lac"]]
    nsyms = [s for s in syms if in_net(s["k"])]
    nfix = [f for f in fix if in_net(f["k"])]
    lonely, w = plan_symbols.match_text(nsyms, [t for t in texts if in_net(t["k"])], prof)
    warn += w
    others = [ln for ln in lines if ln["bo_mon"] not in netd and not ln["lac"]]
    on_sheet = Counter(ln["he"] for ln in drawn)
    mark = plan_share.pack(name, drawn, others, nsyms, nfix, order)
    arrows = [s for s in nsyms if s["loai"] == "mui_ten"]
    net = plan_network.Net(drawn, nsyms, prof)
    net.solve(arrows, nfix)
    leaders = [e for e in ents if not e["khoi"] and not e["nen"] and (e["t"] == "LEADER" or (e["t"] in LINES and not systems(e)[1] and e["lop"] and e["lop"] in {lb["lop"] for lb in labels}))]      # PDF không lớp: không biết nét nào là đường dóng
    mine = [lb for lb in labels if in_net(lb["k"])]
    seen_by = lambda i: -1 if net.pieces[i].get("suy") else net.lines[net.pieces[i]["line"]]["k"]
    plan_network.attach_labels(mine, net.pieces, leaders, T, seen_by)
    if keep is not None:
        keep["mang"] = plan_share.seal(json.loads(json.dumps(mark)), net, nsyms, mine)
    part, foreign_line = {"ong_ben": [], "ky_hieu_ben": [], "thiet_bi_ben": []}, {None: []}
    if beside:
        plan_share.seal(mark, net, nsyms, mine)
        k0 = next((i for i, f in enumerate(fr) if f["bo_mon"] in netd), 0)
        both = plan_share.merge(mark, beside, k0)
        net = plan_network.Net(both["net"], both["ky_hieu"], prof)
        net.solve([s for s in both["ky_hieu"] if s["loai"] == "mui_ten"], both["thiet_bi"])
        plan_network.attach_labels(mine, net.pieces, leaders, T, lambda i: k0 if name in plan_share.drawn_on(net, i) and not net.pieces[i].get("suy") else -1)
        who_owns = plan_share.owners(net, both)
        part = plan_share.own_part(net, both, who_owns, name)
        mine = plan_share.labels_for(net, both, part, name, mine)
        warn += part["canh_bao"]
        drawn, nsyms, nfix = part["net"], part["ky_hieu"], part["thiet_bi"]
        arrows = [s for s in nsyms if s["loai"] == "mui_ten"]
        net = plan_network.Net(drawn, nsyms, prof)
        net.solve(arrows, nfix)
        plan_share.place_labels(mine, net.pieces)
        foreign_line = plan_share.other_lines(others, name, beside, T["nut_mm"])
    away = {i: u for i, u in foreign_line.items() if i is not None}
    if foreign_line[None]:
        warn.append({"ma": "net_trung_can", "chu": f"{len(foreign_line[None])} nét {', '.join(sorted({others[i]['he'] for i in foreign_line[None]}))} vẽ trùng khít trên hai bản, không biết của căn nào"})
    whose = lambda ln: {"thuoc_can": ln.get("thuoc_can", name), "ve_tren_ban": ln.get("ve_tren", [name])}
    built = lambda k: drawn[net.pieces[k]["line"]].get("thuoc_can", name) in (name, None)
    net.sizes(mine)
    warn += net.notes
    rest = [lb for lb in labels if not in_net(lb["k"])]
    plan_network.attach_labels(rest, others, leaders, T, lambda i: others[i]["k"])
    dn_other = _sizes_other(prof, others, rest, T)
    floor_rx = (prof.get("khoang_tran") or {}).get("ghi_chu_tren_san_rx")
    floor = plan_network.pointed_by([t for t in texts if re.search(floor_rx, t["chu"], re.I)], rest, others, leaders, T) if floor_rx else set()
    floor = _whole_branch(others, floor, T)

    # ---- nút hệ
    codes, miss = _codes(prof, [h["ma"] for h in prof["he"]] + [lb["he"] for lb in labels])
    if miss:
        warn.append({"ma": "ma_he_la", "chu": f"mã hệ chưa có nghĩa trong hồ sơ lẫn từ điển chung: {', '.join(miss)}", "de_xuat": {c: "thêm vào 'he' của hồ sơ với 'mo_ta' theo bảng ký hiệu của bản vẽ, hoặc vào 'nhan.doi_ma'" for c in miss}})
    have = Counter(ln["he"] for ln in lines if not ln["lac"])
    sys_id = {}
    for h in prof["he"]:
        if have[h["ma"]] or any(s["he"] == h["ma"] for s in nsyms):
            sys_id[h["ma"]] = g.node("he", h["ma"], ma=h["ma"], bo_mon=h["bo_mon"], mo_ta=h.get("mo_ta", ""), luong=codes[h["ma"]]["luong"], mau=h.get("mau", ""), nut_ve=h.get("net", "tim"), so_net=have[h["ma"]])
            home = next((frame_id[i] for i, f in enumerate(fr) if f["bo_mon"] == h["bo_mon"]), None)
            if home:
                g.edge("thuoc_khung", sys_id[h["ma"]], home)

    # ---- đoạn tuyến
    piece_id = {}
    for k, p in enumerate(net.pieces):
        ln, dn, hint, role = drawn[p["line"]], net.dn.get(k), net.hint.get(k), net.role[k]
        way, dest = net.way.get(k), None
        if way:
            dest = net.goal(way[1])
        size, why = build_size(size_table, material, role[0], dn[0] if dn else None, hint)
        a, b = (net.xy[way[0]], net.xy[way[1]]) if way else (p["a"], p["b"])
        kind = {"chung_cua": ln["chung_cua"]} if ln.get("chung_cua") else {}
        piece_id[k] = g.node("doan_tuyen" if built(k) else "doan_tuyen_can_ben", p["he"], *sorted((_int(p["a"]), _int(p["b"]))), he=p["he"], bo_mon=ln["bo_mon"], a=r1(a), b=r1(b), dai_mm=round(p["dai"], 1), tuyen=net.code.get(k), am_nen=False, net_ve=ln["id"], lop=ln["lop"], mau=ln["mau"],
                             kieu_net=ln["net"], huong_chay="a_toi_b" if way else None, dn_thiet_ke=dn[0] if dn else None, dn_goi_y={x: y for x, y in hint.items() if x != "doan"} if hint else None, vai=role[0], vai_do_chac=role[1], vai_ly_do=role[2],
                             co_dung=size, co_dung_thieu=why, mang=_comp(net, p["u"]), ve_dau=None, **whose(ln), **kind)
        if p.get("suy"):
            g.by[piece_id[k]].update(net_ve=None, do_chac="suy", suy_vi=p["suy"])
        g.by[piece_id[k]].update(_level(who["tang"], prof, ln["bo_mon"]))
        g.edge("thuoc_he", piece_id[k], sys_id[p["he"]])
    other_id = {}
    for i, ln in enumerate(others):
        read = {lb["dn"] for lb in rest if lb["doan"] == i and lb["do_chac"] == "do"}
        read = read.pop() if len(read) == 1 else None
        if i in away:
            other_id[i] = _beside_node(g, {**ln, "thuoc_can": away[i], "ve_tren": [name, away[i]]})
            continue
        other_id[i] = g.node("doan_tuyen", ln["he"], *sorted((_int(ln["a"]), _int(ln["b"]))), he=ln["he"], bo_mon=ln["bo_mon"], a=r1(ln["a"]), b=r1(ln["b"]), dai_mm=round(math.dist(ln["a"], ln["b"]), 1), net_ve=ln["id"], lop=ln["lop"], mau=ln["mau"],
                             kieu_net=ln["net"], huong_chay=None, dn_thiet_ke=read, dn_goi_y={"dn": dn_other[i], "nguon": "tên lớp hoặc nhãn của đoạn nối thẳng", "do_chac": "suy"} if read is None and i in dn_other else None, tuyen=None, am_nen=i in floor, vai=None, vai_do_chac="", vai_ly_do="bộ môn này chưa dựng mạng", co_dung=None, co_dung_thieu="bộ môn này chưa dựng mạng", mang=None, ve_dau=None, **whose(ln))
        g.by[other_id[i]].update(_level(who["tang"], prof, ln["bo_mon"]))
        g.edge("thuoc_he", other_id[i], sys_id[ln["he"]])

    for p in part["ong_ben"]:
        _beside_node(g, p)
    for x in part["ky_hieu_ben"]:
        g.node("ky_hieu_can_ben", x["loai"], x["he"], _int(x["xy"]), loai=x["loai"], he=x["he"], xy=r1(x["xy"]), handle=x["handle"], thuoc_can=x["thuoc_can"], ve_tren_ban=x["ve"])
    for f in part["thiet_bi_ben"]:
        g.node("ky_hieu_can_ben", f["loai"], _int(centre(f["bb"])), loai=f["loai"], he="", xy=r1(centre(f["bb"])), handle=f["handle"], thuoc_can=plan_share.home(f), ve_tren_ban=list(f["cua"]))

    # ---- ký hiệu, phễu, đầu ống, trục, thiết bị
    fix_id = {}
    for j, f in enumerate(nfix):
        n_heads = [i for i, d in net.device.items() if d["tb"] == j]
        fix_id[j] = g.node("thiet_bi", f["loai"], _int(centre(f["bb"])), loai=f["loai"], ten=f["ten"], bb=r1(f["bb"]), xy=r1(centre(f["bb"])), phuong_do=f["huong"], khoi=f["khoi"], handle=f["handle"], nguon="khoi_nen",
                           so_dau_ong=len(n_heads), so_chau=len(n_heads) if f["loai"] == "lavabo" else None)
    for t in _tags([e for e in ents]):
        g.node("thiet_bi", "ma", t["tag"], _int(t["xy"]), loai="ma_thiet_bi", ten=t["tag"], ho=t["family"], xy=r1(t["xy"]), bb=None, phuong_do=None, nguon="chu", so_dau_ong=None, so_chau=None)
    sym_id = {}
    for i, s in enumerate(nsyms):
        base = dict(xy=r1(s["xy"]), he=s["he"], handle=s["handle"], khoi=s["khoi"], lop=s["lop"], dau_hieu=s["ma"], nguon=s["nguon"], chu=s.get("chu"), so_ban_chong=s.get("trung", 0))
        key = (s["he"], _int(s["xy"]))
        if s["loai"] == "pheu":
            sym_id[i] = g.node("pheu", *key, **base, kieu=s["kieu"], co_bay=s["co_bay"], duoi_bay=r1(s.get("bay")), so_ong_vao=s.get("ong_vao", 0), so_ong_ra=s.get("ong_ra", 0) if s["co_bay"] else None, canh_sen=i in net.shower)
        elif s["loai"] == "dau_ong" and i in net.shaft_of:
            r = net.riser[i]
            sym_id[i] = g.node("truc_riser", *key, **base, co_ky_hieu_mm=round(2 * s["ban_kinh"], 1), co_hatch=s["co_hatch"], cum=net.shaft_of[i], ly_do=r["ly_do"], do_chac=r["do_chac"], dai_ong_ve_mm=round(r["dai"], 1),
                               mui_ten={"thuan": r["mui_ten"][0], "nguoc": r["mui_ten"][1]}, dn_ong_vao=None)
        elif s["loai"] == "dau_ong":
            d = net.device.get(i) or {"tb": None, "cach": None, "ly_do": "ký hiệu không thuộc hệ nào"}
            sym_id[i] = g.node("dau_ong", *key, **base, co_ky_hieu_mm=round(2 * s["ban_kinh"], 1), co_hatch=s["co_hatch"], cua=nfix[d["tb"]]["loai"] if d["tb"] is not None else "chua_ro", ly_do=d["ly_do"])
            if d["tb"] is not None:
                g.edge("thiet_bi_noi_dau_ong", fix_id[d["tb"]], sym_id[i], cach_mm=d["cach"], do_chac="do")
        else:
            extra = {"huong": r1([10 * v for v in s["huong"]])} if s["loai"] == "mui_ten" else {}
            if s["loai"] == "thong_tac":
                extra["he_ong"] = s.get("he_ong", "")
                if s.get("he_ong") and s["he"] and s["he_ong"] != s["he"]:
                    warn.append({"ma": "lop_thong_tac", "chu": f"thông tắc tại {plan_symbols._at(s['xy'])} vẽ trên lớp hệ {s['he']} nhưng nằm ở đầu ống {s['he_ong']}: lấy theo ống"})
                elif not s.get("he_ong"):
                    warn.append({"ma": "thong_tac_roi", "chu": f"thông tắc tại {plan_symbols._at(s['xy'])} không chạm đầu ống nào"})
            sym_id[i] = g.node("ky_hieu", s["loai"], *key, loai=s["loai"], **base, **extra)
        if s["he"] in sys_id:
            g.edge("thuoc_he", sym_id[i], sys_id[s["he"]])
    for t in lonely:
        g.node("ky_hieu", t["loai"], t["chu"], _int(t["xy"]), loai=t["loai"], xy=r1(t["xy"]), he="", handle=t["handle"], nguon="chu", chu=t["chu"])

    # ---- cạnh của mạng
    _net_edges(g, net, nsyms, piece_id, sym_id)
    for k, i in piece_id.items():
        way = net.way.get(k)
        dest = net.goal(way[1]) if way else None
        if dest:
            g.by[i]["ve_dau"] = {"loai": "pheu" if dest[0] == "pheu_cut" else dest[0], "id": sym_id.get(dest[1]) if dest[0] != "ra_ngoai" else None}
    lost_ways = _exits(g, net, warn)
    for i in net.shaft_of:
        into = {net.dn[k][0] if k in net.dn else (net.hint.get(k) or {}).get("dn") for k, (m, n) in net.way.items() if _touches(net, n, i)}
        g.by[sym_id[i]]["dn_ong_vao"] = sorted(v for v in into if v)
    for bag, ids in ((mine, piece_id), (rest, other_id)):
        for lb in bag:
            i = g.node("nhan", lb["chu"], _int(lb["xy"]), chu=lb["chu"], dn=lb["dn"], he=lb["he"], he_ghi=lb["he_ghi"], xy=r1(lb["xy"]), goc=round(lb["goc"], 1), handle=lb["handle"], gan_theo=lb["gan_theo"], bo_mon=disc_of(lb["k"]) if lb["k"] is not None else drawn[0]["bo_mon"])
            if lb["doan"] is not None:
                g.edge("nhan_gan_doan", i, ids[lb["doan"]], cach_mm=lb["cach_mm"], do_chac=lb["do_chac"], theo=lb["gan_theo"])
            elif bag is mine:
                warn.append({"ma": "nhan_roi", "chu": f"nhãn '{lb['chu']}' không gắn được vào ống: {lb['gan_theo']}"})
    for k, a, b in net.clash:
        warn.append({"ma": "nhan_tranh_chap", "chu": f"một đoạn {net.pieces[k]['he']} nhận hai nhãn khác cỡ: DN{a} và DN{b}", "nut": [piece_id[k]]})
    for k in net.arrow_bad:
        warn.append({"ma": "mui_ten_nguoc", "chu": f"mũi tên trên bản vẽ ngược hướng suy ra ở một đoạn {net.pieces[k]['he']}", "nut": [piece_id[k]]})

    # ---- đè, tường, hatch, phụ kiện
    hidden = [k for k, p in enumerate(net.pieces) if p.get("suy") and built(k)]
    rows = [(ln, ("net", n)) for n, ln in enumerate(drawn) if ln.get("thuoc_can", name) in (name, None)] + [(ln, ("khac", i)) for i, ln in enumerate(others) if i not in away]
    rows += [({**drawn[net.pieces[k]["line"]], "a": net.pieces[k]["a"], "b": net.pieces[k]["b"]}, ("suy", k)) for k in hidden]      # ống khuất dưới ký hiệu ngắt nét vẫn chiếm chỗ
    flat = [ln for ln, _ in rows]
    over, cross = plan_network.overlaps(flat, T)
    owner = lambda n, q: _owner(net, rows[n][1][1], q, piece_id) if rows[n][1][0] == "net" else other_id[rows[n][1][1]] if rows[n][1][0] == "khac" else piece_id[rows[n][1][1]]
    for o in over:
        q = ((o["p0"][0] + o["p1"][0]) / 2, (o["p0"][1] + o["p1"][1]) / 2)
        i = g.node("cho_de", *o["cap"], _int(o["p0"]), _int(o["p1"]), cap=list(o["cap"]), cach_mm=round(o["cach"], 1), dai_mm=round(o["dai"], 1), a=r1(o["p0"]), b=r1(o["p1"]), trong_mot_bo_mon=flat[o["a"]]["bo_mon"] == flat[o["b"]]["bo_mon"])
        for n in (o["a"], o["b"]):
            g.edge("de_voi", owner(n, q), i)
    from . import plan_clearance, plan_space
    routes, about = _routes(prof, net, piece_id, others, other_id, dn_other, floor, who["tang"], size_table, built, away)
    if not about["thoat_dung_chung"] and netd & {f["bo_mon"] for f in fr} and len({f["bo_mon"] for f in fr}) > 1:
        warn.append({"ma": "thieu_dien_hinh", "chu": f"không chồng ống thoát với hệ khác: {about['thoat_nguon']}"})
    solids = plan_clearance.shapes(ents, prof, disc_of)
    for ma, what, n in plan_clearance.silent(ents, prof, disc_of, solids):
        warn.append({"ma": "vat_the_khong_hinh", "chu": f"{what} ({ma}): bản vẽ có {n} nét mà không dựng được hình nào, bản chồng đang thiếu vật này"})
    found = _clear(net, nsyms, routes, solids, about["thoat_dung_chung"], netd, T, prof)
    gap_doc = plan_clearance.export(routes, solids, found, about)
    for t in found["trung_lan"]:
        warn.append({"ma": "trung_lan", "chu": f"trùng làn: {t['a']} và {t['b']}, tim–tim {t['tim_tim']:.0f}, dài {t['dai_mm']:.0f} mm" + (f"; {t['nhuong']} nhường làn" if t["nhuong"] else "; chưa có luật bên nào nhường")})
    space = plan_space.build(g, ents, fr, prof, net, nsyms, nfix, {"piece": piece_id, "sym": sym_id, "fix": fix_id, "other": other_id}, flat, owner, warn)
    for f in _fittings(net, codes, built):
        i = g.node("phu_kien", f["kind"], f["flow"], _int(f["xy"]), loai=f["kind"], he=f["flow"], xy=r1(f["xy"]), co=f["size"], co2=f["size2"], goc_do=f["angle"], do_chac="suy", ghi_chu=f["note"])
        for r in sorted(set(f["runs"])):
            g.edge("phu_kien_tren_doan", i, piece_id[r])

    _codes_of_devices(g)
    if keep is not None:
        skip = prof["kien_truc"].get("bo_lop_rx")
        own = prof["kien_truc"].get("lop_nen_rx")
        keep["nen"] = [r1(e["p"]) for e in ents if in_net(e["k"]) and (e["nen"] or own and re.search(own, e["lop"])) and e["t"] not in ("HATCH", *TEXTS) and not (skip and re.search(skip, e["lop"]))]

    # ---- tổng hợp
    netsys = [h["ma"] for h in prof["he"] if h["bo_mon"] in netd]
    no_dn = Counter(p["he"] for k, p in enumerate(net.pieces) if k not in net.dn)
    dai = lambda rows_: {h: round(sum(n["dai_mm"] for n in rows_ if n["he"] == h)) for h in netsys}
    sums = {
        "net_theo_he": {**{h: on_sheet[h] for h in netsys}, **{h: have[h] for h in have if h not in netsys}},
        "doan_theo_he": dict(Counter(n["he"] for n in g.of("doan_tuyen"))),
        "dai_mm_theo_he": dai(g.of("doan_tuyen")), "dai_ong_can_ben_mm": {h: v for h, v in dai(g.of("doan_tuyen_can_ben")).items() if v}, "doan_suy": sum(bool(p.get("suy")) for p in net.pieces),
        "nhan_dn": sum(in_net(lb["k"]) for lb in labels), "nhan_dn_moi_bo_mon": len(labels), "doan_co_nhan": len(net.dn), "doan_goi_y": len(net.hint), "doan_khong_co_co": dict(no_dn - Counter(net.pieces[k]["he"] for k in net.hint)),
        "pheu": len(g.of("pheu")), "pheu_co_bay": sum(n["co_bay"] for n in g.of("pheu")), "thong_tac": sum(s["loai"] == "thong_tac" for s in nsyms),
        "thiet_bi": dict(Counter(f["loai"] for f in nfix)), "dau_ong_chua_ro": sum(n["cua"] == "chua_ro" for n in g.of("dau_ong")),
        "truc": [{"he": n["he"], "cum": n["cum"], "xy": n["xy"], "dai_ong_ve_mm": n["dai_ong_ve_mm"], "do_chac": n["do_chac"]} for n in g.of("truc_riser")],
        "cho_de": len(over), "cho_de_trong_mang": sum(flat[o["a"]]["bo_mon"] in netd and flat[o["b"]]["bo_mon"] in netd for o in over), "giao_cat": sum(cross.values()),
        "giao_cat_theo_cap": {" × ".join(k): n for k, n in sorted(cross.items())}, "mang_khong_ve_truc": len(lost_ways), "mui_ten": {"thuan": net.arrow_ok, "nguoc": len(net.arrow_bad)},
        "trung_lan": len(found["trung_lan"]), "giao_cat_od": len(found["giao_cat"]), "sat": len(found["sat"]), "am_nen": len(floor), "vai": dict(Counter(r[0] or "chua_ro" for r in net.role.values())), "canh_bao": len(warn), **space}
    return {
        "schema": plan_graph.SCHEMA, "schema_version": plan_graph.SCHEMA_VERSION, "loi": f"lp-spec-qltk {__version__}", "key": {"du_an": project, "can": name, "tang": who["tang"]},
        "path_used": src["path_used"], "ho_so": {"ten": prof["ten"], "sha": prof["_sha"]}, "vat_lieu": material or None, "don_vi": "mm", "he_da_nap": sorted(h for h in have if have[h]), "he_thieu": [h["ma"] for h in prof["he"] if not have[h["ma"]]],
        "nodes": g.nodes, "edges": g.edges, "dem": g.counts(), "tom_tat": sums, "khoang_ho": gap_doc, "chieu_dai_ve_truc": _runs(net, nsyms, nfix, sym_id, prof), "canh_bao": warn, "chua_phan_loai": _unclassified(ents, systems, prof, labels, fr), "hinh_lap_chua_nhan": _unknown_shapes(ents, syms),
        "ngoai_khung": lost, "cho_nguoi_quyet": _questions(prof, material, net, sums), "can_ben": [p["can"] for p in beside or []], "giay": round(time.perf_counter() - t0, 2)}


def _codes_of_devices(g: Graph) -> None:
    """Mã TB1, TB2… cho thiết bị vệ sinh có nối ống (lavabo: mỗi chậu một mã) và P1, P2… cho phễu, theo thứ tự loại rồi vị trí, nên chạy lại ra cùng mã."""
    rank = {"bon_cau": 0, "bon_tam": 1, "sen": 2, "lavabo": 3}
    n = 0
    for f in sorted((x for x in g.of("thiet_bi") if x["nguon"] != "chu" and (x["so_dau_ong"] or x["loai"] == "sen")), key=lambda x: (rank.get(x["loai"], 9), x["loai"], x["xy"])):
        k = max(1, f["so_chau"] or 1)
        f["ma"] = [f"TB{n + i}" for i in range(1, k + 1)] if k > 1 else f"TB{n + 1}"
        n += k
    for i, p in enumerate(sorted(g.of("pheu"), key=lambda p: (-p["xy"][1], p["xy"][0])), 1):
        p["ma"] = f"P{i}"


def _level(level, prof: dict, disc: str) -> dict:
    """Tầng mà nét trên mặt bằng này phục vụ và khoang trần nó nằm trong: ống thoát tầng N treo dưới sàn tầng N nên nằm trong trần tầng N−1."""
    up = (prof.get("khoang_tran") or {}).get("bo_mon_tang_tren") or prof["mang"]["bo_mon"]
    return {"tang_phuc_vu": level, "khoang_tran": None if level is None else level - 1 if disc in up else level}


def _links_other(others: list, T: dict) -> dict:
    """{nét: {nét nối tiếp}} của hệ chưa dựng mạng: hai đầu mút chạm nhau và chỉ có hai nét ở đó, hoặc nhiều nét mà hai nét này thẳng hàng. Nhánh rẽ chữ T không phải nối tiếp."""
    ends = defaultdict(list)
    for i, ln in enumerate(others):
        for q in (ln["a"], ln["b"]):
            key = next((k for k in ends if k[0] == (ln["k"], ln["he"]) and math.dist(k[1], q) <= T["nut_mm"]), ((ln["k"], ln["he"]), q))
            ends[key].append(i)
    out = defaultdict(set)
    for (tag, q), mine in ends.items():
        body = any(o["k"] == tag[0] and o["he"] == tag[1] and n not in mine and plan_symbols.seg_dist(q, o["a"], o["b"])[0] <= T["nut_mm"] for n, o in enumerate(others))
        for x, i in enumerate(mine):
            for j in mine[x + 1:]:
                flat = plan_symbols.turn(plan_symbols.angle(others[i]["a"], others[i]["b"]), plan_symbols.angle(others[j]["a"], others[j]["b"])) <= 2
                if i != j and (len(mine) == 2 and not body or flat):
                    out[i].add(j)
                    out[j].add(i)
    return out


def _whole_branch(others: list, touched: set, T: dict) -> set:
    """Ghi chú chỉ vào một nét thì áp cho cả nhánh: đi tiếp qua các nét nối tiếp tới chỗ rẽ hoặc đầu hở."""
    go, seen, q = _links_other(others, T), set(touched), list(touched)
    while q:
        for j in go[q.pop()]:
            if j not in seen:
                seen.add(j)
                q.append(j)
    return seen


def _sizes_other(prof: dict, others: list, labels: list, T: dict) -> dict:
    """Cỡ của nét ngoài bộ môn dựng mạng: nhãn gắn vào nét, rồi `dn_lop_rx` của hệ (dự án ghi cỡ trong tên lớp), rồi nhãn của nét nối tiếp gần nhất. Hai nhãn khác cỡ cùng gần thì để trống."""
    rx = {h["ma"]: h.get("dn_lop_rx") for h in prof["he"]}
    out = {}
    for i, ln in enumerate(others):
        read = {lb["dn"] for lb in labels if lb["doan"] == i}
        m = re.search(rx[ln["he"]], ln["lop"]) if rx.get(ln["he"]) else None
        if len(read) == 1:
            out[i] = read.pop()
        elif m:
            out[i] = int(m.group(1))
    go, known = _links_other(others, T), dict(out)
    for i in range(len(others)):
        if i in out:
            continue
        ring, seen = {i}, {i}
        while ring:
            ring = {j for x in ring for j in go[x]} - seen
            seen |= ring
            found = {known[j] for j in ring if j in known}
            if found:
                if len(found) == 1:
                    out[i] = found.pop()
                break
    return out


def _clear(net, nsyms: list, routes: list, solids: list, same: bool, netd: set, T: dict, prof: dict) -> dict:
    """Đo khoảng hở trong khoang trần tầng đang xét. Mặt bằng thoát không dùng chung được thì ống thoát chỉ so với nhau."""
    from . import plan_clearance
    ends = defaultdict(set)
    for k, p in enumerate(net.pieces):
        for n in (p["u"], p["v"]):
            ends[n].add(net.code[k])
    for e in net.links:
        a, b = ends[e["u"]], ends[e["v"]]
        ends[e["u"]] = ends[e["v"]] = a | b
    mates = {frozenset((a, b)) for s in ends.values() for a in s for b in s if a != b}
    joint = defaultdict(list)                                           # mã tuyến -> nút mà từ hai đoạn cùng mã gặp nhau (tuyến đổi cỡ được tách làm hai trong phép đo)
    count = Counter((net.code[k], n) for k, p in enumerate(net.pieces) for n in (p["u"], p["v"]))
    for (code, n), v in count.items():
        if v > 1:
            joint[code].append(net.xy[n])
    taps = [s["xy"] for s in nsyms if s["loai"] == "thong_hoi"]
    vents = set(prof["mang"]["he_thong_hoi"])
    he = {r["ten"]: r["he"] for r in routes}
    disc = {r["ten"]: r["bo_mon"] for r in routes}

    def linked(a, b, p) -> bool:
        if a == b and disc[a] in netd:
            return any(math.dist(p, q) <= T["nut_mm"] + 1 for q in joint[a])
        if disc[a] == disc[b] and disc[a] not in netd:
            return he[a] == he[b]                                       # hệ chưa dựng mạng: hai cỡ của cùng một hệ coi là nối nhau
        if disc[a] in netd and disc[b] in netd and (he[a] in vents) != (he[b] in vents) and any(math.dist(p, t) <= T["thong_tac_mm"] for t in taps):
            return True
        return frozenset((a, b)) in mates
    live = [r for r in routes if not r["am_nen"]]
    cfg = {"giu_lan": sorted(netd), **{k: v for k, v in (prof.get("chong_he") or {}).items() if k in plan_clearance.DEFAULTS}}      # ống thoát chảy theo dốc nên giữ làn, hệ khác nhường
    def clean(found: dict) -> dict:                                     # hai cỡ của một hệ chưa đánh số tuyến: không phải hai tuyến
        mine = lambda x: x["b"] in he and he[x["a"]] == he[x["b"]] and disc[x["a"]] not in netd
        return {k: [x for x in v if not mine(x)] for k, v in found.items()}
    if same or not any(r["bo_mon"] not in netd for r in live) and not solids:
        return clean(plan_clearance.measure(live, solids, linked, cfg))
    one = clean(plan_clearance.measure([r for r in live if r["bo_mon"] in netd], [], linked, cfg))
    two = clean(plan_clearance.measure([r for r in live if r["bo_mon"] not in netd], solids, linked, cfg))
    return {k: one[k] + two[k] for k in one}


def _runs(net, nsyms: list, nfix: list, sym_id: dict, prof: dict) -> dict:
    """Chiều dài theo ống từ từng đầu (thiết bị, phễu, thông tắc) về trục đứng, và độ cao phải có thêm do dốc. Mạng chưa nối được tới trục thì chiều dài mới là một phần: không tính độ cao."""
    slope, rows = float(prof["mang"].get("doc", 0.01)), []
    for n in net.par:
        for kind, i in net.at[n]:
            if kind not in ("dau_ong", "pheu", "thong_tac") or i in net.shaft_of or net.far[n] <= 0:
                continue
            root, s = net.root_of[net.comp[n]], nsyms[i]
            d = net.device.get(i) or {}
            name = {"pheu": "phễu", "thong_tac": "thông tắc"}.get(kind) or (nfix[d["tb"]]["ten"] if d.get("tb") is not None else "đầu ống chưa rõ")
            m, code = n, None                                           # mã của đoạn đầu tiên xuôi dòng
            while net.par.get(m) and code is None:
                m, (what, k) = net.par[m]
                code = net.code[k] if what == "p" else None
            rows.append({"tu": sym_id[i], "loai": kind, "ten": name + (" cạnh sen" if i in net.shower else ""), "he": net.he[n], "tuyen": code, "xy": r1(s["xy"]), "dai_mm": round(net.far[n]), "toi_truc": root[0] == "truc", "cao_them_mm": round(net.far[n] * slope, 1) if root[0] == "truc" else None,
                         "ve": {"truc": "trục đứng", "ra_ngoai": "đầu đi ra ngoài căn", "pheu_cut": "phễu không có ống ra"}[root[0]]})
    return {"doc": slope, "dau": sorted(rows, key=lambda x: (x["he"], x["tuyen"] or "", -x["dai_mm"], x["xy"]))}


def _beside_node(g: Graph, p: dict) -> str:
    """Đoạn ống nằm trên bản vẽ này nhưng là của căn khác. Loại nút riêng để bước dựng đọc `doan_tuyen` không dựng nhầm."""
    return g.node("doan_tuyen_can_ben", p["he"], *sorted((_int(p["a"]), _int(p["b"]))), he=p["he"], a=r1(p["a"]), b=r1(p["b"]), dai_mm=round(math.dist(p["a"], p["b"]), 1), thuoc_can=p["thuoc_can"], ve_tren_ban=list(p["ve_tren"]), net_ve=p["id"], **({"chung_cua": p["chung_cua"]} if p.get("chung_cua") else {}))


def _int(p) -> tuple:
    return int(round(p[0])), int(round(p[1]))


def _comp(net, n: int) -> int:
    order = net.__dict__.setdefault("_names", {})
    return order.setdefault(net.comp[n], len(order) + 1)


def _touches(net, n: int, i: int) -> bool:
    """Nút n là trục i, hoặc nối thẳng vào trục i qua một liên kết không vẽ."""
    h = net.hub[i]
    return n == h or any(kind == "l" and h in (net.links[k]["u"], net.links[k]["v"]) for kind, k in net.touch[n])


def _owner(net, line: int, q, piece_id: dict) -> str:
    k = min((k for k, p in enumerate(net.pieces) if p["line"] == line), key=lambda k: plan_symbols.seg_dist(q, net.pieces[k]["a"], net.pieces[k]["b"])[0])
    return piece_id[k]


def _net_edges(g: Graph, net, nsyms: list, piece_id: dict, sym_id: dict) -> None:
    """Quan hệ giữa đoạn, ký hiệu và trục. Đoạn nối đoạn ghi một lần cho mỗi cặp; chảy về chỉ có khi biết hướng."""
    at = defaultdict(list)
    for k, p in enumerate(net.pieces):
        at[p["u"]].append(k)
        at[p["v"]].append(k)
    seen = set()

    def join(j, k, why, sure):
        if j != k and (min(j, k), max(j, k)) not in seen:
            seen.add((min(j, k), max(j, k)))
            g.edge("doan_noi_doan", piece_id[min(j, k)], piece_id[max(j, k)], qua=why, do_chac=sure)
    for n in sorted(at):
        for x, j in enumerate(at[n]):
            for k in at[n][x + 1:]:
                join(j, k, "chung đầu mút", "do")
    for e in net.links:
        for j in at[e["u"]]:
            for k in at[e["v"]]:
                join(j, k, e["vi"], e["do_chac"])
    out_of = defaultdict(list)
    for k, (m, n) in net.way.items():
        out_of[m].append(k)

    def next_pieces(n) -> list:
        """Đoạn kế tiếp xuôi dòng từ nút n, đi qua các liên kết không vẽ."""
        while True:
            if out_of[n]:
                return out_of[n]
            x = net.par.get(n)
            if x is None or x[1][0] == "p" or any(t[0] == "pheu" for t in net.at[n]):
                return []
            n = x[0]
    for k, (m, n) in sorted(net.way.items()):
        for j in next_pieces(n):
            if j != k:
                g.edge("chay_ve", piece_id[k], piece_id[j])
    for i, s in enumerate(nsyms):
        if s["loai"] == "pheu":
            h = net.hub.get(i)
            for k, (m, n) in sorted(net.way.items()):
                if h is not None and net.goal(n) == ("pheu", i) and _reach(net, n, h):
                    g.edge("do_vao_pheu", piece_id[k], sym_id[i])
                if h is not None and _leave(net, m, h):
                    g.edge("pheu_do_ra", sym_id[i], piece_id[k], qua_bay=s["co_bay"])
            for src in sorted(net.into.get(i, ())):
                if src[0] in ("pheu", "dau_ong"):
                    g.edge("nuoc_tu", sym_id[i], sym_id[src[1]])
        elif s["loai"] == "dau_ong" and i in net.hub:
            for k, p in enumerate(net.pieces):
                if any(_reach(net, n, net.hub[i]) for n in (p["u"], p["v"])):
                    g.edge("dau_ong_noi_doan", sym_id[i], piece_id[k])
        elif s["loai"] == "thong_hoi":
            for key, name in (("trich_tu", "thong_hoi_trich_tu"), ("ong_hoi", "thong_hoi_ve")):
                if s.get(key) is not None:
                    g.edge(name, sym_id[i], piece_id[s[key]])
        elif s["loai"] in ("thong_tac", "ngat_net"):
            n = next((n for n, tags in net.at.items() if (s["loai"], i) in tags), None)
            for k in at.get(n, []):
                g.edge("ky_hieu_tren_doan", sym_id[i], piece_id[k])
    for k, (m, n) in sorted(net.way.items()):
        root = net.root_of.get(net.comp[m])
        if root and root[0] == "truc":
            g.edge("keo_ve_riser", piece_id[k], sym_id[root[1]], qua_pheu=(net.goal(n) or ("",))[0] == "pheu")


def _reach(net, n: int, h: int) -> bool:
    return n == h or any(kind == "l" and {net.links[k]["u"], net.links[k]["v"]} == {n, h} and not net.links[k]["mot_chieu"] for kind, k in net.touch[n])


def _leave(net, m: int, h: int) -> bool:
    """Đoạn bắt đầu ở nút m là ống ra của phễu có tâm h."""
    return m == h or any(kind == "l" and {net.links[k]["u"], net.links[k]["v"]} == {m, h} and net.par.get(h, (None,))[0] == m for kind, k in net.touch[m])


def _exits(g: Graph, net, warn: list) -> list:
    """Mạng không về trục nào trong căn: nêu đầu ra (theo mũi tên) hoặc nói chưa rõ. Trả danh sách mạng."""
    out = []
    for c in sorted({net.comp[p["u"]] for p in net.pieces}, key=lambda c: _comp(net, c)):
        root = net.root_of.get(c)
        if root and root[0] == "truc":
            continue
        mine = [p for p in net.pieces if net.comp[p["u"]] == c]
        m = sum(p["dai"] for p in mine) / 1000
        if root and root[0] == "pheu_cut":
            out.append(c)
            continue
        where = f"đi ra ngoài ở {plan_symbols._at(net.xy[root[1]])} theo mũi tên" if root else "không có mũi tên nào cho biết hướng"
        out.append(c)
        warn.append({"ma": "khong_ve_truc", "chu": f"mạng {mine[0]['he']} số {_comp(net, c)} ({len(mine)} đoạn, {m:.2f} m) không về trục đứng nào trong căn: {where}"})
    return out


def _unclassified(ents: list, systems, prof: dict, labels: list, fr: list) -> list:
    """Lớp có nét rời trong khung mà hồ sơ chưa nói là gì."""
    k = prof["khung"]
    known = [rx for rx in (k["lop_khung"], k["lop_tieu_de"], k["lop_goc"], prof["kien_truc"].get("bo_lop_rx"), prof.get("lop_ghi_chu_rx")) if rx]
    tl = {lb["lop"] for lb in labels}
    c = Counter((e["lop"], e["t"]) for e in ents if not e["khoi"] and not e["nen"] and e["t"] in (*LINES, "ARC", "CIRCLE", "ELLIPSE", "SPLINE", "HATCH") and not systems(e)[1] and e["lop"] not in tl and not any(re.search(rx, e["lop"]) for rx in known))
    return [{"lop": a, "loai": b, "so": n} for (a, b), n in c.most_common(40)]


def _questions(prof: dict, material: str, net, sums: dict) -> list:
    out = []
    if not material:
        out.append("Vật liệu từng hệ chưa chọn: cỡ dựng để trống")
    if sums["dau_ong_chua_ro"]:
        out.append(f"{sums['dau_ong_chua_ro']} đầu ống chưa rõ của thiết bị nào")
    if sums["mang_khong_ve_truc"]:
        out.append(f"{sums['mang_khong_ve_truc']} mạng không về trục trong căn: nối về đâu")
    if sums["doan_suy"]:
        out.append(f"{sums['doan_suy']} đoạn ống suy qua ký hiệu ngắt nét: xác nhận ống đi thẳng ở chỗ khuất")
    out.append("Cao độ (tran_z, day_san_z, day_dam_z) không có trên mặt bằng: bước Revit đo rồi điền")
    return out
