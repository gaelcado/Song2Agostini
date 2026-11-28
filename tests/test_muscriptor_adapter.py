"""Synthetic contract checks; no recording or musical reference is loaded."""
import importlib.util
from pathlib import Path
from types import SimpleNamespace


spec = importlib.util.spec_from_file_location(
    'muscriptor_research_worker',
    Path(__file__).parents[1] / 'lab/scripts/muscriptor_research_worker.py',
)
worker = importlib.util.module_from_spec(spec)
spec.loader.exec_module(worker)


def note(pitch, start=0.123, end=0.173, velocity=100):
    return SimpleNamespace(pitch=pitch, start=start, end=end, velocity=velocity)


def test_drum_adapter_preserves_absolute_timing_and_five_classes():
    midi = SimpleNamespace(instruments=[
        SimpleNamespace(is_drum=False, notes=[note(36)]),
        SimpleNamespace(is_drum=True, notes=[note(pitch) for pitch in (35, 37, 46, 43, 51)]),
    ])
    events, excluded = worker.drum_events(midi, 1.0)
    assert excluded == {}
    assert len(events) == 5
    assert {event['class'] for event in events} == {'kick', 'snare', 'hi-hat', 'toms', 'cymbals'}
    assert all(event['time'] == 0.123 for event in events)
    assert next(event for event in events if event['source_pitch'] == 37)['pitch'] == 38


def test_drum_adapter_reports_exclusions_and_preserves_duplicate_hits():
    midi = SimpleNamespace(instruments=[SimpleNamespace(is_drum=True, notes=[
        note(36), note(36), note(54), note(38, start=1.0), note(42, start=float('nan')),
    ])])
    events, excluded = worker.drum_events(midi, 1.0)
    assert len(events) == 2
    assert events[0] == events[1]
    assert excluded == {'unmapped_gm_54': 1, 'outside_audio': 2}
