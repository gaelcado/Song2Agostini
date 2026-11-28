"""Pure synthetic C12 fixtures: no inference, real audio, reference or PDF render."""
import copy
import importlib.util
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pretty_midi
import pytest

from drum_lab.files import digest, load, write


spec = importlib.util.spec_from_file_location(
    'ablate_drum_cues', Path(__file__).parents[1] / 'lab/scripts/ablate_drum_cues.py')
script = importlib.util.module_from_spec(spec)
spec.loader.exec_module(script)


def grid_fixture():
    beats = [i * .5 for i in range(32)]
    return {'source': 'Beat This! final0 CPU, audio only', 'audio_sha256': 'fixture',
            'beat_times_seconds': beats, 'downbeat_times_seconds': beats[::4],
            'raw_beat_times_seconds': beats, 'raw_downbeat_times_seconds': beats[::4],
            'beat_downbeat_activation': [.9 if i % 4 == 0 else .05 for i in range(32)],
            'raw_beat_downbeat_activation': [.9 if i % 4 == 0 else .05 for i in range(32)],
            'bpm': 120., 'origin_seconds': 0., 'duration_seconds': 16.,
            'time_signature': '4/4', 'pulse_quarter_length': 1., 'subdivision': 4}


def infer_audio_meter(_audio, grid):
    return script.meter.infer_meter(grid, np.arange(.25, 15.5, .5))


def test_regroup_rebuilds_meter_before_bars_without_mutating_source(monkeypatch):
    monkeypatch.setattr(script.meter, 'infer_audio_meter', infer_audio_meter)
    events = [{'time': 0., 'class': 'kick'}]
    source = script.bars.apply_variable_bars(infer_audio_meter(None, grid_fixture()), events=events)
    original = copy.deepcopy(source)
    updated = script.regroup_without_drum_cues('unused', source, events, {})
    assert source == original
    assert updated['bar_evidence']['drum_cues'] is False
    assert updated['beat_times_seconds'] == source['beat_times_seconds']
    assert updated['meter_evidence'] == source['meter_evidence']


def test_regroup_refuses_nonreproducible_baseline(monkeypatch):
    monkeypatch.setattr(script.meter, 'infer_audio_meter', infer_audio_meter)
    events = [{'time': 0., 'class': 'kick'}]
    source = script.bars.apply_variable_bars(infer_audio_meter(None, grid_fixture()), events=events)
    source['beats_per_bar'] = 99
    with pytest.raises(ValueError, match='ne se reproduit pas exactement'):
        script.regroup_without_drum_cues('unused', source, events, {})


def test_regroup_restores_audio_origin_and_global_meter_before_replaying(monkeypatch):
    initial = grid_fixture()
    initial['time_signature'] = '3/4'
    initial['beat_downbeat_activation'] = [.9 if i % 4 == 2 else .05 for i in range(32)]
    events = [{'time': 1., 'class': 'kick'}]
    source = script.bars.apply_variable_bars(initial, events=events)
    assert source['time_signature'] == '4/4' and source['origin_seconds'] != initial['origin_seconds']
    def recover(_audio, grid):
        assert grid['origin_seconds'] == initial['downbeat_times_seconds'][0]
        assert not (set(grid) & (script.BAR_FIELDS - {'origin_seconds'}))
        recovered = copy.deepcopy(grid)
        recovered['time_signature'] = '3/4'
        return recovered
    monkeypatch.setattr(script.meter, 'infer_audio_meter', recover)
    result = script.regroup_without_drum_cues('unused', source, events, {})
    assert result['bar_evidence']['drum_cues'] is False


def fixture(tmp_path, monkeypatch):
    import drum_lab.final_verification as final
    import drum_lab.rendering as rendering
    monkeypatch.setattr(script.meter, 'infer_audio_meter', infer_audio_meter)
    monkeypatch.setattr(script.engraving, 'renderer', lambda: '/fake/mscore')
    monkeypatch.setattr(final, 'ROOT', tmp_path)
    monkeypatch.setattr(final.subprocess, 'run', lambda *a, **k: SimpleNamespace(stdout='Pages: 1\n'))
    def render(command, _env, _out):
        from render_fixture import fake_export
        fake_export(command)
        return 1
    monkeypatch.setattr(rendering, 'render', render)
    audio = tmp_path / 'audio.wav'; audio.write_bytes(b'synthetic audio placeholder')
    source = tmp_path / 'C00/case'; source.mkdir(parents=True)
    midi = pretty_midi.PrettyMIDI(initial_tempo=120)
    drums = pretty_midi.Instrument(0, is_drum=True)
    drums.notes = [pretty_midi.Note(90, 36, 0., .1), pretty_midi.Note(90, 38, .5, .6)]
    midi.instruments = [drums]; midi.write(str(source / 'raw.mid'))
    events = {'piece_id': 'synthetic', 'events': [
        {'time': 0., 'pitch': 36, 'class': 'kick'}, {'time': .5, 'pitch': 38, 'class': 'snare'}]}
    write(source / 'events.json', events)
    grid = grid_fixture(); grid['audio_sha256'] = digest(audio)
    grid = script.bars.apply_variable_bars(infer_audio_meter(None, grid), events=events['events'])
    write(source / 'grid.json', grid)
    config = {'grid_engine': 'beat_this', 'variable_meter': True, 'drum_downbeat_cues': True,
              'cymbal_streams_as_ride': True, 'compact': True, 'separate_drums': True}
    notation = script.engraving.engrave(source / 'raw.mid', grid, source / 'notation', 'Synthetic',
                                      compact=True, cymbal_streams_as_ride=True)
    import shutil
    for name in ('quantized.mid', 'score.musicxml', 'score.pdf'):
        shutil.copy2(source / 'notation' / name, source / name)
    artifacts = {key: str(source / name) for key, name in {
        'pdf': 'score.pdf', 'musicxml': 'score.musicxml', 'midi': 'quantized.mid', 'raw_midi': 'raw.mid'}.items()}
    production = {'status': 'completed', 'piece_id': 'synthetic', 'reference_used': False,
                  'synthetic': True, 'title': 'Synthetic', 'config': config,
                  'audio_sha256': digest(audio), 'source_sha256': script.module_hashes(),
                  'grid_sha256': digest(source / 'grid.json'), 'artifacts': artifacts,
                  'artifact_sha256': {key: digest(path) for key, path in artifacts.items()},
                  'quality': notation['quality']}
    write(source / 'production.json', production)
    return audio, source, tmp_path / 'C12/case'


def test_ablation_copies_detection_and_changes_only_one_configuration(tmp_path, monkeypatch):
    audio, source, out = fixture(tmp_path, monkeypatch)
    before = {name: digest(source / name) for name in script.SOURCE_NAMES}
    original = load(source / 'production.json')
    record = script.ablate(audio, source, out)
    assert record['status'] == 'completed'
    assert record['config'] == dict(original['config'], drum_downbeat_cues=False)
    assert digest(out / 'raw.mid') == before['raw.mid']
    assert digest(out / 'events.json') == before['events.json']
    assert before == {name: digest(source / name) for name in script.SOURCE_NAMES}
    assert all(load(out / 'ablation-check.json')['checks'].values())
    assert load(out / 'final-feedback.json')['integrity'] == 'passed'
    assert load(out / 'final-feedback.json')['musical_fidelity'] is None
    with pytest.raises(ValueError, match='existe déjà'):
        script.ablate(audio, source, out)


@pytest.mark.parametrize('change', ['audio', 'source_code', 'grid_hash'])
def test_ablation_refuses_incompatible_sources_before_render(tmp_path, monkeypatch, change):
    audio, source, out = fixture(tmp_path, monkeypatch)
    production = load(source / 'production.json')
    if change == 'audio':
        audio.write_bytes(b'changed audio')
    elif change == 'source_code':
        production['source_sha256']['src/drum_lab/meter.py'] = 'different'
    else:
        production['grid_sha256'] = 'different'
    write(source / 'production.json', production)
    with pytest.raises(ValueError):
        script.ablate(audio, source, out)
    assert not out.exists()
