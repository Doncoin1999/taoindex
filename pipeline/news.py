"""Pure functions for the news feed: relevance, categories, subnet tags, duplicates and merging.

The app shows each story's headline, the publisher, the date, a short excerpt from the publisher's
own feed and a link to the full article on the publisher's site.
"""
from __future__ import annotations

import hashlib
import html
import re
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit, urlunsplit, parse_qsl, urlencode

# A story counts as Bittensor news if its headline or excerpt names Bittensor, or its headline says TAO.
STRONG = re.compile(r"\bbittensor\b|\bsubtensor\b|\bopentensor\b|\bdtao\b|\$TAO\b", re.I)
UPPER_TAO = re.compile(r"\bTAO\b")   # bare TAO only counts in capitals, so "Tao" in names does not
# Price-prediction pieces are left out: they say little about what is happening.
SKIP = re.compile(r"price prediction|price forecast|prediction 20\d\d|predictions? for|could (?:reach|hit|soar to) \$|"
                  r"will .{0,30}(?:reach|hit) \$|\bto \$\d[\d,.]*k? by\b", re.I)

CATEGORIES = [
    ("Protocol", r"subtensor|runtime|upgrade|hard fork|release|halving|emission|governance|multisig|validator|"
                 r"node operator|post-quantum|quantum|consensus|yuma|root network|spec \d+|dtao|staking change"),
    ("Subnets", r"subnet|\bSN\d{1,3}\b|chutes|targon|lium|templar|gradients|ridges|bitmind|desearch|"
                r"data universe|score vision|vanta|almanac|hippius|dippy|macrocosmos|rayon labs"),
    ("Markets", r"price|etf|etp|fund|treasury|trading|trader|rally|surge|plunge|falls?|rises?|jumps?|drops?|"
                r"market|investor|listing|exchange|grayscale|bitwise|stake[sd]?\b|staking product|buyback|"
                r"whale|liquidat|short|long|bull|bear|\$\d"),
    ("Research", r"report|analysis|study|research|revenue|index|survey|data shows|according to data|paper"),
]
_CAT = [(name, re.compile(p, re.I)) for name, p in CATEGORIES]
_SN = re.compile(r"\b(?:SN|subnet\s*#?)\s?(\d{1,3})\b", re.I)
_TAGS = re.compile(r"<[^>]+>")
_SPACE = re.compile(r"\s+")


def clean(text: str) -> str:
    return _SPACE.sub(" ", html.unescape(_TAGS.sub(" ", text or ""))).strip()


def excerpt(text: str, limit: int = 180) -> str:
    t = clean(text)
    if len(t) <= limit:
        return t
    cut = t[:limit].rsplit(" ", 1)[0].rstrip(",;:-")
    return cut + "…"


def canonical_url(url: str) -> str:
    """Drop tracking parameters and fragments so the same story is recognised."""
    p = urlsplit((url or "").strip())
    q = [(k, v) for k, v in parse_qsl(p.query) if not k.lower().startswith(("utm_", "ref", "fbclid", "gclid"))]
    return urlunsplit((p.scheme.lower(), p.netloc.lower(), p.path.rstrip("/") or "/", urlencode(q), ""))


def item_id(url: str) -> str:
    return hashlib.sha1(canonical_url(url).encode()).hexdigest()[:16]


def is_relevant(title: str, summary: str) -> bool:
    text = f"{title} {summary}"
    if STRONG.search(text):
        return True
    # A bare "TAO" counts only in capitals and only in the headline, where it is rarely anything else.
    return bool(UPPER_TAO.search(title))


def skip(title: str) -> bool:
    return bool(SKIP.search(title))


def category(title: str, summary: str, kind: str = "media") -> str:
    if kind == "release":
        return "Protocol"
    text = f"{title} {summary}"
    # The headline decides first; the excerpt only breaks a tie.
    for name, rx in _CAT:
        if rx.search(title):
            return name
    for name, rx in _CAT:
        if rx.search(text):
            return name
    return "Ecosystem"


def subnet_tags(text: str, names: dict[int, str]) -> list[int]:
    found = {int(n) for n in _SN.findall(text or "") if 0 < int(n) < 1024}
    low = (text or "").lower()
    for uid, name in names.items():
        if len(name) >= 4 and re.search(rf"\b{re.escape(name.lower())}\b", low):
            found.add(int(uid))
    return sorted(found)[:4]


def words(title: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9$]+", title.lower()) if len(w) > 2}


def similar(a: str, b: str) -> float:
    A, B = words(a), words(b)
    return len(A & B) / len(A | B) if A and B else 0.0


def merge(existing: list[dict], fresh: list[dict], now: datetime, keep_days: int = 45,
          max_items: int = 80, dup_threshold: float = 0.55, max_per_release_source: int = 3) -> list[dict]:
    """Add new stories, fold near-duplicates into the earliest report, drop old ones."""
    by_id = {it["id"]: it for it in existing}
    for it in fresh:
        if it["id"] in by_id:
            continue
        twin = next((o for o in by_id.values() if o["src"] != it["src"] and similar(o["title"], it["title"]) >= dup_threshold
                     and abs(_ts(o["date"]) - _ts(it["date"])) < 3 * 86400), None)
        if twin:
            also = twin.setdefault("also", [])
            if all(a["url"] != it["url"] for a in also) and len(also) < 4:
                also.append({"src": it["src"], "url": it["url"]})
            continue
        by_id[it["id"]] = it
    cutoff = now - timedelta(days=keep_days)
    items = [it for it in by_id.values() if _ts(it["date"]) >= cutoff.timestamp()]
    items.sort(key=lambda it: it["date"], reverse=True)
    # Code releases come often; show only the newest few from each repository.
    seen: dict[str, int] = {}
    kept = []
    for it in items:
        if it.get("kind") == "release":
            seen[it["src"]] = seen.get(it["src"], 0) + 1
            if seen[it["src"]] > max_per_release_source:
                continue
        kept.append(it)
    return kept[:max_items]


def _ts(iso: str) -> float:
    return datetime.fromisoformat(iso.replace("Z", "+00:00")).timestamp()


def iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
