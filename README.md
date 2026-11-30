# Crypto Tracker (Data Tracker Project)

[![Tests](https://github.com/aidanmcdingler-code/data-tracker/actions/workflows/tests.yml/badge.svg)](https://github.com/aidanmcdingler-code/data-tracker/actions/workflows/tests.yml)
[![Daily run](https://github.com/aidanmcdingler-code/data-tracker/actions/workflows/daily.yml/badge.svg)](https://github.com/aidanmcdingler-code/data-tracker/actions/workflows/daily.yml)

A tool that tracks cryptocurrency prices. Every day, on its own, GitHub Actions downloads the
latest values for 15 coins from CoinGecko and 12 trading pairs from Kraken, adds them to a history
with one row per item per day, opens a GitHub Issue that reports what moved, and publishes the
result to a website.

- **Live site:** https://aidanmcdingler-code.github.io/data-tracker/
- **Author:** Aidan Dingler, Financial Data Analytics

## How it works

1. `python -m tracker.run` (run daily by `.github/workflows/daily.yml`) calls every source and saves
   what it returns, gzip-compressed and in the format it came in (JSON), to
   `data/raw/<date>/<source>.json.gz`. One source failing does not stop the run: a source that fails
   writes no raw file that day, and every source's result (ok or failed, and its item count) is
   recorded in `data/runs/<date>.json`. A failed request is tried up to three times before it counts
   as failed.
2. It rebuilds `data/history.csv` from the raw files alone, then writes `data/status.json`.
3. It opens a GitHub Issue titled with the UTC date that lists the items that moved the most since the
   previous run, with their old and new prices, and any item that appeared or disappeared, and it closes
   the previous day's issue. The issue is opened every day, even on a day with no changes.
4. The workflow commits the raw files, the run record, the history file, and the status file, then
   runs the tests.

Every run uses the UTC date of the moment it runs. A second run on the same UTC day replaces that day's
raw files, builds the history again, and updates that day's issue, so each day counts once. The
workflow is scheduled twice a day (14:07 and 22:37 UTC) so that a skipped scheduled run is covered, and
it can also be started by hand from the Actions tab.

### Build the history file from the raw files

```bash
python -m tracker.build
```

This converts every raw file, day by day, into one row per item and rewrites `data/history.csv` (and
`data/status.json`). Running it again produces the same file, and a change to a rule applies to every
day of the history.

### Run the tests

```bash
pip install -r requirements-dev.txt
python -m pytest
```

## Sources

Both sources are public JSON endpoints that need no login and no API key.

| Source | Format | Raw file | Request | What is kept |
|---|---|---|---|---|
| `coingecko` | JSON | `data/raw/<date>/coingecko.json.gz` | `https://api.coingecko.com/api/v3/coins/markets?vs_currency=usd&ids=<15 ids>&order=market_cap_desc&per_page=50&page=1&price_change_percentage=24h` | CoinGecko lists thousands of coins. The request asks only for these 15 coins (by CoinGecko id), and the build keeps only these ids: bitcoin, ethereum, tether, ripple, binancecoin, solana, usd-coin, dogecoin, cardano, tron, chainlink, avalanche-2, stellar, litecoin, polkadot. |
| `kraken` | JSON | `data/raw/<date>/kraken.json.gz` | `https://api.kraken.com/0/public/Ticker?pair=<12 pairs>` | Kraken trades hundreds of pairs. The request asks only for these 12 US-dollar pairs, and the build keeps only these keys: XXBTZUSD (BTC), XETHZUSD (ETH), SOLUSD, XXRPZUSD (XRP), ADAUSD, XDGUSD (DOGE), DOTUSD, XLTCZUSD (LTC), LINKUSD, AVAXUSD, ATOMUSD, XXLMZUSD (XLM). |

**Items and keys.** That makes 27 items. The key that lines an item up from one day to the next is
`item_id`: `coingecko:<CoinGecko id>` (for example `coingecko:bitcoin`) or `kraken:<coin>-usd` (for
example `kraken:btc-usd`). The same coin at the two sources is two items, so the site can compare the
two sources' prices.

**Replacing a source.** If a source stops working, set `"active": False` on its entry in
`tracker/sources.py` and add the replacement. The retired entry stays in the list so its old raw files
still build into the history.

## History file: `data/history.csv`

One row per item per day, sorted by `date`, then `item_id`. Dates are UTC dates written `YYYY-MM-DD`.
A value that a source does not report for an item is left empty.

| Column | Meaning | Unit |
|---|---|---|
| `date` | The UTC date of the run that downloaded the value | date, `YYYY-MM-DD` (UTC) |
| `item_id` | The key that identifies the item from day to day: `<source>:<id>` | text |
| `item` | The item's name (for Kraken, the coin name and the pair, e.g. "Bitcoin (Kraken BTC/USD)") | text |
| `source` | The source that reported the row: `coingecko` or `kraken` | text |
| `symbol` | The coin's ticker symbol, e.g. BTC | text |
| `quote_currency` | The currency the prices are in | text (always `USD`) |
| `price_usd` | The latest price when the source was read (CoinGecko `current_price`; Kraken last trade price `c[0]`) | US dollars per coin |
| `change_24h_pct` | The price change over the past 24 hours as the source reports it (CoinGecko `price_change_percentage_24h`). Empty for Kraken, which does not report it | percent |
| `high_24h_usd` | The highest price in the past 24 hours (CoinGecko `high_24h`; Kraken `h[1]`) | US dollars per coin |
| `low_24h_usd` | The lowest price in the past 24 hours (CoinGecko `low_24h`; Kraken `l[1]`) | US dollars per coin |
| `volume_24h_usd` | The value traded in the past 24 hours. CoinGecko `total_volume` (all exchanges); for Kraken, its 24-hour volume in coins `v[1]` times its 24-hour average price `p[1]`, rounded to cents (Kraken only) | US dollars |
| `market_cap_usd` | Market capitalization: price times coins in circulation (CoinGecko `market_cap`). Empty for Kraken | US dollars |
| `market_cap_rank` | The coin's rank by market cap among all coins on CoinGecko, where 1 is the largest. Empty for Kraken | rank (1 = largest) |
| `trades_24h` | The number of trades on Kraken in the past 24 hours (Kraken `t[1]`). Empty for CoinGecko | count of trades |

The numeric values are `price_usd`, `change_24h_pct`, `high_24h_usd`, `low_24h_usd`, `volume_24h_usd`,
`market_cap_usd`, `market_cap_rank`, and `trades_24h`. Every item has at least `price_usd`,
`high_24h_usd`, `low_24h_usd`, and `volume_24h_usd`, which change every day because crypto trades all
day, every day.

## Status file: `data/status.json`

Describes the latest run: `run_time` (UTC), `first_run_date` (the date of the earliest raw file),
`days_with_success` (the number of different dates with a raw file), `items` (the number of items in the
latest run), `new_today` (items that appeared), `gone_today` (items that disappeared), and `sources`
(one entry per source with `name`, `ok`, and `count`).

## Move rule

The rule is in `tracker/moves.py`, and the site uses the same rule in `assets/js/common.js`.

- **Previous run:** the latest earlier date in `data/history.csv` that has any rows.
- **Move:** for each item that has a price on both the latest date and the previous run date,
  `move = (new price_usd - old price_usd) / old price_usd × 100`, in percent. Items without a price
  on either day (or with an old price of 0) are skipped.
- **Ranking:** items are ranked by the size of the move (its absolute value), largest first; ties are
  broken by `item_id`. The daily issue and the Today page list the **top 10**, each with the old price,
  the new price, and the move.
- **Appeared / disappeared:** an item that has a row on the latest date but not on the previous run date
  appeared (`new_today`); an item that had a row on the previous run date but not on the latest date
  disappeared (`gone_today`). On the first run there is no previous run, so nothing counts as appeared.
- **A failed source:** a day with no raw file for a source has no rows from that source, so if a source
  fails one day, its items show as disappeared that day and as appeared again on the next day it works.

## Site

Three pages load `data/history.csv` and `data/status.json` in the browser and do every calculation
there. All three share one navigation bar and one set of fonts and colors.

- **Today** (`index.html`): the time of the last run, the status of every source, the counts from the
  status file, the latest values of every item with their change since the previous run, and the list
  of the biggest moves since the previous run (with appeared and disappeared items).
- **Browse** (`browse.html`): the latest values for every item, with filters on source, symbol, and 24h
  change direction, a search box that matches item names, a sort by every numeric column (up and down),
  and a star on every item that saves it to a shortlist kept in the browser's local storage.
- **Trends** (`trends.html`): a chart of each numeric value over the days with a control that picks
  which items are shown, then five findings, each with a heading that states it, a paragraph with the
  numbers and how they are computed from `history.csv`, and a chart: the rise and fall of every item since
  the first run, the biggest single move and the average move per day, the price gap between CoinGecko
  and Kraken, Bitcoin's share of the tracked market cap, and the widest 24-hour trading range.

The site is installable as an app (web app manifest and service worker). Online, the pages load the
data files from the network; offline, the site still opens and shows the last data it loaded.

## Files

| File | What it does |
|---|---|
| `README.md` | This file |
| `requirements-dev.txt` | Test dependency (pytest). The pipeline uses only the Python standard library. |
| `.gitignore` | Files git ignores (Python caches and the local submission file) |
| `.gitattributes` | Stores text files with LF line endings and treats `.gz` and `.png` as binary |
| `tracker/__init__.py` | Marks the pipeline package |
| `tracker/sources.py` | The two sources, what is requested and kept, the common columns, and the conversion of each source's JSON into rows |
| `tracker/moves.py` | The move rule: previous run, percent move, top 10, appeared and disappeared |
| `tracker/build.py` | Builds `data/history.csv` and `data/status.json` from the raw files (`python -m tracker.build`) |
| `tracker/run.py` | The daily run: download each source, save raw files, record results, build, update the issue (`python -m tracker.run`) |
| `tracker/issues.py` | Opens or updates the day's GitHub Issue and closes the previous one |
| `tests/__init__.py` | Marks the tests package |
| `tests/test_sources.py` | Tests the conversion of each source (CoinGecko, Kraken) to the common columns, including empty values and error responses |
| `tests/test_moves.py` | Tests the move rule |
| `tests/test_history.py` | Tests the history logic: one row per item per day, sort order, a day with a missing source, rebuilding, a failed source, a second run on the same day, and the status counts |
| `.github/workflows/daily.yml` | Runs the pipeline on a daily schedule (or by hand), commits the data, and runs the tests |
| `.github/workflows/tests.yml` | Runs the tests on every push and after every daily run |
| `data/raw/<date>/<source>.json.gz` | What each source returned on each day, compressed, in its original JSON format |
| `data/runs/<date>.json` | Each run's time and every source's result (ok or failed, and count) |
| `data/history.csv` | One row per item per day |
| `data/status.json` | Summary of the latest run |
| `index.html` | Today page |
| `browse.html` | Browse page |
| `trends.html` | Trends page |
| `assets/css/style.css` | Shared fonts, colors, and layout for all pages |
| `assets/js/common.js` | Shared navigation bar, data loading, CSV parsing, number formats, and the move rule |
| `assets/vendor/chart.umd.min.js` | Chart.js 4.4.7, kept in the repository so charts work offline |
| `assets/icons/icon-192.png`, `icon-512.png`, `icon-512-maskable.png` | App icons |
| `manifest.webmanifest` | Web app manifest that makes the site installable |
| `sw.js` | Service worker: network first, last saved copy when offline |
