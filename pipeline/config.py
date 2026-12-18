"""Settings for the X pipeline.

Every value can be overridden with an environment variable of the same name,
for example X_MIN_LIKES=10. In GitHub Actions, set them as repository
variables (Settings > Secrets and variables > Actions > Variables).
API keys always come from environment variables (repository secrets).
"""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _get(name, default):
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    if isinstance(default, bool):
        return raw.strip().lower() in ("1", "true", "yes", "on")
    if isinstance(default, int):
        return int(raw)
    if isinstance(default, float):
        return float(raw)
    return raw


# Which data source to use first, and which to try if it fails.
PROVIDER = _get("X_PROVIDER", "desearch")            # desearch | sn13 | mock
FALLBACK_PROVIDER = _get("X_FALLBACK_PROVIDER", "sn13")

# What to search for. X search operators work in the Desearch query.
QUERY = _get(
    "X_QUERY",
    "(bittensor OR $TAO OR #bittensor OR subtensor OR dTAO OR opentensor) -is:retweet -is:reply",
)
# SN13 takes up to five keywords instead of a query.
SN13_KEYWORDS = [k.strip() for k in _get("X_SN13_KEYWORDS", "bittensor,$TAO,#bittensor,subtensor,dTAO").split(",") if k.strip()][:5]
SN13_LIMIT = min(_get("X_SN13_LIMIT", 250), 1000)
LANG = _get("X_LANG", "")                             # empty = all languages

# How much to fetch per run (Desearch).
MIN_LIKES = _get("X_MIN_LIKES", 15)
SEARCH_COUNT = min(_get("X_SEARCH_COUNT", 50), 100)

# Ranking rules.
WINDOW_HOURS = _get("X_WINDOW_HOURS", 24)
TOP_K = _get("X_TOP_K", 4)
MAX_PER_AUTHOR = _get("X_MAX_PER_AUTHOR", 1)
MIN_VIEWS = _get("X_MIN_VIEWS", 1000)
VIEWS_PER_LIKE = _get("X_VIEWS_PER_LIKE", 60.0)        # estimate when a source gives no view count
SPAM_VIEW_THRESHOLD = _get("X_SPAM_VIEW_THRESHOLD", 50000)
SPAM_MIN_ENGAGEMENT_RATE = _get("X_SPAM_MIN_ENGAGEMENT_RATE", 0.0004)
DUPLICATE_SIMILARITY = _get("X_DUPLICATE_SIMILARITY", 0.6)
BLOCKLIST_FILE = ROOT / _get("X_BLOCKLIST_FILE", "data/x_blocklist.txt")


def read_blocklist(path=None):
    """Accounts never to show: one handle per line in data/x_blocklist.txt (# starts a comment),
    plus any in the X_BLOCKED_HANDLES variable."""
    handles = {h.strip().lower().lstrip("@") for h in _get("X_BLOCKED_HANDLES", "").split(",") if h.strip()}
    try:
        for line in Path(path or BLOCKLIST_FILE).read_text(encoding="utf-8").splitlines():
            h = line.split("#", 1)[0].strip().lower().lstrip("@")
            if h:
                handles.add(h)
    except FileNotFoundError:
        pass
    return handles


BLOCKED_HANDLES = read_blocklist()

# The day's mood of the posts, used by the TAOindex job (one line per day, committed).
X_MOOD_FILE = ROOT / _get("X_MOOD_FILE", "data/x_mood.csv")
TEXT_MAX_CHARS = _get("X_TEXT_MAX_CHARS", 400)

# Refreshing view counts for the best candidates.
REFRESH_TOP_N = _get("X_REFRESH_TOP_N", 10)
REFRESH_MIN_AGE_MINUTES = _get("X_REFRESH_MIN_AGE_MINUTES", 180)

# Spending guard. The run stops buying data when the month's spend reaches this.
MONTHLY_BUDGET_USD = _get("X_MONTHLY_BUDGET_USD", 2.0)
PRICE_PER_1K = {"desearch": 0.15, "sn13": 0.10, "mock": 0.0}  # used when a source reports no cost

TIMEOUT_SECONDS = _get("X_TIMEOUT_SECONDS", 40)

DESEARCH_API_KEY = os.environ.get("DESEARCH_API_KEY", "")
MC_API_KEY = os.environ.get("MC_API_KEY", "")

# Optional language-model check (any OpenAI-compatible API). Off unless all three are set.
LLM_BASE_URL = os.environ.get("LLM_BASE_URL", "")
LLM_API_KEY = os.environ.get("LLM_API_KEY", "")
LLM_MODEL = os.environ.get("LLM_MODEL", "")

OUTPUT_FILE = ROOT / _get("X_OUTPUT_FILE", "site/data/x_top.json")
STATE_FILE = ROOT / _get("X_STATE_FILE", "state/x_pool.json")
FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"
