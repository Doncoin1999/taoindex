"""A simple, transparent mood score for Bittensor posts on X.

Each post scores between -1 (only bearish words) and +1 (only bullish words), from a short word
list. The day's mood is the average over the posts, weighted by the log of their views, so one
viral post does not decide it. It is crude on purpose: anyone can read the word lists and check it.
"""
from __future__ import annotations

import csv
import math
import re
from datetime import date
from pathlib import Path

BULLISH = {
    "bull", "bullish", "moon", "mooning", "pump", "pumping", "buy", "buying", "bought", "long", "longs",
    "breakout", "ath", "undervalued", "cheap", "accumulate", "accumulating", "rally", "rallying", "green",
    "strong", "strength", "growth", "adoption", "uptrend", "higher", "bottom", "bottomed", "rebound",
    "recovery", "launch", "launched", "partnership", "milestone", "record", "surge", "surging", "gains",
    "outperform", "outperforming", "opportunity", "conviction", "excited", "bid", "upside",
}
BEARISH = {
    "bear", "bearish", "dump", "dumping", "sell", "selling", "sold", "short", "shorts", "crash", "crashing",
    "rug", "rugged", "scam", "red", "capitulation", "fear", "rekt", "dead", "overvalued", "exit", "liquidated",
    "liquidation", "bleed", "bleeding", "downtrend", "lower", "weak", "weakness", "collapse", "plunge",
    "plunging", "losses", "underperform", "underperforming", "worried", "concern", "risk", "risky", "hack",
    "exploit", "downside", "panic",
}
_WORD = re.compile(r"[a-z]+")


def post_mood(text: str) -> float | None:
    words = _WORD.findall((text or "").lower())
    pos = sum(w in BULLISH for w in words)
    neg = sum(w in BEARISH for w in words)
    if pos + neg == 0:
        return None
    return (pos - neg) / (pos + neg)


def day_mood(posts: list[dict], views_of) -> tuple[int, float | None]:
    """Average mood of the posts that carry any mood words, weighted by log views."""
    total = weight = 0.0
    n = 0
    for p in posts:
        m = post_mood(p.get("text", ""))
        if m is None:
            continue
        w = math.log1p(max(0, views_of(p)[0])) or 1.0
        total += w * m
        weight += w
        n += 1
    return n, (total / weight if weight else None)


def upsert(path: Path, day: date, posts: int, mood: float) -> None:
    rows = {}
    try:
        with open(path, newline="", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                rows[r["date"]] = r
    except FileNotFoundError:
        pass
    rows[day.isoformat()] = {"date": day.isoformat(), "posts": str(posts), "mood": f"{mood:.4f}"}
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["date", "posts", "mood"], lineterminator="\n")
        w.writeheader()
        for k in sorted(rows)[-800:]:
            w.writerow(rows[k])
