"""Optional second check with a language model.

Works with any OpenAI-compatible chat API (for example a free tier).
It is off unless LLM_BASE_URL, LLM_API_KEY and LLM_MODEL are all set.
If the call fails for any reason, every post is kept.
"""
from __future__ import annotations

import json
import re

import requests

import config

SYSTEM = (
    "You review X posts for a Bittensor news app. Return a JSON array with the ids of posts that are "
    "NOT mainly about the Bittensor network, its TAO token, its subnets or its ecosystem, and of posts "
    "that are giveaways, airdrop bait or paid promotion. Return [] if every post is fine. "
    "Return only the JSON array."
)


def enabled() -> bool:
    return bool(config.LLM_BASE_URL and config.LLM_API_KEY and config.LLM_MODEL)


def flag_off_topic(posts: list[dict]) -> set[str]:
    if not enabled() or not posts:
        return set()
    items = [{"id": p["id"], "text": (p.get("text") or "")[:500]} for p in posts[:60]]
    body = {
        "model": config.LLM_MODEL,
        "temperature": 0,
        "messages": [
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": json.dumps(items, ensure_ascii=False)},
        ],
    }
    try:
        r = requests.post(
            config.LLM_BASE_URL.rstrip("/") + "/chat/completions",
            headers={"Authorization": f"Bearer {config.LLM_API_KEY}"},
            json=body,
            timeout=60,
        )
        r.raise_for_status()
        content = r.json()["choices"][0]["message"]["content"]
        match = re.search(r"\[.*?\]", content, re.S)
        ids = json.loads(match.group(0)) if match else []
        known = {p["id"] for p in posts}
        return {str(i) for i in ids if str(i) in known}
    except Exception as e:  # never let the optional check stop the run
        print(f"Language-model check skipped: {e}")
        return set()
