"""Local YourMT3+ inference using the author's model helper and decoding API.

The upstream Apache-2.0 code and checkpoint stay in the private vendor directory.
Only audio enters inference; all-instrument MIDI and tokens are preserved.
"""
import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import sys
import time


def main():
    p=argparse.ArgumentParser();p.add_argument('--vendor',required=True);p.add_argument('--audio',required=True)
    p.add_argument('--out',required=True);p.add_argument('--piece',default='piece_01');p.add_argument('--device',default='cuda')
    p.add_argument('--batch-size',type=int,default=2)
    a=p.parse_args();started=time.monotonic();vendor=Path(a.vendor).resolve();audio=Path(a.audio).resolve()
    out=Path(a.out).resolve();out.mkdir(parents=True,exist_ok=False)
    os.environ.update(WANDB_MODE='disabled',HF_HUB_OFFLINE='1',HF_DATASETS_OFFLINE='1')
    sys.path[:0]=[str(vendor/'amt/src'),str(vendor)]
    import numpy as np
    import torch
    import torchaudio
    import soundfile as sf
    import pretty_midi
    import model_helper as helper
    torch.set_num_threads(4);torch.manual_seed(42)
    exp='mc13_256_g4_all_v7_mt3f_sqr_rms_moe_wf4_n8k2_silu_rope_rp_b80_ps2'
    options=[exp+'@model.ckpt','-p','2024','-tk','mc13_full_plus_256','-dec','multi-t5',
             '-nl','26','-enc','perceiver-tf','-sqr','1','-ff','moe','-wf','4','-nmoe','8','-kmoe','2',
             '-act','silu','-epe','rope','-rp','1','-ac','spec','-hop','300','-atc','1','-pr','32','-wb','disabled']
    os.chdir(vendor)
    model=helper.load_model_checkpoint(args=options,device='cpu')
    checkpoint=vendor/'amt/logs/2024'/exp/'checkpoints/model.ckpt'
    state=torch.load(checkpoint,map_location='cpu',weights_only=False)['state_dict']
    keys=lambda values:{k for k in values if 'pitchshift' not in k}
    if keys(state)!=keys(model.state_dict()):raise ValueError('Clés du checkpoint incompatibles avec le modèle')
    del state
    model=model.to(a.device).eval();os.chdir(out)
    waveform,sr=sf.read(audio,dtype='float32',always_2d=True)
    x=torch.from_numpy(waveform.mean(axis=1))[None]
    duration=x.shape[-1]/sr
    x=torchaudio.functional.resample(x,sr,model.audio_cfg['sample_rate'])
    segments=helper.slice_padded_array(x,model.audio_cfg['input_frames'],model.audio_cfg['input_frames'])
    segments=torch.from_numpy(segments.astype('float32')).unsqueeze(1)
    with torch.inference_mode():tokens,_=model.inference_file(bsz=a.batch_size,audio_segments=segments)
    # Autoregressive batches stop at different lengths; preserve each separately.
    np.savez_compressed(out/'tokens.npz',**{f'batch_{i}':batch for i,batch in enumerate(tokens)})
    starts=[model.audio_cfg['input_frames']*i/model.audio_cfg['sample_rate'] for i in range(len(segments))]
    channels=[];errors=Counter()
    for channel in range(model.task_manager.num_decoding_channels):
        batches=[batch[:,channel,:] for batch in tokens]
        zipped,_,decode_errors=model.task_manager.detokenize_list_batches(batches,starts,return_events=True)
        notes,note_errors=helper.merge_zipped_note_events_and_ties_to_notes(zipped)
        channels.append(notes);errors.update(decode_errors);errors.update(note_errors)
    notes=helper.mix_notes(channels)
    helper.write_model_output_as_midi(notes,str(out),'all-instruments',model.midi_output_inverse_vocab)
    all_path=out/'model_output/all-instruments.mid'
    all_midi=pretty_midi.PrettyMIDI(str(all_path))
    mapping={35:'kick',36:'kick',37:'snare',38:'snare',39:'snare',40:'snare',42:'hi-hat',44:'hi-hat',46:'hi-hat',
             **{n:'toms' for n in (41,43,45,47,48,50)},**{n:'cymbals' for n in (49,51,52,53,55,57,59)}}
    events=[];part=pretty_midi.Instrument(0,is_drum=True);excluded=0
    for instrument in all_midi.instruments:
        if not instrument.is_drum:continue
        for note in instrument.notes:
            if note.pitch not in mapping or not 0<=note.start<duration:excluded+=1;continue
            pitch=38 if note.pitch in (37,39) else note.pitch
            events.append({'time':note.start,'pitch':pitch,'class':mapping[note.pitch],'velocity':note.velocity})
            part.notes.append(pretty_midi.Note(note.velocity,pitch,note.start,note.end))
    midi=pretty_midi.PrettyMIDI();midi.instruments.append(part);midi.write(str(out/'raw.mid'))
    events.sort(key=lambda e:(e['time'],e['pitch']))
    (out/'events.json').write_text(json.dumps({'piece_id':a.piece,'events':events,'reference_used':False}))
    digest=lambda path:hashlib.file_digest(open(path,'rb'),'sha256').hexdigest()
    report={'status':'completed','engine':'yourmt3_plus','device':a.device,'events':len(events),'audio_seconds':duration,
            'seconds':time.monotonic()-started,'decoder_errors':{str(k):int(v) for k,v in errors.items()},
            'excluded_percussion':excluded,'audio_sha256':digest(audio),'checkpoint_sha256':digest(checkpoint),
            'worker_sha256':digest(__file__),'configuration':options,'batch_size':a.batch_size,
            'max_gpu_bytes':torch.cuda.max_memory_allocated() if a.device=='cuda' else None,'reference_used':False}
    (out/'inference.json').write_text(json.dumps(report,indent=2));print(json.dumps(report))


if __name__=='__main__':main()
