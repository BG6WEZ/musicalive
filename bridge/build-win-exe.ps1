<#
.SYNOPSIS
  Build standalone Windows system-tray executable MusicAliveBridge.exe using PyInstaller.
  Bundles imageio-ffmpeg so end users need neither Python nor FFmpeg installed.
#>
param(
    [switch]$NoFfmpeg
)

$ErrorActionPreference = "Stop"

$BridgeDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$RepoRoot = Split-Path -Parent $BridgeDir
$VenvDir = Join-Path $BridgeDir ".venv"
$Python = Join-Path $VenvDir "Scripts\python.exe"

if (-not (Test-Path $Python)) {
    Write-Host "[1/4] Creating Python virtual environment in bridge\.venv ..." -ForegroundColor Cyan
    python -m venv $VenvDir
}

Write-Host "[2/4] Installing bridge requirements + PyInstaller ..." -ForegroundColor Cyan
& $Python -m pip install --upgrade pip
& $Python -m pip install -r (Join-Path $BridgeDir "requirements.txt") pyinstaller

# Generate crisp .ico icon for the executable using Pillow
$BuildTmp = Join-Path $BridgeDir "build"
New-Item -ItemType Directory -Force -Path $BuildTmp | Out-Null
$IcoPath = Join-Path $BuildTmp "musicalive.ico"
& $Python -c "import sys; sys.path.insert(0, r'$RepoRoot'); from bridge.tray_app import _create_tray_icon_image; img = _create_tray_icon_image(True); img.save(r'$IcoPath', format='ICO', sizes=[(16,16),(32,32),(48,48),(64,64)])"

# Resolve imageio-ffmpeg binary so we bundle it cleanly at the root of the onefile archive
$AddBinaryArgs = @()
if (-not $NoFfmpeg) {
    $FfmpegExe = & $Python -c "import imageio_ffmpeg; print(imageio_ffmpeg.get_ffmpeg_exe())"
    if ($FfmpegExe -and (Test-Path $FfmpegExe)) {
        $StagingFfmpeg = Join-Path $BuildTmp "ffmpeg.exe"
        Copy-Item -Force $FfmpegExe $StagingFfmpeg
        $AddBinaryArgs += "--add-binary"
        $AddBinaryArgs += "$StagingFfmpeg;."
        Write-Host "[3/4] Bundling FFmpeg binary: $FfmpegExe" -ForegroundColor Green
    } else {
        Write-Warning "imageio-ffmpeg binary not found; executable will rely on system PATH ffmpeg."
    }
}

Write-Host "[4/4] Building MusicAliveBridge.exe with PyInstaller ..." -ForegroundColor Cyan
$DistDir = Join-Path $BridgeDir "dist"
$EntryScript = Join-Path $BridgeDir "tray_app.py"

$PyInstallerArgs = @(
    "-m", "PyInstaller",
    "--noconfirm",
    "--clean",
    "--onefile",
    "--windowed",
    "--name", "MusicAliveBridge",
    "--icon", $IcoPath,
    "--paths", $RepoRoot,
    "--distpath", $DistDir,
    "--workpath", $BuildTmp,
    "--specpath", $BuildTmp,
    "--hidden-import", "uvicorn.logging",
    "--hidden-import", "uvicorn.loops",
    "--hidden-import", "uvicorn.loops.auto",
    "--hidden-import", "uvicorn.protocols",
    "--hidden-import", "uvicorn.protocols.http",
    "--hidden-import", "uvicorn.protocols.http.auto",
    "--hidden-import", "uvicorn.protocols.websockets",
    "--hidden-import", "uvicorn.protocols.websockets.auto",
    "--hidden-import", "uvicorn.lifespan",
    "--hidden-import", "uvicorn.lifespan.on",
    "--hidden-import", "pystray._win32"
) + $AddBinaryArgs + @($EntryScript)

& $Python @PyInstallerArgs
if ($LASTEXITCODE -ne 0) {
    throw "PyInstaller exited with code $LASTEXITCODE"
}

$OutExe = Join-Path $DistDir "MusicAliveBridge.exe"
if (Test-Path $OutExe) {
    $SizeMb = [math]::Round((Get-Item $OutExe).Length / 1MB, 1)
    Write-Host "`nBuild succeeded: $OutExe ($SizeMb MB)" -ForegroundColor Green
    Write-Host "Tip: Copy MusicAliveBridge.exe into your server's DATA_DIR/downloads/ folder to enable one-click download in the web UI." -ForegroundColor Yellow
} else {
    throw "Build failed: MusicAliveBridge.exe not found."
}
