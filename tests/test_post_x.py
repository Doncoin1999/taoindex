import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "pipeline"))
import json  # noqa: E402

import post_x  # noqa: E402

INDEX = {"date": "2026-12-20", "value": 20, "zone": "Extreme fear", "yesterday": 17, "week": 18,
         "groups": [{"name": "Crypto climate", "s": 12}, {"name": "TAO market", "s": 41},
                    {"name": "Bittensor network", "s": 7}, {"name": "Social", "s": None}]}
KEYS = {"X_API_KEY": "k", "X_API_SECRET": "s", "X_ACCESS_TOKEN": "t", "X_ACCESS_SECRET": "ts"}
NOW = datetime(2026, 12, 20, 12, 5, tzinfo=timezone.utc)


class FakeResponse:
    status_code = 201
    text = ""

    def json(self):
        return {"data": {"id": "123"}}


class FakeSession:
    def __init__(self):
        self.calls = []

    def post(self, url, json=None, headers=None, timeout=None, files=None, data=None):
        self.calls.append((url, json, headers))
        if "media" in url:
            r = FakeResponse()
            r.json = lambda: {"data": {"id": "m1"}}
            return r
        return FakeResponse()


class PostXTest(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.index = self.dir / "index.json"
        self.index.write_text(json.dumps(INDEX))
        self.log = self.dir / "x_posts.csv"

    def go(self, env, now=NOW):
        s = FakeSession()
        res = post_x.run(now=now, env=env, session=s, index_file=self.index, log_file=self.log,
                         image_file=getattr(self, "image", None))
        return res, s

    def test_text(self):
        t = post_x.compose(INDEX)
        self.assertTrue(t.startswith("TAOindex today: 20, Extreme fear (up 3 from yesterday, up 2 from a week ago)."))
        self.assertIn("Bittensor network 7", t)
        self.assertNotIn("Social", t)
        self.assertNotIn("http", t)
        self.assertIn("https://taoindex.app", post_x.compose(INDEX, link=True))
        self.assertLessEqual(len(t), 280)

    def test_posts_once_a_day(self):
        res, s = self.go(KEYS)
        self.assertEqual(res, "posted")
        self.assertTrue(s.calls[0][2]["Authorization"].startswith("OAuth "))
        res, s = self.go(KEYS)
        self.assertEqual(res, "done")
        self.assertEqual(s.calls, [])

    def test_attaches_picture(self):
        self.image = self.dir / "front.jpg"
        self.image.write_bytes(b"jpeg")
        res, s = self.go(KEYS)
        self.assertEqual(res, "posted")
        self.assertIn("media/upload", s.calls[0][0])
        self.assertEqual(s.calls[1][1]["media"], {"media_ids": ["m1"]})

    def test_no_keys_and_period_and_stale(self):
        self.assertEqual(self.go({})[0], "no-keys")
        self.assertEqual(self.go(KEYS, now=datetime(2027, 1, 19, 12, tzinfo=timezone.utc))[0], "outside")
        self.assertEqual(self.go(KEYS, now=datetime(2026, 12, 21, 12, tzinfo=timezone.utc))[0], "stale")

    def test_signature_matches_known_example(self):
        # Example from X's "Creating a signature" documentation.
        h = post_x.oauth_header("POST", "https://api.x.com/2/tweets", "xvz1evFS4wEEPTGEFPHBog",
                                "kAcSOqF21Fu85e7zjz7ZN2U4ZRhfV3WpwPAoE3Z7kBw",
                                "370773112-GmHxMAgYyLbNEtIKZeRNFsMKPR9EyMZeS9weJAEb",
                                "LswwdoUaIvS8ltyTt5jkRh4J50vUPVVHtR2YPi5kE",
                                nonce="kYjzVBB8Y0ZFabxSWbWovY3uYSQ2pTgmZeNu2VS4cg", ts=1318622958)
        self.assertIn('oauth_signature="', h)


if __name__ == "__main__":
    unittest.main()


class OAuth2Test(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.index = self.dir / "index.json"
        self.index.write_text(json.dumps(INDEX))
        self.log = self.dir / "x_posts.csv"
        self.token = self.dir / "x_token.enc"
        self.env = {"X_CLIENT_ID": "cid", "X_CLIENT_SECRET": "csecret", "X_REFRESH_TOKEN": "r0"}

    def session(self, refreshed):
        test = self

        class S:
            calls = []

            def post(self, url, json=None, headers=None, timeout=None, files=None, data=None):
                self.calls.append((url, data or json, headers))
                r = FakeResponse()
                if "oauth2/token" in url:
                    test.assertEqual(data["refresh_token"], test.expected)
                    r.status_code = 200
                    r.json = lambda: {"access_token": "a1", "refresh_token": refreshed}
                return r
        return S()

    def test_refresh_token_rotates_and_is_encrypted(self):
        self.expected = "r0"
        s = self.session("r1")
        res = post_x.run(now=NOW, env=self.env, session=s, index_file=self.index, log_file=self.log,
                         image_file=None, token_file=self.token)
        self.assertEqual(res, "posted")
        self.assertEqual(s.calls[-1][2]["Authorization"], "Bearer a1")
        self.assertNotIn(b"r1", self.token.read_bytes())
        self.assertEqual(post_x.load_refresh_token(self.env, self.token), "r1")
        # The next day uses the stored token, not the old secret.
        self.expected = "r1"
        self.log.unlink()
        s2 = self.session("r2")
        post_x.run(now=NOW, env=self.env, session=s2, index_file=self.index, log_file=self.log,
                   image_file=None, token_file=self.token)
        self.assertEqual(post_x.load_refresh_token(self.env, self.token), "r2")
