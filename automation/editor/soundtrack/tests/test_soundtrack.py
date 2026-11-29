"""Tests use synthetic click tracks (test fixtures only, never shipped as music)."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import numpy as np
import pytest
import soundfile as sf

from soundtrack import catalog
from soundtrack.analyze import SR, find_grid
from soundtrack.brief import Brief
from soundtrack.catalog import Track
from soundtrack.checks import check_cut
from soundtrack.cut import plan_cut, render_cut
from soundtrack.match import reject_reason, shortlist
from soundtrack.rank import llm_rank


def click_track(path: Path, bpm: float, bars: int, offset_s: float, seconds: float | None = None) -> Path:
    """Kick on every beat on a steady grid starting at offset_s. The bar's first beat is accented,
    as real music is, so the downbeat is identifiable (a uniform click has no downbeat)."""
    beat = 60.0 / bpm
    total = seconds or (offset_s + bars * 4 * beat + 1.0)
    y = np.zeros(int(total * SR), dtype=np.float32)
    t = np.arange(int(0.25 * SR)) / SR
    kick = (np.sin(2 * np.pi * 60 * t) * np.exp(-t * 25)).astype(np.float32)
    k = 0
    while offset_s + k * beat < total - 0.3:
        i = int((offset_s + k * beat) * SR)
        amp = 1.0 if k % 4 == 0 else 0.4
        y[i:i + len(kick)] += amp * kick[: len(y) - i]
        k += 1
    # A steady pad so the level is close to a produced track's (kicks alone are too sparse to reach -14 LUFS).
    pad = 0.3 * np.sin(2 * np.pi * 220 * np.arange(len(y)) / SR) * (np.sin(2 * np.pi * 0.5 * np.arange(len(y)) / SR) ** 2)
    y = y + pad.astype(np.float32)
    y = 0.8 * y / max(1e-6, float(np.abs(y).max()))
    sf.write(path, y, SR, subtype="PCM_16")
    return path


def test_find_grid_recovers_tempo_and_phase(tmp_path):
    path = click_track(tmp_path / "click.wav", bpm=120, bars=24, offset_s=0.3)
    y, sr = sf_load(path)
    bpm, bar_len, first_bar = find_grid(y, sr, bpm_guess=118, duration=len(y) / sr)
    assert bpm == pytest.approx(120, abs=0.5)
    assert bar_len == pytest.approx(2.0, abs=0.01)
    phase_err = ((first_bar - 0.3 + bar_len / 2) % bar_len) - bar_len / 2  # wrapped to one bar
    assert abs(phase_err) < 0.03


def sf_load(path):
    import librosa
    y, sr = librosa.load(str(path), sr=SR, mono=True)
    return y, sr


def make_track(**over) -> Track:
    base = dict(id="1", source="test", url="x", license="test", tags=["energetic"], vocals=False,
                file="tracks/x.mp3", analysis={"bpm": 120.0, "bar_len_s": 2.0, "first_beat_s": 0.0,
                                               "duration_s": 60.0, "bars": 30, "energy_by_bar": [0.5] * 30,
                                               "mean_energy": 0.5, "drop_bar": 2})
    base.update(over)
    return Track(**base)


def test_brief_pace_and_target_tempo():
    b = Brief(duration_s=30, shots=9)
    assert b.pace == pytest.approx(0.3)
    assert b.target_bpm == 80  # clamped to the sane floor


def test_voiceover_rejects_unknown_vocals():
    t = make_track(vocals=None)
    assert "voiceover" in reject_reason(t, Brief(duration_s=20, shots=8, voiceover=True))


def test_too_short_track_rejected():
    t = make_track()
    assert "too short" in reject_reason(t, Brief(duration_s=120, shots=10))


def test_shortlist_ranks_mood_match_first():
    good = make_track(id="2", tags=["energetic", "uplifting"])
    bad = make_track(id="3", tags=["calm"])
    b = Brief(duration_s=20, shots=8, moods=["energetic"], energy=0.5)
    out = shortlist([bad, good], b, n=2)
    assert out["picks"][0]["id"] == "test-2"
    assert out["rejected"] == []


def test_plan_cut_is_whole_bars():
    t = make_track()
    plan = plan_cut(t, Brief(duration_s=20, shots=8), start_bar=0)
    assert plan["bars"] == 10
    assert plan["length_s"] == pytest.approx(20.0)


def test_llm_rank_without_key_returns_none(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    assert llm_rank(Brief(duration_s=20, shots=8), [{"id": "a"}]) is None


def test_catalog_round_trip(tmp_path):
    p = tmp_path / "catalog.json"
    catalog.save([make_track()], p)
    loaded = catalog.load(p)
    assert loaded[0].key == "test-1"
    assert json.loads(p.read_text())["tracks"][0]["tags"] == ["energetic"]


@pytest.mark.skipif(subprocess.run(["ffmpeg", "-version"], capture_output=True).returncode != 0,
                    reason="ffmpeg not installed")
def test_cut_and_gates_pass_on_clean_click_track(tmp_path):
    src = click_track(tmp_path / "src.wav", bpm=120, bars=40, offset_s=0.0)
    # bar 2 of a 120 BPM track starts at 4.0 s; cut 8 bars (16 s) from there
    t = make_track(file=str(src), analysis={"bpm": 120.0, "bar_len_s": 2.0, "first_beat_s": 0.0,
                                            "duration_s": 80.0, "bars": 40})
    plan = {"start_bar": 2, "bars": 8, "start_s": 4.0, "length_s": 16.0, "bar_len_s": 2.0}
    out = render_cut(t, plan, tmp_path / "cut.wav")
    report = check_cut(out, plan["bar_len_s"], source=src, start_s=plan["start_s"])
    assert report["source_lag_ms"] is not None and abs(report["source_lag_ms"]) <= 30
    assert report["lufs"] == pytest.approx(-14, abs=1.0)
    assert report["true_peak_dbtp"] <= -1.0
