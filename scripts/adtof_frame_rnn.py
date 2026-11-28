# SPDX-License-Identifier: MIT
"""Song2Agostini inference for the ADTOF "Frame_RNN" drum transcription model.

This module is Song2Agostini's own code (MIT). It needs only the trained weights, not the code of any other project.

The network design and the trained weights come from ADTOF:
  M. Zehren, M. Alunno, P. Bientinesi, "High-Quality and Reproducible Automatic Drum Transcription from Crowdsourced
  Data", Signals 4(4), 2023. https://github.com/MZehren/ADTOF
The weights are licensed CC BY-NC-SA 4.0 (non-commercial, attribution, share-alike). We use the PyTorch conversion
published at https://github.com/xavriley/ADTOF-pytorch (file pinned by SHA-256 in configs/adtof-model.json).

Pipeline: mono 44.1 kHz audio -> 100 fps magnitude STFT -> 12 bands/octave log filterbank -> log10(1 + x)
-> 2 convolutional blocks -> 3 bidirectional GRU layers -> 5 sigmoid activations
(kick, snare, toms, hi-hat, cymbals) -> per-class adaptive-threshold peak picking.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import torch
from torch import nn

SAMPLE_RATE = 44100
FRAMES_PER_SECOND = 100
WINDOW = 2048
HOP = round(SAMPLE_RATE / FRAMES_PER_SECOND)
LOWEST_HZ, HIGHEST_HZ, BANDS_PER_OCTAVE = 20.0, 20000.0, 12

# Output order of the network, as General MIDI drum pitches, with the published per-class thresholds.
PITCHES = (35, 38, 47, 42, 49)
NAMES = {35: 'kick', 38: 'snare', 47: 'toms', 42: 'hi-hat', 49: 'cymbals'}
THRESHOLDS = (0.22, 0.24, 0.32, 0.22, 0.30)


# --- Spectrogram -----------------------------------------------------------------------------------------------

def band_edges() -> np.ndarray:
    """FFT bin indices of the log-spaced band edges, strictly increasing (duplicates dropped)."""
    centres = []
    frequency, ratio = LOWEST_HZ, 2.0 ** (1.0 / BANDS_PER_OCTAVE)
    while frequency <= HIGHEST_HZ * (1.0 + 1e-12):
        centres.append(frequency)
        frequency *= ratio
    bin_hz = np.fft.fftfreq(WINDOW, 1 / SAMPLE_RATE)[: WINDOW // 2]
    nearest = [int(np.argmin(np.abs(bin_hz - f))) for f in centres]
    edges = []
    for index in nearest:
        if not edges or index > edges[-1]:
            edges.append(index)
    return np.asarray(edges, dtype=int)


def filterbank() -> np.ndarray:
    """Triangular filters between consecutive edges, each normalised to unit area. Shape (bands, WINDOW // 2)."""
    edges = band_edges()
    bank = np.zeros((len(edges) - 2, WINDOW // 2), dtype=np.float32)
    for row, (low, mid, high) in enumerate(zip(edges, edges[1:], edges[2:])):
        if high - low < 2:
            bank[row, low] = 1.0
            continue
        rising = np.arange(low, mid)
        bank[row, rising] = (rising - low) / float(mid - low)
        bank[row, mid] = 1.0
        falling = np.arange(mid + 1, min(high, WINDOW // 2))
        bank[row, falling] = (high - falling) / float(high - mid)
    area = bank.sum(axis=1, keepdims=True)
    area[area == 0] = 1
    return (bank / area).astype(np.float32, copy=False)


def spectrogram(audio_path: str | Path) -> np.ndarray:
    """Log-filtered magnitude spectrogram, shape (frames, bands), float32."""
    import librosa

    signal, _ = librosa.load(str(audio_path), sr=SAMPLE_RATE, mono=True)
    signal = signal.astype(np.float32, copy=False)
    window = np.hanning(WINDOW).astype(np.float32)
    magnitude = np.abs(librosa.stft(signal, n_fft=WINDOW, hop_length=HOP, window=window, center=True,
                                    pad_mode='constant'))[: WINDOW // 2].astype(np.float32, copy=False)
    bands = (filterbank() @ magnitude).astype(np.float32, copy=False)
    return np.log10(1.0 + bands).astype(np.float32, copy=False).T


# --- Network ---------------------------------------------------------------------------------------------------

class ConvBlock(nn.Module):
    """Two 3x3 convolutions (ReLU then batch norm), then max pooling by 3 along frequency."""

    def __init__(self, channels_in: int, channels_out: int):
        super().__init__()
        self.conv1 = nn.Conv2d(channels_in, channels_out, 3, padding=1)
        self.norm1 = nn.BatchNorm2d(channels_out, eps=1e-3)
        self.conv2 = nn.Conv2d(channels_out, channels_out, 3, padding=1)
        self.norm2 = nn.BatchNorm2d(channels_out, eps=1e-3)

    def forward(self, x: torch.Tensor) -> torch.Tensor:  # (batch, channels, time, frequency)
        x = self.norm1(torch.relu(self.conv1(x)))
        x = self.norm2(torch.relu(self.conv2(x)))
        # Pool frequency by 3 with "same" output size: ceil(bands / 3). Zero padding split left/right, the extra
        # column on the right, as in the converted model the weights were validated with.
        bands = x.shape[-1]
        missing = max(0, ((bands + 2) // 3 - 1) * 3 + 3 - bands)
        if missing:
            x = nn.functional.pad(x, (missing // 2, missing - missing // 2))
        return nn.functional.max_pool2d(x, kernel_size=(1, 3), stride=(1, 3))


class FrameRNN(nn.Module):
    def __init__(self, bands: int):
        super().__init__()
        self.blocks = nn.ModuleList([ConvBlock(1, 32), ConvBlock(32, 64)])
        pooled = bands
        for _ in self.blocks:
            pooled = (pooled + 2) // 3
        width = 60
        self.recurrent = nn.ModuleList([
            nn.GRU(64 * pooled if layer == 0 else 2 * width, width, batch_first=True, bidirectional=True)
            for layer in range(3)])
        self.head = nn.Linear(2 * width, len(PITCHES))

    def forward(self, features: torch.Tensor) -> torch.Tensor:  # (batch, time, bands) -> (batch, time, classes)
        x = features.unsqueeze(1)
        for block in self.blocks:
            x = block(x)
        batch, channels, time, bands = x.shape
        x = x.permute(0, 2, 3, 1).reshape(batch, time, bands * channels)  # frequency-major, then channel
        for layer in self.recurrent:
            x, _ = layer(x)
        return torch.sigmoid(self.head(x))


def _checkpoint_name(name: str) -> str:
    """Our parameter name -> its name in the converted checkpoint."""
    parts = name.split('.')
    if parts[0] == 'blocks':
        slot = {'conv1': '0', 'norm1': '2', 'conv2': '3', 'norm2': '5'}[parts[2]]
        return '.'.join(['cnn_blocks', parts[1], slot, *parts[3:]])
    if parts[0] == 'recurrent':
        return '.'.join(['gru_layers', *parts[1:]])
    if parts[0] == 'head':
        return '.'.join(['output_layer', *parts[1:]])
    raise KeyError(name)


def load_model(weights: str | Path, bands: int | None = None) -> FrameRNN:
    """Build the network and load the trained weights (stored float64, used float32). Every tensor must match."""
    model = FrameRNN(len(filterbank()) if bands is None else bands)
    checkpoint = torch.load(str(weights), map_location='cpu', weights_only=True)
    stored = checkpoint.get('model_weights', checkpoint)
    ours = model.state_dict()
    wanted = {name: _checkpoint_name(name) for name in ours if not name.endswith('num_batches_tracked')}
    missing = sorted(source for source in wanted.values() if source not in stored)
    unused = sorted(set(stored) - set(wanted.values()))
    if missing or unused:
        raise ValueError(f'Poids ADTOF incompatibles : manquants {missing}, inattendus {unused}')
    model.load_state_dict({name: stored[source] for name, source in wanted.items()}, strict=False)
    return model.eval()


def activations(audio_path: str | Path, weights: str | Path) -> np.ndarray:
    """Per-frame class probabilities, shape (1, frames, 5), float32."""
    features = torch.from_numpy(spectrogram(audio_path)).float().unsqueeze(0)
    model = load_model(weights, bands=features.shape[-1])
    with torch.no_grad():
        return model(features).cpu().numpy()


# --- Peak picking ----------------------------------------------------------------------------------------------

def pick_onsets(curve: np.ndarray, threshold: float, fps: int = FRAMES_PER_SECOND) -> list[float]:
    """Onset times (s) in one activation curve.

    Subtract a local mean (100 ms before, 10 ms after), keep local maxima (20 ms before, 10 ms after) above the
    threshold, and merge maxima closer than 20 ms, keeping the strongest.
    """
    curve = np.asarray(curve, dtype=np.float32).reshape(-1)
    before, after = round(0.1 * fps), round(0.01 * fps)
    kernel = np.ones(before + 1 + after, dtype=np.float32)
    kernel /= kernel.size
    mean = np.convolve(np.pad(curve, (before, after), mode='edge'), kernel, mode='valid').astype(np.float32)
    salience = np.maximum(0.0, curve - mean)
    before, after = round(0.02 * fps), round(0.01 * fps)
    padded = np.pad(salience, (before, after), mode='edge')
    local_max = np.stack([padded[k:k + len(salience)] for k in range(before + 1 + after)]).max(axis=0)
    candidates = np.flatnonzero((salience >= local_max) & (salience >= threshold))
    merge = max(1, round(0.02 * fps))
    kept, group = [], []
    for index in candidates:
        if group and index - group[-1] > merge:
            kept.append(max(group, key=lambda i: salience[i]))
            group = []
        group.append(int(index))
    if group:
        kept.append(max(group, key=lambda i: salience[i]))
    return [i / float(fps) for i in kept]


def onsets(probabilities: np.ndarray, thresholds=THRESHOLDS) -> dict[int, list[float]]:
    """{GM pitch: onset times} for a (1, frames, 5) or (frames, 5) activation array."""
    frames = np.asarray(probabilities, dtype=np.float32)
    frames = frames[0] if frames.ndim == 3 else frames
    return {pitch: pick_onsets(frames[:, column], float(thresholds[column])) for column, pitch in enumerate(PITCHES)}


def to_midi(peaks: dict[int, list[float]], path: str | Path, velocity: int = 100, length: float = 0.1) -> None:
    import pretty_midi

    song = pretty_midi.PrettyMIDI()
    drums = pretty_midi.Instrument(program=1, is_drum=True)
    for pitch, times in peaks.items():
        drums.notes.extend(pretty_midi.Note(velocity=velocity, pitch=int(pitch), start=float(t), end=float(t + length))
                           for t in times)
    song.instruments.append(drums)
    song.write(str(path))
