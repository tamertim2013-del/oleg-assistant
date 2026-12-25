@echo off
setlocal EnableExtensions
chcp 65001 >nul
cd /d "%~dp0"
set "PYTHONUTF8=1"

echo ============================================
echo   OLEG DESKTOP 4.2.0-dev2 - WINDOWS BUILD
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
:skip_automation

echo.
echo Building Oleg.exe with PyInstaller...
python -m PyInstaller --noconfirm --clean oleg.spec
if errorlevel 1 goto fail

where ISCC >nul 2>&1
if errorlevel 1 goto no_inno_setup
ISCC Oleg_Setup.iss
if errorlevel 1 goto fail
goto build_complete

:no_inno_setup
echo Inno Setup not found. Portable EXE folder is ready; installer step skipped.
goto build_complete

:no_launcher
echo ERROR: Python Launcher 'py' was not found.
echo Install Python 3.12 x64 from python.org and enable the Python Launcher.
goto fail

:no_python312
echo ERROR: Python 3.12 was not found through 'py -3.12'.
echo Install Python 3.12 x64 and try again.
goto fail

:build_complete
echo.
echo BUILD COMPLETE: dist\Олег\Олег.exe
echo Copy the complete dist\Олег folder; do not copy Олег.exe alone.
echo Ollama remains a separate installed service. Models are not bundled.
pause
exit /b 0

:fail
echo.
echo BUILD FAILED. Review the error above.
echo You can copy the full output from this window for troubleshooting.
pause
exit /b 1
