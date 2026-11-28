"""Private C00 GPU copy: same checkpoint/math/CPU buffers; no product integration."""
import os
import hashlib,json,sys,time
from pathlib import Path
from c00_parity_common import private_output, require_guard, observe_namespace, write


def main():
    audio,out,weights=map(Path,sys.argv[1:])
    require_guard();private_output(out)
    sys.path.insert(0,str(Path(os.environ['DRUM_LAB_RESOURCE_ROOT'])/'src'))
    from drum_lab.processes import run_external
    import numpy as np
    import soundfile as sf
    import torch
    from demucs.states import load_model
    from demucs.apply import apply_model
    started=time.monotonic()
    checksum=hashlib.sha256(weights.read_bytes()).hexdigest()
    if checksum!='8726e21a993978c7ba086d3872e7608d7d5bfca646ca4aca459ffda844faa8b4':
        raise ValueError('Exact original C00 checkpoint required')
    torch.manual_seed(0);torch.set_num_threads(4)
    if not torch.cuda.is_available() or not torch.version.hip:
        raise RuntimeError('ROCm GPU unavailable; no silent CPU fallback')
    torch.set_float32_matmul_precision('highest')
    torch.backends.cuda.matmul.allow_tf32=False
    torch.backends.cudnn.allow_tf32=False
    torch.cuda.reset_peak_memory_stats()
    pkg=torch.load(weights,map_location='cpu',weights_only=False)
    model=load_model(pkg).to('cuda').eval()
    if any(parameter.is_floating_point() and parameter.dtype!=torch.float32 for parameter in model.parameters()):
        raise ValueError('FP32 model parameters required')
    sr=model.samplerate
    raw=run_external([os.environ.get('DRUM_LAB_FFMPEG','ffmpeg'),'-v','error','-i',str(audio),'-f','f32le','-ar',str(sr),'-ac','2','pipe:1'],check=True,capture_output=True).stdout
    wav=torch.from_numpy(np.frombuffer(raw,dtype='<f4').copy().reshape(-1,2).T)
    ref=wav.mean(0);mean=ref.mean();scale=ref.std()
    if not torch.isfinite(scale) or scale<=1e-8:raise ValueError('Audio silencieux ou invalide')
    torch.cuda.synchronize()
    with torch.no_grad(),torch.autocast(device_type='cuda',enabled=False):
        sources=apply_model(model,((wav-mean)/scale)[None],device='cuda',shifts=0,split=True,overlap=.25,progress=True,num_workers=0)[0]
        if sources.device.type!='cpu':raise ValueError('Original CPU overlap accumulation must be retained')
        sources=sources*scale+mean
    torch.cuda.synchronize()
    out.mkdir(parents=True,exist_ok=False)
    drums=sources[model.sources.index('drums')].T.numpy()
    peak=float(np.max(np.abs(drums)))
    if peak>1:drums=drums/peak
    sf.write(out/'drums.wav',drums,sr,subtype='FLOAT')
    metadata=dict(model='htdemucs',weights_sha256=checksum,source_names=model.sources,samplerate=sr,
                  audio_sha256=hashlib.sha256(audio.read_bytes()).hexdigest(),seed=0,shifts=0,overlap=.25,
                  device='cuda',torch_version=torch.__version__,duration_seconds=time.monotonic()-started,
                  peak_before_rescale=peak,reference_used=False)
    write(out/'separation.json',metadata)
    observed=observe_namespace(locals(),'cuda',Path(__file__))
    write(out/'execution-observation.json',observed)
    print(json.dumps(metadata),flush=True)


if __name__=='__main__':main()
