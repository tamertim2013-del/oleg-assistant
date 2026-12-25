@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Сначала запусти run.bat и дождись создания окружения.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -m pip install --upgrade yt-dlp
if errorlevel 1 goto :fail
echo yt-dlp установлен в окружение Олега.
pause
exit /b 0
:fail
echo Не удалось установить yt-dlp. Проверь интернет и сообщения выше.
pause
exit /b 1
