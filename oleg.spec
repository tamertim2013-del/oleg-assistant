# PyInstaller spec for Windows x64 / Python 3.12. Build on Windows.
from pathlib import Path
from PyInstaller.utils.hooks import collect_all, collect_data_files, collect_submodules

ROOT = Path(SPECPATH)
datas = [
    (str(ROOT / "app" / "webui"), "app/webui"),
    (str(ROOT / "app" / "skills" / "figma" / "plugin"), "app/skills/figma/plugin"),
]

# The Windows CI build downloads and verifies the pinned DeskDive release.
# Local builds remain possible without the optional binary.
deskdive_runtime = ROOT / "tools" / "deskdive"
if (deskdive_runtime / "deskdive.exe").is_file():
    datas.append((str(deskdive_runtime), "tools/deskdive"))
binaries = []
hiddenimports = [
    "PySide6.QtWebEngineCore",
    "PySide6.QtWebEngineWidgets",
    "PySide6.QtWebChannel",
    "playwright.sync_api",
    "pywinauto",
    "sounddevice",
    "onnx_asr",
    "faster_whisper",
    "av",
    "piper_tts",
]

# Runtime packages are collected selectively. Avoid bundling test suites,
# training-only Piper modules and NumPy's optional test tree into the desktop app.
for package in ("pywinauto", "playwright", "sounddevice", "onnx_asr", "faster_whisper", "av"):
    try:
        package_data, package_binaries, package_imports = collect_all(package)
        datas += package_data
        binaries += package_binaries
        hiddenimports += package_imports
    except Exception:
        # These packages are optional; their runtime adapters report a clear
        # installation message when the corresponding feature is unavailable.
        pass

# Piper runtime needs its phonemizer resources, not the training toolchain.
try:
    datas += collect_data_files("piper_tts")
    hiddenimports += collect_submodules(
        "piper_tts",
        filter=lambda name: not name.startswith("piper_tts.train"),
    )
except Exception:
    pass

# NumPy is discovered by normal import analysis and its dedicated PyInstaller
# hook. collect_all("numpy") would unnecessarily bundle NumPy's test packages.
a = Analysis(
    [str(ROOT / "app" / "main.py")],
    pathex=[str(ROOT)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tkinter", "pytest", "numpy.tests", "numpy.typing.tests"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="Олег",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="Олег",
)
