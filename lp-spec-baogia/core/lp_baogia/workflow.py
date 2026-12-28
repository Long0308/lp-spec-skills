# -*- coding: utf-8 -*-
"""workflow — chạy cả chuỗi bước của skill bằng một lệnh, có dấu vân đầu vào để bỏ qua bước không đổi.

Mỗi bước là DỮ LIỆU (`StepDef`, dataclass frozen): lệnh con, bước nó cần, đầu vào, đầu ra, dấu hiệu
bắt buộc trong đầu ra, mã thoát nghĩa là "bị chặn". Bộ chạy:
  1. tính dấu vân sha256 của đầu vào bước (nội dung từng tệp + lệnh + dấu vân các bước nó cần) NGAY
     TRƯỚC khi tới bước (đầu ra của bước trước khi ấy đã có);
  2. so với `workflow_state.json` trong thư mục làm việc: dấu vân không đổi, lần trước xanh, đầu ra còn
     đủ và không bước nào nó cần vừa chạy lại -> "bỏ qua"; ngược lại chạy;
  3. bước đỏ thì dừng chuỗi; bước bị chặn (thiếu dữ liệu, không chạy được) không tính là hỏng;
  4. ghi `workflow_state.json` sau từng bước và nối một lượt vào `workflow_run.json`.
Mã thoát của cả chuỗi: 0 mọi bước chạy/bỏ qua · 1 có bước đỏ · 2 có bước bị chặn mà không bước nào đỏ.

Chỉ dùng thư viện chuẩn; không biết tên dự án nào (mã dự án là tham số). Mọi tệp ghi nằm trong thư mục
làm việc `run_dir`; tiến trình con chạy với PYTHONDONTWRITEBYTECODE=1 để không để rác trong cây skill.

Khai báo đầu vào (chuỗi "loại:giá trị", đường dẫn tương đối so với thư mục skill, được thay {code} ...):
  file:<đường dẫn>                 một tệp
  glob:<mẫu>                       mọi tệp khớp mẫu (bỏ __pycache__), vd core/lp_baogia/**/*.py
  jsonpaths:<tệp json>::<a.b[].c>  các chuỗi đường dẫn đọc từ một tệp JSON (vd các tệp Excel nguồn)
  envfile:<TÊN_BIẾN>               tệp mà biến môi trường trỏ tới (không đặt biến thì bỏ qua)
  outfile:<mã bước>                mọi đầu ra của một bước khác trong thư mục làm việc
  tree:<thư mục>                   danh sách tệp của thư mục kèm kích thước và mtime (KHÔNG băm nội dung: gói hồ sơ nặng cả trăm MB)
Thay thế trong lệnh và đường dẫn: {python} {skill} {run} {code} {option} {hoso} (gói hồ sơ khai bằng --ho-so).
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
import time
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

SCHEMA_VERSION = 1
STATE_FILE = "workflow_state.json"
RUN_FILE = "workflow_run.json"
LOG_DIR = "logs"
TAIL_LINES = 20

# Trạng thái của một bước trong một lượt chạy (giá trị lưu trong JSON, tên hiển thị ở STATUS_LABEL).
RAN, SKIPPED, FAILED, BLOCKED, NOT_RUN = "chay", "bo_qua", "do", "bi_chan", "chua_chay"
STATUS_LABEL: dict[str, str] = {RAN: "chạy", SKIPPED: "bỏ qua", FAILED: "đỏ", BLOCKED: "bị chặn", NOT_RUN: "chưa chạy"}

EXIT_OK, EXIT_RED, EXIT_BLOCKED = 0, 1, 2
EXIT_TIMEOUT, EXIT_NOT_FOUND = 124, 127


class WorkflowError(Exception):
    """Sai khai báo hoặc sai tham số (bước lạ, khoảng bước ngược, bước cần bước đứng sau)."""


# ---------------------------------------------------------------------------
# Dữ liệu
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class StepDef:
    """Định nghĩa một bước. Mọi trường là dữ liệu; không có hàm."""

    step_id: str
    title: str
    argv: tuple[str, ...]
    needs: tuple[str, ...] = ()
    inputs: tuple[str, ...] = ()
    outputs: tuple[str, ...] = ()
    must_match: tuple[str, ...] = ()
    blocked_exit_codes: tuple[tuple[int, str], ...] = ()
    optional: bool = False
    keep_outputs: bool = False
    uses_excel: bool = False  # mở phiên Excel thật: khi chạy song song, mỗi lúc chỉ một bước loại này
    needs_dossier: bool = False  # cần gói hồ sơ (--ho-so); chưa khai thì bước "bị chặn", không đỏ, không chặn bước khác
    timeout_seconds: int = 1200


@dataclass(frozen=True)
class WorkflowContext:
    """Nơi chạy: thư mục skill, thư mục làm việc (--ra), mã dự án, phương án cho bước xếp lịch."""

    skill_root: Path
    run_dir: Path
    code: str
    option: int = 1
    python: str = sys.executable
    dossier: Path | None = None  # thư mục gói hồ sơ bản vẽ (--ho-so)


@dataclass(frozen=True)
class ExecResult:
    exit_code: int
    output: str


@dataclass(frozen=True)
class StepResult:
    step_id: str
    status: str
    seconds: float
    exit_code: int | None
    reason: str
    tail: tuple[str, ...] = ()


@dataclass(frozen=True)
class WorkflowResult:
    results: tuple[StepResult, ...]
    exit_code: int
    wall_seconds: float = 0.0  # thời gian thật từ đầu tới cuối (chạy song song thì nhỏ hơn tổng giây các bước)


Executor = Callable[[Sequence[str], Path, Mapping[str, str], int], ExecResult]
LogFn = Callable[[str], None]


# ---------------------------------------------------------------------------
# Chuỗi bước của skill (dữ liệu)
# ---------------------------------------------------------------------------
_CORE = "glob:core/lp_baogia/**/*.py"
DEFAULT_STEPS: tuple[StepDef, ...] = (
    StepDef(
        step_id="quet", title="Quét gói hồ sơ bản vẽ",
        argv=("{python}", "{skill}/scripts/quet_ho_so.py", "{hoso}", "--ra", "{run}/quet"),
        inputs=("tree:{hoso}", "file:core/lp_baogia/drawings.py", "file:core/lp_baogia/__init__.py", "file:scripts/quet_ho_so.py"),
        outputs=("quet/so_dang_ky.json", "quet/so_dang_ky.md"), needs_dossier=True, timeout_seconds=1800),
    StepDef(
        step_id="trich", title="Trích Excel nguồn",
        argv=("{python}", "{skill}/scripts/trich_excel.py", "--du-an", "{code}", "--ra", "{run}/trich"),
        inputs=("jsonpaths:du_an/{code}_nguon.json::nguon[].tep", "file:du_an/{code}_nguon.json",
                "file:core/lp_baogia/extract_excel.py", "file:scripts/trich_excel.py"),
        outputs=("trich/trich.json", "trich/trich.md"), timeout_seconds=300),
    StepDef(
        step_id="kiem_trich", title="Kiểm bản trích",
        argv=("{python}", "{skill}/scripts/kiem_trich.py", "--du-an", "{code}", "--trich", "{run}/trich"),
        needs=("trich",),
        inputs=("outfile:trich", "file:du_an/{code}_nguon.json", "file:scripts/kiem_trich.py", "file:core/lp_baogia/extract_excel.py",
                "file:web/data/{code}.js", "file:references/dieu-khoan-va-don-gia.md"),
        outputs=("logs/kiem_trich.log",), must_match=(r"KẾT QUẢ: ĐẠT",), timeout_seconds=120),
    StepDef(
        step_id="dung", title="Dựng Excel báo giá",
        argv=("{python}", "{skill}/scripts/lap_bao_gia.py", "--du-an", "{code}", "--ra", "{run}/{code}_bao_gia.xlsx"),
        needs=("kiem_trich",),
        inputs=(_CORE, "file:du_an/{code}.py", "file:scripts/lap_bao_gia.py", "glob:assets/*", "envfile:LP_LOGO"),
        outputs=("{code}_bao_gia.xlsx",), timeout_seconds=600),
    StepDef(
        step_id="tinh_lai", title="Excel tính lại và lưu",
        argv=("powershell", "-NoProfile", "-File", "{skill}/scripts/tinh_lai.ps1", "-Path", "{run}/{code}_bao_gia.xlsx", "-Luu"),
        needs=("dung",), inputs=("file:scripts/tinh_lai.ps1",),
        outputs=("{code}_bao_gia.xlsx",), keep_outputs=True,  # Excel lưu đè chính tệp vừa dựng
        must_match=(r"SO_O_LOI=0\b", r"DA_LUU"), uses_excel=True, timeout_seconds=900),
    StepDef(
        step_id="cong", title="Cổng G1–G6",
        argv=("{python}", "{skill}/scripts/kiem_bao_gia.py", "{run}/{code}_bao_gia.xlsx"),
        needs=("tinh_lai",),
        inputs=("outfile:tinh_lai", "file:scripts/kiem_bao_gia.py", "file:core/lp_baogia/gate.py"),
        outputs=("logs/cong.log",), must_match=(r"KẾT QUẢ: ĐẠT",), timeout_seconds=300),
    StepDef(
        step_id="luat", title="Kiểm luật tự sửa tay",
        argv=("{python}", "{skill}/scripts/kiem_luat.py", "{run}/{code}_bao_gia.xlsx"),
        needs=("cong",),
        inputs=("outfile:tinh_lai", _CORE, "glob:du_an/*.py", "glob:scripts/*.py", "file:README.md",
                "file:references/GUIDELINE.md", "file:SKILL.md"),
        outputs=("logs/luat.log",), must_match=(r"KẾT QUẢ: ĐẠT",), timeout_seconds=300),
    StepDef(
        step_id="nhap_sai", title="Thử sai mọi ô nhập (Excel thật, không lưu)",
        argv=("{python}", "{skill}/scripts/kiem_nhap_sai.py", "{run}/{code}_bao_gia.xlsx"),
        needs=("cong",),
        inputs=("outfile:tinh_lai", "file:scripts/kiem_nhap_sai.py", "file:core/lp_baogia/bad_input.py"),
        outputs=("logs/nhap_sai.log",), must_match=(r"KẾT QUẢ: ĐẠT",), uses_excel=True, timeout_seconds=600),
    StepDef(
        step_id="kich_ban", title="Kịch bản nghiệm thu trên Excel (số tính tay)",
        argv=("{python}", "{skill}/scripts/kiem_kich_ban.py", "--du-an", "{code}", "{run}/{code}_bao_gia.xlsx"),
        needs=("cong",),
        inputs=("outfile:tinh_lai", "file:scripts/kiem_kich_ban.py", "file:du_an/{code}_kich_ban.json"),
        outputs=("logs/kich_ban.log",), must_match=(r"KẾT QUẢ: ĐẠT",), uses_excel=True, timeout_seconds=300),
    StepDef(
        step_id="ban_gui", title="Tách bản gửi Chủ đầu tư",
        argv=("{python}", "{skill}/scripts/xuat_ban_gui.py", "--du-an", "{code}", "--tu", "{run}/{code}_bao_gia.xlsx",
              "--ra", "{run}/ban_gui/{code}_gui_cdt.xlsx"),
        needs=("luat", "nhap_sai", "kich_ban"),
        inputs=("outfile:tinh_lai", "file:scripts/xuat_ban_gui.py", "file:core/lp_baogia/client_edition.py", "file:du_an/{code}.py"),
        outputs=("ban_gui/{code}_gui_cdt.xlsx",), must_match=(r"BẢN GỬI",), timeout_seconds=300),
    StepDef(
        step_id="web", title="Xuất dữ liệu web",
        argv=("{python}", "{skill}/scripts/xuat_web.py", "--du-an", "{code}", "--ra", "{run}/web/{code}.js"),
        needs=("kiem_trich",),
        inputs=(_CORE, "file:du_an/{code}.py", "file:scripts/xuat_web.py"),
        outputs=("web/{code}.js",), timeout_seconds=120),
    StepDef(
        step_id="web_thu", title="Thử web: lõi JS, đối chiếu Python, trình duyệt không đầu",
        argv=("node", "{skill}/web/tests-trinh-duyet/chay.js"),
        needs=("kiem_trich",),
        inputs=("glob:web/core/*.js", "glob:web/app/*", "glob:web/data/*.js", "file:web/index.html", "glob:web/tests-trinh-duyet/*",
                "file:core/lp_baogia/payment_logic.py"),
        outputs=("logs/web_thu.log",), must_match=(r"KẾT QUẢ: ĐẠT",), optional=True, timeout_seconds=600),
    StepDef(
        step_id="dong_goi", title="Đóng trang web thành một tệp",
        argv=("{python}", "{skill}/scripts/dong_goi_web.py", "--du-an", "{code}", "--du-lieu", "{run}/web/{code}.js",
              "--ra", "{run}/web/{code}_bao_gia.html", "--ghi-de"),
        needs=("web",),
        inputs=("outfile:web", "glob:web/core/*.js", "glob:web/app/*", "file:web/index.html", "glob:web/vendor/*",
                "file:core/lp_baogia/web_bundle.py", "file:scripts/dong_goi_web.py"),
        outputs=("web/{code}_bao_gia.html",), must_match=(r"da ghi",), timeout_seconds=120),
    StepDef(
        step_id="doi_chieu", title="Đối chiếu tổng: file nội bộ, bản gửi, web",
        argv=("{python}", "{skill}/scripts/doi_chieu_tong.py", "--du-an", "{code}", "--noi-bo", "{run}/{code}_bao_gia.xlsx",
              "--ban-gui", "{run}/ban_gui/{code}_gui_cdt.xlsx", "--du-lieu-web", "{run}/web/{code}.js",
              "--trang-web", "{run}/web/{code}_bao_gia.html"),
        needs=("ban_gui", "dong_goi"),
        inputs=("outfile:tinh_lai", "outfile:ban_gui", "outfile:web", "outfile:dong_goi", "file:web/data/{code}.js",
                "file:core/lp_baogia/totals_check.py", "file:scripts/doi_chieu_tong.py"),
        outputs=("logs/doi_chieu.log",), must_match=(r"KẾT QUẢ: ĐẠT",), timeout_seconds=120),
    StepDef(
        step_id="lich", title="Xếp lịch lộ trình",
        argv=("{python}", "{skill}/scripts/xep_lich.py", "--du-an", "{code}", "--phuong-an", "{option}", "--ra", "{run}/lich"),
        needs=("kiem_trich",),
        inputs=(_CORE, "file:du_an/{code}.py", "file:du_an/{code}_nhan_luc.json", "file:web/data/{code}.js", "file:scripts/xep_lich.py"),
        outputs=("lich/lich.json", "lich/lich.md"),
        blocked_exit_codes=((EXIT_BLOCKED, "thiếu dữ liệu nhân lực"),), timeout_seconds=1500),
)


# ---------------------------------------------------------------------------
# Thay thế, băm tệp, khai báo đầu vào
# ---------------------------------------------------------------------------
def expand(text: str, ctx: WorkflowContext) -> str:
    """Thay {python} {skill} {run} {code} {option} {hoso}; chuỗi có {skill}, {run} hoặc {hoso} được chuẩn hoá dấu gạch chéo."""
    out = text
    dossier = "" if ctx.dossier is None else str(ctx.dossier)
    for key, value in (("{python}", ctx.python), ("{skill}", str(ctx.skill_root)), ("{run}", str(ctx.run_dir)),
                       ("{code}", ctx.code), ("{option}", str(ctx.option)), ("{hoso}", dossier)):
        out = out.replace(key, value)
    return os.path.normpath(out) if ("{skill}" in text or "{run}" in text or "{hoso}" in text) else out


def hash_file(path: Path) -> str:
    """sha256 nội dung tệp; thiếu hoặc không đọc được thì trả dấu hiệu rõ (không im lặng bỏ qua)."""
    if not path.is_file():
        return "MISSING"
    digest = hashlib.sha256()
    try:
        with path.open("rb") as handle:
            for block in iter(lambda: handle.read(1 << 20), b""):
                digest.update(block)
    except OSError as e:
        return f"UNREADABLE:{type(e).__name__}"
    return digest.hexdigest()


def _label(path: Path, ctx: WorkflowContext) -> str:
    try:
        return path.resolve().relative_to(ctx.skill_root.resolve()).as_posix()
    except (ValueError, OSError):
        return str(path)


def _json_values(data: Any, key_path: str) -> list[str]:
    """Đọc các chuỗi theo đường 'a.b[].c': token có [] duyệt từng phần tử của danh sách."""
    nodes: list[Any] = [data]
    for token in key_path.split("."):
        is_list = token.endswith("[]")
        key = token[:-2] if is_list else token
        found: list[Any] = []
        for node in nodes:
            value = node.get(key) if isinstance(node, dict) else None
            if value is None:
                continue
            found.extend(value if (is_list and isinstance(value, list)) else [value])
        nodes = found
    return [str(n) for n in nodes if not isinstance(n, (dict, list))]


def _tree_inputs(raw: str, ctx: WorkflowContext) -> dict[str, str]:
    """Danh sách tệp của một thư mục: nhãn = đường dẫn tương đối, giá trị = "kích thước:mtime_ns". Không băm nội dung.
    Bỏ tệp tạm của Office (~$…). Có thêm một mục `tree:@root` mang đường dẫn gốc, nên đổi thư mục cũng đổi dấu vân."""
    if "{hoso}" in raw and ctx.dossier is None:
        return {"tree:<chưa khai gói hồ sơ>": "NONE"}
    root = Path(expand(raw, ctx))
    if not root.is_dir():
        return {f"tree:{root}": "MISSING"}
    listing: dict[str, str] = {"tree:@root": str(root)}
    for parent, _dirs, names in os.walk(root):
        for name in names:
            if name.startswith("~$"):
                continue
            path = Path(parent) / name
            try:
                stat = path.stat()
            except OSError:
                listing[f"tree:{path.relative_to(root).as_posix()}"] = "UNREADABLE"
                continue
            listing[f"tree:{path.relative_to(root).as_posix()}"] = f"{stat.st_size}:{stat.st_mtime_ns}"
    return listing


def _from_skill(ctx: WorkflowContext, rel: str) -> Path:
    p = Path(rel)
    return p if p.is_absolute() else ctx.skill_root / p


def _inputs_for_spec(spec: str, ctx: WorkflowContext, outputs_of: Mapping[str, tuple[str, ...]]) -> dict[str, str]:
    kind, _, raw = spec.partition(":")
    if kind == "tree":
        return _tree_inputs(raw, ctx)
    value = expand(raw, ctx) if kind != "jsonpaths" else raw.replace("{code}", ctx.code)
    if kind == "file":
        path = _from_skill(ctx, value)
        return {f"file:{_label(path, ctx)}": hash_file(path)}
    if kind == "glob":
        paths = sorted(p for p in ctx.skill_root.glob(value) if p.is_file() and "__pycache__" not in p.parts)
        return {f"file:{_label(p, ctx)}": hash_file(p) for p in paths} or {f"glob:{value}": "EMPTY"}
    if kind == "envfile":
        target = os.environ.get(value)
        return {f"envfile:{value}": hash_file(Path(target))} if target else {}
    if kind == "outfile":
        if value not in outputs_of:
            raise WorkflowError(f"đầu vào '{spec}': không có bước '{value}'")
        return {f"outfile:{o}": hash_file(ctx.run_dir / expand(o, ctx)) for o in outputs_of[value]}
    if kind == "jsonpaths":
        json_rel, _, key_path = value.partition("::")
        json_path = _from_skill(ctx, json_rel)
        try:
            data = json.loads(json_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return {f"jsonpaths:{_label(json_path, ctx)}": "MISSING"}
        return {f"file:{p}": hash_file(Path(p)) for p in _json_values(data, key_path)}
    raise WorkflowError(f"khai báo đầu vào '{spec}': loại '{kind}' không hỗ trợ")


def resolve_inputs(step: StepDef, ctx: WorkflowContext, outputs_of: Mapping[str, tuple[str, ...]]) -> dict[str, str]:
    """Nhãn đầu vào -> sha256 của từng tệp (hoặc MISSING). Thứ tự khai báo không ảnh hưởng dấu vân."""
    merged: dict[str, str] = {}
    for spec in step.inputs:
        merged.update(_inputs_for_spec(spec, ctx, outputs_of))
    return dict(sorted(merged.items()))


def fingerprint(step: StepDef, ctx: WorkflowContext, inputs: Mapping[str, str], need_digests: Mapping[str, str]) -> str:
    """sha256 của: mã bước, mẫu lệnh, tham số dự án/phương án nếu lệnh dùng, phiên bản Python, đầu vào, dấu vân bước cần."""
    uses = " ".join(step.argv)
    payload = {"id": step.step_id, "argv": list(step.argv), "python": f"{sys.version_info.major}.{sys.version_info.minor}",
               "code": ctx.code, "option": ctx.option if "{option}" in uses else None,
               "inputs": dict(inputs), "needs": {n: need_digests[n] for n in sorted(step.needs)}}
    return hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()


def _digest_for(step: StepDef, ctx: WorkflowContext, digests: Mapping[str, str],
                outputs_of: Mapping[str, tuple[str, ...]]) -> tuple[dict[str, str], str]:
    inputs = resolve_inputs(step, ctx, outputs_of)
    return inputs, fingerprint(step, ctx, inputs, digests)


def step_digests(steps: Sequence[StepDef], ctx: WorkflowContext) -> dict[str, str]:
    """Dấu vân hiện tại của mọi bước theo trạng thái đĩa (không chạy gì), dùng để chẩn đoán và kiểm thử."""
    outputs_of = {s.step_id: s.outputs for s in steps}
    digests: dict[str, str] = {}
    for step in steps:
        digests[step.step_id] = _digest_for(step, ctx, digests, outputs_of)[1]
    return digests


# ---------------------------------------------------------------------------
# Tệp trạng thái và lịch sử
# ---------------------------------------------------------------------------
def _now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    os.replace(tmp, path)


def _read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def load_state(ctx: WorkflowContext) -> dict[str, Any]:
    """Trạng thái lần trước; khác dự án hoặc hỏng thì coi như chưa có."""
    state = _read_json(ctx.run_dir / STATE_FILE)
    if not isinstance(state, dict) or state.get("du_an") != ctx.code or not isinstance(state.get("buoc"), dict):
        return {"schema": SCHEMA_VERSION, "du_an": ctx.code, "buoc": {}}
    return state


# ---------------------------------------------------------------------------
# Chạy tiến trình con
# ---------------------------------------------------------------------------
def _decode(raw: bytes) -> str:
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw.decode("mbcs" if os.name == "nt" else "latin-1", errors="replace")


def run_process(argv: Sequence[str], cwd: Path, env: Mapping[str, str], timeout: int) -> ExecResult:
    """Chạy lệnh, gộp stdout và stderr theo thứ tự thời gian. Không tìm thấy lệnh -> 127, hết giờ -> 124."""
    try:
        done = subprocess.run(list(argv), cwd=str(cwd), env=dict(env), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                              stdin=subprocess.DEVNULL, timeout=timeout, check=False)
    except FileNotFoundError as e:
        return ExecResult(EXIT_NOT_FOUND, f"không chạy được lệnh {argv[0]!r}: {e}")
    except subprocess.TimeoutExpired as e:
        partial = _decode(e.stdout) if isinstance(e.stdout, bytes) else ""
        return ExecResult(EXIT_TIMEOUT, partial + f"\nhết giờ sau {timeout} giây")
    return ExecResult(done.returncode, _decode(done.stdout))


def tail_lines(output: str, count: int = TAIL_LINES) -> tuple[str, ...]:
    lines = output.rstrip().splitlines()
    return tuple(lines[-count:])


def classify(step: StepDef, result: ExecResult) -> tuple[str, str]:
    """(trạng thái, lý do) từ mã thoát và đầu ra. Bị chặn chỉ khi bước khai báo rõ mã đó hoặc là bước tuỳ chọn không chạy được."""
    for code, reason in step.blocked_exit_codes:
        if result.exit_code == code:
            return BLOCKED, reason
    crashed = result.exit_code not in (0, 1) or "Traceback (most recent call last)" in result.output
    if step.optional and result.exit_code != 0 and crashed:
        last = next((ln for ln in reversed(result.output.splitlines()) if ln.strip()), "không có đầu ra")
        return BLOCKED, f"không chạy được: {last.strip()[:160]}"
    if result.exit_code != 0:
        return FAILED, f"mã thoát {result.exit_code}"
    missing = [rx for rx in step.must_match if not re.search(rx, result.output)]
    if missing:
        return FAILED, f"mã thoát 0 nhưng đầu ra thiếu dấu hiệu bắt buộc {missing}"
    return RAN, ""


def _write_log(ctx: WorkflowContext, step: StepDef, result: ExecResult) -> None:
    path = ctx.run_dir / LOG_DIR / f"{step.step_id}.log"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(result.output, encoding="utf-8", newline="\n")


def _child_env() -> dict[str, str]:
    return {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONDONTWRITEBYTECODE": "1"}


# ---------------------------------------------------------------------------
# Quyết định chạy hay bỏ qua
# ---------------------------------------------------------------------------
def output_paths(step: StepDef, ctx: WorkflowContext) -> list[Path]:
    return [ctx.run_dir / expand(o, ctx) for o in step.outputs]


def decide(step: StepDef, digest: str, entry: Mapping[str, Any] | None, ctx: WorkflowContext, *,
           force: bool, upstream_ran: Sequence[str]) -> tuple[bool, str]:
    """(có chạy không, lý do). Chỉ bỏ qua khi mọi điều kiện cùng đúng."""
    if force:
        return True, "ép chạy (--ep)"
    if entry is None:
        return True, "chưa có trạng thái lần trước"
    if entry.get("trang_thai") != RAN:
        return True, f"lần trước không xanh ({STATUS_LABEL.get(str(entry.get('trang_thai')), '?')})"
    if upstream_ran:  # nêu trước dấu vân: dấu vân bước sau đổi theo bước trước, nhưng lý do gốc là bước trước chạy lại
        return True, f"bước trước chạy lại: {', '.join(upstream_ran)}"
    if entry.get("fingerprint") != digest:
        return True, "dấu vân đầu vào đổi"
    missing = [p.name for p in output_paths(step, ctx) if not p.exists()]
    if missing:
        return True, f"đầu ra thiếu: {missing}"
    return False, "dấu vân không đổi, đầu ra còn đủ"


def _validate(steps: Sequence[StepDef], start: str | None, end: str | None) -> tuple[int, int]:
    ids = [s.step_id for s in steps]
    if len(set(ids)) != len(ids):
        raise WorkflowError(f"mã bước trùng: {ids}")
    for i, s in enumerate(steps):
        reads = [spec.partition(":")[2] for spec in s.inputs if spec.startswith("outfile:")]  # đọc đầu ra của bước đứng sau thì vòng chạy chờ mãi
        late = [n for n in dict.fromkeys((*s.needs, *reads)) if n not in ids[:i]]
        if late:
            raise WorkflowError(f"bước '{s.step_id}' cần {late}: phải là bước đứng trước nó")
    lo = _index_of(ids, start, 0)
    hi = _index_of(ids, end, len(ids) - 1)
    if lo > hi:
        raise WorkflowError(f"--tu '{start}' đứng sau --den '{end}'")
    return lo, hi


def _index_of(ids: list[str], name: str | None, default: int) -> int:
    if name is None:
        return default
    if name in ids:
        return ids.index(name)
    if name.isdigit() and 1 <= int(name) <= len(ids):
        return int(name) - 1
    raise WorkflowError(f"không có bước '{name}' (các bước: {', '.join(ids)}; hoặc số 1–{len(ids)})")


# ---------------------------------------------------------------------------
# Chạy chuỗi
# ---------------------------------------------------------------------------
def _entry(status: str, digest: str, inputs: Mapping[str, str], seconds: float, exit_code: int | None,
           reason: str, step: StepDef) -> dict[str, Any]:
    return {"trang_thai": status, "fingerprint": digest, "dau_vao": dict(inputs), "ma_thoat": exit_code, "giay": round(seconds, 2),
            "ly_do": reason, "luc": _now(), "dau_ra": list(step.outputs)}


def _blocked_by_needs(step: StepDef, ctx: WorkflowContext, steps_by_id: Mapping[str, StepDef], outcomes: Mapping[str, StepResult],
                      state: Mapping[str, Any]) -> str | None:
    """Lý do bị chặn vì bước nó cần chưa xong; None nếu thông."""
    for need in step.needs:
        if need in outcomes:
            if outcomes[need].status in (BLOCKED, FAILED, NOT_RUN):
                return f"bước '{need}' {STATUS_LABEL[outcomes[need].status]}"
            continue
        dep = steps_by_id[need]  # nằm ngoài khoảng chạy: phải có đầu ra xanh từ lượt trước
        entry = state["buoc"].get(need)
        absent = [p.name for p in output_paths(dep, ctx) if not p.exists()]
        if entry is None or entry.get("trang_thai") != RAN or absent:
            return f"thiếu đầu ra của bước '{need}' (nằm ngoài khoảng chạy); chạy từ bước đó hoặc bỏ --tu"
    return None


def _execute(step: StepDef, ctx: WorkflowContext, executor: Executor) -> tuple[str, str, ExecResult]:
    if not step.keep_outputs:
        for path in output_paths(step, ctx):
            if path.is_file():
                path.unlink()
    for path in output_paths(step, ctx):
        path.parent.mkdir(parents=True, exist_ok=True)
    argv = [expand(token, ctx) for token in step.argv]
    result = executor(argv, ctx.skill_root, _child_env(), step.timeout_seconds)
    _write_log(ctx, step, result)
    status, reason = classify(step, result)
    return status, reason, result


def run_workflow(steps: Sequence[StepDef], ctx: WorkflowContext, *, start: str | None = None, end: str | None = None,
                 force: bool = False, dry_run: bool = False, executor: Executor = run_process, log: LogFn = lambda _: None,
                 meta: Mapping[str, Any] | None = None, workers: int = 1) -> WorkflowResult:
    """Chạy các bước từ `start` đến `end` (mã hoặc số thứ tự 1..n). `dry_run` chỉ lập kế hoạch: không chạy, không ghi tệp.
    `workers` > 1: các bước không cần nhau chạy cùng lúc (tối đa `workers` tiến trình con, mỗi lúc một bước dùng Excel); kết quả, trạng thái
    và luật dừng khi có bước đỏ như chạy tuần tự, chỉ khác là bước đang chạy dở thì được chạy nốt."""
    if workers < 1:
        raise WorkflowError(f"số tiến trình song song phải từ 1, đang là {workers}")
    lo, hi = _validate(steps, start, end)
    steps_by_id = {s.step_id: s for s in steps}
    outputs_of = {s.step_id: s.outputs for s in steps}
    state = load_state(ctx)
    started_at = _now()
    if not dry_run:
        ctx.run_dir.mkdir(parents=True, exist_ok=True)
    digests: dict[str, str] = {}
    for step in steps[:lo]:
        digests[step.step_id] = _digest_for(step, ctx, digests, outputs_of)[1]
    began = time.perf_counter()
    outcomes = _run_steps(steps, lo, hi, ctx, state, digests, outputs_of, steps_by_id, force, dry_run, executor, log, 1 if dry_run else workers)
    wall = time.perf_counter() - began
    results = tuple(outcomes[s.step_id] for s in steps[lo: hi + 1])
    code = EXIT_RED if any(r.status == FAILED for r in results) else EXIT_BLOCKED if any(r.status == BLOCKED for r in results) else EXIT_OK
    if not dry_run:
        _append_run(ctx, started_at, results, code, meta or {}, wall)
    return WorkflowResult(results, code, wall)


def _waits_for(step: StepDef, open_ids: set[str]) -> bool:
    """Bước còn phải chờ: bước nó cần, hoặc bước có đầu ra nó đọc (outfile:…), chưa có kết quả."""
    reads = {spec.partition(":")[2] for spec in step.inputs if spec.startswith("outfile:")}
    return bool((set(step.needs) | reads) & open_ids)


def _run_steps(steps: Sequence[StepDef], lo: int, hi: int, ctx: WorkflowContext, state: dict[str, Any], digests: dict[str, str],
               outputs_of: Mapping[str, tuple[str, ...]], steps_by_id: Mapping[str, StepDef], force: bool, dry_run: bool,
               executor: Executor, log: LogFn, workers: int) -> dict[str, StepResult]:
    """Vòng chạy: luồng chính quyết định, ghi trạng thái và nhật ký; luồng phụ chỉ chạy tiến trình con. `workers` = 1 thì đúng thứ tự khai báo."""
    outcomes: dict[str, StepResult] = {}
    ran: list[str] = []
    pending = list(range(lo, hi + 1))
    running: dict[Future[tuple[str, str, ExecResult, float]], tuple[int, dict[str, str], str]] = {}

    def settle(index: int, outcome: StepResult) -> None:
        outcomes[steps[index].step_id] = outcome
        name = f" {steps[index].step_id}:" if workers > 1 else ""
        log(f"    ->{name} {STATUS_LABEL[outcome.status]} ({outcome.seconds:.1f} s){': ' + outcome.reason if outcome.reason else ''}")
        if not dry_run and outcome.status in (RAN, FAILED, BLOCKED):
            _write_json(ctx.run_dir / STATE_FILE, state)

    def start_ready(pool: ThreadPoolExecutor) -> bool:
        """Xét một lượt các bước đang đợi; trả True nếu có bước vừa được quyết (cần xét lại ngay)."""
        for index in list(pending)[: 1 if workers == 1 else None]:
            step = steps[index]
            if _waits_for(step, {steps[i].step_id for i in pending if i != index} | {steps[r[0]].step_id for r in running.values()}):
                continue
            red = any(o.status == FAILED for o in outcomes.values())
            if not red and (len(running) >= workers or (step.uses_excel and any(steps[r[0]].uses_excel for r in running.values()))):
                continue
            pending.remove(index)
            inputs, digest = _digest_for(step, ctx, digests, outputs_of)
            digests[step.step_id] = digest
            log(f"[{index + 1}/{len(steps)}] {step.step_id} — {step.title}")
            if red:
                settle(index, StepResult(step.step_id, NOT_RUN, 0.0, None, "dừng chuỗi vì có bước đỏ ở trước"))
                return True
            done, reason = _plan_step(step, ctx, state, digest, steps_by_id, outcomes, ran, force, dry_run)
            if done is not None:
                settle(index, done)
                return True
            running[pool.submit(_timed_execute, step, ctx, executor)] = (index, inputs, reason)
            return True
        return False

    with ThreadPoolExecutor(max_workers=workers) as pool:
        while pending or running:
            if start_ready(pool):
                continue
            for future in wait(running, return_when=FIRST_COMPLETED).done:
                index, inputs, reason = running.pop(future)
                step = steps[index]
                status, why, result, seconds = future.result()
                state["buoc"][step.step_id] = _entry(status, digests[step.step_id], inputs, seconds, result.exit_code, why or reason, step)
                if status == RAN:
                    ran.append(step.step_id)
                tail = tail_lines(result.output) if status in (FAILED, BLOCKED) else ()
                settle(index, StepResult(step.step_id, status, seconds, result.exit_code, why or reason, tail))
    return outcomes


def _timed_execute(step: StepDef, ctx: WorkflowContext, executor: Executor) -> tuple[str, str, ExecResult, float]:
    began = time.perf_counter()
    status, why, result = _execute(step, ctx, executor)
    return status, why, result, time.perf_counter() - began


def _plan_step(step: StepDef, ctx: WorkflowContext, state: Mapping[str, Any], digest: str, steps_by_id: Mapping[str, StepDef],
               outcomes: Mapping[str, StepResult], ran: list[str], force: bool, dry_run: bool) -> tuple[StepResult | None, str]:
    """(kết quả, lý do): có kết quả ngay khi bước bị chặn, bỏ qua hoặc chỉ lập kế hoạch; None thì phải chạy, kèm lý do chạy."""
    if step.needs_dossier:
        if ctx.dossier is None:
            return StepResult(step.step_id, BLOCKED, 0.0, None, "chưa khai gói hồ sơ (--ho-so)"), ""
        if not ctx.dossier.is_dir():
            return StepResult(step.step_id, BLOCKED, 0.0, None, f"không thấy thư mục gói hồ sơ: {ctx.dossier}"), ""
    blocked = _blocked_by_needs(step, ctx, steps_by_id, outcomes, state)
    if blocked:
        return StepResult(step.step_id, BLOCKED, 0.0, None, f"bị chặn: {blocked}"), ""
    upstream = [n for n in step.needs if n in ran]
    should_run, reason = decide(step, digest, state["buoc"].get(step.step_id), ctx, force=force, upstream_ran=upstream)
    if not should_run:
        return StepResult(step.step_id, SKIPPED, 0.0, None, reason), ""
    if dry_run:
        ran.append(step.step_id)
        return StepResult(step.step_id, RAN, 0.0, None, f"(kế hoạch) sẽ chạy: {reason}"), ""
    return None, reason


def _append_run(ctx: WorkflowContext, started_at: str, results: Sequence[StepResult], code: int, meta: Mapping[str, Any], wall: float) -> None:
    path = ctx.run_dir / RUN_FILE
    history = _read_json(path)
    runs: list[Any] = history.get("luot", []) if isinstance(history, dict) else []
    runs.append({"bat_dau": started_at, "ket_thuc": _now(), "du_an": ctx.code, "tham_so": dict(meta), "ma_thoat": code,
                 "tong_giay": round(sum(r.seconds for r in results), 2), "giay_that": round(wall, 2),
                 "buoc": [{"id": r.step_id, "trang_thai": r.status, "giay": round(r.seconds, 2), "ma_thoat": r.exit_code, "ly_do": r.reason}
                          for r in results]})
    _write_json(path, {"schema": SCHEMA_VERSION, "luot": runs})


# ---------------------------------------------------------------------------
# Trình bày
# ---------------------------------------------------------------------------
def format_table(results: Sequence[StepResult], *, dry_run: bool = False, wall: float | None = None) -> list[str]:
    """Bảng: bước | trạng thái | giây (Markdown)."""
    mark = " (kế hoạch)" if dry_run else ""
    lines = ["| Bước | Trạng thái | Giây |", "|---|---|---:|"]
    lines += [f"| {r.step_id} | {STATUS_LABEL[r.status]}{mark if r.status == RAN else ''} | {r.seconds:.1f} |" for r in results]
    lines.append(f"| tổng | | {sum(r.seconds for r in results):.1f} |")
    if wall is not None:
        lines.append(f"| thời gian thật | | {wall:.1f} |")
    return lines


def format_problems(results: Sequence[StepResult]) -> list[str]:
    """Với bước đỏ: tên bước, mã thoát, 20 dòng cuối đầu ra. Với bước bị chặn: lý do."""
    lines: list[str] = []
    for r in results:
        if r.status == FAILED:
            lines.append(f"ĐỎ: bước '{r.step_id}', mã thoát {r.exit_code}; {r.reason}. {len(r.tail)} dòng cuối đầu ra:")
            lines += [f"    {ln}" for ln in r.tail]
        elif r.status == BLOCKED:
            lines.append(f"BỊ CHẶN: bước '{r.step_id}': {r.reason}")
    return lines
