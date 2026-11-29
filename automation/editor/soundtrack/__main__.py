"""CLI.

  python -m soundtrack setup                       # scrape Mixkit, download, analyse (about 5-10 min once)
  python -m soundtrack pick brief.json             # filter, score, rank -> top 3 with reasons
  python -m soundtrack cut brief.json <track-key>  # bar-aligned cut + gates -> library/out/<key>.wav
  python -m soundtrack choose brief.json <track-key> [--note "..."]   # log the human pick
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

from . import catalog, mixkit
from .analyze import analyze
from .brief import load as load_brief
from .checks import check_cut
from .cut import plan_cut, render_cut
from .match import shortlist
from .rank import rank

OUT_DIR = catalog.LIBRARY / "out"


def _find(tracks, key):
    for t in tracks:
        if t.key == key:
            return t
    sys.exit(f"unknown track {key!r}; run `python -m soundtrack setup` or check the catalog")


def cmd_setup(args) -> int:
    started = time.time()
    existing = catalog.load()
    if args.reanalyze:  # use after changing the analyser: drop cached measurements
        for t in existing:
            t.analysis = {}
    print("Scraping Mixkit listings...")
    fresh = mixkit.scrape()
    tracks = mixkit.merge(existing, fresh)
    # Keep the most-tagged tracks first so a capped setup still covers the common moods.
    tracks = sorted(tracks, key=lambda t: (-len(t.tags), int(t.id)))[: args.limit]
    print(f"  {len(tracks)} tracks in catalogue (limit {args.limit})")

    ok = 0
    for i, track in enumerate(tracks, 1):
        if not mixkit.download(track):
            continue
        if not track.analysis:
            try:
                track.analysis = analyze(track.path)
            except Exception as exc:  # one bad file must not stop the setup
                print(f"  ! analysis failed {track.key}: {exc}")
                continue
        ok += 1
        print(f"  [{i}/{len(tracks)}] {track.key}: {track.analysis['bpm']} BPM, "
              f"{track.analysis['duration_s']}s, LUFS {track.analysis['loudness']['integrated_lufs']}")
        catalog.save(tracks)  # save after each track so an interrupted setup resumes
    catalog.save(tracks)
    print(f"Ready: {ok} analysed tracks in {time.time() - started:.0f}s -> {catalog.CATALOG}")
    return 0


def cmd_pick(args) -> int:
    brief = load_brief(args.brief)
    tracks = [t for t in catalog.load() if t.analysis]
    if not tracks:
        sys.exit("catalogue is empty; run `python -m soundtrack setup` first")
    sl = shortlist(tracks, brief, n=3)
    result = rank(brief, sl, n=3)
    print(json.dumps({"brief": {"target_bpm": round(brief.target_bpm), "pace": round(brief.pace, 2)},
                      "ranked_by": result["method"], "picks": result["picks"],
                      "scores": {c["id"]: c["score"] for c in sl["picks"]},
                      "rejected_count": len(sl["rejected"])}, indent=2))
    return 0


def cmd_cut(args) -> int:
    brief = load_brief(args.brief)
    track = _find(catalog.load(), args.track)
    plan = plan_cut(track, brief, start_bar=args.start_bar)
    out = OUT_DIR / f"{track.key}.wav"
    render_cut(track, plan, out)
    report = check_cut(out, plan["bar_len_s"], source=track.path, start_s=plan["start_s"])
    print(json.dumps({"file": str(out), "plan": plan, "checks": report}, indent=2))
    return 0 if report["ok"] else 2


def cmd_choose(args) -> int:
    brief = load_brief(args.brief)
    _find(catalog.load(), args.track)  # validates the key
    entry = {"ts": time.strftime("%Y-%m-%dT%H:%M:%S"), "brief": json.loads(Path(args.brief).read_text(encoding="utf-8")),
             "chosen": args.track, "note": args.note or ""}
    catalog.CHOICES.parent.mkdir(parents=True, exist_ok=True)
    with catalog.CHOICES.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
    print(f"logged choice {args.track} ({brief.pace:.2f} cuts/s) -> {catalog.CHOICES}")
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="soundtrack")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("setup"); p.add_argument("--limit", type=int, default=40)
    p.add_argument("--reanalyze", action="store_true"); p.set_defaults(fn=cmd_setup)
    p = sub.add_parser("pick"); p.add_argument("brief"); p.set_defaults(fn=cmd_pick)
    p = sub.add_parser("cut"); p.add_argument("brief"); p.add_argument("track")
    p.add_argument("--start-bar", type=int, default=0); p.set_defaults(fn=cmd_cut)
    p = sub.add_parser("choose"); p.add_argument("brief"); p.add_argument("track")
    p.add_argument("--note", default=""); p.set_defaults(fn=cmd_choose)
    args = parser.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    raise SystemExit(main())
