"""Audio-only local MuScriptor experiment; no product or reference inputs.

The native event stream, generated tokens and all-instrument MIDI are retained.
The drum adapter only groups GM percussion into the laboratory's five classes.
"""
import argparse
from collections import Counter
from dataclasses import asdict
import hashlib
import importlib.metadata
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import time
import traceback
import warnings


GM_CLASSES = {
    35: 'kick', 36: 'kick', 37: 'snare', 38: 'snare', 39: 'snare', 40: 'snare',
    42: 'hi-hat', 44: 'hi-hat', 46: 'hi-hat',
    **{pitch: 'toms' for pitch in (41, 43, 45, 47, 48, 50)},
    **{pitch: 'cymbals' for pitch in (49, 51, 52, 53, 55, 57, 59)},
}


def digest(path):
    with Path(path).open('rb') as source:
        return hashlib.file_digest(source, 'sha256').hexdigest()


def drum_events(all_midi, duration):
    """Map percussion only, without quantization, clipping or deduplication."""
    events = []
    excluded = Counter()
    for instrument in all_midi.instruments:
        if not instrument.is_drum:
            continue
        for note in instrument.notes:
            if not math.isfinite(note.start) or not 0 <= note.start < duration:
                excluded['outside_audio'] += 1
                continue
            if note.pitch not in GM_CLASSES:
                excluded['unmapped_gm_' + str(note.pitch)] += 1
                continue
            pitch = 38 if note.pitch in (37, 39) else note.pitch
            events.append(dict(time=note.start, pitch=pitch, **{'class': GM_CLASSES[note.pitch]},
                               velocity=note.velocity, duration=note.end-note.start,
                               source_pitch=note.pitch))
    return sorted(events, key=lambda event: (event['time'], event['pitch'])), dict(excluded)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--vendor', required=True)
    parser.add_argument('--weights', required=True)
    parser.add_argument('--audio', required=True)
    parser.add_argument('--out', required=True)
    parser.add_argument('--piece', default='piece_01')
    parser.add_argument('--device', default='cuda')
    parser.add_argument('--dtype', default='float32', choices=('float32', 'float16', 'bfloat16'))
    parser.add_argument('--batch-size', type=int, default=1)
    parser.add_argument('--no-prelude-forcing', action='store_true')
    args = parser.parse_args()
    started = time.monotonic()
    vendor, audio = (Path(value).resolve() for value in (args.vendor, args.audio))
    # Keep the model directory: local weights may link into the Hub blob cache.
    weights = Path(args.weights).absolute()
    out = Path(args.out).resolve()
    out.mkdir(parents=True, exist_ok=False)
    os.environ.update(HF_HUB_OFFLINE='1', HF_DATASETS_OFFLINE='1', WANDB_MODE='disabled')
    sys.path.insert(0, str(vendor))
    configuration = dict(use_sampling=False, temperature=1.0, cfg_coef=1.0, instruments=None,
                         batch_size=args.batch_size, no_eos_is_ok=False, beam_size=1,
                         prelude_forcing=not args.no_prelude_forcing)
    report = dict(status='running', engine='muscriptor', reference_used=False,
                  audio_sha256=digest(audio), checkpoint_sha256=digest(weights),
                  config_sha256=digest(weights.parent/'config.json'), worker_sha256=digest(__file__),
                  vendor_commit=subprocess.check_output(['git', '-C', str(vendor), 'rev-parse', 'HEAD'], text=True).strip(),
                  source='https://github.com/muscriptor/muscriptor', code_license='MIT',
                  weight_license='CC-BY-NC-4.0', redistribution_approved=False,
                  configuration=configuration, seed=0, device=args.device, dtype=args.dtype,
                  timing_correction=False, quantization=False, velocity='upstream constant 100',
                  command=sys.argv)
    def save_report():
        (out/'inference.json').write_text(json.dumps(report, indent=2))
    save_report()
    try:
        import torch
        import soundfile as sf
        import pretty_midi
        from muscriptor.transcription_model import TranscriptionModel
        from muscriptor.events import ProgressEvent
        from muscriptor.utils.beats import BeatGrid
        from muscriptor.utils.midi import ExportOptions
        torch.set_num_threads(4)
        torch.manual_seed(0)
        duration = sf.info(str(audio)).duration
        report.update(audio_seconds=duration, versions={name: importlib.metadata.version(name) for name in
                      ('torch', 'numpy', 'einops', 'mido', 'safetensors', 'huggingface_hub', 'soundfile', 'pretty_midi')})
        if args.device == 'cuda':
            torch.cuda.reset_peak_memory_stats()
            report.update(gpu=torch.cuda.get_device_name(), hip=torch.version.hip)
        model = TranscriptionModel.load_model(weights_path=weights, device=args.device, dtype=args.dtype)
        report['load_seconds'] = time.monotonic()-started
        token_stream = model._generate_token_stream
        token_count = 0
        with (out/'tokens.jsonl').open('w') as tokens, (out/'native-events.jsonl').open('w') as native:
            def record_tokens(*positional, **keywords):
                nonlocal token_count
                for item in token_stream(*positional, **keywords):
                    if isinstance(item, int):
                        token_count += 1
                        value = dict(type='token', value=item)
                    else:
                        value = dict(type=type(item).__name__, **asdict(item))
                    tokens.write(json.dumps(value)+'\n')
                    yield item
            model._generate_token_stream = record_tokens
            events = []
            with warnings.catch_warnings(record=True) as caught, torch.inference_mode():
                warnings.simplefilter('always')
                for event in model.transcribe(audio, **configuration):
                    native.write(json.dumps(dict(type=type(event).__name__, **asdict(event)))+'\n')
                    events.append(event)
                    if isinstance(event, ProgressEvent):
                        tokens.flush()
                        native.flush()
                        print(json.dumps(dict(progress=asdict(event), elapsed_seconds=time.monotonic()-started)), flush=True)
            report['warnings'] = [str(warning.message) for warning in caught]
        # Explicit zero correction avoids the upstream grid's optional onset-delay fit.
        grid = BeatGrid(bpm=120, beats_per_bar=None, first_downbeat=0.0, onset_delay=0.0)
        native_path = out/'all-instruments.mid'
        native_path.write_bytes(model.events_to_midi_bytes(iter(events), beat_grid=grid, export=ExportOptions()))
        all_midi = pretty_midi.PrettyMIDI(str(native_path))
        mapped, excluded = drum_events(all_midi, duration)
        raw = pretty_midi.PrettyMIDI()
        drums = pretty_midi.Instrument(0, is_drum=True, name='MuScriptor drums')
        for event in mapped:
            drums.notes.append(pretty_midi.Note(event['velocity'], event['pitch'], event['time'],
                                                event['time']+event['duration']))
        raw.instruments.append(drums)
        raw.write(str(out/'raw.mid'))
        (out/'events.json').write_text(json.dumps(dict(piece_id=args.piece, events=mapped, reference_used=False)))
        report.update(status='completed', events=len(mapped), class_counts=dict(Counter(event['class'] for event in mapped)),
                      excluded_percussion=excluded, token_count=token_count,
                      all_instrument_note_counts={instrument.name: len(instrument.notes) for instrument in all_midi.instruments},
                      seconds=time.monotonic()-started,
                      max_gpu_bytes=torch.cuda.max_memory_allocated() if args.device == 'cuda' else None,
                      artifact_sha256={name:digest(out/name) for name in
                                       ('all-instruments.mid', 'raw.mid', 'events.json', 'tokens.jsonl', 'native-events.jsonl')})
        save_report()
        print(json.dumps(report), flush=True)
    except Exception as error:
        report.update(status='failed', error_type=type(error).__name__, error=str(error), seconds=time.monotonic()-started)
        save_report()
        traceback.print_exc()
        raise


if __name__ == '__main__':
    main()
