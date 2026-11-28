# Installer Song2Agostini

Cette page est écrite pour l'agent qui installe l'application à la place de son utilisateur. Suivez-la dans l'ordre,
sans sauter d'étape, et parlez à l'utilisateur en français simple.

**Règles :**
- Tout reste dans le dossier du projet. N'installez rien dans le Python global et ne modifiez pas le PATH du système.
- N'envoyez aucun audio de l'utilisateur à un service externe.
- Si une étape échoue, montrez le message d'erreur exact à l'utilisateur et expliquez ce qui bloque. Ne trichez pas pour
  contourner un contrôle d'empreinte (SHA-256).

Prérequis : environ 5 Go libres et une connexion internet. Aucune carte graphique n'est nécessaire : tout tourne sur
le processeur.

## Mac (puce Apple)

1. **Python 3.11 et Git.** Vérifiez avec `python3.11 --version` et `git --version`. S'il en manque un, installez
   Python 3.11 depuis [python.org](https://www.python.org/downloads/macos/) et Git avec `xcode-select --install`, ou
   utilisez Homebrew s'il est déjà présent.
2. **Code et moteurs :**
   ```sh
   git clone https://github.com/gaelcado/Song2Agostini.git ~/Song2Agostini
   cd ~/Song2Agostini
   python3.11 scripts/bootstrap.py --desktop --allow-missing-tools
   ```
   Le script crée les environnements isolés sous `work/` et télécharge les modèles en vérifiant leurs empreintes.
3. **MuseScore 4.6.5** (il produit le PDF). Prenez exactement cette version : la 4.7.5 plante pendant les exports sur
   Mac.
   ```sh
   curl -L -o /tmp/ms.dmg https://github.com/musescore/MuseScore/releases/download/v4.6.5/MuseScore-Studio-4.6.5.253511702.dmg
   echo "89624d9e6618bd7fd224b226e63e83722b9124bc2c466206b01762375c69d4ad  /tmp/ms.dmg" | shasum -a 256 -c
   hdiutil attach -nobrowse -readonly -mountpoint /tmp/ms /tmp/ms.dmg
   ditto "/tmp/ms/MuseScore 4.app" "work/tools/MuseScore 4.app"
   hdiutil detach /tmp/ms && rm /tmp/ms.dmg
   ```
4. **FFmpeg :** `brew install ffmpeg` si Homebrew est présent. Sinon, placez `ffmpeg` et `ffprobe` (build macOS
   arm64 listé sur [ffmpeg.org](https://ffmpeg.org/download.html)) dans `work/tools/`.
5. **Vérification :** `python3.11 scripts/bootstrap.py --check --desktop` doit finir par `"ready": true`.
6. **Raccourci pour l'utilisateur :** créez `~/Desktop/Song2Agostini.command` qui contient
   `#!/bin/sh` puis `exec "$HOME/Song2Agostini/work/envs/app/bin/drum-lab-desktop"`, puis rendez-le exécutable
   (`chmod +x`). Lancez-le une fois pour vérifier que la fenêtre s'ouvre.

## Windows 10 ou 11 (64 bits)

Utilisez PowerShell.

1. **Python 3.11 64 bits et Git.** Vérifiez avec `py -3.11 --version` et `git --version`. S'il en manque un,
   installez-le avec `winget install Python.Python.3.11` et `winget install Git.Git`, ou depuis python.org et
   git-scm.com.
2. **Code et moteurs :**
   ```powershell
   git clone https://github.com/gaelcado/Song2Agostini.git "$HOME\Song2Agostini"
   cd "$HOME\Song2Agostini"
   py -3.11 scripts/bootstrap.py --desktop --allow-missing-tools
   ```
   Si Python signale `CERTIFICATE_VERIFY_FAILED` sur un Windows neuf, lancez une fois
   `Invoke-WebRequest https://dl.fbaipublicfiles.com/ -Method Head`. Windows charge alors ses certificats racines.
   Relancez ensuite la commande.
3. **MuseScore 4.6.5.** Extrayez le MSI officiel dans le projet, sans l'installer :
   ```powershell
   $msi = "$env:TEMP\ms.msi"
   Invoke-WebRequest https://github.com/musescore/MuseScore/releases/download/v4.6.5/MuseScore-Studio-4.6.5.253511702-x86_64.msi -OutFile $msi
   if ((Get-FileHash $msi).Hash -ne 'B47E4C4A4473B3230A952AE9E873CD2CD95E19AFF59B0CE759D0E75ACC922E7F') { throw 'Empreinte MuseScore invalide' }
   Start-Process msiexec.exe -ArgumentList '/a', $msi, '/qn', "TARGETDIR=$env:TEMP\ms" -Wait
   $exe = Get-ChildItem "$env:TEMP\ms" -Recurse -Filter MuseScore4.exe | Select-Object -First 1
   Copy-Item -Recurse $exe.Directory.Parent.FullName "work\tools\MuseScore 4"
   ```
   Le résultat attendu est `work\tools\MuseScore 4\bin\MuseScore4.exe`, avec toutes ses DLL autour.
4. **FFmpeg :** téléchargez le build « essentials » de [gyan.dev](https://www.gyan.dev/ffmpeg/builds/) et vérifiez son
   SHA-256 publié. Copiez `ffmpeg.exe` et `ffprobe.exe` dans `work\tools\`.
5. **Vérification :** `py -3.11 scripts/bootstrap.py --check --desktop` doit finir par `"ready": true`.
6. **Raccourci pour l'utilisateur** sur le Bureau :
   ```powershell
   $s = (New-Object -ComObject WScript.Shell).CreateShortcut("$([Environment]::GetFolderPath('Desktop'))\Song2Agostini.lnk")
   $s.TargetPath = "$HOME\Song2Agostini\work\envs\app\Scripts\drum-lab-desktop.exe"
   $s.WorkingDirectory = "$HOME\Song2Agostini"
   $s.Save()
   ```
   Ouvrez-le une fois pour vérifier que la fenêtre s'affiche.

## Dire à l'utilisateur

- Comment ouvrir l'application : le raccourci sur le Bureau.
- Comment s'en servir : glisser un morceau (MP3, WAV ou FLAC), cliquer sur « Générer la partition » et attendre
  quelques minutes.
- La partition est un brouillon à faire relire par un batteur.
- Pour désinstaller : supprimer le dossier `Song2Agostini` et le raccourci.

Le détail des options (`--dry-run`, `--runtime-root`, les journaux `work/bootstrap.log` et `runtime-install.json`) est
dans [docs/installation-technique.md](docs/installation-technique.md). Les applications autonomes Mac et Windows,
distribuées en privé, se construisent avec [docs/packaging.md](docs/packaging.md) et
[docs/livraison-windows.md](docs/livraison-windows.md).
