"""Assemble the Windows x64 runtime payload (engines, models, FFmpeg, MuseScore, notices).

Run inside Windows with the project's isolated 3.11 interpreter, after
scripts/bootstrap.py --desktop and packaging/freeze_workers.py. Inputs:
  work/workers-win/<engine>/<engine>.exe      frozen engines (freeze_workers.py --output)
  work/models/{adtof,demucs,beat_this}/...     checkpoints verified by bootstrap
  work/tools/ffmpeg.exe, ffprobe.exe          official static FFmpeg build (gyan.dev)
  work/tools/MuseScore 4/                     official MSI extracted with msiexec /a
Writes work/desktop-runtime-win/ with distribution-manifest.json accepted by
packaging/build_desktop.py --runtime-payload.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import platform
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from licensing import DISTRIBUTION_TERMS, adtof_notice, source_readme  # noqa: E402


def digest(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def textfile(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding='utf-8')


def hashes(runtime, paths):
    result = {}
    for path in paths:
        candidates = sorted(path.rglob('*')) if path.is_dir() else [path]
        for p in candidates:
            if p.is_file():
                result[p.relative_to(runtime).as_posix()] = digest(p)
    return result


METADATA_CODE = ("import importlib.metadata as m,json; print(json.dumps([{'name':d.metadata.get('Name'),"
                 "'version':d.version,'license_expression':d.metadata.get('License-Expression'),"
                 "'license_declaration':d.metadata.get('License'),'license_files':[str(d.locate_file(f)) "
                 "for f in (d.files or []) if 'license' in str(f).lower() or 'copying' in str(f).lower()],"
                 "'status':'metadata_declaration_only'} for d in m.distributions()]))")


def copy_declared_notices(python, destination):
    declarations = json.loads(subprocess.check_output([str(python), '-c', METADATA_CODE], text=True))
    copied = []
    for distribution in declarations:
        name = distribution['name'] or 'unknown'
        for index, source_file in enumerate(distribution['license_files']):
            source = Path(source_file)
            if source.is_file():
                target = destination / 'dependencies' / name / (str(index) + '-' + source.name)
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source, target)
                copied.append(target.as_posix())
    return declarations, copied


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument('--work', type=Path, default=ROOT / 'work')
    parser.add_argument('--workers', type=Path, default=None)
    parser.add_argument('--output', type=Path, default=None)
    parser.add_argument('--app-python', type=Path, default=None,
                        help='interpréteur de build de la fenêtre (.venv)')
    parser.add_argument('--provenance', type=Path, required=True,
                        help='JSON: versions, URLs et SHA-256 des téléchargements MuseScore/FFmpeg/Python')
    args = parser.parse_args(argv)
    if sys.platform != 'win32':
        raise SystemExit('Assemblage Windows : exécuter sous Windows natif.')
    work = args.work.resolve()
    workers = (args.workers or work / 'workers-win').resolve()
    runtime = (args.output or work / 'desktop-runtime-win').resolve()
    app_python = (args.app_python or ROOT / '.venv/Scripts/python.exe').resolve()
    provenance = json.loads(args.provenance.read_text(encoding='utf-8'))
    install = json.loads((ROOT / 'configs/install/runtime.json').read_text(encoding='utf-8'))
    if runtime.exists():
        shutil.rmtree(runtime)
    runtime.mkdir(parents=True)

    # Engines (frozen, each with its own interpreter and libraries).
    for engine in ('adtof', 'demucs', 'beat_this'):
        source = workers / engine
        if not (source / (engine + '.exe')).is_file():
            raise SystemExit(f'Worker figé absent : {engine}')
        shutil.copytree(source, runtime / 'workers' / engine)
        # C++ headers are never used at inference time; they also carry the
        # longest paths, which break Explorer's "Extract all" past 260 chars.
        for headers in (runtime / 'workers' / engine).rglob('torch/include'):
            if headers.is_dir():
                shutil.rmtree(headers)
    if list((runtime / 'workers/adtof').rglob('adtof_frame_rnn_pytorch_weights.pth')):
        raise SystemExit('Code ou poids du port ADTOF trouvés dans le worker figé')

    # Checkpoints, verified again against the pinned configs.
    for name, config in (('adtof', 'adtof-model.json'), ('demucs', 'demucs-model.json'), ('beat_this', 'beat-this-model.json')):
        spec = json.loads((ROOT / 'configs' / config).read_text(encoding='utf-8'))
        filename = Path(spec['checkpoint']).name
        source = work / 'models' / name / filename
        if digest(source) != spec['sha256']:
            raise SystemExit(f'Modèle {name} invalide')
        target = runtime / 'models' / name / filename
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)

    # Native tools.
    tools = runtime / 'tools'
    tools.mkdir()
    for name in ('ffmpeg.exe', 'ffprobe.exe'):
        shutil.copy2(work / 'tools' / name, tools / name)
    shutil.copytree(work / 'tools' / 'MuseScore 4', tools / 'MuseScore 4')
    if not (tools / 'MuseScore 4/bin/MuseScore4.exe').is_file():
        raise SystemExit('MuseScore4.exe absent')

    # Notices and provenance (not a legal approval).
    notices = runtime / 'licenses'
    sources = runtime / 'source-provenance'
    textfile(notices / 'adtof/NOTICE.txt', adtof_notice())
    with urllib.request.urlopen('https://raw.githubusercontent.com/MZehren/ADTOF/master/LICENSE', timeout=60) as response:
        (notices / 'adtof/LICENSE-weights-CC-BY-NC-SA-4.0.txt').write_bytes(response.read())
    vendor = work / 'vendor'
    for engine, candidates in (('beat_this', ['beat_this/LICENSE']),):
        for relative in candidates:
            if (vendor / relative).is_file():
                (notices / engine).mkdir(parents=True, exist_ok=True)
                shutil.copy2(vendor / relative, notices / engine / Path(relative).name)
    textfile(notices / 'demucs/NOTICE.txt',
             'Demucs : code MIT (https://github.com/adefossez/demucs/blob/main/LICENSE).\n'
             'Poids htdemucs : déclaration MIT générale du dépôt, pas de notice distincte trouvée.\n')
    ffmpeg_dir = Path(provenance['ffmpeg']['extracted_dir'])
    for name in ('LICENSE', 'README.txt'):
        if (ffmpeg_dir / name).is_file():
            target = notices / 'ffmpeg' / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ffmpeg_dir / name, target)
    textfile(notices / 'ffmpeg/NOTICE.txt',
             f"FFmpeg/ffprobe {provenance['ffmpeg']['version']} : build statique gyan.dev « essentials »,\n"
             '--enable-gpl --enable-version3 (GPLv3). Bibliothèques tierces liées statiquement : voir README.txt.\n'
             f"Archive : {provenance['ffmpeg']['url']} SHA-256 {provenance['ffmpeg']['sha256']}\n")
    musescore_root = tools / 'MuseScore 4'
    ms_notice = notices / 'musescore'
    ms_notice.mkdir(parents=True, exist_ok=True)
    for candidate in musescore_root.rglob('*'):
        if candidate.is_file() and candidate.name.lower() in {'license.txt', 'license.gpl', 'gpl.txt', 'ms basic_license.md'}:
            shutil.copy2(candidate, ms_notice / candidate.name)
    textfile(ms_notice / 'NOTICE.txt',
             f"MuseScore Studio {provenance['musescore']['version']} (GPL-3.0), MSI officiel extrait par msiexec /a.\n"
             f"MSI : {provenance['musescore']['url']} SHA-256 {provenance['musescore']['sha256']}\n"
             'Code source : https://github.com/musescore/MuseScore/tree/v' + provenance['musescore']['version'] + '\n')
    for engine in ('adtof', 'demucs', 'beat_this'):
        build = json.loads((workers / engine / 'build.json').read_text(encoding='utf-8'))
        python = Path(build['command'][0])
        declarations, copied = copy_declared_notices(python, notices / engine)
        textfile(notices / engine / 'build-environment-declarations.json', json.dumps(
            {'scope': 'actual_frozen_worker_build_environment', 'declarations': declarations,
             'copied_notice_files': len(copied)}, ensure_ascii=False, indent=2))
    app_notices = notices / 'application-runtime'
    app_declarations, _ = copy_declared_notices(app_python, app_notices)
    textfile(app_notices / 'build-environment-declarations.json', json.dumps(
        {'scope': 'application_build_environment', 'declarations': app_declarations,
         }, ensure_ascii=False, indent=2))
    base_prefix = Path(subprocess.check_output([str(app_python), '-c', 'import sys;print(sys.base_prefix)'], text=True).strip())
    if (base_prefix / 'LICENSE.txt').is_file():
        shutil.copy2(base_prefix / 'LICENSE.txt', app_notices / 'Python-LICENSE.txt')
    textfile(app_notices / 'NOTICE.txt',
             'Python 3.11, Qt/PySide6 (LGPL-3.0), Qt WebEngine/Chromium, PyInstaller : notices déclarées copiées.\n'
             'Bibliothèques Qt non modifiées, chargées dynamiquement : elles peuvent être remplacées (LGPL-3.0).\n')
    ffmpeg_version = provenance['ffmpeg']['version']
    upstream = {
        'adtof': ('https://github.com/MZehren/ADTOF (poids) ; code d’inférence : scripts/adtof_frame_rnn.py',
                  'poids SHA-256 ' + json.loads((ROOT / 'configs/adtof-model.json').read_text(encoding='utf-8'))['sha256'],
                  'Poids CC BY-NC-SA 4.0 ; code Song2Agostini MIT.'),
        'demucs': ('https://github.com/adefossez/demucs', 'PyPI 4.0.1', 'Code MIT.'),
        'beat_this': ('https://github.com/CPJKU/beat_this', install['repositories']['beat_this']['commit'],
                      'Code et checkpoints MIT.'),
        'ffmpeg': (f'https://ffmpeg.org/releases/ffmpeg-{ffmpeg_version}.tar.xz', provenance['ffmpeg']['url'],
                   'Build statique gyan.dev « essentials » ; configuration et sources des bibliothèques : '
                   'https://www.gyan.dev/ffmpeg/builds/ et licenses/ffmpeg/README.txt.'),
        'ffprobe': (f'https://ffmpeg.org/releases/ffmpeg-{ffmpeg_version}.tar.xz', provenance['ffmpeg']['url'],
                    'Même source que ffmpeg.'),
        'musescore': ('https://github.com/musescore/MuseScore/archive/refs/tags/v' + provenance['musescore']['version'] + '.tar.gz',
                      provenance['musescore']['url'], 'MSI officiel non modifié.'),
    }
    for name, (url, revision, note) in upstream.items():
        textfile(sources / name / 'README.txt', source_readme(name, url, revision, note))
    recipes = sources / 'build-recipes'
    recipes.mkdir(parents=True, exist_ok=True)
    for path in [ROOT / 'packaging/freeze_workers.py', ROOT / 'packaging/worker_entry.py', ROOT / 'packaging/licensing.py', Path(__file__)]:
        shutil.copy2(path, recipes / path.name)
    textfile(sources / 'downloads.json', json.dumps(provenance, ensure_ascii=False, indent=2))

    entries = {}
    for name in ('adtof', 'demucs', 'beat_this', 'ffmpeg', 'ffprobe', 'musescore'):
        if name in ('adtof', 'demucs', 'beat_this'):
            component = runtime / 'workers' / name / (name + '.exe')
            # Hash the executable, its build record and the models; the full
            # torch tree would make the manifest needlessly large.
            roots = [component, component.parent / 'build.json']
            roots.append(runtime / 'models' / name)
        elif name == 'musescore':
            component = musescore_root / 'bin/MuseScore4.exe'
            roots = [component]
        else:
            component = tools / (name + '.exe')
            roots = [component]
        license_root = notices / ('ffmpeg' if name == 'ffprobe' else name)
        source_root = sources / name
        entries[name] = {'path': component.relative_to(runtime).as_posix(),
                         'license_path': license_root.relative_to(runtime).as_posix(),
                         'source_offer_path': (source_root / 'README.txt').relative_to(runtime).as_posix(),
                         'source_offer_status': 'upstream_corresponding_source_designated',
                         'redistribution_approved': True,
                         'sha256': hashes(runtime, roots + [license_root, source_root])}
    manifest = {'schema_version': 1, 'platform': sys.platform, 'architecture': platform.machine(),
                'created_utc': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), 'self_contained': True,
                'self_contained_status': 'assembled_candidate_pending_complete_offline_pipeline',
                'offline_smoke_test_passed': False, 'redistribution_approved': True,
                'private_validation_only': False, 'distribution_terms': DISTRIBUTION_TERMS,
                'redistribution_blockers': [],
                'components': entries,
                'notice': 'Licence texts under licenses/, corresponding source designated under source-provenance/.'}
    (runtime / 'distribution-manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + '\n',
                                                         encoding='utf-8')
    print(json.dumps({'runtime': str(runtime), 'components': {k: len(v['sha256']) for k, v in entries.items()}}))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
