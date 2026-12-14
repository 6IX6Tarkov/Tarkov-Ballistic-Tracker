@echo off
cd /d "%~dp0"
py -m pip show PySide6 >nul 2>&1
if errorlevel 1 py -m pip install -r requirements.txt
py main.py
if errorlevel 1 pause
