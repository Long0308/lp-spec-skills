# Gọi lõi trên mọi máy: tự tìm đúng Python (bộ cài .msi, môi trường riêng, máy phát triển) rồi chuyển nguyên tham số.  scripts\lpspec.ps1 --job <tên> tom-tat
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot '_moi_truong.ps1')
if ($notReady) { Stop-WithHelp $notReady }
$ErrorActionPreference = 'Continue'
& $py -P -X utf8 -m lpspec @args
exit $LASTEXITCODE
