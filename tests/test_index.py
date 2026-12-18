"""Tests for the TAOindex job, with made-up readings. Run: python -m unittest discover -s tests"""
import csv
import json
import math
import os
import sys
import tempfile
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "pipeline"))
os.environ["IDX_CG_PAUSE_SECONDS"] = "0"

import index_calc as calc  # noqa: E402
import index_config as ic  # noqa: E402
import index_sources as src  # noqa: E402
import mood  # noqa: E402
import fetch_index  # noqa: E402

ic.CG_PAUSE = 0
src.time.sleep = lambda s: None   # no pauses between pages in tests
NOW = datetime(2026, 12, 19, 0, 20, tzinfo=timezone.utc)
TODAY = NOW.date()


def days(n, end=TODAY):
    return [end - timedelta(days=i) for i in range(n - 1, -1, -1)]


def wave(i, base, amp, period=60):
    return base + amp * math.sin(i / period * 2 * math.pi)


class Resp:
    def __init__(self, payload=None, text=None, status=200):
        self.payload, self.text, self.status_code = payload, text or "", status

    def json(self):
        return self.payload


class FakeSession:
    """Answers each source with a year of made-up but plausible readings."""

    def __init__(self, broken=()):
        self.broken = set(broken)

    def get(self, url, params=None, **kw):
        if any(b in url for b in self.broken):
            return Resp(status=503)
        ds = days(400)
        if "alternative.me" in url:
            data = [{"value": str(int(wave(i, 50, 40))), "timestamp": str(int(datetime(d.year, d.month, d.day, tzinfo=timezone.utc).timestamp()))}
                    for i, d in enumerate(ds)][::-1]
            data[0]["value"] = "6"   # today: extreme fear
            return Resp({"data": data})
        if "VIX_History" in url:
            rows = ["DATE,OPEN,HIGH,LOW,CLOSE"] + [f"{d:%m/%d/%Y},1,1,1,{wave(i, 18, 6):.2f}" for i, d in enumerate(ds) if d.weekday() < 5]
            return Resp(text="\n".join(rows))
        if "deribit" in url:
            data = [[int(datetime(d.year, d.month, d.day, tzinfo=timezone.utc).timestamp() * 1000), 1, 1, 1, wave(i, 50, 15)] for i, d in enumerate(ds)]
            return Resp({"result": {"data": data, "continuation": None}})
        if "coingecko" in url:
            base = 300 if "bittensor" in url else 90000
            prices = [[int(datetime(d.year, d.month, d.day, tzinfo=timezone.utc).timestamp() * 1000), wave(i, base, base * .3, 90)] for i, d in enumerate(ds[-366:])]
            return Resp({"prices": prices})
        if "analytics/chain" in url:
            return Resp([{"ts": f"{d}T23:59:59Z", "tao_in_subnets_percent": wave(i, 30, 5), "tao_on_root_percent": 40,
                          "total_subnet_tao": wave(i, 1e6, 2e5, 45), "root_amount": 2e6} for i, d in enumerate(ds[-366:])])
        if "subnets/table" in url:
            return Resp([{"subnet": 0, "price_difference_week": 1}] +
                        [{"subnet": n, "is_active": True, "price_difference_week": (-5 if n % 3 else 4)} for n in range(1, 61)])
        if "wikimedia" in url:
            return Resp({"items": [{"timestamp": f"{d:%Y%m%d}00", "views": int(wave(i, 400, 150))} for i, d in enumerate(ds)]})
        return Resp(status=404)

    def post(self, url, json=None, **kw):
        if "hyperliquid" in self.broken:
            return Resp(status=503)
        start = json["startTime"]
        out = []
        t = start
        end = int(NOW.timestamp() * 1000)
        while t < end and len(out) < 500:
            i = (t - start) // 3600_000
            out.append({"coin": "TAO", "fundingRate": f"{0.00001 * math.sin(i / 700):.8f}", "premium": "0", "time": t})
            t += 3600_000
        return Resp(out)


class Scores(unittest.TestCase):
    def test_percentile(self):
        s = {calc.d2s(d): float(i) for i, d in enumerate(days(101))}
        score, n, day, v = calc.percentile(s, TODAY)
        self.assertEqual((n, v), (100, 100.0))
        self.assertAlmostEqual(score, 100 * (100 + 0.5) / 101)

    def test_stale_reading_is_not_used(self):
        s = {calc.d2s(TODAY - timedelta(days=10)): 5.0}
        self.assertIsNone(calc.percentile(s, TODAY))

    def test_ramp(self):
        self.assertEqual(calc.ramp(5), 0)
        self.assertAlmostEqual(calc.ramp(30), 0.5)
        self.assertEqual(calc.ramp(200), 1)
        self.assertEqual(calc.ramp(None), 1)

    def test_momentum_and_change(self):
        prices = {calc.d2s(d): 100.0 for d in days(120)}
        prices[calc.d2s(TODAY)] = 110.0
        self.assertGreater(calc.momentum(prices)[calc.d2s(TODAY)], 0.09)
        self.assertAlmostEqual(calc.change({"2026-12-01": 100.0, "2026-12-08": 90.0}, 7)["2026-12-08"], -0.1)

    def test_weights_shrink_when_history_is_short(self):
        series = {k: {} for k in calc.derive({})}
        series["crypto_fg"] = {calc.d2s(TODAY): 10.0}
        series["breadth"] = {calc.d2s(TODAY): 0.3}
        series["x_mood"] = {calc.d2s(d): 0.1 * i for i, d in enumerate(days(20))}   # 19 days of history
        r = calc.compute(series, TODAY)
        self.assertIsNone(r)    # 20 + 5 + a little of 7 is below the 40% coverage floor
        series["appetite"] = {calc.d2s(d): float(i) for i, d in enumerate(days(200))}
        series["vix"] = {calc.d2s(d): float(i) for i, d in enumerate(days(200))}
        r = calc.compute(series, TODAY)
        mood_c = next(c for c in r["components"] if c["key"] == "x_mood")
        self.assertAlmostEqual(mood_c["weight_used"], 7 * 19 / 60)
        self.assertTrue(0 <= r["value"] <= 100)


class Mood(unittest.TestCase):
    def test_post_and_day(self):
        self.assertEqual(mood.post_mood("TAO looks bullish, time to buy"), 1.0)
        self.assertEqual(mood.post_mood("dump incoming, bearish"), -1.0)
        self.assertIsNone(mood.post_mood("Subtensor release notes"))
        n, m = mood.day_mood([{"text": "bullish"}, {"text": "bearish crash"}, {"text": "hello"}], lambda p: (100, False))
        self.assertEqual(n, 2)
        self.assertAlmostEqual(m, 0.0)


class EndToEnd(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        d = Path(self.dir.name)
        self.files = dict(inputs_file=d / "inputs.csv", history_file=d / "history.csv", output_file=d / "index.json")
        self._mood = ic.X_MOOD_FILE
        ic.X_MOOD_FILE = d / "x_mood.csv"

    def tearDown(self):
        ic.X_MOOD_FILE = self._mood
        self.dir.cleanup()

    def test_first_run_backfills_and_writes(self):
        out = fetch_index.run(session=FakeSession(), now=NOW, **self.files)
        self.assertTrue(0 <= out["value"] <= 100)
        self.assertEqual(len(out["history"]), 90)
        self.assertFalse(out["history"][-1]["backfilled"])
        self.assertTrue(out["history"][0]["backfilled"])
        self.assertIsNotNone(out["yesterday"])
        fg = next(c for c in out["components"] if c["key"] == "crypto_fg")
        self.assertEqual(fg["s"], 6)
        breadth = next(c for c in out["components"] if c["key"] == "breadth")
        self.assertEqual(breadth["s"], 33)          # 20 of 60 subnets up
        mood_c = next(c for c in out["components"] if c["key"] == "x_mood")
        self.assertEqual(mood_c["status"], "missing")
        self.assertAlmostEqual(sum(c["w_used"] for c in out["components"]), 100, delta=0.5)
        saved = json.loads(self.files["output_file"].read_text())
        self.assertEqual(saved["value"], out["value"])

    def test_published_days_are_not_rewritten(self):
        fetch_index.run(session=FakeSession(), now=NOW, **self.files)
        first = {r["date"]: r["value"] for r in csv.DictReader(self.files["history_file"].read_text().splitlines())}
        # Next day, with different readings for the past: earlier values must stay.
        fetch_index.run(session=FakeSession(broken=("deribit",)), now=NOW + timedelta(days=1), **self.files)
        rows = {r["date"]: r["value"] for r in csv.DictReader(self.files["history_file"].read_text().splitlines())}
        for d, v in first.items():
            self.assertEqual(rows[d], v)
        self.assertIn(calc.d2s(TODAY + timedelta(days=1)), rows)

    def test_a_failing_source_uses_stored_readings(self):
        fetch_index.run(session=FakeSession(), now=NOW, **self.files)
        out = fetch_index.run(session=FakeSession(broken=("alternative.me", "coingecko", "hyperliquid")),
                              now=NOW + timedelta(hours=1), **self.files)
        fg = next(c for c in out["components"] if c["key"] == "crypto_fg")
        self.assertEqual(fg["s"], 6)                 # yesterday's stored reading is still fresh enough
        self.assertTrue(any("skipped" in n for n in out["notes"]))

    def test_offline_needs_stored_readings(self):
        with self.assertRaises(SystemExit):
            fetch_index.run(offline=True, now=NOW, **self.files)

    def test_sources_parse(self):
        s = FakeSession()
        self.assertIn(calc.d2s(TODAY), src.fng(s)["crypto_fg"])
        self.assertGreater(len(src.vix(s)["vix"]), 200)
        self.assertGreater(len(src.hyperliquid_funding(s, NOW)["funding"]), 300)
        self.assertAlmostEqual(src.tmc_breadth(s, TODAY)["breadth"][calc.d2s(TODAY)], 20 / 60)


if __name__ == "__main__":
    unittest.main()
