"""Prepare/run a bounded private three-arm C00 platform parity diagnostic.

freeze and show perform no inference. run requires a campaign_guard cgroup
and the root orchestrator's explicit compute slot. It never runs notation,
uses references, modifies the product, or accesses the global inference cache.
"""
import argparse
import datetime
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
from c00_parity_common import (digest,write,require_guard,compare_metadata,compare_arrays,
                               compare_events,midi_signature)


def package_versions(python, names=None):
    site=Path(python).parent.parent/'lib/python3.11/site-packages'
    result={}
    names=names or ('torch','torchaudio','demucs','numpy','soundfile','julius','openunmix','einops','omegaconf','dora-search')
    for name in names:
        files=sorted(site.glob(name.replace('-','_')+'-*.dist-info/METADATA'))
        if len(files)!=1:raise ValueError('Missing or ambiguous package metadata: '+name)
        version=next(line[9:] for line in files[0].read_text().splitlines() if line.startswith('Version: '))
        result[name]=dict(version=version,metadata_path=str(files[0].resolve()))
    return result


def prepare(project,plan_path,out):
    project,plan_path,out=map(lambda p:Path(p).resolve(),(project,plan_path,out))
    plan=json.loads(plan_path.read_text());campaign=plan_path.parent
    base=campaign/'platform/c00-rocm-parity'
    if not out.is_relative_to(base):raise ValueError('Freeze output must be inside the private study directory')
    if len(plan['branches'])!=3 or plan['musical_candidate']!='C00' or plan['creates_new_musical_candidate']:
        raise ValueError('Only the approved three-arm C00 diagnostic is supported')
    profile=plan['checkpoint_and_profile'];probe=plan['phases'][0]
    if profile['checkpoint_sha256']!='8726e21a993978c7ba086d3872e7608d7d5bfca646ca4aca459ffda844faa8b4':
        raise ValueError('Original C00 checkpoint required')
    expected_profile=dict(seed=0,cpu_threads=4,shifts=0,split=True,overlap=.25,num_workers=0,
                          segment_override=None,transition_power=1.0,model_compute_dtype='float32',autocast=False,tf32=False)
    if any(profile.get(key)!=value for key,value in expected_profile.items()):
        raise ValueError('Frozen C00 inference parameters differ')
    expected_config=dict(separate_drums=True,compact=True,thresholds=[.22,.24,.32,.22,.30],
                         grid_engine='beat_this',variable_meter=True,drum_downbeat_cues=True,cymbal_streams_as_ride=True)
    if profile['C00_configuration']!=expected_config:
        raise ValueError('Original C00 notation options must be retained')
    if [(branch['id'],branch['device']) for branch in plan['branches']]!=[('A_cpu_product','cpu'),('B_cpu_rocm_runtime','cpu'),('C_gpu_rocm','cuda')]:
        raise ValueError('The three approved branches must remain unchanged')
    if digest(probe['audio'])!=probe['audio_sha256'] or digest(profile['weights_path'])!=profile['checkpoint_sha256']:
        raise ValueError('Audio/checkpoint does not match the approved plan')
    runtime=project/'work/linux-runtime';scripts=project/'lab/scripts'
    paths=dict(plan=plan_path,cpu_worker=project/'scripts/demucs_worker.py',
               adtof_worker=project/'scripts/adtof_worker.py',
               cpu_observer=scripts/'c00_cpu_observer.py',gpu_worker=scripts/'c00_rocm_worker.py',
               common=scripts/'c00_parity_common.py',orchestrator=Path(__file__).resolve(),
               ffmpeg=runtime/'tools/ffmpeg',ffmpeg_binary=runtime/'tools/native/usr/bin/ffmpeg',
               audio=Path(probe['audio']),checkpoint=Path(profile['weights_path']),
               adtof_weights=runtime/'envs/adtof/lib/python3.11/site-packages/adtof_pytorch/data/adtof_frame_rnn_pytorch_weights.pth',
               runtime_install=runtime/'runtime-install.json')
    static_audit=campaign/'c00-rocm-runtime-audit.json'
    if digest(paths['cpu_worker'])!=json.loads(static_audit.read_text())['current_worker_sha256']:
        raise ValueError('Original CPU worker changed after the static review')
    paths['static_runtime_audit']=static_audit
    files={str(path.resolve()):digest(path) for path in paths.values()}
    environments={}
    for env in ('demucs','research-rocm','adtof'):
        python=runtime/'envs'/env/'bin/python'
        names=('torch','numpy','librosa','scipy','soundfile','pretty-midi','mido','adtof-pytorch') if env=='adtof' else None
        versions=package_versions(python,names)
        environments[env]=dict(python=str(python),packages=versions)
        for value in versions.values():files[value['metadata_path']]=digest(value['metadata_path'])
        packages=('adtof_pytorch',) if env=='adtof' else ('demucs',)
        for package in packages:
            directory=python.parent.parent/'lib/python3.11/site-packages'/package
            tree={str(source.relative_to(directory)):digest(source) for source in sorted(directory.rglob('*.py'))}
            if package=='demucs' and hashlib.sha256(json.dumps(tree,sort_keys=True).encode()).hexdigest()!=plan['exact_demucs_source_tree_sha256']:
                raise ValueError('Demucs source tree changed after the static review')
            for source in sorted(directory.rglob('*.py')):files[str(source.resolve())]=digest(source)
    weights_meta=json.loads((runtime/'runtime-install.json').read_text())['models']['adtof']
    if digest(paths['adtof_weights'])!=weights_meta['sha256']:
        raise ValueError('Installed ADTOF weights differ from the verified runtime')
    commands=[]
    for branch in plan['branches']:
        environment=environments['demucs' if branch['id']=='A_cpu_product' else 'research-rocm']
        if branch['python']!=environment['python']:
            raise ValueError('Branch interpreter changed after the static review')
        expected={name:record['version'] for name,record in environment['packages'].items()}
        for name,version in branch['runtime_versions'].items():
            if version is not None and expected.get(name.replace('_','-'))!=version:
                raise ValueError('Runtime changed since the static plan: '+name)
        commands.append(dict(id=branch['id'],device=branch['device'],python=branch['python']))
    record=dict(schema_version=1,study='C00_platform_parity_ROCm',prepared_only=True,
                run_requires_root_authorization_and_campaign_guard=True,project=str(project),campaign=str(campaign),
                private_base=str(base),plan=plan,paths={name:str(path.resolve()) for name,path in paths.items()},
                hashes=files,environments=environments,branches=commands,
                maximum_separation_inferences=3,maximum_ADTOF_inferences=3,maximum_guard_seconds=300,
                reference_used=False,global_cache_used=False,inference_executed=False,
                prepared_utc=datetime.datetime.now(datetime.timezone.utc).isoformat())
    out.mkdir(parents=True,exist_ok=False)
    snapshots=out/'sources';snapshots.mkdir()
    for name in ('plan','cpu_worker','adtof_worker','cpu_observer','gpu_worker','common','orchestrator'):
        shutil.copy2(paths[name],snapshots/(name+Path(paths[name]).suffix))
    write(out/'freeze.json',record)
    return out/'freeze.json'


def validate_freeze(freeze):
    changed=[path for path,checksum in freeze['hashes'].items() if not Path(path).is_file() or digest(path)!=checksum]
    if changed:raise ValueError('Frozen inputs changed: '+', '.join(changed))


def command_plan(freeze,out):
    out=Path(out).resolve();base=Path(freeze['private_base'])
    if not out.is_relative_to(base):raise ValueError('Outputs must remain inside the private C00 study')
    p=freeze['paths'];commands=[]
    for branch in freeze['branches']:
        directory=out/branch['id'];separation=directory/'separation';detection=directory/'detection'
        worker=[branch['python'],p['gpu_worker'],p['audio'],str(separation),p['checkpoint']] if branch['device']=='cuda' else [branch['python'],p['cpu_observer'],p['cpu_worker'],p['audio'],str(separation),p['checkpoint']]
        adtof=[freeze['environments']['adtof']['python'],p['adtof_worker'],str(separation/'drums.wav'),
               str(directory/'activations.npy'),str(detection),'c00-platform-smoke',
               json.dumps(freeze['plan']['checkpoint_and_profile']['C00_configuration']['thresholds']),'False']
        commands.append(dict(**branch,separation_command=worker,detector_command=adtof,
                             separation_directory=str(separation),detection_directory=str(detection),
                             activations_path=str(directory/'activations.npy')))
    return commands


def run(freeze_path,out):
    require_guard()
    freeze_path,out=Path(freeze_path).resolve(),Path(out).resolve()
    freeze=json.loads(freeze_path.read_text());commands=command_plan(freeze,out)
    validate_freeze(freeze)
    if out.exists():raise FileExistsError('Existing attempts must be preserved')
    # Import format readers before starting any model, so missing dependencies fail early.
    import numpy as np
    import soundfile as sf
    import mido
    out.mkdir(parents=True)
    shutil.copy2(freeze_path,out/'freeze.json')
    environment=dict(os.environ,DRUM_LAB_HOME=freeze['project'],DRUM_LAB_RESOURCE_ROOT=freeze['project'],
                     DRUM_LAB_RUNTIME_ROOT=str(Path(freeze['project'])/'work/linux-runtime'),
                     DRUM_LAB_FFMPEG=freeze['paths']['ffmpeg'],
                     DRUM_LAB_C00_PARITY_BASE=freeze['private_base'],
                     DRUM_LAB_C00_CPU_SOURCE_SHA256=freeze['hashes'][freeze['paths']['cpu_worker']],
                     DRUM_LAB_C00_CHECKPOINT_SHA256=freeze['plan']['checkpoint_and_profile']['checkpoint_sha256'],
                     PYTHONPATH=str(Path(freeze['project'])/'src'))
    environment['PATH']=str(Path(freeze['project'])/'work/linux-runtime/tools')+':'+environment.get('PATH','')
    result=dict(status='running',study=freeze['study'],reference_used=False,global_cache_used=False,
                creates_musical_candidate=False,promotion_authorized=False,commands=commands,arms=[],comparisons=[])
    beginning=time.monotonic();deadline=beginning+290
    write(out/'parity.json',result)
    try:
        for command in commands:
            validate_freeze(freeze)
            arm_dir=out/command['id'];arm_dir.mkdir()
            arm=dict(id=command['id'],device=command['device'],fresh_prediction_cache=True,
                     OS_kernel_cache_temperature='indeterminate')
            for name,args in [('separation',command['separation_command']),('detection',command['detector_command'])]:
                if name=='detection':
                    Path(command['detection_directory']).mkdir()
                    if Path(command['activations_path']).exists():raise ValueError('Fresh private activations required')
                remaining=int(deadline-time.monotonic())
                if remaining<=0:raise TimeoutError('Internal diagnostic time budget exhausted')
                started=time.monotonic()
                with (arm_dir/(name+'.log')).open('w') as log:
                    subprocess.run(args,env=environment,cwd=freeze['project'],check=True,
                                   stdout=log,stderr=subprocess.STDOUT,timeout=remaining)
                arm[name+'_process_seconds']=time.monotonic()-started
            sep=Path(command['separation_directory'])
            arm.update(observation=json.loads((sep/'execution-observation.json').read_text()),
                       separation_metadata=json.loads((sep/'separation.json').read_text()))
            expected_env='demucs' if command['id']=='A_cpu_product' else 'research-rocm'
            expected_version=freeze['environments'][expected_env]['packages']['torch']['version']
            if arm['observation']['device']!=command['device'] or arm['observation']['torch_version']!=expected_version:
                raise ValueError('Observed runtime/device differs from the freeze')
            result['arms'].append(arm);write(out/'parity.json',result)
        for left,right in [(0,1),(1,2),(0,2)]:
            first,second=commands[left],commands[right]
            a,sra=sf.read(Path(first['separation_directory'])/'drums.wav',dtype='float32',always_2d=True)
            b,srb=sf.read(Path(second['separation_directory'])/'drums.wav',dtype='float32',always_2d=True)
            gates=freeze['plan']['comparison_gates']
            metadata=compare_metadata(result['arms'][left]['observation'],result['arms'][right]['observation'])
            audio=compare_arrays(a,b,max_absolute=gates['audio']['proposed_max_abs_difference'],relative_l2=gates['audio']['proposed_relative_l2_error'])
            audio['sample_rate_equal']=sra==srb;audio['passed']=audio['passed'] and sra==srb
            activation=compare_arrays(np.load(first['activations_path'],allow_pickle=False),np.load(second['activations_path'],allow_pickle=False),
                                      max_absolute=gates['activations']['proposed_max_abs_difference'],element_rtol=gates['activations']['proposed_relative_tolerance'])
            da,db=Path(first['detection_directory']),Path(second['detection_directory'])
            events=compare_events(json.loads((da/'events.json').read_text()),json.loads((db/'events.json').read_text()))
            midi_equal=midi_signature(da/'raw.mid')==midi_signature(db/'raw.mid')
            passed=all([metadata['passed'],audio['passed'],activation['passed'],events['passed'],midi_equal])
            result['comparisons'].append(dict(pair=[first['id'],second['id']],metadata=metadata,audio=audio,
                                               activations=activation,events=events,midi_semantics_equal=midi_equal,passed=passed))
        result.update(status='completed',smoke_equivalent=all(value['passed'] for value in result['comparisons']),
                      total_diagnostic_seconds=time.monotonic()-beginning,notation_executed=False,
                      full_audio_confirmation_authorized=False,verification_seconds=None,
                      scope='Short smoke only; no partition identity or universal platform equivalence claimed')
        write(out/'parity.json',result)
        return 0 if result['smoke_equivalent'] else 2
    except Exception as error:
        result.update(status='failed',error_type=type(error).__name__,error=str(error),
                      total_diagnostic_seconds=time.monotonic()-beginning)
        write(out/'parity.json',result)
        raise


def main():
    parser=argparse.ArgumentParser(description=__doc__);sub=parser.add_subparsers(dest='action',required=True)
    prepared=sub.add_parser('freeze');prepared.add_argument('--project',type=Path,default=Path(__file__).resolve().parents[2]);prepared.add_argument('--plan',type=Path,required=True);prepared.add_argument('--out',type=Path,required=True)
    for name in ('show','run'):
        command=sub.add_parser(name);command.add_argument('--freeze',type=Path,required=True);command.add_argument('--out',type=Path,required=True)
    args=parser.parse_args()
    if args.action=='freeze':print(prepare(args.project,args.plan,args.out))
    elif args.action=='show':print(json.dumps(dict(inference_executed=False,commands=command_plan(json.loads(args.freeze.read_text()),args.out)),indent=2))
    else:raise SystemExit(run(args.freeze,args.out))


if __name__=='__main__':main()
