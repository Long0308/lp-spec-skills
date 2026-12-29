# -*- coding: utf-8 -*-
"""Core API của lp-spec-qltk (FastAPI, chỉ nghe 127.0.0.1).

Chạy:  python -m uvicorn lpspec.api:app --host 127.0.0.1 --port 8791

  GET  /health                         phiên bản, công cụ ngoài sẵn có, nguồn bảng VNI
  GET  /jobs                           danh sách job trong LPSPEC_OUT
  POST /jobs/{job}/run                 chạy pipeline (nền): kiem-ke -> so-sanh -> phan-tich -> bao-cao
  GET  /jobs/{job}/status              trạng thái lần chạy gần nhất
  GET  /jobs/{job}/summary             số đếm theo trạng thái, nhóm hệ thống
  GET  /jobs/{job}/pairs               sổ bản vẽ (lọc: status, group, kind, q; phân trang)
  GET  /jobs/{job}/pairs/{id}          chi tiết một cặp (chữ SỬA/THÊM/BỎ có bbox, vùng hình, token)
  GET  /jobs/{job}/analysis/{section}  rooms | systems | schematics | completeness | dictionary | ...
  GET  /jobs/{job}/files/{path}        tải PDF tô sai khác / ảnh / báo cáo HTML
  POST /read                           đọc MỘT file PDF: chữ + SHX + khung tên (dùng cho skill khác)
  POST /compare                        so MỘT cặp file bất kỳ, không cần job (engines: lpspec, opentakeoff, maiyulao)
  GET  /engines                        các bộ so sẵn có: lõi + công cụ ngoài (diff-pdf, opentakeoff, maiyulao-cad…)
  POST /jobs/{job}/pairs/{id}/engines/{engine}   chạy một bộ so NGOÀI trên một cặp của job, lưu job/ext/

Cửa vào CHUẨN HOÁ /v1 (bọc `lpspec.service`, cùng lõi với MCP và dòng lệnh) — hệ thống khác tích hợp qua đây:
  phong bì   {"ok": true, "data": ..., "meta": {"api": "v1", "seconds": ...}}
             {"ok": false, "error": {"code": "not_found|bad_request|not_ready|failed|busy", "message": "..."}}  -> HTTP 404|400|409|500|409
  GET  /v1/steps                                  các bước dựng: cần gì, sinh gì
  GET  /v1/jobs                                   danh sách job
  GET  /v1/jobs/{job}/digest                      tóm tắt job (< 8 KB)
  GET  /v1/jobs/{job}/tables                      lược đồ bộ dữ liệu + manifest
  GET  /v1/jobs/{job}/tables/{table}              lọc bảng: where=cột:giá_trị (lặp được; cùng cột = HOẶC, khác cột = VÀ),
                                                  contains, fields (phẩy), limit (<= 5000), offset, sort (cột | -cột)
  GET  /v1/jobs/{job}/sheets/{key}                mọi thứ về một tờ (khoá có dấu chấm: E-00201-GEN.O)
  GET  /v1/jobs/{job}/equipment/{tag}             một mã thiết bị
  GET  /v1/jobs/{job}/systems?flow=               luồng từng hệ, tủ điện sơ đồ nguyên lý, thiết bị lớn
  GET  /v1/jobs/{job}/dien?key=&side=             bốc điện: tổng và danh mục, hoặc từng mạch của một tờ
  GET|PUT /v1/jobs/{job}/dien/tra-loi            câu trả lời của người (tên ký hiệu, cao độ, số tầng…); PUT thay toàn bộ, rồi chạy lại bước dien
  GET  /v1/danh-dau/bang-mau?job=                 bảng màu đánh dấu điểm sai khác dùng chung cho mọi bộ môn: số tròn, màu theo loại, theo hệ
  GET  /v1/jobs/{job}/diem/{point}/vung-nhin      vùng nhìn của một điểm trên bản cũ và bản mới (để phóng tới đúng chỗ); point như 0151-03
  POST /v1/jobs/{job}/chay {old, new, workers, dpi, project}   khởi chạy một lượt so sánh hai thư mục ở tiến trình riêng, trả về ngay
  GET  /v1/jobs/{job}/chay                        lượt so sánh đang ở đâu: running | done | failed | ended | unknown, mã thoát, đoạn cuối nhật ký
  GET  /v1/jobs/{job}/phu-kien?key=&side=         phụ kiện suy từ mạng tuyến (co, tê, côn, chữ thập), ống mềm, bảo ôn, ống đứng: bảng tổng, hoặc từng cái của một tờ
  GET  /v1/jobs/{job}/truc-dung?key=&side=&system=  trục đứng trên sơ đồ nguyên lý: tên trục, mã hệ, cỡ theo từng khoảng tầng (dựng bằng bước truc-dung)
  Đọc mặt bằng cơ điện theo căn (không gắn với job), tham số cùng tên với service.plan_* và dòng lệnh `mat-bang`:
  POST /v1/mat-bang/doc-can {source, profile, project, unit, store, page, mm_pt, material, size_table, colour_table, force}   đọc một căn .dwg | .dxf | .pdf
  POST /v1/mat-bang/doc-du-an {schedule, only, force, workers}     đọc cả dự án theo tệp tiến độ, đối chiếu trục dùng chung, ghi bảng tầng
  GET  /v1/mat-bang/doc-lai?project=&unit=&store=&system=&kind=&full=   đọc lại một căn đã cất: tóm tắt, một hệ, một loại nút, hoặc cả tài liệu
  GET  /v1/mat-bang/liet-ke?project=&store=       các căn đã đọc của dự án
  GET  /v1/mat-bang/cho-de?project=&unit=&store=&limit_mm=   trùng làn (lỗi), giao cắt (chờ cao độ), cặp sát nhau trong khoang trần
  GET  /v1/mat-bang/truc?project=&unit=&store=    trục đứng, hộp trục, hướng về trục, mạng không về trục
  POST /v1/mat-bang/ghep-so-do {project, unit, pdf | job, shaft, store}   ghép trục với sơ đồ nguyên lý
  POST /v1/mat-bang/hoc-ky-hieu {source, profile, kind, handle | x, y, code, words, page, mm_pt}   học dấu hiệu hình của một ký hiệu mẫu
  Dựng xref căn hộ, hành lang (không gắn với job, cần AutoCAD bản đầy đủ), tham số cùng tên với service.xref_*:
  GET  /v1/xref/kiem-may · POST /v1/xref/tao-ho-so {name, root} · GET /v1/xref/ho-so?profile=&root=
  GET  /v1/xref/liet-ke?profile=&set_name=&only=   · GET /v1/xref/xem?profile=&file=&plan= · GET /v1/xref/khung-cat?profile=&source=
  POST /v1/xref/dung {profile, set_name, only}     dựng vào thư mục làm việc · POST /v1/xref/kiem {…, delivered} so từng đối tượng với nguồn
  POST /v1/xref/giao {profile, set_name, only, replace, confirm}   confirm=false chỉ liệt kê tệp sẽ chép
  POST /v1/xref/mat-bang {profile, plan, set_name, bind} · POST /v1/xref/so-sanh {profile, set_name, only, ref, title}
  POST /v1/xref/moc {profile, replace} · POST /v1/xref/cap-nhat {profile, root} · POST /v1/xref/chap-nhan {profile, root}
  GET  /v1/jobs/{job}/goi-xem?pdf=&cad=&max_mb=   gói xem nhẹ sẽ gồm gì: số tệp, dung lượng, tệp không kèm (chưa chép gì)
  POST /v1/jobs/{job}/goi-xem?pdf=&cad=&max_mb=&pages=  dựng gói xem nhẹ (trang HTML + ảnh, PDF tuỳ chọn: khong | nhe | day-du) và tệp zip
  GET  /v1/jobs/{job}/goi-xem/tai                 tải tệp zip của gói xem đã dựng
  GET  /v1/cad/chuan?job=                         quy định bản shop CAD: khổ giấy, lề, khung tên, cỡ chữ, tỉ lệ, bảng nét in; tình trạng mẫu và AutoCAD
  POST /v1/cad/bang-net-in                        chép bảng nét in đi kèm skill vào thư mục Plot Styles của AutoCAD (không ghi đè)
  GET|PUT /v1/jobs/{job}/cad/thiet-lap           thiết lập CAD của hồ sơ: khổ, tỉ lệ, khung tên cho cả hồ sơ và từng tờ; PUT thay toàn bộ, rồi chạy bước dien-cad
  GET|PUT /v1/jobs/{job}/shop/cau-hoi            câu hỏi trước khi dựng shop điện (cao độ lắp, cỡ ống, chia tờ tuyến, khung tên) kèm lựa chọn; PUT {mã câu: giá trị} ghi vào hồ sơ, rồi chạy bước dien-cad
  GET  /v1/jobs/{job}/shop/{discipline}?key=&side=  bộ shop cơ điện dạng CAD: discipline = fp (chữa cháy) | acmv; bảng kê, hoặc một tờ kèm kết quả đọc lại tệp (dựng bằng bước shop-chua-chay, shop-acmv)
  POST /v1/jobs/{job}/shop/{discipline}/in-thu?key=&layout=&side=  in thử một layout của bộ shop cơ điện ra PDF bằng AutoCAD (bỏ layout: tờ ống đầu tiên)
  GET  /v1/jobs/{job}/shop/{discipline}/kiem?key=&side=  soát độc lập kích thước của một bản shop (dien | fp | acmv) bằng bộ đọc CAD thứ hai, không cần AutoCAD
  GET  /v1/jobs/{job}/dien/cad?key=&side=         bản shop điện dạng CAD: bảng kê, hoặc một tờ kèm kết quả đọc lại tệp
  POST /v1/jobs/{job}/dien/cad/in-thu?key=&side=  in thử layout của một tờ ra PDF bằng AutoCAD
  POST /v1/jobs/{job}/steps/{step}?only=&force=&workers=   dựng một bước (đồng bộ, có thể lâu; cùng job + bước chạy hai lần -> 409 busy)
  GET  /v1/jobs/{job}/files/{path}                tải file sản phẩm trong job

Mọi thao tác là CHỈ ĐỌC với hồ sơ gốc; kết quả ghi vào LPSPEC_OUT.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

from fastapi import Body, APIRouter, FastAPI, HTTPException, Query, Request
from fastapi.exception_handlers import http_exception_handler, request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field
from urllib.parse import urlsplit
from starlette.exceptions import HTTPException as StarletteHTTPException

from . import __version__, diff, external, extract, service, sheetname, titleblock, vni
from .config import OUT_DIR
from .service import _JOB_RE

app = FastAPI(title="lp-spec-qltk core", version=__version__)
_LOCAL_HOSTS = {"127.0.0.1", "localhost", "[::1]", "::1"}


def _host_only(value: str) -> str:
    v = (value or "").strip().lower()
    if v.startswith("["):
        return v.split("]")[0] + "]"
    return v.rsplit(":", 1)[0] if ":" in v else v


@app.middleware("http")
async def only_this_machine(request: Request, call_next):
    """Trang này chỉ dành cho người ngồi ở máy. Từ chối ba thứ: lời gọi mang tên máy chủ lạ (một tên miền bên ngoài bị trỏ về 127.0.0.1),
    lời gọi có nguồn (Origin) không phải trang này, và lời gọi do trang web khác phát ra mà không phải người dùng tự mở liên kết.
    Chương trình không phải trình duyệt (script, MCP) không gửi các đầu mục này nên vẫn gọi được. Thêm tên máy được phép: LPSPEC_HOSTS."""
    allowed = _LOCAL_HOSTS | {h.strip().lower() for h in os.environ.get("LPSPEC_HOSTS", "").split(",") if h.strip()}
    why = ""
    if _host_only(request.headers.get("host", "")) not in allowed:
        why = "tên máy chủ trong lời gọi không phải máy này"
    origin = request.headers.get("origin")
    if not why and origin is not None:
        host = (urlsplit(origin).hostname or "").lower()
        if host not in {h.strip("[]") for h in allowed}:
            why = "lời gọi phát ra từ một trang web khác"
    if not why and request.headers.get("sec-fetch-site", "").lower() == "cross-site" \
            and not (request.method == "GET" and request.headers.get("sec-fetch-mode", "").lower() == "navigate"):
        why = "lời gọi phát ra từ một trang web khác"
    if why:
        return JSONResponse({"ok": False, "error": {"code": "forbidden", "message": why}, "detail": why}, status_code=403)
    return await call_next(request)
_runs: dict[str, dict] = {}
_cache: dict[tuple, tuple[float, object]] = {}


class RunBody(BaseModel):
    old: str
    new: str
    workers: int = Field(5, ge=1, le=16)
    dpi: int = Field(144, ge=72, le=300)
    project: str = ""                         # tên hồ sơ trong profiles/du-an; trống = tự nhận


class ReadBody(BaseModel):
    path: str
    with_items: bool = False


class CompareBody(BaseModel):
    old: str
    new: str
    dpi: int = 144
    engines: list[str] = ["lpspec"]          # thêm "opentakeoff", "maiyulao", "diff-pdf" để đối chứng


EXTERNAL_ENGINES = ("opentakeoff", "maiyulao", "diff-pdf", "pdf-diff", "pdfcompare")


def _job(job: str) -> Path:
    if not _JOB_RE.match(job):
        raise HTTPException(400, f"Tên job không hợp lệ: {job!r}")
    d = OUT_DIR / job
    if not d.is_dir():
        raise HTTPException(404, f"Không có job {job!r} trong {OUT_DIR}")
    return d


def _load(job: str, name: str):
    path = _job(job) / name
    if not path.is_file():
        raise HTTPException(404, f"Job {job!r} chưa có {name} — chạy bước tương ứng trước")
    key, mtime = (job, name), path.stat().st_mtime
    if key not in _cache or _cache[key][0] != mtime:
        _cache[key] = (mtime, json.loads(path.read_text(encoding="utf-8")))
    return _cache[key][1]


def _pdf(path: str) -> Path:
    try:
        service.local_path(path, "tệp PDF")
    except service.ServiceError as exc:
        raise HTTPException(400, exc.message) from exc
    p = Path(path)
    if p.suffix.lower() != ".pdf" or not p.is_file():
        raise HTTPException(400, f"Không phải file PDF đọc được: {path}")
    return p


@app.get("/", include_in_schema=False)
def home():
    """Trang nhập hai thư mục, theo dõi và mở kết quả."""
    return FileResponse(Path(__file__).with_name("trang-chu.html"), media_type="text/html")


@app.get("/projects")
def projects():
    from . import numbering
    return [{"name": k, "title": v.get("title", k)} for k, v in numbering.profiles().items()]


@app.get("/projects/jobs")
def projects_jobs():
    """Các lần so kèm những tệp kết quả đã có, mới nhất trước."""
    names = ("bao-cao.html", "kiem-soat-kien-truc.html", "kiem-soat-kien-truc.xlsx", "kiem-soat-thiet-ke.pdf", "so-sanh-cad.html", "so-sanh-tung-diem.html", "thay-doi.xlsx", "khoi-luong.html", "khoi-luong-cad.html", "dien/index.html", "dataset/lpspec.sqlite")
    dirs = [d for d in (OUT_DIR.iterdir() if OUT_DIR.is_dir() else []) if (d / "job.json").is_file()]
    return [{"job": d.name, "files": [n for n in names if (d / n).is_file()]} for d in sorted(dirs, key=lambda d: -(d / "job.json").stat().st_mtime)]


@app.get("/health")
def health():
    return {"ok": True, "version": __version__, "out_dir": str(OUT_DIR),
            "tools": _all_tools(), "vni_source": vni.source_path()}


def _all_tools() -> dict:
    from . import ext_revision
    return {**external.available(), **ext_revision.available()}


@app.get("/engines")
def engines():
    """Bộ so nào chạy được trên máy này. Công cụ ngoài chỉ là ĐỐI CHỨNG, lõi không lấy kết luận của chúng."""
    return {"core": ["lpspec"], "external": _all_tools(),
            "licenses": {"diff-pdf": "GPL-2.0", "pdf-diff": "CC0-1.0", "pdfcompare": "Apache-2.0",
                         "opentakeoff": "AGPL-3.0", "maiyulao-cad": "AGPL-3.0"},
            "note": "Công cụ AGPL/GPL được GỌI như chương trình ngoài qua tiến trình con, không nhúng mã."}


def _ascii_copy(path: Path) -> Path:
    """Công cụ ngoài không mở được đường dẫn có dấu: đưa file về OUT_DIR/_stage/<sha>.pdf."""
    import shutil
    sha = extract.sha256_of(path)
    d = OUT_DIR / "_stage"
    d.mkdir(parents=True, exist_ok=True)
    dst = d / f"{sha[:20]}{path.suffix.lower()}"
    if not dst.exists():
        shutil.copyfile(path, dst)
    return dst


def _run_external(engine: str, old: Path, new: Path, out_dir: Path | None = None) -> dict:
    """Chạy MỘT bộ so ngoài trên hai file tên ASCII. Lỗi trả trong dict, không ném 500."""
    from . import ext_revision
    try:
        if engine == "opentakeoff":
            return ext_revision.opentakeoff_compare(old, new)
        if engine == "maiyulao":
            return ext_revision.maiyulao_diff(old, new)
        if engine == "diff-pdf":
            out = (out_dir / f"diffpdf_{old.stem}_{new.stem}.pdf") if out_dir else None
            return external.diff_pdf(old, new, out_pdf=out)
        if engine == "pdf-diff":
            r = external.pdf_diff_changes(old, new)
            return {**{k: r[k] for k in ("tool", "seconds", "n_old", "n_new")}, "old": r["old"][:300], "new": r["new"][:300]}
        if engine == "pdfcompare":
            return external.pdfcompare(old, new, (out_dir or OUT_DIR / "_stage") / f"pdfcompare_{old.stem}_{new.stem}")
    except Exception as exc:                       # công cụ ngoài hỏng không được làm sập API
        return {"tool": engine, "error": f"{type(exc).__name__}: {exc}"}
    raise HTTPException(400, f"Không có bộ so {engine!r}. Chọn một trong {EXTERNAL_ENGINES}")


@app.post("/jobs/{job}/pairs/{pair_id}/engines/{engine}")
def pair_engine(job: str, pair_id: int, engine: str, refresh: bool = False):
    """Chạy một bộ so ngoài trên một cặp đã ghép của job; kết quả lưu job/ext/<engine>/<khoá>.json."""
    if engine not in EXTERNAL_ENGINES:
        raise HTTPException(400, f"Không có bộ so {engine!r}. Chọn một trong {EXTERNAL_ENGINES}")
    job_dir = _job(job)
    p = next((x for x in _load(job, "pairs.json")["pairs"] if x["id"] == pair_id), None)
    if p is None:
        raise HTTPException(404, f"Job {job!r} không có cặp id={pair_id}")
    if not (p["old"] and p["new"]):
        raise HTTPException(409, f"Dòng {p['key']} trạng thái {p['status']} không có đủ hai tờ để so")
    out_dir = job_dir / "ext" / engine
    out_dir.mkdir(parents=True, exist_ok=True)
    cache = out_dir / f"{re.sub(r'[^A-Za-z0-9._-]+', '_', p['key'])}.json"
    if cache.is_file() and not refresh:
        return json.loads(cache.read_text(encoding="utf-8"))
    stage = job_dir / "stage"
    old, new = stage / f"{p['old']['sha256'][:20]}.pdf", stage / f"{p['new']['sha256'][:20]}.pdf"
    for f in (old, new):
        if not f.is_file():
            raise HTTPException(409, f"Thiếu {f.name} trong stage/ — chạy lại bước so-sanh của job")
    res = {"key": p["key"], "pair_id": pair_id, **_run_external(engine, old, new, out_dir)}
    if "error" not in res:
        cache.write_text(json.dumps(res, ensure_ascii=False), encoding="utf-8")
    return res


@app.get("/jobs")
def jobs():
    out = []
    for d in sorted(OUT_DIR.iterdir()) if OUT_DIR.is_dir() else []:
        if (d / "job.json").is_file():
            out.append({"job": d.name, "has_pairs": (d / "pairs.json").is_file(),
                        "has_analysis": (d / "analysis.json").is_file(),
                        "has_report": (d / "bao-cao.html").is_file()})
    return out


@app.post("/jobs/{job}/run")
def run(job: str, body: RunBody):
    if not _JOB_RE.match(job):
        raise HTTPException(400, f"Tên job không hợp lệ: {job!r}")
    for p in (body.old, body.new):
        if not Path(p).is_dir():
            raise HTTPException(400, f"Không thấy thư mục: {p}")
    from . import numbering
    if body.project and body.project not in numbering.profiles():
        raise HTTPException(400, f"Không có hồ sơ dự án {body.project!r}")
    try:                                                              # một lõi cho trang web, REST /v1 và MCP: trạng thái nằm ở <job>/chay.json
        service.start_compare(job, body.old, body.new, body.workers, body.dpi, body.project)
    except service.ServiceError as exc:
        raise HTTPException(409 if exc.code == "busy" else 400, exc.message) from exc
    return {"job": job, "state": "running"}


PRODUCTS = {"split": "hai-ben", "cards": "the", "all": "san-pham", "layout": "bang-layout"}


@app.post("/jobs/{job}/products/{kind}")
def products_build(job: str, kind: str, pair_id: int | None = None, force: bool = False, workers: int = 6):
    """Dựng sản phẩm xem. Có pair_id: dựng ngay một cặp và trả đường dẫn file. Không có: chạy nền cả job."""
    if kind not in PRODUCTS:
        raise HTTPException(400, f"Loại sản phẩm không hỗ trợ: {kind!r}. Có: {sorted(PRODUCTS)}")
    job_dir = _job(job)
    if pair_id is not None:
        if kind == "layout":
            raise HTTPException(400, "bảng layout dựng theo cả job, không theo từng cặp")
        from . import products
        pair = pair_detail(job, pair_id)
        try:
            out = {}
            if kind in ("split", "all"):
                out["split"] = products.build_split(job_dir, 1, [pair["key"]], force, log=lambda *_: None)
            if kind in ("cards", "all"):
                out["cards"] = products.build_cards(job_dir, 1, [pair["key"]], force, log=lambda *_: None)
        except (FileNotFoundError, KeyError) as exc:
            raise HTTPException(409, str(exc)) from exc
        return {"job": job, "pair_id": pair_id, "key": pair["key"],
                "files": {k: v["files"].get(pair["key"], "") for k, v in out.items()},
                "errors": {k: v.get("errors") or [e for e in v.get("skipped", []) if e["key"] == pair["key"]] for k, v in out.items()}}
    tag = f"{job}:{kind}"
    if _runs.get(tag, {}).get("state") == "running":
        raise HTTPException(409, f"Đang dựng {kind} cho job {job!r}")
    _runs[tag] = {"state": "running", "started": time.time(), "log_tail": ""}

    def work():
        cmd = [sys.executable, "-P", "-X", "utf8", "-m", "lpspec", "--job", job, PRODUCTS[kind]]
        if kind != "layout":
            cmd += ["--workers", str(workers)] + (["--force"] if force else [])
        cp = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
        _runs[tag].update(state="done" if cp.returncode == 0 else "failed", exit=cp.returncode,
                          finished=time.time(), log_tail=(cp.stdout + cp.stderr)[-4000:])

    threading.Thread(target=work, daemon=True).start()
    return {"job": job, "kind": kind, "state": "running", "status_url": f"/jobs/{job}/products/{kind}/status"}


@app.get("/jobs/{job}/products/{kind}/status")
def products_status(job: str, kind: str):
    d = _job(job)
    n = {"split": len(list((d / "pdf_split").glob("*.pdf"))) if (d / "pdf_split").is_dir() else 0,
         "cards": len(list((d / "pdf_cards").glob("*.pdf"))) if (d / "pdf_cards").is_dir() else 0,
         "layout": len(list((d / "pdf_layout").glob("*.pdf"))) if (d / "pdf_layout").is_dir() else 0}
    return {"job": job, "kind": kind, **_runs.get(f"{job}:{kind}", {"state": "unknown"}), "files_on_disk": n}


@app.get("/jobs/{job}/status")
def status(job: str):
    try:
        st = service.compare_status(job)
    except service.ServiceError as exc:
        raise HTTPException(404 if exc.code == "not_found" else 400, exc.message) from exc
    if st["state"] == "ended":                                       # trang web chỉ biết running | done | còn lại là hỏng
        st["state"] = "failed"
    return st


@app.get("/jobs/{job}/summary")
def summary(job: str):
    from collections import Counter
    m = _load(job, "pairs.json")
    pairs = m["pairs"]
    return {"n_rows": len(pairs), "by_status": dict(Counter(p["status"] for p in pairs)),
            "by_group_status": {f"{g}|{s}": n for (g, s), n in Counter((p["group"], p["status"]) for p in pairs).items()},
            "old_zones": m["old_zones"], "new_zones": m["new_zones"], "params": m.get("params")}


@app.get("/jobs/{job}/pairs")
def pairs(job: str, status: str | None = None, group: str | None = None, kind: str | None = None,
          q: str | None = None, offset: int = Query(0, ge=0), limit: int = Query(100, ge=1, le=500)):
    rows = _load(job, "pairs.json")["pairs"]
    if status:
        rows = [p for p in rows if p["status"] == status]
    if group:
        rows = [p for p in rows if p["group"] == group]
    if kind:
        rows = [p for p in rows if p["kind"] == kind]
    if q:
        ql = q.lower()
        rows = [p for p in rows if ql in p["key"].lower() or ql in p["title"].lower()]

    def slim(p):
        d = p.get("diff") or {}
        t = d.get("text") or {}
        return {"id": p["id"], "key": p["key"], "status": p["status"], "group": p["group"], "kind": p["kind"],
                "levels": p["levels"], "zone": p["zone"], "title": p["title"],
                "old_file": (p["old"] or {}).get("file"), "new_file": (p["new"] or {}).get("file"),
                "body": t.get("body"), "body_change_pct": (d.get("raster") or {}).get("body_change_pct"),
                "highlight_pdf": d.get("highlight_pdf", "")}
    return {"total": len(rows), "offset": offset, "items": [slim(p) for p in rows[offset:offset + limit]],
            "next_offset": offset + limit if offset + limit < len(rows) else None}


@app.get("/jobs/{job}/pairs/{pair_id}")
def pair_detail(job: str, pair_id: int):
    d = _job(job)
    for p in _load(job, "pairs.json")["pairs"]:
        if p["id"] == pair_id:
            from .pipeline import safe_name
            safe = safe_name(p["key"])
            links = {"split_pdf": f"pdf_split/{safe}.pdf", "cards_pdf": f"pdf_cards/{safe}.pdf"}
            return {**p, "products": {k: v for k, v in links.items() if (d / v).is_file()}}
    raise HTTPException(404, f"Job {job!r} không có cặp id={pair_id}")


@app.get("/jobs/{job}/analysis/{section}")
def analysis(job: str, section: str):
    a = _load(job, "analysis.json")
    if section not in a:
        raise HTTPException(404, f"Không có mục {section!r}. Các mục: {sorted(a)}")
    return a[section]


@app.get("/jobs/{job}/files/{path:path}")
def files(job: str, path: str):
    base = _job(job).resolve()
    target = (base / path).resolve()
    if base not in target.parents or not target.is_file():
        raise HTTPException(404, f"Không có file {path!r} trong job {job!r}")
    return FileResponse(target)


@app.post("/read")
def read(body: ReadBody):
    p = _pdf(body.path)
    data = extract.read_pdf(p)
    page = data["pages"][0]
    sid = sheetname.parse_filename(p.stem)
    tb = titleblock.read(page, sid.key)
    out = {"sha256": data["sha256"], "n_pages": data["n_pages"], "mm": page["mm"], "rotation": page["rotation"],
           "n_text": page["n_text"], "n_shx": page["n_shx"], "plot_error": page.get("plot_error", ""),
           "sheet_id": sid.to_dict(), "titleblock": tb, "kind": titleblock.classify(tb["title"] or sid.suffix)}
    if body.with_items:
        out["items"] = page["items"]
    return out


@app.post("/compare")
def compare(body: CompareBody):
    import pymupdf
    po, pn = _pdf(body.old), _pdf(body.new)
    do, dn = extract.read_pdf(po), extract.read_pdf(pn)
    io = [i for i in do["pages"][0]["items"] if i[5] != "x"]
    in_ = [i for i in dn["pages"][0]["items"] if i[5] != "x"]
    broken = bool(do["pages"][0].get("plot_error") or dn["pages"][0].get("plot_error"))
    strip = titleblock.read(dn["pages"][0], sheetname.parse_filename(pn.stem).key).get("strip_x0") or dn["pages"][0]["w"]
    td = diff.diff_text(io, in_, positional=not broken, strip_x0=strip,
                        sizes=tuple(diff.paper_of(d["pages"][0]["w"], d["pages"][0]["h"]) for d in (do, dn)))
    raster, clouds = None, None
    if not broken:
        a, b = pymupdf.open(po), pymupdf.open(pn)
        for d in (a, b):
            if d[0].rotation:
                d[0].remove_rotation()
        raster = diff.diff_raster(a[0], b[0], offset=td["offset"], dpi=body.dpi, scale=td.get("scale", 1.0),
                                  text_old=[i[1:5] for i in io], text_new=[i[1:5] for i in in_])
        clouds = diff.diff_clouds(diff.revision_clouds(a[0], io), diff.revision_clouds(b[0], in_), td)
        a.close(); b.close()
    out = {"text": td, "raster": raster, "clouds": clouds, "broken_plot": broken}
    extra = [e for e in body.engines if e != "lpspec"]
    if extra:
        so, sn = _ascii_copy(po), _ascii_copy(pn)
        out["external"] = {e: _run_external(e, so, sn) for e in extra}
    return out


# ------------------------------------------------------------------ /v1 — cửa vào chuẩn hoá, bọc lpspec.service

_V1_STATUS = {"skipped": 409, "not_found": 404, "bad_request": 400, "not_ready": 409, "failed": 500, "busy": 409}
_V1_CODE = {400: "bad_request", 404: "not_found", 405: "bad_request", 409: "not_ready", 422: "bad_request"}
_busy: set[tuple[str, str]] = set()                    # (job, bước) đang chạy trong tiến trình này
_busy_lock = threading.Lock()
v1 = APIRouter(prefix="/v1", tags=["v1"])


def _v1_error(code: str, message: str, status: int | None = None) -> JSONResponse:
    return JSONResponse({"ok": False, "error": {"code": code, "message": message}}, status_code=status or _V1_STATUS.get(code, 500))


def _v1_call(fn, *args, **kwargs):
    """Gọi một hàm service, gói phong bì thống nhất; ServiceError -> HTTP 404 / 400 / 409 / 500."""
    t0 = time.perf_counter()
    try:
        data = fn(*args, **kwargs)
    except service.ServiceError as exc:
        return _v1_error(exc.code, exc.message)
    return {"ok": True, "data": data, "meta": {"api": service.API_VERSION, "seconds": round(time.perf_counter() - t0, 3)}}


def _to_bool(text: str) -> bool:
    low = text.strip().lower()
    if low in ("true", "1", "yes", "co"):
        return True
    if low in ("false", "0", "no", "khong"):
        return False
    raise ValueError(text)


def _parse_where(table: str, items: list[str]) -> dict:
    """['cột:giá_trị', ...] -> {cột: [giá trị...]}; ép kiểu theo lược đồ bảng (int / float / bool). Cùng cột lặp lại = HOẶC."""
    from . import dataset
    types = {c[0]: c[1] for c in dataset.TABLES[table][2]} if table in dataset.TABLES else {}
    out: dict = {}
    for item in items:
        col, sep, raw = item.partition(":")
        if not sep or not col:
            raise service.ServiceError("bad_request", f"where phải có dạng cột:giá_trị, nhận '{item}'")
        try:
            val = {"int": int, "float": float, "bool": _to_bool}.get(types.get(col), str)(raw)
        except ValueError:
            raise service.ServiceError("bad_request", f"cột '{col}' kiểu {types[col]} không nhận giá trị '{raw}'") from None
        out.setdefault(col, []).append(val)
    return out


@app.exception_handler(StarletteHTTPException)
async def _http_error(request: Request, exc: StarletteHTTPException):
    """Chỉ /v1 dùng phong bì lỗi; route cũ giữ nguyên trình xử lý mặc định."""
    if not request.url.path.startswith("/v1"):
        return await http_exception_handler(request, exc)
    return _v1_error(_V1_CODE.get(exc.status_code, "failed"), str(exc.detail), exc.status_code)


@app.exception_handler(RequestValidationError)
async def _validation_error(request: Request, exc: RequestValidationError):
    if not request.url.path.startswith("/v1"):
        return await request_validation_exception_handler(request, exc)
    msg = "; ".join(f"{'.'.join(str(p) for p in e['loc'])}: {e['msg']}" for e in exc.errors())
    return _v1_error("bad_request", msg, 400)


@v1.get("/steps")
def v1_steps():
    return _v1_call(service.steps)


@v1.get("/jobs")
def v1_jobs():
    return _v1_call(service.list_jobs)


@v1.get("/jobs/{job}/digest")
def v1_digest(job: str):
    return _v1_call(service.digest, job)


@v1.get("/jobs/{job}/tables")
def v1_tables(job: str):
    return _v1_call(service.tables, job)


@v1.get("/jobs/{job}/tables/{table}")
def v1_query(job: str, table: str, where: list[str] = Query(default=[]), contains: str = "", fields: str = "",
             limit: int = 100, offset: int = 0, sort: str = ""):
    def work():
        return service.query(job, table, _parse_where(table, where), contains, [f for f in fields.split(",") if f] or None, limit, offset, sort)
    return _v1_call(work)


@v1.get("/jobs/{job}/sheets/{key}")
def v1_sheet(job: str, key: str):
    return _v1_call(service.sheet, job, key)


@v1.get("/jobs/{job}/equipment/{tag}")
def v1_equipment(job: str, tag: str):
    return _v1_call(service.equipment_of, job, tag)


@v1.get("/jobs/{job}/systems")
def v1_systems(job: str, flow: str = ""):
    return _v1_call(service.system_flows, job, flow)


@v1.get("/jobs/{job}/dien")
def v1_electrical(job: str, key: str = "", side: str = "new"):
    return _v1_call(service.electrical, job, key, side)


@v1.get("/jobs/{job}/dien/tra-loi")
def v1_electrical_answers(job: str):
    return _v1_call(service.electrical_answers, job)


@v1.put("/jobs/{job}/dien/tra-loi")
def v1_save_electrical_answers(job: str, answers: dict = Body(...)):
    return _v1_call(service.save_electrical_answers, job, answers)


@v1.get("/danh-dau/bang-mau")
def v1_marker_palette(job: str = ""):
    return _v1_call(service.marker_palette, job)


@v1.get("/jobs/{job}/diem/{point}/vung-nhin")
def v1_point_view(job: str, point: str):
    return _v1_call(service.point_view, job, point)


@v1.post("/jobs/{job}/chay")
def v1_start_compare(job: str, body: RunBody):
    return _v1_call(service.start_compare, job, body.old, body.new, body.workers, body.dpi, body.project)


@v1.get("/jobs/{job}/chay")
def v1_compare_status(job: str, tail: int = Query(4000, ge=0, le=200000)):
    return _v1_call(service.compare_status, job, tail)


@v1.get("/jobs/{job}/phu-kien")
def v1_fittings(job: str, key: str = "", side: str = "new"):
    return _v1_call(service.fittings, job, key, side)


@v1.get("/jobs/{job}/truc-dung")
def v1_riser_stacks(job: str, key: str = "", side: str = "", system: str = ""):
    return _v1_call(service.riser_stacks, job, key, side, system)


class PlanReadBody(BaseModel):
    model_config = {"extra": "forbid"}
    source: str
    profile: str
    project: str = "du-an"
    unit: str = ""
    store: str = ""
    page: int = Field(1, ge=1)
    mm_pt: float | None = Field(None, gt=0)
    material: str = ""
    size_table: str = ""
    colour_table: str = ""
    force: bool = False


class PlanProjectBody(BaseModel):
    model_config = {"extra": "forbid"}
    schedule: str
    only: list[str] | None = None
    force: bool = False
    workers: int = Field(3, ge=1, le=16)


class PlanSchematicBody(BaseModel):
    model_config = {"extra": "forbid"}
    project: str
    unit: str
    pdf: str = ""
    job: str = ""
    shaft: str = ""
    store: str = ""


class PlanLearnBody(BaseModel):
    model_config = {"extra": "forbid"}
    source: str
    profile: str
    kind: str
    handle: str = ""
    x: float | None = None
    y: float | None = None
    code: str = ""
    words: list[str] | None = None
    page: int = Field(1, ge=1)
    mm_pt: float | None = Field(None, gt=0)


@v1.post("/mat-bang/doc-can")
def v1_plan_read(body: PlanReadBody):
    return _v1_call(service.plan_read, **body.model_dump())


@v1.post("/mat-bang/doc-du-an")
def v1_plan_project(body: PlanProjectBody):
    """Đợi xong mới trả: mười hai căn mất dưới một phút."""
    return _v1_call(service.plan_project, **body.model_dump())


@v1.get("/mat-bang/doc-lai")
def v1_plan_load(project: str, unit: str, store: str = "", system: str = "", kind: str = "", full: bool = False):
    return _v1_call(service.plan_load, project, unit, store, system, kind, full)


@v1.get("/mat-bang/liet-ke")
def v1_plan_list(project: str, store: str = ""):
    return _v1_call(service.plan_list, project, store)


@v1.get("/mat-bang/cho-de")
def v1_plan_overlaps(project: str, unit: str, store: str = "", limit_mm: float | None = None):
    return _v1_call(service.plan_overlaps, project, unit, store, limit_mm)


@v1.get("/mat-bang/truc")
def v1_plan_risers(project: str, unit: str, store: str = ""):
    return _v1_call(service.plan_risers, project, unit, store)


@v1.post("/mat-bang/ghep-so-do")
def v1_plan_link_schematic(body: PlanSchematicBody):
    return _v1_call(service.plan_link_schematic, **body.model_dump())


@v1.post("/mat-bang/hoc-ky-hieu")
def v1_plan_learn_symbol(body: PlanLearnBody):
    return _v1_call(service.plan_learn_symbol, **body.model_dump())


class XrefProfileBody(BaseModel):
    model_config = {"extra": "forbid"}
    name: str = Field(min_length=1)
    root: str = Field(min_length=1)


class XrefItemsBody(BaseModel):
    model_config = {"extra": "forbid"}
    profile: str
    set_name: str
    only: list[str] = Field(min_length=1)


class XrefCheckBody(BaseModel):
    model_config = {"extra": "forbid"}
    profile: str
    set_name: str
    only: list[str] | None = None
    delivered: bool = False


class XrefDeliverBody(BaseModel):
    model_config = {"extra": "forbid"}
    profile: str
    set_name: str
    only: list[str] | None = None
    replace: bool = False
    confirm: bool = False


class XrefFloorBody(BaseModel):
    model_config = {"extra": "forbid"}
    profile: str
    plan: str
    set_name: str = ""
    bind: bool = False


class XrefCompareBody(BaseModel):
    model_config = {"extra": "forbid"}
    profile: str
    set_name: str
    only: list[str] | None = None
    ref: str = ""
    title: str = ""


class XrefBaselineBody(BaseModel):
    model_config = {"extra": "forbid"}
    profile: str
    replace: bool = False


class XrefReleaseBody(BaseModel):
    model_config = {"extra": "forbid"}
    profile: str
    root: str = ""


@v1.get("/xref/kiem-may")
def v1_xref_health():
    return _v1_call(service.xref_health)


@v1.post("/xref/tao-ho-so")
def v1_xref_new_profile(body: XrefProfileBody):
    return _v1_call(service.xref_new_profile, **body.model_dump())


@v1.get("/xref/ho-so")
def v1_xref_info(profile: str, root: str = ""):
    return _v1_call(service.xref_info, profile, root)


@v1.get("/xref/liet-ke")
def v1_xref_items(profile: str, set_name: str, only: str = ""):
    return _v1_call(service.xref_items, profile, set_name, [only] if only else None)


@v1.get("/xref/xem")
def v1_xref_scan(profile: str, file: str, plan: str = ""):
    return _v1_call(service.xref_scan, profile, file, plan)


@v1.get("/xref/khung-cat")
def v1_xref_clips(profile: str, source: str):
    return _v1_call(service.xref_clips, profile, source)


@v1.post("/xref/dung")
def v1_xref_build(body: XrefItemsBody):
    """Đợi xong mới trả. Làm cả loạt thì gọi từng nhóm tầng."""
    return _v1_call(service.xref_build, **body.model_dump())


@v1.post("/xref/kiem")
def v1_xref_check(body: XrefCheckBody):
    return _v1_call(service.xref_check, **body.model_dump())


@v1.post("/xref/giao")
def v1_xref_deliver(body: XrefDeliverBody):
    return _v1_call(service.xref_deliver, **body.model_dump())


@v1.post("/xref/mat-bang")
def v1_xref_floor(body: XrefFloorBody):
    return _v1_call(service.xref_floor, **body.model_dump())


@v1.post("/xref/so-sanh")
def v1_xref_compare(body: XrefCompareBody):
    return _v1_call(service.xref_compare, **body.model_dump())


@v1.post("/xref/moc")
def v1_xref_baseline(body: XrefBaselineBody):
    return _v1_call(service.xref_baseline, **body.model_dump())


@v1.post("/xref/cap-nhat")
def v1_xref_review(body: XrefReleaseBody):
    return _v1_call(service.xref_review, **body.model_dump())


@v1.post("/xref/chap-nhan")
def v1_xref_accept(body: XrefReleaseBody):
    return _v1_call(service.xref_accept, **body.model_dump())


@v1.get("/jobs/{job}/goi-xem")
def v1_view_pack_plan(job: str, pdf: str = "nhe", cad: bool = False, max_mb: float = Query(25.0, ge=0)):
    return _v1_call(service.view_pack, job, pdf, cad, max_mb, None, True)


@v1.post("/jobs/{job}/goi-xem")
def v1_view_pack(job: str, pdf: str = "nhe", cad: bool = False, max_mb: float = Query(25.0, ge=0), pages: list[str] = Query(default=[])):
    """Dựng gói xem và đợi xong: chép vài trăm tệp, hồ sơ lớn mất dưới một phút."""
    return _v1_call(service.view_pack, job, pdf, cad, max_mb, [k for x in pages for k in x.split(",") if k] or None)


@v1.get("/jobs/{job}/goi-xem/tai")
def v1_view_pack_download(job: str):
    try:
        target = service.view_pack_file(job)
    except service.ServiceError as exc:
        return _v1_error(exc.code, exc.message)
    return FileResponse(target, media_type="application/zip", filename=target.name)


@v1.get("/cad/chuan")
def v1_cad_standard(job: str = ""):
    return _v1_call(service.cad_standard, job)


@v1.post("/cad/bang-net-in")
def v1_cad_install_style_sheet():
    return _v1_call(service.cad_install_style_sheet)


@v1.get("/jobs/{job}/cad/thiet-lap")
def v1_cad_settings(job: str):
    return _v1_call(service.cad_settings, job)


@v1.put("/jobs/{job}/cad/thiet-lap")
def v1_save_cad_settings(job: str, settings: dict = Body(...)):
    return _v1_call(service.save_cad_settings, job, settings)


@v1.get("/jobs/{job}/shop/cau-hoi")                                   # phải đứng trước /shop/{discipline}: không thì "cau-hoi" bị nhận làm tên bộ môn
def v1_shop_questions(job: str):
    return _v1_call(service.shop_questions, job)


@v1.put("/jobs/{job}/shop/cau-hoi")
def v1_shop_answers(job: str, answers: dict = Body(...)):
    return _v1_call(service.shop_answers, job, answers)


@v1.get("/jobs/{job}/shop/{discipline}")
def v1_mep_shop(job: str, discipline: str, key: str = "", side: str = "new"):
    return _v1_call(service.mep_shop, job, discipline, key, side)


@v1.get("/jobs/{job}/shop/{discipline}/kiem")
def v1_shop_audit(job: str, discipline: str, key: str, side: str = "new"):
    return _v1_call(service.shop_audit, job, discipline, key, side)


@v1.post("/jobs/{job}/shop/{discipline}/in-thu")
def v1_plot_mep_shop(job: str, discipline: str, key: str, layout: str = "", side: str = "new"):
    return _v1_call(service.plot_mep_shop, job, discipline, key, layout, side)


@v1.get("/jobs/{job}/dien/cad")
def v1_electrical_cad(job: str, key: str = "", side: str = "new"):
    return _v1_call(service.electrical_cad, job, key, side)


@v1.post("/jobs/{job}/dien/cad/in-thu")
def v1_plot_electrical_cad(job: str, key: str, side: str = "new"):
    return _v1_call(service.plot_electrical_cad, job, key, side)


@v1.post("/jobs/{job}/steps/{step}")
def v1_run_step(job: str, step: str, only: list[str] = Query(default=[]), force: bool = False, workers: int = Query(6, ge=1, le=32)):
    """Chạy một bước dựng và đợi xong. Lâu (vài phút) với hai-ben / the / may: client đặt timeout đủ dài."""
    tag = (job, step)
    with _busy_lock:
        if tag in _busy:
            return _v1_error("busy", f"bước '{step}' của job '{job}' đang chạy")
        _busy.add(tag)
    try:
        return _v1_call(service.run_step, job, step, [k for x in only for k in x.split(",") if k] or None, force, workers)
    finally:
        with _busy_lock:
            _busy.discard(tag)


@v1.get("/jobs/{job}/files/{path:path}")
def v1_file(job: str, path: str):
    try:
        target = service.file_path(job, path)
    except service.ServiceError as exc:
        return _v1_error(exc.code, exc.message)
    return FileResponse(target)


app.include_router(v1)
