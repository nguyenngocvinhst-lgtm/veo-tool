@echo off
chcp 65001 >nul
title Cai dat Veo Tool
cd /d "%~dp0"
if not exist "%~dp0installer\install.ps1" (
  echo Khong thay thu muc installer. Hay GIAI NEN HET file zip roi bam CAI_DAT.bat trong thu muc vua giai nen.
  pause
  exit /b 1
)
echo Dang cai Veo Tool. Vui long doi, KHONG tat cua so nay...
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0installer\install.ps1" %*
echo.
pause
