"""Track catalog: one JSON file (library/catalog.json) holding every track's tags, licence and analysis."""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent
# The tracks are licensed for use, not for redistribution, so they never live in git. A server points this at a
# private folder (EDITOR_SOUNDTRACK_DIR, e.g. a volume); a local checkout uses the library folder beside this file.
LIBRARY = Path(os.environ["EDITOR_SOUNDTRACK_DIR"]) if os.environ.get("EDITOR_SOUNDTRACK_DIR") else ROOT / "library"
CATALOG = LIBRARY / "catalog.json"
CHOICES = LIBRARY / "choices.jsonl"


@dataclass
class Track:
    id: str
    source: str
    url: str
    license: str
    tags: list[str] = field(default_factory=list)
    vocals: bool | None = None  # None = unknown; voiceover briefs require an explicit False
    file: str = ""  # path relative to library/
    analysis: dict = field(default_factory=dict)

    @property
    def key(self) -> str:
        return f"{self.source}-{self.id}"

    @property
    def path(self) -> Path:
        return LIBRARY / self.file


def load(path: Path = CATALOG) -> list[Track]:
    if not path.exists():
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    return [Track(**item) for item in data["tracks"]]


def save(tracks: list[Track], path: Path = CATALOG) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {"tracks": [asdict(t) for t in tracks]}
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
