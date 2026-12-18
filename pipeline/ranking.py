"""Which posts qualify, how they are scored and how the final four are picked."""
from __future__ import annotations

import re
from datetime import datetime, timedelta

import config
from xsources import parse_time

# A post must clearly be about Bittensor.
STRONG = re.compile(r"(?i)(\bbittensor\b|\bsubtensor\b|\bopentensor\b|\$tao\b|#tao\b|\bd-?tao\b|\btaostats\b)")
WEAK = re.compile(r"(?i)\btao\b")
CONTEXT = re.compile(
    r"(?i)(\bsubnets?\b|\bsn\d{1,3}\b|\bvalidators?\b|\bminers?\b|\bemissions?\b|\balpha tokens?\b|\bhalving\b|\bstak(e|ing)\b)"
)
SPAMMY = re.compile(r"(?i)(\bgiveaway\b|\bairdrop\b|\bclaim (now|your)\b|\bfree tokens?\b|\bdm me\b|\bpresale\b|\b100x\b)")
URL = re.compile(r"https?://\S+")


def is_relevant(text: str) -> bool:
    return bool(STRONG.search(text)) or (bool(WEAK.search(text)) and bool(CONTEXT.search(text)))


def is_spammy(text: str) -> bool:
    return bool(SPAMMY.search(text))


def engagement(m: dict) -> int:
    return sum(int(m.get(k) or 0) for k in ("likes", "reposts", "replies", "quotes"))


def views_of(p: dict) -> tuple[int, bool]:
    """Return (views, estimated). Estimates from likes when the source gave no view count."""
    v = p["metrics"].get("views")
    if v:
        return int(v), False
    return int((p["metrics"].get("likes") or 0) * config.VIEWS_PER_LIKE), True


def looks_bought(p: dict) -> bool:
    """Very many views with almost no reactions usually means paid or bot reach."""
    v = p["metrics"].get("views")
    if not v or v < config.SPAM_VIEW_THRESHOLD:
        return False
    return engagement(p["metrics"]) / v < config.SPAM_MIN_ENGAGEMENT_RATE


def in_window(p: dict, now: datetime) -> bool:
    t = parse_time(p.get("created_at"))
    return t is not None and t <= now + timedelta(minutes=5) and now - t <= timedelta(hours=config.WINDOW_HOURS)


def eligible(p: dict, now: datetime) -> tuple[bool, str]:
    text = p.get("text") or ""
    if not p.get("id") or not p.get("url"):
        return False, "no link"
    if p.get("is_retweet"):
        return False, "repost"
    if p.get("is_reply"):
        return False, "reply"
    if not in_window(p, now):
        return False, "outside window"
    if (p["author"].get("handle") or "").lower() in config.BLOCKED_HANDLES:
        return False, "blocked account"
    if not is_relevant(text):
        return False, "not about Bittensor"
    if is_spammy(text):
        return False, "promotion or giveaway"
    if looks_bought(p):
        return False, "reach without reactions"
    if views_of(p)[0] < config.MIN_VIEWS:
        return False, "too few views"
    return True, "ok"


def _tokens(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9$#]{4,}", URL.sub(" ", text.lower())))


def similarity(a: str, b: str) -> float:
    ta, tb = _tokens(a), _tokens(b)
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / len(ta | tb)


def select_top(posts: list[dict], k: int | None = None, max_per_author: int | None = None) -> list[dict]:
    """Highest views first, at most max_per_author per account, near-duplicates folded into one."""
    k = k or config.TOP_K
    max_per_author = max_per_author or config.MAX_PER_AUTHOR
    ranked = sorted(posts, key=lambda p: views_of(p)[0], reverse=True)
    chosen: list[dict] = []
    per_author: dict[str, int] = {}
    for p in ranked:
        dup = next((c for c in chosen if similarity(c["text"], p["text"]) >= config.DUPLICATE_SIMILARITY), None)
        if dup is not None:
            dup["_also"].append(p["url"])
            continue
        handle = (p["author"].get("handle") or "").lower()
        if per_author.get(handle, 0) >= max_per_author or len(chosen) >= k:
            continue
        c = dict(p)
        c["_also"] = []
        chosen.append(c)
        per_author[handle] = per_author.get(handle, 0) + 1
    return chosen


def _short(text: str) -> str:
    text = " ".join(text.split())
    if len(text) <= config.TEXT_MAX_CHARS:
        return text
    return text[: config.TEXT_MAX_CHARS - 1].rsplit(" ", 1)[0] + "…"


def to_output(chosen: list[dict]) -> list[dict]:
    out = []
    for i, p in enumerate(chosen, start=1):
        views, estimated = views_of(p)
        m = p["metrics"]
        out.append({
            "rank": i,
            "id": p["id"],
            "url": p["url"],
            "name": p["author"].get("name") or p["author"].get("handle"),
            "handle": p["author"].get("handle"),
            "verified": bool(p["author"].get("verified")),
            "text": _short(p.get("text") or ""),
            "created_at": p.get("created_at"),
            "views": views,
            "views_estimated": estimated,
            "likes": int(m.get("likes") or 0),
            "reposts": int(m.get("reposts") or 0),
            "replies": int(m.get("replies") or 0),
            "also": len(p.get("_also", [])),
        })
    return out
