"""Fetchers for the TAOindex inputs. Each returns {series_key: {"YYYY-MM-DD": value}}.

Every source is free and needs no key. A source that fails raises SourceError; the job then
carries on with the readings it already has.
"""
from __future__ import annotations

import csv
import io
import time
from datetime import date, datetime, timedelta, timezone

import index_config as ic


class SourceError(Exception):
    pass


def _day(ts) -> str:
    """A date (YYYY-MM-DD, UTC) from seconds, milliseconds or an ISO string."""
    if isinstance(ts, (int, float)) or (isinstance(ts, str) and ts.strip().lstrip("-").isdigit()):
        t = float(ts)
        if t > 1e11:
            t /= 1000
        return datetime.fromtimestamp(t, tz=timezone.utc).date().isoformat()
    s = str(ts).strip().replace("Z", "+00:00")
    return datetime.fromisoformat(s).astimezone(timezone.utc).date().isoformat() if "T" in s else s[:10]


def _num(v):
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if f == f else None   # drop NaN


def _get(session, url, **kw):
    try:
        r = session.get(url, timeout=ic.TIMEOUT, headers={"User-Agent": ic.UA, "Accept": "application/json, text/csv"}, **kw)
    except Exception as e:  # noqa: BLE001
        raise SourceError(f"{e.__class__.__name__}: {e}") from e
    if r.status_code != 200:
        raise SourceError(f"HTTP {r.status_code}")
    return r


def fng(session) -> dict:
    j = _get(session, ic.URLS["fng"]).json()
    out = {}
    for item in j.get("data") or []:
        v = _num(item.get("value"))
        if v is not None:
            out[_day(item["timestamp"])] = v
    if not out:
        raise SourceError("no readings")
    return {"crypto_fg": out}


def vix(session) -> dict:
    text = _get(session, ic.URLS["vix"]).text
    out = {}
    for r in csv.DictReader(io.StringIO(text)):
        r = {k.strip().upper(): v for k, v in r.items() if k}
        v = _num(r.get("CLOSE"))
        d = (r.get("DATE") or "").strip()
        if v is None or not d:
            continue
        try:
            day = datetime.strptime(d, "%m/%d/%Y").date().isoformat()
        except ValueError:
            day = d[:10]
        out[day] = v
    if not out:
        raise SourceError("no readings")
    return {"vix": out}


def dvol(session, now: datetime) -> dict:
    end = int(now.timestamp() * 1000)
    start = int((now - timedelta(days=400)).timestamp() * 1000)
    out = {}
    for _ in range(5):
        j = _get(session, ic.URLS["dvol"], params={"currency": "BTC", "start_timestamp": start,
                                                   "end_timestamp": end, "resolution": "1D"}).json()
        res = j.get("result") or {}
        for row in res.get("data") or []:
            v = _num(row[4]) if len(row) > 4 else None
            if v is not None:
                out[_day(row[0])] = v
        cont = res.get("continuation")
        if not cont or int(cont) >= end:
            break
        end = int(cont)
    if not out:
        raise SourceError("no readings")
    return {"dvol": out}


def coingecko(session) -> dict:
    out = {}
    for coin, key in (("bittensor", "tao_usd"), ("bitcoin", "btc_usd")):
        j = _get(session, ic.URLS["coingecko"].format(id=coin)).json()
        series = {}
        for ts, price in j.get("prices") or []:
            v = _num(price)
            if v:
                series[_day(ts)] = v      # the last point of a day wins, so today is the latest price
        if not series:
            raise SourceError(f"no prices for {coin}")
        out[key] = series
        time.sleep(ic.CG_PAUSE)           # stay well inside the free rate limit
    return out


def hyperliquid_funding(session, now: datetime) -> dict:
    """Daily average of the hourly funding rate on the TAO perpetual."""
    start = int((now - timedelta(days=400)).timestamp() * 1000)
    end = int(now.timestamp() * 1000)
    by_day: dict[str, list[float]] = {}
    for _ in range(60):
        try:
            r = session.post(ic.URLS["hyperliquid"], json={"type": "fundingHistory", "coin": ic.PERP_COIN,
                                                         "startTime": start, "endTime": end},
                             timeout=ic.TIMEOUT, headers={"User-Agent": ic.UA})
        except Exception as e:  # noqa: BLE001
            raise SourceError(f"{e.__class__.__name__}: {e}") from e
        if r.status_code != 200:
            raise SourceError(f"HTTP {r.status_code}")
        rows = r.json() or []
        if not isinstance(rows, list) or not rows:
            break
        last = start
        for row in rows:
            v = _num(row.get("fundingRate"))
            t = int(row.get("time", 0))
            if v is not None and t:
                by_day.setdefault(_day(t), []).append(v)
                last = max(last, t)
        if last <= start or last >= end - 3600_000:
            break
        start = last + 1
        time.sleep(0.3)
    if not by_day:
        raise SourceError(f"no funding history for {ic.PERP_COIN}")
    return {"funding": {d: sum(v) / len(v) for d, v in by_day.items()}}


def tmc_chain(session) -> dict:
    rows = _get(session, ic.URLS["tmc_chain"]).json()
    if isinstance(rows, dict):
        rows = rows.get("results") or rows.get("data") or []
    share, held = {}, {}
    for r in rows:
        if not r.get("ts"):
            continue
        d = _day(r["ts"])
        sub, root = _num(r.get("tao_in_subnets_percent")), _num(r.get("tao_on_root_percent"))
        if sub is None or root is None:
            sub, root = _num(r.get("total_subnet_tao")), _num(r.get("root_amount"))
        if sub is not None and root is not None and sub + root > 0:
            share[d] = sub / (sub + root)
        t = _num(r.get("total_subnet_tao"))
        if t:
            held[d] = t
    if not share and not held:
        raise SourceError("no chain readings")
    return {"subnet_share": share, "subnet_tao": held}


def tmc_breadth(session, today: date) -> dict:
    rows = _get(session, ic.URLS["tmc_table"]).json()
    if isinstance(rows, dict):
        rows = rows.get("results") or rows.get("data") or []
    changes = []
    for r in rows:
        if r.get("subnet") in (0, "0") or r.get("is_active") is False:
            continue
        v = _num(r.get("price_difference_week"))
        if v is not None:
            changes.append(v)
    if len(changes) < 10:
        raise SourceError(f"only {len(changes)} subnets with a weekly price change")
    return {"breadth": {today.isoformat(): sum(c > 0 for c in changes) / len(changes)}}


def wiki(session, today: date) -> dict:
    start = (today - timedelta(days=420)).strftime("%Y%m%d")
    end = today.strftime("%Y%m%d")
    j = _get(session, ic.URLS["wiki"].format(article=ic.WIKI_ARTICLE, start=start, end=end)).json()
    out = {}
    for item in j.get("items") or []:
        v = _num(item.get("views"))
        ts = str(item.get("timestamp", ""))
        if v is not None and len(ts) >= 8:
            out[f"{ts[:4]}-{ts[4:6]}-{ts[6:8]}"] = v
    if not out:
        raise SourceError("no page views")
    return {"wiki_views": out}


def x_mood(path) -> dict:
    out = {}
    try:
        with open(path, newline="", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                v = _num(r.get("mood"))
                if v is not None:
                    out[r["date"]] = v
    except FileNotFoundError:
        pass
    return {"x_mood": out}


def fetch_all(session, now: datetime, log) -> dict:
    today = now.date()
    calls = [
        ("Alternative.me", lambda: fng(session)),
        ("Cboe VIX", lambda: vix(session)),
        ("Deribit DVOL", lambda: dvol(session, now)),
        ("CoinGecko", lambda: coingecko(session)),
        ("Hyperliquid", lambda: hyperliquid_funding(session, now)),
        ("TaoMarketCap chain", lambda: tmc_chain(session)),
        ("TaoMarketCap subnets", lambda: tmc_breadth(session, today)),
        ("Wikimedia", lambda: wiki(session, today)),
    ]
    got = {}
    for name, fn in calls:
        try:
            part = fn()
            got.update(part)
            log(f"{name}: " + ", ".join(f"{k} {len(v)} days" for k, v in part.items()))
        except SourceError as e:
            log(f"{name}: skipped ({e})")
        except Exception as e:  # noqa: BLE001 - an unexpected format must not stop the index
            log(f"{name}: skipped ({e.__class__.__name__}: {e})")
    got.update(x_mood(ic.X_MOOD_FILE))
    return got
