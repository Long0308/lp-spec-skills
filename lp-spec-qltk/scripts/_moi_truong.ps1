# Dùng chung cho so_sanh.ps1 và mo_trang.ps1: tìm Python của bộ cài, đặt PYTHONPATH. Trả đường dẫn python.exe ở $py; chưa dùng được thì $notReady có lý do (exit trong tệp nạp bằng dấu chấm không dừng được script gọi nó).
function Stop-WithHelp([string]$Text) { Write-Host "`nDỪNG: $Text"; exit 1 }
$skill = Split-Path -Parent $PSScriptRoot
$link = Get-Item -LiteralPath $skill -Force                                  # IDE gọi skill qua liên kết ~\.claude\skills\...: Python kèm theo nằm cạnh bản thật, không nằm cạnh liên kết
if (($link.Attributes -band [IO.FileAttributes]::ReparsePoint) -and @($link.Target)[0]) { $skill = [string]@($link.Target)[0] }
$mark = Join-Path $skill '.venv-path'
$places = @()
if (Test-Path -LiteralPath $mark) { $places += (Get-Content -LiteralPath $mark -Encoding utf8 -TotalCount 1).Trim() }
$places += (Join-Path $env:LOCALAPPDATA 'lp-spec-qltk\venv')                 # chỉ hai chỗ: tệp .venv-path do CAI-DAT ghi, và thư mục của chính người dùng
$bundled = Join-Path (Split-Path -Parent $skill) 'python\python.exe'          # bộ cài .msi đặt Python riêng cạnh thư mục skill
# ghép chuỗi, không dùng Join-Path: nó báo lỗi dừng khi ổ đĩa ghi trong .venv-path không còn
$py = $places | ForEach-Object { "$_\Scripts\python.exe" } | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
if (Test-Path -LiteralPath $bundled) {
    $py = $bundled
    # Python kèm theo không được lẫn với Python khác của máy; tệp .pyc và kết quả để ngoài thư mục cài cho gỡ sạch
    Remove-Item Env:PYTHONHOME -ErrorAction SilentlyContinue
    $env:PYTHONNOUSERSITE = '1'
    $env:PYTHONPYCACHEPREFIX = Join-Path $env:LOCALAPPDATA 'lp-spec-qltk\pycache'
    if (-not $env:LPSPEC_OUT) { $env:LPSPEC_OUT = Join-Path $env:USERPROFILE 'So-sanh-ban-ve' }
}
$notReady = ''
if (-not $py) { $notReady = 'chưa cài. Bấm CAI-DAT.cmd trước.'; return }
& $py -c "import sys, importlib.util as u; sys.exit(any(u.find_spec(m) is None for m in ('pymupdf', 'cv2', 'numpy', 'PIL', 'openpyxl')))"
if ($LASTEXITCODE -ne 0) { $notReady = "môi trường $py chưa đủ thư viện, lần cài trước chưa xong. Bấm lại CAI-DAT.cmd khi máy có Internet." }
$env:PYTHONPATH = Join-Path $skill 'core'
$env:PYTHONIOENCODING = 'utf-8'
[Console]::OutputEncoding = [Text.Encoding]::UTF8
