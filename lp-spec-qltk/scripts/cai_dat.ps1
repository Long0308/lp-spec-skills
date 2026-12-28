<#
  Cài lp-spec-qltk trên một máy Windows mới. Chạy lại nhiều lần được.

    powershell -NoProfile -ExecutionPolicy Bypass -File scripts\cai_dat.ps1

  Cần sẵn: Python 3.11–3.13 (python.org). Không cần quyền quản trị, không sửa PATH, không đụng thư viện Python của máy.
  Làm 3 việc: tạo môi trường Python riêng -> cài requirements.txt -> lấy công cụ CAD / đo tuyến đúng SHA-256 (bỏ qua thứ đã có trong gói).
#>
param(
    [string]$Venv = (Join-Path $env:LOCALAPPDATA 'lp-spec-qltk\venv'),
    [switch]$KhongTaiCongCu                    # máy không ra được GitHub: chỉ dùng công cụ có sẵn trong gói
)
$ErrorActionPreference = 'Stop'
$skill = Split-Path -Parent $PSScriptRoot
$py = Join-Path $Venv 'Scripts\python.exe'
function Stop-WithHelp([string]$Text) { Write-Host "`nDỪNG: $Text"; exit 1 }

if (-not (Test-Path -LiteralPath $py)) {
    $made = $false
    $ErrorActionPreference = 'Continue'        # PowerShell 5.1 coi dòng lỗi của chương trình ngoài (py báo không có bản này) là lỗi dừng
    foreach ($v in '3.13', '3.12', '3.11') {
        if (-not (Get-Command py -ErrorAction SilentlyContinue)) { break }
        & py "-$v" -c "import sys" 2>$null
        if ($LASTEXITCODE -eq 0) { & py "-$v" -m venv $Venv; $made = ($LASTEXITCODE -eq 0); break }
    }
    if (-not $made -and (Get-Command python -ErrorAction SilentlyContinue)) {
        & python -c "import sys; sys.exit(0 if (3,11) <= sys.version_info[:2] <= (3,13) else 1)"
        if ($LASTEXITCODE -eq 0) { & python -m venv $Venv; $made = ($LASTEXITCODE -eq 0) }
    }
    $ErrorActionPreference = 'Stop'
    if (-not $made) { Stop-WithHelp "không tạo được môi trường Python ở $Venv.`n  Máy chưa có Python 3.11, 3.12 hoặc 3.13 bản 64-bit thì tải Python 3.13 (Windows installer 64-bit) ở https://www.python.org/downloads/windows/, cài xong bấm lại CAI-DAT.cmd.`n  Đã có Python thì xem dòng lỗi phía trên." }
}
& $py -m pip install --disable-pip-version-check -r (Join-Path $skill 'requirements.txt')
if ($LASTEXITCODE -ne 0) { Stop-WithHelp "chưa cài xong thư viện Python, dòng ERROR ở phía trên là nguyên nhân.`n  Lần cài đầu cần Internet vào pypi.org và files.pythonhosted.org. Dòng 'from versions: none' thường là do máy không ra được Internet hoặc tường lửa chặn.`n  Có mạng rồi thì bấm lại CAI-DAT.cmd, phần đã tải không phải tải lại." }
# nạp thử thật: thư viện có mặt mà thiếu Visual C++ Runtime thì chỉ lộ ra ở đây
& $py -X utf8 -c "import pymupdf, cv2, numpy, PIL, openpyxl"
if ($LASTEXITCODE -ne 0) { Stop-WithHelp "thư viện đã cài nhưng không nạp được, xem lỗi phía trên.`n  Lỗi 'DLL load failed' là do thiếu Microsoft Visual C++ Runtime: tải và cài https://aka.ms/vs/17/release/vc_redist.x64.exe rồi bấm lại CAI-DAT.cmd." }

$toolError = ''
if (-not $KhongTaiCongCu) {
    try { & (Join-Path $PSScriptRoot 'cai_cong_cu.ps1') -Python $py }
    catch { $toolError = $_.Exception.Message }
}

# nhớ chỗ đặt môi trường để so_sanh.ps1 và mo_trang.ps1 tìm thấy
Set-Content -LiteralPath (Join-Path $skill '.venv-path') -Value $Venv -Encoding utf8
$env:PYTHONPATH = Join-Path $skill 'core'
& $py -P -X utf8 -m lpspec kiem-may
$code = $LASTEXITCODE
if ($toolError) { Write-Host "`nCHƯA LẤY ĐỦ CÔNG CỤ: $toolError"; $code = 1 }
if (-not (Get-ChildItem -LiteralPath (Join-Path $skill 'vendor') -Recurse -Filter 'maiyulao-cad.exe' -ErrorAction SilentlyContinue)) {
    Write-Host "`nSo sánh PDF đã dùng được. So sánh DWG, DXF chưa chạy vì thiếu maiyulao-cad.`n  Có Internet vào github.com thì bấm lại CAI-DAT.cmd (tải khoảng 16 MB); không có thì dùng gói đủ, không phải gói -gon."
}
exit $code
