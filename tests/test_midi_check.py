"""Synthetic MIDI timing fixtures; no source audio or reference score is read."""
import importlib.util
from pathlib import Path

import mido
import numpy as np
import pytest


spec = importlib.util.spec_from_file_location(
    'midi_check', Path(__file__).parents[1] / 'lab/scripts/midi_check.py')
checker = importlib.util.module_from_spec(spec)
spec.loader.exec_module(checker)


def reference(tmp_path, monkeypatch, onsets, signatures=(), tempos=(), offset=0.):
    midi = mido.MidiFile(ticks_per_beat=480)
    track = mido.MidiTrack(); midi.tracks.append(track)
    events = [] if any(tick == 0 for tick, _ in tempos) else [(0, mido.MetaMessage('set_tempo', tempo=500000))]
    events.extend((tick, mido.MetaMessage('time_signature', numerator=num, denominator=den))
                  for tick, num, den in signatures)
    events.extend((tick, mido.MetaMessage('set_tempo', tempo=tempo)) for tick, tempo in tempos)
    for tick in onsets:
        events.extend([(tick, mido.Message('note_on', channel=9, note=36, velocity=100)),
                       (tick + 48, mido.Message('note_off', channel=9, note=36))])
    previous = 0
    for tick, event in sorted(events, key=lambda item: item[0]):
        track.append(event.copy(time=tick - previous)); previous = tick
    path = tmp_path / 'synthetic.mid'; midi.save(path)
    times = np.arange(0., 20., .01)
    monkeypatch.setattr(checker, 'band_envelopes', lambda _: (
        times, {name: np.ones(len(times)) for name in ('low', 'mid', 'high')}))
    return checker.prepare_reference(path, 'unused-audio', offset=str(offset))


def test_last_partially_sounding_measure_keeps_full_signature(tmp_path, monkeypatch):
    frozen = reference(tmp_path, monkeypatch, [0, 1920, 2400])
    assert [bar['num'] for bar in frozen['bars']] == [4, 4]
    assert frozen['bars'][-1]['end'] == pytest.approx(4.)


def test_tempo_changes_use_ticks_for_positions_and_final_bar_end(tmp_path, monkeypatch):
    frozen = reference(tmp_path, monkeypatch, [0, 1440, 2400], tempos=[(960, 1000000)])
    assert frozen['events'][1]['beat'] == pytest.approx(4.)
    assert frozen['bars'][0]['end'] == pytest.approx(3.)
    assert frozen['bars'][-1]['end'] == pytest.approx(7.)


def test_final_signature_change_uses_its_own_bar_duration(tmp_path, monkeypatch):
    frozen = reference(tmp_path, monkeypatch, [0, 2160], signatures=[(1920, 3, 4)])
    assert [bar['num'] for bar in frozen['bars']] == [4, 3]
    assert frozen['bars'][-1]['end'] == pytest.approx(3.5)


def test_compound_meter_counts_denominator_notes(tmp_path, monkeypatch):
    frozen = reference(tmp_path, monkeypatch, [0, 960], signatures=[(0, 6, 8)])
    assert frozen['bars'][0]['num'] == 6
    assert frozen['bars'][0]['end'] == pytest.approx(1.5)
    assert frozen['events'][-1]['beat'] == pytest.approx(5.)


def test_single_short_note_still_has_complete_bar(tmp_path, monkeypatch):
    frozen = reference(tmp_path, monkeypatch, [0])
    assert len(frozen['events']) == 1
    assert frozen['bars'][0]['end'] == pytest.approx(2.)


def test_signature_change_inside_bar_is_rejected(tmp_path, monkeypatch):
    with pytest.raises(ValueError, match='hors début de mesure'):
        reference(tmp_path, monkeypatch, [0, 1440], signatures=[(960, 3, 4)])


def test_anticipated_fast_eighth_note_stays_in_its_containing_tick_bar(tmp_path, monkeypatch):
    frozen = reference(tmp_path, monkeypatch, [1150, 1200],
                       signatures=[(0, 5, 8)], tempos=[(0, 370370)])
    assert [e['bar'] for e in frozen['events']] == [0, 1]
    assert frozen['events'][0]['beat'] == pytest.approx(1 + 1150 / 1200 * 5)
    assert frozen['metadata']['bar_ownership_policy'] == 'midi_tick_containing_half_open_v2'
    for e in frozen['events']:
        bar = next(b for b in frozen['bars'] if b['index'] == e['bar'])
        assert 0 <= (e['beat'] - 1) / bar['num'] < 1


def test_half_open_boundary_and_final_bar_have_no_fraction_one():
    bars = [{'index': 8, 'start_tick': 960, 'end_tick': 1920, 'num': 4},
            {'index': 9, 'start_tick': 1920, 'end_tick': 2640, 'num': 3}]
    assert checker.bar_position_at_tick(bars, 1919)[0]['index'] == 8
    assert checker.bar_position_at_tick(bars, 1920) == (bars[1], 1.)
    assert checker.bar_position_at_tick(bars, 2639)[1] < 4
    for tick in (959, 2640):
        with pytest.raises(ValueError, match='hors grille'):
            checker.bar_position_at_tick(bars, tick)


def test_tempo_and_signature_changes_keep_tick_ownership(tmp_path, monkeypatch):
    frozen = reference(tmp_path, monkeypatch, [1900, 1920, 2400],
                       signatures=[(1920, 3, 8)], tempos=[(960, 1000000)])
    assert [e['bar'] for e in frozen['events']] == [0, 1, 1]
    assert frozen['events'][0]['beat'] == pytest.approx(1 + 1900 / 480)
    assert frozen['events'][1]['beat'] == 1
    assert frozen['bars'][-1]['signature'] == '3/8'
    assert frozen['bars'][-1]['end'] == pytest.approx(4.5)


def test_audio_offset_and_first_nonempty_bar_do_not_reinterpret_pickup(tmp_path, monkeypatch):
    frozen = reference(tmp_path, monkeypatch, [0, 1900, 1920], offset=-.25)
    assert frozen['events'][0]['time'] == -.25
    assert [e['bar'] for e in frozen['events']] == [0, 0, 1]
    assert frozen['bars'][0]['start'] == -.25
    later = reference(tmp_path, monkeypatch, [2500])
    assert later['events'][0]['bar'] == later['bars'][0]['index'] == 1
    assert later['bars'][0]['start_tick'] == 1920


def test_explicit_partial_bar_grid_is_preserved_without_inference():
    # MIDI itself does not encode an implicit pickup length. The ownership
    # function can respect a separately declared grid, without inventing one.
    bars = [{'index': 0, 'start_tick': 0, 'end_tick': 120, 'num': 1},
            {'index': 1, 'start_tick': 120, 'end_tick': 2040, 'num': 4}]
    assert checker.bar_position_at_tick(bars, 119)[0]['index'] == 0
    assert checker.bar_position_at_tick(bars, 120) == (bars[1], 1.)


def test_literal_synthetic_MIDI_reencoding_has_perfect_bar_score(tmp_path, monkeypatch):
    import json
    import xml.etree.ElementTree as ET
    frozen = reference(tmp_path, monkeypatch, [1900, 1920, 2160])
    run = tmp_path / 'literal-run'; run.mkdir()
    root = ET.Element('score-partwise'); part = ET.SubElement(root, 'part', id='P1')
    for bar in frozen['bars']:
        measure = ET.SubElement(part, 'measure')
        attrs = ET.SubElement(measure, 'attributes')
        ET.SubElement(attrs, 'divisions').text = '480'
        signature = ET.SubElement(attrs, 'time')
        ET.SubElement(signature, 'beats').text = str(bar['num'])
        ET.SubElement(signature, 'beat-type').text = '4'
        pos = 0
        for event in [e for e in frozen['events'] if e['bar'] == bar['index']]:
            tick = round((event['beat'] - 1) * 480)
            if tick > pos:
                ET.SubElement(ET.SubElement(measure, 'forward'), 'duration').text = str(tick - pos)
            note = ET.SubElement(measure, 'note')
            ET.SubElement(note, 'instrument', id='I36')
            ET.SubElement(note, 'duration').text = '1'
            pos = tick + 1
    ET.ElementTree(root).write(run / 'score.musicxml')
    (run / 'events.json').write_text(json.dumps({'events': [{'time': e['time'], 'class': e['class']} for e in frozen['events']]}))
    (run / 'production.json').write_text(json.dumps({'quality': {'musicxml_audio_offset_seconds': 0.}}))
    report = checker.compare(frozen['events'], frozen['bars'], run, frozen['lo'], frozen['hi'])
    assert report['written_70ms']['micro']['f1'] == 1
    assert report['written_bar_position']['f1'] == 1
