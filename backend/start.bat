@echo off
REM Always run from the folder this script lives in, never from wherever it was
REM launched (double-click, a Desktop copy, a shortcut with the wrong "Start in").
cd /d "%~dp0"

echo.
echo ======================================
echo  Tax Research Assistant - Backend
echo ======================================
echo.
echo  Running from: %CD%
echo.

py --version >nul 2>&1
if errorlevel 1 goto :nopython

if not exist "venv\Scripts\python.exe" goto :setup
goto :dependencies

:nopython
echo ERROR: The Windows Python launcher ^("py"^) could not find an installed Python runtime.
echo Install Python 3.10 or newer from https://www.python.org/downloads/windows/
echo and ensure it is registered with the Python launcher.
pause
exit /b 1

:setup
echo First-time setup: creating virtual environment...
py -3 -m venv venv
if errorlevel 1 goto :failed
echo.

:dependencies
echo Checking backend dependencies...
venv\Scripts\python -m pip install -r requirements.txt --quiet
if errorlevel 1 goto :failed

:run
echo Starting the backend server...
echo Keep this window open while using the Chrome extension.
echo Press Ctrl+C to stop the server.
echo.
venv\Scripts\python main.py
set BACKEND_EXIT=%errorlevel%
echo.
echo Server stopped.
pause
exit /b %BACKEND_EXIT%

:failed
echo.
echo ERROR: Backend setup failed. Review the messages above.
pause
exit /b 1
