# Đóng gói bộ /lp-revit-combine-cad cho một năm Revit.
#   powershell -NoProfile -File build.ps1 -Year 2022            # build lõi + command set + CLI
#   powershell -NoProfile -File build.ps1 -Year 2022 -SkipCore  # dùng Selection.dll đã build sẵn
#   powershell -NoProfile -File build.ps1 -Year 2022 -Install   # chép gói vào thư mục Commands của revit-mcp-plugin
# KHÔNG chép gì vào C:\ProgramData\...\LPOpenBIM.bundle (bản cài): lõi build bằng /t:CoreBuild.
# Command set LpRevitCombineCad.dll gồm: lệnh lp_selection (cầu reflection tới Selection.dll)
# và lệnh lp_spec_template + lõi module 06 (modules\spec-template\*.cs, chỉ cần Revit API + Newtonsoft).
param(
    [string]$Year = '2022',
    [switch]$SkipCore,
    [switch]$SkipCli,
    [switch]$Install
)
$ErrorActionPreference = 'Stop'
$tk = $PSScriptRoot
$root = Resolve-Path (Join-Path $tk '..\..')
$msbuild = 'C:\Program Files\Microsoft Visual Studio\2022\Community\MSBuild\Current\Bin\MSBuild.exe'
$csc = 'C:\Program Files\Microsoft Visual Studio\2022\Community\MSBuild\Current\Bin\Roslyn\csc.exe'
$revit = "C:\Program Files\Autodesk\Revit $Year"
$plugin = Join-Path $env:APPDATA "Autodesk\Revit\Addins\$Year\revit_mcp_plugin"
foreach ($p in $msbuild, $csc, "$revit\RevitAPI.dll", "$plugin\RevitMCPSDK.dll") {
    if (-not (Test-Path $p)) { throw "Thiếu: $p" }
}

$selDir = Join-Path $root 'LP\Selection'
$coreDll = Join-Path $selDir "bin\Debug$Year\Selection.dll"
if (-not $SkipCore) {
    Push-Location $selDir
    try {
        & $msbuild Selection.csproj '/t:CoreBuild' "/p:Configuration=Debug$Year" /nologo /v:m '/clp:ErrorsOnly;Summary'
        if ($LASTEXITCODE -ne 0) { throw "Build lõi Selection hỏng (exit $LASTEXITCODE)" }
    } finally { Pop-Location }
}
if (-not (Test-Path $coreDll)) { throw "Chưa có $coreDll" }

# Phiên bản lõi đọc từ mã nguồn — mỗi bản một thư mục core-<ver> (Revit khoá tệp đã nạp).
$apiSrc = Get-Content (Join-Path $selDir 'Api\SelectionApi.cs') -Raw
if ($apiSrc -notmatch 'ApiVersion\s*=\s*"([0-9.]+)"') { throw 'Không đọc được ApiVersion' }
$apiVer = $Matches[1]

$out = Join-Path $tk "dist\LPOpenBIMCombineCad\$Year"
$coreOut = Join-Path $out "core-$apiVer"
New-Item -ItemType Directory -Force $coreOut | Out-Null
# Revit đang giữ DLL cũ thì không ghi đè được, nhưng ĐỔI TÊN thì được: dời bản cũ sang .old-* rồi ghi bản mới.
$shim = Join-Path $out 'LpRevitCombineCad.dll'
if (Test-Path $shim) {
    try { [IO.File]::Open($shim, 'Open', 'ReadWrite', 'None').Dispose() }
    catch { Rename-Item $shim ("LpRevitCombineCad.dll.old-" + [DateTime]::Now.ToString('HHmmss')) }
}
Get-ChildItem $out -Filter '*.old-*' -ErrorAction SilentlyContinue | ForEach-Object { try { Remove-Item $_.FullName -Force -ErrorAction Stop } catch { } }
# ElementId đa phiên bản: từ Revit 2024 dùng long (ElementId.Value) — bật cờ cho mã lõi module 06.
$defines = @()
if ([int]$Year -ge 2024) { $defines += '/define:REVIT2024_OR_GREATER' }
$sources = @(
    (Join-Path $tk 'commandset\LpSelectionCommand.cs'),
    (Join-Path $tk 'commandset\LpSpecTemplateCommand.cs'),
    (Join-Path $tk 'modules\spec-template\SpecRules.cs'),
    (Join-Path $tk 'modules\spec-template\SpecTemplateApi.cs')
)
# Module chưa có mã nguồn trong cây này thì bỏ qua (bản công khai chỉ kèm module 01).
$thieu = @($sources | Where-Object { -not (Test-Path $_) })
foreach ($p in $thieu) { Write-Host "Bỏ qua (không có tệp): $p" }
$sources = @($sources | Where-Object { Test-Path $_ })
& $csc /nologo /target:library /platform:x64 /langversion:latest /optimize+ @defines `
    "/out:$out\LpRevitCombineCad.dll" `
    "/r:$revit\RevitAPI.dll" "/r:$revit\RevitAPIUI.dll" `
    "/r:$plugin\RevitMCPSDK.dll" "/r:$plugin\Newtonsoft.Json.dll" /r:System.dll /r:System.Core.dll `
    @sources
if ($LASTEXITCODE -ne 0) { throw "Biên dịch command set hỏng (exit $LASTEXITCODE)" }
try { Copy-Item $coreDll $coreOut -Force }
catch { Write-Warning "Không ghi đè được $coreOut\Selection.dll (Revit đang giữ) — tăng ApiVersion rồi build lại." }
Copy-Item (Join-Path $tk 'commandset\command.json') (Join-Path $tk 'dist\LPOpenBIMCombineCad') -Force

if (-not $SkipCli) {
    # Build ra ổ hệ thống (nhanh hơn ổ dữ liệu); đặt CARGO_TARGET_DIR để đổi chỗ.
    $target = if ($env:CARGO_TARGET_DIR) { $env:CARGO_TARGET_DIR } else { Join-Path $env:LOCALAPPDATA 'lp-revit-combine-cad\target' }
    $env:CARGO_TARGET_DIR = $target
    Push-Location (Join-Path $tk 'cli')
    try {
        cargo build --release
        if ($LASTEXITCODE -ne 0) { throw "Build CLI hỏng (exit $LASTEXITCODE)" }
    } finally { Pop-Location }
    New-Item -ItemType Directory -Force (Join-Path $tk 'dist\bin') | Out-Null
    Copy-Item "$target\release\lp-revit-combine-cad.exe" (Join-Path $tk 'dist\bin') -Force
}

if ($Install) {
    $dest = Join-Path $plugin 'Commands\LPOpenBIMCombineCad'
    New-Item -ItemType Directory -Force $dest | Out-Null
    robocopy (Join-Path $tk 'dist\LPOpenBIMCombineCad') $dest /E /NFL /NDL /NJH /NJS /NP /R:1 /W:1 | Out-Null
    if ($LASTEXITCODE -ge 8) { throw "Chép vào $dest hỏng (robocopy $LASTEXITCODE)" }
    "Đã chép vào $dest — trong Revit: MCP Settings → Refresh → tick lp_selection → Save, rồi tắt/bật Revit MCP Switch."
}

"api=$apiVer"
Get-ChildItem (Join-Path $tk 'dist') -Recurse -File | ForEach-Object {
    '{0,9}  {1}  {2}' -f $_.Length, (Get-FileHash $_.FullName -Algorithm SHA256).Hash.Substring(0, 12), $_.FullName.Substring($tk.Length + 1)
}
