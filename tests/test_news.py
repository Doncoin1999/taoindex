"""Tests for the news job, with made-up feeds. Run: python -m unittest discover -s tests"""
import json
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "pipeline"))

import fetch_news  # noqa: E402
import news  # noqa: E402

NOW = datetime(2026, 12, 18, 14, 0, tzinfo=timezone.utc)


def rfc822(dt):
    return dt.strftime("%a, %d %b %Y %H:%M:%S +0000")


def rss(items):
    body = "".join(f"<item><title>{t}</title><link>{u}</link><description><![CDATA[<p>{d}</p>]]></description>"
                   f"<pubDate>{rfc822(w)}</pubDate></item>" for t, u, d, w in items)
    return f'<?xml version="1.0"?><rss version="2.0"><channel><title>Example</title>{body}</channel></rss>'.encode()


ATOM = f"""<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom"><title>Release notes</title>
<entry><title>v3.4.0</title><link rel="alternate" href="https://github.com/opentensor/subtensor/releases/tag/v3.4.0"/>
<updated>{(NOW - timedelta(days=1)).strftime('%Y-%m-%dT%H:%M:%SZ')}</updated><content type="html">&lt;p&gt;Runtime upgrade for mainnet.&lt;/p&gt;</content></entry>
<entry><title>v3.3.0</title><link rel="alternate" href="https://github.com/opentensor/subtensor/releases/tag/v3.3.0"/>
<updated>{(NOW - timedelta(days=40)).strftime('%Y-%m-%dT%H:%M:%SZ')}</updated><content type="html">Old.</content></entry>
</feed>""".encode()


class Resp:
    def __init__(self, content=b"", status=200):
        self.content, self.status_code = content, status


class FakeSession:
    def __init__(self, feeds):
        self.feeds = feeds

    def get(self, url, **kw):
        return self.feeds.get(url, Resp(status=404))


MEDIA_A = rss([
    ("Bittensor's Chutes subnet passes $1M in monthly revenue", "https://a.example/chutes?utm_source=x",
     "The serverless inference subnet SN64 grew fast.", NOW - timedelta(hours=3)),
    ("Bitcoin slides below $80,000", "https://a.example/btc", "Markets fall across the board.", NOW - timedelta(hours=5)),
    ("TAO price jumps 12% as staking ETF filing lands", "https://a.example/tao-etf", "A fund files for a staked product.", NOW - timedelta(hours=8)),
    ("Ancient story about Bittensor", "https://a.example/old", "Old news.", NOW - timedelta(days=50)),
])
MEDIA_B = rss([
    ("Chutes subnet on Bittensor passes $1M monthly revenue", "https://b.example/chutes",
     "Rayon Labs said revenue keeps growing.", NOW - timedelta(hours=2)),
    ("The Tao of DeFi: a long read", "https://b.example/tao-of", "Philosophy and markets.", NOW - timedelta(hours=4)),
])
SOURCES = [
    {"name": "Outlet A", "url": "https://a.example/feed", "kind": "media"},
    {"name": "Outlet B", "url": "https://b.example/feed", "kind": "media"},
    {"name": "Subtensor releases", "url": "https://github.com/opentensor/subtensor/releases.atom", "kind": "release",
     "title": "Subtensor {title} released"},
    {"name": "Broken", "url": "https://broken.example/feed", "kind": "media"},
]


class Pure(unittest.TestCase):
    def test_relevance(self):
        self.assertTrue(news.is_relevant("Bittensor rallies", ""))
        self.assertTrue(news.is_relevant("TAO jumps 12%", ""))
        self.assertFalse(news.is_relevant("The Tao of DeFi", ""))
        self.assertTrue(news.is_relevant("AI tokens rally", "Led by Bittensor and others"))
        self.assertFalse(news.is_relevant("AI tokens rally", "TAO among them"))   # bare TAO only in the headline

    def test_category_and_tags(self):
        self.assertEqual(news.category("Subtensor runtime upgrade goes live", ""), "Protocol")
        self.assertEqual(news.category("TAO price jumps", ""), "Markets")
        self.assertEqual(news.category("Chutes subnet passes $1M", ""), "Subnets")
        self.assertEqual(news.category("Bittensor hires a new head of growth", ""), "Ecosystem")
        self.assertEqual(news.subnet_tags("SN64 and subnet 4 grow; Lium too", {51: "Lium"}), [4, 51, 64])

    def test_price_predictions_are_skipped(self):
        self.assertTrue(news.skip("Bittensor (TAO) price prediction 2027"))
        self.assertTrue(news.skip("Analyst says TAO could reach $1,000"))
        self.assertFalse(news.skip("TAO price jumps 12% as staking ETF filing lands"))

    def test_excerpt_and_url(self):
        self.assertEqual(news.excerpt("<p>a &amp; b</p>"), "a & b")
        self.assertTrue(news.excerpt("word " * 100).endswith("…"))
        self.assertEqual(news.canonical_url("https://A.example/x/?utm_source=t&id=2#top"), "https://a.example/x?id=2")


class Gdelt(unittest.TestCase):
    def test_articles_are_read(self):
        class R:
            status_code = 200
            def json(self):
                return {"articles": [
                    {"url": "https://www.coindesk.com/a", "title": "Bittensor jumps as staking opens", "seendate": "20261218T100000Z", "domain": "coindesk.com"},
                    {"url": "https://example.org/b", "title": "AI stocks rise", "seendate": "20261218T100000Z", "domain": "example.org"},
                    {"url": "http://insecure.example/c", "title": "Bittensor news", "seendate": "20261218T100000Z", "domain": "insecure.example"}]}
        class S:
            def get(self, url, **kw):
                return R()
        got = fetch_news.read_gdelt(S(), {"url": "https://api.gdeltproject.org/x"}, NOW, {})
        self.assertEqual([(g["src"], g["title"]) for g in got], [("CoinDesk", "Bittensor jumps as staking opens")])


class Manual(unittest.TestCase):
    def test_manual_stories(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "manual.json"
            f.write_text(json.dumps([
                {"title": "Bittensor opens its paid tier to 48 subnets", "src": "Own Your Mind", "url": "https://example.org/a", "date": "2026-12-10"},
                {"title": "No link", "src": "X", "url": "http://example.org/b", "date": "2026-12-10"},
                {"title": "Too old", "src": "X", "url": "https://example.org/c", "date": "2026-09-01"}]))
            got = fetch_news.read_manual({"name": "Picked", "url": str(f)}, NOW, {})
            self.assertEqual([(g["title"], g["cat"], g["sum"]) for g in got], [("Bittensor opens its paid tier to 48 subnets", "Subnets", "")])


class EndToEnd(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        d = Path(self.dir.name)
        self.sources = d / "sources.json"
        self.sources.write_text(json.dumps(SOURCES))
        self.out = d / "news.json"
        self.session = FakeSession({"https://a.example/feed": Resp(MEDIA_A), "https://b.example/feed": Resp(MEDIA_B),
                                    "https://github.com/opentensor/subtensor/releases.atom": Resp(ATOM),
                                    "https://broken.example/feed": Resp(b"<html>nope</html>", 200)})

    def tearDown(self):
        self.dir.cleanup()

    def run_job(self, now=NOW):
        return fetch_news.run(now=now, session=self.session, sources_file=self.sources, output_file=self.out)

    def test_feed_is_built(self):
        out = self.run_job()
        titles = [it["title"] for it in out["items"]]
        self.assertIn("Subtensor v3.4.0 released", titles)
        self.assertNotIn("Bitcoin slides below $80,000", titles)       # not about Bittensor
        self.assertNotIn("The Tao of DeFi: a long read", titles)
        self.assertNotIn("Ancient story about Bittensor", titles)       # too old when first seen
        chutes = [it for it in out["items"] if "Chutes" in it["title"]]
        self.assertEqual(len(chutes), 1)                                # the same story from two outlets
        self.assertEqual((chutes[0]["src"], chutes[0]["also"][0]["src"]), ("Outlet A", "Outlet B"))
        self.assertIn(64, chutes[0]["sn"])
        self.assertEqual([it["date"] for it in out["items"]], sorted((it["date"] for it in out["items"]), reverse=True))
        broken = next(r for r in out["sources"] if r["source"] == "Broken")
        self.assertFalse(broken["ok"])

    def test_file_only_rewritten_on_change(self):
        self.run_job()
        first = self.out.read_text()
        self.run_job(NOW + timedelta(hours=2))
        self.assertEqual(self.out.read_text(), first)                   # same stories: untouched

    def test_old_stories_drop_out(self):
        self.run_job()
        self.session.feeds = {}
        with self.assertRaises(SystemExit):                             # no feed readable at all
            self.run_job(NOW + timedelta(days=60))


if __name__ == "__main__":
    unittest.main()
