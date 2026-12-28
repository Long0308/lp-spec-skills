# -*- coding: utf-8 -*-
"""Lõi tính lộ trình dạng hàm thuần: từ ngày bắt đầu, ngày nghỉ, khối lượng, năng suất và số người
ra số ngày, ngày bắt đầu/kết thúc từng bước và ngày hoàn thành cả lộ trình.

Viết hai lần, phải trùng nhau: bản JavaScript là `computeRoadmap` trong web/core/bao-gia-core.js;
phép đối chiếu hai bản nằm ở web/tests-trinh-duyet/chong_python_lo_trinh.js.

Quy tắc ngày, đúng công thức sheet LO_TRINH (cột I, J) và nghĩa hàm WORKDAY của Excel:
- ngày làm việc là thứ hai đến thứ sáu, trừ các ngày nghỉ đã nhập;
- bước không có bước đứng trước bắt đầu ĐÚNG ngày bắt đầu của lộ trình, kể cả khi đó là thứ bảy,
  chủ nhật hay ngày nghỉ (công thức ô I chỉ lấy ô ngày bắt đầu, không dời);
- bước có bước đứng trước bắt đầu vào ngày làm việc kế tiếp sau ngày kết thúc của bước đó: WORKDAY(kết thúc, 1, nghỉ);
- ngày kết thúc = WORKDAY(bắt đầu, số ngày − 1, nghỉ); WORKDAY(ngày, 0) trả lại chính ngày đó.

Số ngày từ nhân lực: bước theo m² lấy số lớn nhất của làm_tròn_lên(khối lượng / (năng suất × số người)) qua các
bộ môn của bước (các bộ môn làm song song); bước theo gói lấy làm_tròn_lên(số gói × ngày công một gói / số người).
làm_tròn_lên = ROUNDUP(ROUND(x, 9), 0) như ô O của sheet LO_TRINH. Thiếu một số cần cho bước thì kết quả trống (None),
không bao giờ là 0.

Mọi đầu vào sai được trả ở danh sách lỗi, không ném ngoại lệ và không tự sửa: ô sai coi như trống,
bước dính ô sai không có số ngày hoặc không có ngày."""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from datetime import date
from typing import Iterable, Mapping, Sequence

Raw = int | float | str | None  # một ô nhập: số, chuỗi số, hoặc trống

KIND_AREA = "area"  # khối lượng tính theo m²
KIND_PACKAGE = "package"  # khối lượng tính theo gói (trục đứng)
SOURCE_MANUAL = "manual"
SOURCE_COMPUTED = "computed"
SOURCE_MISSING = "missing"

ERR_START_DATE = "START_DATE_INVALID"
ERR_HOLIDAY = "HOLIDAY_INVALID"
ERR_PRODUCTIVITY = "PRODUCTIVITY_INVALID"
ERR_PEOPLE = "PEOPLE_INVALID"
ERR_VERTICAL = "VERTICAL_DAYS_INVALID"
ERR_MANUAL_DAYS = "MANUAL_DAYS_INVALID"
ERR_QUANTITY = "QUANTITY_INVALID"
ERR_QUANTITY_KIND = "QUANTITY_KIND_INVALID"
ERR_DAYS_ZERO = "DAYS_ZERO"
ERR_DAYS_TOO_LARGE = "DAYS_TOO_LARGE"
ERR_PRED_MISSING = "PREDECESSOR_MISSING"
ERR_PRED_SELF = "PREDECESSOR_SELF"
ERR_PRED_CYCLE = "PREDECESSOR_CYCLE"
ERR_DATE_RANGE = "DATE_OUT_OF_RANGE"

MAX_DAYS = 36500  # số ngày tối đa của một bước (khoảng 140 năm làm việc), chặn vòng lặp và tràn lịch
TOO_LARGE = MAX_DAYS + 1  # dấu "quá lớn" của số ngày tính từ nhân lực
CEIL_SCALE = 1e9  # làm tròn 9 chữ số thập phân trước khi lên, như ROUND(x, 9) trong công thức Excel
FIRST_DAY = date(1900, 1, 1).toordinal()
LAST_DAY = date(9999, 12, 31).toordinal()

BLANK, VALID, BAD = "blank", "ok", "bad"
_NUMBER = re.compile(r"[+-]?[0-9]+(\.[0-9]+)?")
_ISO_DATE = re.compile(r"([0-9]{4})-([0-9]{2})-([0-9]{2})")


@dataclass(frozen=True)
class Labor:
    """Nhân lực một bộ môn: năng suất m²/người/ngày và số người (nguyên > 0)."""

    productivity: Raw = None
    people: Raw = None


@dataclass(frozen=True)
class RoadmapStep:
    """Một bước của lộ trình. `predecessor` là số thứ tự (từ 1) của bước đứng trước, như cột H của LO_TRINH."""

    quantity: Raw = None
    quantity_kind: str | None = None  # KIND_AREA | KIND_PACKAGE
    disciplines: tuple[str, ...] = ()
    manual_days: Raw = None
    predecessor: Raw = None


@dataclass(frozen=True)
class RoadmapInput:
    start_date: str | None = None  # yyyy-mm-dd; trống thì mọi ngày trống
    holidays: tuple[str, ...] = ()
    steps: tuple[RoadmapStep, ...] = ()
    labor: Mapping[str, Labor] = field(default_factory=dict)  # bộ môn -> nhân lực
    vertical_days_per_package: Raw = None  # ngày công một gói trục đứng, ≥ 0


@dataclass(frozen=True)
class RoadmapError:
    code: str
    field: str  # đường dẫn trường theo khuôn JSON của đầu vào, ví dụ steps[2].manualDays
    message: str
    step: int | None = None  # số thứ tự bước (từ 1) nếu lỗi thuộc một bước


@dataclass(frozen=True)
class StepSchedule:
    no: int  # số thứ tự bước, từ 1
    days_from_labor: int | None
    days_effective: int | None
    days_source: str  # SOURCE_MANUAL | SOURCE_COMPUTED | SOURCE_MISSING
    start: str | None  # yyyy-mm-dd
    end: str | None


@dataclass(frozen=True)
class RoadmapResult:
    steps: tuple[StepSchedule, ...]
    finish_date: str | None  # ngày kết thúc muộn nhất
    total_days: int | None  # tổng số ngày hiệu lực các bước (như ô Cộng của cột G)
    span_calendar_days: int | None  # số ngày lịch từ ngày bắt đầu đến ngày hoàn thành, gồm cả hai đầu
    errors: tuple[RoadmapError, ...]


def ceil_robust(x: float) -> int:
    """Làm tròn lên bền với sai số dấu phẩy động, như ROUNDUP(ROUND(x, 9), 0) của Excel (x ≥ 0):
    21 / (0,7 × 1) = 30,000000000000004 ra 30 chứ không ra 31."""
    scaled = x * CEIL_SCALE
    if not math.isfinite(scaled):
        return math.ceil(x)
    return math.ceil(math.floor(scaled + 0.5) / CEIL_SCALE)


def _number(raw: Raw) -> tuple[str, float]:
    """Đọc một ô nhập: trống, số hợp lệ hữu hạn, hoặc sai (chữ, NaN, vô cực, kiểu lạ, True/False)."""
    if raw is None or isinstance(raw, bool):
        return (BLANK if raw is None else BAD), 0.0
    if isinstance(raw, str):
        text = raw.strip()
        if text == "":
            return BLANK, 0.0
        if _NUMBER.fullmatch(text) is None:
            return BAD, 0.0
        raw = text
    try:
        value = float(raw)
    except (OverflowError, ValueError, TypeError):
        return BAD, 0.0
    return (VALID, value) if math.isfinite(value) else (BAD, 0.0)


def _day(raw: object) -> tuple[str, int]:
    """Đọc ngày yyyy-mm-dd (từ năm 1900) thành số thứ tự ngày; ngày không có trên lịch (30/02) là sai."""
    if raw is None:
        return BLANK, 0
    if not isinstance(raw, str):
        return BAD, 0
    text = raw.strip()
    if text == "":
        return BLANK, 0
    found = _ISO_DATE.fullmatch(text)
    if found is None:
        return BAD, 0
    try:
        day = date(int(found[1]), int(found[2]), int(found[3])).toordinal()
    except ValueError:
        return BAD, 0
    return (VALID, day) if day >= FIRST_DAY else (BAD, 0)


def _iso(day: int) -> str:
    return date.fromordinal(day).isoformat()


def add_weekdays(day: int, count: int) -> int:
    """Tiến `count` (≥ 1) ngày thứ hai–thứ sáu kể từ `day` (số thứ tự ngày); thứ bảy, chủ nhật đếm như sát sau thứ sáu."""
    weekday = (day - 1) % 7  # thứ hai = 0
    total = min(weekday, 4) + count
    return day - weekday + 7 * (total // 5) + total % 5


def _workday(day: int, count: int, holidays: tuple[int, ...]) -> int:
    """WORKDAY(day, count, holidays) với count ≥ 0; `holidays` tăng dần, chỉ gồm ngày thứ hai–thứ sáu."""
    if count == 0:
        return day
    target = add_weekdays(day, count)
    for holiday in holidays:
        if holiday <= day:
            continue
        if holiday > target:
            break
        target = add_weekdays(target, 1)
    return target


def _err(code: str, where: str, message: str, step: int | None = None) -> RoadmapError:
    return RoadmapError(code, where, message, step)


def _start_day(raw: object, errors: list[RoadmapError]) -> int | None:
    state, day = _day(raw)
    if state == BAD:
        errors.append(_err(ERR_START_DATE, "startDate", "ngày bắt đầu phải là ngày có thật dạng yyyy-mm-dd, từ năm 1900"))
    return day if state == VALID else None


def _holiday_days(raw: Iterable[object], errors: list[RoadmapError]) -> tuple[int, ...]:
    """Ngày nghỉ hợp lệ rơi vào thứ hai–thứ sáu, bỏ trùng, tăng dần; ngày sai báo lỗi và bị bỏ."""
    days: set[int] = set()
    for index, item in enumerate(raw):
        state, day = _day(item)
        if state == BAD:
            errors.append(_err(ERR_HOLIDAY, f"holidays[{index}]", "ngày nghỉ phải là ngày có thật dạng yyyy-mm-dd, từ năm 1900"))
        elif state == VALID and (day - 1) % 7 < 5:
            days.add(day)
    return tuple(sorted(days))


def _labor_table(labor: Mapping[str, Labor], errors: list[RoadmapError]) -> dict[str, tuple[float | None, int | None]]:
    """Bộ môn -> (năng suất, số người); ô trống hoặc sai thành None (ô sai còn báo lỗi)."""
    table: dict[str, tuple[float | None, int | None]] = {}
    for code in sorted(labor):
        entry = labor[code]
        p_state, productivity = _number(entry.productivity)
        if p_state == BAD or (p_state == VALID and productivity <= 0):
            errors.append(_err(ERR_PRODUCTIVITY, f"labor.{code}.productivity", "năng suất phải là số lớn hơn 0"))
            p_state = BAD
        n_state, people = _number(entry.people)
        if n_state == BAD or (n_state == VALID and (people <= 0 or not people.is_integer())):
            errors.append(_err(ERR_PEOPLE, f"labor.{code}.people", "số người phải là số nguyên lớn hơn 0"))
            n_state = BAD
        table[code] = (productivity if p_state == VALID else None, int(people) if n_state == VALID else None)
    return table


def _vertical_days(raw: Raw, errors: list[RoadmapError]) -> float | None:
    state, value = _number(raw)
    if state == BAD or (state == VALID and value < 0):
        errors.append(_err(ERR_VERTICAL, "verticalDaysPerPackage", "ngày công một gói trục đứng phải là số không âm"))
        return None
    return value if state == VALID else None


def _ceil_days(x: float) -> int:
    """Làm tròn lên số ngày; số quá lớn hoặc không hữu hạn trả TOO_LARGE để không tràn."""
    if not math.isfinite(x) or x > TOO_LARGE:
        return TOO_LARGE
    return min(ceil_robust(x), TOO_LARGE)


def _labor_days(step: RoadmapStep, k: int, table: dict[str, tuple[float | None, int | None]],
                vertical: float | None, errors: list[RoadmapError]) -> int | None:
    """Số ngày tính từ nhân lực của bước thứ k (từ 0); None khi thiếu bất kỳ số nào cần dùng."""
    state, quantity = _number(step.quantity)
    if state == BLANK:
        return None
    if state == BAD or quantity < 0:
        errors.append(_err(ERR_QUANTITY, f"steps[{k}].quantity", "khối lượng phải là số không âm", k + 1))
        return None
    if step.quantity_kind not in (KIND_AREA, KIND_PACKAGE):
        errors.append(_err(ERR_QUANTITY_KIND, f"steps[{k}].quantityKind", "loại khối lượng phải là area (m²) hoặc package (gói)", k + 1))
        return None
    parts: list[int] = []
    for code in step.disciplines:
        productivity, people = table.get(code, (None, None))
        if people is None:
            return None
        if step.quantity_kind == KIND_AREA:
            if productivity is None:
                return None
            parts.append(_ceil_days(quantity / (productivity * people)))
        else:
            if vertical is None:
                return None
            parts.append(_ceil_days(quantity * vertical / people))
    return max(parts) if parts else None


def _effective_days(step: RoadmapStep, labor_days: int | None, k: int, errors: list[RoadmapError]) -> tuple[int | None, str]:
    """Số ngày hiệu lực và nguồn: nhập tay đè số tính; nhập tay sai thì bước không có số ngày (không lùi về số tính)."""
    state, manual = _number(step.manual_days)
    if state != BLANK:
        if state == VALID and manual.is_integer() and 1 <= manual <= MAX_DAYS:
            return int(manual), SOURCE_MANUAL
        errors.append(_err(ERR_MANUAL_DAYS, f"steps[{k}].manualDays", f"số ngày nhập tay phải là số nguyên từ 1 đến {MAX_DAYS}", k + 1))
        return None, SOURCE_MISSING
    if labor_days is None:
        return None, SOURCE_MISSING
    if labor_days == 0:
        errors.append(_err(ERR_DAYS_ZERO, f"steps[{k}].quantity", "số ngày tính từ nhân lực bằng 0 (khối lượng hoặc ngày công bằng 0): nhập tay số ngày từ 1", k + 1))
        return None, SOURCE_MISSING
    if labor_days > MAX_DAYS:
        errors.append(_err(ERR_DAYS_TOO_LARGE, f"steps[{k}].quantity", f"số ngày tính từ nhân lực vượt {MAX_DAYS}: kiểm khối lượng, năng suất, số người", k + 1))
        return None, SOURCE_MISSING
    return labor_days, SOURCE_COMPUTED


def _read_predecessors(steps: Sequence[RoadmapStep], errors: list[RoadmapError]) -> tuple[list[int | None], list[bool]]:
    """Chỉ số (từ 0) bước đứng trước dùng được; `blocked` = có nhập bước đứng trước nhưng không dùng được."""
    parent: list[int | None] = [None] * len(steps)
    blocked = [False] * len(steps)
    for k, step in enumerate(steps):
        state, value = _number(step.predecessor)
        if state == BLANK:
            continue
        where = f"steps[{k}].predecessor"
        if state == BAD or not value.is_integer() or not 1 <= value <= len(steps):
            errors.append(_err(ERR_PRED_MISSING, where, "bước đứng trước phải là số thứ tự của một bước có trong bảng", k + 1))
            blocked[k] = True
        elif int(value) == k + 1:
            errors.append(_err(ERR_PRED_SELF, where, "bước không thể đứng sau chính nó", k + 1))
            blocked[k] = True
        else:
            parent[k] = int(value) - 1
    return parent, blocked


def _cut_cycles(parent: list[int | None], blocked: list[bool], errors: list[RoadmapError]) -> None:
    """Tìm các bước nằm trên vòng đứng-trước, báo lỗi mỗi bước một lần, rồi cắt vòng để các bước còn lại xếp được."""
    state = [0] * len(parent)  # 0 chưa thăm, 1 đang trên đường đi, 2 xong
    on_cycle = [False] * len(parent)
    for first in range(len(parent)):
        if state[first]:
            continue
        path: list[int] = []
        k: int | None = first
        while k is not None and state[k] == 0:
            state[k] = 1
            path.append(k)
            k = parent[k]
        if k is not None and state[k] == 1:
            for member in path[path.index(k):]:
                on_cycle[member] = True
        for visited in path:
            state[visited] = 2
    for k, flag in enumerate(on_cycle):
        if flag:
            errors.append(_err(ERR_PRED_CYCLE, f"steps[{k}].predecessor", "các bước đứng trước nhau tạo thành vòng", k + 1))
            blocked[k] = True
            parent[k] = None


def _place_one(k: int, parent: list[int | None], blocked: list[bool], days: list[int | None], start: int | None,
               holidays: tuple[int, ...], begin: list[int | None], finish: list[int | None], overflow: list[bool]) -> None:
    """Xếp một bước, biết bước đứng trước đã xếp. Công thức ô I và J của LO_TRINH."""
    p = parent[k]
    if blocked[k] or start is None:
        first = None
    elif p is None:
        first = start
    else:
        first = None if finish[p] is None else _workday(finish[p], 1, holidays)
    last = None
    if first is not None and first > LAST_DAY:
        first, overflow[k] = None, True
    if first is not None and days[k] is not None:
        last = _workday(first, days[k] - 1, holidays)
        if last > LAST_DAY:
            last, overflow[k] = None, True
    begin[k], finish[k] = first, last


def _place(parent: list[int | None], blocked: list[bool], days: list[int | None], start: int | None,
           holidays: tuple[int, ...]) -> tuple[list[int | None], list[int | None], list[bool]]:
    """Xếp mọi bước theo thứ tự phụ thuộc (không đệ quy; vòng đã bị cắt)."""
    n = len(parent)
    begin: list[int | None] = [None] * n
    finish: list[int | None] = [None] * n
    overflow = [False] * n
    done = [False] * n
    for first in range(n):
        stack = [first]
        while stack:
            k = stack[-1]
            p = parent[k]
            if done[k]:
                stack.pop()
            elif p is not None and not done[p]:
                stack.append(p)
            else:
                _place_one(k, parent, blocked, days, start, holidays, begin, finish, overflow)
                done[k] = True
                stack.pop()
    return begin, finish, overflow


def compute_roadmap(inp: RoadmapInput) -> RoadmapResult:
    """Tính lộ trình. Không ném ngoại lệ vì đầu vào sai: lỗi nằm ở `errors`, ô sai coi như trống."""
    errors: list[RoadmapError] = []
    start = _start_day(inp.start_date, errors)
    holidays = _holiday_days(inp.holidays, errors)
    table = _labor_table(inp.labor, errors)
    vertical = _vertical_days(inp.vertical_days_per_package, errors)
    labor_days: list[int | None] = []
    days: list[int | None] = []
    sources: list[str] = []
    for k, step in enumerate(inp.steps):
        computed = _labor_days(step, k, table, vertical, errors)
        effective, source = _effective_days(step, computed, k, errors)
        labor_days.append(computed if computed is not None and computed <= MAX_DAYS else None)
        days.append(effective)
        sources.append(source)
    parent, blocked = _read_predecessors(inp.steps, errors)
    _cut_cycles(parent, blocked, errors)
    begin, finish, overflow = _place(parent, blocked, days, start, holidays)
    for k, flag in enumerate(overflow):
        if flag:
            errors.append(_err(ERR_DATE_RANGE, f"steps[{k}]", "ngày tính ra vượt năm 9999", k + 1))
    rows = tuple(
        StepSchedule(k + 1, labor_days[k], days[k], sources[k], None if begin[k] is None else _iso(begin[k]),
                     None if finish[k] is None else _iso(finish[k]))
        for k in range(len(inp.steps))
    )
    ends = [e for e in finish if e is not None]
    given = [d for d in days if d is not None]
    last_day = max(ends) if ends else None
    span = last_day - start + 1 if last_day is not None and start is not None else None
    return RoadmapResult(rows, None if last_day is None else _iso(last_day), sum(given) if given else None, span, tuple(errors))


def add_workdays(start: str, count: int, holidays: Iterable[str] = ()) -> str | None:
    """WORKDAY(start, count, holidays) trên chuỗi yyyy-mm-dd (count ≥ 0); start sai thì None, ngày nghỉ sai bị bỏ."""
    if count < 0:
        raise ValueError(f"count = {count}: số ngày làm việc phải ≥ 0.")
    state, day = _day(start)
    if state != VALID:
        return None
    result = _workday(day, count, _holiday_days(holidays, []))
    return _iso(result) if result <= LAST_DAY else None


def roadmap_input_from_dict(raw: Mapping[str, object]) -> RoadmapInput:
    """Đọc đầu vào theo khuôn JSON dùng chung với bản JavaScript (startDate, holidays, steps, labor, verticalDaysPerPackage)."""
    steps = tuple(
        RoadmapStep(quantity=s.get("quantity"), quantity_kind=s.get("quantityKind"), disciplines=tuple(s.get("disciplines") or ()),
                    manual_days=s.get("manualDays"), predecessor=s.get("predecessor"))
        for s in (raw.get("steps") or ())
    )
    labor = {code: Labor(productivity=(v or {}).get("productivity"), people=(v or {}).get("people")) for code, v in (raw.get("labor") or {}).items()}
    return RoadmapInput(start_date=raw.get("startDate"), holidays=tuple(raw.get("holidays") or ()), steps=steps, labor=labor,
                        vertical_days_per_package=raw.get("verticalDaysPerPackage"))


def roadmap_result_to_dict(result: RoadmapResult) -> dict[str, object]:
    """Kết quả theo khuôn JSON của bản JavaScript (computeRoadmap)."""
    return {
        "steps": [{"no": s.no, "daysFromLabor": s.days_from_labor, "daysEffective": s.days_effective, "daysSource": s.days_source,
                   "start": s.start, "end": s.end} for s in result.steps],
        "finishDate": result.finish_date,
        "totalDays": result.total_days,
        "spanCalendarDays": result.span_calendar_days,
        "errors": [{"code": e.code, "field": e.field, "message": e.message, "step": e.step} for e in result.errors],
    }


# ---------------------------------------------------------------- phần thêm cho trang web (T39b)
# Bản Python của các hàm cùng tên (camelCase) trong web/core/bao-gia-core.js; hai bản phải trùng nhau.
ERR_REPEAT_FACTOR = "REPEAT_FACTOR_INVALID"
SOURCE_TOTAL_AREA = "tong_dt"  # khối lượng = tổng diện tích sàn mọi tầng
SOURCE_BLOCK_AREA = "dt_khoi"  # khối lượng = tổng diện tích sàn các tầng của một khối
SOURCE_PRICE = "don_gia"  # khối lượng = giá trị một mã đơn giá (ví dụ số gói trục đứng)


@dataclass(frozen=True)
class RepeatFactorCheck:
    state: str  # BLANK | VALID | BAD
    value: float | None
    error: RoadmapError | None


def check_repeat_factor(raw: Raw) -> RepeatFactorCheck:
    """Hệ số lặp của lịch chi tiết: trống là hợp lệ, số thì phải trong [0, 1]; không dùng để tính ngày ở lộ trình này."""
    state, value = _number(raw)
    if state == BAD or (state == VALID and not 0 <= value <= 1):
        return RepeatFactorCheck(BAD, None, _err(ERR_REPEAT_FACTOR, "repeatFactor", "hệ số lặp phải là số từ 0 đến 1"))
    return RepeatFactorCheck(state, value if state == VALID else None, None)


def format_date(iso: object) -> str:
    """'2027-01-04' → '04/01/2027'; ngày trống hoặc sai trả chuỗi rỗng."""
    state, day = _day(iso)
    if state != VALID:
        return ""
    d = date.fromordinal(day)
    return f"{d.day:02d}/{d.month:02d}/{d.year:04d}"


def calendar_days_between(start: object, end: object) -> int | None:
    """Số ngày lịch từ `start` đến `end` (cùng ngày = 0, `end` trước `start` là số âm); một trong hai ngày sai thì None."""
    first, last = _day(start), _day(end)
    if first[0] != VALID or last[0] != VALID:
        return None
    return last[1] - first[1]


def _plain_sum(values: Iterable[float]) -> float:
    """Cộng từng số theo thứ tự như bản JavaScript (sum() của Python 3.12 cộng bù sai số nên có thể lệch một bit)."""
    total = 0.0
    for value in values:
        total += value
    return total


def roadmap_quantity(source: Mapping[str, object] | None, floors: Sequence[Mapping[str, object]], prices: Mapping[str, float]) -> float | None:
    """Khối lượng một bước theo nguồn khai trong dữ liệu dự án; `floors` có `khoi` và `dt_san` (khuôn dữ liệu web), `prices` là đơn giá hiện hành.
    Nguồn None thì bước không có khối lượng. Nguồn lạ, khối không có tầng nào, mã đơn giá không có đều là lỗi (không đoán)."""
    if source is None:
        return None
    kind = source.get("loai")
    if kind == SOURCE_TOTAL_AREA:
        return _plain_sum(float(f["dt_san"]) for f in floors)
    if kind == SOURCE_BLOCK_AREA:
        areas = [float(f["dt_san"]) for f in floors if f.get("khoi") == source.get("khoi")]
        if not areas:
            raise ValueError(f"nguon_kl.khoi = {source.get('khoi')!r}: dự án không có tầng nào thuộc khối này")
        return _plain_sum(areas)
    if kind == SOURCE_PRICE:
        code = source.get("ma")
        if not isinstance(code, str) or code not in prices:
            raise ValueError(f"nguon_kl.ma = {code!r}: dự án không có mã đơn giá này")
        return float(prices[code])
    raise ValueError(f"nguon_kl.loai = {kind!r}: chỉ nhận {SOURCE_TOTAL_AREA}, {SOURCE_BLOCK_AREA}, {SOURCE_PRICE}")
