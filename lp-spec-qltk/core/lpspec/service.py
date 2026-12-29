"""LỚP HÀM DỊCH VỤ — một chỗ duy nhất mà mọi cửa vào gọi: dòng lệnh, REST (/v1), MCP, hoặc `import lpspec.service`.

Hợp đồng của mọi hàm ở đây:
  · tham số là kiểu đơn giản (str, int, bool, dict, list) — không nhận đối tượng nội bộ;
  · trả về dict / list ghi được ra JSON;
  · lỗi của người gọi ném ServiceError(code, message) với code ∈ not_found | bad_request | not_ready | skipped | failed;
  · không in ra màn hình, không đọc biến toàn cục ngoài LPSPEC_OUT.

Hệ thống khác tích hợp theo một trong ba cách, cùng một kết quả:
    Python   from lpspec import service; service.digest("prj-30_7-vs-30_11")
    REST     GET  http://127.0.0.1:8791/v1/jobs/prj-30_7-vs-30_11/digest
    MCP      công cụ qltk_digest(job="prj-30_7-vs-30_11")     (python -m lpspec.mcp_server)
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import threading
import time
from collections import Counter
from pathlib import Path

from .config import OUT_DIR, Skip, use_job

_JOB_RE = re.compile(r"^(?!\.+$)[A-Za-z0-9._-]{1,80}$")
API_VERSION = "v1"
_step_lock = threading.RLock()            # hồ sơ dự án đi theo biến môi trường của tiến trình, nên trong một tiến trình chỉ một bước chạy tại một lúc


class ServiceError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code, self.message = code, message


# ------------------------------------------------------------------ các bước dựng (đăng ký một chỗ)

def _step_equipment(job_dir, **kw):
    from . import equipment
    r = equipment.run(job_dir)
    return {"file": "equipment.json", "n_tags": r["n_tags"], "n_sheets": r["n_sheets"]}


def _step_systems(job_dir, **kw):
    from . import systems
    r = systems.run(job_dir)
    return {"file": "systems.json", "n_rows": r["n_rows"], "n_flows": len(r["flows"]), "n_major": len(r["major"])}


def _step_riser_stacks(job_dir, **kw):
    from . import riser_stack
    return riser_stack.run(job_dir, only=kw.get("only"))


def _no_pipes(job_dir) -> None:
    pairs = json.loads((job_dir / "pairs.json").read_text(encoding="utf-8"))["pairs"]
    if any(p["group"] == "Kiến trúc" for p in pairs) and all(p["group"] in ("Kiến trúc", "Khác") for p in pairs):
        raise Skip("hồ sơ chỉ có bản vẽ kiến trúc, không có ống, ống gió, thang máng để đo; số bộ cửa nằm ở bước kien-truc")


def _step_quantity(job_dir, **kw):
    from . import quantity
    _no_pipes(job_dir)
    return quantity.run(job_dir, only=kw.get("only"), workers=kw.get("workers") or 6)


def _step_takeoff(job_dir, **kw):
    from . import takeoffview
    _no_pipes(job_dir)
    if not (job_dir / "quantity.json").is_file():
        raise FileNotFoundError("bước 'tuyen' cần quantity.json — chạy bước khoi-luong trước")
    return takeoffview.build(job_dir, workers=kw.get("workers") or 6, only=kw.get("only"), force=bool(kw.get("force")))


MEP_SHOPS = {"fp": ("shop-chua-chay", "chữa cháy"), "acmv": ("shop-acmv", "điều hoà thông gió")}       # bộ môn -> (tên bước, tên gọi)


def _step_mep_shop(discipline: str):
    def run(job_dir, **kw):
        """Dựng bộ shop DXF, DWG của một bộ môn cơ điện từ tuyến đã đo; tờ không có số đo của bộ môn thì bỏ qua kèm lý do."""
        from . import mep_shop_view
        if not (job_dir / "tuyen").is_dir():
            raise FileNotFoundError(f"bước '{MEP_SHOPS[discipline][0]}' cần tuyen/ — chạy bước khoi-luong rồi tuyen trước")
        keys = list(kw.get("only") or mep_shop_view.sheets_of(job_dir, discipline))
        if not keys:
            raise Skip(f"hồ sơ không có tờ {MEP_SHOPS[discipline][1]} nào đã đo tuyến")
        return mep_shop_view.build(job_dir, discipline, keys=keys, workers=min(kw.get("workers") or 3, 6))
    return run


def _step_electrical_cad(job_dir, **kw):
    """Chỉ dựng lại trang tờ và bản shop CAD từ kết quả bốc điện đã có: dùng sau khi đổi thiết lập CAD (khổ, tỉ lệ, khung tên)."""
    from . import electrical_view
    return electrical_view.build(job_dir, workers=max(kw.get("workers") or 6, 12), only=kw.get("only"), force=bool(kw.get("force")), log=kw.get("log"))["cad"]


def _step_electrical(job_dir, **kw):
    from . import electrical_job, electrical_view
    only, workers = kw.get("only"), max(kw.get("workers") or 6, 12)
    before = electrical_job._json(job_dir / "dien.json", {}).get("answers")
    r = electrical_job.run(job_dir, only=only, workers=workers, force=bool(kw.get("force")))
    if before != electrical_job.read_answers(job_dir):              # câu trả lời áp cho mọi tờ: dựng lại hết, không để trang mang số cũ
        only = None
    view = electrical_view.build(job_dir, workers=workers, only=only)
    if (job_dir / "khoi-luong.html").is_file():                    # trang khối lượng chung dựng trước bước này: thêm lối vào phần bốc điện
        from . import takeoffview
        takeoffview.write_index(job_dir)
    return {**r, "view": view}


def _step_arch(job_dir, **kw):
    from . import arch
    pairs = json.loads((job_dir / "pairs.json").read_text(encoding="utf-8"))["pairs"]
    if not any(p["group"] == "Kiến trúc" for p in pairs):
        raise Skip("hồ sơ không có bản vẽ kiến trúc")
    r = arch.run(job_dir, workers=min(kw.get("workers") or 5, 6), only=kw.get("only"))
    return {**r, **_script("xuat_kien_truc")(job_dir)}


def _step_dataset(job_dir, **kw):
    from . import dataset
    return dataset.build(job_dir, log=lambda *a: None)


def _step_products(name):
    def fn(job_dir, only=None, force=False, workers=6, **kw):
        from . import products
        return getattr(products, name)(job_dir, workers, only, force, log=lambda *a: None)
    return fn


def _step_cad(job_dir, **kw):
    from . import caddiff
    return caddiff.run(job_dir, workers=min(kw.get("workers") or 4, 6))


def _step_cad_takeoff(job_dir, **kw):
    from . import cadtakeoff
    return cadtakeoff.run(job_dir, workers=min(kw.get("workers") or 4, 6))


def _step_layout(job_dir, **kw):
    from . import layoutboard
    if not (Path(job_dir) / "loai_can_goc.json").is_file():
        raise Skip("chưa có loai_can_goc.json; hồ sơ có tờ điển hình của bản phát hành đầu thì chạy scripts/doi_chieu_loai_can.py trước")
    return layoutboard.build(job_dir)


def _step_units(job_dir, **kw):
    rs = json.loads((Path(job_dir) / "room_schedule.json").read_text(encoding="utf-8"))
    if not any(v["old"] or v["new"] for v in rs["floor_totals"].values()):
        raise Skip("; ".join(rs.get("warnings") or []) or "mặt bằng không có thẻ phòng (ô số phòng, ô mã căn bên phải hoặc bên dưới, diện tích bên dưới) nên không có loại căn để tô")
    return _script("to_loai_can", ok=(0, 3))(job_dir)


def _script(name: str, ok=(0,)):
    """Bước chạy bằng script độc lập (scripts/<name>.py --job …); trả các dòng tóm tắt script in ra. Mã thoát 3 = xong nhưng có cảnh báo."""
    def fn(job_dir, **kw):
        import subprocess
        import sys
        path = Path(__file__).resolve().parents[2] / "scripts" / f"{name}.py"
        r = subprocess.run([sys.executable, "-X", "utf8", str(path), "--job", str(job_dir)], capture_output=True, text=True, encoding="utf-8", timeout=900)
        if r.returncode not in ok:
            raise RuntimeError(f"{name}.py thoát {r.returncode}: {(r.stderr or r.stdout).strip()[-400:]}")
        return {"log": r.stdout.strip().splitlines()[-6:]}
    return fn


def _step_report(job_dir, **kw):
    from . import report
    return {"file": Path(report.build(job_dir)).name}


# tên bước -> (hàm, cần file nào trước, sinh ra gì, mô tả)
STEPS: dict = {
    "cad":        (_step_cad, ["job.json"], "cad.json", "So .dwg / .dxf hai thư mục: thực thể, lớp, chữ, xref; kèm PDF khoanh chỗ đổi và so-sanh-cad.html."),
    "khoi-luong-cad": (_step_cad_takeoff, ["job.json"], "khoi_luong_cad.json", "Khối lượng từ .dwg / .dxf: mét nét theo lớp, số khối, bộ cũ | mới; trang khoi-luong-cad.html. Chạy sau `cad`."),
    "thiet-bi":   (_step_equipment, ["pairs.json"], "equipment.json", "Thiết bị theo mã: thông số, đoạn ống, luồng gió, nguồn cấp; so cũ | mới; lệch cơ - điện."),
    "he-thong":   (_step_systems, ["pairs.json"], "systems.json", "Bóc nhãn theo hệ: cỡ ống, ống gió, thang máng, busduct, tủ điện trên sơ đồ nguyên lý, thiết bị lớn."),
    "truc-dung":  (_step_riser_stacks, ["pairs.json"], "truc-dung.json", "Trục đứng trên sơ đồ nguyên lý (nước, thoát nước, gió, chữa cháy, thang máng): mỗi trục có tên nếu bản vẽ ghi, mã hệ, cỡ theo từng khoảng tầng kèm bbox nhãn nguồn; khoảng không có nhãn ghi 'không đọc được', không nội suy. Nhiều hệ chung hộc thì tách theo mã hệ. only = khoá tờ."),
    "khoi-luong": (_step_quantity, ["pairs.json"], "quantity.json", "Khối lượng sơ bộ: opentakeoff đo mạng tuyến trên PDF mặt bằng, tỉ lệ suy từ kích thước, hệ theo nhãn và bảng BOQ; kèm boq_so_bo.json."),
    "tuyen":      (_step_takeoff, ["pairs.json"], "tuyen/", "Tô tuyến đã đo lên bản vẽ: trang HTML tích chọn từng ống, hệ, cỡ, mạng (tổng mét chạy theo, xuất CSV và dòng BOQ) và PDF có chú thích chọn được."),
    "dien":       (_step_electrical, ["pairs.json"], "dien/", "Bốc điện: đọc bảng ký hiệu, gọi tên thiết bị, ghép mạch (nối tiếp, vòng, nhánh), về tủ, tuyến thi công, lên xuống; trang dien/index.html để thiết lập và duyệt, kèm PDF và bản shop DXF, DWG theo mẫu CAD của nhà thầu (layout, khung tên, tỉ lệ)."),
    "dien-cad":   (_step_electrical_cad, ["dien.json"], "dien/cad.json", "Dựng lại bản shop điện dạng CAD (DXF, DWG, layout, khung tên) theo thiết lập CAD của hồ sơ, không bốc điện lại. Chạy sau `dien`, mỗi khi đổi <job>/cad-shop.json."),
    "shop-chua-chay": (_step_mep_shop("fp"), ["quantity.json"], "shop/fp.json", "Bộ shop chữa cháy dạng CAD (DXF, DWG theo mẫu của nhà thầu): ống đậm theo cỡ, đầu phun, nhãn cỡ, chuỗi kích thước, bảng thống kê. Chạy sau `tuyen`. only = khoá tờ."),
    "shop-acmv":  (_step_mep_shop("acmv"), ["quantity.json"], "shop/acmv.json", "Bộ shop điều hoà thông gió dạng CAD (DXF, DWG): ống gió hai mép kèm cỡ, ống nước lạnh, nước ngưng, gas, thiết bị, kích thước định vị, bảng thống kê. Chạy sau `tuyen`. only = khoá tờ."),
    "kien-truc":  (_step_arch, ["pairs.json"], "kiem-soat-kien-truc.html", "Kiểm soát thiết kế kiến trúc theo năm nội dung: phòng, cửa, vách, cao độ, cấu tạo ghép theo mã; PDF cũ | mới có mây và ghi chú hai bên, Excel, khối lượng cửa, điều cần hỏi thiết kế."),
    "hai-ben":    (_step_products("build_split"), ["pairs.json"], "pdf_split/", "PDF hai bên toàn tờ cũ | mới + bảng thay đổi."),
    "the":        (_step_products("build_cards"), ["pairs.json"], "pdf_cards/", "Thẻ từng điểm: ảnh cắt cũ | mới + mây + chữ đổi gì."),
    "may":        (_step_products("build_cloud"), ["pairs.json"], "pdf_cloud/", "Mây đánh dấu ngay trên tờ mới và tờ cũ (chú thích PDF) + bảng kê điểm."),
    "loai-can":   (_step_units, ["room_schedule.json"], "pdf_can/", "Tô vị trí từng loại căn trên mặt bằng cũ | mới, mỗi tầng một PDF, kèm bảng tổng hợp."),
    "bang-layout": (_step_layout, ["pairs.json"], "bang-layout-loai-can.pdf", "Bảng layout loại căn theo tầng cũ | mới; cần loai_can_goc.json."),
    "du-lieu":    (_step_dataset, ["pairs.json"], "dataset/", "Bộ dữ liệu chuẩn: bảng JSONL + Parquet, lược đồ, digest."),
    "can-ho":     (_script("thong_ke_can"), ["pairs.json"], "room_schedule.json", "Đếm căn hộ, phòng theo mã và theo tầng ở hai bộ."),
    "excel":      (_script("xuat_excel"), ["pairs.json", "analysis.json"], "thay-doi.xlsx", "Sổ Excel: bản vẽ, thay đổi chữ, căn hộ, loại căn gốc, khối lượng; sheet NGUON báo bảng nào cũ hơn dữ liệu."),
    "bao-cao":    (_step_report, ["pairs.json", "analysis.json"], "bao-cao.html", "Báo cáo HTML."),
}
ORDER = ["cad", "khoi-luong-cad", "can-ho", "thiet-bi", "he-thong", "khoi-luong", "tuyen", "dien", "shop-chua-chay", "shop-acmv", "kien-truc", "hai-ben", "the", "may", "loai-can", "bang-layout", "du-lieu", "excel", "bao-cao"]     # thứ tự khi chạy cả chuỗi sau so-sanh


def steps() -> list[dict]:
    return [{"step": k, "needs": v[1], "produces": v[2], "description": v[3]} for k, v in STEPS.items()]


def job_dir(job: str) -> Path:
    if not _JOB_RE.match(job or ""):
        raise ServiceError("bad_request", "tên job chỉ gồm chữ, số, dấu chấm, gạch dưới, gạch ngang")
    d = OUT_DIR / job
    if not d.is_dir():
        raise ServiceError("not_found", f"không có job '{job}' trong {OUT_DIR}")
    return d


def run_step(job: str, step: str, only: list | None = None, force: bool = False, workers: int = 6) -> dict:
    """Chạy một bước dựng. Trả {step, seconds, result}."""
    if step not in STEPS:
        raise ServiceError("bad_request", f"không có bước '{step}' — các bước: {', '.join(STEPS)}")
    d = job_dir(job)
    fn, needs, _produces, _desc = STEPS[step]
    missing = [n for n in needs if not (d / n).exists()]
    if missing:
        raise ServiceError("not_ready", f"bước '{step}' cần {', '.join(missing)} — chạy bước trước đó")
    t0 = time.perf_counter()
    try:
        with _step_lock:
            use_job(d)
            result = fn(d, only=only or None, force=force, workers=workers)
    except Skip as exc:
        raise ServiceError("skipped", str(exc)) from exc
    except (FileNotFoundError, KeyError) as exc:
        raise ServiceError("not_ready" if isinstance(exc, FileNotFoundError) else "not_found", str(exc).strip("'\"")) from exc
    except RuntimeError as exc:
        raise ServiceError("failed", str(exc)) from exc
    return {"step": step, "seconds": round(time.perf_counter() - t0, 1), "result": result}


# ------------------------------------------------------------------ đọc

def list_jobs() -> list[dict]:
    out = []
    if OUT_DIR.is_dir():
        for d in sorted(OUT_DIR.iterdir()):
            if d.is_dir() and (d / "job.json").is_file():
                out.append({"job": d.name, "compared": (d / "pairs.json").is_file(), "dataset": (d / "dataset" / "digest.json").is_file(),
                            "report": (d / "bao-cao.html").is_file()})
    return out


def _read(d: Path, name: str):
    p = d / name
    if not p.is_file():
        raise ServiceError("not_ready", f"chưa có {name} — chạy bước tương ứng (xem service.steps())")
    return json.loads(p.read_text(encoding="utf-8"))


def digest(job: str) -> dict:
    """Bản tóm tắt < 8 KB: số cặp theo trạng thái, số điểm, thiết bị theo họ, luồng hệ, sản phẩm đã dựng."""
    d = job_dir(job)
    out = _read(d, "dataset/digest.json")
    if "products" in out:
        out["products"] = {k: (d / k).exists() for k in out["products"]}             # bước excel, bao-cao chạy sau du-lieu nên phải nhìn lại thư mục
    return out


def tables(job: str) -> dict:
    d = job_dir(job)
    return {"schema": _read(d, "dataset/schema.json"), "manifest": _read(d, "dataset/manifest.json")}


def query(job: str, table: str, where: dict | None = None, contains: str = "", fields: list | None = None,
          limit: int = 100, offset: int = 0, sort: str = "") -> dict:
    """Lọc một bảng của bộ dữ liệu. where = {cột: giá trị}; contains = chuỗi con; sort = cột hoặc -cột."""
    from . import dataset
    d = job_dir(job)
    try:
        rows = dataset.table(d, table)
    except KeyError as exc:
        raise ServiceError("bad_request", str(exc).strip("'\"")) from exc
    except FileNotFoundError as exc:
        raise ServiceError("not_ready", str(exc)) from exc
    cols = {c[0] for c in dataset.TABLES[table][2]}
    bad = [k for k in list(where or {}) + list(fields or []) + ([sort.lstrip("-")] if sort else []) if k not in cols]
    if bad:
        raise ServiceError("bad_request", f"bảng '{table}' không có cột {', '.join(sorted(set(bad)))} — các cột: {', '.join(sorted(cols))}")
    return {"table": table, **dataset.query(rows, where, contains, fields, min(max(int(limit), 0), 5000), max(int(offset), 0), sort)}


def sheet(job: str, key: str) -> dict:
    """Mọi thứ về một tờ: cặp, điểm thay đổi, thiết bị đổi, dòng cỡ đổi số, đường dẫn sản phẩm."""
    one = query(job, "pairs", {"key": key}, limit=1)["rows"]
    if not one:
        raise ServiceError("not_found", f"job '{job}' không có tờ '{key}'")
    eq_new = query(job, "equipment", {"key": key, "side": "new"}, limit=5000)
    eq_old = query(job, "equipment", {"key": key, "side": "old"}, limit=5000)
    d = job_dir(job)
    sy = json.loads((d / "systems.json").read_text(encoding="utf-8"))["by_pair"].get(key, []) if (d / "systems.json").is_file() else []
    eqd = json.loads((d / "equipment.json").read_text(encoding="utf-8"))["by_pair"].get(key) if (d / "equipment.json").is_file() else None
    return {"pair": one[0], "points": query(job, "points", {"key": key}, limit=5000)["rows"],
            "equipment": {"n_old": eq_old["total"], "n_new": eq_new["total"],
                          "added": (eqd or {}).get("added", []), "removed": (eqd or {}).get("removed", []), "changed": (eqd or {}).get("changed", [])},
            "size_rows_changed": sy, "arch_points": query(job, "arch_points", {"key": key}, limit=5000)["rows"] if (d / "dataset" / "arch_points.jsonl").is_file() else [],
            "files": {k: one[0][k] for k in ("pdf_highlight", "pdf_split", "pdf_cards", "pdf_cloud") if one[0].get(k)}}


def equipment_of(job: str, tag: str) -> dict:
    """Một mã thiết bị: sổ đăng ký, mọi lần xuất hiện ở hai bộ, các thay đổi."""
    tag = tag.strip().upper()
    reg = query(job, "equipment_register", {"tag": tag}, limit=1)["rows"]
    if not reg:
        near = query(job, "equipment_register", contains=tag, fields=["tag"], limit=12)["rows"]
        raise ServiceError("not_found", f"không có mã '{tag}'" + (f" — gần giống: {', '.join(r['tag'] for r in near)}" if near else ""))
    return {"register": reg[0], "instances": query(job, "equipment", {"tag": tag}, limit=500)["rows"],
            "changes": query(job, "equipment_changes", {"tag": tag}, limit=200)["rows"],
            "points": query(job, "points", {"equipment_tag": tag}, limit=200, fields=["point_id", "key", "kind", "label"])["rows"]}


def system_flows(job: str, flow: str = "") -> dict:
    """Luồng từng hệ: số nhãn theo cỡ cũ | mới, tủ điện trên sơ đồ nguyên lý, thiết bị lớn. flow = lọc theo tên luồng (chuỗi con)."""
    sy = _read(job_dir(job), "systems.json")
    fl = [f for f in sy["flows"] if flow.upper() in f["flow"].upper()] if flow else sy["flows"]
    if flow and not fl:
        raise ServiceError("not_found", f"không có luồng chứa '{flow}' — các luồng: {', '.join(f['flow'] for f in sy['flows'])}")
    out = {"flows": fl, "unclassified_pipe_codes": sy["unclassified_pipe_codes"]}
    if not flow:
        out.update({"panels_sld": sy["panels_sld"], "major_summary": sy["major_summary"]})
    else:
        names = {f["flow"] for f in fl}
        out["major"] = [m for m in sy["major"] if m["flow"] in names]
    return out


def riser_stacks(job: str, key: str = "", side: str = "", system: str = "") -> dict:
    """Trục đứng trên sơ đồ nguyên lý (bước truc-dung): mỗi trục là một tuyến đứng có tên (nếu bản vẽ ghi), mã hệ, và cỡ theo từng khoảng tầng.

    key = khoá tờ; side = "old" | "new"; system = mã hệ ghi trên nhãn (ví dụ SAD, CW); bỏ trống thì không lọc theo mục đó.
    Khoảng tầng không có nhãn cỡ ghi "không đọc được" kèm lý do, không bao giờ mượn cỡ của khoảng kề bên; nhiều cỡ trong cùng khoảng thì nêu hết
    ở other_sizes. Danh sách rỗng thì `reason` nói vì sao. Chưa dựng thì chạy run_step(job, "truc-dung")."""
    d = job_dir(job)
    full = _read(d, "truc-dung.json")
    if side and side not in ("old", "new"):
        raise ServiceError("bad_request", "side phải là 'old' hoặc 'new'")
    keys = sorted({s["key"] for s in full["sheets"]})
    if key and key not in keys:
        raise ServiceError("not_found", f"bước truc-dung không đọc tờ '{key}'; các tờ đã đọc: {keys[:5]}")
    want = system.strip().upper()
    stacks = [s for s in full["stacks"] if (not key or s["key"] == key) and (not side or s["side"] == side) and (not want or s["system"].upper() == want)]
    sheets = [s for s in full["sheets"] if (not key or s["key"] == key) and (not side or s["side"] == side)]
    reason = full["reason"] or ("" if stacks else "không trục nào khớp bộ lọc key, side, system")
    return {"reason": reason, "n_sheets": len(sheets), "n_stacks": len(stacks), "sheets": sheets, "stacks": stacks}


# ------------------------------------------------------------------ đọc mặt bằng cơ điện theo căn (bước mat-bang; không gắn với hồ sơ so sánh)

PLAN_OPS = {"doc-can": "plan_read", "doc-du-an": "plan_project", "doc-lai": "plan_load", "liet-ke": "plan_list", "cho-de": "plan_overlaps", "truc": "plan_risers",
            "ghep-so-do": "plan_link_schematic", "hoc-ky-hieu": "plan_learn_symbol"}      # tên thao tác (dòng lệnh mat-bang <tên>, REST /v1/mat-bang/<tên>) -> hàm; MCP là qltk_<tên hàm>


def _plan(fn, *args, **kwargs):
    """Gọi plan_store, đổi lỗi thường gặp sang mã lỗi của lớp dịch vụ."""
    try:
        return fn(*args, **kwargs)
    except FileNotFoundError as exc:
        raise ServiceError("not_found", str(exc)) from exc
    except (ValueError, KeyError, TypeError) as exc:                     # JSONDecodeError và lỗi mẫu chữ (re.error không phải ValueError) xem dưới
        raise ServiceError("bad_request", f"{exc}" if isinstance(exc, ValueError) else f"{type(exc).__name__}: {exc}") from exc
    except re.error as exc:
        raise ServiceError("bad_request", f"mẫu chữ trong hồ sơ sai: {exc}") from exc
    except (RuntimeError, OSError) as exc:
        raise ServiceError("failed", f"{type(exc).__name__}: {exc}") from exc


def plan_read(source: str, profile: str, project: str = "du-an", unit: str = "", store: str = "", page: int = 1, mm_pt: float | None = None, material: str = "", size_table: str = "",
              colour_table: str = "", force: bool = False) -> dict:
    """Đọc mặt bằng cơ điện của MỘT căn (.dwg, .dxf không mở AutoCAD, hoặc .pdf) thành JSON nút + cạnh, ba bản vẽ SVG, cất vào kho theo dự án.

    profile: hồ sơ dự án (lớp → hệ, ký hiệu, nền), mẫu ở profiles/mat-bang/mau.json. material + size_table: bảng cỡ theo vật liệu; bỏ trống thì cỡ dựng để trống.
    mm_pt: số mm thật của một điểm PDF. Trả tóm tắt, cảnh báo và đường dẫn tệp; nội dung đầy đủ lấy bằng plan_load."""
    from . import plan_store
    paths = [local_path(v, k) for v, k in ((source, "source"), (profile, "profile"), (store, "store"), (size_table, "size_table"), (colour_table, "colour_table"))]
    return _plan(plan_store.read, paths[0], paths[1], project, unit, paths[2], page, mm_pt, material, paths[3], paths[4], force)


def plan_project(schedule: str, only: list | None = None, force: bool = False, workers: int = 3) -> dict:
    """Đọc mọi căn của một dự án theo tệp tiến độ (mã căn, thư mục, thứ tự, ngày, trục dùng chung), rồi đối chiếu các căn chung trục, ghi chỉ mục và bảng tầng.
    Căn đọc hỏng được ghi nguyên văn lỗi, các căn khác vẫn chạy. only: chỉ các mã căn này."""
    from . import plan_store
    return _plan(plan_store.run_project, local_path(schedule, "schedule"), only or None, force, workers)


def plan_load(project: str, unit: str, store: str = "", system: str = "", kind: str = "", full: bool = False) -> dict:
    """Đọc lại một căn đã cất, không đọc lại CAD. system: chỉ hệ này; kind: chỉ loại nút này (doan_tuyen, pheu, truc_riser, thiet_bi, phong, tuong…); full: cả tài liệu.
    Không chọn gì thì trả tóm tắt. Luôn có nguon_da_doi: true nghĩa là bản vẽ đã khác lần đọc, phải đọc lại trước khi dùng để dựng."""
    from . import plan_store
    doc = _plan(plan_store.load, project, unit, local_path(store, "store"))
    if full or system or kind:
        return plan_store.pick(doc, system, kind)
    return {**plan_store.brief(doc, plan_store.folder(project, store)), "nguon_da_doi": doc["nguon_da_doi"], "cho_nguoi_quyet": doc["cho_nguoi_quyet"], "chieu_dai_ve_truc": doc["chieu_dai_ve_truc"]}


def plan_list(project: str, store: str = "") -> list:
    """Các căn đã đọc của một dự án: tầng, số nét từng hệ, số trục, số chỗ đè, bản vẽ đã đổi hay chưa."""
    from . import plan_store
    return _plan(plan_store.units, project, local_path(store, "store"))


def plan_overlaps(project: str, unit: str, store: str = "", limit_mm: float | None = None) -> dict:
    """Bản chồng các hệ của một căn trong khoang trần đang xét, ba loại: trung_lan (song song chồng lên nhau: lỗi, kể cả khác cao độ), giao_cat (được phép, chờ cao độ,
    kèm chênh tim tối thiểu), sat (song song khác làn nhưng gần: cảnh báo). limit_mm: chỉ giữ cặp sát nhau có mép–mép dưới mức này. Chưa có cao độ, phải nói rõ khi trả lời."""
    from . import plan_store
    doc = _plan(plan_store.load, project, unit, local_path(store, "store"))
    k = doc["khoang_ho"]
    near = [t for t in k["sat"] if limit_mm is None or (t["mep_mep"] is not None and t["mep_mep"] < limit_mm)]
    return {"can": doc["key"]["can"], "nguon_da_doi": doc["nguon_da_doi"], **{x: k[x] for x in ("khoang_tran_xet", "thoat_dung_chung", "gia_dinh", "vat_lieu_gia_dinh", "co_cao_do", "canh_bao_cao_do", "trung_lan", "giao_cat")}, "sat": near,
            "de_tim_tim": [n for n in doc["nodes"] if n["type"] == "cho_de"]}


def plan_risers(project: str, unit: str, store: str = "") -> dict:
    """Trục đứng của một căn kèm lý do nhận, hộp trục, tuyến kéo về từng trục, hướng từ từng điểm đấu về trục, và mạng nào không về trục."""
    from . import plan_store
    doc = _plan(plan_store.load, project, unit, local_path(store, "store"))
    by = {n["id"]: n for n in doc["nodes"]}
    pulls = Counter(e["to"] for e in doc["edges"] if e["type"] == "keo_ve_riser")
    return {"can": doc["key"]["can"], "nguon_da_doi": doc["nguon_da_doi"], "truc": [{**n, "so_doan_keo_ve": pulls[n["id"]]} for n in doc["nodes"] if n["type"] == "truc_riser"], "hop_truc": [n for n in doc["nodes"] if n["type"] == "hop_truc"],
            "huong_ve_truc": [{"tu": by[e["from"]]["type"], "xy": by[e["from"]]["xy"], "he": by[e["from"]]["he"], **{k: e[k] for k in ("to", "vecto", "thang_mm", "theo_ong_mm", "tuong_chan")}} for e in doc["edges"] if e["type"] == "huong_ve_truc"],
            "khong_ve_truc": [w["chu"] for w in doc["canh_bao"] if w["ma"] == "khong_ve_truc"], "so_do": doc.get("so_do") or {"trang_thai": "chưa ghép sơ đồ nguyên lý (plan_link_schematic)"}}


def plan_link_schematic(project: str, unit: str, pdf: str = "", job: str = "", shaft: str = "", store: str = "") -> dict:
    """Ghép trục đứng của một căn với trục trên sơ đồ nguyên lý, theo hệ, tầng và tên trục. Đầu vào: pdf (tệp sơ đồ) hoặc job (hồ sơ đã chạy bước truc-dung).
    Nhiều trục cùng hợp thì ghi hết ở trạng thái nhieu_ung_vien, không chọn hộ."""
    from . import plan_store
    if job:
        job_dir(job)
    return _plan(plan_store.link_schematic, project, unit, local_path(pdf, "pdf"), job, shaft, local_path(store, "store"))


def plan_learn_symbol(source: str, profile: str, kind: str, handle: str = "", x: float | None = None, y: float | None = None, code: str = "", words: list | None = None, page: int = 1,
                      mm_pt: float | None = None) -> dict:
    """Học dấu hiệu hình của một ký hiệu mẫu người dùng chỉ (handle, hoặc toạ độ x, y trên bản vẽ). kind: pheu | dau_ong | thong_tac | thong_hoi | ngat_net | mui_ten.
    Trả dòng để dán vào ky_hieu của hồ sơ và số chỗ trên bản vẽ khớp dấu hiệu đó. Không tự ghi vào hồ sơ."""
    from . import plan_store
    return _plan(plan_store.learn, local_path(source, "source"), local_path(profile, "profile"), kind, handle, x, y, code, words, page, mm_pt)


# ------------------------------------------------------------------ dựng xref căn hộ, hành lang (gói con lpspec.xref; không gắn với hồ sơ so sánh)

XREF_OPS = {"kiem-may": "xref_health", "tao-ho-so": "xref_new_profile", "ho-so": "xref_info", "liet-ke": "xref_items", "xem": "xref_scan", "khung-cat": "xref_clips", "dung": "xref_build", "kiem": "xref_check",
            "giao": "xref_deliver", "mat-bang": "xref_floor", "so-sanh": "xref_compare", "moc": "xref_baseline", "cap-nhat": "xref_review", "chap-nhan": "xref_accept"}      # REST /v1/xref/<tên> -> hàm; MCP là qltk_<tên hàm>; dòng lệnh `xref <tên>`
_xref_lock = threading.Lock()             # kho mảnh cắt và thư mục tạm của một dự án dùng chung: trong một tiến trình chỉ một việc xref chạy tại một lúc


def _xref(profile: str, call, root: str = ""):
    """Mở hồ sơ dự án rồi gọi XrefMep; lỗi hồ sơ -> bad_request, AutoCAD hỏng -> failed."""
    where, base = local_path(profile, "profile"), local_path(root, "root")

    def run():
        from .xref.service import XrefMep
        with _xref_lock:
            return call(XrefMep(where, base or None))
    return _plan(run)


def xref_health() -> dict:
    """Máy này đủ AutoCAD (bản đầy đủ) và thư viện để dựng xref chưa, có sẵn những hồ sơ dự án nào."""
    from .xref.service import XrefMep
    return XrefMep.health()


def xref_new_profile(name: str, root: str) -> dict:
    """Tạo hồ sơ dự án trống cho thư mục CAD `root`, đặt trong thư mục hồ sơ xref (ngoài skill). Không ghi đè hồ sơ đã có."""
    from .xref import service as xref
    return {"profile": _plan(xref.new_profile, name, local_path(root, "root"))}


def xref_info(profile: str, root: str = "") -> dict:
    """Thông tin hồ sơ dự án và kết quả soát: tệp nguồn, vùng cắt, gốc toạ độ, tệp thành phẩm trùng nhau. Đọc hết `problems`, `warnings` trước khi dựng."""
    return _xref(profile, lambda x: {**x.info(), **x.validate()}, root)


def xref_items(profile: str, set_name: str, only: list | None = None) -> list:
    """Các mục của một bộ (can-ho, hanh-lang…), mục nào đã giao, mục nào không được đụng. only: mã hoặc mẫu có dấu *, ví dụ "31-33/*"."""
    return _xref(profile, lambda x: x.items(set_name, only or None))


def xref_scan(profile: str, file: str, plan: str = "") -> dict:
    """Đọc một bản DWG trong hồ sơ: xref, điểm chèn, lớp, khối lớn; có `plan` thì tìm gốc của mặt bằng đó trong bản vẽ. Dùng khi lập hồ sơ dự án mới."""
    return _xref(profile, lambda x: x.scan(file, plan or None))


def xref_clips(profile: str, source: str) -> list:
    """Khung XCLIP trong một nguồn đã khai: ranh từng căn của bản vẽ điển hình."""
    return _xref(profile, lambda x: x.clips(source))


def xref_build(profile: str, set_name: str, only: list) -> list:
    """Dựng các mục vào thư mục làm việc: mỗi mục một DWG nhiều khung hệ và một xref kiến trúc đã cắt. Chưa ghi gì vào hồ sơ dự án. Phải nêu mục; tất cả thì ["*"]."""
    if not only:
        raise ServiceError("bad_request", 'nêu mục cần dựng trong only, ví dụ ["37/*"]; dựng hết thì ["*"]')
    return _xref(profile, lambda x: x.build(set_name, only))


def xref_check(profile: str, set_name: str, only: list | None = None, delivered: bool = False) -> list:
    """Kiểm độc lập: đọc lại thành phẩm, so từng đối tượng với bản nguồn. delivered: kiểm bộ đang nằm trong hồ sơ dự án. Đạt mới giao được."""
    return _xref(profile, lambda x: x.check(set_name, only or None, delivered))


def xref_deliver(profile: str, set_name: str, only: list | None = None, replace: bool = False, confirm: bool = False) -> dict:
    """Chép bộ đã kiểm đạt vào hồ sơ dự án. confirm=False chỉ liệt kê tệp sẽ chép. replace=True cho thay tệp đã có, bản cũ được cất trước."""
    return _xref(profile, lambda x: x.deliver(set_name, only or None, replace, not confirm))


def xref_floor(profile: str, plan: str, set_name: str = "", bind: bool = False) -> dict:
    """Bản vẽ mặt bằng tổng thể một tầng: link xref sống, hoặc bản độc lập (bind). set_name: thêm một layout cho từng vùng của bộ đó."""
    return _xref(profile, lambda x: x.floor(plan, set_name or None, bind))


def xref_compare(profile: str, set_name: str, only: list | None = None, ref: str = "", title: str = "") -> dict:
    """So một khu vực giữa các tầng theo từng hệ, xuất Excel và PDF. Các mục phải được dựng trước. ref: mục làm nền."""
    return _xref(profile, lambda x: x.compare(set_name, only or None, ref or None, title or None))


def xref_baseline(profile: str, replace: bool = False) -> dict:
    """Ghi mốc nội dung hồ sơ hiện tại để lần phát hành sau biết đổi gì. Đã có mốc thì từ chối, trừ khi replace=True."""
    return _xref(profile, lambda x: x.baseline(None, replace))


def xref_review(profile: str, root: str = "") -> dict:
    """So bản phát hành mới (thư mục CAD `root`) với mốc: tệp nguồn đổi, ĐÚNG những bộ phải dựng lại (`rebuild`), trang báo cáo HTML."""
    return _xref(profile, lambda x: x.review(), root)


def xref_accept(profile: str, root: str = "") -> dict:
    """Sau khi đã dựng, kiểm, giao xong bản mới: lấy lần rà gần nhất làm mốc. Mốc cũ được cất lại."""
    return _xref(profile, lambda x: x.accept(), root)


def electrical_answers(job: str) -> dict:
    """Câu trả lời của người cho bước dien (tên ký hiệu, cao độ, số tầng, quy cách dây, hạng mục không bốc)."""
    from . import electrical_job
    return electrical_job.read_answers(job_dir(job))


def save_electrical_answers(job: str, answers: dict) -> dict:
    """Thay TOÀN BỘ câu trả lời; chạy lại bước dien để tính lại."""
    from . import electrical_job
    d = job_dir(job)
    try:
        return electrical_job.save_answers(d, answers)
    except ValueError as exc:
        raise ServiceError("bad_request", str(exc)) from exc


def cad_standard(job: str = "") -> dict:
    """Quy định bản shop dạng CAD đang dùng (khối `cad` của profile, có phần dự án ghi đè nếu nêu job): khổ giấy, lề, khung tên, cỡ chữ, tỉ lệ, bảng nét in.
    Kèm tình trạng máy: tệp mẫu rút gọn, AutoCAD để đổi DWG và in thử, bảng nét in đã cài chưa."""
    from . import cad_shopdrawing_sheet as sheet
    if job:
        use_job(job_dir(job))
    std = sheet.standard()
    return {"standard": {k: v for k, v in std.items() if not k.startswith("_")}, **sheet.bundle_status(std), "settings_keys": list(sheet.SHEET_KEYS)}


def marker_palette(job: str = "") -> dict:
    """Bảng màu đánh dấu điểm sai khác đang dùng cho mọi bộ môn (khoá `marker` của profile, có phần dự án ghi đè nếu nêu job):
    màu số tròn, màu khung và chữ theo loại thay đổi, màu theo hệ cơ điện, cách chọn màu của từng bộ môn."""
    from . import marker
    if job:
        use_job(job_dir(job))
    return marker.palette()


def point_view(job: str, point: str) -> dict:
    """Vùng nhìn của một điểm sai khác trên bản cũ và bản mới, để phóng tới đúng chỗ trên cả hai bản vẽ.

    point: mã điểm của bước kien-truc, ví dụ "0151-03" (điểm chính) hoặc "0151-n4" (chỗ nhỏ). Trả khổ tờ, ảnh hai bên, khung của điểm và hai vùng nhìn cùng kích thước (toạ độ pt của tờ).
    """
    from . import marker
    d = job_dir(job)
    use_job(d)
    data = _read(d, "kien-truc.json")
    short = str(point).split("-", 1)[0]
    sheet = next((s for s in data["sheets"] if s.get("short") == short), None)
    if not sheet:
        raise ServiceError("not_found", f"hồ sơ '{job}' không có tờ '{short}' (mã điểm '{point}')")
    if not sheet.get("view"):
        raise ServiceError("not_ready", f"tờ '{short}' dựng bằng bản cũ, chưa có vùng nhìn; chạy lại bước kien-truc")
    side = marker.sidecar([sheet])["sheets"][short]
    spot = side["pts"].get(str(point))
    if not spot:
        raise ServiceError("not_found", f"tờ '{short}' không có điểm '{point}'; tờ có {len(side['pts'])} điểm, ví dụ {list(side['pts'])[:3]}")
    return {"point": str(point), "sheet": short, "key": side["key"], "page": [side["w"], side["h"]], "images": side["img"], "no": spot["no"], "type": spot["t"],
            "box": spot["b"], "box_old": spot["o"], "clouds": spot["c"], "clouds_old": spot["co"], "view": spot["v"]}


def local_path(text, what: str) -> str:
    """Từ chối đường dẫn mạng dạng \\\\máy\\thư-mục TRƯỚC khi chạm hệ tệp: Windows tự gửi thông tin đăng nhập tới máy đó, nên một đường dẫn do
    trang web lạ hay do chữ cài trong bản vẽ đưa vào có thể làm lộ thông tin. Ổ đĩa mạng đã gán chữ (Z:) vẫn dùng được; cần đường dẫn mạng
    trực tiếp thì đặt LPSPEC_ALLOW_UNC=1."""
    s = str(text or "")
    if s.replace("/", "\\").startswith("\\\\") and not os.environ.get("LPSPEC_ALLOW_UNC"):
        raise ServiceError("bad_request", f"{what} là đường dẫn mạng ({s[:40]}): gán ổ đĩa mạng rồi dùng đường dẫn ổ đĩa (ví dụ Z:\\…), hoặc đặt LPSPEC_ALLOW_UNC=1")
    return s


RUN_FILE = "chay.json"                        # trạng thái lượt so sánh của một hồ sơ; nằm trên đĩa để REST, MCP và dòng lệnh cùng thấy


def _alive(pid: int) -> bool:
    from . import runjob
    return runjob.alive(pid)


def _run_state(d: Path) -> dict:
    from . import runjob
    st = runjob.read_state(d / RUN_FILE)
    if st.get("state") == "running":
        pid = int(st.get("pid") or 0)
        if pid == 0:                                                  # vừa khởi chạy, tiến trình chạy lệnh chưa kịp ghi số của nó
            live = time.time() - float(st.get("started") or 0) < 20
        else:
            live = runjob.alive(pid)
            born, now_born = st.get("proc_started"), runjob.proc_start(pid) if live else None
            if live and born and now_born and abs(now_born - born) > 2.0:
                live = False                                          # số tiến trình đã được cấp lại cho một chương trình khác
        if not live:
            st["state"] = "ended"                                     # tiến trình chạy lệnh tắt mà chưa ghi mã thoát (bị tắt, máy khởi động lại): xem log
    return st


def running_compare() -> str:
    """Tên hồ sơ đang có lượt so sánh chạy, hoặc chuỗi rỗng."""
    if OUT_DIR.is_dir():
        for d in sorted(OUT_DIR.iterdir()):
            if d.is_dir() and (d / RUN_FILE).is_file() and _run_state(d).get("state") == "running":
                return d.name
    return ""


def _exclusive(path: Path, stale_s: float = 60.0) -> bool:
    """Giữ một tệp khoá tạo bằng O_EXCL (hai tiến trình khác nhau cùng thấy). Khoá cũ hơn `stale_s` giây là của tiến trình đã chết: lấy lại."""
    path.parent.mkdir(parents=True, exist_ok=True)
    for _ in range(2):
        try:
            os.close(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
            return True
        except FileExistsError:
            try:
                if time.time() - path.stat().st_mtime < stale_s:
                    return False
                path.unlink()
            except OSError:
                return False
    return False


def start_compare(job: str, old: str, new: str, workers: int = 5, dpi: int = 144, project: str = "", _cmd: list | None = None) -> dict:
    """Khởi chạy một lượt so sánh hai thư mục bản vẽ (cả quy trình: kiểm kê, so sánh, phân tích, các bước dựng) ở tiến trình riêng rồi trả về ngay.

    old, new: thư mục bộ phát hành cũ và mới (PDF, DWG, DXF chung hay chia thư mục con). project: tên hồ sơ dự án trong profiles/du-an, trống là tự nhận.
    Mỗi lúc chỉ một lượt chạy (tốn nhiều tiến trình và bộ nhớ). Theo dõi bằng compare_status(job); nhật ký ở <job>/chay.log.
    Tiến trình chạy lệnh tự ghi trạng thái và mã thoát vào <job>/chay.json, nên chương trình khởi chạy tắt giữa chừng thì kết quả vẫn được ghi.
    """
    from . import runjob
    if not _JOB_RE.match(job or ""):
        raise ServiceError("bad_request", "tên job chỉ gồm chữ, số, dấu chấm, gạch dưới, gạch ngang")
    workers, dpi = min(16, max(1, int(workers))), min(300, max(72, int(dpi)))       # lời gọi từ ngoài không được đẩy số tiến trình hay độ phân giải lên vô hạn
    for label, p in (("cũ", old), ("mới", new)):
        local_path(p, f"thư mục bản vẽ {label}")
        if not p or not Path(p).is_dir():
            raise ServiceError("bad_request", f"không thấy thư mục bản vẽ {label}: {p}")
    if Path(old).resolve() == Path(new).resolve():
        raise ServiceError("bad_request", "thư mục cũ và thư mục mới là một")
    if project:
        from . import numbering
        if project not in numbering.profiles():
            raise ServiceError("bad_request", f"không có hồ sơ dự án '{project}' trong profiles/du-an")
    gate = OUT_DIR / ".chay.khoa"                                     # kiểm "đang có lượt chạy" và ghi trạng thái phải liền một khối, kể cả giữa trang web và máy chủ MCP
    if not _exclusive(gate):
        raise ServiceError("busy", "đang có một lượt so sánh khác được khởi chạy, đợi vài giây rồi gọi lại")
    try:
        busy = running_compare()
        if busy:
            raise ServiceError("busy", f"đang có lượt so sánh '{busy}' chạy, đợi xong rồi chạy tiếp")
        d = OUT_DIR / job
        d.mkdir(parents=True, exist_ok=True)
        log = d / "chay.log"
        cmd = _cmd or [sys.executable, "-P", "-X", "utf8", "-m", "lpspec", "--job", job, "chay", "--old", str(old), "--new", str(new),       # -P: không nạp mô-đun từ thư mục đang đứng
                       "--workers", str(workers), "--dpi", str(dpi), "--du-an", project]
        runjob.write_state(d / RUN_FILE, {"state": "running", "pid": 0, "started": time.time(), "old": str(old), "new": str(new)})
        core = str(Path(__file__).resolve().parents[1])
        env = {**os.environ, "LPSPEC_OUT": str(OUT_DIR), "PYTHONPATH": os.pathsep.join(x for x in (core, os.environ.get("PYTHONPATH", "")) if x)}
        try:
            proc = subprocess.Popen([sys.executable, "-P", "-X", "utf8", "-m", "lpspec.runjob", str(d / RUN_FILE), str(log), "--", *cmd],
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL, env=env,
                                    creationflags=0x08000000 if os.name == "nt" else 0)                  # CREATE_NO_WINDOW
        except OSError as exc:
            runjob.write_state(d / RUN_FILE, {"state": "failed", "exit": -1, "started": time.time(), "finished": time.time()})
            raise ServiceError("failed", f"không khởi chạy được: {exc}") from exc
        threading.Thread(target=proc.wait, daemon=True).start()       # thu dọn tiến trình con khi nó xong; trạng thái do chính nó ghi
        return {"job": job, "state": "running", "pid": proc.pid, "log": str(log)}
    finally:
        gate.unlink(missing_ok=True)


def compare_status(job: str, tail: int = 4000) -> dict:
    """Lượt so sánh của một hồ sơ đang ở đâu: running | done | failed | ended (tiến trình chạy lệnh tắt giữa chừng, xem log) | unknown (chưa từng chạy qua đây).
    Kèm mã thoát, số giây, đã có pairs.json và bao-cao.html chưa, và đoạn cuối nhật ký."""
    if not _JOB_RE.match(job or ""):
        raise ServiceError("bad_request", "tên job chỉ gồm chữ, số, dấu chấm, gạch dưới, gạch ngang")
    d = OUT_DIR / job
    if not d.is_dir():
        raise ServiceError("not_found", f"không có job '{job}' trong {OUT_DIR}")
    st = _run_state(d)
    log = d / "chay.log"
    try:
        text = log.read_text(encoding="utf-8", errors="replace")[-max(0, int(tail)):] if log.is_file() and tail else ""
    except OSError:
        text = ""
    out = {"job": job, "state": st.get("state", "unknown"), "exit": st.get("exit"), "started": st.get("started"), "finished": st.get("finished"),
           "has_pairs": (d / "pairs.json").is_file(), "has_report": (d / "bao-cao.html").is_file(), "log_tail": text}
    if st.get("started"):
        out["seconds"] = round((st.get("finished") or time.time()) - st["started"], 1)
    return out


def fittings(job: str, key: str = "", side: str = "new") -> dict:
    """Phụ kiện suy từ mạng tuyến đã đo: co (45, 90, góc khác), tê, tê thu, côn, chữ thập; ống mềm, bảo ôn, mét ống đứng, số tầng nhân.

    Không ghi key: bảng tổng cả hồ sơ theo hệ, loại, cỡ (cũ | mới, cặp ghép được, đã nhân số tầng) và ngưỡng đang dùng.
    Có key: từng phụ kiện của một tờ kèm toạ độ trên trang và các tuyến liên quan. Số null nghĩa là chưa đo (thiếu cỡ, độ dày bảo ôn, cao độ tầng).
    """
    d = job_dir(job)
    if not key:
        q = _read(d, "quantity.json")
        if "fittings" not in q:
            raise ServiceError("not_ready", "quantity.json dựng bằng bản cũ, chưa có phụ kiện: chạy lại bước khoi-luong")
        return {"totals": q["fittings"], "params": q.get("fittings_params", {}), "sheets": q.get("fittings_sheets", {})}
    if side not in ("old", "new"):
        raise ServiceError("bad_request", "side phải là 'old' hoặc 'new'")
    safe = re.sub(r"[^A-Za-z0-9._-]", "", key)
    p = d / "tuyen" / side / f"{safe}.json"
    if safe != key or not p.is_file():
        have = sorted(f.stem for f in (d / "tuyen" / side).glob("*.json"))[:5] if (d / "tuyen" / side).is_dir() else []
        raise ServiceError("not_found", f"hồ sơ '{job}' không có tờ '{key}' ở bộ {side} trong tuyen/; ví dụ {have}" if have else f"hồ sơ '{job}' chưa có tuyen/{side}: chạy bước tuyen")
    data = json.loads(p.read_text(encoding="utf-8"))
    if "phu_kien" not in data:
        raise ServiceError("not_ready", f"tờ '{key}' dựng bằng bản cũ, chưa có phụ kiện: chạy lại bước khoi-luong rồi tuyen")
    return data["phu_kien"]


PACK_DIR = "_goi-xem"                         # các gói xem nhẹ nằm cạnh các hồ sơ, không nằm trong hồ sơ


def view_pack(job: str, pdf: str = "nhe", cad: bool = False, max_mb: float = 25.0, pages: list | None = None, dry_run: bool = False) -> dict:
    """Gói xem nhẹ của một hồ sơ: chỉ các trang HTML và tệp mà trang cần (ảnh, toạ độ, Excel), để chép sang máy khác mở xem.

    pdf: "khong" không kèm PDF (nhẹ nhất) | "nhe" kèm bản PDF nhẹ khi có, bỏ PDF lớn hơn max_mb | "day-du" kèm PDF đầy đủ.
    cad: kèm tệp .dwg / .dxf mà trang trỏ tới. pages: chỉ gói các trang này (tên tệp ở gốc hồ sơ); trống = mọi trang ở gốc.
    dry_run: chỉ tính số tệp và dung lượng, không chép. Gói nằm ở <LPSPEC_OUT>/_goi-xem/<job>, kèm tệp <job>-xem.zip.
    """
    from . import viewpack
    d = job_dir(job)
    try:
        planned = viewpack.plan(d, pages or None, pdf, cad, max_mb)
    except ValueError as exc:
        raise ServiceError("bad_request", str(exc)) from exc
    except FileNotFoundError as exc:
        raise ServiceError("not_ready", str(exc)) from exc
    if dry_run:
        return {"job": job, "pdf": pdf, "cad": cad, "max_mb": max_mb, **viewpack.summary(planned)}
    lock = OUT_DIR / PACK_DIR / f"{job}.dang-dung"
    lock.parent.mkdir(parents=True, exist_ok=True)
    try:                                                              # hai lượt dựng cùng một gói sẽ xoá thư mục của nhau: lượt sau bị từ chối
        fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        try:
            owner = int(lock.read_text(encoding="utf-8").strip() or 0)
        except (OSError, ValueError):
            owner = 0
        if _alive(owner):
            raise ServiceError("busy", f"gói xem của '{job}' đang được dựng, đợi xong rồi gọi lại") from None
        lock.unlink(missing_ok=True)                                  # khoá của một tiến trình đã tắt
        fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    try:
        os.write(fd, str(os.getpid()).encode())
        os.close(fd)
        return viewpack.build(d, OUT_DIR / PACK_DIR / job, planned=planned)
    except (ValueError, FileExistsError) as exc:
        raise ServiceError("failed", str(exc)) from exc
    except OSError as exc:                                            # tệp đang mở ở chương trình khác, đĩa đầy, đường dẫn quá dài
        raise ServiceError("failed", f"không dựng được gói xem: {exc}. Đóng tệp đang mở trong gói cũ (nếu có) rồi gọi lại") from exc
    finally:
        lock.unlink(missing_ok=True)


def view_pack_file(job: str) -> Path:
    """Tệp zip của gói xem đã dựng; chưa dựng thì báo not_ready."""
    job_dir(job)
    p = OUT_DIR / PACK_DIR / f"{job}-xem.zip"
    if not p.is_file():
        raise ServiceError("not_ready", f"hồ sơ '{job}' chưa có gói xem: gọi view_pack trước")
    return p


def cad_install_style_sheet() -> dict:
    """Chép bảng nét in đi kèm skill vào thư mục Plot Styles của AutoCAD trên máy này; tệp đã có thì giữ nguyên."""
    from . import cad_shopdrawing_sheet as sheet
    try:
        return sheet.install_style_sheet()
    except FileNotFoundError as exc:
        raise ServiceError("not_ready", str(exc)) from exc


def cad_settings(job: str) -> dict:
    """Thiết lập CAD của hồ sơ (<job>/cad-shop.json): khổ, tỉ lệ, khung tên, ghi chú cho cả hồ sơ (default) và cho từng tờ (sheets)."""
    from . import cad_shopdrawing_sheet as sheet
    return sheet.settings(job_dir(job))


def save_cad_settings(job: str, settings: dict) -> dict:
    """Thay TOÀN BỘ thiết lập CAD của hồ sơ; chạy bước dien-cad để dựng lại bản shop theo thiết lập mới."""
    from . import cad_shopdrawing_sheet as sheet
    d = job_dir(job)
    use_job(d)
    try:
        return sheet.save_settings(d, settings)
    except (ValueError, KeyError) as exc:
        raise ServiceError("bad_request", str(exc).strip("'\"")) from exc


def shop_questions(job: str) -> dict:
    """Những thông số bản shop điện mà bản thiết kế không ghi và hồ sơ chưa trả lời (cao độ lắp theo loại thiết bị, cỡ ống theo số mạch, cách chia tờ tuyến, tên trên khung tên),
    mỗi câu kèm lựa chọn để người dùng bấm. Hỏi TRƯỚC khi dựng shop; câu chưa trả lời thì bản shop giữ mặc định, lõi không tự đặt số."""
    from . import shop_questions as sq
    d = job_dir(job)
    try:
        qs = sq.questions(d)
    except (ValueError, KeyError, OSError) as exc:
        raise ServiceError("failed", f"không đọc được hồ sơ của job '{job}': {exc}") from exc
    return {"job": job, "count": len(qs), "questions": qs}


def shop_answers(job: str, answers: dict) -> dict:
    """Ghi câu trả lời {mã câu: giá trị} cho các câu của shop_questions vào hồ sơ (du-an.json, cad-shop.json). Một mục sai thì từ chối cả lượt, không ghi gì.
    Sau đó chạy bước dien-cad để dựng lại bản shop theo thiết lập mới."""
    from . import shop_questions as sq
    d = job_dir(job)
    try:
        with _step_lock:                                               # answer() đặt hồ sơ dự án của tiến trình (use_job): không được chen vào giữa một bước đang dựng
            return sq.answer(d, answers)
    except (ValueError, KeyError) as exc:
        raise ServiceError("bad_request", str(exc).strip("'\"")) from exc


def electrical_cad(job: str, key: str = "", side: str = "new") -> dict:
    """Bản shop điện dạng CAD. Không ghi key: bảng kê cả hồ sơ (khổ, tỉ lệ, layout, tệp .dxf và .dwg của từng tờ).
    Có key: dòng của tờ đó và kết quả đọc lại tệp .dxf (lớp, khung nhìn, ô khung tên)."""
    from . import cad_shopdrawing_sheet as sheet
    d = job_dir(job)
    index = _read(d, "dien/cad.json")
    if not key:
        return index
    row = next((r for r in index["sheets"] if r["key"] == key and r["side"] == side), None)
    if not row:
        raise ServiceError("not_found", f"chưa có bản shop CAD của tờ '{key}' bộ '{side}'")
    return {"sheet": row, "read_back": sheet.read_back(d / "dien" / row["dxf"])}


def mep_shop(job: str, discipline: str, key: str = "", side: str = "new") -> dict:
    """Bộ shop cơ điện dạng CAD của một bộ môn: discipline = "fp" (chữa cháy) | "acmv" (điều hoà thông gió).
    Không ghi key: tóm tắt cả hồ sơ (số tệp, số tờ, số kích thước, mét ống, đầu phun) và một dòng gọn cho mỗi tờ.
    Có key: dòng đầy đủ của tờ đó và kết quả đọc lại tệp .dxf (lớp, layout, khung tên). Dựng bằng bước shop-chua-chay / shop-acmv."""
    from . import cad_shopdrawing_sheet as sheet
    if discipline not in MEP_SHOPS:
        raise ServiceError("bad_request", f"discipline phải là một trong {sorted(MEP_SHOPS)}, nhận '{discipline}'")
    d = job_dir(job)
    index = _read(d, f"shop/{discipline}.json")
    rows = index.get("sheets") or []
    if not key:
        brief = [{"key": r["key"], "side": r.get("side"), "status": r.get("status"), "reason": r.get("reason", ""), "paper": r.get("paper"), "scale": r.get("scale"),
                  "layouts": len(r.get("layouts") or []), "total_m": r.get("total_m"), "dxf": r.get("dxf"), "dwg": r.get("dwg"), "seconds": r.get("seconds")} for r in rows]
        return {**{k: v for k, v in index.items() if k != "sheets"}, "folder": f"shop/{discipline}", "sheets": brief}
    row = next((r for r in rows if r["key"] == key and r.get("side", "new") == side), None)
    if not row:
        raise ServiceError("not_found", f"chưa có bộ shop {MEP_SHOPS[discipline][1]} của tờ '{key}' bộ '{side}'; có {len(rows)} tờ, ví dụ {[r['key'] for r in rows[:3]]}")
    if row.get("status") != "built" or not row.get("dxf"):
        return {"sheet": row, "read_back": None}
    return {"sheet": row, "read_back": sheet.read_back(d / "shop" / discipline / row["dxf"])}


SHOP_FOLDERS = {"dien": ("dien", "dien/cad.json"), "fp": ("shop/fp", "shop/fp.json"), "acmv": ("shop/acmv", "shop/acmv.json")}


def shop_audit(job: str, discipline: str, key: str, side: str = "new") -> dict:
    """Soát độc lập kích thước của một bản shop CAD bằng bộ đọc CAD thứ hai (maiyulao-cad, không cần AutoCAD): discipline = "dien" | "fp" | "acmv".
    Trả số kích thước đọc được, số kích thước ghi khác số đo, số điểm neo không nằm trên hình, số chuỗi không khép, kèm vài mục đầu của từng loại.
    Kết quả là ý kiến của công cụ ngoài để người soát xem; lõi không tự sửa theo."""
    from . import ext_revision
    if discipline not in SHOP_FOLDERS:
        raise ServiceError("bad_request", f"discipline phải là một trong {sorted(SHOP_FOLDERS)}, nhận '{discipline}'")
    d = job_dir(job)
    folder, index = SHOP_FOLDERS[discipline]
    rows = _read(d, index).get("sheets") or []
    row = next((r for r in rows if r["key"] == key and r.get("side", "new") == side), None)
    if not row:
        raise ServiceError("not_found", f"chưa có bản shop '{discipline}' của tờ '{key}' bộ '{side}'; có {len(rows)} tờ, ví dụ {[r['key'] for r in rows[:3]]}")
    name = row.get("dwg") or row.get("dxf")
    if not name or not (d / folder / name).is_file():
        raise ServiceError("not_ready", f"tờ '{key}' bộ '{side}' chưa có tệp .dwg hay .dxf trong {folder}")
    out = ext_revision.maiyulao_audit(d / folder / name)
    if out.get("error"):
        raise ServiceError("not_ready" if "chưa cài" in out["error"] else "failed", out["error"])
    return {"file": f"{folder}/{name}", **out}


def plot_mep_shop(job: str, discipline: str, key: str, layout: str = "", side: str = "new") -> dict:
    """In thử một layout của bộ shop chữa cháy hoặc điều hoà thông gió ra PDF bằng AutoCAD (shop/<bộ môn>/<tệp>-<layout>-in-thu.pdf).
    Không ghi layout: in tờ ống đầu tiên của bộ (không có tờ ống thì tờ bố trí thiết bị). Tên layout có trong mep_shop(job, discipline, key)."""
    from . import cad_shopdrawing_sheet as sheet
    if discipline not in MEP_SHOPS:
        raise ServiceError("bad_request", f"discipline phải là một trong {sorted(MEP_SHOPS)}, nhận '{discipline}'")
    d = job_dir(job)
    rows = _read(d, f"shop/{discipline}.json").get("sheets") or []
    row = next((r for r in rows if r["key"] == key and r.get("side", "new") == side), None)
    if not row:
        raise ServiceError("not_found", f"chưa có bộ shop {MEP_SHOPS[discipline][1]} của tờ '{key}' bộ '{side}'; có {len(rows)} tờ, ví dụ {[r['key'] for r in rows[:3]]}")
    src = row.get("dwg") or row.get("dxf")                            # không có AutoCAD thì in thẳng từ .dxf bằng bộ đọc CAD thứ hai
    if row.get("status") != "built" or not src:
        raise ServiceError("not_ready", f"tờ '{key}' bộ '{side}' chưa có tệp .dwg hay .dxf, chạy lại bước {MEP_SHOPS[discipline][0]}")
    lays = row.get("layouts") or []
    pick = next((la for la in lays if la["layout"] == layout), None) if layout else next((la for kind in ("pipes", "devices") for la in lays if la.get("kind") == kind), None)
    if not pick:
        raise ServiceError("not_found", f"bộ shop của tờ '{key}' không có layout '{layout}'; có {[la['layout'] for la in lays]}")
    use_job(d)
    name = f"{Path(src).stem}-{pick['layout']}-in-thu.pdf"
    out = sheet.plot(d / "shop" / discipline / src, d / "shop" / discipline / name, pick["layout"], pick.get("paper") or row.get("paper"))
    if not out:
        raise ServiceError("failed", f"không in được layout '{pick['layout']}' của {src} (AutoCAD và bộ đọc CAD thứ hai đều không ra tệp)")
    return {**out, "pdf": f"shop/{discipline}/{name}", "title": pick.get("title", "")}


def plot_electrical_cad(job: str, key: str, side: str = "new") -> dict:
    """In thử layout của một bản shop điện ra PDF bằng AutoCAD (dien/<khoá>-<bộ>-in-thu.pdf)."""
    from . import cad_shopdrawing_sheet as sheet
    d = job_dir(job)
    use_job(d)
    row = electrical_cad(job, key, side)["sheet"]
    src = row.get("dwg") or row.get("dxf")                            # không có AutoCAD thì in thẳng từ .dxf bằng bộ đọc CAD thứ hai
    if not src:
        raise ServiceError("not_ready", f"tờ '{key}' bộ '{side}' chưa có tệp .dwg hay .dxf, chạy lại bước dien")
    out = sheet.plot(d / "dien" / src, d / "dien" / f"{key}-{side}-in-thu.pdf", row["layout"], row["paper"])
    if not out:
        raise ServiceError("failed", f"không in được layout '{row['layout']}' của {src} (AutoCAD và bộ đọc CAD thứ hai đều không ra tệp)")
    return {**out, "pdf": f"dien/{key}-{side}-in-thu.pdf"}


def electrical(job: str, key: str = "", side: str = "new") -> dict:
    """Kết quả bóc điện. Không ghi key: tổng, danh mục ký hiệu, câu cần trả lời, tủ lệch chỗ. Có key: mạch, nguồn cấp, mét của một tờ. Mọi thiết bị kèm dòng bảng ký hiệu để trích nguồn."""
    d = job_dir(job)
    full = _read(d, "dien.json")
    names = {c["id"]: c for c in full["catalog"]}
    pick = lambda c: {k: c[k] for k in ("id", "name", "kind", "mount", "height_mm", "no", "by", "new", "old")}
    if not key:
        return {"totals": full["totals"], "catalog": [{**pick(c), "sheets": c["sheets"]} for c in full["catalog"]], "legend_sheet": {s: v["sheet"] for s, v in full["legend"].items()},
                "questions": full["questions"], "panels_moved": full["panels_moved"], "skipped": full["skipped"], "errors": full["errors"]}
    row = next((s for s in full["sheets"] if s["key"] == key and s["side"] == side), None)
    if side not in ("new", "old") or not row:
        raise ServiceError("not_found", f"bước dien không có tờ '{key}' bộ '{side}'")
    s = _read(d, f"dien/{side}/{key}.json")
    return {"sheet": row, "items": [pick(names[g]) for g in row["devices"]],
            "circuits": [{**{k: c[k] for k in ("id", "topology", "panels", "tray", "open_ends", "codes", "m", "shop_m", "vertical_m", "vertical_unknown")}, "devices": dict(Counter(s["devices"][i]["g"] for i in c["devices"]))} for c in s["circuits"]],
            "homes": [{k: h[k] for k in ("circuit", "to", "m")} for h in s["homes"]]}


def file_path(job: str, rel: str) -> Path:
    """Đường dẫn tuyệt đối của một file trong job; chặn đi ra ngoài thư mục job."""
    d = job_dir(job).resolve()
    r = str(rel or "").replace("\\", "/")
    if not r or r.startswith("/") or ":" in r:                         # tuyệt đối, có ổ đĩa, đường dẫn mạng: từ chối trước khi chạm hệ tệp
        raise ServiceError("not_found", f"không có file '{rel}' trong job")
    p = (d / r).resolve()
    if d not in p.parents or not p.is_file():
        raise ServiceError("not_found", f"không có file '{rel}' trong job")
    return p
