@echo off
title Raghu Campus Assistant
cd /d "%~dp0"

echo ========================================================
echo          Starting Raghu Campus Assistant...
echo   Please keep this window open while using the app!
echo ========================================================
echo.

:: 1. Find Python
set "PY_CMD="
where python >nul 2>&1 && set "PY_CMD=python"
if not defined PY_CMD (
    where py >nul 2>&1 && set "PY_CMD=py -3"
)
if not defined PY_CMD (
    echo [ERROR] Python is not installed on this computer.
    echo.
    echo Please download and install Python from:
    echo   https://www.python.org/downloads/
    echo IMPORTANT: Check the box "Add Python to PATH" during install.
    echo.
    pause
    exit /b 1
)

:: 2. Create .env from .env.example on first run
if not exist ".env" (
    if exist ".env.example" (
        copy /Y ".env.example" ".env" >nul
        echo [OK] Created default .env settings file.
    )
)

:: 3. Create virtual environment & install packages on first run only
if not exist ".venv\Scripts\python.exe" (
    echo [Setup 1/2] Preparing local environment ^(first time only^)...
    %PY_CMD% -m venv .venv
    if errorlevel 1 (
        echo [ERROR] Could not create virtual environment.
        pause
        exit /b 1
    )
)

if not exist ".venv\.deps_installed" (
    echo [Setup 2/2] Installing required packages ^(first time only, may take 1-2 min^)...
    ".venv\Scripts\python.exe" -m pip install --upgrade pip >nul 2>&1
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt
    if errorlevel 1 (
        echo.
        echo [ERROR] Package installation failed. Check your internet connection and try again.
        pause
        exit /b 1
    )
    echo ok> ".venv\.deps_installed"
)

:: 4. Open browser automatically after 3 seconds
echo.
echo [OK] Opening browser at http://127.0.0.1:8000 ...
echo      (To stop the app later, just close this black window.)
echo.
start "" cmd /c "timeout /t 3 /nobreak >nul & start http://127.0.0.1:8000"

:: 5. Start the app server
".venv\Scripts\python.exe" run.py
echo.
echo Server stopped.
pause
