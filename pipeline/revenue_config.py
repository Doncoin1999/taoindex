"""Settings for the TAOrevenues job.

Like config.py, every value can be overridden with an environment variable (a GitHub repository
variable) of the same name, for example REV_GAMMA_IN_TOTAL=1.
"""
from config import ROOT, _get

# Files. The three CSV files in data/ are committed, so the history is kept in git.
OBSERVATIONS_FILE = ROOT / _get("REV_OBSERVATIONS_FILE", "data/revenue_observations.csv")
HISTORY_FILE = ROOT / _get("REV_HISTORY_FILE", "data/revenue_history.csv")
GAMMA_FILE = ROOT / _get("REV_GAMMA_FILE", "data/gamma_snapshots.csv")
FEEDS_FILE = ROOT / _get("REV_FEEDS_FILE", "data/revenue_feeds.json")
OUTPUT_FILE = ROOT / _get("REV_OUTPUT_FILE", "site/data/revenue.json")

# How old a figure may be before it is ignored, in days.
MAX_AGE_REPORTED = _get("REV_MAX_AGE_REPORTED", 120)
MAX_AGE_ONCHAIN = _get("REV_MAX_AGE_ONCHAIN", 60)
MAX_AGE_ESTIMATE = _get("REV_MAX_AGE_ESTIMATE", 150)
STALE_AFTER_DAYS = _get("REV_STALE_AFTER_DAYS", 90)   # older figures are marked low confidence

# A reported figure counts as high confidence when at least this share of it is visible on chain.
ONCHAIN_BACKING_FOR_HIGH = _get("REV_ONCHAIN_BACKING_FOR_HIGH", 0.25)

# Gamma payments read from the chain (TaoMarketCap public API, no key needed).
GAMMA_ENABLED = _get("REV_GAMMA_ENABLED", True)        # collect daily snapshots
GAMMA_IN_TOTAL = _get("REV_GAMMA_IN_TOTAL", False)     # use them in the totals (turn on after checking)
GAMMA_MIN_DAYS = _get("REV_GAMMA_MIN_DAYS", 14)        # history needed before a run rate is shown
GAMMA_WINDOW_DAYS = _get("REV_GAMMA_WINDOW_DAYS", 30)
GAMMA_EXTRA_NETUIDS = [int(n) for n in _get("REV_GAMMA_NETUIDS", "").split(",") if n.strip().isdigit()]
TMC_BASE = _get("REV_TMC_BASE", "https://api.taomarketcap.com")
TMC_PAUSE_SECONDS = _get("REV_TMC_PAUSE_SECONDS", 6.5)  # anonymous limit is 10 requests a minute

# TAO price and issuance, for revenue against the value of new TAO.
PRICE_URL = _get("REV_PRICE_URL", "https://api.coingecko.com/api/v3/simple/price?ids=bittensor&vs_currencies=usd")
TAO_PRICE_FALLBACK = _get("REV_TAO_PRICE_USD", 196.0)
EMISSION_TAO_PER_DAY = _get("REV_EMISSION_TAO_PER_DAY", 3600.0)

# Forecast: a damped trend on the log of the run rate. Growth starts at the recent trend and
# fades toward a long-run rate, with the given half-life in months.
FORECAST_MONTHS = _get("REV_FORECAST_MONTHS", 12)
FORECAST_MIN_POINTS = _get("REV_FORECAST_MIN_POINTS", 3)
FIT_HALF_LIFE_MONTHS = _get("REV_FIT_HALF_LIFE_MONTHS", 2.0)   # recent months count more in the fit
GROWTH_CLAMP = (_get("REV_GROWTH_MIN", -0.10), _get("REV_GROWTH_MAX", 0.30))  # per month, log units
SCENARIOS = {
    "low":  {"start": _get("REV_LOW_START", 0.4),  "long_run": _get("REV_LOW_LONG_RUN", 0.0),   "half_life": _get("REV_LOW_HALF_LIFE", 2.0)},
    "base": {"start": _get("REV_BASE_START", 1.0), "long_run": _get("REV_BASE_LONG_RUN", 0.02), "half_life": _get("REV_BASE_HALF_LIFE", 3.0)},
    "high": {"start": _get("REV_HIGH_START", 1.25), "long_run": _get("REV_HIGH_LONG_RUN", 0.035), "half_life": _get("REV_HIGH_HALF_LIFE", 5.0)},
}

TIMEOUT_SECONDS = _get("REV_TIMEOUT_SECONDS", 30)

# Broad groups for the category split. Anything not listed is "Other".
CATEGORY_GROUPS = {
    "Compute": "Compute and inference",
    "Inference": "Compute and inference",
    "GPU compute": "Compute and inference",
    "Training": "Compute and inference",
    "Trading": "Finance and prediction",
    "Prediction markets": "Finance and prediction",
    "Finance": "Finance and prediction",
    "Storage": "Data and storage",
    "Data": "Data and storage",
    "Search": "Data and storage",
    "Creator marketing": "Media and marketing",
    "Media": "Media and marketing",
}
GROUP_ORDER = ["Compute and inference", "Finance and prediction", "Media and marketing", "Data and storage", "Other"]
