# PyInstaller spec for Windows x64 / Python 3.12. Build on Windows.
from pathlib import Path
from PyInstaller.utils.hooks import collect_all
from PyInstaller.utils.hooks import collect_submodules

ROOT = Path(SPECPATH)
datas = [(str(ROOT / 'app' / 'webui'), 'app/webui'), (str(ROOT / 'app' / 'skills' / 'figma' / 'plugin'), 'app/skills/figma/plugin')]
binaries = []
hiddenimports = ['PySide6.QtWebEngineCore', 'PySide6.QtWebEngineWidgets', 'PySide6.QtWebChannel']

# Optional feature packages are bundled only when installed in the build venv.
for package in ('pywinauto', 'playwright', 'sounddevice', 'onnx_asr', 'faster_whisper', 'av', 'piper_tts', 'numpy'):
    try:
        d, b, h = collect_all(package)
        datas += d
        binaries += b
        hiddenimports += h
    except Exception:
        pass

# Qt WebEngine resources and translations are collected by the PyInstaller Qt hooks.
a = Analysis(
    [str(ROOT / 'app' / 'main.py')],
    pathex=[str(ROOT)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[], hooksconfig={}, runtime_hooks=[], excludes=['tkinter'],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, [], exclude_binaries=True, name='Олег',
    debug=False, bootloader_ignore_signals=False, strip=False, upx=False,
    console=False, disable_windowed_traceback=False,
)
coll = COLLECT(
    exe, a.binaries, a.datas, strip=False, upx=False, upx_exclude=[],
    name='Олег',
)
