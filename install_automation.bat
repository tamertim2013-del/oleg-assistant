@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo ERROR: Python virtual environment was not found. Run run.bat once first.
  pause
  exit /b 1
)
echo [1/3] Installing Windows UI Automation and Playwright...
".venv\Scripts\python.exe" -m pip install --upgrade -r requirements-automation.txt
if errorlevel 1 goto :error
echo [2/3] Installing Playwright Chromium...
".venv\Scripts\python.exe" -m playwright install chromium
if errorlevel 1 goto :error
echo [3/3] Checking automation modules...
".venv\Scripts\python.exe" -c "from pywinauto import Desktop; from playwright.sync_api import sync_playwright; print('pywinauto and Playwright are ready')"
if errorlevel 1 goto :error
echo.
echo Automation components installed successfully.
echo Restart Oleg with run.bat.
pause
exit /b 0
:error
echo.
echo ERROR: Automation installation failed. Oleg's existing features are unchanged.
pause
exit /b 1
