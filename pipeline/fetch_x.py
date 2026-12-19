#!/usr/bin/env python3
"""Find the four most-viewed Bittensor posts on X in the last 24 hours.

Each run:
  1. searches X once through the cheapest source (Desearch, sorted by Top, with a likes filter),
  2. adds the results to a pool of candidates from the last 24 hours,
  3. refreshes view counts for the best candidates that were not just fetched,
  4. filters out reposts, replies, off-topic posts, giveaways and bought reach,
  5. picks the top four (one per account, near-duplicates folded together),
  6. writes site/data/x_top.json for the app.

Usage:
  python pipeline/fetch_x.py                  # normal run (needs DESEARCH_API_KEY)
  python pipeline/fetch_x.py --provider mock  # made-up posts, no key, no cost
  python pipeline/fetch_x.py --dry-run        # do everything except write files
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import config  # noqa: E402
import llm_filter  # noqa: E402
import mood  # noqa: E402
import ranking  # noqa: E402
from xsources import ProviderError, iso, make_provider, parse_time, utcnow  # noqa: E402

METRIC_KEYS = ("views", "likes", "reposts", "replies", "quotes", "bookmarks")


def load_state(path: Path, now: datetime) -> dict:
    state = {"posts": {}, "month": now.strftime("%Y-%m"), "spent_usd": 0.0, "posts_read": 0, "runs": 0}
    try:
        saved = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(saved, dict):
            state.update(saved)
    except (OSError, ValueError):
        pass
    if state.get("month") != now.strftime("%Y-%m"):
        state.update(month=now.strftime("%Y-%m"), spent_usd=0.0, posts_read=0, runs=0)
    return state


def save_json(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)


def merge(pool: dict, posts: list[dict]) -> None:
    """Add or update posts. Counts never go down, since a source can be a little behind."""
    for p in posts:
        if not p.get("id"):
            continue
        old = pool.get(p["id"])
        if old:
            p["first_seen"] = old.get("first_seen", p["fetched_at"])
            for key in METRIC_KEYS:
                ov, nv = old["metrics"].get(key), p["metrics"].get(key)
                if nv is None or (ov is not None and ov > nv):
                    p["metrics"][key] = ov
        else:
            p["first_seen"] = p["fetched_at"]
        pool[p["id"]] = p


def minutes_since(stamp: str | None, now: datetime) -> float:
    t = parse_time(stamp)
    return (now - t).total_seconds() / 60 if t else float("inf")


def run(provider_names: list[str], now: datetime | None = None, dry_run: bool = False,
        output_file: Path | None = None, state_file: Path | None = None,
        mood_file: Path | None = None) -> tuple[dict, dict]:
    now = now or utcnow()
    output_file = output_file or config.OUTPUT_FILE
    state_file = state_file or config.STATE_FILE
    state = load_state(state_file, now)
    pool: dict = state["posts"]
    log = {"provider": None, "posts_read": 0, "cost_usd": 0.0, "notes": [], "failed": False}

    provider = None
    over_budget = state["spent_usd"] >= config.MONTHLY_BUDGET_USD
    if over_budget:
        log["notes"].append(f"Monthly budget of ${config.MONTHLY_BUDGET_USD:.2f} reached; ranking stored posts only.")
    else:
        since = (now - timedelta(hours=config.WINDOW_HOURS)).date()
        for name in provider_names:
            try:
                candidate = make_provider(name)
                candidate.now = now
                merge(pool, candidate.search(since))
                provider = candidate
                break
            except ProviderError as e:
                log["notes"].append(f"{name}: {e}")
        if provider is None:
            log["failed"] = True

    # Keep only the last 24 hours.
    pool = {k: v for k, v in pool.items() if ranking.in_window(v, now)}
    candidates = [p for p in pool.values() if ranking.eligible(p, now)[0]]

    # Refresh the best candidates that were not just returned by the search.
    if provider is not None and provider.supports_refresh and candidates:
        best = sorted(candidates, key=lambda p: ranking.views_of(p)[0], reverse=True)[: config.REFRESH_TOP_N]
        stale = [p["url"] for p in best if minutes_since(p.get("fetched_at"), now) >= config.REFRESH_MIN_AGE_MINUTES]
        if stale:
            try:
                merge(pool, provider.fetch_urls(stale))
            except ProviderError as e:
                log["notes"].append(f"refresh: {e}")
        candidates = [pool[p["id"]] for p in candidates if p["id"] in pool]
        candidates = [p for p in candidates if ranking.eligible(p, now)[0]]

    # Optional language-model check.
    off_topic = llm_filter.flag_off_topic(candidates)
    if off_topic:
        log["notes"].append(f"language model removed {len(off_topic)} post(s)")
        candidates = [p for p in candidates if p["id"] not in off_topic]

    # The day's mood on X, for TAOindex. Only from a fresh search, never from made-up posts.
    if provider is not None and provider.name != "mock" and not dry_run:
        n_mood, day_mood = mood.day_mood(candidates, ranking.views_of)
        if day_mood is not None and n_mood >= 5:
            mood.upsert(mood_file or config.X_MOOD_FILE, now.date(), n_mood, day_mood)
            log["notes"].append(f"mood on X: {day_mood:+.2f} from {n_mood} posts")

    top = ranking.select_top(candidates)
    source = provider.name if provider else state.get("last_source", "stored")
    output = {
        "generated": iso(now),
        "window_hours": config.WINDOW_HOURS,
        "source": source,
        "posts": ranking.to_output(top),
    }

    if provider is not None:
        log.update(provider=provider.name, posts_read=provider.posts_read, cost_usd=round(provider.cost_usd, 6))
        state["spent_usd"] = round(state["spent_usd"] + provider.cost_usd, 6)
        state["posts_read"] += provider.posts_read
        state["last_source"] = provider.name
    state.update(posts=pool, last_run=iso(now), runs=state.get("runs", 0) + 1)

    if not dry_run:
        save_json(output_file, output)
        save_json(state_file, state)

    print(f"Source: {log['provider'] or 'none'} | posts read: {log['posts_read']} | "
          f"cost this run: ${log['cost_usd']:.4f} | spent this month: ${state['spent_usd']:.4f} "
          f"of ${config.MONTHLY_BUDGET_USD:.2f}")
    print(f"Candidates in window: {len(pool)} | eligible: {len(candidates)} | published: {len(top)}")
    for p in output["posts"]:
        est = " (estimated)" if p["views_estimated"] else ""
        print(f"  #{p['rank']} @{p['handle']}: {p['views']:,} views{est}")
    for note in log["notes"]:
        print(f"Note: {note}")
    return output, log


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--provider", help="desearch, sn13 or mock (default from X_PROVIDER)")
    parser.add_argument("--dry-run", action="store_true", help="do not write any files")
    args = parser.parse_args(argv)

    names = [args.provider] if args.provider else [config.PROVIDER]
    if not args.provider and config.FALLBACK_PROVIDER and config.FALLBACK_PROVIDER not in names:
        names.append(config.FALLBACK_PROVIDER)

    _, log = run(names, dry_run=args.dry_run)
    # A failed fetch still publishes the best stored posts. Short outages at the search
    # service (timeouts, 5xx answers) only give a warning; anything else, such as a wrong
    # key or an empty balance, marks the run as failed so that GitHub sends an email.
    if log["failed"] and is_temporary(log["notes"]):
        print("::warning::The X search service was briefly unavailable; kept the stored posts.")
        return 0
    return 1 if log["failed"] else 0


TEMPORARY = ("could not be reached", "timed out", "returned 500", "returned 502",
             "returned 503", "returned 504", "temporarily unavailable")


def is_temporary(notes) -> bool:
    errors = [n for n in notes if "desearch" in n.lower() or "sn13" in n.lower()]
    return bool(errors) and all(any(t in n.lower() for t in TEMPORARY) for n in errors)


if __name__ == "__main__":
    sys.exit(main())
