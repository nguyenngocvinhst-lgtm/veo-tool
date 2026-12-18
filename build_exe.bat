@echo off
chcp 65001 >nul
REM Đóng gói thành VeoTool.exe (cần cài Python 3.11+ trên Windows)
cd /d "%~dp0"
python -m pip install -r requirements.txt pyinstaller
python -m PyInstaller --noconfirm --windowed --name VeoTool --collect-all imageio_ffmpeg --collect-all playwright --collect-submodules google.genai --collect-data google.genai --add-data "veo_tool/samples;veo_tool/samples" main.py
echo.
echo Xong! File chạy: dist\VeoTool\VeoTool.exe
pause
