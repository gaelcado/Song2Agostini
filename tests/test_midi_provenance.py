"""Imported helper changes must invalidate evaluator provenance."""
import importlib.util
from pathlib import Path
import types
import sys


SCRIPTS = Path(__file__).parents[1] / 'lab/scripts'
sys.path.insert(0, str(SCRIPTS))


def load(name):
    spec = importlib.util.spec_from_file_location('private_' + name, SCRIPTS / (name + '.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_campaign_hash_changes_when_only_reader_helper_changes(tmp_path, monkeypatch):
    campaign = load('campaign_verify')
    checker = tmp_path / 'checker.py'; checker.write_text('unchanged checker')
    helper = tmp_path / 'helper.py'; helper.write_text('first helper')
    monkeypatch.setattr(campaign, 'midi_check', types.SimpleNamespace(
        __file__=str(checker), metadata_reader=types.SimpleNamespace(__file__=str(helper))))
    before = campaign.source_hashes()
    helper.write_text('changed helper')
    after = campaign.source_hashes()
    assert before['midi_check'] == after['midi_check']
    assert before['midi_metadata'] != after['midi_metadata']


def test_loop_hash_changes_when_only_reader_helper_changes(tmp_path, monkeypatch):
    loop = load('loop_bench')
    paths = ('lab/scripts/loop_bench.py', 'lab/scripts/midi_check.py',
             'lab/scripts/midi_metadata.py', 'lab/scripts/score_check.py',
             'lab/scripts/alignment_search.py', 'src/drum_lab/evaluation.py',
             'src/drum_lab/final_verification.py')
    for relative in paths:
        path = tmp_path / relative; path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(relative)
    monkeypatch.setattr(loop, 'REPO', tmp_path)
    before = loop.source_hashes()
    (tmp_path / 'lab/scripts/midi_metadata.py').write_text('changed helper')
    after = loop.source_hashes()
    assert before['lab/scripts/midi_check.py'] == after['lab/scripts/midi_check.py']
    assert before['lab/scripts/midi_metadata.py'] != after['lab/scripts/midi_metadata.py']


def aggregate_fixture():
    return {key: {} for key in ('detection_50ms', 'detection_25ms', 'written_70ms',
            'written_bar_position', 'barlines_100ms', 'bars_identical')} | {
            'reference_status': 'provisional_fixture', 'selection_eligible': False}


def test_public_projection_preserves_declared_labels_without_private_reference_data():
    campaign = load('campaign_verify')
    report = aggregate_fixture()
    labels = {'reference_protocol_version': 'midi-bars-v2-canonical-metadata-v1',
              'metric_protocol_version': 'midi-bars-v2-canonical-metadata-v1',
              'metadata_reader_policy': 'canonical_metadata_v1',
              'bar_ownership_policy': 'midi_tick_containing_half_open_v2',
              'metadata_normalization_applied_uniformly': True}
    report.update(labels, reference='/private/reference.mid',
                  alignment={'private_fixture': 'must_not_be_public'},
                  events=[{'private_fixture': 'must_not_be_public'}],
                  bars=[{'private_fixture': 'must_not_be_public'}])
    result = campaign.public_projection(report)
    assert result == aggregate_fixture() | labels


def test_public_projection_does_not_invent_midi_protocol_for_manual_reference():
    campaign = load('campaign_verify')
    report = aggregate_fixture() | {'reference': '/private/manual.txt', 'alignment': {}}
    result = campaign.public_projection(report)
    assert result == aggregate_fixture()
    assert not any(key in result for key in campaign.PUBLIC_PROTOCOL_FIELDS)
