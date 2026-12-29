using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Linq;
using Autodesk.Revit.DB;
using Autodesk.Revit.UI;
using Newtonsoft.Json;
using Newtonsoft.Json.Linq;
using View = Autodesk.Revit.DB.View;

namespace LPOpenBIM.CombineCad.SpecTemplate
{
    // ═══════════════════════════════════════════════════════════════════════════════════════
    //  SpecTemplateApi — LÕI KHÔNG CỬA SỔ của module 06.Spec-template.
    //
    //  Cùng hợp đồng với SelectionApi (module 01) để client Rust / REST / MCP dùng chung một khuôn:
    //      string Catalog()                                         → danh sách thao tác + JSON Schema
    //      bool   IsWrite(string op)                                → thao tác có sửa mô hình không
    //      string Invoke(UIApplication, string op, string argsJson) → JSON kết quả
    //
    //  Phụ thuộc: chỉ Revit API + Newtonsoft (KHÔNG Selection.dll). Luật thuần nằm ở SpecRules.cs.
    //
    //  Luật:
    //   · PHẢI gọi trên luồng Revit (ExternalEvent / IExternalCommand). Không tự marshal.
    //   · Tham số lạ (gõ sai tên) ⇒ bad_argument nêu tên, không âm thầm bỏ qua.
    //   · Thao tác GHI: bắt buộc expect_document; nhận expect_path / expect_view_id; tài liệu workshared
    //     bị từ chối trừ khi allow_workshared=true (khi đó view người khác giữ bị bỏ qua, đếm owned_by_others).
    //   · Mọi sửa đổi trong MỘT Transaction có IFailuresPreprocessor (không hộp thoại); Parameter.Set trả
    //     false hoặc ném ⇒ lỗi ⇒ ROLLBACK CẢ LÔ, ok=false. Không commit giao dịch rỗng.
    //   · Tham số bị view template khoá (IsReadOnly) ⇒ bỏ qua và đếm skipped_locked (cả dry_run).
    //   · `limit` của browser_rebuild là trần SỐ VIEW được ghi; vượt ⇒ từ chối, không ghi gì.
    //   · Không đoán giá trị: luật không suy được ⇒ unresolved, để người chốt.
    //   · Cổng license: CHƯA quyết. Chỗ cắm: EnsureLicense() — hiện cho qua.
    //   · Đơn vị: mm. ElementId: số nguyên.
    // ═══════════════════════════════════════════════════════════════════════════════════════
    public static class SpecTemplateApi
    {
        public const string ApiVersion = "0.2.0";
        /// <summary>Số module trong bộ /lp-revit-combine-cad. Số đã cấp không đổi.</summary>
        public const string ModuleId = "06";
        public const string ModuleName = "spec_template";
        private const int DefaultRowLimit = 500;
        private const int DefaultViewLimit = 500;
        /// <summary>Trần cứng số view một lượt ghi được chạm tới — vượt thì từ chối dù limit có nâng.</summary>
        private const int MaxViewsPerRun = 2000;
        private const double FeetToMm = 304.8;

        private sealed class ApiError : Exception
        {
            public string Code { get; }
            public ApiError(string code, string message) : base(message) { Code = code; }
        }

        private sealed class Ctx
        {
            public UIApplication UiApp;
            public UIDocument UiDoc;
            public Document Doc;
            public View View;
            public JObject Args;
            public bool AllowWorkshared;
            public List<string> Messages = new List<string>();
        }

        private sealed class OpDef
        {
            public string Name;
            public bool Write;
            public string Description;
            public JObject Schema;
            public Func<Ctx, JObject> Run;
        }

        private static readonly object _gate = new object();
        private static Dictionary<string, OpDef> _ops;

        // ID thao tác MM.NN — dùng chung cho tài liệu, task, báo cáo UAT. Thêm thao tác thì cấp số mới, không đổi số cũ.
        private static readonly Dictionary<string, string> _opIds = new Dictionary<string, string>
        {
            { "catalog", "00" }, { "status", "01" }, { "guides", "02" }, { "guide_text", "03" }, { "browser_tree", "04" },
            { "browser_audit", "05" }, { "naming_audit", "06" }, { "systems_audit", "07" }, { "browser_plan", "08" },
            { "browser_rebuild", "20" }, { "view_set_params", "21" }
        };

        // ── Cửa công khai ────────────────────────────────────────────────────────────────────

        public static string Catalog()
        {
            var arr = new JArray();
            foreach (var o in Ops().Values.OrderBy(x => x.Write).ThenBy(x => OpId(x.Name), StringComparer.Ordinal))
                arr.Add(new JObject
                {
                    ["id"] = OpId(o.Name),
                    ["op"] = o.Name,
                    ["write"] = o.Write,
                    ["description"] = o.Description,
                    ["input_schema"] = o.Schema
                });
            return new JObject { ["api"] = ApiVersion, ["module"] = ModuleName, ["module_id"] = ModuleId, ["ops"] = arr }.ToString(Formatting.None);
        }

        public static bool IsWrite(string op)
        {
            OpDef d;
            return !Ops().TryGetValue(Norm(op), out d) || d.Write;
        }

        public static string Invoke(UIApplication uiapp, string op, string argsJson)
        {
            var sw = Stopwatch.StartNew();
            JObject res;
            try
            {
                var args = string.IsNullOrWhiteSpace(argsJson) ? new JObject() : JObject.Parse(argsJson);
                res = Dispatch(uiapp, Norm(op), args);
            }
            catch (ApiError e) { res = Fail(e.Code, e.Message); }
            catch (JsonException e) { res = Fail("bad_json", "Tham số không phải JSON object hợp lệ: " + e.Message); }
            catch (Exception e) { res = Fail("exception", e.GetType().Name + ": " + e.Message); }
            res["op"] = Norm(op);
            res["api"] = ApiVersion;
            res["module"] = ModuleName;
            res["ms"] = sw.ElapsedMilliseconds;
            return res.ToString(Formatting.None);
        }

        // ── Điều phối ────────────────────────────────────────────────────────────────────────

        private static string Norm(string op) { return (op ?? "").Trim().ToLowerInvariant(); }

        private static string OpId(string op)
        {
            string n;
            return _opIds.TryGetValue(op, out n) ? ModuleId + "." + n : ModuleId + ".??";
        }

        private static JObject Fail(string code, string message)
        {
            return new JObject { ["ok"] = false, ["error"] = new JObject { ["code"] = code, ["message"] = message ?? "" } };
        }

        private static void SetFail(JObject o, string code, string message)
        {
            o["ok"] = false;
            o["error"] = new JObject { ["code"] = code, ["message"] = message ?? "" };
        }

        private static JObject Dispatch(UIApplication uiapp, string op, JObject args)
        {
            OpDef def;
            if (!Ops().TryGetValue(op, out def))
                throw new ApiError("unknown_op", "Không có thao tác '" + op + "'. Gọi op 'catalog' để xem danh sách.");
            if (op == "catalog") return def.Run(new Ctx { Args = args });

            // Tham số lạ (gõ sai `onlymissing`) ⇒ báo ngay, không âm thầm bỏ qua rồi chạy với mặc định.
            var props = def.Schema["properties"] as JObject ?? new JObject();
            var unknown = args.Properties().Select(p => p.Name).Where(n => props[n] == null).ToList();
            if (unknown.Count > 0)
                throw new ApiError("bad_argument", "Tham số lạ: " + string.Join(", ", unknown) + ". Tham số hợp lệ của '" + op + "': "
                                                   + string.Join(", ", props.Properties().Select(p => p.Name)) + ".");

            if (uiapp == null) throw new ApiError("no_revit", "Thiếu UIApplication.");
            EnsureLicense();

            var uidoc = uiapp.ActiveUIDocument;
            if (uidoc == null || uidoc.Document == null)
                throw new ApiError("no_document", "Revit chưa mở tài liệu nào.");

            var ctx = new Ctx { UiApp = uiapp, UiDoc = uidoc, Doc = uidoc.Document, Args = args };
            try { ctx.View = uidoc.ActiveView; } catch { }

            // Lệnh chạy trên tài liệu ĐANG MỞ (bẫy 8 của bộ). Ghi: BẮT BUỘC ghim tên tài liệu.
            string expect = Str(args, "expect_document", null);
            if (def.Write && string.IsNullOrEmpty(expect))
                throw new ApiError("expect_document_required",
                    "Thao tác ghi bắt buộc truyền expect_document = tên tài liệu đang mở (lấy từ status → document).");
            if (!string.IsNullOrEmpty(expect) && !string.Equals(expect, ctx.Doc.Title, StringComparison.OrdinalIgnoreCase))
                throw new ApiError("wrong_document", "Tài liệu đang active là '" + ctx.Doc.Title + "', không phải '" + expect + "'.");
            string expectPath = Str(args, "expect_path", null);
            if (expectPath != null && !PathMatches(ctx.Doc, expectPath))
                throw new ApiError("wrong_document", "Đường dẫn tài liệu đang mở là '" + string.Join(" | ", DocPaths(ctx.Doc)) + "', không phải '" + expectPath + "'.");
            if (Has(args, "expect_view_id"))
            {
                long want = (long)Num(args, "expect_view_id", -1);
                long have = ctx.View != null ? IdVal(ctx.View.Id) : -1;
                if (want != have)
                    throw new ApiError("wrong_view", "View đang mở là '" + (ctx.View != null ? ctx.View.Name : "(không có)") + "' (id " + have + "), không phải id " + want + ".");
            }

            if (def.Write)
            {
                if (ctx.Doc.IsReadOnly) throw new ApiError("read_only", "Tài liệu đang mở chỉ đọc; không ghi được.");
                ctx.AllowWorkshared = Bool(args, "allow_workshared", false);
                if (ctx.Doc.IsWorkshared && !ctx.AllowWorkshared)
                    throw new ApiError("workshared_refused",
                        "Tài liệu đang workshared (central/local nhiều người): ghi bị từ chối mặc định. Chỉ truyền allow_workshared=true " +
                        "trên bản sao detach hoặc khi đã chắc không ai giữ view; view người khác đang giữ sẽ bị bỏ qua (owned_by_others).");
            }

            var res = def.Run(ctx) ?? new JObject();
            if (res["ok"] == null) res["ok"] = true;
            if (res["message"] == null && ctx.Messages.Count > 0) res["message"] = ctx.Messages[ctx.Messages.Count - 1];
            if (ctx.Messages.Count > 1) res["messages"] = new JArray(ctx.Messages);
            res["document"] = ctx.Doc.Title;
            if (ctx.View != null) res["view"] = ctx.View.Name;
            return res;
        }

        /// <summary>Cổng license của module: CHƯA quyết. Giữ chỗ để cắm sau, hiện cho qua.</summary>
        private static void EnsureLicense() { }

        private static string NormPath(string p)
        {
            if (string.IsNullOrWhiteSpace(p)) return "";
            try { return Path.GetFullPath(p.Trim()).TrimEnd('\\', '/'); } catch { return p.Trim(); }
        }

        /// <summary>Đường dẫn của tài liệu: PathName, và central khi workshared (bản local có đuôi _user).</summary>
        private static List<string> DocPaths(Document doc)
        {
            var l = new List<string>();
            if (!string.IsNullOrEmpty(doc.PathName)) l.Add(doc.PathName);
            if (doc.IsWorkshared)
            {
                try { var mp = doc.GetWorksharingCentralModelPath(); if (mp != null) l.Add(ModelPathUtils.ConvertModelPathToUserVisiblePath(mp)); }
                catch { }
            }
            return l;
        }

        private static bool PathMatches(Document doc, string expect)
        {
            string e = NormPath(expect);
            return e.Length > 0 && DocPaths(doc).Any(p => string.Equals(NormPath(p), e, StringComparison.OrdinalIgnoreCase));
        }

        // ── Đọc tham số ──────────────────────────────────────────────────────────────────────

        private static string Str(JObject a, string key, string def)
        {
            var t = a != null ? a[key] : null;
            if (t == null || t.Type == JTokenType.Null) return def;
            var s = t.ToString();
            return string.IsNullOrWhiteSpace(s) ? def : s.Trim();
        }

        private static bool Bool(JObject a, string key, bool def)
        {
            var t = a != null ? a[key] : null;
            if (t == null || t.Type == JTokenType.Null) return def;
            if (t.Type == JTokenType.Boolean) return (bool)t;
            bool b;
            if (bool.TryParse(t.ToString(), out b)) return b;
            throw new ApiError("bad_argument", "'" + key + "' phải là true/false.");
        }

        private static double Num(JObject a, string key, double def)
        {
            var t = a != null ? a[key] : null;
            if (t == null || t.Type == JTokenType.Null) return def;
            double d;
            if ((t.Type == JTokenType.Integer || t.Type == JTokenType.Float) && !double.IsNaN((double)t)) return (double)t;
            if (double.TryParse(t.ToString(), System.Globalization.NumberStyles.Float, System.Globalization.CultureInfo.InvariantCulture, out d)) return d;
            throw new ApiError("bad_argument", "'" + key + "' phải là số.");
        }

        /// <summary>Số có chặn khoảng — ngoài khoảng thì từ chối, không tự kẹp.</summary>
        private static double NumIn(JObject a, string key, double def, double min, double max)
        {
            double v = Num(a, key, def);
            if (v < min || v > max) throw new ApiError("bad_argument", "'" + key + "' phải nằm trong [" + min + ", " + max + "].");
            return v;
        }

        private static bool Has(JObject a, string key)
        {
            var t = a != null ? a[key] : null;
            return t != null && t.Type != JTokenType.Null;
        }

        private static int Limit(JObject a, string key, int def, int max)
        {
            int n = (int)Num(a, key, def);
            return Math.Max(1, Math.Min(max, n));
        }

        private static List<long> LongList(JObject a, string key)
        {
            var res = new List<long>();
            var arr = a != null ? a[key] as JArray : null;
            if (arr == null)
            {
                if (Has(a, key)) throw new ApiError("bad_argument", "'" + key + "' phải là mảng số nguyên.");
                return res;
            }
            foreach (var t in arr)
            {
                long v;
                if (t.Type == JTokenType.Integer) res.Add((long)t);
                else if (long.TryParse(t.ToString(), out v)) res.Add(v);
                else throw new ApiError("bad_argument", "'" + key + "' chứa giá trị không phải số nguyên: " + t);
            }
            return res;
        }

        private static ElementId ToId(long v)
        {
#if REVIT2024_OR_GREATER
            return new ElementId(v);
#else
            if (v > int.MaxValue || v < int.MinValue) return ElementId.InvalidElementId;
            return new ElementId((int)v);
#endif
        }

        private static long IdVal(ElementId id)
        {
            if (id == null) return -1;
#if REVIT2024_OR_GREATER
            return id.Value;
#else
            return id.IntegerValue;
#endif
        }

        // ── Schema ───────────────────────────────────────────────────────────────────────────

        private static JObject P(string type, string desc) { return new JObject { ["type"] = type, ["description"] = desc }; }

        private static JObject PEnum(string desc, params string[] values)
        {
            return new JObject { ["type"] = "string", ["enum"] = new JArray(values), ["description"] = desc };
        }

        private static JObject PIds(string desc)
        {
            return new JObject { ["type"] = "array", ["items"] = new JObject { ["type"] = "integer" }, ["description"] = desc };
        }

        private static JObject Schema(params object[] kv)
        {
            var props = new JObject();
            for (int i = 0; i + 1 < kv.Length; i += 2) props[(string)kv[i]] = (JObject)kv[i + 1];
            props["expect_document"] = P("string", "Tên tài liệu phải đang active; lệch thì từ chối. BẮT BUỘC với thao tác ghi.");
            props["expect_path"] = P("string", "Tuỳ chọn: đường dẫn đầy đủ của tài liệu (PathName hoặc central); lệch thì từ chối.");
            props["expect_view_id"] = P("integer", "Tuỳ chọn: ElementId của view phải đang mở; lệch thì từ chối.");
            return new JObject { ["type"] = "object", ["properties"] = props };
        }

        private static JObject WriteSchema(params object[] kv)
        {
            var s = Schema(kv);
            s["properties"]["allow_workshared"] = P("boolean", "Tài liệu workshared bị từ chối mặc định; true = cho ghi (chỉ bản sao detach), view người khác giữ bị bỏ qua.");
            return s;
        }

        private static object[] PlanProps()
        {
            return new object[]
            {
                "scope", PEnum("all = mọi view trong cây (mặc định) · active = view đang mở · ids = theo view_ids", "all", "active", "ids"),
                "view_ids", PIds("scope=ids: ElementId các view cần sửa; id không có trong cây trả ở ids_not_found."),
                "only_missing", P("boolean", "Chỉ điền tham số đang TRỐNG, không đổi giá trị đã có (mặc định false)."),
                "plan_limit", P("integer", "Số dòng kế hoạch trả về (mặc định 500).")
            };
        }

        private static object[] Concat(object[] a, params object[] b) { return a.Concat(b).ToArray(); }

        // ── Bảng thao tác ────────────────────────────────────────────────────────────────────

        private static Dictionary<string, OpDef> Ops()
        {
            lock (_gate)
            {
                if (_ops != null) return _ops;
                var d = new Dictionary<string, OpDef>(StringComparer.Ordinal);
                Action<string, bool, string, JObject, Func<Ctx, JObject>> add = (n, w, desc, sch, run) =>
                    d[n] = new OpDef { Name = n, Write = w, Description = desc, Schema = sch, Run = run };

                // ═══ ĐỌC ═══
                add("catalog", false, "Danh sách thao tác của module spec_template kèm JSON Schema.", Schema(),
                    c => JObject.Parse(Catalog()));

                add("status", false,
                    "Tài liệu (tên, đường dẫn, workshared), view đang mở, Browser Organization đang dùng và các cấp nhóm, số view trong cây, view có/không có 4 tham số cây, số trang hướng dẫn.",
                    Schema(), OpStatus);

                add("guides", false,
                    "Liệt kê trang hướng dẫn DI_GUIDE_* và DI_CATALOG_* (drafting view) kèm số ô chữ (TextNote) và tỉ lệ.",
                    Schema("prefix", P("string", "Tiền tố tên view (mặc định DI_GUIDE_; truyền DI_ để lấy cả catalog).")),
                    OpGuides);

                add("guide_text", false,
                    "Chữ trên một trang hướng dẫn: từng TextNote với toạ độ mm, kiểu chữ và nội dung; xếp từ trên xuống, trái sang phải.",
                    Schema("guide", P("string", "Tên view hoặc ElementId của trang hướng dẫn (tên trùng ≥ 2 view ⇒ lỗi ambiguous, truyền id)."),
                           "offset", P("integer", "Bỏ qua N ô đầu (mặc định 0)."),
                           "limit", P("integer", "Số ô tối đa trả về (mặc định 500).")),
                    OpGuideText);

                add("browser_tree", false,
                    "Cây Project Browser THẬT theo 4 tham số DI_VIEW_STAGE › TYPE › VIEW_CATEGORY › DI_VIEW_LEVEL: số đếm từng nhánh và view rơi vào nhánh thiếu giá trị. " +
                    "include_actual=true đọc thêm đường dẫn Browser đang xếp (BrowserOrganization) để thấy view vào '???'; không đọc được ⇒ question_mark_count=null, l9_unavailable=true.",
                    Schema("scope", PEnum("all = mọi view trong cây (mặc định) · active = chỉ view đang mở", "all", "active"),
                           "include_actual", P("boolean", "Đọc đường dẫn thật của Browser cho từng view (chậm hơn; mặc định false)."),
                           "limit", P("integer", "Số view liệt kê trong 'missing' (mặc định 500).")),
                    OpBrowserTree);

                add("browser_audit", false,
                    "Audit cây Browser theo luật L1–L10 (Guide_05 mục D): trả từng phát hiện có luật, view id, tên, giá trị hiện tại, giá trị mong đợi. " +
                    "L9 đọc đường dẫn thật của Browser; không đọc được ⇒ l9_unavailable=true và KHÔNG kết luận sạch.",
                    Schema("rules", new JObject { ["type"] = "array", ["items"] = new JObject { ["type"] = "string" }, ["description"] = "Chỉ lấy các luật này (vd [\"L1\",\"L6\"]). Bỏ trống = tất cả." },
                           "skip_l9", P("boolean", "Bỏ L9 (không đọc BrowserOrganization) cho nhanh (mặc định false)."),
                           "limit", P("integer", "Số phát hiện tối đa trả về (mặc định 500).")),
                    OpBrowserAudit);

                add("naming_audit", false,
                    "Audit quy cách tên DI_ (Guide_02 mục 6 · Guide_04 · Guide_07): tên tệp 7 trường, family nạp được, view template, filter, kiểu chữ, kiểu dim, Pipe/Duct/Cable Tray Type, Level.",
                    Schema("limit", P("integer", "Số tên liệt kê mỗi nhóm lỗi (mặc định 20).")),
                    OpNamingAudit);

                add("systems_audit", false,
                    "Audit System Type ⇄ mã viết tắt ⇄ màu nét ⇄ vật liệu DI_MAT_{hệ} ⇄ màu vật liệu, mã trùng, màu trùng, line style legend theo mã. " +
                    "Tuỳ chọn so với bảng đăng ký hệ dạng TSV (system_type · category · code · color · material · in_template) hoặc một tệp spec JSON (cấu trúc như references/spec/spec.sample.json của skill).",
                    Schema("registry_tsv", P("string", "Đường dẫn bảng đăng ký hệ .tsv của đơn vị bạn để so hệ thừa/thiếu, mã, màu."),
                           "spec_json", P("string", "Đường dẫn tệp spec JSON (mục systems; mẫu cấu trúc: references/spec/spec.sample.json của skill revit-agent-spec-template)."),
                           "limit", P("integer", "Số dòng liệt kê mỗi nhóm lỗi (mặc định 50).")),
                    OpSystemsAudit);

                add("browser_plan", false,
                    "Kế hoạch dựng lại cây (ĐỌC, không cần cổng ghi): cùng kết quả như browser_rebuild dry_run — từng dòng view · tham số · từ → thành · lý do · " +
                    "trạng thái planned / locked (view template khoá) / no_param / not_string / owned_by_others, kèm will_apply và unresolved.",
                    Schema(PlanProps()),
                    c => RebuildCore(c, true));

                // ═══ GHI ═══
                add("browser_rebuild", true,
                    "Tính giá trị đích cho 4 tham số cây của từng view theo luật Guide_05 (stage theo drafting/_EX, TYPE và VIEW_CATEGORY theo view template, DI_VIEW_LEVEL theo Level) rồi ghi. " +
                    "dry_run=true (MẶC ĐỊNH) chỉ trả kế hoạch. dry_run=false ghi các dòng 'planned' trong MỘT Transaction có bộ chặn hộp thoại; bất kỳ Set thất bại ⇒ rollback cả lô, ok=false. " +
                    "Tham số bị view template khoá được đánh dấu locked và bỏ qua, nên chạy lại sau khi ghi phải ra will_apply=0 (changes còn lại = số dòng locked). " +
                    "Bắt buộc expect_document; `limit` là trần SỐ VIEW được ghi (mặc định 500, trần cứng 2000) — vượt thì từ chối, không ghi.",
                    WriteSchema(Concat(PlanProps(),
                           "dry_run", P("boolean", "true (mặc định) = chỉ lập kế hoạch · false = ghi thật."),
                           "limit", P("integer", "Trần số VIEW được ghi trong lượt này (mặc định 500, tối đa 2000); kế hoạch chạm nhiều view hơn ⇒ từ chối."))),
                    c => RebuildCore(c, false));

                add("view_set_params", true,
                    "Đặt 4 tham số cây cho MỘT view trong cây Views: stage · type · category · level (truyền tham số nào thì ghi tham số đó). " +
                    "stage/type phải nằm trong giá trị chuẩn trừ khi force=true. View template, sheet, schedule, legend bị từ chối; tên trùng ≥ 2 view ⇒ ambiguous. " +
                    "Tham số bị khoá / không có ⇒ ok=false, không ghi gì; không commit giao dịch rỗng.",
                    WriteSchema("view", P("string", "Tên view hoặc ElementId."),
                           "stage", PEnum("DI_VIEW_STAGE", SpecRules.Stages),
                           "type", PEnum("TYPE", SpecRules.Types),
                           "category", P("string", "VIEW_CATEGORY — TÊN HỆ VIẾT HOA (vd HVAC, COORDINATION, 00_GUIDE)."),
                           "level", P("string", "DI_VIEW_LEVEL — tên Level, DATA GOVERNANCE hoặc NO_LEVEL."),
                           "force", P("boolean", "Cho phép stage/type ngoài giá trị chuẩn (mặc định false).")),
                    OpViewSetParams);

                _ops = d;
                return _ops;
            }
        }

        // ── Đọc view ─────────────────────────────────────────────────────────────────────────

        private static readonly HashSet<ViewType> TreeTypes = new HashSet<ViewType>
        {
            ViewType.FloorPlan, ViewType.CeilingPlan, ViewType.ThreeD, ViewType.Section, ViewType.Elevation, ViewType.Detail,
            ViewType.DraftingView, ViewType.EngineeringPlan, ViewType.AreaPlan
        };

        private static ViewKind KindOf(View v)
        {
            switch (v.ViewType)
            {
                case ViewType.FloorPlan: case ViewType.CeilingPlan: case ViewType.EngineeringPlan: case ViewType.AreaPlan: return ViewKind.Plan;
                case ViewType.ThreeD: return ViewKind.ThreeD;
                case ViewType.Section: case ViewType.Elevation: case ViewType.Detail: return ViewKind.Section;
                case ViewType.DraftingView: return ViewKind.Drafting;
                default: return ViewKind.Other;
            }
        }

        /// <summary>Mọi view trong cây Views (không template, đúng các loại view mà Browser xếp).</summary>
        private static List<View> TreeViews(Document doc)
        {
            return new FilteredElementCollector(doc).OfClass(typeof(View)).Cast<View>()
                .Where(v => !v.IsTemplate && TreeTypes.Contains(v.ViewType)).OrderBy(v => v.Name, StringComparer.Ordinal).ToList();
        }

        private static string ParamText(View v, string name)
        {
            var p = v.LookupParameter(name);
            if (p == null) return null;
            try { return p.AsString() ?? ""; } catch { return ""; }
        }

        private static string TemplateName(Document doc, View v)
        {
            try
            {
                if (v.ViewTemplateId == null || v.ViewTemplateId == ElementId.InvalidElementId) return null;
                var t = doc.GetElement(v.ViewTemplateId);
                return t != null ? t.Name : null;
            }
            catch { return null; }
        }

        private static ViewFacts Facts(Document doc, View v)
        {
            Level lv = null;
            try { lv = v.GenLevel; } catch { }
            return new ViewFacts
            {
                Id = IdVal(v.Id), Name = v.Name, Kind = KindOf(v), TemplateName = TemplateName(doc, v),
                LevelName = lv != null ? lv.Name : null,
                Stage = ParamText(v, SpecRules.ParamStage), Type = ParamText(v, SpecRules.ParamType),
                Category = ParamText(v, SpecRules.ParamCategory), Level = ParamText(v, SpecRules.ParamLevel)
            };
        }

        /// <summary>Đường dẫn Browser đang xếp view; null = không đọc được (L9 không kết luận được cho view này).</summary>
        private static List<string> ActualPath(BrowserOrganization bo, ElementId viewId)
        {
            try
            {
                var path = new List<string>();
                foreach (var f in bo.GetFolderItems(viewId)) path.Add(f.Name ?? "");
                return path;
            }
            catch { return null; }
        }

        private static bool IsQuestionPath(List<string> path) { return path != null && path.Any(x => x == "???" || x == ""); }

        /// <summary>
        /// Tìm view theo tên hoặc ElementId. Tên khớp ≥ 2 view ⇒ ambiguous (kèm id + ViewType), không lấy cái đầu.
        /// requireTree=true ⇒ từ chối view template và view ngoài cây Views (sheet, schedule, legend) kể cả khi truyền id.
        /// </summary>
        private static View ResolveView(Ctx c, string key, bool requireTree)
        {
            if (string.IsNullOrEmpty(key)) throw new ApiError("bad_argument", "Thiếu tên view / ElementId.");
            long id;
            View v = null;
            if (long.TryParse(key, out id))
            {
                var e = c.Doc.GetElement(ToId(id));
                v = e as View;
                if (v == null) throw new ApiError("not_found", "ElementId " + id + (e == null ? " không tồn tại." : " là " + e.GetType().Name + ", không phải view."));
            }
            else
            {
                var all = new FilteredElementCollector(c.Doc).OfClass(typeof(View)).Cast<View>()
                    .Where(x => string.Equals(x.Name, key, StringComparison.OrdinalIgnoreCase)).ToList();
                var real = all.Where(x => !x.IsTemplate).ToList();
                if (real.Count == 0)
                {
                    if (all.Count > 0) throw new ApiError("is_template", "'" + key + "' là view template, không phải view.");
                    throw new ApiError("not_found", "Không có view '" + key + "'.");
                }
                if (real.Count > 1)
                    throw new ApiError("ambiguous", "Có " + real.Count + " view tên '" + key + "': "
                        + string.Join(", ", real.Select(x => IdVal(x.Id) + " (" + x.ViewType + ")")) + ". Truyền ElementId.");
                v = real[0];
            }
            if (v.IsTemplate) throw new ApiError("is_template", "'" + v.Name + "' là view template; không ghi tham số cây lên template.");
            if (requireTree && !TreeTypes.Contains(v.ViewType))
                throw new ApiError("not_in_tree", "View '" + v.Name + "' là " + v.ViewType + " — không thuộc cây Views (sheet / schedule / legend), không có 4 tham số cây.");
            return v;
        }

        // ── Thao tác đọc ─────────────────────────────────────────────────────────────────────

        private static JObject OpStatus(Ctx c)
        {
            var views = TreeViews(c.Doc);
            var o = new JObject
            {
                ["ok"] = true,
                ["revit"] = c.UiApp.Application.VersionNumber,
                ["workshared"] = c.Doc.IsWorkshared,
                ["read_only"] = c.Doc.IsReadOnly,
                ["path"] = c.Doc.PathName ?? "",
                ["paths"] = new JArray(DocPaths(c.Doc)),
                ["tree_views"] = views.Count
            };
            if (c.View != null)
                o["view_info"] = new JObject { ["id"] = IdVal(c.View.Id), ["name"] = c.View.Name, ["type"] = c.View.ViewType.ToString(), ["in_tree"] = !c.View.IsTemplate && TreeTypes.Contains(c.View.ViewType) };
            try
            {
                var bo = BrowserOrganization.GetCurrentBrowserOrganizationForViews(c.Doc);
                var b = new JObject { ["name"] = bo.Name };
                if (views.Count > 0)
                    b["levels"] = new JArray(bo.GetFolderItems(views[0].Id).Select(f => { var e = c.Doc.GetElement(f.ElementId); return e != null ? e.Name : "?"; }));
                o["browser"] = b;
            }
            catch (Exception e) { o["browser"] = new JObject { ["error"] = e.Message }; }
            var par = new JObject();
            foreach (var pn in SpecRules.TreeParameters)
            {
                int has = 0, empty = 0;
                foreach (var v in views)
                {
                    var t = ParamText(v, pn);
                    if (t == null) continue;
                    has++; if (t == "") empty++;
                }
                par[pn] = new JObject { ["views_with_param"] = has, ["empty"] = empty, ["views_without_param"] = views.Count - has };
            }
            o["tree_parameters"] = par;
            o["guides"] = views.Count(v => v.ViewType == ViewType.DraftingView && v.Name.StartsWith(SpecRules.GuideViewPrefix, StringComparison.Ordinal));
            o["catalogs"] = views.Count(v => v.ViewType == ViewType.DraftingView && v.Name.StartsWith(SpecRules.CatalogViewPrefix, StringComparison.Ordinal));
            o["by_kind"] = new JObject(views.GroupBy(v => KindOf(v).ToString()).OrderBy(g => g.Key).Select(g => new JProperty(g.Key, g.Count())));
            return o;
        }

        private static JObject OpGuides(Ctx c)
        {
            string prefix = Str(c.Args, "prefix", SpecRules.GuideViewPrefix);
            var arr = new JArray();
            foreach (var v in TreeViews(c.Doc).Where(v => v.ViewType == ViewType.DraftingView && v.Name.StartsWith(prefix, StringComparison.Ordinal)))
            {
                int n = 0;
                try { n = new FilteredElementCollector(c.Doc, v.Id).OfClass(typeof(TextNote)).GetElementCount(); } catch { }
                int scale = 0; try { scale = v.Scale; } catch { }
                arr.Add(new JObject { ["id"] = IdVal(v.Id), ["name"] = v.Name, ["text_count"] = n, ["scale"] = scale });
            }
            return new JObject { ["ok"] = true, ["prefix"] = prefix, ["count"] = arr.Count, ["guides"] = arr };
        }

        private static JObject OpGuideText(Ctx c)
        {
            string key = Str(c.Args, "guide", null);
            if (key == null) throw new ApiError("bad_argument", "Thiếu 'guide' (tên view hoặc ElementId).");
            var v = ResolveView(c, key, false);
            int offset = Math.Max(0, (int)Num(c.Args, "offset", 0));
            int limit = Limit(c.Args, "limit", DefaultRowLimit, 5000);
            var typeNames = new Dictionary<ElementId, string>();
            var rows = new List<Tuple<double, double, string, string>>();
            foreach (TextNote tn in new FilteredElementCollector(c.Doc, v.Id).OfClass(typeof(TextNote)))
            {
                string tname;
                var tid = tn.GetTypeId();
                if (!typeNames.TryGetValue(tid, out tname)) { var te = c.Doc.GetElement(tid); tname = te != null ? te.Name : "?"; typeNames[tid] = tname; }
                XYZ p = null; try { p = tn.Coord; } catch { }
                string text = ""; try { text = tn.Text ?? ""; } catch { }
                rows.Add(Tuple.Create(p != null ? p.Y * FeetToMm : 0.0, p != null ? p.X * FeetToMm : 0.0, tname, text));
            }
            var sorted = rows.OrderByDescending(r => Math.Round(r.Item1)).ThenBy(r => r.Item2).ToList();
            var arr = new JArray();
            foreach (var r in sorted.Skip(offset).Take(limit))
                arr.Add(new JObject { ["y_mm"] = Math.Round(r.Item1), ["x_mm"] = Math.Round(r.Item2), ["type"] = r.Item3, ["text"] = r.Item4 });
            return new JObject
            {
                ["ok"] = true, ["guide"] = v.Name, ["view_id"] = IdVal(v.Id), ["total"] = rows.Count, ["offset"] = offset,
                ["returned"] = arr.Count, ["cells"] = arr
            };
        }

        private static JObject OpBrowserTree(Ctx c)
        {
            string scope = Str(c.Args, "scope", "all").ToLowerInvariant();
            bool actual = Bool(c.Args, "include_actual", false);
            int limit = Limit(c.Args, "limit", DefaultRowLimit, 50000);
            var views = TreeViews(c.Doc);
            if (scope == "active")
            {
                if (c.View == null) throw new ApiError("no_view", "Không có view đang mở.");
                views = views.Where(v => v.Id == c.View.Id).ToList();
            }
            else if (scope != "all") throw new ApiError("bad_argument", "'scope' phải là all | active.");

            BrowserOrganization bo = null;
            string boError = null;
            if (actual) { try { bo = BrowserOrganization.GetCurrentBrowserOrganizationForViews(c.Doc); } catch (Exception e) { boError = e.Message; } }

            var tree = new JObject();
            var missing = new JArray();
            int missingCount = 0, questionCount = 0, pathErrors = 0;
            var missingByParam = new Dictionary<string, int>();
            foreach (var pn in SpecRules.TreeParameters) missingByParam[pn] = 0;
            foreach (var v in views)
            {
                var f = Facts(c.Doc, v);
                string[] vals = { f.Stage, f.Type, f.Category, f.Level };
                var node = tree;
                var gaps = new List<string>();
                for (int i = 0; i < vals.Length; i++)
                {
                    string key = string.IsNullOrEmpty(vals[i]) ? (vals[i] == null ? "(không có tham số)" : "(trống)") : vals[i];
                    if (string.IsNullOrEmpty(vals[i])) { gaps.Add(SpecRules.TreeParameters[i]); missingByParam[SpecRules.TreeParameters[i]]++; }
                    var child = node[key] as JObject;
                    if (child == null) { child = new JObject { ["count"] = 0 }; node[key] = child; }
                    child["count"] = (int)child["count"] + 1;
                    if (i == vals.Length - 1)
                    {
                        var leaf = child["views"] as JArray ?? new JArray();
                        if (leaf.Count < 50) leaf.Add(v.Name);
                        child["views"] = leaf;
                    }
                    node = child;
                }
                List<string> path = null;
                if (bo != null)
                {
                    path = ActualPath(bo, v.Id);
                    if (path == null) pathErrors++;
                    else if (IsQuestionPath(path)) questionCount++;
                }
                if (gaps.Count > 0 || IsQuestionPath(path))
                {
                    missingCount++;
                    if (missing.Count < limit)
                    {
                        var m = new JObject { ["id"] = f.Id, ["name"] = f.Name, ["kind"] = f.Kind.ToString(), ["missing"] = new JArray(gaps),
                                              ["stage"] = f.Stage, ["type"] = f.Type, ["category"] = f.Category, ["level"] = f.Level };
                        if (f.TemplateName != null) m["template"] = f.TemplateName;
                        if (path != null) m["actual_path"] = string.Join(" > ", path);
                        missing.Add(m);
                    }
                }
            }
            bool l9Unavailable = actual && (bo == null || pathErrors > 0);
            var o = new JObject
            {
                ["ok"] = true, ["scope"] = scope, ["levels"] = new JArray(SpecRules.TreeParameters), ["views"] = views.Count,
                ["tree"] = tree, ["missing_count"] = missingCount, ["missing_by_parameter"] = JObject.FromObject(missingByParam),
                ["question_mark_count"] = actual && !l9Unavailable ? (JToken)questionCount : JValue.CreateNull(),
                ["l9_unavailable"] = l9Unavailable, ["missing"] = missing
            };
            if (l9Unavailable)
            {
                o["l9_error"] = boError ?? (pathErrors + " view không đọc được đường dẫn Browser");
                c.Messages.Add("⚠ L9 không đọc được: " + o["l9_error"]);
            }
            return o;
        }

        private static JObject FindingJson(Finding f)
        {
            var o = new JObject { ["rule"] = f.Rule, ["title"] = f.Title, ["view_id"] = f.ViewId, ["view"] = f.View };
            if (f.Parameter != null) o["parameter"] = f.Parameter;
            if (f.Current != null) o["current"] = f.Current;
            if (f.Expected != null) o["expected"] = f.Expected;
            return o;
        }

        private static JObject OpBrowserAudit(Ctx c)
        {
            int limit = Limit(c.Args, "limit", DefaultRowLimit, 50000);
            bool skipL9 = Bool(c.Args, "skip_l9", false);
            var only = new HashSet<string>((c.Args["rules"] as JArray ?? new JArray()).Select(t => t.ToString().Trim().ToUpperInvariant()).Where(s => s.Length > 0));
            var views = TreeViews(c.Doc);
            var facts = views.Select(v => Facts(c.Doc, v)).ToList();
            var findings = SpecRules.AuditTree(facts);
            bool noStageParam = facts.Count > 0 && facts.All(f => f.Stage == null);

            bool l9Wanted = !skipL9 && (only.Count == 0 || only.Contains("L9"));
            bool l9Unavailable = false; string l9Error = null; int l9PathErrors = 0;
            if (l9Wanted)
            {
                try
                {
                    var bo = BrowserOrganization.GetCurrentBrowserOrganizationForViews(c.Doc);
                    foreach (var v in views)
                    {
                        var path = ActualPath(bo, v.Id);
                        if (path == null) { l9PathErrors++; continue; }
                        if (IsQuestionPath(path))
                            findings.Add(new Finding { Rule = "L9", Title = "L9 Browser xếp vào ???", ViewId = IdVal(v.Id), View = v.Name, Current = string.Join(" > ", path) });
                    }
                    if (l9PathErrors > 0) { l9Unavailable = true; l9Error = l9PathErrors + " view không đọc được đường dẫn Browser"; }
                }
                catch (Exception e) { l9Unavailable = true; l9Error = e.Message; }
            }
            if (only.Count > 0) findings = findings.Where(f => only.Contains(f.Rule)).ToList();

            var byRule = new JObject();
            foreach (var g in findings.GroupBy(f => f.Rule).OrderBy(g => g.Key.Length).ThenBy(g => g.Key, StringComparer.Ordinal)) byRule[g.Key] = g.Count();
            var byTitle = new JObject();
            foreach (var g in findings.GroupBy(f => f.Title).OrderBy(g => g.Key, StringComparer.Ordinal)) byTitle[g.Key] = g.Count();
            var dist = new JObject();
            foreach (var g in facts.GroupBy(f => string.IsNullOrEmpty(f.Stage) ? "(trống)" : f.Stage).OrderBy(g => g.Key, StringComparer.Ordinal)) dist[g.Key] = g.Count();

            var o = new JObject
            {
                ["ok"] = true, ["views"] = views.Count, ["findings_count"] = findings.Count,
                ["views_with_findings"] = findings.Select(f => f.ViewId).Distinct().Count(),
                ["by_rule"] = byRule, ["by_title"] = byTitle, ["stage_distribution"] = dist,
                ["l9_checked"] = l9Wanted && !l9Unavailable, ["l9_unavailable"] = l9Unavailable,
                ["findings"] = new JArray(findings.Take(limit).Select(FindingJson))
            };
            if (l9Unavailable) o["l9_error"] = l9Error;
            if (findings.Count > limit) o["truncated"] = true;
            if (noStageParam) c.Messages.Add("⚠ File KHÔNG có tham số " + SpecRules.ParamStage + " — luật L1, L4, L6 sẽ báo toàn bộ.");
            if (l9Unavailable) c.Messages.Add("⚠ L9 không đọc được BrowserOrganization: " + l9Error);
            if (findings.Count == 0)
                c.Messages.Add(l9Unavailable
                    ? "0 vi phạm L1–L8, L10 trên " + views.Count + " view — KHÔNG kết luận SẠCH vì L9 không đọc được"
                    : (l9Wanted ? "SẠCH — 0 vi phạm trên " + views.Count + " view" : "0 vi phạm trên " + views.Count + " view (L9 bị bỏ qua theo yêu cầu, chưa kết luận sạch)"));
            else c.Messages.Add(findings.Count + " vi phạm trên " + o["views_with_findings"] + " view");
            return o;
        }

        private static JObject GroupJson(NameGroupResult r, int limit)
        {
            Func<List<string>, JArray> take = l => new JArray(l.Take(limit));
            var o = new JObject
            {
                ["group"] = r.Group, ["total"] = r.Total, ["with_prefix"] = r.Total - r.NoPrefix.Count,
                ["no_prefix"] = r.NoPrefix.Count, ["old_prefix"] = r.OldPrefix.Count, ["bad_chars"] = r.BadChars.Count,
                ["bad_pattern"] = r.BadPattern.Count, ["errors"] = r.Errors,
                ["no_prefix_sample"] = take(r.NoPrefix), ["bad_chars_sample"] = take(r.BadChars), ["bad_pattern_sample"] = take(r.BadPattern)
            };
            return o;
        }

        private static List<string> Names<T>(Document doc) where T : Element
        {
            return new FilteredElementCollector(doc).OfClass(typeof(T)).Select(e => e.Name).Where(n => !string.IsNullOrEmpty(n)).Distinct().OrderBy(n => n, StringComparer.Ordinal).ToList();
        }

        private static JObject OpNamingAudit(Ctx c)
        {
            int limit = Limit(c.Args, "limit", 20, 1000);
            var doc = c.Doc;
            var o = new JObject { ["ok"] = true };
            int total = 0;

            // 0. Tên tệp — workshared thì lấy tên CENTRAL (bản local có đuôi _user)
            var fileInfo = new JObject();
            string path = doc.PathName; bool central = false;
            if (doc.IsWorkshared)
            {
                try { var mp = doc.GetWorksharingCentralModelPath(); if (mp != null) { path = ModelPathUtils.ConvertModelPathToUserVisiblePath(mp); central = true; } }
                catch (Exception e) { fileInfo["central_error"] = e.Message; }
            }
            if (string.IsNullOrEmpty(path)) fileInfo["skipped"] = "file chưa lưu";
            else
            {
                string name = Path.GetFileNameWithoutExtension(path), ext = Path.GetExtension(path).ToLowerInvariant();
                fileInfo["name"] = name + ext; fileInfo["central"] = central;
                if (doc.IsFamilyDocument || (ext != ".rvt" && ext != ".rte")) fileInfo["skipped"] = "luật chỉ áp cho .rvt/.rte";
                else { var errs = SpecRules.CheckFileName(name, ext); fileInfo["errors"] = new JArray(errs); total += errs.Count; }
            }
            o["file_name"] = fileInfo;

            var groups = new JArray();
            Action<NameGroupResult> push = r => { groups.Add(GroupJson(r, limit)); total += r.Errors; };

            // 1. Family nạp được
            var fams = new FilteredElementCollector(doc).OfClass(typeof(Family)).Cast<Family>().Where(f => f.IsEditable).ToList();
            var fr = SpecRules.AuditNames("Family (nạp được)", fams.Select(f => f.Name), null);
            var fj = GroupJson(fr, limit); total += fr.Errors;
            fj["no_prefix_by_category"] = new JObject(fams.Where(f => !f.Name.StartsWith(SpecRules.Prefix, StringComparison.Ordinal))
                .GroupBy(f => f.FamilyCategory != null ? f.FamilyCategory.Name : "?").OrderByDescending(g => g.Count()).Take(8)
                .Select(g => new JProperty(g.Key, g.Count())));
            groups.Add(fj);
            // 2. View template
            push(SpecRules.AuditNames("View template", new FilteredElementCollector(doc).OfClass(typeof(View)).Cast<View>().Where(v => v.IsTemplate).Select(v => v.Name), null));
            // 3. Filter
            push(SpecRules.AuditNames("Filter", Names<ParameterFilterElement>(doc), SpecRules.RxFilter));
            // 4. Kiểu chữ / dim
            push(SpecRules.AuditNames("Kiểu chữ (TextNoteType)", Names<TextNoteType>(doc), SpecRules.RxText));
            push(SpecRules.AuditNames("Kiểu dim (Linear)", new FilteredElementCollector(doc).OfClass(typeof(DimensionType)).Cast<DimensionType>()
                .Where(d => d.StyleType == DimensionStyleType.Linear && !string.IsNullOrEmpty(d.Name)).Select(d => d.Name).Distinct(), SpecRules.RxDim));
            // 5. Kiểu ống / ống gió / máng
            push(SpecRules.AuditNames("Pipe Type", Names<Autodesk.Revit.DB.Plumbing.PipeType>(doc), null));
            push(SpecRules.AuditNames("Duct Type", Names<Autodesk.Revit.DB.Mechanical.DuctType>(doc), null));
            push(SpecRules.AuditNames("Cable Tray Type", Names<Autodesk.Revit.DB.Electrical.CableTrayType>(doc), null));
            o["groups"] = groups;

            // 7. Level
            var lvs = new FilteredElementCollector(doc).OfClass(typeof(Level)).Cast<Level>().OrderBy(l => l.Elevation).Select(l => l.Name).ToList();
            var la = SpecRules.AuditLevels(lvs);
            total += la.BadPattern.Count;
            o["levels"] = new JObject
            {
                ["total"] = la.Total, ["lowercase"] = la.Lowercase.Count, ["with_space"] = la.WithSpace.Count, ["bad_pattern"] = la.BadPattern.Count,
                ["bad_pattern_sample"] = new JArray(la.BadPattern.Take(limit)),
                ["styles"] = new JObject(la.Styles.Select(kv => new JProperty(kv.Key, kv.Value)))
            };
            o["errors_total"] = total;
            c.Messages.Add("TỔNG vi phạm tên: " + total);
            return o;
        }

        private static string Hex(Color col) { return col == null || !col.IsValid ? "-" : SpecRules.HexOf(col.Red, col.Green, col.Blue); }

        private sealed class RegRow { public string Name, Category, Code, Hex, Material; public bool InTemplate; }

        private static Dictionary<string, RegRow> LoadRegistryTsv(string path)
        {
            if (!File.Exists(path)) throw new ApiError("not_found", "Không thấy registry: " + path);
            var reg = new Dictionary<string, RegRow>(StringComparer.Ordinal);
            foreach (var line in File.ReadAllLines(path, System.Text.Encoding.UTF8).Skip(1))
            {
                var cells = line.Split('\t');
                if (cells.Length < 6 || string.IsNullOrWhiteSpace(cells[0])) continue;
                reg[cells[0].Trim()] = new RegRow { Name = cells[0].Trim(), Category = cells[1].Trim(), Code = cells[2].Trim(), Hex = cells[3].Trim(), Material = cells[4].Trim(), InTemplate = cells[5].Trim() == "1" };
            }
            return reg;
        }

        private static Dictionary<string, RegRow> LoadSpecJson(string path)
        {
            if (!File.Exists(path)) throw new ApiError("not_found", "Không thấy tệp spec: " + path);
            var root = JObject.Parse(File.ReadAllText(path, System.Text.Encoding.UTF8));
            var reg = new Dictionary<string, RegRow>(StringComparer.Ordinal);
            var sys = root["systems"] as JObject;
            if (sys == null) throw new ApiError("bad_spec", "Tệp spec không có mục 'systems'.");
            foreach (var grp in sys.Properties())
            {
                var rows = grp.Value["rows"] as JArray; if (rows == null) continue;
                foreach (var r in rows)
                {
                    string name = (string)r["system_type"]; if (string.IsNullOrEmpty(name)) continue;
                    reg[name] = new RegRow { Name = name, Category = grp.Name, Code = (string)r["abbreviation"] ?? "", Hex = (string)r["hex"] ?? "", Material = (string)r["material"] ?? "", InTemplate = true };
                }
            }
            return reg;
        }

        private static JObject OpSystemsAudit(Ctx c)
        {
            int limit = Limit(c.Args, "limit", 50, 5000);
            var doc = c.Doc;
            string regPath = Str(c.Args, "registry_tsv", null), specPath = Str(c.Args, "spec_json", null);
            Dictionary<string, RegRow> reg = null; string regSource = null;
            if (regPath != null) { reg = LoadRegistryTsv(regPath); regSource = regPath; }
            else if (specPath != null) { reg = LoadSpecJson(specPath); regSource = specPath; }

            var sts = new FilteredElementCollector(doc).OfClass(typeof(MEPSystemType)).Cast<MEPSystemType>().OrderBy(s => s.Name, StringComparer.Ordinal).ToList();
            var mats = new FilteredElementCollector(doc).OfClass(typeof(Material)).Cast<Material>().ToDictionary(m => m.Id, m => m);
            var issues = new Dictionary<string, List<string>>();
            Action<string, string> ghi = (k, s) => { List<string> l; if (!issues.TryGetValue(k, out l)) issues[k] = l = new List<string>(); l.Add(s); };

            var rows = new JArray();
            int okInternal = 0, okRegistry = 0;
            var seen = new HashSet<string>(StringComparer.Ordinal);
            foreach (var s in sts)
            {
                string abb = SafeAbb(s);
                Color lc = SafeColor(s);
                string col = Hex(lc);
                Material m = null; try { if (s.MaterialId != null && s.MaterialId != ElementId.InvalidElementId) mats.TryGetValue(s.MaterialId, out m); } catch { }
                string matName = m != null ? m.Name : null, matCol = m != null ? Hex(m.Color) : "-";
                bool good = true;
                if (col == "-") { ghi("A không có màu nét", s.Name); good = false; }
                if (m == null) { ghi("B không gán vật liệu", s.Name); good = false; }
                else if (matName != SpecRules.ExpectedMaterialName(s.Name)) { ghi("C vật liệu sai tên", s.Name + ": '" + matName + "' ≠ " + SpecRules.ExpectedMaterialName(s.Name)); good = false; }
                else if (col != "-" && !string.Equals(matCol, col, StringComparison.OrdinalIgnoreCase)) { ghi("D màu vật liệu ≠ màu nét", s.Name + ": VL " + matCol + " · nét " + col); good = false; }
                if (abb == "") { ghi("E trống mã viết tắt", s.Name); good = false; }
                if (good) okInternal++;

                var row = new JObject { ["system_type"] = s.Name, ["id"] = IdVal(s.Id), ["abbreviation"] = abb, ["hex"] = col, ["material"] = matName, ["material_hex"] = matCol, ["internal_ok"] = good };
                if (reg != null)
                {
                    seen.Add(s.Name);
                    RegRow r;
                    if (!reg.TryGetValue(s.Name, out r)) { ghi("1 Hệ có trong model, KHÔNG có trong registry", s.Name + " [" + abb + "] " + col); row["registry"] = "missing"; }
                    else
                    {
                        bool rg = true;
                        if (!string.Equals(abb, r.Code, StringComparison.OrdinalIgnoreCase)) { ghi("3 Mã viết tắt lệch", s.Name + ": model '" + abb + "' ≠ registry '" + r.Code + "'"); rg = false; }
                        if (r.Hex.StartsWith("#") && !string.Equals(col, r.Hex, StringComparison.OrdinalIgnoreCase)) { ghi("4 Màu nét lệch", s.Name + ": model " + col + " ≠ registry " + r.Hex); rg = false; }
                        if (!string.IsNullOrEmpty(r.Material) && matName != r.Material) { ghi("5 Vật liệu lệch registry", s.Name + ": '" + (matName ?? "(không có)") + "' ≠ '" + r.Material + "'"); rg = false; }
                        row["registry"] = rg ? "match" : "mismatch";
                        if (rg) okRegistry++;
                    }
                }
                rows.Add(row);
            }
            if (reg != null)
                foreach (var kv in reg) if (kv.Value.InTemplate && !seen.Contains(kv.Key)) ghi("2 Registry in_template, model KHÔNG có", kv.Key + " [" + kv.Value.Code + "] " + kv.Value.Hex);

            // mã viết tắt trùng (filter bắt theo mã) — LỖI; màu trùng — cảnh báo
            foreach (var g in sts.Where(x => !string.IsNullOrEmpty(SafeAbb(x))).GroupBy(x => SafeAbb(x).ToUpperInvariant()).Where(g => g.Count() > 1))
                ghi("7 Mã trùng trong model", g.Key + ": " + string.Join(", ", g.Select(x => x.Name)));
            var dupColor = sts.Where(x => Hex(SafeColor(x)) != "-").GroupBy(x => Hex(SafeColor(x))).Where(g => g.Count() > 1)
                .Select(g => g.Key + " ← " + string.Join(", ", g.Select(x => x.Name))).ToList();

            // line style legend (subcategory OST_Lines tên = mã) phải có và cùng màu hệ
            var lsAlias = new Dictionary<string, string> { { "CHWS", "CHS" }, { "CHWR", "CHR" }, { "CWS", "CDS" }, { "CWR", "CDR" } };
            var lineSub = new Dictionary<string, Category>(StringComparer.OrdinalIgnoreCase);
            try { foreach (Category cat in doc.Settings.Categories.get_Item(BuiltInCategory.OST_Lines).SubCategories) lineSub[cat.Name] = cat; } catch { }
            foreach (var s in sts.Where(x => !string.IsNullOrEmpty(SafeAbb(x))))
            {
                string abb = SafeAbb(s);
                string key = lsAlias.ContainsKey(abb) && !lineSub.ContainsKey(abb) ? lsAlias[abb] : abb;
                Category lcat;
                if (!lineSub.TryGetValue(key, out lcat)) ghi("8 Thiếu line style legend theo mã", abb + " (" + s.Name + ")");
                else if (!string.Equals(Hex(lcat.LineColor), Hex(SafeColor(s)), StringComparison.OrdinalIgnoreCase)) ghi("9 Màu line style legend ≠ màu hệ", abb + ": nét " + Hex(lcat.LineColor) + " · hệ " + Hex(SafeColor(s)));
            }

            var issuesJson = new JObject();
            foreach (var kv in issues.OrderBy(k => k.Key, StringComparer.Ordinal))
                issuesJson[kv.Key] = new JObject { ["count"] = kv.Value.Count, ["items"] = new JArray(kv.Value.Take(limit)) };
            int errorCount = issues.Values.Sum(l => l.Count);
            var o = new JObject
            {
                ["ok"] = true, ["system_types"] = sts.Count, ["internal_ok"] = okInternal, ["errors"] = errorCount,
                ["duplicate_colors"] = new JArray(dupColor.Take(limit)), ["duplicate_colors_count"] = dupColor.Count,
                ["issues"] = issuesJson, ["systems"] = rows
            };
            if (reg != null) { o["registry"] = new JObject { ["source"] = regSource, ["rows"] = reg.Count, ["in_template"] = reg.Values.Count(r => r.InTemplate), ["match"] = okRegistry }; }
            c.Messages.Add("Model: " + sts.Count + " hệ · đủ 5 điều nội bộ: " + okInternal + " · dòng lỗi: " + errorCount + " · trùng màu (cảnh báo): " + dupColor.Count);
            return o;
        }

        private static string SafeAbb(MEPSystemType s) { try { return s.Abbreviation ?? ""; } catch { return ""; } }
        private static Color SafeColor(MEPSystemType s) { try { return s.LineColor; } catch { return null; } }

        // ── Ghi: bộ chặn hộp thoại + phân loại worksharing ───────────────────────────────────

        /// <summary>
        /// Nuốt cảnh báo, ghi lại lỗi và yêu cầu ROLLBACK thay vì hiện hộp thoại khi Commit gặp lỗi.
        /// Gắn vào Transaction qua FailureHandlingOptions trước khi Commit.
        /// </summary>
        private sealed class SilentFailures : IFailuresPreprocessor
        {
            public readonly List<string> Messages = new List<string>();
            public bool HadError;

            public FailureProcessingResult PreprocessFailures(FailuresAccessor fa)
            {
                foreach (var f in fa.GetFailureMessages())
                {
                    string text;
                    try { text = f.GetDescriptionText(); } catch { text = f.GetFailureDefinitionId().Guid.ToString(); }
                    FailureSeverity sev = FailureSeverity.Error;
                    try { sev = f.GetSeverity(); } catch { }
                    if (sev == FailureSeverity.Warning)
                    {
                        Messages.Add("warning: " + text);
                        try { fa.DeleteWarning(f); } catch { }
                    }
                    else { HadError = true; Messages.Add("error: " + text); }
                }
                return HadError ? FailureProcessingResult.ProceedWithRollBack : FailureProcessingResult.Continue;
            }
        }

        private static SilentFailures Arm(Transaction tx)
        {
            var pre = new SilentFailures();
            var fho = tx.GetFailureHandlingOptions();
            fho.SetFailuresPreprocessor(pre);
            fho.SetClearAfterRollback(true);
            fho.SetDelayedMiniWarnings(true);
            tx.SetFailureHandlingOptions(fho);
            return pre;
        }

        /// <summary>true = người khác đang giữ phần tử (workshared); chỉ hỏi khi tài liệu workshared.</summary>
        private static bool OwnedByOthers(Document doc, ElementId id)
        {
            if (!doc.IsWorkshared) return false;
            try { return WorksharingUtils.GetCheckoutStatus(doc, id) == CheckoutStatus.OwnedByOtherUser; }
            catch { return true; }   // không đọc được trạng thái ⇒ coi như không được ghi
        }

        /// <summary>Trạng thái ghi được của một tham số chuỗi trên view, KHÔNG mở giao dịch.</summary>
        private static string Classify(Document doc, View view, Parameter p)
        {
            if (p == null) return "no_param";
            if (OwnedByOthers(doc, view.Id)) return "owned_by_others";
            if (p.IsReadOnly) return "locked";          // view template khoá
            if (p.StorageType != StorageType.String) return "not_string";
            return "planned";
        }

        // ── browser_plan (đọc) / browser_rebuild (ghi) ──────────────────────────────────────

        private sealed class Change
        {
            public View View; public ViewFacts Facts; public string Parameter; public string From, To, Reason;
            public string Status = "planned";   // planned | locked | no_param | not_string | owned_by_others | applied | rolled_back | error: …
        }

        private static string TargetValue(ViewTarget t, string param)
        {
            switch (param)
            {
                case SpecRules.ParamStage: return t.Stage;
                case SpecRules.ParamType: return t.Type;
                case SpecRules.ParamCategory: return t.Category;
                case SpecRules.ParamLevel: return t.Level;
                default: return null;
            }
        }

        private static string CurrentValue(ViewFacts f, string param)
        {
            switch (param)
            {
                case SpecRules.ParamStage: return f.Stage;
                case SpecRules.ParamType: return f.Type;
                case SpecRules.ParamCategory: return f.Category;
                case SpecRules.ParamLevel: return f.Level;
                default: return null;
            }
        }

        private static string ReasonFor(ViewTarget t, string param)
        {
            string key = param == SpecRules.ParamStage ? "stage:" : param == SpecRules.ParamType ? "type:" : param == SpecRules.ParamCategory ? "category:" : "level:";
            var own = t.Reasons.Where(r => r.StartsWith(key, StringComparison.Ordinal)).Select(r => r.Substring(key.Length).Trim());
            var pair = t.Reasons.Where(r => r.StartsWith("type/category:", StringComparison.Ordinal) && (param == SpecRules.ParamType || param == SpecRules.ParamCategory))
                                .Select(r => r.Substring("type/category:".Length).Trim());
            return string.Join(" ; ", own.Concat(pair));
        }

        private static JObject RebuildCore(Ctx c, bool forceDryRun)
        {
            bool dryRun = forceDryRun || Bool(c.Args, "dry_run", true);
            bool onlyMissing = Bool(c.Args, "only_missing", false);
            string scope = Str(c.Args, "scope", "all").ToLowerInvariant();
            int planLimit = Limit(c.Args, "plan_limit", DefaultRowLimit, 50000);
            int viewLimit = forceDryRun ? MaxViewsPerRun : (int)NumIn(c.Args, "limit", DefaultViewLimit, 1, MaxViewsPerRun);

            var all = TreeViews(c.Doc);
            var allFacts = all.Select(v => Facts(c.Doc, v)).ToList();
            var byId = all.ToDictionary(v => IdVal(v.Id), v => v);
            var targets = SpecRules.ComputeTargets(allFacts);   // tính trên CẢ cây để L6 ghép được cặp _EX

            HashSet<long> inScope;
            var idsNotFound = new JArray();
            if (scope == "all") inScope = new HashSet<long>(byId.Keys);
            else if (scope == "active")
            {
                if (c.View == null) throw new ApiError("no_view", "Không có view đang mở.");
                long vid = IdVal(c.View.Id);
                if (!byId.ContainsKey(vid)) throw new ApiError("not_in_tree", "View đang mở '" + c.View.Name + "' không thuộc cây Views (legend / schedule / sheet).");
                inScope = new HashSet<long> { vid };
            }
            else if (scope == "ids")
            {
                var ids = LongList(c.Args, "view_ids");
                if (ids.Count == 0) throw new ApiError("bad_argument", "scope=ids cần view_ids.");
                inScope = new HashSet<long>(ids.Where(byId.ContainsKey));
                foreach (var id in ids.Where(i => !byId.ContainsKey(i)).Distinct()) idsNotFound.Add(id);
                if (inScope.Count == 0) throw new ApiError("not_found", "Không id nào trong view_ids là view thuộc cây: " + string.Join(", ", ids));
            }
            else throw new ApiError("bad_argument", "'scope' phải là all | active | ids.");

            // ── Lập kế hoạch + phân loại (không giao dịch) ──
            var changes = new List<Change>();
            var unresolved = new JArray();
            int unresolvedCount = 0, viewsScanned = 0;
            foreach (var f in allFacts)
            {
                if (!inScope.Contains(f.Id)) continue;
                viewsScanned++;
                var t = targets[f.Id];
                if (t.Unresolved.Count > 0)
                {
                    unresolvedCount++;
                    if (unresolved.Count < planLimit) unresolved.Add(new JObject { ["view_id"] = f.Id, ["view"] = f.Name, ["parameters"] = new JArray(t.Unresolved), ["template"] = f.TemplateName, ["kind"] = f.Kind.ToString() });
                }
                var view = byId[f.Id];
                foreach (var pn in SpecRules.TreeParameters)
                {
                    string to = TargetValue(t, pn);
                    if (to == null) continue;                       // không suy được ⇒ không đoán
                    string from = CurrentValue(f, pn);
                    if (from == null) continue;                     // view không có tham số: không có gì để ghi, không tính là thay đổi
                    if (onlyMissing && from != "") continue;
                    if (from == to) continue;
                    var ch = new Change { View = view, Facts = f, Parameter = pn, From = from, To = to, Reason = ReasonFor(t, pn) };
                    ch.Status = Classify(c.Doc, view, view.LookupParameter(pn));
                    changes.Add(ch);
                }
            }
            var planned = changes.Where(x => x.Status == "planned").ToList();
            int locked = changes.Count(x => x.Status == "locked");
            int notString = changes.Count(x => x.Status == "not_string");
            int noParam = changes.Count(x => x.Status == "no_param");
            int ownedByOthers = changes.Count(x => x.Status == "owned_by_others");
            int viewsToWrite = planned.Select(x => x.Facts.Id).Distinct().Count();

            var o = new JObject
            {
                ["ok"] = true, ["dry_run"] = dryRun, ["scope"] = scope, ["only_missing"] = onlyMissing,
                ["views_in_tree"] = all.Count, ["views_scanned"] = viewsScanned, ["ids_not_found"] = idsNotFound,
                ["changes"] = changes.Count, ["will_apply"] = planned.Count, ["views_to_write"] = viewsToWrite, ["view_limit"] = viewLimit,
                ["skipped_locked"] = locked, ["skipped_no_param"] = noParam, ["skipped_not_string"] = notString, ["owned_by_others"] = ownedByOthers,
                ["unresolved_views"] = unresolvedCount, ["unresolved"] = unresolved,
                ["applied"] = 0, ["errors_count"] = 0, ["transaction"] = dryRun ? "dry_run" : "no_changes"
            };
            var byParam = new JObject();
            foreach (var g in changes.GroupBy(x => x.Parameter)) byParam[g.Key] = g.Count();
            o["changes_by_parameter"] = byParam;

            // ── Ghi ──
            if (!dryRun && planned.Count > 0)
            {
                if (viewsToWrite > viewLimit)
                {
                    SetFail(o, "too_many_views", "Kế hoạch ghi chạm " + viewsToWrite + " view, vượt trần limit=" + viewLimit + " (trần cứng " + MaxViewsPerRun + "). Không ghi gì; thu hẹp scope hoặc nâng limit.");
                }
                else
                {
                    int applied = 0, errors = 0;
                    var failures = new List<string>();
                    using (var tx = new Transaction(c.Doc, "LPOpenBIM Spec-template · browser_rebuild"))
                    {
                        if (tx.Start() != TransactionStatus.Started) throw new ApiError("transaction_failed", "Không mở được Transaction (tài liệu đang bận hoặc đang có giao dịch khác).");
                        var pre = Arm(tx);
                        foreach (var ch in planned)
                        {
                            try
                            {
                                var p = ch.View.LookupParameter(ch.Parameter);
                                if (p == null || p.IsReadOnly) { ch.Status = p == null ? "no_param" : "locked"; errors++; failures.Add(ch.Facts.Name + "/" + ch.Parameter + ": đổi trạng thái giữa lúc lập kế hoạch và lúc ghi"); continue; }
                                if (!p.Set(ch.To)) { ch.Status = "error: Set trả false"; errors++; failures.Add(ch.Facts.Name + "/" + ch.Parameter + ": Parameter.Set trả false"); continue; }
                                ch.Status = "applied"; applied++;
                            }
                            catch (Exception e) { ch.Status = "error: " + e.Message; errors++; failures.Add(ch.Facts.Name + "/" + ch.Parameter + ": " + e.Message); }
                        }
                        if (errors > 0)
                        {
                            tx.RollBack();
                            foreach (var ch in planned) if (ch.Status == "applied") ch.Status = "rolled_back";
                            o["transaction"] = "RolledBack";
                            o["applied"] = 0; o["errors_count"] = errors; o["failures"] = new JArray(failures.Take(50));
                            SetFail(o, "write_failed", errors + " dòng ghi hỏng ⇒ đã rollback cả lô, không giữ thay đổi nào.");
                        }
                        else
                        {
                            var st = tx.Commit();
                            o["transaction"] = st.ToString();
                            if (st != TransactionStatus.Committed)
                            {
                                foreach (var ch in planned) if (ch.Status == "applied") ch.Status = "rolled_back";
                                o["applied"] = 0; o["errors_count"] = pre.Messages.Count(m => m.StartsWith("error:"));
                                o["failures"] = new JArray(pre.Messages.Take(50));
                                SetFail(o, "transaction_failed", "Commit trả " + st + " — Revit báo lỗi lúc commit, đã rollback: " + string.Join(" | ", pre.Messages.Take(5)));
                            }
                            else
                            {
                                o["applied"] = applied;
                                if (pre.Messages.Count > 0) o["warnings_suppressed"] = new JArray(pre.Messages.Take(50));
                            }
                        }
                    }
                }
            }

            var plan = new JArray();
            foreach (var ch in changes.Take(planLimit))
                plan.Add(new JObject
                {
                    ["view_id"] = ch.Facts.Id, ["view"] = ch.Facts.Name, ["kind"] = ch.Facts.Kind.ToString(), ["template"] = ch.Facts.TemplateName,
                    ["parameter"] = ch.Parameter, ["from"] = ch.From, ["to"] = ch.To, ["reason"] = ch.Reason, ["status"] = ch.Status
                });
            o["plan"] = plan;
            if (changes.Count > planLimit) o["truncated"] = true;
            string head = dryRun ? "Kế hoạch" : "Ghi";
            c.Messages.Add(head + ": " + changes.Count + " dòng trên " + changes.Select(x => x.Facts.Id).Distinct().Count() + " view · ghi được " + planned.Count
                           + " · bị VT khoá " + locked + " · người khác giữ " + ownedByOthers + " · " + unresolvedCount + " view cần người chốt"
                           + (dryRun ? "" : " · applied " + o["applied"] + " · transaction " + o["transaction"]));
            return o;
        }

        private static JObject OpViewSetParams(Ctx c)
        {
            string key = Str(c.Args, "view", null);
            if (key == null) throw new ApiError("bad_argument", "Thiếu 'view' (tên hoặc ElementId).");
            var v = ResolveView(c, key, true);
            bool force = Bool(c.Args, "force", false);
            var wanted = new List<KeyValuePair<string, string>>();
            string stage = Str(c.Args, "stage", null), type = Str(c.Args, "type", null), cat = Str(c.Args, "category", null), lvl = Str(c.Args, "level", null);
            if (stage != null) { if (!force && !SpecRules.Stages.Contains(stage)) throw new ApiError("bad_argument", "'stage' phải là " + string.Join(" | ", SpecRules.Stages) + " (hoặc force=true)."); wanted.Add(new KeyValuePair<string, string>(SpecRules.ParamStage, stage)); }
            if (type != null) { if (!force && !SpecRules.Types.Contains(type)) throw new ApiError("bad_argument", "'type' phải là " + string.Join(" | ", SpecRules.Types) + " (hoặc force=true)."); wanted.Add(new KeyValuePair<string, string>(SpecRules.ParamType, type)); }
            if (cat != null) wanted.Add(new KeyValuePair<string, string>(SpecRules.ParamCategory, cat));
            if (lvl != null) wanted.Add(new KeyValuePair<string, string>(SpecRules.ParamLevel, lvl));
            if (wanted.Count == 0) throw new ApiError("bad_argument", "Truyền ít nhất một trong stage / type / category / level.");

            // ── Phân loại trước, KHÔNG giao dịch ──
            var results = new JArray();
            var todo = new List<KeyValuePair<Parameter, string>>();
            var blockers = new List<string>();
            int unchanged = 0;
            foreach (var kv in wanted)
            {
                var p = v.LookupParameter(kv.Key);
                var r = new JObject { ["parameter"] = kv.Key, ["to"] = kv.Value };
                string from = p != null ? (p.AsString() ?? "") : null;
                if (from != null) r["from"] = from;
                string status = from != null && from == kv.Value ? "unchanged" : Classify(c.Doc, v, p);
                r["status"] = status;
                if (status == "unchanged") unchanged++;
                else if (status == "planned") todo.Add(new KeyValuePair<Parameter, string>(p, kv.Value));
                else blockers.Add(kv.Key + ": " + status);
                results.Add(r);
            }
            var o = new JObject { ["ok"] = true, ["view_id"] = IdVal(v.Id), ["view_name"] = v.Name, ["view_type"] = v.ViewType.ToString(), ["applied"] = 0, ["unchanged"] = unchanged, ["errors_count"] = 0, ["results"] = results };
            if (blockers.Count > 0)
            {
                o["transaction"] = "no_changes";
                SetFail(o, "not_writable", "Không ghi gì: " + string.Join(" · ", blockers) + " (locked = view template khoá; no_param = view không có tham số; owned_by_others = người khác giữ).");
                return o;
            }
            if (todo.Count == 0) { o["transaction"] = "no_changes"; c.Messages.Add("Mọi tham số đã đúng giá trị, không mở giao dịch."); return o; }

            int applied = 0, errors = 0;
            var failures = new List<string>();
            using (var tx = new Transaction(c.Doc, "LPOpenBIM Spec-template · view_set_params"))
            {
                if (tx.Start() != TransactionStatus.Started) throw new ApiError("transaction_failed", "Không mở được Transaction.");
                var pre = Arm(tx);
                foreach (var kv in todo)
                {
                    try
                    {
                        if (!kv.Key.Set(kv.Value)) { errors++; failures.Add(kv.Key.Definition.Name + ": Parameter.Set trả false"); continue; }
                        applied++;
                    }
                    catch (Exception e) { errors++; failures.Add(kv.Key.Definition.Name + ": " + e.Message); }
                }
                if (errors > 0)
                {
                    tx.RollBack();
                    o["transaction"] = "RolledBack"; o["errors_count"] = errors; o["failures"] = new JArray(failures);
                    SetFail(o, "write_failed", errors + " tham số ghi hỏng ⇒ đã rollback, không giữ thay đổi nào.");
                    return o;
                }
                var st = tx.Commit();
                o["transaction"] = st.ToString();
                if (st != TransactionStatus.Committed)
                {
                    o["errors_count"] = pre.Messages.Count(m => m.StartsWith("error:")); o["failures"] = new JArray(pre.Messages);
                    SetFail(o, "transaction_failed", "Commit trả " + st + " — đã rollback: " + string.Join(" | ", pre.Messages.Take(5)));
                    return o;
                }
                if (pre.Messages.Count > 0) o["warnings_suppressed"] = new JArray(pre.Messages);
            }
            foreach (JObject r in results) if ((string)r["status"] == "planned") r["status"] = "applied";
            o["applied"] = applied;
            c.Messages.Add("Đã ghi " + applied + " tham số · không đổi " + unchanged + " trên view '" + v.Name + "'");
            return o;
        }
    }
}
