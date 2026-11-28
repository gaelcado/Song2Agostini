# Livraison Windows (paquet complet)

Ce paquet est un dossier `Song2Agostini/` zippé, qui contient l'application figée, les trois moteurs (ADTOF, Demucs, Beat This!), leurs modèles, FFmpeg et MuseScore. On le dézippe, puis on double-clique sur `Song2Agostini.exe`. Aucun Python ni outil n'est à installer.

**Distribution gratuite, usage non commercial** : le paquet embarque les poids ADTOF (CC BY-NC-SA 4.0). L'inférence ADTOF est le code du projet (`scripts/adtof_frame_rnn.py`, MIT) ; aucun code du port ADTOF-pytorch n'est inclus. Les textes de licence et les adresses des sources de MuseScore et FFmpeg sont dans `_internal/runtime/licenses` et `_internal/runtime/source-provenance`.

## Construction

Le build se fait dans un Windows natif x64, car PyInstaller ne compile pas en croisé. On l'a fait dans la VM Windows 11 de server-cado (`~/zeron/day/windows-vm.md`).

1. Installez Python 3.11.9 64 bits (`C:\Python311`, sans l'ajouter au PATH), uv et MinGit. Les versions et SHA-256 sont dans `packaging/windows/downloads-windows.json`.
2. Sur un Windows neuf, faites d'abord récupérer à Windows les certificats racines des serveurs de modèles, par exemple avec `Invoke-WebRequest https://dl.fbaipublicfiles.com/ -Method Head`. Sinon, Python échoue avec `CERTIFICATE_VERIFY_FAILED`.
3. Placez les outils sous `work/tools/`. Pour FFmpeg, copiez `ffmpeg.exe` et `ffprobe.exe` du build gyan.dev « essentials ». Pour MuseScore, extrayez le MSI officiel 4.6.5 avec `msiexec /a <msi> /qn TARGETDIR=...`, puis copiez son dossier `MuseScore 4`.
4. Lancez `C:\Python311\python.exe scripts\bootstrap.py --desktop`, avec uv et git sur le PATH.
5. Lancez `powershell -ExecutionPolicy Bypass -File packaging\windows\build_windows.ps1 -Provenance packaging\windows\downloads-windows.json`. Le script crée `.venv`, fige les moteurs (`freeze_workers.py`), assemble le runtime (`assemble_windows_runtime.py` → `work/desktop-runtime-win/`) et construit `dist/Song2Agostini/` (`build_desktop.py --runtime-payload`).
6. Test complet : copiez `dist/Song2Agostini` hors du dossier de build, puis lancez `packaging/windows/smoke_windows.ps1` dans la session graphique, par une tâche planifiée interactive et non par SSH, qui tourne en session 0. Ce test réduit le PATH au système, retire les variables Python et runtime, et utilise un `DRUM_LAB_HOME` neuf.
7. Zippez `Song2Agostini/` avec `LISEZ-MOI.txt` et la preuve `smoke-windows.json`.

Les en-têtes C++ de torch (`torch/include`) sont retirés des moteurs. Ils ne servent pas à l'inférence, et leurs chemins dépassaient 260 caractères après un « Extraire tout » dans Téléchargements. Le plus long chemin restant fait 211 caractères depuis `C:\Users\zeron\Downloads\Song2Agostini-windows-x64\`.

## Résultats du 28 novembre 2026

- **Source :** commit de livraison du 28 novembre, avec l'inférence ADTOF propre au projet. Python 3.11.9, PyInstaller 6.16.0, PySide6 6.8.3, torch 2.11.0+cpu, MuseScore Studio 4.6.5 (MSI officiel), FFmpeg 9.1 gyan.dev essentials.
- **Paquet :** `Song2Agostini-windows-x64.zip`, 1 168 047 478 octets (2,8 Go une fois dézippé), SHA-256 `8c99f9f86f13f875ddc1f1364d5b899012f71340ede69ed58a591c54f3b58504`. Aucun fichier du port `adtof_pytorch`.
- **Smoke complet :** fait dans une VM Windows 11 Enterprise 24H2 (26100) avec 4 vCPU, 6 Go de RAM et sans GPU, depuis le zip extrait dans Téléchargements, dans la session graphique, PATH réduit au système et `DRUM_LAB_HOME` neuf, sur `piece_01.mp3` (3 min 38 s) : code 0 en 293 s. MusicXML, MIDI et MIDI brut identiques au build précédent, qui utilisait le port ; seul le PDF diffère (probablement sa date de création, comme sur Mac).
- **Fenêtre :** le lancement normal par une tâche planifiée interactive ouvre la fenêtre sans console, et le clic sur le cadre ouvre le sélecteur de fichiers natif.
- **Non testé :** Windows 10, un PC réel (seule la VM l'a été), une machine sans le redistribuable VC++ (la VM l'a), l'écran SmartScreen après un téléchargement depuis internet (le zip n'a pas de « Mark of the Web » dans la VM), la génération lancée en cliquant dans l'interface (seul le smoke a tourné le pipeline), le bouton « Ouvrir dans MuseScore » et la fidélité musicale.
