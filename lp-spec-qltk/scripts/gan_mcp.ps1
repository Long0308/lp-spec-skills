<#
  Đăng ký máy chủ MCP lp-spec-qltk vào các chương trình AI có trên máy này (Claude Desktop, Claude Code, Codex, Cursor, VS Code, Gemini, Windsurf, Kiro, OpenCode),
  để chúng gọi thẳng các công cụ qltk_*. Không cần quyền quản trị. Mỗi tệp cấu hình được sao lưu một lần trước khi ghi.

    scripts\gan_mcp.ps1            đăng ký
    scripts\gan_mcp.ps1 -Go        gỡ đúng mục đã thêm; bộ cài tự gọi khi gỡ chương trình
    scripts\gan_mcp.ps1 -Thu       chỉ báo sẽ làm gì
    scripts\gan_mcp.ps1 -In        in đoạn cấu hình để tự dán tay
    scripts\gan_mcp.ps1 -Chi claude-desktop,codex
#>
param([switch]$Go, [switch]$Thu, [switch]$In, [string]$Chi = '')
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot '_moi_truong.ps1')
if ($notReady) { Stop-WithHelp $notReady }
$a = @()
if ($Go) { $a += '--go' }
if ($Thu) { $a += '--thu' }
if ($In) { $a += '--in' }
if ($Chi) { $a += '--chi', $Chi }
$ErrorActionPreference = 'Continue'
& $py -B -X utf8 (Join-Path $skill 'scripts\gan_mcp.py') @a
exit $LASTEXITCODE
