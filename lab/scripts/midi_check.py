"""Vérification d'un run contre une référence MIDI (corpus GMD tech_* / OGA bench_*).

Le MIDI fournit coups, tempo et signature ; les premiers temps viennent de sa
grille. Le décalage audio↔MIDI est estimé sur l'audio seul (enveloppes de
bandes), jamais sur les prédictions. Usage :
  python lab/scripts/midi_check.py MIDI AUDIO RUN [--offset auto|0] [--out f.json]
"""
import argparse
from bisect import bisect_right
from fractions import Fraction
import json
import sys
from pathlib import Path

import numpy as np
import pretty_midi

sys.path.insert(0, str(Path(__file__).resolve().parent))
import midi_metadata as metadata_reader
from score_check import CLASSES, Scorer, band_envelopes, compare, summary  # noqa: E402

# GM + extensions Roland du Groove MIDI Dataset (mapping documenté par Magenta).
MIDI_CLASS = {35: 'kick', 36: 'kick', 37: 'snare', 38: 'snare', 40: 'snare',
              22: 'hi-hat', 26: 'hi-hat', 42: 'hi-hat', 44: 'hi-hat', 46: 'hi-hat',
              41: 'toms', 43: 'toms', 45: 'toms', 47: 'toms', 48: 'toms', 50: 'toms', 58: 'toms',
              49: 'cymbals', 51: 'cymbals', 52: 'cymbals', 53: 'cymbals', 55: 'cymbals', 57: 'cymbals', 59: 'cymbals'}


def midi_reference(path):
    midi = metadata_reader.read_midi(path)
    events = sorted((n.start, MIDI_CLASS[n.pitch]) for i in midi.instruments if i.is_drum for n in i.notes if n.pitch in MIDI_CLASS)
    downbeats = list(midi.get_downbeats())
    beats = list(midi.get_beats())
    sig = midi.time_signature_changes[0] if midi.time_signature_changes else None
    return midi, [(t, c) for t, c in events if c], downbeats, beats, sig


def estimate_offset(events, scorer, span=2.0):
    best = (-1, 0.)
    times = np.asarray([t for t, c in events if c in ('kick', 'snare')])
    classes = [c for t, c in events if c in ('kick', 'snare')]
    for off in np.arange(-span, span + 1e-9, .005):
        v = sum(float(np.sum(scorer.value(c, times[np.array(classes) == c] + off))) for c in ('kick', 'snare'))
        if v > best[0]:
            best = (v, float(off))
    return best[1]


def midi_bars(midi, last_onset):
    """Complete bars in MIDI ticks, including the last partially sounding bar.

    Beat positions must not be interpolated in seconds: tempo can change inside
    a bar. ``num`` counts denominator notes, including in compound signatures.
    A signature change inside a bar is rejected rather than silently inventing
    an unsupported pickup/partial measure.
    """
    signatures = sorted(midi.time_signature_changes, key=lambda s: s.time)
    changes = {0: (4, 4)}
    for sig in signatures:
        changes[int(midi.time_to_tick(sig.time))] = (sig.numerator, sig.denominator)
    changes = sorted(changes.items())
    last_tick = int(midi.time_to_tick(last_onset))
    bars = []
    for position, (start, (num, denominator)) in enumerate(changes):
        if start > last_tick:
            break
        length = Fraction(midi.resolution * 4 * num, denominator)
        if length <= 0 or length.denominator != 1:
            raise ValueError('Signature MIDI incompatible avec la résolution')
        length = int(length)
        stop = changes[position + 1][0] if position + 1 < len(changes) else last_tick + 1
        while start <= last_tick and start < stop:
            end = start + length
            if end > stop and position + 1 < len(changes):
                raise ValueError('Changement de signature MIDI hors début de mesure')
            bars.append({'index': len(bars), 'start': float(midi.tick_to_time(start)),
                         'end': float(midi.tick_to_time(end)), 'num': num,
                         'start_tick': start, 'end_tick': end,
                         'signature': f'{num}/{denominator}'})
            start = end
    return bars



BAR_OWNERSHIP_POLICY = 'midi_tick_containing_half_open_v2'


def bar_position_at_tick(bars, tick):
    """Return the containing MIDI bar and denominator-note position.

    Integer MIDI tick ownership uses [start_tick, end_tick). No anticipation
    window, clamping, pickup inference, or intended-beat reinterpretation.
    """
    k = bisect_right([b['start_tick'] for b in bars], tick) - 1
    if k < 0 or not bars[k]['start_tick'] <= tick < bars[k]['end_tick']:
        raise ValueError('Coup MIDI hors grille de mesures demi-ouverte')
    bar = bars[k]
    fraction = (tick - bar['start_tick']) / (bar['end_tick'] - bar['start_tick'])
    if not 0 <= fraction < 1:
        raise ValueError('Fraction MIDI hors [0,1)')
    return bar, 1 + fraction * bar['num']


def prepare_reference(midi_path, audio, offset='auto'):
    midi, events, downbeats, beats, sig = midi_reference(midi_path)
    if not events:
        raise ValueError('Référence MIDI sans coups/grille évaluables')
    times, env = band_envelopes(audio)
    scorer = Scorer(times, env)
    off = estimate_offset(events, scorer) if offset == 'auto' else float(offset)
    events = [(t + off, c) for t, c in events]
    beats = np.asarray(beats) + off
    first = min(t for t, _ in events)
    last = max(t for t, _ in events)
    bars = []
    for bar in midi_bars(midi, last - off):
        bar = dict(bar, start=bar['start'] + off, end=bar['end'] + off)
        if bar['end'] <= first - .05 or bar['start'] > last + .05:
            continue
        bars.append(bar)
    lo, hi = bars[0]['start'] - .3, bars[-1]['end']
    ref = []
    for t, c in events:
        if not lo <= t < hi:
            continue
        tick = midi.time_to_tick(t - off)
        b, position = bar_position_at_tick(bars, tick)
        ref.append({'time': t, 'class': c, 'bar': b['index'], 'beat': position})
    metadata = {'reference': str(midi_path), 'reference_bars': len(bars),
                'bar_ownership_policy': BAR_OWNERSHIP_POLICY,
                'metric_protocol_version': 'midi-bars-v2-canonical-metadata-v1',
                'reference_protocol_version': 'midi-bars-v2-canonical-metadata-v1',
                'metadata_reader_policy': 'canonical_metadata_v1',
                'metadata_normalization_applied_uniformly': True,
                   'reference_status': 'midi_pair_requires_provenance_check', 'selection_eligible': False,
                   'alignment': {'offset_seconds': off, 'kick_snare_band_support': float(np.mean(
                       [scorer.value(e['class'], e['time']) > .35 for e in ref if e['class'] in ('kick', 'snare')] or [0])),
                       'start_seconds': bars[0]['start'], 'median_beat_seconds': float(np.median(np.diff(beats)))
                       if len(beats) > 1 else (bars[0]['end'] - bars[0]['start']) / bars[0]['num']},
                   'reference_signature': f'{sig.numerator}/{sig.denominator}' if sig else None}
    return dict(events=ref, bars=bars, lo=lo, hi=hi, excluded=[], absence_evaluable=True, metadata=metadata)


def evaluate(midi_path, audio, run, offset='auto'):
    frozen = prepare_reference(midi_path, audio, offset)
    report = compare(frozen['events'], frozen['bars'], run, frozen['lo'], frozen['hi'])
    report.update(frozen['metadata'])
    return report


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('midi'); ap.add_argument('audio'); ap.add_argument('run')
    ap.add_argument('--offset', default='auto'); ap.add_argument('--out')
    a = ap.parse_args()
    rep = evaluate(a.midi, a.audio, a.run, a.offset)
    print(summary(rep))
    if a.out:
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        Path(a.out).write_text(json.dumps(rep, indent=1))
