@echo off
cd /d "%~dp0"
title discord-aux-cord
if not exist ".venv\Scripts\python.exe" (
    echo Run setup.bat first!
    pause
    exit /b
)
".venv\Scripts\python.exe" bot.py
pause
