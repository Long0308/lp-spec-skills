# -*- coding: utf-8 -*-
"""BẢN SHOP DẠNG CAD THEO MẪU CỦA NHÀ THẦU: một mô-đun hàm, dùng chung cho mọi bộ môn (điện, ống, kiến trúc).

BA TẦNG TUỲ CHỈNH, tầng sau đè tầng trước:
  1. profiles/tokens.json, khối `cad`      quy định của nhà thầu: khổ giấy, lề, khung tên, cỡ chữ, kiểu chữ, dãy tỉ lệ, bảng nét in
  2. <job>/du-an.json, khối `cad`          quy định riêng của dự án (profile dự án ghi đè)
  3. <job>/cad-shop.json                   thiết lập của hồ sơ: {"default": {...}, "sheets": {"<khoá tờ>": {...}}}
                                           mỗi mục nhận: paper, scale, title, no, rev, date, notes, title_block {ô: giá trị}, std {đè quy định}

HÀM
  standard(over)                     quy định đang dùng, có thể đè thêm
  settings(job) · save_settings(job, data) · sheet_options(data, key, side)
  paper_of(w, h) · drawing_area(paper) · group_of(paper)
  fit(page_mm, scale, extent, paper=, force_scale=)   CHỐT khổ giấy và tỉ lệ: người ép thì theo người; không thì giữ tỉ lệ thiết kế,
                                                      không lọt thì tăng khổ tới A0, hết khổ mới hạ tỉ lệ theo dãy chuẩn
  new_document() · layer() · text_style() · text_attribs() · text_height() · text_width() · fit_lines()
  title_block(doc, paper)            khối khung bản vẽ và khung tên: dựng theo `title_block_rows`, hoặc lấy khối riêng của dự án từ tệp DXF
  title_block_overflow(doc)          dòng chữ nào trong khung tên tràn ô
  add_layout(doc, plan, head, name=, frozen=, keyplan=)   một tờ: trang in, khung tên, khung nhìn khoá đúng tỉ lệ (ẩn lớp theo tờ), tiêu đề, ghi chú, mặt bằng vị trí
  add_cover() · add_table()          tờ bìa; bảng kẻ ô (danh mục bản vẽ, bảng ký hiệu)
  dim_style() · add_dims() · add_note() · add_dot()   kích thước, chữ, chấm hộp nối trong Model, cỡ theo tỉ lệ
  symbol_library() · import_symbols() · symbol_views() · symbol_fit() · add_symbol()   ký hiệu thiết bị là khối chèn lấy từ thư viện khối CAD, xoay và thu phóng cho trùng hình thiết kế
  visible_outline(block)             như block_outline nhưng chỉ nét đang hiện (khối động nhiều trạng thái)
  read_legend(doc) · legend_key() · legend_names(library) · legend_block(names, text)   bảng KÝ HIỆU – MÔ TẢ của bộ shop nhà thầu: đọc từng dòng (khối, nét, màu), chuẩn hoá mô tả để tra khối
  conduit_linetype(doc, size) · linetype_scale(doc, scale)   kiểu nét phức mang tên cỡ ống (gạch, chữ cỡ ống, gạch) và ltscale của đối tượng dùng nó
  save(doc, path) · converter() · convert(src, out) · convert_many(pairs)
  plot(dwg, pdf, layout) · style_sheet_installed()   in thử một layout ra PDF bằng AutoCAD
  bundle_status() · install_style_sheet()            bộ mẫu đi kèm skill có đủ không; chép bảng nét in vào AutoCAD
  read_back(path)                    đọc lại tệp đã ghi để nghiệm thu

Model luôn vẽ 1:1 bằng milimét. Chữ và ký hiệu chú thích trong Model cao bằng cỡ trên giấy nhân tỉ lệ.
"""
from __future__ import annotations

import json
import math
import os
import shutil
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .config import PROFILE_DIR, _merge, tokens

ORDER = ("A4", "A3", "A2", "A1", "A0")
ROLES = ("small", "mid", "large")
LOCKED = 16384                                                        # cờ khung nhìn: khoá tỉ lệ
SETTINGS = "cad-shop.json"
SHEET_KEYS = ("paper", "scale", "title", "no", "rev", "date", "notes", "title_block", "std")


# ------------------------------------------------------------------ quy định và thiết lập của hồ sơ
def standard(over: dict | None = None) -> dict:
    """Khối `cad` của profile đang dùng (đã gồm phần dự án ghi đè); `over` đè thêm lên trên."""
    std = tokens().get("cad")
    if not std:
        raise KeyError("profile chưa có khối 'cad' (quy định bản vẽ CAD của nhà thầu)")
    return _merge(std, over) if over else std


def _check(entry: dict, where: str, std: dict) -> None:
    extra = set(entry) - set(SHEET_KEYS)
    if extra:
        raise ValueError(f"{where}: mục lạ {sorted(extra)}; chỉ nhận {list(SHEET_KEYS)}")
    if entry.get("paper") and entry["paper"] not in std["paper"]:
        raise ValueError(f"{where}: khổ '{entry['paper']}' không có trong quy định, chỉ có {list(std['paper'])}")
    if "scale" in entry and entry["scale"] is not None and (not isinstance(entry["scale"], (int, float)) or entry["scale"] <= 0):
        raise ValueError(f"{where}: tỉ lệ phải là mẫu số dương, ví dụ 100 cho 1:100")
    for key in ("title_block", "std"):
        if key in entry and not isinstance(entry[key], dict):
            raise ValueError(f"{where}: '{key}' phải là một bảng khoá, giá trị")
    if "notes" in entry and not isinstance(entry["notes"], list):
        raise ValueError(f"{where}: 'notes' phải là danh sách dòng ghi chú")


def settings(job_dir: Path) -> dict:
    """Thiết lập CAD của hồ sơ (<job>/cad-shop.json). Chưa có tệp thì trả khung trống."""
    path = Path(job_dir) / SETTINGS
    data = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    return {"default": data.get("default") or {}, "sheets": data.get("sheets") or {}}


def save_settings(job_dir: Path, data: dict) -> dict:
    """Thay TOÀN BỘ thiết lập CAD của hồ sơ. Sai khổ, sai tỉ lệ, mục lạ thì từ chối và không ghi."""
    if not isinstance(data, dict) or set(data) - {"default", "sheets"}:
        raise ValueError("thiết lập CAD chỉ gồm hai mục: 'default' và 'sheets'")
    clean = {"default": data.get("default") or {}, "sheets": data.get("sheets") or {}}
    std = standard()
    _check(clean["default"], "default", standard(clean["default"].get("std")))
    for key, entry in clean["sheets"].items():
        if not isinstance(entry, dict):
            raise ValueError(f"sheets.{key}: phải là một bảng khoá, giá trị")
        _check(entry, f"sheets.{key}", _merge(std, _merge(clean["default"].get("std") or {}, entry.get("std") or {})))
    (Path(job_dir) / SETTINGS).write_text(json.dumps(clean, ensure_ascii=False, indent=1), encoding="utf-8")
    return clean


def sheet_options(data: dict, key: str, side: str = "") -> dict:
    """Thiết lập áp cho một tờ: default, rồi sheets[khoá], rồi sheets[khoá@bộ] (ví dụ 'E-10105-ZNA@new')."""
    out = dict(data.get("default") or {})
    for name in (key, f"{key}@{side}"):
        out = _merge(out, (data.get("sheets") or {}).get(name) or {})
    return out


# ------------------------------------------------------------------ khổ giấy và tỉ lệ
def paper_of(w_mm: float, h_mm: float, std: dict | None = None) -> str:
    """Khổ A của một tờ nằm ngang hay dọc: khổ sát nhất nếu lệch dưới 3 %, không thì khổ nhỏ nhất chứa được tờ."""
    std = std or standard()
    long, short = max(w_mm, h_mm), min(w_mm, h_mm)
    near = min(ORDER, key=lambda p: abs(std["paper"][p][0] - long) + abs(std["paper"][p][1] - short))
    if abs(std["paper"][near][0] - long) <= .03 * long and abs(std["paper"][near][1] - short) <= .03 * short:
        return near
    return next((p for p in ORDER if std["paper"][p][0] >= long and std["paper"][p][1] >= short), "A0")


def group_of(paper: str, std: dict | None = None) -> str:
    """Nhóm khổ dùng chung cỡ chữ và kiểu: A4 · A3-A2-A1 · A0."""
    return (std or standard())["group"][paper]


def drawing_area(paper: str, std: dict | None = None) -> tuple:
    """(x0, y0, x1, y1) vùng vẽ trên giấy, mm. Khung tên riêng của dự án thì theo `area` khai kèm; không thì khổ trừ lề đóng tập, lề, khung tên."""
    std = std or standard()
    custom = (std.get("custom_title_block") or {}).get(paper) or {}
    if custom.get("area"):
        return tuple(custom["area"])
    w, h, bind, margin, strip = std["paper"][paper]
    return bind, margin, w - margin - strip, h - margin


def view_box(paper: str, std: dict | None = None) -> tuple:
    """(x0, y0, x1, y1) khung nhìn trên giấy: vùng vẽ trừ khe và dải dưới dành cho tiêu đề bản vẽ chính."""
    std = std or standard()
    x0, y0, x1, y1 = drawing_area(paper, std)
    pad = std["viewport_pad_mm"]
    return x0 + pad, y0 + pad + std["title_room_mm"], x1 - pad, y1 - pad


def fit(page_mm: tuple, scale: float, extent: tuple | None = None, std: dict | None = None, paper: str | None = None, force_scale: float | None = None) -> dict:
    """Chốt khổ giấy và tỉ lệ của bản shop.

    page_mm: khổ tờ thiết kế (rộng, cao). scale: mẫu số tỉ lệ thiết kế. extent: (x0, y0, x1, y1) phần vẽ trong Model, mm thật.
    paper / force_scale: người ép khổ hoặc tỉ lệ thì dùng đúng giá trị đó, phần vẽ không lọt chỉ ghi cảnh báo.
    Không ép: giữ khổ và tỉ lệ thiết kế; không lọt thì tăng khổ tới A0; vẫn không lọt thì hạ tỉ lệ theo dãy chuẩn.
    """
    std = std or standard()
    base = paper_of(*page_mm, std)
    k0 = force_scale or scale
    if not k0 or k0 <= 0:
        raise ValueError("chưa có tỉ lệ của tờ, không chốt được layout")
    room = lambda p: (view_box(p, std)[2] - view_box(p, std)[0], view_box(p, std)[3] - view_box(p, std)[1])
    if extent:
        ext = extent
    else:                                                              # tờ chưa có gì để đo: lấy phần giữa tờ vừa bằng khung nhìn của khổ thiết kế
        cx, cy, (rw, rh) = page_mm[0] * k0 / 2, page_mm[1] * k0 / 2, room(paper or base)
        ext = (cx - rw * k0 / 2, cy - rh * k0 / 2, cx + rw * k0 / 2, cy + rh * k0 / 2)
    need = lambda k: ((ext[2] - ext[0]) / k, (ext[3] - ext[1]) / k)
    ok = lambda p, k: need(k)[0] <= room(p)[0] + 1e-6 and need(k)[1] <= room(p)[1] + 1e-6
    papers = [paper] if paper else list(ORDER[ORDER.index(base):])
    chosen, k = next(((p, k0) for p in papers if ok(p, k0)), (None, k0))
    notes = []
    if chosen is None and (force_scale or paper):                      # người đã ép: không tự đổi nữa
        chosen = papers[-1]
        if force_scale or not _ladder(std, k0):
            notes.append(f"phần vẽ {need(k)[0]:.0f} x {need(k)[1]:.0f} mm không lọt khung nhìn {room(chosen)[0]:.0f} x {room(chosen)[1]:.0f} mm của khổ {chosen} ở 1:{k:g}")
        else:
            k = next((s for s in _ladder(std, k0) if ok(chosen, s)), _ladder(std, k0)[-1])
    elif chosen is None:
        chosen = "A0"
        k = next((s for s in _ladder(std, k0) if ok("A0", s)), _ladder(std, k0)[-1])
    if paper:
        notes.append(f"khổ {chosen} do người đặt" + (f", thiết kế là {base}" if chosen != base else ""))
    elif chosen != base:
        notes.append(f"tăng khổ {base} lên {chosen}: phần vẽ không lọt vùng vẽ ở 1:{k0:g}")
    if force_scale:
        notes.append(f"tỉ lệ 1:{k:g} do người đặt" + (f", thiết kế là 1:{scale:g}" if scale and scale != k else ""))
    elif k != k0:
        notes.append(f"hạ tỉ lệ 1:{k0:g} xuống 1:{k:g}: phần vẽ không lọt khổ {chosen}")
    if k not in std["scales"]:
        notes.append(f"tỉ lệ 1:{k:g} nằm ngoài dãy tỉ lệ của tiêu chuẩn")
    elif k > std["scale_floor"]:
        notes.append(f"tỉ lệ 1:{k:g} nhỏ hơn 1:{std['scale_floor']}, tiêu chuẩn không khuyến khích")
    return {"paper": chosen, "scale": k, "design_paper": base, "design_scale": scale, "extent": [round(v, 1) for v in ext],
            "need_mm": [round(v, 1) for v in need(k)], "room_mm": [round(v, 1) for v in room(chosen)], "fits": ok(chosen, k), "notes": notes}


def _ladder(std: dict, scale: float) -> list:
    """Các tỉ lệ nhỏ hơn `scale` trong dãy chuẩn, theo thứ tự thử; hết dãy thì giữ nguyên tỉ lệ đang có."""
    return [s for s in sorted(std["scales"]) if s > scale] or [scale]


# ------------------------------------------------------------------ tài liệu, lớp, kiểu chữ
def template_path(std: dict | None = None) -> Path | None:
    """Tệp mẫu rút gọn: đường dẫn tuyệt đối, hoặc tương đối so với thư mục profiles."""
    name = (std or standard()).get("template")
    if not name:
        return None
    path = Path(name) if Path(name).is_absolute() else PROFILE_DIR / name
    return path if path.is_file() else None


def new_document(std: dict | None = None):
    """Tài liệu mới trên bộ mẫu rút gọn của nhà thầu. Thiếu tệp mẫu thì dựng tài liệu trống, lớp và kiểu chữ sẽ tạo theo profile."""
    import ezdxf
    path = template_path(std)
    doc = ezdxf.readfile(path) if path else ezdxf.new("R2018", setup=True)
    doc.units = ezdxf.units.MM
    doc.header["$MEASUREMENT"] = 1
    return doc


def layer(doc, name: str, color: int = 7, weight: int = 15, table: dict | None = None) -> dict:
    """Thuộc tính đặt đối tượng lên một lớp; lớp chưa có thì tạo theo bảng `table` {tên: [màu, nét]} hoặc màu, nét đưa vào."""
    if name not in doc.layers:
        c, w = (table or {}).get(name) or (color, weight)
        doc.layers.add(name, color=c, lineweight=w)
    return {"layer": name}


def text_height(paper: str, role: str = "small", std: dict | None = None) -> float:
    """Chiều cao chữ trên giấy, mm. role: small (chữ thể hiện, tag, kích thước) · mid (tên trục, tiêu đề bảng) · large (tiêu đề bản vẽ)."""
    std = std or standard()
    return std["text_mm"][group_of(paper, std)][ROLES.index(role)]


def text_style(doc, paper: str, role: str = "small", std: dict | None = None) -> str:
    """Tên kiểu chữ của mẫu cho khổ và vai trò; mẫu thiếu kiểu thì tạo theo phông và bề rộng trong profile."""
    std = std or standard()
    h = text_height(paper, role, std)
    name = std["style"]["small"][group_of(paper, std)] if role == "small" else std["style"]["title"].format(h=h)
    if name not in doc.styles:
        doc.styles.add(name, font=std["font"]).dxf.width = std["text_width"]
    return name


def text_attribs(doc, paper: str, role: str = "small", std: dict | None = None) -> dict:
    """Thuộc tính của một dòng chữ theo mẫu: kiểu chữ của khổ và hệ số bề rộng. Thiếu hệ số thì AutoCAD vẽ chữ rộng 1,0 dù kiểu chữ ghi 0,85."""
    std = std or standard()
    return {"style": text_style(doc, paper, role, std), "width": std["text_width"]}


def text_width(text: str, h: float, std: dict | None = None) -> float:
    """Bề rộng một dòng chữ cao `h`, mm: đo bằng chính phông của mẫu; máy thiếu phông thì ước 0,65 chiều cao mỗi chữ."""
    std = std or standard()
    try:
        from ezdxf.fonts import fonts
        return 1.25 * fonts.make_font(std["font"], h, std["text_width"]).text_width(text)   # dư 25 %: chữ có dấu thiếu trong phông hẹp được AutoCAD vẽ bằng phông rộng hơn
    except Exception:                                                  # thiếu phông hoặc thư viện phông: dùng ước lượng, không dừng việc dựng bản vẽ
        return .65 * h * len(text)


def _wrap(text: str, width_mm: float, h: float, std: dict) -> list:
    """Bẻ một câu thành các dòng không rộng quá ô."""
    out, cur = [], ""
    for word in str(text or "").split():
        if cur and text_width(f"{cur} {word}", h, std) > width_mm:
            out.append(cur)
            cur = word
        else:
            cur = f"{cur} {word}".strip()
    return [o for o in out + [cur] if o]


def fit_lines(text: str, width_mm: float, paper: str, role: str, lines: int, std: dict | None = None) -> tuple:
    """(các dòng, chiều cao chữ) cho một ô nhiều dòng: thử cỡ của ô, không đủ dòng thì hạ dần xuống cỡ nhỏ hơn.

    Hạ tới cỡ nhỏ nhất vẫn thừa thì dồn phần thừa vào dòng cuối, để chữ tràn ô nhìn thấy được chứ không mất chữ.
    """
    std = std or standard()
    for r in ROLES[ROLES.index(role)::-1]:
        h = text_height(paper, r, std)
        parts = _wrap(text, width_mm, h, std)
        if len(parts) <= lines:
            break
    if len(parts) > lines:
        parts = parts[:lines - 1] + [" ".join(parts[lines - 1:])]
    return parts + [""] * (lines - len(parts)), h


# ------------------------------------------------------------------ khung tên
def title_fields(head: dict, plan: dict, std: dict | None = None) -> dict:
    """Giá trị các ô khung tên theo thẻ. Ô dự án, chủ đầu tư, tư vấn, nhà thầu, người ký lấy ở `title_block` (profile, rồi thiết lập hồ sơ, rồi của tờ)."""
    std = std or standard()
    tb = {**(std.get("title_block") or {}), **(head.get("title_block") or {})}
    known = {"NHA_THAU": "contractor", "DU_AN": "project", "CHU_DAU_TU": "client", "TU_VAN": "consultant", "NGUOI_VE": "prepared", "KIEM_TRA": "reviewed",
             "DUYET": "approved", "LOAI_BAN_VE": "type", "CONG_TRINH": "building", "HANG_MUC": "package"}
    out = {tag: tb.get(key, "") for tag, key in known.items()}
    out.update({"TEN_BAN_VE": head.get("title", ""), "TY_LE": f"1:{plan['scale']:g}", "KHO_GIAY": plan["paper"], "NGAY": head.get("date", ""),
                "SO_HIEU": head.get("no", ""), "REV": head.get("rev") or tb.get("rev", "")})
    out.update({k: v for k, v in tb.items() if k.isupper()})           # thẻ viết hoa trong title_block: điền thẳng vào ô cùng tên, kể cả ô tự thêm
    return out


def _custom_block(doc, paper: str, std: dict) -> dict | None:
    """Khung tên riêng của dự án: nạp khối `block` từ tệp DXF `file` vào tài liệu. Trả mục cấu hình, hoặc None khi không khai cho khổ này."""
    custom = (std.get("custom_title_block") or {}).get(paper)
    if not custom:
        return None
    path = Path(custom["file"]) if Path(custom["file"]).is_absolute() else PROFILE_DIR / custom["file"]
    if not path.is_file():
        raise FileNotFoundError(f"khung tên riêng của khổ {paper}: không thấy tệp {path}")
    if custom["block"] not in doc.blocks:
        import ezdxf
        from ezdxf import xref
        src = ezdxf.readfile(path)
        if custom["block"] not in src.blocks:
            raise KeyError(f"khung tên riêng của khổ {paper}: tệp {path.name} không có khối '{custom['block']}'")
        loader = xref.Loader(src, doc)
        loader.load_block_layout(src.blocks.get(custom["block"]))
        loader.execute()
    return custom


def title_block(doc, paper: str, std: dict | None = None) -> str:
    """Khối khung bản vẽ và khung tên của một khổ, gốc khối là góc dưới trái tờ giấy.

    Có `custom_title_block[khổ]` thì dùng khối riêng của dự án. Không thì dựng theo `title_block_rows`: mỗi hàng một phần chiều cao,
    mỗi ô có nhãn và thuộc tính sửa được trong AutoCAD.
    """
    std = std or standard()
    custom = _custom_block(doc, paper, std)
    if custom:
        return custom["block"]
    name = std["title_block_name"].format(paper=paper)
    if name in doc.blocks:
        return name
    w, h, bind, margin, strip = std["paper"][paper]
    lay, blk, wide = std["layers"], doc.blocks.new(name), std["frame_width_mm"]
    x0, x1, y0, y1 = w - margin - strip, w - margin, margin, h - margin
    blk.add_lwpolyline([(bind, y0), (x1, y0), (x1, y1), (bind, y1)], close=True, dxfattribs={"layer": "0", "const_width": wide})
    blk.add_lwpolyline([(x0, y0), (x0, y1)], dxfattribs={"layer": "0", "const_width": wide})
    small, label = text_height(paper, "small", std), {**layer(doc, lay["text"], 254), **text_attribs(doc, paper, "small", std)}
    from ezdxf.enums import TextEntityAlignment
    rows = [r for r in std["title_block_rows"] if not r.get("hidden")]
    total, top, pad = sum(r["share"] for r in rows), y1, .6 * small
    for r in std["title_block_rows"]:                                  # hàng ẩn: thẻ vẫn mang giá trị (tỉ lệ, khổ, lần sửa) nhưng không hiện trên khung
        for c in r["cells"] if r.get("hidden") else ():
            blk.add_attdef(c["tag"], (x0 + pad, y0 + pad), text="", dxfattribs={**layer(doc, lay["title"], 244), **text_attribs(doc, paper, "small", std), "height": small, "flags": 1})
    for r in rows:
        bottom = top - r["share"] / total * (y1 - y0)
        if bottom > y0 + .01:
            blk.add_line((x0, bottom), (x1, bottom), dxfattribs={"layer": "0"})
        left, width, deepest = x0, sum(c.get("share", 1) for c in r["cells"]), 0.0
        for i, c in enumerate(r["cells"]):
            right = left + c.get("share", 1) / width * strip
            if i:
                blk.add_line((left, bottom), (left, top), dxfattribs={"layer": "0"})
            names = [n for n in _label_lines(c.get("label", ""), right - left - 2 * pad, small, std) if n]
            widest = max([text_width(n, small, std) for n in names] or [0])
            tall = small * min(1.0, (right - left - 2 * pad) / widest) if widest else small      # nhãn dài hơn ô thì hạ cỡ chữ của riêng nhãn đó
            for n, line in enumerate(names):
                blk.add_text(line, height=tall, dxfattribs={**label, "height": tall}).set_placement((left + pad, top - pad - tall - n * 1.4 * tall))
            used = pad + (tall + (len(names) - 1) * 1.4 * tall if names else 0)                  # phần ô đã dùng cho nhãn
            deepest = max(deepest, used)
            used += c.get("logo_share", 0) * max(top - bottom - used - pad, 0)                   # chừa chỗ đặt logo phía trên giá trị
            lines, size = c.get("lines", 1) if c.get("tag") else 0, text_height(paper, c.get("role", "mid"), std)
            step = (top - bottom - used - pad) / max(lines, 1)
            for n in range(lines):
                at = (left + pad, top - used - (n + .5) * step - size / 2)
                att = blk.add_attdef(c["tag"] if lines == 1 else f"{c['tag']}_{n + 1}", at, text="",
                                     dxfattribs={**layer(doc, lay["title"], 244), **text_attribs(doc, paper, c.get("role", "mid"), std), "height": size})
                if c.get("align") == "center":
                    att.set_placement(((left + right) / 2, at[1]), align=TextEntityAlignment.BOTTOM_CENTER)
            left = right
        if r.get("blank_rows"):                                        # bảng nhiều dòng trống (lần hiệu chỉnh): dòng nhãn rồi các dòng kẻ
            head_h = deepest + pad
            row = (top - bottom - head_h) / r["blank_rows"]
            for n in range(r["blank_rows"]):
                blk.add_line((x0, top - head_h - n * row), (x1, top - head_h - n * row), dxfattribs={"layer": "0"})
        top = bottom
    return name


def _label_lines(text: str, width_mm: float, h: float, std: dict) -> list:
    """Nhãn ô: một dòng nếu vừa bề rộng ô; nhãn hai thứ tiếng "VIỆT / ANH" quá dài thì mỗi thứ tiếng một dòng."""
    if "|" in text:                                                    # dấu | : luôn xuống dòng ở đó
        return [part.strip() for part in text.split("|")]
    if text_width(text, h, std) <= width_mm or "/" not in text:
        return [text]
    return [part.strip() for part in text.split("/")]


def title_block_overflow(doc, layout: str | None = None) -> list:
    """Chữ trong khung tên tràn ô: mỗi dòng chữ (nhãn hoặc giá trị) mà bề rộng đo được cắt qua một nét đứng của khung tên.

    Đo trên tài liệu đã dựng, dùng được cho cả khung tên riêng của dự án. Trả [{text, over_mm}].
    """
    std = standard()
    psp = doc.layouts.get(layout) if layout else next(lay for lay in doc.layouts if lay.name != "Model")
    out = []
    for ref in (e for e in psp if e.dxftype() == "INSERT"):
        blk, (ox, oy) = doc.blocks.get(ref.dxf.name), list(ref.dxf.insert)[:2]
        walls = []                                                     # nét đứng của khối: (x, y dưới, y trên)
        for e in blk:
            if e.dxftype() == "LINE" and abs(e.dxf.start[0] - e.dxf.end[0]) < 1e-6:
                walls.append((e.dxf.start[0], min(e.dxf.start[1], e.dxf.end[1]), max(e.dxf.start[1], e.dxf.end[1])))
            elif e.dxftype() == "LWPOLYLINE":
                pts = [p[:2] for p in e.get_points("xy")]
                for a, b in zip(pts, pts[1:] + (pts[:1] if e.closed else [])):
                    if abs(a[0] - b[0]) < 1e-6:
                        walls.append((a[0], min(a[1], b[1]), max(a[1], b[1])))
        if not walls:
            continue
        texts = [(e.dxf.text, e.dxf.insert[0], e.dxf.insert[1], e.dxf.height) for e in blk if e.dxftype() == "TEXT"]
        for a in ref.attribs:
            if a.is_invisible:
                continue
            x = a.dxf.insert[0] - ox
            if a.dxf.get("halign", 0) == 1 and a.dxf.hasattr("align_point"):       # canh giữa: mép trái = tâm trừ nửa bề rộng
                x = a.dxf.align_point[0] - ox - text_width(a.dxf.text, a.dxf.height, std) / 2
            texts.append((a.dxf.text, x, a.dxf.insert[1] - oy, a.dxf.height))
        for text, x, y, h in texts:
            if not text:
                continue
            end = x + text_width(text, h, std)
            over = [end - wx for wx, lo, hi in walls if x + .2 < wx < end and lo <= y + h / 2 <= hi]
            if over:
                out.append({"text": text, "over_mm": round(max(over), 1)})
    return out


def _attribs(fields: dict, paper: str, std: dict) -> tuple:
    """({thẻ: giá trị}, {thẻ: chiều cao chữ phải hạ}) của khối khung tên. Khung tên riêng thì đổi tên thẻ theo `attrs`; khung dựng sẵn thì bẻ dòng theo bề rộng ô."""
    custom = (std.get("custom_title_block") or {}).get(paper)
    if custom:
        return {theirs: str(fields.get(ours, "")).upper() for ours, theirs in (custom.get("attrs") or {}).items()}, {}
    strip, out, heights = std["paper"][paper][4], {}, {}
    for r in std["title_block_rows"]:
        width = sum(c.get("share", 1) for c in r["cells"])
        for c in r["cells"]:
            if not c.get("tag"):
                continue
            text, lines = str(fields.get(c["tag"], "")).upper(), c.get("lines", 1)
            room = c.get("share", 1) / width * strip - 1.2 * text_height(paper, "small", std)
            parts, h = fit_lines(text, room, paper, c.get("role", "mid"), lines, std)
            for n, part in enumerate(parts):
                tag = c["tag"] if lines == 1 else f"{c['tag']}_{n + 1}"
                out[tag] = part
                if h != text_height(paper, c.get("role", "mid"), std):
                    heights[tag] = h
    return out, heights


# ------------------------------------------------------------------ layout
def new_layout(doc, name: str):
    """Layout mới theo tên. Tài liệu vừa mở còn một layout mặc định chưa dùng thì đổi tên nó, không để thừa layout trống."""
    used = doc.__dict__.setdefault("lp_layouts", [])
    names = [n for n in doc.layout_names_in_taborder() if n != "Model"]
    if name in used:
        raise ValueError(f"layout '{name}' đã có trong tệp")
    spare = [n for n in names if n not in used]
    if spare:
        if spare[0] != name:
            doc.layouts.rename(spare[0], name)
        psp = doc.layouts.get(name)
    else:
        psp = doc.layouts.new(name)
    used.append(name)
    return psp


def _page(doc, psp, paper: str, head: dict, plan: dict, std: dict) -> None:
    """Thiết lập trang in của layout và chèn khối khung tên đã điền."""
    w, h = std["paper"][paper][:2]
    psp.page_setup(size=(w, h), margins=(0, 0, 0, 0), units="mm", scale=(1, 1), name=std["plot"]["media"].format(paper=paper), device=std["plot"]["device"])
    psp.dxf.current_style_sheet = std["plot"]["style_sheet"]
    psp.dxf.plot_type = 5                                              # in theo layout
    psp.dxf.plot_layout_flags = 672                                    # như layout của mẫu: in theo bảng nét in, in bề dày nét, vẽ khung nhìn trước
    set_psltscale(doc, psp)                                            # AutoCAD lưu PSLTSCALE theo TỪNG layout; đầu tệp $PSLTSCALE chỉ áp cho layout kích hoạt lúc mở (đo 26/12/2026 qua COM)
    ref = psp.add_blockref(title_block(doc, paper, std), (0, 0), dxfattribs=layer(doc, std["layers"]["frame"], 7))
    values, heights = _attribs(title_fields(head, plan, std), paper, std)
    ref.add_auto_attribs(values)
    for a in ref.attribs:                                              # ô nhiều dòng quá dài: hạ cỡ chữ của riêng ô đó
        if a.dxf.tag in heights:
            a.dxf.height = heights[a.dxf.tag]


def set_psltscale(doc, layouts=None) -> int:
    """Đặt bit PSLTSCALE (bit 1 của mã 70 `layout_flags` trong đối tượng LAYOUT) của các layout giấy theo `$PSLTSCALE` của đầu tệp. AutoCAD giữ PSLTSCALE riêng cho từng layout:
    đầu tệp ghi 0 mà layout còn bit 1 thì mở tab đó tuyến ống kiểu nét mm thật ra nét liền, không chữ D20 (đo 26/12/2026 trên tệp dựng bằng lõi, đọc qua COM: mọi layout
    PSLTSCALE = 1 dù $PSLTSCALE 0). `layouts`: một layout, hoặc None là mọi layout giấy của tài liệu. Trả số layout đã sửa."""
    want = 1 if int(doc.header.get("$PSLTSCALE", 1)) else 0
    n = 0
    for psp in ([layouts] if layouts is not None else [l for l in doc.layouts if l.name != "Model"]):
        flags = int(psp.dxf.get("layout_flags", 1))
        if (flags & 1) != want:
            psp.dxf.layout_flags = (flags & ~1) | want
            n += 1
    return n


def add_layout(doc, plan: dict, head: dict, std: dict | None = None, name: str | None = None, frozen: tuple = (), keyplan: dict | None = None, body: bool = True):
    """Layout khổ ngang theo mẫu: thiết lập trang in, khung bản vẽ và khung tên, một khung nhìn khoá ở đúng tỉ lệ, tiêu đề bản vẽ chính, ghi chú.

    plan: kết quả của fit(), `extent` là phần Model mà tờ này thể hiện. head: {no, title, date, rev, notes: [..], title_block: {...}}.
    name: tên layout, mặc định theo `layout_name` (một tệp nhiều tờ thì mỗi tờ một tên).
    frozen: các lớp đóng băng trong khung nhìn của tờ này, để một Model dùng cho nhiều tờ.
    keyplan: {"extent": toàn bộ phần vẽ, "mark": phần tờ này thể hiện, "frozen": lớp ẩn} -> khung nhìn nhỏ ở góc phải trên có khoanh phần đang xem.
    body=False: tờ không có khung nhìn và tiêu đề hình (bìa, danh mục, bảng ký hiệu); người gọi tự đặt nội dung vào vùng vẽ.
    """
    std = std or standard()
    paper, scale, lay = plan["paper"], plan["scale"], std["layers"]
    psp = new_layout(doc, name or std["layout_name"].format(paper=paper, no=head.get("no", ""), scale=f"{scale:g}"))
    _page(doc, psp, paper, head, plan, std)
    x0, y0, x1, y1 = drawing_area(paper, std)
    pad, small, style = std["viewport_pad_mm"], text_height(paper, "small", std), text_attribs(doc, paper, "small", std)
    if body:
        vx0, vy0, vx1, vy1 = view_box(paper, std)
        ext = plan["extent"]
        view = psp.add_viewport(center=((vx0 + vx1) / 2, (vy0 + vy1) / 2), size=(vx1 - vx0, vy1 - vy0), view_center_point=((ext[0] + ext[2]) / 2, (ext[1] + ext[3]) / 2),
                                view_height=(vy1 - vy0) * scale, dxfattribs=layer(doc, lay["viewport"], 7))
        view.dxf.flags = view.dxf.get("flags", 0) | LOCKED
        hide = [n for n in dict.fromkeys(frozen) if n in doc.layers]
        if hide:
            view.frozen_layers = hide
        block = std["main_title"][group_of(paper, std)]
        title, caption = str(head.get("title", "")).upper(), std["scale_caption"].format(scale=f"{scale:g}")
        if block in doc.blocks:                                        # khối tiêu đề bản vẽ chính của mẫu
            mark = psp.add_blockref(block, (x0 + pad + 13, y0 + pad + 8), dxfattribs=layer(doc, lay["title"], 244))
            mark.add_auto_attribs({"NAME_DRAWING": title, "01": str(head.get("mark") or "01"), "SCALE": caption, "DRAW": "-"})
        else:
            large = text_height(paper, "large", std)
            psp.add_text(title, height=large, dxfattribs={**layer(doc, lay["title"], 244), **text_attribs(doc, paper, "large", std)}).set_placement((x0 + pad, y0 + pad + 8))
            psp.add_text(caption, height=small, dxfattribs={**layer(doc, lay["title"], 244), **style}).set_placement((x0 + pad, y0 + pad + 3))
        if keyplan:
            _keyplan(doc, psp, paper, keyplan, std)
    notes = [str(line).upper() for line in head.get("notes") or []]
    left = x1 - pad - max([text_width(line, small, std) for line in notes] or [0])     # ghi chú đặt góc phải dưới vùng vẽ, canh trái theo bề rộng tự đo:
    for n, line in enumerate(reversed(notes)):                                         # canh phải thì AutoCAD đo thiếu chữ có dấu và đẩy chữ tràn sang khung tên
        psp.add_text(line, height=small, dxfattribs={**layer(doc, lay["text"], 254), **style}).set_placement((left, y0 + pad + n * 1.6 * small))
    dim = std["dim_style"][group_of(paper, std)]
    if dim in doc.dimstyles:
        doc.header["$DIMSTYLE"] = dim
    doc.header["$TEXTSTYLE"] = style["style"]
    doc.header["$CLAYER"] = "0"
    if len(doc.__dict__.get("lp_layouts", [])) == 1:
        doc.layouts.set_active_layout(psp.name)
    return psp


def keyplan_cell(paper: str, std: dict | None = None) -> tuple | None:
    """Ô mặt bằng vị trí của khung tên dựng sẵn (hàng có `keyplan: true`): (x0, y0, x1, y1) trên giấy. Khung tên riêng hoặc không có ô đó thì None."""
    std = std or standard()
    if (std.get("custom_title_block") or {}).get(paper):
        return None
    w, h, _, margin, strip = std["paper"][paper]
    rows = [r for r in std["title_block_rows"] if not r.get("hidden")]
    total, top = sum(r["share"] for r in rows), h - margin
    for r in rows:
        bottom = top - r["share"] / total * (h - 2 * margin)
        if r.get("keyplan"):
            return w - margin - strip, bottom, w - margin, top
        top = bottom
    return None


def _keyplan(doc, psp, paper: str, keyplan: dict, std: dict) -> None:
    """Mặt bằng vị trí: khung nhìn nhỏ thấy toàn bộ phần vẽ, khoanh đậm phần mà tờ này thể hiện.

    Đặt trong ô KEY PLAN của khung tên (tiêu chuẩn yêu cầu key plan nằm trên khung tên); khung tên không có ô đó thì đặt ở góc phải trên vùng vẽ.
    """
    lay, pad, small = std["layers"], std["viewport_pad_mm"], text_height(paper, "small", std)
    x0, y0, x1, y1 = drawing_area(paper, std)
    ext, part = keyplan["extent"], keyplan["mark"]
    cell = keyplan_cell(paper, std)
    if cell:
        kw, kh = cell[2] - cell[0] - 3, cell[3] - cell[1] - 3 - 2.2 * small
        cx, cy = (cell[0] + cell[2]) / 2, cell[1] + 1.5 + kh / 2
    else:
        kw, kh = std["keyplan_mm"][group_of(paper, std)]
        cx, cy = x1 - pad - kw / 2, y1 - pad - kh / 2
    k = max((ext[2] - ext[0]) / kw, (ext[3] - ext[1]) / kh) * 1.06     # mm thật trên một mm giấy
    mx, my = (ext[0] + ext[2]) / 2, (ext[1] + ext[3]) / 2
    view = psp.add_viewport(center=(cx, cy), size=(kw, kh), view_center_point=(mx, my), view_height=kh * k, dxfattribs=layer(doc, lay["frame"], 7))
    view.dxf.flags = view.dxf.get("flags", 0) | LOCKED
    hide = [n for n in dict.fromkeys(keyplan.get("frozen") or ()) if n in doc.layers]
    if hide:
        view.frozen_layers = hide
    on = lambda x, y: (cx + (x - mx) / k, cy + (y - my) / k)
    psp.add_lwpolyline([on(part[0], part[1]), on(part[2], part[1]), on(part[2], part[3]), on(part[0], part[3])], close=True,
                       dxfattribs={**layer(doc, lay["title"], 244), "const_width": std["frame_width_mm"]})
    if not cell:
        psp.add_text(std["keyplan_caption"], height=small, dxfattribs={**layer(doc, lay["text"], 254), **text_attribs(doc, paper, "small", std)}).set_placement((cx - kw / 2, cy - kh / 2 - 1.5 * small))


def add_table(doc, space, at: tuple, widths: list, rows: list, paper: str, std: dict | None = None, row_mm: float | None = None, header: bool = True, mask: bool = False) -> float:
    """Bảng kẻ ô trong paper space: `at` là góc trái trên, `widths` bề rộng từng cột (mm), `rows` các dòng chữ. Dòng đầu là tiêu đề. Trả y của mép dưới.

    mask: đặt một tấm che dưới bảng để nét của hình trong khung nhìn không xuyên qua bảng (bảng chú thích nằm đè lên hình).
    """
    std = std or standard()
    lay, small, mid = std["layers"], text_height(paper, "small", std), text_height(paper, "mid", std)
    h = row_mm or 2.6 * mid
    x, y, total = at[0], at[1], sum(widths)
    if mask:
        space.add_wipeout([(x, y), (x + total, y - len(rows) * h)], dxfattribs=layer(doc, lay["frame"], 7))
    line, body = layer(doc, lay["frame"], 7), {**layer(doc, lay["text"], 254), **text_attribs(doc, paper, "small", std)}
    head = {**layer(doc, lay["title"], 244), **text_attribs(doc, paper, "mid", std)}
    for n in range(len(rows) + 1):
        space.add_line((x, y - n * h), (x + total, y - n * h), dxfattribs=line)
    cx = x
    for wcol in [0] + list(widths):
        cx += wcol
        space.add_line((cx, y), (cx, y - len(rows) * h), dxfattribs=line)
    for n, row in enumerate(rows):
        cx = x
        for wcol, cell in zip(widths, row):
            top = header and n == 0
            size = mid if top else small
            text = str(cell).upper()
            while len(text) > 3 and text_width(text, size, std) > wcol - 2:      # chữ dài hơn ô: cắt bớt và thêm dấu ba chấm, không để tràn sang ô bên
                text = text[:-4].rstrip() + "…"
            space.add_text(text, height=size, dxfattribs=head if top else body).set_placement((cx + 1.2, y - n * h - (h + size) / 2))
            cx += wcol
    return y - len(rows) * h


def add_cover(doc, plan: dict, head: dict, lines: list, std: dict | None = None, name: str = "BIA"):
    """Tờ bìa: khung bản vẽ, khung tên và các dòng chữ lớn ở giữa vùng vẽ. lines = [(chữ, vai trò cỡ chữ)]."""
    std = std or standard()
    paper = plan["paper"]
    psp = add_layout(doc, plan, head, std, name=name, body=False)
    x0, y0, x1, y1 = drawing_area(paper, std)
    step = 3.2 * text_height(paper, "large", std)
    y = (y0 + y1) / 2 + step * (len(lines) - 1) / 2
    for text, role in lines:
        size = text_height(paper, role, std) * (2.5 if role == "large" else 1.6)
        text = str(text).upper()
        width = text_width(text, size, std)
        psp.add_text(text, height=size, dxfattribs={**layer(doc, std["layers"]["title"], 244), **text_attribs(doc, paper, role, std)}).set_placement(((x0 + x1 - width) / 2, y))
        y -= step
    return psp


# ------------------------------------------------------------------ chú thích trong Model (cỡ trên giấy nhân tỉ lệ)
def dim_style(doc, paper: str, scale: float, std: dict | None = None, colors: dict | None = None) -> str:
    """Kiểu kích thước của mẫu cho khổ này, nhân tỉ lệ để ghi trong Model: bản sao của kiểu chuẩn với DIMSCALE = tỉ lệ.

    colors: {line, ext, text} là màu ACI của đường kích thước, đường gióng, chữ; có thì thành một kiểu riêng (tên thêm đuôi màu), không có thì theo lớp như mẫu.

    Kiểu chữ của kích thước phải có chiều cao 0; kiểu chữ chuẩn của mẫu đặt cứng chiều cao nên AutoCAD sẽ không nhân theo tỉ lệ.
    """
    std = std or standard()
    base = std["dim_style"][group_of(paper, std)]
    colors = {k: int(v) for k, v in (colors or {}).items() if k in ("line", "ext", "text") and v is not None}
    name = f"{base}_1-{scale:g}" + ("".join(f"_{k[0]}{colors[k]}" for k in sorted(colors)) if colors else "")
    if name in doc.dimstyles:
        return name
    text = std["dim"]["text_style"]
    if text not in doc.styles:
        doc.styles.add(text, font=std["font"]).dxf.width = std["text_width"]
    st = doc.dimstyles.duplicate_entry(base, name) if base in doc.dimstyles else doc.dimstyles.new(name)
    small = text_height(paper, "small", std)
    st.dxf.dimscale, st.dxf.dimtxsty, st.dxf.dimtxt = scale, text, small
    for key, value in {"dimasz": std["dim"]["arrow_mm"][group_of(paper, std)], "dimexo": std["dim"]["offset_mm"], "dimgap": std["dim"]["gap_mm"], "dimdec": 0, "dimrnd": std["dim"]["round_mm"],
                       "dimtad": 1, "dimtih": 0, "dimtoh": 0, "dimlfac": 1.0,
                       **{{"line": "dimclrd", "ext": "dimclre", "text": "dimclrt"}[k]: v for k, v in colors.items()}}.items():
        st.dxf.set(key, value)
    return name


def add_dims(doc, space, segments: list, paper: str, scale: float, layer_name: str, std: dict | None = None, color: int = 111) -> int:
    """Ghi kích thước thẳng hàng cho từng đoạn [(đầu, cuối)] trong Model; đường kích thước lệch sang trái đoạn một khoảng theo quy định. Trả số kích thước đã ghi."""
    std = std or standard()
    style, away = dim_style(doc, paper, scale, std), std["dim"]["line_offset_mm"] * scale
    attribs = layer(doc, layer_name, color)
    for a, b in segments:
        space.add_aligned_dim(p1=a, p2=b, distance=away, dimstyle=style, dxfattribs=attribs).render()
    return len(segments)


def add_chain(doc, space, marks: list, horizontal: bool, line: float, paper: str, scale: float, layer_name: str, std: dict | None = None, color: int = 111, side: float = 1.0, tier: float = 1.0, colors: dict | None = None) -> int:
    """Chuỗi kích thước liên tục: các kích thước ngang (hoặc dọc) nối đầu đuôi trên MỘT đường ghi.

    marks: toạ độ các mốc dọc phương đo (x nếu ngang, y nếu dọc), đã xếp tăng dần. line: toạ độ của đường được đo ở phương kia.
    Đường ghi lệch khỏi `line` một khoảng `line_offset_mm` trên giấy nhân `tier`, về phía `side` (+1: lên trên hoặc sang trái, -1: ngược lại). Trả số kích thước đã ghi.
    """
    std = std or standard()
    style, away = dim_style(doc, paper, scale, std, colors), std["dim"]["line_offset_mm"] * scale * tier * side
    attribs, n = layer(doc, layer_name, color), 0
    for a, b in zip(marks, marks[1:]):
        if b - a <= 1e-6:
            continue
        if horizontal:
            space.add_linear_dim(base=(a, line + away), p1=(a, line), p2=(b, line), angle=0, dimstyle=style, dxfattribs=attribs).render()
        else:
            space.add_linear_dim(base=(line - away, a), p1=(line, a), p2=(line, b), angle=90, dimstyle=style, dxfattribs=attribs).render()
        n += 1
    return n


def add_note(doc, space, text: str, at: tuple, paper: str, scale: float, layer_name: str, std: dict | None = None, rotation: float = 0.0, role: str = "small", color: int = 254):
    """Một dòng chữ trong Model: in hoa, cao bằng cỡ giấy nhân tỉ lệ, đúng kiểu chữ và hệ số bề rộng của mẫu."""
    std = std or standard()
    e = space.add_text(str(text).upper(), height=text_height(paper, role, std) * scale, dxfattribs={**layer(doc, layer_name, color), **text_attribs(doc, paper, role, std), "rotation": rotation})
    e.set_placement(at)
    return e


def add_dot(doc, space, at: tuple, radius: float, layer_name: str, color: int = 7):
    """Chấm tròn đặc (hộp nối, điểm đấu): một đường đa tuyến hai cung có bề rộng bằng bán kính."""
    x, y = at
    return space.add_lwpolyline([(x - radius / 2, y, radius, radius, 1), (x + radius / 2, y, radius, radius, 1)], format="xyseb", close=True, dxfattribs=layer(doc, layer_name, color))


# ------------------------------------------------------------------ ký hiệu thiết bị: khối chèn lấy từ thư viện khối CAD
def symbol_library(cfg: dict | None = None) -> Path | None:
    """Tệp thư viện khối ký hiệu (DXF): `library` là đường dẫn tuyệt đối, hoặc tương đối so với thư mục profiles. Tắt (`on: false`) hoặc không có tệp thì trả None."""
    cfg = cfg or {}
    name = cfg.get("library")
    if not name or not cfg.get("on", True):
        return None
    path = Path(name) if Path(name).is_absolute() else PROFILE_DIR / name
    return path if path.is_file() else None


def symbol_names(library: Path | None) -> list:
    """Tên các khối có trong tệp thư viện (bỏ khối không tên của AutoCAD)."""
    if not library:
        return []
    import ezdxf
    return sorted(b.name for b in ezdxf.readfile(library).blocks if not b.name.startswith("*"))


def block_outline(block, step: float = 0.5) -> list:
    """Nét của một khối duỗi thành các đường gấp khúc [[(x, y)…]] trong hệ toạ độ của khối (khối lồng được bung ra, bỏ chữ và thuộc tính)."""
    from ezdxf import path as ezpath
    from ezdxf.disassemble import recursive_decompose
    out = []
    for e in recursive_decompose(block):
        if e.dxftype() in ("ATTDEF", "ATTRIB", "TEXT", "MTEXT", "POINT", "DIMENSION"):
            continue
        try:
            pts = [(v.x, v.y) for v in ezpath.make_path(e).flattening(step)]
        except Exception:                                              # đối tượng không đổi được thành đường (ảnh, vùng tô lạ): bỏ, không làm hỏng cả khối
            continue
        if len(pts) > 1:
            out.append(pts)
    return out


def import_symbols(doc, library: Path | None, names) -> dict:
    """Chép các khối `names` từ tệp thư viện vào tài liệu. Trả {tên khối: nét của khối} cho những khối chép được và có nét; tên không có trong thư viện thì bỏ qua."""
    names = sorted({n for n in names if n})
    if not library or not names:
        return {}
    import ezdxf
    from ezdxf import xref
    src = ezdxf.readfile(library)
    have = [n for n in names if n in src.blocks]
    new = [n for n in have if n not in doc.blocks]
    if new:
        loader = xref.Loader(src, doc)
        for n in new:
            loader.load_block_layout(src.blocks.get(n))
        loader.execute()
    out = {}
    for n in have:
        lines = block_outline(doc.blocks.get(n))
        if lines:
            out[n] = lines
    return out


def _cloud(polys: list, n: int = 160):
    """Đúng n điểm rải đều theo chiều dài các đường gấp khúc, và mảng mọi đỉnh (để lấy hộp bao đúng). Hình có hàng nghìn đoạn nhỏ vẫn chỉ cho n điểm."""
    import numpy as np
    verts = np.array([p[:2] for q in polys for p in q] or [(0.0, 0.0)], dtype=float)
    a = np.array([p[:2] for q in polys for p in q[:-1]], dtype=float).reshape(-1, 2)
    b = np.array([p[:2] for q in polys for p in q[1:]], dtype=float).reshape(-1, 2)
    lens = np.hypot(*(b - a).T) if len(a) else np.zeros(0)
    total = float(lens.sum())
    if total <= 0:
        return verts[:n], verts
    ends = np.cumsum(lens)
    at = (np.arange(n) + .5) * total / n
    i = np.minimum(np.searchsorted(ends, at), len(lens) - 1)
    t = np.where(lens[i] > 0, (at - (ends[i] - lens[i])) / np.where(lens[i] > 0, lens[i], 1.0), 0.0)
    return a[i] + (b[i] - a[i]) * t[:, None], verts


def symbol_views(outline: list, angles: int = 24) -> list:
    """Hình của một khối ở `angles` hướng chia đều 360°, tính sẵn một lần cho mọi lần đặt: [(góc, điểm mẫu đã đưa tâm hộp bao về gốc, tâm hộp bao, cạnh dài hộp bao)]."""
    import numpy as np
    cloud, verts = _cloud(outline)
    out = []
    for i in range(max(1, angles)):
        deg = 360.0 * i / max(1, angles)
        c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
        rot = np.array([[c, s], [-s, c]])
        v = verts @ rot
        r0, r1 = v.min(axis=0), v.max(axis=0)
        out.append((deg, cloud @ rot - (r0 + r1) / 2, (r0 + r1) / 2, max(float((r1 - r0).max()), 1e-9)))
    return out


def symbol_fit(outline: list, target: list, angles: int = 24, scale: float | None = None) -> dict:
    """Chỗ đặt khối để hình của nó trùng hình thiết bị nhất.

    outline: nét của khối (hệ toạ độ của khối), hoặc kết quả `symbol_views` tính sẵn khi đặt nhiều thiết bị cùng một khối. target: nét của thiết bị trong Model.
    Ở mỗi hướng, khối được thu phóng cho cạnh dài của hộp bao bằng cạnh dài của thiết bị (hoặc dùng `scale` cố định), tâm hộp bao đặt trùng tâm thiết bị, rồi đo
    khoảng cách trung bình hai chiều giữa hai hình (160 điểm mẫu mỗi hình) chia cho cỡ thiết bị. Trả {insert, rotation (độ), scale, score}; score càng nhỏ càng trùng.
    """
    import numpy as np
    views = outline if outline and isinstance(outline[0], tuple) and len(outline[0]) == 4 else symbol_views(outline, angles)
    cloud, verts = _cloud(target)
    b0, b1 = verts.min(axis=0), verts.max(axis=0)
    centre, size = (b0 + b1) / 2, max(float((b1 - b0).max()), 1e-9)
    B, best = cloud - centre, None
    for deg, pts, mid, side in views:
        k = scale or size / side
        d = np.sqrt(((pts[:, None, :] * k - B[None, :, :]) ** 2).sum(axis=2))
        score = float(d.min(axis=1).mean() + d.min(axis=0).mean()) / 2 / size
        if best is None or score < best["score"] - 1e-9:
            ins = centre - mid * k
            best = {"insert": (float(ins[0]), float(ins[1])), "rotation": deg, "scale": float(k), "score": round(score, 4)}
    return best


def add_symbol(doc, space, name: str, fit: dict, layer_name: str, color: int = 7, table: dict | None = None):
    """Chèn một khối ký hiệu theo kết quả `symbol_fit`, trên lớp của loại thiết bị. Nét của khối thư viện nằm ở lớp 0 nên nhận màu, nét của lớp này."""
    return space.add_blockref(name, fit["insert"], dxfattribs={**layer(doc, layer_name, color, 15, table), "rotation": fit["rotation"], "xscale": fit["scale"], "yscale": fit["scale"]})


# ------------------------------------------------------------------ bảng KÝ HIỆU – MÔ TẢ của bộ shop nhà thầu, tên khớp, kiểu nét ống theo cỡ
LEGEND_DESC, LEGEND_SYMBOL = {"MO TA", "DESCRIPTION", "MO TA DESCRIPTION"}, {"KY HIEU", "SYMBOL", "KY HIEU SYMBOL"}
LEGEND_SHAPES = ("LINE", "LWPOLYLINE", "POLYLINE", "ARC", "CIRCLE", "ELLIPSE", "SPLINE", "SOLID", "HATCH")
CONDUIT_DASH_MM, CONDUIT_PAD_MM = 6.0, 1.0                            # gạch 6 mm, chữ cách hai đầu gạch 1 mm: số đo từ kiểu nét D20 của bộ mẫu ở tỉ lệ 1:50 (gạch 300, bước 575, chữ 75)


def legend_key(text) -> str:
    """Chuẩn hoá một mô tả để so khớp: bỏ dấu tiếng Việt, chữ hoa, bỏ dấu câu, gộp khoảng trắng. «Ổ cắm đôi 16A, không có công tắc» thành «O CAM DOI 16A KHONG CO CONG TAC»."""
    import re
    import unicodedata
    s = "".join(c for c in unicodedata.normalize("NFKD", str(text or "")) if not unicodedata.combining(c)).upper().replace("Đ", "D")
    return " ".join(re.sub(r"[^0-9A-Z]+", " ", s).split())


def _legend_text(e):
    """Một TEXT hoặc MTEXT thành {x, y (giữa dòng đầu), h, lines}; chữ rỗng thì None."""
    if e.dxftype() == "TEXT":
        try:
            p = e.get_placement()[1]
        except Exception:                                              # chữ lạ (điểm canh thiếu): lấy điểm chèn
            p = e.dxf.insert
        lines, h, mid = [str(e.dxf.text or "").strip()], float(e.dxf.height or 0), {0: .5, 1: .5, 2: 0.0, 3: -.5}.get(e.dxf.get("valign", 0), .5)
    else:
        p, h = e.dxf.insert, float(e.dxf.char_height or 0)
        lines, mid = [s.strip() for s in str(e.plain_text()).splitlines()], {1: -.5, 2: -.5, 3: -.5, 4: 0.0, 5: 0.0, 6: 0.0}.get(e.dxf.get("attachment_point", 1), .5)
    lines = [s for s in lines if s]
    return {"x": float(p[0]), "y": float(p[1]) + mid * h, "h": h or 1.0, "lines": lines} if lines else None


def _legend_heads(items: list, words: set) -> list:
    """Các cụm tiêu đề cột (chữ tiếng Việt và chữ tiếng Anh đứng chồng nhau gộp một cụm): [{x trái, lo (dòng thấp nhất), hi (dòng cao nhất), h}]."""
    groups = []
    for it in sorted((i for i in items if legend_key(" ".join(i["lines"])) in words), key=lambda i: (-i["y"], i["x"])):
        g = next((g for g in groups if abs(it["x"] - g["x"]) <= 14 * g["h"] and abs(it["y"] - g["lo"]) <= 3.5 * g["h"]), None)
        if g:
            g["x"], g["lo"], g["hi"] = min(g["x"], it["x"]), min(g["lo"], it["y"]), max(g["hi"], it["y"])
        else:
            groups.append({"x": it["x"], "lo": it["y"], "hi": it["y"], "h": it["h"]})
    return groups


def _legend_segments(space) -> tuple:
    """Nét kẻ gần ngang và gần đứng của một không gian: ([(x0, x1, y giữa)], [(y0, y1, x giữa)]). Đường gấp khúc tách thành từng đoạn."""
    hor, ver = [], []
    for e in space:
        t = e.dxftype()
        if t == "LINE":
            segs = [(e.dxf.start, e.dxf.end)]
        elif t == "LWPOLYLINE":
            pts = list(e.get_points("xy"))
            segs = list(zip(pts, pts[1:] + (pts[:1] if e.closed else [])))
        else:
            continue
        for a, b in segs:
            dx, dy = abs(b[0] - a[0]), abs(b[1] - a[1])
            if dx > 0 and dy <= .02 * dx:
                hor.append((min(a[0], b[0]), max(a[0], b[0]), (a[1] + b[1]) / 2))
            elif dy > 0 and dx <= .02 * dy:
                ver.append((min(a[1], b[1]), max(a[1], b[1]), (a[0] + b[0]) / 2))
    return hor, ver


def _legend_centre(e):
    """((tâm x, tâm y), cạnh dài hộp bao) của một đối tượng; không đo được thì None."""
    from ezdxf import bbox
    try:
        box = bbox.extents([e], fast=True)
    except Exception:                                                  # đối tượng lạ: người gọi dùng điểm chèn hoặc bỏ qua
        return None
    if not box.has_data:
        return None
    return (float(box.center[0]), float(box.center[1])), float(max(box.size[0], box.size[1]))


def _legend_shapes(space) -> list:
    """Nét vẽ rời của một không gian: [(tâm x, tâm y, rộng, cao, đối tượng)]. Đo bằng số học trực tiếp cho nét thường gặp để Model nhiều chục nghìn đối tượng vẫn nhanh."""
    out = []
    for e in space:
        t = e.dxftype()
        if t not in LEGEND_SHAPES:
            continue
        try:
            if t == "LINE":
                a, b = e.dxf.start, e.dxf.end
                box = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2, abs(b[0] - a[0]), abs(b[1] - a[1]))
            elif t in ("CIRCLE", "ARC"):
                box = (e.dxf.center[0], e.dxf.center[1], 2 * e.dxf.radius, 2 * e.dxf.radius)
            elif t == "LWPOLYLINE":
                pts = list(e.get_points("xy"))
                xs, ys = [p[0] for p in pts], [p[1] for p in pts]
                box = ((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2, max(xs) - min(xs), max(ys) - min(ys))
            else:
                c = _legend_centre(e)
                box = (c[0][0], c[0][1], c[1], c[1])
        except (TypeError, ValueError, IndexError, AttributeError):    # nét thiếu dữ liệu: bỏ qua, không làm hỏng cả bảng
            continue
        out.append((float(box[0]), float(box[1]), float(box[2]), float(box[3]), e))
    return out


def _legend_style(doc, e) -> dict:
    """Màu và kiểu nét THẬT của một nét: riêng của nó, không thì theo lớp."""
    from ezdxf import colors
    d = e.dxf
    lay = doc.layers.get(d.layer) if d.layer in doc.layers else None
    color, extra = d.get("color", 256), {}
    if color in (0, 256, None):
        color = abs(lay.dxf.color) if lay is not None else 7
    rgb = d.get("true_color", None) or (lay.dxf.get("true_color", None) if lay is not None and d.get("color", 256) in (0, 256, None) else None)
    if rgb:
        extra["rgb"] = "#%02X%02X%02X" % tuple(colors.int2rgb(rgb))
    lt = d.get("linetype", "BYLAYER") or "BYLAYER"
    if lt.upper() in ("BYLAYER", "BYBLOCK"):
        lt = lay.dxf.linetype if lay is not None else "Continuous"
    width = float(d.get("const_width", 0) or 0) if e.dxftype() == "LWPOLYLINE" else 0.0
    return {"layer": d.layer, "color": int(color), "linetype": lt, "width": width, "kind": e.dxftype(), **extra}


def _legend_languages(lines: list) -> tuple:
    """Các dòng chữ của một ô mô tả thành (tiếng Việt, tiếng Anh): dòng có dấu tiếng Việt là tiếng Việt, dòng còn lại là tiếng Anh; không dòng nào có dấu thì dòng đầu là tiếng Việt."""
    import unicodedata
    has = [any(unicodedata.combining(c) for c in unicodedata.normalize("NFD", s)) or "Đ" in s.upper() for s in lines]
    if not any(has):
        return lines[0], " ".join(lines[1:])
    first = has.index(True)
    if first == 0:                                                     # tiếng Việt đứng trước, tiếng Anh sau
        n = next((i for i, f in enumerate(has) if not f), len(lines))
        return " ".join(lines[:n]), " ".join(lines[n:])
    return " ".join(lines[first:]), " ".join(lines[:first])           # tiếng Anh đứng trước


def _legend_bands(chain: list, items: list, D: dict, left_need: float, right: float) -> list:
    """Các dải dòng (đáy, đỉnh) của bảng: giữa hai nét kẻ ngang liên tiếp; không có lưới thì chia theo khoảng cách giữa các dòng chữ ở cột mô tả."""
    if len(chain) >= 2:
        return [(chain[i + 1][2], chain[i][2]) for i in range(len(chain) - 1)]
    th = D["h"]
    texts = sorted((i for i in items if left_need + 2 * th < i["x"] <= right and D["lo"] - 400 * th < i["y"] < D["lo"] - th), key=lambda i: -i["y"])
    groups, cur = [], []
    for it in texts:
        if cur and cur[-1]["y"] - it["y"] > 2.4 * th:
            groups.append(cur)
            cur = []
        cur.append(it)
    if cur:
        groups.append(cur)
    if not groups:
        return []
    edges = [groups[0][0]["y"] + 1.2 * th] + [(groups[i - 1][-1]["y"] + groups[i][0]["y"]) / 2 for i in range(1, len(groups))] + [groups[-1][-1]["y"] - 1.2 * th]
    return [(edges[i + 1], edges[i]) for i in range(len(groups))]


def _legend_rows(doc, items: list, hor: list, ver: list, shapes: list, inserts: list, D: dict, S: dict | None, heads: list, number: int) -> list:
    """Các dòng của MỘT bảng: D là tiêu đề cột mô tả, S là tiêu đề cột ký hiệu (có thể None)."""
    th = D["h"]
    x_sym = S["x"] if S else D["x"] - th
    left_need = x_sym + .5 * th
    rules = sorted((r for r in hor if r[0] <= left_need and r[1] >= D["x"] and r[2] < D["lo"] + .2 * th), key=lambda r: -r[2])
    reach = max([r[1] for r in rules] + [D["x"]])
    below = [g["hi"] for g in heads if g is not D and g is not S and g["hi"] + th < D["lo"] and x_sym - 14 * th <= g["x"] <= reach]
    chain = []
    for r in rules:
        if below and r[2] <= max(below) + 3 * th:                      # tới tiêu đề của một bảng nằm dưới: dừng
            break
        if chain and chain[-1][2] - r[2] > 16 * th:
            break
        if chain and chain[-1][2] - r[2] < .3 * th:                    # hai nét kẻ chồng nhau là một nét
            continue
        chain.append(r)
    right = max((r[1] for r in chain), default=D["x"] + 60 * th)
    beside = [g["x"] for g in heads if g is not D and g is not S and g["x"] > D["x"] + th and abs(g["lo"] - D["lo"]) <= 3.5 * th]
    if beside:                                                         # hai nhóm cột đặt cạnh nhau dùng chung nét kẻ ngang: nhóm này dừng trước nhóm kia
        right = min(right, min(beside) - 2 * th)
    bands = _legend_bands(chain, items, D, left_need, right)
    if not bands:
        return []
    top, bottom = bands[0][1], bands[-1][0]
    cover = {}
    for y0, y1, x in ver:                                              # nét kẻ đứng của bảng: nét phủ quá nửa chiều cao bảng
        if x_sym - 14 * th <= x < D["x"]:
            k = round(x / (.3 * th))
            cover[k] = cover.get(k, 0.0) + max(0.0, min(y1, top) - max(y0, bottom))
    solid = sorted(k * .3 * th for k, c in cover.items() if c >= .6 * (top - bottom))
    edge = [x for x in solid if x <= x_sym + .5 * th] if S else []     # cạnh trái của bảng: nét kẻ đứng gần tiêu đề cột ký hiệu nhất; không có thì đầu nét kẻ ngang (không quá xa tiêu đề)
    left = max(edge) if edge else min((r[0] for r in chain), default=x_sym - th)
    if S and not edge:
        left = max(left, x_sym - 2 * th)
    inner = [x for x in solid if left + .5 * th < x < D["x"]]           # nét kẻ đứng giữa hai cột
    split = max(inner) if inner else x_sym + .3 * (D["x"] - x_sym)
    cell_w = max(split - left, th)
    box = [i for i in items if left - th <= i["x"] <= right and bottom - th <= i["y"] <= top + th]
    near = []
    for e in inserts:
        ix, iy = e.dxf.insert[0], e.dxf.insert[1]
        if left - cell_w <= ix <= split + cell_w and bottom - 6 * th <= iy <= top + 6 * th:
            c = _legend_centre(e)
            near.append((*(c[0] if c and c[1] <= 1.6 * max(cell_w, top - bottom) else (ix, iy)), e.dxf.name))
    drawn = [s for s in shapes if left - th <= s[0] <= split + th and bottom - th <= s[1] <= top + th and s[2] <= cell_w * 1.02]
    rows = []
    for k, (lo, hi) in enumerate(bands):
        words = sorted((i for i in box if split - .2 * th <= i["x"] and lo < i["y"] < hi), key=lambda i: (-i["y"], i["x"]))
        lines = []
        for it in words:
            if lines and abs(lines[-1][0] - it["y"]) <= .3 * it["h"]:
                lines[-1][1].extend(it["lines"])
            else:
                lines.append([it["y"], list(it["lines"])])
        texts = [" ".join(parts) for _, parts in lines]
        if not texts:
            continue
        vn, en = _legend_languages(texts)
        inside = lambda x, y: left - .2 * th <= x <= split + .2 * th and lo < y < hi

        def border(s):                                                 # nét kẻ của chính bảng (cạnh ô, khung ô) không phải ký hiệu
            x, y, w, h = s[:4]
            if h >= .8 * (hi - lo) and w <= .02 * h + 1e-6 and min(abs(x - left), abs(x - split), abs(x - right)) <= .5 * th:
                return True
            if w >= .8 * cell_w and h <= .02 * w + 1e-6 and min(abs(y - lo), abs(y - hi)) <= .5 * th:
                return True
            return w >= .9 * cell_w and h >= .9 * (hi - lo)
        loose = {}
        for s in drawn:
            if inside(s[0], s[1]) and s[3] <= (hi - lo) * 1.02 and not border(s):
                st = _legend_style(doc, s[4])
                key = tuple(sorted(st.items()))
                loose[key] = [st, loose.get(key, [None, 0])[1] + 1]
        names = []
        for _, _, n in sorted((b for b in near if inside(b[0], b[1])), key=lambda b: (b[0], -b[1])):
            if n not in names:
                names.append(n)
        labels = [t for i in sorted((i for i in box if left - .2 * th <= i["x"] < split - .2 * th and lo < i["y"] < hi), key=lambda i: (i["x"], -i["y"])) for t in i["lines"]]
        rows.append({"table": number, "row": k + 1, "description": vn, "description_en": en, "blocks": names, "lines": [{**st, "n": n} for st, n in loose.values()],
                     "labels": labels, "at": [round((left + split) / 2, 1), round((lo + hi) / 2, 1)]})
    return rows


def read_legend(doc) -> list:
    """Đọc mọi bảng KÝ HIỆU – MÔ TẢ trong tệp (Model và các layout); chỉ đọc, không sửa tài liệu.

    Một bảng là cặp tiêu đề cột «KÝ HIỆU / SYMBOL» và «MÔ TẢ / DESCRIPTION» (hai nhóm cột đặt cạnh nhau là hai bảng). Dòng chia theo các nét kẻ ngang dưới tiêu đề;
    ô ký hiệu là phần bên trái nét kẻ đứng giữa hai cột (không có nét kẻ đứng thì cắt theo vị trí tiêu đề). Trả mỗi dòng có chữ mô tả:
    {layout, table, row, description (tiếng Việt), description_en, blocks (tên khối chèn trong ô ký hiệu, từ trái sang phải),
     lines [{layer, color (ACI đã quy về màu thật), linetype (đã quy về kiểu nét thật), width, kind, n}] cho nét vẽ rời trong ô (ống, cung, vòng tròn), labels (chữ trong ô ký hiệu), at}.
    """
    out = []
    for space in doc.layouts:
        items = [it for it in (_legend_text(e) for e in space if e.dxftype() in ("TEXT", "MTEXT")) if it]
        desc = _legend_heads(items, LEGEND_DESC)
        if not desc:
            continue
        sym = _legend_heads(items, LEGEND_SYMBOL)
        hor, ver = _legend_segments(space)
        shapes, inserts = _legend_shapes(space), [e for e in space if e.dxftype() == "INSERT"]
        for n, D in enumerate(sorted(desc, key=lambda g: (-round(g["lo"] / (3 * g["h"])), g["x"])), 1):
            at_left = [s for s in sym if s["x"] < D["x"] and abs(s["lo"] - D["lo"]) <= 3.5 * D["h"]]
            S = max(at_left, key=lambda s: s["x"]) if at_left else None
            out += [{"layout": space.name, **r} for r in _legend_rows(doc, items, hor, ver, shapes, inserts, D, S, desc + sym, n)]
    return out


def _shown(entities, layers):
    """Các đối tượng đang hiện: bỏ cờ invisible, lớp tắt hoặc đóng băng; khối lồng được bung ra và áp cùng luật."""
    for e in entities:
        if e.dxf.get("invisible", 0):
            continue
        lay = layers.get(e.dxf.layer) if e.dxf.hasattr("layer") and e.dxf.layer in layers else None
        if lay is not None and (lay.is_off() or lay.is_frozen()):
            continue
        if e.dxftype() == "INSERT":
            yield from _shown(e.multi_insert() if e.mcount > 1 else e.virtual_entities(), layers)
        else:
            yield e


def visible_outline(block, step: float = 0.5) -> list:
    """Như `block_outline`, nhưng chỉ lấy nét đang HIỆN: khối động của nhà thầu chứa mọi trạng thái, mỗi trạng thái đánh cờ invisible cho các phần không dùng;
    `block_outline` vẽ chồng tất cả, hàm này chỉ vẽ phần của trạng thái đang chọn (cờ invisible, lớp tắt hoặc đóng băng, kể cả trong khối lồng)."""
    from ezdxf import path as ezpath
    from ezdxf.disassemble import recursive_decompose
    out = []
    for e in recursive_decompose(list(_shown(block, block.doc.layers))):
        if e.dxftype() in ("ATTDEF", "ATTRIB", "TEXT", "MTEXT", "POINT", "DIMENSION"):
            continue
        try:
            pts = [(v.x, v.y) for v in ezpath.make_path(e).flattening(step)]
        except Exception:                                              # đối tượng không đổi được thành đường: bỏ, không làm hỏng cả khối
            continue
        if len(pts) > 1:
            out.append(pts)
    return out


def legend_sidecar(library: Path) -> Path:
    """Tệp .json đi kèm một thư viện khối: cùng tên, đuôi .json."""
    return Path(library).with_suffix(".json")


def legend_info(library: Path | None) -> dict:
    """Nội dung tệp .json kèm thư viện: {names, groups, conduits, junction, source}; khoá của `names` đã chuẩn hoá. Không có tệp hoặc tệp hỏng thì {}."""
    if not library:
        return {}
    try:
        data = json.loads(legend_sidecar(library).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict):
        return {}
    data["names"] = {legend_key(k): v for k, v in (data.get("names") or {}).items()}
    return data


def legend_names(library: Path | None) -> dict:
    """{mô tả đã chuẩn hoá: tên khối} của một thư viện, đọc từ tệp .json kèm theo; không có tệp thì {}."""
    return legend_info(library).get("names", {})


def legend_block(names: dict, text) -> str | None:
    """Tên khối cho một mô tả ở bảng ký hiệu của hồ sơ thiết kế. Khớp nguyên câu sau khi chuẩn hoá; không thì khớp khi mô tả nằm trọn (theo từ) trong đúng MỘT tên của thư viện
    hoặc ngược lại (cả hai từ hai từ trở lên); nhiều tên cùng khớp thì không đoán, trả None."""
    key = legend_key(text)
    if not key or not names:
        return None
    if key in names:
        return names[key]
    padded = f" {key} "
    hit = {v for k, v in names.items() if len(k.split()) >= 2 and len(key.split()) >= 2 and (f" {k} " in padded or padded in f" {k} ")}
    return hit.pop() if len(hit) == 1 else None


def conduit_linetype(doc, size: str, std: dict | None = None, pattern: dict | None = None) -> str:
    """Bảo đảm tài liệu có kiểu nét phức tên `size` (ví dụ «D20»): gạch, chữ cỡ ống, gạch… như tuyến ống của nhà thầu. Trả tên kiểu nét; đã có thì giữ nguyên.

    Không có `pattern`: độ dài tính theo mm GIẤY (một đơn vị nét là 1 mm khi `ltscale` của đối tượng là 1): gạch 6 mm, khoảng trống cho chữ, chữ cao bằng cỡ chữ nhỏ
    của mẫu (2 mm) đặt giữa tim nét, đúng kiểu chữ của mẫu. Đối tượng dùng kiểu nét này đặt `ltscale` = `linetype_scale(doc, tỉ lệ in)`.
    `pattern` (DI-33, quy định `conduit_sizes.pattern`): độ dài theo mm THẬT như bộ shop mẫu của nhà thầu, không đổi theo tỉ lệ tờ: {"dash_mm": gạch, "pad_mm": hở trước chữ,
    "text_mm": chữ cao, "step_mm": bước (tuỳ chọn; thiếu thì bước = gạch + hở + chữ + hở, làm tròn 5 mm)}. Bộ mẫu đo được gạch 300, hở 75, chữ 50, bước 575. Kiểu nét theo
    mm thật chỉ đúng cỡ trong mọi khung nhìn khi tài liệu đặt `$PSLTSCALE` = 0 (bộ mẫu: `$PSLTSCALE` 0, `$LTSCALE` bằng tỉ lệ; ở đây giữ `$LTSCALE` 1 và ghi thẳng mm thật),
    nên hàm đặt luôn `$PSLTSCALE` = 0 và xoá bit PSLTSCALE của mọi layout giấy đã có (`set_psltscale`; layout dựng sau theo đầu tệp trong `_page`); đối tượng dùng kiểu nét
    này đặt `ltscale` 1 (`linetype_scale(doc, tỉ lệ, pattern)`).
    """
    name = str(size or "").strip()
    if not name:
        raise ValueError("thiếu cỡ ống cho kiểu nét")
    if pattern:
        doc.header["$PSLTSCALE"] = 0                                    # nét theo mm thật: khung nhìn không được nhân lại theo tỉ lệ
        set_psltscale(doc)                                             # và từng layout giấy đã có (AutoCAD đọc PSLTSCALE theo layout, không theo đầu tệp)
    if name in doc.linetypes:
        return name
    std = std or standard()
    style = text_style(doc, "A3", "small", std)
    fixed = float(doc.styles.get(style).dxf.height or 0)
    if pattern:
        dash, pad, h, grain = float(pattern.get("dash_mm", 300)), float(pattern.get("pad_mm", 75)), float(pattern.get("text_mm", 50)), 5.0
    else:
        dash, pad, h, grain = CONDUIT_DASH_MM, CONDUIT_PAD_MM, text_height("A3", "small", std), 0.5
    wide = text_width(name, h, std) / 1.25                              # bề rộng chữ, bỏ phần dư 25 % của text_width
    step = float(pattern.get("step_mm") or 0) if pattern else 0.0
    if step > dash + wide:                                             # bước đo được từ mẫu: hở trước chữ đúng pad, phần còn lại sau chữ
        gap, lead = step - dash, pad
    else:
        gap = round((wide + 2 * pad) / grain) * grain                   # chỗ cho chữ, làm tròn tới grain (0,5 mm giấy hoặc 5 mm thật)
        lead = round((gap - wide) / 2, 2)                               # chữ nằm giữa hai gạch
    spec = f'A,{dash:g},-{lead:g},["{name}",{style},S={h / fixed if fixed else h:g},R=0.0,X=0.0,Y={-h / 2:g}],-{gap - lead:g}'
    doc.linetypes.add(name, spec, description=f"{name} ____ {name} ____ {name} ____", length=dash + gap)
    return name


def linetype_scale(doc, scale: float, pattern: dict | None = None) -> float:
    """`ltscale` của đối tượng dùng kiểu nét cỡ ống (conduit_linetype) để in ở tỉ lệ 1:scale.

    Kiểu nét theo mm giấy (không `pattern`): 1 khi tài liệu đặt PSLTSCALE = 1 (mẫu của skill, đo bằng bản in AutoCAD: ltscale 1 ở tỉ lệ 1:50 ra gạch 6,0 mm, bước 12,5 mm,
    chữ cao 2,0 mm trên giấy), không thì bằng tỉ lệ. Kiểu nét theo mm thật (`pattern`, DI-33): luôn 1, tài liệu đã đặt PSLTSCALE = 0 nên Model lẫn mọi khung nhìn đều ra đúng mm thật."""
    if pattern:
        return 1.0
    return 1.0 if int(doc.header.get("$PSLTSCALE", 1)) == 1 else float(scale)


def leader_style(doc, paper: str, scale: float, std: dict | None = None) -> str:
    """Kiểu kích thước dùng cho MŨI DẪN: bản sao của kiểu kích thước đã nhân tỉ lệ, đầu mũi là mũi tên đặc (kiểu của mẫu dùng chấm tròn cho kích thước nên không dùng thẳng được),
    cỡ mũi tên bằng cỡ chữ nhỏ của khổ trên giấy. Đã có thì giữ nguyên."""
    from ezdxf import ARROWS
    std = std or standard()
    base = dim_style(doc, paper, scale, std)
    name = f"{base}_LDR"
    if name not in doc.dimstyles:
        st = doc.dimstyles.duplicate_entry(base, name)
        st.set_arrows(ldrblk=ARROWS.closed_filled)
        st.dxf.dimasz = text_height(paper, "small", std)
    return name


def add_leader(doc, space, tip: tuple, elbow: tuple, end: tuple, paper: str, scale: float, layer_name: str, std: dict | None = None, color: int = 254):
    """MŨI DẪN của một nhãn trong Model (DI-28): LEADER có đầu mũi tên đặc ở `tip` (chạm đối tượng được chú), gãy một lần ở `elbow`, kệ chữ tới `end`; cỡ mũi tên theo
    `leader_style` của khổ nhân tỉ lệ đọc, màu theo lớp. Như nhãn cáp trên tờ kéo dây của bộ cấp nguồn hầm mẫu: mỗi nhãn một mũi dẫn, đầu mũi chạm tuyến, gãy một lần."""
    std = std or standard()
    return space.add_leader([tip, elbow, end], dimstyle=leader_style(doc, paper, scale, std), dxfattribs=layer(doc, layer_name, color))


# ------------------------------------------------------------------ ghi tệp, đổi DWG
def converter() -> Path | None:
    """AutoCAD không cửa sổ (accoreconsole.exe): biến LPSPEC_ACCORECONSOLE, không thì bản AutoCAD mới nhất trong Program Files."""
    env = os.environ.get("LPSPEC_ACCORECONSOLE")
    if env:
        return Path(env) if Path(env).is_file() else None
    roots = [Path(os.environ.get(k, "")) / "Autodesk" for k in ("ProgramFiles", "ProgramW6432") if os.environ.get(k)]
    found = sorted({p for r in roots if r.is_dir() for p in r.glob("AutoCAD*/accoreconsole.exe")}, key=lambda p: p.parent.name, reverse=True)
    return found[0] if found else None


def convert(src: Path, out: Path, timeout: int = 180, version: str | None = None) -> Path | None:
    """Đổi .dxf thành .dwg hoặc ngược lại bằng AutoCAD không cửa sổ. Làm trên bản sao ở thư mục tạm; không có AutoCAD hay hỏng thì trả None."""
    exe, src, out = converter(), Path(src), Path(out)
    if not exe or not src.is_file():
        return None
    version = version or standard().get("dwg_version", "2010")
    with tempfile.TemporaryDirectory(prefix="lpspec-cad-") as tmp:
        a, b = Path(tmp) / f"vao{src.suffix.lower()}", Path(tmp) / f"ra{out.suffix.lower()}"
        shutil.copyfile(src, a)
        save = f'_TILEMODE\n0\n_SAVEAS\n{version}\n"{b.as_posix()}"\n' if out.suffix.lower() == ".dwg" else f'_DXFOUT\n"{b.as_posix()}"\n16\n'
        script = Path(tmp) / "doi.scr"
        script.write_text(save + "_QUIT\n_Y\n", encoding="ascii")
        try:
            subprocess.run([str(exe), "/i", str(a), "/s", str(script), "/l", "en-US"], capture_output=True, timeout=timeout, cwd=tmp,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except (subprocess.TimeoutExpired, OSError):
            return None
        if not b.is_file() or not b.stat().st_size:
            return None
        out.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(b, out)
    return out


def convert_many(pairs: list, workers: int = 4) -> list:
    """Đổi nhiều tệp song song: pairs = [(nguồn, đích)]. Trả danh sách đích đã ghi (None ở chỗ hỏng), cùng thứ tự."""
    if not pairs or not converter():
        return [None] * len(pairs)
    with ThreadPoolExecutor(max(1, min(workers, len(pairs)))) as ex:
        return list(ex.map(lambda p: convert(*p), pairs))


def fit_model_view(doc, margin: float = 1.05) -> tuple | None:
    """Khung nhìn của tab Model ôm toàn bộ bản vẽ, để mở tệp trong AutoCAD là thấy hình.

    Tệp mới của ezdxf lưu khung nhìn tâm (0; 0) cao 1000: bản vẽ nằm xa gốc thì mở ra màn hình trống. Trả (x0, y0, x1, y1) của bao hình, Model rỗng thì None.
    """
    from ezdxf import bbox
    ext = bbox.extents(doc.modelspace(), fast=True)
    if not ext.has_data:
        return None
    x0, y0, x1, y1 = ext.extmin.x, ext.extmin.y, ext.extmax.x, ext.extmax.y
    doc.set_modelspace_vport(height=max(y1 - y0, (x1 - x0) / 1.6, 1.0) * margin, center=((x0 + x1) / 2, (y0 + y1) / 2))
    return x0, y0, x1, y1


def save(doc, path: Path, dwg: bool = True) -> dict:
    """Ghi tài liệu ra .dxf; dwg=True thì đổi thêm ra .dwg cùng tên (cần AutoCAD)."""
    path = Path(path).with_suffix(".dxf")
    fit_model_view(doc)
    doc.saveas(path)
    made = convert(path, path.with_suffix(".dwg")) if dwg else None
    return {"dxf": path.name, "dwg": made.name if made else None}


def _plot_style_folders() -> list:
    root = Path(os.environ.get("APPDATA", "")) / "Autodesk"
    return sorted(root.glob("AutoCAD*/R*/*/Plotters/Plot Styles")) if root.is_dir() else []


def style_sheet_installed(name: str | None = None) -> bool:
    """Bảng nét in đã nằm trong thư mục Plot Styles của AutoCAD trên máy này chưa. Chưa có thì AutoCAD mở layout sẽ báo thiếu bảng nét in."""
    name = name or standard()["plot"]["style_sheet"]
    return any((d / name).is_file() for d in _plot_style_folders())


def bundled_style_sheet(std: dict | None = None) -> Path | None:
    """Tệp bảng nét in đi kèm skill (cạnh tệp mẫu rút gọn)."""
    path = PROFILE_DIR / "cad" / (std or standard())["plot"]["style_sheet"]
    return path if path.is_file() else None


def install_style_sheet(std: dict | None = None) -> dict:
    """Chép bảng nét in đi kèm skill vào thư mục Plot Styles của từng bản AutoCAD trên máy. Tệp đã có thì giữ nguyên, không ghi đè."""
    src, folders = bundled_style_sheet(std), _plot_style_folders()
    if not src:
        raise FileNotFoundError("skill không kèm tệp bảng nét in (profiles/cad/*.ctb)")
    copied, kept = [], []
    for d in folders:
        if (d / src.name).is_file():
            kept.append(str(d))
        else:
            shutil.copyfile(src, d / src.name)
            copied.append(str(d))
    return {"style_sheet": src.name, "copied": copied, "kept": kept, "autocad_found": bool(folders)}


def bundle_status(std: dict | None = None) -> dict:
    """Bộ mẫu CAD đi kèm skill có đủ không và máy làm được gì: tệp mẫu rút gọn (lớp, kiểu chữ, khối), bảng nét in, AutoCAD để đổi DWG và in thử."""
    std = std or standard()
    tpl, exe, missing = template_path(std), converter(), []
    if tpl:
        import ezdxf
        doc = ezdxf.readfile(tpl)
        need = {"lớp": (set(std["layers"].values()), {x.dxf.name for x in doc.layers}),
                "kiểu chữ": (set(std["style"]["small"].values()), {x.dxf.name for x in doc.styles}),
                "kiểu kích thước": (set(std["dim_style"].values()), {x.dxf.name for x in doc.dimstyles}),
                "khối": (set(std["main_title"].values()), {b.name for b in doc.blocks})}
        missing = [f"{kind} {name}" for kind, (want, have) in need.items() for name in sorted(want - have)]
    return {"template": str(tpl) if tpl else None, "template_missing": missing, "style_sheet_bundled": bool(bundled_style_sheet(std)),
            "style_sheet_installed": style_sheet_installed(std["plot"]["style_sheet"]), "converter": str(exe) if exe else None,
            "ok": bool(tpl) and not missing and bool(bundled_style_sheet(std))}


def plot_without_autocad(src: Path, pdf: Path, layout: str, paper: str, style_sheet: str | None = None, timeout: int = 180) -> dict | None:
    """In một layout ra PDF bằng bộ đọc CAD thứ hai (maiyulao-cad, không cần AutoCAD), từ tệp .dwg hoặc .dxf. Dùng bảng nét in đi kèm skill và phông Arial
    (phông Arial Narrow của mẫu thiếu chữ có dấu với công cụ này, nên bề rộng chữ trên bản in này rộng hơn bản AutoCAD in). Hỏng thì trả None."""
    import os

    from . import ext_revision
    std, src = standard(), Path(src)
    if not src.is_file():
        return None
    wanted = style_sheet or std["plot"]["style_sheet"]
    font = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts" / "arial.ttf"
    out = ext_revision.maiyulao_plot(src, Path(pdf), layout, bundled_style_sheet(std), font, timeout)
    if out.get("error"):
        return None
    return {"pdf": str(pdf), "layout": layout, "paper": paper, "style_sheet": wanted, "style_sheet_wanted": wanted, "style_sheet_installed": bundled_style_sheet(std) is not None,
            "engine": "maiyulao-cad", "font": out.get("font"), "missing_glyphs": out.get("missing_glyphs", 0), "degraded": out.get("degraded", False)}


def _regen_copy(dwg: Path, layout: str, out: Path) -> bool:
    """Bản .dwg tạm để in, dựng lại từ tệp .dxf cùng tên với `layout` là layout kích hoạt (DI-33, đo 26/12/2026 bằng accoreconsole): AutoCAD không cửa sổ chỉ sinh nét đứt của
    kiểu nét theo đơn vị Model (`$PSLTSCALE` 0) cho layout đang kích hoạt lúc mở tệp .dxf; in layout khác từ tệp .dwg thì mọi tuyến ống ra nét liền, không chữ cỡ ống, dù đã đổi
    layout, REGENALL hay lưu lại trong cùng phiên. Không có .dxf cùng tên, tài liệu đặt `$PSLTSCALE` 1, hay không có layout đó thì trả False (in thẳng bản .dwg như trước).
    Gốc đo được 26/12/2026: AutoCAD giữ PSLTSCALE theo từng layout (`set_psltscale`); layout đã xoá bit đó thì in thẳng từ .dwg vẫn ra chữ D20 (đo: layout không kích hoạt, 36 chữ D20
    cả hai cách), nên chỉ dựng lại khi layout cần in còn bật bit (tệp dựng bằng lõi cũ)."""
    import ezdxf
    src = dwg if dwg.suffix.lower() == ".dxf" else dwg.with_suffix(".dxf")
    if not src.is_file():
        return False
    try:
        doc = ezdxf.readfile(src)
    except Exception:
        return False
    if int(doc.header.get("$PSLTSCALE", 1)) != 0 or layout not in doc.layouts:
        return False
    if not int(doc.layouts.get(layout).dxf.get("layout_flags", 1)) & 1:
        return False                                                   # layout đã mang PSLTSCALE 0 riêng: AutoCAD mở .dwg là dựng đúng nét, không cần dựng lại từ .dxf
    doc.layouts.set_active_layout(layout)
    staged = out.with_suffix(".dxf")
    doc.saveas(staged)
    return convert(staged, out) is not None


def plot(dwg: Path, pdf: Path, layout: str | None = None, paper: str | None = None, style_sheet: str | None = None, timeout: int = 180, engine: str = "auto") -> dict | None:
    """In thử một layout ra PDF, tỉ lệ 1:1, đúng khổ giấy của quy định. `engine`: "autocad" | "rust" | "auto" (AutoCAD khi máy có và tệp là .dwg, không thì bộ đọc CAD thứ hai).

    AutoCAD: bảng nét in của quy định chưa cài thì in bằng monochrome.ctb và ghi rõ trong kết quả. Không in được bằng cách nào thì trả None. Kết quả có `engine`.
    """
    exe, dwg, pdf, std = converter(), Path(dwg), Path(pdf), standard()
    paper = paper or next((p for p in ORDER if layout and layout.startswith(p)), None)
    if not paper or not layout:
        raise ValueError("cần tên layout và khổ giấy để in thử")
    if engine == "rust" or engine == "auto" and (not exe or dwg.suffix.lower() != ".dwg"):
        return plot_without_autocad(dwg, pdf, layout, paper, style_sheet, timeout)
    if not exe or not dwg.is_file():
        return None
    w, h = std["paper"][paper][:2]
    wanted = style_sheet or std["plot"]["style_sheet"]
    used = wanted if style_sheet_installed(wanted) else "monochrome.ctb"
    media = f"{std['plot']['media'].format(paper=paper).replace('_', ' ')} ({w:.2f} x {h:.2f} MM)"
    with tempfile.TemporaryDirectory(prefix="lpspec-in-") as tmp:
        a, b = Path(tmp) / "vao.dwg", Path(tmp) / "ra.pdf"
        regen = _regen_copy(dwg, layout, a)                            # kiểu nét theo mm thật chỉ in đúng khi layout cần in là layout kích hoạt lúc đổi từ .dxf
        if not regen:
            shutil.copyfile(dwg, a)
        answers = ["_-PLOT", "_Y", layout, std["plot"]["device"], media, "_M", "_L", "_N", "_L", "1:1", "0,0", "_Y", used, "_Y", "_N", "_N", "_N", f'"{b.as_posix()}"', "_N", "_Y", "_QUIT", "_Y"]
        script = Path(tmp) / "in.scr"
        script.write_text("\n".join(answers) + "\n", encoding="utf-8")
        try:
            subprocess.run([str(exe), "/i", str(a), "/s", str(script), "/l", "en-US"], capture_output=True, timeout=timeout, cwd=tmp, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except (subprocess.TimeoutExpired, OSError):
            return None
        if not b.is_file() or not b.stat().st_size:
            return None
        pdf.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(b, pdf)
    return {"pdf": str(pdf), "layout": layout, "paper": paper, "style_sheet": used, "style_sheet_wanted": wanted, "style_sheet_installed": used == wanted, "engine": "autocad", "regen_from_dxf": regen}


# ------------------------------------------------------------------ nghiệm thu
def read_back(path: Path, doc=None) -> dict:
    """Đọc lại một tệp .dxf đã ghi: layout, khổ giấy, bảng nét in, tỉ lệ khung nhìn, ô khung tên, số đối tượng theo lớp, đối tượng đặt màu riêng. `doc`: tài liệu đã mở sẵn, khỏi đọc tệp lần nữa."""
    import ezdxf
    doc = doc or ezdxf.readfile(path)
    out = {"layers": {}, "own_color": 0, "layouts": []}
    for e in doc.modelspace():
        out["layers"][e.dxf.layer] = out["layers"].get(e.dxf.layer, 0) + 1
        out["own_color"] += e.dxf.get("color", 256) != 256
    for psp in doc.layouts:
        if psp.name == "Model":
            continue
        g, views, fields, blocks = psp.dxf, [], {}, []
        for e in psp:
            if e.dxftype() == "VIEWPORT" and e.dxf.get("id", 0) != 1:
                views.append({"scale": round(e.dxf.view_height / e.dxf.height, 3), "size_mm": [round(e.dxf.width, 1), round(e.dxf.height, 1)], "layer": e.dxf.layer,
                              "locked": bool(e.dxf.get("flags", 0) & LOCKED), "view_center": [round(v, 1) for v in list(e.dxf.view_center_point)[:2]], "frozen": sorted(e.frozen_layers)})
            elif e.dxftype() == "INSERT":
                blocks.append(e.dxf.name)
                fields.update({a.dxf.tag: a.dxf.text for a in e.attribs})
        out["layouts"].append({"name": psp.name, "paper_mm": [g.paper_width, g.paper_height], "media": g.paper_size, "device": g.plot_configuration_file,
                               "style_sheet": g.current_style_sheet, "plot_scale": [g.scale_numerator, g.scale_denominator], "viewports": views, "blocks": blocks, "fields": fields})
    out["text_styles"] = sorted(s.dxf.name for s in doc.styles)
    out["dim_styles"] = sorted(d.dxf.name for d in doc.dimstyles)
    return out
