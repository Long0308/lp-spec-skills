using System;
using System.Collections.Generic;
using System.Linq;
using System.Text.RegularExpressions;

namespace LPOpenBIM.CombineCad.SpecTemplate
{
    // ═══════════════════════════════════════════════════════════════════════════════════════
    //  SpecRules — LUẬT THUẦN của module 06.Spec-template.
    //
    //  Tệp này KHÔNG tham chiếu Revit API lẫn Newtonsoft: chỉ chuỗi, số, regex. Nhờ vậy
    //  selftest\run_selftest.ps1 biên dịch riêng nó thành exe và chạy không cần Revit.
    //
    //  Nguồn của từng luật ghi ngay cạnh luật:
    //    · Guide_05  = trang hướng dẫn DI_GUIDE_05 (Project Browser và tham số) nằm trong template
    //    · Guide_02  = trang hướng dẫn DI_GUIDE_02 (đặt tên và quản lý tệp) nằm trong template
    //    · Guide_03  = trang hướng dẫn DI_GUIDE_03 (bảng màu hệ thống) nằm trong template
    //    · audit_browser_tree.cs / audit_di_naming.cs = script cũ của skill revit-browser-tree-audit
    //  Nội dung các trang hướng dẫn KHÔNG kèm trong kho công khai; đọc chúng trong template bằng op guides / guide_text.
    //  Đổi chuẩn = sửa các bảng ở đầu lớp; thân luật không rải giá trị chuẩn.
    // ═══════════════════════════════════════════════════════════════════════════════════════

    public enum ViewKind { Plan, ThreeD, Section, Drafting, Other }

    /// <summary>Những gì luật cần biết về một view — API đọc từ Revit rồi đổ vào đây.</summary>
    public sealed class ViewFacts
    {
        public long Id;
        public string Name = "";
        public ViewKind Kind;
        /// <summary>Tên view template đang gắn; null = không gắn.</summary>
        public string TemplateName;
        /// <summary>Tên Level của mặt bằng (GenLevel); null = không có.</summary>
        public string LevelName;
        /// <summary>Giá trị hiện tại; null = view KHÔNG có tham số đó; "" = có nhưng trống.</summary>
        public string Stage, Type, Category, Level;
    }

    public sealed class ViewTarget
    {
        public string Stage, Type, Category, Level;
        public readonly List<string> Reasons = new List<string>();
        /// <summary>Tham số không suy được từ luật (cần người chốt) — rebuild bỏ qua, không đoán.</summary>
        public readonly List<string> Unresolved = new List<string>();
    }

    public sealed class Finding
    {
        public string Rule;       // L1 … L10
        public string Title;      // câu của script cũ, giữ nguyên chữ
        public long ViewId;
        public string View;
        public string Parameter;
        public string Current;
        public string Expected;
    }

    public sealed class NameGroupResult
    {
        public string Group;
        public int Total;
        public List<string> NoPrefix = new List<string>();
        public List<string> OldPrefix = new List<string>();
        public List<string> BadChars = new List<string>();
        public List<string> BadPattern = new List<string>();
        public int Errors { get { return NoPrefix.Count + BadChars.Count + BadPattern.Count; } }
    }

    public sealed class LevelAuditResult
    {
        public int Total;
        public List<string> Lowercase = new List<string>();
        public List<string> WithSpace = new List<string>();
        public List<string> BadPattern = new List<string>();
        /// <summary>Kiểu viết đang dùng: số thay bằng # → đếm. Nhìn một dòng là thấy không đồng nhất.</summary>
        public List<KeyValuePair<string, int>> Styles = new List<KeyValuePair<string, int>>();
    }

    public static class SpecRules
    {
        // ── Tham số cây Browser (Guide_05: template GIỮ tên TYPE / VIEW_CATEGORY) ──
        public const string ParamStage = "DI_VIEW_STAGE";
        public const string ParamType = "TYPE";
        public const string ParamCategory = "VIEW_CATEGORY";
        public const string ParamLevel = "DI_VIEW_LEVEL";
        public static readonly string[] TreeParameters = { ParamStage, ParamType, ParamCategory, ParamLevel };

        // ── Cấp 1 (Guide_05) ──
        public const string StageDrafting = "I.DRAFTING_VIEW";
        public const string StageWorking = "II.WORKING";
        public const string StageExport = "III.EXPORT";
        public static readonly string[] Stages = { StageDrafting, StageWorking, StageExport };
        public const string ExSuffix = "_EX";

        // ── Cấp 2 (Guide_05; audit_browser_tree.cs TYPES) ──
        public const string TypeDrafting = "00_0_DRAFTING VIEW";
        public const string TypeCoordination = "00_C_COORDINATION";
        public const string TypeMechanical = "01_M_MECHANICAL";
        public const string TypeElectrical = "02_E_ELECTRICAL";
        public const string TypePlumbing = "03_P_PLUMBING";
        public const string TypeFire = "04_F_FIRE PROTECTION";
        public const string Type3D = "05_3D VIEW";
        public const string TypeSection = "06_SECTION";
        public static readonly string[] Types =
        {
            TypeDrafting, TypeCoordination, TypeMechanical, TypeElectrical, TypePlumbing, TypeFire, Type3D, TypeSection
        };
        /// <summary>TYPE của mặt bằng theo bộ môn (Guide_05 "mặt bằng → TYPE nhóm M-E-P-F").</summary>
        public static readonly string[] PlanTypes = { TypeCoordination, TypeMechanical, TypeElectrical, TypePlumbing, TypeFire };

        // ── Cấp 3 — TÊN HỆ VIẾT HOA (Guide_05) ──
        public const string CategoryGuide = "00_GUIDE";
        public const string CategoryCatalog = "01_FAMILY CATALOG";
        public const string CategoryCoordination = "COORDINATION";
        public const string CategoryHvac = "HVAC";
        public const string CategoryChiller = "CHILLER";
        public const string CategoryPower = "POWER";
        public const string CategoryDrainage = "DRAINAGE";
        public const string CategoryWaterSupply = "WATER SUPPLY";
        public const string CategoryFire = "FIRE PROTECTION";
        public static readonly string[] KnownCategories =
        {
            CategoryCoordination, CategoryHvac, CategoryChiller, CategoryPower, CategoryDrainage, CategoryWaterSupply,
            CategoryFire, CategoryGuide, CategoryCatalog
        };

        // ── Cấp 4 (Guide_05; audit_browser_tree.cs L10) ──
        public const string LevelGuide = "DATA GOVERNANCE";
        public const string LevelNone = "NO_LEVEL";

        // ── Tiền tố tên drafting view (Guide_05: 00_0_DRAFTING VIEW → 00_GUIDE · 01_FAMILY CATALOG) ──
        public const string GuideViewPrefix = "DI_GUIDE_";
        public const string CatalogViewPrefix = "DI_CATALOG_";

        /// <summary>
        /// Tiền tố view template → TYPE bộ môn, dùng cho L8 — CHÉP NGUYÊN bảng TPL_PREFIX của
        /// audit_browser_tree.cs (chỉ áp cho mặt bằng). Không thêm dòng để L8 không chặt hơn script cũ.
        /// </summary>
        public static readonly string[][] DisciplinePrefixes =
        {
            new[] { "DI_M_", TypeMechanical }, new[] { "DI_ELC_", TypeElectrical }, new[] { "DI_E_", TypeElectrical },
            new[] { "DI_P_", TypePlumbing }, new[] { "DI_F_", TypeFire }
        };

        private sealed class TemplateRule
        {
            public readonly string Prefix, Type, Category;
            public TemplateRule(string prefix, string type, string category) { Prefix = prefix; Type = type; Category = category; }
        }

        /// <summary>
        /// View template → (TYPE, VIEW_CATEGORY) cho browser_rebuild. Nguồn: Guide_05 mục D, bảng
        /// "TYPE (cấp 1) · VIEW_CATEGORY (cấp 3) · Lấy từ View Template".
        /// Thứ tự: tiền tố dài, cụ thể trước; tiền tố ngắn, chung sau. Category = null ⇒ trang không
        /// ghi rõ nhánh (vd DI_M_CD · DI_M_GAS nằm trong dòng "HVAC · CHILLER") ⇒ chỉ suy TYPE.
        /// </summary>
        private static readonly TemplateRule[] TemplateRules =
        {
            new TemplateRule("DI_M_DUCT_", TypeMechanical, CategoryHvac),
            new TemplateRule("DI_M_PIPE_CHILLER", TypeMechanical, CategoryChiller),
            new TemplateRule("DI_M_CD", TypeMechanical, null),                            // nhánh không ghi rõ
            new TemplateRule("DI_M_GAS", TypeMechanical, null),                           // nhánh không ghi rõ
            new TemplateRule("DI_M_", TypeMechanical, null),
            new TemplateRule("DI_ELC_", TypeElectrical, CategoryPower),
            new TemplateRule("DI_E_BUSWAY", TypeElectrical, CategoryPower),
            new TemplateRule("DI_E_", TypeElectrical, CategoryPower),                     // audit TPL_PREFIX; POWER là nhánh duy nhất của 02_E trong Guide_05
            new TemplateRule("DI_P_PIPE_DRAINAGE", TypePlumbing, CategoryDrainage),
            new TemplateRule("DI_P_PIPE_RAIN_WATER", TypePlumbing, CategoryDrainage),     // "DRAINAGE / RAIN_WATER"
            new TemplateRule("DI_P_PIPE_WATER_SUPPLY", TypePlumbing, CategoryWaterSupply),
            new TemplateRule("DI_P_", TypePlumbing, null),
            new TemplateRule("DI_F_PIPE_COORD", TypeFire, CategoryFire),
            new TemplateRule("DI_F_", TypeFire, CategoryFire),                            // FIRE PROTECTION là nhánh duy nhất của 04_F
            new TemplateRule("DI_COORD", TypeCoordination, CategoryCoordination),
            new TemplateRule("DI_SLEEVE", TypeCoordination, CategoryCoordination),
            new TemplateRule("DI_WORKING", TypeCoordination, CategoryCoordination),
            new TemplateRule("DI_SECTION", TypeSection, CategoryCoordination),
        };

        private const string Suffix3D = "_3D";

        private static TemplateRule MatchTemplate(string templateName)
        {
            if (string.IsNullOrEmpty(templateName)) return null;
            foreach (var r in TemplateRules)
                if (templateName.StartsWith(r.Prefix, StringComparison.Ordinal)) return r;
            return null;
        }

        private static bool IsEx(string name)
        {
            return !string.IsNullOrEmpty(name) && name.EndsWith(ExSuffix, StringComparison.Ordinal) && name.Length > ExSuffix.Length;
        }

        private static string BaseName(string exName) { return exName.Substring(0, exName.Length - ExSuffix.Length); }

        // ── Giá trị đích cho 4 tham số cây của MỘT view ────────────────────────────────────

        public static ViewTarget ComputeTarget(ViewFacts f)
        {
            var t = new ViewTarget();
            string cur(string v) { return v ?? ""; }

            // Cấp 1 — Guide_05: I = drafting · III = bản sao của II có đuôi _EX · còn lại = II.
            if (f.Kind == ViewKind.Drafting) { t.Stage = StageDrafting; t.Reasons.Add("stage: drafting view ⇒ " + StageDrafting); }
            else if (IsEx(f.Name)) { t.Stage = StageExport; t.Reasons.Add("stage: tên có đuôi " + ExSuffix + " ⇒ " + StageExport); }
            else { t.Stage = StageWorking; t.Reasons.Add("stage: view mô hình không đuôi " + ExSuffix + " ⇒ " + StageWorking); }

            // Cấp 2 — Guide_05: 3D → 05_3D VIEW · section → 06_SECTION · mặt bằng → nhóm bộ môn theo VT.
            var rule = MatchTemplate(f.TemplateName);
            switch (f.Kind)
            {
                case ViewKind.Drafting: t.Type = TypeDrafting; t.Reasons.Add("type: drafting ⇒ " + TypeDrafting); break;
                case ViewKind.ThreeD: t.Type = Type3D; t.Reasons.Add("type: view 3D ⇒ " + Type3D); break;
                case ViewKind.Section: t.Type = TypeSection; t.Reasons.Add("type: mặt cắt ⇒ " + TypeSection); break;
                case ViewKind.Plan:
                    if (rule != null && rule.Type != TypeSection)
                    {
                        t.Type = rule.Type; t.Reasons.Add("type: VT '" + f.TemplateName + "' ⇒ " + rule.Type);
                    }
                    else if (PlanTypes.Contains(cur(f.Type)))
                    {
                        t.Type = f.Type; t.Reasons.Add("type: giữ giá trị hiện tại (không suy được từ VT)");
                    }
                    else { t.Unresolved.Add(ParamType); t.Reasons.Add("type: mặt bằng không VT bộ môn và giá trị hiện tại ngoài nhóm M-E-P-F ⇒ cần người chốt"); }
                    break;
                default: t.Unresolved.Add(ParamType); break;
            }

            // Cấp 3 — TÊN HỆ VIẾT HOA theo VT (Guide_05); drafting theo tên.
            string cat = null, catWhy = null;
            if (f.Kind == ViewKind.Drafting)
            {
                if (f.Name.StartsWith(GuideViewPrefix, StringComparison.Ordinal)) { cat = CategoryGuide; catWhy = "tên " + GuideViewPrefix + "* ⇒ " + CategoryGuide; }
                else if (f.Name.StartsWith(CatalogViewPrefix, StringComparison.Ordinal)) { cat = CategoryCatalog; catWhy = "tên " + CatalogViewPrefix + "* ⇒ " + CategoryCatalog; }
            }
            else if (f.Kind == ViewKind.ThreeD)
            {
                // Guide_05: "mọi VT *_3D (giữ tên hệ ở cấp 2)" ⇒ bỏ đuôi _3D rồi tra như mặt bằng.
                string tn = f.TemplateName ?? "";
                string baseTn = tn.EndsWith(Suffix3D, StringComparison.Ordinal) ? tn.Substring(0, tn.Length - Suffix3D.Length) : tn;
                var r3 = MatchTemplate(baseTn);
                if (r3 != null && r3.Category != null) { cat = r3.Category; catWhy = "VT '" + tn + "' ⇒ " + r3.Category; }
            }
            else if (rule != null && rule.Category != null) { cat = rule.Category; catWhy = "VT '" + f.TemplateName + "' ⇒ " + rule.Category; }

            if (cat != null) { t.Category = cat; t.Reasons.Add("category: " + catWhy); }
            else if (!string.IsNullOrEmpty(f.Category)) { t.Category = f.Category; t.Reasons.Add("category: giữ giá trị hiện tại (không suy được từ VT/tên)"); }
            else { t.Unresolved.Add(ParamCategory); t.Reasons.Add("category: trống và không suy được ⇒ cần người chốt"); }

            // Cấp 4 — Guide_05 + audit L10: mặt bằng = tên Level · 00_GUIDE = DATA GOVERNANCE · còn lại NO_LEVEL.
            if (f.Kind == ViewKind.Plan && !string.IsNullOrEmpty(f.LevelName)) { t.Level = f.LevelName; t.Reasons.Add("level: mặt bằng ⇒ tên Level đang gắn"); }
            else if (t.Category == CategoryGuide) { t.Level = LevelGuide; t.Reasons.Add("level: trang hướng dẫn ⇒ " + LevelGuide); }
            else { t.Level = LevelNone; t.Reasons.Add("level: view không level ⇒ " + LevelNone); }
            return t;
        }

        /// <summary>
        /// Khoá ghép cặp _EX: TÊN + LOẠI VIEW. Bản III là "bản sao view của II" (Guide_05) nên cùng loại;
        /// khoá thêm loại để một view 3D trùng tên không bị nhận nhầm làm bản gốc của mặt bằng.
        /// </summary>
        private static string PairKey(ViewKind kind, string name) { return kind + "\u0001" + name; }

        private static Dictionary<string, List<ViewFacts>> IndexByKey(IList<ViewFacts> views)
        {
            var d = new Dictionary<string, List<ViewFacts>>(StringComparer.Ordinal);
            foreach (var v in views)
            {
                List<ViewFacts> l; string k = PairKey(v.Kind, v.Name);
                if (!d.TryGetValue(k, out l)) d[k] = l = new List<ViewFacts>();
                l.Add(v);
            }
            return d;
        }

        private static List<ViewFacts> Lookup(Dictionary<string, List<ViewFacts>> index, ViewKind kind, string name)
        {
            List<ViewFacts> l;
            return index.TryGetValue(PairKey(kind, name), out l) ? l : new List<ViewFacts>();
        }

        /// <summary>
        /// Tính đích cho cả tập view, rồi áp L6: bản _EX (III.EXPORT) lấy TYPE / VIEW_CATEGORY của bản gốc
        /// CÙNG TÊN VÀ CÙNG LOẠI VIEW. Nhiều ứng viên bản gốc ⇒ không ghi hai tham số đó (unresolved).
        /// </summary>
        public static Dictionary<long, ViewTarget> ComputeTargets(IList<ViewFacts> views)
        {
            var index = IndexByKey(views);
            var res = new Dictionary<long, ViewTarget>();
            foreach (var v in views) res[v.Id] = ComputeTarget(v);
            foreach (var v in views)
            {
                if (!IsEx(v.Name)) continue;
                var cands = Lookup(index, v.Kind, BaseName(v.Name));
                if (cands.Count == 0) continue;
                var te = res[v.Id];
                if (cands.Count > 1)
                {
                    te.Type = null; te.Category = null;
                    if (!te.Unresolved.Contains(ParamType)) te.Unresolved.Add(ParamType);
                    if (!te.Unresolved.Contains(ParamCategory)) te.Unresolved.Add(ParamCategory);
                    te.Reasons.Add("type/category: " + cands.Count + " ứng viên bản gốc cùng tên và loại view ⇒ không ghi, cần người chốt");
                    continue;
                }
                var g = cands[0]; var tg = res[g.Id];
                if (tg.Type != null && te.Type != tg.Type) { te.Type = tg.Type; te.Unresolved.Remove(ParamType); te.Reasons.Add("type: L6 theo bản gốc '" + g.Name + "'"); }
                if (tg.Category != null && te.Category != tg.Category) { te.Category = tg.Category; te.Unresolved.Remove(ParamCategory); te.Reasons.Add("category: L6 theo bản gốc '" + g.Name + "'"); }
            }
            return res;
        }

        // ── Luật cây Browser L1–L8, L10 — chép logic audit_browser_tree.cs (L9 cần Revit, ở API) ──

        private static readonly Regex RxViewName = new Regex(@"^[A-Za-z0-9_\-]+$", RegexOptions.Compiled);

        public static List<Finding> AuditTree(IList<ViewFacts> views)
        {
            var found = new List<Finding>();
            Action<string, string, ViewFacts, string, string, string> add = (rule, title, v, param, cur, exp) =>
                found.Add(new Finding { Rule = rule, Title = title, ViewId = v.Id, View = v.Name, Parameter = param, Current = cur, Expected = exp });
            var index = IndexByKey(views);   // cặp _EX ghép theo (tên, loại view)

            foreach (var v in views)
            {
                string st = v.Stage ?? "", ty = v.Type ?? "", ca = v.Category ?? "";
                if (st == "") add("L1", "L1 trống " + ParamStage, v, ParamStage, st, string.Join(" | ", Stages));
                else if (!Stages.Contains(st)) add("L1", "L1 " + ParamStage + " ngoài chuẩn", v, ParamStage, st, string.Join(" | ", Stages));
                if (ty == "") add("L2", "L2 trống " + ParamType, v, ParamType, ty, string.Join(" | ", Types));
                else if (!Types.Contains(ty)) add("L2", "L2 " + ParamType + " ngoài chuẩn", v, ParamType, ty, string.Join(" | ", Types));
                if (ca == "") add("L3", "L3 trống " + ParamCategory, v, ParamCategory, ca, "TÊN HỆ VIẾT HOA");
                // L4: tầng I ⇔ TYPE drafting
                if (st == StageDrafting && ty != TypeDrafting) add("L4", "L4 I.DRAFTING_VIEW nhưng TYPE khác", v, ParamType, ty, TypeDrafting);
                if (st != StageDrafting && st != "" && ty == TypeDrafting) add("L4", "L4 TYPE drafting nằm ngoài I", v, ParamStage, st, StageDrafting);
                // L5: TYPE ⇔ loại view
                if (ty == Type3D && v.Kind != ViewKind.ThreeD) add("L5", "L5 TYPE 05_3D VIEW nhưng không phải 3D", v, ParamType, ty, "(view " + v.Kind + ")");
                if (ty == TypeSection && v.Kind != ViewKind.Section) add("L5", "L5 TYPE 06_SECTION nhưng không phải mặt cắt", v, ParamType, ty, "(view " + v.Kind + ")");
                if (v.Kind == ViewKind.ThreeD && ty != "" && ty != Type3D) add("L5", "L5 view 3D nằm ngoài 05_3D VIEW", v, ParamType, ty, Type3D);
                if (v.Kind == ViewKind.Section && ty != "" && ty != TypeSection) add("L5", "L5 mặt cắt nằm ngoài 06_SECTION", v, ParamType, ty, TypeSection);
                // L6: cặp II.WORKING ⇄ III.EXPORT
                if (st == StageWorking)
                {
                    var exs = Lookup(index, v.Kind, v.Name + ExSuffix);
                    if (exs.Count == 0) add("L6", "L6 II.WORKING thiếu bản " + ExSuffix, v, null, null, v.Name + ExSuffix);   // bản _EX phải CÙNG loại view
                    else if (exs.Count > 1) add("L6", "L6 nhiều bản " + ExSuffix + " cùng tên và loại view", v, null, exs.Count.ToString(), "1");
                    else
                    {
                        var ex = exs[0];
                        if ((ex.Stage ?? "") != StageExport) add("L6", "L6 bản " + ExSuffix + " không nằm ở III.EXPORT", ex, ParamStage, ex.Stage ?? "", StageExport);
                        if ((ex.Type ?? "") != ty || (ex.Category ?? "") != ca)
                            add("L6", "L6 bản " + ExSuffix + " lệch TYPE/VIEW_CATEGORY với bản gốc", ex, ParamType + "/" + ParamCategory,
                                (ex.Type ?? "") + " / " + (ex.Category ?? ""), ty + " / " + ca);
                    }
                }
                if (st == StageExport)
                {
                    if (!IsEx(v.Name)) add("L6", "L6 III.EXPORT nhưng tên không có đuôi " + ExSuffix, v, null, v.Name, v.Name + ExSuffix);
                    else
                    {
                        var gs = Lookup(index, v.Kind, BaseName(v.Name));
                        if (gs.Count == 0) add("L6", "L6 bản " + ExSuffix + " mồ côi (không còn bản gốc)", v, null, null, BaseName(v.Name));
                        else if (gs.Count > 1) add("L6", "L6 nhiều bản gốc cùng tên và loại view", v, null, gs.Count.ToString(), "1");
                        else if ((gs[0].Stage ?? "") != StageWorking) add("L6", "L6 bản gốc của " + ExSuffix + " không nằm ở II.WORKING", v, ParamStage, gs[0].Stage ?? "", StageWorking);
                    }
                }
                // L7: ký tự tên theo Hướng dẫn BIM của Bộ Xây dựng mục 3.3.4a (Guide_02)
                if (!RxViewName.IsMatch(v.Name))
                    add("L7", "L7 tên có ký tự ngoài a-z A-Z 0-9 - _", v, null,
                        "'" + new string(v.Name.Where(c => !(char.IsLetterOrDigit(c) && c < 128) && c != '_' && c != '-').Distinct().ToArray()) + "'", "a-z A-Z 0-9 - _");
                // L8: mặt bằng — bộ môn theo view template
                if (v.Kind == ViewKind.Plan && !string.IsNullOrEmpty(v.TemplateName) && ty != "" && ty != TypeCoordination && ty != TypeDrafting)
                {
                    var m = DisciplinePrefixes.FirstOrDefault(a => v.TemplateName.StartsWith(a[0], StringComparison.Ordinal));
                    if (m != null && m[1] != ty) add("L8", "L8 mặt bằng sai nhánh bộ môn so với view template", v, ParamType, ty, m[1] + " (template " + v.TemplateName + ")");
                }
                // L10: DI_VIEW_LEVEL — chỉ khi view có tham số
                if (v.Level != null)
                {
                    bool plan = v.Kind == ViewKind.Plan && !string.IsNullOrEmpty(v.LevelName);
                    if (v.Level == "") add("L10", "L10 trống " + ParamLevel, v, ParamLevel, "", plan ? v.LevelName : (ca == CategoryGuide ? LevelGuide : LevelNone));
                    else if (plan && v.Level != v.LevelName) add("L10", "L10 DI_VIEW_LEVEL lệch tên Level đang gắn", v, ParamLevel, v.Level, v.LevelName);
                    else if (!plan && ca == CategoryGuide && v.Level != LevelGuide) add("L10", "L10 trang hướng dẫn nhưng DI_VIEW_LEVEL khác DATA GOVERNANCE", v, ParamLevel, v.Level, LevelGuide);
                    else if (!plan && ca != CategoryGuide && v.Level != LevelNone) add("L10", "L10 view không có level nhưng DI_VIEW_LEVEL khác NO_LEVEL", v, ParamLevel, v.Level, LevelNone);
                }
            }
            return found;
        }

        // ── Quy cách tên DI_ — chép audit_di_naming.cs (Guide_02 mục 6 · Guide_04 · Guide_07 · Hướng dẫn BIM của Bộ Xây dựng 3.3.4) ──

        public const string Prefix = "DI_";
        public static readonly string[] OldPrefixes = { "OLD_", "OLD-", "LPO_" }   /* tiền tố cũ trước khi chuyển sang DI_ — đổi theo đơn vị của bạn */;
        /// <summary>Hướng dẫn BIM của Bộ Xây dựng 3.3.4a: a-z A-Z 0-9 - _ ; '.' được nới cho cỡ chữ (2.5mm) và đuôi độ co (_w0.7).</summary>
        public static readonly Regex RxChar = new Regex(@"^[A-Za-z0-9_\-\.]+$", RegexOptions.Compiled);
        /// <summary>Guide_02: DI_Text_{cỡ}mm_{màu}[_bold] (+ vai trò tuỳ chọn, + _w0.x theo script cũ).</summary>
        public static readonly Regex RxText = new Regex(@"^DI_Text_(?:[A-Za-z][A-Za-z0-9]*_)?\d+\.\d+mm_[A-Za-z0-9]+(?:_bold)?(?:_w0\.\d+)?$", RegexOptions.Compiled);
        /// <summary>Guide_02: DI_Dimension_{Màu}_{cỡ}mm.</summary>
        public static readonly Regex RxDim = new Regex(@"^DI_Dimension_[A-Za-z]+_\d+(?:\.\d+)?mm$", RegexOptions.Compiled);
        /// <summary>Guide_02: {CTY}_VT_{PIPE|DUCT|CABLETRAY|META}_{ABB}.</summary>
        public static readonly Regex RxFilter = new Regex(@"^DI_VT_[A-Z0-9]+(?:_[A-Z0-9&\-]+)*$", RegexOptions.Compiled);
        /// <summary>Guide_05: LEVEL_{2 số}[_HẬU TỐ], in hoa, không dấu cách (cho phép DI_CATALOG_nn).</summary>
        public static readonly Regex RxLevel = new Regex(@"^(?:LEVEL_(?:\d{2}|B\d{2}|GF|RF|MZ\d{0,2})|DI_CATALOG_\d{2})(?:_[A-Z0-9]+)*$", RegexOptions.Compiled);

        public static NameGroupResult AuditNames(string group, IEnumerable<string> names, Regex pattern)
        {
            var list = (names ?? Enumerable.Empty<string>()).Where(n => n != null).ToList();
            var r = new NameGroupResult { Group = group, Total = list.Count };
            r.NoPrefix = list.Where(n => !n.StartsWith(Prefix, StringComparison.Ordinal)).ToList();
            r.OldPrefix = list.Where(n => OldPrefixes.Any(o => n.StartsWith(o, StringComparison.Ordinal))).ToList();
            r.BadChars = list.Where(n => !RxChar.IsMatch(n)).ToList();
            r.BadPattern = pattern == null ? new List<string>() : list.Where(n => n.StartsWith(Prefix, StringComparison.Ordinal) && !pattern.IsMatch(n)).ToList();
            return r;
        }

        public static LevelAuditResult AuditLevels(IEnumerable<string> levelNames)
        {
            var lvs = (levelNames ?? Enumerable.Empty<string>()).Where(n => n != null).ToList();
            var r = new LevelAuditResult { Total = lvs.Count };
            r.Lowercase = lvs.Where(n => n != n.ToUpperInvariant()).ToList();
            r.WithSpace = lvs.Where(n => n.Contains(" ")).ToList();
            r.BadPattern = lvs.Where(n => !RxLevel.IsMatch(n)).ToList();
            r.Styles = lvs.GroupBy(n => Regex.Replace(n, @"\d+", "#")).OrderByDescending(g => g.Count()).ThenBy(g => g.Key, StringComparer.Ordinal)
                          .Select(g => new KeyValuePair<string, int>(g.Key, g.Count())).ToList();
            return r;
        }

        // ── Tên tệp — khối <TEN_TEP> của audit_di_naming.cs (Guide_02 mục 1 + 3 + 6B) ──

        private static readonly Regex RxFileChars = new Regex(@"^[A-Za-z0-9_\-]+$", RegexOptions.Compiled);
        private static readonly Regex RxTemplateFile = new Regex(@"^[A-Z]{2}-TPL-[A-Z]{3}-RVT\d{4}-R\d{2}$", RegexOptions.Compiled);
        public static readonly string[] FileFields = { "PROJECT", "ORIGINATOR", "VOLUME", "LEVEL", "TYPE", "ROLE", "NUMBER" };
        public static readonly string[] FileFieldPatterns =
        {
            @"^[A-Z0-9]{3,}$",                         // mã dự án + gói thầu, VD PRJA01 (Guide_02)
            @"^[A-Z]{2}$",                             // công ty 2 chữ: DI · XX (Guide_02)
            @"^[A-Z0-9]{2,3}$",                        // khu: T01 · T02 · ZZ (Guide_02)
            @"^(?:[LB]\d{2}|GRF|RF|ZZ|MZ\d{0,2})$",    // tầng: L25 · B01 · GRF · RF · ZZ (Guide_02)
            @"^M3$",                                   // tệp mô hình = M3 (Guide_02)
            @"^(?:ARC|STR|MEP|CIV)$",                  // bộ môn (Guide_02)
            @"^\d{3}$"                                 // STT 3 số (Guide_02)
        };

        /// <summary>Lỗi của một tên tệp (không đuôi). Rỗng = đúng. Chép nguyên logic kiemTenTep.</summary>
        public static List<string> CheckFileName(string name, string ext)
        {
            var errors = new List<string>();
            name = name ?? ""; ext = (ext ?? "").ToLowerInvariant();
            if (!RxFileChars.IsMatch(name))
                errors.Add("ký tự ngoài A-Z 0-9 - _: [" + new string(name.Where(c => !RxFileChars.IsMatch(c.ToString())).Distinct().ToArray()).Replace(" ", "dấu cách") + "]");
            if (name != name.ToUpperInvariant()) errors.Add("có chữ thường — mã định danh viết HOA");
            var f = name.Split('-');
            if (ext == ".rte" || (f.Length > 1 && f[1] == "TPL"))
            {
                if (!RxTemplateFile.IsMatch(name)) errors.Add("template phải theo CO-TPL-RO-RVT{năm}-R{xx}, VD DI-TPL-MEP-RVT2022-R00");
                return errors;
            }
            if (f.Length != 7)
            {
                errors.Add("cần 7 trường nối bằng '-' (PROJECT-ORIGINATOR-VOLUME-LEVEL-TYPE-ROLE-NUMBER), đang có " + f.Length
                           + (name.ToUpperInvariant().Contains("TPL") ? " — tên có TPL: nếu là template thì theo CO-TPL-RO-RVT{năm}-R{xx}" : ""));
                return errors;
            }
            for (int i = 0; i < 7; i++)
                if (!Regex.IsMatch(f[i], FileFieldPatterns[i]))
                    errors.Add(FileFields[i] + " = '" + f[i] + "' sai mẫu " + FileFieldPatterns[i]
                               + (i == 6 && Regex.IsMatch(f[i], @"^\d{3}_R\d{2}$") ? " — hậu tố _Rxx chỉ dùng khi GỬI NGOÀI CDE, tệp trong CDE bỏ đi" : ""));
            return errors;
        }

        // ── Hệ thống — Guide_03: màu hệ = màu filter = màu legend = màu vật liệu; vật liệu DI_MAT_{tên hệ} ──

        public const string MaterialPrefix = "DI_MAT_";
        public static string ExpectedMaterialName(string systemTypeName) { return MaterialPrefix + (systemTypeName ?? ""); }

        public static string HexOf(int r, int g, int b) { return "#" + r.ToString("X2") + g.ToString("X2") + b.ToString("X2"); }
    }
}
