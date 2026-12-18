# TAOindex

The fear and greed index for Bittensor, at **taoindex.app**. The app opens on the TAOindex gauge;
below it the reader scrolls through what moves the index, the most-viewed Bittensor posts on X,
the latest news, TAOrevenues (subnet revenue and its forecast) and a network calendar.

This repository holds the web app (`site/`, an installable web app with icons and a manifest) and
the data jobs that keep it up to date: one finds the four most-viewed Bittensor posts on X, the
other works out subnet revenue for TAOrevenues.

## TAOindex method (v2)

Ten inputs in four groups. Inputs that are already on a 0–100 scale are used as they are; the
rest are scored 0–100 by where today's reading sits among their own last 365 days (percentile),
then weighted. Settings are in `pipeline/index_config.py`.

| Group | Input | Weight | Free source (no key) |
|---|---|---|---|
| Crypto climate (35%) | Crypto Fear & Greed | 20% | Alternative.me (`api.alternative.me/fng/`), used as it is; credit shown next to the value |
| | Risk-on or risk-off | 15% | VIX (Cboe daily CSV) and BTC DVOL (Deribit public API), each turned around: high volatility = fear |
| TAO market (30%) | TAO momentum | 12% | TAO price against its 30- and 90-day averages (CoinGecko) |
| | TAO against Bitcoin | 8% | TAO/BTC change over 30 days (CoinGecko) |
| | Derivatives | 10% | Funding rate on the TAO perpetual at Hyperliquid, 7-day average |
| Bittensor network (25%) | Risk appetite | 10% | Share of staked TAO in subnet tokens rather than root (TaoMarketCap `analytics/chain`) |
| | Capital flow | 10% | Change in TAO held by subnet pools over 7 days (TaoMarketCap) |
| | Subnet breadth | 5% | Share of active subnets whose price rose over 7 days (TaoMarketCap `subnets/table`), used as it is |
| Social (10%) | Mood on X | 7% | Bullish against bearish words in the day's posts from the X job, weighted by views (`pipeline/mood.py`) |
| | Attention | 3% | TAO trading volume, 7-day average (CoinGecko) |

## How the TAOindex job works

Every day at 00:20 UTC, after the crypto Fear & Greed index has updated, GitHub Actions runs
`pipeline/fetch_index.py`. It costs nothing. It:

1. Fetches a year of readings from the sources above and adds them to `data/index_inputs.csv`.
   If a source is down, the stored readings are used, as long as they are at most 4 days old.
2. Scores each input and works out the weighted average.
3. Gives an input with less than 60 days of history less weight, and one with under 14 days none
   yet. Subnet breadth and mood on X have no free history, so they build it up from the first day.
   The other inputs count fully from day one.
4. Saves the day's value in `data/index_history.csv`. Published days are never changed. Missing
   days in the last 90 are filled in once from the stored readings and marked `backfilled`.
5. Writes `site/data/index.json`, which the app reads.

Run it by hand under **Actions → Update TAOindex → Run workflow**.

## How the news job works

Every two hours GitHub Actions runs `pipeline/fetch_news.py`. It costs nothing and needs no keys.

1. It reads the sources in `data/news_sources.json`:
   - Bittensor tag feeds (CryptoSlate, Blockonomi), where every story is kept,
   - general crypto feeds (Crypto Briefing, Cointelegraph, CoinDesk, Decrypt, The Block,
     Bitcoin.com News, CoinTurk, the Own Your Mind newsletter), where only stories that name
     Bittensor, Subtensor, dTAO or TAO in the headline are kept,
   - the release pages of the Subtensor and Bittensor SDK code, newest three of each,
   - `data/news_manual.json`: stories picked by hand or by the weekly check.
2. It leaves out price predictions, sorts each story into Protocol, Subnets, Markets, Ecosystem
   or Research, and tags the subnets it names.
3. The same story from several publishers is shown once, with "Also reported by".
4. Stories stay for 45 days, at most 80 at a time.
5. `site/data/news.json` is only rewritten when a story is added or removed, so Cloudflare does
   not rebuild the site for nothing (the free plan allows 500 builds a month).

The app shows the publisher's headline, name and date, a short excerpt from the publisher's own
feed (none for hand-picked stories), and links to the full article. The log of each run says how
many stories every feed had and why the rest were left out.

To add a story by hand, add an object to `data/news_manual.json`:

```json
[{"title": "The publisher's own headline", "src": "Publisher", "url": "https://...", "date": "2026-12-18", "cat": "Subnets"}]
```

## How the X job works

Every 6 hours GitHub Actions runs `pipeline/fetch_x.py`, which:

1. Searches X once through **Desearch** (Bittensor subnet 22), sorted by *Top*, with a minimum-likes
   filter, so only posts that are already getting attention are read.
2. Adds the results to a pool of candidates from the last 24 hours (kept in the Actions cache).
3. Refreshes view counts for the 10 best candidates that the search did not just return.
4. Drops reposts, replies, posts that are not about Bittensor, giveaways, posts with huge reach but
   almost no reactions, and posts under 1,000 views.
5. Picks the top four, at most one per account, folding near-duplicates into one.
6. Writes `site/data/x_top.json` and commits it. Cloudflare Pages then republishes the site.

If Desearch fails, the job tries **SN13** (Macrocosmos Data Universe, subnet 13) instead. If both
fail, it republishes the best posts it already has and marks the run as failed, so GitHub emails you.

### Cost

Desearch charges about $0.15 per 1,000 posts. With the defaults (50 results per search, up to 10
refreshes, 4 runs a day) a month costs about **$1**. The job keeps a running total and stops buying
data when the month reaches `X_MONTHLY_BUDGET_USD` (default $2.00). It then keeps ranking what it has.

## How the TAOrevenues job works

Once a day, and whenever you change the revenue figures, GitHub Actions runs
`pipeline/fetch_revenue.py`. It needs no API keys and costs nothing. It:

1. Reads the figures in `data/revenue_observations.csv`, one line per subnet, kind of figure and date.
2. Reads any team revenue feeds listed in `data/revenue_feeds.json` (see below).
3. Records each tracked subnet's total Gamma spending from the chain through the free TaoMarketCap
   API, in `data/gamma_snapshots.csv`. After 14 days this gives a run rate per subnet.
4. Gets the TAO price from CoinGecko, to compare revenue with the value of newly issued TAO
   (3,600 TAO a day).
5. Picks the best figure for each subnet and adds them up (rules below).
6. Saves the month's total in `data/revenue_history.csv` and forecasts the next 12 months.
7. Writes `site/data/revenue.json` and commits it.

### Three kinds of figure

| Kind (`metric`) | What it is | How sure |
|---|---|---|
| `reported` | Revenue the team publishes itself, usually on a dashboard | Not audited |
| `onchain` | Buybacks of the subnet's own token plus Gamma payments, visible on the chain | Checkable; real revenue is at least this |
| `estimate` | A third party's figure, such as the SubConnect Revenue Index | Used only when the team publishes nothing |

Each subnet counts its reported figure, or the estimate if nothing is reported, and never less than
its on-chain figure. Confidence is *High* when a team reports revenue and at least a quarter of it
shows on chain, *Medium* for a reported or on-chain figure alone, and *Low* for an estimate or a
figure older than 90 days. Figures older than 120 days (reported), 60 days (on chain) or 150 days
(estimate) are dropped.

All amounts are annual run rates in US dollars: the last 30 days of revenue × 365 ÷ 30.

### Updating the figures (about 10 minutes a month)

There is no free API for subnet revenue yet, so the published figures are added by hand. Once a
month, when the SubConnect index or taopill.ai update, add new lines at the end of
`data/revenue_observations.csv`. Edit it on github.com; saving starts the job.

```csv
date,netuid,name,category,metric,annualized_usd,low_usd,high_usd,source,url,note
2027-01-15,51,Lium,Compute,reported,45000000,,,taopill.ai (team dashboard),https://taopill.ai/,Last 30 days annualized
```

Old lines stay: they let the app show 30-day changes. Use `other` as the netuid for a catch-all
line. Add the index's own total to `data/revenue_history.csv` with method `external` when SubConnect
publishes a new edition.

### Gamma payments

Gamma readings are collected from the first run, but they only count in the totals after you turn
them on, because the API's field for spending has not been checked against a block explorer yet.
After two weeks, compare `gamma_run_rate` in `site/data/revenue.json` with taostats.io, then set the
repository variable `REV_GAMMA_IN_TOTAL` to `1`.

### Revenue feeds

If a team publishes its revenue as JSON, the job can read it every day. List it in
`data/revenue_feeds.json`:

```json
[{"netuid": 51, "name": "Lium", "category": "Compute", "metric": "reported",
  "url": "https://example.com/revenue.json", "path": "data.annualized_usd", "multiplier": 1,
  "source": "Lium dashboard", "link": "https://example.com/stats"}]
```

`path` points to the number inside the JSON (`data.0.value` for the first item of a list). Use
`multiplier` to turn a monthly figure into an annual one (12). Only `https://` addresses are read.

### The forecast

A damped trend on the run rate, rerun every day. It fits the monthly growth of the last readings,
counting recent months most, then lets growth fade toward a long-run rate:

| Case | Starts at | Fades toward | Half-life |
|---|---|---|---|
| Low | 40% of the trend | 0% a month | 2 months |
| Base | the trend | 2% a month | 3 months |
| High | 125% of the trend | 3.5% a month | 5 months |

It needs three monthly readings. With today's four (SubConnect for September to November, TAOindex
for December) the trend is +17.5% a month, and the base case reaches about $146M in December 2027.
The numbers are set in `pipeline/revenue_config.py`.

## The iPhone app

`ios/` holds a native SwiftUI app with a Home Screen and Lock Screen widget. It reads the same JSON files from taoindex.app, so it adds no running cost.

- `ios/project.yml` describes the Xcode project. The workflow `.github/workflows/ios.yml` turns it into `ios/TAOindex.xcodeproj` with XcodeGen, builds the app for the simulator and for iPhone, and commits the project.
- Run the workflow by hand with "Take App Store screenshots" ticked to refresh `ios/screenshots` (6.9-inch, 1320 x 2868).
- `ios/APP_STORE.md` has the steps in Xcode and App Store Connect and the texts for the App Store page.
- The privacy policy and support page the App Store needs are `site/privacy.html` and `site/support.html`.

## Files kept up to date by hand or by an agent

| File | What it holds | Updated |
|---|---|---|
| `data/revenue_observations.csv` | Revenue figures per subnet | Monthly |
| `data/revenue_history.csv` | Total run rate per month (SubConnect and TAOindex) | Monthly; the job adds TAOindex's own line |
| `data/x_blocklist.txt` | Accounts never shown among the top X posts, one per line | When spam shows up |
| `site/data/calendar.json` | Network events: `title`, `when` (UTC time) or `approx` (text), `kind`, `note`, `url` | When something is announced |
| `data/news_manual.json` | Hand-picked news stories (headline, publisher, link, date) | Weekly |
| `data/news_sources.json` | The feeds the news job reads | When a feed is added or stops working |

Each change is an ordinary commit, so `git log` shows who changed what and when. Events more than
three days old are hidden by the app.

The jobs write these files themselves; there is no need to edit them:
`data/index_inputs.csv`, `data/index_history.csv`, `data/x_mood.csv`, `data/gamma_snapshots.csv`
and everything in `site/data/` except `calendar.json`, including `news.json`.

## Setup (about 15 minutes)

1. **Create a public GitHub repository** and push these files to it. Actions are free on public
   repositories.
2. **Get a Desearch API key** at console.desearch.ai. Adding a card gives $5 of starting credit.
3. In the repository, open **Settings > Secrets and variables > Actions** and add the secret
   `DESEARCH_API_KEY`. Optional: `MC_API_KEY` (Macrocosmos, for the fallback) and `LLM_API_KEY`.
4. Open **Settings > Actions > General > Workflow permissions** and choose *Read and write permissions*.
5. Open the **Actions** tab, choose *Fetch top X posts* and click *Run workflow* once. Check that
   `site/data/x_top.json` was updated. Do the same for *Update TAOrevenues* and
   `site/data/revenue.json`.
6. **Connect Cloudflare Pages** to the repository: framework preset *None*, no build command,
   build output directory `site`. Every commit from the job then goes live within a minute or two.
7. **Point taoindex.app at it.** Add `taoindex.app` as a site (zone) in the same Cloudflare account,
   then change the domain's nameservers at your registrar to the two that Cloudflare shows. When
   they are active, open the Pages project, choose *Custom domains > Set up a domain* and enter
   `taoindex.app` (and `www.taoindex.app` if you want it). Cloudflare creates the DNS record and the
   HTTPS certificate. `.app` domains only work over HTTPS, which Pages provides automatically.

GitHub turns off scheduled jobs in a public repository after 60 days without activity. The job's
own commits count as activity as long as the top four change, which they do almost every run.

## Settings

All settings live in `pipeline/config.py`. Override any of them without touching code by adding a
repository **variable** with the same name (Settings > Secrets and variables > Actions > Variables):

| Variable | Default | What it does |
|---|---|---|
| `X_MIN_LIKES` | 15 | Minimum likes for a post to be returned by the search |
| `X_SEARCH_COUNT` | 50 | Results per search (max 100) |
| `X_MIN_VIEWS` | 1000 | Posts with fewer views are not shown |
| `X_QUERY` | see config | The X search query |
| `X_BLOCKED_HANDLES` | empty | Comma-separated accounts never to show |
| `X_MONTHLY_BUDGET_USD` | 2.00 | Spending cap per calendar month |
| `X_PROVIDER` / `X_FALLBACK_PROVIDER` | desearch / sn13 | Data sources, in order |
| `LLM_BASE_URL`, `LLM_MODEL` | empty | Optional second check by a language model (any OpenAI-compatible API) |

The revenue job's settings live in `pipeline/revenue_config.py`:

| Variable | Default | What it does |
|---|---|---|
| `REV_GAMMA_IN_TOTAL` | 0 | Count Gamma payments read from the chain in the totals |
| `REV_GAMMA_NETUIDS` | empty | Extra subnets to collect Gamma readings for, comma-separated |
| `REV_TAO_PRICE_USD` | 196 | TAO price used when CoinGecko cannot be reached |
| `REV_BASE_LONG_RUN` | 0.02 | Long-run monthly growth in the base case (log units; 0.02 is about 2%) |
| `REV_BASE_HALF_LIFE` | 3 | Months for the base case's extra growth to halve |

## Run it locally

```bash
pip install -r pipeline/requirements.txt
python -m unittest discover -s tests         # tests, no key needed
python pipeline/fetch_x.py --provider mock    # made-up posts, writes site/data/x_top.json
DESEARCH_API_KEY=... python pipeline/fetch_x.py --dry-run   # real search, writes nothing
python pipeline/fetch_revenue.py --offline --dry-run        # revenue summary, no network, writes nothing
```

Open `site/index.html` through a local server (`python -m http.server -d site`) to see the app read
the file.

## Good to know

- The data comes from Bittensor subnets whose miners collect public posts from X; it is not licensed
  from X. Keep it small: the job stores only what ranking needs, keeps the candidate pool out of the
  repository and publishes four posts with a link to each original.
- The app shows posts as previews with a link to X. Readers can switch to X's own embeds in
  *About*; embeds load content and scripts from X.
- Most subnet revenue is paid off chain and reported by the teams themselves. The app says which
  kind each figure is and links to its source. taopill.ai's publisher says it holds TAO and subnet
  tokens; SubConnect's figures are estimates. TAOrevenues is not investment advice.
