"""Synthetic cost-accounting contracts; no musical or verification input."""
import importlib.util
import json
from pathlib import Path

import pytest


spec = importlib.util.spec_from_file_location(
    'collect_candidate_costs', Path(__file__).parents[1]/'lab/scripts/collect_candidate_costs.py')
costs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(costs)


def save(path, record):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(record))


def test_render_only_time_is_not_an_end_to_end_benchmark(tmp_path):
    root = tmp_path/'work/research/campaign'
    run = root/'runs/C06/md'
    detector = root/'detections/C06/md'
    save(detector/'inference.json', dict(status='completed', engine='adtof', seconds=10.0,
                                       audio_sha256='audio', detector_audio_sha256='audio'))
    save(detector/'cache.json', dict(key='a-cache-identity'))
    save(run/'production.json', dict(status='completed', duration_seconds=2.0,
                                    detector_provenance=dict(directory=str(detector))))
    save(run/'grid.json', dict(duration_seconds=217.0, inference_seconds=5.0))
    row = costs.collect(tmp_path, root)['rows'][0]
    assert row['seconds']['detection_origin'] == 10
    assert row['seconds']['production_observed'] == 2
    assert row['seconds']['end_to_end_observed'] is None
    assert row['seconds']['grid_model_origin'] == 5
    assert row['cache_temperature'] == 'indeterminate'


def test_upstream_source_url_is_never_followed_as_a_local_path(tmp_path):
    root = tmp_path/'work/research/campaign'
    save(root/'detections/C09/tech_01/inference.json',
         dict(status='failed', engine='muscriptor', seconds=33.0,
              source='https://example.test/upstream', audio_sha256='audio'))
    row = costs.collect(tmp_path, root)['rows'][0]
    assert row['separation'] == []


def test_copied_separation_cost_is_not_charged_to_a_cached_run(tmp_path):
    root = tmp_path/'work/research/campaign'
    run = root/'runs/C00/md'
    save(run/'production.json', dict(status='completed', duration_seconds=6.0))
    save(run/'separation/separation.json', dict(duration_seconds=135.0, device='cpu'))
    save(run/'separation/cache.json', dict(key='separation-cache'))
    row = costs.collect(tmp_path, root)['rows'][0]
    assert row['seconds']['end_to_end_observed'] == 6
    assert row['seconds']['separation_origin'] == 135
    assert row['separation'][0]['current_run_charged_seconds'] is None
    assert row['separation'][0]['cache']['status'] == 'indeterminate'
    assert row['peak_rss_bytes'] is None
    assert row['peak_allocated_gpu_bytes'] is None


def test_cache_temperature_requires_explicit_evidence():
    assert costs.cache_state(dict(key='exists'))['status'] == 'indeterminate'
    assert costs.cache_state(dict(cache_hit=False))['status'] == 'cold'
    assert costs.cache_state(dict(cache_hit=True))['status'] == 'hot'


def test_reader_rejects_verification_and_event_files(tmp_path):
    reader = costs.Metadata(tmp_path, tmp_path/'work/research/campaign')
    with pytest.raises(ValueError, match='audio-engine'):
        reader.load(tmp_path/'work/verification/production.json')
    with pytest.raises(ValueError, match='filename'):
        reader.load(tmp_path/'work/research/campaign/events.json')


def test_failed_inference_cost_is_retained_without_a_full_total(tmp_path):
    root = tmp_path/'work/research/campaign'
    save(root/'detections/C09/tech_01/inference.json',
         dict(status='failed', engine='muscriptor', seconds=33.0, device='cuda'))
    row = costs.collect(tmp_path, root)['rows'][0]
    assert row['status'] == 'failed'
    assert row['seconds']['detection_origin'] == 33
    assert row['seconds']['end_to_end_observed'] is None


def test_archived_metadata_replays_after_live_metadata_changes(tmp_path):
    root = tmp_path/'work/research/campaign'
    path = root/'detections/C09/tech_01/inference.json'
    save(path, dict(status='failed', engine='muscriptor', seconds=33.0, device='cuda'))
    original = costs.collect(tmp_path, root)
    save(path, dict(status='completed', engine='muscriptor', seconds=999.0, device='cuda'))
    replay = costs.collect(tmp_path, root, snapshot=original['metadata_snapshot'])
    assert replay['rows'] == original['rows']
    assert replay['metadata_sha256'] == original['metadata_sha256']
