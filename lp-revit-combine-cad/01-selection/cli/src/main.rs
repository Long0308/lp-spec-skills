//! lp-revit-combine-cad — một tệp chạy: CLI + REST + MCP (stdio và HTTP) cho các lõi LPOpenBIM trong Revit.
//!
//! Module (số cấp trong skill /lp-revit-combine-cad):
//!   01 `selection`      — lệnh gốc `lp_selection`      · REST /v1/selection/<op>      · MCP tool selection_<op>
//!   06 `spec_template`  — lệnh gốc `lp_spec_template`  · REST /v1/spec_template/<op>  · MCP tool spec_template_<op>
//!
//! Đường tới Revit, thử theo thứ tự (nhanh nhất trước):
//!   1. lp-host   : máy chủ MCP của AI-Connector (8085–8088), tool `lp_sel_<op>` — CHỈ selection
//!   2. plugin    : command set LPOpenBIMCombineCad của revit-mcp-plugin (8080), lệnh gốc của từng module
//!   3. send-code : `send_code_to_revit` của plugin 8080 + đoạn nạp lõi Selection.dll. CHỈ selection và
//!                  CHỈ thao tác đọc, vì plugin bọc sẵn một Transaction quanh mã gửi vào.
//!   Module spec_template chỉ có đường plugin (lõi nằm trong chính LpRevitCombineCad.dll).
//!
//! Mọi cổng chỉ nghe/nối 127.0.0.1.

use serde_json::{json, Value};
use std::collections::HashMap;
use std::io::{self, BufRead, Read, Write};
use std::net::{SocketAddr, TcpListener, TcpStream};
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant};

const VERSION: &str = env!("CARGO_PKG_VERSION");
const MCP_PROTOCOL: &str = "2025-06-18";
const SEND_CODE_MAX_ARGS: usize = 5000; // plugin 8080 treo khi mã gửi vào vượt ~8 KB

#[derive(Clone, Copy, PartialEq, Debug)]
enum Via {
    LpHost,
    Plugin,
    SendCode,
}

impl Via {
    fn name(self) -> &'static str {
        match self {
            Via::LpHost => "lp-host",
            Via::Plugin => "plugin",
            Via::SendCode => "send-code",
        }
    }
}

#[derive(Clone, Copy, PartialEq, Eq, Hash, Debug)]
enum Module {
    Selection,
    SpecTemplate,
}

impl Module {
    const ALL: [Module; 2] = [Module::Selection, Module::SpecTemplate];

    fn name(self) -> &'static str {
        match self {
            Module::Selection => "selection",
            Module::SpecTemplate => "spec_template",
        }
    }
    /// Tên lệnh gốc trong command set LPOpenBIMCombineCad (plugin 8080).
    fn plugin_method(self) -> &'static str {
        match self {
            Module::Selection => "lp_selection",
            Module::SpecTemplate => "lp_spec_template",
        }
    }
    fn tool_prefix(self) -> &'static str {
        match self {
            Module::Selection => "selection_",
            Module::SpecTemplate => "spec_template_",
        }
    }
    fn title(self) -> &'static str {
        match self {
            Module::Selection => "01.Selection",
            Module::SpecTemplate => "06.Spec-template",
        }
    }
    fn supports(self, via: Via) -> bool {
        match self {
            Module::Selection => true,
            Module::SpecTemplate => via == Via::Plugin,
        }
    }
    fn parse(s: &str) -> Option<Module> {
        match s.trim().to_lowercase().replace('-', "_").as_str() {
            "selection" | "sel" | "01" => Some(Module::Selection),
            "spec_template" | "spec" | "06" => Some(Module::SpecTemplate),
            _ => None,
        }
    }
    /// `spec_template.status` → (SpecTemplate, "status"); `status` → (Selection, "status").
    fn split_op(s: &str) -> Result<(Module, String), String> {
        if let Some((m, op)) = s.split_once('.') {
            match Module::parse(m) {
                Some(module) => Ok((module, op.to_string())),
                None => Err(format!("Không có module '{m}'. Dùng selection.<op> hoặc spec_template.<op>.")),
            }
        } else {
            Ok((Module::Selection, s.to_string()))
        }
    }
    fn from_tool_name(name: &str) -> (Module, &str) {
        for m in Module::ALL.iter().rev() {
            if let Some(op) = name.strip_prefix(m.tool_prefix()) {
                return (*m, op);
            }
        }
        (Module::Selection, name)
    }
}

struct RpcErr {
    code: i64,
    msg: String,
}

struct Client {
    port: Option<u16>,
    force: Option<Via>,
    allow_write: bool,
    timeout: Duration,
    routes: Mutex<HashMap<Module, (Via, u16)>>,
    catalogs: Mutex<HashMap<Module, Value>>,
}

fn fail(code: &str, msg: impl Into<String>) -> Value {
    json!({"ok": false, "error": {"code": code, "message": msg.into()}})
}

// ── Dây TCP: một JSON-RPC mỗi kết nối, đọc tới khi đủ một JSON ─────────────────────────────

fn rpc(port: u16, method: &str, params: Value, timeout: Duration) -> Result<Value, RpcErr> {
    let net = |m: String| RpcErr { code: -1, msg: m };
    let addr = SocketAddr::from(([127, 0, 0, 1], port));
    let mut s = TcpStream::connect_timeout(&addr, Duration::from_millis(1500))
        .map_err(|e| net(format!("không nối được 127.0.0.1:{port}: {e}")))?;
    s.set_nodelay(true).ok();
    s.set_read_timeout(Some(timeout)).ok();
    let id = format!("lp-{}", std::process::id());
    let req = json!({"jsonrpc": "2.0", "method": method, "params": params, "id": id});
    s.write_all(req.to_string().as_bytes())
        .map_err(|e| net(format!("ghi yêu cầu lỗi: {e}")))?;

    let mut buf: Vec<u8> = Vec::with_capacity(16 * 1024);
    let mut chunk = [0u8; 64 * 1024];
    let parsed: Value = loop {
        match s.read(&mut chunk) {
            Ok(0) => break serde_json::from_slice(&buf)
                .map_err(|e| net(format!("Revit đóng kết nối, phản hồi không phải JSON: {e}")))?,
            Ok(n) => {
                buf.extend_from_slice(&chunk[..n]);
                let last = buf.iter().rev().find(|b| !b.is_ascii_whitespace());
                if matches!(last, Some(b'}') | Some(b']')) {
                    if let Ok(v) = serde_json::from_slice::<Value>(&buf) {
                        break v;
                    }
                }
            }
            Err(e) => return Err(net(format!("chờ Revit quá {} s: {e}", timeout.as_secs()))),
        }
    };
    if let Some(err) = parsed.get("error").filter(|e| !e.is_null()) {
        return Err(RpcErr {
            code: err.get("code").and_then(Value::as_i64).unwrap_or(-32603),
            msg: err.get("message").and_then(Value::as_str).unwrap_or("lỗi không rõ").to_string(),
        });
    }
    Ok(parsed.get("result").cloned().unwrap_or(Value::Null))
}

// ── Đường send-code: đoạn C# nạp lõi rồi gọi SelectionApi.Invoke (chỉ module selection) ────

fn core_base_dir() -> String {
    if let Ok(p) = std::env::var("LP_COMBINE_CORE_DIR") {
        return p;
    }
    // …\Commands\LPOpenBIMCombineCad (bản đã cài) hoặc …\dist\LPOpenBIMCombineCad cạnh tệp chạy.
    let mut cands: Vec<std::path::PathBuf> = Vec::new();
    if let Ok(exe) = std::env::current_exe() {
        for up in exe.ancestors().skip(1).take(6) {
            cands.push(up.join("dist").join("LPOpenBIMCombineCad"));
            cands.push(up.join("LPOpenBIMCombineCad"));
        }
    }
    if let Ok(appdata) = std::env::var("APPDATA") {
        for y in ["2022", "2023", "2024", "2025", "2026"] {
            cands.push(
                std::path::Path::new(&appdata)
                    .join("Autodesk").join("Revit").join("Addins").join(y)
                    .join("revit_mcp_plugin").join("Commands").join("LPOpenBIMCombineCad"),
            );
        }
    }
    cands.into_iter()
        .find(|p| p.is_dir())
        .map(|p| p.to_string_lossy().into_owned())
        .unwrap_or_default()
}

fn send_code_snippet(op: &str, args: &Value) -> String {
    let v = |s: &str| s.replace('"', "\"\""); // chuỗi nguyên văn C#: nháy kép viết đôi
    format!(
        r#"string op = @"{op}"; string args = @"{args}"; string baseDir = @"{base}";
string year = document.Application.VersionNumber;
string yd = System.IO.Path.Combine(baseDir, year); string core = null; System.DateTime ct = System.DateTime.MinValue;
if (System.IO.Directory.Exists(yd))
    foreach (var d in System.IO.Directory.GetDirectories(yd, "core*"))
    {{ string p = System.IO.Path.Combine(d, "Selection.dll"); if (System.IO.File.Exists(p) && System.IO.File.GetLastWriteTimeUtc(p) > ct) {{ ct = System.IO.File.GetLastWriteTimeUtc(p); core = p; }} }}
if (core != null)
{{
    string bundle = @"C:\ProgramData\Autodesk\ApplicationPlugins\LPOpenBIM.bundle\Contents\" + year;
    System.AppDomain.CurrentDomain.AssemblyResolve += (s, e) =>
    {{
        string n = new System.Reflection.AssemblyName(e.Name).Name;
        if (n.EndsWith(".resources") || n == "Selection") return null;
        foreach (var a in System.AppDomain.CurrentDomain.GetAssemblies()) if (a.FullName == e.Name) return a;
        foreach (var a in System.AppDomain.CurrentDomain.GetAssemblies()) if (a.GetName().Name == n) return a;
        string p = System.IO.Path.Combine(bundle, n + ".dll");
        return System.IO.File.Exists(p) ? System.Reflection.Assembly.LoadFrom(p) : null;
    }};
    try {{ System.Reflection.Assembly.LoadFile(core); }} catch {{ }}
}}
System.Type t = null; System.Version best = null;
foreach (var a in System.AppDomain.CurrentDomain.GetAssemblies())
{{
    try
    {{
        if (a.GetName().Name != "Selection") continue;
        var f = a.GetType("LPOpenBIM.Selection.Api.SelectionApi", false); if (f == null) continue;
        System.Version v; System.Version.TryParse(System.Convert.ToString(f.GetField("ApiVersion").GetRawConstantValue()), out v);
        if (v == null) v = new System.Version(0, 0);
        if (best == null || v >= best) {{ best = v; t = f; }}
    }}
    catch {{ }}
}}
if (t == null) return "{{\"ok\":false,\"error\":{{\"code\":\"core_missing\",\"message\":\"Thieu loi Selection.dll cho Revit " + year + "\"}}}}";
var uiapp = new Autodesk.Revit.UI.UIApplication(document.Application);
return (string)t.GetMethod("Invoke").Invoke(null, new object[] {{ uiapp, op, args }});"#,
        op = v(op),
        args = v(&args.to_string()),
        base = v(&core_base_dir())
    )
}

fn via_send_code(port: u16, op: &str, args: &Value, timeout: Duration) -> Value {
    let args_len = args.to_string().len();
    if args_len > SEND_CODE_MAX_ARGS {
        return fail("too_large", format!(
            "Tham số {args_len} byte vượt giới hạn {SEND_CODE_MAX_ARGS} của đường send-code — bật command set LPOpenBIMCombineCad để gọi thẳng."));
    }
    let code = send_code_snippet(op, args);
    let res = match rpc(port, "send_code_to_revit", json!({"code": code, "parameters": []}), timeout) {
        Ok(v) => v,
        Err(e) => return fail("transport", format!("send_code_to_revit: [{}] {}", e.code, e.msg)),
    };
    if res.get("success").and_then(Value::as_bool) == Some(false) {
        let m = res.get("errorMessage").and_then(Value::as_str).unwrap_or("");
        return fail("send_code_failed", m);
    }
    // result = chuỗi JSON của giá trị trả về; giá trị trả về lại là chuỗi JSON của lõi.
    let inner = match res.get("result") {
        Some(Value::String(s)) => serde_json::from_str::<Value>(s).unwrap_or(Value::String(s.clone())),
        Some(other) => other.clone(),
        None => Value::Null,
    };
    match inner {
        Value::String(s) => serde_json::from_str(&s).unwrap_or_else(|_| fail("bad_result", s)),
        v @ Value::Object(_) => v,
        other => fail("bad_result", other.to_string()),
    }
}

// ── Client ─────────────────────────────────────────────────────────────────────────────────

impl Client {
    fn lp_host_port() -> Option<u16> {
        let appdata = std::env::var("APPDATA").ok()?;
        let p = std::path::Path::new(&appdata).join("LPOpenBIM").join("AI").join("mcp-host-port.txt");
        std::fs::read_to_string(p).ok()?.trim().parse().ok()
    }

    fn try_route(&self, module: Module, via: Via, port: u16) -> bool {
        if !module.supports(via) {
            return false;
        }
        let quick = Duration::from_secs(20);
        match via {
            Via::LpHost => rpc(port, "tools/call", json!({"name": "lp_sel_catalog", "arguments": {}}), quick)
                .map(|v| v.get("ops").is_some())
                .unwrap_or(false),
            Via::Plugin => rpc(port, module.plugin_method(), json!({"op": "catalog"}), quick)
                .map(|v| v.get("ops").is_some())
                .unwrap_or(false),
            Via::SendCode => via_send_code(port, "catalog", &json!({}), quick).get("ops").is_some(),
        }
    }

    /// Chọn đường cho một module một lần rồi nhớ. Hỏng giữa chừng thì `invoke` xoá để dò lại.
    fn route(&self, module: Module) -> Result<(Via, u16), String> {
        if let Some(r) = self.routes.lock().unwrap().get(&module) {
            return Ok(*r);
        }
        let mut cands: Vec<(Via, u16)> = Vec::new();
        let plugin_port = self.port.unwrap_or(8080);
        match self.force {
            Some(Via::LpHost) => cands.push((Via::LpHost, self.port.or_else(Self::lp_host_port).unwrap_or(8085))),
            Some(v) => cands.push((v, plugin_port)),
            None => {
                if let Some(p) = self.port.filter(|p| (8085..=8088).contains(p)).or_else(Self::lp_host_port) {
                    cands.push((Via::LpHost, p));
                }
                cands.push((Via::Plugin, plugin_port));
                cands.push((Via::SendCode, plugin_port));
            }
        }
        let supported: Vec<(Via, u16)> = cands.iter().copied().filter(|(v, _)| module.supports(*v)).collect();
        if supported.is_empty() {
            return Err(format!(
                "Module {} chỉ đi được đường plugin (lệnh gốc {} trong command set LPOpenBIMCombineCad, cổng 8080); đường --via đang ép không hỗ trợ.",
                module.name(), module.plugin_method()));
        }
        for (via, port) in supported {
            if self.try_route(module, via, port) {
                self.routes.lock().unwrap().insert(module, (via, port));
                return Ok((via, port));
            }
        }
        Err(match module {
            Module::Selection =>
                "Không tới được lõi Selection trong Revit. Cần một trong ba: (1) bật AI-Connector (8085), \
                 (2) bật Revit MCP Switch và tick command set LPOpenBIMCombineCad (8080), \
                 (3) bật Revit MCP Switch với lệnh send_code_to_revit (8080).".to_string(),
            Module::SpecTemplate =>
                "Không tới được lõi Spec-template trong Revit: cần bật Revit MCP Switch và tick command set \
                 LPOpenBIMCombineCad (lệnh lp_spec_template, cổng 8080).".to_string(),
        })
    }

    fn raw(&self, module: Module, via: Via, port: u16, op: &str, args: &Value) -> Value {
        if !module.supports(via) {
            return fail("module_unsupported_via", format!("Module {} không đi được đường {}.", module.name(), via.name()));
        }
        match via {
            Via::LpHost => match rpc(port, "tools/call", json!({"name": format!("lp_sel_{op}"), "arguments": args}), self.timeout) {
                Ok(v) => v,
                Err(e) => fail(if e.code == -32001 { "write_disabled" } else { "transport" }, e.msg),
            },
            Via::Plugin => match rpc(port, module.plugin_method(), json!({"op": op, "args": args, "allow_write": self.allow_write,
                    "timeout_ms": self.timeout.as_millis().saturating_sub(5000).max(1000) as u64}), self.timeout) {
                Ok(v) => v,
                Err(e) => fail("transport", format!("[{}] {}", e.code, e.msg)),
            },
            Via::SendCode => via_send_code(port, op, args, self.timeout),
        }
    }

    fn catalog(&self, module: Module) -> Result<Value, String> {
        if let Some(c) = self.catalogs.lock().unwrap().get(&module) {
            return Ok(c.clone());
        }
        let (via, port) = self.route(module)?;
        let c = self.raw(module, via, port, "catalog", &json!({}));
        if c.get("ops").is_none() {
            return Err(format!("Không đọc được danh sách thao tác của {}: {c}", module.name()));
        }
        self.catalogs.lock().unwrap().insert(module, c.clone());
        Ok(c)
    }

    fn op_def(&self, module: Module, op: &str) -> Result<Option<Value>, String> {
        Ok(self.catalog(module)?["ops"].as_array()
            .and_then(|a| a.iter().find(|o| o["op"] == op).cloned()))
    }

    fn invoke(&self, module: Module, op: &str, args: &Value) -> Value {
        let empty = json!({});
        let args = if args.is_null() { &empty } else { args };
        if !args.is_object() {
            return fail("bad_argument", "Tham số phải là JSON object.");
        }
        let op = op.trim().to_lowercase();
        let def = match self.op_def(module, &op) {
            Ok(Some(d)) => d,
            Ok(None) => return fail("unknown_op", format!("Không có thao tác '{op}' trong module {}. Xem `ops`.", module.name())),
            Err(e) => return fail("no_revit", e),
        };
        let write = def["write"].as_bool().unwrap_or(true);
        if write && !self.allow_write {
            return fail("write_disabled", format!(
                "'{op}' có sửa vùng chọn / view / mô hình. Chạy lại với --allow-write."));
        }
        let (via, port) = match self.route(module) {
            Ok(r) => r,
            Err(e) => return fail("no_revit", e),
        };
        if write && via == Via::SendCode {
            return fail("write_needs_native", format!(
                "'{op}' là thao tác ghi; đường send-code chỉ đọc được (plugin bọc sẵn Transaction). \
                 Tick command set LPOpenBIMCombineCad trong Revit MCP Settings, hoặc bật AI-Connector."));
        }
        let started = Instant::now();
        let mut res = self.raw(module, via, port, &op, args);
        if res["error"]["code"] == "transport" {
            self.routes.lock().unwrap().remove(&module); // Revit vừa đổi trạng thái: lần sau dò lại
        }
        if let Some(o) = res.as_object_mut() {
            o.insert("via".into(), json!(via.name()));
            o.insert("module".into(), json!(module.name()));
            o.insert("round_trip_ms".into(), json!(started.elapsed().as_millis() as u64));
        }
        res
    }
}

// ── MCP (JSON-RPC 2.0) — dùng chung cho stdio và HTTP ──────────────────────────────────────

fn mcp_tools_of(c: &Client, module: Module) -> Result<Vec<Value>, String> {
    let cat = c.catalog(module)?;
    Ok(cat["ops"].as_array().unwrap_or(&vec![]).iter()
        .filter(|o| o["op"] != "catalog")
        .filter(|o| c.allow_write || o["write"] == false)
        .map(|o| {
            let write = o["write"].as_bool().unwrap_or(true);
            json!({
                "name": format!("{}{}", module.tool_prefix(), o["op"].as_str().unwrap_or("")),
                "title": format!("{} · {}", module.title(), o["op"].as_str().unwrap_or("")),
                "description": o["description"],
                "inputSchema": o["input_schema"],
                "annotations": {"readOnlyHint": !write, "destructiveHint": false, "idempotentHint": !write, "openWorldHint": false}
            })
        })
        .collect())
}

/// Tool của mọi module còn sống. Một module hỏng không làm module kia mất tool; cả hai hỏng mới lỗi.
/// Trả thêm danh sách module không tới được (kèm lý do) để client ghi vào `_meta`.
fn mcp_tools(c: &Client) -> Result<(Vec<Value>, Vec<Value>), String> {
    let mut tools = Vec::new();
    let mut unavailable = Vec::new();
    let mut errors = Vec::new();
    for m in Module::ALL {
        match mcp_tools_of(c, m) {
            Ok(t) => tools.extend(t),
            Err(e) => { unavailable.push(json!({"module": m.name(), "error": e.clone()})); errors.push(format!("{}: {e}", m.name())); }
        }
    }
    if unavailable.len() == Module::ALL.len() {
        return Err(errors.join(" | "));
    }
    Ok((tools, unavailable))
}

fn mcp_handle(c: &Client, req: &Value) -> Option<Value> {
    let id = req.get("id").cloned();
    let method = req.get("method").and_then(Value::as_str).unwrap_or("");
    let ok = |result: Value| Some(json!({"jsonrpc": "2.0", "id": id, "result": result}));
    let err = |code: i64, msg: String| Some(json!({"jsonrpc": "2.0", "id": id, "error": {"code": code, "message": msg}}));
    if id.is_none() {
        return None; // notification
    }
    match method {
        "initialize" => {
            let asked = req["params"]["protocolVersion"].as_str().unwrap_or(MCP_PROTOCOL);
            let known = ["2025-06-18", "2025-03-26", "2024-11-05"];
            ok(json!({
                "protocolVersion": if known.contains(&asked) { asked } else { MCP_PROTOCOL },
                "capabilities": {"tools": {"listChanged": false}},
                "serverInfo": {"name": "lp-revit-combine-cad", "title": "LPOpenBIM Revit Combine CAD", "version": VERSION},
                "instructions": "Công cụ LPOpenBIM chạy trong Revit đang mở. Đơn vị mm, ElementId là số nguyên. \
                                 Module selection_* (chọn / ẩn / hiện / crop); spec_template_* chỉ có khi bộ lệnh được build kèm module 06. \
                                 Gọi selection_status hoặc spec_template_status trước để biết tài liệu và view đang active."
            }))
        }
        "ping" => ok(json!({})),
        "tools/list" => match mcp_tools(c) {
            Ok((t, unavailable)) if unavailable.is_empty() => ok(json!({"tools": t})),
            Ok((t, unavailable)) => ok(json!({"tools": t, "_meta": {"unavailable": unavailable}})),
            Err(e) => err(-32002, e),
        },
        "tools/call" => {
            let name = req["params"]["name"].as_str().unwrap_or("");
            let (module, op) = Module::from_tool_name(name);
            let args = req["params"].get("arguments").cloned().unwrap_or(json!({}));
            let res = if args.is_object() || args.is_null() {
                c.invoke(module, op, if args.is_null() { &Value::Null } else { &args })
            } else {
                fail("bad_argument", "'arguments' phải là JSON object.")
            };
            let is_err = res["ok"] == false;
            ok(json!({
                "content": [{"type": "text", "text": res.to_string()}],
                "structuredContent": res,
                "isError": is_err
            }))
        }
        "resources/list" => ok(json!({"resources": []})),
        "prompts/list" => ok(json!({"prompts": []})),
        other => err(-32601, format!("Method không hỗ trợ: {other}")),
    }
}

fn run_mcp_stdio(c: &Client) {
    let stdin = io::stdin();
    let mut out = io::stdout().lock();
    for line in stdin.lock().lines() {
        let Ok(line) = line else { break };
        let line = line.trim();
        if line.is_empty() {
            continue;
        }
        let reply = match serde_json::from_str::<Value>(line) {
            Ok(req) => mcp_handle(c, &req),
            Err(e) => Some(json!({"jsonrpc": "2.0", "id": null, "error": {"code": -32700, "message": e.to_string()}})),
        };
        if let Some(r) = reply {
            let _ = writeln!(out, "{r}");
            let _ = out.flush();
        }
    }
}

// ── HTTP: REST + MCP Streamable HTTP ───────────────────────────────────────────────────────

struct HttpReq {
    method: String,
    path: String,
    origin: Option<String>,
    host: Option<String>,
    content_type: Option<String>,
    chunked: bool,
    body: Vec<u8>,
}

fn read_http(s: &mut TcpStream) -> Option<HttpReq> {
    s.set_read_timeout(Some(Duration::from_secs(15))).ok();
    let mut buf: Vec<u8> = Vec::new();
    let mut chunk = [0u8; 16 * 1024];
    let head_end = loop {
        if let Some(i) = buf.windows(4).position(|w| w == b"\r\n\r\n") {
            break i + 4;
        }
        if buf.len() > 64 * 1024 {
            return None;
        }
        let n = s.read(&mut chunk).ok()?;
        if n == 0 {
            return None;
        }
        buf.extend_from_slice(&chunk[..n]);
    };
    let head = String::from_utf8_lossy(&buf[..head_end]).into_owned();
    let mut lines = head.split("\r\n");
    let mut first = lines.next()?.split_whitespace();
    let method = first.next()?.to_string();
    let path = first.next()?.split('?').next()?.to_string();
    let mut len = 0usize;
    let (mut origin, mut host, mut content_type, mut chunked) = (None, None, None, false);
    for l in lines {
        if let Some((k, v)) = l.split_once(':') {
            match k.trim().to_ascii_lowercase().as_str() {
                "content-length" => len = v.trim().parse().unwrap_or(0),
                "origin" => origin = Some(v.trim().to_string()),
                "host" => host = Some(v.trim().to_ascii_lowercase()),
                "content-type" => content_type = Some(v.trim().to_ascii_lowercase()),
                "transfer-encoding" => chunked = v.to_ascii_lowercase().contains("chunked"),
                _ => {}
            }
        }
    }
    if len > 8 * 1024 * 1024 {
        return None;
    }
    let mut body = buf[head_end..].to_vec();
    while body.len() < len {
        let n = s.read(&mut chunk).ok()?;
        if n == 0 {
            break;
        }
        body.extend_from_slice(&chunk[..n]);
    }
    body.truncate(len);
    Some(HttpReq { method, path, origin, host, content_type, chunked, body })
}

fn write_http(s: &mut TcpStream, status: u16, body: Option<&Value>) {
    let reason = match status {
        200 => "OK", 202 => "Accepted", 400 => "Bad Request", 403 => "Forbidden",
        404 => "Not Found", 405 => "Method Not Allowed", 502 => "Bad Gateway", _ => "Error",
    };
    let text = body.map(|b| b.to_string()).unwrap_or_default();
    let head = format!(
        "HTTP/1.1 {status} {reason}\r\nContent-Type: application/json; charset=utf-8\r\nContent-Length: {}\r\nCache-Control: no-store\r\nConnection: close\r\n\r\n",
        text.len());
    let _ = s.write_all(head.as_bytes());
    let _ = s.write_all(text.as_bytes());
    let _ = s.flush();
}

/// Chỉ nhận yêu cầu tới đúng máy này, từ trang chạy trên chính máy này.
/// `Origin: null` (iframe sandbox, file://) bị TỪ CHỐI: trang lạ dùng nó để gọi vào cổng cục bộ.
/// Client không phải trình duyệt (curl, agent) không gửi Origin thì qua.
fn origin_ok(origin: &Option<String>) -> bool {
    let Some(o) = origin.as_deref() else { return true };
    let Some(rest) = o.strip_prefix("http://").or_else(|| o.strip_prefix("https://")) else { return false };
    let authority = rest.split('/').next().unwrap_or("");
    let host = if authority.starts_with('[') {
        authority.split(']').next().map(|h| format!("{h}]")).unwrap_or_default()
    } else {
        authority.split(':').next().unwrap_or("").to_string()
    };
    matches!(host.as_str(), "localhost" | "127.0.0.1" | "[::1]")
}

/// Chống DNS rebinding: tên máy trong Host phải là localhost / 127.0.0.1.
fn host_ok(host: &Option<String>) -> bool {
    match host.as_deref() {
        None => true,
        Some(h) => {
            let name = if h.starts_with('[') { h.split(']').next().map(|x| format!("{x}]")).unwrap_or_default() }
                       else { h.split(':').next().unwrap_or("").to_string() };
            matches!(name.as_str(), "localhost" | "127.0.0.1" | "[::1]")
        }
    }
}

fn http_status_of(res: &Value) -> u16 {
    match res["error"]["code"].as_str() {
        None => 200,
        Some("unknown_op") => 404,
        Some("write_disabled") | Some("write_needs_native") | Some("license_denied") => 403,
        Some("bad_json") | Some("bad_argument") => 400,
        Some("no_revit") | Some("transport") | Some("core_missing") | Some("module_unsupported_via") => 502,
        Some(_) => 200, // thao tác chạy nhưng không làm được: xem ok=false + message
    }
}

/// Danh sách thao tác của mọi module: giữ nguyên hình dạng catalog selection ở gốc (client cũ đọc `ops`, `api`),
/// thêm `modules` (từng module còn sống) và `unavailable` (module không tới được, kèm lỗi).
/// Selection hỏng mà spec_template sống ⇒ gốc là khung rỗng (`ops: []`, `api: null`) + `unavailable`; cả hai hỏng ⇒ Err.
fn ops_all(c: &Client) -> Result<Value, String> {
    let mut modules = Vec::new();
    let mut unavailable = Vec::new();
    let mut errors = Vec::new();
    let mut root: Option<Value> = None;
    for m in Module::ALL {
        match c.catalog(m) {
            Ok(cat) => {
                if m == Module::Selection {
                    root = Some(cat.clone());
                }
                modules.push(cat);
            }
            Err(e) => { unavailable.push(json!({"module": m.name(), "error": e.clone()})); errors.push(format!("{}: {e}", m.name())); }
        }
    }
    if modules.is_empty() {
        return Err(errors.join(" | "));
    }
    let mut root = root.unwrap_or_else(|| json!({"module": Module::Selection.name(), "module_id": "01", "api": Value::Null, "ops": []}));
    if let Some(o) = root.as_object_mut() {
        o.insert("modules".into(), Value::Array(modules));
        o.insert("unavailable".into(), Value::Array(unavailable));
    }
    Ok(root)
}

fn handle_http(c: &Client, mut s: TcpStream) {
    let Some(req) = read_http(&mut s) else { return };
    if !origin_ok(&req.origin) || !host_ok(&req.host) {
        return write_http(&mut s, 403, Some(&fail("bad_origin", "Chỉ nhận yêu cầu từ localhost.")));
    }
    if req.method == "POST" {
        if req.chunked {
            return write_http(&mut s, 400, Some(&fail("bad_request", "Không nhận Transfer-Encoding: chunked — gửi kèm Content-Length.")));
        }
        // Bắt buộc application/json: trình duyệt phải preflight ⇒ trang lạ không gửi mù được.
        if !req.content_type.as_deref().unwrap_or("").starts_with("application/json") {
            return write_http(&mut s, 400, Some(&fail("bad_request", "POST cần Content-Type: application/json.")));
        }
    }
    let parse_body = |b: &[u8]| -> Result<Value, String> {
        if b.iter().all(|x| x.is_ascii_whitespace()) {
            return Ok(json!({}));
        }
        serde_json::from_slice(b).map_err(|e| e.to_string())
    };
    // POST /v1/<module>/<op>
    let module_op = |p: &str| -> Option<(Module, String)> {
        let rest = p.strip_prefix("/v1/")?;
        let (m, op) = rest.split_once('/')?;
        Module::parse(m).filter(|_| !op.is_empty()).map(|module| (module, op.to_string()))
    };
    match (req.method.as_str(), req.path.as_str()) {
        ("GET", "/health") => {
            // Dò mỗi module ĐÚNG MỘT LẦN; các khoá gốc (ok · via · revit_port · error) vẫn là của selection như cũ.
            let mut mods = serde_json::Map::new();
            let mut sel: Result<(Via, u16), String> = Err("chưa dò".into());
            for m in Module::ALL {
                let r = c.route(m);
                if m == Module::Selection {
                    sel = r.clone();
                }
                mods.insert(m.name().into(), match r {
                    Ok((via, port)) => json!({"ok": true, "via": via.name(), "revit_port": port}),
                    Err(e) => json!({"ok": false, "error": e}),
                });
            }
            let body = json!({
                "ok": sel.is_ok(), "version": VERSION, "allow_write": c.allow_write,
                "via": sel.as_ref().ok().map(|r| r.0.name()), "revit_port": sel.as_ref().ok().map(|r| r.1),
                "error": sel.err(), "modules": Value::Object(mods)
            });
            write_http(&mut s, 200, Some(&body));
        }
        ("GET", "/v1/ops") | ("GET", "/v1/selection") => match ops_all(c) {
            Ok(cat) => write_http(&mut s, 200, Some(&cat)),
            Err(e) => write_http(&mut s, 502, Some(&fail("no_revit", e))),
        },
        ("GET", "/v1/spec_template") => match c.catalog(Module::SpecTemplate) {
            Ok(cat) => write_http(&mut s, 200, Some(&cat)),
            Err(e) => write_http(&mut s, 502, Some(&fail("no_revit", e))),
        },
        ("POST", p) if module_op(p).is_some() => {
            let (module, op) = module_op(p).unwrap();
            match parse_body(&req.body) {
                Ok(args) if args.is_object() => {
                    let res = c.invoke(module, &op, &args);
                    write_http(&mut s, http_status_of(&res), Some(&res));
                }
                Ok(_) => write_http(&mut s, 400, Some(&fail("bad_json", "Thân yêu cầu phải là JSON object."))),
                Err(e) => write_http(&mut s, 400, Some(&fail("bad_json", e))),
            }
        }
        ("POST", "/mcp") => match parse_body(&req.body) {
            Ok(Value::Array(batch)) => {
                let out: Vec<Value> = batch.iter().filter_map(|r| mcp_handle(c, r)).collect();
                if out.is_empty() { write_http(&mut s, 202, None) } else { write_http(&mut s, 200, Some(&Value::Array(out))) }
            }
            Ok(one) => match mcp_handle(c, &one) {
                Some(r) => write_http(&mut s, 200, Some(&r)),
                None => write_http(&mut s, 202, None),
            },
            Err(e) => write_http(&mut s, 400, Some(&json!({"jsonrpc": "2.0", "id": null, "error": {"code": -32700, "message": e}}))),
        },
        (_, "/mcp") => write_http(&mut s, 405, Some(&fail("method_not_allowed", "MCP ở đây chỉ nhận POST (không có luồng SSE)."))),
        _ => write_http(&mut s, 404, Some(&fail("not_found",
            "GET /health · GET /v1/ops · GET /v1/spec_template · POST /v1/selection/<op> · POST /v1/spec_template/<op> · POST /mcp"))),
    }
}

fn run_http(c: Arc<Client>, port: u16) -> io::Result<()> {
    let listener = TcpListener::bind(SocketAddr::from(([127, 0, 0, 1], port)))?;
    eprintln!("lp-revit-combine-cad {VERSION} nghe http://127.0.0.1:{port}  (ghi: {})", if c.allow_write { "BẬT" } else { "tắt" });
    eprintln!("  GET /health · GET /v1/ops · GET /v1/spec_template · POST /v1/selection/<op> · POST /v1/spec_template/<op> · POST /mcp");
    for conn in listener.incoming().flatten() {
        let c = c.clone();
        std::thread::spawn(move || handle_http(&c, conn));
    }
    Ok(())
}

// ── Đo tốc độ ──────────────────────────────────────────────────────────────────────────────

fn bench(c: &Client, module: Module, n: usize, op: &str, args: &Value) -> Value {
    // Đo lặp n lần trên từng đường ⇒ chỉ cho thao tác ĐỌC (lặp thao tác ghi là sửa mô hình n lần).
    match c.op_def(module, op) {
        Ok(Some(d)) if d["write"] == false => {}
        Ok(Some(_)) => return fail("write_disabled", format!("bench chỉ đo thao tác đọc; '{op}' là thao tác ghi.")),
        Ok(None) => return fail("unknown_op", format!("Không có thao tác '{op}' trong module {}.", module.name())),
        Err(e) => return fail("no_revit", e),
    }
    let plugin_port = c.port.unwrap_or(8080);
    let mut rows = Vec::new();
    let mut cands = vec![(Via::Plugin, plugin_port), (Via::SendCode, plugin_port)];
    if let Some(p) = Client::lp_host_port() {
        cands.insert(0, (Via::LpHost, p));
    }
    for (via, port) in cands.into_iter().filter(|(v, _)| module.supports(*v)) {
        if !c.try_route(module, via, port) {
            rows.push(json!({"via": via.name(), "port": port, "available": false}));
            continue;
        }
        let (mut wall, mut inside) = (Vec::new(), Vec::new());
        let mut failed = 0usize;
        for _ in 0..n {
            let t = Instant::now();
            let r = c.raw(module, via, port, op, args);
            wall.push(t.elapsed().as_secs_f64() * 1000.0);
            inside.push(r["ms"].as_f64().unwrap_or(f64::NAN));
            if r["ok"] == false {
                failed += 1;
            }
        }
        let stat = |v: &mut Vec<f64>| {
            v.sort_by(|a, b| a.partial_cmp(b).unwrap_or(std::cmp::Ordering::Equal));
            json!({"min": (v[0] * 10.0).round() / 10.0, "median": (v[v.len() / 2] * 10.0).round() / 10.0, "max": (v[v.len() - 1] * 10.0).round() / 10.0})
        };
        let overhead = {
            let mut d: Vec<f64> = wall.iter().zip(&inside).map(|(w, i)| w - i).filter(|x| x.is_finite()).collect();
            if d.is_empty() { Value::Null } else { stat(&mut d) }
        };
        rows.push(json!({
            "via": via.name(), "port": port, "available": true, "ok": failed == 0, "failed_runs": failed, "runs": n,
            "round_trip_ms": stat(&mut wall), "in_revit_ms": stat(&mut inside), "transport_overhead_ms": overhead
        }));
    }
    json!({"module": module.name(), "op": op, "args": args, "results": rows})
}

// ── CLI ────────────────────────────────────────────────────────────────────────────────────

fn usage() -> ! {
    eprintln!(
"lp-revit-combine-cad {VERSION} — 01.Selection · 06.Spec-template qua REST / MCP / CLI

  ops                               liệt kê thao tác của mọi module (đọc trước, ghi sau)
  call <op> [json]                  chạy một thao tác của selection, in JSON
  call spec_template.<op> [json]    chạy một thao tác của spec_template (selection.<op> cũng được)
  bench [op] [json] [--n 5]         đo tốc độ thật theo từng đường tới Revit (op có thể là module.op)
  serve [--http 8795]               REST + MCP qua HTTP (127.0.0.1)
  mcp                               MCP qua stdio
  doctor                            đường nào đang tới được Revit, module nào trả lời

Tuỳ chọn chung:
  --allow-write        cho phép thao tác sửa vùng chọn / view / mô hình (mặc định: chỉ đọc)
  --port <n>           cổng Revit (mặc định dò 8085 rồi 8080)
  --via lp-host|plugin|send-code    ép một đường (spec_template chỉ đi plugin)
  --timeout <giây>     hạn chờ Revit (mặc định 120)");
    std::process::exit(2);
}

fn print_ops(cat: &Value) {
    for o in cat["ops"].as_array().unwrap_or(&vec![]) {
        println!("{:<6} {:<5} {:<28} {}",
            o["id"].as_str().unwrap_or(""),
            if o["write"] == true { "GHI" } else { "đọc" },
            o["op"].as_str().unwrap_or(""), o["description"].as_str().unwrap_or(""));
    }
}

fn main() {
    let mut args: Vec<String> = std::env::args().skip(1).collect();
    let mut take = |flag: &str, has_value: bool| -> Option<String> {
        let i = args.iter().position(|a| a == flag)?;
        args.remove(i);
        if has_value { if i < args.len() { Some(args.remove(i)) } else { usage() } } else { Some(String::new()) }
    };
    let allow_write = take("--allow-write", false).is_some();
    let port = take("--port", true).map(|v| v.parse().unwrap_or_else(|_| usage()));
    let timeout = take("--timeout", true).and_then(|v| v.parse::<u64>().ok()).unwrap_or(120);
    let http_port: u16 = take("--http", true).and_then(|v| v.parse().ok()).unwrap_or(8795);
    let n: usize = take("--n", true).and_then(|v| v.parse().ok()).unwrap_or(5).max(1);
    let force = take("--via", true).map(|v| match v.as_str() {
        "lp-host" => Via::LpHost,
        "plugin" => Via::Plugin,
        "send-code" => Via::SendCode,
        _ => usage(),
    });

    let client = Arc::new(Client {
        port, force, allow_write,
        timeout: Duration::from_secs(timeout),
        routes: Mutex::new(HashMap::new()),
        catalogs: Mutex::new(HashMap::new()),
    });
    let parse_json = |s: Option<&String>| -> Value {
        match s {
            None => json!({}),
            Some(t) => serde_json::from_str(t).unwrap_or_else(|e| {
                eprintln!("Tham số không phải JSON: {e}");
                std::process::exit(2)
            }),
        }
    };
    let print = |v: &Value| println!("{}", serde_json::to_string_pretty(v).unwrap_or_default());
    let split = |s: &str| -> (Module, String) {
        Module::split_op(s).unwrap_or_else(|e| { eprintln!("{e}"); std::process::exit(2) })
    };

    match args.first().map(String::as_str) {
        Some("ops") => {
            // In mọi module còn sống; module hỏng ghi chú ở stderr; chỉ exit 1 khi KHÔNG module nào tới được.
            let mut alive = 0;
            for m in Module::ALL {
                match client.catalog(m) {
                    Ok(cat) => {
                        if alive > 0 { println!(); }
                        alive += 1;
                        let hint = if m == Module::Selection { "" } else { " · gọi bằng `call spec_template.<op>`" };
                        println!("— {} (module {}){hint} —", m.title(), cat["module_id"].as_str().unwrap_or(""));
                        print_ops(&cat);
                    }
                    Err(e) => eprintln!("({}: không tới được — {e})", m.name()),
                }
            }
            if alive == 0 { std::process::exit(1) }
        }
        Some("call") => {
            let Some(raw_op) = args.get(1) else { usage() };
            let (module, op) = split(raw_op);
            let res = client.invoke(module, &op, &parse_json(args.get(2)));
            print(&res);
            if res["ok"] == false { std::process::exit(1) }
        }
        Some("bench") => {
            let raw_op = args.get(1).cloned().unwrap_or_else(|| "status".into());
            let (module, op) = split(&raw_op);
            print(&bench(&client, module, n, &op, &parse_json(args.get(2))));
        }
        Some("doctor") => {
            let plugin_port = port.unwrap_or(8080);
            let mut rows = Vec::new();
            if let Some(p) = Client::lp_host_port() {
                rows.push(json!({"via": "lp-host", "port": p, "ok": client.try_route(Module::Selection, Via::LpHost, p)}));
            } else {
                rows.push(json!({"via": "lp-host", "ok": false, "note": "AI-Connector chưa bật (không có mcp-host-port.txt)"}));
            }
            rows.push(json!({"via": "plugin", "port": plugin_port, "ok": client.try_route(Module::Selection, Via::Plugin, plugin_port)}));
            rows.push(json!({"via": "send-code", "port": plugin_port, "ok": client.try_route(Module::Selection, Via::SendCode, plugin_port), "core_dir": core_base_dir()}));
            rows.push(json!({"via": "plugin", "module": "spec_template", "port": plugin_port,
                             "ok": client.try_route(Module::SpecTemplate, Via::Plugin, plugin_port), "method": Module::SpecTemplate.plugin_method()}));
            print(&json!({"version": VERSION, "routes": rows}));
        }
        Some("serve") => {
            if let Err(e) = run_http(client, http_port) {
                eprintln!("Không mở được cổng {http_port}: {e}");
                std::process::exit(1);
            }
        }
        Some("mcp") => run_mcp_stdio(&client),
        _ => usage(),
    }
}
