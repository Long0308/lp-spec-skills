# -*- coding: utf-8 -*-
"""Chép bộ đã dựng và đã kiểm vào hồ sơ dự án. Mặc định KHÔNG ghi đè, không bao giờ xoá.

Trước khi chép: thư mục người dùng dặn không đụng, tệp đã có, tệp đang mở trong AutoCAD, đường dẫn quá dài. Một mục vướng thì không chép
mục nào (tránh giao nửa bộ). Thay bản cũ (`replace`) thì cất bản cũ vào kho sao lưu trước. Chép xong so mã băm và mở lại tại chỗ.
"""
from __future__ import annotations

import hashlib
import json
import shutil
from datetime import datetime
from pathlib import Path

from . import build, cad, catalog, host

OPEN_S = 60                                      # một lần mở lại tệp đã giao để soát
MAXPATH = 250                                    # Revit và AutoCAD hay lỗi khi đường dẫn vượt 255 ký tự


def _open(J, rel: Path, frames: int) -> str:
    """Mở tại chỗ ở chế độ chỉ đọc: xref có nạp được và đủ số khung không. Trả "" nếu đạt."""
    import re
    import subprocess
    p = J.root / rel
    w = J.work / "tam"
    n = "mo_" + hashlib.md5(str(p).encode()).hexdigest()[:10]
    scr, log = w / f"{n}.scr", w / f"{n}.log"
    scr.write_text("\n".join(['(setvar "FILEDIA" 0)', '(setq b (tblnext "BLOCK" T)) (while b (if (= 4 (logand 4 (cdr (assoc 70 b)))) (progn (princ (strcat "\\nXR " (itoa (cdr (assoc 70 b))))) (setq s (ssget "_X" (list (cons 0 "INSERT") (cons 2 (cdr (assoc 2 b)))))) (princ (strcat "\\nINS " (itoa (if s (sslength s) 0)))))) (setq b (tblnext "BLOCK")))', '(princ "\\nLPX-DONE")', "_.QUIT", "_Y", ""]), encoding="ascii")
    for _ in (0, 1):                             # chỉ đọc nên mở lại được: phiên AutoCAD ngầm đôi khi đứng hình khi máy bận
        try:
            with open(log, "wb") as f:
                subprocess.run([str(host.accoreconsole()), "/i", str(p), "/s", str(scr), "/l", "en-US", "/readonly"], stdout=f, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, timeout=OPEN_S, creationflags=0x08000000)
        except subprocess.TimeoutExpired:        # soát xong rồi mới đứng lúc thoát thì nhật ký vẫn đủ; tệp đã chép nên không được văng lỗi giữa chừng
            pass
        t = log.read_bytes().decode("utf-16-le", "ignore").replace("\b", "")
        if "\nLPX-DONE" in t:
            break
    else:
        return f"không mở được sau hai lần, mỗi lần tối đa {OPEN_S} giây"
    x, i = re.findall(r"^XR (\d+)", t, re.M), re.findall(r"^INS (\d+)", t, re.M)
    if len(x) != 1 or not int(x[0]) & 32:
        return f"xref không nạp được ({len(x)} xref)"
    return "" if i == [str(frames)] else f"xref chèn {i} lần, cần {frames}"


def deliver(J, set_name: str, only=None, replace: bool = False, dry: bool = False) -> dict:
    from concurrent.futures import ThreadPoolExecutor
    I, todo, stop = J.items(set_name, only), [], []
    for i in I:
        m = build.ledger(J, set_name, i)
        if m.get("checked") != catalog.sha(J.out() / m["names"]["dwg"]):
            stop.append(f"{i}: chưa kiểm đạt bản đang có trong thư mục dựng (chạy lệnh kiem)")
        for rel in (m["names"]["dwg"], m["names"]["ref"]):
            a, b = J.out() / rel, J.root / rel
            if J.protected(rel):
                stop.append(f"{i}: {rel} nằm trong thư mục không được đụng vào")
            if len(str(b)) > MAXPATH:
                stop.append(f"{i}: đường dẫn dài {len(str(b))} ký tự: {b}")
            if any((b.parent / (b.stem + x)).is_file() for x in (".dwl", ".dwl2")):
                stop.append(f"{i}: {rel} đang mở trong AutoCAD")
            same = b.is_file() and catalog.sha(a) == catalog.sha(b)
            if b.is_file() and not same and not replace:
                stop.append(f"{i}: đã có {rel}, khác bản mới. Muốn thay thì thêm --thay (bản cũ được cất lại)")
            todo.append((i, rel, a, b, same))
    if stop or dry:
        return dict(ok=not stop, copied=0, stopped=stop, plan=[r for _, r, *_, s in todo if not s])
    keep = J.work / "sao-luu" / datetime.now().strftime("%Y%m%d-%H%M%S")
    n = back = 0
    for i, rel, a, b, same in todo:
        if same:
            continue
        if b.is_file():
            q = keep / rel
            q.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(b, q)
            if catalog.sha(b) != catalog.sha(q):
                raise cad.CadError(f"Không sao lưu được {b}, đã dừng trước khi thay")
            back += 1
        b.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(a, b)
        n += 1
    bad = [f"{rel}: chép xong nhưng nội dung không khớp" for _, rel, a, b, _ in todo if catalog.sha(a) != catalog.sha(b)]
    k = len(J.set(set_name)["systems"])
    main = [Path(rel) for _, rel, *_ in todo if Path(rel).parent.name != "Xref"]
    with ThreadPoolExecutor(host.safe_workers(min(6, len(main)), each_gb=1.5)) as ex:
        bad += [f"{r}: {x}" for r, x in zip(main, ex.map(lambda r: _open(J, r, k), main)) if x]
    log = dict(at=datetime.now().isoformat(timespec="seconds"), set=set_name, items=list(I), copied=n, backup=str(keep) if back else None, bad=bad)
    with open(J.work / "nhat-ky-giao.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps(log, ensure_ascii=False) + "\n")
    return dict(ok=not bad, copied=n, same=len(todo) - n, backup=log["backup"], opened=len(main), stopped=bad)
