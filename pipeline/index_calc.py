"""Pure calculations for TAOindex: derived series, scores, weights and the daily value.

Series are dicts of {"YYYY-MM-DD": float}. Nothing here touches the network.
"""
from __future__ import annotations

import csv
from datetime import date, timedelta

import index_config as ic


def d2s(d: date) -> str:
    return d.isoformat()


def s2d(s: str) -> date:
    return date.fromisoformat(s[:10])


# ---------- storage ----------

def read_store(path) -> dict[str, dict[str, float]]:
    store: dict[str, dict[str, float]] = {}
    try:
        with open(path, newline="", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                try:
                    store.setdefault(r["key"], {})[r["date"]] = float(r["value"])
                except (KeyError, ValueError):
                    continue
    except FileNotFoundError:
        pass
    return store


def merge(store: dict, fresh: dict) -> dict:
    for key, series in fresh.items():
        store.setdefault(key, {}).update(series)
    return store


def write_store(path, store: dict, today: date) -> None:
    oldest = d2s(today - timedelta(days=ic.KEEP_DAYS))
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["date", "key", "value"])
        for key in sorted(store):
            for d in sorted(store[key]):
                if oldest <= d <= d2s(today):
                    w.writerow([d, key, f"{store[key][d]:.8g}"])


def read_history(path) -> dict[str, dict]:
    out = {}
    try:
        with open(path, newline="", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                out[r["date"]] = r
    except FileNotFoundError:
        pass
    return out


HISTORY_FIELDS = ["date", "value", "climate", "tao", "net", "social", "coverage", "backfilled", "method"]


def write_history(path, hist: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=HISTORY_FIELDS, lineterminator="\n", extrasaction="ignore")
        w.writeheader()
        for d in sorted(hist):
            w.writerow(hist[d])


# ---------- derived series ----------

def _sorted(series: dict) -> list[tuple[str, float]]:
    return sorted((d, v) for d, v in series.items() if v is not None)


def _at_or_before(series: dict, d: date, max_gap: int) -> tuple[str, float] | None:
    for back in range(max_gap + 1):
        k = d2s(d - timedelta(days=back))
        if k in series:
            return k, series[k]
    return None


def momentum(prices: dict) -> dict:
    """Average of price against its 30- and 90-day moving averages."""
    pts = _sorted(prices)
    out = {}
    for i in range(89, len(pts)):
        p = pts[i][1]
        ma30 = sum(v for _, v in pts[i - 29:i + 1]) / 30
        ma90 = sum(v for _, v in pts[i - 89:i + 1]) / 90
        out[pts[i][0]] = ((p / ma30 - 1) + (p / ma90 - 1)) / 2
    return out


def change(series: dict, days: int, max_gap: int = 3) -> dict:
    """Relative change against the reading `days` earlier."""
    out = {}
    for d, v in series.items():
        prev = _at_or_before(series, s2d(d) - timedelta(days=days), max_gap)
        if prev and prev[1]:
            out[d] = v / prev[1] - 1
    return out


def ratio(a: dict, b: dict) -> dict:
    return {d: a[d] / b[d] for d in a if d in b and b[d]}


def rolling_mean(series: dict, days: int, min_points: int) -> dict:
    out = {}
    for d in series:
        end = s2d(d)
        vals = [series[k] for k in (d2s(end - timedelta(days=i)) for i in range(days)) if k in series]
        if len(vals) >= min_points:
            out[d] = sum(vals) / len(vals)
    return out


def derive(store: dict) -> dict[str, dict]:
    """The series each component is scored on."""
    g = store.get
    return {
        "crypto_fg": g("crypto_fg", {}),
        "vix": g("vix", {}),
        "dvol": g("dvol", {}),
        "momentum": momentum(g("tao_usd", {})),
        "tao_btc": change(ratio(g("tao_usd", {}), g("btc_usd", {})), 30),
        "derivatives": rolling_mean(g("funding", {}), 7, 5),
        "appetite": g("subnet_share", {}),
        "flow": change(g("subnet_tao", {}), 7),
        "breadth": g("breadth", {}),
        "x_mood": g("x_mood", {}),
        "attention": rolling_mean(g("tao_volume", {}), 7, 5),
    }


# ---------- scoring ----------

def percentile(series: dict, d: date) -> tuple[float, int, str, float] | None:
    """Where the latest reading (at most STALE_DAYS old) sits among the last WINDOW_DAYS days.

    Returns (score 0-100, days of history before it, date of the reading, reading)."""
    hit = _at_or_before(series, d, ic.STALE_DAYS)
    if not hit:
        return None
    day, v = hit
    lo = d2s(s2d(day) - timedelta(days=ic.WINDOW_DAYS))
    window = [x for k, x in series.items() if lo < k <= day]
    below = sum(x < v for x in window)
    equal = sum(x == v for x in window)
    return 100 * (below + 0.5 * equal) / len(window), len(window) - 1, day, v


def ramp(days: int | None) -> float:
    if days is None:
        return 1.0
    if days < ic.MIN_DAYS:
        return 0.0
    return min(1.0, days / ic.FULL_WEIGHT_DAYS)


def score_component(c: dict, series: dict[str, dict], d: date) -> dict:
    key, kind = c["key"], c["kind"]
    res = {"score": None, "days": None, "raw": None, "date": None}
    if kind == "raw":
        hit = _at_or_before(series[key], d, ic.STALE_DAYS)
        if hit:
            scale = 100 if key == "breadth" else 1
            res.update(score=max(0.0, min(100.0, hit[1] * scale)), raw=hit[1], date=hit[0])
    elif kind == "risk":
        subs = {}
        for k in ("vix", "dvol"):
            p = percentile(series[k], d)
            if p:
                subs[k] = p
        if subs:
            res.update(score=sum(100 - p[0] for p in subs.values()) / len(subs),
                       days=max(p[1] for p in subs.values()),
                       raw={k: p[3] for k, p in subs.items()},
                       date=max(p[2] for p in subs.values()))
    else:
        p = percentile(series[key], d)
        if p:
            res.update(score=p[0], days=p[1], raw=p[3], date=p[2])
    res["weight_used"] = c["w"] * ramp(res["days"]) if res["score"] is not None else 0.0
    return res


def compute(series: dict[str, dict], d: date) -> dict | None:
    comps = []
    for c in ic.COMPONENTS:
        comps.append({**c, **score_component(c, series, d)})
    total_w = sum(c["w"] for c in comps)
    used = sum(c["weight_used"] for c in comps)
    if used / total_w < ic.MIN_COVERAGE:
        return None

    def wavg(cs):
        w = sum(c["weight_used"] for c in cs)
        return round(sum(c["weight_used"] * c["score"] for c in cs if c["weight_used"]) / w) if w else None

    groups = []
    for g in ic.GROUPS:
        cs = [c for c in comps if c["g"] == g["k"]]
        groups.append({**g, "w": sum(c["w"] for c in cs), "s": wavg(cs),
                       "w_used": round(100 * sum(c["weight_used"] for c in cs) / used, 1)})
    return {"value": wavg(comps), "groups": groups, "components": comps, "coverage": used / total_w}


def zone(v: int) -> str:
    return next(name for hi, name in ic.ZONES if v <= hi)


def label(c: dict) -> str:
    """A short description of the reading behind a score."""
    r, k = c.get("raw"), c["key"]
    if r is None:
        return "No reading yet"
    try:
        return {
            "crypto_fg": lambda: f"{r:.0f} of 100",
            "risk": lambda: ", ".join(f"{n.upper()} {v:.1f}" for n, v in r.items()),
            "momentum": lambda: f"{r:+.1%} against its averages",
            "tao_btc": lambda: f"{r:+.1%} against Bitcoin in 30 days",
            "derivatives": lambda: f"funding {r * 24 * 365:+.1%} a year",
            "appetite": lambda: f"{r:.1%} of stake in subnet tokens",
            "flow": lambda: f"{r:+.1%} in 7 days",
            "breadth": lambda: f"{r:.0%} of subnets up over 7 days",
            "x_mood": lambda: f"{r:+.2f} on a scale from -1 to +1",
            "attention": lambda: f"${r / 1e6:,.0f}M traded a day",
        }[k]()
    except Exception:  # noqa: BLE001
        return ""
