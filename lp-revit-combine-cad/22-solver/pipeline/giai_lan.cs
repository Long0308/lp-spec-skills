// Chạy bộ chia làn của module 14 (ClashRules.cs, CL-08..CL-12) ngoài Revit: tệp căn đọc từ xref → tim mới từng đoạn {id: [a, b]}.
// can_ho.py tự biên dịch tệp này cùng ClashRules.cs; công thức chỉ có một bản, không chép lại ở đây.
using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using LPOpenBIM.CombineCad.Clash;
using Newtonsoft.Json.Linq;

internal static class GiaiLan
{
    private static int Main(string[] av)
    {
        Console.OutputEncoding = new System.Text.UTF8Encoding(false);
        var d = JObject.Parse(File.ReadAllText(av[0]));
        var ins = av.Length > 1 ? JObject.Parse(av[1]) : new JObject();
        var info = new Dictionary<string, JToken>();
        foreach (var t in d["khoang_ho"]["tuyen"].Where(t => !(bool)t["am_nen"] && t["od_mm"].Type != JTokenType.Null))
            foreach (var s in t["tim"]) info[(string)s["id"]] = t;
        var segs = new List<CadSeg>();
        foreach (var n in d["nodes"].Where(n => (string)n["type"] == "doan_tuyen" && info.ContainsKey((string)n["id"])))
            segs.Add(new CadSeg
            {
                Id = (string)n["id"], Route = (string)n["tuyen"] ?? "", Sys = (string)n["he"], A = Pt(n["a"]), B = Pt(n["b"]),
                OdMm = (double)info[(string)n["id"]]["od_mm"], InsMm = (double)(ins[(string)n["he"]] ?? 0), FlowKnown = (string)n["huong_chay"] == "a_toi_b"
            });
        var cad = new LaneCad(segs, 5);
        var a = new LaneSolveIn { Routes = cad.Routes };
        a.P.IgnoreRiserZ = true;
        int k = 0;
        foreach (var n in d["nodes"].Where(n => (string)n["type"] == "truc_riser"))
            a.Shadows.Add(new Shadow { Key = "truc" + (++k), Sys = (string)n["he"], X = (double)n["xy"][0], Y = (double)n["xy"][1], R = Num(n["co_ky_hieu_mm"], 110) / 2, Z0 = 0, Z1 = 1 });
        foreach (var n in d["nodes"].Where(n => (string)n["type"] == "tuong" && Num(n["dai_mm"], 0) > 400))
        {
            var h = n["hinh"];
            a.Walls.Add(new LaneWall { Name = (string)n["id"], U0 = h.Min(p => (double)p[0]), U1 = h.Max(p => (double)p[0]), V0 = h.Min(p => (double)p[1]), V1 = h.Max(p => (double)p[1]) });
        }
        var o = LaneSolver.Solve(a);
        var e0 = Eval(a, a.Routes); var e1 = Eval(a, o.Routes);
        var tim = new JObject();
        foreach (var s in segs) { double[] p, q; if (cad.Map(s.Id, o, out p, out q)) tim[s.Id] = new JArray(new JArray(p.Take(2)), new JArray(q.Take(2))); }
        Console.Write(new JObject
        {
            ["truoc"] = e0.Violations.Count + e0.ShadowHits.Count, ["sau"] = e1.Violations.Count + e1.ShadowHits.Count, ["chong_truoc"] = e0.Stacked, ["chong_sau"] = e1.Stacked,
            ["ket"] = new JArray(o.Blocked.Select(b => new JObject { ["doan"] = b.Key, ["vuong"] = b.Other, ["can_mm"] = Math.Round(b.NeedMm), ["co_mm"] = double.IsNaN(b.HaveMm) ? null : (JToken)Math.Round(b.HaveMm) })), ["tim"] = tim
        }.ToString(Newtonsoft.Json.Formatting.None));
        return 0;
    }

    private static double[] Pt(JToken t) { return t.Select(x => (double)x).ToArray(); }
    private static double Num(JToken t, double other) { return t == null || t.Type == JTokenType.Null ? other : (double)t; }
    private static LaneEval Eval(LaneSolveIn a, List<LaneRoute> r) { int skipped; return TopLane.Evaluate(r.SelectMany(x => TopLane.ExpandRoute(x, new ClashFrame(), out skipped)).ToList(), a.Shadows, a.P, null); }
}
