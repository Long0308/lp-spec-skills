# -*- coding: utf-8 -*-
"""Đóng trang báo giá web thành MỘT tệp HTML: mọi CSS, JavaScript, dữ liệu dự án và logo nằm trong tệp,
mở bằng file:// trên máy khác không cần thư mục web/ và không tải gì từ mạng."""
from __future__ import annotations

import base64
import re
from dataclasses import dataclass
from pathlib import Path

from .client_edition import confidential_hits

INDEX_NAME = "index.html"
LOGO_RELATIVE = Path("app") / "logo-ngang.png"
LOGO_LITERAL = "'app/logo-ngang.png'"  # chuỗi dự phòng trong app.js khi trang không biết thư mục của script
DATA_SCRIPT = re.compile(r'<script src="data/([A-Za-z0-9_-]+)\.js"></script>')
SCRIPT_TAG = re.compile(r'<script src="([^"]+)"></script>')
STYLE_TAG = re.compile(r'<link rel="stylesheet" href="([^"]+)">')
HOST_TAG = re.compile(r'<lp-bao-gia du-an="[^"]*">')
EXTERNAL_REFERENCE = re.compile(r'<(?:script|link|img|iframe)\b[^>]*\b(?:src|href)="(?!data:)[^"]*"', re.IGNORECASE)
DATA_URI = re.compile(r"data:[\w/+.-]+;base64,[A-Za-z0-9+/=]+")
BUNDLE_MARK = "<!-- lp-spec-baogia: bản một tệp, sinh bằng scripts/dong_goi_web.py; sửa ở thư mục web/ rồi đóng lại, đừng sửa tệp này. -->"


class BundleError(ValueError):
    """Trang nguồn không đúng khuôn mà bộ đóng gói biết (thiếu tệp, còn tham chiếu ra ngoài)."""


@dataclass(frozen=True)
class Bundle:
    html: str
    code: str
    inlined: tuple[str, ...]  # đường dẫn tương đối của các tệp đã nhúng, theo thứ tự


def find_confidential(html: str, names: tuple[str, ...]) -> tuple[str, ...]:
    """Tên dự án, đối tác khác (Project.confidential_names) còn nằm trong trang, kèm số dòng; bỏ qua ảnh nhúng base64."""
    lines = DATA_URI.sub("", html).splitlines()
    return tuple(f"dòng {i}: {name}" for i, line in enumerate(lines, 1) for name in confidential_hits(line, names))


def _read(web_dir: Path, relative: str) -> str:
    path = web_dir / relative
    if not path.is_file():
        raise BundleError(f"Trang nguồn tham chiếu {relative!r} nhưng không có tệp {path}.")
    return path.read_text(encoding="utf-8")


def _script_block(source: str) -> str:
    # Chuỗi "</script" nằm trong mã sẽ đóng thẻ sớm; chèn dấu gạch chéo ngược là an toàn trong JavaScript.
    return "<script>\n" + source.replace("</script", "<\\/script") + "\n</script>"


def _logo_data_uri(web_dir: Path) -> str:
    path = web_dir / LOGO_RELATIVE
    if not path.is_file():
        raise BundleError(f"Không có logo {path}.")
    return "data:image/png;base64," + base64.b64encode(path.read_bytes()).decode("ascii")


def _inline_app(source: str, web_dir: Path) -> str:
    if source.count(LOGO_LITERAL) != 1:
        raise BundleError(f"app.js phải có đúng một chuỗi {LOGO_LITERAL} để thay bằng logo nhúng (đang {source.count(LOGO_LITERAL)}).")
    return source.replace(LOGO_LITERAL, "'" + _logo_data_uri(web_dir) + "'")


def bundle_html(web_dir: Path, code: str, data_js: str | None = None) -> Bundle:
    """Trả HTML một tệp cho dự án `code`. `data_js` là nội dung tệp dữ liệu (mặc định đọc web/data/<code>.js)."""
    html = _read(web_dir, INDEX_NAME)
    inlined: list[str] = []
    if len(DATA_SCRIPT.findall(html)) != 1 or len(HOST_TAG.findall(html)) != 1:
        raise BundleError("index.html phải có đúng một thẻ <script src=\"data/<mã>.js\"> và một thẻ <lp-bao-gia du-an=...>.")
    data_relative = f"data/{code}.js"
    data_source = data_js if data_js is not None else _read(web_dir, data_relative)
    if f'"{code}"' not in data_source and f"'{code}'" not in data_source and f"[{code!r}]" not in data_source:
        raise BundleError(f"Dữ liệu đưa vào không nhắc mã dự án {code!r}.")

    def style(match: re.Match[str]) -> str:
        inlined.append(match.group(1))
        return "<style>\n" + _read(web_dir, match.group(1)) + "\n</style>"

    def script(match: re.Match[str]) -> str:
        relative = match.group(1)
        if DATA_SCRIPT.fullmatch(match.group(0)):
            inlined.append(data_relative)
            return _script_block(data_source)
        inlined.append(relative)
        source = _read(web_dir, relative)
        return _script_block(_inline_app(source, web_dir) if relative == "app/app.js" else source)

    html = STYLE_TAG.sub(style, html)
    html = SCRIPT_TAG.sub(script, html)
    html = HOST_TAG.sub(f'<lp-bao-gia du-an="{code}">', html)
    html = html.replace("<head>", "<head>\n  " + BUNDLE_MARK, 1)
    leftover = EXTERNAL_REFERENCE.findall(html)
    if leftover:
        raise BundleError(f"Còn tham chiếu ra ngoài tệp sau khi đóng gói: {leftover[:3]}")
    inlined.append(LOGO_RELATIVE.as_posix())
    return Bundle(html=html, code=code, inlined=tuple(inlined))
