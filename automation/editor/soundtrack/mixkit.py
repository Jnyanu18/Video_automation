"""Mixkit source: scrape public listing pages for track ids + mood/genre tags, then download the MP3s.

Mixkit Stock Music Free License: commercial use, no attribution, no account. Read the terms at
https://mixkit.co/terms/ before a paid client job. Re-run `python -m soundtrack setup` to refresh.
"""

from __future__ import annotations

import re
import urllib.request
from pathlib import Path

from .catalog import Track

LICENSE = "Mixkit Stock Music Free License (commercial use, no attribution)"
BASE = "https://mixkit.co/free-stock-music/"
USER_AGENT = "Mozilla/5.0"

# Listing page slug -> tag applied to every track found on it. Empty slug = the main listing.
PAGES = {
    "": "music",
    "mood/energetic": "energetic",
    "mood/uplifting": "uplifting",
    "mood/motivating": "motivating",
    "mood/dramatic": "dramatic",
    "mood/happy": "happy",
    "mood/calm": "calm",
    "mood/peaceful": "peaceful",
    "mood/dark": "dark",
    "cinematic": "cinematic",
    "corporate-music": "corporate",
    "electronic": "electronic",
    "lo-fi-beats": "lofi",
    "tag/trailer": "trailer",
    "tag/background": "background",
    "tag/corporate": "corporate",
    "tag/motivational": "motivational",
    "tag/intro": "intro",
}

_ID_RE = re.compile(r"assets\.mixkit\.co/music/(\d+)/\1\.mp3")


def _get(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return resp.read()


def mp3_url(track_id: str) -> str:
    return f"https://assets.mixkit.co/music/{track_id}/{track_id}.mp3"


def scrape(pages: dict[str, str] = PAGES) -> list[Track]:
    """Collect every track id listed on the given pages, merging the tags from each page."""
    tags: dict[str, set[str]] = {}
    for slug, tag in pages.items():
        try:
            html = _get(BASE + (slug + "/" if slug else "")).decode("utf-8", "replace")
        except OSError as exc:  # network hiccup: skip this page, keep the rest
            print(f"  ! skipped {slug or 'listing'}: {exc}")
            continue
        for track_id in set(m.group(1) for m in _ID_RE.finditer(html)):
            tags.setdefault(track_id, set()).add(tag)

    return [
        Track(id=tid, source="mixkit", url=mp3_url(tid), license=LICENSE,
              tags=sorted(found), file=f"tracks/mixkit-{tid}.mp3")
        for tid, found in sorted(tags.items(), key=lambda kv: int(kv[0]))
    ]


def download(track: Track) -> bool:
    """Download the MP3 if missing. Returns True when the file is present afterwards."""
    dest: Path = track.path
    if dest.exists() and dest.stat().st_size > 50_000:
        return True
    dest.parent.mkdir(parents=True, exist_ok=True)
    try:
        data = _get(track.url)
    except OSError as exc:
        print(f"  ! download failed {track.key}: {exc}")
        return False
    if len(data) < 50_000:
        print(f"  ! {track.key} is suspiciously small ({len(data)} bytes); skipped")
        return False
    dest.write_bytes(data)
    return True


def merge(existing: list[Track], fresh: list[Track]) -> list[Track]:
    """Keep analysis already computed for known tracks; refresh tags and urls from the listing."""
    by_key = {t.key: t for t in existing}
    for track in fresh:
        old = by_key.get(track.key)
        if old is not None:
            old.tags = track.tags
            old.url = track.url
        else:
            by_key[track.key] = track
    return sorted(by_key.values(), key=lambda t: (t.source, int(t.id)))


