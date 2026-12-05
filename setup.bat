@echo off
setlocal
cd /d "%~dp0"
title discord-aux-cord - Setup
echo.
echo ==================================================
echo   discord-aux-cord: one-time setup
echo ==================================================
echo.

REM ---- 1. Find Python 3.11+ -----------------------------------------------
set "PY="
py -3.12 -c "import sys" >nul 2>nul && set "PY=py -3.12"
if defined PY goto have_python
py -3 -c "import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)" >nul 2>nul && set "PY=py -3"
if defined PY goto have_python

echo Python 3.11+ not found. Installing Python 3.12 with winget...
echo (click Yes if Windows asks for permission)
echo.
winget install -e --id Python.Python.3.12 --accept-source-agreements --accept-package-agreements
echo.
echo ==================================================
echo   Python installed. CLOSE this window and
echo   double-click setup.bat again.
echo ==================================================
pause
exit /b

:have_python
echo [1/3] Using Python:
%PY% --version

REM ---- 2. Virtual environment + packages -----------------------------------
echo.
echo [2/3] Installing packages (takes a minute the first time)...
if not exist ".venv\Scripts\python.exe" %PY% -m venv .venv
if errorlevel 1 goto failed
".venv\Scripts\python.exe" -m pip install --upgrade pip --quiet
".venv\Scripts\python.exe" -m pip install -r requirements.txt --quiet
if errorlevel 1 goto failed
echo     Done.

REM ---- 3. Check for VB-CABLE ------------------------------------------------
echo.
echo [3/3] Checking for VB-CABLE virtual audio cable...
".venv\Scripts\python.exe" -c "import sounddevice as sd, sys; sys.exit(0 if any('CABLE Output' in d['name'] for d in sd.query_devices()) else 1)"
if errorlevel 1 goto need_cable
echo     Found it.
echo.
echo ==================================================
echo   Setup complete! Follow the rest of README.md,
echo   then double-click start.bat
echo ==================================================
pause
exit /b

:need_cable
echo.
echo     VB-CABLE is NOT installed. Opening the download page...
echo     1. Download the "VBCABLE_Driver_Pack" zip and unzip it
echo     2. Right-click VBCABLE_Setup_x64.exe -^> Run as administrator -^> Install Driver
echo     3. Reboot your PC
echo     4. Double-click setup.bat again
start "" "https://vb-audio.com/Cable/"
pause
exit /b

:failed
echo.
echo Something went wrong above. Screenshot the error and send it over.
pause
exit /b 1
