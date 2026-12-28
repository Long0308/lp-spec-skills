# -*- coding: utf-8 -*-
"""CÂU HỎI TRƯỚC KHI DỰNG SHOP ĐIỆN (DI-38): thông số theo dự án mà bản thiết kế không ghi thì HỎI người dùng, có sẵn lựa chọn để bấm.

Lõi không tự đặt số: câu chưa trả lời thì bản shop giữ mặc định của `profiles/tokens.json` (không ghi cao độ lắp, mọi đoạn ống D20, tuyến gộp một tờ, khung tên trống).
Lựa chọn chỉ là GỢI Ý có ghi nguồn; người dùng chọn hoặc nhập số khác. Ba cửa dùng chung hai hàm dưới đây: công cụ MCP `qltk_shop_questions` / `qltk_shop_answers`,
REST `GET|PUT /v1/jobs/{job}/shop/cau-hoi`, và mục "Câu hỏi trước khi dựng shop" của trang `dien/index.html`.

  questions(job_dir) -> list[dict]     những câu CÒN THIẾU của hồ sơ (câu đã có giá trị ở du-an.json hoặc cad-shop.json thì không trả về)
  answer(job_dir, answers) -> dict     nhận {mã câu: giá trị}, kiểm hợp lệ rồi ghi; sai một mục thì từ chối cả lượt, không ghi gì

Mỗi câu: id (ổn định), question, kind (number | choice | text), options [{label, value, source}], allow_other, affects {devices, sheets}.

Chỗ ghi, đúng hình dạng mà `electrical_shop` đọc:
  height:<loại>    <job>/du-an.json  electrical.shop.heights[<loại>] = mm              (electrical_shop.build: shop["heights"].get(kind))
  conduit_sizes    <job>/du-an.json  electrical.shop.conduit_sizes.rules = [{min_circuits, size}]   (electrical_shop.conduit_size)
  route_sheets     <job>/du-an.json  electrical.shop.route_sheets = "split" | "merged"
  storey_mm        <job>/du-an.json  electrical.shop.wall_sections.storey_mm = mm      (electrical_wall.prepare: chiều cao tầng của tờ mặt cắt tường, DI-24)
  title:<ô>        <job>/cad-shop.json  default.title_block[<ô>]                        (cad_shopdrawing_sheet.save_settings, title_fields)
"""
from __future__ import annotations

import json
import math
import os
from pathlib import Path

from . import cad_shopdrawing_sheet as sheet_cad
from .config import PROFILE_DIR, PROJECT_ENV, _merge, use_job

PROJECT = "du-an.json"
MAX_MM = 20000                                       # cùng giới hạn cao độ với electrical_job.check_answers

SAMPLE = "bộ shop mẫu của nhà thầu (ghi chú _heights của tokens.json)"
USUAL = "gợi ý thông lệ, chưa đo trên bộ shop mẫu"

# Loại thiết bị mà lõi coi là gắn tường dù bảng ký hiệu không ghi kiểu lắp; loại khác (loa, camera…) chỉ hỏi khi bảng ký hiệu ghi kiểu lắp có chữ "tường".
WALL_KINDS = ("ổ cắm", "công tắc", "ổ mạng điện thoại", "tủ", "nút báo cháy", "đầu đọc thẻ")
OFF_WALL_MOUNTS = ("âm sàn", "âm trần", "gắn trần")  # kiểu lắp chắc chắn không ở tường: không hỏi cao độ tường
# Cao độ gợi ý theo loại (mm so với sàn hoàn thiện). Số có nguồn đo: công tắc 1250, ổ cắm 300 (tokens.json, ghi chú `_heights`). Các số còn lại là gợi ý thông lệ.
HEIGHT_HINTS = {
    "ổ cắm": ((300, SAMPLE), (400, USUAL), (1200, USUAL)),
    "công tắc": ((1250, SAMPLE), (1300, USUAL), (1400, USUAL)),
    "nút báo cháy": ((1400, USUAL),),
    "loa": ((2600, USUAL),),
    "camera": ((2600, USUAL),),
}

# Cỡ ống theo số mạch đi chung: mã lựa chọn -> (nhãn, luật `rules`, nguồn). Luật nào cũng mở bằng min_circuits 0 để "đã trả lời" khác với `rules` rỗng của tokens.json.
CONDUIT_PLANS = {
    "d20": ("Mọi đoạn D20", [{"min_circuits": 0, "size": "D20"}], "bộ cấp nguồn hầm mẫu: 558 m ống đều kiểu nét D20 (ghi chú _conduit_sizes của tokens.json)"),
    "d20-d25": ("Tới 3 mạch D20, từ 4 mạch D25", [{"min_circuits": 0, "size": "D20"}, {"min_circuits": 4, "size": "D25"}], USUAL),
    "d20-d25-d32": ("Tới 2 mạch D20, 3 đến 4 mạch D25, từ 5 mạch D32", [{"min_circuits": 0, "size": "D20"}, {"min_circuits": 3, "size": "D25"}, {"min_circuits": 5, "size": "D32"}], USUAL),
}
# Chiều cao tầng cho tờ mặt cắt tường (DI-24): gợi ý đọc trên bộ shop căn hộ mẫu (tờ thiết bị trên trần ghi cao độ trần H=FFL+2800); tờ mặt cắt của mẫu không ghi số này.
STOREY_HINTS = ((2800, "bộ shop căn hộ mẫu: cao độ trần H=FFL+2800 ghi trên tờ thiết bị trên trần (ghi chú _wall_sections của tokens.json)"),)
ROUTE_PLANS = {
    "split": ("Tách: mỗi hệ một tờ ống và một tờ kéo dây", "bộ cấp nguồn hầm mẫu của nhà thầu tách hai loại tờ (ghi chú _route_sheets của tokens.json, DI-28)"),
    "merged": ("Gộp: mỗi hệ một tờ ống + kéo dây", "mặc định của lõi, giữ số tờ như hồ sơ mẫu"),
}
# Ô khung tên cần người điền: (khoá của title_block, lời hỏi). Khoá khớp `known` của cad_shopdrawing_sheet.title_fields.
TITLE_CELLS = (
    ("client", "Tên chủ đầu tư ghi trên khung tên là gì?"),
    ("contractor", "Tên nhà thầu thi công ghi trên khung tên là gì?"),
    ("prepared", "Ai là người vẽ (ô VẼ của khung tên)?"),
    ("reviewed", "Ai kiểm tra bản vẽ (ô KIỂM TRA)?"),
    ("approved", "Ai duyệt bản vẽ (ô PHÊ DUYỆT)?"),
)


# ------------------------------------------------------------------ đọc hồ sơ
def _read(path: Path) -> dict:
    """Một tệp JSON dạng đối tượng của hồ sơ; chưa có thì trả {}."""
    if not path.is_file():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"{path.name} phải là một đối tượng JSON")
    return data


def _num(v):
    """Số nguyên khi tròn, không thì số thực: 300.0 -> 300."""
    return int(v) if float(v).is_integer() else float(v)


def _state(job: Path) -> dict:
    """Những gì hồ sơ đã có: du-an.json (phần của dự án), quy định đã gộp tokens.json + du-an.json (không đụng biến môi trường), thiết lập CAD của hồ sơ."""
    own = _read(job / PROJECT)
    base = json.loads((PROFILE_DIR / "tokens.json").read_text(encoding="utf-8"))
    cfg = _merge(base, own)
    shop = (cfg.get("electrical") or {}).get("shop") or {}
    title = {**((cfg.get("cad") or {}).get("title_block") or {}), **((sheet_cad.settings(job).get("default") or {}).get("title_block") or {})}    # thiết lập hồ sơ đè quy định, như title_fields
    return {"shop": shop, "own_shop": ((own.get("electrical") or {}).get("shop") or {}), "title": title}


def _survey(job: Path) -> dict:
    """Đếm từ dien.json: thiết bị đang bốc theo loại (chỉ loại gắn tường, kèm cao độ thiết kế ghi trong bảng ký hiệu), số thiết bị và số tờ chung, số tờ có tuyến.
    Chưa có dien.json thì mọi số là 0 và không có câu cao độ."""
    d = _read(job / "dien.json")
    cat = {c["id"]: c for c in d.get("catalog") or []}
    answers = d.get("answers") or {}
    off = set(answers.get("off") or [])
    out = {"kinds": {}, "devices": 0, "sheets": set(), "routed_devices": 0, "routed_sheets": set(), "typed": answers.get("heights_mm") or {}}
    for s in d.get("sheets") or []:
        out["sheets"].add(s["key"])
        routed = (s.get("shop_m") or 0) + (s.get("proposed_m") or 0) + (s.get("home_m") or 0) > 0
        for g, n in (s.get("devices") or {}).items():
            c = cat.get(g)
            if not c or c.get("skip") or g in off or not c.get("kind"):
                continue
            out["devices"] += n
            if routed:
                out["routed_devices"] += n
            mount = c.get("mount") or ""
            if mount in OFF_WALL_MOUNTS:
                continue
            k = out["kinds"].setdefault(c["kind"], {"devices": 0, "sheets": set(), "wall": 0, "design": {}})
            k["devices"] += n
            k["sheets"].add(s["key"])
            k["wall"] += n if "tường" in mount else 0
            h = c.get("height_mm")
            if h:                                                    # 0 và None: bản vẽ không ghi cao độ (0 là âm sàn)
                v = k["design"].setdefault(_num(h), {"n": 0, "name": c.get("name") or "", "no": c.get("no") or "", "by": c.get("by") or ""})
                v["n"] += n
        if routed:
            out["routed_sheets"].add(s["key"])
    return out


# ------------------------------------------------------------------ câu hỏi
def _height_options(kind: str, k: dict, typed: dict) -> list:
    """Lựa chọn cao độ: giá trị đọc được từ thiết kế trước (nhiều nhất trước), rồi giá trị người đã nhập ở trang bốc điện, rồi gợi ý của bộ mẫu và thông lệ. Tối đa bốn, không trùng số."""
    out, seen = [], set()

    def add(value, source):
        if value not in seen and len(out) < 4:
            seen.add(value)
            out.append({"label": f"{value:g} mm", "value": value, "source": source})
    for value, v in sorted(k["design"].items(), key=lambda x: -x[1]["n"]):
        where = "bảng ký hiệu của thiết kế" if v["by"] == "bảng ký hiệu" else "đã nhập ở trang bốc điện"
        add(value, f"{where}: {v['name']}" + (f" (dòng {v['no']})" if v["no"] else ""))
    for key, value in typed.items():
        if (key == kind or key.startswith(kind + " · ")) and isinstance(value, (int, float)) and not isinstance(value, bool) and value > 0:
            add(_num(value), f"đã nhập ở trang bốc điện, mục cao độ lắp '{key}'")
    for value, source in HEIGHT_HINTS.get(kind, ()):
        add(value, source)
    return out


def _all(job: Path) -> list:
    """Mọi câu của hồ sơ kèm cờ đã trả lời: [(câu, đã_trả_lời)]. Thứ tự: cao độ theo số thiết bị giảm dần, cỡ ống, chia tờ, khung tên."""
    st, sv = _state(job), _survey(job)
    rows = []
    for kind, k in sorted(sv["kinds"].items(), key=lambda x: (-x[1]["devices"], x[0])):
        if kind not in WALL_KINDS and not k["wall"]:
            continue
        rows.append(({"id": f"height:{kind}", "question": f"{kind[:1].upper() + kind[1:]} gắn tường lắp ở cao độ bao nhiêu, tính bằng mm từ sàn hoàn thiện?", "kind": "number",
                      "options": _height_options(kind, k, sv["typed"]), "allow_other": True, "affects": {"devices": k["devices"], "sheets": len(k["sheets"])}},
                     isinstance((st["shop"].get("heights") or {}).get(kind), (int, float))))
    sections = st["shop"].get("wall_sections") or {}
    on_wall = {kind: k for kind, k in sv["kinds"].items() if kind in WALL_KINDS or k["wall"]}
    if sections.get("on", True) and on_wall:                           # DI-24: tờ mặt cắt tường cần chiều cao tầng; chỉ hỏi khi hồ sơ có thiết bị gắn tường
        storey = sections.get("storey_mm")
        rows.append(({"id": "storey_mm", "question": "Chiều cao tầng (từ sàn hoàn thiện tới trần, mm) để vẽ tờ mặt cắt tường là bao nhiêu?", "kind": "number",
                      "options": [{"label": f"{v:g} mm", "value": v, "source": src} for v, src in STOREY_HINTS], "allow_other": True,
                      "affects": {"devices": sum(k["devices"] for k in on_wall.values()), "sheets": len({s for k in on_wall.values() for s in k["sheets"]})}},
                     isinstance(storey, (int, float)) and not isinstance(storey, bool) and storey > 0))
    sizes = st["shop"].get("conduit_sizes") or {}
    if sizes.get("on", True):
        rows.append(({"id": "conduit_sizes", "question": "Cỡ ống luồn dây chọn theo số mạch đi chung trong một đoạn ống như thế nào?", "kind": "choice",
                      "options": [{"label": label, "value": value, "source": source} for value, (label, _rules, source) in CONDUIT_PLANS.items()], "allow_other": False,
                      "affects": {"devices": sv["routed_devices"], "sheets": len(sv["routed_sheets"])}}, bool(sizes.get("rules"))))
    rows.append(({"id": "route_sheets", "question": "Tuyến ống và dây kéo trình bày trên bản shop theo cách nào?", "kind": "choice",
                  "options": [{"label": label, "value": value, "source": source} for value, (label, source) in ROUTE_PLANS.items()], "allow_other": False,
                  "affects": {"devices": sv["routed_devices"], "sheets": len(sv["routed_sheets"])}}, "route_sheets" in st["own_shop"]))
    for cell, text in TITLE_CELLS:
        rows.append(({"id": f"title:{cell}", "question": text, "kind": "text", "options": [], "allow_other": True, "affects": {"devices": sv["devices"], "sheets": len(sv["sheets"])}},
                     bool(str(st["title"].get(cell) or "").strip())))
    return rows


def questions(job_dir) -> list:
    """Những câu còn thiếu của hồ sơ, mỗi câu có lựa chọn để người dùng bấm. Câu đã trả lời (giá trị đã có trong du-an.json hoặc cad-shop.json) không trả về."""
    return [q for q, done in _all(Path(job_dir)) if not done]


# ------------------------------------------------------------------ trả lời
def _clean(q: dict, raw):
    """Giá trị hợp lệ của một câu, đã chuẩn hoá; sai thì ném ValueError nói rõ vì sao."""
    if q["kind"] == "number":
        v = raw
        if isinstance(v, str):
            try:
                v = float(v.strip().replace(",", "."))
            except ValueError:
                raise ValueError(f"'{raw}' không phải số") from None
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or not 0 < v <= MAX_MM:
            raise ValueError(f"{raw!r} không hợp lệ (số dương, tối đa {MAX_MM} mm)")
        return _num(v)
    if q["kind"] == "choice":
        if raw not in [o["value"] for o in q["options"]]:                # danh sách, không phải tập hợp: giá trị lạ kiểu list, dict vẫn so được
            raise ValueError(f"{raw!r} không thuộc các lựa chọn {[o['value'] for o in q['options']]}")
        return raw
    if not isinstance(raw, str) or not raw.strip() or len(raw.strip()) > 200:
        raise ValueError("phải là một đoạn chữ không rỗng, dài tối đa 200 ký tự")
    return " ".join(raw.split())


def _write_project(path: Path, data: dict) -> None:
    """Ghi du-an.json như mọi chỗ khác của lõi (indent 1, không escape tiếng Việt, xuống dòng cuối); ghi tệp tạm rồi đổi tên để không để lại nửa tệp."""
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(data, ensure_ascii=False, indent=1) + "\n")
    os.replace(tmp, path)


def answer(job_dir, answers: dict) -> dict:
    """Ghi câu trả lời {mã câu: giá trị}. Mã lạ hoặc giá trị sai thì từ chối CẢ LƯỢT và không ghi gì. Trả {"saved": [{id, value, file}], "remaining": số câu còn lại}.
    Trả lời lại câu đã có thì ghi đè giá trị cũ; mọi thiết lập khác của hồ sơ giữ nguyên."""
    job = Path(job_dir)
    if not isinstance(answers, dict):
        raise ValueError("câu trả lời phải là một bảng {mã câu: giá trị}")
    known = {q["id"]: q for q, _done in _all(job)}
    clean, bad = {}, []
    for qid, raw in answers.items():
        if qid not in known:
            bad.append(f"mã câu lạ '{qid}' (hồ sơ này hỏi: {', '.join(known)})")
            continue
        try:
            clean[qid] = _clean(known[qid], raw)
        except ValueError as exc:
            bad.append(f"{qid}: {exc}")
    if bad:
        raise ValueError("; ".join(bad))
    if not clean:
        return {"saved": [], "remaining": len(questions(job))}
    in_project = [q for q in clean if not q.startswith("title:")]
    own, shop = _read(job / PROJECT), {}
    if in_project:
        if not (job / PROJECT).is_file():
            raise ValueError(f"hồ sơ chưa có {PROJECT}: chạy bước kiem-ke trước để chọn hồ sơ dự án, rồi trả lời lại")
        electrical = own.setdefault("electrical", {})
        shop = electrical.setdefault("shop", {}) if isinstance(electrical, dict) else None
        if not isinstance(shop, dict):
            raise ValueError(f"{PROJECT}: khoá 'electrical' và 'electrical.shop' phải là đối tượng JSON")
    saved = []
    for qid, value in clean.items():
        if qid.startswith("height:"):
            shop.setdefault("heights", {})[qid.removeprefix("height:")] = value
        elif qid == "conduit_sizes":
            shop.setdefault("conduit_sizes", {})["rules"] = [dict(r) for r in CONDUIT_PLANS[value][1]]
        elif qid == "route_sheets":
            shop["route_sheets"] = value
        elif qid == "storey_mm":
            shop.setdefault("wall_sections", {})["storey_mm"] = value
        saved.append({"id": qid, "value": value, "file": PROJECT if qid in in_project else sheet_cad.SETTINGS})
    titles = {qid.removeprefix("title:"): value for qid, value in clean.items() if qid.startswith("title:")}
    if titles:                                                       # thiết lập CAD ghi trước: kiểm tra của nó có thể từ chối, khi đó chưa có gì thay đổi
        was = os.environ.get(PROJECT_ENV, "")
        use_job(job)                                                 # save_settings kiểm theo quy định đã gộp của chính hồ sơ này
        try:
            data = sheet_cad.settings(job)
            data["default"].setdefault("title_block", {}).update(titles)
            sheet_cad.save_settings(job, data)
        finally:
            os.environ[PROJECT_ENV] = was                            # không để hồ sơ này rò sang việc khác của tiến trình
    if in_project:
        _write_project(job / PROJECT, own)
    return {"saved": saved, "remaining": len(questions(job))}
