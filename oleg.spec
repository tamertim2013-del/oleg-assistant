# PyInstaller spec for Windows x64 / Python 3.12. Build on Windows.
from pathlib import Path
from PyInstaller.utils.hooks import collect_all, collect_data_files, collect_submodules

ROOT = Path(SPECPATH)
datas = [
    (str(ROOT / "app" / "webui"), "app/webui"),
    (str(ROOT / "app" / "skills" / "figma" / "plugin"), "app/skills/figma/plugin"),
]

# Declarative skill manifests are runtime data read by SkillRegistry.
for skill_manifest in (ROOT / "app" / "skills").glob("*/manifest.json"):
    datas.append((str(skill_manifest), f"app/skills/{skill_manifest.parent.name}"))

# Bundle the pinned, source-only video skill and its license. Heavy runtimes are
# optional local assets and are included only when provisioned before the build.
video_skill = ROOT / "third_party" / "explainer-video" / "skills" / "make"
video_license = ROOT / "third_party" / "explainer-video" / "LICENSE"
video_guide = ROOT / "app" / "skills" / "video_agent" / "SKILL.md"
video_voice_script = ROOT / "app" / "skills" / "video_agent" / "voice_pipeline.py"
silero_voice_worker = ROOT / "app" / "core" / "silero_tts_worker.py"
silero_setup_script = ROOT / "scripts" / "setup_silero_tts.ps1"
video_setup_script = ROOT / "scripts" / "setup_video_runtime.ps1"
video_bundle_script = ROOT / "scripts" / "provision_video_bundle.ps1"
video_canvas_manifest = ROOT / "runtime" / "video-canvas"
user_handoff = ROOT / "docs" / "DEV29_USER_HANDOFF_RU_EN.md"
runtime_license_doc = ROOT / "docs" / "VIDEO_RUNTIME_LICENSES_RU_EN.md"
concept_comparison = ROOT / "docs" / "DEV29_CONCEPT_COMPARISON_RU_EN.md"
video_requirements = ROOT / "requirements-video.txt"
if video_skill.is_dir() and video_license.is_file() and video_guide.is_file():
    datas += [
        (str(video_skill), "third_party/explainer-video/skills/make"),
        (str(video_license), "third_party/explainer-video"),
        (str(video_guide), "app/skills/video_agent"),
    ]
if video_voice_script.is_file():
    datas.append((str(video_voice_script), "app/skills/video_agent"))
if silero_voice_worker.is_file():
    datas.append((str(silero_voice_worker), "app/core"))
if silero_setup_script.is_file():
    datas.append((str(silero_setup_script), "scripts"))
if video_setup_script.is_file():
    datas.append((str(video_setup_script), "scripts"))
if video_bundle_script.is_file():
    datas.append((str(video_bundle_script), "scripts"))
if video_canvas_manifest.is_dir():
    datas.append((str(video_canvas_manifest), "runtime/video-canvas"))
if user_handoff.is_file():
    datas.append((str(user_handoff), "docs"))
if runtime_license_doc.is_file():
    datas.append((str(runtime_license_doc), "docs"))
if concept_comparison.is_file():
    datas.append((str(concept_comparison), "docs"))
if video_requirements.is_file():
    datas.append((str(video_requirements), "."))

for source, destination in (
    (ROOT / "tools" / "uiax", "tools/uiax"),
    (ROOT / "tools" / "node26", "tools/node26"),
    (ROOT / "tools" / "ffmpeg" / "bin", "tools/ffmpeg/bin"),
    (ROOT / "tools" / "video-node-cache" / "canvas", "tools/video-node-cache/canvas"),
    (ROOT / "tools" / "video-agent-worker", "tools/video-agent-worker"),
):
    if source.is_dir():
        datas.append((str(source), destination))

# Preserve the FFmpeg LGPL notice and verified runtime manifest in the app bundle.
for source in (
    ROOT / "tools" / "ffmpeg" / "LICENSE.txt",
    ROOT / "tools" / "ffmpeg" / "NOTICE_RU_EN.txt",
    ROOT / "tools" / "VIDEO_RUNTIME_MANIFEST_RU_EN.txt",
):
    if source.is_file():
        destination = "tools/ffmpeg" if source.parent.name == "ffmpeg" else "tools"
        datas.append((str(source), destination))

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
    "portalocker",
]

# Oleg Core is a separate src-layout package; collect it explicitly so dynamic
# Core service imports and package resources survive PyInstaller freezing.
try:
    datas += collect_data_files("oleg_core")
    hiddenimports += collect_submodules("oleg_core")
except Exception as exc:
    raise RuntimeError("The installed oleg_core package could not be collected by PyInstaller.") from exc

# Runtime packages are collected selectively. Avoid bundling test suites,
# training-only Piper modules and NumPy's optional test tree into the desktop app.
for package in ("pywinauto", "playwright", "sounddevice", "onnx_asr", "faster_whisper", "av",
                "fastapi", "uvicorn", "cryptography"):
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
