# -*- coding: utf-8 -*-
"""Tầng BÁO CÁO — dựng trang HTML so sánh hai bộ phát hành bản vẽ.

Đầu vào (đọc trong thư mục job, KHÔNG ghi lại):
  job.json · inventory_old.json · inventory_new.json · pairs.json · analysis.json

Đầu ra (ghi trong thư mục job):
  bao-cao.html           MỘT file tự chứa: CSS + JS + GSAP + dữ liệu tóm tắt
  data/pair_<id>.js      chi tiết từng cặp, nạp theo yêu cầu kiểu JSONP  window.__lpPair(id, {...})
                         (chèn thẻ <script src> nên chạy được khi mở bằng file://)

Luật của trang:
  - Nền trắng, một bộ màu Blue Web khai ở :root. Không có chế độ tối.
  - THÊM = xanh lá · BỎ = đỏ · SỬA = xanh dương · tuyến / thiết bị đổi = tím (trùng với PDF tô sai khác).
  - Mọi con số hiển thị đều tính từ JSON ở trên; trong mã không có số liệu viết cứng.
  - Hoạt ảnh GSAP chỉ là lớp phủ: trạng thái đầu đặt bằng gsap.from, tắt khi người dùng
    chọn giảm chuyển động, lỗi hoạt ảnh thì gỡ sạch để nội dung vẫn đọc được.
"""
from __future__ import annotations

import html
import json
import re
from collections import Counter
from datetime import datetime
from pathlib import Path, PureWindowsPath

from .config import DIFF_PDF_EXE, PDFCOMP_EXE, PDFCOMPARE_JAR, VENDOR_DIR, tokens
from .titleblock import KIND_LABEL

PAGE_SIZE = 50                                   # số dòng mỗi trang của datagrid (tham số giao diện)

# ------------------------------------------------------------------ nhãn hiển thị

STATUS_ORDER = ("khong_doi", "khong_doi_noi_dung", "co_thay_doi", "doi_so", "moi", "ngoai_pham_vi", "bo", "khong_doc_duoc")
STATUS_LABEL = {
    "khong_doi": "Không đổi", "khong_doi_noi_dung": "Không đổi nội dung", "co_thay_doi": "Có thay đổi",
    "doi_so": "Đổi số hiệu", "moi": "Tờ mới", "ngoai_pham_vi": "Ngoài phạm vi", "bo": "Bị bỏ",
    "khong_doc_duoc": "Không đọc được",
}
STATUS_HELP = {
    "khong_doi": "Hai tệp trùng SHA-256 — giống nhau từng byte.",
    "khong_doi_noi_dung": "Cùng số hiệu, tệp khác byte nhưng sau khi so thì chữ vùng vẽ không đổi và phần "
                          "mực đổi dưới ngưỡng (thường chỉ đổi khung tên, ngày, lần phát hành).",
    "co_thay_doi": "Cùng số hiệu, nội dung khác — xem chữ SỬA / THÊM / BỎ, tuyến / thiết bị và mây thiết kế.",
    "doi_so": "Số hiệu đã đổi nhưng tên bản vẽ trùng trong cùng bộ môn — ghép bằng tên.",
    "moi": "Chỉ có ở bộ mới.",
    "ngoai_pham_vi": "Chỉ có ở bộ cũ và khu của nó không thuộc bộ mới — không coi là bị bỏ.",
    "bo": "Chỉ có ở bộ cũ trong khi khu của nó vẫn thuộc phạm vi bộ mới — cần hỏi lại đơn vị thiết kế.",
    "khong_doc_duoc": "Tệp cùng số ở bộ kia hỏng hoặc có mật khẩu nên không so được — xin lại tệp rồi chạy lại.",
}
# màu theo trạng thái — chỉ lấy trong bảng Blue Web; "bị bỏ" thêm sọc chéo để không phụ thuộc riêng vào màu
STATUS_COLOR = {
    "khong_doi": "#0A2540", "khong_doi_noi_dung": "#96E072", "co_thay_doi": "#0B4FD9",
    "doi_so": "#5B9BF5", "moi": "#3E8914", "ngoai_pham_vi": "#5C6795", "bo": "#D00000",
    "khong_doc_duoc": "#9D9BF5",
}
GROUP_ORDER = ("HVAC", "Cấp thoát nước", "Chữa cháy", "Điện", "ELV")
TOKEN_CLASS = (("pipe", "Ống"), ("duct", "Ống gió"), ("equip", "Mã thiết bị"),
               ("breaker", "Aptomat"), ("cable", "Cáp"))
RELEASE_LABEL = {"old": "Bộ cũ", "new": "Bộ mới"}
VERDICT_LABEL = {
    "co_thay_doi": "Có thay đổi", "khong_doi_noi_dung": "Không đổi nội dung",
    "khong_so_hinh_duoc": "Không so hình được (tờ in hỏng)",
}
PLOT_ERROR_LABEL = {
    "xref_thieu_khung_in": "Thiếu xref khi in — bản vẽ co nhỏ, chữ xref phủ trang",
    "ban_ve_co_nho": "Bản vẽ bị co nhỏ trong khổ giấy",
}
TB_MISSING_LABEL = {"khung_ten": "cả khung tên", "title": "tên bản vẽ", "drawing_no": "số hiệu"}
ROOM_STATUS = {"giu": "Giữ", "moi": "Mới", "bo": "Bỏ"}
DICT_STATUS = {"giu": "Giữ", "moi": "Mới", "bo": "Bỏ", "sua": "Sửa diễn giải"}
GENERIC_DIRS = {"pdf", "pdfs", "dwg", "cad", "ban ve", "bản vẽ", "drawings", "drawing"}
_DATE = re.compile(r"(\d{1,2})[-/.](\d{1,2})[-/.](\d{2,4})")

SECTIONS = (
    ("tong-quan", "Tổng quan"), ("canh-bao", "Cảnh báo chính"), ("pham-vi", "Phạm vi hai bộ"),
    ("so-ban-ve", "Sổ bản vẽ"), ("loai-phong", "Loại phòng / căn"), ("he-thong", "Hệ thống theo bộ môn"),
    ("so-do", "Sơ đồ nguyên lý & chuyển trục"), ("day-du", "Độ đầy đủ hồ sơ"),
    ("tu-dien", "Từ điển dự án"), ("phuong-phap", "Phương pháp & giới hạn"),
)


# ------------------------------------------------------------------ tiện ích

def _e(s) -> str:
    return html.escape("" if s is None else str(s), quote=True)


def _n(v, digits: int = 0) -> str:
    """Số kiểu Việt: chấm ngăn nghìn, phẩy thập phân. None -> gạch."""
    if v is None:
        return "—"
    s = f"{v:,.{digits}f}"
    return s.replace(",", "\u00a0").replace(".", ",").replace("\u00a0", ".")


def _load(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise FileNotFoundError(f"Thiếu file đầu vào của báo cáo: {path}") from exc
    except json.JSONDecodeError as exc:
        raise ValueError(f"File JSON đang ghi dở hoặc hỏng, chạy lại sau: {path} ({exc})") from exc


def _rows(inv) -> list[dict]:
    if isinstance(inv, dict):
        inv = inv.get("rows") or inv.get("files") or []
    return [r for r in inv if isinstance(r, dict)]


def _json_for_html(obj) -> str:
    """JSON nhúng trong <script>: khoá ký tự '<' để chữ trên bản vẽ không đóng thẻ được."""
    s = json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
    return s.replace("<", "\\u003c").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")


def _json_for_js(obj) -> str:
    s = json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
    return s.replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")


def _root_uri(root: str) -> str:
    """file:///… của thư mục gốc, đã mã hoá ký tự (dấu tiếng Việt, khoảng trắng)."""
    if not root:
        return ""
    try:
        p = PureWindowsPath(root) if re.match(r"^[A-Za-z]:[\\/]", root) or root.startswith("\\\\") else Path(root)
        return p.as_uri()
    except ValueError:
        return ""


def _set_name(job: dict, side: str) -> str:
    """Tên bộ hồ sơ: ưu tiên khoá <side>_name trong job.json, không có thì lấy tên thư mục có nghĩa."""
    if job.get(f"{side}_name"):
        return str(job[f"{side}_name"])
    parts = [x for x in re.split(r"[\\/]+", str(job.get(side, ""))) if x]
    while len(parts) > 1 and parts[-1].strip().lower() in GENERIC_DIRS:
        parts.pop()
    return parts[-1] if parts else RELEASE_LABEL[side]


def _latest_date(revisions: list) -> str:
    """Ngày nộp mới nhất trong bảng lần nộp, dạng ISO để sắp xếp. Không đọc được -> rỗng."""
    best = ""
    for r in revisions or []:
        m = _DATE.search(str((r or {}).get("date", "")))
        if not m:
            continue
        d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if y < 100:
            y += 2000
        try:
            iso = datetime(y, mo, d).strftime("%Y-%m-%d")
        except ValueError:
            continue
        best = max(best, iso)
    return best


def _nice_axis(vmax: int) -> tuple[int, int]:
    """Bước chia trục kiểu 1-2-5 và đỉnh trục, suy từ giá trị lớn nhất."""
    if vmax <= 0:
        return 1, 1
    raw = vmax / 4.0
    mag = 1
    while mag * 10 <= raw:
        mag *= 10
    step = next(k * mag for k in (1, 2, 5, 10) if k * mag >= raw)
    return step, -(-vmax // step) * step


def _body(p: dict) -> dict | None:
    d = p.get("diff") or {}
    if d.get("error") or not d.get("text"):
        return None
    return d["text"].get("body") or {}


def _jump(label: str, **action) -> str:
    return (f'<button type="button" class="btn jump" data-jump="{_e(json.dumps(action, ensure_ascii=False))}">'
            f'{_e(label)}</button>')


def _load_optional(path: Path):
    """JSON phụ (bước sau của pipeline mới sinh ra): không có hoặc đang ghi dở thì trả None."""
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _safe_name(key: str) -> str:
    from .pipeline import safe_name                 # nạp muộn: pipeline nạp report ở chiều ngược lại
    return safe_name(key)


# ------------------------------------------------------------------ loại căn (room_schedule.json)
# Dùng chung cho báo cáo HTML, scripts/xuat_excel.py và scripts/to_loai_can.py — một chỗ tính, ba chỗ hiển thị.

# thứ tự gom HỌ mã khi hiển thị; họ khác (nếu dữ liệu có) xếp sau theo bảng chữ cái
FAMILY_GROUPS = (("K", ("K",)), ("D", ("D",)), ("DK", ("DK",)), ("SK", ("SK",)), ("DS", ("DS",)),
                 ("DD / DDA", ("DD", "DDA")))
COUNT_RULE = "mỗi tầng lấy số nhãn mà đa số tờ mặt bằng của tầng đó thống nhất; không cộng theo tờ"
NO_NAME = "chưa có tên trong tờ điển hình"
CHIP_LIMIT = 24                                     # số hiệu hiện sẵn dưới mỗi cảnh báo (tham số giao diện)


def floor_sort_key(f) -> tuple:
    m = re.match(r"(\d+)(.*)", str(f))
    return (int(m.group(1)), m.group(2)) if m else (10 ** 6, str(f))


def floor_ranges(floors) -> str:
    """['25','26','27','30','22M'] -> '22M, 25–27, 30' (gom các tầng số liền nhau)."""
    out, run = [], []

    def flush() -> None:
        if run:
            out.append(str(run[0]) if len(run) == 1 else f"{run[0]}–{run[-1]}")
            run.clear()

    for f in sorted({str(x) for x in floors}, key=floor_sort_key):
        if f.isdigit() and run and int(f) == run[-1] + 1:
            run.append(int(f))
            continue
        flush()
        if f.isdigit():
            run.append(int(f))
        else:
            out.append(f)
    flush()
    return ", ".join(out)


def code_family(code: str) -> str:
    m = re.match(r"[A-Z]+", code or "")
    return m.group(0) if m else (code or "")


def room_summary(rs: dict) -> dict:
    """Mọi con số của mục loại căn, suy từ room_schedule.json (không có số viết cứng).

    status của một mã:  moi_them = chỉ bộ mới có trên mặt bằng · bi_bo = chỉ bộ cũ có ·
                        lech = hai bộ đều có nhưng số căn khác · khop = bằng nhau ·
                        chi_co_ten = có tên ở tờ điển hình nhưng không có nhãn trên mặt bằng.
    review = mã đang bị bước thống kê gắn cờ "cần rà" (giữ nguyên cờ, không tự kết luận).
    """
    types = rs.get("types") or []
    totals = rs.get("floor_totals") or {}

    def status(t: dict) -> str:
        o, n = t.get("old_total", 0), t.get("new_total", 0)
        return ("chi_co_ten" if not o and not n else "moi_them" if not o else "bi_bo" if not n
                else "lech" if o != n or t.get("old_by_floor") != t.get("new_by_floor") else "khop")

    typical = rs.get("typical_sheets") or {}
    typ_keys = {s: {x.get("key") for x in typical.get(s) or []} for s in ("old", "new")}
    rows = []
    for t in types:
        floors_o, floors_n = t.get("old_floors") or [], t.get("new_floors") or []
        sheet_no = t.get("name_sheet") or ""
        rows.append({**t, "family": code_family(t.get("code", "")), "status": status(t),
                     # bộ có tờ điển hình đặt tên cho mã này (tờ cùng số hiệu có ở cả hai bộ thì ghi cả hai)
                     "name_release": [s for s in ("old", "new") if sheet_no and sheet_no in typ_keys[s]],
                     "delta": t.get("new_total", 0) - t.get("old_total", 0),
                     "review": "cần rà" in (t.get("note") or ""),
                     "floors_text": (floor_ranges(floors_n) if floors_o == floors_n else
                                     f"cũ: {floor_ranges(floors_o) or '—'} · mới: {floor_ranges(floors_n) or '—'}")})
    known = {f for _, fams in FAMILY_GROUPS for f in fams}
    plan = list(FAMILY_GROUPS) + [(f, (f,)) for f in sorted({r["family"] for r in rows} - known)]
    groups = []
    for label, fams in plan:
        grp = [r for r in rows if r["family"] in fams]
        if grp:
            groups.append({"label": label, "rows": grp, "old": sum(r["old_total"] for r in grp),
                           "new": sum(r["new_total"] for r in grp)})
    ordered = [r for g in groups for r in g["rows"]]
    on_old = [r["code"] for r in ordered if r["old_total"]]
    on_new = [r["code"] for r in ordered if r["new_total"]]
    floors = [f for f in rs.get("floors") or [] if (totals.get(f) or {}).get("old") or (totals.get(f) or {}).get("new")]
    matrix = {f: {r["code"]: [(r.get("old_by_floor") or {}).get(f, 0), (r.get("new_by_floor") or {}).get(f, 0)]
                  for r in ordered} for f in floors}
    named = rs.get("n_named_types") or {}
    review = [r for r in ordered if r["review"]]
    total = {"old": sum(r["old_total"] for r in ordered), "new": sum(r["new_total"] for r in ordered)}
    return {
        "n_typical": {s: len(typical.get(s) or []) for s in ("old", "new")},
        # tờ điển hình thật sự đọc ra tên loại căn (tờ điển hình của khu khác không đặt tên loại căn nào)
        "n_typical_naming": {s: sum(1 for x in typical.get(s) or [] if x.get("n_types")) for s in ("old", "new")},
        "n_named": {s: named.get(s, 0) for s in ("old", "new")},
        "codes_old": on_old, "codes_new": on_new,
        "common": [c for c in on_new if c in set(on_old)],
        "added": [c for c in on_new if c not in set(on_old)],
        "removed": [c for c in on_old if c not in set(on_new)],
        "changed": [r["code"] for r in ordered if r["status"] == "lech"],
        "total": total,
        "review": review,
        "total_without_review": {s: total[s] - sum(r[f"{s}_total"] for r in review) for s in ("old", "new")},
        "groups": groups, "rows": ordered,
        "n_on_plan_named": {s: sum(1 for r in ordered if r[f"{s}_total"] and r.get("name")) for s in ("old", "new")},
        "unnamed_on_plan": [r["code"] for r in ordered if (r["old_total"] or r["new_total"]) and not r.get("name")],
        "named_not_on_plan": [r["code"] for r in ordered if r["status"] == "chi_co_ten"],
        "floors": floors, "floor_totals": {f: totals.get(f) or {"old": 0, "new": 0} for f in floors},
        "matrix_codes": [r["code"] for r in ordered if r["old_total"] or r["new_total"]],
        "matrix": matrix,
        "names_without_code": rs.get("names_without_code") or [],
        "weak_votes": rs.get("weak_votes") or [],
        "warnings": rs.get("warnings") or [],
    }


def room_conclusions(s: dict) -> list[tuple[str, str, str, str]]:
    """Ba dòng kết luận (số cũ, số mới, nhãn của cặp số, câu chữ thuần) — dùng cho HTML, Excel và PDF tổng hợp."""
    ty, tn, nm, tot = s["n_typical"], s["n_typical_naming"], s["n_named"], s["total"]

    def naming(side: str) -> str:
        return f" (trong đó {tn[side]} tờ có ghi tên loại căn)" if ty[side] and tn[side] != ty[side] else ""

    a = (f"Bộ cũ có {ty['old']} tờ điển hình{naming('old')}, đặt tên {nm['old']} loại căn; "
         f"bộ mới có {ty['new']} tờ điển hình{naming('new')}")
    a += (", đặt tên " + str(nm["new"]) + " loại căn." if ty["new"] else
          " — bộ mới không phát hành tờ điển hình nên không có tên loại căn theo bộ mới.")
    if s["codes_new"]:
        a += (f" Trong {len(s['codes_new'])} mã có trên mặt bằng bộ mới: {s['n_on_plan_named']['new']} mã có tên đầy đủ"
              + (" (tên do tờ điển hình bộ cũ đặt)" if not ty["new"] and s["n_on_plan_named"]["new"] else "")
              + f", {len(s['unnamed_on_plan'])} mã chưa có tên ở tờ điển hình nào"
              + (f": {', '.join(s['unnamed_on_plan'])}." if s["unnamed_on_plan"] else "."))
    b = (f"Trên mặt bằng: bộ cũ {len(s['codes_old'])} mã, bộ mới {len(s['codes_new'])} mã, trong đó "
         f"{len(s['common'])} mã trùng bộ cũ. Mã MỚI THÊM: {', '.join(s['added']) or 'không có'}. "
         f"Mã BỊ BỎ: {', '.join(s['removed']) or 'không có'}.")
    if s["changed"]:
        b += f" Mã trùng nhưng số căn hoặc tầng khác: {', '.join(s['changed'])}."
    c = f"Tổng số căn: cũ {tot['old']} → mới {tot['new']}."
    if s["review"]:
        rv = ", ".join(f"{r['code']} (cũ {r['old_total']} / mới {r['new_total']})" for r in s["review"])
        wo = s["total_without_review"]
        c += (f" Trong đó nhãn đang gắn cờ CẦN RÀ: {rv} — chưa kết luận có phải loại căn không; "
              f"không tính các nhãn này: cũ {wo['old']} → mới {wo['new']}.")
    return [(str(ty["old"]), str(ty["new"]), "tờ điển hình", a),
            (str(len(s["codes_old"])), str(len(s["codes_new"])), "mã căn trên mặt bằng", b),
            (str(tot["old"]), str(tot["new"]), "tổng số căn", c)]


# ------------------------------------------------------------------ gom dữ liệu

def _collect(job_dir: Path) -> dict:
    job = _load(job_dir / "job.json")
    doc = _load(job_dir / "pairs.json")
    an = _load(job_dir / "analysis.json")
    inv = {"old": _rows(_load(job_dir / "inventory_old.json")), "new": _rows(_load(job_dir / "inventory_new.json"))}
    pairs = doc.get("pairs") or []
    by_rel = {s: {r.get("rel"): r for r in inv[s]} for s in inv}
    fallbacks: list[str] = []

    def tb_of(side: str, slim: dict) -> dict:
        return (by_rel[side].get(slim.get("rel")) or {}).get("tb") or {}

    # --- hai danh sách có thể chưa có trong analysis.json (đang ghi dở) -> tính lại y công thức analyze.run
    pending = an.get("pending_notes")
    if pending is None:
        fallbacks.append("pending_notes")
        pending = [{"release": r.get("release"), "file": r.get("file"), "key": r.get("key"), "group": r.get("group"),
                    "levels": r.get("levels", ""), "n": len(r["tb"].get("pending_notes", [])),
                    "text": " | ".join(sorted({x.get("text", "") for x in r["tb"].get("pending_notes", [])}))[:300]}
                   for s in ("old", "new") for r in inv[s] if (r.get("tb") or {}).get("pending_notes")]
    missing_tb = an.get("missing_titleblock")
    if missing_tb is None:
        fallbacks.append("missing_titleblock")
        missing_tb = [{"release": r.get("release"), "file": r.get("file"), "key": r.get("key"),
                       "group": r.get("group"), "missing": r["tb"].get("missing", [])}
                      for s in ("old", "new") for r in inv[s]
                      if "khung_ten" in (r.get("tb") or {}).get("missing", [])
                      or "title" in (r.get("tb") or {}).get("missing", [])]
    plot_errors = an.get("plot_errors") or []
    name_mismatch = an.get("name_mismatch") or []
    comp = an.get("completeness") or {}

    # --- sổ bản vẽ + file chi tiết từng cặp
    schem_by_id = {s.get("id"): s for s in an.get("schematics") or []}
    sheets, details = [], {}
    split_dir = job_dir / "pdf_split"              # do bước xuất PDF hai bên sinh ra; có file nào thì mới gắn liên kết
    split_have = {f.name for f in split_dir.glob("*.pdf")} if split_dir.is_dir() else set()
    def _fittings_note(q) -> str:
        """Một dòng phụ kiện (KL-07) cho đoạn khối lượng: quantity.json chưa có khoá `fittings` thì rỗng."""
        if not isinstance(q, dict) or not q.get("fittings"):
            return ""
        from . import fittings
        return "Phụ kiện suy từ mạng tuyến, bộ mới, số một tầng: " + fittings.summary(q["fittings"], "new") + ". Chữ thập, nút nhiều nhánh cần soi; chi tiết từng cái ở trang khối lượng."

    arch_pdf = {s["key"]: s["pdf"] for s in (_load_optional(job_dir / "kien-truc.json") or {}).get("sheets", ()) if s.get("pdf")}      # tờ kiến trúc: PDF hai bên của bước kien-truc
    cards_dir = job_dir / "pdf_cards"              # thẻ "ảnh cũ | mới từng điểm" (bước xuất thẻ thay đổi); cùng quy tắc
    cards_have = {f.name for f in cards_dir.glob("*.pdf")} if cards_dir.is_dir() else set()
    cloud_dir = job_dir / "pdf_cloud"              # mây đánh dấu ngay trên tờ mới và tờ cũ (bước `may`); cùng quy tắc
    cloud_have = {f.name for f in cloud_dir.glob("*.pdf")} if cloud_dir.is_dir() else set()
    takeoff_have = {d: {f.name for f in (job_dir / d).glob("*.html")} for d in ("tuyen", "dien")}      # trang tích chọn khối lượng ống, trang bốc điện
    cards_index = _load_optional(job_dir / "cards" / "index.json")
    cards_index = cards_index if isinstance(cards_index, dict) else {}
    for p in pairs:
        o, n = p.get("old"), p.get("new")
        ref, ref_side = (n, "new") if n else (o, "old")
        ref = ref or {}
        d = p.get("diff") or {}
        body = _body(p)
        raster = d.get("raster") or {}
        tags = sum(int(t.get("count", 0)) for t in ref.get("rev_tags") or [])
        n_rev = len(ref.get("revisions") or [])
        cloud = bool(ref.get("has_cloud_marker"))
        adj = " + ".join(x for x, on in (("Bảng lần nộp", n_rev), ("Nhãn tam giác", tags), ("Khoanh mây", cloud)) if on)
        pend = {}
        for side, slim in (("old", o), ("new", n)):
            if slim:
                pn = slim.get("pending_notes")
                pend[side] = pn if pn is not None else tb_of(side, slim).get("pending_notes", [])
        sheets.append({
            "id": p.get("id"), "key": p.get("key", ""), "g": p.get("group", ""), "k": p.get("kind", ""),
            "lv": p.get("levels", ""), "z": p.get("zone", ""), "st": p.get("status", ""), "t": p.get("title", ""),
            "ro": (o or {}).get("rev"), "rn": (n or {}).get("rev"),
            "d": _latest_date(ref.get("revisions")), "ds": ref_side,
            "c": body.get("changed") if body else None, "a": body.get("added") if body else None,
            "r": body.get("removed") if body else None,
            "pct": raster.get("body_change_pct"), "nr": raster.get("n_body_regions"),
            "adj": adj or "Không có", "adjn": [n_rev, tags, cloud],
            "hl": d.get("highlight_pdf", ""), "th": d.get("thumb", ""),
            "sp": (f"pdf_split/{_safe_name(p.get('key', ''))}.pdf"
                   if f"{_safe_name(p.get('key', ''))}.pdf" in split_have else arch_pdf.get(p.get("key", ""), "")),
            "cd": (f"pdf_cards/{_safe_name(p.get('key', ''))}.pdf"
                   if f"{_safe_name(p.get('key', ''))}.pdf" in cards_have else ""),
            "mc": (f"pdf_cloud/{_safe_name(p.get('key', ''))}.pdf"
                   if f"{_safe_name(p.get('key', ''))}.pdf" in cloud_have else ""),
            "kl": next((f"{d}/{_safe_name(p.get('key', ''))}.html" for d in ("dien", "tuyen") if f"{_safe_name(p.get('key', ''))}.html" in takeoff_have[d]), ""),
            "nc": ((cards_index.get(p.get("key", "")) or {}).get("n_cards")
                   if isinstance(cards_index.get(p.get("key", "")), dict) else None),
            "fo": (o or {}).get("rel", ""), "fn": (n or {}).get("rel", ""),
            "vd": d.get("verdict", ""), "err": d.get("error", ""),
            "pe": (n or {}).get("plot_error") or (o or {}).get("plot_error") or "",
            "pn": sum(len(v or []) for v in pend.values()),
        })

        def side_detail(side: str, slim: dict | None) -> dict | None:
            if not slim:
                return None
            tb = tb_of(side, slim)
            out = {k: slim.get(k) for k in ("file", "rel", "rev", "drawing_no", "title", "issue_date", "scale",
                                            "bytes", "n_text", "n_shx", "name_mismatch", "plot_error",
                                            "has_cloud_marker")}
            out["revisions"] = slim.get("revisions") or []
            out["rev_tags"] = slim.get("rev_tags") or []
            out["notes"] = slim.get("notes") or []
            out["pending_notes"] = [x.get("text", "") for x in pend.get(side) or []]
            out["tb_missing"] = slim.get("tb_missing") if slim.get("tb_missing") is not None else tb.get("missing", [])
            return out

        sch = schem_by_id.get(p.get("id"))
        details[p.get("id")] = {
            "id": p.get("id"), "key": p.get("key"), "status": p.get("status"), "matched_by": p.get("matched_by", ""),
            "rename_score": p.get("rename_score"), "same_content": p.get("same_content"),
            "title_changed": p.get("title_changed"), "rev_changed": p.get("rev_changed"),
            "old": side_detail("old", o), "new": side_detail("new", n),
            "diff": ({"verdict": d.get("verdict"), "broken_plot": d.get("broken_plot"), "error": d.get("error", ""),
                      "text": d.get("text"), "raster": d.get("raster"), "external": d.get("external") or {}}
                     if d else None),
            "tokens": p.get("tokens"), "token_changes": p.get("token_changes"),
            "schematic": ({k: sch.get(k) for k in ("table_old", "table_new", "cell_changes", "n_cell_changes",
                                                   "transfers_old", "transfers_new")} if sch else None),
        }

    # --- số liệu đầu trang
    st = Counter(p.get("status", "") for p in pairs)
    bodies = [b for b in (_body(p) for p in pairs) if b]
    plot_set = {(x.get("release"), x.get("file")) for x in plot_errors}
    tb_set = {(x.get("release"), x.get("file")) for x in missing_tb}
    kpi = {
        "n_old": len(inv["old"]), "n_new": len(inv["new"]),
        "n_paired": sum(1 for p in pairs if p.get("old") and p.get("new")),
        "n_moi": st.get("moi", 0), "n_bo": st.get("bo", 0), "n_ngoai": st.get("ngoai_pham_vi", 0),
        "changed": sum(b.get("changed", 0) for b in bodies), "added": sum(b.get("added", 0) for b in bodies),
        "removed": sum(b.get("removed", 0) for b in bodies),
        "n_plot": len(plot_set), "n_tb": len(tb_set), "n_plot_or_tb": len(plot_set | tb_set),
        "n_pending": len(pending),
    }
    try:
        zones = tokens()["room_type"]["zones"]
    except (OSError, ValueError, KeyError):
        zones = []
    rs = _load_optional(job_dir / "room_schedule.json")           # scripts/thong_ke_can.py
    can_dir = job_dir / "pdf_can"                                 # scripts/to_loai_can.py
    return {"job": job, "doc": doc, "an": an, "inv": inv, "pairs": pairs, "sheets": sheets, "details": details,
            "status": st, "kpi": kpi, "pending": pending, "missing_tb": missing_tb, "plot_errors": plot_errors,
            "name_mismatch": name_mismatch, "comp": comp, "fallbacks": fallbacks, "room_zones": zones,
            "n_split": sum(1 for x in sheets if x["sp"]), "n_cards": sum(1 for x in sheets if x["cd"]),
            "has_arch": [f for f in ("kiem-soat-kien-truc.html", "kiem-soat-thiet-ke.pdf", "kiem-soat-kien-truc.xlsx") if (job_dir / f).is_file()],
            "has_cad": (job_dir / "so-sanh-cad.html").is_file(), "has_cad_takeoff": (job_dir / "khoi-luong-cad.html").is_file(), "has_dien": "index.html" in takeoff_have["dien"], "has_takeoff": (job_dir / "khoi-luong.html").is_file(), "n_takeoff": sum(1 for x in sheets if x["kl"]),
            "fittings_note": _fittings_note(_load_optional(job_dir / "quantity.json")),
            "room_schedule": rs if isinstance(rs, dict) and rs.get("types") is not None else None,
            "room_pos": _load_optional(can_dir / "vi_tri.json") or [],
            "room_pdfs": {f.name for f in can_dir.glob("*.pdf")} if can_dir.is_dir() else set()}


# ------------------------------------------------------------------ các khối HTML tĩnh

def _head(i: int) -> str:
    sid, title = SECTIONS[i]
    return (f'<div class="sec-head reveal"><span class="sec-num">{i + 1:02d}</span>'
            f'<h2 id="h-{sid}">{_e(title)}</h2></div>')


def _hero(c: dict, built: str) -> str:
    k, job = c["kpi"], c["job"]

    def card(label: str, key: str, sub: str = "", tone: str = "") -> str:
        return (f'<div class="kpi" data-tone="{tone}"><div class="kpi-label">{_e(label)}</div>'
                f'<div class="kpi-val"><span data-count="{k[key]}">{_n(k[key])}</span></div>'
                f'<div class="kpi-sub">{sub}</div></div>')

    trio = "".join(
        f'<div class="trio-item"><span class="sw {cls}"></span><span class="trio-lab">{lab}</span>'
        f'<span class="trio-val" data-count="{k[key]}">{_n(k[key])}</span></div>'
        for cls, lab, key in (("chg", "SỬA", "changed"), ("add", "THÊM", "added"), ("rem", "BỎ", "removed")))
    by_rel = Counter(x.get("release") for x in c["pending"])
    cards = "".join((
        card("Số tờ bộ cũ", "n_old", "tệp PDF đã kiểm kê"),
        card("Số tờ bộ mới", "n_new", "tệp PDF đã kiểm kê"),
        card("Cặp ghép được", "n_paired", "cùng số hiệu hoặc cùng tên bản vẽ", "accent"),
        card("Tờ mới", "n_moi", "chỉ có ở bộ mới", "good"),
        card("Tờ bị bỏ trong phạm vi", "n_bo", "có ở bộ cũ, khu vẫn thuộc bộ mới", "bad"),
        card("Tờ cũ ngoài phạm vi", "n_ngoai", "khu không thuộc bộ mới"),
        f'<div class="kpi kpi-wide" data-tone="accent"><div class="kpi-label">Chữ đổi trong vùng vẽ '
        f'(các cặp đã ghép)</div><div class="trio">{trio}</div>'
        f'<div class="kpi-sub">không tính chữ trong khung tên</div></div>',
        card("Tờ in hỏng hoặc thiếu khung tên", "n_plot_or_tb",
             f'{_n(k["n_plot"])} in hỏng · {_n(k["n_tb"])} thiếu khung tên', "bad" if k["n_plot_or_tb"] else ""),
        card("Tờ có ghi chú treo", "n_pending",
             f'{_n(by_rel.get("old", 0))} ở bộ cũ · {_n(by_rel.get("new", 0))} ở bộ mới',
             "bad" if k["n_pending"] else ""),
    ))
    return f"""
<section id="tong-quan" class="hero">
  <div class="eyebrow reveal">LP SPEC · QLTK — Báo cáo so sánh phát hành bản vẽ</div>
  <h1 class="reveal">Bộ mới khác bộ cũ ở đâu?</h1>
  <div class="sets reveal">
    <div class="set"><span class="set-tag">Bộ cũ</span><span class="set-name">{_e(_set_name(job, "old"))}</span>
      <span class="set-path">{_e(job.get("old", ""))}</span></div>
    <div class="set-arrow" aria-hidden="true">→</div>
    <div class="set set-new"><span class="set-tag">Bộ mới</span><span class="set-name">{_e(_set_name(job, "new"))}</span>
      <span class="set-path">{_e(job.get("new", ""))}</span></div>
  </div>
  <p class="meta reveal">Lập ngày {_e(built)} · job <code>{_e(c["job_name"])}</code> · mọi con số dưới đây tính từ
    <code>pairs.json</code>, <code>analysis.json</code> và hai file kiểm kê của job.</p>
  {'<p class="reveal"><a class="btn" href="kiem-soat-kien-truc.html" target="_blank" rel="noopener">Mở kiểm soát thiết kế kiến trúc →</a></p>' if "kiem-soat-kien-truc.html" in (c.get("has_arch") or []) else ""}
  {'<p class="reveal"><a class="btn" href="khoi-luong.html" target="_blank" rel="noopener">Mở khối lượng trên bản vẽ →</a></p>' if c["has_takeoff"] else ""}
  <div class="kpis">{cards}</div>
</section>"""


def _alerts(c: dict) -> str:
    k, st, comp, pairs = c["kpi"], c["status"], c["comp"], c["pairs"]
    S = STATUS_LABEL
    # (mức, số, câu, nút, mã dòng, số hiệu liên quan, nhãn trước dãy số hiệu) — số nào cũng đếm từ JSON
    items: list[tuple[int, int, str, str, str, list, str]] = []
    inv_by = {s: {} for s in c["inv"]}                     # (rel | file) -> số hiệu, để tra tờ chỉ có tên file
    for s in c["inv"]:
        for r in c["inv"][s]:
            for kk in (r.get("rel"), r.get("file")):
                if kk and r.get("key"):
                    inv_by[s].setdefault(kk, r["key"])
    known = {x["key"] for x in c["sheets"]}                # số hiệu có dòng trong sổ bản vẽ
    row_of = {}                                            # (bộ, rel | file) -> số hiệu của DÒNG SỔ chứa tệp đó
    for p in pairs:
        for side in ("old", "new"):
            for kk in ((p.get(side) or {}).get("rel"), (p.get(side) or {}).get("file")):
                if kk:
                    row_of.setdefault((side, kk), p.get("key", ""))

    def ref(x: dict, key: str | None = None) -> tuple[str, str, str, str]:
        """(số hiệu hiển thị, bộ, chú thích khi rê chuột, số hiệu dòng sổ để nhảy tới) của một dòng dữ liệu.
        Không tra ra số hiệu thì hiện tên file. Tờ đổi số / tên file ≠ khung tên nằm ở dòng sổ mang số hiệu khác."""
        rel = x.get("release") or ""
        key = key or x.get("key") or inv_by.get(rel, {}).get(x.get("rel")) or inv_by.get(rel, {}).get(x.get("file"))
        row = row_of.get((rel, x.get("rel"))) or row_of.get((rel, x.get("file"))) or key or ""
        tip = " · ".join(t for t in (RELEASE_LABEL.get(rel, ""), x.get("file") or "",
                                     f"dòng sổ: {row}" if row and row != key else "") if t)
        return (key or x.get("file") or "?", rel, tip, row)

    def add(sev: int, n: int, text: str, btn: str, aid: str = "", refs: list | None = None, refs_label: str = "") -> None:
        if n:                                              # không có thì không báo
            items.append((sev, n, text, btn, aid, refs or [], refs_label))

    def pair_refs(test) -> list:
        return [(p.get("key", ""), "", p.get("title", "")) for p in pairs if test(p)]

    add(1, sum(1 for s in ("old", "new") for r in c["inv"][s] if r.get("error")),
        "tệp không đọc được ở bước kiểm kê — chưa tham gia ghép cặp.", "", "inv-err",
        [ref(r) for s in ("old", "new") for r in c["inv"][s] if r.get("error")])
    diff_err = sum(1 for p in pairs if (p.get("diff") or {}).get("error"))
    add(1, diff_err, "cặp so sánh bị lỗi — chưa có kết quả chữ / hình cho các cặp này.",
        _jump("Mở sổ bản vẽ", sec="so-ban-ve", grid="sheets", filters={}), "diff-err",
        pair_refs(lambda p: (p.get("diff") or {}).get("error")))
    pe = Counter(x.get("release") for x in c["plot_errors"])
    add(1, k["n_plot"], f'tờ in hỏng ({_n(pe.get("new", 0))} ở bộ mới, {_n(pe.get("old", 0))} ở bộ cũ): bản vẽ co nhỏ '
        "hoặc thiếu xref khi xuất PDF. Các tờ này chỉ so được nội dung chữ, không so được hình — cần xin in lại.",
        _jump("Xem tờ in hỏng", sec="day-du", tab="plot"), "plot", [ref(x) for x in c["plot_errors"]])
    if comp and comp.get("new_has_drawing_list") is False:
        n_list = comp.get("n_new_list_sheets", 0)
        text = ("tờ danh mục bản vẽ trong bộ mới" if not n_list else
                "tờ danh mục trong bộ mới nhưng không đọc ra số hiệu nào")
        text += (f' (bộ cũ có {_n(comp.get("n_old_list_sheets", 0))} tờ danh mục) — không tự đối chiếu được '
                 "bộ mới đã đủ tờ theo danh mục hay chưa.")
        items.append((1, n_list, text, _jump("Xem độ đầy đủ", sec="day-du", tab="listed"), "no-list",
                      [ref(r) for s in ("old", "new") for r in c["inv"][s] if r.get("kind") == "danh_muc"],
                      "tờ danh mục đang có ở hai bộ:"))
    typ = sum(1 for p in pairs if p.get("status") == "bo" and p.get("kind") == "dien_hinh")
    add(1, typ, "tờ điển hình phòng / căn có ở bộ cũ mà bộ mới không có — kiểm lại loại phòng tương ứng còn áp dụng không.",
        _jump("Xem các tờ này", sec="so-ban-ve", grid="sheets",
              filters={"st": S["bo"], "k": KIND_LABEL.get("dien_hinh", "dien_hinh")}), "typical-dropped",
        pair_refs(lambda p: p.get("status") == "bo" and p.get("kind") == "dien_hinh"))
    dropped = Counter(p.get("group", "") for p in pairs if p.get("status") == "bo")
    for g, n in sorted(dropped.items(), key=lambda kv: (-kv[1], kv[0])):
        kinds = Counter(p.get("kind", "") for p in pairs if p.get("status") == "bo" and p.get("group") == g)
        mix = ", ".join(f"{_n(v)} {KIND_LABEL.get(kk, kk).lower()}" for kk, v in kinds.most_common(3))
        add(1, n, f"tờ nhóm <b>{_e(g)}</b> có ở bộ cũ, khu vẫn thuộc phạm vi bộ mới nhưng bộ mới không còn ({_e(mix)}).",
            _jump("Xem các tờ bị bỏ", sec="so-ban-ve", grid="sheets", filters={"st": S["bo"], "g": g}), "dropped",
            pair_refs(lambda p, g=g: p.get("status") == "bo" and p.get("group") == g))
    add(2, k["n_tb"], "tờ không đọc được khung tên hoặc tên bản vẽ — phân loại tờ và ghép theo tên kém tin cậy.",
        _jump("Xem tờ thiếu khung tên", sec="day-du", tab="tb"), "titleblock", [ref(x) for x in c["missing_tb"]])
    nm = Counter(x.get("release") for x in c["name_mismatch"])
    add(2, len(c["name_mismatch"]), f'tờ có số hiệu trên tên file khác số hiệu trong khung tên '
        f'({_n(nm.get("new", 0))} ở bộ mới, {_n(nm.get("old", 0))} ở bộ cũ).',
        _jump("Xem danh sách", sec="day-du", tab="name"), "name-mismatch",
        [ref(x, x.get("file_key")) for x in c["name_mismatch"]])
    add(2, k["n_pending"], "tờ có ghi chú treo (“cập nhật sau”, “TBC”, “to be confirmed”…) — chính bản vẽ nói phần này chưa chốt.",
        _jump("Xem ghi chú treo", sec="day-du", tab="pending"), "pending", [ref(x) for x in c["pending"]])
    gaps = comp.get("number_gaps") or []
    was = sum(1 for g in gaps if g.get("in_old"))
    add(2, len(gaps), f"khoảng trống trong dãy số hiệu của bộ mới, trong đó {_n(was)} số hiệu từng có ở bộ cũ.",
        _jump("Xem khoảng trống", sec="day-du", tab="gaps"), "gaps",
        [(g.get("key", ""), "", g.get("old_title") or "không có ở bộ cũ") for g in gaps])
    listed = comp.get("listed_old_missing_in_new") or []
    no_file = sum(1 for x in listed if not x.get("old_has_file"))
    hits, n_listed = comp.get("old_list_hits_old_files"), comp.get("n_listed_old")
    trust = (f" Độ tin của danh mục: {_n(hits)} / {_n(n_listed)} số hiệu đọc ra trùng tệp thật của bộ cũ — số hiệu "
             "đọc sai cũng rơi vào danh sách này." if hits is not None and n_listed else "")
    add(2, len(listed), "số hiệu có trong danh mục của bộ cũ (cùng khu với bộ mới) mà bộ mới không có tệp, "
        f"trong đó {_n(no_file)} số hiệu chính bộ cũ cũng không có tệp.{trust}",
        _jump("Xem danh sách", sec="day-du", tab="listed"), "listed",
        [(x.get("key", ""), "", x.get("old_title") or "") for x in listed])
    add(2, len(comp.get("missing_sheets_of_set") or []), "bộ tờ đánh số “tờ x/y” ở bộ mới đang thiếu tờ.",
        _jump("Xem danh sách", sec="day-du", tab="sets"), "sets")
    add(2, len(comp.get("broken_refs") or []), "số hiệu được ghi chú của bộ mới tham chiếu tới nhưng không có trong bộ mới.",
        _jump("Xem tham chiếu gãy", sec="day-du", tab="refs"), "refs",
        [(x.get("ref", ""), "", "") for x in comp.get("broken_refs") or [] if isinstance(x, dict)])
    dup = [d for d in c["doc"].get("duplicates") or [] if not d.get("conflict")]
    clash = [d for d in c["doc"].get("duplicates") or [] if d.get("conflict")]
    add(1, len(clash), "số hiệu có nhiều tệp trong bộ mới mà không biết tệp nào mới hơn — đã so cả các tệp đó với tờ cũ, cần hỏi lại đơn vị thiết kế dùng tệp nào.", "", "clash",
        [(d.get("key", ""), " · ".join(d.get("files") or []), "") for d in clash])
    lost = [p for p in pairs if p.get("status") == "khong_doc_duoc"]
    add(1, len(lost), "tờ không so được vì tệp ở bộ kia hỏng hoặc có mật khẩu — xin lại tệp rồi chạy lại.", _jump("Xem các tờ", sec="so-ban-ve", grid="sheets", filters={"st": STATUS_LABEL["khong_doc_duoc"]}),
        "unreadable", [(p.get("key", ""), f'{RELEASE_LABEL[p["unreadable"]["side"]]}: {p["unreadable"]["file"]}', p["unreadable"]["error"][:200]) for p in lost])
    add(2, len(dup), "số hiệu xuất hiện ở nhiều tệp trong cùng một bộ — chỉ bản mới nhất được ghép, bản cũ hơn liệt kê ở đây.", "", "duplicates",
        [ref(x) for x in dup if isinstance(x, dict)])
    add(3, st.get("doi_so", 0), "tờ đổi số hiệu nhưng giữ tên — ghép bằng tên bản vẽ, nên rà lại bằng mắt.",
        _jump("Xem các tờ đổi số", sec="so-ban-ve", grid="sheets", filters={"st": S["doi_so"]}), "renumbered",
        pair_refs(lambda p: p.get("status") == "doi_so"))

    if not items:
        return f'<section id="canh-bao">{_head(1)}<p class="lead reveal">Không có cảnh báo nào suy ra từ dữ liệu.</p></section>'
    sev_name = {1: "Nghiêm trọng", 2: "Cần rà", 3: "Lưu ý"}
    order = {id(x): i for i, x in enumerate(items)}

    def chips(aid: str, refs: list, label: str) -> str:
        """Hàng số hiệu dưới câu cảnh báo: bấm một số hiệu = lọc sổ bản vẽ tới đúng tờ đó."""
        if not refs:
            return ""
        out = []
        for item in refs:
            key, rel, tip = item[:3]
            row = item[3] if len(item) > 3 and item[3] else key          # số hiệu của dòng sổ cần nhảy tới
            mark = f'<i>{_e(RELEASE_LABEL[rel].split()[-1])}</i>' if rel in RELEASE_LABEL else ""
            if row in known:
                j = _e(json.dumps({"sec": "so-ban-ve", "grid": "sheets", "q": f'"{row}"'}, ensure_ascii=False))
                out.append(f'<button type="button" class="kchip" data-jump="{j}" '
                           f'title="{_e(tip or key)} — bấm để lọc sổ bản vẽ">{_e(key)}{mark}</button>')
            else:
                out.append(f'<span class="kchip off" title="{_e(tip or key)} — không có dòng trong sổ bản vẽ">'
                           f'{_e(key)}{mark}</span>')
        head = f'<span class="kchip-label">{_e(label or "Số hiệu bản vẽ:")}</span>'
        if len(out) <= CHIP_LIMIT:
            return f'<div class="alert-keys" data-alert-keys="{_e(aid)}" data-n="{len(out)}">{head}{"".join(out)}</div>'
        return (f'<div class="alert-keys" data-alert-keys="{_e(aid)}" data-n="{len(out)}">{head}'
                f'{"".join(out[:CHIP_LIMIT])}<span class="kchip-rest" hidden>{"".join(out[CHIP_LIMIT:])}</span>'
                f'<button type="button" class="kchip-more" aria-expanded="false" data-more="xem đủ {_n(len(out))}" '
                f'data-less="thu gọn">xem đủ {_n(len(out))}</button></div>')

    rows = "".join(
        f'<li class="alert sev{sev}" data-alert="{_e(aid)}"><span class="alert-sev">{sev_name[sev]}</span>'
        f'<span class="alert-n">{_n(n)}</span><span class="alert-text">{text}</span>{btn}{chips(aid, refs, label)}</li>'
        for sev, n, text, btn, aid, refs, label in sorted(items, key=lambda x: (x[0], order[id(x)])))
    return f"""
<section id="canh-bao">{_head(1)}
  <p class="lead reveal">Đọc từ trên xuống: dòng đỏ là việc phải hỏi lại đơn vị thiết kế trước khi dùng bộ mới,
    dòng xanh là việc cần rà. Mỗi dòng có một con số, nút nhảy tới bảng liệt kê, và ngay bên dưới là
    <b>số hiệu từng tờ liên quan</b> — bấm một số hiệu để lọc sổ bản vẽ tới đúng tờ đó (chữ nhỏ “cũ / mới” cho biết tờ thuộc bộ nào;
    số hiệu viền đứt là tờ không có tệp ở cả hai bộ).</p>
  <ol class="alerts reveal">{rows}</ol>
</section>"""


def _scope(c: dict) -> str:
    pairs, st, doc = c["pairs"], c["status"], c["doc"]
    groups = [g for g in GROUP_ORDER if any(p.get("group") == g for p in pairs)]
    groups += sorted({p.get("group", "") for p in pairs} - set(groups))
    stats = [s for s in STATUS_ORDER if st.get(s)] + sorted(set(st) - set(STATUS_ORDER))
    mat = Counter((p.get("group", ""), p.get("status", "")) for p in pairs)
    label = lambda s: STATUS_LABEL.get(s, s)                                  # noqa: E731
    color = lambda s: STATUS_COLOR.get(s, "#5C6795")                          # noqa: E731

    def sw(s: str) -> str:
        return f'<span class="sw st-{_e(s)}" style="background:{color(s)}"></span>'

    # bảng nhóm × trạng thái
    th = "".join(f"<th class='num'>{sw(s)}{_e(label(s))}</th>" for s in stats)
    body = ""
    for g in groups:
        tds = ""
        for s in stats:
            v = mat.get((g, s), 0)
            tds += ('<td class="num"><button type="button" class="cell-jump" data-jump="{j}">{v}</button></td>'.format(
                j=_e(json.dumps({"sec": "so-ban-ve", "grid": "sheets", "filters": {"g": g, "st": label(s)}},
                                ensure_ascii=False)), v=_n(v)) if v else '<td class="num zero">0</td>')
        tot = sum(mat.get((g, s), 0) for s in stats)
        body += f"<tr><th scope='row'>{_e(g)}</th>{tds}<td class='num total'>{_n(tot)}</td></tr>"
    foot = "".join(f"<td class='num total'>{_n(st.get(s, 0))}</td>" for s in stats)
    table = (f'<div class="table-wrap"><table class="plain" id="scope-table"><thead><tr><th>Nhóm hệ thống</th>{th}'
             f'<th class="num">Tổng</th></tr></thead><tbody>{body}</tbody><tfoot><tr><th scope="row">Tổng</th>{foot}'
             f'<td class="num total">{_n(len(pairs))}</td></tr></tfoot></table></div>')

    # biểu đồ cột nhóm — toạ độ suy từ số thật
    W, H, ml, mr, mt, mb, gap = 760.0, 300.0, 46.0, 12.0, 22.0, 40.0, 2.0
    pw, ph, y0 = W - ml - mr, H - mt - mb, H - mb
    vmax = max([mat.get((g, s), 0) for g in groups for s in stats] or [0])
    step, top = _nice_axis(vmax)
    band = pw / max(1, len(groups))
    bw = max(4.0, min(24.0, (band * 0.82 - (len(stats) - 1) * gap) / max(1, len(stats))))
    cluster = len(stats) * bw + (len(stats) - 1) * gap
    svg = [f'<svg id="scope-chart" viewBox="0 0 {W:.0f} {H:.0f}" role="img" '
           f'aria-label="Biểu đồ cột: số tờ theo nhóm hệ thống và trạng thái">',
           '<defs><pattern id="hatch-bo" width="6" height="6" patternUnits="userSpaceOnUse" '
           'patternTransform="rotate(45)"><rect width="6" height="6" fill="#D00000"/>'
           '<rect width="2" height="6" fill="#FFFFFF" opacity=".6"/></pattern></defs>']
    for t in range(0, top + 1, step):
        y = y0 - ph * t / top
        svg.append(f'<line class="grid" x1="{ml:.1f}" x2="{W - mr:.1f}" y1="{y:.1f}" y2="{y:.1f}"/>'
                   f'<text class="tick" x="{ml - 8:.1f}" y="{y + 4:.1f}" text-anchor="end">{_n(t)}</text>')
    for gi, g in enumerate(groups):
        x0 = ml + gi * band + (band - cluster) / 2
        vals = [mat.get((g, s), 0) for s in stats]
        tallest = max(range(len(stats)), key=lambda i: vals[i]) if vals else 0
        for si, s in enumerate(stats):
            v = vals[si]
            x = x0 + si * (bw + gap)
            h = ph * v / top
            if v:
                r = min(4.0, bw / 2, h)
                y = y0 - h
                fill = "url(#hatch-bo)" if s == "bo" else color(s)
                svg.append(f'<path class="bar" fill="{fill}" d="M{x:.1f},{y0:.1f}V{y + r:.1f}Q{x:.1f},{y:.1f} {x + r:.1f},{y:.1f}'
                           f'H{x + bw - r:.1f}Q{x + bw:.1f},{y:.1f} {x + bw:.1f},{y + r:.1f}V{y0:.1f}Z"/>')
                if si == tallest:
                    svg.append(f'<text class="cap" x="{x + bw / 2:.1f}" y="{y - 6:.1f}" text-anchor="middle">{_n(v)}</text>')
            svg.append(f'<rect class="hit" x="{x - gap / 2:.1f}" y="{mt:.1f}" width="{bw + gap:.1f}" height="{ph:.1f}" '
                       f'data-tip="{_e(g)} · {_e(label(s))}: {_n(v)} tờ"><title>{_e(g)} · {_e(label(s))}: {_n(v)} tờ</title></rect>')
        svg.append(f'<text class="glabel" x="{ml + gi * band + band / 2:.1f}" y="{y0 + 22:.1f}" text-anchor="middle">{_e(g)}</text>')
    svg.append(f'<line class="axis" x1="{ml:.1f}" x2="{W - mr:.1f}" y1="{y0:.1f}" y2="{y0:.1f}"/></svg>')
    legend = "".join(f'<li>{sw(s)}{_e(label(s))} <b>{_n(st.get(s, 0))}</b></li>' for s in stats)
    helps = "".join(
        f'<div class="def{" zero" if not st.get(s) else ""}"><dt>{sw(s)}{_e(label(s))} <span class="def-n">{_n(st.get(s, 0))}</span></dt>'
        f'<dd>{_e(STATUS_HELP[s])}</dd></div>' for s in STATUS_ORDER)
    zones = (f'Khu có trong bộ cũ: <b>{_e(", ".join(doc.get("old_zones") or []))}</b> · khu có trong bộ mới: '
             f'<b>{_e(", ".join(doc.get("new_zones") or []))}</b>.')
    return f"""
<section id="pham-vi">{_head(2)}
  <p class="lead reveal">Mỗi tờ của hai bộ rơi vào đúng một trạng thái. Đọc bảng theo hàng để biết một nhóm hệ thống
    đang đổi thế nào; bấm một ô để mở sổ bản vẽ đã lọc sẵn. {zones}</p>
  <div class="two-col reveal">
    <figure class="chart-card"><figcaption>Số tờ theo nhóm hệ thống và trạng thái</figcaption>
      <ul class="legend">{legend}</ul>{"".join(svg)}
      <p class="chart-note">Số ghi trên đỉnh là cột cao nhất của mỗi nhóm; rê chuột để xem từng cột, số đầy đủ ở bảng bên cạnh.</p></figure>
    <div>{table}</div>
  </div>
  <dl class="defs reveal">{helps}</dl>
</section>"""


def _rooms(c: dict) -> str:
    """Mục loại căn. Có room_schedule.json: kết luận → bảng theo CĂN → ma trận theo TẦNG (đếm SỐ CĂN).
    Không có: giữ bảng đếm nhãn cũ (analysis.json › rooms)."""
    zone_text = ", ".join(c["room_zones"]) if c["room_zones"] else "có phòng (khai trong hồ sơ cấu hình)"
    rs = c["room_schedule"]
    if not rs:
        rooms = c["an"].get("rooms") or []
        return f"""
<section id="loai-phong">{_head(4)}
  <p class="lead reveal">Mã loại phòng <b>chỉ đếm trên mặt bằng khu {_e(zone_text)}</b> để không lẫn với ký hiệu trùng tên ở sơ đồ tủ điện.
    “Nhãn” là số lần mã xuất hiện, “tờ” là số mặt bằng có mã đó; tên đầy đủ lấy từ tờ điển hình. Có {_n(len(rooms))} mã ở hai bộ.
    Chưa có <code>room_schedule.json</code> (chạy <code>scripts/thong_ke_can.py</code>) nên chưa quy được ra số căn theo tầng.</p>
  <div class="reveal" id="grid-rooms"></div>
</section>"""

    s = room_summary(rs)
    known = {x["key"] for x in c["sheets"]}
    pdfs = c["room_pdfs"]
    pos = {str(x.get("floor")): x for x in c["room_pos"] if isinstance(x, dict)}

    def sheet_chip(key: str) -> str:
        if not key:
            return '<span class="muted">—</span>'
        if key not in known:
            return f'<span class="kchip off">{_e(key)}</span>'
        j = _e(json.dumps({"sec": "so-ban-ve", "grid": "sheets", "q": f'"{key}"'}, ensure_ascii=False))
        return f'<button type="button" class="kchip" data-jump="{j}" title="Lọc sổ bản vẽ tới tờ này">{_e(key)}</button>'

    def delta(v: int) -> str:
        cls = "v-add" if v > 0 else "v-rem" if v < 0 else "zero"
        return f'<td class="num {cls}">{"+" if v > 0 else ""}{_n(v)}</td>'

    # --- 1. kết luận
    verdict = "".join(
        f'<div class="vd-row"><div class="vd-num"><span class="vd-pair"><b>{_e(o)}</b><i>→</i><b>{_e(n)}</b></span>'
        f'<small>{_e(lab)} · cũ → mới</small></div><p>{_e(text)}</p></div>'
        for o, n, lab, text in room_conclusions(s))
    verdict += "".join(f'<div class="vd-row"><div class="vd-num"><small class="v-rem">CẢNH BÁO</small></div><p>{_e(w)}</p></div>' for w in s["warnings"])

    # --- 2. bảng theo căn
    tag = {"moi_them": '<span class="rtag add">MỚI THÊM</span>', "bi_bo": '<span class="rtag rem">BỊ BỎ</span>',
           "lech": '<span class="rtag rem">SỐ CĂN KHÁC</span>',
           "chi_co_ten": '<span class="rtag off">KHÔNG CÓ TRÊN MẶT BẰNG</span>', "khop": ""}
    body = ""
    for g in s["groups"]:
        on_plan = sum(1 for r in g["rows"] if r["old_total"] or r["new_total"])
        bad = " row-bad" if g["old"] != g["new"] else ""
        body += (f'<tr class="fam-head{bad}"><th scope="rowgroup" colspan="3">Họ {_e(g["label"])} '
                 f'<span class="muted">— {_n(on_plan)} mã có trên mặt bằng</span></th>'
                 f'<td class="num">{_n(g["old"])}</td><td class="num">{_n(g["new"])}</td>{delta(g["new"] - g["old"])}'
                 '<td colspan="2"></td></tr>')
        for r in g["rows"]:
            cls = " class=\"row-bad\"" if r["status"] in ("moi_them", "bi_bo", "lech") else ""
            name = (_e(r["name"]) if r.get("name") else f'<span class="muted">{NO_NAME}</span>')
            src = sheet_chip(r.get("name_sheet") or "")
            if r["name_release"]:
                src += ' <span class="muted">' + " + ".join(RELEASE_LABEL[x].lower() for x in r["name_release"]) + "</span>"
            notes = tag[r["status"]] + ('<span class="rtag rev">CẦN RÀ</span>' if r["review"] else "") + _e(r.get("note") or "")
            body += (f'<tr{cls}><td class="mono strong">{_e(r["code"])}</td><td>{name}</td><td>{src}</td>'
                     f'<td class="num">{_n(r["old_total"])}</td><td class="num">{_n(r["new_total"])}</td>{delta(r["delta"])}'
                     f'<td class="wrap">{_e(r["floors_text"]) or "—"}</td><td class="wrap">{notes or "—"}</td></tr>')
    for x in s["names_without_code"]:
        body += (f'<tr><td class="muted">(không có mã)</td><td>{_e(x.get("name"))}</td><td>{sheet_chip(x.get("name_sheet") or "")}</td>'
                 '<td class="num muted">—</td><td class="num muted">—</td><td class="num muted">—</td><td>—</td>'
                 '<td class="wrap">tên có ở tờ điển hình nhưng không gắn mã nên không đếm được trên mặt bằng</td></tr>')
    tot = s["total"]
    by_code = (
        '<div class="table-wrap reveal"><table class="plain rooms" id="room-by-code"><thead><tr><th>Mã</th><th>Tên đầy đủ</th>'
        '<th>Tờ điển hình đặt tên</th><th class="num">Số căn bộ cũ</th><th class="num">Số căn bộ mới</th><th class="num">Chênh</th>'
        f'<th>Các tầng có căn này</th><th>Ghi chú</th></tr></thead><tbody>{body}</tbody><tfoot><tr><th scope="row" colspan="3">'
        f'Tổng {_n(len(s["matrix_codes"]))} mã có trên mặt bằng</th><td class="num total">{_n(tot["old"])}</td>'
        f'<td class="num total">{_n(tot["new"])}</td>{delta(tot["new"] - tot["old"])}<td colspan="2"></td></tr></tfoot></table></div>')

    # --- 3. ma trận tầng × mã (cột mã rỗng ở mọi tầng đã bị loại ở room_summary)
    codes = s["matrix_codes"]
    fam_of = {r["code"]: g["label"] for g in s["groups"] for r in g["rows"]}
    spans, first = [], set()
    for code in codes:
        if spans and spans[-1][0] == fam_of[code]:
            spans[-1][1] += 1
        else:
            spans.append([fam_of[code], 1])
            first.add(code)
    head1 = "".join(f'<th class="fam" colspan="{n}">{_e(lab)}</th>' for lab, n in spans)
    head2 = "".join(f'<th class="num code{" famstart" if code in first else ""}">{_e(code)}</th>' for code in codes)
    mrows = ""
    for f in s["floors"]:
        tds = ""
        for code in codes:
            o, n = s["matrix"][f][code]
            fs = " famstart" if code in first else ""
            tds += (f'<td class="num cell-bad{fs}" title="{_e(code)} · tầng {_e(f)}: bộ cũ {o}, bộ mới {n}">{_n(o)}→{_n(n)}</td>'
                    if o != n else f'<td class="num zero{fs}">·</td>' if not n else f'<td class="num{fs}">{_n(n)}</td>')
        ft = s["floor_totals"][f]
        px = pos.get(f)
        if not px:
            ptxt, sheets_txt = '<span class="muted">chưa kiểm</span>', '<span class="muted">—</span>'
        else:
            sheets_txt = (f'{sheet_chip(px.get("old_sheet") or "")} | {sheet_chip(px.get("new_sheet") or "")}'
                          if px.get("old_sheet") != px.get("new_sheet") else
                          f'{sheet_chip(px.get("new_sheet") or "")} <span class="muted">cả hai bộ</span>')
            parts = [f'{_e(m["code"])} dời {_n(m["dist_pt"], 0)} pt' for m in px.get("moved") or []]
            parts += [f'{_e(m["code"])} chỉ bản cũ' for m in px.get("only_old") or []]
            parts += [f'{_e(m["code"])} chỉ bản mới' for m in px.get("only_new") or []]
            if not px.get("comparable", True):
                ptxt = '<span class="muted">không so được vị trí: ' + _e(px.get("reason") or "") + "</span>"
            elif parts:
                ptxt = '<span class="v-rem">' + "; ".join(parts) + "</span>"
            else:
                ptxt = f'<span class="v-add">{_n(px.get("n_matched", 0))} / {_n(px.get("n_new", 0))} nhãn đúng chỗ</span>'
        link = (f'<a href="pdf_can/tang-{_e(f)}.pdf" target="_blank" rel="noopener">mở mặt bằng tô</a>'
                if f"tang-{f}.pdf" in pdfs else '<span class="muted">chưa có file</span>')
        bad = " cell-bad" if ft["old"] != ft["new"] else ""
        mrows += (f'<tr><th scope="row">Tầng {_e(f)}</th>{tds}<td class="num total famstart">{_n(ft["old"])}</td>'
                  f'<td class="num total{bad}">{_n(ft["new"])}</td><td class="links">{link}</td><td>{sheets_txt}</td><td>{ptxt}</td></tr>')
    col_tot = "".join(
        f'<td class="num total{" famstart" if code in first else ""}">{_n(sum(s["matrix"][f][code][1] for f in s["floors"]))}</td>'
        for code in codes)
    matrix = (
        '<div class="table-wrap reveal"><table class="plain rooms matrix" id="room-by-floor"><thead>'
        f'<tr><th rowspan="2">Tầng</th>{head1}<th class="fam" colspan="2">Tổng căn của tầng</th>'
        '<th rowspan="2">Mặt bằng đã tô</th><th rowspan="2">Tờ đại diện cũ | mới</th><th rowspan="2">Vị trí nhãn cũ ↔ mới</th></tr>'
        f'<tr>{head2}<th class="num famstart">cũ</th><th class="num">mới</th></tr></thead><tbody>{mrows}</tbody>'
        f'<tfoot><tr><th scope="row">Tổng (bộ mới)</th>{col_tot}<td class="num total famstart">{_n(tot["old"])}</td>'
        f'<td class="num total">{_n(tot["new"])}</td><td colspan="3"></td></tr></tfoot></table></div>')

    n_moved = sum(len(x.get("moved") or []) for x in pos.values())
    n_only = sum(len(x.get("only_old") or []) + len(x.get("only_new") or []) for x in pos.values())
    n_cmp = sum(1 for x in pos.values() if x.get("comparable", True))
    pos_note = (f'Kiểm vị trí nhãn trên {_n(len(pos))} tầng ({_n(n_cmp)} tầng so được vì hai bộ dùng cùng số hiệu tờ): '
                f'<b>{_n(n_moved)}</b> nhãn dời quá ngưỡng, <b>{_n(n_only)}</b> nhãn chỉ có ở một bộ.' if pos else
                "Chưa có kết quả kiểm vị trí (chạy <code>scripts/to_loai_can.py</code>).")
    weak = s["weak_votes"]
    weak_note = (f' Có {_n(len(weak))} ô mà phiếu đa số không quá bán (' + ", ".join(
        f'{_e(RELEASE_LABEL.get(w.get("release"), ""))} tầng {_e(w.get("floor"))} mã {_e(w.get("code"))}' for w in weak[:12])
        + ") — đọc các ô này dè dặt." if weak else "")
    total_pdf = ('<a class="btn primary" href="pdf_can/tong-hop-loai-can.pdf" target="_blank" rel="noopener">Mở PDF tổng hợp loại căn (A3)</a>'
                 if "tong-hop-loai-can.pdf" in pdfs else "")
    if c.get("has_layout"):
        total_pdf += (' <a class="btn" href="bang-layout-loai-can.pdf" target="_blank" rel="noopener">'
                      'Bảng layout loại căn theo tầng: phát hành đầu | bộ cũ | bộ mới</a>')
    if c.get("has_goc_page"):
        total_pdf += (' <a class="btn" href="loai-can-goc.html" target="_blank" rel="noopener">'
                      'Loại căn qua ba mốc: phát hành đầu 11/2025 → bộ cũ → bộ mới</a>')
    return f"""
<section id="loai-phong">{_head(4)}
  <div class="verdict reveal" id="room-verdict">{verdict}</div>
  <p class="lead reveal"><b>Cách đếm:</b> {_e(COUNT_RULE)}. Mã căn chỉ lấy trên mặt bằng khu {_e(zone_text)} và bỏ chữ trong khung tên,
    để không lẫn với ký hiệu trùng tên ở sơ đồ tủ điện; tên đầy đủ chỉ lấy từ tờ điển hình.{weak_note}</p>
  <p class="reveal">{total_pdf}</p>
  <h3 class="reveal">Theo CĂN — mỗi dòng một mã, gom theo họ</h3>
  <p class="tab-lead reveal">Dòng nền đỏ là mã có số căn khác nhau giữa hai bộ; nhãn <span class="rtag add">MỚI THÊM</span> = chỉ bộ mới có,
    <span class="rtag rem">BỊ BỎ</span> = chỉ bộ cũ có, <span class="rtag rev">CẦN RÀ</span> = bước thống kê chưa chắc đây là loại căn.</p>
  {by_code}
  <h3 class="reveal">Theo TẦNG — hàng là tầng, cột là mã căn, ô là số căn của bộ mới</h3>
  <p class="tab-lead reveal">Ô ghi “cũ→mới” nền đỏ nhạt là chỗ hai bộ khác nhau; dấu · là tầng không có mã đó. {pos_note}</p>
  {matrix}
</section>"""


def _systems(c: dict) -> tuple[str, dict]:
    systems = c["an"].get("systems") or {}
    groups = [g for g in GROUP_ORDER if g in systems] + sorted(set(systems) - set(GROUP_ORDER))
    panels, codes = [], {}
    for g in groups:
        rows, flat = "", []
        for cls, cls_label in TOKEN_CLASS:
            v = (systems.get(g) or {}).get(cls) or {}
            added, removed, changed = v.get("added") or [], v.get("removed") or [], v.get("count_changed") or []
            flat += [[cls_label, code, "THÊM", None, None] for code in added]
            flat += [[cls_label, code, "BỎ", None, None] for code in removed]
            flat += [[cls_label, x[0], "Đổi số lượng", x[1], x[2]] for x in changed if len(x) >= 3]

            def cell(n: int, chg: str, tone: str) -> str:
                if not n:
                    return '<td class="num zero">0</td>'
                j = _e(json.dumps({"group": g, "filters": {"cls": cls_label, "chg": chg}}, ensure_ascii=False))
                return f'<td class="num"><button type="button" class="cell-jump {tone}" data-sysjump="{j}">{_n(n)}</button></td>'

            def pair_cell(a, b) -> str:
                mark = " changed" if a != b else ""
                return f'<td class="num">{_n(a)}</td><td class="num{mark}">{_n(b)}</td>'

            rows += (f"<tr><th scope='row'>{_e(cls_label)}</th>"
                     f"{pair_cell(v.get('n_codes_old', 0), v.get('n_codes_new', 0))}"
                     f"{pair_cell(v.get('n_labels_old', 0), v.get('n_labels_new', 0))}"
                     f"{cell(len(added), 'THÊM', 'add')}{cell(len(removed), 'BỎ', 'rem')}"
                     f"{cell(len(changed), 'Đổi số lượng', 'chg')}</tr>")
        codes[g] = flat
        more = (f'<details class="expand" data-sysgroup="{_e(g)}"><summary>Danh sách mã thay đổi của nhóm {_e(g)} '
                f'<b>({_n(len(flat))})</b></summary><div class="grid-host"></div></details>' if flat else
                '<p class="empty-note">Không có mã nào thêm, bỏ hay đổi số lượng trong các cặp đã ghép của nhóm này.</p>')
        panels.append(
            f'<div class="tab-panel sys-panel" data-tab="{_e(g)}" data-n="{len(flat)}"><h3 class="tab-title">{_e(g)}</h3>'
            '<div class="table-wrap"><table class="plain"><thead><tr><th>Lớp nhãn</th><th class="num">Số mã cũ</th>'
            '<th class="num">Số mã mới</th><th class="num">Số nhãn cũ</th><th class="num">Số nhãn mới</th>'
            '<th class="num"><span class="sw add"></span>Mã THÊM</th><th class="num"><span class="sw rem"></span>Mã BỎ</th>'
            '<th class="num"><span class="sw chg"></span>Mã đổi số lượng</th></tr></thead>'
            f'<tbody>{rows}</tbody></table></div>{more}</div>')
    if not panels:
        return (f'<section id="he-thong">{_head(5)}<p class="lead reveal">Chưa có dữ liệu hệ thống trong analysis.json.</p></section>', {})
    return f"""
<section id="he-thong">{_head(5)}
  <p class="lead reveal">Nhãn trên bản vẽ được xếp vào năm lớp (ống, ống gió, mã thiết bị, aptomat, cáp) và cộng trên
    <b>các cặp đã ghép</b> của từng nhóm, nên hai cột cũ / mới so cùng một phạm vi tờ; tờ in hỏng không tính. “Số mã” là số
    nhãn khác nhau, “số nhãn” là số lần xuất hiện. Bấm một con số ở ba cột cuối để mở danh sách mã tương ứng.</p>
  <div class="tabs reveal" id="sys-tabs">{"".join(panels)}</div>
</section>""", codes


def _completeness_summary(c: dict) -> str:
    comp = c["comp"]
    facts = [("Tờ danh mục ở bộ cũ", comp.get("n_old_list_sheets")), ("Tờ danh mục ở bộ mới", comp.get("n_new_list_sheets")),
             ("Số hiệu đọc được từ danh mục cũ", comp.get("n_listed_old")),
             ("… trong đó trùng tệp thật của bộ cũ", comp.get("old_list_hits_old_files")),
             ("Tệp của bộ cũ", comp.get("n_old_files"))]
    return "".join(f'<div class="fact"><span class="fact-v">{_n(v)}</span><span class="fact-l">{_e(lab)}</span></div>'
                   for lab, v in facts if v is not None)


def _method(c: dict) -> str:
    k, doc, an, pairs = c["kpi"], c["doc"], c["an"], c["pairs"]
    params = doc.get("params") or {}
    inv_all = c["inv"]["old"] + c["inv"]["new"]
    n_text, n_shx = sum(r.get("n_text", 0) for r in inv_all), sum(r.get("n_shx", 0) for r in inv_all)
    n_diff = sum(1 for p in pairs if p.get("diff"))
    steps = (
        ("Kiểm kê", f'{_n(k["n_old"])} + {_n(k["n_new"])} tệp', "inventory_*.json"),
        ("Đọc hồ sơ", f"{_n(n_text + n_shx)} mục chữ", "kho trích xuất"),
        ("Ghép cặp", f'{_n(k["n_paired"])} cặp', "pairs.json"),
        ("So chữ + hình", f"{_n(n_diff)} cặp đã so", "pdf/ · img/"),
        ("Phân tích", f'{_n(len(an.get("schematics") or []))} sơ đồ · {_n(len(an.get("rooms") or []))} loại phòng', "analysis.json"),
        ("Báo cáo", f"{_n(len(pairs))} dòng sổ", "bao-cao.html · data/"),
    )
    W, H, bw, bh, top = 1200.0, 132.0, 164.0, 92.0, 20.0
    gap = (W - len(steps) * bw) / (len(steps) - 1)
    svg = [f'<svg id="flow" viewBox="0 0 {W:.0f} {H:.0f}" role="img" aria-label="Luồng xử lý {len(steps)} bước">',
           '<defs><marker id="arr" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto">'
           '<path d="M0,0L10,5L0,10z" fill="#5C6795"/></marker></defs>']
    for i, (name, count, artifact) in enumerate(steps):
        x = i * (bw + gap)
        cx = x + bw / 2
        if i:
            svg.append(f'<line class="flow-arrow" x1="{x - gap + 4:.1f}" x2="{x - 5:.1f}" y1="{top + bh / 2:.1f}" '
                       f'y2="{top + bh / 2:.1f}" marker-end="url(#arr)"/>')
        svg.append(f'<g class="flow-step"><rect x="{x + 1:.1f}" y="{top:.1f}" width="{bw - 2:.1f}" height="{bh:.1f}" rx="12"/>'
                   f'<text class="flow-i" x="{x + 14:.1f}" y="{top + 22:.1f}">{i + 1}</text>'
                   f'<text class="flow-name" x="{cx:.1f}" y="{top + 38:.1f}" text-anchor="middle">{_e(name)}</text>'
                   f'<text class="flow-count" x="{cx:.1f}" y="{top + 58:.1f}" text-anchor="middle">{_e(count)}</text>'
                   f'<text class="flow-art" x="{cx:.1f}" y="{top + 77:.1f}" text-anchor="middle">{_e(artifact)}</text></g>')
    svg.append("</svg>")

    exits = Counter((p.get("diff") or {}).get("external", {}).get("diff_pdf_exit") for p in pairs
                    if (p.get("diff") or {}).get("external", {}).get("diff_pdf_exit") is not None)
    diff_pdf_note = (f'Chạy trên {_n(sum(exits.values()))} cặp: {_n(exits.get(1, 0))} cặp báo khác, {_n(exits.get(0, 0))} cặp báo giống'
                     + (f', {_n(sum(v for kx, v in exits.items() if kx not in (0, 1)))} cặp lỗi công cụ'
                        if any(kx not in (0, 1) for kx in exits) else "") + "."
                     if exits else "Không có kết quả trong dữ liệu của lần chạy này.")
    ocr_log = c["comp"].get("ocr_log")
    ocr_note = ("Chưa có nhật ký OCR trong analysis.json." if ocr_log is None else
                "Không tờ danh mục nào phải dùng tới OCR." if not ocr_log else
                f'OCR {_n(len(ocr_log))} tờ danh mục, đọc ra {_n(sum(x.get("n_sheet_numbers", 0) for x in ocr_log))} số hiệu.')
    have = lambda p: "có trong vendor/" if Path(p).is_file() else "chưa thấy trong vendor/"   # noqa: E731
    tools = (
        ("PyMuPDF", "Lõi", "Đọc lớp chữ và chú thích SHX có toạ độ, dựng ảnh trang để so mực, ghi PDF tô sai khác.",
         f"Đã đọc {_n(len(inv_all))} tệp: {_n(n_text)} mục chữ lớp chữ, {_n(n_shx)} mục chữ SHX."),
        ("RapidOCR", "Lõi (bậc dự phòng)", "OCR cục bộ, chỉ dùng khi tờ danh mục không có lớp chữ đọc được.", ocr_note),
        ("diff-pdf", "Đối chứng tự động", "So hình độc lập với lõi: thoát 0 = giống, 1 = khác.",
         f"{have(DIFF_PDF_EXE)} · {diff_pdf_note}"),
        ("pdf-diff", "Đối chứng (cổng kiểm)", "Đếm khối chữ đổi để so bậc độ lớn với lõi.",
         "Chạy ở cổng cong/doi_chung_cong_cu.py, không ghi kết quả vào dữ liệu job."),
        ("pdfcompare", "Đối chứng (cổng kiểm)", "So điểm ảnh bằng PDFBox, xuất PDF sai khác (cần Java).",
         f"{have(PDFCOMPARE_JAR)} · chạy ở cổng đối chứng, không ghi kết quả vào dữ liệu job."),
        ("PDFComp", "Soi tay", "Giao diện Windows đặt hai tờ cạnh nhau cho người rà.",
         f"{have(PDFCOMP_EXE)} · mở thủ công khi cần."),
    )
    tool_rows = "".join(f"<tr><th scope='row'>{_e(a)}</th><td>{_e(b)}</td><td>{_e(d)}</td><td>{_e(e2)}</td></tr>"
                        for a, b, d, e2 in tools)
    limits = []
    if params.get("dpi") is not None:
        limits.append(f'So hình ở <b>{_n(params["dpi"])} dpi</b>: nét mảnh hoặc dịch chuyển rất nhỏ có thể không hiện; '
                      "“vùng tuyến / thiết bị đổi” là khung bao cụm nét hệ khác nhau, không phải đối tượng CAD; chỉ đổi màu hay độ đậm nét thì không tính.")
    if params.get("body_change_pct_min") is not None:
        limits.append(f'Một cặp chỉ được xếp “không đổi nội dung” khi không có chữ vùng vẽ nào đổi và phần mực đổi trong vùng vẽ '
                      f'dưới <b>{_n(params["body_change_pct_min"], 2)} %</b>.')
    limits += [
        f'Tờ in hỏng ({_n(k["n_plot"])} tờ) chỉ so được <b>nội dung chữ</b>, không theo vị trí và không so hình.',
        "Chuyển trục (trên sơ đồ và giữa hai mặt bằng kề tầng) là <b>ứng viên cần rà</b>: suy từ toạ độ nhãn, chưa đọc nét ống.",
        "Từ điển dự án là ứng viên: mã in hoa ngắn + dòng chữ cùng hàng bên phải trên tờ ký hiệu / ghi chú.",
        ("Loại phòng chỉ đếm trên mặt bằng khu " + ", ".join(c["room_zones"]) + "." if c["room_zones"] else
         "Loại phòng chỉ đếm trên mặt bằng của khu có phòng khai trong hồ sơ cấu hình."),
        "Hệ thống theo bộ môn chỉ cộng nhãn trên các cặp đã ghép; tờ mới và tờ bị bỏ không nằm trong phép cộng đó.",
        "Sơ đồ nguyên lý và ghi chú chỉ cho ngữ cảnh, không tự làm tăng số lượng thiết bị.",
        "“Ngoài phạm vi” xét theo khu trong số hiệu: tờ cũ thuộc khu không xuất hiện ở bộ mới thì không coi là bị bỏ.",
        "Danh sách chữ đổi của một cặp có thể bị cắt bớt khi quá dài — ngăn chi tiết ghi rõ “hiện k / n”.",
        "Liên kết “gốc cũ / gốc mới” trỏ thẳng tới thư mục nguồn trên máy lập báo cáo; chuyển máy thì chỉ còn PDF tô sai khác trong thư mục job.",
    ]
    if c["fallbacks"]:
        limits.append("analysis.json của lần chạy này thiếu khoá <code>" + "</code>, <code>".join(c["fallbacks"]) +
                      "</code> — báo cáo đã tính lại các danh sách đó từ file kiểm kê theo đúng công thức của tầng phân tích.")
    return f"""
<section id="phuong-phap">{_head(9)}
  <p class="lead reveal">Sáu bước, mỗi bước để lại một file trong thư mục job nên chạy lại được từng bước. Số dưới mỗi ô là
    khối lượng thật của lần chạy này. Bộ so của lõi không tự chấm mình: các công cụ ngoài là đối chứng độc lập.</p>
  <div class="flow-wrap reveal">{"".join(svg)}</div>
  <h3 class="reveal">Công cụ</h3>
  <div class="table-wrap reveal"><table class="plain wraptext"><thead><tr><th>Công cụ</th><th>Vai trò</th><th>Dùng để</th>
    <th>Trong lần chạy này</th></tr></thead><tbody>{tool_rows}</tbody></table></div>
  <h3 class="reveal">Giới hạn cần biết khi đọc số</h3>
  <ul class="limits reveal">{"".join(f"<li>{x}</li>" for x in limits)}</ul>
</section>"""


# ------------------------------------------------------------------ CSS

CSS = r"""
:root{
  --paper:#F7FAFD; --bg:#FFFFFF; --ink:#0A2540; --muted:#5C6795; --accent:#0B4FD9;
  --sub1:#5B9BF5; --sub2:#9D9BF5; --tag-bg:#96E072; --tag-ink:#134611; --bad:#D00000; --good:#3E8914;
  --line:rgba(10,37,64,.14); --line-soft:rgba(10,37,64,.08);
  --accent-soft:rgba(11,79,217,.08); --bad-soft:rgba(208,0,0,.07); --good-soft:rgba(62,137,20,.10);
  --sub2-soft:rgba(157,155,245,.18); --muted-soft:rgba(92,103,149,.12);
  --shadow:0 1px 2px rgba(10,37,64,.06),0 10px 28px rgba(10,37,64,.07);
  --font:"Segoe UI",Arial,sans-serif; --mono:Consolas,"Cascadia Mono","Courier New",monospace;
}
*{box-sizing:border-box}
html{scroll-behavior:smooth;scroll-padding-top:64px}
body{margin:0;background:#FFFFFF;color:var(--ink);font:14px/1.55 var(--font);-webkit-text-size-adjust:100%}
code{font-family:var(--mono);font-size:.92em;background:var(--paper);border:1px solid var(--line-soft);border-radius:4px;padding:0 4px}
a{color:var(--accent)}
b{font-weight:650}
:focus-visible{outline:2px solid var(--accent);outline-offset:2px;border-radius:4px}
.topnav{position:sticky;top:0;z-index:20;background:rgba(255,255,255,.94);backdrop-filter:blur(8px);border-bottom:1px solid var(--line)}
.topnav-in{max-width:1680px;margin:0 auto;padding:0 28px;display:flex;align-items:center;gap:14px;height:52px}
.brand{font-weight:700;letter-spacing:.04em;white-space:nowrap;color:var(--ink)}
.brand i{font-style:normal;color:var(--accent)}
.navlinks{display:flex;gap:2px;overflow-x:auto;scrollbar-width:thin;flex:1}
.navlinks a{white-space:nowrap;text-decoration:none;color:var(--muted);padding:6px 7px;border-radius:8px;font-size:12.5px}
.navlinks a:hover{background:var(--paper);color:var(--ink)}
.navlinks a.on{background:var(--accent-soft);color:var(--accent);font-weight:600}
.navlinks a span{font-variant-numeric:tabular-nums;opacity:.7;margin-right:4px}
main{max-width:1680px;margin:0 auto;padding:0 28px 96px}
section{padding:56px 0 8px;border-top:1px solid var(--line-soft)}
section.hero{border-top:0;padding-top:44px}
.eyebrow{font-size:12px;letter-spacing:.14em;text-transform:uppercase;color:var(--accent);font-weight:650}
h1{font-size:clamp(30px,4.2vw,52px);line-height:1.08;margin:10px 0 22px;letter-spacing:-.02em;font-weight:700;text-wrap:balance}
.sec-head{display:flex;align-items:baseline;gap:14px;margin-bottom:6px}
.sec-num{font:700 13px/1 var(--mono);color:var(--accent);background:var(--accent-soft);border-radius:6px;padding:5px 7px}
h2{font-size:26px;line-height:1.2;margin:0;letter-spacing:-.01em}
h3{font-size:16px;margin:26px 0 10px}
.lead{max-width:92ch;color:var(--muted);margin:6px 0 20px;font-size:15px}
.lead b{color:var(--ink)}
.meta{color:var(--muted);margin:14px 0 26px}
.sets{display:flex;align-items:stretch;gap:14px;flex-wrap:wrap}
.set{flex:1 1 320px;background:var(--paper);border:1px solid var(--line);border-radius:14px;padding:14px 18px;display:flex;flex-direction:column;gap:3px;min-width:0}
.set-new{border-color:var(--accent);box-shadow:inset 4px 0 0 var(--accent)}
.set-tag{font-size:11px;letter-spacing:.12em;text-transform:uppercase;color:var(--muted);font-weight:650}
.set-name{font-size:19px;font-weight:650;overflow-wrap:anywhere}
.set-path{font:12px var(--mono);color:var(--muted);overflow-wrap:anywhere}
.set-arrow{align-self:center;font-size:26px;color:var(--accent)}
.kpis{display:grid;grid-template-columns:repeat(auto-fill,minmax(210px,1fr));gap:14px}
.kpi{background:#FFFFFF;border:1px solid var(--line);border-radius:14px;padding:16px 18px 14px;box-shadow:var(--shadow);border-top:3px solid var(--muted-soft);min-width:0}
.kpi[data-tone=accent]{border-top-color:var(--accent)}
.kpi[data-tone=good]{border-top-color:var(--good)}
.kpi[data-tone=bad]{border-top-color:var(--bad)}
.kpi-wide{grid-column:span 2}
.kpi-label{color:var(--muted);font-size:13px}
.kpi-val{font-size:40px;font-weight:700;line-height:1.15;letter-spacing:-.02em;font-variant-numeric:tabular-nums}
.kpi-sub{color:var(--muted);font-size:12px;margin-top:2px}
.trio{display:flex;gap:22px;flex-wrap:wrap;margin:4px 0 2px}
.trio-item{display:grid;grid-template-columns:auto auto;column-gap:7px;align-items:center}
.trio-lab{font-size:12px;font-weight:650;letter-spacing:.06em;color:var(--muted)}
.trio-val{grid-column:1/-1;font-size:32px;font-weight:700;line-height:1.15;font-variant-numeric:tabular-nums}
.sw{display:inline-block;width:10px;height:10px;border-radius:3px;margin-right:6px;vertical-align:baseline;flex:none;background:var(--muted)}
.sw.chg{background:var(--accent)} .sw.add{background:var(--good)} .sw.rem{background:var(--bad)} .sw.geo{background:var(--sub2)}
.sw.st-bo{background:repeating-linear-gradient(45deg,#D00000 0 3px,rgba(255,255,255,.65) 3px 4.5px),#D00000 !important}
.alerts{list-style:none;margin:0;padding:0;display:grid;gap:8px}
.alert{display:grid;grid-template-columns:118px 76px 1fr auto;gap:14px;align-items:center;background:#FFFFFF;border:1px solid var(--line);border-left:4px solid var(--muted);border-radius:12px;padding:10px 14px}
.alert.sev1{border-left-color:var(--bad);background:linear-gradient(90deg,var(--bad-soft),rgba(255,255,255,0) 42%)}
.alert.sev2{border-left-color:var(--accent);background:linear-gradient(90deg,var(--accent-soft),rgba(255,255,255,0) 42%)}
.alert-sev{font-size:11px;letter-spacing:.1em;text-transform:uppercase;font-weight:700;color:var(--muted)}
.sev1 .alert-sev{color:var(--bad)} .sev2 .alert-sev{color:var(--accent)}
.alert-n{font-size:26px;font-weight:700;text-align:right;font-variant-numeric:tabular-nums;line-height:1}
.alert-text{font-size:14.5px}
.alert-keys{grid-column:3/-1;display:flex;flex-wrap:wrap;gap:4px 5px;align-items:center;margin-top:-2px}
.kchip-label{font-size:11.5px;color:var(--muted);margin-right:3px}
.kchip{font:600 11.5px/1.5 var(--mono);color:var(--accent);background:#FFFFFF;border:1px solid var(--line);border-radius:6px;padding:0 6px;cursor:pointer;white-space:nowrap}
.kchip:hover{border-color:var(--accent);background:var(--accent-soft)}
.kchip.off{color:var(--muted);border-style:dashed;cursor:default}
.kchip i{font:600 9.5px var(--font);font-style:normal;color:var(--muted);margin-left:4px;text-transform:uppercase;letter-spacing:.04em}
.kchip-rest{display:contents}
.kchip-rest[hidden]{display:none}
.kchip-more{font:600 11.5px/1.5 var(--font);color:#FFFFFF;background:var(--accent);border:1px solid var(--accent);border-radius:6px;padding:0 8px;cursor:pointer}
.kchip-more:hover{background:var(--ink);border-color:var(--ink)}
.hl-legend{border:1px solid var(--line);border-left:4px solid var(--accent);border-radius:12px;background:var(--paper);padding:10px 16px;margin:0 0 14px;max-width:1180px}
.hl-legend p{margin:2px 0}
.hl-legend ul{list-style:none;display:flex;flex-wrap:wrap;gap:6px 22px;margin:6px 0;padding:0}
.lg{display:inline-block;width:26px;height:14px;border-radius:3px;margin-right:7px;vertical-align:-2px;background:#FFFFFF;border:2px solid var(--muted)}
.lg.add{border-color:var(--good)} .lg.chg{border-color:var(--accent)}
.lg.rem{border-color:var(--bad);border-style:dashed} .lg.geo{border-color:var(--sub2);border-style:dashed}
.verdict{display:grid;gap:10px;margin:10px 0 16px}
.vd-row{display:grid;grid-template-columns:230px 1fr;gap:18px;align-items:center;background:#FFFFFF;border:1px solid var(--line);border-left:4px solid var(--accent);border-radius:12px;padding:12px 18px;box-shadow:var(--shadow)}
.vd-num{display:flex;flex-direction:column;gap:2px}
.vd-pair{display:flex;align-items:baseline;gap:10px;font-variant-numeric:tabular-nums}
.vd-pair b{font-size:38px;font-weight:700;line-height:1.05;letter-spacing:-.02em}
.vd-pair i{font-style:normal;font-size:22px;color:var(--accent)}
.vd-num small{font-size:12px;color:var(--muted)}
.vd-row p{margin:0;font-size:17px;line-height:1.45;font-weight:500;max-width:120ch}
.rtag{display:inline-block;font:700 10.5px/1.6 var(--font);letter-spacing:.05em;border-radius:5px;padding:0 6px;margin-right:6px;white-space:nowrap}
.rtag.add{background:var(--tag-bg);color:var(--tag-ink)} .rtag.rem{background:var(--bad);color:#FFFFFF}
.rtag.rev{background:var(--accent-soft);color:var(--accent);border:1px solid var(--accent)} .rtag.off{background:var(--muted-soft);color:var(--muted)}
table.rooms td.wrap{min-width:160px;max-width:380px}
table.rooms tr.fam-head th,table.rooms tr.fam-head td{background:var(--paper);border-top:1px solid var(--line);font-weight:700}
table.rooms tr.row-bad td,table.rooms tr.row-bad th{background:var(--bad-soft)}
table.rooms td.cell-bad{background:var(--bad-soft);color:var(--bad);font-weight:700}
table.rooms tfoot td.zero,table.rooms td.zero{opacity:.6}
table.matrix th,table.matrix td{padding:5px 6px}
table.matrix thead th.fam{text-align:center;border-left:1px solid var(--line);color:var(--ink)}
table.matrix th.code{font:650 11.5px var(--mono);color:var(--ink)}
table.matrix .famstart{border-left:1px solid var(--line)}
table.matrix tbody th{position:sticky;left:0;background:#FFFFFF;box-shadow:1px 0 0 var(--line-soft)}
table.matrix td .kchip{font-size:11px}
.btn{font:600 13px var(--font);color:var(--accent);background:#FFFFFF;border:1px solid var(--line);border-radius:8px;padding:6px 12px;cursor:pointer;white-space:nowrap}
.btn:hover{border-color:var(--accent);background:var(--accent-soft)}
.btn.primary{background:var(--accent);border-color:var(--accent);color:#FFFFFF}
.btn.primary:hover{background:var(--ink);border-color:var(--ink)}
.btn.jump::after{content:" →"}
a.btn{text-decoration:none;display:inline-block}
.two-col{display:grid;grid-template-columns:minmax(0,1.15fr) minmax(0,1fr);gap:22px;align-items:start}
.chart-card{margin:0;background:#FFFFFF;border:1px solid var(--line);border-radius:14px;padding:16px 18px;box-shadow:var(--shadow);position:relative}
.chart-card figcaption{font-weight:650;margin-bottom:8px}
.chart-card svg{width:100%;height:auto;display:block}
.chart-note{color:var(--muted);font-size:12px;margin:6px 0 0}
.legend{list-style:none;display:flex;flex-wrap:wrap;gap:6px 16px;margin:0 0 8px;padding:0;font-size:13px;color:var(--ink)}
.legend b{color:var(--muted);font-weight:600;margin-left:2px}
#scope-chart .grid{stroke:var(--line-soft);stroke-width:1}
#scope-chart .axis{stroke:var(--line);stroke-width:1}
#scope-chart .tick{font:11px var(--font);fill:var(--muted)}
#scope-chart .glabel{font:600 12px var(--font);fill:var(--ink)}
#scope-chart .cap{font:600 11px var(--font);fill:var(--ink)}
#scope-chart .hit{fill:transparent;cursor:default}
#scope-chart .hit:hover{fill:rgba(10,37,64,.05)}
.tip{position:fixed;z-index:60;pointer-events:none;background:var(--ink);color:#FFFFFF;font-size:12px;padding:5px 9px;border-radius:6px;white-space:nowrap}
.defs{display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:10px 22px;margin:22px 0 0}
.def dt{font-weight:650}
.def dd{margin:2px 0 0;color:var(--muted);font-size:13px}
.def-n{color:var(--muted);font-weight:600;margin-left:4px}
.def.zero{opacity:.62}
.table-wrap{overflow-x:auto;border:1px solid var(--line);border-radius:12px;background:#FFFFFF}
table{border-collapse:collapse;width:100%;font-size:13px}
th,td{padding:7px 10px;text-align:left;border-bottom:1px solid var(--line-soft);vertical-align:top;white-space:nowrap}
thead th{background:var(--paper);color:var(--muted);font-weight:650;font-size:12px;border-bottom:1px solid var(--line);position:sticky;top:0;z-index:1}
tbody tr:last-child td,tbody tr:last-child th{border-bottom:0}
tfoot td,tfoot th{background:var(--paper);border-top:1px solid var(--line);border-bottom:0}
td.num,th.num{text-align:right;font-variant-numeric:tabular-nums}
td.zero,.muted{color:var(--muted)}
td.zero{opacity:.55}
td.total{font-weight:700}
td.changed{font-weight:700;color:var(--accent)}
td.wrap,table.wraptext td{white-space:normal;min-width:220px;max-width:520px;overflow-wrap:anywhere}
td.mono{font-family:var(--mono);font-size:12.5px}
td.strong{font-weight:650}
table.plain tbody th{font-weight:600}
.cell-jump{font:inherit;font-weight:650;color:var(--accent);background:none;border:0;border-bottom:1px dashed rgba(11,79,217,.45);padding:0;cursor:pointer;font-variant-numeric:tabular-nums}
.cell-jump:hover{color:var(--ink);border-bottom-color:var(--ink)}
.cell-jump.add{color:var(--good);border-bottom-color:rgba(62,137,20,.5)}
.cell-jump.rem{color:var(--bad);border-bottom-color:rgba(208,0,0,.45)}
/* datagrid */
.dg{border:1px solid var(--line);border-radius:14px;background:#FFFFFF;box-shadow:var(--shadow);overflow:hidden}
.dg-bar{display:flex;flex-wrap:wrap;gap:8px;align-items:center;padding:10px 12px;border-bottom:1px solid var(--line);background:var(--paper)}
.dg-bar input[type=search],.dg-bar select{font:13px var(--font);color:var(--ink);background:#FFFFFF;border:1px solid var(--line);border-radius:8px;padding:6px 9px;height:32px;max-width:230px}
.dg-bar input[type=search]{width:230px}
.dg-count{margin-left:auto;color:var(--muted);font-size:12.5px;font-variant-numeric:tabular-nums}
.dg-count b{color:var(--ink)}
/* bảng dài: khung cuộn cao vừa màn hình để thanh cuộn ngang luôn nằm trong tầm nhìn, dòng tiêu đề đứng yên khi cuộn */
.dg-scroll{overflow:auto;max-height:calc(100vh - 170px);scrollbar-gutter:stable}
.dg thead th{position:sticky;top:0;z-index:2;background:var(--paper);box-shadow:0 1px 0 var(--line)}
.dg table thead th{padding:0}
.dg-sort{all:unset;box-sizing:border-box;display:flex;align-items:center;gap:4px;width:100%;padding:8px 8px;cursor:pointer;font:650 12px/1.25 var(--font);color:var(--muted);white-space:normal}
.dg th{min-width:54px;vertical-align:bottom}
.dg td{padding:7px 8px}
.dg td:first-child,.dg thead th:first-child{position:sticky;left:0;z-index:1;background:#FFFFFF;box-shadow:1px 0 0 var(--line-soft)}
.dg thead th:first-child{background:var(--paper);z-index:3}
.dg tbody tr:hover td:first-child{background:var(--paper)}
.dg tbody tr.sel td:first-child{background:linear-gradient(var(--accent-soft),var(--accent-soft)),#FFFFFF}
.dg td.wrap{min-width:230px;max-width:340px}
.dg td.wrapsm{white-space:normal;min-width:112px;max-width:180px}
.dg td.links{white-space:normal;min-width:150px;max-width:210px;line-height:1.7}
.dg td.links a{display:inline-block;margin-right:8px;white-space:nowrap}
.dg-sort:hover{color:var(--ink)}
th.num .dg-sort{justify-content:flex-end}
.dg-sort .arrow{font-size:10px;opacity:.35}
th[aria-sort=ascending] .dg-sort,th[aria-sort=descending] .dg-sort{color:var(--accent)}
th[aria-sort=ascending] .arrow,th[aria-sort=descending] .arrow{opacity:1}
.dg-nosort{display:block;padding:8px 8px;line-height:1.25;white-space:normal}
.dg tbody tr.click{cursor:pointer}
.dg tbody tr:hover{background:var(--paper)}
.dg tbody tr.sel{background:var(--accent-soft)}
.dg-empty{padding:26px;text-align:center;color:var(--muted)}
.dg-foot{display:flex;gap:8px;align-items:center;justify-content:flex-end;padding:8px 12px;border-top:1px solid var(--line);background:var(--paper);font-size:12.5px;color:var(--muted)}
.dg-foot .btn{padding:4px 10px}
.dg-foot .btn[disabled]{opacity:.4;cursor:default}
.badge{display:inline-flex;align-items:center;gap:6px;font-size:12px;font-weight:600;border-radius:999px;padding:2px 9px 2px 7px;background:var(--muted-soft);color:var(--ink);white-space:nowrap}
.badge i{width:8px;height:8px;border-radius:50%;background:var(--muted);flex:none}
.chip{display:inline-block;white-space:nowrap;margin-bottom:2px;font-size:11.5px;border:1px solid var(--line);border-radius:6px;padding:0 6px;margin-right:4px;color:var(--ink);background:#FFFFFF}
.chip.on{background:var(--tag-bg);border-color:var(--tag-bg);color:var(--tag-ink);font-weight:600}
.v-chg,.v-add,.v-rem,.v-geo{font-weight:700}
.v-chg{color:var(--accent)} .v-add{color:var(--good)} .v-rem{color:var(--bad)}
.links a{margin-right:10px;font-weight:600;text-decoration:none}
.links a:hover{text-decoration:underline}
/* tabs */
.tabbar{display:flex;flex-wrap:wrap;gap:4px;border-bottom:1px solid var(--line);margin-bottom:14px}
.tabbar button{font:600 13px var(--font);color:var(--muted);background:none;border:0;border-bottom:2px solid transparent;padding:8px 12px;cursor:pointer;margin-bottom:-1px}
.tabbar button:hover{color:var(--ink)}
.tabbar button[aria-selected=true]{color:var(--accent);border-bottom-color:var(--accent)}
.tabbar .cnt{font-weight:600;font-size:11.5px;background:var(--muted-soft);border-radius:999px;padding:0 7px;margin-left:6px;color:var(--ink)}
.tabs.js .tab-title{display:none}
.tab-panel{margin-bottom:22px}
.tab-lead{color:var(--muted);margin:0 0 10px;max-width:92ch}
.expand{margin-top:12px;border:1px solid var(--line);border-radius:12px;background:#FFFFFF}
.expand>summary{cursor:pointer;padding:10px 14px;font-weight:600;color:var(--accent)}
.expand[open]>summary{border-bottom:1px solid var(--line)}
.expand .grid-host{padding:12px}
.expand .dg{box-shadow:none}
.empty-note{color:var(--muted);margin:12px 2px}
.facts{display:flex;flex-wrap:wrap;gap:10px;margin:0 0 16px}
.fact{background:var(--paper);border:1px solid var(--line);border-radius:10px;padding:8px 14px;display:flex;flex-direction:column}
.fact-v{font-size:20px;font-weight:700;font-variant-numeric:tabular-nums}
.fact-l{font-size:12px;color:var(--muted)}
.flow-wrap{overflow-x:auto;border:1px solid var(--line);border-radius:14px;padding:10px 16px;background:var(--paper)}
#flow{min-width:900px;width:100%;height:auto;display:block}
#flow rect{fill:#FFFFFF;stroke:var(--line);stroke-width:1.2}
#flow .flow-arrow{stroke:var(--muted);stroke-width:1.5}
#flow .flow-i{font:700 12px var(--mono);fill:var(--accent)}
#flow .flow-name{font:700 15px var(--font);fill:var(--ink)}
#flow .flow-count{font:600 12px var(--font);fill:var(--ink)}
#flow .flow-art{font:11px var(--mono);fill:var(--muted)}
.limits{max-width:100ch;padding-left:20px;margin:0}
.limits li{margin:6px 0}
.note-candidate{display:inline-block;font-size:12px;font-weight:700;letter-spacing:.06em;text-transform:uppercase;color:var(--accent);background:var(--accent-soft);border-radius:6px;padding:2px 8px;margin-right:6px}
/* ngăn chi tiết */
#scrim{position:fixed;inset:0;background:rgba(10,37,64,.28);z-index:40}
#drawer{position:fixed;top:0;right:0;bottom:0;width:min(720px,100vw);background:#FFFFFF;z-index:50;box-shadow:-12px 0 40px rgba(10,37,64,.18);display:flex;flex-direction:column;border-left:1px solid var(--line)}
#drawer[hidden],#scrim[hidden]{display:none}
#drawer:focus{outline:none}
.dw-head{display:flex;gap:12px;align-items:flex-start;justify-content:space-between;padding:16px 20px 12px;border-bottom:1px solid var(--line);background:var(--paper)}
.dw-key{font:700 20px var(--mono)}
.dw-title{margin:4px 0 6px;font-size:14px;overflow-wrap:anywhere}
.dw-tags{display:flex;flex-wrap:wrap;gap:6px;align-items:center;font-size:12.5px;color:var(--muted)}
.dw-body{overflow-y:auto;padding:16px 20px 40px;flex:1}
.dw-body h4{margin:20px 0 8px;font-size:13px;letter-spacing:.06em;text-transform:uppercase;color:var(--muted)}
.dw-links{display:flex;flex-wrap:wrap;gap:8px;margin-bottom:12px}
.dw-links a{text-decoration:none}
.thumb{display:block;border:1px solid var(--line);border-radius:10px;overflow:hidden;background:var(--paper)}
.thumb img{display:block;width:100%;height:auto}
.thumb-legend{display:flex;flex-wrap:wrap;gap:4px 14px;font-size:12px;color:var(--muted);margin:6px 0 0}
.dw-nums{display:grid;grid-template-columns:repeat(auto-fit,minmax(104px,1fr));gap:8px;margin-top:12px}
.dw-num{border:1px solid var(--line);border-radius:10px;padding:8px 10px;background:#FFFFFF}
.dw-num b{display:block;font-size:20px;font-variant-numeric:tabular-nums}
.dw-num span{font-size:11.5px;color:var(--muted)}
.cmp td,.cmp th{white-space:normal;overflow-wrap:anywhere}
.cmp td.diff{background:var(--accent-soft);font-weight:600}
.dw-msg{color:var(--muted);padding:12px 0}
.dw-msg.err{color:var(--bad)}
.dw-body .dg{box-shadow:none}
.dw-body .dg-bar input[type=search]{width:170px}
.trunc{font-size:12.5px;color:var(--muted);margin:0 0 8px}
noscript p{background:var(--bad-soft);border:1px solid var(--bad);border-radius:10px;padding:10px 14px;margin:16px 0}
@media (max-width:980px){.two-col{grid-template-columns:1fr}.alert{grid-template-columns:auto auto 1fr}.alert .btn,.alert-keys{grid-column:1/-1;justify-self:start}.vd-row{grid-template-columns:1fr}.kpi-wide{grid-column:auto}main,.topnav-in{padding-left:16px;padding-right:16px}}
@media (prefers-reduced-motion:reduce){html{scroll-behavior:auto}*{transition:none !important;animation:none !important}}
@media print{.dg-scroll{max-height:none;overflow:visible}.dg thead th{position:static}.topnav,#drawer,#scrim,.dg-bar .btn,.dg-foot{display:none !important}section{break-inside:auto}}
"""

# ------------------------------------------------------------------ JS (thuần, không phụ thuộc ngoài trừ GSAP cho hoạt ảnh)

JS = r"""
(function () {
  'use strict';
  window.addEventListener('error', function (ev) {
    document.documentElement.setAttribute('data-js-error', String(ev.message || ev.error || 'lỗi'));
  });

  var D = JSON.parse(document.getElementById('lp-data').textContent);
  var L = D.labels;
  var PAGE = D.page_size;
  var PT2MM = 25.4 / 72;
  var reduceMotion = !!(window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches);
  var collator = new Intl.Collator('vi', {numeric: true, sensitivity: 'base'});
  var fmtCache = {};

  // ---------- tiện ích ----------
  function isEmpty(v) { return v === null || v === undefined || v === ''; }
  function fnum(v, digits) {
    if (isEmpty(v) || typeof v !== 'number' || !isFinite(v)) return isEmpty(v) ? '' : String(v);
    var d = digits || 0;
    if (!fmtCache[d]) fmtCache[d] = new Intl.NumberFormat('vi-VN', {minimumFractionDigits: d, maximumFractionDigits: d});
    return fmtCache[d].format(v);
  }
  function fold(s) {
    return String(s).toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/đ/g, 'd');
  }
  function el(tag, attrs, kids) {
    var n = document.createElement(tag), k, v;
    if (attrs) {
      for (k in attrs) {
        if (!Object.prototype.hasOwnProperty.call(attrs, k)) continue;
        v = attrs[k];
        if (v === null || v === undefined || v === false) continue;
        if (k === 'class') n.className = v;
        else if (k === 'text') n.textContent = v;
        else if (k.slice(0, 2) === 'on') n.addEventListener(k.slice(2), v);
        else n.setAttribute(k, v === true ? '' : String(v));
      }
    }
    if (kids !== null && kids !== undefined) {
      (Array.isArray(kids) ? kids : [kids]).forEach(function (c) {
        if (c === null || c === undefined || c === false) return;
        n.appendChild(typeof c === 'object' ? c : document.createTextNode(String(c)));
      });
    }
    return n;
  }
  function encPath(rel) { return String(rel).split(/[\\/]+/).map(encodeURIComponent).join('/'); }
  function fileUrl(side, rel) {
    var cut = /(?:^|[\\/])(tach-trang[\\/].*)$/.exec(rel || '');       // PDF gộp: trang đã tách nằm trong thư mục kết quả
    if (cut) return encPath(cut[1]);
    var root = side === 'old' ? D.meta.old_uri : D.meta.new_uri;
    if (!root || !rel) return '';
    return root.replace(/\/+$/, '') + '/' + encPath(rel);
  }
  function link(href, text, title) {
    return el('a', {href: href, target: '_blank', rel: 'noopener', title: title || null, text: text});
  }
  function dmy(iso) {
    var m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso || '');
    return m ? m[3] + '/' + m[2] + '/' + m[1] : '';
  }
  function posText(box) {
    if (!box || box.length < 4) return '';
    return 'x ' + fnum(Math.round((box[0] + box[2]) / 2 * PT2MM)) + ' · y ' + fnum(Math.round((box[1] + box[3]) / 2 * PT2MM));
  }
  function relLabel(r) { return L.release[r] || r || ''; }
  function yesNo(v) { return v ? 'Có' : 'Không'; }

  // ---------- DataGrid dùng chung ----------
  // cột: {key, label, type:'text'|'num'|'date', digits, get(row), text(row, v), render(row, td, text),
  //       filter:true, hidden, nosort, nosearch, nocsv, csv(row), cls, sw, title}
  function DataGrid(host, cfg) {
    // cột có hidden:true không vẽ ra bảng nhưng vẫn tham gia tìm kiếm và xuất CSV
    this.host = host; this.cfg = cfg; this.all = cfg.columns; this.rows = cfg.rows || [];
    this.cols = this.all.filter(function (c) { return !c.hidden; });
    this.byKey = {};
    var self = this;
    this.all.forEach(function (c) { self.byKey[c.key] = c; });
    this.state = {sort: cfg.sort ? cfg.sort.key : null, dir: cfg.sort ? cfg.sort.dir : 1, q: '', filters: {}, page: 0};
    this.index = null; this.view = []; this.selects = {};
    this.build(); this.apply();
  }
  DataGrid.prototype.val = function (c, row) { return c.get ? c.get(row) : row[c.key]; };
  DataGrid.prototype.txt = function (c, row) {
    var v = this.val(c, row);
    if (c.text) return c.text(row, v);
    if (isEmpty(v)) return '';
    if (c.type === 'num') return fnum(v, c.digits);
    return String(v);
  };
  DataGrid.prototype.build = function () {
    var self = this, cfg = this.cfg;
    this.root = el('div', {class: 'dg'});
    var bar = el('div', {class: 'dg-bar'});
    this.search = el('input', {type: 'search', placeholder: 'Tìm trong bảng…', 'aria-label': 'Tìm trong bảng ' + (cfg.name || ''),
      title: 'Không phân biệt dấu và hoa thường. Nhiều từ = phải cùng có mặt; đặt trong nháy kép để tìm nguyên cụm.',
      oninput: function () { self.state.q = self.search.value; self.state.page = 0; self.apply(); }});
    bar.appendChild(this.search);
    this.cols.forEach(function (c) {
      if (!c.filter) return;
      var counts = {};
      self.rows.forEach(function (r) { var t = self.txt(c, r); counts[t] = (counts[t] || 0) + 1; });
      var sel = el('select', {'aria-label': 'Lọc theo ' + c.label, onchange: function () {
        self.state.filters[c.key] = sel.value; self.state.page = 0; self.apply();
      }});
      sel.appendChild(el('option', {value: '', text: c.label + ': tất cả'}));
      Object.keys(counts).sort(collator.compare).forEach(function (t) {
        sel.appendChild(el('option', {value: 'v:' + t, text: (t === '' ? '(trống)' : t) + ' (' + fnum(counts[t]) + ')'}));
      });
      self.selects[c.key] = sel;
      bar.appendChild(sel);
    });
    this.count = el('span', {class: 'dg-count', 'aria-live': 'polite'});
    bar.appendChild(this.count);
    bar.appendChild(el('button', {type: 'button', class: 'btn', text: 'Xoá lọc', onclick: function () { self.setState({}); }}));
    bar.appendChild(el('button', {type: 'button', class: 'btn', text: 'Xuất CSV', title: 'Xuất các dòng đang lọc (UTF-8 có BOM)',
      onclick: function () { self.exportCsv(); }}));
    this.root.appendChild(bar);

    var table = el('table');
    this.thead = el('tr');
    this.cols.forEach(function (c) {
      var th = el('th', {scope: 'col', class: c.type === 'num' ? 'num' : null, title: c.title || null});
      var inner = [c.sw ? el('span', {class: 'sw ' + c.sw}) : null, c.label];
      if (c.nosort) th.appendChild(el('span', {class: 'dg-nosort'}, inner));
      else {
        inner.push(el('span', {class: 'arrow', 'aria-hidden': 'true', text: '↕'}));
        th.appendChild(el('button', {type: 'button', class: 'dg-sort', onclick: function () {
          if (self.state.sort === c.key) {
            if (self.state.dir === 1) self.state.dir = -1; else { self.state.sort = null; self.state.dir = 1; }
          } else { self.state.sort = c.key; self.state.dir = 1; }
          self.state.page = 0; self.apply();
        }}, inner));
      }
      c._th = th;
      self.thead.appendChild(th);
    });
    this.tbody = el('tbody');
    table.appendChild(el('thead', null, this.thead));
    table.appendChild(this.tbody);
    this.root.appendChild(el('div', {class: 'dg-scroll'}, table));
    this.empty = el('div', {class: 'dg-empty', hidden: true});
    this.root.appendChild(this.empty);
    this.foot = el('div', {class: 'dg-foot'});
    this.root.appendChild(this.foot);
    this.host.textContent = '';
    this.host.appendChild(this.root);
  };
  DataGrid.prototype.setState = function (s) {
    var self = this;
    s = s || {};
    this.state.q = s.q || ''; this.search.value = this.state.q;
    this.state.filters = {};
    Object.keys(this.selects).forEach(function (k) {
      var want = s.filters && !isEmpty(s.filters[k]) ? 'v:' + s.filters[k] : '';
      var sel = self.selects[k];
      sel.value = want;
      if (sel.value !== want) sel.value = '';           // giá trị không có trong bảng -> bỏ lọc cột đó
      self.state.filters[k] = sel.value;
    });
    this.state.page = 0;
    this.apply();
  };
  DataGrid.prototype.apply = function () {
    var self = this, st = this.state, rows = this.rows;
    var fk = Object.keys(st.filters).filter(function (k) { return st.filters[k] !== '' && st.filters[k] !== undefined; });
    var terms = [];                                    // các từ rời phải cùng có mặt; "cụm trong nháy kép" tìm nguyên cụm
    fold(st.q).replace(/"([^"]+)"|(\S+)/g, function (m, phrase, word) {
      var t = (phrase || word || '').replace(/^"+|"+$/g, '').trim();
      if (t) terms.push(t);
      return '';
    });
    if (terms.length && !this.index) {
      this.index = rows.map(function (r) {
        return fold(self.all.map(function (c) { return c.nosearch ? '' : self.txt(c, r); }).join(' \u00a6 '));
      });
    }
    var out = [], i, ok, j;
    for (i = 0; i < rows.length; i++) {
      ok = true;
      for (j = 0; j < fk.length && ok; j++) ok = ('v:' + self.txt(self.byKey[fk[j]], rows[i])) === st.filters[fk[j]];
      for (j = 0; j < terms.length && ok; j++) ok = self.index[i].indexOf(terms[j]) >= 0;
      if (ok) out.push(i);
    }
    if (st.sort && this.byKey[st.sort]) {
      var c = this.byKey[st.sort], num = c.type === 'num', raw = num || c.type === 'date';
      var keyOf = function (r) { return raw ? self.val(c, r) : self.txt(c, r); };
      out.sort(function (a, b) {
        var x = keyOf(rows[a]), y = keyOf(rows[b]), ex = isEmpty(x), ey = isEmpty(y);
        if (ex || ey) return ex && ey ? a - b : (ex ? 1 : -1);           // ô trống luôn nằm cuối
        var d = num ? x - y : collator.compare(String(x), String(y));
        return d ? st.dir * d : a - b;
      });
    }
    this.view = out;
    var pages = Math.max(1, Math.ceil(out.length / PAGE));
    if (st.page >= pages) st.page = pages - 1;
    this.draw();
  };
  DataGrid.prototype.draw = function () {
    var self = this, st = this.state, cfg = this.cfg, rows = this.rows, view = this.view;
    this.cols.forEach(function (c) {
      var on = st.sort === c.key;
      if (on) c._th.setAttribute('aria-sort', st.dir === 1 ? 'ascending' : 'descending'); else c._th.removeAttribute('aria-sort');
      var a = c._th.querySelector('.arrow');
      if (a) a.textContent = on ? (st.dir === 1 ? '▲' : '▼') : '↕';
    });
    var start = st.page * PAGE, end = Math.min(view.length, start + PAGE);
    var frag = document.createDocumentFragment();
    view.slice(start, end).forEach(function (ri) {
      var row = rows[ri];
      var tr = el('tr', {class: cfg.onRow ? 'click' : null, tabindex: cfg.onRow ? 0 : null});
      if (cfg.rowId && cfg.rowId(row) === cfg.selected) tr.classList.add('sel');
      self.cols.forEach(function (c) {
        var t = self.txt(c, row);
        var td = el('td', {class: [c.type === 'num' ? 'num' : '', c.cls || ''].join(' ').trim() || null});
        if (c.render) c.render(row, td, t, self.val(c, row));
        else if (t === '') { td.textContent = '—'; td.classList.add('muted'); }
        else td.textContent = t;
        tr.appendChild(td);
      });
      if (cfg.onRow) {
        tr.addEventListener('click', function (ev) {
          if (ev.target.closest('a,button,summary,input,select')) return;
          cfg.onRow(row);
        });
        tr.addEventListener('keydown', function (ev) {
          if (ev.key === 'Enter' && ev.target === tr) cfg.onRow(row);
        });
      }
      frag.appendChild(tr);
    });
    this.tbody.textContent = '';
    this.tbody.appendChild(frag);
    this.empty.hidden = view.length > 0;
    this.empty.textContent = rows.length ? 'Không có dòng nào khớp bộ lọc.' : (cfg.emptyText || 'Không có dòng nào.');
    this.count.textContent = '';
    this.count.appendChild(document.createTextNode(view.length ? 'Hiện ' + fnum(start + 1) + '–' + fnum(end) + ' / ' : 'Hiện 0 / '));
    this.count.appendChild(el('b', {text: fnum(view.length)}));
    this.count.appendChild(document.createTextNode(' dòng' + (view.length !== rows.length ? ' đang lọc · tổng ' + fnum(rows.length) : '')));
    var pages = Math.max(1, Math.ceil(view.length / PAGE));
    this.foot.textContent = '';
    this.foot.hidden = pages <= 1;
    var go = function (p) { return function () { st.page = p; self.draw(); }; };
    this.foot.appendChild(el('button', {type: 'button', class: 'btn', text: '« Đầu', disabled: st.page === 0, onclick: go(0)}));
    this.foot.appendChild(el('button', {type: 'button', class: 'btn', text: '‹ Trước', disabled: st.page === 0, onclick: go(st.page - 1)}));
    this.foot.appendChild(el('span', {text: 'Trang ' + fnum(st.page + 1) + ' / ' + fnum(pages)}));
    this.foot.appendChild(el('button', {type: 'button', class: 'btn', text: 'Sau ›', disabled: st.page >= pages - 1, onclick: go(st.page + 1)}));
    this.foot.appendChild(el('button', {type: 'button', class: 'btn', text: 'Cuối »', disabled: st.page >= pages - 1, onclick: go(pages - 1)}));
    if (window.__lpRefresh) window.__lpRefresh();
  };
  DataGrid.prototype.csvText = function () {
    var self = this, cols = this.all.filter(function (c) { return !c.nocsv; });
    var q = function (v) { return '"' + String(isEmpty(v) ? '' : v).replace(/"/g, '""') + '"'; };
    var lines = [cols.map(function (c) { return q(c.csvLabel || c.label); }).join(',')];
    this.view.forEach(function (ri) {
      var row = self.rows[ri];
      lines.push(cols.map(function (c) {
        if (c.csv) return q(c.csv(row));
        var v = self.val(c, row);
        return q(c.type === 'num' && !c.text ? v : self.txt(c, row));
      }).join(','));
    });
    return '\uFEFF' + lines.join('\r\n') + '\r\n';
  };
  DataGrid.prototype.exportCsv = function () {
    var blob = new Blob([this.csvText()], {type: 'text/csv;charset=utf-8'});
    var a = el('a', {href: URL.createObjectURL(blob), download: (this.cfg.name || 'bang') + '.csv'});
    document.body.appendChild(a); a.click();
    setTimeout(function () { URL.revokeObjectURL(a.href); a.remove(); }, 500);
  };

  // ---------- Tabs ----------
  // items: [{id, label, count, build(panel)}] — dựng nội dung khi mở lần đầu
  function Tabs(host, items) {
    var self = this;
    this.items = items; this.btn = {}; this.panel = {}; this.built = {};
    var bar = el('div', {class: 'tabbar', role: 'tablist'});
    var wrap = el('div');
    items.forEach(function (it) {
      self.btn[it.id] = el('button', {type: 'button', role: 'tab', 'aria-selected': 'false', onclick: function () { self.show(it.id); }},
        [it.label, isEmpty(it.count) ? null : el('span', {class: 'cnt', text: fnum(it.count)})]);
      bar.appendChild(self.btn[it.id]);
      self.panel[it.id] = it.panel || el('div', {class: 'tab-panel'});
      self.panel[it.id].setAttribute('role', 'tabpanel');
      self.panel[it.id].hidden = true;
      if (!it.panel) wrap.appendChild(self.panel[it.id]);
    });
    host.insertBefore(bar, host.firstChild);
    if (wrap.childNodes.length) host.appendChild(wrap);
    host.classList.add('js');
    if (items.length) this.show(items[0].id);
  }
  Tabs.prototype.show = function (id) {
    var self = this;
    if (!this.panel[id]) return;
    this.items.forEach(function (it) {
      var on = it.id === id;
      self.btn[it.id].setAttribute('aria-selected', on ? 'true' : 'false');
      self.panel[it.id].hidden = !on;
      if (on && !self.built[it.id]) { self.built[it.id] = true; if (it.build) it.build(self.panel[it.id]); }
    });
    this.current = id;
    if (window.__lpRefresh) window.__lpRefresh();
  };

  // ---------- chỉ mục ----------
  var sheetById = {}, idByKey = {}, idByRel = {};
  D.sheets.forEach(function (s) {
    sheetById[s.id] = s;
    if (!(s.key in idByKey)) idByKey[s.key] = s.id;
    if (s.fo) idByRel['old|' + s.fo] = s.id;
    if (s.fn) idByRel['new|' + s.fn] = s.id;
  });
  var grids = {}, tabsets = {};
  window.__lp = {grids: grids, tabsets: tabsets};        // móc kiểm thử / gỡ lỗi từ console

  function badge(status, td) {
    var b = el('span', {class: 'badge'}, [el('i'), L.status[status] || status]);
    var color = L.status_color[status];
    if (color) b.firstChild.style.background = color;
    if (status === 'bo') b.firstChild.className = 'sw st-bo';
    td.appendChild(b);
  }
  function numCell(cls) {
    return function (row, td, t) {
      if (t === '') { td.textContent = '—'; td.classList.add('muted'); return; }
      td.textContent = t;
      if (t !== '0') td.classList.add(cls); else td.classList.add('zero');
    };
  }
  function openByKey(key) { if (key in idByKey) openPair(idByKey[key]); }

  // ---------- 4. Sổ bản vẽ ----------
  function revText(r) { return (isEmpty(r.ro) ? '—' : r.ro) + ' → ' + (isEmpty(r.rn) ? '—' : r.rn); }
  var sheetCols = [
    {key: 'key', label: 'Số hiệu', cls: 'mono strong'},
    {key: 'g', label: 'Nhóm', filter: true},
    {key: 'k', label: 'Loại tờ', filter: true, get: function (r) { return L.kind[r.k] || r.k; }},
    {key: 'lv', label: 'Tầng', cls: 'wrapsm'},
    {key: 'z', label: 'Khu', filter: true},
    {key: 'st', label: 'Trạng thái', filter: true, get: function (r) { return L.status[r.st] || r.st; },
      render: function (r, td) { badge(r.st, td); }},
    {key: 't', label: 'Tên bản vẽ', cls: 'wrap'},
    {key: 'rev', label: 'Phát hành cũ → mới', title: 'Lần phát hành ghi ở đuôi tên tệp', get: revText,
      render: function (r, td, t) { td.textContent = t; if (!isEmpty(r.ro) && !isEmpty(r.rn) && r.ro !== r.rn) td.classList.add('changed'); }},
    {key: 'd', label: 'Ngày nộp mới nhất', type: 'date', title: 'Ngày lớn nhất trong bảng lần nộp của tờ mới (tờ chỉ có ở bộ cũ thì lấy tờ cũ)',
      text: function (r, v) { return dmy(v); }},
    {key: 'c', label: 'SỬA', csvLabel: 'Chữ SỬA (vùng vẽ)', type: 'num', sw: 'chg', title: 'Số chữ sửa giá trị trong vùng vẽ', render: numCell('v-chg')},
    {key: 'a', label: 'THÊM', csvLabel: 'Chữ THÊM (vùng vẽ)', type: 'num', sw: 'add', title: 'Số chữ thêm mới trong vùng vẽ', render: numCell('v-add')},
    {key: 'r', label: 'BỎ', csvLabel: 'Chữ BỎ (vùng vẽ)', type: 'num', sw: 'rem', title: 'Số chữ bị bỏ trong vùng vẽ', render: numCell('v-rem')},
    {key: 'pct', label: '% hình đổi', type: 'num', digits: 2, title: 'Phần trăm mực đổi trong vùng vẽ'},
    {key: 'nr', label: 'Vùng tuyến / thiết bị đổi', type: 'num', sw: 'geo', title: 'Số vùng tuyến / thiết bị dời, thêm, bớt trong vùng vẽ'},
    {key: 'adj', label: 'Ghi chú điều chỉnh', filter: true, cls: 'wrapsm', title: 'Tờ mới có bảng lần nộp / nhãn tam giác đánh dấu vùng sửa / lớp khoanh mây hay không',
      render: function (r, td) {
        var n = r.adjn || [0, 0, false];
        if (!n[0] && !n[1] && !n[2]) { td.textContent = 'Không có'; td.classList.add('muted'); return; }
        if (n[0]) td.appendChild(el('span', {class: 'chip', text: 'Lần nộp ' + fnum(n[0])}));
        if (n[1]) td.appendChild(el('span', {class: 'chip on', text: 'Tam giác ' + fnum(n[1])}));
        if (n[2]) td.appendChild(el('span', {class: 'chip on', text: 'Khoanh mây'}));
      }},
    {key: 'links', label: 'Mở tệp', title: 'PDF tô sai khác · PDF hai bên (cũ | mới) · ảnh cũ | mới từng điểm · tệp gốc bộ cũ · tệp gốc bộ mới', nosort: true, nosearch: true, cls: 'links', csvLabel: 'PDF tô sai khác', csv: function (r) { return r.hl; },
      get: function () { return ''; },
      render: function (r, td) {
        if (r.hl) td.appendChild(link(encPath(r.hl), 'PDF tô sai khác', 'Tờ mới + khung màu: xanh lá = chữ THÊM · xanh dương = chữ SỬA · đỏ nét đứt = chữ BỎ · tím nét đứt = vùng nét vẽ đổi'));
        if (r.sp) td.appendChild(link(encPath(r.sp), 'PDF hai bên (cũ | mới)', 'Bản cũ bên trái, bản mới bên phải trên cùng một trang'));
        if (r.mc) td.appendChild(link(encPath(r.mc), 'Mây đánh dấu trên bản vẽ', 'Tờ mới và tờ cũ nguyên vector, mỗi điểm thay đổi một mây có số và chữ đổi gì'));
        if (r.cd) td.appendChild(link(encPath(r.cd), 'Ảnh cũ | mới từng điểm' + (isEmpty(r.nc) ? '' : ' (' + fnum(r.nc) + ')'), 'Mỗi điểm thay đổi một cặp ảnh cắt cũ – mới' + (isEmpty(r.nc) ? '' : ' · ' + fnum(r.nc) + ' điểm')));
        if (r.fo) td.appendChild(link(fileUrl('old', r.fo), 'Cũ', 'Tệp gốc bộ cũ: ' + r.fo));
        if (r.fn) td.appendChild(link(fileUrl('new', r.fn), 'Mới', 'Tệp gốc bộ mới: ' + r.fn));
      }},
    {key: 'sp', label: 'PDF hai bên (cũ | mới)', hidden: true, nosearch: true},
    {key: 'cd', label: 'Ảnh cũ | mới từng điểm', hidden: true, nosearch: true},
    {key: 'fo', label: 'Tệp cũ', hidden: true},
    {key: 'fn', label: 'Tệp mới', hidden: true}
  ];

  function initSheets() {
    var host = document.getElementById('grid-sheets');
    if (!host) return;
    grids.sheets = new DataGrid(host, {
      name: 'so-ban-ve', columns: sheetCols, rows: D.sheets,
      onRow: function (r) { openPair(r.id); }, rowId: function (r) { return r.id; }
    });
  }

  // ---------- 5. Loại phòng ----------
  function initRooms() {
    var host = document.getElementById('grid-rooms');
    if (!host) return;
    grids.rooms = new DataGrid(host, {name: 'loai-phong', rows: D.rooms, emptyText: 'Chưa có dữ liệu loại phòng trong analysis.json.', columns: [
      {key: 'code', label: 'Mã', cls: 'mono strong'},
      {key: 'name', label: 'Tên đầy đủ'},
      {key: 'family', label: 'Họ mã', filter: true},
      {key: 'old_labels', label: 'Nhãn cũ', type: 'num'},
      {key: 'new_labels', label: 'Nhãn mới', type: 'num'},
      {key: 'dl', label: 'Δ nhãn', type: 'num', get: function (r) { return (r.new_labels || 0) - (r.old_labels || 0); }, render: deltaCell},
      {key: 'old_sheets', label: 'Tờ cũ', type: 'num'},
      {key: 'new_sheets', label: 'Tờ mới', type: 'num'},
      {key: 'ds', label: 'Δ tờ', type: 'num', get: function (r) { return (r.new_sheets || 0) - (r.old_sheets || 0); }, render: deltaCell},
      {key: 'new_levels', label: 'Tầng xuất hiện ở bộ mới', cls: 'wrap', get: function (r) { return (r.new_levels || []).join(' · '); }},
      {key: 'status', label: 'Trạng thái', filter: true, get: function (r) { return L.room_status[r.status] || r.status; }}
    ]});
  }
  function deltaCell(row, td, t, v) {
    td.textContent = (v > 0 ? '+' : '') + t;
    if (v > 0) td.classList.add('v-add'); else if (v < 0) td.classList.add('v-rem'); else td.classList.add('zero');
  }

  // ---------- 6. Hệ thống ----------
  function initSystems() {
    var host = document.getElementById('sys-tabs');
    if (!host) return;
    var sysGrid = {};
    function ensure(group) {
      if (sysGrid[group]) return sysGrid[group];
      var det = host.querySelector('details[data-sysgroup="' + group.replace(/"/g, '\\"') + '"]');
      if (!det) return null;
      sysGrid[group] = new DataGrid(det.querySelector('.grid-host'), {name: 'ma-thay-doi-' + fold(group).replace(/[^a-z0-9]+/g, '-'),
        rows: D.sys_codes[group] || [], columns: [
          {key: 'cls', label: 'Lớp nhãn', filter: true, get: function (r) { return r[0]; }},
          {key: 'code', label: 'Mã', cls: 'mono strong', get: function (r) { return r[1]; }},
          {key: 'chg', label: 'Thay đổi', filter: true, get: function (r) { return r[2]; },
            render: function (r, td, t) { td.textContent = t; td.classList.add(t === 'THÊM' ? 'v-add' : t === 'BỎ' ? 'v-rem' : 'v-chg'); }},
          {key: 'o', label: 'Số nhãn cũ', type: 'num', get: function (r) { return r[3]; }},
          {key: 'n', label: 'Số nhãn mới', type: 'num', get: function (r) { return r[4]; }},
          {key: 'd', label: 'Δ', type: 'num', get: function (r) { return isEmpty(r[3]) || isEmpty(r[4]) ? null : r[4] - r[3]; },
            render: function (r, td, t, v) { if (t === '') { td.textContent = '—'; td.classList.add('muted'); } else deltaCell(r, td, t, v); }}
        ]});
      return sysGrid[group];
    }
    var items = Array.prototype.map.call(host.querySelectorAll('.sys-panel'), function (p) {
      var g = p.getAttribute('data-tab');
      return {id: g, label: g, count: Number(p.getAttribute('data-n')), panel: p, build: function () {
        var det = p.querySelector('details.expand');
        if (det) det.addEventListener('toggle', function () { if (det.open) ensure(g); if (window.__lpRefresh) window.__lpRefresh(); });
      }};
    });
    tabsets['he-thong'] = new Tabs(host, items);
    host.addEventListener('click', function (ev) {
      var b = ev.target.closest('[data-sysjump]');
      if (!b) return;
      var a = JSON.parse(b.getAttribute('data-sysjump'));
      var det = host.querySelector('details[data-sysgroup="' + a.group.replace(/"/g, '\\"') + '"]');
      if (!det) return;
      det.open = true;
      var g = ensure(a.group);
      if (g) g.setState({filters: a.filters});
      det.scrollIntoView({behavior: reduceMotion ? 'auto' : 'smooth', block: 'nearest'});
    });
  }

  // ---------- 7. Sơ đồ nguyên lý & chuyển trục ----------
  function initSchematics() {
    var host = document.getElementById('grid-schem');
    if (host) {
      var body = function (k) { return function (r) { return r.body ? r.body[k] : null; }; };
      var tab = function (side, k) { return function (r) { return r[side] ? r[side][k] : null; }; };
      grids.schem = new DataGrid(host, {name: 'so-do-nguyen-ly', rows: D.schematics, emptyText: 'Chưa có sơ đồ nguyên lý nào được ghép cặp.',
        onRow: function (r) { openPair(r.id); }, rowId: function (r) { return r.id; }, columns: [
          {key: 'key', label: 'Số hiệu', cls: 'mono strong'},
          {key: 'group', label: 'Nhóm', filter: true},
          {key: 'title', label: 'Tên sơ đồ', cls: 'wrap'},
          {key: 'verdict', label: 'Kết luận', filter: true, get: function (r) { return L.verdict[r.verdict] || r.verdict; }},
          {key: 'c', label: 'SỬA', type: 'num', sw: 'chg', get: body('changed'), render: numCell('v-chg')},
          {key: 'a', label: 'THÊM', type: 'num', sw: 'add', get: body('added'), render: numCell('v-add')},
          {key: 'r', label: 'BỎ', type: 'num', sw: 'rem', get: body('removed'), render: numCell('v-rem')},
          {key: 'body_change_pct', label: '% hình đổi', type: 'num', digits: 2},
          {key: 'n_cell_changes', label: 'Ô tầng×trục đổi', type: 'num', title: 'Số ô (tầng, cỡ) có số nhãn khác nhau giữa hai bảng chéo tầng × trục'},
          {key: 'ao', label: '% gán tầng (cũ)', type: 'num', digits: 1, get: tab('table_old', 'assigned_pct'), title: 'Phần trăm nhãn cỡ gán được vào một tầng trên sơ đồ cũ'},
          {key: 'an', label: '% gán tầng (mới)', type: 'num', digits: 1, get: tab('table_new', 'assigned_pct'), title: 'Phần trăm nhãn cỡ gán được vào một tầng trên sơ đồ mới'},
          {key: 'co', label: 'Trục cũ', type: 'num', get: tab('table_old', 'n_cols')},
          {key: 'cn', label: 'Trục mới', type: 'num', get: tab('table_new', 'n_cols')},
          {key: 'to', label: 'Chuyển trục (cũ)', type: 'num', get: function (r) { return (r.transfers_old || 0); }, title: 'Số ứng viên chuyển trục phát hiện trên sơ đồ cũ'},
          {key: 'tn', label: 'Chuyển trục (mới)', type: 'num', get: function (r) { return (r.transfers_new || 0); }, title: 'Số ứng viên chuyển trục phát hiện trên sơ đồ mới'},
          {key: 'token_changes', label: 'Mã đổi', type: 'num', title: 'Số mã (ống, ống gió, thiết bị, aptomat, cáp) thêm / bỏ / đổi số lượng'},
          {key: 'pdf', label: 'PDF tô sai khác', nosort: true, nosearch: true, cls: 'links', csvLabel: 'PDF tô sai khác', csv: function (r) { return r.highlight_pdf; },
            get: function () { return ''; },
            render: function (r, td) { if (r.highlight_pdf) td.appendChild(link(encPath(r.highlight_pdf), 'PDF tô sai khác')); else { td.textContent = '—'; td.classList.add('muted'); } }}
        ]});
    }
    host = document.getElementById('grid-shifts');
    if (host) {
      grids.shifts = new DataGrid(host, {name: 'chuyen-truc-ung-vien', rows: D.shifts, emptyText: 'Không có ứng viên chuyển trục nào ở bộ mới.',
        onRow: function (r) { openByKey(r.to_sheet); }, columns: [
          {key: 'tag', label: 'Mã trục', cls: 'mono strong'},
          {key: 'group', label: 'Nhóm', filter: true},
          {key: 'from_sheet', label: 'Từ tờ', cls: 'mono'},
          {key: 'from_level', label: 'Tầng', filter: false},
          {key: 'to_sheet', label: 'Đến tờ', cls: 'mono'},
          {key: 'to_level', label: 'Tầng'},
          {key: 'shift_mm_paper', label: 'Dời (mm giấy)', type: 'num', digits: 1},
          {key: 'shift_m', label: 'Dời (m thật)', type: 'num', digits: 2, title: 'Quy đổi theo tỷ lệ ghi trong khung tên; trống = không đọc được tỷ lệ'},
          {key: 'shift_pt', label: 'Dời (pt)', type: 'num', digits: 1}
        ]});
    }
  }

  // ---------- 8. Độ đầy đủ ----------
  function initCompleteness() {
    var host = document.getElementById('cmp-tabs');
    if (!host) return;
    var C = D.cmp;
    var rel = {key: 'release', label: 'Bộ', filter: true, get: function (r) { return relLabel(r.release); }};
    function gridTab(id, label, rows, lead, name, columns, onRow, missing) {
      return {id: id, label: label, count: rows ? rows.length : null, build: function (panel) {
        panel.appendChild(el('p', {class: 'tab-lead', text: lead}));
        var h = el('div');
        panel.appendChild(h);
        grids['cmp-' + id] = new DataGrid(h, {name: name, rows: rows || [], columns: columns, onRow: onRow,
          emptyText: rows ? 'Không có dòng nào — mục này sạch.' : missing});
      }};
    }
    var byRel = function (r) { var id = idByRel[r.release + '|' + r.rel]; if (id !== undefined) openPair(id); };
    var byKeyRow = function (r) { openByKey(r.key); };
    tabsets['day-du'] = new Tabs(host, [
      gridTab('plot', 'Tờ in hỏng', C.plot_errors, 'Tờ xuất PDF bị co nhỏ hoặc thiếu xref: chữ vẫn đọc được nhưng vị trí và hình không so được. Bấm một dòng để mở tờ.',
        'to-in-hong', [rel, {key: 'file', label: 'Tệp', cls: 'mono'}, {key: 'group', label: 'Nhóm', filter: true},
          {key: 'reason', label: 'Lý do', filter: true, get: function (r) { return L.plot_error[r.reason] || r.reason; }},
          {key: 'open', label: 'Mở', nosort: true, nosearch: true, cls: 'links', nocsv: true, get: function () { return ''; },
            render: function (r, td) { var u = fileUrl(r.release, r.rel); if (u) td.appendChild(link(u, 'Tệp gốc', r.rel)); }}], byRel),
      gridTab('tb', 'Thiếu khung tên', C.missing_titleblock, 'Tờ không tìm thấy nhãn khung tên hoặc không đọc ra tên bản vẽ.',
        'thieu-khung-ten', [rel, {key: 'key', label: 'Số hiệu', cls: 'mono strong'}, {key: 'file', label: 'Tệp', cls: 'mono'},
          {key: 'group', label: 'Nhóm', filter: true},
          {key: 'missing', label: 'Thiếu', get: function (r) { return (r.missing || []).map(function (m) { return L.tb_missing[m] || m; }).join(', '); }}], byKeyRow),
      gridTab('name', 'Tên file ≠ khung tên', C.name_mismatch, 'Số hiệu suy từ tên tệp khác số hiệu ghi trong khung tên của chính tờ đó.',
        'ten-file-khac-khung-ten', [rel, {key: 'file', label: 'Tệp', cls: 'mono'}, {key: 'group', label: 'Nhóm', filter: true},
          {key: 'file_key', label: 'Số hiệu theo tên file', cls: 'mono strong'},
          {key: 'titleblock_no', label: 'Số hiệu trong khung tên', cls: 'mono strong'}], function (r) { openByKey(r.file_key); }),
      gridTab('pending', 'Ghi chú treo', C.pending_notes, 'Tờ có dòng chữ tự nói phần này chưa chốt (cập nhật sau, TBC, to be confirmed…).',
        'ghi-chu-treo', [rel, {key: 'key', label: 'Số hiệu', cls: 'mono strong'}, {key: 'file', label: 'Tệp', cls: 'mono'},
          {key: 'group', label: 'Nhóm', filter: true}, {key: 'levels', label: 'Tầng'},
          {key: 'n', label: 'Số ghi chú', type: 'num'}, {key: 'text', label: 'Nội dung', cls: 'wrap'}], byKeyRow),
      gridTab('listed', 'Có trong danh mục cũ, bộ mới không có', C.listed_old_missing_in_new,
        'Số hiệu đọc được từ tờ danh mục của bộ cũ, thuộc khu có trong bộ mới, nhưng bộ mới không có tệp.',
        'danh-muc-cu-thieu-o-bo-moi', [{key: 'key', label: 'Số hiệu', cls: 'mono strong'}, {key: 'list_sheet', label: 'Tờ danh mục', cls: 'mono'},
          {key: 'old_has_file', label: 'Bộ cũ có tệp', filter: true, get: function (r) { return yesNo(r.old_has_file); }},
          {key: 'old_title', label: 'Tên bản vẽ ở bộ cũ', cls: 'wrap'}], byKeyRow,
        'Chưa có dữ liệu danh mục trong analysis.json.'),
      gridTab('gaps', 'Khoảng trống dãy số', C.number_gaps, 'Trong cùng bộ môn + khu + đầu số, dãy số hiệu của bộ mới bị hở ở giữa.',
        'khoang-trong-day-so', [{key: 'group', label: 'Nhóm', filter: true}, {key: 'key', label: 'Số hiệu thiếu', cls: 'mono strong'},
          {key: 'in_old', label: 'Từng có ở bộ cũ', filter: true, get: function (r) { return yesNo(r.in_old); }},
          {key: 'old_title', label: 'Tên bản vẽ ở bộ cũ', cls: 'wrap'}], byKeyRow),
      gridTab('sets', 'Thiếu tờ trong bộ x/y', C.missing_sheets_of_set, 'Tên bản vẽ ghi “tờ x/y” nhưng bộ mới không đủ y tờ.',
        'thieu-to-trong-bo', [{key: 'group', label: 'Nhóm', filter: true}, {key: 'title', label: 'Tên bộ tờ', cls: 'wrap'},
          {key: 'total', label: 'Tổng số tờ', type: 'num'},
          {key: 'have', label: 'Đang có', get: function (r) { return (r.have || []).join(', '); }},
          {key: 'missing', label: 'Thiếu', get: function (r) { return (r.missing || []).join(', '); }}]),
      gridTab('refs', 'Tham chiếu gãy', C.broken_refs, 'Ghi chú trong khung tên của bộ mới nhắc tới một số hiệu không có trong bộ mới.',
        'tham-chieu-gay', [{key: 'ref', label: 'Số hiệu được nhắc', cls: 'mono strong'}, {key: 'n_sheets', label: 'Số tờ nhắc tới', type: 'num'},
          {key: 'example', label: 'Ví dụ tờ nhắc', cls: 'mono'}], function (r) { openByKey(r.example); }),
      gridTab('ocr', 'Nhật ký OCR danh mục', C.ocr_log, 'Tờ danh mục không có lớp chữ đọc được nên phải OCR; số hiệu đọc ra càng ít thì đối chiếu danh mục càng kém tin.',
        'nhat-ky-ocr', [rel, {key: 'sheet', label: 'Tờ danh mục', cls: 'mono strong'}, {key: 'n_ocr_items', label: 'Số mục OCR', type: 'num'},
          {key: 'n_sheet_numbers', label: 'Số hiệu đọc được', type: 'num'}], function (r) { openByKey(r.sheet); },
        'Chưa có nhật ký OCR: khoá ocr_log chưa có trong analysis.json của lần chạy này.')
    ]);
  }

  // ---------- 9. Từ điển ----------
  function initDictionary() {
    var host = document.getElementById('grid-dict');
    if (!host) return;
    grids.dict = new DataGrid(host, {name: 'tu-dien-du-an', rows: D.dictionary, emptyText: 'Chưa có từ điển trong analysis.json.', columns: [
      {key: 'group', label: 'Nhóm', filter: true},
      {key: 'code', label: 'Mã', cls: 'mono strong'},
      {key: 'old', label: 'Diễn giải ở bộ cũ', cls: 'wrap'},
      {key: 'new', label: 'Diễn giải ở bộ mới', cls: 'wrap'},
      {key: 'old_sheet', label: 'Tờ cũ', cls: 'mono'},
      {key: 'new_sheet', label: 'Tờ mới', cls: 'mono'},
      {key: 'status', label: 'Trạng thái', filter: true, get: function (r) { return L.dict_status[r.status] || r.status; }}
    ], onRow: function (r) { openByKey(r.new_sheet || r.old_sheet); }});
  }

  // ---------- ngăn chi tiết ----------
  var pairCache = {}, pairWait = {};
  window.__lpPair = function (id, data) {
    pairCache[id] = data;
    (pairWait[id] || []).forEach(function (w) { w.ok(data); });
    delete pairWait[id];
  };
  function loadPair(id, ok, fail) {
    if (pairCache[id]) { ok(pairCache[id]); return; }
    if (pairWait[id]) { pairWait[id].push({ok: ok, fail: fail}); return; }
    pairWait[id] = [{ok: ok, fail: fail}];
    var s = el('script', {src: 'data/pair_' + encodeURIComponent(id) + '.js'});
    s.onerror = function () {
      (pairWait[id] || []).forEach(function (w) { w.fail(); });
      delete pairWait[id]; s.remove();
    };
    document.head.appendChild(s);
  }
  var drawer = document.getElementById('drawer'), scrim = document.getElementById('scrim');
  var dwHead = document.getElementById('dw-headtext'), dwBody = document.getElementById('dw-body');
  var currentPair = null, lastFocus = null;

  function closeDrawer() {
    if (drawer.hidden) return;
    drawer.hidden = true; scrim.hidden = true; currentPair = null;
    Object.keys(grids).forEach(function (k) { if (grids[k].cfg.rowId) { grids[k].cfg.selected = null; grids[k].draw(); } });
    if (/^#pair=/.test(location.hash)) history.replaceState(null, '', location.pathname + location.search);
    if (lastFocus && document.contains(lastFocus)) lastFocus.focus();
  }
  function openPair(id) {
    var s = sheetById[id];
    if (!s) return;
    lastFocus = drawer.hidden ? document.activeElement : lastFocus;
    currentPair = id;
    Object.keys(grids).forEach(function (k) { if (grids[k].cfg.rowId) { grids[k].cfg.selected = id; grids[k].draw(); } });
    dwHead.textContent = '';
    dwHead.appendChild(el('div', {class: 'dw-key', id: 'dw-title', text: s.key}));
    dwHead.appendChild(el('div', {class: 'dw-title', text: s.t || '(không đọc được tên bản vẽ)'}));
    var tags = el('div', {class: 'dw-tags'});
    badge(s.st, tags);
    [s.g, L.kind[s.k] || s.k, s.z ? 'Khu ' + s.z : '', s.lv ? 'Tầng ' + s.lv : ''].forEach(function (t) { if (t) tags.appendChild(el('span', {text: '· ' + t})); });
    dwHead.appendChild(tags);

    dwBody.textContent = '';
    var links = el('div', {class: 'dw-links'});
    if (s.hl) links.appendChild(el('a', {class: 'btn primary', href: encPath(s.hl), target: '_blank', rel: 'noopener', text: 'Mở PDF tô sai khác'}));
    if (s.sp) links.appendChild(el('a', {class: 'btn', href: encPath(s.sp), target: '_blank', rel: 'noopener', text: 'PDF hai bên (cũ | mới)'}));
    if (s.mc) links.appendChild(el('a', {class: 'btn', href: encPath(s.mc), target: '_blank', rel: 'noopener', text: 'Mây đánh dấu trên bản vẽ'}));
    if (s.cd) links.appendChild(el('a', {class: 'btn', href: encPath(s.cd), target: '_blank', rel: 'noopener', text: 'Ảnh cũ | mới từng điểm' + (isEmpty(s.nc) ? '' : ' (' + fnum(s.nc) + ')')}));
    if (s.kl) links.appendChild(el('a', {class: 'btn', href: encPath(s.kl), target: '_blank', rel: 'noopener', text: s.kl.indexOf('dien/') === 0 ? 'Bốc điện trên bản vẽ' : 'Khối lượng ống trên bản vẽ'}));
    if (s.fo) links.appendChild(el('a', {class: 'btn', href: fileUrl('old', s.fo), target: '_blank', rel: 'noopener', text: 'Tệp gốc cũ'}));
    if (s.fn) links.appendChild(el('a', {class: 'btn', href: fileUrl('new', s.fn), target: '_blank', rel: 'noopener', text: 'Tệp gốc mới'}));
    dwBody.appendChild(links);
    if (s.th) {
      var img = el('img', {src: encPath(s.th), alt: 'Ảnh thu nhỏ tờ mới ' + s.key + ' có khung tô sai khác', loading: 'lazy'});
      var a = el('a', {class: 'thumb', href: s.hl ? encPath(s.hl) : encPath(s.th), target: '_blank', rel: 'noopener'}, img);
      img.onerror = function () { a.replaceWith(el('p', {class: 'dw-msg', text: 'Không mở được ảnh thu nhỏ ' + s.th})); };
      dwBody.appendChild(a);
      dwBody.appendChild(el('div', {class: 'thumb-legend'}, [
        el('span', null, [el('span', {class: 'sw add'}), 'THÊM']), el('span', null, [el('span', {class: 'sw rem'}), 'BỎ']),
        el('span', null, [el('span', {class: 'sw chg'}), 'SỬA']), el('span', null, [el('span', {class: 'sw geo'}), 'Tuyến / thiết bị đổi'])]));
    }
    var rest = el('div', null, el('p', {class: 'dw-msg', text: 'Đang nạp chi tiết…'}));
    dwBody.appendChild(rest);
    drawer.hidden = false; scrim.hidden = false;
    dwBody.scrollTop = 0;
    drawer.focus();
    if (!reduceMotion && window.gsap) {
      try { window.gsap.fromTo(drawer, {x: 60, opacity: 0}, {x: 0, opacity: 1, duration: .28, ease: 'power2.out', clearProps: 'transform,opacity'}); } catch (e) { drawer.removeAttribute('style'); }
    }
    loadPair(id, function (d) { if (currentPair === id) { rest.textContent = ''; renderDetail(rest, s, d); } },
      function () { if (currentPair === id) { rest.textContent = ''; rest.appendChild(el('p', {class: 'dw-msg err', text: 'Không nạp được data/pair_' + id + '.js — thư mục data/ phải nằm cạnh file báo cáo.'})); } });
  }

  function renderDetail(host, s, d) {
    var o = d.old, n = d.new, df = d.diff, tx = df && df.text, ra = df && df.raster;
    // con số tóm tắt
    if (df && df.error) host.appendChild(el('p', {class: 'dw-msg err', text: 'Cặp này so sánh bị lỗi: ' + df.error}));
    if (tx) {
      var nums = el('div', {class: 'dw-nums'});
      var num = function (v, lab, cls) { nums.appendChild(el('div', {class: 'dw-num'}, [el('b', {class: cls || null, text: isEmpty(v) ? '—' : v}), el('span', {text: lab})])); };
      var b = tx.body || {};
      num(fnum(b.changed), 'SỬA trong vùng vẽ', 'v-chg'); num(fnum(b.added), 'THÊM trong vùng vẽ', 'v-add'); num(fnum(b.removed), 'BỎ trong vùng vẽ', 'v-rem');
      num(fnum(tx.n_moved), 'chữ dời chỗ');
      num(ra ? fnum(ra.body_change_pct, 2) + ' %' : '', 'mực đổi trong vùng vẽ');
      num(ra ? fnum(ra.n_body_regions) : '', 'vùng tuyến / thiết bị đổi');
      host.appendChild(nums);
      var facts = [L.verdict[df.verdict] || df.verdict];
      facts.push('chữ cũ ' + fnum(tx.n_old) + ' · mới ' + fnum(tx.n_new) + ' · giữ nguyên ' + fnum(tx.n_same));
      if (d.matched_by === 'noi_dung') facts.push('số và tên đều khác, ghép theo chữ trên tờ');
      if (d.matched_by === 'chi_dinh') facts.push('cặp do người dùng chỉ định');
      if (d.matched_by === 'thu_tu_trang') facts.push('PDF gộp không đọc được số bản vẽ, ghép theo thứ tự trang và chữ trên tờ');
      if (d.matched_by === 'trung_so') facts.push('bộ mới có nhiều tệp cùng số này, tờ cũ được so với từng tệp');
      if (d.matched_by === 'ten_ban_ve') facts.push('ghép theo tên bản vẽ' + (isEmpty(d.rename_score) ? '' : ' (độ trùng tên ' + fnum(d.rename_score, 3) + ')'));
      if (df.external && !isEmpty(df.external.diff_pdf_exit)) facts.push('diff-pdf đối chứng: ' + (df.external.diff_pdf_exit === 0 ? 'giống' : df.external.diff_pdf_exit === 1 ? 'khác' : 'lỗi công cụ (mã ' + df.external.diff_pdf_exit + ')'));
      host.appendChild(el('p', {class: 'trunc', text: facts.join(' · ')}));
    }
    // bảng cũ → mới
    host.appendChild(el('h4', {text: 'Cũ → mới'}));
    var F = function (side, k, f) { var v = side ? side[k] : null; return isEmpty(v) ? '' : (f ? f(v) : String(v)); };
    var cmpRows = [
      ['Tệp', F(o, 'file'), F(n, 'file')], ['Lần phát hành (tên tệp)', F(o, 'rev'), F(n, 'rev')],
      ['Số hiệu trong khung tên', F(o, 'drawing_no'), F(n, 'drawing_no')], ['Tên bản vẽ', F(o, 'title'), F(n, 'title')],
      ['Tỷ lệ', F(o, 'scale'), F(n, 'scale')], ['Ngày phát hành (khung tên)', F(o, 'issue_date'), F(n, 'issue_date')],
      ['Mục chữ lớp chữ', F(o, 'n_text', fnum), F(n, 'n_text', fnum)], ['Mục chữ SHX', F(o, 'n_shx', fnum), F(n, 'n_shx', fnum)],
      ['Dung lượng (byte)', F(o, 'bytes', fnum), F(n, 'bytes', fnum)],
      ['Lỗi in', F(o, 'plot_error', function (v) { return L.plot_error[v] || v; }), F(n, 'plot_error', function (v) { return L.plot_error[v] || v; })],
      ['Trường khung tên không đọc được', F(o, 'tb_missing', function (v) { return v.map(function (m) { return L.tb_missing[m] || m; }).join(', '); }),
        F(n, 'tb_missing', function (v) { return v.map(function (m) { return L.tb_missing[m] || m; }).join(', '); })],
      ['Lớp khoanh mây', o ? yesNo(o.has_cloud_marker) : '', n ? yesNo(n.has_cloud_marker) : ''],
      ['Tên tệp ≠ khung tên', o ? yesNo(o.name_mismatch) : '', n ? yesNo(n.name_mismatch) : '']
    ];
    var tb = el('tbody');
    cmpRows.forEach(function (r) {
      var differ = o && n && r[1] !== r[2];
      tb.appendChild(el('tr', null, [el('th', {scope: 'row', text: r[0]}), el('td', {text: o ? (r[1] || '—') : 'không có tờ'}),
        el('td', {class: differ ? 'diff' : null, text: n ? (r[2] || '—') : 'không có tờ'})]));
    });
    host.appendChild(el('div', {class: 'table-wrap'}, el('table', {class: 'cmp'}, [
      el('thead', null, el('tr', null, [el('th', {text: 'Mục'}), el('th', {text: 'Bộ cũ'}), el('th', {text: 'Bộ mới'})])), tb])));

    // các danh sách con
    var zone = {key: 'zone', label: 'Vùng', filter: true, get: function (r) { return L.zone[r.zone] || r.zone || ''; }};
    var src = {key: 'src', label: 'Nguồn chữ', filter: true, get: function (r) { return L.src[r.src] || r.src || ''; }};
    var pos = function (k) { return {key: 'pos', label: 'Vị trí (mm từ góc trên-trái)', nosort: true, get: function (r) { return posText(r[k]); }}; };
    function listTab(id, label, rows, total, name, columns, sw) {
      rows = rows || [];
      return {id: id, label: label, count: isEmpty(total) ? rows.length : total, build: function (panel) {
        if (!isEmpty(total) && total > rows.length) panel.appendChild(el('p', {class: 'trunc', text: 'Hiện ' + fnum(rows.length) + ' / ' + fnum(total) + ' mục đầu — danh sách dài đã được cắt bớt khi so; xem đủ trong PDF tô sai khác.'}));
        var h = el('div'); panel.appendChild(h);
        new DataGrid(h, {name: s.key + '-' + name, rows: rows, columns: columns, emptyText: 'Không có mục nào.'});
      }};
    }
    var tabs = [];
    if (tx) {
      tabs.push(listTab('chg', 'SỬA', tx.changed, tx.n_changed, 'chu-sua', [
        {key: 'old_text', label: 'Chữ cũ', cls: 'wrap'}, {key: 'new_text', label: 'Chữ mới', cls: 'wrap strong'}, zone, src, pos('new')]));
      tabs.push(listTab('add', 'THÊM', tx.added, tx.n_added, 'chu-them', [{key: 'text', label: 'Chữ thêm', cls: 'wrap strong'}, zone, src, pos('box')]));
      tabs.push(listTab('rem', 'BỎ', tx.removed, tx.n_removed, 'chu-bo', [{key: 'text', label: 'Chữ bị bỏ', cls: 'wrap strong'}, zone, src, pos('box')]));
      tabs.push(listTab('mov', 'DỜI CHỖ', tx.moved, tx.n_moved, 'chu-doi-cho', [
        {key: 'text', label: 'Chữ', cls: 'wrap strong'},
        {key: 'dist', label: 'Dời (mm giấy)', type: 'num', digits: 1, get: function (r) { return isEmpty(r.dist) ? null : r.dist * PT2MM; }},
        src, {key: 'from', label: 'Từ (mm)', nosort: true, get: function (r) { return posText(r.old); }},
        {key: 'to', label: 'Đến (mm)', nosort: true, get: function (r) { return posText(r.new); }}]));
    }
    if (ra) {
      tabs.push(listTab('geo', 'Vùng nét', ra.regions, ra.n_regions, 'vung-net', [
        {key: 'type', label: 'Loại', filter: true, get: function (r) { return L.region[r.type] || r.type; }},
        {key: 'added_px', label: 'Điểm ảnh thêm', type: 'num'}, {key: 'removed_px', label: 'Điểm ảnh bớt', type: 'num'},
        {key: 'size', label: 'Kích thước (mm)', nosort: true, get: function (r) { return r.box ? fnum(Math.round((r.box[2] - r.box[0]) * PT2MM)) + ' × ' + fnum(Math.round((r.box[3] - r.box[1]) * PT2MM)) : ''; }},
        pos('box')]));
    }
    if (d.tokens) {
      var tok = [];
      L.token_class.forEach(function (tc) {
        var v = d.tokens[tc[0]] || {};
        (v.added || []).forEach(function (c) { tok.push([tc[1], c, 'THÊM', null, null]); });
        (v.removed || []).forEach(function (c) { tok.push([tc[1], c, 'BỎ', null, null]); });
        (v.count_changed || []).forEach(function (c) { tok.push([tc[1], c[0], 'Đổi số lượng', c[1], c[2]]); });
      });
      tabs.push(listTab('tok', 'Mã theo lớp', tok, null, 'ma-theo-lop', [
        {key: 'cls', label: 'Lớp nhãn', filter: true, get: function (r) { return r[0]; }},
        {key: 'code', label: 'Mã', cls: 'mono strong', get: function (r) { return r[1]; }},
        {key: 'chg', label: 'Thay đổi', filter: true, get: function (r) { return r[2]; },
          render: function (r, td, t) { td.textContent = t; td.classList.add(t === 'THÊM' ? 'v-add' : t === 'BỎ' ? 'v-rem' : 'v-chg'); }},
        {key: 'o', label: 'Số nhãn cũ', type: 'num', get: function (r) { return r[3]; }},
        {key: 'n', label: 'Số nhãn mới', type: 'num', get: function (r) { return r[4]; }}]));
    }
    if (d.schematic) {
      var sc = d.schematic, cells = sc.cell_changes || [];
      tabs.push(listTab('cell', 'Ô tầng×trục', cells, sc.n_cell_changes, 'o-tang-truc', [
        {key: 'level', label: 'Tầng'}, {key: 'value', label: 'Nhãn cỡ', cls: 'mono strong'},
        {key: 'old', label: 'Số nhãn cũ', type: 'num'}, {key: 'new', label: 'Số nhãn mới', type: 'num'}]));
      var tr = [];
      (sc.transfers_old || []).forEach(function (t) { tr.push(Object.assign({release: 'old'}, t)); });
      (sc.transfers_new || []).forEach(function (t) { tr.push(Object.assign({release: 'new'}, t)); });
      tabs.push(listTab('trf', 'Chuyển trục (ứng viên)', tr, null, 'chuyen-truc-so-do', [
        {key: 'release', label: 'Bộ', filter: true, get: function (r) { return relLabel(r.release); }},
        {key: 'between', label: 'Giữa hai tầng', get: function (r) { return (r.between || []).join(' ↔ '); }},
        {key: 'size_above', label: 'Cỡ phía trên', cls: 'mono'}, {key: 'size_below', label: 'Cỡ phía dưới', cls: 'mono'},
        {key: 'jump', label: 'Lệch ngang (mm giấy)', type: 'num', digits: 1, get: function (r) { return isEmpty(r.jump_pt) ? null : r.jump_pt * PT2MM; }}]));
    }
    var revs = [];
    [['old', o], ['new', n]].forEach(function (p) {
      ((p[1] && p[1].revisions) || []).forEach(function (r) { revs.push({release: p[0], index: r.index, date: r.date, desc: r.desc}); });
    });
    tabs.push(listTab('rev', 'Lần nộp', revs, null, 'lan-nop', [
      {key: 'release', label: 'Bộ', filter: true, get: function (r) { return relLabel(r.release); }},
      {key: 'index', label: 'Lần'}, {key: 'date', label: 'Ngày'}, {key: 'desc', label: 'Nội dung', cls: 'wrap'}]));
    var notes = [];
    [['old', o], ['new', n]].forEach(function (p) {
      var side = p[1];
      if (!side) return;
      (side.pending_notes || []).forEach(function (t) { notes.push({release: p[0], kind: 'Ghi chú treo', text: t}); });
      (side.rev_tags || []).forEach(function (t) {
        var m = /^(\d{2})(\d{2})(\d{2})\.(\d+)$/.exec(t.tag || '');
        notes.push({release: p[0], kind: 'Nhãn tam giác', text: t.tag + (m ? ' — ngày ' + m[3] + '/' + m[2] + '/20' + m[1] + ', lần ' + m[4] : '') + ' · xuất hiện ' + fnum(t.count) + ' chỗ'});
      });
      (side.notes || []).forEach(function (t) { notes.push({release: p[0], kind: 'Ghi chú khung tên', text: t}); });
    });
    tabs.push(listTab('note', 'Ghi chú', notes, null, 'ghi-chu', [
      {key: 'release', label: 'Bộ', filter: true, get: function (r) { return relLabel(r.release); }},
      {key: 'kind', label: 'Loại', filter: true}, {key: 'text', label: 'Nội dung', cls: 'wrap'}]));
    host.appendChild(el('h4', {text: 'Chi tiết'}));
    var th = el('div', {class: 'tabs'});
    host.appendChild(th);
    var t = new Tabs(th, tabs);
    var first = tabs.filter(function (x) { return x.count > 0; })[0];
    if (first) t.show(first.id);
  }

  // ---------- điều hướng ----------
  function jump(a) {
    if (a.grid && grids[a.grid]) grids[a.grid].setState({filters: a.filters || {}, q: a.q || ''});
    if (a.tab && tabsets[a.sec]) tabsets[a.sec].show(a.tab);
    var sec = document.getElementById(a.sec);
    if (sec) sec.scrollIntoView({behavior: reduceMotion ? 'auto' : 'smooth', block: 'start'});
  }
  document.addEventListener('click', function (ev) {
    var b = ev.target.closest('[data-jump]');
    if (b) { jump(JSON.parse(b.getAttribute('data-jump'))); return; }
    var more = ev.target.closest('.kchip-more');               // mở rộng tại chỗ dãy số hiệu dưới một cảnh báo
    if (more) {
      var rest = more.parentNode.querySelector('.kchip-rest');
      if (!rest) return;
      rest.hidden = !rest.hidden;
      more.setAttribute('aria-expanded', rest.hidden ? 'false' : 'true');
      more.textContent = more.getAttribute(rest.hidden ? 'data-more' : 'data-less');
      if (window.__lpRefresh) window.__lpRefresh();
    }
  });
  document.getElementById('dw-close').addEventListener('click', closeDrawer);
  scrim.addEventListener('click', closeDrawer);
  document.addEventListener('keydown', function (ev) { if (ev.key === 'Escape') closeDrawer(); });
  function fromHash() {
    var m = /^#pair=(\d+)$/.exec(location.hash);
    if (m && sheetById[m[1]]) openPair(Number(m[1]));          // liên kết sâu: bao-cao.html#pair=<id>
  }
  window.addEventListener('hashchange', fromHash);
  window.__lp.openPair = openPair;

  // chú giải khi rê chuột trên biểu đồ
  (function () {
    var chart = document.getElementById('scope-chart');
    if (!chart) return;
    var tip = el('div', {class: 'tip', hidden: true});
    document.body.appendChild(tip);
    chart.addEventListener('mousemove', function (ev) {
      var t = ev.target.closest('.hit');
      if (!t) { tip.hidden = true; return; }
      tip.textContent = t.getAttribute('data-tip');
      tip.hidden = false;
      tip.style.left = Math.min(window.innerWidth - tip.offsetWidth - 8, ev.clientX + 14) + 'px';
      tip.style.top = (ev.clientY - 34) + 'px';
    });
    chart.addEventListener('mouseleave', function () { tip.hidden = true; });
  })();

  // mục đang xem trên thanh điều hướng
  (function () {
    if (!('IntersectionObserver' in window)) return;
    var links = {};
    Array.prototype.forEach.call(document.querySelectorAll('.navlinks a'), function (a) { links[a.getAttribute('href').slice(1)] = a; });
    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (en) {
        if (!en.isIntersecting) return;
        Object.keys(links).forEach(function (k) { links[k].classList.toggle('on', k === en.target.id); });
      });
    }, {rootMargin: '-30% 0px -60% 0px'});
    Array.prototype.forEach.call(document.querySelectorAll('main > section'), function (s) { io.observe(s); });
  })();

  // ---------- dựng bảng ----------
  [initSheets, initRooms, initSystems, initSchematics, initCompleteness, initDictionary].forEach(function (f) {
    try { f(); } catch (err) {
      document.documentElement.setAttribute('data-js-error', String(err && err.message || err));
      if (window.console) console.error(err);
    }
  });
  fromHash();

  // ---------- hoạt ảnh (GSAP + ScrollTrigger) — chỉ là lớp phủ, lỗi thì gỡ sạch ----------
  function restoreCounts() {
    Array.prototype.forEach.call(document.querySelectorAll('[data-count]'), function (n) {
      var v = Number(n.getAttribute('data-count'));
      if (isFinite(v)) n.textContent = fnum(v);
    });
  }
  function clearMotion() {
    try {
      var g = window.gsap, ST = window.ScrollTrigger;
      if (ST) ST.getAll().forEach(function (t) { t.kill(); });
      if (g) {
        g.globalTimeline.getChildren(true, true, true).forEach(function (t) { t.kill(); });
        g.set('.reveal,.kpi,#scope-chart .bar,#flow .flow-step,#flow .flow-arrow', {clearProps: 'all'});
      }
    } catch (e) { /* không còn gì để gỡ */ }
    restoreCounts();
  }
  function initMotion() {
    var g = window.gsap, ST = window.ScrollTrigger;
    if (reduceMotion || !g) return;
    try {
      if (ST) g.registerPlugin(ST);
      var trig = function (t, start) { return ST ? {trigger: t, start: start || 'top 88%', once: true} : null; };
      g.from('.hero > .reveal', {opacity: 0, y: 18, duration: .6, stagger: .08, ease: 'power2.out'});
      g.utils.toArray('.kpi').forEach(function (card, i) {
        g.from(card, {opacity: 0, y: 24, duration: .5, delay: (i % 5) * .06, ease: 'power2.out', scrollTrigger: trig(card, 'top 96%')});
      });
      g.utils.toArray('.kpi [data-count]').forEach(function (n) {
        var target = Number(n.getAttribute('data-count'));
        if (!isFinite(target)) return;
        var o = {v: 0};
        g.to(o, {v: target, duration: 1.2, ease: 'power2.out', scrollTrigger: trig(n, 'top 96%'),
          onUpdate: function () { n.textContent = fnum(Math.round(o.v)); },
          onComplete: function () { n.textContent = fnum(target); }});
      });
      g.utils.toArray('main > section:not(.hero)').forEach(function (sec) {
        var parts = sec.querySelectorAll(':scope > .reveal');
        if (parts.length) g.from(parts, {opacity: 0, y: 26, duration: .6, stagger: .07, ease: 'power2.out', scrollTrigger: trig(sec, 'top 86%')});
      });
      if (document.querySelector('#scope-chart .bar')) {
        g.from('#scope-chart .bar', {scaleY: 0, transformOrigin: '50% 100%', duration: .7, stagger: .025, ease: 'power3.out', scrollTrigger: trig('#scope-chart', 'top 85%')});
      }
      if (document.querySelector('#flow .flow-step')) {
        g.from('#flow .flow-step', {opacity: 0, y: 14, duration: .45, stagger: .1, ease: 'power2.out', scrollTrigger: trig('#flow', 'top 90%')});
        g.from('#flow .flow-arrow', {opacity: 0, duration: .3, stagger: .1, delay: .25, scrollTrigger: trig('#flow', 'top 90%')});
      }
      if (ST) {
        var timer = null;
        window.__lpRefresh = function () { clearTimeout(timer); timer = setTimeout(function () { try { ST.refresh(); } catch (e) { clearMotion(); } }, 120); };
      }
      window.addEventListener('beforeprint', clearMotion);
    } catch (err) {
      clearMotion();
      if (window.console) console.warn('Hoạt ảnh bị tắt do lỗi:', err);
    }
  }
  initMotion();
  document.documentElement.setAttribute('data-ready', '1');
})();
"""


# ------------------------------------------------------------------ dựng trang

def build(job_dir: Path) -> Path:
    """Dựng `<job>/bao-cao.html` + `<job>/data/pair_<id>.js`. Trả đường dẫn file HTML."""
    job_dir = Path(job_dir)
    c = _collect(job_dir)
    c["job_name"] = job_dir.name
    c["has_goc_page"] = (job_dir / "loai-can-goc.html").is_file()
    c["has_layout"] = (job_dir / "bang-layout-loai-can.pdf").is_file()
    an, job = c["an"], c["job"]
    built = datetime.now().strftime("%d/%m/%Y %H:%M")

    # chi tiết từng cặp — xoá file cũ để không sót cặp của lần chạy trước
    data_dir = job_dir / "data"
    data_dir.mkdir(exist_ok=True)
    for f in data_dir.glob("pair_*.js"):
        f.unlink()
    for pid, detail in c["details"].items():
        (data_dir / f"pair_{pid}.js").write_text(
            f"window.__lpPair({json.dumps(pid)},{_json_for_js(detail)});\n", encoding="utf-8")

    systems_html, sys_codes = _systems(c)
    shifts = (an.get("plan_riser_shifts") or {})
    schematics = [{**{k: s.get(k) for k in ("id", "key", "group", "title", "verdict", "body", "body_change_pct",
                                            "table_old", "table_new", "n_cell_changes", "token_changes",
                                            "highlight_pdf")},
                   "transfers_old": len(s.get("transfers_old") or []), "transfers_new": len(s.get("transfers_new") or [])}
                  for s in an.get("schematics") or []]
    comp = c["comp"]
    data = {
        "page_size": PAGE_SIZE,
        "meta": {"job": job_dir.name, "built": built, "old_uri": _root_uri(str(job.get("old", ""))),
                 "new_uri": _root_uri(str(job.get("new", "")))},
        "labels": {"status": STATUS_LABEL, "status_color": STATUS_COLOR, "kind": KIND_LABEL, "release": RELEASE_LABEL,
                   "verdict": VERDICT_LABEL, "plot_error": PLOT_ERROR_LABEL, "tb_missing": TB_MISSING_LABEL,
                   "room_status": ROOM_STATUS, "dict_status": DICT_STATUS,
                   "zone": {"vung_ve": "Vùng vẽ", "khung_ten": "Khung tên"},
                   "src": {"t": "Lớp chữ", "s": "Chữ SHX", "o": "OCR", "x": "Xref"},
                   "region": {"them": "Tuyến / thiết bị thêm", "bot": "Tuyến / thiết bị bớt", "sua": "Tuyến / thiết bị dời, đổi hướng"},
                   "token_class": [list(x) for x in TOKEN_CLASS]},
        "sheets": c["sheets"],
        "rooms": [] if c["room_schedule"] else (an.get("rooms") or []),
        "sys_codes": sys_codes,
        "schematics": schematics,
        "shifts": shifts.get("new") or [],
        "dictionary": an.get("dictionary") or [],
        "cmp": {"plot_errors": c["plot_errors"], "missing_titleblock": c["missing_tb"],
                "name_mismatch": c["name_mismatch"], "pending_notes": c["pending"],
                "listed_old_missing_in_new": comp.get("listed_old_missing_in_new"),
                "number_gaps": comp.get("number_gaps"), "missing_sheets_of_set": comp.get("missing_sheets_of_set"),
                "broken_refs": comp.get("broken_refs"), "ocr_log": comp.get("ocr_log")},
    }

    def vendor(name: str) -> str:
        return (VENDOR_DIR / "gsap" / name).read_text(encoding="utf-8").replace("</script", "<\\/script")

    st = c["status"]
    n_schem = len(schematics)
    n_shift_new, n_shift_old = len(shifts.get("new") or []), len(shifts.get("old") or [])
    n_transfer = sum(s["transfers_new"] for s in schematics)
    n_hl = sum(1 for x in c["sheets"] if x["hl"])
    split_note = (f'<b>PDF hai bên (cũ | mới)</b> ({_n(c["n_split"])} tờ đang có file) = bản cũ bên trái, bản mới bên phải trên cùng một trang.'
                  if c["n_split"] else
                  "Liên kết <b>PDF hai bên (cũ | mới)</b> chỉ hiện ở tờ đã có file trong <code>pdf_split/</code> — lúc dựng báo cáo chưa có tờ nào.")
    cards_note = (f'<b>Ảnh cũ | mới từng điểm</b> ({_n(c["n_cards"])} tờ đang có file) = mỗi điểm thay đổi một cặp ảnh cắt cũ – mới.'
                  if c["n_cards"] else "Tờ kiến trúc: mây và ghi chú từng điểm nằm ngay trong PDF hai bên." if c.get("has_arch") else
                  "Liên kết <b>Ảnh cũ | mới từng điểm</b> chỉ hiện ở tờ đã có file trong <code>pdf_cards/</code> — lúc dựng báo cáo chưa có tờ nào.")
    takeoff_note = (f'<p><b>Khối lượng trên bản vẽ</b> ({_n(c["n_takeoff"])} tờ) = bấm chọn từng ống hoặc thiết bị để xem số đo, mở trong ngăn chi tiết của tờ.'
                    + (' <a href="khoi-luong.html" target="_blank" rel="noopener">Mọi bản vẽ và tổng theo hệ</a>' if c["has_takeoff"] else "")
                    + (f' {_e(c["fittings_note"])}' if c.get("fittings_note") else "")
                    + (' <a href="dien/index.html" target="_blank" rel="noopener">Bốc điện: thiết lập và duyệt</a>' if c["has_dien"] else "") + "</p>") if c["n_takeoff"] else ""
    if c.get("has_arch"):
        names = {"kiem-soat-kien-truc.html": "Kiểm soát thiết kế kiến trúc theo 5 nội dung", "kiem-soat-thiet-ke.pdf": "PDF cũ | mới có mây và ghi chú hai bên", "kiem-soat-kien-truc.xlsx": "Excel: điểm đổi, cửa, phòng"}
        takeoff_note = "<p><b>Kiến trúc</b> = " + " · ".join(f'<a href="{f}" target="_blank" rel="noopener">{names[f]}</a>' for f in c["has_arch"]) + "</p>" + takeoff_note
    if c.get("has_cad"):
        takeoff_note += '<p><b>Tệp CAD</b> (.dwg, .dxf) = <a href="so-sanh-cad.html" target="_blank" rel="noopener">So sánh CAD cũ và mới</a>'
        takeoff_note += ' · <a href="khoi-luong-cad.html" target="_blank" rel="noopener">Khối lượng từ CAD</a></p>' if c["has_cad_takeoff"] else "</p>"
    dictionary = an.get("dictionary") or []
    dict_st = Counter(d.get("status") for d in dictionary)
    nav = "".join(f'<a href="#{sid}"><span>{i + 1:02d}</span>{_e(title)}</a>' for i, (sid, title) in enumerate(SECTIONS))
    title = f"So sánh bản vẽ — {_set_name(job, 'old')} → {_set_name(job, 'new')}"

    parts = [f"""<!DOCTYPE html>
<html lang="vi">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{_e(title)}</title>
<style>{CSS}</style>
</head>
<body>
<nav class="topnav" aria-label="Mục lục báo cáo"><div class="topnav-in">
  <span class="brand">LP<i>SPEC</i> · QLTK</span><div class="navlinks">{nav}</div></div></nav>
<main>
<noscript><p>Trang cần JavaScript để hiện các bảng tra cứu. Phần tổng quan, cảnh báo, phạm vi và phương pháp vẫn đọc được.</p></noscript>
{_hero(c, built)}
{_alerts(c)}
{_scope(c)}
<section id="so-ban-ve">{_head(3)}
  <p class="lead reveal">Mỗi dòng là một cặp tờ cũ – mới, hoặc một tờ chỉ có ở một bộ ({_n(len(c["sheets"]))} dòng). Ba cột
    <b>SỬA / THÊM / BỎ</b> đếm chữ trong vùng vẽ (không tính khung tên); <b>% hình đổi</b> là phần mực khác nhau trong vùng vẽ.
    Lọc theo nhóm, loại tờ, khu, trạng thái; bấm tiêu đề cột để sắp xếp; bấm một dòng để mở ngăn chi tiết bên phải.</p>
  <div class="hl-legend reveal" id="hl-legend">
    <p><b>PDF tô sai khác</b> ({_n(n_hl)} tờ) = tờ MỚI giữ nguyên nét vẽ, chồng thêm khung màu ở từng chỗ khác bản cũ:</p>
    <ul>
      <li><span class="lg add"></span>xanh lá = chữ <b>THÊM</b></li>
      <li><span class="lg chg"></span>xanh dương = chữ <b>SỬA</b> (bấm khung thấy cũ → mới)</li>
      <li><span class="lg rem"></span>đỏ nét đứt = chữ bản cũ có mà bản mới <b>BỎ</b></li>
      <li><span class="lg geo"></span>tím nét đứt = <b>tuyến / thiết bị</b> đổi (đổi màu, độ đậm nét không tính)</li>
    </ul>
    <p>{split_note} {cards_note}</p>
    {takeoff_note}
  </div>
  <div class="reveal" id="grid-sheets"></div>
</section>
{_rooms(c)}
{systems_html}
<section id="so-do">{_head(6)}
  <p class="lead reveal">Bảng trên: {_n(n_schem)} sơ đồ nguyên lý đã ghép cặp. “Ô tầng×trục đổi” so bảng chéo tầng × trục dựng từ nhãn cỡ;
    “% gán tầng” cho biết bảng chéo đó đáng tin tới đâu (thấp thì đọc số ô đổi dè dặt). Bấm một dòng để xem từng ô đổi.</p>
  <div class="reveal" id="grid-schem"></div>
  <h3 class="reveal">Chuyển trục giữa hai mặt bằng kề tầng — bộ mới</h3>
  <p class="lead reveal"><span class="note-candidate">Ứng viên cần rà</span>Mỗi dòng là một mã trục có toạ độ dời quá dung sai giữa hai mặt bằng
    kề tầng của cùng dãy tờ, trong khi phần lớn nhãn khác đứng yên: {_n(n_shift_new)} ứng viên ở bộ mới (bộ cũ: {_n(n_shift_old)});
    trên chính các sơ đồ nguyên lý của bộ mới phát hiện {_n(n_transfer)} ứng viên. Đây là gợi ý chỗ cần mở bản vẽ ra xem, chưa phải kết luận.</p>
  <div class="reveal" id="grid-shifts"></div>
</section>
<section id="day-du">{_head(7)}
  <p class="lead reveal">Hồ sơ bộ mới có đủ và sạch chưa: mỗi thẻ là một phép kiểm, con số trên thẻ là số dòng tìm thấy.
    Phép kiểm danh mục chỉ đáng tin khi danh mục đọc ra được nhiều số hiệu — xem các con số đối chứng ngay dưới đây.</p>
  <div class="facts reveal">{_completeness_summary(c)}</div>
  <div class="tabs reveal" id="cmp-tabs"></div>
</section>
<section id="tu-dien">{_head(8)}
  <p class="lead reveal"><span class="note-candidate">Ứng viên cần rà</span>Mã → diễn giải nhặt từ tờ ký hiệu / ghi chú chung của chính hồ sơ:
    {_n(len(dictionary))} mã, trong đó {_n(dict_st.get("moi", 0))} mới, {_n(dict_st.get("bo", 0))} bỏ, {_n(dict_st.get("sua", 0))} sửa diễn giải.
    Luật nhặt là “mã in hoa ngắn + dòng chữ cùng hàng bên phải” nên có dòng nhặt nhầm tiêu đề bảng — dùng để tra, không dùng để kết luận.</p>
  <div class="reveal" id="grid-dict"></div>
</section>
{_method(c)}
</main>
<div id="scrim" hidden></div>
<aside id="drawer" role="dialog" aria-modal="true" aria-labelledby="dw-title" tabindex="-1" hidden>
  <div class="dw-head"><div id="dw-headtext"></div><button type="button" class="btn" id="dw-close">Đóng ✕</button></div>
  <div class="dw-body" id="dw-body"></div>
</aside>
<script type="application/json" id="lp-data">{_json_for_html(data)}</script>
<script id="lp-gsap">{vendor("gsap.min.js")}</script>
<script id="lp-scrolltrigger">{vendor("ScrollTrigger.min.js")}</script>
<script id="lp-app">{JS}</script>
</body>
</html>
"""]
    out = job_dir / "bao-cao.html"
    out.write_text("".join(parts), encoding="utf-8")
    return out
