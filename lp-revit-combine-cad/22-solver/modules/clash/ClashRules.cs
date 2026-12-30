using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;

namespace LPOpenBIM.CombineCad.Clash
{
    // ═══════════════════════════════════════════════════════════════════════════════════════
    //  ClashRules — TOÁN THUẦN của module 14.Clash (không Revit, không Newtonsoft). Mọi số là mm, trục Z hướng lên.
    //
    //  Luật phải thành mã (mỗi luật có ID; nguồn ghi ở ClashOpsTable.Rules):
    //   CL-01  thứ tự nhường giữa các hệ              → Classify, Yielder
    //   CL-02  vật cản gần nhau gộp một bao, một lần đổi → MergeGapMm, BuildGroups
    //   CL-03  tối đa một cặp đổi cao độ / một bước     → Plan (MaxPairs, TryShift), Profile
    //   CL-04  giữ XY, đổi Z; hết Z mới nêu dời ngang   → Plan (Lateral chỉ khi blocked), LateralOptions
    //   CL-05  giới hạn trên đáy dầm/sàn − 50, dưới mặt trên trần + 50, tính cả bảo ôn → ReqOf, Outer
    //   CL-06  ống tự chảy không bị né nâng-hạ          → Plan (gravity_no_bump), Profile (gravity_bump)
    //   CL-11  tự chia làn mép–mép trên mặt TOP          → LaneSolver.Solve
    //
    //  Tách khỏi Revit để biên dịch bằng csc + System.dll và chạy selftest offline (selftest\run_selftest.ps1, có phá thử).
    //  Phần cần Revit nằm ở ClashApi.cs; các hàm ở đây nhận số đã đo.
    // ═══════════════════════════════════════════════════════════════════════════════════════

    public static class ClashKinds
    {
        // Loại phần tử MEP
        public const string Pipe = "pipe", Duct = "duct", Tray = "tray", Equipment = "equipment";
        // Loại vật cản
        public const string Slab = "slab", Beam = "beam", Ceiling = "ceiling", Mep = "mep", Other = "other";
    }

    public static class ClashClasses
    {
        public const string GravityDrain = "gravity_drain", Vent = "vent", Fcu = "fcu", Equipment = "equipment", DuctLarge = "duct_large",
            Chw = "chw", DuctSmall = "duct_small", Fire = "fire", WaterSupply = "water_supply", PipeOther = "pipe_other", CableTray = "cable_tray";
    }

    /// <summary>Hệ của một phần tử sau khi phân loại. Rank 1 = giữ nguyên nhất; số lớn hơn = nhường.</summary>
    public sealed class SysInfo
    {
        public string Class;
        public int Rank;
        /// <summary>Không bao giờ là bên nhường (thoát nước, thông hơi, thiết bị).</summary>
        public bool Fixed;
        /// <summary>Tự chảy (WP, SP, nước ngưng): không né bằng nâng rồi hạ (CL-06).</summary>
        public bool Gravity;
        /// <summary>abbrev · keyword · size · kind · default. "default" nghĩa là đoán, người gọi phải xác nhận.</summary>
        public string Source;
    }

    public sealed class SysIn
    {
        public string Kind;                       // ClashKinds.Pipe | Duct | Tray | Equipment
        public string Abbrev, SystemName, TypeName, FamilyName;
        public double SizeMm;                     // ống gió: cạnh lớn nhất; ống nước: đường kính danh định
    }

    public sealed class PartyIn
    {
        public long Id;
        public SysInfo Sys;
        public double SizeMm;
        public bool Movable;                      // dựng được bằng MepRerouteService (ống, ống gió, máng cáp có đường tim thẳng)
        public bool IsStructure;                  // sàn, dầm, trần: không bao giờ nhường
    }

    public sealed class YieldVerdict
    {
        /// <summary>a | b | none</summary>
        public string Mover;
        public string Reason, TieBreak;
    }

    public sealed class ClashParams
    {
        public double AngleDeg = ClashRules.DefaultAngleDeg;
        public double MaxAngleDeg = ClashRules.DefaultMaxAngleDeg;
        public double MinStraightBaseMm = ClashRules.DefaultMinStraightMm;
        public double SideMarginMm = ClashRules.DefaultSideMarginMm;
        public double StructGapMm = ClashRules.StructGapMm;
        public double LargeDuctMm = ClashRules.DefaultLargeDuctMm;
        public int MaxPairs = ClashRules.DefaultMaxPairs;
        /// <summary>false khi tuyến đã dùng hết ngân sách đổi cao độ của CL-03 (đã có cặp hoặc bước): không được thử chuyển cả đoạn nữa.</summary>
        public bool AllowShift = true;
        public double FlatTolDeg = ClashRules.DefaultFlatTolDeg;
        public double LevelReturnTolMm = ClashRules.DefaultLevelReturnTolMm;
        /// <summary>auto | up | down</summary>
        public string Direction = "auto";
        /// <summary>end | start: phía giữ nguyên cao độ cũ khi chuyển cả đoạn còn lại (CL-03).</summary>
        public string ShiftFrom = "end";
        /// <summary>CL-13: true = xét cả số tuyến ở chỗ giao (bên ít tuyến nhường, một cầu qua cả cụm). false = chỉ hạng CL-01 rồi cỡ nhỏ nhường cỡ lớn.</summary>
        public bool CountRule = true;
        /// <summary>CL-13: bên ít tuyến chỉ nhường khi tổng số lần đổi cao độ ít hơn bên kia ít nhất số này (mỗi cầu là hai lần, nên 2 = ít hơn ít nhất một tuyến).</summary>
        public int CountMarginChanges = ClashRules.DefaultCountMarginChanges;
        public ClashParams Clone() { return (ClashParams)MemberwiseClone(); }
    }

    /// <summary>Đoạn thẳng tim + kích thước phủ bì (đã gồm bảo ôn), mm.</summary>
    public struct Seg
    {
        public double X0, Y0, Z0, X1, Y1, Z1, W, H;
        public Seg(double x0, double y0, double z0, double x1, double y1, double z1, double w, double h) { X0 = x0; Y0 = y0; Z0 = z0; X1 = x1; Y1 = y1; Z1 = z1; W = w; H = h; }
        public double Length { get { return Math.Sqrt((X1 - X0) * (X1 - X0) + (Y1 - Y0) * (Y1 - Y0) + (Z1 - Z0) * (Z1 - Z0)); } }
    }

    public sealed class PairMeasure
    {
        /// <summary>touch (giao nhau) | vertical (chồng lên nhau trên mặt bằng) | side (cạnh nhau cùng cao độ) | diagonal</summary>
        public string Mode;
        public double Gap, SideGap, VertGap;
        public bool AIsUpper;
    }

    public sealed class PairJudge
    {
        public bool Violation;
        public double Required, Short;
    }

    /// <summary>Một vật cản chiếu lên tuyến: S là toạ độ dọc tim (mm từ đầu đoạn), Z là cao độ phủ bì.</summary>
    public sealed class Obs
    {
        public string Id, Name, Kind = ClashKinds.Mep;
        /// <summary>both | over | under. Null ⇒ theo Kind (sàn, dầm: chỉ đi dưới; trần: chỉ đi trên).</summary>
        public string Pass;
        public double S0, S1, ZBot, ZTop;
        /// <summary>Khe yêu cầu theo bảng cặp loại (đã tính trên kích thước phủ bì). Sàn, dầm, trần: luật CL-05 quyết, bỏ qua số này.</summary>
        public double Req;
        public double LatMin = double.NaN, LatMax = double.NaN;
        public double SideReq = ClashRules.DefaultSideReqMm;
    }

    public sealed class RunIn
    {
        public string Name;
        public double Length, Z0, W, H;
        public SysInfo Sys;
        public List<Obs> Obstacles = new List<Obs>();
    }

    /// <summary>Một cầu (bump) hoặc một bước chuyển cao độ (step).</summary>
    public sealed class Grp
    {
        public string Kind = "bridge";            // bridge | step
        public double A, B;                       // đoạn nằm ở cao độ mới
        public double Level, Dz, RunMm, AngleDeg;
        public string Dir;
        public double FootA, FootB;               // gồm cả hai đoạn xiên
        public List<Obs> Members = new List<Obs>();
    }

    public sealed class AltInfo
    {
        public string Kind, Dir, Why;
        public bool Feasible;
        public int Groups;
        public double TotalDz = double.NaN;
    }

    public sealed class LateralInfo
    {
        public double RightMm = double.NaN, LeftMm = double.NaN, RecommendedMm = double.NaN;
        public string Recommended, Note;
    }

    public sealed class PlanOut
    {
        /// <summary>clear | ok | blocked</summary>
        public string Status = "ok";
        /// <summary>none | bump | bumps | shift_rest</summary>
        public string Kind = "none";
        public string Code, Message, Dir;
        public List<Grp> Groups = new List<Grp>();
        public int Pairs, Changes;
        public List<AltInfo> Alts = new List<AltInfo>();
        public LateralInfo Lateral;
        public double LateralMm;                  // CL-04: luôn 0 khi có phương án đổi Z
        public double MergeGapMm = double.NaN;    // số tính ra cho cặp nhóm gần nhau nhất
        public List<Obs> Hits = new List<Obs>();
    }

    public sealed class ProfPiece
    {
        public long Id;
        public double HLen, Z0, Z1;               // chiều dài ngang, cao độ tim hai đầu theo chiều đi
        public double Dz { get { return Z1 - Z0; } }
    }

    public sealed class ProfTrans
    {
        public string Dir;                        // up | down
        public double Dz, S0, S1;
        public List<long> Ids = new List<long>();
    }

    public sealed class ProfBump
    {
        public string Shape;                      // hump (lên rồi xuống: vai bò) | sag (xuống rồi lên)
        public double HeightMm, S0, S1, SpanMm;
        public int Changes;
    }

    public sealed class ProfIssue { public string Code, Rule, Message; }

    /// <summary>Một dòng của bảng phân loại hệ theo hạng (CL-01), dùng cho thao tác rules.</summary>
    public sealed class ClassRow
    {
        public int Rank;
        public string Class, Note;
        public bool Fixed, Gravity;
        public string[] Abbrevs, AbbrevPrefixes, Words;
    }

    public sealed class ProfOut
    {
        public List<ProfTrans> Transitions = new List<ProfTrans>();
        public List<ProfBump> Bumps = new List<ProfBump>();
        public int Steps, Changes, Pairs;
        public List<ProfIssue> Issues = new List<ProfIssue>();
        public bool Ok { get { return Issues.Count == 0; } }
    }

    public static class ClashRules
    {
        // ── Hằng và mặc định (mm). Nguồn từng số ở ClashOpsTable.Rules / TICH-HOP.md ─────────────────
        /// <summary>CL-05: khe tới đáy dầm, đáy sàn, mặt trên trần. Khớp MepClearanceRules.BeamClearanceMm = 50.</summary>
        public const double StructGapMm = 50;
        public const double DefaultAngleDeg = 45;                 // MepRerouteService: CutMode.Diagonal45 mặc định
        public const double DefaultMaxAngleDeg = 60;              // ĐOÁN: service tự dốc hơn 45° khi thiếu chỗ nhưng không chặn góc
        public const double DefaultMinStraightMm = 150;           // MepRerouteService: minEdge = max(150, cỡ ống)
        public const double DefaultSideMarginMm = 50;             // ĐOÁN: lề cầu mỗi bên ngoài mép vật cản
        public const double DefaultLargeDuctMm = 400;             // MepClearanceRule.cs:158 "Ống gió chính ≥ 400"
        public const int DefaultMaxPairs = 1;                     // CL-03
        public const double DefaultFlatTolDeg = 10;               // đoạn dốc hơn góc này mới tính là một lần đổi cao độ (ống tự chảy 1–2 % chỉ ~1°)
        public const double DefaultLevelReturnTolMm = 10;
        public const double DefaultSideReqMm = 50;                // MepClearanceRules.SideGapNoInsulMm
        private const double Eps = 0.01;

        // Hạng nhường (CL-01). Hạng nhỏ giữ nguyên, hạng lớn nhường.
        public const int RankFixed = 1, RankFcuLargeDuct = 2, RankChw = 3, RankSmallDuct = 4, RankFire = 5, RankWaterSupply = 6, RankOther = 7;

        private static readonly string[] GravityAbbrevs = { "WP", "SP", "CD", "CDP", "KP", "RW", "RP", "RWP", "WW", "SW", "GI" };
        private static readonly string[] VentAbbrevs = { "VP" };
        private static readonly string[] ChwAbbrevPrefixes = { "CHW", "CHS", "CHR", "CWS", "CWR", "HWS", "HWR" };
        private static readonly string[] FireAbbrevs = { "FP", "FS", "SPK", "SPR", "FHC", "FH", "PCCC" };
        private static readonly string[] WaterAbbrevs = { "PPR", "DCW", "DHW", "DW" };
        private static readonly string[] GravityWords = { "drain", "sewer", "waste", "sanit", "thoát", "thoat", "condensate", "ngưng", "ngung" };
        private static readonly string[] VentWords = { "vent", "thông hơi", "thong hoi" };
        private static readonly string[] ChwWords = { "chill", "chw", "nước lạnh", "nuoc lanh", "condenser", "giải nhiệt", "giai nhiet", "nước nóng", "nuoc nong" };
        private static readonly string[] FireWords = { "fire", "sprinkler", "pccc", "chữa cháy", "chua chay" };
        private static readonly string[] WaterWords = { "ppr", "cấp nước", "cap nuoc", "domestic", "water supply" };
        private static readonly string[] SmokeWords = { "smoke", "khói", "khoi" };
        private static readonly string[] FcuWords = { "fcu", "fan coil", "fancoil", "dàn lạnh", "dan lanh" };

        public static string F(double v) { return Math.Round(v, 1).ToString("0.#", CultureInfo.InvariantCulture); }
        private static bool Has(string text, string[] words) { foreach (var w in words) if (text.IndexOf(w, StringComparison.OrdinalIgnoreCase) >= 0) return true; return false; }
        private static bool In(string a, string[] list) { foreach (var x in list) if (string.Equals(a, x, StringComparison.Ordinal)) return true; return false; }
        private static bool StartsAny(string a, string[] list) { foreach (var x in list) if (a.StartsWith(x, StringComparison.Ordinal)) return true; return false; }

        /// <summary>CL-05: kích thước phủ bì = ống trần cộng bảo ôn hai phía.</summary>
        public static double Outer(double bareMm, double insulationMm) { return bareMm + 2 * insulationMm; }

        // ═══ CL-01 · phân loại hệ ═══════════════════════════════════════════════════════════════
        public static SysInfo Classify(SysIn s, ClashParams p)
        {
            p = p ?? new ClashParams();
            string ab = (s.Abbrev ?? "").Trim().ToUpperInvariant();
            string text = ((s.SystemName ?? "") + " " + (s.TypeName ?? "") + " " + (s.FamilyName ?? "")).ToLowerInvariant();

            if (s.Kind == ClashKinds.Equipment)
            {
                bool fcu = Has(text, FcuWords);
                return new SysInfo { Class = fcu ? ClashClasses.Fcu : ClashClasses.Equipment, Rank = RankFcuLargeDuct, Fixed = true, Source = fcu ? "keyword" : "kind" };
            }
            if (s.Kind == ClashKinds.Tray) return new SysInfo { Class = ClashClasses.CableTray, Rank = RankOther, Source = "kind" };
            if (s.Kind == ClashKinds.Duct)
            {
                bool smoke = Has(text, SmokeWords);
                bool large = smoke || s.SizeMm >= p.LargeDuctMm;
                return new SysInfo { Class = large ? ClashClasses.DuctLarge : ClashClasses.DuctSmall, Rank = large ? RankFcuLargeDuct : RankSmallDuct, Source = smoke ? "keyword" : "size" };
            }

            // Ống nước: viết tắt trước, từ khoá sau.
            if (In(ab, GravityAbbrevs)) return Gravity("abbrev");
            if (In(ab, VentAbbrevs)) return Vent("abbrev");
            if (StartsAny(ab, ChwAbbrevPrefixes)) return Chw("abbrev");
            if (In(ab, FireAbbrevs)) return Fire("abbrev");
            if (In(ab, WaterAbbrevs)) return Water("abbrev");
            if (Has(text, GravityWords)) return Gravity("keyword");
            if (Has(text, VentWords)) return Vent("keyword");
            if (Has(text, ChwWords)) return Chw("keyword");
            if (Has(text, FireWords)) return Fire("keyword");
            if (Has(text, WaterWords)) return Water("keyword");
            return new SysInfo { Class = ClashClasses.PipeOther, Rank = RankWaterSupply, Source = "default" };
        }

        private static SysInfo Gravity(string src) { return new SysInfo { Class = ClashClasses.GravityDrain, Rank = RankFixed, Fixed = true, Gravity = true, Source = src }; }
        private static SysInfo Vent(string src) { return new SysInfo { Class = ClashClasses.Vent, Rank = RankFixed, Fixed = true, Source = src }; }
        private static SysInfo Chw(string src) { return new SysInfo { Class = ClashClasses.Chw, Rank = RankChw, Source = src }; }
        private static SysInfo Fire(string src) { return new SysInfo { Class = ClashClasses.Fire, Rank = RankFire, Source = src }; }
        private static SysInfo Water(string src) { return new SysInfo { Class = ClashClasses.WaterSupply, Rank = RankWaterSupply, Source = src }; }

        /// <summary>Bên nào phải nhường khi hai phần tử chạm nhau. Bên có hạng lớn hơn nhường; hạng bằng nhau thì cỡ nhỏ hơn nhường (như MepRerouteService.GeneratePlans).</summary>
        public static YieldVerdict Yielder(PartyIn a, PartyIn b)
        {
            if (a.IsStructure && b.IsStructure) return new YieldVerdict { Mover = "none", Reason = "both_structure" };
            if (a.IsStructure) return CanYield(b) ? new YieldVerdict { Mover = "b", Reason = "structure_fixed" } : new YieldVerdict { Mover = "none", Reason = "structure_vs_fixed" };
            if (b.IsStructure) return CanYield(a) ? new YieldVerdict { Mover = "a", Reason = "structure_fixed" } : new YieldVerdict { Mover = "none", Reason = "structure_vs_fixed" };

            bool am = CanYield(a), bm = CanYield(b);
            if (!am && !bm) return new YieldVerdict { Mover = "none", Reason = "no_mover" };
            if (am != bm) return new YieldVerdict { Mover = am ? "a" : "b", Reason = "only_movable" };
            int ra = a.Sys.Rank, rb = b.Sys.Rank;
            if (ra != rb) return new YieldVerdict { Mover = ra > rb ? "a" : "b", Reason = "rank" };
            if (Math.Abs(a.SizeMm - b.SizeMm) > Eps) return new YieldVerdict { Mover = a.SizeMm < b.SizeMm ? "a" : "b", Reason = "rank_equal", TieBreak = "size" };
            return new YieldVerdict { Mover = a.Id > b.Id ? "a" : "b", Reason = "rank_equal", TieBreak = "id" };
        }

        /// <summary>CL-01 và CL-06: bên Fixed hoặc tự chảy không bao giờ là bên nhường.</summary>
        public static bool CanYield(PartyIn p) { return !p.IsStructure && p.Movable && p.Sys != null && !p.Sys.Fixed && !p.Sys.Gravity; }

        // ═══ Hình học đôi một: khe đo được ══════════════════════════════════════════════════════
        private static double Dist3(double ax, double ay, double az, double bx, double by, double bz) { return Math.Sqrt((ax - bx) * (ax - bx) + (ay - by) * (ay - by) + (az - bz) * (az - bz)); }

        private static void Nearest(Seg s, double px, double py, double pz, out double qx, out double qy, out double qz)
        {
            double dx = s.X1 - s.X0, dy = s.Y1 - s.Y0, dz = s.Z1 - s.Z0, l2 = dx * dx + dy * dy + dz * dz;
            double u = l2 < 1e-9 ? 0 : ((px - s.X0) * dx + (py - s.Y0) * dy + (pz - s.Z0) * dz) / l2;
            u = Math.Max(0, Math.Min(1, u));
            qx = s.X0 + u * dx; qy = s.Y0 + u * dy; qz = s.Z0 + u * dz;
        }

        private static PairMeasure Eval(Seg a, double ax, double ay, double az, Seg b, double bx, double by, double bz)
        {
            double dxy = Math.Sqrt((ax - bx) * (ax - bx) + (ay - by) * (ay - by)), dz = Math.Abs(az - bz);
            double side = dxy - (a.W + b.W) / 2, vert = dz - (a.H + b.H) / 2;
            var m = new PairMeasure { SideGap = side, VertGap = vert, AIsUpper = az >= bz };
            if (side < 0 && vert < 0) { m.Mode = "touch"; m.Gap = Math.Max(side, vert); }
            else if (side < 0) { m.Mode = "vertical"; m.Gap = vert; }
            else if (vert < 0) { m.Mode = "side"; m.Gap = side; }
            else { m.Mode = "diagonal"; m.Gap = Math.Sqrt(side * side + vert * vert); }
            return m;
        }

        /// <summary>
        /// Khe nhỏ nhất giữa hai phủ bì. Lấy mẫu dọc cả hai đoạn, ghép mỗi mẫu với điểm gần nhất (3D) của đoạn kia.
        /// Chồng lên nhau trên mặt bằng ⇒ khe đứng; cùng cao độ ⇒ khe ngang; cả hai âm ⇒ giao nhau (touch, Gap âm = độ lún).
        /// </summary>
        public static PairMeasure Measure(Seg a, Seg b)
        {
            PairMeasure best = null;
            for (int pass = 0; pass < 2; pass++)
            {
                Seg s = pass == 0 ? a : b, o = pass == 0 ? b : a;
                int n = (int)Math.Max(8, Math.Min(300, Math.Ceiling(s.Length / 50)));
                for (int i = 0; i <= n; i++)
                {
                    double t = (double)i / n, px = s.X0 + t * (s.X1 - s.X0), py = s.Y0 + t * (s.Y1 - s.Y0), pz = s.Z0 + t * (s.Z1 - s.Z0), qx, qy, qz;
                    Nearest(o, px, py, pz, out qx, out qy, out qz);
                    var m = pass == 0 ? Eval(a, px, py, pz, b, qx, qy, qz) : Eval(a, qx, qy, qz, b, px, py, pz);
                    // Hoà thì ưu tiên chế độ nói rõ khe đứng hoặc ngang hơn chế độ chéo (biên side = 0 cho cùng số với khe đứng).
                    if (best == null || m.Gap < best.Gap - 1e-6 || (Math.Abs(m.Gap - best.Gap) <= 1e-6 && best.Mode == "diagonal" && m.Mode != "diagonal")) best = m;
                }
            }
            return best;
        }

        /// <summary>Như Measure nhưng vật kia là hộp bao song song trục (thiết bị như FCU): lấy mẫu dọc đoạn thẳng, so với hộp.</summary>
        public static PairMeasure MeasureBox(Seg a, double minX, double minY, double minZ, double maxX, double maxY, double maxZ)
        {
            PairMeasure best = null; int n = (int)Math.Max(8, Math.Min(300, Math.Ceiling(a.Length / 50)));
            for (int i = 0; i <= n; i++)
            {
                double t = (double)i / n, px = a.X0 + t * (a.X1 - a.X0), py = a.Y0 + t * (a.Y1 - a.Y0), pz = a.Z0 + t * (a.Z1 - a.Z0);
                double dx = Math.Max(0, Math.Max(minX - px, px - maxX)), dy = Math.Max(0, Math.Max(minY - py, py - maxY)), dz = Math.Max(0, Math.Max(minZ - pz, pz - maxZ));
                double side = Math.Sqrt(dx * dx + dy * dy) - a.W / 2, vert = dz - a.H / 2;
                var m = new PairMeasure { SideGap = side, VertGap = vert, AIsUpper = pz >= (minZ + maxZ) / 2 };
                if (side < 0 && vert < 0) { m.Mode = "touch"; m.Gap = Math.Max(side, vert); }
                else if (side < 0) { m.Mode = "vertical"; m.Gap = vert; }
                else if (vert < 0) { m.Mode = "side"; m.Gap = side; }
                else { m.Mode = "diagonal"; m.Gap = Math.Sqrt(side * side + vert * vert); }
                if (best == null || m.Gap < best.Gap - 1e-6 || (Math.Abs(m.Gap - best.Gap) <= 1e-6 && best.Mode == "diagonal" && m.Mode != "diagonal")) best = m;
            }
            return best;
        }

        /// <summary>Khe yêu cầu theo chế độ: đứng dùng reqV, ngang dùng reqS, chéo dùng số nhỏ hơn, giao nhau luôn vi phạm.</summary>
        public static PairJudge Judge(PairMeasure m, double reqV, double reqS)
        {
            double req = m.Mode == "vertical" ? reqV : m.Mode == "side" ? reqS : m.Mode == "diagonal" ? Math.Min(reqV, reqS) : Math.Max(reqV, reqS);
            return new PairJudge { Required = req, Violation = m.Mode == "touch" || m.Gap < req - Eps, Short = req - m.Gap };
        }

        // ═══ Chiếu vật cản lên tuyến ═════════════════════════════════════════════════════════════
        internal static double PointSegDist2D(double px, double py, double x0, double y0, double x1, double y1)
        {
            double dx = x1 - x0, dy = y1 - y0, l2 = dx * dx + dy * dy;
            double u = l2 < 1e-9 ? 0 : ((px - x0) * dx + (py - y0) * dy) / l2; u = Math.Max(0, Math.Min(1, u));
            double qx = x0 + u * dx, qy = y0 + u * dy; return Math.Sqrt((px - qx) * (px - qx) + (py - qy) * (py - qy));
        }

        private static double PointRectDist2D(double px, double py, double minX, double minY, double maxX, double maxY)
        {
            double dx = Math.Max(0, Math.Max(minX - px, px - maxX)), dy = Math.Max(0, Math.Max(minY - py, py - maxY)); return Math.Sqrt(dx * dx + dy * dy);
        }

        private static double Lat(double ax, double ay, double bx, double by, double px, double py)
        {
            double dx = bx - ax, dy = by - ay, l = Math.Sqrt(dx * dx + dy * dy); if (l < 1e-9) return 0;
            return (dx * (py - ay) - dy * (px - ax)) / l;   // dương = bên trái theo chiều đi
        }

        /// <summary>Khoảng s dọc tim tuyến (mm từ đầu) mà dải mặt bằng của tuyến chạm dải mặt bằng của đoạn B; kèm khoảng ngang của B so với tim tuyến.</summary>
        public static bool SIntervalSeg(double ax, double ay, double bx, double by, double wRun, double cx, double cy, double dx, double dy, double wObs,
            out double s0, out double s1, out double latMin, out double latMax)
        {
            double len = Math.Sqrt((bx - ax) * (bx - ax) + (by - ay) * (by - ay)), half = (wRun + wObs) / 2; s0 = double.NaN; s1 = double.NaN;
            double l0 = Lat(ax, ay, bx, by, cx, cy), l1 = Lat(ax, ay, bx, by, dx, dy);
            latMin = Math.Min(l0, l1) - wObs / 2; latMax = Math.Max(l0, l1) + wObs / 2;
            if (len < 1) return false;
            double step = Math.Max(5, len / 4000);
            for (double s = 0; s <= len + 1e-9; s += step)
            {
                double t = Math.Min(1, s / len), px = ax + t * (bx - ax), py = ay + t * (by - ay);
                if (PointSegDist2D(px, py, cx, cy, dx, dy) <= half) { if (double.IsNaN(s0)) s0 = s; s1 = s; }
            }
            return !double.IsNaN(s0);
        }

        /// <summary>Như trên, vật cản là hộp bao song song trục (dầm, thiết bị).</summary>
        public static bool SIntervalRect(double ax, double ay, double bx, double by, double wRun, double minX, double minY, double maxX, double maxY,
            out double s0, out double s1, out double latMin, out double latMax)
        {
            double len = Math.Sqrt((bx - ax) * (bx - ax) + (by - ay) * (by - ay)), half = wRun / 2; s0 = double.NaN; s1 = double.NaN;
            latMin = double.MaxValue; latMax = double.MinValue;
            foreach (var c in new[] { new[] { minX, minY }, new[] { minX, maxY }, new[] { maxX, minY }, new[] { maxX, maxY } })
            { double l = Lat(ax, ay, bx, by, c[0], c[1]); latMin = Math.Min(latMin, l); latMax = Math.Max(latMax, l); }
            if (len < 1) return false;
            double step = Math.Max(5, len / 4000);
            for (double s = 0; s <= len + 1e-9; s += step)
            {
                double t = Math.Min(1, s / len), px = ax + t * (bx - ax), py = ay + t * (by - ay);
                if (PointRectDist2D(px, py, minX, minY, maxX, maxY) <= half) { if (double.IsNaN(s0)) s0 = s; s1 = s; }
            }
            return !double.IsNaN(s0);
        }

        // ═══ CL-02 · gộp vật cản ═════════════════════════════════════════════════════════════════
        /// <summary>Đoạn chạy ngang của một đoạn xiên: dz / tan(góc). Góc 90° ⇒ 0.</summary>
        public static double Run(double dzMm, double angleDeg)
        {
            if (angleDeg >= 89.5) return 0;
            double t = Math.Tan(angleDeg * Math.PI / 180.0);
            return t <= 1e-9 ? double.PositiveInfinity : dzMm / t;
        }

        /// <summary>Đoạn thẳng tối thiểu giữa hai co: service dùng max(150, cỡ ống) (MepRerouteService.cs:127).</summary>
        public static double MinStraight(double widthMm, ClashParams p) { return Math.Max(p.MinStraightBaseMm, widthMm); }

        /// <summary>
        /// CL-02: khoảng trống tối thiểu giữa hai cầu liền kề để trả ống về cao độ cũ rồi nhấc lại: đoạn xiên đi xuống + đoạn xiên đi lên + một đoạn thẳng tối thiểu
        /// (hai cặp co nằm ở hai đầu mỗi đoạn xiên). Ngắn hơn số này thì phải gộp thành một cầu.
        /// </summary>
        public static double MergeGapMm(double dzA, double dzB, double widthMm, ClashParams p)
        {
            return Run(dzA, p.AngleDeg) + Run(dzB, p.AngleDeg) + MinStraight(widthMm, p);
        }

        private static bool IsStructure(string kind) { return kind == ClashKinds.Slab || kind == ClashKinds.Beam || kind == ClashKinds.Ceiling; }

        /// <summary>CL-05: sàn, dầm, trần luôn cách 50 (tham số StructGapMm); vật cản khác theo bảng cặp loại.</summary>
        public static double ReqOf(Obs o, ClashParams p) { return IsStructure(o.Kind) ? p.StructGapMm : o.Req; }

        public static string PassOf(Obs o)
        {
            if (o.Pass != null) return o.Pass;
            if (o.Kind == ClashKinds.Slab || o.Kind == ClashKinds.Beam) return "under";
            return o.Kind == ClashKinds.Ceiling ? "over" : "both";
        }

        public static bool Conflicts(Obs o, double zlo, double zhi, ClashParams p)
        {
            double req = ReqOf(o, p);
            return o.ZBot - req < zhi - Eps && o.ZTop + req > zlo + Eps;
        }

        /// <summary>Cao độ tim nhỏ nhất (đi trên) hoặc lớn nhất (đi dưới) để qua vật cản o kèm khe yêu cầu.</summary>
        public static double LevelFor(Obs o, bool up, double halfH, ClashParams p)
        {
            double req = ReqOf(o, p);
            return up ? o.ZTop + req + halfH : o.ZBot - req - halfH;
        }

        private static string Pretty(Obs o) { return string.IsNullOrEmpty(o.Name) ? o.Id : o.Name; }

        private static Grp NewGroup(RunIn r, ClashParams p, List<Obs> members, bool up)
        {
            double halfH = r.H / 2;
            var g = new Grp { Dir = up ? "up" : "down", AngleDeg = p.AngleDeg, Members = members };
            g.A = members.Min(o => o.S0) - p.SideMarginMm; g.B = members.Max(o => o.S1) + p.SideMarginMm;
            g.Level = up ? Math.Max(r.Z0, members.Max(o => LevelFor(o, true, halfH, p))) : Math.Min(r.Z0, members.Min(o => LevelFor(o, false, halfH, p)));
            g.Dz = Math.Abs(g.Level - r.Z0); g.RunMm = Run(g.Dz, g.AngleDeg); g.FootA = g.A - g.RunMm; g.FootB = g.B + g.RunMm;
            return g;
        }

        internal static List<Grp> BuildGroups(RunIn r, ClashParams p, List<Obs> forced, bool up)
        {
            var gs = forced.OrderBy(o => o.S0).Select(o => NewGroup(r, p, new List<Obs> { o }, up)).ToList();
            bool merged = true;
            while (merged && gs.Count > 1)
            {
                merged = false; gs = gs.OrderBy(g => g.A).ToList();
                for (int i = 0; i + 1 < gs.Count; i++)
                {
                    double gap = gs[i + 1].A - gs[i].B, need = MergeGapMm(gs[i].Dz, gs[i + 1].Dz, r.W, p);
                    if (gap < need)   // CL-02: không đủ chỗ trả về cao độ cũ ⇒ gộp
                    {
                        gs[i] = NewGroup(r, p, gs[i].Members.Concat(gs[i + 1].Members).ToList(), up); gs.RemoveAt(i + 1); merged = true; break;
                    }
                }
            }
            return gs;
        }

        private static bool FootprintBand(Grp g, Obs o, double z0, double halfH, out double lo, out double hi)
        {
            lo = double.MaxValue; hi = double.MinValue;
            bool onBridge = o.S1 > g.A && o.S0 < g.B;
            bool onDiag = (o.S1 > g.FootA && o.S0 < g.A) || (g.Kind == "bridge" && o.S1 > g.B && o.S0 < g.FootB);
            if (onBridge) { lo = Math.Min(lo, g.Level - halfH); hi = Math.Max(hi, g.Level + halfH); }
            if (onDiag) { lo = Math.Min(lo, Math.Min(z0, g.Level) - halfH); hi = Math.Max(hi, Math.Max(z0, g.Level) + halfH); }
            return onBridge || onDiag;
        }

        private static string PassFail(Obs o, bool up, double need, double halfH, ClashParams p)
        {
            string pass = PassOf(o);
            if (up && pass == "under")
            {
                double cap = o.ZBot - ReqOf(o, p) - halfH;
                return "đi lên: " + Pretty(o) + " chỉ né được phía dưới; tim cần ≥ " + F(need) + " nhưng không được quá " + F(cap) + " (đáy " + F(o.ZBot) + " − khe " + F(ReqOf(o, p)) + " − nửa cỡ " + F(halfH) + "), thiếu " + F(need - cap);
            }
            if (!up && pass == "over")
            {
                double cap = o.ZTop + ReqOf(o, p) + halfH;
                return "đi xuống: " + Pretty(o) + " chỉ né được phía trên; tim cần ≤ " + F(need) + " nhưng không được thấp hơn " + F(cap) + " (đỉnh " + F(o.ZTop) + " + khe " + F(ReqOf(o, p)) + " + nửa cỡ " + F(halfH) + "), thiếu " + F(cap - need);
            }
            return null;
        }

        private static string FitRun(Grp g, double length, double w, ClashParams p)
        {
            double edge = MinStraight(w, p), availA = g.A - edge, availB = g.Kind == "step" ? double.PositiveInfinity : length - edge - g.B, avail = Math.Min(availA, availB);
            if (g.RunMm <= avail + Eps) return null;
            if (avail > 1 && g.Dz > 0)
            {
                double ang = Math.Atan2(g.Dz, avail) * 180 / Math.PI;
                if (ang <= p.MaxAngleDeg + Eps) { g.AngleDeg = ang; g.RunMm = avail; g.FootA = g.A - avail; g.FootB = g.Kind == "step" ? g.B : g.B + avail; return null; }
            }
            return "đoạn thẳng quá ngắn: cần chạy ngang " + F(g.RunMm) + " mỗi đầu (góc " + F(p.AngleDeg) + "°), còn trống " + F(Math.Max(0, avail)) + " sau khi chừa " + F(edge) + " đoạn thẳng tối thiểu; dốc tới " + F(p.MaxAngleDeg) + "° vẫn không đủ";
        }

        private static AltInfo TryBump(RunIn r, ClashParams p, bool up, List<Obs> hits0, out List<Grp> groups)
        {
            groups = new List<Grp>();
            var alt = new AltInfo { Kind = "bump", Dir = up ? "up" : "down" };
            double halfH = r.H / 2; var forced = new List<Obs>(hits0);
            foreach (var o in forced)
            {
                string f = PassFail(o, up, LevelFor(o, up, halfH, p), halfH, p);
                if (f != null) { alt.Why = f; return alt; }
            }
            for (int iter = 0; iter < 100; iter++)
            {
                groups = BuildGroups(r, p, forced, up);
                bool grew = false;
                foreach (var g in groups)
                    foreach (var o in r.Obstacles)
                    {
                        if (forced.Contains(o)) continue;
                        double lo, hi;
                        if (!FootprintBand(g, o, r.Z0, halfH, out lo, out hi) || !Conflicts(o, lo, hi, p)) continue;
                        string f = PassFail(o, up, g.Level, halfH, p);
                        if (f != null) { groups = new List<Grp>(); alt.Why = f; return alt; }
                        forced.Add(o); grew = true;
                    }
                if (!grew) break;
            }
            foreach (var g in groups)
            {
                string f = FitRun(g, r.Length, r.W, p);
                if (f != null) { groups = new List<Grp>(); alt.Why = f; return alt; }
            }
            alt.Feasible = true; alt.Groups = groups.Count; alt.TotalDz = groups.Sum(g => g.Dz);
            return alt;
        }

        private static RunIn Mirror(RunIn r)
        {
            var m = new RunIn { Name = r.Name, Length = r.Length, Z0 = r.Z0, W = r.W, H = r.H, Sys = r.Sys };
            foreach (var o in r.Obstacles)
                m.Obstacles.Add(new Obs { Id = o.Id, Name = o.Name, Kind = o.Kind, Pass = o.Pass, S0 = r.Length - o.S1, S1 = r.Length - o.S0, ZBot = o.ZBot, ZTop = o.ZTop, Req = o.Req, LatMin = o.LatMin, LatMax = o.LatMax, SideReq = o.SideReq });
            return m;
        }

        /// <summary>CL-03: chuyển cả đoạn còn lại sang cao độ mới (một lần đổi, không trở về).</summary>
        private static AltInfo TryShift(RunIn r0, ClashParams p, bool up, List<Obs> hits0, out Grp step)
        {
            step = null;
            bool fromEnd = p.ShiftFrom != "start";
            var r = fromEnd ? r0 : Mirror(r0);
            var hits = fromEnd ? hits0 : r.Obstacles.Where(o => hits0.Any(h => h.Id == o.Id)).ToList();
            var alt = new AltInfo { Kind = "shift_rest", Dir = up ? "up" : "down" };
            double halfH = r.H / 2; var forced = new List<Obs>(hits);
            foreach (var o in forced)
            {
                string f = PassFail(o, up, LevelFor(o, up, halfH, p), halfH, p);
                if (f != null) { alt.Why = f; return alt; }
            }
            Grp g = null;
            for (int iter = 0; iter < 100; iter++)
            {
                g = new Grp { Kind = "step", Dir = up ? "up" : "down", AngleDeg = p.AngleDeg, Members = forced };
                g.A = forced.Min(o => o.S0) - p.SideMarginMm; g.B = r.Length;
                g.Level = up ? Math.Max(r.Z0, forced.Max(o => LevelFor(o, true, halfH, p))) : Math.Min(r.Z0, forced.Min(o => LevelFor(o, false, halfH, p)));
                g.Dz = Math.Abs(g.Level - r.Z0); g.RunMm = Run(g.Dz, g.AngleDeg); g.FootA = g.A - g.RunMm; g.FootB = g.B;
                bool grew = false;
                foreach (var o in r.Obstacles)
                {
                    if (forced.Contains(o)) continue;
                    double lo, hi;
                    if (!FootprintBand(g, o, r.Z0, halfH, out lo, out hi) || !Conflicts(o, lo, hi, p)) continue;
                    string f = PassFail(o, up, g.Level, halfH, p);
                    if (f != null) { alt.Why = f; return alt; }
                    forced.Add(o); grew = true;
                }
                if (!grew) break;
            }
            string fit = FitRun(g, r.Length, r.W, p);
            if (fit != null) { alt.Why = fit; return alt; }
            alt.Feasible = true; alt.Groups = 1; alt.TotalDz = g.Dz;
            if (!fromEnd)
            {   // lật lại toạ độ về chiều gốc
                double a = r0.Length - g.B, b = r0.Length - g.A, fa = r0.Length - g.FootB, fb = r0.Length - g.FootA;
                g.A = a; g.B = b; g.FootA = fa; g.FootB = fb;
                g.Members = g.Members.Select(m => r0.Obstacles.First(o => o.Id == m.Id)).ToList();
            }
            step = g;
            return alt;
        }

        /// <summary>CL-04: số liệu dời ngang để né các vật cản đang vướng. Chỉ gợi ý, không phải phương án.</summary>
        public static LateralInfo LateralOptions(RunIn r, IList<Obs> hits)
        {
            double right = double.NaN, left = double.NaN;
            foreach (var o in hits)
            {
                if (double.IsNaN(o.LatMin) || double.IsNaN(o.LatMax)) continue;
                double rr = Math.Max(0, o.LatMax + o.SideReq + r.W / 2), ll = Math.Max(0, -(o.LatMin - o.SideReq - r.W / 2));
                right = double.IsNaN(right) ? rr : Math.Max(right, rr); left = double.IsNaN(left) ? ll : Math.Max(left, ll);
            }
            if (double.IsNaN(right)) return null;
            var l = new LateralInfo { RightMm = right, LeftMm = left };
            l.Recommended = right <= left ? "right" : "left"; l.RecommendedMm = Math.Min(right, left);
            l.Note = "CL-04: chỉ là số liệu để người quyết. Dời ngang đổi XY, kéo theo mọi chỗ nối và không do lõi này tự làm.";
            return l;
        }

        /// <summary>
        /// Một phương án cho một đoạn thẳng. Thứ tự: (1) đi lệch rồi trở về, một cầu cho cả cụm vật cản gần nhau (CL-02), tối đa MaxPairs cầu (CL-03);
        /// (2) không được thì chuyển cả đoạn còn lại sang cao độ mới (CL-03); (3) không được thì blocked kèm số đo, không dựng nhấp nhô.
        /// </summary>
        public static PlanOut Plan(RunIn r, ClashParams p)
        {
            p = p ?? new ClashParams();
            var o = new PlanOut(); double halfH = r.H / 2;
            o.Hits = r.Obstacles.Where(x => Conflicts(x, r.Z0 - halfH, r.Z0 + halfH, p)).ToList();
            if (o.Hits.Count == 0) { o.Status = "clear"; o.Message = "không có vật cản nào vướng ở cao độ hiện tại"; return o; }

            if (r.Sys != null && r.Sys.Gravity)   // CL-06
                return Block(o, r, "gravity_no_bump", "ống tự chảy (" + r.Sys.Class + ") không né bằng nâng rồi hạ (CL-06): " + o.Hits.Count + " vật cản đang vướng, trước tiên " + Pretty(o.Hits[0]) + " (Z " + F(o.Hits[0].ZBot) + ".." + F(o.Hits[0].ZTop) + ", tim ống " + F(r.Z0) + "). Để bên kia nhường, hoặc chỉnh cả tuyến theo độ dốc, hoặc dời ngang");
            if (r.Sys != null && r.Sys.Fixed)
                return Block(o, r, "fixed_system", "hệ " + r.Sys.Class + " nằm ở hạng giữ nguyên (CL-01), không phải bên nhường");

            bool wantUp = r.Z0 >= (o.Hits.Min(h => h.ZBot) + o.Hits.Max(h => h.ZTop)) / 2;   // thói quen của MepRerouteService.Reroute
            var dirs = p.Direction == "up" ? new[] { true } : p.Direction == "down" ? new[] { false } : new[] { true, false };
            var bumps = new Dictionary<bool, List<Grp>>(); var shifts = new Dictionary<bool, Grp>();
            foreach (bool up in dirs)
            {
                List<Grp> gs; var alt = TryBump(r, p, up, o.Hits, out gs);
                if (alt.Feasible && gs.Count > p.MaxPairs) { alt.Why = gs.Count + " cặp đổi cao độ, luật CL-03 cho tối đa " + p.MaxPairs; alt.Feasible = false; bumps[up] = gs; alt.Groups = gs.Count; alt.TotalDz = gs.Sum(g => g.Dz); }
                else if (alt.Feasible) bumps[up] = gs;
                o.Alts.Add(alt);
            }
            var okBumps = o.Alts.Where(a => a.Kind == "bump" && a.Feasible).ToList();
            if (okBumps.Count > 0)
            {
                var pick = Pick(okBumps, wantUp);
                bool up = pick.Dir == "up";
                o.Kind = bumps[up].Count == 1 ? "bump" : "bumps"; o.Dir = pick.Dir; o.Groups = bumps[up]; o.Pairs = o.Groups.Count; o.Changes = 2 * o.Pairs;
                return Done(o, r, p);
            }

            if (p.AllowShift)
                foreach (bool up in dirs)
                {
                    Grp st; var alt = TryShift(r, p, up, o.Hits, out st);
                    if (alt.Feasible) shifts[up] = st;
                    o.Alts.Add(alt);
                }
            var okShifts = o.Alts.Where(a => a.Kind == "shift_rest" && a.Feasible).ToList();
            if (okShifts.Count > 0)
            {
                var pick = Pick(okShifts, wantUp);
                o.Kind = "shift_rest"; o.Dir = pick.Dir; o.Groups = new List<Grp> { shifts[pick.Dir == "up"] }; o.Pairs = 0; o.Changes = 1;
                return Done(o, r, p);
            }

            // Blocked: nêu lý do của phương án gần thành công nhất.
            var tooMany = o.Alts.Where(a => a.Kind == "bump" && !a.Feasible && a.Groups > p.MaxPairs).ToList();
            string code = tooMany.Count > 0 ? "too_many_bumps" : "no_room";
            string why = string.Join("; ", o.Alts.Select(a => (a.Kind == "bump" ? "cầu " : "chuyển cả đoạn ") + (a.Dir == "up" ? "lên" : "xuống") + ": " + a.Why));
            return Block(o, r, code, why);
        }

        private static AltInfo Pick(List<AltInfo> feasible, bool wantUp)
        {
            double best = feasible.Min(a => a.TotalDz);
            var tied = feasible.Where(a => Math.Abs(a.TotalDz - best) < 0.5).ToList();
            return tied.FirstOrDefault(a => (a.Dir == "up") == wantUp) ?? tied[0];
        }

        private static PlanOut Done(PlanOut o, RunIn r, ClashParams p)
        {
            o.Status = "ok"; o.LateralMm = 0;   // CL-04: XY giữ nguyên
            for (int i = 0; i + 1 < o.Groups.Count; i++) { double gap = o.Groups[i + 1].A - o.Groups[i].B; o.MergeGapMm = double.IsNaN(o.MergeGapMm) ? gap : Math.Min(o.MergeGapMm, gap); }
            var g0 = o.Groups[0];
            o.Message = o.Kind == "shift_rest"
                ? "chuyển cả đoạn còn lại " + (o.Dir == "up" ? "lên" : "xuống") + " " + F(g0.Dz) + " (tim " + F(r.Z0) + " → " + F(g0.Level) + ") từ s=" + F(g0.A) + ", một lần đổi cao độ"
                : o.Pairs + " cầu " + (o.Dir == "up" ? "lên" : "xuống") + ", tổng " + o.Changes + " lần đổi cao độ; cầu đầu " + F(g0.A) + ".." + F(g0.B) + " tim " + F(r.Z0) + " → " + F(g0.Level) + " (" + F(g0.Dz) + "), gộp " + g0.Members.Count + " vật cản";
            return o;
        }

        private static PlanOut Block(PlanOut o, RunIn r, string code, string message)
        {
            o.Status = "blocked"; o.Kind = "none"; o.Code = code; o.Message = message; o.Groups = new List<Grp>(); o.Pairs = 0; o.Changes = 0;
            o.Lateral = LateralOptions(r, o.Hits);   // CL-04: hết Z hợp lệ mới nêu dời ngang
            return o;
        }

        /// <summary>
        /// Đọc lại một cầu ĐÃ dựng (đoạn và cao độ thực đọc từ Revit, runA / runB là bề dài ngang của hai đoạn xiên thực): còn vật cản nào vướng không.
        /// Trả danh sách chỗ vướng; rỗng = đạt. Dùng cùng luật khe với Plan nên sàn, dầm, trần vẫn là 50 (CL-05).
        /// </summary>
        public static List<string> CheckBridge(RunIn r, ClashParams p, double a, double b, double level, double runA, double runB)
        {
            p = p ?? new ClashParams();
            var bad = new List<string>(); double halfH = r.H / 2;
            var g = new Grp { A = a, B = b, Level = level, FootA = a - runA, FootB = b + runB };
            foreach (var o in r.Obstacles)
            {
                double lo, hi;
                if (!FootprintBand(g, o, r.Z0, halfH, out lo, out hi) || !Conflicts(o, lo, hi, p)) continue;
                bad.Add(Pretty(o) + " vướng: ống phủ bì Z " + F(lo) + ".." + F(hi) + ", vật cản Z " + F(o.ZBot) + ".." + F(o.ZTop) + ", khe cần " + F(ReqOf(o, p)));
            }
            return bad;
        }

        /// <summary>Bảng phân loại hệ theo hạng, lấy từ chính các danh sách mà Classify dùng.</summary>
        public static List<ClassRow> ClassRows(ClashParams p)
        {
            p = p ?? new ClashParams();
            return new List<ClassRow>
            {
                new ClassRow { Rank = RankFixed, Class = ClashClasses.GravityDrain, Fixed = true, Gravity = true, Abbrevs = GravityAbbrevs, Words = GravityWords, Note = "thoát nước tự chảy, nước ngưng: giữ nguyên, không né nâng hạ (CL-06)" },
                new ClassRow { Rank = RankFixed, Class = ClashClasses.Vent, Fixed = true, Abbrevs = VentAbbrevs, Words = VentWords, Note = "thông hơi: giữ nguyên" },
                new ClassRow { Rank = RankFcuLargeDuct, Class = ClashClasses.Fcu, Fixed = true, Words = FcuWords, Note = "FCU: thiết bị, không dời bằng reroute" },
                new ClassRow { Rank = RankFcuLargeDuct, Class = ClashClasses.DuctLarge, Words = SmokeWords, Note = "ống gió có cạnh lớn nhất ≥ " + F(p.LargeDuctMm) + " mm, hoặc ống hút khói" },
                new ClassRow { Rank = RankChw, Class = ClashClasses.Chw, AbbrevPrefixes = ChwAbbrevPrefixes, Words = ChwWords, Note = "nước lạnh, nước nóng, nước giải nhiệt" },
                new ClassRow { Rank = RankSmallDuct, Class = ClashClasses.DuctSmall, Note = "ống gió có cạnh lớn nhất < " + F(p.LargeDuctMm) + " mm" },
                new ClassRow { Rank = RankFire, Class = ClashClasses.Fire, Abbrevs = FireAbbrevs, Words = FireWords, Note = "chữa cháy" },
                new ClassRow { Rank = RankWaterSupply, Class = ClashClasses.WaterSupply, Abbrevs = WaterAbbrevs, Words = WaterWords, Note = "cấp nước PPR. Ống nước không nhận ra được (pipe_other) cũng ở hạng này nhưng đánh dấu source = default" },
                new ClassRow { Rank = RankOther, Class = ClashClasses.CableTray, Note = "máng cáp: không có trong thứ tự của chủ dự án, xếp cuối như MepClearanceRules.GetPriority" }
            };
        }

        // ═══ CL-03 · CL-06 · profile dọc một tuyến ═══════════════════════════════════════════════
        public static ProfOut Profile(IList<ProfPiece> pieces, bool gravity, ClashParams p)
        {
            p = p ?? new ClashParams();
            var o = new ProfOut(); double tan = Math.Tan(p.FlatTolDeg * Math.PI / 180.0), s = 0; ProfTrans cur = null;
            foreach (var pc in pieces)
            {
                double len = Math.Sqrt(pc.HLen * pc.HLen + pc.Dz * pc.Dz), s0 = s; s += len;
                bool steep = Math.Abs(pc.Dz) > Eps && Math.Abs(pc.Dz) > pc.HLen * tan;
                if (!steep) { cur = null; continue; }
                string dir = pc.Dz > 0 ? "up" : "down";
                if (cur == null || cur.Dir != dir) { cur = new ProfTrans { Dir = dir, S0 = s0 }; o.Transitions.Add(cur); }
                cur.Dz += pc.Dz; cur.S1 = s; cur.Ids.Add(pc.Id);
            }
            o.Changes = o.Transitions.Count;
            int i = 0;
            while (i < o.Transitions.Count)
            {
                double net = 0; int end = -1;
                for (int j = i; j < o.Transitions.Count; j++)
                {
                    net += o.Transitions[j].Dz;
                    if (j > i && Math.Abs(net) <= p.LevelReturnTolMm) { end = j; break; }
                }
                if (end < 0) { o.Steps++; i++; continue; }
                var first = o.Transitions[i]; double peak = 0, run = 0;
                for (int j = i; j <= end; j++) { run += o.Transitions[j].Dz; if (Math.Abs(run) > Math.Abs(peak)) peak = run; }
                o.Bumps.Add(new ProfBump { Shape = first.Dir == "up" ? "hump" : "sag", HeightMm = Math.Abs(peak), S0 = first.S0, S1 = o.Transitions[end].S1, SpanMm = o.Transitions[end].S1 - first.S0, Changes = end - i + 1 });
                i = end + 1;
            }
            o.Pairs = o.Bumps.Count;

            bool allowed = (o.Pairs <= p.MaxPairs && o.Steps == 0) || (o.Pairs == 0 && o.Steps <= 1);
            if (!allowed)
                o.Issues.Add(new ProfIssue
                {
                    Code = "too_many_changes", Rule = "CL-03",
                    Message = o.Pairs + " cặp (đi lệch rồi trở về) và " + o.Steps + " bước chuyển không trở về trên một tuyến; CL-03 cho tối đa " + p.MaxPairs + " cặp, hoặc một bước"
                });
            foreach (var b in o.Bumps.Where(b => b.Changes > 2))
                o.Issues.Add(new ProfIssue { Code = "staircase", Rule = "CL-03", Message = "một lần lệch gồm " + b.Changes + " lần đổi cao độ liên tiếp (s " + F(b.S0) + ".." + F(b.S1) + "), không phải một cặp" });
            if (gravity && o.Transitions.Any(t => t.Dir == "up") && o.Transitions.Any(t => t.Dir == "down"))   // CL-06
                o.Issues.Add(new ProfIssue { Code = "gravity_bump", Rule = "CL-06", Message = "ống tự chảy có đoạn đi lên rồi đi xuống (hoặc ngược lại): nước đọng ở chỗ lõm, không được dựng kiểu né nâng hạ" });
            return o;
        }

        // ═══ CL-13 · số ít né số nhiều: xét theo CHỖ GIAO, không theo từng cặp ═══════════════════════════
        /// <summary>
        /// Chủ dự án 30/12/2026: "số lượng giao cắt thì lấy số nhỏ né số nhiều, ví dụ 1 ống úp lên né 4 ống". Một chỗ giao là một tuyến A cắt qua một CỤM tuyến B gần nhau
        /// (cụm do CL-02 gộp: khoảng trống giữa hai cầu nhỏ hơn chạy xiên + chạy xiên + đoạn thẳng tối thiểu). Bên "ít" nhường bằng MỘT cầu qua cả cụm, bên "nhiều" mỗi tuyến phải một cầu riêng.
        /// Thứ tự quyết định:
        ///  (a) kết cấu, thiết bị, ống tự chảy, thông hơi không bao giờ nhường (CanYield); hết ngân sách cặp đổi cao độ của CL-03 cũng là không nhường được;
        ///  (b) ống gió lớn không nhường ống nhỏ chỉ vì đếm số;
        ///  (c) hai bên đều nhường được và số lần đổi cao độ khác nhau: bên ít hơn HẲN nhường (1 với từ 2 trở lên), kể cả khi khác hạng;
        ///  (d) còn lại: hạng CL-01, rồi cỡ nhỏ nhường cỡ lớn, tính theo từng tuyến trong cụm.
        /// Kết quả nêu lý do và số lần đổi cao độ của CẢ HAI phương án.
        /// </summary>
        public const int DefaultCountMarginChanges = 2;

        private static bool IsLargeDuct(SiteParty s) { return s.Party != null && s.Party.Sys != null && s.Party.Sys.Class == ClashClasses.DuctLarge; }

        /// <summary>Tuyến này còn bắc thêm được một cầu không: dời được (CL-01, CL-06) và còn ngân sách cặp đổi cao độ (CL-03).</summary>
        public static bool CanYieldHere(SiteParty s) { return s.PairsLeft > 0 && CanYield(s.Party); }

        private static SiteVerdict Decide(SiteVerdict v, string mover, string reason) { v.Mover = mover; v.Reason = reason; return v; }

        /// <summary>
        /// a = tuyến cắt qua cụm; b = các tuyến trong cụm; structure = trong cụm còn có kết cấu (không bao giờ nhường nên a phải nhường).
        /// Mover: a (a bắc một cầu qua cả cụm) · b (từng tuyến trong cụm bắc cầu qua a) · split (theo từng tuyến, xem Pairs) · none (không bên nào nhường được).
        /// </summary>
        public static SiteVerdict DecideSite(SiteParty a, IList<SiteParty> b, bool structure, ClashParams p)
        {
            if (a == null || a.Party == null) throw new ArgumentException("DecideSite: thiếu bên A.");
            p = p ?? new ClashParams(); b = b ?? new List<SiteParty>();
            var v = new SiteVerdict { RoutesA = 1, RoutesB = b.Count, ChangesA = a.Changes, ChangesB = b.Sum(x => x.Changes) };
            bool canA = CanYieldHere(a), anyB = b.Any(CanYieldHere), allB = b.Count > 0 && b.All(CanYieldHere);
            // (a) không bao giờ nhường: kết cấu trong cụm buộc A nhường; A không nhường được thì bên còn lại gánh; không ai nhường được thì dừng
            if (structure) return canA ? Decide(v, "a", "structure_fixed") : Decide(v, "none", "structure_vs_fixed");
            if (b.Count == 0) return Decide(v, canA ? "a" : "none", "no_other_route");
            if (!canA) return anyB ? Decide(v, "b", "only_movable") : Decide(v, "none", "no_mover");
            if (!allB) return Decide(v, "a", "only_movable");   // có tuyến trong cụm không nhường được: chỉ một cầu của A mới qua được nó
            // (b) và (c): luật đếm
            if (!p.CountRule) v.CountSkip = "off";
            else if (v.ChangesA == v.ChangesB) v.CountSkip = "equal";
            else
            {
                v.CountEvaluated = true;
                bool fewIsA = v.ChangesA < v.ChangesB;
                int advantage = fewIsA ? v.ChangesB - v.ChangesA : v.ChangesA - v.ChangesB;
                if (advantage < p.CountMarginChanges) v.CountSkip = "margin";
                else
                {
                    bool fewHasLarge = fewIsA ? IsLargeDuct(a) : b.Any(IsLargeDuct), manyHasSmall = fewIsA ? b.Any(x => !IsLargeDuct(x)) : !IsLargeDuct(a);
                    if (fewHasLarge && manyHasSmall) v.CountSkip = "large_duct_protect";   // (b): ống gió lớn không nhường chỉ vì đếm số
                    else return Decide(v, fewIsA ? "a" : "b", "count");
                }
            }
            // (d) hạng CL-01, rồi cỡ nhỏ nhường cỡ lớn, từng tuyến trong cụm
            int na = 0, nb = 0;
            foreach (var m in b)
            {
                var yv = Yielder(a.Party, m.Party);
                v.Pairs.Add(new SitePairVerdict { KeyB = m.Key, Mover = yv.Mover, Reason = yv.Reason, TieBreak = yv.TieBreak });
                if (yv.Mover == "a") na++; else if (yv.Mover == "b") nb++;
            }
            var tie = v.Pairs.FirstOrDefault(x => x.TieBreak != null);
            v.TieBreak = tie != null ? tie.TieBreak : null;
            return Decide(v, nb == 0 ? "a" : na == 0 ? "b" : "split", tie != null ? "rank_equal" : "rank");
        }
    }

    // ═══════════════════════════════════════════════════════════════════════════════════════
    //  CL-07 · hệ đúng — SystemGate (system_check, 14.13)
    //
    //  Mỗi ống, ống gió, phụ kiện, van phải mang ĐÚNG mã hệ ở tham số viết tắt VÀ ở MEPSystem của từng cổng End (kiem_he.py).
    //  Ba loại sai, phân biệt theo số nguồn khớp / trống / khác trong tập {tham số, cổng 1, cổng 2, …}:
    //   · undefined     — không nguồn nào khớp, mọi nguồn đều trống (mất hệ sau khi ghi)
    //   · wrong_system  — không nguồn nào khớp, có nguồn mang hệ khác
    //   · mixed         — có nguồn khớp, có nguồn trống hoặc khác (tê một cổng đúng, một cổng trống)
    //  Phần tử sai nối liền nhau gom thành cụm; phần tử đầu cụm là phần tử nằm sát phần tử đã đúng.
    // ═══════════════════════════════════════════════════════════════════════════════════════

    public sealed class SysFinding
    {
        public long Id;
        public string Label = "", Category = "", Expected = "", Kind = "", Detail = "";
        /// <summary>Mã ở tham số viết tắt; null = phần tử không có tham số đó.</summary>
        public string Param;
        public List<string> Ports = new List<string>();
        public bool HasPos;
        public double X, Y, Z;
        public int Cluster;
    }

    /// <summary>Một phần tử đã đọc, để gom cụm: Bad = sai hệ; Good = đã kiểm và đúng; Links = id phần tử nối qua connector.</summary>
    public sealed class SysNode
    {
        public long Id;
        public bool Bad, Good;
        public List<long> Links = new List<long>();
    }

    public sealed class SysCluster
    {
        public int Index;
        public long HeadId;
        /// <summary>next_to_ok (sát phần tử đã đúng) · next_to_unchecked (sát phần tử chưa kiểm) · isolated (không nối với gì ngoài cụm)</summary>
        public string HeadNote = "";
        public List<long> EntryIds = new List<long>(), Ids = new List<long>();
        public int Undefined, Wrong, Mixed;
    }

    public sealed class PropResult
    {
        public readonly Dictionary<long, string> Expected = new Dictionary<long, string>();
        public readonly Dictionary<long, List<string>> Conflicts = new Dictionary<long, List<string>>();
        public readonly List<long> Boundary = new List<long>();
        public bool Truncated;
    }

    public static class SystemGate
    {
        public const string Ok = "ok", Undefined = "undefined", WrongSystem = "wrong_system", Mixed = "mixed", NoData = "no_data";

        /// <summary>Trống = null, rỗng, "-" (cổng không có MEPSystem) hoặc chữ Undefined.</summary>
        public static bool IsEmpty(string code)
        {
            if (code == null) return true;
            string c = code.Trim();
            return c.Length == 0 || c == "-" || string.Equals(c, "undefined", StringComparison.OrdinalIgnoreCase);
        }

        public static bool SameCode(string a, string b)
        {
            return !IsEmpty(a) && !IsEmpty(b) && string.Equals(a.Trim(), b.Trim(), StringComparison.OrdinalIgnoreCase);
        }

        /// <summary>Ok · undefined · wrong_system · mixed · no_data (không có nguồn nào để so, hoặc không có hệ phải có).</summary>
        public static string Judge(string expected, string param, IList<string> ports, out string detail)
        {
            var names = new List<string>(); var codes = new List<string>();
            if (param != null) { names.Add("tham số"); codes.Add(param); }
            if (ports != null) for (int i = 0; i < ports.Count; i++) { names.Add("cổng " + (i + 1)); codes.Add(ports[i]); }
            detail = "";
            if (codes.Count == 0) { detail = "không đọc được tham số hệ lẫn cổng nối"; return NoData; }
            if (IsEmpty(expected)) { detail = "không có hệ phải có"; return NoData; }
            int match = 0, empty = 0, wrong = 0; var parts = new List<string>();
            for (int i = 0; i < codes.Count; i++)
            {
                string c = codes[i];
                if (SameCode(c, expected)) match++; else if (IsEmpty(c)) empty++; else wrong++;
                parts.Add(names[i] + ": " + (IsEmpty(c) ? "trống" : c.Trim()));
            }
            detail = string.Join("; ", parts) + "; cần " + expected.Trim();
            if (empty == 0 && wrong == 0) return Ok;
            if (match == 0) return wrong > 0 ? WrongSystem : Undefined;
            return Mixed;
        }

        /// <summary>Hệ phải có theo tiền tố nhãn: so phần nhãn SAU commonPrefix (nếu nhãn bắt đầu bằng nó); khớp dài nhất thắng. Không khớp ⇒ null.</summary>
        public static string ExpectedFor(string label, string commonPrefix, IList<KeyValuePair<string, string>> rules)
        {
            if (label == null || rules == null) return null;
            string rest = !string.IsNullOrEmpty(commonPrefix) && label.StartsWith(commonPrefix, StringComparison.Ordinal) ? label.Substring(commonPrefix.Length) : label;
            string best = null; int bestLen = -1;
            foreach (var r in rules)
                if (r.Key.Length > bestLen && rest.StartsWith(r.Key, StringComparison.Ordinal)) { best = r.Value; bestLen = r.Key.Length; }
            return best;
        }

        /// <summary>
        /// Gom phần tử sai nối liền nhau thành cụm. Phần tử đầu cụm = phần tử sát phần tử đã đúng (Good); không có thì sát phần tử khác chưa kiểm;
        /// không có nữa thì cụm đứng riêng và lấy id nhỏ nhất. Ids xếp theo khoảng cách từ đầu cụm (duyệt theo chiều rộng).
        /// </summary>
        public static List<SysCluster> Cluster(IList<SysNode> nodes, IDictionary<long, string> kindOf)
        {
            var byId = new Dictionary<long, SysNode>(); foreach (var n in nodes) byId[n.Id] = n;
            var bad = new HashSet<long>(nodes.Where(n => n.Bad).Select(n => n.Id));
            var res = new List<SysCluster>(); var seen = new HashSet<long>();
            foreach (long start in bad.OrderBy(x => x))
            {
                if (seen.Contains(start)) continue;
                var comp = new List<long>(); var q = new Queue<long>(); q.Enqueue(start); seen.Add(start);
                while (q.Count > 0)
                {
                    long cur = q.Dequeue(); comp.Add(cur);
                    foreach (long nb in byId[cur].Links) if (bad.Contains(nb) && seen.Add(nb)) q.Enqueue(nb);
                }
                var c = new SysCluster { Index = res.Count + 1 };
                var nextOk = comp.Where(id => byId[id].Links.Any(l => byId.ContainsKey(l) && byId[l].Good)).OrderBy(x => x).ToList();
                var nextOther = comp.Where(id => byId[id].Links.Any(l => !bad.Contains(l))).OrderBy(x => x).ToList();
                if (nextOk.Count > 0) { c.EntryIds = nextOk; c.HeadNote = "next_to_ok"; }
                else if (nextOther.Count > 0) { c.EntryIds = nextOther; c.HeadNote = "next_to_unchecked"; }
                else { c.EntryIds = new List<long> { comp.Min() }; c.HeadNote = "isolated"; }
                c.HeadId = c.EntryIds[0];
                var vis = new HashSet<long>(c.EntryIds); var qq = new Queue<long>(c.EntryIds);
                while (qq.Count > 0)
                {
                    long cur = qq.Dequeue(); c.Ids.Add(cur);
                    foreach (long nb in byId[cur].Links.OrderBy(x => x)) if (bad.Contains(nb) && vis.Add(nb)) qq.Enqueue(nb);
                }
                foreach (long id in c.Ids)
                {
                    string k; kindOf.TryGetValue(id, out k);
                    if (k == Undefined) c.Undefined++; else if (k == WrongSystem) c.Wrong++; else if (k == Mixed) c.Mixed++;
                }
                res.Add(c);
            }
            return res;
        }

        /// <summary>
        /// Lan hệ phải có từ các phần tử gốc theo connector. roots: id → mã hệ của gốc. neighbors: id → id nối với nó; passable: false ⇒ biên (thiết bị…), ghi vào Boundary,
        /// không lan tiếp và không được gán hệ. Phần tử mà các gốc khác mã cùng lan tới nằm ở Conflicts, KHÔNG có trong Expected. max: số phần tử lan tối đa mỗi nhóm mã.
        /// </summary>
        public static PropResult Propagate(IDictionary<long, string> roots, Func<long, IEnumerable<long>> neighbors, Func<long, bool> passable, int max)
        {
            var res = new PropResult(); var reach = new Dictionary<string, HashSet<long>>(StringComparer.OrdinalIgnoreCase);
            var boundary = new HashSet<long>();
            foreach (var grp in roots.GroupBy(r => r.Value.Trim(), StringComparer.OrdinalIgnoreCase))
            {
                var vis = new HashSet<long>(); var q = new Queue<long>();
                foreach (var r in grp) if (vis.Add(r.Key)) q.Enqueue(r.Key);
                while (q.Count > 0)
                {
                    if (vis.Count > max) { res.Truncated = true; break; }
                    long cur = q.Dequeue();
                    foreach (long nb in neighbors(cur))
                    {
                        if (vis.Contains(nb) || boundary.Contains(nb)) continue;
                        if (!passable(nb)) { boundary.Add(nb); continue; }
                        vis.Add(nb); q.Enqueue(nb);
                    }
                }
                reach[grp.Key] = vis;
            }
            var owners = new Dictionary<long, List<string>>();
            foreach (var kv in reach) foreach (long id in kv.Value) { List<string> l; if (!owners.TryGetValue(id, out l)) owners[id] = l = new List<string>(); l.Add(kv.Key); }
            foreach (var kv in owners)
            {
                if (kv.Value.Count == 1) res.Expected[kv.Key] = kv.Value[0]; else res.Conflicts[kv.Key] = kv.Value.OrderBy(x => x, StringComparer.Ordinal).ToList();
            }
            res.Boundary.AddRange(boundary.OrderBy(x => x));
            return res;
        }
    }

    // ═══════════════════════════════════════════════════════════════════════════════════════
    //  CL-08 · CL-09 · CL-10 — nhìn từ trên xuống không chồng (top_lane_check 14.14, top_lane_plan 14.15)
    //
    //  Luật chủ dự án: mọi đoạn NGANG song song (lệch hướng ≤ 3°, chồng dọc ≥ 60 mm), KỂ CẢ khác cao độ và khác hệ, phải hở mép ngoài tới mép ngoài ≥ 50 mm;
    //  có bảo ôn thì tính từ mặt ngoài bảo ôn. Hai đoạn cùng tim (lệch < 3 mm) cùng hệ là một tuyến nối nhau, bỏ qua. Giao cắt vuông góc không tính.
    //  Ống đứng và phễu chỉ có "bóng" tròn trên mặt bằng: vật cản riêng (CL-09), chỉ tính khi dải cao độ của đoạn ngang chạm dải cao độ thật của chúng.
    //  Khác SpacingLanes (module 11): xem TICH-HOP.md mục "top_lane_check khác spacing.lane_check ở đâu".
    //  Mọi số là mm, toạ độ tài liệu (x, y, z); hệ cục bộ của căn chỉ đi qua ClashFrame ở biên vào và ra.
    // ═══════════════════════════════════════════════════════════════════════════════════════

    /// <summary>Hệ toạ độ cục bộ: world = origin + R(angle) · local, góc độ ngược chiều kim đồng hồ (cùng quy ước module 15).</summary>
    public sealed class ClashFrame
    {
        public double OriginX, OriginY, AngleDeg;
        /// <summary>true khi người gọi truyền frame: kết quả kèm toạ độ cục bộ.</summary>
        public bool Given;
        private double C { get { return Math.Cos(AngleDeg * Math.PI / 180.0); } }
        private double S { get { return Math.Sin(AngleDeg * Math.PI / 180.0); } }
        public void ToWorld(double u, double v, out double x, out double y) { x = OriginX + u * C - v * S; y = OriginY + u * S + v * C; }
        public void ToLocal(double x, double y, out double u, out double v) { double dx = x - OriginX, dy = y - OriginY; u = dx * C + dy * S; v = -dx * S + dy * C; }
    }

    public sealed class LaneParams
    {
        public double MinGapMm = TopLane.DefaultMinGapMm, MinOverlapMm = TopLane.DefaultMinOverlapMm, MaxAngleDeg = TopLane.DefaultMaxAngleDeg;
        public double SameAxisMm = TopLane.DefaultSameAxisMm, TolMm = TopLane.DefaultTolMm;
        /// <summary>Hai đoạn lệch cao độ hơn số này là hai tầng khác nhau, không so.</summary>
        public double MaxDzMm = TopLane.DefaultMaxDzMm;
        /// <summary>NaN = dùng MinGapMm.</summary>
        public double RiserGapMm = double.NaN;
        public double RiserZMarginMm;
        public bool IgnoreRiserZ;
        public double HorizontalMaxSlope = TopLane.DefaultHorizontalMaxSlope, VerticalMaxHorizMm = TopLane.DefaultVerticalMaxHorizMm;
        public double RiserGap { get { return double.IsNaN(RiserGapMm) ? MinGapMm : RiserGapMm; } }
    }

    /// <summary>Một đoạn ngang: tim hai đầu, bề rộng NHÌN TỪ TRÊN (W) và chiều cao (H) của ống trần, bảo ôn một phía (Ins).</summary>
    public sealed class LaneSeg
    {
        public string Key = "", Label = "", Sys = "";
        public long Id;
        public double X0, Y0, Z0, X1, Y1, Z1;
        public double W, H, Ins;
        public bool IsNew, IsTarget = true;
        public double Len { get { return Math.Sqrt((X1 - X0) * (X1 - X0) + (Y1 - Y0) * (Y1 - Y0)); } }
        public double Outer { get { return W + 2 * Ins; } }
        public double OuterH { get { return H + 2 * Ins; } }
        public double ZMin { get { return Math.Min(Z0, Z1) - OuterH / 2; } }
        public double ZMax { get { return Math.Max(Z0, Z1) + OuterH / 2; } }
    }

    /// <summary>Bóng tròn của ống đứng hoặc phễu trên mặt bằng. R đã gồm bảo ôn. Z0..Z1 là dải cao độ thật.</summary>
    public sealed class Shadow
    {
        public string Key = "", Label = "", Sys = "", Kind = "riser", Name = "";
        public long Id;
        public double X, Y, R, Z0, Z1;
        public bool IsNew, IsTarget = true;
    }

    public sealed class LaneException { public string A = "", B = "", Reason = ""; }

    public sealed class LanePair
    {
        public LaneSeg A, B;
        /// <summary>Khe mép ngoài tới mép ngoài (kể bảo ôn), âm khi chồng.</summary>
        public double Gap, Overlap, Cc, Dz;
        public double FromX, FromY, FromZ, ToX, ToY, ToZ;
        /// <summary>stacked (khe &lt; 0) · tight (0 ≤ khe &lt; yêu cầu)</summary>
        public string Kind = "";
        /// <summary>left · right · on_axis: B nằm bên nào của A theo chiều đi của A.</summary>
        public string BSide = "";
        public string Reason;
    }

    public sealed class ShadowHit
    {
        public LaneSeg Seg; public Shadow Shadow;
        public double Gap, AxisDist;
        /// <summary>overlap (khe &lt; 0) · tight</summary>
        public string Kind = "";
        public string Reason;
    }

    public sealed class LaneEval
    {
        public readonly List<LanePair> Violations = new List<LanePair>(), Excepted = new List<LanePair>();
        public readonly List<ShadowHit> ShadowHits = new List<ShadowHit>(), ShadowExcepted = new List<ShadowHit>();
        public readonly HashSet<int> UsedExceptions = new HashSet<int>();
        public int Segments, Measured, ShadowsMeasured, ShadowsOutOfBand, ShadowsSameSystem;
        public int Stacked { get { return Violations.Count(v => v.Kind == "stacked"); } }
        public int Tight { get { return Violations.Count(v => v.Kind == "tight"); } }
        public int ShadowOverlap { get { return ShadowHits.Count(v => v.Kind == "overlap"); } }
    }

    public sealed class LaneRoute
    {
        public string Name = "", Sys = "";
        public double OdMm, InsMm, ZMm, HeightMm;
        /// <summary>Điểm [u, v] theo hệ cục bộ (hoặc x, y khi không có frame).</summary>
        public List<double[]> Points = new List<double[]>();
        /// <summary>Chỉ bộ giải CL-11 dùng: cả tuyến đứng yên, từng đoạn đứng yên, giá dời mỗi mm (0 = theo hệ), giới hạn dời (0 = chung).</summary>
        public bool Fixed; public HashSet<int> FixedSegments = new HashSet<int>(); public double Weight, MaxShiftMm;
        /// <summary>Đường kính ngoài từng đoạn khi tuyến đổi cỡ giữa chừng; null = OdMm cho cả tuyến.</summary>
        public double[] SegOd;
        public double OdAt(int i) { return SegOd != null && i < SegOd.Length && SegOd[i] > 0 ? SegOd[i] : OdMm; }
    }

    public sealed class LanePlanIn
    {
        public List<LaneSeg> Existing = new List<LaneSeg>(), New = new List<LaneSeg>();
        public List<Shadow> ExistingShadows = new List<Shadow>(), NewShadows = new List<Shadow>();
        public HashSet<string> ReplaceKeys = new HashSet<string>(StringComparer.Ordinal);
        public LaneParams P = new LaneParams();
        public List<LaneException> Exceptions = new List<LaneException>();
    }

    public sealed class LanePlanOut
    {
        public LaneEval Before, After;
        public int Resolved, Introduced, Persisted, ReplacedSegs, ReplacedShadows;
        public readonly List<LanePair> IntroducedPairs = new List<LanePair>();
        /// <summary>clean (sau: 0 vi phạm) · better · same · worse</summary>
        public string Verdict = "";
    }

    public static class TopLane
    {
        public const double DefaultMinGapMm = 50;                 // chủ dự án
        public const double DefaultMinOverlapMm = 60;             // chủ dự án
        public const double DefaultMaxAngleDeg = 3;               // chủ dự án
        public const double DefaultSameAxisMm = 3;                // chủ dự án: tim lệch < 3 mm
        public const double DefaultMaxDzMm = 2500;                // ĐOÁN: nhỏ hơn chiều cao tầng, lớn hơn khoang trần (30/12/2026: đo theo nhãn từng so với ống cách 24 m)
        public const double DefaultTolMm = 0.5;                   // ĐOÁN: bù làm tròn số đo của Revit (lan_doc.py dùng 49 cho khe 50)
        public const double DefaultHorizontalMaxSlope = 0.3;      // lan_doc.py: bỏ đoạn dốc hơn 0,3 (dz / chạy ngang)
        public const double DefaultVerticalMaxHorizMm = 5;        // lan_doc.py: bỏ đoạn chạy ngang < 5 mm (ống đứng)

        /// <summary>horizontal · vertical (bóng) · inclined (dốc hơn mức cho phép, không xét) · point</summary>
        public static string KindOf(double x0, double y0, double z0, double x1, double y1, double z1, LaneParams p)
        {
            double h = Math.Sqrt((x1 - x0) * (x1 - x0) + (y1 - y0) * (y1 - y0)), dz = Math.Abs(z1 - z0);
            if (h < p.VerticalMaxHorizMm) return dz >= p.VerticalMaxHorizMm ? "vertical" : "point";
            return dz > p.HorizontalMaxSlope * h ? "inclined" : "horizontal";
        }

        public static bool SameKnownSystem(string a, string b) { return SystemGate.SameCode(a, b); }

        /// <summary>Đoạn ngang của tuyến mới theo từng cặp điểm liên tiếp; đoạn ngắn hơn 1 mm bị bỏ (skipped). Khoá và nhãn: tên#chỉ số.</summary>
        public static List<LaneSeg> ExpandRoute(LaneRoute r, ClashFrame f, out int skipped)
        {
            var res = new List<LaneSeg>(); skipped = 0;
            for (int i = 0; i + 1 < r.Points.Count; i++)
            {
                double x0, y0, x1, y1;
                f.ToWorld(r.Points[i][0], r.Points[i][1], out x0, out y0); f.ToWorld(r.Points[i + 1][0], r.Points[i + 1][1], out x1, out y1);
                if (Math.Sqrt((x1 - x0) * (x1 - x0) + (y1 - y0) * (y1 - y0)) < 1.0) { skipped++; continue; }
                string key = r.Name + "#" + i;
                res.Add(new LaneSeg { Key = key, Label = key, Sys = r.Sys, X0 = x0, Y0 = y0, Z0 = r.ZMm, X1 = x1, Y1 = y1, Z1 = r.ZMm, W = r.OdAt(i), H = r.HeightMm > 0 ? r.HeightMm : r.OdAt(i), Ins = r.InsMm, IsNew = true, IsTarget = true });
            }
            return res;
        }

        /// <summary>
        /// CL-08: đo hai đoạn ngang. null khi không song song (lệch &gt; MaxAngleDeg), chồng dọc &lt; MinOverlapMm, hoặc là hai đoạn cùng tim cùng hệ.
        /// Đo trên đoạn dài hơn làm trục (hoà thì đoạn thứ nhất): chồng dọc, rồi khe tim–tim nhỏ nhất trên đoạn chung (nội suy tuyến tính, 0 nếu hai tim cắt nhau), rồi trừ nửa bề rộng ngoài hai bên.
        /// </summary>
        public static LanePair MeasurePair(LaneSeg a0, LaneSeg b0, LaneParams p)
        {
            LaneSeg a = a0, b = b0; bool swapped = false;
            if (b0.Len > a0.Len + 1e-9) { a = b0; b = a0; swapped = true; }
            double la = a.Len, lb = b.Len; if (la < 1e-6 || lb < 1e-6) return null;
            double ux = (a.X1 - a.X0) / la, uy = (a.Y1 - a.Y0) / la, vx = (b.X1 - b.X0) / lb, vy = (b.Y1 - b.Y0) / lb;
            if (Math.Abs(ux * vy - uy * vx) > Math.Sin(p.MaxAngleDeg * Math.PI / 180.0) + 1e-12) return null;   // CL-08: lệch hướng
            double t0 = (b.X0 - a.X0) * ux + (b.Y0 - a.Y0) * uy, t1 = (b.X1 - a.X0) * ux + (b.Y1 - a.Y0) * uy;
            double n0 = -(b.X0 - a.X0) * uy + (b.Y0 - a.Y0) * ux, n1 = -(b.X1 - a.X0) * uy + (b.Y1 - a.Y0) * ux;
            double lo = Math.Max(0, Math.Min(t0, t1)), hi = Math.Min(la, Math.Max(t0, t1)), ov = hi - lo;
            if (ov < p.MinOverlapMm - 1e-9) return null;   // CL-08: chồng dọc
            double dt = t1 - t0; if (Math.Abs(dt) < 1e-9) return null;
            double dLo = n0 + (n1 - n0) * (lo - t0) / dt, dHi = n0 + (n1 - n0) * (hi - t0) / dt;
            double cc = dLo * dHi <= 0 ? 0 : Math.Min(Math.Abs(dLo), Math.Abs(dHi));
            if (cc < p.SameAxisMm && SameKnownSystem(a0.Sys, b0.Sys)) return null;   // CL-08: cùng tim cùng hệ = một tuyến nối nhau
            double mid = (lo + hi) / 2;
            double za = a.Z0 + (a.Z1 - a.Z0) * mid / la, tb = (mid - t0) / dt, zb = b.Z0 + (b.Z1 - b.Z0) * tb;
            if (Math.Abs(za - zb) > p.MaxDzMm) return null;   // CL-08: khác tầng
            var m = new LanePair
            {
                A = a0, B = b0, Gap = cc - (a.Outer + b.Outer) / 2, Overlap = ov, Cc = cc, Dz = Math.Abs(za - zb),
                FromX = a.X0 + ux * lo, FromY = a.Y0 + uy * lo, FromZ = a.Z0 + (a.Z1 - a.Z0) * lo / la, ToX = a.X0 + ux * hi, ToY = a.Y0 + uy * hi, ToZ = a.Z0 + (a.Z1 - a.Z0) * hi / la
            };
            // Bên của B so với A theo chiều đi của A: tích có hướng giữa chiều A và vectơ từ điểm giữa đoạn chung trên A tới điểm tương ứng trên B.
            double qx = b.X0 + (b.X1 - b.X0) * tb, qy = b.Y0 + (b.Y1 - b.Y0) * tb, px = a.X0 + ux * mid, py = a.Y0 + uy * mid;
            double pax = swapped ? qx : px, pay = swapped ? qy : py, pbx = swapped ? px : qx, pby = swapped ? py : qy, lenA = a0.Len;
            double lat = (a0.X1 - a0.X0) / lenA * (pby - pay) - (a0.Y1 - a0.Y0) / lenA * (pbx - pax);
            m.BSide = Math.Abs(lat) < p.SameAxisMm ? "on_axis" : lat > 0 ? "left" : "right";
            return m;
        }

        public static string ClassOf(double gap) { return Math.Round(gap, 1) < 0 ? "stacked" : "tight"; }

        public static bool IsViolation(double gap, double required, LaneParams p) { return gap < required - p.TolMm; }

        private static bool KeyMatches(string token, string key) { return token == key || key.StartsWith(token + "#", StringComparison.Ordinal); }

        internal static int FindException(IList<LaneException> exc, string ka, string kb)
        {
            if (exc == null) return -1;
            for (int i = 0; i < exc.Count; i++)
                if ((KeyMatches(exc[i].A, ka) && KeyMatches(exc[i].B, kb)) || (KeyMatches(exc[i].A, kb) && KeyMatches(exc[i].B, ka))) return i;
            return -1;
        }

        private static double PointSegDist(double px, double py, double x0, double y0, double x1, double y1)
        {
            double dx = x1 - x0, dy = y1 - y0, l2 = dx * dx + dy * dy, u = l2 < 1e-9 ? 0 : ((px - x0) * dx + (py - y0) * dy) / l2; u = Math.Max(0, Math.Min(1, u));
            double qx = x0 + u * dx, qy = y0 + u * dy; return Math.Sqrt((px - qx) * (px - qx) + (py - qy) * (py - qy));
        }

        /// <summary>CL-09: bóng ống đứng hoặc phễu với một đoạn ngang. skip: null · same_system · out_of_band (dải cao độ không chạm).</summary>
        public static ShadowHit MeasureShadow(LaneSeg s, Shadow w, LaneParams p, out string skip)
        {
            skip = null;
            if (SameKnownSystem(s.Sys, w.Sys)) { skip = "same_system"; return null; }
            if (!p.IgnoreRiserZ && (s.ZMax + p.RiserZMarginMm < w.Z0 || s.ZMin - p.RiserZMarginMm > w.Z1)) { skip = "out_of_band"; return null; }   // CL-09: theo dải cao độ thật
            double d = PointSegDist(w.X, w.Y, s.X0, s.Y0, s.X1, s.Y1), gap = d - w.R - s.Outer / 2;
            return new ShadowHit { Seg = s, Shadow = w, Gap = gap, AxisDist = d, Kind = Math.Round(gap, 1) < 0 ? "overlap" : "tight" };
        }

        /// <summary>CL-08 + CL-09 trên một tập: mọi cặp đoạn ngang và mọi cặp (đoạn ngang, bóng); cặp chỉ tính khi ít nhất một bên là mục tiêu (IsTarget).</summary>
        public static LaneEval Evaluate(IList<LaneSeg> segs, IList<Shadow> shadows, LaneParams p, IList<LaneException> exc)
        {
            var ev = new LaneEval { Segments = segs.Count };
            for (int i = 0; i < segs.Count; i++)
                for (int j = i + 1; j < segs.Count; j++)
                {
                    var a = segs[i]; var b = segs[j];
                    if (!a.IsTarget && !b.IsTarget) continue;
                    var m = MeasurePair(a, b, p); if (m == null) continue;
                    ev.Measured++;
                    if (!IsViolation(m.Gap, p.MinGapMm, p)) continue;   // CL-08: đủ khe
                    m.Kind = ClassOf(m.Gap);
                    int k = FindException(exc, a.Key, b.Key);
                    if (k >= 0) { m.Reason = exc[k].Reason; ev.UsedExceptions.Add(k); ev.Excepted.Add(m); } else ev.Violations.Add(m);
                }
            if (shadows != null)
                foreach (var s in segs)
                    foreach (var w in shadows)
                    {
                        if (!s.IsTarget && !w.IsTarget) continue;
                        string skip; var h = MeasureShadow(s, w, p, out skip);
                        if (h == null) { if (skip == "out_of_band") ev.ShadowsOutOfBand++; else ev.ShadowsSameSystem++; continue; }
                        ev.ShadowsMeasured++;
                        if (!IsViolation(h.Gap, p.RiserGap, p)) continue;
                        int k = FindException(exc, s.Key, w.Key);
                        if (k >= 0) { h.Reason = exc[k].Reason; ev.UsedExceptions.Add(k); ev.ShadowExcepted.Add(h); } else ev.ShadowHits.Add(h);
                    }
            var sorted = ev.Violations.OrderBy(v => v.Gap).ThenBy(v => v.A.Key, StringComparer.Ordinal).ThenBy(v => v.B.Key, StringComparer.Ordinal).ToList();
            ev.Violations.Clear(); ev.Violations.AddRange(sorted);
            var sortedS = ev.ShadowHits.OrderBy(v => v.Gap).ThenBy(v => v.Seg.Key, StringComparer.Ordinal).ThenBy(v => v.Shadow.Key, StringComparer.Ordinal).ToList();
            ev.ShadowHits.Clear(); ev.ShadowHits.AddRange(sortedS);
            return ev;
        }

        /// <summary>Nhãn khớp mẫu: bằng nhau, hoặc mẫu kết thúc bằng * và nhãn bắt đầu bằng phần trước *. Thử cả nhãn nguyên văn lẫn nhãn đã bỏ commonPrefix.</summary>
        public static bool LabelMatch(string label, string pattern, string commonPrefix)
        {
            if (string.IsNullOrEmpty(label) || string.IsNullOrEmpty(pattern)) return false;
            var forms = new List<string> { label };
            if (!string.IsNullOrEmpty(commonPrefix) && label.StartsWith(commonPrefix, StringComparison.Ordinal)) forms.Add(label.Substring(commonPrefix.Length));
            foreach (var f in forms)
            {
                if (pattern.EndsWith("*", StringComparison.Ordinal)) { if (f.StartsWith(pattern.Substring(0, pattern.Length - 1), StringComparison.Ordinal)) return true; }
                else if (string.Equals(f, pattern, StringComparison.Ordinal)) return true;
            }
            return false;
        }

        /// <summary>CL-10: khoá của đoạn và bóng bị thay (khớp id hoặc nhãn). unmatchedIds, unmatchedLabels: mục không khớp phần tử nào đã đọc, để người gọi biết mà nới vùng.</summary>
        public static HashSet<string> MatchReplace(IList<LaneSeg> segs, IList<Shadow> shadows, IList<long> ids, IList<string> labels, string commonPrefix, List<long> unmatchedIds, List<string> unmatchedLabels)
        {
            var keys = new HashSet<string>(StringComparer.Ordinal);
            var idSet = new HashSet<long>(ids ?? new long[0]); var hitIds = new HashSet<long>(); var hitLabels = new HashSet<string>(StringComparer.Ordinal);
            foreach (var s in segs)
            {
                if (s.Id > 0 && idSet.Contains(s.Id)) { keys.Add(s.Key); hitIds.Add(s.Id); }
                foreach (var l in labels ?? new string[0]) if (LabelMatch(s.Label, l, commonPrefix)) { keys.Add(s.Key); hitLabels.Add(l); }
            }
            foreach (var w in shadows)
            {
                if (w.Id > 0 && idSet.Contains(w.Id)) { keys.Add(w.Key); hitIds.Add(w.Id); }
                foreach (var l in labels ?? new string[0]) if (LabelMatch(w.Label, l, commonPrefix)) { keys.Add(w.Key); hitLabels.Add(l); }
            }
            foreach (long id in idSet.OrderBy(x => x)) if (!hitIds.Contains(id)) unmatchedIds.Add(id);
            foreach (var l in labels ?? new string[0]) if (!hitLabels.Contains(l) && !unmatchedLabels.Contains(l)) unmatchedLabels.Add(l);
            return keys;
        }

        public static string PairKey(string a, string b) { return string.CompareOrdinal(a, b) <= 0 ? a + "|" + b : b + "|" + a; }

        /// <summary>CL-10: chấm phương án. Trước = hiện trạng; sau = hiện trạng bỏ phần bị thay, cộng tuyến mới. Cùng một bộ luật, cùng ngoại lệ.</summary>
        public static LanePlanOut ScorePlan(LanePlanIn i)
        {
            var o = new LanePlanOut();
            o.Before = Evaluate(i.Existing, i.ExistingShadows, i.P, i.Exceptions);
            var keep = i.Existing.Where(s => !i.ReplaceKeys.Contains(s.Key)).ToList(); o.ReplacedSegs = i.Existing.Count - keep.Count;
            var shKeep = i.ExistingShadows.Where(w => !i.ReplaceKeys.Contains(w.Key)).ToList(); o.ReplacedShadows = i.ExistingShadows.Count - shKeep.Count;
            o.After = Evaluate(keep.Concat(i.New).ToList(), shKeep.Concat(i.NewShadows).ToList(), i.P, i.Exceptions);
            var before = new HashSet<string>(o.Before.Violations.Select(v => PairKey(v.A.Key, v.B.Key)).Concat(o.Before.ShadowHits.Select(h => PairKey(h.Seg.Key, h.Shadow.Key))), StringComparer.Ordinal);
            var after = new HashSet<string>(StringComparer.Ordinal);
            foreach (var v in o.After.Violations)
            {
                string k = PairKey(v.A.Key, v.B.Key); after.Add(k);
                if (!before.Contains(k)) { o.Introduced++; if (v.A.IsNew || v.B.IsNew) o.IntroducedPairs.Add(v); }
            }
            foreach (var h in o.After.ShadowHits) { string k = PairKey(h.Seg.Key, h.Shadow.Key); after.Add(k); if (!before.Contains(k)) o.Introduced++; }
            o.Persisted = after.Count(k => before.Contains(k)); o.Resolved = before.Count(k => !after.Contains(k));
            int vb = o.Before.Violations.Count + o.Before.ShadowHits.Count, va = o.After.Violations.Count + o.After.ShadowHits.Count;
            int sb = o.Before.Stacked + o.Before.ShadowOverlap, sa = o.After.Stacked + o.After.ShadowOverlap;
            if (va == 0) o.Verdict = "clean";
            else if (va < vb || (va == vb && sa < sb)) o.Verdict = "better";
            else if (va == vb && sa == sb) o.Verdict = "same";
            else o.Verdict = "worse";
            return o;
        }
    }

    // ══════════════════════════════════════════════════════════
    //  CL-11 — bộ giải chia làn mép–mép (top_lane_solve 14.16)
    //
    //  Đầu vào là tim tuyến theo CAD (đường gấp khúc), hiện trạng, bóng ống đứng, tường. Bộ giải DỜI SONG SONG từng đoạn để mọi cặp đủ khe CL-08/CL-09,
    //  đổi ít nhất so với CAD; hai đầu tuyến (thiết bị, trục) đứng yên, đầu nào nằm trên tuyến cùng hệ (tê) thì trượt theo tuyến đó.
    //  Không đổi chiều đoạn, không để đoạn ngắn hơn min_leg. Hết cách mới bẻ khuỷu ngay sau đầu cố định (hai co, tính giá jog_cost), chỉ với hệ không tự chảy.
    //  Chỗ không thể đủ khe: để nguyên cặp vi phạm và nêu bề rộng cần / bề rộng có.
    //  Kết quả luôn được chấm lại bằng TopLane.ScorePlan (độc lập với hàm giá của bộ giải).
    // ══════════════════════════════════════════════════════════

    /// <summary>Tường, cột, hộp trên mặt bằng (hệ cục bộ). Ống chạy dọc trong hoặc sát mặt là vi phạm; xuyên vuông góc thì được.</summary>
    public sealed class LaneWall { public string Name = ""; public double U0, V0, U1, V1; }

    public sealed class LaneSolveIn
    {
        public List<LaneRoute> Routes = new List<LaneRoute>();
        /// <summary>Hiện trạng và bóng đã đổi về hệ cục bộ, đã bỏ phần bị thay.</summary>
        public List<LaneSeg> Existing = new List<LaneSeg>(); public List<Shadow> Shadows = new List<Shadow>(); public List<LaneWall> Walls = new List<LaneWall>();
        public LaneParams P = new LaneParams(); public List<LaneException> Exceptions = new List<LaneException>();
        public double MaxShiftMm = 600, MinLegMm = 80, WallGapMm = 20, StubMm = 59, JogCost = 1000; public bool AllowJog = true; public int MaxTrials = 250000;
    }

    public sealed class LaneShift { public string Key = "", Sys = ""; public double ShiftMm, FromMm, ToMm; public string Axis = ""; }

    public sealed class LaneBlocked { public string Key = "", Other = "", Why = ""; public double NeedMm, HaveMm = double.NaN; }

    public sealed class LaneSolveOut
    {
        public readonly List<LaneRoute> Routes = new List<LaneRoute>(); public readonly List<LaneShift> Shifts = new List<LaneShift>(); public readonly List<LaneBlocked> Blocked = new List<LaneBlocked>();
        /// <summary>Hai đầu mới của từng đoạn gốc "tuyến#đoạn": [u0, v0, u1, v1] (phần chạy trong làn, không kể khuỷu thêm).</summary>
        public readonly Dictionary<string, double[]> Ends = new Dictionary<string, double[]>(StringComparer.Ordinal);
        public int Movable, Trials, WallHits, Jogs; public bool BudgetHit; public double CostBefore, CostAfter;
    }

    public static class LaneSolver
    {
        private const double PairBase = 3000, PerMm = 20, WallBase = 9000;

        private sealed class S { public int R, I, Orig; public string Key; public LaneRoute Rt; public double Nx, Ny, C0, Len0, Weight, Extra; public bool Free, Jog, Stub; }
        private sealed class Tie { public int Seg = -1; }
        private sealed class St { public double[] D; public double[][] P; public double[,] C; public double Pen, Move; public double Total { get { return Pen + Move; } } }

        private sealed class Ctx
        {
            public LaneSolveIn In; public List<S> Segs = new List<S>(); public int[] First; public Tie[] Start, End; public int[] PtBase, PtCount; public double[][] P0; public int Cols; public int Trials; public bool Over;
        }

        /// <summary>Ống tự chảy và ống gió lớn khó dời hơn ống nhỏ có áp: giá dời theo hệ khi người gọi không nêu.</summary>
        public static double DefaultWeight(LaneRoute r)
        {
            string s = (r.Sys ?? "").ToUpperInvariant();
            if (s == "WP" || s == "SP" || s == "RP" || s == "CD" || s == "CDP") return 4;
            if (s == "VP" || s == "SA" || s == "RA" || s == "TE" || s == "KE" || s == "FA") return 3;
            return s.StartsWith("CHW", StringComparison.Ordinal) ? 2 : 1;
        }

        public static LaneSolveOut Solve(LaneSolveIn a)
        {
            var o = new LaneSolveOut(); var c = Build(a); var st = Start(c); o.CostBefore = st.Pen; o.Movable = c.Segs.Count(s => s.Free);
            for (int guard = 0; guard < 400 && !c.Over; guard++)
            {
                var order = Enumerable.Range(0, c.Segs.Count).Where(i => c.Segs[i].Free && (RowCost(c, st, i) > 0 || Math.Abs(st.D[i]) > 1e-6)).OrderByDescending(i => RowCost(c, st, i)).ThenBy(i => i).ToList();
                St best = null;
                foreach (int i in order) { var b = BestMove(c, st, i, null); if (b != null && b.Total < (best ?? st).Total - 1e-6) best = b; }
                if (best == null)   // CL-11: hết bước một đoạn thì đẩy dây chuyền (dời một đoạn rồi dời những đoạn nó vướng)
                    foreach (int i in order)
                    {
                        if (RowCost(c, st, i) <= 0) continue;
                        foreach (double d in Candidates(c, st, i))
                        {
                            var t = Try(c, st, i, d); if (t == null) continue;
                            var tabu = new HashSet<int> { i };
                            for (int k = 0; k < 6 && t.Pen > 0 && !c.Over; k++)
                            {
                                int w = -1; double wc = 0;
                                for (int q = 0; q < c.Segs.Count; q++) if (c.Segs[q].Free && !tabu.Contains(q)) { double rc = RowCost(c, t, q); if (rc > wc + 1e-9) { wc = rc; w = q; } }
                                if (w < 0) break;
                                var n = BestMove(c, t, w, null); tabu.Add(w); if (n != null && n.Total < t.Total - 1e-6) t = n;
                            }
                            if (t.Total < (best ?? st).Total - 1e-6) best = t;
                        }
                        if (best != null) break;
                    }
                if (best == null) break;
                st = best;
            }
            o.CostAfter = st.Pen; o.Trials = c.Trials; o.BudgetHit = c.Over;
            for (int r = 0; r < a.Routes.Count; r++)
            {
                var q = a.Routes[r]; var n = new LaneRoute { Name = q.Name, Sys = q.Sys, OdMm = q.OdMm, InsMm = q.InsMm, ZMm = q.ZMm, HeightMm = q.HeightMm, SegOd = q.SegOd };
                var od = new List<double>();
                for (int k = 0; k < c.PtCount[r]; k++)
                {
                    var z = new[] { Math.Round(st.P[c.PtBase[r] + k][0], 1), Math.Round(st.P[c.PtBase[r] + k][1], 1) };
                    if (k > 0)
                    {
                        var g = c.Segs[c.First[r] + k - 1]; if (!g.Jog && !g.Stub) o.Ends[g.Key] = Reach(c, st, c.First[r] + k - 1);
                        var y = n.Points[n.Points.Count - 1]; if (Math.Abs(y[0] - z[0]) < 0.06 && Math.Abs(y[1] - z[1]) < 0.06) continue;
                        if (g.Jog) o.Jogs++;
                        if (od.Count > 0) { var x = n.Points[n.Points.Count - 2]; double ax = y[0] - x[0], ay = y[1] - x[1], bx = z[0] - y[0], by = z[1] - y[1]; if (g.Orig == c.Segs[c.First[r] + k - 2 < c.First[r] ? c.First[r] : c.First[r] + k - 2].Orig && Math.Abs(ax * by - ay * bx) < 0.5 * Math.Sqrt((ax * ax + ay * ay) * (bx * bx + by * by)) * 0.01 + 1e-6 && ax * bx + ay * by > 0) { n.Points[n.Points.Count - 1] = z; continue; } }   // khuỷu không dùng: gộp lại đúng đoạn cũ
                        od.Add(q.OdAt(g.Orig));
                    }
                    n.Points.Add(z);
                }
                n.SegOd = od.ToArray(); o.Routes.Add(n);
            }
            for (int i = 0; i < c.Segs.Count; i++)
            {
                var s = c.Segs[i]; if (s.Jog || s.Stub || Math.Abs(st.D[i]) < 0.05) continue;
                o.Shifts.Add(new LaneShift { Key = s.Key, Sys = s.Rt.Sys, ShiftMm = st.D[i], FromMm = s.C0, ToMm = s.C0 + st.D[i], Axis = Math.Abs(s.Ny) > 0.999 ? "v" : Math.Abs(s.Nx) > 0.999 ? "u" : "normal" });
            }
            Report(c, st, o); return o;
        }

        /// <summary>Hai đầu của đoạn gốc: khuỷu không dùng (dài 0) thì tính luôn đoạn giữ lại, về đúng đầu cố định.</summary>
        private static double[] Reach(Ctx c, St s, int i)
        {
            int b = c.PtBase[c.Segs[i].R] + c.Segs[i].I, p = b, q = b + 1;
            if (i > 0 && c.Segs[i - 1].Jog && c.Segs[i - 1].Orig == c.Segs[i].Orig && c.Segs[i - 1].R == c.Segs[i].R && Same(s.P[b - 1], s.P[b])) p = b - 2;
            if (i + 1 < c.Segs.Count && c.Segs[i + 1].Jog && c.Segs[i + 1].Orig == c.Segs[i].Orig && c.Segs[i + 1].R == c.Segs[i].R && Same(s.P[b + 1], s.P[b + 2])) q = b + 3;
            return new[] { Math.Round(s.P[p][0], 1), Math.Round(s.P[p][1], 1), Math.Round(s.P[q][0], 1), Math.Round(s.P[q][1], 1) };
        }

        private static Ctx Build(LaneSolveIn a)
        {
            int nr = a.Routes.Count; var c = new Ctx { In = a, First = new int[nr], PtBase = new int[nr], PtCount = new int[nr], Start = new Tie[nr], End = new Tie[nr] };
            var pts = new List<double[]>();
            for (int r = 0; r < nr; r++)
            {
                var q = a.Routes[r]; int m = q.Points.Count - 1; c.First[r] = c.Segs.Count; c.PtBase[r] = pts.Count; double w = q.Weight > 0 ? q.Weight : DefaultWeight(q); bool jog = a.AllowJog && !q.Fixed && DefaultWeight(q) < 4;
                pts.Add(new[] { q.Points[0][0], q.Points[0][1] });
                for (int k = 0; k < m; k++)
                {
                    double x0 = q.Points[k][0], y0 = q.Points[k][1], dx = q.Points[k + 1][0] - x0, dy = q.Points[k + 1][1] - y0, l = Math.Sqrt(dx * dx + dy * dy); if (l < 1e-6) throw new ArgumentException("Tuyến " + q.Name + ": hai điểm liên tiếp trùng nhau ở vị trí " + k + ".");
                    bool room = l >= 2 * a.StubMm + 2 * a.MinLegMm && !q.FixedSegments.Contains(k), j0 = jog && k == 0 && room && !Tied(a, r, true), j1 = jog && k == m - 1 && room && !Tied(a, r, false); double ux = dx / l, uy = dy / l;
                    var main = new S { R = r, Orig = k, Rt = q, Key = q.Name + "#" + k, Len0 = l - (j0 ? a.StubMm : 0) - (j1 ? a.StubMm : 0), Weight = w, Extra = (j0 ? a.JogCost : 0) + (j1 ? a.JogCost : 0) }; Line(main, x0, y0, ux, uy);
                    if (j0) { double[] e = { x0 + ux * a.StubMm, y0 + uy * a.StubMm }; Stub(c, main, a.StubMm, x0, y0, ux, uy); pts.Add(e); Turn(c, main, e, ux, uy); pts.Add(e); }
                    main.I = c.Segs.Count - c.First[r]; c.Segs.Add(main);
                    if (j1) { double[] e = { q.Points[k + 1][0] - ux * a.StubMm, q.Points[k + 1][1] - uy * a.StubMm }; pts.Add(e); Turn(c, main, e, ux, uy); pts.Add(e); Stub(c, main, a.StubMm, x0, y0, ux, uy); }
                    pts.Add(new[] { q.Points[k + 1][0], q.Points[k + 1][1] });
                }
                c.PtCount[r] = pts.Count - c.PtBase[r];
            }
            c.P0 = pts.ToArray();
            for (int r = 0; r < a.Routes.Count; r++) { c.Start[r] = FindTie(c, r, true); c.End[r] = FindTie(c, r, false); }
            for (int i = 0; i < c.Segs.Count; i++)
            {
                var s = c.Segs[i]; int last = c.PtCount[s.R] - 2; bool ok = !s.Rt.Fixed && !s.Rt.FixedSegments.Contains(s.Orig) && !s.Jog && !s.Stub;
                if (s.I == 0 && c.Start[s.R].Seg < 0) ok = false;      // CL-11: đầu vào thiết bị hoặc trục đứng yên
                if (s.I == last && c.End[s.R].Seg < 0) ok = false;
                if (s.I > 0 && Parallel(s, c.Segs[i - 1])) ok = false;   // hai đoạn liền nhau cùng phương: dời một đoạn là gãy tuyến
                if (s.I < last && Parallel(s, c.Segs[i + 1])) ok = false;
                s.Free = ok;
            }
            c.Cols = c.Segs.Count + a.Existing.Count + a.Shadows.Count + a.Walls.Count; return c;
        }

        private static void Line(S s, double x, double y, double ux, double uy)
        {
            double nx = -uy, ny = ux; if (ny < -1e-9 || (Math.Abs(ny) <= 1e-9 && nx < 0)) { nx = -nx; ny = -ny; }   // pháp tuyến luôn hướng +v (hoặc +u): số dời đọc được bằng toạ độ
            s.Nx = nx; s.Ny = ny; s.C0 = x * nx + y * ny;
        }

        private static void Stub(Ctx c, S m, double len, double x, double y, double ux, double uy) { var s = new S { R = m.R, Orig = m.Orig, Rt = m.Rt, Key = m.Key, Len0 = len, Weight = m.Weight, Stub = true, I = c.Segs.Count - c.First[m.R] }; Line(s, x, y, ux, uy); c.Segs.Add(s); }
        private static void Turn(Ctx c, S m, double[] at, double ux, double uy) { var s = new S { R = m.R, Orig = m.Orig, Rt = m.Rt, Key = m.Key, Weight = m.Weight, Jog = true, I = c.Segs.Count - c.First[m.R] }; Line(s, at[0], at[1], -uy, ux); c.Segs.Add(s); }

        /// <summary>Đầu tuyến có nằm trên thân tuyến khác cùng hệ không (dùng trước khi dựng bảng đoạn).</summary>
        private static bool Tied(LaneSolveIn a, int r, bool start)
        {
            var q = a.Routes[r]; int m = q.Points.Count - 1; var p = q.Points[start ? 0 : m]; var o = q.Points[start ? 1 : m - 1]; double ox = o[0] - p[0], oy = o[1] - p[1], ol = Math.Sqrt(ox * ox + oy * oy);
            for (int i = 0; i < a.Routes.Count; i++)
            {
                var z = a.Routes[i]; if (i == r || !TopLane.SameKnownSystem(z.Sys, q.Sys)) continue;
                for (int k = 0; k + 1 < z.Points.Count; k++)
                {
                    double x0 = z.Points[k][0], y0 = z.Points[k][1], dx = z.Points[k + 1][0] - x0, dy = z.Points[k + 1][1] - y0, l2 = dx * dx + dy * dy, l = Math.Sqrt(l2); if (l < 1e-6 || Math.Abs(dx * oy - dy * ox) / l / ol < 0.05) continue;
                    double t = ((p[0] - x0) * dx + (p[1] - y0) * dy) / l2; if (t > -1e-6 && t < 1 + 1e-6 && Math.Abs((p[0] - x0) * dy - (p[1] - y0) * dx) / l < 1) return true;
                }
            }
            return false;
        }

        private static bool Parallel(S a, S b) { return Math.Abs(a.Nx * b.Ny - a.Ny * b.Nx) < 0.05; }

        /// <summary>Đầu tuyến nằm trên thân một đoạn của tuyến KHÁC cùng hệ (tê) thì gắn vào đoạn đó.</summary>
        private static Tie FindTie(Ctx c, int r, bool start)
        {
            var q = c.In.Routes[r]; var p = start ? q.Points[0] : q.Points[q.Points.Count - 1]; var own = c.Segs[start ? c.First[r] : c.First[r] + c.PtCount[r] - 2];
            for (int i = 0; i < c.Segs.Count; i++)
            {
                var s = c.Segs[i]; if (s.R == r || s.Jog || !TopLane.SameKnownSystem(s.Rt.Sys, q.Sys) || Parallel(s, own)) continue;
                var a = c.P0[c.PtBase[s.R] + s.I]; var b = c.P0[c.PtBase[s.R] + s.I + 1]; double off = Math.Abs(p[0] * s.Nx + p[1] * s.Ny - s.C0), t = ((p[0] - a[0]) * (b[0] - a[0]) + (p[1] - a[1]) * (b[1] - a[1])) / (s.Len0 * s.Len0);
                if (off < 1 && t > -1e-6 && t < 1 + 1e-6) return new Tie { Seg = i };
            }
            return new Tie();
        }

        private static double[] Meet(S a, double da, S b, double db)
        {
            double det = a.Nx * b.Ny - a.Ny * b.Nx, ca = a.C0 + da, cb = b.C0 + db; if (Math.Abs(det) < 1e-6) return null;
            return new[] { (ca * b.Ny - a.Ny * cb) / det, (a.Nx * cb - ca * b.Nx) / det };
        }

        /// <summary>Toạ độ mọi điểm theo số dời. null khi có đoạn đảo chiều, quá ngắn, hoặc đầu nhánh trượt ra ngoài tuyến mẹ.</summary>
        private static double[][] PointsOf(Ctx c, double[] d)
        {
            var p = new double[c.P0.Length][];
            for (int r = 0; r < c.In.Routes.Count; r++)
            {
                int f = c.First[r], b = c.PtBase[r], n = c.PtCount[r];
                for (int k = 0; k < n; k++)
                {
                    double[] q;
                    if (k == 0) q = c.Start[r].Seg < 0 ? c.P0[b] : Meet(c.Segs[f], d[f], c.Segs[c.Start[r].Seg], d[c.Start[r].Seg]);
                    else if (k == n - 1) q = c.End[r].Seg < 0 ? c.P0[b + k] : Meet(c.Segs[f + k - 1], d[f + k - 1], c.Segs[c.End[r].Seg], d[c.End[r].Seg]);
                    else if (Math.Abs(d[f + k - 1]) < 1e-9 && Math.Abs(d[f + k]) < 1e-9) q = c.P0[b + k];
                    else q = Meet(c.Segs[f + k - 1], d[f + k - 1], c.Segs[f + k], d[f + k]);
                    if (q == null) return null; p[b + k] = q;
                }
            }
            foreach (var s in c.Segs)
            {
                int b = c.PtBase[s.R] + s.I; double dx = p[b + 1][0] - p[b][0], dy = p[b + 1][1] - p[b][1], ox = c.P0[b + 1][0] - c.P0[b][0], oy = c.P0[b + 1][1] - c.P0[b][1];
                if (s.Jog) { double jl = Math.Sqrt(dx * dx + dy * dy); if (jl > 1e-6 && jl < c.In.MinLegMm - 0.1) return null; continue; }   // CL-11: khuỷu đủ chỗ cho hai co, hoặc không có khuỷu
                if (dx * ox + dy * oy <= 0) return null;                                                                  // CL-11: không đảo chiều đoạn
                if (Math.Sqrt(dx * dx + dy * dy) < Math.Min(c.In.MinLegMm, s.Len0) - 0.1) return null;                    // CL-11: đủ chỗ cho hai co
            }
            for (int r = 0; r < c.In.Routes.Count; r++)
                for (int e = 0; e < 2; e++)
                {
                    var t = e == 0 ? c.Start[r] : c.End[r]; if (t.Seg < 0) continue; var s = c.Segs[t.Seg]; int b = c.PtBase[s.R] + s.I; var q = p[c.PtBase[r] + (e == 0 ? 0 : c.PtCount[r] - 1)];
                    double dx = p[b + 1][0] - p[b][0], dy = p[b + 1][1] - p[b][1], l2 = dx * dx + dy * dy, u = ((q[0] - p[b][0]) * dx + (q[1] - p[b][1]) * dy) / l2; if (u < -1e-6 || u > 1 + 1e-6) return null;   // CL-11: tê không trượt khỏi tuyến mẹ
                }
            return p;
        }

        private static LaneSeg SegOf(Ctx c, double[][] p, int i)
        {
            var s = c.Segs[i]; int b = c.PtBase[s.R] + s.I;
            return new LaneSeg { Key = s.Key, Label = s.Key, Sys = s.Rt.Sys, X0 = p[b][0], Y0 = p[b][1], X1 = p[b + 1][0], Y1 = p[b + 1][1], Z0 = s.Rt.ZMm, Z1 = s.Rt.ZMm, W = s.Rt.OdAt(s.Orig), H = s.Rt.HeightMm > 0 ? s.Rt.HeightMm : s.Rt.OdAt(s.Orig), Ins = s.Rt.InsMm, IsNew = true };
        }

        private static double PairCost(Ctx c, LaneSeg a, LaneSeg b)
        {
            var m = TopLane.MeasurePair(a, b, c.In.P); if (m == null || !TopLane.IsViolation(m.Gap, c.In.P.MinGapMm, c.In.P) || TopLane.FindException(c.In.Exceptions, a.Key, b.Key) >= 0) return 0;
            return PairBase + PerMm * (c.In.P.MinGapMm - m.Gap) + m.Overlap;
        }

        private static double ShadowCost(Ctx c, LaneSeg a, Shadow w)
        {
            if (a.Len < 1) return 0; string skip; var h = TopLane.MeasureShadow(a, w, c.In.P, out skip); if (h == null || !TopLane.IsViolation(h.Gap, c.In.P.RiserGap, c.In.P) || TopLane.FindException(c.In.Exceptions, a.Key, w.Key) >= 0) return 0;
            return PairBase + PerMm * (c.In.P.RiserGap - h.Gap);
        }

        /// <summary>Ống chạy dọc tường (song song cạnh dài) thì phải ở ngoài tường và cách mặt tường wall_gap; xuyên vuông góc không tính.</summary>
        private static double WallCost(Ctx c, S me, LaneSeg a, LaneWall w)
        {
            double lu = Math.Abs(a.X1 - a.X0), lv = Math.Abs(a.Y1 - a.Y0); bool alongU = lu > 20 * lv, alongV = lv > 20 * lu; if (!alongU && !alongV) return 0;
            double wu = w.U1 - w.U0, wv = w.V1 - w.V0; if (alongU ? wu < wv : wv < wu) return 0;
            double lo = Math.Max(alongU ? w.U0 : w.V0, alongU ? Math.Min(a.X0, a.X1) : Math.Min(a.Y0, a.Y1)), hi = Math.Min(alongU ? w.U1 : w.V1, alongU ? Math.Max(a.X0, a.X1) : Math.Max(a.Y0, a.Y1)); if (hi - lo < c.In.P.MinOverlapMm) return 0;
            double x = alongU ? (a.Y0 + a.Y1) / 2 : (a.X0 + a.X1) / 2, f0 = alongU ? w.V0 : w.U0, f1 = alongU ? w.V1 : w.U1, half = a.Outer / 2 + c.In.WallGapMm - c.In.P.TolMm, bad = Math.Min(x - (f0 - half), f1 + half - x);
            if ((me.C0 - f0) * (x - f0) < 0 && (me.C0 - f1) * (x - f1) < 0) return 2 * WallBase;   // CL-11: không nhảy sang bên kia tường
            return bad > 0 ? WallBase + PerMm * bad : 0;
        }

        private static void Row(Ctx c, St s, int i)
        {
            int n = c.Segs.Count, m = c.In.Existing.Count, k = c.In.Shadows.Count; var a = SegOf(c, s.P, i);
            for (int j = 0; j < c.Cols; j++)
            {
                if (j == i) continue;
                double v = j < n ? PairCost(c, a, SegOf(c, s.P, j)) : j < n + m ? PairCost(c, a, c.In.Existing[j - n]) : j < n + m + k ? ShadowCost(c, a, c.In.Shadows[j - n - m]) : WallCost(c, c.Segs[i], a, c.In.Walls[j - n - m - k]);
                s.Pen += v - s.C[i, j]; s.C[i, j] = v; if (j < n) s.C[j, i] = v;
            }
        }

        private static double RowCost(Ctx c, St s, int i) { double t = 0; for (int j = 0; j < c.Cols; j++) t += s.C[i, j]; return t; }

        private static St Start(Ctx c)
        {
            var s = new St { D = new double[c.Segs.Count], C = new double[c.Segs.Count, c.Cols] }; s.P = PointsOf(c, s.D);
            if (s.P == null) throw new ArgumentException("Tuyến đầu vào không hợp lệ: có đoạn ngắn hơn cho phép hoặc nhánh không nằm trên tuyến mẹ.");
            for (int i = 0; i < c.Segs.Count; i++) Row(c, s, i); return s;
        }

        private static St Try(Ctx c, St s, int i, double d)
        {
            if (++c.Trials > c.In.MaxTrials) { c.Over = true; return null; }
            if (Math.Abs(s.D[i] - d) < 1e-6) return null;
            var t = new St { D = (double[])s.D.Clone(), Pen = s.Pen, Move = s.Move + c.Segs[i].Weight * (Math.Abs(d) - Math.Abs(s.D[i])) + c.Segs[i].Extra * ((Math.Abs(d) > 1e-6 ? 1 : 0) - (Math.Abs(s.D[i]) > 1e-6 ? 1 : 0)) }; t.D[i] = d; t.P = PointsOf(c, t.D); if (t.P == null) return null;
            t.C = (double[,])s.C.Clone();
            for (int q = 0; q < c.Segs.Count; q++) { int b = c.PtBase[c.Segs[q].R] + c.Segs[q].I; if (Same(s.P[b], t.P[b]) && Same(s.P[b + 1], t.P[b + 1])) continue; Row(c, t, q); }
            return t;
        }

        private static bool Same(double[] a, double[] b) { return Math.Abs(a[0] - b[0]) < 1e-7 && Math.Abs(a[1] - b[1]) < 1e-7; }

        private static St BestMove(Ctx c, St s, int i, HashSet<int> _)
        {
            St b = null; foreach (double d in Candidates(c, s, i)) { var t = Try(c, s, i, d); if (t != null && (b == null || t.Total < b.Total - 1e-9)) b = t; } return b;
        }

        /// <summary>Nghiệm ít dời nhất luôn ở chỗ cũ hoặc sát khít một vật: chỉ thử các vị trí đó, làm tròn ra xa tới 1 mm.</summary>
        private static List<double> Candidates(Ctx c, St s, int i)
        {
            var me = c.Segs[i]; var a = SegOf(c, s.P, i); var res = new SortedSet<double> { 0 }; double g = c.In.P.MinGapMm; if (me.Extra > 0) { res.Add(c.In.MinLegMm); res.Add(-c.In.MinLegMm); }   // khuỷu ngắn nhất cho phép
            Action<double, double> hai = (x, r) => { res.Add(Math.Ceiling(x + r - 1e-6) - me.C0); res.Add(Math.Floor(x - r + 1e-6) - me.C0); };
            Action<LaneSeg> doan = b =>
            {
                double dx = b.X1 - b.X0, dy = b.Y1 - b.Y0, l = Math.Sqrt(dx * dx + dy * dy); if (l < 1 || Math.Abs(dx * me.Nx + dy * me.Ny) / l > Math.Sin(c.In.P.MaxAngleDeg * Math.PI / 180)) return;
                double t0 = -a.X0 * me.Ny + a.Y0 * me.Nx, t1 = -a.X1 * me.Ny + a.Y1 * me.Nx, q0 = -b.X0 * me.Ny + b.Y0 * me.Nx, q1 = -b.X1 * me.Ny + b.Y1 * me.Nx;
                if (Math.Min(Math.Max(t0, t1), Math.Max(q0, q1)) - Math.Max(Math.Min(t0, t1), Math.Min(q0, q1)) < -c.In.MaxShiftMm) return;
                double x0 = b.X0 * me.Nx + b.Y0 * me.Ny, x1 = b.X1 * me.Nx + b.Y1 * me.Ny, r = (a.Outer + b.Outer) / 2 + g; hai((x0 + x1) / 2, r + Math.Abs(x1 - x0) / 2);
            };
            for (int j = 0; j < c.Segs.Count; j++) if (j != i) doan(SegOf(c, s.P, j));
            foreach (var b in c.In.Existing) doan(b);
            foreach (var w in c.In.Shadows) if (!TopLane.SameKnownSystem(w.Sys, a.Sys)) hai(w.X * me.Nx + w.Y * me.Ny, w.R + a.Outer / 2 + c.In.P.RiserGap);
            foreach (var w in c.In.Walls)
                if (Math.Abs(me.Ny) > 0.999) { res.Add(Math.Ceiling(w.V1 + a.Outer / 2 + c.In.WallGapMm) - me.C0); res.Add(Math.Floor(w.V0 - a.Outer / 2 - c.In.WallGapMm) - me.C0); }
                else if (Math.Abs(me.Nx) > 0.999) { res.Add(Math.Ceiling(w.U1 + a.Outer / 2 + c.In.WallGapMm) - me.C0); res.Add(Math.Floor(w.U0 - a.Outer / 2 - c.In.WallGapMm) - me.C0); }
            double max = me.Rt.MaxShiftMm > 0 ? me.Rt.MaxShiftMm : c.In.MaxShiftMm;
            return res.Where(d => Math.Abs(d) <= max + 1e-6).OrderBy(d => Math.Abs(d)).ThenBy(d => d).ToList();
        }

        /// <summary>Mỗi cặp còn vi phạm: vì sao không dời được, cần bao nhiêu và chỗ trống rộng nhất quanh đoạn dời được là bao nhiêu.</summary>
        private static void Report(Ctx c, St s, LaneSolveOut o)
        {
            int n = c.Segs.Count, m = c.In.Existing.Count, k = c.In.Shadows.Count;
            for (int i = 0; i < n; i++)
                for (int j = i + 1; j < c.Cols; j++)
                {
                    if (s.C[i, j] <= 0) continue; if (j >= n + m + k) o.WallHits++;
                    int mv = c.Segs[i].Free ? i : j < n && c.Segs[j].Free ? j : -1;
                    var b = new LaneBlocked { Key = c.Segs[i].Key, Other = j < n ? c.Segs[j].Key : j < n + m ? c.In.Existing[j - n].Key : j < n + m + k ? c.In.Shadows[j - n - m].Key : "wall:" + c.In.Walls[j - n - m - k].Name, Why = mv < 0 ? "both_fixed" : "no_room" };
                    if (mv >= 0) { b.NeedMm = SegOf(c, s.P, mv).Outer + 2 * c.In.P.MinGapMm; b.HaveMm = Widest(c, s, mv); if (b.HaveMm >= b.NeedMm) b.Why = "route_shape"; }   // đủ chỗ mà hình tuyến không cho dời: phải thêm co hoặc đổi tuyến
                    o.Blocked.Add(b);
                }
        }

        private static double Widest(Ctx c, St s, int i)
        {
            var me = c.Segs[i]; var a = SegOf(c, s.P, i); double max = me.Rt.MaxShiftMm > 0 ? me.Rt.MaxShiftMm : c.In.MaxShiftMm, x = me.C0, lo = x - max, hi = x + max; var L = new List<double[]>();
            double t0 = -a.X0 * me.Ny + a.Y0 * me.Nx, t1 = -a.X1 * me.Ny + a.Y1 * me.Nx; if (t0 > t1) { double q = t0; t0 = t1; t1 = q; }
            Action<double, double, double, double> them = (q0, q1, y, r) => { if (Math.Min(t1, Math.Max(q0, q1)) - Math.Max(t0, Math.Min(q0, q1)) >= c.In.P.MinOverlapMm) L.Add(new[] { y - r, y + r }); };
            Action<LaneSeg> doan = b => { double dx = b.X1 - b.X0, dy = b.Y1 - b.Y0, l = Math.Sqrt(dx * dx + dy * dy); if (l < 1 || Math.Abs(dx * me.Nx + dy * me.Ny) / l > Math.Sin(c.In.P.MaxAngleDeg * Math.PI / 180)) return; them(-b.X0 * me.Ny + b.Y0 * me.Nx, -b.X1 * me.Ny + b.Y1 * me.Nx, (b.X0 * me.Nx + b.Y0 * me.Ny + b.X1 * me.Nx + b.Y1 * me.Ny) / 2, b.Outer / 2); };
            for (int j = 0; j < c.Segs.Count; j++) if (j != i) doan(SegOf(c, s.P, j)); foreach (var b in c.In.Existing) doan(b);
            foreach (var w in c.In.Shadows) { string sk; if (TopLane.MeasureShadow(a, w, c.In.P, out sk) == null) continue; double q = -w.X * me.Ny + w.Y * me.Nx; them(q - Math.Max(w.R, 31), q + Math.Max(w.R, 31), w.X * me.Nx + w.Y * me.Ny, w.R); }
            if (Math.Abs(me.Ny) > 0.999 || Math.Abs(me.Nx) > 0.999)
                foreach (var w in c.In.Walls)
                {
                    bool v = Math.Abs(me.Ny) > 0.999; double wu = w.U1 - w.U0, wv = w.V1 - w.V0; if (v ? wu < wv : wv < wu) continue; double f0 = v ? w.V0 : w.U0, f1 = v ? w.V1 : w.U1, s0 = v ? w.U0 : w.V0, s1 = v ? w.U1 : w.V1, t2 = v ? Math.Min(a.X0, a.X1) : Math.Min(a.Y0, a.Y1), t3 = v ? Math.Max(a.X0, a.X1) : Math.Max(a.Y0, a.Y1);
                    if (Math.Min(s1, t3) - Math.Max(s0, t2) < c.In.P.MinOverlapMm) continue; if (f0 >= x) hi = Math.Min(hi, f0); else if (f1 <= x) { lo = Math.Max(lo, f1); }   // chỉ tính chỗ trống bên này tường
                }
            double cur = lo, best = 0; foreach (var z in L.OrderBy(z => z[0])) { if (z[1] <= cur) continue; if (z[0] > hi) break; best = Math.Max(best, z[0] - cur); cur = Math.Max(cur, z[1]); } return Math.Max(best, hi - cur);
        }
    }

    /// <summary>Một đoạn tim đọc từ CAD (xref): mã đoạn, tên tuyến, hệ, DN, đường kính ngoài; A → B là chiều chảy khi FlowKnown.</summary>
    public sealed class CadSeg
    {
        public string Id = "", Route = "", Sys = ""; public double[] A, B; public double OdMm, InsMm, ZMm, DnMm; public bool FlowKnown;
        internal int Va, Vb; internal bool Used;
    }

    /// <summary>
    /// CL-12 — nối đoạn tim CAD thành tuyến cho bộ giải và trả kết quả về đúng mã đoạn, đúng chiều chảy, đúng cỡ.
    /// Đỉnh hai đoạn thì nối; đỉnh từ ba đoạn: cặp thẳng hàng là ống chính, đoạn còn lại là nhánh gắn vào thân. Đoạn thẳng hàng liền nhau gộp một (lấy cỡ lớn nhất).
    /// </summary>
    public sealed class LaneCad
    {
        public readonly List<LaneRoute> Routes = new List<LaneRoute>(); public readonly List<string> Warnings = new List<string>();
        private readonly List<CadSeg> _segs; private readonly List<double[]> _v = new List<double[]>(); private readonly List<string> _vs = new List<string>();
        private readonly Dictionary<string, int[]> _at = new Dictionary<string, int[]>(StringComparer.Ordinal);   // mã đoạn → (tuyến, đoạn gộp)
        private readonly List<List<int>> _pv = new List<List<int>>();                                              // đỉnh của từng tuyến

        public LaneCad(List<CadSeg> segs, double snapMm)
        {
            _segs = segs;
            foreach (var s in segs) { s.Va = Vert(s.A, s.Sys, snapMm); s.Vb = Vert(s.B, s.Sys, snapMm); }
            // Đầu ống chạm thân ống cùng hệ (lệch tới snap): kéo đúng lên tim, để bộ giải nhận ra tê.
            for (int k = 0; k < _v.Count; k++)
                foreach (var s in segs.Where(x => x.Sys == _vs[k] && x.Va != k && x.Vb != k))
                {
                    double[] a = _v[s.Va], b = _v[s.Vb]; double dx = b[0] - a[0], dy = b[1] - a[1], l2 = dx * dx + dy * dy; if (l2 < 1) continue; double t = ((_v[k][0] - a[0]) * dx + (_v[k][1] - a[1]) * dy) / l2; if (t <= 0 || t >= 1) continue;
                    double qx = a[0] + t * dx, qy = a[1] + t * dy, off = Math.Sqrt((qx - _v[k][0]) * (qx - _v[k][0]) + (qy - _v[k][1]) * (qy - _v[k][1])); if (off <= snapMm) { _v[k][0] = qx; _v[k][1] = qy; break; }
                }
            var inc = new Dictionary<int, List<CadSeg>>(); foreach (var s in segs) { if (s.Va == s.Vb) { s.Used = true; Warnings.Add("Bỏ đoạn " + s.Id + ": ngắn hơn dung sai bắt điểm."); continue; } Add(inc, s.Va, s); Add(inc, s.Vb, s); }
            foreach (var seed in segs)
            {
                if (seed.Used) continue; seed.Used = true; var line = new List<CadSeg> { seed }; var vs = new List<int> { seed.Va, seed.Vb };
                for (CadSeg n; (n = Next(inc, vs[vs.Count - 1], line[line.Count - 1])) != null;) { n.Used = true; line.Add(n); vs.Add(n.Va == vs[vs.Count - 1] ? n.Vb : n.Va); }
                for (CadSeg n; (n = Next(inc, vs[0], line[0])) != null;) { n.Used = true; line.Insert(0, n); vs.Insert(0, n.Va == vs[0] ? n.Vb : n.Va); }
                int fwd = 0; for (int i = 0; i < line.Count; i++) if (line[i].FlowKnown) fwd += line[i].Va == vs[i] ? 1 : -1;
                if (fwd < 0) { line.Reverse(); vs.Reverse(); }
                Emit(line, vs);
            }
        }

        private int Vert(double[] p, string sys, double snap)
        {
            for (int k = 0; k < _v.Count; k++) if (_vs[k] == sys && Math.Abs(_v[k][0] - p[0]) <= snap && Math.Abs(_v[k][1] - p[1]) <= snap) return k;
            _v.Add(new[] { p[0], p[1] }); _vs.Add(sys); return _v.Count - 1;
        }

        private static void Add(Dictionary<int, List<CadSeg>> m, int k, CadSeg s) { List<CadSeg> l; if (!m.TryGetValue(k, out l)) m[k] = l = new List<CadSeg>(); l.Add(s); }

        private double[] Dir(CadSeg s, int from) { double[] a = _v[from], b = _v[s.Va == from ? s.Vb : s.Va]; double l = Math.Sqrt((b[0] - a[0]) * (b[0] - a[0]) + (b[1] - a[1]) * (b[1] - a[1])); return new[] { (b[0] - a[0]) / l, (b[1] - a[1]) / l }; }

        private bool Straight(CadSeg a, CadSeg b, int at) { double[] x = Dir(a, at), y = Dir(b, at); return x[0] * y[0] + x[1] * y[1] < -0.999; }

        private CadSeg Next(Dictionary<int, List<CadSeg>> inc, int v, CadSeg last)
        {
            var l = inc[v]; if (l.Count == 2) { var o = l[0] == last ? l[1] : l[0]; return o.Used ? null : o; }
            return l.Count < 2 ? null : l.FirstOrDefault(o => o != last && !o.Used && Straight(last, o, v));   // CL-12: qua tê chỉ đi thẳng
        }

        private void Emit(List<CadSeg> line, List<int> vs)
        {
            int no = Routes.Count(q => q.Sys == line[0].Sys) + 1; var r = new LaneRoute { Name = line[0].Sys + "~" + no, Sys = line[0].Sys, OdMm = line.Max(x => x.OdMm), InsMm = line.Max(x => x.InsMm), ZMm = line[0].ZMm }; var od = new List<double>(); var pv = new List<int> { vs[0] };
            for (int i = 0; i < line.Count; i++)
            {
                bool merge = i > 0 && Straight(line[i - 1], line[i], vs[i]);
                if (merge) { od[od.Count - 1] = Math.Max(od[od.Count - 1], line[i].OdMm); pv[pv.Count - 1] = vs[i + 1]; } else { od.Add(line[i].OdMm); pv.Add(vs[i + 1]); }
                _at[line[i].Id] = new[] { Routes.Count, od.Count - 1 };
            }
            foreach (int k in pv) r.Points.Add(new[] { _v[k][0], _v[k][1] }); r.SegOd = od.ToArray(); Routes.Add(r); _pv.Add(pv);
        }

        public string KeyOf(string id) { int[] a; return _at.TryGetValue(id, out a) ? Routes[a[0]].Name + "#" + a[1] : null; }

        /// <summary>Hai đầu mới của một đoạn CAD, giữ A → B. solved: tuyến do bộ giải trả về, cùng thứ tự với Routes.</summary>
        public bool Map(string id, LaneSolveOut solved, out double[] a, out double[] b)
        {
            a = b = null; int[] w; var s = _segs.FirstOrDefault(x => x.Id == id); if (s == null || !_at.TryGetValue(id, out w)) return false;
            a = Point(s.Va, w, solved); b = Point(s.Vb, w, solved); return true;
        }

        private double[] Point(int v, int[] w, LaneSolveOut solved)
        {
            var e = solved.Ends[Routes[w[0]].Name + "#" + w[1]]; int i = _pv[w[0]].IndexOf(v); if (i == w[1]) return new[] { e[0], e[1] }; if (i == w[1] + 1) return new[] { e[2], e[3] };
            for (int r = 0; r < _pv.Count; r++)   // tê: đi theo đầu nhánh
            {
                if (r == w[0]) continue; var sp = solved.Routes[r].Points; if (_pv[r][0] == v) return sp[0]; if (_pv[r][_pv[r].Count - 1] == v) return sp[sp.Count - 1];
            }
            double[] o0 = Routes[w[0]].Points[w[1]], o1 = Routes[w[0]].Points[w[1] + 1]; double dx = o1[0] - o0[0], dy = o1[1] - o0[1], l = Math.Sqrt(dx * dx + dy * dy), nx = -dy / l, ny = dx / l, d = (e[0] - o0[0]) * nx + (e[1] - o0[1]) * ny;
            return new[] { Math.Round(_v[v][0] + nx * d, 1), Math.Round(_v[v][1] + ny * d, 1) };
        }
    }

    // ═══════════════════════════════════════════════════════════════════════════════════════
    //  CL-13 · số ít né số nhiều (DecideSite) và bộ giải VÒNG (LoopSolver) — loop_plan 14.17, loop_apply 14.21
    //
    //  Bộ giải vòng dựng một mạng tuyến trong bộ nhớ (đoạn thẳng thật, phủ bì, hệ, nối trực tiếp, kết cấu) rồi lặp:
    //   quét CẢ mạng → gom các cặp va thành CỤM theo tuyến cắt qua (CL-02) → chọn cụm nặng nhất → chọn bên nhường (CL-13) → lập cầu bằng đúng ClashRules.Plan (CL-01..CL-06)
    //   → cập nhật hình học trong bộ nhớ → quét lại cả mạng. Mỗi vòng sửa một cụm. Một vòng chỉ được nhận khi số va GIẢM hẳn; không thì lùi, thử cách khác (hướng ngược, bên kia),
    //   hết cách thì dừng và nêu lý do. Mỗi tuyến chỉ có một cầu (CL-03) nên số bước hữu hạn; trạng thái lặp lại cũng bị bắt (LoopGuard) như một chốt phòng thủ.
    //  Mỗi bước trả ra là tham số gọi thẳng op reroute (element_id, direction, yield_to_ids, ignore_ids, ...): bước nào bộ giải lập, reroute dựng lại đúng như thế.
    //  Không chạm Revit, không Newtonsoft: biên dịch bằng csc + System.dll như phần còn lại của ClashRules.cs.
    // ═══════════════════════════════════════════════════════════════════════════════════════

    /// <summary>Một bên của chỗ giao: một tuyến thẳng.</summary>
    public sealed class SiteParty
    {
        public string Key = ""; public PartyIn Party;
        /// <summary>Số cặp đổi cao độ còn được dựng trên tuyến này (CL-03). 0 = đã dùng hết nên không nhường được nữa.</summary>
        public int PairsLeft = 1;
        /// <summary>Số lần đổi cao độ nếu tuyến này nhường chỗ giao: một cầu là hai lần.</summary>
        public int Changes = 2;
    }

    public sealed class SitePairVerdict { public string KeyB = "", Mover = "", Reason = "", TieBreak; }

    public sealed class SiteVerdict
    {
        /// <summary>a (A bắc một cầu qua cả cụm) · b (từng tuyến trong cụm bắc cầu qua A) · split (theo từng tuyến, xem Pairs) · none (không bên nào nhường được)</summary>
        public string Mover = "none";
        /// <summary>structure_fixed · only_movable · count · rank · rank_equal · no_mover · structure_vs_fixed · no_other_route</summary>
        public string Reason = "", TieBreak;
        /// <summary>Số tuyến mỗi bên, và tổng số lần đổi cao độ nếu bên đó nhường.</summary>
        public int RoutesA, RoutesB, ChangesA, ChangesB;
        /// <summary>true khi luật đếm được xét (bật, hai bên đều nhường được, số lần đổi khác nhau).</summary>
        public bool CountEvaluated;
        /// <summary>Vì sao luật đếm không quyết: off · equal · margin · large_duct_protect. null khi nó quyết hoặc chưa tới bước đó.</summary>
        public string CountSkip;
        public readonly List<SitePairVerdict> Pairs = new List<SitePairVerdict>();
    }

    /// <summary>Một tuyến thẳng của mạng: đường tim đầu → cuối, phủ bì (đã gồm bảo ôn), hệ, các tuyến nối trực tiếp. Thiết bị có Box thay cho đường tim.</summary>
    public sealed class LoopNode
    {
        public string Key = "", Kind = ClashKinds.Pipe, Cat = "", Label = "";
        /// <summary>Id phần tử đại diện (đưa vào element_id của reroute); ElementIds là mọi đoạn của tuyến.</summary>
        public long Id;
        public readonly List<long> ElementIds = new List<long>();
        public SysInfo Sys; public double SizeMm;
        /// <summary>Dựng được bằng reroute: tuyến ngang thẳng, không ghim, không thuộc group, không phải thiết bị.</summary>
        public bool Movable;
        /// <summary>Số cặp đổi cao độ đã có trên tuyến (CL-03); ≥ 1 nghĩa là hết ngân sách.</summary>
        public int PairsUsed;
        public double X0, Y0, Z0, X1, Y1, Z1, W, H;
        /// <summary>Thiết bị: hộp minX, minY, minZ, maxX, maxY, maxZ (mm).</summary>
        public double[] Box;
        public readonly HashSet<string> Links = new HashSet<string>(StringComparer.Ordinal);
        public double Len { get { return Math.Sqrt((X1 - X0) * (X1 - X0) + (Y1 - Y0) * (Y1 - Y0)); } }
        public PartyIn Party() { return new PartyIn { Id = Id, Sys = Sys, SizeMm = SizeMm, Movable = Movable }; }
    }

    /// <summary>Kết cấu dạng hộp song song trục (dùng khi không có hàm chiếu riêng).</summary>
    public sealed class LoopStruct { public string Id = "", Kind = ClashKinds.Slab; public double[] Box; }

    public sealed class LoopIn
    {
        public readonly List<LoopNode> Nodes = new List<LoopNode>();
        public readonly List<LoopStruct> Structure = new List<LoopStruct>();
        /// <summary>Chiếu kết cấu lên một tuyến (S, Z). null = chiếu từ Structure.</summary>
        public Func<LoopNode, List<Obs>> StructFor;
        /// <summary>Khe đứng, khe ngang yêu cầu giữa hai tuyến. null = hằng DefaultReqV, DefaultReqS.</summary>
        public Func<LoopNode, LoopNode, double> ReqV, ReqS;
        public double DefaultReqV = 100, DefaultReqS = 50;
        public ClashParams P = new ClashParams();
        /// <summary>Chặn an toàn, không phải giới hạn thiết kế: số vòng nhiều hơn số cặp va thì không thể xảy ra.</summary>
        public int MaxRounds = 500;
    }

    public sealed class LoopClashRow
    {
        /// <summary>mep: Key = "A|B" theo thứ tự nút; struct: Key = "A|mã kết cấu".</summary>
        public string Key = "", A = "", B = "", Type = "mep", Mode = "";
        public double Gap, Required, Short;
    }

    public sealed class LoopStepOut
    {
        public int N, Round, ClashesBefore, ClashesAfter;
        public string NodeKey = "", Dir = "", Role = "", Option = "";
        public long ElementId;
        public double LevelMm, DzMm, FromMm, ToMm, AngleDeg, RunMm, SideMarginMm;
        public readonly List<string> Covers = new List<string>(), YieldToKeys = new List<string>(), IgnoreKeys = new List<string>(), Resolved = new List<string>(), Introduced = new List<string>();
        public readonly List<long> YieldToIds = new List<long>(), IgnoreIds = new List<long>();
    }

    public sealed class LoopTried
    {
        public int Round, Before, After;
        public string Cluster = "", Option = "", Node = "", Dir = "", Result = "", Why = "";
        public readonly List<string> Introduced = new List<string>();
    }

    public sealed class LoopRoundOut
    {
        public int N, ClashesBefore, ClashesAfter, Routes;
        public string A = "", Option = "";
        public readonly List<string> Members = new List<string>(), StructIds = new List<string>();
        public SiteVerdict Verdict;
        public readonly List<LoopStepOut> Steps = new List<LoopStepOut>();
        public readonly List<LoopTried> Tried = new List<LoopTried>();
    }

    public sealed class LoopUnsolved
    {
        public string Key = "", A = "", B = "", Type = "", Mode = "", Cause = "", Why = "";
        public double Gap, Required, Short;
    }

    public sealed class LoopOut
    {
        /// <summary>clear (không có va) · solved · partial (giảm nhưng còn) · not_solved (không giảm được)</summary>
        public string Status = "clear";
        /// <summary>nothing · solved · no_progress · blocked · cycle · safety_cap</summary>
        public string StopReason = "nothing";
        public int ClashesBefore, ClashesAfter, IntroducedTotal;
        public readonly List<LoopRoundOut> Rounds = new List<LoopRoundOut>();
        public readonly List<LoopStepOut> Steps = new List<LoopStepOut>();
        public readonly List<LoopUnsolved> Unsolved = new List<LoopUnsolved>();
        /// <summary>Các lần thử ở lượt cuối cùng không nhận được gì (lý do dừng).</summary>
        public readonly List<LoopTried> FinalTried = new List<LoopTried>();
        public readonly List<string> Warnings = new List<string>();
    }

    /// <summary>Hai chốt dừng của bộ giải vòng: trạng thái lặp lại, và số va không giảm.</summary>
    public sealed class LoopGuard
    {
        private readonly HashSet<string> _seen = new HashSet<string>(StringComparer.Ordinal);
        /// <summary>true nếu trạng thái chưa từng gặp (ghi nhớ nó); false nếu đã gặp: bộ giải đang đi vòng quanh.</summary>
        public bool Visit(string stateKey) { return _seen.Add(stateKey); }
        /// <summary>Một bước chỉ được nhận khi số va GIẢM hẳn (bằng nhau là đổi chỗ va, không phải giải).</summary>
        public static bool Improved(int before, int after) { return after < before; }
    }

    public static class LoopSolver
    {
        /// <summary>Mỗi tuyến một cặp đổi cao độ (CL-03): reroute chỉ dựng một cầu cho một tuyến.</summary>
        public const int PairsPerRun = 1;

        public static LoopOut Solve(LoopIn input) { return new Engine(input).Run(); }

        /// <summary>Chỉ quét: mọi cặp va trong mạng hiện tại (dùng để đếm lại bằng hình học thật sau mỗi bước ghi).</summary>
        public static List<LoopClashRow> Scan(LoopIn input) { return new Engine(input).ScanNow(); }

        private sealed class PairRes { public bool Viol; public double Gap, Req, Short; public string Mode = ""; }
        private static readonly PairRes NoPair = new PairRes();

        private sealed class Geom
        {
            public Seg[] Pieces = new Seg[0]; public int Ver, Pairs; public string Sig = "";
            public double MinX, MinY, MinZ, MaxX, MaxY, MaxZ;
        }

        private sealed class Cluster
        {
            public LoopNode A; public bool Up; public double Shortfall;
            public readonly List<string> Members = new List<string>(), StructIds = new List<string>(), Others = new List<string>();
            public int Weight { get { return Members.Count + StructIds.Count; } }
        }

        private sealed class StepReq { public LoopNode Node; public HashSet<string> Forced = new HashSet<string>(StringComparer.Ordinal), Ignored = new HashSet<string>(StringComparer.Ordinal); public string Role = ""; }
        private sealed class Option { public string Name = ""; public readonly List<StepReq> Reqs = new List<StepReq>(); }

        private sealed class Engine
        {
            private const double Prefilter = 1500;
            private readonly LoopIn _in; private readonly ClashParams _p;
            private readonly List<LoopNode> _nodes; private readonly Dictionary<string, LoopNode> _by = new Dictionary<string, LoopNode>(StringComparer.Ordinal);
            private Dictionary<string, Geom> _g = new Dictionary<string, Geom>(StringComparer.Ordinal);
            private readonly Dictionary<string, List<Obs>> _struct = new Dictionary<string, List<Obs>>(StringComparer.Ordinal);
            private readonly Dictionary<long, PairRes> _pairCache = new Dictionary<long, PairRes>();
            private readonly Dictionary<string, string> _why = new Dictionary<string, string>(StringComparer.Ordinal), _whyNode = new Dictionary<string, string>(StringComparer.Ordinal);
            private readonly LoopGuard _guard = new LoopGuard();
            private int _ver;

            public Engine(LoopIn input)
            {
                if (input == null) throw new ArgumentException("LoopSolver: thiếu đầu vào.");
                _in = input; _p = input.P ?? new ClashParams(); _nodes = input.Nodes.ToList();
                foreach (var n in _nodes)
                {
                    if (string.IsNullOrEmpty(n.Key) || _by.ContainsKey(n.Key)) throw new ArgumentException("LoopSolver: khoá tuyến rỗng hoặc trùng: '" + n.Key + "'.");
                    _by[n.Key] = n; _g[n.Key] = BaseGeom(n);
                }
            }

            // ── Hình học ──────────────────────────────────────────────────────────────────────────
            private static string Sg(Seg s) { return ClashRules.F(s.X0) + "," + ClashRules.F(s.Y0) + "," + ClashRules.F(s.Z0) + ">" + ClashRules.F(s.X1) + "," + ClashRules.F(s.Y1) + "," + ClashRules.F(s.Z1); }

            private Geom MakeGeom(Seg[] pieces, int pairs, bool isBase)
            {
                var g = new Geom { Pieces = pieces, Pairs = pairs, Ver = ++_ver, Sig = isBase ? "" : string.Join(";", pieces.Select(Sg)) };
                g.MinX = g.MinY = g.MinZ = double.MaxValue; g.MaxX = g.MaxY = g.MaxZ = double.MinValue;
                foreach (var s in pieces)
                {
                    g.MinX = Math.Min(g.MinX, Math.Min(s.X0, s.X1) - s.W / 2); g.MaxX = Math.Max(g.MaxX, Math.Max(s.X0, s.X1) + s.W / 2);
                    g.MinY = Math.Min(g.MinY, Math.Min(s.Y0, s.Y1) - s.W / 2); g.MaxY = Math.Max(g.MaxY, Math.Max(s.Y0, s.Y1) + s.W / 2);
                    g.MinZ = Math.Min(g.MinZ, Math.Min(s.Z0, s.Z1) - s.H / 2); g.MaxZ = Math.Max(g.MaxZ, Math.Max(s.Z0, s.Z1) + s.H / 2);
                }
                return g;
            }

            private Geom BaseGeom(LoopNode n)
            {
                if (n.Box != null)
                {
                    var g = new Geom { Ver = ++_ver, Pairs = n.PairsUsed, MinX = n.Box[0], MinY = n.Box[1], MinZ = n.Box[2], MaxX = n.Box[3], MaxY = n.Box[4], MaxZ = n.Box[5] };
                    return g;
                }
                return MakeGeom(new[] { new Seg(n.X0, n.Y0, n.Z0, n.X1, n.Y1, n.Z1, n.W, n.H) }, n.PairsUsed, true);
            }

            private string StateKey()
            {
                return string.Join("|", _g.Where(kv => kv.Value.Sig.Length > 0).OrderBy(kv => kv.Key, StringComparer.Ordinal).Select(kv => kv.Key + "=" + kv.Value.Sig));
            }

            private double ReqV(LoopNode a, LoopNode b) { return _in.ReqV != null ? _in.ReqV(a, b) : _in.DefaultReqV; }
            private double ReqS(LoopNode a, LoopNode b) { return _in.ReqS != null ? _in.ReqS(a, b) : _in.DefaultReqS; }

            // ── Quét cả mạng ──────────────────────────────────────────────────────────────────────
            public List<LoopClashRow> ScanNow() { return Scan(); }

            private PairRes PairOf(LoopNode a, LoopNode b, Geom ga, Geom gb)
            {
                long ck = ((long)ga.Ver << 32) | (uint)gb.Ver; PairRes res;
                if (_pairCache.TryGetValue(ck, out res)) return res;
                res = ComputePair(a, ga, b, gb); _pairCache[ck] = res; return res;
            }

            private PairRes ComputePair(LoopNode a, Geom ga, LoopNode b, Geom gb)
            {
                if (a.Box != null && b.Box != null) return NoPair;
                double reqV = ReqV(a, b), reqS = ReqS(a, b); PairRes best = null;
                Action<PairMeasure> take = m =>
                {
                    var j = ClashRules.Judge(m, reqV, reqS); if (!j.Violation) return;
                    if (best == null || j.Short > best.Short) best = new PairRes { Viol = true, Gap = m.Gap, Req = j.Required, Short = j.Short, Mode = m.Mode };
                };
                if (a.Box != null || b.Box != null)
                {
                    var box = a.Box ?? b.Box; var line = a.Box != null ? gb : ga;
                    foreach (var s in line.Pieces) take(ClashRules.MeasureBox(s, box[0], box[1], box[2], box[3], box[4], box[5]));
                }
                else foreach (var sa in ga.Pieces) foreach (var sb in gb.Pieces) take(ClashRules.Measure(sa, sb));
                return best ?? NoPair;
            }

            private List<Obs> StructOf(LoopNode n)
            {
                List<Obs> l; if (_struct.TryGetValue(n.Key, out l)) return l;
                l = new List<Obs>();
                if (n.Box == null && n.Len >= 1)
                {
                    if (_in.StructFor != null) l = _in.StructFor(n) ?? new List<Obs>();
                    else
                        foreach (var st in _in.Structure)
                        {
                            double s0, s1, lmin, lmax;
                            if (st.Box == null || !ClashRules.SIntervalRect(n.X0, n.Y0, n.X1, n.Y1, n.W, st.Box[0], st.Box[1], st.Box[3], st.Box[4], out s0, out s1, out lmin, out lmax)) continue;
                            double zmid = (n.Z0 + n.Z1) / 2;
                            l.Add(new Obs { Id = "S:" + st.Id, Name = st.Id, Kind = st.Kind, S0 = s0, S1 = s1, ZBot = st.Box[2], ZTop = st.Box[5], LatMin = lmin, LatMax = lmax, Pass = (st.Box[2] + st.Box[5]) / 2 >= zmid ? "under" : "over" });
                        }
                }
                _struct[n.Key] = l; return l;
            }

            private List<LoopClashRow> StructRows(LoopNode n)
            {
                var rows = new List<LoopClashRow>(); var obs = StructOf(n); if (obs.Count == 0) return rows;
                var g = _g[n.Key]; double len = n.Len, ux = (n.X1 - n.X0) / len, uy = (n.Y1 - n.Y0) / len;
                foreach (var o in obs)
                {
                    LoopClashRow worst = null;
                    foreach (var s in g.Pieces)
                    {
                        double a0 = (s.X0 - n.X0) * ux + (s.Y0 - n.Y0) * uy, a1 = (s.X1 - n.X0) * ux + (s.Y1 - n.Y0) * uy, lo = Math.Min(a0, a1), hi = Math.Max(a0, a1);
                        if (!(o.S1 > lo && o.S0 < hi)) continue;
                        double zlo = Math.Min(s.Z0, s.Z1) - s.H / 2, zhi = Math.Max(s.Z0, s.Z1) + s.H / 2;
                        if (!ClashRules.Conflicts(o, zlo, zhi, _p)) continue;
                        double req = ClashRules.ReqOf(o, _p), gap = o.ZBot >= zhi ? o.ZBot - zhi : o.ZTop <= zlo ? zlo - o.ZTop : -Math.Min(zhi - o.ZBot, o.ZTop - zlo);
                        var row = new LoopClashRow { Key = n.Key + "|" + o.Id, A = n.Key, B = o.Id, Type = "struct", Mode = gap < 0 ? "touch" : "vertical", Gap = gap, Required = req, Short = req - gap };
                        if (worst == null || row.Short > worst.Short) worst = row;
                    }
                    if (worst != null) rows.Add(worst);
                }
                return rows;
            }

            private List<LoopClashRow> Scan()
            {
                var rows = new List<LoopClashRow>(); int cnt = _nodes.Count; var gs = new Geom[cnt];
                for (int i = 0; i < cnt; i++) gs[i] = _g[_nodes[i].Key];
                for (int i = 0; i < cnt; i++)
                    for (int j = i + 1; j < cnt; j++)
                    {
                        Geom ga = gs[i], gb = gs[j];
                        if (ga.MaxX + Prefilter < gb.MinX || gb.MaxX + Prefilter < ga.MinX || ga.MaxY + Prefilter < gb.MinY || gb.MaxY + Prefilter < ga.MinY || ga.MaxZ + Prefilter < gb.MinZ || gb.MaxZ + Prefilter < ga.MinZ) continue;   // xa nhau quá mọi khe yêu cầu
                        LoopNode a = _nodes[i], b = _nodes[j];
                        if (a.Links.Contains(b.Key) || b.Links.Contains(a.Key)) continue;   // nối trực tiếp: không tính va
                        var r = PairOf(a, b, ga, gb); if (!r.Viol) continue;
                        rows.Add(new LoopClashRow { Key = a.Key + "|" + b.Key, A = a.Key, B = b.Key, Type = "mep", Mode = r.Mode, Gap = r.Gap, Required = r.Req, Short = r.Short });
                    }
                foreach (var n in _nodes) if (n.Box == null && n.Len >= 1) rows.AddRange(StructRows(n));
                return rows.OrderBy(r => r.Key, StringComparer.Ordinal).ToList();
            }

            private static bool Clashing(IEnumerable<LoopClashRow> rows, string a, string b) { return rows.Any(r => r.Type == "mep" && ((r.A == a && r.B == b) || (r.A == b && r.B == a))); }

            // ── Bên nhường, ngân sách, chiếu vật cản ──────────────────────────────────────────────
            private bool CanBridge(LoopNode x) { return x.Movable && x.Box == null && x.Len >= 1 && _g[x.Key].Pairs < PairsPerRun && ClashRules.CanYield(x.Party()); }

            private SiteParty SiteOf(LoopNode x) { return new SiteParty { Key = x.Key, Party = x.Party(), PairsLeft = x.Box == null && x.Len >= 1 ? Math.Max(0, PairsPerRun - _g[x.Key].Pairs) : 0 }; }

            private void AddObstacles(RunIn r, LoopNode x, LoopNode q)
            {
                double reqV = ReqV(x, q), reqS = ReqS(x, q), s0, s1, lmin, lmax;
                if (q.Box != null)
                {
                    if (ClashRules.SIntervalRect(x.X0, x.Y0, x.X1, x.Y1, x.W, q.Box[0], q.Box[1], q.Box[3], q.Box[4], out s0, out s1, out lmin, out lmax))
                        r.Obstacles.Add(new Obs { Id = "M" + q.Key, Name = q.Key, Kind = ClashKinds.Mep, S0 = s0, S1 = s1, ZBot = q.Box[2], ZTop = q.Box[5], Req = reqV, LatMin = lmin, LatMax = lmax, SideReq = reqS });
                    return;
                }
                var gp = _g[q.Key];
                for (int i = 0; i < gp.Pieces.Length; i++)
                {
                    var ps = gp.Pieces[i];
                    if (!ClashRules.SIntervalSeg(x.X0, x.Y0, x.X1, x.Y1, x.W, ps.X0, ps.Y0, ps.X1, ps.Y1, ps.W, out s0, out s1, out lmin, out lmax)) continue;
                    double zb = double.MaxValue, zt = double.MinValue; int n = (int)Math.Max(2, Math.Ceiling(ps.Length / 50));
                    for (int j = 0; j <= n; j++)
                    {
                        double t = (double)j / n, px = ps.X0 + t * (ps.X1 - ps.X0), py = ps.Y0 + t * (ps.Y1 - ps.Y0), pz = ps.Z0 + t * (ps.Z1 - ps.Z0);
                        if (ClashRules.PointSegDist2D(px, py, x.X0, x.Y0, x.X1, x.Y1) > (x.W + ps.W) / 2 + 1) continue;
                        zb = Math.Min(zb, pz - ps.H / 2); zt = Math.Max(zt, pz + ps.H / 2);
                    }
                    if (zb > zt) { zb = Math.Min(ps.Z0, ps.Z1) - ps.H / 2; zt = Math.Max(ps.Z0, ps.Z1) + ps.H / 2; }
                    r.Obstacles.Add(new Obs { Id = "M" + q.Key + "." + i, Name = q.Key, Kind = ClashKinds.Mep, S0 = s0, S1 = s1, ZBot = zb, ZTop = zt, Req = reqV, LatMin = lmin, LatMax = lmax, SideReq = reqS });
                }
            }

            /// <summary>RunIn của tuyến x đúng như MepObstacles của reroute dựng: vật cản MEP là bên mà x phải nhường (CL-01) cộng yield_to_ids, trừ ignore_ids; kết cấu luôn có.</summary>
            private RunIn BuildRun(LoopNode x, ISet<string> forced, ISet<string> ignored)
            {
                var r = new RunIn { Name = x.Key, Length = x.Len, Z0 = (x.Z0 + x.Z1) / 2, W = x.W, H = x.H, Sys = x.Sys }; var party = x.Party();
                double hw = x.W / 2, bx0 = Math.Min(x.X0, x.X1) - hw, bx1 = Math.Max(x.X0, x.X1) + hw, by0 = Math.Min(x.Y0, x.Y1) - hw, by1 = Math.Max(x.Y0, x.Y1) + hw;
                foreach (var q in _nodes)
                {
                    if (q == x || x.Links.Contains(q.Key) || q.Links.Contains(x.Key)) continue;
                    var gq = _g[q.Key]; if (gq.MaxX < bx0 || gq.MinX > bx1 || gq.MaxY < by0 || gq.MinY > by1) continue;   // không chồng nhau trên mặt bằng: không thể là vật cản (khỏi lấy mẫu dọc tuyến)
                    if (ignored != null && ignored.Contains(q.Key)) continue;
                    bool force = forced != null && forced.Contains(q.Key);
                    if (!force && ClashRules.Yielder(party, q.Party()).Mover == "b") continue;   // bên kia nhường tuyến này (CL-01): giữ nguyên
                    AddObstacles(r, x, q);
                }
                r.Obstacles.AddRange(StructOf(x));
                return r;
            }

            private ClashParams StepParams()
            {
                var p = _p.Clone(); p.MaxPairs = PairsPerRun; p.AllowShift = false;   // CL-03: một cầu; reroute chưa dựng được "chuyển cả đoạn"
                return p;
            }

            private IEnumerable<string> PartnersOf(IEnumerable<LoopClashRow> rows, string key)
            {
                foreach (var r in rows) { if (r.Type != "mep") continue; if (r.A == key) yield return r.B; else if (r.B == key) yield return r.A; }
            }

            // ── Cụm ───────────────────────────────────────────────────────────────────────────────
            private List<Cluster> BuildClusters(List<LoopClashRow> rows)
            {
                var res = new List<Cluster>();
                foreach (var x in _nodes)
                {
                    if (!CanBridge(x)) continue;
                    var partners = new HashSet<string>(PartnersOf(rows, x.Key), StringComparer.Ordinal);
                    var structHit = new HashSet<string>(rows.Where(r => r.Type == "struct" && r.A == x.Key).Select(r => r.B), StringComparer.Ordinal);
                    if (partners.Count == 0 && structHit.Count == 0) continue;
                    var p = StepParams(); var run = BuildRun(x, partners, null); double halfH = run.H / 2;   // ép mọi đối tác đang va: luật đếm phải thấy cả cụm, kể cả bên mà hạng CL-01 nói A không nhường
                    var hits = run.Obstacles.Where(o => (o.Kind == ClashKinds.Mep ? partners.Contains(o.Name) : structHit.Contains(o.Id)) && ClashRules.Conflicts(o, run.Z0 - halfH, run.Z0 + halfH, p)).ToList();
                    if (hits.Count == 0) continue;   // va nhưng không chồng nhau trên mặt bằng (khe ngang thiếu): bắc cầu không giải được
                    var gUp = ClashRules.BuildGroups(run, p, hits, true); var gDown = ClashRules.BuildGroups(run, p, hits, false);
                    double dzUp = gUp.Sum(g => g.Dz), dzDown = gDown.Sum(g => g.Dz);
                    bool wantUp = run.Z0 >= (hits.Min(h => h.ZBot) + hits.Max(h => h.ZTop)) / 2;   // thói quen của ClashRules.Plan
                    bool up = p.Direction == "up" || (p.Direction != "down" && (gUp.Count != gDown.Count ? gUp.Count < gDown.Count : Math.Abs(dzUp - dzDown) > 0.5 ? dzUp < dzDown : wantUp));
                    foreach (var g in up ? gUp : gDown)
                    {
                        var c = new Cluster { A = x, Up = up };
                        foreach (var o in g.Members)
                        {
                            if (o.Kind == ClashKinds.Mep) { if (!c.Members.Contains(o.Name)) c.Members.Add(o.Name); }
                            else if (!c.StructIds.Contains(o.Id)) c.StructIds.Add(o.Id);
                        }
                        foreach (var k in partners) if (!c.Members.Contains(k)) c.Others.Add(k);
                        c.Shortfall = rows.Where(r => (r.Type == "mep" && ((r.A == x.Key && c.Members.Contains(r.B)) || (r.B == x.Key && c.Members.Contains(r.A)))) || (r.Type == "struct" && r.A == x.Key && c.StructIds.Contains(r.B))).Sum(r => r.Short);
                        res.Add(c);
                    }
                }
                var order = new Dictionary<string, int>(StringComparer.Ordinal); for (int i = 0; i < _nodes.Count; i++) order[_nodes[i].Key] = i;
                return res.OrderByDescending(c => c.Weight).ThenByDescending(c => c.Members.Count).ThenByDescending(c => c.Shortfall).ThenBy(c => order[c.A.Key]).ToList();
            }

            private static string Label(Cluster c) { return c.A.Key + "×" + string.Join("+", c.Members.Concat(c.StructIds)); }

            private List<Option> OptionsFor(Cluster cl, SiteVerdict v, List<LoopClashRow> rows)
            {
                var list = new List<Option>(); var a = cl.A; bool canA = ClashRules.CanYieldHere(SiteOf(a));
                Func<IEnumerable<string>, IEnumerable<string>, Option> optA = (forced, ignored) =>
                {
                    var o = new Option { Name = "a" }; var rq = new StepReq { Node = a, Role = "few" };
                    foreach (var k in forced) rq.Forced.Add(k); foreach (var k in ignored) rq.Ignored.Add(k); o.Reqs.Add(rq); return o;
                };
                Func<IEnumerable<string>, Option> optB = members =>
                {
                    var o = new Option { Name = "b" };
                    foreach (var k in members)
                    {
                        var m = _by[k]; if (!ClashRules.CanYieldHere(SiteOf(m))) continue;
                        var rq = new StepReq { Node = m, Role = "many" }; rq.Forced.Add(a.Key);
                        foreach (var q in PartnersOf(rows, k)) if (q != a.Key) rq.Ignored.Add(q);
                        o.Reqs.Add(rq);
                    }
                    return o;
                };
                var allA = optA(cl.Members, cl.Others); var allB = optB(cl.Members);
                bool bAllowed = cl.StructIds.Count == 0 && allB.Reqs.Count > 0;   // kết cấu không nhường: các tuyến trong cụm nhường cũng không gỡ được A khỏi kết cấu
                switch (v.Mover)
                {
                    case "a": list.Add(allA); if (bAllowed) list.Add(allB); break;
                    case "b": list.Add(allB); if (canA) list.Add(allA); break;
                    case "split":
                        var sa = v.Pairs.Where(x => x.Mover == "a").Select(x => x.KeyB).ToList(); var sb = v.Pairs.Where(x => x.Mover == "b").Select(x => x.KeyB).ToList();
                        var sp = optA(sa, cl.Others.Concat(sb)); sp.Name = "split"; var spb = optB(sb); sp.Reqs.AddRange(spb.Reqs); list.Add(sp);
                        if (canA) list.Add(allA); if (bAllowed) list.Add(allB); break;
                }
                return list.Where(o => o.Reqs.Count > 0).ToList();
            }

            // ── Dựng cầu trong bộ nhớ ─────────────────────────────────────────────────────────────
            private Seg[] BridgePieces(LoopNode x, Grp g)
            {
                double len = x.Len, ux = (x.X1 - x.X0) / len, uy = (x.Y1 - x.Y0) / len;
                Func<double, double> zAt = s => x.Z0 + (x.Z1 - x.Z0) * Math.Max(0, Math.Min(1, s / len));
                Func<double, double> px = s => x.X0 + ux * s, py = s => x.Y0 + uy * s;
                double fa = Math.Max(0, g.FootA), fb = Math.Min(len, g.FootB); var l = new List<Seg>();
                if (fa > 0.5) l.Add(new Seg(px(0), py(0), zAt(0), px(fa), py(fa), zAt(fa), x.W, x.H));
                l.Add(new Seg(px(fa), py(fa), zAt(fa), px(g.A), py(g.A), g.Level, x.W, x.H));
                l.Add(new Seg(px(g.A), py(g.A), g.Level, px(g.B), py(g.B), g.Level, x.W, x.H));
                l.Add(new Seg(px(g.B), py(g.B), g.Level, px(fb), py(fb), zAt(fb), x.W, x.H));
                if (len - fb > 0.5) l.Add(new Seg(px(fb), py(fb), zAt(fb), px(len), py(len), zAt(len), x.W, x.H));
                return l.ToArray();
            }

            private LoopTried Note(int round, string cluster, string option, StepReq rq, string dir, string result, string why, int before, int after, IEnumerable<string> introduced)
            {
                var t = new LoopTried { Round = round, Cluster = cluster, Option = option, Node = rq.Node.Key, Dir = dir ?? "", Result = result, Why = why, Before = before, After = after };
                if (introduced != null) t.Introduced.AddRange(introduced);
                foreach (var f in rq.Forced) AddWhy(_why, PairKey(rq.Node.Key, f), why);
                AddWhy(_whyNode, rq.Node.Key, why); return t;
            }

            private static void AddWhy(Dictionary<string, string> d, string key, string why)
            {
                string old; if (!d.TryGetValue(key, out old)) d[key] = why; else if (old.IndexOf(why, StringComparison.Ordinal) < 0 && old.Length < 900) d[key] = old + " | " + why;
            }

            private string PairKey(string a, string b) { return Order(a) <= Order(b) ? a + "|" + b : b + "|" + a; }
            private int Order(string k) { return _nodes.IndexOf(_by[k]); }

            /// <summary>Thử một bước: lập cầu cho req.Node, áp vào bộ nhớ, quét lại cả mạng. Nhận khi số va giảm hẳn; không thì lùi (và thử hướng ngược khi hướng là auto). Trả null nếu không có bước.</summary>
            private LoopStepOut TryStep(int round, StepReq rq, List<LoopClashRow> cur, string option, string cluster, List<LoopTried> tried, out List<LoopClashRow> next)
            {
                next = cur; var x = rq.Node;
                if (!CanBridge(x)) { tried.Add(Note(round, cluster, option, rq, null, "blocked", "tuyến " + x.Key + " không bắc cầu được (không dời được, đã dùng cặp đổi cao độ, hoặc không phải tuyến ngang thẳng)", cur.Count, cur.Count, null)); return null; }
                if (rq.Forced.Count > 0 && !rq.Forced.Any(f => Clashing(cur, x.Key, f))) return null;   // bước trước đã giải cặp này
                var p = StepParams(); var run = BuildRun(x, rq.Forced, rq.Ignored); double halfH = run.H / 2, sm = p.SideMarginMm;
                foreach (var o in run.Obstacles)   // lề cầu không được nhỏ hơn khe ngang yêu cầu, không thì chân xiên mới đẻ va ngang
                    if (o.Kind == ClashKinds.Mep && (rq.Forced.Contains(o.Name) || ClashRules.Conflicts(o, run.Z0 - halfH, run.Z0 + halfH, p))) sm = Math.Max(sm, o.SideReq);
                p.SideMarginMm = sm;
                var beforeKeys = new HashSet<string>(cur.Select(r => r.Key), StringComparer.Ordinal); string first = null;
                for (int attempt = 0; attempt < 2; attempt++)
                {
                    var pa = p.Clone();
                    if (attempt == 1) { if (p.Direction != "auto" || first == null) break; pa.Direction = first == "up" ? "down" : "up"; }
                    var pl = ClashRules.Plan(run, pa);
                    if (pl.Status == "clear") { tried.Add(Note(round, cluster, option, rq, null, "blocked", "không có vật cản nào chạm theo mô hình S–Z (va ngang, khe ngang thiếu): bắc cầu không giải được", cur.Count, cur.Count, null)); return null; }
                    if (pl.Status != "ok" || pl.Kind != "bump" || pl.Groups.Count != 1)
                    {
                        string why = pl.Status == "ok" ? "phương án '" + pl.Kind + "' reroute chưa dựng được" : "[" + pl.Code + "] " + pl.Message;
                        tried.Add(Note(round, cluster, option, rq, attempt == 1 ? pa.Direction : null, "blocked", why, cur.Count, cur.Count, null)); break;
                    }
                    var g = pl.Groups[0]; if (first == null) first = pl.Dir;
                    var snap = _g[x.Key]; _g[x.Key] = MakeGeom(BridgePieces(x, g), snap.Pairs + 1, false);
                    var after = Scan();
                    if (LoopGuard.Improved(cur.Count, after.Count))
                    {
                        var st = new LoopStepOut { Round = round, NodeKey = x.Key, ElementId = x.Id, Dir = pl.Dir, Role = rq.Role, Option = option, LevelMm = g.Level, DzMm = g.Dz, FromMm = g.A, ToMm = g.B, AngleDeg = g.AngleDeg, RunMm = g.RunMm, SideMarginMm = sm, ClashesBefore = cur.Count, ClashesAfter = after.Count };
                        foreach (var o in g.Members) { string nm = o.Name; if (!st.Covers.Contains(nm)) st.Covers.Add(nm); }
                        foreach (var f in rq.Forced.OrderBy(k => Order(k))) { st.YieldToKeys.Add(f); st.YieldToIds.AddRange(_by[f].ElementIds); }
                        foreach (var f in rq.Ignored.OrderBy(k => Order(k))) { st.IgnoreKeys.Add(f); st.IgnoreIds.AddRange(_by[f].ElementIds); }
                        var afterKeys = new HashSet<string>(after.Select(r => r.Key), StringComparer.Ordinal);
                        st.Resolved.AddRange(cur.Where(r => !afterKeys.Contains(r.Key)).Select(r => r.Key)); st.Introduced.AddRange(after.Where(r => !beforeKeys.Contains(r.Key)).Select(r => r.Key));
                        next = after; return st;
                    }
                    var intro = after.Where(r => !beforeKeys.Contains(r.Key)).Select(r => r.Key).ToList(); _g[x.Key] = snap;
                    tried.Add(Note(round, cluster, option, rq, pl.Dir, "no_progress", "bắc cầu " + pl.Dir + " tim " + ClashRules.F(g.Level) + " làm số va " + cur.Count + " → " + after.Count + (intro.Count > 0 ? "; va mới " + string.Join(", ", intro) : ""), cur.Count, after.Count, intro));
                }
                return null;
            }

            private LoopRoundOut TryCluster(int round, Cluster cl, List<LoopClashRow> rows, List<LoopTried> failed)
            {
                var aSite = SiteOf(cl.A); var bSites = cl.Members.Select(k => SiteOf(_by[k])).ToList();
                var verdict = ClashRules.DecideSite(aSite, bSites, cl.StructIds.Count > 0, _p); string label = Label(cl);
                var options = OptionsFor(cl, verdict, rows);
                if (options.Count == 0)
                {
                    failed.Add(new LoopTried { Round = round, Cluster = label, Option = verdict.Mover, Node = cl.A.Key, Result = "blocked", Why = "không bên nào nhường được (" + verdict.Reason + ")", Before = rows.Count, After = rows.Count });
                    foreach (var k in cl.Members) AddWhy(_why, PairKey(cl.A.Key, k), "không bên nào nhường được (" + verdict.Reason + ")");
                    return null;
                }
                foreach (var opt in options)
                {
                    var snap = new Dictionary<string, Geom>(_g, StringComparer.Ordinal); var steps = new List<LoopStepOut>(); var tried = new List<LoopTried>(); var cur = rows;
                    foreach (var rq in opt.Reqs)
                    {
                        List<LoopClashRow> nxt; var st = TryStep(round, rq, cur, opt.Name, label, tried, out nxt);
                        if (st != null) { steps.Add(st); cur = nxt; }
                    }
                    if (steps.Count > 0 && LoopGuard.Improved(rows.Count, cur.Count))
                    {
                        if (_guard.Visit(StateKey()))
                        {
                            var rr = new LoopRoundOut { N = round, ClashesBefore = rows.Count, ClashesAfter = cur.Count, A = cl.A.Key, Option = opt.Name, Verdict = verdict, Routes = cl.Members.Count };
                            rr.Members.AddRange(cl.Members); rr.StructIds.AddRange(cl.StructIds); rr.Steps.AddRange(steps); rr.Tried.AddRange(failed); rr.Tried.AddRange(tried); failed.Clear();
                            return rr;
                        }
                        tried.Add(new LoopTried { Round = round, Cluster = label, Option = opt.Name, Node = cl.A.Key, Result = "repeat", Why = "trạng thái đã gặp: đang đi vòng quanh", Before = rows.Count, After = cur.Count });
                    }
                    failed.AddRange(tried); _g = snap;
                }
                return null;
            }

            private string Cause(LoopClashRow r)
            {
                if (r.Type == "struct") { var n = _by[r.A]; return !CanBridge(n) ? "no_mover" : "blocked"; }
                LoopNode a = _by[r.A], b = _by[r.B]; bool ca = CanBridge(a), cb = CanBridge(b);
                if (!ca && !cb) return "no_mover";
                foreach (var pr in new[] { new[] { a, b }, new[] { b, a } })
                {
                    if (!CanBridge(pr[0])) continue;
                    var run = BuildRun(pr[0], new HashSet<string>(StringComparer.Ordinal) { pr[1].Key }, null); double halfH = run.H / 2; var p = StepParams();
                    if (run.Obstacles.Any(o => o.Kind == ClashKinds.Mep && o.Name == pr[1].Key && ClashRules.Conflicts(o, run.Z0 - halfH, run.Z0 + halfH, p))) return "blocked";
                }
                return "not_crossing";   // chồng nhau không có trên mặt bằng: thiếu khe ngang, CL-04 giữ XY nên cầu không giải được
            }

            public LoopOut Run()
            {
                var o = new LoopOut(); var rows = Scan(); o.ClashesBefore = rows.Count; var initial = new HashSet<string>(rows.Select(r => r.Key), StringComparer.Ordinal);
                _guard.Visit(StateKey());
                if (rows.Count == 0) { o.Status = "clear"; o.StopReason = "nothing"; return o; }
                string stop = null; int stepNo = 0;
                for (int round = 1; stop == null; round++)
                {
                    if (rows.Count == 0) { stop = "solved"; break; }
                    if (round > _in.MaxRounds) { stop = "safety_cap"; break; }
                    var clusters = BuildClusters(rows); LoopRoundOut acc = null; var failed = new List<LoopTried>();
                    foreach (var cl in clusters) { acc = TryCluster(round, cl, rows, failed); if (acc != null) break; }
                    if (acc == null)
                    {
                        o.FinalTried.AddRange(failed);
                        stop = failed.Any(t => t.Result == "repeat") ? "cycle" : failed.Any(t => t.Result == "no_progress") ? "no_progress" : "blocked";
                        break;
                    }
                    foreach (var st in acc.Steps) { st.N = ++stepNo; o.Steps.Add(st); }
                    o.Rounds.Add(acc); rows = Scan();
                }
                o.StopReason = stop; o.ClashesAfter = rows.Count;
                o.IntroducedTotal = rows.Count(r => !initial.Contains(r.Key));
                foreach (var r in rows)
                {
                    string why; if (!(r.Type == "mep" ? _why.TryGetValue(PairKey(r.A, r.B), out why) : _whyNode.TryGetValue(r.A, out why))) why = null;
                    string cause = Cause(r);
                    o.Unsolved.Add(new LoopUnsolved { Key = r.Key, A = r.A, B = r.B, Type = r.Type, Mode = r.Mode, Gap = r.Gap, Required = r.Required, Short = r.Short, Cause = cause, Why = why ?? (cause == "not_crossing" ? "va ngang: hai tuyến không chồng nhau trên mặt bằng nhưng hở dưới khe ngang yêu cầu; giữ XY (CL-04) nên không có cầu nào giải được" : cause == "no_mover" ? "không bên nào nhường được (kết cấu, thiết bị, ống tự chảy, thông hơi, hoặc đã dùng cặp đổi cao độ)" : "chưa thử tới (dừng sớm)") });
                }
                o.Status = rows.Count == 0 ? "solved" : rows.Count < o.ClashesBefore ? "partial" : "not_solved";
                return o;
            }
        }
    }
}
