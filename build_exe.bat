@echo off
setlocal
cd /d "%~dp0"
py -m pip install -r requirements.txt
if errorlevel 1 exit /b 1
py -m PyInstaller --noconfirm --clean --onedir --windowed --name TarkovBallisticTracker --add-data "data;data" main.py
if errorlevel 1 exit /b 1
echo.
echo Build complete: dist\TarkovBallisticTracker\TarkovBallisticTracker.exe
pause
