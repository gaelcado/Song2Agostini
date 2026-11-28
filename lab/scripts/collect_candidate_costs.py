"""Collect existing audio-engine cost metadata; never run engines or verification."""
import argparse
import datetime
import hashlib
import json
import math
from pathlib import Path
import sys


def number(value):
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) and value >= 0 else None


class Metadata:
    def __init__(self, project, campaign, snapshot=None):
        self.project, self.campaign = Path(project).resolve(), Path(campaign).resolve()
        self.snapshots, self.records, self.warnings = {}, {}, []
        self.snapshot = snapshot

    def glob(self, base, pattern):
        base = Path(base).resolve()
        if self.snapshot is None:
            return sorted(base.glob(pattern))
        return sorted(Path(path) for path in self.snapshot
                      if Path(path).is_relative_to(base) and Path(path).relative_to(base).match(pattern))

    def exists(self, path):
        return str(Path(path).resolve()) in self.snapshot if self.snapshot is not None else Path(path).is_file()

    def load(self, path):
        path = Path(path).resolve()
        if not path.is_relative_to(self.project/'work') or path.is_relative_to(self.project/'work/verification'):
            raise ValueError('Only audio-engine metadata under work/ is allowed')
        allowed = {'production.json', 'inference.json', 'separation.json', 'grid.json', 'notation.json',
                   'cache.json', 'baseline.json', 'audio-cohort.json'}
        if path.name not in allowed:
            raise ValueError('Metadata filename is not allowed')
        if self.snapshot is not None:
            saved = self.snapshot.get(str(path))
            if saved is None:
                return None
            raw = saved['raw'].encode('utf-8')
            if hashlib.sha256(raw).hexdigest() != saved['sha256']:
                raise ValueError('Archived metadata hash mismatch')
        else:
            if not path.is_file():
                return None
            raw = path.read_bytes()
        self.snapshots[str(path)] = hashlib.sha256(raw).hexdigest()
        self.records[str(path)] = dict(sha256=self.snapshots[str(path)], raw=raw.decode('utf-8'))
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            self.warnings.append('Metadata incomplete or being written: '+str(path))
            return None


def cache_state(*records, reused=False):
    if reused:
        return dict(status='hot', evidence='Explicit inference_reused/ablation provenance')
    for record in records:
        if not record:
            continue
        for field in ('cache_hit', 'cache_used', 'inference_reused'):
            if isinstance(record.get(field), bool):
                return dict(status='hot' if record[field] else 'cold', evidence='Explicit '+field)
    return dict(status='indeterminate', evidence='Cache identity alone does not record a hit or miss')


def component(path, record, role, cache=None, seconds_field=None):
    if not record:
        return None
    fields = [seconds_field] if seconds_field else ['seconds', 'duration_seconds']
    elapsed = next((number(record.get(field)) for field in fields if number(record.get(field)) is not None), None)
    device = record.get('device')
    gpu_bytes = number(record.get('max_gpu_bytes', record.get('max_allocated_gpu_bytes')))
    device_basis = 'metadata' if device else None
    if not device and gpu_bytes is not None and gpu_bytes > 0:
        device, device_basis = 'gpu', 'Measured allocated GPU memory in metadata'
    if not device and role == 'grid' and 'CPU' in record.get('source', ''):
        device, device_basis = 'cpu', 'Grid source declares CPU'
    if not device and record.get('engine') in ('adtof', 'larsnet_adtof'):
        device, device_basis = 'cpu', 'CPU worker contract; device not separately recorded'
    keep = ('engine', 'model', 'worker_sha256', 'weights_sha256', 'checkpoint_sha256', 'config_sha256',
            'vendor_commit', 'vendor_revision', 'torch', 'torch_version', 'versions', 'hip', 'gpu',
            'runtime_identity', 'audio_sha256', 'detector_audio_sha256', 'output_sha256',
            'source', 'load_seconds', 'batch_size', 'amp', 'overlap', 'dtype', 'seed')
    return dict(metadata_path=str(Path(path).resolve()), role=role,
                reported_origin_seconds=elapsed, cache=cache or cache_state(record),
                current_run_charged_seconds=None,
                timing_scope='Origin measurement; may be inherited when artifacts are reused',
                runtime_device=device, runtime_device_basis=device_basis,
                peak_allocated_gpu_bytes=gpu_bytes,
                peak_rss_bytes=number(record.get('peak_rss_bytes')),
                provenance={key:record[key] for key in keep if key in record})


def collect(project, campaign, snapshot=None):
    project, campaign = Path(project).resolve(), Path(campaign).resolve()
    metadata = Metadata(project, campaign, snapshot=snapshot)
    cohort = metadata.load(campaign/'audio-cohort.json') or {}
    baseline = metadata.load(campaign/'baseline.json') or {}
    cases = {}
    for path in metadata.glob(campaign/'runs', 'C[0-9][0-9]/*/production.json'):
        cases.setdefault((path.parent.parent.name, path.parent.name), {})['production_path'] = path
    for case, directory in baseline.get('runs', {}).items():
        path = Path(directory)
        if not path.is_absolute():
            path = project/path
        cases.setdefault(('C00', case), {}).setdefault('production_path', path/'production.json')
    for path in metadata.glob(campaign/'detections', 'C[0-9][0-9]/*/inference.json'):
        cases.setdefault((path.parent.parent.name, path.parent.name), {})['inference_path'] = path
    for size, candidate in [('small', 'C09'), ('medium', 'C10'), ('large', 'C11')]:
        path = campaign/'detections'/('muscriptor-'+size+'-md')/'inference.json'
        if metadata.exists(path):
            cases.setdefault((candidate, 'md'), {})['inference_path'] = path
    rows = []
    for (candidate, case), entry in sorted(cases.items()):
        pp = entry.get('production_path')
        production = metadata.load(pp) if pp else None
        production = production or {}
        directory = pp.parent if pp else None
        ablation = production.get('ablation_provenance', {})
        provenance = production.get('detector_provenance', {})
        ip = entry.get('inference_path')
        if not ip and provenance.get('directory'):
            ip = Path(provenance['directory'])/'inference.json'
        inference = metadata.load(ip) if ip else None
        detector_cache = metadata.load(ip.parent/'cache.json') if ip else (metadata.load(directory/'cache.json') if directory else None)
        detector = component(ip, inference, 'detection', cache_state(inference, detector_cache)) if ip else None
        if detector is None and production and not ablation and production.get('runtime_identity', {}).get('environment') == 'adtof':
            detector = component(pp, dict(engine='adtof', runtime_identity=production['runtime_identity']),
                                 'detection', cache_state(detector_cache))
        gp = directory/'grid.json' if directory else None
        grid_record = metadata.load(gp) if gp else None
        grid_reused = bool(ablation.get('beat_this_inference_reused') or (grid_record or {}).get('cache_provenance', {}).get('inference_reused'))
        grid = component(gp, grid_record, 'grid', cache_state((grid_record or {}).get('cache_provenance'), reused=grid_reused), 'inference_seconds') if gp else None
        np = directory/'notation/notation.json' if directory else None
        notation = metadata.load(np) if np else None
        engraving = component(np, notation, 'engraving_and_export') if np else None
        if engraving:
            engraving['timing_scope'] = 'Notation, quantization, MusicXML and PDF export; includes renderer retries'
            engraving['current_run_charged_seconds'] = engraving['reported_origin_seconds']
        separation_paths = []
        if candidate == 'C00' and directory:
            separation_paths.append(directory/'separation/separation.json')
        elif candidate in ('C02', 'C03'):
            separation_paths.append(campaign/'separations/ft'/case/'separation.json')
            if candidate == 'C03':
                separation_paths.append(campaign/'separations/larsnet'/case/'separation.json')
        elif candidate in ('C07', 'C08'):
            separation_paths.append(campaign/'separations'/('scnet' if candidate == 'C07' else 'bs_roformer')/case/'separation.json')
        elif ablation.get('baseline_run'):
            separation_paths.append(Path(ablation['baseline_run'])/'separation/separation.json')
        elif inference and inference.get('source') and inference.get('detector_audio_sha256') and inference.get('detector_audio_sha256') != inference.get('audio_sha256'):
            separation_paths.append(Path(inference['source']).parent/'separation.json')
        separations = []
        for sp in separation_paths:
            sr = metadata.load(sp)
            if not sr:
                continue
            sc = metadata.load(sp.parent/'cache.json')
            item = component(sp, sr, 'separation', cache_state(sr, sc, reused=bool(ablation.get('detector_inference_reused'))))
            item['shared_origin_id'] = metadata.snapshots[str(sp.resolve())]
            separations.append(item)
        if ablation.get('detector_inference_reused'):
            detector = dict(metadata_path=None, role='detection', reported_origin_seconds=None,
                            current_run_charged_seconds=None, cache=cache_state(reused=True),
                            timing_scope='Frozen detector output reused; no new detection timing',
                            runtime_device=None, runtime_device_basis=None,
                            peak_allocated_gpu_bytes=None, peak_rss_bytes=None, provenance={})
        scope = 'unavailable'
        if production:
            scope = 'ablation_with_reused_inference' if ablation else ('post_detection_processing_only' if provenance else 'full_pipeline_cache_temperature_indeterminate')
        total = number(production.get('duration_seconds')) if scope == 'full_pipeline_cache_temperature_indeterminate' else None
        separated_values = [item['reported_origin_seconds'] for item in separations]
        separation_seconds = sum(separated_values) if separated_values and len(separations) == len(separation_paths) and all(value is not None for value in separated_values) else None
        parts = separations + [item for item in (detector, grid, engraving) if item]
        gpu_values = [part['peak_allocated_gpu_bytes'] for part in parts if part['peak_allocated_gpu_bytes'] is not None]
        rss_values = [part['peak_rss_bytes'] for part in parts if part['peak_rss_bytes'] is not None]
        status = production.get('status') or (inference or {}).get('status')
        if status == 'completed' and not production:
            status = 'detection_completed_without_production'
        audio_hash = production.get('audio_sha256') or (inference or {}).get('audio_sha256') or cohort.get(case, {}).get('sha256')
        duration = number(production.get('audio_duration_seconds')) or number((inference or {}).get('audio_seconds'))
        notes = []
        if detector_cache:
            notes.append('Detector cache identity exists, but hit/miss was not recorded')
        if grid and grid_reused:
            notes.append('Grid origin inference time is inherited; it is not charged to this ablation')
        if provenance:
            notes.append('Production timer excludes external detection and separation; it is not an end-to-end total')
        if separations:
            notes.append('Separation origin time may be shared/reused; do not sum it as campaign wall time')
        if inference and inference.get('status') == 'failed':
            notes.append('Failed inference cost; no complete transcription produced')
        separation_applicable = True if separation_paths else None
        if inference and not separation_paths and (inference.get('detector_audio_sha256') == inference.get('audio_sha256') or inference.get('engine') in ('muscriptor', 'yourmt3_plus', 'adt_str')):
            separation_applicable = False
        rows.append(dict(candidate=candidate, case=case, status=status, audio_sha256=audio_hash,
                         audio_seconds=duration, production_scope=scope,
                         seconds=dict(separation_origin=separation_seconds,
                                      detection_origin=detector['reported_origin_seconds'] if detector else None,
                                      grid_model_origin=grid['reported_origin_seconds'] if grid else None,
                                      engraving_and_export=engraving['reported_origin_seconds'] if engraving else None,
                                      production_observed=number(production.get('duration_seconds')),
                                      end_to_end_observed=total),
                         cache_temperature='hot' if ablation else 'indeterminate',
                         separation_applicable=separation_applicable,
                         separation=separations, detection=detector, grid=grid, engraving=engraving,
                         production_metadata_path=str(pp.resolve()) if pp else None,
                         production_runtime_identity=production.get('runtime_identity'),
                         detector_cache_runtime=(detector_cache or {}).get('runtime'),
                         detector_cache_identity={key:detector_cache[key] for key in ('key','audio','worker','weights','dependencies','runtime') if detector_cache and key in detector_cache},
                         peak_allocated_gpu_bytes=max(gpu_values) if gpu_values else None,
                         peak_rss_bytes=max(rss_values) if rss_values else None,
                         memory_scope='Maximum of available component measurements; missing components remain unmeasured',
                         notes=notes))
    return dict(schema_version=1, reference_used=False, metadata_only=True,
                verification_time_included=False, new_benchmarks_executed=False,
                rows=rows, metadata_sha256=metadata.snapshots, warnings=metadata.warnings,
                metadata_snapshot=metadata.records,
                policy=['Missing measurements are null; no residual time is relabelled as detection',
                        'Grid duration_seconds is audio duration, never processing time',
                        'No cold/warm speed ratio is computed',
                        'Cache identity alone never establishes a hit or miss',
                        'Origin component times are not reconstructed end-to-end totals',
                        'No guard/queue elapsed time is used because it can include verification'])


def markdown(report):
    def value(v):
        return 'N/D' if v is None else f'{v:.2f}'
    lines = ['# Coûts existants — métadonnées audio seules', '',
             'Aucun nouveau benchmark. Aucun accès aux références ni à work/verification. Les temps de vérification sont exclus.', '',
             'Les durées de séparation, détection et grille ci-dessous sont des **mesures d’origine** : elles peuvent provenir d’un cache réutilisé. Le temps de production des candidates externes couvre seulement le traitement après détection. Il ne remplace jamais un total complet.', '',
             'N/D signifie non mesuré. Aucun ratio de vitesse ni classement de coût n’est calculé entre périmètres ou températures de cache différents.', '',
             '| Candidate | Cas | État | Séparation origine (s) | Détection origine (s) | Grille origine (s) | Gravure/export (s) | Production observée (s) | Total complet observé (s) | Cache |',
             '|---|---|---|---:|---:|---:|---:|---:|---:|---|']
    for row in report['rows']:
        s = row['seconds']
        separation = 'S/O' if row['separation_applicable'] is False else value(s['separation_origin'])
        lines.append('| '+' | '.join([row['candidate'], row['case'], str(row['status']),
                     separation, *[value(s[key]) for key in ('detection_origin','grid_model_origin','engraving_and_export','production_observed','end_to_end_observed')], row['cache_temperature']])+' |')
    lines += ['', 'S/O : séparation non applicable au moteur sur ce mix.', '',
              '| Candidate | Cas | Runtime des composantes d’origine | Pic GPU alloué mesuré (Gio) | Pic RSS mesuré (Gio) |',
              '|---|---|---|---:|---:|']
    for row in report['rows']:
        parts = row['separation']+[item for item in (row['detection'],row['grid']) if item]
        devices = sorted({part['runtime_device'] for part in parts if part['runtime_device']})
        gpu = row['peak_allocated_gpu_bytes']
        rss = row['peak_rss_bytes']
        lines.append('| '+' | '.join([row['candidate'],row['case'],', '.join(devices) or 'N/D',
                     value(gpu/1024**3 if gpu is not None else None),value(rss/1024**3 if rss is not None else None)])+' |')
    lines += ['', 'Le JSON compagnon conserve pour chaque composante le fichier source, son empreinte, le périmètre du chronomètre, les indices de cache et le runtime CPU/GPU déclaré ou déduit du contrat du worker. Les pics mémoire sont uniquement ceux effectivement enregistrés ; une limite cgroup n’est pas une mesure de mémoire.', '',
              'Les coûts partagés de séparation ne doivent pas être additionnés comme temps total de la campagne. Les échecs restent inclus comme dépenses de calcul, sans transcription complète.', '',
              'La comparaison C00/C02/C06 reste descriptive tant que les temps de détection C00 et les températures de cache ne sont pas enregistrés avec un périmètre commun. Une production C06 de quelques secondes n’est pas un benchmark complet à froid.', '',
              f"Métadonnées figées par SHA-256 : {len(report['metadata_sha256'])} fichiers. Le JSON expose les valeurs absentes comme null.", '']
    return '\n'.join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--project', type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument('--campaign', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True, help='New private output directory; never overwritten')
    parser.add_argument('--snapshot', type=Path, help='Replay an archived METADATA.json instead of reading live engine files')
    args = parser.parse_args()
    campaign, out = args.campaign.resolve(), args.out.resolve()
    if not out.is_relative_to(campaign):
        parser.error('--out must be inside the private campaign directory')
    snapshot = None
    if args.snapshot:
        archived = args.snapshot.resolve()
        if not archived.is_relative_to(campaign) or archived.name != 'METADATA.json':
            parser.error('--snapshot must be an archived METADATA.json inside this campaign')
        snapshot = json.loads(archived.read_text())
    report = collect(args.project, campaign, snapshot=snapshot)
    metadata_snapshot = report.pop('metadata_snapshot')
    report.update(created_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
                  collector_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(), command=sys.argv)
    out.mkdir(parents=True, exist_ok=False)
    snapshot_text = json.dumps(metadata_snapshot, indent=2, ensure_ascii=False)+'\n'
    (out/'METADATA.json').write_text(snapshot_text)
    (out/'collector.py').write_bytes(Path(__file__).read_bytes())
    report.update(metadata_archive_sha256=hashlib.sha256(snapshot_text.encode('utf-8')).hexdigest(),
                  reproduction_command=[sys.executable,str(out/'collector.py'),'--project',str(args.project.resolve()),
                                        '--campaign',str(campaign),'--snapshot',str(out/'METADATA.json'),'--out','NEW_OUTPUT_DIRECTORY_INSIDE_CAMPAIGN'])
    (out/'costs.json').write_text(json.dumps(report, indent=2, ensure_ascii=False)+'\n')
    (out/'COSTS.md').write_text(markdown(report))
    print(json.dumps(dict(rows=len(report['rows']), warnings=len(report['warnings']), output=str(out))))


if __name__ == '__main__':
    main()
