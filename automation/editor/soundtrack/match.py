"""Hard filters first (code), then a transparent score (code). Claude only ranks what survives (rank.py)."""

from __future__ import annotations

import math

from .brief import Brief
from .catalog import Track

# Brief moods are matched against track tags through these synonyms.
MOOD_SYNONYMS = {
    "exciting": {"energetic", "motivational", "electronic"},
    "bold": {"energetic", "motivational", "cinematic"},
    "premium": {"cinematic", "corporate", "calm"},
    "warm": {"uplifting", "happy", "calm"},
    "calm": {"calm", "peaceful", "lofi", "background"},
    "tense": {"dramatic", "dark", "cinematic"},
    "fun": {"happy", "energetic"},
}


def reject_reason(track: Track, brief: Brief) -> str | None:
    """Return why a track cannot be used at all, or None if it can."""
    a = track.analysis
    if not a:
        return "not analysed"
    if brief.voiceover and track.vocals is not False:
        return "voiceover brief needs an instrumental track (vocals not confirmed absent)"
    if not track.license:
        return "no licence recorded"
    bar = a["bar_len_s"]
    bars_needed = math.ceil(brief.duration_s / bar)
    if bars_needed > a["bars"]:
        return f"too short: needs {bars_needed} bars, track has {a['bars']}"
    return None


def score(track: Track, brief: Brief) -> tuple[float, list[str]]:
    """0..100. Returns the score and a plain-English reason for each part."""
    a = track.analysis
    reasons: list[str] = []
    total = 0.0

    # 1. Mood fit (40): brief moods vs track tags, with synonyms.
    if brief.moods:
        hits = 0
        tags = set(track.tags)
        for mood in brief.moods:
            wanted = MOOD_SYNONYMS.get(mood, {mood})
            if tags & wanted:
                hits += 1
        total += 40 * (hits / len(brief.moods))
        reasons.append(f"mood {hits}/{len(brief.moods)} matched on tags {sorted(tags)}")
    else:
        total += 20

    # 2. Energy fit (25): track's mean loudness-energy vs the brief's energy.
    gap = abs(a["mean_energy"] - brief.energy)
    total += 25 * max(0.0, 1 - gap / 0.5)
    reasons.append(f"energy {a['mean_energy']:.2f} vs brief {brief.energy:.2f}")

    # 3. Tempo fit (20): allow half/double time, pick the closest to the target.
    target = brief.target_bpm
    dev = min(abs(a["bpm"] * r - target) / target for r in (1.0, 2.0, 0.5))
    total += 20 * max(0.0, 1 - dev / 0.3)
    reasons.append(f"tempo {a['bpm']:.0f} BPM vs target {target:.0f}")

    # 4. Hook (15): a drop early in the track lands in the first seconds of the reel.
    if brief.strong_hook:
        drop = a.get("drop_bar")
        if drop is not None and drop <= 4:
            total += 15
            reasons.append(f"drop at bar {drop} (early hook)")
        elif drop is not None:
            total += 15 * max(0.0, 1 - (drop - 4) / 12)
            reasons.append(f"drop at bar {drop} (late for a strong hook)")
        else:
            reasons.append("no clear drop")
    else:
        total += 15

    return round(total, 1), reasons


def shortlist(tracks: list[Track], brief: Brief, n: int = 3) -> dict:
    """Return the top candidates plus every rejection, so nothing is silently dropped."""
    kept, rejected = [], []
    for track in tracks:
        why = reject_reason(track, brief)
        if why:
            rejected.append({"id": track.key, "reason": why})
            continue
        s, reasons = score(track, brief)
        kept.append({"id": track.key, "score": s, "reasons": reasons,
                     "tags": track.tags, "bpm": track.analysis["bpm"],
                     "mean_energy": track.analysis["mean_energy"],
                     "drop_bar": track.analysis.get("drop_bar"),
                     "duration_s": track.analysis["duration_s"],
                     "license": track.license})
    kept.sort(key=lambda c: c["score"], reverse=True)
    return {"candidates": kept[: max(n, 12)], "picks": kept[:n], "rejected": rejected}
