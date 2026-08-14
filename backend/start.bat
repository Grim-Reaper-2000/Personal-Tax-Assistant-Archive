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

set PYTHON=C:\Users\6069991\AppData\Local\Python\bin\python.exe

if not exist ".env" goto :noenv
if not exist "venv" goto :setup
goto :run

:noenv
echo ERROR: No .env file found.
echo Please copy ".env.example" to ".env" and fill in your API keys.
pause
exit /b 1

:setup
echo First-time setup: creating virtual environment...
"%PYTHON%" -m venv venv
echo Installing required packages, this takes a minute...
venv\Scripts\pip install -r requirements.txt --quiet
echo Done!
echo.
goto :run

:run
echo Starting the backend server...
echo Keep this window open while using the Chrome extension.
echo Press Ctrl+C to stop the server.
echo.
venv\Scripts\python main.py
echo.
echo Server stopped.
pause
