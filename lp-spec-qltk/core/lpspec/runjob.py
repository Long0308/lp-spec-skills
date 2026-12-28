# -*- coding: utf-8 -*-
"""Chạy một lệnh dài ở tiến trình riêng và TỰ ghi trạng thái ra đĩa, để tiến trình khởi chạy (trang web, máy chủ MCP) tắt giữa chừng thì
kết quả vẫn được ghi.   python -P -m lpspec.runjob <tệp trạng thái .json> <tệp nhật ký> -- <lệnh và tham số…>

Mô-đun nhẹ, chỉ dùng thư viện chuẩn: service nạp lại `alive`, `proc_start`, `write_state` từ đây.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path


def alive(pid: int) -> bool:
    """Tiến trình còn chạy không."""
    if pid <= 0:
        return False
    if os.name == "nt":
        import ctypes
        k = ctypes.windll.kernel32
        k.OpenProcess.restype = ctypes.c_void_p
        h = k.OpenProcess(0x1000, False, pid)                         # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            return False
        code = ctypes.c_ulong()
        ok = k.GetExitCodeProcess(ctypes.c_void_p(h), ctypes.byref(code))
        k.CloseHandle(ctypes.c_void_p(h))
        return bool(ok) and code.value == 259                         # STILL_ACTIVE
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


def proc_start(pid: int) -> float | None:
    """Thời điểm tiến trình được tạo (giây từ 1970), hoặc None khi không hỏi được. Dùng để nhận ra số tiến trình bị hệ điều hành cấp lại cho chương trình khác."""
    if pid <= 0 or os.name != "nt":
        return None
    import ctypes
    from ctypes import wintypes
    k = ctypes.windll.kernel32
    k.OpenProcess.restype = ctypes.c_void_p
    h = k.OpenProcess(0x1000, False, pid)
    if not h:
        return None
    made, a, b, c = wintypes.FILETIME(), wintypes.FILETIME(), wintypes.FILETIME(), wintypes.FILETIME()
    ok = k.GetProcessTimes(ctypes.c_void_p(h), ctypes.byref(made), ctypes.byref(a), ctypes.byref(b), ctypes.byref(c))
    k.CloseHandle(ctypes.c_void_p(h))
    if not ok:
        return None
    return ((made.dwHighDateTime << 32) | made.dwLowDateTime) / 1e7 - 11644473600.0


def read_state(path: Path) -> dict:
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def write_state(path: Path, state: dict) -> None:
    """Ghi qua tệp tạm rồi đổi tên: người đọc không bao giờ gặp tệp ghi dở."""
    path = Path(path)
    tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    try:
        tmp.write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")
        for _ in range(20):                                           # Windows: người đọc đang mở tệp thì đổi tên bị từ chối trong tích tắc
            try:
                os.replace(tmp, path)
                return
            except PermissionError:
                time.sleep(0.05)
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def main(argv=None) -> int:
    a = list(sys.argv[1:] if argv is None else argv)
    if len(a) < 4 or "--" not in a:
        print("dùng: python -m lpspec.runjob <tệp trạng thái> <tệp nhật ký> -- <lệnh…>", file=sys.stderr)
        return 2
    state_file, log_file, cmd = Path(a[0]), Path(a[1]), a[a.index("--") + 1:]
    st = read_state(state_file)
    st.update(state="running", pid=os.getpid(), proc_started=proc_start(os.getpid()), started=st.get("started") or time.time())
    write_state(state_file, st)
    code = -1
    try:
        with log_file.open("w", encoding="utf-8") as fh:
            code = subprocess.run(cmd, stdout=fh, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL).returncode
    except OSError as exc:
        with log_file.open("a", encoding="utf-8") as fh:
            fh.write(f"\nLỖI không khởi chạy được: {exc}\n")
    finally:
        st.update(state="done" if code == 0 else "failed", exit=code, finished=time.time())
        write_state(state_file, st)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
