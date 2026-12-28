---
name: cad-revit-bridge
description: >-
  Cầu nối AutoCAD / ZWCAD ↔ Revit trên cùng máy qua HTTP localhost (như MCP). Đầu Revit chạy HttpListener (CadBridgeServer, dò cổng 8420–8424); đầu CAD là plugin .NET (LPCadBridge, lệnh RVT-PING / RVT-ADDPIPELAYER / RVT-ADDPIPELAYERS / RVT-ADDBLOCKNAME / RVT-SCANRISER / RVT-CREATEMEP / RVT-HELP) POST tên layer, tên block và dữ liệu riser sang Revit lúc người dùng pick. Gồm: kiến trúc hai đầu, vì sao dùng localhost, giao thức HTTP, cách resolve tên layer CAD trong Revit, ba chế độ thêm layer, luồng tạo MEP theo layer, cài plugin (NETLOAD, Trusted Path, Startup Suite), các bẫy, và cách port sang ZWCAD (net48, namespace ZwSoft.ZwCAD.* phản chiếu Autodesk.AutoCAD.*).
dll: SettingMEPF.dll (listener) + LPCadBridge.dll (AutoCAD net8 plugin) + LPCadBridge_ZW.dll (ZWCAD net48 plugin)
version: 1.6.0
---

<!-- lp-combine-id:start -->
> **Module 09 của bộ `lp-revit-combine-cad`** (cầu CAD ↔ Revit; chưa nối vào client của bộ, chưa có ID thao tác `09.NN`). Sổ module, thứ tự dựng và quan hệ giữa các module: skill `lp-revit-combine-cad`, mục "Sổ module".
> - Khác chiều với bộ đọc CAD để bốc khối lượng (agent đọc DWG rồi đối chiếu; các module `02`, `03`, `04` đang dùng; không kèm kho này): skill này là CAD **đẩy sang Revit** lúc người dùng pick (layer, block, tạo MEP theo layer).
> - Cổng trên máy: 8420–8424 `CadBridgeServer` (skill này) · 8080 plugin MCP cho Revit · 8795 REST của bộ `lp-revit-combine-cad`. Cửa mới không đặt trùng.
<!-- lp-combine-id:end -->

# CAD ↔ Revit Bridge — localhost HTTP (như MCP)

> **Bản công khai: đã lược dữ liệu dự án.** Mã nguồn của plugin CAD (`LPCadBridge`) và của máy chủ cầu nối trong Revit (`CadBridgeServer`, nằm trong `SettingMEPF`), cùng script cài đặt và tệp LISP đi kèm, **không kèm kho này**; skill mô tả kiến trúc, giao thức và các bẫy, đủ để tự dựng lại bằng công cụ của bạn. Các skill nội bộ khác được nhắc tới cũng không kèm kho.

Giao tiếp **AutoCAD ↔ Revit CÙNG MÁY** realtime qua HTTP loopback. Không web, không clipboard, không socket thủ công.

```
AutoCAD / ZWCAD (LPCadBridge.dll)                 Revit (SettingMEPF / SyncExtract, CadBridgeServer)
  RVT-ADDPIPELAYER / RVT-ADDPIPELAYERS              HttpListener http://localhost:8420..8424/
  ── HTTP POST /addlayer   (body = layer) ──────►   /addlayer   → Dispatcher.Invoke → append vào dòng hệ đang chọn
  RVT-ADDBLOCKNAME
  ── HTTP POST /addblock   (body = block name) ─►   /addblock   → OnBridgeBlockReceived (status + clipboard)
  RVT-SCANRISER
  ── HTTP POST /scan       (body = FILE + P/R/K) ►   /scan       → tab Auto Riser: match + highlight, trả kết quả về CAD
  RVT-CREATEMEP
  ── HTTP POST /createmep  (body = FILE + L) ───►   /createmep  → tab "Tạo MEP": tự tick dòng layer khớp
  RVT-PING
  ── HTTP GET  /ping ───────────────────────────►   /ping       → "LPOpenBIM Revit bridge OK"
```

## Cài đặt (hai đầu)

### A. Revit — có sẵn trong add-in, không cần cài tay
`CadBridgeServer` nằm trong **SettingMEPF.dll** (cửa sổ SyncExtract cũng host cùng listener). Chỉ cần:
1. Mở Revit → ribbon **LPOpenBIM → SettingMEPF** (hoặc SyncExtract).
2. Cửa sổ mở → **bridge TỰ BẬT**, status bar ghi `🔴 Bridge AutoCAD↔Revit BẬT (listening :8420)`.
   - Đóng cửa sổ → bridge tự tắt (window-scoped).
   - Cập nhật bản mới: đóng Revit → chép SettingMEPF.dll cho từng năm Revit vào bundle → mở lại Revit.

### B. AutoCAD — cài plugin một lần
1. AutoCAD → gõ **`NETLOAD`** → chọn `LPCadBridge.dll` đã build (ví dụ đặt trong thư mục `Contents\Resources\CadBridge\` của bundle Revit) → **Load**.
   - Nếu bị chặn (SECURELOAD): **OPTIONS → Files → Trusted Locations → Add** thư mục chứa DLL → NETLOAD lại. KHÔNG nên đặt `SECURELOAD=0`.
2. Gõ `RVT-PING` (Revit đang mở SettingMEPF) → báo kết nối OK. `RVT-HELP` để xem danh sách lệnh.
3. (Tuỳ chọn, tự nạp mỗi lần mở) `APPLOAD` → **Startup Suite → Contents → Add** `LPCadBridge.dll`.
4. (Tuỳ chọn, chế độ clipboard) `APPLOAD` → Load một tệp LISP nhỏ copy tên layer vào clipboard (lệnh `L2C` / `L2CS`; không kèm kho).

### C. Script cài đặt — cách làm (script không kèm kho)
- Script cài nên **tự chứa**: dùng `$PSScriptRoot` tự tìm DLL và `PackageContents.xml` nằm cạnh nó; cài cho AutoCAD (bundle trong `%APPDATA%\Autodesk\ApplicationPlugins`) và ZWCAD (ProgramData + registry HKCU) mà không cần mã nguồn.
- **Bỏ qua khi máy không có CAD đó**: dò cài đặt qua **HKLM product key / khoá Uninstall / tệp exe**. KHÔNG dò bằng `HKCU\Software\ZWSOFT\ZWCAD` vì chính script cài ghi vào đó → dương tính giả. Mỗi pha bọc try/catch và `exit 0` để thiếu một CAD không làm hỏng cả script.
- **Lưu `.ps1` dạng UTF-8 CÓ BOM**: Windows PowerShell 5.1 đọc `.ps1` không BOM theo ANSI → tiếng Việt vỡ → lỗi parse.
- **Gỡ Mark-of-the-Web** khi chép bundle sang máy khác. Triệu chứng ở Revit: `External Tool Failure … System.IO.FileLoadException … 0x80131515 "Operation is not supported"` = Windows chặn DLL "đến từ máy khác" (ảnh hưởng MỌI plugin, kể cả của hãng khác — KHÔNG phải lỗi code). Script cài nên tự `Unblock-File` sau khi chép. Chữa nhanh (quyền admin):
  `Get-ChildItem "$env:ProgramData\Autodesk\ApplicationPlugins" -Recurse -File | Unblock-File`

## Lệnh / thao tác

### Trong Revit (SettingMEPF — không gõ lệnh, dùng nút)
| Thao tác | Ý nghĩa |
|---|---|
| Chọn **1 dòng hệ** (tab Pipe/Duct/CableTray) | đích để thêm layer (BẮT BUỘC trước khi nhận) |
| Nút **🎯 Pick CAD** | pick line/layer CAD **import/link trong Revit** → thêm layer |
| Nút **📋 Từ Clipboard** | đọc tên layer đã copy ở AutoCAD → thêm |
| *(Live bridge)* | KHÔNG cần thao tác — AutoCAD đẩy sang, chỉ cần đang chọn 1 dòng |
| Nút **SAVE** | lưu keywords vào MepfSettings.json |

### Trong AutoCAD / ZWCAD (gõ ở dòng lệnh) — tiền tố `RVT-`
| Lệnh | Tác dụng |
|---|---|
| **`RVT-PING`** | test kết nối Revit |
| **`RVT-ADDPIPELAYER`** | pick 1 đối tượng → gửi layer sang Revit (thêm vào dòng đang chọn) |
| **`RVT-ADDPIPELAYERS`** | quét nhiều đối tượng → gửi TẤT CẢ layer (unique) |
| **`RVT-ADDBLOCKNAME`** | pick block → gửi TÊN BLOCK (effective name) kèm layer (`<name>\nLAYER\|<layer>`) → SettingMEPF thêm block vào Block Keywords + layer vào Layer Keywords (collision-safe); dùng đặt family/riser |
| **`RVT-SCANRISER`** | pick Layer/Block → **Circle → ống `P\|x\|y\|dia`** (gom đồng tâm, lấy Ø lớn nhất, làm tròn chẵn/DN) + **hình chữ nhật (polyline kín / 4 line) → duct·cabletray `R\|x\|y\|w\|h`** (OBB, bỏ đường chéo) + **block `K\|<effectiveBlockName>\|<layer>`** → dedupe → POST `/scan` (kèm `FILE\|<dwgPath>` để Revit match link + phân duct/cabletray theo layer keyword). Block mode = `GetSelection` (quét dồn nhiều block một lệnh), effective name (dynamic → `DynamicBlockTableRecord`). Ví dụ 8 vòng tròn đồng tâm từng đôi → 4 ống; hộp chữ nhật → riser duct |
| **`RVT-CREATEMEP`** | quét nhiều đối tượng → gửi **LAYER** (tích luỹ theo DWG, dedupe) → POST `/createmep` (payload `FILE\|<dwg>` + `L\|<layer>` mỗi dòng) → Revit tab **"Tạo MEP"** tự tick các dòng layer khớp (cộng dồn, báo "+N mới, M trùng"). **KHÔNG tạo pipe** — người dùng bấm "Tạo MEP" bên Revit |
| **`RVT-MEPRESET`** | xoá tích luỹ layer "Tạo MEP" của DWG đang mở (gom lại từ đầu) |
| **`RVT-HELP`** | in bảng hướng dẫn ra command line **+ hộp thoại `ShowAlertDialog`** liệt kê mọi lệnh. Mỗi nút ribbon cũng có RibbonToolTip hướng dẫn khi rê chuột |
| **`L2C`** *(LISP)* | copy layer 1 đối tượng vào clipboard (cho chế độ 📋) |
| **`L2CS`** *(LISP)* | copy layer nhiều đối tượng vào clipboard |

### Luồng dùng nhanh (Live bridge)
```
Revit: mở SettingMEPF → chọn 1 dòng hệ
AutoCAD: RVT-PING (OK?) → RVT-ADDPIPELAYER → pick đối tượng
Revit: layer xuất hiện ở "Layer Keywords" → bấm SAVE
```

### Luồng "Tạo MEP theo layer" (CAD → Revit) — các ca
> Chọn layer ống bên AutoCAD/ZWCAD → Revit hiện bảng chọn layer (tab "Tạo MEP") → tạo pipe.

1. **Chuẩn (đã extract)**: Revit mở SyncExtract → tab **"Tạo MEP"** (bridge tự chạy cổng 8420–8424) →
   bấm **Open CAD** (hộp thoại tự trỏ đúng DWG đã extract) → mở trong AutoCAD/ZWCAD →
   gõ `RVT-CREATEMEP` (hoặc nút **Create MEP** trên ribbon "LP OpenBIM") → pick đối tượng trên layer ống → SPACE →
   Revit: các dòng layer khớp **highlight xanh + tự tick** (cộng dồn, "+N mới, M trùng") →
   bấm **"Tạo MEP"** bên Revit → pipe tạo (áp **lọc kích thước DN** theo ngưỡng `<` / `>` + **crop theo plan** nếu bật) → dòng đã tạo **mờ đi** (hybrid-tracking).
2. **Nhiều lần pick (tích luỹ)**: `RVT-CREATEMEP` chạy lại nhiều lần — mỗi lần thêm layer mới vào tập của DWG đó (dedupe OrdinalIgnoreCase) → Revit tick thêm. Làm lại từ đầu: `RVT-MEPRESET`.
3. **Grid Revit trống**: chưa quét → Revit báo "Grid trống…" nhưng vẫn giữ payload → bấm **"Quét layer"** rồi Revit match (cộng dồn) khi có dòng.
4. **Không tạo pipe từ CAD (chủ ý)**: `RVT-CREATEMEP` CHỈ tick dòng — việc tạo pipe LUÔN do nút "Tạo MEP" bên Revit (có preview + lọc size/crop). An toàn, xem trước khi tạo.

> **Payload byte-exact** (khớp parser `/createmep` ở ViewModel của SyncExtract): dòng 1 = `FILE|<đường dẫn DWG đầy đủ = doc.Name>`, mỗi dòng sau = `L|<layer>`; nối bằng `\n`; POST `/createmep`. Đầu Revit đọc bằng `ReadBody(ctx, "layers")`. KHÔNG dùng `P|` / `R|` / `K|` (đó là parser của `/scan`).

## Vì sao localhost (KHÔNG web domain)
AutoCAD + Revit chạy **cùng một máy** → loopback 127.0.0.1 là đúng:
- Tức thì (không round-trip internet), chạy **offline**.
- Riêng tư — dữ liệu không rời máy.
- **Không cần admin / urlacl** — prefix `http://localhost:PORT/` được Windows MIỄN strong URL ACL (khác `http://+:PORT/` hay `http://*:PORT/` cần admin). Không có firewall prompt cho loopback.
- Đúng cách MCP local hoạt động (stdio / HTTP localhost).
- **Web domain** chỉ hợp **cross-machine**: thêm độ trễ + auth + server + storage + relay/poll. Đừng dùng cho hai app cùng máy.
- **Mở rộng cross-machine** (sau): đổi `localhost` → IP LAN của máy Revit, hoặc relay qua domain. Port/IP nên cấu hình được.

## Đầu Revit — HttpListener (`CadBridgeServer.cs`)
Tệp `CadBridgeServer.cs` thuộc dự án SettingMEPF (SyncExtract compile-link cùng tệp). KHÔNG dùng Revit API / Transaction (chỉ sửa config in-memory → SAVE sau).

> **Mã dưới đây là bản RÚT GỌN**: chỉ có `/ping`, `/addlayer` và một callback (`_onLayer`). Bản đầy đủ còn xử lý `/addblock`, `/scan`, `/createmep` (xem bảng "Protocol HTTP"). Mã rút gọn trả `"added: " + layer`; chuỗi trả về thật là chuỗi ghi trong bảng "Protocol HTTP" (`added layer: <layer>`).

```csharp
internal sealed class CadBridgeServer : IDisposable
{
    private HttpListener _listener; private Thread _thread; private volatile bool _running;
    private readonly Action<string> _onLayer; public int Port; public string Status = "stopped";
    public CadBridgeServer(Action<string> onLayer) { _onLayer = onLayer; }

    public bool Start(int port = 8420, int tries = 5) {          // dò 8420..8424 (tránh kẹt port)
        for (int p = port; p < port + tries; p++) {
            try {
                var l = new HttpListener();
                l.Prefixes.Add($"http://localhost:{p}/");        // localhost = không cần admin
                l.Start();
                _listener = l; Port = p; _running = true;
                _thread = new Thread(Loop){ IsBackground = true, Name = "LPCadBridge" };
                _thread.Start(); Status = $"listening :{p}"; return true;
            } catch (Exception ex) { Status = "FAIL :" + p + " — " + ex.Message; }
        }
        return false;
    }
    private void Loop() {
        while (_running) {
            HttpListenerContext ctx;
            try { ctx = _listener.GetContext(); } catch { break; }   // disposed → thoát
            try {
                string path = (ctx.Request.Url?.AbsolutePath ?? "").ToLowerInvariant();
                string resp;
                if (path == "/ping") resp = "LPOpenBIM Revit bridge OK";
                else if (path == "/addlayer") {
                    string layer; using (var sr = new StreamReader(ctx.Request.InputStream,
                        ctx.Request.ContentEncoding ?? Encoding.UTF8)) layer = sr.ReadToEnd();
                    if (string.IsNullOrWhiteSpace(layer)) layer = ctx.Request.QueryString["layer"] ?? "";
                    _onLayer?.Invoke(layer);                         // callback TỰ marshal sang UI thread
                    resp = "added: " + layer.Replace("\n", " | ").Trim();
                } else resp = "/ping | /addlayer";
                var buf = Encoding.UTF8.GetBytes(resp);
                ctx.Response.ContentType = "text/plain; charset=utf-8";
                ctx.Response.OutputStream.Write(buf, 0, buf.Length); ctx.Response.Close();
            } catch { try { ctx.Response.Abort(); } catch { } }
        }
    }
    public void Dispose() { _running = false; try { _listener?.Stop(); _listener?.Close(); } catch {}
        try { _thread?.Join(400); } catch {} Status = "stopped"; }
}
```

**Wiring (window-scoped)** — start khi cửa sổ mở, dispose khi đóng:
```csharp
// SettingMEPFWindow ctor (sau SetupGrouping):
_bridge = new CadBridgeServer(_vm.OnBridgeLayerReceived);
if (_bridge.Start()) _vm.StatusText = $"🔴 Bridge AutoCAD↔Revit BẬT ({_bridge.Status})";
// Closed += (s,e) => _bridge?.Dispose();
```
**Callback marshal UI** (listener thread → UI thread qua Dispatcher):
```csharp
public void OnBridgeLayerReceived(string layer) {
    _dispatcher.Invoke(() => {
        var entry = GetSelectedSystemForLayer();
        if (entry == null) { StatusText = "🔴 Chưa chọn dòng hệ"; return; }
        foreach (var t in (layer??"").Split(new[]{'\r','\n',',',';','\t'}, StringSplitOptions.RemoveEmptyEntries))
            AppendLayerKeyword(entry, t);   // INPC → UI cập nhật
    });
}
```
Lưu ý: csproj kiểu cũ (explicit includes) PHẢI thêm `<Compile Include="CadBridgeServer.cs" />`.

**Trả kết quả về CAD**: trong bản đầy đủ, callback của `/scan` (`_onRisers`) dùng `Func<string,string>` thay vì `Action<string>` — khi grid đã có dữ liệu, SyncExtract match **đồng bộ** trên UI thread và trả chuỗi kết quả, CAD in ra command line `+N mới, M ĐÃ CÓ trong DataGrid (trùng)`. Kết quả **cộng dồn** qua nhiều lần scan; pick trùng báo "đã có" ở **cả Revit lẫn CAD**.

## Đầu AutoCAD — plugin LPCadBridge (net8)
**AutoCAD 2025+ = .NET 8** → target `net8.0-windows`.

**csproj** (SDK-style; `AutoCadDir` = thư mục cài AutoCAD trên máy build, ví dụ bản 2026):
```xml
<Project Sdk="Microsoft.NET.Sdk">
  <PropertyGroup>
    <TargetFramework>net8.0-windows</TargetFramework>
    <AssemblyName>LPCadBridge</AssemblyName>
    <AppendTargetFrameworkToOutputPath>false</AppendTargetFrameworkToOutputPath>
    <AutoCadDir>THU_MUC_CAI_AUTOCAD</AutoCadDir>
  </PropertyGroup>
  <ItemGroup>  <!-- ref AutoCAD managed API — KHÔNG copy local (<Private>false</Private>) -->
    <Reference Include="accoremgd"><HintPath>$(AutoCadDir)\accoremgd.dll</HintPath><Private>false</Private></Reference>
    <Reference Include="acdbmgd"><HintPath>$(AutoCadDir)\acdbmgd.dll</HintPath><Private>false</Private></Reference>
    <Reference Include="acmgd"><HintPath>$(AutoCadDir)\acmgd.dll</HintPath><Private>false</Private></Reference>
  </ItemGroup>
</Project>
```
**Commands.cs** (rút gọn, bản đầu; bản hiện tại in thông báo qua `CadStatus.Report`, xem mục dưới): `[assembly: CommandClass(typeof(LPCadBridge.Commands))]`
```csharp
private static readonly HttpClient _http = new HttpClient { Timeout = TimeSpan.FromSeconds(3) };
private static readonly int[] PORTS = { 8420,8421,8422,8423,8424 };   // dò giống listener
private static string Send(string path, string body, out string url) {
    url = null;
    foreach (int p in PORTS) try {
        string u = "http://localhost:"+p+path;
        var r = body==null ? _http.GetAsync(u).GetAwaiter().GetResult()
                           : _http.PostAsync(u, new StringContent(body, Encoding.UTF8, "text/plain")).GetAwaiter().GetResult();
        url = "http://localhost:"+p; return r.Content.ReadAsStringAsync().GetAwaiter().GetResult();
    } catch { }
    return null;
}
[CommandMethod("RVT-PING")] public void Ping() { var r = Send("/ping", null, out var u);
    Editor ed = Application.DocumentManager.MdiActiveDocument.Editor;
    ed.WriteMessage(r!=null ? "\n[LP] OK — "+u+" : "+r : "\n[LP] KHONG ket noi Revit."); }
[CommandMethod("RVT-ADDPIPELAYER")] public void AddLayer() {  // pick 1 → layer
    var doc = Application.DocumentManager.MdiActiveDocument; var ed = doc.Editor;
    var per = ed.GetEntity("\nChon doi tuong: "); if (per.Status != PromptStatus.OK) return;
    string layer; using (var tr = doc.Database.TransactionManager.StartTransaction()) {
        layer = ((Entity)tr.GetObject(per.ObjectId, OpenMode.ForRead)).Layer; tr.Commit(); }
    var r = Send("/addlayer", layer, out var u);
    ed.WriteMessage(r!=null ? $"\n[LP] Gui \"{layer}\" → Revit." : "\n[LP] That bai."); }
// RVT-ADDPIPELAYERS: ed.GetSelection() → loop entget Layer unique → POST string.Join("\n", layers)
// RVT-ADDBLOCKNAME: GetEntity(AddAllowedClass BlockReference) → effective name
//   (IsDynamicBlock ? DynamicBlockTableRecord : BlockTableRecord).Name → POST /addblock
```
**Build**: `dotnet build LPCadBridge.csproj -c Release` → `bin/Release/LPCadBridge.dll` (nhỏ, ~8KB, net8).
(Cảnh báo MSB3277 về version của ref AutoCAD bắc cầu = vô hại.)

### Trạng thái và thông báo thống nhất ở đầu CAD
- **`CadStatus` một ngõ ra**: `Compose(tool,msg)` → `"LP OpenBIM ▸ <tool>: <msg>"`; `Report(ed,tool,msg)` in một dòng ra command line. **MỌI lệnh** dùng chung (tránh mỗi lệnh tự `ed.WriteMessage` với tiền tố lộn xộn).
- **`LayerPickForm`** (form chọn layer/block bên CAD): `PickerMode` enum (CreateMep / AddLayer / AddBlock) thay `bool blockMode` → **hướng dẫn theo mode** hiện ở label đáy form khi mở (ví dụ Create MEP: "Tick layer hoặc pick object trong CAD…"; Add Block: "…cột Block Keywords của dòng hệ đang chọn trong SettingMEPF"); đếm live "Đã tick {n} layer/block" khi tick/pick.
- `SendRequested` kiểu **`Func<List<string>,string>`** (không phải `Action<List<string>>`) để echo/lỗi HTTP từ Revit **chảy ngược** vào form.
- **Popup hoàn tất** `ShowCompletionPopup`: `Application.ShowAlertDialog` dùng chung hai CAD (alias `CadApp` qua `#if ZWCAD` để tránh đụng `System.Windows.Forms.Application`), fallback WinForms `MessageBox.Show` — báo "Gửi thành công {N} layer / {M} block + echo Revit" hoặc "Không gửi được sang Revit: {error}. Mở SyncExtract / SettingMEPF ở Revit trước".
- **Một message → ba ngõ ra** (label form `SetStatus` + command line `CadStatus.Report` + popup), không lặp mã, có timestamp.

## Protocol HTTP
| Method | Path | Body | Response |
|---|---|---|---|
| GET | `/ping` | — | `LPOpenBIM Revit bridge OK` |
| POST | `/addlayer` | tên layer (text, 1 dòng/nhiều dòng `\n`) | `added layer: <layer>` |
| POST | `/addblock` | tên block (effective name, 1/nhiều dòng `\n`; có thể kèm dòng `LAYER\|<layer>`) | `added block: <block>` |
| POST | `/scan` | dòng 1 `FILE\|<dwgPath>`; mỗi dòng sau `P\|x\|y\|dia` / `R\|x\|y\|w\|h` / `K\|<block>\|<layer>` | kết quả match: `+N mới, M đã có` |
| POST | `/createmep` | dòng 1 `FILE\|<dwgPath>`; mỗi dòng sau `L\|<layer>` | echo kết quả tick từ Revit |

Helper chung `ReadBody(ctx, key)` (body POST → fallback query `?key=`). Callback: `/addlayer → _onLayer`, `/addblock → _onBlock`, `/scan → _onRisers` (tất cả tự `Dispatcher.Invoke` sang UI thread).
Mở rộng: thêm endpoint mới trong `Loop()` (ví dụ `/setsystem`, `/createpipe`) + lệnh CAD tương ứng.

## Resolve tên layer CAD (đầu Revit, chế độ 🎯 Pick CAD)
Pick CAD import/link TRONG Revit — pattern đọc layer của CAD link qua `GraphicsStyle` (`PointOnElement`, KHÔNG dùng selection filter → tránh crash khi pick CAD link ở Revit 2022):
```csharp
var elem = doc.GetElement(pickRef);
if (elem is ImportInstance ii) {
    var go = ii.GetGeometryObjectFromReference(pickRef);
    var gs = doc.GetElement(go.GraphicsStyleId) as GraphicsStyle;
    string layer = gs?.GraphicsStyleCategory?.Name;
    int d = layer.LastIndexOf('$'); if (d>=0) layer = layer.Substring(d+1);  // bỏ tiền tố xref lồng nhau
}
```

## Ba chế độ "Add Layer" (SettingMEPF dùng skill này)
| Chế độ | Cơ chế | Khi nào |
|---|---|---|
| 🎯 Pick CAD (Revit) | ExternalEvent PickObject(PointOnElement) → GraphicsStyle | CAD đã import/link vào Revit |
| 📋 Từ Clipboard | `Clipboard.GetText()` split → append; copy ở AutoCAD (LISP `L2C`) | CAD độc lập, không cần plugin |
| 🔴 Live Bridge | skill này (HTTP) — `RVT-ADDPIPELAYER` / `RVT-ADDBLOCKNAME` realtime | CAD độc lập, một lệnh realtime |

## Match riser theo tên block + layer (tab Auto Riser của SyncExtract)
`/scan` đổ thẳng vào tab **Auto Riser** của SyncExtract (cửa sổ này tự host `CadBridgeServer`). Cơ chế highlight:
- **Match theo TÊN BLOCK + LAYER, KHÔNG theo toạ độ** — vì cache extract lưu toạ độ block-LOCAL còn `RVT-SCANRISER` áp `BlockTransform` ra toạ độ WORLD ⇒ lệch nhau. CAD gửi `K|<effectiveBlockName>|<layer>` mỗi lần pick.
- **Cùng một tên block có thể thuộc hai hệ khác layer** (ví dụ cùng block ống gió lên tầng dùng cho cả cấp lẫn thải) → match **NAME + LAYER cùng lúc** (grid Theo Block: Source = name, cột Layer = layer) → block trùng tên chỉ sáng đúng layer của nó; fallback chỉ-layer (grid Theo Layer).
- **Phân loại lai** `ClassifyBlockHybrid`: block keyword → 1 hit dùng luôn / nhiều hit thì phân định bằng layer / không hit → fallback layer. Ưu tiên **block + layer = chắc chắn**; trùng tên không rõ → đoán hệ đầu tiên + ghi Note để đổi hệ sau. Grid Theo Layer đọc LayerKeywords, grid Theo Block đọc **BlockKeywords** (fallback layer khi chưa có block keyword).
- Highlight + tick MỌI dòng trùng (cộng dồn qua nhiều lần scan).
- **Tạo Riser**: duct/pipe type theo `ductTypes` / `pipeTypes` cấu hình trong SettingMEPF (chọn theo dải kích thước) + **rotation** (block + link) + **tâm = giao hai đường chéo** (extractor trả `BlockShapeResult.CenterX/Y` = tâm OBB / tâm circle, transform local → world; không dùng insert point của block). Popup tiến độ (Show / Report / SetSummary) + báo "HOÀN THÀNH" + dòng đã tạo tô **xanh** (`IsCadHighlight`).
- **UI**: Check All / Check None, cột **Layer**, tự nạp cache khi mở, **FileSystemWatcher** trên MepfSettings.json (SAVE ở SettingMEPF → tự phân loại lại), dòng trạng thái "MCP CAD bridge: CONNECTED" trên cả SyncExtract lẫn SettingMEPF.
- **Hiệu năng**: cache parse in-memory theo (path, mtime); auto-scan Auto Riser **một lần mỗi cửa sổ** (hết lag khi chuyển tab).
- Lưu ý: cổng 8420–8424 dùng chung giữa hai cửa sổ: khi scan riser, mở **SyncExtract** (không mở SettingMEPF cùng lúc).

## Block name → đặt family/riser
Ánh xạ tên block sang family là phần mở rộng đang thiết kế, chưa có trong bản mô tả này.

## Vòng đời add-in — LPCadBridge là add-in CAD thường trực của bộ LPOpenBIM
Bộ tool có **một add-in chạy bên CAD** (`LPCadBridge.dll`) song song với các DLL Revit. Mỗi lần đổi logic bridge phải làm ĐỦ chuỗi:
1. **Build phía Revit** (nếu đổi listener/endpoint): SettingMEPF cho từng năm Revit hỗ trợ (2022–2026; MSBuild, .NET Framework 4.8) → chép `SettingMEPF.dll` vào `Contents\<year>\` của bundle.
2. **Build phía CAD** (nếu đổi lệnh/`Commands.cs`): `dotnet build LPCadBridge.csproj -c Release` → chép `LPCadBridge.dll` vào `Contents\Resources\CadBridge\` của bundle (bản ZWCAD vào thư mục con `ZWCAD\`).
3. **Khởi động lại Revit** (nạp SettingMEPF.dll mới) + **đóng CAD → NETLOAD lại** DLL mới.

Lưu ý **DLL bị khoá khi app đang chạy**: Revit mở → SettingMEPF.dll khoá; CAD đã NETLOAD → LPCadBridge.dll khoá
(`The process cannot access the file ... being used by another process`). Phải đóng app tương ứng trước khi chép đè.

## Gotchas
| Vấn đề | Nguyên nhân | Cách chữa |
|---|---|---|
| Listener `Access denied` | dùng prefix `http://+:port/` hoặc `*` | DÙNG `http://localhost:port/` (miễn urlacl) |
| `RVT-PING` fail | Revit chưa mở SettingMEPF / SyncExtract (listener window-scoped) | Mở cửa sổ đó trước |
| Port kẹt | tool khác giữ 8420 | cả hai đầu tự dò 8420..8424 |
| Layer không append | chưa chọn dòng hệ trong DataGrid | chọn 1 row (SelectedItem bind) trước |
| Plugin AutoCAD không build | sai target / thiếu ref | `net8.0-windows` + 3 DLL managed của AutoCAD, `<Private>false</Private>` |
| NETLOAD bị chặn | SECURELOAD=2 | thêm Trusted Location, KHÔNG nên đặt SECURELOAD=0 |
| Callback crash Revit | sửa UI từ listener thread | LUÔN `Dispatcher.Invoke` trong callback |
| Revit báo `FileLoadException 0x80131515` sau khi chép bundle từ máy khác | Mark-of-the-Web chặn DLL | `Unblock-File` toàn bộ thư mục ApplicationPlugins (xem mục Script cài đặt) |
| Chép đè LPCadBridge.dll fail (locked) | CAD đang chạy + đã NETLOAD bản cũ | **Đóng CAD** → chép đè → mở lại → NETLOAD bản mới |
| Chép đè SettingMEPF.dll fail (locked) | Revit đang mở | Đóng Revit → chép → mở lại |

## Hỗ trợ ZWCAD (dual-CAD) — 2024/2025/2026
ZWCAD có **ZRX.NET (.NET API) phản chiếu AutoCAD ObjectARX/.NET gần như 1:1** → port LPCadBridge rất nhanh (chỉ đổi reference + namespace, thân `Commands.cs` giữ nguyên: `HttpClient`, `GetEntity`, `Transaction`, `BlockReference`, `Circle`, `DynamicBlockReferenceProperty` đều có tên y hệt).

### Ba thay đổi để port (xác nhận từ ZWCAD .NET dev guide)
1. **Namespace** `Autodesk.AutoCAD.*` → **`ZwSoft.ZwCAD.*`**:
   | AutoCAD | ZWCAD |
   |---|---|
   | `Autodesk.AutoCAD.ApplicationServices` | `ZwSoft.ZwCAD.ApplicationServices` |
   | `Autodesk.AutoCAD.DatabaseServices` | `ZwSoft.ZwCAD.DatabaseServices` |
   | `Autodesk.AutoCAD.EditorInput` | `ZwSoft.ZwCAD.EditorInput` |
   | `Autodesk.AutoCAD.Runtime` (CommandMethod/CommandClass) | `ZwSoft.ZwCAD.Runtime` |
   | `Autodesk.AutoCAD.Geometry` / `.Colors` | `ZwSoft.ZwCAD.Geometry` / `.Colors` |
2. **Reference DLL** thay `acmgd.dll` + `acdbmgd.dll` → **`ZwManaged.dll` + `ZwDatabaseMgd.dll`** (trong thư mục cài ZWCAD `<year>`), `<Private>false</Private>`.
3. **TARGET = .NET Framework 4.x (net48), KHÔNG phải net8** — khác AutoCAD 2025/2026 (net8). Đây là **bẫy lớn nhất**: ZWCAD .NET guide chốt `.NET Framework 4.0`. AutoCAD build net8, ZWCAD build net48 → **hai csproj riêng**.

### Chiến lược build đôi
- Giữ `LPCadBridge.csproj` (net8, AutoCAD 2025/2026) như hiện tại.
- Thêm **`LPCadBridge.ZWCAD.csproj`** (net48) — COMPILE CÙNG `Commands.cs`, thêm `<DefineConstants>ZWCAD</DefineConstants>` + ref ZwManaged/ZwDatabaseMgd → output `LPCadBridge_ZW.dll`. Thêm ref `Microsoft.CSharp` nếu mã dùng `dynamic`.
- Trong `Commands.cs` bọc using bằng `#if`:
```csharp
#if ZWCAD
using ZwSoft.ZwCAD.ApplicationServices; using ZwSoft.ZwCAD.DatabaseServices;
using ZwSoft.ZwCAD.EditorInput;        using ZwSoft.ZwCAD.Runtime;
#else
using Autodesk.AutoCAD.ApplicationServices; using Autodesk.AutoCAD.DatabaseServices;
using Autodesk.AutoCAD.EditorInput;          using Autodesk.AutoCAD.Runtime;
#endif
// Thân RVT-PING / RVT-ADDPIPELAYER / RVT-ADDBLOCKNAME / RVT-SCANRISER giữ NGUYÊN (tên API trùng).
```

### Cài add-in trong ZWCAD (2024/2025/2026)
1. **NETLOAD**: ZWCAD → gõ `NETLOAD` → chọn `LPCadBridge_ZW.dll` (ví dụ trong thư mục con `CadBridge\ZWCAD\` của bundle) → lệnh `RVT-*` dùng y hệt AutoCAD.
2. **Tự nạp mỗi lần mở** (theo FAQ của ZWSOFT): registry `HKCU\Software\ZWSOFT\ZWCAD\R<ver>\<lang>\Applications\LPCadBridge` với `LOADCTRLS=2`, `MANAGED=1`, `DESCRIPTION`, `LOADER=<đường dẫn dll>`. HOẶC `APPLOAD → Startup Suite → Add` (giống AutoCAD). HOẶC kéo-thả DLL vào vùng vẽ.
3. **Deploy**: `LPCadBridge_ZW.dll` để ở thư mục con `ZWCAD\` tách khỏi bản AutoCAD net8 để khỏi nhầm runtime.

### Tài liệu .NET của ZWCAD (tham khảo offline — tải khi cần)
- Hub: https://www.zwsoft.com/support/zwcad-devdoc
- .NET Guide: `ZWCAD_DotNet_Guide_eng_2026.zip` · `ZWCAD_dotNET_Guide_enu_2025.chm` · `ZWCAD_dotNET_Guide_enu_2024.chm`.
- .NET Reference: `ZWCAD_DotNet_Reference_eng_2026.zip` · `ZWCAD_ZRX_Mgd_enu_2025.chm` · `ZWCAD_ZRX_Mgd_enu_2024.chm`.
- .NET Migration (AutoCAD → ZWCAD): `ZWCAD_DotNet_Migration_eng_2026.zip` · bản 2025/2024 dạng `.chm`.
- Bài mở đầu: "Lesson 101 of developing in ZWCAD" (PDF trên trang tải của ZWSOFT).

### Gotchas ZWCAD
| Vấn đề | Cách chữa |
|---|---|
| Build net8 fail trên ZWCAD | ZWCAD = .NET Framework 4.x → dùng csproj net48 riêng |
| `ZwManaged` / `ZwDatabaseMgd` not found | ref đúng từ thư mục cài ZWCAD `<year>`, `<Private>false</Private>` |
| Lỗi biên dịch chỗ dùng `dynamic` ở net48 | thêm ref `Microsoft.CSharp` |
| NETLOAD chặn | ZWCAD cũng có cơ chế trusted path tương tự — thêm thư mục tin cậy |
| Cùng máy có cả AutoCAD + ZWCAD | listener Revit (:8420) dùng chung; chỉ cần đúng DLL net8 (AutoCAD) / net48 (ZWCAD) ở mỗi bên — giao thức HTTP giống hệt |

## Thành phần (mã nguồn không kèm kho)
- Listener phía Revit: `CadBridgeServer.cs` + wiring trong code-behind của `SettingMEPFWindow` + `OnBridgeLayerReceived` / `OnBridgeBlockReceived` (ViewModel); SyncExtract compile-link cùng tệp listener.
- Plugin AutoCAD/ZWCAD: `LPCadBridge.csproj` (net8), `LPCadBridge.ZWCAD.csproj` (net48), `Commands.cs`, `LayerPickForm.cs`, `RibbonBuilder`, một README gộp cài đặt + chức năng.
- LISP clipboard: một tệp `.lsp` nhỏ với lệnh `L2C` / `L2CS`.
- Pattern resolve layer của CAD link trong Revit: skill nội bộ, không kèm kho; đoạn mã cốt lõi đã trích ở mục "Resolve tên layer CAD".
