@echo off
chcp 65001 >nul
cd /d "%~dp0"
set "PY=D:\fistula_venv\Scripts\python.exe"
if not exist "%PY%" set "PY=python"
"%PY%" main_game.py %*
if errorlevel 1 pause
