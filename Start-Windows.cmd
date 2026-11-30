@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  where py >nul 2>nul
  if errorlevel 1 (
    echo Install Python 3.11 and the Python launcher first. See README.md.
    pause
    exit /b 1
  )
  py -3.11 -m venv .venv
  if errorlevel 1 goto :fail
)
".venv\Scripts\python.exe" -c "from PIL import Image" >nul 2>nul
if errorlevel 1 (
  ".venv\Scripts\python.exe" -m pip install -r requirements.txt
  if errorlevel 1 goto :fail
)
echo Open http://127.0.0.1:8765 in your browser. Keep this window open.
".venv\Scripts\python.exe" app.py
if not errorlevel 1 exit /b 0
:fail
echo Setup or launch failed. See README.md.
pause
exit /b 1
