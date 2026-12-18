#!/usr/bin/env python3
"""Build site/data/revenue.json for the TAOrevenues tab.

Each run:
  1. reads the revenue figures in data/revenue_observations.csv (updated by hand about once a month),
  2. reads any JSON revenue feeds listed in data/revenue_feeds.json (optional),
  3. records each tracked subnet's total Gamma spending from the chain (TaoMarketCap public API),
  4. gets the TAO price (CoinGecko) to compare revenue with the value of newly issued TAO,
  5. picks the best figure for each subnet, adds them up and forecasts the total run rate,
  6. stores this month's total in data/revenue_history.csv and writes site/data/revenue.json.

No API keys are needed.

Usage:
  python pipeline/fetch_revenue.py             # normal run
  python pipeline/fetch_revenue.py --offline   # no network: fallback TAO price, no new Gamma readings
  python pipeline/fetch_revenue.py --dry-run   # print a summary, write nothing
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import date, datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import revenue as rv  # noqa: E402
import revenue_config as rc  # noqa: E402

try:
    import requests  # noqa: E402
except ImportError:  # only needed for network runs
    requests = None

UA = {"User-Agent": "taoindex-bot/1.0 (+https://taoindex.app)", "Accept": "application/json"}


def log(msg: str) -> None:
    print(msg, file=sys.stderr)


def fetch_price(session) -> tuple[float, str]:
    try:
        r = session.get(rc.PRICE_URL, timeout=rc.TIMEOUT_SECONDS, headers=UA)
        r.raise_for_status()
        price = float(r.json()["bittensor"]["usd"])
        if price > 0:
            return price, "CoinGecko"
    except Exception as e:  # noqa: BLE001 - any failure falls back
        log(f"Price: using the fallback ({e.__class__.__name__}: {e})")
    return rc.TAO_PRICE_FALLBACK, "fallback"


def fetch_gamma_spent(session, netuid: int) -> float | None:
    """Total Gamma ever spent on a subnet's services. One Gamma is one dollar at mint."""
    url = f"{rc.TMC_BASE.rstrip('/')}/public/v1/subnets/{netuid}/gamma/"
    try:
        r = session.get(url, timeout=rc.TIMEOUT_SECONDS, headers=UA)
        if r.status_code == 404:
            return None
        if r.status_code == 429:
            wait = float(r.headers.get("Retry-After", "60"))
            log(f"Gamma SN{netuid}: rate limited, waiting {wait:.0f}s")
            time.sleep(min(wait, 120))
            r = session.get(url, timeout=rc.TIMEOUT_SECONDS, headers=UA)
        r.raise_for_status()
        j = r.json()
        if not j.get("gamma_enabled", True):
            return None
        return int(str(j.get("spent") or "0")) / 1e9
    except Exception as e:  # noqa: BLE001
        log(f"Gamma SN{netuid}: skipped ({e.__class__.__name__}: {e})")
        return None


def json_path(obj, dotted: str):
    for part in [p for p in dotted.split(".") if p]:
        if isinstance(obj, list):
            obj = obj[int(part)]
        else:
            obj = obj[part]
    return obj


def read_feeds(path: Path, session, today: date) -> list[rv.Obs]:
    """Optional JSON endpoints that publish a subnet's revenue. See README, 'Revenue feeds'."""
    try:
        feeds = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return []
    out = []
    for f in feeds if isinstance(feeds, list) else []:
        try:
            url = str(f["url"])
            if not url.startswith("https://"):
                raise ValueError("feed url must start with https://")
            metric = f.get("metric", "reported")
            if metric not in rv.METRICS:
                raise ValueError(f"metric must be one of {rv.METRICS}")
            r = session.get(url, timeout=rc.TIMEOUT_SECONDS, headers=UA)
            r.raise_for_status()
            value = float(json_path(r.json(), f["path"])) * float(f.get("multiplier", 1))
            if value < 0:
                raise ValueError("negative value")
            out.append(rv.Obs(today, str(f["netuid"]), f.get("name") or f"SN{f['netuid']}", f.get("category", "Other"),
                              metric, value, source=f.get("source") or "Team feed", url=f.get("link") or url,
                              note="Read automatically from the team's feed"))
        except Exception as e:  # noqa: BLE001
            log(f"Feed {f.get('netuid', '?')}: skipped ({e.__class__.__name__}: {e})")
    return out


def tracked_netuids(obs: list[rv.Obs]) -> list[int]:
    ids = {int(o.key) for o in obs if o.key.isdigit()} | set(rc.GAMMA_EXTRA_NETUIDS)
    return sorted(ids)


def summarize(out: dict) -> str:
    t = out["total"]
    lines = [f"As of {out['as_of']}: run rate ${t['run_rate'] / 1e6:.1f}M, on chain ${t['onchain'] / 1e6:.1f}M, "
             f"{t['subnets']} subnets, covers {out['emissions']['coverage']:.0%} of new TAO's value"]
    f = out["forecast"]
    if f.get("available"):
        e = f["in_12_months"]
        lines.append(f"In 12 months ({e['date']}): ${e['base'] / 1e6:.0f}M (range ${e['low'] / 1e6:.0f}M to ${e['high'] / 1e6:.0f}M); "
                     f"trend {f['trend_per_month']:+.1%}/month")
    else:
        lines.append("Forecast: " + f.get("reason", "not available"))
    for r in out["subnets"]:
        lines.append(f"  {r['name']:<24} ${r['run_rate'] / 1e6:6.2f}M  {r['basis']:<9} {r['confidence']}")
    return "\n".join(lines)


def run(offline: bool = False, dry_run: bool = False, today: date | None = None, session=None,
        observations_file: Path = rc.OBSERVATIONS_FILE, history_file: Path = rc.HISTORY_FILE,
        gamma_file: Path = rc.GAMMA_FILE, feeds_file: Path = rc.FEEDS_FILE, output_file: Path = rc.OUTPUT_FILE) -> dict:
    now = datetime.now(timezone.utc)
    today = today or now.date()
    if not offline and session is None:
        if requests is None:
            raise SystemExit("Install requests (pip install -r pipeline/requirements.txt) or use --offline.")
        session = requests.Session()

    obs = [o for o in rv.read_observations(observations_file) if o.date <= today]
    if not offline:
        obs += read_feeds(feeds_file, session, today)
    if not obs:
        raise SystemExit(f"No revenue figures in {observations_file}.")

    # Gamma payments: take today's reading for each tracked subnet, then work out run rates.
    gamma_rows = rv.read_gamma(gamma_file)
    if rc.GAMMA_ENABLED and not offline:
        for i, n in enumerate(tracked_netuids(obs)):
            if i:
                time.sleep(rc.TMC_PAUSE_SECONDS)
            spent = fetch_gamma_spent(session, n)
            if spent is not None:
                gamma_rows = rv.upsert_gamma(gamma_rows, today, n, spent)
    gamma_rr = rv.gamma_run_rates(gamma_rows, today, rc.GAMMA_MIN_DAYS, rc.GAMMA_WINDOW_DAYS)

    as_of = max(o.date for o in obs)
    if rc.GAMMA_IN_TOTAL and gamma_rr:
        as_of = max([as_of] + [g["date"] for g in gamma_rr.values()])
    rows = rv.build_subnets(obs, as_of, gamma_rr if rc.GAMMA_IN_TOTAL else None)
    for r in rows:
        g = gamma_rr.get(r["key"])
        r["gamma_run_rate"] = round(g["run_rate"]) if g else None

    total = sum(r["run_rate"] for r in rows)
    onchain = sum(r["onchain"] or 0 for r in rows)
    by_basis = {b: sum(r["run_rate"] for r in rows if r["basis"] == b) for b in rv.METRICS}

    price, price_source = (rc.TAO_PRICE_FALLBACK, "fallback") if offline else fetch_price(session)
    emission_value = rc.EMISSION_TAO_PER_DAY * 365 * price

    history = rv.read_history(history_file)
    own = rv.Point(as_of, total, "TAOindex estimate", "https://taoindex.app/#taorevenues", "taoindex")
    history = rv.upsert_own_point(history, own)
    previous = next((p for p in reversed(history) if p.date < as_of and p.date.strftime("%Y-%m") != as_of.strftime("%Y-%m")), None)
    fc = rv.forecast(history, own, emission_value)

    sources, seen = [], set()
    for r in rows:
        for s in r["sources"]:
            if s["url"] not in seen:
                seen.add(s["url"])
                sources.append({"name": s["name"], "url": s["url"]})
    for p in history:
        if p.method == "external" and p.url not in seen:
            seen.add(p.url)
            sources.append({"name": p.source, "url": p.url})

    def money(v):
        return None if v is None else round(v)

    out = {
        "generated": now.replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "as_of": as_of.isoformat(),
        "currency": "USD",
        "total": {
            "run_rate": money(total),
            "onchain": money(onchain),
            "onchain_share": onchain / total if total else 0,
            "by_basis": {k: money(v) for k, v in by_basis.items()},
            "subnets": sum(1 for r in rows if r["key"] != "other"),
            "previous": {"date": previous.date.isoformat(), "run_rate": money(previous.value), "source": previous.source} if previous else None,
            "change_vs_previous": (total / previous.value - 1) if previous and previous.value else None,
        },
        "emissions": {
            "tao_per_day": rc.EMISSION_TAO_PER_DAY,
            "tao_usd": round(price, 2),
            "price_source": price_source,
            "annual_value": money(emission_value),
            "coverage": total / emission_value if emission_value else None,
            "coverage_onchain": onchain / emission_value if emission_value else None,
        },
        "history": [{"date": p.date.isoformat(), "run_rate": money(p.value), "low": money(p.low), "high": money(p.high),
                     "source": p.source, "url": p.url, "method": p.method} for p in history],
        "forecast": fc,
        "subnets": [{
            "netuid": int(r["key"]) if r["key"].isdigit() else None,
            "name": r["name"], "category": r["category"],
            "run_rate": money(r["run_rate"]), "share": round(r["share"], 4),
            "basis": r["basis"], "basis_date": r["basis_date"], "confidence": r["confidence"],
            "reported": money(r["reported"]), "onchain": money(r["onchain"]), "estimate": money(r["estimate"]),
            "estimate_range": [money(v) for v in r["estimate_range"]] if r["estimate_range"] else None,
            "gamma_run_rate": r["gamma_run_rate"],
            "change_30d": r["change_30d"], "note": r["note"], "sources": r["sources"],
        } for r in rows],
        "categories": [{**c, "run_rate": money(c["run_rate"])} for c in rv.categories(rows)],
        "gamma": {"collected": bool(gamma_rows), "in_total": bool(rc.GAMMA_IN_TOTAL), "subnets_with_run_rate": len(gamma_rr)},
        "sources": sources,
    }

    if dry_run:
        print(summarize(out))
        return out
    output_file.parent.mkdir(parents=True, exist_ok=True)
    output_file.write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    rv.write_history(history_file, history)
    if gamma_rows:
        rv.write_gamma(gamma_file, gamma_rows)
    log(summarize(out))
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--offline", action="store_true", help="no network calls")
    ap.add_argument("--dry-run", action="store_true", help="print a summary, write nothing")
    ap.add_argument("--today", help="pretend today is this date (YYYY-MM-DD), for testing")
    a = ap.parse_args()
    run(offline=a.offline, dry_run=a.dry_run, today=date.fromisoformat(a.today) if a.today else None)


if __name__ == "__main__":
    main()
