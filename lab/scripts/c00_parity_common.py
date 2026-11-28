"""Pure comparisons and observations for the private C00 platform diagnostic."""
import hashlib
import importlib.metadata
import json
import math
import os
from pathlib import Path


def digest(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def write(path, record):
    Path(path).write_text(json.dumps(record, indent=2, ensure_ascii=False, allow_nan=False)+'\n')


def require_guard():
    groups = Path('/proc/self/cgroup')
    if not groups.exists() or 'song2agostini-research-' not in groups.read_text():
        raise RuntimeError('Inference must run inside campaign_guard.py')


def private_output(path):
    base = os.environ.get('DRUM_LAB_C00_PARITY_BASE')
    if not base or not Path(path).resolve().is_relative_to(Path(base).resolve()):
        raise ValueError('Output must be inside the private C00 parity directory')
    if Path(path).exists():
        raise FileExistsError('Existing diagnostic output is never replaced')


def observe_namespace(namespace, device, worker):
    """Observe values already calculated by the worker; no model call or mutation."""
    import resource  # Linux-only observation; pure comparators remain portable.
    model, wav, sources = (namespace[name] for name in ('model','wav','sources'))
    torch = namespace['torch']
    parameter_dtypes = sorted({str(value.dtype) for value in model.parameters() if value.is_floating_point()})
    parameter_devices = sorted({value.device.type for value in model.parameters()})
    if parameter_dtypes != ['torch.float32'] or parameter_devices != [device] or wav.device.type != 'cpu' or sources.device.type != 'cpu' or wav.dtype != torch.float32 or sources.dtype != torch.float32:
        raise ValueError('FP32 parameters and CPU input/accumulation are required')
    segment = model.segment
    segment_value = dict(text=str(segment), numerator=getattr(segment,'numerator',None),
                         denominator=getattr(segment,'denominator',None))
    versions = {}
    for name in ('torch','torchaudio','demucs','numpy','soundfile','julius','openunmix','einops','omegaconf','dora-search'):
        versions[name] = importlib.metadata.version(name)
    result = dict(schema_version=1, reference_used=False, device=device,
                  audio_sha256=digest(namespace['audio']), weights_sha256=namespace['checksum'],
                  executed_worker_sha256=digest(worker), decoded_pcm_sha256=hashlib.sha256(namespace['raw']).hexdigest(),
                  decoded_bytes=len(namespace['raw']), channels=int(wav.shape[0]), samples=int(wav.shape[-1]),
                  samplerate=int(namespace['sr']), source_names=list(model.sources), model_class=type(model).__name__,
                  model_segment=segment_value, seed=0, cpu_threads=torch.get_num_threads(),
                  shifts=0, split=True, overlap=.25, transition_power=1.0, num_workers=0, segment_override=None,
                  parameter_dtypes=parameter_dtypes, input_device=wav.device.type, output_device=sources.device.type,
                  parameter_devices=parameter_devices,input_dtype=str(wav.dtype),output_dtype=str(sources.dtype),
                  mean=float(namespace['mean']), std=float(namespace['scale']), model_eval=not model.training,
                  peak_before_rescale=float(namespace['peak']), peak_rescaled=bool(namespace['peak']>1),
                  torch_version=torch.__version__, hip=torch.version.hip, versions=versions,
                  cpu_peak_rss_bytes=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss*1024,
                  cpu_peak_rss_scope='Linux current process only; FFmpeg child excluded',
                  max_allocated_gpu_bytes=None,max_reserved_gpu_bytes=None,
                  autocast_enabled=False, float32_matmul_precision=torch.get_float32_matmul_precision())
    if device == 'cuda':
        result.update(gpu=torch.cuda.get_device_name(),
                      max_allocated_gpu_bytes=torch.cuda.max_memory_allocated(),
                      max_reserved_gpu_bytes=torch.cuda.max_memory_reserved(),
                      allow_tf32=torch.backends.cuda.matmul.allow_tf32,
                      cudnn_allow_tf32=torch.backends.cudnn.allow_tf32)
    return result


def compare_metadata(reference, candidate):
    fields = ('audio_sha256','weights_sha256','decoded_pcm_sha256','decoded_bytes','channels','samples',
              'samplerate','source_names','model_class','model_segment','seed','cpu_threads','shifts','split',
              'overlap','transition_power','num_workers','segment_override','parameter_dtypes','input_device',
              'output_device','input_dtype','output_dtype','model_eval','peak_rescaled','autocast_enabled')
    missing = [key for key in fields if key not in reference or key not in candidate]
    different = [key for key in fields if key not in missing and reference[key] != candidate[key]]
    return dict(passed=not missing and not different, missing_fields=missing, different_fields=different,
                normalization_statistics_equal=all(reference.get(key)==candidate.get(key) for key in ('mean','std')),
                runtime_difference_recorded=reference.get('torch_version') != candidate.get('torch_version'))


def compare_arrays(reference, candidate, *, max_absolute, relative_l2=None, element_rtol=None):
    import numpy as np
    a, b = np.asarray(reference), np.asarray(candidate)
    result = dict(shape_equal=a.shape==b.shape, finite_reference=bool(np.isfinite(a).all()),
                  finite_candidate=bool(np.isfinite(b).all()), passed=False)
    if not result['shape_equal'] or not result['finite_reference'] or not result['finite_candidate']:
        return result
    bitwise_equal=a.dtype==b.dtype and a.tobytes()==b.tobytes()
    a, b = a.astype('float64'), b.astype('float64')
    difference = b-a
    maximum = float(np.max(np.abs(difference))) if difference.size else 0.0
    norm = float(np.linalg.norm(a.ravel()))
    delta = float(np.linalg.norm(difference.ravel()))
    ratio = delta/norm if norm else (0.0 if not delta else None)
    passed = maximum <= max_absolute
    if relative_l2 is not None:
        passed = passed and ratio is not None and ratio <= relative_l2
    if element_rtol is not None:
        passed = passed and bool(np.all(np.abs(difference) <= max_absolute+element_rtol*np.abs(a)))
    result.update(bitwise_sample_equal=bool(bitwise_equal),sample_values_exactly_equal=bool(np.array_equal(a,b)), max_absolute_difference=maximum,
                  relative_l2_error=ratio, passed=bool(passed))
    return result


def compare_events(reference, candidate):
    def canonical(document):
        values=[]
        for event in document['events']:
            if not isinstance(event.get('pitch'),int) or isinstance(event['pitch'],bool) or not 0<=event['pitch']<=127:
                raise ValueError('Invalid event pitch')
            if event.get('class') not in ('kick','snare','hi-hat','toms','cymbals'):
                raise ValueError('Unknown drum class')
            if not isinstance(event.get('time'),(int,float)) or isinstance(event['time'],bool) or not math.isfinite(event['time']) or event['time']<0:
                raise ValueError('Invalid event time')
            if 'velocity' in event and (not isinstance(event['velocity'],int) or isinstance(event['velocity'],bool) or not 0<=event['velocity']<=127):
                raise ValueError('Invalid event velocity')
            values.append((event['pitch'],event['class'],event['time'],'velocity' in event,event.get('velocity')))
        return values
    a,b=canonical(reference),canonical(candidate)
    return dict(passed=a==b,reference_events=len(a),candidate_events=len(b),exact_times=True,
                velocity_in_json=all('velocity' in event for event in reference['events']+candidate['events']),
                midi_velocity_comparison_required=not all('velocity' in event for event in reference['events']+candidate['events']))


def midi_signature(path):
    import mido
    midi=mido.MidiFile(path)
    tracks=[]
    for track in midi.tracks:
        tick=0;values=[]
        for message in track:
            tick+=message.time
            if message.is_meta and message.type not in ('set_tempo','time_signature','key_signature'):
                continue
            record=message.dict();record.pop('time',None)
            values.append((tick,record))
        tracks.append(values)
    return dict(type=midi.type,ticks_per_beat=midi.ticks_per_beat,tracks=tracks)
