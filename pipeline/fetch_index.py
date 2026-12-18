#!/usr/bin/env python3
"""Work out today's TAOindex and write site/data/index.json.

Runs once a day, just after midnight UTC, when the crypto Fear & Greed index has updated.
Each run:
  1. fetches the inputs from free sources (no keys): Alternative.me, Cboe, Deribit, CoinGecko,
     Hyperliquid, TaoMarketCap and Wikimedia, plus the day's mood on X from the X job,
  2. adds them to data/index_inputs.csv, so a source that is down for a day changes nothing,
  3. scores each input from 0 to 100 (mostly by where today's reading sits in the last 365 days),
  4. averages the scores with the weights in pipeline/index_config.py; inputs with less than
     60 days of history count for less, and those with under 14 days do not count yet,
  5. stores today's value in data/index_history.csv (earlier days are never rewritten; missing
     days in the last 90 are filled in once from the stored readings and marked as backfilled),
  6. writes site/data/index.json for the app.

Usage:
  python pipeline/fetch_index.py              # normal run
  python pipeline/fetch_index.py --offline    # use stored readings only
  python pipeline/fetch_index.py --dry-run    # print, write nothing
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import index_calc as calc  # noqa: E402
import index_config as ic  # noqa: E402
import index_sources as src  # noqa: E402

try:
    import requests  # noqa: E402
except ImportError:
    requests = None


def log(msg: str) -> None:
    print(msg, file=sys.stderr)


def history_row(d: date, r: dict, backfilled: bool) -> dict:
    g = {x["k"]: x["s"] for x in r["groups"]}
    return {"date": calc.d2s(d), "value": r["value"], "climate": g.get("climate", ""), "tao": g.get("tao", ""),
            "net": g.get("net", ""), "social": g.get("social", ""), "coverage": f"{r['coverage']:.2f}",
            "backfilled": "1" if backfilled else "0", "method": "v2"}


def run(offline: bool = False, dry_run: bool = False, now: datetime | None = None, session=None,
        inputs_file: Path = ic.INPUTS_FILE, history_file: Path = ic.HISTORY_FILE,
        output_file: Path = ic.OUTPUT_FILE) -> dict:
    now = now or datetime.now(timezone.utc)
    today = now.date()
    notes: list[str] = []

    store = calc.read_store(inputs_file)
    if not offline:
        if session is None:
            if requests is None:
                raise SystemExit("Install requests (pip install -r pipeline/requirements.txt) or use --offline.")
            session = requests.Session()
        fresh = src.fetch_all(session, now, lambda m: (log(m), notes.append(m)))
        calc.merge(store, fresh)
    else:
        calc.merge(store, src.x_mood(ic.X_MOOD_FILE))
    series = calc.derive(store)

    hist = calc.read_history(history_file)
    # Fill in missing days of the last 90 once, from the readings as they stood on each day.
    filled = 0
    for back in range(ic.BACKFILL_DAYS, 0, -1):
        d = today - timedelta(days=back)
        if calc.d2s(d) in hist:
            continue
        r = calc.compute(series, d)
        if r:
            hist[calc.d2s(d)] = history_row(d, r, backfilled=True)
            filled += 1
    if filled:
        notes.append(f"Filled in {filled} earlier days from stored readings")

    result = calc.compute(series, today)
    if result is None:
        raise SystemExit("Too few inputs available today to work out TAOindex; nothing written.")
    hist[calc.d2s(today)] = history_row(today, result, backfilled=False)

    def past(days):
        row = hist.get(calc.d2s(today - timedelta(days=days)))
        return int(row["value"]) if row and str(row.get("value", "")).strip() else None

    value = result["value"]
    comps = []
    for c in result["components"]:
        status = "ok" if c["weight_used"] >= c["w"] - 1e-9 else ("building" if c["score"] is not None else "missing")
        comps.append({
            "key": c["key"], "g": c["g"], "name": c["name"], "w": c["w"],
            "w_used": round(100 * c["weight_used"] / sum(x["weight_used"] for x in result["components"]), 1),
            "s": None if c["score"] is None else round(c["score"]),
            "days": c["days"], "reading": calc.label(c), "reading_date": c["date"], "status": status,
            "src": c["src"], **({"credit": c["credit"], "link": c["link"]} if c.get("credit") else {}),
        })
    building = [c["name"] for c in comps if c["status"] == "building"]
    missing = [c["name"] for c in comps if c["status"] == "missing"]
    if building:
        notes.append("Still building history, so counting for less: " + ", ".join(building))
    if missing:
        notes.append("No usable reading today: " + ", ".join(missing))

    recent = [hist[k] for k in sorted(hist)[-ic.HISTORY_OUT_DAYS:]]
    next_run = datetime.combine(today + timedelta(days=1), datetime.min.time(), tzinfo=timezone.utc) + timedelta(minutes=20)
    out = {
        "generated": now.replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "date": calc.d2s(today),
        "next_update": next_run.isoformat().replace("+00:00", "Z"),
        "method": "v2",
        "value": value,
        "zone": calc.zone(value),
        "yesterday": past(1),
        "week": past(7),
        "coverage": round(result["coverage"], 3),
        "groups": [{"k": g["k"], "name": g["name"], "w": g["w"], "w_used": g["w_used"], "s": g["s"]} for g in result["groups"]],
        "components": comps,
        "history": [{"date": r["date"], "value": int(r["value"]), "backfilled": r.get("backfilled") == "1"} for r in recent],
        "notes": notes,
    }

    summary = (f"TAOindex {calc.d2s(today)}: {value} ({out['zone']}); yesterday {out['yesterday']}, week ago {out['week']}; "
               f"inputs used {result['coverage']:.0%} of the weights\n" +
               "\n".join(f"  {c['name']:<22} {('-' if c['s'] is None else c['s']):>4}  weight {c['w_used']:>5}%  {c['reading']}" for c in comps))
    if dry_run:
        print(summary)
        return out
    calc.write_store(inputs_file, store, today)
    calc.write_history(history_file, hist)
    output_file.parent.mkdir(parents=True, exist_ok=True)
    output_file.write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    log(summary)
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--offline", action="store_true", help="use stored readings only")
    ap.add_argument("--dry-run", action="store_true", help="print, write nothing")
    a = ap.parse_args()
    run(offline=a.offline, dry_run=a.dry_run)


if __name__ == "__main__":
    main()
