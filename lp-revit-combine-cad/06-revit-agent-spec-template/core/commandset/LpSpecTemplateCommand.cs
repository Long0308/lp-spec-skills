using System;
using System.Collections.Concurrent;
using System.Reflection;
using System.Threading;
using Autodesk.Revit.UI;
using LPOpenBIM.CombineCad.SpecTemplate;
using Newtonsoft.Json.Linq;
using RevitMCPSDK.API.Interfaces;

namespace LPOpenBIM.CombineCad
{
    // ═══════════════════════════════════════════════════════════════════════════════════════
    //  Lệnh gốc `lp_spec_template` cho revit-mcp-plugin (cổng 8080) — module 06.Spec-template.
    //
    //  Nhận {op, args, allow_write, timeout_ms} y như lp_selection và gọi THẲNG SpecTemplateApi
    //  (cùng DLL LpRevitCombineCad.dll, không cần cầu reflection). File này không chứa luật:
    //  nó chỉ (1) kiểm tham số, (2) đưa việc sang luồng Revit bằng ExternalEvent, (3) chờ kết quả.
    //
    //  ⚠ Thao tác GHI chỉ chạy khi yêu cầu có allow_write=true — chốt chống gọi nhầm, không phải
    //    ranh giới bảo mật (plugin 8080 vốn đã có send_code_to_revit).
    // ═══════════════════════════════════════════════════════════════════════════════════════
    public class LpSpecTemplateCommand : IRevitCommand
    {
        private const int DefaultTimeoutMs = 120000;

        private readonly UIApplication _uiApp;
        private readonly Pump _pump;
        private readonly ExternalEvent _event;

        public string CommandName { get { return "lp_spec_template"; } }

        public LpSpecTemplateCommand(UIApplication uiApp)
        {
            _uiApp = uiApp;
            _pump = new Pump();
            _event = ExternalEvent.Create(_pump);
        }

        public object Execute(JObject parameters, string requestId)
        {
            parameters = parameters ?? new JObject();
            string op = ((string)parameters["op"] ?? "catalog").Trim().ToLowerInvariant();
            // args sai dạng (chuỗi / mảng) KHÔNG được âm thầm coi là {}.
            var argsTok = parameters["args"];
            if (argsTok != null && argsTok.Type != JTokenType.Null && !(argsTok is JObject))
                return Loi(op, "bad_argument", "'args' phải là JSON object, không phải " + argsTok.Type + ".");
            var args = argsTok as JObject ?? new JObject();
            bool allowWrite = parameters["allow_write"] != null && parameters["allow_write"].Type == JTokenType.Boolean
                              && (bool)parameters["allow_write"];
            int timeoutMs = DefaultTimeoutMs;
            if (parameters["timeout_ms"] != null) int.TryParse(parameters["timeout_ms"].ToString(), out timeoutMs);
            if (timeoutMs < 1000) timeoutMs = 1000;

            if (op == "catalog")   // không chạm Revit
            {
                var cat = JObject.Parse(SpecTemplateApi.Catalog());
                cat["core"] = Assembly.GetExecutingAssembly().Location + " api " + SpecTemplateApi.ApiVersion;
                return cat;
            }

            if (SpecTemplateApi.IsWrite(op) && !allowWrite)
                return Loi(op, "write_disabled",
                    "Thao tác '" + op + "' có sửa tham số view / mô hình. Gọi lại với allow_write=true (CLI: thêm --allow-write).");

            var job = new Job { Op = op, ArgsJson = args.ToString(Newtonsoft.Json.Formatting.None) };
            _pump.Queue.Enqueue(job);
            _event.Raise();

            if (!job.Done.Wait(timeoutMs))
            {
                // Chưa tới lượt thì rút khỏi hàng (an toàn gọi lại); đã chạy thì nói thật.
                bool cancelled = Interlocked.CompareExchange(ref job.State, Job.Cancelled, Job.Waiting) == Job.Waiting;
                return Loi(op, "timeout", cancelled
                    ? "Revit không rảnh trong " + (timeoutMs / 1000) + " s — việc CHƯA chạy, gọi lại an toàn."
                    : "Việc đã bắt đầu trên luồng Revit nhưng chưa xong sau " + (timeoutMs / 1000) + " s — kiểm tra mô hình trước khi gọi lại.");
            }
            try { return JObject.Parse(job.ResultJson); }
            catch (Exception e) { return Loi(op, "bad_result", e.Message); }
        }

        private static JObject Loi(string op, string code, string message)
        {
            return new JObject
            {
                ["ok"] = false, ["op"] = op, ["module"] = SpecTemplateApi.ModuleName,
                ["error"] = new JObject { ["code"] = code, ["message"] = message ?? "" }
            };
        }

        private sealed class Job
        {
            public const int Waiting = 0, Running = 1, Cancelled = 2;
            public int State;
            public string Op, ArgsJson, ResultJson;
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
                    try { job.ResultJson = SpecTemplateApi.Invoke(app, job.Op, job.ArgsJson); }
                    catch (Exception e)
                    {
                        var inner = e is TargetInvocationException && e.InnerException != null ? e.InnerException : e;
                        job.ResultJson = Loi(job.Op, "exception", inner.GetType().Name + ": " + inner.Message).ToString();
                    }
                    finally { job.Done.Set(); }
                }
            }

            public string GetName() { return "LPOpenBIM.CombineCad.LpSpecTemplateCommand"; }
        }
    }
}
