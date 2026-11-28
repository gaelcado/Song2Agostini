"""Audio-only existing ADTOF detector on original mix or a declared separated source."""
import argparse
import json
import time
from pathlib import Path
from drum_lab.adapters import adtof
from drum_lab.files import digest,write
from drum_lab.pipeline import drum_only_events


def main():
    p=argparse.ArgumentParser();p.add_argument('--audio',required=True);p.add_argument('--source')
    p.add_argument('--out',required=True);p.add_argument('--piece',default='piece_01')
    p.add_argument('--thresholds',default='[0.22,0.24,0.32,0.22,0.30]')
    a=p.parse_args();started=time.monotonic();out=Path(a.out);out.mkdir(parents=True,exist_ok=False)
    source=a.source or a.audio;thresholds=json.loads(a.thresholds)
    prediction=drum_only_events(adtof(Path(source),out,a.piece,thresholds,False))
    record=dict(status='completed',engine='adtof',audio_sha256=digest(a.audio),
                detector_audio_sha256=digest(source),source=str(Path(source).resolve()),
                thresholds=thresholds,events=len(prediction['events']),seconds=time.monotonic()-started,
                worker_sha256=digest(__file__),reference_used=False)
    write(out/'inference.json',record);print(json.dumps(record))


if __name__=='__main__':main()
