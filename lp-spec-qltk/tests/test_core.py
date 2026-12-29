# -*- coding: utf-8 -*-
"""Kiểm thử lõi không cần PDF thật.  Chạy cả bộ:  python tests/test_core.py
Chạy một ca:  python tests/test_core.py test_diff_text_changed
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "core"))

os.environ.setdefault("LPSPEC_HOSTS", "testserver")              # tên máy mà TestClient dùng; REST chỉ nhận tên máy cục bộ và các tên khai ở đây

from lpspec import cards, diff, match, sheetname, titleblock  # noqa: E402


def item(text, x, y, w=30, h=8, src="t"):
    return [text, x, y, x + w, y + h, src, float(h), None]


def test_parse_filename():
    s = sheetname.parse_filename("PRJ-E-00402.1-GEN-0")
    assert (s.prefix, s.letter, s.number, s.zone, s.rev, s.key) == ("PRJ", "E", "00402.1", "GEN", "0", "E-00402.1-GEN")
    s = sheetname.parse_filename("R-11124-ZNA-1 Technical roof_FHC")
    assert s.key == "R-11124-ZNA" and s.suffix == "Technical roof_FHC" and s.rev == "1"
    s = sheetname.parse_filename("PRJ-P-10102-ZNA.O-1")
    assert s.zone == "ZNA.O" and s.key == "P-10102-ZNA.O"
    s = sheetname.parse_filename("M-001301-GEN")
    assert s.key == "M-001301-GEN" and s.rev == ""
    assert not sheetname.parse_filename("ban ve tam").ok


def test_same_key_ignores_prefix_and_rev():
    assert sheetname.parse_filename("R-10110-ZNA-1 Level 23").key == sheetname.parse_filename("PRJ-R-10110-ZNA-2").key


def test_find_all_in_note():
    assert sheetname.find_all("REFER TO DRAWING NO. PRJ-M-00001-GEN-00 and P-00101-GEN") == ["M-00001-GEN", "P-00101-GEN"]


def test_classify_order():
    assert titleblock.classify("CHI TIẾT ĐIỂN HÌNH - TỜ 1 / STANDARD DETAILS") == "chi_tiet"       # không phải phòng điển hình
    assert titleblock.classify("KHỐI KHÁCH SẠN MẶT BẰNG PHÒNG ĐIỂN HÌNH / TYPICAL ROOM LAYOUT") == "dien_hinh"
    assert titleblock.classify("SƠ ĐỒ NGUYÊN LÝ CẤP NƯỚC LẠNH / COLD WATER SUPPLY SCHEMATIC") == "so_do_nguyen_ly"
    assert titleblock.classify("DANH MỤC BẢN VẼ / DRAWING LIST") == "danh_muc"
    assert titleblock.classify("MẶT BẰNG TẦNG 23 / LEVEL 23 FLOOR PLAN") == "mat_bang"


def test_levels():
    assert titleblock.levels_of("MẶT BẰNG TẦNG 43-44 / LEVEL 43-44 FLOOR PLAN") == "43-44"


def _base():
    # 6 nhãn neo duy nhất để ước lượng độ lệch trang + vài nhãn lặp
    return [item(f"NEO{i}", 100 + 50 * i, 100 + 30 * i) for i in range(6)] + \
           [item("DN100", 400, 200), item("DN100", 400, 260), item("FCU-H-23-01", 600, 300)]


def test_diff_text_identical():
    d = diff.diff_text(_base(), _base())
    assert not d["changed"] and not d["added"] and not d["removed"] and d["n_moved"] == 0


def test_diff_text_changed():
    new = _base()
    new[6] = item("DN125", 400, 200)                                  # sửa tại chỗ
    d = diff.diff_text(_base(), new)
    assert len(d["changed"]) == 1 and d["changed"][0]["old_text"] == "DN100" and d["changed"][0]["new_text"] == "DN125"
    assert not d["added"] and not d["removed"]


def test_diff_text_added_removed_moved():
    new = [i for i in _base() if i[0] != "FCU-H-23-01"] + [item("FCU-H-23-09", 900, 600)]
    new[7] = item("DN100", 400, 300)                                  # dời 40 pt
    d = diff.diff_text(_base(), new)
    assert [a["text"] for a in d["added"]] == ["FCU-H-23-09"]
    assert [r["text"] for r in d["removed"]] == ["FCU-H-23-01"]
    assert d["n_moved"] == 1


def test_diff_text_page_offset_is_not_a_change():
    shifted = [item(i[0], i[1] + 17.0, i[2] - 9.0) for i in _base()]   # cả tờ in lệch 17/-9 pt
    d = diff.diff_text(_base(), shifted)
    assert d["offset"] == [17.0, -9.0]
    assert not d["changed"] and not d["added"] and not d["removed"] and d["n_moved"] == 0


def test_regrouped_lines_are_not_changes():
    lines = [item("JANITOR", 400, 500, 40, 8), item("SINK", 400, 510, 40, 8),
             item("HANGER", 400, 520, 40, 8), item("MOP", 400, 530, 40, 8)]
    block = [item("JANITOR SINK HANGER MOP", 398, 498, 46, 42, "s")]
    neo = [item(f"NEO{i}", 100 + 50 * i, 100 + 30 * i) for i in range(6)]
    for a, b in ((neo + lines, neo + block), (neo + block, neo + lines)):       # cả hai chiều
        d = diff.diff_text(a, b)
        assert not d["changed"] and not d["added"] and not d["removed"], d
        assert d["n_regrouped"] == 4


def test_regrouped_partial_with_same_word_nearby():
    # ca giám khảo bắt lần 2: 4 dòng -> 2 dòng, và có một "SINK" khác đứng gần (trong bán kính dời chỗ)
    neo = [item(f"NEO{i}", 100 + 50 * i, 100 + 30 * i) for i in range(6)]
    old = neo + [item("JANITOR", 400, 500, 40, 8), item("SINK", 400, 510, 40, 8),
                 item("HANGER", 400, 520, 40, 8), item("MOP", 400, 530, 40, 8), item("SINK", 470, 505, 30, 8)]
    new = neo + [item("JANITOR SINK", 400, 500, 44, 18), item("HANGER MOP", 400, 520, 44, 18),
                 item("SINK", 470, 505, 30, 8)]
    d = diff.diff_text(old, new)
    assert not d["changed"] and not d["added"] and not d["removed"] and d["n_moved"] == 0, d


def test_regrouped_with_real_edit_is_still_reported():
    lines = [item("JANITOR", 400, 500, 40, 8), item("SINK", 400, 510, 40, 8)]
    block = [item("JANITOR BASIN", 398, 498, 46, 22, "s")]                      # SINK -> BASIN là sửa thật
    neo = [item(f"NEO{i}", 100 + 50 * i, 100 + 30 * i) for i in range(6)]
    d = diff.diff_text(neo + lines, neo + block)
    assert len(d["changed"]) + len(d["added"]) + len(d["removed"]) >= 1


def _legend(x, y, texts):
    return [item(t, x, y + 14 * i, 120, 9, "s") for i, t in enumerate(texts)]


LEGEND = ["2FO SM IN CONDUIT PVC D20", "2x1C 1.0mm2 CV IN CONDUIT PVC D20", "2x1C 2.5mm2 CV/FR IN CONDUIT PVC D20",
          "2C 1mm2 IN CONDUIT PVC D20", "CAT6 4P-UTP IN CONDUIT PVC D20"]


def test_block_moved_far_is_not_edit_add_remove():
    # ca thật E-10310-ZNA: bảng chú giải dời 150 pt (xa hơn MOVE_TOL) và thêm MỘT dòng
    neo = [item(f"NEO{i}", 100 + 50 * i, 100 + 30 * i) for i in range(6)]
    old = neo + _legend(900, 400, LEGEND)
    new = neo + _legend(750, 400, LEGEND) + [item("CAT6 4P-UTP IN CONDUIT GI D20", 750, 400 + 14 * 5, 120, 9, "s")]
    d = diff.diff_text(old, new)
    assert not d["changed"] and not d["removed"], d
    assert [a["text"] for a in d["added"]] == ["CAT6 4P-UTP IN CONDUIT GI D20"]
    assert d["n_block_moved"] == 5 and d["n_moved"] == 5


def test_two_far_labels_are_not_a_block():
    # chỉ 2 nhãn trùng chữ ở xa: chưa đủ bằng chứng là "dời", phải giữ là bỏ + thêm
    neo = [item(f"NEO{i}", 100 + 50 * i, 100 + 30 * i) for i in range(6)]
    old = neo + _legend(900, 400, LEGEND[:2])
    new = neo + _legend(750, 400, LEGEND[:2])
    d = diff.diff_text(old, new)
    assert d["n_block_moved"] == 0
    assert len(d["removed"]) == 2 and len(d["added"]) == 2, d


def test_scattered_labels_with_same_vector_are_not_a_block():
    # 4 nhãn cùng vectơ dời nhưng nằm rải khắp tờ: trùng ngẫu nhiên, không được nuốt thành "dời khối"
    neo = [item(f"NEO{i}", 100 + 50 * i, 100 + 30 * i) for i in range(6)]
    spots = [(300, 900), (900, 300), (1500, 1100), (1900, 500)]
    old = neo + [item(f"PANEL-{i}", x, y) for i, (x, y) in enumerate(spots)]
    new = neo + [item(f"PANEL-{i}", x + 200, y + 150) for i, (x, y) in enumerate(spots)]
    d = diff.diff_text(old, new)
    assert d["n_block_moved"] == 0 and len(d["removed"]) == 4 and len(d["added"]) == 4, d


def test_real_edit_inside_moved_block_is_still_reported():
    neo = [item(f"NEO{i}", 100 + 50 * i, 100 + 30 * i) for i in range(6)]
    changed = LEGEND[:4] + ["CAT6A 4P-FTP IN CONDUIT PVC D25"]              # dòng cuối bị sửa thật
    d = diff.diff_text(neo + _legend(900, 400, LEGEND), neo + _legend(750, 400, changed))
    assert d["n_block_moved"] == 4
    texts = [c["new_text"] for c in d["changed"]] + [a["text"] for a in d["added"]]
    assert "CAT6A 4P-FTP IN CONDUIT PVC D25" in texts, d
    olds = [c["old_text"] for c in d["changed"]] + [r["text"] for r in d["removed"]]
    assert "CAT6 4P-UTP IN CONDUIT PVC D20" in olds, d


def _row(rel, key, title, sha, zone="ZNA", letter="M", kind="mat_bang"):
    return {"rel": rel, "file": rel, "key": key, "sha256": sha, "bytes": 1, "group": "HVAC", "kind": kind,
            "levels": "", "n_text": 1, "n_shx": 0, "name_mismatch": False,
            "sid": {"ok": True, "zone": zone, "letter": letter, "rev": "1", "number": key.split("-")[1]},
            "tb": {"title": title, "drawing_no": key, "issue_date": "", "scale": "", "revisions": [],
                   "rev_tags": [], "has_cloud_marker": False, "notes": []}}


def test_pairing_tiers_and_scope():
    old = [_row("a.pdf", "M-10101-ZNA", "MẶT BẰNG TẦNG 23", "s1"),
           _row("b.pdf", "M-01801-GEN", "SƠ ĐỒ NƯỚC LẠNH TỜ 1/3", "s2", zone="GEN"),
           _row("c.pdf", "M-10101-ZNB", "THÁP B TẦNG 11", "s3", zone="ZNB"),
           _row("d.pdf", "M-10199-ZNA", "MẶT BẰNG MÁI", "s4")]
    new = [_row("a2.pdf", "M-10101-ZNA", "MẶT BẰNG TẦNG 23", "s1"),
           _row("b2.pdf", "M-00801-GEN", "SƠ ĐỒ NƯỚC LẠNH TỜ 1/3", "s9", zone="GEN"),
           _row("e2.pdf", "M-10150-ZNA", "MẶT BẰNG KỸ THUẬT THANG MÁY", "s5")]
    st = {p["key"]: p["status"] for p in match.pair(old, new)["pairs"]}
    assert st["M-10101-ZNA"] == "khong_doi"        # cùng SHA
    assert st["M-00801-GEN"] == "doi_so"           # đổi số, tên trùng
    assert st["M-10101-ZNB"] == "ngoai_pham_vi"    # khu ZNB không có trong bộ mới
    assert st["M-10199-ZNA"] == "bo"               # khu ZNA còn trong phạm vi mà tờ không còn
    assert st["M-10150-ZNA"] == "moi"


# ------------------------------------------------------------------ lớp dịch vụ · /v1 · MCP · dòng lệnh (không cần PDF thật)

def _tmp_out():
    """Ngữ cảnh: OUT_DIR tạm có job 't1' với bộ dữ liệu nhỏ (pairs, equipment_register, digest, schema, manifest, note.txt)."""
    import contextlib
    import json
    import tempfile

    from lpspec import service

    @contextlib.contextmanager
    def cm():
        before = service.OUT_DIR
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ds = root / "t1" / "dataset"
            ds.mkdir(parents=True)
            (root / "t1" / "job.json").write_text("{}", encoding="utf-8")
            (root / "t1" / "note.txt").write_text("xin chào", encoding="utf-8")
            data = {
                "pairs": [
                    {"key": "M-10105.1-ZNA", "pair_id": 1, "status": "co_thay_doi", "group": "HVAC", "n_points": 5, "title_changed": True, "title": "Mặt bằng tầng 5"},
                    {"key": "E-00201-GEN.O", "pair_id": 2, "status": "co_thay_doi", "group": "ELEC", "n_points": 12, "title_changed": False, "title": "Sơ đồ nguyên lý"},
                    {"key": "P-10139-ZNA", "pair_id": 3, "status": "khong_doi_noi_dung", "group": "PLUMB", "n_points": 0, "title_changed": False, "title": "Mặt bằng cấp nước"},
                    {"key": "M-10107-ZNA", "pair_id": 4, "status": "co_thay_doi", "group": "HVAC", "n_points": 7, "title_changed": False, "title": "Ống gió tầng 7"}],
                "equipment_register": [{"tag": "TEF-H-22-2", "family": "TEF"}, {"tag": "TEF-H-22-1", "family": "TEF"}]}
            for name, rows in data.items():
                (ds / f"{name}.jsonl").write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows), encoding="utf-8")
            for name, doc in (("schema", {"tables": {}}), ("manifest", {"files": {}}), ("digest", {"pairs": {"n": 4}})):
                (ds / f"{name}.json").write_text(json.dumps(doc), encoding="utf-8")
            service.OUT_DIR = root
            try:
                yield root
            finally:
                service.OUT_DIR = before
    return cm()


def _code(fn, *args, **kwargs):
    from lpspec import service
    try:
        fn(*args, **kwargs)
    except service.ServiceError as exc:
        return exc.code
    return None


def test_service_error_codes():
    from lpspec import service
    assert "thiet-bi" in service.STEPS and service.ORDER == [s for s in service.ORDER if s in service.STEPS]
    with _tmp_out():
        assert _code(service.digest, "khong-co-job-nay") == "not_found"
        assert _code(service.digest, "a b") == "bad_request"                       # ký tự lạ trong tên job
        assert _code(service.digest, "../x") == "bad_request"
        assert service.digest("t1") == {"pairs": {"n": 4}}
        assert _code(service.run_step, "t1", "khong-co-buoc") == "bad_request"
        assert _code(service.run_step, "t1", "du-lieu") == "not_ready"             # thiếu pairs.json
        assert _code(service.query, "t1", "khong-co-bang") == "bad_request"
        assert _code(service.query, "t1", "pairs", {"khong_co_cot": 1}) == "bad_request"
        assert _code(service.query, "t1", "pairs", None, "", ["zzz"]) == "bad_request"
        assert _code(service.query, "t1", "pairs", None, "", None, 10, 0, "-zzz") == "bad_request"
        assert _code(service.query, "t1", "points") == "not_ready"                 # bảng hợp lệ nhưng chưa dựng
        assert _code(service.file_path, "t1", "../../x") == "not_found"            # không thoát khỏi thư mục job
        assert _code(service.file_path, "t1", "dataset") == "not_found"            # thư mục không phải file
        assert service.file_path("t1", "note.txt").name == "note.txt"
        assert _code(service.equipment_of, "t1", "TEF-H-22") == "not_found"
        try:
            service.equipment_of("t1", "TEF-H-22")
        except service.ServiceError as exc:
            assert "TEF-H-22-1" in exc.message, exc.message                         # gợi ý mã gần giống


def test_dataset_query_filters():
    from lpspec import dataset
    rows = [{"key": "A", "status": "x", "group": "HVAC", "n": 5, "title": "Mặt bằng tầng 5", "sheets": ["a", "b"]},
            {"key": "B", "status": "x", "group": "ELEC", "n": 12, "title": "Sơ đồ", "sheets": ["c"]},
            {"key": "C", "status": "y", "group": "HVAC", "n": 0, "title": "Ống gió tầng 7", "sheets": []},
            {"key": "D", "status": "x", "group": "HVAC", "n": 7, "title": "Mặt bằng", "sheets": ["b"]}]
    q = dataset.query
    assert q(rows, {"status": "x"})["total"] == 3
    assert q(rows, {"status": ["x", "y"]})["total"] == 4                                   # danh sách giá trị = HOẶC
    assert [r["key"] for r in q(rows, {"group": "HVAC", "status": "x"})["rows"]] == ["A", "D"]   # khác cột = VÀ
    assert [r["key"] for r in q(rows, {"sheets": "b"})["rows"]] == ["A", "D"]              # cột danh sách = có chứa
    assert [r["key"] for r in q(rows, contains="ống gió")["rows"]] == ["C"]                # không phân biệt hoa thường, có dấu
    assert [r["key"] for r in q(rows, sort="-n")["rows"]] == ["B", "D", "A", "C"]
    assert [r["key"] for r in q(rows, sort="n")["rows"]] == ["C", "A", "D", "B"]
    r = q(rows, {"status": "x"}, fields=["key"], limit=2, offset=1, sort="key")
    assert r["total"] == 3 and r["returned"] == 2 and r["rows"] == [{"key": "B"}, {"key": "D"}], r
    assert q(rows, {"status": "khong-co"})["rows"] == [] and q(rows, limit=0)["returned"] == 0


def test_v1_envelope_and_errors():
    from fastapi.testclient import TestClient
    from lpspec import api
    with _tmp_out():
        c = TestClient(api.app)
        r = c.get("/v1/steps")
        assert r.status_code == 200 and r.json()["ok"] is True and r.json()["meta"]["api"] == "v1", r.text
        assert {"thiet-bi", "he-thong", "may", "du-lieu"} <= {s["step"] for s in r.json()["data"]}
        for path, status, code in (("/v1/jobs/khong-co-job-nay/digest", 404, "not_found"), ("/v1/jobs/a%20b/digest", 400, "bad_request"),
                                   ("/v1/jobs/t1/tables/khong-co-bang", 400, "bad_request"), ("/v1/jobs/t1/tables/points", 409, "not_ready"),
                                   ("/v1/jobs/t1/tables/pairs?where=sai", 400, "bad_request"), ("/v1/jobs/t1/tables/pairs?where=n_points:abc", 400, "bad_request"),
                                   ("/v1/jobs/t1/tables/pairs?where=cot_la:1", 400, "bad_request"), ("/v1/jobs/t1/tables/pairs?limit=abc", 400, "bad_request"),
                                   ("/v1/jobs/t1/equipment/KHONG-CO", 404, "not_found"), ("/v1/jobs/t1/files/khong-co.txt", 404, "not_found"),
                                   ("/v1/khong-co-route", 404, "not_found")):
            r = c.get(path)
            assert r.status_code == status and r.json() == {"ok": False, "error": {"code": code, "message": r.json()["error"]["message"]}}, (path, r.status_code, r.text)
        for path, status, code in (("/v1/jobs/t1/steps/khong-co-buoc", 400, "bad_request"), ("/v1/jobs/t1/steps/du-lieu", 409, "not_ready"),
                                   ("/v1/jobs/t1/steps/du-lieu?workers=0", 400, "bad_request")):
            r = c.post(path)
            assert r.status_code == status and r.json()["error"]["code"] == code, (path, r.status_code, r.text)
        api._busy.add(("t1", "du-lieu"))                                              # cùng job + bước đang chạy -> 409 busy
        try:
            r = c.post("/v1/jobs/t1/steps/du-lieu")
            assert r.status_code == 409 and r.json()["error"]["code"] == "busy", r.text
        finally:
            api._busy.discard(("t1", "du-lieu"))
        assert not api._busy, api._busy                                               # chạy xong (kể cả lỗi) phải nhả khoá
        assert "TEF-H-22-1" in c.get("/v1/jobs/t1/equipment/TEF-H-22").json()["error"]["message"]
        r = c.get("/v1/jobs/t1/files/note.txt")
        assert r.status_code == 200 and r.content.decode("utf-8") == "xin chào"
        # route cũ giữ nguyên dạng lỗi {"detail": ...}
        r = c.get("/jobs/khong-co-job-nay/summary")
        assert r.status_code == 404 and "detail" in r.json() and "ok" not in r.json(), r.text


def test_v1_query_params():
    from fastapi.testclient import TestClient
    from lpspec import api
    with _tmp_out():
        c = TestClient(api.app)

        def rows(qs):
            r = c.get("/v1/jobs/t1/tables/pairs?" + qs)
            assert r.status_code == 200, r.text
            return r.json()["data"]
        assert rows("where=key:E-00201-GEN.O")["total"] == 1                       # khoá tờ có dấu chấm
        assert rows("where=title_changed:true")["total"] == 1                       # ép kiểu bool
        assert rows("where=n_points:7")["rows"][0]["key"] == "M-10107-ZNA"         # ép kiểu int
        assert rows("where=status:co_thay_doi&where=group:HVAC")["total"] == 2     # khác cột = VÀ
        assert rows("where=group:HVAC&where=group:ELEC")["total"] == 3             # cùng cột lặp = HOẶC
        d = rows("where=status:co_thay_doi&sort=-n_points&fields=key,n_points&limit=1")
        assert d["total"] == 3 and d["rows"] == [{"key": "E-00201-GEN.O", "n_points": 12}], d
        assert rows("contains=ống gió")["rows"][0]["key"] == "M-10107-ZNA"
        assert c.get("/v1/jobs/t1/sheets/khong-co").status_code in (404, 409)        # tờ lạ: không văng 500
        assert c.get("/v1/jobs/t1/tables").status_code == 200
        assert c.get("/v1/jobs").json()["data"] == [{"job": "t1", "compared": False, "dataset": True, "report": False}]


def test_mcp_tools_return_envelope():
    import asyncio
    from lpspec import mcp_server
    with _tmp_out():
        names = {t.name for t in asyncio.run(mcp_server.mcp.list_tools())}
        want = {"qltk_steps", "qltk_jobs", "qltk_digest", "qltk_tables", "qltk_query", "qltk_sheet", "qltk_equipment", "qltk_systems", "qltk_run_step", "qltk_cad_standard", "qltk_cad_settings", "qltk_electrical_cad"}
        assert want <= names, names
        r = mcp_server.qltk_query("t1", "khong-co-bang")
        assert r["ok"] is False and r["error"]["code"] == "bad_request", r                  # lỗi KHÔNG văng
        r = mcp_server.qltk_query("t1", "pairs", where={"status": "co_thay_doi"}, fields=["key"], limit=1, sort="key")
        assert r["ok"] is True and r["data"]["total"] == 3 and r["data"]["rows"] == [{"key": "E-00201-GEN.O"}], r
        assert mcp_server.qltk_digest("khong-co-job-nay")["error"]["code"] == "not_found"
        assert mcp_server.qltk_run_step("t1", "du-lieu")["error"]["code"] == "not_ready"
        assert mcp_server.qltk_digest("t1")["data"] == {"pairs": {"n": 4}}


def test_cli_chain_continues_after_failed_step():
    import contextlib
    import io
    import types
    from lpspec import pipeline, service
    calls: list = []
    real = service.run_step

    def fake(job, step, only=None, force=False, workers=6):
        calls.append(step)
        if step == "khoi-luong":
            raise service.ServiceError("failed", "giả lập hỏng")
        return {"step": step, "seconds": 0.0, "result": {}}
    service.run_step = fake
    try:
        a = types.SimpleNamespace(job="t1", workers=2, no_products=False)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = pipeline._run_chain(a)
        assert code == 2 and calls == service.ORDER, (code, calls)                          # hỏng một bước vẫn chạy hết
        assert "LỖI [khoi-luong] (failed): giả lập hỏng" in out.getvalue() and "1 bước hỏng: khoi-luong" in out.getvalue(), out.getvalue()
        calls.clear()
        a.no_products = True
        with contextlib.redirect_stdout(io.StringIO()):
            pipeline._run_chain(a)
        assert calls == [s for s in service.ORDER if s not in ("tuyen", "hai-ben", "the", "may")], calls
        calls.clear()
        a.no_products = False
        service.run_step = lambda *args, **kw: {"step": "", "seconds": 0.0, "result": {}}
        with contextlib.redirect_stdout(io.StringIO()):
            assert pipeline._run_chain(a) == 0
    finally:
        service.run_step = real


def test_cli_new_commands_exit_codes():
    import contextlib
    import io
    import types
    from lpspec import cli, pipeline
    with _tmp_out():
        sink = io.StringIO()
        with contextlib.redirect_stdout(sink):
            assert pipeline.dispatch(types.SimpleNamespace(cmd="tom-tat", job="t1")) == 0
            assert pipeline.dispatch(types.SimpleNamespace(cmd="tom-tat", job="khong-co-job-nay")) == 2
            assert pipeline.dispatch(types.SimpleNamespace(cmd="du-lieu", job="t1")) == 2        # thiếu pairs.json -> not_ready
        assert '"n": 4' in sink.getvalue() and "(not_found)" in sink.getvalue() and "(not_ready)" in sink.getvalue(), sink.getvalue()
        for cmd in ("thiet-bi", "he-thong", "khoi-luong", "may", "du-lieu", "tom-tat", "san-pham"):
            try:
                with contextlib.redirect_stdout(io.StringIO()):
                    cli.main(["--job", "t1", cmd, "--help"])
            except SystemExit as exc:
                assert exc.code == 0, cmd                                                       # lệnh con tồn tại, --help thoát 0


def test_legend_description_side_is_voted_by_abbreviation():
    """Bảng ký hiệu kiểu PRJ: [mô tả] [mã] [mô tả bảng kế bên] — mô tả ĐÚNG nằm bên trái và XA hơn mô tả bên phải."""
    from lpspec import analyze
    assert analyze.is_abbreviation("PW", "POTABLE WATER") and analyze.is_abbreviation("HWR", "HOT WATER RETURN PIPE")
    assert analyze.is_abbreviation("THV", "THERMOSTATIC VALVE") and not analyze.is_abbreviation("RP", "GLOBE VALVE")
    rows_def = [("POTABLE WATER", "ỐNG CẤP NƯỚC UỐNG ĐƯỢC", "PW", "THERMOSTATIC VALVE", "THV"),
                ("RAIN PIPE", "ỐNG THOÁT NƯỚC MƯA", "RP", "GLOBE VALVE", "GLV"),
                ("SOIL PIPE", "ỐNG NƯỚC THẢI ĐEN", "SP", "GATE VALVE", "GV")]
    items = []
    for n, (en, vi, code, en2, code2) in enumerate(rows_def):
        y = 300 + 34 * n
        items += [[en, 223, y, 300, y + 7, "t"], [vi, 223, y + 11, 320, y + 18, "t"], [code, 519, y + 6, 532, y + 13, "t"],
                  [en2, 630, y, 700, y + 7, "t"], [code2, 887, y + 6, 903, y + 13, "t"]]
    real = analyze._items
    analyze._items = lambda row: items
    try:
        got = {d["code"]: d for d in analyze.legend_dictionary([{"kind": "legend_ghi_chu", "key": "P-00001-GEN", "group": "Cấp thoát nước"}])}
    finally:
        analyze._items = real
    assert got["PW"]["desc"] == "POTABLE WATER / ỐNG CẤP NƯỚC UỐNG ĐƯỢC", got["PW"]
    assert got["RP"]["desc"].startswith("RAIN PIPE") and not got["RP"]["can_ra"], got["RP"]
    assert got["THV"]["desc"] == "THERMOSTATIC VALVE", got["THV"]             # bảng bên phải cũng ghép đúng mô tả của nó
    assert all(d["side"] == "left" for d in got.values())


def test_pipe_code_meaning_comes_from_drawing_per_discipline():
    """Nghĩa mã ống lấy từ bản vẽ, tách theo bộ môn: WP là ống nước thải ở cấp thoát nước, không phải ở điện."""
    from lpspec import systems
    flows = {"flow_keywords": [["MƯA|RAIN", "Thoát nước mưa"], ["NƯỚC THẢI|WASTE", "Thoát nước"], ["CẤP NƯỚC|COLD WATER", "Cấp nước"]],
             "pipe_default_by_group": {"Cấp thoát nước": "chưa xếp"}}
    dic = {"Cấp thoát nước": {"WP": {"desc": "WASTE PIPE / ỐNG NƯỚC THẢI XÁM"}, "RWO-D": {"desc": "RAIN WATER OUTLET-DOME"},
                              "RWO-S": {"desc": "RAIN WATER OUTLET-SCUPPER"}, "CW": {"desc": "COLD WATER PIPE"}},
           "Điện": {"WP": {"desc": "WATER PROOF / CHỐNG THẤM"}}}
    for g in dic.values():
        for v in g.values():
            v["flow"] = systems.flow_of_description(v["desc"], flows)
    assert systems.resolve_code("WP", "Cấp thoát nước", dic, {}) == ("Thoát nước", "ban_ve")
    assert systems.resolve_code("WP", "Điện", dic, {}) == ("", "")
    assert systems.resolve_code("CW-G", "Cấp thoát nước", dic, {}) == ("Cấp nước", "ban_ve_ma_goc")
    assert systems.resolve_code("RWO-F", "Cấp thoát nước", dic, {}) == ("Thoát nước mưa", "ban_ve_ho_ma")
    assert systems.resolve_code("TO", "Cấp thoát nước", dic, {}) == ("", "")              # chữ mô tả, không phải mã hệ
    item = lambda t, x: [t, x, 100, x + 30, 107, "t"]
    c = systems.read_sheet([item("DN100-WP", 50), item("DN50-CW", 150), item("DN80-TO WT L22", 250)], "Cấp thoát nước", flows, 1e9, dic)
    assert c[("Thoát nước", "ong", "WP", "DN100")] == 1 and c[("Cấp nước", "ong", "CW", "DN50")] == 1 and c[("chưa xếp", "ong", "TO", "DN80")] == 1, c


def test_text_hidden_by_clip_is_not_read():
    """Chữ bị đường cắt che (ngoài khung nhìn AutoCAD) có trong lớp chữ của PDF nhưng không hiện trên giấy — lõi không được đọc."""
    import pymupdf
    from lpspec import extract
    doc = pymupdf.open()
    page = doc.new_page(width=600, height=400)
    page.insert_text((60, 80), "NHIN THAY", fontname="helv", fontsize=12)
    font = next(f[4] for f in page.get_fonts())                                  # tên tài nguyên font vừa chèn
    hidden = f"q 0 0 40 40 re W n BT /{font} 12 Tf 1 0 0 1 300 200 Tm (BI CAT) Tj ET Q".encode("ascii")
    xref = page.get_contents()[0]
    doc.update_stream(xref, doc.xref_stream(xref) + b"\n" + hidden)
    data = doc.tobytes()
    page = pymupdf.open("pdf", data)[0]
    raw = page.get_text("text", flags=pymupdf.TEXT_PRESERVE_WHITESPACE)
    assert "BI CAT" in raw, "bộ thử hỏng: chữ bị cắt phải có trong lớp chữ khi không bật cờ cắt"
    texts = [i[0] for i in extract.read_page(page)["items"]]
    assert "NHIN THAY" in texts and "BI CAT" not in texts, texts


def test_scale_voted_from_dimensions_beats_title_block():
    """Khung tên ghi 1/100 nhưng ba kích thước đo ra 1/125 (đường kích thước dài hơn chân gióng 2 %)."""
    from lpspec import quantity as q
    ln = lambda mm: mm / 125 / q.K_MM * 1.02
    nums = [(3000, 200, 100), (4500, 400, 100), (2400, 50, 300)]
    horiz = [(200 - ln(3000) / 2, 200 + ln(3000) / 2, 104), (400 - ln(4500) / 2, 400 + ln(4500) / 2, 104)]
    vert = [(300 - ln(2400) / 2, 300 + ln(2400) / 2, 54)]
    assert q.vote_scale(nums, horiz, vert) == {125: 3}
    assert q.scale_of("1 : 100 @A1") == 100 and q.scale_of("NTS") is None


def test_two_long_dimensions_are_enough_only_when_unanimous():
    from collections import Counter
    from lpspec.quantity import scale_winner
    assert scale_winner(Counter({125: 3}), Counter()) == 125 and scale_winner(Counter({125: 3, 100: 2}), Counter()) is None
    assert scale_winner(Counter({50: 2}), Counter({50: 2})) == 50
    assert scale_winner(Counter({50: 2}), Counter({50: 1})) is None and scale_winner(Counter({50: 2, 75: 1}), Counter({50: 2})) is None


def test_overlapping_strokes_count_once():
    """Hai nét chồng nhau một phần chỉ tính phần hợp; ống song song cách 3 pt vẫn là hai ống."""
    from lpspec.engines import drop_overlap, linetype_gaps
    total = lambda ps: round(sum(p[4] for p in drop_overlap(ps)), 1)
    assert total([[0, 0, 100, 0, 100], [50, 0.2, 150, 0.2, 100], [20, 0, 40, 0, 20]]) == 150.0
    assert total([[0, 0, 100, 0, 100], [0, 3, 100, 3, 100]]) == 200.0
    dash = [[60 * i, 10, 60 * i + 36, 10, 36] for i in range(6)]                  # vạch 36, khe 24 lặp 5 lần
    assert round(sum(g[4] for g in linetype_gaps(dash))) == 120
    assert linetype_gaps(dash[:2]) == []                                          # khe lẻ: có thể ống dừng thật, không nối


def test_wipeout_circle_is_not_a_pipe():
    """Khung tròn quanh nhãn (đa giác 32 cạnh) bị loại; ống thẳng, ống nét đứt và cút 45 độ thì giữ."""
    import math
    from lpspec import engines
    seg = lambda a, b: [*a, *b, math.dist(a, b)]
    ring = [(round(100 + 25 * math.cos(2 * math.pi * i / 32), 2), round(100 + 25 * math.sin(2 * math.pi * i / 32), 2)) for i in range(32)]
    circle = [seg(ring[i], ring[(i + 1) % 32]) for i in range(32)]
    dashed = [seg((200 + 5 * i, 50), (205 + 5 * i, 50)) for i in range(20)]
    elbow = [seg((300, 50), (310, 60)), seg((310, 60), (310, 160))]
    got = engines.curve_edges(circle + dashed + elbow)
    assert all(got[:32]) and not any(got[32:]), got


def test_boq_table_is_limited_to_the_discipline_package():
    """`MEP-E-CS-TRAY` không được trúng từ khoá `E-` của Exhaust Air; từ khoá dài hơn thắng."""
    from lpspec import quantity as q
    cfg = {"tender_by_group": {"Điện": ["ELEC"], "Cấp thoát nước": ["PD"]}}
    row = lambda kw, cls, ab, pack: (kw, cls, ab, ab, ab, "", pack)
    table = tuple(sorted([row("E-", "ong_gio", "EA", "ACMV"), row("TRAY", "thang_mang", "CT", "ELEC"), row("HWATR", "ong", "HW", "PD"),
                          row("HWATR-50HWR", "ong", "HWR", "PD")], key=lambda t: -len(t[0])))
    assert q.boq_system("X|MEP-E-CS-TRAY", "Điện", cfg, table)["abbrev"] == "CT"
    assert q.boq_system("MEP-H-N-HWATR-50HWR", "Cấp thoát nước", cfg, table)["abbrev"] == "HWR"
    assert q.boq_system("MEP-H-N-HWATR-50HWR", "Điện", cfg, table) is None


def test_ac_water_and_gas_pipes_are_measured():
    """Ống nước lạnh, nước ngưng, gas đặt tên khác nhau vẫn được đo; `CHILLED R-25` là nước lạnh HỒI; ống gas không lấy nhãn DN của ống nước bên cạnh."""
    from lpspec import equipment, quantity as q
    prof = equipment.load_profile()
    cfg, flows = prof["quantity"], prof["system_flows"]
    for lay in ("X|MEP-M-CHILLED R-25", "MEP-M-CONDENSATE-25D", "MEP-M-REFRIGERANT-35R", "ACMV_ONG GIO", "E-MANG CAP"):
        assert q.is_candidate(lay, cfg), lay
    assert [q.layer_class(la, cfg) for la in ("ACMV_ONG GIO", "E-MANG CAP", "MEP-M-CHILLED F-25")] == ["ong_gio", "thang_mang", "ong"]
    table = tuple((kw, "ong", ab, name, "", "", "ACMV") for kw, ab, name in (("REFRIGERANT", "RS", "M-Refrigerant Suction"), ("CHILLED-R", "CHWR", "M-Chiller Return"), ("CHILLED", "CHWS", "M-Chiller Supply")))
    m = {"group": "HVAC", "labels": [(50, 5, "ong", "DN50", ""), (60, 30, "ong", "Ø9.5/15.9", "")], "scale": {"scale": 100}}
    ps = [("MEP-M-CHILLED R-25", "ong", 50, 0, 100.0, (0, 0, 100, 0)), ("MEP-M-REFRIGERANT-35R", "ong", 50, 10, 100.0, (0, 10, 100, 10))]
    info = q.layer_table([m], [ps], cfg, flows, table, lambda c, g: "")
    assert [(info[("HVAC", p[0])]["code"], info[("HVAC", p[0])]["flow"]) for p in ps] == [("CHWR", "HVAC · nước lạnh"), ("RS", "HVAC · VRV / gas lạnh")]
    assert [r[2] for r in q.size_pieces(m, ps, info, lambda c, g: "")] == ["DN50", "Ø9.5/15.9"]


def test_layer_system_needs_a_clear_majority():
    from lpspec import quantity as q
    hit = {"abbrev": "SW, WP"}
    assert q.decide_layer({"RP": 700.0, "WP": 300.0}, hit)["code"] == "RP"
    split = q.decide_layer({"RP": 500.0, "WP": 500.0}, hit)
    assert (split["code"], split["source"]) == ("SW", "bang_he_boq")
    named = q.decide_layer({"HWR": 550.0, "HW": 450.0}, {"abbrev": "HW"}, "MEP-H-N-HWATR-50HWR")
    assert (named["code"], named["source"]) == ("HWR", "nhan_ban_ve")               # 55 % phiếu, đuôi tên layer xác nhận
    assert q.decide_layer({"RP": 100.0}, None)["source"] == ""                  # quá ít mét bỏ phiếu, không có bảng: để trống, không đoán


def test_boq_row_never_invents_revit_ids():
    from lpspec import quantity as q
    r = {"key": "P-1", "code": "CW", "size": q.UNSIZED, "flow": "Cấp nước", "tim_m": 12.5, "layer": "L"}
    b = q.boq_row(r, {"boq": None}, {"scale_source": "khung_ten", "levels": "L24"}, 1)
    assert b["elementIds"] == [] and "uniqueId" not in b and b["codeSize"] == "" and b["lenM"] == 12.5
    assert "chưa kiểm" in b["remark"] and q.UNSIZED in b["remark"]
    d = q.boq_row({**r, "cls": "ong_gio", "size": "rộng 550"}, {"boq": None}, {"scale_source": "kich_thuoc", "levels": "L24"}, 1)
    assert d["typeOfItem"] == "DUCT" and "đo trên hình" in d["remark"]


def _tim(lines, labels=(), cls="ong_gio", mm=35.2778):
    """[(cỡ hoặc bề rộng làm tròn, mét)] của đường tim; tờ 1/100."""
    import math
    from lpspec import twoedge as t
    return sorted((r["size"] or round(r["w"]), round(math.dist(r["line"][:2], r["line"][2:]) * mm / 1000, 2)) for r in t.centerlines(lines, list(labels), mm, cls)["runs"])


def _box(x, y, ln, w, turn=False):
    """Hai mép và hai đầu của ống dài ln, rộng w (mm thật, tờ 1/100), góc dưới trái ở (x, y) điểm."""
    ln, w = ln / 35.2778, w / 35.2778
    q = [(x, y, x + ln, y), (x, y + w, x + ln, y + w), (x, y, x, y + w), (x + ln, y, x + ln, y + w)]
    return [(b, a, d, c) for a, b, c, d in q] if turn else q


def test_two_edges_become_one_centerline():
    """Ống gió 10 m rộng 300 ra đúng 10 m tim, xoay tờ cũng vậy; nhãn không khớp bề rộng thì không gán."""
    for turn in (False, True):
        assert _tim(_box(100, 100, 10000, 300, turn), [(250, 104, "300x200") if not turn else (104, 250, "300x200")]) == [("300x200", 10.0)]
    assert _tim(_box(100, 100, 10000, 300), [(250, 104, "500x450")]) == [(300, 10.0)]


def test_two_ducts_side_by_side_are_not_paired_across_the_gap():
    """Hai ống 250 cách nhau 60 mm: khe giữa hai ống không được thành ống thứ ba."""
    a, gap = _box(100, 100, 8000, 250), 310 / 35.2778
    assert _tim(a + _box(100, 100 + gap, 8000, 250)) == [(250, 8.0), (250, 8.0)]


def test_branch_cuts_one_edge_but_the_main_stays_whole():
    """Mép dưới bị nhánh 200 cắt quãng: ống chính vẫn 6 m, nhánh tính từ mép ống chính."""
    k = 1 / 35.2778
    main = [(0, 0, 6000 * k, 0), (0, 400 * k, 2000 * k, 400 * k), (2200 * k, 400 * k, 6000 * k, 400 * k)]
    side = [(2000 * k, 400 * k, 2000 * k, 3400 * k), (2200 * k, 400 * k, 2200 * k, 3400 * k)]
    assert _tim(main + side) == [(200, 3.0), (400, 6.0)]


def test_equal_branches_are_ducts_and_hatching_is_not():
    """Dãy nhánh 150 dài bằng nhau vẫn là ống; vạch chéo cách đều trong lòng máng và hàng lỗ li ti của thang cáp thì không."""
    row = [q for i in range(5) for q in _box(100, 100 + i * 14, 1400, 150)]
    assert _tim(row) == [(150, 1.4)] * 5
    tray = _box(100, 100, 6000, 300)
    hatch = [(102 + 3 * i, 100, 102 + 3 * i + 8.5, 108.5) for i in range(50)]
    holes = [(101 + 5.4 * i, 100 + f * 8.504, 102.8 + 5.4 * i, 100 + f * 8.504) for i in range(30) for f in (.25, .5, .75)]
    assert _tim(tray + hatch, cls="thang_mang") == [(300, 6.0)] == _tim(tray + holes, cls="thang_mang")


def test_riser_box_is_not_a_run():
    """Hộp gen đứng (chữ nhật có hai đường chéo) không cộng vào mét ngang."""
    x, y, a, b = 100, 100, 700 / 35.2778, 500 / 35.2778
    assert _tim(_box(x, y, 700, 500) + [(x, y, x + a, y + b), (x, y + b, x + a, y)]) == []


def test_takeoff_runs_keep_length_and_topology():
    """Gộp vạch thành ống không làm đổi tổng mét; cút không bị kéo thẳng; tê và cút cùng mạng, ống rời thì khác mạng."""
    from lpspec import takeoffview as tv
    dashes = [(10.0, (i * 10.0, 0.0, i * 10.0 + 10.0, 0.0)) for i in range(5)]
    elbow = [(20.0, (50.0, 0.0, 50.0, 20.0))]
    runs = tv.straight_runs(dashes + elbow)
    assert sorted(round(r[0], 6) for r in runs) == [20.0, 50.0]
    assert [r[1] for r in runs if r[0] == 50.0] == [[0.0, 0.0, 50.0, 0.0]]
    # hai ống song song cách nhau 3 pt, đầu ngang nhau: không được gộp, không cùng mạng
    assert len(tv.straight_runs([(10.0, (0.0, 0.0, 10.0, 0.0)), (10.0, (0.0, 3.0, 10.0, 3.0))])) == 2
    net = tv.networks_of([[0, 0, 50, 0], [50, 0, 50, 20], [25, 0.5, 25, -30], [0, 9, 40, 9]])
    assert net[0] == net[1] == net[2] != net[3]
    # chuỗi vạch cong dần: từng cặp gần như thẳng nhưng cả chuỗi thì không, phải giữ từng vạch
    import math
    pts, a = [(0.0, 0.0)], 0.0
    for _ in range(40):
        a += 0.03
        pts.append((pts[-1][0] + 10 * math.cos(a), pts[-1][1] + 10 * math.sin(a)))
    arc = [(10.0, (*u, *v)) for u, v in zip(pts, pts[1:])]
    assert len(tv.straight_runs(arc)) == 40
    # đi kiểm từng tuyến: mỗi ống đúng một bước, đoạn liền cùng cỡ chung bước, cỡ lớn trước, đoạn dưới 2 m gom lại, mạng dài đi trước
    run = lambda net, size, m, *line: {"net": net, "flow": "Thoát nước", "cls": "ong", "size": size, "m": m, "line": line}
    todo = [run(1, "DN50", 9, 0, 90, 9, 90), run(0, "DN50", 3, 50, 0, 50, 30), run(0, "DN100", 5, 0, 0, 50, 0), run(0, "DN100", 5, 50, 0, 90, 0),
            run(0, "DN50", 1, 10, 0, 10, 5), run(0, "DN50", 1, 20, 0, 20, 5)]
    assert tv.steps_of(todo) == [[2, 3], [1], [4, 5], [0]]


def test_pipe_takes_its_own_label():
    """Nhãn thuộc về ống nằm sát nó: trục dài nhận nhãn của mình ở mọi khúc, ống bên cạnh không lấy nhầm; mã lạ vẫn đặt được cỡ cho layer đã bầu ra nó."""
    from lpspec import quantity as q
    lines = [("P-PIPE-A", 0.0, 0.0, 600.0, 0.0), ("P-PIPE-B", 0.0, 15.0, 600.0, 15.0), ("P-PIPE-A", 300.0, 0.0, 300.0, -30.0)]
    raw = [(la, (a + c) / 2, (b + d) / 2, abs(c - a) + abs(d - b), (a, b, c, d)) for la, a, b, c, d in lines]
    labels = [(80.0, -5.0, "ong", "DN125", "QX"), (520.0, -5.0, "ong", "DN100", "QX"), (300.0, 20.0, "ong", "DN200", "QY"), (306.0, -20.0, "ong", "DN50", "QX")]
    m = {"group": "Cấp thoát nước", "pieces": raw, "labels": labels}
    cut = q.sheet_pieces(m, {"class_patterns": {}})
    assert abs(sum(p[4] for p in cut) - 1230.0) < 1e-6 and max(p[4] for p in cut) <= q.CUT_PT
    assert {la: dict(v) for la, v in q.votes_of_sheet(cut, labels).items()} == {"P-PIPE-A": {"QX": 630.0}, "P-PIPE-B": {"QY": 600.0}}
    info = {("Cấp thoát nước", f"P-PIPE-{x}"): {"flow": f"Hệ {x}", "cls": "ong", "code": c} for x, c in (("A", "QX"), ("B", "QY"))}
    got = {}
    for lay, _c, size, pt, _s in q.size_pieces(m, cut, info, lambda code, group: ""):
        got[(lay[-1], size)] = round(got.get((lay[-1], size), 0) + pt)
    assert got == {("A", "DN125"): 320, ("A", "DN100"): 280, ("B", "DN200"): 600, ("A", "DN50"): 30}, got


def test_takeoff_index_matches_sheet_pages():
    """Trang khối lượng chung: tổng bằng đúng các tuyến của từng tờ; dấu đổi khi bất kỳ ống nào đổi hệ hoặc cỡ; tờ chưa dựng trang vẫn cộng và được đánh dấu."""
    import tempfile
    from lpspec import takeoffview as tv
    with tempfile.TemporaryDirectory() as t:
        job = Path(t) / "vi-du"
        run = lambda m, size="DN50", cls="ong": {"flow": "Cấp nước </script>", "cls": cls, "size": size, "m": m}
        for side, key, runs in (("old", "P-1", [run(1.1), run(2.2), run(3.0, "DN80")]), ("new", "P-1", [run(4.4)]), ("new", "P-2", [run(9.0)])):
            tv.runs_path(job, side, key).parent.mkdir(parents=True, exist_ok=True)
            tv.runs_path(job, side, key).write_text(json.dumps({"group": "Cấp thoát nước", "runs": runs}), encoding="utf-8")
        (job / "tuyen/P-1.html").write_text("", encoding="utf-8")
        side = lambda sha: {"sha256": sha * 8, "drawing_no": "", "title": "Tầng 1"}
        (job / "pairs.json").write_text(json.dumps({"pairs": [{"key": "P-1", "old": side("a1"), "new": side("b2")}, {"key": "P-2", "old": None, "new": side("c3")}]}), encoding="utf-8")
        assert tv.write_index(job) == {"file": "khoi-luong.html", "n_sheets": 2, "n_no_page": 1}
        html = (job / "khoi-luong.html").read_text(encoding="utf-8")
        s, other = sorted(json.loads(html.split("const D = ", 1)[1].split(";\n", 1)[0].replace("<\\/", "</"))["sheets"], key=lambda s: s["key"])
        assert s["page"] and not other["page"] and s["stamp"].split("|") == [tv.stamp_of([run(1.1), run(2.2), run(3.0, "DN80")]), tv.stamp_of([run(4.4)])]
        assert tv.stamp_of([run(1.0), run(1.0, "DN80")]) != tv.stamp_of([run(1.0, "DN80"), run(1.0)])          # cùng số ống, cùng tổng mét nhưng khác cỡ
        assert html.count("</script>") == 1 and s["store"] == "lpspec-tuyen:vi-du:b2b2b2b2:vi-du:a1a1a1a1:P-1"
        assert [r[2:] for r in s["rows"]] == [["DN50", 3.3, 4.4], ["DN80", 3.0, 0.0]]
        tv.drop_stale(job, {"old": {}, "new": {"P-2": {}}})                       # đo lại mà P-1 không còn số: trang tổng không được cộng số cũ
        assert not (job / "tuyen/P-1.html").exists() and [f.stem for f in (job / "tuyen").rglob("*.json")] == ["P-2"]


def test_parallel_pipes_keep_their_own_labels():
    """Cặp cấp và hồi cách nhau 5 pt, cùng layer, mỗi ống hai khúc: không gộp thành một ống, mỗi ống giữ cỡ của mình."""
    from lpspec import quantity as q
    ps = [("L", "ong", x + 50, y, 100, (x, y, x + 100, y)) for y in (0, 5) for x in (0, 100)]
    labels = [(150, -10, "ong", "DN100", ""), (20, 15, "ong", "DN50", "")]
    assert [labels[j][3] for j in q.labels_of_pipes(ps, labels, q.SIZE_R)] == ["DN100", "DN100", "DN50", "DN50"]


def test_takeoff_palette():
    from lpspec import takeoffview as tv
    one = tv.palette_of([{"flow": "Chữa cháy", "size": "DN100"}, {"flow": "Chữa cháy", "size": "DN25"}, {"flow": "chưa xếp hệ", "size": "chưa gắn cỡ"}])
    assert one["by"] == "size" and list(one["size"]) == ["DN25", "DN100", "chưa gắn cỡ"] and one["size"]["chưa gắn cỡ"] == tv.GREY
    assert tv.palette_of([{"flow": "A", "size": "DN25"}, {"flow": "B", "size": "DN25"}])["by"] == "flow"


def test_electrical_floors_and_heights():
    from lpspec import electrical_job as ej
    assert [ej.floors_of(x) for x in ("26-30", "25", "TẦNG KỸ THUẬT", "", "30-26")] == [5, 1, 1, 1, 1]
    it = {"kind": "ổ cắm", "mount": "gắn tường", "height_mm": None}
    assert ej.height_of(it, {}) is None                                        # bản vẽ không ghi thì không tự đặt số
    assert ej.height_of(it, {"heights_mm": {"ổ cắm": 300}}) == 300
    assert ej.height_of(it, {"heights_mm": {"ổ cắm": 300, "ổ cắm · gắn tường": 450}}) == 450
    assert ej.height_of({**it, "height_mm": 0}, {"heights_mm": {"ổ cắm": 300}}) == 0


def test_electrical_answer_wins_over_match():
    from lpspec import electrical_job as ej
    g = {"id": "K1", "status": "chờ", "cands": [], "row": None}
    assert ej.decide(g, {}, {})["by"] == "chưa có tên"
    assert ej.decide(g, {}, {"shapes": {"K1": {"skip": True}}})["skip"] is True
    a = ej.decide(g, {}, {"shapes": {"K1": {"name": "Ổ âm sàn", "kind": "ổ cắm", "mount": "âm sàn"}}})
    assert a["by"] == "người" and a["height_mm"] == 0                          # âm sàn nằm ở mặt sàn
    assert ej.decide(g, {}, {"shapes": {"K1": {"name": "Ổ", "kind": "ổ cắm", "mount": "âm sàn", "height_mm": 50}}})["height_mm"] == 50


def test_electrical_totals_count_floors_and_repeats_once():
    from lpspec import electrical_job as ej
    s = {"floors": 3, "devices": {"K1": 4, "K2": 1}, "key": "E-1", "repeats": {"K2": [["E-2"]]}, "wire": {"A": 10.0, "B": 2.0}, "ends": {"K1": 2}, "run_mm": 2700, "shop_m": 11.0, "proposed_m": 1.0, "home_m": 0.0}
    items = {"K1": {"kind": "ổ cắm", "mount": "", "height_mm": 300}, "K2": {"kind": "tủ", "mount": "", "height_mm": None}}
    s["home_ends"] = {}
    home = {**s, "key": "E-2", "devices": {}, "repeats": {}, "wire": {}, "ends": {}, "shop_m": 0.0, "proposed_m": 0.0}
    t = ej.totals_of([s, home], items, {"off_wire": ["B"]})
    assert t["devices"] == {"K1": 12} and t["wire"] == {"A": 30.0} and t["shop_m"] == 33.0
    assert abs(t["vertical_m"] - 3 * 2 * 2.4) < 1e-9 and t["unknown_ends"] == 0
    t = ej.totals_of([{**s, "run_mm": None}, home], items, {})
    assert t["vertical_m"] == 0 and t["unknown_ends"] == 6
    t = ej.totals_of([s, home], items, {"off": ["K1"], "off_route": ["shop_m"]})
    assert t["devices"] == {} and t["vertical_m"] == 0 and t["unknown_ends"] == 0 and t["shop_m"] == 0 and t["proposed_m"] == 3.0
    assert ej.totals_of([s, {**home, "floors": 0}], items, {})["devices"]["K2"] == 3      # tờ cấp nguồn không bốc thì tủ đếm ở tờ chiếu sáng
    assert ej.totals_of([s, {**home, "floors": 1}], items, {})["devices"]["K2"] == 2      # chỉ bốc 1 trong 3 tầng thì 2 tầng còn lại đếm ở đây
    down = {**s, "home_ends": {"K1": 1}}
    a, b = (ej.totals_of([down, home], items, {"off_route": r})["vertical_m"] for r in ([], ["home_m"]))
    assert a > b == ej.totals_of([s, home], items, {})["vertical_m"]                      # bỏ tuyến về tủ thì bỏ luôn đoạn xuống tủ


def test_electrical_ids_survive_new_issue():
    """Đợt phát hành sau chèn dòng vào bảng ký hiệu, bỏ bớt tờ: mã dòng và mã nhóm hình phải giữ nguyên để câu trả lời của người không trỏ nhầm."""
    from lpspec import electrical as el, electrical_job as ej
    row = lambda en: {"tags": ["A"], "en": en, "mount": "", "vi": en, "kind": "đèn", "height_mm": None, "shapes": []}
    a, b = [row("X"), row("Y"), row("Y")], [row("MOI"), row("X"), row("Y"), row("Y")]
    ej._row_ids(a), ej._row_ids(b)
    assert [r["id"] for r in a] == [r["id"] for r in b[1:]] and len({r["id"] for r in b}) == 4
    assert ej._stamp({}, a) != ej._stamp({}, b)
    c = [{**row("X"), "height_mm": 300}]
    ej._row_ids(c)
    assert c[0]["id"] != a[0]["id"]                                             # hai bộ ghi hai cao độ khác nhau thì không gộp làm một

    def dev(w, h):
        p = [[0, 0], [w, 0], [w, h], [0, h], [0, 0]]
        return {"shape": f"{w}x{h}", "status": "chờ", "row": None, "cands": [], "polys": [p], "box": [0, 0, w, h], "inner": [], "layer": "L"}
    cfg = {"shape_same": 0.05}
    first = [{"side": "new", "key": k, "devices": [dev(*d)]} for k, d in (("E-1", (10, 10)), ("E-2", (10.3, 10)), ("E-3", (30, 4)))]
    known = ej._remember([], ej.shape_catalog(first, {}, cfg))
    later = [{"side": "new", "key": "E-2", "devices": [dev(10.3, 10)]}]
    fresh = ej.shape_catalog([{**later[0], "devices": [dev(10.3, 10)]}], {}, cfg)[0]["id"]
    kept = ej.shape_catalog(later, {}, cfg, json.loads(json.dumps(known)))
    assert first[0]["devices"][0]["group"] == first[1]["devices"][0]["group"] == kept[0]["id"] and len(kept) == 1
    assert fresh != kept[0]["id"]                                               # không có sổ nhóm thì mã đổi: đúng lỗi đã gặp


def test_job_name_cannot_leave_output_folder():
    from lpspec import service
    for bad in ("..", ".", "a/b", "...."):
        try:
            service.job_dir(bad)
        except service.ServiceError as exc:
            assert exc.code == "bad_request"
        else:
            raise AssertionError(bad)


def _sheet(draw, w=600, h=400):
    import pymupdf
    doc = pymupdf.open()
    draw(doc.new_page(width=w, height=h))
    return pymupdf.open("pdf", doc.tobytes())


def test_recolour_or_lineweight_is_not_a_change():
    def draw(color, width, grey):
        def f(pg):
            pg.draw_line((50, 200), (500, 200), color=color, width=width)
            pg.draw_circle((300, 200), 6, color=color, fill=color)
            pg.draw_rect((50, 40, 550, 360), color=(grey,) * 3, width=0.3)
        return f
    a, b = _sheet(draw((0, 0, 0), 2.0, 0.6)), _sheet(draw((1, 1, 0), 0.2, 0.75))
    for x, y in ((a, b), (b, a)):
        assert diff.diff_raster(x[0], y[0])["n_regions"] == 0


def test_route_moved_added_removed_is_reported():
    def base(pg):
        pg.draw_line((50, 200), (500, 200), color=(0, 0, 0), width=1)

    def moved(pg):
        pg.draw_polyline([(50, 200), (250, 200), (250, 230), (500, 230)], color=(1, 0, 0), width=1)

    def extra(pg):
        base(pg)
        pg.draw_line((300, 200), (300, 320), color=(1, 1, 0), width=0.2)
    a, m, e = _sheet(base), _sheet(moved), _sheet(extra)
    r = diff.diff_raster(a[0], m[0])
    assert r["n_regions"] >= 1 and r["added_px"] > 400 and r["removed_px"] > 400
    assert [g["type"] for g in diff.diff_raster(a[0], e[0])["regions"]] == ["them"]
    assert [g["type"] for g in diff.diff_raster(e[0], a[0])["regions"]] == ["bot"]


def test_grey_architecture_is_background():
    a = _sheet(lambda pg: pg.draw_line((50, 200), (500, 200), color=(0, 0, 0)))
    b = _sheet(lambda pg: (pg.draw_line((50, 200), (500, 200), color=(0, 0, 0)), pg.draw_rect((100, 250, 400, 350), color=(0.5, 0.5, 0.5))))
    assert diff.diff_raster(a[0], b[0])["n_regions"] == 0
    assert not diff.is_system_stroke((1, 0, 0), "X$0$SPE_E-Update REV04 (30.10.2026)")
    assert not diff.is_system_stroke((0, 0, 0), "MEP-H-TXT25") and diff.is_system_stroke((1, 1, 0), "MEP-F-SPK-25")


def test_viewport_rescale_is_not_a_change():
    old = [item(f"PHONG {i}", 100 + 37 * (i % 9), 80 + 41 * (i // 9)) for i in range(45)] + [item("PRJ-M-1", 900, 500)]
    new = [(t, 1.5 * x0 - 60, 1.5 * y0 + 20, 1.5 * x1 - 60, 1.5 * y1 + 20, *s) for t, x0, y0, x1, y1, *s in old[:-1]] + [old[-1]]
    new[7] = ("DN150", *new[7][1:])
    td = diff.diff_text(old, new, strip_x0=800)
    assert abs(td["scale"] - 1.5) < 0.01 and len(td["changed"]) == 1 and not td["added"] and not td["removed"]
    c = td["changed"][0]
    assert c["old_text"] == "PHONG 7" and all(abs(u - v) < 0.6 for u, v in zip(c["old"], old[7][1:5]))
    assert all(abs(u - v) < 0.6 for u, v in zip(diff.to_new(c["old"], td), c["new"]))
    same = diff.diff_text(old, [(t, x0 + 5, y0, x1 + 5, y1, *s) for t, x0, y0, x1, y1, *s in old], strip_x0=800)
    assert "scale" not in same and same["offset"] == [5.0, 0.0]


def test_only_new_designer_clouds_count():
    c = lambda x, layer="": {"box": [x, 100, x + 80, 160], "layer": layer, "rev": "REV04", "date": "30/10/2026", "tag": "01"}
    r = diff.diff_clouds([c(100)], [c(103), c(400)], {"offset": [0.0, 0.0]})
    assert [x["box"][0] for x in r["new"]] == [400] and r["n_kept"] == 1
    d = {"text": {"offset": [0.0, 0.0], "body": {"added": 2}, "changed": [], "removed": [],
                  "added": [{"text": "DN80", "box": [420, 120, 440, 128], "zone": "vung_ve"},
                            {"text": "01", "box": [390, 120, 400, 128], "zone": "vung_ve"}]},
         "raster": {"regions": []}, "clouds": {**r, "new": r["new"] + [c(700)]}}
    items, meta = cards.collect_items(d, 2000)
    pts = cards.cluster(items, meta["clouds"], meta["not_listed"])
    assert [i["new_text"] for i in items] == ["DN80"] and meta["not_listed"]["added"] == 0
    assert [(len(p["items"]), len(p["clouds"])) for p in pts] == [(1, 1), (0, 1)]


def test_status_type_code_from_name():
    from lpspec import drawstatus as ds
    want = {"CLUB DOUBLE - D3 - C": "D3-C", "SUITE KING - SK 01": "SK1", "STANDARD KING - K-3`( DDA )": "K3'", "CLUB DOUBLE - D ( MUR )": "D(MUR)",
            "CLUB DOUBLE -D-C": "D-C", "RITZ CARLTON SUITE": "RCS", "GHI CHU CHUNG": ""}
    assert {k: ds.code_of_name(k) for k in want} == want


def test_status_sprinkler_added_removed_after_sheet_shift():
    from lpspec import drawstatus as ds
    old = [[50.0 * i + 7 * (i % 3), 40.0 * j, "xuong"] for i in range(8) for j in range(5)]
    new = [[x + 12, y - 5, k] for x, y, k in old]
    r = ds.head_changes(old, new)
    assert (r["giu"], r["them"], r["bot"], r["dich"]) == (40, [], [], [12, -5])
    moved = new[:-2] + [[new[-2][0] + 9, new[-2][1], "xuong"], [900.0, 900.0, "len"]]       # một đầu dời 9 pt, một đầu bỏ, một đầu thêm
    r = ds.head_changes(old, moved)
    assert r["giu"] == 38 and len(r["them"]) == 2 and len(r["bot"]) == 2


def test_status_size_change_ignores_repeated_label():
    from lpspec import drawstatus as ds, statusboard as sb
    fig = lambda *w: {"spec": ds._spec(w)}
    old = fig("FCU-H-K1-1", "400x250 RAD", "LINEAR BAR GRILLE:", "950 X 200MM NECK SIZE", "1000 X 250MM FACE SIZE")
    assert old["spec"] == {"mieng": {"950X200": 1}, "ong": {"400X250": 1}, "fcu": {"FCU-H-K1-1": 1}}
    twice = "LINEAR BAR GRILLE: 950 x 200mm Neck Size 1000 x 250mm Face Size"
    assert sb.spec_diff(old, fig("%%UFCU-H-K1-1", "400X250", twice, twice)) == "không đổi"
    assert sb.spec_diff(old, fig("FCU-H-K1-1", "400x300 RAD", twice)) == "ống: 400X250 → 400X300"
    assert sb.spec_diff(old, None) == "chưa có hình để so"


def test_status_counts_need_both_releases():
    from lpspec import statusboard as sb
    assert sb._span(([1, 2], [1, 1]), most="đèn") == "1 → 1"      # vùng căn loang chỉ làm số tăng
    assert sb._span(([], [0]), most="x") == "chưa tách"
    assert sb._span(([0], [0]), most="đèn") == "chưa tách"
    assert sb._span(([7, 10], [7, 10])) == "7–10 → 7–10"


def test_status_cable_tray_width_change():
    from lpspec import statusboard as sb
    duct = "BUSDUCT AL 800A FROM MSB-6-H2 TO LEVEL 46"
    old = {"tray": {"CABLE TRAY W500xH100 mm FOR POWER": 1, "CABLE TRAY W300xH100 mm FOR POWER, GO TO LEVEL 47": 1, duct: 1}}
    new = {"tray": {"CABLE TRAY W700xH100 mm FOR POWER": 1, "CABLE TRAY W500xH100 mm FOR POWER, GO TO LEVEL 47": 1, duct: 2}}
    assert sb.tray_diff(old, new) == "máng cáp lên tầng 47: W300xH100 → W500xH100 · máng cáp: W500xH100 → W700xH100 · busduct 800A MSB-6-H2: 1 → 2 nhãn"
    assert sb.tray_diff(old, old) == "" and sb.tray_diff(None, new) == ""


def _stub(stem, words=(), tb=None, page_no=None, rel=None):
    return {"rel": rel or stem + ".pdf", "file": Path(rel or stem + ".pdf").name, "bytes": 1, "pages": 1, "stem": stem, "sha256": rel or stem, "page_no": page_no, "n_text": 1, "n_shx": 0,
            "tb": {**dict.fromkeys(("title", "drawing_no", "issue_date", "scale"), ""), "revisions": [], "rev_tags": [], "has_cloud_marker": False, "notes": [], **(tb or {})}, "_w": set(words)}


def test_numbering_picks_the_rule_that_pairs_most():
    from lpspec import numbering as nb
    assert nb.split_rev("CTN-02 Mặt bằng tầng 2 Rev B") == ("CTN-02 MAT BANG TANG 2", "B")
    assert nb.split_rev("DH-01 (1)")[0] == "DH-01"
    old = [_stub(f"A-10{i}-A {t}") for i, t in enumerate("xyz")]                    # đuôi phát hành A -> B, phần tên cũng đổi: chỉ cách bỏ đuôi ghép được
    new = [_stub(f"A-10{i}-B {t}{t}") for i, t in enumerate("xyz")]
    pick = nb.assign(old, new, {})
    assert pick["rule"] == "ma_bo_duoi" and [r["key"] for r in old] == [r["key"] for r in new] == ["A-100", "A-101", "A-102"]
    old = [_stub("bo cu", tb={"drawing_no": f"AC-{i}", "rev": "1"}, page_no=i) for i in (1, 2, 3)]      # PDF gộp: số chỉ có ở khung tên, trang mới chèn vào giữa
    new = [_stub("final", tb={"drawing_no": n, "rev": "2"}, page_no=i) for i, n in enumerate(("AC-1", "AC-1A", "AC-2", "AC-3"), 1)]
    pick = nb.assign(old, new, {})
    assert [r["key"] for r in new] == ["AC-1", "AC-1A", "AC-2", "AC-3"] and new[0]["sid"]["rev"] == "2" and not pick["n_weak"]
    assert nb.assign(old, new, {"numbering": {"rule": "ten_tep"}})["rule"] == "ten_tep"


def test_pair_keeps_newest_copy_and_matches_by_content():
    from lpspec import numbering as nb
    a, b = [f"PHONG{i}" for i in range(20)], [f"KHO{i}" for i in range(20)]
    old = [_stub("DH-01 Rev A", a), _stub("DH-01 Rev B", a), _stub("SK-7", b)]
    new = [_stub("DH-01 Rev C", a), _stub("ZZ-99", b[:-2] + ["MOI"]), _stub("QQ-5", ["KHAC%d" % i for i in range(20)])]
    nb.assign(old, new, {})
    res = match.pair(old, new, words_of=lambda r: r["_w"])
    by = {p["key"]: p for p in res["pairs"]}
    assert [(k, p["status"], p["matched_by"]) for k, p in by.items() if p["new"]] == [("DH-01", "co_thay_doi", "so_hieu"), ("QQ-5", "moi", ""), ("ZZ-99", "doi_so", "noi_dung")]
    assert res["duplicates"][0]["kept"] == "DH-01 Rev B.pdf" and not [p for p in res["pairs"] if p["status"] == "bo"]


def _pair_auto(old, new):
    from lpspec import numbering as nb
    nb.assign(old, new, {})
    res = match.pair(old, new, words_of=lambda r: r["_w"])
    return res, {((p["old"] or {}).get("rel"), (p["new"] or {}).get("rel")): p for p in res["pairs"]}


def test_same_number_sheets_are_never_lost():
    w = lambda tag, n=30: [f"{tag}-{i}" for i in range(n)]
    old = [_stub("101 Rev A", w("GIO"), rel="HVAC/101 Rev A.pdf"), _stub("101 Rev B", w("DEN"), rel="Electrical/101 Rev B.pdf")]
    new = [_stub("101 Rev C", w("DEN"), rel="Electrical/101 Rev C.pdf"), _stub("101", w("NUOC"), rel="Drainage/101.pdf"), _stub("101 Rev B", w("GIO"), rel="HVAC/101 Rev B.pdf")]
    res, by = _pair_auto(old, new)                                                       # ba bộ môn dùng chung dãy số
    assert {k: p["key"] for k, p in by.items()} == {("HVAC/101 Rev A.pdf", "HVAC/101 Rev B.pdf"): "101-HVAC", ("Electrical/101 Rev B.pdf", "Electrical/101 Rev C.pdf"): "101-DIEN",
                                                    (None, "Drainage/101.pdf"): "101-CTN"} and not res["duplicates"]
    _, by = _pair_auto([_stub(f"Block R{i}", w("CHUNG") + w(f"K{i}", 3)) for i in (1, 2, 3)], [_stub(f"Block R{i}", w("CHUNG") + w(f"K{i}", 3)) for i in (3, 1, 2)])
    assert set(by) == {(f"Block R{i}.pdf",) * 2 for i in (1, 2, 3)}                      # R1, R2, R3 là khối nhà, không phải lần phát hành
    _, by = _pair_auto([_stub("Chi tiet (1)", w("A")), _stub("Chi tiet (2)", w("B"))], [_stub("Chi tiet (2)", w("B") + ["THEM"])])
    assert set(by) == {("Chi tiet (2).pdf",) * 2, ("Chi tiet (1).pdf", None)} and by[("Chi tiet (1).pdf", None)]["status"] == "bo"
    _, by = _pair_auto([_stub("M-101 R1", w("A"))], [_stub("M-101 R2", w("A") + ["THEM"])])
    assert set(by) == {("M-101 R1.pdf", "M-101 R2.pdf")}                                 # một tờ mỗi bên: R1 -> R2 vẫn ghép
    res, by = _pair_auto([_stub("M-101", w("A"))], [_stub("M-101", w("A")), _stub("Bo", w("A") + ["QUAT-7"], page_no=2, rel="t2.pdf", tb={"drawing_no": "M-101"})])
    assert by[("M-101.pdf", "t2.pdf")]["matched_by"] == "trung_so" and res["duplicates"][0]["conflict"] and {p["key"] for p in res["pairs"]} == {"M-101", "M-101~2"}     # PDF gộp khác tệp riêng một chữ: so cả hai
    res, by = _pair_auto([_stub("Plan 1+A", w("A")), _stub("Plan 1&A", w("B"))], [_stub("Plan 1&A", w("B")), _stub("Plan 1+A", w("A"))])
    assert set(by) == {("Plan 1+A.pdf",) * 2, ("Plan 1&A.pdf",) * 2} and len({p["key"] for p in res["pairs"]}) == 2


def test_number_that_looks_like_date_or_revision_is_kept():
    from lpspec import numbering as nb
    for stem in ("E-01-02-03", "M-10-11-12", "TANG 01-02-03", "M-V-01", "P-R-02"):
        assert nb.split_name(stem)["name"] == stem, stem
    assert nb.split_name("M-104_20260930")["day"] == (26, 9, 30) and nb.split_name("M-104 30-09-26")["name"] == "M-104"
    base = [f"CHUNG-{i}" for i in range(30)]
    for stems, day in ((["E-01-02-01", "E-01-02-02"], None), (["So do mang LAN 1", "So do mang LAN 2"], None), (["Mat bang R1", "Mat bang R2"], ("01/10/2026", "05/10/2026")),
                       (["M-101 Tang 1", "M-101 Tang 2"], ("01/10/2026", "05/10/2026"))):        # tờ điển hình gần giống nhau, ngày khung tên khác nhau: vẫn là hai tờ
        mk = lambda extra: [_stub(s, base + [f"MA-{i}"] + extra * (i == 0), tb={"issue_date": day[i]} if day else {}) for i, s in enumerate(stems)]
        res, by = _pair_auto(mk([]), mk(["THEM-9"]))
        assert set(by) == {(f"{s}.pdf",) * 2 for s in stems} and not res["duplicates"], stems


def test_shifted_numbers_follow_title_and_next_floor_is_not_renumbering():
    t = ["TANG HAM", "TANG TRET", "TANG LUNG"]
    sheet = lambda i, name: _stub(f"P-10{i}", [f"{name[-3:]}-{k}" for k in range(20)], tb={"title": f"CAP NUOC {name}"})
    _, by = _pair_auto([sheet(i, n) for i, n in enumerate(t, 1)], [sheet(1, "GHI CHU")] + [sheet(i, n) for i, n in enumerate(t, 2)])
    assert set(by) == {(None, "P-101.pdf"), ("P-101.pdf", "P-102.pdf"), ("P-102.pdf", "P-103.pdf"), ("P-103.pdf", "P-104.pdf")}, sorted(by, key=str)
    floor = lambda n: _stub(f"P-{n}", [f"CHUNG-{k}" for k in range(30)], tb={"title": f"MAT BANG CAP NUOC TANG {n - 100}"})
    _, by = _pair_auto([floor(109), floor(110)], [floor(109), floor(111)])
    assert set(by) == {("P-109.pdf", "P-109.pdf"), ("P-110.pdf", None), (None, "P-111.pdf")}


def test_renumbering_never_steals_a_sheet_that_still_fits_its_own_number():
    base = [f"TAG-{k}" for k in range(40)]
    same = {("101.pdf", "101.pdf"), ("102.pdf", "102.pdf")}
    old = [_stub("101", base + ["LEVEL-01"]), _stub("102", base + ["LEVEL-02"])]
    _, by = _pair_auto(old, [_stub("101", [f"MOI-{k}" for k in range(40)]), _stub("102", base + ["LEVEL-02"])])      # 101 vẽ lại hẳn, 102 còn nguyên
    assert set(by) == same, sorted(by, key=str)
    s = lambda i, block, title: _stub(f"E-10{i}", base + [f"E-10{i}", f"BLOCK-{block}"], tb={"title": title, "drawing_no": f"E-10{i}"})
    t = "MAT BANG TANG DIEN HINH"                                                 # ba khối cùng tên, chèn một tờ ở đầu: chỉ chữ trên tờ phân biệt được
    _, by = _pair_auto([s(i, b, t) for i, b in enumerate("ABC", 1)], [_stub("E-101", [f"GHI-CHU-{k}" for k in range(9)], tb={"title": "GHI CHU CHUNG"})] + [s(i, b, t) for i, b in enumerate("ABC", 2)])
    assert set(by) == {(None, "E-101.pdf"), ("E-101.pdf", "E-102.pdf"), ("E-102.pdf", "E-103.pdf"), ("E-103.pdf", "E-104.pdf")}, sorted(by, key=str)
    _, by = _pair_auto([s(1, "A", "TANG 1"), s(2, "B", "TANG 2")], [s(1, "B", "TANG 2"), s(2, "A", "TANG 1")])      # hai tờ đổi số cho nhau
    assert set(by) == {("E-101.pdf", "E-102.pdf"), ("E-102.pdf", "E-101.pdf")}, sorted(by, key=str)
    for a, b in (("BLOCK A", "BLOCK B"), ("TANG HAM", "TANG MAI"), ("ZONE EAST", "ZONE WEST")):      # hai nơi khác nhau, không phải một tờ đổi số
        name = "MAT BANG CAP THOAT NUOC TANG DIEN HINH CAN HO "
        _, by = _pair_auto([_stub("P-201", base, tb={"title": name + a})], [_stub("P-301", base, tb={"title": name + b})])
        assert set(by) == {("P-201.pdf", None), (None, "P-301.pdf")}, (a, b, by)


def test_renumbering_looks_at_the_whole_set():
    """Bốn lỗi người rà tìm ra (dồn số ở tầng điển hình, mã nằm trong tên tệp, lần phát hành ghi trong tên, tên chỉ khác một chữ) và tờ gần như không có chữ."""
    import itertools
    import random
    base = [f"TAG-{k}" for k in range(60)]
    shifted = lambda pre, ext="": {(None, f"{pre}-101{ext}.pdf")} | {(f"{pre}-10{i}{ext}.pdf", f"{pre}-10{i + 1}{ext}.pdf") for i in (1, 2, 3)}
    # tầng điển hình không tên, tờ nào cũng sửa vài chữ, chèn một tờ ở đầu: từng cặp chỉ hơn nhau vài phần trăm, cả chuỗi mới đủ bằng chứng
    s = lambda i, tag, edit=0: _stub(f"M-10{i}", base[edit:] + [f"SUA-{tag}{k}" for k in range(edit)] + [f"MA-{tag}{k}" for k in range(5)])
    _, by = _pair_auto([s(i, t) for i, t in enumerate("ABC", 1)], [s(1, "X")] + [s(i, t, 2) for i, t in enumerate("ABC", 2)])
    assert set(by) == shifted("M"), sorted(by, key=str)
    # mã phân biệt nằm ngay trong tên tệp
    s = lambda i, k: _stub(f"M-10{i} So do tu DB-0{k}", base + [f"DB-0{k}", f"M-10{i}"])
    _, by = _pair_auto([s(i, i) for i in (1, 2, 3)], [s(i, i - 1) for i in (1, 2, 3, 4)])
    assert set(by) == {(None, "M-101 So do tu DB-00.pdf")} | {(f"M-10{i} So do tu DB-0{i}.pdf", f"M-10{i + 1} So do tu DB-0{i}.pdf") for i in (1, 2, 3)}, sorted(by, key=str)
    # tên ghi kèm lần phát hành, số tầng có và không có số 0
    s = lambda i, k, t: _stub(f"M-10{i}", base + [f"L-{k}"], tb={"title": t.format(k)})
    _, by = _pair_auto([s(i, i, "MẶT BẰNG TẦNG 0{} (LẦN 1)") for i in (1, 2, 3)], [s(i, i - 1, "MẶT BẰNG TẦNG {} (LẦN 2)") for i in (1, 2, 3, 4)])
    assert set(by) == shifted("M"), sorted(by, key=str)
    # tờ gần như không có chữ thì chỉ còn tên để dựa vào
    s = lambda i, t: {**_stub(f"M-10{i}", ["A"], tb={"title": t}), "sha256": t}
    _, by = _pair_auto([s(i, f"SƠ ĐỒ {t}") for i, t in enumerate("ABC", 1)], [s(i, f"SƠ ĐỒ {t}") for i, t in enumerate("XABC", 1)])
    assert set(by) == shifted("M"), sorted(by, key=str)
    # bản sao cũ và bản REV cũ còn sót trong thư mục không được giành cặp hay thành "đổi số"
    s = lambda stem, tag, t="TẦNG 1", **k: {**_stub(stem, base + tag, tb={"title": f"MẶT BẰNG {t}"}, **k), "sha256": stem + "".join(tag)}
    _, by = _pair_auto([s("M-101", ["A"]), s("M-102", ["B"], "TẦNG 2")], [s("M-101", ["A", "THEM"]), s("M-101 cu", ["A"]), s("M-102", ["B"], "TẦNG 2")])
    assert ("M-101.pdf", "M-101.pdf") in by and (None, "M-101 cu.pdf") in by, sorted(by, key=str)
    many = [f"A{i}" for i in range(4)]
    for copy in ("OLD-M-101", "M-101X", "M-101cu", "Copy of M-101"):          # bản sao y hệt bản cũ nằm cạnh bản đã sửa nhiều
        _, by = _pair_auto([s("M-101", many, "TẦNG ĐIỂN HÌNH")], [s("M-101", [f"Z{i}" for i in range(4)], "TẦNG ĐIỂN HÌNH"), s(copy, many, "TẦNG ĐIỂN HÌNH")])
        assert set(by) == {("M-101.pdf", "M-101.pdf"), (None, f"{copy}.pdf")}, sorted(by, key=str)
    res, by = _pair_auto([s("M-101 Rev A", ["A"], "TẦNG ĐIỂN HÌNH"), s("M-101 Rev B", ["A", "A2"], "TẦNG ĐIỂN HÌNH"), s("M-102", ["B"], "TẦNG ĐIỂN HÌNH")],
                         [s("M-101", ["A", "A2"], "TẦNG ĐIỂN HÌNH"), s("M-102", ["B"], "TẦNG ĐIỂN HÌNH"), s("M-103", ["C"], "TẦNG ĐIỂN HÌNH")])
    assert set(by) == {("M-101 Rev B.pdf", "M-101.pdf"), ("M-102.pdf", "M-102.pdf"), (None, "M-103.pdf")} and res["duplicates"][0]["kept"] == "M-101 Rev B.pdf", sorted(by, key=str)
    s2 = lambda stem, tag: s(stem, tag, "TẦNG ĐIỂN HÌNH")            # chèn một tầng ngay trước tầng cuối, chữ các tầng cũ giữ nguyên
    _, by = _pair_auto([s2("M-101", ["A"]), s2("M-102", ["B"]), s2("M-103", ["C"])], [s2("M-101", ["A"]), s2("M-102", ["B"]), s2("M-103", ["MOI"]), s2("M-104", ["C"])])
    assert ("M-103.pdf", "M-104.pdf") in by and (None, "M-103.pdf") in by, sorted(by, key=str)
    for a, b in (("KHỐI (R1)", "KHỐI (R2)"), ("KHU (VP)", "KHU (VS)"), ("TỦ (V1)", "TỦ (V2)"), ("HÚT KHÓI TẦNG HẦM", "HÚT KHÍ TẦNG HẦM"), ("GROUND FLOOR LIGHTING", "GROUND FLOOR LIGHTNING"), ("NƯỚC NÓNG", "NƯỚC LẠNH"), ("KHU VĂN PHÒNG", "KHU THƯƠNG MẠI")):
        _, by = _pair_auto([_stub("P-201", base, tb={"title": f"MẶT BẰNG {a}"})], [_stub("P-301", base, tb={"title": f"MẶT BẰNG {b}"})])
        assert set(by) == {("P-201.pdf", None), (None, "P-301.pdf")}, (a, b)
    # thuật toán ghép tối ưu so với thử hết mọi cách
    r = random.Random(7)
    for _ in range(60):
        n, m = r.randint(1, 5), r.randint(1, 5)
        w = match.np.array([[r.choice((0.0, r.random())) for _ in range(m)] for _ in range(n)])
        big = w if n <= m else w.T
        most = max(sum(big[i, j] for i, j in enumerate(p)) for p in itertools.permutations(range(big.shape[1]), big.shape[0]))
        got = match._best_pairs(w)
        assert abs(sum(w[c] for c in got) - most) < 1e-9 and len({i for i, _ in got}) == len({j for _, j in got}) == len(got)


def test_combined_pdf_pages_align_by_text_and_broken_file_is_named():
    pg = lambda i, tag: _stub("Bo", [f"{tag}-{k}" for k in range(20)] + ["DU-AN", "CHU-DAU-TU"], page_no=i, rel=f"{tag}{i}.pdf")
    _, by = _pair_auto([pg(i, t) for i, t in enumerate("ABCDE", 1)], [pg(i, t) for i, t in enumerate("AXBCE", 1)])
    assert set(by) == {("A1.pdf", "A1.pdf"), (None, "X2.pdf"), ("B2.pdf", "B3.pdf"), ("C3.pdf", "C4.pdf"), ("D4.pdf", None), ("E5.pdf", "E5.pdf")}, sorted(by, key=str)
    bad = {**_stub("M-7", rel="hong/M-7.pdf"), "error": "FileDataError", "sha256": ""}
    res, by = _pair_auto([_stub("M-7", ["A"] * 9)], [bad])
    assert [(p["status"], p["unreadable"]["file"]) for p in res["pairs"]] == [("khong_doc_duoc", "M-7.pdf")]


def test_hidden_hyphen_and_generic_title_block():
    from lpspec import extract
    assert extract.clean("ACMV\u00ad101\u00a0A") == "ACMV-101 A"
    items = [item("SỐ BẢN VẼ / DRAWING NO:", 1000, 750, 100, 10), item("ACMV-101A", 1000, 768, 60, 12), item("REV: 2", 1100, 770, 30, 10),
             item("TÊN BẢN VẼ / DRAWING TITLE:", 1000, 570, 130, 10), item("VENTILATION PLAN", 1000, 592, 90, 10), item("TỶ LỆ:", 1000, 650, 40, 10), item("1:100", 1000, 668, 30, 10)]
    tb = titleblock._read_generic({"items": items, "w": 1191.0, "h": 842.0})
    assert (tb["drawing_no"], tb["title"], tb["scale"], tb["rev"]) == ("ACMV-101A", "VENTILATION PLAN", "1:100", "2") and tb["strip_x0"] == 988.0
    low = [item("TÊN BẢN VẼ: CẤP NƯỚC TẦNG 1", 300, 780, 200, 10), item("SỐ BẢN VẼ: CTN-01", 800, 780, 120, 10), item("REV: B", 1080, 780, 30, 10), item("NGÀY:", 1000, 800, 30, 10), item("30/11/2026", 1035, 800, 50, 10)]
    tb = titleblock._read_generic({"items": low, "w": 1191.0, "h": 842.0})                          # khung tên nằm dưới đáy: không khai dải, chỉ khai đúng ô REV và ô ngày
    assert "strip_x0" not in tb and tb["stamp"] == [[1080, 780, 1110, 790], [1035, 800, 1085, 810]], tb
    no_rev = [x for x in low if not x[0].startswith(("REV", "NGÀY", "30/"))]
    for plan in ([item("LAN: 24", 300, 300, 40, 10)], [item("LAN", 300, 300, 20, 10), item("12", 330, 300, 10, 10)], [item("NGÀY: 15/03/2026", 300, 300, 90, 10)], [item("REV", 300, 300, 20, 10), item("A", 300, 315, 8, 10)],
                 [item("REV", 20, 780, 20, 10), item("A", 20, 795, 8, 10)], [item("NGÀY: 15/03/2026", 20, 790, 90, 10)]):      # cùng dải đáy nhưng ở góc kia của tờ
        assert not titleblock._read_generic({"items": no_rev + plan, "w": 1191.0, "h": 842.0}).get("stamp"), plan       # chữ trên mặt bằng không bao giờ được coi là ô của khung tên


def test_room_tags_of_other_projects():
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
    import thong_ke_can as t
    tag = lambda x, y, no, code, area="52,30 m²": [[no, x, y, x + 22, y + 9, "t"], [code, x + 34, y, x + 46, y + 9, "t"]] + ([[area, x, y + 16, x + 34, y + 25, "t"]] if area else [])
    items = tag(100, 100, "A501", "B1") + tag(300, 100, "A502", "2PN-A") + tag(500, 100, "A503", "B12", "71 m2") + tag(700, 100, "D201", "K1", None)      # D201: cửa, không có diện tích
    assert [(r["room"], r["code"]) for r in t.tag_codes(items, free=True)] == [("A501", "B1"), ("A502", "2PN-A"), ("A503", "B12")]
    assert t.tag_codes(items, free=False) == []                             # hồ sơ PRJ giữ nguyên luật cũ
    it = lambda s, x, y: [s, x - 12, y - 4, x + 12, y + 4, "t"]
    card = lambda no, code, x, area="52,30 m²": [it(no, x, 100), it(area, x, 116)] + ([it(code, x + 34, 100)] if code else [])
    three = lambda f="5", k="A": card(f"{k}{f}01", "B1", 100) + card(f"{k}{f}02", "B1", 300) + card(f"{k}{f}03", "C2", 500)
    codes = lambda items, info=None: [r["code"] for r in t.tag_codes(items, free=True, info=info)]
    assert codes(three() + [it("1200", 100, 90), it("D1", 134, 90)]) == ["B1", "B1", "C2"]                                  # kích thước ngay trên diện tích
    assert codes(sum([card(f"A50{i}", "WC", i * 200) + [it("B1", i * 200, 130)] for i in (1, 2, 3)], [])) == ["B1"] * 3      # mã nằm dưới diện tích
    table = sum([[it(f"A60{k}", 800, 500 + k * 40), it("C9", 830, 500 + k * 40), it("50,00 m²", 800, 516 + k * 40)] for k in (1, 2)], [])
    assert codes(three() + table) == ["B1", "B1", "C2"]                                                                     # bảng thống kê đặt trên mặt bằng
    dense = sum([[it(f"A50{k}", 100, 100 + k * 45), it("B1", 134, 100 + k * 45), it("50,00 m²", 100, 116 + k * 45)] for k in range(1, 7)], [])
    assert codes(dense) == ["B1"] * 6 and codes(three(f="9") + dense[:6]) == ["B1", "B1", "C2"] and codes(dense + table) == ["B1"] * 6                             # căn nhỏ in dày vẫn là căn; dòng ghi tầng khác là bảng
    assert codes(card("A501", "B1", 100) + card("A502", "B1", 300) + card("A503A", "C2", 500)) == ["B1", "B1", "C2"]        # số phòng có đuôi chữ
    assert codes(card("A501", "B1", 100) + card("A502", "PA", 300)) == ["B1", "PA"]                                         # tên loại căn trùng tên khoang
    assert not t.other_tower(frozenset("AB"), frozenset("B")) and not t.other_tower(frozenset("A"), frozenset("1")) and t.other_tower(frozenset("A"), frozenset("B"))
    row = lambda key, items, title="": {"kind": "mat_bang", "sid": {"zone": ""}, "levels": "5", "key": key, "group": "HVAC", "items": items, "tb": {"title": title}, "file": key}
    keep, t._items = t._items, lambda r: r["items"]
    try:
        run = lambda rows: t.release_schedule(rows, {""}, True)
        one = run([row("S5", three())])
        assert {c: v["n"] for c, v in one["by_floor"]["5"].items()} == {"B1": 2, "C2": 1} and not one["notes"], one["notes"]
        for rows in ([row("A5", three()), row("B5", three(k="B"))], [row("A5", three(), "MẶT BẰNG THÁP A"), row("B5", three(), "MẶT BẰNG THÁP B")]):
            r = run(rows)
            assert "5" not in r["by_floor"] and r["lost_floors"] == ["5"] and "CHƯA ĐẾM tầng 5" in r["notes"][0], r["notes"]
        assert "có nhiều tờ cùng bộ môn" in run([row("A5", three()), row("B5", three())])["notes"][0]                       # không ghi khối thì nói rõ đang hiểu thế nào
        assert "không thấy mã căn" in run([row("S5", card("A501", None, 100) + card("A502", None, 300))])["notes"][0]
    finally:
        t._items = keep


def test_notes_on_marked_pdf_sit_in_their_own_band():
    import tempfile
    from lpspec import caddiff, markcloud
    font = markcloud.pymupdf.Font("helv")
    with tempfile.TemporaryDirectory() as td:
        f = Path(td) / "a.pdf"
        for size, scale in (((1191, 842), 1.0), ((2384, 1684), 2.0)):
            d = markcloud.pymupdf.open()
            pg = d.new_page(width=size[0], height=size[1])
            pg.insert_text((50, 12), "SAT MEP TREN")                         # chữ sát mép trên của tờ không được bị tiêu đề đè
            d.save(f)
            d.close()
            out = markcloud.pymupdf.open()
            page, band = markcloud.banner_page(out, f)
            markcloud.banner(page, band, "TIEU DE " * 60, markcloud.LEGEND, "ghi chu", font)
            assert abs(band - 44 * scale) < 0.1, band
            words = [w for w in page.get_text("words")]
            del page
            out.close()
            assert next(w for w in words if w[4] == "SAT")[1] > band and max(w[2] for w in words) <= size[0], words[-1]
        # tờ khoanh của công cụ CAD: số chỉ được ghi khi số lượng, màu và vị trí mây đều khớp danh sách
        colors = {k: v[1] for k, v in caddiff.CAD_COLOR.items()}
        ch = [{"kind": "modified", "box": [0, 0, 10, 10], "detail": "text: 'DN25' -> 'DN50'", "entity": "TEXT", "layer": "CHU"},
              {"kind": "added", "box": [100, 100, 110, 110], "detail": "new entity", "entity": "LINE", "layer": "ONG"},
              {"kind": "removed", "box": [300, 0, 310, 10], "detail": "removed entity", "entity": "LINE", "layer": ""}]
        at = lambda b: markcloud.pymupdf.Rect(100 + b[0], 600 - b[3], 100 + b[2], 600 - b[1])
        for swap, want in ((False, 3), (True, 0)):
            d = markcloud.pymupdf.open()
            pg = d.new_page(width=1191, height=842)
            for i, c in enumerate(ch):
                pg.draw_rect(at(ch[(i + 1) % 3 if swap else i]["box"]), color=colors[c["kind"]], fill=colors[c["kind"]])
            d.save(f)
            d.close()
            assert caddiff.annotate(f, "CTN-01 · Model", ch, {"modified": 1, "added": 1, "removed": 1, "total_changes": 3}) == want, swap
            with markcloud.pymupdf.open(f) as d:
                notes = [a.info["content"] for a in d[0].annots() or []]
                assert len(d) == 2 and "DN25 → DN50" in d[1].get_text().replace("\xa0", " ") and len(notes) == want and (not want or notes[0] == "1 · SỬA: DN25 → DN50 · lớp CHU"), notes


def test_marked_pdf_of_unchanged_sheet_is_removed():
    import tempfile
    from lpspec import products
    with tempfile.TemporaryDirectory() as td:
        for k in ("A-01", "A-02"):
            (Path(td) / f"{k}.pdf").write_bytes(b"x")
        products._drop_stale(Path(td), {"A-01": {"error": "không có điểm thay đổi nào trong vùng vẽ"}, "A-02": {"error": ""}})
        assert [f.name for f in Path(td).glob("*.pdf")] == ["A-02.pdf"]


def test_cad_diff_finds_planted_changes():
    import tempfile
    import ezdxf
    from lpspec import caddiff, ext_revision
    if not ext_revision.available()["maiyulao-cad"]:
        print("        (bỏ qua: máy chưa có maiyulao-cad)")
        return
    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        for name in ("a", "b"):
            d = ezdxf.new("R2010")
            m = d.modelspace()
            for i in range(30):
                m.add_line((0, i * 500), (9000, i * 500))
            m.add_text("DN25" if name == "a" else "DN50", height=200).set_placement((100, -900))
            if name == "b":
                m.add_line((0, -5000), (9000, -5000))
            d.saveas(t / f"{name}.dxf")
        r, same = caddiff.compare(t / "a.dxf", t / "b.dxf", t / "r.pdf"), caddiff.compare(t / "a.dxf", t / "a.dxf", t / "s.pdf")
    assert r["status"] == "co_thay_doi" and same["status"].startswith("khong_doi"), (r["status"], same["status"])
    assert "DN25" in json.dumps(r) and "DN50" in json.dumps(r)


def test_cad_takeoff_on_sample_set():
    """Hồ sơ mẫu đi kèm: mét ống trên DXF phải ra đúng số tính tay (57,7 m thành 62,0 m khi thêm nhánh phòng 507), chênh số khối bằng 0."""
    import tempfile
    from lpspec import cadtakeoff, ext_revision
    if ext_revision.maiyulao_exe() is None:                     # gói rút gọn không kèm công cụ CAD
        return
    root = Path(__file__).resolve().parents[1] / "ho-so-mau"
    names = {s: f"CAD\\{next((root / d / 'CAD').glob('P-105*.dxf')).name}" for s, d in (("old", "Cu"), ("new", "Moi"))}
    with tempfile.TemporaryDirectory() as t:
        job = Path(t) / "vi-du"
        job.mkdir()
        (job / "cad.json").write_text(json.dumps({"old": str(root / "Cu"), "new": str(root / "Moi"), "files": [{"key": "P-105", "group": "Cấp thoát nước", "status": "co_thay_doi", "matched_by": "so_ban_ve", **names}]}), encoding="utf-8")
        assert cadtakeoff.run(job)["n_errors"] == 0
        r = json.loads((job / cadtakeoff.JSON).read_text(encoding="utf-8"))["files"][0]
        layers = {n: (round(a, 1), round(b, 1)) for n, a, b, run in r["layers"] if run}
        assert r["unit"] == "m" and layers == {"P-PIPE-WASTE": (57.7, 62.0), "P-PIPE-RAIN": (26.6, 26.6)}, layers
        assert r["blocks"] == [["LAVABO", 8, 8], ["WC-BET", 8, 8]]


def test_every_cli_command_is_handled():
    """Lệnh có trong --help mà không nhánh nào nhận thì từng thoát mã 0 và không làm gì (khoi-luong-cad)."""
    import contextlib
    import io
    import re
    from lpspec import cli, pipeline
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.suppress(SystemExit):
        cli.main(["--help"])
    names = {n.strip() for n in re.search(r"\{([^}]*)\}", out.getvalue()).group(1).split(",")}
    text = {m: Path(m.__file__).read_text(encoding="utf-8") for m in (cli, pipeline)}
    body = text[cli].split("a = ap.parse_args")[1] + text[pipeline].split("def dispatch")[1]
    lost = {n for n in names if n not in pipeline.STEP_COMMANDS and f'"{n}"' not in body}
    assert len(names) > 15 and not lost, lost


def test_vietnamese_legend_is_read():
    """Bảng ký hiệu của dự án khác: tiêu đề STT, KÝ HIỆU, MÔ TẢ và cột mô tả nằm xa cột ký hiệu."""
    import tempfile
    import pymupdf
    from lpspec import config, electrical
    pdf = next((Path(__file__).resolve().parents[1] / "ho-so-mau/Moi/PDF").glob("E-001*.pdf"))
    try:
        with tempfile.TemporaryDirectory() as t:
            (Path(t) / "du-an.json").write_bytes((config.PROFILE_DIR / "du-an/chung.json").read_bytes())
            config.use_job(Path(t))
            with pymupdf.open(pdf) as d:
                lines = [["".join(s["text"] for s in ln["spans"]), *ln["bbox"]] for b in d[0].get_text("dict")["blocks"] for ln in b.get("lines", [])]
                rows = electrical.read_legend(d[0], lines, config.tokens()["electrical"])
        assert [r["vi"] for r in rows][:3] == ["ĐÈN DOWNLIGHT ÂM TRẦN", "CÔNG TẮC GẮN TƯỜNG H=1200MM", "Ổ CẮM ĐÔI GẮN TƯỜNG H=300MM"], rows
    finally:
        config.use_job(Path("khong-co"))


def test_sheet_number_from_unlabelled_cells():
    """Khung tên không có nhãn "số bản vẽ": số nằm trong ô rời ABC | DP | CD | B8 | 0151. Ngày tháng và chữ giống nhau ở mọi tờ không được nhận."""
    from lpspec import extract, numbering
    def page(no, day):
        cells = [("ABC", 2090, 30), ("DP", 2150, 15), ("B8", 2190, 15), (no, 2230, 30), (day, 2110, 40)]
        return {"w": 2384, "h": 1684, "items": [item(t, x, 1645 if t != day else 1600, w) for t, x, w in cells]}
    rows = [{"sha256": str(i)} for i in range(6)]
    keep = extract.read_pdf
    extract.read_pdf = lambda path, sha="": {"pages": [page(f"01{51 + int(sha)}", f"{int(sha) + 1:02d}/10/2026")]}
    try:
        got = numbering.grid_numbers(rows)
    finally:
        extract.read_pdf = keep
    vals = list(got.values()) if isinstance(got, dict) else got
    assert len(vals) == 6 and sorted(str(v).rsplit("-", 1)[-1] for v in vals) == [f"01{51 + i}" for i in range(6)], got


def test_arch_objects_and_compare_by_code():
    """Phòng ghép theo MÃ dù đứng xa; cửa đọc đủ mã, chống cháy, cách âm; cửa đổi cách âm là SỬA, không phải bỏ rồi thêm."""
    from lpspec import arch
    def sheet(area, stc, x):
        return [("PHÒNG HỌP", [x, 88, x + 60, 96]), (f"(B8.0101) S={area} m²", [x, 100, x + 70, 108]), ("FFL +0.050", [x, 110, x + 40, 118]),
                ("FDS", [400, 400, 414, 408]), ("-D01a", [416, 400, 436, 408]), ("EI-60", [404, 410, 424, 418]), (stc, [404, 420, 428, 428])]
    a, b = arch.objects(sheet("20.5", "STC-38", 100), 2000), arch.objects(sheet("18.0", "STC-35", 900), 2000)
    door = next(o for o in a if o["kind"] == "cua")
    assert (door["code"], door["sub"]) == ("FDS-D01a", ["EI-60", "STC-38"]), door
    ch, *_ = arch.compare(a, b)
    assert sorted((c["kind"], c["has_old"], c["has_new"]) for c in ch) == [("cua", True, True), ("phong", True, True)], ch
    room = next(c for c in ch if c["kind"] == "phong")
    assert "20,50 m²" in room["old"] and "18,00 m²" in room["new"]


def test_arch_view_moved_on_sheet_is_not_a_change():
    """Mặt cắt đặt sang chỗ khác trên tờ: đo độ dời bằng bóng trục, chữ bên trong không thành thay đổi."""
    from lpspec import arch
    def sheet(dx):
        ax = [(f"C{8 + i}", [100 + 70 * i + dx, 500, 112 + 70 * i + dx, 510]) for i in range(7)]
        return ax + [("HÀNH LANG", [150 + dx, 300, 200 + dx, 308]), ("CW.A-75B", [300 + dx, 350, 340 + dx, 358])]
    a, b = sheet(0), sheet(-60)
    sh = arch.shifts(a, b, [], [])
    assert [s[:2] for s in sh] == [(-60, 0)], sh
    ch, *_ = arch.compare(arch.objects(a, 2000), arch.objects(b, 2000), sh)
    assert ch == [], ch


def test_arch_part_of_sheet_moved_without_grid_bubbles():
    from lpspec import arch
    grid = lambda name, x0: [(f"{name}{i}", [x0 + 40 * (i % 4), 100 + 50 * (i // 4), x0 + 20 + 40 * (i % 4), 108 + 50 * (i // 4)]) for i in range(12)]
    move = lambda items, dx, dy: [(t, [b[0] + dx, b[1] + dy, b[2] + dx, b[3] + dy]) for t, b in items]
    a, far = grid("P", 100), grid("Q", 900)
    (dx, dy, box), = arch.shifts(a + far, move(a, -58, 0) + far, [], [])
    assert (dx, dy) == (-58, 0) and box[2] < 300                       # hình kia đứng yên thì không bị kéo theo
    assert not arch.shifts(a + far, move(a[:3], 0, 9) + a[3:] + far, [], [])      # vài thẻ nhích đi không phải hình dời


def test_arch_mirrored_view_and_sheet_totals():
    """Hình lật gương không thành bỏ rồi thêm; chữ vắng ở một chỗ mà cả tờ không bớt thì không được nói là bỏ."""
    from lpspec import arch
    at = [(f"CW.A-{i}", 100 + 37 * i, 100 + 61 * (i * 3 % 7)) for i in range(12)]
    sheet = lambda f: arch.objects([(t, [f(x) - 15, y, f(x) + 15, y + 8]) for t, x, y in at], 2000)
    ch, _, mirrors = arch.compare(sheet(lambda x: x), sheet(lambda x: 1500 - x))
    assert ch == [] and len(mirrors) == 1 and abs(mirrors[0][0] - 1500) <= 12, (ch, mirrors)
    put = lambda *p: arch.objects([("RL.A-04", [x, y, x + 30, y + 8]) for x, y in p], 2000)
    lines = lambda a, b: arch.points(arch.compare(put(*a), put(*b))[0], [], 2000, 1400, 1, ({}, {}), "S")[0]
    one = lines([(100, 100), (900, 100)], [(100, 100), (900, 900)])
    assert not any("Bỏ:" in t or "Thêm:" in t for p in one for t in p["old_lines"] + p["new_lines"]) and {p["type"] for p in one} == {"sua"}, one
    two = lines([(100, 100), (900, 100)], [(100, 100)])
    assert two[0]["old_lines"] == ["Bỏ: RL.A-04 (cả tờ 2→1)"], two
    tag = lambda s, x: [("HÀNH LANG", [x, 88, x + 50, 96]), (f"(B8.0512) S={s} m²", [x, 100, x + 70, 108])]
    a, b = arch.objects(tag("366.14", 100) + tag("366.14", 900), 2000), arch.objects(tag("90.63", 100), 2000)
    assert [("90,63" in c["new"]) for c in arch.compare(a, b)[0]] == [True, True]      # phòng ghi hai nhãn, nay một nhãn: vẫn là phòng đó
    assert [o["val"] for o in arch.objects([("FCL", [10, 10, 24, 18]), ("+-2,300", [10, 19, 36, 27])], 900)] == ["FCL +-2,300"]


def test_arch_points_are_numbered_top_down_left_right():
    from lpspec import arch
    box = [(900, 100), (100, 110), (500, 900)]
    ch = [{"kind": "vach", "old": "", "new": f"CW.A-{i}", "box": [x, y, x + 30, y + 8], "box_old": [x, y, x + 30, y + 8], "has_old": False, "has_new": True} for i, (x, y) in enumerate(box)]
    pts, _ = arch.points(ch, [], 2000, 1400, 1, ({}, {}), "0151")
    assert [(p["id"], p["new_lines"][0]) for p in pts] == [("0151-01", "Thêm: CW.A-1"), ("0151-02", "Thêm: CW.A-0"), ("0151-03", "Thêm: CW.A-2")], pts


def test_arch_small_spots_that_are_only_strokes_or_moved_text_get_no_cloud():
    """Kiểm soát kiến trúc tập trung vào thay đổi thiết kế: chỗ nhỏ chỉ là nét vẽ lại hoặc chữ dời chỗ thì xếp sau, mang cờ quiet và không được khoanh;
    chỗ nhỏ có kích thước đổi thật vẫn đứng trước và đánh số n1. Hồ sơ đặt arch.quiet_small = false thì khoanh hết như trước."""
    from lpspec import arch
    net = lambda x, y: {"kind": "net", "way_old": (0, 0, 0), "way_new": (0, 22, 0), "bits": [], "hatch_old": 0.0, "hatch_new": 0.0, "box": [x, y, x + 4, y + 22],
                        "len_old": 0.0, "len_new": 22.0, "n": 1, "n_old": 0, "n_new": 1, "shift": (0.0, 0.0), "near": ""}
    dim = {"kind": "kich_thuoc", "old": "5600", "new": "6000", "box": [900, 700, 930, 708], "box_old": [900, 700, 930, 708], "has_old": True, "has_new": True}
    slid = {"kind": "cao_do", "old": "FFL +1.500", "new": "FFL +1.500", "box": [300, 900, 350, 908], "box_old": [200, 900, 250, 908], "has_old": True, "has_new": True, "shift": (0.0, 0.0), "move": 100}
    big, small = arch.points([dim, slid], [net(1500, 200)], 2000, 1400, 1, ({}, {}), "0151")
    assert not big and [(q["id"], q["quiet"], q["type"]) for q in small] == [("0151-n01", False, "sua"), ("0151-n02", True, "net"), ("0151-n03", True, "sua")], small
    assert small[0]["new_lines"] == ["Kích thước 6000"]
    keep = arch.quiet_small
    try:
        arch.quiet_small = lambda: False
        _, loud = arch.points([dim, slid], [net(1500, 200)], 2000, 1400, 1, ({}, {}), "0151")
        assert [q["quiet"] for q in loud] == [False, False, False] and [q["id"] for q in loud] == ["0151-n01", "0151-n02", "0151-n03"]
    finally:
        arch.quiet_small = keep


def test_text_store_failure_does_not_lose_the_sheet():
    import tempfile
    import pymupdf
    from lpspec import extract
    keep = extract.cache_dir
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / "a.pdf"
        doc = pymupdf.open()
        doc.new_page().insert_text((72, 72), "A-101")
        doc.save(f)
        doc.close()
        try:
            extract.cache_dir = lambda: Path(d) / "khong-co"          # kho không ghi được
            assert extract.read_pdf(f)["n_pages"] == 1
            extract.cache_dir = lambda: Path(d)
            assert extract.read_pdf(f)["pages"] == extract.read_pdf(f)["pages"] and not list(Path(d).glob("*.tmp"))
        finally:
            extract.cache_dir = keep


def test_arch_tables_keep_order_and_ids():
    from lpspec import dataset
    pt = lambda n, topic: {"id": f"0151-{n:02d}", "no": n, "topic": topic, "type": "sua", "loc": "", "box": [0, 0, 1, 1], "old_lines": ["a", ""], "new_lines": ["b", ""]}
    room = {"kind": "phong", "key": "B8.0101", "area": 12.5, "name": "KHO", "ffl": "", "st": "", "fin": "", "loc": ""}
    d = {"sheets": [{"key": "X-0151", "short": "0151", "points": [pt(1, 1), pt(2, 5)], "objects_old": [], "objects_new": [room, room]}],
         "doors": {"doors": [{"side": "new", "sheet": "1501", "code": "D1", "fire": "EI-60", "stc": "", "access": "", "loc": ""}]}, "checks": [{"sheet": "0151", "type": "Chữ bỏ dở", "text": "t"}]}
    t = {n: [] for n in dataset.TABLES}
    dataset._arch(t, d)
    assert [r["point_id"] for r in t["arch_points"]] == ["0151-01", "0151-02"] and t["arch_points"][0]["old_text"] == "a"
    for name in ("arch_points", "arch_doors", "arch_rooms", "arch_checks"):
        key, cols = dataset.TABLES[name][0][0], {c[0] for c in dataset.TABLES[name][2]}
        assert t[name] and len({r[key] for r in t[name]}) == len(t[name]) and all(set(r) <= cols for r in t[name])


def test_arch_short_room_tags_views_and_bilingual():
    from lpspec import arch
    old = arch.objects([("KHO", [100, 80, 120, 90]), ("STORAGE", [100, 90, 130, 98]), ("(B8.0103) S=43.87 m²", [90, 100, 150, 110]),
                        ("P. TỦ ĐIỆN", [400, 80, 440, 90]), ("(B8.0102) S=49.39 m²", [390, 92, 450, 102])], 900)
    new = arch.objects([("KHO", [100, 90, 120, 100]), ("PHÒNG TỐI", [400, 80, 440, 90])], 900)
    assert arch.bare_tags(old, new, []) == ["B8.0103"]                 # bỏ mã, còn tên: vẫn là phòng đó
    ch, *_ = arch.compare(old, new)
    assert [(c["old"][:8], c["new"]) for c in ch] == [("B8.0102 ", ""), ("", "PHÒNG TỐI")]
    vs = [("A", [100, 500, 200, 520]), ("B", [600, 505, 700, 525]), ("C", [560, 1000, 760, 1020])]
    assert [arch.view_of(vs, [x, y, x + 2, y + 2]) for x, y in ((300, 100), (650, 100), (300, 800), (650, 800), (650, 1200))] == ["A", "B", "", "C", ""]
    two = arch.objects([("TR1", [500, 101, 515, 109]), ("TR1", [100, 104.6, 115, 112.6])], 900)
    assert len([o for o in two if o["kind"] == "hoan_thien"]) == 2    # hai thẻ ở hai hình, không phải một dải
    note = lambda t, y: {"kind": "ghi_chu", "key": t, "val": t, "box": [0, y, 80, y + 10]}
    assert len(arch.bilingual([note("BỆ MÁY CAO 200mm", 0), note("MACHINE FOUNDATION 250MM HEIGHT", 14)])) == 1
    assert arch.bilingual([note("BỆ MÁY CAO 200mm", 0), note("MACHINE FOUNDATION 200MM HEIGHT", 14)]) == []


def test_arch_doors_and_dead_references():
    from lpspec import arch
    door = lambda c: {"kind": "cua", "key": c, "code": c, "sub": ["EI-30"], "loc": ""}
    ref = {"kind": "chi_tiet", "key": "1 / B8-0605", "sheet": "B8-0605"}
    S = [{"key": "ABC-B8-1501", "short": "1501", "title": "MẶT BẰNG ĐỊNH VỊ CỬA TẦNG 1", "status": "co_thay_doi", "objects_old": [door("D1")] * 2, "objects_new": [door("D1")] * 5},
         {"key": "ABC-B8-0151", "short": "0151", "title": "MẶT BẰNG TẦNG 1", "status": "co_thay_doi", "objects_old": [door("D1")] * 9, "objects_new": [ref, ref]},
         {"key": "ABC-B8-0605", "short": "0605", "title": "WC", "status": "bo", "objects_old": []}]
    q = arch.quantities(S)
    assert q["sheets"] == ["1501"] and [(r["old"], r["new"]) for r in q["rows"]] == [(2, 5)], q
    assert [(c["sheet"], c["type"]) for c in arch.checks(S)] == [("0151", "Tham chiếu gãy")]


def test_forced_pairs_win_over_every_rule():
    from lpspec import numbering as nb
    old, new = [_stub("P-105", {"A", "B"}), _stub("P-106", {"C", "D"})], [_stub("P-105", {"A", "B"}), _stub("P-106", {"C", "D"})]
    nb.assign(old, new, {})
    got = {((p["old"] or {}).get("rel"), (p["new"] or {}).get("rel")): p["matched_by"] for p in match.pair(old, new, words_of=lambda r: r["_w"], forced=[("P-105", "P-106")])["pairs"]}
    assert got.get(("P-105.pdf", "P-106.pdf")) == "chi_dinh" and ("P-106.pdf", "P-106.pdf") not in got and len(got) in (2, 3), got
    try:
        match.pair(old, new, words_of=lambda r: r["_w"], forced=[("P-105", "P-999")])
    except ValueError as exc:
        assert "P-999" in str(exc)
    else:
        raise AssertionError("số bản vẽ không có mà không báo")


def test_text_diff_order_does_not_change_between_runs():
    """Danh sách bỏ / thêm / sửa theo thứ tự đọc trên tờ, chạy lại không đổi (set của Python đổi thứ tự theo hạt băm)."""
    old = [item(f"MÃ {i}", 40 * (i % 7), 300 - 30 * (i // 7)) for i in range(35)]
    r = diff.diff_text(old, [item("GIỮ", 900, 900)])
    at = [(round(q["box"][1] / 12), q["box"][0]) for q in r["removed"]]
    assert len(at) == 35 and at == sorted(at), at[:5]


def test_pdf_text_is_searchable():
    """Arial dùng chung hình cho '-' và gạch mềm: PDF xuất ra phải tìm được mã 0151-01, chữ của bản vẽ gốc giữ nguyên."""
    import pymupdf
    from lpspec import fastpdf, markcloud
    if not markcloud._ARIAL.is_file():
        return
    d = pymupdf.open()
    w = pymupdf.TextWriter(d.new_page().rect)
    w.append((50, 50), "0151-01 · 14,09 m²; FFL", font=pymupdf.Font(fontfile=str(markcloud._ARIAL)))
    w.write_text(d[0])
    fastpdf.searchable(d)
    d = pymupdf.open(stream=d.tobytes(garbage=3, deflate=True))
    assert d[0].get_text().strip() == "0151-01 · 14,09 m²; FFL", ascii(d[0].get_text())


def test_fast_segments_same_with_and_without_native():
    """Lõi Rust và đường numpy đọc ra cùng các đoạn; nét trắng và nét ngắn bị bỏ ở cả hai."""
    import numpy as np
    import pymupdf
    from lpspec import fastpdf
    d = pymupdf.open()
    pg = d.new_page()
    for i in range(9):
        pg.draw_line((20 + 30 * i, 40), (90 + 30 * i, 40 + 11 * i), color=(0, 0, i / 20), width=.5)
    pg.draw_line((10, 500), (300, 500), color=(1, 1, 1))
    pg.draw_line((10, 600), (12, 600), color=(0, 0, 0))
    pg.draw_rect((100, 300, 260, 380), color=(0, 0, 0))
    pg = pymupdf.open(stream=d.tobytes())[0]
    a, b = (np.sort(np.round(v, 2).view([("", float)] * 4), axis=0).view(float).reshape(-1, 4) for v in (fastpdf.segments(pg, 6), fastpdf._from_drawings(pg, 6)))
    assert len(b) == 13 and a.shape == b.shape and np.abs(a - b).max() <= 0.02, (len(a), len(b))
    raw = bytes(range(256)) * 9000
    import zlib
    assert zlib.decompress(fastpdf.pack(raw)) == raw


def test_arch_moved_text_is_a_move_and_tag_names_the_thing():
    """Một thẻ đứng riêng dời đi là DỜI, không phải bỏ rồi thêm; nhãn cạnh mây phải nói đó là vật nào."""
    from lpspec import arch
    keep = [(f"CW.A-{i}", [100 + 90 * i, 700, 130 + 90 * i, 708]) for i in range(8)]
    a, b = arch.objects(keep + [("CT.B-07", [300, 300, 330, 308])], 2000), arch.objects(keep + [("CT.B-07", [390, 300, 420, 308])], 2000)
    ch, *_ = arch.compare(a, b)
    assert len(ch) == 1 and ch[0]["has_old"] and ch[0]["has_new"], ch
    assert arch._tag(["(đã bỏ)"], ["Bỏ: FFL +4.980"]) == "đã bỏ: FFL +4.980"
    assert arch._tag(["(chưa có)"], ["Thêm: D01a"]) == "chưa có: D01a"


# ---------------------------------------------------------------- đếm đầu phun và thiết bị

def test_heads_are_equal_circles_on_the_pipe():
    from lpspec import counts
    pipe = [(0, 100, 400, 100)]
    rings = [(x, 100, 7.0, "SPK") for x in (50, 100, 150, 200, 250)] + [(200, 103, 7.0, "SPK"), (300, 160, 7.0, "SPK")]      # một cái vẽ rời ống vẫn tính
    rings += [(100.3, 100.2, 7.0, "SPK"), (60, 100, 12.0, "GRID"), (90, 300, 12.0, "GRID"), (120, 300, 12.0, "GRID")]         # viền vẽ lặp; bóng trục khác cỡ, rời ống
    got = counts.heads(rings, [(50, 100, 7.0, "SPK"), (100, 100, 2.0, "SPK"), (150, 100, 7.0, "KHAC")], pipe)
    assert [h[:2] for h in got] == [(50, 100), (100, 100), (150, 100), (200, 100), (200, 103), (250, 100), (300, 160)] and [h[2] for h in got] == [True] + [False] * 6
    assert counts.heads([(x, 300, 7.0, "SPK") for x in range(0, 200, 20)], [], pipe) == []                                       # vòng không nằm trên ống
    assert counts.heads(rings[:3], [], pipe) == []                                                                              # quá ít để gọi là đầu phun


def test_tagged_equipment_counts_once_across_sheets_and_symbols_add_up():
    from lpspec import counts

    def eq(tag, pre, fam, ref=False):
        return {"tag": tag, "prefix": pre, "family": fam, "x": 1.0, "y": 2.0, "ref": ref}

    eqs = [eq("DB-H-23/P7", "DB", "Tủ điện"), eq("DB-H-23/P8", "DB", "Tủ điện"), eq("FCU-5-1A,1B", "FCU", "FCU"), eq("FCU-9-1", "FCU", "FCU", ref=True)]
    a = {"key": "M1", "side": "new", "dem": counts.of_sheet([(1, 1, True), (2, 2, True), (3, 3, False)], eqs)}
    b = {"key": "M2", "side": "new", "dem": counts.of_sheet([(1, 1, True)], [eq("DB-H-23", "DB", "Tủ điện"), eq("DB-H-24", "DB", "Tủ điện")])}
    c = {"key": "M1", "side": "old", "dem": counts.of_sheet([], [eq("DB-H-23", "DB", "Tủ điện")])}
    got = {r["name"]: (r["old"], r["new"], r["paired_old"], r["paired_new"]) for r in counts.totals([a, b, c])}
    assert got == {"Đầu phun, ký hiệu tô đặc": (0, 3, 0, 2), "Đầu phun, ký hiệu rỗng": (0, 1, 0, 1), "Tủ điện · DB": (1, 2, 1, 1), "FCU · FCU": (0, 2, 0, 2)}
    rows = counts.boq_rows([a, b, c], "new", {"M1": {"levels": "5"}, "M2": {"levels": "6"}}, 7)
    assert sum(r["quantity"] for r in rows) == 3 + 1 + 2 + 2 and [r["rowIndex"] for r in rows] == list(range(7, 7 + len(rows)))
    assert [r["codeMain"] for r in rows if r["typeOfItem"] == "ELECTRICAL EQUIPMENT"] == ["DB-H-23", "DB-H-24"] and {r["typeOfItem"] for r in rows} <= set(counts.MENU)


def test_labels_standing_alone_are_counted_by_rule():
    from lpspec import counts, equipment
    rules = equipment.load_profile()["quantity"]["count_labels"]

    def it(t, x, y):
        return (t, x, y, x + 10, y + 5, 0)

    items = [it("FD", 0, 0), it("FD", 1, 1), it("FD", 100, 0), it("VCD", 50, 0), it("VAN FD ĐẶT TẠI SÀN", 9, 90), it("FD", 990, 0), it("500x250 STAIR PRESSURISATION GRILLE", 200, 50)]
    got = {i["name"]: (i["sheet"], len(i["pts"])) for i in counts.labels_of(items, rules, "HVAC", 900)}
    assert got == {"Van chặn lửa FD": ("DUCT ACCESSORY", 2), "Van gió chỉnh tay VCD": ("DUCT ACCESSORY", 1), "Miệng gió có ghi cỡ và tên": ("AIR TERMINAL", 1)}
    assert counts.labels_of(items, rules, "Chữa cháy", 900) == []                                     # FD ở bộ môn khác không phải van chặn lửa
    riser = counts.labels_of([it("WP-H.01", 0, 0), it("WP-H.01", 300, 0), it("WP-H.02", 60, 0), it("SP-H.01", 90, 0)], rules, "Cấp thoát nước")
    assert {i["name"]: counts.value_of(i) for i in riser} == {"Ống đứng · WP": {"WP-H.01": 1, "WP-H.02": 1}, "Ống đứng · SP": {"SP-H.01": 1}}
    m = [{"key": "P1", "side": "new", "dem": riser}, {"key": "P2", "side": "new", "dem": riser}]
    assert {r["name"]: r["new"] for r in counts.totals(m)} == {"Ống đứng · WP": 2, "Ống đứng · SP": 1} and counts.boq_rows(m, "new", {}, 1) == []


def test_electrical_lanes_pick_sheets_by_group_and_merge_legends():
    """Tuyến điện nhẹ (loa, camera, báo cháy) có nhóm tờ và bảng ký hiệu riêng; tuyến mất bảng ký hiệu thì không nhận tờ nào."""
    from lpspec import electrical as el, electrical_job as ej, equipment
    cfg = equipment.load_profile()["electrical"]
    lanes = ej.lanes_of(cfg)
    assert [c["group"] for c in lanes] == ["Điện", "ELV"] and lanes[1]["layers"]["wire"] == cfg["layers"]["wire"] and lanes[0] is cfg
    pair = lambda key, group: {"key": key, "group": group}
    assert ej.lane_of(pair("E-10105-ZNA", "Điện"), lanes, [0, 1]) == 0 and ej.lane_of(pair("E-10305-ZNA", "ELV"), lanes, [0, 1]) == 1
    assert ej.lane_of(pair("E-10305-ZNA", "ELV"), lanes, [0]) is None and ej.lane_of(pair("E-10601-ZNA", "Điện"), lanes, [0, 1]) is None
    leg = lambda sheet, ids: {s: {"sheet": sheet, "borrowed": False, "rows": [{"id": i} for i in ids]} for s in ("new", "old")}
    got = ej.merge_legends([leg("E-003", ["a", "b"]), leg("E-006", ["b", "c"])], [0, 1])["new"]
    assert got["sheet"] == "E-003 + E-006" and [r["id"] for r in got["rows"]] == ["a", "b", "c"]
    kind = lambda text: el._kind(text, cfg)
    assert [kind(t) for t in ("100V, 6W CEILING MOUNTED SPEAKER", "DOME CAMERA,IP, IR", "DATA OUTLET RJ45", "TELEPHONE SOCKET OUTLET RJ11", "SMOKE DETECTOR", "MANUAL CALL POINT", "CARD READER",
                              "PUBLIC ADDRESS SPEAKER WIRING", "13A SWITCHED SOCKET OUTLET", "MOTION SENSOR", "DOWNLIGHT")] == \
        ["loa", "camera", "ổ mạng điện thoại", "ổ mạng điện thoại", "đầu báo", "nút báo cháy", "đầu đọc thẻ", "dây", "ổ cắm", "cảm biến", "đèn"]
    cad = cfg["cad"]                                                                                          # mọi loại thiết bị phải có lớp chuẩn, lớp chuẩn phải có màu và bề dày
    assert set(ej.SHEET_OF) | {k[0] for k in cfg["kind"] if k[0] != "dây"} <= set(cad["kind"]) and set(cad["kind"].values()) | {cad["route"], cad["text"]} <= set(cad["layers"])
    assert all(n.startswith("NTC-") and 1 <= c <= 255 and w > 0 for n, (c, w) in cad["layers"].items())
    assert set(ej.SHEET_OF.values()) <= set(ej.MENU) and all("," not in k for k in ej.SHEET_OF)                # tên loại thành tên lớp DXF: không được có dấu phẩy


def test_cad_sheet_fit_keeps_design_scale_then_grows_paper_then_drops_scale_and_obeys_the_person():
    """Chốt khổ và tỉ lệ: giữ của thiết kế; không lọt thì tăng khổ; hết khổ mới hạ tỉ lệ. Người ép khổ hay tỉ lệ thì theo người, không lọt chỉ cảnh báo."""
    from lpspec import cad_shopdrawing_sheet as cs
    std = cs.standard()
    assert [cs.paper_of(841, 594, std), cs.paper_of(594, 841, std), cs.paper_of(420.5, 297, std), cs.paper_of(900, 600, std)] == ["A1", "A1", "A3", "A0"]
    assert cs.drawing_area("A1", std) == (20, 20, 701, 574) and cs.view_box("A1", std) == (25, 43, 696, 569)        # lề đóng tập 20, lề 20, khung tên 120, dải tiêu đề 18
    page = (841, 594)
    small = cs.fit(page, 100, (0, 0, 50000, 30000), std)
    assert (small["paper"], small["scale"], small["fits"], small["notes"]) == ("A1", 100, True, [])
    wide = cs.fit(page, 100, (0, 0, 70000, 40000), std)                                                            # cần 700 mm, A1 chỉ có 671 mm: tăng khổ, giữ tỉ lệ
    assert (wide["paper"], wide["scale"], wide["fits"]) == ("A0", 100, True) and "tăng khổ A1 lên A0" in wide["notes"][0]
    huge = cs.fit(page, 100, (0, 0, 150000, 60000), std)                                                           # A0 có 994 mm: 1:150 cần 1000 mm vẫn không lọt, 1:200 mới lọt
    assert (huge["paper"], huge["scale"], huge["fits"]) == ("A0", 200, True) and any("hạ tỉ lệ 1:100 xuống 1:200" in n for n in huge["notes"])
    forced = cs.fit(page, 100, (0, 0, 70000, 40000), std, paper="A3", force_scale=50)                              # người ép: không tự đổi, báo không lọt
    assert (forced["paper"], forced["scale"], forced["fits"]) == ("A3", 50, False) and any("không lọt" in n for n in forced["notes"])
    assert cs.fit(page, 100, (0, 0, 50000, 30000), std, force_scale=200)["notes"] == ["tỉ lệ 1:200 do người đặt, thiết kế là 1:100"]
    only_paper = cs.fit(page, 100, (0, 0, 70000, 40000), std, paper="A1")                                          # ép khổ, không ép tỉ lệ: hạ tỉ lệ cho lọt khổ đó
    assert (only_paper["paper"], only_paper["scale"], only_paper["fits"]) == ("A1", 150, True)
    assert any("ngoài dãy" in n for n in cs.fit(page, 120, None, std, paper="A0")["notes"]) and any("không khuyến khích" in n for n in cs.fit(page, 500, None, std, paper="A0")["notes"])
    try:
        cs.fit(page, 0, None, std)
        raise AssertionError("tờ chưa có tỉ lệ mà vẫn chốt được layout")
    except ValueError:
        pass


def test_cad_sheet_layout_follows_the_contractor_template_and_every_part_can_be_customised():
    """Layout khổ ngang: trang in, khung tên, khung nhìn khoá đúng tỉ lệ, chữ hẹp 0,85. Khung tên, tên layout, ô chữ đổi được qua quy định."""
    import tempfile

    import ezdxf

    from lpspec import cad_shopdrawing_sheet as cs
    std = cs.standard()
    title = "Mặt bằng chiếu sáng tầng 22 - khối văn phòng / Level 22 lighting layout - office area"
    with tempfile.TemporaryDirectory() as tmp:
        doc = cs.new_document(std)
        assert {"NTC-E-LIGHTING", "NTC-ANNO-DIM", "NTC-EXREF"} <= {la.dxf.name for la in doc.layers} and "M_NTC_GRID HEAD_A3-A2-A1" in doc.blocks   # bộ mẫu rút gọn đi kèm skill
        doc.modelspace().add_lwpolyline([(1000, 1000), (51000, 31000)], dxfattribs=cs.layer(doc, "NTC-E-LIGHTING"))
        plan = cs.fit((841, 594), 100, (1000, 1000, 51000, 31000), std)
        cs.add_layout(doc, plan, {"no": "E-10105", "title": title, "notes": ["Ghi chú một", "Ghi chú hai"], "title_block": {"project": "Dự án thử", "NGUOI_VE": "an"}}, std)
        path = Path(tmp) / "to.dxf"
        doc.saveas(path)
        back = cs.read_back(path)
        lay = back["layouts"][0]
        assert len(back["layouts"]) == 1 and (lay["name"], lay["paper_mm"], lay["device"], lay["style_sheet"]) == ("A1_NGANG", [841.0, 594.0], "DWG To PDF.pc3", std["plot"]["style_sheet"])
        assert lay["media"] == "ISO_full_bleed_A1_(841.00_x_594.00_MM)" and lay["plot_scale"] == [1.0, 1.0]
        assert lay["viewports"] == [{"scale": 100.0, "size_mm": [671.0, 526.0], "layer": "Defpoints", "locked": True, "view_center": [26000.0, 16000.0], "frozen": []}]
        f = lay["fields"]
        assert (f["SO_HIEU"], f["TY_LE"], f["KHO_GIAY"], f["LOAI_BAN_VE"], f["DU_AN_1"], f["NGUOI_VE"], f["SCALE"]) == ("E-10105", "1:100", "A1", "SHOP DRAWING", "DỰ ÁN THỬ", "AN", "TỶ LỆ / SCALE 1:100")
        assert " ".join(v for k, v in sorted(f.items()) if k.startswith("TEN_BAN_VE_") and v) == title.upper() == f["NAME_DRAWING"]            # bẻ dòng không làm mất chữ
        assert back["own_color"] == 0 and back["layers"] == {"NTC-E-LIGHTING": 1} and lay["blocks"] == ["NTC_KHUNG_TEN_A1", "M_NTC_MAIN TITLE_A3-A2-A1"]
        again = ezdxf.readfile(path)
        texts = [e for e in again.layouts.get("A1_NGANG") if e.dxftype() == "TEXT"] + [a for e in again.layouts.get("A1_NGANG") if e.dxftype() == "INSERT" for a in e.attribs]
        texts += [e for e in again.blocks.get("NTC_KHUNG_TEN_A1") if e.dxftype() in ("TEXT", "ATTDEF")]
        assert len(texts) > 40 and {round(e.dxf.get("width", 1.0), 2) for e in texts} == {0.85}                    # thiếu hệ số này AutoCAD vẽ chữ rộng 1,0 và tên bản vẽ tràn ô
        assert {e.dxf.style for e in texts} <= {"NTC_2.0mm_A3-A2-A1", "NTC_3.0mm_Tiêu đề", "NTC_4.0mm_Tiêu đề", "NTC_2.0mm_Tiêu đề"} and again.header["$DIMSTYLE"] == "NTC_DIM_DOT_A3-A2-A1"

        long = " ".join(["tên bản vẽ rất dài"] * 12)                                                               # không đủ ba dòng ở cỡ lớn: hạ cỡ chữ, vẫn đủ chữ
        parts, h = cs.fit_lines(long.upper(), 117.6, "A1", "large", 3, std)
        assert h < cs.text_height("A1", "large", std) and " ".join(p for p in parts if p) == long.upper()

        mine = cs.standard({"layout_name": "{no}_{scale}", "title_block_name": "KT_RIENG_{paper}", "plot": {"style_sheet": "monochrome.ctb"}, "title_room_mm": 30,
                            "title_block_rows": [{"share": 1, "cells": [{"tag": "SO_HIEU", "label": "SỐ"}, {"tag": "MA_HOP_DONG", "label": "HỢP ĐỒNG"}]}]})
        doc = cs.new_document(mine)
        cs.add_layout(doc, cs.fit((420, 297), 50, None, mine), {"no": "SD-01", "title": "x", "title_block": {"MA_HOP_DONG": "hd-07"}}, mine)
        doc.saveas(path)
        lay = cs.read_back(path)["layouts"][0]
        assert (lay["name"], lay["style_sheet"], lay["blocks"][0]) == ("SD-01_50", "monochrome.ctb", "KT_RIENG_A3") and lay["viewports"][0]["size_mm"] == [320.0, 237.0]
        assert {k: v for k, v in lay["fields"].items() if k not in ("NAME_DRAWING", "01", "SCALE", "DRAW")} == {"SO_HIEU": "SD-01", "MA_HOP_DONG": "HD-07"}


def test_cad_sheet_bundle_is_complete_and_a_missing_template_still_builds():
    """Bộ mẫu đi kèm skill phải đủ lớp, kiểu chữ, kiểu kích thước, khối mà quy định gọi tên, kèm bảng nét in. Máy mất tệp mẫu thì vẫn dựng được bản shop."""
    import tempfile

    from lpspec import cad_shopdrawing_sheet as cs, doctor
    status = cs.bundle_status()
    assert status["ok"] and status["template_missing"] == [] and status["style_sheet_bundled"] and Path(status["template"]).name == "ntc-mau.dxf", status
    assert cs.bundled_style_sheet().name == cs.standard()["plot"]["style_sheet"]
    text = cs.template_path().read_text(encoding="utf-8", errors="ignore")
    assert not any(word in text for word in ("khung ten", "XR-ME", "$0$"))                                        # không mang lớp, khối của dự án cũ nằm trong tệp mẫu gốc
    assert next(ok for name, ok, must, _ in doctor.checks() if name == "bộ mẫu CAD của nhà thầu")
    broken = cs.standard({"main_title": {"A3-A2-A1": "KHOI-KHONG-CO"}})                                            # quy định gọi một khối mà mẫu không có: phải báo thiếu
    assert cs.bundle_status(broken)["template_missing"] == ["khối KHOI-KHONG-CO"] and not cs.bundle_status(broken)["ok"]
    lost = cs.standard({"template": "cad/khong-co.dxf"})
    assert cs.template_path(lost) is None and not cs.bundle_status(lost)["ok"]
    with tempfile.TemporaryDirectory() as tmp:
        doc = cs.new_document(lost)
        doc.modelspace().add_lwpolyline([(0, 0), (20000, 10000)], dxfattribs=cs.layer(doc, "NTC-E-LIGHTING", 41))
        cs.add_layout(doc, cs.fit((841, 594), 100, (0, 0, 20000, 10000), lost), {"no": "E-1", "title": "Mặt bằng"}, lost)
        doc.saveas(Path(tmp) / "a.dxf")
        lay = cs.read_back(Path(tmp) / "a.dxf")["layouts"][0]
        assert (lay["name"], lay["viewports"][0]["scale"], lay["fields"]["SO_HIEU"], lay["blocks"]) == ("A1_NGANG", 100.0, "E-1", ["NTC_KHUNG_TEN_A1"])   # không có khối tiêu đề của mẫu: viết chữ thay


def test_cad_sheet_title_block_text_stays_inside_its_cell_on_every_paper():
    """Khung tên ở mọi khổ: nhãn và giá trị không cắt qua nét đứng của ô. Ô ký của ban quản lý dự án khổ A4 chỉ rộng 13 mm: nhãn xuống hai dòng và tự hạ cỡ chữ."""
    from lpspec import cad_shopdrawing_sheet as cs
    std = cs.standard()
    head = {"no": "SD-E-10105-ZNA", "title": "Mặt bằng chiếu sáng tầng 22 - khối văn phòng / Level 22 lighting layout - office area", "date": "24/12/2026", "rev": "02",
            "title_block": {"project": "Toà nhà văn phòng mẫu", "client": "Chủ đầu tư mẫu", "contractor": "Nhà thầu cơ điện", "prepared": "N.V.A", "reviewed": "T.T.B", "approved": "L.V.C"}}
    for paper in cs.ORDER:
        doc = cs.new_document(std)
        w, h = std["paper"][paper][:2]
        cs.add_layout(doc, cs.fit((w, h), 100, None, std), head, std)
        assert cs.title_block_overflow(doc) == [], (paper, cs.title_block_overflow(doc))
        labels = [e.dxf.text for e in doc.blocks.get(f"NTC_KHUNG_TEN_{paper}") if e.dxftype() == "TEXT"]
        assert labels[0] == "CHỦ ĐẦU TƯ:" and labels.count("BAN QLDA:") == 3 and "TRƯỞNG BP MEP" in labels and labels[-1] == "KÝ HIỆU BẢN VẼ", (paper, labels)   # xếp hàng như khung tên của bộ shop mẫu; nhãn có dấu | luôn xuống dòng
    doc = cs.new_document(std)                                                                                    # phép đo phải bắt được chữ tràn thật
    cs.add_layout(doc, cs.fit((420, 297), 100, None, std), {**head, "title_block": {"prepared": "Nguyễn Văn An và cộng sự phòng kỹ thuật cơ điện công trường"}}, std)
    over = cs.title_block_overflow(doc)
    assert len(over) == 1 and over[0]["text"].startswith("NGUYỄN VĂN AN") and over[0]["over_mm"] > 20, over


def test_cad_sheet_title_block_follows_the_sample_and_keeps_scale_paper_revision_as_hidden_attributes():
    """Khung tên xếp như bộ shop mẫu không có ô tỉ lệ, khổ, lần sửa: ba giá trị đó vẫn nằm trong khối dưới dạng thẻ ẩn để máy đọc lại. Giá trị canh giữa nằm giữa cột khung tên."""
    from lpspec import cad_shopdrawing_sheet as cs
    std = cs.standard()
    doc = cs.new_document(std)
    head = {"no": "E-1-06", "title": "Mặt bằng ống", "rev": "03", "title_block": {"project": "Dự án thử", "building": "Khối A", "package": "Cơ điện"}}
    psp = cs.add_layout(doc, cs.fit((420, 297), 50, None, std), head, std)
    ref = next(e for e in psp if e.dxftype() == "INSERT" and e.dxf.name == "NTC_KHUNG_TEN_A3")
    att = {a.dxf.tag: a for a in ref.attribs}
    assert {t: att[t].dxf.text for t in ("TY_LE", "KHO_GIAY", "REV", "LOAI_BAN_VE")} == {"TY_LE": "1:50", "KHO_GIAY": "A3", "REV": "03", "LOAI_BAN_VE": "SHOP DRAWING"}
    assert all(att[t].is_invisible for t in ("TY_LE", "KHO_GIAY", "REV", "LOAI_BAN_VE", "TU_VAN")) and not att["SO_HIEU"].is_invisible and not att["DU_AN_1"].is_invisible
    assert (att["CONG_TRINH_1"].dxf.text, att["HANG_MUC_1"].dxf.text, att["DU_AN_1"].dxf.text) == ("KHỐI A", "CƠ ĐIỆN", "DỰ ÁN THỬ")
    w, _, _, margin, strip = std["paper"]["A3"]
    assert att["DU_AN_1"].dxf.halign == 1 and abs(att["DU_AN_1"].dxf.align_point[0] - (w - margin - strip / 2)) < .01, att["DU_AN_1"].dxf.align_point
    assert cs.keyplan_cell("A3", std) is None                                                                     # mẫu đặt key plan ở góc phải trên vùng vẽ, không nằm trong khung tên
    assert cs.title_block_overflow(doc) == []


def test_cad_sheet_saves_a_model_view_that_shows_the_drawing():
    """Tệp lưu ra phải mở thấy hình: khung nhìn Model ôm bao hình dù bản vẽ nằm xa gốc toạ độ (tệp mới của ezdxf lưu khung nhìn tâm (0; 0) cao 1000)."""
    import tempfile
    import ezdxf
    from lpspec import cad_shopdrawing_sheet as cs
    doc = ezdxf.new("R2018")
    assert cs.fit_model_view(doc) is None                                                                         # Model rỗng: không đổi gì
    assert tuple(doc.viewports.get_config("*Active")[0].dxf.center)[:2] == (0, 0)
    doc.modelspace().add_lwpolyline([(30000, 12000), (68000, 12000), (68000, 46000), (30000, 46000)], close=True)
    with tempfile.TemporaryDirectory() as tmp:
        cs.save(doc, Path(tmp) / "xa-goc.dxf", dwg=False)
        back = ezdxf.readfile(Path(tmp) / "xa-goc.dxf")
    view = back.viewports.get_config("*Active")[0]
    cx, cy, high = view.dxf.center[0], view.dxf.center[1], view.dxf.height
    assert (round(cx), round(cy)) == (49000, 29000) and 34000 <= high <= 34000 * 1.2, (cx, cy, high)
    half = high * view.dxf.aspect_ratio / 2
    assert cx - half <= 30000 and cx + half >= 68000, (cx, half)                                                  # cả bề ngang lọt trong khung nhìn


def test_cad_sheet_takes_the_project_title_block_from_a_dxf_file():
    """Khung tên riêng của dự án: khối trong một tệp DXF, thẻ của nó được điền theo bảng đổi tên, vùng vẽ theo khai báo."""
    import tempfile

    import ezdxf

    from lpspec import cad_shopdrawing_sheet as cs
    with tempfile.TemporaryDirectory() as tmp:
        src = ezdxf.new("R2018")
        blk = src.blocks.new("KT-DU-AN")
        blk.add_lwpolyline([(0, 0), (420, 0), (420, 297), (0, 297)], close=True)
        blk.add_attdef("TITLE", (300, 30), dxfattribs={"height": 3})
        blk.add_attdef("DWG_NO", (300, 12), dxfattribs={"height": 3})
        src.saveas(Path(tmp) / "khung.dxf")
        std = cs.standard({"custom_title_block": {"A3": {"file": str(Path(tmp) / "khung.dxf"), "block": "KT-DU-AN", "area": [10, 10, 290, 287], "attrs": {"TEN_BAN_VE": "TITLE", "SO_HIEU": "DWG_NO"}}}})
        assert cs.drawing_area("A3", std) == (10, 10, 290, 287) and cs.drawing_area("A1", std) == (20, 20, 701, 574)
        doc = cs.new_document(std)
        cs.add_layout(doc, cs.fit((420, 297), 100, None, std, paper="A3"), {"no": "SD-02", "title": "Mặt bằng"}, std)
        doc.saveas(Path(tmp) / "to.dxf")
        lay = cs.read_back(Path(tmp) / "to.dxf")["layouts"][0]
        assert lay["blocks"][0] == "KT-DU-AN" and (lay["fields"]["TITLE"], lay["fields"]["DWG_NO"]) == ("MẶT BẰNG", "SD-02") and lay["viewports"][0]["size_mm"] == [270.0, 249.0]
        missing = cs.standard({"custom_title_block": {"A3": {"file": str(Path(tmp) / "khong-co.dxf"), "block": "KT", "attrs": {}}}})
        try:
            cs.title_block(cs.new_document(missing), "A3", missing)
            raise AssertionError("thiếu tệp khung tên riêng mà không báo")
        except FileNotFoundError:
            pass


def test_cad_sheet_settings_merge_default_sheet_and_side_and_refuse_bad_values():
    """Thiết lập của hồ sơ: default, rồi tờ, rồi tờ@bộ. Khổ lạ, tỉ lệ âm, mục lạ thì từ chối và không ghi tệp."""
    import tempfile

    from lpspec import cad_shopdrawing_sheet as cs
    with tempfile.TemporaryDirectory() as tmp:
        job = Path(tmp)
        assert cs.settings(job) == {"default": {}, "sheets": {}}
        data = {"default": {"title_block": {"project": "A", "client": "B"}, "scale": 100},
                "sheets": {"E-1": {"paper": "A0", "title_block": {"client": "C"}}, "E-1@old": {"scale": 200, "rev": "01"}}}
        assert cs.save_settings(job, data) == data == cs.settings(job)
        assert cs.sheet_options(data, "E-2", "new") == {"title_block": {"project": "A", "client": "B"}, "scale": 100}
        assert cs.sheet_options(data, "E-1", "new") == {"title_block": {"project": "A", "client": "C"}, "scale": 100, "paper": "A0"}
        assert cs.sheet_options(data, "E-1", "old") == {"title_block": {"project": "A", "client": "C"}, "scale": 200, "paper": "A0", "rev": "01"}
        for bad in ({"default": {"paper": "B1"}}, {"sheets": {"E-1": {"scale": -5}}}, {"sheets": {"E-1": {"mau": "do"}}}, {"khac": {}}, {"sheets": {"E-1": {"notes": "một dòng"}}}):
            try:
                cs.save_settings(job, bad)
                raise AssertionError(f"thiết lập sai mà vẫn ghi: {bad}")
            except ValueError:
                pass
        assert cs.settings(job) == data                                                                            # thiết lập sai không đè lên tệp đang có


def test_electrical_shop_set_has_every_sheet_of_the_sample_sets_and_one_model_with_frozen_layers():
    """Bộ shop điện của một tờ: bìa, danh mục, ký hiệu, bảng mạch, bố trí thiết bị, rồi mỗi hệ một tờ phân line và một tờ ống + kéo dây.
    Một Model cho mọi tờ (`model_layout: shared`, ghi rõ vì tokens.json mặc định frames từ DI-32), mỗi tờ ẩn lớp của hệ khác. Chuỗi kích thước dọc tuyến ống bám trục, nhãn dây theo
    số mạch của tủ, chấm hộp nối, nền, lưới trục, bảng chú thích."""
    import tempfile

    import ezdxf

    from lpspec import cad_shopdrawing_sheet as cs, electrical_shop as es, electrical_view as ev
    from lpspec.engines import PT_MM
    box = lambda x, y: [[(x, y), (x + 10, y), (x + 10, y + 10), (x, y + 10), (x, y)]]
    s = {"scale": 100, "wires": [{"pts": [(400, 400), (500, 400)]}, {"pts": [(900, 900), (950, 900)]}],
         "shop": [{"pts": [(400, 400), (500, 400), (500, 404)], "new": False, "circuit": "M1"}, {"pts": [(500, 400), (600, 420)], "new": True, "circuit": "M1"},
                  {"pts": [(700, 600), (760, 600)], "new": False, "circuit": "M2"}],
         "homes": [], "devices": [{"g": "a", "polys": box(400, 395)}, {"g": "a", "polys": box(500, 395)}, {"g": "b", "polys": box(700, 595)}, {"g": "c", "polys": box(600, 415)}],
         "circuits": [{"id": "M1", "devices": [0, 1], "wires": [0], "panels": ["DB-H-23/L8"]}, {"id": "M2", "devices": [2], "wires": [], "panels": []}]}
    items = {"a": {"kind": "đèn", "name": "Đèn LED"}, "b": {"kind": "loa", "name": "Loa trần"}, "c": {"kind": "", "name": ""}}
    shop = es.shop_cfg()
    assert es.line_code(s["circuits"][0]) == "L8" and es.line_code(s["circuits"][1]) == "M2"                       # mạch chưa có tủ thì dùng mã mạch của tờ
    assert es.circuit_groups(s, items, shop) == {"M1": "LIGHTING", "M2": "ELV"}
    nen = [[(100, 100), (1500, 100), (1500, 1200)], [(300, 300), (320, 300)]]
    axes = ({"A": ((400, 200), (400, 1300))}, {"1": ((200, 600), (1600, 600))})
    with tempfile.TemporaryDirectory() as tmp:
        info = ev._dxf(Path(tmp) / "a.dxf", s, items, (2384, 1684), {"no": "E-1", "title": "Mặt bằng chiếu sáng tầng 5 / Level 5 lighting"}, {"shop": {"model_layout": "shared"}}, nen, axes)
        assert [(r["layout"], r["kind"]) for r in info["layouts"]] == [("BIA", "cover"), ("01", "list"), ("02", "legend"), ("03", "circuits"), ("04", "devices"), ("05", "line"), ("06", "conduit"), ("07", "line"), ("08", "conduit")]
        assert (info["paper"], info["scale"], info["layout"], info["groups"], info["n_parts"]) == ("A1", 100, "04", ["LIGHTING", "ELV"], 0)   # phần vẽ nhỏ: không chia phần
        assert info["layouts"][5]["title"] == "MẶT BẰNG PHÂN LINE CHIẾU SÁNG - Mặt bằng chiếu sáng tầng 5" and info["layouts"][8]["no"] == "E-1-08"
        assert info["counts"] == {"background": 2, "axes": 2, "numbers": 3, "dots": 4, "labels": 2, "homes": 0, "grid_dims": 0, "heights": 0, "wall_faces": 0, "sleeves": 0, "drops": 0} and info["dims"] == {"LIGHTING": 1, "ELV": 1}, info
        assert info["runs"]["LIGHTING"] == {"n": 2, "oblique": 0, "tied": 1, "offsets": 0, "merged": 0} and info["runs"]["ELV"]["tied"] == 0   # tuyến chiếu sáng bắt đầu ngay trên trục A; tuyến điện nhẹ cách trục hơn tầm nối
        assert (info["circuit_rows"], info["circuit_total"]) == (2, 2) and info["conduit_m_design"] == 0.0 and info["conduit_m"] == 5.8   # dữ liệu thử không có số mét ống của mạch; mét theo tuyến ĐÃ VẼ (DI-41): (100 + 4 + 60) pt ở 1:100
        assert info["routing"]["on"] and info["routing"]["skipped"] == "không đọc được mặt tường" and info["routing"]["after"] == info["routing"]["before"]   # không mặt tường: giữ tuyến như dữ liệu bốc
        doc = ezdxf.readfile(Path(tmp) / "a.dxf")
        msp, on = doc.modelspace(), lambda name, kind=None: [e for e in doc.modelspace() if e.dxf.layer == name and (not kind or e.dxftype() == kind)]
        assert len(on("NTC-E-WIRE-LIGHTING")) == 1 and len(on("LP-E-DAY-GOC")) == 1 and len(on("LP-E-DE-XUAT-NOI")) == 1          # dây ngoài mạch và đoạn đề xuất nằm lớp riêng
        assert len(on("NTC-E-CONDUIT-LIGHTING", "LWPOLYLINE")) == 1 + 2 and len(on("NTC-E-CONDUIT-ELV", "LWPOLYLINE")) == 1 + 2   # một tuyến và hai chấm hộp nối
        assert sorted(e.dxf.text for e in on("NTC-ANNO-CIRCUIT-LIGHTING")) == ["L8", "L8"] and [e.dxf.text for e in on("NTC-ANNO-TEXT-LIGHTING")] == ["(L8+N+E)"]
        assert [e.dxf.text for e in on("NTC-ANNO-TEXT-ELV")] == ["(M2)"] and len(on("NTC-ANNO-DIM-LIGHTING", "DIMENSION")) == 1  # đoạn 4 pt (141 mm) ngắn hơn ngưỡng: không ghi kích thước
        dim = on("NTC-ANNO-DIM-LIGHTING", "DIMENSION")[0]
        assert round(dim.get_measurement()) == round(100 * PT_MM * 100) and doc.dimstyles.get(dim.dxf.dimstyle).dxf.dimscale == 100 and doc.styles.get("NTC_DIM_TEXT").dxf.height == 0
        text = on("NTC-ANNO-TEXT-LIGHTING")[0]
        assert (text.dxf.height, text.dxf.width, text.dxf.style) == (200.0, 0.85, "NTC_2.0mm_A3-A2-A1")
        assert [i.dxf.name for i in msp if i.dxftype() == "INSERT"].count("NEN-KIEN-TRUC") == 1 and len(doc.blocks.get("NEN-KIEN-TRUC")) == 2
        assert len(on("NTC-ANNO-GRID", "LINE")) == 2 and sorted(a.dxf.text for i in on("NTC-ANNO-GRID HEAD", "INSERT") for a in i.attribs) == ["1", "1", "A", "A"]
        back = cs.read_back(Path(tmp) / "a.dxf")
        views = {l["name"]: max(l["viewports"], key=lambda v: v["size_mm"][0]) for l in back["layouts"] if l["viewports"]}
        assert set(views) == {"04", "05", "06", "07", "08"} and all(v["scale"] == 100.0 and v["locked"] for v in views.values())
        assert "NTC-E-CONDUIT-LIGHTING" in views["04"]["frozen"] and "NTC-E-WIRE-LIGHTING" in views["04"]["frozen"]              # tờ thiết bị: ẩn dây và ống
        assert "NTC-E-WIRE-LIGHTING" not in views["05"]["frozen"] and {"NTC-E-CONDUIT-LIGHTING", "NTC-E-CONDUIT-ELV", "NTC-E-PUBLIC ADDRESS"} <= set(views["05"]["frozen"])
        assert "NTC-E-CONDUIT-LIGHTING" not in views["06"]["frozen"] and {"NTC-E-WIRE-LIGHTING", "NTC-E-CONDUIT-ELV"} <= set(views["06"]["frozen"])
        assert "NTC-E-CONDUIT-ELV" not in views["08"]["frozen"] and "NTC-E-LIGHTING" in views["08"]["frozen"]
        fields = {l["name"]: l["fields"] for l in back["layouts"]}
        assert (fields["06"]["SO_HIEU"], fields["06"]["TY_LE"], fields["06"]["NAME_DRAWING"]) == ("E-1-06", "1:100", "MẶT BẰNG ỐNG + KÉO DÂY CHIẾU SÁNG")
        assert round(dim.dxf.get("angle", 0)) == 0 and round(dim.dxf.defpoint2[0]) == round(400 * PT_MM * 100)                 # kích thước ngang, bắt đầu đúng trên trục A
        table = [e.dxf.text for e in doc.layouts.get("03") if e.dxftype() == "TEXT"]
        assert {"L8", "DB-H-23", "CHIẾU SÁNG", "(L8+N+E)", "M2", "(M2)", "THEO SƠ ĐỒ NGUYÊN LÝ"} <= set(table)                # bảng mạch: mạch, tủ, hệ, dây trong ống, quy cách dây
        note = [e.dxf.text for e in doc.layouts.get("06") if e.dxftype() == "TEXT"]
        assert {"CHÚ THÍCH", "(LX+N+E)", "DÂY", "ỐNG"} <= set(note) and any(e.dxftype() == "WIPEOUT" for e in doc.layouts.get("06"))   # bảng chú thích có tấm che
        assert all(cs.title_block_overflow(doc, l["name"]) == [] for l in back["layouts"])
        legend = [e.dxf.text for e in doc.layouts.get("02") if e.dxftype() == "TEXT"]
        assert {"ĐÈN LED", "LOA TRẦN", "CHƯA CÓ TÊN"} <= set(legend) and info["legend_rows"] == 3

        # tờ lớn ở 1:100: thêm các tờ chia phần 1:50, có mặt bằng vị trí; thiết lập của tờ đổi được khổ, tỉ lệ, tắt nền
        walls = [((380, 300), (380, 500)), ((380, 300), (382, 310)), ((640, 380), (640, 420)), ((300, 300), (700, 300))]   # mặt tường đứng ở x = 380 pt, đi ngang qua tuyến chiếu sáng
        with_walls = ev._dxf(Path(tmp) / "w.dxf", s, items, (2384, 1684), {"no": "E-1", "title": "Mặt bằng"}, {"shop": {"model_layout": "shared"}}, nen, axes, walls)
        assert with_walls["counts"]["wall_faces"] == 3 and with_walls["runs"]["LIGHTING"]["tied"] == 1                # ba mặt đủ dài; đầu trái vẫn khép vào trục A vì trục gần hơn mặt tường
        far = ev._dxf(Path(tmp) / "x.dxf", s, items, (2384, 1684), {"no": "E-1", "title": "Mặt bằng"}, {"shop": {"model_layout": "shared"}}, nen, None, walls)
        assert far["runs"]["LIGHTING"]["tied"] == 1 and far["dims"]["LIGHTING"] == 2                                # không có trục: đầu trái khép vào mặt tường cách 20 pt, chuỗi thêm một mắt
        wdim = min((e for e in ezdxf.readfile(Path(tmp) / "x.dxf").modelspace() if e.dxftype() == "DIMENSION" and e.dxf.layer == "NTC-ANNO-DIM-LIGHTING"), key=lambda e: e.dxf.defpoint2[0])
        assert round(wdim.dxf.defpoint2[0]) == round(380 * PT_MM * 100) and round(wdim.get_measurement()) == round(20 * PT_MM * 100)    # mắt đầu đo từ mặt tường tới thiết bị đầu tiên
        big = {**s, "devices": s["devices"] + [{"g": "a", "polys": box(1900, 1400)}]}
        info = ev._dxf(Path(tmp) / "b.dxf", big, items, (2384, 1684), {"no": "E-1", "title": "Mặt bằng"}, {"shop": {"background": {"on": False}, "model_layout": "shared"}}, nen, axes)
        assert (info["detail_scale"], info["n_parts"], info["counts"]["background"]) == (50, 4, 0) and [r["kind"] for r in info["layouts"]].count("part") == 8
        part = cs.read_back(Path(tmp) / "b.dxf")["layouts"][7]
        assert part["name"] == "07" and sorted(v["scale"] for v in part["viewports"])[0] == 50.0 and len(part["viewports"]) == 2 and part["fields"]["TY_LE"] == "1:50"
        text = next(e for e in ezdxf.readfile(Path(tmp) / "b.dxf").modelspace() if e.dxf.layer == "NTC-ANNO-TEXT-LIGHTING")
        assert text.dxf.height == 100.0                                                                             # chữ đọc ở tờ chia phần 1:50: 2 mm nhân 50
        info = ev._dxf(Path(tmp) / "c.dxf", s, items, (2384, 1684), {"no": "E-1", "title": "Mặt bằng"}, {"paper": "A0", "scale": 200, "no": "SD-E-1", "shop": {"model_layout": "shared"}})
        assert (info["paper"], info["scale"], info["layouts"][4]["no"]) == ("A0", 200, "SD-E-1-04") and info["notes"] == ["khổ A0 do người đặt, thiết kế là A1", "tỉ lệ 1:200 do người đặt, thiết kế là 1:100"]
        (Path(tmp) / "d.dxf").write_text("bản shop của lượt trước", encoding="utf-8")                              # tờ không đọc được gì: không xuất bản shop rỗng, dọn tệp cũ
        (Path(tmp) / "d.dwg").write_text("x", encoding="utf-8")
        assert ev._dxf(Path(tmp) / "d.dxf", {"scale": 100, "wires": [], "shop": [], "homes": [], "devices": [], "circuits": []}, items, (2384, 1684), {"no": "E-2", "title": ""}) is None
        assert not (Path(tmp) / "d.dxf").exists() and not (Path(tmp) / "d.dwg").exists()


def test_electrical_shop_runs_chains_and_wire_labels_follow_the_contractor_rules():
    """Đi dây và ghi kích thước theo cách nhà thầu làm: đoạn ống thẳng hàng gộp thành tuyến; chuỗi kích thước đi qua mọi nút, khép vào trục ở gần nên tổng bằng khoảng cách trục;
    trục ở xa quá tầm thì không nối; nút sát nhau thì gộp; mỗi tuyến dài một kích thước định vị tới trục song song; nhãn dây liệt kê từng mạch đi trong ống."""
    from lpspec import electrical_shop as es
    legs = [((1000, 5000), (3000, 5000)), ((3000, 5004), (4200, 5004)), ((4200, 5000), (4350, 5000)), ((6000, 5000), (7000, 5000)), ((4200, 5000), (4200, 8000)), ((0, 0), (900, 700))]
    runs, oblique = es.conduit_runs(legs, tol=10, gap=20)
    assert oblique == 1 and [(r["hor"], r["lo"], r["hi"], r["nodes"]) for r in runs] == [(False, 5000, 8000, [5000, 8000]), (True, 1000, 4350, [1000, 3000, 4200, 4350]), (True, 6000, 7000, [6000, 7000])]
    axes = ({"A": ((500, 0), (500, 9000)), "B": ((8500, 0), (8500, 9000))}, {"1": ((0, 4000), (9000, 4000)), "2": ((0, 9500), (9000, 9500))})
    long_run = runs[1]
    marks = es.chain_marks(long_run, axes, 300, 4000)
    assert marks == [(500, True), (1000, False), (3000, False), (4200, False)]                                      # nối ra trục A cách 500 mm; trục B cách 4150 mm: quá tầm; nút 4350 sát nút 4200: gộp
    both = es.chain_marks(long_run, axes, 300, 5000)
    assert both[0] == (500, True) and both[-1] == (8500, True) and both[-1][0] - both[0][0] == 8000                 # nới tầm: chuỗi khép giữa hai trục, tổng bằng khoảng cách trục
    assert es.chain_marks(long_run, None, 300, 4000) == [(1000, False), (3000, False), (4200, False)]              # tờ không có lưới trục: chuỗi chỉ qua các nút của tuyến
    assert es.chain_marks({"hor": True, "line": 0, "lo": 0, "hi": 200, "nodes": [0, 200]}, None, 300, 4000) == []    # tuyến ngắn hơn ngưỡng: không ghi
    assert es.offset_mark(long_run, axes, 300, 4000) == (4000.0, long_run["line"]) and round(long_run["line"], 1) == 5001.3
    assert es.offset_mark(runs[0], axes, 300, 3000) is None and es.offset_mark(runs[0], axes, 300, 4000) == (500.0, 4200.0)   # trục đứng gần nhất cách 3700 mm
    crossing = es.chain_marks({"hor": True, "line": 100, "lo": 100, "hi": 9000, "nodes": [100, 4000, 8600, 9000]}, axes, 300, 4000)
    assert crossing == [(100, False), (500, True), (4000, False), (8500, True), (9000, False)]                      # trục cắt ngang tuyến là một mốc; nút 8600 sát trục B thì giữ trục
    near = es.chain_marks({"hor": True, "line": 100, "lo": 300, "hi": 4000, "nodes": [300, 4000]}, axes, 300, 4000)
    assert near == [(500, True), (4000, False)]                                                                     # đầu tuyến cách trục A 200 mm, dưới ngưỡng: chuỗi tính từ trục
    # mặt tường cũng là mốc cố định: đầu chuỗi lấy mốc gần nhất giữa trục và mặt tường vuông góc; mặt tường ngắn hoặc không đi ngang qua tuyến thì không tính
    faces = es.split_faces([((800, 4000), (800, 7000)), ((4900, 4500), (4900, 6000)), ((0, 5600), (6000, 5600)), ((700, 100), (700, 300)), ((2000, 8000), (2000, 9500))], 800)
    assert faces == ([(800.0, 4000, 7000), (2000.0, 8000, 9500), (4900.0, 4500, 6000)], [(5600.0, 0, 6000)])     # đoạn 200 mm bị bỏ
    walled = es.chain_marks(long_run, axes, 300, 4000, faces, 3000)
    assert walled == [(800.0, True), (3000, False), (4200, False), (4900.0, True)]                                  # mặt tường ở 800 gần hơn trục A ở 500; nút 1000 sát mặt tường thì giữ mặt tường
    assert es.chain_marks(long_run, axes, 300, 4000, faces, 0.0) == marks and es.chain_marks(long_run, axes, 300, 4000, None, 3000) == marks   # tắt mặt tường hoặc không có mặt tường: như cũ
    assert es.chain_marks(long_run, None, 300, 4000, faces, 500) == [(800.0, True), (3000, False), (4200, False)]   # mặt tường bên phải cách 550 mm: quá tầm 500
    assert es.offset_mark(long_run, axes, 300, 4000, faces, 3000) == (5600.0, long_run["line"])                    # mặt tường song song cách 600 mm gần hơn trục 1 cách 1000 mm
    assert es.offset_mark(long_run, None, 300, 4000, faces, 500) is None                                            # không trục, mặt tường quá tầm
    assert es.wire_label(["L1"], "({line}+N+E)") == "(L1+N+E)" and es.wire_label(["L4", "L1", "L4"], "({line}+N+E)") == "(L1+N+E) 2x(L4+N+E)"
    assert es.wire_label(["S2", "S1"], "({line})") == "(S1) (S2)"
    # hai tuyến song song sát nhau: cùng mốc thì chỉ ghi một chuỗi; khác mốc thì chuỗi sau sang phía kia, rồi ra bậc xa hơn, không đè chữ lên nhau
    placed = []
    assert es.place_chain(placed, False, 1000, [0, 1325, 3825], 200, 300, 20) == (1.0, 1.0) and placed[0]["pos"] == 800
    assert es.place_chain(placed, False, 1200, [0, 1330, 3820], 200, 300, 20) is None and len(placed) == 1          # cách 200 mm, mốc lệch 5 mm: thừa
    assert es.place_chain(placed, False, 1150, [0, 1320], 200, 300, 20) is None                                        # kích thước định vị trùng một mắt của chuỗi sát bên: không ghi lại
    assert es.place_chain(placed, False, 1200, [0, 2000, 3825], 200, 300, 20) == (-1.0, 1.0) and placed[1]["pos"] == 1400   # khác mốc: bên trái đã có đường ghi ở 800 và 1000, sang phải
    assert es.place_chain(placed, False, 1100, [0, 900, 3825], 200, 300, 20) == (1.0, 3.0) and placed[2]["pos"] == 500      # hai phía bậc 1, bậc 2 đều vướng: ra bậc 3
    assert es.place_chain(placed, False, 1000, [9000, 9500], 200, 300, 20) == (1.0, 1.0)                               # cùng đường nhưng khoảng đo không chồng nhau: không vướng
    assert es.place_chain(placed, True, 1000, [0, 1325, 3825], 200, 300, 20) == (1.0, 1.0) and placed[-1]["pos"] == 1200    # chuỗi ngang không vướng chuỗi dọc
    assert es.place_chain(placed, True, 5000, [0, 700], 200, 300, 20, first=-1.0) == (-1.0, 1.0) and placed[-1]["pos"] == 4800   # kích thước định vị của tuyến dọc: ưu tiên đặt phía dưới đầu tuyến


# ---- lõi đánh dấu chung (marker): ghép từ bàn giao KT-DANH-DAU ngày 24/12/2026
def test_marker_palette_merges_override_and_rejects_bad_hex():
    from lpspec import marker
    p = marker.palette()
    assert p["badge"] == {"fill": "#D00000", "text": "#FFFFFF", "mode": "fixed"} and p["types"]["sua"] == "#0B4FD9", p
    q = marker.palette({"types": {"bo": "#00AA00"}, "badge": {"mode": "by_type"}})
    assert q["types"]["bo"] == "#00AA00" and q["types"]["sua"] == "#0B4FD9" and q["badge"]["fill"] == "#D00000" and q["badge"]["mode"] == "by_type"
    keep = os.environ.get(marker.ENV)
    try:
        os.environ[marker.ENV] = '{"types": {"them": "#123456"}}'
        assert marker.palette()["types"]["them"] == "#123456"                    # env ghi đè tokens, over ghi đè env
        assert marker.palette({"types": {"them": "#654321"}})["types"]["them"] == "#654321"
    finally:
        os.environ.pop(marker.ENV, None) if keep is None else os.environ.__setitem__(marker.ENV, keep)
    try:
        marker.palette({"types": {"bo": "red"}})
        assert False, "màu sai dạng phải báo lỗi"
    except ValueError as exc:
        assert "types.bo" in str(exc)


def test_marker_colors_badge_fixed_red_by_default_and_by_type_on_demand():
    from lpspec import marker
    c = marker.colors("sua")
    assert c["frame"] == "#0B4FD9" and c["badge_fill"] == "#D00000" and c["badge_text"] == "#FFFFFF" and c["text"] == "#0B4FD9" and c["pale"] == "#EBF1FC", c
    assert marker.colors("net")["text"] == "#4A47C9" and marker.colors("bo", over={"badge": {"mode": "by_type"}})["badge_fill"] == "#D00000"
    assert marker.colors("sua", over={"badge": {"mode": "by_type"}})["badge_fill"] == "#0B4FD9"
    over = {"systems": {"FP": "#134611"}, "scheme": {"co_dien": "systems"}}
    assert marker.colors("sua", system="FP", discipline="co_dien", over=over)["frame"] == "#134611"      # cơ điện chia theo hệ khi khai scheme
    assert marker.colors("sua", system="FP", discipline="kien_truc", over=over)["frame"] == "#0B4FD9"    # kiến trúc vẫn theo loại
    assert marker.colors("sua", system="XX", discipline="co_dien", over=over)["frame"] == "#0B4FD9"      # hệ không có trong bảng: về theo loại
    assert marker.rgb("#D00000") == (208 / 255, 0.0, 0.0) and marker.rgb255("#0A2540") == (10, 37, 64)


def test_view_of_point_same_size_both_sides_contains_boxes_and_clamps_to_page():
    from lpspec import marker
    p = {"box": [500, 300, 540, 320], "box_old": [480, 300, 520, 320], "shift": [20, 0]}
    v = marker.view_of_point(p, (1000, 700), (1000, 700))
    for side, b in (("old", p["box_old"]), ("new", p["box"])):
        assert marker.contains(v[side], b), (side, v)
        assert round(v[side][2] - v[side][0], 1) == 220.0 and round(v[side][3] - v[side][1], 1) == 220.0, v      # nhỏ hơn min_size thì nở ra 220 pt, hai bên cùng cỡ
    assert v["new"][0] - v["old"][0] == 20.0                                                                    # bên cũ dời theo shift
    big = marker.view_of_point({"box": [0, 0, 600, 100], "box_old": [0, 0, 600, 100]}, (1000, 700), (1000, 700))
    assert big["new"] == [0.0, 0.0, 1000.0, 520.0], big                                                          # 600 + 2×210 = 1020 rộng hơn tờ: kẹp bằng bề ngang tờ
    assert marker.contains(big["new"], [0, 0, 600, 100])
    clouds = marker.view_of_point({"box": [0, 0, 900, 600], "clouds": [[100, 100, 150, 120], [700, 400, 760, 420]], "box_old": [0, 0, 900, 600]}, (1000, 700), (1000, 700))
    assert marker.contains(clouds["new"], [100, 100, 760, 420])                                                 # có mây con thì nhìn hợp các mây, không phải khung tổng
    one = marker.view_of_point({"box": [100, 100, 120, 110]}, None, (1000, 700))
    assert one["old"] is None and one["new"] is not None                                                        # không có tờ cũ thì không có vùng nhìn cũ
    only_new = marker.view_of_point({"box": [100, 100, 120, 110], "box_old": None}, (1000, 700), (1000, 700))
    assert only_new["old"] == only_new["new"]                                                                   # điểm chỉ có ở bản mới: bên cũ nhìn cùng chỗ
    assert marker.view_of_point({}, (1000, 700), (1000, 700)) == {"old": None, "new": None}


def test_fit_view_viewport_round_trip_contains_view():
    from lpspec import marker
    for view, pane in (([413.5, 0.0, 1025.6, 624.1], (640, 316)), ([0, 0, 3401.5, 1684], (700, 346)), ([10, 10, 30, 30], (500, 500))):
        s, tx, ty = marker.fit_view(view, *pane)
        vp = marker.viewport(s, tx, ty, *pane)
        assert marker.contains(vp, view), (view, pane, vp)
        assert s <= 8.0 and abs((vp[0] + vp[2]) / 2 - (view[0] + view[2]) / 2) < 1e-6 and abs((vp[1] + vp[3]) / 2 - (view[1] + view[3]) / 2) < 1e-6
    assert marker.fit_view([10, 10, 30, 30], 500, 500)[0] == 8.0                                                # không phóng quá max_scale
    assert marker.union([[5, 5, 10, 10], [0, 8, 3, 20]]) == [0, 5, 10, 20]


def test_badge_label_leader_geometry():
    from lpspec import marker
    bounds, rect = [0, 0, 1000, 700], [100, 100, 300, 200]
    b = marker.badge_spot(rect, 20, [], bounds)
    assert b == [90, 90, 110, 110], b                                                                            # tâm đặt lên góc trên-trái
    b2 = marker.badge_spot(rect, 20, [b], bounds)
    assert b2 == [290, 90, 310, 110] and not marker._meets(b2, b), b2                                            # góc đã chiếm thì sang góc kế
    b3 = marker.badge_spot([2, 2, 50, 50], 20, [], bounds)
    assert b3[0] >= 0 and b3[1] >= 0, b3                                                                         # luôn nằm trong bounds
    lab = marker.label_spot(rect, 80, 14, [], bounds)
    assert lab == [100, 100 - 14 - 9, 180, 100 - 9], lab                                                        # sát trên khung
    assert marker.leader_of(lab, rect) is None                                                                  # nhãn chạm khung: không cần đường dẫn
    far = [600, 100, 680, 114]
    ld = marker.leader_of(far, rect)
    assert ld == [[600.0, 107.0], [300.0, 107.0]], ld                                                            # từ mép nhãn tới điểm gần nhất trên khung
    assert marker.label_spot(rect, 2000, 14, [], bounds) is None                                                 # rộng hơn tờ thì hết chỗ


def test_pdf_mark_is_editable_annots_with_number_in_circle_and_m3_invariant():
    """Một điểm = Polygon (mây) + Circle (số tròn, số nằm trong appearance stream) + FreeText (nhãn, không khoá) [+ Line dẫn khi xa]. FreeText = Polygon (cổng M3)."""
    import pymupdf
    from lpspec import marker
    d = pymupdf.open()
    pg = d.new_page(width=800, height=600)
    font, taken, bounds = pymupdf.Font("helv"), [], pymupdf.Rect(3, 3, 797, 597)
    helv = pg.insert_font(fontname="helv")
    for no, kind, rect in ((1, "sua", (100, 100, 300, 200)), (12, "bo", (100, 300, 300, 400)), ("n3", "net", (500, 100, 560, 130))):
        marker.pdf_mark(pg, pymupdf.Rect(rect), no, kind, f"Thử điểm {no}", font, taken, bounds, size=8.0, fine=str(no)[0] == "n", content="ghi chú", subject=f"S-{no} X", font_xref=helv)
    marker.pdf_mark(pg, pymupdf.Rect(100, 450, 300, 500), 1, "sua", "", font, taken, bounds, size=8.0, badge=False)      # mây thứ hai của điểm 1: không số tròn
    d.save(Path(os.environ.get("TEMP", ".")) / "lpspec-thu-marker.pdf", garbage=1, deflate=True)
    d = pymupdf.open(Path(os.environ.get("TEMP", ".")) / "lpspec-thu-marker.pdf")
    pg = d[0]
    kinds = {}
    for a in pg.annots():
        kinds.setdefault(a.type[1], []).append(a)
    assert len(kinds["Polygon"]) == 4 and len(kinds["FreeText"]) == 4 and len(kinds["Circle"]) == 3, {k: len(v) for k, v in kinds.items()}
    for a in kinds["FreeText"]:
        assert a.info["content"].split(" ")[0] in ("1", "12", "n3") and not a.flags & (64 | 128), (a.info, a.flags)
    circ = {a.info["subject"]: a for a in kinds["Circle"]}
    assert set(circ) == {"số điểm 1", "số điểm 12", "số điểm n3"}
    ap = int(d.xref_get_key(circ["số điểm 12"].xref, "AP/N")[1].split()[0])
    assert b"(12) Tj" in d.xref_stream(ap) and d.xref_get_key(ap, "Resources/Font/F0")[0] == "xref"
    a = circ["số điểm 12"]
    pm = pg.get_pixmap(matrix=pymupdf.Matrix(6, 6), clip=a.rect)
    px = [pm.pixel(x, y) for x in range(0, pm.w, 3) for y in range(0, pm.h, 3)]
    red, white = sum(1 for p in px if p[0] > 180 and p[1] < 60), sum(1 for p in px if min(p[:3]) > 230)
    assert red > 0.5 * len(px) and white > 0.03 * len(px), (red, white, len(px))                               # nền đỏ, chữ trắng dựng được


def test_pdf_mark_colors_follow_one_palette():
    """Phép phá: đổi màu loại 'bo' trong bảng là mây đổi màu, số tròn theo chế độ by_type cũng đổi."""
    import pymupdf
    from lpspec import marker
    d = pymupdf.open()
    pg = d.new_page(width=400, height=300)
    font = pymupdf.Font("helv")
    m = marker.pdf_mark(pg, pymupdf.Rect(50, 50, 200, 120), 7, "bo", "x", font, [], pymupdf.Rect(0, 0, 400, 300), size=8.0, over={"types": {"bo": "#00AA00"}, "badge": {"mode": "by_type"}})
    assert [round(v * 255) for v in m["frame"].colors["stroke"]] == [0, 170, 0] and [round(v * 255) for v in m["badge"].colors["fill"]] == [0, 170, 0]
    m2 = marker.pdf_mark(pg, pymupdf.Rect(50, 150, 200, 220), 8, "bo", "x", font, [], pymupdf.Rect(0, 0, 400, 300), size=8.0)
    assert [round(v * 255) for v in m2["badge"].colors["fill"]] == [208, 0, 0]                                   # mặc định: số tròn đỏ dù loại nào


def test_sidecar_has_views_for_points_and_small_items_and_skips_old_runs():
    from lpspec import marker
    sheets = [{"key": "X-0151", "short": "0151", "view": {"w": 3400.0, "h": 1684.0, "img": {"old": "a.cu.jpg", "new": "a.moi.jpg"}},
               "points": [{"id": "0151-01", "no": 1, "type": "sua", "box": [542, 85.8, 897.1, 452.9], "box_old": [542, 85.8, 897.1, 452.9], "clouds": [[560, 90, 600, 120], [800, 400, 890, 450]], "clouds_old": [[560, 90, 600, 120], [800, 400, 890, 450]]}],
               "small_items": [{"id": "0151-n01", "no": "n1", "type": "bo", "box": [10, 10, 30, 20], "box_old": [10, 10, 30, 20]}, {"loc": "cũ", "old": "x", "new": "y"}]},
              {"key": "X-0152", "short": "0152", "points": [{"id": "0152-01", "no": 1, "type": "sua", "box": [1, 1, 2, 2]}]}]      # lượt chạy cũ, không có view
    sc = marker.sidecar(sheets)
    assert list(sc["sheets"]) == ["0151"] and set(sc["sheets"]["0151"]["pts"]) == {"0151-01", "0151-n01"} and sc["palette"]["badge"]["fill"] == "#D00000"
    p = sc["sheets"]["0151"]["pts"]["0151-01"]
    assert p["c"] and marker.contains(p["v"]["new"], [560, 90, 890, 450]) and p["v"]["old"] == p["v"]["new"]
    n = sc["sheets"]["0151"]["pts"]["0151-n01"]
    assert n["t"] == "bo" and n["v"]["new"] == [0.0, 0.0, 220.0, 220.0]


def test_arch_checks_carry_boxes_and_views():
    from lpspec import arch
    tab = [{"kind": "bang", "key": f"B.{i:02d}", "name": f"P{i}", "area": 10.0 + i, "box": [100, 50 + 10 * i, 300, 58 + 10 * i]} for i in range(6)]
    tag = [{"kind": "phong", "key": f"B.{i:02d}", "name": f"P{i}", "area": 10.0 + i, "box": [600, 200 + 30 * i, 700, 210 + 30 * i]} for i in range(5)]
    tag[0] = {**tag[0], "area": 99.0}
    S = [{"key": "A-0151", "short": "0151", "status": "co_thay_doi", "objects_new": tab + tag, "view": {"w": 1000.0, "h": 700.0, "img": {"old": "o", "new": "n"}},
          "mixed_new": [["BỆ 200mm", "BASE 250MM", [10, 10, 60, 18]]], "odd_new": ["TBD"], "odd_at_new": {"TBD": [900, 600, 930, 608]}}]
    out = {c["type"]: c for c in arch.checks(S)}
    assert set(out) == {"Diện tích lệch", "Mặt bằng thiếu thẻ", "Tiếng Việt lệch tiếng Anh", "Chữ bỏ dở"}, set(out)
    d = out["Diện tích lệch"]
    assert d["boxes"] == [tab[0]["box"], tag[0]["box"]] and d["view"]["new"] and d["view"]["old"]
    from lpspec import marker
    assert marker.contains(d["view"]["new"], marker.union(d["boxes"]))
    assert out["Mặt bằng thiếu thẻ"]["boxes"] == [tab[5]["box"]] and out["Chữ bỏ dở"]["boxes"] == [[900, 600, 930, 608]] and out["Tiếng Việt lệch tiếng Anh"]["boxes"] == [[10, 10, 60, 18]]
    old = arch.checks([{**S[0], "view": None, "mixed_new": [["a", "b"]], "odd_at_new": None}])                     # dữ liệu lượt cũ: không có view, mixed 2 phần tử
    assert all("view" not in c or c.get("boxes") for c in old) and any(c["type"] == "Tiếng Việt lệch tiếng Anh" and "boxes" not in c for c in old)


def test_service_point_view_and_marker_palette_are_core_functions_with_clear_errors():
    """Hàm lõi mở ra cho REST và MCP: vùng nhìn của một điểm sai khác trên hai bản, và bảng màu đánh dấu chung.
    Điểm chính và chỗ nhỏ đều tra được; mã tờ sai, mã điểm sai, tờ dựng bằng bản cũ đều báo lỗi có tên và gợi ý, không ném lỗi trần."""
    import tempfile

    from lpspec import marker, service
    sheet = {"key": "A-0151", "short": "0151", "view": {"w": 2000.0, "h": 1000.0, "img": {"old": "pdf/a.cu.jpg", "new": "pdf/a.moi.jpg"}},
             "points": [{"id": "0151-01", "no": 1, "type": "sua", "box": [500.0, 300.0, 700.0, 400.0], "box_old": [480.0, 300.0, 680.0, 400.0], "shift": [20.0, 0.0]}],
             "small_items": [{"id": "0151-n01", "no": 1, "type": "them", "box": [100.0, 100.0, 120.0, 110.0]}]}
    old_out = service.OUT_DIR
    with tempfile.TemporaryDirectory() as tmp:
        job = Path(tmp) / "thu-diem"
        job.mkdir()
        (job / "kien-truc.json").write_text(json.dumps({"sheets": [sheet, {"key": "A-0152", "short": "0152", "points": [], "small_items": []}]}), encoding="utf-8")
        service.OUT_DIR = Path(tmp)
        try:
            v = service.point_view("thu-diem", "0151-01")
            assert (v["sheet"], v["key"], v["page"], v["no"], v["images"]["new"]) == ("0151", "A-0151", [2000.0, 1000.0], 1, "pdf/a.moi.jpg")
            vo, vn = v["view"]["old"], v["view"]["new"]
            assert marker.contains(vn, v["box"]) and marker.contains(vo, v["box_old"])                              # vùng nhìn mỗi bên chứa khung của điểm ở bên đó
            assert round(vo[2] - vo[0], 1) == round(vn[2] - vn[0], 1) and round(vo[3] - vo[1], 1) == round(vn[3] - vn[1], 1)   # hai bên cùng kích thước: hai khung cùng tỉ lệ
            assert service.point_view("thu-diem", "0151-n01")["view"]["new"] is not None                            # chỗ nhỏ cũng tra được
            for point, code, word in (("9999-01", "not_found", "không có tờ '9999'"), ("0151-77", "not_found", "không có điểm '0151-77'"), ("0152-01", "not_ready", "chạy lại bước kien-truc")):
                try:
                    service.point_view("thu-diem", point)
                    raise AssertionError(f"{point} phải báo lỗi")
                except service.ServiceError as exc:
                    assert exc.code == code and word in exc.message, (point, exc.code, exc.message)
        finally:
            service.OUT_DIR = old_out
    pal = service.marker_palette()
    assert pal["badge"]["fill"] == "#D00000" and pal["badge"]["text"] == "#FFFFFF" and {"sua", "them", "bo"} <= set(pal["types"])   # số tròn đỏ chữ trắng là mặc định


class _Unsendable(Exception):
    """Lỗi giữ một hàm vô danh: không gửi được giữa các tiến trình, giống lỗi của thư viện PDF."""
    def __init__(self):
        super().__init__("không mở được tệp")
        self.handle = lambda: 0


def _raise_unsendable(key, n):
    raise _Unsendable()


def _return_unsendable(key):
    return {"key": key, "cad": {"new": {"axes": [1.0, (lambda: 0)]}}}


def test_parallel_keeps_the_job_name_when_a_child_fails_and_caps_workers_by_memory():
    """Việc chạy trong tiến trình con: lỗi không gửi được và kết quả không gửi được đều về tới tiến trình gốc thành lỗi chỉ gồm chữ, có tên việc và chỗ hỏng.
    Ca thật 24/12/2026: ba lượt dựng 102 tờ hỏng với "cannot pickle 'SwigPyObject'", không biết tờ nào. Số tiến trình không vượt bộ nhớ còn cấp được."""
    import pickle
    from concurrent.futures import ProcessPoolExecutor

    from lpspec import parallel
    try:
        parallel.guarded(_raise_unsendable, "E-101", 3)
        raise AssertionError("phải ném lỗi")
    except RuntimeError as exc:
        text = str(exc)
        assert text.startswith("_raise_unsendable(E-101, 3): _Unsendable: không mở được tệp (tại test_core.py:") and "hàm _raise_unsendable" in text and pickle.loads(pickle.dumps(exc)).args == exc.args
    try:
        parallel.guarded(_return_unsendable, "E-102")
        raise AssertionError("phải ném lỗi")
    except RuntimeError as exc:
        assert str(exc) == "_return_unsendable(E-102): kết quả không gửi được về tiến trình gốc, phần tử kết quả['cad']['new']['axes'][1] (kiểu function)"
    assert parallel.unportable({"a": [1, "b", (2.5, None)]}) is None and parallel.guarded(len, "abc") == 3
    with ProcessPoolExecutor(1) as ex:                                 # qua tiến trình con thật: không bọc thì lỗi gốc biến mất, bọc thì còn nguyên tên việc
        try:
            list(ex.map(parallel.guard(_raise_unsendable), ["E-103"], [1]))
            raise AssertionError("phải ném lỗi")
        except RuntimeError as exc:
            assert str(exc).startswith("_raise_unsendable(E-103, 1): _Unsendable: không mở được tệp")
    with parallel.pool(1) as ex:                                       # bộ chạy chung của lõi: dùng như ProcessPoolExecutor, việc nào cũng được bọc sẵn, cả submit lẫn map
        try:
            list(ex.map(_raise_unsendable, ["E-104"], [2]))
            raise AssertionError("phải ném lỗi")
        except RuntimeError as exc:
            assert str(exc).startswith("_raise_unsendable(E-104, 2): _Unsendable: không mở được tệp")
        assert ex.submit(len, "abcd").result() == 4 and list(ex.map(abs, [-1, 2, -3], chunksize=2)) == [1, 2, 3]
        try:
            list(ex.map(_raise_unsendable, ["E-105", "E-106"], [1, 2], chunksize=2))                                # chia lô: tên việc thật vẫn còn
            raise AssertionError("phải ném lỗi")
        except RuntimeError as exc:
            assert "_Unsendable: không mở được tệp" in str(exc) and "partial" not in str(exc)
    assert [parallel.safe_workers(12, free) for free in (15.0, 1.0, 100.0, 2.5, 0.0)] == [6, 1, 12, 1, 1]           # mỗi tiến trình 2,5 GB, ít nhất một
    assert parallel.safe_workers(4, 100.0, each_gb=30) == 3 and parallel.safe_workers(0, 100.0) == 1


def test_electrical_shop_tiles_and_detail_scale_and_axes_follow_the_rules():
    """Chia phần: lưới các phần bằng nhau vừa khung nhìn, đánh số từ trái sang phải, trên xuống dưới. Tỉ lệ chi tiết chỉ có khi tờ nhỏ hơn 1:50. Trục lệch thì bỏ."""
    from lpspec import cad_shopdrawing_sheet as cs, electrical_shop as es
    shop, std = es.shop_cfg(), cs.standard()
    assert [es.detail_scale(x, shop, std) for x in (100, 200, 50, 30, 150)] == [50, 100, None, None, 100]
    room = (671, 526)
    assert es.tiles((0, 0, 30000, 20000), room, 50) == [(0, 0, 30000, 20000)]                                       # 600 x 400 mm ở 1:50: một phần là đủ
    four = es.tiles((0, 0, 50000, 33000), room, 50)
    assert four == [(0, 16500.0, 25000.0, 33000), (25000.0, 16500.0, 50000, 33000), (0, 0, 25000.0, 16500.0), (25000.0, 0, 50000, 16500.0)]
    assert len(es.tiles((0, 0, 100000, 33000), room, 50)) == 6 and es.tiles((0, 0, 400000, 300000), room, 50) == []  # quá 12 phần: không chia
    ends = lambda name, x, x2=None: [[name, x, 195, x + 10, 205], [name, x2 if x2 is not None else x, 1295, (x2 if x2 is not None else x) + 10, 1305]]
    rows = lambda name, y: [[name, 195, y, 205, y + 10], [name, 1595, y, 1605, y + 10]]
    items = [*ends("A", 400), *ends("B", 700), *ends("C", 1000), *ends("D", 1300), *ends("E", 1500, 1400), *rows("1", 400), *rows("2", 600), *rows("3", 800), *rows("4", 1000)]
    ver, hor = es.grid_axes(items, 2384, 1684)
    assert set(ver) == {"A", "B", "C", "D"} and set(hor) == {"1", "2", "3", "4"}                                   # trục E lệch 100 pt giữa hai đầu: không phải trục thẳng đứng
    assert es.grid_axes(items[:4], 2384, 1684) == ({}, {})                                                          # dưới bốn bóng trục thẳng hàng: không coi là lưới trục


def _view_pack_job(tmp: Path) -> Path:
    """Hồ sơ giả: một trang, dữ liệu toạ độ trong tệp .js, PDF có và không có bản nhẹ, tệp trung gian không ai trỏ tới."""
    job = tmp / "thu-goi"
    for d in ("du-lieu", "pdf", "img", "cad", "stage"):
        (job / d).mkdir(parents=True)
    (job / "trang.html").write_text(
        '<script src="du-lieu/toa-do.js"></script><a href="tong.pdf">tập gộp</a><a href="pdf/a.pdf#page=2">tờ a</a><img src="img/a.jpg">'
        '<a href="https://example.com/x.pdf">ngoài</a><a href="../ngoai.pdf">ra ngoài hồ sơ</a><a href="cad/a.dwg">CAD</a>'
        '<script>const D={"pdf": "pdf/b.pdf", "ten": "không phải tệp.pdf"}</script>', encoding="utf-8")
    (job / "du-lieu" / "toa-do.js").write_text('window.X={"img": "img/b.jpg"};', encoding="utf-8")       # đường dẫn tính từ gốc hồ sơ, không từ thư mục của tệp .js
    for name, size in (("pdf/a.pdf", 300), ("pdf/a.nhe.pdf", 120), ("pdf/b.pdf", 100), ("tong.pdf", 5000), ("img/a.jpg", 50), ("img/b.jpg", 60), ("cad/a.dwg", 70), ("stage/x.bin", 9000)):
        (job / name).write_bytes(b"x" * size)
    (tmp / "ngoai.pdf").write_bytes(b"x" * 10)
    return job


def test_view_pack_follows_only_what_the_pages_need_and_swaps_light_pdfs():
    """Gói xem nhẹ: chỉ tệp mà trang trỏ tới; PDF có bản nhẹ thì gói bản nhẹ và đổi liên kết; PDF lớn không có bản nhẹ, tệp CAD thì
    không kèm và liên kết đổi sang trang kê tệp không kèm; tệp trung gian, tệp ngoài hồ sơ, liên kết mạng không bị đụng; hồ sơ gốc giữ nguyên."""
    import tempfile
    import zipfile

    from lpspec import viewpack
    with tempfile.TemporaryDirectory() as tmp:
        job = _view_pack_job(Path(tmp))
        before = (job / "trang.html").read_text(encoding="utf-8")
        cap = 1000 / 1048576                                                                           # mức 1000 byte mỗi tệp: tong.pdf 5000 byte vượt, pdf/b.pdf 100 byte không vượt
        p = viewpack.plan(job, pdf="nhe", max_mb=cap)
        assert set(p["keep"]) == {"trang.html", "du-lieu/toa-do.js", "img/a.jpg", "img/b.jpg", "pdf/a.nhe.pdf", "pdf/b.pdf"}, sorted(p["keep"])
        assert set(p["omit"]) == {"tong.pdf", "cad/a.dwg"} and p["swap"] == {"pdf/a.pdf": "pdf/a.nhe.pdf"}
        info = viewpack.build(job, pdf="nhe", max_mb=cap)
        out = Path(info["out"])
        page = (out / "trang.html").read_text(encoding="utf-8")
        assert 'href="pdf/a.nhe.pdf#page=2"' in page and 'href="khong-kem.html#tong.pdf"' in page and 'href="khong-kem.html#a.dwg"' in page
        assert 'href="https://example.com/x.pdf"' in page and 'href="../ngoai.pdf"' in page and '"ten": "không phải tệp.pdf"' in page
        assert "tong.pdf" in (out / "khong-kem.html").read_text(encoding="utf-8") and not (out / "stage").exists() and not (out / "pdf" / "a.pdf").exists()
        assert (job / "trang.html").read_text(encoding="utf-8") == before and not (job / "khong-kem.html").exists()      # hồ sơ gốc không bị sửa
        assert info["files"] == 6 and info["swapped"] == 1 and info["omitted"] == 2 and info["source_files"] == 10
        with zipfile.ZipFile(info["zip"]) as z:
            names = set(z.namelist())
        assert names == {f"thu-goi-xem/{f.relative_to(out).as_posix()}" for f in out.rglob("*") if f.is_file()} and "thu-goi-xem/goi-xem.json" in names
        again = viewpack.build(job, pdf="khong")                                                        # dựng đè lên chính gói của mình thì được
        page = (Path(again["out"]) / "trang.html").read_text(encoding="utf-8")
        assert not any(k.endswith(".pdf") for k in viewpack.plan(job, pdf="khong")["keep"]) and '"pdf": "khong-kem.html#b.pdf"' in page
        full = viewpack.plan(job, pdf="day-du", cad=True, max_mb=cap)
        assert not full["omit"] and {"tong.pdf", "pdf/a.pdf", "cad/a.dwg"} <= set(full["keep"]) and "pdf/a.nhe.pdf" not in full["keep"]
        for bad_out, kind in ((job / "goi", ValueError), (Path(tmp), ValueError)):                      # gói nằm trong hồ sơ, hoặc chứa hồ sơ: từ chối
            try:
                viewpack.build(job, out=bad_out)
                raise AssertionError(f"{bad_out} phải bị từ chối")
            except kind:
                pass
        other = Path(tmp) / "thu-muc-khac"
        other.mkdir()
        (other / "cua-nguoi-khac.txt").write_text("x", encoding="utf-8")
        try:
            viewpack.build(job, out=other)
            raise AssertionError("thư mục có sẵn không phải gói xem thì không được xoá")
        except FileExistsError:
            assert (other / "cua-nguoi-khac.txt").is_file()


def test_view_pack_is_a_core_function_behind_service_and_rest():
    """Gói xem đi qua service và REST: tính trước không chép gì; chế độ sai, hồ sơ chưa có trang, chưa dựng mà đòi tải đều báo lỗi có tên."""
    import tempfile

    from fastapi.testclient import TestClient

    from lpspec import api, service
    old_out = service.OUT_DIR
    with tempfile.TemporaryDirectory() as tmp:
        _view_pack_job(Path(tmp))
        (Path(tmp) / "trong").mkdir()
        service.OUT_DIR = Path(tmp)
        try:
            dry = service.view_pack("thu-goi", "khong", dry_run=True)
            assert dry["files"] == 4 and "out" not in dry and not (Path(tmp) / service.PACK_DIR).exists()
            for args, code in ((("thu-goi", "that-nhe"), "bad_request"), (("trong",), "not_ready"), (("khong-co",), "not_found")):
                try:
                    service.view_pack(*args)
                    raise AssertionError(f"{args} phải báo lỗi")
                except service.ServiceError as exc:
                    assert exc.code == code, (args, exc.code, exc.message)
            web = TestClient(api.app)
            assert web.get("/v1/jobs/thu-goi/goi-xem/tai").json()["error"]["code"] == "not_ready"
            got = web.post("/v1/jobs/thu-goi/goi-xem", params={"pdf": "khong"}).json()
            assert got["ok"] and got["data"]["files"] == 4 and Path(got["data"]["zip"]).is_file()
            r = web.get("/v1/jobs/thu-goi/goi-xem/tai")
            assert r.status_code == 200 and r.content[:2] == b"PK" and service.view_pack_file("thu-goi").name == "thu-goi-xem.zip"
            assert web.get("/v1/jobs/thu-goi/goi-xem", params={"pdf": "day-du"}).json()["data"]["omitted"] == 1       # còn tệp CAD không kèm
        finally:
            service.OUT_DIR = old_out


def test_mcp_registration_adds_only_its_own_entry_and_removal_restores_every_file():
    """Đăng ký máy chủ MCP vào các chương trình AI: chỉ thêm mục của mình, giữ mọi mục khác; tệp có chú thích hay mục cùng tên của người khác
    thì không đụng; chạy lại không đổi gì; mục cũ trỏ bản cài khác thì cập nhật; gỡ thì từng tệp trở về đúng như trước, tệp do script tạo bị xoá."""
    import importlib.util
    import tempfile
    import tomllib

    spec = importlib.util.spec_from_file_location("gan_mcp", Path(__file__).resolve().parents[1] / "scripts" / "gan_mcp.py")
    gm = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gm)
    with tempfile.TemporaryDirectory() as tmp:
        home, app = Path(tmp) / "nha", Path(tmp) / "app"
        for d in (home / ".claude", home / ".codex", home / ".cursor", home / ".gemini", home / ".codeium" / "windsurf", app / "Claude", app / "Code" / "User"):
            d.mkdir(parents=True)
        claude = {"số": 1, "mcpServers": {"khac": {"command": "x"}}, "projects": {"D:/a": {"đã mở": True}}}
        (home / ".claude.json").write_text(json.dumps(claude, ensure_ascii=False), encoding="utf-8")
        codex = 'model = "x"\n\n[mcp_servers.khac]\ncommand = "a"\n'
        (home / ".codex" / "config.toml").write_text(codex, encoding="utf-8", newline="\n")
        (app / "Claude" / "claude_desktop_config.json").write_text("", encoding="utf-8")                      # tệp rỗng: coi như chưa có gì
        jsonc = '{\n  // chú thích của người dùng\n  "servers": {}\n}\n'
        (app / "Code" / "User" / "mcp.json").write_text(jsonc, encoding="utf-8")
        theirs = {"mcpServers": {"lp-spec-qltk": {"command": "node", "args": ["may-chu-khac.js"]}}}
        (home / ".gemini" / "settings.json").write_text(json.dumps(theirs), encoding="utf-8")
        stale = {"mcpServers": {"lp-spec-qltk": {"command": "C:/ban-cu/python.exe", "args": ["-m", "lpspec.mcp_server"]}, "khac": {"command": "y"}}}
        (home / ".codeium" / "windsurf" / "mcp_config.json").write_text(json.dumps(stale), encoding="utf-8")
        args = ["--nha", str(home), "--appdata", str(app)]
        snap = lambda: {f.relative_to(tmp).as_posix(): f.read_bytes() for f in Path(tmp).rglob("*") if f.is_file()}
        start = snap()
        assert gm.main([*args, "--thu"]) == 1 and snap() == start                                           # chạy thử: không ghi gì
        assert gm.main(args) == 1                                                                           # mã 1: còn một chỗ phải dán tay (tệp có chú thích)
        want = gm.server()
        got = json.loads((home / ".claude.json").read_text(encoding="utf-8"))
        assert got["mcpServers"]["lp-spec-qltk"] == {"type": "stdio", **want} and got["mcpServers"]["khac"] == {"command": "x"} and got["projects"] == claude["projects"] and got["số"] == 1
        assert json.loads((home / ".claude.json.lp-spec-qltk.bak").read_text(encoding="utf-8")) == claude
        text = (home / ".codex" / "config.toml").read_text(encoding="utf-8")
        parsed = tomllib.loads(text)
        assert text.startswith(codex) and parsed["mcp_servers"]["khac"] == {"command": "a"} and parsed["mcp_servers"]["lp-spec-qltk"] == want and parsed["model"] == "x"
        assert json.loads((home / ".cursor" / "mcp.json").read_text(encoding="utf-8")) == {"mcpServers": {"lp-spec-qltk": want}}      # chưa có tệp: tạo mới
        assert json.loads((app / "Claude" / "claude_desktop_config.json").read_text(encoding="utf-8")) == {"mcpServers": {"lp-spec-qltk": want}}
        assert (app / "Code" / "User" / "mcp.json").read_text(encoding="utf-8") == jsonc                    # có chú thích: không đụng
        assert json.loads((home / ".gemini" / "settings.json").read_text(encoding="utf-8")) == theirs       # mục cùng tên của người khác: để nguyên
        wind = json.loads((home / ".codeium" / "windsurf" / "mcp_config.json").read_text(encoding="utf-8"))["mcpServers"]
        assert wind["lp-spec-qltk"] == want and wind["khac"] == {"command": "y"}                            # mục cũ của chính skill: cập nhật đường dẫn
        assert not (home / ".kiro").exists()                                                                # chương trình chưa cài: không tạo thư mục
        once = snap()
        assert gm.main(args) == 1 and snap() == once                                                        # chạy lại: không đổi byte nào
        assert gm.main([*args, "--go"]) == 1
        end = snap()
        assert json.loads(end["nha/.claude.json"]) == claude and end["nha/.codex/config.toml"].decode("utf-8") == codex
        assert "nha/.cursor/mcp.json" not in end and not any(k.endswith(".bak") for k in end), sorted(end)
        assert json.loads(end["app/Claude/claude_desktop_config.json"]) == {}                               # tệp có sẵn (rỗng) thì giữ, chỉ bỏ mục của mình
        assert json.loads(end["nha/.codeium/windsurf/mcp_config.json"]) == {"mcpServers": {"khac": {"command": "y"}}}
        assert end["app/Code/User/mcp.json"] == start["app/Code/User/mcp.json"] and end["nha/.gemini/settings.json"] == start["nha/.gemini/settings.json"]


def test_fast_quantize_keeps_white_and_thin_lines_and_falls_back_without_the_native_core():
    """Bảng màu ảnh nền (fastpdf.quantize): ảnh ít màu thì giữ nguyên từng màu; nền trắng chiếm gần hết vẫn giữ đúng trắng và nét xám mảnh
    không bị gộp vào nền; không có lõi Rust thì đường Pillow vẫn trả cùng dạng kết quả; cỡ dữ liệu sai thì báo lỗi rõ."""
    import numpy as np

    from lpspec import fastpdf
    w, h = 400, 300
    img = np.full((h, w, 3), 255, np.uint8)
    for i, v in enumerate(range(0, 250, 10)):                                # 25 nét xám, mỗi nét một mức, rộng 1 điểm ảnh
        img[10 + i * 10, :, :] = v
    img[5, 5] = (208, 0, 0)                                                  # một điểm đỏ lẻ
    old_lib, old_env = fastpdf._lib, os.environ.get("LPSPEC_NO_NATIVE")
    try:
        fastpdf._lib = None
        os.environ.pop("LPSPEC_NO_NATIVE", None)
        native = fastpdf.core() is not None and hasattr(fastpdf.core(), "lp_quantize")
        assert native or not fastpdf.DLL.is_file(), "có lpfast.dll mà không gọi được lp_quantize: dll cũ hoặc bị chặn"
        pal, idx = fastpdf.quantize(img.tobytes(), w, h, 12)
        assert idx.shape == (h, w) and idx.dtype == np.uint8 and len(pal) % 3 == 0 and 3 <= len(pal) <= 36 and int(idx.max()) < len(pal) // 3
        back = np.frombuffer(pal, np.uint8).reshape(-1, 3)[idx].astype(np.int16)
        err = np.abs(back - img.astype(np.int16))
        if native:                                                           # chỗ lõi Rust và Pillow tách nhau: nền trắng phải đúng 255, nét tối nhất còn tối
            assert (back[0, 0] == 255).all() and int(back[10].max()) <= 16, (back[0, 0], back[10, 0])
            err[5, 5] = 0                                                    # điểm đỏ lẻ không đủ nặng để có màu riêng: không tính vào sai số của nét
            assert int(err.max()) <= 16 and float(err.mean()) < 0.5, (int(err.max()), float(err.mean()))    # 25 mức xám về 11 màu: mỗi nét lệch không quá 16 mức
            few = np.zeros((4, 4, 3), np.uint8)
            few[0], few[1, 0] = (255, 255, 255), (10, 20, 30)
            p2, i2 = fastpdf.quantize(few.tobytes(), 4, 4, 12)
            assert (np.frombuffer(p2, np.uint8).reshape(-1, 3)[i2] == few).all() and len(p2) == 9          # ba màu: giữ nguyên từng màu
        fastpdf._lib = None
        os.environ["LPSPEC_NO_NATIVE"] = "1"
        assert fastpdf.core() is None
        pal2, idx2 = fastpdf.quantize(img.tobytes(), w, h, 12)               # đường Pillow
        assert idx2.shape == (h, w) and idx2.dtype == np.uint8 and len(pal2) == 36
        try:
            fastpdf.quantize(img.tobytes()[:-3], w, h, 12)
            raise AssertionError("thiếu byte phải báo lỗi")
        except ValueError as exc:
            assert "cần" in str(exc)
    finally:
        fastpdf._lib = old_lib
        if old_env is None:
            os.environ.pop("LPSPEC_NO_NATIVE", None)
        else:
            os.environ["LPSPEC_NO_NATIVE"] = old_env


def test_marker_text_width_equals_the_library_measure_for_every_font():
    """Bề rộng chữ tính bằng bảng nhớ (marker.text_width) phải bằng đúng hàm của thư viện, kể cả chữ có dấu, ký hiệu và ký tự phải mượn phông khác;
    hai phông không được dùng lẫn bảng của nhau."""
    import pymupdf

    from lpspec import marker
    fonts = [pymupdf.Font("helv"), pymupdf.Font("tiro")]
    arial = Path("C:/Windows/Fonts/arial.ttf")
    if arial.is_file():
        fonts += [pymupdf.Font(fontfile=str(arial)), pymupdf.Font(fontfile=str(arial.with_name("arialbd.ttf")))]
    texts = ["0151-03", "Tường xây gạch 200 → vách kính cường lực 12 mm", "Ø200 · ±0.000 · ≥ 2 m²", "日本語 ✓", "", " ", "WWW iii"]
    for f in fonts:
        for s in texts:
            for size in (1.0, 6.5, 22.0):
                assert abs(marker.text_width(f, s, size) - f.text_length(s, size)) < 1e-9, (f.name, s, size)
    assert marker.text_width(fonts[0], "WWW iii", 10) != marker.text_width(fonts[1], "WWW iii", 10)                # hai phông khác nhau: hai bảng riêng
    assert len({f.name for f in fonts}) == len(fonts)                                                               # tên phông là khoá của bảng nhớ: phải khác nhau


# ---- khối lượng phụ kiện (fittings): ca thử ghép từ bàn giao KL-07 ----
import math  # noqa: E402

from lpspec import fittings  # noqa: E402
from lpspec.quantity import K_MM  # noqa: E402

_KL_CFG = fittings.settings({})                                         # mặc định của mô-đun, không phụ thuộc tokens.json
_KL_SCALE = 100


def _kl_run(x0, y0, x1, y1, size="DN50", flow="Chữa cháy", cls="ong", layer="MEP-F-SPK", net=0):
    """Một tuyến như takeoffview.runs_of trả về; mét theo tỉ lệ 1/100."""
    return {"layer": layer, "cls": cls, "flow": flow, "code": "", "size": size, "m": math.dist((x0, y0), (x1, y1)) * K_MM / 1000 * _KL_SCALE, "line": [x0, y0, x1, y1], "net": net}


def _kl_kinds(items):
    return sorted(it["kind"] for it in items)


def _kl_bend(turn_deg, size2="DN50"):
    """Hai tuyến gặp nhau ở gốc, tuyến sau quay `turn_deg` so với tuyến trước."""
    a = math.radians(turn_deg)
    return [_kl_run(-100, 0, 0, 0), _kl_run(0, 0, 100 * math.cos(a), 100 * math.sin(a), size=size2)]


def test_elbow_angle_classes_split_at_the_thresholds():
    """Ngưỡng thẳng 8°, dung sai co 12°: 44° và 46° đều là co 45; 57 | 58 và 77 | 78 là hai bên ranh; 7 | 9 là hai bên ngưỡng thẳng."""
    for deg, want in ((44, ["co 45°"]), (46, ["co 45°"]), (57, ["co 45°"]), (58, ["co góc khác"]), (77, ["co góc khác"]), (78, ["co 90°"]), (90, ["co 90°"]),
                      (102, ["co 90°"]), (103, ["co góc khác"]), (7, []), (9, ["co góc khác"]), (0, [])):
        items, _ends = fittings.items_of(_kl_bend(deg), _KL_CFG)
        assert _kl_kinds(items) == want, (deg, _kl_kinds(items))
        if want:
            assert abs(items[0]["angle"] - deg) < 0.2 and items[0]["runs"] == [0, 1] and items[0]["size"] == "DN50" and (items[0]["x"], items[0]["y"]) == (0.0, 0.0)
    # luật SAI "góc dưới 45 là thẳng" sẽ tách 44 và 46: ca này phải thấy cả hai cùng một loại
    assert _kl_kinds(fittings.items_of(_kl_bend(44), _KL_CFG)[0]) == _kl_kinds(fittings.items_of(_kl_bend(46), _KL_CFG)[0])


def test_straight_joint_is_not_a_fitting_but_a_size_change_is_a_reducer():
    same = [_kl_run(-100, 0, 0, 0), _kl_run(0, 0, 100, 0)]
    assert fittings.items_of(same, _KL_CFG)[0] == []
    items, _ = fittings.items_of([_kl_run(-100, 0, 0, 0, size="DN50"), _kl_run(0, 0, 100, 0, size="DN40")], _KL_CFG)
    assert _kl_kinds(items) == ["côn"] and items[0]["size"] == "DN50 / DN40" and items[0]["runs"] == [0, 1]
    # cỡ chưa đọc được thì không bịa côn
    assert fittings.items_of([_kl_run(-100, 0, 0, 0), _kl_run(0, 0, 100, 0, size=fittings.UNSIZED)], _KL_CFG)[0] == []
    assert fittings.items_of([_kl_run(-100, 0, 0, 0, size="rộng 550", cls="ong_gio"), _kl_run(0, 0, 100, 0, size="rộng 600", cls="ong_gio")], _KL_CFG)[0] == []


def test_elbow_with_size_change_gives_one_elbow_and_one_reducer():
    items, _ = fittings.items_of(_kl_bend(90, size2="DN40"), _KL_CFG)
    assert _kl_kinds(items) == ["co 90°", "côn"] and {it["size"] for it in items} == {"DN50 / DN40"}


def test_tee_from_branch_end_on_main_body_and_reducing_tee_is_counted_once():
    main = _kl_run(0, 0, 200, 0, size="DN100")
    items, ends = fittings.items_of([main, _kl_run(100, 0, 100, 80, size="DN50")], _KL_CFG)
    assert _kl_kinds(items) == ["tê thu"] and items[0]["size"] == "DN100" and items[0]["size2"] == "DN50" and items[0]["runs"] == [0, 1]
    assert (items[0]["x"], items[0]["y"]) == (100.0, 0.0) and len(ends) == 3                      # ba đầu cụt: hai đầu ống chính, một đầu nhánh
    assert _kl_kinds(fittings.items_of([main, _kl_run(100, 0, 100, 80, size="DN100")], _KL_CFG)[0]) == ["tê"]
    # hai nhánh đối nhau trên cùng điểm: chữ thập, không phải hai tê
    assert _kl_kinds(fittings.items_of([main, _kl_run(100, 0, 100, 80), _kl_run(100, 0, 100, -80)], _KL_CFG)[0]) == ["chữ thập"]
    # nhánh chạm sát ĐẦU ống chính là co, không phải tê
    assert _kl_kinds(fittings.items_of([main, _kl_run(200, 0, 200, 80, size="DN100")], _KL_CFG)[0]) == ["co 90°"]


def test_arc_drawn_as_short_pieces_is_one_elbow_but_an_s_offset_keeps_two():
    p = [(0.0, 0.0)]
    for deg in (30, 60, 90):
        p.append((p[-1][0] + 4 * math.cos(math.radians(deg)), p[-1][1] + 4 * math.sin(math.radians(deg))))
    arc = [_kl_run(-100, 0, 0, 0), *(_kl_run(*a, *b) for a, b in zip(p, p[1:])), _kl_run(*p[-1], p[-1][0], p[-1][1] + 100)]
    items, _ = fittings.items_of(arc, _KL_CFG)
    assert _kl_kinds(items) == ["co 90°"] and abs(items[0]["angle"] - 90) < 0.2 and items[0]["runs"] == [0, 1, 2, 3, 4] and "gộp" in items[0]["note"]
    s_offset = [_kl_run(-100, 0, 0, 0), _kl_run(0, 0, 3, 3), _kl_run(3, 3, 103, 3)]
    assert _kl_kinds(fittings.items_of(s_offset, _KL_CFG)[0]) == ["co 45°", "co 45°"]
    # đoạn giữa dài hơn chain_pt thì không gộp: ba đoạn 30° là ba co góc khác
    long_arc = [_kl_run(-100, 0, 0, 0), _kl_run(0, 0, 40 * math.cos(math.radians(30)), 40 * math.sin(math.radians(30))), _kl_run(40 * math.cos(math.radians(30)), 40 * math.sin(math.radians(30)), 40 * math.cos(math.radians(30)), 40 * math.sin(math.radians(30)) + 100)]
    assert _kl_kinds(fittings.items_of(long_arc, _KL_CFG)[0]) == ["co góc khác", "co góc khác"]


def test_gap_left_by_a_dropped_arc_still_makes_an_elbow_when_the_ends_face_each_other():
    items, _ = fittings.items_of([_kl_run(-100, 0, -5, 0), _kl_run(0, 5, 0, 100)], _KL_CFG)
    assert _kl_kinds(items) == ["co 90°"] and (items[0]["x"], items[0]["y"]) == (0.0, 0.0)
    # hai đầu gần nhau nhưng quay LƯNG vào nhau: không phải co
    assert fittings.items_of([_kl_run(0, 0, 100, 0), _kl_run(5, 5, 5, 100)], _KL_CFG)[0] == []
    # khe rộng hơn gap_pt: hai ống rời nhau
    assert fittings.items_of([_kl_run(-100, 0, -10, 0), _kl_run(0, 10, 0, 100)], _KL_CFG)[0] == []
    # thẳng hàng cách một khe (chỗ đặt van): nối thẳng, khác cỡ mới ra côn
    assert fittings.items_of([_kl_run(-100, 0, -4, 0), _kl_run(4, 0, 100, 0)], _KL_CFG)[0] == []
    assert _kl_kinds(fittings.items_of([_kl_run(-100, 0, -4, 0), _kl_run(4, 0, 100, 0, size="DN40")], _KL_CFG)[0]) == ["côn"]


def test_duct_centerlines_stopping_at_the_edge_still_meet_at_tee_and_elbow():
    mm = K_MM * _KL_SCALE                                                # mm thật của một điểm: 35,3
    w_main, w_br = 600 / mm, 300 / mm                                # 17 pt và 8,5 pt
    duct = dict(flow="HVAC · ống gió", cls="ong_gio", layer="MEP-M-S-DUCT-50")
    main = _kl_run(0, 0, 400, 0, size="600x400", **duct)
    items, _ = fittings.items_of([main, _kl_run(200, w_main / 2, 200, 150, size="300x300", **duct)], _KL_CFG)
    assert _kl_kinds(items) == ["tê thu"] and items[0]["size"] == "600x400" and items[0]["size2"] == "300x300"
    assert (items[0]["x"], items[0]["y"]) == (200.0, 0.0)                                                # tê đặt trên tim ống chính, không ở giữa khe
    # co đổi cỡ: tim hai bên dừng trước góc một nửa bề rộng ống kia, khe 14,2 pt lớn hơn gap_pt nhưng trong tầm bề rộng; ra co và côn, đặt ở góc
    w_main, w_br = 800 / mm, 600 / mm                                # 22,7 pt và 17 pt
    corner = [_kl_run(0, 0, 200 - w_br / 2, 0, size="800x400", **duct), _kl_run(200, w_main / 2, 200, 150, size="600x300", **duct)]
    items, _ = fittings.items_of(corner, _KL_CFG)
    assert _kl_kinds(items) == ["co 90°", "côn"] and {it["size"] for it in items} == {"800x400 / 600x300"} and abs(items[0]["x"] - 200) < 0.5 and abs(items[0]["y"]) < 0.5
    # ống nước không có bề rộng: cùng khoảng cách đó (14,2 pt, hơn gap_pt) là hai ống rời nhau
    assert fittings.items_of([_kl_run(0, 0, 200 - w_br / 2, 0), _kl_run(200, w_main / 2, 200, 150)], _KL_CFG)[0] == []


def test_runs_of_different_flows_or_classes_never_connect():
    main = _kl_run(0, 0, 200, 0, size="DN100")
    assert fittings.items_of([main, _kl_run(100, 0, 100, 80, flow="Cấp nước")], _KL_CFG)[0] == []
    assert fittings.items_of([main, _kl_run(100, 0, 100, 80, cls="ong_gio", size="300x300")], _KL_CFG)[0] == []


def test_flex_duct_by_layer_and_by_short_stub_at_an_air_terminal():
    duct = dict(flow="HVAC · ống gió", cls="ong_gio")
    runs = [_kl_run(0, 0, 200, 0, size="600x400", layer="MEP-M-S-DUCT-50", **duct),
            _kl_run(100, 0, 100, 20, size="200x200", layer="MEP-M-S-DUCT-50", **duct),                   # cụt 20 pt = 0,7 m, đầu ở (100, 20)
            _kl_run(300, 0, 320, 15, size="Ø200", layer="MEP-M-FLEX-DUCT", **duct), _kl_run(320, 15, 340, 30, size="Ø200", layer="MEP-M-FLEX-DUCT", **duct),
            _kl_run(0, 200, 150, 200, size="300x300", layer="MEP-M-S-DUCT-50", **duct)]                    # cụt nhưng dài 5,3 m: không phải ống mềm
    dem = [{"name": "Miệng gió có ghi cỡ và tên", "sheet": "AIR TERMINAL", "pts": [[100, 40, "", 1], [150, 215, "", 1]]}]
    items, ends = fittings.items_of(runs, _KL_CFG)
    f = fittings.flex_of(runs, ends, dem, _KL_CFG)
    by = {it["kind"]: it for it in f["items"]}
    assert set(by) == {fittings.FLEX_LAYER, fittings.FLEX_TERMINAL} and len(f["items"]) == 2
    assert by[fittings.FLEX_LAYER]["runs"] == [2, 3] and by[fittings.FLEX_LAYER]["assumed"] is False and abs(by[fittings.FLEX_LAYER]["m"] - runs[2]["m"] - runs[3]["m"]) < 1e-3
    assert by[fittings.FLEX_TERMINAL]["runs"] == [1] and by[fittings.FLEX_TERMINAL]["assumed"] is True and (by[fittings.FLEX_TERMINAL]["x"], by[fittings.FLEX_TERMINAL]["y"]) == (100.0, 20.0)
    # không có nhãn miệng gió và không có lớp ống mềm: không đếm, ghi chưa đo
    none = fittings.flex_of(runs[:2] + runs[4:], ends, [], _KL_CFG)
    assert none["items"] == [] and "chưa đo" in none["note"]


def test_insulation_metres_are_measured_but_area_needs_size_and_thickness():
    cold = dict(flow="HVAC · nước lạnh", cls="ong", layer="MEP-M-CHILLED F-25")
    ten_m = 10 / (K_MM / 1000 * _KL_SCALE)                               # số điểm cho 10 m ở 1/100
    rows = fittings.insulation_of([_kl_run(0, 0, ten_m, 0, size="DN50", **cold), _kl_run(0, 10, ten_m, 10, size=fittings.UNSIZED, **cold),
                                   _kl_run(0, 20, ten_m, 20, size="600x400", flow="HVAC · ống gió", cls="ong_gio", layer="MEP-M-S-DUCT-50"),
                                   _kl_run(0, 30, ten_m, 30, size="600x400", flow="HVAC · ống gió", cls="ong_gio", layer="MEP-M-E-DUCT-50"),
                                   _kl_run(0, 40, ten_m, 40, size="Ø9.5/15.9", flow="HVAC · VRV / gas lạnh", cls="ong", layer="MEP-M-REFRIGERANT-35R")], _KL_CFG)
    by = {(r["name"], r["size"]): r for r in rows}
    assert set(by) == {("Nước lạnh", "DN50"), ("Nước lạnh", fittings.UNSIZED), ("Ống gió cấp, gió tươi", "600x400"), ("Gas lạnh", "Ø9.5/15.9")}      # ống gió hút không bảo ôn
    r = by[("Nước lạnh", "DN50")]
    assert abs(r["m"] - 10) < 1e-6 and abs(r["bare_m2"] - math.pi * 0.0603 * 10) < 0.01 and r["m2"] is None and "độ dày" in r["reason"]     # số ghi làm tròn 2 chữ số
    assert by[("Nước lạnh", fittings.UNSIZED)]["bare_m2"] is None and "cỡ" in by[("Nước lạnh", fittings.UNSIZED)]["reason"]
    assert abs(by[("Ống gió cấp, gió tươi", "600x400")]["bare_m2"] - 2 * (0.6 + 0.4) * 10) < 0.01
    assert abs(by[("Gas lạnh", "Ø9.5/15.9")]["bare_m2"] - math.pi * (0.0095 + 0.0159) * 10) < 0.01
    thick = fittings.settings({"fittings": {"insulation": [{"name": "Nước lạnh", "flows": ["HVAC · nước lạnh"], "cls": "ong", "thickness_mm": 25}]}})
    r = fittings.insulation_of([_kl_run(0, 0, ten_m, 0, size="DN50", **cold)], thick)[0]
    assert abs(r["m2"] - math.pi * (0.0603 + 0.05) * 10) < 0.01 and r["reason"] == "" and r["thickness_mm"] == 25
    # độ dày 0 hoặc bỏ luật thì diện tích ngoài không được bịa
    assert fittings.insulation_of([_kl_run(0, 0, ten_m, 0, size="DN50", **cold)], fittings.settings({"fittings": {"insulation": []}})) == []


def test_riser_metres_need_a_floor_height_from_the_profile():
    dem = [{"name": "Ống đứng · CW", "sheet": "", "pts": [[10, 10, "CW-01", 1], [50, 10, "CW-02", 1], [50, 10, "CW-02", 1]]}, {"name": "Van gió chỉnh tay VCD", "sheet": "DUCT ACCESSORY", "pts": [[1, 1, "", 1]]}]
    r = fittings.risers_of(dem, 3, _KL_CFG)
    assert len(r) == 1 and r[0]["n"] == 2 and r[0]["tags"] == ["CW-01", "CW-02"] and r[0]["m"] is None and "chưa đo" in r[0]["reason"]
    r = fittings.risers_of(dem, 3, fittings.settings({"fittings": {"riser": {"floor_height_mm": 3300}}}))
    assert abs(r[0]["m"] - 2 * 3.3 * 3) < 1e-6 and r[0]["reason"] == ""


def test_floors_come_from_config_then_levels_then_default_one():
    assert fittings.floors_of("M-101", "12-20 & 22-24", _KL_CFG) == {"n": 1, "source": "mac_dinh", "levels": "12-20 & 22-24"}
    lv = fittings.settings({"fittings": {"floors": {"from_levels": True}}})
    assert fittings.floors_of("M-101", "12-20 & 22-24", lv)["n"] == 12 and fittings.floors_of("M-101", "", lv)["n"] == 1
    assert fittings.floors_of("M-101", "23", fittings.settings({"fittings": {"floors": {"by_sheet": {"M-101": 5}}}})) == {"n": 5, "source": "cau_hinh", "levels": "23"}
    assert [fittings.floors_from_levels(s) for s in ("11,12,14,16,20", "22M", "23; 23", "11 & 12-20 & 22-24; 11", "2,3,4,5", "")] == [5, 1, 1, 13, 4, 1]


def test_totals_pair_sheets_and_multiply_floors_and_boq_rows_have_no_revit_ids():
    cfg = fittings.settings({"fittings": {"floors": {"by_sheet": {"R-101": 3}}}})
    runs = [_kl_run(0, 0, 200, 0, size="DN100"), _kl_run(100, 0, 100, 80, size="DN50"), _kl_run(200, 0, 200, 80, size="DN100")]
    old = fittings.of_sheet(runs, "R-101", "old", "Chữa cháy", [], "10-12", cfg)
    new = fittings.of_sheet(runs[:2], "R-101", "new", "Chữa cháy", [], "10-12", cfg)
    lone = fittings.of_sheet(runs, "R-102", "new", "Chữa cháy", [], "13", cfg)
    assert old["by_kind"] == {"co 90°": 1, "tê thu": 1} and old["floors"] == {"n": 3, "source": "cau_hinh", "levels": "10-12"} and lone["floors"]["n"] == 1
    tot = fittings.totals([old, new, lone], {"old": {"R-101": {}}, "new": {"R-101": {}, "R-102": {}}})
    by = {(r["kind"], r["size"]): r for r in tot["fittings"]}
    tee = by[("tê thu", "DN100 / DN50")]
    assert (tee["old"], tee["new"], tee["paired_old"], tee["paired_new"]) == (1, 2, 1, 1) and (tee["old_x"], tee["new_x"], tee["paired_new_x"]) == (3, 4, 3)
    elbow = by[("co 90°", "DN100")]
    assert (elbow["old"], elbow["new"], elbow["paired_new"], elbow["old_x"]) == (1, 1, 0, 3)
    rows = fittings.boq_rows([old, new, lone], "old", {"R-101": {"levels": "10-12"}}, 7)
    assert [r["rowIndex"] for r in rows] == [7, 8] and all(r["elementIds"] == [] and r["typeOfItem"] == "PIPE FITTING" and r["quantity"] == 1 for r in rows)
    assert all("× 3 tầng = 3" in r["remark"] and r["codeFloor"] == "10-12" for r in rows) and {r["codeSize"] for r in rows} == {"DN100", "DN100 / DN50"}
    assert "co 1 · tê 2 · côn 0" in fittings.summary(tot, "new")
    assert all("elementIds" in r for r in rows) and fittings.KIND_SHEET["ong_gio"] == "DUCT FITTING" and fittings.MENU["PIPE FITTING"] == 10


def test_service_fittings_gives_totals_or_one_sheet_and_names_what_is_missing():
    """Phụ kiện qua service và REST: không ghi tờ thì trả bảng tổng và ngưỡng; ghi tờ thì trả từng phụ kiện; kết quả dựng bằng bản cũ,
    tờ không có, bộ sai tên, khoá tờ có ký tự đi ra ngoài thư mục đều báo lỗi có mã, không ném lỗi trần."""
    import tempfile

    from fastapi.testclient import TestClient

    from lpspec import api, service
    old_out = service.OUT_DIR
    with tempfile.TemporaryDirectory() as tmp:
        job = Path(tmp) / "thu-pk"
        (job / "tuyen" / "new").mkdir(parents=True)
        (job / "job.json").write_text("{}", encoding="utf-8")
        row = {"flow": "Thoát nước", "cls": "ong", "kind": "tê thu", "size": "DN80 / DN50", "old": 30.0, "new": 32.0}
        (job / "quantity.json").write_text(json.dumps({"fittings": {"fittings": [row], "flex": [], "insulation": [], "risers": [], "floors": {}},
                                                       "fittings_params": {"short_mm": 300.0}, "fittings_sheets": {"new": {"P-105": {"tê thu": 16}}}}), encoding="utf-8")
        (job / "tuyen" / "new" / "P-105.json").write_text(json.dumps({"key": "P-105", "phu_kien": {"items": [{"kind": "tê thu", "x": 10.0, "y": 20.0, "runs": [1, 2]}], "floors": 1}}), encoding="utf-8")
        (job / "tuyen" / "new" / "P-CU.json").write_text(json.dumps({"key": "P-CU", "runs": []}), encoding="utf-8")       # tờ dựng bằng bản cũ: chưa có phu_kien
        old_job = Path(tmp) / "thu-cu"
        old_job.mkdir()
        (old_job / "job.json").write_text("{}", encoding="utf-8")
        (old_job / "quantity.json").write_text(json.dumps({"rows": []}), encoding="utf-8")
        service.OUT_DIR = Path(tmp)
        try:
            tot = service.fittings("thu-pk")
            assert tot["totals"]["fittings"][0]["new"] == 32.0 and tot["params"]["short_mm"] == 300.0 and tot["sheets"]["new"]["P-105"]["tê thu"] == 16
            assert service.fittings("thu-pk", "P-105")["items"][0]["runs"] == [1, 2]
            for args, code, word in ((("thu-cu",), "not_ready", "khoi-luong"), (("thu-pk", "P-999"), "not_found", "P-105"), (("thu-pk", "P-CU"), "not_ready", "bản cũ"),
                                     (("thu-pk", "P-105", "giua"), "bad_request", "side"), (("thu-pk", "../quantity"), "not_found", "không có tờ"), (("khong-co",), "not_found", "không có job")):
                try:
                    service.fittings(*args)
                    raise AssertionError(f"{args} phải báo lỗi")
                except service.ServiceError as exc:
                    assert exc.code == code and word in exc.message, (args, exc.code, exc.message)
            web = TestClient(api.app)
            assert web.get("/v1/jobs/thu-pk/phu-kien").json()["data"]["totals"]["fittings"][0]["kind"] == "tê thu"
            assert web.get("/v1/jobs/thu-pk/phu-kien", params={"key": "P-105"}).json()["data"]["floors"] == 1
            r = web.get("/v1/jobs/thu-pk/phu-kien", params={"key": "P-999"})
            assert r.status_code == 404 and r.json()["error"]["code"] == "not_found"
        finally:
            service.OUT_DIR = old_out


def test_compare_run_is_started_and_followed_through_the_core_one_at_a_time():
    """Khởi chạy lượt so sánh qua lõi (trang web, REST /v1 và MCP dùng chung): trả về ngay, trạng thái nằm trên đĩa; đang chạy thì lượt thứ hai bị từ chối;
    xong ghi mã thoát; lệnh hỏng báo failed; tiến trình khởi chạy tắt giữa chừng báo ended; đầu vào sai báo lỗi có mã."""
    import tempfile
    import time as _time

    from fastapi.testclient import TestClient

    from lpspec import api, service
    old_out = service.OUT_DIR
    with tempfile.TemporaryDirectory() as tmp:
        a, b = Path(tmp) / "cu", Path(tmp) / "moi"
        a.mkdir(), b.mkdir()
        out = Path(tmp) / "out"
        out.mkdir()
        service.OUT_DIR = out
        py = sys.executable
        try:
            for args, word in ((("ten sai", str(a), str(b)), "tên job"), (("j1", str(a / "khong"), str(b)), "thư mục bản vẽ cũ"), (("j1", str(a), str(a)), "là một"),
                               (("j1", str(a), str(b), 5, 144, "khong-co-ho-so-nay"), "hồ sơ dự án")):
                try:
                    service.start_compare(*args)
                    raise AssertionError(f"{args} phải báo lỗi")
                except service.ServiceError as exc:
                    assert exc.code == "bad_request" and word in exc.message, (args, exc.message)
            assert not any(out.iterdir())                                                                  # đầu vào sai: chưa tạo thư mục nào
            first = service.start_compare("j1", str(a), str(b), _cmd=[py, "-c", "import time, os; print('bat dau', os.environ['LPSPEC_OUT']); time.sleep(2.5); print('xong')"])
            assert first["state"] == "running" and service.running_compare() == "j1" and service.compare_status("j1")["state"] == "running"
            try:
                service.start_compare("j2", str(a), str(b), _cmd=[py, "-c", "print(1)"])
                raise AssertionError("đang chạy một lượt thì lượt thứ hai phải bị từ chối")
            except service.ServiceError as exc:
                assert exc.code == "busy" and "j1" in exc.message
            web = TestClient(api.app)
            assert web.get("/jobs/j1/status").json()["state"] == "running" and web.get("/v1/jobs/j1/chay").json()["data"]["state"] == "running"
            for _ in range(60):
                if service.compare_status("j1")["state"] != "running":
                    break
                _time.sleep(0.25)
            st = service.compare_status("j1")
            assert st["state"] == "done" and st["exit"] == 0 and str(out) in st["log_tail"] and "xong" in st["log_tail"] and st["seconds"] >= 2.0, st
            assert service.running_compare() == ""
            service.start_compare("j2", str(a), str(b), _cmd=[py, "-c", "import sys; print('LỖI thử'); sys.exit(3)"])
            for _ in range(40):
                if service.compare_status("j2")["state"] != "running":
                    break
                _time.sleep(0.25)
            st = service.compare_status("j2")
            assert st["state"] == "failed" and st["exit"] == 3 and "LỖI thử" in st["log_tail"], st
            (out / "j3").mkdir()
            (out / "j3" / "chay.json").write_text(json.dumps({"state": "running", "pid": 999999, "started": 1.0}), encoding="utf-8")
            assert service.compare_status("j3")["state"] == "ended" and web.get("/jobs/j3/status").json()["state"] == "failed"   # trang web: không còn chạy mà chưa xong là hỏng
            (out / "j4").mkdir()
            assert service.compare_status("j4")["state"] == "unknown"
            (out / "j6").mkdir()                                                                            # số tiến trình còn sống nhưng là của chương trình khác (tạo lúc khác): không phải đang chạy
            (out / "j6" / "chay.json").write_text(json.dumps({"state": "running", "pid": os.getpid(), "proc_started": 1.0, "started": 1.0}), encoding="utf-8")
            assert service.compare_status("j6")["state"] == ("ended" if os.name == "nt" else "running") and service.running_compare() == ""
            import threading
            got = []

            def go(name):
                try:
                    got.append(service.start_compare(name, str(a), str(b), _cmd=[py, "-c", "import time; time.sleep(1.5)"])["state"])
                except service.ServiceError as exc:
                    got.append(exc.code)
            both = [threading.Thread(target=go, args=(n,)) for n in ("j7", "j8")]
            [x.start() for x in both], [x.join() for x in both]
            assert sorted(got) == ["busy", "running"], got                                                  # hai lời gọi cùng lúc: đúng một lượt được chạy
            for _ in range(40):
                if not service.running_compare():
                    break
                _time.sleep(0.25)
            assert not (out / ".chay.khoa").exists() and not list(out.glob("*/chay.json.*.tmp"))
            try:
                service.compare_status("khong-co")
                raise AssertionError("hồ sơ không có phải báo lỗi")
            except service.ServiceError as exc:
                assert exc.code == "not_found"
            r = web.post("/v1/jobs/j5/chay", json={"old": str(a / "khong"), "new": str(b)})
            assert r.status_code == 400 and r.json()["error"]["code"] == "bad_request"
        finally:
            service.OUT_DIR = old_out


def test_every_public_service_function_is_open_through_rest_and_mcp():
    """Một lõi, ba cửa: hàm công khai nào của lpspec.service cũng phải gọi được qua REST và qua MCP. Hàm chỉ để trả tệp hoặc dùng nội bộ thì kê tên ở đây kèm lý do."""
    import re

    core = Path(__file__).resolve().parents[1] / "core" / "lpspec"
    read = lambda name: (core / name).read_text(encoding="utf-8")
    public = re.findall(r"^def ([a-z][a-z0-9_]*)\(", read("service.py"), re.M)
    rest = set(re.findall(r"service\.([a-z_0-9]+)", read("api.py")))
    mcp = set(re.findall(r"service\.([a-z_0-9]+)", read("mcp_server.py")))
    inner = {"job_dir": "kiểm tên và thư mục hồ sơ, các hàm khác gọi", "running_compare": "start_compare gọi", "local_path": "chặn đường dẫn mạng, các hàm khác gọi"}
    rest_only = {"file_path": "trả một tệp qua HTTP", "view_pack_file": "tải tệp zip qua HTTP"}
    assert len(public) >= 24 and set(inner) | set(rest_only) <= set(public), public
    miss_rest = [f for f in public if f not in rest and f not in inner]
    miss_mcp = [f for f in public if f not in mcp and f not in inner and f not in rest_only]
    assert not miss_rest, f"chưa mở qua REST: {miss_rest}"
    assert not miss_mcp, f"chưa mở qua MCP: {miss_mcp}"
    tools = re.findall(r"^def (qltk_[a-z_]+)\(", read("mcp_server.py"), re.M)
    assert len(tools) == len(set(tools)) >= 20, tools


def test_rest_only_answers_this_machine_and_refuses_calls_from_other_web_pages():
    """REST chỉ dành cho người ngồi ở máy: tên máy chủ lạ (tên miền ngoài bị trỏ về 127.0.0.1), nguồn lạ, lời gọi do trang web khác phát ra đều bị từ chối
    trước khi chạm lõi; người dùng tự mở liên kết và chương trình không phải trình duyệt vẫn gọi được."""
    import tempfile

    from fastapi.testclient import TestClient

    from lpspec import api, service
    old_out = service.OUT_DIR
    with tempfile.TemporaryDirectory() as tmp:
        service.OUT_DIR = Path(tmp)
        try:
            web = TestClient(api.app)
            ok = lambda **h: web.get("/v1/steps", headers=h).status_code
            assert ok() == 200 and ok(host="127.0.0.1:8791") == 200 and ok(host="localhost") == 200
            assert ok(host="evil.example") == 403 and ok(host="127.0.0.1.evil.example:8791") == 403
            assert ok(origin="http://evil.example") == 403 and ok(origin="null") == 403 and ok(origin="http://127.0.0.1:8791") == 200
            assert web.get("/v1/steps", headers={"sec-fetch-site": "cross-site", "sec-fetch-mode": "no-cors"}).status_code == 403      # thẻ img, script của trang khác
            assert web.get("/v1/steps", headers={"sec-fetch-site": "cross-site", "sec-fetch-mode": "navigate"}).status_code == 200     # người dùng tự bấm liên kết
            assert web.get("/v1/steps", headers={"sec-fetch-site": "same-origin"}).status_code == 200
            r = web.post("/v1/jobs/j1/chay", json={"old": tmp, "new": tmp}, headers={"sec-fetch-site": "cross-site", "sec-fetch-mode": "no-cors"})
            assert r.status_code == 403 and r.json()["error"]["code"] == "forbidden" and not (Path(tmp) / "j1").exists()                # bị chặn trước khi tạo gì
            assert web.post("/v1/jobs/j1/chay", json={"old": tmp, "new": tmp, "workers": 9999}).status_code in (400, 422)               # số tiến trình có trần
        finally:
            service.OUT_DIR = old_out


def test_network_paths_are_refused_before_touching_the_file_system():
    """Đường dẫn mạng dạng \\\\máy\\thư-mục (kể cả viết bằng dấu / hay mã hoá %5C) bị từ chối trước khi chạm hệ tệp ở mọi cửa: thư mục so sánh, tải tệp
    của hồ sơ, tên trang và đường dẫn trong trang của gói xem. Đặt LPSPEC_ALLOW_UNC thì thư mục so sánh mới được nhận."""
    import tempfile

    from lpspec import service, viewpack
    old_out, old_allow = service.OUT_DIR, os.environ.pop("LPSPEC_ALLOW_UNC", None)
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "out"
        job = root / "j"
        job.mkdir(parents=True)
        (job / "job.json").write_text("{}", encoding="utf-8")
        (job / "a.txt").write_text("x", encoding="utf-8")
        service.OUT_DIR = root
        seen = []
        real = Path.resolve

        def spy(self, *a, **k):
            seen.append(str(self))
            return real(self, *a, **k)
        Path.resolve = spy
        try:
            for bad in ("\\\\may-la\\chia-se", "//may-la/chia-se"):
                try:
                    service.start_compare("j2", bad, tmp)
                    raise AssertionError(f"{bad} phải bị từ chối")
                except service.ServiceError as exc:
                    assert exc.code == "bad_request" and "đường dẫn mạng" in exc.message
            for rel in ("\\\\may-la\\s\\x", "//may-la/s/x", "C:/Windows/win.ini", "/etc/passwd", "../out/j/a.txt"):
                try:
                    service.file_path("j", rel)
                    raise AssertionError(f"{rel} phải bị từ chối")
                except service.ServiceError as exc:
                    assert exc.code == "not_found"
            assert service.file_path("j", "a.txt").name == "a.txt"
            (job / "trang.html").write_text('<img src="%5C%5Cmay-la%5Cs%5Cp.png"><style>a{background:url(\\\\may-la\\s\\q.png)}</style><a href="a.txt">ok</a>', encoding="utf-8")
            plan = viewpack.plan(job, pdf="khong")
            assert set(plan["keep"]) == {"trang.html", "a.txt"}
            for bad in ("\\\\may-la\\s\\trang.html", "C:/x.html", "../j/trang.html", "/trang.html"):
                try:
                    viewpack.plan(job, pages=[bad])
                    raise AssertionError(f"tên trang {bad} phải bị từ chối")
                except ValueError as exc:
                    assert "tương đối" in str(exc)
            remote = [s for s in seen if s.replace("/", "\\").startswith("\\\\")]                          # chuỗi %5C chưa giải mã nằm trong thư mục hồ sơ thì vô hại; chỉ đường dẫn mạng thật mới chạm máy lạ
            assert not remote, remote
            os.environ["LPSPEC_ALLOW_UNC"] = "1"
            assert service.local_path("\\\\may\\thu-muc", "thư mục") == "\\\\may\\thu-muc"
        finally:
            Path.resolve = real
            service.OUT_DIR = old_out
            os.environ.pop("LPSPEC_ALLOW_UNC", None)
            if old_allow is not None:
                os.environ["LPSPEC_ALLOW_UNC"] = old_allow


def test_view_pack_takes_files_the_pages_load_by_names_built_at_run_time():
    """Trang ghép tên tệp lúc chạy ('data/pair_' + id + '.js', chuỗi mẫu `tuyen/${key}.html`) thì tên không nằm nguyên trong trang: gói phải lấy mọi tệp
    khớp mẫu, không thì người nhận bấm vào là báo không nạp được. Mẫu đi ra ngoài hồ sơ bị bỏ. Lượt dựng hỏng giữa chừng không được khoá gói."""
    import shutil
    import tempfile

    from lpspec import viewpack
    assert viewpack.patterns("s = {src: 'data/pair_' + encodeURIComponent(id) + '.js'}") == ["data/pair_*.js"]
    assert viewpack.patterns('v.src = `tuyen/${encodeURIComponent(key)}.html${f || (a ? "#" + b : "")}`') == ["tuyen/*.html"]
    assert viewpack.patterns('el("a", {href: `${D.key}-${s}.dwg`}); h = D.key + ".pdf"') == ["*.pdf", "*-*.dwg"]
    assert viewpack.patterns("x = '../' + a + '.js'; y = `C:/${a}.png`; z = `chấm thêm ${k} ${x},${y}`; t = 'a' + b") == []
    with tempfile.TemporaryDirectory() as tmp:
        job = Path(tmp) / "thu-ghep"
        for d in ("data", "tuyen", "khac"):
            (job / d).mkdir(parents=True)
        (job / "bao-cao.html").write_text("<script>function mo(id){ nap('data/pair_' + encodeURIComponent(id) + '.js') }</script><a href='khoi-luong.html'>khối lượng</a>", encoding="utf-8")
        (job / "khoi-luong.html").write_text('<script>function open(key){ $("view").src = `tuyen/${encodeURIComponent(key)}.html${f ? "#" + f : ""}` }</script>', encoding="utf-8")
        for i in (1, 2, 3):
            (job / "data" / f"pair_{i}.js").write_text("window.__lpPair()", encoding="utf-8")
        (job / "data" / "khac.js").write_text("x", encoding="utf-8")                                     # không khớp mẫu pair_*: không ai trỏ tới
        (job / "tuyen" / "P-105.html").write_text('<a href="P-105.pdf">PDF</a>', encoding="utf-8")
        (job / "tuyen" / "P-105.pdf").write_bytes(b"x" * 10)
        (job / "khac" / "pair_9.js").write_text("x", encoding="utf-8")                                   # cùng tên mẫu nhưng ở thư mục khác
        p = viewpack.plan(job, pdf="khong")
        assert set(p["keep"]) == {"bao-cao.html", "khoi-luong.html", "data/pair_1.js", "data/pair_2.js", "data/pair_3.js", "tuyen/P-105.html"}, sorted(p["keep"])
        assert set(p["omit"]) == {"tuyen/P-105.pdf"}
        out = Path(tmp) / "goi"
        real = shutil.copy2

        def hong(src, dst, *a, **k):
            if str(src).endswith("pair_2.js"):
                raise PermissionError("tệp đang mở ở chương trình khác")
            return real(src, dst, *a, **k)
        shutil.copy2 = hong
        try:
            viewpack.build(job, out=out, pdf="khong")
            raise AssertionError("lượt dựng phải hỏng")
        except PermissionError:
            pass
        finally:
            shutil.copy2 = real
        assert (out / "goi-xem.json").is_file() and not out.with_name("goi-xem.zip").exists()           # đã đánh dấu là gói của mình, không để lại zip
        info = viewpack.build(job, out=out, pdf="khong")                                                  # lượt sau dựng đè được
        assert info["files"] == 6 and (out / "data" / "pair_3.js").is_file() and not list(Path(tmp).glob("*.tmp"))


def test_mcp_tools_do_not_wipe_answers_on_an_empty_dict_and_codex_block_cut_keeps_other_tables():
    """Hai chỗ dễ làm mất dữ liệu của người dùng: công cụ MCP nhận answers={} phải coi là đọc, không ghi đè; gỡ khối của skill trong config.toml
    chỉ được cắt hai bảng của mình, kể cả khi chương trình chủ ghi một bảng khác lọt vào giữa hai dòng đánh dấu."""
    import importlib.util
    import tomllib

    from lpspec import mcp_server, service
    calls = []
    keep_read, keep_save = service.electrical_answers, service.save_electrical_answers
    service.electrical_answers = lambda job: calls.append(("doc", job)) or {}
    service.save_electrical_answers = lambda job, a: calls.append(("ghi", job, a)) or {}
    try:
        mcp_server.qltk_electrical_answers("j", {})
        mcp_server.qltk_electrical_answers("j")
        mcp_server.qltk_electrical_answers("j", {"cao_do": 2700})
    finally:
        service.electrical_answers, service.save_electrical_answers = keep_read, keep_save
    assert [c[0] for c in calls] == ["doc", "doc", "ghi"], calls
    spec = importlib.util.spec_from_file_location("gan_mcp2", Path(__file__).resolve().parents[1] / "scripts" / "gan_mcp.py")
    gm = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gm)
    block = gm.toml_block(gm.server())
    mixed = 'model = "x"\n\n' + block.replace(gm.TOML_CLOSE, '[projects."d:/x"]\ntrust_level = "trusted"\n' + gm.TOML_CLOSE) + '\n[mcp_servers.khac]\ncommand = "a"\n'
    cut = tomllib.loads(gm.toml_cut(mixed))
    assert cut == {"model": "x", "projects": {"d:/x": {"trust_level": "trusted"}}, "mcp_servers": {"khac": {"command": "a"}}}, cut
    assert gm.same_but_ours(tomllib.loads(mixed), cut, "mcp_servers")
    assert not gm.same_but_ours(tomllib.loads(mixed), {"model": "x", "mcp_servers": {"khac": {"command": "a"}}}, "mcp_servers")    # mất bảng projects: phải bị coi là đổi mục khác
    no_close = 'a = 1\n\n' + block.replace(gm.TOML_CLOSE + "\n", "") + '[khac]\nb = 2\n'
    assert tomllib.loads(gm.toml_cut(no_close)) == {"a": 1, "khac": {"b": 2}}                               # mất dòng đóng vẫn gỡ đúng hai bảng của mình
    assert gm.server()["args"][0] == "-P"                                                                    # không nạp mô-đun từ thư mục chương trình AI đang đứng


# ---- bộ shop chữa cháy và ACMV (mep_shop): ca thử ghép từ bàn giao DI-13 ----
MEP_K = 0.352778 * 100                                  # mm thật của một điểm PDF ở tỉ lệ 1:100
MEP_PAGE = (2384, 1684)


def _mep_run(x0, y0, x1, y1, size, flow, cls, code="", layer="", net=0):
    return {"layer": layer, "cls": cls, "flow": flow, "code": code, "size": size, "m": round(math.hypot(x1 - x0, y1 - y0) * MEP_K / 1000, 4), "line": [x0, y0, x1, y1], "net": net}


def _mep_fp_data() -> dict:
    fp = lambda *a, **kw: _mep_run(*a, flow="Chữa cháy", cls="ong", code="FP", **kw)
    return {"scale": 100, "group": "Chữa cháy",
            "runs": [fp(400, 400, 800, 400, "DN25", layer="MEP-F-SPK-25"), fp(800, 400, 1000, 400, "DN32", layer="MEP-F-SPK-32"), fp(400, 400, 400, 900, "DN50", layer="MEP-F-SPK-80"),
                     fp(1200, 600, 1200, 800, "chưa gắn cỡ", layer="MEP-F-SPK-25"), fp(200, 200, 300, 300, "DN25", layer="MEP-F-SPK-25"), fp(400, 700, 800, 700, "DN25", layer="MEP-F-N-DRAIN-50")],
            "dem": [{"name": "Đầu phun, ký hiệu tô đặc", "sheet": "SPRINKLERS", "pts": [[500, 400, "", 1], [600, 400, "", 1], [700, 400, "", 1], [900, 402, "", 1]]},
                    {"name": "Đầu phun, ký hiệu rỗng", "sheet": "SPRINKLERS", "pts": [[500, 700, "", 1], [700, 700, "", 1]]},
                    {"name": "Tủ, họng chữa cháy FH", "sheet": "MECHANICAL EQUIPMENT", "pts": [[420, 820, "", 1]]}]}


def _mep_acmv_data() -> dict:
    duct = lambda *a, **kw: _mep_run(*a, flow="HVAC · ống gió", cls="ong_gio", **kw)
    return {"scale": 100, "group": "HVAC",
            "runs": [duct(400, 400, 900, 400, "450x200", code="RAD", layer="MEP-M-R-DUCT-50"), duct(900, 400, 900, 700, "rộng 100", code="SAD", layer="MEP-M-S-DUCT-50"),
                     _mep_run(1000, 300, 1000, 900, "DN25", "HVAC · nước lạnh", "ong", "CHWS", "MEP-M-CHILLED F-25"), _mep_run(1020, 300, 1020, 900, "DN25", "HVAC · nước lạnh", "ong", "CHWR", "MEP-M-CHILLED R-25"),
                     _mep_run(1200, 300, 1200, 500, "DN25", "HVAC · nước ngưng", "ong", "CD", "MEP-M-CONDENSATE-25D"), _mep_run(1300, 300, 1300, 500, "Ø15.9/28.6", "HVAC · VRV / gas lạnh", "ong", "", "SPE_M-GAS"),
                     _mep_run(1400, 300, 1400, 500, "DN20", "HVAC · ống nước (nhãn không ghi hệ)", "ong", "", "P-PIPE")],
            "dem": [{"name": "FCU / dàn lạnh · FCU", "sheet": "MECHANICAL EQUIPMENT", "pts": [[600, 700, "FCU-01", 1]]},
                    {"name": "Van chặn lửa FD", "sheet": "DUCT ACCESSORY", "pts": [[700, 400, "", 1]]}]}


def _mep_build(tmp, data, disc, name, opts=None, nen=None, axes=None, walls=None, title="Mặt bằng tầng 5 / Level 5 plan"):
    from lpspec import mep_shop
    path = Path(tmp) / name
    return mep_shop.build(path, data, MEP_PAGE, {"no": "S-1", "title": title}, disc, opts, nen, axes, walls), path


def test_mep_shop_rules_pick_system_layer_weight_and_label_text():
    """Hệ theo luồng và loại tuyến; lớp theo mã trên nhãn rồi tên lớp gốc; nét đậm theo cỡ; ống gió đọc bề rộng từ cỡ; tuyến chưa gắn cỡ không có nhãn."""
    from lpspec import mep_shop as ms
    fp, acmv = ms.shop_cfg("fp"), ms.shop_cfg("acmv")
    run = lambda **kw: {"flow": "Chữa cháy", "cls": "ong", "code": "FP", "layer": "MEP-F-SPK-25", "size": "DN25", **kw}
    assert ms.system_of(run(), fp["d"]) == "FP" and ms.system_of(run(flow="HVAC · ống gió"), fp["d"]) == "OTHER"        # luồng lạ: hệ chưa xếp, không bỏ lặng
    assert ms.system_of({"flow": "HVAC · ống gió", "cls": "ong_gio", "code": "", "layer": "", "size": ""}, acmv["d"]) == "DUCT"
    assert ms.system_of({"flow": "HVAC · ống gió", "cls": "ong", "code": "", "layer": "", "size": ""}, acmv["d"]) == "OTHER"   # đúng luồng nhưng sai loại tuyến
    fp_sys, duct_sys = fp["d"]["systems"][0], acmv["d"]["systems"][0]
    assert ms.layer_of(run(), fp_sys) == "NTC-F-SPRINKLER" and ms.layer_of(run(layer="MEP-F-N-DRAIN-50"), fp_sys) == "NTC-F-DRAIN"
    assert ms.layer_of({"code": "rad", "layer": "x"}, duct_sys) == "NTC-M-RETURN AIR" and ms.layer_of({"code": "", "layer": "x"}, duct_sys) == "NTC-M-SUPPLY AIR"
    assert [ms.pipe_weight(z, fp) for z in ("DN25", "DN32", "DN50", "DN80", "DN150", ms.UNSIZED, "Ø15.9/28.6")] == [0.30, 0.45, 0.45, 0.60, 0.80, 0.30, 0.45]
    assert (ms.duct_width("450x200"), ms.duct_width("rộng 100"), ms.duct_width(ms.UNSIZED), ms.duct_width("DN25x")) == (450, 100, None, None)
    text = lambda **kw: ms.size_text({"size": "DN25", "code": "", "cls": "ong", **kw}, acmv)
    assert text() == "DN25" and text(code="CHWS") == "CHWS - DN25" and text(code="RAD", size="450x200", cls="ong_gio") == "RAD 450x200"
    assert text(size="rộng 100", cls="ong_gio") == "W100 (ĐO)" and text(size=ms.UNSIZED) == "" and ms.size_text({"size": "DN25", "code": "FP", "cls": "ong"}, fp) == "DN25"
    try:
        ms.shop_cfg("dien")
        raise AssertionError("bộ môn lạ phải bị từ chối")
    except KeyError as exc:
        assert "fp" in str(exc) and "acmv" in str(exc)
    assert ms.shop_cfg("fp", {"label_min_mm": 99})["label_min_mm"] == 99 and ms.shop_cfg("fp")["run_gap_mm"] == 20         # ngưỡng chung thừa hưởng từ electrical.shop


def test_mep_shop_attach_nodes_locate_marks_and_label_placement_follow_the_rules():
    """Điểm bám tuyến gần nhất trong tầm; kích thước định vị ra trục hoặc mặt tường gần nhất trong tầm; nhãn không đè nhãn, chữ không lộn ngược."""
    from lpspec import electrical_shop as es, mep_shop as ms
    runs = [{"hor": True, "line": 1000.0, "lo": 0.0, "hi": 5000.0, "nodes": [0.0, 5000.0]}, {"hor": True, "line": 1100.0, "lo": 0.0, "hi": 5000.0, "nodes": [0.0, 5000.0]}]
    assert ms.attach_nodes(runs, [(2000.0, 1090.0), (2500.0, 1500.0), (6000.0, 1000.0)], 150.0) == 1            # gần tuyến thứ hai hơn; điểm xa 500 mm và điểm ngoài đầu tuyến không bám
    assert runs[1]["nodes"] == [0.0, 2000.0, 5000.0] and runs[0]["nodes"] == [0.0, 5000.0]
    axes = ({"A": ((1000.0, 0.0), (1000.0, 9000.0))}, {"1": ((0.0, 7000.0), (9000.0, 7000.0))})
    faces = es.split_faces([((1800.0, 0.0), (1800.0, 3000.0))], 800)
    near = ms.locate_marks((2500.0, 2000.0), axes, faces, 6000.0, 300.0)
    assert near == {"x": (1800.0, 2500.0), "y": (7000.0, 2000.0)}                                              # mặt tường gần hơn trục A; trục ngang ở 5000 mm vẫn trong tầm
    assert ms.locate_marks((1100.0, 2000.0), axes, None, 6000.0, 300.0)["x"] is None                          # sát trục (100 mm): không ghi
    assert ms.locate_marks((20000.0, 2000.0), axes, None, 6000.0, 300.0) == {"x": None, "y": (7000.0, 2000.0)}  # ngoài tầm theo x
    taken = []
    seg = {"a": (0.0, 0.0), "b": (10000.0, 0.0)}
    first, second = ms.place_label(seg, 1000.0, 200.0, taken), ms.place_label(seg, 1000.0, 200.0, taken)
    assert first[0] != second[0] and len(taken) == 2 and first[1] == 0.0                                       # nhãn thứ hai tránh chỗ nhãn đầu
    back = ms.place_label({"a": (10000.0, 0.0), "b": (0.0, 0.0)}, 1000.0, 200.0, [])
    assert back[1] == 0.0 or abs(back[1]) == 180.0 or -90 < back[1] <= 90                                       # đoạn vẽ ngược chiều: chữ vẫn đọc xuôi
    jammed = [(-1e6, -1e6, 1e6, 1e6)]
    assert ms.place_label(seg, 1000.0, 200.0, jammed) is None                                                   # mọi chỗ bị chiếm thì trả None, không đè


def test_mep_shop_fp_set_has_sheets_nodes_chains_labels_and_counts():
    """Bộ shop chữa cháy một tờ: bìa, danh mục, ký hiệu, thống kê, bố trí, một tờ ống; tuyến nét đậm theo cỡ, đầu phun đúng hình và số, nhãn cỡ trên từng đoạn,
    chuỗi kích thước giữa các đầu phun khép vào mặt tường và trục."""
    import tempfile

    import ezdxf

    from lpspec import cad_shopdrawing_sheet as cs
    from lpspec.engines import PT_MM
    data = _mep_fp_data()
    nen = [[(100, 100), (1500, 100), (1500, 1200)], [(300, 300), (320, 300)]]
    axes = ({"A": ((300, 100), (300, 1500)), "B": ((1100, 100), (1100, 1500))}, {"1": ((100, 500), (2000, 500)), "2": ((100, 1000), (2000, 1000))})
    walls = [((380, 300), (380, 900))]
    with tempfile.TemporaryDirectory() as tmp:
        info, path = _mep_build(tmp, data, "fp", "a.dxf", {"shop": {"parts": False}}, nen, axes, walls)
        assert [(r["layout"], r["kind"]) for r in info["layouts"]] == [("BIA", "cover"), ("01", "list"), ("02", "legend"), ("03", "stats"), ("04", "devices"), ("05", "pipes")]
        assert (info["paper"], info["scale"], info["systems"], info["n_parts"]) == ("A1", 100, ["FP"], 0) and info["layouts"][5]["title"] == "MẶT BẰNG ỐNG VÀ CỠ ỐNG CHỮA CHÁY - Mặt bằng tầng 5"
        assert info["counts"]["runs"] == 6 and info["counts"]["devices"] == 7 and info["heads"] == {"solid": 4, "hollow": 2} and info["counts"]["background"] == 2 and info["counts"]["axes"] == 4
        assert info["runs"]["FP"]["unsized"] == 1 and info["runs"]["FP"]["oblique"] == 1 and info["labels"]["FP"] == {"n": 5, "skipped": 0, "qualifying": 5}   # tuyến chưa gắn cỡ không có nhãn
        doc = ezdxf.readfile(path)
        msp, on = doc.modelspace(), lambda name, kind=None: [e for e in doc.modelspace() if e.dxf.layer == name and (not kind or e.dxftype() == kind)]
        assert len(on("NTC-F-SPRINKLER", "LWPOLYLINE")) == 5 and len(on("NTC-F-DRAIN", "LWPOLYLINE")) == 1                               # lớp ống theo tên lớp gốc
        widths = sorted(round(e.dxf.const_width / 100, 2) for e in on("NTC-F-SPRINKLER", "LWPOLYLINE"))
        assert widths == [0.30, 0.30, 0.30, 0.45, 0.45]                                                                          # DN25, chưa cỡ, DN25 xiên; DN32, DN50
        sym = [e for e in msp if e.dxf.layer == "NTC-F-DEVICE-FP"]
        dots = [e for e in sym if e.dxftype() == "LWPOLYLINE" and e.closed and len(e) == 2]
        assert (len(dots), len([e for e in sym if e.dxftype() == "CIRCLE"]), len([e for e in sym if e.dxftype() == "LWPOLYLINE" and len(e) == 4]), len([e for e in sym if e.dxftype() == "LINE"])) == (4, 2, 1, 2)
        assert sorted(e.dxf.text for e in on("NTC-ANNO-TEXT-FP", "TEXT")) == ["DN25", "DN25", "DN25", "DN32", "DN50"] and all(e.dxf.height == 200.0 for e in on("NTC-ANNO-TEXT-FP", "TEXT"))
        line_y = (MEP_PAGE[1] - 400) * PT_MM * 100
        chain = sorted((e for e in on("NTC-ANNO-DIM-FP", "DIMENSION") if round(e.dxf.get("angle", 0)) % 180 == 0 and abs(e.dxf.defpoint2[1] - line_y) < 1), key=lambda e: e.dxf.defpoint2[0])
        spans = [round(e.get_measurement(), 1) for e in chain]
        assert len(chain) == 8 and abs(sum(spans) - 720 * PT_MM * 100) < 1.0 and abs(spans[0] - 20 * PT_MM * 100) < 1.0, spans       # từ mặt tường (380) qua sáu nút tới trục B (1100)
        assert round(chain[0].dxf.defpoint2[0]) == round(380 * PT_MM * 100) and round(chain[-1].dxf.defpoint3[0]) == round(1100 * PT_MM * 100)
        assert all(round(e.dxf.get("angle", 0)) % 90 == 0 for e in on("NTC-ANNO-DIM-FP", "DIMENSION"))                            # không kích thước xiên
        assert abs(chain[3].get_measurement() - 100 * PT_MM * 100) < 1.0                                                          # đầu phun cách nhau 100 pt
        back = cs.read_back(path)
        views = {l["name"]: max(l["viewports"], key=lambda v: v["size_mm"][0]) for l in back["layouts"] if l["viewports"]}
        assert set(views) == {"04", "05"} and all(v["scale"] == 100.0 and v["locked"] for v in views.values())
        assert {"NTC-F-SPRINKLER", "NTC-F-DRAIN", "NTC-ANNO-TEXT-FP", "NTC-ANNO-DIM-FP"} <= set(views["04"]["frozen"]) and not {"NTC-F-DEVICE-FP", "NTC-TAG-FP"} & set(views["04"]["frozen"])
        assert not {"NTC-F-SPRINKLER", "NTC-ANNO-DIM-FP", "NTC-F-DEVICE-FP"} & set(views["05"]["frozen"])
        assert all(cs.title_block_overflow(doc, l["name"]) == [] for l in back["layouts"])
        rows = info["stats"]["pipes"]
        assert rows[0][:4] == ["chữa cháy", "FP", "DN25", 3] and abs(rows[0][4] - (400 + math.hypot(100, 100) + 400) * MEP_K / 1000) < 0.01       # ba đoạn DN25: hai đoạn 400 pt và đoạn xiên
        assert abs(info["total_m"] - sum(r["m"] for r in data["runs"])) < 0.01 and info["pipe_m"]["FP"]["chưa gắn cỡ"] == round(200 * MEP_K / 1000, 2)
        table = [e.dxf.text for e in doc.layouts.get("03") if e.dxftype() == "TEXT"]
        assert {"DN25", "DN32", "DN50", "CHƯA GẮN CỠ", "TỔNG", "ĐẦU PHUN, KÝ HIỆU TÔ ĐẶC", "TỦ, HỌNG CHỮA CHÁY FH"} <= set(table)
        # tờ lớn ở 1:100: thêm các tờ chia phần 1:50 kèm mặt bằng vị trí; chữ đọc ở tỉ lệ 1:50
        big = {**data, "runs": data["runs"] + [_mep_run(1900, 1400, 2000, 1400, "DN25", "Chữa cháy", "ong", "FP", "MEP-F-SPK-25")]}
        info, path = _mep_build(tmp, big, "fp", "b.dxf", {"shop": {"background": {"on": False}}}, nen, axes)
        assert info["detail_scale"] == 50 and info["n_parts"] >= 2 and [r["kind"] for r in info["layouts"]].count("part") == info["n_parts"] and info["counts"]["background"] == 0
        part = cs.read_back(path)["layouts"][6]
        assert part["name"] == "06" and len(part["viewports"]) == 2 and part["fields"]["TY_LE"] == "1:50"
        assert next(e for e in ezdxf.readfile(path).modelspace() if e.dxf.layer == "NTC-ANNO-TEXT-FP").dxf.height == 100.0
        # khổ và tỉ lệ do người đặt; tờ không có gì của bộ môn thì không xuất tệp rỗng và dọn tệp cũ
        info, _ = _mep_build(tmp, data, "fp", "c.dxf", {"paper": "A0", "scale": 200, "no": "SD-1", "shop": {"parts": False}})
        assert (info["paper"], info["scale"], info["layouts"][4]["no"]) == ("A0", 200, "SD-1-04")
        (Path(tmp) / "d.dxf").write_text("bản shop của lượt trước", encoding="utf-8")
        (Path(tmp) / "d.dwg").write_text("x", encoding="utf-8")
        assert _mep_build(tmp, {"scale": 100, "runs": [], "dem": []}, "fp", "d.dxf")[0] is None and not (Path(tmp) / "d.dxf").exists() and not (Path(tmp) / "d.dwg").exists()


def test_mep_shop_acmv_has_two_edge_ducts_sized_pipes_device_tags_and_located_dims():
    """ACMV: ống gió vẽ hai mép theo bề rộng của cỡ, nhãn `mã rộng x cao`; ống nước lạnh, nước ngưng, gas lên lớp của mẫu của nhà thầu theo mã hệ; thiết bị có mã được ghi mã và định vị ra trục."""
    import tempfile

    import ezdxf

    from lpspec.engines import PT_MM
    data = _mep_acmv_data()
    axes = ({"A": ((500, 100), (500, 1500))}, {"1": ((100, 800), (2000, 800))})
    with tempfile.TemporaryDirectory() as tmp:
        info, path = _mep_build(tmp, data, "acmv", "m.dxf", {"shop": {"parts": False}}, None, axes)
        assert [r["kind"] for r in info["layouts"]] == ["cover", "list", "legend", "stats", "devices", "pipes", "pipes", "pipes", "pipes", "pipes"]
        assert info["systems"] == ["DUCT", "CHW", "CDP", "GAS", "OTHER"] and [r["group"] for r in info["layouts"] if r["kind"] == "pipes"] == ["DUCT", "CHW", "CDP", "GAS", "OTHER"]
        assert info["counts"]["duct_edges"] == 4 and info["counts"]["tags"] == 1 and info["heads"] == {"solid": 0, "hollow": 0}
        doc = ezdxf.readfile(path)
        msp, on = doc.modelspace(), lambda name, kind=None: [e for e in doc.modelspace() if e.dxf.layer == name and (not kind or e.dxftype() == kind)]
        for layer, n in (("NTC-M-RETURN AIR", 2), ("NTC-M-SUPPLY AIR", 2), ("NTC-M-CHILLER-SUPPLY", 1), ("NTC-M-CHILLER-RETURN", 1), ("NTC-M-COND-DRAIN", 1), ("NTC-M-GAS", 1), ("LP-M-CHUA-XEP-HE", 1)):
            assert len(on(layer, "LWPOLYLINE")) == n, layer
        edges = sorted(round(list(e.get_points("xy"))[0][1]) for e in on("NTC-M-RETURN AIR", "LWPOLYLINE"))
        centre = (MEP_PAGE[1] - 400) * PT_MM * 100
        assert edges == [round(centre - 225), round(centre + 225)] and all(abs(e.dxf.const_width - 20.0) < 1e-6 for e in on("NTC-M-RETURN AIR", "LWPOLYLINE"))   # hai mép cách tim ±225 mm (cỡ 450x200)
        wide = sorted(round(abs(list(e.get_points("xy"))[0][0] - 900 * PT_MM * 100)) for e in on("NTC-M-SUPPLY AIR", "LWPOLYLINE"))
        assert wide == [50, 50]                                                                                                # cỡ đo trên hình "rộng 100": mép cách tim 50 mm
        labels = sorted(e.dxf.text for name in ("NTC-ANNO-TEXT-DUCT", "NTC-ANNO-TEXT-CHW", "NTC-ANNO-TEXT-CDP", "NTC-ANNO-TEXT-GAS", "NTC-ANNO-TEXT-OTHER") for e in on(name, "TEXT"))
        assert labels == sorted(["RAD 450X200", "SAD W100 (ĐO)", "CHWS - DN25", "CHWR - DN25", "CD - DN25", "Ø15.9/28.6", "DN20"])
        assert [e.dxf.text for e in on("NTC-TAG-CHW", "TEXT")] == ["FCU-01"]                                                  # mã thiết bị trên lớp mã của hệ nước lạnh
        sym = lambda name: [e.dxftype() for e in on(name)]
        assert sym("NTC-M-DEVICE-CHW").count("LWPOLYLINE") == 1 and sym("NTC-M-DEVICE-CHW").count("LINE") == 2             # FCU: ô vuông có hai đường chéo
        assert sym("NTC-M-DEVICE-DUCT") == ["LWPOLYLINE"]                                                                       # van chặn lửa: hình thoi, lên hệ ống gió
        assert info["runs"]["CHW"]["located"] == 2 and info["runs"]["DUCT"]["attached"] == 1                                    # FCU định vị theo x và y; van gió bám tuyến ống gió
        want = (600 * PT_MM * 100, (MEP_PAGE[1] - 700) * PT_MM * 100)
        near = [e for e in on("NTC-ANNO-DIM-CHW", "DIMENSION") if any(math.dist(tuple(p)[:2], want) < 1.0 for p in (e.dxf.defpoint2, e.dxf.defpoint3))]
        assert sorted(round(e.get_measurement(), 1) for e in near) == [round(100 * PT_MM * 100, 1)] * 2                          # 100 pt tới trục A theo x, 100 pt tới trục 1 theo y
        rows = {tuple(r[:3]): r for r in info["stats"]["pipes"]}
        assert rows[("ống gió", "RAD", "450x200")][3:] == [1, round(500 * MEP_K / 1000, 2), round(2 * (450 + 200) / 1000 * 500 * MEP_K / 1000, 2)]
        assert rows[("ống gió", "SAD", "rộng 100")][5] is None and rows[("nước lạnh", "CHWS", "DN25")][5] is None             # cỡ đo trên hình không có chiều cao: diện tích chưa đo
        table = [e.dxf.text for e in doc.layouts.get("03") if e.dxftype() == "TEXT"]
        assert {"CHƯA ĐO", "DIỆN TÍCH (M2)", "FCU / DÀN LẠNH · FCU", "VAN CHẶN LỬA FD"} <= set(table)


def test_mep_shop_clusters_far_from_the_main_drawing_do_not_stretch_the_drawing_extent():
    """Ký hiệu, mẫu nét rời xa cụm chính (ví dụ trong bảng chú thích của bản thiết kế) vẫn được vẽ và đếm, nhưng không kéo rộng vùng vẽ và chia phần; cụm chính gồm cả hai cánh nhà cách nhau."""
    import tempfile

    import ezdxf
    data = _mep_fp_data()
    far = {**data, "dem": data["dem"] + [{"name": "Đầu phun, ký hiệu tô đặc", "sheet": "SPRINKLERS", "pts": [[2300, 100, "", 1]]}]}
    with tempfile.TemporaryDirectory() as tmp:
        plain, _ = _mep_build(tmp, data, "fp", "a.dxf", {"shop": {"parts": False}})
        wide, path = _mep_build(tmp, far, "fp", "b.dxf", {"shop": {"parts": False}})
        assert wide["extent"] == plain["extent"] and plain["counts"]["outside_extent"] == 0 and wide["counts"]["outside_extent"] == 1
        assert wide["heads"] == {"solid": 5, "hollow": 2} and wide["counts"]["devices"] == plain["counts"]["devices"] + 1                # vẫn vẽ và vẫn đếm
        assert len([e for e in ezdxf.readfile(path).modelspace() if e.dxf.layer == "NTC-F-DEVICE-FP" and e.dxftype() == "LWPOLYLINE" and e.closed and len(e) == 2]) == 5
        near = {**data, "dem": data["dem"] + [{"name": "Đầu phun, ký hiệu tô đặc", "sheet": "SPRINKLERS", "pts": [[1300, 400, "", 1]]}]}       # cách tuyến gần nhất 100 pt (3,5 m): cùng cụm
        inside, _ = _mep_build(tmp, near, "fp", "c.dxf", {"shop": {"parts": False}})
        assert inside["counts"]["outside_extent"] == 0 and inside["extent"] != plain["extent"]
        legend = {**data, "runs": data["runs"] + [_mep_run(30, 1500, 40, 1500, "DN25", "Chữa cháy", "ong", "FP", "MEP-F-SPK-25"), _mep_run(40, 1500, 40, 1510, "DN25", "Chữa cháy", "ong", "FP", "MEP-F-SPK-25")]}
        sample, _ = _mep_build(tmp, legend, "fp", "d.dxf", {"shop": {"parts": False}})                                  # hai nét mẫu cách cụm chính hơn 20 m
        assert sample["extent"] == plain["extent"] and sample["counts"]["outside_runs"] == 2 and sample["counts"]["runs"] == 8   # vẫn vẽ, vẫn đếm
        wings = {**data, "runs": data["runs"] + [_mep_run(1600, 400, 1900, 400, "DN25", "Chữa cháy", "ong", "FP", "MEP-F-SPK-25"), _mep_run(1900, 400, 1900, 700, "DN25", "Chữa cháy", "ong", "FP", "MEP-F-SPK-25")]}
        two, _ = _mep_build(tmp, wings, "fp", "e.dxf", {"shop": {"parts": False}})                                     # cánh thứ hai nặng ngang cụm chính: giữ cả hai
        assert two["counts"]["outside_runs"] == 0 and two["extent"][2] > plain["extent"][2]


def _mep_job(root: Path, with_pdf: bool = True) -> Path:
    """Hồ sơ dựng sẵn: hai tờ chữa cháy (một tờ có dữ liệu, một tờ rỗng), một tờ điện, một tờ ACMV; PDF thiết kế chỉ có vài nét."""
    import pymupdf
    job, pdfs = root / "job", root / "pdf"
    (job / "tuyen" / "new").mkdir(parents=True)
    pdfs.mkdir()
    pairs = []
    for key in ("R-1", "R-2", "E-1", "M-1"):
        pdf = pdfs / f"{key}.pdf"
        if with_pdf:
            with pymupdf.open() as doc:
                page = doc.new_page(width=MEP_PAGE[0], height=MEP_PAGE[1])
                page.draw_line((100, 100), (1500, 100))
                page.draw_line((1500, 100), (1500, 1200))
                page.insert_text((300, 80), "A", fontsize=12)
                doc.save(pdf)
        pairs.append({"key": key, "group": "x", "kind": "mat_bang", "new": {"rel": f"{key}.pdf", "sha256": f"{key}{'0' * 60}"[:64], "drawing_no": f"PRJ-{key}", "title": "MẶT BẰNG TẦNG 5 / LEVEL 5 PLAN", "strip_x0": 2100.0}})
    (job / "pairs.json").write_text(json.dumps({"pairs": pairs}), encoding="utf-8")
    (job / "job.json").write_text(json.dumps({"new": str(pdfs), "old": str(pdfs)}), encoding="utf-8")
    fp, acmv = _mep_fp_data(), _mep_acmv_data()
    for key, data in (("R-1", fp), ("R-2", {**fp, "runs": [], "dem": []}), ("E-1", {**fp, "group": "Điện"}), ("M-1", acmv)):
        (job / "tuyen" / "new" / f"{key}.json").write_text(json.dumps({"key": key, "side": "new", **data}), encoding="utf-8")
    return job


def test_mep_shop_view_builds_in_pool_skips_with_reasons_and_writes_only_under_shop():
    """Chạy cả hồ sơ bằng bộ chạy song song của lõi: tờ có dữ liệu ra .dxf và dòng bảng kê, tờ khác bộ môn hoặc rỗng bị bỏ kèm lý do; chỉ ghi vào <job>/shop/."""
    import tempfile

    import ezdxf

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        os.environ["LPSPEC_OUT"] = str(root / "out")                     # kho đọc chữ của tiến trình con nằm trong thư mục thử, không rải vào kho thật
        (root / "out").mkdir()
        from lpspec import mep_shop_view as v
        job = _mep_job(root)
        before = {p.relative_to(job).as_posix() for p in job.rglob("*") if p.is_file()}
        assert v.sheets_of(job, "fp") == ["R-1", "R-2"] and v.sheets_of(job, "acmv") == ["M-1"]
        for bad in (("dien", "new"), ("fp", "cu")):
            try:
                v.sheets_of(job, *bad)
                raise AssertionError("tham số sai phải bị từ chối")
            except ValueError:
                pass
        out = v.build(job, "fp", workers=2, dwg=False)
        assert (out["n_built"], out["n_skipped"], out["n_dxf"], out["n_dwg"], out["n_runs"], out["heads"]) == (1, 1, 1, 0, 6, {"solid": 4, "hollow": 2}), out
        assert out["skipped"][0]["key"] == "R-2" and "không có tuyến" in out["skipped"][0]["reason"]
        table = json.loads((job / "shop" / "fp.json").read_text(encoding="utf-8"))
        row = table["sheets"][0]
        assert (row["key"], row["side"], row["dxf"], row["status"], row["head"]["no"]) == ("R-1", "new", "R-1.dxf", "built", "PRJ-R-1") and row["seconds"] > 0
        assert (job / "shop" / "fp" / "R-1.dxf").is_file() and not (job / "shop" / "fp" / "R-2.dxf").exists()
        doc = ezdxf.readfile(job / "shop" / "fp" / "R-1.dxf")
        assert doc.layouts.get("05").dxf.name == "05" and row["counts"]["background"] == 2 and row["counts"]["axes"] == 0     # nền đọc từ PDF (hai nét), tờ thử không có bóng trục
        mixed = v.build(job, "fp", ["E-1", "R-1"], workers=1, dwg=False)
        assert mixed["n_built"] == 1 and mixed["skipped"][0]["key"] == "E-1" and "Điện" in mixed["skipped"][0]["reason"]
        assert json.loads((job / "shop" / "fp.json").read_text(encoding="utf-8"))["n_dxf"] == 1                              # dòng cũ của R-1 được thay, không nhân đôi
        gone = v.build(job, "fp", ["missing"], workers=1, dwg=False)
        assert gone["n_built"] == 0 and "chưa có số đo" in gone["skipped"][0]["reason"]
        acmv = v.build(job, "acmv", workers=1, dwg=False)
        assert acmv["n_built"] == 1 and acmv["n_runs"] == 7 and (job / "shop" / "acmv" / "M-1.dxf").is_file()
        after = {p.relative_to(job).as_posix() for p in job.rglob("*") if p.is_file()}
        assert all(p.startswith("shop/") for p in after - before), sorted(after - before)                                      # không ghi gì ngoài shop/
        assert {p for p in before if (job / p).is_file()} <= after                                                              # không xoá, không đổi tệp nào của hồ sơ


def test_service_mep_shop_reads_the_set_and_the_step_skips_or_names_what_is_missing():
    """Bộ shop chữa cháy, ACMV qua service và REST: bảng kê gọn cả hồ sơ, một tờ kèm kết quả đọc lại tệp; bộ môn sai, tờ không có, chưa dựng đều báo
    lỗi có mã. Bước dựng: hồ sơ chưa có tuyen/ thì báo chạy bước nào trước; không có tờ nào của bộ môn thì BỎ QUA, không hỏng cả chuỗi."""
    import tempfile

    from fastapi.testclient import TestClient

    from lpspec import api, service
    assert service.ORDER.index("tuyen") < service.ORDER.index("shop-chua-chay") < service.ORDER.index("shop-acmv") and {"shop-chua-chay", "shop-acmv"} <= set(service.STEPS)
    old_out = service.OUT_DIR
    with tempfile.TemporaryDirectory() as tmp:
        job = Path(tmp) / "thu-shop"
        (job / "shop" / "fp").mkdir(parents=True)
        (job / "job.json").write_text("{}", encoding="utf-8")
        rows = [{"key": "R-01", "side": "new", "status": "built", "reason": "", "paper": "A1", "scale": 100, "layouts": [{"layout": "BIA"}, {"layout": "01"}], "total_m": 12.5,
                 "dxf": "R-01.dxf", "dwg": "R-01.dwg", "seconds": 1.0, "counts": {"heads": 4}},
                {"key": "R-02", "side": "new", "status": "skipped", "reason": "tờ không có tuyến chữa cháy"}]
        (job / "shop" / "fp.json").write_text(json.dumps({"schema": 1, "discipline": "fp", "n_dxf": 1, "n_dims": 9, "total_m": 12.5, "heads": 4, "sheets": rows}), encoding="utf-8")
        service.OUT_DIR = Path(tmp)
        try:
            idx = service.mep_shop("thu-shop", "fp")
            assert idx["n_dims"] == 9 and idx["folder"] == "shop/fp" and [(r["key"], r["status"], r["layouts"]) for r in idx["sheets"]] == [("R-01", "built", 2), ("R-02", "skipped", 0)]
            assert "counts" not in idx["sheets"][0]                                                          # bảng kê gọn: chi tiết chỉ trả khi hỏi một tờ
            assert service.mep_shop("thu-shop", "fp", "R-02") == {"sheet": rows[1], "read_back": None}       # tờ bị bỏ qua: không có tệp để đọc lại
            for args, code, word in ((("thu-shop", "dien"), "bad_request", "fp"), (("thu-shop", "acmv"), "not_ready", "shop/acmv.json"), (("thu-shop", "fp", "R-99"), "not_found", "R-01")):
                try:
                    service.mep_shop(*args)
                    raise AssertionError(f"{args} phải báo lỗi")
                except service.ServiceError as exc:
                    assert exc.code == code and word in exc.message, (args, exc.code, exc.message)
            web = TestClient(api.app)
            assert web.get("/v1/jobs/thu-shop/shop/fp").json()["data"]["heads"] == 4 and web.get("/v1/jobs/thu-shop/shop/abc").status_code == 400
            # in thử một layout: bộ môn sai, tờ không có, tờ chưa có .dwg, layout không có đều báo lỗi có mã trước khi gọi AutoCAD
            for args, code, word in ((("thu-shop", "dien", "R-01"), "bad_request", "fp"), (("thu-shop", "fp", "R-99"), "not_found", "R-01"),
                                     (("thu-shop", "fp", "R-02"), "not_ready", "shop-chua-chay"), (("thu-shop", "fp", "R-01", "77"), "not_found", "BIA")):
                try:
                    service.plot_mep_shop(*args)
                    raise AssertionError(f"{args} phải báo lỗi")
                except service.ServiceError as exc:
                    assert exc.code == code and word in exc.message, (args, exc.code, exc.message)
            assert web.post("/v1/jobs/thu-shop/shop/fp/in-thu", params={"key": "R-99"}).status_code == 404
            # soát độc lập bằng bộ đọc CAD thứ hai: bộ môn sai, tờ không có, tờ chưa có tệp đều báo lỗi có mã
            for args, code, word in ((("thu-shop", "abc", "R-01"), "bad_request", "dien"), (("thu-shop", "fp", "R-99"), "not_found", "R-01"), (("thu-shop", "fp", "R-01"), "not_ready", "shop/fp")):
                try:
                    service.shop_audit(*args)
                    raise AssertionError(f"{args} phải báo lỗi")
                except service.ServiceError as exc:
                    assert exc.code == code and word in exc.message, (args, exc.code, exc.message)
            assert web.get("/v1/jobs/thu-shop/shop/fp/kiem", params={"key": "R-99"}).status_code == 404
            (job / "quantity.json").write_text("{}", encoding="utf-8")
            (job / "pairs.json").write_text(json.dumps({"pairs": []}), encoding="utf-8")
            try:
                service.run_step("thu-shop", "shop-acmv")
                raise AssertionError("chưa có tuyen/ thì phải báo")
            except service.ServiceError as exc:
                assert exc.code in ("not_ready", "failed") and "tuyen" in exc.message, (exc.code, exc.message)
            (job / "tuyen" / "new").mkdir(parents=True)
            try:
                service.run_step("thu-shop", "shop-acmv")
                raise AssertionError("không có tờ ACMV nào thì phải BỎ QUA")
            except service.ServiceError as exc:
                assert exc.code == "skipped" and "điều hoà thông gió" in exc.message, (exc.code, exc.message)
        finally:
            service.OUT_DIR = old_out


def test_sample_acmv_sheet_measures_to_hand_numbers_and_builds_its_shop_set():
    """Tờ M-105 của hồ sơ mẫu đi kèm: mét ống theo cỡ ở hai bộ phải đúng số tính tay (bản A 130,85 m, bản B 138,2 m; ống gió chính 600x300 thành 800x300),
    FCU, VCD và miệng gió 7 thành 8, và bộ shop ACMV dựng được từ số đo đó với tên tờ không lặp chữ."""
    import hashlib
    import tempfile
    from lpspec import config, ext_revision, mep_shop_view, quantity
    if not ext_revision.available()["opentakeoff"]:              # gói rút gọn không kèm công cụ đo
        return
    root = Path(__file__).resolve().parents[1] / "ho-so-mau"
    try:
        with tempfile.TemporaryDirectory() as t:
            os.environ["LPSPEC_OUT"] = str(Path(t) / "out")
            (Path(t) / "out").mkdir()
            job = Path(t) / "job"
            job.mkdir()
            rows = {}
            for side, d in (("old", "Cu"), ("new", "Moi")):
                f = next((root / d / "PDF").glob("M-105*.pdf"))
                rows[side] = {"rel": f"PDF\\{f.name}", "sha256": hashlib.sha256(f.read_bytes()).hexdigest(), "scale": "1:100", "drawing_no": "M-105",
                              "title": "MẶT BẰNG ĐIỀU HÒA THÔNG GIÓ TẦNG 5", "strip_x0": 978.0, "plot_error": "", "kind": "mat_bang", "levels": "5"}
            (job / "job.json").write_text(json.dumps({"old": str(root / "Cu"), "new": str(root / "Moi")}), encoding="utf-8")
            (job / "pairs.json").write_text(json.dumps({"pairs": [{"key": "M-105", "group": "HVAC", "kind": "mat_bang", "status": "co_thay_doi", **rows}]}), encoding="utf-8")
            assert quantity.run(job, workers=1)["errors"] == 0
            want = {"old": ({("", "300x200"): 20.75, ("", "600x300"): 25.8, ("CHWR", "DN25"): 15.8, ("CHWR", "DN50"): 26.2, ("CHWS", "DN25"): 16.1, ("CHWS", "DN50"): 26.2}, 7),
                    "new": ({("", "300x200"): 22.4, ("", "800x300"): 25.8, ("CHWR", "DN25"): 18.8, ("CHWR", "DN50"): 26.2, ("CHWS", "DN25"): 18.8, ("CHWS", "DN50"): 26.2}, 8)}
            for side, (metres, n) in want.items():
                s = json.loads((job / "tuyen" / side / "M-105.json").read_text(encoding="utf-8"))
                got = {}
                for r in s["runs"]:
                    got[(r["code"], r["size"])] = got.get((r["code"], r["size"]), 0) + r["m"]
                assert {k: round(v, 2) for k, v in got.items()} == metres, (side, got)
                assert s["scale"] == 100 and sorted(len(d["pts"]) for d in s["dem"]) == [n, n, n], (side, s["dem"])
            out = mep_shop_view.build(job, "acmv", workers=1, dwg=False)
            assert (out["n_built"], out["n_skipped"], out["n_runs"], out["total_m"]) == (1, 0, 19, 138.2), out
            titles = [la["title"] for la in json.loads((job / "shop" / "acmv.json").read_text(encoding="utf-8"))["sheets"][0]["layouts"]]
            assert "MẶT BẰNG TUYẾN ỐNG GIÓ VÀ CỠ ỐNG - MẶT BẰNG ĐIỀU HÒA THÔNG GIÓ TẦNG 5" in titles and "MẶT BẰNG TUYẾN NƯỚC LẠNH VÀ CỠ ỐNG - MẶT BẰNG ĐIỀU HÒA THÔNG GIÓ TẦNG 5" in titles, titles
            assert (job / "shop" / "acmv" / "M-105.dxf").is_file()
    finally:
        config.use_job(Path("khong-co"))


def test_sample_fire_sheet_measures_to_hand_numbers_counts_heads_and_builds_its_shop_set():
    """Tờ F-105 của hồ sơ mẫu đi kèm: ống chính DN100 26,2 m, nhánh DN25 bản A 38,5 m và bản B 44,0 m, đầu phun 14 thành 16 (đếm theo vòng tròn nằm trên ống),
    và bộ shop chữa cháy dựng được từ số đo đó."""
    import hashlib
    import tempfile
    from lpspec import config, ext_revision, mep_shop_view, quantity
    if not ext_revision.available()["opentakeoff"]:              # gói rút gọn không kèm công cụ đo
        return
    root = Path(__file__).resolve().parents[1] / "ho-so-mau"
    try:
        with tempfile.TemporaryDirectory() as t:
            os.environ["LPSPEC_OUT"] = str(Path(t) / "out")
            (Path(t) / "out").mkdir()
            job = Path(t) / "job"
            job.mkdir()
            rows = {}
            for side, d in (("old", "Cu"), ("new", "Moi")):
                f = next((root / d / "PDF").glob("F-105*.pdf"))
                rows[side] = {"rel": f"PDF\\{f.name}", "sha256": hashlib.sha256(f.read_bytes()).hexdigest(), "scale": "1:100", "drawing_no": "F-105",
                              "title": "MẶT BẰNG CHỮA CHÁY TẦNG 5", "strip_x0": 978.0, "plot_error": "", "kind": "mat_bang", "levels": "5"}
            (job / "job.json").write_text(json.dumps({"old": str(root / "Cu"), "new": str(root / "Moi")}), encoding="utf-8")
            (job / "pairs.json").write_text(json.dumps({"pairs": [{"key": "F-105", "group": "Chữa cháy", "kind": "mat_bang", "status": "co_thay_doi", **rows}]}), encoding="utf-8")
            assert quantity.run(job, workers=1)["errors"] == 0
            for side, small, heads in (("old", 38.5, 14), ("new", 44.0, 16)):
                s = json.loads((job / "tuyen" / side / "F-105.json").read_text(encoding="utf-8"))
                got = {}
                for r in s["runs"]:
                    got[r["size"]] = got.get(r["size"], 0) + r["m"]
                assert {k: round(v, 2) for k, v in got.items()} == {"DN100": 26.2, "DN25": small}, (side, got)
                assert [(d["name"], len(d["pts"])) for d in s["dem"]] == [("Đầu phun, ký hiệu rỗng", heads)], (side, s["dem"])
            out = mep_shop_view.build(job, "fp", workers=1, dwg=False)
            assert (out["n_built"], out["n_skipped"], out["total_m"], out["heads"]) == (1, 0, 70.2, {"solid": 0, "hollow": 16}), out
            assert (job / "shop" / "fp" / "F-105.dxf").is_file()
            if ext_revision.maiyulao_exe() is not None:                       # bộ đọc CAD thứ hai soát lại tệp vừa dựng: không kích thước nào ghi sai số, không điểm neo lơ lửng
                audit = ext_revision.maiyulao_audit(job / "shop" / "fp" / "F-105.dxf")
                assert not audit.get("error") and audit["total_dims"] == 26 and audit["clean"], audit
                # in một layout không cần AutoCAD: đúng khổ A3, đủ chữ tiếng Việt, số bản vẽ có trên trang
                import pymupdf
                from lpspec import cad_shopdrawing_sheet as cs
                got = cs.plot(job / "shop" / "fp" / "F-105.dxf", job / "in.pdf", "05", "A3", engine="rust")
                assert got and got["engine"] == "maiyulao-cad" and got["missing_glyphs"] == 0, got
                with pymupdf.open(job / "in.pdf") as doc:
                    page = doc[0]
                    assert (round(page.rect.width * 25.4 / 72), round(page.rect.height * 25.4 / 72)) == (420, 297) and "F-105-05" in page.get_text() and "CHỮA CHÁY" in page.get_text()
    finally:
        config.use_job(Path("khong-co"))


def _rect_pdf(path: Path, shapes: list, texts: list = (), size=(1191, 842)) -> None:
    """Dựng một trang PDF có các hình nét mảnh (không lớp) và chữ. shapes = [("rect"|"oval"|"tri", x, y, w, h)]."""
    import pymupdf
    doc = pymupdf.open()
    page = doc.new_page(width=size[0], height=size[1])
    sh = page.new_shape()
    for kind, x, y, w, h in shapes:
        r = pymupdf.Rect(x, y, x + w, y + h)
        if kind == "rect":
            sh.draw_rect(r)
        elif kind == "oval":
            sh.draw_oval(r)
        else:
            sh.draw_polyline([(x, y + h), (x + w, y + h), (x + w / 2, y), (x, y + h)])
    sh.finish(color=(0.4, 0.4, 0.4), width=0.6)
    sh.commit()
    for t, x, y in texts:
        page.insert_text((x, y), t, fontsize=6)
    doc.save(path)
    doc.close()


def test_symbols_counts_repeated_shapes_and_skips_tags_and_singles():
    """Ba hình chữ nhật giống nhau là một nhóm 3 cái; hai hình bầu dục là nhóm 2; vòng tròn có chữ bên trong (bóng trục) và hình đơn lẻ không đếm.
    Tên nhóm ghi "chưa có tên" kèm cỡ thật; nhóm xếp theo cỡ giảm dần nên tên bền giữa hai bộ."""
    import tempfile
    from lpspec import extract, symbols
    with tempfile.TemporaryDirectory() as t:
        pdf = Path(t) / "thu.pdf"
        shapes = [("rect", 100 + 150 * i, 300, 20, 14) for i in range(3)] + [("oval", 120 + 150 * i, 400, 11, 16) for i in range(2)]
        shapes += [("oval", 90 + 200 * i, 60, 20, 20) for i in range(3)] + [("tri", 700, 500, 18, 18)]
        _rect_pdf(pdf, shapes, texts=[(str(i + 1), 97 + 200 * i, 73) for i in range(3)])
        items = extract.read_pdf(pdf, use_cache=False)["pages"][0]["items"]
        cfg = symbols.settings({"quantity": {"symbols": {"families": [{"name": "Thiết bị vệ sinh", "on": True, "groups": ["Cấp thoát nước"], "layer_rx": "^$", "min_mm": 250, "max_mm": 1500,
                                                                               "min_repeat": 2, "closed": False, "fill": False, "on_pipe": False, "sheet": "PLUMBING FIXTURES", "sheet_unnamed": ""}]}}})
        out = symbols.of_sheet(pdf, items, "Cấp thoát nước", 100, 1e9, [(0, 320, 500, 320)], cfg)
        got = [(it["name"], len(it["pts"]), it["sheet"]) for it in out]
        assert got == [("Thiết bị vệ sinh · chưa có tên · nhóm H1 (≈700 mm)", 3, ""), ("Thiết bị vệ sinh · chưa có tên · nhóm H2 (≈550 mm)", 2, "")], got
        assert out[0]["hinh"]["dropped"] == {"có chữ bên trong": 3, "nhóm ít hơn min_repeat": 1}, out[0]["hinh"]["dropped"]
        assert out[0]["hinh"]["on_pipe"] == 0 and out[0]["hinh"]["near_end"] == 0
        # họ tắt thì không có mục nào; nhóm tờ khác cũng không
        assert symbols.of_sheet(pdf, items, "HVAC", 100, 1e9, [], cfg) == []
        off = symbols.settings({"quantity": {"symbols": {"families": [{**cfg["families"][0], "on": False}]}}})
        assert symbols.of_sheet(pdf, items, "Cấp thoát nước", 100, 1e9, [], off) == []


def test_symbols_on_sample_sheet_matches_dxf_blocks():
    """Hồ sơ mẫu P-105 (bộ mới) và P-106 (bộ cũ): lavabo là hình chữ nhật, xí là hình bầu dục, không lớp; DXF đi kèm có LAVABO 8, WC-BET 8.
    Lõi phải ra đúng hai nhóm 8 cái, mỗi cái có đầu ống thoát trong 15 pt; năm bóng trục (vòng tròn có số bên trong) không được đếm."""
    from lpspec import extract, symbols
    root = Path(__file__).resolve().parents[1] / "ho-so-mau"
    for d, name in (("Moi", "P-105*.pdf"), ("Cu", "P-106*.pdf")):
        pdf = next((root / d / "PDF").glob(name))
        items = extract.read_pdf(pdf, use_cache=False)["pages"][0]["items"]
        # đoạn ống lấy từ chính nét P-PIPE-WASTE của tờ (không cần opentakeoff): mỗi nhánh DN50-WP dừng cách thiết bị vài pt
        import pymupdf
        with pymupdf.open(pdf) as doc:
            lines = [(it[1].x, it[1].y, it[2].x, it[2].y) for dr in doc[0].get_drawings() if dr.get("layer") == "P-PIPE-WASTE" for it in dr["items"] if it[0] == "l"]
        out = symbols.of_sheet(pdf, items, "Cấp thoát nước", 100, 978.0, lines, symbols.settings())
        got = [(it["name"], len(it["pts"]), it["hinh"]["near_end"]) for it in out]
        assert got == [("Thiết bị vệ sinh · chưa có tên · nhóm H1 (≈700 mm)", 8, 8), ("Thiết bị vệ sinh · chưa có tên · nhóm H2 (≈550 mm)", 8, 8)], (pdf.name, got)
        assert out[0]["hinh"]["dropped"].get("có chữ bên trong") == 5, out[0]["hinh"]["dropped"]


def test_main_cluster_flags_drop_legend_samples_but_keep_them_traceable():
    """KL-10: ba đoạn ống và hai đầu phun của mặt bằng ở một góc; một mẫu nét 1 m và một ký hiệu đầu phun mẫu nằm cách 40 m (bảng chú thích).
    Phần ở xa phải bị cờ ngoài cụm; split_outside giữ điểm đó ở khoá ngoai_cum; value_of chỉ đếm phần trong."""
    from lpspec import counts, quantity
    mm_pt = quantity.K_MM * 100                                  # 1/100: một điểm PDF = 35,28 mm
    seg = lambda x0, y0, x1, y1: ("L", "ong", "DN50", ((x1 - x0) ** 2 + (y1 - y0) ** 2) ** 0.5, (x0, y0, x1, y1))
    sized = [seg(100, 100, 400, 100), seg(400, 100, 400, 300), seg(100, 300, 400, 300), seg(1400, 100, 1428, 100)]      # đoạn cuối: 1 m mẫu nét, cách 35 m
    dem = [{"name": "Đầu phun, ký hiệu rỗng", "sheet": "SPRINKLERS", "pts": [[150, 100, "", 1], [350, 100, "", 1], [1440, 120, "", 1]]}]
    mcfg = {"on": True, "cell_mm": 8000, "keep": 0.1, "device_mm": 300}
    ks, kd = quantity.main_cluster_flags(sized, dem, mm_pt, mcfg)
    assert ks == [True, True, True, False] and kd == [[True, True, False]], (ks, kd)
    split = counts.split_outside(dem, kd)
    assert split[0]["pts"] == [[150, 100, "", 1], [350, 100, "", 1]] and split[0]["ngoai_cum"] == [[1440, 120, "", 1]]
    assert counts.value_of(split[0]) == 2
    # tắt luật: mọi thứ đều trong cụm, không có khoá ngoai_cum
    ks2, kd2 = quantity.main_cluster_flags(sized, dem, mm_pt, {**mcfg, "on": False})
    assert all(ks2) and all(all(k) for k in kd2) and "ngoai_cum" not in counts.split_outside(dem, kd2)[0]
    # mục chỉ còn điểm ngoài cụm: giá trị 0, không thành dòng BOQ
    lone = counts.split_outside([{"name": "x", "sheet": "SPRINKLERS", "pts": [[1440, 120, "", 1]]}], [[False]])
    assert counts.value_of(lone[0]) == 0 and counts.boq_rows([{"side": "new", "key": "K", "dem": lone}], "new", {"K": {"levels": ""}}, 1) == []


def test_quantity_run_on_sample_drainage_sheet_counts_fixtures_and_keeps_metres():
    """Chạy trọn bước khối lượng trên P-105 của hồ sơ mẫu (hai bộ): mục đếm theo hình vào quantity.json › counts và tuyen/<bộ>/P-105.json › dem,
    không có gì ngoài cụm vẽ chính, số mét giữ nguyên so với bản đo trước khi có KL-09/KL-10 (57,7 m WP ở bộ cũ không phải số PDF, nên so bằng chính số PDF ghi lại ở đây)."""
    import hashlib
    import tempfile
    from lpspec import config, ext_revision, quantity
    if not ext_revision.available()["opentakeoff"]:
        return
    root = Path(__file__).resolve().parents[1] / "ho-so-mau"
    try:
        with tempfile.TemporaryDirectory() as t:
            os.environ["LPSPEC_OUT"] = str(Path(t) / "out")
            (Path(t) / "out").mkdir()
            job = Path(t) / "job"
            job.mkdir()
            rows = {}
            for side, d in (("old", "Cu"), ("new", "Moi")):
                f = next((root / d / "PDF").glob("P-105*.pdf"))
                rows[side] = {"rel": f"PDF\\{f.name}", "sha256": hashlib.sha256(f.read_bytes()).hexdigest(), "scale": "1:100", "drawing_no": "P-105",
                              "title": "MẶT BẰNG THOÁT NƯỚC TẦNG 5", "strip_x0": 978.0, "plot_error": "", "kind": "mat_bang", "levels": "5"}
            (job / "job.json").write_text(json.dumps({"old": str(root / "Cu"), "new": str(root / "Moi")}), encoding="utf-8")
            (job / "pairs.json").write_text(json.dumps({"pairs": [{"key": "P-105", "group": "Cấp thoát nước", "kind": "mat_bang", "status": "co_thay_doi", **rows}]}), encoding="utf-8")
            assert quantity.run(job, workers=1)["errors"] == 0
            q = json.loads((job / "quantity.json").read_text(encoding="utf-8"))
            names = {(c["name"], c["old"], c["new"]) for c in q["counts"]}
            # bảng cả hồ sơ: mã nhóm đặt theo từng tờ nên hai nhóm chưa có tên gộp thành một dòng 16 cái; chi tiết từng nhóm nằm ở tệp của tờ
            assert ("Thiết bị vệ sinh · chưa có tên (hình lặp lại, mã nhóm theo từng tờ)", 16, 16) in names and not any(" · nhóm H" in n for n, _o, _n in names), names
            per_sheet = json.loads((job / "tuyen" / "new" / "P-105.json").read_text(encoding="utf-8"))["dem"]
            assert sorted((d["name"], len(d["pts"])) for d in per_sheet if d.get("hinh")) == [("Thiết bị vệ sinh · chưa có tên · nhóm H1 (≈700 mm)", 8), ("Thiết bị vệ sinh · chưa có tên · nhóm H2 (≈550 mm)", 8)], per_sheet
            assert q["ngoai_cum"] == {"old": {"m": 0.0, "n_dem": 0}, "new": {"m": 0.0, "n_dem": 0}}, q["ngoai_cum"]
            assert q["symbols_legend"]["Cấp thoát nước"]["n_rows"] == 0 and "không có tờ legend_ghi_chu" in q["symbols_legend"]["Cấp thoát nước"]["error"]
            for side in ("old", "new"):
                s = json.loads((job / "tuyen" / side / "P-105.json").read_text(encoding="utf-8"))
                assert not any(r.get("ngoai_cum") for r in s["runs"]) and sorted(len(d["pts"]) for d in s["dem"] if d["name"].startswith("Thiết bị vệ sinh")) == [8, 8]
                assert all("hinh" in d for d in s["dem"] if d["name"].startswith("Thiết bị vệ sinh"))
            # mục chưa có tên không thành dòng BOQ; mét ống vẫn ra dòng PIPE
            b = json.loads((job / "boq_so_bo.json").read_text(encoding="utf-8"))
            assert not any("Thiết bị vệ sinh" in r["description"] for r in b["new"]["rows"]) and any(r["typeOfItem"] == "PIPE" for r in b["new"]["rows"])
    finally:
        config.use_job(Path("khong-co"))


def test_main_cluster_rule_only_applies_to_groups_where_it_was_proven():
    """Luật loại phần ngoài cụm vẽ chính chỉ áp cho tờ chữa cháy và cấp thoát nước: trên hồ sơ thật nó loại nhầm ống gas của mặt bằng phụ (tờ điều hoà)
    và một đoạn máng cáp trong nhà (tờ điện). Hồ sơ dự án đổi được danh sách nhóm."""
    import json as js
    from lpspec import config, quantity
    assert quantity.cluster_settings({})["groups"] == ["Chữa cháy", "Cấp thoát nước"]
    assert quantity.cluster_settings({"quantity": {"main_cluster": {"groups": ["HVAC"]}}})["groups"] == ["HVAC"]
    shipped = js.loads((config.PROFILE_DIR / "tokens.json").read_text(encoding="utf-8"))["quantity"]["main_cluster"]
    assert shipped == {"on": True, "groups": ["Chữa cháy", "Cấp thoát nước"]}, shipped
    src = Path(quantity.__file__).read_text(encoding="utf-8")
    assert 'm["group"] in mcfg["groups"]' in src                 # vòng đo phải hỏi nhóm của tờ trước khi áp luật


D15_PAGE = (2384, 1684)
D15_K = 0.352778 * 100                                                  # mm thật của một điểm PDF ở tỉ lệ 1:100


def _d15_root() -> Path:
    here = Path(__file__).resolve().parents[1]
    return here


def _d15_gauntlet():
    """Nạp cổng `cong/gauntlet_mep_shop.py` làm mô-đun (nó không nằm trong gói lpspec)."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("gauntlet_mep_shop_d15", _d15_root() / "cong" / "gauntlet_mep_shop.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _d15_run(x0, y0, x1, y1, size, flow, cls, code="", layer=""):
    return {"layer": layer, "cls": cls, "flow": flow, "code": code, "size": size, "m": round(math.hypot(x1 - x0, y1 - y0) * D15_K / 1000, 4), "line": [x0, y0, x1, y1], "net": 0}


def _d15_build(tmp, data, disc, name, opts=None, axes=None):
    from lpspec import mep_shop
    path = Path(tmp) / name
    return mep_shop.build(path, data, D15_PAGE, {"no": "S-1", "title": "Mặt bằng tầng 5 / Level 5 plan"}, disc, opts or {"shop": {"parts": False}}, None, axes, None), path


def _d15_clash_of(path, disc, sids):
    """Số chữ vướng đo lại bằng hàm của cổng trên tệp .dxf đã ghi."""
    import ezdxf

    from lpspec import cad_shopdrawing_sheet as cs, mep_shop
    g = _d15_gauntlet()
    lay, pipes = g.layers_by_system(mep_shop.shop_cfg(disc))
    return g.text_clash(ezdxf.readfile(path), lay, pipes, cs.standard(), sids)


def test_place_chain_cost_picks_first_clean_slot_else_cheapest_and_default_is_unchanged():
    """`cost` chỉ chọn trong các chỗ đã qua phép thử đè đường ghi: chỗ đầu tiên có mức 0; không chỗ nào sạch thì mức thấp nhất (hoà thì chỗ thử trước); không `cost` thì như cũ."""
    from lpspec import electrical_shop as es
    args = (False, 1000, [0, 1325, 3825], 200, 300, 20)
    assert es.place_chain([], *args) == (1.0, 1.0) and es.place_chain([], *args, cost=None) == (1.0, 1.0)
    assert es.place_chain([], *args, cost=lambda side, tier: 0) == (1.0, 1.0)                                      # mọi chỗ sạch: giống hệt không có cost
    seen = []
    pick = lambda side, tier: (seen.append((side, tier)), 0 if (side, tier) == (-1.0, 2.0) else 5)[1]
    placed = []
    assert es.place_chain(placed, *args, cost=pick) == (-1.0, 2.0) and placed[0]["pos"] == 1000 + 200 * 2 and seen == [(1.0, 1.0), (-1.0, 1.0), (1.0, 2.0), (-1.0, 2.0)]   # dừng ở chỗ sạch đầu tiên
    placed = []
    table = {(1.0, 1.0): 4, (-1.0, 1.0): 3, (1.0, 2.0): 3, (-1.0, 2.0): 7, (1.0, 3.0): 9, (-1.0, 3.0): 9}
    assert es.place_chain(placed, *args, cost=lambda s, t: table[(s, t)]) == (-1.0, 1.0)                           # không chỗ sạch: mức thấp nhất, hoà thì chỗ thử trước
    placed = [{"hor": False, "run": 700, "pos": 800, "lo": -10, "hi": 9000, "marks": [-10, 9000]}, {"hor": False, "run": 700, "pos": 1200, "lo": -10, "hi": 9000, "marks": [-10, 9000]}]
    asked = []
    assert es.place_chain(placed, *args, cost=lambda s, t: (asked.append((s, t)), 0)[1]) == (1.0, 3.0) and not {(1.0, 1.0), (-1.0, 1.0), (1.0, 2.0), (-1.0, 2.0)} & set(asked)   # chỗ bị đường ghi khác chiếm không được hỏi cost
    full = [{"hor": False, "run": 1000, "pos": 1000 + 200 * t * s, "lo": -10, "hi": 9000, "marks": [-10, 9000]} for t in (1, 2, 3) for s in (1, -1)]
    assert es.place_chain(list(full), *args, strict=True, cost=lambda s, t: 0) is False                             # hết chỗ vẫn là hết chỗ: người gọi bỏ chuỗi
    assert es.place_chain(list(full), *args, cost=lambda s, t: 0) == (1.0, 1.0)                                    # không strict: đặt đè ở chỗ đầu như cũ


def test_mep_shop_dim_boxes_sit_where_the_rendered_dimension_puts_its_text():
    """`dim_boxes` đoán đúng tâm, góc, chữ của MTEXT mà `sheet.add_chain` ghi (ngang và dọc, hai phía, nhiều bậc); chữ trượt dọc đường ghi nằm đúng `location`."""
    from lpspec import cad_shopdrawing_sheet as cs, mep_shop
    std, paper, ann = cs.standard(), "A1", 50.0
    doc = cs.new_document(std)
    msp = doc.modelspace()
    cases = [(True, 1000.0, 1.0, 1.0, [0.0, 1750.0, 4000.0]), (True, 1000.0, -1.0, 2.0, [0.0, 2300.0]), (False, 2000.0, 1.0, 1.0, [500.0, 2165.0, 4700.0]), (False, 2000.0, -1.0, 3.0, [0.0, 900.0])]
    for hor, line, side, tier, marks in cases:
        before = len(list(msp))
        cs.add_chain(doc, msp, marks, hor, line, paper, ann, "NTC-ANNO-DIM-X", std, 111, side=side, tier=tier)
        rendered = sorted([(round(m.dxf.insert[0], 3), round(m.dxf.insert[1], 3), m.dxf.rotation, m.plain_text()) for e in list(msp)[before:] for m in doc.blocks.get(e.dxf.geometry) if m.dxftype() == "MTEXT"])
        boxes = mep_shop.dim_boxes(marks, hor, line, side, tier, ann, paper, std)
        guess = sorted((round(b["true"].cx, 3), round(b["true"].cy, 3), b["true"].rot, b["text"]) for b in boxes)
        assert rendered == guess, (hor, side, tier, rendered, guess)
        assert all(b["fit"].wide > b["true"].wide and not b["clash"] and b["shift"] == 0.0 for b in boxes)                  # khung đặt rộng hơn chữ thật; không keep thì không trượt
    d = msp.add_linear_dim(base=(0, 1200), p1=(0, 1000), p2=(6000, 1000), angle=0, location=(1500.0, 1275.0), dimstyle=cs.dim_style(doc, paper, ann, std), dxfattribs={"layer": "NTC-ANNO-DIM-X"})
    d.render()
    mt = next(m for m in doc.blocks.get(d.dimension.dxf.geometry) if m.dxftype() == "MTEXT")
    assert (round(mt.dxf.insert[0]), round(mt.dxf.insert[1])) == (1500, 1275)                                       # `location` đặt tâm chữ đúng chỗ, đường ghi không dời
    assert any(abs(l.dxf.start[1] - 1200) < 1e-6 and abs(l.dxf.end[1] - 1200) < 1e-6 for l in doc.blocks.get(d.dimension.dxf.geometry) if l.dxftype() == "LINE") and d.dimension.dxf.dimtype & 128   # đường ghi đứng yên, cờ "chữ do người đặt"


def test_mep_shop_keepout_counts_stroke_and_text_overlaps_with_true_boxes():
    """`Keepout`: nét ống tính theo nửa bề dày, khung nở chỉ để chừa chỗ, `audit` đo bằng khung thật; chạm cạnh không tính là đè."""
    from lpspec import mep_shop as ms
    keep = ms.Keepout([((0.0, 0.0), (4000.0, 0.0), 10.0), ((0.0, 500.0), (4000.0, 500.0), 10.0)])
    on_pipe, between, near = ms._Box(2000.0, 0.0, 0.0, 400.0, 100.0), ms._Box(2000.0, 250.0, 0.0, 400.0, 100.0), ms._Box(2000.0, 70.0, 0.0, 400.0, 100.0)
    assert keep.crossings(on_pipe) == 1 and keep.crossings(between) == 0 and keep.crossings(near) == 0 and keep.crossings(near, 30.0) == 1       # near: đáy chữ cách nét 20 mm; cần hở 30 thì vướng
    steep = ms._Box(2000.0, 250.0, 90.0, 400.0, 100.0)
    assert keep.crossings(steep) == 0 and keep.crossings(ms._Box(2000.0, 250.0, 90.0, 600.0, 100.0)) == 2                                       # chữ dựng đứng dài 600 mm chạm cả hai nét
    keep.add("label", between, ms._Box(2000.0, 250.0, 0.0, 500.0, 100.0), "A")
    assert keep.text_hits(ms._Box(2300.0, 250.0, 0.0, 400.0, 100.0)) == [0] and keep.text_hits(ms._Box(2000.0, 360.0, 0.0, 400.0, 100.0)) == []
    assert keep.text_hits(ms._Box(2000.0, 360.0, 0.0, 400.0, 100.0), 20.0) == [0]                                                                  # nở thêm 20 mm thì chạm khung đặt
    keep.add("dim", ms._Box(2100.0, 250.0, 0.0, 300.0, 100.0), ms._Box(2100.0, 250.0, 0.0, 300.0, 100.0), "B")                                       # đè nhãn A
    keep.add("dim", ms._Box(300.0, 0.0, 0.0, 300.0, 100.0), ms._Box(300.0, 0.0, 0.0, 300.0, 100.0), "C")                                             # cắt nét ống
    keep.add("tag", ms._Box(3000.0, 250.0, 0.0, 300.0, 100.0), ms._Box(3000.0, 250.0, 0.0, 300.0, 100.0), "T")
    keep.add("dim", ms._Box(3225.0, 250.0, 0.0, 150.0, 100.0), ms._Box(3225.0, 250.0, 0.0, 150.0, 100.0), "D")                                        # chỉ chạm cạnh mã thiết bị (cạnh phải 3150, cạnh trái 3150)
    audit = keep.audit()
    assert audit["dim"] == {"n": 3, "a": 1, "b": 1, "c": 0, "any": 2} and audit["label"] == {"n": 1, "a": 0, "b": 0, "c": 1, "any": 1}, audit
    assert ms._overlap(ms._Box(0, 0, 0, 100, 100).poly(), ms._Box(100, 0, 0, 100, 100).poly()) is False                                             # chạm cạnh
    assert ms._overlap(ms._Box(0, 0, 0, 100, 100).poly(), ms._Box(99, 0, 0, 100, 100).poly()) is True
    assert abs(ms._seg_box_dist((0, 300), (1000, 300), ms._Box(500, 0, 0, 200, 100)) - 250) < 1e-6 and ms._seg_box_dist((500, -500), (500, 500), ms._Box(500, 0, 0, 200, 100)) == 0.0


def test_mep_shop_labels_sit_inside_wide_ducts_and_step_away_from_pipes():
    """Nhãn ống gió đủ rộng nằm giữa lòng ống (không đè hai mép), ống gió hẹp nằm ngoài mép; nét ống khác chắn chỗ thì đổi chỗ; không có `keep` thì như cũ."""
    from lpspec import mep_shop as ms
    cfg = ms.shop_cfg("acmv")
    high, wide = 100.0, 500.0
    seg = {"a": (0.0, 0.0), "b": (6000.0, 0.0), "length": 6000.0, "half": 150.0, "inner": 145.0}
    edges = [((0.0, 150.0), (6000.0, 150.0), 5.0), ((0.0, -150.0), (6000.0, -150.0), 5.0)]
    keep = ms.Keepout(list(edges))
    base, rot = ms.place_label(seg, wide, high, [], keep, cfg)
    box = ms._Box.at_base(base, rot, wide, high)
    assert rot == 0.0 and keep.crossings(box) == 0 and abs(box.cy) < 1e-6 and abs(box.cx - 3000.0) < 1e-6          # giữa lòng ống, giữa đoạn
    narrow = {"a": (0.0, 0.0), "b": (6000.0, 0.0), "length": 6000.0, "half": 50.0, "inner": 45.0}
    keep2 = ms.Keepout([((0.0, 50.0), (6000.0, 50.0), 5.0), ((0.0, -50.0), (6000.0, -50.0), 5.0)])
    base, rot = ms.place_label(narrow, wide, high, [], keep2, cfg)
    box = ms._Box.at_base(base, rot, wide, high)
    assert keep2.crossings(box) == 0 and abs(box.cy) > 50 + 40 and abs(box.cy) < 2.2 * high + 50                     # ngoài mép, còn trong tầm 2,2 chiều cao chữ mà cổng M6 cho phép
    pipe = {"a": (0.0, 0.0), "b": (6000.0, 0.0), "length": 6000.0}
    crossing = ms.Keepout([((3000.0, -500.0), (3000.0, 500.0), 10.0)])                                               # một nhánh đứng cắt giữa đoạn
    first, _ = ms.place_label(pipe, wide, high, [], crossing, cfg)
    assert crossing.crossings(ms._Box.at_base(first, 0.0, wide, high)) == 0 and abs(first[0] + wide / 2 - 3000.0) > 100.0  # đổi sang chỗ khác dọc đoạn
    wall = ms.Keepout([((x, -2000.0), (x, 2000.0), 10.0) for x in range(0, 6001, 300)])                              # nét dày đặc: mọi chỗ đều cắt
    spot = ms.place_label(pipe, wide, high, [], wall, cfg)
    assert spot is not None and wall.crossings(ms._Box.at_base(spot[0], spot[1], wide, high)) >= 1                    # vẫn đặt ở chỗ cắt ít nét nhất, không bỏ nhãn
    taken = [(-1e6, -1e6, 1e6, 1e6)]
    assert ms.place_label(pipe, wide, high, taken, ms.Keepout([]), cfg) is None                                      # đè nhãn hay mã thiết bị đã đặt thì vẫn bỏ
    assert ms.place_label(pipe, wide, high, [], None)[1] == 0.0 and ms.place_label(pipe, wide, high, [], None)[0][1] == 0.6 * high   # không keep: chỗ đầu tiên của cách cũ


def test_mep_shop_build_keeps_texts_off_the_pipes_and_records_what_it_cannot_avoid():
    """Bản dựng: bộ mẫu không còn chữ nào vướng; ống dày đặc (lưới nét) thì chữ còn vướng được đếm ở `text_clash` và số đó bằng số đo lại độc lập trên tệp; chữ kích thước trượt không đổi số kích thước."""
    import tempfile
    duct = lambda *a, **kw: _d15_run(*a, flow="HVAC · ống gió", cls="ong_gio", **kw)
    water = lambda *a, **kw: _d15_run(*a, flow="HVAC · nước lạnh", cls="ong", **kw)
    clean = {"scale": 100, "group": "HVAC", "runs": [duct(400, 400, 900, 400, "450x200", code="RAD", layer="M-R"), duct(900, 400, 900, 700, "300x200", code="SAD", layer="M-S"),
                                                     water(1000, 300, 1000, 900, "DN25", code="CHWS", layer="M-CH"), water(1020, 300, 1020, 900, "DN25", code="CHWR", layer="M-CH")], "dem": []}
    with tempfile.TemporaryDirectory() as tmp:
        info, path = _d15_build(tmp, clean, "acmv", "a.dxf")
        assert info["text_clash"]["DUCT"]["dim"]["any"] == 0 and info["text_clash"]["DUCT"]["label"]["any"] == 0 and info["text_clash"]["CHW"]["label"]["n"] == 2, info["text_clash"]
        assert {sid: v["dim"]["any"] + v["label"]["any"] for sid, v in info["text_clash"].items()} == {"DUCT": 0, "CHW": 0}
        assert _d15_clash_of(path, "acmv", ["DUCT", "CHW"]) == info["text_clash"]                                    # đo lại độc lập khớp số bản dựng tự ghi
        # lưới nét: 24 ống dọc cách nhau 14 pt cắt 20 ống ngang dài; chữ không còn chỗ sạch
        runs = [water(100 + 14 * i, 100, 100 + 14 * i, 700 + 7 * i, "DN25", code="CHWS", layer="M-CH") for i in range(24)]
        runs += [water(100, 150 + 25 * j, 500 + 40 * j, 150 + 25 * j, "DN32", code="CHWR", layer="M-CH") for j in range(20)]
        dense, path2 = _d15_build(tmp, {"scale": 100, "group": "HVAC", "runs": runs, "dem": []}, "acmv", "b.dxf")
        mine = dense["text_clash"]["CHW"]
        assert mine["dim"]["n"] == dense["dims"]["CHW"] and mine["dim"]["any"] >= 1 and mine["dim"]["any"] <= mine["dim"]["a"] + mine["dim"]["b"] + mine["dim"]["c"], mine
        assert _d15_clash_of(path2, "acmv", ["CHW"]) == {"CHW": mine}, (mine, _d15_clash_of(path2, "acmv", ["CHW"]))     # số ghi trong bảng kê = số đo lại
        # tắt trượt: số tuyến, mét, nhãn không đổi; chữ kích thước vướng nhiều hơn hẳn (lưới nét này không có chỗ sạch ở giữa mắt)
        off, _ = _d15_build(tmp, {"scale": 100, "group": "HVAC", "runs": runs, "dem": []}, "acmv", "c.dxf", {"shop": {"parts": False, "dim_slide": False}})
        assert off["runs"]["CHW"]["n"] == dense["runs"]["CHW"]["n"] and off["labels"] == dense["labels"] and off["total_m"] == dense["total_m"]
        assert off["text_clash"]["CHW"]["dim"]["any"] > mine["dim"]["any"] and abs(off["dims"]["CHW"] - dense["dims"]["CHW"]) <= 2           # số kích thước ở lưới nét giả này lệch tối đa 2 vì bậc xa hơn chiếm chỗ của chuỗi sau
        assert off["dim_slid"] == 0 and _d15_clash_of(tmp + "/c.dxf", "acmv", ["CHW"]) == {"CHW": off["text_clash"]["CHW"]}


def test_gauntlet_text_clash_counts_planted_overlaps_and_the_row_must_say_so():
    """Hàm đo của cổng M10 bắt đúng ba kiểu cấy (chữ kích thước lên nét ống, nhãn lên nét ống, chữ kích thước đè chữ kích thước), và bảng kê thiếu `text_clash` thì M10 đỏ."""
    import shutil
    import tempfile

    import ezdxf

    from lpspec import cad_shopdrawing_sheet as cs, mep_shop
    g = _d15_gauntlet()
    water = lambda *a, **kw: _d15_run(*a, flow="HVAC · nước lạnh", cls="ong", **kw)
    data = {"scale": 100, "group": "HVAC", "runs": [water(200, 200, 1200, 200, "DN25", code="CHWS", layer="M-CH"), water(200, 260, 1200, 260, "DN25", code="CHWR", layer="M-CH"), water(200, 200, 200, 900, "DN50", code="CHWS", layer="M-CH"),
                                                     water(700, 200, 700, 900, "DN50", code="CHWR", layer="M-CH")], "dem": []}
    with tempfile.TemporaryDirectory() as tmp:
        info, path = _d15_build(tmp, data, "acmv", "a.dxf")
        cfg, std = mep_shop.shop_cfg("acmv"), cs.standard()
        lay, pipes = g.layers_by_system(cfg)
        base = g.text_clash(ezdxf.readfile(path), lay, pipes, std, ["CHW"])
        assert base == {"CHW": info["text_clash"]["CHW"]} and base["CHW"]["dim"]["any"] == 0 and base["CHW"]["label"]["any"] == 0, base
        total = lambda r: sum(v["any"] for s in r.values() for v in s.values())
        for fault in g.TEXT_FAULTS:
            copy = Path(tmp) / "x.dxf"
            shutil.copyfile(path, copy)
            doc = ezdxf.readfile(copy)
            assert g.plant_text(doc, fault, cfg), fault
            assert total(g.text_clash(doc, lay, pipes, std, ["CHW"])) > total(base), fault                           # số chữ vướng tăng lên
        job = Path(tmp) / "job"
        (job / "shop" / "acmv").mkdir(parents=True)
        (job / "tuyen" / "new").mkdir(parents=True)
        shutil.copyfile(path, job / "shop" / "acmv" / "a.dxf")
        (job / "tuyen" / "new" / "a.json").write_text(json.dumps({"key": "a", "side": "new", **data}), encoding="utf-8")
        row = {**info, "key": "a", "side": "new", "dxf": "a.dxf", "dwg": None, "page_pt": list(D15_PAGE)}
        assert "M10" not in g.check(job, row, "acmv", cfg, std)                                                       # bảng kê đúng số đo lại: M10 xanh
        planted = ezdxf.readfile(job / "shop" / "acmv" / "a.dxf")
        assert g.plant_text(planted, g.TEXT_FAULTS[0], cfg)
        planted.saveas(job / "shop" / "acmv" / "b.dxf")
        assert "M10" in g.check(job, row, "acmv", cfg, std, path=job / "shop" / "acmv" / "b.dxf")                    # chữ bị cấy lên nét ống mà bảng kê không ghi: đỏ
        row_missing = {k: v for k, v in row.items() if k != "text_clash"}
        assert "M10" in g.check(job, row_missing, "acmv", cfg, std)                                                   # bảng kê không có text_clash: đỏ (không coi là 0)
        row_lying = {**row, "text_clash": {"CHW": {"dim": {**row["text_clash"]["CHW"]["dim"], "a": 3, "any": 3}, "label": row["text_clash"]["CHW"]["label"]}}}
        assert "M10" in g.check(job, row_lying, "acmv", cfg, std)                                                     # bảng kê ghi nhiều hơn số đo: cũng đỏ
        measured = g.text_clash(ezdxf.readfile(job / "shop" / "acmv" / "b.dxf"), lay, pipes, std, ["CHW"])
        owned = {**row, "text_clash": measured}
        under = all(v["any"] <= max(1.0, cfg["text_clash_max"] * v["n"]) for v in measured["CHW"].values())
        assert ("M10" not in g.check(job, owned, "acmv", cfg, std, path=job / "shop" / "acmv" / "b.dxf")) == under            # ghi đúng số đo thì chỉ còn xét ngưỡng (được tối thiểu 1 chữ)


def test_mep_shop_dim_text_slides_along_its_line_to_clear_a_crossing_pipe():
    """Chữ của chuỗi kích thước dài bị một ống ngang cắt đúng giữa mắt thì trượt dọc đường ghi (đặt bằng `location`, cờ chữ do người đặt) và hết vướng; tắt `dim_slide` thì giữ giữa mắt và bị đếm."""
    import tempfile

    import ezdxf
    water = lambda *a, **kw: _d15_run(*a, flow="HVAC · nước lạnh", cls="ong", **kw)
    data = {"scale": 100, "group": "HVAC", "runs": [water(300, 100, 300, 900, "DN25", code="CHWS", layer="M-CH"), water(0, 500, 2000, 500, "DN25", code="CHWR", layer="M-CH")], "dem": []}
    with tempfile.TemporaryDirectory() as tmp:
        on, path = _d15_build(tmp, data, "acmv", "a.dxf")
        off, path_off = _d15_build(tmp, data, "acmv", "b.dxf", {"shop": {"parts": False, "dim_slide": False}})
        assert on["dims"] == off["dims"] and on["dim_slid"] >= 1 and off["dim_slid"] == 0, (on["dim_slid"], off["dim_slid"])
        assert on["text_clash"]["CHW"]["dim"]["any"] == 0 and off["text_clash"]["CHW"]["dim"]["any"] >= 1, (on["text_clash"], off["text_clash"])
        doc = ezdxf.readfile(path)
        moved = [e for e in doc.modelspace() if e.dxftype() == "DIMENSION" and e.dxf.dimtype & 128]
        assert len(moved) == on["dim_slid"] and all(round(e.dxf.get("angle", 0)) % 90 == 0 for e in moved)            # chỉ dời dọc đường ghi, vẫn ngang hoặc dọc
        assert _d15_clash_of(path, "acmv", ["CHW"]) == {"CHW": on["text_clash"]["CHW"]} and _d15_clash_of(path_off, "acmv", ["CHW"]) == {"CHW": off["text_clash"]["CHW"]}


def test_chain_marks_without_crossing_axes_keeps_end_ties_only():
    """`cross_axes=False`: trục cắt ngang giữa tuyến không còn là mốc; mốc hai đầu (trục hoặc tường gần nhất) vẫn giữ; mặc định không đổi."""
    from lpspec import electrical_shop as es
    axes = ({"A": ((500, 0), (500, 9000)), "B": ((4000, 0), (4000, 9000)), "C": ((8500, 0), (8500, 9000))}, {})
    run = {"hor": True, "line": 100, "lo": 100, "hi": 9000, "nodes": [100, 2000, 6000, 9000]}
    assert es.chain_marks(run, axes, 300, 4000) == [(100, False), (500, True), (2000, False), (4000, True), (6000, False), (8500, True), (9000, False)]      # mặc định: trục B giữa tuyến là mốc
    assert es.chain_marks(run, axes, 300, 4000, cross_axes=False) == [(100, False), (2000, False), (6000, False), (9000, False)]                            # tắt: trục nằm trong tuyến (A, B, C đều cách đầu tuyến quá dim_min) không là mốc
    tight = {"hor": True, "line": 100, "lo": 300, "hi": 8600, "nodes": [300, 4100, 8600]}
    assert es.chain_marks(tight, axes, 300, 4000, cross_axes=False) == [(500, True), (4100, False), (8500, True)]                                         # đầu tuyến sát trục (trong dim_min): vẫn khép vào trục; nút 4100 không bị trục B nuốt
    assert es.chain_marks(tight, axes, 300, 4000) == [(500, True), (4000, True), (8500, True)]                                                            # mặc định: B là mốc và nuốt nút 4100 cách nó 100 mm
    faces = es.split_faces([((9300, 0), (9300, 2000))], 800)
    assert es.chain_marks(run, axes, 300, 4000, faces, 3000, cross_axes=False) == [(100, False), (2000, False), (6000, False), (9000, False), (9300, True)]   # mặt tường ngoài đầu tuyến vẫn là mốc khép


def _d19_sample():
    box = lambda x, y: [[(x, y), (x + 10, y), (x + 10, y + 10), (x, y + 10), (x, y)]]
    s = {"scale": 100, "wires": [{"pts": [(400, 400), (500, 400)]}],
         "shop": [{"pts": [(400, 400), (500, 400)], "new": False, "circuit": "M1"}, {"pts": [(500, 400), (500, 404)], "new": False, "circuit": "M1"},
                  {"pts": [(700, 600), (700, 640)], "new": False, "circuit": "M2"}],
         "homes": [], "devices": [{"g": "a", "polys": box(400, 395)}, {"g": "a", "polys": box(500, 395)}, {"g": "a", "polys": box(500, 404)}, {"g": "a", "polys": box(700, 595)}, {"g": "a", "polys": box(700, 640)}],
         "circuits": [{"id": "M1", "devices": [0, 1, 2], "wires": [0], "panels": ["DB-H-23/L8"]}, {"id": "M2", "devices": [3, 4], "wires": [], "panels": ["DB-H-23/L9"]}]}
    items = {"a": {"kind": "đèn", "name": "Đèn LED"}}
    return s, items


def test_build_skips_chains_on_short_runs_and_keeps_wire_labels_horizontal_on_vertical_legs():
    """`chain_min_run_mm`: tuyến ngắn hơn ngưỡng không có chuỗi (bảng kê đếm `short`), 0 thì như cũ. `label_rotate=False`: nhãn trên đoạn dọc vẫn nằm ngang và đứng cạnh ống."""
    import tempfile

    import ezdxf

    from lpspec import electrical_view as ev
    from lpspec.engines import PT_MM
    s, items = _d19_sample()
    k = PT_MM * 100
    with tempfile.TemporaryDirectory() as tmp:
        every = ev._dxf(Path(tmp) / "a.dxf", s, items, (2384, 1684), {"no": "E-1", "title": "Mặt bằng"}, {"shop": {"chain_min_run_mm": 0, "label_rotate": True, "label_min_mm": 1000, "model_layout": "shared"}})
        assert every["dims"]["LIGHTING"] == 2 and every["short_runs"]["LIGHTING"] == 0                    # ba tuyến: 100 pt ngang (3528 mm), 4 pt dọc (141 mm, dưới dim_min: không ghi), 40 pt dọc (1411 mm)
        cut = ev._dxf(Path(tmp) / "b.dxf", s, items, (2384, 1684), {"no": "E-1", "title": "Mặt bằng"}, {"shop": {"chain_min_run_mm": 2000, "label_rotate": False, "label_min_mm": 1000, "model_layout": "shared"}})
        assert cut["dims"]["LIGHTING"] == 1 and cut["short_runs"]["LIGHTING"] == 2                         # hai tuyến dọc ngắn hơn 2000 mm: không chuỗi
        doc = ezdxf.readfile(Path(tmp) / "b.dxf")
        notes = [e for e in doc.modelspace() if e.dxftype() == "TEXT" and e.dxf.layer == "NTC-ANNO-TEXT-LIGHTING"]
        assert len(notes) == 2 and all(e.dxf.rotation == 0.0 for e in notes)                                   # hai đoạn dài từ 1000 mm có nhãn, nhãn nào cũng nằm ngang
        tall = next(e for e in notes if e.dxf.text == "(L9+N+E)")
        x, y = tall.dxf.insert[0], tall.dxf.insert[1]
        assert abs(x - 700 * k) >= 1.6 * 200 - 1e-6 and abs(y - ((1684 - 620) * k)) <= 200                   # nhãn đoạn dọc: cách tim ống ít nhất 1,6 cỡ chữ (chữ 2 mm × 100), ngang tầm giữa đoạn
        turned = ev._dxf(Path(tmp) / "c.dxf", s, items, (2384, 1684), {"no": "E-1", "title": "Mặt bằng"}, {"shop": {"chain_min_run_mm": 0, "label_rotate": True, "label_min_mm": 1000, "model_layout": "shared"}})
        doc2 = ezdxf.readfile(Path(tmp) / "c.dxf")
        assert any(e.dxf.rotation == 90.0 for e in doc2.modelspace() if e.dxftype() == "TEXT" and e.dxf.layer == "NTC-ANNO-TEXT-LIGHTING")   # bật xoay: nhãn đoạn dọc xoay 90°
        assert turned["dims"]["LIGHTING"] == 2


# ---- DI-20: nét tim ống gió, điểm neo kích thước, cổng M11 (bộ đọc CAD thứ hai soát bản shop cơ điện)
import math      # noqa: E402
import shutil    # noqa: E402
import tempfile  # noqa: E402

DI20_PAGE = (2384, 1684)
DI20_K = 0.352778 * 100                                                 # mm thật của một điểm PDF ở tỉ lệ 1:100


def _di20_run(x0, y0, x1, y1, size, code="", layer="", flow="HVAC · ống gió", cls="ong_gio"):
    return {"layer": layer, "cls": cls, "flow": flow, "code": code, "size": size, "m": round(math.hypot(x1 - x0, y1 - y0) * DI20_K / 1000, 4), "line": [x0, y0, x1, y1], "net": 0}


def _di20_data() -> dict:
    """Ống gió chính 800x300 có hai nhánh 300x200 đứng, một ống gió đo trên hình, một ống chưa gắn cỡ, một ống nước; hai van gió lệch tim ống 14 điểm PDF (bám ống, nhưng ký hiệu không nằm trên chân gióng)."""
    return {"scale": 100, "group": "HVAC",
            "runs": [_di20_run(400, 400, 1400, 400, "800x300", "SAD", "M-S"), _di20_run(900, 400, 900, 700, "300x200", "SAD", "M-S"), _di20_run(1100, 100, 1100, 400, "300x200", "SAD", "M-S"),
                     _di20_run(1500, 400, 1500, 700, "rộng 100", "RAD", "M-R"), _di20_run(1600, 400, 1600, 700, "chưa gắn cỡ", "", "M-U"),
                     _di20_run(1700, 300, 1700, 900, "DN25", "CHWS", "M-CH", "HVAC · nước lạnh", "ong")],
            "dem": [{"name": "Van chặn lửa FD", "sheet": "DUCT ACCESSORY", "pts": [[700, 386, "", 1], [886, 550, "", 1]]}]}


def _di20_build(tmp, name="a.dxf", over=None, data=None):
    from lpspec import mep_shop
    path = Path(tmp) / name
    opts = {"shop": {"parts": False, **(over or {})}}
    return mep_shop.build(path, data or _di20_data(), DI20_PAGE, {"no": "S-1", "title": "Mặt bằng tầng 5 / Level 5 plan"}, "acmv", opts, None, None, None), path


def _di20_gauntlet():
    import importlib.util
    spec = importlib.util.spec_from_file_location("gauntlet_mep_shop_di20", Path(__file__).resolve().parents[1] / "cong" / "gauntlet_mep_shop.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_mep_shop_centre_vertices_split_the_run_at_anchors_that_lie_on_it():
    """`centre_vertices`: hai đầu cộng các điểm neo nằm giữa hai đầu và cách tim không quá dung sai; điểm neo trong 1 mm của một đầu thì kéo đầu đó về điểm neo; điểm neo ngoài tuyến hay lệch quá dung sai thì không thành đỉnh."""
    from lpspec import mep_shop as ms
    a, b = (0.0, 0.0), (1000.0, 0.0)
    assert ms.centre_vertices(a, b, [], 10.0) == [a, b]
    got = ms.centre_vertices(a, b, [(600.0, 0.4), (250.0, 6.0), (0.5, 0.0), (999.5, 0.0), (500.0, 40.0), (1500.0, 0.0), (250.0, 6.0)], 10.0)
    assert got == [(0.5, 0.0), (250.0, 6.0), (600.0, 0.0), (999.5, 0.0)], got  # (600; 0,4) lệch dưới 1 mm: lấy hình chiếu; (250; 6) lệch trên 1 mm: lấy chính điểm neo, hai lần cùng điểm thì một đỉnh; hai điểm sát đầu thay đầu
    assert ms.centre_vertices(a, b, [(0.0, 3.0), (0.4, 1.0)], 10.0) == [(0.4, 1.0), b]                 # nhiều điểm neo sát một đầu: lấy điểm nằm gần đường tim nhất (cách 1 mm), đầu kia giữ nguyên
    assert ms.centre_vertices((0.0, 0.0), (0.0, 800.0), [(0.0, 300.0)], 10.0) == [(0.0, 0.0), (0.0, 300.0), (0.0, 800.0)]   # tuyến dọc
    assert ms.centre_layer("NTC-M-SUPPLY AIR", ms.shop_cfg("acmv")) == "NTC-M-SUPPLY AIR-CENTER"


def test_mep_shop_label_inside_a_wide_duct_steps_beside_the_centre_line():
    """Có nét tim (`seg["centre"]`, và nét tim là một nét ống trong Keepout) thì nhãn trong lòng ống rộng nằm lệch một phía nét tim, không cắt nó, không cắt mép; ống hẹp vẫn nằm ngoài mép; không có nét tim thì nằm giữa như cũ."""
    from lpspec import mep_shop as ms
    cfg = ms.shop_cfg("acmv")
    high, wide = 100.0, 500.0
    seg = {"a": (0.0, 0.0), "b": (6000.0, 0.0), "length": 6000.0, "half": 400.0, "inner": 395.0, "centre": 2.5}
    keep = ms.Keepout([((0.0, 400.0), (6000.0, 400.0), 5.0), ((0.0, -400.0), (6000.0, -400.0), 5.0), ((0.0, 0.0), (6000.0, 0.0), 2.5)])
    base, rot = ms.place_label(seg, wide, high, [], keep, cfg)
    box = ms._Box.at_base(base, rot, wide, high)
    assert rot == 0.0 and keep.crossings(box) == 0 and 0 < abs(box.cy) < 400 - high / 2, (base, box.cy)       # lệch tim, vẫn trong lòng ống
    narrow = {"a": (0.0, 0.0), "b": (6000.0, 0.0), "length": 6000.0, "half": 50.0, "inner": 45.0, "centre": 2.5}
    keep2 = ms.Keepout([((0.0, 50.0), (6000.0, 50.0), 5.0), ((0.0, -50.0), (6000.0, -50.0), 5.0), ((0.0, 0.0), (6000.0, 0.0), 2.5)])
    base, rot = ms.place_label(narrow, wide, high, [], keep2, cfg)
    assert keep2.crossings(ms._Box.at_base(base, rot, wide, high)) == 0 and abs(ms._Box.at_base(base, rot, wide, high).cy) > 50          # ống hẹp: ngoài mép
    plain = {k: v for k, v in seg.items() if k != "centre"}
    base, rot = ms.place_label(plain, wide, high, [], ms.Keepout(keep.strokes[:2]), cfg)
    assert abs(ms._Box.at_base(base, rot, wide, high).cy) < 1e-6                                                                          # không nét tim: giữa lòng ống như cũ


def test_mep_shop_duct_centre_lines_are_drawn_with_a_vertex_at_every_dimension_anchor():
    """Ống gió hai mép có nét tim mảnh kiểu Center trên lớp `<lớp ống>-CENTER`: hai đầu trùng tim ống, đỉnh ở mọi chân gióng nằm trên nó; ống một nét, ống nước không có nét tim;
    lớp tim bị ẩn ở tờ thiết bị và tờ ống của hệ khác; tắt `centre.on` thì Model còn đúng như cũ (không đổi số kích thước, nhãn, tuyến); số đo không đổi."""
    import ezdxf

    from lpspec.engines import PT_MM
    with tempfile.TemporaryDirectory() as tmp:
        info, path = _di20_build(tmp)
        off, path_off = _di20_build(tmp, "b.dxf", {"centre": {"on": False}})
        doc, plain = ezdxf.readfile(path), ezdxf.readfile(path_off)
        assert info["counts"]["duct_edges"] == 8 and info["counts"]["duct_centre"] == 4 and off["counts"]["duct_centre"] == 0     # bốn ống gió có hai mép; ống chưa gắn cỡ và ống nước không có
        centre = [e for e in doc.modelspace() if e.dxftype() == "LWPOLYLINE" and e.dxf.layer.endswith("-CENTER")]
        assert sorted(e.dxf.layer for e in centre) == ["NTC-M-RETURN AIR-CENTER"] + ["NTC-M-SUPPLY AIR-CENTER"] * 3
        assert not [e for e in plain.modelspace() if e.dxf.layer.endswith("-CENTER")]
        k, height = PT_MM * 100, DI20_PAGE[1]
        main = next(e for e in centre if abs(list(e.get_points("xy"))[0][0] - 400 * k) < 1e-6)
        pts = [tuple(p[:2]) for p in main.get_points("xy")]
        assert math.dist(pts[0], (400 * k, (height - 400) * k)) < 1e-6 and math.dist(pts[-1], (1400 * k, (height - 400) * k)) < 1e-6 and len(pts) >= 4      # hai đầu đúng tim; thêm đỉnh ở chân gióng (hai van, hai nhánh)
        assert main.dxf.linetype in ("Center", "CENTER2") and main.dxf.flags & 128 and abs(main.dxf.const_width - 0.1 * (info["detail_scale"] or info["scale"])) < 1e-6
        assert main.dxf.ltscale == 0.25                                                                                              # mẫu đặt PSLTSCALE = 1: bước nét theo mm giấy
        anchors = [tuple(p)[:2] for e in doc.modelspace() if e.dxftype() == "DIMENSION" and e.dxf.layer == "NTC-ANNO-DIM-DUCT" for p in (e.dxf.defpoint2, e.dxf.defpoint3)]
        assert anchors
        for p in anchors:                                                                                                            # chân gióng nằm trên một nét tim thì là đỉnh của nó
            lines = [[tuple(q[:2]) for q in e.get_points("xy")] for e in centre]
            near = [pl for pl in lines if any(_di20_dist(p, a, b) <= 11.0 for a, b in zip(pl, pl[1:]))]
            assert not near or any(math.dist(p, v) <= 1.0 for pl in near for v in pl), p
        assert any(len(pl) > 2 for pl in lines)                                                                                      # có chân gióng ở giữa tuyến
        for key in ("dims", "labels", "runs", "pipe_m", "total_m", "stats"):
            assert info[key] == off[key], key                                                                                       # tắt hay bật nét tim, số đo không đổi
        mine = lambda d: sorted((e.dxftype(), e.dxf.layer) for e in d.modelspace() if not e.dxf.layer.endswith("-CENTER"))
        assert mine(doc) == mine(plain)
        for lay in (name for name in ("04", "06", "07") if name in {x["layout"] for x in info["layouts"]}):
            psp = doc.layouts.get(lay)
            vp = max((e for e in psp if e.dxftype() == "VIEWPORT" and e.dxf.get("id", 0) != 1), key=lambda e: e.dxf.width * e.dxf.height)
            kinds = next(r for r in info["layouts"] if r["layout"] == lay)
            hidden = [x for x in vp.frozen_layers if x.endswith("-CENTER")]
            if kinds["kind"] == "devices" or kinds.get("group") != "DUCT":
                assert hidden, (lay, kinds["kind"])                                                                                  # tờ thiết bị và tờ ống của hệ khác ẩn lớp tim ống gió
            else:
                assert not hidden, lay                                                                                               # tờ ống gió hiện nét tim


def _di20_dist(p, a, b) -> float:
    dx, dy = b[0] - a[0], b[1] - a[1]
    l2 = dx * dx + dy * dy
    t = 0.0 if l2 < 1e-12 else max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / l2))
    return math.hypot(p[0] - (a[0] + t * dx), p[1] - (a[1] + t * dy))


def test_mep_shop_texts_avoid_the_duct_centre_line_and_the_gauntlet_measures_the_same_number():
    """Chữ (nhãn cỡ, chữ kích thước) tránh nét tim như tránh mép ống: bản dựng không còn chữ vướng, và số đo lại độc lập trên tệp (nét tim tính như nét ống) bằng số bản dựng ghi."""
    import ezdxf

    from lpspec import cad_shopdrawing_sheet as cs, mep_shop
    g = _di20_gauntlet()
    wide = {"scale": 100, "group": "HVAC", "runs": [_di20_run(300, 400, 1300, 400, "1000x500", "RAD", "M-R"), _di20_run(1300, 400, 1300, 800, "1000x500", "RAD", "M-R"),
                                                    _di20_run(300, 1000, 1300, 1000, "400x200", "SAD", "M-S"),      # ống 400 rộng: chữ giữa lòng ống chỉ còn cắt nét tim, phải ra ngoài mép
                                                    _di20_run(300, 1200, 1300, 1200, "500x300", "SAD", "M-S")], "dem": []}      # ống 500 rộng: lòng ống chứa được chữ nhưng chỉ khi chữ nằm sát một bên nét tim
    with tempfile.TemporaryDirectory() as tmp:
        info, path = _di20_build(tmp, "w.dxf", data=wide)
        lay, pipes = g.layers_by_system(mep_shop.shop_cfg("acmv"))
        assert "NTC-M-RETURN AIR-CENTER" in pipes["DUCT"]                                                                          # lớp tim là lớp ống của hệ
        seen = g.text_clash(ezdxf.readfile(path), lay, pipes, cs.standard(), ["DUCT"])
        assert seen["DUCT"] == info["text_clash"]["DUCT"], (seen, info["text_clash"])
        assert info["text_clash"]["DUCT"]["label"]["n"] == 4 and info["text_clash"]["DUCT"]["label"]["any"] == 0 and info["text_clash"]["DUCT"]["dim"]["any"] == 0, info["text_clash"]
        base_only = {sid: {la for la in las if not la.endswith("-CENTER")} for sid, las in pipes.items()}                          # không tính nét tim: nhãn nằm giữa lòng ống cũng "sạch"
        assert g.text_clash(ezdxf.readfile(path), lay, base_only, cs.standard(), ["DUCT"])["DUCT"]["label"]["any"] == 0


def _di20_job(tmp, info, path, data):
    """Hồ sơ nhỏ đủ để cổng đọc: shop/acmv/a.dxf, tuyen/new/a.json."""
    job = Path(tmp) / "job"
    (job / "shop" / "acmv").mkdir(parents=True)
    (job / "tuyen" / "new").mkdir(parents=True)
    shutil.copyfile(path, job / "shop" / "acmv" / "a.dxf")
    (job / "tuyen" / "new" / "a.json").write_text(json.dumps({"key": "a", "side": "new", **data}), encoding="utf-8")
    return job, {**info, "key": "a", "side": "new", "dxf": "a.dxf", "dwg": None, "page_pt": list(DI20_PAGE)}


def test_gauntlet_m5_checks_duct_centre_lines_and_the_planted_faults_turn_it_red():
    """M5 đếm lại nét tim ống gió từ số đo (lớp, hai đầu, kiểu nét, bề dày) và đòi đỉnh ở mọi chân gióng nằm trên tim: bản đúng xanh, mất một nét tim hoặc nét tim mất đỉnh thì M5 đỏ;
    bảng kê không ghi `duct_centre` hay ghi sai cũng đỏ."""
    from lpspec import cad_shopdrawing_sheet as cs, mep_shop
    g = _di20_gauntlet()
    cfg, std = mep_shop.shop_cfg("acmv"), cs.standard()
    data = _di20_data()
    with tempfile.TemporaryDirectory() as tmp:
        info, path = _di20_build(tmp, data=data)
        job, row = _di20_job(tmp, info, path, data)
        assert "M5" not in g.check(job, row, "acmv", cfg, std), g.check(job, row, "acmv", cfg, std)["M5"]                           # bản đúng: M5 xanh
        for fault in ("mất một nét tim ống gió", "nét tim ống gió mất đỉnh ở chân gióng"):
            out = Path(tmp) / "cay.dxf"
            assert g.plant(path, out, fault, row, cfg, "acmv") is True, fault
            assert "M5" in g.check(job, row, "acmv", cfg, std, out), fault
        assert "M5" in g.check(job, {**row, "counts": {**row["counts"], "duct_centre": 7}}, "acmv", cfg, std)                         # bảng kê ghi sai số nét tim
        assert g.FAULTS["mất một nét tim ống gió"] == "M5" and g.FAULTS["nét tim ống gió mất đỉnh ở chân gióng"] == "M5"
        (Path(tmp) / "hai").mkdir()
        plain, p2 = _di20_build(tmp, "off.dxf", {"centre": {"on": False}}, data)                                                    # bản dựng không có nét tim: cổng đòi nét tim nên đỏ
        job2, row2 = _di20_job(Path(tmp) / "hai", plain, p2, data)
        assert "M5" in g.check(job2, row2, "acmv", cfg, std)


def test_gauntlet_m11_reads_the_file_with_the_second_reader_and_never_goes_green_without_it():
    """M11: tệp dựng đúng (có nét tim) được bộ đọc CAD thứ hai soát sạch; cùng dữ liệu không có nét tim thì điểm neo ống gió lơ lửng và M11 đỏ; chữ ghi số khác số đo và điểm neo dời ra chỗ trống
    đều làm đỏ; máy chưa cài công cụ thì (None, []) chứ không xanh."""
    import ezdxf

    from lpspec import ext_revision, mep_shop
    if ext_revision.maiyulao_exe() is None:                                                                                         # gói không kèm công cụ: bỏ qua như các ca khác
        return
    g = _di20_gauntlet()
    cfg = mep_shop.shop_cfg("acmv")
    with tempfile.TemporaryDirectory() as tmp:
        info, path = _di20_build(tmp)
        res, why = g.audit_reasons(path, cfg)
        assert why == [] and res["n_anchor"] == 0 and res["n_wrong_value"] == 0 and res["total_dims"] == sum(info["dims"].values()), (res, why)
        off, path_off = _di20_build(tmp, "off.dxf", {"centre": {"on": False}})
        res, why = g.audit_reasons(path_off, cfg)
        assert res["n_anchor_serious"] >= 1 and why and "điểm neo" in why[0], (res, why)                                               # không nét tim: neo ở tim ống nơi không có nét nào
        for fault, word in ((g.AUDIT_FAULTS[0], "khác số đo"), (g.AUDIT_FAULTS[1], "điểm neo")):
            doc = ezdxf.readfile(path)
            assert g.plant_audit(doc, fault, cfg), fault
            planted = Path(tmp) / "cay.dxf"
            doc.saveas(planted)
            assert any(word in x for x in g.audit_reasons(planted, cfg)[1]), fault
        original = ext_revision.maiyulao_exe
        ext_revision.maiyulao_exe = lambda: None
        try:
            assert g.audit_reasons(path_off, cfg) == (None, [])                                                                       # chưa cài: không xanh giả, cũng không đỏ giả
            assert g.plant_audit(ezdxf.readfile(path), g.AUDIT_FAULTS[0], cfg) is False                                                  # không cấy được lỗi cần công cụ
        finally:
            ext_revision.maiyulao_exe = original
        loose = {**cfg["second_reader"], "anchor_max": 10_000}
        assert g.audit_reasons(path_off, {**cfg, "second_reader": loose})[1] == []                                                    # ngưỡng nới thì không đỏ: ngưỡng là khoá cấu hình, không gắn cứng
        assert g.audit_reasons(None, cfg)[1] == ["không có tệp .dwg hay .dxf để soát"]


def test_gauntlet_m11_open_chains_are_reported_and_turn_red_only_when_a_limit_is_set():
    """M11: số chuỗi hở của bộ đọc CAD thứ hai mặc định chỉ được báo (`chain_max` None), vì công cụ đọc hai chuỗi song song độc lập thành tổng và phần; đặt `chain_max` thì vượt ngưỡng là đỏ."""
    from lpspec import ext_revision, mep_shop
    g = _di20_gauntlet()
    cfg = mep_shop.shop_cfg("acmv")
    assert cfg["second_reader"]["chain_max"] is None
    fake = {"total_dims": 40, "n_wrong_value": 0, "wrong_value": [], "n_chain": 3, "n_anchor": 0, "anchors": [], "anchor_kinds": {}}
    exe, audit = ext_revision.maiyulao_exe, ext_revision.maiyulao_audit
    ext_revision.maiyulao_exe, ext_revision.maiyulao_audit = (lambda: Path("co-cong-cu")), (lambda path, **kw: dict(fake))
    try:
        res, why = g.audit_reasons(Path("a.dwg"), cfg)
        assert why == [] and res["n_chain"] == 3, (res, why)                                       # mặc định: báo số, không đỏ
        strict = {**cfg, "second_reader": {**cfg["second_reader"], "chain_max": 2}}
        assert any("chuỗi" in x for x in g.audit_reasons(Path("a.dwg"), strict)[1])                # có ngưỡng 2, đo được 3: đỏ
        loose = {**cfg, "second_reader": {**cfg["second_reader"], "chain_max": 3}}
        assert g.audit_reasons(Path("a.dwg"), loose)[1] == []                                      # đúng bằng ngưỡng: không đỏ
    finally:
        ext_revision.maiyulao_exe, ext_revision.maiyulao_audit = exe, audit


# ---- SS-16: điểm kiến trúc chỉ có nét: mây điều chỉnh của thiết kế, hình dời chỗ, đường dóng, nét đôi, kích thước thật
def _page(draw):
    """Trang PDF tạm: `draw(page)` vẽ nét bằng pymupdf; trả (doc, page) đã nạp lại từ byte để có luồng lệnh vẽ thật."""
    import pymupdf
    doc = pymupdf.open()
    pg = doc.new_page(width=800, height=600)
    draw(pg)
    raw = doc.tobytes()
    doc.close()
    d2 = pymupdf.open(stream=raw, filetype="pdf")
    return d2, d2[0]


def _polyline(pg, pts, width=0.5):
    import pymupdf
    sh = pg.new_shape()
    sh.draw_polyline([pymupdf.Point(*p) for p in pts])
    sh.finish(color=(0, 0, 0), width=width, closePath=False)        # mặc định closePath=True thêm một đoạn đóng dài: không giống nét in từ CAD
    sh.commit()


def _scallops(pg, x0, y0, x1, y1, r=6.0, segs=6, width=0.5):
    """Mây vỏ sò quanh khung: mỗi cung nửa vòng tròn bung thành `segs` đoạn, cung nối nhau ở cusp."""
    import pymupdf
    pts_all = []
    def arc(cx, cy, a0, a1):
        pts = [(cx + r * math.cos(a0 + (a1 - a0) * k / segs), cy + r * math.sin(a0 + (a1 - a0) * k / segs)) for k in range(segs + 1)]
        _polyline(pg, pts, width)                                     # mỗi cung là MỘT đường gấp khúc, như PDF in từ CAD
        pts_all.append(pts)
    n = int((x1 - x0) // (2 * r)); m = int((y1 - y0) // (2 * r))
    for k in range(n):                                                  # cạnh trên: cung lồi lên (y nhỏ)
        arc(x0 + r + 2 * r * k, y0, math.pi, 2 * math.pi)
    for k in range(m):                                                  # cạnh phải
        arc(x1, y0 + r + 2 * r * k, -math.pi / 2, math.pi / 2)
    for k in range(n):                                                  # cạnh dưới
        arc(x1 - r - 2 * r * k, y1, 0, math.pi)
    for k in range(m):                                                  # cạnh trái
        arc(x0, y1 - r - 2 * r * k, math.pi / 2, 3 * math.pi / 2)
    return pts_all


def _triangle(pg, cx, cy, no, size=10.0):
    import pymupdf
    a, b, c = pymupdf.Point(cx, cy - size), pymupdf.Point(cx - size, cy + size * 0.7), pymupdf.Point(cx + size, cy + size * 0.7)
    for p, q in ((a, b), (b, c), (c, a)):
        pg.draw_line(p, q, color=(0, 0, 0), width=0.5)
    pg.insert_text(pymupdf.Point(cx - 3, cy + 4), str(no), fontsize=8, fontname="helv")
    # chấm tròn đặc ở chân tam giác: đường kín 8 đoạn nhỏ
    dcx, dcy, dr = cx, cy + size * 0.7 + 3, 1.2
    _polyline(pg, [(dcx + dr * math.cos(2 * math.pi * k / 8), dcy + dr * math.sin(2 * math.pi * k / 8)) for k in range(9)], 0.3)


def test_rev_cloud_scallops_are_found_with_revision_number_and_lines_are_skipped():
    """Mây vỏ sò bung thành gấp khúc + tam giác số 2 có chấm ở chân: nhận đúng một mây, số 2, mọi nét của mây và tam giác nằm trong skip."""
    from lpspec import arch
    def draw(pg):
        _scallops(pg, 200, 200, 392, 320)                                # chu vi chia hết cho 2r: bốn cạnh nối kín ở góc
        _triangle(pg, 300, 180, 2)
        pg.draw_line((100, 500), (700, 500), color=(0, 0, 0), width=0.5)    # nét thường, không được vào skip
    doc, pg = _page(draw)
    rc = arch.rev_clouds(pg, [], 1.0)
    assert len(rc["clouds"]) == 1, rc["clouds"]
    c = rc["clouds"][0]
    assert c["no"] == 2 and c["n"] >= 40, c
    assert 195 < c["box"][0] < 205 and 388 < c["box"][2] < 400, c["box"]
    assert len(rc["triangles"]) == 1 and rc["triangles"][0]["no"] == 2
    assert all(not (abs(s[1] - 500) < 1 and abs(s[3] - 500) < 1) for s in rc["skip"]), "nét thường lọt vào skip"
    doc.close()


def test_regular_polygon_and_smooth_circle_are_not_clouds():
    """Hai luật TÁCH nhau: đa giác đều 12 cạnh thẳng (không có cung) và vòng tròn ghép bốn cung trơn (không có chỗ gãy) đều không phải mây."""
    import pymupdf
    from lpspec import arch
    def draw(pg):
        pts = [(300 + 60 * math.cos(2 * math.pi * k / 12), 300 + 60 * math.sin(2 * math.pi * k / 12)) for k in range(13)]
        for p, q in zip(pts, pts[1:]):
            pg.draw_line(pymupdf.Point(*p), pymupdf.Point(*q), color=(0, 0, 0), width=0.5)
        for k in range(4):                                              # bốn cung 90°, mỗi cung 6 đoạn ~4 pt, nối trơn
            a0 = k * math.pi / 2
            _polyline(pg, [(600 + 15 * math.cos(a0 + (math.pi / 2) * j / 6), 300 + 15 * math.sin(a0 + (math.pi / 2) * j / 6)) for j in range(7)])
        for k in range(6):                                              # sáu cung 60° (7 đoạn, góc trong 51°) nối trơn thành vòng lớn: cung đủ nhiều, đủ góc, nhưng KHÔNG có chỗ gãy
            a0 = k * math.pi / 3
            _polyline(pg, [(150 + 30 * math.cos(a0 + (math.pi / 3) * j / 7), 450 + 30 * math.sin(a0 + (math.pi / 3) * j / 7)) for j in range(8)])
        _polyline(pg, [(400 + 30 * math.cos(2 * math.pi * k / 12), 500 + 30 * math.sin(2 * math.pi * k / 12)) for k in range(13)])      # đa giác đều vẽ thành MỘT đường 12 đoạn dài 15 pt: không phải cung
    doc, pg = _page(draw)
    rc = arch.rev_clouds(pg, [], 1.0)
    assert rc["clouds"] == [], rc["clouds"]
    doc.close()


def test_arcs_need_short_segments_and_moderate_turns():
    """Cung của mây là gấp khúc đoạn NGẮN (0,8..9 pt): đường cong lớn bung thô thành 6 đoạn 20 pt rẽ 20° không phải cung; cùng hình thu về đoạn 3 pt thì là cung."""
    from lpspec import arch
    def curve(cx, cy, r, n=6, turn=math.radians(20)):
        return [(cx + r * math.cos(k * turn), cy + r * math.sin(k * turn)) for k in range(n + 1)]
    def draw(pg):
        _polyline(pg, curve(100, 300, 20 / (2 * math.sin(math.radians(10)))))        # dây cung 20 pt
        _polyline(pg, curve(500, 300, 3 / (2 * math.sin(math.radians(10)))))         # dây cung 3 pt
    doc, pg = _page(draw)
    arcs = arch._arcs(pg, arch.arch_cfg("rev_cloud", {}), 1.0)
    assert len(arcs) == 1 and arcs[0]["a"][0] > 400, [(a["a"], len(a["pts"])) for a in arcs]
    doc.close()


def test_same_shape_requires_exact_translation_and_two_directions():
    """B: hình chữ nhật dời (20, 0) là dời chỗ; thêm MỘT nét thật thì không; hai nét song song dời đi cũng không (cần hai hướng)."""
    from lpspec import arch
    old = [[0, 0, 40, 0], [40, 0, 40, 20], [40, 20, 0, 20], [0, 20, 0, 0]]
    new = [[s[0] + 20, s[1], s[2] + 20, s[3]] for s in old]
    assert arch._same_shape(old, new) == (20.0, 0.0)
    assert arch._same_shape(old, new[::-1]) == (20.0, 0.0)                       # thứ tự và chiều vẽ không quan trọng
    assert arch._same_shape(old, new + [[60, 10, 100, 10]]) is None             # thừa một nét
    assert arch._same_shape(old, new[:3] + [[20, 20, 20, 60]]) is None           # một nét khác hẳn
    assert arch._same_shape([[0, 0, 40, 0], [0, 5, 40, 5], [0, 10, 40, 10]], [[9, 0, 49, 0], [9, 5, 49, 5], [9, 10, 49, 10]]) is None      # chỉ một hướng
    assert arch._same_shape(old, old) is None                                    # không dời


def test_dedupe_merges_stacked_strokes():
    """Một nét 26 pt vẽ chồng 33 lần trong hộp cao 0,1 pt là MỘT nét; hai nét nối tiếp cùng đường cũng gộp; nét khác đường thì không."""
    from lpspec import arch
    S = [[100 + (k % 3) * 0.02, 50 + k * 0.003, 126 - (k % 2) * 0.02, 50 + k * 0.003] for k in range(33)]
    out = arch._dedupe(S)
    assert len(out) == 1 and abs(math.dist(out[0][:2], out[0][2:]) - 26) < 0.2, out
    assert len(arch._dedupe([[0, 0, 10, 0], [10, 0, 30, 0], [0, 5, 30, 5]])) == 2


def test_walls_need_real_thickness_and_ignore_dense_fill():
    """D: hai nét song song cách 4 pt là tường dày ≈ 70 mm ở 1:50, ≈ 710 mm ở 1:500 thì không còn là tường (quá 600 mm), ≈ 35 mm ở 1:25 cũng không (dưới 50 mm);
    mảng 10 hàng khe 1,2 pt là hatch, không phải tường."""
    from lpspec import arch
    PT_MM = 25.4 / 72
    pair = [[0, 0, 100, 0], [0, 4, 100, 4]]
    w = arch._walls(pair, lambda pt: pt * PT_MM * 50)
    assert w and abs(w["mm"] - 4 * PT_MM * 50) < 1 and w["pairs"] == 1 and abs(w["len"] - 100) < 1, w
    assert arch._walls(pair, lambda pt: pt * PT_MM * 500) is None
    assert arch._walls(pair, lambda pt: pt * PT_MM * 25) is None
    fill = [[0, k * 1.2, 100, k * 1.2] for k in range(10)]
    assert len(arch._series(fill)) == 10
    assert arch._walls(fill, lambda pt: pt * PT_MM * 50) is None
    rail = [[k * 6, 0, k * 6, 50] for k in range(5)]                             # năm nét đứng cách đều 6 pt: dãy
    assert len(arch._series(rail)) == 5
    assert arch._series([[0, 0, 100, 0], [0, 2, 100, 2], [0, 40, 100, 40], [0, 42, 100, 42]]) == set()      # hai bức tường song song: không phải dãy


def test_leaders_touch_note_and_run_away():
    """C: nét một đầu ở mép khung ghi chú, đầu kia đi xa là đường dóng; nét chạy dọc cạnh chữ thì không."""
    from lpspec import arch
    note = [("MÓC TREO BẢO TRÌ", [300, 100, 380, 112])]
    hit, tot, who = arch._leaders([[296, 106, 200, 220]], note)
    assert hit > 0 and who == "MÓC TREO BẢO TRÌ", (hit, who)
    hit2, _, _ = arch._leaders([[300, 114, 380, 114]], note)                       # gạch chân dọc theo chữ
    assert hit2 == 0
    hit3, _, _ = arch._leaders([[296, 106, 288, 118]], note)                       # nét ngắn 14 pt ló ra khỏi khung chữ 13 pt: dấu tick, không phải đường dóng
    assert hit3 == 0


def test_scale_from_title_line_and_from_axes():
    from lpspec import arch
    assert arch.scale_in("BLOCK - LEVEL 3 FLOOR PLAN          TỈ LỆ/SCALE:  1 : 100") == 100
    assert arch.scale_in("TỈ LỆ: 1/50") == 50
    assert arch.scale_in("Tỉ lệ/ Scale:") == 0
    ax = ({"A": ((100, 50), (100, 500)), "B": ((241.7, 50), (241.7, 500)), "C": ((383.4, 50), (383.4, 500)), "D": ((525.1, 50), (525.1, 500))}, {})
    dims = [(5000, (170, 60)), (5000, (312, 60)), (5000, (454, 60))]        # 141,7 pt × 25,4/72 × 100 = 5000 mm
    assert arch.scale_by_axes(ax, dims) == 100
    assert arch.scale_by_axes(ax, dims[:2]) == 0                                 # chưa đủ ba cặp
    assert arch._size_vi(100, 0).startswith("35 mm trên giấy (")
    assert arch._size_vi(100, 100) == "≈ 3,5 m thật" and arch._size_vi(10, 50) == "≈ 180 mm thật"


def _geo(segs_new=(), segs_old=(), box=None, near=""):
    S = [*segs_new, *segs_old]
    xs = [v for s in S for v in (s[0], s[2])]; ys = [v for s in S for v in (s[1], s[3])]
    L = lambda ss: sum(math.hypot(s[2] - s[0], s[3] - s[1]) for s in ss)
    return {"kind": "net", "way_old": (0, 0, 0), "way_new": (0, 0, 0), "bits": [], "hatch_old": 0.0, "hatch_new": 0.0, "box": box or [min(xs), min(ys), max(xs), max(ys)],
            "len_old": L(segs_old), "len_new": L(segs_new), "n": len(S), "n_old": len(segs_old), "n_new": len(segs_new), "shift": (0.0, 0.0), "near": near,
            "segs_old": [list(s) for s in segs_old], "segs_new": [list(s) for s in segs_new]}


def _ctx(**over):
    base = {"vs": [], "scales": {}, "scale_sheet": 100, "scale_axes": 100, "objs": {"old": [], "new": []}, "clouds": {"old": [], "new": []}, "wet": False, "ax_box": [0, 0, 2000, 1400]}
    base.update(over)
    return base


def test_points_describe_wall_with_real_size_and_location():
    """D qua points(): cặp nét song song 300 pt cách 2 pt ở 1:100 → tường dày ≈ 710 mm? không: 2 pt × 0,353 × 100 = 71 mm → 70 mm; dài ≈ 10,6 m; vị trí có phòng gần nhất."""
    from lpspec import arch
    g = _geo(segs_new=[[500, 300, 800, 300], [500, 302, 800, 302]], near="phòng B1.01 KHO")
    big, small = arch.points([], [g], 2000, 1400, 1, ({}, {}), "0151", ctx=_ctx())
    p = (big + small)[0]
    assert p["what"] == "tuong" and p["scale"] == 100, (p["what"], p["scale"])
    assert p["new_lines"][0].startswith("Thêm nét đôi cách nhau ≈ 70 mm (dạng tường, vách, rãnh, bệ), dài ≈ 10,6 m thật") and "phòng B1.01 KHO" in p["new_lines"][0], p["new_lines"]
    assert p["say"].startswith("thêm nét đôi 70 ") and "tường" not in p["say"] and len(p["say"]) <= 40
    assert p["old_lines"][0].startswith("Chưa có các nét mới")


def test_points_inside_design_cloud_say_so_and_whole_cloud_does_not_repeat():
    """A: điểm trong mây nhỏ ghi 'Thiết kế khoanh mây điều chỉnh lần 3' và nhãn mang △3; mây trùm cả hình không lặp ở từng điểm."""
    from lpspec import arch
    g = _geo(segs_new=[[500, 300, 700, 300], [700, 300, 700, 400], [500, 300, 500, 400]])
    ctx = _ctx(clouds={"old": [], "new": [{"box": [480, 280, 720, 420], "n": 40, "no": 3}, {"box": [0, 0, 2000, 1400], "n": 500, "no": 1, "whole": True}]})
    big, small = arch.points([], [g], 2000, 1400, 1, ({}, {}), "0151", ctx=ctx)
    p = (big + small)[0]
    assert p["cloud_tk"]["no"] == 3 and p["new_lines"][0].startswith("Thiết kế khoanh mây điều chỉnh lần 3. ") and p["say"].startswith("△3 · "), p
    g2 = _geo(segs_new=[[1500, 1000, 1700, 1000], [1700, 1000, 1700, 1100], [1500, 1000, 1500, 1100]])
    big, small = arch.points([], [g2], 2000, 1400, 1, ({}, {}), "0151", ctx=ctx)
    q = (big + small)[0]
    assert q["cloud_tk"].get("whole") and not q["new_lines"][0].startswith("Thiết kế") and "△" not in q["say"], q


def test_points_moved_shape_is_quiet_and_not_clouded():
    """B qua points(): hình chữ nhật dời 30 pt → what doi_cho, quiet, cloud False, ghi độ dời; thêm một nét thật thì thành nét thường và vẫn khoanh."""
    from lpspec import arch
    old = [[100, 100, 160, 100], [160, 100, 160, 140], [160, 140, 100, 140], [100, 140, 100, 100]]
    new = [[s[0], s[1] + 30, s[2], s[3] + 30] for s in old]
    g = _geo(segs_new=new, segs_old=old)
    big, small = arch.points([], [g], 2000, 1400, 1, ({}, {}), "0151", ctx=_ctx())
    p = (big + small)[0]
    assert p["what"] == "doi_cho" and p["quiet"] and p["cloud"] is False and p["move"] == [0.0, 30.0], p
    assert "Dời ≈ 1,1 m thật (11 mm trên giấy) theo phương đứng" in p["new_lines"][0], p["new_lines"]
    g2 = _geo(segs_new=new + [[200, 100, 260, 100]], segs_old=old)
    big, small = arch.points([], [g2], 2000, 1400, 1, ({}, {}), "0151", ctx=_ctx())
    q = (big + small)[0]
    assert q["what"] != "doi_cho" and q.get("cloud") is not False, q["what"]


def test_points_leader_and_hatch_and_plain_lines():
    """C, E, F qua points(): đường dóng gọi tên ghi chú; mảng gạch chéo tờ chống thấm ra m²; nét thường ghi hướng và kích thước thật; ngoài vùng trục thì mm trên giấy."""
    from lpspec import arch
    notes = [{"kind": "ghi_chu", "val": "MÓC TREO BẢO TRÌ", "key": "MÓC TREO BẢO TRÌ", "box": [600, 100, 700, 112]}]
    g = _geo(segs_new=[[596, 106, 500, 220]])
    big, small = arch.points([], [g], 2000, 1400, 1, ({}, {}), "0151", ctx=_ctx(objs={"old": [], "new": notes}))
    p = (big + small)[0]
    assert p["what"] == "duong_dong" and "MÓC TREO BẢO TRÌ" in p["new_lines"][0] and p["say"].startswith("dóng ghi chú"), p
    h = _geo(segs_new=[[300 + k * 4, 300, 340 + k * 4, 340] for k in range(12)])
    h["hatch_new"], h["bits"] = 500.0, [[300, 300, 388, 340]]
    big, small = arch.points([], [h], 2000, 1400, 5, ({}, {}), "0905", ctx=_ctx(wet=True))
    q = (big + small)[0]
    assert q["what"] == "gach_cheo" and "THÊM ≈" in q["new_lines"][0] and "m² thật" in q["new_lines"][0], q["new_lines"]
    f = _geo(segs_new=[[100, 100, 100, 400]])
    big, small = arch.points([], [f], 2000, 1400, 1, ({}, {}), "0151", ctx=_ctx())
    r = (big + small)[0]
    assert r["what"] == "net" and r["new_lines"][0].startswith("Thêm ≈ 10,6 m thật nét thẳng đứng (1 nét)"), r["new_lines"]
    mixed = {"kind": "ghi_chu", "old": "", "new": "LAN CAN KÍNH", "box": [100, 90, 160, 98], "box_old": [100, 90, 160, 98], "has_old": False, "has_new": True}
    big, small = arch.points([mixed], [_geo(segs_new=[[100, 100, 390, 100]])], 2000, 1400, 1, ({}, {}), "0151", ctx=_ctx())
    m = (big + small)[0]                                                         # điểm hỗn hợp (chữ + nét dài 290 pt cùng một mây): dòng 'Hình vẽ' thành 'Nét vẽ: …' có kích thước thật, loại điểm vẫn là thêm
    assert m["type"] == "them" and len(big + small) == 1 and any(t.startswith("Nét vẽ: Thêm ≈ 10,2 m thật") for t in m["new_lines"]) and not any(t.startswith("Hình vẽ") for t in m["new_lines"]), m["new_lines"]
    out = _geo(segs_new=[[100, 100, 100, 400]], box=[2100, 100, 2101, 400])        # ngoài vùng trục: không quy ra mét
    out["segs_new"] = [[2100, 100, 2100, 400]]
    big, small = arch.points([], [out], 2300, 1400, 1, ({}, {}), "0151", ctx=_ctx())
    assert "mm trên giấy (ngoài hình vẽ có tỉ lệ)" in (big + small)[0]["new_lines"][0], (big + small)[0]["new_lines"]


def test_points_without_ctx_keep_old_behaviour():
    """Gọi points() như ca thử cũ (không ctx): không có what, dòng 'Hình vẽ' như trước."""
    from lpspec import arch
    g = _geo(segs_new=[[100, 100, 100, 400]])
    big, small = arch.points([], [g], 2000, 1400, 1, ({}, {}), "0151")
    p = (big + small)[0]
    assert "what" not in p and p["new_lines"][0].startswith("Hình vẽ: thêm")


def test_skip_mask_flags_only_segments_on_marks():
    import numpy as np
    from lpspec import arch
    S = np.array([[10.0, 10.0, 30.0, 10.0], [100.0, 100.0, 140.0, 100.0]])
    m = arch._skip_mask(S, [(10.0, 10.0, 30.0, 10.0)])
    assert m.tolist() == [True, False]


def test_rev_legend_reads_each_revision_line_and_keeps_cloud_marks_apart():
    """Bảng điều chỉnh của thiết kế: ba tam giác khác số xếp thành cột, bên phải mỗi tam giác một dòng tiếng Việt và một dòng dịch. Mỗi lần điều chỉnh lấy đúng dòng trên cùng của hàng mình;
    dòng tiêu đề của bảng, chữ ở xa bên phải (nhãn trục, khung tên) và dòng dịch không lẫn vào. Một tam giác đứng riêng cạnh mây vẫn là dấu của mây, không phải bảng."""
    import pymupdf

    from lpspec import arch
    rows = {1: ("HE LAM MAT DUNG DIEU CHINH", "UPDATED LOUVER SYSTEM"), 2: ("VACH KINH THANH HE LAM TRUC C14", "REPLACED CURTAIN WALL"), 3: ("MAT BANG DIEU CHINH", "UPDATED FLOOR PLANS")}
    def draw(pg):
        pg.insert_text(pymupdf.Point(60, 372), "CAP NHAT / REVISION NOTES", fontsize=8, fontname="helv")          # tiêu đề bảng, ngay trên hàng đầu
        for k, (vi, en) in rows.items():
            y = 400 + 40 * (k - 1)
            _triangle(pg, 70, y, k)
            pg.insert_text(pymupdf.Point(95, y - 1), vi, fontsize=8, fontname="helv")
            pg.insert_text(pymupdf.Point(95, y + 9), en, fontsize=8, fontname="helv")
            pg.insert_text(pymupdf.Point(430, y - 1), "D24", fontsize=8, fontname="helv")                         # nhãn trục ở xa cùng hàng
        _scallops(pg, 300, 80, 492, 200)
        _triangle(pg, 400, 60, 2)                                                                                # dấu của mây, không thuộc bảng
    doc, pg = _page(draw)
    rc = arch.rev_clouds(pg, [], 1.0)
    assert [(l["no"], l["text"]) for l in rc["legend"]] == [(k, rows[k][0]) for k in (1, 2, 3)], rc["legend"]
    assert len(rc["clouds"]) == 1 and rc["clouds"][0]["no"] == 2, rc["clouds"]                                    # tam giác của bảng không bỏ phiếu cho mây
    doc.close()


def test_points_name_a_very_long_single_line_and_a_removed_void_cross():
    """Trong nhóm nét thẳng có hai vật nhận được bằng hình: một đường rất dài chạy suốt hình (1 hoặc 2 nét, từ 15 m thật) và dấu chéo của ô trống.
    Chỗ hai luật tách: đường 14 m không phải đường dài; đường dài mà bản kia cũng có nét dài tương đương là nét đổi; dấu chéo có ở cả hai bản không phải thêm hay bỏ dấu chéo."""
    from lpspec import arch
    one = lambda **kw: (lambda r: (r[0] + r[1])[0])(arch.points([], [_geo(**kw)], 2000, 1400, 1, ({}, {}), "0151", ctx=_ctx()))
    p = one(segs_old=[[200, 300, 800, 300]])                             # 600 pt ở 1:100 = 21,2 m thật, một nét, chỉ ở bản cũ
    assert p["what"] == "duong_dai" and p["say"].startswith("bỏ đường dài ≈ 21,2 m"), (p["what"], p["say"])
    assert p["old_lines"][0].startswith("Bỏ một đường thẳng dài ≈ 21,2 m thật chạy suốt hình"), p["old_lines"]
    assert one(segs_old=[[200, 300, 590, 300]])["what"] == "net"         # 13,8 m: chưa tới ngưỡng
    assert one(segs_old=[[200, 300, 800, 300]], segs_new=[[200, 320, 800, 320]])["what"] == "net"      # bên kia cũng có đường dài: đường dời đi, không gọi là bỏ đường dài
    cross = [[400, 300, 500, 360], [400, 360, 500, 300]]
    q = one(segs_old=cross)
    assert q["what"] == "dau_cheo" and q["say"].startswith("bỏ dấu chéo ô "), (q["what"], q["say"])
    assert arch._cross(cross) and arch._cross([[400, 300, 500, 360]]) is None and arch._cross([[400, 300, 500, 360], [400, 310, 500, 370]]) is None      # một đường chéo, hay hai đường chéo cùng chiều: không phải dấu chéo
    dashed = [[400, 300, 420, 312], [440, 324, 460, 336], [480, 348, 500, 360], [400, 360, 420, 348], [440, 336, 460, 324], [480, 312, 500, 300]]
    assert arch._cross(dashed)                                           # dấu chéo vẽ bằng nét đứt
    assert one(segs_old=cross, segs_new=[[402, 300, 502, 360], [402, 360, 502, 300]])["what"] != "dau_cheo"   # cả hai bản đều có dấu chéo


def test_repeats_mark_the_same_line_change_on_several_sheets():
    """Cùng một đường bị bỏ ở nhiều tờ: mỗi điểm mang `same_as` là các tờ còn lại; khác chỗ theo trục hoặc chỉ có ở một tờ thì không gắn; chạy lại không cộng dồn."""
    from lpspec import arch
    pt = lambda say, where, what="duong_dai": {"type": "net", "what": what, "say": say, "where": where}
    sheets = [{"short": "0151", "points": [pt("bỏ đường dài ≈ 76,6 m", "trục C8–C9 / D18 · cạnh ghi chú “A”")]},
              {"short": "0152", "points": [pt("△2 · bỏ đường dài ≈ 76,6 m", "trục C8–C9 / D18"), pt("bỏ đường dài ≈ 34,9 m", "trục C9–C10 / D20–D21")]},
              {"short": "0153", "points": [pt("bỏ đường dài ≈ 76,6 m", "trục C8–C9 / D18"), pt("bỏ đường dài ≈ 76,6 m", "trục C1–C2 / D18"), {"type": "sua", "say": "x", "where": "trục C8–C9 / D18"}]}]
    assert arch.repeats(sheets) == 3 and arch.repeats(sheets) == 3
    assert sheets[0]["points"][0]["same_as"] == ["0152", "0153"] and sheets[1]["points"][0]["same_as"] == ["0151", "0153"]
    assert "same_as" not in sheets[1]["points"][1] and "same_as" not in sheets[2]["points"][1] and "same_as" not in sheets[2]["points"][2]


def test_symbol_fit_finds_the_rotation_scale_and_place_of_a_library_block():
    """Khối ký hiệu lấy từ thư viện được đặt cho trùng hình thiết kế: đúng góc, đúng cỡ, đúng chỗ. Khối không đối xứng nên 90° và 270° là hai kết quả khác nhau."""
    import ezdxf
    from lpspec import cad_shopdrawing_sheet as cs
    tmp = Path(tempfile.mkdtemp())
    try:
        lib = ezdxf.new("R2018", setup=False)
        blk = lib.blocks.new("O-CAM")
        blk.add_lwpolyline([(-150, 0), (150, 0), (150, 100), (-150, 100), (-150, 0)], dxfattribs={"layer": "0"})
        blk.add_line((0, 100), (0, 300), dxfattribs={"layer": "0"})                                              # chân đấu: làm khối mất đối xứng trên dưới
        blk.add_text("O CAM", dxfattribs={"layer": "0"})                                                           # chữ trong khối không tính vào hình
        lib.saveas(tmp / "thu-vien.dxf")
        assert cs.symbol_library({"library": str(tmp / "thu-vien.dxf")}) == tmp / "thu-vien.dxf"
        assert cs.symbol_library({"library": str(tmp / "thu-vien.dxf"), "on": False}) is None and cs.symbol_library({"library": str(tmp / "khong-co.dxf")}) is None
        assert cs.symbol_names(tmp / "thu-vien.dxf") == ["O-CAM"]
        doc = cs.new_document()
        blocks = cs.import_symbols(doc, tmp / "thu-vien.dxf", ["O-CAM", "KHONG-CO", None])
        assert list(blocks) == ["O-CAM"] and "O-CAM" in doc.blocks and len(blocks["O-CAM"]) == 2
        assert cs.import_symbols(doc, tmp / "thu-vien.dxf", ["O-CAM"]).keys() == blocks.keys()                    # chép lần hai không vỡ, không nhân đôi

        def moved(deg, k, dx, dy):
            c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
            return [[(dx + k * (x * c - y * s), dy + k * (x * s + y * c)) for x, y in q] for q in blocks["O-CAM"]]
        for deg in (0, 90, 180, 270, 45):
            fit = cs.symbol_fit(blocks["O-CAM"], moved(deg, .5, 12000, -3400), 24)
            assert fit["rotation"] == deg and abs(fit["scale"] - .5) < 1e-6 and fit["score"] < 1e-6, (deg, fit)
            assert math.dist(fit["insert"], (12000, -3400)) < 1e-3, (deg, fit)
        up, down = cs.symbol_fit(blocks["O-CAM"], moved(90, 1, 0, 0), 24), cs.symbol_fit(blocks["O-CAM"], moved(270, 1, 0, 0), 24)
        assert up["rotation"] == 90 and down["rotation"] == 270                                                   # hai hướng tách nhau
        rough = cs.symbol_fit(blocks["O-CAM"], [[(0, 0), (300, 0), (300, 300), (0, 300), (0, 0)]], 24)           # hình thiết kế khác hẳn: vẫn đặt được, điểm trùng kém
        assert rough["score"] > .05 and abs(rough["scale"] - 1.0) < 1e-6
        e = cs.add_symbol(doc, doc.modelspace(), "O-CAM", up, "NTC-E-SOCKET", 211)
        assert e.dxftype() == "INSERT" and e.dxf.layer == "NTC-E-SOCKET" and e.dxf.rotation == 90 and e.dxf.get("color", 256) == 256
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_symbol_plan_names_beat_kinds_and_only_blocks_of_the_library_count():
    """Loại thiết bị dùng khối nào: mẫu tên ở bảng ký hiệu thắng loại; khối không có trong thư viện thì nhóm đó giữ nét vẽ lại; tắt thì không nhóm nào dùng khối."""
    from lpspec import electrical_shop as es
    items = {"g1": {"kind": "ổ cắm", "name": "Ổ cắm đôi 16A"}, "g2": {"kind": "ổ cắm", "name": "Ổ cắm sàn"}, "g3": {"kind": "đèn", "name": "Đèn âm trần"}, "g4": {"kind": "công tắc", "name": None}}
    shop = {"symbols": {"on": True, "kinds": {"ổ cắm": "O-CAM", "công tắc": "CONG-TAC"}, "names": {"sàn": "O-CAM-SAN"}}}
    assert es.symbol_plan(items, shop) == {"g1": "O-CAM", "g2": "O-CAM-SAN", "g4": "CONG-TAC"}
    assert es.symbol_plan(items, shop, have={"O-CAM"}) == {"g1": "O-CAM"}
    assert es.symbol_plan(items, {"symbols": {**shop["symbols"], "on": False}}) == {} and es.symbol_plan(items, {}) == {}
    real = es.shop_cfg()["symbols"]
    from lpspec import cad_shopdrawing_sheet as cs
    assert set(real["kinds"].values()) <= set(cs.symbol_names(cs.symbol_library(real)))                           # thư viện đi kèm có đủ khối mà quy định nêu


def test_dimension_style_takes_its_own_colours_only_when_the_rules_give_them():
    """Kích thước của shop điện có màu riêng (đường, đường gióng, chữ) khi quy định nêu; không nêu thì vẫn là kiểu theo lớp của mẫu, hai kiểu không lẫn nhau."""
    from lpspec import cad_shopdrawing_sheet as cs, electrical_shop as es
    doc, std = cs.new_document(), cs.standard()
    plain = cs.dim_style(doc, "A3", 50, std)
    tinted = cs.dim_style(doc, "A3", 50, std, {"line": 9, "ext": 9, "text": 31})
    assert plain != tinted and cs.dim_style(doc, "A3", 50, std, {"text": 31, "ext": 9, "line": 9}) == tinted
    get = lambda name, key: doc.dimstyles.get(name).dxf.get(key)
    assert (get(tinted, "dimclrd"), get(tinted, "dimclre"), get(tinted, "dimclrt")) == (9, 9, 31)
    assert get(plain, "dimclrt") in (None, 0, 256) and get(plain, "dimscale") == get(tinted, "dimscale") == 50
    n = cs.add_chain(doc, doc.modelspace(), [0, 1000, 2500], True, 0, "A3", 50, "NTC-ANNO-DIM-X", std, 111, colors={"line": 9, "ext": 9, "text": 31})
    dims = [e for e in doc.modelspace() if e.dxftype() == "DIMENSION"]
    assert n == 2 and {e.dxf.dimstyle for e in dims} == {tinted} and all(e.dxf.get("color", 256) == 256 for e in dims)
    shop = es.shop_cfg()
    assert shop["dim_colors"] == {"line": 9, "ext": 9, "text": 31}
    assert all(c["note"] == c["conduit"] != 254 for c in shop["colors"].values())                                 # nhãn dây mang màu ống của hệ, không còn màu xám 254


def _legend_doc(drop: str | None = None):
    """Tài liệu có bảng KÝ HIỆU – MÔ TẢ tự dựng: hai nhóm cột đặt cạnh nhau dùng chung nét kẻ ngang, dòng song ngữ, một dòng chỉ có nét ống, một dòng nhiều khối.
    `drop`: tên khối bị bỏ khỏi ô ký hiệu (để thử phá: ca thử phải đỏ khi bảng mất một khối)."""
    from lpspec import cad_shopdrawing_sheet as cs
    doc = cs.new_document()
    for name in ("SK", "SW", "JB1", "JB2", "JB3", "LAMP"):
        blk = doc.blocks.new(name)
        blk.add_circle((0, 0), 20)
        blk.add_line((0, 0), (0, 40))
    msp, std = doc.modelspace(), cs.standard()
    text = lambda s, x, y: msp.add_text(s, height=25, dxfattribs={"layer": "TXT", "insert": (x, y)})
    for x in (100, 1020):                                              # hai nhóm cột: tiêu đề song ngữ
        text("KÝ HIỆU", x, 1000)
        text("SYMBOL", x, 970)
        text("MÔ TẢ", x + 320, 1000)
        text("DESCRIPTION", x + 320, 970)
    for y in (1040, 940, 820, 700, 580):                               # nét kẻ ngang dùng chung cho cả hai nhóm, hơi nghiêng như bảng vẽ tay
        msp.add_line((80, y), (1900, y + 4), dxfattribs={"layer": "GRID"})
    for x in (80, 300, 1000, 1200, 1900):
        msp.add_line((x, 580), (x, 1040), dxfattribs={"layer": "GRID"})
    rows = [(100, 890, "Ổ CẮM ĐÔI 16A, KHÔNG CÓ CÔNG TẮC", "DOUBLE SOCKET 16A, WITHOUT SWITCH"), (100, 770, "CÔNG TẮC 1 CHIỀU", "1-WAY SWITCH"), (100, 650, "ỐNG PVC D20", "PVC CONDUIT D20"),
            (1020, 890, "HỘP ĐẤU NỐI", "JUNCTION BOX"), (1020, 770, "ĐÈN ÂM TRẦN", "RECESSED LIGHT")]
    for x, y, vn, en in rows:
        text(vn, x + 220, y)
        text(en, x + 220, y - 30)
    put = lambda name, at: None if name == drop else msp.add_blockref(name, at, dxfattribs={"layer": "SYM"})
    put("SK", (190, 880)), put("SW", (190, 760))
    for name, x in (("JB1", 1030), ("JB2", 1090), ("JB3", 1150)):
        put(name, (x, 880))
    put("LAMP", (1100, 760))
    doc.layers.add("E-ONG", color=211)
    msp.add_lwpolyline([(120, 640), (260, 640)], dxfattribs={"layer": "E-ONG", "linetype": cs.conduit_linetype(doc, "D20", std), "const_width": 0})
    return doc


def _expect_legend(rows: list) -> None:
    got = {r["description"]: r for r in rows}
    assert [r["table"] for r in rows] == [1, 1, 1, 2, 2], [(r["table"], r["description"]) for r in rows]        # hai nhóm cột là hai bảng, mỗi dòng chỉ một lần
    socket = got["Ổ CẮM ĐÔI 16A, KHÔNG CÓ CÔNG TẮC"]
    assert socket["description_en"] == "DOUBLE SOCKET 16A, WITHOUT SWITCH" and socket["blocks"] == ["SK"] and socket["lines"] == [], socket
    assert got["CÔNG TẮC 1 CHIỀU"]["blocks"] == ["SW"] and got["CÔNG TẮC 1 CHIỀU"]["description_en"] == "1-WAY SWITCH"
    conduit = got["ỐNG PVC D20"]
    assert conduit["blocks"] == [] and conduit["description_en"] == "PVC CONDUIT D20"
    assert [(x["layer"], x["color"], x["linetype"], x["width"], x["kind"]) for x in conduit["lines"]] == [("E-ONG", 211, "D20", 0.0, "LWPOLYLINE")]   # màu theo lớp, kiểu nét thật, bề rộng 0
    assert got["HỘP ĐẤU NỐI"]["blocks"] == ["JB1", "JB2", "JB3"] and got["ĐÈN ÂM TRẦN"]["blocks"] == ["LAMP"]    # nhóm cột bên phải không nhặt ký hiệu của nhóm bên trái


def test_read_legend_pairs_each_symbol_with_its_description_row_in_both_column_groups():
    """Bảng ký hiệu tự dựng: ký hiệu ghép đúng dòng mô tả song ngữ ở cả hai nhóm cột, dòng chỉ có nét lấy màu theo lớp, dòng nhiều khối lấy hết khối từ trái sang phải."""
    from lpspec import cad_shopdrawing_sheet as cs
    doc = _legend_doc()
    before = len(list(doc.modelspace()))
    _expect_legend(cs.read_legend(doc))
    assert len(list(doc.modelspace())) == before                                                                 # chỉ đọc, không sửa tài liệu
    try:
        _expect_legend(cs.read_legend(_legend_doc(drop="SW")))                                                   # thử phá: bảng mất khối công tắc thì ca thử phải đỏ
    except AssertionError:
        pass
    else:
        raise AssertionError("bảng mất một khối mà ca thử vẫn xanh")


def test_read_legend_splits_rows_by_text_when_the_table_has_no_grid_and_ignores_pages_without_headers():
    """Không có nét kẻ: dòng chia theo khoảng cách giữa các dòng chữ, ô ký hiệu cắt theo vị trí tiêu đề; tệp không có tiêu đề cột thì không đọc được dòng nào."""
    from lpspec import cad_shopdrawing_sheet as cs
    doc = cs.new_document()
    blk = doc.blocks.new("SK")
    blk.add_circle((0, 0), 20)
    msp = doc.modelspace()
    text = lambda s, x, y: msp.add_text(s, height=25, dxfattribs={"layer": "TXT", "insert": (x, y)})
    assert cs.read_legend(doc) == []
    text("SYMBOL", 100, 1000), text("DESCRIPTION", 420, 1000)
    for y, vn, en in ((900, "Ổ CẮM ĐƠN", "SINGLE SOCKET"), (780, "ĐÈN ỐP TRẦN", "CEILING LAMP")):
        text(vn, 330, y), text(en, 330, y - 30)
    msp.add_blockref("SK", (190, 890))
    rows = cs.read_legend(doc)
    assert [(r["description"], r["description_en"], r["blocks"]) for r in rows] == [("Ổ CẮM ĐƠN", "SINGLE SOCKET", ["SK"]), ("ĐÈN ỐP TRẦN", "CEILING LAMP", [])]


def test_conduit_linetype_makes_one_complex_linetype_with_the_size_written_in_it():
    """Kiểu nét tên cỡ ống: gạch 6 mm, chữ cỡ ống cao 2 mm giữa tim nét, theo kiểu chữ của mẫu; gọi hai lần không nhân đôi; đọc lại được sau khi ghi tệp."""
    import ezdxf
    from lpspec import cad_shopdrawing_sheet as cs
    doc, std = cs.new_document(), cs.standard()
    assert cs.conduit_linetype(doc, "D20", std) == "D20" and cs.conduit_linetype(doc, "D20", std) == "D20"
    assert sum(1 for lt in doc.linetypes if lt.dxf.name == "D20") == 1
    tags = [(t.code, t.value) for t in doc.linetypes.get("D20").pattern_tags.tags]
    codes = [c for c, _ in tags]
    assert 340 in codes and (9, "D20") in tags and (74, 2) in tags                                               # phức: có chữ nhúng "D20", chữ xoay theo nét
    dash = [v for c, v in tags if c == 49]
    assert dash[0] == cs.CONDUIT_DASH_MM and all(v < 0 for v in dash[1:]) and abs(sum(abs(v) for v in dash) - dict(tags)[40]) < 1e-6
    assert (45, -std["text_mm"]["A3-A2-A1"][0] / 2) in tags and (46, 1.0) in tags                                # chữ cao đúng cỡ chữ nhỏ (kiểu chữ cao cố định 2 mm, S = 1), nằm giữa tim nét
    style_handle = dict(tags)[340]
    assert doc.entitydb.get(style_handle).dxf.name == cs.text_style(doc, "A3", "small", std)
    assert cs.conduit_linetype(doc, "D100", std) == "D100" and "D100" in doc.linetypes
    assert cs.linetype_scale(doc, 50) == 1.0                                                                     # mẫu đặt PSLTSCALE = 1: nét tính theo mm giấy
    doc.header["$PSLTSCALE"] = 0
    assert cs.linetype_scale(doc, 50) == 50.0
    doc.header["$PSLTSCALE"] = 1
    doc.modelspace().add_lwpolyline([(0, 0), (6000, 0)], dxfattribs={"linetype": "D20", "const_width": 0, "ltscale": cs.linetype_scale(doc, 50)})
    tmp = Path(tempfile.mkdtemp())
    try:
        doc.saveas(tmp / "ong.dxf")
        back = ezdxf.readfile(tmp / "ong.dxf")
        again = [(t.code, t.value) for t in back.linetypes.get("D20").pattern_tags.tags]
        assert again == tags and next(iter(back.modelspace().query("LWPOLYLINE"))).dxf.linetype == "D20"
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    try:
        cs.conduit_linetype(doc, " ", std)
    except ValueError:
        pass
    else:
        raise AssertionError("cỡ ống rỗng phải bị từ chối")


def test_legend_key_and_names_find_the_block_of_a_design_description():
    """Mô tả ở bảng ký hiệu của hồ sơ thiết kế tra ra khối: chuẩn hoá bỏ dấu, hoa, bỏ dấu câu, gộp khoảng trắng, dùng chung lúc ghi lẫn lúc tra; tệp .json kèm thư viện."""
    from lpspec import cad_shopdrawing_sheet as cs
    assert cs.legend_key("  Ổ cắm đôi 16A,  KHÔNG có công tắc ") == "O CAM DOI 16A KHONG CO CONG TAC" == cs.legend_key("Ổ CẮM ĐÔI 16A, KHÔNG CÓ CÔNG TẮC.")
    assert cs.legend_key("ĐÈN (1x18W)") == "DEN 1X18W" and cs.legend_key(None) == "" and cs.legend_key("ỐNG PVC D20") == "ONG PVC D20"
    tmp = Path(tempfile.mkdtemp())
    try:
        lib = tmp / "thu-vien.dxf"
        assert cs.legend_names(lib) == {} and cs.legend_info(lib) == {} and cs.legend_names(None) == {}           # chưa có tệp .json: rỗng, không lỗi
        names = {"Ổ CẮM ĐÔI 16A, KHÔNG CÓ CÔNG TẮC": "LP-NT-A", "CÔNG TẮC 1 CHIỀU (MỘT BỘ)": "LP-NT-B", "CÔNG TẮC 2 CHIỀU (MỘT BỘ)": "LP-NT-C"}
        (tmp / "thu-vien.json").write_text(json.dumps({"names": names, "conduits": {"D20": {"color": 3, "linetype": "Continuous"}}, "junction": ["LP-NT-J"], "source": "m.dxf"}, ensure_ascii=False), encoding="utf-8")
        got = cs.legend_names(lib)
        assert got == {cs.legend_key(k): v for k, v in names.items()} and cs.legend_info(lib)["conduits"]["D20"]["color"] == 3
        assert cs.legend_block(got, "Ổ cắm đôi 16A, không có công tắc") == "LP-NT-A"                              # khớp nguyên câu sau chuẩn hoá
        assert cs.legend_block(got, "CÔNG TẮC 1 CHIỀU") == "LP-NT-B"                                              # mô tả ngắn hơn, nằm trọn trong đúng một tên
        assert cs.legend_block(got, "CÔNG TẮC (MỘT BỘ)") is None and cs.legend_block(got, "CÔNG TẮC") is None    # không khớp nguyên cụm, hoặc nhiều tên cùng khớp: không đoán
        assert cs.legend_block(got, "CÔNG") is None                                                               # một từ: không đoán
        assert cs.legend_block(got, "") is None and cs.legend_block({}, "Ổ cắm") is None
        (tmp / "thu-vien.json").write_text("{không phải json", encoding="utf-8")
        assert cs.legend_names(lib) == {}                                                                         # tệp hỏng: rỗng
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_visible_outline_skips_hidden_parts_of_a_dynamic_block_and_the_script_takes_the_table_into_a_library():
    """Khối động của nhà thầu chứa mọi trạng thái, phần không dùng đánh cờ invisible: chỉ nét đang hiện được rút; `--bang` rút khối theo bảng, ghi .json kèm thư viện, hộp đấu nối nêu số nhánh."""
    import importlib.util

    import ezdxf
    from lpspec import cad_shopdrawing_sheet as cs
    spec = importlib.util.spec_from_file_location("tao_thu_vien_ky_hieu", Path(__file__).resolve().parents[1] / "scripts" / "tao_thu_vien_ky_hieu.py")
    tv = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tv)
    doc = _legend_doc()
    for way, n in (("BOX-3-WAY", 3), ("BOX-2-WAY-S", 2)):                                                        # khối con mang tên trạng thái, hộp đấu nối thật là khối lồng
        inner = doc.blocks.new(way)
        inner.add_circle((0, 0), 20)
        inner.add_line((0, 0), (0, 60))
    for name, shown in (("JB1", "BOX-3-WAY"), ("JB2", "BOX-2-WAY-S")):
        doc.blocks.delete_block(name, safe=False)
        dyn = doc.blocks.new(name)
        for way in ("BOX-3-WAY", "BOX-2-WAY-S"):
            dyn.add_blockref(way, (0, 0), dxfattribs={"invisible": int(way != shown)})
    assert len(cs.block_outline(doc.blocks.get("JB1"))) == 4 and len(cs.visible_outline(doc.blocks.get("JB1"))) == 2   # block_outline vẽ chồng cả hai trạng thái
    assert tv.junction_ways(doc, "JB1") == (3, False) and tv.junction_ways(doc, "JB2") == (2, True) and tv.junction_ways(doc, "SK") == (None, False)
    shapes, info, rows = tv.from_legend(doc, "mau.dxf")
    assert info["names"][cs.legend_key("Ổ CẮM ĐÔI 16A, KHÔNG CÓ CÔNG TẮC")] == "LP-NT-O-CAM-DOI-16A-KHONG-CO-CONG-TAC" and "LP-NT-ONG-PVC-D20" not in shapes
    assert info["groups"] == {"HOP DAU NOI": ["LP-NT-HOP-DAU-NOI-1", "LP-NT-HOP-DAU-NOI-2", "LP-NT-HOP-DAU-NOI-3"]} and info["names"]["HOP DAU NOI"] == "LP-NT-HOP-DAU-NOI-1"
    assert info["junction"] == info["groups"]["HOP DAU NOI"] and info["junction_ways"] == {"LP-NT-HOP-DAU-NOI-1": 3, "LP-NT-HOP-DAU-NOI-2": 2} and info["junction_straight"] == ["LP-NT-HOP-DAU-NOI-2"]
    assert info["conduits"] == {"D20": {"color": 211, "linetype": "D20"}} and info["source"] == "mau.dxf" and "/" not in info["source"]
    assert all(name.startswith("LP-NT-") and name.isascii() for name in shapes) and len(shapes) == 6                # ổ cắm, công tắc, 3 hộp đấu nối, đèn: mỗi khối nguồn một lần
    tmp = Path(tempfile.mkdtemp())
    try:
        src, lib = tmp / "nguon.dxf", tmp / "thu-vien.dxf"
        doc.saveas(src)
        import io
        import contextlib
        argv, sys.argv = sys.argv, ["tao_thu_vien_ky_hieu.py", "--tu", str(src), "--bang", "--out", str(lib)]
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                assert tv.main() == 0
        finally:
            sys.argv = argv
        assert "LP-NT-HOP-DAU-NOI-1" in cs.symbol_names(lib) and cs.legend_names(lib)["HOP DAU NOI"] == "LP-NT-HOP-DAU-NOI-1" and cs.legend_info(lib)["source"] == "nguon.dxf"
        assert cs.legend_block(cs.legend_names(lib), "Hộp đấu nối") == "LP-NT-HOP-DAU-NOI-1" and len(ezdxf.readfile(lib).blocks.get("LP-NT-O-CAM-DOI-16A-KHONG-CO-CONG-TAC")) >= 1
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_device_marks_chain_rows_and_columns_to_the_nearest_wall_and_break_at_partitions():
    """Kích thước định vị thiết bị (DI-23): thiết bị cùng hàng thành một chuỗi ngang qua tâm từng thiết bị, khép vào mặt tường gần nhất ở hai đầu; cùng cột thành chuỗi dọc;
    mặt tường nằm giữa hai thiết bị là tường ngăn nên chuỗi ngắt thành hai phòng; hai chuỗi cùng bộ mốc chỉ ghi một; mặt tường ngắn không cắt qua hàng không ngắt chuỗi.
    Chỗ luật mới và "không có tường" tách nhau: không có mặt tường thì chuỗi chỉ nối các thiết bị và không ngắt ở tường ngăn. Thiết bị một mình xa mọi tường: không ghi gì."""
    from lpspec import electrical_shop as es
    walls = [((0, 0), (0, 6000)), ((5000, 0), (5000, 6000)), ((5120, 0), (5120, 6000)), ((9000, 0), (9000, 6000)), ((0, 0), (9000, 0)), ((0, 6000), (9000, 6000))]
    faces = es.split_faces(walls, 800)                                                                              # hai phòng, tường ngăn 120 mm ở x = 5000..5120
    devices = [(1500, 3000), (3500, 3000), (7000, 3000), (7000, 1500)]                                              # hàng đèn y = 3000 qua cả hai phòng; phòng phải thêm một đèn ở hàng y = 1500
    chains = es.device_marks(devices, faces, 100, 3000, 200)
    hor, ver = [c for c in chains if c["hor"]], [c for c in chains if not c["hor"]]
    assert [(c["line"], c["marks"]) for c in hor] == [(1500, [(5120.0, True), (7000, False), (9000.0, True)]), (3000, [(0.0, True), (1500, False), (3500, False), (5000.0, True)])]   # phòng trái khép vào 0 và 5000; phòng phải (hàng 3000) trùng bộ mốc với hàng 1500 nên chỉ ghi một
    assert [(c["line"], c["marks"]) for c in ver] == [(1500, [(0.0, True), (3000, False), (6000.0, True)]), (7000, [(0.0, True), (1500, False), (3000, False), (6000.0, True)])]       # cột 3500 trùng cột 1500: bỏ
    assert [c["n_dev"] for c in chains] == [1, 2, 1, 2]
    short = es.split_faces(walls + [((2500, 4000), (2500, 6000))], 800)                                             # cột ngắn x = 2500 không cắt qua hàng y = 3000: không ngắt chuỗi
    assert [c["marks"] for c in es.device_marks(devices, short, 100, 3000, 200) if c["hor"]] == [c["marks"] for c in hor]
    bare = es.device_marks(devices, None, 100, 3000, 200)                                                           # không có mặt tường: không khép, không ngắt
    assert [(c["hor"], c["marks"]) for c in bare] == [(True, [(1500, False), (3500, False), (7000, False)]), (False, [(1500, False), (3000, False)])]
    assert es.device_marks([(4500, 3000)], es.split_faces([((0, 0), (0, 6000)), ((9000, 0), (9000, 6000)), ((0, -1000), (9000, -1000)), ((0, 7000), (9000, 7000))], 800), 100, 3000, 200) == []   # một mình, tường xa hơn tầm
    assert es.device_marks([], faces, 100, 3000, 200) == [] and es.device_marks([(1500, 3000), (1500, 3050)], None, 100, 3000, 200) == []    # hai đèn trùng cột, cách 50 mm (dưới min_mm): mốc gộp còn một, không chuỗi
    close = es.device_marks([(1500, 3000), (1550, 3010)], faces, 100, 3000, 200)                                 # hai đèn sát nhau: gộp thành một mốc, khép vào tường trái; tường phải cách 3450 mm quá tầm
    assert [(c["line"], c["marks"]) for c in close] == [(3010, [(0.0, True), (1500, False)]), (1550, [(0.0, True), (3000, False), (6000.0, True)])]


def test_device_dims_are_drawn_on_their_own_layer_only_on_the_device_sheet_and_can_be_switched_off():
    """Trong bộ shop: kích thước định vị thiết bị nằm trên lớp riêng, điểm đo bám tâm thiết bị và mặt tường, các tờ phân line và ống đóng băng lớp đó, tờ thiết bị không;
    tắt `device_dims.on` thì không có kích thước nào và bảng kê ghi 0."""
    import tempfile

    import ezdxf

    from lpspec import cad_shopdrawing_sheet as cs, electrical_view as ev
    from lpspec.engines import PT_MM
    box = lambda x, y: [[(x, y), (x + 10, y), (x + 10, y + 10), (x, y + 10), (x, y)]]
    s = {"scale": 100, "wires": [{"pts": [(400, 400), (500, 400)]}], "shop": [{"pts": [(400, 400), (500, 400), (500, 404)], "new": False, "circuit": "M1"}], "homes": [],
         "devices": [{"g": "a", "polys": box(400, 395)}, {"g": "a", "polys": box(500, 395)}, {"g": "b", "polys": box(700, 595)}, {"g": "c", "polys": box(600, 415)}],
         "circuits": [{"id": "M1", "devices": [0, 1], "wires": [0], "panels": ["DB-H-23/L8"]}]}
    items = {"a": {"kind": "đèn", "name": "Đèn LED"}, "b": {"kind": "loa", "name": "Loa trần"}, "c": {"kind": "ổ cắm", "name": "Ổ cắm"}}
    walls = [((380, 300), (380, 500)), ((640, 380), (640, 420)), ((300, 300), (700, 300))]                          # mặt tường đứng x = 380 pt cắt qua hàng đèn y = 400 pt; mặt x = 640 quá tầm
    k = PT_MM * 100
    with tempfile.TemporaryDirectory() as tmp:
        info = ev._dxf(Path(tmp) / "w.dxf", s, items, (2384, 1684), {"no": "E-1", "title": "Mặt bằng"}, {"shop": {"model_layout": "shared"}}, None, None, walls)
        assert info["device_dims"] == {"n": 2, "chains": 1, "layer": "NTC-ANNO-DIM-TB"}                            # một chuỗi: tường - đèn - đèn; loa một mình không có tường trong tầm; ổ cắm không thuộc loại ghi
        doc = ezdxf.readfile(Path(tmp) / "w.dxf")
        dims = sorted((e for e in doc.modelspace() if e.dxftype() == "DIMENSION" and e.dxf.layer == "NTC-ANNO-DIM-TB"), key=lambda e: e.dxf.defpoint2[0])
        assert len(dims) == 2 and round(dims[0].dxf.defpoint2[0]) == round(380 * k) and round(dims[0].get_measurement()) == round(25 * k) and round(dims[1].get_measurement()) == round(100 * k)
        assert round(dims[0].dxf.defpoint2[1]) == round((1684 - 400) * k) and dims[0].dxf.get("angle", 0) == 0     # điểm đo nằm đúng hàng tâm đèn
        views = {l["name"]: max(l["viewports"], key=lambda v: v["size_mm"][0]) for l in cs.read_back(Path(tmp) / "w.dxf")["layouts"] if l["viewports"]}
        assert "NTC-ANNO-DIM-TB" not in views["04"]["frozen"] and all("NTC-ANNO-DIM-TB" in views[n]["frozen"] for n in views if n != "04")
        off = ev._dxf(Path(tmp) / "o.dxf", s, items, (2384, 1684), {"no": "E-1", "title": "Mặt bằng"}, {"shop": {"device_dims": {"on": False}, "model_layout": "shared"}}, None, None, walls)
        assert off["device_dims"] == {"n": 0, "chains": 0, "layer": None} and off["dims"] == info["dims"]            # tắt: không kích thước thiết bị, kích thước của hệ không đổi
        assert not any(e.dxftype() == "DIMENSION" and e.dxf.layer == "NTC-ANNO-DIM-TB" for e in ezdxf.readfile(Path(tmp) / "o.dxf").modelspace())



# ---- DI-27/28: hộp đấu nối là khối theo số nhánh, tuyến ống mang kiểu nét cỡ ống, hai cách trình bày tuyến (tờ ống + kéo dây gộp, hay tách tờ ống và tờ kéo dây)
def _jbox_library(tmp: Path, ways: bool = True) -> Path:
    """Thư viện khối tự dựng kèm tệp .json: một ổ cắm và bốn khối hộp đấu nối vẽ như khối của nhà thầu (vòng tròn ở gốc khối, nhánh vươn tới 56): chữ T (đông, bắc, tây),
    chữ L (đông, bắc), thẳng (đông, tây), chữ thập. `ways=False`: tệp .json không có junction_ways (thư viện chỉ có tên theo bảng ký hiệu)."""
    import ezdxf
    lib = ezdxf.new("R2018", setup=False)

    def box(name, dirs):
        blk = lib.blocks.new(name)
        blk.add_circle((0, 0), 30, dxfattribs={"layer": "0"})
        for d in dirs:
            c, s = math.cos(math.radians(d)), math.sin(math.radians(d))
            blk.add_lwpolyline([(30 * c - 12 * s, 30 * s + 12 * c), (56 * c - 12 * s, 56 * s + 12 * c), (56 * c + 12 * s, 56 * s - 12 * c), (30 * c + 12 * s, 30 * s - 12 * c)], dxfattribs={"layer": "0"})
    box("JB-T", (0, 90, 180)), box("JB-L", (0, 90)), box("JB-I", (0, 180)), box("JB-X", (0, 90, 180, 270))
    sk = lib.blocks.new("O-CAM")
    sk.add_lwpolyline([(-150, 0), (150, 0), (150, 100), (-150, 100), (-150, 0)], dxfattribs={"layer": "0"})
    sk.add_line((0, 100), (0, 300), dxfattribs={"layer": "0"})
    path = tmp / "thu-vien.dxf"
    lib.saveas(path)
    info = {"names": {"Ổ CẮM ĐÔI 16A": "O-CAM", "HỘP ĐẤU NỐI": "JB-T"}, "junction": ["JB-T", "JB-L", "JB-I", "JB-X"], "source": "thu.dxf"}
    if ways:
        info.update({"junction_ways": {"JB-T": 3, "JB-L": 2, "JB-I": 2, "JB-X": 4}, "junction_straight": ["JB-I"]})
    (tmp / "thu-vien.json").write_text(json.dumps(info, ensure_ascii=False), encoding="utf-8")
    return path


def _d27_sample():
    """Tuyến ống (điểm PDF, 1:100) có đủ kiểu nút: chữ T ở (500, 400) với ba nhánh tây, nam, đông; thẳng xuyên ở (760, 600) và ở (600, 400) nhờ đoạn về tủ đi tiếp sang đông;
    chữ L ở (950, 900); chữ thập ở (1150, 700); mười đầu còn lại một nhánh. Mạch L1 và L6 đi chung đoạn (400, 400)-(500, 400). Mười lăm nút, mười một đoạn khác nhau, mười một tuyến."""
    box = lambda x, y: [[(x, y), (x + 10, y), (x + 10, y + 10), (x, y + 10), (x, y)]]
    pts = [(400, 400), (500, 440), (600, 400), (700, 600), (820, 600), (900, 900), (950, 950), (1100, 700), (1200, 700), (1150, 650), (1150, 750)]
    shop = [{"pts": [(400, 400), (500, 400), (500, 440)], "new": False, "circuit": "M1"}, {"pts": [(500, 400), (600, 400)], "new": False, "circuit": "M1"},
            {"pts": [(400, 400), (500, 400)], "new": False, "circuit": "M6"},
            {"pts": [(700, 600), (760, 600)], "new": False, "circuit": "M2"}, {"pts": [(760, 600), (820, 600)], "new": False, "circuit": "M2"},
            {"pts": [(900, 900), (950, 900)], "new": False, "circuit": "M3"}, {"pts": [(950, 900), (950, 950)], "new": False, "circuit": "M3"},
            {"pts": [(1100, 700), (1150, 700)], "new": False, "circuit": "M4"}, {"pts": [(1150, 700), (1200, 700)], "new": False, "circuit": "M4"},
            {"pts": [(1150, 650), (1150, 700)], "new": False, "circuit": "M4"}, {"pts": [(1150, 700), (1150, 750)], "new": False, "circuit": "M4"}]
    s = {"scale": 100, "wires": [], "shop": shop, "homes": [{"pts": [(600, 400), (650, 400), (650, 300)], "circuit": "M1", "to": "DB-H-23"}],
         "devices": [{"g": "a", "polys": box(x - 5, y - 5)} for x, y in pts],
         "circuits": [{"id": "M1", "devices": [0, 1, 2], "wires": [], "panels": ["DB-H-23/L1"]}, {"id": "M6", "devices": [0], "wires": [], "panels": ["DB-H-23/L6"]},
                      {"id": "M2", "devices": [3, 4], "wires": [], "panels": ["DB-H-23/L2"]}, {"id": "M3", "devices": [5, 6], "wires": [], "panels": ["DB-H-23/L3"]},
                      {"id": "M4", "devices": [7, 8, 9, 10], "wires": [], "panels": ["DB-H-23/L4"]}]}
    return s, {"a": {"kind": "đèn", "name": "Đèn LED"}}


def _d27_build(tmp: Path, name: str, over: dict, s=None, items=None, lib: Path | None = None):
    from lpspec import electrical_view as ev
    s0, items0 = _d27_sample()
    shop = {**over}
    shop.setdefault("model_layout", "shared")                           # các ca DI-27/28 tả Model dùng chung; ca frames (DI-32) tự ghi khoá này
    if lib is not None:
        shop["symbols"] = {**(shop.get("symbols") or {}), "library": str(lib)}
    path = tmp / name
    return ev._dxf(path, s or s0, items or items0, (2384, 1684), {"no": "E-1", "title": "Mặt bằng"}, {"shop": shop}), path


def test_junction_block_is_chosen_by_branch_count_and_turned_to_the_route():
    """Hộp đấu nối (DI-27b): số nhánh đếm từ hướng tuyến đi ra khỏi nút (đoạn xuyên qua cho hai nhánh đối nhau); hai nhánh đối nhau lấy khối thẳng, vuông góc lấy khối chữ L
    (hai ca phải TÁCH nhau); khối xoay bội 90° cho nhánh của khối trùng hướng tuyến; số nhánh không có khối (một nhánh ở đây) thì None. Hướng nhánh của khối đọc từ nét của khối."""
    import ezdxf
    from lpspec import cad_shopdrawing_sheet as cs, electrical_shop as es
    assert es.node_ways((0, 0), [((0, 0), (100, 0)), ((0, 0), (0, -100)), ((-100, 0), (0, 0))]) == {0, 270, 180}
    assert es.node_ways((50, 0), [((0, 0), (100, 0))]) == {0, 180} and es.node_ways((50, 40), [((0, 0), (100, 0))]) == set()            # xuyên qua: hai nhánh; cách tim 40 mm: không
    assert es.node_ways((0, 0), [((0, 0), (100, 3)), ((0, 0), (100, -3))]) == {0}                                                      # hai đoạn gần trùng hướng gộp một
    assert es.node_ways((0, 0), [((0, 0), (10, 0))]) == set()                                                                           # đoạn ngắn hơn dung sai bỏ qua
    assert es.conduit_size(1, {}) == "D20" and es.conduit_size(5, {"default": "D20", "rules": []}) == "D20"                            # luật rỗng: mọi đoạn D20
    rules = {"default": "D20", "rules": [{"min_circuits": 3, "size": "D25"}, {"min_circuits": 5, "size": "D32"}]}
    assert [es.conduit_size(n, rules) for n in (1, 2, 3, 4, 5, 9)] == ["D20", "D20", "D25", "D25", "D32", "D32"]
    tmp = Path(tempfile.mkdtemp())
    try:
        lib = _jbox_library(tmp)
        info = cs.legend_info(lib)
        doc = ezdxf.readfile(lib)
        arms = {name: es.block_arms(cs.visible_outline(doc.blocks.get(name))) for name in info["junction"]}
        assert arms == {"JB-T": {0, 90, 180}, "JB-L": {0, 90}, "JB-I": {0, 180}, "JB-X": {0, 90, 180, 270}}, arms
        assert es.block_arms([[(0, 10), (10, 0), (0, -10), (-10, 0), (0, 10)]]) == {0, 90, 180, 270} and es.block_arms([]) == set()   # khối tròn đều: bốn hướng
        assert es.junction_fit({0, 180}, info, arms) == ("JB-I", 0.0) and es.junction_fit({90, 270}, info, arms) == ("JB-I", 90.0)    # thẳng
        assert es.junction_fit({0, 90}, info, arms) == ("JB-L", 0.0) and es.junction_fit({180, 270}, info, arms) == ("JB-L", 180.0)   # chữ L: khác khối, khác góc với ca thẳng
        assert es.junction_fit({0, 270}, info, arms) == ("JB-L", 270.0) and es.junction_fit({90, 180}, info, arms) == ("JB-L", 90.0)
        assert es.junction_fit({0, 180, 270}, info, arms) == ("JB-T", 180.0) and es.junction_fit({0, 90, 270}, info, arms) == ("JB-T", 270.0)
        assert es.junction_fit({0, 90, 180, 270}, info, arms) == ("JB-X", 0.0)
        assert es.junction_fit({0}, info, arms) is None and es.junction_fit(set(), info, arms) is None                                 # không có khối một nhánh: giữ chấm
        assert es.junction_fit({180, 270}, info, None) == ("JB-L", 0.0)                                                                # không biết nhánh của khối: khối đúng số nhánh, góc 0
        assert es.junction_fit({0, 180}, cs.legend_info(_jbox_library(tmp, ways=False)), arms) is None and es.junction_fit({0, 180}, {}, arms) is None
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_rounded_polyline_puts_an_arc_at_every_corner_and_keeps_straight_runs():
    """Tuyến bo góc của tờ kéo dây: mỗi chỗ đổi hướng thành cung tiếp xúc hai đoạn (bulge = tan(góc quay/4), dấu theo chiều rẽ), đoạn kề ngắn thì bán kính thu lại cho tiếp điểm không quá nửa đoạn;
    đoạn thẳng hàng, điểm trùng, bán kính 0 thì không đổi hình."""
    from lpspec import electrical_shop as es
    left = es.rounded([(0, 0), (100, 0), (100, 100)], 10)
    assert [(round(x, 6), round(y, 6), round(b, 4)) for x, y, b in left] == [(0, 0, 0.0), (90, 0, 0.4142), (100, 10, 0.0), (100, 100, 0.0)]      # rẽ trái: cung ngược chiều kim đồng hồ
    right = es.rounded([(0, 0), (100, 0), (100, -100)], 10)
    assert round(right[1][2], 4) == -0.4142 and [(round(x, 6), round(y, 6)) for x, y, _ in right[1:3]] == [(90, 0), (100, -10)]                 # rẽ phải: cung thuận chiều kim đồng hồ
    assert es.rounded([(0, 0), (50, 0), (100, 0)], 10) == [(0, 0, 0.0), (50, 0, 0.0), (100, 0, 0.0)]                                            # thẳng hàng: không bo
    assert es.rounded([(0, 0), (100, 0), (100, 100)], 0) == [(0, 0, 0.0), (100, 0, 0.0), (100, 100, 0.0)]
    tight = es.rounded([(0, 0), (10, 0), (10, 100)], 50)
    assert tight[1][:2] == (5, 0) and tight[2][:2] == (10, 5) and round(tight[1][2], 4) == 0.4142                                                # đoạn 10: tiếp điểm lùi 5, cung vẫn tiếp xúc
    assert es.rounded([(0, 0), (0, 0), (100, 0), (100, 0), (100, 100)], 10) == left                                                              # điểm trùng bỏ
    forty = es.rounded([(0, 0), (100, 0), (200, 100)], 10)                                                                                       # rẽ 45°: cung 45°, tiếp điểm cách đỉnh R·tan(22,5°)
    assert round(forty[1][2], 4) == round(math.tan(math.radians(45) / 4), 4) and round(100 - forty[1][0], 4) == round(10 * math.tan(math.radians(22.5)), 4)
    assert es.rounded([(0, 0), (100, 0)], 10) == [(0, 0, 0.0), (100, 0, 0.0)] and es.rounded([], 10) == []


def test_symbol_plan_takes_the_block_from_the_library_legend_between_names_and_kinds():
    """`symbol_plan` với `legend` (tệp .json kèm thư viện): mẫu tên của quy định thắng, rồi tới bảng ký hiệu của thư viện (khớp nguyên câu hoặc nằm trọn trong một tên), rồi tới loại;
    không có `legend` thì như cũ."""
    from lpspec import cad_shopdrawing_sheet as cs, electrical_shop as es
    tmp = Path(tempfile.mkdtemp())
    try:
        legend = cs.legend_names(_jbox_library(tmp))
        items = {"g1": {"kind": "ổ cắm", "name": "Ổ cắm đôi 16A"}, "g2": {"kind": "hộp", "name": "Hộp đấu nối"}, "g3": {"kind": "ổ cắm", "name": "Ổ cắm sàn"}, "g4": {"kind": "đèn", "name": "Đèn"}}
        shop = {"symbols": {"on": True, "kinds": {"ổ cắm": "KIND-SK"}, "names": {"sàn": "NAME-SAN"}}}
        assert es.symbol_plan(items, shop, legend=legend) == {"g1": "O-CAM", "g2": "JB-T", "g3": "NAME-SAN"}                            # bảng ký hiệu thắng loại; mẫu tên thắng bảng ký hiệu
        assert es.symbol_plan(items, shop) == {"g1": "KIND-SK", "g3": "NAME-SAN"} and es.symbol_plan(items, shop, legend={}) == {"g1": "KIND-SK", "g3": "NAME-SAN"}
        assert es.symbol_plan(items, shop, have={"JB-T"}, legend=legend) == {"g2": "JB-T"}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_build_puts_junction_blocks_on_nodes_and_conduit_linetypes_by_circuit_count():
    """Trong bộ shop (DI-27): mỗi nút là một khối đúng số nhánh, xoay đúng, cỡ `junction.size_mm` trên giấy nhân tỉ lệ, trên lớp hộp đấu nối màu `junction.color`; nút không có khối giữ chấm;
    tuyến ống bề rộng 0 mang kiểu nét cỡ ống, luật rỗng ra toàn D20, có luật thì đoạn hai mạch chung D25 và tuyến tách đa tuyến ở chỗ đổi cỡ; thư viện không có junction_ways
    hoặc tắt `junction.on` thì toàn chấm; tắt `conduit_sizes.on` thì nét liền có bề rộng, không kiểu nét."""
    import ezdxf
    from lpspec import cad_shopdrawing_sheet as cs
    from lpspec.engines import PT_MM
    k = PT_MM * 100
    tmp = Path(tempfile.mkdtemp())
    try:
        lib = _jbox_library(tmp)
        info, path = _d27_build(tmp, "a.dxf", {"junction": {"size_mm": 3.0, "color": 6}}, lib=lib)
        assert (info["junctions"], info["counts"]["dots"], info["route_sheets"], info["symbols"]["junction_blocks"]) == (5, 10, "merged", ["JB-I", "JB-L", "JB-T", "JB-X"]), info
        assert info["sizes"] == {"D20": 12} and info["routes"] == {"LIGHTING": 11} and info["counts"]["labels"] == 11 and info["leaders"] == 0
        doc = ezdxf.readfile(path)
        msp = doc.modelspace()
        boxes = {(round(e.dxf.insert[0] / k), round((1684 - e.dxf.insert[1] / k))): (e.dxf.name, e.dxf.rotation) for e in msp if e.dxftype() == "INSERT" and e.dxf.layer == "NTC-E-JBOX-LIGHTING"}
        assert boxes == {(500, 400): ("JB-T", 180.0), (600, 400): ("JB-I", 0.0), (760, 600): ("JB-I", 0.0), (950, 900): ("JB-L", 180.0), (1150, 700): ("JB-X", 0.0)}, boxes
        e = next(e for e in msp if e.dxftype() == "INSERT" and e.dxf.name == "JB-X")
        assert abs(e.dxf.xscale * 112 - 3.0 * 100) < 1e-6 and e.dxf.get("color", 256) == 256 and doc.layers.get("NTC-E-JBOX-LIGHTING").dxf.color == 6        # cạnh dài 112 của khối thu về 3 mm giấy ở 1:100
        routes = [e for e in msp if e.dxftype() == "LWPOLYLINE" and e.dxf.layer == "NTC-E-CONDUIT-LIGHTING" and not (e.closed and len(e) == 2)]
        dots = [e for e in msp if e.dxftype() == "LWPOLYLINE" and e.dxf.layer == "NTC-E-CONDUIT-LIGHTING" and e.closed and len(e) == 2]
        assert len(routes) == 12 and len(dots) == 10 and all(e.dxf.linetype == "D20" and e.dxf.const_width == 0 and e.dxf.ltscale == cs.linetype_scale(doc, 100, info["linetype_pattern"]) for e in routes)
        assert "D20" in doc.linetypes and (9, "D20") in [(t.code, t.value) for t in doc.linetypes.get("D20").pattern_tags.tags]            # kiểu nét phức có chữ D20
        # luật cỡ ống: đoạn hai mạch chung là D25, tuyến L1 tách thành hai đa tuyến ở chỗ đổi cỡ
        sized, path2 = _d27_build(tmp, "b.dxf", {"conduit_sizes": {"rules": [{"min_circuits": 2, "size": "D25"}]}}, lib=lib)
        assert sized["sizes"] == {"D20": 11, "D25": 2} and sized["routes"] == {"LIGHTING": 12} and sized["junctions"] == 5
        doc2 = ezdxf.readfile(path2)
        fat = [e for e in doc2.modelspace() if e.dxftype() == "LWPOLYLINE" and e.dxf.layer == "NTC-E-CONDUIT-LIGHTING" and e.dxf.linetype == "D25"]
        assert len(fat) == 2 and all(sorted(round(p[0] / k) for p in e.get_points("xy")) == [400, 500] for e in fat)
        # thư viện không có junction_ways, hoặc tắt junction: toàn chấm; tắt kiểu nét: nét liền có bề rộng như trước
        plain, path3 = _d27_build(tmp, "c.dxf", {}, lib=_jbox_library(tmp / "khong", ways=False) if (tmp / "khong").mkdir() is None else None)
        assert (plain["junctions"], plain["counts"]["dots"], plain["symbols"]["junction_blocks"]) == (0, 15, [])
        off, path4 = _d27_build(tmp, "d.dxf", {"junction": {"on": False}, "conduit_sizes": {"on": False}}, lib=lib)
        assert (off["junctions"], off["counts"]["dots"], off["sizes"]) == (0, 15, {})
        doc4 = ezdxf.readfile(path4)
        old = [e for e in doc4.modelspace() if e.dxftype() == "LWPOLYLINE" and e.dxf.layer == "NTC-E-CONDUIT-LIGHTING" and not (e.closed and len(e) == 2)]
        assert len(old) == 12 and all(e.dxf.get("linetype", "BYLAYER") == "BYLAYER" for e in old) and sum(1 for e in old if abs(e.dxf.const_width - .35 * 100) < 1e-6) == 11   # tuyến về tủ không bề rộng như trước
        assert not any(e.dxftype() == "INSERT" and e.dxf.layer.startswith("NTC-E-JBOX") for e in doc4.modelspace()) and "NTC-E-JBOX-LIGHTING" not in doc4.layers
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_route_sheets_split_makes_a_conduit_sheet_and_a_wiring_sheet_per_system_and_merged_keeps_one():
    """DI-28: `route_sheets` = split cho mỗi hệ TỜ ỐNG (ẩn nhãn dây và tuyến dây kéo) rồi TỜ KÉO DÂY (ẩn tuyến ống và kích thước; hiện hộp đấu nối); tuyến dây kéo bề rộng 0 bo góc
    trên lớp riêng; mỗi nhãn một mũi dẫn có đầu mũi tên, đầu mũi chạm giữa đoạn, gãy một lần, chữ nằm ngang; nhãn về tủ theo `wiring.home_label`; tờ chia phần có cho cả hai loại.
    merged (mặc định) giữ một tờ ống + kéo dây, không mũi dẫn, không lớp dây kéo. Tắt mọi khoá mới thì số đối tượng Model bằng bản mặc định với thư viện mặc định."""
    import ezdxf
    from lpspec import cad_shopdrawing_sheet as cs
    from lpspec.engines import PT_MM
    k = PT_MM * 100
    tmp = Path(tempfile.mkdtemp())
    try:
        lib = _jbox_library(tmp)
        merged, pm = _d27_build(tmp, "m.dxf", {}, lib=lib)
        split, ps = _d27_build(tmp, "s.dxf", {"route_sheets": "split"}, lib=lib)
        assert [r["kind"] for r in merged["layouts"]] == ["cover", "list", "legend", "circuits", "devices", "line", "conduit"]
        assert [r["kind"] for r in split["layouts"]] == ["cover", "list", "legend", "circuits", "devices", "line", "conduit", "wiring"]
        assert split["layouts"][6]["title"].startswith("MẶT BẰNG BỐ TRÍ ỐNG CHIẾU SÁNG") and split["layouts"][7]["title"].startswith("MẶT BẰNG KÉO DÂY CHIẾU SÁNG")
        assert merged["layouts"][6]["title"].startswith("MẶT BẰNG ỐNG + KÉO DÂY CHIẾU SÁNG")
        assert (split["route_sheets"], split["leaders"], split["counts"]["labels"], split["counts"]["homes"], split["wiring"], split["junctions"]) == ("split", 12, 11, 1, {"LIGHTING": 12}, 5)
        assert (merged["route_sheets"], merged["leaders"], merged["wiring"]) == ("merged", 0, {"LIGHTING": 0})
        views = {l["name"]: max(l["viewports"], key=lambda v: v["size_mm"][0]) for l in cs.read_back(ps)["layouts"] if l["viewports"]}
        assert {"NTC-ANNO-TEXT-LIGHTING", "NTC-E-WIRING-LIGHTING"} <= set(views["06"]["frozen"]) and not {"NTC-E-CONDUIT-LIGHTING", "NTC-E-JBOX-LIGHTING", "NTC-ANNO-DIM-LIGHTING"} & set(views["06"]["frozen"])
        assert {"NTC-E-CONDUIT-LIGHTING", "NTC-ANNO-DIM-LIGHTING"} <= set(views["07"]["frozen"]) and not {"NTC-E-WIRING-LIGHTING", "NTC-E-JBOX-LIGHTING", "NTC-ANNO-TEXT-LIGHTING"} & set(views["07"]["frozen"])
        assert {"NTC-E-JBOX-LIGHTING", "NTC-E-WIRING-LIGHTING", "NTC-E-CONDUIT-LIGHTING"} <= set(views["04"]["frozen"]) and {"NTC-E-JBOX-LIGHTING", "NTC-E-WIRING-LIGHTING"} <= set(views["05"]["frozen"])
        doc = ezdxf.readfile(ps)
        msp = list(doc.modelspace())
        wiring = [e for e in msp if e.dxftype() == "LWPOLYLINE" and e.dxf.layer == "NTC-E-WIRING-LIGHTING"]
        assert len(wiring) == 12 and all(e.dxf.const_width == 0 for e in wiring) and doc.layers.get("NTC-E-WIRING-LIGHTING").dxf.color == 4   # màu ống của hệ chiếu sáng
        curved = [e for e in wiring if any(abs(p[4]) > 1e-9 for p in e.get_points("xyseb"))]
        assert len(curved) == 2 and all(len(e) == 4 for e in curved)                                                                            # tuyến L1 và đoạn về tủ có một góc: hai tiếp điểm thay đỉnh góc
        arc = next(p for e in curved for p in e.get_points("xyseb") if abs(p[4]) > 1e-9)
        assert abs(abs(arc[4]) - math.tan(math.radians(90) / 4)) < 1e-6                                                                        # góc vuông: cung 90°
        leaders = [e for e in msp if e.dxftype() == "LEADER" and e.dxf.layer == "NTC-ANNO-TEXT-LIGHTING"]
        labels = [e for e in msp if e.dxftype() == "TEXT" and e.dxf.layer == "NTC-ANNO-TEXT-LIGHTING"]
        assert len(leaders) == len(labels) == 12 and all(len(e.vertices) == 3 and e.dxf.get("has_arrowhead", 1) == 1 for e in leaders) and all(e.dxf.rotation == 0 for e in labels)
        tips = {(round(e.vertices[0][0] / k, 1), round(1684 - e.vertices[0][1] / k, 1)) for e in leaders}
        assert {(450.0, 400.0), (500.0, 420.0), (550.0, 400.0), (730.0, 600.0), (925.0, 900.0), (1150.0, 675.0), (650.0, 350.0)} <= tips, tips   # đầu mũi ở giữa đoạn; đoạn về tủ: giữa đoạn dài nhất
        up = next(e for e in leaders if round(e.vertices[0][0] / k, 1) == 450.0)
        assert abs(up.vertices[1][0] - up.vertices[0][0]) < 1e-6 and abs(up.vertices[1][1] - up.vertices[0][1] - 4.0 * 100) < 1e-6 and up.vertices[2][1] == up.vertices[1][1] and up.vertices[2][0] > up.vertices[1][0]   # đoạn ngang: lên 4 mm giấy rồi kệ sang phải
        side = next(e for e in leaders if round(e.vertices[0][0] / k, 1) == 500.0)
        dx, dy = side.vertices[1][0] - side.vertices[0][0], side.vertices[1][1] - side.vertices[0][1]
        assert dx > 0 and abs(dx - dy) < 1e-6 and abs(math.hypot(dx, dy) - 4.0 * 100) < 1e-6 and side.vertices[2][1] == side.vertices[1][1]     # đoạn dọc: chếch 45° lên phải 4 mm giấy rồi kệ ngang: vẫn gãy một lần
        st = doc.dimstyles.get(leaders[0].dxf.dimstyle)
        assert st.dxf.name.endswith("_LDR") and st.dxf.dimasz == 2.0 and st.dxf.dimscale == 100 and st.dxf.get("dimldrblk", "") == "" and not st.dxf.hasattr("dimldrblk_handle")   # đầu mũi tên đặc, không phải chấm tròn của kiểu kích thước mẫu
        assert doc.dimstyles.get(st.dxf.name[:-4]).dxf.get("dimldrblk", "") == "_DotSmall"                                                        # kiểu kích thước của mẫu vẫn chấm tròn, không bị sửa
        texts = sorted(e.dxf.text for e in labels)
        assert texts.count("(L1+N+E) (L6+N+E)") == 1 and "TỚI DB-H-23/L1" in texts and texts.count("(L4+N+E)") == 4 and not any(" · " in t for t in texts)
        shelf = next(e for e in labels if e.dxf.text == "(L2+N+E)")
        lead = next(e for e in leaders if round(e.vertices[0][0] / k, 1) == 730.0)
        assert abs(shelf.dxf.insert[0] - lead.vertices[1][0] - .5 * 200) < 1e-6 and abs(shelf.dxf.insert[1] - lead.vertices[1][1] - .3 * 200) < 1e-6 and lead.vertices[2][0] > shelf.dxf.insert[0]   # chữ nằm trên kệ, kệ dài qua hết chữ
        mdoc = ezdxf.readfile(pm)
        assert not any(e.dxftype() == "LEADER" for e in mdoc.modelspace()) and "NTC-E-WIRING-LIGHTING" not in mdoc.layers
        assert [e.dxf.text for e in mdoc.modelspace() if e.dxftype() == "TEXT" and e.dxf.layer == "NTC-ANNO-TEXT-LIGHTING" and " · " in e.dxf.text] == ["M1 · DB-H-23"]   # merged: nhãn về tủ như cũ
        # tờ lớn: tờ chia phần có cho cả tờ ống lẫn tờ kéo dây, đều kèm mặt bằng vị trí; tờ tổng của hai loại ẩn nhãn dây
        s, items = _d27_sample()
        big = {**s, "devices": s["devices"] + [{"g": "a", "polys": [[(1900, 1400), (1910, 1400), (1910, 1410), (1900, 1410), (1900, 1400)]]}]}
        parts, pp = _d27_build(tmp, "p.dxf", {"route_sheets": "split"}, s=big, lib=lib)
        kinds = [r["kind"] for r in parts["layouts"]]
        assert parts["n_parts"] == 4 and kinds == ["cover", "list", "legend", "circuits", "devices", "line", "conduit", *["part"] * 4, "wiring", *["wiring_part"] * 4], kinds
        back = {l["name"]: l for l in cs.read_back(pp)["layouts"]}
        wp = next(r for r in parts["layouts"] if r["kind"] == "wiring_part")
        assert len(back[wp["layout"]]["viewports"]) == 2 and "NTC-ANNO-TEXT-LIGHTING" not in wp["frozen"] and "NTC-E-CONDUIT-LIGHTING" in wp["frozen"]
        wt = next(r for r in parts["layouts"] if r["kind"] == "wiring")
        assert "NTC-ANNO-TEXT-LIGHTING" in wt["frozen"] and "MẶT BẰNG KÉO DÂY CHIẾU SÁNG - PHẦN 1" in wp["title"] and wp["scale"] == 50
        # tắt hết khoá mới với thư viện mặc định: Model có đúng số đối tượng của bản mặc định (khoá mới chỉ đổi thuộc tính nét và khối)
        base, pb = _d27_build(tmp, "x.dxf", {})
        off, po = _d27_build(tmp, "y.dxf", {"route_sheets": "merged", "junction": {"on": False}, "conduit_sizes": {"on": False}})
        from collections import Counter
        count = lambda p: Counter((e.dxftype(), e.dxf.layer) for e in ezdxf.readfile(p).modelspace())
        assert count(pb) == count(po) and (base["junctions"], off["junctions"], base["counts"]["dots"]) == (0, 0, 15) and base["layouts"] == off["layouts"]
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# ---- DI-32/33: bản chép theo tờ trong Model (model_layout frames), kiểu nét cỡ ống theo mm thật
def test_conduit_linetype_pattern_in_real_mm_keeps_the_sample_size_and_sets_psltscale_zero():
    """DI-33: `pattern` định nghĩa kiểu nét theo mm THẬT của bộ mẫu (gạch 300, hở 75, chữ 50, bước 575), tài liệu đặt $PSLTSCALE = 0 và ltscale 1 ở mọi tỉ lệ nên 1:100 và 1:50
    cùng ra 575 mm thật (hai bản TÁCH nhau với định nghĩa mm giấy: ở đó ltscale 1 + PSLTSCALE 1 cho bước 11,5 mm giấy, tức 1.150 mm thật ở 1:100). Thiếu step_mm thì bước tự tính,
    chữ nằm giữa; định nghĩa mm giấy cũ không đổi và không đụng PSLTSCALE."""
    from lpspec import cad_shopdrawing_sheet as cs
    std = cs.standard()
    pat = {"dash_mm": 300, "pad_mm": 75, "text_mm": 50, "step_mm": 575}
    doc = cs.new_document()
    assert cs.conduit_linetype(doc, "D20", std, pat) == "D20" and doc.header["$PSLTSCALE"] == 0
    tags = [(t.code, t.value) for t in doc.linetypes.get("D20").pattern_tags.tags]
    one = dict(tags)
    assert one[40] == 575.0 and [v for c, v in tags if c == 49] == [300.0, -75.0, -200.0] and (9, "D20") in tags
    fixed = doc.entitydb.get(one[340]).dxf.height
    assert one[46] * fixed == 50.0 and one[45] == -25.0                                                                  # chữ cao 50 mm thật, tim chữ trùng tim nét
    assert cs.linetype_scale(doc, 100, pat) == 1.0 and cs.linetype_scale(doc, 50, pat) == 1.0 and cs.linetype_scale(doc, 50) == 50.0   # không pattern mà PSLTSCALE 0: nghĩa cũ
    free = cs.new_document()
    cs.conduit_linetype(free, "D25", std, {"dash_mm": 300, "pad_mm": 75, "text_mm": 50})
    t2 = [(t.code, t.value) for t in free.linetypes.get("D25").pattern_tags.tags]
    wide = cs.text_width("D25", 50, std) / 1.25
    gap, d2 = round((wide + 150) / 5) * 5, [v for c, v in t2 if c == 49]
    assert dict(t2)[40] == 300 + gap and d2[0] == 300.0 and abs(-d2[1] - round((gap - wide) / 2, 2)) < 1e-6 and abs(d2[1] + d2[2] + gap) < 1e-6
    paper = cs.new_document()
    cs.conduit_linetype(paper, "D20", std)
    t3 = [(t.code, t.value) for t in paper.linetypes.get("D20").pattern_tags.tags]
    assert int(paper.header.get("$PSLTSCALE", 1)) == 1 and [v for c, v in t3 if c == 49][0] == cs.CONDUIT_DASH_MM and dict(t3)[46] == 1.0 and dict(t3)[40] == 11.5


def _frame_cells(info: dict) -> dict:
    return {r["layout"]: r for r in info["layouts"] if r.get("slot")}


def _frame_ref(e) -> tuple:
    """Điểm đại diện để gán đối tượng về ô của một bản (viết riêng trong ca thử): đỉnh đầu, điểm chèn, điểm định nghĩa; khối lấy tâm hộp bao."""
    from ezdxf import bbox
    t = e.dxftype()
    if t == "LWPOLYLINE":
        p = next(iter(e.get_points("xy")))
        return p[0], p[1]
    if t == "TEXT":
        return e.dxf.insert.x, e.dxf.insert.y
    if t == "DIMENSION":
        return e.dxf.defpoint.x, e.dxf.defpoint.y
    if t == "LEADER":
        v = tuple(e.vertices[0])
        return v[0], v[1]
    if t == "LINE":
        return e.dxf.start.x, e.dxf.start.y
    c = bbox.extents([e], fast=True).center
    return c.x, c.y


def _by_cell(doc, cells: dict) -> tuple:
    out, stray = {k: [] for k in cells}, 0
    for e in doc.modelspace():
        x, y = _frame_ref(e)
        k = next((k for k, r in cells.items() if r["slot"][0] - 1 <= x <= r["slot"][2] + 1 and r["slot"][1] - 1 <= y <= r["slot"][3] + 1), None)
        if k is None:
            stray += 1
        else:
            out[k].append(e)
    return out, stray


def test_model_layout_frames_gives_every_sheet_its_own_copy_in_its_own_cell_with_a_border_and_a_name():
    """DI-32: mỗi tờ có khung nhìn nhận một bản chép riêng, xếp hàng `per_row` bản, ô cách nhau một khe; bản chỉ chứa lớp tờ đó hiện (bản thiết bị không có ống, bản ống tổng không có
    kích thước, bản phần có); khung nhìn của tờ nhìn vào bản của nó (tâm = tâm phần vẽ cộng độ dời) và nằm trọn trong ô; mỗi bản một khung chữ nhật và tên tờ trên khung, lớp khung bị đóng
    băng trong khung nhìn; nền là một khối chèn lại ở mỗi bản; mặt bằng vị trí nhìn bản đầu; không đối tượng nào ngoài mọi ô; kích thước chép có khối hình học riêng, không khối mồ côi;
    khung nhìn tab Model ôm mọi bản."""
    from collections import Counter

    import ezdxf
    from ezdxf import bbox

    from lpspec import cad_shopdrawing_sheet as cs, electrical_view as ev
    tmp = Path(tempfile.mkdtemp())
    try:
        lib = _jbox_library(tmp)
        s, items = _d27_sample()
        big = {**s, "devices": s["devices"] + [{"g": "a", "polys": [[(1900, 1400), (1910, 1400), (1910, 1410), (1900, 1410), (1900, 1400)]]}]}
        nen = [[(100, 100), (1500, 100), (1500, 1200)], [(300, 300), (320, 300)]]
        axes = ({"A": ((400, 200), (400, 1500))}, {"1": ((200, 600), (2000, 600))})
        over = {"model_layout": "frames", "route_sheets": "split", "frames": {"per_row": 4, "gap_mm": 30, "margin_mm": 10, "title_mm": 10}, "symbols": {"library": str(lib)}}
        path = tmp / "f.dxf"
        info = ev._dxf(path, big, items, (2384, 1684), {"no": "E-1", "title": "Mặt bằng"}, {"shop": over}, nen, axes)
        body = [r for r in info["layouts"] if r["scale"]]
        assert info["model_layout"] == "frames" and info["n_frames"] == len(body) == 12 and info["frames_kept"] == 0 and info["n_parts"] == 4
        cells = _frame_cells(info)
        assert list(cells) == [r["layout"] for r in body] and cells["04"]["kind"] == "devices" and cells["04"]["offset"] == [0.0, 0.0]
        pitch_x, pitch_y, gap = cells["05"]["offset"][0], -cells["08"]["offset"][1], 30 * info["scale"]
        want = [[0.0, 0.0], [pitch_x, 0.0], [2 * pitch_x, 0.0], [3 * pitch_x, 0.0], [0.0, -pitch_y]]                                   # bốn bản một hàng, hàng hai bắt đầu lại từ cột đầu
        assert pitch_x > 0 and pitch_y > 0 and all(abs(a - b) < .2 for r, w in zip(body[:5], want) for a, b in zip(r["offset"], w)), [r["offset"] for r in body[:5]]
        slot, fr = cells["04"]["slot"], cells["04"]["frame"]
        assert abs(slot[2] - slot[0] + gap - pitch_x) < .2 and abs(slot[3] - slot[1] + gap - pitch_y) < .2                     # ô cách nhau đúng một khe
        assert slot[0] <= fr[0] and fr[2] <= slot[2] and slot[1] <= fr[1] and fr[3] <= slot[3]                                 # khung nằm trong ô
        assert all(abs(a - (b + r["offset"][j % 2])) < .2 for r in body for j, (a, b) in enumerate(zip(r["frame"], fr)))       # khung của mọi bản là khung đầu dời theo
        assert all(abs((r["extent"][0] + r["extent"][2]) / 2 - ((info["extent"][0] + info["extent"][2]) / 2 + r["offset"][0])) < .2 for r in body if r["kind"] in ("devices", "line", "conduit", "wiring"))
        doc = ezdxf.readfile(path)
        assert doc.header["$PSLTSCALE"] == 0
        per, stray = _by_cell(doc, cells)
        assert stray == 0
        layers = {k: Counter(e.dxf.layer for e in v) for k, v in per.items()}
        assert "NTC-E-CONDUIT-LIGHTING" not in layers["04"] and "NTC-E-WIRING-LIGHTING" not in layers["04"] and layers["04"]["NTC-ANNO-DIM-TB"] == info["device_dims"]["n"] > 0
        assert layers["06"]["NTC-E-CONDUIT-LIGHTING"] == layers["07"]["NTC-E-CONDUIT-LIGHTING"] == layers["10"]["NTC-E-CONDUIT-LIGHTING"] > 0
        assert "NTC-ANNO-DIM-LIGHTING" not in layers["06"] and layers["07"]["NTC-ANNO-DIM-LIGHTING"] == sum(info["dims"].values()) == layers["10"]["NTC-ANNO-DIM-LIGHTING"] > 0   # tờ ống tổng ẩn kích thước, tờ phần hiện
        assert "NTC-E-CONDUIT-LIGHTING" not in layers["11"] and layers["11"]["NTC-E-WIRING-LIGHTING"] == info["wiring"]["LIGHTING"] and "NTC-ANNO-TEXT-LIGHTING" not in layers["11"]
        assert layers["12"]["NTC-ANNO-TEXT-LIGHTING"] == 2 * info["leaders"] and "NTC-ANNO-DIM-TB" not in layers["12"]            # tờ kéo dây phần: nhãn và mũi dẫn
        assert all(layers[k]["NTC-EXREF"] == 1 for k in cells) and sum(1 for e in doc.modelspace() if e.dxftype() == "INSERT" and e.dxf.name == "NEN-KIEN-TRUC") == 12
        assert sum(1 for b in doc.blocks if b.name == "NEN-KIEN-TRUC") == 1 and len(doc.blocks.get("NEN-KIEN-TRUC")) == 2          # nền: một khối, chèn mười hai lần
        for k, r in cells.items():
            rect = [e for e in per[k] if e.dxf.layer == "LP-KHUNG-BAN" and e.dxftype() == "LWPOLYLINE"]
            names = [e for e in per[k] if e.dxf.layer == "LP-KHUNG-BAN" and e.dxftype() == "TEXT"]
            xs, ys = [p[0] for p in rect[0].get_points("xy")], [p[1] for p in rect[0].get_points("xy")]
            assert len(rect) == 1 and rect[0].closed and [round(min(xs), 1), round(min(ys), 1), round(max(xs), 1), round(max(ys), 1)] == r["frame"]
            assert names and all(t.dxf.height == 10 * info["scale"] and t.dxf.insert.y > r["frame"][3] for t in names) and any(t.dxf.text.startswith(f"{k} · ") for t in names)
            assert any(r["title"].split(" - ")[0].upper() in t.dxf.text for t in names)
        views = {l["name"]: max(l["viewports"], key=lambda v: v["size_mm"][0] * v["size_mm"][1]) for l in cs.read_back(path, doc)["layouts"] if l["viewports"]}
        for k, r in cells.items():
            v, (x0, y0, x1, y1) = views[k], r["slot"]
            (cx, cy), hx, hy = v["view_center"], v["size_mm"][0] * v["scale"] / 2, v["size_mm"][1] * v["scale"] / 2
            assert abs(cx - (r["extent"][0] + r["extent"][2]) / 2) < .2 and abs(cy - (r["extent"][1] + r["extent"][3]) / 2) < .2   # nhìn vào bản của mình
            assert x0 - 1 <= cx - hx and cx + hx <= x1 + 1 and y0 - 1 <= cy - hy and cy + hy <= y1 + 1 and "LP-KHUNG-BAN" in v["frozen"]   # nằm trọn trong ô, khung không in
        part = next(r for r in body if r["kind"] == "part")
        small = min((e for e in doc.layouts.get(part["layout"]) if e.dxftype() == "VIEWPORT" and e.dxf.get("id", 0) != 1), key=lambda e: e.dxf.width * e.dxf.height)
        assert abs(small.dxf.view_center_point[0] - (info["extent"][0] + info["extent"][2]) / 2) < .2 and "LP-KHUNG-BAN" in small.frozen_layers   # mặt bằng vị trí nhìn bản đầu
        dims = [e for e in doc.modelspace() if e.dxftype() == "DIMENSION"]
        assert len(dims) == 4 * sum(info["dims"].values()) + info["device_dims"]["n"] and len({e.dxf.geometry for e in dims}) == len(dims)
        assert sum(1 for b in doc.blocks if b.name.startswith("*D")) == len(dims)                                                  # không khối mồ côi của bản gốc
        ext, vp = bbox.extents(doc.modelspace(), fast=True), doc.viewports.get("*Active")[0]
        assert abs(vp.dxf.center.x - (ext.extmin.x + ext.extmax.x) / 2) < 1 and vp.dxf.height >= ext.extmax.y - ext.extmin.y     # tab Model ôm mọi bản
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_model_layout_shared_is_the_code_default_and_frames_change_only_the_model_arrangement():
    """`model_layout` thiếu hay None thì shared (một Model, không ô, bảng kê không có khung); frames không đổi bảng kê (số đếm, kích thước, tuyến, cỡ ống, bộ tờ, tên, số hiệu),
    và với mỗi lớp số đối tượng trong Model frames = số của Model dùng chung × số tờ không đóng băng lớp đó."""
    from collections import Counter

    import ezdxf
    tmp = Path(tempfile.mkdtemp())
    try:
        lib = _jbox_library(tmp)
        shared, ps = _d27_build(tmp, "s.dxf", {"model_layout": None}, lib=lib)
        frames, pf = _d27_build(tmp, "f.dxf", {"model_layout": "frames"}, lib=lib)
        assert shared["model_layout"] == "shared" and shared["n_frames"] == 0 and not any(r.get("slot") or r.get("offset") for r in shared["layouts"])
        same = ("counts", "dims", "runs", "sizes", "routes", "junctions", "wiring", "paper", "scale", "n_parts", "legend_rows", "circuit_rows", "conduit_m")
        assert all(shared[k] == frames[k] for k in same), [k for k in same if shared[k] != frames[k]]
        assert [(r["layout"], r["kind"], r["title"], r["no"]) for r in shared["layouts"]] == [(r["layout"], r["kind"], r["title"], r["no"]) for r in frames["layouts"]]
        count = lambda p: Counter((e.dxftype(), e.dxf.layer) for e in ezdxf.readfile(p).modelspace())
        one, many = count(ps), count(pf)
        body = [r for r in frames["layouts"] if r["scale"]]
        assert len(body) == 3 and frames["n_frames"] == 3
        for (kind, la), n in one.items():
            shows = sum(1 for r in body if la not in r["frozen"])
            assert many[(kind, la)] == n * shows, (kind, la, n, shows, many[(kind, la)])
        assert {la for _, la in set(many) - set(one)} == {"LP-KHUNG-BAN"}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_frames_keep_layers_no_sheet_shows_inside_the_first_cell_instead_of_dropping_them():
    """Tờ chỉ có thiết bị chưa rõ loại và một đoạn ống đề xuất (không hệ nào có mặt): bộ tờ dừng ở tờ thiết bị, lớp đề xuất không tờ nào hiện; ở frames đối tượng đó không bị bỏ mà
    giữ tại chỗ trong ô bản đầu (khung nhìn vẫn đóng băng lớp đó), bảng kê đếm `frames_kept`."""
    import ezdxf

    from lpspec import electrical_view as ev
    box = lambda x, y: [[(x, y), (x + 10, y), (x + 10, y + 10), (x, y + 10), (x, y)]]
    s = {"scale": 100, "wires": [], "shop": [{"pts": [(500, 400), (600, 420)], "new": True, "circuit": "M1"}], "homes": [],
         "devices": [{"g": "a", "polys": box(400, 395)}, {"g": "a", "polys": box(600, 395)}], "circuits": []}
    items = {"a": {"kind": "", "name": ""}}
    tmp = Path(tempfile.mkdtemp())
    try:
        info = ev._dxf(tmp / "k.dxf", s, items, (2384, 1684), {"no": "E-1", "title": "Mặt bằng"}, {"shop": {"model_layout": "frames"}})
        assert [r["kind"] for r in info["layouts"]] == ["cover", "list", "legend", "circuits", "devices"] and info["n_frames"] == 1 and info["frames_kept"] == 1
        doc = ezdxf.readfile(tmp / "k.dxf")
        kept = [e for e in doc.modelspace() if e.dxf.layer == "LP-E-DE-XUAT-NOI"]
        cell = next(r for r in info["layouts"] if r.get("slot"))
        x = next(iter(kept[0].get_points("xy")))[0]
        assert len(kept) == 1 and cell["slot"][0] <= x <= cell["slot"][2] and "LP-E-DE-XUAT-NOI" in cell["frozen"] and cell["offset"] == [0.0, 0.0]
        assert sum(1 for e in doc.modelspace() if e.dxf.layer == "LP-E-TB-CHUA-CO-TEN") == 2                                          # thiết bị chép một lần (bản gốc đã bỏ)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _di32_gauntlet():
    """Nạp cổng `cong/gauntlet_cad_shop.py` làm mô-đun (nó không nằm trong gói lpspec)."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("gauntlet_cad_shop_di32", Path(__file__).resolve().parents[1] / "cong" / "gauntlet_cad_shop.py")
    g = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(g)
    return g


def test_gauntlet_frames_fingerprints_match_copies_within_rounding_and_flag_real_differences():
    """Cổng (frames): dấu vân của bản chép dời về gốc trùng bản gốc; toạ độ lệch một bậc làm tròn 0,1 mm (lệch ulp) vẫn ghép được; dời 1 mm, đổi chữ, đổi ltscale thì không;
    điểm đại diện theo loại đối tượng."""
    from collections import Counter

    import ezdxf
    g = _di32_gauntlet()
    doc = ezdxf.new("R2018")
    msp = doc.modelspace()
    a = msp.add_lwpolyline([(14992.35, 10.0), (100.0, 10.0)], dxfattribs={"layer": "L", "ltscale": 1.0})
    b = a.copy()
    msp.add_entity(b)
    b.translate(70100.0, 0, 0)
    fa = g.fingerprint(a, (0.0, 0.0))
    assert g.unmatched(Counter([fa]), Counter([g.fingerprint(b, (70100.0, 0.0))])) == 0
    t = msp.add_text("(L1+N+E)", height=200, dxfattribs={"layer": "N"})
    t.set_placement((5.0, 6.0))
    t2 = t.copy()
    msp.add_entity(t2)
    t2.translate(70100.0, 0, 0)
    assert g.fingerprint(t, (0.0, 0.0)) == g.fingerprint(t2, (70100.0, 0.0))
    t2.dxf.text = "(L9+N+E)"
    assert g.unmatched(Counter([g.fingerprint(t, (0.0, 0.0))]), Counter([g.fingerprint(t2, (70100.0, 0.0))])) == 2
    b.dxf.ltscale = 2.0
    assert g.unmatched(Counter([fa]), Counter([g.fingerprint(b, (70100.0, 0.0))])) == 2
    b.dxf.ltscale = 1.0
    b.translate(1.0, 0, 0)
    assert g.unmatched(Counter([fa]), Counter([g.fingerprint(b, (70100.0, 0.0))])) == 2
    near = ("LWPOLYLINE", "L", ((14992.3, 10.0), (100.0, 10.0)), 0, "BYLAYER", 1.0, False)
    flip = ("LWPOLYLINE", "L", ((14992.4, 10.0), (100.0, 10.0)), 0, "BYLAYER", 1.0, False)
    far = ("LWPOLYLINE", "L", ((14993.0, 10.0), (100.0, 10.0)), 0, "BYLAYER", 1.0, False)
    assert g._close(near, flip) and not g._close(near, far) and not g._close(near, near[:-1] + (True,))
    assert g.unmatched(Counter([near, near]), Counter([flip, far])) == 2 and g.unmatched(Counter([near]), Counter([flip])) == 0
    assert g.ref_point(t) == (5.0, 6.0) and abs(g.ref_point(a)[0] - 14992.35) < 1e-6 and abs(g.ref_point(b)[0] - 85093.35) < 1e-6


# ---- DI-35/24: tờ thiết bị trên tường, tờ mặt cắt tường (electrical_wall); PSLTSCALE theo từng layout
def _wall_sample():
    """Một phòng 200 × 300 pt (7,06 × 10,58 m ở 1:100) có bốn mặt tường; hai ổ cắm và một công tắc ở tường dưới (ổ cắm + công tắc sát nhau 5 pt = 176 mm là một cụm, ổ cắm thứ
    hai cách 100 pt), một ổ cắm ở tường trái (cách mặt tường 5 pt), một đèn giữa phòng. Tuyến ống chạm hai ổ cắm tường dưới và công tắc; ổ cắm tường trái không có tuyến."""
    box = lambda x, y: [[(x, y), (x + 10, y), (x + 10, y + 10), (x, y + 10), (x, y)]]
    s = {"scale": 100, "wires": [],
         "shop": [{"pts": [(350, 590), (450, 590)], "new": False, "circuit": "M1"}, {"pts": [(355, 590), (355, 450), (400, 450)], "new": False, "circuit": "M2"}], "homes": [],
         "devices": [{"g": "a", "polys": box(345, 585)}, {"g": "b", "polys": box(350, 585)}, {"g": "a", "polys": box(445, 585)}, {"g": "a", "polys": box(300, 575)}, {"g": "c", "polys": box(395, 445)}],
         "circuits": [{"id": "M1", "devices": [0, 2], "wires": [], "panels": ["DB/S1"]}, {"id": "M2", "devices": [1, 4], "wires": [], "panels": ["DB/L1"]}, {"id": "M3", "devices": [3], "wires": [], "panels": ["DB/S2"]}]}
    items = {"a": {"kind": "ổ cắm", "name": "Ổ cắm đôi", "mount": "gắn tường"}, "b": {"kind": "công tắc", "name": "Công tắc", "mount": ""}, "c": {"kind": "đèn", "name": "Đèn LED", "mount": "âm trần"}}
    walls = [((300, 300), (300, 600)), ((500, 300), (500, 600)), ((300, 300), (500, 300)), ((300, 600), (500, 600))]
    return s, items, walls


def _wall_build(tmp: Path, name: str, over: dict, s=None, items=None, walls=None):
    from lpspec import electrical_view as ev
    s0, items0, walls0 = _wall_sample()
    shop = {"model_layout": "shared", **over}
    path = tmp / name
    return ev._dxf(path, s or s0, items or items0, (2384, 1684), {"no": "E-1", "title": "Mặt bằng"}, {"shop": shop}, None, None, walls if walls is not None else walls0), path


def test_wall_attach_groups_devices_by_wall_segment_and_side_then_clusters_chains_heights_and_sections():
    """electrical_wall thuần: thiết bị bám mặt tường gần nhất trong tầm snap, bức tường là đoạn giữa hai mặt vuông góc cắt qua và theo phía phòng; cụm theo khoảng cách dọc tường;
    chuỗi dọc tường khép vào hai mặt vuông góc trong tầm; hàng cao độ cao nhất trước, loại thiếu cao độ đếm riêng; mặt cắt chỉ cho tường đủ thiết bị và có cao độ; kiểu lắp
    quyết loại không trong danh sách; tỉ lệ tờ mặt cắt là tỉ lệ lớn nhất lọt khung."""
    from lpspec import electrical_shop as es, electrical_wall as w
    faces = es.split_faces([((0, 0), (0, 6000)), ((5000, 0), (5000, 6000)), ((5120, 0), (5120, 6000)), ((9000, 0), (9000, 6000)), ((0, 0), (9000, 0)), ((0, 6000), (9000, 6000))], 800)
    devs = [{"centre": (1500, 300), "kind": "ổ cắm", "size": 200, "codes": ["S1"]}, {"centre": (1650, 300), "kind": "công tắc", "size": 200, "codes": ["L1"]},
            {"centre": (3500, 250), "kind": "ổ cắm", "size": 200, "codes": ["S1"]}, {"centre": (7000, 5700), "kind": "ổ cắm", "size": 200, "codes": ["S2"]},
            {"centre": (4500, 3000), "kind": "ổ cắm", "size": 200, "codes": []}, {"centre": (7000, 3000), "kind": "ổ cắm", "size": 200, "codes": []}]
    walls, loose = w.attach(devs, faces, 1500, 50)
    assert [(x["hor"], x["face"], x["lo"], x["hi"], x["side"], [d["along"] for d in x["devices"]]) for x in walls] == \
        [(True, 0.0, 0.0, 5000.0, 1, [1500, 1650, 3500]), (True, 6000.0, 5120.0, 9000.0, -1, [7000]), (False, 5000.0, 0.0, 6000.0, -1, [3000])], walls   # tường dưới phòng trái, tường trên phòng phải, tường ngăn phía trái
    assert [d["centre"] for d in loose] == [(7000, 3000)]                                                                 # giữa phòng phải: mặt tường gần nhất cách 1880 mm, quá tầm 1500
    assert w.wall_chain(walls[0], faces, 100, 3000, 50) == (300, [(0.0, True), (1500, False), (1650, False), (3500, False), (5000.0, True)])   # nối tiếp qua ba thiết bị, khép vào hai góc tường
    assert w.wall_chain(walls[2], faces, 100, 3000, 50) == (4500, [(0.0, True), (3000, False), (6000.0, True)])
    assert [[d["centre"] for d in c["devices"]] for c in w.clusters(walls[0], 600)] == [[(1500, 300), (1650, 300)], [(3500, 250)]]
    assert [[d["centre"] for d in c["devices"]] for c in w.clusters(walls[0], 2000)] == [[(1500, 300), (1650, 300), (3500, 250)]]       # nới ngưỡng: một cụm
    rows, missing = w.height_rows(walls[0]["devices"], {"ổ cắm": 300, "công tắc": 1250})
    assert [(mm, len(ds)) for mm, ds in rows] == [(1250.0, 1), (300.0, 2)] and missing == {}
    rows, missing = w.height_rows(walls[0]["devices"], {"ổ cắm": 300})
    assert [(mm, len(ds)) for mm, ds in rows] == [(300.0, 2)] and dict(missing) == {"công tắc": 1}                        # loại chưa có cao độ: không ghi, đếm riêng
    secs = w.section_plan(walls, {"ổ cắm": 300, "công tắc": 1250}, 2)
    assert [(x["n"], len(x["devices"]), x["wall"]["face"]) for x in secs] == [(1, 3, 0.0)]                                 # chỉ tường có từ hai thiết bị
    assert [(x["n"], len(x["devices"])) for x in w.section_plan(walls, {"ổ cắm": 300}, 1)] == [(1, 2), (2, 1), (3, 1)]   # công tắc không có cao độ thì không vẽ trong mặt cắt
    assert w.section_plan(walls, {}, 1) == []                                                                              # không cao độ nào: không mặt cắt
    assert w.is_wall("loa", "gắn tường", ()) and not w.is_wall("loa", "gắn trần", ()) and w.is_wall("ổ cắm", None, ("ổ cắm",)) and not w.is_wall("ổ cắm", "âm sàn", ("ổ cắm",))
    from lpspec import cad_shopdrawing_sheet as cs
    std = cs.standard()
    assert w.fit_scale([(7000, 2800), (3000, 2800)], 2, (360, 220), std) == 30.0 and w.fit_scale([(28000, 2800)], 2, (360, 220), std) == 100.0
    assert w.fit_scale([(7000, 2800)], 2, (360, 220), std, forced=35) == 35.0 and w.fit_scale([(99000, 2800)], 2, (360, 220), std) == 300.0 and w.fit_scale([(9900000, 2800)], 2, (360, 220), std, fallback=100.0) == 100.0


def test_wall_sheet_follows_the_devices_sheet_with_chains_zoom_frames_heights_pvc_labels_and_is_hidden_elsewhere():
    """Trong bộ shop (DI-35): có thiết bị gắn tường bám mặt tường thì ngay sau tờ thiết bị có TỜ THIẾT BỊ TRÊN TƯỜNG; trên lớp riêng: chuỗi dọc tường qua tâm từng thiết bị khép
    vào góc tường, mỗi cụm có cao độ một khung nét đứt với hàng `FFL + 300` kèm tam giác và một đường dẫn chạm cụm, mỗi cụm một nhãn `PVC nxD20` (số đầu tuyến chạm thiết bị, không tuyến
    thì theo mạch), loại thiếu cao độ không ghi và đếm `missing_heights`; các tờ khác đóng băng các lớp này, tờ tường ẩn ống, dây, kích thước thiết bị trần. Tắt `wall_sheet.on`:
    không có tờ, cao độ ghi `H=FFL+…` cạnh từng thiết bị như trước (chỗ hai bản tách nhau)."""
    import ezdxf
    from lpspec import cad_shopdrawing_sheet as cs
    from lpspec.engines import PT_MM
    k = PT_MM * 100
    tmp = Path(tempfile.mkdtemp())
    try:
        info, path = _wall_build(tmp, "w.dxf", {"heights": {"ổ cắm": 300}})
        kinds = [(r["kind"], r["group"]) for r in info["layouts"]]
        assert kinds == [("cover", ""), ("list", ""), ("legend", ""), ("circuits", ""), ("devices", ""), ("wall", ""), ("line", "LIGHTING"), ("conduit", "LIGHTING"), ("line", "POWER"), ("conduit", "POWER")], kinds
        ws = info["wall_sheet"]
        assert ws["layout"] == "05" and info["layouts"][5]["title"].startswith("MẶT BẰNG BỐ TRÍ THIẾT BỊ TRÊN TƯỜNG") and (ws["devices"], ws["attached"], ws["unattached"], ws["walls"]) == (4, 4, 0, 2)
        assert (ws["clusters"], ws["chains"], ws["dims"], ws["zoom_frames"], ws["heights"], ws["leaders"], ws["pvc_labels"], ws["bubbles"]) == (3, 2, 5, 3, 3, 3, 3, 0), ws
        assert abs(ws["dim_mm"] - (200 + 20) * k) < 1.0 and ws["missing_heights"] == {"công tắc": 1} and ws["shapes"] == {"rect": 3} and info["counts"]["heights"] == 3
        doc = ezdxf.readfile(path)
        msp = list(doc.modelspace())
        dims = sorted((e for e in msp if e.dxftype() == "DIMENSION" and e.dxf.layer == "NTC-ANNO-DIM-TUONG"), key=lambda e: (round(e.dxf.get("angle", 0)), e.dxf.defpoint2[0]))
        assert [round(e.get_measurement() / k) for e in dims] == [50, 5, 95, 50, 20] and [round(e.dxf.get("angle", 0)) for e in dims] == [0, 0, 0, 0, 90]   # góc trái 300→350→355→450→góc phải 500; tường trái: góc dưới→ổ cắm
        assert round(dims[0].dxf.defpoint2[0]) == round(300 * k) and round(dims[0].dxf.defpoint2[1]) == round((1684 - 590) * k)                         # mốc đầu là góc tường, trên đường tâm thiết bị
        notes = [e for e in msp if e.dxftype() == "TEXT" and e.dxf.layer == "NTC-ANNO-TEXT-TUONG"]
        assert sorted(e.dxf.text for e in notes) == ["FFL + 300", "FFL + 300", "FFL + 300", "PVC 1XD20", "PVC 1XD20", "PVC 2XD20"] and all(e.dxf.height == 200.0 and e.dxf.width == 0.85 for e in notes)
        frames = [e for e in msp if e.dxftype() == "LWPOLYLINE" and e.dxf.layer == "NTC-ANNO-PHONG-TO" and e.closed and len(e) == 4]
        tris = [e for e in msp if e.dxftype() == "LWPOLYLINE" and e.dxf.layer == "NTC-ANNO-PHONG-TO" and e.closed and len(e) == 3]
        assert len(frames) == 3 and all(e.dxf.linetype == "DASHED" and abs(e.dxf.ltscale - 1000) < 1e-6 for e in frames) and len(tris) == 3
        rects = [e for e in msp if e.dxftype() == "LWPOLYLINE" and e.dxf.layer == "NTC-E-MAT-DUNG" and e.closed and len(e) == 4]
        assert len(rects) == 3 and all(abs(max(p[0] for p in e.get_points("xy")) - min(p[0] for p in e.get_points("xy")) - 400) < 1e-6 for e in rects)     # mặt đứng thay thế 4 mm giấy × 100
        leaders = [e for e in msp if e.dxftype() == "LEADER" and e.dxf.layer == "NTC-ANNO-TEXT-TUONG"]
        tips = sorted((round(e.vertices[0][0] / k, 1), round(1684 - e.vertices[0][1] / k, 1)) for e in leaders)
        assert tips == [(305.0, 580.0), (352.5, 590.0), (450.0, 590.0)]                                                   # đầu mũi tại tâm cụm: ổ cắm + công tắc là một cụm
        lone = next(e for e in frames if abs(e.get_points("xy")[0][1] - (1684 - 590) * k) < 2000 and min(p[0] for p in e.get_points("xy")) > 400 * k)
        assert min(p[1] for p in lone.get_points("xy")) > (1684 - 590) * k + 12 * 100 - 1                                 # khung đặt về phía phòng, cách cụm 12 mm giấy
        views = {l["name"]: max(l["viewports"], key=lambda v: v["size_mm"][0]) for l in cs.read_back(path, doc)["layouts"] if l["viewports"]}
        mine = {"NTC-ANNO-DIM-TUONG", "NTC-ANNO-TEXT-TUONG", "NTC-ANNO-PHONG-TO", "NTC-E-MAT-DUNG"}
        assert not (mine & set(views["05"]["frozen"])) and all(mine <= set(views[n]["frozen"]) for n in views if n != "05")
        assert {"NTC-E-CONDUIT-LIGHTING", "NTC-E-CONDUIT-POWER", "NTC-ANNO-TEXT-LIGHTING"} <= set(views["05"]["frozen"]) and "NTC-E-SOCKET" not in views["05"]["frozen"] and "NTC-E-LIGHTING" not in views["05"]["frozen"]
        assert not any(e.dxftype() == "TEXT" and e.dxf.text.startswith("H=FFL") for e in msp)                             # không lặp cao độ cạnh từng thiết bị
        off, po = _wall_build(tmp, "o.dxf", {"heights": {"ổ cắm": 300}, "wall_sheet": {"on": False}})
        assert [r["kind"] for r in off["layouts"]] == ["cover", "list", "legend", "circuits", "devices", "line", "conduit", "line", "conduit"] and off["wall_sheet"]["layout"] is None
        assert off["counts"]["heights"] == 3 and sum(1 for e in ezdxf.readfile(po).modelspace() if e.dxftype() == "TEXT" and e.dxf.text == "H=FFL+300") == 3   # cách cũ: cạnh từng ổ cắm
        assert off["wall_sections"]["skipped"] == "không có tờ thiết bị trên tường" and off["wall_sections"]["n"] == 0
        bare, _ = _wall_build(tmp, "b.dxf", {"heights": {"ổ cắm": 300}}, walls=[])
        assert bare["wall_sheet"]["layout"] is None and bare["wall_sheet"]["unattached"] == 4 and [r["kind"] for r in bare["layouts"]][5] == "line"   # không mặt tường: không bám được, không tờ
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_wall_sections_need_a_storey_height_and_draw_each_wall_with_vertical_drops_labels_bundles_and_dims():
    """DI-24: chưa có `wall_sections.storey_mm` thì không tờ mặt cắt, bảng kê ghi lý do; có thì cuối bộ mỗi `per_sheet` bức tường đủ `min_devices` thiết bị một tờ MẶT CẮT a,b
    ở tỉ lệ lớn nhất lọt tờ, vẽ cạnh phải phần vẽ: khung tường dài thật cao bằng tầng, mặt đứng từng thiết bị có cao độ, mỗi thiết bị một ống thẳng đứng từ trần mang kiểu nét
    cỡ ống, mỗi ống một nhãn dây có mũi dẫn chạm ống, mỗi cụm một elip `PVC D20` sát trần, chuỗi ngang dưới chân tường và chuỗi cao độ bên phải, tiêu đề, bong bóng số trên tờ tường."""
    import ezdxf
    from lpspec import cad_shopdrawing_sheet as cs
    from lpspec.engines import PT_MM
    k = PT_MM * 100
    tmp = Path(tempfile.mkdtemp())
    try:
        none, _ = _wall_build(tmp, "n.dxf", {"heights": {"ổ cắm": 300}})
        assert none["wall_sections"]["n"] == 0 and none["wall_sections"]["skipped"] == "chưa có chiều cao tầng (wall_sections.storey_mm)" and not [r for r in none["layouts"] if r["kind"] == "section"]
        info, path = _wall_build(tmp, "s.dxf", {"heights": {"ổ cắm": 300, "công tắc": 1250}, "wall_sections": {"storey_mm": 2800}})
        secs = info["wall_sections"]
        assert [r["kind"] for r in info["layouts"]][-1] == "section" and secs["n"] == 1 and secs["layouts"] == ["10"] and info["layouts"][-1]["title"].startswith("MẶT CẮT 1 - ")
        assert secs["skipped"] is None and secs["storey_mm"] == 2800 and info["wall_sheet"]["bubbles"] == 1
        sh = secs["sheets"][0]
        it = sh["items"][0]
        assert sh["scale"] == 25 and sh["title"] == "MẶT CẮT 1" and it["key"] == [True, round((1684 - 600) * k, 1), round(300 * k, 1), round(500 * k, 1), 1]
        assert (it["devices"], it["drops"], it["links"], it["labels"], it["leaders"], it["dims"], it["missing"]) == (3, 3, 2, 3, 3, 6, {}) and abs(it["length"] - 200 * k) < .1   # 4 mắt ngang + 2 mắt cao độ; ổ cắm và công tắc sát nhau: đoạn ngang rồi đoạn lên
        doc = ezdxf.readfile(path)
        msp = list(doc.modelspace())
        ox, oy = it["origin"]
        verts = [e for e in msp if e.dxftype() == "LWPOLYLINE" and e.dxf.layer == "NTC-E-CONDUIT-MC" and len(e) == 2 and abs(e[0][0] - e[1][0]) < 1e-6]
        drops = [e for e in verts if abs(max(e[0][1], e[1][1]) - (oy + 2800)) < .1]                                        # ống từ trần: đỉnh trên ở cao độ trần
        assert len(drops) == 3 and all(e.dxf.linetype == "D20" and e.dxf.const_width == 0 for e in drops)
        assert sorted(round((e[0][0] - ox) / k, 1) for e in drops) == [50.0, 55.0, 150.0]                                   # ống tại vị trí thật dọc tường (pt từ mép trái)
        links = [e for e in msp if e.dxftype() == "LWPOLYLINE" and e.dxf.layer == "NTC-E-CONDUIT-MC" and e not in drops]
        flat = [e for e in links if abs(e[0][1] - e[1][1]) < 1e-6]
        assert len(links) == 2 and len(flat) == 1 and abs(flat[0][0][1] - (oy + 300)) < .1 and all(abs(e[0][0] - e[1][0]) < 1e-6 or abs(e[0][1] - e[1][1]) < 1e-6 for e in links)   # ổ cắm và công tắc sát nhau: đoạn ngang ở cao độ ổ cắm rồi đoạn đứng lên công tắc; không đoạn nào xiên
        rects = [e for e in msp if e.dxftype() == "LWPOLYLINE" and e.dxf.layer == "NTC-E-MAT-DUNG-MC" and e.closed and len(e) == 4]
        assert sorted(round(sum(p[1] for p in e.get_points("xy")) / 4 - oy) for e in rects) == [300, 300, 1250]
        leaders = [e for e in msp if e.dxftype() == "LEADER" and e.dxf.layer == "NTC-ANNO-TEXT-MC"]
        assert len(leaders) == 3 and all(any(abs(e.vertices[0][0] - d[0][0]) < 1e-6 and min(d[0][1], d[1][1]) <= e.vertices[0][1] <= max(d[0][1], d[1][1]) for d in drops) for e in leaders)
        texts = [e for e in msp if e.dxftype() == "TEXT" and e.dxf.layer == "NTC-ANNO-TEXT-MC"]
        assert sorted(e.dxf.text for e in texts) == ["(L1+N+E)", "(S1+N+E)", "(S1+N+E)", "MẶT CẮT 1", "PVC D20", "PVC D20"] and all(e.dxf.width == 0.85 for e in texts)
        assert sum(1 for e in msp if e.dxftype() == "ELLIPSE" and e.dxf.layer == "NTC-ANNO-MC") == 2                        # hai cụm, hai bó ống
        dims = [e for e in msp if e.dxftype() == "DIMENSION" and e.dxf.layer == "NTC-ANNO-DIM-MC"]
        hor = sorted(round(e.get_measurement() / k) for e in dims if round(e.dxf.get("angle", 0)) % 180 == 0)
        ver = sorted(round(e.get_measurement()) for e in dims if round(e.dxf.get("angle", 0)) % 180 == 90)
        assert hor == [5, 50, 50, 95] and ver == [300, 950]                                                                # mép trái→50→55→150→mép phải 200; sàn→300→1250
        views = {l["name"]: max(l["viewports"], key=lambda v: v["size_mm"][0]) for l in cs.read_back(path, doc)["layouts"] if l["viewports"]}
        own = {"NTC-E-CONDUIT-MC", "NTC-E-MAT-DUNG-MC", "NTC-ANNO-TEXT-MC", "NTC-ANNO-DIM-MC", "NTC-ANNO-MC"}
        assert views["10"]["scale"] == 25.0 and not (own & set(views["10"]["frozen"])) and {"NTC-E-SOCKET", "NTC-E-LIGHTING", "NTC-E-CONDUIT-POWER", "NTC-ANNO-DIM-TUONG"} <= set(views["10"]["frozen"])
        assert all(own <= set(views[n]["frozen"]) for n in views if n != "10")
        assert sh["extent"][0] > info["extent"][2] and views["10"]["view_center"][0] > info["extent"][2]                   # Model dùng chung: hình mặt cắt nằm cạnh phải phần vẽ
        bubbles = [e for e in msp if e.dxftype() == "CIRCLE" and e.dxf.layer == "NTC-ANNO-PHONG-TO"]
        assert len(bubbles) == 1 and bubbles[0].dxf.center[1] < (1684 - 600) * k                                           # bong bóng ngoài mặt tường dưới, phía không có thiết bị
        many, pm = _wall_build(tmp, "m.dxf", {"heights": {"ổ cắm": 300, "công tắc": 1250}, "wall_sections": {"storey_mm": 2800, "min_devices": 1, "per_sheet": 2}})
        assert many["wall_sections"]["n"] == 2 and many["wall_sections"]["layouts"] == ["10"] and many["wall_sections"]["sheets"][0]["title"] == "MẶT CẮT 1,2"
        assert [x["devices"] for x in many["wall_sections"]["sheets"][0]["items"]] == [3, 1] and many["wall_sheet"]["bubbles"] == 2
        one, _ = _wall_build(tmp, "p.dxf", {"heights": {"ổ cắm": 300, "công tắc": 1250}, "wall_sections": {"storey_mm": 2800, "min_devices": 1, "per_sheet": 1}})
        assert one["wall_sections"]["layouts"] == ["10", "11"] and [r["title"].split(" - ")[0] for r in one["layouts"][-2:]] == ["MẶT CẮT 1", "MẶT CẮT 2"]
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_wall_sheet_and_sections_get_their_own_cells_in_frames_layout():
    """model_layout frames: bản của tờ thiết bị trên tường chứa lớp của nó (và nền, thiết bị), bản của tờ mặt cắt chỉ chứa lớp mặt cắt (vẽ thẳng vào ô, không chép), mỗi ô có khung và tên,
    khung nhìn nằm trọn trong ô, không đối tượng nào ngoài mọi ô; bảng kê tờ mặt cắt có offset, frame, slot; số đếm của bảng kê không đổi so với Model dùng chung."""
    from collections import Counter

    import ezdxf
    from lpspec import cad_shopdrawing_sheet as cs
    tmp = Path(tempfile.mkdtemp())
    try:
        over = {"heights": {"ổ cắm": 300, "công tắc": 1250}, "wall_sections": {"storey_mm": 2800, "min_devices": 1}}
        shared, _ = _wall_build(tmp, "s.dxf", over)
        info, path = _wall_build(tmp, "f.dxf", {**over, "model_layout": "frames"})
        assert info["n_frames"] == 7 and [r["kind"] for r in info["layouts"] if r.get("slot")] == ["devices", "wall", "line", "conduit", "line", "conduit", "section"]
        assert all(shared[k] == info[k] for k in ("wall_sheet", "counts", "dims")) and shared["wall_sections"]["n"] == info["wall_sections"]["n"] == 2
        cells = _frame_cells(info)
        doc = ezdxf.readfile(path)
        per, stray = _by_cell(doc, cells)
        assert stray == 0
        layers = {k: Counter(e.dxf.layer for e in v) for k, v in per.items()}
        assert layers["05"]["NTC-ANNO-DIM-TUONG"] == info["wall_sheet"]["dims"] and layers["05"]["NTC-ANNO-PHONG-TO"] > 0 and layers["05"]["NTC-EXREF"] == 0 and "NTC-E-CONDUIT-POWER" not in layers["05"]
        assert set(layers["10"]) <= {"NTC-E-CONDUIT-MC", "NTC-E-MAT-DUNG-MC", "NTC-ANNO-TEXT-MC", "NTC-ANNO-DIM-MC", "NTC-ANNO-MC", "LP-KHUNG-BAN"} and layers["10"]["NTC-E-CONDUIT-MC"] == 3 + 2 + 1
        assert not any("NTC-ANNO-DIM-TUONG" in layers[k] or "NTC-E-CONDUIT-MC" in layers[k] for k in cells if k not in ("05", "10"))
        views = {l["name"]: max(l["viewports"], key=lambda v: v["size_mm"][0] * v["size_mm"][1]) for l in cs.read_back(path, doc)["layouts"] if l["viewports"]}
        for k, r in cells.items():
            v, (x0, y0, x1, y1) = views[k], r["slot"]
            (cx, cy), hx, hy = v["view_center"], v["size_mm"][0] * v["scale"] / 2, v["size_mm"][1] * v["scale"] / 2
            assert x0 - 1 <= cx - hx and cx + hx <= x1 + 1 and y0 - 1 <= cy - hy and cy + hy <= y1 + 1 and "LP-KHUNG-BAN" in v["frozen"], k
            assert sum(1 for e in per[k] if e.dxf.layer == "LP-KHUNG-BAN" and e.dxftype() == "LWPOLYLINE") == 1 and any(e.dxftype() == "TEXT" and e.dxf.text.startswith(f"{k} · ") for e in per[k] if e.dxf.layer == "LP-KHUNG-BAN")
        sec = cells["10"]
        assert sec["offset"] != [0.0, 0.0] and sec["scale"] == 25 and abs((sec["extent"][0] + sec["extent"][2]) / 2 - (sec["slot"][0] + sec["slot"][2]) / 2) < .2   # hình mặt cắt đặt giữa ô của nó
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_shop_questions_ask_the_storey_height_only_when_wall_devices_exist_and_write_it_to_wall_sections():
    """Câu `storey_mm` (chiều cao tầng cho tờ mặt cắt): chỉ hỏi khi hồ sơ có thiết bị gắn tường, gợi ý 2800 ghi nguồn bộ mẫu, trả lời ghi vào du-an.json
    electrical.shop.wall_sections.storey_mm rồi câu biến mất; hồ sơ chỉ có đèn âm trần thì không hỏi; số không dương bị từ chối."""
    from lpspec import shop_questions as sq
    tmp = Path(tempfile.mkdtemp())
    try:
        job = tmp / "job"
        job.mkdir()
        (job / "du-an.json").write_text(json.dumps({"electrical": {"shop": {}}}, ensure_ascii=False), encoding="utf-8")
        dien = {"catalog": [{"id": "a", "kind": "ổ cắm", "name": "Ổ cắm", "mount": "gắn tường"}, {"id": "c", "kind": "đèn", "name": "Đèn", "mount": "âm trần"}],
                "sheets": [{"key": "E-1", "devices": {"a": 3, "c": 5}, "shop_m": 12.0, "proposed_m": 0, "home_m": 0}]}
        (job / "dien.json").write_text(json.dumps(dien, ensure_ascii=False), encoding="utf-8")
        qs = {q["id"]: q for q in sq.questions(job)}
        assert "storey_mm" in qs and qs["storey_mm"]["kind"] == "number" and qs["storey_mm"]["allow_other"] and qs["storey_mm"]["affects"] == {"devices": 3, "sheets": 1}
        assert [o["value"] for o in qs["storey_mm"]["options"]] == [2800] and "mẫu" in qs["storey_mm"]["options"][0]["source"]
        got = sq.answer(job, {"storey_mm": "2800"})
        assert got["saved"] == [{"id": "storey_mm", "value": 2800, "file": "du-an.json"}]
        data = json.loads((job / "du-an.json").read_text(encoding="utf-8"))
        assert data["electrical"]["shop"]["wall_sections"] == {"storey_mm": 2800} and "storey_mm" not in {q["id"] for q in sq.questions(job)}
        for bad in ({"storey_mm": 0}, {"storey_mm": -5}, {"storey_mm": "cao"}):
            try:
                sq.answer(job, bad)
                raise AssertionError(f"{bad} phải bị từ chối")
            except ValueError:
                pass
        dien["catalog"] = dien["catalog"][1:]
        dien["sheets"][0]["devices"] = {"c": 5}
        (job / "dien.json").write_text(json.dumps(dien, ensure_ascii=False), encoding="utf-8")
        assert "storey_mm" not in {q["id"] for q in sq.questions(job)}                                                    # không thiết bị gắn tường: không hỏi
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_gauntlet_recounts_wall_chains_heights_frames_and_sections_independently_of_the_build():
    """Cổng đếm lại tờ thiết bị trên tường và mặt cắt bằng mã riêng (wall_groups, expect_wall) từ tâm thiết bị gắn tường và mặt tường: số chuỗi, tổng mm, nhãn cao độ, khung,
    số mặt cắt trùng bảng kê của lõi; thiếu cao độ thì không khung; mẫu nhãn cao độ đọc đúng số."""
    from collections import Counter

    from lpspec import electrical_shop as es
    from lpspec.engines import PT_MM
    g = _di32_gauntlet()
    k = PT_MM * 100
    s, items, walls = _wall_sample()
    tmp = Path(tempfile.mkdtemp())
    try:
        info, _ = _wall_build(tmp, "g.dxf", {"heights": {"ổ cắm": 300, "công tắc": 1250}, "wall_sections": {"storey_mm": 2800, "min_devices": 1}})
        shop = es.shop_cfg({"heights": {"ổ cắm": 300, "công tắc": 1250}, "wall_sections": {"storey_mm": 2800, "min_devices": 1}, "model_layout": "shared"})
        at = lambda p: (p[0] * k, (1684 - p[1]) * k)
        faces = es.split_faces([(at(a), at(b)) for a, b in walls], shop["wall_min_mm"])
        devs = []
        for d in s["devices"]:
            x0, y0, x1, y1 = es._extent([[at(p) for p in q] for q in d["polys"]])
            if items[d["g"]]["kind"] in ("ổ cắm", "công tắc"):
                devs.append((((x0 + x1) / 2, (y0 + y1) / 2), items[d["g"]]["kind"], max(x1 - x0, y1 - y0)))
        groups = g.wall_groups(devs, faces, shop)
        assert [(w["hor"], len(w["devs"]), w["side"]) for w in groups] == [(True, 3, 1), (False, 1, 1)]
        ws = g.expect_wall(groups, faces, shop, 100)
        assert (ws["dims"], ws["frames"], ws["clusters"]) == (info["wall_sheet"]["dims"], info["wall_sheet"]["zoom_frames"], info["wall_sheet"]["clusters"]) == (5, 3, 3)
        assert abs(ws["dim_mm"] - info["wall_sheet"]["dim_mm"]) < 1.0 and ws["labels"] == Counter({300.0: 3, 1250.0: 1}) and sum(ws["labels"].values()) == info["wall_sheet"]["heights"]
        assert [(x["n"], x["heights"]) for x in ws["sections"]] == [(3, [300.0, 1250.0]), (1, [300.0])] and len(ws["sections"]) == info["wall_sections"]["n"]
        assert [x["key"] for x in ws["sections"]] == [it["key"] for sh in info["wall_sections"]["sheets"] for it in sh["items"]]
        less = g.expect_wall(groups, faces, es.shop_cfg({"heights": {"ổ cắm": 300}, "wall_sections": {"storey_mm": 2800, "min_devices": 2}}), 100)
        assert less["labels"] == Counter({300.0: 3}) and less["frames"] == 3 and [(x["n"], x["xs"]) for x in less["sections"]] == [(2, [round(50 * k, 1), round(150 * k, 1)])]
        assert g.expect_wall([], faces, shop, 100)["dims"] == 0 and g.wall_groups(devs, ([], []), shop) == []
        import re
        pat = g.height_pattern({"height_label": "FFL + {mm}"})
        assert re.fullmatch(pat, "FFL + 300").group(1) == "300" and re.fullmatch(pat, "FFL + 1250.5").group(1) == "1250.5" and not re.fullmatch(pat, "H=FFL+300")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_every_paper_layout_clears_its_own_psltscale_bit_when_the_conduit_linetype_is_in_real_mm():
    """AutoCAD lưu PSLTSCALE theo TỪNG layout (bit 1 của mã 70 trong LAYOUT), đầu tệp $PSLTSCALE chỉ áp cho layout kích hoạt: kiểu nét cỡ ống theo mm thật thì mọi layout giấy
    dựng ra phải xoá bit đó (đọc lại DXF), bit của Model không đụng; kiểu nét theo mm giấy (không pattern) thì bit vẫn 1 như trước; `set_psltscale` sửa layout đã có."""
    import ezdxf
    from lpspec import cad_shopdrawing_sheet as cs
    tmp = Path(tempfile.mkdtemp())
    try:
        info, path = _wall_build(tmp, "r.dxf", {})
        doc = ezdxf.readfile(path)
        flags = {l.name: int(l.dxf.get("layout_flags", 1)) for l in doc.layouts}
        assert info["linetype_pattern"] and doc.header["$PSLTSCALE"] == 0 and len(flags) == len(info["layouts"]) + 1 and all(not (v & 1) for n, v in flags.items() if n != "Model"), flags
        paper, pp = _wall_build(tmp, "p.dxf", {"conduit_sizes": {"pattern": None}})
        pdoc = ezdxf.readfile(pp)
        assert not paper["linetype_pattern"] and int(pdoc.header.get("$PSLTSCALE", 1)) == 1 and all(int(l.dxf.get("layout_flags", 1)) & 1 for l in pdoc.layouts if l.name != "Model")
        doc2 = cs.new_document()
        a, b = doc2.layouts.new("A"), doc2.layouts.new("B")
        assert a.dxf.layout_flags & 1 and cs.set_psltscale(doc2) == 0                                                       # đầu tệp 1: không sửa gì
        cs.conduit_linetype(doc2, "D20", cs.standard(), {"dash_mm": 300, "pad_mm": 75, "text_mm": 50, "step_mm": 575})
        assert doc2.header["$PSLTSCALE"] == 0 and not (a.dxf.layout_flags & 1) and not (b.dxf.layout_flags & 1)              # pattern: xoá bit ở layout đã có
        c = doc2.layouts.new("C")
        assert c.dxf.layout_flags & 1 and cs.set_psltscale(doc2, c) == 1 and not (c.dxf.layout_flags & 1) and cs.set_psltscale(doc2) == 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# ---- DI-41: tuyến ống và tường (electrical_route): đếm chỗ xuyên, dựng lại hình tuyến, ký hiệu ống lót và ống đi xuống, cổng đếm lại
def _route_rooms(doors: bool = True):
    """Ba phòng 4 × 5 m cạnh nhau (x 0..12000, y 0..5000 mm), vách ngăn dày 100 ở x = 4000 và 8000, hành lang y 5000..7000 (tường ngoài y = 7000); tường phòng/hành lang
    y = 5000 hở cửa 900 giữa mỗi phòng khi `doors`. Ba ổ cắm gắn tường dưới (y = 300) giữa mỗi phòng. Trả (faces, devices) theo mm."""
    from lpspec import electrical_shop as es
    raw = [((x + d, 0), (x + d, 5000)) for x in (4000, 8000) for d in (-50, 50)] + [((0, 0), (12000, 0)), ((0, 7000), (12000, 7000)), ((-100, 0), (-100, 7000)), ((12100, 0), (12100, 7000))]
    for i in range(3):
        raw += [((i * 4000, 5000), (i * 4000 + 1550, 5000)), ((i * 4000 + 2450, 5000), (i * 4000 + 4000, 5000))] if doors else [((i * 4000, 5000), (i * 4000 + 4000, 5000))]
    devices = [{"centre": (2000 + 4000 * i, 300), "box": (1900 + 4000 * i, 200, 2100 + 4000 * i, 400), "kind": "ổ cắm", "mount": "", "size": 200} for i in range(3)]
    return es.split_faces(raw, 800), devices


def test_route_walls_count_each_wall_once_and_tell_oblique_from_square_crossings():
    """Đếm chỗ xuyên tường: hai mặt của một bức tường (cách nhau dưới wall_thick_mm) là MỘT lần; đoạn ngang/dọc xuyên là vuông góc, đoạn xiên là không; đoạn song song
    (kể cả nằm trên nét hay trong lòng tường), đoạn chỉ chạm đầu mặt, đoạn đi qua ô cửa (không có nét) không tính; một đoạn thẳng xuyên hai bức tường là "quá mức" với
    max_wall_crossings 1, không với 2."""
    from lpspec import electrical_route as er, electrical_shop as es
    faces = es.split_faces([((5000, 0), (5000, 6000)), ((5100, 0), (5100, 6000)), ((8000, 0), (8000, 6000)), ((8100, 0), (8100, 6000)),
                            ((0, 3000), (4000, 3000)), ((5000, 3000), (10000, 3000)), ((0, 3100), (4000, 3100)), ((5000, 3100), (10000, 3100))], 800)
    w = er.Walls(faces)
    assert er.segment_hits((1000, 500), (7000, 500), w) == [(4000.0, True), (4100.0, True)]                       # hai mặt của một bức tường, vuông góc
    assert [(round(x["at"]), x["faces"], x["perp"]) for x in er.walls_crossed(er.segment_hits((1000, 500), (7000, 500), w), 400)] == [(4000, 2, True)]
    assert er.walls_crossed(er.segment_hits((1000, 500), (7000, 500), w), 50) == [{"at": 4000.0, "end": 4000.0, "faces": 1, "perp": True}, {"at": 4100.0, "end": 4100.0, "faces": 1, "perp": True}]   # dày hơn ngưỡng: hai bức
    skew = er.crossings([(1000, 500), (9000, 2000)], w)
    assert [(x["faces"], x["perp"]) for x in skew] == [(2, False), (2, False)] and round(skew[0]["pt"][0]) == 5050                 # xiên: không vuông góc, điểm giữa bức tường
    assert er.segment_hits((5050, 100), (5050, 2900), w) == [] and er.segment_hits((5000, 100), (5000, 2900), w) == []           # trong lòng tường, trên nét: song song
    assert er.segment_hits((5050, 100), (5050, 5900), w) == [(2900.0, True), (3000.0, True)]                                       # chạy tiếp lên thì xuyên tường ngang y = 3000 (bắt đầu lại từ x = 5000)
    assert er.segment_hits((4500, 2000), (4500, 4000), w) == [] and er.segment_hits((1000, 500), (5000, 500), w) == []           # qua ô cửa; chạm đầu mặt
    assert er.segment_hits((1000, 2000), (1000, 4000), w) == [(1000.0, True), (1100.0, True)]                                       # dọc xuyên tường ngang
    one = er.summary([[(1000, 500), (9000, 500)]], w, {**er.DEFAULTS, "max_wall_crossings": 1})
    assert (one["routes"], one["crossing"], one["walls"], one["skew"], one["over"], one["m"]) == (1, 1, 2, 0, 1, 8.0)              # một đoạn thẳng xuyên hai vách: quá mức
    assert er.summary([[(1000, 500), (9000, 500)]], w, {**er.DEFAULTS, "max_wall_crossings": 2})["over"] == 0
    assert er.summary([[(1000, 500), (9000, 2000)]], w)["skew"] == 2 and er.summary([], w) == {"routes": 0, "crossing": 0, "walls": 0, "skew": 0, "over": 0, "m": 0}
    assert not er.Walls(([], [])) and er.cfg_of({"routing": {"cross_penalty_mm": 1, "sleeve": {"width_mm": 9}}})["sleeve"] == {"on": True, "width_mm": 9, "extend_mm": 1.0}


def test_route_links_merge_corners_of_one_circuit_but_keep_devices_and_branches():
    """links_of: đỉnh gãy chữ L của cách vẽ cũ (nút bậc hai, không phải thiết bị, hai đoạn cùng cờ) nối thành một link; nút là thiết bị, nút ba nhánh, hai đoạn khác cờ thì tách."""
    from lpspec import electrical_route as er
    a, turn, b, c = (0.0, 0.0), (1000.0, 0.0), (1000.0, 800.0), (2000.0, 800.0)
    legs = [(a, turn, False), (turn, b, False), (b, c, False)]
    assert [l["pts"] for l in er.links_of(legs, lambda p: False)] == [[a, turn, b, c]]                                                 # không thiết bị nào: một link
    assert [l["pts"] for l in er.links_of(legs, lambda p: p == b)] == [[a, turn, b], [b, c]]                                            # b là thiết bị: tách ở b
    assert [l["pts"] for l in er.links_of([(a, turn, False), (turn, b, True)], lambda p: False)] == [[a, turn], [turn, b]]              # khác cờ: không nối
    tee = er.links_of(legs + [(turn, (1000.0, -500.0), False)], lambda p: False)
    assert sorted(len(l["pts"]) for l in tee) == [2, 2, 3] and [l["pts"] for l in tee][0] == [a, turn]                                # nút ba nhánh ở turn: tách
    assert er._straight([(0, 0), (0, 0), (500, 0), (1000, 0), (1000, 500)]) == [(0, 0), (1000, 0), (1000, 500)]
    assert er._split([((0, 0), (1000, 0), "M1", False), ((500, 0), (500, 300), "M2", False)], 50) == [((0, 0), (500, 0), "M1", False), ((500, 0), (1000, 0), "M1", False), ((500, 0), (500, 300), "M2", False)]   # chữ T: tách trục ở chân nhánh


def test_router_goes_through_the_door_when_near_and_crosses_square_with_a_sleeve_when_not():
    """Tình huống người dùng chỉ ra: ba ổ cắm ở ba phòng ngăn bởi hai vách song song. Mạch nối ổ cắm phòng 1 thẳng sang phòng 3 (xuyên hai vách trên một đoạn, đi qua phòng
    giữa): có cửa ra hành lang thì tuyến mới đi vòng qua hành lang, không xuyên vách nào; mạch nối lần lượt ba ổ cắm mà không có cửa thì mỗi link xuyên đúng một vách, vuông
    góc, mỗi chỗ một ký hiệu ống lót; không đoạn nào xuyên quá một vách. Thiết bị gắn tường nhận ống từ phía phòng, vuông góc."""
    from lpspec import electrical_route as er
    shop = {"wall_sheet": {"kinds": ["ổ cắm"], "snap_mm": 1500}}
    faces, devices = _route_rooms(doors=True)
    skip_middle = [{"pts": [(2000, 300), (10000, 300)], "new": False, "circuit": "M1"}]
    r2, _, info = er.reroute(skip_middle, [], faces, devices, shop, lambda c: "POWER")
    assert (info["before"]["walls"], info["before"]["over"]) == (2, 1) and (info["after"]["walls"], info["after"]["over"], info["after"]["skew"]) == (0, 0, 0), info
    assert max(p[1] for q in r2 for p in q["pts"]) > 5000 and info["groups"]["POWER"]["rerouted"] == 1 and info["sleeves"] == []   # đi vòng qua hành lang (y > 5000), không ký hiệu ống lót
    assert all(q["circuit"] == "M1" and not q["new"] for q in r2) and {tuple(q["pts"][0]) for q in r2} | {tuple(q["pts"][-1]) for q in r2} >= {(2000, 300), (10000, 300)}   # mạch, hai đầu giữ nguyên
    ends = [q for q in r2 if (2000, 300) in q["pts"]]
    assert len(ends) == 1 and ends[0]["pts"][0][0] == ends[0]["pts"][1][0] == 2000 and ends[0]["pts"][1][1] > 300                   # tới ổ cắm: đoạn dọc, từ phía phòng
    assert [d["centre"] for d in info["drops"]] == [(2000, 300), (10000, 300)] and info["drops"][0]["dir"] == (0.0, 1.0)
    faces2, _ = _route_rooms(doors=False)
    chain = [{"pts": [(2000, 300), (6000, 300)], "new": False, "circuit": "M1"}, {"pts": [(6000, 300), (10000, 300)], "new": False, "circuit": "M1"}]
    r3, _, info3 = er.reroute(chain, [], faces2, devices, shop, lambda c: "POWER")
    assert (info3["after"]["walls"], info3["after"]["skew"], info3["after"]["over"]) == (2, 0, 0) and len(info3["sleeves"]) == 2
    assert sorted(round(c["pt"][0]) for c in info3["sleeves"]) == [4000, 8000] and all(c["perp"] and c["thick"] == 100.0 for c in info3["sleeves"])
    assert len({(q["circuit"], tuple(sorted(map(tuple, q["pts"])))) for q in r3}) == len(r3) == 5                                     # đoạn tiếp cận ổ cắm giữa dùng chung hai link: một lần
    assert er.reroute(chain, [], ([], []), devices, shop, lambda c: "POWER")[2]["skipped"] == "không đọc được mặt tường"
    off = er.reroute(skip_middle, [], faces, devices, {**shop, "routing": {"on": False}}, lambda c: "POWER")
    assert off[0] == skip_middle and off[2]["skipped"] == "routing.on tắt" and off[2]["after"] == off[2]["before"]


def test_router_shares_a_trunk_between_circuits_of_one_system_and_keeps_total_metres_down():
    """Hai mạch cùng hệ chạy song song cách 600 mm suốt 10 m: với share_factor 0,5 mạch sau nhập vào tuyến của mạch trước (trục chung, đoạn chung trùng nhau từng mắt nên nơi vẽ
    gộp thành một ống mang hai mạch), tổng mét ống thật giảm; share_factor 1 thì giữ hai tuyến riêng. Cùng mạch đi lại đoạn đã có thì không tốn."""
    from lpspec import electrical_route as er
    faces = ([(-500.0, -1000.0, 3000.0), (12000.0, -1000.0, 3000.0)], [(-1000.0, -500.0, 12000.0), (3000.0, -500.0, 12000.0)])
    routes = [{"pts": [(0, 0), (10000, 0)], "new": False, "circuit": "M1"}, {"pts": [(0, 600), (10000, 600)], "new": False, "circuit": "M2"}]
    r2, _, info = er.reroute(routes, [], faces, [], {"routing": {"share_factor": 0.5}}, lambda c: "LIGHTING")
    unique = {tuple(sorted(map(tuple, q["pts"]))) for q in r2}
    shared = [k for k in unique if sum(1 for q in r2 if tuple(sorted(map(tuple, q["pts"]))) == k) == 2]
    assert shared and all(k[0][1] == k[1][1] == 0 for k in shared) and info["groups"]["LIGHTING"]["rerouted"] == 1                   # M2 nhập vào trục y = 0 của M1
    assert info["after"]["m"] < info["before"]["m"] == 20.0 and abs(sum(math.dist(a, b) for a, b in unique) / 1000 - info["after"]["m"]) < 1e-6
    same, _, info1 = er.reroute(routes, [], faces, [], {"routing": {"share_factor": 1.0}}, lambda c: "LIGHTING")
    assert info1["after"]["m"] == 20.0 and info1["groups"]["LIGHTING"]["rerouted"] == 0 and len(same) == 2
    r = er.Router(er.Walls(faces), er.cfg_of({}))
    r.lay((0, 0), (10000, 0), "M1")
    assert r.edge_cost("h", 0.0, 2000.0, 5000.0, "M1") == (0.0, 0) and r.edge_cost("h", 0.0, 2000.0, 5000.0, "M2") == (1500.0, 0) and r.edge_cost("h", 600.0, 2000.0, 5000.0, "M2") == (3000.0, 0)
    assert r.edge_cost("h", 1000.0, 11000.0, 13000.0, "M3") == (2000.0 + 6000.0, 1)                                                   # cạnh xuyên mặt tường x = 12000: phạt một bức


def _route_sample():
    """Mẫu `_wall_sample` thêm một vách mỏng (một nét) x = 400 pt từ y 450 tới 600 cắt ngang tuyến M1 (350, 590)–(450, 590): phòng kín, không cửa."""
    s, items, walls = _wall_sample()
    return s, items, walls + [((400, 450), (400, 600))]


def test_build_reroutes_draws_sleeves_and_drops_and_reports_before_after():
    """Trong bộ shop: tuyến tới ổ cắm, công tắc (gắn tường) đi vuông góc từ phía phòng; chỗ xuyên vách có ký hiệu ống lót (hình chữ nhật kín trên lớp hộp đấu nối của hệ), mỗi
    thiết bị gắn tường có ống chạm một ký hiệu ống đi xuống (hai vòng tròn); bảng kê ghi trước/sau, số ký hiệu, mét ống theo tuyến đã vẽ; tắt routing.on thì như cũ."""
    import ezdxf
    from lpspec.engines import PT_MM
    k = PT_MM * 100
    s, items, walls = _route_sample()
    tmp = Path(tempfile.mkdtemp())
    try:
        info, path = _wall_build(tmp, "r.dxf", {"heights": {"ổ cắm": 300}}, s, items, walls)
        rt = info["routing"]
        assert rt["on"] and rt["skipped"] is None and rt["before"]["walls"] == 1 and rt["after"]["walls"] == 1 and rt["after"]["skew"] == 0 and rt["after"]["over"] == 0, rt
        assert (rt["crossings"], rt["sleeves"], rt["drops"], rt["drop_shape"], rt["terminals"], rt["wall_devices_touched"]) == (1, 1, 3, "two_circles", 4, 3), rt
        assert rt["groups"]["POWER"]["rerouted"] == 1 and rt["groups"]["LIGHTING"]["rerouted"] == 0 and info["counts"]["sleeves"] == 1 and info["counts"]["drops"] == 3
        assert info["conduit_m_design"] == 0.0 and abs(info["conduit_m"] - rt["after"]["m"]) < 0.11 and rt["after"]["m"] > rt["before"]["m"]        # đoạn tiếp cận 300 mm mỗi đầu
        doc = ezdxf.readfile(path)
        msp = list(doc.modelspace())
        sleeves = [e for e in msp if e.dxftype() == "LWPOLYLINE" and e.dxf.layer == "NTC-E-JBOX-POWER" and e.closed and len(e) == 4]
        circles = [e for e in msp if e.dxftype() == "CIRCLE" and e.dxf.layer.startswith("NTC-E-JBOX-")]
        assert len(sleeves) == 1 and len(circles) == 6 and all(e.dxf.get("color", 256) == 256 for e in sleeves + circles) and doc.layers.get("NTC-E-JBOX-POWER").dxf.color == 6
        xs = [p[0] for p in sleeves[0].get_points("xy")]
        assert abs((min(xs) + max(xs)) / 2 - 400 * k) < 1.0 and abs(max(xs) - min(xs) - 2 * 100) < 1e-6                             # trùm lên vách x = 400, dài 2 × extend_mm giấy (vách một nét)
        routes = [e for e in msp if e.dxftype() == "LWPOLYLINE" and e.dxf.layer == "NTC-E-CONDUIT-POWER" and not e.closed]
        pts = [tuple(p)[:2] for e in routes for p in e.get_points("xy")]
        assert all(abs(p[0] - q[0]) < 1e-6 or abs(p[1] - q[1]) < 1e-6 for e in routes for p, q in zip(e.get_points("xy"), list(e.get_points("xy"))[1:]))   # ngang dọc
        assert min(p[1] for p in pts) >= (1684 - 590) * k - 1e-6 and max(p[1] for p in pts) > (1684 - 590) * k + 250                   # tuyến rời ổ cắm đi lên (phía phòng) ≥ 300 mm
        assert all(abs(e.dxf.center[1] - ((1684 - 590) * k + 200)) < 1.0 for e in circles if e.dxf.layer == "NTC-E-JBOX-POWER")       # ký hiệu ống đi xuống cách tâm ổ cắm 2 mm giấy về phía ống
        table = [e.dxf.text for e in doc.layouts.get("03") if e.dxftype() == "TEXT"]
        assert any(t.startswith("TỔNG 3 MẠCH, ") and f"{info['conduit_m']:.1f}" in t for t in table)                                   # bảng mạch nói cùng con số với bảng kê
        off, po = _wall_build(tmp, "o.dxf", {"heights": {"ổ cắm": 300}, "routing": {"on": False}}, s, items, walls)
        assert off["routing"]["skipped"] == "routing.on tắt" and off["counts"]["sleeves"] == 0 and off["counts"]["drops"] == 0 and off["routes"] == {"LIGHTING": 1, "POWER": 1}
        assert not any(e.dxftype() == "CIRCLE" for e in ezdxf.readfile(po).modelspace()) and abs(off["conduit_m"] - off["routing"]["before"]["m"]) < 0.11
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_gauntlet_counts_wall_crossings_from_the_file_and_the_planted_faults_change_the_geometry_it_checks():
    """Cổng đếm chỗ xuyên tường bằng hàm riêng (wall_hits, group_walls: hai mặt một bức, xiên, song song không tính); ba lỗi cấy DI-41 đổi đúng thứ cổng đo: tuyến kéo xiên
    qua tường (xuất hiện chỗ xuyên không vuông góc), mất ký hiệu ống lót (ít đi một hình), tuyến nối thẳng qua hai vách (một đoạn xuyên quá mức)."""
    import ezdxf
    from lpspec import electrical_route as er, electrical_shop as es, equipment
    from lpspec.engines import PT_MM
    g = _di32_gauntlet()
    faces = es.split_faces([((5000, 0), (5000, 6000)), ((5100, 0), (5100, 6000)), ((0, 3000), (4000, 3000)), ((0, 3100), (4000, 3100))], 800)
    assert g.wall_hits((1000, 500), (7000, 500), faces, 50) == [(4000.0, True), (4100.0, True)] and g.group_walls(g.wall_hits((1000, 500), (7000, 500), faces, 50), 400) == [(4050.0, 2, True)]
    assert g.wall_hits((1000, 500), (7000, 2000), faces, 50) == [(round(4000 * math.hypot(6000, 1500) / 6000, 6), False), (round(4100 * math.hypot(6000, 1500) / 6000, 6), False)] or \
        [perp for _, perp in g.wall_hits((1000, 500), (7000, 2000), faces, 50)] == [False, False]
    assert g.wall_hits((5050, 100), (5050, 5900), faces, 50) == [] and g.wall_hits((4500, 2000), (4500, 4000), faces, 50) == [] and g.wall_hits((1000, 2000), (1000, 4000), faces, 50) == [(1000.0, True), (1100.0, True)]
    k = PT_MM * 100
    s, items, walls = _route_sample()
    tmp = Path(tempfile.mkdtemp())
    try:
        info, path = _wall_build(tmp, "g.dxf", {"heights": {"ổ cắm": 300}}, s, items, walls)
        over = {"heights": {"ổ cắm": 300}, "model_layout": "shared"}
        cfg = {"shop": es.shop_cfg(over), "cad": equipment.load_profile()["electrical"]["cad"]}
        at = lambda p: (p[0] * k, (1684 - p[1]) * k)
        mm_faces = es.split_faces([(at(a), at(b)) for a, b in walls], cfg["shop"]["wall_min_mm"])
        conduits = lambda doc: [[tuple(p)[:2] for p in e.get_points("xy")] for e in doc.modelspace() if e.dxftype() == "LWPOLYLINE" and e.dxf.layer.startswith("NTC-E-CONDUIT-") and not e.closed]
        sleeves = lambda doc: sum(1 for e in doc.modelspace() if e.dxftype() == "LWPOLYLINE" and e.dxf.layer.startswith("NTC-E-JBOX-") and e.closed and len(e) == 4)
        clean = ezdxf.readfile(path)
        base = er.summary(conduits(clean), mm_faces)
        assert (base["walls"], base["skew"], base["over"]) == (1, 0, 0) and sleeves(clean) == 1
        doc = ezdxf.readfile(path)
        g.plant_doc(doc, "một tuyến kéo xiên qua tường", info, cfg, mm_faces)
        assert er.summary(conduits(doc), mm_faces)["skew"] >= 1
        doc = ezdxf.readfile(path)
        g.plant_doc(doc, "mất một ký hiệu xuyên tường", info, cfg, mm_faces)
        assert sleeves(doc) == 0 and er.summary(conduits(doc), mm_faces)["walls"] == 1
        doc = ezdxf.readfile(path)
        g.plant_doc(doc, "một tuyến nối thẳng hai phòng qua hai vách", info, cfg, mm_faces)
        assert er.summary(conduits(doc), mm_faces)["over"] >= 1
        try:
            g.plant_doc(ezdxf.readfile(path), "một tuyến kéo xiên qua tường", info, cfg, ([], []))
            assert False, "không có mặt tường mà vẫn cấy được"
        except LookupError:
            pass
        assert {"một tuyến kéo xiên qua tường", "mất một ký hiệu xuyên tường", "một tuyến nối thẳng hai phòng qua hai vách"} <= set(g.FAULTS) and g.FAULTS["mất một ký hiệu xuyên tường"] == "C5"
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


_RISER_FONT = Path("C:/Windows/Fonts/arial.ttf")
_RISER_LEVELS = [(f"LEVEL {k}", 600 - 100 * (k - 1)) for k in range(1, 7)]       # L1 ở y 600 … L6 ở y 100; khoảng tầng thứ k (từ 0) có tâm ở y = 550 - 100 k


def _riser_page(levels, axes, labels):
    """Trang sơ đồ trục đứng giả. levels = [(chữ tầng, y tâm)]; axes = [(x, y trên, y dưới)] vẽ thành các đoạn 12 pt cách nhau 6 pt (nét đứt bị PDF chẻ thành
    hàng chục đoạn rời); labels = [(x trái, y tâm, chữ)]. Trả (tài liệu, trang): giữ tài liệu sống tới khi đọc xong."""
    import pymupdf
    assert _RISER_FONT.is_file(), f"thiếu phông {_RISER_FONT} để dựng PDF thử có tiếng Việt"
    doc = pymupdf.open()
    pg = doc.new_page(width=700, height=720)
    pg.insert_font(fontname="lpuni", fontfile=str(_RISER_FONT))
    for x, y, text in [(40, y, t) for t, y in levels] + list(labels):
        pg.insert_text((x, y + 3), text, fontname="lpuni", fontsize=8)
    for x, top, bottom in axes:
        y = top
        while y < bottom:
            pg.draw_line((x, y), (x, min(y + 12, bottom)), width=0.5)
            y += 18
    return doc, pg


def test_riser_two_dashed_axes_become_two_stacks_with_the_right_size_per_floor_span():
    """Hai trục đứng, mỗi trục vẽ thành hàng chục đoạn ngắn đứt quãng, 6 tầng, cỡ khác nhau theo từng khoảng tầng: ra đúng 2 trục, đúng cỡ từng khoảng, đúng bbox của
    nhãn nguồn. Nhãn của ống nhánh nằm xa mọi trục không được lọt vào trục nào."""
    from lpspec import riser_stack as rs
    a_sizes, b_sizes = ["DN80", "DN80", "DN65", "DN50", "DN50"], ["DN40", "DN32", "DN32", "DN25", "DN25"]
    labels = [(208, 550 - 100 * k, s) for k, s in enumerate(a_sizes)] + [(458, 550 - 100 * k, s) for k, s in enumerate(b_sizes)]
    labels += [(358, 350, "DN20"), (330, 250, "DN15"), (600, 450, "DN100")]
    doc, pg = _riser_page(_RISER_LEVELS, [(200, 80, 620), (450, 80, 620)], labels)
    assert len(pg.get_drawings()) > 40                                               # nét đứt thật: mỗi trục hàng chục đoạn
    r = rs.read_page(pg)
    assert r["n_ladders"] == 1 and r["n_axes"] == 2 and len(r["stacks"]) == 2 and r["notes"] == [], r
    a, b = r["stacks"]
    assert (a["axis"]["x"], b["axis"]["x"]) == (200.0, 450.0) and a["levels"] == b["levels"] == ["L1", "L2", "L3", "L4", "L5", "L6"]
    assert [s["size"] for s in a["spans"]] == a_sizes and [s["size"] for s in b["spans"]] == b_sizes
    assert [(s["from_level"], s["to_level"]) for s in a["spans"]] == [("L1", "L2"), ("L2", "L3"), ("L3", "L4"), ("L4", "L5"), ("L5", "L6")]
    for st, x in ((a, 208), (b, 458)):
        for k, sp in enumerate(st["spans"]):
            x0, y0, x1, y1 = sp["bbox"]
            assert sp["zone"] == "between" and abs(x0 - x) < 1 and y0 < 550 - 100 * k < y1 and sp["source_text"] == sp["size"] and sp["kind"] == "dn" and not sp["disputed"], sp
    assert [(s["from_level"], s["to_level"], s["size"], s["n_spans"]) for s in a["bands"]] == [("L1", "L3", "DN80", 2), ("L3", "L4", "DN65", 1), ("L4", "L6", "DN50", 2)]
    assert a["contiguous"] and a["n_readable"] == 5 and a["n_unreadable"] == 0 and (a["from_level"], a["to_level"]) == ("L1", "L6") and not a["name_on_drawing"]


def test_riser_span_without_a_label_is_unreadable_and_never_borrows_the_neighbour_size():
    """Khoảng tầng giữa không có nhãn: ghi "không đọc được" kèm lý do, bbox rỗng, KHÔNG mang cỡ tầng kề. Ca này đặt ở chỗ hai cách làm tách nhau: tầng dưới DN100, tầng trên DN50,
    nên nội suy từ dưới ra DN100, từ trên ra DN50, theo trung bình ra số khác; chỉ cách ghi trống mới đúng. Dải cỡ liên tục bị cắt đứt tại khoảng trống."""
    from lpspec import riser_stack as rs
    sizes = ["DN100", "DN100", None, "DN50", "DN50"]
    labels = [(208, 550 - 100 * k, s) for k, s in enumerate(sizes) if s] + [(340, 350, "DN32")]      # nhãn ống nhánh xa trục ngay trong khoảng bị trống
    doc, pg = _riser_page(_RISER_LEVELS, [(200, 80, 620)], labels)
    (st,) = rs.read_page(pg)["stacks"]
    assert [s["size"] for s in st["spans"]] == ["DN100", "DN100", rs.UNREADABLE, "DN50", "DN50"]
    gap = st["spans"][2]
    assert (gap["from_level"], gap["to_level"]) == ("L3", "L4") and gap["bbox"] == [] and gap["source_text"] == "" and gap["unit"] == "" and gap["kind"] == ""
    assert gap["empty_reason"] == rs.REASON_NO_LABEL and gap["other_sizes"] == [] and not gap["disputed"], gap
    assert st["n_readable"] == 4 and st["n_unreadable"] == 1 and st["contiguous"]
    assert [(b["from_level"], b["to_level"], b["size"]) for b in st["bands"]] == [("L1", "L3", "DN100"), ("L3", "L4", rs.UNREADABLE), ("L4", "L6", "DN50")]


def test_riser_two_systems_sharing_a_shaft_are_split_by_system_code_without_mixing_sizes():
    """Hai nét đứng sát nhau (hộc kỹ thuật có hai ống đi chung), mã hệ khác nhau: tách thành hai trục, mỗi trục chỉ mang cỡ của hệ mình. Khoảng tầng mà hệ này không có
    nhãn còn nhãn của hệ kia thì ô trống, lý do là hộc dùng chung. Luồng hệ lấy theo từ điển của skill (profiles/tokens.json), không từ điển thứ hai."""
    import pymupdf
    from lpspec import riser_stack as rs
    font = pymupdf.Font(fontfile=str(_RISER_FONT))
    sad = ["800x400", "800x400", "600x300", "600x300", "400x300"]
    rad = ["500x300", "500x300", None, "400x250", "400x250"]
    labels = [(292 - font.text_length(f"SAD {s}", fontsize=8), 550 - 100 * k, f"SAD {s}") for k, s in enumerate(sad)]
    labels += [(322, 550 - 100 * k, f"RAD {s}") for k, s in enumerate(rad) if s]
    doc, pg = _riser_page(_RISER_LEVELS, [(300, 80, 620), (314, 80, 620)], labels)
    r = rs.read_page(pg, group="HVAC")
    assert r["n_axes"] == 1 and len(r["stacks"]) == 2, r                              # hai vách hộc gộp một trục, rồi tách theo mã hệ
    by = {s["system"]: s for s in r["stacks"]}
    assert set(by) == {"SAD", "RAD"} and by["SAD"]["axis"] == by["RAD"]["axis"]
    assert [s["size"] for s in by["SAD"]["spans"]] == sad
    assert [s["size"] for s in by["RAD"]["spans"]] == ["500x300", "500x300", rs.UNREADABLE, "400x250", "400x250"]
    assert by["RAD"]["spans"][2]["empty_reason"] == rs.REASON_OTHER_SYSTEM and by["RAD"]["spans"][2]["bbox"] == []
    assert not {s["size"] for s in by["SAD"]["spans"]} & {"500x300", "400x250"} and all(s["kind"] == "rect" for st in by.values() for s in st["spans"] if s["bbox"])
    assert by["SAD"]["flow"] == "HVAC · ống gió" and by["SAD"]["flow_how"] == "theo_bo_mon"
    flows = {"pipe_system": {"CHWS": "HVAC · nước lạnh"}, "duct_by_group": {"HVAC": "HVAC · ống gió"}}
    assert rs.resolve_flow("CHWS", "dn", "HVAC", {}, flows) == ("HVAC · nước lạnh", "ho_so")                        # mã nằm trong pipe_system của hồ sơ
    assert rs.resolve_flow("SAD", "rect", "HVAC", {"HVAC": {"SAD": {"flow": "Luồng của bảng ký hiệu"}}}, flows) == ("Luồng của bảng ký hiệu", "ban_ve")   # bảng ký hiệu của chính bản vẽ thắng


def test_riser_level_labels_in_every_style_are_recognised_and_ordered_by_height():
    """FLOOR 3, TẦNG 4 (LẦU 3), L5, 14F, TRỆT, HẦM 1, MÁI đều nhận được, và xếp đúng thứ tự cao độ cả khi chỉ có số và chữ (không có toạ độ) lẫn trên một trang."""
    from lpspec import riser_stack as rs
    want = {"FLOOR 3": "L3", "FLOOR 14": "L14", "TẦNG 4 (LẦU 3)": "L4", "TẦNG 14 (LẦU 13)": "L14", "L5": "L5", "L14": "L14", "14F": "L14", "tầng 7": "L7", "TRỆT": "TRỆT",
            "HẦM 1": "B1", "HẦM 2": "B2", "TẦNG HẦM 2": "B2", "BASEMENT 2": "B2", "MÁI": "MÁI", "ROOF": "MÁI", "LEVEL 6~11": "L6~11"}
    for text, name in want.items():
        assert rs.level_name(text) == name, (text, rs.level_name(text))
    for text in ("D25", "C14", "E4", "DN50", "TRỤC: A1", "LEVEL 5 FLOOR PLAN", "TẦNG", ""):                          # tên trục lưới, cỡ ống, tiêu đề: không phải tầng
        assert rs.level_name(text) == "", text
    assert sorted(["L4", "B2", "MÁI", "TRỆT", "L14", "B1", "L3", "L5"], key=rs.level_rank, reverse=True) == ["MÁI", "L14", "L5", "L4", "L3", "TRỆT", "B1", "B2"]
    marks = ["HẦM 1", "TRỆT", "FLOOR 3", "TẦNG 4 (LẦU 3)", "L5", "MÁI"]
    sizes = ["DN100", "DN100", "DN80", "DN80", "DN65"]
    labels = [(208, 550 - 100 * k, s) for k, s in enumerate(sizes)]
    doc, pg = _riser_page([(t, 600 - 100 * i) for i, t in enumerate(marks)], [(200, 80, 620)], labels)
    r = rs.read_page(pg)
    assert r["n_ladders"] == 1 and len(r["stacks"]) == 1, r
    st = r["stacks"][0]
    assert st["levels"] == ["B1", "TRỆT", "L3", "L4", "L5", "MÁI"]
    assert [(s["from_level"], s["to_level"], s["size"]) for s in st["spans"]] == [("B1", "TRỆT", "DN100"), ("TRỆT", "L3", "DN100"), ("L3", "L4", "DN80"), ("L4", "L5", "DN80"), ("L5", "MÁI", "DN65")]


def test_riser_axis_name_is_attached_to_the_nearest_axis_only():
    """Tên trục ghi cạnh nét ("TRỤC: A1"): gắn đúng vào trục gần nó, không gắn vào trục kia. Hai tên cùng sát một trục thì máy không chọn hộ: nêu cả hai, tên do máy đặt."""
    from lpspec import riser_stack as rs
    sizes = ["DN80", "DN80", "DN65", "DN50", "DN50"]
    labels = [(x + 8, 550 - 100 * k, s) for x in (200, 400, 600) for k, s in enumerate(sizes)]
    labels += [(206, 330, "TRỤC: A1"), (406, 330, "TRỤC: B2"), (606, 230, "TRỤC: C3"), (606, 470, "R-07")]            # lệch 20 pt so với nhãn cỡ: không đè, không bị dán chung dòng
    doc, pg = _riser_page(_RISER_LEVELS, [(200, 80, 620), (400, 80, 620), (600, 80, 620)], labels)
    r = rs.read_page(pg)
    st = {s["axis"]["x"]: s for s in r["stacks"]}
    assert set(st) == {200.0, 400.0, 600.0}, r
    assert st[200.0]["name"] == "A1" and st[200.0]["names_on_drawing"] == ["TRỤC: A1"] and st[200.0]["name_on_drawing"] and not st[200.0]["name_disputed"]
    assert st[400.0]["name"] == "B2" and st[400.0]["names_on_drawing"] == ["TRỤC: B2"] and len(st[400.0]["name_bbox"]) == 4
    assert not st[600.0]["name_on_drawing"] and st[600.0]["name_disputed"] and sorted(st[600.0]["names_on_drawing"]) == ["R-07", "TRỤC: C3"] and st[600.0]["name"].startswith("TRUC-x600")
    assert rs.axis_name("TRỤC: A1") == "A1" and rs.axis_name("R-07") == "R-07" and rs.is_axis_name("RISER P-201") and not rs.is_axis_name("DN50")


def test_riser_page_without_vertical_strokes_returns_empty_with_a_reason_and_does_not_raise():
    """Không có nét đứng nào: rỗng kèm lý do, không ném lỗi. Nét đứng chỉ cắt qua một mốc tầng (khung, đầu mũi tên) cũng không thành trục. Trang trống và tệp PDF đọc qua read_pdf cũng vậy."""
    import pymupdf
    from lpspec import riser_stack as rs
    labels = [(208, 550 - 100 * k, s) for k, s in enumerate(["DN80", "DN80", "DN65", "DN50", "DN50"])]
    doc, pg = _riser_page(_RISER_LEVELS, [], labels)
    r = rs.read_page(pg)
    assert r["stacks"] == [] and r["n_ladders"] == 1 and r["n_axes"] == 0 and r["notes"] == ["trang không có nét đứng nào"], r
    doc, pg = _riser_page(_RISER_LEVELS, [(200, 380, 420)], labels)                                                  # chỉ cắt mốc L3 (y 400)
    r = rs.read_page(pg)
    assert r["stacks"] == [] and r["n_axes"] == 0 and "không có nét đứng nào cắt qua 2 mốc tầng" in r["notes"][0], r
    blank = pymupdf.open()
    blank.new_page(width=300, height=300)
    r = rs.read_page(blank[0])
    assert r["stacks"] == [] and r["n_ladders"] == 0 and "không thấy thang tầng" in r["notes"][0], r
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "khong-net.pdf"
        doc, pg = _riser_page(_RISER_LEVELS, [], labels)
        doc.save(path)
        out = rs.read_pdf(path)
        assert out["stacks"] == [] and out["n_pages"] == 1 and out["notes"] == ["trang không có nét đứng nào"], out


def test_riser_conflicting_sizes_in_one_span_are_listed_and_never_merged_into_a_band():
    """Hai cỡ khác nhau của cùng một hệ trong cùng khoảng tầng: cỡ gần trục là cỡ chính, cỡ kia nêu ở other_sizes kèm bbox, khoảng đó có cờ tranh chấp và không bị gộp vào dải
    cỡ giống nhau bên cạnh. Hai nhãn giống hệt nhau trong một khoảng không phải tranh chấp."""
    from lpspec import riser_stack as rs
    labels = [(208, 550, "CW-DN50"), (208, 450, "CW-DN50"), (238, 460, "CW-DN80"), (208, 350, "CW-DN50"), (208, 250, "CW-DN50"), (154, 250, "CW-DN50"), (208, 150, "CW-DN50")]       # nhãn giống hệt ở bên trái trục, cùng khoảng
    doc, pg = _riser_page(_RISER_LEVELS, [(200, 80, 620)], labels)
    r = rs.read_page(pg, group="Cấp thoát nước")
    (st,) = r["stacks"]
    assert st["system"] == "CW" and st["flow"] == "Cấp thoát nước · chưa xếp hệ" and st["flow_how"] == "theo_bo_mon"
    disputed = st["spans"][1]
    assert disputed["size"] == "DN50" and disputed["disputed"] and [o["size"] for o in disputed["other_sizes"]] == ["DN80"] and disputed["other_sizes"][0]["source_text"] == "CW-DN80", disputed
    assert len(disputed["other_sizes"][0]["bbox"]) == 4 and st["n_disputed"] == 1
    assert not st["spans"][3]["disputed"] and st["spans"][3]["other_sizes"] == []                           # hai nhãn CW-DN50 giống nhau
    assert [(b["from_level"], b["to_level"], b["size"], b["disputed"]) for b in st["bands"]] == [("L1", "L2", "DN50", False), ("L2", "L3", "DN50", True), ("L3", "L6", "DN50", False)]


def test_riser_reads_labels_from_annotations_and_counts_a_visible_annotation_once():
    """Nhãn chỉ có ở chú thích (kiểu chữ SHX của AutoCAD) vẫn được đọc; chú thích có hình hiện lên cũng lọt vào lớp chữ nên không được đếm hai lần."""
    import pymupdf
    from lpspec import riser_stack as rs
    doc, pg = _riser_page(_RISER_LEVELS, [(200, 80, 620)], [])
    for k, s in enumerate(["DN80", "DN80", None, "DN50", "DN50"]):
        if s:
            pg.add_text_annot((208, 550 - 100 * k - 8), s)                                                    # chỉ nằm ở chú thích, không có trong lớp chữ
    pg.add_freetext_annot(pymupdf.Rect(208, 340, 268, 360), "DN65", fontsize=8)                               # hiện lên giấy, nên cũng có trong lớp chữ
    assert [lb.text for lb in rs.page_labels(pg)].count("DN65") == 1
    (st,) = rs.read_page(pg)["stacks"]
    assert [s["size"] for s in st["spans"]] == ["DN80", "DN80", "DN65", "DN50", "DN50"], st["spans"]


def test_riser_size_labels_are_read_with_their_system_code_before_or_after_the_size():
    """Cỡ DN, đường kính ngoài, hình chữ nhật (ống gió) và thang máng; mã hệ đứng trước (`CW-DN40`, `SAD 600x300`) hoặc sau (`DN50-HW`, `600x400 RAD`); `DN` là đơn vị, không phải mã hệ."""
    from lpspec import riser_stack as rs
    want = {"CW-DN40": ("DN40", "dn", "CW"), "CW-DN 40": ("DN40", "dn", "CW"), "DN50-HW": ("DN50", "dn", "HW"), "DN65": ("DN65", "dn", ""), "DN 65": ("DN65", "dn", ""),
            "SAD 600x300": ("600x300", "rect", "SAD"), "600X400 RAD": ("600x400", "rect", "RAD"), "Ø90": ("Ø90", "od", ""), "W700xH100": ("W700xH100", "tray", ""),
            "DN100,i=1%": ("DN100", "dn", "")}
    for text, (size, kind, code) in want.items():
        got = rs.read_size(text)
        assert got is not None and (got.text, got.kind, got.code) == (size, kind, code), (text, got)
    for text in ("TRỤC: A1", "LEVEL 5", "12", "Ø9.5/15.9", "ADN50", "TẦNG 14 (LẦU 13)"):
        assert rs.read_size(text) is None, text


def test_truc_dung_step_runs_through_service_cli_rest_and_mcp_and_writes_the_schema():
    """Bước truc-dung chạy trên các tờ xếp loại sơ đồ nguyên lý (cả bản cũ và bản mới), ghi <job>/truc-dung.json đúng lược đồ; đọc lại qua service, REST, MCP; gọi bằng dòng lệnh.
    Tờ không phải sơ đồ không bị mở; tờ in hỏng hay tệp mất chỉ ghi lỗi của tờ đó, các tờ khác vẫn chạy; hồ sơ không có tờ sơ đồ nào thì rỗng kèm lý do, không ném lỗi."""
    import asyncio
    import contextlib
    import io
    from fastapi.testclient import TestClient
    from lpspec import api, cli, mcp_server, service
    with _tmp_out() as root:
        src = root / "nguon"
        for side in ("old", "new"):
            (src / side).mkdir(parents=True)
        old_labels = [(208, 550 - 100 * k, f"CW-{s}") for k, s in enumerate(["DN80", "DN80", "DN65", "DN50", "DN50"])]
        new_labels = old_labels[:3] + [(208, 250, "CW-DN65"), (208, 150, "CW-DN50")] + [(458, 550 - 100 * k, f"SAD {s}") for k, s in enumerate(["800x400", "800x400", "600x300", "600x300", "400x300"])]
        _riser_page(_RISER_LEVELS, [(200, 80, 620)], old_labels)[0].save(src / "old" / "so-do.pdf")
        _riser_page(_RISER_LEVELS, [(200, 80, 620), (450, 80, 620)], new_labels)[0].save(src / "new" / "so-do.pdf")
        sheet = lambda key, kind, **sides: {"key": key, "group": "Cấp thoát nước", "kind": kind, "status": "co_thay_doi", **sides}
        row = lambda rel, **kw: {"rel": rel, "file": rel, "sha256": "0" * 64, **kw}
        job = root / "riser1"
        job.mkdir()
        (job / "job.json").write_text(json.dumps({"old": str(src / "old"), "new": str(src / "new")}), encoding="utf-8")
        pairs = [sheet("P-301-GEN", "so_do_nguyen_ly", old=row("so-do.pdf"), new=row("so-do.pdf")),
                 sheet("P-101-GEN", "mat_bang", old=row("khong-duoc-mo.pdf"), new=row("khong-duoc-mo.pdf")),
                 sheet("P-302-GEN", "so_do_nguyen_ly", old=row("so-do.pdf", plot_error="ban_ve_co_nho"), new=row("khong-co-tep.pdf"))]
        (job / "pairs.json").write_text(json.dumps({"pairs": pairs}), encoding="utf-8")
        assert _code(service.riser_stacks, "riser1") == "not_ready" and "truc-dung" in service.STEPS
        res = service.run_step("riser1", "truc-dung")["result"]
        assert res["file"] == "truc-dung.json" and (res["n_sheets"], res["n_stacks"], res["n_errors"], res["reason"]) == (4, 3, 2, "")
        data = json.loads((job / "truc-dung.json").read_text(encoding="utf-8"))
        assert {"version", "reason", "n_sheets", "n_stacks", "n_spans_unreadable", "n_spans_disputed", "n_errors", "sheets", "stacks"} <= set(data) and data["version"] == 1
        assert {s["key"] for s in data["sheets"]} == {"P-301-GEN", "P-302-GEN"}                                   # tờ mặt bằng không bị mở
        errs = {(s["key"], s["side"]): s["error"] for s in data["sheets"] if s["error"]}
        assert set(errs) == {("P-302-GEN", "old"), ("P-302-GEN", "new")} and "tờ in hỏng" in errs[("P-302-GEN", "old")] and errs[("P-302-GEN", "new")], errs
        assert {"key", "side", "group", "name", "name_on_drawing", "names_on_drawing", "name_disputed", "name_bbox", "system", "flow", "flow_how", "kind", "axis", "levels", "from_level", "to_level",
                "contiguous", "n_spans", "n_readable", "n_unreadable", "n_disputed", "spans", "bands", "page"} <= set(data["stacks"][0])
        assert {"order", "zone", "from_level", "to_level", "size", "kind", "unit", "empty_reason", "bbox", "source_text", "other_sizes", "disputed"} <= set(data["stacks"][0]["spans"][0])
        assert sorted((s["side"], s["system"]) for s in data["stacks"]) == [("new", "CW"), ("new", "SAD"), ("old", "CW")]
        got = service.riser_stacks("riser1", side="new", system="cw")
        assert got["n_stacks"] == 1 and got["stacks"][0]["system"] == "CW" and [s["size"] for s in got["stacks"][0]["spans"]] == ["DN80", "DN80", "DN65", "DN65", "DN50"]
        assert service.riser_stacks("riser1")["n_stacks"] == 3 and service.riser_stacks("riser1", key="P-301-GEN", side="old")["n_stacks"] == 1
        miss = service.riser_stacks("riser1", system="ZZ")
        assert miss["n_stacks"] == 0 and miss["stacks"] == [] and "không trục nào khớp" in miss["reason"]
        assert _code(service.riser_stacks, "riser1", key="khong-co") == "not_found" and _code(service.riser_stacks, "riser1", side="giua") == "bad_request"
        (job / "truc-dung.json").unlink()                                                                         # dòng lệnh: cùng bước, cùng tệp
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            assert cli.main(["--job", "riser1", "truc-dung"]) == 0
            assert cli.main(["--job", "riser1", "truc-dung", "--only", "P-301-GEN"]) == 0
            assert cli.main(["--job", "khong-co-job", "truc-dung"]) == 2
        text = out.getvalue()
        assert '"n_stacks": 3' in text and "(not_found)" in text and json.loads((job / "truc-dung.json").read_text(encoding="utf-8"))["n_sheets"] == 2        # --only: chỉ tờ P-301-GEN
        service.run_step("riser1", "truc-dung")
        web = TestClient(api.app)
        r = web.get("/v1/jobs/riser1/truc-dung", params={"side": "new"})
        assert r.status_code == 200 and r.json()["data"]["n_stacks"] == 2 and web.get("/v1/jobs/riser1/truc-dung", params={"side": "giua"}).status_code == 400
        assert "qltk_riser_stacks" in {t.name for t in asyncio.run(mcp_server.mcp.list_tools())}
        m = mcp_server.qltk_riser_stacks("riser1", system="SAD")
        assert m["ok"] is True and m["data"]["n_stacks"] == 1 and mcp_server.qltk_riser_stacks("riser1", key="khong-co")["error"]["code"] == "not_found"
        none = root / "riser2"                                                                                    # hồ sơ không có tờ sơ đồ nào
        none.mkdir()
        (none / "job.json").write_text(json.dumps({"old": str(src / "old"), "new": str(src / "new")}), encoding="utf-8")
        (none / "pairs.json").write_text(json.dumps({"pairs": [pairs[1]]}), encoding="utf-8")
        res = service.run_step("riser2", "truc-dung")["result"]
        assert res["n_stacks"] == 0 and "sơ đồ nguyên lý" in res["reason"] and (none / "truc-dung.json").is_file()
        empty = service.riser_stacks("riser2")
        assert empty["stacks"] == [] and empty["sheets"] == [] and "sơ đồ nguyên lý" in empty["reason"]


def test_riser_labels_beyond_the_first_and_last_floor_mark_become_foot_and_head_spans():
    """Đầu và chân riser là hai chỗ đắt nhất: nhãn nằm dưới mốc tầng thấp nhất hoặc trên mốc cao nhất vẫn ra dòng riêng (zone below_bottom, above_top), không lẫn vào khoảng tầng
    nào và không vào dải cỡ liên tục."""
    from lpspec import riser_stack as rs
    labels = [(208, 640, "DN100")] + [(208, 550 - 100 * k, s) for k, s in enumerate(["DN80", "DN80", "DN65", "DN50", "DN50"])] + [(208, 60, "DN32")]
    doc, pg = _riser_page(_RISER_LEVELS, [(200, 40, 660)], labels)
    (st,) = rs.read_page(pg)["stacks"]
    assert [(s["zone"], s["from_level"], s["to_level"], s["size"]) for s in st["spans"]] == [
        ("below_bottom", "", "L1", "DN100"), ("between", "L1", "L2", "DN80"), ("between", "L2", "L3", "DN80"), ("between", "L3", "L4", "DN65"),
        ("between", "L4", "L5", "DN50"), ("between", "L5", "L6", "DN50"), ("above_top", "L6", "", "DN32")]
    assert [s["order"] for s in st["spans"]] == list(range(7)) and st["contiguous"] and (st["from_level"], st["to_level"]) == ("L1", "L6")
    assert [(b["from_level"], b["to_level"], b["size"]) for b in st["bands"]] == [("L1", "L3", "DN80"), ("L3", "L4", "DN65"), ("L4", "L6", "DN50")]


def test_xref_package_opens_through_service_rest_mcp_and_command_line_with_error_codes():
    """Gói con xref đi cùng bốn cửa: hồ sơ thiếu, bộ lạ, đường dẫn mạng đều ra lỗi có mã; dựng phải nêu mục; giao mặc định chỉ liệt kê. Không cần AutoCAD."""
    import contextlib
    import io
    import tempfile
    from unittest import mock

    from fastapi.testclient import TestClient

    from lpspec import api, cli, mcp_server, service
    from lpspec.xref.service import XrefMep
    ops = {n for n in vars(service) if n.startswith("xref_") and callable(getattr(service, n))}
    assert ops == set(service.XREF_OPS.values()) and {f"/v1/xref/{k}" for k in service.XREF_OPS} <= {getattr(r, "path", "") for r in api.app.routes}
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "CAD"
        root.mkdir()
        with mock.patch.dict(os.environ, {"LPXREF_PROFILES": str(Path(tmp) / "ho-so"), "LPXREF_WORK": str(Path(tmp) / "lam-viec")}):
            made = Path(service.xref_new_profile("Dự án Đo thử", str(root))["profile"])
            assert made.name == "du-an-do-thu.json" and made.parent == Path(tmp) / "ho-so"
            info = service.xref_info("du-an-do-thu")
            assert info["ok"] and info["sets"]["can-ho"]["items"] == 0 and info["work"].startswith(str(Path(tmp) / "lam-viec"))
            for call, code in ((lambda: service.xref_new_profile("Dự án Đo thử", str(root)), "bad_request"), (lambda: service.xref_info("khong-co"), "bad_request"), (lambda: service.xref_items("du-an-do-thu", "la"), "bad_request"),
                               (lambda: service.xref_build("du-an-do-thu", "can-ho", []), "bad_request"), (lambda: service.xref_info("\\\\may\\x.json"), "bad_request"), (lambda: service.xref_review("du-an-do-thu", "//may/cad"), "bad_request")):
                try:
                    call()
                    raise AssertionError("phải báo lỗi")
                except service.ServiceError as exc:
                    assert exc.code == code and exc.message, (exc.code, exc.message)
            seen = []
            with mock.patch.object(XrefMep, "deliver", lambda self, *a: seen.append(a) or {"ok": True}):
                web = TestClient(api.app, base_url="http://127.0.0.1")
                assert web.post("/v1/xref/giao", json={"profile": "du-an-do-thu", "set_name": "can-ho"}).status_code == 200
                assert mcp_server.qltk_xref_deliver("du-an-do-thu", "can-ho", replace=True)["ok"] and mcp_server.qltk_xref_deliver("du-an-do-thu", "can-ho", confirm=True)["ok"]
            assert [a[-1] for a in seen] == [True, True, False], seen                                       # dry: chỉ confirm=True mới chép
            assert web.post("/v1/xref/dung", json={"profile": "du-an-do-thu", "set_name": "can-ho", "only": []}).status_code == 400
            assert mcp_server.qltk_xref_info("khong-co")["error"]["code"] == "bad_request"
            out = io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
                assert cli.main(["xref", "ho-so", "-p", "du-an-do-thu"]) == 0 and cli.main(["xref", "liet-ke", "-p", "khong-co", "can-ho"]) == 2
            assert "Hồ sơ hợp lệ" in out.getvalue() and "DỪNG" in out.getvalue()


def test_xref_delivery_survives_an_autocad_session_that_hangs():
    """Mở lại tệp đã giao để soát: phiên treo lúc thoát (nhật ký đủ) thì nhận, treo giữa chừng thì mở lại một lần, hai lần đều treo thì báo đúng tệp chứ không văng lỗi."""
    import subprocess
    import tempfile
    from types import SimpleNamespace
    from unittest import mock

    from lpspec.xref import deliver, host
    good = "\nXR 36\nINS 4\nLPX-DONE\n"
    for logs, want, runs in (([good], "", 1), (["", good], "", 2), (["", ""], "không mở được", 2)):
        seen = []

        def run(cmd, stdout, **kw):
            stdout.write(logs[len(seen)].encode("utf-16-le"))
            seen.append(cmd)
            raise subprocess.TimeoutExpired(cmd, kw["timeout"])
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(subprocess, "run", run), mock.patch.object(host, "accoreconsole", lambda: Path("acc.exe")):
            (Path(tmp) / "tam").mkdir()
            got = deliver._open(SimpleNamespace(root=Path(tmp), work=Path(tmp)), Path("a.dwg"), 4)
        assert (got.startswith(want) if want else got == "") and len(seen) == runs, (got, len(seen))


def test_child_skills_have_their_own_name_point_at_real_commands_and_carry_no_project_data():
    """Skill con phải gọi được bằng tên riêng, chỉ nhắc tới lệnh có thật, liên kết không gãy, có trong danh sách đóng gói; hồ sơ dự án thật không nằm trong skill."""
    import argparse
    import re
    from unittest import mock

    from lpspec.xref import cli as xref
    root = Path(__file__).resolve().parents[1]
    found = {}
    with mock.patch.object(argparse.ArgumentParser, "parse_args", lambda self, *a: found.update(next(x for x in self._actions if isinstance(x, argparse._SubParsersAction)).choices)):
        xref._args([])
    kids = [d for d in (root / "skill-con").iterdir() if d.is_dir()]
    assert [d.name for d in kids] == ["lp-xref-mep"]
    for d in kids:
        text = (d / "SKILL.md").read_text(encoding="utf-8")
        assert re.match(rf"---\nname: {d.name}\ndescription: .*xref cad.*\n---\n", text)
        for f in d.rglob("*.md"):
            for link in re.findall(r"\]\(([^)#]+)\)", f.read_text(encoding="utf-8")):
                assert link.startswith("http") or (f.parent / link).exists(), (f.name, link)
        used = set(re.findall(r"`(?:xref )?([a-z]+(?:-[a-z]+)*) -p ", text))
        assert used and used <= set(found), used - set(found)
    assert sorted(p.name for p in (root / "profiles/xref").iterdir()) == ["ho-so-trong.json"]
    assert "skill-con" in (root / "scripts/gan_skill.ps1").read_text(encoding="utf-8-sig") and '"skill-con/**/*"' in (root / "scripts/dong_goi.py").read_text(encoding="utf-8")


if __name__ == "__main__":
    tests = {k: v for k, v in globals().items() if k.startswith("test_") and callable(v)}
    chosen = sys.argv[1:] or sorted(tests)
    failed = 0
    for name in chosen:
        try:
            tests[name]()
            print(f"  ĐẠT   {name}")
        except AssertionError as exc:
            failed += 1
            print(f"  HỎNG  {name}: {exc!r}")
        except Exception as exc:                                        # ca ném lỗi khác: ghi lại rồi chạy tiếp, một ca vỡ không được che mọi ca sau nó
            import traceback
            failed += 1
            where = traceback.extract_tb(exc.__traceback__)[-1]
            print(f"  HỎNG  {name}: {type(exc).__name__}: {exc} (tại {Path(where.filename).name}:{where.lineno})")
    print(f"{len(chosen) - failed}/{len(chosen)} đạt")
    raise SystemExit(1 if failed else 0)
