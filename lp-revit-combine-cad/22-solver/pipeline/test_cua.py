# -*- coding: utf-8 -*-
"""Bốn cửa của bộ giải trả cùng một kết quả: CLI, REST, MCP (Rust) và tiện ích .mcpb (Node, có khoá license). Không cần Revit.
   python -X utf8 test_cua.py <lp-revit-combine-cad.exe>"""
import json
import os
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request

DAY = os.path.dirname(os.path.abspath(__file__))
EXE = sys.argv[1] if len(sys.argv) > 1 else os.path.join(DAY, "..", "dist", "bin", "lp-revit-combine-cad.exe")
NODE = os.path.join(DAY, "..", "..", "lpopenbim-mcp", "index.js")
MT = {**os.environ, "LP_SOLVER_DIR": DAY}
DE = {"from": [0, 0], "to": [6000, 0], "width_mm": 50, "pipes": [{"a": [1000, 0], "b": [5000, 0], "od": 50}]}
DUNG = [[0.0, 0.0], [0.0, -100.0], [6000.0, -100.0], [6000.0, 0.0]]
loi = []


def kt(ten, dk, ghi=""):
    print("  %s  %s%s" % ("ĐẠT " if dk else "HỎNG", ten, "" if dk else "  " + str(ghi)[:300]))
    if not dk:
        loi.append(ten)


def cong_trong():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def host_gia(cong, licensed):
    """Thay cho máy chủ trong Revit: chỉ trả license và một danh mục rỗng."""
    s = socket.create_server(("127.0.0.1", cong))

    def chay():
        while True:
            try:
                c, _ = s.accept()
            except OSError:
                return
            with c:
                b = b""
                while not b.strip().endswith(b"}"):
                    m = c.recv(65536)
                    if not m:
                        break
                    b += m
                if not b.strip():
                    continue
                q = json.loads(b)
                r = {"tools": []} if q["method"] == "tools/list" else {"rev": "1"} if q["method"] == "ping" else {"licensed": licensed, "message": "thử"}
                c.sendall((json.dumps({"jsonrpc": "2.0", "id": q["id"], "result": r}) + "\n").encode())
    threading.Thread(target=chay, daemon=True).start()
    return s


def stdio(lenh, tin, mt):
    p = subprocess.Popen(lenh, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=mt)
    ra = {}
    for i, (m, a) in enumerate(tin):
        p.stdin.write((json.dumps({"jsonrpc": "2.0", "id": i, "method": m, "params": a}) + "\n").encode())
        p.stdin.flush()
        d = json.loads(p.stdout.readline())
        while d.get("id") != i:
            d = json.loads(p.stdout.readline())
        ra[i] = d
    p.stdin.close()
    p.wait(20)
    return ra


def main():
    # CLI
    r = subprocess.run([EXE, "call", "solver.route_find", json.dumps(DE)], capture_output=True, env=MT, timeout=60)
    d = json.loads(r.stdout.decode("utf-8"))
    kt("CLI solver.route_find", d.get("diem") == DUNG, d)
    # REST
    c = cong_trong()
    p = subprocess.Popen([EXE, "serve", "--http", str(c)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=MT)
    try:
        for _ in range(50):
            try:
                socket.create_connection(("127.0.0.1", c), 0.2).close()
                break
            except OSError:
                time.sleep(0.1)

        def goi(duong, than=None):
            q = urllib.request.Request("http://127.0.0.1:%d%s" % (c, duong), None if than is None else json.dumps(than).encode(), {"Content-Type": "application/json"})
            try:
                with urllib.request.urlopen(q, timeout=60) as h:
                    return h.status, json.loads(h.read())
            except urllib.error.HTTPError as e:
                return e.code, json.loads(e.read())
        m, d = goi("/v1/solver")
        kt("REST danh mục module 22", m == 200 and d["module_id"] == "22" and len(d["ops"]) == 8, d)
        m, d = goi("/v1/solver/route_find", DE)
        kt("REST route_find", m == 200 and d["diem"] == DUNG, d)
        m, d = goi("/v1/solver/route_find", {"la": 1})
        kt("REST tham số lạ bị từ chối", m >= 400 and d["error"]["code"] == "bad_argument", (m, d))
        m, d = goi("/v1/solver/khong_co", {})
        kt("REST thao tác lạ bị từ chối", m >= 400 and d["error"]["code"] == "unknown_op", (m, d))
        m, d = goi("/mcp", {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "solver_route_find", "arguments": DE}})
        kt("MCP qua HTTP", d["result"]["structuredContent"]["diem"] == DUNG, d)
    finally:
        p.kill()
    # tiện ích Node: có license, không license, Revit tắt
    for ten, lic in (("có license", True), ("license hết hạn", False), ("Revit tắt", None)):
        c = cong_trong()
        h = host_gia(c, lic) if lic is not None else None
        r = stdio(["node", NODE], [("tools/list", {}), ("tools/call", {"name": "lp_solver_route_find", "arguments": DE})], {**MT, "LPOPENBIM_MCP_PORT": str(c)})
        ds = [x["name"] for x in r[0]["result"]["tools"]]
        kq = r[1]["result"]
        if lic:
            kt("tiện ích, %s: thấy 7 lệnh lp_solver_ và chạy được" % ten, sum(x.startswith("lp_solver_") for x in ds) == 7 and not kq["isError"] and json.loads(kq["content"][0]["text"])["diem"] == DUNG, (ds, kq))
        else:
            kt("tiện ích, %s: từ chối" % ten, kq["isError"] and "diem" not in kq["content"][0]["text"], kq)
        if h:
            h.close()
    print("%s · %d hỏng" % ("XANH" if not loi else "ĐỎ", len(loi)))
    return 1 if loi else 0


if __name__ == "__main__":
    sys.exit(main())
