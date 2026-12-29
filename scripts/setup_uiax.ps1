[CmdletBinding()]
param(
    [string]$PythonPath = "python",
    [string]$TargetRoot = (Split-Path -Parent $PSScriptRoot)
)

$ErrorActionPreference = "Stop"
$resolvedRoot = (Resolve-Path -LiteralPath $TargetRoot).Path
$workRoot = Join-Path $env:LOCALAPPDATA ("OlegAssistant\\build-work\\uiax-" + (Get-Date).ToUniversalTime().ToString("yyyyMMddTHHmmssfffZ"))
$distRoot = Join-Path $workRoot "dist"
$pyinstallerWork = Join-Path $workRoot "pyinstaller"
New-Item -ItemType Directory -Force -Path $distRoot, $pyinstallerWork | Out-Null

Push-Location $resolvedRoot
try {
    & $PythonPath -m pip install --disable-pip-version-check -e ".[build,desktop_uia]"
    if ($LASTEXITCODE -ne 0) { throw "Failed to install pinned UIA-X runtime." }

    & $PythonPath -m PyInstaller --noconfirm --clean --onefile --name uiax-server --distpath $distRoot --workpath $pyinstallerWork --collect-all uiax --collect-all server --collect-all mock_uia --collect-all mcp --collect-all pydantic --collect-all pywinauto --collect-all comtypes scripts/uiax_server_entry.py
    if ($LASTEXITCODE -ne 0) { throw "Failed to build UIA-X sidecar." }

    $destination = Join-Path $resolvedRoot "tools\\uiax"
    New-Item -ItemType Directory -Force -Path $destination | Out-Null
    Copy-Item -Force (Join-Path $distRoot "uiax-server.exe") (Join-Path $destination "uiax-server.exe")
    Write-Host ("UIA-X sidecar installed at " + (Join-Path $destination "uiax-server.exe"))
}
finally {
    Pop-Location
}
