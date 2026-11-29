"""Measure a track: tempo, bar grid, energy per bar, drop position, loudness. No models, no guessing by ear."""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

import librosa
import numpy as np

SR = 22050
BEATS_PER_BAR = 4  # 4/4 assumed; Mixkit pop/cinematic/corporate tracks are overwhelmingly 4/4


def _onset_env(y: np.ndarray, sr: int):
    env = librosa.onset.onset_strength(y=y, sr=sr)
    times = librosa.frames_to_time(np.arange(len(env)), sr=sr)
    return env, times


def _comb_score(env, times, bar_len: float, phases: np.ndarray, n_bars: int) -> np.ndarray:
    """Mean onset strength on bar lines for each candidate phase (seconds into the first bar)."""
    bars = np.arange(n_bars) * bar_len
    pts = phases[:, None] + bars[None, :]
    return np.interp(pts, times, env).mean(axis=1)


def find_grid(y: np.ndarray, sr: int, bpm_guess: float, duration: float) -> tuple[float, float, float]:
    """Find the tempo and bar-line phase whose bar lines land on the strongest onsets of the whole track.

    Beat trackers return beats quantised to the hop and can wander on produced music, which put bar
    lines about 100 ms off the kick. Searching tempo and phase directly against the onset envelope
    over the full track is steadier. Returns (bpm, bar_len_s, first_bar_s)."""
    env, times = _onset_env(y, sr)
    best = (-1.0, bpm_guess, 0.0)
    for bpm in np.arange(bpm_guess * 0.96, bpm_guess * 1.04 + 1e-9, 0.02):
        bar_len = BEATS_PER_BAR * 60.0 / bpm
        n_bars = max(1, int((duration - bar_len) // bar_len))
        phases = np.arange(0.0, bar_len, 0.005)
        scores = _comb_score(env, times, bar_len, phases, n_bars)
        i = int(np.argmax(scores))
        if scores[i] > best[0]:
            best = (float(scores[i]), float(bpm), float(phases[i]))
    _, bpm, phase = best
    return bpm, BEATS_PER_BAR * 60.0 / bpm, phase


def check_phase(y: np.ndarray, sr: int, period_s: float) -> tuple[float, float]:
    """(offset_s, margin) for a clip whose first grid line is at t=0. offset_s is within half a period;
    near zero means on the beat. margin is how much stronger the best position is than t=0, as a fraction
    (near 0 means the onsets do not tell positions apart, e.g. a quiet intro, so the result is inconclusive).
    Pass the beat period, not the bar: a bar-level search can lock onto a half-bar shift when a kick repeats
    every two beats, and that shift is still on the beat."""
    env, times = _onset_env(y, sr)
    duration = len(y) / sr
    n = max(1, int((duration - period_s) // period_s))
    phases = np.arange(-period_s / 2, period_s / 2, 0.001)
    scores = _comb_score(env, times, period_s, phases, n)
    best = int(np.argmax(scores))
    at_zero = float(np.interp(0.0, phases, scores))
    margin = (float(scores[best]) - at_zero) / max(float(scores[best]), 1e-9)
    return float(phases[best]), margin


def analyze(path: Path) -> dict:
    y, sr = librosa.load(str(path), sr=SR, mono=True)
    duration = len(y) / sr

    tempo, _ = librosa.beat.beat_track(y=y, sr=sr)
    guess = float(np.atleast_1d(tempo)[0])
    bpm, bar_len, first_beat = find_grid(y, sr, guess, duration)
    while first_beat < 0:  # keep bar lines at t >= 0 so cuts never seek to a negative time
        first_beat += bar_len

    # Per-bar loudness from frame RMS, normalised 0..1 across the track.
    rms = librosa.feature.rms(y=y)[0]
    frame_times = librosa.frames_to_time(np.arange(len(rms)), sr=sr)
    n_bars = int((duration - first_beat) // bar_len)
    raw = []
    for k in range(n_bars):
        lo, hi = first_beat + k * bar_len, first_beat + (k + 1) * bar_len
        mask = (frame_times >= lo) & (frame_times < hi)
        raw.append(float(np.mean(rms[mask])) if mask.any() else 0.0)
    db = 20 * np.log10(np.maximum(np.array(raw), 1e-6))
    span = (db.max() - db.min()) or 1.0
    energy = np.round((db - db.min()) / span, 3) if n_bars else np.array([])

    # Drop = first bar that reaches 80% of the track's peak energy, after the opening two bars.
    drop_bar = None
    for i in range(2, len(energy)):
        if energy[i] >= 0.8:
            drop_bar = i
            break

    return {
        "bpm": round(bpm, 2),
        "bar_len_s": round(bar_len, 4),
        "first_beat_s": round(first_beat, 4),
        "duration_s": round(duration, 2),
        "bars": n_bars,
        "energy_by_bar": [float(e) for e in energy],
        "mean_energy": round(float(np.mean(energy)), 3) if n_bars else 0.0,
        "drop_bar": drop_bar,
        "loudness": loudness(path),
    }


_I_RE = re.compile(r"Integrated loudness:\s*\n\s*I:\s+(-?[\d.]+)\s+LUFS\s*\n\s*Threshold:\s+(-?[\d.]+)\s+LUFS")
_LRA_RE = re.compile(r"Loudness range:\s*\n\s*LRA:\s+(-?[\d.]+)\s+LU")
_TP_RE = re.compile(r"True peak:\s*\n\s*Peak:\s+(-?[\d.]+)\s+dBFS")


def loudness(path: Path) -> dict:
    """EBU R128 integrated loudness, loudness range, threshold and true peak, measured by ffmpeg."""
    proc = subprocess.run(
        ["ffmpeg", "-hide_banner", "-nostats", "-i", str(path),
         "-af", "ebur128=peak=true", "-f", "null", "-"],
        capture_output=True, text=True,
    )
    err = proc.stderr
    summary = err[err.rfind("Summary:"):] if "Summary:" in err else err
    i_match = _I_RE.search(summary)
    lra_match, tp_match = _LRA_RE.search(summary), _TP_RE.search(summary)
    return {
        "integrated_lufs": float(i_match.group(1)) if i_match else None,
        "threshold_lufs": float(i_match.group(2)) if i_match else None,
        "lra": float(lra_match.group(1)) if lra_match else None,
        "true_peak_dbtp": float(tp_match.group(1)) if tp_match else None,
    }
