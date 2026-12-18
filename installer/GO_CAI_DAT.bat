@echo off
chcp 65001 >nul
title Go cai dat Veo Tool
echo Go Veo Tool khoi may? Cai dat va key van duoc giu lai.
choice /C YN /M "Bam Y de go, N de huy"
if errorlevel 2 exit /b 0
copy /y "%~dp0install.ps1" "%TEMP%\veotool_uninstall.ps1" >nul
cd /d "%TEMP%"
powershell -NoProfile -ExecutionPolicy Bypass -File "%TEMP%\veotool_uninstall.ps1" -Uninstall
pause
