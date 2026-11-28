"""Audio-only ADTOF on five separated stems, retaining each stem's own class."""
import argparse
import json
import time
from pathlib import Path
import pretty_midi
from drum_lab.adapters import adtof
from drum_lab.files import digest,write
from drum_lab.pipeline import drum_only_events


def main():
    p=argparse.ArgumentParser();p.add_argument('--audio',required=True);p.add_argument('--stems',required=True)
    p.add_argument('--out',required=True);p.add_argument('--piece',default='piece_01')
    a=p.parse_args();started=time.monotonic();out=Path(a.out);out.mkdir(parents=True,exist_ok=False)
    stems=Path(a.stems);thresholds=[.22,.24,.32,.22,.30];events=[];notes=[];sources={}
    for stem,cls in [('kick','kick'),('snare','snare'),('toms','toms'),('hihat','hi-hat'),('cymbals','cymbals')]:
        source=stems/(stem+'.wav');folder=out/'stem-detections'/stem;folder.mkdir(parents=True)
        prediction=drum_only_events(adtof(source,folder,a.piece,thresholds,False))
        selected=[e for e in prediction['events'] if e['class']==cls];events.extend(selected)
        pitches={e['pitch'] for e in selected}
        midi=pretty_midi.PrettyMIDI(str(folder/'raw.mid'))
        notes.extend(n for part in midi.instruments for n in part.notes if n.pitch in pitches)
        sources[stem]={'audio_sha256':digest(source),'retained_events':len(selected)}
    events.sort(key=lambda e:(e['time'],e['pitch']))
    midi=pretty_midi.PrettyMIDI();part=pretty_midi.Instrument(0,is_drum=True);part.notes=notes;midi.instruments.append(part)
    midi.write(str(out/'raw.mid'));write(out/'events.json',{'piece_id':a.piece,'events':events,'reference_used':False})
    record=dict(status='completed',engine='larsnet_adtof',audio_sha256=digest(a.audio),stems=sources,
                thresholds=thresholds,events=len(events),seconds=time.monotonic()-started,
                worker_sha256=digest(__file__),reference_used=False)
    write(out/'inference.json',record);print(json.dumps(record))


if __name__=='__main__':main()
