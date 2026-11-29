# Soundtrack: pick and cut a real licensed track for a reel

Real, produced tracks only. Nothing here synthesises music. Claude ranks the shortlist from measured data; it never hears the audio, and a person makes the final choice.

## Setup (about 10 minutes, once)

```
cd automation/editor
python -m soundtrack setup            # scrape Mixkit, download 40 tracks, analyse each (about 5-10 min)
python -m pytest soundtrack/tests -q  # 9 tests, a few seconds
```

Requirements: Python with `librosa`, `numpy`, `soundfile`, and `ffmpeg` on PATH. Optional: `ANTHROPIC_API_KEY` for Claude ranking (without it, the code score ranks and the output says so).

## Use

1. Write a brief (`brief.json`):
   ```json
   {"duration_s": 30, "shots": 9, "voiceover": false,
    "moods": ["energetic", "uplifting"], "energy": 0.7, "strong_hook": true}
   ```
2. Shortlist: `python -m soundtrack pick brief.json` returns the top 3 with a reason for each.
3. Cut the chosen track to whole bars, normalised to -14 LUFS, and run the gates:
   `python -m soundtrack cut brief.json mixkit-51` writes `library/out/mixkit-51.wav`. Exit code 2 means a gate failed.
4. Log the human pick: `python -m soundtrack choose brief.json mixkit-51 --note "good drop"`.

## What each step does

| Step | How | Why |
|---|---|---|
| Analyse | Grid search over tempo and bar phase against the whole track's onset strength; per-bar energy; drop position; EBU R128 loudness and true peak (ffmpeg) | A beat tracker drifted about 100 ms on produced music; a whole-track search does not |
| Filter | Code: voiceover needs vocals confirmed absent; the track must hold the whole reel in whole bars; a licence must be recorded | Hard rules are not for a model to decide |
| Score | Code, 0–100: mood 40, energy 25, tempo 20 (half and double time allowed), early drop 15 | Transparent and testable |
| Rank | Claude (if a key is set) gets the brief and the candidates' data and returns the top 3 with reasons; falls back to the score | Claude judges the data, not the sound |
| Cut | Starts and ends on bar lines; fades; two-pass loudnorm to -14 LUFS, true peak at most -1.5 dBTP | Stays on the grid; consistent loudness |
| Gate | The cut must match the source at its planned start (lag within 30 ms); loudness within 1 LU of -14; true peak at most -1 dBTP | Proves the cut sits on the planned bar line and meets the broadcast-style level |

Beat alignment inside the cut is reported but does not gate: on quiet intros the onsets do not pin the beat, which gave false failures.

## Files

- `library/catalog.json`: every track with its tags, licence and measurements (committed)
- `library/tracks/`: downloaded MP3s (git-ignored, rebuilt by `setup`)
- `library/out/`: rendered cuts (git-ignored)
- `library/choices.jsonl`: human choices (committed; these become examples for better ranking later)

## Licence

Mixkit Stock Music Free License: commercial use, no attribution, no account. Read [mixkit.co/terms](https://mixkit.co/terms/) before a paid client job. For a paid library (for example Epidemic Sound's API), add a second source module next to `mixkit.py`; the rest of the pipeline is source-agnostic.
