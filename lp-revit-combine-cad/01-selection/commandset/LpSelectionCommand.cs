using System;
using System.Collections.Concurrent;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Threading;
using Autodesk.Revit.UI;
using Newtonsoft.Json.Linq;
using RevitMCPSDK.API.Interfaces;

namespace LPOpenBIM.CombineCad
{
    // ═══════════════════════════════════════════════════════════════════════════════════════
    //  Command set của LPOpenBIM cho revit-mcp-plugin (cổng 8080) — 2026-12-28.
    //
    //  Một lệnh `lp_selection` nhận {op, args, allow_write} và chuyển cho lõi
    //  LPOpenBIM.Selection.Api.SelectionApi. File này KHÔNG chứa logic Selection:
    //  nó chỉ (1) tìm lõi, (2) đưa việc sang luồng Revit bằng ExternalEvent, (3) chờ kết quả.
    //
    //  Tìm lõi theo thứ tự:
    //    1. Selection.dll đã nạp trong Revit mà có lớp SelectionApi (bản cài mới).
    //    2. core\Selection.dll nằm cạnh file này (bản mang theo, dùng khi bản cài còn cũ).
    //
    //  ⚠ Thao tác GHI chỉ chạy khi yêu cầu có allow_write=true. Đây là chốt chống gọi nhầm,
    //    không phải ranh giới bảo mật (plugin 8080 vốn đã có send_code_to_revit).
    // ═══════════════════════════════════════════════════════════════════════════════════════
    public class LpSelectionCommand : IRevitCommand
    {
        private const string CoreTypeName = "LPOpenBIM.Selection.Api.SelectionApi";
        private const int DefaultTimeoutMs = 120000;

        private readonly UIApplication _uiApp;
        private readonly Pump _pump;
        private readonly ExternalEvent _event;

        public string CommandName { get { return "lp_selection"; } }

        public LpSelectionCommand(UIApplication uiApp)
        {
            _uiApp = uiApp;
            _pump = new Pump();
            _event = ExternalEvent.Create(_pump);
        }

        public object Execute(JObject parameters, string requestId)
        {
            parameters = parameters ?? new JObject();
            string op = ((string)parameters["op"] ?? "catalog").Trim().ToLowerInvariant();
            // args sai dạng (chuỗi / mảng) KHÔNG được âm thầm coi là {}: lệnh ghi sẽ rơi về "vùng đang chọn".
            var argsTok = parameters["args"];
            if (argsTok != null && argsTok.Type != JTokenType.Null && !(argsTok is JObject))
                return Loi(op, "bad_argument", "'args' phải là JSON object, không phải " + argsTok.Type + ".");
            var args = argsTok as JObject ?? new JObject();
            bool allowWrite = parameters["allow_write"] != null && parameters["allow_write"].Type == JTokenType.Boolean
                              && (bool)parameters["allow_write"];
            int timeoutMs = DefaultTimeoutMs;
            if (parameters["timeout_ms"] != null) int.TryParse(parameters["timeout_ms"].ToString(), out timeoutMs);
            if (timeoutMs < 1000) timeoutMs = 1000;

            Core core;
            try { core = Core.Resolve(); }
            catch (Exception e) { return Loi(op, "core_missing", e.Message); }

            if (op == "catalog")   // không chạm Revit
            {
                var cat = JObject.Parse(core.Catalog());
                cat["core"] = core.Source;
                return cat;
            }

            if (core.IsWrite(op) && !allowWrite)
                return Loi(op, "write_disabled",
                    "Thao tác '" + op + "' có sửa vùng chọn / view / mô hình. Gọi lại với allow_write=true " +
                    "(CLI: thêm --allow-write).");

            var job = new Job { Op = op, ArgsJson = args.ToString(Newtonsoft.Json.Formatting.None), Core = core };
            _pump.Queue.Enqueue(job);
            _event.Raise();

            if (!job.Done.Wait(timeoutMs))
            {
                // Chưa tới lượt thì rút khỏi hàng (an toàn gọi lại); đã chạy thì nói thật.
                bool cancelled = Interlocked.CompareExchange(ref job.State, Job.Cancelled, Job.Waiting) == Job.Waiting;
                return Loi(op, "timeout", cancelled
                    ? "Revit không rảnh trong " + (timeoutMs / 1000) + " s — việc CHƯA chạy, gọi lại an toàn."
                    : "Việc đã bắt đầu trên luồng Revit nhưng chưa xong sau " + (timeoutMs / 1000) +
                      " s — kiểm tra mô hình trước khi gọi lại.");
            }
            try { return JObject.Parse(job.ResultJson); }
            catch (Exception e) { return Loi(op, "bad_result", e.Message); }
        }

        private static JObject Loi(string op, string code, string message)
        {
            return new JObject
            {
                ["ok"] = false, ["op"] = op,
                ["error"] = new JObject { ["code"] = code, ["message"] = message ?? "" }
            };
        }

        private sealed class Job
        {
            public const int Waiting = 0, Running = 1, Cancelled = 2;
            public int State;
            public string Op, ArgsJson, ResultJson;
            public Core Core;
            public readonly ManualResetEventSlim Done = new ManualResetEventSlim(false);
        }

        private sealed class Pump : IExternalEventHandler
        {
            public readonly ConcurrentQueue<Job> Queue = new ConcurrentQueue<Job>();

            public void Execute(UIApplication app)
            {
                Job job;
                while (Queue.TryDequeue(out job))
                {
                    if (Interlocked.CompareExchange(ref job.State, Job.Running, Job.Waiting) != Job.Waiting) continue;
                    try { job.ResultJson = job.Core.Invoke(app, job.Op, job.ArgsJson); }
                    catch (Exception e)
                    {
                        var inner = e is TargetInvocationException && e.InnerException != null ? e.InnerException : e;
                        job.ResultJson = Loi(job.Op, "exception", inner.GetType().Name + ": " + inner.Message).ToString();
                    }
                    finally { job.Done.Set(); }
                }
            }

            public string GetName() { return "LPOpenBIM.CombineCad.LpSelectionCommand"; }
        }

        /// <summary>Cầu reflection tới SelectionApi — chỉ string vào, string ra.</summary>
        private sealed class Core
        {
            private static readonly object _gate = new object();
            private static Core _cached;
            private static bool _resolverHooked;

            private MethodInfo _catalog, _invoke, _isWrite;
            public string Source;

            public string Catalog() { return (string)_catalog.Invoke(null, null); }
            public bool IsWrite(string op) { return (bool)_isWrite.Invoke(null, new object[] { op }); }
            public string Invoke(UIApplication app, string op, string argsJson)
            {
                return (string)_invoke.Invoke(null, new object[] { app, op, argsJson });
            }

            public static Core Resolve()
            {
                lock (_gate)
                {
                    if (_cached != null) return _cached;

                    // Nạp bản mang theo mới nhất (nếu có) TRƯỚC khi chọn: thư mục core* cạnh file này,
                    // mỗi bản một thư mục riêng vì Revit khoá tệp đã nạp (không ghi đè được khi đang chạy).
                    string here = Path.GetDirectoryName(Assembly.GetExecutingAssembly().Location);
                    string sidecar = NewestSidecar(here);
                    if (sidecar != null)
                    {
                        HookResolver(here, Path.GetDirectoryName(sidecar));
                        try { Assembly.LoadFile(sidecar); } catch { /* hỏng thì dùng bản đã nạp */ }
                    }

                    // Có thể có nhiều Selection.dll trong tiến trình (bản cài + bản mang theo):
                    // lấy bản có SelectionApi với ApiVersion cao nhất.
                    // Cùng ApiVersion thì lấy tệp ghi SAU (bản vừa build lại mà chưa tăng số vẫn có hiệu lực).
                    Type t = null; string source = null; Version best = null; DateTime bestTime = DateTime.MinValue;
                    foreach (var a in AppDomain.CurrentDomain.GetAssemblies())
                    {
                        try
                        {
                            if (!string.Equals(a.GetName().Name, "Selection", StringComparison.OrdinalIgnoreCase)) continue;
                            var found = a.GetType(CoreTypeName, false);
                            if (found == null) continue;
                            var v = ApiVersionOf(found);
                            string loc = SafeLocation(a);
                            DateTime w = !string.IsNullOrEmpty(loc) && File.Exists(loc) ? File.GetLastWriteTimeUtc(loc) : DateTime.MinValue;
                            if (best == null || v > best || (v == best && w > bestTime))
                            { best = v; bestTime = w; t = found; source = loc + " api " + v; }
                        }
                        catch { /* một bản hỏng (thiếu thư viện) không được làm mất bản tốt */ }
                    }

                    if (t == null)
                        throw new FileNotFoundException(
                            "Không tìm thấy lõi SelectionApi: Selection.dll đang cài chưa có lớp này, và không có " +
                            Path.Combine(here, "core*", "Selection.dll"));

                    var c = new Core { Source = source };
                    c._catalog = t.GetMethod("Catalog", BindingFlags.Public | BindingFlags.Static);
                    c._isWrite = t.GetMethod("IsWrite", BindingFlags.Public | BindingFlags.Static);
                    c._invoke = t.GetMethod("Invoke", BindingFlags.Public | BindingFlags.Static);
                    if (c._catalog == null || c._isWrite == null || c._invoke == null)
                        throw new MissingMethodException(CoreTypeName + " thiếu Catalog / IsWrite / Invoke.");
                    _cached = c;
                    return c;
                }
            }

            private static string SafeLocation(Assembly a)
            {
                try { return a.Location; } catch { return "(bytes)"; }
            }

            private static Version ApiVersionOf(Type t)
            {
                try
                {
                    var f = t.GetField("ApiVersion", BindingFlags.Public | BindingFlags.Static);
                    Version v;
                    if (f != null && Version.TryParse(Convert.ToString(f.GetRawConstantValue()), out v)) return v;
                }
                catch { }
                return new Version(0, 0);
            }

            /// <summary>Selection.dll mới nhất trong các thư mục core* cạnh file này; không có thì null.</summary>
            private static string NewestSidecar(string here)
            {
                try
                {
                    return Directory.GetDirectories(here, "core*")
                        .Select(d => Path.Combine(d, "Selection.dll"))
                        .Where(File.Exists)
                        .OrderByDescending(File.GetLastWriteTimeUtc)
                        .FirstOrDefault();
                }
                catch { return null; }
            }

            /// <summary>Thư viện đi kèm của lõi (Wpf.Ui…): tìm cạnh lõi rồi tới bundle LPOpenBIM cùng năm.</summary>
            private static void HookResolver(string here, string coreDir)
            {
                if (_resolverHooked) return;
                _resolverHooked = true;
                string year = new DirectoryInfo(here).Name;   // …\LPOpenBIMCombineCad\2022
                string[] dirs =
                {
                    coreDir,
                    Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.CommonApplicationData),
                                 "Autodesk", "ApplicationPlugins", "LPOpenBIM.bundle", "Contents", year)
                };
                AppDomain.CurrentDomain.AssemblyResolve += (s, e) =>
                {
                    string name;
                    try { name = new AssemblyName(e.Name).Name; } catch { return null; }
                    if (name.EndsWith(".resources", StringComparison.OrdinalIgnoreCase)) return null;
                    if (string.Equals(name, "Selection", StringComparison.OrdinalIgnoreCase)) return null;
                    // Revit 2022 nạp cả Newtonsoft 11 lẫn 13 ⇒ ưu tiên đúng tên đầy đủ, rồi mới tới tên ngắn.
                    var all = AppDomain.CurrentDomain.GetAssemblies();
                    var loaded = all.FirstOrDefault(a => string.Equals(a.FullName, e.Name, StringComparison.OrdinalIgnoreCase))
                              ?? all.FirstOrDefault(a => string.Equals(a.GetName().Name, name, StringComparison.OrdinalIgnoreCase));
                    if (loaded != null) return loaded;
                    foreach (var d in dirs)
                    {
                        string p = Path.Combine(d, name + ".dll");
                        if (File.Exists(p)) { try { return Assembly.LoadFrom(p); } catch { } }
                    }
                    return null;
                };
            }
        }
    }
}
