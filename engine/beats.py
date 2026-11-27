"""Listen to the song: beats, strong beats, loudness and frequency bands, sampled at the video frame rate."""
from __future__ import annotations

import os
import subprocess

import numpy as np

SR = 22050
HOP = 512
NFFT = 1024
BANDS = 32


def _decode(path):
    ffmpeg = os.getenv("FFMPEG_PATH", "ffmpeg")
    p = subprocess.run([ffmpeg, "-nostdin", "-v", "error", "-i", path, "-f", "f32le", "-ac", "1", "-ar", str(SR), "-"],
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if p.returncode != 0:
        raise RuntimeError("Couldn't read the audio: " + p.stderr.decode(errors="ignore")[-200:])
    return np.frombuffer(p.stdout, dtype=np.float32)


def _peaks(env, fps, min_gap, k):
    """Local maxima above a moving threshold (mean + k·std over ~1.5 s)."""
    win = max(3, int(fps * 1.5))
    pad = np.pad(env, (win // 2, win - win // 2 - 1), mode="edge")
    csum = np.cumsum(np.insert(pad, 0, 0.0))
    csum2 = np.cumsum(np.insert(pad * pad, 0, 0.0))
    mean = (csum[win:] - csum[:-win]) / win
    std = np.sqrt(np.maximum(0, (csum2[win:] - csum2[:-win]) / win - mean ** 2))
    thr = mean + k * std
    out, last = [], -1e9
    gap = int(min_gap * fps)
    for i in range(1, len(env) - 1):
        if env[i] > thr[i] and env[i] >= env[i - 1] and env[i] >= env[i + 1] and i - last >= gap:
            out.append(i)
            last = i
    return np.array(out, dtype=int)


def analyze(path, fps=30):
    y = _decode(path)
    if len(y) < NFFT * 2:
        n = max(1, int(len(y) / SR * fps))
        z = np.zeros(n, np.float32)
        return {"fps": fps, "loud": z, "bands": np.zeros((n, BANDS), np.float32), "beats": [], "strong": [],
                "pulse": z, "duration": len(y) / SR}
    n_frames = 1 + (len(y) - NFFT) // HOP
    win = np.hanning(NFFT).astype(np.float32)
    edges = np.unique(np.geomspace(2, NFFT // 2, BANDS + 1).astype(int))
    flux = np.zeros(n_frames, np.float32)
    rms = np.zeros(n_frames, np.float32)
    bands = np.zeros((n_frames, len(edges) - 1), np.float32)
    prev = None
    for s0 in range(0, n_frames, 2048):  # chunked to keep memory low
        idx = np.arange(s0, min(n_frames, s0 + 2048))
        frames = np.stack([y[i * HOP:i * HOP + NFFT] for i in idx]) * win
        mag = np.abs(np.fft.rfft(frames, axis=1)).astype(np.float32)
        lm = np.log1p(mag * 10)
        if prev is None:
            prev = lm[:1]
        d = np.diff(np.vstack([prev, lm]), axis=0)
        flux[idx] = np.maximum(d, 0)[:, 2:200].sum(axis=1)   # onsets, mostly low/mid range
        prev = lm[-1:]
        rms[idx] = np.sqrt((frames ** 2).mean(axis=1))
        for b in range(len(edges) - 1):
            bands[idx, b] = mag[:, edges[b]:edges[b + 1]].mean(axis=1)

    afps = SR / HOP
    t_a = np.arange(n_frames) / afps
    dur = len(y) / SR
    n_v = int(dur * fps) + 1
    t_v = np.arange(n_v) / fps

    def norm(a):
        hi = np.percentile(a, 98) or 1.0
        return np.clip(a / hi, 0, 1)

    loud = np.interp(t_v, t_a, norm(rms)).astype(np.float32)
    loud = np.convolve(loud, np.ones(4) / 4, mode="same").astype(np.float32)
    bnorm = np.log1p(bands)
    bnorm = bnorm / (np.percentile(bnorm, 98, axis=0) + 1e-6)
    bands_v = np.stack([np.interp(t_v, t_a, np.clip(bnorm[:, b], 0, 1)) for b in range(bnorm.shape[1])], axis=1)

    onset = norm(flux)
    beat_idx = _peaks(onset, afps, 0.28, 0.5)
    beats = [float(t_a[i]) for i in beat_idx]
    strength = onset[beat_idx] if len(beat_idx) else np.array([])
    strong = []
    if len(strength):
        cut = np.percentile(strength, 75)
        last = -9
        for t, s in zip(beats, strength):
            if s >= cut and t - last >= 0.45:
                strong.append(t)
                last = t
    # "pulse": jumps to 1 on each strong beat and decays — drives flashes, bursts, speed-ups
    pulse = np.zeros(n_v, np.float32)
    for b in strong:
        i0 = int(b * fps)
        k = np.arange(0, int(0.5 * fps))
        j = i0 + k
        j = j[j < n_v]
        pulse[j] = np.maximum(pulse[j], np.exp(-k[:len(j)] / (0.12 * fps)))
    return {"fps": fps, "loud": loud, "bands": bands_v.astype(np.float32), "beats": beats, "strong": strong,
            "pulse": pulse, "duration": dur}


def nearest(beats, t, before=0.5, after=0.35):
    """Nearest beat to t within the window, else t."""
    best, bd = t, 1e9
    for b in beats:
        if t - before <= b <= t + after and abs(b - t) < bd:
            best, bd = b, abs(b - t)
    return best
