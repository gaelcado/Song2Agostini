"""Compare fixed-prefix MuScriptor logits, without generating a transcription.

Run only inside campaign_guard.py after the orchestrator grants a compute slot.
--plan reads frozen metadata/tokens only and never imports PyTorch.
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time


def digest(path):
    with Path(path).open('rb') as source:
        return hashlib.file_digest(source, 'sha256').hexdigest()


def first_chunk_prefix(path, requested):
    """Read generated/forced native tokens, excluding later audio chunks."""
    tokens = []
    boundaries = 0
    with Path(path).open() as stream:
        for line in stream:
            item = json.loads(line)
            if item['type'] == 'ChunkBoundary':
                boundaries += 1
                if boundaries > 1:
                    break
                if item['seek_time'] != 0.0:
                    raise ValueError('Only the first native chunk is supported')
            elif item['type'] == 'token' and boundaries == 1:
                tokens.append(item['value'])
                if len(tokens) == requested:
                    break
    if len(tokens) < requested:
        raise ValueError('The first native chunk has fewer tokens than requested')
    return tokens


def logit_metrics(fp16, fp32, expected):
    """Numerical comparisons only; no musical target or audio alignment."""
    import numpy as np
    a = np.asarray(fp16, dtype=np.float64)
    b = np.asarray(fp32, dtype=np.float64)
    target = np.asarray(expected, dtype=np.int64)
    if a.shape != b.shape or a.ndim != 2 or target.shape != (a.shape[0],):
        raise ValueError('Incompatible logit or fixed-prefix shapes')
    result = dict(positions=a.shape[0], vocabulary=a.shape[1],
                  nonfinite_fp16=int((~np.isfinite(a)).sum()),
                  nonfinite_fp32=int((~np.isfinite(b)).sum()))
    if result['nonfinite_fp16'] or result['nonfinite_fp32']:
        result['finite_comparison_available'] = False
        return result
    difference = np.abs(a-b)
    arg16, arg32 = a.argmax(axis=1), b.argmax(axis=1)
    ordered = np.sort(b, axis=1)
    margins = ordered[:, -1]-ordered[:, -2]
    def log_probabilities(values):
        shifted = values-values.max(axis=1, keepdims=True)
        return shifted-np.log(np.exp(shifted).sum(axis=1, keepdims=True))
    log16, log32 = log_probabilities(a), log_probabilities(b)
    kl = (np.exp(log32)*(log32-log16)).sum(axis=1)
    mismatched = np.flatnonzero(arg16 != arg32)
    result.update(finite_comparison_available=True,
                  max_absolute_logit_difference=float(difference.max()),
                  mean_absolute_logit_difference=float(difference.mean()),
                  p99_absolute_logit_difference=float(np.quantile(difference, .99)),
                  argmax_agreement=float(np.mean(arg16 == arg32)),
                  native_next_token_agreement_fp16=float(np.mean(arg16 == target)),
                  native_next_token_agreement_fp32=float(np.mean(arg32 == target)),
                  fp32_top_two_margin_min=float(margins.min()),
                  fp32_top_two_margin_median=float(np.median(margins)),
                  mean_kl_fp32_to_fp16=float(kl.mean()),
                  max_kl_fp32_to_fp16=float(kl.max()),
                  mismatched_positions=mismatched[:20].tolist(),
                  mismatched_fp32_margins=margins[mismatched[:20]].tolist())
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--vendor', required=True)
    parser.add_argument('--weights', required=True)
    parser.add_argument('--audio', required=True)
    parser.add_argument('--source-run', required=True)
    parser.add_argument('--out', required=True)
    parser.add_argument('--tokens', type=int, default=128)
    parser.add_argument('--plan', action='store_true')
    args = parser.parse_args()
    if not 1 <= args.tokens <= 256:
        parser.error('--tokens must be between 1 and 256')
    source = Path(args.source_run).resolve()
    native = json.loads((source/'inference.json').read_text())
    if native['engine'] != 'muscriptor' or native['status'] != 'completed':
        raise ValueError('A completed frozen MuScriptor source run is required')
    configuration = native['configuration']
    if configuration['cfg_coef'] != 1 or configuration['instruments'] is not None:
        raise ValueError('This diagnostic supports CFG=1 and no instrument conditioning')
    if configuration['beam_size'] != 1 or configuration['use_sampling']:
        raise ValueError('A greedy native source run is required')
    if native['device'] != 'cuda' or native['dtype'] != 'float32':
        raise ValueError('A native CUDA/ROCm run with float32 weights is required')
    prefix = first_chunk_prefix(source/'tokens.jsonl', args.tokens)
    plan = dict(reference_used=False, purpose='fixed_prefix_numerical_diagnostic',
                source_run=str(source), chunk_seek_seconds=0.0, chunk_seconds=5.0,
                fixed_native_tokens=len(prefix), branches=['autocast_float16', 'float32'],
                generates_new_tokens=False, weight_dtype='float32', conditioners_dtype='float32',
                reserved_token_columns_excluded_from_metrics=True,
                limitations=['ROCm precision and SDPA kernel selection can both differ',
                             'Argmax differences near ties do not prove a numerical defect',
                             'A short fixed prefix does not establish full-song or musical fidelity'])
    if args.plan:
        print(json.dumps(plan, indent=2))
        return
    started = time.monotonic()
    vendor = Path(args.vendor).resolve()
    weights = Path(args.weights).absolute()
    audio = Path(args.audio).resolve()
    if digest(audio) != native['audio_sha256'] or digest(weights) != native['checkpoint_sha256']:
        raise ValueError('Audio or checkpoint differs from the frozen source run')
    if digest(source/'tokens.jsonl') != native['artifact_sha256']['tokens.jsonl']:
        raise ValueError('Native token stream differs from its frozen hash')
    if digest(weights.parent/'config.json') != native['config_sha256']:
        raise ValueError('Model configuration differs from the frozen run')
    commit = subprocess.check_output(['git', '-C', str(vendor), 'rev-parse', 'HEAD'], text=True).strip()
    if commit != native['vendor_commit']:
        raise ValueError('Vendor revision differs from the frozen run')
    out = Path(args.out).resolve()
    out.mkdir(parents=True, exist_ok=False)
    sys.path.insert(0, str(vendor))
    import numpy as np
    import torch
    from muscriptor.transcription_model import TranscriptionModel
    from muscriptor.modules.streaming import init_states, increment_steps
    torch.set_num_threads(4)
    torch.manual_seed(0)
    torch.cuda.reset_peak_memory_stats()
    model = TranscriptionModel.load_model(weights_path=weights, device='cuda', dtype='float32')
    lm = model._model
    if not lm.autocast.enabled or lm.autocast.dtype != torch.float16:
        raise ValueError('Unexpected native autocast configuration')
    data = {}
    timings = {}
    with torch.inference_mode():
        # Load/resample the complete short input before taking its first chunk,
        # matching the original boundary conditions of the resampling filter.
        wav = model._load_wav(audio, None)
        if wav.shape[-1] < 80000:
            raise ValueError('The source audio must contain a complete first five-second chunk')
        conditions = model._build_conditions(wav[:, :80000], None)
        prepared = lm.condition_provider.tokenize(conditions)
        condition_tensors = lm.condition_provider(prepared)
        prepend = sum(condition.shape[1] for condition, _ in condition_tensors.values())
        for branch in ('autocast_float16', 'float32'):
            state = init_states(lm, batch_size=1, sequence_length=prepend+2000)
            logits_at_positions = []
            torch.cuda.synchronize()
            beginning = time.monotonic()
            with torch.autocast(device_type='cuda', dtype=torch.float16, enabled=branch == 'autocast_float16'):
                for position in range(len(prefix)):
                    # Every input comes from the recorded native sequence.
                    # The diagnostic's own argmax is never fed back.
                    token = lm.initial_token_id if position == 0 else prefix[position-1]
                    sequence = torch.tensor([[token]], device='cuda', dtype=torch.long)
                    logits = lm._compute_logits(sequence, condition_tensors, state,
                                                first_step=position == 0, cfg_coef=1.0)
                    increment_steps(lm.transformer, state,
                                    increment=1+(prepend if position == 0 else 0))
                    logits_at_positions.append(logits[0, :1393].float().cpu().numpy())
            torch.cuda.synchronize()
            timings[branch] = time.monotonic()-beginning
            data[branch] = np.stack(logits_at_positions)
            del state
    np.savez_compressed(out/'fixed-prefix-logits.npz', **data, native_next_tokens=np.asarray(prefix))
    report = dict(**plan, status='completed', metrics=logit_metrics(data['autocast_float16'], data['float32'], prefix),
                  branch_seconds=timings, seconds=time.monotonic()-started,
                  max_allocated_gpu_bytes=torch.cuda.max_memory_allocated(),
                  runtime=dict(gpu=torch.cuda.get_device_name(),
                               float32_matmul_precision=torch.get_float32_matmul_precision(),
                               allow_tf32=torch.backends.cuda.matmul.allow_tf32,
                               allow_fp16_reduced_precision_reduction=torch.backends.cuda.matmul.allow_fp16_reduced_precision_reduction,
                               sdpa_flash_enabled=torch.backends.cuda.flash_sdp_enabled(),
                               sdpa_math_enabled=torch.backends.cuda.math_sdp_enabled(),
                               sdpa_memory_efficient_enabled=torch.backends.cuda.mem_efficient_sdp_enabled()),
                  audio_sha256=native['audio_sha256'], checkpoint_sha256=native['checkpoint_sha256'],
                  source_tokens_sha256=native['artifact_sha256']['tokens.jsonl'], vendor_commit=commit,
                  diagnostic_sha256=digest(__file__), torch_version=torch.__version__, hip=torch.version.hip,
                  npz_sha256=digest(out/'fixed-prefix-logits.npz'), command=sys.argv)
    (out/'diagnostic.json').write_text(json.dumps(report, indent=2))
    print(json.dumps(report), flush=True)


if __name__ == '__main__':
    main()
