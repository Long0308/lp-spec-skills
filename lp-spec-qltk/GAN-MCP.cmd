@echo off
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\gan_mcp.ps1" %*
pause
