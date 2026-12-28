# -*- coding: utf-8 -*-
"""Lớp bọc GỌI NGOÀI cho hai repo "xử lý thay đổi bản vẽ" (đối chứng độc lập cho lpspec.diff).

  opentakeoff   Kentucky-ai/opentakeoff @ 114fd734   AGPL-3.0   so revision hai tờ PDF vector:
                căn chỉnh theo nét vẽ, vùng nét thêm/bớt/sửa/dời, đám mây revision + tam giác delta,
                khung tên tách riêng, so chữ theo dòng in. Chạy tất định, không cần tài khoản.
  maiyulao-cad  daugf2527/maiyulao-cad @ 339e1335    AGPL-3.0   CLI Rust `maiyulao-cad diff A B`
                cho DWG / DXF / PDF vector; cần bản dựng sẵn (xem maiyulao_install_hint()).

GIẤY PHÉP — cả hai là AGPL-3.0. File này KHÔNG chứa và KHÔNG import mã của họ: mọi thứ chạy trong
TIẾN TRÌNH CON, kết quả về qua JSON trên stdout. Mã nguồn của họ chỉ nằm trong vendor/.

opentakeoff không có hàm "so hai file PDF": điểm vào thật là `revision_api.compare(project_id, base,
incoming, …)` đọc tờ từ kho dự án của ứng dụng. Tiến trình con dựng một "dự án" tạm (hai file chép vào
<tmp>/p/source/), thay lớp kho dự án / đăng nhập bằng mô-đun rỗng trong bộ nhớ, CHẶN MẠNG, rồi gọi
đúng hàm đó. Chữ của tờ do tiến trình con đọc bằng PyMuPDF và đưa vào qua tham số `text_pages` có sẵn
của hàm (bộ đọc chữ miễn phí của họ là một CLI Node chạy pdf.js, không kéo về). Không đường nào chạm
Plan Indexer, mô hình AI hay dịch vụ trả phí.

Toạ độ: opentakeoff trả "canvas px" của tờ CŨ = 2 px / điểm PDF, gốc trên-trái, khung NHÌN (đã áp
xoay trang) — chia 2 là ra đúng hệ của lpspec.extract (trang đã bỏ xoay). `box` = tờ cũ, `box_new` =
cùng vùng đó trên tờ mới (qua phép căn chỉnh ngược).

Chạy tay:  python -m lpspec.ext_revision <old.pdf> <new.pdf>
"""
from __future__ import annotations

import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from .config import VENDOR_DIR

OPENTAKEOFF_DIR = Path(os.environ.get("LPSPEC_OPENTAKEOFF", VENDOR_DIR / "opentakeoff"))
OPENTAKEOFF_COMMIT = "114fd734b52b3bb340add6248fa49a77d09cf412"
OPENTAKEOFF_BACKEND = OPENTAKEOFF_DIR / "backend"
OPENTAKEOFF_PYDEPS = OPENTAKEOFF_DIR / "_pydeps"        # pypdfium2 >= 5.9 + pypdf >= 6.21, cài riêng (venv chung ghim bản cũ cho docling)

MAIYULAO_DIR = Path(os.environ.get("LPSPEC_MAIYULAO", VENDOR_DIR / "maiyulao-cad"))
MAIYULAO_COMMIT = "339e13351df269e141fcfdcc84bc19e4a3e8385f"
MAIYULAO_RELEASE = "v12.0.0"                           # bản dựng sẵn gần commit ghim nhất (tag 21/12, commit ghim 22/12)
MAIYULAO_ZIP = "maiyulao-cad-v12.0.0-windows-x86_64.zip"
MAIYULAO_ZIP_SHA256 = "79f54ec51bd602f2ac6b1a3a634ffe06c2aca63a0891a2bb3e23d4cb4fc1b109"
MAIYULAO_INPUT_EXT = (".dwg", ".dxf", ".pdf")

_SENTINEL = "@@LPSPEC_JSON@@"
PX_PER_PT = 2.0                                         # "canvas px" của opentakeoff trên mỗi điểm PDF
TINY_PT = 1.0                                           # vùng có cạnh lớn nhất < 1 pt (0,35 mm) được gắn cờ `tiny`


# ---------------------------------------------------------------- có mặt hay không

def _head_commit(repo: Path) -> str:
    """SHA đang checkout (HEAD tách rời ghi thẳng SHA trong .git/HEAD); '' khi không đọc được."""
    try:
        head = (repo / ".git" / "HEAD").read_text(encoding="ascii").strip()
    except OSError:
        return ""
    return "" if head.startswith("ref:") else head


def maiyulao_exe() -> Path | None:
    """Tìm maiyulao-cad.exe: biến LPSPEC_MAIYULAO_EXE -> vendor/maiyulao-cad/bin -> PATH."""
    env = os.environ.get("LPSPEC_MAIYULAO_EXE")
    if env and Path(env).is_file():
        return Path(env)
    for cand in sorted((MAIYULAO_DIR / "bin").glob("**/maiyulao-cad*.exe")) if (MAIYULAO_DIR / "bin").is_dir() else []:
        return cand
    found = shutil.which("maiyulao-cad")
    return Path(found) if found else None


def available() -> dict:
    return {
        "opentakeoff": (OPENTAKEOFF_BACKEND / "revision_api.py").is_file()
                       and (OPENTAKEOFF_PYDEPS / "pypdfium2").is_dir(),
        "maiyulao-cad": maiyulao_exe() is not None,
    }


def maiyulao_install_hint() -> str:
    return (f"bấm lại CAI-DAT.cmd (hoặc chạy scripts/cai_cong_cu.ps1). Cách tay: gh release download {MAIYULAO_RELEASE} -R daugf2527/maiyulao-cad -p {MAIYULAO_ZIP} -D <tmp>; "
            f"kiểm SHA-256 = {MAIYULAO_ZIP_SHA256}; giải nén vào {MAIYULAO_DIR / 'bin'}")


# ---------------------------------------------------------------- opentakeoff

# Mã chạy TRONG tiến trình con (sys.path có vendor/opentakeoff/backend). Đây là mã của lp-spec, chỉ
# GỌI hàm công khai của opentakeoff; không dòng nào chép từ repo đó.
_OT_DRIVER = r'''
import json, shutil, socket, sys, time, traceback, types
from pathlib import Path

SENTINEL = sys.argv[5]

def emit(obj):
    sys.stdout.write("\n" + SENTINEL + json.dumps(obj, ensure_ascii=False, default=str) + "\n")
    sys.stdout.flush()

def _blocked(*a, **k):
    raise OSError("lp-spec: mạng bị chặn trong tiến trình con opentakeoff")
socket.socket.connect = _blocked
socket.socket.connect_ex = _blocked
socket.create_connection = _blocked

old, new, mode, want_text = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3], sys.argv[4] == "1"
work = Path(sys.argv[6])                              # thư mục tạm do tiến trình CHA tạo và dọn
try:
    src = work / "p" / "source"
    src.mkdir(parents=True)
    for f, name in ((old, "base.pdf"), (new, "incoming.pdf")):
        shutil.copyfile(f, src / name)                # bản sao riêng: file gốc trong stage/ chỉ bị ĐỌC

    # Lớp kho dự án / đăng nhập / bộ đọc chữ Node / phả hệ addendum của ứng dụng -> mô-đun rỗng.
    deps = types.ModuleType("deps")
    deps.current_user = lambda *a, **k: {}
    deps.require_auth = lambda *a, **k: None
    store = types.ModuleType("store")
    store.PROJECTS_DIR = work
    store.get_project = lambda pid: {}
    store.is_safe_id = lambda pid: True
    osr = types.ModuleType("os_reading")              # "có bộ đọc miễn phí", nhưng chữ đã được đưa sẵn
    osr.use = lambda pid="": True
    osr.page_text_runs = lambda *a, **k: None
    osr.page_text_runs_many = lambda *a, **k: {}
    pairs = types.ModuleType("compare_pairs")         # phả hệ tờ theo sổ addendum: không có sổ -> không cảnh báo
    pairs.describe = lambda *a, **k: ({}, [])
    sys.modules.update(deps=deps, store=store, os_reading=osr, compare_pairs=pairs)

    def text_page(path):
        """Chữ lớp text của trang 1 theo dạng bộ đọc miễn phí trả: spans trong px (2 px/điểm), khung nhìn."""
        import pymupdf
        doc = pymupdf.open(path)
        try:
            page = doc[0]
            if page.rotation:
                page.remove_rotation()
            w, h = page.rect.width, page.rect.height
            spans = []
            for blk in page.get_text("dict").get("blocks", []):
                if blk.get("type") != 0:
                    continue
                for ln in blk.get("lines", []):
                    dx, dy = ln.get("dir", (1.0, 0.0))
                    rot = (0 if dx >= 0 else 180) if abs(dx) >= abs(dy) else (90 if dy > 0 else 270)
                    for sp in ln.get("spans", []):
                        if not str(sp.get("text") or "").strip():
                            continue
                        x0, y0, x1, y1 = sp["bbox"]
                        spans.append({"str": sp["text"], "x0": x0 * 2, "y0": y0 * 2, "x1": x1 * 2, "y1": y1 * 2,
                                      "rot": rot, "source": "text"})
            return {"width_px": w * 2, "height_px": h * 2, "spans": spans}
        finally:
            doc.close()

    t0 = time.perf_counter()
    text_pages, n_spans = None, [0, 0]
    if want_text:
        text_pages = {"base.pdf": text_page(src / "base.pdf"), "incoming.pdf": text_page(src / "incoming.pdf")}
        n_spans = [len(text_pages["base.pdf"]["spans"]), len(text_pages["incoming.pdf"]["spans"])]
    t_text = time.perf_counter() - t0

    import revision_api
    t0 = time.perf_counter()
    out = revision_api.compare("p", "base.pdf", "incoming.pdf", mode=mode, ann={}, text=want_text,
                               text_pages=text_pages)
    t_cmp = time.perf_counter() - t0
    drop = ("hull", "bounds_norm", "polygon_norm", "shape_ids", "segments", "cells", "kinds", "_moves", "_tag_moves")
    slim = lambda d: {k: v for k, v in d.items() if k not in drop}
    emit({"ok": True, "method": out.get("method"), "alignment": out.get("alignment"), "page_px": out.get("page_px"),
          "regions": [slim(r) for r in out.get("regions") or []],
          "hints": [slim(h) for h in out.get("hints") or []],
          "sheet_issue_changes": [slim(i) for i in out.get("sheet_issue_changes") or []],
          "minor_text": [slim(m) for m in out.get("minor_text") or []],
          "stats": out.get("stats"), "notes": out.get("notes"), "dpi": out.get("dpi"),
          "text_spans": n_spans, "seconds_text": round(t_text, 2), "seconds_compare": round(t_cmp, 2)})
except BaseException as e:                              # kể cả HTTPException(404/422) của hàm compare
    detail = getattr(e, "detail", None)
    emit({"ok": False, "error": f"{type(e).__name__}: {detail if detail is not None else e}",
          "trace": traceback.format_exc().strip().splitlines()[-6:]})
    sys.exit(2)
'''


def _to_pt(b) -> list:
    return [round(v / PX_PER_PT, 2) for v in b]


def _to_new_frame(al: dict, box_px) -> list:
    """Hộp ở khung tờ CŨ (canvas px) -> hộp bao của nó ở khung tờ MỚI (điểm PDF).

    Phép căn chỉnh của opentakeoff: p_cũ = scale · R(rotation) · p_mới + (dx, dy)  => đảo lại ở đây.
    """
    s = float(al.get("scale") or 1.0)
    r = math.radians(float(al.get("rotation") or 0.0))
    dx, dy = float(al.get("dx") or 0.0), float(al.get("dy") or 0.0)
    c, n = math.cos(-r) / s, math.sin(-r) / s
    xs, ys = [], []
    for x, y in ((box_px[0], box_px[1]), (box_px[2], box_px[1]), (box_px[2], box_px[3]), (box_px[0], box_px[3])):
        x, y = x - dx, y - dy
        xs.append(c * x - n * y)
        ys.append(n * x + c * y)
    return [round(min(xs) / PX_PER_PT, 2), round(min(ys) / PX_PER_PT, 2),
            round(max(xs) / PX_PER_PT, 2), round(max(ys) / PX_PER_PT, 2)]


_MARKER_WORDS = {"outside_cloud", "in_cloud"}


def _normalise(raw: dict) -> dict:
    """JSON thô của tiến trình con -> dict chuẩn hoá của lp-spec (mỗi thay đổi một mục có box điểm PDF)."""
    al = raw.get("alignment") or {}
    changes: list[dict] = []

    def add(kind: str, bounds, source: str, detail: str, **extra):
        item = {"kind": kind, "box": _to_pt(bounds), "box_new": _to_new_frame(al, bounds), "source": source,
                "detail": detail}
        if max(bounds[2] - bounds[0], bounds[3] - bounds[1]) / PX_PER_PT < TINY_PT:
            item["tiny"] = True                         # hạt nét nhỏ hơn bề rộng một nét bút: không thấy được trên bản in
        item.update({k: v for k, v in extra.items() if v not in (None, "", [])})
        changes.append(item)

    for r in raw.get("regions") or []:
        b = r.get("bounds")
        if not b:
            continue
        words = [w.get("kind") for w in r.get("words") or [] if isinstance(w, dict)]
        real = [w for w in words if w not in _MARKER_WORDS]
        source = "text" if r.get("text") else "ink" if r.get("ink") else str(raw.get("method") or "vector")
        kind = str(r.get("type") or "modified")
        if real and all(w == "moved" for w in real):
            kind = "moved"                              # cả vùng chỉ là nét cũ tịnh tiến sang chỗ mới
        if not r.get("text"):                           # vùng chỉ-chữ được kể ở vòng text_changes bên dưới
            add(kind, b, source, str(r.get("summary") or ""), id=r.get("id"), words=words,
                n_segments=r.get("segment_count"), in_cloud=r.get("in_cloud"),
                outside_cloud=r.get("outside_cloud") or None)
        for t in r.get("text_changes") or []:
            tb = t.get("bounds") or b
            before, after = t.get("before"), t.get("after")
            add("text_" + str(t.get("type") or "modified"), tb, "text",
                f"{before} -> {after}" if before and after else str(after or before or ""),
                region=r.get("id"), old_text=before, new_text=after)
    for i in raw.get("sheet_issue_changes") or []:
        if i.get("bounds"):
            add("title_block", i["bounds"], "title_block", str(i.get("summary") or i.get("kind") or ""),
                id=i.get("id"), issue_kind=i.get("kind"))
    for m in raw.get("minor_text") or []:
        if m.get("bounds"):
            add("minor_text", m["bounds"], "text", str(m.get("text") or ""), minor_type=m.get("type"))

    hints = [{"kind": h.get("kind"), "rev": h.get("rev"), "box": _to_pt(h["bounds"]),
              "box_new": _to_new_frame(al, h["bounds"]), "regions": h.get("region_ids") or [],
              "empty": bool(h.get("empty")), "detail": h.get("summary")}
             for h in raw.get("hints") or [] if h.get("bounds")]

    by_kind: dict[str, int] = {}
    for c in changes:
        by_kind[c["kind"]] = by_kind.get(c["kind"], 0) + 1
    stats = raw.get("stats") or {}
    keep = ("base_count", "incoming_count", "unchanged_count", "removed_count", "added_count", "clouds_new",
            "clouds_kept", "clouds_removed", "delta_tags", "annotation_count", "title_block_count", "text_changes",
            "schedule_changes", "ink_regions", "regions_outside_cloud", "changed_pixels", "change_ratio")
    page = raw.get("page_px") or {}
    return {
        "method": raw.get("method"),
        "coord": "điểm PDF (pt), gốc trên-trái, trang đã bỏ xoay; box = khung tờ CŨ, box_new = khung tờ MỚI",
        "alignment": {"dx_pt": round(float(al.get("dx") or 0.0) / PX_PER_PT, 3),
                      "dy_pt": round(float(al.get("dy") or 0.0) / PX_PER_PT, 3),
                      "scale": al.get("scale"), "rotation": al.get("rotation"), "method": al.get("method"),
                      "confidence": al.get("confidence"), "warning": al.get("warning"),
                      "matched_length_fraction": (al.get("quality") or {}).get("matched_length_fraction")},
        "page_pt": {k: _to_pt(v) for k, v in page.items()},
        "n_changes": len(changes), "by_kind": dict(sorted(by_kind.items())),
        "n_tiny": sum(1 for c in changes if c.get("tiny")),
        "n_regions": len(raw.get("regions") or []),
        "n_hints": len(hints), "hints": hints,
        "changes": changes,
        "stats": {k: stats[k] for k in keep if k in stats},
        "notes": raw.get("notes") or [],
        "text_source": f"PyMuPDF get_text('dict'), lớp chữ: {raw.get('text_spans')} đoạn (cũ, mới); "
                       "chú thích SHX không đưa vào" if any(raw.get("text_spans") or []) else "không đưa chữ",
        "seconds_compare": raw.get("seconds_compare"), "seconds_text": raw.get("seconds_text"),
    }


def opentakeoff_compare(old_pdf: Path, new_pdf: Path, timeout: int = 900, mode: str = "auto",
                        text: bool = True) -> dict:
    """So trang 1 của hai PDF bằng `revision_api.compare` của opentakeoff, trong tiến trình con.

    mode: "auto" (vector, tự rơi về raster khi tờ là ảnh quét) | "vector" | "raster".
    text: đưa chữ lớp text (đọc bằng PyMuPDF) cho bước so chữ / nhận nhãn delta / khung tên.
    Lỗi trả {"tool": "opentakeoff", "error": "<nguyên nhân>"} — không nuốt.
    """
    base = {"tool": "opentakeoff", "commit": OPENTAKEOFF_COMMIT}
    old_pdf, new_pdf = Path(old_pdf), Path(new_pdf)
    if not available()["opentakeoff"]:
        return {**base, "error": f"chưa cài: thiếu {OPENTAKEOFF_BACKEND / 'revision_api.py'} "
                                 f"hoặc {OPENTAKEOFF_PYDEPS / 'pypdfium2'}"}
    head = _head_commit(OPENTAKEOFF_DIR)
    if head and head != OPENTAKEOFF_COMMIT:
        base["commit_actual"] = head                    # vendor bị lệch commit ghim: vẫn chạy nhưng nói rõ
    for p in (old_pdf, new_pdf):
        if not p.is_file():
            return {**base, "error": f"không thấy file: {p}"}
    if mode not in ("auto", "vector", "raster"):
        return {**base, "error": f"mode phải là auto | vector | raster, nhận {mode!r}"}

    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join([str(OPENTAKEOFF_BACKEND), str(OPENTAKEOFF_PYDEPS)])
    env["PYTHONDONTWRITEBYTECODE"] = "1"                # không rải __pycache__ vào vendor
    env["PYTHONIOENCODING"] = "utf-8"
    for k in [k for k in env if k.startswith(("OTP_", "SPLINE_", "KENTUCKY_"))]:
        env.pop(k)                                      # không để biến môi trường bật đường trả phí / AI
    t0 = time.perf_counter()
    # Thư mục tạm do tiến trình CHA giữ: pdfium trong tiến trình con còn mở file tới lúc nó thoát, nên con tự xoá
    # trên Windows sẽ để sót (đo 22/12/2026: còn lại lpspec_ot_* trong %TEMP%).
    with tempfile.TemporaryDirectory(prefix="lpspec_ot_", ignore_cleanup_errors=True) as work:
        cmd = [sys.executable, "-X", "utf8", "-c", _OT_DRIVER, str(old_pdf.resolve()), str(new_pdf.resolve()),
               mode, "1" if text else "0", _SENTINEL, work]
        try:
            cp = subprocess.run(cmd, capture_output=True, timeout=timeout, cwd=str(OPENTAKEOFF_BACKEND), env=env)
        except subprocess.TimeoutExpired:
            return {**base, "seconds": round(time.perf_counter() - t0, 2), "error": f"quá thời gian {timeout} s"}
    seconds = round(time.perf_counter() - t0, 2)
    stdout = cp.stdout.decode("utf-8", "replace")
    line = next((ln for ln in reversed(stdout.splitlines()) if ln.startswith(_SENTINEL)), None)
    if line is None:
        tail = " | ".join(cp.stderr.decode("utf-8", "replace").strip().splitlines()[-4:])
        return {**base, "seconds": seconds, "exit": cp.returncode,
                "error": f"tiến trình con không trả JSON (exit {cp.returncode}): {tail[:600]}"}
    raw = json.loads(line[len(_SENTINEL):])
    if not raw.get("ok"):
        return {**base, "seconds": seconds, "exit": cp.returncode, "error": raw.get("error") or "lỗi không rõ",
                "trace": raw.get("trace")}
    return {**base, "exit": cp.returncode, "seconds": seconds, **_normalise(raw)}


# ---------------------------------------------------------------- maiyulao-cad

def maiyulao_diff(old_file: Path, new_file: Path, out_pdf: Path | None = None, auto_align: bool = False,
                  timeout: int = 600, layout: str = "") -> dict:
    """`maiyulao-cad diff <cũ> <mới>` — so theo THỰC THỂ CAD (added / removed / modified kèm layer, bbox).

    Nhận .dwg / .dxf / .pdf vector (PDF được chiếu thành thực thể CAD trước khi so). Cần bản dựng sẵn
    (maiyulao_install_hint()). bbox ở đơn vị bản vẽ của công cụ (DWG: đơn vị model; PDF: mm giấy) —
    KHÔNG phải điểm PDF, nên trả `coord` riêng và không tự đổi.
    """
    base = {"tool": "maiyulao-cad", "commit": MAIYULAO_COMMIT, "release": MAIYULAO_RELEASE}
    old_file, new_file = Path(old_file), Path(new_file)
    exe = maiyulao_exe()
    if exe is None:
        return {**base, "error": "chưa cài maiyulao-cad.exe — " + maiyulao_install_hint()}
    for p in (old_file, new_file):
        if not p.is_file():
            return {**base, "error": f"không thấy file: {p}"}
        if p.suffix.lower() not in MAIYULAO_INPUT_EXT:
            return {**base, "error": f"{p.name}: maiyulao-cad diff chỉ nhận {', '.join(MAIYULAO_INPUT_EXT)}"}
    cmd = [str(exe), "diff", str(old_file), str(new_file), "--json"]      # không có --json thì CLI in chữ
    if layout:                                                            # để "auto" thì hai tệp có thể rơi vào hai không gian khác nhau
        cmd += ["--layout", layout, "--allow-external-xrefs"]
    if auto_align:
        cmd.append("--auto-align")
    if out_pdf is not None:
        cmd += ["--pdf", str(out_pdf)]
    t0 = time.perf_counter()
    try:
        cp = subprocess.run(cmd, capture_output=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return {**base, "seconds": round(time.perf_counter() - t0, 2), "error": f"quá thời gian {timeout} s"}
    seconds = round(time.perf_counter() - t0, 2)
    stdout = cp.stdout.decode("utf-8", "replace").strip()
    try:
        raw = json.loads(stdout[stdout.index("{"):])
    except ValueError:
        tail = " | ".join((cp.stderr.decode("utf-8", "replace").strip() or stdout).splitlines()[-4:])
        return {**base, "seconds": seconds, "exit": cp.returncode,
                "error": f"không đọc được JSON của maiyulao-cad (exit {cp.returncode}): {tail[:600]}"}
    body = raw.get("data") if isinstance(raw.get("data"), dict) else raw
    if cp.returncode != 0 or body.get("ok") is False or raw.get("ok") is False:
        err = raw.get("error") or body.get("error") or raw
        return {**base, "seconds": seconds, "exit": cp.returncode, "error": json.dumps(err, ensure_ascii=False)[:600]}
    items = body.get("changes") or []
    changes = [{"kind": c.get("status"), "box": c.get("bbox"), "detail": c.get("detail"),
                "entity": c.get("entity_type"), "layer": c.get("layer"), "handle": c.get("handle")} for c in items]
    by_kind: dict[str, int] = {}
    for c in changes:
        by_kind[str(c["kind"])] = by_kind.get(str(c["kind"]), 0) + 1
    return {**base, "exit": cp.returncode, "seconds": seconds,
            "coord": "đơn vị bản vẽ của maiyulao-cad (không phải điểm PDF)",
            "n_changes": len(changes), "by_kind": dict(sorted(by_kind.items())),
            "totals": {k: body.get(k) for k in ("total_a", "total_b", "added", "removed", "modified", "unchanged",
                                                "total_changes") if k in body},
            # CLI chỉ liệt kê 500 mục đầu; con số thật nằm ở totals. degraded = công cụ tự báo kết quả kém tin
            "changes_truncated": bool(body.get("changes_truncated")),
            "degraded": bool(body.get("degraded")), "degraded_reasons": body.get("degraded_reasons") or [],
            "alignment": body.get("alignment"), "changes": changes,
            "out": str(out_pdf) if out_pdf and Path(out_pdf).is_file() else ""}


def maiyulao_plot(file: Path, pdf: Path, layout: str, ctb: Path | None = None, font: Path | None = None, timeout: int = 180) -> dict:
    """`maiyulao-cad render --plot` — in một layout giấy của tệp .dwg / .dxf ra PDF đúng khổ mm, không cần AutoCAD.

    `ctb`: bảng nét in mà layout khai (công cụ đòi đưa đúng tệp). `font`: phông TTF dùng cho chữ; phông thiếu chữ tiếng Việt thì công cụ báo `missing_glyphs`
    và kết quả mang `degraded` (đo 24/12/2026: Arial Narrow thiếu 16 chữ có dấu, Arial thì đủ). Lỗi trả {"error"}."""
    base = {"tool": "maiyulao-cad", "commit": MAIYULAO_COMMIT, "release": MAIYULAO_RELEASE}
    file, pdf = Path(file), Path(pdf)
    exe = maiyulao_exe()
    if exe is None:
        return {**base, "error": "chưa cài maiyulao-cad.exe — " + maiyulao_install_hint()}
    if not file.is_file() or file.suffix.lower() not in (".dwg", ".dxf"):
        return {**base, "error": f"không thấy tệp .dwg hay .dxf: {file}"}
    cmd = [str(exe), "render", str(file), "--plot", "--layout", layout, "-o", str(pdf), "--json"]
    if ctb and Path(ctb).is_file():
        cmd += ["--ctb", str(ctb)]
    if font and Path(font).is_file():
        cmd += ["--font", str(font)]
    t0 = time.perf_counter()
    pdf.parent.mkdir(parents=True, exist_ok=True)
    try:
        cp = subprocess.run(cmd, capture_output=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return {**base, "seconds": round(time.perf_counter() - t0, 2), "error": f"quá thời gian {timeout} s"}
    seconds = round(time.perf_counter() - t0, 2)
    stdout = cp.stdout.decode("utf-8", "replace").strip()
    try:
        raw = json.loads(stdout[stdout.index("{"):])
    except ValueError:
        tail = " | ".join((cp.stderr.decode("utf-8", "replace").strip() or stdout).splitlines()[-4:])
        return {**base, "seconds": seconds, "exit": cp.returncode, "error": f"không đọc được JSON của maiyulao-cad (exit {cp.returncode}): {tail[:600]}"}
    if cp.returncode != 0 or raw.get("ok") is False or not pdf.is_file():
        return {**base, "seconds": seconds, "exit": cp.returncode, "error": str(raw.get("message") or raw)[:600]}
    miss = raw.get("missing_glyphs") or {}
    return {**base, "seconds": seconds, "pdf": str(pdf), "pages": raw.get("total_pages"), "degraded": bool(raw.get("degraded")),
            "degraded_reasons": raw.get("degraded_reasons") or [], "missing_glyphs": int(miss.get("count") or 0), "font": raw.get("font_source")}


def maiyulao_audit(file: Path, timeout: int = 300, keep: int = 60) -> dict:
    """`maiyulao-cad audit <tệp>` — bộ đọc CAD thứ hai (Rust, không cần AutoCAD) soát kích thước của một tệp .dwg / .dxf, độc lập với lõi đã vẽ ra tệp đó.

    Trả số kích thước đọc được và ba loại cảnh báo: `wrong_value` (chữ ghi khác số đo thật), `anchors` (điểm neo không nằm trên hình nào: `anchor_orphaned`,
    hoặc lệch khỏi điểm bắt: `anchor_snap_drift`), `chains` (chuỗi kích thước không khép). Mỗi loại kèm tối đa `keep` mục đầu (handle, lớp, toạ độ, số ghi, số đo).
    Đây là ý kiến của công cụ ngoài: lõi không sửa theo nó, chỉ báo lại để người soát xem.
    """
    base = {"tool": "maiyulao-cad", "commit": MAIYULAO_COMMIT, "release": MAIYULAO_RELEASE}
    file = Path(file)
    exe = maiyulao_exe()
    if exe is None:
        return {**base, "error": "chưa cài maiyulao-cad.exe — " + maiyulao_install_hint()}
    if not file.is_file():
        return {**base, "error": f"không thấy file: {file}"}
    if file.suffix.lower() not in (".dwg", ".dxf"):
        return {**base, "error": f"{file.name}: maiyulao-cad audit chỉ nhận .dwg, .dxf"}
    t0 = time.perf_counter()
    try:
        cp = subprocess.run([str(exe), "audit", str(file), "--json"], capture_output=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return {**base, "seconds": round(time.perf_counter() - t0, 2), "error": f"quá thời gian {timeout} s"}
    seconds = round(time.perf_counter() - t0, 2)
    stdout = cp.stdout.decode("utf-8", "replace").strip()
    try:
        raw = json.loads(stdout[stdout.index("{"):])
    except ValueError:
        tail = " | ".join((cp.stderr.decode("utf-8", "replace").strip() or stdout).splitlines()[-4:])
        return {**base, "seconds": seconds, "exit": cp.returncode, "error": f"không đọc được JSON của maiyulao-cad (exit {cp.returncode}): {tail[:600]}"}
    body = raw.get("data") if isinstance(raw.get("data"), dict) else raw
    if cp.returncode != 0 or body.get("ok") is False:
        return {**base, "seconds": seconds, "exit": cp.returncode, "error": json.dumps(raw.get("error") or body.get("error") or raw, ensure_ascii=False)[:600]}
    pick = lambda rows: [{k: r.get(k) for k in ("handle", "layer", "x", "y", "shown", "measured_cad", "kind", "severity") if k in r} for r in (rows or [])[:keep]]
    anchors = body.get("dim_anchor_anomalies") or []
    kinds: dict[str, int] = {}
    for a in anchors:
        kinds[str(a.get("kind"))] = kinds.get(str(a.get("kind")), 0) + 1
    n_anchor = int(body.get("dim_anchor_anomalies_total", len(anchors)))
    n_chain = int(body.get("dim_chain_anomalies_total", len(body.get("dim_chain_anomalies") or [])))
    wrong = body.get("dim_anomalies") or []
    return {**base, "exit": cp.returncode, "seconds": seconds, "layout": body.get("active_layout"), "total_dims": body.get("total_dims"),
            "n_wrong_value": len(wrong), "n_anchor": n_anchor, "anchor_kinds": dict(sorted(kinds.items())), "n_chain": n_chain,
            "clean": not wrong and not n_anchor and not n_chain, "degraded": bool(body.get("degraded")),
            "wrong_value": pick(wrong), "anchors": pick(anchors), "chains": pick(body.get("dim_chain_anomalies"))}


# ---------------------------------------------------------------- chạy tay

def _main(argv: list[str]) -> int:
    if len(argv) < 2:
        print("dùng: python -m lpspec.ext_revision <old.pdf> <new.pdf> [--full] [--no-text] [--maiyulao]")
        print("công cụ sẵn có:", available())
        return 2
    old, new = Path(argv[0]), Path(argv[1])
    flags = set(argv[2:])
    if "--maiyulao" in flags:
        res = maiyulao_diff(old, new)
    else:
        res = opentakeoff_compare(old, new, text="--no-text" not in flags)
    if "--full" in flags:
        print(json.dumps(res, ensure_ascii=False, indent=1))
        return 1 if "error" in res else 0
    short = {k: v for k, v in res.items() if k not in ("changes", "hints")}
    print(json.dumps(short, ensure_ascii=False, indent=1))
    for c in (res.get("changes") or [])[:5]:
        print("  ", json.dumps({k: c[k] for k in ("kind", "box", "source", "detail") if k in c}, ensure_ascii=False)[:260])
    for h in (res.get("hints") or [])[:3]:
        print("   gợi ý:", json.dumps({k: h[k] for k in ("kind", "rev", "box", "detail")}, ensure_ascii=False)[:260])
    return 1 if "error" in res else 0


if __name__ == "__main__":
    raise SystemExit(_main(sys.argv[1:]))
