"""Claude ranks the shortlist from data only (it cannot hear the tracks). Falls back to the code score without a key."""

from __future__ import annotations

import json
import os
import re

from .brief import Brief

DEFAULT_MODEL = "claude-opus-5-5"

SYSTEM = (
    "You are a music supervisor for short marketing reels. You cannot hear the tracks; you only see "
    "their measured data (BPM, energy curve summary, drop position, tags, deterministic score). "
    "Pick the best tracks for the brief. Prefer a track whose drop lands early for a strong hook, whose "
    "energy matches the brief's energy, and whose mood tags fit. Never invent data. Reply with JSON only: "
    '{"picks":[{"id":"...","reason":"one line"}]}'
)


def _payload(brief: Brief, candidates: list[dict], n: int) -> str:
    rows = [
        {k: c[k] for k in ("id", "score", "tags", "bpm", "mean_energy", "drop_bar", "duration_s", "reasons")}
        for c in candidates
    ]
    brief_view = {
        "duration_s": brief.duration_s, "shots": brief.shots, "pace_cuts_per_s": round(brief.pace, 2),
        "voiceover": brief.voiceover, "moods": brief.moods, "energy": brief.energy,
        "strong_hook": brief.strong_hook,
    }
    return (f"Brief: {json.dumps(brief_view)}\nCandidates: {json.dumps(rows)}\n"
            f"Pick the best {n}. Only use ids from the candidates.")


def llm_rank(brief: Brief, candidates: list[dict], n: int = 3, model: str | None = None) -> list[dict] | None:
    """Return [{id, reason}] from Claude, or None if no key, no SDK, or the reply is unusable."""
    if not os.environ.get("ANTHROPIC_API_KEY"):
        return None
    try:
        import anthropic
    except ImportError:
        return None
    client = anthropic.Anthropic()
    msg = client.messages.create(
        model=model or os.environ.get("SOUNDTRACK_LLM_MODEL", DEFAULT_MODEL),
        max_tokens=800,
        system=SYSTEM,
        messages=[{"role": "user", "content": _payload(brief, candidates, n)}],
    )
    text = "".join(block.text for block in msg.content if getattr(block, "type", "") == "text")
    match = re.search(r"\{.*\}", text, re.S)
    if not match:
        return None
    try:
        picks = json.loads(match.group(0))["picks"]
    except (ValueError, KeyError):
        return None
    valid = {c["id"] for c in candidates}
    return [p for p in picks if p.get("id") in valid][:n] or None


def rank(brief: Brief, shortlist: dict, n: int = 3) -> dict:
    """Combine: LLM picks when available, otherwise the code score. Always says which one ran."""
    llm = llm_rank(brief, shortlist["candidates"], n)
    if llm:
        return {"method": "claude", "picks": llm}
    return {"method": "score", "picks": [{"id": c["id"], "reason": "; ".join(c["reasons"])}
                                         for c in shortlist["picks"]]}
