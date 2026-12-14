@echo off
python -m pip install -r requirements.txt pyinstaller
pyinstaller --noconfirm --clean --windowed --name Tarkov-Ballistic-Tracker --add-data "data;data" --collect-all PySide6 main.py
pause
