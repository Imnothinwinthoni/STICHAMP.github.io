@echo off
cd /d "%~dp0"
start "STI CHAMP" http://127.0.0.1:8000
py app.py
if errorlevel 1 python app.py
pause
