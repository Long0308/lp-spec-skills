<#
  Lấy các công cụ mã nguồn mở vào vendor/. Máy mới thì chạy scripts\cai_dat.ps1 (tạo môi trường Python rồi gọi tệp này).
  Chạy lại nhiều lần được: thứ nào đã có và ĐÚNG SHA-256 thì bỏ qua. SHA lệch thì DỪNG, không dùng.

  Dùng:  powershell -NoProfile -File scripts\cai_cong_cu.ps1 -Python <python.exe của môi trường> [-DoiChung]

  Phiên bản ghim (đo 22/12/2026):
    vslavik/diff-pdf      v0.6.0   diff-pdf-win-0.6.0.zip        GPL-2.0   (chỉ GỌI như chương trình ngoài)
    wiera987/PDFComp      v3.3.0   PDFComp.3.3.0.zip             Apache-2.0
    red6/pdfcompare       1.2.3    pdfcompare-1.2.3-full.jar     Apache-2.0 (cần Java)
    gsap                  3.13.0   gsap.min.js, ScrollTrigger    GSAP standard license (miễn phí)
    daugf2527/maiyulao-cad v12.0.0 maiyulao-cad-v12.0.0-windows-x86_64.zip  AGPL-3.0 (chỉ GỌI)
    Kentucky-ai/opentakeoff @114fd734 (sparse: backend/, docs/design/)       AGPL-3.0 (chỉ GỌI)
    PyPI: pdf-diff 0.9.3 (CC0, cần pdftotext của Poppler) · compare-pdf 0.2 (MIT) · onnxruntime
    Mặc định chỉ lấy thứ lõi dùng: maiyulao-cad, opentakeoff, gsap. -DoiChung lấy thêm diff-pdf, PDFComp, pdfcompare (soi chéo kết quả).
#>
param(
    [Parameter(Mandatory = $true)][string]$Python,
    [switch]$DoiChung
)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'       # thanh tiến độ của PowerShell 5.1 làm việc tải chậm đi nhiều lần
$skill  = Split-Path -Parent $PSScriptRoot
$vendor = Join-Path $skill 'vendor'
$tai    = Join-Path $vendor '_tai'
New-Item -ItemType Directory -Force $tai | Out-Null

function Get-Pinned([string]$Url, [string]$Dst, [string]$Sha) {
    if (Test-Path -LiteralPath $Dst) {
        if ((Get-FileHash -LiteralPath $Dst -Algorithm SHA256).Hash -eq $Sha.ToUpper()) { return "có sẵn" }
        Remove-Item -LiteralPath $Dst -Force
    }
    try { Invoke-WebRequest -Uri $Url -OutFile $Dst -UseBasicParsing }
    catch { throw "không tải được $Url ($($_.Exception.Message))`n  Máy này không ra được Internet thì tải tệp đó ở máy khác, chép vào $Dst rồi bấm lại CAI-DAT.cmd. SHA-256 phải là $Sha" }
    $got = (Get-FileHash -LiteralPath $Dst -Algorithm SHA256).Hash
    if ($got -ne $Sha.ToUpper()) { throw "SHA-256 lệch cho $Dst, không dùng tệp này`n  cần $Sha`n  có  $got" }
    return "đã tải"
}

$pins = @(
    @{ ten = 'diff-pdf';   url = 'https://github.com/vslavik/diff-pdf/releases/download/v0.6.0/diff-pdf-win-0.6.0.zip';
       dst = (Join-Path $tai 'diff-pdf-win-0.6.0.zip'); sha = '2c81a2c4d68775c794429a348374ef3db2d8503540bc564169f45c3bd3ef6de5'; bung = (Join-Path $vendor 'diff-pdf') },
    @{ ten = 'PDFComp';    url = 'https://github.com/wiera987/PDFComp/releases/download/v3.3.0/PDFComp.3.3.0.zip';
       dst = (Join-Path $tai 'PDFComp.3.3.0.zip');       sha = 'f22cce744ce1ab10922b97e736e38318fa9e81b40c2814a4a4cec35d2e313ea6'; bung = (Join-Path $vendor 'PDFComp') },
    @{ ten = 'pdfcompare'; url = 'https://repo1.maven.org/maven2/de/redsix/pdfcompare/1.2.3/pdfcompare-1.2.3-full.jar';
       dst = (Join-Path $vendor 'pdfcompare\pdfcompare-1.2.3-full.jar'); sha = '83761e27e9f011f51b74ca0fc512626adefbf5bf89561b15f884649c68ae5d15'; bung = $null },
    @{ ten = 'maiyulao-cad'; url = 'https://github.com/daugf2527/maiyulao-cad/releases/download/v12.0.0/maiyulao-cad-v12.0.0-windows-x86_64.zip';
       dst = (Join-Path $tai 'maiyulao-cad-v12.0.0-windows-x86_64.zip'); sha = '79f54ec51bd602f2ac6b1a3a634ffe06c2aca63a0891a2bb3e23d4cb4fc1b109'; bung = (Join-Path $vendor 'maiyulao-cad\bin') },
    @{ ten = 'gsap';       url = 'https://cdn.jsdelivr.net/npm/gsap@3.13.0/dist/gsap.min.js';
       dst = (Join-Path $vendor 'gsap\gsap.min.js');     sha = '96c01b81f44a3290e2b4532f55e2c9534b2adc43273a19f3756b2cb41f0fd0b6'; bung = $null },
    @{ ten = 'ScrollTrigger'; url = 'https://cdn.jsdelivr.net/npm/gsap@3.13.0/dist/ScrollTrigger.min.js';
       dst = (Join-Path $vendor 'gsap\ScrollTrigger.min.js'); sha = '308219390e5e3b84cda0c481e70caa9820883ae10bda44e6e9a149a81aac4b3f'; bung = $null }
)
foreach ($p in $pins) {
    if (-not $DoiChung -and $p.ten -in 'diff-pdf', 'PDFComp', 'pdfcompare') { continue }
    if ($p.ten -eq 'maiyulao-cad' -and (Get-ChildItem -LiteralPath $p.bung -Recurse -Filter 'maiyulao-cad.exe' -ErrorAction SilentlyContinue)) { "{0,-14} {1}" -f $p.ten, 'có sẵn trong gói'; continue }
    New-Item -ItemType Directory -Force (Split-Path -Parent $p.dst) | Out-Null
    $kq = Get-Pinned $p.url $p.dst $p.sha
    if ($p.bung) { Expand-Archive -LiteralPath $p.dst -DestinationPath $p.bung -Force }
    "{0,-14} {1}" -f $p.ten, $kq
}

# Mã nguồn AGPL-3.0 chỉ để GỌI qua tiến trình con (core\lpspec\ext_revision.py) — không chép vào lõi
function Get-SparseRepo([string]$Repo, [string]$Commit, [string]$Dst, [string[]]$Paths) {
    if ((Test-Path (Join-Path $Dst '.git')) -and ((git -C $Dst rev-parse HEAD) -eq $Commit)) { return "có sẵn @ $($Commit.Substring(0,8))" }
    if (-not (Test-Path (Join-Path $Dst '.git'))) { git clone --filter=blob:none --no-checkout "https://github.com/$Repo.git" $Dst | Out-Null }
    git -C $Dst sparse-checkout init --no-cone | Out-Null
    git -C $Dst sparse-checkout set @Paths | Out-Null
    git -C $Dst fetch --filter=blob:none origin $Commit | Out-Null
    git -C $Dst checkout --detach $Commit | Out-Null
    if ((git -C $Dst rev-parse HEAD) -ne $Commit) { throw "không lấy được opentakeoff từ https://github.com/$Repo (bản $Commit)`n  So sánh vẫn chạy, chỉ phần đo khối lượng tuyến bị bỏ. Có Internet vào github.com thì bấm lại CAI-DAT.cmd, không có thì dùng gói đủ." }
    return "đã lấy @ $($Commit.Substring(0,8))"
}
$ot = Join-Path $vendor 'opentakeoff'
if (Test-Path -LiteralPath (Join-Path $ot 'backend')) { "{0,-14} {1}" -f 'opentakeoff', 'có sẵn' }
elseif (Get-Command git -ErrorAction SilentlyContinue) {
    "{0,-14} {1}" -f 'opentakeoff', (Get-SparseRepo 'Kentucky-ai/opentakeoff' '114fd734b52b3bb340add6248fa49a77d09cf412' $ot @('/backend/', '/docs/design/', '/LICENSE', '/NOTICE'))
}
else { Write-Warning "Máy chưa có git nên chưa lấy được opentakeoff: phần so sánh vẫn chạy, phần đo khối lượng tuyến sẽ bỏ qua. Muốn có thì cài Git từ https://git-scm.com rồi bấm lại CAI-DAT.cmd." }

# opentakeoff cần pypdfium2 mới (đã chạy với 5.16.0 + pypdf 7.4.2): để RIÊNG trong _pydeps, không trộn vào môi trường chung
$deps = Join-Path $ot '_pydeps'
if ((Test-Path -LiteralPath (Join-Path $ot 'backend')) -and -not (Test-Path -LiteralPath (Join-Path $deps 'pypdfium2'))) {
    & $Python -m pip install --disable-pip-version-check -q --no-deps --target $deps 'pypdfium2==5.16.0' 'pypdf==7.4.2'
    if ($LASTEXITCODE -ne 0) { throw 'chưa cài được pypdfium2 và pypdf cho opentakeoff từ pypi.org, phần đo khối lượng tuyến bị bỏ. Có Internet thì bấm lại CAI-DAT.cmd.' }
}

# Bảng VNI: máy có nguồn gốc thì chép lại nguyên byte, máy khác dùng bản đi kèm; cả hai đều qua cổng
$gate = @((Join-Path $skill 'cong\kiem_vni.py'))
$env:PYTHONPATH = Join-Path $skill 'core'
if ((& $Python -X utf8 -c "from lpspec.config import VNI_SOURCE; print(VNI_SOURCE.is_file())") -eq 'True') { $gate += '--dong-bo' }
& $Python -X utf8 @gate
if ($LASTEXITCODE -ne 0) { throw 'Cổng VNI đỏ' }
if ($DoiChung) {
    foreach ($c in 'java', 'pdftotext') {
        if (-not (Get-Command $c -ErrorAction SilentlyContinue)) { Write-Warning "Không thấy '$c' trên PATH: công cụ đối chứng cần nó sẽ bị bỏ qua (pdfcompare cần java, pdf-diff cần pdftotext)" }
    }
}
'XONG phần công cụ.'
