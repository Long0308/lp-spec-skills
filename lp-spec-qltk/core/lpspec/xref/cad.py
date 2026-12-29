# -*- coding: utf-8 -*-
"""AutoCAD không cửa sổ (accoreconsole): chạy một chuỗi lệnh trên BẢN SAO trong thư mục làm việc.

Không dùng COM, không chạm phiên AutoCAD người dùng đang mở, không bao giờ mở tệp gốc để ghi.
"""
from __future__ import annotations

import re
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

from . import host

WORKERS = 7                                      # hơn 7 phiên cùng lúc từng có phiên tự thoát giữa chừng
_NOISE = re.compile(r"Regenerating|^Command:\s*$|CoreHeartBeat")
_BAD = re.compile(r"^; error|bad argument|cannot be found|Unknown command|^Invalid|not found\b|Can't find|^HATCHFAIL")


class CadError(RuntimeError):
    """AutoCAD không chạy xong hoặc báo lỗi; thông báo kèm đoạn cuối nhật ký."""


@dataclass
class Run:
    tag: str
    ok: bool
    status: str
    seconds: float
    text: str
    bad: list = field(default_factory=list)

    def tail(self, n: int = 14) -> str:
        return "\n".join([x for x in self.text.splitlines() if x.strip() and not _NOISE.search(x)][-n:])

    def find(self, pattern: str) -> list:
        return re.findall(pattern, self.text, re.M)

    def need(self) -> "Run":
        if not self.ok:
            raise CadError(f"{self.tag}: {self.status} sau {self.seconds:.0f} s\n{self.tail()}")
        return self


def lit(s) -> str:
    """Hằng chuỗi AutoLISP. Chữ có dấu đi qua (chr n) vì tệp .scr chỉ nhận ASCII."""
    parts, buf = [], ""
    q = lambda t: '"' + t.replace("\\", "\\\\").replace('"', '\\"') + '"'
    for c in str(s):
        if ord(c) < 128:
            buf += c
            continue
        if buf:
            parts.append(q(buf))
            buf = ""
        parts.append(f"(chr {ord(c)})")
    if buf or not parts:
        parts.append(q(buf))
    return parts[0] if len(parts) == 1 and parts[0][0] == '"' else "(strcat " + " ".join(parts) + ")"


def cmd(*a) -> str:
    return "(command " + " ".join(lit(x) for x in a) + ")"


def pt(x: float, y: float) -> str:
    return f"{x:.4f},{y:.4f}"


def chunks(seq, n: int = 40):
    for i in range(0, len(seq), n):
        yield seq[i:i + n]


def points(var: str, co) -> list:
    """Nạp dãy điểm dài vào biến LISP theo từng đoạn ngắn (dòng .scr quá dài sẽ bị cắt)."""
    return [f"(setq {var} nil)"] + [f"(setq {var} (append {var} '(" + " ".join(f"({x:.5f} {y:.5f})" for x, y in c) + ")))" for c in chunks(list(co), 10)]


def _once(exe: Path, dwg: Path, scr: Path, log: Path, timeout: int) -> tuple:
    t = time.time()
    with open(log, "wb") as f:
        p = subprocess.Popen([str(exe), "/i", str(dwg), "/s", str(scr), "/l", "en-US"], stdout=f, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        try:
            p.wait(timeout)
            st = "xong"
        except subprocess.TimeoutExpired:
            p.kill()                             # chỉ dừng đúng phiên do lõi này mở
            p.wait(20)
            st = "QUÁ GIỜ"
    return st, time.time() - t, log.read_bytes().decode("utf-16-le", "ignore").replace("\b", "")


def run(dwg, lines: list, tag: str, timeout: int = 170) -> Run:
    """Mở `dwg` (bản sao), chạy các dòng lệnh, thoát không lưu. ok = chạy tới dòng cuối cùng và không có dòng lỗi."""
    exe, dwg = host.accoreconsole(), Path(dwg)
    if exe is None:
        raise CadError("Máy này chưa có AutoCAD (accoreconsole.exe). Đặt biến LPSPEC_ACCORECONSOLE nếu cài ở chỗ khác.")
    scr, log = dwg.parent / f"{tag}.scr", dwg.parent / f"{tag}.log"
    scr.write_text("\n".join(['(setvar "FILEDIA" 0)', *lines, '(princ "\\nLPX-DONE")', "_.QUIT", "_Y", ""]), encoding="ascii")
    for turn in (0, 1):
        st, sec, text = _once(exe, dwg, scr, log, timeout)
        done = "\nLPX-DONE" in text
        if done or st != "xong" or turn:         # phiên tự thoát giữa chừng thì chạy lại đúng một lần
            break
    bad = [x.strip()[:160] for x in text.splitlines() if _BAD.search(x)]
    return Run(tag, done and not any(b.startswith("; error") for b in bad), st if done else st if st != "xong" else "DỪNG GIỮA CHỪNG", sec, text, bad)


def many(jobs: list, workers: int = WORKERS) -> list:
    """jobs = [(dwg, lines, tag, timeout)], giữ thứ tự."""
    n = host.safe_workers(min(workers, max(1, len(jobs))), each_gb=1.5)
    with ThreadPoolExecutor(n) as ex:
        return list(ex.map(lambda j: run(*j), jobs))


# ---------------------------------------------------------------- đoạn LISP dùng chung
PROPS = "(defun pr (e / r) (setq r nil) (foreach g (entget e) (if (member (car g) '(8 62 6 48 370 420 440)) (setq r (cons g r)))) (reverse r))"
VIEWPORT = ("(defun vp (x0 y0 x1 y1 mx my h) (command \"_.PSPACE\") (command \"_.ZOOM\" \"_W\" \"_non\" \"0,0\" \"_non\" \"841,594\") (command \"_.MVIEW\" \"_non\" (list x0 y0) \"_non\" (list x1 y1))"
            " (command \"_.MSPACE\") (command \"_.ZOOM\" \"_C\" \"_non\" (list mx my) h) (command \"_.PSPACE\") (command \"_.MVIEW\" \"_L\" \"_ON\" (entlast) \"\"))")
DROP_LAYOUTS = '(foreach d (dictsearch (namedobjdict) "ACAD_LAYOUT") (if (and (= (car d) 3) (/= (cdr d) "Model")) (command "_.-LAYOUT" "_D" (cdr d))))'
OPEN_LAYERS = cmd("_.-LAYER", "_T", "*", "_ON", "*", "_U", "*", "_S", "0", "")


def pick_set(var: str, handles) -> list:
    return [f"(setq {var} (ssadd))"] + ["(foreach h '(" + " ".join(f'"{x}"' for x in c) + f") (if (setq e (handent h)) (ssadd e {var})))" for c in chunks(list(handles))]


def erase(handles) -> list:
    return ["(foreach h '(" + " ".join(f'"{x}"' for x in c) + ") (if (setq e (handent h)) (entdel e)))" for c in chunks(list(handles))]


def text(style: str, just: str, x: float, y: float, h: float, s: str) -> str:
    return f'(command "_.-TEXT" "_S" "{style}" "_J" "{just}" "_non" "{pt(x, y)}" "{h}" "0" {lit(s)})'
