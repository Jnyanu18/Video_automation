"""Soundtrack pipeline: pick a real licensed track for a reel and cut it to bar lines.

Flow: setup (catalog + download + analyse) -> pick (filter, score, rank) -> cut (bar-aligned, loudness-normalised) -> check.
Music is never synthesised here; every track is a produced, licensed file.
"""
