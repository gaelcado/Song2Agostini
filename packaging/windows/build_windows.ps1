# Song2Agostini : construction du paquet Windows x64, dans Windows natif.
# Prérequis (voir docs/livraison-windows.md) : Python 3.11 64 bits, uv, MinGit,
# scripts/bootstrap.py --desktop déjà exécuté, work/tools/ffmpeg.exe, ffprobe.exe
# et "work/tools/MuseScore 4" (MSI officiel extrait), provenance JSON des téléchargements.
param(
    [Parameter(Mandatory = $true)][string]$Provenance,
    [string]$Python = "C:\Python311\python.exe"
)
$ErrorActionPreference = "Stop"
$Root = (Resolve-Path "$PSScriptRoot\..\..").Path
Set-Location $Root

function Step($label, [scriptblock]$block) {
    Write-Host "== $label"
    & $block
    if ($LASTEXITCODE -ne 0) { throw "$label : code $LASTEXITCODE" }
}

# 1. Interpréteur de build de la fenêtre, isolé du Python global.
if (-not (Test-Path .venv\Scripts\python.exe)) {
    Step "venv" { uv venv --python $Python .venv }
}
Step "deps fenêtre" { uv pip install --python .venv\Scripts\python.exe "-r" configs\install\app.txt "-r" configs\install\desktop.txt }
Step "projet" { uv pip install --python .venv\Scripts\python.exe --no-deps . }
Step "PyInstaller" { uv pip install --python .venv\Scripts\python.exe pyinstaller==6.16.0 pyinstaller-hooks-contrib==2026.8 }

# 2. Moteurs figés, chacun depuis son environnement isolé.
Step "freeze workers" { .venv\Scripts\python.exe packaging\freeze_workers.py --output work\workers-win }

# 3. Runtime + manifeste.
Step "assemble runtime" { .venv\Scripts\python.exe packaging\windows\assemble_windows_runtime.py --provenance $Provenance }

# 4. Application figée avec runtime embarqué.
Step "build desktop" { .venv\Scripts\python.exe packaging\build_desktop.py --runtime-payload work\desktop-runtime-win }
Write-Host "OK : dist\Song2Agostini\Song2Agostini.exe"
