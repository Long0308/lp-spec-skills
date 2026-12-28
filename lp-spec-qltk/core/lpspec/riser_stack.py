# -*- coding: utf-8 -*-
"""TRỤC ĐỨNG TRÊN SƠ ĐỒ NGUYÊN LÝ (riser): mỗi trục là một tuyến đứng thật, cỡ theo TỪNG KHOẢNG TẦNG.

Đầu vào là một trang sơ đồ trục đứng (cấp nước, thoát nước, gió, chữa cháy, thang máng): chữ có toạ độ + nét vector.
Đầu ra là danh sách TRỤC. Mỗi trục có: tên nếu bản vẽ ghi, mã hệ, và với mỗi khoảng giữa hai mốc tầng liền nhau
một cỡ kèm bbox của nhãn cỡ nguồn. Tất định, không gọi AI, chỉ PyMuPDF và thư viện chuẩn.

Chuyển thể từ bộ đọc riser `riser_geom.py` của LPOpenBIM (không import kho đó). Khác: bỏ phụ thuộc MepfSettings.json
(từ điển mã hệ lấy ở `profiles/tokens.json` qua `config.tokens()` và `systems.resolve_code`); nhận thêm kiểu nhãn tầng
(FLOOR 14, TẦNG 14 (LẦU 13), L14, 14F, TRỆT, HẦM 2, MÁI); ngưỡng hình học tính theo chiều cao chữ của chính trang.

Thuật toán, theo thứ tự:
  1. DÁN TỪ: bản vẽ CAD hay chẻ một nhãn thành nhiều từ rời (`CW-DN` | `40`); dán các từ cùng dòng, sát nhau.
  2. THANG TẦNG: nhãn tầng gom thành cột theo x; cột cắt thành các thang theo thứ tự cao độ (đi từ trên xuống mà bậc
     tầng tăng lại thì đó là sơ đồ thứ hai xếp bên dưới).
  3. TRỤC: nét đứng đứt đoạn (nét đứt bị PDF chẻ thành hàng trăm đoạn) nối thành trục; các nét đứng sát nhau
     (vách hộc kỹ thuật + ống) gộp thành một trục.
  4. NHÃN CỠ về trục gần nhất, chỉ khi đủ gần (bội số chiều cao chữ). Nhãn của ống nhánh nằm xa nên không lẫn vào.
  5. TÁCH HỆ: một hộc kỹ thuật thường có nhiều ống đi chung; tách theo mã hệ ghi trong nhãn, không trộn cỡ.
  6. CỠ THEO KHOẢNG TẦNG: mỗi khoảng giữa hai mốc là một dòng; nhiều cỡ khác nhau trong cùng khoảng thì nêu hết ở
     `other_sizes`, máy không chọn hộ.

LUẬT SẮT: CẤM NỘI SUY. Khoảng tầng không có nhãn cỡ nào của hệ đó thì ghi UNREADABLE kèm lý do đo được, KHÔNG lấy cỡ
của khoảng kề bên điền vào, và dải cỡ liên tục (`bands`) bị cắt đứt tại đó. Một con số bịa trong bảng khối lượng đắt hơn
một ô trống: ô trống thì người ta đi tra, số sai thì người ta đặt hàng theo nó.
"""
from __future__ import annotations

import json
import re
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from statistics import median

import pymupdf

from . import extract, vni

#: Giá trị ghi vào ô cỡ khi khoảng tầng đó không có nhãn cỡ nào đọc được. Là chuỗi cố định để tầng trên lọc, đếm được.
UNREADABLE = "không đọc được"
#: Hai lý do ĐO ĐƯỢC của một ô trống. Mọi câu khác là phỏng đoán nên không được thêm vào đây.
REASON_OTHER_SYSTEM = "hộc dùng chung: khoảng tầng này chỉ có nhãn của hệ KHÁC"
REASON_NO_LABEL = "bản vẽ KHÔNG ghi nhãn cỡ nào ở khoảng tầng này"

# Mọi ngưỡng hình học là BỘI SỐ chiều cao chữ của chính trang (h), để không phụ thuộc khổ giấy hay tỉ lệ in.
NEAR_AXIS_H = 5.0         # nhãn cỡ cách trục tối đa 5 h: nhãn của chính trục nằm sát (vài h), nhãn ống nhánh nằm xa (gấp đôi trở lên)
NAME_NEAR_AXIS_H = 5.0    # nhãn tên trục cùng họ số đo với nhãn cỡ
GLUE_GAP_H = 0.36         # khe tối đa giữa hai từ cùng dòng để dán thành một nhãn
JOIN_TIGHT_H = 0.1        # khe nhỏ hơn mức này thì dán liền không chèn dấu cách
ROW_TOL_H = 0.35          # hai từ cùng dòng khi tâm lệch nhau không quá mức này
STROKE_GAP_H = 3.6        # khe tối đa giữa hai đoạn nét đứng để coi là một trục (khe của nét đứt)
MIN_STROKE_H = 0.6        # nét đứng ngắn hơn mức này là nhiễu (nét gạch ký hiệu, đầu mũi tên)
CLOSE_AXES_H = 3.0        # hai trục cách nhau gần hơn mức này (vách hộc và ống) gộp làm một
LADDER_COLUMN_H = 3.0     # nhãn tầng cách nhau theo x không quá mức này thì cùng một cột
BILINGUAL_Y_H = 2.4       # hai dòng song ngữ của cùng một tầng (LEVEL 5 / TẦNG 5) cách nhau theo y không quá mức này
AXIS_X_TOL = 1.5          # pt: hai nét có x lệch nhau dưới mức này là cùng một đường đứng
MIN_MARKS = 2             # trục phải cắt qua ít nhất ngần này mốc tầng mới là trục đứng thật (một mốc là ống lửng)
MIN_COVER = 0.5           # trục phải phủ ít nhất ngần này phần một khoảng tầng thì khoảng đó mới có dòng. Đo thật: trục phủ dưới 0,5 thì không dòng nào đọc được cỡ, vì trục không chạy qua đó
MIN_LABELS = 2            # một nhãn không nói được điều gì "theo tầng"
DEFAULT_TEXT_H = 9.0

_UNITS = {"DN", "OD", "MM", "W", "H"}      # tiền tố trông như mã hệ nhưng là đơn vị cỡ
_WS = re.compile(r"\s+")


def _norm(text) -> str:
    """Chuẩn hoá chữ đọc từ PDF: gạch nối và khoảng trắng ẩn (U+00AD, U+00A0…) về ký tự thường, vì nhìn giống hệt nhưng làm mẫu `CW-DN50` không khớp."""
    return _WS.sub(" ", extract.clean(str(text))).strip()


@dataclass(frozen=True)
class Label:
    """Một nhãn đã dán, giữ bbox bao ngoài (toạ độ pt của trang đã bỏ xoay, gốc trên-trái)."""

    x0: float
    y0: float
    x1: float
    y1: float
    text: str

    @property
    def h(self) -> float:
        return max(0.1, self.y1 - self.y0)

    @property
    def cy(self) -> float:
        return (self.y0 + self.y1) / 2.0

    def bbox(self) -> list[float]:
        return [round(v, 2) for v in (self.x0, self.y0, self.x1, self.y1)]

    def dist_x(self, x: float) -> float:
        """Khoảng cách ngang từ nhãn tới đường đứng x (0 nếu đường đi xuyên qua nhãn)."""
        return 0.0 if self.x0 <= x <= self.x1 else min(abs(self.x0 - x), abs(self.x1 - x))


# ── 1. DÁN TỪ ────────────────────────────────────────────────────────────────

def glue_words(words, gap_h: float = GLUE_GAP_H, row_tol_h: float = ROW_TOL_H) -> list[Label]:
    """Dán các từ rời cùng dòng, sát nhau thành nhãn. `words` = (x0, y0, x1, y1, chữ, ...).

    Vì sao không dùng khối chữ của PyMuPDF: chữ CAD vẽ dạng glyph rời nên khối gom theo dòng chữ NGUỒN chứ không theo
    cái mắt người thấy. Khe thật giữa hai nửa của một nhãn bị chẻ đo được cỡ 0,2 h, khe giữa hai nhãn khác nhau là vài h.
    """
    clean = [(float(w[0]), float(w[1]), float(w[2]), float(w[3]), str(w[4]).strip()) for w in words if str(w[4]).strip()]
    clean.sort(key=lambda w: (w[1] + w[3]) / 2.0)
    rows: list[list] = []                                    # [tâm y của từ đầu dòng, cao, [từ...]]
    for w in clean:
        cy, h = (w[1] + w[3]) / 2.0, max(0.1, w[3] - w[1])
        if rows and abs(cy - rows[-1][0]) <= row_tol_h * min(h, rows[-1][1]):
            rows[-1][2].append(w)
        else:
            rows.append([cy, h, [w]])
    out: list[Label] = []
    for _cy, _h, row in rows:
        row.sort(key=lambda w: w[0])
        cur = [row[0]]
        for w in row[1:]:
            h = max(0.1, min(cur[-1][3] - cur[-1][1], w[3] - w[1]))
            if w[0] - cur[-1][2] <= gap_h * h:
                cur.append(w)
            else:
                out.append(_fuse(cur))
                cur = [w]
        out.append(_fuse(cur))
    return out


def _fuse(parts) -> Label:
    text = parts[0][4]
    for prev, w in zip(parts, parts[1:]):
        h = max(0.1, min(prev[3] - prev[1], w[3] - w[1]))
        text += ("" if w[0] - prev[2] <= JOIN_TIGHT_H * h else " ") + w[4]
    return Label(min(p[0] for p in parts), min(p[1] for p in parts), max(p[2] for p in parts), max(p[3] for p in parts), _norm(text))


def page_labels(page) -> list[Label]:
    """Nhãn của một trang: lớp chữ (dán từ) rồi chú thích SHX. Bật TEXT_MEDIABOX_CLIP: chữ nằm ngoài khung nhìn của AutoCAD
    vẫn có trong lớp chữ của PDF nhưng không hiện trên giấy."""
    if page.rotation:
        page.remove_rotation()
    flags = pymupdf.TEXT_PRESERVE_WHITESPACE | pymupdf.TEXT_MEDIABOX_CLIP
    labels = glue_words(page.get_text("words", flags=flags))
    by_text: dict[str, list[Label]] = defaultdict(list)
    for lb in labels:
        by_text[lb.text].append(lb)
    for a in page.annots() or []:
        raw = ((a.info or {}).get("content") or "").strip()
        if not raw or raw.lower().startswith("xref "):
            continue
        text = _norm(vni.decode(raw)[0])
        r = a.rect
        # chú thích có hình hiện lên cũng lọt vào lớp chữ: cùng chữ và chồng lên nhau thì không đếm hai lần (chỉ so với nhãn cùng chữ, tờ có hàng nghìn chú thích vẫn nhanh)
        if text and not any(lb.x0 < r.x1 and r.x0 < lb.x1 and lb.y0 < r.y1 and r.y0 < lb.y1 for lb in by_text[text]):
            labels.append(Label(r.x0, r.y0, r.x1, r.y1, text))
            by_text[text].append(labels[-1])
    return labels


# ── 2. THANG TẦNG ────────────────────────────────────────────────────────────

_LEVEL_WORD = r"(?:LEVEL|FLOOR|STOREY|STORY|TẦNG|TANG|LẦU|LAU)"
_RE_LEVEL_NUM = re.compile(rf"^{_LEVEL_WORD}\s*(\d{{1,3}})([A-Z])?\s*(?:[~–—-]\s*(\d{{1,3}}))?\s*(?:\(.*\))?$")        # FLOOR 14 · TẦNG 14 (LẦU 13) · LEVEL 6~11
_RE_LEVEL_SHORT = re.compile(r"^(?:[LT]\s*(\d{1,3})|(\d{1,3})\s*F)(?:\s*[~–—-]\s*(\d{1,3}))?$")                    # L14 · T14 · 14F
_RE_BASEMENT = re.compile(rf"^(?:{_LEVEL_WORD}\s*)?(?:BASEMENT|HẦM|HAM)\s*(?:B\s*)?(\d{{1,2}})?$")                # HẦM 2 · TẦNG HẦM 2 · BASEMENT 2
_ROOF = {"ROOF", "ROOF FLOOR", "ROOF LEVEL", "MÁI", "MAI", "TẦNG MÁI", "TANG MAI", "SÀN MÁI", "RF"}
_GROUND = {"GROUND", "GROUND FLOOR", "GF", "TRỆT", "TRET", "TẦNG TRỆT", "TANG TRET"}


def level_name(text: str) -> str:
    """Chuẩn hoá nhãn tầng về một tên: `FLOOR 14`, `TẦNG 14 (LẦU 13)`, `L14`, `14F` -> `L14`; `HẦM 2` -> `B2`; `TRỆT`; `MÁI`.

    Trả rỗng nếu không phải nhãn tầng. Nhãn dải `LEVEL 6~11` giữ nguyên thành `L6~11` (tầng điển hình vẽ gộp): ép về `L6`
    là xoá 5 tầng khỏi bản vẽ mà không ai hay. Kiểu cụt chỉ nhận đúng khuôn, vì `D25`, `C14`, `E4` là tên trục lưới.
    """
    s = _norm(text).upper().strip(" .:-")
    if not s:
        return ""
    if s in _ROOF:
        return "MÁI"
    if s in _GROUND:
        return "TRỆT"
    m = _RE_BASEMENT.match(s)
    if m:
        return f"B{int(m.group(1))}" if m.group(1) else "B1"
    m = _RE_LEVEL_NUM.match(s)
    if m:
        low, letter, high = int(m.group(1)), m.group(2) or "", m.group(3)
        return f"L{low}~{int(high)}" if high else f"L{low}{letter}"
    m = _RE_LEVEL_SHORT.match(s)
    if m:
        low, high = int(m.group(1) or m.group(2)), m.group(3)
        return f"L{low}~{int(high)}" if high else f"L{low}"
    return ""


def level_rank(name: str) -> float:
    """Thứ hạng cao độ để kiểm đơn điệu: mái cao nhất, hầm âm, trệt 0. Dải `L6~11` lấy đầu dưới."""
    if name == "MÁI":
        return 999.0
    if name == "TRỆT":
        return 0.0
    m = re.fullmatch(r"B(\d{1,2})", name)
    if m:
        return -float(m.group(1))
    m = re.fullmatch(r"L(\d{1,3})([A-Z]?)(?:~\d{1,3})?", name)
    if m:
        return float(m.group(1)) + (0.1 * (ord(m.group(2)) - 64) if m.group(2) else 0.0)
    return 0.0


@dataclass(frozen=True)
class Mark:
    """Một mốc tầng: tên chuẩn, cao độ y của dòng chữ tầng, bbox và chữ gốc."""

    name: str
    y: float
    bbox: list
    text: str


@dataclass(frozen=True)
class Ladder:
    """Một cột nhãn tầng = MỘT sơ đồ riser. Một tờ khổ lớn hay có 2 đến 3 sơ đồ cạnh nhau hoặc chồng dọc; gộp chung vào một
    trục y là sinh ra tầng trùng tên ở nhiều cao độ."""

    marks: tuple          # từ DƯỚI lên (y lớn nhất trước)
    x: float
    y_top: float
    y_bottom: float


def build_ladders(labels, text_h: float) -> list[Ladder]:
    raw = sorted(((lb, n) for lb in labels if (n := level_name(lb.text))), key=lambda p: p[0].x0)
    columns: list[list] = []
    for lb, name in raw:
        if columns and lb.x0 - columns[-1][-1][0].x0 <= LADDER_COLUMN_H * text_h:
            columns[-1].append((lb, name))
        else:
            columns.append([(lb, name)])
    ladders: list[Ladder] = []
    for col in columns:
        kept: list = []
        for lb, name in sorted(col, key=lambda p: p[0].cy):               # trên xuống
            if kept and kept[-1][1] == name and lb.cy - kept[-1][0].cy <= BILINGUAL_Y_H * text_h:
                continue                                                   # dòng thứ hai (bản dịch) của cùng một tầng
            kept.append((lb, name))
        run: list = []
        for lb, name in kept:
            if run and level_rank(name) >= level_rank(run[-1][1]):        # đi xuống mà bậc tăng lại: sơ đồ khác
                _flush_ladder(ladders, run, col)
                run = []
            run.append((lb, name))
        _flush_ladder(ladders, run, col)
    return ladders


def _flush_ladder(out: list, run: list, col: list) -> None:
    if len(run) < MIN_MARKS:
        return
    marks = tuple(Mark(name, lb.cy, lb.bbox(), lb.text) for lb, name in sorted(run, key=lambda p: -p[0].cy))
    out.append(Ladder(marks, sum(lb.x0 for lb, _ in col) / len(col), marks[-1].y, marks[0].y))


# ── 3. TRỤC ĐỨNG ─────────────────────────────────────────────────────────────

@dataclass(frozen=True)
class Axis:
    x: float
    y_top: float
    y_bottom: float

    @property
    def length(self) -> float:
        return self.y_bottom - self.y_top


def vertical_strokes(page, min_len: float) -> list[tuple[float, float, float]]:
    """Mọi đoạn thẳng ĐỨNG của trang: (x, y1, y2). Đọc nét hỏng thì ném lên cho phía gọi ghi chú, không im lặng trả rỗng."""
    out = []
    for path in page.get_drawings():
        for it in path.get("items") or ():
            if it and it[0] == "l":
                p1, p2 = it[1], it[2]
                if abs(p1.x - p2.x) < AXIS_X_TOL and abs(p1.y - p2.y) > min_len:
                    out.append((float(p1.x), float(p1.y), float(p2.y)))
    return out


def merge_strokes(strokes, gap: float, x_tol: float = AXIS_X_TOL) -> list[Axis]:
    """Nối nét đứng đứt đoạn thành trục: cùng x (lệch dưới x_tol) và khe giữa hai đoạn không quá `gap`."""
    groups: list[list] = []
    for s in sorted(strokes, key=lambda s: s[0]):
        if groups and s[0] - groups[-1][0][0] <= x_tol:
            groups[-1].append(s)
        else:
            groups.append([s])
    axes: list[Axis] = []
    for g in groups:
        x = sum(s[0] for s in g) / len(g)
        spans = sorted((min(s[1], s[2]), max(s[1], s[2])) for s in g)
        top, bottom = spans[0]
        for a, b in spans[1:]:
            if a - bottom <= gap:
                bottom = max(bottom, b)
            else:
                axes.append(Axis(x, top, bottom))
                top, bottom = a, b
        axes.append(Axis(x, top, bottom))
    return axes


def merge_close_axes(axes, near_x: float, gap: float) -> list[Axis]:
    """Gộp các đường đứng SÁT NHAU và chạm nhau theo chiều cao thành MỘT trục: hộc kỹ thuật vẽ kèm hai vách, nên một ống vật lý
    hiện thành 2 đến 3 đường đứng; để nguyên thì nhãn cỡ rơi về đường gần hơn và ống bị chẻ làm hai, mỗi nửa thiếu một phần nhãn.
    Đường DÀI NHẤT giữ vị trí x; chiều cao lấy hợp của cả cụm."""
    out: list[Axis] = []
    cluster: list[Axis] = []

    def close() -> None:
        if cluster:
            best = max(cluster, key=lambda a: a.length)
            out.append(Axis(best.x, min(a.y_top for a in cluster), max(a.y_bottom for a in cluster)))

    for ax in sorted(axes, key=lambda a: a.x):
        if cluster and ax.x - cluster[-1].x <= near_x and any(min(c.y_bottom, ax.y_bottom) - max(c.y_top, ax.y_top) > -gap for c in cluster):
            cluster.append(ax)
        else:
            close()
            cluster = [ax]
    close()
    return out


def _ladder_of(ladders, ax: Axis) -> Ladder | None:
    """Thang tầng của một trục: trục cắt qua ít nhất MIN_MARKS mốc của nó và phủ nó ít nhất nửa chiều dài trục
    (không thì đó là sơ đồ khác trên cùng tờ); nhiều thang thì lấy thang gần nhất theo x."""
    cand = []
    for lad in ladders:
        if sum(1 for m in lad.marks if ax.y_top <= m.y <= ax.y_bottom) < MIN_MARKS:
            continue
        if min(ax.y_bottom, lad.y_bottom) - max(ax.y_top, lad.y_top) < 0.5 * max(1.0, ax.length):
            continue
        cand.append((abs(lad.x - ax.x), lad))
    return min(cand, key=lambda p: p[0])[1] if cand else None


# ── 4. ĐỌC CỠ VÀ MÃ HỆ ───────────────────────────────────────────────────────

_RE_TRAY = re.compile(r"(?<![A-Z0-9])W\s*(\d{2,4})\s*[xX×]\s*H\s*(\d{2,4})(?!\d)")                 # W700xH100: thang máng cáp
_RE_RECT = re.compile(r"(?<![\d.])(\d{2,4})\s*[xX×]\s*(\d{2,4})(?!\d)")                          # 600x300: ống gió. KHÔNG ép về DN
_RE_DN = re.compile(r"(?<![A-Za-z])DN\s*[-–]?\s*(\d{2,4})(?!\d)", re.I)
_RE_OD = re.compile(r"[ØøΦφ⌀]\s*(\d{2,4})(?!\d)")                                                # ống nhựa ghi theo đường kính ngoài
_RE_CODE_BEFORE = re.compile(r"(?<![A-Za-z0-9])([A-Z][A-Z0-9]{0,7})\s*[-–_ ]\s*$")                # CW-DN40 -> CW · SAD 600x300 -> SAD
_RE_CODE_AFTER = re.compile(r"^\s*[-–]?\s*((?:EX-)?[A-Z]{1,5}(?:-[A-Z]{1,3})?)(?![A-Za-z0-9])")  # DN50-HW -> HW · 600x400 RAD -> RAD


@dataclass(frozen=True)
class Size:
    text: str      # chuỗi chuẩn: DN65, Ø90, 600x300, W700xH100
    kind: str      # dn | od | rect | tray
    code: str      # mã hệ ghi cùng nhãn (CW, SAD) hoặc rỗng


def read_size(text: str) -> Size | None:
    """Đọc cỡ từ một nhãn; None nếu nhãn không mang cỡ. Ống gió và thang máng giữ nguyên `600x300`, không ép về DN:
    `600x300` và `DN500` không thay nhau được ở khâu nào (đặt hàng, treo đỡ, tổn thất áp)."""
    s = _norm(text)
    for rx, kind, fmt in ((_RE_TRAY, "tray", lambda m: f"W{int(m.group(1))}xH{int(m.group(2))}"),
                          (_RE_RECT, "rect", lambda m: f"{int(m.group(1))}x{int(m.group(2))}"),
                          (_RE_DN, "dn", lambda m: f"DN{int(m.group(1))}"),
                          (_RE_OD, "od", lambda m: f"Ø{int(m.group(1))}")):
        m = rx.search(s)
        if m:
            return Size(fmt(m), kind, _code_around(s, m))
    return None


def _code_around(s: str, m) -> str:
    """Mã hệ nằm TRƯỚC cỡ (`CW-DN40`, `SAD 600x300`) hoặc SAU cỡ (`DN50-HW`, `600x400 RAD`); trước ưu tiên hơn."""
    for rx, part in ((_RE_CODE_BEFORE, s[:m.start()]), (_RE_CODE_AFTER, s[m.end():])):
        c = rx.search(part)
        if c and c.group(1) not in _UNITS:
            return c.group(1)
    return ""


def resolve_flow(code: str, kind: str, group: str, dictionary: dict | None, flows: dict) -> tuple[str, str]:
    """Luồng hệ của một mã, theo ĐÚNG cách `systems.read_sheet` xếp luồng cho nhãn: bảng ký hiệu của bản vẽ (nếu job đã chạy
    he-thong), rồi `system_flows.pipe_system` của hồ sơ; không có mã thì theo loại cỡ và bộ môn của tờ. Không có từ điển thứ hai."""
    from . import systems
    if code:
        flow, how = systems.resolve_code(code, group, dictionary or {}, flows.get("pipe_system") or {})
        if flow:
            return flow, how
    table = {"rect": "duct_by_group", "tray": "containment_by_group"}.get(kind, "pipe_default_by_group")
    flow = (flows.get(table) or {}).get(group)
    return (flow, "theo_bo_mon") if flow else (systems.NO_FLOW, "")


# ── 5. TÊN TRỤC ──────────────────────────────────────────────────────────────

_RE_AXIS_NAME = re.compile(
    r"^(?:(?:[A-Z]{1,5}[-_])?(?:R|RS|RISER|TR|TRUC|TRỤC)[-_]?\d{1,3}"           # R-01 · CW-R1
    r"|TR[ỤU]C\s*[:.\-]?\s*\S{2,}"                                              # TRỤC: A1
    r"|(?:RISER|SHAFT|HỘP\s*GEN|HOPGEN|HỘC)\s*[:.\-]?\s*\S{1,})$", re.I)       # RISER P-201
_RE_AXIS_KEYWORD = re.compile(r"^TR[ỤU]C\s*[:.\-]?\s*(\S.*)$", re.I)


def is_axis_name(text: str) -> bool:
    return bool(_RE_AXIS_NAME.match(_norm(text)))


def axis_name(text: str) -> str:
    """`TRỤC: A1` -> `A1` (phần sau từ khoá là danh tính của trục); các dạng khác (`R-01`, `RISER P-201`) giữ nguyên."""
    s = _norm(text)
    m = _RE_AXIS_KEYWORD.match(s)
    return m.group(1) if m else s


def attach_names(labels, axes, candidates: set, text_h: float) -> dict[int, list[Label]]:
    """Nhãn tên trục về trục gần nhất trong `candidates` (chỉ xét trục đã có nhãn cỡ: tờ khổ lớn còn khung bản vẽ và vách hộc, cho nhãn
    rơi vào một vách gần hơn là mất tên của chính trục nó đặt tên). Nhãn nằm trong tầm cao của trục và sát theo x.
    KHÔNG chọn hộ khi nhập nhằng: trả cả danh sách."""
    out: dict[int, list[Label]] = defaultdict(list)
    for lb in labels:
        if not is_axis_name(lb.text):
            continue
        best = None
        for i in sorted(candidates):
            ax = axes[i]
            if not (ax.y_top - 2 * lb.h <= lb.cy <= ax.y_bottom + 2 * lb.h):
                continue
            d = lb.dist_x(ax.x)
            if d <= NAME_NEAR_AXIS_H * lb.h and (best is None or d < best[0]):
                best = (d, i)
        if best is not None and all(lb.text != o.text for o in out[best[1]]):
            out[best[1]].append(lb)
    return dict(out)


# ── 6. CỠ THEO KHOẢNG TẦNG ───────────────────────────────────────────────────

def _zone_index(marks, y: float) -> int:
    """Nhãn ở cao độ y rơi vào khoảng tầng thứ k (giữa marks[k] và marks[k+1], mốc xếp từ dưới lên). -1 là dưới mốc thấp nhất,
    len(marks)-1 là trên mốc cao nhất."""
    for k in range(len(marks) - 1):
        if marks[k + 1].y <= y <= marks[k].y:
            return k
    return -1 if y > marks[0].y else len(marks) - 1


def _pick(zone_labels, ax: Axis) -> tuple[tuple, list[dict]]:
    """Cỡ CHÍNH của một khoảng = nhãn gần trục nhất (nhãn dán vào chính trục đáng tin hơn nhãn ống nhánh). Mọi cỡ KHÁC đọc được
    trong cùng khoảng được nêu tên, để người đọc thấy là có tranh chấp chứ không nhận một số đã bị chọn hộ."""
    ranked = sorted(zone_labels, key=lambda p: p[0].dist_x(ax.x))
    main = ranked[0]
    others, seen = [], {main[1].text}
    for lb, size in ranked[1:]:
        if size.text not in seen:
            seen.add(size.text)
            others.append({"size": size.text, "bbox": lb.bbox(), "source_text": lb.text})
    return main, others


def _span(zone: str, lower: str, upper: str, pick, others, reason: str = "") -> dict:
    if pick is None:
        return {"zone": zone, "from_level": lower, "to_level": upper, "size": UNREADABLE, "kind": "", "unit": "", "empty_reason": reason,
                "bbox": [], "source_text": "", "other_sizes": [], "disputed": False}
    lb, size = pick
    return {"zone": zone, "from_level": lower, "to_level": upper, "size": size.text, "kind": size.kind, "unit": "mm", "empty_reason": "",
            "bbox": lb.bbox(), "source_text": lb.text, "other_sizes": others, "disputed": bool(others)}


def build_spans(ladder: Ladder, ax: Axis, labels, axis_labels) -> list[dict]:
    """Dòng cỡ của MỘT (trục, mã hệ), từ dưới lên. `labels` = nhãn của hệ này; `axis_labels` = nhãn của mọi hệ trên trục
    (để biết ô trống là do hộc dùng chung hay do bản vẽ không ghi)."""
    marks = ladder.marks
    by_zone: dict[int, list] = defaultdict(list)
    for lb, size in labels:
        by_zone[_zone_index(marks, lb.cy)].append((lb, size))
    code = labels[0][1].code
    spans: list[dict] = []
    if by_zone.get(-1):                                                      # chân trục dưới mốc thấp nhất: một trong hai chỗ đắt nhất của riser
        pick, others = _pick(by_zone[-1], ax)
        spans.append(_span("below_bottom", "", marks[0].name, pick, others))
    for k in range(len(marks) - 1):
        lower, upper = marks[k], marks[k + 1]
        cover = min(lower.y, ax.y_bottom) - max(upper.y, ax.y_top)
        if cover / max(1e-6, lower.y - upper.y) < MIN_COVER:
            continue                                                         # trục không chạy qua khoảng này: không có dòng nào để nói
        if by_zone.get(k):
            pick, others = _pick(by_zone[k], ax)
            spans.append(_span("between", lower.name, upper.name, pick, others))
        else:                                                                # KHÔNG nội suy: ghi trống kèm lý do đo được
            other = any(upper.y <= lb.cy <= lower.y and size.code != code for lb, size in axis_labels)
            spans.append(_span("between", lower.name, upper.name, None, [], REASON_OTHER_SYSTEM if other else REASON_NO_LABEL))
    if by_zone.get(len(marks) - 1):                                          # đầu trục trên mốc cao nhất
        pick, others = _pick(by_zone[len(marks) - 1], ax)
        spans.append(_span("above_top", marks[-1].name, "", pick, others))
    for i, sp in enumerate(spans):
        sp["order"] = i
    return spans


def merge_bands(spans) -> list[dict]:
    """Gộp các khoảng LIỀN NHAU cùng cỡ thành một dải (`L1 -> L10 = DN50`). Hai thứ cắt đứt dải, không bao giờ gộp qua:
    khoảng KHÔNG ĐỌC ĐƯỢC (gộp thì `L1-L5 = DN50, L5-L6 = ?, L6-L10 = DN50` thành `L1-L10 = DN50`, tức bịa một khẳng định về
    L5-L6 mà bản vẽ không nói) và khoảng có TRANH CHẤP (gộp là làm mất cờ cảnh báo)."""
    bands: list[dict] = []
    for sp in spans:
        if sp["zone"] != "between":
            continue
        last = bands[-1] if bands else None
        if (last and sp["size"] != UNREADABLE and not sp["disputed"] and not last["disputed"]
                and last["size"] == sp["size"] and last["to_level"] == sp["from_level"]):
            last["to_level"] = sp["to_level"]
            last["n_spans"] += 1
        else:
            bands.append({"from_level": sp["from_level"], "to_level": sp["to_level"], "size": sp["size"], "n_spans": 1, "disputed": sp["disputed"]})
    return bands


# ── 7. MỘT TRANG ─────────────────────────────────────────────────────────────

def _median_h(labels) -> float:
    return median(lb.h for lb in labels) if labels else DEFAULT_TEXT_H


def read_page(page, *, group: str = "", dictionary: dict | None = None, flows: dict | None = None, index: int = 0) -> dict:
    """Đọc trục đứng của MỘT trang. Trả {index, n_ladders, n_axes, stacks, notes}. Không ném lỗi vì trang không phải sơ đồ riser:
    lý do không dựng được trục nằm ở `notes`."""
    if flows is None:
        from .config import tokens
        flows = tokens().get("system_flows") or {}
    res = {"index": index, "n_ladders": 0, "n_axes": 0, "stacks": [], "notes": []}
    labels = page_labels(page)
    sized = [(lb, s) for lb in labels if (s := read_size(lb.text)) is not None]
    text_h = _median_h([lb for lb, _ in sized] or labels)
    ladders = build_ladders(labels, text_h)
    res["n_ladders"] = len(ladders)
    if not ladders:
        res["notes"].append("không thấy thang tầng (cột nhãn tầng có từ 2 mốc trở lên)")
        return res
    if not sized:
        res["notes"].append(f"có {len(ladders)} thang tầng nhưng không có nhãn cỡ nào")
        return res
    try:
        strokes = vertical_strokes(page, MIN_STROKE_H * text_h)
    except Exception as exc:                                                 # nét vẽ hỏng: nói ra, không để thành "không có trục"
        res["notes"].append(f"không đọc được nét vẽ của trang: {type(exc).__name__}: {exc}")
        return res
    axes = [ax for ax in merge_close_axes(merge_strokes(strokes, STROKE_GAP_H * text_h), CLOSE_AXES_H * text_h, STROKE_GAP_H * text_h)
            if _ladder_of(ladders, ax) is not None]
    res["n_axes"] = len(axes)
    if not axes:
        res["notes"].append(f"có {len(ladders)} thang tầng nhưng không có nét đứng nào cắt qua {MIN_MARKS} mốc tầng trở lên (đã nối nét đứt)" if strokes
                            else "trang không có nét đứng nào")
        return res
    near: dict[int, list] = defaultdict(list)
    for lb, size in sized:
        best = None
        for i, ax in enumerate(axes):
            if not (ax.y_top - 2 * lb.h <= lb.cy <= ax.y_bottom + 2 * lb.h):
                continue
            d = lb.dist_x(ax.x)
            if d <= NEAR_AXIS_H * lb.h and (best is None or d < best[0]):
                best = (d, i)
        if best is not None:
            near[best[1]].append((lb, size))
    idle = [i for i in range(len(axes)) if i not in near]
    if idle:                                                                 # không im lặng: khung bản vẽ và vách hộc cũng là nét đứng, nhưng trục không ghi cỡ cũng vào đây
        res["notes"].append(f"{len(idle)} đường đứng cắt từ {MIN_MARKS} mốc tầng nhưng không có nhãn cỡ nào gần (khung bản vẽ, vách hộc hoặc trục không ghi cỡ): x = "
                            + ", ".join(f"{axes[i].x:.0f}" for i in idle[:8]) + (" …" if len(idle) > 8 else ""))
    names = attach_names(labels, axes, set(near), text_h)
    for i, axis_labels in sorted(near.items()):
        ax, ladder = axes[i], _ladder_of(ladders, axes[i])
        by_code: dict[str, list] = defaultdict(list)                        # một hộc có thể có nhiều ống đi chung: tách theo mã hệ
        for lb, size in axis_labels:
            by_code[size.code].append((lb, size))
        raw_names = names.get(i, [])
        for code, labs in sorted(by_code.items()):
            if len(labs) < MIN_LABELS:
                res["notes"].append(f"trục x={ax.x:.0f} hệ '{code or '(không ghi mã)'}': chỉ có {len(labs)} nhãn cỡ nên không dựng được theo tầng")
                continue
            spans = build_spans(ladder, ax, labs, axis_labels)
            kinds = [sp["kind"] for sp in spans if sp["kind"]]
            kind = max(set(kinds), key=kinds.count) if kinds else labs[0][1].kind
            flow, how = resolve_flow(code, kind, group, dictionary, flows)
            between = [sp for sp in spans if sp["zone"] == "between"]
            on_drawing = axis_name(raw_names[0].text) if len(raw_names) == 1 else ""
            res["stacks"].append({
                "name": on_drawing or f"{code or 'TRUC'}-x{ax.x:.0f}-y{ax.y_top:.0f}",
                "name_on_drawing": bool(on_drawing),
                "names_on_drawing": [lb.text for lb in raw_names],
                "name_disputed": len(raw_names) > 1,
                "name_bbox": raw_names[0].bbox() if len(raw_names) == 1 else [],
                "system": code, "flow": flow, "flow_how": how, "kind": kind,
                "axis": {"x": round(ax.x, 1), "y_top": round(ax.y_top, 1), "y_bottom": round(ax.y_bottom, 1)},
                "levels": [m.name for m in ladder.marks],
                "from_level": between[0]["from_level"] if between else "", "to_level": between[-1]["to_level"] if between else "",
                "contiguous": all(a["to_level"] == b["from_level"] for a, b in zip(between, between[1:])),
                "n_spans": len(spans), "n_readable": sum(1 for sp in spans if sp["size"] != UNREADABLE),
                "n_unreadable": sum(1 for sp in spans if sp["size"] == UNREADABLE), "n_disputed": sum(1 for sp in spans if sp["disputed"]),
                "spans": spans, "bands": merge_bands(spans), "page": index})
    res["stacks"].sort(key=lambda s: (s["axis"]["x"], s["axis"]["y_top"], s["system"]))
    return res


def read_pdf(path, **kw) -> dict:
    """Đọc mọi trang của một tệp PDF; gộp trục và ghi chú, mỗi trục mang số trang."""
    out = {"n_pages": 0, "n_ladders": 0, "n_axes": 0, "stacks": [], "notes": []}
    with pymupdf.open(str(path)) as doc:
        out["n_pages"] = doc.page_count
        for i in range(doc.page_count):
            r = read_page(doc[i], index=i, **kw)
            out["n_ladders"] += r["n_ladders"]
            out["n_axes"] += r["n_axes"]
            out["stacks"] += r["stacks"]
            out["notes"] += [f"trang {i}: {n}" if doc.page_count > 1 else n for n in r["notes"]]
    return out


# ── 8. MỘT HỒ SƠ (bước `truc-dung`) ──────────────────────────────────────────

FILE = "truc-dung.json"
SCHEMATIC_KIND = "so_do_nguyen_ly"                  # cùng điều kiện với analyze.run: pairs[].kind do titleblock.classify gán


def run(job_dir, only=None) -> dict:
    """Dựng <job>/truc-dung.json từ các tờ đã được xếp loại sơ đồ nguyên lý (bản cũ và bản mới của mỗi tờ).

    Không có tờ sơ đồ nào, hoặc đọc không ra trục nào thì ghi danh sách rỗng kèm `reason`, không ném lỗi. Một tờ hỏng không
    làm mất cả lượt: lỗi của tờ ghi ở `sheets[].error`."""
    from .config import tokens
    job_dir = Path(job_dir)
    meta = json.loads((job_dir / "job.json").read_text(encoding="utf-8"))
    pairs = json.loads((job_dir / "pairs.json").read_text(encoding="utf-8"))["pairs"]
    flows = tokens().get("system_flows") or {}
    dictionary: dict = {}
    sys_path = job_dir / "systems.json"
    if sys_path.is_file():                           # bảng ký hiệu của chính bản vẽ, do bước he-thong đọc; chưa chạy thì chỉ dùng hồ sơ
        try:
            dictionary = json.loads(sys_path.read_text(encoding="utf-8")).get("pipe_dictionary") or {}
        except (OSError, ValueError):
            dictionary = {}
    want = {str(k) for k in (only or ())}
    schematic = [p for p in pairs if p.get("kind") == SCHEMATIC_KIND]
    todo = [p for p in schematic if not want or p["key"] in want]
    sheets: list[dict] = []
    stacks: list[dict] = []
    for p in todo:
        for side in ("old", "new"):
            row = p.get(side)
            if not row:
                continue
            info = {"key": p["key"], "side": side, "group": p.get("group", ""), "file": row.get("file") or row.get("rel", ""),
                    "n_pages": 0, "n_ladders": 0, "n_axes": 0, "n_stacks": 0, "notes": [], "error": ""}
            sheets.append(info)
            if row.get("plot_error"):
                info["error"] = f"tờ in hỏng ({row['plot_error']}): toạ độ không đáng tin nên không đọc trục"
                continue
            try:
                r = read_pdf(Path(meta[side]) / row["rel"], group=p.get("group", ""), dictionary=dictionary, flows=flows)
            except Exception as exc:                 # tệp hỏng hay có mật khẩu: ghi tên tờ, các tờ khác vẫn chạy
                info["error"] = f"{type(exc).__name__}: {exc}"
                continue
            info.update(n_pages=r["n_pages"], n_ladders=r["n_ladders"], n_axes=r["n_axes"], n_stacks=len(r["stacks"]), notes=r["notes"])
            stacks += [{"key": p["key"], "side": side, "group": p.get("group", ""), **s} for s in r["stacks"]]
    if not schematic:
        reason = f"hồ sơ không có tờ nào xếp loại sơ đồ nguyên lý (kind = {SCHEMATIC_KIND})"
    elif not todo:
        reason = f"không tờ sơ đồ nào khớp --only {sorted(want)}"
    elif not stacks:
        reason = f"đã đọc {len(sheets)} tờ sơ đồ nhưng không dựng được trục nào: xem notes và error của từng tờ trong sheets"
    else:
        reason = ""
    out = {"version": 1, "reason": reason, "n_sheets": len(sheets), "n_stacks": len(stacks),
           "n_spans_unreadable": sum(s["n_unreadable"] for s in stacks), "n_spans_disputed": sum(s["n_disputed"] for s in stacks),
           "n_errors": sum(1 for s in sheets if s["error"]), "sheets": sheets, "stacks": stacks}
    (job_dir / FILE).write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    return {"file": FILE, **{k: out[k] for k in ("reason", "n_sheets", "n_stacks", "n_spans_unreadable", "n_spans_disputed", "n_errors")}}
