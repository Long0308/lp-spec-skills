using System;
using System.Collections.Generic;
using System.Globalization;

namespace LPOpenBIM.CombineCad.Drainage
{
    // ═══════════════════════════════════════════════════════════════════════════════════════
    //  DrainageRules — TOÁN THUẦN của module 03.Drainage (2026-12-28, đợt 1).
    //
    //  Tệp này KHÔNG tham chiếu Revit API lẫn Newtonsoft: chỉ số và chuỗi. Nhờ vậy
    //  selftest\run_selftest.ps1 biên dịch riêng nó thành exe và chạy không cần Revit.
    //
    //  Đơn vị: mm cho mọi toạ độ (API đổi feet ↔ mm ở biên bằng FeetToMm). Góc: độ.
    //
    //  Nguồn công thức ghi cạnh từng hàm (tệp:dòng trong LP\AutoConnectBend, LP\AutoConnectRiser,
    //  LP\AutoConnectY) hoặc "luật gốc 28/12" (chủ dự án chốt, xem TASKS.md đợt 28/12 đêm).
    //  Đổi chuẩn = sửa bảng hằng ở đầu lớp; thân hàm không rải giá trị chuẩn.
    // ═══════════════════════════════════════════════════════════════════════════════════════

    /// <summary>Điểm / véctơ 3 chiều, mm. Không dùng Revit XYZ để tệp này không cần RevitAPI.</summary>
    public struct Vec3
    {
        public double X, Y, Z;
        public Vec3(double x, double y, double z) { X = x; Y = y; Z = z; }
        public static Vec3 operator +(Vec3 a, Vec3 b) { return new Vec3(a.X + b.X, a.Y + b.Y, a.Z + b.Z); }
        public static Vec3 operator -(Vec3 a, Vec3 b) { return new Vec3(a.X - b.X, a.Y - b.Y, a.Z - b.Z); }
        public static Vec3 operator *(Vec3 a, double k) { return new Vec3(a.X * k, a.Y * k, a.Z * k); }
        public double Dot(Vec3 b) { return X * b.X + Y * b.Y + Z * b.Z; }
        public double Length { get { return Math.Sqrt(X * X + Y * Y + Z * Z); } }
        public double LengthXY { get { return Math.Sqrt(X * X + Y * Y); } }
        public Vec3 Normalized() { double l = Length; return l < 1e-12 ? new Vec3(0, 0, 0) : new Vec3(X / l, Y / l, Z / l); }
        /// <summary>Hình chiếu lên mặt bằng rồi chuẩn hoá; chiếu ngắn hơn 1e-9 ⇒ (0,0,0).</summary>
        public Vec3 NormalizedXY() { double l = LengthXY; return l < 1e-9 ? new Vec3(0, 0, 0) : new Vec3(X / l, Y / l, 0); }
        public Vec3 WithZ(double z) { return new Vec3(X, Y, z); }
        public double DistanceTo(Vec3 b) { return (this - b).Length; }
        public double DistanceXY(Vec3 b) { return (this - b).LengthXY; }
        public override string ToString()
        {
            return string.Format(CultureInfo.InvariantCulture, "({0:0.0}, {1:0.0}, {2:0.0})", X, Y, Z);
        }
    }

    public enum PipeOrientation { Vertical, Horizontal, Diagonal }

    /// <summary>Một vi phạm luật gốc; API đổ thẳng ra JSON.</summary>
    public sealed class RuleViolation
    {
        public string Code;          // slope_out_of_range · bend_not_45 · wye_angle_not_45_135 · wye_on_vent · vent_goes_down · vent_elevation_mismatch
        /// <summary>Mã luật có ID: V01/V02 (cao độ thông hơi), V03 (thông hơi chỉ co lên), D01 (dốc 1 %), B01 (hai lơi 45° trên hệ thoát), Y01 (Wye 45°/135° trên hệ thoát), F01 (VP dùng tee, không Wye).</summary>
        public string Rule;
        /// <summary>"error" (vi phạm) | "warning" (lệch luật chung nhưng có ngoại lệ đã chốt, vd Y 135° trên trục VP của V05).</summary>
        public string Severity = "error";
        public string Message;
        public long ElementId;       // phần tử mang lỗi (ống hoặc phụ kiện)
        public double Value;         // số đo
        public string Expected;      // chuẩn, dạng chữ
    }

    public static partial class DrainageRules
    {
        // ── Bảng hằng số — luật gốc 28/12/2026 và hằng của tool ──────────────────────────────
        public const double FeetToMm = 304.8;                        // PipeChainBuilder.cs:16 và mọi dịch vụ
        /// <summary>Luật gốc: ống thoát dốc 1 % về trục đứng.</summary>
        public const double DesignSlopePercent = 1.0;                // AutoConnectBendSettings.cs:19 (mặc định 1,0)
        /// <summary>Sai số chấm dốc ±0,1 % (cùng ngưỡng D17 của check_drain_rules.py, loi-va-uat-da-co.md mục 5).</summary>
        public const double SlopeTolerancePercent = 0.1;
        /// <summary>Luật gốc: đổi hướng luôn bằng hai lơi 45°.</summary>
        public const double BendDeflectionDeg = 45.0;
        /// <summary>Luật gốc: Y luôn 45° hoặc 135°.</summary>
        public const double WyeAcuteDeg = 45.0;
        public const double WyeObtuseDeg = 135.0;
        /// <summary>Dung sai góc phụ kiện: co thứ hai của TH1 là 45° − atan(1 %) = 44,43° (auto-connect-bend.md TH1.2) nên cần ≥ 0,6°.</summary>
        public const double FittingAngleToleranceDeg = 2.0;
        /// <summary>Co 2 cổng có độ gãy dưới ngưỡng này coi là măng sông / nối thẳng, không phải lơi.</summary>
        public const double CouplingDeflectionDeg = 2.0;
        /// <summary>Luật gốc: đỉnh ống thông hơi cách mặt khống chế (đáy sàn tầng trên hoặc đáy dầm thấp nhất) 50 mm.</summary>
        public const double VentClearanceMm = 50.0;
        /// <summary>Chênh cao cho phép khi xét "thông hơi chỉ đi lên" (đầu xa thấp hơn co quá ngưỡng ⇒ đi xuống).</summary>
        public const double VentDownToleranceMm = 1.0;
        /// <summary>|dir.z| ≥ 0,99 ⇒ ống đứng — cùng ngưỡng tool (RiserTapService.cs:57, BendRequestHandler.cs:1579).</summary>
        public const double VerticalDirZ = 0.99;
        /// <summary>|dir.z| &lt; 0,20 ⇒ ống ngang (dốc tới 11,5 %); giữa hai ngưỡng là ống xéo (45°).</summary>
        public const double HorizontalDirZ = 0.20;
        /// <summary>cos 45° = sin 45° — PipeChainBuilder.cs:191.</summary>
        public const double Cos45 = 0.70710678118654752;
        /// <summary>Bắt hướng về bội 45° khi lệch ≤ 7° — BendRequestHandler.cs:209.</summary>
        public const double SnapToleranceDeg = 7.0;
        /// <summary>Ống coi là phẳng khi |Δz| ≤ 1e-4 ft — BendRequestHandler.cs:605, :672.</summary>
        public const double FlatPipeDzMm = 1e-4 * FeetToMm;
        // TH5 — AutoConnectRiserSettings.cs:17-18, RiserDropService.cs:86-87
        public const double RiserTapMinLMm = 200.0;
        public const double RiserTapMaxAlignMm = 30.0;
        public const double RiserTapAlignIgnoreMm = 1.0;            // RiserAlignService.cs:56
        public const double RiserDropBottomMarginMm = 100.0;
        public const double RiserDropTopMarginExtraMm = 100.0;
        public const double RiserDropMinLiftMm = 50.0;              // RiserDropService.cs:85 max(50, lift)
        // TH6 — AutoConnectBendSettings.cs:60, :63; VentStackService.cs:121
        public const double VentStackMinDistanceMm = 200.0;
        public const double VentStackDiameterCapMm = 110.0;
        public const double VentStackDiameterFloorMm = 20.0;
        // TH8 — CreateVentToRiserService.cs:108; AutoConnectBendSettings.cs:75
        public const double VentToRiserMarginMm = 50.0;
        public const double VentToRiserAboveLevelMm = 1200.0;
        // TH7 — CreateWyeVerticalService.cs:184, :616
        public const double WyeOnHorizontalEndMarginMm = 150.0;
        public const double WyeOnHorizontalFlatDzMm = 2.0;
        // Y1 — PipeWyeConnectorService.cs:3308, :3317, :3336
        public const double WyeIsoscelesMinDMm = 1.0;
        public const double WyeIsoscelesEdgeMarginMm = 5.0;
        public const double WyeIsoscelesExtendPadMm = 50.0;
        // Y2–Y5 — PipeWyeConnectorService.cs:208, Settings.cs:35
        public const double VentParallelDot = 0.95;
        public const double VentDropThresholdMm = 150.0;

        // ── Phân loại ───────────────────────────────────────────────────────────────────────

        /// <summary>Phân loại theo thành phần Z của véctơ hướng đơn vị.</summary>
        public static PipeOrientation Classify(double dirZ)
        {
            double a = Math.Abs(dirZ);
            if (a >= VerticalDirZ) return PipeOrientation.Vertical;
            if (a < HorizontalDirZ) return PipeOrientation.Horizontal;
            return PipeOrientation.Diagonal;
        }

        public static PipeOrientation Classify(Vec3 a, Vec3 b)
        {
            var d = (b - a).Normalized();
            return Classify(d.Z);
        }

        /// <summary>
        /// Phân loại cặp (trục đứng, nhánh) như ClassifyRiserBranch (BendRequestHandler.cs:1571-1601):
        /// đứng khi | |dz| − 1 | ≤ 0,01; nhánh hợp lệ khi |dz| &lt; 0,99. Trả chỉ số (0/1) của trục; -1 kèm lỗi.
        /// </summary>
        public static int ClassifyRiserBranch(double dzA, double dzB, out string error)
        {
            error = null;
            double zA = Math.Abs(dzA), zB = Math.Abs(dzB);
            bool aVert = Math.Abs(zA - 1.0) <= 1e-2, bVert = Math.Abs(zB - 1.0) <= 1e-2;
            if (aVert && bVert) { error = "Cả 2 ống đều thẳng đứng — không có nhánh ngang/dốc"; return -1; }
            if (!aVert && !bVert) { error = "Cả 2 ống đều không thẳng đứng (|dz|: A=" + F(zA, 4) + ", B=" + F(zB, 4) + ")"; return -1; }
            if (aVert)
            {
                if (!(zB < 0.99)) { error = "Ống B gần đứng (|dz|=" + F(zB, 4) + ") — không phù hợp làm nhánh"; return -1; }
                return 0;
            }
            if (!(zA < 0.99)) { error = "Ống A gần đứng (|dz|=" + F(zA, 4) + ") — không phù hợp làm nhánh"; return -1; }
            return 1;
        }

        // ── Dốc ─────────────────────────────────────────────────────────────────────────────

        /// <summary>Dốc % = |Δz| / chiều dài hình chiếu bằng × 100. Ống đứng (hình chiếu &lt; 1e-9) ⇒ NaN.</summary>
        public static double SlopePercent(Vec3 a, Vec3 b)
        {
            double run = (b - a).LengthXY;
            if (run < 1e-9) return double.NaN;
            return Math.Abs(b.Z - a.Z) / run * 100.0;
        }

        /// <summary>Hướng chảy đơn vị: từ đầu cao xuống đầu thấp. Ống phẳng (|Δz| ≤ FlatPipeDzMm) ⇒ (0,0,0).</summary>
        public static Vec3 FlowDirection(Vec3 a, Vec3 b)
        {
            if (Math.Abs(a.Z - b.Z) <= FlatPipeDzMm) return new Vec3(0, 0, 0);
            return a.Z > b.Z ? (b - a).Normalized() : (a - b).Normalized();
        }

        public static bool IsSlopeOk(double slopePercent, double expectedPercent, double tolerancePercent)
        {
            if (double.IsNaN(slopePercent)) return false;
            return Math.Abs(slopePercent - expectedPercent) <= tolerancePercent + 1e-9;
        }

        // ── Góc ─────────────────────────────────────────────────────────────────────────────

        /// <summary>Góc giữa hai véctơ, 0..180°.</summary>
        public static double AngleDeg(Vec3 u, Vec3 v)
        {
            double lu = u.Length, lv = v.Length;
            if (lu < 1e-12 || lv < 1e-12) return double.NaN;
            double c = u.Dot(v) / (lu * lv);
            if (c > 1) c = 1; if (c < -1) c = -1;
            return Math.Acos(c) * 180.0 / Math.PI;
        }

        /// <summary>
        /// Độ gãy của co khi biết hai hướng ĐI RA khỏi co dọc hai ống: thẳng hàng ⇒ 0°, vuông ⇒ 90°.
        /// = 180° − góc(outA, outB).
        /// </summary>
        public static double ElbowDeflectionDeg(Vec3 outA, Vec3 outB)
        {
            double a = AngleDeg(outA, outB);
            return double.IsNaN(a) ? double.NaN : 180.0 - a;
        }

        /// <summary>Luật gốc "hai lơi 45°": độ gãy mỗi lơi phải 45° ± tol.</summary>
        public static bool IsBendOk(double deflectionDeg, double toleranceDeg)
        {
            return !double.IsNaN(deflectionDeg) && Math.Abs(deflectionDeg - BendDeflectionDeg) <= toleranceDeg;
        }

        /// <summary>Luật gốc "Y luôn 45° hoặc 135°": góc nhánh so với trục chạy.</summary>
        public static bool IsWyeAngleOk(double branchAngleDeg, double toleranceDeg)
        {
            if (double.IsNaN(branchAngleDeg)) return false;
            return Math.Abs(branchAngleDeg - WyeAcuteDeg) <= toleranceDeg || Math.Abs(branchAngleDeg - WyeObtuseDeg) <= toleranceDeg;
        }

        /// <summary>
        /// Góc nhánh của phụ kiện 3 cổng: cặp cổng "chạy" là cặp có hướng đi ra đối nhau nhất (tích vô hướng nhỏ nhất),
        /// cổng còn lại là nhánh. Trả góc giữa hướng nhánh và hướng chạy thứ nhất (45° hay 135° đều đạt luật),
        /// và chỉ số cổng nhánh. Dưới 3 hướng ⇒ NaN.
        /// </summary>
        public static double BranchAngleDeg(IList<Vec3> outDirs, out int branchIndex)
        {
            branchIndex = -1;
            if (outDirs == null || outDirs.Count < 3) return double.NaN;
            int bi = 0, bj = 1; double best = double.MaxValue;
            for (int i = 0; i < outDirs.Count; i++)
                for (int j = i + 1; j < outDirs.Count; j++)
                {
                    double d = outDirs[i].Normalized().Dot(outDirs[j].Normalized());
                    if (d < best) { best = d; bi = i; bj = j; }
                }
            for (int k = 0; k < outDirs.Count; k++) if (k != bi && k != bj) { branchIndex = k; break; }
            return AngleDeg(outDirs[branchIndex], outDirs[bi]);
        }

        /// <summary>
        /// Thành phần Z của véc-tơ ĐƠN VỊ có |z| ≤ ngưỡng này coi là nằm ngang (dấu 0). MỘT ngưỡng dùng chung cho dấu MONG ĐỢI
        /// (ExpectedWyeBranchZSign) và dấu ĐO (WyeBranchZSign) — H2: trước đây API đặt dấu mong đợi theo |Δz| &gt; 2 mm còn dấu đo theo
        /// |z| ≤ 0,05 của véc-tơ đơn vị, nên ca chuẩn D = 402, dốc 1 % (Δz = 4,02 ⇒ z ≈ 0,007) bị từ chối oan.
        /// </summary>
        public const double BranchZFlatTol = 0.05;

        /// <summary>Dấu Z của một hướng: +1 chếch LÊN, −1 chếch XUỐNG, 0 nằm ngang (|z đơn vị| ≤ BranchZFlatTol). Véc-tơ 0 ⇒ 0.</summary>
        public static int ZSignOf(Vec3 dir)
        {
            double z = dir.Normalized().Z;
            if (Math.Abs(z) <= BranchZFlatTol) return 0;
            return z > 0 ? 1 : -1;
        }

        /// <summary>
        /// Dấu thành phần Z của hướng miệng nhánh (R2 của giám khảo): +1 nhánh chếch LÊN, −1 chếch XUỐNG, 0 nằm ngang
        /// (|z| ≤ BranchZFlatTol). `asin(|z|)` của tool (RiserTapService.cs:433) cho 45° cả khi Y lộn ngược; hàm này phân biệt được.
        /// </summary>
        public static int WyeBranchZSign(IList<Vec3> outDirs)
        {
            int bi;
            double a = BranchAngleDeg(outDirs, out bi);
            if (double.IsNaN(a) || bi < 0) return 0;
            return ZSignOf(outDirs[bi]);
        }

        /// <summary>
        /// H2: dấu Z MONG ĐỢI của miệng nhánh Wye = dấu của hướng từ điểm đặt Wye tới đầu nhánh nó nối (ống cầu), cùng tiêu chí
        /// với WyeBranchZSign. Y1: wyePoint = mhc, branchEnd = ep. Δz = 4,02 trên cạnh huyền ≈ 568 ⇒ 0 (ngang); nhánh cao hơn 200 ⇒ +1.
        /// </summary>
        public static int ExpectedWyeBranchZSign(Vec3 wyePoint, Vec3 branchEnd)
        {
            return ZSignOf(branchEnd - wyePoint);
        }

        /// <summary>
        /// Độ gãy tại co thứ hai của TH1 (P3): ống xéo 45° gặp ống ngang dốc s.
        /// = acos( k·(1 + s) / √(1 + s²) ) với k = cos 45°, s = dốc/100. Ở 1 % ⇒ 44,43° (auto-connect-bend.md TH1.2).
        /// Ở s = 0 trùng 45°; selftest phải có ca s ≠ 0 để phân biệt với công thức "luôn 45°".
        /// </summary>
        public static double Drop45SecondElbowDeg(double slopePercent)
        {
            double s = slopePercent / 100.0;
            double c = Cos45 * (1 + s) / Math.Sqrt(1 + s * s);
            if (c > 1) c = 1; if (c < -1) c = -1;
            return Math.Acos(c) * 180.0 / Math.PI;
        }

        /// <summary>Bắt góc (độ, mặt bằng) về bội 45° gần nhất nếu lệch ≤ tol (BendRequestHandler.cs:565-577); không thì giữ nguyên.</summary>
        public static double SnapTo45(double angleDeg, double toleranceDeg, out bool snapped)
        {
            double a = angleDeg % 360.0; if (a < 0) a += 360.0;
            double s = Math.Round(a / 45.0) * 45.0;
            snapped = Math.Abs(a - s) <= toleranceDeg;
            double r = snapped ? s : a;
            return r % 360.0;
        }

        public static Vec3 DirFromDeg(double angleDeg)
        {
            double r = angleDeg * Math.PI / 180.0;
            return new Vec3(Math.Cos(r), Math.Sin(r), 0);
        }

        public static double DegFromDirXY(Vec3 d)
        {
            double a = Math.Atan2(d.Y, d.X) * 180.0 / Math.PI;
            if (a < 0) a += 360.0;
            return a;
        }

        // ── Thông hơi ───────────────────────────────────────────────────────────────────────

        public sealed class VentElevation
        {
            public string Rule;          // "V01" (căn không có đà) | "V02" (căn có đà)
            public double ControlZ;      // mặt khống chế: đáy sàn tầng trên (V01) hoặc đáy đà thấp nhất trong căn (V02)
            public string ControlSource; // "floor_bot" | "beam_bot"
            public double TopZ;          // đỉnh ống = ControlZ − khoảng hở
            public double CenterZ;       // tim ống = TopZ − OD/2
            public double BottomZ;       // đáy ống = CenterZ − OD/2
            public string Governing;     // "floor" | "beam" (giữ cho tương thích; = ControlSource rút gọn)
            public double ClearanceMm;   // khoảng hở đã dùng
            public double OuterDiameterMm;
            public int BeamCount;
            public double FloorBotZ, LowestBeamBotZ;   // mốc đầu vào (LowestBeamBotZ = NaN khi không có đà)
            public string Note;          // ghi chú khi mốc đà cao hơn đáy sàn (đà lật) — kẹp về đáy sàn
        }

        /// <summary>
        /// Cao độ ống thông hơi — luật có ID chủ dự án chốt 29/12 (bo-hinh-hoc-noi-ong.md mục 0b):
        ///   V01: căn hộ KHÔNG có đà ⇒ đỉnh ống = đáy sàn tầng trên − 50; tim = đỉnh − OD/2.
        ///   V02: căn hộ CÓ đà ⇒ đỉnh ống = đáy đà thấp nhất TRONG CĂN − 50 (một cao độ cho cả căn); tim = đỉnh − OD/2.
        /// Khoảng hở: clearanceFloorMm cho V01, clearanceBeamMm cho V02 (mặc định cả hai 50; "có trừ thêm 50 dưới đà" còn mở —
        /// đang mã hoá theo CÓ trừ). Đà có đáy CAO hơn đáy sàn (đà lật) không kéo ống lên trong sàn: kẹp mốc về đáy sàn, ghi Note.
        /// </summary>
        public static VentElevation VentElevationFrom(double floorBotZ, IList<double> beamBotZs, double outerDiameterMm,
                                                      double clearanceFloorMm, double clearanceBeamMm)
        {
            if (outerDiameterMm <= 0) throw new ArgumentException("outerDiameterMm phải > 0");
            int n = 0; double lowestBeam = double.NaN;
            if (beamBotZs != null)
                foreach (var b in beamBotZs)
                {
                    if (double.IsNaN(b)) continue;
                    n++;
                    if (double.IsNaN(lowestBeam) || b < lowestBeam) lowestBeam = b;
                }
            var v = new VentElevation { OuterDiameterMm = outerDiameterMm, BeamCount = n, FloorBotZ = floorBotZ, LowestBeamBotZ = lowestBeam };
            if (n == 0)
            {
                v.Rule = "V01"; v.ControlZ = floorBotZ; v.ControlSource = "floor_bot"; v.Governing = "floor"; v.ClearanceMm = clearanceFloorMm;
            }
            else
            {
                v.Rule = "V02"; v.ControlSource = "beam_bot"; v.Governing = "beam"; v.ClearanceMm = clearanceBeamMm;
                if (lowestBeam <= floorBotZ) v.ControlZ = lowestBeam;
                else
                {
                    v.ControlZ = floorBotZ;
                    v.Note = "Đà thấp nhất (" + F(lowestBeam, 1) + ") CAO hơn đáy sàn (" + F(floorBotZ, 1) + "): kẹp mốc về đáy sàn, vẫn ghi V02 vì căn có đà.";
                }
            }
            v.TopZ = v.ControlZ - v.ClearanceMm;
            v.CenterZ = v.TopZ - outerDiameterMm / 2.0;
            v.BottomZ = v.TopZ - outerDiameterMm;
            return v;
        }

        /// <summary>
        /// Luật gốc "ống thông hơi chỉ co đi LÊN": điểm SAU (về phía trục) thấp hơn điểm TRƯỚC quá tol ⇒ đi xuống.
        /// CheckVentRoute gọi với (fittingZ = đầu VÀO phía xa, farEndZ = đầu RA phía trục) của từng ống trên tuyến (H5).
        /// </summary>
        public static bool VentGoesDown(double fittingZ, double farEndZ, double toleranceMm)
        {
            return farEndZ < fittingZ - toleranceMm;
        }

        // ── TH1 — thả đứng + hai lơi 45° (PipeChainBuilder.cs:137-225) ───────────────────────

        public sealed class Drop45Plan
        {
            public Vec3 P1, P2, P3, P4;
            public bool HasP3;              // false ở chế độ nối vào đầu ống (không có ống ngang)
            public double Elbow1Deg;        // tại P2: 45°
            public double Elbow2Deg;        // tại P3 (hoặc P4 khi nối đầu ống): 45° − atan(dốc)
            public double VerticalMm, XeoMm, NgangMm;
            public double SlopePercent;
            public readonly List<string> Warnings = new List<string>();
            /// <summary>Lỗi chặn (M6: P2 không nằm dưới đáy sàn/dầm − an toàn ở chế độ nối đầu ống). Có lỗi ⇒ API từ chối ghi.</summary>
            public readonly List<string> Errors = new List<string>();
        }

        /// <summary>
        /// TH1 chế độ thường. pick: XY của ống đứng; dirXY: hướng nước chảy (đơn vị, z = 0); floorTopZ, lowestZ: từ quét sàn;
        /// safetyMm: 100 có dầm / 50 chỉ sàn (AutoConnectBendSettings.cs:16-17). P2.z = lowestZ − safety; P3 = P2 + d·(xéo·k),
        /// hạ xéo·k; P4 = P3 + d·ngang, hạ ngang·s (PipeChainBuilder.cs:175-201).
        /// </summary>
        public static Drop45Plan Drop45(Vec3 pick, Vec3 dirXY, double floorTopZ, double lowestZ, double safetyMm,
                                        double xeoMm, double ngangMm, double slopePercent)
        {
            var d = dirXY.NormalizedXY();
            if (d.LengthXY < 0.5) throw new ArgumentException("dirXY phải có hình chiếu bằng khác 0");
            double s = slopePercent / 100.0, k = Cos45;
            var p1 = new Vec3(pick.X, pick.Y, floorTopZ);
            var p2 = new Vec3(pick.X, pick.Y, lowestZ - safetyMm);
            var p3 = (p2 + d * (xeoMm * k)).WithZ(p2.Z - xeoMm * k);
            var p4 = (p3 + d * ngangMm).WithZ(p3.Z - ngangMm * s);
            var plan = new Drop45Plan
            {
                P1 = p1, P2 = p2, P3 = p3, P4 = p4, HasP3 = true, Elbow1Deg = 45.0, Elbow2Deg = Drop45SecondElbowDeg(slopePercent),
                VerticalMm = p1.Z - p2.Z, XeoMm = xeoMm, NgangMm = ngangMm, SlopePercent = slopePercent
            };
            if (plan.VerticalMm <= 0) plan.Warnings.Add("Ống đứng dài ≤ 0: P2 không thấp hơn mặt sàn (kiểm quét sàn).");
            if (!IsBendOk(plan.Elbow2Deg, FittingAngleToleranceDeg))
                plan.Warnings.Add("Co thứ hai lệch 45° quá " + F(FittingAngleToleranceDeg, 1) + "°: " + F(plan.Elbow2Deg, 2) + "° (dốc " + F(slopePercent, 2) + " %).");
            return plan;
        }

        public sealed class TapInAnchor
        {
            public Vec3 P4;             // đầu ống có sẵn sẽ nối vào
            public Vec3 DirXY;          // hướng xuống dốc của ống có sẵn (đơn vị, z = 0)
            public bool ChosenIsLowEnd; // chọn nhầm đầu thấp (tool hiện cảnh báo OK/Cancel — BendRequestHandler.cs:597-620)
            public bool IsFlat;         // |Δz| ≤ FlatPipeDzMm ⇒ d = đầu kia → đầu chọn
            public string Error;
        }

        /// <summary>
        /// Neo cho TH1 nối vào đầu ống (ResolveAnchorFromPipe, BendRequestHandler.cs:628-690). end: "high" (mặc định) · "low" · "e0" · "e1".
        /// d = hướng XY từ đầu cao tới đầu thấp; ống phẳng thì d = (đầu chọn − đầu kia). Ống thẳng đứng (hình chiếu &lt; 1e-6 ft) ⇒ lỗi.
        /// </summary>
        public static TapInAnchor TapIn(Vec3 e0, Vec3 e1, string end)
        {
            var a = new TapInAnchor();
            if ((e1 - e0).LengthXY < 1e-6 * FeetToMm) { a.Error = "Ống có sẵn thẳng đứng — không nối kiểu TH1 được"; return a; }
            a.IsFlat = Math.Abs(e0.Z - e1.Z) <= FlatPipeDzMm;
            Vec3 high = e0.Z >= e1.Z ? e0 : e1, low = e0.Z >= e1.Z ? e1 : e0;
            Vec3 chosen, other;
            switch ((end ?? "high").Trim().ToLowerInvariant())
            {
                case "low": chosen = low; other = high; break;
                case "e0": chosen = e0; other = e1; break;
                case "e1": chosen = e1; other = e0; break;
                default: chosen = high; other = low; break;
            }
            a.P4 = chosen;
            a.ChosenIsLowEnd = !a.IsFlat && chosen.Z < other.Z;
            a.DirXY = a.IsFlat ? (chosen - other).NormalizedXY() : (low - high).NormalizedXY();
            return a;
        }

        /// <summary>TH1 nối vào đầu ống (BuildTH1Reverse, PipeChainBuilder.cs:516-591): P2 = P4 − d·(xéo·k), z + xéo·k; P1 = (P2.xy, floorTopZ). Không có P3.</summary>
        public static Drop45Plan Drop45TapIn(TapInAnchor anchor, double floorTopZ, double xeoMm, double existingSlopePercent)
        {
            if (anchor == null || anchor.Error != null) throw new ArgumentException(anchor == null ? "anchor null" : anchor.Error);
            double k = Cos45;
            var p4 = anchor.P4;
            var p2 = (p4 - anchor.DirXY * (xeoMm * k)).WithZ(p4.Z + xeoMm * k);
            var p1 = new Vec3(p2.X, p2.Y, floorTopZ);
            var plan = new Drop45Plan
            {
                P1 = p1, P2 = p2, P4 = p4, HasP3 = false, Elbow1Deg = 45.0,
                Elbow2Deg = Drop45SecondElbowDeg(double.IsNaN(existingSlopePercent) ? 0 : existingSlopePercent),
                VerticalMm = p1.Z - p2.Z, XeoMm = xeoMm, NgangMm = 0, SlopePercent = existingSlopePercent
            };
            if (anchor.ChosenIsLowEnd) plan.Warnings.Add("Đang nối vào đầu THẤP của ống có sẵn — nước sẽ chảy ngược về điểm nối.");
            if (plan.VerticalMm <= 0) plan.Warnings.Add("P2 không thấp hơn mặt sàn: chế độ nối đầu ống không so với đáy sàn/dầm (auto-connect-bend.md TH1.2).");
            return plan;
        }

        /// <summary>
        /// TH1 nối vào đầu ống CÓ kiểm M6: P2 (đỉnh ống xéo) phải nằm dưới mặt thấp nhất của sàn/dầm tại điểm quét trừ khoảng an toàn
        /// (P2.z ≤ lowestZ − safetyMm), nếu không ống xéo/ống đứng chui vào sàn hoặc dầm ⇒ ghi vào Errors (API từ chối ghi).
        /// lowestZ = NaN ⇒ bỏ kiểm (không có số quét).
        /// </summary>
        public static Drop45Plan Drop45TapIn(TapInAnchor anchor, double floorTopZ, double xeoMm, double existingSlopePercent, double lowestZ, double safetyMm)
        {
            var plan = Drop45TapIn(anchor, floorTopZ, xeoMm, existingSlopePercent);
            if (!double.IsNaN(lowestZ) && !TapInClearanceOk(plan.P2.Z, lowestZ, safetyMm))
                plan.Errors.Add("M6: P2.z = " + F(plan.P2.Z, 1) + " mm CAO hơn mặt thấp nhất sàn/dầm − an toàn = " + F(lowestZ - safetyMm, 1)
                                + " mm (đáy " + F(lowestZ, 1) + " − " + F(safetyMm, 0) + "): ống xéo chui vào sàn/dầm — từ chối; hạ đầu ống có sẵn, tăng xeo_mm hoặc chọn ống khác.");
            return plan;
        }

        /// <summary>M6: điểm gãy P2 phải nằm DƯỚI mặt thấp nhất của sàn/dầm trừ khoảng an toàn: P2.z ≤ lowestZ − safetyMm.</summary>
        public static bool TapInClearanceOk(double p2Z, double lowestZ, double safetyMm)
        {
            return p2Z <= lowestZ - safetyMm + 1e-9;
        }

        // ── TH5 — nối nhánh vào trục đứng (RiserTapService.cs:63-97, RiserAlignService.cs:33-62) ──

        public sealed class RiserTapPlan
        {
            public Vec3 P1, P2, P3;
            public Vec3 BranchFarEnd;      // chỉ có ở chế độ một điểm (nhánh mới)
            public double LMm;
            public double PerpDistMm;      // lệch tâm nhánh so với trục trên mặt bằng
            public bool WillAlign;         // 1 ≤ lệch ≤ maxAlign ⇒ tool dời nhánh
            public double ElbowDeg;        // co tại P1 ≈ 45° − góc dốc nhánh
            public double BranchSlopePercent;
            public readonly List<string> Errors = new List<string>();
            public readonly List<string> Warnings = new List<string>();
        }

        /// <summary>Khoảng cách từ điểm (rx, ry) tới ĐƯỜNG THẲNG vô hạn qua b0→b1 trên mặt bằng (RiserAlignService.cs:45-48).</summary>
        public static double PerpDistanceXY(double rx, double ry, Vec3 b0, Vec3 b1)
        {
            var d = (b1 - b0).NormalizedXY();
            if (d.LengthXY < 0.5) return double.NaN;
            var r = new Vec3(rx, ry, 0); var p0 = b0.WithZ(0);
            double t = (r - p0).Dot(d);
            var foot = p0 + d * t;
            return r.DistanceXY(foot);
        }

        /// <summary>TH5 hai ống: P1 = đầu nhánh Z thấp hơn (bằng nhau ⇒ đầu 0); P2 = (rx, ry, P1.z); L = |P1 − P2|; P3 = (rx, ry, P1.z − L).</summary>
        public static RiserTapPlan RiserTap(double rx, double ry, double riserZmin, double riserZmax, Vec3 be0, Vec3 be1,
                                            double minLMm, double maxAlignMm)
        {
            var p = new RiserTapPlan();
            double dz = Math.Abs((be1 - be0).Normalized().Z);
            if (dz > 0.99) { p.Errors.Add("Nhánh quá đứng (|dz| = " + F(dz, 4) + ")"); return p; }
            p.PerpDistMm = PerpDistanceXY(rx, ry, be0, be1);
            if (double.IsNaN(p.PerpDistMm)) { p.Errors.Add("Nhánh quá ngắn để căn tâm"); return p; }
            if (p.PerpDistMm > maxAlignMm) p.Errors.Add("Nhánh lệch tâm trục " + F(p.PerpDistMm, 1) + " mm > ngưỡng " + F(maxAlignMm, 0) + " mm");
            p.WillAlign = p.PerpDistMm >= RiserTapAlignIgnoreMm && p.PerpDistMm <= maxAlignMm;
            p.P1 = be0.Z <= be1.Z ? be0 : be1;
            var other = be0.Z <= be1.Z ? be1 : be0;
            p.P2 = new Vec3(rx, ry, p.P1.Z);
            p.LMm = p.P1.DistanceTo(p.P2);
            if (p.LMm < minLMm) p.Errors.Add("L = " + F(p.LMm, 1) + " mm < MinL " + F(minLMm, 0) + " mm — nhánh quá gần trục");
            p.P3 = new Vec3(rx, ry, p.P1.Z - p.LMm);
            if (p.P3.Z < riserZmin - 0.3 || p.P3.Z > riserZmax + 0.3)
                p.Errors.Add("P3.z = " + F(p.P3.Z, 1) + " mm ngoài phạm vi trục [" + F(riserZmin, 1) + ", " + F(riserZmax, 1) + "]");
            p.BranchSlopePercent = SlopePercent(p.P1, other);
            double slopeDeg = double.IsNaN(p.BranchSlopePercent) ? 0 : Math.Atan(p.BranchSlopePercent / 100.0) * 180.0 / Math.PI;
            // Nhánh dốc xuống về trục ⇒ co tại P1 = 45° − góc dốc; dốc ngược ⇒ 45° + góc dốc.
            bool towardRiser = other.Z >= p.P1.Z;   // P1 là đầu thấp và gần trục: nước chảy về trục
            double distOther = other.DistanceXY(p.P2), distP1 = p.P1.DistanceXY(p.P2);
            if (distOther < distP1) p.Warnings.Add("Đầu thấp của nhánh ở XA trục hơn đầu cao: dốc ngược hướng về trục (tool vẫn lấy đầu thấp làm P1).");
            p.ElbowDeg = towardRiser ? 45.0 - slopeDeg : 45.0 + slopeDeg;
            if (Math.Abs(p.P1.Z - other.Z) <= FlatPipeDzMm) p.Warnings.Add("Nhánh phẳng: tool lấy đầu số 0 làm P1 bất kể đầu nào gần trục (RiserTapService.cs:77).");
            return p;
        }

        /// <summary>
        /// TH5 một điểm (RiserDropService.cs:78-103): P3 = (rx, ry, z); L = max(50, lift); P1 = P3 + d·L, z + L; đầu xa = P1 + d·B, z + B·s/100.
        /// Điều kiện: z ≥ zmin + 100 và z ≤ zmax − (L + 100).
        /// </summary>
        public static RiserTapPlan RiserTapNewBranch(double rx, double ry, double riserZmin, double riserZmax, double zMm, Vec3 dirXY,
                                                     double liftMm, double branchLengthMm, double slopePercent)
        {
            var p = new RiserTapPlan();
            var d = dirXY.NormalizedXY();
            if (d.LengthXY < 0.5) { p.Errors.Add("dirXY phải có hình chiếu bằng khác 0"); return p; }
            double L = Math.Max(RiserDropMinLiftMm, liftMm);
            double B = Math.Max(RiserDropMinLiftMm, branchLengthMm);
            if (zMm < riserZmin + RiserDropBottomMarginMm) p.Errors.Add("z quá gần đáy trục (cần ≥ đáy + " + F(RiserDropBottomMarginMm, 0) + " mm)");
            if (zMm > riserZmax - (L + RiserDropTopMarginExtraMm)) p.Errors.Add("z quá gần đỉnh trục (cần ≤ đỉnh − (L + " + F(RiserDropTopMarginExtraMm, 0) + ") mm)");
            if (L < RiserTapMinLMm) p.Warnings.Add("L = " + F(L, 0) + " mm < MinL " + F(RiserTapMinLMm, 0) + ": RiserTapService sẽ từ chối (auto-connect-riser.md R3.6).");
            p.P3 = new Vec3(rx, ry, zMm);
            p.P1 = (p.P3 + d * L).WithZ(zMm + L);
            p.P2 = new Vec3(rx, ry, p.P1.Z);
            p.LMm = L;
            p.BranchFarEnd = (p.P1 + d * B).WithZ(p.P1.Z + B * slopePercent / 100.0);
            p.BranchSlopePercent = slopePercent;
            p.PerpDistMm = 0; p.WillAlign = false;
            p.ElbowDeg = 45.0 - Math.Atan(slopePercent / 100.0) * 180.0 / Math.PI;
            return p;
        }

        // ── TH6 — cổ cò hai Y nối trục thoát vào trục VP (VentStackService.cs:77-124) ───────

        public sealed class VentStackPlan
        {
            public double HMm;
            public Vec3 PDrain, PVent;
            public double DiameterMm;
            public readonly List<string> Errors = new List<string>();
        }

        public static VentStackPlan VentStack(double vx, double vy, double dx, double dy, double z0,
                                              double drainZmin, double drainZmax, double ventZmin, double ventZmax,
                                              double minDistanceMm, double dnVentMm, double dnDrainMm, double diameterCapMm)
        {
            var p = new VentStackPlan();
            p.HMm = Math.Sqrt((vx - dx) * (vx - dx) + (vy - dy) * (vy - dy));
            if (p.HMm < minDistanceMm) p.Errors.Add("Khoảng cách 2 trục = " + F(p.HMm, 1) + " mm < tối thiểu " + F(minDistanceMm, 0) + " mm");
            p.PDrain = new Vec3(dx, dy, z0);
            p.PVent = new Vec3(vx, vy, z0 + p.HMm);
            if (z0 < drainZmin - 0.3 || z0 > drainZmax + 0.3) p.Errors.Add("Z nối " + F(z0, 1) + " ngoài phạm vi trục thoát [" + F(drainZmin, 1) + ", " + F(drainZmax, 1) + "]");
            if (p.PVent.Z < ventZmin - 0.3 || p.PVent.Z > ventZmax + 0.3)
                p.Errors.Add("Z chiếu lên VP " + F(p.PVent.Z, 1) + " ngoài phạm vi trục VP [" + F(ventZmin, 1) + ", " + F(ventZmax, 1) + "] (tool sẽ tìm đoạn VP khác cùng trục)");
            double dn = Math.Min(dnVentMm, dnDrainMm);
            if (diameterCapMm > 0) dn = Math.Min(dn, diameterCapMm);
            p.DiameterMm = Math.Max(VentStackDiameterFloorMm, dn);
            return p;
        }

        // ── TH8 — thông hơi ngang đi lên vào trục (CreateVentToRiserService.cs:68-122) ─────────

        public sealed class VentToRiserPlan
        {
            public Vec3 E;            // đầu cụt nhánh gần trục hơn theo XY
            public double HMm;        // khoảng cách XY từ E tới trục
            public double TopZ;       // đỉnh ống đứng = LevelTrên + aboveMm
            public double WyeZ;       // Y trên trục = TopZ + H
            public bool InRange;      // zmin + margin ≤ WyeZ ≤ zmax − margin
            public readonly List<string> Errors = new List<string>();
            public readonly List<string> Warnings = new List<string>();
        }

        public static VentToRiserPlan VentToRiser(double rx, double ry, double riserZmin, double riserZmax, Vec3 b0, Vec3 b1,
                                                  double levelAboveZ, double aboveMm, double marginMm)
        {
            var p = new VentToRiserPlan();
            double d0 = b0.DistanceXY(new Vec3(rx, ry, 0)), d1 = b1.DistanceXY(new Vec3(rx, ry, 0));
            p.E = d0 <= d1 ? b0 : b1;
            p.HMm = Math.Min(d0, d1);
            p.TopZ = levelAboveZ + aboveMm;
            p.WyeZ = p.TopZ + p.HMm;
            p.InRange = p.WyeZ >= riserZmin + marginMm && p.WyeZ <= riserZmax - marginMm;
            if (!p.InRange) p.Errors.Add("Cao độ Y " + F(p.WyeZ, 1) + " mm NGOÀI phạm vi trục [" + F(riserZmin + marginMm, 1) + ", " + F(riserZmax - marginMm, 1) + "] — kéo dài trục hoặc đổi khoảng nâng");
            if (p.HMm < 1.0) p.Warnings.Add("Đầu cụt nằm ngay dưới trục (H ≈ 0): ống mồi và ống xiên dài gần 0; tool không chặn (auto-connect-bend.md TH8.2).");
            if (p.TopZ <= p.E.Z) p.Errors.Add("Đỉnh ống đứng " + F(p.TopZ, 1) + " không cao hơn đầu cụt " + F(p.E.Z, 1) + ": thông hơi phải đi LÊN");
            return p;
        }

        // ── TH7 — Y trên ống ngang (CreateWyeVerticalService.cs:180-204, :616-634) — CHỈ XEM TRƯỚC ──

        public sealed class WyeOnHorizontalPlan
        {
            public Vec3 S;                 // điểm đặt Y trên trục ống
            public double DistToEnd0Mm, DistToEnd1Mm;
            public int UpstreamEnd;        // 0 / 1; -1 = ống phẳng (tool dò qua ống kề, ở đây không dò được)
            public Vec3 DirToUpstreamXY;
            public double MainSlopePercent;
            public readonly List<string> Errors = new List<string>();
            public readonly List<string> Warnings = new List<string>();
        }

        public static WyeOnHorizontalPlan WyeOnHorizontal(Vec3 m0, Vec3 m1, Vec3 pick, double endMarginMm)
        {
            var p = new WyeOnHorizontalPlan();
            var axis = (m1 - m0);
            double len = axis.Length;
            if (len < 1e-9) { p.Errors.Add("Ống chính dài 0"); return p; }
            var u = axis.Normalized();
            if (Math.Abs(u.Z) >= 0.05) p.Errors.Add("Ống chính không nằm ngang (|dz| = " + F(Math.Abs(u.Z), 4) + " ≥ 0,05)");
            // Chiếu theo MẶT BẰNG (điểm chọn đến từ bản vẽ, không có z tin cậy), rồi lấy z trên trục ống;
            // handler của tool chiếu 3D điểm pick trên ống (BendRequestHandler.cs:1338) — hai cách trùng nhau khi pick nằm trên ống.
            double lenXY = axis.LengthXY;
            if (lenXY < 1e-9) { p.Errors.Add("Ống chính thẳng đứng"); return p; }
            var uxy = axis.NormalizedXY();
            double txy = (pick - m0).WithZ(0).Dot(uxy);
            if (txy < 0) txy = 0; if (txy > lenXY) txy = lenXY;
            double t = txy / lenXY * len;      // tham số dọc ống (3D) tương ứng
            p.S = m0 + u * t;
            p.DistToEnd0Mm = t; p.DistToEnd1Mm = len - t;   // khoảng cách 3D dọc ống, như CreateWyeVerticalService.cs:186
            if (p.DistToEnd0Mm < endMarginMm || p.DistToEnd1Mm < endMarginMm)
                p.Errors.Add("Điểm đặt cách đầu ống < " + F(endMarginMm, 0) + " mm — chọn gần giữa hơn");
            p.MainSlopePercent = SlopePercent(m0, m1);
            if (Math.Abs(m0.Z - m1.Z) >= WyeOnHorizontalFlatDzMm)
            {
                p.UpstreamEnd = m0.Z > m1.Z ? 0 : 1;
                p.DirToUpstreamXY = ((p.UpstreamEnd == 0 ? m0 : m1) - p.S).NormalizedXY();
            }
            else
            {
                p.UpstreamEnd = -1;
                p.DirToUpstreamXY = new Vec3(0, 0, 0);
                p.Warnings.Add("Ống chính phẳng (|Δz| < 2 mm): tool dò thượng lưu qua ống kề tối đa 3 bước; xem trước không dò được — truyền upstream_dir_deg.");
            }
            p.Warnings.Add("TH7 còn LỖI MỞ (nhánh Y ra thẳng đứng, bàn giao 22/05) — module 03 chỉ xem trước, không ghi.");
            return p;
        }

        // ── Y1 — Wye 45° tam giác cân trên ống thoát ngang (PipeWyeConnectorService.cs:3285-3396) ──

        public sealed class WyeIsoscelesPlan
        {
            public Vec3 Ep;            // đầu nhánh Z thấp hơn
            public Vec3 Hc;            // chân vuông góc của Ep lên trục ống chính (không gian)
            public double DMm;         // |Ep − Hc|
            public Vec3 Mhc;           // điểm đặt Wye
            public bool Downstream;    // Mhc về phía hạ lưu (tDown) hay thượng lưu (tUp)
            public bool NeedExtend;    // cả hai ứng viên ngoài ống ⇒ phải kéo dài ống chính
            public double ExtendMm;    // lượng kéo dài tối thiểu (kèm đệm 50 mm)
            public double HypotenuseMm; // D·√2
            public double ElbowAtEpDeg; // góc co tại Ep dự kiến (NaN nếu không tính được)
            /// <summary>(ep − mhc)·f với f = hướng chảy ống chính. Wye hạ lưu ⇒ −D (&lt; 0, ĐẠT); Wye thượng lưu (tUp) ⇒ +D (&gt; 0, TỪ CHỐI). Xem UpstreamDotOf.</summary>
            public double UpstreamDot;
            public readonly List<string> Errors = new List<string>();
            public readonly List<string> Warnings = new List<string>();
        }

        /// <summary>
        /// R3/Đ1: phép kiểm vị trí Wye bằng tích vô hướng. Theo hình học của tool (tDown = tFoot + σ·D, PipeWyeConnectorService.cs:3320,
        /// σ làm m̂·σ cùng chiều f): mhc_hạ lưu = hc + f·D ⇒ (ep − mhc)·f = (ep − hc)·f − D = −D &lt; 0; mhc_thượng lưu = hc − f·D ⇒ +D &gt; 0.
        /// ⇒ TỪ CHỐI khi giá trị này &gt; 0 (Wye thượng lưu, nước chảy ngược). Tin root ghi "&lt; 0 thì từ chối" là ngược dấu với số trên.
        /// </summary>
        public static double UpstreamDotOf(Vec3 ep, Vec3 wyePoint, Vec3 mainFlowDir)
        {
            return (ep - wyePoint).Dot(mainFlowDir.Normalized());
        }

        /// <summary>
        /// m0, m1: hai đầu ống chính (có dốc); bA, bB: hai đầu nhánh. ep = đầu nhánh Z thấp; hc = chân vuông góc;
        /// mhc = hc + m̂·σ·D về hạ lưu, không vừa thì thượng lưu, không vừa nữa thì kéo dài (lề 5 mm, đệm 50 mm).
        /// </summary>
        public static WyeIsoscelesPlan WyeIsosceles(Vec3 m0, Vec3 m1, Vec3 bA, Vec3 bB)
        {
            var p = new WyeIsoscelesPlan();
            var axis = m1 - m0; double lm = axis.Length;
            if (lm < 1e-9) { p.Errors.Add("Ống chính dài 0"); return p; }
            var mhat = axis.Normalized();
            var f = FlowDirection(m0, m1);
            if (f.Length < 0.5) { p.Errors.Add("Ống chính phẳng (không có dốc) — Y1 đòi ống chính có dốc"); return p; }
            double sigma = mhat.Dot(f) >= 0 ? 1 : -1;
            p.Ep = bA.Z <= bB.Z ? bA : bB;
            double tFoot = (p.Ep - m0).Dot(mhat);
            p.Hc = m0 + mhat * tFoot;
            p.DMm = p.Ep.DistanceTo(p.Hc);
            if (p.DMm < WyeIsoscelesMinDMm) { p.Errors.Add("Đầu thấp của nhánh nằm trên tim ống chính (D < 1 mm)"); return p; }
            p.HypotenuseMm = p.DMm * Math.Sqrt(2.0);
            double tDown = tFoot + sigma * p.DMm, tUp = tFoot - sigma * p.DMm, margin = WyeIsoscelesEdgeMarginMm;
            // R3 (giám khảo): Wye phải nằm HẠ LƯU chân vuông góc. Tool còn nhánh dự phòng tUp (PipeWyeConnectorService.cs:3324):
            // Wye nằm thượng lưu ⇒ ống cầu đổ ngược chiều ống chính ⇒ lõi TỪ CHỐI, không dùng tUp.
            p.Mhc = m0 + mhat * tDown; p.Downstream = true;
            if (!(tDown >= margin && tDown <= lm - margin))
            {
                bool upFits = tUp >= margin && tUp <= lm - margin;
                double needDown = tDown < margin ? margin - tDown + WyeIsoscelesExtendPadMm : tDown - (lm - margin) + WyeIsoscelesExtendPadMm;
                double needUp = tUp < margin ? margin - tUp + WyeIsoscelesExtendPadMm : (tUp > lm - margin ? tUp - (lm - margin) + WyeIsoscelesExtendPadMm : 0);
                if (upFits || needUp < needDown)
                    p.Errors.Add("Điểm đặt Wye hạ lưu (" + F(tDown, 0) + " mm dọc ống) ngoài ống chính dài " + F(lm, 0) + " mm; tool sẽ rơi về ứng viên THƯỢNG LƯU (nước chảy ngược) — từ chối (R3). Kéo dài ống chính về hạ lưu hoặc chọn nhánh khác.");
                else
                {
                    p.NeedExtend = true; p.ExtendMm = needDown;
                    p.Warnings.Add("Ứng viên hạ lưu ngoài ống chính: tool sẽ kéo dài ống chính " + F(p.ExtendMm, 0) + " mm về hạ lưu (trần MaxExtendMainMm); lõi đọc lại vị trí Wye sau dựng.");
                }
            }
            p.UpstreamDot = UpstreamDotOf(p.Ep, p.Mhc, f);
            if (p.UpstreamDot > 0) p.Errors.Add("R3: (ep − mhc)·f = " + F(p.UpstreamDot, 1) + " > 0 ⇒ Wye ở THƯỢNG LƯU — từ chối.");
            // Co tại Ep: góc giữa hướng nhánh (từ Ep ra đầu kia) và hướng ống cầu (từ Ep về Mhc).
            var other = bA.Z <= bB.Z ? bB : bA;
            var branchOut = (other - p.Ep);
            var bridgeOut = (p.Mhc - p.Ep);
            p.ElbowAtEpDeg = ElbowDeflectionDeg(branchOut, bridgeOut);
            if (!double.IsNaN(p.ElbowAtEpDeg) && !IsBendOk(p.ElbowAtEpDeg, FittingAngleToleranceDeg))
                p.Warnings.Add("Co tại đầu nhánh dự kiến " + F(p.ElbowAtEpDeg, 2) + "° (khác 45°): chỉ đúng 45° khi nhánh song song hoặc vuông góc cùng mặt phẳng (auto-connect-y.md Y1.3).");
            return p;
        }

        // ── Y2–Y5 — phân loại ca nối thông hơi vào ống thoát ngang (PipeWyeConnectorService.cs:202-228, :1456-1494) ──

        public sealed class VentConnectPlan
        {
            public string Case;            // Y2 | refused   (Y3/Y4/Y5 — ca song song — lõi KHÔNG cho gọi, Đ1 mục 0d)
            public bool Parallel;
            public double CheckKcMm;       // chênh cao đầu vent so với trung điểm ống thoát (chỉ để báo cho ca song song)
            public double KcMm, DropMm;    // Y2: |hc − ep| và |drainPt − hc|
            public Vec3 Ep, Hc, DrainPt;   // Y2: đầu vent gần ống thoát; co tại hc (cao độ vent); tê tại drainPt trên lưng ống thoát
            public double DrainParamMm;    // vị trí drainPt dọc ống thoát tính từ m0 (mm)
            public bool WillClamp;         // drainPt rơi ngoài [100 ; Lm − 100] ⇒ tool kẹp (PipeWyeConnectorService.cs:1257-1261) ⇒ ống thả không còn đứng
            public bool HcAboveDrain;      // hc.z > drainPt.z — thông hơi phải NẰM TRÊN ống thoát
            public readonly List<string> Errors = new List<string>();
            public readonly List<string> LawNotes = new List<string>();
        }

        /// <summary>Lề kẹp drainPt dọc ống thoát (PipeWyeConnectorService.cs:1257).</summary>
        public const double VentDrainClampMm = 100.0;

        /// <summary>
        /// V06 (ca G08, `ConnectVent` → `ConnectVentSameZDrop2B`, PipeWyeConnectorService.cs:1191-1437). Chỉ cho ca Y2 (vent KHÔNG song song):
        /// co tại hc = ep + v·t ở cao độ ống thông hơi (:1248), tê tại drainPt trên lưng ống thoát (:1259-1261).
        /// TỪ CHỐI trước khi gọi khi (mục 0d Đ1 của bo-hinh-hoc-noi-ong.md): song song trên mặt bằng (|f_xy·v_xy| > 0,95, :208);
        /// phép kẹp 100 sẽ xảy ra; KC &lt; 150 hoặc drop &lt; 150 (:1283); hc.z ≤ drainPt.z. Tắt Trim-Connect không đủ (song song vẫn vào Y3/Y5).
        /// </summary>
        public static VentConnectPlan VentConnectClassify(Vec3 m0, Vec3 m1, Vec3 v0, Vec3 v1, double thresholdMm)
        {
            var p = new VentConnectPlan();
            var f = FlowDirection(m0, m1);
            if (f.Length < 0.5) { p.Case = "refused"; p.Errors.Add("Ống thoát phẳng — ConnectVent đòi ống thoát có dốc"); return p; }
            var fxy = f.NormalizedXY(); var vxy = (v1 - v0).NormalizedXY();
            if (vxy.LengthXY < 0.5) { p.Case = "refused"; p.Errors.Add("Vent thẳng đứng — không phải ca Y2"); return p; }
            p.Parallel = Math.Abs(fxy.Dot(vxy)) > VentParallelDot;
            if (p.Parallel)
            {
                var mid = (m0 + m1) * 0.5;
                var mHigh = m0.Z >= m1.Z ? m0 : m1;
                var pointVent = v0.DistanceTo(mHigh) <= v1.DistanceTo(mHigh) ? v0 : v1;
                p.CheckKcMm = Math.Round(Math.Abs(pointVent.Z - mid.Z));
                p.Case = "refused";
                p.Errors.Add("Vent song song ống thoát trên mặt bằng (|f·v| > 0,95): tool sẽ rơi vào Y3 (chênh " + F(p.CheckKcMm, 0) + " < " + F(thresholdMm, 0) + ") hoặc Y5 (tê 90° + hai co 90°) dù đã tắt Trim-Connect — V06 chỉ cho ca Y2, từ chối.");
                p.LawNotes.Add("Y3/Y5 tạo tê 90° xoay và co 90°; Y4 (Trim-Connect) đổi cao độ ống thông hơi (trái V03).");
                return p;
            }
            // Y2: kéo vent theo phương của nó tới trên tim ống thoát rồi thả đứng
            bool epIsV0 = DistToLineXY(v0, m0, m1) <= DistToLineXY(v1, m0, m1);
            var ep = epIsV0 ? v0 : v1;
            var far = epIsV0 ? v1 : v0;
            var v = (ep - far).NormalizedXY(); var d = (m1 - m0).NormalizedXY();
            double det = v.X * (-d.Y) + d.X * v.Y;
            if (Math.Abs(det) < 1e-9) { p.Case = "refused"; p.Errors.Add("det ≈ 0 (vent và ống thoát trùng phương)"); return p; }
            double t = (-(m0.X - ep.X) * d.Y + d.X * (m0.Y - ep.Y)) / det;
            var hc = ep + v * t;
            var a = m1 - m0;
            double s = Math.Abs(a.X) > Math.Abs(a.Y) ? (hc.X - m0.X) / a.X : (hc.Y - m0.Y) / a.Y;
            var drainPt = m0 + a * s;
            double lm = a.Length;
            p.Ep = ep; p.Hc = hc; p.DrainPt = drainPt;
            p.DrainParamMm = s * lm;
            p.WillClamp = p.DrainParamMm < VentDrainClampMm || p.DrainParamMm > lm - VentDrainClampMm;
            p.KcMm = hc.DistanceTo(ep); p.DropMm = drainPt.DistanceTo(hc);
            p.HcAboveDrain = hc.Z > drainPt.Z;
            if (p.WillClamp) p.Errors.Add("Điểm đặt tê (" + F(p.DrainParamMm, 0) + " mm dọc ống thoát dài " + F(lm, 0) + ") ngoài [" + F(VentDrainClampMm, 0) + " ; Lm − " + F(VentDrainClampMm, 0) + "]: tool sẽ KẸP về lề ⇒ ống thả không còn thẳng đứng — từ chối.");
            if (p.KcMm < thresholdMm) p.Errors.Add("KC = " + F(p.KcMm, 1) + " < " + F(thresholdMm, 0) + " mm: nhánh SHORT chưa cài trong tool (:1283) — từ chối.");
            if (p.DropMm < thresholdMm) p.Errors.Add("drop = " + F(p.DropMm, 1) + " < " + F(thresholdMm, 0) + " mm: nhánh SHORT chưa cài trong tool (:1283) — từ chối.");
            if (!p.HcAboveDrain) p.Errors.Add("Ống thông hơi (z " + F(hc.Z, 1) + ") không nằm TRÊN ống thoát (z " + F(drainPt.Z, 1) + "): tay tê luôn hướng lên (:1354), ống thả sẽ đi xuống — từ chối (V03).");
            p.Case = p.Errors.Count == 0 ? "Y2" : "refused";
            p.LawNotes.Add("Y2 (V06, đúng như tool): tê trên lưng ống thoát tay hướng LÊN, ống đứng đi lên tới cao độ ống thông hơi, co tại đầu vent.");
            return p;
        }

        /// <summary>Viết tắt hệ thoát mà AutoConnectY coi là hợp lệ (DrainageAbbreviationService.cs:19). Chỉ dùng để cảnh báo, không chặn.</summary>
        public static readonly string[] KnownDrainAbbrevs = { "SP", "WP", "KP", "RW", "RP", "RWP", "WW", "SW", "GI" };

        public static bool IsKnownDrainAbbrev(string abbrev)
        {
            string a = (abbrev ?? "").Trim().ToUpperInvariant();
            foreach (var k in KnownDrainAbbrevs) if (a == k) return true;
            return false;
        }

        /// <summary>Kết quả nhận cặp (ống thông hơi, ống thoát hệ khác) cho V06.</summary>
        public sealed class VentDrainPair
        {
            public int VentIndex = -1;     // 0 hoặc 1: ống nào là thông hơi
            public string VentAbbrev, DrainAbbrev;
            public bool DrainAbbrevKnown;  // ký hiệu hệ thoát có trong danh sách của AutoConnectY (SP/WP/KP/RW/RP/RWP/WW/SW/GI) — chỉ cảnh báo
            public string Error;
        }

        /// <summary>
        /// V06: ống thông hơi nối ống thoát của HỆ KHÁC (WP, SP…). Hai ống phải thuộc hai hệ: đúng một ống là VP (nhận theo
        /// IsVentPipe của tool: ký hiệu VP/VENT hoặc tên hệ chứa VENT/VP), ống kia không phải VP và khác ký hiệu hệ.
        /// Cùng hệ hoặc không ống nào là VP ⇒ từ chối (Error).
        /// </summary>
        public static VentDrainPair ClassifyVentDrainPair(string abbrevA, bool isVentA, string abbrevB, bool isVentB)
        {
            var r = new VentDrainPair();
            string a = (abbrevA ?? "").Trim(), b = (abbrevB ?? "").Trim();
            if (isVentA && isVentB) { r.Error = "Cả hai ống đều là hệ thông hơi (" + a + ", " + b + ") — V06 cần một ống thoát hệ khác (WP/SP)"; return r; }
            if (!isVentA && !isVentB) { r.Error = "Không ống nào thuộc hệ thông hơi (" + a + ", " + b + ") — V06 cần đúng một ống VP"; return r; }
            if (string.Equals(a, b, StringComparison.OrdinalIgnoreCase) && a.Length > 0) { r.Error = "Hai ống cùng ký hiệu hệ '" + a + "' — V06 chỉ nối hai hệ khác nhau"; return r; }
            r.VentIndex = isVentA ? 0 : 1;
            r.VentAbbrev = isVentA ? a : b;
            r.DrainAbbrev = isVentA ? b : a;
            r.DrainAbbrevKnown = IsKnownDrainAbbrev(r.DrainAbbrev);
            return r;
        }

        private static double DistToLineXY(Vec3 pt, Vec3 a, Vec3 b)
        {
            var d = (b - a).NormalizedXY();
            if (d.LengthXY < 0.5) return pt.DistanceXY(a);
            var p0 = a.WithZ(0); var q = pt.WithZ(0);
            double t = (q - p0).Dot(d);
            return q.DistanceXY(p0 + d * t);
        }

        // ── Kiểm tuyến theo luật gốc (API gom số đo từ model rồi gọi) ───────────────────────

        public sealed class PipeFacts
        {
            public long Id;
            public Vec3 A, B;
            public bool IsVent;
        }

        public sealed class FittingFacts
        {
            public long Id;
            public Vec3 Origin;
            /// <summary>Mỗi cổng đã nối với ống: hướng đi RA khỏi phụ kiện dọc ống, z đầu xa, ống có phải thông hơi, id ống (cùng chỉ số).</summary>
            public readonly List<Vec3> OutDirs = new List<Vec3>();
            public readonly List<double> FarEndZ = new List<double>();
            public readonly List<bool> IsVent = new List<bool>();
            /// <summary>Id ống nối ở từng cổng (H5: để nối các ống thành TUYẾN khi chấm V03). API điền; selftest điền tay.</summary>
            public readonly List<long> PipeIds = new List<long>();
            public int ConnectorCount;
            /// <summary>Đi thẳng xuống từ phụ kiện này gặp bẫy (ống đứng của phễu). API điền.</summary>
            public bool TrapBelow;
        }

        /// <summary>Nhánh NGANG 90° trên ống ĐỨNG, ngay phía trên bẫy của phễu — vị trí duy nhất mẫu chủ dự án chọn có Y 90°.</summary>
        public static bool IsFunnelStackWye(FittingFacts f, double toleranceDeg)
        {
            if (!f.TrapBelow || f.OutDirs.Count != 3) return false;
            int bi; double a = BranchAngleDeg(f.OutDirs, out bi);
            if (double.IsNaN(a) || Math.Abs(a - 90.0) > toleranceDeg || ZSignOf(f.OutDirs[bi]) != 0) return false;
            for (int i = 0; i < 3; i++) if (i != bi && Math.Abs(f.OutDirs[i].Normalized().Z) < VerticalDirZ) return false;
            return true;
        }

        /// <summary>
        /// Chấm một tuyến: dốc từng ống ngang không phải thông hơi (1 % ± tol); co 2 cổng trên ống thoát phải 45° ± tol
        /// (bỏ qua măng sông, độ gãy &lt; CouplingDeflectionDeg); phụ kiện 3 cổng: góc nhánh 45° hoặc 135° ± tol;
        /// co trên ống thông hơi: không ống nào đi xuống; ống thông hơi ngang: tim đúng expectedVentCenterZ ± zTol nếu có.
        /// </summary>
        public static List<RuleViolation> CheckRoute(IList<PipeFacts> pipes, IList<FittingFacts> fittings,
                                                     double expectedSlopePercent, double slopeTolPercent, double angleTolDeg,
                                                     double? expectedVentCenterZ, double zTolMm)
        {
            return CheckRoute(pipes, fittings, expectedSlopePercent, slopeTolPercent, angleTolDeg, expectedVentCenterZ, zTolMm, null);
        }

        public static List<RuleViolation> CheckRoute(IList<PipeFacts> pipes, IList<FittingFacts> fittings,
                                                     double expectedSlopePercent, double slopeTolPercent, double angleTolDeg,
                                                     double? expectedVentCenterZ, double zTolMm, string ventRule)
        {
            return CheckRoute(pipes, fittings, expectedSlopePercent, slopeTolPercent, angleTolDeg, expectedVentCenterZ, zTolMm, ventRule, null);
        }

        /// <param name="ventRule">Mã luật cao độ thông hơi đang áp ("V01" hay "V02") để gắn vào vi phạm cao độ; null ⇒ "V01/V02".</param>
        /// <param name="ventRiserId">Id ống VP đứng làm TRỤC (đích của V03); null ⇒ tự chọn ống VP đứng có đỉnh cao nhất trong pipes.</param>
        public static List<RuleViolation> CheckRoute(IList<PipeFacts> pipes, IList<FittingFacts> fittings,
                                                     double expectedSlopePercent, double slopeTolPercent, double angleTolDeg,
                                                     double? expectedVentCenterZ, double zTolMm, string ventRule, long? ventRiserId)
        {
            var v = new List<RuleViolation>();
            foreach (var p in pipes)
            {
                var o = Classify(p.A, p.B);
                if (o == PipeOrientation.Horizontal && !p.IsVent)
                {
                    double s = SlopePercent(p.A, p.B);
                    if (!IsSlopeOk(s, expectedSlopePercent, slopeTolPercent))
                        v.Add(new RuleViolation { Code = "slope_out_of_range", Rule = "D01", ElementId = p.Id, Value = s,
                            Expected = F(expectedSlopePercent, 2) + " % ± " + F(slopeTolPercent, 2),
                            Message = "Ống " + p.Id + " dốc " + F(s, 2) + " % (luật D01: " + F(expectedSlopePercent, 2) + " % về trục)" });
                }
                if (o == PipeOrientation.Horizontal && p.IsVent && expectedVentCenterZ.HasValue)
                {
                    double worst = Math.Max(Math.Abs(p.A.Z - expectedVentCenterZ.Value), Math.Abs(p.B.Z - expectedVentCenterZ.Value));
                    if (worst > zTolMm)
                        v.Add(new RuleViolation { Code = "vent_elevation_mismatch", Rule = ventRule ?? "V01/V02", ElementId = p.Id, Value = worst,
                            Expected = "tim = " + F(expectedVentCenterZ.Value, 1) + " mm ± " + F(zTolMm, 1),
                            Message = "Ống thông hơi " + p.Id + " lệch cao độ tim " + F(worst, 1) + " mm so với cao độ luật " + (ventRule ?? "V01/V02") });
                }
            }
            foreach (var f in fittings)
            {
                int n = f.OutDirs.Count;
                bool allVent = n > 0;
                foreach (var iv in f.IsVent) allVent &= iv;
                if (n == 2)
                {
                    double defl = ElbowDeflectionDeg(f.OutDirs[0], f.OutDirs[1]);
                    if (!double.IsNaN(defl) && defl >= CouplingDeflectionDeg && !allVent && !IsBendOk(defl, angleTolDeg))
                        v.Add(new RuleViolation { Code = "bend_not_45", Rule = "B01", ElementId = f.Id, Value = defl, Expected = "45° ± " + F(angleTolDeg, 1),
                            Message = "Co " + f.Id + " trên ống hệ thoát gãy " + F(defl, 1) + "° (luật B01: ống thoát WP/SP/RP đổi hướng bằng bend 45°, không dùng co 90°; chỉ VP được dùng co)" });
                }
                else if (n >= 3)
                {
                    int bi;
                    double ang = BranchAngleDeg(f.OutDirs, out bi);
                    bool branchVent = bi >= 0 && bi < f.IsVent.Count && f.IsVent[bi];
                    if (allVent)
                    {
                        // F01: hệ VP dùng tee, không dùng Wye — nhưng V05 (cổ cò TH6) đặt Y 135° trên trục VP đã được chốt ⇒ mức cảnh báo.
                        if (IsWyeAngleOk(ang, angleTolDeg))
                            v.Add(new RuleViolation { Code = "wye_on_vent", Rule = "F01", Severity = "warning", ElementId = f.Id, Value = ang, Expected = "tee 90° trên hệ VP (ngoại lệ V05: Y 135° cổ cò)",
                                Message = "Phụ kiện 3 cổng " + f.Id + " trên hệ VP có góc nhánh " + F(ang, 1) + "° (Wye): luật chung VP dùng tee; chấp nhận nếu là cổ cò V05" });
                    }
                    else if (branchVent)
                    {
                        // H5/V06: tê (hay Y) trên ống thoát mang CHÂN THÔNG HƠI (G08: tê 90° trên lưng ống thoát, tay hướng LÊN) — góc 90° là của tool,
                        // KHÔNG phải Y01 (Y01 chỉ áp khi nhánh là ống thoát). Tay chếch XUỐNG ⇒ ống thông hơi chui xuống dưới ống thoát ⇒ V03.
                        int zs = WyeBranchZSign(f.OutDirs);
                        if (zs < 0)
                            v.Add(new RuleViolation { Code = "vent_goes_down", Rule = "V03", ElementId = f.Id, Value = ang, Expected = "tay nhánh thông hơi chếch LÊN (dấu Z +1)",
                                Message = "Phụ kiện " + f.Id + " trên ống thoát có nhánh thông hơi chếch XUỐNG (luật V03/V06: chân thông hơi đi LÊN khỏi lưng ống thoát)" });
                    }
                    else if (IsFunnelStackWye(f, angleTolDeg))
                        v.Add(new RuleViolation { Code = "wye_90_on_funnel_stack", Rule = "Y01", Severity = "warning", ElementId = f.Id, Value = ang, Expected = "45° hoặc 135° (chờ chủ dự án: có miễn cho ống đứng của phễu không)",
                            Message = "Phụ kiện " + f.Id + " có nhánh ngang 90° trên ống đứng của phễu, phía trên bẫy: đúng như bộ mẫu nhưng trái luật Y01 — chờ chủ dự án quyết" });
                    else if (!IsWyeAngleOk(ang, angleTolDeg))
                        v.Add(new RuleViolation { Code = "wye_angle_not_45_135", Rule = "Y01", ElementId = f.Id, Value = ang, Expected = "45° hoặc 135° ± " + F(angleTolDeg, 1),
                            Message = "Phụ kiện 3 cổng " + f.Id + " trên ống hệ thoát có góc nhánh " + F(ang, 1) + "° (luật Y01: ống thoát nối nhánh bằng Wye 45° hoặc 135°, không dùng tee vuông góc)" });
                }
            }
            // V03 theo TUYẾN (H5): thay phép "đầu xa thấp hơn phụ kiện" cũ — phép cũ báo oan ống đứng của trục, ống đứng lên từ lưng ống thoát (V06)
            // và ống đứng của V04 vì mọi ống đứng đều có một đầu thấp hơn phụ kiện.
            v.AddRange(CheckVentRoute(pipes, fittings, ventRiserId));
            return v;
        }

        /// <summary>Dung sai XY để coi một ống VP đứng khác là một ĐOẠN của trục (cùng tim với ống trục).</summary>
        public const double RiserAxisXyTolMm = 5.0;

        /// <summary>
        /// V03 theo TUYẾN (H5). Luật: đi dọc tuyến VỀ PHÍA TRỤC, đoạn sau không thấp hơn đoạn trước. Cách chấm: từ ống trục đi ra xa (BFS) qua
        /// các ống thông hơi kề nhau tại phụ kiện (FittingFacts.PipeIds); với mỗi ống không phải đoạn trục, đầu RA (sát phụ kiện vừa đi qua,
        /// phía trục) không được THẤP hơn đầu VÀO (đầu kia) quá VentDownToleranceMm. Ống đứng của trục (cùng tim, bỏ qua), ống đứng lên từ
        /// lưng ống thoát (V06) và ống đứng của V04 đều có đầu phía trục cao hơn ⇒ hợp lệ; ống đứng đi XUỐNG về phía trục ⇒ vi phạm.
        /// Trục: ventRiserId nếu có trong pipes; không thì ống VP đứng có đỉnh cao nhất; không có ⇒ một cảnh báo vent_riser_not_found.
        /// Ống VP không nối tới trục qua các ống đã cho ⇒ một cảnh báo vent_not_reached (chưa chấm được).
        /// </summary>
        public static List<RuleViolation> CheckVentRoute(IList<PipeFacts> pipes, IList<FittingFacts> fittings, long? ventRiserId)
        {
            var v = new List<RuleViolation>();
            var byId = new Dictionary<long, PipeFacts>();
            foreach (var p in pipes) if (p.IsVent && !byId.ContainsKey(p.Id)) byId[p.Id] = p;
            if (byId.Count == 0) return v;
            PipeFacts riser = null;
            if (ventRiserId.HasValue) byId.TryGetValue(ventRiserId.Value, out riser);
            if (riser == null)
                foreach (var p in byId.Values)
                    if (Classify(p.A, p.B) == PipeOrientation.Vertical && (riser == null || Math.Max(p.A.Z, p.B.Z) > Math.Max(riser.A.Z, riser.B.Z))) riser = p;
            if (riser == null)
            {
                v.Add(new RuleViolation { Code = "vent_riser_not_found", Rule = "V03", Severity = "warning", ElementId = 0, Value = byId.Count, Expected = "một ống VP đứng trong pipe_ids (hoặc riser_id)",
                    Message = "Tuyến có " + byId.Count + " ống thông hơi nhưng không có ống VP đứng làm trục ⇒ V03 (về phía trục không đoạn nào thấp hơn đoạn trước) chưa chấm được; truyền riser_id hoặc thêm ống trục vào pipe_ids." });
                return v;
            }
            var axis = new Vec3(riser.A.X, riser.A.Y, 0);
            Func<PipeFacts, bool> isRiserSeg = p => Classify(p.A, p.B) == PipeOrientation.Vertical && p.A.DistanceXY(axis) <= RiserAxisXyTolMm && p.B.DistanceXY(axis) <= RiserAxisXyTolMm;
            var adj = new Dictionary<long, List<KeyValuePair<long, FittingFacts>>>();
            foreach (var f in fittings)
                for (int i = 0; i < f.PipeIds.Count; i++)
                    for (int j = 0; j < f.PipeIds.Count; j++)
                    {
                        if (i == j || !byId.ContainsKey(f.PipeIds[i]) || !byId.ContainsKey(f.PipeIds[j])) continue;
                        List<KeyValuePair<long, FittingFacts>> l;
                        if (!adj.TryGetValue(f.PipeIds[i], out l)) { l = new List<KeyValuePair<long, FittingFacts>>(); adj[f.PipeIds[i]] = l; }
                        l.Add(new KeyValuePair<long, FittingFacts>(f.PipeIds[j], f));
                    }
            var seen = new HashSet<long> { riser.Id };
            var queue = new Queue<long>(); queue.Enqueue(riser.Id);
            while (queue.Count > 0)
            {
                long cur = queue.Dequeue();
                List<KeyValuePair<long, FittingFacts>> l;
                if (!adj.TryGetValue(cur, out l)) continue;
                foreach (var kv in l)
                {
                    long nid = kv.Key;
                    if (seen.Contains(nid)) continue;
                    seen.Add(nid); queue.Enqueue(nid);
                    var q = byId[nid]; var f = kv.Value;
                    if (isRiserSeg(q)) continue;   // đoạn trục: không chấm
                    bool aNear = q.A.DistanceTo(f.Origin) <= q.B.DistanceTo(f.Origin);
                    var exitEnd = aNear ? q.A : q.B;    // phía trục (sát phụ kiện vừa đi qua)
                    var entryEnd = aNear ? q.B : q.A;   // phía xa
                    if (VentGoesDown(entryEnd.Z, exitEnd.Z, VentDownToleranceMm))
                        v.Add(new RuleViolation { Code = "vent_goes_down", Rule = "V03", ElementId = q.Id, Value = entryEnd.Z - exitEnd.Z, Expected = "đầu phía trục ≥ đầu phía xa (về phía trục không thấp hơn đoạn trước)",
                            Message = "Ống thông hơi " + q.Id + " đi XUỐNG " + F(entryEnd.Z - exitEnd.Z, 1) + " mm về phía trục " + riser.Id + " (qua phụ kiện " + f.Id + ") — luật V03: gặp va chạm chỉ được co LÊN, không đoạn nào thấp hơn đoạn trước" });
                }
            }
            var unreached = new List<long>();
            foreach (var id in byId.Keys) if (!seen.Contains(id)) unreached.Add(id);
            if (unreached.Count > 0)
                v.Add(new RuleViolation { Code = "vent_not_reached", Rule = "V03", Severity = "warning", ElementId = unreached[0], Value = unreached.Count, Expected = "mọi ống VP nối tới trục qua các ống trong pipe_ids",
                    Message = unreached.Count + " ống thông hơi không nối tới trục " + riser.Id + " qua các ống đã cho (" + string.Join(", ", unreached) + ") ⇒ chưa chấm V03 cho các ống này." });
            return v;
        }

        // ── Đọc lại sau dựng (H1): so GÓC CO thật với điểm lý thuyết ──────────────────────────

        /// <summary>
        /// Giao (gần đúng) của hai đường thẳng 3D qua a0→a1 và b0→b1: trung điểm đoạn vuông góc chung; gapMm = độ dài đoạn đó
        /// (0 khi hai trục cắt nhau thật). Hai trục song song hoặc một trục suy biến ⇒ (NaN, NaN, NaN), gapMm = NaN.
        /// </summary>
        public static Vec3 AxesCorner(Vec3 a0, Vec3 a1, Vec3 b0, Vec3 b1, out double gapMm)
        {
            gapMm = double.NaN;
            var nan = new Vec3(double.NaN, double.NaN, double.NaN);
            var u = (a1 - a0).Normalized(); var w = (b1 - b0).Normalized();
            if (u.Length < 0.5 || w.Length < 0.5) return nan;
            var w0 = a0 - b0;
            double b = u.Dot(w), d = u.Dot(w0), e = w.Dot(w0);
            double denom = 1.0 - b * b;
            if (denom < 1e-12) return nan;
            double s = (b * e - d) / denom, t = (e - b * d) / denom;
            var pa = a0 + u * s; var pb = b0 + w * t;
            gapMm = pa.DistanceTo(pb);
            var corner = (pa + pb) * 0.5;
            return corner;
        }

        /// <summary>
        /// H1: khoảng cách từ góc co THẬT (giao hai trục ống kề co) tới điểm lý thuyết. Sau NewElbowFitting đầu ống bị rút lùi một đoạn
        /// thân co (PipeChainBuilder.cs:874: 50–75 mm) nên so ĐẦU ỐNG với điểm lý thuyết luôn lệch; so giao hai trục thì thân co dài bao
        /// nhiêu cũng không ảnh hưởng, còn lệch thật 10 mm vẫn lộ. Trả NaN khi hai trục song song.
        /// </summary>
        public static double CornerOffsetMm(Vec3 a0, Vec3 a1, Vec3 b0, Vec3 b1, Vec3 expected, out Vec3 corner, out double gapMm)
        {
            corner = AxesCorner(a0, a1, b0, b1, out gapMm);
            if (double.IsNaN(corner.X)) return double.NaN;
            return corner.DistanceTo(expected);
        }

        // ── Quét vùng (H6) ──────────────────────────────────────────────────────────────────

        /// <summary>
        /// Toạ độ lưới từ min tới max theo bước step. MÉP max luôn được quét kể cả khi (max − min) không chia hết cho step
        /// (0..1200 bước 500 ⇒ 0, 500, 1000, 1200); chia hết thì không trùng điểm (0..1000 ⇒ 0, 500, 1000). step ≤ 0 hay max &lt; min ⇒ rỗng.
        /// </summary>
        public static List<double> GridCoords(double min, double max, double step)
        {
            var l = new List<double>();
            if (step <= 0 || max < min) return l;
            for (double x = min; x <= max + 1e-9; x += step) l.Add(Math.Min(x, max));
            double last = l[l.Count - 1];
            if (max - last > 1e-9) l.Add(max);
            return l;
        }

        /// <summary>Số điểm lưới (nx × ny) của vùng — để kiểm trần max_points TRƯỚC khi quét.</summary>
        public static int GridCount(double xMin, double xMax, double yMin, double yMax, double step)
        {
            return GridCoords(xMin, xMax, step).Count * GridCoords(yMin, yMax, step).Count;
        }

        public sealed class BeamSourceMerge
        {
            public double GridMinBotZ, BboxMinBotZ;   // NaN khi nguồn đó không thấy đà
            public double ControlMinBotZ;              // min hai nguồn; NaN khi cả hai không thấy
            public string Source;                      // "grid" | "bbox" | "both" | "none" — nguồn cho ra min
            public bool Mismatch;                      // chỉ một nguồn thấy đà, hoặc hai nguồn lệch quá tol
            public string Note;
        }

        /// <summary>
        /// H6: gộp hai nguồn đáy đà của zone_scan — (1) lưới điểm qua AutoCeilingZService.ScanBeams (đòi đường đứng tại điểm cắt khối đặc,
        /// nên lưới 500 có thể SÓT đà hẹp 200–300 nằm giữa hai hàng điểm) và (2) giao hình bao dầm với vùng quét. Lấy MIN hai nguồn làm
        /// mốc; hai nguồn lệch quá tolMm hoặc chỉ một nguồn thấy ⇒ Mismatch kèm Note để người dùng kiểm lại.
        /// </summary>
        public static BeamSourceMerge MergeBeamSources(double gridMinBotZ, double bboxMinBotZ, double tolMm)
        {
            var m = new BeamSourceMerge { GridMinBotZ = gridMinBotZ, BboxMinBotZ = bboxMinBotZ };
            bool g = !double.IsNaN(gridMinBotZ), b = !double.IsNaN(bboxMinBotZ);
            if (!g && !b) { m.ControlMinBotZ = double.NaN; m.Source = "none"; return m; }
            if (g && b)
            {
                m.ControlMinBotZ = Math.Min(gridMinBotZ, bboxMinBotZ);
                m.Source = Math.Abs(gridMinBotZ - bboxMinBotZ) <= tolMm ? "both" : (gridMinBotZ <= bboxMinBotZ ? "grid" : "bbox");
                m.Mismatch = Math.Abs(gridMinBotZ - bboxMinBotZ) > tolMm;
                if (m.Mismatch) m.Note = "Hai nguồn đáy đà lệch " + F(Math.Abs(gridMinBotZ - bboxMinBotZ), 1) + " mm (lưới " + F(gridMinBotZ, 1) + ", hình bao " + F(bboxMinBotZ, 1) + "): lấy min " + F(m.ControlMinBotZ, 1) + "; kiểm lại đà tại vùng (lưới sót đà hẹp hay hình bao dính đà xéo ngoài vùng).";
                return m;
            }
            m.ControlMinBotZ = g ? gridMinBotZ : bboxMinBotZ;
            m.Source = g ? "grid" : "bbox";
            m.Mismatch = true;
            m.Note = g ? "Chỉ lưới điểm thấy đà (" + F(gridMinBotZ, 1) + "), hình bao dầm không thấy: kiểm lại phạm vi Z/link của dầm."
                       : "Chỉ hình bao dầm thấy đà (" + F(bboxMinBotZ, 1) + "), lưới điểm không cắt được đà nào: có thể đà hẹp nằm giữa hai hàng lưới — lấy mốc theo hình bao.";
            return m;
        }

        // ── Tiện ích ────────────────────────────────────────────────────────────────────────

        public static string F(double v, int digits)
        {
            if (double.IsNaN(v)) return "NaN";
            return v.ToString("F" + digits, CultureInfo.InvariantCulture);
        }

        public static double MmToFt(double mm) { return mm / FeetToMm; }
        public static double FtToMm(double ft) { return ft * FeetToMm; }
    }

    // ═══════════════════════════════════════════════════════════════════════════════════════
    //  DRN-02 (29/12/2026) — bộ mẫu PP và trục riser chủ dự án chọn trong template.
    //  Vẫn THUẦN (không Revit, không Newtonsoft). Đơn vị mm, góc độ, dốc PHẦN TRĂM.
    //  Nguồn viết tắt: [MẪU] = revit-agent-drainage/references/bo-mau-pp-va-truc-riser.json (+ .md);
    //  [ĐO] = số đo thô của bộ mẫu (id phần tử ghi ở ca kiểm tương ứng trong selftest, không ghi trong lõi); [CỠ] = co-ong-upvc-pp.json;
    //  [KG] = khong-gian-va-ban-ve-top.md. Số nào không có trong mẫu thì hàm TỪ CHỐI hoặc đòi tham số, không tự đặt.
    // ═══════════════════════════════════════════════════════════════════════════════════════

    /// <summary>Một cổng của phụ kiện; OutDir là hướng RA khỏi phụ kiện, đơn vị.</summary>
    public sealed class PortFacts { public Vec3 Origin, OutDir; }

    /// <summary>Chân lơi: khoảng cách từ tâm lơi (giao hai trục) tới mặt cổng, mm.</summary>
    public sealed class ElbowLegs
    {
        public double ShortMm, LongMm;
        public double BendDeg = 45;
        public string Source;
        public ElbowLegs(double shortMm, double longMm, string source) { ShortMm = Math.Min(shortMm, longMm); LongMm = Math.Max(shortMm, longMm); Source = source; }
        public ElbowLegs(double shortMm, double longMm, string source, double bendDeg) : this(shortMm, longMm, source) { BendDeg = bendDeg; }
        public double Sum { get { return ShortMm + LongMm; } }
    }

    /// <summary>Kích thước Y: hai chân trục chạy và chân nhánh, mm.</summary>
    public sealed class WyeLegs
    {
        public double RunAMm, RunBMm, BranchMm;
        public string Source;
        public WyeLegs(double a, double b, double branch, string source) { RunAMm = a; RunBMm = b; BranchMm = branch; Source = source; }
    }

    /// <summary>Một dòng của bảng cỡ theo vai — DỮ LIỆU TRUYỀN VÀO hoặc đọc từ tệp cấu hình, không ghi cứng trong mã.</summary>
    public sealed class SizeRow
    {
        public string Role, Name, Status, Note;
        public double DesignDnMm, OdMm, DnMm;
    }

    public sealed class SizeDecision
    {
        public string System, Role, Material;
        public double DnMm = double.NaN, OdMm = double.NaN, DesignDnMm = double.NaN;
        public string Status, Note;
        public string ErrorCode, Error;
        public readonly List<string> Choices = new List<string>();
    }

    /// <summary>Một trục trong hàng riser. X dọc hàng (trái → phải), Y = khoảng cách TIM tới mặt thép U.</summary>
    public sealed class RiserItem
    {
        public string System, Material;
        public double OdMm;
        public double X = double.NaN, Y = double.NaN;
        public string ClampKind;                                 // pp_clamp | ubolt | null (mẫu không có)
        public double FaceGapMm = double.NaN;
    }

    public sealed class RiserPair
    {
        public string A, B;
        public double AlongMm, CenterMm, EdgeMm, SampleAlongMm = double.NaN, SampleEdgeMm = double.NaN;
    }

    public sealed class SupportItem
    {
        public string System, Kind, Family, Note;                // Kind: steel | pp_clamp | ubolt | vent_clamp; Family null = chưa khai
        public double AboveFloorMm, FaceGapMm = double.NaN;
        public double X = double.NaN;
    }

    public static partial class DrainageRules
    {
        // ── Hằng của bộ mẫu ─────────────────────────────────────────────────────────────────
        /// <summary>Ống ngắn nhất đã dựng được trong mẫu: 4,8 (OD110); OD75 là 7,3; OD50 là 49,4 [ĐO].</summary>
        public const double ShortestPipeSeenMm = 4.8;
        /// <summary>Bẫy P OD75: cổng ra cách cổng vào 157,4 trên mặt bằng, CAO hơn 53,3, ngẩng 45° [MẪU p_trap].</summary>
        public const double TrapHorizontalMm = 157.4;
        public const double TrapOutletAboveInletMm = 53.3;
        /// <summary>Khoảng hở kẹp Hilti của ống PP tới mặt thép U; ống uPVC dùng U-bolt áp sát [MẪU riser.support].</summary>
        public const double RiserFaceGapPpMm = 50.0;
        public const double RiserFaceGapUpvcMm = 0.0;
        public const double RiserSteelLengthMm = 1000.0;
        public const double RiserSteelAboveFloorMm = 3220.0;
        public const double RiserUBoltAboveFloorMm = 3195.0;
        public static readonly double[] RiserPpClampAboveFloorMm = { 1245, 2525, 3195 };
        public static readonly double[] RiserVentClampAboveFloorMm = { 1245 };
        /// <summary>Thứ tự trục từ trái sang [MẪU riser.order], trùng CAD tầng điển hình.</summary>
        public static readonly string[] RiserOrder = { "SP", "VP", "WP", "RP" };
        /// <summary>Đáy ống thoát cách mặt trần ≥ 80, đỉnh ống dưới mặt khống chế ≥ 50 (bo-hinh-hoc-noi-ong.md mục 6, dòng "đáy ống thoát trên trần").</summary>
        public const double CeilingBottomClearanceMm = 80.0;
        public const double SoffitTopClearanceMm = 50.0;

        /// <summary>Chân lơi PP đo trong mẫu, tra theo ĐƯỜNG KÍNH NGOÀI. Không có số ⇒ null (vd OD90): người gọi phải truyền hoặc đo lơi có sẵn.</summary>
        public static ElbowLegs SamplePpElbowLegs(double odMm)
        {
            if (Math.Abs(odMm - 50) <= 1) return new ElbowLegs(17, 65, "mẫu PP OD50");
            if (Math.Abs(odMm - 75) <= 1) return new ElbowLegs(22, 75, "mẫu PP OD75");
            if (Math.Abs(odMm - 110) <= 1) return new ElbowLegs(33, 96, "mẫu PP OD110 (DN100)");
            return null;
        }

        /// <summary>Ống ngắn nhất từng thấy theo OD (NaN nếu mẫu không có). Dùng để CẢNH BÁO, không phải ngưỡng cấm.</summary>
        public static double SampleMinPipeMm(double odMm)
        {
            if (Math.Abs(odMm - 50) <= 1) return 49.4;
            if (Math.Abs(odMm - 75) <= 1) return 7.3;
            if (Math.Abs(odMm - 110) <= 1) return 4.8;
            return double.NaN;
        }

        /// <summary>Y 45° PP trên ống ngang [MẪU wye45], theo OD ống chính / OD nhánh.</summary>
        public static WyeLegs SamplePpWye45(double mainOd, double branchOd)
        {
            if (Math.Abs(mainOd - 110) <= 1 && Math.Abs(branchOd - 75) <= 1) return new WyeLegs(113, 71, 122, "mẫu PP Y 110/75");
            if (Math.Abs(mainOd - 110) <= 1 && Math.Abs(branchOd - 110) <= 1) return new WyeLegs(138, 108, 138, "mẫu PP Y 110/110");
            if (Math.Abs(mainOd - 50) <= 1 && Math.Abs(branchOd - 50) <= 1) return new WyeLegs(64, 71, 71, "mẫu PP Y 50/50");
            return null;
        }

        /// <summary>Y nhánh ngang 90° trên ỐNG ĐỨNG [MẪU wye_on_vertical]. RunA = chân DƯỚI (dài), RunB = chân TRÊN: [ĐO] 75/75 dưới 95, trên 49; 75/50 dưới 82, trên 35.</summary>
        public static WyeLegs SamplePpWyeOnVertical(double mainOd, double branchOd)
        {
            if (Math.Abs(mainOd - 75) <= 1 && Math.Abs(branchOd - 75) <= 1) return new WyeLegs(95, 49, 49, "mẫu PP Y đứng 75/75");
            if (Math.Abs(mainOd - 75) <= 1 && Math.Abs(branchOd - 50) <= 1) return new WyeLegs(82, 35, 45, "mẫu PP Y đứng 75/50");
            return null;
        }

        /// <summary>
        /// Tên có chữ UAT đứng riêng: UAT_CAN01_x, MTT-uat ⇒ có; QUAT, KY THUAT, XUAT, SITUATION ⇒ không. Cùng biểu thức với SpacingRules.HasUatMark và core.
        /// </summary>
        public static bool HasUatMark(string title)
        {
            return System.Text.RegularExpressions.Regex.IsMatch(title ?? "", @"(^|[^\p{L}])UAT([^\p{L}]|$)", System.Text.RegularExpressions.RegexOptions.IgnoreCase | System.Text.RegularExpressions.RegexOptions.CultureInvariant);
        }

        /// <summary>Cổng ghi thật của thao tác chưa qua UAT (OpSpec.UatPending). null = được phép; khác null = lý do từ chối (mã uat_required).</summary>
        public static string UatRefusal(bool dryRun, bool uatRun, string documentTitle)
        {
            if (dryRun) return null;
            if (!uatRun) return "Thao tác này chưa qua UAT trong Revit nên chỉ chạy dry_run. Ghi thật chỉ dành cho lượt UAT: truyền uat_run = true trên bản sao có chữ UAT trong tên.";
            if (!HasUatMark(documentTitle)) return "uat_run chỉ dùng trên bản sao có chữ UAT đứng riêng trong tên (vd UAT_CAN01); tài liệu đang mở là '" + documentTitle + "'.";
            return null;
        }

        /// <summary>Đoán vật liệu từ tên PipeType. PPR xét trước PP: hai loại khác nhau dù cùng OD50. Không nhận ra ⇒ null.</summary>
        public static string MaterialGuess(string pipeTypeName)
        {
            string n = (pipeTypeName ?? "").ToUpperInvariant();
            if (n.Contains("UPVC") || n.Contains("U-PVC")) return "uPVC";
            if (n.Contains("PPR")) return "PPR";
            if (n.Contains("-PP_") || n.Contains("_PP") || n.Contains("PP ") || n.StartsWith("PP") || n.Contains("-PP")) return "PP";
            if (n.Contains("PVC")) return "PVC";
            if (n.Contains("HDPE")) return "HDPE";
            return null;
        }

        /// <summary>
        /// Vật liệu người dùng khai so với tên PipeType, cho thao tác GHI. Tên nhận ra đúng PP / uPVC ⇒ phải trùng. PPR, HDPE ⇒ luôn từ chối.
        /// "PVC" trơn hoặc tên không nhận ra ⇒ đòi confirm_pipe_type=true. null = được.
        /// </summary>
        public static string MaterialRefusal(string declared, string pipeTypeName, bool confirmed)
        {
            string seen = MaterialGuess(pipeTypeName);
            if (seen == "PP" || seen == "uPVC") return seen == declared ? null : "material=" + declared + " nhưng PipeType '" + pipeTypeName + "' là " + seen + ".";
            if (seen == "PPR" || seen == "HDPE") return "PipeType '" + pipeTypeName + "' là " + seen + ", không phải ống thoát PP hay uPVC.";
            return confirmed ? null : "Không nhận ra vật liệu từ tên PipeType '" + pipeTypeName + "': kiểm lại rồi truyền confirm_pipe_type=true nếu đúng là " + declared + ".";
        }

        private static bool Finite(params double[] v) { foreach (double x in v) if (double.IsNaN(x) || double.IsInfinity(x)) return false; return true; }

        public static double SlopeAngleDeg(double slopePercent) { return Math.Atan(slopePercent / 100.0) * 180.0 / Math.PI; }

        // ── a) Cỡ theo vật liệu và vai [CỠ] ─────────────────────────────────────────────────

        /// <summary>Lấy số ngay sau "DN" đầu tiên ("DN65 (model căn mẫu ghi DN75…)" ⇒ 65; "DN40" ⇒ 40). Không có ⇒ NaN.</summary>
        public static double ParseDn(string text)
        {
            if (string.IsNullOrEmpty(text)) return double.NaN;
            int i = text.IndexOf("DN", StringComparison.OrdinalIgnoreCase);
            if (i < 0) return double.NaN;
            int j = i + 2, k = j;
            while (k < text.Length && char.IsDigit(text[k])) k++;
            double v;
            return k > j && double.TryParse(text.Substring(j, k - j), NumberStyles.None, CultureInfo.InvariantCulture, out v) ? v : double.NaN;
        }

        /// <summary>Hệ mà một vai thuộc về; null = vai lạ.</summary>
        public static string SystemOfRole(string role)
        {
            switch ((role ?? "").Trim().ToLowerInvariant())
            {
                case "lavabo_ve_pheu": case "pheu_ve_ong_chinh": case "pheu_tam_ve_ong_chinh": case "pheu_ve_pheu": case "bon_tam_ve_ong_chinh": case "ong_chinh_wp": return "WP";
                case "ong_sp": return "SP";
                case "thong_hoi": return "VP";
                case "nuoc_mua": return "RP";
                default: return null;
            }
        }

        /// <summary>
        /// uPVC: giữ DN thiết kế. PP: tra bảng theo vai. VP và RP luôn uPVC. WP/SP chưa chọn vật liệu ⇒ từ chối và nêu lựa chọn.
        /// designDnMm = NaN ⇒ lấy DN thiết kế của dòng trong bảng. DN thiết kế truyền vào khác dòng của bảng ⇒ từ chối với PP (bảng chốt theo cặp vai + DN).
        /// </summary>
        public static SizeDecision LookupSize(IList<SizeRow> table, string role, string material, double designDnMm)
        {
            var d = new SizeDecision { Role = (role ?? "").Trim().ToLowerInvariant(), DesignDnMm = designDnMm };
            d.System = SystemOfRole(d.Role);
            if (d.System == null) { d.ErrorCode = "bad_role"; d.Error = "Vai '" + role + "' không có trong bộ vai cỡ ống."; return d; }
            string m = (material ?? "").Trim().ToUpperInvariant();
            if (m.Length > 0 && m != "PP" && m != "UPVC") { d.ErrorCode = "bad_material"; d.Error = "Vật liệu '" + material + "' không hợp lệ."; d.Choices.Add("PP"); d.Choices.Add("uPVC"); return d; }
            bool alwaysUpvc = d.System == "VP" || d.System == "RP";
            if (alwaysUpvc && m == "PP") { d.ErrorCode = "bad_material"; d.Error = "Hệ " + d.System + " luôn là uPVC, không dùng PP."; d.Choices.Add("uPVC"); return d; }
            if (!alwaysUpvc && m.Length == 0)
            {
                d.ErrorCode = "material_required"; d.Choices.Add("PP"); d.Choices.Add("uPVC");
                d.Error = "Hệ " + d.System + " chưa chọn vật liệu: người dùng phải chọn PP hoặc uPVC (hai vật liệu cho cỡ khác nhau).";
                return d;
            }
            SizeRow row = null;
            if (table != null) foreach (var r in table) if (string.Equals((r.Role ?? "").Trim(), d.Role, StringComparison.OrdinalIgnoreCase)) { row = r; break; }
            if (double.IsNaN(d.DesignDnMm) && row != null) d.DesignDnMm = row.DesignDnMm;
            if (alwaysUpvc || m == "UPVC")
            {
                d.Material = "uPVC";
                if (double.IsNaN(d.DesignDnMm)) { d.ErrorCode = "design_dn_required"; d.Error = "uPVC giữ DN thiết kế: thiếu design_dn_mm và bảng không có vai '" + d.Role + "'."; return d; }
                d.DnMm = d.DesignDnMm;                       // uPVC giữ đúng DN trên bản vẽ
                // Đường kính ngoài uPVC chỉ có trong bảng cho vai luôn uPVC; vai khác thì cột OD là của PP ⇒ để trống, đọc từ PipeType.
                if (alwaysUpvc && row != null && Math.Abs(row.DesignDnMm - d.DnMm) < 0.5) d.OdMm = row.OdMm;
                else d.Note = "Đường kính ngoài uPVC không có trong bảng: đọc từ PipeType trong model.";
                d.Status = row != null && alwaysUpvc ? row.Status : "giữ DN thiết kế";
                return d;
            }
            d.Material = "PP";
            if (row == null) { d.ErrorCode = "size_not_in_table"; d.Error = "Bảng cỡ không có vai '" + d.Role + "' cho PP."; return d; }
            if (Math.Abs(row.DesignDnMm - d.DesignDnMm) > 0.5)
            {
                d.ErrorCode = "size_not_in_table";
                d.Error = "Bảng cỡ PP chốt vai '" + d.Role + "' cho thiết kế DN" + F(row.DesignDnMm, 0) + ", không có dòng cho DN" + F(d.DesignDnMm, 0) + ".";
                return d;
            }
            d.DnMm = row.DnMm; d.OdMm = row.OdMm; d.Status = row.Status; d.Note = row.Note;
            return d;
        }

        /// <summary>
        /// Hai ống có nối thẳng / nối co được không, so theo ĐƯỜNG KÍNH NGOÀI. null = được; chuỗi = lý do từ chối
        /// (co chuyển cỡ OD75 dựng bằng NewElbowFitting đã biết là lỗi; uPVC OD60 không cắm thẳng miệng PP OD50).
        /// </summary>
        public static string JoinSizeProblem(double odA, string materialA, double odB, string materialB)
        {
            bool sameMat = string.Equals((materialA ?? "").Trim(), (materialB ?? "").Trim(), StringComparison.OrdinalIgnoreCase);
            bool sameOd = Math.Abs(odA - odB) <= 1.0;
            if (!sameMat) return "Khác vật liệu (" + materialA + " OD" + F(odA, 0) + " và " + materialB + " OD" + F(odB, 0) + "): cần phụ kiện chuyển vật liệu, lõi không tự dựng.";
            if (!sameOd) return "Khác đường kính ngoài (OD" + F(odA, 0) + " và OD" + F(odB, 0) + "): lõi không dựng co chuyển cỡ (NewElbowFitting khác cỡ bị lỗi); dùng Y giảm hoặc đầu giảm.";
            return null;
        }

        // ── b) Thả từ lavabo bằng hai lơi ───────────────────────────────────────────────────

        public sealed class LavaboDropPlan
        {
            public Vec3 Top, Bend1, Bend2, End;
            public double Bend1Deg, Bend2Deg;
            public double SlantCenterMm;      // tâm lơi – tâm lơi
            public double SlantPipeMm;        // ống xiên thật, giữa hai mặt cổng
            public double VerticalPipeMm, HorizontalPipeMm;
            public double TotalDropMm;        // Top.Z − Bend2.Z
            public double OffsetXYMm;         // hình chiếu bằng tâm lơi 1 → tâm lơi 2
            public readonly List<string> Errors = new List<string>();
            public readonly List<string> Warnings = new List<string>();
        }

        /// <summary>
        /// [MẪU lavabo_drop, ĐO]: ống đứng → lơi 45° → ống xiên 45° → lơi (45° − góc dốc) → ống ngang dốc.
        /// Tâm–tâm hai lơi = ống xiên + chân ngắn (lơi 1) + chân dài (lơi 2). totalDropMm = từ đầu chờ tới tâm lơi thứ hai.
        /// </summary>
        public static LavaboDropPlan LavaboDrop(Vec3 top, Vec3 dirXY, double totalDropMm, double slantPipeMm, double horizontalMm,
                                                double slopePercent, ElbowLegs legs, double minPipeMm)
        {
            var p = new LavaboDropPlan { Top = top, TotalDropMm = totalDropMm, SlantPipeMm = slantPipeMm };
            var d = dirXY.NormalizedXY();
            if (!Finite(top.X, top.Y, top.Z, totalDropMm, slantPipeMm, horizontalMm, slopePercent, minPipeMm)) { p.Errors.Add("Có tham số không phải số hữu hạn."); return p; }
            if (d.LengthXY < 0.5) { p.Errors.Add("Hướng chảy phải có hình chiếu bằng khác 0."); return p; }
            if (legs == null) { p.Errors.Add("Chưa có chân lơi cho cỡ ống này: truyền leg_short_mm và leg_long_mm, hoặc elbow_id của một lơi cùng cỡ."); return p; }
            p.SlantCenterMm = slantPipeMm + legs.Sum;
            double h = p.SlantCenterMm * Cos45;
            p.OffsetXYMm = h;
            double vertical = totalDropMm - h;
            p.Bend1 = new Vec3(top.X, top.Y, top.Z - vertical);
            p.Bend2 = (p.Bend1 + d * h).WithZ(p.Bend1.Z - h);
            p.End = (p.Bend2 + d * horizontalMm).WithZ(p.Bend2.Z - horizontalMm * slopePercent / 100.0);
            p.Bend1Deg = 45.0;
            p.Bend2Deg = 45.0 - SlopeAngleDeg(slopePercent);
            p.VerticalPipeMm = vertical - legs.LongMm;           // đầu loe (chân dài) quay lên phía nước tới
            p.HorizontalPipeMm = horizontalMm - legs.ShortMm;
            if (slopePercent <= 0) p.Errors.Add("Ống ngang phải dốc về trục (dốc " + F(slopePercent, 2) + " %).");
            if (slantPipeMm < minPipeMm) p.Errors.Add("Ống xiên " + F(slantPipeMm, 1) + " < ống ngắn nhất " + F(minPipeMm, 1) + " mm.");
            if (p.VerticalPipeMm < minPipeMm)
                p.Errors.Add("Tổng hạ " + F(totalDropMm, 1) + " mm không đủ: ống đứng còn " + F(p.VerticalPipeMm, 1) + " mm, cần tổng hạ ≥ " + F(h + legs.LongMm + minPipeMm, 1) + " mm với ống xiên " + F(slantPipeMm, 1) + ".");
            if (p.HorizontalPipeMm < minPipeMm) p.Errors.Add("Ống ngang còn " + F(p.HorizontalPipeMm, 1) + " mm sau khi trừ chân lơi, cần horizontal_mm ≥ " + F(legs.ShortMm + minPipeMm, 1) + ".");
            return p;
        }

        // ── c) CO đầu ống chính ─────────────────────────────────────────────────────────────

        public sealed class CleanoutPlan
        {
            public Vec3 Bend;                 // tâm lơi, tại đầu cao của ống chính
            public Vec3 OutletDir;            // hướng miệng lơi, đơn vị, ngẩng đúng 45° so với mặt bằng
            public Vec3 CapFace;              // mặt cổng lắp nút bịt
            public double BendDeg;            // 45° − góc dốc
            public double MainPipeLeftMm;     // ống chính còn lại sau khi trừ chân lơi
            public bool HighIsA;
            public readonly List<string> Errors = new List<string>();
            public readonly List<string> Warnings = new List<string>();
        }

        /// <summary>
        /// [MẪU cleanout, ĐO]: lơi đặt ở đầu CAO, miệng ngẩng 45° tuyệt đối, gãy 44,43° ở dốc 1 %;
        /// chân dài về ống chính, chân ngắn về nút bịt.
        /// </summary>
        public static CleanoutPlan Cleanout(Vec3 a, Vec3 b, ElbowLegs legs, double minPipeMm)
        {
            var p = new CleanoutPlan();
            if (Classify(a, b) != PipeOrientation.Horizontal) { p.Errors.Add("CO chỉ đặt ở đầu ống chính nằm ngang."); return p; }
            if (Math.Abs(a.Z - b.Z) <= FlatPipeDzMm) { p.Errors.Add("Ống chính phẳng: không biết đầu nào cao để đặt CO."); return p; }
            if (legs == null) { p.Errors.Add("Chưa có chân lơi cho cỡ ống này: truyền leg_short_mm và leg_long_mm, hoặc elbow_id của một lơi cùng cỡ."); return p; }
            p.HighIsA = a.Z > b.Z;
            Vec3 high = p.HighIsA ? a : b, low = p.HighIsA ? b : a;
            var e = (high - low).NormalizedXY();
            p.Bend = high;
            p.OutletDir = new Vec3(e.X * Cos45, e.Y * Cos45, Cos45);
            p.CapFace = high + p.OutletDir * legs.ShortMm;
            p.BendDeg = AngleDeg(high - low, p.OutletDir);
            p.MainPipeLeftMm = high.DistanceTo(low) - legs.LongMm;
            if (p.MainPipeLeftMm < minPipeMm) p.Errors.Add("Ống chính dài " + F(high.DistanceTo(low), 1) + " mm, trừ chân lơi " + F(legs.LongMm, 0) + " còn " + F(p.MainPipeLeftMm, 1) + " < " + F(minPipeMm, 1) + " mm.");
            return p;
        }

        // ── d) Phễu có bẫy về ống chính ─────────────────────────────────────────────────────

        public sealed class FunnelToMainPlan
        {
            public string Kind;               // "wye_flat" (Y nằm ngang) | "wye_up45" (hạ xiên 45° vào Y ngẩng 45°) | "refused"
            public double PlanAngleDeg;       // góc giữa hướng chảy nhánh và hướng chảy ống chính trên mặt bằng, 0..180
            public double DeltaZMm;           // cao độ nhánh − cao độ ống chính tại điểm gặp
            public double MinDropUp45Mm;      // chênh nhỏ nhất để hạ xiên được
            public Vec3 Meet;                 // điểm gặp trên trục ống chính (mặt bằng)
            public Vec3 WyePoint, BendPoint;  // tâm Y; tâm lơi cuối của nhánh (bằng WyePoint khi vào thẳng)
            public double SlantPipeMm;        // ống xiên (wye_up45) hoặc ống chéo (wye_flat có lơi)
            public double BendDeg;            // độ gãy lơi cuối; 0 khi không cần
            public int ExtraPlanBends;        // số lơi 45° phải thêm trên mặt bằng trước đoạn cuối
            public readonly List<string> Errors = new List<string>();
            public readonly List<string> Warnings = new List<string>();
        }

        /// <summary>
        /// Nhánh cùng cao độ ống chính (|Δ| ≤ flatTol) ⇒ Y nằm ngang [ĐO]. Nhánh cao hơn ≥ mức tối thiểu ⇒ hạ xiên 45° vào Y
        /// có nhánh ngẩng 45° [ĐO]; khi đó đoạn cuối phải nằm trong mặt phẳng đứng của ống chính vì nhánh Y tạo 45° với
        /// trục chạy. Ở giữa hai mức, hoặc nhánh thấp hơn ống chính ⇒ từ chối kèm số.
        /// </summary>
        public static FunnelToMainPlan FunnelToMain(Vec3 m0, Vec3 m1, Vec3 b0, Vec3 b1, WyeLegs wye, ElbowLegs legs, double flatTolMm, double minPipeMm)
        {
            var p = new FunnelToMainPlan { Kind = "refused" };
            if (Classify(m0, m1) != PipeOrientation.Horizontal || Classify(b0, b1) != PipeOrientation.Horizontal) { p.Errors.Add("Ống chính và nhánh đều phải nằm ngang."); return p; }
            var fm = FlowDirection(m0, m1); var fb = FlowDirection(b0, b1);
            if (fm.Length < 0.5) { p.Errors.Add("Ống chính phẳng, không biết hướng chảy."); return p; }
            if (fb.Length < 0.5) { p.Errors.Add("Nhánh phẳng (dốc 0 %): phải dốc 1 % về ống chính."); return p; }
            if (wye == null || legs == null) { p.Errors.Add("Chưa có kích thước Y hoặc chân lơi cho cỡ ống này: truyền wye_branch_leg_mm, leg_short_mm, leg_long_mm."); return p; }
            Vec3 mh = m0.Z > m1.Z ? m0 : m1, ml = m0.Z > m1.Z ? m1 : m0, bl = b0.Z < b1.Z ? b0 : b1;
            var mx = fm.NormalizedXY(); var bx = fb.NormalizedXY();
            p.PlanAngleDeg = AngleDeg(mx, bx);
            double sm = SlopePercent(m0, m1) / 100.0, sb = SlopePercent(b0, b1) / 100.0;
            var side = (bl - mh).WithZ(0) - mx * (bl - mh).WithZ(0).Dot(mx);     // từ trục ống chính tới đầu nhánh
            double dist = side.LengthXY;
            // Quãng đường trên mặt bằng từ đầu thấp nhánh tới trục ống chính, đi theo hướng nhánh; nhánh song song thì coi như 0.
            double sin = Math.Sin(p.PlanAngleDeg * Math.PI / 180.0);
            bool parallel = p.PlanAngleDeg < 5.0;
            if (p.PlanAngleDeg > 95.0) { p.Errors.Add("Nhánh chảy ngược chiều ống chính (góc " + F(p.PlanAngleDeg, 1) + "°)."); return p; }
            if (!parallel && dist > 1.0 && bx.Dot(side) >= 0) { p.Errors.Add("Đầu thấp của nhánh đang đi RA XA ống chính."); return p; }
            double run = parallel ? 0 : dist / sin;
            p.Meet = parallel ? bl - side : bl + bx * run;       // luôn nằm trên trục ống chính (mặt bằng)
            double tm = (p.Meet - mh).WithZ(0).Dot(mx);
            double zMain = mh.Z - tm * sm, zBranch = bl.Z - run * sb;
            p.Meet = p.Meet.WithZ(zMain);
            p.DeltaZMm = zBranch - zMain;
            double lenMain = (ml - mh).LengthXY;
            // Chân dài của lơi quay về ống xiên như mẫu ⇒ mức tối thiểu lấy phía an toàn.
            p.MinDropUp45Mm = (wye.BranchMm + legs.LongMm + minPipeMm) * Cos45;
            if (p.DeltaZMm < -flatTolMm) { p.Errors.Add("Nhánh THẤP hơn ống chính " + F(-p.DeltaZMm, 1) + " mm tại điểm gặp: nước không tự chảy vào."); return p; }
            if (Math.Abs(p.DeltaZMm) <= flatTolMm)
            {
                bool direct = Math.Abs(p.PlanAngleDeg - 45.0) <= FittingAngleToleranceDeg, square = Math.Abs(p.PlanAngleDeg - 90.0) <= FittingAngleToleranceDeg;
                if (direct) { p.WyePoint = p.Meet; p.BendPoint = p.Meet; p.BendDeg = 0; p.SlantPipeMm = 0; }
                else if (square || (parallel && dist > 1.0))
                {
                    // Đoạn chéo 45° ngắn nhất: chân nhánh Y + ống + chân lơi; Y đặt về hạ lưu.
                    double s = wye.BranchMm + minPipeMm + legs.LongMm, off = s * Cos45;
                    if (parallel && dist < off) { p.Errors.Add("Nhánh song song cách ống chính " + F(dist, 1) + " mm, đoạn chéo cần ≥ " + F(off, 1) + " mm."); return p; }
                    if (parallel) { off = dist; s = dist / Cos45; }
                    var toMain = side * (-1.0 / Math.Max(dist, 1e-9));
                    if (square) { p.BendPoint = p.Meet - bx * off; p.WyePoint = p.Meet + mx * off; }
                    else { p.BendPoint = bl; p.WyePoint = bl + toMain * off + mx * off; }
                    double tw = (p.WyePoint - mh).WithZ(0).Dot(mx);
                    p.WyePoint = p.WyePoint.WithZ(mh.Z - tw * sm);
                    p.BendPoint = p.BendPoint.WithZ(p.WyePoint.Z + s * sb);
                    p.SlantPipeMm = s - wye.BranchMm - legs.LongMm; p.BendDeg = 45.0;
                }
                else { p.Errors.Add("Góc nhánh trên mặt bằng " + F(p.PlanAngleDeg, 1) + "° không ra được bằng Y 45° và một lơi 45° (cần 0°, 45° hoặc 90°)."); return p; }
                p.Kind = "wye_flat";
            }
            else
            {
                // Đoạn cuối phải chạy song song, ngay trên trục ống chính. seg = khoảng tâm–tâm nhỏ nhất giữa hai lơi liên tiếp.
                double seg = legs.Sum + minPipeMm, path, ahead;     // path: đường đi từ đầu thấp nhánh tới tâm lơi cuối; ahead: tâm lơi cuối cách điểm gặp về hạ lưu
                if (parallel && dist <= 1.0) { path = 0; ahead = 0; }
                else if (parallel)
                {
                    p.ExtraPlanBends = 2;
                    if (dist < seg * Cos45) { p.Errors.Add("Nhánh song song lệch trục " + F(dist, 1) + " mm, cặp lơi 45° cần ≥ " + F(seg * Cos45, 1) + " mm để dời về trên trục ống chính."); return p; }
                    path = dist / Cos45 + seg; ahead = dist + seg;
                }
                else if (Math.Abs(p.PlanAngleDeg - 45.0) <= FittingAngleToleranceDeg) { p.ExtraPlanBends = 1; path = run + seg; ahead = seg; }
                else if (Math.Abs(p.PlanAngleDeg - 90.0) <= FittingAngleToleranceDeg) { p.ExtraPlanBends = 2; double cut = seg * Cos45; path = run - cut + seg + seg; ahead = cut + seg; }
                else { p.Errors.Add("Góc nhánh trên mặt bằng " + F(p.PlanAngleDeg, 1) + "° không xoay về song song ống chính được bằng lơi 45°."); return p; }
                if (p.ExtraPlanBends > 0) p.Warnings.Add("Nhánh phải thêm " + p.ExtraPlanBends + " lơi 45° trên mặt bằng để đoạn cuối chạy ngay trên trục ống chính; cao độ đã trừ dốc của đoạn thêm.");
                p.BendPoint = (p.Meet + mx * ahead).WithZ(bl.Z - path * sb);
                double above = p.BendPoint.Z - (zMain - ahead * sm);
                if (above < p.MinDropUp45Mm)
                {
                    p.Errors.Add("Nhánh cao hơn ống chính " + F(above, 1) + " mm: quá " + F(flatTolMm, 0) + " mm nên Y không nằm ngang được, nhưng chưa đủ " + F(p.MinDropUp45Mm, 1)
                                 + " mm để hạ xiên 45°. Hạ nhánh về cùng cao độ hoặc nâng thêm " + F(p.MinDropUp45Mm - above, 1) + " mm.");
                    return p;
                }
                // Ống xiên đi về hạ lưu 45°, ống chính cũng thấp dần s ⇒ x = Δ / (1 − s).
                double x = above / (1.0 - sm);
                p.WyePoint = (p.BendPoint + mx * x).WithZ(p.BendPoint.Z - x);
                p.SlantPipeMm = x / Cos45 - wye.BranchMm - legs.LongMm;
                p.BendDeg = 45.0 - SlopeAngleDeg(sb * 100.0);
                p.Kind = "wye_up45";
            }
            double t = (p.WyePoint - mh).WithZ(0).Dot(mx), margin = Math.Max(wye.RunAMm, wye.RunBMm);
            if (t < margin || t > lenMain - margin) p.Errors.Add("Tâm Y ở " + F(t, 0) + " mm dọc ống chính dài " + F(lenMain, 0) + " mm, không đủ chỗ cho thân Y (cần cách hai đầu ≥ " + F(margin, 0) + ").");
            if (p.Errors.Count > 0) p.Kind = "refused";
            return p;
        }

        // ── e) Phễu đổ vào phễu ─────────────────────────────────────────────────────────────

        public sealed class FunnelToFunnelPlan
        {
            public double RunMm, EntryZ;              // hình chiếu bằng; cao độ tim tại ống đứng phễu nhận
            public double MinEntryZ, MaxEntryZ;       // khoảng cho phép
            public double TrapWaterZ;                 // mực nước đọng của bẫy phễu nhận (đáy trong đoạn ngang sau bẫy)
            public readonly List<string> Errors = new List<string>();
            public readonly List<string> Warnings = new List<string>();
        }

        /// <summary>
        /// [ĐO]: nhánh nhập NGANG vào ống đứng của phễu nhận, PHÍA TRÊN bẫy của phễu đó.
        /// wye.RunAMm = chân dưới, RunBMm = chân trên. Dốc 0 % (có một đoạn trong mẫu) là lỗi của mẫu ⇒ từ chối.
        /// </summary>
        public static FunnelToFunnelPlan FunnelToFunnel(Vec3 from, Vec3 receiverXY, double receiverTrapInletZ, double receiverTopZ,
                                                        double slopePercent, WyeLegs wye, double branchOdMm, double trapOdMm, double trapElbowLongLegMm, double minPipeMm)
        {
            var p = new FunnelToFunnelPlan();
            p.RunMm = from.DistanceXY(receiverXY);
            if (!IsSlopeOk(slopePercent, DesignSlopePercent, SlopeTolerancePercent)) p.Errors.Add("Dốc " + F(slopePercent, 2) + " % sai luật " + F(DesignSlopePercent, 0) + " % ± " + F(SlopeTolerancePercent, 1) + ".");
            if (wye == null) { p.Errors.Add("Chưa có kích thước Y trên ống đứng cho cặp cỡ này: truyền wye_run_down_mm, wye_run_up_mm, wye_branch_leg_mm."); return p; }
            p.EntryZ = from.Z - p.RunMm * slopePercent / 100.0;
            p.MinEntryZ = receiverTrapInletZ + wye.RunAMm + minPipeMm;
            p.MaxEntryZ = receiverTopZ - wye.RunBMm - minPipeMm;
            p.TrapWaterZ = receiverTrapInletZ + TrapOutletAboveInletMm + trapElbowLongLegMm * Cos45 - trapOdMm / 2.0;   // đáy trong ống SAU BẪY, không phải ống nhánh
            if (p.RunMm < wye.BranchMm + minPipeMm) p.Errors.Add("Hai phễu cách nhau " + F(p.RunMm, 1) + " mm, cần ≥ " + F(wye.BranchMm + minPipeMm, 1) + ".");
            if (p.EntryZ <= receiverTrapInletZ) p.Errors.Add("Nhánh vào ở z " + F(p.EntryZ, 1) + ", KHÔNG nằm trên bẫy của phễu nhận (miệng bẫy z " + F(receiverTrapInletZ, 1) + ").");
            else if (p.EntryZ < p.MinEntryZ) p.Errors.Add("Nhánh vào ở z " + F(p.EntryZ, 1) + ", thân Y chạm bẫy: cần z ≥ " + F(p.MinEntryZ, 1) + ".");
            if (p.EntryZ > p.MaxEntryZ) p.Errors.Add("Nhánh vào ở z " + F(p.EntryZ, 1) + ", thân Y vượt đỉnh ống đứng: cần z ≤ " + F(p.MaxEntryZ, 1) + ".");
            if (p.Errors.Count == 0 && p.EntryZ - branchOdMm / 2.0 < p.TrapWaterZ) p.Warnings.Add("Đáy nhánh thấp hơn mực nước đọng của bẫy phễu nhận (z ≈ " + F(p.TrapWaterZ, 1) + "): nước có thể đọng ngược trong nhánh.");
            return p;
        }

        // ── f) Né bằng cặp lơi 45° ──────────────────────────────────────────────────────────

        public sealed class OffsetPlan
        {
            public string Plane;                      // "plan" | "elevation"
            public bool AnchorIsUpstream;
            public Vec3 Anchor, Bend1, Bend2, FreeEnd;
            public double OffsetMm, SlantCenterMm, SlantPipeMm;
            public double MinTouchingMm;              // (ngắn + dài) · sin 45°
            public double MinOffsetMm;                // (ngắn + dài + ống ngắn nhất) · sin 45°
            public double MinWorstCaseMm;             // (dài + dài + ống ngắn nhất) · sin 45° — khi Revit quay cả hai chân dài vào ống xiên
            public double Bend1Deg, Bend2Deg, SlopePercent;
            public double AnchorPipeMm, FreePipeMm;
            public readonly List<string> Errors = new List<string>();
            public readonly List<string> Warnings = new List<string>();
        }

        public static double MinOffset45(ElbowLegs legs, double minPipeMm) { return (legs.Sum + minPipeMm) * Cos45; }

        /// <summary>
        /// Một cặp lơi 45° trên ống ngang đang dốc. anchor = đầu giữ nguyên, free = đầu được dời; atMm = khoảng cách trên mặt bằng từ anchor tới tâm lơi 1.
        /// plan: offset dương = sang TRÁI hướng anchor → free, âm = sang phải; cả đoạn chéo cũng giữ dốc.
        /// elevation: offset luôn dương, đi XUỐNG theo chiều chảy (đi lên thì đọng nước ⇒ từ chối). [ĐO: hạ 247]
        /// </summary>
        public static OffsetPlan Offset45(Vec3 anchor, Vec3 free, double atMm, double offsetMm, string plane, ElbowLegs legs, double minPipeMm)
        {
            var p = new OffsetPlan { Plane = plane, Anchor = anchor, OffsetMm = offsetMm };
            if (plane != "plan" && plane != "elevation") { p.Errors.Add("plane phải là plan hoặc elevation."); return p; }
            if (!Finite(atMm, offsetMm, minPipeMm)) { p.Errors.Add("Có tham số không phải số hữu hạn."); return p; }
            if (Classify(anchor, free) != PipeOrientation.Horizontal) { p.Errors.Add("Chỉ né được trên ống ngang."); return p; }
            if (Math.Abs(anchor.Z - free.Z) <= FlatPipeDzMm) { p.Errors.Add("Ống phẳng (dốc 0 %): không biết hướng chảy."); return p; }
            if (legs == null) { p.Errors.Add("Chưa có chân lơi cho cỡ ống này: truyền leg_short_mm và leg_long_mm, hoặc elbow_id của một lơi cùng cỡ."); return p; }
            p.AnchorIsUpstream = anchor.Z > free.Z;
            p.SlopePercent = SlopePercent(anchor, free);
            p.MinTouchingMm = legs.Sum * Cos45;
            p.MinOffsetMm = MinOffset45(legs, minPipeMm);
            p.MinWorstCaseMm = (2 * legs.LongMm + minPipeMm) * Cos45;
            if (!IsSlopeOk(p.SlopePercent, DesignSlopePercent, SlopeTolerancePercent)) p.Errors.Add("Ống đang dốc " + F(p.SlopePercent, 2) + " %, luật là " + F(DesignSlopePercent, 0) + " % ± " + F(SlopeTolerancePercent, 1) + ": sửa dốc trước khi né.");
            if (plane == "elevation" && offsetMm < 0) { p.Errors.Add("Ống thoát không được né LÊN theo chiều chảy (đọng nước): offset theo cao độ phải dương, tức hạ xuống về phía trục."); return p; }
            double o = Math.Abs(offsetMm);
            if (o < p.MinOffsetMm - 1e-9)
            {
                p.Errors.Add("Độ lệch " + F(o, 1) + " mm nhỏ hơn mức khả thi " + F(p.MinOffsetMm, 1) + " mm = (chân lơi " + F(legs.ShortMm, 0) + " + " + F(legs.LongMm, 0) + " + ống " + F(minPipeMm, 1)
                             + ") × sin 45° (nối sát không ống là " + F(p.MinTouchingMm, 1) + "). Đổi cách né, không ép.");
                return p;
            }
            if (o < p.MinWorstCaseMm) p.Warnings.Add("Độ lệch dưới " + F(p.MinWorstCaseMm, 1) + " mm chỉ dựng được khi hai lơi quay chân ngắn/dài đúng chiều; Revit tự quyết chiều lơi, phải đọc lại sau khi dựng.");
            var e = (free - anchor).NormalizedXY();
            double length = anchor.DistanceXY(free), s = p.SlopePercent / 100.0, sg = p.AnchorIsUpstream ? -1.0 : 1.0;
            double slantXY;
            p.Bend1 = (anchor + e * atMm).WithZ(anchor.Z + sg * s * atMm);
            if (plane == "plan")
            {
                var left = new Vec3(-e.Y, e.X, 0);
                slantXY = o / Cos45;
                p.Bend2 = (p.Bend1 + e * o + left * offsetMm).WithZ(p.Bend1.Z + sg * s * slantXY);
                p.FreeEnd = (free + left * offsetMm).WithZ(p.Bend2.Z + sg * s * (length - atMm - o));
            }
            else
            {
                p.Bend2 = (p.Bend1 + e * o).WithZ(p.Bend1.Z + sg * o);
                p.FreeEnd = free.WithZ(p.Bend2.Z + sg * s * (length - atMm - o));
            }
            p.SlantCenterMm = p.Bend1.DistanceTo(p.Bend2);
            p.SlantPipeMm = p.SlantCenterMm - legs.Sum;
            p.Bend1Deg = AngleDeg(p.Bend1 - p.Anchor, p.Bend2 - p.Bend1);
            p.Bend2Deg = AngleDeg(p.Bend2 - p.Bend1, p.FreeEnd - p.Bend2);
            double legAnchor = p.AnchorIsUpstream ? legs.LongMm : legs.ShortMm, legFree = p.AnchorIsUpstream ? legs.ShortMm : legs.LongMm;
            p.AnchorPipeMm = atMm - legAnchor; p.FreePipeMm = length - atMm - o - legFree;
            if (p.AnchorPipeMm < minPipeMm) p.Errors.Add("Lơi thứ nhất quá gần đầu giữ nguyên: at_mm phải ≥ " + F(legAnchor + minPipeMm, 1) + ".");
            if (p.FreePipeMm < minPipeMm) p.Errors.Add("Không đủ chiều dài sau lơi thứ hai: còn " + F(p.FreePipeMm, 1) + " mm, at_mm phải ≤ " + F(length - o - legFree - minPipeMm, 1) + ".");
            double seen = SampleMinPipeMm(OdOfLegs(legs));
            if (p.Errors.Count == 0 && !double.IsNaN(seen) && p.SlantPipeMm < seen) p.Warnings.Add("Ống xiên " + F(p.SlantPipeMm, 1) + " mm ngắn hơn mọi ống cùng cỡ trong mẫu (" + F(seen, 1) + ").");
            return p;
        }

        private static double OdOfLegs(ElbowLegs l)
        {
            foreach (double od in new[] { 50.0, 75.0, 110.0 })
            {
                var q = SamplePpElbowLegs(od);
                if (Math.Abs(q.ShortMm - l.ShortMm) < 0.6 && Math.Abs(q.LongMm - l.LongMm) < 0.6) return od;
            }
            return double.NaN;
        }

        // ── g) Trục riser xếp ngang và giá đỡ ───────────────────────────────────────────────

        public sealed class RiserLayoutPlan
        {
            public readonly List<RiserItem> Items = new List<RiserItem>();
            public readonly List<RiserPair> Pairs = new List<RiserPair>();
            public readonly List<SupportItem> Supports = new List<SupportItem>();
            public double SteelNeededMm, SteelMidX;                  // giữa bề rộng hàng (mép trái … mép phải)
            public bool FromDrawing;
            public readonly List<string> Errors = new List<string>();
            public readonly List<string> Warnings = new List<string>();
        }

        /// <summary>Tim–tim dọc hàng và mép–mép của mẫu cho một cặp kề nhau; NaN nếu mẫu không có cặp đó.</summary>
        public static void SampleRiserPair(string a, string b, out double alongMm, out double edgeMm, out double odA, out double odB)
        {
            switch (a + "-" + b)
            {
                case "SP-VP": alongMm = 306.4; edgeMm = 211.7; odA = 110; odB = 90; return;
                case "VP-WP": alongMm = 285.1; edgeMm = 190.8; odA = 90; odB = 110; return;
                case "WP-RP": alongMm = 175.4; edgeMm = 72.3; odA = 110; odB = 110; return;
                default: alongMm = edgeMm = odA = odB = double.NaN; return;
            }
        }

        /// <summary>Tên family giá đỡ — DỮ LIỆU của template, đọc từ tệp cấu hình hoặc tham số. null = chưa khai.</summary>
        public sealed class RiserFamilies { public string Steel, PpClamp, UBolt, VentClamp; }

        /// <summary>Loại kẹp và khoảng hở tới mặt thép theo vật liệu [MẪU]: PP ⇒ kẹp vòng ("pp_clamp") cách 50; uPVC (VP, RP) ⇒ "ubolt" áp sát. WP/SP bằng uPVC không có trong mẫu ⇒ false.</summary>
        public static bool RiserClamp(string system, string material, out string kind, out double faceGapMm)
        {
            bool pp = string.Equals(material, "PP", StringComparison.OrdinalIgnoreCase);
            if (pp && (system == "SP" || system == "WP")) { kind = "pp_clamp"; faceGapMm = RiserFaceGapPpMm; return true; }
            if (!pp && (system == "VP" || system == "RP")) { kind = "ubolt"; faceGapMm = RiserFaceGapUpvcMm; return true; }
            kind = null; faceGapMm = double.NaN; return false;
        }

        /// <summary>
        /// Xếp hoặc kiểm một hàng trục. Mọi mục có X ⇒ lấy tim từ bản vẽ (fromDrawing); không mục nào có X ⇒ xếp theo tim–tim của mẫu, bù chênh bán kính.
        /// Có mục có X, có mục không ⇒ từ chối. Y thiếu thì = khoảng hở kẹp + OD/2. Mép–mép tính bằng khoảng cách tim THẬT hai chiều.
        /// </summary>
        public static RiserLayoutPlan RiserLayout(IList<RiserItem> items, double minEdgeMm, double steelLengthMm)
        {
            var p = new RiserLayoutPlan();
            if (items == null || items.Count == 0) { p.Errors.Add("Chưa có trục nào."); return p; }
            int withX = 0; var seen = new HashSet<string>();
            foreach (var it in items)
            {
                it.System = (it.System ?? "").Trim().ToUpperInvariant();
                if (Array.IndexOf(RiserOrder, it.System) < 0) { p.Errors.Add("Hệ '" + it.System + "' không có trong thứ tự trục SP → VP → WP → RP."); return p; }
                if (!seen.Add(it.System)) { p.Errors.Add("Hệ " + it.System + " có hai trục trong cùng một hàng: mẫu chỉ có một trục mỗi hệ."); return p; }
                if (!(it.OdMm > 0)) { p.Errors.Add("Trục " + it.System + " thiếu đường kính ngoài."); return p; }
                if (it.System == "VP" || it.System == "RP")
                {
                    if (string.Equals(it.Material, "PP", StringComparison.OrdinalIgnoreCase)) { p.Errors.Add("Hệ " + it.System + " luôn là uPVC, không dùng PP."); return p; }
                    it.Material = "uPVC";
                }
                else if (string.IsNullOrWhiteSpace(it.Material)) { p.Errors.Add("Trục " + it.System + " chưa chọn vật liệu: PP hoặc uPVC."); return p; }
                string kind; double gap;
                if (RiserClamp(it.System, it.Material, out kind, out gap)) { it.ClampKind = kind; if (double.IsNaN(it.FaceGapMm)) it.FaceGapMm = gap; }
                else p.Warnings.Add("Trục " + it.System + " bằng " + it.Material + ": mẫu không có loại kẹp này, phải chọn kẹp và khoảng cách tới thép.");
                if (double.IsNaN(it.Y) && !double.IsNaN(it.FaceGapMm)) it.Y = it.FaceGapMm + it.OdMm / 2.0;
                if (!double.IsNaN(it.X)) withX++;
            }
            if (withX != 0 && withX != items.Count) { p.Errors.Add("Có " + withX + "/" + items.Count + " trục có tim từ bản vẽ: truyền đủ tim mọi trục, hoặc bỏ hết để xếp theo mẫu."); return p; }
            p.FromDrawing = withX > 0;
            var sorted = new List<RiserItem>(items);
            sorted.Sort((a, b) => Array.IndexOf(RiserOrder, a.System).CompareTo(Array.IndexOf(RiserOrder, b.System)));
            p.Items.AddRange(sorted);
            if (!p.FromDrawing)
            {
                sorted[0].X = 0;
                for (int i = 1; i < sorted.Count; i++)
                {
                    double along, edge, oa, ob;
                    SampleRiserPair(sorted[i - 1].System, sorted[i].System, out along, out edge, out oa, out ob);
                    if (double.IsNaN(along)) { p.Errors.Add("Mẫu không có cặp kề " + sorted[i - 1].System + "–" + sorted[i].System + ": truyền tim từ bản vẽ."); return p; }
                    sorted[i].X = sorted[i - 1].X + along + (sorted[i - 1].OdMm - oa + sorted[i].OdMm - ob) / 2.0;
                }
            }
            else
                for (int i = 1; i < sorted.Count; i++)
                    if (sorted[i].X <= sorted[i - 1].X) p.Errors.Add("Sai thứ tự trục: " + sorted[i].System + " phải nằm bên phải " + sorted[i - 1].System + " (SP → VP → WP → RP).");
            for (int i = 0; i < sorted.Count; i++)
                for (int j = i + 1; j < sorted.Count; j++)
                {
                    RiserItem a = sorted[i], b = sorted[j];
                    double dx = b.X - a.X, dy = double.IsNaN(a.Y) || double.IsNaN(b.Y) ? 0 : b.Y - a.Y;
                    double cc = Math.Sqrt(dx * dx + dy * dy), edge = cc - (a.OdMm + b.OdMm) / 2.0;
                    if (edge < minEdgeMm) p.Errors.Add("Mép–mép " + a.System + "–" + b.System + " = " + F(edge, 1) + " mm < " + F(minEdgeMm, 0) + " mm.");
                    if (j != i + 1) continue;
                    var q = new RiserPair { A = a.System, B = b.System, AlongMm = dx, CenterMm = cc, EdgeMm = edge };
                    double al, ed, oa, ob; SampleRiserPair(a.System, b.System, out al, out ed, out oa, out ob);
                    q.SampleAlongMm = al; q.SampleEdgeMm = ed;
                    p.Pairs.Add(q);
                }
            double left = double.MaxValue, right = double.MinValue;
            foreach (var it in sorted) { left = Math.Min(left, it.X - it.OdMm / 2.0); right = Math.Max(right, it.X + it.OdMm / 2.0); }
            p.SteelNeededMm = right - left; p.SteelMidX = (left + right) / 2.0;
            if (p.SteelNeededMm > steelLengthMm) p.Errors.Add("Hàng trục rộng " + F(p.SteelNeededMm, 1) + " mm, dài hơn thép U " + F(steelLengthMm, 0) + " mm.");
            return p;
        }

        /// <summary>Vị trí giá đỡ cho một hàng đã xếp [MẪU riser.support]. Cao độ là khoảng trên mặt sàn; cao quá floorHeightMm (NaN = bỏ kiểm) ⇒ lỗi.</summary>
        public static void RiserSupports(RiserLayoutPlan p, IList<double> ppClampZ, IList<double> ventClampZ, double steelZ, double uBoltZ, double floorHeightMm, RiserFamilies fam)
        {
            if (p.Items.Count == 0 || p.Errors.Count > 0) return;
            fam = fam ?? new RiserFamilies();
            p.Supports.Add(new SupportItem { System = "ALL", Kind = "steel", Family = fam.Steel, AboveFloorMm = steelZ, X = p.SteelMidX, Note = "thép U đỡ cả hàng, tâm ở giữa hai mép ngoài" });
            foreach (var it in p.Items)
            {
                if (it.ClampKind == null) continue;
                if (it.ClampKind == "pp_clamp")
                    foreach (double z in ppClampZ) p.Supports.Add(new SupportItem { System = it.System, Kind = "pp_clamp", Family = fam.PpClamp, AboveFloorMm = z, FaceGapMm = it.FaceGapMm, X = it.X });
                else
                {
                    if (it.System == "VP") foreach (double z in ventClampZ) p.Supports.Add(new SupportItem { System = "VP", Kind = "vent_clamp", Family = fam.VentClamp, AboveFloorMm = z, X = it.X });
                    p.Supports.Add(new SupportItem { System = it.System, Kind = "ubolt", Family = fam.UBolt, AboveFloorMm = uBoltZ, FaceGapMm = it.FaceGapMm, X = it.X, Note = "kẹp vào thép U" });
                }
            }
            if (double.IsNaN(floorHeightMm)) return;
            foreach (var s in p.Supports)
                if (s.AboveFloorMm <= 0 || s.AboveFloorMm >= floorHeightMm) p.Errors.Add("Giá đỡ " + (s.Family ?? s.Kind) + " (" + s.System + ") ở " + F(s.AboveFloorMm, 0) + " mm trên sàn, ngoài tầng cao " + F(floorHeightMm, 0) + " mm.");
        }

        // ── h) Khoang trần [KG mục 3] ───────────────────────────────────────────────────────

        /// <summary>Ống trong trần tầng N phục vụ tầng nào: thoát nước (WP, SP, VP) ⇒ N + 1; hệ khác ⇒ N.</summary>
        public static int ServedFloor(string system, int ceilingFloor)
        {
            string s = (system ?? "").Trim().ToUpperInvariant();
            return s == "WP" || s == "SP" || s == "VP" ? ceilingFloor + 1 : ceilingFloor;
        }

        public sealed class CeilingZonePlan
        {
            public double ExtraHeightMm;       // đầu xa cao hơn đầu riser
            public double FarCenterZ, RiserCenterZ, RiserBottomZ;
            public double RequiredHeightMm, AvailableHeightMm;
            public bool Fits;
            public readonly List<string> Errors = new List<string>();
        }

        /// <summary>
        /// Ống thoát treo dưới mặt khống chế (đáy sàn tầng N + 1 hoặc đáy dầm), dốc về riser. Đầu xa đặt cao nhất có thể: đỉnh = khống chế − topClearance.
        /// Đầu riser thấp hơn L · s; đáy ống ở đó phải cách mặt trần tầng N ≥ bottomClearance.
        /// </summary>
        public static CeilingZonePlan CeilingZone(double controlZ, double ceilingZ, double odMm, double runMm, double slopePercent, double topClearanceMm, double bottomClearanceMm)
        {
            return CeilingZone(controlZ, ceilingZ, odMm, runMm, slopePercent, topClearanceMm, bottomClearanceMm, false);
        }

        /// <summary>VP đi ngang theo V01/V02. Chỉ tính phần tăng cao do dốc cho đường thoát tự chảy.</summary>
        public static CeilingZonePlan CeilingZone(double controlZ, double ceilingZ, double odMm, double runMm, double slopePercent, double topClearanceMm, double bottomClearanceMm, bool vent)
        {
            var p = new CeilingZonePlan();
            if (!(odMm > 0)) { p.Errors.Add("Thiếu đường kính ngoài."); return p; }
            if (!(runMm >= 0)) { p.Errors.Add("Chiều dài tuyến phải ≥ 0."); return p; }
            if (vent && slopePercent != 0)
            {
                p.Errors.Add("Ống thông hơi ngang phải phẳng (0 %).");
                return p;
            }
            if (!vent && !IsSlopeOk(slopePercent, DesignSlopePercent, SlopeTolerancePercent)) p.Errors.Add("Dốc " + F(slopePercent, 2) + " % sai luật " + F(DesignSlopePercent, 0) + " % ± " + F(SlopeTolerancePercent, 1) + ".");
            p.ExtraHeightMm = runMm * slopePercent / 100.0;
            p.FarCenterZ = controlZ - topClearanceMm - odMm / 2.0;
            p.RiserCenterZ = p.FarCenterZ - p.ExtraHeightMm;
            p.RiserBottomZ = p.RiserCenterZ - odMm / 2.0;
            p.RequiredHeightMm = topClearanceMm + odMm + p.ExtraHeightMm + bottomClearanceMm;
            p.AvailableHeightMm = controlZ - ceilingZ;
            p.Fits = p.RiserBottomZ - ceilingZ >= bottomClearanceMm - 1e-9;
            if (!p.Fits) p.Errors.Add("Khoang trần cao " + F(p.AvailableHeightMm, 1) + " mm, cần " + F(p.RequiredHeightMm, 1) + " mm: đáy ống ở đầu riser chỉ cách trần " + F(p.RiserBottomZ - ceilingZ, 1) + " mm.");
            return p;
        }

        // ── DRN-03) Dựng tuyến ống theo danh sách điểm ─────────────────────────────────────

        /// <summary>Một chỗ đổi hướng của tuyến. Legs = null ⇒ chưa có số chân đúng góc và cỡ: đo từ phụ kiện vừa dựng.</summary>
        public sealed class RouteTurn { public Vec3 Center; public double Deg, NominalDeg; public ElbowLegs Legs; }

        /// <summary>Một ống của tuyến, chạy từ From (đầu xa) tới To (phía riser). TurnFrom / TurnTo: chỉ số trong Turns, −1 = đầu không có lơi.</summary>
        public sealed class RouteSegment
        {
            public Vec3 From, To; public PipeOrientation Orientation; public double DnMm, OdMm = double.NaN, LengthMm, SlopePercent = double.NaN;
            public int TurnFrom = -1, TurnTo = -1;
            /// <summary>Chiều dài ống sau khi trừ chân lơi đã biết. Complete = false ⇒ còn một đầu chưa có số chân.</summary>
            public double PipeMm; public bool Complete = true;
        }

        public sealed class RoutePlan
        {
            public readonly List<RouteSegment> Segments = new List<RouteSegment>();
            public readonly List<RouteTurn> Turns = new List<RouteTurn>();
            public readonly List<Vec3> SizeBreaks = new List<Vec3>();      // chỗ đổi cỡ: hai ống chạm nhau, CHƯA nối, chờ Y hoặc tê
            public int MergedPoints;
            public readonly List<string> Errors = new List<string>(), Warnings = new List<string>();
        }

        /// <summary>
        /// Tuyến ống từ danh sách điểm xếp từ ĐẦU XA về RISER. dnMm, odMm, legs: theo từng đoạn (số điểm − 1).
        /// Hệ thoát: đoạn ngang dốc slopePercent ± 0,1 về riser, đoạn xiên 45° và đoạn đứng chỉ đi xuống, đổi hướng chỉ bằng lơi 45°.
        /// Thông hơi: phẳng, đổi hướng bằng co 90° hoặc lơi 45°. Đoạn nào không đủ chỗ cho chân lơi thì từ chối kèm số.
        /// </summary>
        public static RoutePlan PlanRoute(IList<Vec3> points, IList<double> dnMm, IList<double> odMm, IList<ElbowLegs> legs, bool vent, double slopePercent, double minPipeMm)
        {
            var p = new RoutePlan();
            if (points == null || points.Count < 2) { p.Errors.Add("Tuyến cần ít nhất hai điểm."); return p; }
            for (int i = 0; i < points.Count; i++) if (!Finite(points[i].X, points[i].Y, points[i].Z)) { p.Errors.Add("Điểm " + (i + 1) + " thiếu hoặc sai toạ độ."); return p; }
            if (vent ? slopePercent != 0 : !IsSlopeOk(slopePercent, DesignSlopePercent, SlopeTolerancePercent)) { p.Errors.Add("Dốc " + F(slopePercent, 2) + " % sai luật: " + (vent ? "ống thông hơi phẳng (0 %)." : F(DesignSlopePercent, 0) + " % ± " + F(SlopeTolerancePercent, 1) + ".")); return p; }
            for (int i = 1; i < points.Count; i++) if (points[i].DistanceTo(points[i - 1]) < 1) { p.Errors.Add("Điểm " + i + " và " + (i + 1) + " trùng nhau."); return p; }

            // Điểm nằm giữa một đoạn thẳng (vd chỗ nhánh nhập vào) không sinh phụ kiện: gộp hai đoạn thành một ống. Đổi cỡ thì giữ điểm đó.
            var keep = new List<int> { 0 };
            for (int i = 1; i < points.Count - 1; i++)
            {
                int k = keep[keep.Count - 1]; bool straight = Math.Abs(dnMm[i - 1] - dnMm[i]) <= 0.5;
                for (int j = k + 1; j <= i && straight; j++) straight = PointLineDistance(points[j], points[k], points[i + 1]) <= PointTolMm && (points[j] - points[k]).Dot(points[i + 1] - points[j]) > 0;
                if (straight && AngleDeg(points[i] - points[k], points[i + 1] - points[i]) <= 0.5) p.MergedPoints++; else keep.Add(i);
            }
            keep.Add(points.Count - 1);

            for (int s = 0; s + 1 < keep.Count; s++)
            {
                int i = keep[s]; string at = "Đoạn " + (s + 1) + " từ " + points[i] + " tới " + points[keep[s + 1]];
                var g = new RouteSegment { From = points[i], To = points[keep[s + 1]], DnMm = dnMm[i], OdMm = odMm[i] };
                g.Orientation = Classify(g.From, g.To); g.LengthMm = g.PipeMm = g.From.DistanceTo(g.To); double drop = g.From.Z - g.To.Z;
                if (g.Orientation == PipeOrientation.Horizontal) g.SlopePercent = SlopePercent(g.From, g.To);
                p.Segments.Add(g);
                if (vent)
                {
                    if (g.Orientation != PipeOrientation.Horizontal) p.Errors.Add(at + ": ống thông hơi của thao tác này phải nằm ngang; nối lên trục hoặc nối lưng ống thoát thì dùng vent_to_riser, vent_connect.");
                    else if (!IsSlopeOk(g.SlopePercent, 0, SlopeTolerancePercent)) p.Errors.Add(at + ": ống thông hơi dốc " + F(g.SlopePercent, 2) + " %, phải phẳng.");
                }
                else if (drop < 0) p.Errors.Add(at + ": đi LÊN " + F(-drop, 1) + " mm theo chiều chảy. Điểm phải xếp từ đầu xa về riser, cao độ giảm dần.");
                else if (g.Orientation == PipeOrientation.Horizontal && (!IsSlopeOk(g.SlopePercent, DesignSlopePercent, SlopeTolerancePercent) || !IsSlopeOk(g.SlopePercent, slopePercent, SlopeTolerancePercent)))
                    p.Errors.Add(at + ": dốc " + F(g.SlopePercent, 2) + " %, cần đồng thời theo luật " + F(DesignSlopePercent, 2) + " % ± " + F(SlopeTolerancePercent, 1) + " và theo tham số " + F(slopePercent, 2) + " % ± " + F(SlopeTolerancePercent, 1) + " (đầu cuối theo tham số ở z " + F(g.From.Z - g.From.DistanceXY(g.To) * slopePercent / 100.0, 1) + ").");
                else if (g.Orientation == PipeOrientation.Diagonal && Math.Abs(Math.Asin(drop / g.LengthMm) * 180.0 / Math.PI - 45.0) > FittingAngleToleranceDeg)
                    p.Errors.Add(at + ": nghiêng " + F(Math.Asin(drop / g.LengthMm) * 180.0 / Math.PI, 1) + "°, ống xiên phải 45°.");
            }

            for (int s = 1; s < p.Segments.Count; s++)
            {
                RouteSegment a = p.Segments[s - 1], b = p.Segments[s]; double deg = AngleDeg(a.To - a.From, b.To - b.From); string at = "Chỗ gãy " + a.To;
                if (Math.Abs(a.DnMm - b.DnMm) > 0.5)
                {
                    if (deg > 0.6) p.Errors.Add(at + ": vừa đổi hướng " + F(deg, 1) + "° vừa đổi cỡ DN" + F(a.DnMm, 0) + " → DN" + F(b.DnMm, 0) + ": chỉ đổi cỡ trên đoạn thẳng, tại Y hoặc tê.");
                    else if (b.DnMm < a.DnMm) p.Errors.Add(at + ": cỡ nhỏ lại theo chiều về riser (DN" + F(a.DnMm, 0) + " → DN" + F(b.DnMm, 0) + ").");
                    else p.SizeBreaks.Add(a.To);
                    continue;
                }
                double nominal = IsBendOk(deg, FittingAngleToleranceDeg) ? 45 : vent && Math.Abs(deg - 90) <= FittingAngleToleranceDeg ? 90 : 0;
                if (nominal == 0)
                {
                    p.Errors.Add(at + ": gãy " + F(deg, 1) + "°. " + (vent ? "Ống thông hơi chỉ dùng co 90° hoặc lơi 45°." : Math.Abs(deg - 90) <= FittingAngleToleranceDeg
                        ? "Ống thoát không dùng co 90°: chia thành hai lơi 45°" + (legs[keep[s]] != null ? ", hai tâm cách nhau ít nhất " + F(legs[keep[s]].Sum + minPipeMm, 1) + " mm." : ".") : "Ống thoát chỉ đổi hướng bằng lơi 45°."));
                    continue;
                }
                a.TurnTo = b.TurnFrom = p.Turns.Count;
                var measured = legs[keep[s]];
                // Co 90° có hai chân khác nhau chưa xác định được chiều lắp: vẫn đo lại sau dựng.
                bool matchingLegs = measured != null && Math.Abs(measured.BendDeg - nominal) <= FittingAngleToleranceDeg && (nominal == 45 || Math.Abs(measured.LongMm - measured.ShortMm) <= 0.01);
                p.Turns.Add(new RouteTurn { Center = a.To, Deg = deg, NominalDeg = nominal, Legs = matchingLegs ? measured : null });
            }

            // Cổng phía thượng lưu nhận chân dài, phía hạ lưu nhận chân ngắn (như mẫu PP).
            for (int s = 0; s < p.Segments.Count; s++)
            {
                var g = p.Segments[s]; ElbowLegs up = g.TurnFrom >= 0 ? p.Turns[g.TurnFrom].Legs : null, dn = g.TurnTo >= 0 ? p.Turns[g.TurnTo].Legs : null;
                double need = (up != null ? up.ShortMm : 0) + (dn != null ? dn.LongMm : 0);
                g.PipeMm = g.LengthMm - need; g.Complete = (g.TurnFrom < 0 || up != null) && (g.TurnTo < 0 || dn != null);
                string at = "Đoạn " + (s + 1) + " từ " + g.From + " tới " + g.To;
                if (g.PipeMm < minPipeMm - 1e-9)
                    p.Errors.Add(at + ": dài " + F(g.LengthMm, 1) + " mm, cần ≥ " + F(need + minPipeMm, 1) + " mm (chân lơi " + F(need, 0) + " + ống " + F(minPipeMm, 1) + ").");
                else if (up != null && dn != null && g.LengthMm < 2 * dn.LongMm + minPipeMm) p.Warnings.Add(at + ": dài " + F(g.LengthMm, 1) + " mm, chỉ dựng được khi hai lơi quay chân ngắn, dài đúng chiều; đọc lại sau khi dựng sẽ kiểm.");
                if (!g.Complete) p.Warnings.Add(at + ": chưa có số chân phụ kiện cho cỡ này; chiều dài ống chỉ kiểm được khi dựng thử (dry run đo từ phụ kiện vừa dựng).");
            }
            return p;
        }

        /// <summary>Chiều dài (mm) hai đoạn thẳng nằm đè lên nhau: cùng phương (≤ 0,5°) và cách trục ≤ axisTol. 0 = không đè.</summary>
        public static double OverlapMm(Vec3 a, Vec3 b, Vec3 p, Vec3 q, double axisTolMm)
        {
            double ang = AngleDeg(b - a, q - p);
            if (double.IsNaN(ang) || (ang > 0.5 && ang < 179.5)) return 0;
            var u = (b - a).Normalized(); double len = a.DistanceTo(b), t0 = (p - a).Dot(u), t1 = (q - a).Dot(u);
            double lo = Math.Max(0, Math.Min(t0, t1)), hi = Math.Min(len, Math.Max(t0, t1));
            if (hi <= lo) return 0;
            var mid = p + (q - p) * (((lo + hi) / 2 - t0) / (t1 - t0));
            return PointLineDistance(mid, a, b) <= axisTolMm ? hi - lo : 0;
        }

        /// <summary>Đầu tuyến gặp cổng có sẵn: đúng chỗ ± 2 mm, cùng cỡ, cổng nhìn thẳng dọc ống (lệch ≤ 0,6°). away = hướng từ đầu ống vào thân ống. null = nối được.</summary>
        public static string PortRefusal(Vec3 point, Vec3 away, double dnMm, Vec3 portAt, Vec3 portOut, double portDnMm)
        {
            double d = point.DistanceTo(portAt), ang = AngleDeg(portOut, away);
            if (!(d <= PointTolMm)) return "cổng hở gần nhất ở " + portAt + ", cách đầu tuyến " + F(d, 1) + " mm (cho phép " + F(PointTolMm, 0) + ").";
            if (!(ang <= 0.6)) return "cổng lệch hướng ống " + F(ang, 1) + "° (cho phép 0.6).";
            if (!(Math.Abs(portDnMm - dnMm) <= 1)) return "cổng DN" + F(portDnMm, 0) + ", ống DN" + F(dnMm, 0) + ".";
            return null;
        }

        // ── Đo lại phụ kiện và so sau khi dựng ──────────────────────────────────────────────

        public sealed class FittingShape
        {
            public Vec3 Center;
            public double BendDeg = double.NaN;           // phụ kiện 2 cổng
            public double BranchDeg = double.NaN;         // phụ kiện 3 cổng: góc nhọn giữa nhánh và trục chạy
            public int BranchIndex = -1;
            public double[] LegsMm = new double[0];
            public double AxesGapMm = double.NaN;
        }

        /// <summary>Đo hình học phụ kiện từ các CỔNG của chính nó (không phụ thuộc ống nối): tâm = giao trục, chân = tâm tới mặt cổng, góc gãy hoặc góc nhánh.</summary>
        public static FittingShape MeasureFitting(IList<PortFacts> ports)
        {
            var s = new FittingShape();
            if (ports == null || ports.Count < 2) return s;
            int a = 0, b = 1;
            if (ports.Count >= 3)
            {
                var dirs = new List<Vec3>(); foreach (var q in ports) dirs.Add(q.OutDir);
                int bi; double ang = BranchAngleDeg(dirs, out bi);
                s.BranchIndex = bi; s.BranchDeg = Math.Min(ang, 180.0 - ang);
                a = bi; b = bi == 0 ? 1 : 0;
            }
            else s.BendDeg = ElbowDeflectionDeg(ports[0].OutDir, ports[1].OutDir);
            double gap;
            s.Center = AxesCorner(ports[a].Origin, ports[a].Origin + ports[a].OutDir * 1000.0, ports[b].Origin, ports[b].Origin + ports[b].OutDir * 1000.0, out gap);
            s.AxesGapMm = gap;
            s.LegsMm = new double[ports.Count];
            for (int i = 0; i < ports.Count; i++) s.LegsMm[i] = double.IsNaN(s.Center.X) ? double.NaN : ports[i].Origin.DistanceTo(s.Center);
            return s;
        }

        /// <summary>Lệch hướng 3D (độ) giữa ống đo được và véc-tơ kế hoạch, CÓ DẤU chiều: ống lật ngược cho 180°, nghiêng ngược dốc vẫn lộ.</summary>
        public static double VectorErrorDeg(Vec3 measuredFrom, Vec3 measuredTo, Vec3 plannedFrom, Vec3 plannedTo)
        {
            return AngleDeg(measuredTo - measuredFrom, plannedTo - plannedFrom);
        }

        /// <summary>Một ống đọc lại sau khi dựng. AtFrom / AtTo là đầu THẬT nằm ở phía From / To, nhận theo phụ kiện nó nối vào (không xếp lại theo kế hoạch).</summary>
        public sealed class PipeReadback
        {
            public Vec3 AtFrom, AtTo;
            public Vec3 From, To;                       // tâm lơi hoặc đầu tự do theo kế hoạch
            public bool FreeFrom, FreeTo;               // đầu tự do ⇒ phải đúng điểm; đầu có lơi ⇒ lùi vào một chân lơi
            public double PlannedLengthMm, MinPipeMm;
            public double SlopePercent = double.NaN;    // NaN = không chấm dốc (ống đứng, ống xiên)
        }

        public sealed class PipeReadbackResult { public double VectorErrorDeg, AxisOffsetMm, LengthMm, SlopePercent = double.NaN; public readonly List<string> Problems = new List<string>(); }

        /// <summary>Dốc 1 % là 0,57° nên 0,1° bắt được ống phẳng và ống dốc ngược; sai dốc nhỏ hơn do IsSlopeOk chấm (± 0,1 %).</summary>
        public const double VectorTolDeg = 0.1;
        public const double PointTolMm = 2.0;
        public const double FixedTolMm = 0.1;

        /// <summary>H5, H6: hướng 3D CÓ CHIỀU, lệch trục, chiều dài thật so kế hoạch ± 2, không ngắn hơn ống tối thiểu, đầu tự do đúng chỗ, dốc ± 0,1 %.</summary>
        public static PipeReadbackResult CheckReadback(PipeReadback m)
        {
            var r = new PipeReadbackResult();
            r.VectorErrorDeg = VectorErrorDeg(m.AtFrom, m.AtTo, m.From, m.To);
            r.AxisOffsetMm = Math.Max(PointLineDistance(m.AtFrom, m.From, m.To), PointLineDistance(m.AtTo, m.From, m.To));
            r.LengthMm = m.AtFrom.DistanceTo(m.AtTo);
            if (!(r.VectorErrorDeg <= VectorTolDeg)) r.Problems.Add(r.VectorErrorDeg > 90 ? "ống bị LẬT: hai đầu nằm ngược phía so với lơi nó nối vào" : "lệch hướng 3D " + F(r.VectorErrorDeg, 3) + "° so với kế hoạch (cho phép " + F(VectorTolDeg, 1) + ")");
            if (!(r.AxisOffsetMm <= PointTolMm)) r.Problems.Add("lệch trục " + F(r.AxisOffsetMm, 1) + " mm");
            if (!(Math.Abs(r.LengthMm - m.PlannedLengthMm) <= PointTolMm)) r.Problems.Add("dài thật " + F(r.LengthMm, 1) + " mm, kế hoạch " + F(m.PlannedLengthMm, 1) + " (family lơi quay chân dài/ngắn khác kế hoạch, hoặc chân lơi khai sai)");
            if (!(r.LengthMm >= m.MinPipeMm)) r.Problems.Add("dài thật " + F(r.LengthMm, 1) + " mm, ngắn hơn mức tối thiểu " + F(m.MinPipeMm, 1));
            if (m.FreeFrom && !(m.AtFrom.DistanceTo(m.From) <= FixedTolMm)) r.Problems.Add("đầu " + m.From + " bị dời " + F(m.AtFrom.DistanceTo(m.From), 2) + " mm");
            if (m.FreeTo && !(m.AtTo.DistanceTo(m.To) <= FixedTolMm)) r.Problems.Add("đầu " + m.To + " bị dời " + F(m.AtTo.DistanceTo(m.To), 2) + " mm");
            if (!double.IsNaN(m.SlopePercent))
            {
                r.SlopePercent = SlopePercent(m.AtFrom, m.AtTo);
                if (!IsSlopeOk(r.SlopePercent, m.SlopePercent, SlopeTolerancePercent)) r.Problems.Add("dốc đo lại " + F(r.SlopePercent, 3) + " % khác " + F(m.SlopePercent, 2) + " % ± " + F(SlopeTolerancePercent, 1));
            }
            return r;
        }

        /// <summary>H8: đầu chờ phải thuộc đúng sàn vừa quét: từ đáy sàn tới mặt sàn + maxAboveMm. null = được.</summary>
        public static string TopSlabRefusal(double topZ, double floorBotZ, double floorTopZ, double maxAboveMm)
        {
            if (topZ < floorBotZ) return "Đầu chờ z " + F(topZ, 1) + " nằm DƯỚI đáy sàn quét được (" + F(floorBotZ, 1) + "): level_id có thể đang trỏ nhầm tầng.";
            if (topZ > floorTopZ + maxAboveMm) return "Đầu chờ z " + F(topZ, 1) + " cao hơn mặt sàn quét được (" + F(floorTopZ, 1) + ") quá " + F(maxAboveMm, 0) + " mm: level_id có thể đang trỏ nhầm tầng.";
            return null;
        }

        /// <summary>
        /// Dịch chuyển lớn nhất của một phần tử lân cận: ghép từng điểm trước với điểm sau gần nhất. Khác số điểm ⇒ NaN (coi là đã đổi).
        /// </summary>
        public static double MaxDisplacementMm(IList<Vec3> before, IList<Vec3> after)
        {
            if (before == null || after == null || before.Count != after.Count) return double.NaN;
            // Đo cả hai chiều: tâm phụ kiện có thể trùng một cổng, khi đó đo một chiều không thấy tâm bị dời.
            double worst = 0;
            foreach (var pair in new[] { new[] { before, after }, new[] { after, before } })
                foreach (var p in pair[0])
                {
                    double best = double.MaxValue;
                    foreach (var q in pair[1]) best = Math.Min(best, p.DistanceTo(q));
                    worst = Math.Max(worst, best);
                }
            return worst;
        }
    }

    // ═══════════════════════════════════════════════════════════════════════════════════════
    //  DRN-02b — nhận ỐNG CHÍNH, ỐNG PHỤ và CO của một mạng thoát nước chỉ từ hình học và kết nối.
    //  Luật chủ dự án 29/12/2026: đi từ riser ngược lên; tại Y hai cổng thẳng hàng là ống chính, cổng xiên là ống phụ;
    //  ống chính kết thúc ở CO; ống chính không nhỏ hơn ống phụ nhập vào; đánh số ống phụ từ CO về riser (WP-1, WP-2…, nhánh thêm một cấp WP-3.1);
    //  mỗi phễu, lavabo, bồn phải lần được về riser; chỉ một chiều dốc, về riser.
    // ═══════════════════════════════════════════════════════════════════════════════════════

    public sealed class NetPort
    {
        public Vec3 Origin, OutDir;                              // OutDir: hướng RA khỏi phần tử, đơn vị
        public double DnMm = double.NaN;
        public readonly List<long> To = new List<long>();        // id phần tử nối vào cổng này, kể cả phần tử không đọc được (ống mềm…)
    }

    public sealed class NetNode
    {
        public long Id;
        public string Kind;                                      // pipe | fitting | trap | cap | fixture
        public double OdMm;                                      // chỉ ống
        public bool IsVent;                                      // thuộc hệ thông hơi ⇒ không đi vào
        public bool Fringe;                                      // đọc chỉ để biết phía riser là gì ⇒ không tính là phần bị sót
        public readonly List<NetPort> Ports = new List<NetPort>();
        public bool IsPipe { get { return Kind == "pipe"; } }
    }

    /// <summary>Một tuyến: ống chính (Level 0) hoặc ống phụ. Path đi từ phía riser ngược lên.</summary>
    public sealed class NetLine
    {
        public string Name, Parent, EndKind;                     // EndKind: co | cap (nút bịt sai cấu tạo CO) | open (đầu chờ) | fixture | outside | loop
        public string CapProblem;                                // vì sao nút bịt không phải CO
        public int Level;
        public readonly List<long> Path = new List<long>();
        public long EndId, WyeId, FromId;                        // FromId: phần tử ngay phía riser của phần tử đầu tiên
        public Vec3 EndPoint;
        public double EntryUpDeg = double.NaN;                   // độ ngẩng của cổng nhánh tại Y
        public double FirstOdMm = double.NaN, MinOdMm = double.NaN, MaxOdMm = double.NaN;
        public double LengthXYMm;
        public bool HasTrap;
    }

    public sealed class NetDevice
    {
        public string Label;
        public long NodeId;                                      // 0 = nhận theo điểm
        public Vec3 Point = new Vec3(double.NaN, double.NaN, double.NaN);   // Z = NaN: chưa biết thiết bị ở tầng nào
        public bool? Reached;                                    // null = có đầu chờ trùng mặt bằng nhưng chưa biết cao độ nên không kết luận
        public string LineName;
        public readonly List<string> Route = new List<string>(); // vd WP-3.1 → WP-3 → WP-0
    }

    public sealed class NetResult
    {
        public readonly List<NetLine> Lines = new List<NetLine>();
        public readonly List<RuleViolation> Issues = new List<RuleViolation>();
        public readonly List<NetDevice> Devices = new List<NetDevice>();
        public readonly List<long> VentTaps = new List<long>();          // phụ kiện có nhánh thông hơi
        public readonly List<long> OpenBranchPorts = new List<long>();   // Y có cổng nhánh còn hở
        public readonly List<long> Downstream = new List<long>();        // phần thoát tiếp sau chân riser: có nối, không thuộc mạng của các ống chính
        public readonly List<List<long>> OtherRisers = new List<List<long>>();   // cụm không nối tới riser này nhưng tự có riser riêng (căn khác trong cùng view)
        public readonly List<long> Unvisited = new List<long>();         // phần tử trong phạm vi nhưng không nối tới riser
        public int Mains;
        /// <summary>V2-6: ống có dốc ngoài 1 % ± 0,1 (đúng chiều). Đang là CẢNH BÁO, chờ chủ dự án quyết là lỗi hay không.</summary>
        public List<RuleViolation> SlopeWarnings { get { return Issues.FindAll(i => i.Code == "slope_out_of_range"); } }
        /// <summary>Mã các chỗ CHƯA ĐỦ DỮ LIỆU để kết luận.</summary>
        public readonly List<string> Undetermined = new List<string>();
        /// <summary>false = có lỗi; null = không thấy lỗi nhưng còn chỗ chưa kiểm được; true = đã kiểm đủ và sạch.</summary>
        public bool? Valid { get { foreach (var i in Issues) if (i.Severity != "warning") return false; return Undetermined.Count > 0 ? (bool?)null : true; } }
        public NetLine Find(string name) { foreach (var l in Lines) if (l.Name == name) return l; return null; }
    }

    public static partial class DrainageRules
    {
        /// <summary>Hai cổng coi là thẳng hàng khi tích vô hướng hai hướng ra &lt; −0,99 (lệch ≤ 8°).</summary>
        public const double RunPortDot = -0.99;

        /// <summary>Ống thoát dốc dưới mức này coi như phẳng (cùng ngưỡng tối thiểu 0,5 % của AutoConnectY — PipeSlopeHelper.cs:52).</summary>
        public const double MinDrainSlopePercent = 0.5;

        /// <summary>
        /// startId: ống đứng của riser (mỗi nhánh rời trục là một ống chính), hoặc ống ngang đầu tiên phía riser (đầu THẤP là phía riser).
        /// zNoiseMm: sai số cao độ của số liệu (Revit 0,01; số làm tròn một chữ số lẻ 0,15).
        /// scopeGap: null = đã kiểm đủ phần tử phải thuộc mạng. Khác null = mã lý do chưa kiểm đủ (scope_not_checked, scope_declared_only,
        /// view_misses_network) ⇒ không bao giờ kết luận Valid = true.
        /// </summary>
        public static NetResult AnalyzeNetwork(IList<NetNode> nodes, long startId, string prefix, IList<NetDevice> devices, double deviceTolMm, double deviceZTolMm, double zNoiseMm, string scopeGap)
        {
            var r = new NetResult();
            var map = new Dictionary<long, NetNode>();
            foreach (var n in nodes) if (!map.ContainsKey(n.Id)) map[n.Id] = n;
            MarkVentFittings(map);
            if (scopeGap != null) r.Undetermined.Add(scopeGap);
            NetNode start;
            if (!map.TryGetValue(startId, out start) || !start.IsPipe || start.Ports.Count < 2)
            {
                AddIssue(r, "start_not_found", "error", startId, 0, "một ống có hai đầu", "Không thấy ống bắt đầu " + startId + " trong phạm vi đã đọc.");
                return r;
            }
            var visited = new HashSet<long>();
            var roots = new List<KeyValuePair<long, long>>();     // (phần tử đầu tiên của ống chính, phần tử phía riser)
            if (IsVerticalPipe(start))
            {
                if (LeadsDownTo(map, start.Id, 0) == "trap") { AddFunnelStack(r, startId, startId); return r; }
                CollectRiser(map, start, visited, roots, r);
            }
            else
            {
                var low = LowPort(start);
                if (Math.Abs(start.Ports[0].Origin.Z - start.Ports[1].Origin.Z) <= zNoiseMm)
                {
                    AddIssue(r, "start_flat", "error", startId, 0, "ống dốc về riser", "Ống bắt đầu " + startId + " phẳng: không biết đầu nào về phía riser.");
                    return r;
                }
                long from = FirstIn(map, low);
                if (low.To.Count == 0) AddIssue(r, "start_not_connected", "error", startId, 0, "đầu thấp nối vào riser", "Đầu thấp của ống bắt đầu " + startId + " đang HỞ: cả mạng chưa nối vào riser.");
                else if (from == 0) AddIssue(r, "start_unread", "error", startId, low.To[0], "đầu thấp nối vào riser", "Đầu thấp của ống bắt đầu " + startId + " nối vào " + low.To[0] + ", phần tử không đọc được (ống mềm, khác loại): chưa thấy đường tới riser.");
                else
                {
                    visited.Add(from);
                    var trail = new List<long>(); string down = LeadsDownTo(map, from, startId, trail);
                    // Chân riser rẽ ngang ra cống: phần sau chân là hạ lưu, không phải ống chính thứ hai và không phải cụm rời.
                    if (down == "riser" && trail.Count > 1) { var onStack = new HashSet<long>(trail); onStack.Add(startId); MarkDownstream(map, trail[trail.Count - 1], onStack, r); foreach (long id in r.Downstream) visited.Add(id); }
                    if (down == "trap") AddFunnelStack(r, startId, from);
                    else if (down != "riser") Unsure(r, "start_not_at_riser", startId, "ống sát riser", "Ống bắt đầu " + startId + " nối xuống " + from + ", chưa chắc là riser (" + (down == "none" ? "không có ống đứng đi xuống" : "ống đứng rẽ ngang ngay bên dưới") + "): phần hạ lưu không được xét.");
                }
                foreach (var n in nodes)
                    if (n.Fringe && n.IsPipe && !n.IsVent && n.Id != startId && !r.Downstream.Contains(n.Id) && Classify(n.Ports[0].Origin, n.Ports[1].Origin) == PipeOrientation.Horizontal)
                        Unsure(r, "other_main_at_riser", n.Id, "kiểm mọi ống ngang vào riser", "Ống ngang " + n.Id + " cũng nối vào riser cạnh ống bắt đầu nhưng chưa được xét: chạy lại từ ống đó hoặc từ ống đứng của riser.");
                roots.Add(new KeyValuePair<long, long>(startId, from));
            }
            if (roots.Count == 0) AddIssue(r, "no_main", "error", startId, 0, "ít nhất một ống ngang rời riser", "Riser " + startId + " không có ống ngang nào nối vào.");
            r.Mains = roots.Count;
            for (int i = 0; i < roots.Count; i++)
            {
                string tag = roots.Count > 1 ? prefix + "[" + (i + 1) + "]" : prefix;     // riser phục vụ nhiều tầng: mỗi ống chính một nhóm số riêng
                Grow(map, roots[i].Key, roots[i].Value, tag + "-0", tag + "-", 0, null, 0, double.NaN, visited, r);
            }

            foreach (var line in r.Lines)
            {
                if (line.EndKind == "cap")
                    AddIssue(r, "cleanout_wrong_shape", line.Level == 0 ? "error" : "warning", line.EndId, 0, "lơi 45° ngẩng lên + nút bịt cùng cỡ", "Tuyến " + line.Name + " kết thúc bằng nút bịt " + line.EndId + " nhưng không phải CO: " + line.CapProblem + ".");
                else if (line.Level == 0 && line.EndKind != "co")
                    AddIssue(r, "main_without_cleanout", "error", line.EndId, 0, "đầu xa ống chính có CO", "Ống chính " + line.Name + " kết thúc ở phần tử " + line.EndId + " (" + EndText(line.EndKind) + "), không có CO.");
                else if (line.EndKind == "outside")
                    Unsure(r, "line_leaves_scope", line.EndId, "đọc được hết tuyến", "Ống phụ " + line.Name + " nối tiếp sang phần tử không đọc được sau " + line.EndId + ".");
                if (line.EndKind == "loop") AddIssue(r, "network_loop", "error", line.EndId, 0, "mạng cây, không khép vòng", "Tuyến " + line.Name + " quay lại phần tử " + line.EndId + " đã đi qua.");
                CheckLineSlope(map, line, zNoiseMm, r);
            }
            CheckMainSize(map, r);

            foreach (var n in nodes) if (!n.IsVent && !n.Fringe && !visited.Contains(n.Id) && !r.Unvisited.Contains(n.Id)) r.Unvisited.Add(n.Id);
            foreach (var cluster in Clusters(map, r.Unvisited))
            {
                if (HasOwnRiser(map, cluster)) { r.OtherRisers.Add(cluster); foreach (long id in cluster) r.Unvisited.Remove(id); continue; }
                AddIssue(r, "unconnected_elements", "error", cluster[0], cluster.Count, "mọi phần tử nối về riser", "Cụm " + cluster.Count + " phần tử không nối tới riser: " + string.Join(", ", cluster.GetRange(0, Math.Min(10, cluster.Count))) + (cluster.Count > 10 ? "…" : "") + ".");
            }
            // Đầu chờ của phần không nối: một thiết bị tiềm năng không về được riser.
            foreach (long id in r.Unvisited)
            {
                var n = map[id];
                if (!n.IsPipe) continue;
                foreach (var q in n.Ports)
                    if (q.To.Count == 0 && q.OutDir.Z > VerticalDirZ)
                        AddIssue(r, "inlet_unreached", "error", id, 0, "mọi đầu chờ lần được về riser", "Đầu chờ hướng lên của ống " + id + " tại " + q.Origin + " không lần được về riser.");
            }
            if (devices != null) foreach (var d in devices) { LocateDevice(d, r, deviceTolMm, deviceZTolMm); r.Devices.Add(d); }
            foreach (var d in r.Devices)
            {
                if (d.Reached == false) AddIssue(r, "device_unreached", "error", d.NodeId, 0, "mọi phễu, lavabo, bồn lần được về riser", "Thiết bị '" + d.Label + "' không lần được đường về riser.");
                else if (d.Reached == null) Unsure(r, "device_floor_unknown", d.NodeId, "biết cao độ thiết bị", "Thiết bị '" + d.Label + "' trùng mặt bằng với đầu chờ của " + d.LineName + " nhưng không có cao độ: có thể là đầu chờ của tầng khác. Truyền z_mm.");
            }
            return r;
        }

        /// <summary>Cảnh báo kèm ghi nhận "chưa đủ dữ liệu" ⇒ Valid không thể là true.</summary>
        private static void Unsure(NetResult r, string code, long id, string expected, string message)
        {
            AddIssue(r, code, "warning", id, 0, expected, message);
            if (!r.Undetermined.Contains(code)) r.Undetermined.Add(code);
        }

        private static void AddFunnelStack(NetResult r, long startId, long at)
        {
            AddIssue(r, "start_is_funnel_stack", "error", startId, at, "ống sát riser", "Ống bắt đầu " + startId + " dẫn vào ống đứng có BẪY bên dưới (qua " + at + "): đó là ống đứng của phễu, không phải riser.");
        }

        /// <summary>V2-3: chân riser rẽ ngang ra cống. Mọi thứ nối tiếp từ đó là hạ lưu, không phải ống chính và không phải cụm rời.</summary>
        private static void MarkDownstream(Dictionary<long, NetNode> map, long from, HashSet<long> visited, NetResult r)
        {
            var q = new Queue<long>(); q.Enqueue(from);
            while (q.Count > 0) foreach (var p in map[q.Dequeue()].Ports) foreach (long to in p.To) if (map.ContainsKey(to) && visited.Add(to)) { r.Downstream.Add(to); q.Enqueue(to); }
        }

        /// <summary>Riser cao liền mạch ít nhất chừng này; ống đứng của phễu, lavabo ngắn hơn nhiều (dài nhất trong mẫu 645).</summary>
        public const double RiserMinHeightMm = 2000.0;

        /// <summary>Chiều cao liền mạch của trục đứng chứa ống này, đo qua các phụ kiện thẳng hàng.</summary>
        private static double VerticalExtent(Dictionary<long, NetNode> map, long pipe)
        {
            double lo = double.MaxValue, hi = double.MinValue; var seen = new HashSet<long> { pipe }; var q = new Queue<long>(); q.Enqueue(pipe);
            while (q.Count > 0)
                foreach (var p in map[q.Dequeue()].Ports)
                {
                    if (Math.Abs(p.OutDir.Z) < VerticalDirZ) continue;
                    lo = Math.Min(lo, p.Origin.Z); hi = Math.Max(hi, p.Origin.Z);
                    long to = FirstIn(map, p); if (to != 0 && map[to].Kind != "trap" && seen.Add(to)) q.Enqueue(to);
                }
            return hi - lo;
        }

        /// <summary>V2-9: cụm có riser riêng = có trục đứng cao từ RiserMinHeightMm trở lên và bên dưới không phải bẫy.</summary>
        private static bool HasOwnRiser(Dictionary<long, NetNode> map, List<long> cluster)
        {
            foreach (long id in cluster) if (IsVerticalPipe(map[id]) && VerticalExtent(map, id) >= RiserMinHeightMm && LeadsDownTo(map, id, 0) != "trap") return true;
            return false;
        }

        /// <summary>L2: phụ kiện chỉ còn dính ống thông hơi (vd co nối thẳng vào tê) thuộc phần thông hơi, không phải ống phụ.</summary>
        private static void MarkVentFittings(Dictionary<long, NetNode> map)
        {
            foreach (var n in map.Values)
            {
                // Chỉ xét phụ kiện tối đa hai cổng: tê có thể nằm giữa hai phụ kiện thoát (không có ống thoát kề) mà vẫn là tê của tuyến thoát.
                if (n.IsPipe || n.IsVent || n.Ports.Count > 2) continue;
                bool vent = false, drain = false;
                foreach (var p in n.Ports) foreach (long id in p.To) { NetNode q; if (!map.TryGetValue(id, out q) || !q.IsPipe) continue; if (q.IsVent) vent = true; else drain = true; }
                if (vent && !drain) n.IsVent = true;
            }
        }

        private static List<List<long>> Clusters(Dictionary<long, NetNode> map, List<long> ids)
        {
            var left = new HashSet<long>(ids); var res = new List<List<long>>();
            foreach (long id in ids)
            {
                if (!left.Remove(id)) continue;
                var c = new List<long>(); var q = new Queue<long>(); q.Enqueue(id);
                while (q.Count > 0) { long k = q.Dequeue(); c.Add(k); foreach (var p in map[k].Ports) foreach (long to in p.To) if (left.Remove(to)) q.Enqueue(to); }
                c.Sort(); res.Add(c);
            }
            return res;
        }

        /// <summary>
        /// Đoạn né của riser: từ phụ kiện hai cổng, chỉ đi qua ống XIÊN và phụ kiện hai cổng, tới ống đứng kế tiếp. Trả danh sách phần tử đi qua
        /// (kết thúc bằng ống đứng) hoặc null khi không phải đoạn né.
        /// </summary>
        private static List<long> OffsetToVertical(Dictionary<long, NetNode> map, long fitting, long from)
        {
            var path = new List<long>(); long prev = from, cur = fitting;
            for (int i = 0; i < 12; i++)
            {
                var n = map[cur];
                if (n.IsVent || n.Kind == "trap" || n.Ports.Count != 2) return null;
                if (n.IsPipe) { var o = Classify(n.Ports[0].Origin, n.Ports[1].Origin); if (o == PipeOrientation.Vertical) { path.Add(cur); return path; } if (o != PipeOrientation.Diagonal) return null; }
                path.Add(cur);
                var inn = PortTo(n, prev); if (inn == null) return null;
                long next = FirstIn(map, ReferenceEquals(n.Ports[0], inn) ? n.Ports[1] : n.Ports[0]);
                if (next == 0 || path.Contains(next)) return null;
                prev = cur; cur = next;
            }
            return null;
        }

        /// <summary>Từ một phần tử đi thẳng XUỐNG: "trap" = gặp bẫy (ống đứng của phễu); "riser" = ống đứng đi tới hết phần đọc được; "turn" = rẽ ngang; "none" = không có ống đứng đi xuống.</summary>
        private static string LeadsDownTo(Dictionary<long, NetNode> map, long id, long from, List<long> trail = null)
        {
            bool pipeSeen = IsVerticalPipe(map[id]); long prev = from, cur = id, stack = pipeSeen ? id : 0;
            for (int i = 0; i < 200; i++)
            {
                var n = map[cur]; if (trail != null) trail.Add(cur);
                NetPort down = null;
                foreach (var p in n.Ports) if (p.OutDir.Z < -VerticalDirZ && (down == null || p.Origin.Z < down.Origin.Z)) down = p;
                if (down == null)
                {
                    // Không có cổng thẳng xuống: đoạn né bằng lơi thì đi tiếp, còn lại là rẽ ngang.
                    var off = pipeSeen && prev != 0 ? OffsetToVertical(map, cur, prev) : null;
                    if (off == null) return !pipeSeen ? "none" : VerticalExtent(map, stack) >= RiserMinHeightMm ? "riser" : "turn";   // chân riser rẽ ngang ra cống vẫn là riser
                    if (trail != null) trail.AddRange(off);
                    prev = off.Count > 1 ? off[off.Count - 2] : cur; cur = off[off.Count - 1]; continue;
                }
                long next = FirstIn(map, down);
                if (next == 0) { if (trail != null) trail.Clear(); return pipeSeen ? "riser" : "none"; }
                if (map[next].Kind == "trap") return "trap";
                if (IsVerticalPipe(map[next])) { pipeSeen = true; stack = next; }
                prev = cur; cur = next;
            }
            return "riser";
        }

        /// <summary>Bẫy P nhìn từ hình học: hai cổng, một cổng thẳng đứng lên, cổng kia ngẩng lên (mẫu: 45°).</summary>
        public static bool IsTrap(IList<PortFacts> ports)
        {
            if (ports == null || ports.Count != 2) return false;
            double a = ports[0].OutDir.Z, b = ports[1].OutDir.Z;
            return Math.Max(a, b) >= VerticalDirZ && Math.Min(a, b) > 0.3 && Math.Min(a, b) < VerticalDirZ;
        }

        /// <summary>
        /// Loại phần tử của mạng. category: "pipe" | "fitting" (Pipe Fitting) | "accessory" (Pipe Accessory) | "other".
        /// "other" (lavabo, bồn cầu…) LUÔN là thiết bị và là điểm dừng, dù có thêm cổng cấp nước. Phụ kiện ống một cổng: cổng hướng thẳng XUỐNG là
        /// miệng phễu, còn lại là nút bịt (mẫu: nút bịt nhìn xuống 45°).
        /// </summary>
        public static string NodeKind(string category, IList<NetPort> ports)
        {
            if (category == "pipe") return "pipe";
            if (category != "fitting" && category != "accessory") return "fixture";
            if (ports.Count == 1) return category == "fitting" && ports[0].OutDir.Z > -VerticalDirZ ? "cap" : "fixture";
            var f = new List<PortFacts>(); foreach (var p in ports) f.Add(new PortFacts { Origin = p.Origin, OutDir = p.OutDir });
            return IsTrap(f) ? "trap" : "fitting";
        }

        /// <summary>Khoảng cách từ điểm tới đường thẳng 3D qua a, b.</summary>
        public static double PointLineDistance(Vec3 p, Vec3 a, Vec3 b)
        {
            var u = (b - a).Normalized();
            if (u.Length < 0.5) return double.NaN;
            var d = p - a;
            return (d - u * d.Dot(u)).Length;
        }

        private static void AddIssue(NetResult r, string code, string severity, long id, double value, string expected, string message)
        {
            r.Issues.Add(new RuleViolation { Code = code, Rule = "NET", Severity = severity, ElementId = id, Value = value, Expected = expected, Message = message });
        }

        private static string EndText(string kind)
        {
            switch (kind) { case "open": return "đầu chờ"; case "fixture": return "thiết bị"; case "outside": return "nối ra ngoài phạm vi đã đọc"; case "loop": return "khép vòng"; default: return kind; }
        }

        private static NetPort LowPort(NetNode n)
        {
            var best = n.Ports[0];
            foreach (var p in n.Ports) if (p.Origin.Z < best.Origin.Z) best = p;
            return best;
        }

        private static long FirstIn(Dictionary<long, NetNode> map, NetPort p)
        {
            foreach (long id in p.To) if (map.ContainsKey(id)) return id;
            return 0;
        }

        private static NetPort PortTo(NetNode n, long id)
        {
            foreach (var p in n.Ports) if (p.To.Contains(id)) return p;
            return null;
        }

        /// <summary>Cổng đối thẳng với cổng vào; không có ⇒ null.</summary>
        private static NetPort RunPort(NetNode n, NetPort inn)
        {
            NetPort best = null; double bd = RunPortDot;
            foreach (var p in n.Ports)
            {
                if (ReferenceEquals(p, inn)) continue;
                double d = p.OutDir.Normalized().Dot(inn.OutDir.Normalized());
                if (d < bd) { bd = d; best = p; }
            }
            return best;
        }

        private static NetPort FarPort(NetNode n, long from) { var inn = PortTo(n, from); foreach (var p in n.Ports) if (!ReferenceEquals(p, inn)) return p; return inn; }

        private static bool IsVerticalPipe(NetNode n) { return n.IsPipe && n.Ports.Count >= 2 && Classify(n.Ports[0].Origin, n.Ports[1].Origin) == PipeOrientation.Vertical; }

        /// <summary>Đi hết trục đứng về hai phía, qua cả đoạn né bằng lơi; cổng không thẳng hàng của mỗi phụ kiện trên trục là gốc một ống chính.</summary>
        private static void CollectRiser(Dictionary<long, NetNode> map, NetNode start, HashSet<long> visited, List<KeyValuePair<long, long>> roots, NetResult r)
        {
            visited.Add(start.Id);
            foreach (var first in start.Ports)
            {
                bool up = first.OutDir.Z > 0;
                long prev = start.Id, cur = FirstIn(map, first);
                while (cur != 0 && !visited.Contains(cur))
                {
                    var n = map[cur];
                    if (n.IsVent) { r.VentTaps.Add(prev); break; }
                    var inn = PortTo(n, prev);
                    if (inn == null) break;
                    var run = RunPort(n, inn);
                    if (run == null)
                    {
                        var off = OffsetToVertical(map, cur, prev);
                        if (off != null) { foreach (long k in off) visited.Add(k); long pipe = off[off.Count - 1]; prev = pipe; cur = FirstIn(map, FarPort(map[pipe], off.Count > 1 ? off[off.Count - 2] : cur)); continue; }
                        // Lơi đổi hướng ở đầu TRÊN riser dẫn vào một ống chính; ở đầu DƯỚI là đường thoát tiếp, không xét.
                        visited.Add(cur);
                        if (!up) { MarkDownstream(map, cur, visited, r); break; }
                        foreach (var p in n.Ports) { long to = ReferenceEquals(p, inn) ? 0 : FirstIn(map, p); if (to != 0) roots.Add(new KeyValuePair<long, long>(to, cur)); }
                        break;
                    }
                    visited.Add(cur);
                    foreach (var p in n.Ports)
                    {
                        if (ReferenceEquals(p, inn) || ReferenceEquals(p, run)) continue;
                        long to = FirstIn(map, p);
                        if (to == 0) { r.OpenBranchPorts.Add(cur); continue; }
                        if (map[to].IsVent) { r.VentTaps.Add(cur); continue; }
                        roots.Add(new KeyValuePair<long, long>(to, cur));
                    }
                    prev = cur; cur = FirstIn(map, run);
                }
            }
            // Thấp trước, cao sau: thứ tự ống chính ổn định, không phụ thuộc thứ tự đọc cổng.
            roots.Sort((a, b) => { int c = PortTo(map[a.Value], a.Key).Origin.Z.CompareTo(PortTo(map[b.Value], b.Key).Origin.Z); return c != 0 ? c : a.Key.CompareTo(b.Key); });
        }

        /// <summary>H3: CO = lơi gãy 45° ± 2, miệng ngẩng lên 45° (± 2,6: ống chính dốc 1 % thêm 0,57°), nút bịt cùng cỡ ống chính. null = đúng.</summary>
        private static string CleanoutProblem(Dictionary<long, NetNode> map, NetLine line, NetResult r)
        {
            int k = line.Path.Count;
            var cap = map[line.Path[k - 1]]; var bend = k > 1 ? map[line.Path[k - 2]] : null;
            if (bend == null || bend.IsPipe || bend.Ports.Count != 2) return "nút bịt lắp thẳng, không có lơi 45°";
            var mouth = PortTo(bend, cap.Id); if (mouth == null) return "không đọc được cổng lắp nút bịt";
            var back = ReferenceEquals(bend.Ports[0], mouth) ? bend.Ports[1] : bend.Ports[0];
            double deg = ElbowDeflectionDeg(back.OutDir, mouth.OutDir), up = Math.Asin(Math.Max(-1, Math.Min(1, mouth.OutDir.Normalized().Z))) * 180.0 / Math.PI;
            if (!IsBendOk(deg, FittingAngleToleranceDeg)) return "phụ kiện trước nút bịt gãy " + F(deg, 1) + "°, không phải lơi 45°";
            if (Math.Abs(up - 45.0) > FittingAngleToleranceDeg + 0.6) return "miệng lơi ngẩng " + F(up, 1) + "°, phải ngẩng LÊN 45°";
            double main = double.NaN;
            for (int i = k - 3; i >= 0 && double.IsNaN(main); i--) if (map[line.Path[i]].IsPipe) main = map[line.Path[i]].Ports[0].DnMm;
            double a = back.DnMm, b = mouth.DnMm, c = cap.Ports[0].DnMm;
            if (!Finite(main, a, b, c)) { Unsure(r, "cleanout_size_unread", cap.Id, "nút bịt cùng cỡ ống chính", "Không đọc được cỡ của CO ở tuyến " + line.Name + "."); return null; }
            if (Math.Abs(a - main) > 1 || Math.Abs(b - main) > 1 || Math.Abs(c - main) > 1) return "lơi và nút bịt DN" + F(b, 0) + "/DN" + F(c, 0) + " khác ống DN" + F(main, 0);
            return null;
        }

        private sealed class Tap { public long Wye, First; public NetPort Port; }

        private static void Grow(Dictionary<long, NetNode> map, long first, long from, string name, string childPrefix, int level, string parent, long wye, double entryUp, HashSet<long> visited, NetResult r)
        {
            var line = new NetLine { Name = name, Parent = parent, Level = level, WyeId = wye, FromId = from, EntryUpDeg = entryUp };
            r.Lines.Add(line);
            var taps = new List<Tap>();
            long prev = from, cur = first;
            while (true)
            {
                if (visited.Contains(cur)) { line.EndKind = "loop"; line.EndId = cur; break; }
                visited.Add(cur);
                var n = map[cur];
                line.Path.Add(cur); line.EndId = cur;
                if (n.Kind == "trap") line.HasTrap = true;
                if (n.IsPipe)
                {
                    if (double.IsNaN(line.FirstOdMm)) line.FirstOdMm = n.OdMm;
                    line.MinOdMm = double.IsNaN(line.MinOdMm) ? n.OdMm : Math.Min(line.MinOdMm, n.OdMm);
                    line.MaxOdMm = double.IsNaN(line.MaxOdMm) ? n.OdMm : Math.Max(line.MaxOdMm, n.OdMm);
                    if (n.Ports.Count >= 2) line.LengthXYMm += n.Ports[0].Origin.DistanceXY(n.Ports[1].Origin);
                }
                var inn = prev != 0 ? PortTo(n, prev) : LowPort(n);
                if (inn == null) inn = LowPort(n);
                line.EndPoint = inn.Origin;
                if (n.Kind == "cap")
                {
                    line.CapProblem = CleanoutProblem(map, line, r);
                    line.EndKind = line.CapProblem == null ? "co" : "cap"; break;
                }
                if (n.Kind == "fixture") { line.EndKind = "fixture"; break; }
                var outs = new List<NetPort>();
                foreach (var p in n.Ports) if (!ReferenceEquals(p, inn)) outs.Add(p);
                if (outs.Count == 0) { line.EndKind = "open"; break; }
                var go = outs[0];
                if (outs.Count > 1)
                {
                    go = RunPort(n, inn);
                    if (go == null)
                    {
                        // Vào Y từ cổng nhánh: hai cổng còn lại thẳng hàng với nhau ⇒ Y đặt ngược chiều nước.
                        go = outs[0]; foreach (var p in outs) if (p.Origin.Z > go.Origin.Z) go = p;
                        AddIssue(r, "wye_entered_by_branch", "error", cur, 0, "cổng về riser thẳng hàng với một cổng thượng lưu", "Phụ kiện " + cur + " có cổng về riser là cổng XIÊN: Y đặt ngược chiều nước hoặc sai hướng.");
                    }
                    foreach (var p in outs)
                    {
                        if (ReferenceEquals(p, go)) continue;
                        long to = FirstIn(map, p);
                        if (p.To.Count == 0) r.OpenBranchPorts.Add(cur);
                        else if (to == 0) Unsure(r, "branch_unread", cur, "đọc được mọi nhánh", "Phụ kiện " + cur + " có nhánh nối vào " + p.To[0] + ", phần tử không đọc được.");
                        else if (map[to].IsVent) r.VentTaps.Add(cur);
                        else taps.Add(new Tap { Wye = cur, First = to, Port = p });
                    }
                }
                line.EndPoint = go.Origin;
                if (go.To.Count == 0) { line.EndKind = "open"; break; }
                long next = FirstIn(map, go);
                if (next == 0) { line.EndKind = "outside"; break; }
                if (map[next].IsVent) { r.VentTaps.Add(cur); line.EndKind = "open"; break; }
                prev = cur; cur = next;
            }
            // Đánh số từ đầu xa (CO) về riser.
            taps.Reverse();
            for (int i = 0; i < taps.Count; i++)
            {
                string child = childPrefix + (i + 1);
                double up = Math.Asin(Math.Max(-1, Math.Min(1, taps[i].Port.OutDir.Normalized().Z))) * 180.0 / Math.PI;
                Grow(map, taps[i].First, taps[i].Wye, child, child + ".", level + 1, name, taps[i].Wye, up, visited, r);
            }
        }

        /// <summary>Đi từ riser ngược lên thì mỗi ống phải CAO dần. Bằng ⇒ slope_zero; thấp dần ⇒ slope_reversed; ống ngang ngoài 1 % ± 0,1 ⇒ cảnh báo.</summary>
        private static void CheckLineSlope(Dictionary<long, NetNode> map, NetLine line, double zNoiseMm, NetResult r)
        {
            Vec3 last = new Vec3(double.NaN, 0, 0);
            long prev = line.FromId;
            for (int i = 0; i < line.Path.Count; i++)
            {
                long id = line.Path[i]; var n = map[id];
                if (n.IsPipe && n.Ports.Count >= 2)
                {
                    var near = (prev != 0 ? PortTo(n, prev) : null) ?? (double.IsNaN(last.X) ? LowPort(n) : NearestPort(n, last));
                    var far = ReferenceEquals(near, n.Ports[0]) ? n.Ports[1] : n.Ports[0];
                    double run = near.Origin.DistanceXY(far.Origin), rise = far.Origin.Z - near.Origin.Z;
                    double pct = run > 1e-9 ? rise / run * 100.0 : double.NaN;
                    bool horizontal = Classify(near.Origin, far.Origin) == PipeOrientation.Horizontal;
                    // Ống quá ngắn so với sai số số liệu thì không kết luận (vd 7 mm × 1 % = 0,07 mm).
                    bool judge = !horizontal || run * DesignSlopePercent / 100.0 > 2 * zNoiseMm;
                    // Đoạn xiên giữa bẫy và lơi sau bẫy ngẩng lên khỏi bẫy để giữ nước: đi về phía bẫy thì thấp dần, không phải dốc ngược.
                    bool trapRise = !horizontal && i + 1 < line.Path.Count && map[line.Path[i + 1]].Kind == "trap" && Classify(near.Origin, far.Origin) == PipeOrientation.Diagonal;
                    if (judge && !trapRise)
                    {
                        if (horizontal && Math.Abs(rise) <= Math.Max(zNoiseMm, run * 0.0005))
                            AddIssue(r, "slope_zero", "error", id, pct, "dốc 1 % về riser", "Ống " + id + " (" + line.Name + ") dốc 0 %: nước đọng.");
                        else if (horizontal && rise > 0 && rise + 2 * zNoiseMm < run * MinDrainSlopePercent / 100.0)
                            AddIssue(r, "slope_too_flat", "error", id, pct, "dốc 1 % về riser", "Ống " + id + " (" + line.Name + ") dốc " + F(pct, 2) + " %, dưới 0,5 %: gần như phẳng.");
                        else if (rise < 0)
                            AddIssue(r, "slope_reversed", "error", id, pct, "dốc 1 % về riser", "Ống " + id + " (" + line.Name + ") dốc NGƯỢC, thấp dần khi rời riser " + F(-rise, 1) + " mm.");
                        else if (horizontal && Math.Abs(rise - run * DesignSlopePercent / 100.0) > run * SlopeTolerancePercent / 100.0 + 2 * zNoiseMm)
                            AddIssue(r, "slope_out_of_range", "warning", id, pct, "1 % ± 0,1", "Ống " + id + " (" + line.Name + ") dốc " + F(pct, 2) + " %, ngoài 1 % ± 0,1.");
                    }
                    last = far.Origin;
                }
                prev = id;
            }
        }

        private static NetPort NearestPort(NetNode n, Vec3 at)
        {
            var best = n.Ports[0];
            foreach (var p in n.Ports) if (p.Origin.DistanceTo(at) < best.Origin.DistanceTo(at)) best = p;
            return best;
        }

        /// <summary>Đường kính ngoài mọi ống từ Y về phía riser không được nhỏ hơn ống phụ nhập vào Y đó. Ống chính ⇒ lỗi; giữa hai ống phụ ⇒ cảnh báo.</summary>
        private static void CheckMainSize(Dictionary<long, NetNode> map, NetResult r)
        {
            foreach (var child in r.Lines)
            {
                if (child.Parent == null || double.IsNaN(child.FirstOdMm)) continue;
                var parent = r.Find(child.Parent);
                double min = double.NaN; long minId = 0;
                foreach (long id in parent.Path)
                {
                    if (id == child.WyeId) break;
                    if (map[id].IsPipe && (double.IsNaN(min) || map[id].OdMm < min)) { min = map[id].OdMm; minId = id; }
                }
                if (double.IsNaN(min) || min >= child.FirstOdMm - 1.0) continue;
                AddIssue(r, parent.Level == 0 ? "main_smaller_than_branch" : "parent_smaller_than_branch", parent.Level == 0 ? "error" : "warning", minId, min, "OD ≥ " + F(child.FirstOdMm, 0),
                    "Tuyến " + parent.Name + " có ống " + minId + " OD" + F(min, 0) + " nhỏ hơn ống phụ " + child.Name + " OD" + F(child.FirstOdMm, 0) + " nhập vào phía trên.");
            }
        }

        private static void LocateDevice(NetDevice d, NetResult r, double tolMm, double zTolMm)
        {
            NetLine hit = null; double best = double.MaxValue; bool knowsZ = !double.IsNaN(d.Point.Z);
            foreach (var l in r.Lines)
            {
                if (d.NodeId != 0) { if (l.Path.Contains(d.NodeId)) hit = l; continue; }
                if (l.EndKind != "open" && l.EndKind != "fixture") continue;
                double dist = l.EndPoint.DistanceXY(d.Point), dz = knowsZ ? Math.Abs(l.EndPoint.Z - d.Point.Z) : 0;
                if (dist <= tolMm && dz <= zTolMm && dist + dz < best) { best = dist + dz; hit = l; }
            }
            // Chỉ trùng mặt bằng mà không biết cao độ: đầu chờ đó có thể thuộc tầng khác ⇒ không kết luận.
            d.Reached = hit == null ? false : d.NodeId != 0 || knowsZ ? true : (bool?)null; d.Route.Clear();
            d.LineName = hit != null ? hit.Name : null;
            for (var l = hit; l != null; l = l.Parent == null ? null : r.Find(l.Parent)) d.Route.Add(l.Name);
        }
    }

    // ═══════════════════════════════════════════════════════════════════════════════════════
    //  DRN-TH-01 (30/12/2026) — ba chi tiết chủ dự án chốt 30/12/2026 (thắng ghi chú cũ nói TH2, TH4 "không dùng"):
    //   · TH2: ống đứng → bẫy P (cổng ra ngẩng 45°) → lơi → MỘT ống ngang dốc 1 % (phễu FD đứng riêng về trục, thoát bồn tắm).
    //   · TH4: như TH2, ống đứng của phễu có tê nhận ống lavabo PHÍA TRÊN bẫy (lavabo về phễu).
    //   · Thông tắc trục đứng: Y 45° trên trục thoát, ống xiên 45° đi lên, lơi về ngang, ống ngang ra mặt tường hộp gen, nút bịt ở đầu;
    //     tâm ống ngang cách sàn hoàn thiện 1000. Là TH5 một điểm (RiserDropService) cộng nút bịt ở đầu hở.
    //  Hình học lấy đúng mã tool, không tự đặt: PipeChainBuilder.cs:148-164 (P5, P2, hạ thêm T2VerticalBonusMm), :1021-1050 (bước 100 và bước phụ
    //  sau cổng ra bẫy 45°), RiserDropService.cs:78-103 (TH5 một điểm). Số đo bẫy: [MẪU p_trap] chỉ có cho OD75; cỡ khác ⇒ null và cảnh báo.
    //  Vẫn THUẦN: không Revit, không Newtonsoft.
    // ═══════════════════════════════════════════════════════════════════════════════════════

    /// <summary>Số đo bẫy P: cổng ra cách cổng vào HorizontalMm trên mặt bằng, cao hơn OutletRiseMm, ngẩng OutletUpDeg so với mặt bằng.</summary>
    public sealed class TrapDims
    {
        public double HorizontalMm, OutletRiseMm, OutletUpDeg;
        public string Source;
        public TrapDims(double horizontalMm, double outletRiseMm, double outletUpDeg, string source) { HorizontalMm = horizontalMm; OutletRiseMm = outletRiseMm; OutletUpDeg = outletUpDeg; Source = source; }
    }

    /// <summary>Tê (Y nhánh ngang) trên ống đứng phía trên bẫy — TH4. Wye = chân dưới / chân trên / chân nhánh; null = chưa có số đo.</summary>
    public sealed class TeeSpec
    {
        public double BelowSoffitMm, TrapBelowTeeMm, BranchLengthMm, BranchSlopePercent;
        public WyeLegs Wye;
    }

    public sealed class TrapDropPlan
    {
        public bool HasTee, HasOutlet;
        public Vec3 P1, P2, P5, P6;                       // P1 mặt sàn; P2 cổng vào bẫy; P5 tâm tê; P6 đầu hở của nhánh lavabo (TH4)
        public Vec3 TrapOutlet, OutletDir;                // cổng ra của bẫy và hướng ra (đơn vị)
        public Vec3 ElbowCenter, HorizStart, HorizEnd;    // giao trục cổng ra với ống ngang; đầu gần và đầu xa (tự do) của ống ngang
        public double VerticalMm, DropExtraMm, SlopePercent;
        public double ElbowDeg = double.NaN, ElbowToEndMm = double.NaN, ElbowExtraMm = double.NaN, ElbowTrapGapMm = double.NaN;
        public double TeeToTrapMm = double.NaN, TeeToTopMm = double.NaN, BranchLengthMm = double.NaN, BranchSlopePercent = double.NaN;
        public TrapDims Trap;
        public readonly List<string> Errors = new List<string>();
        public readonly List<string> Warnings = new List<string>();
    }

    public static partial class DrainageRules
    {
        /// <summary>Hạ thêm khi bẫy P chạy chuỗi T2: mặc định của tool (PipeChainBuilder.cs:98 T2VerticalBonusMm).</summary>
        public const double TrapDropExtraDefaultMm = 500.0;
        /// <summary>Từ cổng ra bẫy 45° tool đi 100 mm dọc hướng cổng ra để tới điểm dựng lơi (PipeChainBuilder.cs:1044 stepFt).</summary>
        public const double TrapElbowStepMm = 100.0;
        /// <summary>Bước phụ ngang cho thân lơi: max(1,5 · DN, 75) (PipeChainBuilder.cs:1045).</summary>
        public const double TrapElbowExtraDnFactor = 1.5, TrapElbowExtraMinMm = 75.0;
        /// <summary>Cổng ra bẫy mẫu ngẩng 45° so với mặt bằng [MẪU p_trap outlet_up_deg].</summary>
        public const double TrapOutletUpDeg = 45.0;
        /// <summary>Mặc định BuildContext của tool cho TH4 (PipeChainBuilder.cs:85-88): tê cách đáy sàn/dầm 50, bẫy cách tê 100, nhánh 450 dốc 1 %.</summary>
        public const double TeeBelowSoffitDefaultMm = 50.0, TrapBelowTeeDefaultMm = 100.0, TeeBranchLengthDefaultMm = 450.0, TeeBranchSlopeDefaultPercent = 1.0;
        /// <summary>Chủ dự án 30/12: tâm ống ngang của đầu thông tắc trục đứng cách sàn hoàn thiện 1000.</summary>
        public const double StackCleanoutCenterAboveFloorMm = 1000.0;
        /// <summary>Dốc của ống TH2/TH4/thông tắc nằm trong 1 % ± 0,1 (luật gốc 28/12).</summary>
        public const double TrapSlopeMinPercent = 0.9, TrapSlopeMaxPercent = 1.1;

        /// <summary>
        /// Số đo bẫy P theo đường kính ngoài: chỉ OD75 có trong mẫu (HW_PP_P_Trap_Astro); cỡ khác ⇒ null (người gọi phải truyền số đo).
        /// Không gắn vật liệu: bộ TSS 30/12 dùng chung một hình cho PP và uPVC, đổi vật liệu là đổi PipeType; family bẫy khác số đo thì truyền số đo của family đó.
        /// </summary>
        public static TrapDims SampleTrapDims(double odMm)
        {
            if (Math.Abs(odMm - 75) <= 1) return new TrapDims(TrapHorizontalMm, TrapOutletAboveInletMm, TrapOutletUpDeg, "mẫu PP OD75 (HW_PP_P_Trap_Astro)");
            return null;
        }

        /// <summary>
        /// TH2 (tee = null) và TH4 (tee != null). pick = XY ống đứng; floorTopZ, lowestZ, safetyMm từ quét sàn/dầm.
        /// P1 = mặt sàn; TH2: P2 = đáy sàn/dầm − an toàn − hạ thêm; TH4: P5 = đáy − tê cách đáy, P2 = P5 − bẫy cách tê − hạ thêm (PipeChainBuilder.cs:148-164).
        /// Có số đo bẫy: cổng ra = P2 + d·H (+ cao thêm), lơi dựng tại giao trục cổng ra với ống ngang; ống ngang bắt đầu sau 100 mm xiên và bước phụ.
        /// dnMm là DN (tool lấy bước phụ theo DN ống đứng). Lơi sau bẫy gãy 45° + góc dốc (đi lên 45° rồi về ngang xuống dốc) = 45,57° ở 1 %.
        /// </summary>
        public static TrapDropPlan TrapDrop(Vec3 pick, Vec3 dirXY, double floorTopZ, double lowestZ, double safetyMm, double dropExtraMm,
                                            double ngangMm, double slopePercent, double dnMm, TrapDims trap, ElbowLegs legs, double minPipeMm, TeeSpec tee)
        {
            var p = new TrapDropPlan { HasTee = tee != null, DropExtraMm = dropExtraMm, SlopePercent = slopePercent, Trap = trap };
            var d = dirXY.NormalizedXY();
            if (!Finite(pick.X, pick.Y, floorTopZ, lowestZ, safetyMm, dropExtraMm, ngangMm, slopePercent, dnMm, minPipeMm)) { p.Errors.Add("Có tham số không phải số hữu hạn."); return p; }
            if (d.LengthXY < 0.5) { p.Errors.Add("Hướng chảy phải có hình chiếu bằng khác 0."); return p; }
            if (dropExtraMm < 0) { p.Errors.Add("Hạ thêm " + F(dropExtraMm, 1) + " mm phải ≥ 0."); return p; }
            if (slopePercent <= 0) { p.Errors.Add("Ống ngang phải dốc về trục (dốc " + F(slopePercent, 2) + " %)."); return p; }
            double s = slopePercent / 100.0;
            p.P1 = new Vec3(pick.X, pick.Y, floorTopZ);
            if (tee == null) p.P2 = new Vec3(pick.X, pick.Y, lowestZ - safetyMm - dropExtraMm);
            else
            {
                p.P5 = new Vec3(pick.X, pick.Y, lowestZ - tee.BelowSoffitMm);
                p.P2 = new Vec3(pick.X, pick.Y, p.P5.Z - tee.TrapBelowTeeMm - dropExtraMm);
            }
            p.VerticalMm = p.P1.Z - p.P2.Z;
            if (p.VerticalMm < minPipeMm) p.Errors.Add("Ống đứng dài " + F(p.VerticalMm, 1) + " mm, ngắn hơn ống tối thiểu " + F(minPipeMm, 1) + " mm: kiểm quét sàn.");

            if (tee != null)
            {
                if (tee.BranchSlopePercent <= 0) p.Errors.Add("Nhánh lavabo phải dốc về tê (dốc " + F(tee.BranchSlopePercent, 2) + " %).");
                var rev = d * -1.0;                                            // nhánh đi NGƯỢC hướng chảy của ống ngang, lên dần rời tê (PipeChainBuilder.cs:366-371)
                p.BranchLengthMm = tee.BranchLengthMm; p.BranchSlopePercent = tee.BranchSlopePercent;
                p.P6 = (p.P5 + rev * tee.BranchLengthMm).WithZ(p.P5.Z + tee.BranchLengthMm * tee.BranchSlopePercent / 100.0);
                p.TeeToTrapMm = p.P5.Z - p.P2.Z; p.TeeToTopMm = p.P1.Z - p.P5.Z;
                if (p.TeeToTopMm <= 0) p.Errors.Add("Tê ở z " + F(p.P5.Z, 1) + " không thấp hơn mặt sàn " + F(floorTopZ, 1) + ".");
                if (tee.Wye == null) p.Warnings.Add("Chưa có số đo Y/tê nhánh ngang trên ống đứng cho cỡ này: truyền wye_run_down_mm, wye_run_up_mm, wye_branch_leg_mm. Chưa kiểm được thân tê có lọt giữa bẫy và mặt sàn không.");
                else
                {
                    if (p.TeeToTrapMm < tee.Wye.RunAMm + minPipeMm) p.Errors.Add("Tê cách cổng vào bẫy " + F(p.TeeToTrapMm, 1) + " mm, thân Y chạm bẫy: cần ≥ " + F(tee.Wye.RunAMm + minPipeMm, 1) + " mm (chân dưới " + F(tee.Wye.RunAMm, 0) + " + ống " + F(minPipeMm, 1) + ").");
                    if (p.TeeToTopMm < tee.Wye.RunBMm + minPipeMm) p.Errors.Add("Tê cách mặt sàn " + F(p.TeeToTopMm, 1) + " mm, thân Y vượt đỉnh ống đứng: cần ≥ " + F(tee.Wye.RunBMm + minPipeMm, 1) + " mm.");
                    if (tee.BranchLengthMm < tee.Wye.BranchMm + minPipeMm) p.Errors.Add("Nhánh lavabo dài " + F(tee.BranchLengthMm, 1) + " mm, cần ≥ " + F(tee.Wye.BranchMm + minPipeMm, 1) + " mm (chân nhánh Y " + F(tee.Wye.BranchMm, 0) + " + ống " + F(minPipeMm, 1) + ").");
                }
            }

            if (trap == null)
            {
                p.Warnings.Add("Chưa có số đo bẫy cho cỡ này: không tính được cổng ra, tâm lơi sau bẫy và đầu ống ngang (truyền trap_horizontal_mm và trap_outlet_rise_mm). Ghi thật bị từ chối.");
                return p;
            }
            double up = trap.OutletUpDeg * Math.PI / 180.0, kc = Math.Cos(up), ks = Math.Sin(up);
            p.HasOutlet = true;
            p.OutletDir = new Vec3(d.X * kc, d.Y * kc, ks);
            p.TrapOutlet = (p.P2 + d * trap.HorizontalMm).WithZ(p.P2.Z + trap.OutletRiseMm);
            p.ElbowExtraMm = Math.Max(TrapElbowExtraDnFactor * dnMm, TrapElbowExtraMinMm);
            p.HorizStart = (p.TrapOutlet + p.OutletDir * TrapElbowStepMm) + d * p.ElbowExtraMm;
            p.HorizEnd = (p.HorizStart + d * ngangMm).WithZ(p.HorizStart.Z - ngangMm * s);
            double t = (TrapElbowStepMm * (ks + s * kc) + s * p.ElbowExtraMm) / (ks + s * kc);     // giao trục cổng ra với đường HorizStart → HorizEnd
            p.ElbowCenter = p.TrapOutlet + p.OutletDir * t;
            p.ElbowTrapGapMm = t;
            p.ElbowDeg = trap.OutletUpDeg + SlopeAngleDeg(slopePercent);
            p.ElbowToEndMm = p.ElbowCenter.DistanceTo(p.HorizEnd);
            if (legs == null) p.Warnings.Add("Chưa có chân lơi cho cỡ ống này: truyền leg_short_mm và leg_long_mm, hoặc elbow_id của một lơi cùng cỡ. Chưa kiểm ống ngang đủ dài sau lơi.");
            else if (p.ElbowToEndMm < legs.LongMm + minPipeMm)
                p.Errors.Add("Ống ngang còn " + F(p.ElbowToEndMm - legs.LongMm, 1) + " mm sau khi trừ chân lơi " + F(legs.LongMm, 0) + ", cần ngang_mm đủ để còn ≥ " + F(minPipeMm, 1) + " mm.");
            p.Warnings.Add("Tâm lơi sau bẫy = giao trục cổng ra với ống ngang, cách cổng ra " + F(t, 1) + " mm (tool đi " + F(TrapElbowStepMm, 0) + " mm xiên rồi " + F(p.ElbowExtraMm, 1) + " mm ngang, PipeChainBuilder.cs:1044-1050). Khoảng hở giữa cổng ra bẫy và cổng lơi do family lơi quyết, chưa đo trong Revit.");
            return p;
        }

        public sealed class StackCleanoutPlan
        {
            public RiserTapPlan Tap;
            public double FloorFinishZ = double.NaN, CenterAboveFloorMm, CapEndZ = double.NaN, BranchLengthMm, WallDistanceMm = double.NaN, CapLengthMm = double.NaN;
            public double ElbowCenterAboveFloorMm = double.NaN;
            public Vec3 CapFace;
            public bool HasCapFace;
            public readonly List<string> Errors = new List<string>();
            public readonly List<string> Warnings = new List<string>();
        }

        /// <summary>
        /// Thông tắc trục đứng = TH5 một điểm (RiserTapNewBranch) + nút bịt ở đầu hở. Tâm ống ngang ở ĐẦU XA (chỗ gắn nút) cách sàn hoàn thiện centerAboveFloorMm:
        /// z đầu xa = sàn + centerAboveFloorMm; P1 = đầu xa − B·dốc/100; Y trên trục ở z = P1.z − L. zYDirect (≠ NaN) thì đặt thẳng Y ở z đó, bỏ qua sàn.
        /// Chỉ định wallDistanceMm (tim trục → mặt tường hộp gen theo dirXY) thì B = wall − L − capLengthMm (đầu ống ngang tới mặt tường trừ chiều dài nút); chưa có capLengthMm
        /// thì B = wall − L và cảnh báo vì nút bịt nhô ra khỏi mặt tường. Chiều dài nút chưa biết ⇒ CapFace không tính.
        /// </summary>
        public static StackCleanoutPlan StackCleanout(double rx, double ry, double riserZmin, double riserZmax, double floorFinishZ, double centerAboveFloorMm, double zYDirect,
                                                      Vec3 dirXY, double liftMm, double branchLengthMm, double wallDistanceMm, double capLengthMm, double slopePercent)
        {
            var r = new StackCleanoutPlan { FloorFinishZ = floorFinishZ, CenterAboveFloorMm = centerAboveFloorMm, WallDistanceMm = wallDistanceMm, CapLengthMm = capLengthMm };
            if (!Finite(rx, ry, riserZmin, riserZmax, liftMm, slopePercent)) { r.Errors.Add("Có tham số không phải số hữu hạn."); r.Tap = new RiserTapPlan(); return r; }
            double L = Math.Max(RiserDropMinLiftMm, liftMm);
            bool byWall = !double.IsNaN(wallDistanceMm);
            double B = byWall ? wallDistanceMm - L - (double.IsNaN(capLengthMm) ? 0.0 : capLengthMm) : branchLengthMm;
            if (byWall && double.IsNaN(capLengthMm)) r.Warnings.Add("Chưa có chiều dài nút bịt: ống ngang dài tới đúng mặt tường, nút bịt sẽ nhô ra khỏi mặt tường (truyền cap_length_mm để trừ).");
            if (!Finite(B) || B < RiserDropMinLiftMm) { r.Errors.Add("Ống ngang dài " + F(B, 1) + " mm, cần ≥ " + F(RiserDropMinLiftMm, 0) + " mm" + (byWall ? " (tim trục tới mặt tường " + F(wallDistanceMm, 0) + " trừ L " + F(L, 0) + (double.IsNaN(capLengthMm) ? "" : " và nút " + F(capLengthMm, 0)) + ")." : ".")); r.Tap = new RiserTapPlan(); return r; }
            r.BranchLengthMm = B;
            double zY;
            if (!double.IsNaN(zYDirect)) zY = zYDirect;
            else
            {
                if (!Finite(floorFinishZ, centerAboveFloorMm)) { r.Errors.Add("Thiếu cao độ sàn hoàn thiện (floor_finish_z_mm) hoặc z_mm."); r.Tap = new RiserTapPlan(); return r; }
                r.CapEndZ = floorFinishZ + centerAboveFloorMm;
                zY = r.CapEndZ - B * slopePercent / 100.0 - L;
            }
            r.Tap = RiserTapNewBranch(rx, ry, riserZmin, riserZmax, zY, dirXY, liftMm, B, slopePercent);
            r.Errors.AddRange(r.Tap.Errors);
            if (r.Tap.Errors.Count == 0)
            {
                r.CapEndZ = r.Tap.BranchFarEnd.Z;
                if (!double.IsNaN(floorFinishZ)) r.ElbowCenterAboveFloorMm = r.Tap.P1.Z - floorFinishZ;
                if (!double.IsNaN(capLengthMm)) { r.CapFace = (r.Tap.BranchFarEnd + dirXY.NormalizedXY() * capLengthMm).WithZ(r.Tap.BranchFarEnd.Z + capLengthMm * slopePercent / 100.0); r.HasCapFace = true; }
                else r.Warnings.Add("Chiều dài nút bịt chưa có số đo (cap_length_mm): chưa tính mặt ngoài nút bịt.");
            }
            return r;
        }

        public sealed class StackTeePlan
        {
            public Vec3 TeeCenter, PlugFace, CapSeat;
            public bool HasPlugFace, HasCapSeat;
            public double FloorFinishZ = double.NaN, CenterAboveFloorMm, PlugDistanceMm = double.NaN, CapLengthMm = double.NaN;
            public readonly List<string> Errors = new List<string>();
            public readonly List<string> Warnings = new List<string>();
        }

        /// <summary>
        /// Thông tắc trục đứng kiểu bộ TSS (30/12): TÊ trên trục, nút bịt hướng ra cửa bảo trì (dirXY), tim nhánh cách sàn hoàn thiện centerAboveFloorMm (1000).
        /// Tim tê = (rx, ry, sàn + 1000) hoặc zDirect. Lề trên trục như TH5 một điểm: ≥ đáy + 100 và ≤ đỉnh − 100 (RiserDropService.cs:85-90 không có L vì nhánh nằm ngang).
        /// Số đo tê và nút bịt chưa có: chỉ tính mặt ngoài nút khi người gọi cho plugDistanceMm (tim trục → mặt ngoài nút) và đầu ống tới nút khi có thêm capLengthMm.
        /// </summary>
        public static StackTeePlan StackTee(double rx, double ry, double riserZmin, double riserZmax, double floorFinishZ, double centerAboveFloorMm, double zDirect,
                                            Vec3 dirXY, double plugDistanceMm, double capLengthMm)
        {
            var r = new StackTeePlan { FloorFinishZ = floorFinishZ, CenterAboveFloorMm = centerAboveFloorMm, PlugDistanceMm = plugDistanceMm, CapLengthMm = capLengthMm };
            var d = dirXY.NormalizedXY();
            if (!Finite(rx, ry, riserZmin, riserZmax)) { r.Errors.Add("Có tham số không phải số hữu hạn."); return r; }
            if (d.LengthXY < 0.5) { r.Errors.Add("Hướng ra cửa bảo trì phải có hình chiếu bằng khác 0."); return r; }
            double z;
            if (!double.IsNaN(zDirect)) z = zDirect;
            else
            {
                if (!Finite(floorFinishZ, centerAboveFloorMm)) { r.Errors.Add("Thiếu cao độ sàn hoàn thiện (floor_finish_z_mm) hoặc z_mm."); return r; }
                z = floorFinishZ + centerAboveFloorMm;
            }
            r.TeeCenter = new Vec3(rx, ry, z);
            if (z < riserZmin + RiserDropBottomMarginMm) r.Errors.Add("Tim tê z " + F(z, 1) + " quá gần đáy trục (cần ≥ " + F(riserZmin + RiserDropBottomMarginMm, 1) + ").");
            if (z > riserZmax - RiserDropTopMarginExtraMm) r.Errors.Add("Tim tê z " + F(z, 1) + " quá gần đỉnh trục (cần ≤ " + F(riserZmax - RiserDropTopMarginExtraMm, 1) + ").");
            if (double.IsNaN(plugDistanceMm)) r.Warnings.Add("Chưa có số đo tê và nút bịt (plug_distance_mm: tim trục → mặt ngoài nút): chưa tính được mặt ngoài nút bịt.");
            else
            {
                r.PlugFace = (r.TeeCenter + d * plugDistanceMm).WithZ(z); r.HasPlugFace = true;
                if (!double.IsNaN(capLengthMm)) { r.CapSeat = (r.TeeCenter + d * (plugDistanceMm - capLengthMm)).WithZ(z); r.HasCapSeat = true; }
                else r.Warnings.Add("Chưa có chiều dài nút bịt (cap_length_mm): chưa tính chỗ nút bịt tựa vào ống.");
            }
            return r;
        }
    }
}
