@echo off
rem One-time setup on Windows (needs internet). run.bat calls this by itself the first time.
rem Uses long timeouts and retries for slow connections.
cd /d "%~dp0"
set "PYLAUNCH="
where py >nul 2>nul && set "PYLAUNCH=py"
if not defined PYLAUNCH (
  where python >nul 2>nul && set "PYLAUNCH=python"
)
if not defined PYLAUNCH (
  echo.
  echo Python was not found. Install it from https://www.python.org/downloads/
  echo and tick "Add python.exe to PATH" during installation. Then run this again.
  goto end_fail
)
if not exist .venv\Scripts\python.exe (
  echo Creating the Python environment in .venv ...
  %PYLAUNCH% -m venv .venv
  if errorlevel 1 goto venv_fail
)
echo Installing Flask, OpenCV and NumPy (first time only, a few minutes) ...
.venv\Scripts\python.exe -m pip install --disable-pip-version-check --default-timeout=120 --retries 10 -r backend\requirements.txt
if errorlevel 1 goto pip_fail
echo.
echo Done. Start SmartPark with:  run.bat --demo   then open http://127.0.0.1:5000
goto end_ok

:venv_fail
echo Could not create the .venv folder. Delete it if it exists and run this again.
goto end_fail
:pip_fail
echo.
echo Installing failed - usually the internet connection dropped. Run setup_windows.bat again.
goto end_fail

:end_fail
if /i not "%~1"=="nopause" pause
exit /b 1
:end_ok
if /i not "%~1"=="nopause" pause
exit /b 0
