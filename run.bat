@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"

where py >nul 2>&1
if errorlevel 1 goto :no_launcher
py -3.12 --version >nul 2>&1
if errorlevel 1 goto :no_python

if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" -c "import sys; raise SystemExit(0 if sys.version_info[:2] == (3, 12) else 1)" >nul 2>&1
    if errorlevel 1 (
        echo Existing virtual environment is not Python 3.12. Recreating it...
        rmdir /s /q ".venv"
        if exist ".venv" goto :setup_error
    )
)

if not exist ".venv\Scripts\python.exe" (
    echo [1/3] Creating Python 3.12 virtual environment...
    py -3.12 -m venv .venv
    if errorlevel 1 goto :setup_error
)

echo [2/3] Installing dependencies...
".venv\Scripts\python.exe" -m pip install --upgrade pip
if errorlevel 1 goto :setup_error
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto :setup_error

echo [3/3] Starting Oleg...
".venv\Scripts\python.exe" -m app.main
if errorlevel 1 goto :app_error
goto :end

:no_launcher
echo ERROR: Python Launcher (py) was not found. Please repair the Python Launcher installation.
goto :pause

:no_python
echo ERROR: Python 3.12 was not found. This project is configured for Python 3.12 x64.
goto :pause

:setup_error
echo ERROR: Project setup failed. Check the messages above and your internet connection.
goto :pause

:app_error
echo ERROR: Oleg stopped with an error. Check the messages above.
goto :pause

:pause
echo.
pause
:end
endlocal
