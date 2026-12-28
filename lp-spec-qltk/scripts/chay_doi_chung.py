# -*- coding: utf-8 -*-
"""Chạy bộ so NGOÀI (opentakeoff, maiyulao-cad) trên MỌI cặp của một job. Chạy lại được: cặp nào đã có
kết quả trong job/ext/<engine>/ thì bỏ qua, nên bị ngắt giữa chừng chỉ cần gọi lại.

Dùng:  python scripts/chay_doi_chung.py --job <tên job> [--engines maiyulao,opentakeoff] [--workers 3]
Ra:    job/ext/<engine>/<khoá>.json  ·  job/ext/summary.json  ·  job/ext/run.log
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "core"))

from lpspec import ext_revision  # noqa: E402
from lpspec.config import OUT_DIR  # noqa: E402

RUNNERS = {"opentakeoff": ext_revision.opentakeoff_compare, "maiyulao": ext_revision.maiyulao_diff}


def safe(key: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", key)


def run_one(engine: str, job: Path, p: dict) -> tuple[str, str, dict]:
    out = job / "ext" / engine / f"{safe(p['key'])}.json"
    if out.is_file():
        return engine, p["key"], json.loads(out.read_text(encoding="utf-8"))
    old = job / "stage" / f"{p['old']['sha256'][:20]}.pdf"
    new = job / "stage" / f"{p['new']['sha256'][:20]}.pdf"
    res = None
    for attempt in range(3):                       # file .exe / PDF đôi khi bị giữ vài giây (WinError 32)
        try:
            res = RUNNERS[engine](old, new)
            break
        except OSError as exc:
            res = {"tool": engine, "error": f"{type(exc).__name__}: {exc}"}
            time.sleep(4)
    res = {"key": p["key"], "pair_id": p["id"], **res}
    if "error" not in res:
        out.write_text(json.dumps(res, ensure_ascii=False), encoding="utf-8")
    return engine, p["key"], res


def slim(engine: str, r: dict) -> dict:
    if "error" in r:
        return {"error": str(r["error"])[:300]}
    if engine == "opentakeoff":
        return {"n_changes": r.get("n_changes"), "by_kind": r.get("by_kind"), "n_hints": r.get("n_hints"),
                "seconds": r.get("seconds"), "method": r.get("method"),
                "confidence": (r.get("alignment") or {}).get("confidence")}
    t = r.get("totals") or {}
    return {"total_a": t.get("total_a"), "total_b": t.get("total_b"), "added": t.get("added"),
            "removed": t.get("removed"), "modified": t.get("modified"), "unchanged": t.get("unchanged"),
            "seconds": r.get("seconds")}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--job", required=True)
    ap.add_argument("--engines", default="maiyulao,opentakeoff")
    ap.add_argument("--workers", type=int, default=3)
    a = ap.parse_args()
    job = OUT_DIR / a.job
    pairs = [p for p in json.loads((job / "pairs.json").read_text(encoding="utf-8"))["pairs"]
             if p["old"] and p["new"] and not (p.get("diff") or {}).get("broken_plot")]
    log = (job / "ext" / "run.log")
    log.parent.mkdir(parents=True, exist_ok=True)
    summary_path = job / "ext" / "summary.json"
    summary = json.loads(summary_path.read_text(encoding="utf-8")) if summary_path.is_file() else {}

    def say(msg: str):
        line = f"{time.strftime('%H:%M:%S')} {msg}"
        print(line, flush=True)
        with open(log, "a", encoding="utf-8") as f:
            f.write(line + "\n")

    say(f"bắt đầu: {len(pairs)} cặp · engines={a.engines} · workers={a.workers} · sẵn có={ext_revision.available()}")
    for engine in [e.strip() for e in a.engines.split(",") if e.strip()]:
        (job / "ext" / engine).mkdir(parents=True, exist_ok=True)
        t0, done, errs = time.perf_counter(), 0, 0
        with ThreadPoolExecutor(max_workers=a.workers) as ex:
            futs = [ex.submit(run_one, engine, job, p) for p in pairs]
            for f in as_completed(futs):
                _, key, res = f.result()
                summary.setdefault(key, {})[engine] = slim(engine, res)
                done += 1
                errs += int("error" in res)
                if done % 10 == 0 or done == len(futs):
                    summary_path.write_text(json.dumps(summary, ensure_ascii=False), encoding="utf-8")
                    say(f"{engine}: {done}/{len(futs)} · lỗi {errs} · {time.perf_counter() - t0:.0f}s")
        say(f"XONG {engine}: {done} cặp, {errs} lỗi, {time.perf_counter() - t0:.0f}s")
    summary_path.write_text(json.dumps(summary, ensure_ascii=False), encoding="utf-8")
    say("XONG TẤT CẢ")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
