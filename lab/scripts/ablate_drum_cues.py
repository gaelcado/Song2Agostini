"""C12: reuse a completed C00 run, disable only detector cues for bar grouping.

Run under campaign_guard in an available rendering slot. No transcription,
Beat This inference, musical reference or scoring is used. Audio-only meter
evidence is recomputed, and the original grouping must replay exactly first.
"""
import argparse
import copy
import datetime
from pathlib import Path
import shutil
import time
import xml.etree.ElementTree as ET

from drum_lab import bars, engraving, meter, quantization
from drum_lab.files import digest, load, write
from drum_lab.final_verification import verify_final
from drum_lab.pipeline import drum_only_events


BAR_FIELDS = {'bar_start_beat_indices', 'bar_beats', 'bar_evidence', 'variable_meter',
              'beats_per_bar', 'origin_seconds', 'time_signature'}
SOURCE_NAMES = ('events.json', 'raw.mid', 'grid.json', 'production.json',
                'quantized.mid', 'score.musicxml', 'score.pdf')


def module_hashes():
    return {f'src/drum_lab/{name}.py': digest(module.__file__) for name, module in
            [('meter', meter), ('bars', bars), ('quantization', quantization), ('engraving', engraving)]}


def validate_baseline(production, grid, audio_sha256):
    config = production['config']
    if production.get('status') != 'completed' or production.get('reference_used') is not False:
        raise ValueError('Une baseline audio seule terminée est requise')
    required = {'grid_engine': 'beat_this', 'variable_meter': True,
                'drum_downbeat_cues': True, 'cymbal_streams_as_ride': True}
    if any(config.get(key) != value for key, value in required.items()):
        raise ValueError('Configuration source incompatible avec l’ablation C12')
    if production.get('audio_sha256') != audio_sha256 or grid.get('audio_sha256') != audio_sha256:
        raise ValueError('Audio différent de la baseline ou de sa grille')
    if grid.get('source') != 'Beat This! final0 CPU, audio only':
        raise ValueError('Grille Beat This final0 audio seule requise')
    # Presentation may have changed independently; musical preprocessing may not.
    for path, value in module_hashes().items():
        if path.endswith('/engraving.py'):
            continue
        if production.get('source_sha256', {}).get(path) != value:
            raise ValueError('Code musical différent de celui de la baseline : ' + path)


def regroup_without_drum_cues(audio, source_grid, events, config):
    """Recover pre-grouping audio state and prove that ON reproduces C00."""
    pre = copy.deepcopy(source_grid)
    for key in BAR_FIELDS:
        pre.pop(key, None)
    downbeats = pre.get('downbeat_times_seconds', [])
    if not downbeats:
        raise ValueError('Premiers temps modèle absents')
    pre['origin_seconds'] = downbeats[0]
    pre = meter.infer_audio_meter(audio, pre)
    replay = bars.apply_variable_bars(pre, events=events)
    if config.get('local_tuplets'):
        replay['local_tuplets'] = True
        pre['local_tuplets'] = True
    if replay != source_grid:
        raise ValueError('La grille baseline ne se reproduit pas exactement ; ablation refusée')
    result = bars.apply_variable_bars(pre, events=None)
    if {k: v for k, v in result.items() if k not in BAR_FIELDS} != {
            k: v for k, v in source_grid.items() if k not in BAR_FIELDS}:
        raise ValueError('L’ablation a modifié une donnée autre que la segmentation')
    return result


def ablate(audio, source, out):
    started = time.monotonic()
    audio, source, out = Path(audio).resolve(), Path(source).resolve(), Path(out).resolve()
    if out.is_relative_to(source) or source.is_relative_to(out):
        raise ValueError('Le nouveau run doit être séparé de la baseline')
    if out.exists():
        raise ValueError('Le dossier de sortie existe déjà')
    snapshot = {name: digest(source / name) for name in SOURCE_NAMES}
    audio_sha256 = digest(audio)
    production, original_grid = load(source / 'production.json'), load(source / 'grid.json')
    validate_baseline(production, original_grid, audio_sha256)
    if production.get('grid_sha256') != snapshot['grid.json']:
        raise ValueError('Grille source modifiée depuis la production')
    for key, name in {'raw_midi': 'raw.mid', 'midi': 'quantized.mid',
                      'musicxml': 'score.musicxml', 'pdf': 'score.pdf'}.items():
        if (Path(production['artifacts'][key]).resolve() != source / name
                or production['artifact_sha256'][key] != snapshot[name]):
            raise ValueError('Artefact source incompatible avec la production')
    events = drum_only_events(load(source / 'events.json'))
    if events['piece_id'] != production['piece_id']:
        raise ValueError('Identité des événements différente de la baseline')
    config = dict(production['config'], drum_downbeat_cues=False)
    source_code = module_hashes()
    out.mkdir(parents=True, exist_ok=False)
    record = {key: copy.deepcopy(production[key]) for key in (
        'schema_version', 'piece_id', 'title', 'synthetic', 'audio_duration_seconds',
        'runtime_identity', 'event_count', 'percussion_only', 'grid_dependencies',
        'grid_model_sha256') if key in production}
    record.update(status='running', config=config, reference_used=False,
                  created_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
                  audio_sha256=audio_sha256, grid_engine='beat_this',
                  source_sha256=source_code,
                  ablation_provenance={'candidate': 'C12', 'baseline_run': str(source),
                      'baseline_sha256': snapshot, 'script_sha256': digest(__file__),
                      'changed_configuration': {'drum_downbeat_cues': {'before': True, 'after': False}},
                      'detector_inference_reused': True, 'beat_this_inference_reused': True})
    write(out / 'production.json', record)
    try:
        grid = regroup_without_drum_cues(audio, original_grid, events['events'], production['config'])
        for name in ('events.json', 'raw.mid'):
            shutil.copy2(source / name, out / name)
        write(out / 'grid.json', grid)
        title = production.get('title') or ET.parse(source / 'score.musicxml').findtext(
            './work/work-title', 'Batterie - transcription automatique')
        notation = engraving.engrave(out / 'raw.mid', grid, out / 'notation', title,
                                     compact=config['compact'], cymbal_streams_as_ride=True)
        for name in ('score.pdf', 'score.musicxml', 'quantized.mid'):
            shutil.copy2(out / 'notation' / name, out / name)
        checks = {'events_bytes_identical': digest(out / 'events.json') == snapshot['events.json'],
                  'raw_midi_bytes_identical': digest(out / 'raw.mid') == snapshot['raw.mid'],
                  'source_files_unchanged': snapshot == {name: digest(source / name) for name in SOURCE_NAMES},
                  'audio_unchanged': digest(audio) == audio_sha256,
                  'code_unchanged': module_hashes() == source_code,
                  'baseline_grid_replayed_exactly': True,
                  'audio_meter_evidence_identical': grid.get('meter_evidence') == original_grid.get('meter_evidence'),
                  'only_segmentation_changed': {k: v for k, v in grid.items() if k not in BAR_FIELDS} ==
                      {k: v for k, v in original_grid.items() if k not in BAR_FIELDS}}
        for key in ('beat_times_seconds', 'downbeat_times_seconds', 'beat_downbeat_activation',
                    'raw_beat_times_seconds', 'raw_downbeat_times_seconds', 'raw_beat_downbeat_activation'):
            checks[key + '_identical'] = grid.get(key) == original_grid.get(key)
        if not all(checks.values()):
            raise ValueError('Une invariance de l’ablation a échoué')
        write(out / 'ablation-check.json', {'status': 'passed', 'checks': checks,
            'changed_grid_fields': sorted(k for k in set(grid) | set(original_grid)
                                         if grid.get(k) != original_grid.get(k)),
            'reference_used': False, 'musical_fidelity': None})
        artifacts = {key: str(out / name) for key, name in {
            'pdf': 'score.pdf', 'musicxml': 'score.musicxml', 'midi': 'quantized.mid', 'raw_midi': 'raw.mid'}.items()}
        record.update(status='completed', artifacts=artifacts,
                      artifact_sha256={key: digest(path) for key, path in artifacts.items()},
                      grid_sha256=digest(out / 'grid.json'), meter_policy=grid.get('meter_evidence', {}),
                      quality=notation['quality'], warnings=notation.get('warnings', []),
                      notation_status='draft_rendered', duration_seconds=time.monotonic() - started)
        write(out / 'production.json', record)
        if verify_final(out)['integrity'] != 'passed':
            raise RuntimeError('Intégrité du nouveau run échouée')
        return record
    except Exception as error:
        record.update(status='failed', error=str(error), duration_seconds=time.monotonic() - started)
        write(out / 'production.json', record)
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--audio', required=True)
    parser.add_argument('--run', required=True, help='Completed baseline C00 run')
    parser.add_argument('--out', required=True, help='New runs/C12/CASE folder')
    args = parser.parse_args()
    ablate(args.audio, args.run, args.out)
    print('C12 terminée ; invariances et intégrité contrôlées ; aucun score calculé.')


if __name__ == '__main__':
    main()
