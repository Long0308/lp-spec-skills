# -*- coding: utf-8 -*-
"""Kho nhớ mặt bằng cơ điện theo căn, chạy cả dự án theo tệp tiến độ, đối chiếu trục đứng dùng chung, ghép với sơ đồ nguyên lý.

  <kho>/<dự án>/<CĂN>.json              tài liệu nút + cạnh của một căn
  <kho>/<dự án>/<CĂN>.thoat.svg         bản chi tiết hệ thoát nước     (.chong.svg bản chồng các hệ, .khong-gian.svg bản đồ không gian)
  <kho>/<dự án>/<CĂN>.khoang-ho.json    tuyến, đường kính ngoài, chỗ đè, cặp song song cho lõi khoảng hở trong Revit
  <kho>/<dự án>/<CĂN>.mang.json         bản chép nét, ký hiệu ống của riêng bản vẽ đó, để tách ống khi hai căn chung trục vẽ kèm ống của nhau (plan_share)
  <kho>/<dự án>/chi-muc.json            mỗi căn một dòng, trục dùng chung, phép đo giữa hai căn, câu hỏi cho chủ dự án
  <kho>/<dự án>/TANG-<n>.md             bảng tầng cho người đọc

Kho mặc định là <LPSPEC_OUT>/mat-bang, nằm ngoài kho mã. Đọc lại một căn không đọc lại CAD; tệp nguồn đã đổi thì kết quả mang cờ `nguon_da_doi`.
"""
from __future__ import annotations

import json
import math
import re
import unicodedata
from collections import Counter, defaultdict
from functools import lru_cache
from pathlib import Path

from . import mep_plan, plan_graph, plan_share, plan_source, plan_view
from .config import OUT_DIR

INDEX = "chi-muc.json"


@lru_cache(maxsize=1)
def reader_mark() -> str:
    """Dấu của chính mã đọc: sửa mã mà quên tăng số phiên bản thì bản đã cất vẫn bị coi là cũ."""
    here = Path(__file__).parent
    return plan_source.digest(*(plan_source.sha256(f) for f in (here / "mep_plan.py", *sorted(here.glob("plan_*.py")))))


def slug(name: str) -> str:
    s = unicodedata.normalize("NFD", (name or "").replace("đ", "d").replace("Đ", "D"))
    return re.sub(r"[^A-Za-z0-9]+", "-", "".join(c for c in s if not unicodedata.combining(c))).strip("-") or "khong-ten"


def folder(project: str, store: str = "") -> Path:
    return Path(store or OUT_DIR / "mat-bang") / slug(project)


def _json(path) -> dict | None:
    return json.loads(Path(path).read_text(encoding="utf-8")) if path else None


def _write(path: Path, text: str) -> None:
    """Ghi qua tệp tạm rồi đổi tên: đọc song song không gặp tệp dở."""
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8", newline="\n")
    tmp.replace(path)


def _dump(path: Path, data, indent=None) -> None:
    _write(path, json.dumps(data, ensure_ascii=False, indent=indent))


def _stamp(source: Path) -> dict:
    st = source.stat()
    return {"duong_dan": str(source), "byte": st.st_size, "sua_luc_ns": st.st_mtime_ns}


def changed(doc: dict) -> bool:
    """Tệp bản vẽ hiện nay có khác tệp đã đọc không (so SHA khi cỡ hoặc giờ sửa đổi). Không còn tệp thì coi là đã đổi."""
    s = doc.get("nguon") or {}
    p = Path(s.get("duong_dan") or "")
    if not p.is_file():
        return True
    now = _stamp(p)
    if (now["byte"], now["sua_luc_ns"]) == (s["byte"], s["sua_luc_ns"]):
        return False
    return plan_source.sha256(p) != next(n["sha256"] for n in doc["nodes"] if n["type"] == "tep_nguon" and n["vai"] == "ban-ve")


def _base_key(prof: dict, material: str, table, book, page, mm_pt) -> str:
    return plan_source.digest(prof["_sha"], material, json.dumps(table, sort_keys=True), json.dumps(book, sort_keys=True), page, mm_pt, mep_plan.__version__, reader_mark())


def _pack(out: Path, unit: str) -> dict | None:
    f = out / f"{slug(unit)}.mang.json"
    return _json(f) if f.is_file() else None


def _same_source(stamp: dict | None, src: Path, sha: str | None) -> bool:
    if not stamp or stamp["duong_dan"] != str(src) or not src.is_file():
        return False
    now = _stamp(src)
    return (now["byte"], now["sua_luc_ns"]) == (stamp["byte"], stamp["sua_luc_ns"]) or plan_source.sha256(src) == sha


def read(source: str, profile: str, project: str = "du-an", unit: str = "", store: str = "", page: int = 1, mm_pt: float | None = None, material: str = "", size_table: str = "", colour_table: str = "", force: bool = False) -> dict:
    """Đọc một căn và cất vào kho. Tệp nguồn, hồ sơ, bảng cỡ không đổi thì trả bản đã cất (force để đọc lại). Căn đã được đọc trong một dự án thì vẫn tách ống theo các căn bên của lần đó."""
    old = _json(f) if unit and (f := folder(project, store) / f"{slug(unit)}.json").is_file() else {}
    return _read(source, profile, project, unit, store, page, mm_pt, material, size_table, colour_table, force, old.get("can_ben") or [], old.get("thu_tu") or 0)


def _read(source, profile, project, unit, store, page, mm_pt, material, size_table, colour_table, force, beside: list, order: int) -> dict:
    src, out = Path(source), folder(project, store)
    prof, table, book = mep_plan.profile(profile), _json(size_table), _json(colour_table)
    packs = [p for p in (_pack(out, u) for u in beside) if p]
    key = plan_source.digest(_base_key(prof, material, table, book, page, mm_pt), order, *(json.dumps({k: v for k, v in p.items() if k not in ("khoa", "nguon")}, sort_keys=True) for p in packs))
    if unit and not force and (f := out / f"{slug(unit)}.json").is_file():
        old = _json(f)
        if old.get("khoa_doc") == key and old["nguon"]["duong_dan"] == str(src) and not changed(old):
            return {**brief(old, out), "doc_lai": False}
    keep: dict = {}
    doc = mep_plan.read_unit(src, prof, unit, project, page, mm_pt, material, table, keep=keep, beside=packs, order=order)
    doc["nguon"], doc["khoa_doc"], doc["thu_tu"] = _stamp(src), key, order
    bad = plan_graph.problems(doc)
    if bad:
        raise RuntimeError("tài liệu không đúng khuôn: " + "; ".join(bad[:5]))
    out.mkdir(parents=True, exist_ok=True)
    name = slug(doc["key"]["can"])
    colour = plan_view.colours(prof, book)
    for kind in plan_view.SHEETS:
        _write(out / f"{name}.{kind}.svg", plan_view.sheet(kind, doc, prof, colour, keep["nen"]))
    _dump(out / f"{name}.khoang-ho.json", {"can": doc["key"]["can"], "don_vi": "mm", **doc["khoang_ho"]}, 1)
    _dump(out / f"{name}.json", doc)
    return {**brief(doc, out), "doc_lai": True}


def scan(source: str, profile: str, project: str, unit: str, store: str, material: str, size_table: str, colour_table: str, force: bool, order: int) -> bool:
    """Đọc riêng một bản vẽ để lấy bản chép nét (`<CĂN>.mang.json`). Trả đúng khi phải mở lại bản vẽ."""
    src, out = Path(source), folder(project, store)
    prof, table, book = mep_plan.profile(profile), _json(size_table), _json(colour_table)
    key, old = plan_source.digest(_base_key(prof, material, table, book, 1, None), order), _pack(out, unit)
    if old and not force and old.get("khoa") == key and _same_source(old["nguon"], src, old["nguon"].get("sha256")):
        return False
    keep: dict = {}
    mep_plan.read_unit(src, prof, unit, project, material=material, size_table=table, keep=keep, order=order)
    out.mkdir(parents=True, exist_ok=True)
    _dump(out / f"{slug(unit)}.mang.json", {**keep["mang"], "khoa": key, "nguon": {**_stamp(src), "sha256": plan_source.sha256(src)}})
    return True


def brief(doc: dict, out: Path) -> dict:
    n = slug(doc["key"]["can"])
    return {"can": doc["key"]["can"], "tang": doc["key"]["tang"], "path_used": doc["path_used"], "tom_tat": {k: v for k, v in doc["tom_tat"].items() if k != "vung_di_ong"}, "dem": doc["dem"], "canh_bao": [w["chu"] for w in doc["canh_bao"]],
            "tep": {"json": str(out / f"{n}.json"), "khoang_ho": str(out / f"{n}.khoang-ho.json"), **{k: str(out / f"{n}.{k}.svg") for k in plan_view.SHEETS}}, "giay": doc["giay"]}


def load(project: str, unit: str, store: str = "") -> dict:
    out = folder(project, store)
    f = out / f"{slug(unit)}.json"
    if not f.is_file():
        near = sorted(p.stem for p in out.glob("*.json") if "." not in p.stem and p.name != INDEX) if out.is_dir() else []
        hit = [n for n in near if n.upper().startswith(slug(unit).upper() + "-") or n.upper().endswith("-" + slug(unit).upper())]
        if len(hit) != 1:
            raise FileNotFoundError(f"chưa có căn '{unit}' trong dự án '{project}'" + (f"; đang có: {', '.join(near)}" if near else ""))
        f = out / f"{hit[0]}.json"
    doc = _json(f)
    doc["nguon_da_doi"] = changed(doc)
    return doc


def pick(doc: dict, system: str = "", kind: str = "") -> dict:
    """Phần của tài liệu theo hệ và loại nút; cạnh giữ lại khi còn đủ hai đầu."""
    if not system and not kind:
        return doc
    nodes = [n for n in doc["nodes"] if (not kind or n["type"] == kind) and (not system or n.get("he") == system or n["type"] == "he" and n["ma"] == system)]
    ids = {n["id"] for n in nodes}
    return {**{k: doc[k] for k in ("schema", "schema_version", "key", "he_da_nap", "he_thieu", "nguon_da_doi") if k in doc}, "loc": {"he": system, "loai": kind}, "nodes": nodes, "edges": [e for e in doc["edges"] if e["from"] in ids and e["to"] in ids]}


def units(project: str, store: str = "") -> list:
    out = folder(project, store)
    if not out.is_dir():
        raise FileNotFoundError(f"chưa có dự án '{project}' trong kho {out.parent}")
    rows = []
    for f in sorted(out.glob("*.json")):
        if f.name == INDEX or "." in f.stem:
            continue
        d = _json(f)
        rows.append({"can": d["key"]["can"], "tang": d["key"]["tang"], "nguon_da_doi": changed(d), "net_theo_he": d["tom_tat"]["net_theo_he"], "truc": len(d["tom_tat"]["truc"]), "cho_de": d["tom_tat"]["cho_de"], "canh_bao": d["tom_tat"]["canh_bao"], "json": str(f)})
    return rows


# ------------------------------------------------------------------ cả dự án

def schedule(path: str) -> dict:
    """Tệp tiến độ (JSON, ngoài kho mã). Đường dẫn tương đối tính từ thư mục của tệp."""
    p = Path(path).resolve()
    s = _json(p)
    for k in ("du_an", "ho_so", "can"):
        if not s.get(k):
            raise ValueError(f"tệp tiến độ thiếu khoá '{k}'")
    at = lambda v: str(v if Path(v).is_absolute() else p.parent / v) if v else ""
    for k in ("ho_so", "bang_co", "bang_mau", "kho", "goc"):
        s[k] = at(s.get(k))
    seen = Counter(c["ma"] for c in s["can"])
    if any(n > 1 for n in seen.values()):
        raise ValueError(f"tệp tiến độ có mã căn trùng: {[c for c, n in seen.items() if n > 1]}")
    s["can"] = sorted(s["can"], key=lambda c: c.get("thu_tu", 10 ** 6))
    return s


def _file_of(s: dict, c: dict) -> Path:
    if c.get("tep"):
        return Path(c["tep"] if Path(c["tep"]).is_absolute() else Path(s["goc"]) / c["tep"])
    d = Path(s["goc"]) / c["thu_muc"]
    if not d.is_dir():
        raise FileNotFoundError(f"không thấy thư mục {d}")
    found = sorted(f for f in d.iterdir() if f.suffix.lower() in (".dwg", ".dxf"))
    if len(found) != 1:
        raise ValueError(f"thư mục {d} có {len(found)} tệp CAD: khai 'tep' cho căn này")
    return found[0]


def _job(work, c: dict, *args) -> dict:
    try:
        return {"ma": c["ma"], "loi": "", "kq": work(*args)}
    except Exception as exc:                                             # một căn hỏng không được làm mất cả lượt: ghi nguyên văn vào bảng tầng
        return {"ma": c["ma"], "loi": f"{type(exc).__name__}: {exc}", "kq": None}


def _scan_one(job: tuple) -> dict:
    s, c, force = job
    return _job(lambda: scan(str(_file_of(s, c)), s["ho_so"], s["du_an"], c["ma"], s["kho"], s.get("vat_lieu") or "", s["bang_co"], s["bang_mau"], force, c.get("thu_tu") or 0), c)


def _one(job: tuple) -> dict:
    s, c, force, beside = job
    return _job(lambda: _read(str(_file_of(s, c)), s["ho_so"], s["du_an"], c["ma"], s["kho"], 1, None, s.get("vat_lieu") or "", s["bang_co"], s["bang_mau"], force, beside, c.get("thu_tu") or 0), c)


def _each(work, jobs: list, workers: int) -> list:
    from . import parallel
    if workers > 1 and len(jobs) > 1:
        with parallel.pool(min(workers, len(jobs)), each_gb=2.5) as ex:                     # bản vẽ có nền kiến trúc ra JSON hàng chục MB, lúc phân tích cần gấp nhiều lần
            return list(ex.map(work, jobs))
    return [work(j) for j in jobs]


def run_project(path: str, only: list | None = None, force: bool = False, workers: int = 3) -> dict:
    """Đọc mọi căn theo thứ tự trong tệp tiến độ. Lượt một chép nét từng bản vẽ, để biết căn nào vẽ kèm ống của căn nào; lượt hai đọc từng căn với bản chép của các căn bên. Sau đó đối chiếu
    trục dùng chung, đo giữa hai căn, thêm gợi ý cỡ từ căn khác, ghi chỉ mục và bảng tầng."""
    s = schedule(path)
    todo = [c for c in s["can"] if not only or c["ma"] in only]
    if only and len(todo) != len(set(only)):
        raise ValueError(f"tệp tiến độ không có căn: {sorted(set(only) - {c['ma'] for c in todo})}")
    first = _each(_scan_one, [(s, c, force) for c in todo], workers)
    errors, fresh = {r["ma"]: r["loi"] for r in first if r["loi"]}, {r["ma"] for r in first if r["kq"]}
    out = folder(s["du_an"], s["kho"])
    out.mkdir(parents=True, exist_ok=True)
    packs = {c["ma"]: p for c in s["can"] if c["ma"] not in errors and (p := _pack(out, c["ma"]))}
    beside = plan_share.neighbours(packs)
    again = {v for u in fresh for v in beside.get(u, ())}                                    # bản bên vừa đổi thì căn này phải tách ống lại
    jobs = [(s, c, force and c in todo, sorted(beside[c["ma"]])) for c in s["can"] if c["ma"] in packs and (c in todo or c["ma"] in again)]
    done = _each(_one, jobs, workers)
    errors.update({r["ma"]: r["loi"] for r in done if r["loi"]})
    docs = {}
    for c in s["can"]:
        f = out / f"{slug(c['ma'])}.json"
        if c["ma"] not in errors and f.is_file():
            docs[c["ma"]] = _json(f)
    shafts = compare_shafts(s["can"], docs, beside)
    prof = mep_plan.profile(s["ho_so"])
    for ma, n in cross_hints(s["can"], docs, prof, s.get("vat_lieu") or "", _json(s["bang_co"])).items():
        if n:
            _dump(out / f"{slug(ma)}.json", docs[ma])
    pairs = [_pair(docs[u], docs[v], beside[u][v], prof) for u, v in sorted({tuple(sorted((u, v))) for u in beside for v in beside[u]}) if u in docs and v in docs]
    asks = _asks(s["can"], docs, shafts, pairs, beside)
    rows = [_row(c, docs.get(c["ma"]), errors.get(c["ma"], "" if c["ma"] in docs else "chưa đọc trong lượt nào"), prof, out) for c in s["can"]]
    index = {"schema": plan_graph.SCHEMA + "/chi-muc", "schema_version": plan_graph.SCHEMA_VERSION, "du_an": s["du_an"], "can": rows, "truc_dung_chung": shafts["nodes"], "can_dung_truc": shafts["edges"], "giua_hai_can": pairs, "cau_hoi": asks}
    _dump(out / INDEX, index, 1)
    levels = sorted({r["tang"] for r in rows if r.get("tang") is not None})
    table = out / (f"TANG-{levels[0]}.md" if len(levels) == 1 else "BANG-TANG.md")
    _write(table, table_md(s, rows, shafts, prof, pairs, asks))
    read_ = fresh | {r["ma"] for r in done if r["kq"] and r["kq"]["doc_lai"]}
    names = {c["ma"] for c in todo}
    return {"du_an": s["du_an"], "so_can": len(todo), "doc_duoc": len(todo) - len(set(errors) & names), "hong": errors, "doc_lai": len(read_ & names), "tach_lai_vi_can_ben": sorted(read_ - names), "chi_muc": str(out / INDEX), "bang": str(table),
            "truc_dung_chung": shafts["nodes"], "cau_hoi": asks}


def _pair(a: dict, b: dict, seen: dict, prof: dict) -> dict:
    """Một cặp căn vẽ chồng lên nhau: ống nào của ai, và phép đo giữa ống hai căn."""
    u, v, rows = a["key"]["can"], b["key"]["can"], defaultdict(lambda: [0.0, 0])
    for d, me, other in ((a, u, v), (b, v, u)):
        for n in d["nodes"]:
            if n["type"] == "doan_tuyen" and other in n["ve_tren_ban"]:
                r = rows[("chung: " + ", ".join(n["chung_cua"]) if n.get("chung_cua") else n["thuoc_can"] or "chưa rõ", n["he"], n["tuyen"] or "", " + ".join(sorted(n["ve_tren_ban"])), me)]
                r[0] += n["dai_mm"]
                r[1] += 1
    owner = [{"nuoc_cua": k[0], "he": k[1], "tuyen": k[2], "ve_tren_ban": k[3], "nam_trong_tai_lieu": k[4], "dai_mm": round(x[0], 1), "so_doan": x[1]} for k, x in sorted(rows.items())]
    return {"can": [u, v], "bang_chung": seen, "ong": owner, "do": plan_share.between(a, b, prof)}


def _asks(plan: list, docs: dict, shafts: dict, pairs: list, beside: dict) -> list:
    """Câu hỏi cho chủ dự án: chỗ bản vẽ không trả lời được, mỗi câu kèm căn và số đo."""
    out = [{"can": n["can"], "hoi": x} for n in shafts["nodes"] for x in n["hoi"]]
    shaft = {c["ma"]: c.get("truc") for c in plan}
    piped = {n["he"] for d in docs.values() for n in d["nodes"] if n["type"] == "doan_tuyen"}         # hệ chỉ đi xuyên tầng (nước mưa) thì trục không có ống là đúng
    for c in plan:
        u = c["ma"]
        same = [v for v in docs if v != u and shaft[v] and shaft[v] == shaft[u]]
        if u in docs and same and not any(v in beside.get(u, {}) for v in same) and u < min(same):
            out.append({"can": [u, *same], "hoi": f"tiến độ ghi {u} và {', '.join(same)} chung trục {shaft[u]} nhưng hai bản vẽ không có ống hay trục nào trùng chỗ: có đúng chung trục không"})
        for w in (docs[u]["canh_bao"] if u in docs else ()):
            if w["ma"] in ASK:
                out.append({"can": [u], "hoi": ASK[w["ma"]].format(w["chu"])})
        for n in (docs[u]["nodes"] if u in docs else ()):
            if n["type"] == "truc_riser" and n["he"] in piped and n["dai_ong_ve_mm"] <= 0 and not any(d["nodes"] and any(m["type"] == "truc_riser" and m["he"] == n["he"] and math.dist(m["xy"], n["xy"]) <= 5 and m["dai_ong_ve_mm"] > 0 for m in d["nodes"]) for d in docs.values()):
                out.append({"can": [u], "hoi": f"trục {n['he']} tại ({n['xy'][0]:.0f}, {n['xy'][1]:.0f}) không có ống nào của căn nào đổ vào: trục của căn khác hay của tầng khác"})
    seen, uniq = set(), []
    for q in out:
        if q["hoi"] not in seen:
            seen.add(q["hoi"])
            uniq.append(q)
    return uniq


ASK = {"ong_chua_ro_chu": "{}: hỏi căn nào dựng", "dau_ong_trai": "{}: đầu ống của thiết bị nào", "net_trung_can": "{}: hỏi căn nào dựng", "khong_ve_truc": "{}: nối về đâu", "pheu_cut": "{}: ống ra đi đâu", "nhan_tranh_chap": "{}: cỡ nào đúng",
       "vat_the_khong_hinh": "{}: vật này là gì, rộng bao nhiêu", "mui_ten_nguoc": "{}: chiều chảy nào đúng", "ong_chinh_gay": "{}", "thieu_thong_tac": "{}: có cần thêm thông tắc không"}


def _row(c: dict, doc: dict | None, error: str, prof: dict, out: Path) -> dict:
    row = {"ma": c["ma"], "thu_tu": c.get("thu_tu"), "bat_dau": c.get("bat_dau", ""), "xong": c.get("xong", ""), "truc": c.get("truc", ""), "loi": error}
    if doc:
        t = doc["tom_tat"]
        name = slug(doc["key"]["can"])
        row.update({"tang": doc["key"]["tang"], "ma_tren_ban_ve": doc["nodes"][0]["ma_tren_ban_ve"], "sha256": next(n["sha256"] for n in doc["nodes"] if n["type"] == "tep_nguon"), **{k: t[k] for k in (
            "net_theo_he", "doan_theo_he", "nhan_dn", "pheu", "pheu_co_bay", "thong_tac", "cho_de", "cho_de_trong_mang", "giao_cat", "trung_lan", "giao_cat_od", "sat", "mang_khong_ve_truc", "dau_ong_chua_ro", "mui_ten", "xuyen_tuong", "phong", "bon_cau_cach_tuong", "canh_bao")},
            "truc_doc_duoc": t["truc"], "canh_bao_chu": [w["chu"] for w in doc["canh_bao"]], "tep": {"json": f"{name}.json", **{k: f"{name}.{k}.svg" for k in plan_view.SHEETS}, "khoang_ho": f"{name}.khoang-ho.json"}, "duong_dan": str(out)})
    return row


# ------------------------------------------------------------------ trục dùng chung

def _load(c: dict) -> float:
    """Tổng chiều dài ống của chính căn đổ về một cụm trục."""
    return sum(n["dai_ong_ve_mm"] for n in c.values())


def _clusters(doc: dict) -> list:
    """[{hệ: nút trục}] từng cụm trục của căn."""
    by = defaultdict(dict)
    for n in doc["nodes"]:
        if n["type"] == "truc_riser":
            old = by[n["cum"]].get(n["he"])
            if old is None or n["dai_ong_ve_mm"] > old["dai_ong_ve_mm"]:
                by[n["cum"]][n["he"]] = n
    return [by[k] for k in sorted(by)]


def _spread(c: dict) -> dict:
    he = sorted(c)
    return {f"{a}-{b}": round(math.dist(c[a]["xy"], c[b]["xy"])) for i, a in enumerate(he) for b in he[i + 1:]}


def compare_shafts(plan: list, docs: dict, beside: dict | None = None, tol: float = 20.0) -> dict:
    """Nút trục dùng chung và cạnh căn → trục. Cụm trục của một căn là cụm NHẬN NHIỀU ỐNG CỦA CHÍNH CĂN nhất, không phải cụm giống căn kia nhất.

    Hai bản cùng toạ độ (`beside`): hai cụm phải là một chỗ. Khác toạ độ: phải cùng các hệ, cùng khoảng cách giữa các ống (không đổi khi một căn vẽ lật gương). Cả hai trường hợp còn so cỡ ký
    hiệu và cỡ ống đổ vào. Hai căn đổ về hai cụm khác nhau thì KHÔNG ghi cạnh cho căn nào: tên trục trong tiến độ chỉ cụm nào là việc phải hỏi."""
    beside = beside or {}
    groups, nodes, edges = defaultdict(list), [], []
    for c in plan:
        if c.get("truc"):
            groups[c["truc"]].append(c["ma"])
    for name, units_ in groups.items():
        have = {u: _clusters(docs[u]) for u in units_ if u in docs}
        i = f"truc_dung_chung-{plan_source.digest(name)}"
        diff, ask, apart = [], [], False
        for u in units_:
            if u not in docs:
                diff.append(f"{u}: chưa đọc được căn")
            elif not have[u]:
                diff.append(f"{u}: không thấy cụm trục nào")
        chosen = {u: max(cs, key=_load) for u, cs in have.items() if cs}
        full = list(chosen)
        for b in full[1:]:
            a = full[0]
            x, y = chosen[a], chosen[b]
            both = sorted(set(x) & set(y))
            if b in beside.get(a, {}):
                gap = min((math.dist(x[h]["xy"], y[h]["xy"]) for h in both), default=1e9)
                if gap > tol:
                    apart = True
                    at = lambda c: ", ".join(f"{h} ({n['xy'][0]:.0f}, {n['xy'][1]:.0f})" for h, n in sorted(c.items()) if n["dai_ong_ve_mm"] > 0) or "không có ống nào"
                    diff.append(f"{a} đổ về cụm {at(x)}; {b} đổ về cụm {at(y)}; hai cụm cách nhau {gap:.0f}")
                    ask.append(f"tiến độ ghi {a} và {b} cùng trục {name}, bản vẽ cho thấy hai căn đổ về hai cụm trục khác nhau, cách nhau {gap:.0f} mm: {name} là tên hộc chứa cả hai cụm, hay là tên một cụm")
                    continue
            for he in sorted(set(x) ^ set(y)):
                diff.append(f"hệ {he} chỉ có ở {a if he in x else b}")
            for he in both:
                if abs(x[he]["co_ky_hieu_mm"] - y[he]["co_ky_hieu_mm"]) > 2:
                    diff.append(f"trục {he}: ký hiệu Ø{x[he]['co_ky_hieu_mm']:.0f} ở {a}, Ø{y[he]['co_ky_hieu_mm']:.0f} ở {b}")
                p, q = x[he]["dn_ong_vao"], y[he]["dn_ong_vao"]
                if p and q and p != q:
                    diff.append(f"trục {he}: ống đổ vào DN{'/'.join(map(str, p))} ở {a}, DN{'/'.join(map(str, q))} ở {b}")
            sx, sy = _spread(x), _spread(y)
            for k in sorted(set(sx) & set(sy)):
                if abs(sx[k] - sy[k]) > tol:
                    diff.append(f"khoảng cách {k}: {sx[k]} ở {a}, {sy[k]} ở {b}")
        nodes.append({"id": i, "type": "truc_dung_chung", "ten": name, "can": units_, "he": sorted({h for c in chosen.values() for h in c}), "doi_chieu": "lệch" if diff else "khớp" if len(chosen) >= 2 else "chỉ có một căn", "lech": diff, "hoi": ask})
        for u, c in ({} if apart else chosen).items():
            edges.append({"id": f"can_dung_truc-{plan_source.digest(name, u)}", "type": "can_dung_truc", "from": docs[u]["nodes"][0]["id"], "to": i, "can": u, "truc_riser": {he: n["id"] for he, n in sorted(c.items())}})
    return {"nodes": nodes, "edges": edges}


def cross_hints(plan: list, docs: dict, prof: dict, material: str, table: dict | None) -> dict:
    """Đoạn không có nhãn và chưa có gợi ý trong căn: lấy cỡ của đoạn cùng hệ cùng vai ở căn chung trục, rồi cỡ duy nhất của hệ ở mọi căn khác. Luôn ghi là suy. Trả {căn: số đoạn thêm gợi ý}."""
    shaft = {c["ma"]: c.get("truc") for c in plan}
    read_ = {u: [(n["he"], n["vai"], n["dn_thiet_ke"]) for n in d["nodes"] if n["type"] == "doan_tuyen" and n["dn_thiet_ke"] and n["vai"]] for u, d in docs.items()}
    out = Counter({u: 0 for u in docs})
    for u, d in docs.items():
        for n in d["nodes"]:
            if n["type"] != "doan_tuyen" or n["dn_thiet_ke"] or n["dn_goi_y"] or not n["vai"]:
                continue
            for where, others in ((f"căn dùng chung trục {shaft.get(u)}", [v for v in docs if v != u and shaft.get(v) and shaft.get(v) == shaft.get(u)]), ("cỡ duy nhất của hệ ở các căn khác", [v for v in docs if v != u])):
                same = {dn for v in others for he, vai, dn in read_[v] if he == n["he"] and vai == n["vai"]}
                if len(same) == 1:
                    n["dn_goi_y"] = {"dn": same.pop(), "nguon": where + (f" ({', '.join(others)})" if len(others) <= 2 else ""), "do_chac": "suy"}
                    n["co_dung"], n["co_dung_thieu"] = mep_plan.build_size(table, material, n["vai"], None, n["dn_goi_y"])
                    out[u] += 1
                    break
    return dict(out)


def table_md(s: dict, rows: list, shafts: dict, prof: dict, pairs: list = (), asks: list = ()) -> str:
    """Bảng tầng. Cột hệ theo các hệ của bộ môn dựng mạng trong hồ sơ."""
    codes = [h["ma"] for h in prof["he"] if h["bo_mon"] in set(prof["mang"]["bo_mon"])]
    lines = [f"# {s['du_an']}: bảng đọc mặt bằng cơ điện", "", "Sinh tự động từ `chi-muc.json`; sửa tay sẽ mất ở lượt chạy sau. Số nét là nét vẽ tim ống trong khung thoát nước. Đè nhau đo trên mặt TOP, chưa có cao độ.", "",
             f"| # | Căn | Tiến độ | Trục | {' | '.join(codes)} | Nhãn DN | Phễu (có bẫy) | Thông tắc | Trục đứng đọc được | Đè tim–tim (trong thoát) | Trùng làn (lỗi) | Giao cắt chờ cao độ | Sát nhau | Mạng không về trục | Đầu ống chưa rõ | Xuyên tường | Bồn cầu cách tường | Cảnh báo | Bản vẽ |",
             "|" + "---|" * (len(codes) + 18)]
    for r in rows:
        head = f"| {r['thu_tu'] or ''} | {r['ma']} | {r['bat_dau']} → {r['xong']} | {r['truc']} |"
        if r["loi"]:
            lines.append(head + f" **LỖI: {r['loi']}** |" + " |" * (len(codes) + 13))
            continue
        links = " ".join(f"[{k}]({r['tep'][k]})" for k in plan_view.SHEETS)
        risers = "; ".join(f"cụm {c}: " + " ".join(t["he"] for t in r["truc_doc_duoc"] if t["cum"] == c) for c in sorted({t["cum"] for t in r["truc_doc_duoc"]})) or "không có"
        lines.append(head + " " + " | ".join(str(r["net_theo_he"].get(c, 0)) for c in codes) + f" | {r['nhan_dn']} | {r['pheu']} ({r['pheu_co_bay']}) | {r['thong_tac']} | {risers} | {r['cho_de']} ({r['cho_de_trong_mang']}) | {r['trung_lan']} | {r['giao_cat_od']} | {r['sat']} | {r['mang_khong_ve_truc']} | "
                     f"{r['dau_ong_chua_ro']} | {r['xuyen_tuong']} | {', '.join(f'{v:.0f}' for v in r['bon_cau_cach_tuong']) or 'chưa đo'} | {r['canh_bao']} | {links} |")
    lines += ["", "## Trục đứng dùng chung", "", "| Trục | Căn | Hệ | Đối chiếu | Lệch |", "|---|---|---|---|---|"]
    lines += [f"| {n['ten']} | {', '.join(n['can'])} | {' '.join(n['he'])} | {n['doi_chieu']} | {'; '.join(n['lech']) or 'không'} |" for n in shafts["nodes"]]
    if asks:
        lines += ["", "## Câu hỏi cho chủ dự án", ""] + [f"{n}. **{', '.join(q['can'])}**: {q['hoi']}." for n, q in enumerate(asks, 1)]
    if pairs:
        lines += ["", "## Ống của ai", "", "Hai căn chung trục vẽ kèm ống của nhau. Bảng chỉ liệt kê ống có trên bản vẽ của căn kia; ống nào nằm trong tài liệu của căn nào thì chỉ căn đó dựng. Đoạn `chung` nhận nước của nhiều căn, chỉ dựng ở một căn.", ""]
    for p in pairs:
        u, v = p["can"]
        lines += [f"### {u} và {v}", "", "| Nước của căn | Hệ | Tuyến | Vẽ trên bản | Dựng ở căn | Dài (mm) |", "|---|---|---|---|---|---|"]
        lines += [f"| {r['nuoc_cua']} | {r['he']} | {r['tuyen']} | {r['ve_tren_ban']} | {r['nam_trong_tai_lieu']} | {r['dai_mm']:.0f} |" for r in p["ong"]]
        d = p["do"]
        lines += ["", f"Giữa hai căn: trùng làn {len(d['trung_lan'])}, giao cắt chờ cao độ {len(d['giao_cat'])}, sát nhau {len(d['sat'])}."]
        lines += [f"- Trùng làn: {x['a']} và {x['b']}, tim–tim {x['tim_tim']:.0f}, dài {x['dai_mm']:.0f}" for x in d["trung_lan"]] + [""]
    lines += ["", "## Phòng và cảnh báo từng căn", ""]
    for r in rows:
        lines.append(f"### {r['ma']}")
        lines.append("")
        if r["loi"]:
            lines += [f"- Lỗi: {r['loi']}", ""]
            continue
        lines.append("- Phòng: " + (", ".join(f"{p['ten']} {p['m2']:.1f} m²" for p in r["phong"]) or "không khép được phòng nào"))
        lines += [f"- {w}" for w in r["canh_bao_chu"]] + [""]
    return "\n".join(lines) + "\n"


# ------------------------------------------------------------------ sơ đồ nguyên lý

def link_schematic(project: str, unit: str, pdf: str = "", job: str = "", shaft: str = "", store: str = "") -> dict:
    """Ghép trục đứng trên mặt bằng với trục trên sơ đồ nguyên lý (`riser_stack`), theo hệ, tầng của căn và tên trục.

    Đầu vào là một tệp PDF sơ đồ, hoặc hồ sơ đã chạy bước truc-dung. Nhiều trục trên sơ đồ cùng hợp thì KHÔNG chọn hộ: ghi hết ở trạng thái `nhieu_ung_vien`."""
    from . import riser_stack
    if bool(pdf) == bool(job):
        raise ValueError("cần đúng một nguồn: tệp PDF sơ đồ (pdf) hoặc tên hồ sơ đã chạy truc-dung (job)")
    doc = load(project, unit, store)
    if pdf:
        if not Path(pdf).is_file():
            raise FileNotFoundError(f"không thấy tệp sơ đồ: {pdf}")
        got = riser_stack.read_pdf(pdf)
        stacks, notes, where = got["stacks"], got["notes"], Path(pdf).name
    else:
        f = OUT_DIR / job / riser_stack.FILE
        if not f.is_file():
            raise FileNotFoundError(f"hồ sơ '{job}' chưa có {riser_stack.FILE}: chạy bước truc-dung trước")
        data = _json(f)
        stacks, notes, where = data["stacks"], [data.get("reason") or ""], job
    level = f"L{doc['key']['tang']}" if doc["key"]["tang"] is not None else ""
    rank = riser_stack.level_rank(level) if level else None
    keep_types = {"truc_so_do"}
    drop = {n["id"] for n in doc["nodes"] if n["type"] in keep_types}
    doc["nodes"] = [n for n in doc["nodes"] if n["id"] not in drop]
    doc["edges"] = [e for e in doc["edges"] if e["to"] not in drop]
    g = plan_graph.Graph(f"{project}/{doc['key']['can']}")
    rows = []
    for r in [n for n in doc["nodes"] if n["type"] == "truc_riser"]:
        same = [s for s in stacks if s["system"] == r["he"]]
        if shaft:
            same = [s for s in same if s.get("name_on_drawing") and s["name"].upper() == shaft.upper()]
        if rank is not None:
            same = [s for s in same if (sp := _span_at(s, rank, riser_stack))]
        state = "khop" if len(same) == 1 else "nhieu_ung_vien" if same else "khong_thay"
        rows.append({"truc_riser": r["id"], "he": r["he"], "trang_thai": state, "so_ung_vien": len(same)})
        for s in same[:20]:
            sp = _span_at(s, rank, riser_stack) if rank is not None else None
            i = g.node("truc_so_do", where, s.get("key", ""), s.get("page", 0), s["name"], s["system"], s["axis"]["x"], ten=s["name"], ten_tren_ban_ve=s.get("name_on_drawing", False), he=s["system"], nguon=where, to=s.get("key"), trang=s.get("page"), tu_tang=s.get("from_level"), toi_tang=s.get("to_level"))
            g.edge("riser_ghep_so_do", r["id"], i, trang_thai=state, khoang_tang=[sp["from_level"], sp["to_level"]] if sp else None, co=sp["size"] if sp else None, do_chac="do" if state == "khop" and s.get("name_on_drawing") else "suy")
    if not any(r["so_ung_vien"] for r in rows):                         # không trục nào khớp: nhiều khả năng là sơ đồ của dự án hay trục khác, không trộn vào căn
        return {"nguon": where, "tang": level, "truc_tren_so_do": len(stacks), "ket_qua": rows, "ghi_chu": [n for n in notes if n][:20], "da_luu": False, "ly_do": "không trục nào trên sơ đồ khớp hệ và tầng của căn: kiểm lại có đúng sơ đồ của dự án này không"}
    seen = set()
    doc["nodes"] += [n for n in g.nodes if not (n["id"] in seen or seen.add(n["id"]))]
    doc["edges"] += g.edges
    doc["so_do"] = {"nguon": where, "tang": level, "truc_tren_so_do": len(stacks), "ket_qua": rows, "ghi_chu": [n for n in notes if n][:20], "da_luu": True}
    doc.pop("nguon_da_doi", None)
    doc["dem"] = {"nut": dict(sorted(Counter(n["type"] for n in doc["nodes"]).items())), "canh": dict(sorted(Counter(e["type"] for e in doc["edges"]).items()))}
    _dump(folder(project, store) / f"{slug(doc['key']['can'])}.json", doc)
    return doc["so_do"]


def _span_at(s: dict, rank: float, rs) -> dict | None:
    """Khoảng tầng của trục trên sơ đồ có chứa tầng đang xét (đi qua hoặc bắt đầu từ sàn tầng đó)."""
    for sp in s["spans"]:
        if sp["zone"] == "between" and rs.level_rank(sp["from_level"]) <= rank < rs.level_rank(sp["to_level"]):
            return sp
    return None


# ------------------------------------------------------------------ học ký hiệu

def learn(source: str, profile: str, kind: str, handle: str = "", x: float | None = None, y: float | None = None, code: str = "", words: list | None = None, page: int = 1, mm_pt: float | None = None) -> dict:
    """Dấu hiệu hình của một ký hiệu mẫu, dạng dòng dán vào `ky_hieu` của hồ sơ; kèm số chỗ khác trên cùng bản vẽ khớp dấu hiệu đó. Toạ độ x, y là toạ độ trên bản vẽ, chưa dời."""
    from . import plan_symbols
    prof = mep_plan.profile(profile)
    src = plan_source.read(Path(source), prof, page, mm_pt, linetypes=False)
    fr, _, _ = plan_source.frames(src["entities"], prof)
    ents, _ = plan_source.place(src["entities"], [{**f, "doi": (0.0, 0.0)} for f in fr])
    sig = plan_symbols.learn(ents, handle, (x, y) if x is not None and y is not None else None, kind, code, words)
    found, _ = plan_symbols.find(ents, {**prof, "ky_hieu": [sig]}, mep_plan.system_finder(prof))
    return {"dau_hieu": sig, "so_cho_khop": len(found), "vi_tri": [plan_graph.r1(s["xy"]) for s in found[:50]]}
