# Tự kiểm offline cho SpecRules.cs (luật thuần của module 06.Spec-template) — KHÔNG cần Revit.
#   powershell -NoProfile -ExecutionPolicy Bypass -File run_selftest.ps1            # chạy ca thật
#   powershell -NoProfile -ExecutionPolicy Bypass -File run_selftest.ps1 -Mutate    # thêm các lượt PHÁ THỬ M1–M5: mỗi lượt phải ĐỎ
# Biên dịch SpecRules.cs + SpecRulesSelfTest.cs bằng csc (Roslyn của VS 2022) thành exe trong -OutDir (mặc định %TEMP%).
# Mã thoát: 0 = ca thật xanh (và mọi lượt phá thử đều đỏ) · 1 = ngược lại.
param(
    [switch]$Mutate,
    [string]$OutDir = (Join-Path $env:TEMP 'lp-spec-selftest'),
    [string]$Csc = ''          # đường dẫn csc.exe (Roslyn của Visual Studio); để trống = tự tìm trong Program Files
)
$ErrorActionPreference = 'Stop'
$here = $PSScriptRoot
if (-not $Csc) {
    # Tự tìm csc.exe của Visual Studio 2022 (mọi edition) — không gắn cứng ổ đĩa hay edition.
    foreach ($root in @($env:ProgramFiles, ${env:ProgramFiles(x86)}) | Where-Object { $_ }) {
        $hit = Resolve-Path -ErrorAction SilentlyContinue (Join-Path $root 'Microsoft Visual Studio\*\*\MSBuild\Current\Bin\Roslyn\csc.exe') | Select-Object -First 1
        if ($hit) { $Csc = $hit.Path; break }
    }
}
if (-not $Csc -or -not (Test-Path $Csc)) { throw "Không tìm thấy csc.exe (Roslyn của Visual Studio). Truyền -Csc <đường dẫn csc.exe>." }
$csc = $Csc
$rules = Join-Path $here '..\SpecRules.cs'
$test = Join-Path $here 'SpecRulesSelfTest.cs'
New-Item -ItemType Directory -Force $OutDir | Out-Null

function Invoke-RulesBuild([string]$rulesFile, [string]$exe) {
    # Out-Host để stdout của csc/exe KHÔNG lọt vào giá trị trả về của hàm (hàm chỉ trả mã thoát).
    & $csc /nologo /target:exe /langversion:latest /optimize+ "/out:$exe" /r:System.dll /r:System.Core.dll $rulesFile $test | Out-Host
    if ($LASTEXITCODE -ne 0) { throw "Biên dịch hỏng (exit $LASTEXITCODE): $rulesFile" }
    & $exe | Out-Host
    return [int]$LASTEXITCODE
}

Write-Host "=== CA THẬT ($rules) ==="
$real = Invoke-RulesBuild $rules (Join-Path $OutDir 'selftest.exe')
Write-Host "exit=$real"
$ok = ($real -eq 0)

if ($Mutate) {
    # Mỗi lượt sửa MỘT chỗ trong bản sao của SpecRules.cs; ca thật phải tố cáo (exit ≠ 0).
    $mutations = @(
        @{ Name = 'M1 đuôi _EX thành _EXP (stage III + L6)'; From = 'public const string ExSuffix = "_EX";'; To = 'public const string ExSuffix = "_EXP";' },
        @{ Name = 'M2 DI_M_DUCT_ trỏ nhầm sang CHILLER'; From = 'new TemplateRule("DI_M_DUCT_", TypeMechanical, CategoryHvac)'; To = 'new TemplateRule("DI_M_DUCT_", TypeMechanical, CategoryChiller)' },
        @{ Name = 'M3 tắt luật L4 chiều I ⇒ drafting'; From = 'if (st == StageDrafting && ty != TypeDrafting) add("L4"'; To = 'if (false && st == StageDrafting && ty != TypeDrafting) add("L4"' },
        @{ Name = 'M4 NUMBER cho phép 2 số'; From = '@"^\d{3}$"                                 // STT 3 số'; To = '@"^\d{2,3}$"                                 // STT 3 số' },
        @{ Name = 'M5 khoá cặp _EX quay về CHỈ theo tên (bỏ loại view)'; From = 'private static string PairKey(ViewKind kind, string name) { return kind + "\u0001" + name; }'; To = 'private static string PairKey(ViewKind kind, string name) { return name; }' }
    )
    $src = [IO.File]::ReadAllText($rules, [Text.Encoding]::UTF8)
    $i = 0
    foreach ($m in $mutations) {
        $i++
        if (-not $src.Contains($m.From)) { Write-Host "HỎNG: không tìm thấy chuỗi để phá ở $($m.Name)"; $ok = $false; continue }
        $mutated = $src.Replace($m.From, $m.To)
        $mf = Join-Path $OutDir "SpecRules.mutant$i.cs"
        [IO.File]::WriteAllText($mf, $mutated, (New-Object Text.UTF8Encoding $false))
        Write-Host ""
        Write-Host "=== PHÁ THỬ $($m.Name) ==="
        $code = Invoke-RulesBuild $mf (Join-Path $OutDir "selftest.mutant$i.exe")
        if ($code -eq 0) { Write-Host "HỎNG: lượt phá thử KHÔNG bị bắt (exit 0)"; $ok = $false } else { Write-Host "ĐẠT: lượt phá thử bị bắt (exit $code)" }
    }
}

Write-Host ""
Write-Host ("TỔNG: " + $(if ($ok) { 'XANH' } else { 'ĐỎ' }))
exit $(if ($ok) { 0 } else { 1 })
