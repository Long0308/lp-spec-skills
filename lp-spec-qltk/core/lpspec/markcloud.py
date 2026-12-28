"""MÂY ĐÁNH DẤU (revision cloud) ngay trên bản vẽ — sơ đồ nguyên lý, sơ đồ hệ thống, mặt bằng.

Một cặp tờ -> một file `<job>/pdf_cloud/<khoá>.pdf`:
    trang 1   tờ MỚI nguyên vector + mây quanh từng điểm thay đổi + số điểm + chữ "đổi gì"
    trang 2   tờ CŨ nguyên vector + mây ở đúng chỗ tương ứng (điểm có chữ bị sửa / bị bỏ / đổi nét)
    trang 3+  bảng kê từng điểm: loại, chữ cũ -> chữ mới, thiết bị gần nhất

Giải thuật (tất định):
  1. Điểm thay đổi = `cards.cluster(cards.collect_items(diff))` — cùng bộ gom với thẻ từng điểm, nên số điểm trên mây
     trùng số trang thẻ.
  2. Mỗi điểm một mây = chú thích PDF kiểu Polygon có viền mây (đọc được trong danh sách markup của Bluebeam / Acrobat),
     màu theo loại từ MỘT bảng dùng chung mọi bộ môn (`marker.palette`, profiles/tokens.json › marker): xanh dương = có SỬA hoặc lẫn nhiều loại ·
     xanh lá = chỉ THÊM · đỏ = chỉ BỎ · tím = chỉ đổi tuyến / thiết bị · xanh đậm = mây do THIẾT KẾ khoanh mà không thấy đổi chữ hay tuyến bên trong.
     Mỗi điểm còn một SỐ TRÒN nền đặc chữ trắng (mặc định đỏ) ở góc mây — chú thích Circle, cùng số với bảng kê và thẻ từng điểm.
  3. Nhãn của mỗi mây là chú thích FreeText: bấm vào là SỬA ĐƯỢC chữ, kéo, đổi cỡ, xoá trong Acrobat / Bluebeam / Foxit.
     Nội dung lưu dạng Unicode nên tiếng Việt có dấu giữ nguyên (đã thử PyMuPDF 1.27.1). Mây cũng là chú thích nên sửa được.
     Nhãn đứng xa mây thì có một chú thích Line dẫn về mây. Vẽ qua `marker.pdf_mark` — cùng lõi với tờ kiến trúc (arch.draw).
     Tiêu đề và chú giải màu nằm trong DẢI TRẮNG nối thêm phía trên tờ, không đè lên khung bản vẽ; cỡ chữ tăng theo khổ giấy.
  4. Điểm được gắn với MÃ THIẾT BỊ gần nhất (lõi `equipment`) nếu có trong bán kính.

Chú thích "AutoCAD SHX Text" của file gốc không được chép sang, để danh sách markup chỉ còn mây của phép so sánh.
"""
from __future__ import annotations

import json
import os
from collections import Counter
from pathlib import Path

import pymupdf

from . import cards, equipment, fastpdf, marker
from .diff import cloud_text, geo_text

PAD = 7.0               # pt — mây rộng hơn khung điểm ngần này
CLOUD_W = 1.4           # bề dày nét mây
CLOUD_N = 2             # độ phồng của cung mây (tham số `clouds` của PyMuPDF)
BULGE = 9.0             # pt — nhãn đặt cách khung mây ngần này để không đè lên cung mây
LABEL_PT = 6.5          # cỡ chữ nhãn trên tờ A3; tờ lớn hơn thì tăng theo căn bậc hai của khổ giấy (A1: 9,2)
BAND = 44.0             # bề cao dải tiêu đề trên tờ A3; tờ lớn hơn thì tăng theo khổ giấy
LABEL_MAX = 46          # số ký tự tối đa của dòng "đổi gì" trên tờ
INK = (0x0A / 255, 0x25 / 255, 0x40 / 255)
DIM = (0x5C / 255, 0x67 / 255, 0x95 / 255)
WHITE = (1, 1, 1)
KIND_VI = cards.KIND_VI
DISCIPLINE = "co_dien"


def kind_color(kind: str, system: str | None = None) -> tuple:
    """Màu mây của một loại điểm (0..1), từ bảng dùng chung marker.palette; cơ điện chia theo hệ khi hồ sơ khai scheme.co_dien = "systems"."""
    return marker.rgb(marker.colors(kind, system, DISCIPLINE)["frame"])


def text_color(kind: str) -> tuple:
    return marker.rgb(marker.colors(kind, None, DISCIPLINE)["text"])


def legend() -> list:
    return [(kind_color("sua"), "có SỬA"), (kind_color("them"), "chỉ THÊM"), (kind_color("bo"), "chỉ BỎ"), (kind_color("net"), "chỉ đổi tuyến / thiết bị"), (kind_color("may"), "khung thẳng: mây thiết kế khoanh đợt này")]
_ARIAL = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts" / "arial.ttf"


def point_kind(point: dict) -> str:
    """Loại của một điểm: 'them' / 'bo' nếu chỉ có một loại chữ, 'net' nếu chỉ đổi nét, còn lại 'sua'."""
    kinds = {i["kind"] for i in point["items"]}
    if not kinds:
        return "net" if point["geo"] else "may"
    return next(iter(kinds)) if len(kinds) == 1 else "sua"


def describe(point: dict, limit: int = LABEL_MAX) -> str:
    rows = cards.summarize(point["items"])
    if not rows:
        return geo_text(point["geo"]).split(" (")[0] if point["geo"] else cloud_text(point["clouds"][0]) + ": xem bằng mắt"
    first = f"{KIND_VI[rows[0]['kind']]}: " + cards.line_of(rows[0], limit=limit // 2 if rows[0]["kind"] == "sua" else limit)
    return first + (f"  (+{len(rows) - 1} dòng)" if len(rows) > 1 else "")


def old_box(point: dict) -> list[float] | None:
    """Khung của điểm trên tờ CŨ: hợp các chỗ chữ cũ (sửa, bỏ) và vùng nét; None nếu điểm chỉ có chữ thêm mới."""
    boxes = [i["box_old"] for i in point["items"] if i["kind"] in ("sua", "bo")] + [g["box_old"] for g in point["geo"]]
    if not point["items"] and not point["geo"]:
        boxes = [c["box_old"] for c in point["clouds"]]
    if not boxes:
        return None
    b = list(boxes[0])
    for o in boxes[1:]:
        b = [min(b[0], o[0]), min(b[1], o[1]), max(b[2], o[2]), max(b[3], o[3])]
    return b


def plan_points(pair: dict, eq_old: list | None = None, eq_new: list | None = None) -> tuple[list[dict], dict]:
    """Danh sách điểm của một cặp tờ kèm loại, mô tả, thiết bị gần nhất. Không mở PDF — dùng được cho bảng dữ liệu."""
    diff = pair.get("diff") or {}
    items, meta = cards.collect_items(diff, (pair.get("new") or {}).get("strip_x0"))
    points = cards.cluster(items, meta["clouds"], meta["not_listed"], meta["size"])
    for p in points:
        p["kind"] = point_kind(p)
        p["label"] = describe(p)
        p["box_old"] = old_box(p)
        tag = equipment.nearest_tag(eq_new or [], p["box"])
        if not tag and p["box_old"]:
            tag = equipment.nearest_tag(eq_old or [], p["box_old"])
        p["equipment"] = tag
        p["count"] = dict(Counter(i["kind"] for i in p["items"]))
        if p["geo"]:
            p["count"]["net"] = len(p["geo"])
        if p["kind"] == "may":
            p["count"]["may"] = 1
    return points, meta


def _clip(box, rect, pad=PAD):
    r = pymupdf.Rect(box[0] - pad, box[1] - pad, box[2] + pad, box[3] + pad) & rect
    return None if r.is_empty or r.width < 4 or r.height < 4 else r


def _cloud(page, r, color, content: str, subject: str):
    return marker.pdf_frame(page, r, color, width=CLOUD_W, clouds=CLOUD_N, content=content, subject=subject)


def _label(page, r, no: int, text: str, color, font, taken: list, bounds, size: float = LABEL_PT):
    """Nhãn của một mây = chú thích FreeText sửa được, đặt quanh mây ở chỗ trống đầu tiên; xa mây thì có đường dẫn (marker.pdf_label). Giữ chữ ký cũ cho caddiff."""
    return marker.pdf_label(page, r, no, text, color, font, taken, bounds, size, gap=BULGE)


def _copy_page(out, path: Path):
    """Chép trang đầu của một bản vẽ sang file ra, đã khử xoay, không kèm chú thích gốc."""
    with pymupdf.open(path) as src:
        if src[0].rotation:
            src[0].remove_rotation()
        out.insert_pdf(src, from_page=0, to_page=0, annots=False)
    page = out[-1]
    if _ARIAL.is_file():
        page.insert_font(fontname="lpuni", fontfile=str(_ARIAL))
    return page


def sheet_scale(w: float, h: float) -> float:
    """1 với A3 trở xuống, 2 với A1: chữ ghi chú phải lớn theo khổ giấy thì xem cả tờ mới đọc được."""
    return max(1.0, min(w, h) / 842.0)


def banner_page(out, path: Path):
    """Trang mới = dải trắng cho tiêu đề + bản vẽ gốc nguyên vector ở dưới. Trả (trang, bề cao dải); toạ độ bản vẽ cộng thêm bề cao dải."""
    with pymupdf.open(path) as src:
        if src[0].rotation:
            src[0].remove_rotation()
        w, h = src[0].rect.width, src[0].rect.height
        band = BAND * sheet_scale(w, h)
        page = out.new_page(width=w, height=h + band)
        page.show_pdf_page(pymupdf.Rect(0, band, w, h + band), src, 0)
    if _ARIAL.is_file():
        page.insert_font(fontname="lpuni", fontfile=str(_ARIAL))
    return page, band


def banner(page, band: float, head: str, legend: list, note: str, font):
    """Tiêu đề và chú giải [(màu, chữ)] trong dải trắng. Dài quá bề ngang thì thu cỡ chữ cho vừa, không cắt chữ."""
    s, w = band / BAND, page.rect.width - 28
    kw = {"fontname": "lpuni"} if _ARIAL.is_file() else {"fontname": "helv"}
    fs = min(10.5 * s, 10.5 * s * w / max(font.text_length(head, 10.5 * s), 1))
    page.insert_text((14, 16 * s), head, fontsize=fs, color=INK, **kw)
    long = sum(font.text_length(t, 1) + 2.6 for _, t in legend) + font.text_length(note, 1)
    fs = min(8.0 * s, w / max(long, 1))
    x, y = 14.0, 33 * s
    for color, text in legend:
        page.draw_rect(pymupdf.Rect(x, y - fs * 0.8, x + fs, y + fs * 0.1), color=color, width=1.1 * s)
        page.insert_text((x + fs * 1.35, y), text, fontsize=fs, color=INK, **kw)
        x += font.text_length(text, fs) + fs * 2.6
    page.insert_text((x, y), note, fontsize=fs, color=DIM, **kw)
    page.draw_line((0, band - 1), (page.rect.width, band - 1), color=DIM, width=0.6)


LEGEND = legend()          # bảng mặc định lúc nạp (caddiff, tests); lúc vẽ gọi legend() để theo bảng màu của hồ sơ


def _draw_side(page, band: float, points: list[dict], side: str, font, head: str, clouds=()):
    bounds = page.rect + (4, band + 1, -4, -4)
    sheet = page.rect + (0, band, 0, 0)
    down = lambda b: [b[0], b[1] + band, b[2], b[3] + band]
    size = LABEL_PT * (band / BAND) ** 0.5
    taken, n = [], 0
    helv = page.insert_font(fontname="helv")               # phông cho con số trong số tròn
    for c in clouds:                                       # mây do thiết kế khoanh đợt này: khung thẳng, nét dày
        r = _clip(down(c["box"] if side == "new" else c["box_old"]), sheet, pad=PAD + 5)
        if r is None:
            continue
        a = page.add_rect_annot(r)
        a.set_colors(stroke=kind_color("may"))
        a.set_border(width=2.4)
        a.set_info(title="lp-spec-qltk", subject="mây thiết kế", content=cloud_text(c))
        a.update()
    for p in points:
        box = p["box"] if side == "new" else p["box_old"]
        if box is None:
            continue
        r = _clip(down(box), sheet)
        if r is None:
            continue
        rows = cards.summarize(p["items"])
        content = f"Điểm {p['no']} · " + " · ".join(f"{KIND_VI[k]} {v}" for k, v in p["count"].items())
        if p["equipment"]:
            content += f" · thiết bị {p['equipment']}"
        content += "".join(f"\n{cloud_text(c)}" for c in p["clouds"]) + (f"\n{geo_text(p['geo'])}" if p["geo"] else "")
        content += "\n" + "\n".join(cards.line_of(x, limit=120) for x in rows[:12])
        marker.pdf_mark(page, r, p["no"], p["kind"], p["label"] if side == "new" else "", font, taken, bounds, size=size, width=CLOUD_W, clouds=CLOUD_N,
                        content=content, subject=KIND_VI[p["kind"]], font_xref=helv, system=p.get("system"), discipline=DISCIPLINE)
        n += 1
    banner(page, band, head, legend(), "Số tròn = số điểm, trùng số trang trong thẻ từng điểm; bảng kê ở trang sau.", font)
    return n


def _list_pages(out, points: list[dict], head: dict):
    lines = []
    for p in points:
        cnt = " · ".join(f"{KIND_VI[k]} {v}" for k, v in p["count"].items())
        lines.append((True, p["kind"], f"Điểm {p['no']}   {cnt}" + (f"   ·   thiết bị gần nhất: {p['equipment']}" if p["equipment"] else "")))
        rows = cards.summarize(p["items"])
        for r in rows[:5]:
            lines.append((False, r["kind"], f"{KIND_VI[r['kind']]:<5} {cards.line_of(r, limit=110)}"))
        if len(rows) > 5:
            lines.append((False, "", f"      … còn {len(rows) - 5} dòng, xem thẻ từng điểm"))
        if p["geo"]:
            lines.append((False, "net", "      " + geo_text(p["geo"])))
        for c in p["clouds"]:
            lines.append((False, "may", "      " + cloud_text(c) + ("" if rows or p["geo"] else ": không thấy đổi chữ hay tuyến trong mây, cần xem bằng mắt")))
    per, n_pages = 64, 0
    for start in range(0, len(lines), per):
        pg = out.new_page(width=1190, height=842)
        n_pages += 1
        kw = {"fontname": "lpuni"} if _ARIAL.is_file() else {"fontname": "helv"}
        if _ARIAL.is_file():
            pg.insert_font(fontname="lpuni", fontfile=str(_ARIAL))
        pg.insert_text((36, 34), f"{head['key']} — bảng kê {len(points)} điểm thay đổi   |   CŨ {head['old_file']}  →  MỚI {head['new_file']}",
                       fontsize=11, color=INK, **kw)
        y = 56
        for is_head, kind, text in lines[start:start + per]:
            color = text_color(kind) if is_head else INK
            if is_head:                                    # số tròn đầu dòng, cùng số và cùng màu với số tròn trên mây
                no = text.split()[1]
                c = marker.colors(kind, None, DISCIPLINE)
                pg.draw_circle((42, y - 3), 6.5, color=None, fill=marker.rgb(c["badge_fill"]))
                fz = 7 if len(no) < 2 else 6 if len(no) < 3 else 5
                pg.insert_text((42 - marker._helv().text_length(no, fz) / 2, y - 3 + fz * 0.36), no, fontsize=fz, color=marker.rgb(c["badge_text"]), fontname="helv")
            pg.insert_text((54, y), text, fontsize=9 if is_head else 8, color=color, **kw)
            y += 12
    return n_pages


def build_pair(pair: dict, old_root: str, new_root: str, job_dir: str, eq_old: list | None = None, eq_new: list | None = None) -> dict:
    """Dựng file mây cho một cặp tờ. Trả về bản ghi cho pdf_cloud/index.json."""
    from .pipeline import safe_name
    key = pair["key"]
    out = {"key": key, "error": "", "n_points": 0}
    diff = pair.get("diff") or {}
    if not diff.get("text") or diff.get("error"):
        out["error"] = "chưa có kết quả so sánh"
        return out
    if diff.get("broken_plot"):
        out["error"] = "tờ in hỏng — không định vị được từng điểm"
        return out
    points, _meta = plan_points(pair, eq_old, eq_new)
    if not points:
        out["error"] = "không có điểm thay đổi nào trong vùng vẽ"
        return out
    job = Path(job_dir)
    (job / "pdf_cloud").mkdir(exist_ok=True)
    font = pymupdf.Font(fontfile=str(_ARIAL)) if _ARIAL.is_file() else pymupdf.Font("helv")
    head = {"key": key, "old_file": pair["old"]["file"], "new_file": pair["new"]["file"]}
    doc = pymupdf.open()
    pn, band = banner_page(doc, Path(new_root) / pair["new"]["rel"])
    n_new = _draw_side(pn, band, points, "new", font, f"{key} — BẢN MỚI {head['new_file']} — {len(points)} điểm thay đổi so với {head['old_file']}", _meta["clouds"])
    po, band = banner_page(doc, Path(old_root) / pair["old"]["rel"])
    n_old = _draw_side(po, band, points, "old", font, f"{key} — BẢN CŨ {head['old_file']} — chỗ tương ứng của các điểm có chữ bị sửa, bị bỏ hoặc đổi tuyến / thiết bị", _meta["clouds"])
    n_list = _list_pages(doc, points, head)
    name = f"{safe_name(key)}.pdf"
    fastpdf.searchable(doc)
    doc.save(job / "pdf_cloud" / name, garbage=3, deflate=True)
    doc.close()
    out.update({"file": f"pdf_cloud/{name}", "n_points": len(points), "n_clouds_new": n_new, "n_clouds_old": n_old,
                "pages": 2 + n_list, "group": pair.get("group", ""), "kind": pair.get("kind", ""),
                "by_kind": dict(Counter(p["kind"] for p in points)),
                "n_with_equipment": sum(1 for p in points if p["equipment"]),
                "bytes": (job / "pdf_cloud" / name).stat().st_size})
    return out
