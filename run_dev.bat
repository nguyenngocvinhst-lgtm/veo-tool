@echo off
chcp 65001 >nul
cd /d "%~dp0"
where python >nul 2>nul
if errorlevel 1 (
  echo Chua cai Python. Tai Python 3.12 tai https://www.python.org/downloads/ va TICK "Add python.exe to PATH".
  pause
  exit /b 1
)
if not exist .venv (
  echo Dang tao moi truong lan dau, vui long doi 1-3 phut...
  python -m venv .venv
)
call .venv\Scripts\activate.bat
python -m pip install -q --upgrade pip
python -m pip install -q -r requirements.txt
python main.py
if errorlevel 1 pause
