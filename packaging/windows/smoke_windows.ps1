# Test complet du paquet figé, hors dossier de build, sans Python ni FFmpeg du système.
# À lancer dans la session graphique (tâche planifiée interactive), pas en session 0.
param(
    [Parameter(Mandatory = $true)][string]$App,      # dossier Song2Agostini copié hors du build
    [Parameter(Mandatory = $true)][string]$Audio,    # audio technique de test
    [Parameter(Mandatory = $true)][string]$Out       # dossier de preuves (neuf)
)
$ErrorActionPreference = "Stop"
New-Item -ItemType Directory -Force $Out | Out-Null
$home_dir = Join-Path $Out "user-home"
New-Item -ItemType Directory -Force $home_dir | Out-Null
foreach ($name in "DRUM_LAB_RUNTIME_ROOT", "DRUM_LAB_RESOURCE_ROOT", "DRUM_LAB_FFMPEG", "DRUM_LAB_FFPROBE",
                  "DRUM_LAB_MUSESCORE", "MUSESCORE_EXECUTABLE", "PYTHONPATH", "PYTHONHOME", "VIRTUAL_ENV") {
    Remove-Item "Env:$name" -ErrorAction SilentlyContinue
}
$env:PATH = "C:\Windows\System32;C:\Windows;C:\Windows\System32\Wbem;C:\Windows\System32\WindowsPowerShell\v1.0"
$env:DRUM_LAB_HOME = $home_dir
$exe = Join-Path $App "Song2Agostini.exe"
$start = Get-Date
$p = Start-Process -FilePath $exe -ArgumentList "--smoke-test", "--smoke-audio", "`"$Audio`"", "--smoke-output", "`"$(Join-Path $Out 'sorties')`"" `
    -WorkingDirectory $Out -Wait -PassThru
$seconds = [math]::Round(((Get-Date) - $start).TotalSeconds, 1)
$files = Get-ChildItem (Join-Path $Out "sorties") -Recurse -File -ErrorAction SilentlyContinue |
    Select-Object @{n = "path"; e = { $_.FullName.Substring($Out.Length + 1) } }, Length,
                  @{n = "sha256"; e = { (Get-FileHash $_.FullName -Algorithm SHA256).Hash.ToLower() } }
[ordered]@{ exit_code = $p.ExitCode; seconds = $seconds; path = $env:PATH; files = $files;
            os = (Get-CimInstance Win32_OperatingSystem).Caption + " " + [Environment]::OSVersion.Version } |
    ConvertTo-Json -Depth 4 | Out-File (Join-Path $Out "smoke-windows.json") -Encoding utf8
"done" | Out-File (Join-Path $Out "DONE") -Encoding ascii
