"""Cổng: kiểm MỌI mục "khối chữ dời chỗ" bằng chữ đọc từ PDF gốc (không dùng lpspec.diff).

    python cong/kiem_khoi_doi.py --job <thư mục job>
Mỗi mục phải: có ở chỗ cũ (bản cũ) · có ở chỗ mới (bản mới) · hết ở chỗ cũ (bản mới) · chưa có ở chỗ mới (bản cũ).
"""
import argparse, json, re, collections, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "core"))
from lpspec import extract
from lpspec.diff import to_new, to_old
ap=argparse.ArgumentParser(); ap.add_argument("--job",required=True); J=Path(ap.parse_args().job)
job=json.loads((J/"job.json").read_text(encoding="utf-8")); P=json.loads((J/"pairs.json").read_text(encoding="utf-8"))["pairs"]
N=lambda s:re.sub(r"\s+"," ",s).strip().upper()
def items(root,r): return [i for i in extract.read_pdf(Path(root)/r["rel"],sha=r["sha256"])["pages"][0]["items"] if i[5]!=extract.SRC_XREF]
def has(its,t,b,tol):
    x,y=(b[0]+b[2])/2,(b[1]+b[3])/2
    return any(N(i[0])==t and abs((i[1]+i[3])/2-x)<=tol and abs((i[2]+i[4])/2-y)<=tol for i in its)
c=collections.Counter(); bad=[]; khai=0; cut=[]
for p in P:
    t=(p.get("diff") or {}).get("text")
    if not t: continue
    khai+=t["n_block_moved"]
    if any(len(t[k])<t["n_"+k] for k in("changed","added","removed")): cut.append(p["key"])
    B=[m for m in t["moved"] if m.get("block")]
    if not B: continue
    o,n=items(job["old"],p["old"]),items(job["new"],p["new"])
    for m in B:
        s=N(m["text"]); a,b=m["old"],m["new"]
        r=(has(o,s,a,1),has(n,s,b,1),not has(n,s,to_new(a,t),4),not has(o,s,to_old(b,t),4))
        c[r]+=1
        if not all(r): bad.append((p["key"],s[:30],r))
print("khai",khai,"| luu & kiem",sum(c.values()),"| dat ca 4",c[(True,)*4],"| khong dat",len(bad)); print(bad[:12]); print("to con bi cat danh sach:",cut)
ok=not bad and khai==sum(c.values())
print("KẾT QUẢ:","CỔNG XANH" if ok else "CỔNG ĐỎ"); raise SystemExit(0 if ok else 1)
