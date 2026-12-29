using System;
using System.Collections.Generic;
using System.Linq;
using LPOpenBIM.CombineCad.SpecTemplate;

// ═══════════════════════════════════════════════════════════════════════════════════════════
//  Tự kiểm OFFLINE cho SpecRules (không cần Revit). Biên dịch cùng ..\SpecRules.cs bằng csc
//  (xem run_selftest.ps1). Giá trị mong đợi viết bằng CHỮ NGUYÊN VĂN lấy từ trang hướng dẫn,
//  KHÔNG dùng hằng của SpecRules — để khi luật bị sửa sai (phá thử) thì ca phải đỏ.
//  Mã thoát: 0 = mọi ca đạt · 1 = có ca hỏng.
// ═══════════════════════════════════════════════════════════════════════════════════════════
internal static class Program
{
    private static int _pass, _fail;

    private static void Case(string id, string name, bool ok, string detail = null)
    {
        if (ok) _pass++; else _fail++;
        Console.WriteLine((ok ? "  ĐẠT  " : "  HỎNG ") + id + " · " + name + (detail != null && !ok ? "  ← " + detail : ""));
    }

    private static ViewFacts V(string name, ViewKind kind, string tpl = null, string level = null, string stage = "", string type = "", string cat = "", string lvl = "")
    {
        return new ViewFacts { Id = Math.Abs(name.GetHashCode()), Name = name, Kind = kind, TemplateName = tpl, LevelName = level, Stage = stage, Type = type, Category = cat, Level = lvl };
    }

    private static string T4(ViewTarget t) { return (t.Stage ?? "∅") + " | " + (t.Type ?? "∅") + " | " + (t.Category ?? "∅") + " | " + (t.Level ?? "∅"); }

    private static void ExpectTarget(string id, string name, ViewFacts f, string stage, string type, string cat, string lvl)
    {
        var t = SpecRules.ComputeTarget(f);
        string got = T4(t), want = (stage ?? "∅") + " | " + (type ?? "∅") + " | " + (cat ?? "∅") + " | " + (lvl ?? "∅");
        Case(id, name, got == want, "có '" + got + "' muốn '" + want + "'");
    }

    private static int Main(string[] args)
    {
        Console.OutputEncoding = System.Text.Encoding.UTF8;
        Console.WriteLine("SpecRules self-test · " + DateTime.Now.ToString("yyyy-MM-dd HH:mm:ss"));

        // ── A. Giá trị đích (Guide_05 mục D) ─────────────────────────────────────────────
        ExpectTarget("A-01", "trang hướng dẫn drafting → I / 00_0_DRAFTING VIEW / 00_GUIDE / DATA GOVERNANCE",
            V("DI_GUIDE_05_PROJECT_BROWSER", ViewKind.Drafting), "I.DRAFTING_VIEW", "00_0_DRAFTING VIEW", "00_GUIDE", "DATA GOVERNANCE");
        ExpectTarget("A-02", "catalog drafting → 01_FAMILY CATALOG / NO_LEVEL",
            V("DI_CATALOG_01_THIET_BI", ViewKind.Drafting), "I.DRAFTING_VIEW", "00_0_DRAFTING VIEW", "01_FAMILY CATALOG", "NO_LEVEL");
        ExpectTarget("A-03", "mặt bằng VT DI_M_DUCT_COORD → II / 01_M_MECHANICAL / HVAC / tên Level",
            V("M_L25_DUCT_LAYOUT", ViewKind.Plan, "DI_M_DUCT_COORD", "LEVEL_25"), "II.WORKING", "01_M_MECHANICAL", "HVAC", "LEVEL_25");
        ExpectTarget("A-04", "mặt bằng _EX VT DI_P_PIPE_WATER_SUPPLY_COORD → III / 03_P_PLUMBING / WATER SUPPLY",
            V("P_L25_WS_EX", ViewKind.Plan, "DI_P_PIPE_WATER_SUPPLY_COORD", "LEVEL_25"), "III.EXPORT", "03_P_PLUMBING", "WATER SUPPLY", "LEVEL_25");
        ExpectTarget("A-05", "3D VT DI_COORD_3D → 05_3D VIEW / COORDINATION / NO_LEVEL",
            V("3D_ALL", ViewKind.ThreeD, "DI_COORD_3D"), "II.WORKING", "05_3D VIEW", "COORDINATION", "NO_LEVEL");
        ExpectTarget("A-06", "3D VT DI_M_DUCT_SA&RA_3D → 05_3D VIEW / HVAC (giữ tên hệ ở cấp 2)",
            V("3D_SA", ViewKind.ThreeD, "DI_M_DUCT_SA&RA_3D"), "II.WORKING", "05_3D VIEW", "HVAC", "NO_LEVEL");
        ExpectTarget("A-07", "mặt cắt VT DI_SECTION → 06_SECTION / COORDINATION",
            V("Section_1", ViewKind.Section, "DI_SECTION"), "II.WORKING", "06_SECTION", "COORDINATION", "NO_LEVEL");
        ExpectTarget("A-08", "mặt bằng VT DI_M_CD → 01_M, nhánh KHÔNG đoán: giữ CHILLER hiện có",
            V("M_CD_L01", ViewKind.Plan, "DI_M_CD", "LEVEL_01", cat: "CHILLER"), "II.WORKING", "01_M_MECHANICAL", "CHILLER", "LEVEL_01");
        {
            var t = SpecRules.ComputeTarget(V("M_CD_L02", ViewKind.Plan, "DI_M_CD", "LEVEL_02"));
            Case("A-09", "mặt bằng VT DI_M_CD, category trống → unresolved VIEW_CATEGORY, không bịa", t.Category == null && t.Unresolved.Contains("VIEW_CATEGORY"), T4(t));
        }
        {
            var t = SpecRules.ComputeTarget(V("PLAN_NO_VT", ViewKind.Plan, null, "LEVEL_03"));
            Case("A-10", "mặt bằng không VT, TYPE trống → unresolved TYPE (Guide_05: điền tay)", t.Type == null && t.Unresolved.Contains("TYPE"), T4(t));
        }
        ExpectTarget("A-11", "mặt bằng VT DI_ELC_LIGHTING → 02_E_ELECTRICAL / POWER",
            V("E_L05_LTG", ViewKind.Plan, "DI_ELC_LIGHTING", "LEVEL_05"), "II.WORKING", "02_E_ELECTRICAL", "POWER", "LEVEL_05");
        ExpectTarget("A-12", "mặt bằng VT DI_F_PIPE_COORD → 04_F_FIRE PROTECTION / FIRE PROTECTION",
            V("F_L05", ViewKind.Plan, "DI_F_PIPE_COORD", "LEVEL_05"), "II.WORKING", "04_F_FIRE PROTECTION", "FIRE PROTECTION", "LEVEL_05");
        ExpectTarget("A-13", "mặt bằng VT DI_SLEEVE → 00_C_COORDINATION / COORDINATION",
            V("SLEEVE_L05", ViewKind.Plan, "DI_SLEEVE", "LEVEL_05"), "II.WORKING", "00_C_COORDINATION", "COORDINATION", "LEVEL_05");
        ExpectTarget("A-14", "mặt bằng VT DI_P_PIPE_RAIN_WATER → 03_P / DRAINAGE",
            V("P_RW", ViewKind.Plan, "DI_P_PIPE_RAIN_WATER", "LEVEL_RF"), "II.WORKING", "03_P_PLUMBING", "DRAINAGE", "LEVEL_RF");
        {
            // L6: bản _EX không VT, trống category → lấy TYPE/VIEW_CATEGORY của bản gốc
            var a = V("A", ViewKind.Plan, "DI_M_DUCT_COORD", "LEVEL_01");
            var ex = V("A_EX", ViewKind.Plan, null, "LEVEL_01");
            var ts = SpecRules.ComputeTargets(new List<ViewFacts> { a, ex });
            var te = ts[ex.Id];
            Case("A-15", "cặp A / A_EX: bản _EX nhận TYPE + VIEW_CATEGORY của bản gốc, stage III",
                te.Stage == "III.EXPORT" && te.Type == "01_M_MECHANICAL" && te.Category == "HVAC" && te.Unresolved.Count == 0, T4(te) + " unresolved=" + te.Unresolved.Count);
        }
        {
            // Chạy lần hai = 0 thay đổi: view đã đúng thì đích trùng hiện tại
            var f = V("M_L25_DUCT_LAYOUT", ViewKind.Plan, "DI_M_DUCT_COORD", "LEVEL_25", "II.WORKING", "01_M_MECHANICAL", "HVAC", "LEVEL_25");
            var t = SpecRules.ComputeTarget(f);
            Case("A-16", "view đã đúng chuẩn → đích trùng hiện tại (rebuild lần hai ra 0 thay đổi)",
                t.Stage == f.Stage && t.Type == f.Type && t.Category == f.Category && t.Level == f.Level, T4(t));
        }

        {
            // H5 (vòng 2): cùng tên "L25_HVAC" ở MẶT BẰNG và VIEW 3D; bản _EX là mặt bằng ⇒ lấy TYPE / VIEW_CATEGORY của mặt bằng.
            var plan = V("L25_HVAC", ViewKind.Plan, "DI_M_DUCT_COORD", "LEVEL_25"); plan.Id = 9101;
            var v3d = V("L25_HVAC", ViewKind.ThreeD, "DI_COORD_3D"); v3d.Id = 9102;
            var ex = V("L25_HVAC_EX", ViewKind.Plan, null, "LEVEL_25"); ex.Id = 9103;
            var ts = SpecRules.ComputeTargets(new List<ViewFacts> { v3d, plan, ex });   // 3D đứng TRƯỚC để lộ lỗi khoá theo tên
            var te = ts[ex.Id];
            Case("A-17", "cặp _EX khoá theo (tên, loại view): L25_HVAC_EX (mặt bằng) nhận 01_M_MECHANICAL / HVAC của MẶT BẰNG, không phải 05_3D VIEW",
                te.Stage == "III.EXPORT" && te.Type == "01_M_MECHANICAL" && te.Category == "HVAC" && te.Unresolved.Count == 0, T4(te) + " unresolved=" + te.Unresolved.Count);
        }
        {
            var p1 = V("DUP", ViewKind.Plan, "DI_M_DUCT_COORD", "LEVEL_01"); p1.Id = 9201;
            var p2 = V("DUP", ViewKind.Plan, "DI_P_PIPE_DRAINAGE_COORD", "LEVEL_01"); p2.Id = 9202;
            var ex = V("DUP_EX", ViewKind.Plan, null, "LEVEL_01"); ex.Id = 9203;
            var ts = SpecRules.ComputeTargets(new List<ViewFacts> { p1, p2, ex });
            var te = ts[ex.Id];
            Case("A-18", "hai bản gốc cùng tên cùng loại ⇒ bản _EX unresolved TYPE + VIEW_CATEGORY, đích null (không ghi)",
                te.Type == null && te.Category == null && te.Unresolved.Contains("TYPE") && te.Unresolved.Contains("VIEW_CATEGORY"), T4(te));
        }

        // ── B. Luật cây L1–L10 (audit_browser_tree.cs) ────────────────────────────────────
        Func<List<ViewFacts>> clean = () => new List<ViewFacts>
        {
            V("M_L25_DUCT_LAYOUT", ViewKind.Plan, "DI_M_DUCT_COORD", "LEVEL_25", "II.WORKING", "01_M_MECHANICAL", "HVAC", "LEVEL_25"),
            V("M_L25_DUCT_LAYOUT_EX", ViewKind.Plan, "DI_M_DUCT_COORD", "LEVEL_25", "III.EXPORT", "01_M_MECHANICAL", "HVAC", "LEVEL_25"),
            V("DI_GUIDE_05_PROJECT_BROWSER", ViewKind.Drafting, null, null, "I.DRAFTING_VIEW", "00_0_DRAFTING VIEW", "00_GUIDE", "DATA GOVERNANCE"),
            V("3D_ALL", ViewKind.ThreeD, "DI_COORD_3D", null, "II.WORKING", "05_3D VIEW", "COORDINATION", "NO_LEVEL"),
            V("3D_ALL_EX", ViewKind.ThreeD, "DI_COORD_3D", null, "III.EXPORT", "05_3D VIEW", "COORDINATION", "NO_LEVEL"),
            V("Section_1", ViewKind.Section, "DI_SECTION", null, "II.WORKING", "06_SECTION", "COORDINATION", "NO_LEVEL"),
            V("Section_1_EX", ViewKind.Section, "DI_SECTION", null, "III.EXPORT", "06_SECTION", "COORDINATION", "NO_LEVEL"),
        };
        Func<List<Finding>, string> rules = fs => string.Join(",", fs.Select(x => x.Rule).OrderBy(x => x).Distinct());
        {
            var fs = SpecRules.AuditTree(clean());
            Case("B-01", "bộ view sạch → 0 vi phạm", fs.Count == 0, rules(fs) + " " + string.Join(" ; ", fs.Select(x => x.Title)));
        }
        {
            var set = clean(); set[5].Stage = "";                         // xoá DI_VIEW_STAGE của Section_1 (lặp lại lượt phá thử đã làm trong Revit)
            var fs = SpecRules.AuditTree(set);
            Case("B-02", "xoá stage của Section_1 → L1 + L6 (bản gốc của _EX không ở II)", fs.Any(x => x.Rule == "L1") && fs.Any(x => x.Rule == "L6"), rules(fs));
        }
        {
            var set = clean(); set[2].Type = "00_C_COORDINATION";         // TYPE của trang hướng dẫn → coordination
            var fs = SpecRules.AuditTree(set);
            Case("B-03", "trang hướng dẫn mang TYPE 00_C_COORDINATION → L4", fs.Any(x => x.Rule == "L4") && fs.Count(x => x.Rule == "L4") == 1, rules(fs));
        }
        {
            var set = clean(); set[4].Name = "3D_ALL EX";                 // đổi tên PERSPECTIVE_EX → PERSPECTIVE EX
            var fs = SpecRules.AuditTree(set);
            Case("B-04", "đổi tên 3D_ALL_EX → '3D_ALL EX' → L6 thiếu bản _EX + L6 không đuôi + L7 dấu cách",
                fs.Count(x => x.Rule == "L6") >= 2 && fs.Any(x => x.Rule == "L7"), rules(fs) + " · " + string.Join(" ; ", fs.Select(x => x.Title)));
        }
        {
            var set = clean(); set[3].Type = "01_M_MECHANICAL"; set[4].Type = "01_M_MECHANICAL";
            var fs = SpecRules.AuditTree(set);
            Case("B-05", "view 3D mang TYPE 01_M_MECHANICAL → L5 (và không L6 vì cặp vẫn khớp)", fs.Any(x => x.Rule == "L5") && !fs.Any(x => x.Rule == "L6"), rules(fs));
        }
        {
            var set = clean(); set[0].Type = "03_P_PLUMBING"; set[1].Type = "03_P_PLUMBING";
            var fs = SpecRules.AuditTree(set);
            Case("B-06", "mặt bằng VT DI_M_DUCT_COORD nhưng TYPE 03_P_PLUMBING → L8 cả hai bản", fs.Count(x => x.Rule == "L8") == 2, rules(fs));
        }
        {
            var set = clean(); set[0].Level = "LEVEL_24"; set[2].Level = "NO_LEVEL";
            var fs = SpecRules.AuditTree(set);
            Case("B-07", "DI_VIEW_LEVEL lệch tên Level + trang hướng dẫn khác DATA GOVERNANCE → 2 phát hiện L10", fs.Count(x => x.Rule == "L10") == 2, rules(fs));
        }
        {
            var set = clean(); set[0].Type = "01_M_MECHANICL"; set[1].Type = "01_M_MECHANICL";
            var fs = SpecRules.AuditTree(set);
            Case("B-08", "gõ sai TYPE '01_M_MECHANICL' → L2 ngoài chuẩn (và L8 vì lệch VT)", fs.Count(x => x.Rule == "L2") == 2 && fs.Any(x => x.Rule == "L2" && x.Expected.Contains("01_M_MECHANICAL")), rules(fs));
        }
        {
            var set = clean(); set[0].Category = "";
            var fs = SpecRules.AuditTree(set);
            Case("B-09", "VIEW_CATEGORY trống → L3 + L6 (bản _EX lệch VIEW_CATEGORY)", fs.Any(x => x.Rule == "L3") && fs.Any(x => x.Rule == "L6"), rules(fs));
        }
        {
            var set = clean(); set.RemoveAt(1);                            // xoá bản _EX của mặt bằng
            var fs = SpecRules.AuditTree(set);
            Case("B-10", "II.WORKING thiếu bản _EX → L6, expected = tên + _EX", fs.Any(x => x.Rule == "L6" && x.Expected == "M_L25_DUCT_LAYOUT_EX"), rules(fs));
        }
        {
            var set = clean(); set[1].Stage = "II.WORKING";
            var fs = SpecRules.AuditTree(set);
            Case("B-11", "bản _EX mang II.WORKING → L6 (không ở III) + L6 (II.WORKING thiếu bản _EX_EX)", fs.Count(x => x.Rule == "L6") >= 2, rules(fs));
        }
        {
            var set = clean(); set[0].Stage = "IV.ARCHIVE"; set[1].Stage = "IV.ARCHIVE";
            var fs = SpecRules.AuditTree(set);
            Case("B-12", "stage ngoài chuẩn → L1 ngoài chuẩn, expected liệt kê 3 giá trị", fs.Count(x => x.Rule == "L1") == 2 && fs.First(x => x.Rule == "L1").Expected.Contains("III.EXPORT"), rules(fs));
        }

        {
            var set = clean(); set[4].Kind = ViewKind.Plan;   // 3D_ALL_EX giả làm mặt bằng: không còn là bản sao của view 3D 3D_ALL
            var fs = SpecRules.AuditTree(set);
            Case("B-13", "bản _EX khác LOẠI view với bản gốc → L6 thiếu bản _EX (ở gốc) + L6 mồ côi (ở bản _EX)",
                fs.Any(x => x.Rule == "L6" && x.Title.Contains("thiếu bản")) && fs.Any(x => x.Rule == "L6" && x.Title.Contains("mồ côi")),
                rules(fs) + " · " + string.Join(" ; ", fs.Select(x => x.Title)));
        }
        {
            var set = clean();
            var dup = V("3D_ALL", ViewKind.ThreeD, "DI_COORD_3D", null, "II.WORKING", "05_3D VIEW", "COORDINATION", "NO_LEVEL"); dup.Id = 9301;
            set.Add(dup);
            var fs = SpecRules.AuditTree(set);
            Case("B-14", "hai bản gốc cùng tên cùng loại → L6 'nhiều bản gốc' ở bản _EX, không ghép bừa",
                fs.Any(x => x.Rule == "L6" && x.Title.Contains("nhiều bản gốc")), rules(fs) + " · " + string.Join(" ; ", fs.Select(x => x.Title)));
        }

        // ── C. Tên tệp (Guide_02 mục 1 · 6B; ca lấy từ scripts/test_ten_tep.ps1) ─────────
        Case("C-01", "PRJA01-DI-T01-ZZ-M3-MEP-001.rvt đúng", SpecRules.CheckFileName("PRJA01-DI-T01-ZZ-M3-MEP-001", ".rvt").Count == 0);
        Case("C-02", "DI-TPL-MEP-RVT2022-R00.rte đúng", SpecRules.CheckFileName("DI-TPL-MEP-RVT2022-R00", ".rte").Count == 0);
        Case("C-03", "PRJA01-DI-T01-B01-M3-STR-002.rvt đúng", SpecRules.CheckFileName("PRJA01-DI-T01-B01-M3-STR-002", ".rvt").Count == 0);
        Case("C-04", "DI_TPL_MEP_R2022_V01.rvt sai (không 7 trường)", SpecRules.CheckFileName("DI_TPL_MEP_R2022_V01", ".rvt").Any(e => e.Contains("7 trường")));
        Case("C-05", "PRJA-XXX-ZZ-L01-M3-MEP-001 sai ORIGINATOR 3 chữ", SpecRules.CheckFileName("PRJA-XXX-ZZ-L01-M3-MEP-001", ".rvt").Any(e => e.StartsWith("ORIGINATOR")));
        Case("C-06", "PRJA-XX-ZZ-L01-M3-MEP-01 sai NUMBER 2 số", SpecRules.CheckFileName("PRJA-XX-ZZ-L01-M3-MEP-01", ".rvt").Any(e => e.StartsWith("NUMBER")));
        Case("C-07", "PRJA-XX-ZZ-L1-M3-MEP-001 sai LEVEL 1 số", SpecRules.CheckFileName("PRJA-XX-ZZ-L1-M3-MEP-001", ".rvt").Any(e => e.StartsWith("LEVEL")));
        Case("C-08", "PRJA-XX-ZZ-L01-DR-MEP-001 sai TYPE (bản vẽ không phải tệp)", SpecRules.CheckFileName("PRJA-XX-ZZ-L01-DR-MEP-001", ".rvt").Any(e => e.StartsWith("TYPE")));
        Case("C-09", "PRJA-XX-ZZ-L01-M3-MEPF-001 sai ROLE MEPF", SpecRules.CheckFileName("PRJA-XX-ZZ-L01-M3-MEPF-001", ".rvt").Any(e => e.StartsWith("ROLE")));
        Case("C-10", "chữ thường bị bắt", SpecRules.CheckFileName("prja-XX-ZZ-L01-M3-MEP-001", ".rvt").Any(e => e.Contains("chữ thường")));
        Case("C-11", "dấu cách bị bắt", SpecRules.CheckFileName("DU AN MAU - XXX - MEP", ".rvt").Any(e => e.Contains("dấu cách")));
        Case("C-12", "_R00 trong NUMBER có lời nhắc 'GỬI NGOÀI CDE'", SpecRules.CheckFileName("PRJA-XX-ZZ-L01-M3-MEP-001_R00", ".rvt").Any(e => e.Contains("GỬI NGOÀI CDE")));

        // ── D. Mẫu tên (Guide_02 mục 3 · audit_di_naming.cs) ─────────────────────────────
        Case("D-01", "DI_Text_2.5mm_black khớp mẫu kiểu chữ", SpecRules.RxText.IsMatch("DI_Text_2.5mm_black"));
        Case("D-02", "DI_Text_10.0mm_blue_bold khớp", SpecRules.RxText.IsMatch("DI_Text_10.0mm_blue_bold"));
        Case("D-03", "DI_Text_Title_4.0mm_red (vai trò) khớp", SpecRules.RxText.IsMatch("DI_Text_Title_4.0mm_red"));
        Case("D-04", "DI_Text_2.5_black KHÔNG khớp (thiếu mm)", !SpecRules.RxText.IsMatch("DI_Text_2.5_black"));
        Case("D-05", "DI_Dimension_Blue_2.5mm khớp", SpecRules.RxDim.IsMatch("DI_Dimension_Blue_2.5mm"));
        Case("D-06", "DI_Dim_4.0 KHÔNG khớp", !SpecRules.RxDim.IsMatch("DI_Dim_4.0"));
        Case("D-07", "DI_VT_PIPE_CW · DI_VT_META_DUCT_FIREPROOF khớp", SpecRules.RxFilter.IsMatch("DI_VT_PIPE_CW") && SpecRules.RxFilter.IsMatch("DI_VT_META_DUCT_FIREPROOF"));
        Case("D-08", "DI_VT_pipe_cw KHÔNG khớp (chữ thường)", !SpecRules.RxFilter.IsMatch("DI_VT_pipe_cw"));
        Case("D-09", "LEVEL_01 · LEVEL_25_A · LEVEL_B01 · LEVEL_RF khớp", new[] { "LEVEL_01", "LEVEL_25_A", "LEVEL_B01", "LEVEL_RF" }.All(SpecRules.RxLevel.IsMatch));
        Case("D-10", "'Level 1' · 'L02' KHÔNG khớp", !SpecRules.RxLevel.IsMatch("Level 1") && !SpecRules.RxLevel.IsMatch("L02"));
        {
            var r = SpecRules.AuditNames("Kiểu chữ", new[] { "DI_Text_2.5mm_black", "OLD_Text", "DI_Text bad", "DI_Text_x" }, SpecRules.RxText);
            Case("D-11", "AuditNames: 1 chưa DI_ (tiền tố cũ) · 1 ký tự · 2 sai mẫu · tổng lỗi 4",
                r.Total == 4 && r.NoPrefix.Count == 1 && r.OldPrefix.Count == 1 && r.BadChars.Count == 1 && r.BadPattern.Count == 2 && r.Errors == 4,
                r.Total + "/" + r.NoPrefix.Count + "/" + r.OldPrefix.Count + "/" + r.BadChars.Count + "/" + r.BadPattern.Count);
        }
        {
            var r = SpecRules.AuditLevels(new[] { "LEVEL_01", "Level 2", "LEVEL_03" });
            Case("D-12", "AuditLevels: 1 chữ thường · 1 dấu cách · 1 sai mẫu · 2 kiểu viết", r.Lowercase.Count == 1 && r.WithSpace.Count == 1 && r.BadPattern.Count == 1 && r.Styles.Count == 2,
                r.Lowercase.Count + "/" + r.WithSpace.Count + "/" + r.BadPattern.Count + "/" + r.Styles.Count);
        }
        Case("D-13", "vật liệu hệ = DI_MAT_{tên hệ}", SpecRules.ExpectedMaterialName("M-Supply Air") == "DI_MAT_M-Supply Air");
        Case("D-14", "HexOf(0,127,255) = #007FFF (đổi RGB sang HEX hoa, 2 chữ số mỗi kênh)", SpecRules.HexOf(0, 127, 255) == "#007FFF");

        Console.WriteLine();
        Console.WriteLine("KẾT QUẢ: " + _pass + "/" + (_pass + _fail) + " ca đạt" + (_fail > 0 ? " · " + _fail + " HỎNG" : ""));
        return _fail == 0 ? 0 : 1;
    }
}
