"""Audio-only GPU/CPU separation using a verified official Demucs checkpoint."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import time


def main():
    p=argparse.ArgumentParser();p.add_argument('--audio',required=True);p.add_argument('--out',required=True)
    p.add_argument('--weights',required=True);p.add_argument('--sha256',required=True)
    p.add_argument('--ffmpeg',required=True);p.add_argument('--device',default='cuda')
    a=p.parse_args();started=time.monotonic()
    digest=lambda path:hashlib.file_digest(open(path,'rb'),'sha256').hexdigest()
    if len(a.sha256)!=64 or digest(a.weights)!=a.sha256:raise ValueError('Poids non vérifiés')
    import numpy as np
    import soundfile as sf
    import torch
    from demucs.states import load_model
    from demucs.apply import apply_model
    torch.manual_seed(0);torch.set_num_threads(4)
    # Official download pinned by full SHA256 before trusted checkpoint deserialization.
    model=load_model(torch.load(a.weights,map_location='cpu',weights_only=False)).to(a.device).eval()
    sr=model.samplerate
    raw=subprocess.run([a.ffmpeg,'-nostdin','-v','error','-i',a.audio,'-f','f32le','-ar',str(sr),'-ac','2','pipe:1'],
                       check=True,capture_output=True,timeout=60).stdout
    wav=torch.from_numpy(np.frombuffer(raw,dtype='<f4').copy().reshape(-1,2).T)
    ref=wav.mean(0);mean=ref.mean();scale=ref.std()
    if not torch.isfinite(scale) or scale<=1e-8:raise ValueError('Audio silencieux ou invalide')
    with torch.inference_mode():
        sources=apply_model(model,((wav-mean)/scale)[None],device=a.device,
                            shifts=0,split=True,overlap=.25,progress=True,num_workers=0)[0]
        drums=(sources[model.sources.index('drums')].cpu()*scale+mean).T.numpy()
    out=Path(a.out);out.mkdir(parents=True,exist_ok=False)
    peak=float(np.max(np.abs(drums)))
    if peak>1:drums=drums/peak
    sf.write(out/'drums.wav',drums,sr,subtype='FLOAT')
    report=dict(status='completed',device=a.device,weights_sha256=a.sha256,audio_sha256=digest(a.audio),
                audio_seconds=wav.shape[-1]/sr,seconds=time.monotonic()-started,seed=0,shifts=0,overlap=.25,
                source_names=model.sources,peak_before_rescale=peak,torch=torch.__version__,
                max_gpu_bytes=torch.cuda.max_memory_allocated() if a.device=='cuda' else None,
                output_sha256=digest(out/'drums.wav'),worker_sha256=digest(__file__))
    (out/'separation.json').write_text(json.dumps(report,indent=2));print(json.dumps(report))


if __name__=='__main__':main()
