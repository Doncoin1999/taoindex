"""Pure calculations for TAOrevenues: per-subnet run rates, totals, categories and the forecast.

Nothing here touches the network, so it is easy to test.

Three kinds of figure exist for a subnet, each an annual run rate in US dollars:
  reported  revenue the team publishes itself (dashboards, reports); not verified
  onchain   money visible on the Bittensor chain: alpha buybacks and Gamma payments
  estimate  a third party's estimate, such as the SubConnect Revenue Index

The best figure for a subnet is the reported one when it exists, otherwise the third-party
estimate, otherwise the on-chain one; never less than what is visible on chain.
"""
from __future__ import annotations

import csv
import math
from dataclasses import dataclass, field
from datetime import date, timedelta

import revenue_config as rc

METRICS = ("reported", "onchain", "estimate")
MONTH_DAYS = 30.4375


@dataclass
class Obs:
    date: date
    key: str            # netuid as text, or "other"
    name: str
    category: str
    metric: str
    value: float
    low: float | None = None
    high: float | None = None
    source: str = ""
    url: str = ""
    note: str = ""


@dataclass
class Point:
    date: date
    value: float
    source: str = ""
    url: str = ""
    method: str = "external"      # external | taoindex
    low: float | None = None
    high: float | None = None


def _num(s):
    s = (s or "").strip().replace("_", "")
    if not s:
        return None
    v = float(s)
    if math.isnan(v) or v < 0:
        raise ValueError(f"bad amount {s!r}")
    return v


def parse_date(s: str) -> date:
    return date.fromisoformat(s.strip()[:10])


def read_observations(path) -> list[Obs]:
    out = []
    with open(path, newline="", encoding="utf-8") as f:
        for i, r in enumerate(csv.DictReader(f), start=2):
            metric = (r.get("metric") or "").strip().lower()
            if metric not in METRICS:
                raise ValueError(f"{path} line {i}: metric must be one of {METRICS}, got {metric!r}")
            key = (r.get("netuid") or "").strip().lower()
            if not (key.isdigit() or key == "other"):
                raise ValueError(f"{path} line {i}: netuid must be a number or 'other'")
            value = _num(r.get("annualized_usd"))
            if value is None:
                raise ValueError(f"{path} line {i}: annualized_usd is empty")
            out.append(Obs(parse_date(r["date"]), key, (r.get("name") or "").strip() or f"SN{key}",
                           (r.get("category") or "Other").strip() or "Other", metric, value,
                           _num(r.get("low_usd")), _num(r.get("high_usd")),
                           (r.get("source") or "").strip(), (r.get("url") or "").strip(), (r.get("note") or "").strip()))
    return out


def read_history(path) -> list[Point]:
    out = []
    try:
        f = open(path, newline="", encoding="utf-8")
    except FileNotFoundError:
        return out
    with f:
        for r in csv.DictReader(f):
            v = _num(r.get("run_rate_usd"))
            if v is None:
                continue
            out.append(Point(parse_date(r["date"]), v, (r.get("source") or "").strip(), (r.get("url") or "").strip(),
                             (r.get("method") or "external").strip() or "external", _num(r.get("low_usd")), _num(r.get("high_usd"))))
    out.sort(key=lambda p: p.date)
    return out


def write_history(path, points: list[Point]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["date", "run_rate_usd", "low_usd", "high_usd", "source", "url", "method"])
        for p in sorted(points, key=lambda p: p.date):
            w.writerow([p.date.isoformat(), _fmt_num(p.value), _fmt_num(p.low), _fmt_num(p.high), p.source, p.url, p.method])


def _fmt_num(v):
    if v is None:
        return ""
    return str(int(round(v)))


def upsert_own_point(history: list[Point], point: Point) -> list[Point]:
    """Keep one TAOindex point per calendar month: the newest replaces an older one."""
    month = point.date.strftime("%Y-%m")
    kept = [p for p in history if not (p.method == "taoindex" and p.date.strftime("%Y-%m") == month)]
    return sorted(kept + [point], key=lambda p: p.date)


# ---------- Gamma ----------

def read_gamma(path) -> list[tuple[date, int, float]]:
    rows = []
    try:
        f = open(path, newline="", encoding="utf-8")
    except FileNotFoundError:
        return rows
    with f:
        for r in csv.DictReader(f):
            try:
                rows.append((parse_date(r["date"]), int(r["netuid"]), float(r["spent_gamma"])))
            except (KeyError, ValueError):
                continue
    return rows


def write_gamma(path, rows) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["date", "netuid", "spent_gamma"])
        for d, n, v in sorted(rows):
            w.writerow([d.isoformat(), n, f"{v:.2f}"])


def upsert_gamma(rows, day: date, netuid: int, spent: float):
    rows = [r for r in rows if not (r[0] == day and r[1] == netuid)]
    rows.append((day, netuid, spent))
    return rows


def gamma_run_rates(rows, as_of: date, min_days: int = 14, window_days: int = 30) -> dict[str, dict]:
    """Annual run rate of Gamma spending per subnet, from cumulative snapshots.

    One Gamma is worth one dollar when it is minted, so spending in Gamma is spending in dollars.
    """
    by = {}
    for d, n, v in rows:
        if d <= as_of:
            by.setdefault(n, []).append((d, v))
    out = {}
    for n, series in by.items():
        series.sort()
        d1, v1 = series[-1]
        if (as_of - d1).days > 3:
            continue                      # the newest snapshot is too old to describe today
        target = d1 - timedelta(days=window_days)
        earlier = [(d, v) for d, v in series if (d1 - d).days >= min_days]
        if not earlier:
            continue
        d0, v0 = min(earlier, key=lambda dv: abs((dv[0] - target).days))
        days = (d1 - d0).days
        spent = max(0.0, v1 - v0)        # cumulative, so it never goes down; a reset counts as zero
        out[str(n)] = {"run_rate": spent / days * 365, "days": days, "date": d1}
    return out


# ---------- per-subnet ----------

def _max_age(metric):
    return {"reported": rc.MAX_AGE_REPORTED, "onchain": rc.MAX_AGE_ONCHAIN, "estimate": rc.MAX_AGE_ESTIMATE}[metric]


def latest(obs: list[Obs], as_of: date) -> dict[str, dict[str, Obs]]:
    """Newest usable observation per subnet and metric, as of a date."""
    best: dict[str, dict[str, Obs]] = {}
    for o in obs:
        age = (as_of - o.date).days
        if age < 0 or age > _max_age(o.metric):
            continue
        cur = best.setdefault(o.key, {}).get(o.metric)
        if cur is None or o.date >= cur.date:
            best[o.key][o.metric] = o
    return best


def estimate_subnet(m: dict[str, Obs], as_of: date, gamma: dict | None = None) -> dict | None:
    reported, onchain, estimate = m.get("reported"), m.get("onchain"), m.get("estimate")
    onchain_v = onchain.value if onchain else None
    onchain_from = "published" if onchain else None
    if gamma and (onchain_v is None or gamma["run_rate"] > onchain_v):
        onchain_v, onchain_from = gamma["run_rate"], "gamma"
    if reported:
        value, basis, used = reported.value, "reported", reported
    elif estimate:
        value, basis, used = estimate.value, "estimate", estimate
    elif onchain_v is not None:
        value, basis, used = onchain_v, "onchain", onchain
    else:
        return None
    if onchain_v is not None and onchain_v > value:
        value, basis = onchain_v, "onchain"
    if value <= 0:
        return None

    if reported and onchain_v and onchain_v >= rc.ONCHAIN_BACKING_FOR_HIGH * value:
        confidence = "High"           # the team reports it and a good part of it shows on chain
    elif basis in ("reported", "onchain"):
        confidence = "Medium"
    else:
        confidence = "Low"
    newest = max([o.date for o in (reported, onchain, estimate) if o] + ([gamma["date"]] if gamma else []))
    if basis != "onchain" and used and (as_of - used.date).days > rc.STALE_AFTER_DAYS:
        confidence = "Low"

    any_o = reported or estimate or onchain
    sources, seen = [], set()
    for o in (reported, onchain, estimate):
        if o and (o.source, o.url) not in seen:
            seen.add((o.source, o.url))
            sources.append({"name": o.source, "url": o.url, "date": o.date.isoformat()})
    if onchain_from == "gamma":
        sources.append({"name": "Gamma payments on chain (TaoMarketCap API)", "url": "https://taomarketcap.com/", "date": gamma["date"].isoformat()})
    return {
        "key": any_o.key if any_o else "",
        "name": any_o.name if any_o else "",
        "category": any_o.category if any_o else "Other",
        "run_rate": value,
        "basis": basis,
        "basis_date": _basis_date(basis, reported, estimate, onchain, onchain_from, gamma).isoformat(),
        "reported": reported.value if reported else None,
        "onchain": onchain_v,
        "onchain_from": onchain_from,
        "estimate": estimate.value if estimate else None,
        "estimate_range": [estimate.low, estimate.high] if estimate and estimate.low is not None and estimate.high is not None else None,
        "confidence": confidence,
        "note": (used.note if used else "") or (onchain.note if onchain else ""),
        "sources": sources,
        "latest": newest.isoformat(),
    }


def _basis_date(basis, reported, estimate, onchain, onchain_from, gamma) -> date:
    if basis == "reported":
        return reported.date
    if basis == "estimate":
        return estimate.date
    return gamma["date"] if onchain_from == "gamma" else onchain.date


def build_subnets(obs: list[Obs], as_of: date, gamma_rr: dict | None = None) -> list[dict]:
    gamma_rr = gamma_rr or {}
    now = latest(obs, as_of)
    then = latest(obs, as_of - timedelta(days=30))
    keys = set(now) | set(gamma_rr)
    rows = []
    for k in keys:
        r = estimate_subnet(now.get(k, {}), as_of, gamma_rr.get(k))
        if not r:
            continue
        if not r["key"]:
            r["key"], r["name"] = k, f"SN{k}"
        prev = estimate_subnet(then.get(k, {}), as_of - timedelta(days=30)) if k in then else None
        # Only compare like with like: the same kind of figure, and a newer reading than a month ago.
        comparable = prev and prev["basis"] == r["basis"] and prev["basis_date"] != r["basis_date"] and prev["run_rate"] > 0
        r["change_30d"] = (r["run_rate"] / prev["run_rate"] - 1) if comparable else None
        rows.append(r)
    total = sum(r["run_rate"] for r in rows) or 1.0
    for r in rows:
        r["share"] = r["run_rate"] / total
    # Named subnets by size; the catch-all row last.
    rows.sort(key=lambda r: (r["key"] == "other", -r["run_rate"]))
    return rows


def categories(rows: list[dict]) -> list[dict]:
    total = sum(r["run_rate"] for r in rows) or 1.0
    sums: dict[str, float] = {}
    for r in rows:
        g = rc.CATEGORY_GROUPS.get(r["category"], "Other")
        sums[g] = sums.get(g, 0.0) + r["run_rate"]
    return [{"name": g, "run_rate": sums[g], "share": sums[g] / total} for g in rc.GROUP_ORDER if sums.get(g)]


# ---------- forecast ----------

def monthly_points(history: list[Point]) -> list[Point]:
    """One point per calendar month: the newest, and TAOindex's own when two share a day."""
    by: dict[str, Point] = {}
    for p in history:
        m = p.date.strftime("%Y-%m")
        cur = by.get(m)
        if cur is None or (p.date, p.method == "taoindex") > (cur.date, cur.method == "taoindex"):
            by[m] = p
    return [by[m] for m in sorted(by)]


def fit_growth(points: list[Point], half_life_months: float) -> float | None:
    """Weighted least-squares slope of log(run rate) per month; recent months weigh more."""
    if len(points) < 2:
        return None
    t0 = points[0].date
    xs = [(p.date - t0).days / MONTH_DAYS for p in points]
    ys = [math.log(p.value) for p in points]
    last = xs[-1]
    ws = [0.5 ** ((last - x) / half_life_months) for x in xs]
    sw = sum(ws)
    mx = sum(w * x for w, x in zip(ws, xs)) / sw
    my = sum(w * y for w, y in zip(ws, ys)) / sw
    sxx = sum(w * (x - mx) ** 2 for w, x in zip(ws, xs))
    if sxx <= 0:
        return None
    return sum(w * (x - mx) * (y - my) for w, x, y in zip(ws, xs, ys)) / sxx


def add_months(d: date, k: int) -> date:
    m = d.month - 1 + k
    y, m = d.year + m // 12, m % 12 + 1
    for day in (d.day, 30, 29, 28):
        try:
            return date(y, m, day)
        except ValueError:
            continue
    raise ValueError(d)


def path(r0: float, g0: float, long_run: float, half_life: float, months: int) -> list[float]:
    out, ln = [], math.log(r0)
    for k in range(1, months + 1):
        ln += long_run + (g0 - long_run) * 0.5 ** (k / half_life)
        out.append(math.exp(ln))
    return out


def forecast(history: list[Point], anchor: Point, emission_value: float | None = None) -> dict:
    pts = monthly_points(history)
    if len(pts) < rc.FORECAST_MIN_POINTS:
        return {"available": False, "reason": f"Needs at least {rc.FORECAST_MIN_POINTS} monthly readings; has {len(pts)}."}
    g_fit = fit_growth(pts, rc.FIT_HALF_LIFE_MONTHS)
    if g_fit is None:
        return {"available": False, "reason": "The readings are too close together to show a trend."}
    lo_c, hi_c = rc.GROWTH_CLAMP
    g0 = max(lo_c, min(hi_c, g_fit))
    n = rc.FORECAST_MONTHS
    paths = {}
    for name, s in rc.SCENARIOS.items():
        start = g0 * s["start"] if g0 >= 0 else g0 * (2 - s["start"])   # a falling trend: low falls faster
        paths[name] = path(anchor.value, start, s["long_run"], s["half_life"], n)
    months = []
    for k in range(n):
        lo, base, hi = sorted([paths["low"][k], paths["base"][k], paths["high"][k]])
        months.append({"date": add_months(anchor.date, k + 1).isoformat(), "low": round(lo), "base": round(base), "high": round(hi)})
    # Revenue earned over the next 12 months: the average run rate of each month, divided by 12.
    def next_year(vals):
        prev, total = anchor.value, 0.0
        for v in vals[:12]:
            total += (prev + v) / 2 / 12
            prev = v
        return round(total)
    breakeven = None
    if emission_value:
        for m in months:
            if m["base"] >= emission_value:
                breakeven = m["date"]
                break
    end = months[min(11, n - 1)]
    return {
        "available": True,
        "method": "Damped trend v1",
        "trend_per_month": math.exp(g_fit) - 1,
        "start_growth_per_month": math.exp(g0) - 1,
        "readings_used": len(pts),
        "scenarios": {k: {"start_share_of_trend": v["start"], "long_run_per_month": math.exp(v["long_run"]) - 1, "half_life_months": v["half_life"]} for k, v in rc.SCENARIOS.items()},
        "months": months,
        "in_12_months": {"date": end["date"], "low": end["low"], "base": end["base"], "high": end["high"]},
        "next_12_months_revenue": {k: next_year(paths[k]) for k in ("low", "base", "high")},
        "matches_emissions_base": breakeven,
    }
