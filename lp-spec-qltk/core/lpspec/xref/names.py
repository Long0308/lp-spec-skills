# -*- coding: utf-8 -*-
"""Tên trùng mà nội dung khác nhau giữa các bản nguồn (khối, lớp, kiểu chữ, kiểu kích thước, kiểu nét).

AutoCAD giữ định nghĩa vào trước và lặng lẽ bỏ định nghĩa vào sau, nên hai nguồn có khối `gv` khác nhau thì một bên sẽ hiện sai hình.
Cách xử lý: so chữ ký nội dung của mọi tên THẬT SỰ được dùng; khác nhau thì đổi tên thành <tên>-<khoá nguồn> trước khi ghép.
Lớp chỉ đổi ở phía ít nguồn dùng hơn để giữ tên lớp gốc nhiều nhất có thể. Kiểu chữ `Standard` luôn được nhân bản.
"""
from __future__ import annotations

import collections

TABLES = ("blk", "sty", "dim", "lt", "lay")
KEEP = {"blk": set(), "sty": {"standard"}, "dim": {"standard"}, "lt": {"bylayer", "byblock", "continuous"}, "lay": {"0", "defpoints"}}


def used(cat: dict, handles) -> dict:
    """{bảng: {tên}} mà các đối tượng đã chọn dùng tới, kể cả bên trong khối lồng và khối cha của khối động."""
    H = set(handles)
    U = {t: set() for t in TABLES}

    def block(n):
        if not n or n in U["blk"] or n not in cat["blk"]:
            return
        b = cat["blk"][n]
        U["blk"].add(n)
        for t in ("lay", "sty", "dim", "lt"):
            U[t].update(b[t])
        for q in b["sub"]:
            block(q)
        block(b.get("parent"))

    for e in cat["e"]:
        if e["h"] in H:
            U["lay"].add(e["l"])
            U["lay"].update(e.get("al", ()))
            U["sty"].update(e.get("sty", ()))
            if "lt" in e:
                U["lt"].add(e["lt"])
            if "dim" in e:
                U["dim"].add(e["dim"])
            block(e["n"])
            block(e.get("g"))
    low = {x.lower(): x for x in cat["lay"]}
    U["lt"].update(cat["lay"][low[x.lower()]][5] for x in U["lay"] if x.lower() in low)
    return U


def _sig(cat: dict, t: str, n: str):
    if t == "blk":
        return cat["blk"][n]["sig"] if n in cat["blk"] else None
    T = cat.setdefault("_low", {}).setdefault(t, {k.lower(): v for k, v in cat[t].items()})
    v = T.get(n.lower())
    return None if v is None else str(v[:5] if t == "lay" else v[:4] if t == "sty" else v)


def plan(cats: dict, uses: list, frame: dict | None = None) -> dict:
    """uses = [{khoá nguồn: used(...)}] cho từng mục (các nguồn gặp nhau trong một tệp). -> {khoá: {bảng: {tên cũ: tên mới}}}"""
    R = {k: {t: {} for t in TABLES} for u in uses for k in u}
    for u in uses:
        for t in TABLES:
            G = collections.defaultdict(lambda: collections.defaultdict(list))
            for k, x in u.items():
                for n in x[t]:
                    if n.startswith("*") or "|" in n or n.lower() in KEEP[t]:
                        continue
                    s = _sig(cats[k], t, n)
                    if s is not None:
                        G[n.lower()][s].append((k, n))
            if frame is not None and t != "lay":     # tên có sẵn trong bản khung cũng tính là một nguồn
                for n in G:
                    s = _sig(frame, t, n) if t != "blk" else None
                    if s is not None:
                        G[n][s].append((None, n))
            for n, g in G.items():
                if len(g) < 2:
                    continue
                best = max(g, key=lambda s: len(g[s])) if t == "lay" else None
                for s, who in g.items():
                    if s != best:
                        for k, m in who:
                            if k is not None:
                                R[k][t][m] = f"{m}-{k}"
    return R


def renamed(R: dict, key: str, table: str, name: str) -> str:
    """Tên sau khi ghép của một tên trong nguồn `key` (AutoCAD không phân biệt hoa thường)."""
    m = R.get(key, {}).get(table, {})
    if name in m:
        return m[name]
    low = name.lower()
    return next((v for k, v in m.items() if k.lower() == low), name)


def commands(cat: dict, key: str, R: dict, U: dict, alias: dict) -> list:
    """Dòng lệnh đổi tên chạy trên bản sao của nguồn, trước khi cắt mảnh."""
    from .cad import cmd, lit
    L = []
    for a, b in alias.items():                   # phông thiếu trên máy, thay bằng phông tương đương
        L.append(f'(setq b (tblnext "STYLE" T)) (while b (if (= {lit(a.lower())} (strcase (cdr (assoc 3 b)) T)) (progn (setq x (entget (tblobjname "STYLE" (cdr (assoc 2 b))))) (entmod (subst (cons 3 {lit(b)}) (assoc 3 x) x)))) (setq b (tblnext "STYLE")))')
    if any(s.lower() == "standard" for s in U["sty"]):
        n = lit(f"Standard-{key}")
        L += ['(setq st (entget (tblobjname "STYLE" "Standard") (list "ACAD")))',
              f'(entmake (append (list (cons 0 "STYLE") (cons 100 "AcDbSymbolTableRecord") (cons 100 "AcDbTextStyleTableRecord") (cons 2 {n}) (cons 70 0) (assoc 40 st) (assoc 41 st) (assoc 50 st) (assoc 71 st) (assoc 42 st) (assoc 3 st) (assoc 4 st)) (if (assoc -3 st) (list (assoc -3 st)))))',
              f'(setq SO (tblobjname "STYLE" "Standard") SN2 (tblobjname "STYLE" {n}))',
              # MULTILEADER và MLEADERSTYLE giữ kiểu chữ bằng tham chiếu, không bằng tên (mã 7): thay đúng tham chiếu tới Standard
              "(defun rl (g) (if (vl-some '(lambda (x) (and (= (type (cdr x)) 'ENAME) (/= (car x) 330) (eq (cdr x) SO))) g) (if (entmod (mapcar '(lambda (x) (if (and (= (type (cdr x)) 'ENAME) (/= (car x) 330) (eq (cdr x) SO)) (cons (car x) SN2) x)) g)) (setq NS (1+ NS)) (setq NF (1+ NF)))))",
              f'(defun rs (e / g) (setq g (entget e)) (if (= "MULTILEADER" (cdr (assoc 0 g))) (rl g)) (if (and (member (cdr (assoc 0 g)) (list "TEXT" "MTEXT" "ATTRIB" "ATTDEF")) (= (strcase (cdr (assoc 7 g))) "STANDARD")) (if (entmod (subst (cons 7 {n}) (assoc 7 g) g)) (setq NS (1+ NS)) (setq NF (1+ NF)))))',
              '(setq NS 0 NF 0)', '(foreach x (dictsearch (namedobjdict) "ACAD_MLEADERSTYLE") (if (member (car x) (list 350 360)) (rl (entget (cdr x)))))', '(setq e (entnext)) (while e (rs e) (setq e (entnext e)))',
              '(setq b (tblnext "BLOCK" T)) (while b (if (not (or (= 4 (logand 4 (cdr (assoc 70 b)))) (= "*PAPER" (strcase (substr (cdr (assoc 2 b)) 1 6))))) (progn (setq e (cdr (assoc -2 b))) (while e (rs e) (setq e (entnext e))))) (setq b (tblnext "BLOCK")))',
              '(princ (strcat "\\nRESTYLE " (itoa NS) " fail " (itoa NF)))']
    for t, code in (("dim", "_D"), ("lt", "_LT"), ("blk", "_B"), ("sty", "_S"), ("lay", "_LA")):
        L += [cmd("_.-RENAME", code, a, b) for a, b in sorted(R.get(key, {}).get(t, {}).items())]
    return L
