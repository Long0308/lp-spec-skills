# -*- coding: utf-8 -*-
"""Gói xem nhẹ của một hồ sơ: chỉ những tệp mà các trang HTML cần để mở xem ở máy khác.

Thư mục hồ sơ giữ cả tệp trung gian (tach-trang, stage), PDF đầy đủ từng tờ và ảnh dựng lại, nên nặng gấp nhiều lần phần người xem cần.
Mô-đun này đi từ các trang HTML ở gốc hồ sơ, lần theo mọi đường dẫn tương đối trỏ tới một tệp có thật (kể cả đường dẫn nằm trong dữ liệu
JSON nhúng trong trang và trong tệp .js đi kèm), rồi chép đúng các tệp đó sang thư mục gói, giữ nguyên cây thư mục.

  pdf="nhe"     PDF nào có bản nhẹ `<tên>.nhe.pdf` nằm cạnh thì gói bản nhẹ và đổi liên kết trong trang; PDF lớn hơn max_mb mà không có bản nhẹ thì không kèm
  pdf="khong"   không kèm PDF nào: chỉ xem trên trang HTML
  pdf="day-du"  kèm PDF đầy đủ, không giới hạn dung lượng từng tệp
  cad=True      kèm cả tệp .dwg / .dxf mà trang trỏ tới (mặc định không kèm)

Tệp không kèm thì liên kết trong trang được đổi sang `khong-kem.html`, trang này kê tên, dung lượng và lý do, để người xem không gặp liên kết chết.
Không đọc, không sửa tệp nào của hồ sơ gốc.
"""
from __future__ import annotations

import html
import json
import os
import re
import shutil
import time
import zipfile
from pathlib import Path
from urllib.parse import quote, unquote

PDF_MODES = ("nhe", "khong", "day-du")
TEXT_EXT = {".html", ".htm", ".js", ".css"}
CAD_EXT = {".dwg", ".dxf"}
STORED_EXT = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".pdf", ".xlsx", ".zip", ".woff", ".woff2", ".dwg"}      # đã nén sẵn: zip không nén lại
LIGHT = ".nhe.pdf"
MISSING_PAGE = "khong-kem.html"
MANIFEST = "goi-xem.json"
_REF = re.compile(r"""(?P<q>["'])(?P<p>[^"'<>\n\\|*?#]{1,400}?\.[A-Za-z0-9]{2,5})(?P<f>[#?][^"'<>\n]*)?(?P=q)""")
_URL = re.compile(r"""url\(\s*(?P<p>[^)'"\s#?]+\.[A-Za-z0-9]{2,5})\s*\)""")
_OUTSIDE = re.compile(r"^(?:[a-z][a-z0-9+.-]*:|//|/|#|\\)|^.:", re.I)      # có giao thức, tuyệt đối, đường dẫn mạng, có ổ đĩa


def _mb(size: int) -> float:
    return round(size / 1048576, 2)


def tokens(text: str) -> list[str]:
    """Mọi chuỗi trong trang có dáng một đường dẫn tới tệp (có đuôi), theo thứ tự gặp, không lặp."""
    seen = dict.fromkeys(m.group("p") for m in _REF.finditer(text))
    seen.update(dict.fromkeys(m.group("p") for m in _URL.finditer(text)))
    return list(seen)


_CONCAT = re.compile(r"""(["'])([^"'\n<>]{0,200})\1\s*\+\s*[^;,\n"'`]{1,120}?\+\s*(["'])([^"'\n<>/]{0,40}\.[A-Za-z0-9]{2,5})\3""")
_TAIL = re.compile(r"""[\w.\])]\s*\+\s*(["'])([^"'\n<>/]{0,40}\.[A-Za-z0-9]{2,5})\1""")
_TEMPLATE = re.compile(r"`([^`\n]{0,400}\$\{[^`\n]{0,400})`")
_GLOB_OK = re.compile(r"^[\w./*%\- ]*\.[A-Za-z0-9]{2,5}$")
GLOB_MAX = 20000                         # một mẫu khớp quá số tệp này thì coi là mẫu sai, không gói theo nó


def _fill(template: str) -> str:
    """Thay mỗi `${...}` (kể cả ngoặc lồng) của chuỗi mẫu JavaScript bằng dấu *."""
    out, i, n = [], 0, len(template)
    while i < n:
        if template.startswith("${", i):
            depth, i = 1, i + 2
            while i < n and depth:
                depth += (template[i] == "{") - (template[i] == "}")
                i += 1
            out.append("*")
        else:
            out.append(template[i])
            i += 1
    return "".join(out)


def patterns(text: str) -> list[str]:
    """Đường dẫn mà trang GHÉP lúc chạy, đổi thành mẫu có dấu *: `'data/pair_' + id + '.js'` -> data/pair_*.js;
    chuỗi mẫu `tuyen/${key}.html…` -> tuyen/*.html; `D.key + ".pdf"` -> *.pdf. Trang nạp các tệp này theo tên tính ra khi người dùng bấm,
    nên tên không nằm nguyên trong trang; gói phải lấy mọi tệp khớp mẫu."""
    whole = [m for m in _CONCAT.finditer(text)]
    found = [m.group(2) + "*" + m.group(4) for m in whole]
    inside = lambda at: any(m.start() <= at < m.end() for m in whole)                  # đuôi của một phép ghép đã bắt trọn thì không tính lại
    found += ["*" + m.group(2) for m in _TAIL.finditer(text) if not inside(m.start())]
    for m in _TEMPLATE.finditer(text):
        g = _fill(m.group(1))
        cut = re.match(r"^([\w./*%\- ]*?\.[A-Za-z0-9]{2,5})(?=\*|[?#]|$)", g)
        if cut:
            found.append(cut.group(1))
    keep = []
    for g in dict.fromkeys(found):
        g = re.sub(r"\*+", "*", g)
        if "*" in g and _GLOB_OK.match(g) and not _OUTSIDE.match(g) and ".." not in g.split("/"):
            keep.append(g)
    return keep


def matches(root: Path, base: Path, pattern: str) -> list:
    """Tệp có thật khớp một mẫu ghép động, tính từ thư mục của tệp đang đọc rồi từ gốc hồ sơ; chỉ lấy tệp nằm trong hồ sơ."""
    for home in dict.fromkeys((base, root)):
        got = []
        for f in home.glob(pattern):
            if len(got) > GLOB_MAX:
                return []
            if f.is_file() and root in f.resolve().parents:
                got.append(f.resolve())
        if got:
            return got
    return []


def resolve(root: Path, base: Path, token: str):
    """Tệp có thật mà `token` trỏ tới, tính từ thư mục của tệp đang đọc rồi từ gốc hồ sơ. Trả (tệp, thư mục làm gốc) hoặc None.
    Đường dẫn tuyệt đối, có giao thức, hoặc ra ngoài hồ sơ thì bỏ."""
    if _OUTSIDE.match(token):
        return None
    for cand in dict.fromkeys((token, unquote(token), html.unescape(token))):
        if _OUTSIDE.match(cand) or "\\\\" in cand:                         # sau khi giải mã %5C cũng không được thành đường dẫn mạng hay tuyệt đối
            continue
        for home in dict.fromkeys((base, root)):
            try:
                p = (home / cand).resolve()
            except (OSError, ValueError):
                continue
            if p.is_file() and root in p.parents:
                return p, home
    return None


def decide(target: Path, pdf: str, cad: bool, max_mb: float) -> tuple[str, str]:
    """("keep", "") | ("swap", "") | ("omit", lý do) cho một tệp mà trang trỏ tới."""
    ext, size = target.suffix.lower(), target.stat().st_size
    over = max_mb > 0 and pdf != "day-du" and size > max_mb * 1048576
    if ext in TEXT_EXT:
        return "keep", ""
    if ext in CAD_EXT:
        return ("keep", "") if cad else ("omit", "tệp CAD, gói xem không kèm (đặt cad để kèm)")
    if ext == ".pdf":
        if pdf == "khong":
            return "omit", "gói chỉ xem trang, không kèm PDF"
        if pdf == "day-du" or target.name.lower().endswith(LIGHT):
            return "keep", ""
        if target.with_name(target.name[:-4] + LIGHT).is_file():
            return "swap", ""
        return ("omit", f"PDF {_mb(size)} MB, không có bản nhẹ") if over else ("keep", "")
    return ("omit", f"tệp {_mb(size)} MB vượt mức {max_mb:g} MB mỗi tệp") if over else ("keep", "")


def plan(job_dir, pages=None, pdf: str = "nhe", cad: bool = False, max_mb: float = 25.0) -> dict:
    """Lập danh sách tệp sẽ vào gói mà chưa chép gì.

    Trả {"root", "pages", "keep": {đường dẫn: tệp nguồn}, "omit": {đường dẫn: lý do}, "swap": {pdf đầy đủ: pdf nhẹ},
         "edits": {trang: {chuỗi cũ: chuỗi mới}}}. Đường dẫn tính từ gốc hồ sơ, dùng dấu /.
    """
    if pdf not in PDF_MODES:
        raise ValueError(f"pdf phải là một trong {PDF_MODES}, nhận '{pdf}'")
    root = Path(job_dir).resolve()
    for name in pages or ():
        if _OUTSIDE.match(str(name)) or ".." in Path(str(name)).parts:
            raise ValueError(f"tên trang '{name}' phải là đường dẫn tương đối trong hồ sơ")
    start = [root / p for p in pages] if pages else sorted(root.glob("*.html"))
    gone = [p.name for p in start if not p.is_file() or root not in p.resolve().parents]
    if gone:
        raise FileNotFoundError(f"không có trang {', '.join(gone)} trong {root}")
    if not start:
        raise FileNotFoundError(f"{root} chưa có trang HTML nào: chạy các bước dựng trước")
    keep, omit, swap, edits = {}, {}, {}, {}
    queue = [p.resolve() for p in start]
    while queue:
        f = queue.pop()
        rel = f.relative_to(root).as_posix()
        if rel in keep:
            continue
        keep[rel] = f
        if f.suffix.lower() not in TEXT_EXT:
            continue
        try:
            text = f.read_text(encoding="utf-8-sig")
        except (OSError, UnicodeDecodeError):
            continue
        for token in tokens(text):
            hit = resolve(root, f.parent, token)
            if not hit:
                continue
            target, home = hit
            trel = target.relative_to(root).as_posix()
            verdict, why = decide(target, pdf, cad, max_mb)
            if verdict == "keep":
                queue.append(target)
            elif verdict == "swap":
                light = target.with_name(target.name[:-4] + LIGHT)
                swap[trel] = light.relative_to(root).as_posix()
                queue.append(light)
                edits.setdefault(rel, {})[token] = token[:-4] + LIGHT
            else:
                omit[trel] = why
                back = Path(os.path.relpath(root / MISSING_PAGE, home)).as_posix()
                edits.setdefault(rel, {})[token] = f"{back}#{quote(target.name)}"
        for pattern in patterns(text):                 # tệp trang nạp bằng tên ghép lúc chạy: không đổi được liên kết, chỉ quyết gói hay không
            for target in matches(root, f.parent, pattern):
                trel = target.relative_to(root).as_posix()
                if trel in keep or trel in omit or trel in swap:
                    continue
                verdict, why = decide(target, pdf, cad, max_mb)
                if verdict == "keep":
                    queue.append(target)
                elif verdict == "swap" and pdf == "nhe":
                    over = max_mb > 0 and target.stat().st_size > max_mb * 1048576
                    if over:
                        omit[trel] = f"PDF {_mb(target.stat().st_size)} MB; trang ghép tên tệp lúc chạy nên không đổi sang bản nhẹ được"
                    else:
                        queue.append(target)
                else:
                    omit[trel] = why + " (trang ghép tên tệp lúc chạy: liên kết này không mở được trong gói)"
    for rel in list(omit):                          # trang khác vẫn cần tệp này theo luật khác (ví dụ trỏ thẳng bản nhẹ) thì giữ
        if rel in keep:
            del omit[rel]
    return {"root": root, "pages": [p.relative_to(root).as_posix() for p in start], "keep": keep, "omit": omit, "swap": swap, "edits": edits}


def rewrite(text: str, changes: dict) -> str:
    """Đổi các chuỗi đường dẫn theo `changes`, chỉ ở đúng chỗ chuỗi đứng trọn trong cặp nháy hoặc trong url(...)."""
    def quoted(m):
        new = changes.get(m.group("p"))
        if new is None:
            return m.group(0)
        tail = "" if "#" in new else (m.group("f") or "")
        return f"{m.group('q')}{new}{tail}{m.group('q')}"
    text = _REF.sub(quoted, text)
    return _URL.sub(lambda m: f"url({changes[m.group('p')]})" if m.group("p") in changes else m.group(0), text)


def missing_page(job: str, omit: dict, root: Path) -> str:
    rows = "".join(
        f'<tr id="{html.escape(quote(Path(rel).name), quote=True)}"><td>{html.escape(rel)}</td><td class="num">{_mb((root / rel).stat().st_size):.1f} MB</td><td>{html.escape(why)}</td></tr>'
        for rel, why in sorted(omit.items()))
    return f"""<!doctype html>
<html lang="vi"><head><meta charset="utf-8"><title>Tệp không kèm trong gói xem · {html.escape(job)}</title>
<style>
:root{{--paper:#F7FAFD;--bg:#FFFFFF;--ink:#0A2540;--mute:#5C6795;--accent:#0B4FD9;--line:#D9E2F0}}
body{{margin:0;background:#FFFFFF;color:var(--ink);font:15px/1.5 "Segoe UI",Arial,sans-serif}}
main{{max-width:980px;margin:0 auto;padding:28px 20px}}
h1{{font-size:20px;margin:0 0 6px}} p{{color:var(--mute);margin:0 0 18px}}
table{{border-collapse:collapse;width:100%}} th,td{{border-bottom:1px solid var(--line);padding:7px 10px;text-align:left;vertical-align:top}}
th{{background:var(--paper);font-weight:600}} .num{{text-align:right;white-space:nowrap}}
tr:target td{{background:#EAF1FF;outline:2px solid var(--accent)}}
</style></head><body><main>
<h1>Tệp không kèm trong gói xem</h1>
<p>Gói này chỉ chứa phần cần để xem trên trang. {len(omit)} tệp dưới đây nằm ở hồ sơ đầy đủ <b>{html.escape(job)}</b>; cần thì mở ở hồ sơ đầy đủ hoặc dựng gói có kèm PDF.</p>
<table><thead><tr><th>Tệp</th><th class="num">Dung lượng</th><th>Lý do</th></tr></thead><tbody>{rows}</tbody></table>
</main></body></html>
"""


def tree_size(root: Path) -> tuple[int, int]:
    """(số tệp, tổng byte) của cả thư mục."""
    n = total = 0
    stack = [root]
    while stack:
        with os.scandir(stack.pop()) as it:
            for e in it:
                if e.is_dir(follow_symlinks=False):
                    stack.append(Path(e.path))
                elif e.is_file(follow_symlinks=False):
                    n += 1
                    total += e.stat().st_size
    return n, total


def summary(p: dict) -> dict:
    by_ext: dict = {}
    for rel, src in p["keep"].items():
        ext = LIGHT if rel.lower().endswith(LIGHT) else (Path(rel).suffix.lower() or "(không đuôi)")
        row = by_ext.setdefault(ext, {"n": 0, "mb": 0.0})
        row["n"] += 1
        row["mb"] += src.stat().st_size / 1048576
    for row in by_ext.values():
        row["mb"] = round(row["mb"], 1)
    omitted = sorted(({"file": rel, "mb": _mb((p["root"] / rel).stat().st_size), "reason": why} for rel, why in p["omit"].items()), key=lambda r: -r["mb"])
    return {"pages": p["pages"], "files": len(p["keep"]), "mb": round(sum(s.stat().st_size for s in p["keep"].values()) / 1048576, 1),
            "by_ext": dict(sorted(by_ext.items(), key=lambda kv: -kv[1]["mb"])), "swapped": len(p["swap"]),
            "omitted": len(omitted), "omitted_mb": round(sum(r["mb"] for r in omitted), 1), "omitted_top": omitted[:20]}


def build(job_dir, out=None, pages=None, pdf: str = "nhe", cad: bool = False, max_mb: float = 25.0, make_zip: bool = True, planned: dict | None = None) -> dict:
    """Dựng gói xem nhẹ. Trả bảng tóm tắt: thư mục gói, tệp zip, số tệp, dung lượng, dung lượng hồ sơ gốc, tệp không kèm.

    out: thư mục gói; mặc định `<thư mục chứa hồ sơ>/_goi-xem/<tên hồ sơ>`. Thư mục gói đã có thì chỉ dựng đè khi nó là gói do hàm này tạo.
    """
    t0 = time.perf_counter()
    p = planned or plan(job_dir, pages, pdf, cad, max_mb)
    root = p["root"]
    out = Path(out).resolve() if out else root.parent / "_goi-xem" / root.name
    if out == root or root in out.parents or out in root.parents:
        raise ValueError(f"thư mục gói {out} không được trùng, nằm trong hoặc chứa hồ sơ gốc {root}")
    if out.exists():
        if not (out / MANIFEST).is_file():
            raise FileExistsError(f"{out} đã có và không phải gói xem do bước này tạo: chọn thư mục khác")
        shutil.rmtree(out)
    zip_path = out.with_name(out.name + "-xem.zip")
    zip_path.unlink(missing_ok=True)                 # gói cũ không được nằm lại như thể vừa dựng, nếu lượt này hỏng giữa chừng
    out.mkdir(parents=True)
    (out / MANIFEST).write_text(json.dumps({"job": root.name, "state": "đang dựng"}, ensure_ascii=False), encoding="utf-8")      # đánh dấu trước: hỏng giữa chừng thì lượt sau vẫn dựng đè được
    for rel, src in sorted(p["keep"].items()):
        dst = out / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        if rel in p["edits"]:
            dst.write_text(rewrite(src.read_text(encoding="utf-8-sig"), p["edits"][rel]), encoding="utf-8")
        else:
            shutil.copy2(src, dst)
    if p["omit"]:
        (out / MISSING_PAGE).write_text(missing_page(root.name, p["omit"], root), encoding="utf-8")
    src_n, src_bytes = tree_size(root)
    info = {"job": root.name, "built": time.strftime("%Y-%m-%d %H:%M"), "pdf": pdf, "cad": cad, "max_mb": max_mb, **summary(p),
            "source_files": src_n, "source_mb": round(src_bytes / 1048576, 1), "out": str(out), "zip": "", "zip_mb": 0.0}
    (out / MANIFEST).write_text(json.dumps({k: v for k, v in info.items() if k not in ("out", "zip", "zip_mb")}, ensure_ascii=False, indent=1), encoding="utf-8")
    if make_zip:
        dst, tmp = zip_path, out.with_name(f"{out.name}-xem.zip.{os.getpid()}.tmp")
        top = f"{root.name}-xem"
        try:
            with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
                for f in sorted(x for x in out.rglob("*") if x.is_file()):
                    kind = zipfile.ZIP_STORED if f.suffix.lower() in STORED_EXT else zipfile.ZIP_DEFLATED
                    z.write(f, f"{top}/{f.relative_to(out).as_posix()}", compress_type=kind)
            tmp.replace(dst)
        finally:
            tmp.unlink(missing_ok=True)
        info["zip"], info["zip_mb"] = str(dst), _mb(dst.stat().st_size)
    info["seconds"] = round(time.perf_counter() - t0, 1)
    return info
