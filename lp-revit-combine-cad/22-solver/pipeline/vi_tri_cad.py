"""Bổ sung vị trí ký hiệu MEP từ dữ liệu CAD đã đọc vào graph dùng chung."""
import argparse
import copy
import hashlib
import json
import math
from collections import Counter, defaultdict

from mang import Mang


def _sources(files):
    out = []
    for f in files:
        sha = str(f.get("sha256", "")).lower()
        if len(sha) != 64 or any(c not in "0123456789abcdef" for c in sha):
            raise ValueError("source_sha_missing")
        out.append((f.get("vai"), f.get("ten"), sha, f.get("byte")))
    return Counter(out)


def _box(items):
    boxes = [e["bb"] for e in items]
    return [min(b[0] for b in boxes), min(b[1] for b in boxes),
            max(b[2] for b in boxes), max(b[3] for b in boxes)]


def _centre(b):
    return [(b[0] + b[2]) / 2, (b[1] + b[3]) / 2]


def _key(graph, node):
    key = node.get("khoa_vi_tri") or {
        "can": graph.get("key"), "he": node.get("bo_mon"),
        "loai": node.get("loai"), "handle": node.get("handle"),
    }
    if key.get("can") is None or not all(key.get(k) for k in ("he", "loai", "handle")):
        return None
    return json.dumps(key, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _current(graph):
    meta = graph.get("vi_tri_cad", {})
    active = meta.get("hien_hanh", meta.get("them"))
    if meta.get("version") == "1.0.0" and not active:
        active = None  # Bản cũ bỏ mất danh sách ID khi chạy lại.
    active = set(active) if active is not None else None
    return [n for n in graph["nodes"] if n.get("nguon") == "hinh_cad"
            and n.get("id", "").startswith("thiet_bi-vi-tri-")
            and (active is None or n["id"] in active)]


def _changes(before, after, tol_mm):
    changed = []
    for key in ("xy", "bb"):
        a, b = before.get(key), after.get(key)
        if a is None or b is None or len(a) != len(b) or any(abs(x - y) > tol_mm for x, y in zip(a, b)):
            changed.append(key)
    for key in ("cach_lay_diem", "vi_tri_lap", "nhan_gan", "khoi", "lop", "entity_ids"):
        if before.get(key) != after.get(key):
            changed.append(key)
    if _sources(before.get("nguon_tep", [])) != _sources(after.get("nguon_tep", [])):
        changed.append("nguon_tep")
    return changed


def doi_chieu_vi_tri(truoc, sau, tol_mm=0.1):
    """Phân loại hai snapshot bằng căn, hệ khung, loại và handle, giữ dữ liệu gốc.

    Hệ khung ACMV chưa xác nhận vai SA/RA/EA. Các khóa trùng hoặc thiếu được
    đưa vào mo_ho và không được tự ghép. Tệp đổi SHA luôn cần kiểm lại.
    """
    if not math.isfinite(tol_mm) or tol_mm < 0:
        raise ValueError("invalid_position_tolerance")
    indexes = []
    invalid = []
    for graph in (truoc, sau):
        index = defaultdict(list)
        for n in _current(graph):
            key = _key(graph, n)
            if key is None:
                invalid.append(n["id"])
            else:
                index[key].append(n)
        indexes.append(index)
    old, new = indexes
    result = {k: [] for k in ("giu", "chua_co", "can_kiem_doi", "khong_con_trong_nguon", "mo_ho")}
    if invalid:
        result["mo_ho"].append({"ly_do": "thieu_khoa_vi_tri", "ids": sorted(invalid)})
    for key in sorted(set(old) | set(new)):
        left, right = old[key], new[key]
        item = {"khoa": json.loads(key), "truoc": [n["id"] for n in left], "sau": [n["id"] for n in right]}
        if len(left) > 1 or len(right) > 1:
            item["ly_do"] = "nhieu_ung_vien_cung_khoa"
            result["mo_ho"].append(item)
        elif not left:
            result["chua_co"].append(item)
        elif not right:
            result["khong_con_trong_nguon"].append(item)
        else:
            fields = _changes(left[0], right[0], tol_mm)
            if fields:
                item["truong_doi"] = fields
                result["can_kiem_doi"].append(item)
            else:
                result["giu"].append(item)
    result["ghep_duoc"] = not result["mo_ho"]
    return result


def bo_sung_vi_tri(raw, graph):
    """Trả graph sao chép với các vị trí ứng viên, không xác nhận thiết kế hoặc Z.

    SHA ở đây xác nhận raw và graph cùng lần đọc. Caller vẫn phải kiểm SHA
    các tệp trên đĩa trước khi ghi vào Revit.
    """
    m = Mang(graph)
    sources = [n for n in graph["nodes"] if n["type"] == "tep_nguon"]
    if not sources or _sources(raw.get("files", [])) != _sources(sources):
        raise ValueError("source_mismatch")
    out = copy.deepcopy(graph)
    known = {n["id"]: n for n in out["nodes"]}
    added = []
    current = []
    for discipline in ("ACMV", "FP"):
        frames = [n for n in graph["nodes"] if n["type"] == "khung" and n.get("bo_mon") == discipline]
        if len(frames) != 1:
            raise ValueError("frame_ambiguous: " + discipline)
        frame = frames[0]
        shifts = [e["doi"] for e in m.cua("doi_ve_goc") if e["from"] == frame["id"]]
        if len(shifts) != 1 or len(shifts[0]) != 2 or not all(math.isfinite(v) for v in shifts[0]):
            raise ValueError("frame_shift_missing")
        shift = shifts[0]
        bb = frame["bb"]
        groups, labels = defaultdict(list), []
        for e in raw["entities"]:
            b = e.get("bb")
            if e.get("nen") or not b or len(b) != 4 or not all(math.isfinite(v) for v in b):
                continue
            x, y = _centre(b)
            if not (bb[0] <= x <= bb[2] and bb[1] <= y <= bb[3]):
                continue
            if e.get("chu", "").strip().upper().startswith("FCU"):
                labels.append(e)
            if e.get("t") in ("TEXT", "MTEXT", "ATTRIB") or not e.get("p"):
                continue
            chain = e.get("chen") or []
            if not chain and not e.get("id"):
                continue
            key = ("block", tuple(chain[:1])) if chain else ("entity", e.get("id"))
            groups[key].append(e)
        for key, entities in groups.items():
            names = {str(n).upper() for e in entities for n in e.get("khoi", [])}
            layers = {e.get("lop", "").upper() for e in entities}
            kind, evidence, source_point = None, "", "tam_khung_ky_hieu"
            selected = entities
            label = None
            if discipline == "FP" and "F-PENDANT SPRINKLER EXPOSED" in names:
                selected = [e for e in entities if e["t"] == "CIRCLE" and e.get("lop", "").upper() == "F-N-FITTING-25"]
                if len(selected) == 1:
                    kind, evidence, source_point = "dau_phun", "block đầu phun và một vòng tròn", "tam_vong_tron"
            elif discipline == "ACMV" and "M-AXIAL-FAN" in names:
                kind, evidence = "quat", "block M-AXIAL-FAN"
            elif discipline == "ACMV" and "MEP-M-GRILLES-50" in layers:
                selected = [e for e in entities if e.get("lop", "").upper() == "MEP-M-GRILLES-50"]
                if key[0] == "block" or (len(selected) == 1 and selected[0]["t"] == "LWPOLYLINE" and selected[0].get("kin")):
                    kind, evidence = "mieng_gio", "hình trên layer MEP-M-GRILLES-50"
            elif discipline == "ACMV" and "MEP-M-GENERAL-50" in layers:
                selected = [e for e in entities if e.get("lop", "").upper() == "MEP-M-GENERAL-50"]
                if key[0] == "block" and sum(e["t"] == "LWPOLYLINE" for e in selected) >= 2 and sum(e["t"] == "CIRCLE" for e in selected) >= 2 and labels:
                    pt = _centre(_box(selected))
                    nearest = min(labels, key=lambda e: math.dist(pt, _centre(e["bb"])))
                    if math.dist(pt, _centre(nearest["bb"])) <= 2500:
                        kind, evidence, label = "fcu", "block máy và nhãn FCU gần trong cùng khung", nearest["chu"]
            if not kind:
                continue
            bbox = _box(selected)
            point = _centre(bbox)
            point = [round(point[i] + shift[i], 4) for i in (0, 1)]
            bbox = [round(v + shift[i % 2], 4) for i, v in enumerate(bbox)]
            handle = key[1][0] if key[0] == "block" else key[1]
            token = json.dumps([sorted(_sources(sources).elements()), frame["id"], handle, kind], ensure_ascii=False)
            nid = "thiet_bi-vi-tri-" + hashlib.sha256(token.encode()).hexdigest()[:16]
            node = dict(id=nid, type="thiet_bi", loai=kind, xy=point, bb=bbox, z=None,
                        bo_mon=discipline, nguon="hinh_cad", trang_thai="ung_vien_can_kiem",
                        duoc_dung=False, cach_lay_diem=source_point, ly_do=evidence,
                        frame_id=frame["id"], doi=list(shift), handle=handle,
                        entity_ids=sorted({e.get("id") for e in selected if e.get("id")}),
                        khoi=sorted(names), lop=sorted(layers), nguon_tep=copy.deepcopy(sources))
            node["khoa_vi_tri"] = {"can": copy.deepcopy(graph.get("key")), "he": discipline,
                                    "loai": kind, "handle": handle}
            if kind == "mieng_gio":
                node["vi_tri_lap"] = "cua" if "M-DOOR-GRILLE" in names else "chua_xac_nhan"
            if label:
                node["nhan_gan"] = label
            if nid in known and _changes(known[nid], node, 0.00001):
                revision = json.dumps(node, ensure_ascii=False, sort_keys=True)
                nid += "-" + hashlib.sha256(revision.encode()).hexdigest()[:12]
                node["id"] = nid
            current.append(node)
            if nid in known:
                continue
            out["nodes"].append(node)
            out["edges"].append(dict(id="thuoc-khung-" + nid, type="thuoc_khung", **{"from": nid, "to": frame["id"]}))
            known[nid] = node
            added.append(nid)
    counts = out.get("dem", {})
    if isinstance(counts.get("nut"), dict):
        counts["nut"] = dict(Counter(n["type"] for n in out["nodes"]))
    if isinstance(counts.get("canh"), dict):
        counts["canh"] = dict(Counter(e["type"] for e in out["edges"]))
    snapshot = {"nodes": current, "key": graph.get("key")}
    active_ids = [n["id"] for n in current]
    out["vi_tri_cad"] = dict(version="1.1.0", them=active_ids, hien_hanh=active_ids,
                              them_luot_nay=added, doi_chieu=doi_chieu_vi_tri(graph, snapshot), can_kiem=True,
                              ghi_chu="Vị trí từ ký hiệu. Z và ánh xạ thiết bị Revit cần đo riêng.")
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--raw", required=True)
    p.add_argument("--can", required=True)
    p.add_argument("--ra", required=True)
    args = p.parse_args()
    with open(args.raw, encoding="utf-8-sig") as f:
        raw = json.load(f)
    with open(args.can, encoding="utf-8-sig") as f:
        graph = json.load(f)
    result = bo_sung_vi_tri(raw, graph)
    with open(args.ra, "x", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    print(json.dumps({"ok": True, "them": len(result["vi_tri_cad"]["them"]), "ra": args.ra}, ensure_ascii=False))


if __name__ == "__main__":
    main()
