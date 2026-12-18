"""Settings for the daily TAOindex job. Any value can be overridden by an environment variable."""
from config import ROOT, _get

INPUTS_FILE = ROOT / _get("IDX_INPUTS_FILE", "data/index_inputs.csv")      # raw daily readings
HISTORY_FILE = ROOT / _get("IDX_HISTORY_FILE", "data/index_history.csv")   # one TAOindex value a day
OUTPUT_FILE = ROOT / _get("IDX_OUTPUT_FILE", "site/data/index.json")
X_MOOD_FILE = ROOT / _get("X_MOOD_FILE", "data/x_mood.csv")

WINDOW_DAYS = _get("IDX_WINDOW_DAYS", 365)          # scores compare today with this many days
MIN_DAYS = _get("IDX_MIN_DAYS", 14)                 # an input needs this much history to count
FULL_WEIGHT_DAYS = _get("IDX_FULL_WEIGHT_DAYS", 60)  # ...and counts fully from this much
STALE_DAYS = _get("IDX_STALE_DAYS", 4)              # a reading older than this is not used
MIN_COVERAGE = _get("IDX_MIN_COVERAGE", 0.4)        # share of the weights that must be available
HISTORY_OUT_DAYS = _get("IDX_HISTORY_OUT_DAYS", 90)
BACKFILL_DAYS = _get("IDX_BACKFILL_DAYS", 90)
KEEP_DAYS = _get("IDX_KEEP_DAYS", 800)
TIMEOUT = _get("IDX_TIMEOUT_SECONDS", 30)
CG_PAUSE = _get("IDX_CG_PAUSE_SECONDS", 3.0)
UA = "taoindex-bot/1.0 (+https://taoindex.app; https://github.com/Doncoin1999/taoindex)"

URLS = {
    "fng": _get("IDX_FNG_URL", "https://api.alternative.me/fng/?limit=400&format=json"),
    "vix": _get("IDX_VIX_URL", "https://cdn.cboe.com/api/global/us_indices/daily_prices/VIX_History.csv"),
    "dvol": _get("IDX_DVOL_URL", "https://www.deribit.com/api/v2/public/get_volatility_index_data"),
    "coingecko": _get("IDX_COINGECKO_URL", "https://api.coingecko.com/api/v3/coins/{id}/market_chart?vs_currency=usd&days=365&interval=daily"),
    "hyperliquid": _get("IDX_HYPERLIQUID_URL", "https://api.hyperliquid.xyz/info"),
    "tmc_chain": _get("IDX_TMC_CHAIN_URL", "https://api.taomarketcap.com/public/v1/analytics/chain/?span=1Y"),
    "tmc_table": _get("IDX_TMC_TABLE_URL", "https://api.taomarketcap.com/public/v1/subnets/table/"),
    "wiki": _get("IDX_WIKI_URL", "https://wikimedia.org/api/rest_v1/metrics/pageviews/per-article/en.wikipedia/all-access/user/{article}/daily/{start}/{end}"),
}
WIKI_ARTICLE = _get("IDX_WIKI_ARTICLE", "Bittensor")
PERP_COIN = _get("IDX_PERP_COIN", "TAO")

GROUPS = [
    {"k": "climate", "name": "Crypto climate"},
    {"k": "tao", "name": "TAO market"},
    {"k": "net", "name": "Bittensor network"},
    {"k": "social", "name": "Social"},
]

# kind "raw": the reading is already a 0-100 score (used as it is)
# kind "pct": the score is where today's reading sits among the last 365 days (0-100)
# kind "risk": stock and Bitcoin volatility, each scored as a percentile and turned around
COMPONENTS = [
    {"key": "crypto_fg", "g": "climate", "name": "Crypto Fear & Greed", "w": 20, "kind": "raw",
     "src": "The market-wide crypto index, led by Bitcoin, used as it is",
     "credit": "Data: Alternative.me", "link": "https://alternative.me/crypto/fear-and-greed-index/"},
    {"key": "risk", "g": "climate", "name": "Risk-on or risk-off", "w": 15, "kind": "risk",
     "src": "Stock market volatility (VIX, Cboe) and Bitcoin options volatility (DVOL, Deribit); high volatility means risk-off"},
    {"key": "momentum", "g": "tao", "name": "TAO momentum", "w": 12, "kind": "pct",
     "src": "TAO price against its 30- and 90-day averages (CoinGecko)"},
    {"key": "tao_btc", "g": "tao", "name": "TAO against Bitcoin", "w": 8, "kind": "pct",
     "src": "How TAO has done against Bitcoin over 30 days (CoinGecko)"},
    {"key": "derivatives", "g": "tao", "name": "Derivatives", "w": 10, "kind": "pct",
     "src": "Funding rate on the TAO perpetual at Hyperliquid, 7-day average; high funding means traders pay to be long"},
    {"key": "appetite", "g": "net", "name": "Risk appetite", "w": 10, "kind": "pct",
     "src": "Share of staked TAO in subnet tokens rather than root (TaoMarketCap)"},
    {"key": "flow", "g": "net", "name": "Capital flow", "w": 10, "kind": "pct",
     "src": "Change in TAO held by subnet pools over 7 days (TaoMarketCap)"},
    {"key": "breadth", "g": "net", "name": "Subnet breadth", "w": 5, "kind": "raw",
     "src": "Share of active subnets whose token price rose over 7 days (TaoMarketCap)"},
    {"key": "x_mood", "g": "social", "name": "Mood on X", "w": 7, "kind": "pct",
     "src": "Bullish against bearish words in the day's Bittensor posts, weighted by views"},
    {"key": "attention", "g": "social", "name": "Attention", "w": 3, "kind": "pct",
     "src": "Wikipedia page views for Bittensor, 7-day average (Wikimedia)"},
]

ZONES = [(24, "Extreme fear"), (44, "Fear"), (55, "Neutral"), (75, "Greed"), (100, "Extreme greed")]
