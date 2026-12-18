"""Tests for the TAOrevenues job. Run from the repository root:  python -m unittest discover -s tests -v"""
import csv
import json
import sys
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "pipeline"))

import fetch_revenue  # noqa: E402
import revenue as rv  # noqa: E402

TODAY = date(2026, 12, 17)
AS_OF = date(2026, 12, 16)


def obs(key, metric, value, d=AS_OF, name=None, category="Compute", **kw):
    return rv.Obs(d, str(key), name or f"SN{key}", category, metric, float(value), **kw)


class FakeResponse:
    def __init__(self, payload, status=200, headers=None):
        self.payload, self.status_code, self.headers = payload, status, headers or {}

    def json(self):
        return self.payload

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")


class FakeSession:
    def __init__(self, routes):
        self.routes, self.calls = routes, []

    def get(self, url, **kw):
        self.calls.append(url)
        for part, resp in self.routes.items():
            if part in url:
                return resp
        return FakeResponse({}, 404)


class BestFigure(unittest.TestCase):
    def pick(self, *items, gamma=None):
        return rv.estimate_subnet(rv.latest(list(items), AS_OF).get(str(items[0].key), {}), AS_OF, gamma)

    def test_reported_wins_and_onchain_backing_gives_high(self):
        r = self.pick(obs(51, "reported", 42.4e6), obs(51, "onchain", 14.9e6), obs(51, "estimate", 9e6, d=date(2026, 9, 1)))
        self.assertEqual((r["basis"], r["run_rate"], r["confidence"]), ("reported", 42.4e6, "High"))

    def test_reported_without_chain_backing_is_medium(self):
        r = self.pick(obs(93, "reported", 134000), obs(93, "onchain", 0))
        self.assertEqual((r["basis"], r["confidence"]), ("reported", "Medium"))

    def test_onchain_is_a_floor(self):
        r = self.pick(obs(41, "reported", 782000), obs(41, "onchain", 1.1e6))
        self.assertEqual((r["basis"], r["run_rate"], r["confidence"]), ("onchain", 1.1e6, "High"))

    def test_estimate_used_when_team_does_not_report(self):
        r = self.pick(obs(64, "onchain", 446000), obs(64, "estimate", 4.5e6, d=date(2026, 9, 1)))
        self.assertEqual((r["basis"], r["run_rate"]), ("estimate", 4.5e6))
        self.assertEqual(r["confidence"], "Low")          # third-party and over 90 days old

    def test_old_figures_are_dropped(self):
        old = obs(3, "reported", 1e6, d=AS_OF - timedelta(days=200))
        self.assertEqual(rv.latest([old], AS_OF), {})

    def test_zero_only_is_not_listed(self):
        self.assertIsNone(self.pick(obs(44, "onchain", 0)))

    def test_gamma_raises_the_onchain_floor(self):
        g = {"run_rate": 3e6, "days": 30, "date": AS_OF}
        r = self.pick(obs(8, "onchain", 2.6e6), gamma=g)
        self.assertEqual((r["run_rate"], r["onchain_from"]), (3e6, "gamma"))


class Subnets(unittest.TestCase):
    def test_shares_sum_to_one_and_other_row_is_last(self):
        rows = rv.build_subnets([obs(51, "reported", 40e6), obs(4, "reported", 10e6), obs("other", "onchain", 50e6, name="Other")], AS_OF)
        self.assertAlmostEqual(sum(r["share"] for r in rows), 1.0)
        self.assertEqual(rows[-1]["key"], "other")
        self.assertEqual(rows[0]["key"], "51")

    def test_change_only_with_same_basis(self):
        items = [obs(51, "reported", 40e6, d=AS_OF - timedelta(days=31)), obs(51, "reported", 50e6),
                 obs(64, "estimate", 4e6, d=AS_OF - timedelta(days=40)), obs(64, "onchain", 9e6)]
        rows = {r["key"]: r for r in rv.build_subnets(items, AS_OF)}
        self.assertAlmostEqual(rows["51"]["change_30d"], 0.25)
        self.assertIsNone(rows["64"]["change_30d"])     # estimate then, on chain now: not comparable

    def test_no_change_when_the_same_old_reading_is_reused(self):
        items = [obs(64, "estimate", 4.5e6, d=AS_OF - timedelta(days=60))]
        self.assertIsNone(rv.build_subnets(items, AS_OF)[0]["change_30d"])

    def test_categories_follow_fixed_order(self):
        rows = rv.build_subnets([obs(8, "onchain", 1e6, category="Trading"), obs(51, "reported", 5e6), obs(9, "onchain", 1e6, category="Unknown")], AS_OF)
        self.assertEqual([c["name"] for c in rv.categories(rows)], ["Compute and inference", "Finance and prediction", "Other"])


class Gamma(unittest.TestCase):
    def test_run_rate_from_cumulative_snapshots(self):
        rows = [(AS_OF - timedelta(days=30), 51, 100_000.0), (AS_OF - timedelta(days=10), 51, 150_000.0), (AS_OF, 51, 200_000.0)]
        rr = rv.gamma_run_rates(rows, AS_OF)
        self.assertAlmostEqual(rr["51"]["run_rate"], 100_000 / 30 * 365)

    def test_needs_enough_history(self):
        rows = [(AS_OF - timedelta(days=5), 4, 10.0), (AS_OF, 4, 20.0)]
        self.assertEqual(rv.gamma_run_rates(rows, AS_OF, min_days=14), {})

    def test_fetch_reads_base_units(self):
        s = FakeSession({"/subnets/51/gamma/": FakeResponse({"gamma_enabled": True, "spent": "116040000000000"})})
        self.assertAlmostEqual(fetch_revenue.fetch_gamma_spent(s, 51), 116040.0)
        self.assertIsNone(fetch_revenue.fetch_gamma_spent(s, 99))   # 404


class Forecast(unittest.TestCase):
    HISTORY = [rv.Point(date(2026, 9, 1), 35e6), rv.Point(date(2026, 10, 1), 50e6), rv.Point(date(2026, 11, 1), 70e6)]

    def test_band_is_ordered_and_grows(self):
        anchor = rv.Point(AS_OF, 68.7e6, method="taoindex")
        f = rv.forecast(self.HISTORY + [anchor], anchor)
        self.assertTrue(f["available"])
        self.assertEqual(len(f["months"]), 12)
        for m in f["months"]:
            self.assertLessEqual(m["low"], m["base"])
            self.assertLessEqual(m["base"], m["high"])
        bases = [m["base"] for m in f["months"]]
        self.assertEqual(bases, sorted(bases))
        self.assertLess(f["in_12_months"]["base"], 68.7e6 * 6)      # damping keeps it from exploding

    def test_runaway_growth_is_clamped(self):
        pts = [rv.Point(date(2026, 9, 1), 1e6), rv.Point(date(2026, 10, 1), 10e6), rv.Point(date(2026, 11, 1), 100e6)]
        f = rv.forecast(pts, pts[-1])
        self.assertLessEqual(f["start_growth_per_month"], 0.35)

    def test_falling_trend_has_low_below_base(self):
        pts = [rv.Point(date(2026, 9, 1), 80e6), rv.Point(date(2026, 10, 1), 70e6), rv.Point(date(2026, 11, 1), 60e6)]
        f = rv.forecast(pts, pts[-1])
        self.assertLess(f["in_12_months"]["low"], f["in_12_months"]["base"])

    def test_needs_three_months(self):
        f = rv.forecast(self.HISTORY[:2], self.HISTORY[1])
        self.assertFalse(f["available"])

    def test_one_own_point_per_month(self):
        h = rv.upsert_own_point(self.HISTORY, rv.Point(date(2026, 12, 10), 60e6, method="taoindex"))
        h = rv.upsert_own_point(h, rv.Point(date(2026, 12, 16), 68e6, method="taoindex"))
        own = [p for p in h if p.method == "taoindex"]
        self.assertEqual([(p.date, p.value) for p in own], [(date(2026, 12, 16), 68e6)])

    def test_add_months_handles_short_months(self):
        self.assertEqual(rv.add_months(date(2027, 1, 31), 1), date(2027, 2, 28))


class EndToEnd(unittest.TestCase):
    def test_offline_run_writes_files(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            out = fetch_revenue.run(offline=True, today=TODAY,
                                    observations_file=ROOT / "data/revenue_observations.csv",
                                    history_file=self._copy(ROOT / "data/revenue_history.csv", d / "h.csv"),
                                    gamma_file=d / "g.csv", feeds_file=d / "none.json", output_file=d / "revenue.json")
            saved = json.loads((d / "revenue.json").read_text())
            self.assertEqual(saved["as_of"], "2026-12-16")
            self.assertEqual(saved["total"]["run_rate"], out["total"]["run_rate"])
            self.assertTrue(saved["forecast"]["available"])
            self.assertEqual(sum(1 for r in csv.DictReader((d / "h.csv").read_text().splitlines()) if r["method"] == "taoindex"), 1)
            for key in ("total", "emissions", "history", "subnets", "categories", "sources"):
                self.assertIn(key, saved)

    def test_feed_values_are_read(self):
        with tempfile.TemporaryDirectory() as d:
            feeds = Path(d) / "feeds.json"
            feeds.write_text(json.dumps([{"netuid": 62, "name": "Ridges", "category": "Agents", "metric": "reported",
                                          "url": "https://example.org/rev.json", "path": "data.0.annual", "multiplier": 12}]))
            s = FakeSession({"example.org": FakeResponse({"data": [{"annual": 100000}]})})
            got = fetch_revenue.read_feeds(feeds, s, TODAY)
            self.assertEqual((got[0].key, got[0].value), ("62", 1_200_000.0))

    def test_bad_feed_is_skipped(self):
        with tempfile.TemporaryDirectory() as d:
            feeds = Path(d) / "feeds.json"
            feeds.write_text(json.dumps([{"netuid": 1, "url": "http://insecure.example/x", "path": "a"}]))
            self.assertEqual(fetch_revenue.read_feeds(feeds, FakeSession({}), TODAY), [])

    @staticmethod
    def _copy(src, dst):
        dst.write_text(Path(src).read_text())
        return dst


if __name__ == "__main__":
    unittest.main()
