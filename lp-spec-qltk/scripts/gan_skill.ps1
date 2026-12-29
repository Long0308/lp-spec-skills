<#
  Gắn skill lp-spec-qltk và các skill con (skill-con\*) vào các IDE có AI trên máy này, để gõ /lp-spec-qltk, /lp-xref-mep là dùng được. Không cần quyền quản trị.

    scripts\gan_skill.ps1          gắn: tạo liên kết thư mục (junction) <IDE>\skills\lp-spec-qltk trỏ về thư mục chương trình
    scripts\gan_skill.ps1 -Go      gỡ: chỉ gỡ liên kết trỏ về đúng bản này; bộ cài tự gọi khi gỡ chương trình

  Chỉ gắn vào IDE đã có trên máy. Chỗ nào đã có lp-spec-qltk thì để nguyên và báo ra, không đè.
#>
param([switch]$Go, [string]$Nha = $env:USERPROFILE)
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$name = 'lp-spec-qltk'
$ides = @(
    @('Claude Code', '.claude'), @('Codex', '.codex'), @('Thư mục chung .agents', '.agents'), @('Cursor', '.cursor'),
    @('Gemini CLI', '.gemini'), @('Antigravity', '.gemini\antigravity'), @('Antigravity (config)', '.gemini\config'),
    @('GitHub Copilot', '.copilot'), @('OpenCode', '.config\opencode'), @('Kiro', '.kiro'), @('Hermes', '.hermes'), @('Windsurf', '.codeium\windsurf'))

function Get-LinkTarget([string]$Path) {
    # $null: không phải liên kết. Liên kết hỏng (đích đã mất) vẫn trả đích ghi trong nó.
    $i = Get-Item -LiteralPath $Path -Force -ErrorAction SilentlyContinue
    if ($i -and ($i.Attributes -band [IO.FileAttributes]::ReparsePoint)) { return ([string](@($i.Target)[0])).TrimEnd('\') }
    return $null
}

$root = Split-Path -Parent $PSScriptRoot
$real = Get-LinkTarget $root
if ($real) { $root = $real }                     # chạy qua liên kết thì vẫn gắn về bản thật
$skills = @(, @($name, $root)) + @(Get-ChildItem -LiteralPath (Join-Path $root 'skill-con') -Directory -ErrorAction SilentlyContinue | Where-Object { Test-Path -LiteralPath (Join-Path $_.FullName 'SKILL.md') } | ForEach-Object { , @($_.Name, $_.FullName) })
$new = 0; $kept = 0; $gone = 0; $bad = 0
foreach ($ide in $ides) {
    $base = Join-Path $Nha $ide[1]
    if (-not (Test-Path -LiteralPath $base -PathType Container)) { continue }
    foreach ($s in $skills) {
        $link = Join-Path $base "skills\$($s[0])"
        $target = Get-LinkTarget $link
        $exists = ($null -ne $target) -or (Test-Path -LiteralPath $link)
        try {
            if ($Go) {
                if ($target -and $target -eq $s[1]) { [IO.Directory]::Delete($link, $false); $gone++; "  [ĐÃ GỠ]   $($ide[0]): $($s[0])" }   # xoá riêng liên kết, không đi vào trong
            }
            elseif ($target -and $target -eq $s[1]) { $kept++; "  [ĐÃ CÓ]   $($ide[0]): $($s[0])" }
            elseif ($exists) { $kept++; "  [ĐỂ NGUYÊN] $($ide[0]): đã có $($s[0]) khác ở $link$(if ($target) { " -> $target" })" }
            else {
                New-Item -ItemType Directory -Force -Path (Join-Path $base 'skills') | Out-Null
                New-Item -ItemType Junction -Path $link -Value $s[1] | Out-Null
                $new++; "  [ĐÃ GẮN]  $($ide[0]): $($s[0])"
            }
        }
        catch { $bad++; "  [LỖI]     $($ide[0]): $($s[0]): $($_.Exception.Message)" }
    }
}
if ($Go) {
    # AI hay người dùng gọi thẳng python.exe kèm theo thì nó ghi .pyc vào thư mục cài; bộ gỡ của Windows không biết các tệp này
    $home2 = Split-Path -Parent $root
    $mcp = Join-Path $root 'scripts\gan_mcp.py'                               # gỡ luôn mục máy chủ MCP đã đăng ký vào các chương trình AI
    if ((Test-Path -LiteralPath "$home2\python\python.exe") -and (Test-Path -LiteralPath $mcp)) { & "$home2\python\python.exe" -B -X utf8 $mcp --go | ForEach-Object { "  $_" } }
    if (Test-Path -LiteralPath "$home2\python\python.exe") {
        foreach ($d in "$home2\python", $root) { Get-ChildItem -LiteralPath $d -Recurse -Directory -Force -Filter '__pycache__' -ErrorAction SilentlyContinue | ForEach-Object { Remove-Item -LiteralPath $_.FullName -Recurse -Force -ErrorAction SilentlyContinue } }
    }
    # tệp .pyc của Python kèm theo được để ở %LOCALAPPDATA%\lp-spec-qltk\pycache (ngoài thư mục cài): gỡ chương trình thì dọn luôn
    if (Test-Path -LiteralPath "$home2\python\python.exe") {
        $cache = Join-Path $env:LOCALAPPDATA 'lp-spec-qltk'
        if (Test-Path -LiteralPath "$cache\pycache") { Remove-Item -LiteralPath "$cache\pycache" -Recurse -Force -ErrorAction SilentlyContinue }
        if ((Test-Path -LiteralPath $cache) -and -not (Get-ChildItem -LiteralPath $cache -Force)) { Remove-Item -LiteralPath $cache -Force -ErrorAction SilentlyContinue }
    }
    "Đã gỡ $gone liên kết."
    exit [int]($bad -gt 0)
}
if ($new + $kept + $bad -eq 0) { "Máy này chưa có IDE nào có AI (Claude Code, Codex, Cursor, Gemini...). Cài IDE rồi bấm lại."; exit 0 }
"Gắn mới $new, có sẵn $kept, lỗi $bad."
if ($new) { "Mở lại IDE, gõ /$name rồi điền hai đường dẫn: thư mục bản vẽ cũ, thư mục bản vẽ mới. Làm xref căn hộ, hành lang thì gõ /lp-xref-mep." }
exit [int]($bad -gt 0)
