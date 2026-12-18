"""Where posts come from.

Every provider returns posts in the same shape:

    {"id", "url", "text", "created_at", "lang",
     "author": {"handle", "name", "followers", "verified"},
     "metrics": {"views", "likes", "reposts", "replies", "quotes", "bookmarks"},
     "is_retweet", "is_reply", "is_quote", "fetched_at"}

"views" is None when the source gives no view count.
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

import config

STATUS_RE = re.compile(r"/status(?:es)?/(\d+)")


class ProviderError(RuntimeError):
    """A source could not deliver posts. The run tries the next source."""


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def iso(dt: datetime | None) -> str | None:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ") if dt else None


def parse_time(value) -> datetime | None:
    if value in (None, ""):
        return None
    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(value / 1000 if value > 1e12 else value, tz=timezone.utc)
    s = str(value).strip()
    try:
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except ValueError:
        pass
    try:  # X's classic format: "Wed Dec 17 10:00:00 +0000 2026"
        return datetime.strptime(s, "%a %b %d %H:%M:%S %z %Y")
    except ValueError:
        return None


def _int(value):
    try:
        return int(value) if value not in (None, "") else None
    except (TypeError, ValueError):
        return None


def _post_id(given, url: str) -> str:
    if given not in (None, ""):
        return str(given)
    m = STATUS_RE.search(url or "")
    return m.group(1) if m else ""


def from_desearch(t: dict, fetched_at: datetime) -> dict:
    user = t.get("user") or {}
    handle = (user.get("username") or "").lstrip("@")
    url = t.get("url") or ""
    pid = _post_id(t.get("id"), url)
    if not url and handle and pid:
        url = f"https://x.com/{handle}/status/{pid}"
    return {
        "id": pid,
        "url": url,
        "text": t.get("text") or "",
        "created_at": iso(parse_time(t.get("created_at"))),
        "lang": t.get("lang") or "",
        "author": {
            "handle": handle,
            "name": user.get("name") or handle,
            "followers": _int(user.get("followers_count")),
            "verified": bool(user.get("verified") or user.get("is_blue_verified")),
        },
        "metrics": {
            "views": _int(t.get("view_count")),
            "likes": _int(t.get("like_count")) or 0,
            "reposts": _int(t.get("retweet_count")) or 0,
            "replies": _int(t.get("reply_count")) or 0,
            "quotes": _int(t.get("quote_count")) or 0,
            "bookmarks": _int(t.get("bookmark_count")) or 0,
        },
        "is_retweet": bool(t.get("is_retweet")),
        "is_reply": bool(t.get("in_reply_to_status_id") or t.get("in_reply_to_screen_name")),
        "is_quote": bool(t.get("is_quote_tweet")),
        "fetched_at": iso(fetched_at),
    }


def from_sn13(item: dict, fetched_at: datetime) -> dict:
    tw = item.get("tweet") or {}
    user = item.get("user") or {}
    url = item.get("uri") or item.get("url") or ""
    handle = (user.get("username") or "").lstrip("@")
    text = item.get("text") or item.get("content") or ""
    return {
        "id": _post_id(tw.get("id"), url),
        "url": url,
        "text": text,
        "created_at": iso(parse_time(item.get("datetime"))),
        "lang": tw.get("language") or "",
        "author": {
            "handle": handle,
            "name": user.get("display_name") or handle,
            "followers": _int(user.get("followers_count")),
            "verified": bool(user.get("verified")),
        },
        "metrics": {
            "views": _int(tw.get("view_count")),
            "likes": _int(tw.get("like_count")) or 0,
            "reposts": _int(tw.get("retweet_count")) or 0,
            "replies": _int(tw.get("reply_count")) or 0,
            "quotes": _int(tw.get("quote_count")) or 0,
            "bookmarks": _int(tw.get("bookmark_count")) or 0,
        },
        "is_retweet": bool(tw.get("is_retweet")) or text.startswith("RT @"),
        "is_reply": bool(tw.get("is_reply")),
        "is_quote": bool(tw.get("is_quote")),
        "fetched_at": iso(fetched_at),
    }


class Provider:
    name = "base"
    supports_refresh = False

    def __init__(self):
        self.now = utcnow()
        self.posts_read = 0
        self.calls = 0
        self.cost_usd = 0.0

    def _charge(self, n_posts: int, reported_cost: float | None = None):
        self.calls += 1
        self.posts_read += n_posts
        if reported_cost is not None:
            self.cost_usd += reported_cost
        else:
            self.cost_usd += n_posts * config.PRICE_PER_1K.get(self.name, 0.0) / 1000

    def search(self, since_date):
        raise NotImplementedError

    def fetch_urls(self, urls):
        return []


class DesearchProvider(Provider):
    """Desearch (Bittensor SN22). Sorted by Top, filtered by likes, with view counts."""

    name = "desearch"
    supports_refresh = True
    BASE = "https://api.desearch.ai"

    def __init__(self, api_key: str, session: requests.Session | None = None):
        super().__init__()
        if not api_key:
            raise ProviderError("DESEARCH_API_KEY is not set")
        self.key = api_key
        self.session = session or requests.Session()

    def _get(self, path: str, params: dict):
        try:
            r = self.session.get(
                self.BASE + path,
                params=params,
                headers={"Authorization": self.key, "Content-Type": "application/json"},
                timeout=config.TIMEOUT_SECONDS,
            )
        except requests.RequestException as e:
            raise ProviderError(f"Desearch could not be reached: {e}") from e
        if r.status_code == 402:
            raise ProviderError("Desearch balance is used up (402). Add funds in the Desearch console.")
        if r.status_code == 429:
            raise ProviderError("Desearch rate limit reached (429).")
        if r.status_code >= 400:
            raise ProviderError(f"Desearch {path} returned {r.status_code}: {r.text[:200]}")
        try:
            data = r.json()
        except ValueError as e:
            raise ProviderError(f"Desearch {path} returned something that is not JSON") from e
        cost = r.headers.get("X-Desearch-Cost-Usd")
        if cost is None and isinstance(data, dict):
            cost = data.get("cost_usd")
        try:
            cost = float(cost) if cost is not None else None
        except (TypeError, ValueError):
            cost = None
        return data, cost

    @staticmethod
    def _items(data) -> list:
        if isinstance(data, list):
            return [x for x in data if isinstance(x, dict)]
        if isinstance(data, dict):
            for key in ("data", "results", "tweets"):
                if isinstance(data.get(key), list):
                    return [x for x in data[key] if isinstance(x, dict)]
            # Some responses map each URL to its post.
            return [v for v in data.values() if isinstance(v, dict) and "text" in v]
        return []

    def search(self, since_date):
        params = {
            "query": config.QUERY,
            "sort": "Top",
            "count": str(config.SEARCH_COUNT),
            "start_date": since_date.isoformat(),
        }
        if config.MIN_LIKES:
            params["min_likes"] = str(config.MIN_LIKES)
        if config.LANG:
            params["lang"] = config.LANG
        data, cost = self._get("/twitter", params)
        items = self._items(data)
        self._charge(len(items), cost)
        return [from_desearch(t, self.now) for t in items]

    def fetch_urls(self, urls):
        urls = [u for u in urls if u]
        if not urls:
            return []
        data, cost = self._get("/twitter/urls", {"urls": urls})
        items = self._items(data)
        self._charge(len(items), cost)
        return [from_desearch(t, self.now) for t in items]


class Sn13Provider(Provider):
    """Macrocosmos Data Universe (Bittensor SN13). Newest posts by keyword, no engagement filter,
    so it reads more posts per run than Desearch. Used as the fallback."""

    name = "sn13"
    URL = "https://constellation.api.cloud.macrocosmos.ai/sn13.v1.Sn13Service/OnDemandData"

    def __init__(self, api_key: str, session: requests.Session | None = None):
        super().__init__()
        if not api_key:
            raise ProviderError("MC_API_KEY is not set")
        self.key = api_key
        self.session = session or requests.Session()

    def search(self, since_date):
        body = {
            "source": "X",
            "keywords": config.SN13_KEYWORDS,
            "keyword_mode": "any",
            "start_date": since_date.isoformat(),
            "limit": config.SN13_LIMIT,
        }
        try:
            r = self.session.post(
                self.URL,
                json=body,
                headers={"Authorization": f"Bearer {self.key}", "Content-Type": "application/json"},
                timeout=config.TIMEOUT_SECONDS,
            )
        except requests.RequestException as e:
            raise ProviderError(f"SN13 could not be reached: {e}") from e
        if r.status_code >= 400:
            raise ProviderError(f"SN13 returned {r.status_code}: {r.text[:200]}")
        try:
            data = r.json()
        except ValueError as e:
            raise ProviderError("SN13 returned something that is not JSON") from e
        items = data.get("data") if isinstance(data, dict) else data
        items = [x for x in (items or []) if isinstance(x, dict)]
        self._charge(len(items))
        return [from_sn13(x, self.now) for x in items]


class MockProvider(Provider):
    """Reads made-up posts from fixtures, for tests and local runs. Costs nothing."""

    name = "mock"
    supports_refresh = True

    def __init__(self, fixtures_dir: Path):
        super().__init__()
        self.dir = Path(fixtures_dir)

    def _load(self, filename: str) -> list:
        items = json.loads((self.dir / filename).read_text(encoding="utf-8"))
        out = []
        for t in items:
            t = dict(t)
            if "minutes_ago" in t:
                t["created_at"] = iso(self.now - timedelta(minutes=t.pop("minutes_ago")))
            out.append(t)
        return out

    def search(self, since_date):
        items = self._load("desearch_search.json")
        self._charge(len(items))
        return [from_desearch(t, self.now) for t in items]

    def fetch_urls(self, urls):
        wanted = set(urls)
        items = [t for t in self._load("desearch_urls.json") if t.get("url") in wanted]
        self._charge(len(items))
        return [from_desearch(t, self.now) for t in items]


def make_provider(name: str) -> Provider:
    if name == "desearch":
        return DesearchProvider(config.DESEARCH_API_KEY)
    if name == "sn13":
        return Sn13Provider(config.MC_API_KEY)
    if name == "mock":
        return MockProvider(config.FIXTURES_DIR)
    raise ProviderError(f"Unknown provider: {name}")
