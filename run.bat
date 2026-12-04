@echo off
rem Start SmartPark on Windows. Examples:  run.bat --demo    run.bat --device 1    run.bat --video clip.mp4
rem The first time it installs everything it needs (setup_windows.bat).
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe goto setup
.venv\Scripts\python.exe -c "import flask, cv2, numpy" >nul 2>nul
if errorlevel 1 goto setup
goto start

:setup
echo SmartPark is not installed yet - running setup_windows.bat first ...
call setup_windows.bat nopause
if errorlevel 1 (
  pause
  exit /b 1
)

:start
.venv\Scripts\python.exe backend\app.py %*
