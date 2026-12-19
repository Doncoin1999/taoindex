"""Posts the day's TAOindex on X, once a day, for a fixed period.

Needs four GitHub Secrets from an X developer app with Read and Write access:
X_API_KEY, X_API_SECRET, X_ACCESS_TOKEN, X_ACCESS_SECRET.
Without them the job does nothing. X charges per post (pay-per-use credits).

Settings (environment variables, all optional):
  X_POST_FROM / X_POST_UNTIL  first and last day to post, YYYY-MM-DD (UTC)
  X_POST_LINK=1               add https://taoindex.app (X charges more for posts with a link)
"""
import base64
import csv
import hashlib
import hmac
import json
import os
import secrets
import sys
import time
import urllib.parse
from datetime import date, datetime, timezone
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
INDEX_FILE = ROOT / "site" / "data" / "index.json"
LOG_FILE = ROOT / "data" / "x_posts.csv"
POST_URL = "https://api.x.com/2/tweets"
MEDIA_URL = "https://api.x.com/2/media/upload"
MEDIA_URL_V1 = "https://upload.twitter.com/1.1/media/upload.json"
IMAGE_FILE = ROOT / "front.jpg"
DEFAULT_FROM = "2026-12-19"
DEFAULT_UNTIL = "2027-01-18"   # 30 days from Dec 20


def change(n):
    return f"up {n}" if n > 0 else f"down {-n}" if n < 0 else "unchanged"


def compose(index, link=False):
    v = round(index["value"])
    zone = index.get("zone") or ""
    lines = [f"TAOindex today: {v}, {zone}"]
    moves = []
    if index.get("yesterday") is not None:
        moves.append(f"{change(v - round(index['yesterday']))} from yesterday")
    if index.get("week") is not None:
        moves.append(f"{change(v - round(index['week']))} from a week ago")
    if moves:
        lines[0] += f" ({', '.join(moves)})"
    lines[0] += "."
    groups = [f"{g['name']} {round(g['s'])}" for g in index.get("groups", []) if g.get("s") is not None]
    if groups:
        lines.append("")
        lines.extend(groups)
    lines.append("")
    lines.append("The daily fear and greed index for $TAO and #Bittensor. Not investment advice.")
    if link:
        lines.append("https://taoindex.app")
    text = "\n".join(lines)
    return text[:280]


def already_posted(day, path=LOG_FILE):
    if not path.exists():
        return False
    with path.open() as f:
        return any(row and row[0] == day for row in csv.reader(f))


def log_post(day, value, post_id, path=LOG_FILE):
    new = not path.exists()
    with path.open("a", newline="") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["date", "value", "post_id"])
        w.writerow([day, value, post_id])


def _pct(s):
    return urllib.parse.quote(str(s), safe="~-._")


def oauth_header(method, url, key, secret, token, token_secret, nonce=None, ts=None):
    """OAuth 1.0a user-context header. A JSON body is not part of the signature."""
    params = {
        "oauth_consumer_key": key,
        "oauth_nonce": nonce or secrets.token_hex(16),
        "oauth_signature_method": "HMAC-SHA1",
        "oauth_timestamp": str(ts or int(time.time())),
        "oauth_token": token,
        "oauth_version": "1.0",
    }
    base_params = "&".join(f"{_pct(k)}={_pct(v)}" for k, v in sorted(params.items()))
    base = "&".join([method.upper(), _pct(url), _pct(base_params)])
    signing_key = f"{_pct(secret)}&{_pct(token_secret)}"
    sig = base64.b64encode(hmac.new(signing_key.encode(), base.encode(), hashlib.sha1).digest()).decode()
    params["oauth_signature"] = sig
    return "OAuth " + ", ".join(f'{_pct(k)}="{_pct(v)}"' for k, v in sorted(params.items()))


def upload_image(session, creds, path):
    """Uploads the front page picture. Returns a media id, or None if X refuses it."""
    data = Path(path).read_bytes()
    for url, field in ((MEDIA_URL, "id"), (MEDIA_URL_V1, "media_id_string")):
        auth = oauth_header("POST", url, *creds)
        try:
            r = session.post(url, files={"media": ("front.jpg", data, "image/jpeg")},
                             data={"media_category": "tweet_image"},
                             headers={"Authorization": auth}, timeout=60)
        except Exception as e:  # network trouble: try the other endpoint
            print(f"::warning::Image upload to {url} failed: {e}")
            continue
        if r.status_code in (200, 201, 202):
            body = r.json()
            media_id = (body.get("data") or {}).get(field) or body.get(field)
            if media_id:
                return str(media_id)
        print(f"::warning::Image upload to {url} answered {r.status_code}: {r.text[:200]}")
    return None


def run(now=None, env=None, session=None, index_file=INDEX_FILE, log_file=LOG_FILE, dry_run=False,
        image_file=IMAGE_FILE):
    env = os.environ if env is None else env
    now = now or datetime.now(timezone.utc)
    today = now.date().isoformat()
    start = env.get("X_POST_FROM") or DEFAULT_FROM
    end = env.get("X_POST_UNTIL") or DEFAULT_UNTIL
    if not (start <= today <= end):
        print(f"Outside the posting period {start} to {end}; nothing to do.")
        return "outside"
    creds = [env.get(k, "") for k in ("X_API_KEY", "X_API_SECRET", "X_ACCESS_TOKEN", "X_ACCESS_SECRET")]
    if not all(creds) and not dry_run:
        print("::notice::X keys are not set, so nothing was posted.")
        return "no-keys"
    if already_posted(today, log_file):
        print(f"Already posted for {today}.")
        return "done"
    index = json.loads(Path(index_file).read_text())
    if index.get("date") != today:
        print(f"::warning::index.json is for {index.get('date')}, not {today}; not posting an old value.")
        return "stale"
    text = compose(index, link=env.get("X_POST_LINK") == "1")
    print(text)
    if dry_run:
        return "dry-run"
    session = session or requests.Session()
    payload = {"text": text}
    if image_file and Path(image_file).exists():
        media_id = upload_image(session, creds, image_file)
        if media_id:
            payload["media"] = {"media_ids": [media_id]}
        else:
            print("::warning::Posting without the picture.")
    auth = oauth_header("POST", POST_URL, *creds)
    r = session.post(POST_URL, json=payload,
                     headers={"Authorization": auth, "Content-Type": "application/json"}, timeout=30)
    if r.status_code not in (200, 201):
        print(f"::error::X answered {r.status_code}: {r.text[:300]}")
        raise SystemExit(1)
    post_id = r.json().get("data", {}).get("id", "")
    log_post(today, round(index["value"]), post_id, log_file)
    print(f"Posted https://x.com/i/web/status/{post_id}")
    return "posted"


if __name__ == "__main__":
    run(dry_run="--dry-run" in sys.argv)
