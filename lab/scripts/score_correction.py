"""Score transcription profiles against the drummer's verified bars (step-level, human truth).

Input : one correction answer file (retours/*.json, the page's `answers` object or the full POST body).
Truth : only bars with verifiee=true; lanes flagged 'incertain' are excluded for that bar.
Profile hits come from each profile's events.json mapped to the same step grid as the page
(round((t - bar_start) / bar_length * steps), window [start - half step, end - half step)).
Run it as a verification tool: its output is aggregate-only and may be given to research agents;
the answer file itself stays with the verifier (same rule as the manual references, see docs/separation.md).
"""
import argparse
import json
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
R = ROOT / 'work/research'
LANE = {'kick': 'GC', 'snare': 'CC', 'hi-hat': 'CH', 'cymbals': 'CY', 'toms': 'TO'}
# profile -> {case: events.json directory}; a missing case is simply skipped for that profile
PROFILES = {
    'C00': {**{c: R / 'quality-20261024-11h/runs/T00' / c for c in ('md', 'ps', 'heathens', 'crazy')},
            **{c: R / 'quality-20261024-11h/native-new-gmd-diverse/C00' / c for c in ('newtest_04', 'newtest_05')}},
    'C10': {'md': R / 'overnight-20261023/runs/C10/md', **{c: R / 'quality-20261024-11h/runs/C10_existing_stock' / c for c in ('ps', 'heathens', 'crazy')}},
    'M02': {c: R / 'quality-20261024-11h/runs/M02_C00_drums_YourMT3_stock' / c for c in ('md', 'ps', 'heathens', 'crazy', 'newtest_04', 'newtest_05')},
    'F1': {c: R / 'fidelity-20261107/outputs/F1' / c for c in ('md', 'ps', 'heathens', 'crazy', 'newtest_04', 'newtest_05')},
    'SYN': {c: R / 'creative-20261121/outputs/SYN' / c for c in ('md', 'ps', 'heathens', 'crazy', 'newtest_04', 'newtest_05')},
    'TOM': {c: R / 'zoomout-20261121/outputs/TOM' / c for c in ('md', 'ps', 'heathens', 'crazy', 'newtest_04', 'newtest_05')},
    'ACT': {c: R / 'creative-20261121/outputs/ACT' / c for c in ('md', 'ps', 'heathens', 'crazy', 'newtest_04', 'newtest_05')},
    'DT01': {c: R / 'new-models-20261121/outputs/DT01' / c for c in ('md', 'ps', 'heathens', 'crazy', 'newtest_04', 'newtest_05')},
    'ST01': {c: R / 'new-models-20261121/outputs/ST01' / c for c in ('md', 'ps', 'heathens', 'crazy', 'newtest_04', 'newtest_05')},
}


def steps_of(events, start, end, mode):
    """{lane: set(steps)} for events inside the bar window, same rule as the page."""
    dt = (end - start) / mode
    out = defaultdict(set)
    for e in events:
        lane = LANE.get(e.get('class'))
        t = e['time']
        if lane and start - 0.5 * dt <= t < end - 0.5 * dt:
            out[lane].add(max(0, round((t - start) / (end - start) * mode)))
    return out


def load_events(path):
    return json.loads((Path(path) / 'events.json').read_text())['events']


def score(answers, cases, profiles=PROFILES, events_loader=load_events):
    """Return {profile: {lane: [tp, fp, fn]}} (+ 'CONSENSUS' = the page's pre-fill) over verified bars."""
    answers = answers.get('answers', answers)
    tallies = defaultdict(lambda: defaultdict(lambda: [0, 0, 0]))
    bars = 0
    cache = {}
    for pid, block in answers['passages'].items():
        case = cases[pid]
        for bar in block['mesures']:
            if not bar['verifiee']:
                continue
            bars += 1
            mode = bar['decoupage']
            lanes = [l for l in bar['coups'] if l not in set(bar.get('incertain', []))]
            truth = {l: set(bar['coups'][l]) for l in lanes}
            sets = {'CONSENSUS': {l: set(bar['propose'][l]) for l in lanes}}
            for name, by_case in profiles.items():
                if case not in by_case:
                    continue
                key = (name, case)
                if key not in cache:
                    cache[key] = events_loader(by_case[case])
                got = steps_of(cache[key], bar['debut_s'], bar['fin_s'], mode)
                sets[name] = {l: got.get(l, set()) for l in lanes}
            for name, per_lane in sets.items():
                for l in lanes:
                    tp = len(truth[l] & per_lane[l])
                    t = tallies[name][l]
                    t[0] += tp
                    t[1] += len(per_lane[l]) - tp
                    t[2] += len(truth[l]) - tp
    return tallies, bars


def table(tallies):
    def prf(tp, fp, fn):
        p = tp / (tp + fp) if tp + fp else float('nan')
        r = tp / (tp + fn) if tp + fn else float('nan')
        f = 2 * p * r / (p + r) if p + r and p == p and r == r else float('nan')
        return p, r, f
    lines = ['| Profil | Voie | Précision | Rappel | F1 | Vrais | En trop | Manqués |', '|---|---|---:|---:|---:|---:|---:|---:|']
    for name in sorted(tallies, key=lambda n: (n != 'CONSENSUS', n)):
        tot = [0, 0, 0]
        for lane in ('GC', 'CC', 'CH', 'CY', 'TO', 'TOTAL'):
            t = tot if lane == 'TOTAL' else tallies[name].get(lane)
            if t is None:
                continue
            if lane != 'TOTAL':
                tot = [a + b for a, b in zip(tot, t)]
            p, r, f = prf(*t)
            lines.append(f'| {name} | {lane} | {p*100:.1f} % | {r*100:.1f} % | {f*100:.1f} % | {t[0]} | {t[1]} | {t[2]} |')
    return '\n'.join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('answers', nargs='+', help='retours/*.json (the latest file wins per drummer if several)')
    ap.add_argument('--private', default=str(ROOT / 'work/verification/correction-batteur-20261121/PRIVE-candidats.json'))
    ap.add_argument('--out', default=None, help='write a markdown report here')
    a = ap.parse_args()
    cases = {pid: v['case'] for pid, v in json.loads(Path(a.private).read_text()).items()}
    latest = json.loads(Path(sorted(a.answers)[-1]).read_text())
    tallies, bars = score(latest, cases)
    md = f'# Scores contre la vérité du batteur\n\nMesures vérifiées : {bars}. Résolution : pas de {1}/16 de mesure (ou 1/12). Cases « incertain » exclues.\n\n' + table(tallies) + '\n'
    print(md)
    if a.out:
        Path(a.out).write_text(md)


if __name__ == '__main__':
    main()
