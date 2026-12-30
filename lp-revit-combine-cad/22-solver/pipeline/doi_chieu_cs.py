"""So luat.py với chính DrainageRules.cs trên ca ngẫu nhiên. Biên dịch bằng csc như selftest của module, tệp tạm nằm ngoài repo.

    python -X utf8 doi_chieu_cs.py [số ca]
"""
import math
import os
import random
import subprocess
import sys
import tempfile

import luat

CSC = r"C:\Program Files\Microsoft Visual Studio\2022\Community\MSBuild\Current\Bin\Roslyn\csc.exe"
MA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "modules", "drainage", "DrainageRules.cs")
TRINH = r'''
using System; using System.Collections.Generic; using System.Globalization; using System.Linq; using LPOpenBIM.CombineCad.Drainage;
static class P {
  static double[] a; static Vec3 V(int i) { return new Vec3(a[i], a[i+1], a[i+2]); }
  static void W(params double[] v) { Console.WriteLine(string.Join(" ", v.Select(x => x.ToString("R", CultureInfo.InvariantCulture)))); }
  static double B(bool b) { return b ? 1 : 0; }
  static void Main() { string l; while ((l = Console.ReadLine()) != null) { var t = l.Split(' '); a = t.Skip(1).Select(x => double.Parse(x, CultureInfo.InvariantCulture)).ToArray();
    switch (t[0]) {
      case "vent": { var v = DrainageRules.VentElevationFrom(a[0], a[1] > 9e8 ? null : new[] { a[1] }, a[2], 50, 50); W(v.TopZ, v.CenterZ, v.BottomZ); break; }
      case "tran": { var v = DrainageRules.CeilingZone(a[0], a[1], a[2], a[3], 1.0, 50, 80); W(v.ExtraHeightMm, v.FarCenterZ, v.RiserCenterZ, v.RiserBottomZ, v.RequiredHeightMm, B(v.Fits)); break; }
      case "tha": { var v = DrainageRules.LavaboDrop(V(0), V(3), a[6], a[7], a[8], 1.0, new ElbowLegs(a[9], a[10], ""), 4.8); W(v.Bend1.X, v.Bend1.Z, v.Bend2.X, v.Bend2.Y, v.Bend2.Z, v.End.Z, v.VerticalPipeMm, v.HorizontalPipeMm, B(v.Errors.Count == 0)); break; }
      case "co": { var v = DrainageRules.Cleanout(V(0), V(3), new ElbowLegs(a[6], a[7], ""), 4.8); W(v.CapFace.X, v.CapFace.Y, v.CapFace.Z, v.MainPipeLeftMm, B(v.Errors.Count == 0)); break; }
      case "y": { var v = DrainageRules.WyeIsosceles(V(0), V(3), V(6), V(9)); W(v.Ep.X, v.Mhc.X, v.Mhc.Y, v.Mhc.Z, v.DMm, v.ElbowAtEpDeg); break; }
      case "truc": { var v = DrainageRules.RiserTap(a[0], a[1], -1e6, 1e6, V(2), V(5), 200, 30); W(v.LMm, v.P3.Z, v.PerpDistMm); break; }
      case "noivent": { var v = DrainageRules.VentConnectClassify(V(0), V(3), V(6), V(9), 150); W(v.KcMm, v.DropMm, v.Hc.X, v.Hc.Y, v.DrainPt.Z, B(v.Case == "Y2")); break; }
      case "pheu": { var v = DrainageRules.FunnelToFunnel(V(0), new Vec3(a[3], a[4], 0), a[5], a[6], 1.0, new WyeLegs(95, 49, 49, ""), a[7], 75, 75, 4.8); W(v.EntryZ, v.MinEntryZ, v.MaxEntryZ, v.TrapWaterZ, B(v.Errors.Count == 0), B(v.Warnings.Count > 0)); break; }
      case "len": { var v = DrainageRules.VentToRiser(a[0], a[1], -1e6, 1e6, V(2), V(5), a[8], 1200, 50); W(v.HMm, v.TopZ, v.WyeZ); break; }
      case "chan": { var v = DrainageRules.SamplePpElbowLegs(a[0]); if (v == null) W(-1, -1); else W(v.ShortMm, v.LongMm); break; }
    } } } }
'''


def ca(n, r):
    u = r.uniform
    for _ in range(n):
        san, da = u(2800, 3400), r.choice([1e9, u(2300, 3500)])
        yield "vent", (san, da, u(40, 120)), lambda a: [luat.cao_do_thong_hoi(a[0], [] if a[1] > 9e8 else [a[1]], a[2])[k] for k in ("dinh", "tim", "day")]
        yield "tran", (san, san - u(200, 700), u(40, 120), u(0, 9000)), lambda a: [float(luat.khoang_tran(*a)[k]) for k in ("cao_them", "tim_dau_xa", "tim_dau_truc", "day_dau_truc", "can", "lot")]
        g = u(0, 6.28)

        def tha(a):
            v = luat.tha_hai_loi(a[0:3], a[3:5], a[6], a[7], a[8], 1.0, (a[9], a[10]))
            return [v["loi_1"][0], v["loi_1"][2], *v["loi_2"], v["cuoi"][2], v["ong_dung"], v["ong_ngang"], float(not v["loi"])]
        yield "tha", (u(-5e3, 5e3), u(-5e3, 5e3), 3000, math.cos(g), math.sin(g), 0, u(100, 700), u(3, 200), u(15, 900), 17, 65), tha
        x, l = u(-5e3, 5e3), u(60, 3000)

        def co(a):
            v = luat.thong_tac(a[0:3], a[3:6], (a[6], a[7]))
            return [*v["mat_bit"], v["ong_con"], float(not v["loi"])]
        yield "co", (x, 0, 3000, x + l * math.cos(g), l * math.sin(g), 3000 - l / 100, 33, 96), co
        d = u(150, 500)

        def y(a):
            v = luat.y_tam_giac(a[0:3], a[3:6], a[6:9], a[9:12])
            return [v["ep"][0], *v["y"], v["d"], v["goc_co"]]
        yield "y", (0, 0, 3000, 3000, 0, 2970, 1000, d, 2990 + u(0, 6), 1000 + r.choice([0, -800]), d + 800, 3010), y

        def tr(a):
            v = luat.noi_truc(a[0:2], a[2:5], a[5:8])
            return [v["l"], v["p3"][2], v["lech_tam"]]
        yield "truc", (0, u(-40, 40), u(150, 400), 0, 2900, 2000, 0, 2918), tr

        def nv(a):
            v = luat.noi_vent(a[0:3], a[3:6], a[6:9], a[9:12])
            return [v["kc"], v["ha"], *v["hc"][:2], v["te"][2], float(not v["loi"])]
        yield "noivent", (0, 0, 2800, 3000, 0, 2770, u(60, 2900), u(100, 400), 2920 + u(-30, 60), u(0, 3000), 1500, 2950), lambda a, f=nv: f(a[:11] + (a[8],))
        yield "pheu", (0, 0, u(700, 1500), u(40, 2500), 0, 691.7, 1470, r.choice([50, 75])), lambda a: (lambda v: [v["z"], v["thap"], v["cao"], v["nuoc_dong"], float(not v["loi"]), float(not v["loi"] and v["dong_nguoc"])])(luat.pheu_do_pheu(a[0:3], a[3:5], a[5], a[6], 1.0, 95, 49, 49, a[7]))
        yield "len", (0, 0, u(50, 400), u(0, 300), 2900, 3000, 900, 2900, 3300), lambda a: (lambda v: [v["h"], v["dinh"], v["z_y"]])(luat.vent_len_truc(a[0:2], a[2:4], a[8]))
        yield "chan", (r.choice([50, 75, 90, 110, 60]),), lambda a: list(luat.chan_loi(a[0]) or (-1, -1))


def so_sanh(n=60, hat=20261229):
    """Trả (số phép so, danh sách lệch) hoặc (None, lý do) khi không có trình biên dịch."""
    if not os.path.isfile(CSC):
        return None, ["không thấy csc.exe"]
    ds = []
    for ten, a, f in ca(n, random.Random(hat)):
        if ten == "noivent":
            a = a[:11] + (a[8],)
        ds.append((ten, a, f))
    with tempfile.TemporaryDirectory() as t:
        cs, exe = os.path.join(t, "p.cs"), os.path.join(t, "p.exe")
        with open(cs, "w", encoding="utf-8") as fh:
            fh.write(TRINH)
        r = subprocess.run([CSC, "/nologo", "/langversion:latest", "/optimize+", "/nowarn:0649", "/out:" + exe, "/r:System.dll", "/r:System.Core.dll", MA, cs], capture_output=True)
        if r.returncode:
            return None, ["không biên dịch được: " + r.stdout.decode("utf-8", "replace")[:400]]
        r = subprocess.run([exe], input="\n".join("%s %s" % (t, " ".join(repr(float(v)) for v in a)) for t, a, _ in ds).encode(), capture_output=True, timeout=60)
    ra, lech = r.stdout.decode().splitlines(), []
    if len(ra) != len(ds):
        return None, ["chương trình trả %d dòng, cần %d: %s" % (len(ra), len(ds), r.stderr.decode("utf-8", "replace")[:300])]
    for (ten, a, f), dong in zip(ds, ra):
        cs_, py = [float(v) for v in dong.split()], f(tuple(a))
        if len(cs_) != len(py) or any(abs(x - y) > 1e-6 for x, y in zip(cs_, py)):
            lech.append("%s%r: C# %s · python %s" % (ten, tuple(round(v, 2) for v in a), cs_, [round(v, 4) for v in py]))
    return len(ds), lech


if __name__ == "__main__":
    n, lech = so_sanh(int(sys.argv[1]) if len(sys.argv) > 1 else 60)
    print("so %s ca với DrainageRules.cs, lệch %d" % (n, len(lech)))
    for x in lech[:12]:
        print("  ", x)
    sys.exit(0 if n and not lech else 1)
