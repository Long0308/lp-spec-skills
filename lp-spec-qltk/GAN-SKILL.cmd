@echo off
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\gan_skill.ps1" %*
pause
