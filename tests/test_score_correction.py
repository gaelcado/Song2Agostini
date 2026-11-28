import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lab/scripts'))
import score_correction as sc  # noqa: E402


def _answers(verified=True, incertain=()):
    return {'passages': {'P01': {'mesures': [{
        'mesure': 1, 'debut_s': 10.0, 'fin_s': 12.0, 'decoupage': 16, 'verifiee': verified, 'incertain': list(incertain),
        'coups': {'GC': [0, 8], 'CC': [4], 'CH': [], 'CY': [], 'TO': []},
        'propose': {'GC': [0, 8], 'CC': [4, 12], 'CH': [], 'CY': [], 'TO': []}}]}}}


def test_scores_profiles_against_verified_bar_and_consensus():
    ev = {'good': [{'time': 10.0, 'class': 'kick'}, {'time': 11.0, 'class': 'kick'}, {'time': 10.5, 'class': 'snare'}],
          'bad': [{'time': 10.0, 'class': 'kick'}, {'time': 10.5, 'class': 'snare'}, {'time': 11.5, 'class': 'snare'}, {'time': 10.25, 'class': 'kick'}]}
    profiles = {'good': {'md': 'good'}, 'bad': {'md': 'bad'}}
    t, bars = sc.score(_answers(), {'P01': 'md'}, profiles, lambda p: ev[p])
    assert bars == 1
    assert t['good']['GC'] == [2, 0, 0] and t['good']['CC'] == [1, 0, 0]
    assert t['bad']['GC'] == [1, 1, 1]                  # one true, one extra (step 2), one missed (step 8)
    assert t['bad']['CC'] == [1, 1, 0]                  # extra snare at step 12
    assert t['CONSENSUS']['CC'] == [1, 1, 0]            # the pre-fill is scored like a profile
    assert 'good' in sc.table(t)


def test_unverified_bars_and_uncertain_lanes_do_not_count():
    ev = [{'time': 10.0, 'class': 'kick'}]
    t, bars = sc.score(_answers(verified=False), {'P01': 'md'}, {'p': {'md': 'x'}}, lambda p: ev)
    assert bars == 0 and not t
    t, bars = sc.score(_answers(incertain=['GC']), {'P01': 'md'}, {'p': {'md': 'x'}}, lambda p: ev)
    assert 'GC' not in t['p'] and bars == 1
