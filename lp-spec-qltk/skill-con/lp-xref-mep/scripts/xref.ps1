# Gọi lõi lp-spec-qltk từ skill con:   scripts\xref.ps1 dung -p <hồ sơ> can-ho 37/CH02
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$con = Split-Path -Parent $PSScriptRoot
$thu = @((Join-Path $con '..\..'), (Join-Path $con '..\lp-spec-qltk'), $env:LPSPEC_HOME, (Join-Path $env:LOCALAPPDATA 'Programs\lp-spec-qltk\lp-spec-qltk'))   # bản thật, skill cạnh nhau trong IDE, biến môi trường, bộ cài .msi
$loi = $thu | Where-Object { $_ -and (Test-Path -LiteralPath (Join-Path $_ 'core\lpspec\xref\service.py')) } | Select-Object -First 1
if (-not $loi) { Write-Host 'Không thấy lõi lp-spec-qltk (bản có core\lpspec\xref). Cài lp-spec-qltk trước, hoặc đặt biến LPSPEC_HOME.'; exit 2 }
$ErrorActionPreference = 'Continue'
& (Join-Path $loi 'scripts\lpspec.ps1') xref @args
exit $LASTEXITCODE
