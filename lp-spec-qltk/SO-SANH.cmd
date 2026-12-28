@echo off
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\so_sanh.ps1" %*
pause
