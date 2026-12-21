$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $ProjectRoot

$VenvPython = Join-Path $ProjectRoot "bridge\.venv\Scripts\python.exe"
if (-not (Test-Path $VenvPython)) {
    Write-Host "[MusicAlive Bridge] Creating Python virtual environment..."
    python -m venv (Join-Path $ProjectRoot "bridge\.venv")
    & $VenvPython -m pip install -i https://pypi.tuna.tsinghua.edu.cn/simple -r (Join-Path $ProjectRoot "bridge\requirements.txt")
}

Write-Host "[MusicAlive Bridge] Listening on http://127.0.0.1:19527 (Ctrl+C to stop)"
& $VenvPython -m uvicorn bridge.main:app --host 127.0.0.1 --port 19527
