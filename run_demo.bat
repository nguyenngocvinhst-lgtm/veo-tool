@echo off
chcp 65001 >nul
cd /d "%~dp0"
REM CHE DO GIA LAP: khong goi Google, khong ton tien, chi de thu giao dien
set VEO_FAKE=1
call run_dev.bat
