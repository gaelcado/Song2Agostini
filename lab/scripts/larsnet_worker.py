"""Local LarsNet inference, one verified stem model at a time to bound memory."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import time


def main():
    p=argparse.ArgumentParser();p.add_argument('--vendor',required=True);p.add_argument('--weights-root',required=True)
    p.add_argument('--manifest',required=True);p.add_argument('--audio',required=True);p.add_argument('--out',required=True)
    p.add_argument('--device',default='cuda')
    a=p.parse_args();start=time.monotonic();sys.path.insert(0,str(Path(a.vendor).resolve()))
    import torch
    import torchaudio
    import soundfile as sf
    from unet import UNetWaveform
    torch.set_num_threads(4);torch.manual_seed(42)
    digest=lambda path:hashlib.file_digest(open(path,'rb'),'sha256').hexdigest()
    allowed=set(json.loads(Path(a.manifest).read_text())['files'].values())
    wav,sr=sf.read(a.audio,dtype='float32',always_2d=True)
    x=torch.from_numpy(wav.T.copy())
    if x.shape[0]==1:x=x.repeat(2,1)
    if x.shape[0]!=2:raise ValueError('Audio mono/stéréo requis')
    if sr!=44100:x=torchaudio.functional.resample(x,sr,44100)
    x=x.unsqueeze(0).to(a.device);out=Path(a.out);out.mkdir(parents=True,exist_ok=False)
    record={'audio_sha256':digest(a.audio),'device':a.device,'wiener':False,'stems':{},'reference_used':False}
    for stem in ['kick','snare','toms','hihat','cymbals']:
        paths=list(Path(a.weights_root).rglob('pretrained_'+stem+'_unet.pth'))
        if len(paths)!=1 or digest(paths[0]) not in allowed:raise ValueError('Poids absents ou non vérifiés')
        model=UNetWaveform(input_size=(2,2048,512),device=a.device).eval()
        checkpoint=torch.load(paths[0],map_location='cpu',weights_only=False)
        model.load_state_dict(checkpoint['model_state_dict']);del checkpoint
        with torch.inference_mode():y,_=model(x)
        y=y.squeeze(0).cpu().numpy().T
        sf.write(out/(stem+'.wav'),y,44100,subtype='FLOAT')
        record['stems'][stem]={'weights_sha256':digest(paths[0]),'output_sha256':digest(out/(stem+'.wav'))}
        del model,y
        if a.device=='cuda':torch.cuda.empty_cache()
        print(stem+' completed',flush=True)
    record.update(status='completed',seconds=time.monotonic()-start,worker_sha256=digest(__file__),
                  max_gpu_bytes=torch.cuda.max_memory_allocated() if a.device=='cuda' else None)
    (out/'separation.json').write_text(json.dumps(record,indent=2));print(json.dumps(record))


if __name__=='__main__':main()
