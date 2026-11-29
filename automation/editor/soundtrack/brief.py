"""The reel brief: what the music has to do. Built from the storyboard or typed by hand as JSON."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class Brief:
    duration_s: float
    shots: int
    voiceover: bool = False
    moods: list[str] = field(default_factory=list)  # e.g. ["energetic", "uplifting"]
    energy: float = 0.6  # 0 calm .. 1 intense
    strong_hook: bool = True  # the first 2 seconds must grab

    @property
    def pace(self) -> float:
        """Cuts per second."""
        return self.shots / self.duration_s

    @property
    def target_bpm(self) -> float:
        """One cut per bar at tempo T gives pace = T/240, so T = pace * 240, kept in a sane range."""
        return min(170.0, max(80.0, self.pace * 240.0))


def load(path: Path) -> Brief:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return Brief(
        duration_s=float(data["duration_s"]),
        shots=int(data["shots"]),
        voiceover=bool(data.get("voiceover", False)),
        moods=[m.lower() for m in data.get("moods", [])],
        energy=float(data.get("energy", 0.6)),
        strong_hook=bool(data.get("strong_hook", True)),
    )
