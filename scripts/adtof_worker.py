import json
import os
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import adtof_frame_rnn as adtof  # noqa: E402

audio, cache, out, piece, thresholds, synthetic, weights = sys.argv[1:]
out = Path(out); cache = Path(cache); weights = Path(weights)
if not weights.is_file():
    raise RuntimeError('Poids ADTOF absents : refus du modèle aléatoire')
if cache.exists():
    activations = np.load(cache, allow_pickle=False)
else:
    activations = adtof.activations(audio, weights)
    with cache.with_suffix('.tmp').open('wb') as f:
        np.save(f, activations)
    cache.with_suffix('.tmp').replace(cache)
thresholds = json.loads(thresholds) or adtof.THRESHOLDS
peaks = adtof.onsets(activations, thresholds)
adtof.to_midi(peaks, out / 'raw.mid')
events = sorted([{'time': float(t), 'class': adtof.NAMES[p], 'pitch': p} for p, times in peaks.items() for t in times],
                key=lambda e: e['time'])
(out / 'events.json').write_text(json.dumps({'schema_version': 1, 'kind': 'prediction', 'piece_id': piece,
                                             'synthetic': synthetic == 'True', 'events': events}, indent=2))
print('CPU, activations', activations.shape, 'events', len(events), 'cache', str(cache))
