@echo off
setlocal EnableExtensions
chcp 65001 >nul
cd /d "%~dp0"
set "PYTHONUTF8=1"

echo ============================================
echo   OLEG DESKTOP 4.2.0-dev1 - WINDOWS BUILD
echo ============================================
echo Project folder: %CD%
echo.

where py >nul 2>&1
if errorlevel 1 goto no_launcher
py -3.12 --version >nul 2>&1
if errorlevel 1 goto no_python312

if exist ".build-venv\Scripts\python.exe" goto activate_venv
py -3.12 -m venv .build-venv
if errorlevel 1 goto fail

:activate_venv
call ".build-venv\Scripts\activate.bat"
if errorlevel 1 goto fail
python --version
python -m pip install --upgrade pip
if errorlevel 1 goto fail
python -m pip install -r requirements.txt "pyinstaller>=6.11,<7"
if errorlevel 1 goto fail

if not exist requirements-voice.txt goto skip_voice
echo Installing voice dependencies...
python -m pip install -r requirements-voice.txt
if errorlevel 1 goto fail
:skip_voice

if not exist requirements-automation.txt goto skip_automation
echo Installing automation dependencies...
python -m pip install -r requirements-automation.txt
if errorlevel 1 goto fail