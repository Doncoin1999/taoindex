#!/usr/bin/env python3
"""Collect Bittensor news for the app's news feed and write site/data/news.json.

Each run (every two hours on GitHub Actions):
  1. reads the sources listed in data/news_sources.json: stories picked by the weekly check
     (data/news_manual.json), Bittensor tag feeds, general crypto feeds filtered for Bittensor,
     and the release pages of the Bittensor code,
  2. keeps every story from a Bittensor tag feed, stories that mention Bittensor from general
     feeds, and every code release; price-prediction pieces are left out,
  3. sorts each story into Protocol, Subnets, Markets, Research or Ecosystem and tags the subnets
     it names,
  4. folds the same story from several publishers into one, keeping the first report,
  5. keeps 45 days and at most 80 stories, and writes the file only when a story was added
     or removed, so the site is not rebuilt for nothing.

No API keys. A feed that fails is skipped and reported; the stories already stored stay.

Usage:
  python pipeline/fetch_news.py            # normal run
  python pipeline/fetch_news.py --dry-run  # print what would be added, write nothing
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import news  # noqa: E402
from config import ROOT, _get  # noqa: E402

try:
    import feedparser  # noqa: E402
    import requests  # noqa: E402
except ImportError:  # pragma: no cover
    feedparser = requests = None

SOURCES_FILE = ROOT / _get("NEWS_SOURCES_FILE", "data/news_sources.json")
OUTPUT_FILE = ROOT / _get("NEWS_OUTPUT_FILE", "site/data/news.json")
REVENUE_FILE = ROOT / "data/revenue_observations.csv"
KEEP_DAYS = _get("NEWS_KEEP_DAYS", 45)
MAX_ITEMS = _get("NEWS_MAX_ITEMS", 80)
MAX_AGE_NEW_DAYS = _get("NEWS_MAX_AGE_NEW_DAYS", 45)   # older stories found for the first time are skipped
TIMEOUT = _get("NEWS_TIMEOUT_SECONDS", 20)
GDELT_WAIT = _get("NEWS_GDELT_WAIT_SECONDS", 10.0)
UA = "taoindex-bot/1.0 (+https://taoindex.app; https://github.com/Doncoin1999/taoindex)"

# Subnet names to recognise in headlines, besides "SN64" or "subnet 64".
NAMES = {64: "Chutes", 51: "Lium", 4: "Targon", 3: "Templar", 13: "Data Universe", 22: "Desearch", 34: "BitMind",
         44: "Score", 8: "Vanta", 41: "Almanac", 56: "Gradients", 62: "Ridges", 75: "Hippius", 9: "IOTA", 1: "Apex"}


def log(msg: str) -> None:
    print(msg, file=sys.stderr)


def subnet_names() -> dict[int, str]:
    names = dict(NAMES)
    try:
        with open(REVENUE_FILE, newline="", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                if r.get("netuid", "").isdigit() and r.get("name"):
                    names[int(r["netuid"])] = r["name"].strip()
    except FileNotFoundError:
        pass
    return names


def entry_time(e) -> datetime | None:
    for key in ("published_parsed", "updated_parsed", "created_parsed"):
        t = e.get(key)
        if t:
            return datetime(*t[:6], tzinfo=timezone.utc)
    return None


# Publisher names for the web addresses GDELT returns.
OUTLETS = {"cointelegraph.com": "Cointelegraph", "coindesk.com": "CoinDesk", "decrypt.co": "Decrypt",
           "theblock.co": "The Block", "blockworks.co": "Blockworks", "cryptoslate.com": "CryptoSlate",
           "cryptobriefing.com": "Crypto Briefing", "coin-turk.com": "CoinTurk", "news.bitcoin.com": "Bitcoin.com News",
           "crypto.news": "crypto.news", "ambcrypto.com": "AMBCrypto", "coingape.com": "CoinGape",
           "beincrypto.com": "BeInCrypto", "u.today": "U.Today", "forbes.com": "Forbes", "bloomberg.com": "Bloomberg",
           "reuters.com": "Reuters", "fortune.com": "Fortune", "techcrunch.com": "TechCrunch", "wired.com": "Wired",
           "thedefiant.io": "The Defiant", "coinmarketcap.com": "CoinMarketCap", "benzinga.com": "Benzinga",
           "yahoo.com": "Yahoo Finance", "investing.com": "Investing.com", "fxstreet.com": "FXStreet"}


def outlet(domain: str) -> str:
    d = (domain or "").lower().removeprefix("www.")
    for k, v in OUTLETS.items():
        if d == k or d.endswith("." + k):
            return v
    return d


def read_gdelt(session, src: dict, now: datetime, names: dict[int, str]) -> list[dict]:
    """GDELT's free news search: headline, address and date, no excerpt."""
    for attempt in range(4):
        r = session.get(src["url"], timeout=TIMEOUT, headers={"User-Agent": UA})
        if r.status_code != 429:
            break
        time.sleep(GDELT_WAIT * (attempt + 1))   # GDELT allows one request every 5 seconds per address
    if r.status_code != 200:
        raise RuntimeError(f"HTTP {r.status_code}")
    try:
        data = r.json()
    except ValueError as e:
        raise RuntimeError("not JSON (GDELT asks for at most one request every 5 seconds)") from e
    out = []
    for a in data.get("articles") or []:
        url, title = (a.get("url") or "").strip(), news.clean(a.get("title", ""))
        if not url.startswith("https://") or not title or news.skip(title) or not news.is_relevant(title, ""):
            continue
        try:
            when = datetime.strptime(a.get("seendate", ""), "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc)
        except ValueError:
            continue
        if (now - when).days > MAX_AGE_NEW_DAYS:
            continue
        out.append({"id": news.item_id(url), "date": news.iso(min(when, now)), "cat": news.category(title, ""),
                    "src": outlet(a.get("domain", "")), "url": url, "title": title, "sum": "",
                    "sn": news.subnet_tags(title, names), "kind": "media"})
    return out


def read_manual(src: dict, now: datetime, names: dict[int, str]) -> list[dict]:
    """Stories added by hand or by the weekly agent: the publisher's own headline, its name,
    the date and the link. No excerpt."""
    path = Path(src["url"]) if Path(src["url"]).is_absolute() else ROOT / src["url"]
    try:
        rows = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return []
    out = []
    for r in rows if isinstance(rows, list) else []:
        url, title, source = str(r.get("url", "")).strip(), news.clean(str(r.get("title", ""))), news.clean(str(r.get("src", "")))
        try:
            when = datetime.fromisoformat(str(r.get("date", "")).replace("Z", "+00:00"))
        except ValueError:
            continue
        if when.tzinfo is None:
            when = when.replace(tzinfo=timezone.utc)
        if not url.startswith("https://") or not title or not source or (now - when).days > MAX_AGE_NEW_DAYS:
            continue
        cat = r.get("cat") if r.get("cat") in ("Protocol", "Subnets", "Markets", "Ecosystem", "Research") else news.category(title, "")
        out.append({"id": news.item_id(url), "date": news.iso(min(when, now)), "cat": cat, "src": source, "url": url,
                    "title": title, "sum": "", "sn": news.subnet_tags(title, names), "kind": "manual"})
    log(f"  {src['name']}: {len(rows) if isinstance(rows, list) else 0} listed")
    return out


def read_source(session, src: dict, now: datetime, names: dict[int, str]) -> list[dict]:
    if src.get("kind") == "manual":
        return read_manual(src, now, names)
    if src.get("kind") == "gdelt":
        return read_gdelt(session, src, now, names)
    r = session.get(src["url"], timeout=TIMEOUT, headers={"User-Agent": UA, "Accept": "*/*"})
    if r.status_code != 200:
        raise RuntimeError(f"HTTP {r.status_code}")
    feed = feedparser.parse(r.content)
    if not feed.entries and (feed.bozo or not feed.get("version")):
        raise RuntimeError("not an RSS or Atom feed")
    kind = src.get("kind", "media")
    out = []
    why = {"old": 0, "other topic": 0, "prediction": 0, "no link": 0}
    newest = None
    for e in feed.entries:
        url = (e.get("link") or "").strip()
        title = news.clean(e.get("title", ""))
        if not url.startswith("https://") or not title:
            why["no link"] += 1
            continue
        when = entry_time(e) or now
        newest = max(newest or when, when)
        if (now - when).days > MAX_AGE_NEW_DAYS:
            why["old"] += 1
            continue
        body = e.get("summary") or (e.get("content") or [{}])[0].get("value", "")
        summary = news.excerpt(body)
        if kind == "media" and news.skip(title):
            why["prediction"] += 1
            continue
        # Feeds of a "bittensor" tag are relevant by definition; general feeds are filtered.
        if kind == "media" and src.get("filter", True) and not news.is_relevant(title, news.clean(body)[:600]):
            why["other topic"] += 1
            continue
        if kind == "release":
            title = src.get("title", "{title}").format(title=title)
        out.append({
            "id": news.item_id(url),
            "date": news.iso(min(when, now)),
            "cat": news.category(title, summary, kind),
            "src": src["name"],
            "url": url,
            "title": title,
            "sum": summary,
            "sn": news.subnet_tags(f"{title} {summary}", names),
            "kind": kind,
        })
    left = ", ".join(f"{v} {k}" for k, v in why.items() if v)
    log(f"  {src['name']}: {len(feed.entries)} in feed" + (f", newest {newest:%Y-%m-%d}" if newest else "") + (f"; left out: {left}" if left else ""))
    return out


def run(dry_run: bool = False, now: datetime | None = None, session=None,
        sources_file: Path = SOURCES_FILE, output_file: Path = OUTPUT_FILE) -> dict:
    now = now or datetime.now(timezone.utc)
    if session is None:
        if requests is None:
            raise SystemExit("Install the requirements: pip install -r pipeline/requirements.txt")
        session = requests.Session()
    sources = json.loads(Path(sources_file).read_text(encoding="utf-8"))
    names = subnet_names()

    try:
        old = json.loads(Path(output_file).read_text(encoding="utf-8"))
        existing = old.get("items", []) if isinstance(old, dict) else []
    except (FileNotFoundError, json.JSONDecodeError):
        old, existing = {}, []

    fresh, report = [], []
    for src in sources:
        try:
            got = read_source(session, src, now, names)
            fresh += got
            report.append({"source": src["name"], "ok": True, "stories": len(got)})
            log(f"{src['name']}: {len(got)} stories")
        except Exception as e:  # noqa: BLE001 - one bad feed must not stop the rest
            report.append({"source": src["name"], "ok": False, "error": str(e)[:120]})
            log(f"{src['name']}: skipped ({e.__class__.__name__}: {str(e)[:120]})")

    items = news.merge(existing, fresh, now, KEEP_DAYS, MAX_ITEMS)
    added = [it for it in items if it["id"] not in {x["id"] for x in existing}]
    changed = [it["id"] for it in items] != [it["id"] for it in existing] or \
        any(it.get("also") != o.get("also") for it, o in zip(items, existing))
    out = {"generated": news.iso(now), "sources": report, "items": items}

    for it in added:
        log(f"  + [{it['cat']}] {it['src']}: {it['title']}")
    log(f"{len(items)} stories in the feed, {len(added)} new; {sum(r['ok'] for r in report)} of {len(report)} feeds read")
    if not dry_run and (changed or not existing):
        Path(output_file).parent.mkdir(parents=True, exist_ok=True)
        Path(output_file).write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    elif not changed:
        log("No change; the file is left as it is.")
    if not any(r["ok"] for r in report):
        raise SystemExit("No feed could be read.")
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    run(dry_run=a.dry_run)


if __name__ == "__main__":
    main()
