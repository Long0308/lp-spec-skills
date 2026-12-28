# Mở trang nhập hai thư mục trên trình duyệt (chỉ máy này truy cập được). Đóng cửa sổ này là tắt trang.
param([int]$Cong = 8791, [switch]$KhongMo)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot '_moi_truong.ps1')
if ($notReady) { Stop-WithHelp $notReady }
$used = [Net.NetworkInformation.IPGlobalProperties]::GetIPGlobalProperties().GetActiveTcpListeners() | ForEach-Object { $_.Port }
$first = $Cong
while ($Cong -in $used) { $Cong++ }
if ($Cong -ne $first) { "Cổng $first đang có chương trình khác dùng, chuyển sang $Cong." }
"Trang web: http://127.0.0.1:$Cong/"
if (-not $KhongMo) { Start-Job { Start-Sleep 3; Start-Process "http://127.0.0.1:$using:Cong/" } | Out-Null }
& $py -P -X utf8 -m uvicorn lpspec.api:app --app-dir (Join-Path $skill 'core') --host 127.0.0.1 --port $Cong
