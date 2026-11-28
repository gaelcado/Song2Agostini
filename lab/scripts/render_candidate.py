"""Render an audio-only experimental detector with the existing notation chain."""
import argparse
import shutil
import time
from pathlib import Path
from drum_lab.files import digest,load,write
from drum_lab.pipeline import probe_audio,drum_only_events
from drum_lab.engraving import estimate_grid,engrave
from drum_lab.meter import infer_audio_meter
from drum_lab.bars import apply_variable_bars
from drum_lab.final_verification import verify_final


def main():
    p=argparse.ArgumentParser();p.add_argument('--audio',required=True);p.add_argument('--detection',required=True)
    p.add_argument('--out',required=True);p.add_argument('--grid');p.add_argument('--title',default='Batterie — essai expérimental')
    a=p.parse_args();started=time.monotonic();out=Path(a.out).resolve();out.mkdir(parents=True,exist_ok=False)
    source=Path(a.detection);audio=Path(a.audio);events=drum_only_events(load(source/'events.json'))
    inference=load(source/'inference.json')
    if inference['audio_sha256']!=digest(audio):raise ValueError('Audio différent de la détection')
    probe=probe_audio(audio)
    for name in ('events.json','raw.mid'):shutil.copy2(source/name,out/name)
    if a.grid:
        grid=load(a.grid)
        if grid['audio_sha256']!=digest(audio):raise ValueError('Grille provenant d’un autre audio')
        # Remove detector-dependent bar decisions before applying new drum cues.
        for key in ('bar_start_beat_indices','bar_beats','bar_evidence','variable_meter'):
            grid.pop(key,None)
    else:grid=estimate_grid(audio,out/'grid.json',engine='beat_this')
    grid=infer_audio_meter(audio,grid);grid=apply_variable_bars(grid,events=events['events'])
    write(out/'grid.json',grid)
    record={'piece_id':events['piece_id'],'status':'running','reference_used':False,
            'audio_sha256':digest(audio),'audio_duration_seconds':float(probe['format']['duration']),
            'config':{'engine':inference['engine'],'variable_meter':True,'drum_downbeat_cues':True,
                      'cymbal_streams_as_ride':False,'compact':True},
            'detector_provenance':{'directory':str(source.resolve()),'inference_sha256':digest(source/'inference.json')},
            'grid_sha256':digest(out/'grid.json'),'renderer_sha256':digest(__file__)}
    write(out/'production.json',record)
    notation=engrave(out/'raw.mid',grid,out/'notation',a.title,compact=True,cymbal_streams_as_ride=False)
    for name in ('score.pdf','score.musicxml','quantized.mid'):shutil.copy2(out/'notation'/name,out/name)
    artifacts={k:str(out/f) for k,f in {'pdf':'score.pdf','musicxml':'score.musicxml','midi':'quantized.mid','raw_midi':'raw.mid'}.items()}
    record.update(status='completed',artifacts=artifacts,artifact_sha256={k:digest(v) for k,v in artifacts.items()},
                  quality=notation['quality'],warnings=notation.get('warnings',[]),notation_status='draft_rendered',
                  duration_seconds=time.monotonic()-started)
    write(out/'production.json',record)
    feedback=verify_final(out);print(feedback['integrity'])
    if feedback['integrity']!='passed':raise RuntimeError('Contrôle final échoué')


if __name__=='__main__':main()
