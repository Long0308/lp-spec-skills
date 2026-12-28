"""BỘ DỮ LIỆU CHUẨN của một job — bảng phẳng, khoá bền, có lược đồ: để agent hỏi nhanh, để REST / MCP trả từng phần,
và để các bài toán tối ưu (MILP) hay học máy đọc thẳng mà không phải hiểu cấu trúc JSON lồng của lõi so sánh.

    <job>/dataset/<bảng>.jsonl     mỗi dòng một bản ghi (UTF-8)
    <job>/dataset/<bảng>.parquet   cùng nội dung, cột có kiểu (cần pyarrow; thiếu thì bỏ qua, ghi rõ trong manifest)
    <job>/dataset/schema.json      tên bảng, khoá chính, khoá ngoại, kiểu và ý nghĩa từng cột, đơn vị
    <job>/dataset/manifest.json    số dòng, SHA-256 từng file, phiên bản lược đồ
    <job>/dataset/digest.json      bản tóm tắt < 6 KB cho agent: đọc một lần là biết job có gì và hỏi tiếp ở đâu

Toạ độ: điểm PDF (1/72 inch), gốc trên-trái, hệ của tờ MỚI trừ khi cột ghi rõ `_old`. Mục "bỏ" cũng đã quy về hệ tờ mới;
muốn tìm lại trên tờ CŨ thì trừ `pairs.offset_dx / offset_dy` (tờ in lệch trang có offset lớn — giám khảo độc lập vòng 2 đã
tưởng 248 mục "bỏ" của E-10205-GEN sai vị trí vì bảng lúc đó không ghi offset). Khoá tờ (`key`) = số hiệu bản vẽ
không kèm lần phát hành, ví dụ `M-10109-ZNA`. `side` = old | new.
"""
from __future__ import annotations

import hashlib
import json
import time
from collections import Counter
from functools import lru_cache
from pathlib import Path

from . import diff, equipment, markcloud, systems

SCHEMA_VERSION = 2

# bảng -> (khoá chính, mô tả, [(cột, kiểu, ý nghĩa)])   kiểu: str | int | float | bool | list[str]
TABLES: dict = {
    "sheets": (["sheet_id"], "Mỗi tờ bản vẽ của mỗi bộ phát hành.", [
        ("sheet_id", "str", "side:key"), ("side", "str", "old | new"), ("key", "str", "số hiệu bản vẽ, khoá ghép cặp"),
        ("file", "str", "tên file PDF"), ("rev", "str", "lần phát hành ghi trên tên file"), ("group", "str", "bộ môn"),
        ("zone", "str", "khu (GEN, ZNA…)"), ("kind", "str", "mat_bang | so_do_nguyen_ly | chi_tiet | legend_ghi_chu"),
        ("levels", "str", "tầng đọc từ tên bản vẽ"), ("title", "str", "tên bản vẽ"), ("scale", "str", "tỉ lệ ghi ở khung tên"),
        ("pair_status", "str", "trạng thái ghép cặp của tờ"), ("n_text", "int", "số chữ lớp text"), ("n_shx", "int", "số chữ SHX")]),
    "pairs": (["key"], "Mỗi cặp tờ cũ | mới và kết quả so sánh.", [
        ("key", "str", ""), ("pair_id", "int", "số thứ tự trong job (dùng cho REST cũ)"), ("status", "str", "co_thay_doi | khong_doi_noi_dung | doi_so | moi | bo | ngoai_pham_vi"),
        ("group", "str", ""), ("zone", "str", ""), ("kind", "str", ""), ("levels", "str", ""), ("title", "str", ""),
        ("old_file", "str", ""), ("new_file", "str", ""), ("title_changed", "bool", ""), ("rev_changed", "bool", ""),
        ("n_changed", "int", "chữ SỬA trong vùng vẽ"), ("n_added", "int", "chữ THÊM trong vùng vẽ"), ("n_removed", "int", "chữ BỎ trong vùng vẽ"),
        ("n_moved", "int", "chữ dời chỗ"), ("n_block_moved", "int", "trong đó thuộc khối dời xa"), ("raster_change_pct", "float", "% điểm ảnh vùng vẽ đổi"),
        ("offset_dx", "float", "lệch trang cũ -> mới theo x (pt): toạ độ tờ CŨ = toạ độ trong bảng − offset. Thường ≈ 0; tờ in lệch thì lớn (PRJ: E-10205-GEN −47,0)"),
        ("offset_dy", "float", "lệch trang cũ -> mới theo y (pt)"),
        ("n_points", "int", "số điểm thay đổi (mây)"), ("n_equipment_changed", "int", "mã thiết bị thêm + bỏ + đổi trên cặp này"),
        ("n_size_rows_changed", "int", "dòng cỡ ống / ống gió / thang máng đổi số nhãn"),
        ("pdf_highlight", "str", "đường dẫn tương đối trong job"), ("pdf_split", "str", ""), ("pdf_cards", "str", ""), ("pdf_cloud", "str", "")]),
    "changes": (["change_id"], "Mỗi chữ sửa / thêm / bỏ / dời chỗ. Bảng nhãn cho học máy phân loại thay đổi.", [
        ("change_id", "str", "băm 12 ký tự của (key, loại, chữ, vị trí) — không đổi giữa các lần chạy cùng dữ liệu"), ("key", "str", "-> pairs.key"),
        ("kind", "str", "sua | them | bo | doi_cho | doi_cho_khoi"), ("zone", "str", "vung_ve | khung_ten"),
        ("old_text", "str", ""), ("new_text", "str", ""), ("x0", "float", ""), ("y0", "float", ""), ("x1", "float", ""), ("y1", "float", ""),
        ("point_no", "int", "-> points.no (0 = không thuộc điểm nào: khung tên, dời chỗ)"), ("equipment_tag", "str", "mã thiết bị gần nhất của điểm"),
        ("label_cls", "str", "ong | gas_lanh | ong_gio | thang_mang | busduct | thiet_bi | '' — loại nhãn của chữ"),
        ("group", "str", ""), ("sheet_kind", "str", "")]),
    "points": (["point_id"], "Mỗi điểm thay đổi = một mây trên PDF = một thẻ ảnh cắt.", [
        ("point_id", "str", "key#no"), ("key", "str", "-> pairs.key"), ("no", "int", ""), ("kind", "str", "sua | them | bo | net (tuyến / thiết bị) | may (thiết kế khoanh mây, không thấy đổi)"),
        ("cloud", "str", "mây hiệu chỉnh của thiết kế bao quanh điểm: REV · ngày · số tam giác; rỗng = ngoài mây"),
        ("geometry", "str", "tuyến / thiết bị đổi kiểu gì, dài bao nhiêu nét, lớp CAD nào"),
        ("x0", "float", ""), ("y0", "float", ""), ("x1", "float", ""), ("y1", "float", ""),
        ("n_sua", "int", ""), ("n_them", "int", ""), ("n_bo", "int", ""), ("n_net", "int", "số vùng tuyến / thiết bị đổi"),
        ("equipment_tag", "str", ""), ("label", "str", "dòng chữ ghi cạnh mây"), ("group", "str", ""), ("sheet_kind", "str", "")]),
    "equipment": (["eq_id"], "Mỗi lần một mã thiết bị xuất hiện trên một tờ.", [
        ("eq_id", "str", "side:key:tag:thứ tự"), ("side", "str", ""), ("key", "str", "-> sheets"), ("tag", "str", "mã thiết bị"),
        ("prefix", "str", ""), ("family", "str", "họ hệ thống"), ("area", "str", "phần thứ hai của mã (khu: H, O, A…)"),
        ("ref", "bool", "true = mã chỉ được NHẮC TỚI trong một câu dẫn (TO MSB-2-C); false = mã ĐẶT trên tờ"),
        ("units", "int", "số thiết bị mà mã (có thể là mã gộp 1~5) chỉ tới"),
        ("x", "float", ""), ("y", "float", ""), ("attrs", "list[str]", "dòng thông số có đơn vị trong 70 pt"),
        ("streams", "list[str]", "loại gió E/A, O/A…"), ("feed", "str", "mã tủ + lộ gần nhất trên bản vẽ điện"),
        ("segments", "list[str]", "nhãn cỡ ống / ống gió gán theo thiết bị gần nhất"), ("group", "str", ""), ("sheet_kind", "str", "")]),
    "equipment_register": (["tag"], "Sổ thiết bị cả hai bộ: mỗi mã một dòng.", [
        ("tag", "str", ""), ("prefix", "str", ""), ("family", "str", ""), ("flow", "str", "luồng hệ"), ("major", "bool", "thiết bị lớn"),
        ("in_old", "bool", ""), ("in_new", "bool", ""), ("change", "str", "giu | them | bo"),
        ("where", "str", "to_da_ghep | to_moi | to_bo | ngoai_pham_vi — tờ chứa mã thêm / bỏ"),
        ("sheets_old", "list[str]", ""), ("sheets_new", "list[str]", "")]),
    "equipment_changes": (["key", "tag"], "Mã có ở cả hai bộ trên cùng một cặp tờ nhưng đổi thông số, đoạn ống, nguồn cấp hoặc số lần xuất hiện.", [
        ("key", "str", ""), ("tag", "str", ""), ("family", "str", ""), ("n_old", "int", ""), ("n_new", "int", ""),
        ("attrs_old", "list[str]", ""), ("attrs_new", "list[str]", ""), ("segments_old", "list[str]", ""), ("segments_new", "list[str]", ""),
        ("feeds_old", "list[str]", ""), ("feeds_new", "list[str]", "")]),
    "system_labels": (["side", "key", "flow", "cls", "system", "size"], "Số NHÃN theo hệ trên từng tờ: cỡ ống, ống gió, thang máng, busduct, thiết bị.", [
        ("side", "str", ""), ("key", "str", ""), ("flow", "str", "luồng hệ"), ("cls", "str", "ong | gas_lanh | ong_gio | thang_mang | busduct | thiet_bi"),
        ("system", "str", "mã hệ ghi trên nhãn (CW, SAD…) hoặc loại (Máng cáp…)"), ("size", "str", "DN50 · 600x400 · W700xH100 · 2500A · mã thiết bị"),
        ("n", "int", "số nhãn"), ("group", "str", ""), ("sheet_kind", "str", ""), ("pair_status", "str", "")]),
    "rooms": (["sheet", "room_no"], "Phòng trên mặt bằng phát hành đầu và mã loại căn ở hai bộ sau.", [
        ("sheet", "str", ""), ("floors", "str", "các tầng tờ này đại diện"), ("room_no", "str", "CH01…"), ("area", "str", ""),
        ("code_old", "str", "mã loại căn ở bộ cũ"), ("code_new", "str", "mã loại căn ở bộ mới"), ("x", "float", ""), ("y", "float", "")]),
    "room_types": (["code"], "Mỗi mã loại căn: tên, số căn cũ | mới, tầng.", [
        ("code", "str", ""), ("name", "str", ""), ("old_total", "int", ""), ("new_total", "int", ""),
        ("old_floors", "list[str]", ""), ("new_floors", "list[str]", "")]),
}
TABLES["cad_files"] = (["key"], "Mỗi cặp tệp CAD cũ | mới (không kể xref).", [
    ("key", "str", "số bản vẽ"), ("group", "str", "bộ môn"), ("status", "str", "co_thay_doi | khong_doi | khong_doi_noi_dung | ve_lai | tach_to | moi | bo | loi"),
    ("old_file", "str", ""), ("new_file", "str", ""), ("n_added", "int", "thực thể thêm, cộng Model và các layout"), ("n_removed", "int", ""), ("n_modified", "int", ""),
    ("n_text_added", "int", "dòng chữ chỉ có ở bản mới"), ("n_text_removed", "int", ""), ("truncated", "bool", "true = danh sách từng đối tượng bị công cụ cắt ở 500 mục mỗi không gian"),
    ("pdf_old", "bool", "bộ cũ có PDF cùng số"), ("pdf_new", "bool", "bộ mới có PDF cùng số"), ("error", "str", "")])
TABLES["cad_changes"] = (["change_id"], "Mỗi đối tượng CAD thêm / bỏ / sửa, và mỗi dòng chữ khác nhau của tệp vẽ lại.", [
    ("change_id", "str", ""), ("key", "str", "-> cad_files.key"), ("kind", "str", "added | removed | modified"), ("space", "str", "Model hoặc tên layout"), ("layer", "str", ""),
    ("entity", "str", "LINE, TEXT, INSERT…; CHU = chỉ so theo chữ"), ("detail", "str", ""), ("x0", "float", "đơn vị bản vẽ CAD"), ("y0", "float", ""), ("x1", "float", ""), ("y1", "float", "")])
TABLES["arch_points"] = (["point_id"], "Kiểm soát kiến trúc: mỗi điểm thay đổi đánh số trên PDF hai bên (bước kien-truc).", [
    ("point_id", "str", "0151-01: số bản vẽ - số điểm, trùng số trong mây, bảng ghi chú và Excel"), ("key", "str", "-> pairs.key"), ("sheet", "str", "số bản vẽ rút gọn"), ("no", "int", "trên xuống, trái sang phải"),
    ("topic", "int", "1 mặt bằng, đứng, cắt | 2 cấu tạo sàn, tường, trần | 3 vệ sinh, thang bộ, thang máy | 4 cửa, vách kính, lam | 5 chống thấm"), ("type", "str", "sua | them | bo | net"),
    ("loc", "str", "trục, ví dụ C14–C15 / D18–D19"), ("old_text", "str", "nội dung bên cũ, mỗi dòng một ý"), ("new_text", "str", "nội dung bên mới"),
    ("x0", "float", "khung mây trên tờ MỚI (pt)"), ("y0", "float", ""), ("x1", "float", ""), ("y1", "float", "")])
TABLES["arch_doors"] = (["door_id"], "Từng bộ cửa đọc trên tờ định vị cửa (không có tờ đó thì trên mặt bằng).", [
    ("door_id", "str", "side:sheet:thứ tự"), ("side", "str", "old | new"), ("sheet", "str", ""), ("code", "str", "ký hiệu cửa"), ("fire", "str", "cấp ngăn cháy EI-60, EIW-30"), ("stc", "str", "cách âm STC-35"),
    ("access", "str", "ký hiệu kiểm soát ra vào ghi cạnh cửa"), ("loc", "str", "trục")])
TABLES["arch_rooms"] = (["room_id"], "Phòng đọc trên mặt bằng kiến trúc: từ thẻ phòng và từ bảng diện tích.", [
    ("room_id", "str", "side:sheet:nguồn:mã:thứ tự"), ("side", "str", "old | new"), ("sheet", "str", ""), ("source", "str", "the = thẻ trên mặt bằng | bang = bảng diện tích"), ("code", "str", ""), ("name", "str", ""),
    ("area", "float", "m²"), ("ffl", "str", ""), ("slab", "str", "loại sàn"), ("finish", "str", "thẻ hoàn thiện"), ("loc", "str", "trục")])
TABLES["arch_checks"] = (["check_id"], "Điều cần hỏi thiết kế, tìm trong bản mới.", [
    ("check_id", "str", ""), ("sheet", "str", ""), ("type", "str", "Tham chiếu gãy | Trùng mã phòng | Bảng thiếu phòng | Mặt bằng thiếu thẻ | Diện tích lệch | Chữ bỏ dở"), ("text", "str", "")])
FOREIGN_KEYS = [["arch_points.key", "pairs.key"], ["cad_changes.key", "cad_files.key"], ["cad_files.key", "pairs.key (khi có PDF cùng số)"], ["changes.key", "pairs.key"], ["points.key", "pairs.key"], ["changes.point_no", "points.no (cùng key)"],
                ["equipment.key", "sheets.key (cùng side)"], ["equipment.tag", "equipment_register.tag"],
                ["equipment_changes.key", "pairs.key"], ["system_labels.key", "sheets.key (cùng side)"]]
USES = {
    "tra_nhanh": "digest.json rồi lọc bảng theo key / tag / flow — không cần mở pairs.json (hàng chục MB).",
    "hoc_may": "changes: đặc trưng = kind, zone, label_cls, group, sheet_kind, độ dài chữ, vị trí; nhãn do người duyệt gắn thêm (chưa có cột nhãn). "
               "points: gom điểm thành cụm để học 'điểm nào đáng xem'. Chưa có mô hình nào được dựng.",
    "milp": "pairs + points + equipment_register: phân việc soát bản vẽ theo người / thời gian (biến = cặp tờ, trọng số = n_points, ràng buộc = bộ môn). "
            "rooms + room_types: gán loại căn cho tờ điển hình. Chưa có mô hình nào được dựng; venv chưa cài pulp / ortools.",
}


def _cid(*parts) -> str:
    return hashlib.sha1("|".join(str(p) for p in parts).encode("utf-8")).hexdigest()[:12]


def _json(path: Path):
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None


def _index(path: Path, field: str = "file") -> dict:
    d = _json(path)
    if isinstance(d, list):
        return {e["key"]: e.get(field, "") for e in d}
    if isinstance(d, dict):
        return {k: (v.get(field) or v.get("pdf") or "") for k, v in d.items() if isinstance(v, dict) and not v.get("error")}
    return {}


def collect(job_dir: Path) -> dict:
    """Dựng mọi bảng trong bộ nhớ từ các file của job. Bảng nào thiếu nguồn thì rỗng (ghi trong manifest)."""
    job_dir = Path(job_dir)
    pairs = json.loads((job_dir / "pairs.json").read_text(encoding="utf-8"))["pairs"]
    eq = _json(job_dir / "equipment.json") or {"sheets": {"old": {}, "new": {}}, "families": [], "by_pair": {}}
    sy = _json(job_dir / "systems.json") or {"rows": [], "by_pair": {}, "major": []}
    prof = equipment.load_profile()
    flows = prof.get("system_flows") or {}
    split, cards_idx, cloud = _index(job_dir / "pdf_split" / "index.json"), _index(job_dir / "cards" / "index.json", "pdf"), _index(job_dir / "pdf_cloud" / "index.json")
    by_key = {p["key"]: p for p in pairs}
    t: dict = {name: [] for name in TABLES}

    arch_n = {s["key"]: (len(s["points"]), s.get("pdf", "")) for s in (_json(job_dir / "kien-truc.json") or {}).get("sheets", ())}
    for p in pairs:
        for side in ("old", "new"):
            r = p.get(side)
            if r:
                t["sheets"].append({"sheet_id": f"{side}:{p['key']}", "side": side, "key": p["key"], "file": r["file"], "rev": r.get("rev", ""),
                                    "group": p["group"], "zone": p["zone"], "kind": p["kind"], "levels": p.get("levels", ""),
                                    "title": r.get("title", ""), "scale": r.get("scale", ""), "pair_status": p["status"],
                                    "n_text": r.get("n_text", 0), "n_shx": r.get("n_shx", 0)})
        d = p.get("diff") or {}
        td, n_points = d.get("text") or {}, 0
        if td and not d.get("error") and not d.get("broken_plot"):
            points, meta = markcloud.plan_points(p, eq["sheets"]["old"].get(p["key"]), eq["sheets"]["new"].get(p["key"]))
            n_points = len(points)
            if p["key"] in arch_n:                                   # tờ kiến trúc: điểm nằm ở arch_points, chỉ giữ một cách đếm
                n_points, points = arch_n[p["key"]][0], [{**pt, "no": 0} for pt in points]
            for pt in points:
                b = pt["box"]
                if p["key"] not in arch_n:
                    t["points"].append({"point_id": f"{p['key']}#{pt['no']}", "key": p["key"], "no": pt["no"], "kind": pt["kind"],
                                    "cloud": " ; ".join(diff.cloud_text(c) for c in pt["clouds"]), "geometry": diff.geo_text(pt["geo"]) if pt["geo"] else "",
                                    "x0": b[0], "y0": b[1], "x1": b[2], "y1": b[3], "n_sua": pt["count"].get("sua", 0),
                                    "n_them": pt["count"].get("them", 0), "n_bo": pt["count"].get("bo", 0), "n_net": pt["count"].get("net", 0),
                                    "equipment_tag": pt["equipment"], "label": pt["label"], "group": p["group"], "sheet_kind": p["kind"]})
                for i in pt["items"]:
                    t["changes"].append(_change(p, i["kind"], "vung_ve", i["old_text"], i["new_text"], i["box"], pt["no"], pt["equipment"], prof))
            for kind, rows, ot, nt, bx in (("sua", td.get("changed", []), "old_text", "new_text", "new"),
                                           ("them", td.get("added", []), None, "text", "box"), ("bo", td.get("removed", []), "text", None, "box")):
                for c in rows:
                    if c.get("zone") != "vung_ve":
                        t["changes"].append(_change(p, kind, c.get("zone", ""), c.get(ot, "") if ot else "", c.get(nt, "") if nt else "", c[bx], 0, "", prof))
            for m in td.get("moved", []):
                t["changes"].append(_change(p, "doi_cho_khoi" if m.get("block") else "doi_cho", "vung_ve", m["text"], m["text"], m["new"], 0, "", prof))
        ep = eq["by_pair"].get(p["key"]) or {}
        body = td.get("body") or {}
        t["pairs"].append({"key": p["key"], "pair_id": p["id"], "status": p["status"], "group": p["group"], "zone": p["zone"], "kind": p["kind"],
                           "levels": p.get("levels", ""), "title": p.get("title", ""), "old_file": (p.get("old") or {}).get("file", ""),
                           "new_file": (p.get("new") or {}).get("file", ""), "title_changed": bool(p.get("title_changed")),
                           "rev_changed": bool(p.get("rev_changed")), "n_changed": body.get("changed", 0), "n_added": body.get("added", 0),
                           "n_removed": body.get("removed", 0), "n_moved": td.get("n_moved", 0), "n_block_moved": td.get("n_block_moved", 0),
                           "raster_change_pct": float((d.get("raster") or {}).get("body_change_pct") or 0.0), "n_points": n_points,
                           "offset_dx": float((td.get("offset") or [0, 0])[0]), "offset_dy": float((td.get("offset") or [0, 0])[1]),
                           "n_equipment_changed": len(ep.get("added", [])) + len(ep.get("removed", [])) + len(ep.get("changed", [])),
                           "n_size_rows_changed": len(sy["by_pair"].get(p["key"], [])),
                           "pdf_highlight": d.get("highlight_pdf") or "", "pdf_split": f"pdf_split/{split[p['key']]}" if split.get(p["key"]) else arch_n.get(p["key"], (0, ""))[1],
                           "pdf_cards": cards_idx.get(p["key"], ""), "pdf_cloud": cloud.get(p["key"], "")})

    for side in ("old", "new"):
        for key, eqs in eq["sheets"][side].items():
            seen: Counter = Counter()
            for e in eqs:
                seen[e["tag"]] += 1
                parts = e["tag"].split("-")
                t["equipment"].append({"eq_id": f"{side}:{key}:{e['tag']}:{seen[e['tag']]}", "side": side, "key": key, "tag": e["tag"],
                                       "prefix": e["prefix"], "family": e["family"], "area": parts[1] if len(parts) > 2 else "",
                                       "ref": bool(e.get("ref")), "units": int(e.get("units") or 1),
                                       "x": e["x"], "y": e["y"], "attrs": e["attrs"], "streams": e.get("streams", []), "feed": e.get("feed", ""),
                                       "segments": [s["size"] for s in e["segments"]], "group": by_key[key]["group"], "sheet_kind": by_key[key]["kind"]})
    reg: dict = {}
    for r in t["equipment"]:
        g = reg.setdefault(r["tag"], {"tag": r["tag"], "prefix": r["prefix"], "family": r["family"], "old": set(), "new": set()})
        g[r["side"]].add(r["key"])
    where = {x["tag"]: x["where"] for f in eq.get("families", []) for x in f["added"] + f["removed"]}
    fam_flow, major = flows.get("family_flow", {}), set(flows.get("major_prefixes", []))
    for g in sorted(reg.values(), key=lambda g: g["tag"]):
        t["equipment_register"].append({"tag": g["tag"], "prefix": g["prefix"], "family": g["family"], "flow": fam_flow.get(g["family"], systems.NO_FLOW),
                                        "major": g["prefix"] in major, "in_old": bool(g["old"]), "in_new": bool(g["new"]),
                                        "change": "giu" if g["old"] and g["new"] else "them" if g["new"] else "bo", "where": where.get(g["tag"], ""),
                                        "sheets_old": sorted(g["old"]), "sheets_new": sorted(g["new"])})
    for key, d in eq["by_pair"].items():
        for c in d["changed"]:
            fd = c.get("feeds") or {"old": [], "new": []}
            t["equipment_changes"].append({"key": key, "tag": c["tag"], "family": c["family"], "n_old": c["n_old"], "n_new": c["n_new"],
                                           "attrs_old": c["attrs"]["old"], "attrs_new": c["attrs"]["new"], "segments_old": c["segments"]["old"],
                                           "segments_new": c["segments"]["new"], "feeds_old": fd["old"], "feeds_new": fd["new"]})
    for r in sy["rows"]:
        p = by_key[r["key"]]
        t["system_labels"].append({**r, "group": p["group"], "sheet_kind": p["kind"], "pair_status": p["status"]})

    goc, sched = _json(job_dir / "loai_can_goc.json") or {}, _json(job_dir / "room_schedule.json") or {}
    for s in (goc.get("plans_lan0") or {}).get("sheets", []):
        for r in s.get("rooms", []):
            t["rooms"].append({"sheet": s.get("key", ""), "floors": ",".join(str(f) for f in s.get("floors", [])), "room_no": r.get("no", ""),
                               "area": r.get("area", ""), "code_old": r.get("old_code") or "", "code_new": r.get("new_code") or "",
                               "x": float(r.get("x") or 0), "y": float(r.get("y") or 0)})
    for r in sched.get("types", []):
        t["room_types"].append({"code": r["code"], "name": r.get("name", ""), "old_total": r.get("old_total", 0), "new_total": r.get("new_total", 0),
                                "old_floors": [str(f) for f in r.get("old_floors", [])], "new_floors": [str(f) for f in r.get("new_floors", [])]})
    for f in (_json(job_dir / "cad.json") or {}).get("files", []):
        sp, words = f.get("spaces") or [], [(k, t_, n) for k, name in (("added", "text_added"), ("removed", "text_removed")) for t_, n in f.get(name) or []]
        total = lambda k: sum(s[k] or 0 for s in sp if not s["redrawn"])
        t["cad_files"].append({"key": f["key"], "group": f["group"], "status": f["status"], "old_file": f["old"], "new_file": f["new"], "n_added": total("added"), "n_removed": total("removed"),
                               "n_modified": total("modified"), "n_text_added": sum(1 for w in words if w[0] == "added"), "n_text_removed": sum(1 for w in words if w[0] == "removed"),
                               "truncated": any(s["truncated"] for s in sp), "pdf_old": f["pdf_old"], "pdf_new": f["pdf_new"], "error": f["error"]})
        rows = [(c["kind"], s["space"], c["layer"] or "", c["entity"] or "", c["detail"], c["box"] or [None] * 4) for s in sp for c in s["changes"]]
        if f["status"] in ("ve_lai", "tach_to"):
            rows += [(k, "", "", "CHU", t_ + (f" (x{n})" if n > 1 else ""), [None] * 4) for k, t_, n in words]
        for i, (kind, space, layer, ent, detail, b) in enumerate(rows):
            t["cad_changes"].append({"change_id": _cid(f["key"], i, kind, detail), "key": f["key"], "kind": kind, "space": space, "layer": layer, "entity": ent, "detail": detail,
                                     **dict(zip(("x0", "y0", "x1", "y1"), b))})
    _arch(t, _json(job_dir / "kien-truc.json") or {})
    return t


def _arch(t: dict, d: dict) -> None:
    """Bốn bảng kiến trúc, lấy nguyên từ kien-truc.json, giữ thứ tự số bản vẽ -> số điểm."""
    for s in d.get("sheets", ()):
        for p in s["points"]:
            t["arch_points"].append({"point_id": p["id"], "key": s["key"], "sheet": s["short"], "no": p["no"], "topic": p["topic"], "type": p["type"], "loc": p["loc"],
                                     "old_text": "\n".join(filter(None, p["old_lines"])), "new_text": "\n".join(filter(None, p["new_lines"])), **dict(zip(("x0", "y0", "x1", "y1"), p["box"]))})
        for side in ("old", "new"):
            for i, o in enumerate(o for o in s.get(f"objects_{side}", ()) if o["kind"] in ("phong", "bang")):
                src = "the" if o["kind"] == "phong" else "bang"
                t["arch_rooms"].append({"room_id": f"{side}:{s['short']}:{src}:{o['key']}:{i}", "side": side, "sheet": s["short"], "source": src, "code": o["key"], "name": o.get("name", ""),
                                        "area": o.get("area"), "ffl": o.get("ffl", ""), "slab": o.get("st", ""), "finish": o.get("fin", ""), "loc": o.get("loc", "")})
    for i, o in enumerate((d.get("doors") or {}).get("doors", ())):
        t["arch_doors"].append({"door_id": f"{o['side']}:{o['sheet']}:{i}", **o})
    for i, c in enumerate(d.get("checks", ()), 1):
        t["arch_checks"].append({"check_id": f"{c['sheet']}:{i}", **c})


def _sqlite(path: Path, tables: dict) -> None:
    """Cùng các bảng đó trong MỘT tệp cơ sở dữ liệu SQLite (dataset/lpspec.sqlite) để phần mềm khác nối thẳng. Cột danh sách ghi dạng JSON."""
    import sqlite3
    tmp = path.with_suffix(".tmp")
    tmp.unlink(missing_ok=True)
    kinds = {"int": "INTEGER", "bool": "INTEGER", "float": "REAL"}
    db = sqlite3.connect(tmp)
    try:
        for name, (key, _d, cols) in TABLES.items():
            db.execute(f'CREATE TABLE "{name}" (' + ", ".join(f'"{c[0]}" {kinds.get(c[1], "TEXT")}' for c in cols) + ")")
            db.executemany(f'INSERT INTO "{name}" VALUES ({",".join("?" * len(cols))})',
                           [[json.dumps(r.get(c[0]), ensure_ascii=False) if c[1] == "list[str]" else r.get(c[0]) for c in cols] for r in tables[name]])
            db.execute(f'CREATE INDEX "ix_{name}" ON "{name}" (' + ", ".join(f'"{k}"' for k in key) + ")")
        db.commit()
    finally:
        db.close()
    tmp.replace(path)


def _change(p, kind, zone, old_text, new_text, box, point_no, tag, prof) -> dict:
    b = [round(float(v), 1) for v in box]
    text = new_text or old_text
    return {"change_id": _cid(p["key"], kind, old_text, new_text, *b), "key": p["key"], "kind": kind, "zone": zone, "old_text": old_text,
            "new_text": new_text, "x0": b[0], "y0": b[1], "x1": b[2], "y1": b[3], "point_no": point_no, "equipment_tag": tag,
            "label_cls": label_class(text, prof), "group": p["group"], "sheet_kind": p["kind"]}


def label_class(text: str, prof: dict) -> str:
    t = " ".join(text.split()).upper()
    if prof["_tag"].match(t):
        return "thiet_bi"
    if systems._PIPE_SYS.search(t) or systems._PIPE_PRE.search(t) or systems._PIPE_BARE.match(t):
        return "ong"
    if systems._REFRIG.match(t):
        return "gas_lanh"
    if systems._DUCT.match(t):
        return "ong_gio"
    if systems._TRAY.search(t):
        return "thang_mang"
    return "busduct" if systems._BUS.search(t) else ""


def digest(job_dir: Path, tables: dict) -> dict:
    """Tóm tắt cho agent. Mọi số đếm lấy từ chính các bảng vừa dựng."""
    job_dir = Path(job_dir)
    pr, pts, reg = tables["pairs"], tables["points"], tables["equipment_register"]
    sy = _json(job_dir / "systems.json") or {}
    top = sorted((p for p in pr if p["n_points"]), key=lambda p: -p["n_points"])[:12]
    fam: dict = {}
    for r in reg:
        f = fam.setdefault(r["family"], Counter())
        f[r["change"]] += 1
    flows = []
    for f in sy.get("flows", []):
        for cls, c in f["classes"].items():
            n = c["n_labels"]
            flows.append({"flow": f["flow"], "cls": cls, "paired_old": n["paired_old"], "paired_new": n["paired_new"],
                          "all_old": n["all_old"], "all_new": n["all_new"], "n_sizes_changed": c.get("n_sizes_changed", 0)})
    ps = sy.get("panels_sld") or {}
    return {
        "job": job_dir.name, "built": time.strftime("%Y-%m-%d %H:%M:%S"), "schema_version": SCHEMA_VERSION,
        "releases": _json(job_dir / "job.json"),
        "pairs": {"n": len(pr), "by_status": dict(Counter(p["status"] for p in pr).most_common()),
                  "changed_by_group": dict(Counter(p["group"] for p in pr if p["status"] == "co_thay_doi").most_common()),
                  "changed_by_kind": dict(Counter(p["kind"] for p in pr if p["status"] == "co_thay_doi").most_common())},
        "text_changes_in_drawing_area": {k: sum(p[f] for p in pr) for k, f in (("sua", "n_changed"), ("them", "n_added"), ("bo", "n_removed"))},
        "points": {"n": len(pts), "by_kind": dict(Counter(p["kind"] for p in pts).most_common()),
                   "with_equipment": sum(1 for p in pts if p["equipment_tag"]),
                   "top_sheets": [{"key": p["key"], "n_points": p["n_points"], "group": p["group"], "kind": p["kind"]} for p in top]},
        "equipment": {"n_tags": len(reg), "by_family": {k: dict(v) for k, v in sorted(fam.items())},
                      "major": dict(Counter(r["change"] for r in reg if r["major"]))},
        "system_flows": flows,
        "panels_on_single_line": {k: ps.get(k, {}).get("n_panels") for k in ("old", "new")} | {"added": len(ps.get("added", [])), "removed": len(ps.get("removed", []))},
        "rooms": {"n_rooms": len(tables["rooms"]), "n_types": len(tables["room_types"]),
                  "total_old": sum(r["old_total"] for r in tables["room_types"]), "total_new": sum(r["new_total"] for r in tables["room_types"])},
        "cad": dict(Counter(f["status"] for f in tables["cad_files"]).most_common()),
        "arch": {"points": len(tables["arch_points"]), "by_topic": dict(sorted(Counter(str(p["topic"]) for p in tables["arch_points"]).items())),
                 "doors": {v: sum(1 for d in tables["arch_doors"] if d["side"] == v) for v in ("old", "new")}, "checks": len(tables["arch_checks"])},
        "tables": {k: len(v) for k, v in tables.items()},
        "products": {k: (job_dir / k).is_file() or (job_dir / k).is_dir() for k in
                     ("bao-cao.html", "kiem-soat-kien-truc.html", "so-sanh-cad.html", "so-sanh-tung-diem.html", "thay-doi.xlsx", "khoi-luong.html", "khoi-luong-cad.html", "dien/index.html", "pdf", "pdf_split", "pdf_cards", "pdf_cloud", "bang-layout-loai-can.pdf", "loai-can-goc.html")},
        "next": "Lọc bảng: service.query(job, bảng, where={cột: giá trị}) · một tờ: service.sheet(job, key) · một mã thiết bị: service.equipment_of(job, tag).",
    }


def build(job_dir: Path, log=print) -> dict:
    job_dir = Path(job_dir)
    t0 = time.perf_counter()
    tables = collect(job_dir)
    out = job_dir / "dataset"
    out.mkdir(exist_ok=True)
    files, parquet_note = {}, ""
    try:
        import pyarrow as pa
        import pyarrow.parquet as pq
        types = {"str": pa.string(), "int": pa.int64(), "float": pa.float64(), "bool": pa.bool_(), "list[str]": pa.list_(pa.string())}
    except ImportError:
        pa = None
        parquet_note = "chưa cài pyarrow — chỉ có JSONL"
    for name, (_key, _desc, cols) in TABLES.items():
        rows = tables[name]
        names = [c[0] for c in cols]
        path = out / f"{name}.jsonl"
        with path.open("w", encoding="utf-8", newline="\n") as fh:
            for r in rows:
                fh.write(json.dumps({k: r.get(k) for k in names}, ensure_ascii=False) + "\n")
        files[f"{name}.jsonl"] = {"rows": len(rows), "sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "bytes": path.stat().st_size}
        if pa is not None:
            schema = pa.schema([(c[0], types[c[1]]) for c in cols])
            pq.write_table(pa.Table.from_pylist([{k: r.get(k) for k in names} for r in rows], schema=schema), out / f"{name}.parquet")
            files[f"{name}.parquet"] = {"rows": len(rows), "bytes": (out / f"{name}.parquet").stat().st_size}
    _sqlite(out / "lpspec.sqlite", tables)
    files["lpspec.sqlite"] = {"tables": len(TABLES), "bytes": (out / "lpspec.sqlite").stat().st_size}
    schema_doc = {"schema_version": SCHEMA_VERSION, "units": "điểm PDF (1/72 inch), gốc trên-trái, hệ tờ MỚI",
                  "tables": {n: {"primary_key": k, "description": d, "columns": [{"name": c[0], "type": c[1], "meaning": c[2]} for c in cols]}
                             for n, (k, d, cols) in TABLES.items()},
                  "foreign_keys": FOREIGN_KEYS, "uses": USES}
    (out / "schema.json").write_text(json.dumps(schema_doc, ensure_ascii=False, indent=1), encoding="utf-8")
    dg = digest(job_dir, tables)
    (out / "digest.json").write_text(json.dumps(dg, ensure_ascii=False, indent=1), encoding="utf-8")
    manifest = {"schema_version": SCHEMA_VERSION, "built": dg["built"], "files": files, "parquet": parquet_note or "có",
                "empty_tables": [n for n, r in tables.items() if not r], "seconds": round(time.perf_counter() - t0, 1)}
    (out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
    log(f"du-lieu: {len(TABLES)} bảng · {sum(len(v) for v in tables.values())} dòng · digest {len(json.dumps(dg, ensure_ascii=False).encode('utf-8'))} byte · "
        f"{manifest['seconds']}s -> {out}")
    return {"dir": "dataset", "tables": {k: len(v) for k, v in tables.items()}, "manifest": manifest}


# ------------------------------------------------------------------ đọc lại (REST · MCP · agent)

@lru_cache(maxsize=32)
def _load(path: str, mtime: float) -> tuple:
    with open(path, encoding="utf-8") as fh:
        return tuple(json.loads(line) for line in fh if line.strip())


def table(job_dir: Path, name: str) -> tuple:
    """Một bảng dưới dạng tuple các dict. Có nhớ đệm theo thời điểm sửa file: gọi lại gần như tức thì."""
    if name not in TABLES:
        raise KeyError(f"không có bảng '{name}' — các bảng: {', '.join(TABLES)}")
    path = Path(job_dir) / "dataset" / f"{name}.jsonl"
    if not path.is_file():
        raise FileNotFoundError(f"chưa dựng bộ dữ liệu cho job này — chạy bước du-lieu ({path})")
    return _load(str(path), path.stat().st_mtime)


def query(rows, where: dict | None = None, contains: str = "", fields: list | None = None, limit: int = 100, offset: int = 0,
          sort: str = "") -> dict:
    """Lọc bảng: where = {cột: giá trị | [các giá trị]} (so bằng; với cột danh sách = có chứa) · contains = chuỗi con trong mọi cột chữ."""
    where = where or {}
    out = []
    needle = contains.upper()
    for r in rows:
        ok = True
        for k, v in where.items():
            cell = r.get(k)
            want = v if isinstance(v, (list, tuple, set)) else [v]
            hit = any(str(w) in [str(c) for c in cell] for w in want) if isinstance(cell, list) else str(cell) in [str(w) for w in want]
            if not hit:
                ok = False
                break
        if ok and needle and not any(needle in str(v).upper() for v in r.values() if isinstance(v, (str, list))):
            ok = False
        if ok:
            out.append(r)
    if sort:
        desc, col = sort.startswith("-"), sort.lstrip("-")
        out.sort(key=lambda r: (r.get(col) is None, r.get(col)), reverse=desc)
    total = len(out)
    out = out[offset:offset + max(0, limit)]
    if fields:
        out = [{k: r.get(k) for k in fields} for r in out]
    return {"total": total, "offset": offset, "returned": len(out), "rows": out}
