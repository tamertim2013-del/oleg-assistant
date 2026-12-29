# Dedicated Windows Video Agent worker; build separately from the GUI.
from pathlib import Path
from PyInstaller.utils.hooks import collect_submodules

ROOT = Path(SPECPATH)
a = Analysis(
    [str(ROOT / "app" / "skills" / "video_agent" / "worker_entry.py")],
    pathex=[str(ROOT)],
    binaries=[],
    datas=[
        (str(ROOT / "app" / "skills" / "video_agent" / "SKILL.md"), "app/skills/video_agent"),
        (str(ROOT / "app" / "skills" / "video_agent" / "voice_pipeline.py"), "app/skills/video_agent"),
    ],
    hiddenimports=collect_submodules("app.skills.video_agent") + collect_submodules("app.agents.video"),
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tkinter", "pytest", "PySide6", "PyQt5", "PyQt6"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="video-agent-worker",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=True,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="video-agent-worker",
)
