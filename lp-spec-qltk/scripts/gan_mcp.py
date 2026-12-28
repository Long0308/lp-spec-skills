# -*- coding: utf-8 -*-
"""Đăng ký máy chủ MCP `lp-spec-qltk` vào các chương trình AI có trên máy này, để chúng gọi thẳng các công cụ qltk_* (không cần gõ lệnh).

    python scripts/gan_mcp.py            đăng ký vào mọi chương trình tìm thấy
    python scripts/gan_mcp.py --go       gỡ đúng mục do script này thêm
    python scripts/gan_mcp.py --thu      chỉ báo sẽ làm gì, không ghi
    python scripts/gan_mcp.py --in       in đoạn cấu hình để tự dán tay
    python scripts/gan_mcp.py --chi claude-desktop,codex      chỉ các chương trình này

Chỉ ghi vào chương trình đã có trên máy. Mỗi tệp cấu hình được sao lưu một lần cạnh nó (đuôi .lp-spec-qltk.bak) trước khi ghi.
Mục tên lp-spec-qltk đã có mà không trỏ về máy chủ này thì để nguyên. Tệp cấu hình không đọc được (có chú thích, sai cú pháp) thì không đụng, in đoạn để dán tay.
Đăng ký là việc người dùng tự bấm; bộ cài không tự chạy script này. Khi gỡ chương trình, bộ cài gọi --go.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import tomllib
from pathlib import Path

NAME = "lp-spec-qltk"
MODULE = "lpspec.mcp_server"
BAK = ".lp-spec-qltk.bak"
TOML_OPEN = f"# >>> {NAME}: máy chủ MCP do bộ cài thêm, gỡ bằng GAN-MCP.cmd -Go"
TOML_CLOSE = f"# <<< {NAME}"
SKILL = Path(__file__).resolve().parents[1]


def server() -> dict:
    """Lệnh khởi động máy chủ MCP trên máy này: Python đi kèm bộ cài nếu có, không thì Python đang chạy script."""
    bundled = SKILL.parent / "python" / "python.exe"
    env = {"PYTHONPATH": str(SKILL / "core"), "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"}
    if bundled.is_file():
        local = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
        env.update({"PYTHONNOUSERSITE": "1", "PYTHONPYCACHEPREFIX": str(local / NAME / "pycache"),
                    "LPSPEC_OUT": os.environ.get("LPSPEC_OUT") or str(Path.home() / "So-sanh-ban-ve")})
    elif os.environ.get("LPSPEC_OUT"):
        env["LPSPEC_OUT"] = os.environ["LPSPEC_OUT"]
    return {"command": str(bundled if bundled.is_file() else Path(sys.executable)), "args": ["-P", "-X", "utf8", "-m", MODULE], "env": env}      # -P: không nạp mô-đun từ thư mục chương trình AI đang đứng


def clients(home: Path, appdata: Path) -> list[dict]:
    """Các chương trình biết cách đăng ký. `there`: thư mục phải có thì mới coi là chương trình đã cài."""
    std = lambda s: dict(s)                                                                      # {"command", "args", "env"}: dạng chung
    return [
        {"id": "claude-desktop", "name": "Claude Desktop", "there": appdata / "Claude", "file": appdata / "Claude" / "claude_desktop_config.json", "key": "mcpServers", "make": std},
        {"id": "claude-code", "name": "Claude Code", "there": home / ".claude", "file": home / ".claude.json", "key": "mcpServers", "make": lambda s: {"type": "stdio", **s}},
        {"id": "codex", "name": "Codex", "there": home / ".codex", "file": home / ".codex" / "config.toml", "key": "mcp_servers", "toml": True},
        {"id": "cursor", "name": "Cursor", "there": home / ".cursor", "file": home / ".cursor" / "mcp.json", "key": "mcpServers", "make": std},
        {"id": "vscode", "name": "VS Code (Copilot)", "there": appdata / "Code" / "User", "file": appdata / "Code" / "User" / "mcp.json", "key": "servers", "make": lambda s: {"type": "stdio", **s}},
        {"id": "gemini", "name": "Gemini CLI", "there": home / ".gemini", "file": home / ".gemini" / "settings.json", "key": "mcpServers", "make": std},
        {"id": "antigravity", "name": "Antigravity", "there": home / ".gemini" / "antigravity", "file": home / ".gemini" / "antigravity" / "mcp_config.json", "key": "mcpServers", "make": std},
        {"id": "windsurf", "name": "Windsurf", "there": home / ".codeium" / "windsurf", "file": home / ".codeium" / "windsurf" / "mcp_config.json", "key": "mcpServers", "make": std},
        {"id": "kiro", "name": "Kiro", "there": home / ".kiro", "file": home / ".kiro" / "settings" / "mcp.json", "key": "mcpServers", "make": std},
        {"id": "opencode", "name": "OpenCode", "there": home / ".config" / "opencode", "file": home / ".config" / "opencode" / "opencode.json", "key": "mcp",
         "make": lambda s: {"type": "local", "command": [s["command"], *s["args"]], "environment": s["env"], "enabled": True}},
    ]


def ours(entry) -> bool:
    """Mục này có trỏ về máy chủ lp-spec-qltk không (kể cả bản cài ở chỗ khác)."""
    return isinstance(entry, (dict, list, str)) and MODULE in json.dumps(entry)


class Changed(Exception):
    """Tệp cấu hình bị chương trình khác ghi trong lúc script đang sửa."""


def stamp(path: Path):
    """Dấu của tệp lúc đọc (thời điểm sửa, cỡ), để trước khi ghi biết tệp có bị chương trình khác đổi không."""
    try:
        st = path.stat()
        return st.st_mtime_ns, st.st_size
    except OSError:
        return None


def write(path: Path, text: str, seen=None) -> None:
    """Ghi qua tệp tạm rồi đổi tên. Tệp là liên kết thì ghi vào đích thật, giữ nguyên liên kết. `seen` là dấu lúc đọc: tệp đã đổi thì không ghi."""
    path.parent.mkdir(parents=True, exist_ok=True)
    real = path.resolve() if path.is_symlink() else path
    bak = path.with_name(path.name + BAK)
    if real.is_file() and not bak.exists():
        shutil.copy2(real, bak)
    tmp = real.with_name(f"{real.name}.{os.getpid()}.lp-tmp")
    try:
        tmp.write_text(text, encoding="utf-8", newline="\n")
        if seen is not None and stamp(real) != seen:
            raise Changed(f"{path.name} vừa bị chương trình khác ghi: đóng chương trình đó rồi chạy lại")
        tmp.replace(real)
    finally:
        tmp.unlink(missing_ok=True)


def drop_backup(path: Path) -> None:
    path.with_name(path.name + BAK).unlink(missing_ok=True)


def toml_block(s: dict) -> str:
    v = lambda x: json.dumps(x, ensure_ascii=False)                                             # chuỗi JSON cũng là chuỗi TOML hợp lệ
    env = "\n".join(f"{k} = {v(val)}" for k, val in s["env"].items())
    return (f"{TOML_OPEN}\n[mcp_servers.{NAME}]\ncommand = {v(s['command'])}\nargs = [{', '.join(v(a) for a in s['args'])}]\n\n"
            f"[mcp_servers.{NAME}.env]\n{env}\n{TOML_CLOSE}\n")


TOML_OURS = (f"[mcp_servers.{NAME}]", f"[mcp_servers.{NAME}.env]")


def toml_cut(text: str) -> str:
    """Bỏ hai dòng đánh dấu và đúng hai bảng của script này. Bảng khác mà chương trình chủ ghi lọt vào giữa hai dòng đánh dấu thì giữ nguyên."""
    if TOML_OPEN not in text:
        return text
    out, ours = [], False
    for line in text.split("\n"):
        s = line.strip()
        if s == TOML_OPEN:
            if out and not out[-1].strip():                           # dòng trống script đã chèn trước khối
                out.pop()
            ours = False
            continue
        if s == TOML_CLOSE:
            ours = False
            continue
        if s.startswith("["):
            ours = s in TOML_OURS
        if not ours:
            out.append(line)
    cut = "\n".join(out)
    return cut if cut.strip() else ""


def same_but_ours(before: dict, after: dict, key: str) -> bool:
    """Sau khi sửa, dữ liệu chỉ được khác đúng ở mục của script này."""
    strip = lambda d: {k: ({n: v for n, v in val.items() if n != NAME} if k == key and isinstance(val, dict) else val) for k, val in d.items()}
    a, b = strip(before), strip(after)
    for d in (a, b):
        if d.get(key) == {}:
            del d[key]
    return a == b


def do_toml(c: dict, s: dict, remove: bool, dry: bool) -> tuple[str, str]:
    path = c["file"]
    seen = stamp(path)
    text = path.read_text(encoding="utf-8-sig") if path.is_file() else ""
    try:
        before = tomllib.loads(text)
    except tomllib.TOMLDecodeError as exc:
        return "BỎ QUA", f"không đọc được {path.name}: {exc}"
    group = before.get(c["key"], {})
    if not isinstance(group, dict):
        return "BỎ QUA", f"mục {c['key']} trong {path.name} không phải bảng"
    have, marked = group.get(NAME), TOML_OPEN in text
    if remove:
        if not marked:
            return ("ĐỂ NGUYÊN", "có mục cùng tên không do script này thêm") if have else ("", "")
        new = toml_cut(text)
        if new == text:                                               # có dòng đánh dấu mà không cắt được gì: không báo đã gỡ, giữ bản sao lưu
            return "BỎ QUA", f"không tìm thấy khối của script trong {path.name}: xem và gỡ tay"
    else:
        if have and not marked:
            return "ĐỂ NGUYÊN", f"đã có mục {NAME} khác trong {path.name}"
        base = toml_cut(text) if marked else text
        new = base + ("" if not base or base.endswith("\n\n") else "\n" if base.endswith("\n") else "\n\n") + toml_block(s)
        if new == text:
            return "ĐÃ CÓ", str(path)
    after = tomllib.loads(new)                                         # ghi ra phải đọc lại được; hỏng thì ném lỗi, không ghi
    if not same_but_ours(before, after, c["key"]):
        return "BỎ QUA", f"sửa {path.name} sẽ làm đổi mục khác: không ghi, dán tay đoạn in bằng --in"
    if remove:
        if not dry:
            if new.strip() or path.with_name(path.name + BAK).exists():
                write(path, new, seen)
            else:
                path.unlink()                                          # tệp do script này tạo, giờ rỗng: xoá
            drop_backup(path)
        return "ĐÃ GỠ", str(path)
    if not dry:
        write(path, new, seen)
    return ("CẬP NHẬT" if marked else "ĐÃ ĐĂNG KÝ"), str(path)


def do_json(c: dict, s: dict, remove: bool, dry: bool) -> tuple[str, str]:
    path = c["file"]
    seen = stamp(path)
    data = {}
    if path.is_file():
        try:
            data = json.loads(path.read_text(encoding="utf-8-sig") or "{}")
        except json.JSONDecodeError as exc:
            return "BỎ QUA", f"không đọc được {path.name} (có chú thích hoặc sai cú pháp: {exc.msg}, dòng {exc.lineno}); dán tay đoạn in bằng --in"
        if not isinstance(data, dict):
            return "BỎ QUA", f"{path.name} không phải một đối tượng JSON"
    group = data.get(c["key"])
    if group is not None and not isinstance(group, dict):
        return "BỎ QUA", f"mục {c['key']} trong {path.name} không phải đối tượng"
    have = (group or {}).get(NAME)
    if remove:
        if have is None:
            return "", ""
        if not ours(have):
            return "ĐỂ NGUYÊN", "có mục cùng tên không trỏ về máy chủ này"
        del group[NAME]
        if not group:
            del data[c["key"]]
        if not dry:
            if data or path.with_name(path.name + BAK).exists():
                write(path, json.dumps(data, ensure_ascii=False, indent=2) + "\n", seen)
            else:
                path.unlink()                                                                   # tệp do script này tạo, giờ rỗng: xoá
            drop_backup(path)
        return "ĐÃ GỠ", str(path)
    want = c["make"](s)
    if isinstance(have, dict) and ours(have):
        want = {**have, **want}
    if have == want:
        return "ĐÃ CÓ", str(path)
    if have is not None and not ours(have):
        return "ĐỂ NGUYÊN", f"đã có mục {NAME} khác trong {path.name}"
    data.setdefault(c["key"], {})[NAME] = want
    if not dry:
        write(path, json.dumps(data, ensure_ascii=False, indent=2) + "\n", seen)
    return ("CẬP NHẬT" if have is not None else "ĐÃ ĐĂNG KÝ"), str(path)


def snippet(s: dict) -> str:
    return (f"JSON (Claude Desktop, Cursor, Gemini, Windsurf, Kiro: trong \"mcpServers\"; VS Code: trong \"servers\"):\n"
            f"{json.dumps({NAME: s}, ensure_ascii=False, indent=2)}\n\nTOML (Codex, tệp ~/.codex/config.toml):\n{toml_block(s)}")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--go", action="store_true", help="gỡ mục đã đăng ký")
    ap.add_argument("--thu", action="store_true", help="chỉ báo, không ghi")
    ap.add_argument("--in", dest="show", action="store_true", help="in đoạn cấu hình để dán tay")
    ap.add_argument("--chi", default="", help="chỉ các chương trình này, cách nhau bằng dấu phẩy")
    ap.add_argument("--nha", default=str(Path.home()), help="thư mục người dùng (để thử)")
    ap.add_argument("--appdata", default=os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming"), help="thư mục AppData\\Roaming (để thử)")
    a = ap.parse_args(argv)
    s = server()
    if a.show:
        print(snippet(s))
        return 0
    only = {x.strip() for x in a.chi.split(",") if x.strip()}
    table = clients(Path(a.nha), Path(a.appdata))
    unknown = only - {c["id"] for c in table}
    if unknown:
        print(f"DỪNG: không biết chương trình {', '.join(sorted(unknown))}. Biết: {', '.join(c['id'] for c in table)}")
        return 1
    done = bad = 0
    for c in table:
        if (only and c["id"] not in only) or not c["there"].is_dir():
            continue
        try:
            state, note = (do_toml if c.get("toml") else do_json)(c, s, a.go, a.thu)
        except Changed as exc:
            state, note = "BỎ QUA", str(exc)
        except (OSError, ValueError, AttributeError, TypeError) as exc:
            state, note = "LỖI", str(exc)
        if not state:
            continue
        done += state in ("ĐÃ ĐĂNG KÝ", "CẬP NHẬT", "ĐÃ CÓ", "ĐÃ GỠ")
        bad += state in ("LỖI", "BỎ QUA")
        print(f"  [{'THỬ, chưa ghi: ' if a.thu else ''}{state}] {c['name']}: {note}")
    if a.go:
        print(f"Đã gỡ khỏi {done} chương trình." if not a.thu else f"Sẽ gỡ khỏi {done} chương trình.")
        return int(bad > 0)
    if not done and not bad:
        print("Máy này chưa có chương trình AI nào script biết cách đăng ký (Claude Desktop, Claude Code, Codex, Cursor, VS Code, Gemini, Windsurf, Kiro, OpenCode).")
        return 0
    print(f"{'Sẽ đăng ký' if a.thu else 'Đã đăng ký'} máy chủ MCP {NAME} cho {done} chương trình{f', {bad} chỗ phải dán tay' if bad else ''}.")
    if not a.thu and done:
        print("Đóng rồi mở lại chương trình AI để nó nạp máy chủ mới. Công cụ có tên bắt đầu bằng qltk_.")
    return int(bad > 0)


if __name__ == "__main__":
    raise SystemExit(main())
