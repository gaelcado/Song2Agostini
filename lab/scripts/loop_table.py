"""Tableau agrégé des variantes (feedback public : uniquement des moyennes et comptes).

python lab/scripts/loop_table.py [VARIANTE...]
"""
import json
import sys
from pathlib import Path

import math
from statistics import mean

ROOT = Path(__file__).resolve().parents[2] / 'work/research/loop-20261017/results'
GROUPS = {'réels': ['ps', 'md', 'crazy', 'heathens'], 'gmd': [f'tech_{i:02d}' for i in range(1, 10)], 'oga': ['bench_02', 'bench_08']}
METRICS = ('detection_f1', 'written_f1', 'bar_position_f1', 'barlines_f1')


def exact_rate(r):
    ok = sum(v['ok'] for v in r['bars_identical'].values())
    total = sum(v['total'] for v in r['bars_identical'].values())
    return ok / total if total else None


def aggregate(data, cases):
    """Fixed cohort: failed/missing cases and N/A never disappear into a mean."""
    rows = [data[c] for c in cases if data.get(c, {}).get('status') == 'ok']
    complete = len(rows) == len(cases) and bool(cases)
    values = {}
    for metric in (*METRICS, 'exact_rate'):
        items = [exact_rate(r) if metric == 'exact_rate' else r.get(metric) for r in rows]
        values[metric] = mean(items) if complete and all(
            isinstance(v, (int, float)) and math.isfinite(v) for v in items) else None
    return dict(values, completed=len(rows), expected=len(cases),
                selection_eligible=complete and all(v is not None for v in values.values())
                and all(r.get('selection_eligible') is True for r in rows))


def main():
    names = sys.argv[1:] or sorted(p.stem for p in ROOT.glob('*.json'))
    print(f"{'variante':22s} {'groupe':6s} " + ' '.join(f'{m[:12]:>12s}' for m in METRICS) + f" {'mesures=':>9s}  n")
    for name in names:
        data = json.loads((ROOT / f'{name}.json').read_text())
        for group, cases in GROUPS.items():
            row = aggregate(data, cases)
            fmt = lambda v: 'N/A' if v is None else f'{v:.3f}'
            print(f'{name:22s} {group:6s} ' + ' '.join(f'{fmt(row[m]):>12s}' for m in METRICS)
                  + f" {fmt(row['exact_rate']):>9s} {row['completed']}/{row['expected']}"
                  + (' admissible' if row['selection_eligible'] else ' exploratoire/non admissible'))


if __name__ == '__main__':
    main()
