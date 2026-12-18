"""Run from the repository root:  python -m unittest discover -s tests -v"""
import json
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "pipeline"))

import config  # noqa: E402
import fetch_x  # noqa: E402
import ranking  # noqa: E402
from xsources import from_desearch, from_sn13, iso  # noqa: E402

NOW = datetime(2026, 12, 17, 12, 0, tzinfo=timezone.utc)


def post(pid, handle, text, views, likes=100, minutes=60, **flags):
    p = from_desearch({
        "id": pid, "url": f"https://x.com/{handle}/status/{pid}", "text": text,
        "created_at": iso(NOW - timedelta(minutes=minutes)), "view_count": views, "like_count": likes,
        "retweet_count": 10, "reply_count": 5, "quote_count": 1,
        "user": {"username": handle, "name": handle.title()},
    }, NOW)
    p.update(flags)
    return p


class Relevance(unittest.TestCase):
    def test_clear_bittensor_posts_pass(self):
        for text in ["Bittensor subnets keep growing", "$TAO looks strong", "New dTAO pool on SN64",
                     "TAO validators rotate stake into subnets"]:
            self.assertTrue(ranking.is_relevant(text), text)

    def test_other_tao_is_rejected(self):
        for text in ["The Tao of morning yoga", "Reading the Tao Te Ching again", "Terence Tao on primes"]:
            self.assertFalse(ranking.is_relevant(text), text)

    def test_giveaways_are_flagged(self):
        self.assertTrue(ranking.is_spammy("Huge $TAO giveaway! Claim now"))
        self.assertFalse(ranking.is_spammy("Bittensor halving recap"))


class Scoring(unittest.TestCase):
    def test_missing_views_are_estimated_from_likes(self):
        p = post("1", "a", "Bittensor", None, likes=300)
        self.assertEqual(ranking.views_of(p), (int(300 * config.VIEWS_PER_LIKE), True))

    def test_bought_reach_is_detected(self):
        p = post("1", "a", "Bittensor is the future", 250000, likes=10)
        self.assertTrue(ranking.looks_bought(p))
        self.assertFalse(ranking.looks_bought(post("2", "b", "Bittensor", 250000, likes=2000)))

    def test_replies_reposts_and_old_posts_are_excluded(self):
        self.assertFalse(ranking.eligible(post("1", "a", "Bittensor news", 5000, is_reply=True), NOW)[0])
        self.assertFalse(ranking.eligible(post("2", "a", "Bittensor news", 5000, is_retweet=True), NOW)[0])
        self.assertFalse(ranking.eligible(post("3", "a", "Bittensor news", 5000, minutes=60 * 30), NOW)[0])
        self.assertTrue(ranking.eligible(post("4", "a", "Bittensor news", 5000), NOW)[0])


class Selection(unittest.TestCase):
    def test_one_per_author_and_duplicates_folded(self):
        posts = [
            post("1", "alice", "Bittensor post quantum switch is done on our validators", 9000),
            post("2", "alice", "Second Bittensor post from the same account", 8000),
            post("3", "bob", "Bittensor post quantum switch is done on our validators!!", 7000),
            post("4", "carol", "Subnet buybacks covered part of $TAO issuance", 6000),
            post("5", "dave", "Emission gate explained for Bittensor subnets", 5000),
            post("6", "erin", "Gamma credits let one Bittensor wallet pay subnets", 4000),
        ]
        top = ranking.select_top(posts, k=4, max_per_author=1)
        self.assertEqual([p["id"] for p in top], ["1", "4", "5", "6"])
        self.assertEqual(len(top[0]["_also"]), 1)


class Parsing(unittest.TestCase):
    def test_sn13_item_is_normalised(self):
        item = {"text": "Bittensor update", "uri": "https://x.com/someone/status/123",
                "datetime": "2026-12-17T10:00:00Z",
                "user": {"username": "someone", "display_name": "Some One", "followers_count": 10},
                "tweet": {"like_count": 5, "view_count": 900, "is_reply": False}}
        p = from_sn13(item, NOW)
        self.assertEqual((p["id"], p["metrics"]["views"], p["author"]["name"]), ("123", 900, "Some One"))

    def test_x_classic_date_format(self):
        p = from_desearch({"id": "9", "text": "x", "created_at": "Wed Dec 17 10:00:00 +0000 2026"}, NOW)
        self.assertEqual(p["created_at"], "2026-12-17T10:00:00Z")


class FakeResponse:
    def __init__(self, data, status=200, headers=None):
        self.status_code, self._data, self.headers, self.text = status, data, headers or {}, json.dumps(data)

    def json(self):
        return self._data


class FakeSession:
    def __init__(self, response):
        self.response, self.calls = response, []

    def get(self, url, params=None, headers=None, timeout=None):
        self.calls.append((url, params, headers))
        return self.response


class DesearchRequests(unittest.TestCase):
    def test_search_request_and_reported_cost(self):
        from xsources import DesearchProvider
        tweet = {"id": "77", "text": "Bittensor", "url": "https://x.com/a/status/77", "view_count": 5000,
                 "like_count": 50, "created_at": iso(NOW), "user": {"username": "a", "name": "A"}}
        session = FakeSession(FakeResponse([tweet], headers={"X-Desearch-Cost-Usd": "0.00015"}))
        p = DesearchProvider("KEY", session=session)
        posts = p.search(NOW.date())
        url, params, headers = session.calls[0]
        self.assertEqual(url, "https://api.desearch.ai/twitter")
        self.assertEqual(headers["Authorization"], "KEY")
        self.assertEqual((params["sort"], params["min_likes"]), ("Top", str(config.MIN_LIKES)))
        self.assertEqual(posts[0]["metrics"]["views"], 5000)
        self.assertAlmostEqual(p.cost_usd, 0.00015)

    def test_used_up_balance_is_reported(self):
        from xsources import DesearchProvider, ProviderError
        p = DesearchProvider("KEY", session=FakeSession(FakeResponse({"detail": "no funds"}, status=402)))
        with self.assertRaises(ProviderError):
            p.search(NOW.date())


class EndToEnd(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.out = Path(self.tmp.name) / "x_top.json"
        self.state = Path(self.tmp.name) / "x_pool.json"
        self._key = config.DESEARCH_API_KEY

    def tearDown(self):
        config.DESEARCH_API_KEY = self._key
        self.tmp.cleanup()

    def test_mock_run_picks_four_clean_posts(self):
        output, log = fetch_x.run(["mock"], now=NOW, output_file=self.out, state_file=self.state)
        ids = [p["id"] for p in output["posts"]]
        self.assertEqual(ids, ["1001", "1006", "1004", "1005"])
        self.assertTrue(output["posts"][3]["views_estimated"])
        self.assertEqual(output["posts"][0]["also"], 1)
        self.assertEqual(json.loads(self.out.read_text())["posts"][0]["id"], "1001")
        self.assertFalse(log["failed"])

    def test_stale_top_candidate_is_refreshed(self):
        seeded = from_desearch({
            "id": "1002", "url": "https://x.com/example_subnet_team/status/1002",
            "text": "We paid another subnet for storage with Gamma credits today. One Bittensor wallet, no API key.",
            "created_at": iso(NOW - timedelta(hours=9)), "view_count": 38000, "like_count": 600,
            "user": {"username": "example_subnet_team", "name": "Example Subnet Team"},
        }, NOW - timedelta(hours=5))
        self.state.write_text(json.dumps({"posts": {"1002": seeded}, "month": "2026-12", "spent_usd": 0.0}))
        output, _ = fetch_x.run(["mock"], now=NOW, output_file=self.out, state_file=self.state)
        self.assertEqual(output["posts"][0]["id"], "1002")
        self.assertEqual(output["posts"][0]["views"], 61000)

    def test_falls_back_when_first_source_has_no_key(self):
        config.DESEARCH_API_KEY = ""
        _, log = fetch_x.run(["desearch", "mock"], now=NOW, output_file=self.out, state_file=self.state)
        self.assertEqual(log["provider"], "mock")
        self.assertTrue(any("DESEARCH_API_KEY" in n for n in log["notes"]))

    def test_budget_stops_buying_data(self):
        self.state.write_text(json.dumps({"posts": {}, "month": "2026-12", "spent_usd": 99.0}))
        output, log = fetch_x.run(["mock"], now=NOW, output_file=self.out, state_file=self.state)
        self.assertIsNone(log["provider"])
        self.assertEqual(output["posts"], [])


if __name__ == "__main__":
    unittest.main()
