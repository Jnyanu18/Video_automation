"""Cut a track to whole bars, fade it, and normalise loudness to -14 LUFS in two passes (measure, then apply)."""

from __future__ import annotations

import math
import subprocess
from pathlib import Path

from .analyze import loudness
from .catalog import Track

TARGET_LUFS, TARGET_TP, TARGET_LRA = -14.0, -1.5, 11.0


def plan_cut(track: Track, brief: Brief, start_bar: int = 0) -> dict:
    """Whole bars only: the cut starts on a bar line and ends on one, so the grid stays intact."""
    a = track.analysis
    bar = a["bar_len_s"]
    bars = math.ceil(brief.duration_s / bar)
    if start_bar + bars > a["bars"]:
        start_bar = max(0, a["bars"] - bars)
    start_s = a["first_beat_s"] + start_bar * bar
    length_s = bars * bar
    return {"start_bar": start_bar, "bars": bars, "start_s": round(start_s, 4),
            "length_s": round(length_s, 4), "bar_len_s": bar}


def _run(args: list[str]) -> None:
    subprocess.run(["ffmpeg", "-hide_banner", "-y", *args], check=True, capture_output=True)


def render_cut(track: Track, plan: dict, out_path: Path, fade_in_s: float = 0.25,
               fade_out_s: float = 1.5) -> Path:
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    length = plan["length_s"]
    fade_out_start = max(0.0, length - fade_out_s)
    fades = f"afade=t=in:st=0:d={fade_in_s},afade=t=out:st={fade_out_start:.4f}:d={fade_out_s}"
    cut_args = ["-ss", f"{plan['start_s']:.4f}", "-t", f"{length:.4f}", "-i", str(track.path)]

    # Pass 1: cut + fades, no loudness change; measure the result.
    raw = out_path.with_name(out_path.stem + ".pre.wav")
    _run([*cut_args, "-af", fades, "-ar", "48000", "-c:a", "pcm_s16le", str(raw)])
    m = loudness(raw)

    # Pass 2: apply the measured values so the gain is exact (single-pass loudnorm drifts on short clips).
    if m["integrated_lufs"] is not None and m["true_peak_dbtp"] is not None and m["lra"] is not None:
        norm = (f"loudnorm=I={TARGET_LUFS}:TP={TARGET_TP}:LRA={TARGET_LRA}:"
                f"measured_I={m['integrated_lufs']}:measured_LRA={m['lra']}:"
                f"measured_TP={m['true_peak_dbtp']}:measured_thresh={m['threshold_lufs']}:"
                f"offset=0")  # dynamic mode: may limit peaks to hit the target on sparse material
    else:
        norm = f"loudnorm=I={TARGET_LUFS}:TP={TARGET_TP}:LRA={TARGET_LRA}"
    _run(["-i", str(raw), "-af", norm, "-ar", "48000", "-c:a", "pcm_s16le", str(out_path)])
    raw.unlink(missing_ok=True)
    return out_path
