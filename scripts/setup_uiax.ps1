$ErrorActionPreference = "Stop"
python -m pip install ".[build,desktop_uia]"
if ($LASTEXITCODE -ne 0) { throw "Failed to install pinned UIA-X runtime." }
python -m PyInstaller --noconfirm --clean --onefile --name uiax-server --collect-all uiax --collect-all server --collect-all mock_uia --collect-all mcp --collect-all pydantic --collect-all pywinauto --collect-all comtypes scripts/uiax_server_entry.py
if ($LASTEXITCODE -ne 0) { throw "Failed to build UIA-X sidecar." }
New-Item -ItemType Directory -Force -Path "tools/uiax" | Out-Null
Copy-Item -Force "dist/uiax-server.exe" "tools/uiax/uiax-server.exe"
Write-Host "UIA-X sidecar installed at tools/uiax/uiax-server.exe"
