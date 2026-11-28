"""Oracle fixtures for the research verifier; no transcription engine involved."""
import importlib.util
import json
from pathlib import Path

import pytest


def load_script(name):
    spec = importlib.util.spec_from_file_location(name, Path(__file__).parents[1] / 'lab/scripts' / (name + '.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


checker = load_script('score_check')

# Two measures at 120 BPM: kick at 0 and 2 seconds. Instrument IDs are opaque
# MusicXML identifiers; the MIDI mapping is authoritative (1-based percussion).
SCORE = '''<score-partwise version="4.0">
<part-list><score-part id="P1"><midi-instrument id="opaque-kick"><midi-unpitched>37</midi-unpitched></midi-instrument></score-part></part-list>
<part id="P1">
<measure number="1"><attributes><divisions>4</divisions><time><beats>4</beats><beat-type>4</beat-type></time></attributes>
<direction><sound tempo="120"/></direction>
<note><instrument id="opaque-kick"/><duration>4</duration></note><note><rest/><duration>12</duration></note></measure>
<measure number="2"><note><instrument id="opaque-kick"/><duration>4</duration></note><note><rest/><duration>12</duration></note></measure>
</part></score-partwise>'''


def fixture(tmp_path, xml=SCORE, raw=None):
    (tmp_path / 'score.musicxml').write_text(xml)
    (tmp_path / 'events.json').write_text(json.dumps({'events': raw if raw is not None else [
        {'time': 0., 'class': 'kick'}, {'time': 2., 'class': 'kick'}]}))
    (tmp_path / 'production.json').write_text(json.dumps({'quality': {'musicxml_audio_offset_seconds': 0.}}))
    return tmp_path


REF = [{'time': 0., 'class': 'kick', 'bar': 0, 'beat': 1.},
       {'time': 2., 'class': 'kick', 'bar': 1, 'beat': 1.}]
BARS = [{'index': 0, 'start': 0., 'end': 2., 'num': 4},
        {'index': 1, 'start': 2., 'end': 4., 'num': 4}]


def test_perfect_score_and_opaque_midi_instrument_mapping(tmp_path):
    run = fixture(tmp_path)
    report = checker.compare(REF, BARS, run, 0., 4.)
    for key in ['detection_50ms', 'detection_25ms', 'written_70ms']:
        assert report[key]['micro']['f1'] == 1.
    assert report['written_bar_position']['f1'] == 1.
    assert report['bars_identical']['4'] == {'ok': 2, 'total': 2, 'rate': 1.}


def test_simplified_reference_keeps_recall_but_no_precision_or_f1(tmp_path):
    run = fixture(tmp_path)
    report = checker.compare(REF[:1], BARS, run, 0., 4., absence_evaluable=False)
    for key in ['detection_50ms', 'detection_25ms', 'written_70ms', 'written_bar_position']:
        metric = report[key].get('micro', report[key])
        assert metric['tp'] == 1 and metric['recall'] == 1.
        assert metric['unscored_additional'] == 1
        assert metric['fp'] is None and metric['precision'] is None and metric['f1'] is None


def test_excluded_interval_is_exact_half_open_and_symmetric(tmp_path):
    events = [{'time': t, 'class': 'kick'} for t in [1.98, 2., 3.98, 4.]]
    ref = [dict(e, bar=int(e['time'] // 2), beat=1) for e in events]
    bars = BARS + [{'index': 2, 'start': 4., 'end': 6., 'num': 4}]
    report = checker.compare(ref, bars, fixture(tmp_path, raw=events), 0., 5., excluded=[(2., 4.)])
    assert report['detection_50ms']['micro']['tp'] == 2
    assert report['reference_hits'] == 2
    assert report['barlines_100ms']['fn'] == 1


def test_duplicate_is_not_matched_twice_and_unknown_instrument_fails():
    ref = [{'time': 1., 'class': 'kick'}]
    report = checker.class_scores(ref, ref * 2, .05)['micro']
    assert (report['tp'], report['fp'], report['fn']) == (1, 1, 0)
    with pytest.raises(ValueError):
        checker.class_scores(ref, [{'time': 1., 'class': 'unknown'}], .05)
    with pytest.raises(ValueError):
        checker.class_scores(ref, [{'time': float('nan'), 'class': 'kick'}], .05)


def test_partial_exclusion_retains_bar_unit_for_later_covered_notes(tmp_path):
    bars=[{'index':1,'start':1.98,'end':3.98,'num':4}]
    ref=[{'time':2.,'class':'kick','bar':1,'beat':1.04}]
    report=checker.compare(ref,bars,fixture(tmp_path),0.,4.,excluded=[(0.,2.)])
    assert report['detection_50ms']['micro']['tp']==1
    assert report['written_bar_position']['tp']==1
    assert report['barlines_100ms']['f1'] is None


def test_no_reference_is_na_even_with_predictions():
    assert checker.class_scores([], [{'time': 1., 'class': 'kick'}], .05)['micro']['f1'] is None


def test_aggregate_never_drops_failures_or_converts_na_to_zero():
    table = load_script('loop_table')
    row = dict(status='ok', selection_eligible=True, bars_identical={'4': {'ok': 1, 'total': 1}},
               **{m: 1. for m in table.METRICS})
    assert table.aggregate({'a': row}, ['a'])['detection_f1'] == 1.
    for other in [{'status': 'failed'}, dict(row, detection_f1=None)]:
        assert table.aggregate({'a': row, 'b': other}, ['a', 'b'])['detection_f1'] is None
    assert not table.aggregate({'a': row}, ['a', 'missing'])['selection_eligible']
    assert not table.aggregate({'a': dict(row, selection_eligible=False)}, ['a'])['selection_eligible']


def test_campaign_aggregate_requires_all_cases_and_evaluable_metric():
    table = load_script('campaign_table')
    good = {'status': 'ok', 'metric': {'value': .8}}
    assert table.summarize({'a': good}, ['a'], ['metric', 'value'])['mean'] == .8
    for bad in [{}, {'status': 'failed'}, {'status': 'ok', 'metric': {'value': None}},
                {'status': 'ok', 'metric': {'value': float('nan')}}]:
        result = table.summarize({'a': good, 'b': bad}, ['a', 'b'], ['metric', 'value'])
        assert result['mean'] is None and result['missing_or_not_evaluable'] == ['b']
        assert result['selection_eligible'] is False


def test_campaign_records_all_evaluator_sources_and_checks_scored_paths(tmp_path):
    campaign = load_script('campaign_verify')
    campaign.midi_check = load_script('midi_check')
    hashes = campaign.source_hashes()
    assert set(hashes) == {'campaign_verify', 'score_check', 'midi_check',
                           'alignment_search', 'event_evaluation', 'final_verification', 'midi_metadata'}
    assert all(len(value) == 64 for value in hashes.values())
    artifacts = {key: str(tmp_path / name) for key, name in {
        'musicxml': 'score.musicxml', 'raw_midi': 'raw.mid', 'midi': 'quantized.mid', 'pdf': 'score.pdf'}.items()}
    campaign.validate_scored_paths(tmp_path, {'artifacts': artifacts})
    with pytest.raises(ValueError, match='différent'):
        campaign.validate_scored_paths(tmp_path, {'artifacts': dict(artifacts, musicxml=str(tmp_path / 'other.xml'))})


def test_campaign_guard_deadline_and_disk_floor():
    guard = load_script('campaign_guard')
    state = {'deadline_epoch': 100, 'minimum_free_bytes': 200}
    assert guard.allowed_seconds(state, 90, 201, 30) == 10
    for now, free in [(100, 201), (90, 199)]:
        with pytest.raises(ValueError):
            guard.allowed_seconds(state, now, free, 30)


def test_wrong_written_beat_detected_despite_perfect_raw_events(tmp_path):
    shifted = SCORE.replace('<instrument id="opaque-kick"/><duration>4</duration>',
                            '<rest/><duration>4</duration></note><note><instrument id="opaque-kick"/><duration>4</duration>').replace('<duration>12</duration>', '<duration>8</duration>')
    report = checker.compare(REF, BARS, fixture(tmp_path, shifted), 0., 4.)
    assert report['detection_50ms']['micro']['f1'] == 1.
    assert report['written_bar_position']['f1'] == 0.
    assert report['written_70ms']['micro']['f1'] == 0.


def test_wrong_instrument_in_written_score_is_not_hidden(tmp_path):
    xml = SCORE.replace('<midi-unpitched>37', '<midi-unpitched>39')
    report = checker.compare(REF, BARS, fixture(tmp_path, xml), 0., 4.)
    assert report['detection_50ms']['micro']['f1'] == 1.
    assert report['written_bar_position']['tp'] == 0
    assert report['written_bar_position']['fp'] == 2
    assert report['written_bar_position']['fn'] == 2


def test_repeats_expand_notes_and_time(tmp_path):
    xml = SCORE.replace('<measure number="1">', '<measure number="1"><barline><repeat direction="forward"/></barline>')
    xml = xml.replace('</part>', '<measure number="3"><note><rest/><duration>16</duration></note><barline><repeat direction="backward" times="3"/></barline></measure></part>')
    measures, notes = checker.read_musicxml(fixture(tmp_path, xml) / 'score.musicxml', .25)
    assert len(measures) == 9
    assert [n['time'] for n in notes] == [.25, 2.25, 6.25, 8.25, 12.25, 14.25]
    assert measures[-1]['end'] == 18.25


def test_compound_meter_and_direction_offset(tmp_path):
    xml = SCORE.replace('<beats>4</beats><beat-type>4</beat-type>', '<beats>6</beats><beat-type>8</beat-type>')
    xml = xml.replace('<duration>12</duration>', '<duration>8</duration>')
    xml = xml.replace('<direction><sound tempo="120"/></direction>', '<direction><sound tempo="120"/></direction><direction><offset>4</offset><sound tempo="60"/></direction>')
    measures, notes = checker.read_musicxml(fixture(tmp_path, xml) / 'score.musicxml', 0.)
    assert measures[0]['signature'] == '6/8'
    assert measures[0]['end'] == 2.5
    assert notes[1]['time'] == 2.5 and measures[-1]['end'] == 5.5


@pytest.mark.parametrize('tag', ['tie', 'grace', 'ending'])
def test_unsupported_notation_rejected_instead_of_silently_scored(tmp_path, tag):
    xml = SCORE.replace('<note>', '<note><' + tag + '/>', 1)
    with pytest.raises(ValueError):
        checker.read_musicxml(fixture(tmp_path, xml) / 'score.musicxml', 0.)


def test_text_reference_does_not_silently_turn_six_eight_into_six_four(tmp_path):
    path = tmp_path / 'reference.txt'; path.write_text('6/8 x bd=1\n')
    with pytest.raises(ValueError):
        checker.parse_reference(path)
