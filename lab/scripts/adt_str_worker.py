"""Audio-only experimental ADT_STR adapter, with explicit custom-pitch conversion.

Upstream code/checkpoints remain private third-party dependencies. Preserve tokens
and all percussion; the common-five-class kit is a separately declared projection.
"""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import time

# ADT_STR's custom vocabulary is NOT GM: 46 is crash, 48 is ride.
CUSTOM_TO_GM = {35:35,36:36,37:37,38:38,39:39,40:40,41:41,42:42,43:44,
                44:46,45:47,46:49,47:50,48:51,49:52,50:54,51:55,52:56,
                53:58,54:60,55:70,56:71,57:73,58:75,59:78,60:80}
GM_CLASS = {35:'kick',36:'kick',37:'snare',38:'snare',39:'snare',40:'snare',
            41:'toms',43:'toms',45:'toms',47:'toms',48:'toms',50:'toms',
            42:'hi-hat',44:'hi-hat',46:'hi-hat',49:'cymbals',51:'cymbals',
            52:'cymbals',53:'cymbals',55:'cymbals',57:'cymbals',59:'cymbals'}


def decode_tokens(tokens):
    """Decode only contiguous valid time/pitch/velocity triples; never zip gaps."""
    notes, invalid = [], 0
    i = 1 if tokens and tokens[0] == 2 else 0
    while i < len(tokens):
        if tokens[i] == 3:
            break
        if tokens[i] in (0, 1):
            i += 1
            continue
        if (i+2 < len(tokens) and 4 <= tokens[i] < 260
                and tokens[i+1]-300 in CUSTOM_TO_GM and 401 <= tokens[i+2] <= 527):
            notes.append(((tokens[i]-4)/100, CUSTOM_TO_GM[tokens[i+1]-300], tokens[i+2]-400))
            i += 3
        else:
            invalid += 1
            i += 1
    return notes, invalid


def main():
    p=argparse.ArgumentParser();p.add_argument('--vendor',required=True);p.add_argument('--checkpoint',required=True)
    p.add_argument('--audio',required=True);p.add_argument('--out',required=True)
    p.add_argument('--original-audio',help='Original mix when --audio is a locally separated drum stem')
    p.add_argument('--piece',default='piece_01');p.add_argument('--device',default='cuda')
    p.add_argument('--batch-size',type=int,default=4);p.add_argument('--max-length',type=int,default=1024)
    a=p.parse_args();started=time.monotonic()
    sys.path.insert(0,str(Path(a.vendor).resolve()))
    import numpy as np
    import soundfile as sf
    import torch
    import torchaudio
    import pretty_midi
    from safetensors.torch import load_file
    from config import ADTModelConfig
    from model import ADTModel
    torch.set_num_threads(4);torch.manual_seed(42)
    checkpoint=Path(a.checkpoint);out=Path(a.out);out.mkdir(parents=True,exist_ok=True)
    cfg=json.loads((checkpoint/'config.json').read_text())
    model=ADTModel(ADTModelConfig(**cfg))
    model.load_state_dict(load_file(str(checkpoint/'model.safetensors')),strict=True)
    model=model.to(a.device).eval()
    audio,sr=sf.read(a.audio,dtype='float32',always_2d=True)
    waveform=torch.from_numpy(audio.mean(axis=1)).unsqueeze(0)
    target=cfg['sample_rate']
    if sr!=target:waveform=torchaudio.functional.resample(waveform,sr,target)
    chunk=int(cfg['input_sec']*target);length=waveform.shape[-1];duration=length/target
    starts=list(range(0,length,chunk));events=[];all_notes=[];token_rows=[];bad=0;truncated=0;outside=0
    with torch.inference_mode():
        for offset in range(0,len(starts),a.batch_size):
            group=starts[offset:offset+a.batch_size]
            batch=torch.cat([torch.nn.functional.pad(waveform[:,s:s+chunk],(0,max(0,s+chunk-length))) for s in group]).to(a.device)
            rows=model.sample(batch,None,None,max_length=a.max_length,start_token=2,end_token=3).cpu().tolist()
            for s,tokens in zip(group,rows):
                token_rows.append(tokens);truncated+=int(3 not in tokens)
                notes,invalid=decode_tokens(tokens);bad+=invalid
                for onset,pitch,velocity in notes:
                    onset+=s/target
                    if onset>=duration:outside+=1;continue
                    all_notes.append((onset,pitch,velocity))
                    if pitch in GM_CLASS:
                        # Product engraving lacks sidestick/clap: explicit coarse snare projection.
                        events.append(dict(time=onset,pitch=38 if pitch in (37,39) else pitch,
                                           **{'class':GM_CLASS[pitch]},velocity=velocity))
            print(json.dumps({'chunks_done':offset+len(group),'chunks_total':len(starts)}),flush=True)
    events.sort(key=lambda e:(e['time'],e['pitch']))
    for filename,notes in [('all-percussion.mid',all_notes),('raw.mid',[(e['time'],e['pitch'],e['velocity']) for e in events])]:
        midi=pretty_midi.PrettyMIDI();part=pretty_midi.Instrument(0,is_drum=True)
        part.notes=[pretty_midi.Note(v,p,t,t+.1) for t,p,v in notes];midi.instruments.append(part);midi.write(str(out/filename))
    (out/'events.json').write_text(json.dumps({'piece_id':a.piece,'events':events,'reference_used':False}))
    (out/'tokens.json').write_text(json.dumps(token_rows))
    digest=lambda path:hashlib.file_digest(open(path,'rb'),'sha256').hexdigest()
    report=dict(status='completed',engine='adt_str',device=a.device,torch=torch.__version__,
                seconds=time.monotonic()-started,audio_seconds=duration,events=len(events),all_percussion=len(all_notes),
                invalid_tokens=bad,truncated_chunks=truncated,padded_tail_notes_excluded=outside,
                checkpoint_sha256=digest(checkpoint/'model.safetensors'),audio_sha256=digest(a.original_audio or a.audio),
                detector_audio_sha256=digest(a.audio),decoding_quality_status='failed' if bad or truncated else 'passed',
                worker_sha256=digest(__file__),parameters=vars(a),custom_to_gm=CUSTOM_TO_GM,
                projection='five kit classes; sidestick and clap mapped to snare; other percussion preserved separately',
                max_gpu_bytes=torch.cuda.max_memory_allocated() if a.device=='cuda' else None)
    (out/'inference.json').write_text(json.dumps(report,indent=2));print(json.dumps(report),flush=True)


if __name__=='__main__':main()
