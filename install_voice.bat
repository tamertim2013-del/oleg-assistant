﻿@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo ERROR: .venv was not found. Start Oleg once with run.bat first.
    echo.
    pause
    exit /b 1
)
echo Installing / repairing local speech-recognition components...
echo Primary ASR: GigaAM v4 ONNX INT8 on CPU.
echo Automatic fallback: Whisper Small.
echo Offline text-to-speech: Piper TTS (Russian Dmitri voice).
echo PyAV is pinned below 19 for faster-whisper compatibility.
".venv\Scripts\python.exe" -m pip install --upgrade -r requirements-voice.txt
if errorlevel 1 goto :install_error
echo.
echo Checking installed voice dependency versions...
".venv\Scripts\python.exe" -c "import importlib.metadata as m, onnx_asr, onnxruntime, sounddevice, av, piper_tts, numpy; print('onnx-asr:', m.version('onnx-asr')); print('ONNX Runtime:', m.version('onnxruntime')); print('faster-whisper:', m.version('faster-whisper')); print('PyAV:', av.__version__); print('Piper TTS:', m.version('piper-tts')); print('NumPy:', numpy.__version__); providers = onnxruntime.get_available_providers(); print('ONNX providers:', ', '.join(providers)); raise SystemExit(1 if int(av.__version__.split('.')[0]) >= 19 or 'CPUExecutionProvider' not in providers else 0)"
if errorlevel 1 goto :check_error
echo.
echo Downloading the Russian Piper voice model (about 63 MB)...
".venv\Scripts\python.exe" scripts\download_piper_voice.py
if errorlevel 1 goto :download_error
echo.
echo Speech and voice-output dependencies are installed.
echo GigaAM v4 ONNX INT8 and Whisper Small models download on first use.
echo Piper Russian voice model is stored locally under %%LOCALAPPDATA%%\OlegAssistant\models\piper.
echo First GigaAM use requires internet access to Hugging Face; later inference is local.
echo.
pause
endlocal
exit /b 0

:install_error
echo.
echo ERROR: Voice components could not be installed. Check the messages above.
echo.
pause
endlocal
exit /b 1

:download_error
echo.
echo ERROR: Piper voice model download failed. Check the internet connection and retry.
echo.
pause
endlocal
exit /b 1

:check_error
echo.
echo ERROR: Voice dependency check failed. Review the versions above.
echo.
pause
endlocal
exit /b 1
