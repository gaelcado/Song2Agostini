"""Audio-only local separation, pinned MSST weights and upstream chunked inference."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time


def main():
    p=argparse.ArgumentParser();p.add_argument('--vendor',required=True);p.add_argument('--manifest',required=True)
    p.add_argument('--config',required=True);p.add_argument('--weights',required=True)
    p.add_argument('--model',choices=['scnet','bs_roformer'],required=True)
    p.add_argument('--audio',required=True);p.add_argument('--out',required=True);p.add_argument('--ffmpeg',required=True)
    a=p.parse_args();started=time.monotonic();out=Path(a.out).resolve();out.mkdir(parents=True,exist_ok=False)
    def digest(path):
        with open(path,'rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()
    manifest=json.loads(Path(a.manifest).read_text());verified={Path(v['file']).resolve():v['sha256'] for v in manifest['assets']}
    for path in [a.config,a.weights]:
        if verified.get(Path(path).resolve())!=digest(path):raise ValueError('Empreinte poids/config non vérifiée')
    sys.path.insert(0,str(Path(a.vendor).resolve()))
    import numpy as np
    import torch
    import soundfile as sf
    import yaml
    from ml_collections import ConfigDict
    from utils.model_utils import demix
    # Safe YAML with only the tuple tag used by the author's configuration.
    class Loader(yaml.SafeLoader):pass
    Loader.add_constructor('tag:yaml.org,2002:python/tuple',lambda loader,node:tuple(loader.construct_sequence(node)))
    config=ConfigDict(yaml.load(Path(a.config).read_text(),Loader=Loader))
    config.inference.batch_size=1;config.training.use_amp=False
    if config.inference.get('normalize',False):raise ValueError('Normalisation non prise en charge dans cette expérience')
    torch.set_num_threads(4);torch.manual_seed(0)
    if a.model=='scnet':
        from models.scnet import SCNet
        model=SCNet(**config.model.to_dict())
    else:
        from models.bs_roformer import BSRoformer
        model=BSRoformer(**config.model.to_dict())
    checkpoint=torch.load(a.weights,map_location='cpu',weights_only=True)
    state=checkpoint.get('state_dict',checkpoint)
    model.load_state_dict(state,strict=True);del state,checkpoint
    model=model.to('cuda').eval()
    checked_chunks=0
    def finite_hook(module,inputs,output):
        nonlocal checked_chunks
        if not torch.isfinite(output).all():raise ValueError('Valeurs non finies à la sortie du modèle')
        checked_chunks+=1
    handle=model.register_forward_hook(finite_hook)
    sr=int(config.audio.sample_rate)
    raw=subprocess.run([a.ffmpeg,'-nostdin','-v','error','-i',a.audio,'-f','f32le','-ar',str(sr),'-ac','2','pipe:1'],capture_output=True,check=True,timeout=60).stdout
    mix=np.frombuffer(raw,dtype='<f4').copy().reshape(-1,2).T
    sources=demix(config,model,mix,torch.device('cuda'),a.model,pbar=True);handle.remove()
    drums=sources['drums'].T
    if drums.shape!=(mix.shape[-1],2) or not np.isfinite(drums).all():raise ValueError('Sortie audio invalide')
    peak=float(np.max(np.abs(drums)))
    if peak>1:drums=drums/peak
    sf.write(out/'drums.wav',drums,sr,subtype='FLOAT')
    report={'status':'completed','engine':a.model,'seconds':time.monotonic()-started,'audio_seconds':mix.shape[-1]/sr,
            'audio_sha256':digest(a.audio),'output_sha256':digest(out/'drums.wav'),'weights_sha256':digest(a.weights),
            'config_sha256':digest(a.config),'worker_sha256':digest(__file__),'vendor_revision':manifest['revision'],
            'batch_size':1,'amp':False,'overlap':config.inference.num_overlap,'checked_finite_chunks':checked_chunks,
            'peak_before_rescale':peak,'max_gpu_bytes':torch.cuda.max_memory_allocated(),'reference_used':False}
    (out/'separation.json').write_text(json.dumps(report,indent=2));print(json.dumps(report))


if __name__=='__main__':main()
