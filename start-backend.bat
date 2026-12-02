@echo off
setlocal enabledelayedexpansion
title ALOA V3 - Local Backend (Port 8000)
color 0B
echo.
echo  ==========================================================
echo   ALOA V3 - Local Windows Backend (Port 8000)
echo   Folder: %~dp0
echo  ==========================================================
echo.

cd /d "%~dp0"
set PYTHONIOENCODING=utf-8

:: Activate local venv if present
if exist ".venv\Scripts\activate.bat" (
    call ".venv\Scripts\activate.bat"
) else if exist "venv\Scripts\activate.bat" (
    call "venv\Scripts\activate.bat"
)

:: Cleanly stop any existing process tree holding port 8000 (including --reload parent)
python -c "import psutil, subprocess; pids={c.pid for c in psutil.net_connections(kind='inet') if c.laddr.port==8000 and c.status=='LISTEN' and c.pid}; [subprocess.run(['taskkill','/PID',str(r.pid),'/T','/F'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) for pid in pids for r in [(lambda p: (lambda f: f(f, p))(lambda self, x: self(self, x.parent()) if x.parent() and any(k in x.parent().name().lower() for k in ('python','uvicorn')) else x))(psutil.Process(pid))]]" >nul 2>&1

:: Fallback port check in case psutil is missing in a fresh venv
for /f "tokens=5" %%a in ('netstat -aon ^| findstr ":8000 " ^| findstr "LISTENING"') do (
    if not "%%a"=="0" (
        taskkill /PID %%a /T /F >nul 2>&1
    )
)

python -c "import time; time.sleep(1)" >nul 2>&1

echo  [OK] Starting ALOA-V3-GitHub backend at http://localhost:8000
echo  [TIP] Keep this terminal window open while using Exam Pilot.
echo        Press F8, 2x Esc, or Ctrl+Alt+S anytime during quiz to stop.
echo.

python -m uvicorn backend.server:app --host 0.0.0.0 --port 8000
if errorlevel 1 (
    echo.
    echo  [WARN] 'python' failed, trying 'py -3'...
    py -3 -m uvicorn backend.server:app --host 0.0.0.0 --port 8000
)

echo.
pause
