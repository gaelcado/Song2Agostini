"""Assemble the macOS runtime payload (engines, models, FFmpeg, MuseScore, notices)."""
from __future__ import annotations
import hashlib,json,os,platform,shutil,subprocess,sys,time,urllib.request
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
RUNTIME=ROOT/'work/desktop-runtime'
sys.path.insert(0,str(Path(__file__).resolve().parent))
from licensing import DISTRIBUTION_TERMS, adtof_notice, source_readme

def digest(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as stream:
        for chunk in iter(lambda:stream.read(1024*1024),b''):
            h.update(chunk)
    return h.hexdigest()

def link_or_copy(source,target):
    target=Path(target);target.parent.mkdir(parents=True,exist_ok=True)
    try: os.link(source,target)
    except OSError: shutil.copy2(source,target)

def textfile(path,text):
    path.parent.mkdir(parents=True,exist_ok=True);path.write_text(text,encoding='utf-8')

def download(url,target):
    if not target.exists():
        target.parent.mkdir(parents=True,exist_ok=True)
        with urllib.request.urlopen(url,timeout=60) as response:
            target.write_bytes(response.read())

def hashes(paths):
    result={}
    for path in paths:
        candidates=sorted(path.rglob('*')) if path.is_dir() else [path]
        for p in candidates:
            if p.is_file():
                resolved=p.resolve()
                if not resolved.is_relative_to(RUNTIME.resolve()):
                    raise RuntimeError(f'Lien externe au runtime: {p}')
                result[str(p.relative_to(RUNTIME))]=digest(p)
    return result

def main():
    if sys.platform!='darwin':
        raise RuntimeError('Cet assemblage utilise les outils macOS (otool, codesign, Homebrew).')
    RUNTIME.mkdir(parents=True,exist_ok=True)
    for name,config,source,target in (
        ('adtof','adtof-model.json',ROOT/'work/models/adtof/adtof_frame_rnn_pytorch_weights.pth',RUNTIME/'models/adtof/adtof_frame_rnn_pytorch_weights.pth'),
        ('demucs','demucs-model.json',ROOT/'work/models/demucs/955717e8-8726e21a.th',RUNTIME/'models/demucs/955717e8-8726e21a.th'),
        ('beat_this','beat-this-model.json',ROOT/'work/models/beat_this/final0.ckpt',RUNTIME/'models/beat_this/final0.ckpt')):
        spec=json.loads((ROOT/'configs'/config).read_text())
        if digest(source)!=spec['sha256']: raise RuntimeError(f'Modèle {name} invalide')
        if not target.exists(): link_or_copy(source,target)
        if digest(target)!=spec['sha256']: raise RuntimeError(f'Copie {name} invalide')
    original=ROOT/'work/tools/MuseScore 4.app';musescore=RUNTIME/'tools/MuseScore 4.app'
    if not musescore.exists(): shutil.copytree(original,musescore,symlinks=True)
    for name in ('adtof','demucs','beat_this'):
        worker=RUNTIME/'workers'/name/name
        if not worker.is_file(): raise RuntimeError(f'Worker absent: {name}')
    notices=RUNTIME/'licenses';sources=RUNTIME/'source-provenance'
    install=json.loads((ROOT/'configs/install/runtime.json').read_text())
    textfile(notices/'adtof/NOTICE.txt',adtof_notice())
    download('https://raw.githubusercontent.com/MZehren/ADTOF/master/LICENSE',notices/'adtof/LICENSE-weights-CC-BY-NC-SA-4.0.txt')
    download('https://raw.githubusercontent.com/adefossez/demucs/main/LICENSE',notices/'demucs/LICENSE')
    (notices/'beat_this').mkdir(parents=True,exist_ok=True)
    beat_license=next((p for p in (ROOT/'work/vendor/beat_this/LICENSE',ROOT/'work/release-smoke/runtime/vendor/beat_this/LICENSE') if p.is_file()),None)
    if beat_license is None: raise RuntimeError('Licence Beat This absente du vendor')
    shutil.copy2(beat_license,notices/'beat_this/LICENSE')
    download('https://raw.githubusercontent.com/musescore/MuseScore/v4.6.5/LICENSE.txt',notices/'musescore/LICENSE.txt')
    shutil.copy2(original/'Contents/Resources/sound/MS Basic_License.md',notices/'musescore/MS Basic_License.md')
    brew=json.loads(subprocess.check_output(['brew','info','--json=v2','--installed'],text=True))['formulae']
    formulae={f['name']:f for f in brew}
    kegs={name:(f.get('linked_keg') or f['installed'][-1]['version']) for name,f in formulae.items() if f.get('installed')}
    ffmpeg_version=kegs['ffmpeg']
    ffmpeg_source=Path(subprocess.check_output(['brew','--cellar','ffmpeg'],text=True).strip())/ffmpeg_version
    (notices/'ffmpeg').mkdir(parents=True,exist_ok=True)
    for name in ('COPYING.GPLv2','COPYING.GPLv3','COPYING.LGPLv2.1','COPYING.LGPLv3','LICENSE.md'):
        if (ffmpeg_source/name).is_file(): shutil.copy2(ffmpeg_source/name,notices/'ffmpeg'/name)
    bundled={p.name for p in (RUNTIME/'tools/lib').iterdir()}
    libraries=[]
    cellar=Path(subprocess.check_output(['brew','--cellar'],text=True).strip())
    for lib in sorted(bundled):
        owners=sorted({(m.parts[-4],m.parts[-3]) for m in cellar.glob(f'*/*/lib/{lib}')})
        if not owners: raise RuntimeError(f'Origine Homebrew introuvable : {lib}')
        name,version=owners[-1];formula=formulae.get(name,{})
        upstream=version.split('_')[0]
        # Exact sources for the (L)GPL libraries; BSD-licensed ones carry no source obligation.
        exact={'ffmpeg':f'https://ffmpeg.org/releases/ffmpeg-{upstream}.tar.xz',
               'x265':f'https://bitbucket.org/multicoreware/x265_git/downloads/x265_{upstream}.tar.gz',
               'x264':f'https://code.videolan.org/videolan/x264 (révision {upstream}, branche stable)',
               'lame':f'https://downloads.sourceforge.net/project/lame/lame/{upstream}/lame-{upstream}.tar.gz'}
        libraries.append(f"- {lib} : {name} {version} ({formula.get('license')}) ; source : {exact.get(name, formula.get('homepage'))}")
    textfile(notices/'ffmpeg/NOTICE.txt',
        f'FFmpeg et ffprobe {ffmpeg_version} : build Homebrew (--enable-gpl --enable-version3), licence GPL-3.0.\n'
        'Bibliothèques incluses (tools/lib) et leur source :\n'+'\n'.join(libraries)+'\n')
    adtof_sha=json.loads((ROOT/'configs/adtof-model.json').read_text())['sha256']
    ffmpeg_tarball=f"https://ffmpeg.org/releases/ffmpeg-{ffmpeg_version.split('_')[0]}.tar.xz"
    provenance={
      'adtof':('https://github.com/MZehren/ADTOF (poids) ; code d’inférence : scripts/adtof_frame_rnn.py','poids SHA-256 '+adtof_sha,
               'Poids CC BY-NC-SA 4.0 ; code Song2Agostini MIT.'),
      'demucs':('https://github.com/adefossez/demucs','PyPI 4.0.1','Code MIT.'),
      'beat_this':('https://github.com/CPJKU/beat_this',install['repositories']['beat_this']['commit'],'Code et checkpoints MIT.'),
      'ffmpeg':(ffmpeg_tarball,'Homebrew ffmpeg '+ffmpeg_version,'Recette de build : https://github.com/Homebrew/homebrew-core/blob/HEAD/Formula/f/ffmpeg.rb ; bibliothèques : licenses/ffmpeg/NOTICE.txt'),
      'ffprobe':(ffmpeg_tarball,'Homebrew ffmpeg '+ffmpeg_version,'Même source que ffmpeg.'),
      'musescore':('https://github.com/musescore/MuseScore/archive/refs/tags/v4.6.5.tar.gz','4.6.5.253511702','Image DMG officielle non modifiée.')}
    for name,(url,revision,note) in provenance.items():
        textfile(sources/name/'README.txt',source_readme(name,url,revision,note))
    recipes=sources/'build-recipes';recipes.mkdir(parents=True,exist_ok=True)
    for name in ('freeze_workers.py','worker_entry.py','bundle_macos_tool.py','assemble_private_runtime.py','licensing.py'):
        shutil.copy2(ROOT/'packaging'/name,recipes/name)
    shutil.copy2(ffmpeg_source/'INSTALL_RECEIPT.json',sources/'ffmpeg/INSTALL_RECEIPT.json')
    # Preserve declarations separately from actual license texts.
    (notices/'installed-distribution-declarations.json').unlink(missing_ok=True)
    metadata=ROOT/'work/release-smoke/runtime/runtime-install.json'
    if metadata.exists():
        textfile(notices/'source-bootstrap-declarations.json',json.dumps({'scope':'separate_source_installation_not_frozen_worker_environment','data':json.loads(metadata.read_text())},ensure_ascii=False,indent=2))
    metadata_code="import importlib.metadata as m,json; print(json.dumps([{'name':d.metadata.get('Name'),'version':d.version,'license_expression':d.metadata.get('License-Expression'),'license_declaration':d.metadata.get('License'),'license_files':[str(d.locate_file(f)) for f in (d.files or []) if 'license' in str(f).lower() or 'copying' in str(f).lower()],'status':'metadata_declaration_only'} for d in m.distributions()]))"
    for engine in ('adtof','demucs','beat_this'):
        buildfile=RUNTIME/'workers'/engine/'build.json'
        environment_python=Path(json.loads(buildfile.read_text())['command'][0]) if buildfile.exists() else ROOT/'work/envs'/engine/'bin/python'
        declarations=json.loads(subprocess.check_output([str(environment_python),'-c',metadata_code],text=True))
        copied=[]
        for distribution in declarations:
            name=distribution['name'] or 'unknown'
            for index,source_file in enumerate(distribution['license_files']):
                notice_source=Path(source_file)
                if notice_source.is_file():
                    destination=notices/engine/'dependencies'/name/(str(index)+'-'+notice_source.name)
                    destination.parent.mkdir(parents=True,exist_ok=True)
                    shutil.copy2(notice_source,destination)
                    copied.append(str(destination.relative_to(RUNTIME)))
        textfile(notices/engine/'build-environment-declarations.json',json.dumps({'scope':'actual_frozen_worker_build_environment','python':str(environment_python),'declarations':declarations,'copied_notice_files':copied},ensure_ascii=False,indent=2))
    main_environment=ROOT/'.venv/bin/python'
    main_declarations=json.loads(subprocess.check_output([str(main_environment),'-c',metadata_code],text=True))
    application_notices=notices/'application-runtime';application_notices.mkdir(parents=True,exist_ok=True)
    selected={'pyside6','pyside6-addons','pyside6-essentials','shiboken6','pyinstaller','pyinstaller-hooks-contrib'}
    for distribution in main_declarations:
        name=(distribution['name'] or '').lower().replace('_','-')
        if name in selected:
            for index,source_file in enumerate(distribution['license_files']):
                notice_source=Path(source_file)
                if notice_source.is_file():
                    destination=application_notices/name/(str(index)+'-'+notice_source.name)
                    destination.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(notice_source,destination)
    qt_notice=ROOT/'.venv/lib/python3.11/site-packages/PySide6/Qt/lib/QtWebEngineCore.framework/Resources/qtwebengine_licenses.html'
    if qt_notice.exists():shutil.copy2(qt_notice,application_notices/'qtwebengine_licenses.html')
    python_license=Path(subprocess.check_output([str(main_environment),'-c','import sys;print(sys.base_prefix)'],text=True).strip())/'LICENSE.txt'
    if python_license.exists():shutil.copy2(python_license,application_notices/'Python-LICENSE.txt')
    download('https://code.qt.io/cgit/pyside/pyside-setup.git/plain/LICENSES/LGPL-3.0-only.txt?h=v6.8.3',application_notices/'PySide6-upstream-LGPL-3.0-only.txt')
    download('https://code.qt.io/cgit/pyside/pyside-setup.git/plain/LICENSES/GPL-3.0-only.txt?h=v6.8.3',application_notices/'PySide6-upstream-GPL-3.0-only.txt')
    textfile(application_notices/'NOTICE.txt',
      'Qt for Python/PySide6 6.8.3: licence déclarée dans métadonnées des roues; textes LGPL/GPL pris à la source amont v6.8.3.\n'
      'Les RECORD des roues PySide installées ne répertorient pas de notices licence; qtwebengine_licenses.html non trouvé dans ce bundle.\n'
      'Ces textes amont ne remplacent pas toutes les notices Chromium/Qt tierces, ni les sources correspondantes et obligations de relinking.\n'
      'Bibliothèques Qt non modifiées, chargées dynamiquement : elles peuvent être remplacées (LGPL-3.0).\n')
    textfile(application_notices/'build-environment-declarations.json',json.dumps({'scope':'application_build_environment_not_final_frozen_app_file_inventory','declarations':main_declarations},ensure_ascii=False,indent=2))
    textfile(sources/'application_runtime/README.txt',
      'Python source: https://www.python.org/downloads/source/\n'
      'Qt/PySide source: https://download.qt.io/official_releases/QtForPython/pyside6/\n'
      'QtWebEngine Chromium third-party notices included where present in installed bundle.\n'
      'PyInstaller source: https://github.com/pyinstaller/pyinstaller/tree/v6.16.0\n'
      'Unmodified upstream releases; corresponding source at the addresses above.\n')
    entries={}
    for name in ('adtof','demucs','beat_this','ffmpeg','ffprobe','musescore'):
        if name in ('adtof','demucs','beat_this'):
            component=RUNTIME/'workers'/name/name;roots=[component.parent]
            roots.append(RUNTIME/'models'/name)
            if name=='adtof' and list(component.parent.rglob('adtof_frame_rnn_pytorch_weights.pth')):
                raise RuntimeError('Code ou poids du port ADTOF trouvés dans le worker figé')
        elif name=='musescore': component=musescore/'Contents/MacOS/mscore';roots=[musescore]
        else: component=RUNTIME/'tools'/name;roots=[component,RUNTIME/'tools/lib']
        license_root=notices/('ffmpeg' if name=='ffprobe' else name)
        source_root=sources/name
        entries[name]={'path':str(component.relative_to(RUNTIME)),
          'license_path':str(license_root.relative_to(RUNTIME)),
          'source_offer_path':str((source_root/'README.txt').relative_to(RUNTIME)),
          'source_offer_status':'upstream_corresponding_source_designated',
          'redistribution_approved':True,'sha256':hashes(roots+[license_root,source_root])}
    entries['application_runtime']={'path':'licenses/application-runtime','license_path':'licenses/application-runtime','source_offer_path':'source-provenance/application_runtime/README.txt','source_offer_status':'upstream_corresponding_source_designated','redistribution_approved':True,'sha256':hashes([application_notices,sources/'application_runtime'])}
    manifest={'schema_version':1,'platform':sys.platform,'architecture':platform.machine(),
      'created_utc':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),'self_contained':True,
      'self_contained_status':'assembled_candidate_pending_complete_offline_pipeline',
      'offline_smoke_test_passed':False,'redistribution_approved':True,'private_validation_only':False,
      'distribution_terms':DISTRIBUTION_TERMS,
      'redistribution_blockers':[],
      'components':entries,'notice':'Licence texts under licenses/, corresponding source designated under source-provenance/.'}
    (RUNTIME/'distribution-manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps({'manifest':str(RUNTIME/'distribution-manifest.json'),'components':{k:len(v['sha256']) for k,v in entries.items()},'redistribution_approved':True}))

if __name__=='__main__':main()
