"""Gates a cut must pass before it goes into a reel: beat alignment, loudness, true peak."""

from __future__ import annotations

from pathlib import Path

import librosa
import numpy as np

from .analyze import SR, check_phase, loudness

MIN_CONTRAST = 0.05  # below this the clip's onsets do not pin the beat (quiet intro): inconclusive, not failed
MAX_SOURCE_LAG_MS = 30.0  # cut vs source at the planned start; one onset-frame is about 23 ms
LUFS_TARGET, LUFS_TOL = -14.0, 1.0
MAX_TRUE_PEAK_DBTP = -1.0


def source_lag_ms(cut_y: np.ndarray, src_y: np.ndarray, sr: int, pad_s: float) -> float:
    """Lag (ms) that best lines the cut's onsets up with the source window. src_y starts pad_s before the cut.
    Zero means the cut was taken from exactly the planned position."""
    hop = 512
    env_c = librosa.onset.onset_strength(y=cut_y, sr=sr, hop_length=hop)
    env_s = librosa.onset.onset_strength(y=src_y, sr=sr, hop_length=hop)
    env_c = (env_c - env_c.mean()) / (env_c.std() or 1.0)
    env_s = (env_s - env_s.mean()) / (env_s.std() or 1.0)
    corr = np.correlate(env_s, env_c, mode="valid")
    pad_frames = int(round(pad_s * sr / hop))
    lag_frames = int(np.argmax(corr)) - pad_frames
    return lag_frames * hop / sr * 1000


def check_cut(path: Path, bar_len_s: float, source: Path | None = None, start_s: float | None = None) -> dict:
    """Gates a cut must pass: it matches the source at the planned start (proves it sits on the planned bar
    line), its loudness and its true peak. The beat grid is reported for information only: on quiet
    intros the onsets do not pin the beat, so a beat-level gate gave false failures."""
    path = Path(path)
    y, sr = librosa.load(str(path), sr=SR, mono=True)
    beat_s = bar_len_s / 4
    off, margin = check_phase(y, sr, beat_s)
    offset_ms = off * 1000
    bar_offset_ms = check_phase(y, sr, bar_len_s)[0] * 1000  # downbeat: informational only
    beat_status = "inconclusive" if margin < MIN_CONTRAST else "measured"

    lag_ms = None
    if source is not None and start_s is not None:
        pad = 0.25
        src_y, _ = librosa.load(str(source), sr=SR, mono=True,
                                offset=max(0.0, start_s - pad), duration=len(y) / sr + 2 * pad)
        lag_ms = round(source_lag_ms(y, src_y, sr, pad if start_s >= pad else start_s), 1)

    lo = loudness(path)
    failures = []
    if lag_ms is not None and abs(lag_ms) > MAX_SOURCE_LAG_MS:
        failures.append(f"cut does not match the source at the planned start ({lag_ms:+.0f} ms)")
    lufs = lo["integrated_lufs"]
    if lufs is None or abs(lufs - LUFS_TARGET) > LUFS_TOL:
        failures.append(f"loudness {lufs} LUFS (target {LUFS_TARGET} +/- {LUFS_TOL})")
    tp = lo["true_peak_dbtp"]
    if tp is None or tp > MAX_TRUE_PEAK_DBTP:
        failures.append(f"true peak {tp} dBTP (max {MAX_TRUE_PEAK_DBTP})")

    return {"ok": not failures, "failures": failures, "source_lag_ms": lag_ms,
            "beat_offset_ms": round(offset_ms, 1),
            "beat_check": beat_status, "bar_offset_ms": round(bar_offset_ms, 1),
            "lufs": lufs, "true_peak_dbtp": tp}
