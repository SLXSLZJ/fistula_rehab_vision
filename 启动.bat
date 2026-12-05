@echo off
chcp 65001 >nul
cd /d "%~dp0"
"D:\fistula_venv\Scripts\python.exe" main.py
if errorlevel 1 pause
